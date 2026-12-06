import ctypes as ct
import logging
import os
from collections.abc import Callable
from ctypes import wintypes as wt
from dataclasses import dataclass
from enum import Enum
from math import ceil
from pathlib import Path, PureWindowsPath
from struct import Struct
from typing import Literal, Protocol

from azerlator.chat_source import (
    BITS_PER_TILE,
    COLUMN_STEP,
    HEADER,
    LEGACY_MAGIC,
    MAX_ROWS,
    MIN_COLUMNS,
    SNAPSHOT_MAGIC,
    TILE_SIZE,
    WIDE_COLUMNS,
    ChatSnapshot,
    decode_snapshot,
    decode_tiles,
    frame_generation,
    frame_shape,
    shape_rows,
    tile_digit,
)
from azerlator.window_placement import WindowBounds

logger = logging.getLogger(__name__)

SCREEN_INSET = 8
BORDER_WIDTH = 3
GRID_WIDTH = WIDE_COLUMNS * TILE_SIZE
ZONE_MARGIN = 8
CAPTURE_ROWS = MAX_ROWS
SHAPE_PREFIX = Struct(">4sH")
LEGACY_TAB_SIZE = 21
LEGACY_MAX_BYTES = 4096


class Corner(Enum):
    BOTTOM_LEFT = "bottomleft"
    BOTTOM_RIGHT = "bottomright"


@dataclass(frozen=True)
class BlockReading:
    status: Literal["background", "missing", "legacy", "newer", "ok"]
    snapshot: ChatSnapshot | None
    corner: Corner | None
    zones: tuple[WindowBounds, ...]
    client: WindowBounds | None = None
    game_in_front: bool = True


class Screen(Protocol):
    def find_wow(self) -> object | None: ...
    def foreground(self) -> object | None: ...
    def is_minimized(self, window: object) -> bool: ...
    def is_own(self, window: object) -> bool: ...
    def client_bounds(self, window: object) -> WindowBounds | None: ...
    def grab(self, x: int, y: int, width: int, height: int) -> bytes | None: ...


def grid_origin(client: WindowBounds, corner: Corner, columns: int = WIDE_COLUMNS) -> tuple[int, int]:
    y = client.y + client.height - SCREEN_INSET - BORDER_WIDTH - TILE_SIZE
    if corner is Corner.BOTTOM_RIGHT:
        return client.x + client.width - SCREEN_INSET - BORDER_WIDTH - columns * TILE_SIZE, y
    return client.x + SCREEN_INSET + BORDER_WIDTH, y


def block_zone(client: WindowBounds, corner: Corner, columns: int = WIDE_COLUMNS) -> WindowBounds:
    width = columns * TILE_SIZE + 2 * BORDER_WIDTH
    height = shape_rows(columns) * TILE_SIZE + 2 * BORDER_WIDTH
    if corner is Corner.BOTTOM_RIGHT:
        x = client.x + client.width - SCREEN_INSET - width
    else:
        x = client.x + SCREEN_INSET
    y = client.y + client.height - SCREEN_INSET - height
    return WindowBounds(x - ZONE_MARGIN, y - ZONE_MARGIN, width + 2 * ZONE_MARGIN, height + 2 * ZONE_MARGIN)


def _grid_starts(width: int, corner: Corner) -> list[tuple[int, int | None]]:
    if corner is Corner.BOTTOM_LEFT:
        return [(0, None)]
    return [(width - columns * TILE_SIZE, columns) for columns in range(WIDE_COLUMNS, MIN_COLUMNS - 1, -COLUMN_STEP)]


def _read_tiles(bgra: bytes, width: int, rows: int, left: int, columns: int, byte_count: int) -> bytes | None:
    def digits():
        for tile in range(ceil(byte_count * 8 / BITS_PER_TILE)):
            row, column = divmod(tile, columns)
            offset = (((rows - 1 - row) * TILE_SIZE + 1) * width + left + column * TILE_SIZE + 1) * 4
            blue, green, red = bgra[offset:offset + 3]
            yield tile_digit(red, green, blue)

    return decode_tiles(digits(), byte_count)


def _fits(bgra: bytes, width: int, rows: int) -> bool:
    return rows > 0 and width >= GRID_WIDTH and len(bgra) == width * rows * TILE_SIZE * 4


def decode_capture(bgra: bytes, width: int, rows: int, corner: Corner = Corner.BOTTOM_LEFT) -> ChatSnapshot | None:
    if not _fits(bgra, width, rows):
        return None
    for left, expected in _grid_starts(width, corner):
        prefix = _read_tiles(bgra, width, rows, left, MIN_COLUMNS, SHAPE_PREFIX.size)
        if prefix is None:
            continue
        magic, field = SHAPE_PREFIX.unpack(prefix)
        shape = frame_shape(field)
        if magic != SNAPSHOT_MAGIC or shape is None:
            continue
        columns, length = shape
        size = HEADER.size + length
        if expected not in (None, columns) or ceil(size * 8 / BITS_PER_TILE) > rows * columns:
            continue
        data = _read_tiles(bgra, width, rows, left, columns, size)
        snapshot = decode_snapshot(data) if data is not None else None
        if snapshot is not None:
            return snapshot
    return None


def capture_generation(bgra: bytes, width: int, rows: int, corner: Corner = Corner.BOTTOM_LEFT
                       ) -> Literal["current", "older", "newer"] | None:
    if not _fits(bgra, width, rows):
        return None
    for left, _ in _grid_starts(width, corner):
        magic = _read_tiles(bgra, width, rows, left, MIN_COLUMNS, len(SNAPSHOT_MAGIC))
        generation = frame_generation(magic) if magic is not None else None
        if generation is not None:
            return generation
    return None


def is_legacy_header(bgra: bytes, width: int) -> bool:
    if len(bgra) < width * TILE_SIZE * 4 or width < GRID_WIDTH:
        return False
    data = bytearray()
    for start in range(0, HEADER.size * 3, 3):
        byte = 0
        for tile in range(start, start + 3):
            offset = (width + tile * TILE_SIZE + 1) * 4
            blue, green, red = bgra[offset:offset + 3]
            digit = tile_digit(red, green, blue)
            if digit is None:
                return False
            byte = byte * 8 + digit
        if byte > 255:
            return False
        data.append(byte)
    magic, length, _ = HEADER.unpack(data)
    return magic == LEGACY_MAGIC and LEGACY_TAB_SIZE <= length <= LEGACY_MAX_BYTES - HEADER.size


class BitmapInfoHeader(ct.Structure):
    _fields_ = [
        ("size", wt.DWORD), ("width", wt.LONG), ("height", wt.LONG), ("planes", wt.WORD),
        ("bits", wt.WORD), ("compression", wt.DWORD), ("image_size", wt.DWORD),
        ("x_pixels_per_meter", wt.LONG), ("y_pixels_per_meter", wt.LONG),
        ("colors_used", wt.DWORD), ("colors_important", wt.DWORD),
    ]


def is_forever_image(image: PureWindowsPath) -> bool:
    return image.name.casefold() == "wow.exe" and image.parent.name.casefold() == "_forever_"


def running_game_executable(screen_factory: Callable[[], WindowsScreen] | None = None) -> Path | None:
    try:
        screen = screen_factory() if screen_factory is not None else WindowsScreen()
        return screen.forever_executable()
    except (OSError, AttributeError, ValueError, ct.ArgumentError) as error:
        logger.warning("Reading the running game process failed: %s", type(error).__name__)
        return None


def _bind(dll, name, result, *arguments):
    function = getattr(dll, name)
    function.restype = result
    function.argtypes = arguments
    return function


class WindowsScreen:
    def __init__(self):
        user = ct.WinDLL("user32")
        gdi = ct.WinDLL("gdi32")
        kernel = ct.WinDLL("kernel32")
        self._dpi_context = _bind(user, "SetThreadDpiAwarenessContext", wt.HANDLE, wt.HANDLE)
        self._foreground = _bind(user, "GetForegroundWindow", wt.HWND)
        self._process_id = _bind(user, "GetWindowThreadProcessId", wt.DWORD, wt.HWND, ct.POINTER(wt.DWORD))
        self._client_rect = _bind(user, "GetClientRect", wt.BOOL, wt.HWND, ct.POINTER(wt.RECT))
        self._client_to_screen = _bind(user, "ClientToScreen", wt.BOOL, wt.HWND, ct.POINTER(wt.POINT))
        self._is_window = _bind(user, "IsWindow", wt.BOOL, wt.HWND)
        self._is_visible = _bind(user, "IsWindowVisible", wt.BOOL, wt.HWND)
        self._is_iconic = _bind(user, "IsIconic", wt.BOOL, wt.HWND)
        self._enum_callback = ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        self._enum_windows = _bind(user, "EnumWindows", wt.BOOL, self._enum_callback, wt.LPARAM)
        self._get_dc = _bind(user, "GetDC", wt.HDC, wt.HWND)
        self._release_dc = _bind(user, "ReleaseDC", ct.c_int, wt.HWND, wt.HDC)
        self._open_process = _bind(kernel, "OpenProcess", wt.HANDLE, wt.DWORD, wt.BOOL, wt.DWORD)
        self._close = _bind(kernel, "CloseHandle", wt.BOOL, wt.HANDLE)
        self._image_name = _bind(
            kernel, "QueryFullProcessImageNameW", wt.BOOL,
            wt.HANDLE, wt.DWORD, wt.LPWSTR, ct.POINTER(wt.DWORD),
        )
        self._memory_dc = _bind(gdi, "CreateCompatibleDC", wt.HDC, wt.HDC)
        self._delete_dc = _bind(gdi, "DeleteDC", wt.BOOL, wt.HDC)
        self._create_bitmap = _bind(
            gdi, "CreateDIBSection", wt.HBITMAP, wt.HDC, ct.POINTER(BitmapInfoHeader),
            wt.UINT, ct.POINTER(ct.c_void_p), wt.HANDLE, wt.DWORD,
        )
        self._select_object = _bind(gdi, "SelectObject", wt.HANDLE, wt.HDC, wt.HANDLE)
        self._delete_object = _bind(gdi, "DeleteObject", wt.BOOL, wt.HANDLE)
        self._blit = _bind(
            gdi, "BitBlt", wt.BOOL, wt.HDC, ct.c_int, ct.c_int, ct.c_int,
            ct.c_int, wt.HDC, ct.c_int, ct.c_int, wt.DWORD,
        )
        self._flush = _bind(gdi, "GdiFlush", wt.BOOL)
        self._wow: int | None = None

    def find_wow(self) -> int | None:
        if self._wow and self._is_window(self._wow) and self._is_forever(self._wow):
            return self._wow
        self._wow = None
        foreground = self._foreground()
        if foreground and self._is_forever(foreground):
            self._wow = foreground
            return foreground
        found: list[int] = []

        def visit(window, _):
            if self._is_visible(window) and self._is_forever(window):
                found.append(window)
                return False
            return True

        self._enum_windows(self._enum_callback(visit), 0)
        self._wow = found[0] if found else None
        return self._wow

    def wow_windows(self) -> list[int]:
        found: list[int] = []

        def visit(window, _):
            if self._is_visible(window) and self._is_forever(window):
                found.append(window)
            return True

        self._enum_windows(self._enum_callback(visit), 0)
        return found

    def foreground(self) -> int | None:
        return self._foreground()

    def is_minimized(self, window: int) -> bool:
        return bool(self._is_iconic(window))

    def is_own(self, window: int) -> bool:
        return self._window_process(window) == os.getpid()

    def client_bounds(self, window: int) -> WindowBounds | None:
        previous_context = self._dpi_context(ct.c_void_p(-4))
        if not previous_context:
            return None
        try:
            rect = wt.RECT()
            point = wt.POINT(0, 0)
            if not self._client_rect(window, ct.byref(rect)) or not self._client_to_screen(window, ct.byref(point)):
                return None
            return WindowBounds(point.x, point.y, rect.right, rect.bottom)
        finally:
            self._dpi_context(previous_context)

    def _is_forever(self, window) -> bool:
        return self._query_forever(self._window_process(window))

    def _window_process(self, window) -> int:
        process_id = wt.DWORD()
        self._process_id(window, ct.byref(process_id))
        return process_id.value

    def _query_forever(self, process_id: int) -> bool:
        image = self._process_image(process_id)
        return image is not None and is_forever_image(image)

    def _process_image(self, process_id: int) -> PureWindowsPath | None:
        process = self._open_process(0x1000, False, process_id)
        if not process:
            return None
        try:
            name = ct.create_unicode_buffer(32768)
            capacity = wt.DWORD(len(name))
            if not self._image_name(process, 0, name, ct.byref(capacity)):
                return None
            return PureWindowsPath(name.value)
        finally:
            self._close(process)

    def _forever_image(self, window) -> PureWindowsPath | None:
        image = self._process_image(self._window_process(window))
        return image if image is not None and is_forever_image(image) else None

    def forever_executable(self) -> Path | None:
        foreground = self._foreground()
        image = self._forever_image(foreground) if foreground else None
        if image is not None:
            return Path(image)
        found: list[PureWindowsPath] = []

        def visit(window, _):
            if self._is_visible(window):
                candidate = self._forever_image(window)
                if candidate is not None:
                    found.append(candidate)
                    return False
            return True

        self._enum_windows(self._enum_callback(visit), 0)
        return Path(found[0]) if found else None

    def grab(self, x: int, y: int, width: int, height: int) -> bytes | None:
        previous_context = self._dpi_context(ct.c_void_p(-4))
        if not previous_context:
            return None
        screen = self._get_dc(None)
        if not screen:
            self._dpi_context(previous_context)
            return None
        memory = bitmap = selected = None
        try:
            memory = self._memory_dc(screen)
            if not memory:
                return None
            info = BitmapInfoHeader(ct.sizeof(BitmapInfoHeader), width, -height, 1, 32)
            pixels = ct.c_void_p()
            bitmap = self._create_bitmap(screen, ct.byref(info), 0, ct.byref(pixels), None, 0)
            if not bitmap or not pixels:
                return None
            selected = self._select_object(memory, bitmap)
            if not selected or not self._blit(memory, 0, 0, width, height, screen, x, y, 0x00CC0020):
                return None
            if not self._flush():
                return None
            return ct.string_at(pixels, width * height * 4)
        finally:
            if selected:
                self._select_object(memory, selected)
            if bitmap:
                self._delete_object(bitmap)
            if memory:
                self._delete_dc(memory)
            self._release_dc(None, screen)
            self._dpi_context(previous_context)


class WindowsCapture:
    def __init__(self, screen: Screen | None = None):
        self._screen = screen if screen is not None else WindowsScreen()
        self._columns = WIDE_COLUMNS
        self.game_window: object | None = None

    def _zones(self, client: WindowBounds) -> tuple[WindowBounds, ...]:
        return (block_zone(client, Corner.BOTTOM_RIGHT, self._columns),
                block_zone(client, Corner.BOTTOM_LEFT, self._columns))

    def read_block(self, prefer: Corner | None) -> BlockReading:
        screen = self._screen
        window = self.game_window = screen.find_wow()
        client = screen.client_bounds(window) if window is not None else None
        if window is None or client is None:
            return BlockReading("missing", None, None, ())
        zones = self._zones(client)
        if screen.is_minimized(window):
            return BlockReading("missing", None, None, zones, client)
        background = BlockReading("background", None, None, zones, client)
        front_before = self._front(window)
        if front_before == "other":
            return background
        corners = [prefer] if prefer is not None else []
        corners += [corner for corner in Corner if corner is not prefer]
        reading = BlockReading("missing", None, None, zones, client)
        other_generation = None
        for corner in corners:
            snapshot, generation = self._read_corner(client, corner)
            if snapshot is not None:
                self._columns = snapshot.columns
                zones = self._zones(client)
                reading = BlockReading("ok", snapshot, corner, zones, client)
                break
            if generation in ("older", "newer"):
                other_generation = other_generation or generation
        else:
            if other_generation == "newer":
                reading = BlockReading("newer", None, None, zones, client)
            elif other_generation == "older" or self._legacy(client):
                reading = BlockReading("legacy", None, None, zones, client)
        front_after = self._front(window)
        if front_after == "other":
            return background
        if front_before == "game" and front_after == "game":
            return reading
        if reading.snapshot is None:
            return background
        return BlockReading("ok", reading.snapshot, reading.corner, zones, client, game_in_front=False)

    def _front(self, window: object) -> Literal["game", "own", "other"]:
        front = self._screen.foreground()
        if front == window:
            return "game"
        return "own" if front and self._screen.is_own(front) else "other"

    def _read_corner(self, client: WindowBounds, corner: Corner
                     ) -> tuple[ChatSnapshot | None, Literal["current", "older", "newer"] | None]:
        x, y = grid_origin(client, corner)
        top = y + TILE_SIZE - CAPTURE_ROWS * TILE_SIZE
        if x < client.x or top < client.y:
            return None, None
        data = self._screen.grab(x, top, GRID_WIDTH, CAPTURE_ROWS * TILE_SIZE)
        if data is None:
            return None, None
        return (decode_capture(data, GRID_WIDTH, CAPTURE_ROWS, corner),
                capture_generation(data, GRID_WIDTH, CAPTURE_ROWS, corner))

    def _legacy(self, client: WindowBounds) -> bool:
        if client.width < SCREEN_INSET + GRID_WIDTH or client.height < SCREEN_INSET + TILE_SIZE:
            return False
        data = self._screen.grab(client.x + SCREEN_INSET, client.y + SCREEN_INSET, GRID_WIDTH, TILE_SIZE)
        return data is not None and is_legacy_header(data, GRID_WIDTH)

