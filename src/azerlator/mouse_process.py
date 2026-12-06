import json
import logging
import subprocess
import sys
from collections.abc import Callable
from queue import SimpleQueue
from threading import Thread
from time import monotonic

from azerlator import runtime
from azerlator.mouse_helper import (
    OVERLAY_SILENCE_SECONDS,
    event_from_line,
    layout_to_json,
    write_lines,
)
from azerlator.mouse_hook import HookSummary
from azerlator.overlay_mouse import MouseLayout, TakenEvent

HELPER_ARGUMENT = "--mouse-helper"
MAX_RESTARTS = 3
PING_SECONDS = 1.0
RESTART_PAUSE = 2.0
FIRST_SILENCE_SECONDS = 15.0
LONGEST_COUNTED_PAUSE = 0.5
CLOSE_TIMEOUT = 1.0

logger = logging.getLogger(__name__)


def helper_command() -> list[str]:
    if runtime.is_frozen():
        return [sys.executable, HELPER_ARGUMENT]
    return [sys.executable, "-P", "-m", "azerlator.mouse_helper"]


class _Helper:
    def __init__(self, command: list[str], events: SimpleQueue[TakenEvent]) -> None:
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        self.installed = False
        self.summary: HookSummary | None = None
        self.answered = 0
        self.asked = 0
        self._events = events
        self._outbox: SimpleQueue[str | None] = SimpleQueue()
        self._threads = [Thread(target=self._write, name="azerlator-mouse-write", daemon=True),
                         Thread(target=self._read, name="azerlator-mouse-read", daemon=True)]
        for thread in self._threads:
            thread.start()

    def send(self, **message: object) -> None:
        self._outbox.put(json.dumps(message))

    def ask(self) -> None:
        self.asked += 1
        self.send(ping=self.asked)

    def _write(self) -> None:
        write_lines(iter(self._outbox.get, None), self.process.stdin)
        try:
            self.process.stdin.close()
        except OSError:
            return

    def _read(self) -> None:
        with self.process.stdout as replies:
            try:
                for line in replies:
                    self._receive(json.loads(line))
            except (OSError, ValueError, KeyError, TypeError):
                logger.warning("The mouse helper sent something unreadable; ending it")
                self.process.kill()

    def _receive(self, message: dict) -> None:
        event = event_from_line(message)
        if event is not None:
            self._events.put(event)
        if "installed" in message:
            self.installed = message["installed"]
            if not self.installed:
                logger.warning("The mouse helper could not install its hook")
        if "timings" in message:
            self.installed = False
            summary = HookSummary(*message["timings"])
            self.summary = summary
            logger.info("Mouse hook removed: %d events, p99 %d us, longest %d us",
                        summary.count, summary.p99_us, summary.max_us)
        if "pong" in message:
            self.answered = message["pong"]

    def end(self, timeout: float) -> None:
        self._outbox.put(None)
        try:
            self.process.wait(timeout)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        for thread in self._threads:
            thread.join(CLOSE_TIMEOUT)


class MouseProcess:
    def __init__(
        self, *, command: Callable[[], list[str]] = helper_command, clock: Callable[[], float] = monotonic,
        silence: float = OVERLAY_SILENCE_SECONDS, first_silence: float = FIRST_SILENCE_SECONDS,
        restart_pause: float = RESTART_PAUSE,
    ) -> None:
        self.events: SimpleQueue[TakenEvent] = SimpleQueue()
        self._command = command
        self._clock = clock
        self._silence = silence
        self._first_silence = first_silence
        self._restart_pause = restart_pause
        self._launched_at = float("-inf")
        self._helper: _Helper | None = None
        self._layout: MouseLayout | None = None
        self._wanted = False
        self._closed = False
        self._failures = 0
        self._asked_at = 0.0
        self._checked_at = 0.0
        self._waited = 0.0

    @property
    def installed(self) -> bool:
        return self._wanted and self._helper is not None and self._helper.installed

    @property
    def helper_id(self) -> int | None:
        return self._helper.process.pid if self._helper is not None else None

    @property
    def given_up(self) -> bool:
        return self._failures > MAX_RESTARTS

    @property
    def summary(self) -> HookSummary | None:
        return self._helper.summary if self._helper is not None else None

    def start(self) -> None:
        if self._wanted or self._closed:
            return
        self._wanted = True
        if self._helper is None:
            self._launch()
        else:
            self._helper.send(hook=True)

    def stop(self) -> None:
        if not self._wanted:
            return
        self._wanted = False
        if self._helper is not None:
            self._helper.send(hook=False)

    def publish(self, layout: MouseLayout | None) -> None:
        if layout == self._layout:
            return
        self._layout = layout
        if self._helper is not None:
            self._helper.send(layout=layout_to_json(layout))

    def check(self) -> None:
        now = self._clock()
        helper = self._helper
        if helper is None:
            if self._wanted:
                self._launch()
            return
        pause, self._checked_at = min(now - self._checked_at, LONGEST_COUNTED_PAUSE), now
        if helper.process.poll() is not None:
            self._fail("exited")
        elif helper.answered != helper.asked:
            self._waited += pause
            if self._waited > (self._silence if helper.answered else self._first_silence):
                self._fail("stopped answering")
        elif now - self._asked_at >= PING_SECONDS:
            self._ask(helper, now)

    def close(self) -> None:
        self._closed = True
        self._wanted = False
        helper, self._helper = self._helper, None
        if helper is not None:
            helper.end(CLOSE_TIMEOUT)

    def _launch(self) -> None:
        now = self._clock()
        if self.given_up or now - self._launched_at < self._restart_pause:
            return
        self._launched_at = now
        try:
            helper = self._helper = _Helper(self._command(), self.events)
        except OSError:
            self._failures += 1
            logger.warning("The mouse helper could not be started", exc_info=True)
            return
        helper.send(layout=layout_to_json(self._layout), hook=True)
        self._checked_at = now
        self._ask(helper, now)

    def _ask(self, helper: _Helper, now: float) -> None:
        self._asked_at = now
        self._waited = 0.0
        helper.ask()

    def _fail(self, what: str) -> None:
        helper, self._helper = self._helper, None
        self._failures += 1
        logger.warning("The mouse helper %s; failure %d, %s", what, self._failures,
                       "not starting it again" if self.given_up else "starting it again when needed")
        if helper is not None:
            helper.process.kill()
            helper.end(CLOSE_TIMEOUT)
