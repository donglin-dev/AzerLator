import ctypes
import logging
import threading
from collections.abc import Callable, Sequence
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

from azerlator.desktop_text import text

logger = logging.getLogger(__name__)

WM_NULL = 0x0000
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_USER = 0x0400
TRAY_CALLBACK_MESSAGE = WM_USER + 1

MF_STRING = 0x0000
MF_GRAYED = 0x0001
MF_SEPARATOR = 0x0800

TPM_RIGHTBUTTON = 0x0002
TPM_RETURNCMD = 0x0100

NIM_ADD = 0
NIM_DELETE = 2
NIF_MESSAGE = 0x01
NIF_ICON = 0x02
NIF_TIP = 0x04

IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
SM_CXSMICON = 49
SM_CYSMICON = 50

STOP_TIMEOUT_SECONDS = 5.0
START_TIMEOUT_SECONDS = 10.0
TIP_CAPACITY = 127


@dataclass(frozen=True)
class MenuItem:
    label: str
    action: Callable[[], None] | None = None
    default: bool = False
    separator_before: bool = False


@dataclass(frozen=True)
class MenuEntry:
    command_id: int
    label: str
    flags: int
    separator_before: bool
    default: bool


def menu_items(
    version: str,
    *,
    open_window: Callable[[], None],
    open_logs: Callable[[], None],
    quit: Callable[[], None],
) -> tuple[MenuItem, ...]:
    return (
        MenuItem(text.TRAY_OPEN_WINDOW, open_window, default=True),
        MenuItem(text.TRAY_OPEN_LOGS, open_logs),
        MenuItem(f"AzerLator {version}", None, separator_before=True),
        MenuItem(text.TRAY_QUIT, quit, separator_before=True),
    )


def tooltip(version: str) -> str:
    return f"AzerLator {version}"


def notification_action(lparam: int) -> str | None:
    message = lparam & 0xFFFF
    if message == WM_LBUTTONUP:
        return "activate"
    if message == WM_RBUTTONUP:
        return "menu"
    return None


class ClickTracker:
    def __init__(self) -> None:
        self._skip_release = False

    def action(self, lparam: int) -> str | None:
        message = lparam & 0xFFFF
        if message == WM_LBUTTONDOWN:
            self._skip_release = False
        elif message == WM_LBUTTONDBLCLK:
            self._skip_release = True
        elif message == WM_LBUTTONUP and self._skip_release:
            self._skip_release = False
            return None
        return notification_action(lparam)


def _win_error(what: str) -> OSError:
    code = ctypes.get_last_error()
    if code == 0:
        return OSError(f"{what} failed")
    return ctypes.WinError(code)


def menu_entries(items: Sequence[MenuItem]) -> tuple[MenuEntry, ...]:
    return tuple(
        MenuEntry(
            command_id=index,
            label=item.label,
            flags=MF_STRING if item.action is not None else MF_STRING | MF_GRAYED,
            separator_before=item.separator_before,
            default=item.default,
        )
        for index, item in enumerate(items, start=1)
    )


def default_command_id(entries: Sequence[MenuEntry]) -> int | None:
    for entry in entries:
        if entry.default:
            return entry.command_id
    return None


class _WndClass(ctypes.Structure):
    pass


class _NotifyIconData(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uTimeoutOrVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", ctypes.c_byte * 16),
        ("hBalloonIcon", wintypes.HICON),
    ]


LRESULT = ctypes.c_ssize_t
_WndProc = ctypes.WINFUNCTYPE(
    LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
)

_WndClass._fields_ = [
    ("style", wintypes.UINT),
    ("lpfnWndProc", _WndProc),
    ("cbClsExtra", ctypes.c_int),
    ("cbWndExtra", ctypes.c_int),
    ("hInstance", wintypes.HINSTANCE),
    ("hIcon", wintypes.HICON),
    ("hCursor", wintypes.HANDLE),
    ("hbrBackground", wintypes.HBRUSH),
    ("lpszMenuName", wintypes.LPCWSTR),
    ("lpszClassName", wintypes.LPCWSTR),
]


def _load_apis() -> tuple[ctypes.WinDLL, ctypes.WinDLL, ctypes.WinDLL]:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE

    shell32.Shell_NotifyIconW.argtypes = [
        wintypes.DWORD,
        ctypes.POINTER(_NotifyIconData),
    ]
    shell32.Shell_NotifyIconW.restype = wintypes.BOOL

    user32.RegisterClassW.argtypes = [ctypes.POINTER(_WndClass)]
    user32.RegisterClassW.restype = wintypes.ATOM
    user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
    user32.UnregisterClassW.restype = wintypes.BOOL
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HWND,
        wintypes.HMENU,
        wintypes.HINSTANCE,
        wintypes.LPVOID,
    ]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.DestroyWindow.restype = wintypes.BOOL
    user32.DefWindowProcW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    user32.DefWindowProcW.restype = LRESULT
    user32.GetMessageW.argtypes = [
        ctypes.POINTER(wintypes.MSG),
        wintypes.HWND,
        wintypes.UINT,
        wintypes.UINT,
    ]
    user32.GetMessageW.restype = ctypes.c_int
    user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.TranslateMessage.restype = wintypes.BOOL
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.DispatchMessageW.restype = LRESULT
    user32.PostMessageW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    user32.PostMessageW.restype = wintypes.BOOL
    user32.PostQuitMessage.argtypes = [ctypes.c_int]
    user32.PostQuitMessage.restype = None
    user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
    user32.RegisterWindowMessageW.restype = wintypes.UINT
    user32.LoadImageW.argtypes = [
        wintypes.HINSTANCE,
        wintypes.LPCWSTR,
        wintypes.UINT,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    user32.LoadImageW.restype = wintypes.HANDLE
    user32.DestroyIcon.argtypes = [wintypes.HICON]
    user32.DestroyIcon.restype = wintypes.BOOL
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    user32.CreatePopupMenu.argtypes = []
    user32.CreatePopupMenu.restype = wintypes.HMENU
    user32.DestroyMenu.argtypes = [wintypes.HMENU]
    user32.DestroyMenu.restype = wintypes.BOOL
    user32.AppendMenuW.argtypes = [
        wintypes.HMENU,
        wintypes.UINT,
        ctypes.c_size_t,
        wintypes.LPCWSTR,
    ]
    user32.AppendMenuW.restype = wintypes.BOOL
    user32.SetMenuDefaultItem.argtypes = [
        wintypes.HMENU,
        wintypes.UINT,
        wintypes.UINT,
    ]
    user32.SetMenuDefaultItem.restype = wintypes.BOOL
    user32.TrackPopupMenu.argtypes = [
        wintypes.HMENU,
        wintypes.UINT,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HWND,
        wintypes.LPVOID,
    ]
    user32.TrackPopupMenu.restype = wintypes.BOOL
    user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    user32.GetCursorPos.restype = wintypes.BOOL
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.restype = wintypes.BOOL
    return user32, shell32, kernel32


class TrayIcon:
    def __init__(
        self,
        icon: Path,
        tooltip: str,
        items: Sequence[MenuItem],
        *,
        on_activate: Callable[[], None],
        post: Callable[[Callable[[], None]], None],
    ) -> None:
        self._icon_path = icon
        self._tooltip = tooltip
        self._items = tuple(items)
        self._entries = menu_entries(self._items)
        self._on_activate = on_activate
        self._post = post
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._start_error: Exception | None = None
        self._hwnd: int | None = None
        self._window_proc = _WndProc(self._handle_message)
        self._class_name = f"AzerLatorTrayWindow{id(self):x}"
        self._taskbar_created = 0
        self._icon_handle: int | None = None
        self._visible = False
        self._clicks = ClickTracker()
        self._apis: tuple[ctypes.WinDLL, ctypes.WinDLL, ctypes.WinDLL] | None = None

    @property
    def visible(self) -> bool:
        return self._visible

    def activate(self) -> None:
        self._post(self._on_activate)

    def run_command(self, command_id: int) -> None:
        if not 1 <= command_id <= len(self._items):
            return
        action = self._items[command_id - 1].action
        if action is not None:
            self._post(action)

    def start(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._ready.clear()
            self._start_error = None
            self._hwnd = None
            thread = threading.Thread(
                target=self._run, name="azerlator-tray", daemon=True
            )
            self._thread = thread
            thread.start()
        if not self._ready.wait(START_TIMEOUT_SECONDS):
            self._forget_if_finished(thread)
            raise RuntimeError("The tray icon timed out while starting")
        if self._start_error is not None:
            thread.join(STOP_TIMEOUT_SECONDS)
            self._forget_if_finished(thread)
            raise RuntimeError("Could not start the tray icon") from self._start_error

    def stop(self) -> None:
        with self._lock:
            thread = self._thread
            hwnd = self._hwnd
        if thread is None:
            return
        if hwnd is not None and self._apis is not None:
            self._apis[0].PostMessageW(hwnd, WM_CLOSE, 0, 0)
        thread.join(STOP_TIMEOUT_SECONDS)
        if thread.is_alive():
            logger.warning("The tray thread did not finish in time")
            return
        self._forget_if_finished(thread)

    def _forget_if_finished(self, thread: threading.Thread) -> None:
        with self._lock:
            if self._thread is thread and not thread.is_alive():
                self._thread = None

    def _run(self) -> None:
        user32 = None
        instance = None
        registered = False
        hwnd = None
        try:
            apis = _load_apis()
            self._apis = apis
            user32, _, kernel32 = apis
            instance = kernel32.GetModuleHandleW(None)
            self._icon_handle = self._load_icon(user32)
            self._taskbar_created = user32.RegisterWindowMessageW("TaskbarCreated")
            window_class = _WndClass()
            window_class.lpfnWndProc = self._window_proc
            window_class.hInstance = instance
            window_class.lpszClassName = self._class_name
            if not user32.RegisterClassW(ctypes.byref(window_class)):
                raise _win_error("Registering the window class")
            registered = True
            hwnd = user32.CreateWindowExW(
                0,
                self._class_name,
                "AzerLator",
                0,
                0,
                0,
                0,
                0,
                None,
                None,
                instance,
                None,
            )
            if not hwnd:
                raise _win_error("Creating the message window")
            self._hwnd = hwnd
            if not self._add_icon():
                logger.warning("The tray icon could not be added yet; it will be added when the taskbar is rebuilt")
        except Exception as error:
            logger.exception("The tray icon failed to start")
            self._start_error = error
            self._teardown(user32, hwnd, instance, registered)
            self._ready.set()
            return
        self._ready.set()
        message = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(message))
                user32.DispatchMessageW(ctypes.byref(message))
        finally:
            self._teardown(user32, hwnd, instance, registered)

    def _teardown(self, user32, hwnd, instance, registered: bool) -> None:
        try:
            if self._visible:
                self._remove_icon()
        finally:
            if user32 is not None:
                if hwnd:
                    user32.DestroyWindow(hwnd)
                if registered:
                    user32.UnregisterClassW(self._class_name, instance)
                if self._icon_handle:
                    user32.DestroyIcon(self._icon_handle)
            self._icon_handle = None
            self._hwnd = None

    def _load_icon(self, user32) -> int:
        width = user32.GetSystemMetrics(SM_CXSMICON)
        height = user32.GetSystemMetrics(SM_CYSMICON)
        handle = user32.LoadImageW(
            None, str(self._icon_path), IMAGE_ICON, width, height, LR_LOADFROMFILE
        )
        if not handle:
            raise _win_error("Loading the icon file")
        return handle

    def _notify_data(self) -> _NotifyIconData:
        data = _NotifyIconData()
        data.cbSize = ctypes.sizeof(_NotifyIconData)
        data.hWnd = self._hwnd
        data.uID = 1
        data.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        data.uCallbackMessage = TRAY_CALLBACK_MESSAGE
        data.hIcon = self._icon_handle
        data.szTip = self._tooltip[:TIP_CAPACITY]
        return data

    def _shell_notify(self, command: int) -> bool:
        shell32 = self._apis[1]
        return bool(
            shell32.Shell_NotifyIconW(command, ctypes.byref(self._notify_data()))
        )

    def _add_icon(self) -> bool:
        added = self._shell_notify(NIM_ADD)
        self._visible = added
        return added

    def _remove_icon(self) -> None:
        if self._shell_notify(NIM_DELETE):
            self._visible = False

    def _handle_message(self, hwnd, message, wparam, lparam):
        user32 = self._apis[0]
        try:
            if message == TRAY_CALLBACK_MESSAGE:
                action = self._clicks.action(lparam)
                if action == "activate":
                    self.activate()
                elif action == "menu":
                    self._show_menu(hwnd)
                return 0
            if message == self._taskbar_created:
                self._add_icon()
                return 0
            if message == WM_CLOSE:
                user32.DestroyWindow(hwnd)
                return 0
            if message == WM_DESTROY:
                try:
                    self._remove_icon()
                finally:
                    user32.PostQuitMessage(0)
                return 0
        except Exception:
            logger.exception("Handling a tray message failed")
            return 0
        return user32.DefWindowProcW(hwnd, message, wparam, lparam)

    def _show_menu(self, hwnd) -> None:
        user32 = self._apis[0]
        menu = user32.CreatePopupMenu()
        if not menu:
            return
        try:
            for entry in self._entries:
                if entry.separator_before:
                    user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
                user32.AppendMenuW(menu, entry.flags, entry.command_id, entry.label)
            default_id = default_command_id(self._entries)
            if default_id is not None:
                user32.SetMenuDefaultItem(menu, default_id, 0)
            point = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(point))
            user32.SetForegroundWindow(hwnd)
            command_id = user32.TrackPopupMenu(
                menu,
                TPM_RIGHTBUTTON | TPM_RETURNCMD,
                point.x,
                point.y,
                0,
                hwnd,
                None,
            )
            user32.PostMessageW(hwnd, WM_NULL, 0, 0)
        finally:
            user32.DestroyMenu(menu)
        if command_id:
            self.run_command(command_id)
