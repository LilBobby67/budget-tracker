"""Windows-only title-bar tinting (DWM) for the Flet desktop window. Safe no-ops elsewhere."""

from __future__ import annotations

import os
import sys
from typing import Dict, List, Optional


def hex_to_win32_colorref(hex_color: str) -> Optional[int]:
    """Convert '#RRGGBB' hex color string to Win32 COLORREF (0x00BBGGRR)."""
    s = (hex_color or "").strip().lstrip("#")
    if len(s) != 6:
        return None
    try:
        r = int(s[0:2], 16)
        g = int(s[2:4], 16)
        b = int(s[4:6], 16)
        return (b << 16) | (g << 8) | r
    except ValueError:
        return None


def find_flet_windows_hwnd(title_hint: str = "") -> Optional[int]:
    """Locate the top-level Win32 HWND for this Flet desktop client window."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        user32 = ctypes.windll.user32

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260),
            ]

        kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
        kernel32.Process32FirstW.restype = wintypes.BOOL
        kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
        kernel32.Process32NextW.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        my_pid = os.getpid()
        parent_to_children: Dict[int, List[int]] = {}
        snap = kernel32.CreateToolhelp32Snapshot(0x2, 0)
        if snap and snap != wintypes.HANDLE(-1).value:
            try:
                pe = PROCESSENTRY32W()
                pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
                ok = kernel32.Process32FirstW(snap, ctypes.byref(pe))
                while ok:
                    parent_to_children.setdefault(int(pe.th32ParentProcessID), []).append(int(pe.th32ProcessID))
                    ok = kernel32.Process32NextW(snap, ctypes.byref(pe))
            finally:
                kernel32.CloseHandle(snap)

        descendant_pids = {my_pid}
        queue = [my_pid]
        while queue:
            cur = queue.pop()
            for child_pid in parent_to_children.get(cur, ()):
                if child_pid not in descendant_pids:
                    descendant_pids.add(child_pid)
                    queue.append(child_pid)

        EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        pid_matches: List[int] = []
        title_matches: List[int] = []
        title_target = (title_hint or "").strip()

        def _enum_cb(hwnd, _lparam):
            if user32.GetWindow(hwnd, 4):
                return True
            cls_buf = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hwnd, cls_buf, 64)
            if cls_buf.value != "FLUTTER_RUNNER_WIN32_WINDOW":
                return True
            wpid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(wpid))
            if int(wpid.value) in descendant_pids:
                pid_matches.append(int(hwnd))
            elif title_target:
                t_len = user32.GetWindowTextLengthW(hwnd)
                if t_len > 0:
                    t_buf = ctypes.create_unicode_buffer(t_len + 1)
                    user32.GetWindowTextW(hwnd, t_buf, t_len + 1)
                    if t_buf.value.strip() == title_target:
                        title_matches.append(int(hwnd))
            return True

        user32.EnumWindows(EnumWindowsProc(_enum_cb), 0)
        if pid_matches:
            return pid_matches[0]
        if title_matches:
            return title_matches[0]
    except Exception:
        pass
    return None


def apply_win32_dwm_titlebar(hwnd: int, is_dark: bool, caption_hex: str, text_hex: str, border_hex: str) -> bool:
    """Apply seamless Windows 11/10 DWM caption, text, border, rounded corners, and dark/light glyph mode."""
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        import ctypes

        dwmapi = ctypes.windll.dwmapi
        user32 = ctypes.windll.user32
        if not user32.IsWindow(hwnd):
            return False

        dark_val = ctypes.c_int(1 if is_dark else 0)
        if dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark_val), ctypes.sizeof(dark_val)) != 0:
            dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(dark_val), ctypes.sizeof(dark_val))

        corner_pref = ctypes.c_int(2)
        dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner_pref), ctypes.sizeof(corner_pref))

        cap_ref = hex_to_win32_colorref(caption_hex)
        if cap_ref is not None:
            c_cap = ctypes.c_uint32(cap_ref)
            dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(c_cap), ctypes.sizeof(c_cap))

        txt_ref = hex_to_win32_colorref(text_hex)
        if txt_ref is not None:
            c_txt = ctypes.c_uint32(txt_ref)
            dwmapi.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(c_txt), ctypes.sizeof(c_txt))

        brd_ref = hex_to_win32_colorref(border_hex)
        if brd_ref is not None:
            c_brd = ctypes.c_uint32(brd_ref)
            dwmapi.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(c_brd), ctypes.sizeof(c_brd))

        user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0037)
        return True
    except Exception:
        return False
