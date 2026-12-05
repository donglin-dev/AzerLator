import re
import tkinter as tk
from collections.abc import Callable
from time import monotonic

from azerlingo.block_presence import BlockPresence, Presence
from azerlingo.panel_saved_settings import SavedSettings
from azerlingo.panel_text import text
from azerlingo.window_activation import show_without_activation
from azerlingo.window_placement import (
    WindowBounds,
    avoid_zones,
    overlaps_any,
    screens,
    to_logical,
    to_physical,
)
from azerlingo.wow_capture import BlockReading, Corner

MIN_WIDTH, MIN_HEIGHT = 320, 200
GEOMETRY = re.compile(r"(\d+)x(\d+)\+?(-?\d+)\+?(-?\d+)")
INCOMPATIBLE_STATES = frozenset({Presence.LEGACY, Presence.NEWER})


def incompatible_note(state: Presence) -> str | None:
    if state is Presence.LEGACY:
        return text.LEGACY_NOTE
    if state is Presence.NEWER:
        return text.NEWER_NOTE
    return None


class Placement:
    def __init__(
        self, root: tk.Tk, saved: SavedSettings, *,
        show_addon_version: Callable[[BlockReading, Presence], None],
        close_menus: Callable[[], None],
        hide_companions: Callable[[], None],
        menu_bounds: Callable[[], WindowBounds | None],
    ) -> None:
        self._root = root
        self._saved = saved
        self._show_addon_version = show_addon_version
        self._close_menus = close_menus
        self._hide_companions = hide_companions
        self._menu_bounds = menu_bounds
        self.presence = BlockPresence()
        self.block_zones: tuple[WindowBounds, ...] = ()
        self._covered = False
        self._dragging = False
        self._avoid_checked: tuple[WindowBounds, tuple[WindowBounds, ...]] | None = None
        self._window_bounds: WindowBounds | None = None

    def remember_bounds(self) -> None:
        root = self._root
        self._window_bounds = WindowBounds(root.winfo_x(), root.winfo_y(), root.winfo_width(), root.winfo_height())

    def bind_drag(self, widget: tk.Canvas, *, resize: bool = False) -> None:
        root = self._root
        start_x = start_y = start_width = start_height = 0

        def begin(event: tk.Event) -> None:
            nonlocal start_x, start_y, start_width, start_height
            self._dragging = True
            self._close_menus()
            start_x = event.x_root - root.winfo_x()
            start_y = event.y_root - root.winfo_y()
            start_width = root.winfo_width() - event.x_root
            start_height = root.winfo_height() - event.y_root

        def move(event: tk.Event) -> None:
            if resize:
                width = max(MIN_WIDTH, start_width + event.x_root)
                height = max(MIN_HEIGHT, start_height + event.y_root)
                root.geometry(f"{width}x{height}")
            else:
                root.geometry(f"+{event.x_root - start_x}+{event.y_root - start_y}")

        widget.bind("<ButtonPress-1>", begin)
        widget.bind("<B1-Motion>", move)
        widget.bind("<ButtonRelease-1>", lambda _event: self._finish_drag())

    def _finish_drag(self) -> None:
        self._dragging = False
        self.save_window()
        self._avoid_checked = None
        self.avoid_block()

    def save_window(self) -> None:
        root = self._root
        root.update_idletasks()
        if root.winfo_ismapped():
            self.remember_bounds()
        self._saved.save_window(self._window_bounds)

    def follow_block(self, read_block: Callable[[Corner | None], BlockReading]) -> None:
        presence = self.presence
        reading = read_block(presence.corner)
        if reading.zones and reading.zones != self.block_zones:
            self.block_zones = reading.zones
            self._avoid_checked = None
        state = presence.update(reading, dragging=self._dragging, now_ms=round(monotonic() * 1000))
        if reading.status == "ok" and reading.game_in_front and not self._dragging:
            self._covered = self._game_windows_cover(reading)
        elif state is not Presence.SHOWN:
            self._covered = False
        self._show_addon_version(reading, state)
        self._set_visible(state in INCOMPATIBLE_STATES or (state is Presence.SHOWN and not self._covered))
        self.avoid_block()

    def _game_windows_cover(self, reading: BlockReading) -> bool:
        if not self._saved.state.settings.yield_to_game_windows or reading.snapshot is None:
            return False
        windows = reading.snapshot.game_windows
        if windows is None:
            return True
        client = reading.client
        if not windows or client is None:
            return False
        areas = [WindowBounds(client.x + window.x, client.y + window.y, window.width, window.height)
                 for window in windows]
        screen_list = screens()
        panel = [to_physical(self._root_bounds(), screen_list)]
        menu = self._menu_bounds()
        if menu is not None:
            panel.append(to_physical(menu, screen_list))
        return overlaps_any(panel, areas)

    def _root_bounds(self) -> WindowBounds:
        root = self._root
        if root.winfo_ismapped():
            return WindowBounds(root.winfo_x(), root.winfo_y(), root.winfo_width(), root.winfo_height())
        if self._window_bounds is not None:
            return self._window_bounds
        match = GEOMETRY.fullmatch(root.geometry())
        if match is None:
            return WindowBounds(root.winfo_x(), root.winfo_y(), root.winfo_width(), root.winfo_height())
        width, height, x, y = (int(value) for value in match.groups())
        return WindowBounds(x, y, width, height)

    def _set_visible(self, visible: bool) -> None:
        root = self._root
        shown = root.state() != "withdrawn"
        if visible and not shown:
            show_without_activation(root, str(root))
        elif not visible and shown:
            self._close_menus()
            root.withdraw()
            self._hide_companions()

    def avoid_block(self) -> None:
        if not self.block_zones or self._dragging or self._root.state() == "withdrawn":
            return
        bounds = self._root_bounds()
        if (bounds, self.block_zones) == self._avoid_checked:
            return
        self._avoid_checked = (bounds, self.block_zones)
        screen_list = screens()
        physical = to_physical(bounds, screen_list)
        if not overlaps_any([physical], self.block_zones):
            return
        areas = [screen.physical_work for screen in screen_list]
        if not areas:
            return
        area = max(areas, key=physical.overlap)
        moved = to_logical(avoid_zones(physical, self.block_zones, area), screen_list)
        self._root.geometry(f"+{moved.x}+{moved.y}")
        self._root.update_idletasks()
        self.save_window()
