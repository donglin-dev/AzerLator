import ctypes as ct
import re
from ctypes import wintypes as wt
from enum import Enum
from time import monotonic, sleep
from typing import Protocol

from azerlator.chat_source import InputState
from azerlator.wow_capture import WindowsCapture, WindowsScreen

MAX_CHAT_LENGTH = 255
FRONT_TIMEOUT = 1.0
STATE_TIMEOUT = 1.0
POLL_INTERVAL = 0.02
WHITESPACE = re.compile(r"\s+")
VK_RETURN, SCAN_RETURN = 0x0D, 0x1C
VK_CONTROL, SCAN_CONTROL = 0x11, 0x1D
VK_V, SCAN_V = 0x56, 0x2F
VK_ESCAPE, SCAN_ESCAPE = 0x1B, 0x01
MODIFIER_KEYS = (0x10, 0x11, 0x12, 0x5B, 0x5C)
TYPING_KEYS = (0x08, 0x09, 0x0D, 0x1B, 0x20, 0x25, 0x26, 0x27, 0x28, *range(0x30, 0x3A), *range(0x41, 0x5B), *range(0x60, 0x70),
               *range(0xBA, 0xC1), *range(0xDB, 0xE0), 0xE2)
KEY_DOWN = 0x8000
KEYEVENTF_KEYUP = 0x0002
INPUT_KEYBOARD = 1
SW_RESTORE = 9


class PasteOutcome(Enum):
    PASTED = "pasted"
    TOO_LONG = "too_long"
    NO_GAME_WINDOW = "no_game_window"
    FOREGROUND_FAILED = "foreground_failed"
    AUTO_PASTE_OFF = "auto_paste_off"
    CHAT_HAS_TEXT = "chat_has_text"
    OTHER_INPUT = "other_input"
    STATE_UNKNOWN = "state_unknown"
    CHAT_NOT_OPENED = "chat_not_opened"


def prepare_reply_text(text: str) -> str:
    return WHITESPACE.sub(" ", text).strip()


class GameWindow(Protocol):
    def find(self) -> int | None: ...
    def bring_to_front(self, window: int, timeout: float) -> bool: ...
    def is_foreground(self, window: int) -> bool: ...
    def modifiers_held(self) -> bool: ...
    def keys_held(self) -> bool: ...
    def read_input_state(self, window: int, timeout: float) -> InputState | None: ...
    def press_enter(self) -> None: ...
    def press_escape(self) -> None: ...
    def press_paste(self) -> None: ...


def paste_into_game(game: GameWindow, auto_paste: bool, *, front_timeout: float = FRONT_TIMEOUT,
                    state_timeout: float = STATE_TIMEOUT) -> PasteOutcome:
    window = game.find()
    if window is None:
        return PasteOutcome.NO_GAME_WINDOW
    if not game.bring_to_front(window, front_timeout):
        return PasteOutcome.FOREGROUND_FAILED
    if not auto_paste:
        return PasteOutcome.AUTO_PASTE_OFF
    state = game.read_input_state(window, state_timeout)
    if state in (InputState.CHAT_TEXT, InputState.OPEN_COMMAND):
        return PasteOutcome.CHAT_HAS_TEXT
    if state is InputState.OTHER:
        return PasteOutcome.OTHER_INPUT
    if state is None:
        return PasteOutcome.STATE_UNKNOWN
    if state is InputState.NONE:
        if not may_press(game, window):
            return PasteOutcome.FOREGROUND_FAILED
        game.press_enter()
        if not wait_for_state(game, window, InputState.CHAT_EMPTY, state_timeout):
            return PasteOutcome.CHAT_NOT_OPENED
    if not may_press(game, window):
        return PasteOutcome.FOREGROUND_FAILED
    game.press_paste()
    return PasteOutcome.PASTED


def may_press(game: GameWindow, window: int) -> bool:
    return game.is_foreground(window) and not game.modifiers_held()


def wait_for_state(game: GameWindow, window: int, wanted: InputState, timeout: float) -> bool:
    deadline = monotonic() + timeout
    while True:
        if game.read_input_state(window, max(0.0, deadline - monotonic())) is wanted:
            return True
        if monotonic() >= deadline:
            return False
        sleep(POLL_INTERVAL)


class _KeyboardInput(ct.Structure):
    _fields_ = [("vk", wt.WORD), ("scan", wt.WORD), ("flags", wt.DWORD), ("time", wt.DWORD),
                ("extra", ct.c_size_t)]


class _MouseInput(ct.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("data", wt.DWORD), ("flags", wt.DWORD), ("time", wt.DWORD),
                ("extra", ct.c_size_t)]


class _InputUnion(ct.Union):
    _fields_ = [("keyboard", _KeyboardInput), ("mouse", _MouseInput)]


class _Input(ct.Structure):
    _fields_ = [("type", wt.DWORD), ("value", _InputUnion)]


def _key(vk: int, scan: int, up: bool) -> _Input:
    return _Input(INPUT_KEYBOARD, _InputUnion(keyboard=_KeyboardInput(vk, scan, KEYEVENTF_KEYUP if up else 0, 0, 0)))


class WindowsGameWindow:
    def __init__(self, capture: WindowsCapture | None = None, screen: WindowsScreen | None = None):
        self._screen = screen
        self._capture = capture
        user = ct.WinDLL("user32")
        self._foreground = user.GetForegroundWindow
        self._foreground.restype = wt.HWND
        self._set_foreground = user.SetForegroundWindow
        self._set_foreground.argtypes = [wt.HWND]
        self._is_iconic = user.IsIconic
        self._is_iconic.argtypes = [wt.HWND]
        self._show_window = user.ShowWindow
        self._show_window.argtypes = [wt.HWND, ct.c_int]
        self._key_state = user.GetAsyncKeyState
        self._key_state.restype = ct.c_short
        self._send_input = user.SendInput
        self._send_input.argtypes = [wt.UINT, ct.POINTER(_Input), ct.c_int]
        self._send_input.restype = wt.UINT

    def _windows_screen(self) -> WindowsScreen:
        if self._screen is None:
            self._screen = WindowsScreen()
        return self._screen

    def _block_capture(self) -> WindowsCapture:
        if self._capture is None:
            self._capture = WindowsCapture(self._windows_screen())
        return self._capture

    def find(self) -> int | None:
        windows = self._windows_screen().wow_windows()
        return windows[0] if len(windows) == 1 else None

    def bring_to_front(self, window: int, timeout: float) -> bool:
        if self._is_iconic(window):
            self._show_window(window, SW_RESTORE)
        self._set_foreground(window)
        deadline = monotonic() + timeout
        while not self.is_foreground(window):
            if monotonic() >= deadline:
                return False
            sleep(POLL_INTERVAL)
        return True

    def is_foreground(self, window: int) -> bool:
        return self._foreground() == window

    def modifiers_held(self) -> bool:
        return any(self._key_state(key) & KEY_DOWN for key in MODIFIER_KEYS)

    def keys_held(self) -> bool:
        return any(self._key_state(key) & KEY_DOWN for key in MODIFIER_KEYS + TYPING_KEYS)

    def read_input_state(self, window: int, timeout: float) -> InputState | None:
        deadline = monotonic() + timeout
        while True:
            reading = self._block_capture().read_block(None)
            if reading.status == "ok" and reading.snapshot is not None:
                return reading.snapshot.input_state
            if reading.status in ("legacy", "newer") or monotonic() >= deadline:
                return None
            sleep(POLL_INTERVAL)

    def press_enter(self) -> None:
        self._send(_key(VK_RETURN, SCAN_RETURN, False), _key(VK_RETURN, SCAN_RETURN, True))

    def press_escape(self) -> None:
        self._send(_key(VK_ESCAPE, SCAN_ESCAPE, False), _key(VK_ESCAPE, SCAN_ESCAPE, True))

    def press_paste(self) -> None:
        self._send(_key(VK_CONTROL, SCAN_CONTROL, False), _key(VK_V, SCAN_V, False),
                   _key(VK_V, SCAN_V, True), _key(VK_CONTROL, SCAN_CONTROL, True))

    def _send(self, *keys: _Input) -> None:
        events = (_Input * len(keys))(*keys)
        self._send_input(len(keys), events, ct.sizeof(_Input))
