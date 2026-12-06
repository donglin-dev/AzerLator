import tkinter as tk
from collections.abc import Callable
from queue import Empty

from azerlator import window_placement
from azerlator.mouse_process import MouseProcess
from azerlator.overlay_mouse import (
    ClickTarget,
    LinkClicked,
    MouseLayout,
    TakenEvent,
    WheelTurned,
)
from azerlator.panel_live_page import LivePage
from azerlator.panel_state import PanelState, View
from azerlator.window_placement import to_physical

DRAIN_MS = 16


class OverlayMouse:
    def __init__(
        self, root: tk.Tk, live_page: LivePage, state: PanelState, mouse: MouseProcess | None,
        on_click: Callable[[LinkClicked], None], game_handle: Callable[[], int | None],
    ) -> None:
        self._root = root
        self._live_page = live_page
        self._state = state
        self._mouse = mouse
        self._on_click = on_click
        self._game_handle = game_handle
        self._game: int | None = None
        self._layout_changed = True
        self._poll: str | None = None
        self.screens = window_placement.screens
        live_page.on_layout_changed = self.layout_changed

    def layout_changed(self) -> None:
        self._layout_changed = True

    def sync(self) -> None:
        if self._mouse is None:
            return
        wanted = bool(self._root.winfo_ismapped()) and self._state.view == View.LIVE
        if wanted and self._poll is None:
            self._take_events()
            self._layout_changed = True
            self._mouse.start()
            self._poll = self._root.after(DRAIN_MS, self._drain)
        elif not wanted and self._poll is not None:
            self._root.after_cancel(self._poll)
            self._poll = None
            self._mouse.publish(None)
            self._mouse.stop()

    def shutdown(self) -> None:
        if self._poll is not None:
            self._root.after_cancel(self._poll)
            self._poll = None
        if self._mouse is not None:
            self._mouse.close()

    def _drain(self) -> None:
        self._poll = self._root.after(DRAIN_MS, self._drain)
        self._mouse.check()
        for event in self._take_events():
            if isinstance(event, WheelTurned):
                self._live_page.turn_wheel(event.delta)
            else:
                self._on_click(event)
        game = self._game_handle()
        if self._layout_changed or game != self._game:
            self._game = game
            self._layout_changed = False
            self._mouse.publish(self._layout(game))

    def _take_events(self) -> list[TakenEvent]:
        events = []
        while True:
            try:
                events.append(self._mouse.events.get_nowait())
            except Empty:
                return events

    def _layout(self, game: int | None) -> MouseLayout | None:
        if game is None or not self._live_page.has_messages():
            return None
        screens = self.screens()
        return MouseLayout(
            int(self._root.tk.call("wm", "frame", str(self._root)), 0),
            game,
            to_physical(self._live_page.text_area(), screens),
            tuple(ClickTarget(to_physical(target.bounds, screens), target.order, target.kind)
                  for target in self._live_page.click_targets()),
        )
