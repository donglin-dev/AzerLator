import ctypes as ct
import time
from ctypes import wintypes as wt

MUTEX_NAME = "Local\\AzerLator.Instance"
EVENT_NAME = "Local\\AzerLator.Show"
QUIT_EVENT_NAME = "Local\\AzerLator.Quit"
SYNCHRONIZE = 0x00100000
QUIT_POLL_SECONDS = 0.1
ERROR_ALREADY_EXISTS = 183
WAIT_OBJECT_0 = 0
ASFW_ANY = 0xFFFFFFFF

_kernel = ct.WinDLL("kernel32", use_last_error=True)
_create_mutex = _kernel.CreateMutexW
_create_mutex.argtypes = [ct.c_void_p, wt.BOOL, wt.LPCWSTR]
_create_mutex.restype = wt.HANDLE
_open_mutex = _kernel.OpenMutexW
_open_mutex.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
_open_mutex.restype = wt.HANDLE
_create_event = _kernel.CreateEventW
_create_event.argtypes = [ct.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR]
_create_event.restype = wt.HANDLE
_set_event = _kernel.SetEvent
_set_event.argtypes = [wt.HANDLE]
_set_event.restype = wt.BOOL
_wait = _kernel.WaitForSingleObject
_wait.argtypes = [wt.HANDLE, wt.DWORD]
_wait.restype = wt.DWORD
_close = _kernel.CloseHandle
_close.argtypes = [wt.HANDLE]
_close.restype = wt.BOOL
_allow_set_foreground = ct.WinDLL("user32").AllowSetForegroundWindow
_allow_set_foreground.argtypes = [wt.DWORD]
_allow_set_foreground.restype = wt.BOOL


def allow_foreground() -> None:
    _allow_set_foreground(ASFW_ANY)


class InstanceLock:
    def __init__(self, mutex: int, event: int, quit_event: int) -> None:
        self._handles = [mutex, event, quit_event]
        self._event = event
        self._quit_event = quit_event

    def show_requested(self) -> bool:
        return bool(self._handles) and _wait(self._event, 0) == WAIT_OBJECT_0

    def quit_requested(self) -> bool:
        return bool(self._handles) and _wait(self._quit_event, 0) == WAIT_OBJECT_0

    def close(self) -> None:
        while self._handles:
            _close(self._handles.pop())


def create_event_or_raise(name: str) -> int:
    event = _create_event(None, False, False, name)
    if not event:
        raise ct.WinError(ct.get_last_error())
    return event


def acquire(
    *, mutex_name: str = MUTEX_NAME, event_name: str = EVENT_NAME, quit_event_name: str = QUIT_EVENT_NAME
) -> InstanceLock | None:
    event = create_event_or_raise(event_name)
    try:
        quit_event = create_event_or_raise(quit_event_name)
    except OSError:
        _close(event)
        raise
    mutex = _create_mutex(None, False, mutex_name)
    existed = ct.get_last_error() == ERROR_ALREADY_EXISTS
    if not mutex:
        error = ct.get_last_error()
        _close(quit_event)
        _close(event)
        raise ct.WinError(error)
    if existed:
        allow_foreground()
        _set_event(event)
        _close(mutex)
        _close(quit_event)
        _close(event)
        return None
    return InstanceLock(mutex, event, quit_event)


def instance_running(mutex_name: str) -> bool:
    mutex = _open_mutex(SYNCHRONIZE, False, mutex_name)
    if not mutex:
        return False
    _close(mutex)
    return True


def request_quit(
    *, mutex_name: str = MUTEX_NAME, quit_event_name: str = QUIT_EVENT_NAME, timeout: float = 10.0
) -> bool:
    if not instance_running(mutex_name):
        return True
    quit_event = create_event_or_raise(quit_event_name)
    try:
        _set_event(quit_event)
        deadline = time.monotonic() + timeout
        while instance_running(mutex_name):
            if time.monotonic() >= deadline:
                return False
            time.sleep(QUIT_POLL_SECONDS)
        return True
    finally:
        _close(quit_event)
