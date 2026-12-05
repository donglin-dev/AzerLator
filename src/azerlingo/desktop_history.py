import functools
import logging
import queue
import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from tkinter import ttk

from azerlingo.desktop_state import (
    history_day_line,
    history_lines,
)
from azerlingo.desktop_text import text
from azerlingo.history import DayHistory, HistoryStore, export_csv
from azerlingo.settings import RETENTION_CHOICES, Settings
from azerlingo.theme import (
    ALERT,
    FIELD,
    FIELD_EDGE,
    HEADING,
    INK,
    NOTE,
    PARCHMENT,
    UI_FONT,
)

logger = logging.getLogger(__name__)

POLL_MS = 50
BUTTON_GAP = 6
ROW_GAP = 6
VIEWER_SIZE = (560, 520)
VIEWER_MINIMUM = (380, 260)
VIEWER_PAD = 10
DETAIL_INDENT = 16
CSV_SUFFIX = ".csv"


@dataclass(frozen=True)
class HistoryAccess:
    store: HistoryStore
    settings: Callable[[], Settings]
    change: Callable[..., bool]


@dataclass(frozen=True)
class WidgetKit:
    label: Callable[..., tk.Label]
    note: Callable[..., tk.Label]
    rule: Callable[[tk.Misc], tk.Frame]
    px: Callable[[float], int]
    kai: str
    icon: Path
    content_width: int


def export_outcome(store: HistoryStore, target: Path) -> int | None:
    try:
        return export_csv(store, target, header=text.HISTORY_CSV_HEADER, reply_label=text.HISTORY_REPLY_LABEL)
    except OSError as error:
        logger.warning("Translation history: export failed, type %s", type(error).__name__)
    except Exception as error:
        logger.exception("Translation history: export error, type %s", type(error).__name__)
    return None


def day_outcome(store: HistoryStore, day: date) -> DayHistory:
    try:
        return store.read(day)
    except OSError as error:
        logger.warning("Translation history: read failed, type %s", type(error).__name__)
    except Exception as error:
        logger.exception("Translation history: read error, type %s", type(error).__name__)
    return DayHistory()


def documents_folder() -> Path | None:
    folder = Path.home() / "Documents"
    return folder if folder.is_dir() else None


class HistoryWindow:
    def __init__(self, root: tk.Misc, store: HistoryStore, kit: WidgetKit,
                 run_in_background: Callable[[Callable[[], None]], None]) -> None:
        self._store = store
        self._kit = kit
        self._run_in_background = run_in_background
        self._results: queue.Queue[tuple[int, date, DayHistory]] = queue.Queue()
        self._request = 0
        self._poll_job: str | None = None
        self._days: list[date] = []
        self._day: date | None = None
        self.loading = False
        px = kit.px
        window = self.window = tk.Toplevel(root, bg=PARCHMENT)
        window.withdraw()
        window.title(text.HISTORY_WINDOW_TITLE)
        try:
            window.iconbitmap(str(kit.icon))
        except tk.TclError:
            logger.warning("History window: the program icon could not be loaded")
        window.geometry(f"{px(VIEWER_SIZE[0])}x{px(VIEWER_SIZE[1])}")
        window.minsize(px(VIEWER_MINIMUM[0]), px(VIEWER_MINIMUM[1]))
        window.bind("<Destroy>", self._on_destroy)
        bar = tk.Frame(window, bg=PARCHMENT)
        bar.pack(fill="x", padx=px(VIEWER_PAD), pady=(px(VIEWER_PAD), px(ROW_GAP)))
        self.previous_button = ttk.Button(bar, text=text.HISTORY_PREVIOUS_DAY, width=0, command=lambda: self._step(-1))
        self.previous_button.pack(side="left")
        self.next_button = ttk.Button(bar, text=text.HISTORY_NEXT_DAY, width=0, command=lambda: self._step(1))
        self.next_button.pack(side="right")
        self.day_label = tk.Label(bar, font=UI_FONT, bg=PARCHMENT, fg=INK, borderwidth=0)
        self.day_label.pack(side="left", fill="x", expand=True)
        body = tk.Frame(window, bg=FIELD, highlightthickness=px(1), highlightbackground=FIELD_EDGE,
                        highlightcolor=FIELD_EDGE)
        body.pack(fill="both", expand=True, padx=px(VIEWER_PAD), pady=(0, px(VIEWER_PAD)))
        scrollbar = ttk.Scrollbar(body, style="Vertical.TScrollbar")
        scrollbar.pack(side="right", fill="y")
        listing = self.listing = tk.Text(body, font=UI_FONT, bg=FIELD, fg=INK, wrap="char", borderwidth=0,
                                         highlightthickness=0, padx=px(8), pady=px(6), state="disabled",
                                         cursor="arrow", yscrollcommand=scrollbar.set)
        listing.pack(side="left", fill="both", expand=True)
        scrollbar.configure(command=listing.yview)
        listing.tag_configure("first", spacing1=px(6))
        listing.tag_configure("detail", foreground=NOTE, lmargin1=px(DETAIL_INDENT), lmargin2=px(DETAIL_INDENT))

    def alive(self) -> bool:
        return bool(self.window.winfo_exists())

    def show(self) -> None:
        window = self.window
        if window.state() != "normal":
            window.deiconify()
        window.lift()
        window.focus_force()

    def reload(self) -> None:
        self._days = self._store.days()
        if self._day not in self._days:
            self._day = self._days[-1] if self._days else None
        self._load()

    def _step(self, offset: int) -> None:
        if self._day not in self._days:
            self.reload()
            return
        position = self._days.index(self._day) + offset
        if 0 <= position < len(self._days):
            self._day = self._days[position]
            self._load()

    def _load(self) -> None:
        self._request += 1
        day = self._day
        self._update_buttons()
        if day is None:
            self.loading = False
            self._show(text.HISTORY_EMPTY, DayHistory())
            return
        self.loading = True
        self.day_label.configure(text=text.HISTORY_LOADING)
        request = self._request
        store = self._store
        results = self._results
        self._run_in_background(lambda: results.put((request, day, day_outcome(store, day))))
        if self._poll_job is None:
            self._poll_job = self.window.after(POLL_MS, self._collect)

    def _collect(self) -> None:
        self._poll_job = None
        while True:
            try:
                request, day, history = self._results.get_nowait()
            except queue.Empty:
                break
            if request == self._request:
                self.loading = False
                self._show(history_day_line(day.isoformat(), len(history.records), history.unreadable), history)
        if self.loading:
            self._poll_job = self.window.after(POLL_MS, self._collect)

    def _show(self, title: str, history: DayHistory) -> None:
        self.day_label.configure(text=title)
        listing = self.listing
        listing.configure(state="normal")
        listing.delete("1.0", "end")
        for index, record in enumerate(history.records):
            first, detail = history_lines(record)
            if index:
                listing.insert("end", "\n")
            listing.insert("end", first, "first")
            if detail:
                listing.insert("end", "\n")
                listing.insert("end", detail, "detail")
        listing.configure(state="disabled")
        listing.see("end")

    def _update_buttons(self) -> None:
        position = self._days.index(self._day) if self._day in self._days else None
        earlier = position is not None and position > 0
        later = position is not None and position < len(self._days) - 1
        self.previous_button.state(["!disabled" if earlier else "disabled"])
        self.next_button.state(["!disabled" if later else "disabled"])

    def _on_destroy(self, event: tk.Event) -> None:
        if event.widget is self.window and self._poll_job is not None:
            self.window.after_cancel(self._poll_job)
            self._poll_job = None


class HistorySection:
    def __init__(
        self, parent: tk.Misc, root: tk.Misc, access: HistoryAccess, kit: WidgetKit, *,
        on_resize: Callable[[], None],
        run_in_background: Callable[[Callable[[], None]], None],
        confirm: Callable[..., bool],
        ask_save: Callable[..., str],
        today: Callable[[], date],
    ) -> None:
        self._root = root
        self._access = access
        self._kit = kit
        self._on_resize = on_resize
        self._run_in_background = run_in_background
        self._confirm = confirm
        self._ask_save = ask_save
        self._today = today
        self._results: queue.Queue[int | None] = queue.Queue()
        self._poll_job: str | None = None
        self._busy = False
        self.viewer: HistoryWindow | None = None
        px = kit.px
        frame = self.frame = tk.Frame(parent, bg=PARCHMENT)
        self.save_on = tk.BooleanVar(frame, value=False)
        self.whispers_on = tk.BooleanVar(frame, value=False)
        self.heading = kit.label(frame, text.HISTORY_HEADING, color=HEADING, face=(kit.kai, 13, "bold"))
        self.heading.pack(fill="x")
        kit.rule(frame).pack(fill="x", pady=(px(3), px(8)))
        self.save_switch = self._switch(text.HISTORY_SAVE_LABEL, self.save_on, self._toggle_save)
        kit.note(frame, text.HISTORY_NOTE).pack(fill="x", pady=(px(2), px(ROW_GAP)))
        self.whispers_switch = self._switch(text.HISTORY_WHISPERS_LABEL, self.whispers_on, self._toggle_whispers)
        keep = tk.Frame(frame, bg=PARCHMENT)
        keep.pack(anchor="w", pady=(px(ROW_GAP), 0))
        self._retention_label = kit.label(keep, text.HISTORY_RETENTION_LABEL)
        self._retention_label.pack(side="left", padx=(0, px(8)))
        self._choices = {text.HISTORY_RETENTION_CHOICE.format(days): days for days in RETENTION_CHOICES}
        self.retention = ttk.Combobox(keep, state="readonly", font=UI_FONT, width=8, values=tuple(self._choices))
        self.retention.pack(side="left")
        self.retention.bind("<<ComboboxSelected>>", self._choose_retention)
        buttons = tk.Frame(frame, bg=PARCHMENT)
        buttons.pack(anchor="w", pady=(px(10), 0))
        self.view_button = ttk.Button(buttons, text=text.HISTORY_VIEW, width=0, command=self._view)
        self.export_button = ttk.Button(buttons, text=text.HISTORY_EXPORT, width=0, command=self._export)
        self.clear_button = ttk.Button(buttons, text=text.HISTORY_CLEAR, width=0, command=self._clear)
        for index, button in enumerate((self.view_button, self.export_button, self.clear_button)):
            button.pack(side="left", padx=(px(BUTTON_GAP) if index else 0, 0))
        self.result = kit.label(frame, wrap=kit.content_width)
        frame.bind("<Destroy>", self._on_destroy)
        self.refresh()

    def _switch(self, text: str, variable: tk.BooleanVar, command: Callable[[], None]) -> ttk.Checkbutton:
        row = tk.Frame(self.frame, bg=PARCHMENT)
        row.pack(anchor="w")
        switch = ttk.Checkbutton(row, style="Switch.TCheckbutton", variable=variable, command=command)
        switch.pack(side="left")
        label = self._kit.label(row, text)
        label.pack(side="left", padx=(self._kit.px(2), 0))
        label.bind("<ButtonRelease-1>", lambda _event: switch.invoke())
        switch.label = label
        return switch

    def refresh(self) -> None:
        settings = self._access.settings()
        self.save_on.set(settings.save_history)
        self.whispers_on.set(settings.history_whispers)
        self.retention.set(text.HISTORY_RETENTION_CHOICE.format(settings.history_days))
        saving = settings.save_history
        self.whispers_switch.state(["!disabled" if saving else "disabled"])
        self.whispers_switch.label.configure(fg=INK if saving else NOTE)
        self.retention.state(["!disabled" if saving else "disabled"])
        self._retention_label.configure(fg=INK if saving else NOTE)
        usable = not self._busy and bool(self._access.store.days())
        for button in (self.view_button, self.export_button, self.clear_button):
            button.state(["!disabled" if usable else "disabled"])

    def _change(self, **changes) -> None:
        stored = self._access.change(**changes)
        self._show_result("" if stored else text.SETTING_UNSAVED, alert=True)
        self.refresh()

    def _toggle_save(self) -> None:
        self._change(save_history=self.save_on.get())

    def _toggle_whispers(self) -> None:
        self._change(history_whispers=self.whispers_on.get())

    def _choose_retention(self, _event: tk.Event) -> None:
        self.retention.selection_clear()
        self._change(history_days=self._choices[self.retention.get()])

    def _show_result(self, text: str, *, alert: bool = False) -> None:
        if text == self.result.cget("text"):
            return
        self.result.configure(text=text, fg=ALERT if alert else INK)
        if text:
            self.result.pack(fill="x", pady=(self._kit.px(8), 0))
        else:
            self.result.pack_forget()
        self._on_resize()

    def _view(self) -> None:
        if self.viewer is None or not self.viewer.alive():
            self.viewer = HistoryWindow(self._root, self._access.store, self._kit, self._run_in_background)
        self.viewer.reload()
        self.viewer.show()

    def _export(self) -> None:
        top = self.frame.winfo_toplevel()
        if not self._confirm(text.HISTORY_EXPORT_TITLE, text.HISTORY_EXPORT_WARNING, parent=top, icon="warning"):
            return
        folder = documents_folder()
        chosen = self._ask_save(
            parent=top, title=text.HISTORY_EXPORT_TITLE,
            initialfile=text.HISTORY_EXPORT_FILE_NAME.format(self._today().isoformat()),
            defaultextension=CSV_SUFFIX, filetypes=[(text.HISTORY_EXPORT_FILE_TYPE, f"*{CSV_SUFFIX}")],
            **({"initialdir": str(folder)} if folder is not None else {}),
        )
        if not chosen:
            return
        self._busy = True
        self._show_result(text.HISTORY_EXPORTING)
        self.refresh()
        results = self._results
        work = functools.partial(export_outcome, self._access.store, Path(chosen))
        self._run_in_background(lambda: results.put(work()))
        self._poll_job = self.frame.after(POLL_MS, self._collect)

    def _collect(self) -> None:
        self._poll_job = None
        try:
            count = self._results.get_nowait()
        except queue.Empty:
            self._poll_job = self.frame.after(POLL_MS, self._collect)
            return
        self._busy = False
        if count is None:
            self._show_result(text.HISTORY_EXPORT_FAILED, alert=True)
        else:
            self._show_result(text.HISTORY_EXPORTED.format(count))
        self.refresh()

    def _clear(self) -> None:
        top = self.frame.winfo_toplevel()
        if not self._confirm(text.HISTORY_CLEAR_TITLE, text.HISTORY_CLEAR_QUESTION, parent=top, icon="warning",
                             default="cancel"):
            return
        cleared = self._access.store.clear()
        logger.info("Translation history: %s", "cleared" if cleared else "some files could not be cleared")
        self._show_result(text.HISTORY_CLEARED if cleared else text.HISTORY_CLEAR_FAILED, alert=not cleared)
        self.refresh()
        if self.viewer is not None and self.viewer.alive():
            self.viewer.reload()

    def _on_destroy(self, event: tk.Event) -> None:
        if event.widget is self.frame and self._poll_job is not None:
            self.frame.after_cancel(self._poll_job)
            self._poll_job = None
