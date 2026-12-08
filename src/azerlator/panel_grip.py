import tkinter as tk
from collections.abc import Callable

from azerlator.panel_live_page import LivePage, show_at, withdraw
from azerlator.panel_state import PanelState, View
from azerlator.panel_text import text
from azerlator.theme import LIVE_BACKDROP
from azerlator.window_activation import keep_below, keep_inactive_on_click
from azerlator.window_placement import WindowBounds

GRIP_AREA_SIDE = 26
LOWEST_CLICKABLE_ALPHA = 1 / 255


class GripArea:
    def __init__(self, root: tk.Tk, state: PanelState, live_page: LivePage, *,
                 bind_resize: Callable[[tk.Misc], None]) -> None:
        self._root = root
        self._state = state
        self._live_page = live_page
        window = self.window = tk.Toplevel(root, bg=LIVE_BACKDROP, cursor="size_nw_se")
        window.withdraw()
        window.title(text.GRIP_TITLE)
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        window.attributes("-alpha", LOWEST_CLICKABLE_ALPHA)
        window.bind("<Map>", lambda _event: keep_inactive_on_click(window, str(window)))
        window.bind("<MouseWheel>", lambda event: live_page.turn_wheel(event.delta))
        bind_resize(window)

    def sync(self) -> None:
        root = self._root
        if not root.winfo_ismapped() or self._state.view != View.LIVE:
            withdraw(self.window)
            return
        show_at(self.window, WindowBounds(root.winfo_rootx() + root.winfo_width() - GRIP_AREA_SIDE,
                                          root.winfo_rooty() + root.winfo_height() - GRIP_AREA_SIDE,
                                          GRIP_AREA_SIDE, GRIP_AREA_SIDE))
        keep_below(self._handle(self.window), self._handle(self._lowest_shown()))

    def _lowest_shown(self) -> tk.Tk | tk.Toplevel:
        page = self._live_page
        if page.window.state() == "withdrawn":
            return self._root
        return page.window if page.backdrop.state() == "withdrawn" else page.backdrop

    def _handle(self, window: tk.Tk | tk.Toplevel) -> int:
        return int(self._root.tk.call("wm", "frame", str(window)), 0)
