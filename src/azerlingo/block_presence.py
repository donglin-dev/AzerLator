from collections.abc import Callable
from enum import Enum

from azerlingo.chat_source import ChatSnapshot
from azerlingo.wow_capture import BlockReading, Corner

HIDE_AFTER_MS = 1000
WAIT_INTERVAL_MS = 500
SHOWN_INTERVAL_MS = 140


class Presence(Enum):
    WAITING = "waiting"
    SHOWN = "shown"
    LEGACY = "legacy"
    NEWER = "newer"


INCOMPATIBLE = {"legacy": Presence.LEGACY, "newer": Presence.NEWER}


class BlockPresence:
    def __init__(self) -> None:
        self.state = Presence.WAITING
        self.corner: Corner | None = None
        self._missing_since: int | None = None
        self._incompatible_seen: str | None = None

    def update(self, reading: BlockReading, *, dragging: bool, now_ms: int) -> Presence:
        seen_before = self._incompatible_seen
        if reading.status != "background":
            self._incompatible_seen = reading.status if reading.status in INCOMPATIBLE else None
        if reading.status == "ok":
            self.state = Presence.SHOWN
            self.corner = reading.corner
            self._missing_since = None
        elif reading.status in INCOMPATIBLE:
            if reading.status == seen_before:
                self.state = INCOMPATIBLE[reading.status]
                self._missing_since = None
        elif dragging or reading.status == "background":
            self._missing_since = None
        elif reading.status == "missing" and self.state is not Presence.WAITING:
            if self._missing_since is None:
                self._missing_since = now_ms
            elif now_ms - self._missing_since >= HIDE_AFTER_MS:
                self.state = Presence.WAITING
                self._missing_since = None
        return self.state

    def interval_ms(self) -> int:
        return SHOWN_INTERVAL_MS if self.state is Presence.SHOWN else WAIT_INTERVAL_MS


class BlockReader:
    def __init__(self, read_block: Callable[[Corner | None], BlockReading]) -> None:
        self._read_block = read_block
        self._snapshot: ChatSnapshot | None = None

    def __call__(self, prefer: Corner | None) -> BlockReading:
        reading = self._read_block(prefer)
        self._snapshot = reading.snapshot
        return reading

    def snapshot(self) -> ChatSnapshot | None:
        return self._snapshot
