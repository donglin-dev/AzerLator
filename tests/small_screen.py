import ctypes as ct
from contextlib import contextmanager
from ctypes import wintypes as wt

from azerlingo.desktop_window import frame_handle

WM_GETMINMAXINFO = 0x0024
WS_OVERLAPPEDWINDOW = 0x00CF0000
SM_CYSCREEN = 1
SM_CYMAXTRACK = 60
SUBCLASS_IDENTIFIER = 1


class MinMaxInfo(ct.Structure):
    _fields_ = [
        ("reserved", wt.POINT), ("max_size", wt.POINT), ("max_position", wt.POINT),
        ("min_track", wt.POINT), ("max_track", wt.POINT),
    ]


SubclassProcedure = ct.WINFUNCTYPE(
    ct.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM, ct.c_size_t, ct.c_size_t
)
_user32 = ct.WinDLL("user32", use_last_error=True)
_comctl32 = ct.WinDLL("comctl32", use_last_error=True)
_default_procedure = _comctl32.DefSubclassProc
_default_procedure.restype = ct.c_ssize_t
_default_procedure.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
_set_subclass = _comctl32.SetWindowSubclass
_set_subclass.restype = wt.BOOL
_set_subclass.argtypes = [wt.HWND, SubclassProcedure, ct.c_size_t, ct.c_size_t]
_remove_subclass = _comctl32.RemoveWindowSubclass
_remove_subclass.restype = wt.BOOL
_remove_subclass.argtypes = [wt.HWND, SubclassProcedure, ct.c_size_t]
_adjust_rectangle = _user32.AdjustWindowRectEx
_adjust_rectangle.restype = wt.BOOL
_adjust_rectangle.argtypes = [ct.POINTER(wt.RECT), wt.DWORD, wt.BOOL, wt.DWORD]
_system_metric = _user32.GetSystemMetrics
_system_metric.restype = ct.c_int
_system_metric.argtypes = [ct.c_int]


def decoration_height() -> int:
    rectangle = wt.RECT(0, 0, 0, 0)
    if not _adjust_rectangle(ct.byref(rectangle), WS_OVERLAPPEDWINDOW, False, 0):
        raise ct.WinError(ct.get_last_error())
    return rectangle.bottom - rectangle.top


def tallest_window_the_system_gives() -> int:
    return _system_metric(SM_CYMAXTRACK) - decoration_height()


def screen_description(top) -> str:
    return (
        f"screen height {_system_metric(SM_CYSCREEN)}, tallest outer window {_system_metric(SM_CYMAXTRACK)}, "
        f"decoration {decoration_height()}, Tk maximum size {top.maxsize()}"
    )


@contextmanager
def outer_height_limited_to(top, tallest_outer):
    top.update_idletasks()
    handle = frame_handle(top)
    if not handle:
        raise AssertionError("the window has no frame yet")

    @SubclassProcedure
    def limit(window, message, wparam, lparam, _identifier, _data):
        result = _default_procedure(window, message, wparam, lparam)
        if message == WM_GETMINMAXINFO:
            info = ct.cast(lparam, ct.POINTER(MinMaxInfo)).contents
            info.max_track.y = min(info.max_track.y, tallest_outer)
            info.max_size.y = min(info.max_size.y, tallest_outer)
        return result

    if not _set_subclass(handle, limit, SUBCLASS_IDENTIFIER, 0):
        raise ct.WinError(ct.get_last_error())
    try:
        yield tallest_outer - decoration_height()
    finally:
        _remove_subclass(handle, limit, SUBCLASS_IDENTIFIER)
