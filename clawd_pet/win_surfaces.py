"""Win32 API surface detection (taskbar work area + visible top window ledges).

Uses only Python's standard-library `ctypes` calling public Windows APIs
(`GetWindowRect`, `EnumWindows`, `GetMonitorInfoW`, `DwmGetWindowAttribute`).
Never inspects process names, command lines, or external application files.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass


@dataclass(frozen=True)
class Surface:
    """A horizontal walkable ledge in virtual screen coordinates."""

    left: int
    right: int
    y: int
    is_taskbar: bool = False
    hwnd: int = 0

    @property
    def width(self) -> int:
        return self.right - self.left


@dataclass(frozen=True)
class MonitorArea:
    """Work area and full bounds of a Windows display monitor."""

    left: int
    top: int
    right: int
    bottom: int
    full_left: int
    full_top: int
    full_right: int
    full_bottom: int


# Win32 constants
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TRANSPARENT = 0x00000020
WS_EX_NOACTIVATE = 0x08000000
DWMWA_CLOAKED = 14
DWMWA_EXTENDED_FRAME_BOUNDS = 9
MONITOR_DEFAULTTONEAREST = 2
MIN_LEDGE_WIDTH = 120
MIN_WINDOW_HEIGHT = 80


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wintypes.DWORD),
    ]


_user32 = ctypes.windll.user32
try:
    _dwmapi = ctypes.windll.dwmapi
except OSError:
    _dwmapi = None
try:
    _shcore = ctypes.windll.shcore
except OSError:
    _shcore = None


def _get_monitor_scale(hmon: int) -> float:
    """Return effective DPI scale factor (e.g. 1.0, 1.25, 1.5) for a monitor."""
    if _shcore is not None and hmon:
        dpi_x = ctypes.c_uint(96)
        dpi_y = ctypes.c_uint(96)
        # MDT_EFFECTIVE_DPI = 0
        hr = _shcore.GetDpiForMonitor(
            wintypes.HMONITOR(hmon), 0, ctypes.byref(dpi_x), ctypes.byref(dpi_y)
        )
        if hr == 0 and dpi_x.value > 0:
            return dpi_x.value / 96.0
    try:
        dpi = _user32.GetDpiForSystem()
        if dpi > 0:
            return dpi / 96.0
    except Exception:
        pass
    return 1.0


def _get_scale_for_rect(left: int, top: int, right: int, bottom: int) -> float:
    rect = RECT(left, top, right, bottom)
    hmon = _user32.MonitorFromRect(ctypes.byref(rect), MONITOR_DEFAULTTONEAREST)
    return _get_monitor_scale(hmon)

_EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
_MonitorEnumProc = ctypes.WINFUNCTYPE(
    wintypes.BOOL,
    wintypes.HMONITOR,
    wintypes.HDC,
    ctypes.POINTER(RECT),
    wintypes.LPARAM,
)


def get_monitors() -> list[MonitorArea]:
    """Return work areas for all active monitors."""
    monitors: list[MonitorArea] = []

    def _cb(hmon: int, _hdc: int, _lprect: object, _lparam: int) -> bool:
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        if _user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
            s = _get_monitor_scale(hmon)
            w = info.rcWork
            m = info.rcMonitor
            monitors.append(
                MonitorArea(
                    left=int(round(w.left / s)),
                    top=int(round(w.top / s)),
                    right=int(round(w.right / s)),
                    bottom=int(round(w.bottom / s)),
                    full_left=int(round(m.left / s)),
                    full_top=int(round(m.top / s)),
                    full_right=int(round(m.right / s)),
                    full_bottom=int(round(m.bottom / s)),
                )
            )
        return True

    _user32.EnumDisplayMonitors(0, 0, _MonitorEnumProc(_cb), 0)
    if not monitors:
        rect = RECT()
        # SPI_GETWORKAREA = 0x0030
        if _user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
            s = _get_scale_for_rect(rect.left, rect.top, rect.right, rect.bottom)
            monitors.append(
                MonitorArea(
                    left=int(round(rect.left / s)),
                    top=int(round(rect.top / s)),
                    right=int(round(rect.right / s)),
                    bottom=int(round(rect.bottom / s)),
                    full_left=int(round(rect.left / s)),
                    full_top=int(round(rect.top / s)),
                    full_right=int(round(rect.right / s)),
                    full_bottom=int(round(rect.bottom / s)),
                )
            )
        else:
            monitors.append(MonitorArea(0, 0, 1920, 1040, 0, 0, 1920, 1080))
    return monitors


def get_primary_work_area() -> MonitorArea:
    """Return the primary monitor's work area in Qt DIP coordinates."""
    rect = RECT()
    if _user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
        s = _get_scale_for_rect(rect.left, rect.top, rect.right, rect.bottom)
        return MonitorArea(
            left=int(round(rect.left / s)),
            top=int(round(rect.top / s)),
            right=int(round(rect.right / s)),
            bottom=int(round(rect.bottom / s)),
            full_left=int(round(rect.left / s)),
            full_top=int(round(rect.top / s)),
            full_right=int(round(rect.right / s)),
            full_bottom=int(round(rect.bottom / s)),
        )
    return get_monitors()[0]


def get_monitor_for_point(x: int, y: int) -> MonitorArea:
    """Find the monitor whose work area contains or is nearest to (x, y)."""
    monitors = get_monitors()
    for mon in monitors:
        if mon.full_left <= x < mon.full_right and mon.full_top <= y < mon.full_bottom:
            return mon
    # Nearest monitor center fallback
    best = monitors[0]
    best_dist = float("inf")
    for mon in monitors:
        cx = (mon.left + mon.right) * 0.5
        cy = (mon.top + mon.bottom) * 0.5
        d = (cx - x) ** 2 + (cy - y) ** 2
        if d < best_dist:
            best_dist = d
            best = mon
    return best


def _is_window_cloaked(hwnd: int) -> bool:
    if _dwmapi is None:
        return False
    cloaked = ctypes.c_int(0)
    hr = _dwmapi.DwmGetWindowAttribute(
        wintypes.HWND(hwnd),
        wintypes.DWORD(DWMWA_CLOAKED),
        ctypes.byref(cloaked),
        ctypes.sizeof(cloaked),
    )
    return hr == 0 and cloaked.value != 0


def _get_window_rect(hwnd: int) -> RECT | None:
    """Get visual window bounds in Qt DIP coords via DWM (or GetWindowRect fallback)."""
    rect = RECT()
    got = False
    if _dwmapi is not None:
        hr = _dwmapi.DwmGetWindowAttribute(
            wintypes.HWND(hwnd),
            wintypes.DWORD(DWMWA_EXTENDED_FRAME_BOUNDS),
            ctypes.byref(rect),
            ctypes.sizeof(rect),
        )
        if hr == 0 and rect.right > rect.left and rect.bottom > rect.top:
            got = True
    if not got and _user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect)):
        if rect.right > rect.left and rect.bottom > rect.top:
            got = True
    if not got:
        return None
    s = _get_scale_for_rect(rect.left, rect.top, rect.right, rect.bottom)
    return RECT(
        int(round(rect.left / s)),
        int(round(rect.top / s)),
        int(round(rect.right / s)),
        int(round(rect.bottom / s)),
    )


def _subtract_intervals(
    base_left: int, base_right: int, occluders: list[tuple[int, int]]
) -> list[tuple[int, int]]:
    """Subtract horizontal occluded spans from [base_left, base_right]."""
    spans = [(base_left, base_right)]
    for o_left, o_right in occluders:
        next_spans: list[tuple[int, int]] = []
        for s_left, s_right in spans:
            if o_right <= s_left or o_left >= s_right:
                next_spans.append((s_left, s_right))
            else:
                if o_left > s_left:
                    next_spans.append((s_left, o_left))
                if o_right < s_right:
                    next_spans.append((o_right, s_right))
        spans = next_spans
        if not spans:
            break
    return spans


def get_window_ledges(own_hwnd: int = 0) -> list[Surface]:
    """Enumerate visible top edges of non-minimized, unoccluded desktop windows."""
    monitors = get_monitors()
    raw_windows: list[tuple[int, RECT]] = []

    def _enum_cb(hwnd: int, _lparam: int) -> bool:
        if hwnd == own_hwnd:
            return True
        if not _user32.IsWindowVisible(hwnd) or _user32.IsIconic(hwnd):
            return True
        exstyle = _user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if exstyle & (WS_EX_TOOLWINDOW | WS_EX_TRANSPARENT):
            return True
        if _is_window_cloaked(hwnd):
            return True
        rect = _get_window_rect(hwnd)
        if rect is None:
            return True
        w = rect.right - rect.left
        h = rect.bottom - rect.top
        if w < MIN_LEDGE_WIDTH or h < MIN_WINDOW_HEIGHT:
            return True
        # Ignore full-screen/shell desktop host windows covering entire monitor top
        for mon in monitors:
            if (
                rect.left <= mon.full_left + 2
                and rect.right >= mon.full_right - 2
                and rect.top <= mon.full_top + 2
                and rect.bottom >= mon.full_bottom - 2
            ):
                return True
        raw_windows.append((hwnd, rect))
        return True

    _user32.EnumWindows(_EnumWindowsProc(_enum_cb), 0)

    # EnumWindows yields windows in top-to-bottom Z-order.
    # For each window's top edge, subtract horizontal spans covered by higher windows.
    ledges: list[Surface] = []
    higher_rects: list[RECT] = []

    for hwnd, rect in raw_windows:
        top_y = rect.top
        # Only accept ledges that leave enough headroom above them for Clawd
        mon = get_monitor_for_point((rect.left + rect.right) // 2, max(top_y, 0))
        if top_y < mon.top + 48 or top_y > mon.bottom - 24:
            higher_rects.append(rect)
            continue

        # Clamp ledge inside monitor work area
        ledge_left = max(rect.left + 8, mon.left)
        ledge_right = min(rect.right - 8, mon.right)
        if ledge_right - ledge_left < MIN_LEDGE_WIDTH:
            higher_rects.append(rect)
            continue

        occluders: list[tuple[int, int]] = []
        for hr in higher_rects:
            # A higher window occludes this top edge if it overlaps vertically around top_y
            if hr.top <= top_y + 12 and hr.bottom >= top_y - 36:
                occluders.append((hr.left, hr.right))

        visible_spans = _subtract_intervals(ledge_left, ledge_right, occluders)
        for s_left, s_right in visible_spans:
            if s_right - s_left >= MIN_LEDGE_WIDTH:
                ledges.append(
                    Surface(
                        left=s_left,
                        right=s_right,
                        y=top_y,
                        is_taskbar=False,
                        hwnd=hwnd,
                    )
                )

        higher_rects.append(rect)
        if len(ledges) >= 12:
            break

    return ledges


def get_all_surfaces(own_hwnd: int = 0, include_windows: bool = True) -> list[Surface]:
    """Return taskbar floor surfaces for all monitors plus optional window ledges."""
    surfaces: list[Surface] = []
    for mon in get_monitors():
        surfaces.append(
            Surface(
                left=mon.left,
                right=mon.right,
                y=mon.bottom,
                is_taskbar=True,
                hwnd=0,
            )
        )
    if include_windows:
        surfaces.extend(get_window_ledges(own_hwnd=own_hwnd))
    return surfaces


def find_surface_below(
    center_x: int,
    feet_y: int,
    own_hwnd: int = 0,
    include_windows: bool = True,
    tolerance_above: int = 10,
) -> Surface:
    """Find the highest valid surface at or below (center_x, feet_y)."""
    surfaces = get_all_surfaces(own_hwnd=own_hwnd, include_windows=include_windows)
    best: Surface | None = None
    best_y = 10**9

    for surf in surfaces:
        if surf.left <= center_x <= surf.right:
            if surf.y >= feet_y - tolerance_above and surf.y < best_y:
                best = surf
                best_y = surf.y

    if best is not None:
        return best

    mon = get_monitor_for_point(center_x, feet_y)
    return Surface(left=mon.left, right=mon.right, y=mon.bottom, is_taskbar=True, hwnd=0)


def get_cursor_pos() -> tuple[int, int] | None:
    """Return current global mouse cursor position in Qt DIP coordinates."""
    pt = wintypes.POINT()
    if not _user32.GetCursorPos(ctypes.byref(pt)):
        return None
    hmon = _user32.MonitorFromPoint(pt, MONITOR_DEFAULTTONEAREST)
    s = _get_monitor_scale(hmon)
    return int(round(pt.x / s)), int(round(pt.y / s))


def get_window_ledge_fast(hwnd: int) -> Surface | None:
    """Fast per-frame check of a single tracked window's top edge (no EnumWindows)."""
    if not hwnd:
        return None
    if not _user32.IsWindow(hwnd) or not _user32.IsWindowVisible(hwnd) or _user32.IsIconic(hwnd):
        return None
    if _is_window_cloaked(hwnd):
        return None
    rect = _get_window_rect(hwnd)
    if rect is None:
        return None
    if rect.right - rect.left < MIN_LEDGE_WIDTH or rect.bottom - rect.top < MIN_WINDOW_HEIGHT:
        return None
    return Surface(
        left=rect.left + 8,
        right=rect.right - 8,
        y=rect.top,
        is_taskbar=False,
        hwnd=hwnd,
    )


def refresh_window_surface(hwnd: int, center_x: int, own_hwnd: int = 0) -> Surface | None:
    """Check if the window ledge Clawd is currently standing on still exists & is visible."""
    if hwnd == 0:
        return None
    for ledge in get_window_ledges(own_hwnd=own_hwnd):
        if ledge.hwnd == hwnd and ledge.left - 16 <= center_x <= ledge.right + 16:
            return ledge
    return None
