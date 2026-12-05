import tkinter as tk
from collections.abc import Callable
from datetime import date
from tkinter import ttk

from azerlingo.desktop_history import WidgetKit
from azerlingo.desktop_text import text
from azerlingo.panel_usage import LimitOutcome, UsageControl
from azerlingo.panel_widgets import entry
from azerlingo.theme import ALERT, HEADING, INK, NOTE, PARCHMENT
from azerlingo.usage import DayUsage

ROW_GAP = 6
LABEL_GAP = 8
CELL_GAP = 8
STATUS_GAP = 8


def limit_status(outcome: LimitOutcome) -> tuple[str, bool]:
    return {
        LimitOutcome.SAVED: (text.LIMIT_SAVED, False),
        LimitOutcome.REMOVED: (text.LIMIT_REMOVED, False),
        LimitOutcome.INVALID: (text.LIMIT_INVALID, True),
        LimitOutcome.UNSAVED: (text.SETTING_UNSAVED, True),
    }[outcome]


class UsageSection:
    def __init__(
        self, parent: tk.Misc, usage: UsageControl, kit: WidgetKit, *, on_resize: Callable[[], None],
    ) -> None:
        self._usage = usage
        self._kit = kit
        self._on_resize = on_resize
        self._shown: tuple[tuple[date, DayUsage], ...] = ()
        px = kit.px
        frame = self.frame = tk.Frame(parent, bg=PARCHMENT)
        self.heading = kit.label(frame, text.USAGE_HEADING, color=HEADING, face=(kit.kai, 13, "bold"))
        self.heading.pack(fill="x")
        kit.rule(frame).pack(fill="x", pady=(px(3), px(8)))
        kit.note(frame, text.USAGE_NOTE).pack(fill="x")
        table = self.table = tk.Frame(frame, bg=PARCHMENT)
        table.pack(fill="x", pady=(px(ROW_GAP), 0))
        for column in range(1, len(text.USAGE_COLUMNS)):
            table.columnconfigure(column, weight=1, uniform="count")
        limit_row = tk.Frame(frame, bg=PARCHMENT)
        limit_row.pack(fill="x", pady=(px(ROW_GAP + 2), 0))
        limit_row.columnconfigure(1, weight=1)
        kit.label(limit_row, text.LIMIT_LABEL).grid(row=0, column=0, sticky="w", padx=(0, px(LABEL_GAP)))
        self.limit = entry(limit_row)
        self.limit.grid(row=0, column=1, sticky="ew")
        self.limit.bind("<Return>", lambda _event: self._save())
        self.limit_save = ttk.Button(limit_row, text=text.SAVE_LIMIT, width=0, command=self._save)
        self.limit_save.grid(row=0, column=2, padx=(px(LABEL_GAP), 0))
        kit.note(frame, text.LIMIT_NOTE).pack(fill="x", pady=(px(4), 0))
        self.status = kit.label(frame, wrap=kit.content_width)
        self._show_limit()
        self.refresh()

    def refresh(self) -> None:
        days = self._usage.recent()
        if days == self._shown:
            return
        resized = bool(self._shown) and len(days) != len(self._shown)
        self._shown = days
        for cell in self.table.grid_slaves():
            cell.destroy()
        for column, title in enumerate(text.USAGE_COLUMNS):
            self._cell(0, column, title, NOTE)
        today = days[0][0]
        for row, (day, usage) in enumerate(days, 1):
            self._cell(row, 0, (text.USAGE_TODAY if day == today else text.USAGE_DAY).format(day), INK)
            counts = (usage.requests, usage.input_tokens, usage.output_tokens, usage.uncounted)
            for column, count in enumerate(counts, 1):
                self._cell(row, column, text.USAGE_COUNT.format(count), INK)
        if resized:
            self._on_resize()

    def reset(self) -> None:
        self._show_status("", alert=False)
        self.refresh()

    def focus_limit(self) -> None:
        self.limit.focus_set()

    def _cell(self, row: int, column: int, shown: str, color: str) -> None:
        cell = self._kit.label(self.table, shown, color=color)
        cell.configure(anchor="e" if column else "w")
        cell.grid(row=row, column=column, sticky="ew", padx=(self._kit.px(CELL_GAP) if column else 0, 0))

    def _show_limit(self) -> None:
        limit = self._usage.limit()
        self.limit.delete(0, "end")
        self.limit.insert(0, str(limit) if limit else "")

    def _save(self) -> None:
        outcome = self._usage.save_limit(self.limit.get())
        if outcome in (LimitOutcome.SAVED, LimitOutcome.REMOVED):
            self._show_limit()
        shown, alert = limit_status(outcome)
        self._show_status(shown, alert=alert)

    def _show_status(self, shown: str, *, alert: bool) -> None:
        status = self.status
        changed = shown != status.cget("text")
        status.configure(text=shown, fg=ALERT if alert else INK)
        if shown:
            status.pack(fill="x", pady=(self._kit.px(STATUS_GAP), 0))
        else:
            status.pack_forget()
        if changed:
            self._on_resize()
