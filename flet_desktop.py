"""GPU-accelerated PC Desktop Budget Tracker built with Flet 1.x.

Preserves the exact 16:9 widescreen desktop layout, all 5 workspaces, 8 reorderable/resizable
KPI sidebar cards, dialogs, keyboard shortcuts, and 100% data/translation compatibility with
`budget_data_manager.py`, `translations.py`, `budget_app.py`, and `flet_app.py`.
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
import math
import os
import sys
import threading
import time
import calendar
from typing import Any, Callable, Dict, List, Optional, Tuple


def _ensure_real_flet_desktop_loaded() -> None:
    """Prevent this script (named `flet_desktop.py`) from shadowing the `flet_desktop` runtime package."""
    this_dir = os.path.normcase(os.path.dirname(os.path.abspath(__file__)))
    existing = sys.modules.get("flet_desktop")
    if existing is not None and hasattr(existing, "open_flet_view_async"):
        return
    saved_path = list(sys.path)
    try:
        sys.path = [
            p for p in sys.path
            if os.path.normcase(os.path.abspath(p or ".")) != this_dir
        ]
        if existing is not None and not hasattr(existing, "open_flet_view_async"):
            sys.modules.pop("flet_desktop", None)
        import flet_desktop as _real_fd  # noqa: F401
        import flet_desktop.version as _real_fd_ver  # noqa: F401
    except Exception:
        pass
    finally:
        sys.path = saved_path


if __name__ == "__main__":
    _ensure_real_flet_desktop_loaded()

import flet as ft
import flet.canvas as cv

from update_ui import build_update_section

from budget_data_manager import (
    APPEARANCE_MODES,
    BudgetDataManager,
    CATEGORIES,
    COLOR_THEMES,
    COLOR_THEME_ORDER,
    COOLDOWN_OPTIONS,
    CURRENCIES,
    DEFAULT_SIDEBAR_CARD_ORDER,
    EXPENSE_TYPES,
    NECESSITY_LEVELS,
    SAVINGS_HORIZONS,
    SAVINGS_SOURCES,
    SORT_OPTIONS,
    TODO_PAY_NONE,
    TODO_PAY_ON_COMPLETE,
    TODO_PAY_SCHEDULED,
    UI_SCALE_DEFAULT,
    UI_SCALE_MAX,
    UI_SCALE_MIN,
    UI_SCALE_STEP,
    UNGROUPED_REC_GROUP_KEY,
    WORK_HOURS_PER_MONTH,
    calc_auto_work_hours,
    contrast_text_for_bg,
    count_month_workdays,
    format_cooldown_remaining,
    format_hours,
    format_period_label,
    is_recurring_bill_active,
    next_payday_after,
    normalize_ui_scale,
    parse_iso_date,
    project_savings_growth,
    recurring_bill_status,
    resolve_theme_palette,
    validate_iso_date,
)
from translations import (
    COOLDOWN_HOURS_ORDER,
    FULL_MONTHS,
    INCOME_TAGS,
    LANGUAGE_LABELS,
    SHORT_MONTHS,
    SHORT_WEEKDAYS,
    canon_income_tag,
    canon_savings_source,
    format_short_date as format_loc_short_date,
    tr,
    tr_category,
    tr_cooldown,
    tr_income_tag,
    tr_necessity,
    tr_savings_source,
    tr_sort,
    tr_theme,
    tr_type,
)

# ---------------------------------------------------------------------------
# Visual Constants & Win32 Desktop Helpers
# ---------------------------------------------------------------------------

CATEGORY_ICONS: Dict[str, Any] = {
    "Food": ft.Icons.RESTAURANT_ROUNDED,
    "Gaming": ft.Icons.SPORTS_ESPORTS_ROUNDED,
    "Housing": ft.Icons.HOME_ROUNDED,
    "Utilities": ft.Icons.BOLT_ROUNDED,
    "Subscriptions": ft.Icons.SUBSCRIPTIONS_ROUNDED,
    "Transport": ft.Icons.DIRECTIONS_CAR_ROUNDED,
    "Shopping": ft.Icons.SHOPPING_BAG_ROUNDED,
    "Entertainment": ft.Icons.THEATERS_ROUNDED,
    "Health": ft.Icons.FITNESS_CENTER_ROUNDED,
    "Education": ft.Icons.SCHOOL_ROUNDED,
    "Tasks": ft.Icons.CHECKLIST_ROUNDED,
    "Other": ft.Icons.CATEGORY_ROUNDED,
}

CATEGORY_COLORS: Dict[str, str] = {
    "Food": "#10B981",
    "Gaming": "#8B5CF6",
    "Housing": "#3B82F6",
    "Utilities": "#06B6D4",
    "Subscriptions": "#EC4899",
    "Transport": "#F59E0B",
    "Shopping": "#F97316",
    "Entertainment": "#6366F1",
    "Health": "#14B8A6",
    "Education": "#84CC16",
    "Tasks": "#E11D48",
    "Other": "#64748B",
}

KPI_ACCENT_COLORS: Dict[str, str] = {
    "salary": "#10B981",
    "spent": "#F43F5E",
    "balance": "#6366F1",
    "savings": "#14B8A6",
    "daily": "#0EA5E9",
    "burn": "#10B981",
    "want": "#F59E0B",
    "resisted": "#8B5CF6",
}

SIDEBAR_DEFAULT_WIDTH = 286
SIDEBAR_MIN_WIDTH = 228
SIDEBAR_MAX_WIDTH = 440
TX_PAGE_SIZE = 40
IDX_TODO = 5  # To-Do list tab
IDX_CAL = 6  # To-Do calendar tab
# Canvas charts: sample resize events sparsely and redraw only once the window stops moving.
CANVAS_RESIZE_INTERVAL_MS = 200
CANVAS_RESIZE_SETTLE_SEC = 0.25


def _hex_to_win32_colorref(hex_color: str) -> Optional[int]:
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


def _blend_hex_colors(hex_a: str, hex_b: str, ratio_b: float) -> str:
    """Blend two '#RRGGBB' hex colors linearly; ratio_b=0 returns hex_a, 1 returns hex_b."""
    sa = (hex_a or "").strip().lstrip("#")
    sb = (hex_b or "").strip().lstrip("#")
    if len(sa) != 6 or len(sb) != 6:
        return hex_a
    try:
        ra, ga, ba = int(sa[0:2], 16), int(sa[2:4], 16), int(sa[4:6], 16)
        rb, gb, bb = int(sb[0:2], 16), int(sb[2:4], 16), int(sb[4:6], 16)
    except ValueError:
        return hex_a
    t = max(0.0, min(1.0, float(ratio_b)))
    r = round(ra * (1.0 - t) + rb * t)
    g = round(ga * (1.0 - t) + gb * t)
    b = round(ba * (1.0 - t) + bb * t)
    return f"#{r:02X}{g:02X}{b:02X}"


def _with_alpha(hex_color: str, alpha: float) -> str:
    """Return #AARRGGBB color string for Flet Paint/Container transparency."""
    s = (hex_color or "#6366F1").strip().lstrip("#")
    if len(s) == 8:
        s = s[2:]
    if len(s) != 6:
        s = "6366F1"
    a = max(0, min(255, int(round(alpha * 255))))
    return f"#{a:02X}{s}"


def _compact_num(val: float, cur: str = "") -> str:
    """Format compact currency labels for chart axes (e.g. €1.2k, €450)."""
    av = abs(val)
    sign = "-" if val < 0 else ""
    if av >= 1_000_000:
        return f"{sign}{cur}{av / 1_000_000:.1f}M"
    if av >= 10_000:
        return f"{sign}{cur}{av / 1_000:.0f}k"
    if av >= 1_000:
        return f"{sign}{cur}{av / 1_000:.1f}k"
    return f"{sign}{cur}{av:.0f}"


def _find_flet_windows_hwnd(title_hint: str = "") -> Optional[int]:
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


def _apply_win32_dwm_titlebar(hwnd: int, is_dark: bool, caption_hex: str, text_hex: str, border_hex: str) -> bool:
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

        cap_ref = _hex_to_win32_colorref(caption_hex)
        if cap_ref is not None:
            c_cap = ctypes.c_uint32(cap_ref)
            dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(c_cap), ctypes.sizeof(c_cap))

        txt_ref = _hex_to_win32_colorref(text_hex)
        if txt_ref is not None:
            c_txt = ctypes.c_uint32(txt_ref)
            dwmapi.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(c_txt), ctypes.sizeof(c_txt))

        brd_ref = _hex_to_win32_colorref(border_hex)
        if brd_ref is not None:
            c_brd = ctypes.c_uint32(brd_ref)
            dwmapi.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(c_brd), ctypes.sizeof(c_brd))

        user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0037)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# GPU-Accelerated Native Flet Canvas Charts (60fps, Zero Matplotlib)
# ---------------------------------------------------------------------------

def _make_responsive_canvas(
    draw_fn: Callable[[float, float], List[cv.Shape]],
    default_w: float = 520.0,
    height: float = 210.0,
) -> ft.Container:
    """Create a full-width Flet Canvas that redraws after resizing settles."""
    state = {"w": float(default_w), "h": float(height), "resize_generation": 0}
    canvas = cv.Canvas(
        shapes=draw_fn(state["w"], state["h"]),
        width=float("inf"),
        height=height,
        resize_interval=CANVAS_RESIZE_INTERVAL_MS,
    )

    async def _on_resize(e: cv.CanvasResizeEvent):
        nw = float(e.width or 0)
        nh = float(e.height or height)
        state["resize_generation"] += 1
        generation = state["resize_generation"]
        if nw < 120:
            return

        await asyncio.sleep(CANVAS_RESIZE_SETTLE_SEC)
        if generation == state["resize_generation"] and (
            abs(nw - state["w"]) >= 10 or abs(nh - state["h"]) >= 8
        ):
            state["w"] = nw
            state["h"] = nh
            canvas.shapes = draw_fn(nw, nh)
            try:
                canvas.update()
            except Exception:
                pass

    canvas.on_resize = _on_resize
    return ft.Container(content=canvas, height=height, expand=False)


def build_donut_chart(
    items: List[Tuple[str, float, str]],
    total_text: str,
    total_label: str,
    p: Dict[str, str],
    scale: float = 1.0,
    size: float = 166.0,
) -> ft.Container:
    """Build a GPU-rendered anti-aliased donut chart with centered total."""
    s = max(130.0, round(size * (0.85 + 0.15 * scale)))
    stroke = max(16.0, round(s * 0.16))
    pad = stroke / 2.0 + 4.0
    diam = s - pad * 2.0
    total = sum(max(0.0, v) for _, v, _ in items)
    shapes: List[cv.Shape] = []

    if total <= 0:
        shapes.append(
            cv.Arc(
                x=pad,
                y=pad,
                width=diam,
                height=diam,
                start_angle=0.0,
                sweep_angle=math.tau,
                use_center=False,
                paint=ft.Paint(
                    color=p["progress_track"],
                    stroke_width=stroke,
                    style=ft.PaintingStyle.STROKE,
                ),
            )
        )
    else:
        angle = -math.pi / 2.0
        gap = 0.03 if len(items) > 1 else 0.0
        for _, val, color in items:
            if val <= 0:
                continue
            sweep = max(0.04, (val / total) * math.tau - gap)
            shapes.append(
                cv.Arc(
                    x=pad,
                    y=pad,
                    width=diam,
                    height=diam,
                    start_angle=angle,
                    sweep_angle=sweep,
                    use_center=False,
                    paint=ft.Paint(
                        color=color,
                        stroke_width=stroke,
                        style=ft.PaintingStyle.STROKE,
                        stroke_cap=ft.StrokeCap.BUTT,
                    ),
                )
            )
            angle += (val / total) * math.tau

    shapes.append(
        cv.Text(
            x=s / 2.0,
            y=s / 2.0 - 9.0,
            value=total_label,
            alignment=ft.Alignment.CENTER,
            style=ft.TextStyle(size=round(10 * scale, 1), color=p["muted"], weight=ft.FontWeight.W_500),
        )
    )
    shapes.append(
        cv.Text(
            x=s / 2.0,
            y=s / 2.0 + 9.0,
            value=total_text,
            alignment=ft.Alignment.CENTER,
            style=ft.TextStyle(size=round(15 * scale, 1), color=p["text"], weight=ft.FontWeight.BOLD),
        )
    )
    return ft.Container(
        content=cv.Canvas(shapes=shapes, width=s, height=s),
        width=s,
        height=s,
        alignment=ft.Alignment.CENTER,
    )


def build_vertical_bar_chart(
    bars: List[Tuple[str, float, str]],
    p: Dict[str, str],
    scale: float = 1.0,
    cur: str = "",
    ref_line: Optional[Tuple[float, str, str]] = None,
    height: float = 200.0,
) -> ft.Container:
    """Responsive vertical bar chart with gridlines, value labels, and optional dashed reference line."""

    def _draw(w: float, h: float) -> List[cv.Shape]:
        shapes: List[cv.Shape] = []
        pad_l = 48.0
        pad_r = 16.0
        pad_t = 22.0
        pad_b = 36.0
        cw = max(80.0, w - pad_l - pad_r)
        ch = max(60.0, h - pad_t - pad_b)

        max_v = max([v for _, v, _ in bars] + ([ref_line[0]] if ref_line else []) + [1.0]) * 1.16

        # Horizontal gridlines & Y ticks
        grid_paint = ft.Paint(color=_with_alpha(p["border_strong"], 0.45), stroke_width=1.0, style=ft.PaintingStyle.STROKE)
        for i in range(5):
            frac = i / 4.0
            y = pad_t + ch * (1.0 - frac)
            shapes.append(cv.Line(pad_l, y, pad_l + cw, y, paint=grid_paint))
            shapes.append(
                cv.Text(
                    x=pad_l - 6.0,
                    y=y,
                    value=_compact_num(max_v * frac, cur),
                    alignment=ft.Alignment.CENTER_RIGHT,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["muted"]),
                )
            )

        n = max(1, len(bars))
        slot_w = cw / n
        bar_w = min(64.0, max(16.0, slot_w * 0.52))
        for idx, (label, val, color) in enumerate(bars):
            cx = pad_l + slot_w * (idx + 0.5)
            bh = max(2.0 if val > 0 else 0.0, (max(0.0, val) / max_v) * ch)
            by = pad_t + ch - bh
            if bh > 0:
                shapes.append(
                    cv.Rect(
                        x=cx - bar_w / 2.0,
                        y=by,
                        width=bar_w,
                        height=bh,
                        border_radius=ft.BorderRadius.only(top_left=6, top_right=6),
                        paint=ft.Paint(color=color, style=ft.PaintingStyle.FILL),
                    )
                )
            shapes.append(
                cv.Text(
                    x=cx,
                    y=max(8.0, by - 10.0),
                    value=_compact_num(val, cur),
                    alignment=ft.Alignment.CENTER,
                    style=ft.TextStyle(size=round(10.0 * scale, 1), color=p["text"], weight=ft.FontWeight.W_600),
                )
            )
            short_lbl = label.replace("\n", " ")
            if len(short_lbl) > 16:
                short_lbl = short_lbl[:15] + "…"
            shapes.append(
                cv.Text(
                    x=cx,
                    y=pad_t + ch + 14.0,
                    value=short_lbl,
                    alignment=ft.Alignment.CENTER,
                    max_width=max(40.0, slot_w - 4.0),
                    style=ft.TextStyle(size=round(10.0 * scale, 1), color=p["muted"], weight=ft.FontWeight.W_500),
                )
            )

        if ref_line and ref_line[0] > 0:
            rv, rlabel, rcolor = ref_line
            ry = pad_t + ch * (1.0 - min(1.0, rv / max_v))
            shapes.append(
                cv.Line(
                    pad_l,
                    ry,
                    pad_l + cw,
                    ry,
                    paint=ft.Paint(
                        color=rcolor,
                        stroke_width=1.6,
                        stroke_dash_pattern=[6, 4],
                        style=ft.PaintingStyle.STROKE,
                    ),
                )
            )
            shapes.append(
                cv.Text(
                    x=pad_l + cw - 4.0,
                    y=max(10.0, ry - 9.0),
                    value=rlabel,
                    alignment=ft.Alignment.CENTER_RIGHT,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=rcolor, weight=ft.FontWeight.BOLD),
                )
            )
        return shapes

    return _make_responsive_canvas(_draw, default_w=460.0, height=height)


def build_savings_monthly_chart(
    monthly_series: List[Tuple[str, float, float, float]],
    avg_monthly: float,
    avg_label: str,
    month_names: List[str],
    p: Dict[str, str],
    scale: float = 1.0,
    cur: str = "",
    height: float = 195.0,
) -> ft.Container:
    """Responsive bar chart for Monthly Net Contributions (positive emerald / negative rose + avg line)."""

    def _draw(w: float, h: float) -> List[cv.Shape]:
        shapes: List[cv.Shape] = []
        pad_l = 48.0
        pad_r = 14.0
        pad_t = 22.0
        pad_b = 30.0
        cw = max(80.0, w - pad_l - pad_r)
        ch = max(60.0, h - pad_t - pad_b)

        vals = [net for _, net, _, _ in monthly_series]
        max_pos = max([v for v in vals if v > 0] + [avg_monthly, 10.0]) * 1.18
        min_neg = min([v for v in vals if v < 0] + [0.0]) * 1.18
        span = max(1.0, max_pos - min_neg)
        zero_y = pad_t + (max_pos / span) * ch

        # Gridlines
        grid_paint = ft.Paint(color=_with_alpha(p["border_strong"], 0.45), stroke_width=1.0, style=ft.PaintingStyle.STROKE)
        for frac in (0.0, 0.5, 1.0):
            v = min_neg + span * frac
            y = pad_t + ch - frac * ch
            shapes.append(cv.Line(pad_l, y, pad_l + cw, y, paint=grid_paint))
            shapes.append(
                cv.Text(
                    x=pad_l - 6.0,
                    y=y,
                    value=_compact_num(v, cur),
                    alignment=ft.Alignment.CENTER_RIGHT,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["muted"]),
                )
            )

        # Zero axis line
        shapes.append(
            cv.Line(
                pad_l,
                zero_y,
                pad_l + cw,
                zero_y,
                paint=ft.Paint(color=p["border_strong"], stroke_width=1.3, style=ft.PaintingStyle.STROKE),
            )
        )

        n = max(1, len(monthly_series))
        slot_w = cw / n
        bar_w = min(40.0, max(10.0, slot_w * 0.56))
        for idx, (ym, net, _, _) in enumerate(monthly_series):
            cx = pad_l + slot_w * (idx + 0.5)
            bar_h = (abs(net) / span) * ch
            if net >= 0:
                by = zero_y - bar_h
                if bar_h > 0.5:
                    shapes.append(
                        cv.Rect(
                            x=cx - bar_w / 2.0,
                            y=by,
                            width=bar_w,
                            height=max(2.0, bar_h),
                            border_radius=ft.BorderRadius.only(top_left=5, top_right=5),
                            paint=ft.Paint(color="#10B981", style=ft.PaintingStyle.FILL),
                        )
                    )
                if net > 0:
                    shapes.append(
                        cv.Text(
                            x=cx,
                            y=max(8.0, by - 9.0),
                            value=_compact_num(net, cur),
                            alignment=ft.Alignment.CENTER,
                            style=ft.TextStyle(size=round(9.0 * scale, 1), color=p["text"], weight=ft.FontWeight.W_600),
                        )
                    )
            else:
                shapes.append(
                    cv.Rect(
                        x=cx - bar_w / 2.0,
                        y=zero_y,
                        width=bar_w,
                        height=max(2.0, bar_h),
                        border_radius=ft.BorderRadius.only(bottom_left=5, bottom_right=5),
                        paint=ft.Paint(color="#F43F5E", style=ft.PaintingStyle.FILL),
                    )
                )
                shapes.append(
                    cv.Text(
                        x=cx,
                        y=min(pad_t + ch - 4.0, zero_y + bar_h + 9.0),
                        value=_compact_num(net, cur),
                        alignment=ft.Alignment.CENTER,
                        style=ft.TextStyle(size=round(9.0 * scale, 1), color="#F43F5E", weight=ft.FontWeight.W_600),
                    )
                )

            try:
                mm = int(ym[5:7])
                mlbl = month_names[mm - 1]
            except Exception:
                mlbl = ym[-2:]
            shapes.append(
                cv.Text(
                    x=cx,
                    y=pad_t + ch + 13.0,
                    value=mlbl,
                    alignment=ft.Alignment.CENTER,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["muted"]),
                )
            )

        if avg_monthly > 0:
            ay = zero_y - (avg_monthly / span) * ch
            shapes.append(
                cv.Line(
                    pad_l,
                    ay,
                    pad_l + cw,
                    ay,
                    paint=ft.Paint(
                        color=p["primary"],
                        stroke_width=1.6,
                        stroke_dash_pattern=[6, 4],
                        style=ft.PaintingStyle.STROKE,
                    ),
                )
            )
            shapes.append(
                cv.Text(
                    x=pad_l + cw - 4.0,
                    y=max(10.0, ay - 9.0),
                    value=avg_label,
                    alignment=ft.Alignment.CENTER_RIGHT,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["primary"], weight=ft.FontWeight.BOLD),
                )
            )
        return shapes

    return _make_responsive_canvas(_draw, default_w=500.0, height=height)


def build_savings_growth_chart(
    proj: Dict[str, Any],
    goal: float,
    goal_label: str,
    p: Dict[str, str],
    scale: float = 1.0,
    cur: str = "",
    height: float = 220.0,
) -> ft.Container:
    """Responsive multi-series area/line chart comparing Boosted, Same Pace, and Current-Only growth."""

    def _draw(w: float, h: float) -> List[cv.Shape]:
        shapes: List[cv.Shape] = []
        pad_l = 54.0
        pad_r = 22.0
        pad_t = 18.0
        pad_b = 28.0
        cw = max(80.0, w - pad_l - pad_r)
        ch = max(60.0, h - pad_t - pad_b)

        months = proj["months"]
        s_no = proj["no_contrib"]
        s_same = proj["same_pace"]
        s_boost = proj["boosted_pace"]
        years = int(proj["years"])
        total_m = max(1, len(months) - 1)
        max_v = max(s_boost[-1], s_same[-1], s_no[-1], goal if goal > 0 else 0.0, 10.0) * 1.12

        def _xy(m_idx: int, val: float) -> Tuple[float, float]:
            x = pad_l + (m_idx / total_m) * cw
            y = pad_t + ch * (1.0 - max(0.0, val) / max_v)
            return x, y

        # Horizontal gridlines & Y ticks
        grid_paint = ft.Paint(color=_with_alpha(p["border_strong"], 0.45), stroke_width=1.0, style=ft.PaintingStyle.STROKE)
        for i in range(5):
            frac = i / 4.0
            y = pad_t + ch * (1.0 - frac)
            shapes.append(cv.Line(pad_l, y, pad_l + cw, y, paint=grid_paint))
            shapes.append(
                cv.Text(
                    x=pad_l - 6.0,
                    y=y,
                    value=_compact_num(max_v * frac, cur),
                    alignment=ft.Alignment.CENTER_RIGHT,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["muted"]),
                )
            )

        # Sample points for silky rendering even at 10Y (120 months)
        step = max(1, total_m // 40)
        sample_idx = list(range(0, total_m + 1, step))
        if sample_idx[-1] != total_m:
            sample_idx.append(total_m)

        # Translucent area under Boosted curve
        boost_area_elems: List[Any] = []
        x0, y0 = _xy(0, s_boost[0])
        boost_area_elems.append(cv.Path.MoveTo(x0, pad_t + ch))
        boost_area_elems.append(cv.Path.LineTo(x0, y0))
        for mi in sample_idx[1:]:
            px, py = _xy(mi, s_boost[mi])
            boost_area_elems.append(cv.Path.LineTo(px, py))
        boost_area_elems.append(cv.Path.LineTo(pad_l + cw, pad_t + ch))
        boost_area_elems.append(cv.Path.Close())
        shapes.append(cv.Path(elements=boost_area_elems, paint=ft.Paint(color=_with_alpha("#10B981", 0.14), style=ft.PaintingStyle.FILL)))

        # Translucent area under Same Pace curve
        same_area_elems: List[Any] = []
        sx0, sy0 = _xy(0, s_same[0])
        same_area_elems.append(cv.Path.MoveTo(sx0, pad_t + ch))
        same_area_elems.append(cv.Path.LineTo(sx0, sy0))
        for mi in sample_idx[1:]:
            px, py = _xy(mi, s_same[mi])
            same_area_elems.append(cv.Path.LineTo(px, py))
        same_area_elems.append(cv.Path.LineTo(pad_l + cw, pad_t + ch))
        same_area_elems.append(cv.Path.Close())
        shapes.append(cv.Path(elements=same_area_elems, paint=ft.Paint(color=_with_alpha(p["primary"], 0.13), style=ft.PaintingStyle.FILL)))

        def _stroke_series(vals: List[float], color: str, stroke_w: float, dashed: bool = False):
            elems: List[Any] = []
            for j, mi in enumerate(sample_idx):
                px, py = _xy(mi, vals[mi])
                elems.append(cv.Path.MoveTo(px, py) if j == 0 else cv.Path.LineTo(px, py))
            paint_kw: Dict[str, Any] = {
                "color": color,
                "stroke_width": stroke_w,
                "style": ft.PaintingStyle.STROKE,
                "stroke_cap": ft.StrokeCap.ROUND,
                "stroke_join": ft.StrokeJoin.ROUND,
            }
            if dashed:
                paint_kw["stroke_dash_pattern"] = [5, 4]
            shapes.append(cv.Path(elements=elems, paint=ft.Paint(**paint_kw)))

        _stroke_series(s_no, p["muted"], 1.5, dashed=True)
        _stroke_series(s_same, p["primary"], 2.4, dashed=False)
        if proj["extra_monthly"] > 0:
            _stroke_series(s_boost, "#10B981", 2.8, dashed=False)

        # Optional Goal dashed horizontal line
        if goal > 0:
            gy = pad_t + ch * (1.0 - min(1.0, goal / max_v))
            shapes.append(
                cv.Line(
                    pad_l,
                    gy,
                    pad_l + cw,
                    gy,
                    paint=ft.Paint(
                        color="#F59E0B",
                        stroke_width=1.6,
                        stroke_dash_pattern=[6, 4],
                        style=ft.PaintingStyle.STROKE,
                    ),
                )
            )
            shapes.append(
                cv.Text(
                    x=pad_l + 6.0,
                    y=max(10.0, gy - 9.0),
                    value=goal_label,
                    alignment=ft.Alignment.CENTER_LEFT,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color="#F59E0B", weight=ft.FontWeight.BOLD),
                )
            )

        # Endpoint dots
        ex, ey_same = _xy(total_m, s_same[-1])
        shapes.append(cv.Circle(ex, ey_same, 4.0, paint=ft.Paint(color=p["primary"], style=ft.PaintingStyle.FILL)))
        if proj["extra_monthly"] > 0:
            exb, ey_boost = _xy(total_m, s_boost[-1])
            shapes.append(cv.Circle(exb, ey_boost, 4.5, paint=ft.Paint(color="#10B981", style=ft.PaintingStyle.FILL)))

        # X-axis year ticks
        tick_step = 1 if years <= 5 else 2
        for yr_i in range(0, years + 1, tick_step):
            tx = pad_l + (yr_i / max(1, years)) * cw
            lbl = "0" if yr_i == 0 else f"{yr_i}Y"
            shapes.append(
                cv.Text(
                    x=tx,
                    y=pad_t + ch + 13.0,
                    value=lbl,
                    alignment=ft.Alignment.CENTER,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["muted"]),
                )
            )
        return shapes

    return _make_responsive_canvas(_draw, default_w=500.0, height=height)


def build_year_trend_chart(
    monthly: List[Dict[str, Any]],
    avg_spent: float,
    avg_label: str,
    month_names: List[str],
    p: Dict[str, str],
    scale: float = 1.0,
    cur: str = "",
    height: float = 215.0,
) -> ft.Container:
    """Responsive 12-month paired bar chart (Income vs. Spent) with dashed average spending line."""

    def _draw(w: float, h: float) -> List[cv.Shape]:
        shapes: List[cv.Shape] = []
        pad_l = 52.0
        pad_r = 14.0
        pad_t = 22.0
        pad_b = 30.0
        cw = max(120.0, w - pad_l - pad_r)
        ch = max(60.0, h - pad_t - pad_b)

        max_v = max(
            [max(float(b["income"]), float(b["spent"])) for b in monthly] + [avg_spent, 10.0]
        ) * 1.15

        grid_paint = ft.Paint(color=_with_alpha(p["border_strong"], 0.45), stroke_width=1.0, style=ft.PaintingStyle.STROKE)
        for i in range(5):
            frac = i / 4.0
            y = pad_t + ch * (1.0 - frac)
            shapes.append(cv.Line(pad_l, y, pad_l + cw, y, paint=grid_paint))
            shapes.append(
                cv.Text(
                    x=pad_l - 6.0,
                    y=y,
                    value=_compact_num(max_v * frac, cur),
                    alignment=ft.Alignment.CENTER_RIGHT,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["muted"]),
                )
            )

        slot_w = cw / 12.0
        bar_w = max(5.0, min(18.0, slot_w * 0.34))
        gap = max(2.0, bar_w * 0.16)
        for idx, b in enumerate(monthly):
            cx = pad_l + slot_w * (idx + 0.5)
            inc = max(0.0, float(b["income"]))
            sp = max(0.0, float(b["spent"]))
            ih = (inc / max_v) * ch
            sh = (sp / max_v) * ch
            if ih > 0.5:
                shapes.append(
                    cv.Rect(
                        x=cx - bar_w - gap / 2.0,
                        y=pad_t + ch - ih,
                        width=bar_w,
                        height=max(2.0, ih),
                        border_radius=ft.BorderRadius.only(top_left=4, top_right=4),
                        paint=ft.Paint(color="#10B981", style=ft.PaintingStyle.FILL),
                    )
                )
            if sh > 0.5:
                shapes.append(
                    cv.Rect(
                        x=cx + gap / 2.0,
                        y=pad_t + ch - sh,
                        width=bar_w,
                        height=max(2.0, sh),
                        border_radius=ft.BorderRadius.only(top_left=4, top_right=4),
                        paint=ft.Paint(color="#F43F5E", style=ft.PaintingStyle.FILL),
                    )
                )
            shapes.append(
                cv.Text(
                    x=cx,
                    y=pad_t + ch + 13.0,
                    value=month_names[idx] if idx < len(month_names) else str(idx + 1),
                    alignment=ft.Alignment.CENTER,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["muted"]),
                )
            )

        if avg_spent > 0:
            ay = pad_t + ch * (1.0 - min(1.0, avg_spent / max_v))
            shapes.append(
                cv.Line(
                    pad_l,
                    ay,
                    pad_l + cw,
                    ay,
                    paint=ft.Paint(
                        color="#F59E0B",
                        stroke_width=1.6,
                        stroke_dash_pattern=[6, 4],
                        style=ft.PaintingStyle.STROKE,
                    ),
                )
            )
            shapes.append(
                cv.Text(
                    x=pad_l + cw - 4.0,
                    y=max(10.0, ay - 9.0),
                    value=avg_label,
                    alignment=ft.Alignment.CENTER_RIGHT,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color="#F59E0B", weight=ft.FontWeight.BOLD),
                )
            )
        return shapes

    return _make_responsive_canvas(_draw, default_w=540.0, height=height)


def build_year_nw_stacked_chart(
    monthly: List[Dict[str, Any]],
    month_names: List[str],
    p: Dict[str, str],
    scale: float = 1.0,
    cur: str = "",
    height: float = 195.0,
) -> ft.Container:
    """Responsive 12-month stacked bar chart for Essential (Need) vs. Unnecessary (Want)."""

    def _draw(w: float, h: float) -> List[cv.Shape]:
        shapes: List[cv.Shape] = []
        pad_l = 52.0
        pad_r = 14.0
        pad_t = 18.0
        pad_b = 30.0
        cw = max(120.0, w - pad_l - pad_r)
        ch = max(60.0, h - pad_t - pad_b)

        max_v = max([float(b["essential"]) + float(b["wants"]) for b in monthly] + [10.0]) * 1.15
        grid_paint = ft.Paint(color=_with_alpha(p["border_strong"], 0.45), stroke_width=1.0, style=ft.PaintingStyle.STROKE)
        for i in range(5):
            frac = i / 4.0
            y = pad_t + ch * (1.0 - frac)
            shapes.append(cv.Line(pad_l, y, pad_l + cw, y, paint=grid_paint))
            shapes.append(
                cv.Text(
                    x=pad_l - 6.0,
                    y=y,
                    value=_compact_num(max_v * frac, cur),
                    alignment=ft.Alignment.CENTER_RIGHT,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["muted"]),
                )
            )

        slot_w = cw / 12.0
        bar_w = max(8.0, min(28.0, slot_w * 0.56))
        for idx, b in enumerate(monthly):
            cx = pad_l + slot_w * (idx + 0.5)
            ess = max(0.0, float(b["essential"]))
            want = max(0.0, float(b["wants"]))
            eh = (ess / max_v) * ch
            wh = (want / max_v) * ch
            if eh > 0.5:
                shapes.append(
                    cv.Rect(
                        x=cx - bar_w / 2.0,
                        y=pad_t + ch - eh,
                        width=bar_w,
                        height=eh,
                        border_radius=ft.BorderRadius.only(top_left=4 if wh <= 0.5 else 0, top_right=4 if wh <= 0.5 else 0),
                        paint=ft.Paint(color="#6366F1", style=ft.PaintingStyle.FILL),
                    )
                )
            if wh > 0.5:
                shapes.append(
                    cv.Rect(
                        x=cx - bar_w / 2.0,
                        y=pad_t + ch - eh - wh,
                        width=bar_w,
                        height=wh,
                        border_radius=ft.BorderRadius.only(top_left=4, top_right=4),
                        paint=ft.Paint(color="#F59E0B", style=ft.PaintingStyle.FILL),
                    )
                )
            shapes.append(
                cv.Text(
                    x=cx,
                    y=pad_t + ch + 13.0,
                    value=month_names[idx] if idx < len(month_names) else str(idx + 1),
                    alignment=ft.Alignment.CENTER,
                    style=ft.TextStyle(size=round(9.5 * scale, 1), color=p["muted"]),
                )
            )
        return shapes

    return _make_responsive_canvas(_draw, default_w=540.0, height=height)


# ---------------------------------------------------------------------------
# Desktop Application Main Entry Point
# ---------------------------------------------------------------------------

def main(page: ft.Page):
    data_mgr = BudgetDataManager(is_mobile=False)

    # Desktop Window Configuration
    page.padding = 0
    page.spacing = 0
    try:
        page.window.width = 1380
        page.window.height = 840
        page.window.min_width = 1000
        page.window.min_height = 620
        page.window.maximized = True
        assets_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
        ico_path = os.path.join(assets_dir, "app_icon.ico")
        png_path = os.path.join(assets_dir, "icon.png")
        if os.name == "nt" and os.path.exists(ico_path):
            page.window.icon = ico_path
        elif os.path.exists(png_path):
            page.window.icon = png_path
    except Exception:
        pass

    # Native FilePicker service (async pick_files / save_file in Flet 1.x)
    file_picker = ft.FilePicker()
    try:
        page.services.append(file_picker)
    except Exception:
        pass

    # Core UI State
    state: Dict[str, Any] = {
        "active_tab": 0,  # 0=Transactions, 1=Recurring, 2=Impulse, 3=Savings, 4=Analytics
        "sidebar_width": float(SIDEBAR_DEFAULT_WIDTH),
        "tx_left_width": 344.0,
        "tx_form_height": 370.0,
        # Transactions filters & pagination
        "search_query": "",
        "filter_type": "All",  # "All" | "Everyday Expense" | "Monthly Bill"
        "filter_necessity": "All",  # "All" | "Essential" | "Unnecessary"
        "filter_category": "All",  # "All" | category name
        "sort_option": "Newest Date",
        "tx_visible_limit": TX_PAGE_SIZE,
        # Active inline editing IDs
        "editing_entry_id": None,
        "editing_rec_id": None,
        "editing_extra_inc_id": None,
        # Transaction inline form state
        "tx_desc": "",
        "tx_price": "",
        "tx_date": date.today().isoformat(),
        "tx_cat": CATEGORIES[0],
        "tx_type": EXPENSE_TYPES[0],
        "tx_nec": "Essential",
        "tx_comment": "",
        # Extra income inline bar state
        "xi_amount": "",
        "xi_tag": INCOME_TAGS[0],
        "xi_date": date.today().isoformat(),
        "xi_comment": "",
        # Recurring inline form state
        "rec_desc": "",
        "rec_price": "",
        "rec_cat": "Housing",
        "rec_nec": "Essential",
        "rec_group": "",
        "rec_new_group": "",
        "rec_start": date.today().isoformat(),
        "rec_end": "",
        "rec_comment": "",
        # To-do tab form
        "editing_todo_id": None,
        "todo_title": "",
        "todo_note": "",
        "todo_amount": "",
        "todo_mode": TODO_PAY_ON_COMPLETE,
        "todo_due": "",
        "todo_open_collapsed": False,
        "todo_done_collapsed": False,
        "due_sec_collapsed": False,
        "cal_year": date.today().year,
        "cal_month": date.today().month,
        "cal_selected": date.today().isoformat(),
        # Impulse inline form state
        "wish_desc": "",
        "wish_price": "",
        "wish_cat": "Shopping",
        "wish_cooldown": 48,
        # Savings inline form & simulator state
        "sav_mode": "deposit",  # "deposit" | "withdraw"
        "sav_amount": "",
        "sav_bucket": SAVINGS_SOURCES[0],
        "sav_date": date.today().isoformat(),
        "sav_note": "",
        "sav_custom_monthly": None,
        # Analytics state
        "analytics_scope": "month",  # "month" | "year"
        "analytics_year": None,
        # Refs for keyboard shortcuts, tab caching & async debounce
        "search_field": None,
        "toast_token": 0,
        "search_token": 0,
        "data_version": 0,
    }

    # --- Helpers ---

    def t(key: str, **kwargs) -> str:
        return tr(data_mgr.language, key, **kwargs)

    def fmt_money(val: float, decimals: int = 2) -> str:
        if decimals == 0:
            return f"{data_mgr.currency}{val:,.0f}"
        return f"{data_mgr.currency}{val:,.{decimals}f}"

    def is_effective_dark() -> bool:
        if data_mgr.theme_mode == "Dark":
            return True
        if data_mgr.theme_mode == "Light":
            return False
        return page.platform_brightness == ft.Brightness.DARK

    def pal() -> Dict[str, str]:
        return resolve_theme_palette(data_mgr.color_theme, is_effective_dark())

    def sc(px: float) -> float:
        """Scale spacing/dimension smoothly with ui_scale."""
        return round(px * data_mgr.ui_scale, 1)

    def fsc(px: float) -> float:
        """Scale font size smoothly with ui_scale."""
        return round(max(9.0, px * data_mgr.ui_scale), 1)

    def ic_sc(px: float) -> float:
        """Scale icon size subtly with ui_scale."""
        return round(max(12.0, px * (1.0 + (data_mgr.ui_scale - 1.0) * 0.6)), 1)

    def build_scaled_text_theme(scale: float) -> Optional[ft.TextTheme]:
        if abs(scale - 1.0) < 1e-3:
            return None

        def _ts(base: float) -> ft.TextStyle:
            return ft.TextStyle(size=round(max(10.0, base * scale), 1))

        return ft.TextTheme(
            display_large=_ts(57),
            display_medium=_ts(45),
            display_small=_ts(36),
            headline_large=_ts(32),
            headline_medium=_ts(28),
            headline_small=_ts(24),
            title_large=_ts(22),
            title_medium=_ts(16),
            title_small=_ts(14),
            body_large=_ts(16),
            body_medium=_ts(14),
            body_small=_ts(12),
            label_large=_ts(14),
            label_medium=_ts(12),
            label_small=_ts(11),
        )

    win_titlebar_state: Dict[str, Any] = {"hwnd": None, "args": None, "thread_active": False}

    def sync_windows_titlebar(p: Dict[str, str], is_dark: bool, title_hint: str):
        if sys.platform != "win32" or getattr(page, "web", False):
            return
        caption_hex = p.get("bg", "")
        text_hex = p.get("text", "")
        border_base = p.get("border_strong", p.get("border", ""))
        primary_hex = p.get("primary", "")
        border_hex = _blend_hex_colors(border_base, primary_hex, 0.42) if border_base and primary_hex else border_base
        win_titlebar_state["args"] = (is_dark, caption_hex, text_hex, border_hex, title_hint)

        hwnd = win_titlebar_state.get("hwnd")
        if hwnd and _apply_win32_dwm_titlebar(hwnd, is_dark, caption_hex, text_hex, border_hex):
            return
        hwnd = _find_flet_windows_hwnd(title_hint)
        if hwnd and _apply_win32_dwm_titlebar(hwnd, is_dark, caption_hex, text_hex, border_hex):
            win_titlebar_state["hwnd"] = hwnd
            return
        if not win_titlebar_state["thread_active"]:
            win_titlebar_state["thread_active"] = True

            def _retry_worker():
                try:
                    for _ in range(40):
                        time.sleep(0.1)
                        latest = win_titlebar_state.get("args")
                        if not latest:
                            return
                        ld, lc, lt, lb, ltitle = latest
                        h = _find_flet_windows_hwnd(ltitle)
                        if h and _apply_win32_dwm_titlebar(h, ld, lc, lt, lb):
                            win_titlebar_state["hwnd"] = h
                            return
                finally:
                    win_titlebar_state["thread_active"] = False

            threading.Thread(target=_retry_worker, daemon=True).start()

    def apply_page_theme():
        p = pal()
        if data_mgr.theme_mode == "Dark":
            page.theme_mode = ft.ThemeMode.DARK
        elif data_mgr.theme_mode == "Light":
            page.theme_mode = ft.ThemeMode.LIGHT
        else:
            page.theme_mode = ft.ThemeMode.SYSTEM

        light_pal = resolve_theme_palette(data_mgr.color_theme, False)
        dark_pal = resolve_theme_palette(data_mgr.color_theme, True)
        scaled_tt = build_scaled_text_theme(data_mgr.ui_scale)
        desktop_font = None
        if sys.platform == "win32" and not getattr(page, "web", False):
            win_build = getattr(sys.getwindowsversion(), "build", 0)
            desktop_font = "Segoe UI Variable Text" if win_build >= 22000 else "Segoe UI"

        def _build_scrollbar_theme(tp: Dict[str, str], is_dark_mode: bool) -> ft.ScrollbarTheme:
            return ft.ScrollbarTheme(
                thumb_visibility=False,
                track_visibility=False,
                thickness={
                    ft.ControlState.DEFAULT: 3.0,
                    ft.ControlState.HOVERED: 4.0,
                    ft.ControlState.DRAGGED: 4.5,
                },
                radius=999,
                cross_axis_margin=1.5,
                main_axis_margin=4.0,
                min_thumb_length=28.0,
                thumb_color={
                    ft.ControlState.DEFAULT: _with_alpha(tp["border_strong"], 0.42 if is_dark_mode else 0.48),
                    ft.ControlState.HOVERED: _with_alpha(tp["primary"], 0.68),
                    ft.ControlState.DRAGGED: tp["primary"],
                },
                track_color="transparent",
                track_border_color="transparent",
                interactive=True,
            )

        page.theme = ft.Theme(
            color_scheme_seed=light_pal["primary"],
            scaffold_bgcolor=light_pal["bg"],
            card_bgcolor=light_pal["surface"],
            text_theme=scaled_tt,
            font_family=desktop_font,
            scrollbar_theme=_build_scrollbar_theme(light_pal, False),
            use_material3=True,
        )
        page.dark_theme = ft.Theme(
            color_scheme_seed=dark_pal["primary"],
            scaffold_bgcolor=dark_pal["bg"],
            card_bgcolor=dark_pal["surface"],
            text_theme=scaled_tt,
            font_family=desktop_font,
            scrollbar_theme=_build_scrollbar_theme(dark_pal, True),
            use_material3=True,
        )
        page.bgcolor = p["bg"]
        page.title = t("app_title")
        sync_windows_titlebar(p, is_effective_dark(), page.title)

    # --- Inline Auto-Fading Toast Pill (in Top Header Bar) ---
    toast_text = ft.Text("", size=11, weight=ft.FontWeight.W_600)
    toast_pill = ft.Container(
        content=toast_text,
        border_radius=14,
        padding=ft.Padding.symmetric(horizontal=11, vertical=4),
        opacity=0.0,
        visible=False,
        animate_opacity=220,
    )

    def show_toast(message: str, kind: str = "ok", duration_sec: float = 3.0):
        p = pal()
        if kind == "warn":
            bg, fg = p["toast_warn_bg"], p["toast_warn_fg"]
        elif kind == "info":
            bg, fg = p["toast_info_bg"], p["toast_info_fg"]
        else:
            bg, fg = p["toast_ok_bg"], p["toast_ok_fg"]

        state["toast_token"] += 1
        token = state["toast_token"]
        toast_text.value = message
        toast_text.size = fsc(11)
        toast_text.color = fg
        toast_pill.bgcolor = bg
        toast_pill.visible = True
        toast_pill.opacity = 1.0
        try:
            toast_pill.update()
        except Exception:
            try:
                page.update()
            except Exception:
                pass

        async def _fade_later():
            await asyncio.sleep(duration_sec)
            if state["toast_token"] != token:
                return
            toast_pill.opacity = 0.0
            try:
                toast_pill.update()
            except Exception:
                return
            await asyncio.sleep(0.26)
            if state["toast_token"] != token:
                return
            toast_pill.visible = False
            try:
                toast_pill.update()
            except Exception:
                pass

        try:
            page.run_task(_fade_later)
        except Exception:
            pass

    def show_alert(title: str, message: str):
        p = pal()
        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=p["surface"],
            title=ft.Text(title, size=fsc(15), weight=ft.FontWeight.BOLD, color=p["text"]),
            content=ft.Text(message, size=fsc(13), color=p["text"]),
            actions=[
                ft.FilledButton(
                    content=ft.Text(t("cal_confirm"), size=fsc(12), weight=ft.FontWeight.W_600),
                    bgcolor=p["primary"],
                    color=contrast_text_for_bg(p["primary"]),
                    on_click=lambda _e: page.pop_dialog(),
                )
            ],
        )
        page.show_dialog(dlg)

    # --- Reusable Styled Control Builders ---

    def make_card(
        content: ft.Control,
        padding: Any = 14,
        radius: int = 12,
        bgcolor: Optional[str] = None,
        border_color: Optional[str] = None,
        expand: Any = None,
        width: Optional[float] = None,
        height: Optional[float] = None,
        on_click=None,
    ) -> ft.Container:
        p = pal()
        return ft.Container(
            content=content,
            bgcolor=bgcolor or p["surface"],
            border=ft.Border.all(1, border_color or p["border"]),
            border_radius=radius,
            padding=padding,
            expand=expand,
            width=width,
            height=height,
            ink=on_click is not None,
            on_click=on_click,
        )

    def make_pill(
        text: str,
        bg: str,
        fg: str,
        border_color: Optional[str] = None,
        on_click=None,
        tooltip: Optional[str] = None,
        font_size: float = 10.5,
    ) -> ft.Container:
        return ft.Container(
            content=ft.Text(text, size=fsc(font_size), weight=ft.FontWeight.W_600, color=fg),
            bgcolor=bg,
            border=ft.Border.all(1, border_color) if border_color else None,
            border_radius=12,
            padding=ft.Padding.symmetric(horizontal=8, vertical=3),
            ink=on_click is not None,
            on_click=on_click,
            tooltip=tooltip,
        )

    def _input_border(p: Dict[str, str], disabled: bool = False) -> Dict[ft.ControlState, ft.OutlineInputBorder]:
        base_col = p["border"] if disabled else p["entry_border"]
        return {
            ft.ControlState.DEFAULT: ft.OutlineInputBorder(
                border_radius=9,
                side=ft.BorderSide(1, base_col),
            ),
            ft.ControlState.FOCUSED: ft.OutlineInputBorder(
                border_radius=9,
                side=ft.BorderSide(1.5, base_col if disabled else p["primary"]),
            ),
        }

    def make_textfield(
        value: str = "",
        hint_text: str = "",
        label: Optional[str] = None,
        width: Optional[float] = None,
        expand: Any = None,
        disabled: bool = False,
        read_only: bool = False,
        prefix_icon: Any = None,
        on_change=None,
        on_submit=None,
        dense: bool = True,
    ) -> ft.TextField:
        p = pal()
        greyed = disabled or read_only
        return ft.TextField(
            value=value,
            hint_text=hint_text,
            label=label,
            width=width,
            expand=expand,
            disabled=disabled,
            read_only=read_only,
            prefix_icon=prefix_icon,
            text_size=fsc(12.5),
            hint_style=ft.TextStyle(size=fsc(12), color=p["muted"]),
            label_style=ft.TextStyle(size=fsc(11.5), color=p["muted"]),
            color=p["muted"] if greyed else p["text"],
            bgcolor=p["surface_alt"] if greyed else p["entry_bg"],
            fill_color=p["surface_alt"] if greyed else p["entry_bg"],
            filled=True,
            opacity=0.58 if greyed else 1.0,
            border=_input_border(p, disabled=greyed),
            dense=dense,
            content_padding=ft.Padding.symmetric(horizontal=10, vertical=8 if dense else 10),
            on_change=on_change,
            on_submit=on_submit,
        )

    def make_dropdown(
        options: List[ft.DropdownOption],
        value: Optional[str] = None,
        label: Optional[str] = None,
        width: Optional[float] = None,
        expand: Any = None,
        disabled: bool = False,
        on_select=None,
    ) -> ft.Dropdown:
        p = pal()
        return ft.Dropdown(
            options=options,
            value=value,
            label=label,
            width=width,
            expand=expand,
            disabled=disabled,
            text_size=fsc(12),
            label_style=ft.TextStyle(size=fsc(11.5), color=p["muted"]),
            color=p["muted"] if disabled else p["text"],
            bgcolor=p["surface_alt"] if disabled else p["entry_bg"],
            fill_color=p["surface_alt"] if disabled else p["entry_bg"],
            filled=True,
            opacity=0.6 if disabled else 1.0,
            border=_input_border(p, disabled=disabled),
            dense=True,
            content_padding=ft.Padding.symmetric(horizontal=10, vertical=6),
            on_select=on_select,
        )

    # Splitter drags only move a thin guide line (page overlay, window coordinates). The panel size
    # is applied once on release, so the layout is not re-measured on every pointer move.
    drag_ghost = ft.Container(visible=False, left=0, top=0, width=3, height=3, border_radius=2)
    page.overlay.append(drag_ghost)

    def _ghost_place(x: float, y: float, w: float, h: float, visible: bool = True):
        drag_ghost.bgcolor = _with_alpha(pal()["primary"], 0.55)
        drag_ghost.left = x
        drag_ghost.top = y
        drag_ghost.width = w
        drag_ghost.height = h
        drag_ghost.visible = visible
        try:
            drag_ghost.update()
        except Exception:
            pass

    def _make_splitter(
        target: ft.Container,
        state_key: str,
        default_val: float,
        min_val: float,
        max_val: float,
        horizontal: bool,
    ) -> ft.GestureDetector:
        """horizontal=True: vertical bar dragged left/right (resizes width). False: resizes height."""
        p = pal()
        idle_col = _with_alpha(p["border_strong"], 0.62)
        attr = "width" if horizontal else "height"
        drag_st = {"last": 0.0, "x0": 0.0, "y0": 0.0, "v0": 0.0, "v": 0.0}

        def _ghost_at(v: float):
            scale = max(0.5, float(data_mgr.ui_scale))
            off = (v - drag_st["v0"]) * scale
            if horizontal:
                _ghost_place(drag_st["x0"] + off - 1.5, drag_st["y0"] - 90, 3, 180)
            else:
                _ghost_place(drag_st["x0"] - 60, drag_st["y0"] + off - 1.5, 120, 3)

        def _on_start(e):
            gp = e.global_position
            drag_st.update(x0=float(gp.x), y0=float(gp.y), v0=float(state[state_key]), v=float(state[state_key]))
            _ghost_at(drag_st["v0"])

        def _on_update(e: ft.DragUpdateEvent):
            now = time.monotonic()
            if now - drag_st["last"] < 0.016:
                return
            drag_st["last"] = now
            gp = e.global_position
            scale = max(0.5, float(data_mgr.ui_scale))
            delta = (float(gp.x) - drag_st["x0"]) if horizontal else (float(gp.y) - drag_st["y0"])
            drag_st["v"] = max(min_val, min(max_val, drag_st["v0"] + delta / scale))
            _ghost_at(drag_st["v"])

        def _apply(v: float):
            state[state_key] = float(v)
            setattr(target, attr, sc(v))
            drag_st["v0"] = drag_st["v"] = float(v)
            drag_ghost.visible = False
            try:
                drag_ghost.update()
                target.update()
            except Exception:
                pass

        def _on_end(_e):
            _apply(drag_st["v"])

        def _on_reset(_e):
            _apply(default_val)

        if horizontal:
            bar = ft.Container(width=3, height=44, border_radius=2, bgcolor=idle_col)
            holder = ft.Container(width=10, alignment=ft.Alignment.CENTER, content=bar)
            return ft.GestureDetector(
                mouse_cursor=ft.MouseCursor.RESIZE_COLUMN,
                on_horizontal_drag_start=_on_start,
                on_horizontal_drag_update=_on_update,
                on_horizontal_drag_end=_on_end,
                on_double_tap=_on_reset,
                content=holder,
            )
        bar = ft.Container(width=48, height=3, border_radius=2, bgcolor=idle_col)
        holder = ft.Container(height=10, alignment=ft.Alignment.CENTER, content=bar)
        return ft.GestureDetector(
            mouse_cursor=ft.MouseCursor.RESIZE_ROW,
            on_vertical_drag_start=_on_start,
            on_vertical_drag_update=_on_update,
            on_vertical_drag_end=_on_end,
            on_double_tap=_on_reset,
            content=holder,
        )

    def make_col_splitter(target, state_key, default_val, min_val, max_val) -> ft.GestureDetector:
        return _make_splitter(target, state_key, default_val, min_val, max_val, horizontal=True)

    def make_row_splitter(target, state_key, default_val, min_val, max_val) -> ft.GestureDetector:
        return _make_splitter(target, state_key, default_val, min_val, max_val, horizontal=False)

    def make_date_field(
        label: str = "",
        value: str = "",
        placeholder: str = "",
        allow_clear: bool = False,
        disabled: bool = False,
        on_change_cb: Optional[Callable[[str], None]] = None,
        width: Optional[float] = None,
        expand: Any = None,
    ):
        """Compact desktop date selector backed by native ft.DatePicker."""
        p = pal()
        lang = data_mgr.language
        ph_text = placeholder or t("cal_pick_date")

        val_txt = ft.Text(
            "",
            size=fsc(12),
            weight=ft.FontWeight.W_500,
            color=p["text"],
            max_lines=1,
            overflow=ft.TextOverflow.ELLIPSIS,
            expand=True,
        )
        clear_btn = ft.IconButton(
            icon=ft.Icons.CLOSE_ROUNDED,
            icon_size=ic_sc(14),
            icon_color=p["muted"],
            tooltip=t("cal_tip_clear"),
            width=22,
            height=22,
            padding=0,
            visible=False,
            disabled=disabled,
        )
        drop_icon = ft.Icon(ft.Icons.ARROW_DROP_DOWN_ROUNDED, size=ic_sc(16), color=p["muted"])

        box = ft.Container(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.CALENDAR_MONTH_ROUNDED, size=ic_sc(15), color=p["muted"] if disabled else p["primary"]),
                    val_txt,
                    clear_btn,
                    drop_icon,
                ],
                spacing=5,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=p["entry_bg"],
            border=ft.Border.all(1, p["entry_border"]),
            border_radius=9,
            padding=ft.Padding(9, 7, 5, 7),
            ink=not disabled,
            opacity=0.6 if disabled else 1.0,
            tooltip=t("cal_tip_open"),
        )

        items_col: List[ft.Control] = []
        if label:
            items_col.append(ft.Text(label, size=fsc(11), weight=ft.FontWeight.W_600, color=p["muted"]))
        items_col.append(box)
        col_ctrl = ft.Column(
            items_col,
            spacing=3,
            tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            width=width,
            expand=expand,
        )

        class _DateHandle:
            def __init__(self, initial_val: str):
                self.control = col_ctrl
                self._value = ""
                self.set_date(initial_val, update_ui=False, fire_cb=False)

            @property
            def value(self) -> str:
                return self._value

            @value.setter
            def value(self, v: Optional[str]):
                self.set_date(v or "", update_ui=False, fire_cb=False)

            def set_date(self, iso_val: Optional[str], update_ui: bool = True, fire_cb: bool = True):
                dt = parse_iso_date(str(iso_val or "").strip())
                self._value = dt.isoformat() if dt is not None else ""
                if dt is not None:
                    val_txt.value = format_loc_short_date(lang, dt, include_year=True)
                    val_txt.color = p["text"]
                    clear_btn.visible = bool(allow_clear and not disabled)
                    drop_icon.visible = not clear_btn.visible
                else:
                    val_txt.value = ph_text
                    val_txt.color = p["muted"]
                    clear_btn.visible = False
                    drop_icon.visible = True
                if fire_cb and on_change_cb:
                    on_change_cb(self._value)
                if update_ui:
                    try:
                        box.update()
                    except Exception:
                        page.update()

            def open_picker(self, _e=None):
                if disabled:
                    return
                cur_dt = parse_iso_date(self._value) or date.today()
                today_dt = date.today()

                def on_picked(ev):
                    raw = getattr(ev.control, "value", None)
                    picked = None
                    if isinstance(raw, datetime):
                        picked = raw.astimezone().date() if raw.tzinfo is not None else raw.date()
                    elif isinstance(raw, date):
                        picked = raw
                    elif isinstance(raw, str) and len(raw.strip()) >= 10:
                        picked = parse_iso_date(raw.strip()[:10])
                    if picked is not None:
                        self.set_date(picked.isoformat(), update_ui=True, fire_cb=True)

                picker = ft.DatePicker(
                    value=datetime(cur_dt.year, cur_dt.month, cur_dt.day, 12, 0),
                    first_date=datetime(2000, 1, 1),
                    last_date=datetime(2055, 12, 31),
                    current_date=datetime(today_dt.year, today_dt.month, today_dt.day, 12, 0),
                    locale=ft.Locale(language_code=lang),
                    entry_mode=ft.DatePickerEntryMode.CALENDAR,
                    help_text=label or t("cal_pick_date"),
                    cancel_text=t("cal_cancel"),
                    confirm_text=t("cal_confirm"),
                    on_change=on_picked,
                )
                page.show_dialog(picker)

        handle = _DateHandle(value)
        box.on_click = handle.open_picker
        clear_btn.on_click = lambda _e: handle.set_date("", update_ui=True, fire_cb=True)
        return handle

    def make_paid_toggle_btn(is_paid: bool, on_click=None, disabled: bool = False) -> ft.Container:
        p = pal()
        if is_paid:
            bg, fg = p["btn_paid_bg"], p["btn_paid_fg"]
            icon = ft.Icons.CHECK_CIRCLE_ROUNDED
            lbl = t("btn_paid_short")
            tip = t("tip_mark_unpaid")
        else:
            bg, fg = p["btn_unpaid_bg"], p["btn_unpaid_fg"]
            icon = ft.Icons.RADIO_BUTTON_UNCHECKED_ROUNDED
            lbl = t("btn_mark_paid_short")
            tip = t("tip_mark_paid")
        return ft.Container(
            content=ft.Row(
                [ft.Icon(icon, size=ic_sc(13), color=fg), ft.Text(lbl, size=fsc(10.5), weight=ft.FontWeight.W_600, color=fg)],
                spacing=4,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=bg,
            border_radius=12,
            padding=ft.Padding.symmetric(horizontal=8, vertical=4),
            ink=not disabled,
            opacity=0.6 if disabled else 1.0,
            tooltip=tip,
            on_click=None if disabled else on_click,
        )

    # --- Top-level Layout Slots (updated in place for crisp 60fps reactivity) ---
    top_bar_slot = ft.Container()
    view_banner_slot = ft.Container(visible=False)
    sidebar_content_col = ft.ListView(spacing=8, expand=True)
    sidebar_container = ft.Container(
        content=sidebar_content_col,
        width=SIDEBAR_DEFAULT_WIDTH,
        padding=ft.Padding(12, 8, 6, 12),
    )
    tab_bar_slot = ft.Container()
    tab_slots: List[ft.Container] = [
        ft.Container(visible=(i == 0), padding=ft.Padding(6, 6, 12, 12))
        for i in range(IDX_CAL + 1)
    ]
    tab_versions: List[int] = [-1] * (IDX_CAL + 1)
    tab_stack = ft.Stack(controls=tab_slots, expand=True, fit=ft.StackFit.EXPAND)

    # --- Actions: Scale, Save, Period Switch, View File, Export CSV, Early Payday ---

    def step_ui_scale(delta: float):
        new_s = normalize_ui_scale(data_mgr.ui_scale + delta)
        if abs(new_s - data_mgr.ui_scale) < 1e-3:
            return
        data_mgr.set_ui_scale(new_s)
        apply_page_theme()
        render_all()
        show_toast(t("toast_scale_changed", pct=int(round(new_s * 100))), kind="info", duration_sec=2.0)

    def reset_ui_scale():
        if abs(data_mgr.ui_scale - UI_SCALE_DEFAULT) < 1e-3:
            return
        data_mgr.set_ui_scale(UI_SCALE_DEFAULT)
        apply_page_theme()
        render_all()
        show_toast(t("toast_scale_changed", pct=100), kind="info", duration_sec=2.0)

    def do_manual_save(_e=None):
        if data_mgr.view_mode:
            show_toast(t("toast_save_blocked_view"), kind="warn")
            return
        ts = data_mgr.manual_save()
        if ts:
            show_toast(t("toast_manual_saved", time=ts), kind="ok")

    def return_to_current_month(_e=None):
        data_mgr.load_month(data_mgr.current_month)
        data_mgr.sync_recurring_bills_for_current_month()
        state["editing_entry_id"] = None
        state["editing_rec_id"] = None
        state["editing_extra_inc_id"] = None
        render_all()

    async def on_view_file_click(_e=None):
        try:
            files = await file_picker.pick_files(
                dialog_title=t("dlg_open_archive_title"),
                initial_directory=os.path.abspath(data_mgr.monthly_dir),
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["json"],
                allow_multiple=False,
            )
        except Exception as err:
            show_alert(t("dlg_cannot_open_title"), t("dlg_cannot_open_msg", err=err))
            return
        if not files:
            return
        fpath = getattr(files[0], "path", None)
        if not fpath:
            return
        cur_abs = os.path.abspath(data_mgr.get_month_file_path(data_mgr.current_month))
        if os.path.abspath(fpath) == cur_abs:
            if data_mgr.view_mode:
                return_to_current_month()
            else:
                show_toast(t("dlg_current_month_msg"), kind="info")
            return
        if not data_mgr.view_mode:
            data_mgr.save_current_month()
            data_mgr.save_config()
        ok, err = data_mgr.open_file_in_view_mode(fpath)
        if not ok:
            if err == "not_found":
                show_alert(t("dlg_file_not_found_title"), t("dlg_file_not_found_msg", path=fpath))
            else:
                show_alert(t("dlg_cannot_open_title"), t("dlg_cannot_open_msg", err=err))
            return
        state["editing_entry_id"] = None
        state["editing_rec_id"] = None
        state["editing_extra_inc_id"] = None
        render_all()

    async def on_export_csv_click(_e=None):
        if not data_mgr.entries:
            show_toast(t("dlg_export_empty"), kind="warn")
            return
        try:
            path = await file_picker.save_file(
                dialog_title=t("dlg_export_title"),
                file_name=f"budget_{data_mgr.active_display_month}.csv",
                initial_directory=os.path.abspath(data_mgr.base_dir),
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["csv"],
            )
        except Exception as err:
            show_alert(t("dlg_export_fail_title"), t("dlg_export_fail_msg", err=err))
            return
        if not path:
            return
        if not path.lower().endswith(".csv"):
            path = f"{path}.csv"
        try:
            data_mgr.export_csv(path)
            show_toast(t("dlg_export_done_title") + f" ({len(data_mgr.entries)})", kind="ok")
        except Exception as err:
            show_alert(t("dlg_export_fail_title"), t("dlg_export_fail_msg", err=err))

    def trigger_early_payday_flow(early_date_str: str):
        if data_mgr.view_mode:
            show_toast(t("toast_save_blocked_view"), kind="warn")
            return
        ok, res = data_mgr.preview_early_payday(early_date_str)
        if not ok or not isinstance(res, dict):
            show_alert(t("dlg_early_invalid_title"), str(res))
            return

        info: Dict[str, Any] = res
        cur = data_mgr.currency
        old_range = info["old_range"]
        new_range = info["new_range"]
        next_payday_str = info["new_planned_next"].isoformat()
        if info.get("same_day_initial"):
            body = t(
                "dlg_early_confirm_initial_same_day",
                new_range=new_range,
                next_payday=next_payday_str,
            )
        else:
            body = t(
                "dlg_early_confirm_msg",
                close_end=info["close_end"].isoformat(),
                old_range=old_range,
                new_range=new_range,
                next_payday=next_payday_str,
            )
        if info.get("carryover", 0.0) > 0:
            body += t(
                "dlg_early_confirm_carryover",
                cur=cur,
                carryover=f"{info['carryover']:,.2f}",
                new_salary=f"{info['new_salary']:,.2f}",
            )
        if info.get("moved_count", 0) > 0:
            body += t("dlg_early_confirm_moved", count=info["moved_count"], early_date=early_date_str)

        p = pal()

        def _confirm(_e):
            page.pop_dialog()
            ok2, res2 = data_mgr.trigger_early_payday(early_date_str)
            if not ok2:
                show_alert(t("dlg_early_invalid_title"), str(res2))
                return
            old_lbl, new_lbl = res2  # type: ignore[misc]
            render_all()
            if info.get("same_day_initial"):
                show_toast(t("toast_early_payday_initial_done", new=new_lbl), kind="ok", duration_sec=4.0)
            else:
                msg_toast = t("toast_early_payday_done", old=old_lbl, new=new_lbl)
                if info.get("carryover", 0.0) > 0:
                    msg_toast += t("toast_carryover_suffix", cur=cur, carryover=f"{info['carryover']:,.2f}")
                show_toast(msg_toast, kind="ok", duration_sec=4.0)

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=p["surface"],
            title=ft.Text(t("dlg_early_confirm_title"), size=fsc(15), weight=ft.FontWeight.BOLD, color=p["text"]),
            content=ft.Container(
                content=ft.Text(body, size=fsc(13), color=p["text"]),
                width=440,
            ),
            actions=[
                ft.TextButton(content=ft.Text(t("cal_cancel"), size=fsc(12)), on_click=lambda _e: page.pop_dialog()),
                ft.FilledButton(
                    content=ft.Text(t("period_early_btn"), size=fsc(12), weight=ft.FontWeight.BOLD),
                    bgcolor=p["success"],
                    color="#FFFFFF",
                    on_click=_confirm,
                ),
            ],
        )
        page.show_dialog(dlg)

    # --- Top Header Bar & View Mode Banner ---

    def build_top_bar() -> ft.Control:
        p = pal()
        months = data_mgr.list_available_months()
        cur_suffix = t("month_current_suffix")
        month_opts: List[ft.DropdownOption] = []
        for mk in months:
            lbl = data_mgr.format_period(mk, compact=True)
            text = f"{lbl} {cur_suffix}" if mk == data_mgr.current_month else lbl
            month_opts.append(ft.DropdownOption(key=mk, text=text))
        if data_mgr.active_display_month not in months:
            month_opts.insert(
                0,
                ft.DropdownOption(
                    key=data_mgr.active_display_month,
                    text=data_mgr.format_period(data_mgr.active_display_month, compact=True),
                ),
            )

        def on_period_select(e):
            mk = e.control.value
            if not mk:
                return
            if mk == data_mgr.current_month:
                if data_mgr.view_mode:
                    return_to_current_month()
                return
            if not data_mgr.view_mode:
                data_mgr.save_current_month()
                data_mgr.save_config()
            data_mgr.load_month(mk)
            state["editing_entry_id"] = None
            state["editing_rec_id"] = None
            state["editing_extra_inc_id"] = None
            render_all()

        logo = ft.Image(
            src="logo_wide_dark.png" if is_effective_dark() else "logo_wide_light.png",
            height=sc(26),
            fit=ft.BoxFit.CONTAIN,
        )

        period_dd = make_dropdown(
            options=month_opts,
            value=data_mgr.active_display_month,
            width=sc(215),
            on_select=on_period_select,
        )

        salary_today_btn = ft.FilledButton(
            content=ft.Text(t("btn_salary_today"), size=fsc(11.5), weight=ft.FontWeight.BOLD),
            bgcolor="#059669" if not is_effective_dark() else "#10B981",
            color="#FFFFFF",
            disabled=data_mgr.view_mode,
            tooltip=t("tip_salary_today"),
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=9),
                padding=ft.Padding.symmetric(horizontal=11, vertical=8),
            ),
            on_click=lambda _e: trigger_early_payday_flow(date.today().isoformat()),
        )

        view_file_btn = ft.OutlinedButton(
            content=ft.Text(t("btn_view_file"), size=fsc(11.5), color=p["secondary_text"]),
            style=ft.ButtonStyle(
                bgcolor=p["secondary"],
                side=ft.BorderSide(1, p["border"]),
                shape=ft.RoundedRectangleBorder(radius=9),
                padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            ),
            on_click=on_view_file_click,
        )

        # Compact UI scale pill (A− | 100% | A+)
        scale_pill = ft.Container(
            content=ft.Row(
                [
                    ft.Container(
                        content=ft.Text("A−", size=fsc(11), weight=ft.FontWeight.BOLD, color=p["text"]),
                        padding=ft.Padding.symmetric(horizontal=7, vertical=4),
                        border_radius=6,
                        ink=True,
                        tooltip=t("tip_scale_down"),
                        on_click=lambda _e: step_ui_scale(-UI_SCALE_STEP),
                    ),
                    ft.Container(
                        content=ft.Text(
                            f"{int(round(data_mgr.ui_scale * 100))}%",
                            size=fsc(11),
                            weight=ft.FontWeight.BOLD,
                            color=p["muted"],
                        ),
                        padding=ft.Padding.symmetric(horizontal=7, vertical=4),
                        border_radius=6,
                        ink=True,
                        tooltip=t("tip_scale_reset"),
                        on_click=lambda _e: reset_ui_scale(),
                    ),
                    ft.Container(
                        content=ft.Text("A+", size=fsc(11), weight=ft.FontWeight.BOLD, color=p["text"]),
                        padding=ft.Padding.symmetric(horizontal=7, vertical=4),
                        border_radius=6,
                        ink=True,
                        tooltip=t("tip_scale_up"),
                        on_click=lambda _e: step_ui_scale(UI_SCALE_STEP),
                    ),
                ],
                spacing=0,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=p["surface_alt"],
            border=ft.Border.all(1, p["border"]),
            border_radius=9,
            padding=ft.Padding.symmetric(horizontal=2, vertical=2),
        )

        save_btn = ft.OutlinedButton(
            content=ft.Text(t("btn_save_now"), size=fsc(11.5), weight=ft.FontWeight.W_600, color=p["secondary_text"]),
            disabled=data_mgr.view_mode,
            tooltip=t("tip_save_now"),
            style=ft.ButtonStyle(
                bgcolor=p["secondary"],
                side=ft.BorderSide(1, p["border"]),
                shape=ft.RoundedRectangleBorder(radius=9),
                padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            ),
            on_click=do_manual_save,
        )

        settings_btn = ft.IconButton(
            icon=ft.Icons.SETTINGS_ROUNDED,
            icon_size=ic_sc(19),
            icon_color=p["secondary_text"],
            bgcolor=p["secondary"],
            tooltip=t("tip_settings"),
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=9),
                side=ft.BorderSide(1, p["border"]),
            ),
            on_click=lambda _e: open_settings_dialog(),
        )

        return ft.Container(
            bgcolor=p["surface"],
            border=ft.Border.only(bottom=ft.BorderSide(1, p["border"])),
            padding=ft.Padding.symmetric(horizontal=14, vertical=8),
            content=ft.Row(
                [
                    ft.Row(
                        [logo, period_dd, salary_today_btn, view_file_btn, toast_pill],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        expand=True,
                    ),
                    ft.Row(
                        [scale_pill, save_btn, settings_btn],
                        spacing=6,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        tight=True,
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

    def build_view_banner():
        p = pal()
        if not data_mgr.view_mode:
            view_banner_slot.visible = False
            view_banner_slot.content = None
            return
        fname = (
            os.path.basename(data_mgr.viewed_file_path)
            if data_mgr.viewed_file_path
            else data_mgr.active_display_month
        )
        view_banner_slot.visible = True
        view_banner_slot.content = ft.Container(
            bgcolor=p["toast_warn_bg"],
            border=ft.Border.all(1, p["warning"]),
            border_radius=10,
            margin=ft.Margin(12, 6, 12, 2),
            padding=ft.Padding.symmetric(horizontal=14, vertical=7),
            content=ft.Row(
                [
                    ft.Text(
                        t(
                            "view_banner_full",
                            month=data_mgr.format_period(data_mgr.active_display_month, compact=True),
                            fname=fname,
                            current=data_mgr.format_period(data_mgr.current_month, compact=True),
                        ),
                        size=fsc(12),
                        weight=ft.FontWeight.W_600,
                        color=p["toast_warn_fg"],
                        expand=True,
                    ),
                    ft.FilledButton(
                        content=ft.Text(t("btn_back_current"), size=fsc(11.5), weight=ft.FontWeight.BOLD),
                        bgcolor="#EA580C",
                        color="#FFFFFF",
                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8)),
                        on_click=return_to_current_month,
                    ),
                ],
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

    # --- Left KPI Sidebar (8 Reorderable & Height-Resizable Cards) ---

    def _push_sidebar():
        try:
            sidebar_container.update()
        except Exception:
            try:
                page.update()
            except Exception:
                pass

    def move_kpi_card(card_key: str, delta: int):
        order = list(data_mgr.sidebar_card_order)
        if card_key not in order:
            return
        idx = order.index(card_key)
        new_idx = idx + delta
        if not (0 <= new_idx < len(order)):
            return
        order[idx], order[new_idx] = order[new_idx], order[idx]
        data_mgr.set_sidebar_card_order(order)
        render_sidebar()
        _push_sidebar()

    def reorder_kpi_card(src_key: str, dst_key: str):
        if src_key == dst_key:
            return
        order = list(data_mgr.sidebar_card_order)
        if src_key not in order or dst_key not in order:
            return
        order.remove(src_key)
        dst_idx = order.index(dst_key)
        order.insert(dst_idx, src_key)
        data_mgr.set_sidebar_card_order(order)
        render_sidebar()
        _push_sidebar()

    def build_kpi_card_shell(
        card_key: str,
        idx: int,
        total_cards: int,
        title: str,
        accent: str,
        body_controls: List[ft.Control],
        badge_right: Optional[ft.Control] = None,
        on_card_click=None,
    ) -> ft.Control:
        p = pal()
        saved_h = data_mgr.sidebar_card_heights.get(card_key)
        card_height: Optional[float] = float(sc(saved_h)) if isinstance(saved_h, (int, float)) and saved_h >= 72 else None

        up_btn = ft.Container(
            content=ft.Text("▲", size=fsc(9), weight=ft.FontWeight.BOLD, color=p["border_strong"] if idx == 0 else p["muted"]),
            padding=ft.Padding.symmetric(horizontal=4, vertical=1),
            border_radius=4,
            ink=idx > 0,
            tooltip=t("tip_move_card_up"),
            on_click=None if idx == 0 else (lambda _e, k=card_key: move_kpi_card(k, -1)),
        )
        down_btn = ft.Container(
            content=ft.Text("▼", size=fsc(9), weight=ft.FontWeight.BOLD, color=p["border_strong"] if idx == total_cards - 1 else p["muted"]),
            padding=ft.Padding.symmetric(horizontal=4, vertical=1),
            border_radius=4,
            ink=idx < total_cards - 1,
            tooltip=t("tip_move_card_down"),
            on_click=None if idx == total_cards - 1 else (lambda _e, k=card_key: move_kpi_card(k, 1)),
        )

        hdr_items: List[ft.Control] = [
            ft.Container(width=4, height=12, bgcolor=accent, border_radius=2),
            ft.Text(
                title,
                size=fsc(10),
                weight=ft.FontWeight.BOLD,
                color=p["muted"],
                expand=True,
            ),
        ]
        if badge_right is not None:
            hdr_items.append(badge_right)
        hdr_items.extend([up_btn, down_btn])

        card_box = ft.Container(
            bgcolor=p["surface"],
            border=ft.Border.all(1, p["border"]),
            border_radius=12,
            height=card_height,
            padding=ft.Padding(12, 9, 8, 2),
            ink=on_card_click is not None,
            on_click=on_card_click,
        )

        # Bottom height-resize handle (drag vertically; double-tap to reset)
        drag_h_state = {"h": card_height or float(sc(104)), "last_push": 0.0, "dirty": False}

        def _flush_v():
            if not drag_h_state["dirty"]:
                return
            drag_h_state["dirty"] = False
            drag_h_state["last_push"] = time.monotonic()
            card_box.height = drag_h_state["h"]
            try:
                card_box.update()
            except Exception:
                pass

        def _on_v_start(_e):
            if card_box.height is not None:
                drag_h_state["h"] = float(card_box.height)

        def _on_v_update(e: ft.DragUpdateEvent):
            dy = float(e.primary_delta or (e.local_delta.y if e.local_delta else 0.0) or 0.0)
            nh = max(float(sc(76)), min(float(sc(240)), drag_h_state["h"] + dy))
            drag_h_state["h"] = nh
            drag_h_state["dirty"] = True
            if time.monotonic() - drag_h_state["last_push"] >= 0.028:
                _flush_v()

        def _on_v_end(_e):
            _flush_v()
            logical_h = int(round(drag_h_state["h"] / max(0.5, data_mgr.ui_scale)))
            data_mgr.set_sidebar_card_height(card_key, logical_h)

        def _on_v_reset(_e):
            card_box.height = None
            drag_h_state["dirty"] = False
            data_mgr.set_sidebar_card_height(card_key, None)
            try:
                card_box.update()
            except Exception:
                pass

        resize_grip = ft.GestureDetector(
            mouse_cursor=ft.MouseCursor.RESIZE_ROW,
            on_vertical_drag_start=_on_v_start,
            on_vertical_drag_update=_on_v_update,
            on_vertical_drag_end=_on_v_end,
            on_double_tap=_on_v_reset,
            content=ft.Container(
                height=8,
                alignment=ft.Alignment.CENTER,
                tooltip=t("tip_resize_card"),
                content=ft.Container(width=28, height=3, border_radius=2, bgcolor=_with_alpha(p["border_strong"], 0.45)),
            ),
        )

        card_box.content = ft.Column(
            [
                ft.Row(hdr_items, spacing=5, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Column(body_controls, spacing=3, tight=True, expand=True),
                resize_grip,
            ],
            spacing=4,
            tight=card_height is None,
        )

        draggable = ft.Draggable(
            group="kpi_cards",
            data=card_key,
            content=card_box,
            content_feedback=ft.Container(
                content=ft.Text(title, size=fsc(11), weight=ft.FontWeight.BOLD, color=p["text"]),
                bgcolor=p["surface"],
                border=ft.Border.all(2, p["primary"]),
                border_radius=10,
                padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                width=220,
                opacity=0.92,
            ),
        )

        def _on_accept(e):
            src_ctrl = page.get_control(e.src_id)
            src_key = getattr(src_ctrl, "data", None)
            if src_key:
                reorder_kpi_card(str(src_key), card_key)

        return ft.DragTarget(
            group="kpi_cards",
            content=draggable,
            on_accept=_on_accept,
        )

    def render_sidebar(summary: Optional[Dict[str, Any]] = None):
        p = pal()
        cur = data_mgr.currency
        s = summary if summary is not None else data_mgr.compute_summary()
        sav = s["savings_stats"]
        daily = s["daily_stats"]
        mode_tag = t("mode_archive") if data_mgr.view_mode else ""

        controls: List[ft.Control] = [
            ft.Container(
                padding=ft.Padding(4, 2, 4, 4),
                content=ft.Text(
                    t("sidebar_month_hdr", month=s["period_label"], mode_tag=mode_tag),
                    size=fsc(13.5),
                    weight=ft.FontWeight.BOLD,
                    color=p["text"],
                ),
            )
        ]

        order = list(data_mgr.sidebar_card_order)
        total_cards = len(order)

        for idx, k in enumerate(order):
            if k == "salary":
                title = t("kpi_salary_title_initial") if s["is_initial_period"] else t("kpi_salary_title")
                val_txt = fmt_money(s["salary"])
                sub_parts: List[str] = []
                if s["is_initial_period"]:
                    if s["default_salary"] > 0:
                        sub_parts.append(t("kpi_salary_sub_initial_next", cur=cur, next_sal=f"{s['default_salary']:,.0f}"))
                    else:
                        sub_parts.append(t("kpi_salary_sub_initial"))
                elif s["hourly_rate"] > 0:
                    sub_parts.append(
                        t("kpi_salary_sub_hourly", cur=cur, hourly=f"{s['hourly_rate']:,.2f}", hours=format_hours(s["work_hours_per_month"]))
                    )
                else:
                    sub_parts.append(t("kpi_salary_sub_unset"))
                if s["carryover"] > 0:
                    sub_parts.append(t("kpi_salary_carryover_tag", cur=cur, amount=f"{s['carryover']:,.2f}"))
                if s["extra_income_total"] > 0:
                    sub_parts.append(t("kpi_salary_extra_tag", cur=cur, amount=f"{s['extra_income_total']:,.2f}"))
                controls.append(
                    build_kpi_card_shell(
                        "salary",
                        idx,
                        total_cards,
                        title,
                        KPI_ACCENT_COLORS["salary"],
                        [
                            ft.Text(val_txt, size=fsc(20), weight=ft.FontWeight.BOLD, color=KPI_ACCENT_COLORS["salary"]),
                            ft.Text(" • ".join(sub_parts), size=fsc(10.5), color=p["muted"]),
                        ],
                        on_card_click=lambda _e: open_settings_dialog(),
                    )
                )
            elif k == "spent":
                sub = t("kpi_spent_sub_detail", cur=cur, bills=f"{s['bills_total']:,.0f}", everyday=f"{s['everyday_total']:,.0f}")
                controls.append(
                    build_kpi_card_shell(
                        "spent",
                        idx,
                        total_cards,
                        t("kpi_spent_title"),
                        KPI_ACCENT_COLORS["spent"],
                        [
                            ft.Text(fmt_money(s["total_spent"]), size=fsc(20), weight=ft.FontWeight.BOLD, color=KPI_ACCENT_COLORS["spent"]),
                            ft.Text(sub, size=fsc(10.5), color=p["muted"]),
                        ],
                    )
                )
            elif k == "balance":
                rem = s["remaining_salary"]
                bal_col = p["danger"] if rem < 0 else KPI_ACCENT_COLORS["balance"]
                if s["effective_income"] <= 0:
                    sub = t("kpi_balance_sub_unset")
                elif rem < 0:
                    sub = t("kpi_balance_sub_over", cur=cur, over=f"{abs(rem):,.2f}")
                else:
                    rate = (rem / s["effective_income"]) * 100.0
                    sub = t("kpi_balance_sub_rate", rate=f"{rate:.1f}")
                controls.append(
                    build_kpi_card_shell(
                        "balance",
                        idx,
                        total_cards,
                        t("kpi_balance_title"),
                        bal_col,
                        [
                            ft.Text(fmt_money(rem), size=fsc(20), weight=ft.FontWeight.BOLD, color=bal_col),
                            ft.Text(sub, size=fsc(10.5), color=p["danger"] if rem < 0 else p["muted"]),
                        ],
                    )
                )
            elif k == "savings":
                m_net = sav["this_month_net"]
                sign = "+" if m_net >= 0 else "-"
                if sav["deposit_count"] == 0 and sav["withdraw_count"] == 0:
                    sub = t("kpi_savings_sub_empty")
                elif sav["goal"] > 0:
                    sub = t("kpi_savings_sub_goal", sign=sign, cur=cur, month_net=f"{abs(m_net):,.0f}", pct=f"{sav['goal_pct']:.0f}")
                else:
                    sub = t("kpi_savings_sub_month", sign=sign, cur=cur, month_net=f"{abs(m_net):,.0f}", count=sav["deposit_count"])
                controls.append(
                    build_kpi_card_shell(
                        "savings",
                        idx,
                        total_cards,
                        t("kpi_savings_title"),
                        KPI_ACCENT_COLORS["savings"],
                        [
                            ft.Text(fmt_money(sav["total_balance"]), size=fsc(20), weight=ft.FontWeight.BOLD, color=KPI_ACCENT_COLORS["savings"]),
                            ft.Text(sub, size=fsc(10.5), color=p["muted"]),
                        ],
                        on_card_click=lambda _e: switch_tab(3),
                    )
                )
            elif k == "daily":
                if s["effective_income"] <= 0 and not data_mgr.view_mode:
                    d_val = fmt_money(0.0)
                    d_sub = t("kpi_daily_sub_default")
                    d_col = KPI_ACCENT_COLORS["daily"]
                elif data_mgr.view_mode:
                    days_total = max(1, (data_mgr.period_end - data_mgr.period_start).days + 1)
                    avg_d = s["total_spent"] / days_total
                    d_val = fmt_money(avg_d)
                    d_sub = t("kpi_daily_sub_view", days=days_total)
                    d_col = KPI_ACCENT_COLORS["daily"]
                elif daily["remaining"] < 0:
                    d_val = fmt_money(0.0)
                    d_sub = t("kpi_daily_sub_over", cur=cur, over=f"{abs(daily['remaining']):,.2f}", days=daily["days_left"])
                    d_col = p["danger"]
                else:
                    d_val = fmt_money(daily["daily_budget"])
                    d_sub = t("kpi_daily_sub_ok", cur=cur, rem=f"{daily['remaining']:,.0f}", days=daily["days_left"])
                    d_col = KPI_ACCENT_COLORS["daily"]
                controls.append(
                    build_kpi_card_shell(
                        "daily",
                        idx,
                        total_cards,
                        t("kpi_daily_title"),
                        d_col,
                        [
                            ft.Text(d_val, size=fsc(20), weight=ft.FontWeight.BOLD, color=d_col),
                            ft.Text(d_sub, size=fsc(10.5), color=p["danger"] if d_col == p["danger"] else p["muted"]),
                        ],
                    )
                )
            elif k == "burn":
                pct = s["burn_raw_pct"]
                bar_col = p["danger"] if pct > 100 else (p["warning"] if pct >= 80 else p["success"])
                if s["effective_income"] <= 0:
                    burn_txt = t("kpi_burn_nosalary", cur=cur, spent=f"{s['total_spent']:,.2f}") if s["total_spent"] > 0 else t("kpi_burn_default")
                elif data_mgr.view_mode:
                    burn_txt = t("kpi_burn_view", pct=f"{pct:.0f}", cur=cur, rem=f"{s['remaining_salary']:,.2f}")
                elif s["remaining_salary"] < 0:
                    burn_txt = t("kpi_burn_over", cur=cur, over=f"{abs(s['remaining_salary']):,.2f}", spent=f"{s['total_spent']:,.0f}", salary=f"{s['effective_income']:,.0f}")
                else:
                    burn_txt = t("kpi_burn_ok", days=daily["days_left"], cur=cur, daily=f"{daily['daily_budget']:,.2f}")
                controls.append(
                    build_kpi_card_shell(
                        "burn",
                        idx,
                        total_cards,
                        t("kpi_burn_title"),
                        bar_col,
                        [
                            ft.ProgressBar(value=s["burn_clamped"], color=bar_col, bgcolor=p["progress_track"], height=8, border_radius=4),
                            ft.Text(burn_txt, size=fsc(10.5), color=p["muted"]),
                        ],
                        badge_right=ft.Text(f"{pct:.0f}%", size=fsc(11), weight=ft.FontWeight.BOLD, color=bar_col),
                    )
                )
            elif k == "want":
                w_spent = s["wants_spent"]
                cap = s["want_limit"]
                if cap > 0:
                    wpct = (w_spent / cap) * 100.0
                    if w_spent > cap:
                        w_sub = t("kpi_want_sub_over", cur=cur, cap=f"{cap:,.0f}", pct=f"{wpct:.0f}")
                        w_col = p["danger"]
                    else:
                        w_sub = t("kpi_want_sub_pct", pct=f"{wpct:.0f}", cur=cur, cap=f"{cap:,.0f}")
                        w_col = KPI_ACCENT_COLORS["want"]
                elif s["total_spent"] > 0:
                    share = (w_spent / s["total_spent"]) * 100.0
                    w_sub = t("kpi_want_sub_share", share=f"{share:.0f}")
                    w_col = KPI_ACCENT_COLORS["want"]
                else:
                    w_sub = t("kpi_want_sub_default")
                    w_col = KPI_ACCENT_COLORS["want"]
                controls.append(
                    build_kpi_card_shell(
                        "want",
                        idx,
                        total_cards,
                        t("kpi_want_title"),
                        w_col,
                        [
                            ft.Text(fmt_money(w_spent), size=fsc(20), weight=ft.FontWeight.BOLD, color=w_col),
                            ft.Text(w_sub, size=fsc(10.5), color=p["danger"] if w_col == p["danger"] else p["muted"]),
                        ],
                        on_card_click=lambda _e: switch_tab(2),
                    )
                )
            elif k == "resisted":
                sub = t("kpi_resisted_sub_detail", resisted=s["resisted_count"], wishlist=s["wishlist_count"])
                controls.append(
                    build_kpi_card_shell(
                        "resisted",
                        idx,
                        total_cards,
                        t("kpi_resisted_title"),
                        KPI_ACCENT_COLORS["resisted"],
                        [
                            ft.Text(fmt_money(s["total_resisted"]), size=fsc(20), weight=ft.FontWeight.BOLD, color=KPI_ACCENT_COLORS["resisted"]),
                            ft.Text(sub, size=fsc(10.5), color=p["muted"]),
                        ],
                        on_card_click=lambda _e: switch_tab(2),
                    )
                )

        sidebar_content_col.controls = controls

    # --- Top 5-Tab Workspace Navigation Strip ---

    def switch_tab(idx: int):
        old_idx = state["active_tab"]
        if idx == old_idx:
            return
        state["active_tab"] = idx
        tab_slots[old_idx].visible = False
        tab_slots[idx].visible = True
        if tab_slots[idx].content is None or tab_versions[idx] != state["data_version"]:
            tab_slots[idx].content = build_tab_by_index(idx)
            tab_versions[idx] = state["data_version"]
        render_tab_bar()
        try:
            tab_bar_slot.update()
            tab_slots[old_idx].update()
            tab_slots[idx].update()
        except Exception:
            page.update()

    def render_tab_bar():
        p = pal()
        tabs_meta = [
            (0, t("tab_trans")),
            (1, t("tab_recurring")),
            (2, t("tab_impulse")),
            (3, t("tab_savings")),
            (4, t("tab_analytics")),
            (IDX_TODO, f"✅ {t('todo_tab')}"),
            (IDX_CAL, f"📅 {t('todo_cal_tab')}"),
        ]
        btns: List[ft.Control] = []
        for idx, lbl in tabs_meta:
            active = state["active_tab"] == idx
            fg = contrast_text_for_bg(p["primary"]) if active else p["text"]
            btns.append(
                ft.Container(
                    content=ft.Text(
                        lbl,
                        size=fsc(12.5),
                        weight=ft.FontWeight.BOLD if active else ft.FontWeight.W_500,
                        color=fg,
                    ),
                    bgcolor=p["primary"] if active else "transparent",
                    border_radius=9,
                    padding=ft.Padding.symmetric(horizontal=14, vertical=8),
                    ink=True,
                    on_click=lambda _e, i=idx: switch_tab(i),
                )
            )
        tab_bar_slot.content = ft.Container(
            bgcolor=p["seg_bg"],
            border=ft.Border.all(1, p["border"]),
            border_radius=12,
            margin=ft.Margin(6, 8, 12, 2),
            padding=4,
            content=ft.Row(btns, spacing=4, scroll=ft.ScrollMode.AUTO),
        )

    # =========================================================================
    # TAB 1: TRANSACTIONS (2-Column Split)
    # =========================================================================

    def reset_tx_form():
        state["editing_entry_id"] = None
        state["tx_desc"] = ""
        state["tx_price"] = ""
        state["tx_date"] = date.today().isoformat()
        state["tx_cat"] = CATEGORIES[0]
        state["tx_type"] = EXPENSE_TYPES[0]
        state["tx_nec"] = "Essential"
        state["tx_comment"] = ""

    def load_entry_for_edit(item: Dict[str, Any]):
        if data_mgr.view_mode:
            return
        state["editing_entry_id"] = item["id"]
        state["tx_desc"] = str(item.get("description", ""))
        state["tx_price"] = f"{float(item.get('price', 0.0)):.2f}"
        state["tx_date"] = str(item.get("date", date.today().isoformat()))
        state["tx_cat"] = str(item.get("category", CATEGORIES[0]))
        state["tx_type"] = str(item.get("type", EXPENSE_TYPES[0]))
        state["tx_nec"] = str(item.get("necessity", "Essential"))
        state["tx_comment"] = str(item.get("comment", ""))
        render_active_tab(push=True)

    def commit_entry_data(entry_data: Dict[str, Any], edit_id: Optional[int] = None):
        if edit_id is not None:
            data_mgr.update_entry(edit_id, entry_data)
            reset_tx_form()
            render_data_change()
            show_toast(
                t("toast_entry_updated", desc=entry_data["description"], cur=data_mgr.currency, price=f"{entry_data['price']:,.2f}"),
                kind="ok",
            )
        else:
            data_mgr.add_entry(entry_data)
            reset_tx_form()
            render_data_change()
            show_toast(
                t("toast_entry_added", desc=entry_data["description"], cur=data_mgr.currency, price=f"{entry_data['price']:,.2f}"),
                kind="ok",
            )

    def run_daily_budget_check(desc: str, price: float, on_confirm: Callable[[], None], exclude_entry_id: Optional[int] = None):
        stats = data_mgr.calculate_daily_budget(exclude_entry_id=exclude_entry_id)
        if data_mgr.get_effective_income() <= 0 or stats["daily_budget"] <= 0:
            on_confirm()
            return
        if price <= stats["daily_budget"]:
            on_confirm()
            return
        p = pal()
        cur = data_mgr.currency
        over = price - stats["daily_budget"]
        new_rem = stats["remaining"] - price
        new_daily = max(0.0, new_rem / max(1, stats["days_left"]))
        msg = t(
            "dlg_daily_over_msg",
            desc=desc,
            cur=cur,
            price=f"{price:,.2f}",
            daily=f"{stats['daily_budget']:,.2f}",
            over=f"{over:,.2f}",
            new_rem=f"{new_rem:,.2f}",
            new_daily=f"{new_daily:,.2f}",
            days=stats["days_left"],
        )

        def _yes(_e):
            page.pop_dialog()
            on_confirm()

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=p["surface"],
            title=ft.Text(t("dlg_daily_over_title"), size=fsc(15), weight=ft.FontWeight.BOLD, color=p["warning"]),
            content=ft.Container(content=ft.Text(msg, size=fsc(13), color=p["text"]), width=440),
            actions=[
                ft.TextButton(content=ft.Text(t("cal_cancel"), size=fsc(12)), on_click=lambda _e: page.pop_dialog()),
                ft.FilledButton(
                    content=ft.Text(t("mc_btn_buy"), size=fsc(12), weight=ft.FontWeight.BOLD),
                    bgcolor=p["warning_btn"],
                    color="#FFFFFF",
                    on_click=_yes,
                ),
            ],
        )
        page.show_dialog(dlg)

    def open_mindful_pause_dialog(entry_data: Dict[str, Any]):
        p = pal()
        cur = data_mgr.currency
        s = data_mgr.compute_summary()
        price = float(entry_data["price"])
        desc = str(entry_data["description"])

        details: List[ft.Control] = [
            make_pill(t("mc_badge"), p["badge_want_bg"], p["badge_want_fg"], font_size=10.5),
            ft.Text(t("mc_prompt", cur=cur, price=f"{price:,.2f}"), size=fsc(13), color=p["muted"]),
            ft.Text(f'"{desc}"', size=fsc(16), weight=ft.FontWeight.BOLD, color=p["text"]),
        ]
        if s["hourly_rate"] > 0:
            hrs = price / s["hourly_rate"]
            sal_pct = (price / s["effective_income"]) * 100.0 if s["effective_income"] > 0 else 0.0
            details.append(
                ft.Container(
                    bgcolor=p["surface_alt"],
                    border=ft.Border.all(1, p["border"]),
                    border_radius=10,
                    padding=10,
                    content=ft.Text(
                        t("mc_work_time", hrs=f"{hrs:.1f}", pct=f"{sal_pct:.1f}"),
                        size=fsc(12),
                        color=p["text"],
                    ),
                )
            )
        proj_want = s["wants_spent"] + price
        if s["want_limit"] > 0:
            if proj_want > s["want_limit"]:
                w_msg = t("mc_want_over", cur=cur, cap=f"{s['want_limit']:,.2f}", over=f"{proj_want - s['want_limit']:,.2f}")
                w_col = p["danger"]
            else:
                w_msg = t("mc_want_after", cur=cur, proj=f"{proj_want:,.2f}", cap=f"{s['want_limit']:,.2f}", pct=f"{(proj_want / s['want_limit']) * 100:.0f}")
                w_col = p["warning"]
        else:
            w_msg = t("mc_want_total", cur=cur, proj=f"{proj_want:,.2f}")
            w_col = p["muted"]
        details.append(ft.Text(w_msg, size=fsc(12), weight=ft.FontWeight.W_600, color=w_col))
        details.append(ft.Text(t("mc_question"), size=fsc(12.5), italic=True, color=p["text"]))

        def _resist(_e):
            page.pop_dialog()
            data_mgr.log_resisted_impulse(desc, price, entry_data["category"])
            reset_tx_form()
            render_data_change()
            show_toast(t("toast_resisted", desc=desc, cur=cur, price=f"{price:,.2f}"), kind="ok")

        def _wait_48h(_e):
            page.pop_dialog()
            data_mgr.add_wishlist_item({"description": desc, "price": price, "category": entry_data["category"], "cooldown_hours": 48})
            reset_tx_form()
            render_data_change()
            show_toast(t("toast_wish_48h_price", desc=desc, cur=cur, price=f"{price:,.2f}"), kind="info")

        def _buy_anyway(_e):
            page.pop_dialog()
            run_daily_budget_check(desc, price, lambda: commit_entry_data(entry_data, edit_id=None))

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=p["surface"],
            title=ft.Text(t("mc_title"), size=fsc(15), weight=ft.FontWeight.BOLD, color=p["text"]),
            content=ft.Container(width=470, content=ft.Column(details, spacing=10, tight=True)),
            actions=[
                ft.FilledButton(
                    content=ft.Text(t("mc_btn_resist"), size=fsc(11.5), weight=ft.FontWeight.BOLD),
                    bgcolor=p["success"],
                    color="#FFFFFF",
                    on_click=_resist,
                ),
                ft.FilledButton(
                    content=ft.Text(t("mc_btn_wait"), size=fsc(11.5), weight=ft.FontWeight.W_600),
                    bgcolor=p["primary"],
                    color=contrast_text_for_bg(p["primary"]),
                    on_click=_wait_48h,
                ),
                ft.OutlinedButton(
                    content=ft.Text(t("mc_btn_buy"), size=fsc(11.5), color=p["danger"]),
                    on_click=_buy_anyway,
                ),
                ft.TextButton(content=ft.Text(t("mc_btn_cancel"), size=fsc(11.5)), on_click=lambda _e: page.pop_dialog()),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        page.show_dialog(dlg)

    def confirm_delete_entry(item: Dict[str, Any]):
        if data_mgr.view_mode:
            return
        p = pal()
        desc = item.get("description", "")
        price = float(item.get("price", 0.0))

        def _yes(_e):
            page.pop_dialog()
            if state["editing_entry_id"] == item["id"]:
                reset_tx_form()
            data_mgr.delete_entry(item["id"])
            render_data_change()
            show_toast(t("toast_entry_deleted", desc=desc), kind="info")

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=p["surface"],
            title=ft.Text(t("dlg_del_confirm_title"), size=fsc(15), weight=ft.FontWeight.BOLD, color=p["text"]),
            content=ft.Text(t("dlg_del_entry_msg", desc=desc, cur=data_mgr.currency, price=f"{price:,.2f}"), size=fsc(13), color=p["text"]),
            actions=[
                ft.TextButton(content=ft.Text(t("cal_cancel"), size=fsc(12)), on_click=lambda _e: page.pop_dialog()),
                ft.FilledButton(content=ft.Text("Delete", size=fsc(12)), bgcolor=p["danger"], color="#FFFFFF", on_click=_yes),
            ],
        )
        page.show_dialog(dlg)

    def build_transactions_tab() -> ft.Control:
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency
        vm = data_mgr.view_mode
        is_edit = state["editing_entry_id"] is not None
        tx_cache: Dict[str, Any] = {
            "data_version": None,
            "entries": None,
            "search_text": None,
            "sorted_entries": {},
        }

        # --- LEFT COLUMN: Add/Edit Entry Form + Quick Presets ---
        desc_tf = make_textfield(
            value=state["tx_desc"],
            hint_text=t("ph_desc"),
            disabled=vm,
            on_change=lambda e: state.__setitem__("tx_desc", e.control.value or ""),
        )
        price_tf = make_textfield(
            value=state["tx_price"],
            hint_text=t("ph_price", cur=cur),
            disabled=vm,
            expand=True,
            on_change=lambda e: state.__setitem__("tx_price", e.control.value or ""),
        )
        date_h = make_date_field(
            value=state["tx_date"],
            disabled=vm,
            expand=True,
            on_change_cb=lambda v: state.__setitem__("tx_date", v or date.today().isoformat()),
        )
        cat_dd = make_dropdown(
            options=[ft.DropdownOption(key=c, text=tr_category(lang, c)) for c in CATEGORIES],
            value=state["tx_cat"] if state["tx_cat"] in CATEGORIES else CATEGORIES[0],
            disabled=vm,
            expand=True,
            on_select=lambda e: state.__setitem__("tx_cat", e.control.value or CATEGORIES[0]),
        )
        type_dd = make_dropdown(
            options=[ft.DropdownOption(key=et, text=tr_type(lang, et)) for et in EXPENSE_TYPES],
            value=state["tx_type"] if state["tx_type"] in EXPENSE_TYPES else EXPENSE_TYPES[0],
            disabled=vm,
            expand=True,
            on_select=lambda e: state.__setitem__("tx_type", e.control.value or EXPENSE_TYPES[0]),
        )
        comment_tf = make_textfield(
            value=state["tx_comment"],
            hint_text=t("ph_comment"),
            disabled=vm,
            on_change=lambda e: state.__setitem__("tx_comment", e.control.value or ""),
        )

        # Need / Want Segmented Buttons (in-place update, zero tab rebuild)
        need_txt = ft.Text(
            t("badge_need"),
            size=fsc(11.5),
            weight=ft.FontWeight.BOLD,
            color=contrast_text_for_bg(p["primary"]) if state["tx_nec"] == "Essential" else p["muted"],
            text_align=ft.TextAlign.CENTER,
        )
        need_btn = ft.Container(
            content=need_txt,
            bgcolor=p["primary"] if state["tx_nec"] == "Essential" else p["seg_unselected"],
            border_radius=8,
            padding=ft.Padding.symmetric(vertical=7),
            expand=True,
            alignment=ft.Alignment.CENTER,
            ink=not vm,
        )
        want_txt = ft.Text(
            t("badge_want"),
            size=fsc(11.5),
            weight=ft.FontWeight.BOLD,
            color="#FFFFFF" if state["tx_nec"] == "Unnecessary" else p["muted"],
            text_align=ft.TextAlign.CENTER,
        )
        want_btn = ft.Container(
            content=want_txt,
            bgcolor=p["warning_btn"] if state["tx_nec"] == "Unnecessary" else p["seg_unselected"],
            border_radius=8,
            padding=ft.Padding.symmetric(vertical=7),
            expand=True,
            alignment=ft.Alignment.CENTER,
            ink=not vm,
        )
        nec_row = ft.Row([need_btn, want_btn], spacing=6)

        def set_tx_nec(val: str, push: bool = True):
            if vm:
                return
            state["tx_nec"] = val
            is_ess = val == "Essential"
            need_btn.bgcolor = p["primary"] if is_ess else p["seg_unselected"]
            need_txt.color = contrast_text_for_bg(p["primary"]) if is_ess else p["muted"]
            want_btn.bgcolor = p["warning_btn"] if not is_ess else p["seg_unselected"]
            want_txt.color = "#FFFFFF" if not is_ess else p["muted"]
            if push:
                try:
                    nec_row.update()
                except Exception:
                    pass

        need_btn.on_click = None if vm else (lambda _e: set_tx_nec("Essential"))
        want_btn.on_click = None if vm else (lambda _e: set_tx_nec("Unnecessary"))

        def on_submit_tx(_e=None):
            if vm:
                return
            desc = (state["tx_desc"] or "").strip()
            if not desc:
                show_alert(t("dlg_missing_desc_title"), t("dlg_missing_desc_entry"))
                return
            try:
                price = round(float(str(state["tx_price"]).replace(",", ".").strip()), 2)
                if price < 0:
                    raise ValueError
            except ValueError:
                show_alert(t("dlg_invalid_price_title"), t("dlg_invalid_price_nonneg"))
                return
            d_str = state["tx_date"] or date.today().isoformat()
            if not validate_iso_date(d_str):
                show_alert(t("dlg_invalid_date_title"), t("dlg_invalid_date_msg"))
                return
            entry_data = {
                "description": desc,
                "price": price,
                "date": d_str,
                "category": state["tx_cat"],
                "type": state["tx_type"],
                "necessity": state["tx_nec"],
                "comment": (state["tx_comment"] or "").strip(),
            }
            edit_id = state["editing_entry_id"]
            if edit_id is None and entry_data["necessity"] == "Unnecessary" and data_mgr.mindful_check and price > 0:
                open_mindful_pause_dialog(entry_data)
                return
            run_daily_budget_check(
                desc,
                price,
                lambda: commit_entry_data(entry_data, edit_id=edit_id),
                exclude_entry_id=edit_id,
            )

        def on_wait_48h(_e=None):
            if vm:
                return
            desc = (state["tx_desc"] or "").strip()
            if not desc:
                show_alert(t("dlg_missing_desc_title"), t("dlg_missing_desc_wish"))
                return
            try:
                price = round(float(str(state["tx_price"]).replace(",", ".").strip()), 2)
                if price <= 0:
                    raise ValueError
            except ValueError:
                show_alert(t("dlg_invalid_price_title"), t("dlg_invalid_price_wish"))
                return
            data_mgr.add_wishlist_item(
                {"description": desc, "price": price, "category": state["tx_cat"], "cooldown_hours": 48}
            )
            reset_tx_form()
            render_data_change()
            show_toast(t("toast_wish_48h", desc=desc), kind="info")

        def on_save_as_preset(_e=None):
            if vm:
                return
            desc = (state["tx_desc"] or "").strip()
            if not desc:
                show_alert(t("dlg_missing_desc_title"), t("dlg_missing_desc_preset"))
                return
            try:
                price = round(float(str(state["tx_price"] or "0").replace(",", ".").strip()), 2)
                if price < 0:
                    price = 0.0
            except ValueError:
                price = 0.0
            data_mgr.save_form_as_preset(desc, price, state["tx_cat"], state["tx_type"], state["tx_nec"])
            state["data_version"] += 1
            render_active_tab(push=True)
            show_toast(t("toast_preset_saved", desc=desc), kind="ok")

        def on_cancel_edit(_e=None):
            reset_tx_form()
            render_active_tab(push=True)
            show_toast(t("toast_edit_cancelled"), kind="info", duration_sec=1.8)

        desc_tf.on_submit = on_submit_tx
        price_tf.on_submit = on_submit_tx
        comment_tf.on_submit = on_submit_tx

        form_hdr_text = (
            t("form_edit_entry", desc=state["tx_desc"][:24]) if is_edit else t("form_add_entry")
        )
        form_controls: List[ft.Control] = [
            ft.Text(form_hdr_text, size=fsc(13.5), weight=ft.FontWeight.BOLD, color=p["primary"] if is_edit else p["text"]),
            desc_tf,
            ft.Row([price_tf, date_h.control], spacing=8),
            ft.Row([cat_dd, type_dd], spacing=8),
            nec_row,
            comment_tf,
            ft.FilledButton(
                content=ft.Text(t("btn_save_changes") if is_edit else t("btn_add_entry"), size=fsc(12.5), weight=ft.FontWeight.BOLD),
                bgcolor=p["success"] if is_edit else p["primary"],
                color="#FFFFFF" if is_edit else contrast_text_for_bg(p["primary"]),
                disabled=vm,
                width=float("inf"),
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=9), padding=ft.Padding.symmetric(vertical=10)),
                on_click=on_submit_tx,
            ),
            ft.Row(
                [
                    ft.OutlinedButton(
                        content=ft.Text(t("btn_wait_48h"), size=fsc(11), color=p["text"]),
                        disabled=vm,
                        expand=True,
                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8), padding=ft.Padding.symmetric(horizontal=6, vertical=7)),
                        on_click=on_wait_48h,
                    ),
                    ft.OutlinedButton(
                        content=ft.Text(t("btn_save_preset"), size=fsc(11), color=p["text"]),
                        disabled=vm,
                        expand=True,
                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8), padding=ft.Padding.symmetric(horizontal=6, vertical=7)),
                        on_click=on_save_as_preset,
                    ),
                ],
                spacing=6,
            ),
        ]
        if is_edit:
            form_controls.append(
                ft.TextButton(
                    content=ft.Text(t("btn_cancel_edit"), size=fsc(11.5), color=p["danger"]),
                    on_click=on_cancel_edit,
                )
            )

        form_card = make_card(
            padding=13,
            height=sc(state["tx_form_height"]),
            border_color=p["primary"] if is_edit else p["border"],
            content=ft.Column(form_controls, spacing=8, scroll=ft.ScrollMode.AUTO, expand=True),
        )

        # Quick Presets Card (in-place form fill when not leaving edit mode)
        def apply_preset(pr: Dict[str, Any]):
            if vm:
                return
            was_edit = state["editing_entry_id"] is not None
            state["editing_entry_id"] = None
            state["tx_desc"] = str(pr.get("description", ""))
            pr_p = float(pr.get("price", 0.0) or 0.0)
            state["tx_price"] = f"{pr_p:.2f}" if pr_p > 0 else ""
            state["tx_cat"] = str(pr.get("category", CATEGORIES[0]))
            state["tx_type"] = str(pr.get("type", EXPENSE_TYPES[0]))
            state["tx_nec"] = str(pr.get("necessity", "Unnecessary"))
            if was_edit:
                render_active_tab(push=True)
            else:
                desc_tf.value = state["tx_desc"]
                price_tf.value = state["tx_price"]
                cat_dd.value = state["tx_cat"] if state["tx_cat"] in CATEGORIES else CATEGORIES[0]
                type_dd.value = state["tx_type"] if state["tx_type"] in EXPENSE_TYPES else EXPENSE_TYPES[0]
                set_tx_nec(state["tx_nec"], push=False)
                try:
                    form_card.update()
                except Exception:
                    pass
            show_toast(t("toast_preset_loaded", desc=state["tx_desc"]), kind="info", duration_sec=2.0)

        preset_chips: List[ft.Control] = []
        if not data_mgr.presets:
            preset_chips.append(ft.Text(t("empty_presets_bar"), size=fsc(11.5), color=p["muted"]))
        else:
            for pr in data_mgr.presets:
                is_want = pr.get("necessity") == "Unnecessary"
                bg = p["chip_want_bg"] if is_want else p["chip_need_bg"]
                fg = p["chip_want_fg"] if is_want else p["chip_need_fg"]
                bd = p["chip_want_border"] if is_want else p["chip_need_border"]
                pr_price = float(pr.get("price", 0.0) or 0.0)
                price_tag = f" {fmt_money(pr_price, 0)}" if pr_price > 0 else ""
                preset_chips.append(
                    ft.Container(
                        content=ft.Row(
                            [
                                ft.Text(
                                    str(pr.get("label") or pr.get("description", "")),
                                    size=fsc(11.5),
                                    weight=ft.FontWeight.W_600,
                                    color=fg,
                                    expand=True,
                                    max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                ),
                                ft.Text(price_tag, size=fsc(11), weight=ft.FontWeight.BOLD, color=fg),
                            ],
                            spacing=4,
                        ),
                        bgcolor=bg,
                        border=ft.Border.all(1, bd),
                        border_radius=9,
                        padding=ft.Padding.symmetric(horizontal=10, vertical=7),
                        ink=not vm,
                        opacity=0.55 if vm else 1.0,
                        on_click=None if vm else (lambda _e, item=pr: apply_preset(item)),
                    )
                )

        presets_card = make_card(
            padding=12,
            expand=True,
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Text(t("hdr_quick_presets"), size=fsc(12.5), weight=ft.FontWeight.BOLD, color=p["text"], expand=True),
                            ft.TextButton(
                                content=ft.Text(t("btn_manage"), size=fsc(11), color=p["primary"]),
                                disabled=vm,
                                on_click=lambda _e: open_preset_manager_dialog(),
                            ),
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.ListView(controls=preset_chips, spacing=5, expand=True),
                ],
                spacing=6,
                expand=True,
            ),
        )

        tx_v_splitter = make_row_splitter(form_card, "tx_form_height", 370.0, 170.0, 640.0)
        left_col = ft.Container(
            width=sc(state["tx_left_width"]),
            content=ft.Column([form_card, tx_v_splitter, presets_card], spacing=0, expand=True),
        )

        # --- RIGHT COLUMN: Filter Bar + Extra Income Bar + Grouped List ---

        count_txt_ctrl = ft.Text("", size=fsc(11.5), weight=ft.FontWeight.W_600, color=p["muted"])
        tx_list_slot = ft.Container(expand=True)

        # Helper to render a single expense row
        def make_entry_row(item: Dict[str, Any], is_rec: bool = False) -> ft.Container:
            is_paid = bool(item.get("paid", False)) if is_rec else False
            cat = item.get("category", "Other")
            cat_col = CATEGORY_COLORS.get(cat, "#64748B")
            is_want = item.get("necessity") == "Unnecessary"
            is_bill = item.get("type") == "Monthly Bill"

            if is_rec:
                row_bg = p["rec_paid_bg"] if is_paid else p["rec_bg"]
                row_bd = p["rec_paid_border"] if is_paid else p["rec_border"]
            else:
                row_bg = p["surface"]
                row_bd = p["border"]

            badges: List[ft.Control] = [
                make_pill(tr_category(lang, cat), _with_alpha(cat_col, 0.14), cat_col, font_size=10),
                make_pill(
                    t("badge_bill") if is_bill else t("badge_everyday"),
                    p["badge_bill_bg"] if is_bill else p["badge_day_bg"],
                    p["badge_bill_fg"] if is_bill else p["badge_day_fg"],
                    font_size=10,
                ),
                make_pill(
                    t("badge_want") if is_want else t("badge_need"),
                    p["badge_want_bg"] if is_want else p["badge_need_bg"],
                    p["badge_want_fg"] if is_want else p["badge_need_fg"],
                    font_size=10,
                ),
            ]

            sub_row_items: List[ft.Control] = [
                ft.Text(item.get("date", ""), size=fsc(10.5), color=p["muted"]),
                *badges,
            ]
            cmt = (item.get("comment") or "").strip()
            if cmt:
                sub_row_items.append(
                    ft.Text(f"💬 {cmt}", size=fsc(10.5), italic=True, color=p["muted"], max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, expand=True)
                )

            right_actions: List[ft.Control] = []
            if is_rec:
                def _toggle_p(_e, eid=item["id"]):
                    if vm:
                        return
                    upd = data_mgr.toggle_recurring_entry_paid(eid)
                    render_data_change()
                    if upd:
                        key = "toast_rec_paid" if upd.get("paid") else "toast_rec_unpaid"
                        show_toast(t(key, desc=upd.get("description", "")), kind="ok" if upd.get("paid") else "info")

                right_actions.append(make_paid_toggle_btn(is_paid, on_click=_toggle_p, disabled=vm))

            right_actions.extend([
                ft.Text(
                    fmt_money(float(item.get("price", 0.0))),
                    size=fsc(13.5),
                    weight=ft.FontWeight.BOLD,
                    color=p["rec_paid_accent"] if (is_rec and is_paid) else (p["warning"] if is_want else p["text"]),
                ),
                ft.IconButton(
                    icon=ft.Icons.EDIT_OUTLINED,
                    icon_size=ic_sc(16),
                    icon_color=p["muted"],
                    disabled=vm,
                    on_click=lambda _e, it=item: load_entry_for_edit(it),
                ),
                ft.IconButton(
                    icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
                    icon_size=ic_sc(16),
                    icon_color=p["danger"],
                    disabled=vm,
                    on_click=lambda _e, it=item: confirm_delete_entry(it),
                ),
            ])

            return ft.Container(
                bgcolor=row_bg,
                border=ft.Border.all(1, row_bd),
                border_radius=10,
                padding=ft.Padding(10, 7, 6, 7),
                content=ft.Row(
                    [
                        ft.Container(
                            width=sc(32),
                            height=sc(32),
                            border_radius=9,
                            bgcolor=_with_alpha(cat_col, 0.16),
                            alignment=ft.Alignment.CENTER,
                            content=ft.Icon(CATEGORY_ICONS.get(cat, ft.Icons.CATEGORY_ROUNDED), size=ic_sc(17), color=cat_col),
                        ),
                        ft.Column(
                            [
                                ft.Text(
                                    str(item.get("description", "")),
                                    size=fsc(12.5),
                                    weight=ft.FontWeight.W_600,
                                    color=p["text"],
                                    max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                ),
                                ft.Row(sub_row_items, spacing=5, wrap=False, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                            ],
                            spacing=3,
                            expand=True,
                        ),
                        ft.Row(right_actions, spacing=4, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    ],
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            )

        def _rebuild_tx_list(push: bool = False):
            # Filter & sort entries
            q = state["search_query"].strip().lower()
            if (
                tx_cache["data_version"] != state["data_version"]
                or tx_cache["entries"] is not data_mgr.entries
            ):
                tx_cache["data_version"] = state["data_version"]
                tx_cache["entries"] = data_mgr.entries
                tx_cache["search_text"] = None
                tx_cache["sorted_entries"] = {}

            if q and tx_cache["search_text"] is None:
                tx_cache["search_text"] = {
                    id(entry): " ".join(
                        [
                            str(entry.get("description", "")),
                            str(entry.get("category", "")),
                            tr_category(lang, str(entry.get("category", "Other"))),
                            str(entry.get("comment", "")),
                            str(entry.get("date", "")),
                        ]
                    ).lower()
                    for entry in data_mgr.entries
                }

            sort_option = state["sort_option"]
            ordered_entries = tx_cache["sorted_entries"].get(sort_option)
            if ordered_entries is None:
                if sort_option == "Oldest Date":
                    ordered_entries = sorted(data_mgr.entries, key=lambda x: (x.get("date", ""), x.get("id", 0)))
                elif sort_option == "Highest Price":
                    ordered_entries = sorted(data_mgr.entries, key=lambda x: (-float(x.get("price", 0.0)), x.get("date", "")))
                elif sort_option == "Lowest Price":
                    ordered_entries = sorted(data_mgr.entries, key=lambda x: (float(x.get("price", 0.0)), x.get("date", "")))
                else:
                    ordered_entries = sorted(data_mgr.entries, key=lambda x: (x.get("date", ""), x.get("id", 0)), reverse=True)
                tx_cache["sorted_entries"][sort_option] = ordered_entries

            filtered: List[Dict[str, Any]] = []
            for entry in ordered_entries:
                if state["filter_type"] != "All" and entry.get("type") != state["filter_type"]:
                    continue
                if state["filter_necessity"] != "All" and entry.get("necessity") != state["filter_necessity"]:
                    continue
                if state["filter_category"] != "All" and entry.get("category") != state["filter_category"]:
                    continue
                if q and q not in tx_cache["search_text"].get(id(entry), ""):
                    continue
                filtered.append(entry)

            filt_total = sum(float(x.get("price", 0.0)) for x in filtered)
            is_filtered = bool(q or state["filter_type"] != "All" or state["filter_necessity"] != "All" or state["filter_category"] != "All")
            count_txt_ctrl.value = (
                t("count_entries_filtered", shown=len(filtered), total=len(data_mgr.entries), cur=cur, amount=f"{filt_total:,.2f}")
                if is_filtered
                else t("count_entries_all", total=len(filtered), cur=cur, amount=f"{filt_total:,.2f}")
            )

            list_controls: List[ft.Control] = []

            # 1. Collapsible Extra Income Section
            if data_mgr.extra_incomes:
                xi_total = data_mgr.get_extra_income_total()
                xi_collapsed = data_mgr.extra_income_collapsed

                def _toggle_xi(_e):
                    data_mgr.set_extra_income_collapsed(not data_mgr.extra_income_collapsed)
                    _rebuild_tx_list(push=True)

                list_controls.append(
                    ft.Container(
                        bgcolor=p["badge_day_bg"],
                        border=ft.Border.all(1, p["success"]),
                        border_radius=10,
                        padding=ft.Padding.symmetric(horizontal=12, vertical=7),
                        ink=True,
                        on_click=_toggle_xi,
                        tooltip=t("tip_extra_inc_expand") if xi_collapsed else t("tip_extra_inc_minimize"),
                        content=ft.Row(
                            [
                                ft.Text(
                                    t("trans_sec_extra_income", count=len(data_mgr.extra_incomes)),
                                    size=fsc(12),
                                    weight=ft.FontWeight.BOLD,
                                    color=p["badge_day_fg"],
                                    expand=True,
                                ),
                                ft.Text(
                                    t("trans_sec_extra_income_meta", cur=cur, amount=f"{xi_total:,.2f}"),
                                    size=fsc(12),
                                    weight=ft.FontWeight.BOLD,
                                    color=p["success"],
                                ),
                                ft.Text(t("btn_expand_rec") if xi_collapsed else t("btn_minimize_rec"), size=fsc(11), color=p["badge_day_fg"]),
                            ],
                            spacing=8,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    )
                )
                if not xi_collapsed:
                    for xi in data_mgr.extra_incomes:
                        def _edit_xi(_e, item=xi):
                            if vm:
                                return
                            state["editing_extra_inc_id"] = item["id"]
                            state["xi_amount"] = f"{float(item['amount']):.2f}"
                            state["xi_tag"] = item.get("tag", INCOME_TAGS[0])
                            state["xi_date"] = item.get("date", date.today().isoformat())
                            state["xi_comment"] = item.get("comment", "")
                            render_active_tab(push=True)

                        def _del_xi(_e, item=xi):
                            if vm:
                                return
                            data_mgr.delete_extra_income(item["id"])
                            if state["editing_extra_inc_id"] == item["id"]:
                                state["editing_extra_inc_id"] = None
                            render_data_change()
                            show_toast(t("toast_extra_inc_deleted"), kind="info")

                        list_controls.append(
                            ft.Container(
                                bgcolor=p["surface"],
                                border=ft.Border.all(1, _with_alpha(p["success"], 0.45)),
                                border_radius=10,
                                padding=ft.Padding.symmetric(horizontal=12, vertical=7),
                                content=ft.Row(
                                    [
                                        make_pill(tr_income_tag(lang, xi.get("tag", "Side Income")), p["badge_day_bg"], p["badge_day_fg"]),
                                        ft.Text(xi.get("date", ""), size=fsc(11), color=p["muted"]),
                                        ft.Text(
                                            xi.get("comment", "") or tr_income_tag(lang, xi.get("tag", "Side Income")),
                                            size=fsc(12),
                                            color=p["text"],
                                            expand=True,
                                            max_lines=1,
                                            overflow=ft.TextOverflow.ELLIPSIS,
                                        ),
                                        ft.Text(f"+{fmt_money(float(xi['amount']))}", size=fsc(13), weight=ft.FontWeight.BOLD, color=p["success"]),
                                        ft.IconButton(icon=ft.Icons.EDIT_OUTLINED, icon_size=ic_sc(16), icon_color=p["muted"], disabled=vm, on_click=_edit_xi),
                                        ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_size=ic_sc(16), icon_color=p["danger"], disabled=vm, on_click=_del_xi),
                                    ],
                                    spacing=6,
                                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                ),
                            )
                        )

            # Split filtered into Recurring vs Other Expenses
            due_entries = sorted((e for e in filtered if e.get("todo_id") is not None), key=lambda e: str(e.get("date", "")))
            rec_entries = [e for e in filtered if e.get("recurring_id") is not None and e.get("todo_id") is None]
            other_entries = [e for e in filtered if e.get("recurring_id") is None]

            # 2. Collapsible Recurring Bills Section (grouped by custom Folders)
            if rec_entries:
                rec_collapsed = data_mgr.recurring_bills_collapsed
                paid_cnt = sum(1 for e in rec_entries if e.get("paid"))
                rec_sum = sum(float(e.get("price", 0.0)) for e in rec_entries)

                def _toggle_rec_sec(_e):
                    data_mgr.set_recurring_bills_collapsed(not data_mgr.recurring_bills_collapsed)
                    _rebuild_tx_list(push=True)

                list_controls.append(
                    ft.Container(
                        bgcolor=p["badge_rec_bg"],
                        border=ft.Border.all(1, p["rec_border"]),
                        border_radius=10,
                        padding=ft.Padding.symmetric(horizontal=12, vertical=7),
                        ink=True,
                        on_click=_toggle_rec_sec,
                        tooltip=t("tip_rec_expand") if rec_collapsed else t("tip_rec_minimize"),
                        content=ft.Row(
                            [
                                ft.Text(
                                    t("trans_sec_recurring", count=len(rec_entries)),
                                    size=fsc(12),
                                    weight=ft.FontWeight.BOLD,
                                    color=p["badge_rec_fg"],
                                    expand=True,
                                ),
                                ft.Text(
                                    t("trans_sec_recurring_meta", paid=paid_cnt, total=len(rec_entries), cur=cur, amount=f"{rec_sum:,.2f}"),
                                    size=fsc(11.5),
                                    weight=ft.FontWeight.W_600,
                                    color=p["badge_rec_fg"],
                                ),
                                ft.Text(t("btn_expand_rec") if rec_collapsed else t("btn_minimize_rec"), size=fsc(11), color=p["badge_rec_fg"]),
                            ],
                            spacing=8,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    )
                )
                if not rec_collapsed:
                    has_named_groups, buckets = data_mgr.bucket_recurring_items(rec_entries, is_entries=True)
                    iter_buckets = buckets if has_named_groups else [(UNGROUPED_REC_GROUP_KEY, "", rec_entries)]
                    for gk, g_name, g_items in iter_buckets:
                        if has_named_groups:
                            g_col = data_mgr.is_recurring_group_collapsed(gk)
                            g_sum = sum(float(x.get("price", 0.0)) for x in g_items)
                            g_paid = sum(1 for x in g_items if x.get("paid"))
                            g_title = (
                                t("trans_sec_rec_ungrouped", count=len(g_items))
                                if gk == UNGROUPED_REC_GROUP_KEY
                                else t("trans_sec_rec_group", name=g_name, count=len(g_items))
                            )

                            def _toggle_grp(_e, k=gk):
                                data_mgr.toggle_recurring_group_collapsed(k)
                                _rebuild_tx_list(push=True)

                            list_controls.append(
                                ft.Container(
                                    bgcolor=p["surface_alt"],
                                    border=ft.Border.all(1, p["border"]),
                                    border_radius=8,
                                    margin=ft.Margin(10, 2, 0, 0),
                                    padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                                    ink=True,
                                    on_click=_toggle_grp,
                                    tooltip=t("tip_rec_group_expand") if g_col else t("tip_rec_group_minimize"),
                                    content=ft.Row(
                                        [
                                            ft.Text("▸" if g_col else "▾", size=fsc(11), color=p["muted"]),
                                            ft.Text(g_title, size=fsc(11.5), weight=ft.FontWeight.W_600, color=p["text"], expand=True),
                                            ft.Text(f"{g_paid}/{len(g_items)} • {fmt_money(g_sum)}", size=fsc(11), color=p["muted"]),
                                        ],
                                        spacing=6,
                                    ),
                                )
                            )
                            if g_col:
                                continue
                        for r_item in g_items:
                            row_w = make_entry_row(r_item, is_rec=True)
                            if has_named_groups:
                                row_w.margin = ft.Margin(14, 0, 0, 0)
                            list_controls.append(row_w)

            # 2b. Upcoming Dues (payments owned by dated to-do tasks), kept apart from recurring bills
            if due_entries:
                due_collapsed = bool(state.get("due_sec_collapsed"))
                due_paid = sum(1 for e in due_entries if e.get("paid"))
                due_sum = sum(float(e.get("price", 0.0)) for e in due_entries)

                def _toggle_due_sec(_e):
                    state["due_sec_collapsed"] = not bool(state.get("due_sec_collapsed"))
                    _rebuild_tx_list(push=True)

                list_controls.append(
                    ft.Container(
                        bgcolor=p["badge_bill_bg"],
                        border=ft.Border.all(1, p["border"]),
                        border_radius=10,
                        padding=ft.Padding.symmetric(horizontal=12, vertical=7),
                        ink=True,
                        on_click=_toggle_due_sec,
                        tooltip=t("todo_tip_expand") if due_collapsed else t("todo_tip_minimize"),
                        content=ft.Row(
                            [
                                ft.Text(t("trans_sec_due", count=len(due_entries)), size=fsc(12), weight=ft.FontWeight.BOLD, color=p["badge_bill_fg"], expand=True),
                                ft.Text(
                                    t("trans_sec_due_meta", paid=due_paid, total=len(due_entries), cur=cur, amount=f"{due_sum:,.2f}"),
                                    size=fsc(11.5),
                                    weight=ft.FontWeight.W_600,
                                    color=p["badge_bill_fg"],
                                ),
                                ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED if due_collapsed else ft.Icons.KEYBOARD_ARROW_DOWN_ROUNDED, size=ic_sc(16), color=p["badge_bill_fg"]),
                            ],
                            spacing=8,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    )
                )
                if not due_collapsed:
                    for d_item in due_entries:
                        list_controls.append(make_entry_row(d_item, is_rec=True))

            # 3. Other Expenses Section (with pagination)
            if other_entries:
                list_controls.append(
                    ft.Container(
                        padding=ft.Padding(4, 6, 4, 2),
                        content=ft.Text(
                            t("trans_sec_other", count=len(other_entries)),
                            size=fsc(12),
                            weight=ft.FontWeight.BOLD,
                            color=p["muted"],
                        ),
                    )
                )
                limit = int(state["tx_visible_limit"])
                for o_item in other_entries[:limit]:
                    list_controls.append(make_entry_row(o_item, is_rec=False))
                rem_count = len(other_entries) - limit
                if rem_count > 0:
                    list_controls.append(
                        ft.Container(
                            alignment=ft.Alignment.CENTER,
                            padding=ft.Padding(0, 6, 0, 4),
                            content=ft.OutlinedButton(
                                content=ft.Text(t("btn_show_more", remaining=rem_count), size=fsc(12), color=p["primary"]),
                                on_click=lambda _e, nl=limit + TX_PAGE_SIZE: (state.__setitem__("tx_visible_limit", nl), _rebuild_tx_list(push=True)),
                            ),
                        )
                    )

            if not filtered and not data_mgr.extra_incomes:
                empty_msg = t("empty_trans_filtered") if is_filtered else t("empty_trans_none")
                list_controls.append(
                    ft.Container(
                        padding=36,
                        alignment=ft.Alignment.CENTER,
                        content=ft.Text(empty_msg, size=fsc(13), color=p["muted"], text_align=ft.TextAlign.CENTER),
                    )
                )

            tx_list_slot.content = ft.ListView(controls=list_controls, spacing=6, expand=True)
            if push:
                try:
                    count_txt_ctrl.update()
                    tx_list_slot.update()
                except Exception:
                    pass

        def on_search_change(e):
            state["search_query"] = e.control.value or ""
            state["tx_visible_limit"] = TX_PAGE_SIZE
            state["search_token"] += 1
            tok = state["search_token"]

            async def _debounced_search():
                await asyncio.sleep(0.14)
                if state["search_token"] != tok:
                    return
                _rebuild_tx_list(push=True)

            try:
                page.run_task(_debounced_search)
            except Exception:
                _rebuild_tx_list(push=True)

        search_tf = make_textfield(
            value=state["search_query"],
            hint_text=t("ph_search"),
            prefix_icon=ft.Icons.SEARCH_ROUNDED,
            expand=True,
            on_change=on_search_change,
        )
        state["search_field"] = search_tf

        type_seg_items: List[Tuple[str, ft.Container, ft.Text]] = []
        for key, lbl in [
            ("All", t("dlg_all_files").split()[0]),
            ("Everyday Expense", t("badge_everyday")),
            ("Monthly Bill", t("badge_bill")),
        ]:
            t_txt = ft.Text(
                lbl,
                size=fsc(11),
                weight=ft.FontWeight.BOLD if state["filter_type"] == key else ft.FontWeight.W_500,
                color=contrast_text_for_bg(p["primary"]) if state["filter_type"] == key else p["muted"],
            )
            t_box = ft.Container(
                content=t_txt,
                bgcolor=p["primary"] if state["filter_type"] == key else "transparent",
                border_radius=6,
                padding=ft.Padding.symmetric(horizontal=9, vertical=5),
                ink=True,
            )
            type_seg_items.append((key, t_box, t_txt))

        type_seg = ft.Container(
            bgcolor=p["seg_bg"],
            border=ft.Border.all(1, p["border"]),
            border_radius=9,
            padding=3,
            content=ft.Row([box for _, box, _ in type_seg_items], spacing=2, tight=True),
        )

        def _refresh_type_seg(push: bool = False):
            cur_ft = state["filter_type"]
            for key, t_box, t_txt in type_seg_items:
                act = cur_ft == key
                t_box.bgcolor = p["primary"] if act else "transparent"
                t_txt.color = contrast_text_for_bg(p["primary"]) if act else p["muted"]
                t_txt.weight = ft.FontWeight.BOLD if act else ft.FontWeight.W_500
            if push:
                try:
                    type_seg.update()
                except Exception:
                    pass

        def set_filter_type(val: str):
            if state["filter_type"] == val:
                return
            state["filter_type"] = val
            state["tx_visible_limit"] = TX_PAGE_SIZE
            _refresh_type_seg(push=True)
            _rebuild_tx_list(push=True)

        for key, t_box, _ in type_seg_items:
            t_box.on_click = lambda _e, k=key: set_filter_type(k)

        nec_filter_dd = make_dropdown(
            options=[
                ft.DropdownOption(key="All", text=f"{t('badge_need')} / {t('badge_want')}"),
                ft.DropdownOption(key="Essential", text=t("badge_need")),
                ft.DropdownOption(key="Unnecessary", text=t("badge_want")),
            ],
            value=state["filter_necessity"],
            width=sc(160),
            on_select=lambda e: (state.__setitem__("filter_necessity", e.control.value or "All"), state.__setitem__("tx_visible_limit", TX_PAGE_SIZE), _rebuild_tx_list(push=True)),
        )

        cat_filter_dd = make_dropdown(
            options=[ft.DropdownOption(key="All", text=t("all_categories"))]
            + [ft.DropdownOption(key=c, text=tr_category(lang, c)) for c in CATEGORIES],
            value=state["filter_category"],
            width=sc(188),
            on_select=lambda e: (state.__setitem__("filter_category", e.control.value or "All"), state.__setitem__("tx_visible_limit", TX_PAGE_SIZE), _rebuild_tx_list(push=True)),
        )

        sort_dd = make_dropdown(
            options=[ft.DropdownOption(key=so, text=tr_sort(lang, so)) for so in SORT_OPTIONS],
            value=state["sort_option"],
            width=sc(168),
            on_select=lambda e: (state.__setitem__("sort_option", e.control.value or "Newest Date"), _rebuild_tx_list(push=True)),
        )

        def reset_filters(_e=None):
            state["search_query"] = ""
            state["filter_type"] = "All"
            state["filter_necessity"] = "All"
            state["filter_category"] = "All"
            state["sort_option"] = "Newest Date"
            state["tx_visible_limit"] = TX_PAGE_SIZE
            state["search_token"] += 1
            search_tf.value = ""
            nec_filter_dd.value = "All"
            cat_filter_dd.value = "All"
            sort_dd.value = "Newest Date"
            _refresh_type_seg(push=False)
            _rebuild_tx_list(push=False)
            try:
                filter_card.update()
                tx_list_slot.update()
            except Exception:
                pass
            show_toast(t("toast_filters_cleared"), kind="info", duration_sec=1.8)

        filter_card = make_card(
            padding=10,
            content=ft.Column(
                [
                    ft.Row(
                        [
                            search_tf,
                            type_seg,
                            ft.OutlinedButton(
                                content=ft.Text(t("btn_reset_filters"), size=fsc(11), color=p["muted"]),
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8), padding=ft.Padding.symmetric(horizontal=10, vertical=7)),
                                on_click=reset_filters,
                            ),
                        ],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Row(
                        [
                            nec_filter_dd,
                            cat_filter_dd,
                            sort_dd,
                            ft.Container(expand=True),
                            count_txt_ctrl,
                        ],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                ],
                spacing=7,
                tight=True,
            ),
        )

        # Quick Extra Income Inline Bar
        xi_edit = state["editing_extra_inc_id"] is not None
        xi_amt_tf = make_textfield(
            value=state["xi_amount"],
            hint_text=t("extra_inc_ph_amount", cur=cur),
            width=sc(110),
            disabled=vm,
            on_change=lambda e: state.__setitem__("xi_amount", e.control.value or ""),
        )
        xi_tag_dd = make_dropdown(
            options=[ft.DropdownOption(key=tg, text=tr_income_tag(lang, tg)) for tg in INCOME_TAGS],
            value=state["xi_tag"] if state["xi_tag"] in INCOME_TAGS else INCOME_TAGS[0],
            width=sc(160),
            disabled=vm,
            on_select=lambda e: state.__setitem__("xi_tag", e.control.value or INCOME_TAGS[0]),
        )
        xi_date_h = make_date_field(
            value=state["xi_date"],
            width=sc(132),
            disabled=vm,
            on_change_cb=lambda v: state.__setitem__("xi_date", v or date.today().isoformat()),
        )
        xi_cmt_tf = make_textfield(
            value=state["xi_comment"],
            hint_text=t("extra_inc_ph_comment"),
            expand=True,
            disabled=vm,
            on_change=lambda e: state.__setitem__("xi_comment", e.control.value or ""),
        )

        def on_submit_extra_income(_e=None):
            if vm:
                return
            try:
                amt = round(float(str(state["xi_amount"]).replace(",", ".").strip()), 2)
                if amt <= 0:
                    raise ValueError
            except ValueError:
                show_alert(t("dlg_invalid_amount_title"), t("err_extra_inc_amount"))
                return
            d_str = state["xi_date"] or date.today().isoformat()
            tag = state["xi_tag"]
            cmt = (state["xi_comment"] or "").strip()
            if state["editing_extra_inc_id"] is not None:
                data_mgr.update_extra_income(state["editing_extra_inc_id"], amt, tag=tag, comment=cmt, entry_date=d_str)
                state["editing_extra_inc_id"] = None
                toast_msg = t("toast_extra_inc_updated", cur=cur, amount=f"{amt:,.2f}", tag=tr_income_tag(lang, tag))
            else:
                data_mgr.add_extra_income(amt, tag=tag, comment=cmt, entry_date=d_str)
                toast_msg = t("toast_extra_inc_added", cur=cur, amount=f"{amt:,.2f}", tag=tr_income_tag(lang, tag))
            state["xi_amount"] = ""
            state["xi_comment"] = ""
            state["xi_date"] = date.today().isoformat()
            render_data_change()
            show_toast(toast_msg, kind="ok")

        xi_amt_tf.on_submit = on_submit_extra_income
        xi_cmt_tf.on_submit = on_submit_extra_income

        xi_btns: List[ft.Control] = [
            ft.FilledButton(
                content=ft.Text(t("extra_inc_btn_save") if xi_edit else t("extra_inc_btn_add"), size=fsc(11.5), weight=ft.FontWeight.BOLD),
                bgcolor=p["success"],
                color="#FFFFFF",
                disabled=vm,
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8), padding=ft.Padding.symmetric(horizontal=12, vertical=8)),
                on_click=on_submit_extra_income,
            )
        ]
        if xi_edit:
            xi_btns.append(
                ft.IconButton(
                    icon=ft.Icons.CLOSE_ROUNDED,
                    icon_size=ic_sc(16),
                    icon_color=p["muted"],
                    tooltip=t("cal_cancel"),
                    on_click=lambda _e: (state.__setitem__("editing_extra_inc_id", None), state.__setitem__("xi_amount", ""), state.__setitem__("xi_comment", ""), render_active_tab(push=True)),
                )
            )

        extra_inc_bar = make_card(
            padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            bgcolor=p["surface_alt"],
            border_color=p["success"] if xi_edit else p["border"],
            content=ft.Row(
                [
                    ft.Text(t("extra_inc_bar_title"), size=fsc(11.5), weight=ft.FontWeight.BOLD, color=p["success"]),
                    xi_amt_tf,
                    xi_tag_dd,
                    xi_date_h.control,
                    xi_cmt_tf,
                    *xi_btns,
                ],
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

        # Populate initial grouped transactions list
        _rebuild_tx_list(push=False)

        tx_list_card = make_card(
            padding=10,
            expand=True,
            content=tx_list_slot,
        )

        right_col = ft.Column([filter_card, extra_inc_bar, tx_list_card], spacing=8, expand=True)
        tx_h_splitter = make_col_splitter(left_col, "tx_left_width", 344.0, 260.0, 620.0)
        return ft.Row([left_col, tx_h_splitter, right_col], spacing=0, expand=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH)

    # =========================================================================
    # TAB 2: RECURRING BILLS (2-Column Split)
    # =========================================================================

    def reset_rec_form():
        state["editing_rec_id"] = None
        state["rec_desc"] = ""
        state["rec_price"] = ""
        state["rec_cat"] = "Housing"
        state["rec_nec"] = "Essential"
        state["rec_group"] = ""
        state["rec_new_group"] = ""
        state["rec_start"] = date.today().isoformat()
        state["rec_end"] = ""
        state["rec_comment"] = ""

    def confirm_delete_recurring(bill: Dict[str, Any]):
        if data_mgr.view_mode:
            return
        p = pal()
        bid = bill["id"]
        desc = bill.get("description", "")
        price = float(bill.get("price", 0.0))
        in_month = data_mgr.has_recurring_entry_in_month(bid)
        rem_chk = ft.Checkbox(
            label=t("dlg_del_rec_month_msg", desc=desc, month=data_mgr.format_period(compact=True)),
            value=False,
            visible=in_month,
        )

        def _do_del(_e):
            page.pop_dialog()
            if state["editing_rec_id"] == bid:
                reset_rec_form()
            data_mgr.delete_recurring_bill(bid, remove_from_month=bool(rem_chk.value) if in_month else False)
            render_data_change()
            show_toast(t("toast_rec_deleted", desc=desc), kind="info")

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=p["surface"],
            title=ft.Text(t("dlg_del_rec_title"), size=fsc(15), weight=ft.FontWeight.BOLD, color=p["text"]),
            content=ft.Container(
                width=420,
                content=ft.Column(
                    [
                        ft.Text(t("dlg_del_rec_msg", desc=desc, cur=data_mgr.currency, price=f"{price:,.2f}"), size=fsc(13), color=p["text"]),
                        rem_chk,
                    ],
                    spacing=8,
                    tight=True,
                ),
            ),
            actions=[
                ft.TextButton(content=ft.Text(t("cal_cancel"), size=fsc(12)), on_click=lambda _e: page.pop_dialog()),
                ft.FilledButton(content=ft.Text("Delete", size=fsc(12)), bgcolor=p["danger"], color="#FFFFFF", on_click=_do_del),
            ],
        )
        page.show_dialog(dlg)

    def build_recurring_tab() -> ft.Control:
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency
        vm = data_mgr.view_mode
        is_edit = state["editing_rec_id"] is not None

        rec_desc_tf = make_textfield(
            value=state["rec_desc"],
            hint_text=t("ph_rec_desc"),
            disabled=vm,
            on_change=lambda e: state.__setitem__("rec_desc", e.control.value or ""),
        )
        rec_price_tf = make_textfield(
            value=state["rec_price"],
            hint_text=t("ph_rec_price", cur=cur),
            disabled=vm,
            expand=True,
            on_change=lambda e: state.__setitem__("rec_price", e.control.value or ""),
        )
        rec_cat_dd = make_dropdown(
            options=[ft.DropdownOption(key=c, text=tr_category(lang, c)) for c in CATEGORIES],
            value=state["rec_cat"] if state["rec_cat"] in CATEGORIES else CATEGORIES[0],
            disabled=vm,
            expand=True,
            on_select=lambda e: state.__setitem__("rec_cat", e.control.value or CATEGORIES[0]),
        )
        rec_nec_dd = make_dropdown(
            options=[ft.DropdownOption(key=n, text=tr_necessity(lang, n)) for n in NECESSITY_LEVELS],
            value=state["rec_nec"] if state["rec_nec"] in NECESSITY_LEVELS else "Essential",
            label=t("lbl_necessity"),
            disabled=vm,
            expand=True,
            on_select=lambda e: state.__setitem__("rec_nec", e.control.value or "Essential"),
        )
        grp_opts = [ft.DropdownOption(key="", text=t("rec_group_none"))] + [
            ft.DropdownOption(key=g, text=f"📁 {g}") for g in data_mgr.recurring_groups
        ]
        rec_grp_dd = make_dropdown(
            options=grp_opts,
            value=state["rec_group"] if state["rec_group"] in data_mgr.recurring_groups else "",
            label=t("lbl_rec_group"),
            disabled=vm,
            expand=True,
            on_select=lambda e: state.__setitem__("rec_group", e.control.value or ""),
        )
        rec_new_grp_tf = make_textfield(
            value=state["rec_new_group"],
            hint_text=t("rg_ph_new_inline"),
            disabled=vm,
            on_change=lambda e: state.__setitem__("rec_new_group", e.control.value or ""),
        )
        rec_start_h = make_date_field(
            label=t("lbl_start_date"),
            value=state["rec_start"],
            disabled=vm,
            expand=True,
            on_change_cb=lambda v: state.__setitem__("rec_start", v or date.today().isoformat()),
        )
        rec_end_h = make_date_field(
            label=t("lbl_end_date"),
            value=state["rec_end"],
            placeholder=t("ph_ongoing"),
            allow_clear=True,
            disabled=vm,
            expand=True,
            on_change_cb=lambda v: state.__setitem__("rec_end", v or ""),
        )
        rec_cmt_tf = make_textfield(
            value=state["rec_comment"],
            hint_text=t("ph_comment"),
            disabled=vm,
            on_change=lambda e: state.__setitem__("rec_comment", e.control.value or ""),
        )

        def on_submit_rec(_e=None):
            if vm:
                return
            desc = (state["rec_desc"] or "").strip()
            if not desc:
                show_alert(t("dlg_missing_bill_title"), t("dlg_missing_bill_msg"))
                return
            try:
                price = round(float(str(state["rec_price"]).replace(",", ".").strip()), 2)
                if price <= 0:
                    raise ValueError
            except ValueError:
                show_alert(t("dlg_invalid_amount_title"), t("dlg_invalid_amount_msg"))
                return
            sd = (state["rec_start"] or "").strip()
            ed = (state["rec_end"] or "").strip()
            if not validate_iso_date(sd):
                show_alert(t("dlg_invalid_date_title"), t("dlg_invalid_date_msg"))
                return
            if ed:
                if not validate_iso_date(ed):
                    show_alert(t("dlg_invalid_end_title"), t("dlg_invalid_end_msg"))
                    return
                if parse_iso_date(ed) < parse_iso_date(sd):  # type: ignore[operator]
                    show_alert(t("dlg_invalid_range_title"), t("dlg_invalid_range_msg"))
                    return

            grp = (state["rec_new_group"] or "").strip() or (state["rec_group"] or "").strip()
            if grp and grp not in data_mgr.recurring_groups:
                data_mgr.add_recurring_group(grp)

            bill_data = {
                "description": desc,
                "price": price,
                "category": state["rec_cat"],
                "necessity": state["rec_nec"],
                "group": grp,
                "start_date": sd,
                "end_date": ed,
                "comment": (state["rec_comment"] or "").strip(),
            }
            if state["editing_rec_id"] is not None:
                data_mgr.update_recurring_bill(state["editing_rec_id"], bill_data)
            else:
                data_mgr.add_recurring_bill(bill_data)
            reset_rec_form()
            render_data_change()
            show_toast(t("toast_rec_saved", desc=desc), kind="ok")

        def on_sync_rec(_e=None):
            if vm:
                return
            added = data_mgr.sync_recurring_bills_for_current_month(force_restore_dismissed=True)
            render_data_change()
            show_toast(t("toast_rec_synced", month=data_mgr.format_period(compact=True), added=added), kind="ok")

        form_items: List[ft.Control] = [
            ft.Text(
                t("rec_form_edit", desc=state["rec_desc"][:24]) if is_edit else t("rec_form_add"),
                size=fsc(13.5),
                weight=ft.FontWeight.BOLD,
                color=p["primary"] if is_edit else p["text"],
            ),
            ft.Text(t("rec_form_subtitle"), size=fsc(11), color=p["muted"]),
            rec_desc_tf,
            ft.Row([rec_price_tf, rec_cat_dd], spacing=8),
            ft.Row([rec_nec_dd, rec_grp_dd], spacing=8),
            rec_new_grp_tf,
            ft.Row([rec_start_h.control, rec_end_h.control], spacing=8),
            rec_cmt_tf,
            ft.FilledButton(
                content=ft.Text(t("btn_save_rec") if is_edit else t("btn_add_rec"), size=fsc(12.5), weight=ft.FontWeight.BOLD),
                bgcolor=p["success"] if is_edit else p["primary"],
                color="#FFFFFF" if is_edit else contrast_text_for_bg(p["primary"]),
                disabled=vm,
                width=float("inf"),
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=9), padding=ft.Padding.symmetric(vertical=10)),
                on_click=on_submit_rec,
            ),
            ft.OutlinedButton(
                content=ft.Text(t("btn_sync_rec"), size=fsc(11.5), color=p["primary"]),
                disabled=vm,
                width=float("inf"),
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=9), padding=ft.Padding.symmetric(vertical=9)),
                on_click=on_sync_rec,
            ),
        ]
        if is_edit:
            form_items.append(
                ft.TextButton(
                    content=ft.Text(t("btn_cancel_edit"), size=fsc(11.5), color=p["danger"]),
                    on_click=lambda _e: (reset_rec_form(), render_active_tab(push=True), show_toast(t("toast_rec_edit_cancelled"), kind="info")),
                )
            )

        left_col = ft.Container(
            width=sc(360),
            content=make_card(
                padding=14,
                border_color=p["primary"] if is_edit else p["border"],
                content=ft.Column(form_items, spacing=8, scroll=ft.ScrollMode.AUTO),
            ),
        )

        # --- RIGHT COLUMN: Folder-grouped Scheduled Recurring Bills ---
        active_total = sum(
            float(b.get("price", 0.0))
            for b in data_mgr.visible_recurring_bills
            if is_recurring_bill_active(
                b,
                data_mgr.active_display_month,
                period_start=data_mgr.period_start,
                period_end=data_mgr.period_end,
            )
        )
        rec_rows: List[ft.Control] = []
        if not data_mgr.visible_recurring_bills:
            rec_rows.append(
                ft.Container(
                    padding=40,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text(t("rec_empty"), size=fsc(13), color=p["muted"], text_align=ft.TextAlign.CENTER),
                )
            )
        else:
            has_groups, buckets = data_mgr.bucket_recurring_items(data_mgr.visible_recurring_bills, is_entries=False)
            iter_buckets = buckets if has_groups else [(UNGROUPED_REC_GROUP_KEY, "", data_mgr.visible_recurring_bills)]
            for gk, g_name, bills in iter_buckets:
                if has_groups:
                    g_sum = sum(float(b.get("price", 0.0)) for b in bills)
                    g_lbl = (
                        t("trans_sec_rec_ungrouped", count=len(bills))
                        if gk == UNGROUPED_REC_GROUP_KEY
                        else t("trans_sec_rec_group", name=g_name, count=len(bills))
                    )
                    rec_rows.append(
                        ft.Container(
                            bgcolor=p["surface_alt"],
                            border=ft.Border.all(1, p["border"]),
                            border_radius=8,
                            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                            content=ft.Row(
                                [
                                    ft.Text(g_lbl, size=fsc(12), weight=ft.FontWeight.BOLD, color=p["text"], expand=True),
                                    ft.Text(f"{fmt_money(g_sum)}{t('per_month_suffix')}", size=fsc(11.5), weight=ft.FontWeight.W_600, color=p["primary"]),
                                ]
                            ),
                        )
                    )
                for b in bills:
                    st_txt, st_kind = recurring_bill_status(
                        b,
                        data_mgr.active_display_month,
                        lang=lang,
                        period_start=data_mgr.period_start,
                        period_end=data_mgr.period_end,
                    )
                    st_bg = p["badge_day_bg"] if st_kind == "active" else (p["badge_want_bg"] if st_kind == "upcoming" else p["badge_need_bg"])
                    st_fg = p["badge_day_fg"] if st_kind == "active" else (p["badge_want_fg"] if st_kind == "upcoming" else p["badge_need_fg"])
                    cat = b.get("category", "Other")
                    cat_col = CATEGORY_COLORS.get(cat, "#64748B")
                    end_lbl = b.get("end_date") or t("rec_ongoing_word")

                    def _edit_bill(_e, item=b):
                        if vm:
                            return
                        state["editing_rec_id"] = item["id"]
                        state["rec_desc"] = str(item.get("description", ""))
                        state["rec_price"] = f"{float(item.get('price', 0.0)):.2f}"
                        state["rec_cat"] = str(item.get("category", "Housing"))
                        state["rec_nec"] = str(item.get("necessity", "Essential"))
                        state["rec_group"] = str(item.get("group", ""))
                        state["rec_new_group"] = ""
                        state["rec_start"] = str(item.get("start_date", date.today().isoformat()))
                        state["rec_end"] = str(item.get("end_date", ""))
                        state["rec_comment"] = str(item.get("comment", ""))
                        render_active_tab(push=True)

                    rec_rows.append(
                        ft.Container(
                            bgcolor=p["rec_bg"] if st_kind == "active" else p["surface"],
                            border=ft.Border.all(1, p["rec_border"] if st_kind == "active" else p["border"]),
                            border_radius=10,
                            padding=ft.Padding(12, 9, 8, 9),
                            content=ft.Row(
                                [
                                    ft.Container(
                                        width=sc(34),
                                        height=sc(34),
                                        border_radius=9,
                                        bgcolor=_with_alpha(cat_col, 0.16),
                                        alignment=ft.Alignment.CENTER,
                                        content=ft.Icon(CATEGORY_ICONS.get(cat, ft.Icons.REPEAT_ROUNDED), size=ic_sc(18), color=cat_col),
                                    ),
                                    ft.Column(
                                        [
                                            ft.Row(
                                                [
                                                    ft.Text(str(b.get("description", "")), size=fsc(13), weight=ft.FontWeight.BOLD, color=p["text"]),
                                                    make_pill(st_txt, st_bg, st_fg, font_size=10),
                                                    make_pill(tr_category(lang, cat), _with_alpha(cat_col, 0.14), cat_col, font_size=10),
                                                ],
                                                spacing=6,
                                                wrap=True,
                                            ),
                                            ft.Text(
                                                f"{b.get('start_date', '')} → {end_lbl}" + (f"  •  💬 {b.get('comment')}" if b.get("comment") else ""),
                                                size=fsc(11),
                                                color=p["muted"],
                                            ),
                                        ],
                                        spacing=3,
                                        expand=True,
                                    ),
                                    ft.Text(f"{fmt_money(float(b.get('price', 0.0)))}{t('per_month_suffix')}", size=fsc(13.5), weight=ft.FontWeight.BOLD, color=p["rec_accent"]),
                                    ft.IconButton(icon=ft.Icons.EDIT_OUTLINED, icon_size=ic_sc(16), icon_color=p["muted"], disabled=vm, on_click=_edit_bill),
                                    ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_size=ic_sc(16), icon_color=p["danger"], disabled=vm, on_click=lambda _e, item=b: confirm_delete_recurring(item)),
                                ],
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                        )
                    )

        right_card = make_card(
            padding=13,
            expand=True,
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Text(
                                t("rec_list_header", count=len(data_mgr.visible_recurring_bills)),
                                size=fsc(13.5),
                                weight=ft.FontWeight.BOLD,
                                color=p["text"],
                                expand=True,
                            ),
                            make_pill(
                                t("rec_active_total", month=data_mgr.format_period(compact=True), cur=cur, amount=f"{active_total:,.2f}"),
                                p["badge_rec_bg"],
                                p["badge_rec_fg"],
                                font_size=11,
                            ),
                            ft.OutlinedButton(
                                content=ft.Text(t("btn_manage_rec_groups"), size=fsc(11.5), color=p["text"]),
                                disabled=vm,
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8), padding=ft.Padding.symmetric(horizontal=10, vertical=7)),
                                on_click=lambda _e: open_recurring_groups_dialog(),
                            ),
                        ],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Divider(height=1, color=p["border"]),
                    ft.ListView(controls=rec_rows, spacing=7, expand=True),
                ],
                spacing=9,
                expand=True,
            ),
        )

        return ft.Row([left_col, right_card], spacing=10, expand=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH)

    # =========================================================================
    # TAB 3: IMPULSE CONTROL & WISHLIST (2-Column Split)
    # =========================================================================

    def build_impulse_tab(summary: Optional[Dict[str, Any]] = None) -> ft.Control:
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency
        vm = data_mgr.view_mode
        s = summary if summary is not None else data_mgr.compute_summary()

        # --- LEFT COLUMN: Want Cap + Mindful Toggle + Quick Want Presets + Temptation Adder ---
        cap_val = data_mgr.want_limit
        w_spent = s["wants_spent"]
        cap_tf = make_textfield(
            value=f"{cap_val:.2f}" if cap_val > 0 else "",
            hint_text=t("ph_cap"),
            disabled=vm,
            expand=True,
        )

        def on_set_cap(_e=None):
            if vm:
                return
            raw = (cap_tf.value or "").strip().replace(",", ".")
            if not raw or raw in ("0", "0.0", "0.00"):
                data_mgr.set_want_limit(0.0)
                render_data_change()
                show_toast(t("toast_cap_cleared"), kind="info")
                return
            try:
                v = round(float(raw), 2)
                if v < 0:
                    raise ValueError
            except ValueError:
                show_alert(t("dlg_invalid_limit_title"), t("dlg_invalid_limit_msg"))
                return
            data_mgr.set_want_limit(v)
            render_data_change()
            show_toast(t("toast_cap_set", cur=cur, amount=f"{v:,.2f}"), kind="ok")

        cap_tf.on_submit = on_set_cap

        if cap_val > 0:
            pct = (w_spent / cap_val) * 100.0
            bar_val = min(1.0, max(0.0, w_spent / cap_val))
            if w_spent > cap_val:
                cap_msg = t("cap_over_msg", cur=cur, over=f"{w_spent - cap_val:,.2f}", spent=f"{w_spent:,.2f}", cap=f"{cap_val:,.2f}")
                cap_col = p["danger"]
            else:
                cap_msg = t("cap_ok_msg", cur=cur, spent=f"{w_spent:,.2f}", cap=f"{cap_val:,.2f}", pct=f"{pct:.0f}", left=f"{cap_val - w_spent:,.2f}")
                cap_col = p["success"] if pct < 80 else p["warning"]
        else:
            bar_val = 0.0
            cap_col = p["muted"]
            cap_msg = t("cap_unset_msg", cur=cur, spent=f"{w_spent:,.2f}") if w_spent > 0 else t("cap_default_msg")

        def on_mindful_toggle(e):
            if vm:
                return
            data_mgr.set_mindful_check(bool(e.control.value))
            show_toast(t("toast_mindful_on") if data_mgr.mindful_check else t("toast_mindful_off"), kind="info")

        cap_card = make_card(
            padding=13,
            content=ft.Column(
                [
                    ft.Text(t("cap_header"), size=fsc(13), weight=ft.FontWeight.BOLD, color=p["text"]),
                    ft.Row(
                        [
                            cap_tf,
                            ft.FilledButton(
                                content=ft.Text(t("btn_set_cap"), size=fsc(11.5), weight=ft.FontWeight.BOLD),
                                bgcolor=p["primary"],
                                color=contrast_text_for_bg(p["primary"]),
                                disabled=vm,
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8), padding=ft.Padding.symmetric(horizontal=12, vertical=9)),
                                on_click=on_set_cap,
                            ),
                        ],
                        spacing=6,
                    ),
                    ft.ProgressBar(value=bar_val, color=cap_col, bgcolor=p["progress_track"], height=8, border_radius=4),
                    ft.Text(cap_msg, size=fsc(11.5), color=cap_col if cap_val > 0 else p["muted"]),
                    ft.Divider(height=1, color=p["border"]),
                    ft.Switch(
                        label=t("mindful_switch"),
                        value=data_mgr.mindful_check,
                        disabled=vm,
                        active_color=p["primary"],
                        label_text_style=ft.TextStyle(size=fsc(12), color=p["text"]),
                        on_change=on_mindful_toggle,
                    ),
                ],
                spacing=8,
                tight=True,
            ),
        )

        # Temptation Adder inputs (defined first so Quick Want Presets fill them in-place)
        w_desc_tf = make_textfield(
            value=state["wish_desc"],
            hint_text=t("ph_wish_desc"),
            disabled=vm,
            on_change=lambda e: state.__setitem__("wish_desc", e.control.value or ""),
        )
        w_price_tf = make_textfield(
            value=state["wish_price"],
            hint_text=t("ph_price", cur=cur),
            disabled=vm,
            expand=True,
            on_change=lambda e: state.__setitem__("wish_price", e.control.value or ""),
        )
        w_cat_dd = make_dropdown(
            options=[ft.DropdownOption(key=c, text=tr_category(lang, c)) for c in CATEGORIES],
            value=state["wish_cat"] if state["wish_cat"] in CATEGORIES else "Shopping",
            disabled=vm,
            expand=True,
            on_select=lambda e: state.__setitem__("wish_cat", e.control.value or "Shopping"),
        )
        w_cd_dd = make_dropdown(
            options=[ft.DropdownOption(key=str(hrs), text=tr_cooldown(lang, hrs)) for hrs in COOLDOWN_HOURS_ORDER],
            value=str(state["wish_cooldown"]),
            label=t("lbl_cooldown"),
            disabled=vm,
            on_select=lambda e: state.__setitem__("wish_cooldown", int(e.control.value or 48)),
        )

        # Quick Want Presets (in-place update, zero tab rebuild)
        want_presets = [pr for pr in data_mgr.presets if pr.get("necessity") == "Unnecessary"]
        wp_chips: List[ft.Control] = []
        for pr in want_presets[:8]:
            def _pick_wp(_e, item=pr):
                if vm:
                    return
                state["wish_desc"] = str(item.get("description", ""))
                pr_p = float(item.get("price", 0.0) or 0.0)
                state["wish_price"] = f"{pr_p:.2f}" if pr_p > 0 else ""
                state["wish_cat"] = str(item.get("category", "Shopping"))
                w_desc_tf.value = state["wish_desc"]
                w_price_tf.value = state["wish_price"]
                w_cat_dd.value = state["wish_cat"] if state["wish_cat"] in CATEGORIES else "Shopping"
                try:
                    adder_card.update()
                except Exception:
                    pass

            wp_chips.append(
                make_pill(
                    str(pr.get("label") or pr.get("description", "")),
                    p["chip_want_bg"],
                    p["chip_want_fg"],
                    border_color=p["chip_want_border"],
                    on_click=None if vm else _pick_wp,
                    font_size=10.5,
                )
            )

        def _validate_wish() -> Optional[Tuple[str, float]]:
            desc = (state["wish_desc"] or "").strip()
            if not desc:
                show_alert(t("dlg_missing_desc_title"), t("dlg_missing_desc_wish"))
                return None
            try:
                pr_v = round(float(str(state["wish_price"]).replace(",", ".").strip()), 2)
                if pr_v <= 0:
                    raise ValueError
            except ValueError:
                show_alert(t("dlg_invalid_price_title"), t("dlg_invalid_price_wish"))
                return None
            return desc, pr_v

        def on_put_wishlist(_e=None):
            if vm:
                return
            res = _validate_wish()
            if not res:
                return
            desc, pr_v = res
            hrs = int(state["wish_cooldown"])
            data_mgr.add_wishlist_item({"description": desc, "price": pr_v, "category": state["wish_cat"], "cooldown_hours": hrs})
            state["wish_desc"] = ""
            state["wish_price"] = ""
            render_data_change()
            show_toast(t("toast_wish_hours", desc=desc, hours=hrs), kind="info")

        def on_resist_now(_e=None):
            if vm:
                return
            res = _validate_wish()
            if not res:
                return
            desc, pr_v = res
            data_mgr.log_resisted_impulse(desc, pr_v, state["wish_cat"])
            state["wish_desc"] = ""
            state["wish_price"] = ""
            render_data_change()
            show_toast(t("toast_resisted_instant", cur=cur, price=f"{pr_v:,.2f}", desc=desc), kind="ok")

        adder_controls: List[ft.Control] = [
            ft.Text(t("wish_add_header"), size=fsc(13), weight=ft.FontWeight.BOLD, color=p["text"]),
        ]
        if wp_chips:
            adder_controls.append(ft.Row(wp_chips, spacing=5, run_spacing=5, wrap=True))
        adder_controls.extend([
            w_desc_tf,
            ft.Row([w_price_tf, w_cat_dd], spacing=8),
            w_cd_dd,
            ft.FilledButton(
                content=ft.Text(t("btn_put_wishlist"), size=fsc(12), weight=ft.FontWeight.BOLD),
                bgcolor=p["primary"],
                color=contrast_text_for_bg(p["primary"]),
                disabled=vm,
                width=float("inf"),
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=9), padding=ft.Padding.symmetric(vertical=9)),
                on_click=on_put_wishlist,
            ),
            ft.FilledButton(
                content=ft.Text(t("btn_resist_now"), size=fsc(12), weight=ft.FontWeight.BOLD),
                bgcolor=p["success"],
                color="#FFFFFF",
                disabled=vm,
                width=float("inf"),
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=9), padding=ft.Padding.symmetric(vertical=9)),
                on_click=on_resist_now,
            ),
        ])

        adder_card = make_card(padding=13, expand=True, content=ft.Column(adder_controls, spacing=8, scroll=ft.ScrollMode.AUTO))
        left_col = ft.Container(width=sc(380), content=ft.Column([cap_card, adder_card], spacing=10, expand=True))

        # --- RIGHT COLUMN: Top = Cooling-Off Wishlist | Bottom = Resisted History ---
        wish_total = sum(float(w.get("price", 0.0)) for w in data_mgr.wishlist)
        wish_rows: List[ft.Control] = []
        if not data_mgr.wishlist:
            wish_rows.append(
                ft.Container(
                    padding=26,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text(t("wish_empty"), size=fsc(12.5), color=p["muted"], text_align=ft.TextAlign.CENTER),
                )
            )
        else:
            for w_item in data_mgr.wishlist:
                w_price = float(w_item.get("price", 0.0))
                w_desc = str(w_item.get("description", ""))
                w_cat = str(w_item.get("category", "Other"))
                secs_left, cd_txt = format_cooldown_remaining(
                    str(w_item.get("created_at", "")),
                    int(w_item.get("cooldown_hours", 48)),
                    lang=lang,
                )
                is_done = secs_left <= 0
                hrs_note = ""
                if s["hourly_rate"] > 0:
                    w_hrs = w_price / s["hourly_rate"]
                    w_pct = (w_price / s["effective_income"]) * 100.0 if s["effective_income"] > 0 else 0.0
                    hrs_note = t("wish_work_hrs", hrs=f"{w_hrs:.1f}", pct=f"{w_pct:.1f}")

                def _on_w_resist(_e, it=w_item):
                    if vm:
                        return
                    data_mgr.delete_wishlist_item(it["id"])
                    data_mgr.log_resisted_impulse(it.get("description", ""), float(it.get("price", 0.0)), it.get("category", "Other"))
                    render_data_change()
                    show_toast(t("toast_resisted", desc=it.get("description", ""), cur=cur, price=f"{float(it.get('price', 0.0)):,.2f}"), kind="ok")

                def _on_w_buy(_e, it=w_item, done=is_done, status_s=cd_txt):
                    if vm:
                        return
                    it_desc = str(it.get("description", ""))
                    it_price = float(it.get("price", 0.0))

                    def _finalize_buy():
                        data_mgr.delete_wishlist_item(it["id"])
                        data_mgr.add_entry({
                            "description": it_desc,
                            "price": it_price,
                            "date": date.today().isoformat(),
                            "category": it.get("category", "Other"),
                            "type": "Everyday Expense",
                            "necessity": "Unnecessary",
                            "comment": "",
                        })
                        render_data_change()
                        show_toast(t("toast_entry_added", desc=it_desc, cur=cur, price=f"{it_price:,.2f}"), kind="info")

                    if not done:
                        dlg = ft.AlertDialog(
                            modal=True,
                            bgcolor=p["surface"],
                            title=ft.Text(t("dlg_cooldown_not_done_title"), size=fsc(15), weight=ft.FontWeight.BOLD, color=p["warning"]),
                            content=ft.Container(
                                width=420,
                                content=ft.Text(
                                    t("dlg_cooldown_not_done_msg", desc=it_desc, status=status_s, cur=cur, price=f"{it_price:,.2f}"),
                                    size=fsc(13),
                                    color=p["text"],
                                ),
                            ),
                            actions=[
                                ft.TextButton(content=ft.Text(t("cal_cancel"), size=fsc(12)), on_click=lambda _ev: page.pop_dialog()),
                                ft.FilledButton(
                                    content=ft.Text(t("btn_wish_buy"), size=fsc(12)),
                                    bgcolor=p["warning_btn"],
                                    color="#FFFFFF",
                                    on_click=lambda _ev: (page.pop_dialog(), run_daily_budget_check(it_desc, it_price, _finalize_buy)),
                                ),
                            ],
                        )
                        page.show_dialog(dlg)
                    else:
                        run_daily_budget_check(it_desc, it_price, _finalize_buy)

                def _on_w_del(_e, wid=w_item["id"]):
                    if vm:
                        return
                    data_mgr.delete_wishlist_item(wid)
                    render_data_change()

                wish_rows.append(
                    ft.Container(
                        bgcolor=p["surface_alt"],
                        border=ft.Border.all(1, p["success"] if is_done else p["border"]),
                        border_radius=10,
                        padding=ft.Padding(12, 8, 8, 8),
                        content=ft.Row(
                            [
                                ft.Column(
                                    [
                                        ft.Row(
                                            [
                                                ft.Text(w_desc, size=fsc(13), weight=ft.FontWeight.BOLD, color=p["text"]),
                                                make_pill(tr_category(lang, w_cat), p["badge_need_bg"], p["badge_need_fg"], font_size=10),
                                            ],
                                            spacing=6,
                                        ),
                                        ft.Row(
                                            [
                                                make_pill(cd_txt, p["badge_day_bg"] if is_done else p["badge_want_bg"], p["badge_day_fg"] if is_done else p["badge_want_fg"], font_size=10),
                                                ft.Text(hrs_note, size=fsc(10.5), color=p["muted"]) if hrs_note else ft.Container(),
                                            ],
                                            spacing=6,
                                        ),
                                    ],
                                    spacing=4,
                                    expand=True,
                                ),
                                ft.Text(fmt_money(w_price), size=fsc(13.5), weight=ft.FontWeight.BOLD, color=p["warning"]),
                                ft.FilledButton(
                                    content=ft.Text(t("btn_wish_resist"), size=fsc(11), weight=ft.FontWeight.BOLD),
                                    bgcolor=p["success"],
                                    color="#FFFFFF",
                                    disabled=vm,
                                    style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8), padding=ft.Padding.symmetric(horizontal=9, vertical=6)),
                                    on_click=_on_w_resist,
                                ),
                                ft.OutlinedButton(
                                    content=ft.Text(t("btn_wish_buy"), size=fsc(11), color=p["text"]),
                                    disabled=vm,
                                    style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8), padding=ft.Padding.symmetric(horizontal=9, vertical=6)),
                                    on_click=_on_w_buy,
                                ),
                                ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_size=ic_sc(16), icon_color=p["danger"], disabled=vm, on_click=_on_w_del),
                            ],
                            spacing=6,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    )
                )

        wishlist_card = make_card(
            padding=13,
            expand=3,
            content=ft.Column(
                [
                    ft.Text(
                        t("wish_list_header", count=len(data_mgr.wishlist), cur=cur, total=f"{wish_total:,.2f}"),
                        size=fsc(13),
                        weight=ft.FontWeight.BOLD,
                        color=p["text"],
                    ),
                    ft.Divider(height=1, color=p["border"]),
                    ft.ListView(controls=wish_rows, spacing=7, expand=True),
                ],
                spacing=8,
                expand=True,
            ),
        )

        res_rows: List[ft.Control] = []
        if not data_mgr.resisted:
            res_rows.append(
                ft.Container(
                    padding=20,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text(t("ins_resist_empty"), size=fsc(12), color=p["muted"]),
                )
            )
        else:
            for r_item in data_mgr.resisted:
                def _del_res(_e, rid=r_item["id"]):
                    if vm:
                        return
                    data_mgr.delete_resisted_item(rid)
                    render_data_change()

                res_rows.append(
                    ft.Container(
                        bgcolor=p["surface_alt"],
                        border=ft.Border.all(1, _with_alpha(p["success"], 0.4)),
                        border_radius=9,
                        padding=ft.Padding(10, 6, 6, 6),
                        content=ft.Row(
                            [
                                ft.Icon(ft.Icons.SHIELD_ROUNDED, size=ic_sc(16), color=p["success"]),
                                ft.Text(str(r_item.get("description", "")), size=fsc(12.5), weight=ft.FontWeight.W_600, color=p["text"], expand=True),
                                make_pill(tr_category(lang, r_item.get("category", "Other")), p["badge_need_bg"], p["badge_need_fg"], font_size=10),
                                ft.Text(str(r_item.get("date", "")), size=fsc(10.5), color=p["muted"]),
                                ft.Text(f"+{fmt_money(float(r_item.get('price', 0.0)))}", size=fsc(13), weight=ft.FontWeight.BOLD, color=p["success"]),
                                ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_size=ic_sc(15), icon_color=p["muted"], disabled=vm, on_click=_del_res),
                            ],
                            spacing=6,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    )
                )

        resisted_card = make_card(
            padding=13,
            expand=2,
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Text(f"🏆 {t('kpi_resisted_title')}", size=fsc(12.5), weight=ft.FontWeight.BOLD, color=p["text"], expand=True),
                            make_pill(f"+{fmt_money(s['total_resisted'])} ({len(data_mgr.resisted)})", p["badge_day_bg"], p["badge_day_fg"], font_size=11),
                        ]
                    ),
                    ft.Divider(height=1, color=p["border"]),
                    ft.ListView(controls=res_rows, spacing=6, expand=True),
                ],
                spacing=8,
                expand=True,
            ),
        )

        right_col = ft.Column([wishlist_card, resisted_card], spacing=10, expand=True)
        return ft.Row([left_col, right_col], spacing=10, expand=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH)

    # =========================================================================
    # TAB 4: SAVINGS (Top 4-Card KPI Strip + 2-Column Split + Canvas Charts)
    # =========================================================================

    def open_savings_withdraw_warning(amount: float, on_confirm: Callable[[], None]):
        p = pal()
        cur = data_mgr.currency
        bal = data_mgr.get_savings_balance()
        after = max(0.0, bal - amount)
        pct_drop = (amount / bal * 100.0) if bal > 0 else 100.0
        yrs = data_mgr.savings_proj_years
        apy = data_mgr.savings_apy
        future_val = amount * ((1.0 + apy / 100.0 / 12.0) ** (yrs * 12))

        def _confirm(_e):
            page.pop_dialog()
            on_confirm()

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=p["surface"],
            title=ft.Text(t("sav_withdraw_warn_title"), size=fsc(15), weight=ft.FontWeight.BOLD, color=p["danger"]),
            content=ft.Container(
                width=450,
                content=ft.Column(
                    [
                        make_pill(t("sav_withdraw_warn_badge"), p["toast_warn_bg"], p["danger"], font_size=10.5),
                        ft.Text(t("sav_withdraw_warn_prompt", cur=cur, amount=f"{amount:,.2f}"), size=fsc(13), weight=ft.FontWeight.W_600, color=p["text"]),
                        ft.Container(
                            bgcolor=p["surface_alt"],
                            border=ft.Border.all(1, p["border"]),
                            border_radius=10,
                            padding=10,
                            content=ft.Column(
                                [
                                    ft.Text(
                                        t("sav_withdraw_warn_balance", cur=cur, before=f"{bal:,.2f}", after=f"{after:,.2f}", pct=f"{pct_drop:.1f}"),
                                        size=fsc(12),
                                        weight=ft.FontWeight.W_600,
                                        color=p["danger"],
                                    ),
                                    ft.Text(
                                        t("sav_withdraw_warn_growth", apy=f"{apy:.1f}", years=yrs, cur=cur, amount=f"{amount:,.2f}", future=f"{future_val:,.2f}"),
                                        size=fsc(12),
                                        color=p["warning"],
                                    ),
                                ],
                                spacing=5,
                            ),
                        ),
                        ft.Text(t("sav_withdraw_warn_note"), size=fsc(11.5), color=p["muted"]),
                        ft.Text(t("sav_withdraw_warn_question"), size=fsc(12.5), weight=ft.FontWeight.W_600, color=p["text"]),
                    ],
                    spacing=9,
                    tight=True,
                ),
            ),
            actions=[
                ft.FilledButton(
                    content=ft.Text(t("sav_withdraw_cancel_btn"), size=fsc(12), weight=ft.FontWeight.BOLD),
                    bgcolor=p["success"],
                    color="#FFFFFF",
                    on_click=lambda _e: page.pop_dialog(),
                ),
                ft.OutlinedButton(
                    content=ft.Text(t("sav_withdraw_confirm_btn"), size=fsc(12), color=p["danger"]),
                    on_click=_confirm,
                ),
            ],
        )
        page.show_dialog(dlg)

    def build_savings_tab(summary: Optional[Dict[str, Any]] = None) -> ft.Control:
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency
        vm = data_mgr.view_mode
        s = summary if summary is not None else data_mgr.compute_summary()
        sav = s["savings_stats"]
        month_names = SHORT_MONTHS.get(lang, SHORT_MONTHS["en"])

        # Top 4-Card KPI Strip
        m_net = sav["this_month_net"]
        m_sign = "+" if m_net >= 0 else "-"
        best_lbl = fmt_money(sav["best_month"][1], 0) if sav["best_month"] else "—"
        runway_val = t("sav_kpi_runway_val", months=f"{sav['runway_months']:.1f}") if sav["runway_months"] is not None else "—"
        runway_sub = (
            t("sav_kpi_runway_sub", cur=cur, cost=f"{sav['essential_cost']:,.0f}")
            if sav["runway_months"] is not None
            else t("sav_kpi_runway_na")
        )

        def _mini_kpi(title: str, val: str, sub: str, accent: str) -> ft.Container:
            return make_card(
                padding=ft.Padding(12, 9, 12, 9),
                expand=True,
                content=ft.Column(
                    [
                        ft.Row([ft.Container(width=4, height=11, bgcolor=accent, border_radius=2), ft.Text(title, size=fsc(10), weight=ft.FontWeight.BOLD, color=p["muted"])], spacing=5),
                        ft.Text(val, size=fsc(19), weight=ft.FontWeight.BOLD, color=accent),
                        ft.Text(sub, size=fsc(10.5), color=p["muted"]),
                    ],
                    spacing=2,
                    tight=True,
                ),
            )

        kpi_strip = ft.Row(
            [
                _mini_kpi(
                    t("sav_kpi_total"),
                    fmt_money(sav["total_balance"]),
                    t("sav_kpi_total_sub", dep=sav["deposit_count"], wd=sav["withdraw_count"]),
                    "#14B8A6",
                ),
                _mini_kpi(
                    t("sav_kpi_month"),
                    f"{m_sign}{fmt_money(abs(m_net))}",
                    t("sav_kpi_month_sub", cur=cur, dep=f"{sav['this_month_deposits']:,.0f}", wd=f"{sav['this_month_withdrawals']:,.0f}"),
                    p["success"] if m_net >= 0 else p["danger"],
                ),
                _mini_kpi(
                    t("sav_kpi_avg"),
                    f"{fmt_money(sav['avg_monthly'], 0)}/mo",
                    t("sav_kpi_avg_sub", streak=sav["streak_months"], best=best_lbl) if sav["deposit_count"] > 0 else t("sav_kpi_avg_none"),
                    p["primary"],
                ),
                _mini_kpi(
                    t("sav_kpi_runway"),
                    runway_val,
                    runway_sub,
                    "#0EA5E9",
                ),
            ],
            spacing=8,
        )

        # --- LEFT COLUMN: Deposit/Withdraw Form + Goal + History ---
        is_wd = state["sav_mode"] == "withdraw"
        sav_amt_tf = make_textfield(
            value=state["sav_amount"],
            hint_text=t("sav_ph_amount"),
            label=t("sav_lbl_amount", cur=cur),
            disabled=vm,
            expand=True,
            on_change=lambda e: state.__setitem__("sav_amount", e.control.value or ""),
        )
        sav_bucket_dd = make_dropdown(
            options=[ft.DropdownOption(key=src, text=tr_savings_source(lang, src)) for src in SAVINGS_SOURCES],
            value=state["sav_bucket"] if state["sav_bucket"] in SAVINGS_SOURCES else SAVINGS_SOURCES[0],
            label=t("sav_lbl_bucket"),
            disabled=vm,
            expand=True,
            on_select=lambda e: state.__setitem__("sav_bucket", e.control.value or SAVINGS_SOURCES[0]),
        )
        sav_date_h = make_date_field(
            label=t("sav_lbl_date"),
            value=state["sav_date"],
            disabled=vm,
            expand=True,
            on_change_cb=lambda v: state.__setitem__("sav_date", v or date.today().isoformat()),
        )
        sav_note_tf = make_textfield(
            value=state["sav_note"],
            hint_text=t("sav_ph_note"),
            disabled=vm,
            on_change=lambda e: state.__setitem__("sav_note", e.control.value or ""),
        )

        def on_submit_savings(_e=None):
            if vm:
                return
            try:
                amt = round(float(str(state["sav_amount"]).replace(",", ".").strip()), 2)
                if amt <= 0:
                    raise ValueError
            except ValueError:
                show_alert(t("dlg_invalid_amount_title"), t("sav_err_invalid_amount"))
                return
            d_str = state["sav_date"] or date.today().isoformat()
            src = state["sav_bucket"]
            note = (state["sav_note"] or "").strip()

            def _commit_sav(entry_type: str):
                data_mgr.add_savings_entry(entry_type=entry_type, amount=amt, date_str=d_str, note=note, source=src)
                state["sav_amount"] = ""
                state["sav_note"] = ""
                new_tot = data_mgr.get_savings_balance()
                render_data_change()
                if entry_type == "withdraw":
                    show_toast(t("sav_toast_withdrawn", cur=cur, amount=f"{amt:,.2f}", total=f"{new_tot:,.2f}"), kind="warn")
                else:
                    show_toast(t("sav_toast_deposited", cur=cur, amount=f"{amt:,.2f}", total=f"{new_tot:,.2f}"), kind="ok")

            if state["sav_mode"] == "withdraw":
                bal = data_mgr.get_savings_balance()
                if amt > bal + 1e-6:
                    show_alert(t("sav_err_insufficient_title"), t("sav_err_insufficient_msg", cur=cur, amount=f"{amt:,.2f}", bal=f"{bal:,.2f}"))
                    return
                open_savings_withdraw_warning(amt, lambda: _commit_sav("withdraw"))
            else:
                _commit_sav("deposit")

        # In-place Deposit / Withdraw mode toggle & Quick Amount chips (zero chart rebuild)
        dep_txt = ft.Text(t("sav_btn_deposit"), size=fsc(11.5), weight=ft.FontWeight.BOLD, color="#FFFFFF" if not is_wd else p["muted"], text_align=ft.TextAlign.CENTER)
        dep_tab = ft.Container(
            content=dep_txt,
            bgcolor=p["success"] if not is_wd else p["seg_unselected"],
            border_radius=8,
            padding=ft.Padding.symmetric(vertical=7),
            expand=True,
            alignment=ft.Alignment.CENTER,
            ink=not vm,
        )
        wd_txt = ft.Text(t("sav_btn_withdraw"), size=fsc(11.5), weight=ft.FontWeight.BOLD, color="#FFFFFF" if is_wd else p["muted"], text_align=ft.TextAlign.CENTER)
        wd_tab = ft.Container(
            content=wd_txt,
            bgcolor=p["danger"] if is_wd else p["seg_unselected"],
            border_radius=8,
            padding=ft.Padding.symmetric(vertical=7),
            expand=True,
            alignment=ft.Alignment.CENTER,
            ink=not vm,
        )
        sav_submit_txt = ft.Text(t("sav_btn_withdraw") if is_wd else t("sav_btn_deposit"), size=fsc(12), weight=ft.FontWeight.BOLD)
        sav_submit_btn = ft.FilledButton(
            content=sav_submit_txt,
            bgcolor=p["danger"] if is_wd else p["success"],
            color="#FFFFFF",
            disabled=vm,
            width=float("inf"),
            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=9), padding=ft.Padding.symmetric(vertical=9)),
            on_click=on_submit_savings,
        )

        def _set_sav_mode(mode_v: str):
            if vm or state["sav_mode"] == mode_v:
                return
            state["sav_mode"] = mode_v
            wd_now = mode_v == "withdraw"
            dep_tab.bgcolor = p["success"] if not wd_now else p["seg_unselected"]
            dep_txt.color = "#FFFFFF" if not wd_now else p["muted"]
            wd_tab.bgcolor = p["danger"] if wd_now else p["seg_unselected"]
            wd_txt.color = "#FFFFFF" if wd_now else p["muted"]
            sav_submit_txt.value = t("sav_btn_withdraw") if wd_now else t("sav_btn_deposit")
            sav_submit_btn.bgcolor = p["danger"] if wd_now else p["success"]
            try:
                sav_form_card.update()
            except Exception:
                pass

        dep_tab.on_click = None if vm else (lambda _e: _set_sav_mode("deposit"))
        wd_tab.on_click = None if vm else (lambda _e: _set_sav_mode("withdraw"))

        def _set_quick_amt(a: int):
            if vm:
                return
            state["sav_amount"] = str(a)
            sav_amt_tf.value = str(a)
            try:
                sav_amt_tf.update()
            except Exception:
                pass

        quick_chips = [
            make_pill(
                f"+{cur}{q_amt}",
                p["surface_alt"],
                p["text"],
                border_color=p["border"],
                on_click=None if vm else (lambda _e, a=q_amt: _set_quick_amt(a)),
                font_size=10.5,
            )
            for q_amt in (25, 50, 100, 250, 500)
        ]

        sav_form_card = make_card(
            padding=12,
            content=ft.Column(
                [
                    ft.Row([dep_tab, wd_tab], spacing=6),
                    ft.Row([sav_amt_tf, sav_date_h.control], spacing=8),
                    ft.Row([ft.Text(t("sav_quick_lbl"), size=fsc(10.5), color=p["muted"]), *quick_chips], spacing=5, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    sav_bucket_dd,
                    sav_note_tf,
                    sav_submit_btn,
                ],
                spacing=7,
                tight=True,
            ),
        )

        # Savings Goal Card
        goal_tf = make_textfield(
            value=f"{sav['goal']:.0f}" if sav["goal"] > 0 else "",
            hint_text=t("sav_goal_ph"),
            disabled=vm,
            expand=True,
        )

        def on_set_goal(_e=None):
            if vm:
                return
            try:
                g = round(float((goal_tf.value or "0").replace(",", ".").strip()), 2)
                if g < 0:
                    raise ValueError
            except ValueError:
                show_alert(t("dlg_invalid_amount_title"), t("sav_err_invalid_goal"))
                return
            data_mgr.set_savings_goal(g)
            render_data_change()
            show_toast(t("sav_toast_goal_set", cur=cur, goal=f"{g:,.0f}") if g > 0 else t("sav_toast_goal_cleared"), kind="ok")

        def on_clear_goal(_e=None):
            if vm:
                return
            data_mgr.set_savings_goal(0.0)
            render_data_change()
            show_toast(t("sav_toast_goal_cleared"), kind="info")

        if sav["goal"] > 0:
            if sav["total_balance"] >= sav["goal"]:
                g_txt = t("sav_goal_reached", cur=cur, total=f"{sav['total_balance']:,.0f}", goal=f"{sav['goal']:,.0f}")
                g_col = p["success"]
            elif sav["goal_eta_months"] is not None:
                g_txt = t("sav_goal_eta", pct=f"{sav['goal_pct']:.0f}", cur=cur, goal=f"{sav['goal']:,.0f}", months=sav["goal_eta_months"])
                g_col = p["primary"]
            else:
                g_txt = t("sav_goal_progress_no_eta", pct=f"{sav['goal_pct']:.0f}", cur=cur, goal=f"{sav['goal']:,.0f}", left=f"{max(0.0, sav['goal'] - sav['total_balance']):,.0f}")
                g_col = p["primary"]
        else:
            g_txt = t("sav_goal_unset")
            g_col = p["muted"]

        goal_card = make_card(
            padding=12,
            content=ft.Column(
                [
                    ft.Text(t("sav_goal_title"), size=fsc(12.5), weight=ft.FontWeight.BOLD, color=p["text"]),
                    ft.ProgressBar(value=sav["goal_pct"] / 100.0 if sav["goal"] > 0 else 0.0, color=g_col, bgcolor=p["progress_track"], height=7, border_radius=4),
                    ft.Text(g_txt, size=fsc(11), color=g_col),
                    ft.Row(
                        [
                            goal_tf,
                            ft.FilledButton(
                                content=ft.Text(t("sav_goal_set_btn"), size=fsc(11), weight=ft.FontWeight.BOLD),
                                bgcolor=p["primary"],
                                color=contrast_text_for_bg(p["primary"]),
                                disabled=vm,
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8), padding=ft.Padding.symmetric(horizontal=10, vertical=8)),
                                on_click=on_set_goal,
                            ),
                            ft.OutlinedButton(
                                content=ft.Text(t("sav_goal_clear_btn"), size=fsc(11), color=p["muted"]),
                                disabled=vm or sav["goal"] <= 0,
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8), padding=ft.Padding.symmetric(horizontal=8, vertical=8)),
                                on_click=on_clear_goal,
                            ),
                        ],
                        spacing=5,
                    ),
                ],
                spacing=6,
                tight=True,
            ),
        )

        # Savings History Card
        hist_rows: List[ft.Control] = []
        if not data_mgr.savings_entries:
            hist_rows.append(ft.Text(t("sav_history_empty"), size=fsc(12), color=p["muted"], text_align=ft.TextAlign.CENTER))
        else:
            for item in data_mgr.savings_entries:
                is_w = item.get("type") == "withdraw"
                amt_v = float(item.get("amount", 0.0))

                def _del_sav(_e, it=item):
                    if vm:
                        return
                    data_mgr.delete_savings_entry(it["id"])
                    render_data_change()
                    show_toast(t("sav_toast_deleted", cur=cur, amount=f"{float(it.get('amount', 0.0)):,.2f}"), kind="info")

                hist_rows.append(
                    ft.Container(
                        bgcolor=p["surface_alt"],
                        border=ft.Border.all(1, p["border"]),
                        border_radius=9,
                        padding=ft.Padding(9, 6, 4, 6),
                        content=ft.Row(
                            [
                                ft.Icon(ft.Icons.ARROW_UPWARD_ROUNDED if not is_w else ft.Icons.ARROW_DOWNWARD_ROUNDED, size=ic_sc(15), color=p["success"] if not is_w else p["danger"]),
                                ft.Column(
                                    [
                                        ft.Text(tr_savings_source(lang, item.get("source", "General")), size=fsc(11.5), weight=ft.FontWeight.W_600, color=p["text"]),
                                        ft.Text(
                                            f"{item.get('date', '')}" + (f" • {item.get('note')}" if item.get("note") else ""),
                                            size=fsc(10),
                                            color=p["muted"],
                                            max_lines=1,
                                            overflow=ft.TextOverflow.ELLIPSIS,
                                        ),
                                    ],
                                    spacing=1,
                                    expand=True,
                                ),
                                ft.Text(
                                    f"{'-' if is_w else '+'}{fmt_money(amt_v)}",
                                    size=fsc(12.5),
                                    weight=ft.FontWeight.BOLD,
                                    color=p["danger"] if is_w else p["success"],
                                ),
                                ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_size=ic_sc(15), icon_color=p["muted"], disabled=vm, on_click=_del_sav),
                            ],
                            spacing=5,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    )
                )

        hist_card = make_card(
            padding=12,
            expand=True,
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Text(t("sav_history_title"), size=fsc(12.5), weight=ft.FontWeight.BOLD, color=p["text"], expand=True),
                            ft.Text(t("sav_history_count", count=len(data_mgr.savings_entries)), size=fsc(11), color=p["muted"]),
                        ]
                    ),
                    ft.ListView(controls=hist_rows, spacing=5, expand=True),
                ],
                spacing=6,
                expand=True,
            ),
        )

        left_col = ft.Container(width=sc(390), content=ft.Column([sav_form_card, goal_card, hist_card], spacing=9, expand=True))

        # --- RIGHT COLUMN: Interactive Growth Simulator (isolated updates) + Monthly Bar Chart ---
        monthly_base_init = sav["avg_monthly"] if state["sav_custom_monthly"] is None else float(state["sav_custom_monthly"])

        m_tf = make_textfield(
            value=f"{monthly_base_init:.0f}",
            label=t("sav_proj_monthly", cur=cur),
            width=sc(132),
        )
        ex_tf = make_textfield(
            value=f"{data_mgr.savings_proj_extra:.0f}",
            label=t("sav_proj_boost", cur=cur),
            width=sc(160),
        )
        apy_tf = make_textfield(
            value=f"{data_mgr.savings_apy:.1f}",
            label=t("sav_proj_apy"),
            width=sc(166),
        )

        sim_title_txt = ft.Text("", size=fsc(13.5), weight=ft.FontWeight.BOLD, color=p["text"])
        sim_result_slot = ft.Container()

        horizon_items: List[Tuple[int, ft.Container, ft.Text]] = []
        for yr in SAVINGS_HORIZONS:
            h_txt = ft.Text(
                t("sav_proj_yr_short", y=yr),
                size=fsc(11.5),
                weight=ft.FontWeight.BOLD,
                color=contrast_text_for_bg(p["primary"]) if data_mgr.savings_proj_years == yr else p["muted"],
            )
            h_box = ft.Container(
                content=h_txt,
                bgcolor=p["primary"] if data_mgr.savings_proj_years == yr else p["seg_unselected"],
                border_radius=7,
                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                ink=True,
            )
            horizon_items.append((yr, h_box, h_txt))

        horizon_row = ft.Row([box for _, box, _ in horizon_items], spacing=4, tight=True)

        def _refresh_sim_visuals(push: bool = False):
            mb = sav["avg_monthly"] if state["sav_custom_monthly"] is None else float(state["sav_custom_monthly"])
            proj = project_savings_growth(
                current_balance=sav["total_balance"],
                monthly_contrib=mb,
                extra_monthly=data_mgr.savings_proj_extra,
                annual_rate_pct=data_mgr.savings_apy,
                years=data_mgr.savings_proj_years,
            )
            sim_title_txt.value = t("sav_chart_growth_title", years=proj["years"], apy=f"{proj['apy']:.1f}")
            for yr_k, h_box, h_txt in horizon_items:
                act = data_mgr.savings_proj_years == yr_k
                h_box.bgcolor = p["primary"] if act else p["seg_unselected"]
                h_txt.color = contrast_text_for_bg(p["primary"]) if act else p["muted"]

            has_proj = proj["boost_end"] > 0 or proj["same_end"] > 0
            growth_chart = (
                build_savings_growth_chart(
                    proj,
                    sav["goal"],
                    t("sav_chart_growth_goal", cur=cur, goal=f"{sav['goal']:,.0f}"),
                    p,
                    scale=data_mgr.ui_scale,
                    cur=cur,
                    height=sc(215),
                )
                if has_proj
                else ft.Container(
                    height=sc(120),
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text(t("sav_chart_growth_empty"), size=fsc(12), color=p["muted"]),
                )
            )
            m_same_str = f"{proj['monthly_same']:,.0f}"
            m_boost_str = f"{proj['monthly_boost']:,.0f}"
            legend_row = ft.Row(
                [
                    make_pill(f"● {t('sav_chart_growth_same', cur=cur, m=m_same_str)}: {fmt_money(proj['same_end'], 0)}", p["chip_need_bg"], p["primary"], font_size=10.5),
                    make_pill(f"● {t('sav_chart_growth_boost', cur=cur, m=m_boost_str)}: {fmt_money(proj['boost_end'], 0)}", p["badge_day_bg"], p["success"], font_size=10.5),
                    make_pill(t("sav_proj_summary_gain", cur=cur, diff=f"{proj['extra_gain']:,.0f}"), p["badge_want_bg"], p["badge_want_fg"], font_size=10.5),
                    make_pill(t("sav_proj_summary_interest", cur=cur, interest=f"{proj['boost_interest']:,.0f}"), p["surface_alt"], p["muted"], font_size=10.5),
                ],
                spacing=6,
                wrap=True,
            )
            sim_result_slot.content = ft.Column([legend_row, growth_chart], spacing=8, tight=True)
            if push:
                try:
                    sim_title_txt.update()
                    horizon_row.update()
                    sim_result_slot.update()
                except Exception:
                    pass

        def _apply_proj(_e=None):
            try:
                mv = max(0.0, round(float((m_tf.value or "0").replace(",", ".").strip()), 2))
                state["sav_custom_monthly"] = mv
            except ValueError:
                pass
            try:
                ev = max(0.0, round(float((ex_tf.value or "0").replace(",", ".").strip()), 2))
            except ValueError:
                ev = data_mgr.savings_proj_extra
            try:
                av = max(0.0, min(50.0, round(float((apy_tf.value or "0").replace(",", ".").strip()), 2)))
            except ValueError:
                av = data_mgr.savings_apy
            data_mgr.set_savings_projection_prefs(apy=av, extra=ev)
            _refresh_sim_visuals(push=True)

        def _set_horizon(y: int):
            if data_mgr.savings_proj_years == y:
                return
            data_mgr.set_savings_projection_prefs(years=y)
            _refresh_sim_visuals(push=True)

        def _set_auto_monthly(_e=None):
            state["sav_custom_monthly"] = None
            m_tf.value = f"{sav['avg_monthly']:.0f}"
            try:
                m_tf.update()
            except Exception:
                pass
            _refresh_sim_visuals(push=True)

        m_tf.on_submit = _apply_proj
        ex_tf.on_submit = _apply_proj
        apy_tf.on_submit = _apply_proj
        for yr_k, h_box, _ in horizon_items:
            h_box.on_click = lambda _e, y=yr_k: _set_horizon(y)

        sim_controls = ft.Row(
            [
                horizon_row,
                m_tf,
                ft.TextButton(
                    content=ft.Text(t("sav_proj_auto_btn"), size=fsc(11), color=p["primary"]),
                    on_click=_set_auto_monthly,
                ),
                ex_tf,
                apy_tf,
                ft.FilledButton(
                    content=ft.Text("↻", size=fsc(13), weight=ft.FontWeight.BOLD),
                    bgcolor=p["primary"],
                    color=contrast_text_for_bg(p["primary"]),
                    style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8), padding=ft.Padding.symmetric(horizontal=10, vertical=8)),
                    on_click=_apply_proj,
                ),
            ],
            spacing=6,
            wrap=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        # Populate initial growth simulator visuals
        _refresh_sim_visuals(push=False)

        # Chart 1: Monthly Net Contributions
        has_monthly_activity = any(net != 0 for _, net, _, _ in sav["monthly_series"])
        monthly_chart = (
            build_savings_monthly_chart(
                sav["monthly_series"],
                sav["avg_monthly"],
                t("sav_chart_monthly_avg", cur=cur, avg=f"{sav['avg_monthly']:,.0f}"),
                month_names,
                p,
                scale=data_mgr.ui_scale,
                cur=cur,
                height=sc(185),
            )
            if has_monthly_activity
            else ft.Container(
                height=sc(110),
                alignment=ft.Alignment.CENTER,
                content=ft.Text(t("sav_chart_monthly_empty"), size=fsc(12), color=p["muted"]),
            )
        )

        right_col = ft.Column(
            [
                make_card(
                    padding=13,
                    content=ft.Column(
                        [
                            sim_title_txt,
                            sim_controls,
                            sim_result_slot,
                        ],
                        spacing=8,
                        tight=True,
                    ),
                ),
                make_card(
                    padding=13,
                    content=ft.Column(
                        [
                            ft.Text(t("sav_chart_monthly_title"), size=fsc(13), weight=ft.FontWeight.BOLD, color=p["text"]),
                            monthly_chart,
                        ],
                        spacing=6,
                        tight=True,
                    ),
                ),
            ],
            spacing=10,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

        return ft.Column(
            [
                kpi_strip,
                ft.Row([left_col, right_col], spacing=10, expand=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH),
            ],
            spacing=10,
            expand=True,
        )

    # =========================================================================
    # TAB 5: ANALYTICS & VISUALS (Scope Toggle + Canvas Charts + 6 Insights)
    # =========================================================================

    def build_analytics_tab(summary: Optional[Dict[str, Any]] = None) -> ft.Control:
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency
        scope = state["analytics_scope"]
        month_names = SHORT_MONTHS.get(lang, SHORT_MONTHS["en"])

        def _set_scope(sc_val: str):
            if state["analytics_scope"] == sc_val:
                return
            state["analytics_scope"] = sc_val
            if sc_val == "year" and state["analytics_year"] is None:
                state["analytics_year"] = int(data_mgr.period_start.year)
            render_active_tab(push=True)

        scope_bar_items: List[ft.Control] = [
            ft.Container(
                bgcolor=p["seg_bg"],
                border=ft.Border.all(1, p["border"]),
                border_radius=10,
                padding=3,
                content=ft.Row(
                    [
                        ft.Container(
                            content=ft.Text(
                                t("ana_scope_month"),
                                size=fsc(12),
                                weight=ft.FontWeight.BOLD if scope == "month" else ft.FontWeight.W_500,
                                color=contrast_text_for_bg(p["primary"]) if scope == "month" else p["muted"],
                            ),
                            bgcolor=p["primary"] if scope == "month" else "transparent",
                            border_radius=7,
                            padding=ft.Padding.symmetric(horizontal=14, vertical=6),
                            ink=True,
                            on_click=lambda _e: _set_scope("month"),
                        ),
                        ft.Container(
                            content=ft.Text(
                                t("ana_scope_year"),
                                size=fsc(12),
                                weight=ft.FontWeight.BOLD if scope == "year" else ft.FontWeight.W_500,
                                color=contrast_text_for_bg(p["primary"]) if scope == "year" else p["muted"],
                            ),
                            bgcolor=p["primary"] if scope == "year" else "transparent",
                            border_radius=7,
                            padding=ft.Padding.symmetric(horizontal=14, vertical=6),
                            ink=True,
                            on_click=lambda _e: _set_scope("year"),
                        ),
                    ],
                    spacing=3,
                    tight=True,
                ),
            )
        ]

        def _insight_card(title: str, value: str, accent: str) -> ft.Container:
            return make_card(
                padding=11,
                bgcolor=p["surface_alt"],
                content=ft.Column(
                    [
                        ft.Row([ft.Container(width=4, height=11, bgcolor=accent, border_radius=2), ft.Text(title, size=fsc(11), weight=ft.FontWeight.BOLD, color=p["muted"], expand=True)], spacing=6),
                        ft.Text(value, size=fsc(12.5), weight=ft.FontWeight.W_600, color=accent),
                    ],
                    spacing=4,
                    tight=True,
                ),
            )

        def _cat_breakdown_rows(cat_totals: Dict[str, float], total_spent: float, per_mo_denom: Optional[int] = None) -> List[ft.Control]:
            sorted_cats = sorted(cat_totals.items(), key=lambda kv: kv[1], reverse=True)
            rows: List[ft.Control] = []
            for cat, amt in sorted_cats:
                pct = (amt / total_spent * 100.0) if total_spent > 0 else 0.0
                cc = CATEGORY_COLORS.get(cat, "#64748B")
                extra = f" • {fmt_money(amt / per_mo_denom, 0)}/mo" if per_mo_denom else ""
                rows.append(
                    ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Container(width=9, height=9, border_radius=3, bgcolor=cc),
                                    ft.Text(tr_category(lang, cat), size=fsc(12), weight=ft.FontWeight.W_600, color=p["text"], expand=True),
                                    ft.Text(f"{fmt_money(amt)} ({pct:.0f}%){extra}", size=fsc(11.5), weight=ft.FontWeight.BOLD, color=p["text"]),
                                ],
                                spacing=6,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                            ft.ProgressBar(value=pct / 100.0, color=cc, bgcolor=p["progress_track"], height=6, border_radius=3),
                        ],
                        spacing=3,
                        tight=True,
                    )
                )
            return rows

        top_extra: List[ft.Control] = []

        if scope == "month":
            s = summary if summary is not None else data_mgr.compute_summary()
            cat_totals = s["category_totals"]
            tot_spent = s["total_spent"]

            # Chart 1: Spending by Category (Donut + Bars)
            if cat_totals and tot_spent > 0:
                donut_items = [
                    (cat, amt, CATEGORY_COLORS.get(cat, "#64748B"))
                    for cat, amt in sorted(cat_totals.items(), key=lambda kv: kv[1], reverse=True)
                ]
                cat_body: ft.Control = ft.Row(
                    [
                        build_donut_chart(donut_items, fmt_money(tot_spent, 0), t("chart_total_spent"), p, scale=data_mgr.ui_scale),
                        ft.Column(_cat_breakdown_rows(cat_totals, tot_spent), spacing=7, expand=True),
                    ],
                    spacing=16,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )
            else:
                cat_body = ft.Container(height=90, alignment=ft.Alignment.CENTER, content=ft.Text(t("chart_no_data"), size=fsc(12.5), color=p["muted"]))

            cat_card = make_card(
                padding=14,
                content=ft.Column(
                    [ft.Text(t("chart_cat_title", month=s["period_label"]), size=fsc(13.5), weight=ft.FontWeight.BOLD, color=p["text"]), cat_body],
                    spacing=10,
                ),
            )

            # Chart 2: Need vs Want vs Resisted
            ref = (s["want_limit"], t("chart_want_cap", cur=cur, cap=f"{s['want_limit']:,.0f}"), p["danger"]) if s["want_limit"] > 0 else None
            nwr_card = make_card(
                padding=14,
                content=ft.Column(
                    [
                        ft.Text(t("chart_nwr_title"), size=fsc(13.5), weight=ft.FontWeight.BOLD, color=p["text"]),
                        build_vertical_bar_chart(
                            [
                                (t("chart_lbl_essential"), s["needs_spent"], "#6366F1"),
                                (t("chart_lbl_unnecessary"), s["wants_spent"], "#F59E0B"),
                                (t("chart_lbl_resisted"), s["total_resisted"], "#10B981"),
                            ],
                            p,
                            scale=data_mgr.ui_scale,
                            cur=cur,
                            ref_line=ref,
                            height=sc(195),
                        ),
                    ],
                    spacing=6,
                ),
            )

            # Chart 3: Monthly Cashflow Overview
            cf_card = make_card(
                padding=14,
                content=ft.Column(
                    [
                        ft.Text(t("chart_cf_title"), size=fsc(13.5), weight=ft.FontWeight.BOLD, color=p["text"]),
                        build_vertical_bar_chart(
                            [
                                (t("chart_cf_salary"), s["effective_income"], "#10B981"),
                                (t("chart_cf_bills"), s["bills_total"], "#0EA5E9"),
                                (t("chart_cf_day_need"), s["everyday_essential"], "#6366F1"),
                                (t("chart_cf_day_want"), s["everyday_want"], "#F59E0B"),
                                (t("chart_cf_savings"), s["net_savings"], "#14B8A6"),
                            ],
                            p,
                            scale=data_mgr.ui_scale,
                            cur=cur,
                            height=sc(195),
                        ),
                    ],
                    spacing=6,
                ),
            )

            charts_col = ft.Column([cat_card, nwr_card, cf_card], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True)

            # 6 Monthly Smart Insights
            daily = s["daily_stats"]
            if s["effective_income"] <= 0:
                ins1 = (t("ins_daily_unset"), p["muted"])
            elif daily["remaining"] < 0:
                ins1 = (t("ins_daily_over", cur=cur, over=f"{abs(daily['remaining']):,.2f}"), p["danger"])
            else:
                ins1 = (t("ins_daily_ok", cur=cur, daily=f"{daily['daily_budget']:,.2f}", days=daily["days_left"]), p["success"])

            if cat_totals and tot_spent > 0:
                tc, ta = max(cat_totals.items(), key=lambda kv: kv[1])
                ins2 = (f"{tr_category(lang, tc)}: {fmt_money(ta)} ({ta / tot_spent * 100:.0f}%)", p["primary"])
            else:
                ins2 = (t("ins_no_expenses"), p["muted"])

            if tot_spent > 0:
                ep = s["needs_spent"] / tot_spent * 100.0
                wp = s["wants_spent"] / tot_spent * 100.0
                ins3 = (t("ins_ratio_val", ess=f"{ep:.0f}", want=f"{wp:.0f}"), p["success"] if wp <= 25 else p["warning"])
            else:
                ins3 = (t("ins_no_expenses"), p["muted"])

            if s["want_by_category"] and s["wants_spent"] > 0:
                wc, wa = max(s["want_by_category"].items(), key=lambda kv: kv[1])
                ins4 = (t("ins_top_want_val", cat=tr_category(lang, wc), cur=cur, amount=f"{wa:,.2f}", pct=f"{wa / s['wants_spent'] * 100:.0f}"), p["warning"])
            else:
                ins4 = (t("ins_zero_want"), p["success"])

            if s["entries_count"] > 0:
                ins5 = (t("ins_avg_val", cur=cur, avg=f"{tot_spent / s['entries_count']:,.2f}", count=s["entries_count"]), p["primary"])
            else:
                ins5 = (t("ins_no_expenses"), p["muted"])

            denom_res = s["wants_spent"] + s["total_resisted"]
            if denom_res > 0 and s["total_resisted"] > 0:
                ins6 = (t("ins_resist_val", rate=f"{s['total_resisted'] / denom_res * 100:.0f}", cur=cur, saved=f"{s['total_resisted']:,.2f}"), p["success"])
            else:
                ins6 = (t("ins_resist_empty"), p["muted"])

            insights_header_txt = t("insights_header")
            insight_cards = [
                _insight_card(t("ins_daily_title"), ins1[0], ins1[1]),
                _insight_card(t("ins_top_cat_title"), ins2[0], ins2[1]),
                _insight_card(t("ins_ratio_title"), ins3[0], ins3[1]),
                _insight_card(t("ins_top_want_title"), ins4[0], ins4[1]),
                _insight_card(t("ins_avg_title"), ins5[0], ins5[1]),
                _insight_card(t("ins_resist_title"), ins6[0], ins6[1]),
            ]
        else:
            yr_sel = state["analytics_year"] or int(data_mgr.period_start.year)
            yr_data = data_mgr.compute_year_analytics(yr_sel)
            yr = yr_data["year"]

            scope_bar_items.append(
                ft.Container(
                    bgcolor=p["surface"],
                    border=ft.Border.all(1, p["border"]),
                    border_radius=10,
                    padding=ft.Padding.symmetric(horizontal=4, vertical=2),
                    content=ft.Row(
                        [
                            ft.IconButton(
                                icon=ft.Icons.CHEVRON_LEFT_ROUNDED,
                                icon_size=ic_sc(18),
                                icon_color=p["text"],
                                on_click=lambda _e: (state.__setitem__("analytics_year", yr - 1), render_active_tab(push=True)),
                            ),
                            ft.Text(str(yr), size=fsc(13), weight=ft.FontWeight.BOLD, color=p["text"]),
                            ft.IconButton(
                                icon=ft.Icons.CHEVRON_RIGHT_ROUNDED,
                                icon_size=ic_sc(18),
                                icon_color=p["text"],
                                on_click=lambda _e: (state.__setitem__("analytics_year", yr + 1), render_active_tab(push=True)),
                            ),
                        ],
                        spacing=2,
                        tight=True,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                )
            )

            sr_pct = yr_data["savings_rate_pct"]
            tot_net = yr_data["total_net"]
            tot_spent = yr_data["total_spent"]
            denom_mo = max(1, yr_data["spending_months"] or yr_data["tracked_months"])

            if sr_pct is not None and tot_net >= 0:
                net_sub = t("ana_yr_kpi_net_rate", rate=f"{sr_pct:.1f}")
                net_col = p["success"]
            elif sr_pct is not None:
                net_sub = t("ana_yr_kpi_net_over", cur=cur, over=f"{abs(tot_net):,.0f}")
                net_col = p["danger"]
            else:
                net_sub = t("ana_yr_kpi_net_unset")
                net_col = p["muted"]

            def _yr_kpi(title: str, val: str, sub: str, accent: str) -> ft.Container:
                return make_card(
                    padding=ft.Padding(12, 8, 12, 8),
                    expand=True,
                    content=ft.Column(
                        [
                            ft.Row([ft.Container(width=4, height=11, bgcolor=accent, border_radius=2), ft.Text(title, size=fsc(10), weight=ft.FontWeight.BOLD, color=p["muted"])], spacing=5),
                            ft.Text(val, size=fsc(18), weight=ft.FontWeight.BOLD, color=accent),
                            ft.Text(sub, size=fsc(10.5), color=p["muted"]),
                        ],
                        spacing=2,
                        tight=True,
                    ),
                )

            v_net = yr_data["vault_net"]
            v_sign = "+" if v_net >= 0 else "-"
            top_extra.append(
                ft.Row(
                    [
                        _yr_kpi(t("ana_yr_kpi_income"), fmt_money(yr_data["total_income"], 0), t("ana_yr_kpi_income_sub", count=yr_data["tracked_months"]), "#10B981"),
                        _yr_kpi(t("ana_yr_kpi_spent"), fmt_money(tot_spent, 0), t("ana_yr_kpi_spent_sub", cur=cur, avg=f"{yr_data['avg_monthly_spent']:,.0f}"), "#F43F5E"),
                        _yr_kpi(t("ana_yr_kpi_net"), fmt_money(tot_net, 0), net_sub, net_col),
                        _yr_kpi(
                            t("ana_yr_kpi_vault", year=yr),
                            f"{v_sign}{fmt_money(abs(v_net), 0)}",
                            t("ana_yr_kpi_vault_sub", cur=cur, dep=f"{yr_data['vault_deposits']:,.0f}", wd=f"{yr_data['vault_withdrawals']:,.0f}"),
                            "#14B8A6",
                        ),
                    ],
                    spacing=8,
                )
            )

            # Year Chart 1: 12-Month Income vs Spending Trend
            trend_card = make_card(
                padding=14,
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Text(t("ana_yr_chart_trend_title", year=yr), size=fsc(13.5), weight=ft.FontWeight.BOLD, color=p["text"], expand=True),
                                make_pill(f"■ {t('ana_yr_chart_income')}", p["badge_day_bg"], "#10B981", font_size=10),
                                make_pill(f"■ {t('ana_yr_chart_spent')}", p["toast_warn_bg"], "#F43F5E", font_size=10),
                            ],
                            spacing=6,
                        ),
                        build_year_trend_chart(
                            yr_data["monthly"],
                            yr_data["avg_monthly_spent"],
                            t("ana_yr_chart_avg_line", cur=cur, avg=f"{yr_data['avg_monthly_spent']:,.0f}"),
                            month_names,
                            p,
                            scale=data_mgr.ui_scale,
                            cur=cur,
                            height=sc(210),
                        ),
                    ],
                    spacing=8,
                ),
            )

            # Year Chart 2: Spending by Category
            cat_totals = yr_data["category_totals"]
            if cat_totals and tot_spent > 0:
                donut_items = [(c, a, CATEGORY_COLORS.get(c, "#64748B")) for c, a in sorted(cat_totals.items(), key=lambda kv: kv[1], reverse=True)]
                yr_cat_body: ft.Control = ft.Row(
                    [
                        build_donut_chart(donut_items, fmt_money(tot_spent, 0), t("chart_total_spent"), p, scale=data_mgr.ui_scale),
                        ft.Column(_cat_breakdown_rows(cat_totals, tot_spent, per_mo_denom=denom_mo), spacing=7, expand=True),
                    ],
                    spacing=16,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )
            else:
                yr_cat_body = ft.Container(height=90, alignment=ft.Alignment.CENTER, content=ft.Text(t("ana_yr_chart_empty", year=yr), size=fsc(12.5), color=p["muted"]))

            yr_cat_card = make_card(
                padding=14,
                content=ft.Column([ft.Text(t("ana_yr_chart_cat_title", year=yr), size=fsc(13.5), weight=ft.FontWeight.BOLD, color=p["text"]), yr_cat_body], spacing=10),
            )

            # Year Chart 3: Essential vs Wants by Month
            yr_nw_card = make_card(
                padding=14,
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Text(t("ana_yr_chart_nw_title", year=yr), size=fsc(13.5), weight=ft.FontWeight.BOLD, color=p["text"], expand=True),
                                make_pill(f"■ {t('badge_need')}", p["chip_need_bg"], "#6366F1", font_size=10),
                                make_pill(f"■ {t('badge_want')}", p["badge_want_bg"], "#F59E0B", font_size=10),
                            ],
                            spacing=6,
                        ),
                        build_year_nw_stacked_chart(yr_data["monthly"], month_names, p, scale=data_mgr.ui_scale, cur=cur, height=sc(195)),
                    ],
                    spacing=8,
                ),
            )

            charts_col = ft.Column([trend_card, yr_cat_card, yr_nw_card], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True)

            # 6 Annual Smart Insights
            if sr_pct is not None and tot_net >= 0:
                yi1 = (t("ins_yr_rate_ok", rate=f"{sr_pct:.1f}", cur=cur, net=f"{tot_net:,.0f}"), p["success"] if sr_pct >= 20 else p["warning"])
            elif sr_pct is not None:
                yi1 = (t("ins_yr_rate_over", cur=cur, over=f"{abs(tot_net):,.0f}", rate=f"{sr_pct:.1f}"), p["danger"])
            else:
                yi1 = (t("ins_yr_rate_unset"), p["muted"])

            if tot_spent > 0:
                cnt_m = yr_data["spending_months"] or yr_data["tracked_months"]
                yi2 = (t("ins_yr_avg_val", cur=cur, avg=f"{yr_data['avg_monthly_spent']:,.0f}", count=cnt_m, pace=f"{yr_data['annualized_spent_pace']:,.0f}"), p["primary"])
            else:
                yi2 = (t("ins_no_expenses"), p["muted"])

            pk, lo = yr_data["peak_month"], yr_data["lowest_month"]
            if pk and lo and pk[0] != lo[0]:
                yi3 = (t("ins_yr_extremes_val", hi_m=month_names[pk[0] - 1], cur=cur, hi=f"{pk[1]:,.0f}", lo_m=month_names[lo[0] - 1], lo=f"{lo[1]:,.0f}"), p["warning"])
            elif pk:
                yi3 = (t("ins_yr_extremes_single", hi_m=month_names[pk[0] - 1], cur=cur, hi=f"{pk[1]:,.0f}"), p["primary"])
            else:
                yi3 = (t("ins_na"), p["muted"])

            if cat_totals and tot_spent > 0:
                tc, ta = max(cat_totals.items(), key=lambda kv: kv[1])
                yi4 = (t("ins_yr_top_cat_val", cat=tr_category(lang, tc), cur=cur, amt=f"{ta:,.0f}", pct=f"{ta / tot_spent * 100:.0f}", per_mo=f"{ta / denom_mo:,.0f}"), p["primary"])
            else:
                yi4 = (t("ins_no_expenses"), p["muted"])

            if tot_spent > 0:
                ep = yr_data["total_essential"] / tot_spent * 100.0
                wp = yr_data["total_wants"] / tot_spent * 100.0
                yi5 = (t("ins_yr_ratio_val", ess=f"{ep:.0f}", want=f"{wp:.0f}", cur=cur, want_amt=f"{yr_data['total_wants']:,.0f}"), p["success"] if wp <= 25 else p["warning"])
            else:
                yi5 = (t("ins_no_expenses"), p["muted"])

            res_tot = yr_data["total_resisted"]
            w_tot = yr_data["total_wants"]
            if res_tot > 0 and (res_tot + w_tot) > 0:
                yi6 = (t("ins_yr_impulse_val", rate=f"{res_tot / (res_tot + w_tot) * 100:.0f}", cur=cur, res=f"{res_tot:,.0f}", sign=v_sign, vault=f"{abs(v_net):,.0f}"), p["success"])
            else:
                yi6 = (t("ins_yr_impulse_vault_only", sign=v_sign, cur=cur, vault=f"{abs(v_net):,.0f}", year=yr), p["teal"] if v_net >= 0 else p["danger"])

            insights_header_txt = t("ana_yr_insights_header", year=yr)
            insight_cards = [
                _insight_card(t("ins_yr_rate_title"), yi1[0], yi1[1]),
                _insight_card(t("ins_yr_avg_title"), yi2[0], yi2[1]),
                _insight_card(t("ins_yr_extremes_title"), yi3[0], yi3[1]),
                _insight_card(t("ins_yr_top_cat_title"), yi4[0], yi4[1]),
                _insight_card(t("ins_yr_ratio_title"), yi5[0], yi5[1]),
                _insight_card(t("ins_yr_impulse_title", year=yr), yi6[0], yi6[1]),
            ]

        insights_panel = ft.Container(
            width=sc(355),
            content=make_card(
                padding=13,
                expand=True,
                content=ft.Column(
                    [
                        ft.Text(insights_header_txt, size=fsc(13.5), weight=ft.FontWeight.BOLD, color=p["text"]),
                        ft.Divider(height=1, color=p["border"]),
                        ft.ListView(controls=insight_cards, spacing=8, expand=True),
                    ],
                    spacing=8,
                    expand=True,
                ),
            ),
        )

        return ft.Column(
            [
                ft.Row(scope_bar_items, spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                *top_extra,
                ft.Row([charts_col, insights_panel], spacing=10, expand=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH),
            ],
            spacing=9,
            expand=True,
        )

    # =========================================================================
    # MODAL DIALOGS: Settings, Preset Manager, Recurring Folders, Onboarding
    # =========================================================================

    def open_preset_manager_dialog(edit_preset_id: Optional[int] = None):
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency
        editing_obj = next((x for x in data_mgr.presets if x.get("id") == edit_preset_id), None) if edit_preset_id else None

        lbl_tf = make_textfield(
            value=str(editing_obj.get("label", "")) if editing_obj else "",
            hint_text=t("pm_ph_label"),
        )
        desc_tf = make_textfield(
            value=str(editing_obj.get("description", "")) if editing_obj else "",
            hint_text=t("pm_ph_desc"),
        )
        price_tf = make_textfield(
            value=f"{float(editing_obj.get('price', 0.0)):.2f}" if (editing_obj and float(editing_obj.get("price", 0.0)) > 0) else "",
            hint_text=t("pm_ph_price", cur=cur),
            expand=True,
        )
        cat_dd = make_dropdown(
            options=[ft.DropdownOption(key=c, text=tr_category(lang, c)) for c in CATEGORIES],
            value=str(editing_obj.get("category", CATEGORIES[0])) if editing_obj else CATEGORIES[0],
            expand=True,
        )
        type_dd = make_dropdown(
            options=[ft.DropdownOption(key=et, text=tr_type(lang, et)) for et in EXPENSE_TYPES],
            value=str(editing_obj.get("type", EXPENSE_TYPES[0])) if editing_obj else EXPENSE_TYPES[0],
            expand=True,
        )
        nec_dd = make_dropdown(
            options=[ft.DropdownOption(key=n, text=tr_necessity(lang, n)) for n in NECESSITY_LEVELS],
            value=str(editing_obj.get("necessity", "Unnecessary")) if editing_obj else "Unnecessary",
            expand=True,
        )

        def _reopen(eid: Optional[int] = None, mutated: bool = False):
            page.pop_dialog()
            if mutated:
                state["data_version"] += 1
                render_active_tab(push=True)
            open_preset_manager_dialog(edit_preset_id=eid)

        def _save_preset(_e):
            lbl = (lbl_tf.value or "").strip()
            dsc = (desc_tf.value or "").strip()
            if not lbl and not dsc:
                show_alert(t("dlg_missing_info_title"), t("dlg_missing_preset_info"))
                return
            lbl = lbl or dsc
            dsc = dsc or lbl
            raw_p = (price_tf.value or "").strip().replace(",", ".")
            try:
                pv = round(float(raw_p), 2) if raw_p else 0.0
                if pv < 0:
                    raise ValueError
            except ValueError:
                show_alert(t("dlg_invalid_price_title"), t("dlg_invalid_preset_price"))
                return
            pdata = {
                "label": lbl,
                "description": dsc,
                "price": pv,
                "category": cat_dd.value or CATEGORIES[0],
                "type": type_dd.value or EXPENSE_TYPES[0],
                "necessity": nec_dd.value or "Unnecessary",
            }
            if editing_obj:
                data_mgr.update_preset(editing_obj["id"], pdata)
            else:
                data_mgr.add_preset(pdata)
            _reopen(None, mutated=True)

        def _restore(_e):
            data_mgr.restore_default_presets()
            _reopen(None, mutated=True)

        rows: List[ft.Control] = []
        if not data_mgr.presets:
            rows.append(ft.Text(t("pm_empty"), size=fsc(12), color=p["muted"]))
        else:
            for pr in data_mgr.presets:
                is_w = pr.get("necessity") == "Unnecessary"
                pv = float(pr.get("price", 0.0) or 0.0)
                ptxt = fmt_money(pv) if pv > 0 else t("pm_var_price")
                rows.append(
                    ft.Container(
                        bgcolor=p["surface_alt"],
                        border=ft.Border.all(1, p["primary"] if pr.get("id") == edit_preset_id else p["border"]),
                        border_radius=9,
                        padding=ft.Padding(10, 6, 6, 6),
                        content=ft.Row(
                            [
                                ft.Column(
                                    [
                                        ft.Text(str(pr.get("label", "")), size=fsc(12), weight=ft.FontWeight.BOLD, color=p["text"]),
                                        ft.Row(
                                            [
                                                ft.Text(f"{pr.get('description', '')} • {ptxt}", size=fsc(10.5), color=p["muted"]),
                                                make_pill(
                                                    t("pm_badge_want") if is_w else t("pm_badge_need"),
                                                    p["badge_want_bg"] if is_w else p["badge_need_bg"],
                                                    p["badge_want_fg"] if is_w else p["badge_need_fg"],
                                                    font_size=9.5,
                                                ),
                                            ],
                                            spacing=6,
                                        ),
                                    ],
                                    spacing=2,
                                    expand=True,
                                ),
                                ft.IconButton(icon=ft.Icons.EDIT_OUTLINED, icon_size=ic_sc(16), icon_color=p["muted"], on_click=lambda _e, pid=pr["id"]: _reopen(pid)),
                                ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_size=ic_sc(16), icon_color=p["danger"], on_click=lambda _e, pid=pr["id"]: (data_mgr.delete_preset(pid), _reopen(None, mutated=True))),
                            ],
                            spacing=4,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    )
                )

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=p["surface"],
            title=ft.Text(t("pm_title"), size=fsc(15.5), weight=ft.FontWeight.BOLD, color=p["text"]),
            content=ft.Container(
                width=540,
                height=520,
                content=ft.Column(
                    [
                        ft.Text(
                            t("pm_edit_hdr", label=editing_obj.get("label", "")) if editing_obj else t("pm_add_hdr"),
                            size=fsc(12.5),
                            weight=ft.FontWeight.BOLD,
                            color=p["primary"] if editing_obj else p["text"],
                        ),
                        lbl_tf,
                        desc_tf,
                        ft.Row([price_tf, cat_dd], spacing=8),
                        ft.Row([type_dd, nec_dd], spacing=8),
                        ft.Row(
                            [
                                ft.FilledButton(
                                    content=ft.Text(t("pm_btn_save") if editing_obj else t("pm_btn_add"), size=fsc(12), weight=ft.FontWeight.BOLD),
                                    bgcolor=p["primary"],
                                    color=contrast_text_for_bg(p["primary"]),
                                    on_click=_save_preset,
                                ),
                                *(
                                    [ft.TextButton(content=ft.Text(t("pm_btn_cancel"), size=fsc(11.5)), on_click=lambda _e: _reopen(None))]
                                    if editing_obj
                                    else []
                                ),
                                ft.Container(expand=True),
                                ft.OutlinedButton(
                                    content=ft.Text(t("pm_btn_restore"), size=fsc(11), color=p["muted"]),
                                    on_click=_restore,
                                ),
                            ],
                            spacing=8,
                        ),
                        ft.Divider(height=1, color=p["border"]),
                        ft.Text(t("pm_list_hdr"), size=fsc(12), weight=ft.FontWeight.BOLD, color=p["muted"]),
                        ft.ListView(controls=rows, spacing=6, expand=True),
                    ],
                    spacing=8,
                ),
            ),
            actions=[
                ft.FilledButton(
                    content=ft.Text(t("settings_btn_close"), size=fsc(12)),
                    bgcolor=p["secondary"],
                    color=p["secondary_text"],
                    on_click=lambda _e: page.pop_dialog(),
                )
            ],
        )
        page.show_dialog(dlg)

    def open_recurring_groups_dialog(rename_target: Optional[str] = None):
        p = pal()
        name_tf = make_textfield(
            value=rename_target or "",
            hint_text=t("rg_ph_name"),
            expand=True,
        )

        def _reopen(rt: Optional[str] = None, mutated: bool = False):
            page.pop_dialog()
            if mutated:
                state["data_version"] += 1
                render_active_tab(push=True)
            open_recurring_groups_dialog(rename_target=rt)

        def _save_grp(_e):
            nm = (name_tf.value or "").strip()
            if not nm:
                return
            changed = False
            if rename_target:
                if data_mgr.rename_recurring_group(rename_target, nm):
                    show_toast(t("toast_rg_renamed", name=nm), kind="ok")
                    changed = True
            else:
                if data_mgr.add_recurring_group(nm):
                    show_toast(t("toast_rg_added", name=nm), kind="ok")
                    changed = True
            _reopen(None, mutated=changed)

        rows: List[ft.Control] = []
        if not data_mgr.recurring_groups:
            rows.append(ft.Text(t("rg_empty"), size=fsc(12), color=p["muted"], text_align=ft.TextAlign.CENTER))
        else:
            for g in data_mgr.recurring_groups:
                cnt = data_mgr.count_bills_in_group(g)
                cnt_lbl = t("rg_bills_count_1") if cnt == 1 else t("rg_bills_count", count=cnt)
                rows.append(
                    ft.Container(
                        bgcolor=p["surface_alt"],
                        border=ft.Border.all(1, p["primary"] if g == rename_target else p["border"]),
                        border_radius=9,
                        padding=ft.Padding(10, 7, 6, 7),
                        content=ft.Row(
                            [
                                ft.Text(f"📁 {g}", size=fsc(12.5), weight=ft.FontWeight.W_600, color=p["text"], expand=True),
                                make_pill(cnt_lbl, p["badge_rec_bg"], p["badge_rec_fg"], font_size=10),
                                ft.IconButton(icon=ft.Icons.EDIT_OUTLINED, icon_size=ic_sc(16), icon_color=p["muted"], on_click=lambda _e, nm=g: _reopen(nm)),
                                ft.IconButton(
                                    icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
                                    icon_size=ic_sc(16),
                                    icon_color=p["danger"],
                                    on_click=lambda _e, nm=g: (data_mgr.delete_recurring_group(nm), show_toast(t("toast_rg_deleted", name=nm), kind="info"), _reopen(None, mutated=True)),
                                ),
                            ],
                            spacing=6,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    )
                )

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=p["surface"],
            title=ft.Text(t("rg_title"), size=fsc(15.5), weight=ft.FontWeight.BOLD, color=p["text"]),
            content=ft.Container(
                width=460,
                height=380,
                content=ft.Column(
                    [
                        ft.Text(t("rg_subtitle"), size=fsc(11.5), color=p["muted"]),
                        ft.Row(
                            [
                                name_tf,
                                ft.FilledButton(
                                    content=ft.Text(t("rg_btn_save") if rename_target else t("rg_btn_add"), size=fsc(12), weight=ft.FontWeight.BOLD),
                                    bgcolor=p["primary"],
                                    color=contrast_text_for_bg(p["primary"]),
                                    on_click=_save_grp,
                                ),
                                *(
                                    [ft.TextButton(content=ft.Text(t("rg_btn_cancel"), size=fsc(11.5)), on_click=lambda _e: _reopen(None))]
                                    if rename_target
                                    else []
                                ),
                            ],
                            spacing=6,
                        ),
                        ft.Divider(height=1, color=p["border"]),
                        ft.ListView(controls=rows, spacing=6, expand=True),
                    ],
                    spacing=8,
                ),
            ),
            actions=[
                ft.FilledButton(
                    content=ft.Text(t("rg_btn_close"), size=fsc(12)),
                    bgcolor=p["secondary"],
                    color=p["secondary_text"],
                    on_click=lambda _e: page.pop_dialog(),
                )
            ],
        )
        page.show_dialog(dlg)

    def open_settings_dialog():
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency
        vm = data_mgr.view_mode

        def _reopen_settings():
            page.pop_dialog()
            apply_page_theme()
            render_all()
            open_settings_dialog()

        async def _export_csv_from_settings(_e=None):
            page.pop_dialog()
            await on_export_csv_click()

        # Section 1: Income & Work Hours
        sal_tf = make_textfield(
            value=f"{data_mgr.default_salary:.2f}" if data_mgr.default_salary > 0 else "",
            label=f"{t('lbl_salary')} ({cur})",
            disabled=vm,
            expand=True,
        )
        wh_mode = data_mgr.work_hours_mode
        wd_days = count_month_workdays(data_mgr.get_workday_month())
        auto_hrs = calc_auto_work_hours(data_mgr.get_workday_month())
        is_auto_wh = wh_mode == "auto"
        wh_tf = make_textfield(
            value=format_hours(auto_hrs if is_auto_wh else data_mgr.default_work_hours),
            label=t("lbl_work_hours"),
            disabled=vm or is_auto_wh,
            read_only=is_auto_wh,
            width=sc(126),
        )

        def _set_wh_mode(mode_v: str):
            if vm:
                return
            hrs = data_mgr.set_work_hours_mode(mode_v)
            _reopen_settings()
            if mode_v == "auto":
                show_toast(t("toast_work_hours_auto", hours=format_hours(hrs), days=wd_days), kind="ok")

        def _save_income_hours(_e):
            if vm:
                return
            try:
                sv = round(float((sal_tf.value or "0").replace(",", ".").strip()), 2)
                if sv <= 0:
                    raise ValueError
            except ValueError:
                show_alert(t("dlg_invalid_salary_title"), t("dlg_invalid_salary_msg"))
                return
            data_mgr.set_salary(sv)
            if data_mgr.work_hours_mode == "manual":
                try:
                    hv = float((wh_tf.value or "").replace(",", ".").strip())
                    if hv <= 0:
                        raise ValueError
                except ValueError:
                    show_alert(t("dlg_invalid_hours_title"), t("dlg_invalid_hours_msg"))
                    return
                data_mgr.set_work_hours(hv)
            render_data_change()
            show_toast(t("toast_salary_set", cur=cur, amount=f"{sv:,.2f}"), kind="ok")

        # Section 2: Budget Period (Payday 1..31 + Early Payday)
        payday_opts = [
            ft.DropdownOption(key=str(d), text=t("period_day_1_option") if d == 1 else t("period_day_option", day=d))
            for d in range(1, 32)
        ]

        def _on_payday_select(e):
            if vm or not e.control.value:
                return
            day = int(e.control.value)
            ps, pe, _ = data_mgr.set_salary_day(day)
            rng = format_period_label(ps, pe, lang, compact=True)
            _reopen_settings()
            show_toast(t("toast_salary_day_set", day=day, range=rng), kind="ok")

        payday_dd = make_dropdown(
            options=payday_opts,
            value=str(data_mgr.salary_day),
            label=t("lbl_salary_day"),
            disabled=vm,
            expand=True,
            on_select=_on_payday_select,
        )

        early_date_h = make_date_field(
            value=date.today().isoformat(),
            disabled=vm,
            expand=True,
        )

        # Section 3: Currency, Language, UI Scale
        cur_dd = make_dropdown(
            options=[ft.DropdownOption(key=c, text=c) for c in CURRENCIES],
            value=cur,
            label=t("settings_lbl_currency"),
            disabled=vm,
            width=sc(110),
            on_select=lambda e: (data_mgr.set_currency(e.control.value), _reopen_settings(), show_toast(t("toast_currency_set", cur=e.control.value), kind="info")) if e.control.value else None,
        )
        lang_dd = make_dropdown(
            options=[ft.DropdownOption(key=code, text=lbl) for code, lbl in LANGUAGE_LABELS.items()],
            value=lang,
            label=t("settings_lbl_lang"),
            expand=True,
            on_select=lambda e: (data_mgr.set_language(e.control.value), _reopen_settings(), show_toast(t("toast_lang_changed", lang=LANGUAGE_LABELS.get(e.control.value, e.control.value)), kind="info")) if e.control.value else None,
        )

        # Section 4: 7 Color Themes (individual Light / Dark choice per color)
        eff_dark = is_effective_dark()
        theme_cards: List[ft.Control] = []
        for tk_key in COLOR_THEME_ORDER:
            meta = COLOR_THEMES[tk_key]
            sw = meta["swatches"]
            selected = data_mgr.color_theme == tk_key
            lbl = t(meta["label_key"])
            light_active = selected and not eff_dark
            dark_active = selected and eff_dark

            def _pick_theme(_e, k=tk_key, mode=None):
                data_mgr.set_color_theme(k, appearance_mode=mode)
                _reopen_settings()
                show_toast(t("toast_theme_changed", theme=t(COLOR_THEMES[k]["label_key"])), kind="info")

            theme_cards.append(
                ft.Container(
                    bgcolor=p["surface_alt"],
                    border=ft.Border.all(2 if selected else 1, p["primary"] if selected else p["border"]),
                    border_radius=10,
                    padding=ft.Padding(10, 7, 10, 7),
                    width=sc(182),
                    ink=True,
                    on_click=_pick_theme,
                    content=ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Container(width=14, height=14, border_radius=7, bgcolor=sw[0], border=ft.Border.all(1, p["border_strong"])),
                                    ft.Container(width=14, height=14, border_radius=7, bgcolor=sw[1]),
                                    ft.Container(width=14, height=14, border_radius=7, bgcolor=sw[2]),
                                    ft.Container(expand=True),
                                    ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED, size=15, color=p["primary"], visible=selected),
                                ],
                                spacing=4,
                            ),
                            ft.Text(lbl, size=fsc(11.5), weight=ft.FontWeight.BOLD if selected else ft.FontWeight.W_500, color=p["text"]),
                            ft.Row(
                                [
                                    ft.Container(
                                        content=ft.Text(
                                            f"☀ {tr_theme(lang, 'Light')}",
                                            size=fsc(9.5),
                                            weight=ft.FontWeight.BOLD if light_active else ft.FontWeight.W_500,
                                            color=contrast_text_for_bg(p["primary"]) if light_active else p["text"],
                                        ),
                                        bgcolor=p["primary"] if light_active else p["surface"],
                                        border=ft.Border.all(1, p["primary"] if light_active else p["border"]),
                                        border_radius=12,
                                        padding=ft.Padding.symmetric(horizontal=6, vertical=4),
                                        alignment=ft.Alignment.CENTER,
                                        expand=True,
                                        ink=True,
                                        on_click=lambda _e, k=tk_key: _pick_theme(_e, k, "Light"),
                                    ),
                                    ft.Container(
                                        content=ft.Text(
                                            f"🌙 {tr_theme(lang, 'Dark')}",
                                            size=fsc(9.5),
                                            weight=ft.FontWeight.BOLD if dark_active else ft.FontWeight.W_500,
                                            color=contrast_text_for_bg(p["primary"]) if dark_active else p["text"],
                                        ),
                                        bgcolor=p["primary"] if dark_active else p["surface"],
                                        border=ft.Border.all(1, p["primary"] if dark_active else p["border"]),
                                        border_radius=12,
                                        padding=ft.Padding.symmetric(horizontal=6, vertical=4),
                                        alignment=ft.Alignment.CENTER,
                                        expand=True,
                                        ink=True,
                                        on_click=lambda _e, k=tk_key: _pick_theme(_e, k, "Dark"),
                                    ),
                                ],
                                spacing=5,
                            ),
                        ],
                        spacing=5,
                        tight=True,
                    ),
                )
            )

        body_items: List[ft.Control] = []
        if vm:
            body_items.append(make_pill(t("settings_view_mode_note"), p["toast_warn_bg"], p["toast_warn_fg"], font_size=11))

        body_items.extend([
            # Income & Hours
            ft.Text(t("settings_sec_income"), size=fsc(13), weight=ft.FontWeight.BOLD, color=p["text"]),
            ft.Row([sal_tf, wh_tf], spacing=8),
            ft.Row(
                [
                    ft.Container(
                        content=ft.Text(t("wh_mode_auto"), size=fsc(11), weight=ft.FontWeight.BOLD, color=contrast_text_for_bg(p["primary"]) if wh_mode == "auto" else p["muted"]),
                        bgcolor=p["primary"] if wh_mode == "auto" else p["seg_unselected"],
                        border_radius=7,
                        padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                        ink=not vm,
                        on_click=None if vm else (lambda _e: _set_wh_mode("auto")),
                    ),
                    ft.Container(
                        content=ft.Text(t("wh_mode_manual"), size=fsc(11), weight=ft.FontWeight.BOLD, color=contrast_text_for_bg(p["primary"]) if wh_mode == "manual" else p["muted"]),
                        bgcolor=p["primary"] if wh_mode == "manual" else p["seg_unselected"],
                        border_radius=7,
                        padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                        ink=not vm,
                        on_click=None if vm else (lambda _e: _set_wh_mode("manual")),
                    ),
                    ft.Text(
                        t("wh_auto_detail", hours=format_hours(auto_hrs), days=wd_days) if wh_mode == "auto" else "",
                        size=fsc(10.5),
                        color=p["muted"],
                        expand=True,
                    ),
                    ft.FilledButton(
                        content=ft.Text(t("settings_btn_save_income"), size=fsc(11.5), weight=ft.FontWeight.BOLD),
                        bgcolor=p["primary"],
                        color=contrast_text_for_bg(p["primary"]),
                        disabled=vm,
                        on_click=_save_income_hours,
                    ),
                ],
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            ft.Divider(height=1, color=p["border"]),
            # Payday Period
            ft.Text(t("period_sec_title"), size=fsc(13), weight=ft.FontWeight.BOLD, color=p["text"]),
            ft.Row([payday_dd], spacing=8),
            ft.Text(
                f"{t('period_active_info', range=data_mgr.format_period(compact=True))}  •  {t('period_next_payday_info', date=data_mgr.display_planned_next_payday.isoformat())}",
                size=fsc(11),
                color=p["muted"],
            ),
            ft.Text(t("period_early_hdr"), size=fsc(11.5), weight=ft.FontWeight.W_600, color=p["text"]),
            ft.Row(
                [
                    early_date_h.control,
                    ft.FilledButton(
                        content=ft.Text(t("period_early_btn"), size=fsc(11.5), weight=ft.FontWeight.BOLD),
                        bgcolor=p["success"],
                        color="#FFFFFF",
                        disabled=vm,
                        on_click=lambda _e: (page.pop_dialog(), trigger_early_payday_flow(early_date_h.value)),
                    ),
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            ft.Divider(height=1, color=p["border"]),
            # Language, Currency & Scale
            ft.Text(t("settings_sec_prefs"), size=fsc(13), weight=ft.FontWeight.BOLD, color=p["text"]),
            ft.Row([cur_dd, lang_dd], spacing=8),
            ft.Row(
                [
                    ft.Text(t("settings_lbl_ui_scale"), size=fsc(12), color=p["text"]),
                    ft.OutlinedButton(content=ft.Text("A−", size=fsc(11.5)), on_click=lambda _e: (step_ui_scale(-UI_SCALE_STEP), _reopen_settings())),
                    ft.Text(f"{int(round(data_mgr.ui_scale * 100))}%", size=fsc(12.5), weight=ft.FontWeight.BOLD, color=p["primary"]),
                    ft.OutlinedButton(content=ft.Text("A+", size=fsc(11.5)), on_click=lambda _e: (step_ui_scale(UI_SCALE_STEP), _reopen_settings())),
                    ft.TextButton(content=ft.Text(t("settings_btn_reset_scale"), size=fsc(11.5)), on_click=lambda _e: (reset_ui_scale(), _reopen_settings())),
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            ft.Divider(height=1, color=p["border"]),
            # Color Themes
            ft.Text(t("settings_sec_theme"), size=fsc(13), weight=ft.FontWeight.BOLD, color=p["text"]),
            ft.Row(theme_cards, spacing=8, run_spacing=8, wrap=True),
            ft.Divider(height=1, color=p["border"]),
            # Data export
            ft.Row(
                [
                    ft.OutlinedButton(
                        content=ft.Text(t("btn_export_csv"), size=fsc(11.5), color=p["secondary_text"]),
                        style=ft.ButtonStyle(
                            bgcolor=p["secondary"],
                            side=ft.BorderSide(1, p["border"]),
                            shape=ft.RoundedRectangleBorder(radius=9),
                            padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                        ),
                        on_click=_export_csv_from_settings,
                    ),
                ],
                spacing=8,
            ),
            ft.Divider(height=1, color=p["border"]),
            build_update_section(page, p, t, mobile=False, fs=fsc),
        ])

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=p["surface"],
            title=ft.Text(f"⚙ {t('settings_title')}", size=fsc(16), weight=ft.FontWeight.BOLD, color=p["text"]),
            content=ft.Container(
                width=590,
                height=560,
                content=ft.Column(body_items, spacing=9, scroll=ft.ScrollMode.AUTO),
            ),
            actions=[
                ft.FilledButton(
                    content=ft.Text(t("settings_btn_close"), size=fsc(12), weight=ft.FontWeight.W_600),
                    bgcolor=p["primary"],
                    color=contrast_text_for_bg(p["primary"]),
                    on_click=lambda _e: page.pop_dialog(),
                )
            ],
        )
        page.show_dialog(dlg)

    def open_onboarding_dialog():
        p = pal()
        ob_state = {
            "lang": data_mgr.language,
            "cur": data_mgr.currency,
            "rem": "",
            "sal": "",
            "sav": "",
            "payday": data_mgr.salary_day,
        }

        def _render_ob():
            lang = ob_state["lang"]
            cur = ob_state["cur"]
            _t = lambda k, **kw: tr(lang, k, **kw)

            rem_tf = make_textfield(value=ob_state["rem"], label=_t("onboard_lbl_remaining", cur=cur), hint_text="e.g. 650")
            sal_tf = make_textfield(value=ob_state["sal"], label=_t("onboard_lbl_salary", cur=cur), hint_text="e.g. 2000")
            sav_tf = make_textfield(value=ob_state["sav"], label=_t("onboard_lbl_savings", cur=cur), hint_text="e.g. 1500")
            preview_txt = ft.Text("", size=fsc(11.5), color=p["text"])
            preview_next_txt = ft.Text("", size=fsc(11), color=p["muted"])

            def _update_preview(_e=None):
                ob_state["rem"] = rem_tf.value or ""
                ob_state["sal"] = sal_tf.value or ""
                ob_state["sav"] = sav_tf.value or ""
                today = date.today()
                sd = int(ob_state["payday"])
                nxt = next_payday_after(today, sd)
                end_dt = nxt - timedelta(days=1)
                days = max(1, (end_dt - today).days + 1)
                p_lbl = format_period_label(today, end_dt, lang, compact=True)
                try:
                    rv = max(0.0, float((ob_state["rem"] or "0").replace(",", ".").strip() or 0.0))
                except ValueError:
                    rv = 0.0
                try:
                    sv = max(0.0, float((ob_state["sal"] or "0").replace(",", ".").strip() or 0.0))
                except ValueError:
                    sv = 0.0
                if rv > 0:
                    preview_txt.value = _t("onboard_preview_first", period=p_lbl, days=days, cur=cur, rem=f"{rv:,.2f}", daily=f"{rv / days:,.2f}")
                else:
                    preview_txt.value = _t("onboard_preview_first_zero", period=p_lbl, days=days)
                if sv > 0:
                    preview_next_txt.value = _t("onboard_preview_next_sal", next_date=nxt.isoformat(), cur=cur, sal=f"{sv:,.2f}")
                else:
                    preview_next_txt.value = _t("onboard_preview_next_unset", next_date=nxt.isoformat())
                try:
                    preview_txt.update()
                    preview_next_txt.update()
                except Exception:
                    pass

            rem_tf.on_change = _update_preview
            sal_tf.on_change = _update_preview
            sav_tf.on_change = _update_preview

            payday_dd = make_dropdown(
                options=[ft.DropdownOption(key=str(d), text=_t("period_day_1_option") if d == 1 else _t("period_day_option", day=d)) for d in range(1, 32)],
                value=str(ob_state["payday"]),
                label=_t("onboard_lbl_payday"),
                on_select=lambda e: (ob_state.__setitem__("payday", int(e.control.value or 1)), _update_preview()),
            )
            lang_dd = make_dropdown(
                options=[ft.DropdownOption(key=c, text=l) for c, l in LANGUAGE_LABELS.items()],
                value=lang,
                label=_t("settings_lbl_lang"),
                expand=True,
                on_select=lambda e: (ob_state.__setitem__("lang", e.control.value or "en"), page.pop_dialog(), _render_ob()),
            )
            cur_dd = make_dropdown(
                options=[ft.DropdownOption(key=c, text=c) for c in CURRENCIES],
                value=cur,
                label=_t("settings_lbl_currency"),
                width=sc(110),
                on_select=lambda e: (ob_state.__setitem__("cur", e.control.value or "€"), page.pop_dialog(), _render_ob()),
            )

            _update_preview()

            def _do_start(_e):
                try:
                    rv = round(float((rem_tf.value or "0").replace(",", ".").strip() or 0.0), 2)
                    sv = round(float((sal_tf.value or "0").replace(",", ".").strip() or 0.0), 2)
                    sav_v = round(float((sav_tf.value or "0").replace(",", ".").strip() or 0.0), 2)
                    if rv < 0 or sv < 0 or sav_v < 0:
                        raise ValueError
                except ValueError:
                    show_alert(_t("onboard_title"), _t("onboard_err_invalid"))
                    return
                page.pop_dialog()
                _, _, nxt = data_mgr.complete_onboarding(
                    remaining_money=rv,
                    initial_savings=sav_v,
                    monthly_salary=sv,
                    salary_day=int(ob_state["payday"]),
                    currency=ob_state["cur"],
                    language=ob_state["lang"],
                )
                apply_page_theme()
                render_all()
                show_toast(t("toast_onboard_done", next_date=nxt.isoformat()), kind="ok", duration_sec=4.0)

            def _do_skip(_e):
                page.pop_dialog()
                data_mgr.skip_onboarding()
                render_all()

            dlg = ft.AlertDialog(
                modal=True,
                bgcolor=p["surface"],
                title=ft.Column(
                    [
                        make_pill(_t("onboard_badge"), p["chip_need_bg"], p["primary"], font_size=10.5),
                        ft.Text(_t("onboard_heading"), size=fsc(17), weight=ft.FontWeight.BOLD, color=p["text"]),
                    ],
                    spacing=5,
                    tight=True,
                ),
                content=ft.Container(
                    width=500,
                    content=ft.Column(
                        [
                            ft.Text(_t("onboard_subtitle"), size=fsc(12), color=p["muted"]),
                            ft.Row([lang_dd, cur_dd], spacing=8),
                            rem_tf,
                            sal_tf,
                            sav_tf,
                            payday_dd,
                            ft.Container(
                                bgcolor=p["surface_alt"],
                                border=ft.Border.all(1, p["border"]),
                                border_radius=10,
                                padding=10,
                                content=ft.Column(
                                    [
                                        ft.Text(_t("onboard_preview_hdr"), size=fsc(11.5), weight=ft.FontWeight.BOLD, color=p["primary"]),
                                        preview_txt,
                                        preview_next_txt,
                                    ],
                                    spacing=4,
                                    tight=True,
                                ),
                            ),
                        ],
                        spacing=8,
                        tight=True,
                        scroll=ft.ScrollMode.AUTO,
                    ),
                ),
                actions=[
                    ft.TextButton(content=ft.Text(_t("onboard_btn_skip"), size=fsc(12)), on_click=_do_skip),
                    ft.FilledButton(
                        content=ft.Text(_t("onboard_btn_start"), size=fsc(12.5), weight=ft.FontWeight.BOLD),
                        bgcolor=p["primary"],
                        color=contrast_text_for_bg(p["primary"]),
                        on_click=_do_start,
                    ),
                ],
            )
            page.show_dialog(dlg)

        _render_ob()

    # =========================================================================
    # TAB 6: TO-DO LIST   |   TAB 7: TO-DO CALENDAR
    # =========================================================================

    def reset_todo_form(due: str = ""):
        state["editing_todo_id"] = None
        state["todo_title"] = ""
        state["todo_note"] = ""
        state["todo_amount"] = ""
        state["todo_mode"] = TODO_PAY_ON_COMPLETE
        state["todo_due"] = due

    def _parse_todo_amount(raw: str) -> float:
        raw = (raw or "").replace(",", ".").strip()
        if not raw:
            return 0.0
        return float(raw)

    def load_todo_for_edit(task: Dict[str, Any]):
        if data_mgr.view_mode:
            return
        state["editing_todo_id"] = task["id"]
        state["todo_title"] = str(task.get("title", ""))
        state["todo_note"] = str(task.get("note", ""))
        amt = float(task.get("amount", 0.0) or 0.0)
        state["todo_amount"] = f"{amt:.2f}" if amt > 0 else ""
        state["todo_mode"] = task.get("pay_mode") if task.get("pay_mode") in (TODO_PAY_ON_COMPLETE, TODO_PAY_SCHEDULED) else TODO_PAY_ON_COMPLETE
        state["todo_due"] = str(task.get("due_date") or "")
        # Editing always happens on the List tab (the form lives there).
        tab_slots[IDX_TODO].content = None
        tab_versions[IDX_TODO] = -1
        if state["active_tab"] != IDX_TODO:
            switch_tab(IDX_TODO)
        else:
            render_active_tab(push=True)

    def on_toggle_todo(task_id: int):
        if data_mgr.view_mode:
            return
        res = data_mgr.toggle_todo(task_id)
        if res is None:
            return
        render_data_change()
        title = res["task"].get("title", "")
        if res["charged"] > 0:
            show_toast(t("todo_toast_charged", desc=title, amount=fmt_money(res["charged"])), kind="info")
        elif res["refunded"] > 0:
            show_toast(t("todo_toast_refunded", desc=title, amount=fmt_money(res["refunded"])), kind="info")
        elif res["entry_kept"]:
            show_toast(t("todo_toast_kept"), kind="warn")

    def confirm_delete_todo(task: Dict[str, Any]):
        p = pal()
        paid_note = t("todo_del_paid_note") if task.get("done") and float(task.get("amount", 0) or 0) > 0 else ""

        def _do(_e):
            page.pop_dialog()
            data_mgr.delete_todo(task["id"])
            if state["editing_todo_id"] == task["id"]:
                reset_todo_form()
            render_data_change()
            show_toast(t("todo_toast_deleted"), kind="warn")

        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                bgcolor=p["surface"],
                title=ft.Text(t("todo_del_title"), size=fsc(15), weight=ft.FontWeight.BOLD, color=p["text"]),
                content=ft.Container(
                    width=380,
                    content=ft.Text(
                        (t("todo_del_msg", title=task.get("title", "")) + (" " + paid_note if paid_note else "")),
                        size=fsc(13),
                        color=p["text"],
                    ),
                ),
                actions=[
                    ft.TextButton(content=ft.Text(t("todo_btn_cancel"), size=fsc(12)), on_click=lambda _e: page.pop_dialog()),
                    ft.FilledButton(content=ft.Text("✓", size=fsc(12)), bgcolor=p["danger"], color="#FFFFFF", on_click=_do),
                ],
            )
        )

    def build_todo_row(task: Dict[str, Any]) -> ft.Control:
        """One task row (used by the List tab and the Calendar day panel)."""
        p = pal()
        lang = data_mgr.language
        vm = data_mgr.view_mode
        today = date.today()
        done = bool(task.get("done"))
        amount = float(task.get("amount", 0.0) or 0.0)
        mode = task.get("pay_mode", TODO_PAY_NONE)
        due_dt = parse_iso_date(task.get("due_date", ""))
        due_txt = format_loc_short_date(lang, due_dt, include_year=True) if due_dt else ""
        overdue = bool(due_dt and not done and due_dt < today)
        badges: List[ft.Control] = []
        if amount > 0:
            if mode == TODO_PAY_SCHEDULED and done:
                badges.append(make_pill(t("todo_badge_paid"), _with_alpha(p["success"], 0.16), p["success"], font_size=10))
            elif mode == TODO_PAY_ON_COMPLETE:
                if done:
                    badges.append(make_pill(t("todo_badge_spent"), _with_alpha(p["success"], 0.16), p["success"], font_size=10))
                else:
                    badges.append(make_pill(t("todo_badge_complete"), p["badge_want_bg"], p["badge_want_fg"], font_size=10))
        if due_dt and not (done and mode == TODO_PAY_NONE):
            if overdue:
                badges.append(make_pill(t("todo_badge_overdue", date=due_txt), _with_alpha(p["danger"], 0.16), p["danger"], font_size=10))
            else:
                badges.append(make_pill(t("todo_badge_due", date=due_txt), p["badge_bill_bg"], p["badge_bill_fg"], font_size=10))
        note = str(task.get("note", "") or "").strip()
        text_col: List[ft.Control] = [
            ft.Text(
                str(task.get("title", "")),
                size=fsc(13),
                weight=ft.FontWeight.W_600,
                color=p["muted"] if done else p["text"],
                style=ft.TextStyle(decoration=ft.TextDecoration.LINE_THROUGH) if done else None,
            ),
        ]
        if badges:
            text_col.append(ft.Row(badges, spacing=6, wrap=True))
        if note:
            text_col.append(ft.Text(note, size=fsc(10.5), italic=True, color=p["muted"], max_lines=2, overflow=ft.TextOverflow.ELLIPSIS))
        right: List[ft.Control] = []
        if amount > 0:
            right.append(ft.Text(fmt_money(amount), size=fsc(13.5), weight=ft.FontWeight.BOLD, color=p["muted"] if done else p["text"]))
        right.extend([
            ft.IconButton(icon=ft.Icons.EDIT_OUTLINED, icon_size=ic_sc(16), icon_color=p["muted"], disabled=vm, on_click=lambda _e, tk=task: load_todo_for_edit(tk)),
            ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_size=ic_sc(16), icon_color=p["danger"], disabled=vm, on_click=lambda _e, tk=task: confirm_delete_todo(tk)),
        ])
        return ft.Container(
            bgcolor=p["surface_alt"],
            border=ft.Border.all(1, p["success"] if done else (p["danger"] if overdue else p["border"])),
            border_radius=10,
            padding=ft.Padding(4, 6, 6, 6),
            opacity=0.8 if done else 1.0,
            content=ft.Row(
                [
                    ft.IconButton(
                        icon=ft.Icons.CHECK_CIRCLE if done else ft.Icons.RADIO_BUTTON_UNCHECKED,
                        icon_size=ic_sc(24),
                        icon_color=p["success"] if done else p["muted"],
                        disabled=vm,
                        on_click=lambda _e, tid=task["id"]: on_toggle_todo(tid),
                    ),
                    ft.Column(text_col, spacing=3, expand=True),
                    ft.Row(right, spacing=4, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ],
                spacing=4,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

    def build_todo_tab() -> ft.Control:
        p = pal()
        cur = data_mgr.currency
        vm = data_mgr.view_mode
        is_edit = state["editing_todo_id"] is not None
        edit_task = next((x for x in data_mgr.todo_tasks if x.get("id") == state["editing_todo_id"]), None) if is_edit else None
        money_locked = bool(edit_task and edit_task.get("done"))
        due_locked = bool(money_locked and edit_task and edit_task.get("pay_mode") == TODO_PAY_SCHEDULED)

        title_tf = make_textfield(
            value=state["todo_title"],
            hint_text=t("todo_ph_title"),
            label=t("todo_lbl_title"),
            disabled=vm,
            on_change=lambda e: state.__setitem__("todo_title", e.control.value or ""),
        )
        note_tf = make_textfield(
            value=state["todo_note"],
            label=t("todo_lbl_note"),
            disabled=vm,
            on_change=lambda e: state.__setitem__("todo_note", e.control.value or ""),
        )
        mode_dd = make_dropdown(
            options=[
                ft.DropdownOption(key=TODO_PAY_ON_COMPLETE, text=t("todo_pay_complete")),
                ft.DropdownOption(key=TODO_PAY_SCHEDULED, text=t("todo_pay_scheduled")),
            ],
            value=state["todo_mode"],
            label=t("todo_lbl_mode"),
            disabled=vm or money_locked,
            on_select=lambda e: (state.__setitem__("todo_mode", e.control.value or TODO_PAY_ON_COMPLETE), _refresh_money(True)),
        )
        due_h = make_date_field(
            label=t("todo_lbl_due_opt"),
            value=state["todo_due"],
            placeholder=t("todo_lbl_due_opt"),
            allow_clear=True,
            disabled=vm or due_locked,
            on_change_cb=lambda v: state.__setitem__("todo_due", v or ""),
        )
        hint_txt = ft.Text("", size=fsc(10.5), color=p["muted"])
        money_col = ft.Column([mode_dd, hint_txt], spacing=8)

        def _refresh_money(push: bool):
            try:
                has_amt = _parse_todo_amount(state["todo_amount"]) > 0
            except ValueError:
                has_amt = False
            money_col.visible = has_amt
            hint_txt.value = t("todo_hint_scheduled") if state["todo_mode"] == TODO_PAY_SCHEDULED else t("todo_hint_complete")
            if push:
                try:
                    money_col.update()
                except Exception:
                    pass

        amount_tf = make_textfield(
            value=state["todo_amount"],
            label=t("todo_lbl_amount", cur=cur),
            disabled=vm or money_locked,
            on_change=lambda e: (state.__setitem__("todo_amount", e.control.value or ""), _refresh_money(True)),
        )
        _refresh_money(False)

        def on_submit_todo(_e=None):
            if vm:
                return
            title = (state["todo_title"] or "").strip()
            if not title:
                show_alert(t("todo_add_header"), t("todo_err_title"))
                return
            try:
                amount = _parse_todo_amount(state["todo_amount"])
                if amount < 0:
                    raise ValueError
            except ValueError:
                show_alert(t("todo_add_header"), t("todo_err_amount"))
                return
            mode = state["todo_mode"] if amount > 0 else TODO_PAY_NONE
            due = (state["todo_due"] or "").strip()
            if due and not validate_iso_date(due):
                show_alert(t("todo_add_header"), t("todo_err_due"))
                return
            if amount > 0 and mode == TODO_PAY_SCHEDULED and not due:
                show_alert(t("todo_add_header"), t("todo_err_due"))
                return
            payload = {"title": title, "note": state["todo_note"], "amount": amount, "pay_mode": mode, "due_date": due}
            try:
                if state["editing_todo_id"] is not None:
                    data_mgr.update_todo(state["editing_todo_id"], payload)
                else:
                    data_mgr.add_todo(payload)
            except ValueError as err:
                show_alert(t("todo_add_header"), str(err))
                return
            reset_todo_form()
            render_data_change()
            show_toast(t("todo_toast_added"), kind="ok")

        form_items: List[ft.Control] = [
            ft.Text(
                t("todo_edit_header") if is_edit else t("todo_add_header"),
                size=fsc(13.5),
                weight=ft.FontWeight.BOLD,
                color=p["primary"] if is_edit else p["text"],
            ),
            title_tf,
            amount_tf,
            money_col,
            due_h.control,
            note_tf,
            ft.FilledButton(
                content=ft.Text(t("todo_btn_save") if is_edit else t("todo_btn_add"), size=fsc(12.5), weight=ft.FontWeight.BOLD),
                bgcolor=p["success"] if is_edit else p["primary"],
                color="#FFFFFF" if is_edit else contrast_text_for_bg(p["primary"]),
                disabled=vm,
                width=float("inf"),
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=9), padding=ft.Padding.symmetric(vertical=10)),
                on_click=on_submit_todo,
            ),
        ]
        if is_edit:
            form_items.append(
                ft.TextButton(
                    content=ft.Text(t("todo_btn_cancel"), size=fsc(11.5), color=p["danger"]),
                    on_click=lambda _e: (reset_todo_form(), render_active_tab(push=True)),
                )
            )
        left_col = ft.Container(
            width=sc(360),
            content=make_card(
                padding=14,
                border_color=p["primary"] if is_edit else p["border"],
                content=ft.Column(form_items, spacing=8, scroll=ft.ScrollMode.AUTO),
            ),
        )

        # --- list with minimizable Open / Done sections ---
        open_tasks, done_tasks = data_mgr.todo_sections()
        pending = data_mgr.todo_pending_total()

        def section_header(label: str, state_key: str) -> ft.Control:
            collapsed = bool(state.get(state_key))

            def _toggle(_e):
                state[state_key] = not bool(state.get(state_key))
                render_active_tab(push=True)

            return ft.Container(
                ink=True,
                on_click=_toggle,
                tooltip=t("todo_tip_expand") if collapsed else t("todo_tip_minimize"),
                border_radius=8,
                padding=ft.Padding.symmetric(horizontal=6, vertical=4),
                content=ft.Row(
                    [
                        ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED if collapsed else ft.Icons.KEYBOARD_ARROW_DOWN_ROUNDED, size=ic_sc(18), color=p["muted"]),
                        ft.Text(label, size=fsc(12), weight=ft.FontWeight.BOLD, color=p["muted"]),
                    ],
                    spacing=4,
                ),
            )

        rows: List[ft.Control] = []
        if not data_mgr.todo_tasks:
            rows.append(
                ft.Container(
                    padding=40,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text(t("todo_empty"), size=fsc(13), color=p["muted"], text_align=ft.TextAlign.CENTER),
                )
            )
        else:
            rows.append(section_header(t("todo_open_hdr", count=len(open_tasks)), "todo_open_collapsed"))
            if not state.get("todo_open_collapsed"):
                rows.extend(build_todo_row(tk) for tk in open_tasks)
            if done_tasks:
                rows.append(section_header(t("todo_done_hdr", count=len(done_tasks)), "todo_done_collapsed"))
                if not state.get("todo_done_collapsed"):
                    rows.extend(build_todo_row(tk) for tk in done_tasks)

        header_items: List[ft.Control] = [
            ft.Text(f"✅ {t('todo_tab')}", size=fsc(14), weight=ft.FontWeight.BOLD, color=p["text"], expand=True),
        ]
        if pending > 0:
            header_items.append(make_pill(t("todo_pending", amount=fmt_money(pending)), p["badge_want_bg"], p["badge_want_fg"], font_size=11))
        right_col = ft.Column(
            [
                make_card(padding=ft.Padding(14, 10, 14, 10), content=ft.Row(header_items, vertical_alignment=ft.CrossAxisAlignment.CENTER)),
                make_card(padding=10, expand=True, content=ft.ListView(controls=rows, spacing=6, expand=True)),
            ],
            spacing=8,
            expand=True,
        )
        return ft.Row([left_col, ft.Container(width=10), right_col], spacing=0, expand=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH)

    def build_todo_calendar_tab() -> ft.Control:
        p = pal()
        lang = data_mgr.language
        vm = data_mgr.view_mode
        today = date.today()
        year, month = int(state["cal_year"]), int(state["cal_month"])
        sel_iso = state["cal_selected"] or today.isoformat()
        by_date = data_mgr.todo_tasks_by_date()

        def _go(delta_months: int):
            m0 = year * 12 + (month - 1) + delta_months
            state["cal_year"], state["cal_month"] = divmod(m0, 12)
            state["cal_month"] += 1
            render_active_tab(push=True)

        def _go_today():
            state["cal_year"], state["cal_month"] = today.year, today.month
            state["cal_selected"] = today.isoformat()
            render_active_tab(push=True)

        def _select(iso: str):
            state["cal_selected"] = iso
            render_active_tab(push=True)

        def chip(task: Dict[str, Any]) -> ft.Control:
            done = bool(task.get("done"))
            overdue = data_mgr.is_todo_overdue(task, today)
            col = p["success"] if done else (p["danger"] if overdue else (p["warning"] if float(task.get("amount", 0) or 0) > 0 else p["primary"]))
            return ft.Container(
                bgcolor=_with_alpha(col, 0.16),
                border_radius=5,
                padding=ft.Padding.symmetric(horizontal=4, vertical=1),
                content=ft.Text(
                    str(task.get("title", "")),
                    size=fsc(10),
                    color=col,
                    max_lines=1,
                    overflow=ft.TextOverflow.ELLIPSIS,
                    style=ft.TextStyle(decoration=ft.TextDecoration.LINE_THROUGH) if done else None,
                ),
            )

        def day_cell(d: Optional[date]) -> ft.Control:
            if d is None:
                return ft.Container(expand=True, height=sc(92))
            iso = d.isoformat()
            tasks = by_date.get(iso, [])
            is_today = d == today
            is_sel = iso == sel_iso
            shown = tasks[:2]
            body: List[ft.Control] = [
                ft.Container(
                    content=ft.Text(
                        str(d.day),
                        size=fsc(11.5),
                        weight=ft.FontWeight.BOLD if is_today else ft.FontWeight.W_500,
                        color=contrast_text_for_bg(p["primary"]) if is_today else p["text"],
                    ),
                    bgcolor=p["primary"] if is_today else None,
                    border_radius=9,
                    padding=ft.Padding.symmetric(horizontal=6, vertical=1),
                )
            ]
            body.extend(chip(tk) for tk in shown)
            if len(tasks) > len(shown):
                body.append(ft.Text(t("todo_cal_more", n=len(tasks) - len(shown)), size=fsc(9.5), color=p["muted"]))
            return ft.Container(
                expand=True,
                height=sc(92),
                bgcolor=_with_alpha(p["primary"], 0.10) if is_sel else p["surface_alt"],
                border=ft.Border.all(2 if is_sel else 1, p["primary"] if is_sel else p["border"]),
                border_radius=8,
                padding=4,
                ink=True,
                on_click=lambda _e, i=iso: _select(i),
                content=ft.Column(body, spacing=2, tight=True),
            )

        weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(year, month)
        wd = SHORT_WEEKDAYS.get(lang, SHORT_WEEKDAYS["en"])
        grid: List[ft.Control] = [
            ft.Row(
                [ft.Container(expand=True, alignment=ft.Alignment.CENTER, content=ft.Text(w, size=fsc(11), weight=ft.FontWeight.BOLD, color=p["muted"])) for w in wd],
                spacing=4,
            )
        ]
        for week in weeks:
            grid.append(ft.Row([day_cell(d if d.month == month else None) for d in week], spacing=4))

        nav = ft.Row(
            [
                ft.IconButton(icon=ft.Icons.CHEVRON_LEFT_ROUNDED, icon_color=p["text"], on_click=lambda _e: _go(-1)),
                ft.Text(f"{FULL_MONTHS.get(lang, FULL_MONTHS['en'])[month - 1]} {year}", size=fsc(15), weight=ft.FontWeight.BOLD, color=p["text"], expand=True, text_align=ft.TextAlign.CENTER),
                ft.OutlinedButton(content=ft.Text(t("todo_cal_today"), size=fsc(11.5)), on_click=lambda _e: _go_today()),
                ft.IconButton(icon=ft.Icons.CHEVRON_RIGHT_ROUNDED, icon_color=p["text"], on_click=lambda _e: _go(1)),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        cal_card = make_card(
            padding=12,
            expand=True,
            content=ft.Column([nav, ft.Column(grid, spacing=4, scroll=ft.ScrollMode.AUTO, expand=True), ft.Text(t("todo_cal_hint"), size=fsc(10.5), color=p["muted"])], spacing=8, expand=True),
        )

        # --- selected day panel ---
        sel_dt = parse_iso_date(sel_iso) or today
        day_tasks = by_date.get(sel_dt.isoformat(), [])
        day_rows: List[ft.Control] = [build_todo_row(tk) for tk in day_tasks] or [
            ft.Container(padding=20, alignment=ft.Alignment.CENTER, content=ft.Text(t("todo_cal_empty_day"), size=fsc(12), color=p["muted"], text_align=ft.TextAlign.CENTER))
        ]

        def _add_on_day(_e):
            if vm:
                return
            reset_todo_form(due=sel_dt.isoformat())
            tab_slots[IDX_TODO].content = None
            tab_versions[IDX_TODO] = -1
            switch_tab(IDX_TODO)

        day_panel = ft.Container(
            width=sc(360),
            content=make_card(
                padding=12,
                content=ft.Column(
                    [
                        ft.Text(format_loc_short_date(lang, sel_dt, include_year=True), size=fsc(14), weight=ft.FontWeight.BOLD, color=p["text"]),
                        ft.ListView(controls=day_rows, spacing=6, expand=True),
                        ft.FilledButton(
                            content=ft.Text(t("todo_cal_add"), size=fsc(12), weight=ft.FontWeight.BOLD),
                            bgcolor=p["primary"],
                            color=contrast_text_for_bg(p["primary"]),
                            disabled=vm,
                            width=float("inf"),
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=9), padding=ft.Padding.symmetric(vertical=10)),
                            on_click=_add_on_day,
                        ),
                    ],
                    spacing=8,
                    expand=True,
                ),
            ),
        )
        return ft.Row([cal_card, ft.Container(width=10), day_panel], spacing=0, expand=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH)

    # --- Render & Shell Assembly ---

    def build_tab_by_index(idx: int, summary: Optional[Dict[str, Any]] = None) -> ft.Control:
        if idx == 0:
            return build_transactions_tab()
        if idx == 1:
            return build_recurring_tab()
        if idx == 2:
            return build_impulse_tab(summary=summary)
        if idx == 3:
            return build_savings_tab(summary=summary)
        if idx == IDX_TODO:
            return build_todo_tab()
        if idx == IDX_CAL:
            return build_todo_calendar_tab()
        return build_analytics_tab(summary=summary)

    def render_active_tab(summary: Optional[Dict[str, Any]] = None, push: bool = False):
        idx = state["active_tab"]
        slot = tab_slots[idx]
        slot.content = build_tab_by_index(idx, summary=summary)
        tab_versions[idx] = state["data_version"]
        if push:
            try:
                slot.update()
            except Exception:
                page.update()

    def render_data_change():
        state["data_version"] += 1
        s = data_mgr.compute_summary()
        render_sidebar(summary=s)
        idx = state["active_tab"]
        render_active_tab(summary=s, push=False)
        try:
            sidebar_container.update()
            tab_slots[idx].update()
        except Exception:
            page.update()

    def render_all():
        state["data_version"] += 1
        active_idx = state["active_tab"]
        for i, slot in enumerate(tab_slots):
            slot.visible = i == active_idx
            if i != active_idx:
                slot.content = None
                tab_versions[i] = -1
        s = data_mgr.compute_summary()
        top_bar_slot.content = build_top_bar()
        build_view_banner()
        sidebar_container.width = max(
            SIDEBAR_MIN_WIDTH,
            min(SIDEBAR_MAX_WIDTH, round(state["sidebar_width"] * (0.85 + 0.15 * data_mgr.ui_scale))),
        )
        render_sidebar(summary=s)
        render_tab_bar()
        render_active_tab(summary=s, push=False)
        page.update()

    # Draggable Vertical Splitter (Left KPI Sidebar <-> Right Workspace)
    # While dragging, only a thin guide line moves (cheap). The real sidebar width -- which forces
    # a relayout of every KPI card and the whole workspace -- is applied once on release.
    split_ghost = ft.Container(
        width=3,
        left=0,
        top=0,
        bottom=0,
        bgcolor=_with_alpha("#94A3B8", 0.55),
        visible=False,
    )
    _split_drag = {"last_push": 0.0, "active": False}

    def _sidebar_px(raw_w: float) -> int:
        return round(raw_w * (0.85 + 0.15 * data_mgr.ui_scale))

    def _apply_split_width():
        sidebar_container.width = _sidebar_px(state["sidebar_width"])
        split_ghost.visible = False
        _split_drag["active"] = False
        try:
            main_stack.update()
        except Exception:
            pass

    def _on_split_drag_start(_e):
        _split_drag["active"] = True
        split_ghost.left = _sidebar_px(state["sidebar_width"]) + 2
        split_ghost.visible = True
        try:
            split_ghost.update()
        except Exception:
            pass

    def _on_split_drag(e: ft.DragUpdateEvent):
        dx = float(e.primary_delta or (e.local_delta.x if e.local_delta else 0.0) or 0.0)
        new_w = max(SIDEBAR_MIN_WIDTH, min(SIDEBAR_MAX_WIDTH, state["sidebar_width"] + dx))
        if abs(new_w - state["sidebar_width"]) < 1.0:
            return
        state["sidebar_width"] = new_w
        now = time.monotonic()
        if (now - _split_drag["last_push"]) >= 0.016:
            _split_drag["last_push"] = now
            split_ghost.left = _sidebar_px(new_w) + 2
            try:
                split_ghost.update()
            except Exception:
                pass

    def _on_split_drag_end(_e):
        _apply_split_width()

    def _on_split_reset(_e):
        state["sidebar_width"] = float(SIDEBAR_DEFAULT_WIDTH)
        _apply_split_width()

    splitter = ft.GestureDetector(
        mouse_cursor=ft.MouseCursor.RESIZE_COLUMN,
        on_horizontal_drag_start=_on_split_drag_start,
        on_horizontal_drag_update=_on_split_drag,
        on_horizontal_drag_end=_on_split_drag_end,
        on_double_tap=_on_split_reset,
        content=ft.Container(
            width=8,
            alignment=ft.Alignment.CENTER,
            content=ft.Container(width=2, height=48, border_radius=2, bgcolor=_with_alpha("#94A3B8", 0.45)),
        ),
    )

    # Global Keyboard Shortcuts (Ctrl+F, Ctrl+S, Ctrl++/-/0, Esc)
    async def on_keyboard_event(e: ft.KeyboardEvent):
        key_u = (e.key or "").upper()
        if e.ctrl:
            if key_u == "S":
                do_manual_save()
            elif key_u == "F":
                if state["active_tab"] != 0:
                    switch_tab(0)
                sf = state.get("search_field")
                if sf is not None:
                    try:
                        await sf.focus()
                    except Exception:
                        pass
            elif key_u in ("+", "=", "NUMPAD ADD", "ADD"):
                step_ui_scale(UI_SCALE_STEP)
            elif key_u in ("-", "NUMPAD SUBTRACT", "SUBTRACT"):
                step_ui_scale(-UI_SCALE_STEP)
            elif key_u in ("0", "NUMPAD 0"):
                reset_ui_scale()
        elif key_u == "ESCAPE":
            changed = False
            if state["editing_entry_id"] is not None:
                reset_tx_form()
                changed = True
            if state["editing_rec_id"] is not None:
                reset_rec_form()
                changed = True
            if state["editing_todo_id"] is not None:
                reset_todo_form()
                changed = True
            if state["editing_extra_inc_id"] is not None:
                state["editing_extra_inc_id"] = None
                state["xi_amount"] = ""
                state["xi_comment"] = ""
                changed = True
            if changed:
                render_active_tab(push=True)
                show_toast(t("toast_edit_cancelled"), kind="info", duration_sec=1.8)

    page.on_keyboard_event = on_keyboard_event

    def on_brightness_change(_e):
        if data_mgr.theme_mode == "System":
            apply_page_theme()
            render_all()

    page.on_platform_brightness_change = on_brightness_change

    # Mount Root Layout
    apply_page_theme()
    right_workspace = ft.Column(
        [tab_bar_slot, tab_stack],
        spacing=0,
        expand=True,
    )
    main_split = ft.Row(
        [sidebar_container, splitter, right_workspace],
        spacing=0,
        expand=True,
        vertical_alignment=ft.CrossAxisAlignment.STRETCH,
    )
    main_stack = ft.Stack([main_split, split_ghost], expand=True, fit=ft.StackFit.EXPAND)
    root = ft.Column(
        [top_bar_slot, view_banner_slot, main_stack],
        spacing=0,
        expand=True,
    )
    page.add(root)
    render_all()


    # Startup notices / onboarding
    if not data_mgr.onboarding_completed:
        open_onboarding_dialog()
    elif data_mgr.rollover_notice:
        old_m, new_m = data_mgr.rollover_notice
        data_mgr.rollover_notice = None
        show_toast(t("dlg_new_month_title") + f": {old_m} → {new_m}", kind="info", duration_sec=5.0)


if __name__ == "__main__":
    _ensure_real_flet_desktop_loaded()
    ft.run(
        main,
        assets_dir=os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets"),
    )
