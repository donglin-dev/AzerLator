import base64
import ctypes as ct
import functools
import logging
import queue
import struct
import threading
import tkinter as tk
from collections.abc import Callable
from ctypes import wintypes as wt
from datetime import date
from pathlib import Path
from tkinter import filedialog, font, messagebox, ttk

from azerlator import addon_install, autostart, game_directory, interface_text, runtime
from azerlator.autostart import RunKey
from azerlator.block_presence import Presence
from azerlator.desktop_history import HistoryAccess, HistorySection, WidgetKit
from azerlator.desktop_service import ServiceSection
from azerlator.desktop_state import (
    BlockController,
    BlockSection,
    BlockView,
    ButtonAction,
    ButtonSpec,
    LanguageChoices,
    RunStatus,
    block_texts,
    run_status,
)
from azerlator.desktop_style import StyleSection
from azerlator.desktop_text import RESTART_NOTE, text
from azerlator.desktop_usage import UsageSection
from azerlator.languages import TargetLanguage, UILanguage
from azerlator.panel_service import ServiceControl
from azerlator.panel_style import StyleControl
from azerlator.panel_usage import UsageControl
from azerlator.theme import (
    ALERT,
    FIELD,
    FIELD_EDGE,
    FRAME_DARK,
    FRAME_LIGHT,
    GOLD,
    HEADING,
    INK,
    NOTE,
    NOTE_FONT,
    PARCHMENT,
    PARCHMENT_SHADE,
    RULE,
    RUN_GREEN,
    TAB_TEXT,
    UI_FONT,
    UI_POINTS,
    WOOD,
    blend,
    ensure_styles,
    status_mark,
)
from azerlator.typefaces import kai_family, ui_family

logger = logging.getLogger(__name__)

MINIMIZE_MARK = "–"
CLOSE_MARK = "×"
ELLIPSIS = "…"

WIDTH = 480
BASE_DPI = 96
OUTER_EDGE = 2
INNER_EDGE = 1
CONTENT_PAD_X = 16
CONTENT_PAD_Y = 12
CONTENT_PAD_BOTTOM = 10
TITLE_ICON = 32
TITLE_FONT_PIXELS = 20
MARK_SIZE = 11
BUTTON_GAP = 6
SECTION_GAP = 14
RULE_GAP = 12
VERSION_GAP = 12
POLL_MS = 50
STATUS_INTERVAL_MS = 1000
WATCH_INTERVAL_MS = 200
SCROLL_STEP = 20
WHEEL_NOTCH = 120
STEPS_PER_NOTCH = 3
MAX_HEIGHT = 760
MIN_HEIGHT = 240
WORK_MARGIN = 32
SCROLLBAR_WIDTH = 12
SCROLLBAR_STYLE = "Main.Vertical.TScrollbar"
MORE_MARK = "▼"
TOOLTIP_DELAY_MS = 500
FIT_ATTEMPTS = 4
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

GWL_STYLE = -16
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_MAXIMIZEBOX = 0x00010000
WS_MINIMIZEBOX = 0x00020000
WS_SYSMENU = 0x00080000
WS_OVERLAPPEDWINDOW = 0x00CF0000
WM_GETMINMAXINFO = 0x0024
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2

MONITOR_DEFAULTTONEAREST = 2
SPI_GETWORKAREA = 0x0030
SM_CXMAXTRACK = 59
SM_CYMAXTRACK = 60
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
OFFSCREEN_MARGIN = 3

_user = ct.WinDLL("user32")


def _bind(name: str, restype: object, *argtypes: object) -> Callable[..., object]:
    function = getattr(_user, name)
    function.argtypes = list(argtypes)
    function.restype = restype
    return function


_get_parent = _bind("GetParent", wt.HWND, wt.HWND)
_get_window_long = _bind("GetWindowLongPtrW", ct.c_ssize_t, wt.HWND, ct.c_int)
_set_window_long = _bind("SetWindowLongPtrW", ct.c_ssize_t, wt.HWND, ct.c_int, ct.c_ssize_t)
_set_window_pos = _bind("SetWindowPos", wt.BOOL, wt.HWND, wt.HWND, ct.c_int, ct.c_int, ct.c_int, ct.c_int,
                        wt.UINT)
_set_foreground = _bind("SetForegroundWindow", wt.BOOL, wt.HWND)
_system_metric = _bind("GetSystemMetrics", ct.c_int, ct.c_int)


class MonitorInfo(ct.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


_monitor_from_window = _bind("MonitorFromWindow", wt.HMONITOR, wt.HWND, wt.DWORD)
_get_monitor_info = _bind("GetMonitorInfoW", wt.BOOL, wt.HMONITOR, ct.POINTER(MonitorInfo))
_system_parameter = _bind("SystemParametersInfoW", wt.BOOL, wt.UINT, wt.UINT, ct.c_void_p, wt.UINT)


class MinMaxInfo(ct.Structure):
    _fields_ = [
        ("reserved", wt.POINT), ("max_size", wt.POINT), ("max_position", wt.POINT),
        ("min_track", wt.POINT), ("max_track", wt.POINT),
    ]


_send_message = _bind("SendMessageW", ct.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
_adjust_window_rect = _bind("AdjustWindowRectEx", wt.BOOL, ct.POINTER(wt.RECT), wt.DWORD, wt.BOOL, wt.DWORD)


def tallest_height(handle: int) -> int | None:
    decoration = wt.RECT()
    if not _adjust_window_rect(ct.byref(decoration), WS_OVERLAPPEDWINDOW, False, 0):
        return None
    info = MinMaxInfo()
    info.max_track.x = _system_metric(SM_CXMAXTRACK)
    info.max_track.y = _system_metric(SM_CYMAXTRACK)
    _send_message(handle, WM_GETMINMAXINFO, 0, ct.addressof(info))
    return info.max_track.y - (decoration.bottom - decoration.top)


def frame_handle(window: tk.Misc) -> int | None:
    return _get_parent(window.winfo_id())


def work_area(handle: int) -> tuple[int, int, int, int] | None:
    monitor = _monitor_from_window(handle, MONITOR_DEFAULTTONEAREST)
    if not monitor:
        return None
    info = MonitorInfo(cbSize=ct.sizeof(MonitorInfo))
    if not _get_monitor_info(monitor, ct.byref(info)):
        return None
    rect = info.rcWork
    return rect.left, rect.top, rect.right, rect.bottom


def primary_work_area() -> tuple[int, int, int, int] | None:
    rect = wt.RECT()
    if not _system_parameter(SPI_GETWORKAREA, 0, ct.byref(rect), 0):
        return None
    return rect.left, rect.top, rect.right, rect.bottom


def clamp_to_work_area(
    position: tuple[int, int], *, width: int, title_height: int, work: tuple[int, int, int, int]
) -> tuple[int, int]:
    left, top, right, bottom = work
    x, y = position
    x = max(left, min(x, right - width))
    y = max(top, min(y, bottom - title_height))
    return x, y


def raise_above_others(handle: int) -> None:
    keep_place = SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
    _set_window_pos(handle, HWND_TOPMOST, 0, 0, 0, 0, keep_place)
    try:
        _set_foreground(handle)
    finally:
        _set_window_pos(handle, HWND_NOTOPMOST, 0, 0, 0, 0, keep_place)


def remove_caption(handle: int | None) -> None:
    if not handle:
        return
    style = _get_window_long(handle, GWL_STYLE)
    wanted = (style & ~(WS_CAPTION | WS_THICKFRAME | WS_MAXIMIZEBOX)) | WS_MINIMIZEBOX | WS_SYSMENU
    if wanted == style:
        return
    _set_window_long(handle, GWL_STYLE, wanted)
    _set_window_pos(handle, None, 0, 0, 0, 0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED)


def move_keeping_size(handle: int, x: int, y: int) -> None:
    _set_window_pos(handle, None, x, y, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)


def start_thread(work: Callable[[], None]) -> None:
    threading.Thread(target=work, name="AzerLator color block section", daemon=True).start()


def outcome_of(operation: Callable[[], BlockSection]) -> BlockSection | None:
    try:
        return operation()
    except OSError as error:
        logger.warning("Color block section: background operation failed, type %s", type(error).__name__)
    except Exception as error:
        logger.exception("Color block section: background operation failed, type %s", type(error).__name__)
    return None


def run_and_report(operation: Callable[[], BlockSection], results: queue.Queue[BlockSection | None]) -> None:
    results.put(outcome_of(operation))


def truncate_end(text: str, face: font.Font, width: int) -> str:
    if face.measure(text) <= width:
        return text
    low, high = 0, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if face.measure(text[:middle] + ELLIPSIS) <= width:
            low = middle
        else:
            high = middle - 1
    return text[:low] + ELLIPSIS


def icon_entries(data: bytes) -> dict[int, bytes]:
    _, _, count = struct.unpack_from("<HHH", data, 0)
    entries: dict[int, bytes] = {}
    for index in range(count):
        width, _, _, _, _, _, length, offset = struct.unpack_from("<BBBBHHII", data, 6 + 16 * index)
        entries[width or 256] = data[offset:offset + length]
    return entries


def dib_rows(entry: bytes, size: int, background: str) -> str:
    header_size = struct.unpack_from("<I", entry, 0)[0]
    bits = struct.unpack_from("<H", entry, 14)[0]
    if bits != 32:
        raise ValueError(bits)
    pixels = entry[header_size:header_size + size * size * 4]
    rows = []
    for y in range(size):
        start = (size - 1 - y) * size * 4
        colors = []
        for x in range(size):
            blue, green, red, alpha = pixels[start + 4 * x:start + 4 * x + 4]
            colors.append(blend(background, f"#{red:02X}{green:02X}{blue:02X}", alpha / 255))
        rows.append("{" + " ".join(colors) + "}")
    return " ".join(rows)


def icon_image(master: tk.Misc, path: Path, size: int, background: str) -> tk.PhotoImage:
    entries = icon_entries(path.read_bytes())
    chosen = min((available for available in entries if available >= size), default=max(entries))
    entry = entries[chosen]
    if entry.startswith(PNG_SIGNATURE):
        image = tk.PhotoImage(master=master, data=base64.b64encode(entry).decode("ascii"))
    else:
        image = tk.PhotoImage(master=master, width=chosen, height=chosen)
        image.put(dib_rows(entry, chosen, background))
    factor = chosen // size
    if factor > 1 and chosen % size == 0:
        return image.subsample(factor)
    return image


class DesktopWindow:
    def __init__(
        self,
        root: tk.Tk,
        *,
        version: str,
        controller: BlockController,
        presence: Callable[[], Presence],
        run_key: RunKey | None,
        executable: Path,
        open_folder: Callable[[Path], object],
        quit: Callable[[], object],
        icon: Path,
        languages: LanguageChoices | None = None,
        ask_directory: Callable[..., str] = filedialog.askdirectory,
        run_in_background: Callable[[Callable[[], None]], None] = start_thread,
        history: HistoryAccess | None = None,
        service: ServiceControl | None = None,
        usage: UsageControl | None = None,
        style: StyleControl | None = None,
        history_dialogs: tuple[Callable[..., bool], Callable[..., str]] = (
            messagebox.askokcancel, filedialog.asksaveasfilename,
        ),
        today: Callable[[], date] = date.today,
    ):
        self._root = root
        self._version_text = version
        self._controller = controller
        self._presence = presence
        self._run_key = run_key
        self._executable = executable
        self._open_folder = open_folder
        self._quit = quit
        self._icon = icon
        self._languages = languages
        self._ask_directory = ask_directory
        self._run_in_background = run_in_background
        self._history = history
        self._service = service
        self._usage = usage
        self._style = style
        self._history_dialogs = history_dialogs
        self._today = today
        self._scale = root.winfo_fpixels("1i") / BASE_DPI
        self._width = round(WIDTH * self._scale)
        self._kai = kai_family(root)
        self._style_images = ensure_styles(root, kai=self._kai)
        ttk.Style(root).configure(SCROLLBAR_STYLE, width=self._px(SCROLLBAR_WIDTH),
                                  arrowsize=self._px(SCROLLBAR_WIDTH))
        self._wheel_rest = 0
        self._overflowing = False
        self._results: queue.Queue[BlockSection | None] = queue.Queue()
        self._settled: BlockSection | None = None
        self._center_after_result = False
        self._center_pending = False
        self._busy = False
        self._collect_job: str | None = None
        self._status_job: str | None = None
        self._watch_job: str | None = None
        self._above_overlay = False
        self._tooltip_job: str | None = None
        self._fit_job: str | None = None
        self._tooltip: tk.Toplevel | None = None
        self._placed = False
        self._correction = [0, 0]
        self._drag_offset = (0, 0)
        self._marks: dict[tuple[bool, bool, str], tk.PhotoImage] = {}
        self._status_mark_color = NOTE
        self._shown_status: RunStatus | None = None
        self._section = controller.section
        self._game_text = ""
        self._game_is_path = False
        self._action_buttons: list[ttk.Button] = []
        top = self._top = tk.Toplevel(root, bg=FRAME_DARK)
        top.withdraw()
        top.title(text.TITLE)
        self._set_taskbar_icon()
        top.protocol("WM_DELETE_WINDOW", self.hide)
        top.bind("<Map>", self._on_map)
        top.bind("<Destroy>", self._on_destroy)
        top.bind("<Configure>", self._on_configure)
        top.bind("<MouseWheel>", self._on_wheel)
        top.bind("<FocusIn>", self._reveal_focused)
        self._autostart_on = tk.BooleanVar(top, value=False)
        self._ui_face = font.Font(top, font=UI_FONT)
        self._build()
        self._render_block(self._section)
        self._refresh_status()

    def show(self) -> None:
        top = self._top
        state = top.state()
        if state == "withdrawn":
            self._appear()
        elif state == "iconic":
            top.deiconify()
        top.lift()
        top.focus_force()
        handle = frame_handle(top)
        if handle:
            raise_above_others(handle)

    def show_service(self) -> None:
        self.show()
        if self.service_section is not None:
            self.service_section.focus_setup()

    def show_usage(self) -> None:
        self.show()
        if self.usage_section is not None:
            self.usage_section.focus_limit()

    def hide(self) -> None:
        self._hide_tooltip()
        self._cancel_status()
        self._cancel_watch()
        self._stay_above_overlay(False)
        if self.service_section is not None:
            self.service_section.reset()
        self._top.withdraw()

    def visible(self) -> bool:
        return self._top.state() != "withdrawn"

    def _appear(self) -> None:
        top = self._top
        first = not self._placed
        self._read_autostart()
        if self.history_section is not None:
            self.history_section.refresh()
        if self.service_section is not None:
            self.service_section.reset()
        for section in (self.style_section, self.usage_section):
            if section is not None:
                section.reset()
        self._render_block(BlockSection(BlockView.SEARCHING, None))
        if first:
            self._move_offscreen()
        top.deiconify()
        top.update_idletasks()
        remove_caption(frame_handle(top))
        self._fit()
        if first:
            self._center()
            self._placed = True
            self._center_after_result = True
        self._refresh_status()
        self._schedule_status()
        self._schedule_watch()
        self._start(self._controller.refresh)

    def _move_offscreen(self) -> None:
        distance = OFFSCREEN_MARGIN * self._width
        x = _system_metric(SM_XVIRTUALSCREEN) - distance
        y = _system_metric(SM_YVIRTUALSCREEN) - distance
        self._top.geometry(f"+{x}+{y}")

    def _on_configure(self, event: tk.Event) -> None:
        if event.widget is self._top and self._top.state() == "zoomed":
            self._top.state("normal")
            if self._fit_job is None:
                self._fit_job = self._top.after_idle(self._fit_later)

    def _px(self, value: float) -> int:
        return max(1, round(value * self._scale))

    def _set_taskbar_icon(self) -> None:
        try:
            self._top.iconbitmap(str(self._icon))
        except tk.TclError:
            logger.warning("Main window: the program icon could not be loaded")

    def _on_map(self, event: tk.Event) -> None:
        if event.widget is not self._top:
            return
        remove_caption(frame_handle(self._top))
        if self._fit_job is None:
            self._fit_job = self._top.after_idle(self._fit_later)

    def _fit_later(self) -> None:
        self._fit_job = None
        self._fit()
        if self._center_pending:
            self._center_when_normal()

    def _center_when_normal(self) -> None:
        if self._top.state() != "normal":
            self._center_pending = True
            return
        self._center_pending = False
        self._center()

    def _on_destroy(self, event: tk.Event) -> None:
        if event.widget is not self._top:
            return
        self._cancel_tooltip_job()
        self._cancel_status()
        self._cancel_watch()
        if self._collect_job is not None:
            self._top.after_cancel(self._collect_job)
            self._collect_job = None
        if self._fit_job is not None:
            self._top.after_cancel(self._fit_job)
            self._fit_job = None

    def _fit(self) -> None:
        top = self._top
        if not top.winfo_exists() or top.state() != "normal":
            return
        top.update_idletasks()
        inner = self._pad.winfo_reqheight()
        self._viewport.configure(height=inner, scrollregion=(0, 0, self._inner_width, inner))
        top.update_idletasks()
        height = self._frame.winfo_reqheight()
        limit = self._height_limit()
        overflowing = height > limit
        if overflowing:
            height = limit
        self._show_scrollbar(overflowing)
        for _ in range(FIT_ATTEMPTS):
            top.geometry(f"{self._width + self._correction[0]}x{height + self._correction[1]}")
            top.update_idletasks()
            extra_width = top.winfo_width() - self._width
            extra_height = top.winfo_height() - height
            if not extra_width and not extra_height:
                return
            self._correction[0] = min(0, self._correction[0] - extra_width)
            self._correction[1] = min(0, self._correction[1] - extra_height)

    def _height_limit(self) -> int:
        handle = frame_handle(self._top)
        work = work_area(handle) if self._placed and handle else primary_work_area()
        limit = self._px(MAX_HEIGHT)
        if work is not None:
            limit = min(limit, work[3] - work[1] - self._px(WORK_MARGIN))
        tallest = tallest_height(handle) if handle else None
        if tallest is not None:
            limit = min(limit, tallest)
        return max(limit, self._px(MIN_HEIGHT))

    def _show_scrollbar(self, overflowing: bool) -> None:
        self._overflowing = overflowing
        if overflowing:
            self._scrollbar.place(in_=self._viewport, relx=1.0, rely=0, relheight=1.0, anchor="ne")
            self._scrollbar.lift()
        else:
            self._scrollbar.place_forget()
            self._viewport.yview_moveto(0)
        self._show_more(self._viewport.yview()[1])

    def _on_scrolled(self, first: str, last: str) -> None:
        self._scrollbar.set(first, last)
        self._show_more(float(last))

    def _show_more(self, last: float) -> None:
        if self._overflowing and last < 1:
            self._more.place(in_=self._viewport, x=0, rely=1.0, anchor="sw", relwidth=1.0,
                             width=-self._px(SCROLLBAR_WIDTH))
            self._more.lift()
        else:
            self._more.place_forget()

    def _page_down(self, _event: tk.Event) -> None:
        self._viewport.yview_scroll(1, "pages")

    def _on_wheel(self, event: tk.Event) -> None:
        if not event.delta or not self._overflowing:
            return
        self._wheel_rest -= event.delta * STEPS_PER_NOTCH
        steps = int(self._wheel_rest / WHEEL_NOTCH)
        if steps:
            self._wheel_rest -= steps * WHEEL_NOTCH
            self._viewport.yview_scroll(steps, "units")

    def _reveal_focused(self, event: tk.Event) -> None:
        focused = event.widget
        if not isinstance(focused, tk.Misc) or focused is self._top or not self._overflowing:
            return
        self._top.after_idle(self._reveal, focused)

    def _reveal(self, focused: tk.Misc) -> None:
        viewport = self._viewport
        if not focused.winfo_exists() or not str(focused).startswith(str(self._pad)):
            return
        upper = focused.winfo_rooty() - self._pad.winfo_rooty()
        lower = upper + focused.winfo_height()
        first = viewport.canvasy(0)
        total = self._pad.winfo_reqheight()
        if upper < first:
            viewport.yview_moveto(upper / total)
        elif lower > first + viewport.winfo_height():
            viewport.yview_moveto((lower - viewport.winfo_height()) / total + self._px(SCROLL_STEP) / total)

    def _center(self) -> None:
        top = self._top
        x = (top.winfo_screenwidth() - top.winfo_width()) // 2
        y = (top.winfo_screenheight() - top.winfo_height()) // 2
        work = primary_work_area()
        if work is not None:
            y = max(work[1], min(y, work[3] - top.winfo_height()))
        top.geometry(f"+{x}+{y}")
        top.update_idletasks()

    def _build(self) -> None:
        frame = self._frame = tk.Frame(self._top, bg=FRAME_DARK)
        edge = self._edge = tk.Frame(frame, bg=FRAME_LIGHT)
        body = self._body = tk.Frame(edge, bg=PARCHMENT)
        inner_width = self._inner_width = self._width - 2 * (self._px(OUTER_EDGE) + self._px(INNER_EDGE))
        viewport = self._viewport = tk.Canvas(body, bg=PARCHMENT, borderwidth=0, highlightthickness=0,
                                              width=inner_width, yscrollincrement=self._px(SCROLL_STEP))
        self._scrollbar = ttk.Scrollbar(body, style=SCROLLBAR_STYLE, command=viewport.yview)
        self._scrollbar.bind("<MouseWheel>", self._wheel_over_box)
        self._more = tk.Label(body, text=MORE_MARK, font=UI_FONT, bg=PARCHMENT_SHADE, fg=HEADING, borderwidth=0,
                              padx=0, pady=0, cursor="hand2")
        self._more.bind("<ButtonRelease-1>", self._page_down)
        viewport.configure(yscrollcommand=self._on_scrolled)
        pad = self._pad = tk.Frame(viewport, bg=PARCHMENT)
        viewport.create_window(0, 0, window=pad, anchor="nw", width=inner_width)
        content = self._content = tk.Frame(pad, bg=PARCHMENT)
        self._content_width = inner_width - 2 * self._px(CONTENT_PAD_X)
        self._kit = WidgetKit(self._label, self._note, self._rule, self._px, self._kai, self._icon,
                              self._content_width)
        self._title_bar = self._build_title_bar(body)
        self._run_status = self._build_run_status(content)
        self._block_section = self._build_block_section(content)
        self.service_section = self._build_service_section(content)
        self.style_section = self._build_style_section(content)
        self.usage_section = self._build_usage_section(content)
        self._language_part = self._build_languages(content) if self._languages is not None else None
        self.history_section = self._build_history_section(content)
        self._autostart_part = self._build_autostart(content)
        self._footer_buttons = self._build_footer_buttons(content)
        self._quit_note = self._build_quit_note(content)
        self._version = self._build_version(content)
        for box in self._boxes(content):
            if box is not getattr(self.service_section, "model", None):
                box.bind("<MouseWheel>", self._wheel_over_box)
        self._arrange()

    def _boxes(self, parent: tk.Misc) -> list[ttk.Combobox]:
        found = []
        for child in parent.winfo_children():
            if isinstance(child, ttk.Combobox):
                found.append(child)
            found.extend(self._boxes(child))
        return found

    def _wheel_over_box(self, event: tk.Event) -> str:
        self._on_wheel(event)
        return "break"

    def _arrange(self) -> None:
        self._frame.pack(fill="both", expand=True)
        self._edge.pack(fill="both", expand=True, padx=self._px(OUTER_EDGE), pady=self._px(OUTER_EDGE))
        self._body.pack(fill="both", expand=True, padx=self._px(INNER_EDGE), pady=self._px(INNER_EDGE))
        self._title_bar.pack(fill="x")
        self._viewport.pack(fill="both", expand=True)
        self._content.pack(fill="both", expand=True, padx=self._px(CONTENT_PAD_X),
                           pady=(self._px(CONTENT_PAD_Y), self._px(CONTENT_PAD_BOTTOM)))
        self._run_status.pack(fill="x")
        self._block_section.pack(fill="x", pady=(self._px(SECTION_GAP + 4), 0))
        for section in (self.service_section, self.style_section, self.usage_section, self.history_section):
            if section is not None:
                section.frame.pack(fill="x", pady=(self._px(SECTION_GAP), 0))
        if self._language_part is not None:
            self._language_part.pack(fill="x", pady=(self._px(SECTION_GAP + 4), 0))
        self._rule(self._content).pack(fill="x", pady=(self._px(RULE_GAP), self._px(RULE_GAP)))
        self._autostart_part.pack(fill="x")
        self._rule(self._content).pack(fill="x", pady=(self._px(RULE_GAP), self._px(RULE_GAP)))
        self._footer_buttons.pack(anchor="w")
        self._quit_note.pack(fill="x", pady=(self._px(BUTTON_GAP), 0))
        self._version.pack(anchor="e", pady=(self._px(VERSION_GAP), 0))

    def _label(self, parent: tk.Misc, text: str = "", *, color: str = INK,
               face: str | tuple[str, int] | tuple[str, int, str] = UI_FONT, wrap: int = 0,
               background: str = PARCHMENT) -> tk.Label:
        return tk.Label(parent, text=text, font=face, bg=background, fg=color, anchor="w", justify="left",
                        wraplength=wrap, borderwidth=0, padx=0, pady=0)

    def _note(self, parent: tk.Misc, text: str = "", *, wrap: int | None = None) -> tk.Label:
        return self._label(parent, text, color=NOTE, face=NOTE_FONT,
                           wrap=self._content_width if wrap is None else wrap)

    def _rule(self, parent: tk.Misc) -> tk.Frame:
        return tk.Frame(parent, bg=RULE, height=self._px(1))

    def _build_title_bar(self, parent: tk.Misc) -> tk.Frame:
        bar = tk.Frame(parent, bg=WOOD)
        tk.Frame(bar, bg=FRAME_LIGHT, height=self._px(2)).pack(side="bottom", fill="x")
        row = tk.Frame(bar, bg=WOOD)
        row.pack(fill="x", padx=(self._px(10), self._px(6)), pady=self._px(6))
        self._title_icon_image = self._load_title_icon()
        icon = tk.Label(row, bg=WOOD, borderwidth=0, padx=0, pady=0)
        if self._title_icon_image is not None:
            icon.configure(image=self._title_icon_image)
        icon.pack(side="left")
        title = self._title_label = self._label(row, text.TITLE, color=GOLD, background=WOOD,
                                                face=(self._kai, -self._px(TITLE_FONT_PIXELS)))
        title.pack(side="left", padx=(self._px(8), 0))
        subtitle = self._label(row, text.SUBTITLE, color=TAB_TEXT, background=WOOD, face=NOTE_FONT)
        subtitle.pack(side="left", padx=(self._px(10), 0), pady=(self._px(4), 0))
        ttk.Button(row, text=CLOSE_MARK, style="Chrome.TButton", width=2, command=self.hide).pack(side="right")
        ttk.Button(row, text=MINIMIZE_MARK, style="Chrome.TButton", width=2,
                   command=self._top.iconify).pack(side="right", padx=(0, self._px(2)))
        for widget in (bar, row, icon, title, subtitle):
            widget.bind("<ButtonPress-1>", self._start_drag)
            widget.bind("<B1-Motion>", self._drag)
            widget.bind("<ButtonRelease-1>", self._end_drag)
        return bar

    def _load_title_icon(self) -> tk.PhotoImage | None:
        try:
            return icon_image(self._top, self._icon, self._px(TITLE_ICON), WOOD)
        except (OSError, struct.error, ValueError, tk.TclError):
            logger.warning("Main window: the title bar icon could not be loaded")
            return None

    def _start_drag(self, event: tk.Event) -> None:
        self._center_after_result = False
        self._center_pending = False
        self._drag_offset = (event.x_root - self._top.winfo_rootx(), event.y_root - self._top.winfo_rooty())

    def _drag(self, event: tk.Event) -> None:
        handle = frame_handle(self._top)
        if handle:
            move_keeping_size(handle, event.x_root - self._drag_offset[0], event.y_root - self._drag_offset[1])

    def _end_drag(self, _event: tk.Event) -> None:
        top = self._top
        handle = frame_handle(top)
        if not handle:
            return
        work = work_area(handle)
        if work is None:
            return
        position = (top.winfo_rootx(), top.winfo_rooty())
        clamped = clamp_to_work_area(
            position, width=top.winfo_width(), title_height=self._title_bar.winfo_height(), work=work
        )
        if clamped != position:
            move_keeping_size(handle, *clamped)

    def _build_run_status(self, parent: tk.Misc) -> tk.Frame:
        part = tk.Frame(parent, bg=PARCHMENT)
        row = tk.Frame(part, bg=PARCHMENT)
        row.pack(fill="x")
        mark_width = self._px(MARK_SIZE) + self._px(8)
        self._status_mark = tk.Label(row, bg=PARCHMENT, borderwidth=0, padx=0, pady=0)
        self._status_mark.pack(side="left", padx=(0, self._px(8)))
        self._status_title = self._label(row, face=(ui_family(self._root), UI_POINTS, "bold"),
                                         wrap=self._content_width - mark_width)
        self._status_title.pack(side="left", fill="x", expand=True)
        self._status_note = self._note(part)
        self._status_note.pack(fill="x", pady=(self._px(4), 0))
        return part

    def _build_block_section(self, parent: tk.Misc) -> tk.Frame:
        part = tk.Frame(parent, bg=PARCHMENT)
        part.columnconfigure(0, weight=1)
        self._label(part, text.BLOCK_HEADING, color=HEADING, face=(self._kai, 13, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="ew")
        self._rule(part).grid(row=1, column=0, columnspan=2, sticky="ew", pady=(self._px(3), self._px(8)))
        self._note(part, text.BLOCK_INTRO).grid(row=2, column=0, columnspan=2, sticky="ew")
        self._build_game_row(part).grid(row=3, column=0, columnspan=2, sticky="ew", pady=(self._px(10), 0))
        wrap = self._content_width
        self._hint = self._label(part, color=ALERT, wrap=wrap)
        self._hint.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(self._px(10), 0))
        self._result = self._label(part, wrap=wrap)
        self._result.grid(row=5, column=0, sticky="w", pady=(self._px(10), 0))
        self._steps = self._label(part, wrap=wrap)
        self._steps.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(self._px(6), 0))
        self._actions = tk.Frame(part, bg=PARCHMENT)
        return part

    def _build_game_row(self, parent: tk.Misc) -> tk.Frame:
        row = tk.Frame(parent, bg=PARCHMENT)
        row.columnconfigure(1, weight=1)
        self._label(row, text.GAME_DIRECTORY_LABEL).grid(row=0, column=0, sticky="w", padx=(0, self._px(8)))
        field = self._game_field = tk.Frame(row, bg=FIELD, highlightthickness=self._px(1),
                                            highlightbackground=FIELD_EDGE, highlightcolor=FIELD_EDGE)
        field.grid(row=0, column=1, sticky="nsew")
        self._game_label = tk.Label(field, font=UI_FONT, bg=FIELD, fg=INK, anchor="w", width=1,
                                    padx=self._px(6), pady=self._px(2), borderwidth=0)
        self._game_label.pack(fill="both", expand=True)
        self._game_label.bind("<Configure>", lambda _event: self._show_game_text())
        for widget in (field, self._game_label):
            widget.bind("<Enter>", self._schedule_tooltip)
            widget.bind("<Leave>", lambda _event: self._hide_tooltip())
        self._directory_button = ttk.Button(row, text="", width=0, command=self._choose_directory)
        self._directory_button.grid(row=0, column=2, sticky="e", padx=(self._px(8), 0))
        row.update_idletasks()
        row.rowconfigure(0, minsize=self._directory_button.winfo_reqheight())
        return row

    def _build_history_section(self, parent: tk.Misc) -> HistorySection | None:
        if self._history is None:
            return None
        confirm, ask_save = self._history_dialogs
        return HistorySection(
            parent, self._root, self._history, self._kit, on_resize=self._fit,
            run_in_background=self._run_in_background, confirm=confirm, ask_save=ask_save, today=self._today,
        )

    def _build_service_section(self, parent: tk.Misc) -> ServiceSection | None:
        if self._service is None:
            return None
        return ServiceSection(parent, self._root, self._service, self._kit, on_resize=self._refit,
                              on_wheel=self._on_wheel)

    def _build_style_section(self, parent: tk.Misc) -> StyleSection | None:
        if self._style is None:
            return None
        return StyleSection(parent, self._style, self._kit, on_resize=self._refit, on_wheel=self._on_wheel)

    def _build_usage_section(self, parent: tk.Misc) -> UsageSection | None:
        if self._usage is None:
            return None
        return UsageSection(parent, self._usage, self._kit, on_resize=self._refit)

    def _build_languages(self, parent: tk.Misc) -> tk.Frame:
        part = tk.Frame(parent, bg=PARCHMENT)
        part.columnconfigure(1, weight=1)
        self._label(part, text.LANGUAGE_HEADING, color=HEADING, face=(self._kai, 13, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="ew")
        self._rule(part).grid(row=1, column=0, columnspan=2, sticky="ew", pady=(self._px(3), self._px(8)))
        self._ui_language_box = self._language_box(
            part, 2, text.UI_LANGUAGE_LABEL, tuple(UILanguage), self._choose_ui_language)
        self._target_language_box = self._language_box(
            part, 3, text.TARGET_LANGUAGE_LABEL, tuple(TargetLanguage), self._choose_target_language)
        self._note(part, text.TARGET_LANGUAGE_NOTE).grid(
            row=4, column=0, columnspan=2, sticky="ew", pady=(self._px(6), 0))
        self._language_note = self._label(part, wrap=self._content_width)
        self._language_note.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(self._px(6), 0))
        self._show_languages()
        return part

    def _language_box(
        self, parent: tk.Misc, row: int, caption: str, languages: tuple[UILanguage | TargetLanguage, ...],
        command: Callable[[], None],
    ) -> ttk.Combobox:
        self._label(parent, caption).grid(row=row, column=0, sticky="w", padx=(0, self._px(8)), pady=(self._px(4), 0))
        box = ttk.Combobox(parent, state="readonly", width=22,
                           values=[language.native_name for language in languages])
        box.grid(row=row, column=1, sticky="w", pady=(self._px(4), 0))
        box.bind("<<ComboboxSelected>>", lambda _event: command())
        return box

    def _show_languages(self, failed: bool = False) -> None:
        saved = self._languages.ui()
        self._ui_language_box.set(saved.native_name)
        self._target_language_box.set(self._languages.target().native_name)
        if failed:
            self._show_optional(self._language_note, text.LANGUAGE_UNSAVED_NOTE, ALERT)
        elif saved is not interface_text.current():
            self._show_optional(self._language_note, RESTART_NOTE.in_language(saved), INK)
        else:
            self._show_optional(self._language_note, "", INK)
        self._refit()

    def _refit(self) -> None:
        if self._fit_job is None:
            self._fit_job = self._top.after_idle(self._fit_later)

    def _choose_ui_language(self) -> None:
        chosen = next(language for language in UILanguage if language.native_name == self._ui_language_box.get())
        self._ui_language_box.selection_clear()
        self._show_languages(failed=not self._languages.choose_ui(chosen))

    def _choose_target_language(self) -> None:
        chosen = next(
            language for language in TargetLanguage if language.native_name == self._target_language_box.get()
        )
        self._target_language_box.selection_clear()
        self._show_languages(failed=not self._languages.choose_target(chosen))

    def _build_autostart(self, parent: tk.Misc) -> tk.Frame:
        part = tk.Frame(parent, bg=PARCHMENT)
        row = tk.Frame(part, bg=PARCHMENT)
        row.pack(anchor="w")
        self._autostart = ttk.Checkbutton(row, style="Switch.TCheckbutton", variable=self._autostart_on,
                                          command=self._toggle_autostart)
        self._autostart.pack(side="left")
        self._autostart_label = self._label(row, text.AUTOSTART_LABEL)
        self._autostart_label.pack(side="left", padx=(self._px(2), 0))
        self._autostart_label.bind("<ButtonRelease-1>", lambda _event: self._autostart.invoke())
        self._autostart_note = self._note(part, text.AUTOSTART_NOTE)
        self._autostart_note.pack(fill="x", pady=(self._px(2), 0))
        return part

    def _build_footer_buttons(self, parent: tk.Misc) -> tk.Frame:
        part = tk.Frame(parent, bg=PARCHMENT)
        ttk.Button(part, text=text.OPEN_LOGS, command=self._open_logs).pack(fill="x")
        ttk.Button(part, text=text.QUIT, command=self._quit).pack(fill="x", pady=(self._px(BUTTON_GAP), 0))
        return part

    def _build_quit_note(self, parent: tk.Misc) -> tk.Label:
        return self._note(parent, text.QUIT_NOTE)

    def _build_version(self, parent: tk.Misc) -> tk.Label:
        return self._label(parent, self._version_text, color=NOTE, face=NOTE_FONT)

    def _render_block(self, section: BlockSection) -> None:
        self._section = section
        texts = block_texts(section)
        self._game_text = texts.game_text
        self._game_is_path = texts.game_is_path
        self._game_label.configure(fg=INK if texts.game_is_path else NOTE)
        self._show_game_text()
        if texts.directory_button:
            self._directory_button.configure(text=texts.directory_button,
                                             style="Action.TButton" if texts.directory_primary else "TButton")
            self._directory_button.grid()
        else:
            self._directory_button.grid_remove()
        self._show_optional(self._hint, texts.hint, ALERT if texts.hint_alert else INK)
        self._show_optional(self._result, texts.result, ALERT if texts.result_alert else INK)
        self._show_optional(self._steps, "\n".join(texts.steps), INK)
        self._render_actions(texts.buttons, beside=texts.result if not texts.steps else "")
        self._set_section_enabled(not self._busy)
        self._refresh_status()
        self._fit()

    def _show_optional(self, label: tk.Label, text: str, color: str) -> None:
        label.configure(text=text, fg=color)
        if text:
            label.grid()
        else:
            label.grid_remove()

    def _render_actions(self, specs: tuple[ButtonSpec, ...], *, beside: str) -> None:
        for child in self._actions.winfo_children():
            child.destroy()
        self._action_buttons = [
            ttk.Button(self._actions, text=spec.text, style="Action.TButton" if spec.primary else "TButton",
                       width=0, command=self._action(spec.action))
            for spec in specs
        ]
        self._result.configure(wraplength=self._content_width)
        if not self._action_buttons:
            self._actions.grid_forget()
            return
        self._actions.update_idletasks()
        gap = self._px(BUTTON_GAP)
        buttons_width = sum(button.winfo_reqwidth() for button in self._action_buttons)
        buttons_width += gap * (len(self._action_buttons) - 1)
        spacing = self._px(SECTION_GAP)
        if beside and self._ui_face.measure(beside) + spacing + buttons_width <= self._content_width:
            self._result.configure(wraplength=self._content_width - spacing - buttons_width)
            self._actions.grid(row=5, column=1, columnspan=1, sticky="e", padx=(spacing, 0),
                               pady=(self._px(10), 0))
        else:
            self._actions.grid(row=7, column=0, columnspan=2, sticky="ew", padx=0, pady=(self._px(10), 0))
        rows: list[list[ttk.Button]] = [[]]
        used = 0
        for button in self._action_buttons:
            width = button.winfo_reqwidth()
            if rows[-1] and used + gap + width > self._content_width:
                rows.append([])
                used = 0
            used += width + (gap if rows[-1] else 0)
            rows[-1].append(button)
        for index, members in enumerate(rows):
            line = tk.Frame(self._actions, bg=PARCHMENT)
            line.pack(fill="x", pady=(gap if index else 0, 0))
            for button in reversed(members):
                button.pack(in_=line, side="right", padx=(gap if button is not members[0] else 0, 0))
                button.lift(line)

    def _action(self, action: ButtonAction) -> Callable[[], None]:
        actions: dict[ButtonAction, Callable[[], None]] = {
            ButtonAction.INSTALL: self._install,
            ButtonAction.RECHECK: self._recheck,
            ButtonAction.OPEN_BUNDLED: self._open_block_folder,
            ButtonAction.OPEN_ADDONS: self._open_addons_folder,
        }
        return actions[action]

    def _set_section_enabled(self, enabled: bool) -> None:
        flag = ["!disabled"] if enabled else ["disabled"]
        for button in (self._directory_button, *self._action_buttons):
            button.state(flag)

    def _show_game_text(self) -> None:
        available = self._game_label.winfo_width() - 2 * int(self._game_label.cget("padx"))
        if available <= 1:
            self._game_label.configure(text=self._game_text)
            return
        self._game_label.configure(text=truncate_end(self._game_text, self._ui_face, available))

    def _schedule_tooltip(self, _event: tk.Event) -> None:
        self._cancel_tooltip_job()
        if self._game_is_path:
            self._tooltip_job = self._top.after(TOOLTIP_DELAY_MS, self._show_tooltip)

    def _cancel_tooltip_job(self) -> None:
        if self._tooltip_job is not None:
            self._top.after_cancel(self._tooltip_job)
            self._tooltip_job = None

    def _show_tooltip(self) -> None:
        self._tooltip_job = None
        self._hide_tooltip()
        if not self._game_is_path:
            return
        tip = self._tooltip = tk.Toplevel(self._top, bg=FIELD_EDGE)
        tip.withdraw()
        tip.overrideredirect(True)
        tk.Label(tip, text=self._game_text, font=NOTE_FONT, bg=FIELD, fg=INK, justify="left",
                 padx=self._px(6), pady=self._px(3)).pack(padx=self._px(1), pady=self._px(1))
        field = self._game_field
        tip.geometry(f"+{field.winfo_rootx()}+{field.winfo_rooty() + field.winfo_height() + self._px(4)}")
        tip.deiconify()
        tip.lift()

    def _tooltip_text(self) -> str:
        if self._tooltip is None:
            return ""
        return self._tooltip.winfo_children()[0].cget("text")

    def _hide_tooltip(self) -> None:
        self._cancel_tooltip_job()
        if self._tooltip is not None:
            self._tooltip.destroy()
            self._tooltip = None

    def _start(self, operation: Callable[[], BlockSection]) -> None:
        if self._busy:
            return
        self._busy = True
        self._set_section_enabled(False)
        self._run_in_background(functools.partial(run_and_report, operation, self._results))
        self._collect()

    def _collect(self) -> None:
        self._collect_job = None
        if not self._top.winfo_exists():
            return
        try:
            section = self._results.get_nowait()
        except queue.Empty:
            self._collect_job = self._top.after(POLL_MS, self._collect)
            return
        self._busy = False
        if section is None:
            section = self._settled or BlockSection(BlockView.NOT_FOUND, None)
        self._settled = section
        self._render_block(section)
        if self._center_after_result:
            self._center_after_result = False
            self._center_when_normal()

    def _install(self) -> None:
        self._start(self._controller.install)

    def _recheck(self) -> None:
        self._start(self._controller.recheck)

    def _choose_directory(self) -> None:
        chosen = self._ask_directory(parent=self._top, title=text.CHOOSE_DIALOG_TITLE, mustexist=True)
        if not chosen:
            return
        path = Path(chosen)
        self._start(functools.partial(self._controller.choose, path))

    def _open_logs(self) -> None:
        runtime.open_log_folder(self._open_folder)

    def _open_block_folder(self) -> None:
        self._open_folder(runtime.install_directory() / "addon")

    def _open_addons_folder(self) -> None:
        if self._section.game is None:
            return
        is_fixed_drive = self._controller.is_fixed_drive
        game = game_directory.normalize(self._section.game, is_fixed_drive=is_fixed_drive)
        if not isinstance(game, Path):
            logger.info("Main window: the game folder was rejected, AddOns folder not opened")
            return
        path = addon_install.addons_folder(game, is_fixed_drive=is_fixed_drive)
        if path is None:
            logger.info("Main window: the AddOns folder is a link or unreadable, not opened")
            return
        self._open_folder(path)

    def _read_autostart(self) -> None:
        if self._run_key is None:
            self._autostart_on.set(False)
            self._autostart.state(["disabled"])
            self._autostart_label.configure(fg=NOTE)
            self._set_autostart_note(text.AUTOSTART_SOURCE_NOTE, NOTE)
            return
        try:
            enabled = autostart.is_enabled(self._run_key, self._executable)
        except OSError:
            logger.warning("Main window: the startup entry could not be read")
            enabled = False
        self._autostart_on.set(enabled)
        self._autostart.state(["!disabled"])
        self._autostart_label.configure(fg=INK)
        self._set_autostart_note(text.AUTOSTART_NOTE, NOTE)

    def _toggle_autostart(self) -> None:
        if self._run_key is None:
            return
        wanted = self._autostart_on.get()
        try:
            autostart.set_enabled(self._run_key, self._executable, wanted)
        except OSError:
            logger.warning("Main window: the startup entry could not be changed")
            self._autostart_on.set(not wanted)
            self._set_autostart_note(text.AUTOSTART_FAILED_NOTE, ALERT)
            return
        self._set_autostart_note(text.AUTOSTART_NOTE, NOTE)

    def _set_autostart_note(self, text: str, color: str) -> None:
        self._autostart_note.configure(text=text, fg=color)
        self._fit()

    def _schedule_status(self) -> None:
        self._cancel_status()
        self._status_job = self._top.after(STATUS_INTERVAL_MS, self._status_tick)

    def _cancel_status(self) -> None:
        if self._status_job is not None:
            self._top.after_cancel(self._status_job)
            self._status_job = None

    def _schedule_watch(self) -> None:
        self._cancel_watch()
        self._watch_job = self._top.after(WATCH_INTERVAL_MS, self._watch_tick)

    def _cancel_watch(self) -> None:
        if self._watch_job is not None:
            self._top.after_cancel(self._watch_job)
            self._watch_job = None

    def _watch_tick(self) -> None:
        self._watch_job = None
        if not self.visible():
            return
        if self.service_section is not None:
            self.service_section.refresh()
        if self.usage_section is not None:
            self.usage_section.refresh()
        if self.style_section is not None:
            self.style_section.refresh()
        self._stay_above_overlay(self._has_keyboard() and self._presence() is not Presence.WAITING)
        self._schedule_watch()

    def _has_keyboard(self) -> bool:
        focused = str(self._top.tk.call("focus"))
        return focused == str(self._top) or focused.startswith(f"{self._top}.")

    def _stay_above_overlay(self, wanted: bool) -> None:
        if wanted == self._above_overlay:
            return
        self._above_overlay = wanted
        self._top.attributes("-topmost", wanted)
        if not wanted:
            self._raise_window_with_keyboard()

    def _raise_window_with_keyboard(self) -> None:
        call = self._top.tk.call
        focused = str(call("focus"))
        if not focused or self._has_keyboard():
            return
        window = str(call("winfo", "toplevel", focused))
        if not self._top.tk.getboolean(call("wm", "attributes", window, "-topmost")):
            call("raise", window)

    def _status_tick(self) -> None:
        self._status_job = None
        if not self.visible():
            return
        self._refresh_status()
        if self.history_section is not None:
            self.history_section.refresh()
        self._schedule_status()

    def _refresh_status(self) -> None:
        status = run_status(self._presence(), self._section.view)
        if status == self._shown_status:
            return
        self._shown_status = status
        color = ALERT if status.alert else RUN_GREEN if status.green else NOTE
        self._status_mark_color = color
        self._status_mark.configure(image=self._mark(status.filled, status.square, color))
        self._status_title.configure(text=status.title, fg=ALERT if status.alert else INK)
        self._status_note.configure(text=status.note)
        self._fit()

    def _mark(self, filled: bool, square: bool, color: str) -> tk.PhotoImage:
        key = (filled, square, color)
        if key not in self._marks:
            self._marks[key] = status_mark(self._top, filled=filled, square=square, color=color,
                                           size=self._px(MARK_SIZE))
        return self._marks[key]
