import ctypes as ct
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from ctypes import wintypes as wt
from enum import Enum
from time import monotonic, sleep
from typing import Protocol

from azerlator import __version__
from azerlator.chat_source import InputState, MessageOrigin
from azerlator.game_paste import (
    FRONT_TIMEOUT,
    POLL_INTERVAL,
    STATE_TIMEOUT,
    GameWindow,
    may_press,
    wait_for_state,
)
from azerlator.overlay_mouse import LinkKind

CLICKABLE_CHANNELS = frozenset({
    "party", "raid", "instance", "guild", "officer", "general", "trade", "channel", "community",
})
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
NO_HISTORY_FORMAT = "ExcludeClipboardContentFromMonitorProcessing"
CLIPBOARD_ATTEMPTS = 10
CLIPBOARD_RETRY_SECONDS = 0.02


class OpenOutcome(Enum):
    OPENED = "opened"
    NO_GAME_WINDOW = "no_game_window"
    FOREGROUND_FAILED = "foreground_failed"
    KEYS_HELD = "keys_held"
    OTHER_INPUT = "other_input"
    STATE_UNKNOWN = "state_unknown"
    CHAT_NOT_CLEARED = "chat_not_cleared"
    CHAT_NOT_OPENED = "chat_not_opened"
    CLIPBOARD_FAILED = "clipboard_failed"
    PASTE_NOT_SEEN = "paste_not_seen"


class ClipboardBusy(Exception):
    pass


class Clipboard(Protocol):
    def read_text(self) -> str | None: ...
    def write_text(self, text: str) -> bool: ...
    def clear(self) -> bool: ...


def open_command(origin: MessageOrigin, kind: LinkKind) -> str:
    return f"/azerlator open {origin.session:016x} {origin.sequence} {origin.sender_check:08x} {kind.value}"


def supports_open(addon_version: tuple[int, int, int] | None) -> bool:
    return addon_version is not None and addon_version >= tuple(int(part) for part in __version__.split("."))


def open_chat_in_game(game: GameWindow, clipboard: Clipboard, command: str, *, front_timeout: float = FRONT_TIMEOUT,
                      state_timeout: float = STATE_TIMEOUT) -> OpenOutcome:
    window = game.find()
    if window is None:
        return OpenOutcome.NO_GAME_WINDOW
    if not game.bring_to_front(window, front_timeout):
        return OpenOutcome.FOREGROUND_FAILED
    if not _keys_released(game, state_timeout):
        return OpenOutcome.KEYS_HELD
    state = game.read_input_state(window, state_timeout)
    if state is None:
        return OpenOutcome.STATE_UNKNOWN
    if state is InputState.OTHER:
        return OpenOutcome.OTHER_INPUT

    def press(key: Callable[[], None]) -> bool:
        if not may_press(game, window):
            return False
        key()
        return True

    if state in (InputState.CHAT_TEXT, InputState.OPEN_COMMAND):
        if not press(game.press_escape):
            return OpenOutcome.FOREGROUND_FAILED
        if not wait_for_state(game, window, InputState.NONE, state_timeout):
            return OpenOutcome.CHAT_NOT_CLEARED
    if state is not InputState.CHAT_EMPTY:
        if not press(game.press_enter):
            return OpenOutcome.FOREGROUND_FAILED
        if not wait_for_state(game, window, InputState.CHAT_EMPTY, state_timeout):
            return OpenOutcome.CHAT_NOT_OPENED
    with _borrowed(clipboard, command) as ready:
        if not ready:
            return OpenOutcome.CLIPBOARD_FAILED
        if not press(game.press_paste):
            return OpenOutcome.FOREGROUND_FAILED
        if not wait_for_state(game, window, InputState.OPEN_COMMAND, state_timeout):
            return OpenOutcome.PASTE_NOT_SEEN
        return OpenOutcome.OPENED if press(game.press_enter) else OpenOutcome.FOREGROUND_FAILED


def _keys_released(game: GameWindow, timeout: float) -> bool:
    deadline = monotonic() + timeout
    while game.keys_held():
        if monotonic() >= deadline:
            return False
        sleep(POLL_INTERVAL)
    return True


@contextmanager
def _borrowed(clipboard: Clipboard, command: str) -> Iterator[bool]:
    try:
        kept = clipboard.read_text()
    except ClipboardBusy:
        yield False
        return
    try:
        yield clipboard.write_text(command) and _holds(clipboard, command)
    finally:
        if _holds(clipboard, command):
            if kept is None:
                clipboard.clear()
            else:
                clipboard.write_text(kept)


def _holds(clipboard: Clipboard, command: str) -> bool:
    try:
        return clipboard.read_text() == command
    except ClipboardBusy:
        return False


class WindowsClipboard:
    def __init__(self) -> None:
        user, kernel = ct.WinDLL("user32"), ct.WinDLL("kernel32")
        self._open = user.OpenClipboard
        self._open.argtypes = [wt.HWND]
        self._close = user.CloseClipboard
        self._empty = user.EmptyClipboard
        self._available = user.IsClipboardFormatAvailable
        self._available.argtypes = [wt.UINT]
        self._get = user.GetClipboardData
        self._get.argtypes = [wt.UINT]
        self._get.restype = wt.HANDLE
        self._set = user.SetClipboardData
        self._set.argtypes = [wt.UINT, wt.HANDLE]
        self._set.restype = wt.HANDLE
        self._allocate = kernel.GlobalAlloc
        self._allocate.argtypes = [wt.UINT, ct.c_size_t]
        self._allocate.restype = wt.HGLOBAL
        self._lock = kernel.GlobalLock
        self._lock.argtypes = [wt.HGLOBAL]
        self._lock.restype = wt.LPVOID
        self._unlock = kernel.GlobalUnlock
        self._unlock.argtypes = [wt.HGLOBAL]
        self._free = kernel.GlobalFree
        self._free.argtypes = [wt.HGLOBAL]
        register = user.RegisterClipboardFormatW
        register.argtypes = [wt.LPCWSTR]
        self._no_history = register(NO_HISTORY_FORMAT)

    def read_text(self) -> str | None:
        with self._opened() as opened:
            if not opened:
                raise ClipboardBusy
            handle = self._get(CF_UNICODETEXT)
            address = self._lock(handle) if handle else None
            if not address:
                return None
            try:
                return ct.wstring_at(address)
            finally:
                self._unlock(handle)

    def write_text(self, text: str) -> bool:
        with self._opened() as opened:
            return bool(opened and self._empty() and self._put(CF_UNICODETEXT, text.encode("utf-16-le") + bytes(2))
                        and self._put(self._no_history, bytes(4)))

    def clear(self) -> bool:
        with self._opened() as opened:
            return bool(opened and self._empty())

    def hidden_from_history(self) -> bool:
        return bool(self._available(self._no_history))

    def _put(self, kind: int, data: bytes) -> bool:
        memory = self._allocate(GMEM_MOVEABLE, len(data))
        address = self._lock(memory) if memory else None
        if not address:
            return False
        ct.memmove(address, data, len(data))
        self._unlock(memory)
        if self._set(kind, memory):
            return True
        self._free(memory)
        return False

    @contextmanager
    def _opened(self) -> Iterator[bool]:
        opened = False
        for attempt in range(CLIPBOARD_ATTEMPTS):
            if attempt:
                sleep(CLIPBOARD_RETRY_SECONDS)
            opened = bool(self._open(None))
            if opened:
                break
        try:
            yield opened
        finally:
            if opened:
                self._close()
