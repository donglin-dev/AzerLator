import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from azerlator.desktop_history import WidgetKit
from azerlator.desktop_text import text
from azerlator.panel_style import StyleControl
from azerlator.panel_widgets import text_box
from azerlator.theme import (
    ALERT,
    FIELD,
    FIELD_DISABLED,
    HEADING,
    INK,
    NOTE,
    PARCHMENT,
)
from azerlator.translation_provider import BROWSER_PROVIDERS, TranslationProvider

BOX_LINES = 3
BUTTON_GAP = 6
ROW_GAP = 8
NOTE_GAP = 6
STATUS_GAP = 8
WHEEL_NOTCH = 120
LINES_PER_NOTCH = 2


class StyleSection:
    def __init__(
        self, parent: tk.Misc, style: StyleControl, kit: WidgetKit, *,
        on_resize: Callable[[], None],
        on_wheel: Callable[[tk.Event], object],
    ) -> None:
        self._style = style
        self._kit = kit
        self._on_resize = on_resize
        self._on_wheel = on_wheel
        px = kit.px
        frame = self.frame = tk.Frame(parent, bg=PARCHMENT)
        self.heading = kit.label(frame, text.STYLE_HEADING, color=HEADING, face=(kit.kai, 13, "bold"))
        self.heading.pack(fill="x")
        kit.rule(frame).pack(fill="x", pady=(px(3), px(8)))
        self._unsupported = kit.note(frame, text.STYLE_UNSUPPORTED)
        box = self.box = text_box(frame, height=BOX_LINES)
        box.insert("1.0", style.style())
        box.pack(fill="x")
        box.bind("<MouseWheel>", self._wheel_over_box)
        buttons = tk.Frame(frame, bg=PARCHMENT)
        buttons.pack(anchor="w", pady=(px(ROW_GAP), 0))
        self.save_button = ttk.Button(buttons, text=text.SAVE_STYLE, width=0, command=self._save)
        self.save_button.pack(side="left")
        self.reset_button = ttk.Button(buttons, text=text.RESET_STYLE, width=0, command=self._reset)
        self.reset_button.pack(side="left", padx=(px(BUTTON_GAP), 0))
        self.status = kit.label(frame, wrap=kit.content_width)
        self._follow_services(style.services())

    def reset(self) -> None:
        self._show_status("", alert=False)
        self.refresh()

    def refresh(self) -> None:
        services = self._style.services()
        if services == self._services:
            return
        self._show_status("", alert=False)
        self._follow_services(services)
        self._on_resize()

    def _follow_services(self, services: frozenset[TranslationProvider]) -> None:
        self._services = services
        usable = TranslationProvider.OPENAI in services
        self.box.configure(state="normal" if usable else "disabled", fg=INK if usable else NOTE,
                           bg=FIELD if usable else FIELD_DISABLED)
        for button in (self.save_button, self.reset_button):
            button.state(["!disabled" if usable else "disabled"])
        if services & BROWSER_PROVIDERS:
            self._unsupported.pack(fill="x", pady=(0, self._kit.px(NOTE_GAP)), before=self.box)
        else:
            self._unsupported.pack_forget()

    def _save(self) -> None:
        if self._style.save(self.box.get("1.0", "end-1c")):
            self._show_status(text.STYLE_SAVED, alert=False)
        else:
            self._show_status(text.SETTING_UNSAVED, alert=True)

    def _reset(self) -> None:
        if not self._style.reset():
            self._show_status(text.SETTING_UNSAVED, alert=True)
            return
        self.box.delete("1.0", "end")
        self.box.insert("1.0", self._style.style())
        self._show_status(text.STYLE_RESET, alert=False)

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

    def _has_keyboard(self) -> bool:
        return str(self.box.tk.call("focus")) == str(self.box)

    def _wheel_over_box(self, event: tk.Event) -> str:
        box = self.box
        first, last = box.yview()
        further = (event.delta < 0 and last < 1) or (event.delta > 0 and first > 0)
        if self._has_keyboard() and further:
            lines = max(1, round(abs(event.delta) * LINES_PER_NOTCH / WHEEL_NOTCH))
            box.yview_scroll(lines if event.delta < 0 else -lines, "units")
        else:
            self._on_wheel(event)
        return "break"
