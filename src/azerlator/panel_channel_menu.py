import tkinter as tk
from collections.abc import Callable
from time import monotonic
from tkinter import ttk

from azerlator.chat_source import SCOPED_CHANNELS, ChatMessage
from azerlator.panel_saved_settings import SavedSettings
from azerlator.panel_text import channel_label, text
from azerlator.panel_widgets import MENU_CLICK_POLL_MS, heading, label
from azerlator.settings import SELECTABLE_CHANNELS
from azerlator.theme import (
    CHANNEL_COLORS,
    FRAME_DARK,
    FRAME_LIGHT,
    NOTE,
    NOTE_FONT,
    PARCHMENT,
    RULE,
    swatch,
)
from azerlator.window_activation import keep_inactive_on_click, mouse_pressed
from azerlator.window_placement import WindowBounds, overlaps_any, screens, to_physical

MENU_LINGER = 1.5


class ChannelMenu:
    def __init__(
        self, root: tk.Tk, saved: SavedSettings, kai: str, whispers: tk.BooleanVar, *,
        button: ttk.Button,
        header: tk.Toplevel,
        block_zones: Callable[[], tuple[WindowBounds, ...]],
        toggle_whispers: Callable[[], None],
    ) -> None:
        self._root = root
        self._saved = saved
        self._state = saved.state
        self._button = button
        self._header = header
        self._block_zones = block_zones
        self.types: dict[str, tk.BooleanVar] = {}
        self.type_buttons: dict[str, ttk.Checkbutton] = {}
        self.name_frames: dict[str, tk.Frame] = {}
        self._names: dict[tuple[str, str], tk.BooleanVar] = {}
        self.name_buttons: dict[tuple[str, str], ttk.Checkbutton] = {}
        self._left_at: float | None = None
        self._press_seen = False
        self._poll: str | None = None
        self._swatches: dict[str, tk.PhotoImage] = {}
        menu = self.window = tk.Toplevel(root, bg=FRAME_DARK)
        menu.withdraw()
        menu.title(text.CHANNEL_MENU_TITLE)
        menu.overrideredirect(True)
        menu.attributes("-topmost", True)
        menu.protocol("WM_DELETE_WINDOW", self.close)
        menu.bind("<Map>", lambda event: keep_inactive_on_click(menu, str(menu)) if event.widget is menu else None)
        edge = tk.Frame(menu, bg=FRAME_LIGHT)
        edge.pack(fill="both", expand=True, padx=2, pady=2)
        content = tk.Frame(edge, bg=PARCHMENT, padx=10, pady=8)
        content.pack(fill="both", expand=True, padx=1, pady=1)
        heading(content, text.CHANNEL_MENU_HEADING, kai).pack(fill="x", pady=(0, 4))
        grid = tk.Frame(content, bg=PARCHMENT)
        grid.pack(fill="x")
        for index, channel in enumerate(SELECTABLE_CHANNELS):
            item = tk.Frame(grid, bg=PARCHMENT)
            item.grid(row=index // 2, column=index % 2, sticky="nw", padx=(0, 14))
            self._type_button(item, channel).pack(anchor="w")
            if channel in SCOPED_CHANNELS:
                names = tk.Frame(item, bg=PARCHMENT)
                names.pack(fill="x", padx=(20, 0))
                self.name_frames[channel] = names
        for key in self._state.settings.live_channel_names:
            self._add_name(key)
        tk.Frame(content, bg=RULE, height=1).pack(fill="x", pady=6)
        ttk.Checkbutton(content, text=text.CHANNEL_MENU_WHISPERS, variable=whispers,
                        command=toggle_whispers).pack(anchor="w")
        label(content, text.CHANNEL_MENU_NOTE, color=NOTE, face=NOTE_FONT).pack(anchor="w", pady=(4, 0))
        button.configure(command=self.toggle)
        root.bind_all("<ButtonPress-1>", self._close_on_click, add="+")

    def _swatch(self, channel: str) -> tk.PhotoImage:
        if channel not in self._swatches:
            self._swatches[channel] = swatch(self._root, CHANNEL_COLORS[channel])
        return self._swatches[channel]

    def _type_button(self, parent: tk.Frame, channel: str) -> ttk.Checkbutton:
        variable = tk.BooleanVar(parent, value=channel in self._state.settings.live_channels)
        button = ttk.Checkbutton(parent, text=channel_label(channel), variable=variable, image=self._swatch(channel),
                                 compound="left", command=lambda: self._toggle_type(channel))
        self.types[channel] = variable
        self.type_buttons[channel] = button
        return button

    def toggle(self) -> None:
        menu = self.window
        if menu.state() != "withdrawn":
            self.close()
            return
        menu.update_idletasks()
        button = self._button
        root = self._root
        x = max(root.winfo_x(), min(button.winfo_rootx(), root.winfo_x() + root.winfo_width() - menu.winfo_reqwidth()))
        y = self._header.winfo_rooty() + self._header.winfo_height()
        block_zones = self._block_zones()
        if block_zones:
            below = WindowBounds(x, y, menu.winfo_reqwidth(), menu.winfo_reqheight())
            if overlaps_any([to_physical(below, screens())], block_zones):
                y = self._header.winfo_rooty() - below.height
        menu.geometry(f"+{x}+{y}")
        menu.deiconify()
        menu.lift()
        self._left_at = None
        self._press_seen = mouse_pressed()
        self._poll = self._root.after(MENU_CLICK_POLL_MS, self._close_on_outside_press)

    def close(self) -> None:
        self._left_at = None
        if self._poll is not None:
            self._root.after_cancel(self._poll)
            self._poll = None
        if self.window.state() != "withdrawn":
            self.window.withdraw()

    def bounds(self) -> WindowBounds | None:
        menu = self.window
        if menu.state() == "withdrawn":
            return None
        return WindowBounds(menu.winfo_x(), menu.winfo_y(), menu.winfo_width(), menu.winfo_height())

    def _close_on_click(self, event: tk.Event) -> None:
        widget = event.widget
        if not isinstance(widget, tk.Misc) or widget is self._button:
            return
        if widget.winfo_toplevel() is not self.window:
            self.close()

    def _close_on_outside_press(self) -> None:
        self._poll = None
        if self.window.state() == "withdrawn":
            return
        pressed = mouse_pressed()
        if pressed and not self._press_seen and not self._pointer_over():
            self.close()
            return
        self._press_seen = pressed
        self._poll = self._root.after(MENU_CLICK_POLL_MS, self._close_on_outside_press)

    def _pointer_over(self) -> bool:
        x, y = self._root.winfo_pointerxy()
        return any(widget.winfo_rootx() <= x < widget.winfo_rootx() + widget.winfo_width()
                   and widget.winfo_rooty() <= y < widget.winfo_rooty() + widget.winfo_height()
                   for widget in (self.window, self._button))

    def watch(self) -> None:
        if self.window.state() == "withdrawn":
            return
        if self._pointer_over():
            self._left_at = None
        elif self._left_at is None:
            self._left_at = monotonic()
        elif monotonic() - self._left_at > MENU_LINGER:
            self.close()

    def discover_names(self, messages: list[ChatMessage]) -> None:
        for message in messages:
            if message.channel in self.name_frames and message.channel_scope:
                self._add_name((message.channel, message.channel_scope))

    def _add_name(self, key: tuple[str, str]) -> None:
        if key in self.name_buttons:
            return
        frame = self.name_frames[key[0]]
        variable = tk.BooleanVar(frame)
        button = ttk.Checkbutton(frame, text=key[1], variable=variable, image=self._swatch(key[0]), compound="left",
                                 command=lambda: self._toggle_name(key))
        button.pack(anchor="w")
        self._names[key] = variable
        self.name_buttons[key] = button
        self._sync_names()

    def _toggle_type(self, channel: str) -> None:
        chosen = tuple(item for item in SELECTABLE_CHANNELS if self.types[item].get())
        if not self._saved.persist(live_channels=chosen):
            self.types[channel].set(channel in self._state.settings.live_channels)
        self._sync_names()

    def _toggle_name(self, key: tuple[str, str]) -> None:
        names = tuple(name for name in self._state.settings.live_channel_names if name != key)
        self._saved.persist(live_channel_names=(*names, key) if self._names[key].get() else names)
        self._sync_names()

    def _sync_names(self) -> None:
        settings = self._state.settings
        for key, button in self.name_buttons.items():
            whole = key[0] in settings.live_channels
            self._names[key].set(whole or key in settings.live_channel_names)
            button.state(["disabled" if whole else "!disabled"])
