import logging
import tkinter as tk
from tkinter import ttk

from azerlator.channel_services import NAMED_CHANNEL, ChannelEntry
from azerlator.desktop_history import WidgetKit
from azerlator.desktop_text import text
from azerlator.openai_client import provider_label
from azerlator.panel_service import ChannelRow, ServiceControl, ServiceView
from azerlator.theme import ALERT, HEADING, PARCHMENT, UI_FONT
from azerlator.translation_provider import (
    BROWSER_PROVIDERS,
    TranslationProvider,
    service_name,
)

logger = logging.getLogger(__name__)

REFRESH_MS = 300
PAD = 14
ROW_GAP = 4
LABEL_GAP = 12
SECTION_GAP = 12
NOTE_GAP = 4
SCREEN_MARGIN = 120
MINIMUM_HEIGHT = 240
SCROLL_STEP = 24
WHEEL_NOTCH = 120
STEPS_PER_NOTCH = 2


def provider_name(provider: TranslationProvider, view: ServiceView) -> str:
    return service_name(provider) if provider in BROWSER_PROVIDERS else provider_label(view.base_url)


def entry_key(entry: ChannelEntry) -> ChannelEntry:
    return entry[0], entry[1].casefold()


class ChannelsWindow:
    def __init__(self, root: tk.Misc, service: ServiceControl, kit: WidgetKit) -> None:
        self._service = service
        self._kit = kit
        self._rows: tuple[ChannelRow, ...] = ()
        self._view: ServiceView | None = None
        self._providers: tuple[TranslationProvider | None, ...] = ()
        self._named: dict[ChannelEntry, tk.Label] = {}
        self.boxes: dict[ChannelEntry, ttk.Combobox] = {}
        px = kit.px
        window = self.window = tk.Toplevel(root, bg=PARCHMENT)
        window.withdraw()
        window.title(text.CHANNELS_TITLE)
        try:
            window.iconbitmap(str(kit.icon))
        except tk.TclError:
            logger.warning("Channel services window: the program icon could not be loaded")
        self.status = kit.label(window, wrap=kit.content_width, color=ALERT)
        scrollbar = ttk.Scrollbar(window, style="Vertical.TScrollbar")
        scrollbar.pack(side="right", fill="y")
        viewport = self.viewport = tk.Canvas(window, bg=PARCHMENT, borderwidth=0, highlightthickness=0,
                                             width=kit.content_width + 2 * px(PAD), yscrollincrement=px(SCROLL_STEP),
                                             yscrollcommand=scrollbar.set)
        viewport.pack(side="top", fill="both", expand=True)
        scrollbar.configure(command=viewport.yview)
        content = self._content = tk.Frame(viewport, bg=PARCHMENT, padx=px(PAD), pady=px(PAD))
        viewport.create_window(0, 0, window=content, anchor="nw", width=kit.content_width + 2 * px(PAD))
        content.bind("<Configure>", lambda _event: viewport.configure(scrollregion=viewport.bbox("all")))
        self._fixed_rows = self._table()
        kit.label(content, text.OTHER_CHANNELS, color=HEADING, face=(kit.kai, 13, "bold")).pack(
            fill="x", pady=(px(SECTION_GAP), 0))
        kit.rule(content).pack(fill="x", pady=(px(3), px(ROW_GAP)))
        self._named_rows = self._table()
        kit.note(content, text.OTHER_CHANNELS_NOTE).pack(fill="x", pady=(px(NOTE_GAP), px(SECTION_GAP)))
        self.needs_key = kit.note(content, text.OPENAI_NEEDS_KEY)
        self._privacy = kit.note(content, text.CHANNELS_PRIVACY)
        self._privacy.pack(fill="x")
        kit.note(content, text.CHANNELS_TICK_NOTE).pack(fill="x", pady=(px(NOTE_GAP), 0))
        window.bind("<MouseWheel>", self._on_wheel)
        window.bind("<Destroy>", self._on_destroy)
        self.refresh()
        window.update_idletasks()
        width = viewport.winfo_reqwidth() + scrollbar.winfo_reqwidth()
        height = min(content.winfo_reqheight(), window.winfo_screenheight() - px(SCREEN_MARGIN))
        window.geometry(f"{width}x{height}")
        window.minsize(width, px(MINIMUM_HEIGHT))
        window.resizable(False, True)
        self._refresh_job: str | None = window.after(REFRESH_MS, self._tick)

    def _table(self) -> tk.Frame:
        table = tk.Frame(self._content, bg=PARCHMENT)
        table.columnconfigure((0, 1), weight=1, uniform="half")
        table.pack(fill="x")
        return table

    def alive(self) -> bool:
        return bool(self.window.winfo_exists())

    def show(self) -> None:
        window = self.window
        if window.state() != "normal":
            window.deiconify()
        window.lift()
        window.focus_force()

    def refresh(self) -> None:
        rows, view = self._service.channel_rows(), self._service.view()
        if (rows, view) == (self._rows, self._view):
            return
        self._rows, self._view = rows, view
        for row in rows:
            if entry_key(row.entry) not in self.boxes:
                self._add(row)
        if view.openai_usable:
            self.needs_key.pack_forget()
        elif not self.needs_key.winfo_manager():
            self.needs_key.pack(fill="x", pady=(0, self._kit.px(NOTE_GAP)), before=self._privacy)
        offered = [provider for provider in TranslationProvider
                   if provider in BROWSER_PROVIDERS or view.openai_usable]
        self._providers = (None, *offered)
        default = "" if view.provider is None else provider_name(view.provider, view)
        follow = text.FOLLOW_DEFAULT.format(default)
        chosen = {entry_key(row.entry): row.chosen for row in rows}
        values = (follow, *(provider_name(provider, view) for provider in offered))
        for key, box in self.boxes.items():
            provider = chosen.get(key)
            box.configure(values=values)
            box.set(follow if provider is None else provider_name(provider, view))

    def _add(self, row: ChannelRow) -> None:
        key = entry_key(row.entry)
        named = row.entry[0] == NAMED_CHANNEL
        table = self._named_rows if named else self._fixed_rows
        label = self._kit.label(table, row.label, wrap=(self._kit.content_width // 2) - self._kit.px(LABEL_GAP))
        box = self.boxes[key] = ttk.Combobox(table, state="readonly", font=UI_FONT, width=1)
        box.bind("<<ComboboxSelected>>", lambda _event: self._choose(row.entry, box))
        box.bind("<MouseWheel>", self._wheel_over_box)
        box.bind("<FocusIn>", lambda _event: box.after_idle(self._reveal, box))
        if not named:
            self._place(len(self.boxes) - 1, label, box)
            return
        self._named[key] = label
        for index, other in enumerate(sorted(self._named)):
            self._place(index, self._named[other], self.boxes[other])

    def _place(self, index: int, label: tk.Label, box: ttk.Combobox) -> None:
        px = self._kit.px
        label.grid(row=index, column=0, sticky="ew", padx=(0, px(LABEL_GAP)), pady=px(ROW_GAP) // 2)
        box.grid(row=index, column=1, sticky="ew", pady=px(ROW_GAP) // 2)
        box.lift()

    def _choose(self, entry: ChannelEntry, box: ttk.Combobox) -> None:
        box.selection_clear()
        stored = self._service.choose_channel_service(entry, self._providers[box.current()])
        self.status.configure(text="" if stored else text.SETTING_UNSAVED)
        if stored:
            self.status.pack_forget()
        else:
            self.status.pack(side="bottom", fill="x", padx=self._kit.px(PAD), pady=self._kit.px(ROW_GAP),
                             before=self.viewport)
        self._view = None
        self.refresh()

    def _reveal(self, box: ttk.Combobox) -> None:
        viewport = self.viewport
        if not box.winfo_exists() or not viewport.winfo_viewable():
            return
        top = box.winfo_rooty() - viewport.winfo_rooty()
        below = top + box.winfo_height() - viewport.winfo_height()
        if top < 0 or below > 0:
            viewport.yview_moveto((viewport.canvasy(0) + (top if top < 0 else below)) / self._content.winfo_height())

    def _on_wheel(self, event: tk.Event) -> None:
        if event.delta and self.viewport.yview() != (0.0, 1.0):
            self.viewport.yview_scroll(round(-event.delta * STEPS_PER_NOTCH / WHEEL_NOTCH), "units")

    def _wheel_over_box(self, event: tk.Event) -> str:
        self._on_wheel(event)
        return "break"

    def _tick(self) -> None:
        self.refresh()
        self._refresh_job = self.window.after(REFRESH_MS, self._tick)

    def _on_destroy(self, event: tk.Event) -> None:
        if event.widget is self.window and self._refresh_job is not None:
            self.window.after_cancel(self._refresh_job)
            self._refresh_job = None
