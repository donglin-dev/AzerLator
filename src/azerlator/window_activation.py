import ctypes as ct
import os
import tkinter as tk
from ctypes import wintypes as wt

GWL_EXSTYLE = -20
GW_HWNDNEXT = 2
VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
KEY_DOWN = 0x8000
WS_EX_NOACTIVATE = 0x08000000
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
SW_SHOWNOACTIVATE = 4
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE, SWP_NOOWNERZORDER = 0x0001, 0x0002, 0x0010, 0x0200
ONLY_THE_ORDER = SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_NOOWNERZORDER

_user = ct.WinDLL("user32")
_get_style = _user.GetWindowLongPtrW
_get_style.argtypes = [wt.HWND, ct.c_int]
_get_style.restype = wt.LPARAM
_set_style = _user.SetWindowLongPtrW
_set_style.argtypes = [wt.HWND, ct.c_int, wt.LPARAM]
_set_style.restype = wt.LPARAM
_next_window = _user.GetWindow
_next_window.argtypes = [wt.HWND, wt.UINT]
_next_window.restype = wt.HWND
_show_window = _user.ShowWindow
_show_window.argtypes = [wt.HWND, ct.c_int]
_show_window.restype = wt.BOOL
_is_visible = _user.IsWindowVisible
_is_visible.argtypes = [wt.HWND]
_is_visible.restype = wt.BOOL
_set_position = _user.SetWindowPos
_set_position.argtypes = [wt.HWND, wt.HWND, ct.c_int, ct.c_int, ct.c_int, ct.c_int, wt.UINT]
_set_position.restype = wt.BOOL
_foreground = _user.GetForegroundWindow
_foreground.restype = wt.HWND
_set_foreground = _user.SetForegroundWindow
_set_foreground.argtypes = [wt.HWND]
_set_foreground.restype = wt.BOOL
_is_window = _user.IsWindow
_is_window.argtypes = [wt.HWND]
_is_window.restype = wt.BOOL
_window_process = _user.GetWindowThreadProcessId
_window_process.argtypes = [wt.HWND, ct.POINTER(wt.DWORD)]
_window_process.restype = wt.DWORD
_key_state = _user.GetAsyncKeyState
_key_state.argtypes = [ct.c_int]
_key_state.restype = ct.c_short


def keep_inactive_on_click(owner: tk.Misc, path: str) -> None:
    _add_extended_style(owner, path, WS_EX_NOACTIVATE)


def let_clicks_through(owner: tk.Misc, path: str) -> None:
    _add_extended_style(owner, path, WS_EX_NOACTIVATE | WS_EX_LAYERED | WS_EX_TRANSPARENT)


def show_without_activation(owner: tk.Misc, path: str) -> None:
    keep_inactive_on_click(owner, path)
    handle = int(owner.tk.call("wm", "frame", path), 0)
    if handle:
        _show_window(handle, SW_SHOWNOACTIVATE)
    if owner.tk.call("wm", "state", path) != "normal":
        owner.tk.call("wm", "deiconify", path)


def foreground_window() -> int:
    return _foreground() or 0


def restore_foreground(previous: int) -> None:
    current = _foreground() or 0
    if not previous or current == previous or not _is_window(previous):
        return
    if current:
        process = wt.DWORD()
        _window_process(current, ct.byref(process))
        if process.value != os.getpid():
            return
    _set_foreground(previous)


def _add_extended_style(owner: tk.Misc, path: str, flags: int) -> None:
    handle = int(owner.tk.call("wm", "frame", path), 0)
    if not handle:
        return
    style = _get_style(handle, GWL_EXSTYLE)
    if style & flags != flags:
        _set_style(handle, GWL_EXSTYLE, style | flags)


def window_below(handle: int) -> int:
    below = _next_window(handle, GW_HWNDNEXT)
    while below and not _is_visible(below):
        below = _next_window(below, GW_HWNDNEXT)
    return below or 0


def keep_below(handle: int, above: int) -> None:
    if window_below(above) != handle:
        _set_position(handle, above, 0, 0, 0, 0, ONLY_THE_ORDER)


def mouse_pressed() -> bool:
    return any(_key_state(button) & KEY_DOWN for button in (VK_LBUTTON, VK_RBUTTON))
