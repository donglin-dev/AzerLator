import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from azerlator import __version__
from azerlator.block_presence import Presence
from azerlator.openai_client import provider_label
from azerlator.panel_jobs import TranslationJobs
from azerlator.panel_saved_settings import SavedSettings
from azerlator.panel_text import text
from azerlator.panel_widgets import (
    OutsidePressWatch,
    heading,
    label,
    note,
    popup,
)
from azerlator.settings import BACKDROP_LEVELS, DEFAULT_BACKDROP_ALPHA
from azerlator.theme import PARCHMENT
from azerlator.wow_capture import BlockReading

NOTICE_SECONDS = 3


class SettingsPage:
    def __init__(
        self, root: tk.Tk, saved: SavedSettings, jobs: TranslationJobs, kai: str, whispers: tk.BooleanVar, *,
        toggle_live: Callable[[], None],
        toggle_whispers: Callable[[], None],
        open_main_window: Callable[[], None],
        render_transcript: Callable[..., None],
        set_backdrop_alpha: Callable[[float], None],
        notify: Callable[[str, float], None],
        update_controls: Callable[[], None],
    ) -> None:
        self._root = root
        self._saved = saved
        self._state = saved.state
        self._jobs = jobs
        self._kai = kai
        self._whispers = whispers
        self._toggle_live = toggle_live
        self._toggle_whispers = toggle_whispers
        self._open_main_window = open_main_window
        self._render_transcript = render_transcript
        self._set_backdrop_alpha = set_backdrop_alpha
        self._notify = notify
        self._update_controls = update_controls
        self._addon_version_seen: tuple[int, int, int] | None = None
        self.original = tk.BooleanVar(root, value=self._state.settings.show_original)
        self._explanation = tk.BooleanVar(root, value=self._state.settings.show_term_explanation)
        self.live_on = tk.BooleanVar(root)
        self._yield = tk.BooleanVar(root, value=self._state.settings.yield_to_game_windows)

    def build(self, page: tk.Frame) -> None:
        heading(page, text.LIVE_HEADING, self._kai).pack(fill="x", pady=(0, 4))
        live = tk.Frame(page, bg=PARCHMENT)
        live.pack(fill="x")
        live.columnconfigure(1, weight=1)
        self.live_button = ttk.Checkbutton(live, style="Switch.TCheckbutton", text=text.LIVE_SWITCH, variable=self.live_on,
                                           command=self._toggle_live)
        self.live_button.grid(row=0, column=0, sticky="w")
        self.privacy_note = note(live, text.PRIVACY_NOTE.format(provider_label(self._state.settings.api_base_url)))
        self.privacy_note.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        ttk.Checkbutton(page, text=text.SHOW_ORIGINAL, variable=self.original,
                        command=self.toggle_original).pack(anchor="w", pady=(4, 0))
        ttk.Checkbutton(page, text=text.SHOW_EXPLANATION, variable=self._explanation,
                        command=self._toggle_explanation).pack(anchor="w")
        ttk.Checkbutton(page, text=text.TRANSLATE_WHISPERS, variable=self._whispers,
                        command=self._toggle_whispers).pack(anchor="w")
        note(page, text.CHANNEL_NOTE).pack(fill="x", pady=(2, 0))
        backdrop_row = tk.Frame(page, bg=PARCHMENT)
        backdrop_row.pack(fill="x", pady=(6, 0))
        label(backdrop_row, text.BACKDROP_LABEL).pack(side="left", padx=(0, 8))
        self.backdrop_button = ttk.Button(backdrop_row, command=self._toggle_backdrop_menu)
        self.backdrop_button.pack(side="left")
        note(page, text.BACKDROP_NOTE).pack(fill="x", pady=(2, 0))
        self._build_backdrop_menu()
        clear_row = tk.Frame(page, bg=PARCHMENT)
        clear_row.pack(fill="x", pady=(6, 0))
        ttk.Button(clear_row, text=text.CLEAR_BUTTON, command=self.clear_live).pack(side="right")
        note(clear_row, text.CLEAR_NOTE).pack(side="right", fill="x", expand=True, padx=(0, 8))

        heading(page, text.BLOCK_HEADING, self._kai).pack(fill="x", pady=(12, 4))
        for line in text.BLOCK_NOTES:
            note(page, line).pack(fill="x", pady=(0, 2))
        ttk.Checkbutton(page, text=text.YIELD_LABEL, variable=self._yield,
                        command=self._toggle_yield).pack(anchor="w", pady=(4, 0))
        note(page, text.YIELD_NOTE).pack(fill="x", pady=(2, 0))

        heading(page, text.MORE_HEADING, self._kai).pack(fill="x", pady=(12, 4))
        more_row = tk.Frame(page, bg=PARCHMENT)
        more_row.pack(fill="x")
        ttk.Button(more_row, text=text.OPEN_MAIN_WINDOW, command=self._open_main_window).pack(side="right")
        more = label(more_row, text.MORE_LABEL)
        more.pack(side="left", fill="x", expand=True, padx=(0, 8))
        more.bind("<Configure>", lambda event: more.configure(wraplength=max(1, event.width)))

        heading(page, text.VERSION_HEADING, self._kai).pack(fill="x", pady=(12, 4))
        self.program_version_label = label(page, text.PROGRAM_VERSION_LINE.format(__version__))
        self.program_version_label.pack(fill="x")
        self.addon_version_text = tk.StringVar(self._root, value=text.ADDON_VERSION_LINE.format(text.ADDON_NOT_SEEN))
        addon_version = label(page, "")
        addon_version.configure(textvariable=self.addon_version_text)
        addon_version.pack(fill="x")

    @property
    def addon_version_seen(self) -> tuple[int, int, int] | None:
        return self._addon_version_seen

    def show_addon_version(self, reading: BlockReading, state: Presence) -> None:
        if reading.snapshot is not None:
            self._addon_version_seen = reading.snapshot.addon_version
        version = self._addon_version_seen
        if state is Presence.LEGACY:
            described = text.ADDON_LEGACY
        elif state is Presence.NEWER:
            described = text.ADDON_NEWER
        elif version is None:
            described = text.ADDON_NOT_SEEN
        else:
            described = ".".join(map(str, version)) if any(version) else text.ADDON_UNKNOWN
        self.addon_version_text.set(text.ADDON_VERSION_LINE.format(described))

    def close_popups(self) -> None:
        self._close_backdrop_menu()

    def _build_backdrop_menu(self) -> None:
        menu, content = popup(self._root, text.BACKDROP_MENU_TITLE)
        self.backdrop_menu = menu
        self._backdrop_level = tk.IntVar(menu)
        self.backdrop_items = [ttk.Radiobutton(content, text=backdrop_label(level), value=index,
                                               variable=self._backdrop_level, command=self._choose_backdrop)
                               for index, level in enumerate(BACKDROP_LEVELS)]
        for item in self.backdrop_items:
            item.pack(anchor="w")
        self._backdrop_watch = OutsidePressWatch(self._root, (menu, self.backdrop_button), self._close_backdrop_menu)
        self._show_backdrop_level()

    def _show_backdrop_level(self) -> None:
        level = self._state.settings.backdrop_alpha
        self._backdrop_level.set(BACKDROP_LEVELS.index(level))
        self.backdrop_button.configure(text=f"{backdrop_label(level)} ▾")

    def _toggle_backdrop_menu(self) -> None:
        menu = self.backdrop_menu
        if menu.state() != "withdrawn":
            self._close_backdrop_menu()
            return
        button = self.backdrop_button
        menu.geometry(f"+{button.winfo_rootx()}+{button.winfo_rooty() + button.winfo_height()}")
        menu.deiconify()
        menu.lift()
        self._backdrop_watch.start()

    def _close_backdrop_menu(self) -> None:
        self._backdrop_watch.stop()
        if self.backdrop_menu.state() != "withdrawn":
            self.backdrop_menu.withdraw()

    def _choose_backdrop(self) -> None:
        level = BACKDROP_LEVELS[self._backdrop_level.get()]
        self._close_backdrop_menu()
        saved = self._saved.persist(backdrop_alpha=level)
        self._show_backdrop_level()
        if not saved:
            self._update_controls()
            return
        self._set_backdrop_alpha(level)

    def toggle_original(self) -> None:
        if not self._saved.persist(show_original=self.original.get()):
            self.original.set(self._state.settings.show_original)
        self._render_transcript()

    def _toggle_yield(self) -> None:
        if not self._saved.persist(yield_to_game_windows=self._yield.get()):
            self._yield.set(self._state.settings.yield_to_game_windows)

    def _toggle_explanation(self) -> None:
        if not self._saved.persist(show_term_explanation=self._explanation.get()):
            self._explanation.set(self._state.settings.show_term_explanation)
        self._render_transcript()

    def clear_live(self) -> None:
        self._jobs.clear_live()
        self._state.clear_live()
        self._render_transcript(follow_latest=True)
        self._notify(text.CLEARED_NOTICE, NOTICE_SECONDS)
        self._update_controls()

    def show_provider(self, provider: str) -> None:
        self.privacy_note.configure(text=text.PRIVACY_NOTE.format(provider))

    def update_controls(self, *, ready: bool) -> None:
        self.live_on.set(self._state.live_enabled)
        self.live_button.state(["!disabled" if ready and not self._state.pause_reason
                                and self._jobs.model_job is None else "disabled"])


def backdrop_label(level: float) -> str:
    if level == 0:
        return text.BACKDROP_OFF
    return text.BACKDROP_DEFAULT_LEVEL.format(level) if level == DEFAULT_BACKDROP_ALPHA else f"{level:.2f}"
