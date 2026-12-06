import argparse
import ctypes as ct
import json
import subprocess
import sys
import tkinter as tk
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from threading import Event, Thread
from time import monotonic, perf_counter_ns, sleep

from azerlator.game_paste import _Input, _InputUnion, _MouseInput
from azerlator.mouse_hook import HookSummary, HookTimings
from azerlator.mouse_process import MouseProcess
from azerlator.overlay_mouse import MouseLayout
from azerlator.window_placement import WindowBounds
from azerlator.wow_capture import WindowsCapture, WindowsScreen

INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
INJECT_INTERVAL = 0.002
CAPTURE_INTERVAL = 0.02
REDRAW_MS = 140
CHECK_MS = 16
STAGES = 4
HOOK_TIMEOUT = 15.0
ROWS = 80
JSON_BYTES = 50_000
P99_LIMIT_US = 1000
MAX_LIMIT_US = 15000
PROBE_LAYOUT = MouseLayout(0, 0, WindowBounds(0, 0, 400, 300), ())


def write_line(line: str) -> None:
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def within_limits(summary: HookSummary) -> bool:
    return summary.count > 0 and summary.p99_us <= P99_LIMIT_US and summary.max_us <= MAX_LIMIT_US


def added_delay(without_hook: HookSummary, with_hook: HookSummary) -> HookSummary:
    return HookSummary(with_hook.count, max(0, with_hook.p99_us - without_hook.p99_us),
                       max(0, with_hook.max_us - without_hook.max_us))


def inject(seconds: float) -> HookSummary:
    send = ct.WinDLL("user32").SendInput
    send.argtypes = [ct.c_uint, ct.POINTER(_Input), ct.c_int]
    steps = [_Input(INPUT_MOUSE, _InputUnion(mouse=_MouseInput(dx, 0, 0, MOUSEEVENTF_MOVE, 0, 0))) for dx in (1, -1)]
    timings = HookTimings()
    deadline = monotonic() + seconds
    while monotonic() < deadline:
        for step in steps:
            started = perf_counter_ns()
            send(1, ct.byref(step), ct.sizeof(_Input))
            timings.record(perf_counter_ns() - started)
            sleep(INJECT_INTERVAL)
    return timings.summary()


def repeat_until(stop: Event, work: Callable[[], object], interval: float) -> None:
    while not stop.is_set():
        work()
        if interval:
            sleep(interval)


def start_load(stop: Event, parse_interval: float) -> list[Thread]:
    capture = WindowsCapture(WindowsScreen())
    document = json.dumps([{"text": "Looking for more players", "order": number} for number in range(2000)])[:JSON_BYTES]
    document = document[:document.rindex("}") + 1] + "]"
    threads = [
        Thread(target=repeat_until, args=(stop, lambda: capture.read_block(None), CAPTURE_INTERVAL), daemon=True),
        Thread(target=repeat_until, args=(stop, lambda: json.loads(document), parse_interval), daemon=True),
    ]
    for thread in threads:
        thread.start()
    return threads


def redraw(root: tk.Tk, box: tk.Text) -> None:
    box.delete("1.0", "end")
    for row in range(ROWS):
        box.insert("end", f"[Trade] Player{row}: Looking for more players, whisper me for an invite\n")
    root.after(REDRAW_MS, redraw, root, box)


class Probe:
    def __init__(self, root: tk.Tk, mouse: MouseProcess, seconds: float, baseline_seconds: float) -> None:
        self._root = root
        self._mouse = mouse
        self._seconds = seconds
        self._hook_deadline = 0.0
        self._stage = 0
        self.installed_throughout = False
        self.decided: HookSummary | None = None
        self.round_trips: list[HookSummary] = []
        self.problem = "The probe was interrupted"
        self.injector = start_injector(baseline_seconds)

    def watch(self) -> None:
        self._mouse.check()
        step = (self._measure, self._await_hook, self._measure, self._await_timings)[self._stage]
        step()
        if self._stage < STAGES:
            self._root.after(CHECK_MS, self.watch)
        else:
            self._root.destroy()

    def _measure(self) -> None:
        if self.injector.poll() is not None:
            output, _errors = self.injector.communicate()
            self.round_trips.append(HookSummary(**json.loads(output)))
            if len(self.round_trips) == 1:
                self._mouse.start()
            else:
                self.installed_throughout = self._mouse.installed
                self._mouse.stop()
            self._hook_deadline = monotonic() + HOOK_TIMEOUT
            self._stage += 1

    def _await_hook(self) -> None:
        if self._mouse.installed:
            self.injector = start_injector(self._seconds)
            self._stage += 1
        elif monotonic() > self._hook_deadline:
            self.problem = "The mouse hook could not be installed"
            self._stage = STAGES

    def _await_timings(self) -> None:
        self.decided = self._mouse.summary
        if self.decided is not None or monotonic() > self._hook_deadline:
            self._stage += 1


def start_injector(seconds: float) -> subprocess.Popen[str]:
    return subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--inject", "--seconds", str(seconds)],
                            stdout=subprocess.PIPE, text=True)


def run(seconds: float, baseline_seconds: float, parse_interval: float) -> int:
    mouse = MouseProcess()
    mouse.publish(PROBE_LAYOUT)
    stop = Event()
    threads = start_load(stop, parse_interval)
    root = tk.Tk()
    box = tk.Text(root, width=60, height=20)
    box.pack()
    probe = Probe(root, mouse, seconds, baseline_seconds)
    redraw(root, box)
    root.after(CHECK_MS, probe.watch)
    try:
        root.mainloop()
    finally:
        mouse.close()
        stop.set()
        probe.injector.terminate()
        probe.injector.wait()
        for thread in threads:
            thread.join(1)
    decided = probe.decided
    if decided is None or not probe.installed_throughout:
        write_line(probe.problem)
        return 1
    without_hook, with_hook = probe.round_trips
    if decided.count < with_hook.count:
        write_line(f"The hook saw {decided.count} of {with_hook.count} events")
        return 1
    added = added_delay(without_hook, with_hook)
    write_line(f"decide {decided}")
    write_line(f"round trip without hook {without_hook}")
    write_line(f"round trip with hook {with_hook}")
    write_line(f"added by the hook {added}")
    return 0 if within_limits(decided) and within_limits(added) else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--baseline-seconds", type=float, default=10)
    parser.add_argument("--parse-interval", type=float, default=0)
    parser.add_argument("--inject", action="store_true")
    arguments = parser.parse_args()
    if arguments.inject:
        write_line(json.dumps(asdict(inject(arguments.seconds))))
        return 0
    return run(arguments.seconds, arguments.baseline_seconds, arguments.parse_interval)


if __name__ == "__main__":
    sys.exit(main())
