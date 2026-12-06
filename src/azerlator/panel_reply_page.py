import logging
import tkinter as tk
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from tkinter import ttk

from azerlator.game_paste import (
    MAX_CHAT_LENGTH,
    GameWindow,
    PasteOutcome,
    paste_into_game,
    prepare_reply_text,
)
from azerlator.panel_jobs import TranslationJobs
from azerlator.panel_saved_settings import SavedSettings
from azerlator.panel_text import text
from azerlator.panel_widgets import (
    heading,
    label,
    note,
    take_keyboard_on_click,
    text_box,
)
from azerlator.theme import NOTE, NOTE_FONT, PARCHMENT

PASTE_NOTICE_SECONDS = 8.0

logger = logging.getLogger("azerlator.panel")


def paste_message(outcome: PasteOutcome) -> str:
    return getattr(text, "PASTE_" + outcome.name).format(MAX_CHAT_LENGTH)


class ReplyPage:
    def __init__(
        self, root: tk.Tk, saved: SavedSettings, jobs: TranslationJobs, kai: str, *,
        game_window_factory: Callable[[], GameWindow] | None,
        notify: Callable[[str, float], None],
        update_controls: Callable[[], None],
        other_busy: Callable[[], bool] = lambda: False,
    ) -> None:
        self._root = root
        self._saved = saved
        self._state = saved.state
        self._jobs = jobs
        self._kai = kai
        self.game_window_factory = game_window_factory
        self._notify = notify
        self._update_controls = update_controls
        self._other_busy = other_busy
        self.paste_job: Future[PasteOutcome] | None = None
        self.paste_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="azerlator-paste")
        self._copied = False
        self._auto_paste = tk.BooleanVar(root, value=self._state.settings.automate_game_chat)

    def build(self, page: tk.Frame) -> None:
        heading(page, text.DRAFT_HEADING, self._kai).pack(fill="x", pady=(0, 4))
        self.draft = text_box(page, height=4)
        self.draft.pack(fill="x")
        self.draft.bind("<<Modified>>", self._sync_draft)
        take_keyboard_on_click(self.draft)
        actions = tk.Frame(page, bg=PARCHMENT)
        actions.pack(fill="x", pady=8)
        self.preview = ttk.Button(actions, text=text.PREVIEW_BUTTON, style="Action.TButton", command=self._translate)
        self.preview.pack(side="right")
        label(actions, text.VOICE_NOTE, color=NOTE, face=NOTE_FONT).pack(side="left")
        preview_heading = heading(page, text.PREVIEW_HEADING, self._kai)
        preview_heading.pack(fill="x", pady=(0, 4))
        self._preview_label = preview_heading.winfo_children()[0]
        self.reply_text = text_box(page, height=4)
        self.reply_text.pack(fill="both", expand=True)
        self.reply_text.configure(state="disabled")
        self.reply_text.bind("<<Modified>>", self._sync_reply_edit)
        take_keyboard_on_click(self.reply_text)
        copy_row = tk.Frame(page, bg=PARCHMENT)
        copy_row.pack(fill="x", pady=(8, 0))
        self.copy = ttk.Button(copy_row, text=text.COPY_BUTTON, command=self._copy_reply)
        self.copy.pack(side="right")
        self.copy_note = label(copy_row, self._copy_note_text(), color=NOTE, face=NOTE_FONT)
        self.copy_note.pack(side="right", padx=(0, 8))
        self.paste_switch = ttk.Checkbutton(page, text=text.GAME_CHAT_SWITCH_LABEL, variable=self._auto_paste,
                                            command=self._toggle_auto_paste)
        self.paste_switch.pack(anchor="w", pady=(6, 0))
        note(page, text.GAME_CHAT_SWITCH_NOTE).pack(fill="x", pady=(2, 0))

    def _copy_note_text(self) -> str:
        return text.COPY_AND_PASTE_NOTE if self._state.settings.automate_game_chat else text.COPY_ONLY_NOTE

    def _toggle_auto_paste(self) -> None:
        if not self._saved.persist(automate_game_chat=self._auto_paste.get()):
            self._auto_paste.set(self._state.settings.automate_game_chat)
        self.copy_note.configure(text=self._copy_note_text())

    def _sync_draft(self, _event: tk.Event) -> None:
        if self.draft.edit_modified():
            self._state.reply_draft = self.draft.get("1.0", "end-1c")
            self._copied = False
            self.draft.edit_modified(False)
            self._update_controls()

    def _translate(self) -> None:
        if self._jobs.queue_reply():
            self._update_controls()

    def _sync_reply_edit(self, _event: tk.Event) -> None:
        box = self.reply_text
        if not box.edit_modified():
            return
        box.edit_modified(False)
        self._state.edit_reply(box.get("1.0", "end-1c"))
        self._copied = False
        self._update_controls()

    def _copy_reply(self) -> None:
        reply = prepare_reply_text(self._state.copy_text or "")
        if not reply or self.paste_job is not None:
            return
        self._root.clipboard_clear()
        self._root.clipboard_append(reply)
        self._copied = True
        if len(reply) > MAX_CHAT_LENGTH:
            self._show_paste_outcome(PasteOutcome.TOO_LONG)
        elif not self._state.settings.automate_game_chat or self._other_busy():
            self._show_paste_outcome(PasteOutcome.AUTO_PASTE_OFF)
        elif self.game_window_factory is not None:
            factory = self.game_window_factory
            self.paste_job = self.paste_executor.submit(lambda: paste_into_game(factory(), True))
        self._update_controls()

    def _show_paste_outcome(self, outcome: PasteOutcome) -> None:
        logger.info("Copy English: %s", outcome.name)
        self._notify(paste_message(outcome), PASTE_NOTICE_SECONDS)

    def collect_paste(self) -> None:
        job = self.paste_job
        if job is None or not job.done():
            return
        self.paste_job = None
        try:
            self._show_paste_outcome(job.result())
        except Exception:
            logger.exception("Pasting into the game after copying failed")
            self._notify(paste_message(PasteOutcome.FOREGROUND_FAILED), PASTE_NOTICE_SECONDS)

    def show_completed_reply(self) -> None:
        self._copied = False
        self.reply_text.configure(state="normal")
        self.reply_text.delete("1.0", "end")
        self.reply_text.insert("1.0", self._state.copy_text or "")
        self.reply_text.edit_modified(False)
        if self._state.copy_text is None:
            self.reply_text.configure(state="disabled")

    def update_controls(self, *, ready: bool, busy: bool) -> None:
        self.preview.state(["!disabled" if (
            ready and not self._state.pause_reason and not busy and self._state.reply_draft.strip()
        ) else "disabled"])
        copyable = bool(prepare_reply_text(self._state.copy_text or "")) and self.paste_job is None
        self.copy.state(["!disabled" if copyable else "disabled"])
        expected_preview = text.PREVIOUS_PREVIEW_HEADING if self._state.reply_is_previous else text.PREVIEW_HEADING
        if self._copied:
            expected_preview = text.PREVIOUS_COPIED_HEADING if self._state.reply_is_previous else text.COPIED_HEADING
        self._preview_label.configure(text=expected_preview)

    def shutdown(self) -> None:
        self.paste_executor.shutdown(wait=False, cancel_futures=True)
