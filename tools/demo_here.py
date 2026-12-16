"""Start tools/demo.py and move its window to the monitor that holds the VS Code window.

    python tools/demo_here.py [mobile | sandbox | new]

Windows only. It keeps running until the demo window is closed.
"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

u = ctypes.windll.user32
u.SetProcessDPIAware()
u.MonitorFromWindow.restype = wintypes.HANDLE
u.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]


class MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


u.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]


def windows():
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(h, _):
        if u.IsWindowVisible(h):
            title, kind = ctypes.create_unicode_buffer(300), ctypes.create_unicode_buffer(100)
            u.GetWindowTextW(h, title, 300)
            u.GetClassNameW(h, kind, 100)
            found.append((h, title.value, kind.value))
        return True

    u.EnumWindows(each, 0)
    return found


def flutter():
    return {h for h, _, kind in windows() if kind == "FLUTTER_RUNNER_WIN32_WINDOW"}


project, args = os.path.dirname(os.path.dirname(os.path.abspath(__file__))), sys.argv[1:]
editors = [h for h, title, _ in windows() if "Visual Studio Code" in title]
before = flutter()
own = args in (["sandbox"], ["new"])  # these start their own app, not tools/demo.py
if args == ["new"]:  # Daylo New on throw-away data of its own (set DAYLO_NEW_DATA to use a folder of your choice)
    import tempfile
    os.environ.setdefault("DAYLO_NEW_DATA", os.path.join(tempfile.gettempdir(), "daylo-new-demo"))
script = {"sandbox": os.path.join(project, "redesign_sandbox", "phone_app.py"), "new": os.path.join(project, "daylo_new", "dn_main.py")}.get(args[0] if args else "", os.path.join(project, "tools", "demo.py"))
demo = subprocess.Popen([sys.executable, script, *([] if own else args)], cwd=project)
for _ in range(120):
    time.sleep(0.5)
    new = flutter() - before
    if new and editors:
        time.sleep(2)  # the app sets its own size first
        info = MonitorInfo()
        info.cbSize = ctypes.sizeof(MonitorInfo)
        u.GetMonitorInfoW(u.MonitorFromWindow(editors[0], 2), ctypes.byref(info))
        area = info.rcWork
        for h in new:
            u.ShowWindow(h, 9)  # restore, so that it can be moved
            r = wintypes.RECT()
            u.GetWindowRect(h, ctypes.byref(r))
            w, height = min(r.right - r.left, area.right - area.left), min(r.bottom - r.top, area.bottom - area.top)
            x = area.left + (area.right - area.left - w) // 2
            y = area.top + (area.bottom - area.top - height) // 2
            for _ in range(2):  # a move between screens of different scaling needs a second pass
                u.MoveWindow(h, x, y, w, height, True)
            u.SetForegroundWindow(h)
        break
demo.wait()
