from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from queue import SimpleQueue

from azerlator.mouse_hook import (
    WM_LBUTTONDOWN,
    WM_LBUTTONUP,
    WM_MOUSEWHEEL,
    MouseInput,
)
from azerlator.window_placement import WindowBounds

WHEEL_NOTCH = 120


class LinkKind(StrEnum):
    NAME = "name"
    CHANNEL = "channel"


@dataclass(frozen=True)
class ClickTarget:
    bounds: WindowBounds
    order: int
    kind: LinkKind


@dataclass(frozen=True)
class MouseLayout:
    overlay: int
    game: int
    area: WindowBounds
    targets: tuple[ClickTarget, ...]


@dataclass(frozen=True)
class WheelTurned:
    delta: int


@dataclass(frozen=True)
class LinkClicked:
    order: int
    kind: LinkKind


type TakenEvent = WheelTurned | LinkClicked


class MouseFilter:
    def __init__(
        self, *, right_held: Callable[[], bool], reaches_overlay: Callable[[int, int, int, int], bool],
        overlay_responds: Callable[[], bool], events: SimpleQueue | None = None,
    ) -> None:
        self._right_held = right_held
        self._reaches_overlay = reaches_overlay
        self._overlay_responds = overlay_responds
        self._press_taken = False
        self.layout: MouseLayout | None = None
        self.events = events if events is not None else SimpleQueue()

    def forget_press(self) -> None:
        self._press_taken = False

    def decide(self, mouse: MouseInput) -> bool:
        if mouse.message == WM_LBUTTONUP:
            taken, self._press_taken = self._press_taken, False
            return taken
        if mouse.message == WM_LBUTTONDOWN:
            self._press_taken = False
        elif mouse.message != WM_MOUSEWHEEL:
            return False
        layout = self.layout
        if layout is None or not layout.area.contains(mouse.x, mouse.y) or not self._overlay_responds():
            return False
        if mouse.message == WM_MOUSEWHEEL:
            if not self._reaches_overlay(layout.overlay, layout.game, mouse.x, mouse.y):
                return False
            self.events.put(WheelTurned(mouse.wheel_delta))
            return True
        target = next((target for target in layout.targets if target.bounds.contains(mouse.x, mouse.y)), None)
        if target is None or self._right_held() or not self._reaches_overlay(
                layout.overlay, layout.game, mouse.x, mouse.y):
            return False
        self._press_taken = True
        self.events.put(LinkClicked(target.order, target.kind))
        return True


def wheel_lines(pending: int, delta: int) -> tuple[int, int]:
    total = pending + delta
    notches = int(total / WHEEL_NOTCH)
    return -notches, total - notches * WHEEL_NOTCH
