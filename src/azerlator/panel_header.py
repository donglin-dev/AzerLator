import tkinter as tk
from collections.abc import Callable
from tkinter import font, ttk

from azerlator.panel_state import PanelState, View
from azerlator.panel_text import text
from azerlator.panel_widgets import ignore_close_request
from azerlator.theme import (
    CLEAR,
    ICON,
    IDLE_TABS,
    RULE,
    UI_FONT,
    WOOD,
    pixel_icon,
    status_dot,
)
from azerlator.window_activation import keep_inactive_on_click, show_without_activation

CHAT_VIEWS = (View.LIVE, View.REPLY)


def view_name(view: View) -> str:
    return {View.LIVE: text.VIEW_LIVE, View.REPLY: text.VIEW_REPLY, View.SETTINGS: text.VIEW_SETTINGS}[view]
DRAG_MIN_WIDTH = 20
HEIGHT_STEP = 4
HEADER_PAD = 1
COMPOUND_GAP = 4
GEAR_PIXELS = (
    ".......##.......",
    "..##...##...##..",
    "..###..##..###..",
    "...##########...",
    "..############..",
    "...###....###...",
    "...##......##...",
    "#####......#####",
    "#####......#####",
    "...##......##...",
    "...###....###...",
    "..############..",
    "...##########...",
    "..###..##..###..",
    "..##...##...##..",
    ".......##.......",
)


class Header:
    def __init__(
        self, root: tk.Tk, state: PanelState, *,
        bind_drag: Callable[[tk.Canvas], None],
        show_view: Callable[[View], None],
        toggle_live: Callable[[], None],
        running: Callable[[], bool],
    ) -> None:
        self._root = root
        self._state = state
        self._show_view = show_view
        self._running = running
        self._space = tk.Frame(root, bg=CLEAR, height=26)
        self._space.pack(fill="x")
        header = self.window = tk.Toplevel(root, bg=WOOD)
        header.withdraw()
        header.title(text.HEADER_TITLE)
        header.overrideredirect(True)
        header.attributes("-topmost", True)
        header.attributes("-transparentcolor", CLEAR)
        header.attributes("-alpha", 0.76)
        header.protocol("WM_DELETE_WINDOW", ignore_close_request)
        header.bind("<Map>", self._keep_inactive)
        tk.Frame(header, bg=RULE, height=1).pack(side="bottom", fill="x")

        self.tabs = ttk.Notebook(header, style="Chat.TNotebook")
        for view in CHAT_VIEWS:
            self.tabs.add(tk.Frame(self.tabs, bg=CLEAR), text=view_name(view))
        self.tabs.pack(side="left", anchor="s")
        self.tabs.enable_traversal()
        self._selected_tab = 0
        self.tabs.bind("<<NotebookTabChanged>>", self._tab_changed)
        self.tabs.bind("<Button-1>", self._select_tab_from_settings)

        drag_area = tk.Canvas(header, width=DRAG_MIN_WIDTH, height=23, bg=WOOD, borderwidth=0,
                              highlightthickness=0, cursor="fleur")
        bind_drag(drag_area)
        drag_area.bind("<Configure>", self._draw_drag_handle)
        self._gear = pixel_icon(header, GEAR_PIXELS, ICON)
        self._live_dots = (status_dot(header, on=False), status_dot(header, on=True))
        self.settings_button = ttk.Button(header, text=text.VIEW_SETTINGS, image=self._gear, width=0,
                                          style="Chrome.TButton", command=lambda: show_view(View.SETTINGS))
        self.settings_button.pack(side="right", padx=HEADER_PAD)
        self.live_switch = ttk.Button(header, style="Chrome.TButton", image=self._live_dots[0], compound="left", width=0,
                                      text=text.LIVE_PAUSED, command=toggle_live)
        self.live_switch.pack(side="right", padx=HEADER_PAD)
        self.channel_button = ttk.Button(header, style="Chrome.TButton", text=text.CHANNEL_BUTTON, width=0)
        self.channel_button.pack(side="right", padx=HEADER_PAD)
        drag_area.pack(side="left", fill="both", expand=True)

    def fit(self) -> None:
        live = self._running()
        texts = (text.CHANNEL_BUTTON, text.LIVE_RUNNING if live else text.LIVE_PAUSED)
        measure = font.Font(root=self._root, font=UI_FONT).measure
        widths = [self.tabs.winfo_reqwidth(), self.settings_button.winfo_reqwidth(), DRAG_MIN_WIDTH]
        for button, wanted in zip((self.channel_button, self.live_switch), texts, strict=True):
            gap = COMPOUND_GAP if button is self.live_switch else 0
            current = button.cget("text")
            widths.append(button.winfo_reqwidth() - (measure(current) + gap if current else 0) + measure(wanted) + gap)
        compact = sum(widths) + 6 * HEADER_PAD > self._root.winfo_width()
        wanted = (text.CHANNEL_BUTTON_COMPACT, "", "image") if compact else (*texts, "left")
        self.live_switch.configure(image=self._live_dots[live])
        if (self.channel_button.cget("text"), self.live_switch.cget("text"),
                str(self.live_switch.cget("compound"))) != wanted:
            self.channel_button.configure(text=wanted[0])
            self.live_switch.configure(text=wanted[1], compound=wanted[2])

    def follow_root(self) -> None:
        root = self._root
        self.fit()
        height = -(-self.window.winfo_reqheight() // HEIGHT_STEP) * HEIGHT_STEP
        self._space.configure(height=height)
        self.window.geometry(f"{root.winfo_width()}x{height}+{root.winfo_x()}+{root.winfo_y()}")
        if self.window.state() == "withdrawn":
            show_without_activation(self.window, str(self.window))

    def mark_view(self, view: View) -> None:
        self.settings_button.state(["selected" if view == View.SETTINGS else "!selected"])
        self.tabs.configure(style=IDLE_TABS if view == View.SETTINGS else "Chat.TNotebook")

    def _keep_inactive(self, event: tk.Event) -> None:
        if event.widget == self.window:
            keep_inactive_on_click(self.window, str(self.window))

    def _tab_changed(self, _event: tk.Event) -> None:
        index = self.tabs.index("current")
        if index == self._selected_tab:
            return
        self._selected_tab = index
        if CHAT_VIEWS[index] != self._state.view:
            self._show_view(CHAT_VIEWS[index])

    def _select_tab_from_settings(self, event: tk.Event) -> None:
        if self._state.view != View.SETTINGS:
            return
        try:
            index = self.tabs.index(f"@{event.x},{event.y}")
        except tk.TclError:
            return
        if index == self.tabs.index("current"):
            self._show_view(CHAT_VIEWS[index])

    def _draw_drag_handle(self, event: tk.Event) -> None:
        canvas = event.widget
        canvas.delete("all")
        x, y = event.width // 2, event.height // 2
        half = min(7, max(2, event.width // 2 - 3))
        for offset in (-2, 2):
            canvas.create_line(x - half, y + offset, x + half, y + offset, fill=ICON)
