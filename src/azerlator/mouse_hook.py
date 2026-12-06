import ctypes as ct
import logging
from collections import deque
from collections.abc import Callable
from ctypes import wintypes as wt
from dataclasses import dataclass
from threading import Event, Thread
from time import perf_counter_ns

from azerlator.window_placement import PER_MONITOR_AWARE_V2

WH_MOUSE_LL = 14
WM_QUIT = 0x0012
WM_ASKED = 0x8001
GA_ROOT = 2
GW_HWNDNEXT = 2
VK_RBUTTON = 0x02
KEY_DOWN = 0x8000
WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP = 0x0200, 0x0201, 0x0202
WM_RBUTTONDOWN, WM_MOUSEWHEEL, WM_MOUSEHWHEEL = 0x0204, 0x020A, 0x020E
WHEEL_MESSAGES = frozenset({WM_MOUSEWHEEL, WM_MOUSEHWHEEL})
START_TIMEOUT = 1.0
STOP_TIMEOUT = 1.0
KEPT_TIMINGS = 4096

logger = logging.getLogger(__name__)


class MSLLHOOKSTRUCT(ct.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ct.c_size_t)]


_HookProc = ct.WINFUNCTYPE(wt.LPARAM, ct.c_int, wt.WPARAM, wt.LPARAM)
_user = ct.WinDLL("user32", use_last_error=True)
_kernel = ct.WinDLL("kernel32")
_set_hook = _user.SetWindowsHookExW
_set_hook.argtypes = [ct.c_int, _HookProc, wt.HINSTANCE, wt.DWORD]
_set_hook.restype = wt.HHOOK
_remove_hook = _user.UnhookWindowsHookEx
_remove_hook.argtypes = [wt.HHOOK]
_remove_hook.restype = wt.BOOL
_call_next = _user.CallNextHookEx
_call_next.argtypes = [wt.HHOOK, ct.c_int, wt.WPARAM, wt.LPARAM]
_call_next.restype = wt.LPARAM
_get_message = _user.GetMessageW
_get_message.argtypes = [ct.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
_get_message.restype = ct.c_int
_peek_message = _user.PeekMessageW
_peek_message.argtypes = [ct.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT, wt.UINT]
_peek_message.restype = wt.BOOL
_post_thread_message = _user.PostThreadMessageW
_post_thread_message.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
_post_thread_message.restype = wt.BOOL
_set_dpi_context = _user.SetThreadDpiAwarenessContext
_set_dpi_context.argtypes = [ct.c_void_p]
_set_dpi_context.restype = ct.c_void_p
_window_at = _user.WindowFromPoint
_window_at.argtypes = [wt.POINT]
_window_at.restype = wt.HWND
_ancestor = _user.GetAncestor
_ancestor.argtypes = [wt.HWND, wt.UINT]
_ancestor.restype = wt.HWND
_next_window = _user.GetWindow
_next_window.argtypes = [wt.HWND, wt.UINT]
_next_window.restype = wt.HWND
_key_state = _user.GetAsyncKeyState
_key_state.argtypes = [ct.c_int]
_key_state.restype = ct.c_short
_module_handle = _kernel.GetModuleHandleW
_module_handle.argtypes = [wt.LPCWSTR]
_module_handle.restype = wt.HMODULE


@dataclass(frozen=True)
class MouseInput:
    message: int
    x: int
    y: int
    wheel_delta: int = 0


@dataclass(frozen=True)
class HookSummary:
    count: int
    p99_us: int
    max_us: int


class HookTimings:
    def __init__(self) -> None:
        self._recent: deque[int] = deque(maxlen=KEPT_TIMINGS)
        self._count = 0
        self._longest = 0

    def record(self, nanoseconds: int) -> None:
        self._recent.append(nanoseconds)
        self._count += 1
        self._longest = max(self._longest, nanoseconds)

    def summary(self) -> HookSummary:
        ordered = sorted(self._recent.copy())
        p99 = ordered[(len(ordered) * 99 + 99) // 100 - 1] if ordered else 0
        return HookSummary(self._count, p99 // 1000, self._longest // 1000)


class LowLevelMouseHook:
    def __init__(self, decide: Callable[[MouseInput], bool], *,
                 on_asked: Callable[[int], None] = lambda _number: None) -> None:
        self._decide = decide
        self._on_asked = on_asked
        self.timings = HookTimings()
        self._procedure = _HookProc(self._callback)
        self._thread: Thread | None = None
        self._ready = Event()
        self._installed = False
        self._error_logged = False

    @property
    def running(self) -> bool:
        return self._thread is not None

    def start(self) -> bool:
        if self._thread is not None:
            return True
        self._ready = Event()
        self._installed = False
        thread = self._thread = Thread(target=self._run, args=(self._ready,), name="azerlator-mouse", daemon=True)
        thread.start()
        if self._ready.wait(START_TIMEOUT) and self._installed:
            return True
        self.stop()
        return False

    def stop(self) -> None:
        thread, self._thread = self._thread, None
        if thread is None or thread.native_id is None:
            return
        _post_thread_message(thread.native_id, WM_QUIT, 0, 0)
        thread.join(STOP_TIMEOUT)
        if thread.is_alive():
            logger.warning("The mouse hook thread did not stop in time")

    def ask(self, number: int) -> bool:
        thread = self._thread
        return thread is not None and bool(_post_thread_message(thread.native_id, WM_ASKED, number, 0))

    def _run(self, ready: Event) -> None:
        message = wt.MSG()
        _peek_message(ct.byref(message), None, 0, 0, 0)
        _set_dpi_context(PER_MONITOR_AWARE_V2)
        hook = _set_hook(WH_MOUSE_LL, self._procedure, _module_handle(None), 0)
        if not hook:
            logger.warning("The mouse hook could not be installed: error %d", ct.get_last_error())
            ready.set()
            return
        self._installed = True
        ready.set()
        try:
            while _get_message(ct.byref(message), None, 0, 0) > 0:
                if message.message == WM_ASKED:
                    self._on_asked(message.wParam)
        finally:
            _remove_hook(hook)

    def _callback(self, code: int, message: int, data: int) -> int:
        if code >= 0 and self._takes(message, data):
            return 1
        return _call_next(None, code, message, data)

    def _takes(self, message: int, data: int) -> bool:
        info = MSLLHOOKSTRUCT.from_address(data)
        delta = ct.c_short(info.mouseData >> 16).value if message in WHEEL_MESSAGES else 0
        started = perf_counter_ns()
        try:
            return bool(self._decide(MouseInput(message, info.pt.x, info.pt.y, delta)))
        except Exception:
            if not self._error_logged:
                self._error_logged = True
                logger.exception("Deciding about a mouse event failed")
            return False
        finally:
            self.timings.record(perf_counter_ns() - started)


def covered_at(overlay: int, x: int, y: int) -> bool:
    previous = _set_dpi_context(PER_MONITOR_AWARE_V2)
    try:
        window = _ancestor(_window_at(wt.POINT(x, y)), GA_ROOT)
    finally:
        _set_dpi_context(previous)
    if window == overlay:
        return False
    while window:
        window = _next_window(window, GW_HWNDNEXT)
        if window == overlay:
            return True
    return False


def right_button_held() -> bool:
    return bool(_key_state(VK_RBUTTON) & KEY_DOWN)
