import ctypes as ct
import json
import msvcrt
import os
import sys
from collections.abc import Callable, Iterable
from ctypes import wintypes as wt
from dataclasses import astuple
from queue import SimpleQueue
from threading import Thread
from time import monotonic
from typing import BinaryIO

from azerlator.mouse_hook import LowLevelMouseHook, reaches_overlay, right_button_held
from azerlator.overlay_mouse import (
    ClickTarget,
    LinkClicked,
    LinkKind,
    MouseFilter,
    MouseLayout,
    TakenEvent,
    WheelTurned,
)
from azerlator.window_placement import WindowBounds

OVERLAY_SILENCE_SECONDS = 3.0
STD_INPUT_HANDLE = -10
STD_OUTPUT_HANDLE = -11


def layout_to_json(layout: MouseLayout | None) -> dict | None:
    if layout is None:
        return None
    return {"overlay": layout.overlay, "game": layout.game, "area": astuple(layout.area),
            "targets": [[*astuple(target.bounds), target.order, target.kind.value] for target in layout.targets]}


def layout_from_json(data: dict | None) -> MouseLayout | None:
    if data is None:
        return None
    return MouseLayout(data["overlay"], data["game"], WindowBounds(*data["area"]), tuple(
        ClickTarget(WindowBounds(*bounds), order, LinkKind(kind)) for *bounds, order, kind in data["targets"]))


def event_line(event: TakenEvent) -> str:
    if isinstance(event, WheelTurned):
        return json.dumps({"wheel": event.delta})
    return json.dumps({"click": [event.order, event.kind.value]})


def event_from_line(message: dict) -> TakenEvent | None:
    if "wheel" in message:
        return WheelTurned(message["wheel"])
    if "click" in message:
        order, kind = message["click"]
        return LinkClicked(order, LinkKind(kind))
    return None


def write_lines(lines: Iterable[str], stream: BinaryIO) -> None:
    try:
        for line in lines:
            stream.write(line.encode("ascii") + b"\n")
            stream.flush()
    except (OSError, ValueError):
        return


class Lease:
    def __init__(self, clock: Callable[[], float] = monotonic) -> None:
        self._clock = clock
        self._until = float("-inf")

    def renew(self) -> None:
        self._until = self._clock() + OVERLAY_SILENCE_SECONDS

    def held(self) -> bool:
        return self._clock() < self._until


class Helper:
    def __init__(self) -> None:
        self.outbox: SimpleQueue[str | TakenEvent] = SimpleQueue()
        self._lease = Lease()
        self._filter = MouseFilter(right_held=right_button_held, reaches_overlay=reaches_overlay,
                                   overlay_responds=self._lease.held, events=self.outbox)
        self._hook: LowLevelMouseHook | None = None

    def lines(self) -> Iterable[str]:
        while True:
            item = self.outbox.get()
            yield item if isinstance(item, str) else event_line(item)

    def obey(self, message: dict) -> None:
        self._lease.renew()
        if "layout" in message:
            self._filter.layout = layout_from_json(message["layout"])
        if "hook" in message:
            self._switch_hook(message["hook"])
        if "ping" in message and (self._hook is None or not self._hook.ask(message["ping"])):
            self._answer(message["ping"])

    def _switch_hook(self, wanted: bool) -> None:
        if wanted and self._hook is None:
            self._filter.forget_press()
            hook = LowLevelMouseHook(self._filter.decide, on_asked=self._answer)
            installed = hook.start()
            self._hook = hook if installed else None
            self._send(installed=installed)
        elif not wanted and self._hook is not None:
            hook, self._hook = self._hook, None
            hook.stop()
            self._send(timings=astuple(hook.timings.summary()))

    def _answer(self, number: int) -> None:
        self._send(pong=number)

    def _send(self, **message: object) -> None:
        self.outbox.put(json.dumps(message))


def standard_stream(which: int, flags: int, mode: str) -> BinaryIO:
    get_handle = ct.WinDLL("kernel32").GetStdHandle
    get_handle.argtypes = [wt.DWORD]
    get_handle.restype = wt.HANDLE
    return os.fdopen(msvcrt.open_osfhandle(get_handle(which & 0xFFFFFFFF) or 0, flags), mode)


def serve(requests: BinaryIO, replies: BinaryIO) -> int:
    helper = Helper()
    Thread(target=write_lines, args=(helper.lines(), replies), daemon=True).start()
    try:
        for line in requests:
            helper.obey(json.loads(line))
    except (ValueError, KeyError, TypeError):
        return 1
    return 0


def main() -> int:
    try:
        requests = standard_stream(STD_INPUT_HANDLE, os.O_RDONLY, "rb")
        replies = standard_stream(STD_OUTPUT_HANDLE, 0, "wb")
    except OSError:
        return 2
    os._exit(serve(requests, replies))


if __name__ == "__main__":
    sys.exit(main())
