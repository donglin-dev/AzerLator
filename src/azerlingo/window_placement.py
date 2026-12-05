import ctypes as ct
import ctypes.wintypes as wt
from collections.abc import Sequence
from dataclasses import dataclass, replace

CONTROL_INSET = 8
MONITORINFOF_PRIMARY = 1


@dataclass(frozen=True)
class WindowBounds:
    x: int
    y: int
    width: int
    height: int

    @classmethod
    def from_json(cls, data: object) -> WindowBounds | None:
        if not isinstance(data, dict):
            return None
        values = [data.get(name) for name in ("x", "y", "width", "height")]
        if not all(type(value) is int for value in values) or values[2] <= 0 or values[3] <= 0:
            return None
        return cls(*values)

    def contains(self, x: int, y: int) -> bool:
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height

    def overlap(self, other: WindowBounds) -> int:
        width = min(self.x + self.width, other.x + other.width) - max(self.x, other.x)
        height = min(self.y + self.height, other.y + other.height) - max(self.y, other.y)
        return max(0, width) * max(0, height)

    def control_points(self) -> tuple[tuple[int, int], ...]:
        left, right = self.x + CONTROL_INSET, self.x + self.width - CONTROL_INSET
        top, bottom = self.y + CONTROL_INSET, self.y + self.height - CONTROL_INSET
        return (left, top), (self.x + self.width // 2, top), (right, top), (right, bottom)


def _scale(value: int, numerator: int, denominator: int) -> int:
    magnitude = (abs(value) * numerator * 2 + denominator) // (2 * denominator)
    return magnitude if value >= 0 else -magnitude


@dataclass(frozen=True)
class Screen:
    work: WindowBounds
    monitor: WindowBounds
    physical_work: WindowBounds
    physical_monitor: WindowBounds

    @classmethod
    def unscaled(cls, area: WindowBounds) -> Screen:
        return cls(area, area, area, area)

    def to_physical(self, x: int, y: int) -> tuple[int, int]:
        logical, physical = self.monitor, self.physical_monitor
        return (physical.x + _scale(x - logical.x, physical.width, logical.width),
                physical.y + _scale(y - logical.y, physical.height, logical.height))

    def to_logical(self, x: int, y: int) -> tuple[int, int]:
        logical, physical = self.monitor, self.physical_monitor
        return (logical.x + _scale(x - physical.x, logical.width, physical.width),
                logical.y + _scale(y - physical.y, logical.height, physical.height))


def to_physical(bounds: WindowBounds, screens: Sequence[Screen]) -> WindowBounds:
    hosts = [screen for screen in screens if bounds.overlap(screen.monitor)]
    if not hosts:
        return bounds
    host = max(hosts, key=lambda screen: bounds.overlap(screen.monitor))
    left, top = host.to_physical(bounds.x, bounds.y)
    right, bottom = host.to_physical(bounds.x + bounds.width, bounds.y + bounds.height)
    return WindowBounds(left, top, right - left, bottom - top)


def to_logical(bounds: WindowBounds, screens: Sequence[Screen]) -> WindowBounds:
    hosts = [screen for screen in screens if bounds.overlap(screen.physical_monitor)]
    if not hosts:
        return bounds
    host = max(hosts, key=lambda screen: bounds.overlap(screen.physical_monitor))
    left, top = host.to_logical(bounds.x, bounds.y)
    right, bottom = host.to_logical(bounds.x + bounds.width, bounds.y + bounds.height)
    return WindowBounds(left, top, right - left, bottom - top)


def overlaps_any(windows: Sequence[WindowBounds], areas: Sequence[WindowBounds]) -> bool:
    return any(window.overlap(area) for window in windows for area in areas)


def _clamp(window: WindowBounds, area: WindowBounds) -> WindowBounds:
    return replace(window, x=max(min(window.x, area.x + area.width - window.width), area.x),
                   y=max(min(window.y, area.y + area.height - window.height), area.y))


def avoid_zones(window: WindowBounds, zones: Sequence[WindowBounds], area: WindowBounds) -> WindowBounds:
    hits = [zone for zone in zones if window.overlap(zone)]
    if not hits:
        return window
    above = _clamp(replace(window, y=min(zone.y for zone in hits) - window.height), area)
    if not overlaps_any([above], zones):
        return above
    sideways = [_clamp(replace(window, x=x), area) for zone in hits
                for x in (zone.x - window.width, zone.x + zone.width)]
    clear = [candidate for candidate in sideways if not overlaps_any([candidate], zones)]
    return min(clear, key=lambda candidate: abs(candidate.x - window.x)) if clear else above


def _is_operable(window: WindowBounds, screens: Sequence[Screen]) -> bool:
    host = max(screens, key=lambda screen: window.overlap(screen.monitor))
    if not window.overlap(host.monitor):
        return False
    return all(any(screen.physical_work.contains(*host.to_physical(*point)) for screen in screens)
               for point in window.control_points())


def place_window(
    saved: WindowBounds | None, screens: Sequence[Screen], *,
    default: WindowBounds, minimum: tuple[int, int],
) -> WindowBounds:
    if saved is None or not screens:
        return default
    window = replace(saved, width=max(saved.width, minimum[0]), height=max(saved.height, minimum[1]))
    if _is_operable(window, screens):
        return window
    areas = [screen.work for screen in screens]
    area = max(areas, key=window.overlap) if any(map(window.overlap, areas)) else areas[0]
    width, height = min(window.width, area.width), min(window.height, area.height)
    return WindowBounds(
        min(max(window.x, area.x), area.x + area.width - width),
        min(max(window.y, area.y), area.y + area.height - height),
        width, height,
    )


class _MonitorInfo(ct.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


_MonitorEnumProc = ct.WINFUNCTYPE(wt.BOOL, wt.HMONITOR, wt.HDC, ct.POINTER(wt.RECT), wt.LPARAM)
PER_MONITOR_AWARE_V2 = ct.c_void_p(-4)


def _bounds(rect: wt.RECT) -> WindowBounds:
    return WindowBounds(rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)


def _monitors(user: ct.WinDLL) -> dict[int, tuple[bool, WindowBounds, WindowBounds]]:
    enumerate_monitors = user.EnumDisplayMonitors
    enumerate_monitors.argtypes = [wt.HDC, ct.POINTER(wt.RECT), _MonitorEnumProc, wt.LPARAM]
    enumerate_monitors.restype = wt.BOOL
    monitor_info = user.GetMonitorInfoW
    monitor_info.argtypes = [wt.HMONITOR, ct.POINTER(_MonitorInfo)]
    monitor_info.restype = wt.BOOL
    found: dict[int, tuple[bool, WindowBounds, WindowBounds]] = {}

    def collect(monitor: int, _dc: int, _rect: object, _data: int) -> bool:
        info = _MonitorInfo(cbSize=ct.sizeof(_MonitorInfo))
        if monitor_info(monitor, ct.byref(info)):
            found[monitor] = (bool(info.dwFlags & MONITORINFOF_PRIMARY), _bounds(info.rcMonitor), _bounds(info.rcWork))
        return True

    enumerate_monitors(None, None, _MonitorEnumProc(collect), 0)
    return found


def screens() -> list[Screen]:
    user = ct.WinDLL("user32")
    set_context = user.SetThreadDpiAwarenessContext
    set_context.argtypes = [ct.c_void_p]
    set_context.restype = ct.c_void_p
    logical = _monitors(user)
    previous = set_context(PER_MONITOR_AWARE_V2)
    try:
        physical = _monitors(user)
    finally:
        set_context(previous)
    found = [(primary, Screen(work, monitor, physical[handle][2], physical[handle][1]))
             for handle, (primary, monitor, work) in logical.items() if handle in physical]
    return [screen for _primary, screen in sorted(found, key=lambda item: not item[0])]
