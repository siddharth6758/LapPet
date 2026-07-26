"""Thin OS-specific helpers, all optional.

Everything here degrades to a portable fallback so the app still runs on
non-Windows platforms (with slightly coarser idle detection and whatever
click-through support the window manager offers).
"""

from __future__ import annotations

import sys

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:  # pragma: no cover - exercised only on Windows
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    GWL_EXSTYLE = -20
    WS_EX_TRANSPARENT = 0x00000020
    WS_EX_NOACTIVATE = 0x08000000
    WS_EX_TOOLWINDOW = 0x00000080

    HWND_TOPMOST = -1
    SWP_NOSIZE = 0x0001
    SWP_NOMOVE = 0x0002
    SWP_NOACTIVATE = 0x0010
    SWP_SHOWWINDOW = 0x0040

    WM_HOTKEY = 0x0312
    MOD_ALT = 0x0001
    MOD_CONTROL = 0x0002
    MOD_SHIFT = 0x0004
    MOD_NOREPEAT = 0x4000

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    _get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
    _set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
    _get_long.restype = ctypes.c_void_p
    _set_long.restype = ctypes.c_void_p
    _set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]


def system_idle_seconds() -> float | None:
    """Seconds since the last keyboard/mouse input, or None if unsupported."""
    if not IS_WINDOWS:
        return None
    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    if not user32.GetLastInputInfo(ctypes.byref(info)):
        return None
    # GetTickCount wraps every ~49 days; mask keeps the delta sane.
    elapsed = (kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF
    return elapsed / 1000.0


def set_click_through(hwnd: int, enabled: bool) -> bool:
    """Let mouse input fall through the window to whatever is underneath."""
    if not IS_WINDOWS or not hwnd:
        return False
    style = _get_long(wintypes.HWND(hwnd), GWL_EXSTYLE)
    style = int(style or 0)
    new = style | WS_EX_TRANSPARENT if enabled else style & ~WS_EX_TRANSPARENT
    if new != style:
        _set_long(wintypes.HWND(hwnd), GWL_EXSTYLE, ctypes.c_void_p(new))
    return True


def make_noactivate(hwnd: int) -> bool:
    """Stop the overlay from ever taking keyboard focus from other apps."""
    if not IS_WINDOWS or not hwnd:
        return False
    style = int(_get_long(wintypes.HWND(hwnd), GWL_EXSTYLE) or 0)
    _set_long(
        wintypes.HWND(hwnd),
        GWL_EXSTYLE,
        ctypes.c_void_p(style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW),
    )
    return True


def bump_topmost(hwnd: int) -> bool:
    """Re-assert always-on-top; other apps can push us down over time."""
    if not IS_WINDOWS or not hwnd:
        return False
    user32.SetWindowPos(
        wintypes.HWND(hwnd),
        wintypes.HWND(HWND_TOPMOST),
        0,
        0,
        0,
        0,
        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
    )
    return True


def register_hotkey(hwnd: int, hotkey_id: int, mods: int, vk: int) -> bool:
    if not IS_WINDOWS or not hwnd:
        return False
    return bool(user32.RegisterHotKey(wintypes.HWND(hwnd), hotkey_id, mods, vk))


def unregister_hotkey(hwnd: int, hotkey_id: int) -> None:
    if IS_WINDOWS and hwnd:
        user32.UnregisterHotKey(wintypes.HWND(hwnd), hotkey_id)


def hotkey_id_from_message(message_ptr: int) -> int | None:
    """Return the hotkey id if the native message is a WM_HOTKEY."""
    if not IS_WINDOWS:
        return None
    try:
        msg = wintypes.MSG.from_address(int(message_ptr))
    except (TypeError, ValueError):
        return None
    if msg.message == WM_HOTKEY:
        return int(msg.wParam)
    return None


# Convenience constants re-exported for callers that avoid the win32 import.
FEED_HOTKEY_MODS = (MOD_CONTROL | MOD_ALT | MOD_NOREPEAT) if IS_WINDOWS else 0
VK_F = 0x46
VK_T = 0x54
