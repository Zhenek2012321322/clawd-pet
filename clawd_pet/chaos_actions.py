"""Opt-in experimental playful desktop interaction actions (OFF by default).

Both capabilities — typing playful text into active input fields and clicking
nearby buttons — are strictly disabled by default and clearly marked as
dangerous in the UI. When enabled by the user, built-in safeguards ensure:
- Typing ONLY sends printable Unicode characters (never Enter, Ctrl, Alt, Del,
  Backspace, or shortcuts).
- Clicking avoids window titlebar close/minimize/maximize corners (`[X]`) and
  restores the user's cursor immediately after a poke.
"""

from __future__ import annotations

import ctypes
import math
import random
from ctypes import wintypes

from .win_surfaces import (
    RECT,
    _get_scale_for_rect,
    _get_window_rect,
    get_monitor_for_point,
    get_window_ledges,
)

WM_CLOSE = 0x0010
_PROTECTED_WINDOW_CLASSES = {
    "shell_traywnd",
    "shell_secondarytraywnd",
    "progman",
    "workerw",
    "windows.ui.core.corewindow",
    "dv2controlhost",
    "notifyiconoverflowwindow",
}


_user32 = ctypes.windll.user32

# Win32 SendInput structures (64-bit safe)
INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_KEYUP = 0x0002
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004

ULONG_PTR = ctypes.c_size_t


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", _MOUSEINPUT),
        ("ki", _KEYBDINPUT),
        ("hi", _HARDWAREINPUT),
    ]


class _INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("union", _INPUT_UNION),
    ]


class _GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("hwndActive", wintypes.HWND),
        ("hwndFocus", wintypes.HWND),
        ("hwndCapture", wintypes.HWND),
        ("hwndMenuOwner", wintypes.HWND),
        ("hwndMoveSize", wintypes.HWND),
        ("hwndCaret", wintypes.HWND),
        ("rcCaret", RECT),
    ]


_EnumChildProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

# Playful, completely printable snippets (strictly NO newlines, NO Enter, NO shortcuts)
PLAYFUL_SNIPPETS: tuple[str, ...] = (
    " :3",
    " >_ hi",
    " ^_^",
    " *tap*",
    " clawd",
    " // crab",
    " ...",
    " <3",
)


def find_nearby_input_caret(
    clawd_x: float,
    clawd_y: float,
    own_hwnd: int = 0,
    max_dist: float = 340.0,
) -> tuple[int, int] | None:
    """Return screen (DIP) coordinates of an active text caret if one is nearby."""
    fg = _user32.GetForegroundWindow()
    if not fg or fg == own_hwnd:
        return None

    tid = _user32.GetWindowThreadProcessId(fg, None)
    if not tid:
        return None

    gti = _GUITHREADINFO()
    gti.cbSize = ctypes.sizeof(_GUITHREADINFO)
    if not _user32.GetGUIThreadInfo(tid, ctypes.byref(gti)):
        return None

    # Primary check: real Win32 text caret inside an active input control
    if gti.hwndCaret and gti.hwndCaret != own_hwnd:
        pt = wintypes.POINT(gti.rcCaret.left, gti.rcCaret.bottom)
        if _user32.ClientToScreen(gti.hwndCaret, ctypes.byref(pt)):
            s = _get_scale_for_rect(pt.x, pt.y, pt.x + 1, pt.y + 1)
            cx = int(round(pt.x / s))
            cy = int(round(pt.y / s))
            if math.hypot(cx - clawd_x, cy - clawd_y) <= max_dist:
                return cx, cy

    # Fallback: check if the focused window is a known text edit control near Clawd
    if gti.hwndFocus and gti.hwndFocus != own_hwnd:
        cls_buf = ctypes.create_unicode_buffer(64)
        _user32.GetClassNameW(gti.hwndFocus, cls_buf, 64)
        cls_name = cls_buf.value.lower()
        is_text_like = any(
            k in cls_name for k in ("edit", "richedit", "scintilla", "textbox", "input")
        )
        if is_text_like:
            rect = _get_window_rect(gti.hwndFocus)
            if rect is not None:
                cx = (rect.left + rect.right) // 2
                cy = (rect.top + rect.bottom) // 2
                if math.hypot(cx - clawd_x, cy - clawd_y) <= max_dist:
                    return cx, cy

    return None


def send_unicode_char(ch: str) -> bool:
    """Send a single safe printable Unicode character via Win32 SendInput."""
    if not ch or ord(ch) < 32 or ch in ("\r", "\n", "\t"):
        return False
    code = ord(ch)
    inputs = (_INPUT * 2)()
    inputs[0].type = INPUT_KEYBOARD
    inputs[0].union.ki = _KEYBDINPUT(0, code, KEYEVENTF_UNICODE, 0, 0)
    inputs[1].type = INPUT_KEYBOARD
    inputs[1].union.ki = _KEYBDINPUT(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0)
    sent = _user32.SendInput(2, ctypes.byref(inputs), ctypes.sizeof(_INPUT))
    return sent == 2


def pick_playful_snippet() -> str:
    return random.choice(PLAYFUL_SNIPPETS)


def _is_safe_click_target(x: int, y: int, top_rect: RECT) -> bool:
    """Avoid dangerous zones: window titlebar right-side close/max/min buttons & taskbar."""
    # Avoid entire top titlebar strip (especially [—] [□] [X] buttons)
    if y < top_rect.top + 48:
        return False
    # Avoid outer 10px resize border
    if x < top_rect.left + 12 or x > top_rect.right - 12 or y > top_rect.bottom - 12:
        return False
    # Avoid taskbar region
    mon = get_monitor_for_point(x, y)
    if y >= mon.bottom - 6:
        return False
    return True


def find_nearby_button(
    clawd_x: float,
    clawd_y: float,
    own_hwnd: int = 0,
    max_dist: float = 210.0,
) -> tuple[int, int] | None:
    """Find a visible safe button near Clawd inside the foreground window."""
    fg = _user32.GetForegroundWindow()
    if not fg or fg == own_hwnd or _user32.IsIconic(fg):
        return None

    top_rect = _get_window_rect(fg)
    if top_rect is None:
        return None

    # Clawd should actually be near/over the foreground window
    if not (
        top_rect.left - 80 <= clawd_x <= top_rect.right + 80
        and top_rect.top - 80 <= clawd_y <= top_rect.bottom + 80
    ):
        return None

    candidates: list[tuple[float, int, int]] = []
    cls_buf = ctypes.create_unicode_buffer(64)

    def _cb(child_hwnd: int, _lparam: int) -> bool:
        if not _user32.IsWindowVisible(child_hwnd) or not _user32.IsWindowEnabled(child_hwnd):
            return True
        _user32.GetClassNameW(child_hwnd, cls_buf, 64)
        cls = cls_buf.value.lower()
        if "button" not in cls and "pushbutton" not in cls:
            return True
        r = _get_window_rect(child_hwnd)
        if r is None:
            return True
        w = r.right - r.left
        h = r.bottom - r.top
        if w < 16 or h < 14 or w > 360 or h > 100:
            return True
        cx = (r.left + r.right) // 2
        cy = (r.top + r.bottom) // 2
        if not _is_safe_click_target(cx, cy, top_rect):
            return True
        d = math.hypot(cx - clawd_x, cy - clawd_y)
        if d <= max_dist:
            candidates.append((d, cx, cy))
        return True

    _user32.EnumChildWindows(fg, _EnumChildProc(_cb), 0)
    if candidates:
        candidates.sort(key=lambda item: item[0])
        _, bx, by = candidates[0]
        return bx, by

    # Fallback for modern/custom UI apps without Win32 child Button HWNDs:
    # poke a safe client-area spot right beside Clawd's paw (never titlebar/close!).
    poke_x = int(round(clawd_x + random.choice((-26, 26))))
    poke_y = int(round(clawd_y + 10))
    if _is_safe_click_target(poke_x, poke_y, top_rect):
        return poke_x, poke_y
    return None


def click_screen_point_dip(dip_x: int, dip_y: int) -> bool:
    """Perform a single brief left click at (dip_x, dip_y) and restore cursor."""
    old_pt = wintypes.POINT()
    had_old = bool(_user32.GetCursorPos(ctypes.byref(old_pt)))

    # Convert DIP back to physical screen pixels for SetCursorPos
    s = _get_scale_for_rect(dip_x, dip_y, dip_x + 1, dip_y + 1)
    phys_x = int(round(dip_x * s))
    phys_y = int(round(dip_y * s))

    _user32.SetCursorPos(phys_x, phys_y)
    inputs = (_INPUT * 2)()
    inputs[0].type = INPUT_MOUSE
    inputs[0].union.mi = _MOUSEINPUT(0, 0, 0, MOUSEEVENTF_LEFTDOWN, 0, 0)
    inputs[1].type = INPUT_MOUSE
    inputs[1].union.mi = _MOUSEINPUT(0, 0, 0, MOUSEEVENTF_LEFTUP, 0, 0)
    sent = _user32.SendInput(2, ctypes.byref(inputs), ctypes.sizeof(_INPUT))

    if had_old:
        _user32.SetCursorPos(old_pt.x, old_pt.y)
    return sent == 2


def find_closable_window(own_hwnd: int = 0) -> tuple[int, int, int] | None:
    """Find a visible regular desktop window and its top-right [X] coordinates (DIP).

    Strictly skips Clawd's own window, the taskbar, and Windows desktop shell hosts.
    """
    ledges = get_window_ledges(own_hwnd=own_hwnd)
    cls_buf = ctypes.create_unicode_buffer(128)
    candidates: list[tuple[int, int, int]] = []

    for ledge in ledges:
        hwnd = ledge.hwnd
        if not hwnd or hwnd == own_hwnd:
            continue
        _user32.GetClassNameW(hwnd, cls_buf, 128)
        cls = cls_buf.value.lower()
        if cls in _PROTECTED_WINDOW_CLASSES:
            continue
        rect = _get_window_rect(hwnd)
        if rect is None:
            continue
        # Close [X] button sits near the top-right corner of standard Windows frames
        close_x = rect.right - 22
        close_y = rect.top + 16
        candidates.append((hwnd, close_x, close_y))

    if not candidates:
        return None
    return random.choice(candidates)


def close_window_politely(hwnd: int, own_hwnd: int = 0) -> bool:
    """Send a standard WM_CLOSE message (lets apps prompt to save unsaved work)."""
    if not hwnd or hwnd == own_hwnd:
        return False
    if not _user32.IsWindow(hwnd) or not _user32.IsWindowVisible(hwnd):
        return False
    cls_buf = ctypes.create_unicode_buffer(128)
    _user32.GetClassNameW(hwnd, cls_buf, 128)
    if cls_buf.value.lower() in _PROTECTED_WINDOW_CLASSES:
        return False
    return bool(_user32.PostMessageW(wintypes.HWND(hwnd), WM_CLOSE, 0, 0))
