"""Mobile-first cross-platform Budget Tracker application using Flet 1.x.

Designed for effortless one-thumb use on Android phones while maintaining 100%
feature, formula, theme, translation, and storage parity with budget_app.py.
"""

import asyncio
import importlib.util
import calendar
from datetime import date, datetime, timedelta
import os
import sys
import threading

import fx
import past_edit_ui
import inbox_ui
import reminders
from calendar_spans import color_indexes, is_weekend, span_of, week_lanes
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import flet as ft

from charts import blend_hex_colors, build_balance_curve_chart, build_donut_chart, hue as tone, with_alpha
from update_ui import build_update_section, notify_if_update
import profiles
import salary_check
import sync_engine
import sync_ui
import users_ui
from app_version import APP_VERSION
import receipt_scan
from shared_projects import owed
from shared_ui import build_join, build_shared
from receipt_ui import build_receipt_settings, receipt_scan_error
from data_ui import attach, build_backup_section, build_exchange_section, convert_foreign
from nutrition_data import Nutrition
from nutrition_ui import build_food_settings, build_food_view, open_add_food, tell_set_aside
from category_ui import build_category_legend
from storage import parse_amount
from projects_ui import build_project_chips, build_project_list, build_project_view, project_tag
from purchases_ui import build_purchases_card
from ui_kit import (
    ink,
    keep_scroll,
    SubtaskEditor,
    daily_today_view,
    days_over_note,
    weeks_over_note,
    OVER_DAYS_HUE,
    day_changes,
    day_gap,
    wordmark,
    subtask_list,
    settings_panel,
    load_place,
    save_place,
    link_dialog,
    SPAN_COLORS,
    AutoScroll,
    DayRange,
    drag_task,
    drop_here,
    span_height,
    span_overlay,
    weekend_fill,
    weekend_text,
    DUE_HUE,
    OVERDUE_HUE,
    REMINDER_HUE,
    date_badge,
    TimeField,
    day_picker,
    camera_dialog,
    CATEGORY_COLORS,
    build_scaled_text_theme,
    field_border,
    popup_themes,
    KEEP_FOCUS,
    bottom_sheet,
    form_sheet,
    menu_pill,
    option_chip,
    style_popups,
    heading,
    months_picker,
    color_picker, logo_mark, section_header_look, colored_icon, emoji_choice, emoji_picker, contrast_ratio, folder_look, hue, icon_color, readable, refine_palette, strip_emoji, tag, titled,
    toggle_mark, tr_plain, with_emoji,
)

import app_lock
import whats_new
from budget_data_manager import (
    BudgetError,
    shrink_photo,
    entry_amount,
    entry_day,
    BudgetDataManager,
    CATEGORIES,
    clean_notify,
    clean_photos,
    MAX_TASK_PHOTOS,
    COLOR_THEMES,
    CALM_THEMES,
    COLOR_THEME_ORDER,
    CURRENCIES,
    NECESSITY_LEVELS,
    SAVINGS_HORIZONS,
    SAVINGS_SOURCES,
    SORT_OPTIONS,
    TODO_PAY_NONE,
    TODO_PAY_ON_COMPLETE,
    TODO_PAY_SCHEDULED,
    UI_SCALE_DEFAULT,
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
    early_salary_date,
    first_next_payday,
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
    format_short_date as format_loc_short_date,
    nice_date,
    tr_category,
    tr_cooldown,
    tr_income_tag,
    tr_necessity,
    tr_savings_source,
    tr_sort,
    tr_theme,
    tr_type,
)

CATEGORY_ICONS = {
    "Food": ft.Icons.RESTAURANT_OUTLINED,
    "Gaming": ft.Icons.SPORTS_ESPORTS_OUTLINED,
    "Housing": ft.Icons.HOME_OUTLINED,
    "Utilities": ft.Icons.BOLT_OUTLINED,
    "Subscriptions": ft.Icons.SUBSCRIPTIONS_OUTLINED,
    "Transport": ft.Icons.DIRECTIONS_BUS_OUTLINED,
    "Shopping": ft.Icons.SHOPPING_BAG_OUTLINED,
    "Entertainment": ft.Icons.MOVIE_OUTLINED,
    "Health": ft.Icons.FAVORITE_BORDER,
    "Education": ft.Icons.SCHOOL_OUTLINED,
    "Medicine": ft.Icons.MEDICAL_SERVICES_OUTLINED,
    "Alcohol": ft.Icons.LOCAL_BAR_OUTLINED,
    "Addictions": ft.Icons.SMOKING_ROOMS_OUTLINED,
    "Tasks": ft.Icons.CHECKLIST,
    "Other": ft.Icons.MORE_HORIZ,
}

MOBILE_NAV_LABELS = {
    "en": ("Home", "Bills", "Impulse", "Goals", "Analytics"),
    "et": ("Avaleht", "Arved", "Impulss", "Eesmärgid", "Analüütika"),
    "ru": ("Главная", "Счета", "Импульс", "Цели", "Аналитика"),
}

MOBILE_UI_STRINGS = {
    "select_month": {"en": "Select Month", "et": "Vali kuu", "ru": "Выберите месяц"},
    "edit": {"en": "Edit", "et": "Muuda", "ru": "Изменить"},
}


def get_nav_labels(lang: str) -> tuple[str, str, str, str, str]:
    """Return concise single-word bottom navigation labels that never wrap on phones."""
    return MOBILE_NAV_LABELS.get(lang, MOBILE_NAV_LABELS["en"])


def _salary_today_content(label: str, is_mobile: bool, color: str = "#FFFFFF") -> ft.Control:
    if is_mobile:
        return ft.Icon(ft.Icons.PAYMENTS_OUTLINED, size=20, color=color)
    return ft.Text(label, size=12, weight=ft.FontWeight.BOLD, color=color)


def _empty_transactions_message_key(is_mobile: bool) -> str:
    return "empty_trans_none_mobile" if is_mobile else "empty_trans_none"


# Average width of a letter as a share of the text size, on the wide side so that bold Cyrillic fits too.
_LETTER_W = 0.62


def fit_text_size(chars: int, room: float, size: float, smallest: float = 9.0) -> float:
    """The largest text size, up to `size`, at which `chars` letters fit into `room` pixels on one line."""
    return round(max(smallest, min(size, room / (max(1, chars) * _LETTER_W))), 1)


# One height for every list header on the phone (Transactions sections, bill folders, to-do folders).
HEADER_H = 40

_UI_SCALE_LAYOUT_ATTRS = (
    "width",
    "height",
    "min_width",
    "min_height",
    "max_width",
    "max_height",
    "toolbar_height",
    "spacing",
    "run_spacing",
    "padding",
    "margin",
)
_UI_SCALE_SIDES = ("left", "top", "right", "bottom")


def _scale_layout_value(value: Any, scale: float) -> Any:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return round(float(value) * scale, 2)
    if isinstance(value, (ft.Padding, ft.Margin)):
        return type(value)(
            *(
                round(float(getattr(value, side)) * scale, 2)
                if isinstance(getattr(value, side), (int, float))
                else getattr(value, side)
                for side in _UI_SCALE_SIDES
            )
        )
    return value


def _scale_control_tree(ctrl: Any, scale: float, responsive: bool = True) -> Any:
    """Scale text and surrounding geometry from original values; wrap mobile rows at larger sizes."""
    if ctrl is None:
        return ctrl

    full = scale
    stack = [(ctrl, full)]
    visited = set()
    while stack:
        node, scale = stack.pop()
        if node is None or id(node) in visited:
            continue
        visited.add(id(node))
        # a dense block (a calendar, a grid) may stop growing earlier than the rest: node._ui_scale_cap
        scale = min(scale, getattr(node, "_ui_scale_cap", None) or scale)
        layout_scale = scale if responsive else 1.0
        icon_scale = 1.0 + (scale - 1.0) * 0.6

        originals = getattr(node, "_ui_scale_originals", None)
        if originals is None:
            originals = {}
            node._ui_scale_originals = originals

        for attr in _UI_SCALE_LAYOUT_ATTRS:
            if hasattr(node, attr):
                original = originals.setdefault(attr, getattr(node, attr))
                setattr(node, attr, _scale_layout_value(original, layout_scale))

        if isinstance(node, ft.Row):
            original_wrap = originals.setdefault("wrap", node.wrap)
            has_expanded_child = any(
                getattr(child, "expand", False) for child in (node.controls or [])
            )
            should_wrap = bool(original_wrap) or (
                responsive
                and scale > 1.0
                and getattr(node, "scroll", None) is None
                and not has_expanded_child
            )
            node.wrap = should_wrap
            if should_wrap and responsive and scale > 1.0 and (node.run_spacing is None or node.run_spacing == 0):
                base_spacing = originals.get("spacing", node.spacing)
                node.run_spacing = _scale_layout_value(base_spacing or 0, layout_scale)

        if isinstance(node, ft.Text):
            original_size = originals.setdefault("size", node.size)
            if isinstance(original_size, (int, float)):
                node.size = (
                    float(original_size)
                    if abs(scale - 1.0) < 1e-3
                    else round(max(9.0, float(original_size) * scale), 1)
                )
            continue

        if isinstance(node, ft.Icon):
            original_size = originals.setdefault("size", node.size)
            if isinstance(original_size, (int, float)):
                node.size = (
                    float(original_size)
                    if abs(scale - 1.0) < 1e-3
                    else round(max(12.0, float(original_size) * icon_scale), 1)
                )
            continue

        if isinstance(node, (ft.TextField, ft.Dropdown)):
            original_size = originals.setdefault("text_size", node.text_size)
            if isinstance(original_size, (int, float)):
                node.text_size = (
                    float(original_size)
                    if abs(scale - 1.0) < 1e-3
                    else round(max(11.0, float(original_size) * scale), 1)
                )
            continue

        if isinstance(node, ft.IconButton):
            original_size = originals.setdefault("icon_size", node.icon_size)
            if isinstance(original_size, (int, float)):
                node.icon_size = (
                    float(original_size)
                    if abs(scale - 1.0) < 1e-3
                    else round(max(12.0, float(original_size) * icon_scale), 1)
                )
            continue

        if isinstance(node, (ft.Divider, ft.ProgressBar)):
            continue

        for attr in ("content", "title", "subtitle", "leading", "trailing", "label"):
            child = getattr(node, attr, None)
            if isinstance(child, ft.BaseControl):
                stack.append((child, scale))
        for attr in ("controls", "actions", "segments"):
            items = getattr(node, attr, None)
            if isinstance(items, (list, tuple)):
                stack.extend((item, scale) for item in items if isinstance(item, ft.BaseControl))

    return ctrl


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
            if user32.GetWindow(hwnd, 4):  # GW_OWNER -> skip owned popups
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

        # SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED
        user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0037)
        return True
    except Exception:
        return False


SETTINGS_SLIDE_MS = 260  # the Settings panel sliding up or down


FAB_BACK_AFTER = 1.2  # seconds after a list stops before the + button returns


def main(page: ft.Page):
    is_mobile = page.platform in (ft.PagePlatform.ANDROID, ft.PagePlatform.IOS)
    root_dir = profiles.storage_root(is_mobile)
    data_mgr = BudgetDataManager(base_dir=profiles.data_dir(root_dir), is_mobile=is_mobile)
    page._budget_root = root_dir
    page._budget_restart = lambda: main(page)
    # a Settings panel left open by a user switch no longer holds the back button
    page._budget_settings_open = False
    page.on_keyboard_event = None
    if getattr(page, "views", None):
        page.views[0].can_pop, page.views[0].on_confirm_pop = True, None
    page._budget_language = lambda: data_mgr.language

    page.padding = 0
    page.spacing = 0
    if not is_mobile:
        try:
            assets_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
            ico_path = os.path.join(assets_dir, "app_icon.ico")
            png_path = os.path.join(assets_dir, "icon.png")
            if os.name == "nt" and os.path.exists(ico_path):
                page.window.icon = ico_path
            elif os.path.exists(png_path):
                page.window.icon = png_path
        except Exception:
            pass

    # UI State
    selected_tab_index = 0
    selected_section = "finance"  # "finance" (5 tabs) or "todo"; finance tab index is kept while in todo
    selected_todo_tab = "list"  # "list" or "calendar" inside the To-Do section
    selected_food_tab = "today"  # "today", "library", "progress" or "body" inside the Food section
    food = Nutrition(data_mgr.base_dir)
    # open where the app was closed
    place = load_place(data_mgr.base_dir)
    if place.get("section") in ("finance", "todo", "food"):
        selected_section = place["section"]
    if place.get("tab") in range(5):
        selected_tab_index = place["tab"]
    if place.get("todo") in ("list", "calendar"):
        selected_todo_tab = place["todo"]
    if place.get("food") in ("today", "library", "progress", "body"):
        selected_food_tab = place["food"]
    search_query = ""
    filter_type = "All"
    filter_necessity = "All Needs/Wants"
    filter_category = "All Categories"
    sort_option = "Newest Date"
    show_filters_panel = False
    tx_day = [""]  # a day picked in the spending calendar; the list then shows that day only
    savings_custom_monthly: Optional[float] = None
    analytics_scope = "month"
    analytics_year: Optional[int] = None

    def t(key: str, **kwargs) -> str:
        return tr_plain(data_mgr.language, key, **kwargs)

    def mt(key: str) -> str:
        entry = MOBILE_UI_STRINGS.get(key, {})
        return entry.get(data_mgr.language) or entry.get("en") or key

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
        return refine_palette(resolve_theme_palette(data_mgr.color_theme, is_effective_dark()))

    def scale_control_tree(ctrl: Any, scale: Optional[float] = None) -> Any:
        s = data_mgr.ui_scale if scale is None else scale
        return _scale_control_tree(ctrl, s, responsive=is_mobile)

    win_titlebar_state: Dict[str, Any] = {"hwnd": None, "args": None, "thread_active": False}

    def sync_windows_titlebar(p: Dict[str, str], is_dark: bool, title_hint: str):
        if is_mobile or sys.platform != "win32" or getattr(page, "web", False):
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

    style_popups(page, lambda: pal(), keyboard=False)  # the keyboard comes up only when a field is tapped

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
        desktop_font = None
        if not is_mobile and sys.platform == "win32" and not getattr(page, "web", False):
            win_build = getattr(sys.getwindowsversion(), "build", 0)
            desktop_font = "Segoe UI Variable Text" if win_build >= 22000 else "Segoe UI"
        # scrolling stays, the bar itself is hidden
        scrollbar = ft.ScrollbarTheme(thickness=0, thumb_visibility=False, track_visibility=False)
        page.theme = ft.Theme(
            color_scheme_seed=light_pal["primary"],
            scaffold_bgcolor=light_pal["bg"],
            card_bgcolor=light_pal["surface"],
            text_theme=build_scaled_text_theme(data_mgr.ui_scale, light_pal["text"]),
            font_family=desktop_font,
            use_material3=True,
            scrollbar_theme=scrollbar,
            **popup_themes(light_pal),
        )
        page.dark_theme = ft.Theme(
            color_scheme_seed=dark_pal["primary"],
            scaffold_bgcolor=dark_pal["bg"],
            card_bgcolor=dark_pal["surface"],
            text_theme=build_scaled_text_theme(data_mgr.ui_scale, dark_pal["text"]),
            font_family=desktop_font,
            use_material3=True,
            scrollbar_theme=scrollbar,
            **popup_themes(dark_pal),
        )
        page.bgcolor = p["bg"]
        page.title = t("app_title")
        sync_windows_titlebar(p, is_effective_dark(), page.title)

    def show_toast(message: str, kind: str = "ok", on_undo: Optional[Callable[[], None]] = None):
        p = pal()
        if kind == "warn":
            bg, fg = p["toast_warn_bg"], p["toast_warn_fg"]
        elif kind == "info":
            bg, fg = p["toast_info_bg"], p["toast_info_fg"]
        elif kind == "error":
            bg, fg = p["danger"], contrast_text_for_bg(p["danger"])
        else:
            bg, fg = p["toast_ok_bg"], p["toast_ok_fg"]

        page.overlay[:] = [
            ctrl for ctrl in page.overlay
            if not (isinstance(ctrl, ft.SnackBar) and not ctrl.open)
        ]
        sb = ft.SnackBar(
            content=ft.Text(
                message,
                size=round(max(11.0, 14.0 * data_mgr.ui_scale), 1),
                color=fg,
                weight=ft.FontWeight.W_500,
            ),
            bgcolor=bg,
            open=True,
            duration=6000 if on_undo else 2600,
            action=ft.SnackBarAction(label=t("btn_undo"), text_color=fg, on_click=lambda _e: on_undo())
            if on_undo else None,
            persist=False,  # one with a button would otherwise stay until pressed
        )
        page.overlay.append(sb)
        page.update()

    def delete_with_undo(do: Callable[[], Any], message: str, refresh: Callable[[], None], kind: str = "warn",
                         photos: Optional[List[str]] = None) -> Any:
        """Delete, say so, and offer to take it back. Returns what ``do`` returned."""
        kept: Dict[str, bytes] = {}
        for name in photos or []:  # their files go with the task, so hold on to them
            try:
                with open(data_mgr.photo_path(name), "rb") as f:
                    kept[name] = f.read()
            except OSError:
                pass
        before = data_mgr.undo_point()
        result = do()
        if not result:
            return result
        after = data_mgr.undo_point()

        def undo() -> None:
            try:
                if not data_mgr.undo(before, after):
                    return
            except BudgetError:
                return  # already told
            for name, raw in kept.items():
                with open(data_mgr.photo_path(name), "wb") as f:
                    f.write(raw)
            refresh()

        refresh()
        show_toast(message, kind=kind, on_undo=undo)
        return result

    def open_sheet(body: ft.Control, max_height: Optional[int] = None, on_dismiss=None):
        """Open a clean native mobile BottomSheet with safe area & keyboard avoidance."""
        sheet, container = bottom_sheet(pal(), scale_control_tree(body), max_height, on_dismiss)
        page.show_dialog(sheet)
        return sheet, container

    def make_pill(text: str, bg: str, fg: str, border_color: Optional[str] = None, on_click=None) -> ft.Container:
        return ft.Container(
            content=ft.Text(text, size=11, weight=ft.FontWeight.W_600, color=fg if fg == "#FFFFFF" else ink(fg)),
            bgcolor=bg,
            border=ft.Border.all(1, border_color) if border_color else None,
            border_radius=8,
            padding=ft.Padding(9, 4, 9, 4),
            on_click=on_click,
        )

    def make_date_field(
        label: str,
        value: str = "",
        placeholder: str = "",
        allow_clear: bool = False,
        help_text: Optional[str] = None,
    ):
        """Build a native calendar-backed date selector for Flet/Android sheets.

        Returns a lightweight handle exposing `.control` (pure ft.Column),
        `.value` (ISO 'YYYY-MM-DD' or ''), `.error` (validation message or None),
        `.set_date(iso_str)`, and `.open_picker()`.
        """
        p = pal()
        lang = data_mgr.language
        ph_text = placeholder or t("cal_pick_date")

        val_txt = ft.Text(
            "",
            size=13,
            weight=ft.FontWeight.W_500,
            color=p["text"],
            expand=True,
        )
        err_txt = ft.Text("", size=11, color=ink(tone("#F43F5E")), visible=False)
        clear_btn = ft.IconButton(
            icon=ft.Icons.CLOSE_ROUNDED,
            icon_size=19,
            icon_color=p["muted"],
            tooltip=t("cal_tip_clear"),
            width=26,
            height=26,
            padding=0,
            visible=False,
        )
        drop_icon = ft.Icon(ft.Icons.ARROW_DROP_DOWN_ROUNDED, size=22, color=icon_color(ft.Icons.ARROW_DROP_DOWN_ROUNDED, p["muted"]))

        box = ft.Container(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.CALENDAR_MONTH_ROUNDED, size=20, color=icon_color(ft.Icons.CALENDAR_MONTH_ROUNDED, p["primary_text"])),
                    val_txt,
                    clear_btn,
                    drop_icon,
                ],
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=p["surface_alt"],
            border=ft.Border.all(1, p["border"]),
            border_radius=10,
            padding=ft.Padding(10, 10, 6, 10),
            ink=True,
        )

        col_ctrl = ft.Column(
            [
                ft.Text(label, size=12, weight=ft.FontWeight.W_500, color=p["muted"]),
                box,
                err_txt,
            ],
            spacing=4,
            tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )

        class _DateFieldHandle:
            def __init__(self, initial_val: str):
                self.control = col_ctrl
                self._value = ""
                self._error: Optional[str] = None
                self.set_date(initial_val, update_ui=False)

            @property
            def value(self) -> str:
                return self._value

            @value.setter
            def value(self, new_val: Optional[str]):
                self.set_date(new_val or "", update_ui=False)

            @property
            def error(self) -> Optional[str]:
                return self._error

            @error.setter
            def error(self, msg: Optional[str]):
                self._error = msg
                if msg:
                    err_txt.value = str(msg)
                    err_txt.visible = True
                    box.border = ft.Border.all(1.5, tone("#F43F5E"))
                else:
                    err_txt.value = ""
                    err_txt.visible = False
                    box.border = ft.Border.all(1, p["border"])

            def set_date(self, iso_val: Optional[str], update_ui: bool = True):
                dt = parse_iso_date(str(iso_val or "").strip())
                self._value = dt.isoformat() if dt is not None else ""
                if dt is not None:
                    val_txt.value = nice_date(lang, dt)
                    val_txt.color = p["text"]
                    val_txt.weight = ft.FontWeight.W_500
                    clear_btn.visible = bool(allow_clear)
                    drop_icon.visible = not bool(allow_clear)
                else:
                    val_txt.value = ph_text
                    val_txt.color = p["muted"]
                    val_txt.weight = ft.FontWeight.NORMAL
                    clear_btn.visible = False
                    drop_icon.visible = True
                if dt is not None and self._error:
                    self.error = None
                if update_ui:
                    page.update()

            def open_picker(self, _e=None):
                day_picker(
                    page, parse_iso_date(self._value) or date.today(), help_text or label,
                    FULL_MONTHS.get(lang, FULL_MONTHS["en"]), SHORT_WEEKDAYS.get(lang, SHORT_WEEKDAYS["en"]), p,
                    t("todo_cal_today"), t("cal_cancel"), lambda day: self.set_date(day.isoformat()),
                    weekend=weekend_text(p), scale=scale_control_tree,
                )

        handle = _DateFieldHandle(value)
        box.on_click = handle.open_picker
        clear_btn.on_click = lambda _e: handle.set_date("", update_ui=True)
        return handle

    def make_paid_toggle_btn(is_paid: bool, on_click=None) -> ft.Container:
        p = pal()
        if is_paid:
            bg = "transparent"
            fg = p["success"]
            border = ft.Border.all(1, ft.Colors.with_opacity(0.4, p["success"]))
            icon = ft.Icons.CHECK_CIRCLE_ROUNDED
            label = t("btn_paid_short")
            tip = t("tip_mark_unpaid")
        else:
            bg = "transparent"
            fg = p["muted"]
            border = ft.Border.all(1, ft.Colors.with_opacity(0.4, p["muted"]))
            icon = ft.Icons.CHECK_BOX_OUTLINE_BLANK_ROUNDED
            label = t("btn_mark_paid_short")
            tip = t("tip_mark_paid")
        return ft.Container(
            content=ft.Row(
                [
                    ft.Icon(icon, size=17, color=fg),
                    ft.Text(label, size=12, weight=ft.FontWeight.BOLD, color=fg),
                ],
                tight=True,
                spacing=4,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=bg,
            border=border,
            border_radius=10,
            padding=ft.Padding(10, 5, 11, 5),
            ink=on_click is not None,
            tooltip=tip if on_click is not None else None,
            on_click=on_click,
        )

    def header_button(icon, on_click, tooltip: Optional[str] = None) -> ft.Container:
        """A small icon button that fits a list header of HEADER_H (an IconButton is 48 px tall)."""
        return ft.Container(
            content=ft.Icon(icon, size=20, color=icon_color(icon)),
            padding=6,
            border_radius=8,
            ink=True,
            tooltip=tooltip,
            on_click=on_click,
        )

    def make_card(
        content: ft.Control,
        padding: Any = 14,
        bgcolor: Optional[str] = None,
        border_color: Optional[str] = None,
        accent_left: Optional[str] = None,
        radius: int = 16,
        margin: Any = None,
        on_click=None,
        border_width: float = 1,
    ) -> ft.Container:
        p = pal()
        bg = bgcolor or p["surface"]
        bc = border_color or p["border"]
        if accent_left:
            # Emphasis by an even outline in the accent and a faint tint. Not a stripe on one side: that drops the
            # rounded corners, and clipping a stripe round made scrolling long lists slower on the phone.
            bg = blend_hex_colors(bg, accent_left, 0.06)
            bc = with_alpha(accent_left, 0.75)
            return ft.Container(
                content=content,
                bgcolor=bg,
                border=ft.Border.all(1.5, bc),
                border_radius=radius,
                padding=padding,
                margin=margin,
                on_click=on_click,
            )
        return ft.Container(
            content=content,
            bgcolor=bg,
            border=ft.Border.all(border_width, bc),
            border_radius=radius,
            padding=padding,
            margin=margin,
            on_click=on_click,
        )

    def active_filter_count() -> int:
        cnt = 0
        if search_query:
            cnt += 1
        if filter_type != "All":
            cnt += 1
        if filter_necessity != "All Needs/Wants":
            cnt += 1
        if filter_category != "All Categories":
            cnt += 1
        if sort_option != "Newest Date":
            cnt += 1
        return cnt

    # Dynamic containers
    view_banner_slot = ft.Container()
    section_switch_slot = ft.Container()
    period_row_slot = ft.Container(visible=False)  # the period and Payday, Finance only
    content_area = ft.Container(expand=True, padding=ft.Padding(14, 10, 14, 0))

    # -----------------------------------------------------------------------
    # App Chrome: Minimal Top Bar, View Mode Banner, Clean 4-Tab Nav, FAB
    # -----------------------------------------------------------------------

    def tight_layout() -> bool:
        """Little room per letter (large UI size or a very narrow screen): side by side becomes stacked."""
        return data_mgr.ui_scale > 1.15 or (page.width or 400) < 350

    def narrow() -> bool:
        return (page.width or 400) < 350

    def big_figure(text: ft.Text) -> ft.Text:
        """A large amount stops growing on a narrow screen, so it stays on one line."""
        if narrow():
            text._ui_scale_cap = 1.0
        return text

    def folder_header_parts(title: ft.Text, figures: List[ft.Control]) -> Dict[str, Any]:
        """A bill folder's header: the figures beside the name, or under it when there is little room."""
        row = ft.Row(figures, spacing=6, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        if tight_layout():
            title.expand = None
            return dict(content=ft.Column([title, row], spacing=2, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                        height=None, padding=ft.Padding(11, 7, 9, 7))
        return dict(
            content=ft.Row([title, row], alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                           vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8),
            height=HEADER_H, alignment=ft.Alignment.CENTER_LEFT, padding=ft.Padding(11, 0, 9, 0))

    def price_under_name(price_items: List[ft.Control], row: ft.Row) -> ft.Control:
        """A card's price column (the last in `row`) moves below on a narrow screen with large text."""
        if not (data_mgr.ui_scale > 1.15 and (page.width or 400) < 400):
            return row
        row.controls.pop()
        return ft.Column([row, ft.Row(price_items, wrap=True, spacing=8, run_spacing=6, alignment=ft.MainAxisAlignment.END)],
                         spacing=8, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def update_fab():
        if getattr(page, "_budget_settings_open", False):  # it would float over the Settings panel
            page.floating_action_button = None
            return
        p = pal()
        fab_fg = contrast_text_for_bg(p["primary"])
        if selected_section == "food":
            page.floating_action_button = None if selected_food_tab != "today" else ft.FloatingActionButton(
                icon=ft.Icons.ADD,
                bgcolor=p["primary"],
                foreground_color=fab_fg,
                tooltip=t("food_quick_add"),
                on_click=lambda e: open_add_food(page, data_mgr, food, p=pal(), t=t, on_changed=refresh_all),
            )
        elif selected_section == "todo":
            page.floating_action_button = None if data_mgr.view_mode else ft.FloatingActionButton(
                icon=ft.Icons.ADD,
                bgcolor=p["primary"],
                foreground_color=fab_fg,
                tooltip=t("todo_add_header"),
                on_click=lambda e: open_todo_sheet(due=todo_ui["cal_selected"] if selected_todo_tab == "calendar" else ""),
            )
        elif selected_tab_index in (3, 4) or (data_mgr.view_mode and (selected_tab_index != 0 or data_mgr.entries_locked)):
            page.floating_action_button = None
        elif selected_tab_index == 1:
            page.floating_action_button = ft.FloatingActionButton(
                icon=ft.Icons.ADD,
                bgcolor=p["primary"],
                foreground_color=fab_fg,
                tooltip=t("btn_add_rec"),
                on_click=lambda e: open_recurring_sheet(),
            )
        elif selected_tab_index == 2:
            page.floating_action_button = ft.FloatingActionButton(
                icon=ft.Icons.ADD,
                bgcolor=p["primary"],
                foreground_color=fab_fg,
                tooltip=t("btn_put_wishlist"),
                on_click=lambda e: open_wishlist_sheet(),
            )
        else:
            page.floating_action_button = ft.FloatingActionButton(
                icon=ft.Icons.ADD,
                bgcolor=p["primary"],
                foreground_color=fab_fg,
                tooltip=t("btn_add_entry"),
                on_click=lambda e: open_transaction_sheet(),
            )

    def on_salary_today_click():
        """One-tap top-bar action: mark today as payday, close current period on yesterday, start new period."""
        if data_mgr.view_mode:
            return
        p = pal()
        lang = data_mgr.language
        today_str = date.today().isoformat()
        ok, info = data_mgr.preview_early_payday(today_str)
        if not ok or not isinstance(info, dict):
            show_toast(str(info), kind="warn")
            return

        if info.get("same_day_initial"):
            msg = t(
                "dlg_early_confirm_initial_same_day",
                new_range=info["new_range"],
                next_payday=nice_date(lang, info["new_planned_next"]),
            )
        else:
            msg = t(
                "dlg_early_confirm_msg",
                close_end=nice_date(lang, info["close_end"]),
                old_range=info["old_range"],
                new_range=info["new_range"],
                next_payday=nice_date(lang, info["new_planned_next"]),
            )
        if info["moved_count"] > 0:
            msg += t(
                "dlg_early_confirm_moved",
                count=info["moved_count"],
                early_date=nice_date(data_mgr.language, info["early_date"]),
            )
        if info.get("carryover", 0.0) > 0:
            msg += t(
                "dlg_early_confirm_carryover",
                cur=data_mgr.currency,
                carryover=f"{info['carryover']:,.2f}",
                new_salary=f"{info['new_salary']:,.2f}",
            )

        # "Did your salary stay the same?" (only when a salary is set)
        ask, read_salary = salary_check.question(p, t, data_mgr.currency, data_mgr.default_salary) if salary_check.wanted(data_mgr) else (None, lambda: None)

        def do_confirm(e2):
            try:
                salary_answer = read_salary()
            except ValueError:
                return  # the field says what is wrong
            page.pop_dialog()
            ok2, res = data_mgr.trigger_early_payday(today_str)
            if ok2 and isinstance(res, tuple):
                salary_check.apply(data_mgr, salary_answer)
                old_r, new_r = res
                if not old_r:
                    toast_txt = t("toast_early_payday_initial_done", new=new_r)
                else:
                    toast_txt = t("toast_early_payday_done", old=old_r, new=new_r)
                if data_mgr.carryover > 0:
                    toast_txt += t(
                        "toast_carryover_suffix",
                        cur=data_mgr.currency,
                        carryover=f"{data_mgr.carryover:,.2f}",
                    )
                show_toast(toast_txt, kind="ok")
            else:
                show_toast(str(res), kind="warn")
            refresh_all()

        dlg = ft.AlertDialog(
            title=heading(ft.Icons.PAYMENTS_OUTLINED, ft.Text(t("dlg_early_confirm_title"), color=p["text"])), scrollable=True,
            bgcolor=p["surface"],
            content=ft.Column([ft.Text(msg, color=p["text"], size=13), *([ask] if ask else [])], spacing=14, tight=True),
            actions=[
                ft.TextButton(content=ft.Text(t("mc_btn_cancel")), on_click=lambda e2: page.pop_dialog()),
                ft.FilledButton(
                    content=ft.Text(t("period_early_btn")),
                    bgcolor=tone("#10B981"),
                    color=contrast_text_for_bg(tone("#10B981")),
                    on_click=do_confirm,
                ),
            ],
        )
        page.show_dialog(dlg)

    def fit_nav_labels():
        """Bottom tab names stay on one line: a long word or a large UI size would break it in the middle."""
        bar = page.navigation_bar
        names = [d.label for d in bar.destinations]
        slot = (page.width or 400) / len(names)
        size = fit_text_size(max(len(n) for n in names), slot - 4, 12 * min(data_mgr.ui_scale, 1.15))
        theme = ft.NavigationBarTheme(label_text_style=ft.TextStyle(size=size, weight=ft.FontWeight.W_500))
        for t_ in (page.theme, page.dark_theme):
            if t_ is not None:
                t_.navigation_bar_theme = theme

    def update_chrome():
        nonlocal selected_section
        if selected_section == "food" and not food.enabled:
            selected_section = "finance"
        p = pal()
        period_lbl = data_mgr.format_period(compact=True)
        month_text = (
            f"{period_lbl}{t('mode_archive')}"
            if data_mgr.view_mode
            else period_lbl
        )
        month_selector = ft.Container(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.INSERT_CHART_OUTLINED_ROUNDED, size=18, color=icon_color(ft.Icons.INSERT_CHART_OUTLINED_ROUNDED)),
                    ft.Text(month_text, size=13, weight=ft.FontWeight.BOLD, color=p["text"], expand=True,
                            max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                    ft.Icon(ft.Icons.KEYBOARD_ARROW_DOWN_ROUNDED, size=19, color=icon_color(ft.Icons.KEYBOARD_ARROW_DOWN_ROUNDED, p["muted"])),
                ],
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            expand=True,
            bgcolor=p["surface_alt"],
            border=ft.Border.all(1, p["border"]),
            border_radius=10,
            padding=ft.Padding(10, 0, 6, 0),
            height=36,
            alignment=ft.Alignment.CENTER,
            ink=True,
            on_click=lambda e: open_month_picker_sheet(),
        )

        if (page.width or 400) < 350:
            month_selector.content.controls.pop(0)  # the chart icon: the dates need the room
        bar_scale = min(data_mgr.ui_scale, 1.15)
        sync_btn = sync_ui.bar_button(page, p, t, color=p["text"])
        # little room next to the period: only the person's colour, not the name
        users_btn = users_ui.bar_button(page, p, t, color=p["text"], size=26, show_name=False)
        bell_btn = inbox_ui.bell(page, data_mgr, t, p, reminder_actions, color=p["text"], size=22)
        if sync_btn:  # narrower than usual, so the logo keeps its place
            sync_btn.width, sync_btn.padding = 36, 0
        money = selected_section == "finance"  # the period and Payday mean nothing to the other sections
        logo_size = 30  # the same on every tab, so the picture does not jump when you switch
        # The letters sit above the middle of their picture (the "y" hangs below): lower it so the letters, not
        # the picture, line up with the triangle. A margin above a centred item moves it by half its size.
        name_mark = ft.Container(content=wordmark(p, 28), margin=ft.Margin(0, 0.206 * 28, 0, 0))
        title_items: List[ft.Control] = [logo_mark(logo_size), name_mark]  # the same on every tab

        # The period and Payday sit in their own row under the section switch: in the top bar they pushed the name
        # out, and long translations or a large UI size had no room there.
        period_items: List[ft.Control] = [month_selector]
        if money and not data_mgr.view_mode:
            fg = contrast_text_for_bg(p["primary"])
            period_items.append(ft.Container(
                content=_salary_today_content(t("btn_salary_today"), False, fg),
                bgcolor=p["primary"],
                border_radius=10,
                padding=ft.Padding(14, 0, 14, 0),
                height=36,
                alignment=ft.Alignment.CENTER,
                ink=True,
                tooltip=t("tip_salary_today"),
                on_click=lambda e: on_salary_today_click(),
            ))
        period_row_slot.visible = money
        period_row_slot.content = scale_control_tree(
            ft.Container(content=ft.Row(period_items, spacing=8), margin=ft.Margin(14, 8, 14, 0)), bar_scale
        ) if money else None

        page.appbar = ft.AppBar(
            title=ft.Row(
                title_items,
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            center_title=False,
            title_spacing=10,
            actions=[
                bell_btn,
                *([sync_btn] if sync_btn else []),
                *([users_btn] if users_btn else []),
                ft.IconButton(
                    icon=ft.Icons.TUNE_ROUNDED,
                    icon_color=p["text"],
                    tooltip=t("tip_settings"),
                    on_click=lambda e: open_settings_sheet(),
                ),
            ],
            bgcolor=p["bg"],
            elevation=0,
            elevation_on_scroll=0,  # Material tints the bar once something scrolls under it
            toolbar_height=64 if is_mobile else None,
        )
        scale_control_tree(page.appbar, bar_scale)
        for node in (page.appbar.title, *title_items):
            node.wrap = False

        if data_mgr.view_mode:
            editing_now = past_edit_ui.editing(data_mgr)
            edit_btns = past_edit_ui.edit_buttons(
                page, data_mgr, t, p, fmt_money, on_changed=refresh_all, on_locked=on_past_locked, on_saved=on_past_saved)
            banner_fg = p["danger_text"] if editing_now else p["toast_warn_fg"]
            banner_row = ft.Row(
                [
                    ft.Icon(ft.Icons.EDIT_OUTLINED if editing_now else ft.Icons.VISIBILITY_OUTLINED, size=22, color=banner_fg),
                    ft.Text(
                        past_edit_ui.banner_text(data_mgr, t) or t("view_banner_short"),
                        size=12,
                        weight=ft.FontWeight.W_600,
                        color=banner_fg,
                        expand=True,
                    ),
                    *([] if editing_now else [ft.FilledButton(
                        content=ft.Text(t("btn_back_current"), size=11),
                        bgcolor=p["warning_btn"],
                        color=contrast_text_for_bg(p["warning_btn"]),
                        on_click=lambda e: return_to_current_month(),
                    )]),
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
            view_banner_slot.visible = True
            view_banner_slot.content = scale_control_tree(
                ft.Container(
                    bgcolor=ft.Colors.with_opacity(0.16, p["danger"]) if editing_now else p["toast_warn_bg"],
                    border=ft.Border.only(bottom=ft.BorderSide(1, p["danger"] if editing_now else p["warning"])),
                    padding=ft.Padding(14, 8, 14, 8),
                    content=ft.Column(
                        [banner_row, *([ft.Row(edit_btns, alignment=ft.MainAxisAlignment.END, spacing=8)] if edit_btns else [])],
                        spacing=6,
                        tight=True,
                    ),
                )
            )
        else:
            view_banner_slot.visible = False
            view_banner_slot.content = None

        nav_home, nav_bills, nav_impulse, nav_savings, nav_analytics = get_nav_labels(data_mgr.language)
        page.navigation_bar = ft.NavigationBar(
            bgcolor=p["surface"],
            indicator_color=ft.Colors.with_opacity(0.16, p["primary"]),
            destinations=[
                ft.NavigationBarDestination(
                    icon=colored_icon(ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED),
                    selected_icon=colored_icon(ft.Icons.ACCOUNT_BALANCE_WALLET),
                    label=nav_home,
                ),
                ft.NavigationBarDestination(
                    icon=colored_icon(ft.Icons.EVENT_REPEAT_OUTLINED),
                    selected_icon=colored_icon(ft.Icons.EVENT_REPEAT),
                    label=nav_bills,
                ),
                ft.NavigationBarDestination(
                    icon=colored_icon(ft.Icons.SHIELD_OUTLINED),
                    selected_icon=colored_icon(ft.Icons.SHIELD),
                    label=nav_impulse,
                ),
                ft.NavigationBarDestination(
                    icon=colored_icon(ft.Icons.SAVINGS_OUTLINED),
                    selected_icon=colored_icon(ft.Icons.SAVINGS),
                    label=nav_savings,
                ),
                ft.NavigationBarDestination(
                    icon=colored_icon(ft.Icons.INSIGHTS_OUTLINED),
                    selected_icon=colored_icon(ft.Icons.INSIGHTS),
                    label=nav_analytics,
                ),
            ],
            selected_index=selected_tab_index,
            on_change=on_nav_change,
        )
        scale_control_tree(page.navigation_bar)
        if selected_section == "food":
            page.navigation_bar = ft.NavigationBar(
                bgcolor=p["surface"],
                indicator_color=ft.Colors.with_opacity(0.16, p["primary"]),
                destinations=[
                    ft.NavigationBarDestination(icon=colored_icon(ft.Icons.TODAY_OUTLINED), selected_icon=colored_icon(ft.Icons.TODAY), label=t("food_tab_today")),
                    ft.NavigationBarDestination(icon=colored_icon(ft.Icons.MENU_BOOK_OUTLINED), selected_icon=colored_icon(ft.Icons.MENU_BOOK), label=t("food_tab_library")),
                    ft.NavigationBarDestination(icon=colored_icon(ft.Icons.TRENDING_UP_OUTLINED), selected_icon=colored_icon(ft.Icons.TRENDING_UP), label=t("food_tab_progress")),
                    ft.NavigationBarDestination(icon=colored_icon(ft.Icons.MONITOR_WEIGHT_OUTLINED), selected_icon=colored_icon(ft.Icons.MONITOR_WEIGHT), label=t("food_tab_body")),
                ],
                selected_index=("today", "library", "progress", "body").index(selected_food_tab),
                on_change=on_food_nav_change,
            )
            scale_control_tree(page.navigation_bar)
        if selected_section == "todo":
            # To-Do has its own two bottom tabs; Finance's selected tab is remembered separately.
            page.navigation_bar = ft.NavigationBar(
                bgcolor=p["surface"],
                indicator_color=ft.Colors.with_opacity(0.16, p["primary"]),
                destinations=[
                    ft.NavigationBarDestination(icon=colored_icon(ft.Icons.CHECKLIST_OUTLINED), selected_icon=colored_icon(ft.Icons.CHECKLIST), label=t("todo_list_tab")),
                    ft.NavigationBarDestination(icon=colored_icon(ft.Icons.CALENDAR_MONTH_OUTLINED), selected_icon=colored_icon(ft.Icons.CALENDAR_MONTH), label=t("todo_cal_tab")),
                ],
                selected_index=1 if selected_todo_tab == "calendar" else 0,
                on_change=on_todo_nav_change,
            )
            scale_control_tree(page.navigation_bar)
        fit_nav_labels()
        build_section_switch()
        update_fab()

    scrolled = {"at": None, "travel": 0.0, "turn": 0}  # where the list was, how far it went one way

    def show_fab(on: bool) -> None:
        fab = page.floating_action_button
        if fab is not None and fab.visible != on:
            fab.visible = on
            try:
                fab.update()
            except Exception:
                pass  # not on the page (any more)

    async def show_fab_later(turn: int) -> None:
        await asyncio.sleep(FAB_BACK_AFTER)
        if scrolled["turn"] == turn:  # nothing has scrolled since
            show_fab(True)

    def on_list_scroll(e) -> None:
        """The + button steps aside on the way down and returns on the way up, or a moment after the list stops."""
        kind, at = str(getattr(e, "event_type", "")).lower(), getattr(e, "pixels", None)
        scrolled["turn"] += 1
        # Measured from where the list was: the steps between two reports are often only a pixel or two
        moved = at - scrolled["at"] if at is not None and scrolled["at"] is not None else getattr(e, "scroll_delta", None) or 0
        scrolled["at"] = at
        if "start" not in kind:
            if moved * scrolled["travel"] < 0:
                scrolled["travel"] = 0.0
            scrolled["travel"] += moved
            if abs(scrolled["travel"]) > 8:
                show_fab(scrolled["travel"] < 0)
        if "end" in kind:
            page.run_task(show_fab_later, scrolled["turn"])

    def watch_scrolling(node: Any) -> None:
        if isinstance(node, (ft.Column, ft.ListView)) and getattr(node, "scroll", None) is not None \
                or isinstance(node, ft.ListView):
            old = node.on_scroll
            if not getattr(old, "_budget_watching", False):
                def both(e, old=old):
                    on_list_scroll(e)
                    if old is not None:
                        old(e)

                both._budget_watching = True
                node.on_scroll, node.scroll_interval = both, 50
        for child in [*(getattr(node, "controls", None) or []), getattr(node, "content", None)]:
            if isinstance(child, ft.Control):
                watch_scrolling(child)

    def swipe(e) -> None:
        """A sideways swipe moves to the next tab of the section that is open."""
        speed = getattr(e, "primary_velocity", None) or 0
        bar = page.navigation_bar
        if abs(speed) < 300 or bar is None:
            return
        step = -1 if speed > 0 else 1
        here = bar.selected_index or 0
        there = here + step
        if not 0 <= there < len(bar.destinations):
            return
        bar.selected_index = there
        bar.on_change(ft.ControlEvent(name="change", control=bar, data=str(there)))

    TX_PAGE_SIZE = 40
    SAV_PAGE_SIZE = 40
    tab_cache: Dict[int, ft.Control] = {}
    live_views: Dict[int, ft.Control] = {}  # the view last shown per tab: redrawn in place to keep its scroll position
    impulse_built_at: List[float] = [0.0]
    search_debounce_state: Dict[str, Any] = {"timer": None, "gen": 0}

    def cancel_search_debounce():
        t_obj = search_debounce_state.get("timer")
        if t_obj is not None:
            try:
                t_obj.cancel()
            except Exception:
                pass
            search_debounce_state["timer"] = None
        search_debounce_state["gen"] = search_debounce_state.get("gen", 0) + 1

    def remember_place():
        now = {"section": selected_section, "tab": selected_tab_index, "todo": selected_todo_tab, "food": selected_food_tab}
        if now != place:
            place.clear()
            place.update(now)
            save_place(data_mgr.base_dir, now)

    def render_active_tab(force: bool = True):
        remember_place()  # every tab switch comes through here
        show_fab(True)
        scrolled.update(at=None, travel=0.0)
        key = (6 if selected_todo_tab == "calendar" else 5) if selected_section == "todo" else selected_tab_index
        if selected_section == "food":
            key = 7 + ("today", "library", "progress", "body").index(selected_food_tab)
        if not force and key in tab_cache:
            if (
                key != 2
                or not data_mgr.wishlist
                or (time.monotonic() - impulse_built_at[0]) < 30.0
            ):
                content_area.content = tab_cache[key]
                return

        reminders.sync(page, data_mgr, t)
        shown = live_views.get(key)
        on_screen = shown is not None and content_area.content is shown  # a redraw, not a tab switch
        if key == 5 and on_screen and todo_live["list"] is not None:
            refill_todo_list()
            tab_cache[key] = shown
            return
        if key >= 7:
            view = build_food_view(page, data_mgr, food, selected_food_tab, p=pal(), t=t, on_changed=refresh_all, mobile=True)
        elif key == 5:
            view = build_todo_view()
        elif key == 6:
            view = build_todo_calendar_view()
        elif key == 0:
            view = build_home_view()
        elif key == 1:
            view = build_recurring_view()
        elif key == 2:
            view = build_impulse_view()
            impulse_built_at[0] = time.monotonic()
        elif key == 3:
            view = build_savings_view()
        else:
            view = build_analytics_view()
        scaled = scale_control_tree(view)
        if on_screen and keep_scroll(shown, scaled):
            tab_cache[key] = shown
            watch_scrolling(shown)
            return
        watch_scrolling(scaled)
        tab_cache[key] = live_views[key] = scaled
        content_area.content = scaled

    def refresh_all():
        cancel_search_debounce()
        food.reload()  # a restored backup replaces the file
        tell_set_aside(page, food, t)
        tab_cache.clear()
        rollover = data_mgr.check_month_rollover() or data_mgr.rollover_notice
        data_mgr.rollover_notice = None
        apply_page_theme()
        update_chrome()
        render_active_tab(force=True)
        page.update()
        if rollover:
            announce_new_period(*rollover)

    def on_past_locked():
        refresh_all()
        show_toast(past_edit_ui.locked_note(data_mgr, t), kind="info")

    def on_past_saved():
        refresh_all()
        show_toast(t("past_saved_toast"), kind="info")

    def announce_new_period(old_m: str, new_m: str):
        """Payday passed and a new period started by itself: ask whether the salary stayed the same."""
        if salary_check.wanted(data_mgr):
            salary_check.ask_after_rollover(page, pal(), t, data_mgr, old_m, new_m, refresh_all)
        else:
            show_toast(t("dlg_new_month_msg", old=old_m, new=new_m), kind="info")

    def switch_to_tab(new_idx: int):
        nonlocal selected_tab_index
        if new_idx == selected_tab_index:
            return
        cancel_search_debounce()
        selected_tab_index = new_idx
        if page.navigation_bar is not None:
            page.navigation_bar.selected_index = selected_tab_index
        update_fab()
        render_active_tab(force=False)
        page.update()

    def on_nav_change(e):
        switch_to_tab(e.control.selected_index)

    # -----------------------------------------------------------------------
    # To-Do section (top-level sibling of the Finance tabs): List + Calendar
    # -----------------------------------------------------------------------

    todo_ui: Dict[str, Any] = {
        "open_collapsed": False,
        "view": "open",  # which tasks the list shows: "open" or "done"
        "folder": None,  # folder picked in the strip above the list: None = all, "" = no folder
        "done_collapsed": False,
        "cal_year": date.today().year,
        "cal_month": date.today().month,
        "cal_selected": date.today().isoformat(),
    }

    def reset_week():
        """The calories chart opens on the current week again after switching tabs."""
        if food.week:
            food.week = 0
            tab_cache.pop(9, None)

    def switch_section(key: str):
        nonlocal selected_section
        if key == selected_section:
            return
        cancel_search_debounce()
        reset_week()
        selected_section = key  # Finance keeps its own selected_tab_index, so it is restored on return
        update_chrome()
        render_active_tab(force=False)
        page.update()

    def on_todo_nav_change(e):
        nonlocal selected_todo_tab
        new_tab = "calendar" if e.control.selected_index == 1 else "list"
        if new_tab == selected_todo_tab:
            return
        selected_todo_tab = new_tab
        update_fab()
        render_active_tab(force=False)
        page.update()

    def on_food_nav_change(e):
        nonlocal selected_food_tab
        new_tab = ("today", "library", "progress", "body")[e.control.selected_index]
        if new_tab == selected_food_tab:
            return
        reset_week()
        selected_food_tab = new_tab
        update_fab()
        render_active_tab(force=True)
        page.update()

    def build_section_switch():
        p = pal()
        open_cnt = sum(1 for x in data_mgr.todo_tasks if not x.get("done"))
        todo_label = f"{t('todo_sec_todo')} ({open_cnt})" if open_cnt else t("todo_sec_todo")

        entries = [
            ("finance", ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED, t("todo_sec_finance")),
            ("todo", ft.Icons.CHECKLIST_ROUNDED, todo_label),
            *([("food", ft.Icons.RESTAURANT_ROUNDED, t("food_section"))] if food.enabled else []),
        ]
        # The labels never wrap or lose letters: each pill gets room by the length of its label, the icons go when
        # there is no room for them, and only then the text gets smaller.
        scale = min(data_mgr.ui_scale, 1.15)
        size = 13 * scale
        chars = sum(len(label) for _, _, label in entries)
        room = (page.width or 400) - 28 - 8 - 3 * (len(entries) - 1) - 8 * len(entries)
        icons = chars * _LETTER_W * size + len(entries) * (20 + 4) <= room
        size = fit_text_size(chars, room - (len(entries) * 24 if icons else 0), size)

        def pill(key: str, icon: Any, label: str) -> ft.Control:
            active = selected_section == key
            fg = contrast_text_for_bg(p["primary"]) if active else p["text"]
            return ft.Container(
                expand=len(label) + (4 if icons else 1),
                bgcolor=p["primary"] if active else "transparent",
                border_radius=8,
                padding=ft.Padding(4, 8, 4, 8),
                ink=True,
                on_click=lambda e, k=key: switch_section(k),
                content=ft.Row(
                    [
                        *([ft.Icon(icon, size=20, color=fg)] if icons else []),
                        ft.Text(label, size=size, weight=ft.FontWeight.BOLD if active else ft.FontWeight.W_500,
                                color=fg, max_lines=1, no_wrap=True),
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=4,
                ),
            )

        section_switch_slot.content = ft.Container(
            bgcolor=p["surface_alt"],
            border=ft.Border.all(1, p["border"]),
            border_radius=10,
            padding=3,
            margin=ft.Margin(14, 2, 14, 0),
            content=ft.Row([pill(*entry) for entry in entries], spacing=3),
        )

    def on_toggle_todo(task_id: int):
        if data_mgr.view_mode:
            return
        res = data_mgr.toggle_todo(task_id)
        if res is None:
            return
        title = res["task"].get("title", "")
        if res["charged"] > 0:
            show_toast(t("todo_toast_charged", desc=title, amount=fmt_money(res["charged"])), kind="info")
        elif res["refunded"] > 0:
            show_toast(t("todo_toast_refunded", desc=title, amount=fmt_money(res["refunded"])), kind="info")
        elif res["entry_kept"]:
            show_toast(t("todo_toast_kept"), kind="warn")
        refresh_todo_in_place()

    def reminder_done(task_id: int):
        on_toggle_todo(task_id)
        refresh_all()

    def reminder_open(task_id: int):
        task = next((x for x in data_mgr.todo_tasks if x.get("id") == task_id), None)
        switch_section("todo")
        if task is not None:
            open_todo_view_sheet(task_id)

    def reminder_food(view: str):
        nonlocal selected_section, selected_food_tab
        if not food.enabled:
            return
        reset_week()
        selected_section, selected_food_tab = "food", view
        update_chrome()
        render_active_tab(force=True)
        page.update()

    def reminder_money(tab: int):
        switch_section("finance")
        switch_to_tab(tab)

    reminder_actions = reminders.Actions(
        done=reminder_done, open=reminder_open, changed=lambda: refresh_all(), open_food=reminder_food,
        open_money=reminder_money, open_todo=lambda: switch_section("todo"),
        moved=lambda: show_toast(t("rem_moved"), kind="info"),
    )

    def confirm_delete_todo(task: Dict[str, Any]):
        p = pal()
        paid_note = t("todo_del_paid_note") if task.get("done") and float(task.get("amount", 0) or 0) > 0 else ""

        def do_delete(e):
            page.pop_dialog()
            delete_with_undo(lambda: data_mgr.delete_todo(task["id"]), t("todo_toast_deleted"), refresh_todo_in_place,
                             photos=task.get("photos"))

        page.show_dialog(
            ft.AlertDialog(
                title=heading(ft.Icons.DELETE_OUTLINE_ROUNDED, ft.Text(t("todo_del_title"), color=p["text"])),
                bgcolor=p["surface"],
                content=ft.Text(t("todo_del_msg", title=task.get("title", "")) + (" " + paid_note if paid_note else ""), color=p["text"]),
                actions=[
                    ft.TextButton(content=ft.Text(t("todo_btn_cancel")), on_click=lambda e: page.pop_dialog()),
                    ft.FilledButton(content=ft.Text(t("btn_delete")), bgcolor=p["danger"], color=contrast_text_for_bg(p["danger"]), on_click=do_delete),
                ],
            )
        )

    def show_photo_large(raw: bytes) -> None:
        page.show_dialog(ft.AlertDialog(
            bgcolor=pal()["surface"], content_padding=8,
            content=ft.Image(src=raw, fit=ft.BoxFit.CONTAIN, width=min(page.width or 400, 520) - 60, border_radius=10),
            actions=[ft.TextButton(content=ft.Text(t("sync_tip_close")), on_click=lambda _e: page.pop_dialog())],
        ))

    def read_photo(name: str) -> Optional[bytes]:
        try:
            with open(data_mgr.photo_path(name), "rb") as fh:
                return fh.read()
        except OSError:
            return None  # a task that came from another device: the picture did not

    def open_todo_view_sheet(task_id: int) -> None:
        """What a task holds, read only: tapping a task shows this, and Edit leads on to the form."""
        task = next((x for x in data_mgr.todo_tasks if x.get("id") == task_id), None)
        if task is None:
            return
        p = pal()
        lang = data_mgr.language
        today = date.today()
        done = bool(task.get("done"))
        amount = float(task.get("amount", 0.0) or 0.0)
        mode = task.get("pay_mode", TODO_PAY_NONE)
        due_dt = parse_iso_date(task.get("due_date", ""))
        overdue = bool(due_dt and not done and due_dt < today)

        def info(icon: str, label: str, body: ft.Control) -> ft.Control:
            return ft.Row([
                ft.Container(content=ft.Icon(icon, size=18, color=p["primary_text"]), width=34, height=34, border_radius=10,
                             bgcolor=ft.Colors.with_opacity(0.14, p["primary"]), alignment=ft.Alignment.CENTER),
                ft.Column([ft.Text(label, size=11, color=p["muted"]), body], spacing=1, expand=True, tight=True),
            ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.START)

        def words(text: str, color: Optional[str] = None, bold: bool = False) -> ft.Text:
            return ft.Text(text, size=14, color=color or p["text"], weight=ft.FontWeight.W_600 if bold else None, selectable=True)

        rows: List[ft.Control] = []
        state = t("todo_view_done", date=nice_date(lang, task["done_date"])) if done and task.get("done_date") else t("todo_view_done_plain" if done else "todo_view_open")
        rows.append(info(ft.Icons.CHECK_CIRCLE_OUTLINE_ROUNDED if done else ft.Icons.RADIO_BUTTON_UNCHECKED_ROUNDED, t("todo_view_status"),
                         words(state, p["success_text"] if done else None, True)))
        if due_dt:
            span = span_of(task)
            when = (f"{nice_date(lang, span[0])} → {nice_date(lang, due_dt)}" if span else nice_date(lang, due_dt))
            rows.append(info(ft.Icons.EVENT_BUSY_ROUNDED if overdue else ft.Icons.EVENT_ROUNDED, t("todo_lbl_due"),
                             words(when + (" · " + t("todo_view_overdue") if overdue else ""), p["danger_text"] if overdue else None)))
        notify_dt = parse_iso_date(task.get("notify_date", ""))
        if notify_dt:
            rows.append(info(ft.Icons.NOTIFICATIONS_ACTIVE_OUTLINED, t("todo_chip_remind"),
                             words(f"{nice_date(lang, notify_dt)} {task.get('notify_time', '')}".strip())))
        folder = str(task.get("folder", "") or "")
        if folder:
            emoji = data_mgr.folder_emoji("todo", folder)
            rows.append(info(ft.Icons.FOLDER_OUTLINED, t("todo_lbl_folder"), words(f"{emoji} {folder}".strip())))
        if amount > 0:
            how = {TODO_PAY_SCHEDULED: t("todo_view_pay_scheduled"), TODO_PAY_ON_COMPLETE: t("todo_badge_complete")}.get(mode, "")
            if done and mode == TODO_PAY_SCHEDULED:
                how = t("todo_badge_paid")
            elif done and mode == TODO_PAY_ON_COMPLETE:
                how = t("todo_badge_spent")
            rows.append(info(ft.Icons.PAYMENTS_OUTLINED, t("todo_view_price"), words(fmt_money(amount) + (f" · {how}" if how else ""), bold=True)))
        note = str(task.get("note", "") or "").strip()
        if note:
            rows.append(info(ft.Icons.NOTES_ROUNDED, t("todo_view_note"), words(note)))
        subs = task.get("subtasks") or []
        if subs:
            lines: List[ft.Control] = []
            for sub in subs:
                sub_done = bool(sub.get("done"))
                price = float(sub.get("price", 0) or 0)
                lines.append(ft.Row([
                    ft.Icon(ft.Icons.CHECK_BOX_OUTLINED if sub_done else ft.Icons.CHECK_BOX_OUTLINE_BLANK_ROUNDED, size=18,
                            color=p["success"] if sub_done else p["muted"]),
                    ft.Text(str(sub.get("title", "")), size=14, color=p["muted"] if sub_done else p["text"], expand=True,
                            style=ft.TextStyle(decoration=ft.TextDecoration.LINE_THROUGH) if sub_done else None),
                    *([ft.Text(fmt_money(price), size=12, color=p["muted"])] if price > 0 else []),
                ], spacing=8))
            rows.append(info(ft.Icons.CHECKLIST_ROUNDED, t("todo_subtasks"), ft.Column(lines, spacing=4, tight=True)))
        names = clean_photos(task.get("photos"))
        if names:
            tiles: List[ft.Control] = []
            for name in names:
                raw = read_photo(name)
                tiles.append(
                    ft.Container(ft.Image(src=raw, fit=ft.BoxFit.COVER, width=84, height=84, border_radius=12, cache_width=240),
                                 ink=True, border_radius=12, on_click=lambda e, r=raw: show_photo_large(r)) if raw is not None else
                    ft.Container(width=84, height=84, border_radius=12, bgcolor=p["surface_alt"], alignment=ft.Alignment.CENTER,
                                 border=ft.Border.all(1, p["border"]), tooltip=t("todo_photo_missing"),
                                 content=ft.Icon(ft.Icons.IMAGE_NOT_SUPPORTED_OUTLINED, color=p["muted"], size=28)))
            rows.append(info(ft.Icons.PHOTO_CAMERA_OUTLINED, t("todo_chip_photos"), ft.Row(tiles, spacing=8, run_spacing=8, wrap=True)))
        created = parse_iso_date(task.get("created", ""))
        if created:
            rows.append(ft.Text(t("todo_view_created", date=nice_date(lang, created)), size=11, color=p["muted"]))

        def edit_it(_e=None):
            page.pop_dialog()
            open_todo_sheet(next(x for x in data_mgr.todo_tasks if x.get("id") == task_id))

        open_sheet(ft.Column([
            heading(ft.Icons.CHECKLIST_ROUNDED, ft.Text(str(task.get("title", "")), size=18, weight=ft.FontWeight.BOLD, color=p["text"])),
            *rows,
            *([ft.FilledButton(content=ft.Text(t("todo_view_edit"), size=14, weight=ft.FontWeight.W_600), icon=ft.Icons.EDIT_OUTLINED,
                               bgcolor=p["primary"], color=contrast_text_for_bg(p["primary"]), height=48, on_click=edit_it)]
              if not data_mgr.view_mode else []),
        ], scroll=ft.ScrollMode.ADAPTIVE, spacing=14, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH))

    def open_todo_sheet(task: Optional[Dict[str, Any]] = None, due: str = "", start: str = ""):
        if data_mgr.view_mode:
            return
        p = pal()
        cur = data_mgr.currency
        is_edit = task is not None
        locked = bool(task and task.get("done"))  # money settings are fixed once completed
        due_locked = bool(locked and task and task.get("pay_mode") == TODO_PAY_SCHEDULED)
        init_amt = float(task.get("amount", 0.0) or 0.0) if task else 0.0

        # A new task opens with the keyboard on the title, the one thing every task needs.
        title_in = ft.TextField(label=t("todo_lbl_title"), hint_text=t("todo_ph_title"), value=task.get("title", "") if task else "",
                                autofocus=not is_edit, data=KEEP_FOCUS, capitalization=ft.TextCapitalization.SENTENCES)
        amount_in = ft.TextField(
            label=t("todo_chip_price", cur=cur),
            value=f"{init_amt:.2f}" if init_amt > 0 else "",
            keyboard_type=ft.KeyboardType.NUMBER,
            disabled=locked,
        )
        start_in = make_date_field(
            label=t("todo_ph_start"),
            value=task.get("start_date", "") if task else start,
            placeholder=t("todo_ph_start"),
            allow_clear=not due_locked,
        )
        due_in = make_date_field(
            label=t("todo_ph_due"),
            value=(task.get("due_date") if task and task.get("due_date") else due),
            placeholder=t("todo_ph_due"),
            allow_clear=not due_locked,
        )
        hint = ft.Text(t("todo_hint_money"), size=12, color=p["muted"], visible=init_amt > 0)
        has_notify = bool(task and task.get("notify_date"))
        notify_date_in = make_date_field(
            label=t("todo_lbl_notify_date"),
            value=task.get("notify_date", "") if task else "",
            placeholder=t("todo_lbl_notify_date"),
        )
        notify_time_in = TimeField(
            page, p, label=t("todo_lbl_notify_time"), lang=data_mgr.language,
            value=(task.get("notify_time") if has_notify else data_mgr.reminder_time),
            cancel=t("cal_cancel"), confirm=t("cal_confirm"),
        )
        # The boxes say what they are: no second label above them.
        for field_col in (start_in.control, due_in.control, notify_date_in.control, notify_time_in.control):
            field_col.controls[0].visible = False
        notify_date_in.control.expand = notify_time_in.control.expand = True
        notify_box = ft.Row([notify_date_in.control, notify_time_in.control], spacing=8,
                            vertical_alignment=ft.CrossAxisAlignment.START)
        has_folder = bool(task and task.get("folder") in data_mgr.todo_folders)
        folder_dd = ft.Dropdown(
            label=t("todo_lbl_folder"),
            value=(task.get("folder") if has_folder else "-"),
            options=[ft.DropdownOption(key="-", text=t("todo_no_folder"))] + [ft.DropdownOption(key=f, text=f) for f in data_mgr.todo_folders]
            + [ft.DropdownOption(key="+", text=t("todo_new_folder_opt"))],
        )
        new_folder_in = ft.TextField(label=t("todo_ph_folder_name"), visible=False, capitalization=ft.TextCapitalization.SENTENCES)

        def folder_chosen(_e=None):
            new_folder_in.visible = folder_dd.value == "+"
            page.update()

        folder_dd.on_select = folder_chosen
        note_in = ft.TextField(label=t("todo_lbl_note"), value=task.get("note", "") if task else "", multiline=True,
                               min_lines=1, max_lines=3, dense=True)
        subs = SubtaskEditor(
            p, {"items": [dict(x) for x in (task or {}).get("subtasks", [])], "new": ""}, add_label=t("todo_add_subtask"),
            field=lambda **kw: ft.TextField(dense=True, capitalization=ft.TextCapitalization.SENTENCES, **kw),
            style=scale_control_tree,
            keep_keyboard=True, added=lambda: follow_new_subtask(),
        )

        async def follow_new_subtask():
            await asyncio.sleep(0.1)  # after the new row is laid out
            await form.scroll_to(delta=54 * data_mgr.ui_scale, duration=120)  # one row

        # Pictures: each is kept in task_photos as soon as it is picked. One picked here and taken off again goes at
        # once; one that belonged to the task goes when the task is saved. Closing the sheet without saving drops
        # what was picked in it.
        photos: List[str] = list(clean_photos((task or {}).get("photos")))
        picked_here: List[str] = []
        saved_ok = {"v": False}
        photo_bytes: Dict[str, Optional[bytes]] = {}
        photo_box = ft.Column([], spacing=8, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        def photo_data(name: str) -> Optional[bytes]:
            if name not in photo_bytes:
                photo_bytes[name] = read_photo(name)
            return photo_bytes[name]

        def view_photo(name: str):
            raw = photo_data(name)
            if raw is not None:
                show_photo_large(raw)

        def drop_photo(name: str):
            photos.remove(name)
            if name in picked_here:  # never saved on a task: nothing else uses it
                picked_here.remove(name)
                data_mgr.delete_photo_files([name])
            paint_photos()
            page.update()

        def paint_photos():
            tiles: List[ft.Control] = []
            for name in photos:
                raw = photo_data(name)
                face: ft.Control = (
                    ft.Image(src=raw, fit=ft.BoxFit.COVER, width=84, height=84, border_radius=12, cache_width=240)
                    if raw is not None else
                    ft.Container(width=84, height=84, border_radius=12, bgcolor=p["surface_alt"], alignment=ft.Alignment.CENTER,
                                 border=ft.Border.all(1, p["border"]), tooltip=t("todo_photo_missing"),
                                 content=ft.Icon(ft.Icons.IMAGE_NOT_SUPPORTED_OUTLINED, color=p["muted"], size=28))
                )
                stack: List[ft.Control] = [ft.Container(face, on_click=lambda e, n=name: view_photo(n), ink=raw is not None, border_radius=12, padding=ft.Padding(0, 8, 8, 0))]
                if not data_mgr.view_mode:
                    stack.append(ft.Container(
                        content=ft.Icon(ft.Icons.CLOSE_ROUNDED, size=14, color=contrast_text_for_bg(p["muted"])), width=22, height=22,
                        border_radius=11, bgcolor=p["muted"], alignment=ft.Alignment.CENTER, right=0, top=0, ink=True,
                        tooltip=t("btn_delete"), on_click=lambda e, n=name: drop_photo(n),
                    ))
                tiles.append(ft.Stack(stack, width=92, height=92))
            if not data_mgr.view_mode and len(photos) < MAX_TASK_PHOTOS:
                def add_tile(icon: str, label: str, action) -> ft.Control:
                    return ft.Container(
                        width=84, height=84, border_radius=12, ink=True, alignment=ft.Alignment.CENTER, margin=ft.Margin(0, 8, 8, 0),
                        border=ft.Border.all(1.2, p["border"]), on_click=action, tooltip=label,
                        content=ft.Column([ft.Icon(icon, size=24, color=p["muted"]), ft.Text(label, size=10, color=p["muted"])], spacing=2, tight=True,
                                          horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER),
                    )

                if has_camera:  # on the phone: straight from the camera, or from the gallery
                    tiles.append(add_tile(ft.Icons.PHOTO_CAMERA_OUTLINED, t("todo_photo_camera"), take_photo))
                    tiles.append(add_tile(ft.Icons.PHOTO_LIBRARY_OUTLINED, t("todo_photo_gallery"), pick_photos))
                else:
                    tiles.append(add_tile(ft.Icons.ADD_A_PHOTO_OUTLINED, t("todo_photo_add"), pick_photos))
            photo_box.controls = [ft.Row(tiles, spacing=0, run_spacing=0, wrap=True)]

        has_camera = is_mobile and importlib.util.find_spec("flet_camera") is not None

        def keep_photos(raws: List[Optional[bytes]]) -> None:
            refused = False
            for raw in raws:
                if len(photos) >= MAX_TASK_PHOTOS:
                    break
                name = data_mgr.save_task_photo(raw) if raw else None
                if name is None:
                    refused = True
                    continue
                photos.append(name)
                picked_here.append(name)
            if refused:
                show_toast(t("todo_photo_bad"), kind="warn")
            paint_photos()
            page.update()

        def take_photo(_e=None):
            camera_dialog(page, p, t, lambda raw: keep_photos([raw]))

        async def pick_photos(_e=None):
            picker = getattr(page, "_budget_photo_picker", None)
            if picker is None:
                picker = ft.FilePicker()
                page.services.append(picker)
                page._budget_photo_picker = picker
            try:
                files = await picker.pick_files(file_type=ft.FilePickerFileType.IMAGE, allow_multiple=True, with_data=True)
            except Exception as err:
                show_toast(str(err), kind="warn")
                return
            raws: List[Optional[bytes]] = []
            for item in files or []:
                raw = item.bytes
                if raw is None and item.path:
                    try:
                        with open(item.path, "rb") as fh:
                            raw = fh.read()
                    except OSError:
                        raw = None
                raws.append(raw)
            keep_photos(raws)

        def sheet_closed(_e=None):
            if not saved_ok["v"]:  # closed without saving: what was picked in this sheet belongs to nothing
                data_mgr.delete_photo_files(picked_here)

        paint_photos()

        overdue_note: Optional[ft.Control] = None
        if task and not locked and data_mgr.is_todo_overdue(task):
            def move_to_today(_e=None):
                moved = data_mgr.move_todo_to_today(task["id"])
                if moved is None:
                    return
                page.pop_dialog()
                refresh_all()
                open_todo_sheet(next(x for x in data_mgr.todo_tasks if x.get("id") == task["id"]))
                show_toast(t("todo_toast_moved"), kind="ok")

            overdue_note = ft.Container(
                bgcolor=ft.Colors.with_opacity(0.12, p["danger"]), border=ft.Border.all(1, ft.Colors.with_opacity(0.5, p["danger"])),
                border_radius=10, padding=10,
                content=ft.Column([
                    ft.Text(t("todo_overdue_note", date=nice_date(data_mgr.language, task["due_date"])), size=12.5, color=p["text"]),
                    ft.OutlinedButton(content=ft.Text(t("todo_btn_move_today")), on_click=move_to_today),
                ], spacing=6, tight=True),
            )

        def amount_value() -> float:
            raw = (amount_in.value or "").replace(",", ".").strip()
            return parse_amount(raw) if raw else 0.0

        def refresh_money(_e=None):
            try:
                has = amount_value() > 0
            except ValueError:
                has = False
            hint.visible = has
            page.update()

        amount_in.on_change = refresh_money

        def save(e):
            title = (title_in.value or "").strip()
            if not title:
                title_in.error = t("todo_err_title")
                page.update()
                return
            title_in.error = None
            try:
                amount = amount_value() if shown["price"] else 0.0
                if amount < 0:
                    raise ValueError
            except ValueError:
                amount_in.error = t("todo_err_amount")
                page.update()
                return
            amount_in.error = None
            due_v = (due_in.value or "").strip() if shown["due"] else ""
            if due_v and not validate_iso_date(due_v):
                due_in.error = t("todo_err_due")
                page.update()
                return
            due_in.error = None
            start_v = (start_in.value or "").strip() if shown["due"] and start_in.control.visible else ""
            if start_v and (not due_v or start_v > due_v):
                start_in.error = t("todo_err_span_end" if not due_v else "todo_err_span_order")
                page.update()
                return
            start_in.error = None
            folder = ""
            if shown["folder"]:
                if folder_dd.value == "+":
                    folder = (new_folder_in.value or "").strip()
                elif folder_dd.value not in (None, "-"):
                    folder = folder_dd.value
            payload = {"title": title, "note": note_in.value or "", "amount": amount, "due_date": due_v, "start_date": start_v,
                       "folder": folder, "subtasks": subs.values() if shown["subtasks"] else [], "photos": list(photos)}
            notify_d = (notify_date_in.value or "") if shown["remind"] else ""
            notify_t = (notify_time_in.value or "") if shown["remind"] else ""
            try:
                notify_d, notify_t = clean_notify({"notify_date": notify_d, "notify_time": notify_t})
                if shown["remind"] and not notify_d:
                    raise ValueError
            except ValueError:
                notify_date_in.error = t("todo_err_notify")
                page.update()
                return
            payload.update(notify_date=notify_d, notify_time=notify_t)
            try:
                if is_edit and task is not None:
                    data_mgr.update_todo(task["id"], payload)
                else:
                    data_mgr.add_todo(payload)
            except ValueError as err:
                title_in.error = str(err)
                page.update()
                return
            saved_ok["v"] = True
            page.pop_dialog()
            show_toast(t("todo_toast_added"), kind="ok")
            refresh_all()

        # Everything past the title and note waits behind a chip; a chip that is on shows its fields, and switching it
        # off again leaves that part out of the task.
        start_add = ft.TextButton(content=ft.Text(t("todo_add_start"), size=13), visible=not start_in.value and not due_locked)

        def add_start(_e=None):
            start_add.visible = False
            start_in.control.visible = True
            page.update()
            start_in.open_picker()

        start_add.on_click = add_start
        start_in.control.visible = bool(start_in.value)
        due_box = ft.Column([due_in.control, start_in.control, ft.Row([start_add], spacing=0)], spacing=6, tight=True,
                            horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        folder_box = ft.Column([folder_dd, new_folder_in], spacing=8, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        price_box = ft.Column([amount_in, hint], spacing=6, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        def due_first():
            if not due_in.value:
                due_in.open_picker()

        def remind_first():
            if not notify_date_in.value and due_in.value and shown["due"]:
                notify_date_in.set_date(due_in.value, update_ui=False)

        extras = [  # key, icon, chip text, fields, what happens when the chip is switched on
            ("due", ft.Icons.EVENT_ROUNDED, t("todo_chip_due"), due_box, due_first),
            ("remind", ft.Icons.NOTIFICATIONS_OUTLINED, t("todo_chip_remind"), notify_box, remind_first),
            ("folder", ft.Icons.FOLDER_OUTLINED, t("todo_lbl_folder"), folder_box, None),
            ("price", ft.Icons.PAYMENTS_OUTLINED, t("todo_chip_price", cur=cur), price_box, None),
            ("subtasks", ft.Icons.CHECKLIST_ROUNDED, t("todo_subtasks"), subs.control, None),
            ("photos", ft.Icons.PHOTO_CAMERA_OUTLINED, t("todo_chip_photos"), photo_box, None),
        ]
        shown = {
            "due": bool(due_in.value or start_in.value),
            "remind": has_notify,
            "folder": has_folder,
            "price": init_amt > 0,
            "subtasks": bool((task or {}).get("subtasks")),
            "photos": bool(photos),
        }
        fixed = {"due": due_locked, "price": locked}  # a completed task keeps its money settings
        chip_row = ft.Row(spacing=8, run_spacing=8, wrap=True)

        def paint_chips():
            chip_row.controls = []
            for key, icon, label, section, _first in extras:
                section.visible = shown[key]
                chip_row.controls.append(form_chip(
                    p, icon, label, shown[key], None if fixed.get(key) else (lambda e, k=key: flip(k))))

        def flip(key: str):
            shown[key] = not shown[key]
            first = next(f for k, _i, _l, _s, f in extras if k == key)
            if shown[key] and first:
                first()
            paint_chips()
            page.update()

        paint_chips()

        form = ft.Column(
                [
                    heading(ft.Icons.CHECKLIST_ROUNDED, ft.Text(t("todo_edit_header") if is_edit else t("todo_add_header"), size=18, weight=ft.FontWeight.BOLD, color=p["text"])),
                    *([overdue_note] if overdue_note else []),
                    title_in,
                    note_in,
                    chip_row,
                    *[section for _key, _icon, _label, section, _first in extras],
                    ft.FilledButton(
                        content=ft.Text(t("todo_btn_save") if is_edit else t("todo_btn_add"), size=14, weight=ft.FontWeight.W_600),
                        bgcolor=p["primary"],
                        color=contrast_text_for_bg(p["primary"]),
                        height=48,
                        on_click=save,
                    ),
                    *([ft.OutlinedButton(
                        content=ft.Text(t("btn_delete"), size=14, color=p["danger_text"]),
                        icon=ft.Icon(ft.Icons.DELETE_OUTLINE_ROUNDED, color=p["danger_text"]),
                        height=44,
                        on_click=lambda e: (page.pop_dialog(), confirm_delete_todo(task)),
                    )] if is_edit else []),
                ],
                scroll=ft.ScrollMode.ADAPTIVE,
                spacing=10,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            )
        open_sheet(form, on_dismiss=sheet_closed)

    def build_task_card(task: Dict[str, Any], grip: Optional[ft.Control] = None) -> ft.Control:
        p = pal()
        lang = data_mgr.language
        vm = data_mgr.view_mode
        today = date.today()
        done = bool(task.get("done"))
        amount = float(task.get("amount", 0.0) or 0.0)
        mode = task.get("pay_mode", TODO_PAY_NONE)
        due_dt = parse_iso_date(task.get("due_date", ""))
        due_txt = nice_date(lang, due_dt) if due_dt else ""
        overdue = bool(due_dt and not done and due_dt < today)
        badges: List[ft.Control] = []
        if amount > 0:
            if mode == TODO_PAY_SCHEDULED and done:
                badges.append(make_pill(t("todo_badge_paid"), ft.Colors.with_opacity(0.15, p["success"]), p["success"]))
            elif mode == TODO_PAY_ON_COMPLETE:
                if done:
                    badges.append(make_pill(t("todo_badge_spent"), ft.Colors.with_opacity(0.15, p["success"]), p["success"]))
                else:
                    badges.append(make_pill(t("todo_badge_complete"), ft.Colors.with_opacity(0.15, p["warning"]), p["warning"]))
        if due_dt and not (done and mode == TODO_PAY_NONE):
            if overdue:
                badges.append(date_badge(ft.Icons.EVENT_BUSY_ROUNDED, t("todo_badge_overdue", date=due_txt), OVERDUE_HUE, p, 11))
            elif span_of(task):
                first = nice_date(lang, span_of(task)[0])
                badges.append(date_badge(ft.Icons.DATE_RANGE_ROUNDED, t("todo_badge_span", start=first, end=due_txt), DUE_HUE, p, 11))
            else:
                badges.append(date_badge(ft.Icons.EVENT_ROUNDED, t("todo_badge_due", date=due_txt), DUE_HUE, p, 11))
        n_photos = len(clean_photos(task.get("photos")))
        if n_photos:
            badges.append(ft.Row([ft.Icon(ft.Icons.PHOTO_CAMERA_OUTLINED, size=14, color=p["muted"]),
                                  ft.Text(str(n_photos), size=11, weight=ft.FontWeight.W_600, color=p["muted"])], spacing=3, tight=True))
        notify_dt = parse_iso_date(task.get("notify_date", ""))
        if notify_dt and not done:
            when = f"{nice_date(lang, notify_dt)} {task.get('notify_time', '')}"
            badges.append(date_badge(ft.Icons.NOTIFICATIONS_ACTIVE_OUTLINED, t("todo_badge_notify", when=when), REMINDER_HUE, p, 11))
        note = str(task.get("note", "") or "").strip()
        text_col: List[ft.Control] = [
            ft.Text(
                str(task.get("title", "")),
                size=15,
                weight=ft.FontWeight.W_600,
                color=p["muted"] if done else p["text"],
                style=ft.TextStyle(decoration=ft.TextDecoration.LINE_THROUGH) if done else None,
            )
        ]
        if badges:
            text_col.append(ft.Row(badges, spacing=6, wrap=True))
        if note:
            text_col.append(ft.Text(note, size=12, color=p["muted"], max_lines=2, overflow=ft.TextOverflow.ELLIPSIS))
        subtasks = task.get("subtasks") or []
        if subtasks:
            def expand(tid=task["id"]):
                todo_toggled_subs.symmetric_difference_update({tid})
                refresh_todo_in_place()

            def tick(sub_id, tid=task["id"]):
                data_mgr.toggle_subtask(tid, sub_id)
                refresh_todo_in_place()

            text_col.append(subtask_list(
                subtasks, p, label=t("todo_subtasks_count", done=sum(bool(x.get("done")) for x in subtasks), total=len(subtasks)),
                expanded=(not done) != (task["id"] in todo_toggled_subs), on_expand=expand, on_tick=tick, money=fmt_money, disabled=vm,
            ))
        right: List[ft.Control] = []
        if amount > 0:
            right.append(ft.Text(fmt_money(amount), size=15, weight=ft.FontWeight.BOLD, color=p["muted"] if done else p["text"]))
        return make_card(
            padding=ft.Padding(6, 8, 6, 8),
            radius=12,
            accent_left=p["danger"] if overdue else None,
            on_click=lambda e, tid=task["id"]: open_todo_view_sheet(tid),
            content=ft.Row(
                [
                    *([grip] if grip is not None else []),
                    ft.IconButton(
                        icon=ft.Icons.CHECK_CIRCLE if done else ft.Icons.RADIO_BUTTON_UNCHECKED,
                        icon_size=28,
                        icon_color=p["success"] if done else p["muted"],
                        disabled=vm,
                        on_click=lambda e, tid=task["id"]: on_toggle_todo(tid),
                    ),
                    ft.Column(text_col, spacing=4, expand=True),
                    *([ft.Column(right, spacing=0, horizontal_alignment=ft.CrossAxisAlignment.END)] if right else []),
                ],
                # a tall card with child tasks keeps its tick, price and buttons beside the title
                vertical_alignment=ft.CrossAxisAlignment.START if subtasks else ft.CrossAxisAlignment.CENTER,
                spacing=2,
            ),
        )

    def todo_section_header(label: str, key: str, trailing: Optional[ft.Control] = None) -> ft.Control:
        p = pal()
        collapsed = bool(todo_ui.get(key))

        def toggle(e):
            todo_ui[key] = not bool(todo_ui.get(key))
            render_active_tab(force=True)
            page.update()

        return ft.Container(
            ink=True,
            on_click=toggle,
            border_radius=8,
            padding=ft.Padding(4, 6, 4, 6),
            content=ft.Row(
                [
                    toggle_mark(collapsed, p),
                    ft.Text(label, size=12, weight=ft.FontWeight.BOLD, color=p["muted"], expand=True),
                    *([trailing] if trailing else []),
                ],
                spacing=4,
            ),
        )

    def delete_todo_folder_dialog(name: str):
        p = pal()

        def do_delete(_e):
            page.pop_dialog()
            data_mgr.delete_todo_folder(name)
            if todo_ui["folder"] == name:
                todo_ui["folder"] = None
            refresh_all()

        page.show_dialog(
            ft.AlertDialog(
                bgcolor=p["surface"],
                title=heading(ft.Icons.DELETE_OUTLINE_ROUNDED, ft.Text(t("todo_folder_del_title"), color=p["text"])),
                content=ft.Text(t("todo_folder_del_msg", name=name), color=p["text"]),
                actions=[
                    ft.TextButton(content=ft.Text(t("todo_btn_cancel")), on_click=lambda _e: page.pop_dialog()),
                    ft.FilledButton(content=ft.Text(t("btn_delete")), bgcolor=p["danger"], color=contrast_text_for_bg(p["danger"]), on_click=do_delete),
                ],
            )
        )

    def rename_todo_folder_dialog(name: Optional[str]):
        """Edit a folder; with name None, make a new one (and show it)."""
        p = pal()
        name_in = ft.TextField(label=t("todo_lbl_folder"), value=name or "", autofocus=True, expand=True)

        picked = [data_mgr.folder_color("todo", name) if name else ""]
        emoji_box, emoji_grid, emoji = emoji_choice(page, p, data_mgr.folder_emoji("todo", name) if name else "", t("folder_emoji"), 18)

        def save(e):
            new_name = (name_in.value or "").strip()
            if not (data_mgr.add_todo_folder(new_name) if name is None else data_mgr.rename_todo_folder(name, new_name)):
                return
            data_mgr.set_folder_color("todo", new_name, picked[0])
            data_mgr.set_folder_emoji("todo", new_name, emoji["emoji"])
            if name is None or todo_ui["folder"] == name:
                todo_ui["folder"] = new_name
            page.pop_dialog()
            refresh_all()

        def ask_delete(e):
            page.pop_dialog()
            delete_todo_folder_dialog(name)

        def shift(step: int):
            if data_mgr.move_todo_folder(name, step):
                refill_todo_list()  # the tiles behind the dialog follow at once

        remove = ft.OutlinedButton(
            content=ft.Icon(ft.Icons.DELETE_OUTLINE_ROUNDED, color=p["danger"]), tooltip=t("todo_tip_del_folder"),
            on_click=ask_delete)
        keep = ft.FilledButton(content=ft.Text(t("todo_btn_save"), size=14, weight=ft.FontWeight.W_600),
                               bgcolor=p["primary"], color=contrast_text_for_bg(p["primary"]), on_click=save)
        head = heading(ft.Icons.FOLDER_OUTLINED, ft.Text(
            t("todo_lbl_folder"), size=18, weight=ft.FontWeight.BOLD, color=p["text"]))
        page.show_dialog(form_sheet(p, scale_control_tree(head), [scale_control_tree(c) for c in [
                ft.Row([emoji_box, name_in], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                emoji_grid,
                color_picker(picked[0], lambda c: picked.__setitem__(0, c), p, 30),
                *([ft.Row([
                    ft.Text(t("todo_folder_move"), size=12, color=p["muted"], expand=True),
                    ft.IconButton(ft.Icons.ARROW_BACK_ROUNDED, tooltip=t("todo_tip_move_left"), icon_color=p["text"], on_click=lambda e: shift(-1)),
                    ft.IconButton(ft.Icons.ARROW_FORWARD_ROUNDED, tooltip=t("todo_tip_move_right"), icon_color=p["text"], on_click=lambda e: shift(1)),
                ], spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER)] if name else [])
        ]], scale_control_tree(keep), (scale_control_tree(remove),) if name else ()))

    def todo_folder_header(name: str, tasks: List[Dict[str, Any]]) -> ft.Control:
        # Same design as a recurring-bill folder: +/- , name (count), total.
        p = pal()
        collapsed = name in data_mgr.collapsed_todo_folders
        total = sum(float(x.get("amount", 0.0) or 0.0) for x in tasks)

        def toggle(e):
            data_mgr.toggle_todo_folder_collapsed(name)
            refresh_all()

        def delete(e):
            delete_todo_folder_dialog(name)

        emoji = data_mgr.folder_emoji("todo", name) if name else ""
        items: List[ft.Control] = [
            toggle_mark(collapsed, p),
            *([ft.Text(emoji, size=15)] if emoji else []),
            ft.Text(f"{name or t('todo_no_folder')} ({len(tasks)})", size=12, weight=ft.FontWeight.BOLD, color=p["text"], expand=True),
        ]
        if total > 0:
            items.append(ft.Text(fmt_money(total), size=11, color=p["muted"]))
        if name and not data_mgr.view_mode:
            items += [
                header_button(ft.Icons.EDIT_OUTLINED, lambda e: rename_todo_folder_dialog(name)),
                header_button(ft.Icons.DELETE_OUTLINE_ROUNDED, delete, t("todo_tip_del_folder")),
            ]
        return ft.Container(
            **folder_look(data_mgr.folder_color("todo", name), p),
            height=HEADER_H,
            alignment=ft.Alignment.CENTER_LEFT,
            padding=ft.Padding(10, 0, 4, 0),
            ink=True,
            on_click=toggle,
            content=ft.Row(items, spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        )

    def drop_task(task_id: int, folder: str = "", target: Optional[int] = None):
        """Dropped on a task: take its place. Dropped on a folder header: end of that folder."""
        if target is not None:
            moved = data_mgr.place_todo(task_id, target)
        else:
            moved = data_mgr.move_todo_to_folder(task_id, folder)
        if moved is not None:
            refill_todo_list()

    todo_toggled_subs: set = set()  # tasks whose child tasks were opened or closed by hand
    todo_live: Dict[str, Any] = {"list": None}  # the To-Do list on screen, refilled in place after a drag
    todo_auto = AutoScroll(page)  # scrolls the To-Do list while a dragged task is near its top or bottom

    def refresh_todo_in_place():
        """After a tick or delete: on the To-Do list, refresh it without moving the scroll position;
        elsewhere (e.g. the calendar) refresh everything as before."""
        on_list = selected_section == "todo" and selected_todo_tab == "list" and todo_live["list"] is not None
        if not on_list or data_mgr.rollover_notice:
            refresh_all()
            return
        for key in [k for k in tab_cache if k != 5]:  # money and calendar views rebuild when opened
            tab_cache.pop(key, None)
        reminders.sync(page, data_mgr, t)
        update_chrome()
        refill_todo_list()
        page.update()

    def refill_todo_list():
        """After a drag: put fresh cards into the list already on screen instead of rebuilding the view,
        so the list keeps its scroll position without a visible jump."""
        old = todo_live["list"]
        binding = todo_auto.bound()
        scale_control_tree(build_todo_view())  # todo_live now points at the fresh list
        todo_auto.rebind(binding)
        fresh = todo_live["list"]
        tab_cache.pop(6, None)  # the calendar shows folders/order too: rebuild it when opened
        if old is None:
            refresh_all()
            return
        old.controls = list(fresh.controls)
        todo_live["list"] = old
        try:
            old.update()
        except Exception:
            refresh_all()

    def movable_card(tk: Dict[str, Any]) -> ft.Control:
        if data_mgr.view_mode:
            return build_task_card(tk)
        # A handle on the card lifts it at once; the rest of the card scrolls the list.
        handle = ft.Container(
            content=ft.Icon(ft.Icons.DRAG_INDICATOR_ROUNDED, size=22, color=pal()["muted"]),
            width=30, height=56, alignment=ft.Alignment.CENTER,
        )
        card = build_task_card(tk, grip=drag_task(handle, tk["id"], str(tk.get("title", "")), pal(), grip=True, auto=todo_auto))
        return drop_here(
            card,
            lambda tid, target=tk["id"]: drop_task(tid, target=target),
            pal(),
            side=lambda tid, target=tk["id"]: data_mgr.todo_drop_side(tid, target),
            gap=10,
            auto=todo_auto,
        )

    def todo_folder_strip(open_tasks: List[Dict[str, Any]], chosen: Optional[str]) -> ft.Control:
        """Folders as small tiles that wrap over as many rows as they need: nothing to scroll sideways.
        A tile filters the list; a task dragged onto one moves into that folder."""
        p = pal()

        def pick(name: Optional[str]):
            todo_ui["folder"] = name
            refill_todo_list()

        def tile(name: Optional[str], label: str, count: int, glyph: ft.Control, color: str) -> ft.Control:
            on = chosen == name
            look = folder_look(color, p)
            box = ft.Container(
                width=50, height=50, alignment=ft.Alignment.CENTER, bgcolor=look["bgcolor"], border_radius=14,
                border=ft.Border.all(2.5 if on else 1.2, p["primary"] if on else (look["border"].top.color if color else p["border"])),
                content=glyph,
            )
            badge = ft.Container(
                content=ft.Text(str(count), size=10, weight=ft.FontWeight.BOLD, color=contrast_text_for_bg(p["primary"] if on else p["muted"])),
                bgcolor=p["primary"] if on else p["muted"], border_radius=9, height=18, padding=ft.Padding(6, 0, 6, 0),
                alignment=ft.Alignment.CENTER, right=0, top=0,
            )
            editable = bool(name) and not data_mgr.view_mode
            pencil = ft.Container(
                content=ft.Icon(ft.Icons.EDIT_OUTLINED, size=12, color=p["text"]),
                width=22, height=22, border_radius=11, bgcolor=p["surface"], border=ft.Border.all(1, p["border"]),
                alignment=ft.Alignment.CENTER, right=0, bottom=0, ink=True, tooltip=t("todo_tip_edit_folder"),
                on_click=lambda e: rename_todo_folder_dialog(name),
            )
            cell = ft.Container(
                ink=True, border_radius=12, padding=ft.Padding(0, 4, 0, 2),
                on_click=lambda e: pick(name),
                on_long_press=(lambda e: rename_todo_folder_dialog(name)) if name and not data_mgr.view_mode else None,
                content=ft.Column([
                    ft.Stack([ft.Container(box, padding=ft.Padding(4, 8, 4, 0)), badge, *([pencil] if on and editable else [])], width=58, height=60),
                    ft.Text(label, size=11, max_lines=1 if name != "" else 2, overflow=ft.TextOverflow.ELLIPSIS, text_align=ft.TextAlign.CENTER,
                            weight=ft.FontWeight.BOLD if on else ft.FontWeight.W_500, color=p["text"] if on else p["muted"]),
                ], spacing=2, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
            )
            if name is not None and not data_mgr.view_mode:
                cell = drop_here(cell, lambda tid, n=name: drop_task(tid, folder=n), p, auto=todo_auto)
            return ft.Container(content=cell, expand=True, alignment=ft.Alignment.TOP_CENTER)  # every tile the same share of the row

        def glyph_for(name: str, color: str) -> ft.Control:
            emoji = data_mgr.folder_emoji("todo", name) if name else ""
            if emoji:
                return ft.Text(emoji, size=22)
            return ft.Icon(ft.Icons.FOLDER_OUTLINED if name else ft.Icons.FOLDER_OFF_OUTLINED, size=24, color=ink(color) if color else p["muted"])

        tiles = [tile(None, t("todo_folder_all"), len(open_tasks), ft.Icon(ft.Icons.APPS_ROUNDED, size=24, color=p["muted"]), "")]
        for name, items in data_mgr.todo_folder_buckets(open_tasks):
            color = data_mgr.folder_color("todo", name) if name else ""
            tiles.append(tile(name, name or t("todo_no_folder"), len(items), glyph_for(name, color), color))
        if not data_mgr.view_mode:
            plus = ft.Container(
                width=50, height=50, alignment=ft.Alignment.CENTER, border_radius=14, ink=True,
                border=ft.Border.all(1.2, p["border"]), on_click=lambda e: rename_todo_folder_dialog(None),
                content=ft.Icon(ft.Icons.ADD, size=24, color=p["muted"]),
            )
            tiles.append(ft.Container(expand=True, alignment=ft.Alignment.TOP_CENTER, content=ft.Column([
                ft.Container(plus, padding=ft.Padding(0, 12, 0, 0)),
                ft.Text(t("todo_new_folder_tile"), size=11, color=p["muted"], max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
            ], spacing=2, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER)))

        def set_collapsed(value: bool):
            data_mgr.set_todo_strip_collapsed(value)
            refill_todo_list()

        if data_mgr.todo_strip_collapsed:
            # one slim line: which folder is showing, and a way to open the tiles again
            shown = next(((n or t("todo_no_folder"), len(items)) for n, items in data_mgr.todo_folder_buckets(open_tasks) if n == chosen), None) if chosen is not None else None
            label, count = shown or (t("todo_folder_all"), len(open_tasks))
            return make_card(padding=ft.Padding(12, 0, 8, 0), radius=12, content=ft.Container(
                height=44, ink=True, border_radius=12, on_click=lambda e: set_collapsed(False), tooltip=t("todo_tip_folders_show"),
                content=ft.Row([
                    ft.Icon(ft.Icons.FOLDER_OUTLINED, size=20, color=p["muted"]),
                    ft.Text(f"{label} · {count}", size=13, weight=ft.FontWeight.BOLD, color=p["text"], expand=True),
                    ft.Icon(ft.Icons.KEYBOARD_ARROW_DOWN_ROUNDED, size=24, color=p["muted"]),
                ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ))
        per_row = max(3, min(6, int((min(page.width or 400, 480) - 56) // 68)))  # as many as fit edge to edge, then a new row
        rows = [ft.Row(row + [ft.Container(expand=True) for _ in range(per_row - len(row))], spacing=2,
                       vertical_alignment=ft.CrossAxisAlignment.START)  # a two-line name must not lift its tile
                for row in (tiles[i:i + per_row] for i in range(0, len(tiles), per_row))]
        rows.append(ft.Container(
            height=22, ink=True, border_radius=8, alignment=ft.Alignment.CENTER, on_click=lambda e: set_collapsed(True), tooltip=t("todo_tip_folders_hide"),
            content=ft.Icon(ft.Icons.KEYBOARD_ARROW_UP_ROUNDED, size=22, color=p["muted"]),
        ))
        return make_card(padding=ft.Padding(10, 8, 10, 2), radius=12, content=ft.Column(rows, spacing=4))

    def build_todo_view() -> ft.Control:
        p = pal()
        open_tasks, done_tasks = data_mgr.todo_sections()
        chosen = todo_ui["folder"]
        if chosen is not None and chosen not in data_mgr.todo_folders and not (chosen == "" and any(x.get("folder") not in data_mgr.todo_folders for x in open_tasks)):
            chosen = todo_ui["folder"] = None  # that folder is gone, or has no loose tasks any more
        def in_chosen(tk):
            return chosen is None or (tk.get("folder") if tk.get("folder") in data_mgr.todo_folders else "") == chosen
        all_open, all_done = open_tasks, done_tasks
        open_tasks = [tk for tk in open_tasks if in_chosen(tk)]
        if data_mgr.todo_folders and chosen is None:  # All cannot be dragged: newest first, whatever the folder (display only, nothing stored)
            open_tasks = sorted(open_tasks, key=lambda tk: int(tk.get("id", 0) or 0), reverse=True)
        done_tasks = [tk for tk in done_tasks if in_chosen(tk)]
        # no title card: the tab already says "To-Do"; what is still to pay sits on the Open line
        pending = round(sum(float(x.get("amount", 0.0) or 0.0) for x in open_tasks), 2)  # of the picked folder, or of all
        owed = make_pill(t("todo_pending", amount=fmt_money(pending)), ft.Colors.with_opacity(0.15, p["warning"]), p["warning"]) if pending > 0 else None
        controls: List[ft.Control] = []
        if not data_mgr.todo_tasks and not data_mgr.todo_folders:
            controls.append(make_card(padding=22, radius=12, content=ft.Text(t("todo_empty"), color=p["muted"], size=13, text_align=ft.TextAlign.CENTER)))
        else:
            show_open = todo_ui["view"] != "done"

            def view_button(key: str, label: str) -> ft.Control:
                on = (todo_ui["view"] == key) or (key == "open" and todo_ui["view"] not in ("open", "done"))

                def go(e):
                    todo_ui["view"] = key
                    refill_todo_list()

                return ft.Container(
                    expand=True, height=38, border_radius=12, ink=True, on_click=go, alignment=ft.Alignment.CENTER,
                    bgcolor=p["primary"] if on else None,
                    content=ft.Text(label, size=13, weight=ft.FontWeight.BOLD, color=contrast_text_for_bg(p["primary"]) if on else p["muted"]),
                )

            controls.append(ft.Container(
                padding=3, border_radius=15, bgcolor=p["surface_alt"], border=ft.Border.all(1, p["border"]),
                content=ft.Row([view_button("open", t("todo_open_hdr", count=len(open_tasks))),
                                view_button("done", t("todo_done_hdr", count=len(done_tasks)))], spacing=3),
            ))
            if data_mgr.todo_folders or not data_mgr.view_mode:
                controls.append(todo_folder_strip(all_open if show_open else all_done, chosen))
            if show_open:
                if owed:
                    controls.append(ft.Row([owed], alignment=ft.MainAxisAlignment.END))
                # dragging needs one folder picked; under All (with folders) the cards stay put
                fixed = chosen is None and bool(data_mgr.todo_folders)
                controls.extend((build_task_card if fixed else movable_card)(tk) for tk in open_tasks)
            else:
                controls.extend(build_task_card(tk) for tk in done_tasks)
        controls.append(ft.Container(height=80))
        todo_list = ft.Column(controls, scroll=ft.ScrollMode.ADAPTIVE, expand=True, spacing=10)
        todo_live["list"] = todo_list
        return todo_auto.wrap(todo_list)

    def build_todo_calendar_view() -> ft.Control:
        p = pal()
        lang = data_mgr.language
        today = date.today()
        year, month = int(todo_ui["cal_year"]), int(todo_ui["cal_month"])
        sel_iso = todo_ui["cal_selected"] or today.isoformat()
        by_date = data_mgr.todo_tasks_by_date()

        def go(delta: int):
            m0 = year * 12 + (month - 1) + delta
            todo_ui["cal_year"], mm = divmod(m0, 12)
            todo_ui["cal_month"] = mm + 1
            render_active_tab(force=True)
            page.update()

        def go_today():
            todo_ui["cal_year"], todo_ui["cal_month"] = today.year, today.month
            todo_ui["cal_selected"] = today.isoformat()
            render_active_tab(force=True)
            page.update()

        def select(iso: str):
            todo_ui["cal_selected"] = iso
            render_active_tab(force=True)
            page.update()

        def dot(task: Dict[str, Any]) -> ft.Control:
            done = bool(task.get("done"))
            overdue = data_mgr.is_todo_overdue(task, today)
            col = p["success"] if done else (p["danger"] if overdue else (p["warning"] if float(task.get("amount", 0) or 0) > 0 else p["primary"]))
            return ft.Container(width=6, height=6, border_radius=3, bgcolor=col)

        bar_h = 14

        def add_range(first: str, last: str):
            # days picked by dragging: a new task over them (one day: an ordinary task on that day)
            todo_ui["cal_selected"] = last
            open_todo_sheet(due=last, start=first if first != last else "")

        days_pick = None if data_mgr.view_mode else DayRange(page, p, add_range, sideways=True)

        def cell(d: Optional[date], reserve: float, room: float) -> ft.Control:
            """``reserve``: this week's bar space under the day number; ``room``: the busiest week's,
            which sets the same height for every week."""
            if d is None:
                return ft.Container(expand=True, height=52 + room, margin=1)
            iso = d.isoformat()
            tasks = [tk for tk in by_date.get(iso, []) if span_of(tk) is None]
            is_today, is_sel = d == today, iso == sel_iso
            box = ft.Container(
                expand=True,
                height=52 + room,
                margin=1,
                border_radius=10,
                bgcolor=ft.Colors.with_opacity(0.14, p["primary"]) if is_sel else (p["surface_alt"] if tasks else (weekend_fill(p, p["surface"]) if is_weekend(d) else None)),
                border=ft.Border.all(2 if is_sel else 1, p["primary"] if is_sel else (p["border"] if tasks else "transparent")),
                ink=True,
                on_click=lambda e, i=iso: select(i),
                padding=ft.Padding(0, 8, 0, 0),  # the number stays where the bars expect it, however tall the row
                content=ft.Column(
                    [
                        ft.Container(
                            content=ft.Text(
                                str(d.day),
                                size=15,
                                weight=ft.FontWeight.BOLD,
                                color=contrast_text_for_bg(p["primary"]) if is_today else (weekend_text(p) if is_weekend(d) else p["text"]),
                            ),
                            bgcolor=p["primary"] if is_today else None,
                            border_radius=10,
                            padding=ft.Padding(2 if narrow() else 7, 1, 2 if narrow() else 7, 1),
                        ),
                        ft.Container(height=reserve),
                        ft.Row([dot(tk) for tk in tasks[:3]] + ([ft.Text("+", size=11, color=p["text"])] if len(tasks) > 3 else []), spacing=2, alignment=ft.MainAxisAlignment.CENTER, height=8),
                    ],
                    spacing=2,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    alignment=ft.MainAxisAlignment.START,
                ),
            )
            return days_pick.wrap(iso, box) if days_pick else box

        wd = SHORT_WEEKDAYS.get(lang, SHORT_WEEKDAYS["en"])
        grid: List[ft.Control] = [
            ft.Row([ft.Container(expand=True, alignment=ft.Alignment.CENTER, content=ft.Text(w, size=12, weight=ft.FontWeight.BOLD, color=weekend_text(p) if i >= 5 else p["text"])) for i, w in enumerate(wd)], spacing=0)
        ]
        span_colors = color_indexes(data_mgr.todo_tasks, len(SPAN_COLORS))
        # Bars stop at the month's edge. Every week gets the room of the busiest one, so the grid stays
        # even (a week with more bars no longer makes its own row taller than the rest).
        weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(year, month)
        week_bars = [week_lanes(data_mgr.todo_tasks, week, 2, month=month) for week in weeks]
        room = max((span_height(lanes, hidden, bar_h) for lanes, hidden in week_bars), default=0)
        for week, (lanes, hidden) in zip(weeks, week_bars):
            reserve = span_height(lanes, hidden, bar_h)
            cells = ft.Row([cell(d if d.month == month else None, reserve, room) for d in week], spacing=0)
            bars = span_overlay(lanes, hidden, p, today, top=31, bar_h=bar_h, size=9.5, more=lambda n: t("todo_cal_more", n=n), colors=span_colors, gap=1)
            grid.append(ft.Stack([cells, bars]) if bars else cells)

        header = ft.Row(
            [
                ft.IconButton(icon=ft.Icons.CHEVRON_LEFT_ROUNDED, icon_color=p["text"], on_click=lambda e: go(-1)),
                ft.Text(f"{FULL_MONTHS.get(lang, FULL_MONTHS['en'])[month - 1]} {year}", size=16, weight=ft.FontWeight.BOLD, color=p["text"], expand=True, text_align=ft.TextAlign.CENTER),
                ft.OutlinedButton(
                    content=ft.Text(t("todo_cal_today"), size=12),
                    style=ft.ButtonStyle(padding=ft.Padding(12, 0, 12, 0)),
                    on_click=lambda e: go_today(),
                ),
                ft.IconButton(icon=ft.Icons.CHEVRON_RIGHT_ROUNDED, icon_color=p["text"], on_click=lambda e: go(1)),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=0,
        )
        sel_dt = parse_iso_date(sel_iso) or today
        day_tasks = by_date.get(sel_dt.isoformat(), [])
        day_cards: List[ft.Control] = [build_task_card(tk) for tk in day_tasks] or [
            make_card(padding=18, radius=12, content=ft.Text(t("todo_cal_empty_day"), color=p["muted"], size=12, text_align=ft.TextAlign.CENTER))
        ]
        month_card = make_card(padding=ft.Padding(8, 6, 8, 10), radius=12, content=ft.Column([header, *grid], spacing=4))
        month_card._ui_scale_cap = 1.0 if (page.width or 400) < 350 else 1.15  # seven days across: no room to grow
        return ft.Column(
            [
                month_card,
                ft.Text(nice_date(lang, sel_dt), size=14, weight=ft.FontWeight.BOLD, color=p["text"]),
                *day_cards,
                ft.Container(height=80),
            ],
            scroll=ft.ScrollMode.ADAPTIVE,
            expand=True,
            spacing=10,
        )

    def return_to_current_month():
        data_mgr.load_month(data_mgr.current_month)
        data_mgr.sync_recurring_bills_for_current_month()
        refresh_all()

    # -----------------------------------------------------------------------
    # Hero Card + Full 7-KPI Breakdown Sheet
    # -----------------------------------------------------------------------

    def build_hero_card(summary: Dict[str, Any]) -> ft.Control:
        p = pal()
        cur = data_mgr.currency
        salary = summary["salary"]
        eff_income = float(summary.get("effective_income", salary))
        total_spent = summary["total_spent"]
        remaining = summary["remaining_salary"]
        want_total = summary["wants_spent"]
        resisted_total = summary["total_resisted"]
        daily_stats = summary["daily_stats"]
        d_rem = daily_stats["remaining"]
        d_days = daily_stats["days_left"]
        d_val = daily_stats["daily_budget"]

        # Guided first-time setup when neither salary nor extra income is set yet
        if eff_income <= 0:
            setup_items: List[ft.Control] = [
                ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Text(t("kpi_spent_title"), size=12, weight=ft.FontWeight.W_600, color=p["muted"]),
                                ft.Text(fmt_money(total_spent), size=30, weight=ft.FontWeight.BOLD, color=p["text"]),
                            ],
                            spacing=2,
                            expand=True,
                        ),
                        ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, color=p["muted"]),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Text(t("kpi_burn_nosalary", cur=cur, spent=f"{total_spent:,.2f}").replace("\n", " • "), size=12, color=p["muted"]),
            ]
            if not data_mgr.view_mode:
                setup_items.append(
                    ft.Row(
                        [
                            ft.FilledButton(
                                content=ft.Text(t("settings_sec_income"), size=13, weight=ft.FontWeight.W_600),
                                icon=ft.Icons.ADD_CARD_ROUNDED,
                                bgcolor=p["primary"],
                                color=contrast_text_for_bg(p["primary"]),
                                on_click=lambda e: open_income_sheet(),
                            ),
                            ft.OutlinedButton(
                                content=ft.Text(t("btn_add_extra_income_pill"), size=13, weight=ft.FontWeight.W_600, color=p["success_text"]),
                                on_click=lambda e: open_extra_income_sheet(),
                            ),
                        ],
                        spacing=8,
                        wrap=True,
                    )
                )
            return make_card(
                padding=18,
                radius=12,
                on_click=lambda e: open_kpi_breakdown_sheet(),
                content=ft.Column(setup_items, spacing=10),
            )

        # Period income IS set -> Crystal-clear Hero Daily Budget + Burn Progress + 3 mini stats
        # The card is painted in a deep shade of the theme's own colour, with light text on it
        def _bright(c: str) -> float:
            r, g, b = (int(c.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))
            return 0.299 * r + 0.587 * g + 0.114 * b

        # Softer than a solid block: on a light theme a mid tone of the colour, eased towards the page;
        # on a dark theme the box colour with a little of the theme colour in it
        hero_fg = "#F5F6F2"
        if _bright(p["bg"]) < 128:
            hero_bg = blend_hex_colors(p["surface"], hue(p["primary"]), 0.14)
        else:
            hero_bg = hue(p["primary"])
            for _k in range(0, 19):
                hero_bg = blend_hex_colors(hue(p["primary"]), "#000000", _k * 0.05)
                if _bright(hero_bg) <= 96:
                    break
            hero_bg = blend_hex_colors(hero_bg, p["bg"], 0.22)
        for _k in range(0, 12):  # light text must still read on it
            if contrast_ratio(hero_fg, hero_bg) >= 5.5:
                break
            hero_bg = blend_hex_colors(hero_bg, "#000000", 0.08)

        def lift(color: str, *_a) -> str:
            """A colour made light enough to read on the card."""
            return blend_hex_colors(hue(color), "#FFFFFF", 0.38) if isinstance(color, str) and color.startswith("#") and len(color) == 7 else color

        p = dict(p)
        p.update(
            text=hero_fg,
            muted=blend_hex_colors(hero_fg, hero_bg, 0.34),
            border=blend_hex_colors(hero_bg, hero_fg, 0.16),
            progress_track=blend_hex_colors(hero_bg, hero_fg, 0.22),
            danger=lift(p["danger"]), danger_text=lift(p["danger"]),
            success=lift(p["success"]), success_text=lift(p["success"]),
            warning=lift(p["warning"]),
            btn_paid_bg=blend_hex_colors(hero_bg, hero_fg, 0.12), btn_paid_fg=lift(p["success"]),
            rec_paid_border=blend_hex_colors(hero_bg, hero_fg, 0.26),
        )
        burn_clamped = summary["burn_clamped"]
        burn_pct = summary["burn_raw_pct"]
        burn_col = blend_hex_colors(hue(p["primary"]), "#FFFFFF", 0.72) if burn_clamped < 0.75 else (tone("#F59E0B") if burn_clamped < 0.95 else tone("#F43F5E"))

        if data_mgr.view_mode:
            hero_val = fmt_money(max(0.0, d_val))
            hero_col = p["text"] if d_rem >= 0 else p["danger"]
            hero_sub = t("kpi_daily_sub_view", days=d_days)
        elif d_rem > 0:
            hero_val = fmt_money(d_val)
            hero_col = p["warning"] if (d_rem / eff_income) < 0.15 else p["text"]
            hero_sub = t("kpi_daily_sub_ok", cur=cur, rem=f"{d_rem:,.0f}", days=d_days)
        else:
            hero_val = fmt_money(0.0)
            hero_col = p["danger"]
            hero_sub = t("kpi_daily_sub_over", cur=cur, over=f"{abs(d_rem):,.2f}", days=d_days)

        bal_col = p["text"] if remaining >= 0 else p["danger"]

        def stat_rows(*stats) -> ft.Control:
            """Columns of (label, value, colour, note, label colour); labels and values get their own
            rows, so a label that wraps pushes every value down instead of being cut off."""

            def line(texts) -> ft.Control:
                for text in texts:
                    text.expand = True
                return ft.Row(texts, spacing=8, vertical_alignment=ft.CrossAxisAlignment.START)

            filled = [(*st, "", "")[:5] for st in stats]
            rows = [
                line([ft.Text(label, size=10 if data_mgr.ui_scale <= 1.15 else 8.5, color=label_color or p["muted"]) for label, _, _, _, label_color in filled]),
                line([
                    ft.Text(value, size=14, weight=ft.FontWeight.BOLD, color=color, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
                    for _, value, color, _, _ in filled
                ]),
            ]
            if any(note for _, _, _, note, _ in filled):
                rows.append(line([ft.Text(note, size=10, color=p["success_text"]) for _, _, _, note, _ in filled]))
            return ft.Column(rows, spacing=2, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        extra_total = float(summary.get("extra_income_total", 0.0))
        hero_top_right: List[ft.Control] = []
        if not data_mgr.view_mode:
            hero_top_right.append(
                ft.Container(
                    content=ft.Text(
                        t("btn_add_extra_income_pill"),
                        size=11,
                        weight=ft.FontWeight.BOLD,
                        color=p["btn_paid_fg"],
                    ),
                    bgcolor=p["btn_paid_bg"],
                    border=ft.Border.all(1, p["rec_paid_border"]),
                    border_radius=8,
                    padding=ft.Padding(9, 3, 9, 3),
                    ink=True,
                    on_click=lambda e: open_extra_income_sheet(),
                )
            )
        hero_top_right.extend(
            [
                ft.Container(  # not make_pill: that would darken the text for the theme's light boxes
                    content=ft.Text(f"{burn_pct:.0f}%", size=11, weight=ft.FontWeight.W_600, color=burn_col),
                    bgcolor=ft.Colors.with_opacity(0.18, burn_col), border_radius=8, padding=ft.Padding(9, 4, 9, 4),
                ),
                ft.Icon(
                    ft.Icons.EXPAND_MORE_ROUNDED if "hero" in data_mgr.hidden_panels else ft.Icons.EXPAND_LESS_ROUNDED,
                    size=22,
                    color=p["muted"],
                ),
            ]
        )

        sal_hdr = t("kpi_salary_title_initial") if summary.get("is_initial_period") else t("kpi_salary_title")
        salary_val = fmt_money(salary, 0)
        extra_note = t("kpi_salary_extra_tag", cur=cur, amount=f"{extra_total:,.0f}") if extra_total > 0 else ""

        def toggle_hero(e):
            data_mgr.toggle_panel("hero")
            render_active_tab()
            page.update()
        over_note: List[ft.Control] = []
        if d_rem <= 0 and not data_mgr.view_mode:
            over_note.append(ft.Text(hero_sub, size=12, color=p["danger_text"]))
        if daily_stats["held"] > 0:
            over_note.append(ft.Text(t("buy_held_note", cur=cur, amount=f"{daily_stats['held']:,.2f}"), size=11, color=p["muted"]))

        # Something bought today: what is left of today leads, the daily amount becomes the small line
        hero_title, today_note = t("kpi_daily_title"), []
        today_view = daily_today_view(daily_stats, cur, t) if not data_mgr.view_mode and eff_income > 0 and d_rem > 0 else None
        if today_view:
            hero_val, hero_title = fmt_money(today_view["left"]), today_view["title"]
            hero_col = p["danger"] if today_view["over"] else p["text"]
            if today_view["note"]:
                today_note.append(ft.Text(today_view["note"], size=12, weight=ft.FontWeight.W_600, color=p["danger_text"]))
            today_note.append(ft.Text(today_view["small"], size=12, weight=ft.FontWeight.W_600, color=p["text"]))
        # Daily or weekly figure big, the other one as the small line; the tally follows the one in front
        week = daily_stats.get("week") if not data_mgr.view_mode and eff_income > 0 else None
        if week is not None and data_mgr.spend_mode == "weekly":
            week_left = week["left"]
            hero_title, hero_val = t("kpi_week_title"), fmt_money(max(0.0, week_left))
            hero_col = p["danger"] if week_left < 0 else p["text"]
            over_note.clear()
            today_note = []
            if week_left < 0:
                today_note.append(ft.Text(t("kpi_week_over", cur=cur, over=f"{-week_left:,.2f}"), size=12, weight=ft.FontWeight.W_600, color=p["danger_text"]))
            share = daily_stats.get("daily_start")  # today's share, and what is left of it
            small = (t("kpi_daily_of", cur=cur, left=f"{max(0.0, share - daily_stats['spent_today']):,.2f}", of=f"{share:,.2f}")
                     if share else t("kpi_daily_small", cur=cur, daily=f"{d_val:,.2f}"))
            today_note.append(ft.Text(small, size=12, weight=ft.FontWeight.W_600, color=p["text"]))
            tally = weeks_over_note(daily_stats, t)
        else:
            if week is not None:
                today_note.append(ft.Text(t("kpi_week_of", cur=cur, left=f"{max(0.0, week['left']):,.2f}", of=f"{week['budget']:,.2f}"),
                                          size=12, weight=ft.FontWeight.W_600, color=p["text"]))
            tally = days_over_note(daily_stats, t)
        if tally:
            today_note.append(ft.Text(tally[0], size=11, weight=ft.FontWeight.W_600,
                                      color=p["success_text"] if tally[1] else lift(OVER_DAYS_HUE)))

        card = make_card(
            padding=18,
            radius=20,
            bgcolor=hero_bg,
            border_color=blend_hex_colors(hero_bg, hero_fg, 0.12),
            on_click=toggle_hero,
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Text(hero_title, size=12, weight=ft.FontWeight.W_600, color=p["muted"]),
                            ft.Row(
                                hero_top_right,
                                spacing=6,
                                tight=True,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        wrap=True,
                        run_spacing=6,
                    ),
                    big_figure(ft.Text(hero_val, size=34, weight=ft.FontWeight.BOLD, color=lift(hero_col))),
                    *over_note,
                    *today_note,
                    ft.Container(height=2),
                    ft.ProgressBar(value=burn_clamped, color=burn_col, bgcolor=p["progress_track"], height=7, border_radius=4),
                    ft.Container(height=4),
                    stat_rows(
                        (t("kpi_spent_title"), fmt_money(total_spent, 0), p["text"]),
                        (sal_hdr, salary_val, p["text"], extra_note),
                        (t("kpi_days_left"), str(d_days), p["text"]),
                    ),
                    ft.Divider(height=10, color=p["border"]),
                    stat_rows(
                        (t("kpi_balance_title"), fmt_money(remaining, 0), bal_col),
                        (t("kpi_want_short"), fmt_money(want_total, 0), p["danger"], "", p["danger"]),
                        (t("kpi_resisted_short"), fmt_money(resisted_total, 0), p["success"], "", p["success"]),
                    ),
                ],
                spacing=4,
            ),
        )
        # a slight fall from the top to the bottom: the coloured figures down there stand out better on the darker end
        card.gradient = ft.LinearGradient(
            begin=ft.Alignment.TOP_CENTER, end=ft.Alignment.BOTTOM_CENTER,
            colors=[blend_hex_colors(hero_bg, hero_fg, 0.05), blend_hex_colors(hero_bg, "#000000", 0.28)],
        )
        if "hero" in data_mgr.hidden_panels:
            # Daily amount with the remaining balance beside it; underneath at large UI sizes
            amount = ft.Text(hero_val, size=34, weight=ft.FontWeight.BOLD, color=lift(hero_col))
            bal_label = ft.Text(t("kpi_balance_title"), size=10, color=p["muted"])
            bal_value = ft.Text(fmt_money(remaining, 0), size=18, weight=ft.FontWeight.BOLD, color=lift(bal_col))
            if data_mgr.ui_scale > 1.15:
                bal_label.expand = True
                card.content.controls[1:] = [
                    amount,
                    *today_note,
                    ft.Divider(height=10, color=p["border"]),
                    ft.Row([bal_label, bal_value], spacing=8),
                ]
            else:
                amount.expand = True
                balance = ft.Column(
                    [bal_label, bal_value], spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.END
                )
                card.content.controls[1:] = [
                    ft.Row([amount, balance], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    *today_note,
                ]
        return card

    def format_savings_kpi_sub(s: Dict[str, Any]) -> str:
        cur = data_mgr.currency
        sav_bal = float(s.get("savings_balance", 0.0))
        sav_m_net = float(s.get("savings_month_net", 0.0))
        sav_dep_cnt = int(s.get("savings_deposit_count", 0))
        sav_goal = float(s.get("savings_goal", 0.0))
        sav_goal_pct = float(s.get("savings_goal_pct", 0.0))
        sign = "+" if sav_m_net >= 0 else "-"
        if sav_goal > 0:
            return t(
                "kpi_savings_sub_goal",
                sign=sign,
                cur=cur,
                month_net=f"{abs(sav_m_net):,.0f}",
                pct=f"{sav_goal_pct:.0f}",
            )
        if sav_dep_cnt > 0 or sav_bal > 0:
            return t(
                "kpi_savings_sub_month",
                sign=sign,
                cur=cur,
                month_net=f"{abs(sav_m_net):,.0f}",
                count=sav_dep_cnt,
            )
        return t("kpi_savings_sub_empty")

    def open_kpi_breakdown_sheet():
        """Clean bottom sheet showing all detailed KPIs + Savings + 1-tap Edit Income."""
        p = pal()
        cur = data_mgr.currency
        s = data_mgr.compute_summary()
        salary = s["salary"]
        eff_income = float(s.get("effective_income", salary))
        extra_total = float(s.get("extra_income_total", 0.0))
        total_spent = s["total_spent"]
        remaining = s["remaining_salary"]
        want_total = s["wants_spent"]
        want_limit = s["want_limit"]
        resisted_total = s["total_resisted"]
        sav_bal = float(s.get("savings_balance", 0.0))
        d = s["daily_stats"]

        def row_item(
            title: str,
            val: str,
            sub: str,
            accent: str,
            val_col: str,
            on_click: Optional[Callable] = None,
        ) -> ft.Control:
            return make_card(
                padding=ft.Padding(12, 10, 12, 10),
                radius=12,
                bgcolor=p["surface_alt"],
                accent_left=accent if accent in (p["danger"], tone("#F43F5E")) else None,
                on_click=on_click,
                content=ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Text(title, size=12, weight=ft.FontWeight.W_600, color=p["text"]),
                                ft.Text(sub, size=11, color=p["muted"]),
                            ],
                            spacing=2,
                            expand=True,
                        ),
                        ft.Text(val, size=16, weight=ft.FontWeight.W_600, color=p["danger_text"] if val_col in (p["danger"], tone("#F43F5E")) else p["text"]),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            )

        if s.get("is_initial_period"):
            next_sal = float(s.get("default_salary", 0.0) or 0.0)
            if next_sal > 0:
                sal_sub = t("kpi_salary_sub_initial_next", cur=cur, next_sal=f"{next_sal:,.0f}")
            else:
                sal_sub = t("kpi_salary_sub_initial")
        elif salary > 0:
            sal_sub = t(
                "kpi_salary_sub_hourly",
                cur=cur,
                hourly=f"{s['hourly_rate']:,.2f}",
                hours=format_hours(s["work_hours_per_month"]),
            )
            if s.get("carryover", 0.0) > 0:
                sal_sub += " • " + t("kpi_salary_carryover_tag", cur=cur, amount=f"{s['carryover']:,.2f}")
        else:
            sal_sub = t("kpi_salary_sub_unset")
        spent_sub = t("kpi_spent_sub_detail", cur=cur, bills=f"{s['bills_total']:,.0f}", everyday=f"{s['everyday_total']:,.0f}")
        if eff_income > 0 and remaining >= 0:
            bal_col, bal_sub = tone("#10B981"), t("kpi_balance_sub_rate", rate=f"{(remaining / eff_income) * 100:.1f}")
            if extra_total > 0:
                bal_sub += " • " + t("kpi_salary_extra_tag", cur=cur, amount=f"{extra_total:,.2f}")
        elif eff_income > 0:
            bal_col, bal_sub = tone("#F43F5E"), t("kpi_balance_sub_over", cur=cur, over=f"{abs(remaining):,.2f}")
            if extra_total > 0:
                bal_sub += " • " + t("kpi_salary_extra_tag", cur=cur, amount=f"{extra_total:,.2f}")
        else:
            bal_col, bal_sub = tone("#6366F1"), t("kpi_balance_sub_unset")

        daily_title = t("kpi_daily_title")
        if eff_income > 0 and d["remaining"] > 0:
            daily_val = fmt_money(d["daily_budget"])
            daily_col = tone("#0EA5E9")
            daily_sub = t("kpi_daily_sub_ok", cur=cur, rem=f"{d['remaining']:,.0f}", days=d["days_left"])
            if d["held"] > 0:
                daily_sub += " • " + t("buy_held_note", cur=cur, amount=f"{d['held']:,.2f}")
            kpi_view = daily_today_view(d, cur, t) if not data_mgr.view_mode else None
            if kpi_view:
                daily_val, daily_title = fmt_money(kpi_view["left"]), kpi_view["title"]
                daily_col = tone("#F43F5E") if kpi_view["over"] else tone("#0EA5E9")
                daily_sub = "\n".join(x for x in (kpi_view["note"], kpi_view["small"], daily_sub) if x)
            tally = days_over_note(d, t)
            if tally:
                daily_sub += "\n" + tally[0]
        elif eff_income > 0:
            daily_val = fmt_money(0.0)
            daily_col = tone("#F43F5E")
            daily_sub = t("kpi_daily_sub_over", cur=cur, over=f"{abs(d['remaining']):,.2f}", days=d["days_left"])
        else:
            daily_val, daily_col, daily_sub = "—", p["muted"], t("kpi_daily_sub_default")

        if want_limit > 0:
            w_pct = (want_total / want_limit) * 100.0
            want_col = tone("#F43F5E") if want_total > want_limit else (tone("#F59E0B") if w_pct >= 80 else tone("#10B981"))
            want_sub = (
                t("kpi_want_sub_over", cur=cur, cap=f"{want_limit:,.0f}", pct=f"{w_pct:.0f}")
                if want_total > want_limit
                else t("kpi_want_sub_pct", pct=f"{w_pct:.0f}", cur=cur, cap=f"{want_limit:,.0f}")
            )
        else:
            share = (want_total / total_spent * 100.0) if total_spent > 0 else 0.0
            want_col, want_sub = tone("#F59E0B"), t("kpi_want_sub_share", share=f"{share:.0f}")

        res_sub = t("kpi_resisted_sub_detail", resisted=s["resisted_count"], wishlist=s["wishlist_count"])
        sav_sub = format_savings_kpi_sub(s)

        kpi_hdr_actions: List[ft.Control] = []
        if not data_mgr.view_mode:
            kpi_hdr_actions.append(
                ft.FilledTonalButton(
                    content=ft.Text(t("btn_add_extra_income_pill"), size=12),
                    icon=ft.Icons.ADD_ROUNDED,
                    on_click=lambda e: (page.pop_dialog(), open_extra_income_sheet()),
                )
            )
            kpi_hdr_actions.append(
                ft.FilledTonalButton(
                    content=ft.Text(t("settings_sec_income"), size=12),
                    icon=ft.Icons.EDIT_OUTLINED,
                    on_click=lambda e: (page.pop_dialog(), open_income_sheet()),
                )
            )

        items: List[ft.Control] = [
            heading(ft.Icons.INSERT_CHART_OUTLINED_ROUNDED, ft.Text(t("sidebar_overview", month=data_mgr.format_period(compact=True)), size=17, weight=ft.FontWeight.BOLD, color=p["text"])),
            ft.Row(kpi_hdr_actions, spacing=6, wrap=True, run_spacing=6),
            row_item(daily_title, daily_val, daily_sub, tone("#0EA5E9"), daily_col),
            row_item(
                t("kpi_salary_title_initial") if s.get("is_initial_period") else t("kpi_salary_title"),
                fmt_money(salary),
                sal_sub,
                tone("#10B981"),
                tone("#10B981"),
                on_click=None if data_mgr.view_mode else (lambda e: (page.pop_dialog(), open_income_sheet())),
            ),
            row_item(t("kpi_spent_title"), fmt_money(total_spent), spent_sub, tone("#F43F5E"), tone("#F43F5E")),
            row_item(
                t("kpi_balance_title"),
                fmt_money(remaining),
                bal_sub,
                tone("#6366F1"),
                bal_col,
                on_click=None if data_mgr.view_mode else (lambda e: (page.pop_dialog(), open_extra_income_sheet())),
            ),
            row_item(
                t("kpi_savings_title"),
                fmt_money(sav_bal),
                sav_sub,
                p["primary"],
                p["primary"],
                on_click=lambda e: (page.pop_dialog(), switch_to_tab(3)),
            ),
            row_item(t("kpi_want_title"), fmt_money(want_total), want_sub, tone("#F59E0B"), want_col),
            row_item(t("kpi_resisted_title"), fmt_money(resisted_total), res_sub, tone("#8B5CF6"), tone("#8B5CF6")),
        ]
        open_sheet(ft.Column(items, scroll=ft.ScrollMode.ADAPTIVE, spacing=8, tight=True))

    def open_income_sheet():
        if not data_mgr.view_mode:
            open_settings_sheet("income")

    def build_income_form(saved: Callable[[], None], autofocus: bool) -> List[ft.Control]:
        """Income & work hours, a page of the settings panel."""
        p = pal()
        cur = data_mgr.currency
        selected_mode = [data_mgr.work_hours_mode]
        wh_month = data_mgr.get_workday_month()
        auto_days = count_month_workdays(wh_month)
        auto_hrs = calc_auto_work_hours(wh_month)
        manual_default = (
            data_mgr.default_work_hours
            if data_mgr.work_hours_mode == "auto"
            else data_mgr.work_hours_per_month
        )
        active_fg = contrast_text_for_bg(p["primary"])

        salary_in = ft.TextField(
            label=f"{t('lbl_salary')} ({cur})",
            value=f"{data_mgr.default_salary:.2f}" if data_mgr.default_salary > 0 else "",
            helper=t("hint_salary_default"),
            helper_max_lines=4,
            keyboard_type=ft.KeyboardType.NUMBER,
            autofocus=autofocus,
        )
        # this period alone (a bonus, a cut), in a popup: the default above stays for the periods to come
        period_btn = salary_check.period_button(page, p, t, data_mgr, refresh_all)
        hours_in = ft.TextField(
            label=t("lbl_work_hours"),
            value=format_hours(manual_default),
            keyboard_type=ft.KeyboardType.NUMBER,
            visible=selected_mode[0] == "manual",
        )
        auto_hours_card = make_card(
            padding=ft.Padding(12, 10, 12, 10),
            radius=12,
            bgcolor=p["surface_alt"],
            border_color=p["border"],
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.CALENDAR_MONTH_ROUNDED, size=24, color=icon_color(ft.Icons.CALENDAR_MONTH_ROUNDED, p["primary_text"])),
                    ft.Column(
                        [
                            ft.Text(
                                f"{format_hours(auto_hrs)}h",
                                size=15,
                                weight=ft.FontWeight.BOLD,
                                color=p["primary_text"],
                            ),
                            ft.Text(
                                t("wh_auto_short", days=auto_days),
                                size=12,
                                color=p["muted"],
                            ),
                        ],
                        spacing=1,
                        expand=True,
                    ),
                ],
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )
        auto_hours_card.visible = selected_mode[0] == "auto"

        auto_pill_lbl = ft.Text(t("wh_mode_auto"), size=12, weight=ft.FontWeight.BOLD)
        manual_pill_lbl = ft.Text(t("wh_mode_manual"), size=12, weight=ft.FontWeight.BOLD)

        def style_mode_pills():
            is_auto = selected_mode[0] == "auto"
            auto_pill.bgcolor = p["primary"] if is_auto else "transparent"
            auto_pill_lbl.color = active_fg if is_auto else p["secondary_text"]
            manual_pill.bgcolor = p["primary"] if not is_auto else "transparent"
            manual_pill_lbl.color = active_fg if not is_auto else p["secondary_text"]
            auto_hours_card.visible = is_auto
            hours_in.visible = not is_auto
            hours_in.error = None

        def select_mode(new_mode: str):
            selected_mode[0] = new_mode
            style_mode_pills()
            page.update()

        auto_pill = ft.Container(
            content=auto_pill_lbl,
            alignment=ft.Alignment.CENTER,
            border_radius=8,
            padding=ft.Padding(10, 7, 10, 7),
            expand=True,
            ink=True,
            on_click=lambda e: select_mode("auto"),
        )
        manual_pill = ft.Container(
            content=manual_pill_lbl,
            alignment=ft.Alignment.CENTER,
            border_radius=8,
            padding=ft.Padding(10, 7, 10, 7),
            expand=True,
            ink=True,
            on_click=lambda e: select_mode("manual"),
        )
        style_mode_pills()

        mode_toggle = ft.Container(
            content=ft.Row([auto_pill, manual_pill], spacing=4),
            bgcolor=p["surface_alt"],
            border=ft.Border.all(1, p["border"]),
            border_radius=10,
            padding=3,
        )
        if narrow():
            mode_toggle._ui_scale_cap = 1.15  # two words side by side

        want_in = ft.TextField(
            label=f"{t('cap_header')} ({cur})",
            hint_text=t("ph_cap"),
            value=f"{data_mgr.want_limit:.2f}" if data_mgr.want_limit > 0 else "",
            keyboard_type=ft.KeyboardType.NUMBER,
        )

        def save(e):
            raw_sal = (salary_in.value or "").strip().replace(",", ".")
            sv = None
            try:
                if raw_sal:
                    sv = parse_amount(raw_sal)
                    if sv < 0:
                        raise ValueError
                salary_in.error = None
            except ValueError:
                salary_in.error = t("dlg_invalid_salary_msg")
                page.update()
                return
            if sv is not None:
                data_mgr.set_default_salary(sv)

            if selected_mode[0] == "auto":
                data_mgr.set_work_hours_mode("auto")
                hours_in.error = None
            else:
                raw_h = (hours_in.value or "").strip().replace(",", ".")
                if not raw_h:
                    data_mgr.set_work_hours(None)
                    hours_in.error = None
                else:
                    try:
                        hv = parse_amount(raw_h)
                        if hv <= 0 or hv > 744:
                            raise ValueError
                        data_mgr.set_work_hours(hv)
                        hours_in.error = None
                    except ValueError:
                        hours_in.error = t("dlg_invalid_hours_msg")
                        page.update()
                        return

            raw_w = (want_in.value or "").strip().replace(",", ".")
            if not raw_w:
                data_mgr.set_want_limit(0.0)
            else:
                try:
                    wv = parse_amount(raw_w)
                    if wv < 0:
                        raise ValueError
                    data_mgr.set_want_limit(wv)
                    want_in.error = None
                except ValueError:
                    want_in.error = t("dlg_invalid_limit_msg")
                    page.update()
                    return

            saved()
            changed = sv if sv is not None else data_mgr.default_salary
            show_toast(t("toast_salary_set", cur=cur, amount=f"{changed:,.2f}"), kind="ok")
            refresh_all()

        return [
            salary_in,
            *([period_btn] if period_btn else []),
            ft.Text(t("lbl_work_hours"), size=12, weight=ft.FontWeight.W_600, color=p["muted"]),
            mode_toggle,
            auto_hours_card,
            hours_in,
            want_in,
            ft.Container(height=4),
            ft.FilledButton(
                content=ft.Text(t("settings_btn_save_income"), size=14, weight=ft.FontWeight.W_600),
                bgcolor=p["primary"],
                color=contrast_text_for_bg(p["primary"]),
                height=None if tight_layout() else 46,
                width=400,
                on_click=save,
            ),
        ]

    def open_extra_income_sheet(edit_item: Optional[Dict[str, Any]] = None):
        """Quick bottom sheet to add, edit, or delete period Additional / Side Income."""
        if data_mgr.entries_locked:
            return
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency
        is_edit = edit_item is not None

        amt_in = ft.TextField(
            label=t("extra_inc_lbl_amount", cur=cur),
            value=f"{float(edit_item.get('amount', 0.0)):.2f}" if is_edit else "",
            keyboard_type=ft.KeyboardType.NUMBER,
            autofocus=not is_edit,
        )
        init_tag = canon_income_tag(edit_item.get("tag", "Side Income")) if is_edit else "Side Income"
        tag_dd = ft.Dropdown(
            label=t("extra_inc_lbl_tag"),
            value=init_tag if init_tag in INCOME_TAGS else "Side Income",
            options=[ft.DropdownOption(key=tg, text=tr_income_tag(lang, tg)) for tg in INCOME_TAGS],
        )
        comment_in = ft.TextField(
            label=t("extra_inc_lbl_comment"),
            hint_text=t("extra_inc_ph_comment"),
            value=str(edit_item.get("comment", "") or "") if is_edit else "",
        )
        date_in = make_date_field(
            label=t("extra_inc_lbl_date"),
            value=str(edit_item.get("date", "") or data_mgr.default_entry_date()) if is_edit else data_mgr.default_entry_date(),
        )

        def save_extra(e):
            raw_a = (amt_in.value or "").strip().replace(",", ".")
            try:
                val = parse_amount(raw_a)
                if val <= 0:
                    raise ValueError
            except ValueError:
                amt_in.error = t("err_extra_inc_amount")
                page.update()
                return
            amt_in.error = None

            d_str = (date_in.value or "").strip() or date.today().isoformat()
            if not validate_iso_date(d_str):
                date_in.error = t("dlg_invalid_date_msg")
                page.update()
                return
            date_in.error = None

            tag = canon_income_tag(tag_dd.value or "Side Income")
            comm = (comment_in.value or "").strip()
            tag_disp = tr_income_tag(lang, tag)

            if is_edit and edit_item is not None:
                data_mgr.update_extra_income(edit_item["id"], val, tag=tag, comment=comm, entry_date=d_str)
                page.pop_dialog()
                show_toast(t("toast_extra_inc_updated", cur=cur, amount=f"{val:,.2f}", tag=tag_disp), kind="ok")
            else:
                data_mgr.add_extra_income(val, tag=tag, comment=comm, entry_date=d_str)
                page.pop_dialog()
                show_toast(t("toast_extra_inc_added", cur=cur, amount=f"{val:,.2f}", tag=tag_disp), kind="ok")
            refresh_all()

        def confirm_delete_extra(e):
            if not is_edit or edit_item is None:
                return
            item_id = edit_item["id"]
            amt_val = float(edit_item.get("amount", 0.0))
            tag_disp = tr_income_tag(lang, edit_item.get("tag", "Side Income"))

            def do_del(_ev):
                page.pop_dialog()
                page.pop_dialog()
                delete_with_undo(lambda: data_mgr.delete_extra_income(item_id), t("toast_extra_inc_deleted"),
                                 refresh_all, kind="info")

            dlg = ft.AlertDialog(
                title=heading(ft.Icons.DELETE_OUTLINE_ROUNDED, ft.Text(t("dlg_del_extra_inc_title"), color=p["danger_text"], weight=ft.FontWeight.BOLD)),
                bgcolor=p["surface"],
                content=ft.Text(
                    t("dlg_del_extra_inc_msg", cur=cur, amount=f"{amt_val:,.2f}", tag=tag_disp),
                    color=p["text"],
                ),
                actions=[
                    ft.TextButton(content=ft.Text(t("mc_btn_cancel")), on_click=lambda _ev: page.pop_dialog()),
                    ft.FilledButton(
                        content=ft.Text("✕"),
                        bgcolor=p["danger"],
                        color=contrast_text_for_bg(p["danger"]),
                        on_click=do_del,
                    ),
                ],
            )
            page.show_dialog(dlg)

        btn_row: List[ft.Control] = [
            ft.FilledButton(
                content=ft.Text(
                    t("extra_inc_btn_save" if is_edit else "extra_inc_btn_add"),
                    size=14,
                    weight=ft.FontWeight.W_600,
                ),
                bgcolor=p["success"] if is_edit else p["primary"],
                color=contrast_text_for_bg(p["success"] if is_edit else p["primary"]),
                height=46,
                expand=True,
                on_click=save_extra,
            ),
        ]
        if is_edit:
            btn_row.append(
                ft.OutlinedButton(
                    content=ft.Icon(ft.Icons.DELETE_OUTLINE_ROUNDED, color=p["danger_text"], size=24),
                    height=46,
                    on_click=confirm_delete_extra,
                )
            )

        open_sheet(
            ft.Column(
                [
                    ft.Row(
                        [
                            ft.Icon(ft.Icons.ATTACH_MONEY_ROUNDED, color=p["success_text"], size=26),
                            heading(ft.Icons.PAYMENTS_OUTLINED, ft.Text(
                                t("extra_inc_edit_title" if is_edit else "extra_inc_add_title"),
                                size=18,
                                weight=ft.FontWeight.BOLD,
                                color=p["text"],
                            )),
                        ],
                        spacing=6,
                    ),
                    amt_in,
                    tag_dd,
                    comment_in,
                    date_in.control,
                    ft.Container(height=4),
                    ft.Row(btn_row, spacing=8),
                ],
                spacing=10,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            )
        )

    def open_period_sheet():
        if not data_mgr.view_mode:
            open_settings_sheet("period")

    def build_period_form(moved: Callable[[], None]) -> List[ft.Control]:
        """Salary day (1–31) and early payday, a page of the settings panel."""
        p = pal()
        lang = data_mgr.language

        def _day_opt_text(d: int) -> str:
            return t("period_day_1_option") if d == 1 else t("period_day_option", day=d)

        active_lbl = ft.Text("", size=13, weight=ft.FontWeight.W_600, color=p["primary_text"])
        next_lbl = ft.Text("", size=12, color=p["muted"])

        def refresh_period_labels():
            rng = data_mgr.format_period(compact=False)
            next_pd = nice_date(data_mgr.language, data_mgr.display_planned_next_payday)
            active_lbl.value = t("period_active_info", range=rng)
            next_lbl.value = t("period_next_payday_info", date=next_pd)

        refresh_period_labels()

        def on_salary_day_select(e):
            val = e.control.value
            if not val:
                return
            try:
                day_int = int(val)
            except (TypeError, ValueError):
                return
            data_mgr.set_salary_day(day_int)
            refresh_period_labels()
            refresh_all()
            show_toast(
                t("toast_salary_day_set", day=data_mgr.salary_day, range=data_mgr.format_period(compact=True)),
                kind="info",
            )

        salary_day_dd = ft.Dropdown(
            text_size=13,
            label=t("lbl_salary_day"),
            value=str(data_mgr.salary_day),
            expand=True,
            options=[ft.DropdownOption(key=str(d), text=_day_opt_text(d)) for d in range(1, 32)],
            on_select=on_salary_day_select,
        )

        salary_day_dd._ui_scale_cap = 1.0  # its longest choice is wider than a phone at large sizes
        period_info_card = make_card(
            padding=ft.Padding(12, 10, 12, 10),
            radius=12,
            bgcolor=p["surface_alt"],
            border_color=p["border"],
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.EVENT_REPEAT_ROUNDED, size=26, color=icon_color(ft.Icons.EVENT_REPEAT_ROUNDED, p["primary_text"])),
                    ft.Column([active_lbl, next_lbl], spacing=2, expand=True),
                ],
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

        early_in = make_date_field(
            label=t("sav_lbl_date"),
            placeholder=t("ph_date"),
            value=date.today().isoformat(),
        )

        def on_early_click(e):
            raw_dt = (early_in.value or "").strip()
            ok, info = data_mgr.preview_early_payday(raw_dt)
            if not ok or not isinstance(info, dict):
                early_in.error = str(info)
                page.update()
                return
            early_in.error = None

            if info.get("same_day_initial"):
                msg = t(
                    "dlg_early_confirm_initial_same_day",
                    new_range=info["new_range"],
                    next_payday=nice_date(lang, info["new_planned_next"]),
                )
            else:
                msg = t(
                    "dlg_early_confirm_msg",
                    close_end=nice_date(lang, info["close_end"]),
                    old_range=info["old_range"],
                    new_range=info["new_range"],
                    next_payday=nice_date(lang, info["new_planned_next"]),
                )
            if info["moved_count"] > 0:
                msg += t(
                    "dlg_early_confirm_moved",
                    count=info["moved_count"],
                    early_date=nice_date(data_mgr.language, info["early_date"]),
                )
            if info.get("carryover", 0.0) > 0:
                msg += t(
                    "dlg_early_confirm_carryover",
                    cur=data_mgr.currency,
                    carryover=f"{info['carryover']:,.2f}",
                    new_salary=f"{info['new_salary']:,.2f}",
                )

            ask, read_salary = salary_check.question(p, t, data_mgr.currency, data_mgr.default_salary) if salary_check.wanted(data_mgr) else (None, lambda: None)

            def do_confirm(e2):
                try:
                    salary_answer = read_salary()
                except ValueError:
                    return  # the field says what is wrong
                page.pop_dialog()
                ok2, res = data_mgr.trigger_early_payday(raw_dt)
                if ok2 and isinstance(res, tuple):
                    salary_check.apply(data_mgr, salary_answer)
                    moved()  # before the message, which would otherwise be what gets closed
                    old_r, new_r = res
                    if not old_r:
                        toast_txt = t("toast_early_payday_initial_done", new=new_r)
                    else:
                        toast_txt = t("toast_early_payday_done", old=old_r, new=new_r)
                    if data_mgr.carryover > 0:
                        toast_txt += t(
                            "toast_carryover_suffix",
                            cur=data_mgr.currency,
                            carryover=f"{data_mgr.carryover:,.2f}",
                        )
                    show_toast(toast_txt, kind="ok")
                else:
                    show_toast(str(res), kind="warn")
                refresh_all()

            dlg = ft.AlertDialog(
                title=heading(ft.Icons.PAYMENTS_OUTLINED, ft.Text(t("dlg_early_confirm_title"), color=p["text"])), scrollable=True,
                bgcolor=p["surface"],
                content=ft.Column([ft.Text(msg, color=p["text"], size=13), *([ask] if ask else [])], spacing=14, tight=True),
                actions=[
                    ft.TextButton(content=ft.Text(t("mc_btn_cancel")), on_click=lambda _e: page.pop_dialog()),
                    ft.FilledButton(
                        content=ft.Text(t("period_early_btn")),
                        bgcolor=p["primary"],
                        color=contrast_text_for_bg(p["primary"]),
                        on_click=do_confirm,
                    ),
                ],
            )
            page.show_dialog(dlg)

        return [
            ft.Row([salary_day_dd]),
            period_info_card,
            ft.Divider(height=10, color=p["border"]),
            ft.Text(t("period_early_hdr"), size=14, weight=ft.FontWeight.BOLD, color=p["text"]),
            ft.Text(t("period_early_hint"), size=12, color=p["muted"]),
            early_in.control,
            ft.FilledTonalButton(
                content=ft.Text(t("period_early_btn"), size=14, weight=ft.FontWeight.W_600),
                icon=ft.Icons.FAST_FORWARD_ROUNDED,
                height=None if tight_layout() else 44,
                width=400,
                on_click=on_early_click,
            ),
        ]

    # -----------------------------------------------------------------------
    # Tab 0: Home / Transactions (Clean 3-Zone Mobile Layout)
    # -----------------------------------------------------------------------

    def build_home_view() -> ft.Control:
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency
        summary = data_mgr.compute_summary()

        # Zone 1: Hero Card
        hero = build_hero_card(summary)

        # Zone 2: Single-line Quick Presets Strip + Manage pill
        # Zone 3: Transactions Header + Collapsible Search & Filters
        def compute_filtered_entries() -> List[Dict[str, Any]]:
            q = search_query.lower()
            out: List[Dict[str, Any]] = []
            for item in data_mgr.entries:
                desc = item.get("description", "")
                cat = item.get("category", "Other")
                cat_loc = tr_category(lang, cat)
                nec = item.get("necessity", "Essential")
                typ = item.get("type", "Everyday Expense")
                comm = item.get("comment", "")
                rec_grp = data_mgr.get_entry_recurring_group(item).lower() if item.get("recurring_id") is not None else ""

                if q and (
                    q not in desc.lower()
                    and q not in cat.lower()
                    and q not in cat_loc.lower()
                    and q not in comm.lower()
                    and (not rec_grp or q not in rec_grp)
                ):
                    continue
                if filter_type != "All" and typ != filter_type:
                    continue
                if filter_necessity != "All Needs/Wants" and nec != filter_necessity:
                    continue
                if filter_category != "All Categories" and cat != filter_category:
                    continue
                if tx_day[0] and entry_day(item) != tx_day[0]:
                    continue
                out.append(item)

            if sort_option == "Oldest Date":
                out.sort(key=lambda x: str(x.get("date", "")))
            elif sort_option == "Highest Price":
                out.sort(key=lambda x: float(x.get("price", 0.0)), reverse=True)
            elif sort_option == "Lowest Price":
                out.sort(key=lambda x: float(x.get("price", 0.0)))
            else:
                out.sort(key=lambda x: str(x.get("date", "")), reverse=True)
            return out

        def compute_filtered_extra_incomes() -> List[Dict[str, Any]]:
            if filter_type != "All":
                return []
            q = search_query.lower()
            out: List[Dict[str, Any]] = []
            for inc in data_mgr.extra_incomes:
                raw_tag = str(inc.get("tag", "") or "")
                loc_tag = tr_income_tag(lang, raw_tag)
                comm = str(inc.get("comment", "") or "")
                dt = str(inc.get("date", "") or "")
                if tx_day[0] and dt[:10] != tx_day[0]:
                    continue
                if q and (
                    q not in raw_tag.lower()
                    and q not in loc_tag.lower()
                    and q not in comm.lower()
                    and q not in dt.lower()
                ):
                    continue
                out.append(inc)
            if sort_option == "Oldest Date":
                out.sort(key=lambda x: (str(x.get("date", "")), int(x.get("id", 0) or 0)))
            elif sort_option == "Highest Price":
                out.sort(key=lambda x: float(x.get("amount", 0.0)), reverse=True)
            elif sort_option == "Lowest Price":
                out.sort(key=lambda x: float(x.get("amount", 0.0)))
            else:
                out.sort(key=lambda x: (str(x.get("date", "")), int(x.get("id", 0) or 0)), reverse=True)
            return out

        f_count = active_filter_count()

        def toggle_filters(e):
            nonlocal show_filters_panel
            show_filters_panel = not show_filters_panel
            render_active_tab()
            page.update()

        def reset_filters(e):
            nonlocal search_query, filter_type, filter_necessity, filter_category, sort_option, show_filters_panel
            show_filters_panel = False  # clearing the filters also puts the box away
            cancel_search_debounce()
            search_query = ""
            filter_type = "All"
            filter_necessity = "All Needs/Wants"
            filter_category = "All Categories"
            sort_option = "Newest Date"
            tx_day[0] = ""
            show_toast(t("toast_filters_cleared"), kind="info")
            render_active_tab()
            page.update()

        # A picked day belongs to the period it was picked in
        if tx_day[0] and not data_mgr.period_start.isoformat() <= tx_day[0] <= data_mgr.period_end.isoformat():
            tx_day[0] = ""

        def show_day(iso: str) -> None:
            tx_day[0] = iso
            render_active_tab()
            page.update()

        def open_spend_calendar(e) -> None:
            totals = data_mgr.spend_by_day()
            peak = max(totals.values(), default=0.0)
            over = data_mgr.calculate_daily_budget()["over_days"]
            first, last = data_mgr.period_start, data_mgr.period_end
            anchor = parse_iso_date(tx_day[0]) or min(max(date.today(), first), last)
            shown = [anchor.year * 12 + anchor.month - 1]  # months since year 0
            low, high = first.year * 12 + first.month - 1, last.year * 12 + last.month - 1
            body = ft.Column([], spacing=4, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

            def pick(iso: str) -> None:
                page.pop_dialog()
                show_day("" if tx_day[0] == iso else iso)

            def cell(year: int, month: int, day: int, weekend: bool) -> ft.Control:
                if not day:
                    return ft.Container(expand=True, height=48)
                d = date(year, month, day)
                iso = d.isoformat()
                spent = totals.get(iso, 0.0)
                inside, today, selected = first <= d <= last, d == date.today(), tx_day[0] == iso
                number = contrast_text_for_bg(p["primary"]) if today else (p["muted"] if not inside else weekend_text(p) if weekend else p["text"])
                lines: List[ft.Control] = [ft.Container(
                    content=ft.Text(str(day), size=13, weight=ft.FontWeight.BOLD, color=number),
                    bgcolor=p["primary"] if today else None, border_radius=6, padding=ft.Padding(5, 0, 5, 0),
                )]
                if spent:
                    amount = f"{spent / 1000:.1f}k" if spent >= 1000 else f"{spent:,.0f}"
                    lines.append(ft.Text(amount, size=10, weight=ft.FontWeight.W_600,
                                         color=ink(OVER_DAYS_HUE) if iso in over else p["text"], max_lines=1))
                base = weekend_fill(p, p["surface"]) if weekend else p["surface"]
                heat = 0.08 + 0.3 * (spent / peak) if spent > 0 and peak > 0 else 0.0
                return ft.Container(
                    expand=True, height=48, border_radius=6,
                    bgcolor=blend_hex_colors(base, p["primary"], max(heat, 0.07)) if inside else None,
                    border=ft.Border.all(2 if selected or iso in over else 1, p["primary"] if selected else
                                         OVER_DAYS_HUE if iso in over else with_alpha(p["primary"] if inside else p["border"], 0.45)),
                    opacity=1.0 if inside else 0.55,
                    ink=inside, on_click=(lambda _e, iso=iso: pick(iso)) if inside else None,
                    content=ft.Column(lines, spacing=0, tight=True, alignment=ft.MainAxisAlignment.CENTER,
                                      horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                    alignment=ft.Alignment.CENTER,
                )

            def month_view() -> List[ft.Control]:
                year, month = divmod(shown[0], 12)
                month += 1

                def arrow(icon, step: int) -> ft.IconButton:
                    usable = low <= shown[0] + step <= high

                    def go(_e) -> None:
                        shown[0] += step
                        body.controls = [scale_control_tree(c) for c in month_view()]
                        body.update()

                    return ft.IconButton(icon=icon, icon_size=22, on_click=go if usable else None, disabled=not usable,
                                         icon_color=p["primary"] if usable else with_alpha(p["muted"], 0.4))

                names = SHORT_WEEKDAYS.get(lang, SHORT_WEEKDAYS["en"])
                return [
                    ft.Row([
                        arrow(ft.Icons.CHEVRON_LEFT_ROUNDED, -1),
                        ft.Text(f"{FULL_MONTHS.get(lang, FULL_MONTHS['en'])[month - 1]} {year}", size=16, weight=ft.FontWeight.BOLD,
                                color=p["text"], expand=True, text_align=ft.TextAlign.CENTER),
                        arrow(ft.Icons.CHEVRON_RIGHT_ROUNDED, 1),
                    ]),
                    ft.Row([ft.Text(n, size=11, weight=ft.FontWeight.BOLD, expand=True, text_align=ft.TextAlign.CENTER,
                                    color=weekend_text(p) if i >= 5 else p["muted"]) for i, n in enumerate(names)], spacing=3),
                    *[ft.Row([cell(year, month, d, i >= 5) for i, d in enumerate(week)], spacing=3)
                      for week in calendar.monthcalendar(year, month)],
                    *([ft.Text(t("cal_over_legend"), size=11, weight=ft.FontWeight.W_600, color=ink(OVER_DAYS_HUE))] if over else []),
                    ft.Text(t("side_cal_hint_tap"), size=11, color=p["muted"]),
                ]

            body.controls = month_view()
            open_sheet(body)

        calendar_pill = ft.Container(
            content=ft.Icon(ft.Icons.CALENDAR_MONTH_OUTLINED, size=18, color=p["primary_text"] if tx_day[0] else p["muted"]),
            tooltip=t("side_calendar"),
            bgcolor=ft.Colors.with_opacity(0.14, p["primary"]) if tx_day[0] else p["surface"],
            border=ft.Border.all(1, p["primary"] if tx_day[0] else p["border"]),
            border_radius=8,
            padding=ft.Padding(10, 5, 10, 5),
            on_click=open_spend_calendar,
        )
        day_chip: List[ft.Control] = []
        if tx_day[0]:
            spent_that_day = data_mgr.spend_by_day().get(tx_day[0], 0.0)
            day_chip = [ft.Row([ft.Container(
                content=ft.Row(
                    [ft.Text(f"{nice_date(data_mgr.language, tx_day[0])} · {fmt_money(spent_that_day)}", size=13, weight=ft.FontWeight.W_600, color=p["text"]),
                     ft.Icon(ft.Icons.CLOSE_ROUNDED, size=16, color=p["danger_text"])],
                    spacing=8, tight=True,
                ),
                bgcolor=ft.Colors.with_opacity(0.14, p["primary"]), border=ft.Border.all(1, p["primary"]),
                border_radius=16, padding=ft.Padding(12, 6, 10, 6), ink=True, on_click=lambda _e: show_day(""),
            )])]

        filtered = compute_filtered_entries()
        filtered_sum = sum(float(x.get("price", 0.0)) for x in filtered)
        count_text = (
            t("count_entries_filtered", shown=len(filtered), total=len(data_mgr.entries), cur=cur, amount=f"{filtered_sum:,.2f}")
            if len(filtered) != len(data_mgr.entries)
            else t("count_entries_all", total=len(data_mgr.entries), cur=cur, amount=f"{filtered_sum:,.2f}")
        )

        count_text_ctrl = ft.Text(count_text, size=13, weight=ft.FontWeight.W_600, color=p["muted"], expand=True)
        filter_pill_icon = ft.Icon(
            ft.Icons.SEARCH_ROUNDED,
            size=18,
            color=p["primary_text"] if (show_filters_panel or f_count) else p["muted"],
        )
        filter_pill_lbl = ft.Text(
            f"{f_count}" if f_count else "",
            size=12,
            weight=ft.FontWeight.W_600,
            color=p["primary_text"] if (show_filters_panel or f_count) else p["muted"],
        )
        filter_pill = ft.Container(
            content=ft.Row([filter_pill_icon, filter_pill_lbl] if f_count else [filter_pill_icon], spacing=4, tight=True),
            tooltip=t("ph_search"),
            bgcolor=ft.Colors.with_opacity(0.14, p["primary"]) if (show_filters_panel or f_count) else p["surface"],
            border=ft.Border.all(1, p["primary"] if (show_filters_panel or f_count) else p["border"]),
            border_radius=8,
            padding=ft.Padding(10, 5, 10, 5),
            on_click=toggle_filters,
        )
        reset_btn_ctrl = ft.TextButton(
            content=ft.Text(t("btn_reset_filters"), size=11, color=p["danger_text"], weight=ft.FontWeight.W_600),
            on_click=reset_filters,
            visible=bool(f_count),
        )
        # Always in sight, next to the search pill, as an icon so the header stays as short as before
        projects_pill = ft.Container(
            content=ft.Icon(ft.Icons.FOLDER_SPECIAL_OUTLINED, size=18, color=p["muted"]),
            tooltip=t("proj_btn"),
            badge=str(sum(owed(data_mgr).values()) or "") or None,  # shares still to pay
            bgcolor=p["surface"],
            border=ft.Border.all(1, p["border"]),
            border_radius=8,
            padding=ft.Padding(10, 5, 10, 5),
            on_click=lambda e: open_project_list_sheet(),
        )

        tx_header_row = ft.Row(
            [
                count_text_ctrl,
                ft.Row([reset_btn_ctrl, projects_pill, calendar_pill, filter_pill], spacing=4, tight=True),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        tx_list_col = ft.Column([], spacing=10)
        tx_visible_limit: List[int] = [TX_PAGE_SIZE]
        refresh_tx_hook: List[Callable[..., None]] = []

        filter_panel_list: List[ft.Control] = []
        if show_filters_panel or f_count > 0:
            def _update_tx_live(reset_limit: bool = True):
                if refresh_tx_hook:
                    refresh_tx_hook[0](reset_limit=reset_limit)
                else:
                    render_active_tab()
                    page.update()

            def on_search_change(e):
                nonlocal search_query
                search_query = (e.control.value or "").strip()
                cancel_search_debounce()
                if not search_query:
                    _update_tx_live(reset_limit=True)
                    return
                gen = search_debounce_state["gen"]

                def _fire_search():
                    if search_debounce_state["gen"] != gen or selected_tab_index != 0:
                        return
                    search_debounce_state["timer"] = None
                    _update_tx_live(reset_limit=True)

                timer = threading.Timer(0.14, _fire_search)
                timer.daemon = True
                search_debounce_state["timer"] = timer
                timer.start()

            def on_cat_sel(e):
                nonlocal filter_category
                filter_category = e.control.value or "All Categories"
                _update_tx_live()

            def on_sort_sel(e):
                nonlocal sort_option
                sort_option = e.control.value or "Newest Date"
                _update_tx_live()

            def choose(setter, value) -> None:
                setter(value)
                render_active_tab()  # these buttons show the choice themselves: draw the panel again
                page.update()

            def set_type(v: str) -> None:
                nonlocal filter_type
                filter_type = v

            def set_need(v: str) -> None:
                nonlocal filter_necessity
                filter_necessity = v

            def soft_box(**kw) -> Dict[str, Any]:
                """One look for the search field and the two lists: a filled, softly rounded box."""
                return dict(dense=True, bgcolor=p["surface_alt"], filled=True, border_radius=14,
                            border_color=p["border"], focused_border_color=p["primary"], color=p["text"], **kw)

            type_toggle = ft.Container(
                padding=3, border_radius=14, bgcolor=p["surface_alt"], border=ft.Border.all(1, p["border"]),
                content=ft.Row([
                    ft.Container(
                        expand=True, height=34, border_radius=11, ink=True, alignment=ft.Alignment.CENTER,
                        bgcolor=p["primary"] if filter_type == key else None,
                        on_click=lambda e, k=key: choose(set_type, k),
                        content=ft.Text(tr_type(lang, key), size=12, weight=ft.FontWeight.BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,
                                        color=contrast_text_for_bg(p["primary"]) if filter_type == key else p["muted"]),
                    )
                    for key in ("All", "Monthly Bill", "Everyday Expense")
                ], spacing=3),
            )

            def need_chip(key: str, label: str) -> ft.Control:
                on = filter_necessity == key
                return ft.Container(
                    height=34, border_radius=17, ink=True, padding=ft.Padding(14, 0, 14, 0), alignment=ft.Alignment.CENTER,
                    bgcolor=ft.Colors.with_opacity(0.14, p["primary"]) if on else None,
                    border=ft.Border.all(1.5 if on else 1, p["primary"] if on else p["border"]),
                    on_click=lambda e, k=key: choose(set_need, k),
                    content=ft.Text(label, size=12, weight=ft.FontWeight.BOLD if on else ft.FontWeight.W_500, color=p["text"] if on else p["muted"]),
                )

            need_row = ft.Row([
                need_chip("All Needs/Wants", tr_type(lang, "All")),
                need_chip("Essential", tr_necessity(lang, "Essential")),
                need_chip("Unnecessary", tr_necessity(lang, "Unnecessary")),
            ], spacing=8)

            filter_panel_list.append(
                make_card(
                    padding=12,
                    radius=14,
                    bgcolor=p["surface"],
                    content=ft.Column(
                        [
                            ft.TextField(
                                hint_text=t("ph_search_short"),
                                prefix_icon=ft.Icons.SEARCH,
                                value=search_query,
                                on_change=on_search_change,
                                **soft_box(),
                            ),
                            type_toggle,
                            need_row,
                            ft.Row(
                                [
                                    ft.Dropdown(
                                        expand=True,
                                        label=t("csv_cat"),
                                        value=filter_category,
                                        options=[
                                            ft.DropdownOption(key="All Categories", text=tr_type(lang, "All")),
                                            *[ft.DropdownOption(key=c, text=tr_category(lang, c)) for c in CATEGORIES],
                                        ],
                                        on_select=on_cat_sel,
                                        **soft_box(),
                                    ),
                                    ft.Dropdown(
                                        expand=True,
                                        value=sort_option,
                                        options=[ft.DropdownOption(key=s, text=tr_sort(lang, s)) for s in SORT_OPTIONS],
                                        on_select=on_sort_sel,
                                        **soft_box(),
                                    ),
                                ],
                                spacing=8,
                            ),
                        ],
                        spacing=10,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    ),
                )
            )

        # Clean, Tap-to-Inspect Transaction Rows
        row_no = [0]

        def build_clean_entry_row(item: Dict[str, Any]) -> ft.Control:
            row_no[0] += 1
            item_id = item["id"]
            item_cat = item.get("category", "Other")
            cat_color = readable(CATEGORY_COLORS.get(item_cat, tone("#64748B")))
            cat_icon = CATEGORY_ICONS.get(item_cat, ft.Icons.CATEGORY)
            is_want = item.get("necessity") == "Unnecessary"
            is_rec = item.get("recurring_id") is not None
            is_paid = bool(item.get("paid", False))

            # one faint outline for every row, a little darker than the usual hairline, so a row does not melt into the page
            row_outline = blend_hex_colors(p["border"], p["text"], 0.24)
            if is_rec and is_paid:
                card_bg, card_border = p["rec_paid_bg"], row_outline
                price_col, sub_col = p["rec_paid_accent"], p["rec_paid_accent"]
                prefix = ""
            elif is_rec:
                card_bg, card_border = p["rec_bg"], row_outline
                price_col, sub_col = p["rec_accent"], p["rec_accent"]
                prefix = ""
            else:
                card_bg, card_border = p["surface"], row_outline
                price_col, sub_col = p["text"], p["muted"]
                prefix = ""

            if row_no[0] % 2 == 0:
                card_bg = blend_hex_colors(p["surface"], p["primary"], 0.09)

            entry_tags: List[ft.Control] = [
                ft.Text(nice_date(data_mgr.language, item.get("date", "")), size=12, color=sub_col),
                tag(tr_category(lang, item_cat), cat_color, p, 11),
            ]
            if is_want:
                entry_tags.append(tag(t("badge_want"), tone("#F59E0B"), p, 11))
            proj_chip = project_tag(data_mgr, item, p, 11, on_click=lambda pid: open_project_view_sheet(pid))
            if proj_chip is not None:
                entry_tags.append(proj_chip)

            mid_items: List[ft.Control] = [
                ft.Text(
                    f"{prefix}{item.get('description', '')}",
                    size=15,
                    weight=ft.FontWeight.W_600,
                    color=p["text"],
                    max_lines=2,
                    overflow=ft.TextOverflow.ELLIPSIS,
                ),
                ft.Row(entry_tags, spacing=5, run_spacing=3, wrap=True),
            ]
            if (item.get("comment") or "").strip():
                mid_items.append(
                    ft.Text(
                        item["comment"].strip(),
                        size=11,
                        italic=True,
                        color=sub_col,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    )
                )

            parent = data_mgr.linked_parent(item)
            children = data_mgr.linked_children(item)
            if parent is not None:
                entry_tags.append(tag(t("link_tag_part", name=parent.get("description", "")), p["primary"], p, 11))
            elif children:
                entry_tags.append(tag(t("link_tag_includes", total=fmt_money(sum(map(entry_amount, children)))), p["primary"], p, 11))

            right_items: List[ft.Control] = [
                ft.Text(
                    fmt_money(entry_amount(item)),
                    size=15,
                    weight=ft.FontWeight.BOLD,
                    color=sub_col if parent is not None else price_col,
                    style=ft.TextStyle(decoration=ft.TextDecoration.LINE_THROUGH) if parent is not None else None,
                ),
            ]
            fx_txt = fx.foreign_note(item)
            if fx_txt:
                mid_items.append(ft.Container(ft.Text(fx_txt, size=11, color=sub_col, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), padding=ft.Padding(0, 3, 0, 1)))
            if is_rec:
                right_items.append(
                    make_paid_toggle_btn(
                        is_paid,
                        on_click=None if data_mgr.view_mode else (lambda e, eid=item_id: on_toggle_paid(eid)),
                    )
                )
            elif not data_mgr.view_mode:
                right_items.append(ft.IconButton(
                    icon=ft.Icons.LINK_ROUNDED, icon_size=20, tooltip=t("link_tip"),
                    icon_color=p["primary"] if parent is not None or children else p["muted"],
                    on_click=lambda e, eid=item_id: open_link_dialog(eid),
                ))

            return make_card(
                bgcolor=card_bg,
                border_color=card_border,
                border_width=1.5,
                padding=ft.Padding(12, 11, 12, 11),
                radius=12,
                on_click=lambda e, it=item: open_entry_detail_sheet(it),
                content=price_under_name(right_items, ft.Row(
                    [
                        ft.Container(
                            content=ft.Icon(cat_icon, color=cat_color, size=26),
                            bgcolor=p["surface_alt"],
                            border_radius=10,
                            width=42,
                            height=42,
                            alignment=ft.Alignment.CENTER,
                        ),
                        ft.Column(mid_items, expand=True, spacing=2),
                        ft.Column(right_items, horizontal_alignment=ft.CrossAxisAlignment.END, spacing=4),
                    ],
                    spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )),
            )

        def build_extra_income_row(inc: Dict[str, Any]) -> ft.Control:
            tag_raw = str(inc.get("tag", "Side Income") or "Side Income")
            tag_disp = tr_income_tag(lang, tag_raw)
            comm = str(inc.get("comment", "") or "").strip()
            dt_str = nice_date(data_mgr.language, str(inc.get("date", "") or ""))
            amt_val = float(inc.get("amount", 0.0) or 0.0)

            mid_items: List[ft.Control] = [
                ft.Row(
                    [
                        make_pill(tag_disp, p["btn_paid_bg"], p["btn_paid_fg"]),
                        ft.Text(dt_str, size=11, color=p["muted"]),
                    ],
                    spacing=6,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            ]
            if comm:
                mid_items.append(
                    ft.Text(
                        comm,
                        size=12,
                        color=p["text"],
                        max_lines=2,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    )
                )

            return make_card(
                bgcolor=p["rec_paid_bg"],
                border_color=p["rec_paid_border"],
                padding=ft.Padding(12, 10, 12, 10),
                radius=12,
                on_click=None if data_mgr.entries_locked else (lambda e, it=inc: open_extra_income_sheet(edit_item=it)),
                content=ft.Row(
                    [
                        ft.Container(
                            content=ft.Icon(ft.Icons.TRENDING_UP_ROUNDED, color=p["success_text"], size=24),
                            bgcolor=p["surface_alt"],
                            border_radius=10,
                            width=38,
                            height=38,
                            alignment=ft.Alignment.CENTER,
                        ),
                        ft.Column(mid_items, expand=True, spacing=3),
                        ft.Text(
                            f"+{fmt_money(amt_val)}",
                            size=15,
                            weight=ft.FontWeight.BOLD,
                            color=p["success_text"],
                        ),
                    ],
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            )

        def section_header(icon, title: str, meta: str, meta_col: str, collapsed: bool, on_toggle, extra: Optional[ft.Control] = None, tooltip: Optional[str] = None) -> ft.Control:
            right: List[ft.Control] = [ft.Text(meta, size=12, weight=ft.FontWeight.BOLD, color=p["text"])]
            if extra is not None:
                right.append(extra)
            right.append(toggle_mark(collapsed, p))
            label = titled(icon, ft.Text(title, size=14, weight=ft.FontWeight.BOLD, color=p["text"], expand=True), 18)
            label.expand = True
            left: ft.Control = label
            stacked = tight_layout()
            if stacked:
                label.expand = None
                left = ft.Column([label, right.pop(0)], spacing=2, tight=True, expand=True)
            return ft.Container(
                content=ft.Row(
                    [left, ft.Row(right, spacing=6, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER)],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=8,
                ),
                **section_header_look(icon, label, p),
                height=None if stacked else HEADER_H,
                alignment=None if stacked else ft.Alignment.CENTER_LEFT,
                padding=ft.Padding(12, 6 if stacked else 0, 8, 6 if stacked else 0),
                ink=True,
                tooltip=tooltip,
                on_click=on_toggle,
            )

        def build_tx_controls(
            filtered_list: List[Dict[str, Any]],
            filtered_extra: Optional[List[Dict[str, Any]]] = None,
        ) -> List[ft.Control]:
            extra_list = filtered_extra if filtered_extra is not None else compute_filtered_extra_incomes()
            row_no[0] = 0
            due_items = sorted((x for x in filtered_list if x.get("todo_id") is not None), key=lambda x: str(x.get("date", "")))
            recurring_items = [x for x in filtered_list if x.get("recurring_id") is not None and x.get("todo_id") is None]
            other_items = [x for x in filtered_list if x.get("recurring_id") is None]
            cards: List[ft.Control] = []
            if not filtered_list and not extra_list:
                cards.append(
                    make_card(
                        padding=28,
                        radius=12,
                        bgcolor=p["surface"],
                        content=ft.Column(
                            [
                                ft.Icon(ft.Icons.RECEIPT_LONG_OUTLINED, size=44, color=icon_color(ft.Icons.RECEIPT_LONG_OUTLINED, p["muted"])),
                                ft.Text(
                                    t("empty_trans_filtered")
                                    if (data_mgr.entries or data_mgr.extra_incomes)
                                    else t(_empty_transactions_message_key(is_mobile)),
                                    color=p["muted"],
                                    text_align=ft.TextAlign.CENTER,
                                    size=13,
                                ),
                            ],
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            spacing=8,
                        ),
                    )
                )
            else:
                if extra_list:
                    inc_collapsed = bool(data_mgr.extra_income_collapsed)
                    inc_sum = sum(float(x.get("amount", 0.0) or 0.0) for x in extra_list)

                    def toggle_extra_income_section(e):
                        data_mgr.set_extra_income_collapsed(not data_mgr.extra_income_collapsed)
                        if refresh_tx_hook:
                            refresh_tx_hook[0]()
                        else:
                            render_active_tab()
                            page.update()

                    add_income_btn = None
                    if not data_mgr.entries_locked:
                        add_income_btn = ft.Container(
                            content=ft.Icon(ft.Icons.PAYMENTS_OUTLINED, size=18, color=icon_color(ft.Icons.PAYMENTS_OUTLINED)),
                            bgcolor=p["surface_alt"],
                            border=ft.Border.all(1, p["border"]),
                            border_radius=8,
                            padding=ft.Padding(5, 2, 5, 2),
                            ink=True,
                            tooltip=t("extra_inc_add_title"),
                            on_click=lambda e: open_extra_income_sheet(),
                        )
                    extra_header = section_header(
                        ft.Icons.PAYMENTS_OUTLINED,
                        t("trans_sec_extra_income", count=len(extra_list)),
                        t("trans_sec_extra_income_meta", cur=cur, amount=f"{inc_sum:,.2f}"),
                        p["success"],
                        inc_collapsed,
                        toggle_extra_income_section,
                        extra=add_income_btn,
                        tooltip=t("tip_extra_inc_expand" if inc_collapsed else "tip_extra_inc_minimize"),
                    )
                    cards.append(extra_header)
                    if not inc_collapsed:
                        for inc in extra_list:
                            cards.append(build_extra_income_row(inc))
                    if filtered_list:
                        cards.append(ft.Container(height=4))

                if recurring_items:
                    collapsed = bool(data_mgr.recurring_bills_collapsed)
                    paid_cnt = sum(1 for x in recurring_items if x.get("paid"))
                    rec_sum = sum(float(x.get("price", 0.0)) for x in recurring_items)
                    all_paid = paid_cnt == len(recurring_items)
                    meta_col = p["success"] if all_paid else p["rec_accent"]

                    def toggle_recurring_section(e):
                        data_mgr.set_recurring_bills_collapsed(not data_mgr.recurring_bills_collapsed)
                        if refresh_tx_hook:
                            refresh_tx_hook[0]()
                        else:
                            render_active_tab()
                            page.update()

                    def toggle_recurring_group_mobile(e, gk: str):
                        data_mgr.toggle_recurring_group_collapsed(gk)
                        if refresh_tx_hook:
                            refresh_tx_hook[0]()
                        else:
                            render_active_tab()
                            page.update()

                    folders_btn = None
                    if not data_mgr.view_mode:
                        folders_btn = ft.Container(
                            content=ft.Icon(ft.Icons.FOLDER_OUTLINED, size=18, color=icon_color(ft.Icons.FOLDER_OUTLINED)),
                            bgcolor=p["surface_alt"],
                            border=ft.Border.all(1, p["border"]),
                            border_radius=8,
                            padding=ft.Padding(5, 2, 5, 2),
                            ink=True,
                            tooltip=t("rg_title"),
                            on_click=lambda e: open_recurring_groups_sheet(),
                        )
                    rec_header = section_header(
                        ft.Icons.AUTORENEW_ROUNDED,
                        t("trans_sec_recurring", count=len(recurring_items)),
                        t("trans_sec_recurring_meta", paid=paid_cnt, total=len(recurring_items), cur=cur, amount=f"{rec_sum:,.2f}"),
                        meta_col,
                        collapsed,
                        toggle_recurring_section,
                        extra=folders_btn,
                        tooltip=t("tip_rec_expand" if collapsed else "tip_rec_minimize"),
                    )
                    cards.append(rec_header)
                    if not collapsed:
                        has_groups, buckets = data_mgr.bucket_recurring_items(recurring_items, is_entries=True)
                        if has_groups:
                            for gkey, gname, g_items in buckets:
                                g_collapsed = data_mgr.is_recurring_group_collapsed(gkey)
                                g_paid = sum(1 for x in g_items if x.get("paid"))
                                g_sum = sum(float(x.get("price", 0.0)) for x in g_items)
                                g_all_paid = g_paid == len(g_items)
                                g_title = (
                                    t("trans_sec_rec_group", name=gname, count=len(g_items))
                                    if gname
                                    else t("trans_sec_rec_ungrouped", count=len(g_items))
                                )
                                g_meta_col = p["success"] if g_all_paid else p["rec_accent"]
                                g_title_col = p["rec_paid_accent"] if g_all_paid else p["rec_accent"]
                                g_pill_bg = p["btn_paid_bg"] if g_all_paid else p["badge_rec_bg"]

                                figures = [
                                                    ft.Text(
                                                        t(
                                                            "trans_sec_recurring_meta",
                                                            paid=g_paid,
                                                            total=len(g_items),
                                                            cur=cur,
                                                            amount=f"{g_sum:,.2f}",
                                                        ),
                                                        size=11,
                                                        weight=ft.FontWeight.W_600,
                                                        color=g_meta_col,
                                                    ),
                                    ft.Container(content=toggle_mark(g_collapsed, p), bgcolor=g_pill_bg, border_radius=6,
                                                 padding=ft.Padding(3, 1, 3, 1)),
                                ]
                                folder_header = ft.Container(
                                    **folder_header_parts(
                                        ft.Text(g_title, size=12, weight=ft.FontWeight.BOLD, color=g_title_col, expand=True), figures),
                                    **folder_look(data_mgr.folder_color("rec", gname), p),
                                    ink=True,
                                    tooltip=t("tip_rec_group_expand" if g_collapsed else "tip_rec_group_minimize"),
                                    on_click=lambda e, gk=gkey: toggle_recurring_group_mobile(e, gk),
                                )
                                cards.append(ft.Container(content=folder_header, padding=ft.Padding(6, 0, 0, 0)))
                                if not g_collapsed:
                                    for it in g_items:
                                        cards.append(
                                            ft.Container(
                                                content=build_clean_entry_row(it),
                                                padding=ft.Padding(14, 0, 0, 0),
                                            )
                                        )
                        else:
                            for it in recurring_items:
                                cards.append(build_clean_entry_row(it))

                if due_items:
                    if recurring_items:
                        cards.append(ft.Container(height=4))
                    due_collapsed = bool(data_mgr.dues_collapsed)
                    due_paid = sum(1 for x in due_items if x.get("paid"))
                    due_sum = sum(float(x.get("price", 0.0)) for x in due_items)

                    def toggle_due_section(e):
                        data_mgr.set_dues_collapsed(not data_mgr.dues_collapsed)
                        if refresh_tx_hook:
                            refresh_tx_hook[0]()
                        else:
                            render_active_tab()
                            page.update()

                    cards.append(
                        section_header(
                            ft.Icons.CALENDAR_MONTH_OUTLINED,
                            t("trans_sec_due", count=len(due_items)),
                            t("trans_sec_due_meta", paid=due_paid, total=len(due_items), cur=cur, amount=f"{due_sum:,.2f}"),
                            p["muted"],
                            due_collapsed,
                            toggle_due_section,
                        )
                    )
                    if not due_collapsed:
                        for it in due_items:
                            cards.append(build_clean_entry_row(it))

                if (recurring_items or due_items) and other_items:
                    cards.append(ft.Container(height=4))

                if other_items:
                    other_sum = sum(float(x.get("price", 0.0)) for x in other_items)
                    other_collapsed = bool(todo_ui.get("other_collapsed"))

                    def toggle_other_section(e):
                        todo_ui["other_collapsed"] = not bool(todo_ui.get("other_collapsed"))
                        if refresh_tx_hook:
                            refresh_tx_hook[0]()
                        else:
                            render_active_tab()
                            page.update()

                    cards.append(
                        section_header(
                            ft.Icons.RECEIPT_LONG_OUTLINED,
                            t("trans_sec_other", count=len(other_items)),
                            fmt_money(other_sum),
                            p["muted"],
                            other_collapsed,
                            toggle_other_section,
                        )
                    )
                    limit = 0 if other_collapsed else tx_visible_limit[0]
                    previous_date = None
                    for it in other_items[:limit]:
                        if day_changes(previous_date, it.get("date", ""), sort_option):
                            cards.append(day_gap(p))
                        previous_date = it.get("date", "")
                        cards.append(build_clean_entry_row(it))
                    remaining = len(other_items) - limit
                    if remaining > 0 and not other_collapsed:
                        def on_show_more_tx(e):
                            tx_visible_limit[0] += TX_PAGE_SIZE
                            if refresh_tx_hook:
                                refresh_tx_hook[0](reset_limit=False)
                        cards.append(
                            ft.Container(
                                content=ft.OutlinedButton(
                                    content=ft.Text(
                                        t("btn_show_more", remaining=remaining),
                                        size=12,
                                        weight=ft.FontWeight.W_600,
                                        color=p["primary_text"],
                                    ),
                                    icon=ft.Icons.EXPAND_MORE_ROUNDED,
                                    on_click=on_show_more_tx,
                                ),
                                alignment=ft.Alignment.CENTER,
                                padding=ft.Padding(0, 4, 0, 4),
                            )
                        )
            return cards

        tx_list_col.controls = build_tx_controls(filtered)

        def refresh_filtered_tx_in_place(reset_limit: bool = True):
            if reset_limit:
                tx_visible_limit[0] = TX_PAGE_SIZE
            fc = active_filter_count()
            fl = compute_filtered_entries()
            fsum = sum(float(x.get("price", 0.0)) for x in fl)
            count_text_ctrl.value = (
                t("count_entries_filtered", shown=len(fl), total=len(data_mgr.entries), cur=cur, amount=f"{fsum:,.2f}")
                if len(fl) != len(data_mgr.entries)
                else t("count_entries_all", total=len(data_mgr.entries), cur=cur, amount=f"{fsum:,.2f}")
            )
            is_hi = bool(show_filters_panel or fc)
            col_hi = p["primary"] if is_hi else p["muted"]
            filter_pill_icon.color = col_hi
            filter_pill_lbl.color = col_hi
            filter_pill_lbl.value = f"{fc}" if fc else t("ph_search").split("...")[0][:10].strip()
            filter_pill.bgcolor = ft.Colors.with_opacity(0.14, p["primary"]) if is_hi else p["surface"]
            filter_pill.border = ft.Border.all(1, p["primary"] if is_hi else p["border"])
            reset_btn_ctrl.visible = bool(fc)
            new_cards = build_tx_controls(fl)
            for c in new_cards:
                scale_control_tree(c)
            tx_list_col.controls = new_cards
            page.update()

        refresh_tx_hook.append(refresh_filtered_tx_in_place)

        return ft.Column(
            [
                hero,
                tx_header_row,
                *day_chip,
                *filter_panel_list,
                tx_list_col,
                ft.Container(height=80),
            ],
            scroll=ft.ScrollMode.ADAPTIVE,
            expand=True,
            spacing=10,
        )

    def open_link_dialog(entry_id: int):
        link_dialog(
            page, data_mgr, entry_id, p=pal(), t=t, money=fmt_money, amount=entry_amount,
            when=lambda iso: nice_date(data_mgr.language, iso), on_changed=refresh_all,
        )

    def open_entry_detail_sheet(item: Dict[str, Any]):
        """Clean tap-to-inspect sheet with big comfortable Edit / Paid / Delete actions."""
        p = pal()
        lang = data_mgr.language
        is_rec = item.get("recurring_id") is not None
        is_paid = bool(item.get("paid", False))
        is_want = item.get("necessity") == "Unnecessary"
        cat = item.get("category", "Other")
        cat_color = readable(CATEGORY_COLORS.get(cat, tone("#64748B")))

        rows: List[ft.Control] = [
            ft.Row(
                [
                    ft.Container(
                        content=ft.Icon(CATEGORY_ICONS.get(cat, ft.Icons.CATEGORY), color=cat_color, size=31),
                        bgcolor=ft.Colors.with_opacity(0.15, cat_color),
                        border_radius=8,
                        width=48,
                        height=48,
                        alignment=ft.Alignment.CENTER,
                    ),
                    ft.Column(
                        [
                            ft.Text(item.get("description", ""), size=18, weight=ft.FontWeight.BOLD, color=p["text"]),
                            ft.Text(f"{nice_date(lang, item.get('date', ''))} • {tr_category(lang, cat)}", size=12, color=p["muted"]),
                        ],
                        spacing=2,
                        expand=True,
                    ),
                    ft.Text(fmt_money(entry_amount(item)), size=20, weight=ft.FontWeight.BOLD, color=p["text"]),
                ],
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            ft.Row(
                [
                    make_pill(
                        t("badge_want") if is_want else t("badge_need"),
                        p["badge_want_bg"] if is_want else p["badge_need_bg"],
                        p["badge_want_fg"] if is_want else p["badge_need_fg"],
                    ),
                    make_pill(
                        t("badge_recurring") if is_rec else (t("badge_bill") if item.get("type") == "Monthly Bill" else t("badge_everyday")),
                        p["badge_rec_bg"] if is_rec else (p["badge_bill_bg"] if item.get("type") == "Monthly Bill" else p["badge_day_bg"]),
                        p["badge_rec_fg"] if is_rec else (p["badge_bill_fg"] if item.get("type") == "Monthly Bill" else p["badge_day_fg"]),
                    ),
                    *(
                        [make_pill(data_mgr.get_entry_recurring_group(item), p["badge_rec_bg"], p["badge_rec_fg"])]
                        if (is_rec and data_mgr.get_entry_recurring_group(item))
                        else []
                    ),
                ],
                spacing=8,
                wrap=True,
            ),
        ]
        if (item.get("comment") or "").strip():
            rows.append(
                make_card(
                    padding=10,
                    radius=10,
                    bgcolor=p["surface_alt"],
                    content=ft.Text(item["comment"].strip(), size=13, color=p["text"]),
                )
            )

        if not is_rec:
            parent = data_mgr.linked_parent(item)
            children = data_mgr.linked_children(item)
            if parent is not None:
                rows.append(ft.Text(t("link_tag_part", name=parent.get("description", "")), size=13, color=p["primary_text"]))
            elif children:
                rows.append(ft.Text(t("link_tag_includes", total=fmt_money(sum(map(entry_amount, children)))), size=13, color=p["primary_text"]))

        if not data_mgr.entries_locked:
            if not is_rec and not data_mgr.view_mode:
                rows.append(
                    ft.OutlinedButton(
                        content=ft.Text(t("link_title"), size=13, weight=ft.FontWeight.W_600, color=p["text"]),
                        icon=ft.Icons.LINK_ROUNDED, height=44,
                        on_click=lambda e: (page.pop_dialog(), open_link_dialog(item["id"])),
                    )
                )
            if is_rec and not data_mgr.view_mode:
                if not is_paid:
                    rows.append(
                        ft.FilledButton(
                            content=ft.Text(t("btn_mark_paid_short"), size=14, weight=ft.FontWeight.BOLD),
                            icon=ft.Icons.CHECK_CIRCLE_ROUNDED,
                            bgcolor=p["success_hover"],
                            color=contrast_text_for_bg(p["success_hover"]),
                            height=44,
                            on_click=lambda e: (page.pop_dialog(), on_toggle_paid(item["id"])),
                        )
                    )
                else:
                    rows.append(
                        ft.OutlinedButton(
                            content=ft.Text(t("btn_unmark_paid"), size=14, weight=ft.FontWeight.W_600, color=p["rec_paid_accent"]),
                            icon=ft.Icons.UNDO_ROUNDED,
                            icon_color=p["rec_paid_accent"],
                            height=44,
                            on_click=lambda e: (page.pop_dialog(), on_toggle_paid(item["id"])),
                        )
                    )
            rows.append(
                ft.Row(
                    [
                        ft.FilledButton(
                            content=ft.Text(mt("edit"), size=13, weight=ft.FontWeight.W_600),
                            icon=ft.Icons.EDIT_OUTLINED,
                            bgcolor=p["primary"],
                            color=contrast_text_for_bg(p["primary"]),
                            height=44,
                            expand=True,
                            on_click=lambda e: (page.pop_dialog(), open_transaction_sheet(edit_item=item)),
                        ),
                        ft.OutlinedButton(
                            content=ft.Text("✕", size=14, color=p["danger_text"], weight=ft.FontWeight.BOLD),
                            icon=ft.Icons.DELETE_OUTLINE,
                            height=44,
                            on_click=lambda e: (page.pop_dialog(), confirm_delete_entry(item)),
                        ),
                    ],
                    spacing=10,
                )
            )

        open_sheet(ft.Column(rows, spacing=12, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH))

    # -----------------------------------------------------------------------
    # Tab 1: Recurring Bills (Clean Summary + Tap-to-Edit Cards)
    # -----------------------------------------------------------------------


    def build_recurring_view() -> ft.Control:
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency
        ref_month = data_mgr.active_display_month if data_mgr.view_mode else data_mgr.current_month
        p_s, p_e = data_mgr.period_start, data_mgr.period_end
        active_total = sum(
            float(b.get("price", 0.0))
            for b in data_mgr.visible_recurring_bills
            if is_recurring_bill_active(b, ref_month, p_s, p_e)
        )

        # Map recurring_id -> current period entry for paid status badge
        rec_entries = {e["recurring_id"]: e for e in data_mgr.entries if e.get("recurring_id") is not None}

        header_card = make_card(
            padding=18,
            radius=12,
            content=ft.Column(
                [
                    ft.Text(t("rec_list_header", count=len(data_mgr.visible_recurring_bills)), size=12, weight=ft.FontWeight.W_600, color=p["muted"]),
                    big_figure(ft.Text(f"{fmt_money(active_total)}{t('per_month_suffix')}", size=30, weight=ft.FontWeight.BOLD, color=p["text"])),
                    ft.Text(t("rec_active_total", month=data_mgr.format_period(ref_month, compact=True), cur=cur, amount=f"{active_total:,.2f}"), size=12, color=p["primary_text"], weight=ft.FontWeight.W_500),
                    ft.Row(
                        [
                            ft.FilledTonalButton(
                                content=ft.Text(t("btn_sync_rec").lstrip("↻ "), size=12),
                                icon=ft.Icons.SYNC_ROUNDED,
                                on_click=lambda e: on_manual_sync_recurring(),
                            ),
                            ft.OutlinedButton(
                                content=titled(ft.Icons.FOLDER_OUTLINED, ft.Text(t("btn_manage_rec_groups"), size=12), 18),
                                on_click=lambda e: open_recurring_groups_sheet(),
                            ),
                        ],
                        spacing=8,
                        wrap=True,
                    ) if not data_mgr.view_mode else ft.Container(),
                ],
                spacing=6,
            ),
        )

        def build_bill_card(bill: Dict[str, Any]) -> ft.Control:
            cat = bill.get("category", "Housing")
            cat_color = readable(CATEGORY_COLORS.get(cat, tone("#3B82F6")))
            status_text, status_color = recurring_bill_status(
                bill, ref_month, lang, p_s, p_e, paid_now=bool((rec_entries.get(bill["id"]) or {}).get("paid")), money=fmt_money
            )
            status_text = strip_emoji(status_text)
            end_disp = nice_date(data_mgr.language, (bill.get("end_date") or "").strip()) or t("rec_ongoing_word")
            linked = rec_entries.get(bill["id"])

            right_col_items: List[ft.Control] = [
                ft.Text(f"{fmt_money(float(bill.get('price', 0.0)))}{t('per_month_suffix')}", size=15, weight=ft.FontWeight.BOLD, color=p["text"]),
            ]
            if linked is not None:
                is_paid = bool(linked.get("paid", False))
                right_col_items.append(
                    make_paid_toggle_btn(
                        is_paid,
                        on_click=None if data_mgr.view_mode else (lambda e, eid=linked["id"]: on_toggle_paid(eid)),
                    )
                )

            return make_card(
                padding=ft.Padding(12, 11, 12, 11),
                radius=12,
                on_click=lambda e, b=bill: open_recurring_detail_sheet(b),
                content=price_under_name(right_col_items, ft.Row(
                    [
                        ft.Container(
                            content=ft.Icon(CATEGORY_ICONS.get(cat, ft.Icons.EVENT_REPEAT), color=cat_color, size=26),
                            bgcolor=p["surface_alt"],
                            border_radius=10,
                            width=42,
                            height=42,
                            alignment=ft.Alignment.CENTER,
                        ),
                        ft.Column(
                            [
                                ft.Text(bill.get("description", ""), size=15, weight=ft.FontWeight.W_600, color=p["text"], max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                                ft.Text(f"{tr_category(lang, cat)} • {nice_date(lang, bill.get('start_date', ''))} → {end_disp}", size=11, color=p["muted"]),
                                ft.Text(status_text, size=11, weight=ft.FontWeight.W_600, color=ink(status_color)),
                            ],
                            expand=True,
                            spacing=2,
                        ),
                        ft.Column(right_col_items, horizontal_alignment=ft.CrossAxisAlignment.END, spacing=4),
                    ],
                    spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )),
            )

        bill_cards: List[ft.Control] = []
        if not data_mgr.visible_recurring_bills:
            bill_cards.append(
                make_card(
                    padding=28,
                    radius=12,
                    content=ft.Column(
                        [
                            ft.Icon(ft.Icons.EVENT_REPEAT_OUTLINED, size=44, color=icon_color(ft.Icons.EVENT_REPEAT_OUTLINED, p["muted"])),
                            titled(ft.Icons.AUTORENEW_ROUNDED, ft.Text(t("rec_empty"), color=p["muted"], text_align=ft.TextAlign.CENTER, size=13), 22),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=8,
                    ),
                )
            )
        else:
            has_groups, buckets = data_mgr.bucket_recurring_items(data_mgr.visible_recurring_bills, is_entries=False)
            if has_groups:
                def toggle_bill_folder(gk: str):
                    data_mgr.toggle_recurring_group_collapsed(gk)
                    render_active_tab()
                    page.update()

                for gkey, gname, g_bills in buckets:
                    g_collapsed = data_mgr.is_recurring_group_collapsed(gkey)
                    g_title = (
                        t("trans_sec_rec_group", name=gname, count=len(g_bills))
                        if gname
                        else t("trans_sec_rec_ungrouped", count=len(g_bills))
                    )
                    g_sum = sum(float(b.get("price", 0.0)) for b in g_bills)
                    bill_cards.append(
                        ft.Container(
                            **folder_header_parts(
                                ft.Text(g_title, size=12, weight=ft.FontWeight.BOLD, color=p["rec_accent"], expand=True),
                                [ft.Text(f"{fmt_money(g_sum)}{t('per_month_suffix')}", size=11, weight=ft.FontWeight.W_600,
                                         color=p["rec_accent"]), toggle_mark(g_collapsed, p)]),
                            **folder_look(data_mgr.folder_color("rec", gname), p),
                            ink=True,
                            tooltip=t("tip_rec_group_expand" if g_collapsed else "tip_rec_group_minimize"),
                            on_click=lambda e, gk=gkey: toggle_bill_folder(gk),
                        )
                    )
                    for bill in [] if g_collapsed else g_bills:
                        bill_cards.append(ft.Container(content=build_bill_card(bill), padding=ft.Padding(10, 0, 0, 0)))
            else:
                for bill in data_mgr.visible_recurring_bills:
                    bill_cards.append(build_bill_card(bill))

        return ft.Column(
            [header_card, *bill_cards, ft.Container(height=80)],
            scroll=ft.ScrollMode.ADAPTIVE,
            expand=True,
            spacing=10,
        )

    def open_recurring_detail_sheet(bill: Dict[str, Any]):
        p = pal()
        lang = data_mgr.language
        ref_month = data_mgr.active_display_month if data_mgr.view_mode else data_mgr.current_month
        status_text, status_color = recurring_bill_status(
            bill, ref_month, lang, data_mgr.period_start, data_mgr.period_end, paid_now=data_mgr.bill_entry_paid(bill["id"]), money=fmt_money
        )
        status_text = strip_emoji(status_text)
        end_disp = nice_date(data_mgr.language, (bill.get("end_date") or "").strip()) or t("rec_ongoing_word")
        bill_group = str(bill.get("group", "") or "").strip()

        pills: List[ft.Control] = [
            make_pill(status_text, ft.Colors.with_opacity(0.15, status_color), status_color),
        ]
        if bill_group:
            pills.append(make_pill(bill_group, p["badge_rec_bg"], p["badge_rec_fg"]))

        items: List[ft.Control] = [
            ft.Row(
                [
                    ft.Column(
                        [
                            ft.Text(bill.get("description", ""), size=18, weight=ft.FontWeight.BOLD, color=p["text"]),
                            ft.Text(f"{tr_category(lang, bill.get('category', 'Housing'))} • {nice_date(lang, bill.get('start_date', ''))} → {end_disp}", size=12, color=p["muted"]),
                        ],
                        expand=True,
                        spacing=2,
                    ),
                    ft.Text(f"{fmt_money(float(bill.get('price', 0.0)))}{t('per_month_suffix')}", size=18, weight=ft.FontWeight.BOLD, color=p["text"]),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            ft.Row(pills, spacing=6, wrap=True),
        ]
        if (bill.get("comment") or "").strip():
            items.append(make_card(padding=10, radius=10, bgcolor=p["surface_alt"], content=ft.Text(bill["comment"].strip(), size=13, color=p["text"])))

        if not data_mgr.view_mode:
            items.append(
                ft.Row(
                    [
                        ft.FilledButton(
                            content=ft.Text(mt("edit"), size=13, weight=ft.FontWeight.W_600),
                            icon=ft.Icons.EDIT_OUTLINED,
                            bgcolor=p["primary"],
                            color=contrast_text_for_bg(p["primary"]),
                            height=44,
                            expand=True,
                            on_click=lambda e: (page.pop_dialog(), open_recurring_sheet(edit_bill=bill)),
                        ),
                        ft.OutlinedButton(
                            content=ft.Text("✕", size=14, color=p["danger_text"], weight=ft.FontWeight.BOLD),
                            icon=ft.Icons.DELETE_OUTLINE,
                            height=44,
                            on_click=lambda e: (page.pop_dialog(), confirm_delete_recurring(bill)),
                        ),
                    ],
                    spacing=10,
                )
            )
        open_sheet(ft.Column(items, spacing=12, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH))

    # -----------------------------------------------------------------------
    # Tab 2: Impulse Control & Wishlist (Clean Shield Hero + Cooldown Cards)
    # -----------------------------------------------------------------------

    def build_impulse_view() -> ft.Control:
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency
        s = data_mgr.compute_summary()
        want_total = s["wants_spent"]
        want_limit = s["want_limit"]
        resisted_total = s["total_resisted"]
        salary = s["salary"]
        hourly_rate = s["hourly_rate"]

        # 1. Impulse Shield Hero + Want Cap Progress
        if want_limit > 0:
            w_pct = min(1.0, max(0.0, want_total / want_limit))
            bar_col = tone("#10B981") if w_pct < 0.75 else (tone("#F59E0B") if w_pct < 1.0 else tone("#F43F5E"))
            cap_text = (
                t("cap_ok_msg", cur=cur, spent=f"{want_total:,.2f}", cap=f"{want_limit:,.2f}", pct=f"{(want_total / want_limit) * 100:.0f}", left=f"{want_limit - want_total:,.2f}")
                if want_total <= want_limit
                else t("cap_over_msg", cur=cur, spent=f"{want_total:,.2f}", cap=f"{want_limit:,.2f}", over=f"{want_total - want_limit:,.2f}")
            )
        else:
            w_pct = 0.0
            bar_col = p["muted"]
            cap_text = t("cap_unset_msg", cur=cur, spent=f"{want_total:,.2f}")

        def on_mindful_toggle(e):
            val = bool(e.control.value)
            data_mgr.set_mindful_check(val)
            show_toast(t("toast_mindful_on") if val else t("toast_mindful_off"), kind="info")

        shield_hero = make_card(
            padding=18,
            radius=12,
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Text(t("kpi_resisted_title"), size=12, weight=ft.FontWeight.W_600, color=p["muted"]),
                                    big_figure(ft.Text(fmt_money(resisted_total), size=30, weight=ft.FontWeight.BOLD, color=p["success_text"])),
                                    ft.Text(t("kpi_resisted_sub_detail", resisted=s["resisted_count"], wishlist=s["wishlist_count"]), size=12, color=p["muted"]),
                                ],
                                spacing=2,
                                expand=True,
                            ),
                            ft.FilledTonalButton(
                                content=ft.Text(t("btn_set_cap"), size=11),
                                on_click=lambda e: open_income_sheet(),
                            ) if not data_mgr.view_mode else ft.Container(),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                    ft.Divider(height=10, color=p["border"]),
                    titled(ft.Icons.FLAG_OUTLINED, ft.Text(t("cap_header"), size=12, weight=ft.FontWeight.W_600, color=p["text"]), 22),
                    ft.ProgressBar(value=w_pct, color=bar_col, bgcolor=p["progress_track"], height=7, border_radius=4),
                    ft.Text(cap_text, size=11, color=p["muted"]),
                    ft.Row([ft.Switch(value=data_mgr.mindful_check, on_change=on_mindful_toggle), ft.Text(t("mindful_switch"), color=p["text"], expand=True)], spacing=8),
                ],
                spacing=6,
            ),
        )

        # 2. Primary Action Pair + Quick Want Presets
        action_controls: List[ft.Control] = []
        if not data_mgr.view_mode:
            pair: List[ft.Control] = [
                        ft.FilledButton(
                            content=ft.Text(t("btn_put_wishlist"), size=12, weight=ft.FontWeight.W_600),
                            icon=ft.Icons.TIMER_OUTLINED,
                            bgcolor=p["primary"],
                            color=contrast_text_for_bg(p["primary"]),
                            height=44,
                            expand=True,
                            on_click=lambda e: open_wishlist_sheet(),
                        ),
                        ft.FilledButton(
                            content=ft.Text(t("btn_resist_now"), size=12, weight=ft.FontWeight.W_600),
                            icon=ft.Icons.SAVINGS_OUTLINED,
                            bgcolor=p["success"],
                            color=contrast_text_for_bg(p["success"]),
                            height=44,
                            expand=True,
                            on_click=lambda e: open_instant_resist_sheet(),
                        ),
            ]
            if tight_layout():
                for button in pair:
                    button.expand, button.height = None, None
                action_controls.append(ft.Column(pair, spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH))
            else:
                action_controls.append(ft.Row(pair, spacing=10))

        want_presets = [pr for pr in data_mgr.presets if pr.get("necessity") == "Unnecessary"][:6]
        if want_presets and not data_mgr.view_mode:
            pills = []
            for pr in want_presets:
                pv = float(pr.get("price", 0.0))
                lbl = f"{pr.get('label', pr.get('description', ''))}" + (f" • {cur}{pv:g}" if pv > 0 else "")
                pills.append(
                    ft.Container(
                        content=ft.Text(lbl, size=12, weight=ft.FontWeight.W_600, color=p["chip_want_fg"]),
                        bgcolor=p["chip_want_bg"],
                        border=ft.Border.all(1, p["chip_want_border"]),
                        border_radius=8,
                        padding=ft.Padding(12, 7, 12, 7),
                        on_click=lambda e, preset=pr: open_wishlist_sheet(prefill=preset),
                    )
                )
            action_controls.append(ft.Row(pills, scroll=ft.ScrollMode.AUTO, spacing=8))

        # 3. Cooling-Off Wishlist Cards
        wish_total = sum(float(w.get("price", 0.0)) for w in data_mgr.wishlist)
        wish_cards: List[ft.Control] = [
            ft.Row([titled(ft.Icons.HOURGLASS_EMPTY_ROUNDED, ft.Text(t("wish_list_header", count=len(data_mgr.wishlist), cur=cur, total=f"{wish_total:,.2f}"), size=13, weight=ft.FontWeight.BOLD, color=p["text"], expand=True), 22)]),
        ]
        if not data_mgr.wishlist:
            wish_cards.append(
                make_card(
                    padding=22,
                    radius=12,
                    content=ft.Text(t("wish_empty"), color=p["muted"], size=12, text_align=ft.TextAlign.CENTER),
                )
            )
        else:
            now_dt = datetime.now()
            for item in data_mgr.wishlist:
                w_price = float(item.get("price", 0.0))
                rem_sec, status_str = format_cooldown_remaining(item.get("created_at", ""), int(item.get("cooldown_hours", 48)), now=now_dt, lang=lang)
                status_str = strip_emoji(status_str)
                status_col = p["success"] if rem_sec <= 0 else p["warning"]
                work_str = (
                    t("wish_work_hrs", hrs=f"{w_price / hourly_rate:.1f}", pct=f"{(w_price / salary) * 100:.1f}")
                    if salary > 0 and hourly_rate > 0
                    else ""
                )
                cat_disp = tr_category(lang, item.get("category", "Shopping"))

                card_body: List[ft.Control] = [
                    ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Text(item.get("description", ""), size=15, weight=ft.FontWeight.BOLD, color=p["text"]),
                                    ft.Text(f"{cat_disp}{work_str}", size=11, color=p["muted"]),
                                ],
                                expand=True,
                                spacing=2,
                            ),
                            ft.Column(
                                [
                                    ft.Text(fmt_money(w_price), size=16, weight=ft.FontWeight.BOLD, color=p["text"]),
                                    make_pill(status_str, ft.Colors.with_opacity(0.15, status_col), status_col),
                                ],
                                horizontal_alignment=ft.CrossAxisAlignment.END,
                                spacing=4,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                ]
                if not data_mgr.view_mode:
                    card_body.append(
                        ft.Row(
                            [
                                ft.FilledButton(
                                    content=ft.Text(t("btn_wish_resist"), size=12, weight=ft.FontWeight.W_600),
                                    bgcolor=p["success"],
                                    color=contrast_text_for_bg(p["success"]),
                                    expand=True,
                                    on_click=lambda e, w=item: on_resist_wishlist(w),
                                ),
                                ft.OutlinedButton(
                                    content=titled(ft.Icons.SHOPPING_CART_OUTLINED, ft.Text(t("btn_wish_buy"), size=12, color=p["warning_text"]), 18),
                                    on_click=lambda e, w=item: on_buy_wishlist(w),
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.CLOSE_ROUNDED,
                                    icon_size=22,
                                    icon_color=p["muted"],
                                    on_click=lambda e, wid=item["id"]: on_remove_wishlist(wid),
                                ),
                            ],
                            spacing=8,
                        )
                    )
                wish_cards.append(make_card(padding=14, radius=12, content=ft.Column(card_body, spacing=10)))

        # 4. Resisted History
        resisted_section: List[ft.Control] = [
            ft.Row([titled(ft.Icons.EMOJI_EVENTS_OUTLINED, ft.Text(t("resisted_list_header", count=len(data_mgr.resisted), cur=cur, total=f"{resisted_total:,.2f}"), size=13, weight=ft.FontWeight.BOLD, color=p["success_text"], expand=True), 22)]),
        ]
        if not data_mgr.resisted:
            resisted_section.append(
                make_card(padding=20, radius=12, content=ft.Text(t("resisted_empty"), color=p["muted"], size=12, text_align=ft.TextAlign.CENTER))
            )
        else:
            for r in data_mgr.resisted:
                resisted_section.append(
                    make_card(
                        padding=ft.Padding(12, 10, 12, 10),
                        radius=12,
                        content=ft.Row(
                            [
                                ft.Column(
                                    [
                                        ft.Text(r.get("description", ""), size=14, weight=ft.FontWeight.W_600, color=p["text"]),
                                        ft.Text(f"{nice_date(data_mgr.language, r.get('date', ''))} • {tr_category(lang, r.get('category', 'Other'))}", size=11, color=p["muted"]),
                                    ],
                                    expand=True,
                                    spacing=2,
                                ),
                                ft.Text(f"+{fmt_money(float(r.get('price', 0.0)))}", size=15, weight=ft.FontWeight.BOLD, color=p["success_text"]),
                                ft.IconButton(
                                    icon=ft.Icons.CLOSE_ROUNDED,
                                    icon_size=22,
                                    icon_color=p["muted"],
                                    on_click=lambda e, rid=r["id"]: on_remove_resisted(rid),
                                ) if not data_mgr.view_mode else ft.Container(),
                            ],
                            spacing=8,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    )
                )

        return ft.Column(
            [shield_hero, *action_controls, *wish_cards, ft.Container(height=4), *resisted_section, ft.Container(height=80)],
            scroll=ft.ScrollMode.ADAPTIVE,
            expand=True,
            spacing=10,
        )

    # -----------------------------------------------------------------------
    # Tab 3: Standalone Savings Vault (Carries Over Across All Periods)
    # -----------------------------------------------------------------------

    def open_savings_withdraw_warning(
        amount: float,
        date_str: str,
        source: str,
        note: str,
    ):
        """Explicit withdrawal warning dialog showing balance drop & future growth impact."""
        p = pal()
        cur = data_mgr.currency
        bal_before = data_mgr.get_savings_balance()
        bal_after = max(0.0, round(bal_before - amount, 2))
        drop_pct = (amount / bal_before * 100.0) if bal_before > 0 else 100.0
        apy = float(data_mgr.savings_apy)
        yrs = int(data_mgr.savings_proj_years)
        future_val = amount * ((1.0 + apy / 100.0 / 12.0) ** (yrs * 12)) if apy > 0 else amount

        body_items: List[ft.Control] = [
            ft.Container(
                content=ft.Text(
                    t("sav_withdraw_warn_badge").strip(),
                    size=11,
                    weight=ft.FontWeight.BOLD,
                    color=contrast_text_for_bg(tone("#F43F5E")),
                ),
                bgcolor=tone("#F43F5E"),
                border_radius=8,
                padding=ft.Padding(10, 5, 10, 5),
            ),
            ft.Text(
                t("sav_withdraw_warn_prompt", cur=cur, amount=f"{amount:,.2f}"),
                size=14,
                weight=ft.FontWeight.BOLD,
                color=p["text"],
            ),
            make_card(
                padding=ft.Padding(12, 10, 12, 10),
                radius=10,
                bgcolor=p["surface_alt"],
                accent_left=tone("#F43F5E"),
                content=ft.Text(
                    t(
                        "sav_withdraw_warn_balance",
                        cur=cur,
                        before=f"{bal_before:,.2f}",
                        after=f"{bal_after:,.2f}",
                        pct=f"{drop_pct:.1f}",
                    ),
                    size=13,
                    weight=ft.FontWeight.W_600,
                    color=ink(tone("#F43F5E")),
                ),
            ),
            ft.Text(t("sav_withdraw_warn_note"), size=12, color=p["muted"]),
        ]
        if apy > 0 and future_val > amount + 0.01:
            body_items.append(
                ft.Text(
                    t(
                        "sav_withdraw_warn_growth",
                        apy=f"{apy:g}",
                        years=yrs,
                        cur=cur,
                        amount=f"{amount:,.2f}",
                        future=f"{future_val:,.2f}",
                    ),
                    size=12,
                    weight=ft.FontWeight.W_600,
                    color=ink(tone("#F59E0B")),
                )
            )
        body_items.append(
            ft.Text(
                t("sav_withdraw_warn_question"),
                size=13,
                weight=ft.FontWeight.W_600,
                color=p["text"],
            )
        )

        def do_withdraw(e):
            page.pop_dialog()
            try:
                data_mgr.add_savings_entry(
                    "withdraw",
                    amount,
                    date_str=date_str,
                    note=note,
                    source=source,
                )
            except ValueError as err:
                show_toast(str(err), kind="warn")
                return
            new_bal = data_mgr.get_savings_balance()
            show_toast(
                t("sav_toast_withdrawn", cur=cur, amount=f"{amount:,.2f}", total=f"{new_bal:,.2f}"),
                kind="warn",
            )
            refresh_all()

        dlg = ft.AlertDialog(
            title=titled(ft.Icons.WARNING_AMBER_ROUNDED, ft.Text(t("sav_withdraw_warn_title"), color=p["text"], size=17, weight=ft.FontWeight.BOLD), 18),
            bgcolor=p["surface"],
            content=ft.Column(body_items, spacing=10, tight=True),
            actions=[
                ft.FilledTonalButton(
                    content=ft.Text(t("sav_withdraw_cancel_btn"), weight=ft.FontWeight.W_600),
                    on_click=lambda e: page.pop_dialog(),
                ),
                ft.FilledButton(
                    content=ft.Text(t("sav_withdraw_confirm_btn"), weight=ft.FontWeight.BOLD),
                    bgcolor=tone("#F43F5E"),
                    color=contrast_text_for_bg(tone("#F43F5E")),
                    on_click=do_withdraw,
                ),
            ],
        )
        page.show_dialog(dlg)

    def open_savings_entry_sheet(initial_mode: str = "deposit"):
        """Bottom sheet to add money to savings or request a withdrawal (with warning)."""
        if data_mgr.view_mode:
            return
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency
        mode_state = ["withdraw" if initial_mode == "withdraw" else "deposit"]

        amt_in = ft.TextField(
            label=t("sav_lbl_amount", cur=cur),
            hint_text=t("sav_ph_amount"),
            keyboard_type=ft.KeyboardType.NUMBER,
            autofocus=True,
        )
        date_in = make_date_field(
            label=t("sav_lbl_date"),
            value=date.today().isoformat(),
        )
        src_dd = ft.Dropdown(
            label=t("sav_lbl_bucket"),
            value=SAVINGS_SOURCES[0],
            options=[
                ft.DropdownOption(key=s, text=tr_savings_source(lang, s))
                for s in SAVINGS_SOURCES
            ],
        )
        note_in = ft.TextField(
            label=t("sav_lbl_note"),
            hint_text=t("sav_ph_note"),
        )
        err_txt = ft.Text("", size=12, color=ink(tone("#F43F5E")), visible=False)

        submit_btn = ft.FilledButton(
            content=titled(ft.Icons.ADD_CIRCLE_OUTLINE_ROUNDED, ft.Text(t("sav_btn_deposit"), size=14, weight=ft.FontWeight.BOLD), 18),
            bgcolor=p["primary"],
            color=contrast_text_for_bg(p["primary"]),
            height=46,
            width=400,
        )

        dep_pill = ft.Container(expand=True, border_radius=8, padding=ft.Padding(10, 9, 10, 9), alignment=ft.Alignment.CENTER)
        wd_pill = ft.Container(expand=True, border_radius=8, padding=ft.Padding(10, 9, 10, 9), alignment=ft.Alignment.CENTER)

        def sync_mode_ui():
            is_wd = mode_state[0] == "withdraw"
            dep_pill.bgcolor = p["primary"] if not is_wd else p["surface_alt"]
            dep_pill.border = ft.Border.all(1, p["primary"] if not is_wd else p["border"])
            dep_pill.content = ft.Text(
                t("sav_btn_deposit"),
                size=12,
                weight=ft.FontWeight.BOLD,
                color=contrast_text_for_bg(p["primary"]) if not is_wd else p["muted"],
            )
            wd_pill.bgcolor = tone("#F43F5E") if is_wd else p["surface_alt"]
            wd_pill.border = ft.Border.all(1, tone("#F43F5E") if is_wd else p["border"])
            wd_pill.content = ft.Text(
                t("sav_btn_withdraw"),
                size=12,
                weight=ft.FontWeight.BOLD,
                color=contrast_text_for_bg(tone("#F43F5E")) if is_wd else p["muted"],
            )
            submit_btn.content = ft.Text(
                t("sav_btn_withdraw") if is_wd else t("sav_btn_deposit"),
                size=14,
                weight=ft.FontWeight.BOLD,
            )
            submit_btn.bgcolor = tone("#F43F5E") if is_wd else p["primary"]
            err_txt.visible = False

        def set_mode(new_mode: str):
            mode_state[0] = new_mode
            sync_mode_ui()
            page.update()

        dep_pill.on_click = lambda e: set_mode("deposit")
        wd_pill.on_click = lambda e: set_mode("withdraw")
        sync_mode_ui()

        def add_quick_amount(delta: float):
            try:
                cur_val = parse_amount((amt_in.value or "0").replace(",", ".").strip() or "0")
            except ValueError:
                cur_val = 0.0
            amt_in.value = f"{cur_val + delta:g}"
            err_txt.visible = False
            page.update()

        quick_row = ft.Row(
            [
                ft.Text(t("sav_quick_lbl"), size=12, color=p["muted"]),
                *[
                    ft.Container(
                        content=ft.Text(f"+{cur}{q}", size=12, weight=ft.FontWeight.W_600, color=p["primary_text"]),
                        bgcolor=p["surface_alt"],
                        border=ft.Border.all(1, p["border"]),
                        border_radius=8,
                        padding=ft.Padding(10, 5, 10, 5),
                        on_click=lambda e, v=q: add_quick_amount(v),
                    )
                    for q in (25, 50, 100, 250)
                ],
            ],
            spacing=6,
            scroll=ft.ScrollMode.AUTO,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        def on_submit(e):
            raw_amt = (amt_in.value or "").replace(",", ".").strip()
            try:
                val = round(parse_amount(raw_amt), 2)
                if val <= 0:
                    raise ValueError
            except ValueError:
                err_txt.value = t("sav_err_invalid_amount")
                err_txt.visible = True
                page.update()
                return

            d_str = (date_in.value or "").strip()
            if not validate_iso_date(d_str):
                err_txt.value = t("err_date")
                err_txt.visible = True
                page.update()
                return

            src = src_dd.value or SAVINGS_SOURCES[0]
            note = (note_in.value or "").strip()

            if mode_state[0] == "withdraw":
                bal = data_mgr.get_savings_balance()
                if val > bal + 1e-6:
                    err_txt.value = t(
                        "sav_err_insufficient_msg",
                        cur=cur,
                        amount=f"{val:,.2f}",
                        bal=f"{bal:,.2f}",
                    )
                    err_txt.visible = True
                    page.update()
                    return
                page.pop_dialog()
                open_savings_withdraw_warning(val, d_str, src, note)
                return

            data_mgr.add_savings_entry("deposit", val, date_str=d_str, note=note, source=src)
            new_bal = data_mgr.get_savings_balance()
            page.pop_dialog()
            show_toast(
                t("sav_toast_deposited", cur=cur, amount=f"{val:,.2f}", total=f"{new_bal:,.2f}"),
                kind="ok",
            )
            refresh_all()

        submit_btn.on_click = on_submit

        open_sheet(
            ft.Column(
                [
                    heading(ft.Icons.SAVINGS_OUTLINED, ft.Text(t("sav_form_title"), size=17, weight=ft.FontWeight.BOLD, color=p["text"])),
                    ft.Row([dep_pill, wd_pill], spacing=8),
                    amt_in,
                    quick_row,
                    date_in.control,
                    src_dd,
                    note_in,
                    err_txt,
                    submit_btn,
                ],
                scroll=ft.ScrollMode.ADAPTIVE,
                spacing=10,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            )
        )

    def open_savings_proj_custom_sheet(default_monthly: float):
        """Bottom sheet for custom monthly contribution, extra boost, and APY % simulation."""
        p = pal()
        cur = data_mgr.currency
        cur_monthly = savings_custom_monthly if savings_custom_monthly is not None else default_monthly
        monthly_in = ft.TextField(
            label=t("sav_proj_monthly", cur=cur),
            value=f"{cur_monthly:g}",
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        boost_in = ft.TextField(
            label=t("sav_proj_boost", cur=cur),
            value=f"{data_mgr.savings_proj_extra:g}",
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        apy_in = ft.TextField(
            label=t("sav_proj_apy"),
            value=f"{data_mgr.savings_apy:g}",
            keyboard_type=ft.KeyboardType.NUMBER,
        )

        def apply_custom(e):
            nonlocal savings_custom_monthly
            try:
                m_val = max(0.0, round(parse_amount((monthly_in.value or "0").replace(",", ".").strip() or "0"), 2))
            except ValueError:
                m_val = default_monthly
            try:
                ex_val = max(0.0, round(parse_amount((boost_in.value or "0").replace(",", ".").strip() or "0"), 2))
            except ValueError:
                ex_val = data_mgr.savings_proj_extra
            try:
                apy_val = max(0.0, min(50.0, round(parse_amount((apy_in.value or "0").replace(",", ".").strip() or "0"), 2)))
            except ValueError:
                apy_val = data_mgr.savings_apy
            savings_custom_monthly = m_val
            data_mgr.set_savings_projection_prefs(apy=apy_val, extra=ex_val)
            page.pop_dialog()
            render_active_tab()
            page.update()

        def reset_auto(e):
            nonlocal savings_custom_monthly
            savings_custom_monthly = None
            page.pop_dialog()
            render_active_tab()
            page.update()

        open_sheet(
            ft.Column(
                [
                    heading(ft.Icons.TRENDING_UP_ROUNDED, ft.Text(t("sav_charts_title"), size=17, weight=ft.FontWeight.BOLD, color=p["text"])),
                    monthly_in,
                    boost_in,
                    apy_in,
                    ft.Row(
                        [
                            ft.OutlinedButton(
                                content=ft.Text(t("sav_proj_auto_btn")),
                                expand=True,
                                height=44,
                                on_click=reset_auto,
                            ),
                            ft.FilledButton(
                                content=ft.Text(t("btn_save"), weight=ft.FontWeight.BOLD),
                                bgcolor=p["primary"],
                                color=contrast_text_for_bg(p["primary"]),
                                expand=True,
                                height=44,
                                on_click=apply_custom,
                            ),
                        ],
                        spacing=8,
                    ),
                ],
                spacing=10,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            )
        )

    def confirm_delete_savings_entry(item: Dict[str, Any]):
        if data_mgr.view_mode:
            return
        p = pal()
        cur = data_mgr.currency
        is_wd = item.get("type") == "withdraw"
        amt = float(item.get("amount", 0.0))
        kind_lbl = t("sav_badge_withdraw") if is_wd else t("sav_badge_deposit")

        def do_del(e):
            page.pop_dialog()
            delete_with_undo(lambda: data_mgr.delete_savings_entry(item.get("id")),
                             t("sav_toast_deleted", cur=cur, amount=f"{amt:,.2f}"), refresh_all, kind="info")

        dlg = ft.AlertDialog(
            title=heading(ft.Icons.DELETE_OUTLINE_ROUNDED, ft.Text(t("sav_del_title"), color=p["text"])),
            bgcolor=p["surface"],
            content=ft.Text(
                t("sav_del_msg", kind=kind_lbl, cur=cur, amount=f"{amt:,.2f}", date=nice_date(data_mgr.language, item.get("date", ""))),
                color=p["text"],
                size=13,
            ),
            actions=[
                ft.TextButton(content=ft.Text(t("mc_btn_cancel")), on_click=lambda e: page.pop_dialog()),
                ft.FilledButton(
                    content=ft.Text(t("btn_delete")),
                    bgcolor=tone("#F43F5E"),
                    color=contrast_text_for_bg(tone("#F43F5E")),
                    on_click=do_del,
                ),
            ],
        )
        page.show_dialog(dlg)

    def build_savings_view() -> ft.Control:
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency
        stats = data_mgr.get_savings_stats()

        total_bal = float(stats["total_balance"])
        this_net = float(stats["this_month_net"])
        avg_m = float(stats["avg_monthly"])
        streak = int(stats["streak_months"])
        best_m = stats["best_month"]
        runway = stats["runway_months"]
        ess_cost = float(stats["essential_cost"])

        # --- 1. Standalone Vault Hero Card ---
        def sav_mini_stat(label: str, value: str, color: str) -> ft.Control:
            if tight_layout():  # one figure per line: three across broke the words
                return ft.Container(
                    bgcolor=p["surface_alt"], border_radius=8, padding=ft.Padding(8, 7, 8, 7),
                    content=ft.Row([ft.Text(label, size=10, color=p["muted"], expand=True),
                                    ft.Text(value, size=13, weight=ft.FontWeight.BOLD, color=ink(color))], spacing=8),
                )
            return ft.Container(
                expand=True,
                bgcolor=p["surface_alt"],
                border_radius=8,
                padding=ft.Padding(8, 7, 8, 7),
                content=ft.Column(
                    [
                        ft.Text(label, size=10, color=p["muted"]),
                        ft.Text(value, size=13, weight=ft.FontWeight.BOLD, color=ink(color)),
                    ],
                    spacing=2,
                ),
            )

        month_sign = "+" if this_net >= 0 else "-"
        month_col = tone("#10B981") if this_net >= 0 else tone("#F43F5E")
        runway_val = t("sav_kpi_runway_val", months=f"{runway:.1f}") if runway is not None else "—"
        avg_val = fmt_money(avg_m, 0) if avg_m > 0 else "—"

        hero_meta_parts = [
            t("sav_kpi_total_sub", dep=stats["deposit_count"], wd=stats["withdraw_count"]),
        ]
        if streak > 0 or best_m is not None:
            best_str = f"{cur}{best_m[1]:,.0f}" if best_m is not None else "—"
            hero_meta_parts.append(t("sav_kpi_avg_sub", streak=streak, best=best_str))
        elif ess_cost > 0:
            hero_meta_parts.append(t("sav_kpi_runway_sub", cur=cur, cost=f"{ess_cost:,.0f}"))

        hero_controls: List[ft.Control] = [
            ft.Row(
                [
                    ft.Column(
                        [
                            ft.Row([titled(ft.Icons.SAVINGS_OUTLINED, ft.Text(t("sav_hdr_title"), size=16, weight=ft.FontWeight.BOLD, color=p["text"], expand=True), 22)]),
                            ft.Text(t("sav_hdr_subtitle"), size=11, color=p["muted"]),
                        ],
                        spacing=2,
                        expand=True,
                    ),
                    ft.Container(
                        content=ft.Icon(ft.Icons.SAVINGS_ROUNDED, size=29, color=icon_color(ft.Icons.SAVINGS_ROUNDED, p["primary_text"])),
                        bgcolor=p["surface_alt"],
                        border_radius=10,
                        width=42,
                        height=42,
                        alignment=ft.Alignment.CENTER,
                    ),
                ],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            big_figure(ft.Text(fmt_money(total_bal), size=32, weight=ft.FontWeight.BOLD, color=p["text"])),
            ft.Text(" • ".join(hero_meta_parts), size=11, color=p["muted"]),
            (ft.Column if tight_layout() else ft.Row)(
                [
                    sav_mini_stat(t("sav_kpi_month"), f"{month_sign}{cur}{abs(this_net):,.0f}", month_col),
                    sav_mini_stat(t("sav_kpi_avg"), avg_val, p["text"]),
                    sav_mini_stat(t("sav_kpi_runway"), runway_val, p["text"]),
                ],
                spacing=8,
            ),
        ]
        if not data_mgr.view_mode:
            def hero_action(icon: str, label: str, mode: str) -> ft.Control:
                """A tinted, outlined button in the theme's accent, so both actions look alike."""
                accent = p["primary"]
                text_col = ink(accent)
                return ft.Container(
                    expand=True,
                    height=44,
                    border_radius=12,
                    bgcolor=ft.Colors.with_opacity(0.12, accent),
                    border=ft.Border.all(1.5, accent),
                    alignment=ft.Alignment.CENTER,
                    ink=True,
                    on_click=lambda e: open_savings_entry_sheet(mode),
                    content=ft.Row(
                        [*([] if tight_layout() else [ft.Icon(icon, size=18, color=text_col)]),
                         ft.Text(label, size=13, weight=ft.FontWeight.BOLD, color=text_col)],
                        spacing=8,
                        tight=True,
                        alignment=ft.MainAxisAlignment.CENTER,
                    ),
                )

            hero_controls.append(
                ft.Row(
                    [
                        hero_action(ft.Icons.ADD, t("sav_hero_deposit"), "deposit"),
                        hero_action(ft.Icons.REMOVE, t("sav_hero_withdraw"), "withdraw"),
                    ],
                    spacing=8,
                )
            )

        vault_hero = make_card(
            padding=ft.Padding(14, 14, 14, 14),
            radius=12,
            bgcolor=p["surface"],
            content=ft.Column(hero_controls, spacing=10),
        )

        # --- 3. Monthly Net Contributions Chart (Last 6 Months) ---
        recent_months = stats["monthly_series"][-6:]
        has_any_monthly = any(abs(m[1]) > 0.005 for m in recent_months)
        if not has_any_monthly:
            monthly_chart_body: ft.Control = ft.Container(
                padding=ft.Padding(10, 18, 10, 18),
                alignment=ft.Alignment.CENTER,
                content=ft.Text(t("sav_chart_monthly_empty"), size=12, color=p["muted"], text_align=ft.TextAlign.CENTER),
            )
        else:
            max_abs = max(max(abs(m[1]) for m in recent_months), 1.0)
            bar_cols: List[ft.Control] = []
            for ym, net_v, _dep_v, _wd_v in recent_months:
                dt_m = parse_iso_date(f"{ym}-01")
                m_lbl = dt_m.strftime("%b") if dt_m else ym[5:7]
                bar_h = max(6.0, (abs(net_v) / max_abs) * 82.0) if abs(net_v) > 0.005 else 4.0
                b_col = p["primary"] if net_v > 0 else (tone("#F43F5E") if net_v < 0 else p["border"])
                val_lbl = f"+{net_v:,.0f}" if net_v > 0 else (f"-{abs(net_v):,.0f}" if net_v < 0 else "0")
                bar_cols.append(
                    ft.Column(
                        [
                            ft.Text(val_lbl, size=10, weight=ft.FontWeight.W_600, color=ink(b_col) if abs(net_v) > 0.005 else p["muted"]),
                            ft.Container(
                                height=86,
                                alignment=ft.Alignment.BOTTOM_CENTER,
                                content=ft.Container(
                                    width=28,
                                    height=bar_h,
                                    bgcolor=b_col,
                                    border_radius=ft.BorderRadius(6, 6, 3, 3),
                                ),
                            ),
                            ft.Text(m_lbl, size=11, color=p["muted"]),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=4,
                        expand=True,
                    )
                )
            monthly_chart_body = ft.Row(bar_cols, spacing=4, vertical_alignment=ft.CrossAxisAlignment.END)

        monthly_card = make_card(
            padding=ft.Padding(14, 12, 14, 12),
            radius=12,
            bgcolor=p["surface"],
            content=ft.Column(
                [
                    (ft.Column if tight_layout() else ft.Row)(
                        [
                            ft.Text(t("sav_chart_monthly_title"), size=14, weight=ft.FontWeight.BOLD, color=p["text"], expand=not tight_layout()),
                            ft.Container(
                                content=ft.Text(
                                    t("sav_chart_monthly_avg", cur=cur, avg=f"{avg_m:,.0f}"),
                                    size=11,
                                    weight=ft.FontWeight.W_600,
                                    color=p["primary_text"],
                                ),
                                bgcolor=p["surface_alt"],
                                border_radius=10,
                                padding=ft.Padding(8, 3, 8, 3),
                            ),
                        ],
                    ),
                    monthly_chart_body,
                ],
                spacing=10,
            ),
        )

        # --- 4. Interactive Future Growth Projection Card ---
        default_base_m = avg_m if avg_m > 0 else (this_net if this_net > 0 else 100.0)
        base_m = savings_custom_monthly if savings_custom_monthly is not None else default_base_m
        extra_m = float(data_mgr.savings_proj_extra)
        apy = float(data_mgr.savings_apy)
        yrs = int(data_mgr.savings_proj_years)

        proj = project_savings_growth(total_bal, base_m, extra_m, apy, yrs)

        def make_chip(label: str, active: bool, on_tap: Callable) -> ft.Control:
            return ft.Container(
                content=ft.Text(
                    label,
                    size=11,
                    weight=ft.FontWeight.BOLD if active else ft.FontWeight.W_500,
                    color=contrast_text_for_bg(p["primary"]) if active else p["text"],
                ),
                bgcolor=p["primary"] if active else p["surface_alt"],
                border=ft.Border.all(1, p["primary"] if active else p["border"]),
                border_radius=8,
                padding=ft.Padding(10, 5, 10, 5),
                on_click=on_tap,
            )

        def set_horizon(h: int):
            data_mgr.set_savings_projection_prefs(years=h)
            render_active_tab()
            page.update()

        def set_apy(rate: float):
            data_mgr.set_savings_projection_prefs(apy=rate)
            render_active_tab()
            page.update()

        def set_boost(b: float):
            data_mgr.set_savings_projection_prefs(extra=b)
            render_active_tab()
            page.update()

        horizon_row = ft.Row(
            [
                ft.Text(t("sav_proj_horizon"), size=11, color=p["muted"], width=62),
                *[
                    make_chip(t("sav_proj_yr_short", y=h), yrs == h, lambda e, hv=h: set_horizon(hv))
                    for h in SAVINGS_HORIZONS
                ],
            ],
            spacing=6,
            scroll=ft.ScrollMode.AUTO,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        apy_row = ft.Row(
            [
                ft.Text(t("sav_proj_apy"), size=11, color=p["muted"], width=62),
                *[
                    make_chip(f"{r:g}%", abs(apy - r) < 1e-4, lambda e, rv=r: set_apy(rv))
                    for r in (0.0, 4.0, 7.0)
                ],
                make_chip(
                    mt("edit"),
                    False,
                    lambda e: open_savings_proj_custom_sheet(default_base_m),
                ),
            ],
            spacing=6,
            scroll=ft.ScrollMode.AUTO,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        boost_row = ft.Row(
            [
                ft.Text(t("sav_proj_boost", cur=cur), size=11, color=p["muted"], width=62),
                *[
                    make_chip(f"+{cur}{b:g}", abs(extra_m - b) < 1e-4, lambda e, bv=b: set_boost(bv))
                    for b in (25.0, 50.0, 100.0, 200.0)
                ],
            ],
            spacing=6,
            scroll=ft.ScrollMode.AUTO,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        max_proj = max(proj["boost_end"], proj["same_end"], proj["no_contrib_end"], 1.0)

        def proj_bar(label: str, val: float, color: str) -> ft.Control:
            ratio = min(1.0, max(0.0, val / max_proj))
            return ft.Column(
                [
                    ft.Row(
                        [
                            ft.Text(label, size=12, color=p["text"], expand=True),
                            ft.Text(fmt_money(val, 0), size=13, weight=ft.FontWeight.BOLD, color=ink(color)),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    ft.ProgressBar(value=ratio, color=color, bgcolor=p["progress_track"], height=9, border_radius=5),
                ],
                spacing=3,
            )

        proj_bars = [
            proj_bar(t("sav_chart_growth_now", cur=cur), proj["no_contrib_end"], tone("#64748B")),
            proj_bar(t("sav_chart_growth_same", cur=cur, m=f"{proj['monthly_same']:,.0f}"), proj["same_end"], p["primary"]),
            proj_bar(t("sav_chart_growth_boost", cur=cur, m=f"{proj['monthly_boost']:,.0f}"), proj["boost_end"], tone("#10B981")),
        ]

        proj_badges: List[ft.Control] = []
        if proj["extra_gain"] > 0:
            proj_badges.append(
                ft.Container(
                    content=ft.Text(
                        t("sav_proj_summary_gain", cur=cur, diff=f"{proj['extra_gain']:,.0f}"),
                        size=11,
                        weight=ft.FontWeight.BOLD,
                        color=ink(tone("#10B981")),
                    ),
                    bgcolor=ft.Colors.with_opacity(0.14, tone("#10B981")),
                    border_radius=10,
                    padding=ft.Padding(10, 4, 10, 4),
                )
            )
        if proj["boost_interest"] > 0:
            proj_badges.append(
                ft.Container(
                    content=ft.Text(
                        t("sav_proj_summary_interest", cur=cur, interest=f"{proj['boost_interest']:,.0f}"),
                        size=11,
                        weight=ft.FontWeight.W_600,
                        color=ink(tone("#0EA5E9")),
                    ),
                    bgcolor=ft.Colors.with_opacity(0.12, tone("#0EA5E9")),
                    border_radius=10,
                    padding=ft.Padding(10, 4, 10, 4),
                )
            )

        growth_card = make_card(
            padding=ft.Padding(14, 12, 14, 12),
            radius=12,
            bgcolor=p["surface"],
            content=ft.Column(
                [
                    titled(ft.Icons.TRENDING_UP_ROUNDED, ft.Text(t("sav_charts_title"), size=14, weight=ft.FontWeight.BOLD, color=p["text"]), 22),
                    ft.Text(t("sav_chart_growth_title", years=yrs, apy=f"{apy:g}"), size=12, color=p["muted"]),
                    horizon_row,
                    apy_row,
                    boost_row,
                    ft.Divider(height=6, color=p["border"]),
                    *proj_bars,
                    ft.Text(
                        t("sav_proj_summary_same", years=yrs, cur=cur, m=f"{proj['monthly_same']:,.0f}", total=f"{proj['same_end']:,.0f}"),
                        size=12,
                        color=p["muted"],
                    ),
                    ft.Text(
                        t("sav_proj_summary_boost", cur=cur, extra=f"{extra_m:,.0f}", m=f"{proj['monthly_boost']:,.0f}", total=f"{proj['boost_end']:,.0f}"),
                        size=12,
                        weight=ft.FontWeight.W_600,
                        color=ink(tone("#10B981")),
                    ),
                    *(
                        [ft.Row(proj_badges, spacing=6, wrap=True)]
                        if proj_badges
                        else []
                    ),
                ],
                spacing=8,
            ),
        )

        # --- 5. Savings Activity History ---
        sorted_entries = sorted(
            data_mgr.savings_entries,
            key=lambda x: (str(x.get("date", "")), int(x.get("id", 0))),
            reverse=True,
        )
        history_header = ft.Row(
            [
                ft.Text(t("sav_history_title"), size=15, weight=ft.FontWeight.BOLD, color=p["text"], expand=True),
                ft.Text(t("sav_history_count", count=len(sorted_entries)), size=12, color=p["muted"]),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        history_col = ft.Column([], spacing=10)
        sav_shown = [0]

        def make_sav_history_card(item: Dict[str, Any]) -> ft.Control:
            is_wd = item.get("type") == "withdraw"
            amt = float(item.get("amount", 0.0))
            accent = tone("#F43F5E") if is_wd else p["primary"]
            sign = "-" if is_wd else "+"
            badge_txt = t("sav_badge_withdraw") if is_wd else t("sav_badge_deposit")
            src_loc = tr_savings_source(lang, item.get("source", "General"))
            note_txt = str(item.get("note", "") or "").strip()
            sub_line = f"{nice_date(data_mgr.language, item.get('date', ''))} • {src_loc}" + (f" • {note_txt}" if note_txt else "")
            row_trail: List[ft.Control] = [
                ft.Text(f"{sign}{cur}{amt:,.2f}", size=14, weight=ft.FontWeight.BOLD, color=ink(accent)),
            ]
            if not data_mgr.view_mode:
                row_trail.append(
                    ft.IconButton(
                        icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
                        icon_size=22,
                        icon_color=icon_color(ft.Icons.DELETE_OUTLINE_ROUNDED),
                        tooltip=t("btn_delete"),
                        on_click=lambda e, it=item: confirm_delete_savings_entry(it),
                    )
                )
            return make_card(
                padding=ft.Padding(12, 10, 6, 10),
                radius=12,
                bgcolor=p["surface"],
                accent_left=accent,
                content=ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Row(
                                    [
                                        ft.Container(
                                            content=ft.Text(badge_txt, size=9, weight=ft.FontWeight.BOLD, color=contrast_text_for_bg(accent)),
                                            bgcolor=accent,
                                            border_radius=6,
                                            padding=ft.Padding(6, 2, 6, 2),
                                        ),
                                        ft.Text(src_loc, size=13, weight=ft.FontWeight.W_600, color=p["text"], expand=True),
                                    ],
                                    spacing=6,
                                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                ),
                                ft.Text(sub_line, size=11, color=p["muted"]),
                            ],
                            spacing=3,
                            expand=True,
                        ),
                        ft.Row(row_trail, spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    ],
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            )

        if not sorted_entries:
            history_col.controls.append(
                make_card(
                    padding=ft.Padding(16, 20, 16, 20),
                    radius=12,
                    bgcolor=p["surface"],
                    content=ft.Column(
                        [
                            ft.Icon(ft.Icons.SAVINGS_OUTLINED, size=38, color=icon_color(ft.Icons.SAVINGS_OUTLINED, p["muted"])),
                            ft.Text(t("sav_history_empty"), size=12, color=p["muted"], text_align=ft.TextAlign.CENTER),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=8,
                    ),
                )
            )
        else:
            more_btn_slot: List[Optional[ft.Control]] = [None]

            def append_sav_page(update_page: bool = False):
                if more_btn_slot[0] is not None and more_btn_slot[0] in history_col.controls:
                    history_col.controls.remove(more_btn_slot[0])
                    more_btn_slot[0] = None
                start = sav_shown[0]
                end = min(start + SAV_PAGE_SIZE, len(sorted_entries))
                new_ctrls: List[ft.Control] = [make_sav_history_card(it) for it in sorted_entries[start:end]]
                sav_shown[0] = end
                rem = len(sorted_entries) - end
                if rem > 0:
                    more_ctrl = ft.Container(
                        content=ft.OutlinedButton(
                            content=ft.Text(
                                t("btn_show_more", remaining=rem),
                                size=12,
                                weight=ft.FontWeight.W_600,
                                color=p["primary_text"],
                            ),
                            icon=ft.Icons.EXPAND_MORE_ROUNDED,
                            on_click=lambda e: append_sav_page(update_page=True),
                        ),
                        alignment=ft.Alignment.CENTER,
                        padding=ft.Padding(0, 4, 0, 4),
                    )
                    more_btn_slot[0] = more_ctrl
                    new_ctrls.append(more_ctrl)
                if update_page:
                    for c in new_ctrls:
                        scale_control_tree(c)
                history_col.controls.extend(new_ctrls)
                if update_page:
                    page.update()

            append_sav_page(update_page=False)

        return ft.Column(
            [
                vault_hero,
                build_purchases_card(page, data_mgr, p, t, fmt_money, make_date_field, refresh_all, sheets=True),
                monthly_card,
                growth_card,
                history_header,
                history_col,
                ft.Container(height=80),
            ],
            scroll=ft.ScrollMode.ADAPTIVE,
            expand=True,
            spacing=10,
        )

    # -----------------------------------------------------------------------
    # Tab 4: Analytics (Clean Visual Charts + 6 Smart Insights)
    # -----------------------------------------------------------------------

    def build_bar_row(label: str, amount: float, max_val: float, color: str, decimals: int = 2) -> ft.Control:
        p = pal()
        ratio = min(1.0, max(0.0, amount / max_val)) if max_val > 0 else 0.0
        return ft.Column(
            [
                ft.Row(
                    [
                        ft.Text(label.replace("\n", " "), size=13, weight=ft.FontWeight.W_500, color=p["text"], expand=True),
                        ft.Text(fmt_money(amount, decimals=decimals), size=13, weight=ft.FontWeight.BOLD, color=ink(color)),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.ProgressBar(value=ratio, color=color, bgcolor=p["progress_track"], height=8, border_radius=4),
            ],
            spacing=4,
        )

    def build_analytics_view() -> ft.Control:
        nonlocal analytics_year
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency

        def set_scope(new_scope: str):
            nonlocal analytics_scope, analytics_year
            if new_scope == analytics_scope:
                return
            analytics_scope = new_scope
            if new_scope == "year" and analytics_year is None:
                analytics_year = int(data_mgr.period_start.year)
            render_active_tab()
            page.update()

        def step_year(delta: int):
            nonlocal analytics_year
            cur_yr = int(analytics_year if analytics_year is not None else data_mgr.period_start.year)
            new_yr = cur_yr + delta
            if 2000 <= new_yr <= 2100:
                analytics_year = new_yr
                render_active_tab()
                page.update()

        def scope_pill(label: str, active: bool, on_tap: Callable) -> ft.Control:
            return ft.Container(
                expand=True,
                alignment=ft.Alignment.CENTER,
                bgcolor=p["primary"] if active else p["surface_alt"],
                border=ft.Border.all(1, p["primary"] if active else p["border"]),
                border_radius=10,
                padding=ft.Padding(10, 8, 10, 8),
                content=ft.Text(
                    label,
                    size=13,
                    weight=ft.FontWeight.BOLD if active else ft.FontWeight.W_600,
                    color=contrast_text_for_bg(p["primary"]) if active else p["muted"],
                ),
                on_click=on_tap,
            )

        scope_toggle_row = ft.Row(
            [
                scope_pill(t("ana_scope_month"), analytics_scope == "month", lambda e: set_scope("month")),
                scope_pill(t("ana_scope_year"), analytics_scope == "year", lambda e: set_scope("year")),
            ],
            spacing=8,
        )

        def ins_card(title: str, val_pair, accent: str) -> ft.Control:
            return make_card(
                padding=ft.Padding(12, 10, 12, 10),
                radius=12,
                accent_left=accent,
                content=ft.Column(
                    [
                        ft.Text(title, size=11, weight=ft.FontWeight.W_600, color=p["muted"]),
                        ft.Text(val_pair[0], size=14, weight=ft.FontWeight.BOLD, color=ink(val_pair[1])),
                    ],
                    spacing=2,
                ),
            )

        if analytics_scope == "year":
            target_yr = int(analytics_year if analytics_year is not None else data_mgr.period_start.year)
            yr_data = data_mgr.compute_year_analytics(target_yr)
            yr = yr_data["year"]
            analytics_year = yr
            month_names = SHORT_MONTHS.get(lang, SHORT_MONTHS["en"])

            year_stepper_bar = make_card(
                padding=ft.Padding(10, 8, 10, 8),
                radius=12,
                content=ft.Column(
                    [
                        scope_toggle_row,
                        ft.Row(
                            [
                                ft.IconButton(
                                    icon=ft.Icons.CHEVRON_LEFT_ROUNDED,
                                    icon_size=26,
                                    icon_color=p["text"],
                                    on_click=lambda e: step_year(-1),
                                ),
                                ft.Column(
                                    [
                                        ft.Text(str(yr), size=16, weight=ft.FontWeight.BOLD, color=p["primary_text"], text_align=ft.TextAlign.CENTER),
                                        ft.Text(
                                            t("ana_yr_kpi_income_sub", count=yr_data["tracked_months"]),
                                            size=11,
                                            color=p["muted"],
                                            text_align=ft.TextAlign.CENTER,
                                        ),
                                    ],
                                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                    spacing=0,
                                    expand=True,
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.CHEVRON_RIGHT_ROUNDED,
                                    icon_size=26,
                                    icon_color=p["text"],
                                    on_click=lambda e: step_year(1),
                                ),
                            ],
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    ],
                    spacing=8,
                ),
            )

            # Annual 4-KPI Overview Grid
            tot_inc = yr_data["total_income"]
            tot_spent = yr_data["total_spent"]
            tot_net = yr_data["total_net"]
            sr_pct = yr_data["savings_rate_pct"]
            v_net = yr_data["vault_net"]

            def yr_kpi_tile(title: str, val: str, sub: str, color: str) -> ft.Control:
                return ft.Container(
                    expand=True,
                    bgcolor=p["surface_alt"],
                    border_radius=10,
                    border=ft.Border.all(1, p["border"]),
                    padding=ft.Padding(10, 9, 10, 9),
                    content=ft.Column(
                        [
                            ft.Text(title, size=10, weight=ft.FontWeight.BOLD, color=p["muted"]),
                            ft.Text(val, size=16, weight=ft.FontWeight.BOLD, color=ink(color), max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                            ft.Text(sub, size=10, color=p["muted"]),
                        ],
                        spacing=2,
                    ),
                )

            net_sign = "+" if tot_net > 0 else ("-" if tot_net < 0 else "")
            net_col = tone("#10B981") if tot_net >= 0 else tone("#F43F5E")
            if sr_pct is not None and tot_net >= 0:
                net_sub = t("ana_yr_kpi_net_rate", rate=f"{sr_pct:.1f}")
            elif sr_pct is not None:
                net_sub = t("ana_yr_kpi_net_over", cur=cur, over=f"{abs(tot_net):,.0f}")
            else:
                net_sub = t("ana_yr_kpi_net_unset")

            v_sign = "+" if v_net >= 0 else "-"
            v_sub = (
                t("ana_yr_kpi_vault_sub", cur=cur, dep=f"{yr_data['vault_deposits']:,.0f}", wd=f"{yr_data['vault_withdrawals']:,.0f}")
                if (yr_data["vault_deposits"] > 0 or yr_data["vault_withdrawals"] > 0)
                else t("ana_yr_kpi_resisted_sub", cur=cur, res=f"{yr_data['total_resisted']:,.0f}")
            )

            yr_kpi_card = make_card(
                padding=12,
                radius=12,
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                yr_kpi_tile(
                                    t("ana_yr_kpi_income"),
                                    fmt_money(tot_inc, 0),
                                    t("ana_yr_kpi_income_sub", count=yr_data["tracked_months"]),
                                    tone("#10B981"),
                                ),
                                yr_kpi_tile(
                                    t("ana_yr_kpi_spent"),
                                    fmt_money(tot_spent, 0),
                                    t("ana_yr_kpi_spent_sub", cur=cur, avg=f"{yr_data['avg_monthly_spent']:,.0f}"),
                                    tone("#F43F5E"),
                                ),
                            ],
                            spacing=8,
                        ),
                        ft.Row(
                            [
                                yr_kpi_tile(t("ana_yr_kpi_net"), f"{net_sign}{cur}{abs(tot_net):,.0f}", net_sub, net_col),
                                yr_kpi_tile(
                                    t("ana_yr_kpi_vault", year=yr),
                                    f"{v_sign}{cur}{abs(v_net):,.0f}",
                                    v_sub,
                                    p["primary"] if v_net >= 0 else tone("#F43F5E"),
                                ),
                            ],
                            spacing=8,
                        ),
                    ],
                    spacing=8,
                ),
            )

            # Chart 1: 12-Month Income vs Spending Trend (Horizontal scrollable paired vertical bars)
            monthly = yr_data["monthly"]
            max_m_val = max(
                [max(m["income"], m["spent"]) for m in monthly] + [yr_data["avg_monthly_spent"], 0.0]
            )
            if max_m_val <= 0:
                trend_body: ft.Control = ft.Container(
                    padding=18,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text(t("ana_yr_chart_empty", year=yr), size=12, color=p["muted"]),
                )
            else:
                m_cols: List[ft.Control] = []
                for idx, m in enumerate(monthly):
                    inc_v = m["income"]
                    sp_v = m["spent"]
                    inc_h = max(4.0, (inc_v / max_m_val) * 86.0) if inc_v > 0 else 2.0
                    sp_h = max(4.0, (sp_v / max_m_val) * 86.0) if sp_v > 0 else 2.0
                    top_lbl = f"{sp_v:,.0f}" if sp_v > 0 else ("—" if inc_v <= 0 else "0")
                    m_cols.append(
                        ft.Column(
                            [
                                ft.Text(top_lbl, size=9, weight=ft.FontWeight.W_600, color=ink(tone("#F43F5E")) if sp_v > 0 else p["muted"]),
                                ft.Container(
                                    height=90,
                                    alignment=ft.Alignment.BOTTOM_CENTER,
                                    content=ft.Row(
                                        [
                                            ft.Container(
                                                width=10,
                                                height=inc_h,
                                                bgcolor=tone("#10B981") if inc_v > 0 else p["border"],
                                                border_radius=ft.BorderRadius(4, 4, 2, 2),
                                            ),
                                            ft.Container(
                                                width=10,
                                                height=sp_h,
                                                bgcolor=tone("#F43F5E") if sp_v > 0 else p["border"],
                                                border_radius=ft.BorderRadius(4, 4, 2, 2),
                                            ),
                                        ],
                                        spacing=3,
                                        vertical_alignment=ft.CrossAxisAlignment.END,
                                    ),
                                ),
                                ft.Text(month_names[idx], size=10, color=p["text"] if m["has_data"] else p["muted"]),
                            ],
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            spacing=4,
                            width=42,
                        )
                    )
                trend_legend = ft.Row(
                    [
                        ft.Row(
                            [
                                ft.Container(width=10, height=10, bgcolor=tone("#10B981"), border_radius=3),
                                ft.Text(t("ana_yr_chart_income"), size=11, color=p["muted"]),
                            ],
                            spacing=4,
                        ),
                        ft.Row(
                            [
                                ft.Container(width=10, height=10, bgcolor=tone("#F43F5E"), border_radius=3),
                                ft.Text(t("ana_yr_chart_spent"), size=11, color=p["muted"]),
                            ],
                            spacing=4,
                        ),
                        ft.Container(
                            content=ft.Text(
                                t("ana_yr_chart_avg_line", cur=cur, avg=f"{yr_data['avg_monthly_spent']:,.0f}"),
                                size=10,
                                weight=ft.FontWeight.W_600,
                                color=ink(tone("#0EA5E9")),
                            ),
                            bgcolor=ft.Colors.with_opacity(0.12, tone("#0EA5E9")),
                            border_radius=8,
                            padding=ft.Padding(8, 3, 8, 3),
                        ),
                    ],
                    spacing=10,
                    wrap=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )
                trend_body = ft.Column(
                    [
                        trend_legend,
                        ft.Row(m_cols, scroll=ft.ScrollMode.AUTO, spacing=6, vertical_alignment=ft.CrossAxisAlignment.END),
                    ],
                    spacing=10,
                )

            trend_card = make_card(
                padding=16,
                radius=12,
                content=ft.Column(
                    [
                        ft.Text(t("ana_yr_chart_trend_title", year=yr), size=15, weight=ft.FontWeight.BOLD, color=p["text"]),
                        trend_body,
                    ],
                    spacing=10,
                ),
            )

            # Chart 2: Annual Spending by Category (with monthly average!)
            cat_totals = yr_data["category_totals"]
            denom_mo = max(1, yr_data["spending_months"] or yr_data["tracked_months"] or 1)
            if not cat_totals or tot_spent <= 0:
                yr_cat_body: ft.Control = ft.Container(
                    padding=18,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text(t("ana_yr_chart_empty", year=yr), color=p["muted"], size=13),
                )
            else:
                sorted_cats = sorted(cat_totals.items(), key=lambda kv: kv[1], reverse=True)
                rows: List[ft.Control] = []
                for cat, amt in sorted_cats:
                    pct = (amt / tot_spent) * 100.0
                    cc = readable(CATEGORY_COLORS.get(cat, tone("#64748B")))
                    rows.append(
                        ft.Row(
                            [
                                ft.Container(
                                    content=ft.Icon(CATEGORY_ICONS.get(cat, ft.Icons.CATEGORY), size=19, color=cc),
                                    bgcolor=ft.Colors.with_opacity(0.14, cc),
                                    border_radius=8,
                                    width=30,
                                    height=30,
                                    alignment=ft.Alignment.CENTER,
                                ),
                                ft.Column(
                                    [
                                        ft.Row(
                                            [
                                                ft.Text(tr_category(lang, cat), size=13, weight=ft.FontWeight.W_600, color=p["text"], expand=True),
                                                ft.Text(f"{fmt_money(amt, 0)} ({pct:.0f}%)", size=13, weight=ft.FontWeight.BOLD, color=p["text"]),
                                            ],
                                        ),
                                        ft.Row(
                                            [
                                                ft.Container(expand=True),
                                                ft.Text(f"{cur}{amt / denom_mo:,.0f}/mo", size=10, color=p["muted"]),
                                            ],
                                            spacing=8,
                                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                        ),
                                    ],
                                    expand=True,
                                    spacing=4,
                                ),
                            ],
                            spacing=10,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        )
                    )
                year_slices = [(c, a, readable(CATEGORY_COLORS.get(c, tone("#64748B")))) for c, a in sorted(cat_totals.items(), key=lambda kv: kv[1], reverse=True)]
                yr_cat_body = ft.Column(
                    [
                        ft.Row(
                            [build_donut_chart(year_slices, fmt_money(tot_spent, 0), t("chart_total_spent"), p, scale=data_mgr.ui_scale, size=184.0)],
                            alignment=ft.MainAxisAlignment.CENTER,
                        ),
                        ft.Column(rows, spacing=10),
                    ],
                    spacing=12,
                )

            yr_cat_card = make_card(
                padding=16,
                radius=12,
                content=ft.Column(
                    [ft.Text(t("ana_yr_chart_cat_title", year=yr), size=15, weight=ft.FontWeight.BOLD, color=p["text"]), yr_cat_body],
                    spacing=10,
                ),
            )

            # 6 Annual Smart Insights (matching PC Desktop formulas)
            if sr_pct is not None and tot_net >= 0:
                y_ins1 = (
                    t("ins_yr_rate_ok", rate=f"{sr_pct:.1f}", cur=cur, net=f"{tot_net:,.0f}"),
                    p["success"] if sr_pct >= 20 else p["warning"],
                )
            elif sr_pct is not None:
                y_ins1 = (t("ins_yr_rate_over", cur=cur, over=f"{abs(tot_net):,.0f}", rate=f"{sr_pct:.1f}"), p["danger"])
            else:
                y_ins1 = (t("ins_yr_rate_unset"), p["muted"])

            if tot_spent > 0:
                cnt_m = yr_data["spending_months"] or yr_data["tracked_months"]
                y_ins2 = (
                    t("ins_yr_avg_val", cur=cur, avg=f"{yr_data['avg_monthly_spent']:,.0f}", count=cnt_m, pace=f"{yr_data['annualized_spent_pace']:,.0f}"),
                    p["primary"],
                )
            else:
                y_ins2 = (t("ins_no_expenses"), p["muted"])

            pk = yr_data["peak_month"]
            lo = yr_data["lowest_month"]
            if pk is not None and lo is not None and pk[0] != lo[0]:
                y_ins3 = (
                    t("ins_yr_extremes_val", hi_m=month_names[pk[0] - 1], cur=cur, hi=f"{pk[1]:,.0f}", lo_m=month_names[lo[0] - 1], lo=f"{lo[1]:,.0f}"),
                    p["warning"],
                )
            elif pk is not None:
                y_ins3 = (t("ins_yr_extremes_single", hi_m=month_names[pk[0] - 1], cur=cur, hi=f"{pk[1]:,.0f}"), p["primary"])
            else:
                y_ins3 = (t("ins_na"), p["muted"])

            if cat_totals and tot_spent > 0:
                tc, ta = max(cat_totals.items(), key=lambda kv: kv[1])
                y_ins4 = (
                    t("ins_yr_top_cat_val", cat=tr_category(lang, tc), cur=cur, amt=f"{ta:,.0f}", pct=f"{(ta / tot_spent) * 100:.0f}", per_mo=f"{ta / denom_mo:,.0f}"),
                    p["primary"],
                )
            else:
                y_ins4 = (t("ins_no_expenses"), p["muted"])

            if tot_spent > 0:
                ep = (yr_data["total_essential"] / tot_spent) * 100.0
                wp = (yr_data["total_wants"] / tot_spent) * 100.0
                y_ins5 = (
                    t("ins_yr_ratio_val", ess=f"{ep:.0f}", want=f"{wp:.0f}", cur=cur, want_amt=f"{yr_data['total_wants']:,.0f}"),
                    p["success"] if wp <= 25 else p["warning"],
                )
            else:
                y_ins5 = (t("ins_na"), p["muted"])

            tot_res = yr_data["total_resisted"]
            tot_w = yr_data["total_wants"]
            if tot_w + tot_res > 0:
                rr = (tot_res / (tot_w + tot_res)) * 100.0
                y_ins6 = (
                    t("ins_yr_impulse_val", rate=f"{rr:.0f}", cur=cur, res=f"{tot_res:,.0f}", sign=v_sign, vault=f"{abs(v_net):,.0f}"),
                    p["success"] if rr >= 50 or v_net > 0 else p["warning"],
                )
            elif v_net != 0:
                y_ins6 = (
                    t("ins_yr_impulse_vault_only", sign=v_sign, cur=cur, vault=f"{abs(v_net):,.0f}", year=yr),
                    p["primary"] if v_net > 0 else p["danger"],
                )
            else:
                y_ins6 = (t("ins_resist_empty"), p["muted"])

            yr_insights_block = ft.Column(
                [
                    titled(ft.Icons.LIGHTBULB_OUTLINE_ROUNDED, ft.Text(t("ana_yr_insights_header", year=yr), size=15, weight=ft.FontWeight.BOLD, color=p["text"]), 22),
                    ins_card(t("ins_yr_rate_title"), y_ins1, tone("#10B981")),
                    ins_card(t("ins_yr_avg_title"), y_ins2, tone("#6366F1")),
                    ins_card(t("ins_yr_extremes_title"), y_ins3, tone("#F59E0B")),
                    ins_card(t("ins_yr_top_cat_title"), y_ins4, tone("#0EA5E9")),
                    ins_card(t("ins_yr_ratio_title"), y_ins5, tone("#8B5CF6")),
                    ins_card(t("ins_yr_impulse_title", year=yr), y_ins6, p["primary"]),
                ],
                spacing=8,
            )

            return ft.Column(
                [year_stepper_bar, yr_kpi_card, trend_card, yr_cat_card, yr_insights_block, ft.Container(height=28)],
                scroll=ft.ScrollMode.ADAPTIVE,
                expand=True,
                spacing=12,
            )

        # --- This Month Mode (existing period analytics + top toggle bar) ---
        month_toggle_card = make_card(
            padding=ft.Padding(10, 8, 10, 8),
            radius=12,
            content=scope_toggle_row,
        )

        s = data_mgr.compute_summary()

        total_spent = s["total_spent"]
        essential_total = s["needs_spent"]
        want_total = s["wants_spent"]
        resisted_total = s["total_resisted"]
        want_limit = s["want_limit"]
        salary = float(s.get("effective_income", s["salary"]))
        remaining = s["remaining_salary"]
        days_left = s["days_left"]
        cat_totals = s["category_totals"]
        want_by_cat = s["want_by_category"]

        # Chart 1: Spending by Category (donut + limits)
        colours = {c: readable(v) for c, v in CATEGORY_COLORS.items()}
        if not cat_totals or total_spent <= 0:
            chart: ft.Control = ft.Container(
                padding=20,
                alignment=ft.Alignment.CENTER,
                content=ft.Column(
                    [ft.Icon(ft.Icons.PIE_CHART_OUTLINE, size=42, color=icon_color(ft.Icons.PIE_CHART_OUTLINE, p["muted"])), ft.Text(t("chart_no_data"), color=p["muted"], size=13)],
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=6,
                ),
            )
        else:
            sorted_cats = sorted(cat_totals.items(), key=lambda kv: kv[1], reverse=True)
            month_slices = [(c, a, colours.get(c, tone("#64748B"))) for c, a in sorted_cats]
            chart = ft.Row(
                [build_donut_chart(month_slices, fmt_money(total_spent, 0), t("chart_total_spent"), p, scale=data_mgr.ui_scale, size=184.0)],
                alignment=ft.MainAxisAlignment.CENTER,
            )
        cat_body = ft.Column(
            [chart, build_category_legend(page, data_mgr, p, t, fmt_money, cat_totals, colours, CATEGORY_ICONS, refresh_all)],
            spacing=12,
        )

        cat_card = make_card(
            padding=16,
            radius=12,
            content=ft.Column(
                [ft.Text(t("chart_cat_title", month=data_mgr.format_period(compact=True)), size=15, weight=ft.FontWeight.BOLD, color=p["text"]), cat_body],
                spacing=10,
            ),
        )

        # Chart 2: Need vs. Want vs. Resisted
        nwr_max = max(essential_total, want_total, resisted_total, want_limit, 1.0)
        nwr_rows: List[ft.Control] = [
            ft.Text(t("chart_nwr_title"), size=15, weight=ft.FontWeight.BOLD, color=p["text"]),
            build_bar_row(t("chart_lbl_essential"), essential_total, nwr_max, tone("#6366F1"), decimals=0),
            build_bar_row(t("chart_lbl_unnecessary"), want_total, nwr_max, tone("#F59E0B"), decimals=0),
            build_bar_row(t("chart_lbl_resisted"), resisted_total, nwr_max, tone("#10B981"), decimals=0),
        ]
        if want_limit > 0:
            nwr_rows.append(ft.Text(t("chart_want_cap", cur=cur, cap=f"{want_limit:,.0f}"), size=12, weight=ft.FontWeight.W_600, color=ink(tone("#F43F5E"))))
        nwr_card = make_card(padding=16, radius=12, content=ft.Column(nwr_rows, spacing=10))

        # Chart 3: balance through the period (what is left after each day, incl. planned bills & dues)
        curve = data_mgr.balance_curve()
        n_days = len(curve["dates"])

        def short_day(iso: str) -> str:
            d_ = parse_iso_date(iso)
            return format_loc_short_date(lang, d_) if d_ else iso

        bal_card = make_card(
            padding=16,
            radius=12,
            content=ft.Column(
                [
                    ft.Text(t("chart_bal_title"), size=15, weight=ft.FontWeight.BOLD, color=p["text"]),
                    build_balance_curve_chart(
                        curve["balances"],
                        curve["solid_until"],
                        curve["today_index"],
                        [(0, short_day(curve["dates"][0])), (n_days // 2, short_day(curve["dates"][n_days // 2])), (n_days - 1, short_day(curve["dates"][-1]))],
                        t("todo_cal_today"),
                        p,
                        scale=1.0,
                        cur=cur,
                        height=190,
                    ),
                    ft.Text(
                        t("chart_bal_caption", start=fmt_money(curve["opening"], 0), low=fmt_money(curve["low"], 0), low_date=short_day(curve["low_date"]), end=fmt_money(curve["end"], 0)),
                        size=12,
                        color=p["muted"],
                    ),
                    ft.Text(t("chart_bal_hint"), size=11, color=p["muted"]),
                ],
                spacing=8,
            ),
        )

        # 6 Smart Insights (exact formulas from budget_app.py)
        if cat_totals and total_spent > 0:
            tc, ta = max(cat_totals.items(), key=lambda kv: kv[1])
            ins1 = (f"{tr_category(lang, tc)}: {fmt_money(ta)} ({ta / total_spent * 100:.1f}%)", p["primary"])
        else:
            ins1 = (t("ins_no_expenses"), p["muted"])

        if want_by_cat and want_total > 0:
            twc, twa = max(want_by_cat.items(), key=lambda kv: kv[1])
            ins2 = (t("ins_top_want_val", cat=tr_category(lang, twc), cur=cur, amount=f"{twa:,.2f}", pct=f"{twa / want_total * 100:.0f}"), p["warning"])
        else:
            ins2 = (t("ins_zero_want"), p["success"])

        tot_imp = want_total + resisted_total
        if tot_imp > 0:
            rr = (resisted_total / tot_imp) * 100.0
            ins3 = (t("ins_resist_val", rate=f"{rr:.0f}", cur=cur, saved=f"{resisted_total:,.2f}"), p["success"] if rr >= 50 else p["warning"])
        else:
            ins3 = (t("ins_resist_empty"), p["muted"])

        if total_spent > 0:
            ep, wp = essential_total / total_spent * 100.0, want_total / total_spent * 100.0
            ins4 = (t("ins_ratio_val", ess=f"{ep:.0f}", want=f"{wp:.0f}"), p["success"] if wp <= 25 else p["warning"])
        else:
            ins4 = (t("ins_na"), p["muted"])

        ins5 = (
            (t("ins_avg_val", cur=cur, avg=f"{total_spent / len(data_mgr.entries):,.2f}", count=len(data_mgr.entries)), p["primary"])
            if data_mgr.entries
            else (t("ins_na"), p["muted"])
        )

        if salary > 0:
            ins6 = (
                (t("ins_daily_ok", cur=cur, daily=f"{remaining / days_left:,.2f}", days=days_left), p["success"])
                if remaining >= 0
                else (t("ins_daily_over", cur=cur, over=f"{abs(remaining):,.2f}"), p["danger"])
            )
        else:
            ins6 = (t("ins_daily_unset"), p["muted"])

        insights_block = ft.Column(
            [
                titled(ft.Icons.LIGHTBULB_OUTLINE_ROUNDED, ft.Text(t("insights_header"), size=15, weight=ft.FontWeight.BOLD, color=p["text"]), 22),
                ins_card(t("ins_top_cat_title"), ins1, tone("#6366F1")),
                ins_card(t("ins_top_want_title"), ins2, tone("#F59E0B")),
                ins_card(t("ins_resist_title"), ins3, tone("#10B981")),
                ins_card(t("ins_ratio_title"), ins4, tone("#0EA5E9")),
                ins_card(t("ins_avg_title"), ins5, tone("#8B5CF6")),
                ins_card(t("ins_daily_title"), ins6, p["primary"]),
            ],
            spacing=8,
        )

        return ft.Column(
            [month_toggle_card, cat_card, bal_card, nwr_card, insights_block, ft.Container(height=28)],
            scroll=ft.ScrollMode.ADAPTIVE,
            expand=True,
            spacing=12,
        )

    # -----------------------------------------------------------------------
    # Action Handlers & Mobile Bottom Sheets (Add/Edit/Mindful/Settings/etc.)
    # -----------------------------------------------------------------------

    def on_toggle_paid(entry_id: int):
        updated = data_mgr.toggle_recurring_entry_paid(entry_id)
        if updated:
            show_toast(
                t("toast_rec_paid", desc=updated.get("description", ""))
                if updated.get("paid")
                else t("toast_rec_unpaid", desc=updated.get("description", "")),
                kind="ok" if updated.get("paid") else "info",
            )
            refresh_all()

    def on_manual_sync_recurring():
        if data_mgr.view_mode:
            return
        added = data_mgr.sync_recurring_bills_for_current_month(force_restore_dismissed=True)
        show_toast(
            t("toast_rec_synced", month=data_mgr.format_period(data_mgr.current_month, compact=True), added=added),
            kind="ok",
        )
        refresh_all()

    def confirm_delete_entry(item: Dict[str, Any]):
        p = pal()
        cur = data_mgr.currency

        def do_delete(e):
            page.pop_dialog()
            delete_with_undo(lambda: data_mgr.delete_entry(item["id"]),
                             t("toast_entry_deleted", desc=item.get("description", "")), refresh_all)

        dlg = ft.AlertDialog(
            title=heading(ft.Icons.DELETE_OUTLINE_ROUNDED, ft.Text(t("dlg_del_confirm_title"), color=p["text"])),
            bgcolor=p["surface"],
            content=ft.Text(t("dlg_del_entry_msg", desc=item.get("description", ""), cur=cur, price=f"{float(item.get('price', 0.0)):,.2f}"), color=p["text"]),
            actions=[
                ft.TextButton(content=ft.Text(t("mc_btn_cancel")), on_click=lambda e: page.pop_dialog()),
                ft.FilledButton(content=ft.Text("✕"), bgcolor=p["danger"], color=contrast_text_for_bg(p["danger"]), on_click=do_delete),
            ],
        )
        page.show_dialog(dlg)

    def run_daily_budget_check(desc: str, price: float, on_confirm: Callable[[], None], exclude_entry_id: Optional[int] = None):
        if data_mgr.view_mode or data_mgr.get_effective_income() <= 0:
            on_confirm()
            return
        stats = data_mgr.calculate_daily_budget(exclude_entry_id=exclude_entry_id)
        daily = stats["daily_budget"]
        if price <= daily + 1e-9:
            on_confirm()
            return

        p = pal()
        cur = data_mgr.currency
        safe_daily = max(0.0, daily)
        over_by = price - safe_daily
        days_left = stats["days_left"]
        new_rem = stats["remaining"] - price
        new_daily = max(0.0, new_rem / days_left)

        msg = t(
            "dlg_daily_over_msg",
            desc=desc,
            cur=cur,
            price=f"{price:,.2f}",
            daily=f"{safe_daily:,.2f}",
            over=f"{over_by:,.2f}",
            new_rem=f"{new_rem:,.2f}",
            days=days_left,
            new_daily=f"{new_daily:,.2f}",
        )

        def proceed(e):
            page.pop_dialog()
            on_confirm()

        dlg = ft.AlertDialog(
            title=heading(ft.Icons.WARNING_AMBER_ROUNDED, ft.Text(t("dlg_daily_over_title"), color=p["warning_text"], weight=ft.FontWeight.BOLD)),
            bgcolor=p["surface"],
            content=ft.Text(msg, color=p["text"], size=13),
            actions=[
                ft.TextButton(content=ft.Text(t("mc_btn_cancel")), on_click=lambda e: page.pop_dialog()),
                ft.FilledButton(content=titled(ft.Icons.SHOPPING_CART_OUTLINED, ft.Text(t("mc_btn_buy")), 18), bgcolor=p["warning_btn"], color=contrast_text_for_bg(p["warning_btn"]), on_click=proceed),
            ],
        )
        page.show_dialog(dlg)

    def open_mindful_check_sheet(entry_data: Dict[str, Any]):
        """Clean mobile Mindful Pause bottom sheet (work hours + want cap + 4 actions)."""
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency
        desc = entry_data["description"]
        price = float(entry_data["price"])
        cat = entry_data["category"]
        entry_type = entry_data["type"]

        want_spent = sum(float(e.get("price", 0.0)) for e in data_mgr.entries if e.get("necessity") == "Unnecessary")
        projected_want = want_spent + price

        lines: List[ft.Control] = [
            make_pill(t("mc_badge").strip(), p["badge_want_bg"], p["badge_want_fg"]),
            ft.Text(t("mc_prompt", cur=cur, price=f"{price:,.2f}"), size=13, color=p["muted"]),
            ft.Text(f"“{desc}” • {tr_category(lang, cat)}", size=18, weight=ft.FontWeight.BOLD, color=p["text"]),
        ]

        if data_mgr.salary > 0:
            hours_base = data_mgr.work_hours_per_month if data_mgr.work_hours_per_month > 0 else WORK_HOURS_PER_MONTH
            hourly = data_mgr.salary / hours_base
            lines.append(
                make_card(
                    padding=10,
                    radius=10,
                    bgcolor=p["surface_alt"],
                    content=ft.Text(
                        t("mc_work_time", hrs=f"{price / hourly:.1f}", pct=f"{(price / data_mgr.salary) * 100:.1f}"),
                        size=13,
                        color=p["text"],
                        weight=ft.FontWeight.W_500,
                    ),
                )
            )

        if data_mgr.want_limit > 0:
            if projected_want > data_mgr.want_limit:
                lines.append(
                    titled(ft.Icons.WARNING_AMBER_ROUNDED, ft.Text(
                        t("mc_want_over", cur=cur, cap=f"{data_mgr.want_limit:,.2f}", over=f"{projected_want - data_mgr.want_limit:,.2f}"),
                        size=13,
                        color=p["danger_text"],
                        weight=ft.FontWeight.BOLD,
                    ), 18)
                )
            else:
                lines.append(
                    titled(ft.Icons.INSERT_CHART_OUTLINED_ROUNDED, ft.Text(
                        t("mc_want_after", cur=cur, proj=f"{projected_want:,.2f}", cap=f"{data_mgr.want_limit:,.2f}", pct=f"{(projected_want / data_mgr.want_limit) * 100:.0f}"),
                        size=13,
                        color=p["warning_text"],
                    ), 18)
                )
        else:
            lines.append(titled(ft.Icons.INSERT_CHART_OUTLINED_ROUNDED, ft.Text(t("mc_want_total", cur=cur, proj=f"{projected_want:,.2f}"), size=13, color=p["text"], expand=True), 18))

        lines.append(ft.Text(t("mc_question"), size=13, color=p["text"]))

        def choose_wait(e):
            page.pop_dialog()
            data_mgr.add_wishlist_item({"description": desc, "price": price, "category": cat, "cooldown_hours": 48})
            show_toast(t("toast_wish_48h", desc=desc), kind="info")
            refresh_all()

        def choose_resist(e):
            page.pop_dialog()
            data_mgr.log_resisted_impulse(desc, price, cat)
            show_toast(t("toast_resisted", desc=desc, cur=cur, price=f"{price:,.2f}"), kind="ok")
            refresh_all()

        def choose_buy(e):
            page.pop_dialog()

            def commit():
                data_mgr.add_entry(entry_data)
                show_toast(t("toast_entry_added", desc=desc, cur=cur, price=f"{price:,.2f}"), kind="ok")
                refresh_all()

            if entry_type != "Monthly Bill":
                run_daily_budget_check(desc, price, commit)
            else:
                commit()

        lines.extend([
            ft.FilledButton(content=titled(ft.Icons.HOURGLASS_EMPTY_ROUNDED, ft.Text(t("mc_btn_wait"), size=13, weight=ft.FontWeight.W_600), 18), bgcolor=p["primary"], color=contrast_text_for_bg(p["primary"]), height=46, on_click=choose_wait),
            ft.FilledButton(content=ft.Text(t("mc_btn_resist"), size=13, weight=ft.FontWeight.W_600), bgcolor=p["success"], color=contrast_text_for_bg(p["success"]), height=46, on_click=choose_resist),
            ft.OutlinedButton(content=titled(ft.Icons.SHOPPING_CART_OUTLINED, ft.Text(t("mc_btn_buy"), size=13, color=p["warning_text"]), 18), height=44, on_click=choose_buy),
            ft.TextButton(content=ft.Text(t("mc_btn_cancel"), size=13, color=p["muted"]), on_click=lambda e: page.pop_dialog()),
        ])
        open_sheet(ft.Column(lines, spacing=10, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH))

    ENTRY_ROW_H = 52  # price, currency, category and date boxes share one height

    def form_chip(p: Dict[str, str], icon: str, label: str, on: bool, on_click) -> ft.Container:
        return scale_control_tree(option_chip(p, icon, label, on, on_click))  # repainted on every tap

    def open_transaction_sheet(prefill: Optional[Dict[str, Any]] = None, edit_item: Optional[Dict[str, Any]] = None):
        """Fast 3-second mobile Add/Edit Expense bottom sheet."""
        if data_mgr.entries_locked:
            return
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency
        is_edit = edit_item is not None
        initial = edit_item or prefill or {}

        init_price = entry_amount(initial) if "price" in initial else 0.0
        # Every box carries its name on the top edge (a native label only moves there once the box has a value).
        def edge_label(field: ft.Control, text: str) -> ft.Control:
            tag = ft.Container(
                ft.Text(text, size=12, color=p["muted"], no_wrap=True),
                padding=ft.Padding(4, 0, 4, 0), left=13, top=-8,
                # sheet colour above the box's edge, the box's fill below it, as a native label looks
                gradient=ft.LinearGradient(begin=ft.Alignment.TOP_CENTER, end=ft.Alignment.BOTTOM_CENTER,
                                           colors=[p["surface"], p["surface"], p["surface_alt"], p["surface_alt"]],
                                           stops=[0.0, 0.5, 0.5, 1.0]),
            )
            if getattr(field, "expand", None):
                return ft.Stack([field, tag], clip_behavior=ft.ClipBehavior.NONE, expand=True)
            field.expand = True  # a box on its own row spans the whole row
            return ft.Row([ft.Stack([field, tag], clip_behavior=ft.ClipBehavior.NONE, expand=True)])

        price_in = ft.TextField(
            hint_text="0.00",
            value=f"{init_price:.2f}" if init_price > 0 else "",
            keyboard_type=ft.KeyboardType.NUMBER,
            text_style=ft.TextStyle(size=20, weight=ft.FontWeight.BOLD),
            autofocus=not is_edit,
            expand=True,
            height=ENTRY_ROW_H,
            content_padding=ft.Padding.symmetric(horizontal=12, vertical=8),
        )
        cur_dd = ft.Dropdown(
            label=t("fx_lbl"),
            value=fx.iso_code(cur),
            width=110,
            height=ENTRY_ROW_H,
            options=[ft.DropdownOption(key=c, text=c) for c in fx.ENTRY_CURRENCIES],
            visible=not is_edit,
        )
        if not is_edit:
            threading.Thread(target=lambda: data_mgr.prefetch_rates(), daemon=True).start()
        desc_in = ft.TextField(
            hint_text=t("entry_hint_desc"),
            value=initial.get("description", ""),
            height=ENTRY_ROW_H,
            capitalization=ft.TextCapitalization.SENTENCES,
        )
        cat_dd = ft.Dropdown(
            label=t("csv_cat"),
            value=initial.get("category", "Food") if initial.get("category") in CATEGORIES else "Other",
            options=[ft.DropdownOption(key=c, text=tr_category(lang, c)) for c in CATEGORIES],
            expand=True,
            height=ENTRY_ROW_H,
        )
        nec_seg = ft.SegmentedButton(
            segments=[
                ft.Segment(value="Essential", label=ft.Text(tr_necessity(lang, "Essential"), size=12)),
                ft.Segment(value="Unnecessary", label=ft.Text(tr_necessity(lang, "Unnecessary"), size=12)),
            ],
            selected=[initial.get("necessity", "Essential")],
        )
        date_in = make_date_field(
            label=t("csv_date"),
            placeholder=t("ph_date"),
            value=initial.get("date", data_mgr.default_entry_date()),
        )
        # Beside the category: the calendar icon and the date say enough, and the box matches the category's height.
        date_in.control.controls[0].visible = False
        date_in.control.controls[1].height = ENTRY_ROW_H - 4  # a text box or dropdown draws its outline 4 px inside its height
        date_in.control.expand = True
        comment_in = ft.TextField(hint_text=t("entry_hint_optional"), value=initial.get("comment", ""), height=ENTRY_ROW_H)
        # A new purchase starts with the project that is switched on; an edited one keeps its own
        project_sel: List[Optional[int]] = [initial.get("project") if (is_edit or "project" in initial) else data_mgr.default_project_id()]
        project_row = build_project_chips(page, data_mgr, t, p, project_sel[0], lambda pid: project_sel.__setitem__(0, pid))

        if not is_edit and not initial.get("category"):
            # A name used before brings its category and need/want along, until one of them is picked by hand
            hints, picked = data_mgr.history_hints(), [False]

            def by_hand(_e=None):
                picked[0] = True

            def from_history(_e=None):
                found = hints.get((desc_in.value or "").strip().casefold())
                if found and not picked[0] and found[0] in CATEGORIES:
                    cat_dd.value, nec_seg.selected = found[0], [found[1]]
                    page.update()

            cat_dd.on_select, nec_seg.on_change, desc_in.on_change = by_hand, by_hand, from_history

        async def save(e):
            try:
                price = parse_amount((price_in.value or "").replace(",", "."))
                if price <= 0:
                    raise ValueError
            except (ValueError, TypeError):
                price_in.error = t("dlg_invalid_price_pos")
                page.update()
                return
            price_in.error = None

            desc = (desc_in.value or "").strip()
            if not desc:
                desc_in.error = t("dlg_missing_desc_entry")
                page.update()
                return
            desc_in.error = None

            d_val = (date_in.value or "").strip()
            if not validate_iso_date(d_val):
                date_in.error = t("dlg_invalid_date_msg")
                page.update()
                return
            date_in.error = None

            sel_type = initial.get("type", "Everyday Expense") if is_edit else "Everyday Expense"
            sel_nec = list(nec_seg.selected)[0] if nec_seg.selected else "Essential"
            foreign = "" if is_edit or (cur_dd.value or fx.iso_code(cur)) == fx.iso_code(cur) else (cur_dd.value or "")
            entry_data = {
                "date": d_val,
                "description": desc,
                "price": price,
                "category": cat_dd.value or "Other",
                "type": sel_type,
                "necessity": sel_nec,
                "comment": (comment_in.value or "").strip() if shown["comment"] else "",
                "project": project_sel[0] if shown["project"] else None,
            }
            if foreign:
                converted = await convert_foreign(page, data_mgr, t, show_toast, price, foreign)
                if converted is None:
                    return
                entry_data.update(converted)
                price = converted["price"]
            page.pop_dialog()

            if is_edit and edit_item is not None:
                old_p = entry_amount(edit_item)

                def commit_edit():
                    data_mgr.update_entry(edit_item["id"], entry_data)
                    show_toast(t("toast_entry_updated", desc=desc, cur=cur, price=f"{price:,.2f}"), kind="ok")
                    refresh_all()

                if sel_type != "Monthly Bill" and price > old_p and not edit_item.get("part_of"):
                    run_daily_budget_check(desc, price, commit_edit, exclude_entry_id=edit_item["id"])
                else:
                    commit_edit()
                return

            if sel_nec == "Unnecessary" and data_mgr.mindful_check and not data_mgr.view_mode:
                open_mindful_check_sheet(entry_data)
                return

            def commit_add():
                data_mgr.add_entry(entry_data)
                show_toast(t("toast_entry_added", desc=desc, cur=cur, price=f"{price:,.2f}"), kind="ok")
                refresh_all()

            if sel_type != "Monthly Bill":
                run_daily_budget_check(desc, price, commit_add)
            else:
                commit_add()

        def send_wishlist(e):
            desc = (desc_in.value or "").strip()
            if not desc:
                desc_in.error = t("dlg_missing_desc_wish")
                page.update()
                return
            try:
                price = parse_amount((price_in.value or "").replace(",", "."))
                if price <= 0:
                    raise ValueError
            except (ValueError, TypeError):
                price_in.error = t("dlg_invalid_price_wish")
                page.update()
                return
            data_mgr.add_wishlist_item({"description": desc, "price": price, "category": cat_dd.value or "Shopping", "cooldown_hours": 48})
            page.pop_dialog()
            show_toast(t("toast_wish_48h_price", desc=desc, cur=cur, price=f"{price:,.2f}"), kind="info")
            refresh_all()

        def save_preset(e):
            desc = (desc_in.value or "").strip()
            if not desc:
                desc_in.error = t("dlg_missing_desc_preset")
                page.update()
                return
            raw_p = (price_in.value or "").strip().replace(",", ".")
            try:
                price = 0.0 if not raw_p else parse_amount(raw_p)
                if price < 0:
                    raise ValueError
            except ValueError:
                price_in.error = t("dlg_invalid_price_nonneg")
                page.update()
                return
            sel_type = initial.get("type", "Everyday Expense") if is_edit else "Everyday Expense"
            sel_nec = list(nec_seg.selected)[0] if nec_seg.selected else "Unnecessary"
            data_mgr.save_form_as_preset(desc, price, cat_dd.value or "Other", sel_type, sel_nec)
            show_toast(t("toast_preset_saved", desc=desc), kind="ok")
            refresh_all()

        def preset_text(pr: Dict[str, Any]) -> str:
            value = float(pr.get("price", 0.0) or 0.0)
            label = str(pr.get("label") or pr.get("description", ""))
            return f"{label}  ·  {fmt_money(value)}" if value > 0 else label

        def apply_preset(pr: Dict[str, Any]):
            value = float(pr.get("price", 0.0) or 0.0)
            price_in.value = f"{value:.2f}" if value > 0 else ""
            desc_in.value = pr.get("description", "")
            cat_dd.value = pr.get("category") if pr.get("category") in CATEGORIES else "Other"
            nec_seg.selected = [pr.get("necessity", "Unnecessary")]
            page.update()

        # Presets are one button in the corner: pick one, save what is filled in as one, or manage them.
        preset_menu = menu_pill(p, ft.Icons.BOLT_ROUNDED, t("entry_presets"), tooltip=t("hdr_quick_presets"))

        def fill_preset_menu():
            preset_menu.items = [
                *[ft.PopupMenuItem(content=ft.Text(preset_text(pr)), on_click=lambda _e, pr=pr: apply_preset(pr))
                  for pr in data_mgr.presets],
                *([ft.PopupMenuItem()] if data_mgr.presets else []),  # a divider
                ft.PopupMenuItem(icon=ft.Icons.STAR_OUTLINE_ROUNDED, content=ft.Text(t("btn_save_preset")), on_click=save_and_list),
                ft.PopupMenuItem(icon=ft.Icons.SETTINGS_OUTLINED, content=ft.Text(t("btn_manage")),
                                 on_click=lambda _e: (page.pop_dialog(), open_preset_manager_sheet())),
            ]

        def save_and_list(e):
            save_preset(e)
            fill_preset_menu()
            page.update()

        # The comment and the project wait behind chips, as the optional parts of a task do.
        comment_box = edge_label(comment_in, t("csv_comment"))
        extras = [("comment", ft.Icons.NOTES_ROUNDED, t("csv_comment"), comment_box),
                  ("project", ft.Icons.FOLDER_OUTLINED, t("proj_label"), project_row)]
        shown = {"comment": bool(comment_in.value), "project": project_sel[0] is not None}
        chip_row = ft.Row(spacing=8, run_spacing=8, wrap=True)

        def paint_chips():
            for key, _icon, _label, section in extras:
                section.visible = shown[key]
            chip_row.controls = [form_chip(p, icon, label, shown[key], lambda _e, k=key: flip(k))
                                 for key, icon, label, _section in extras]

        def flip(key: str):
            shown[key] = not shown[key]
            paint_chips()
            page.update()

        paint_chips()

        title: ft.Control = heading(ft.Icons.ADD_CARD_ROUNDED, ft.Text(
            t("form_edit_entry", desc=edit_item.get("description", "")) if is_edit and edit_item else t("form_add_entry"),
            size=18,
            weight=ft.FontWeight.BOLD,
            color=p["text"],
        ))
        header: List[ft.Control] = [title]
        if not is_edit:
            fill_preset_menu()
            if tight_layout():
                header.append(ft.Row([preset_menu], alignment=ft.MainAxisAlignment.END))
            else:
                title.expand = True
                header = [ft.Row([title, preset_menu], spacing=8)]

        add_btn = ft.FilledButton(
            content=ft.Text(t("btn_save_changes") if is_edit else t("btn_add_entry"), size=14, weight=ft.FontWeight.W_600),
            bgcolor=p["primary"],
            color=contrast_text_for_bg(p["primary"]),
            height=48,
            on_click=save,
        )
        actions: List[ft.Control] = [add_btn]
        if not is_edit:
            wait_btn = ft.OutlinedButton(
                content=titled(ft.Icons.HOURGLASS_EMPTY_ROUNDED, ft.Text(t("btn_wait_48h"), size=12), 18),
                height=48, on_click=send_wishlist)
            if tight_layout():
                actions.append(wait_btn)
            else:
                add_btn.expand = True
                actions = [ft.Row([wait_btn, add_btn], spacing=8)]

        # Scan receipt: the photo fills the boxes below; nothing is saved until Add Entry.
        scan_label = ft.Text(t("scan_button"), size=12.5, weight=ft.FontWeight.W_600)
        scan_btn = ft.OutlinedButton(content=titled(ft.Icons.DOCUMENT_SCANNER_OUTLINED, scan_label, 18), height=44)

        def scan_busy(busy: bool) -> None:
            scan_btn.disabled = busy
            scan_label.value = t("scan_reading" if busy else "scan_button")
            page.update()

        async def scan(raw: Optional[bytes]) -> None:
            shrunk = shrink_photo(raw) if raw else None
            if shrunk is None:
                show_toast(t("todo_photo_bad"), kind="warn")
                return
            scan_busy(True)
            try:
                found = await asyncio.to_thread(
                    receipt_scan.read_receipt, receipt_scan.load_key(data_mgr.base_dir), shrunk[0],
                    "image/png" if shrunk[1] == "png" else "image/jpeg", CATEGORIES, fx.ENTRY_CURRENCIES, date.today())
            except receipt_scan.ScanError as err:
                scan_busy(False)
                show_toast(receipt_scan_error(t, err), kind="warn")
                return
            price_in.value, price_in.error = f"{found['total']:.2f}", None
            if "description" in found:
                desc_in.value, desc_in.error = found["description"], None
            if "currency" in found:
                cur_dd.value = found["currency"]
            if "category" in found:
                cat_dd.value = found["category"]
            if "necessity" in found:
                nec_seg.selected = [found["necessity"]]
            if "date" in found:
                date_in.value = found["date"]
            scan_busy(False)
            show_toast(t("scan_done"), kind="ok")

        async def scan_from_gallery(_e=None):
            picker = getattr(page, "_budget_photo_picker", None)
            if picker is None:
                picker = ft.FilePicker()
                page.services.append(picker)
                page._budget_photo_picker = picker
            try:
                files = await picker.pick_files(file_type=ft.FilePickerFileType.IMAGE, allow_multiple=False, with_data=True)
                if not files:
                    return
                raw = files[0].bytes
                if raw is None and files[0].path:
                    with open(files[0].path, "rb") as fh:
                        raw = fh.read()
            except Exception as err:
                show_toast(str(err), kind="warn")
                return
            await scan(raw)

        def start_scan(_e=None):
            if not receipt_scan.load_key(data_mgr.base_dir):
                page.pop_dialog()
                show_toast(t("scan_need_key"), kind="info")
                open_settings_sheet("receipt")
                return
            if importlib.util.find_spec("flet_camera") is None:  # no camera here: straight to the files
                page.run_task(scan_from_gallery)
                return

            def choose(action):
                def go(_ev=None):
                    page.pop_dialog()
                    action()
                return go

            page.show_dialog(ft.AlertDialog(
                bgcolor=p["surface"], title=ft.Text(t("scan_button"), size=16, weight=ft.FontWeight.BOLD),
                actions=[
                    ft.TextButton(content=ft.Text(t("todo_photo_gallery")), on_click=choose(lambda: page.run_task(scan_from_gallery))),
                    ft.FilledButton(content=ft.Text(t("todo_photo_camera")), bgcolor=p["primary"], color=contrast_text_for_bg(p["primary"]),
                                    on_click=choose(lambda: camera_dialog(page, p, t, lambda raw: page.run_task(scan, raw), sharp=True))),
                ],
            ))

        scan_btn.on_click = start_scan

        controls: List[ft.Control] = [
            *header,
            *([] if is_edit else [scan_btn]),
            # what and how much
            ft.Row([edge_label(price_in, t("ph_price_plain")), cur_dd], spacing=8),
            edge_label(desc_in, t("csv_desc")),
            ft.Divider(height=8, color=p["border"]),
            # how to file it
            ft.Row([cat_dd, edge_label(date_in.control, t("csv_date"))], spacing=8, vertical_alignment=ft.CrossAxisAlignment.START),
            nec_seg,
            chip_row,
            comment_box,
            project_row,
            ft.Container(height=2),
            *actions,
        ]
        open_sheet(ft.Column(controls, scroll=ft.ScrollMode.ADAPTIVE, spacing=10, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH))

    # --- Projects ---

    def open_project_list_sheet():
        p = pal()
        sheet_ref: List[Any] = []

        def close():
            page.pop_dialog()

        waiting = owed(data_mgr)
        body = build_project_list(
            data_mgr, t, p, fmt_money,
            on_open=lambda pid: (close(), open_project_view_sheet(pid)),
            on_close=close,
            note_for=lambda project: t("trip_to_pay", n=waiting[project["share"]["trip"]])
            if project.get("share") and project["share"]["trip"] in waiting else "",
        )
        join = build_join(page, data_mgr, t, p, lambda pid: (close(), refresh_all(), open_project_view_sheet(pid)))
        sheet_ref.append(open_sheet(ft.Column([body, join], spacing=10, tight=True, scroll=ft.ScrollMode.ADAPTIVE,
                                              horizontal_alignment=ft.CrossAxisAlignment.STRETCH)))

    def open_project_view_sheet(project_id: int):
        p = pal()

        def edit(item: Dict[str, Any]):
            page.pop_dialog()
            open_transaction_sheet(edit_item=item)

        together = build_shared(page, data_mgr, t, p, project_id, show_toast, refresh_all, scale=scale_control_tree)
        body = build_project_view(
            page, data_mgr, t, p, project_id, fmt_money,
            on_edit=edit,
            on_changed=refresh_all,
            on_close=lambda: page.pop_dialog(),
            date_field=lambda label, value: make_date_field(label, value, allow_clear=True),
            lang=data_mgr.language,
            below_title=together,
        )
        open_sheet(ft.Column([body], scroll=ft.ScrollMode.ADAPTIVE, tight=True))

    # --- Recurring Bill Sheet ---

    def open_recurring_sheet(edit_bill: Optional[Dict[str, Any]] = None):
        if data_mgr.view_mode:
            return
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency
        is_edit = edit_bill is not None
        initial = edit_bill or {}

        desc_in = ft.TextField(label=t("csv_desc"), hint_text=t("ph_rec_desc"), value=initial.get("description", ""), autofocus=not is_edit)
        price_in = ft.TextField(
            label=t("ph_rec_price", cur=cur),
            value=f"{float(initial['price']):.2f}" if "price" in initial else "",
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        cat_dd = ft.Dropdown(
            label=t("csv_cat"),
            value=initial.get("category", "Housing") if initial.get("category") in CATEGORIES else "Housing",
            options=[ft.DropdownOption(key=c, text=tr_category(lang, c)) for c in CATEGORIES],
        )
        nec_seg = ft.SegmentedButton(
            segments=[
                ft.Segment(value="Essential", label=ft.Text(tr_necessity(lang, "Essential"), size=12)),
                ft.Segment(value="Unnecessary", label=ft.Text(tr_necessity(lang, "Unnecessary"), size=12)),
            ],
            selected=[initial.get("necessity", "Essential")],
        )
        init_group = str(initial.get("group", "") or "").strip()
        group_options = [ft.DropdownOption(key="", text=t("rec_group_none"))] + [
            ft.DropdownOption(key=g, text=g) for g in data_mgr.recurring_groups
        ]
        if init_group and init_group not in data_mgr.recurring_groups:
            group_options.append(ft.DropdownOption(key=init_group, text=init_group))
        group_dd = ft.Dropdown(
            label=t("lbl_rec_group"),
            value=init_group,
            options=group_options,
            dense=True,
        )
        new_group_in = ft.TextField(
            hint_text=t("rg_ph_new_inline"),
            dense=True,
        )
        start_in = make_date_field(
            label=t("lbl_start_date"),
            placeholder=t("ph_date"),
            value=initial.get("start_date", date.today().isoformat()),
        )
        end_in = make_date_field(
            label=t("lbl_end_date"),
            placeholder=t("ph_ongoing"),
            value=initial.get("end_date", ""),
            allow_clear=True,
        )
        comment_in = ft.TextField(label=t("csv_comment"), hint_text=t("ph_comment"), value=initial.get("comment", ""), dense=True)

        picked = set(initial.get("months") or [])
        month_choice = {"only": bool(picked), "months": picked}

        def save(e):
            desc = (desc_in.value or "").strip()
            if not desc:
                desc_in.error = t("dlg_missing_bill_msg")
                page.update()
                return
            desc_in.error = None

            try:
                price = parse_amount((price_in.value or "").replace(",", "."))
                if price <= 0:
                    raise ValueError
            except (ValueError, TypeError):
                price_in.error = t("dlg_invalid_amount_msg")
                page.update()
                return
            price_in.error = None

            start_s = (start_in.value or "").strip()
            start_dt = parse_iso_date(start_s)
            if start_dt is None:
                start_in.error = t("dlg_invalid_start_msg")
                page.update()
                return
            start_in.error = None

            end_s = (end_in.value or "").strip()
            if end_s:
                end_dt = parse_iso_date(end_s)
                if end_dt is None:
                    end_in.error = t("dlg_invalid_end_msg")
                    page.update()
                    return
                if end_dt < start_dt:
                    end_in.error = t("dlg_invalid_range_msg")
                    page.update()
                    return
            end_in.error = None

            if month_choice["only"] and not month_choice["months"]:
                show_toast(t("rec_months_none"), kind="error")
                return

            typed_grp = (new_group_in.value or "").strip()
            selected_grp = typed_grp if typed_grp else (group_dd.value or "").strip()
            if selected_grp == UNGROUPED_REC_GROUP_KEY:
                selected_grp = ""

            payload = {
                "description": desc,
                "price": price,
                "category": cat_dd.value or "Housing",
                "necessity": list(nec_seg.selected)[0] if nec_seg.selected else "Essential",
                "start_date": start_s,
                "end_date": end_s,
                "months": sorted(month_choice["months"]) if month_choice["only"] else [],
                "comment": (comment_in.value or "").strip(),
                "group": selected_grp,
            }
            if is_edit and edit_bill is not None:
                data_mgr.update_recurring_bill(edit_bill["id"], payload)
            else:
                data_mgr.add_recurring_bill(payload)
            page.pop_dialog()
            show_toast(t("toast_rec_saved", desc=desc), kind="ok")
            refresh_all()

        open_sheet(
            ft.Column(
                [
                    heading(ft.Icons.AUTORENEW_ROUNDED, ft.Text(
                        t("rec_form_edit", desc=edit_bill.get("description", "")) if is_edit and edit_bill else t("rec_form_add"),
                        size=18,
                        weight=ft.FontWeight.BOLD,
                        color=p["text"],
                    )),
                    desc_in,
                    price_in,
                    cat_dd,
                    nec_seg,
                    group_dd,
                    new_group_in,
                    *([start_in.control, end_in.control] if tight_layout() else [ft.Row(
                        [
                            ft.Container(content=start_in.control, expand=True),
                            ft.Container(content=end_in.control, expand=True),
                        ],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    )]),
                    months_picker(month_choice, SHORT_MONTHS.get(lang, SHORT_MONTHS["en"]), t("rec_only_months"), p, 13, wrap_title=True),
                    comment_in,
                    ft.FilledButton(
                        content=ft.Text(t("btn_save_rec") if is_edit else t("btn_add_rec"), size=14, weight=ft.FontWeight.W_600),
                        bgcolor=p["primary"],
                        color=contrast_text_for_bg(p["primary"]),
                        height=48,
                        on_click=save,
                    ),
                ],
                scroll=ft.ScrollMode.ADAPTIVE,
                spacing=10,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            )
        )

    def open_recurring_groups_sheet():
        if data_mgr.view_mode:
            return
        p = pal()
        editing_name = [None]
        name_in = ft.TextField(hint_text=t("rg_ph_name"), dense=True, expand=True)
        save_btn_txt = ft.Text(t("rg_btn_add"), size=13, weight=ft.FontWeight.W_600)
        cancel_btn = ft.OutlinedButton(
            content=ft.Text(t("rg_btn_cancel"), size=12),
            height=40,
            visible=False,
        )
        list_col = ft.Column(spacing=8)
        picked = [""]
        picker_slot = ft.Container()

        def show_picker(color: str):
            picked[0] = color
            picker_slot.content = color_picker(color, lambda c: picked.__setitem__(0, c), p, 30)

        show_picker("")

        def reset_form():
            show_picker("")
            editing_name[0] = None
            name_in.value = ""
            name_in.error = None
            save_btn_txt.value = t("rg_btn_add")
            cancel_btn.visible = False

        def on_cancel(e):
            reset_form()
            page.update()

        cancel_btn.on_click = on_cancel

        def start_rename(gname: str):
            show_picker(data_mgr.folder_color("rec", gname))
            editing_name[0] = gname
            name_in.value = gname
            name_in.error = None
            save_btn_txt.value = t("rg_btn_save")
            cancel_btn.visible = True
            page.update()

        def confirm_delete_group(gname: str):
            def do_del(e):
                if editing_name[0] == gname:
                    reset_form()
                data_mgr.delete_recurring_group(gname)
                page.pop_dialog()
                show_toast(t("toast_rg_deleted", name=gname), kind="warn")
                refresh_all()
                open_recurring_groups_sheet()

            dlg = ft.AlertDialog(
                modal=True,
                title=heading(ft.Icons.DELETE_OUTLINE_ROUNDED, ft.Text(t("dlg_rg_del_title"), weight=ft.FontWeight.BOLD)),
                content=ft.Text(t("dlg_rg_del_msg", name=gname), size=13),
                actions=[
                    ft.TextButton(content=ft.Text(mt("cancel")), on_click=lambda e: page.pop_dialog()),
                    ft.FilledButton(
                        content=ft.Text(mt("delete"), color=contrast_text_for_bg(p["danger"])),
                        bgcolor=p["danger"],
                        on_click=do_del,
                    ),
                ],
            )
            page.show_dialog(dlg)

        def rebuild_group_rows(apply_scale: bool = False):
            rows: List[ft.Control] = []
            if not data_mgr.recurring_groups:
                rows.append(
                    make_card(
                        padding=18,
                        radius=12,
                        bgcolor=p["surface_alt"],
                        content=ft.Text(
                            t("rg_empty"),
                            size=12,
                            color=p["muted"],
                            text_align=ft.TextAlign.CENTER,
                        ),
                    )
                )
            else:
                for gname in data_mgr.recurring_groups:
                    cnt = data_mgr.count_bills_in_group(gname)
                    cnt_txt = t("rg_bills_count_1") if cnt == 1 else t("rg_bills_count", count=cnt)
                    rows.append(
                        make_card(
                            padding=ft.Padding(12, 8, 8, 8),
                            radius=12,
                            bgcolor=folder_look(data_mgr.folder_color("rec", gname), p)["bgcolor"],
                            content=ft.Row(
                                [
                                    ft.Text(
                                        gname,
                                        size=14,
                                        weight=ft.FontWeight.W_600,
                                        color=p["text"],
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                        expand=True,
                                    ),
                                    make_pill(cnt_txt, p["badge_rec_bg"], p["badge_rec_fg"]),
                                    ft.IconButton(
                                        icon=ft.Icons.EDIT_OUTLINED,
                                        icon_size=22,
                                        icon_color=icon_color(ft.Icons.EDIT_OUTLINED),
                                        on_click=lambda e, n=gname: start_rename(n),
                                    ),
                                    ft.IconButton(
                                        icon=ft.Icons.DELETE_OUTLINE,
                                        icon_size=22,
                                        icon_color=p["danger"],
                                        on_click=lambda e, n=gname: confirm_delete_group(n),
                                    ),
                                ],
                                spacing=4,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                        )
                    )
            if apply_scale:
                for r in rows:
                    scale_control_tree(r)
            list_col.controls = rows

        def on_save(e):
            val = (name_in.value or "").strip()
            if not val or val == UNGROUPED_REC_GROUP_KEY:
                name_in.error = t("dlg_rg_missing_msg")
                page.update()
                return
            if editing_name[0] is not None:
                ok = data_mgr.rename_recurring_group(editing_name[0], val)
                if not ok:
                    name_in.error = t("dlg_rg_dup_msg", name=val)
                    page.update()
                    return
                show_toast(t("toast_rg_renamed", name=val), kind="ok")
            else:
                ok = data_mgr.add_recurring_group(val)
                if not ok:
                    name_in.error = t("dlg_rg_dup_msg", name=val)
                    page.update()
                    return
                show_toast(t("toast_rg_added", name=val), kind="ok")
            data_mgr.set_folder_color("rec", val, picked[0])
            reset_form()
            rebuild_group_rows(apply_scale=True)
            refresh_all()
            page.update()

        name_in.on_submit = on_save
        rebuild_group_rows(apply_scale=False)

        open_sheet(
            ft.Column(
                [
                    heading(ft.Icons.FOLDER_OUTLINED, ft.Text(t("rg_title"), size=18, weight=ft.FontWeight.BOLD, color=p["text"])),
                    ft.Text(t("rg_subtitle"), size=12, color=p["muted"]),
                    ft.Row(
                        [
                            name_in,
                            ft.FilledButton(
                                content=save_btn_txt,
                                bgcolor=p["primary"],
                                color=contrast_text_for_bg(p["primary"]),
                                height=40,
                                on_click=on_save,
                            ),
                            cancel_btn,
                        ],
                        spacing=6,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    picker_slot,
                    list_col,
                ],
                scroll=ft.ScrollMode.ADAPTIVE,
                spacing=10,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            )
        )

    def confirm_delete_recurring(bill: Dict[str, Any]):
        p = pal()
        cur = data_mgr.currency
        bill_id = bill["id"]
        desc = bill.get("description", "")

        def finish_delete(remove_month: bool):
            page.pop_dialog()
            delete_with_undo(lambda: data_mgr.delete_recurring_bill(bill_id, remove_from_month=remove_month),
                             t("toast_rec_deleted", desc=desc), refresh_all)

        def on_confirm_template(e):
            page.pop_dialog()
            if data_mgr.has_recurring_entry_in_month(bill_id):
                dlg2 = ft.AlertDialog(
                    title=heading(ft.Icons.DELETE_OUTLINE_ROUNDED, ft.Text(t("dlg_del_rec_month_title"), color=p["text"])),
                    bgcolor=p["surface"],
                    content=ft.Text(
                        t("dlg_del_rec_month_msg", desc=desc, month=data_mgr.format_period(data_mgr.current_month, compact=True)),
                        color=p["text"],
                    ),
                    actions=[
                        ft.TextButton(content=ft.Text(t("mc_btn_cancel")), on_click=lambda e2: finish_delete(False)),
                        ft.FilledButton(content=ft.Text(t("btn_delete")), bgcolor=p["danger"], color=contrast_text_for_bg(p["danger"]), on_click=lambda e2: finish_delete(True)),
                    ],
                )
                page.show_dialog(dlg2)
            else:
                delete_with_undo(lambda: data_mgr.delete_recurring_bill(bill_id, remove_from_month=False),
                                 t("toast_rec_deleted", desc=desc), refresh_all)

        dlg = ft.AlertDialog(
            title=heading(ft.Icons.DELETE_OUTLINE_ROUNDED, ft.Text(t("dlg_del_rec_title"), color=p["text"])),
            bgcolor=p["surface"],
            content=ft.Text(t("dlg_del_rec_msg", desc=desc, cur=cur, price=f"{float(bill.get('price', 0.0)):,.2f}"), color=p["text"]),
            actions=[
                ft.TextButton(content=ft.Text(t("mc_btn_cancel")), on_click=lambda e: page.pop_dialog()),
                ft.FilledButton(content=ft.Text("✕"), bgcolor=p["danger"], color=contrast_text_for_bg(p["danger"]), on_click=on_confirm_template),
            ],
        )
        page.show_dialog(dlg)

    # --- Wishlist & Instant Resist Sheets ---

    def open_wishlist_sheet(prefill: Optional[Dict[str, Any]] = None):
        if data_mgr.view_mode:
            return
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency
        initial = prefill or {}

        init_p = float(initial.get("price", 0.0)) if "price" in initial else 0.0
        price_in = ft.TextField(
            label=t("ph_price", cur=cur),
            value=f"{init_p:.2f}" if init_p > 0 else "",
            keyboard_type=ft.KeyboardType.NUMBER,
            text_style=ft.TextStyle(size=20, weight=ft.FontWeight.BOLD),
            autofocus=True,
        )
        desc_in = ft.TextField(label=t("csv_desc"), hint_text=t("ph_wish_desc"), value=initial.get("description", ""))
        cat_dd = ft.Dropdown(
            label=t("csv_cat"),
            value=initial.get("category", "Gaming") if initial.get("category") in CATEGORIES else "Gaming",
            options=[ft.DropdownOption(key=c, text=tr_category(lang, c)) for c in CATEGORIES],
        )
        cool_dd = ft.Dropdown(
            label=t("lbl_cooldown"),
            value="48",
            options=[ft.DropdownOption(key=str(h), text=tr_cooldown(lang, h)) for h in COOLDOWN_HOURS_ORDER],
        )

        def save(e):
            desc = (desc_in.value or "").strip()
            if not desc:
                desc_in.error = t("dlg_wish_missing_desc")
                page.update()
                return
            try:
                price = parse_amount((price_in.value or "").replace(",", "."))
                if price <= 0:
                    raise ValueError
            except (ValueError, TypeError):
                price_in.error = t("dlg_wish_invalid_price")
                page.update()
                return
            hours = int(cool_dd.value or "48")
            data_mgr.add_wishlist_item({"description": desc, "price": price, "category": cat_dd.value or "Gaming", "cooldown_hours": hours})
            page.pop_dialog()
            show_toast(t("toast_wish_hours", desc=desc, hours=hours), kind="info")
            refresh_all()

        open_sheet(
            ft.Column(
                [
                    heading(ft.Icons.HOURGLASS_EMPTY_ROUNDED, ft.Text(t("wish_add_header"), size=18, weight=ft.FontWeight.BOLD, color=p["text"])),
                    price_in,
                    desc_in,
                    cat_dd,
                    cool_dd,
                    ft.FilledButton(
                        content=titled(ft.Icons.HOURGLASS_EMPTY_ROUNDED, ft.Text(t("btn_put_wishlist"), size=14, weight=ft.FontWeight.W_600), 18),
                        bgcolor=p["primary"],
                        color=contrast_text_for_bg(p["primary"]),
                        height=48,
                        on_click=save,
                    ),
                ],
                scroll=ft.ScrollMode.ADAPTIVE,
                spacing=10,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            )
        )

    def open_instant_resist_sheet():
        if data_mgr.view_mode:
            return
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency

        price_in = ft.TextField(label=t("ph_price", cur=cur), keyboard_type=ft.KeyboardType.NUMBER, text_style=ft.TextStyle(size=20, weight=ft.FontWeight.BOLD), autofocus=True)
        desc_in = ft.TextField(label=t("csv_desc"), hint_text=t("ph_wish_desc"))
        cat_dd = ft.Dropdown(
            label=t("csv_cat"),
            value="Gaming",
            options=[ft.DropdownOption(key=c, text=tr_category(lang, c)) for c in CATEGORIES],
        )

        def save(e):
            desc = (desc_in.value or "").strip()
            if not desc:
                desc_in.error = t("dlg_resist_missing_desc")
                page.update()
                return
            try:
                price = parse_amount((price_in.value or "").replace(",", "."))
                if price <= 0:
                    raise ValueError
            except (ValueError, TypeError):
                price_in.error = t("dlg_resist_invalid_price")
                page.update()
                return
            data_mgr.log_resisted_impulse(desc, price, cat_dd.value or "Gaming")
            page.pop_dialog()
            show_toast(t("toast_resisted_instant", cur=cur, price=f"{price:,.2f}", desc=desc), kind="ok")
            refresh_all()

        open_sheet(
            ft.Column(
                [
                    heading(ft.Icons.SHIELD_OUTLINED, ft.Text(t("btn_resist_now"), size=18, weight=ft.FontWeight.BOLD, color=p["success_text"])),
                    price_in,
                    desc_in,
                    cat_dd,
                    ft.FilledButton(
                        content=ft.Text(t("btn_wish_resist"), size=14, weight=ft.FontWeight.W_600),
                        bgcolor=p["success"],
                        color=contrast_text_for_bg(p["success"]),
                        height=48,
                        on_click=save,
                    ),
                ],
                spacing=10,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            )
        )

    def on_resist_wishlist(w_item: Dict[str, Any]):
        cur = data_mgr.currency
        desc = w_item.get("description", "")
        price = float(w_item.get("price", 0.0))
        data_mgr.log_resisted_impulse(desc, price, w_item.get("category", "Shopping"), wishlist_id=w_item["id"])
        show_toast(t("toast_resisted", desc=desc, cur=cur, price=f"{price:,.2f}"), kind="ok")
        refresh_all()

    def on_buy_wishlist(w_item: Dict[str, Any]):
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency
        desc = w_item.get("description", "")
        price = float(w_item.get("price", 0.0))
        rem_sec, status_str = format_cooldown_remaining(w_item.get("created_at", ""), int(w_item.get("cooldown_hours", 48)), lang=lang)

        def proceed_daily():
            def commit_buy():
                data_mgr.delete_wishlist_item(w_item["id"])
                data_mgr.add_entry({
                    "date": date.today().isoformat(),
                    "description": desc,
                    "price": price,
                    "category": w_item.get("category", "Shopping"),
                    "type": "Everyday Expense",
                    "necessity": "Unnecessary",
                    "comment": "",
                })
                show_toast(t("toast_entry_added", desc=desc, cur=cur, price=f"{price:,.2f}"), kind="ok")
                refresh_all()

            run_daily_budget_check(desc, price, commit_buy)

        if rem_sec > 0:
            dlg = ft.AlertDialog(
                title=heading(ft.Icons.HOURGLASS_EMPTY_ROUNDED, ft.Text(t("dlg_cooldown_not_done_title"), color=p["warning_text"], weight=ft.FontWeight.BOLD)),
                bgcolor=p["surface"],
                content=ft.Text(t("dlg_cooldown_not_done_msg", desc=desc, status=status_str, cur=cur, price=f"{price:,.2f}"), color=p["text"]),
                actions=[
                    ft.TextButton(content=ft.Text(t("mc_btn_cancel")), on_click=lambda e: page.pop_dialog()),
                    ft.FilledButton(content=titled(ft.Icons.SHOPPING_CART_OUTLINED, ft.Text(t("btn_wish_buy")), 18), bgcolor=p["warning_btn"], color=contrast_text_for_bg(p["warning_btn"]), on_click=lambda e: (page.pop_dialog(), proceed_daily())),
                ],
            )
            page.show_dialog(dlg)
        else:
            proceed_daily()

    def on_remove_wishlist(wish_id: int):
        delete_with_undo(lambda: data_mgr.delete_wishlist_item(wish_id), t("toast_removed"), refresh_all)

    def on_remove_resisted(res_id: int):
        delete_with_undo(lambda: data_mgr.delete_resisted_item(res_id), t("toast_removed"), refresh_all)

    # --- Preset Manager Bottom Sheet ---

    def open_preset_manager_sheet(editing_preset: Optional[Dict[str, Any]] = None):
        if data_mgr.view_mode:
            return
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency
        is_edit = editing_preset is not None
        init = editing_preset or {}

        label_in = ft.TextField(label=t("pm_ph_label"), value=init.get("label", ""), dense=True)
        desc_in = ft.TextField(label=t("pm_ph_desc"), value=init.get("description", ""), dense=True)
        init_p = float(init.get("price", 0.0)) if "price" in init else 0.0
        price_in = ft.TextField(label=t("pm_ph_price", cur=cur), value=f"{init_p:.2f}" if init_p > 0 else "", keyboard_type=ft.KeyboardType.NUMBER, dense=True)
        cat_dd = ft.Dropdown(label=t("csv_cat"), value=init.get("category", "Gaming") if init.get("category") in CATEGORIES else "Gaming", options=[ft.DropdownOption(key=c, text=tr_category(lang, c)) for c in CATEGORIES], dense=True)
        nec_dd = ft.Dropdown(label=t("lbl_necessity"), value=init.get("necessity", "Unnecessary"), options=[ft.DropdownOption(key=n, text=tr_necessity(lang, n)) for n in NECESSITY_LEVELS], dense=True)

        def save_preset(e):
            lbl = (label_in.value or "").strip()
            dsc = (desc_in.value or "").strip()
            if not lbl and not dsc:
                label_in.error = t("dlg_missing_preset_info")
                page.update()
                return
            raw_p = (price_in.value or "").strip().replace(",", ".")
            try:
                price = 0.0 if not raw_p else parse_amount(raw_p)
                if price < 0:
                    raise ValueError
            except ValueError:
                price_in.error = t("dlg_invalid_preset_price")
                page.update()
                return
            payload = {
                "label": lbl or dsc,
                "description": dsc or lbl,
                "price": price,
                "category": cat_dd.value or "Other",
                "type": "Everyday Expense",
                "necessity": nec_dd.value or "Unnecessary",
            }
            if is_edit and editing_preset is not None:
                data_mgr.update_preset(editing_preset["id"], payload)
            else:
                data_mgr.add_preset(payload)
            page.pop_dialog()
            refresh_all()
            open_preset_manager_sheet()

        def pick_emoji(emoji: str):
            label_in.value = with_emoji(label_in.value or "", emoji)
            label_in.update()

        def do_delete(pid: int):
            data_mgr.delete_preset(pid)
            page.pop_dialog()
            refresh_all()
            open_preset_manager_sheet()

        def do_restore(e):
            page.pop_dialog()
            dlg_r = ft.AlertDialog(
                title=heading(ft.Icons.SYNC_ROUNDED, ft.Text(t("pm_restore_title"), color=p["text"])),
                bgcolor=p["surface"],
                content=ft.Text(t("pm_restore_msg"), color=p["text"]),
                actions=[
                    ft.TextButton(content=ft.Text(t("mc_btn_cancel")), on_click=lambda e2: (page.pop_dialog(), open_preset_manager_sheet())),
                    ft.FilledButton(content=ft.Text(t("pm_btn_restore")), bgcolor=p["warning_btn"], color=contrast_text_for_bg(p["warning_btn"]), on_click=lambda e2: (data_mgr.restore_default_presets(), page.pop_dialog(), refresh_all(), open_preset_manager_sheet())),
                ],
            )
            page.show_dialog(dlg_r)

        rows: List[ft.Control] = []
        for pr in data_mgr.presets:
            pv = float(pr.get("price", 0.0))
            ps = fmt_money(pv) if pv > 0 else t("pm_var_price")
            rows.append(
                make_card(
                    padding=ft.Padding(10, 8, 10, 8),
                    radius=12,
                    bgcolor=p["surface_alt"],
                    content=ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Text(pr.get("label", ""), size=13, weight=ft.FontWeight.W_600, color=p["text"]),
                                    ft.Text(f"{tr_category(lang, pr.get('category', 'Other'))} • {ps}", size=11, color=p["muted"]),
                                ],
                                expand=True,
                                spacing=1,
                            ),
                            ft.IconButton(icon=ft.Icons.EDIT_OUTLINED, icon_size=22, icon_color=icon_color(ft.Icons.EDIT_OUTLINED), on_click=lambda e, item=pr: (page.pop_dialog(), open_preset_manager_sheet(editing_preset=item))),
                            ft.IconButton(icon=ft.Icons.DELETE_OUTLINE, icon_size=22, icon_color=p["danger"], on_click=lambda e, pid=pr["id"]: do_delete(pid)),
                        ],
                        spacing=4,
                    ),
                )
            )

        open_sheet(
            ft.Column(
                [
                    heading(ft.Icons.STAR_OUTLINE_ROUNDED, ft.Text(t("pm_title"), size=18, weight=ft.FontWeight.BOLD, color=p["text"])),
                    ft.Text(t("pm_edit_hdr", label=init.get("label", "")) if is_edit else t("pm_add_hdr"), size=12, weight=ft.FontWeight.W_600, color=p["primary_text"]),
                    label_in,
                    emoji_picker(pick_emoji, p, 18),
                    desc_in,
                    price_in,
                    ft.Row([ft.Container(content=cat_dd, expand=True), ft.Container(content=nec_dd, expand=True)], spacing=8),
                    ft.FilledButton(content=ft.Text(t("pm_btn_save") if is_edit else t("pm_btn_add"), size=13), bgcolor=p["primary"], color=contrast_text_for_bg(p["primary"]), height=44, on_click=save_preset),
                    ft.Divider(height=10, color=p["border"]),
                    ft.Row(
                        [
                            ft.Text(t("pm_list_hdr"), size=13, weight=ft.FontWeight.BOLD, color=p["text"]),
                            ft.TextButton(content=ft.Text(t("pm_btn_restore"), size=12, color=p["warning_text"]), on_click=do_restore),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    *(rows if rows else [ft.Text(t("pm_empty"), size=12, color=p["muted"])]),
                ],
                scroll=ft.ScrollMode.ADAPTIVE,
                spacing=8,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            )
        )

    # --- Settings Bottom Sheet (Responsive, Zero Cramped Fixed Box) ---

    def open_settings_sheet(start: str = ""):
        """Settings slide up as our own panel over the page, not a system bottom sheet. A system sheet closes
        itself on the phone's back button before the app hears of it; this panel gets the back button first,
        so on a subpage back steps to the list like the arrow, and on the list it slides the panel down."""
        if getattr(page, "_budget_settings_open", False):
            page._budget_settings_close()  # the settings button again: close
            return
        # "" is the list of settings, otherwise the open subpage. direct: opened straight on a page by a shortcut
        # elsewhere in the app, so finishing there closes the panel instead of going back to the list
        at = {"page": start, "direct": bool(start), "closing": False, "drag": 0.0}
        # The overlay lies under the app bar, between it and the bottom tabs. The panel fills that space from a
        # small gap down, so it never slides under the bar (a height worked out from the whole screen did), and
        # the settings button in the bar stays free to close it again. One size for the list and every subpage.
        top = 10
        bar = getattr(page.appbar, "toolbar_height", None)
        bar = bar if isinstance(bar, (int, float)) and bar > 0 else 64
        height = max(200, int((page.height or 800) - bar - top))  # about the panel's height, for dragging it
        slide = ft.Animation(SETTINGS_SLIDE_MS, ft.AnimationCurve.EASE_OUT_CUBIC)
        box = ft.Container(
            left=0, right=0, top=top, bottom=0, padding=ft.Padding(18, 0, 18, 0),
            offset=ft.Offset(0, 1), animate_offset=slide,  # starts below the screen
        )
        # The shade fades by its colour, not its opacity: fading the opacity of a full-screen layer redraws it
        # off screen every frame, which made the slide stutter on the phone.
        shade_on, shade_off = ft.Colors.with_opacity(0.45, "#000000"), ft.Colors.with_opacity(0.0, "#000000")
        scrim = ft.Container(
            left=0, top=0, right=0, bottom=0, bgcolor=shade_off,
            animate=ft.Animation(SETTINGS_SLIDE_MS), on_click=lambda e: close(),
        )
        layer = ft.Stack([scrim, box], expand=True)

        def frame(body: ft.Control) -> None:
            """The handle (drag it down to close) over the body, in the theme's current colours."""
            p = pal()
            body.expand = True  # scrolls under the handle
            grip = ft.GestureDetector(
                content=ft.Container(
                    content=ft.Container(width=36, height=4, border_radius=2, bgcolor=p["muted"]),
                    alignment=ft.Alignment.CENTER, padding=ft.Padding(0, 12, 0, 16), bgcolor=p["surface"],
                ),
                on_vertical_drag_update=dragging, on_vertical_drag_end=dropped,
            )
            box.content = ft.SafeArea(
                ft.Column([grip, body], spacing=0, expand=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                avoid_intrusions_top=False,
            )
            box.bgcolor = p["surface"]
            box.border = ft.Border.all(1, p["border"])
            box.border_radius = ft.BorderRadius.only(top_left=18, top_right=18)

        def dragging(e) -> None:
            at["drag"] = max(0.0, at["drag"] + (e.local_delta.y if e.local_delta else 0.0))
            box.animate_offset = None  # follow the finger
            box.offset = ft.Offset(0, at["drag"] / height)
            box.update()

        def dropped(e) -> None:
            box.animate_offset = slide
            fling = (e.primary_velocity or 0) > 700
            if fling or at["drag"] > height * 0.25:
                close()
                return
            at["drag"] = 0.0
            box.offset = ft.Offset(0, 0)
            box.update()

        def refresh_settings_in_place():
            cancel_search_debounce()
            tab_cache.clear()
            apply_page_theme()
            update_chrome()
            render_active_tab(force=True)
            frame(scale_control_tree(build_settings_body()))
            page.update()

        def go(name: str) -> None:
            at["page"], at["direct"] = name, False
            frame(scale_control_tree(build_settings_body()))
            page.update()

        def finish(back_to: str) -> None:
            if at["direct"]:
                close()
            else:
                go(back_to)

        def back() -> None:
            """The phone's back button or gesture: one step back, like the arrow; on the list, close."""
            if at["page"] and not at["direct"]:
                go("")
            else:
                close()

        async def back_pressed(e) -> None:
            await e.control.confirm_pop(False)  # the app stays; Settings handles it
            back()

        def key(e) -> None:  # Escape on a PC (the demo) stands in for the back button
            if e.key == "Escape":
                back()
            elif callable(keys_before):
                keys_before(e)

        view = page.views[0] if getattr(page, "views", None) else None
        keys_before = page.on_keyboard_event

        def hold_back(on: bool) -> None:
            if view is not None:
                view.can_pop, view.on_confirm_pop = (False, back_pressed) if on else (True, None)
            page.on_keyboard_event = key if on else keys_before
            page._budget_settings_open = on
            page._budget_settings_close = close

        def close() -> None:
            if at["closing"]:
                return
            at["closing"] = True
            hold_back(False)
            box.animate_offset = slide
            box.offset = ft.Offset(0, 1)
            scrim.bgcolor = shade_off
            page.update()

            async def remove() -> None:
                await asyncio.sleep(SETTINGS_SLIDE_MS / 1000 + 0.05)
                if layer in page.overlay:
                    page.overlay.remove(layer)
                    update_fab()  # the + button returns once the panel is gone, not during its slide
                    page.update()

            page.run_task(remove)

        def apply_ui_scale(new_val: float, toast: bool = False):
            target = normalize_ui_scale(new_val)
            if abs(target - data_mgr.ui_scale) < 1e-3:
                return
            data_mgr.set_ui_scale(target)
            refresh_settings_in_place()
            if toast:
                show_toast(t("toast_scale_changed", pct=int(round(target * 100))), kind="info")

        def build_settings_body() -> ft.Control:
            p = pal()
            lang = data_mgr.language
            active_pill_fg = contrast_text_for_bg(p["primary"])

            def on_curr(e):
                val = e.control.value
                if val and val != data_mgr.currency:
                    data_mgr.set_currency(val)
                    refresh_settings_in_place()
                    show_toast(t("toast_currency_set", cur=val), kind="info")

            def on_lang(e):
                val = e.control.value
                if val and val != data_mgr.language:
                    data_mgr.set_language(val)
                    refresh_settings_in_place()
                    show_toast(t("toast_lang_changed", lang=LANGUAGE_LABELS.get(val, val)), kind="info")

            def on_theme(tk: str, mode: Optional[str] = None):
                eff_mode = mode if mode in ("Light", "Dark") else ("Dark" if is_effective_dark() else "Light")
                data_mgr.set_color_theme(tk, appearance_mode=eff_mode)
                refresh_settings_in_place()
                mode_disp = tr_theme(data_mgr.language, eff_mode)
                show_toast(
                    t("toast_theme_changed", theme=f"{t(COLOR_THEMES[tk]['label_key'])} ({mode_disp})"),
                    kind="info",
                )

            scale_pct_txt = ft.Text(
                f"{int(round(data_mgr.ui_scale * 100))}%",
                size=13,
                weight=ft.FontWeight.BOLD,
                color=p["primary_text"],
            )

            scale_card = make_card(
                padding=12,
                radius=12,
                bgcolor=p["surface_alt"],
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Text(t("settings_lbl_ui_scale"), size=13, weight=ft.FontWeight.W_600, color=p["text"], expand=True),
                                scale_pct_txt,
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        ft.Row(
                            [
                                ft.Container(
                                    expand=True,
                                    alignment=ft.Alignment.CENTER,
                                    content=ft.Text("A−", size=13, weight=ft.FontWeight.BOLD, color=p["secondary_text"]),
                                    bgcolor=p["secondary"],
                                    border_radius=8,
                                    padding=ft.Padding(10, 8, 10, 8),
                                    ink=True,
                                    on_click=lambda e: apply_ui_scale(data_mgr.ui_scale - UI_SCALE_STEP, toast=False),
                                ),
                                ft.Container(
                                    expand=True,
                                    alignment=ft.Alignment.CENTER,
                                    content=ft.Text("A+", size=13, weight=ft.FontWeight.BOLD, color=p["secondary_text"]),
                                    bgcolor=p["secondary"],
                                    border_radius=8,
                                    padding=ft.Padding(10, 8, 10, 8),
                                    ink=True,
                                    on_click=lambda e: apply_ui_scale(data_mgr.ui_scale + UI_SCALE_STEP, toast=False),
                                ),
                                ft.Container(
                                    expand=True,
                                    alignment=ft.Alignment.CENTER,
                                    content=ft.Text(t("settings_btn_reset_scale"), size=10 if narrow() else 12, weight=ft.FontWeight.W_600, color=p["secondary_text"]),
                                    bgcolor=p["secondary"],
                                    border_radius=8,
                                    padding=ft.Padding(10, 8, 10, 8),
                                    ink=True,
                                    on_click=lambda e: apply_ui_scale(UI_SCALE_DEFAULT, toast=True),
                                ),
                            ],
                            spacing=8,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    ],
                    spacing=8,
                ),
            )

            cur_mode = "Dark" if is_effective_dark() else "Light"
            light_txt = tr_theme(lang, 'Light')
            dark_txt = tr_theme(lang, 'Dark')
            swatch_tiles: List[ft.Control] = []
            calm_tiles: List[ft.Control] = []
            for tk in COLOR_THEME_ORDER:
                meta = COLOR_THEMES[tk]
                tpal = meta["palette"]
                is_sel = tk == data_mgr.color_theme
                s_light = tpal["bg"][0]
                s_pri = tpal["primary"][0]
                s_dark = tpal["bg"][1]

                def _mode_pill(m_key: str, m_label: str, active: bool) -> ft.Control:
                    return ft.Container(
                        expand=True,
                        bgcolor=p["primary"] if active else p["secondary"],
                        border_radius=8,
                        padding=ft.Padding.symmetric(horizontal=6, vertical=6),
                        alignment=ft.Alignment(0, 0),
                        on_click=lambda e, k=tk, m=m_key: on_theme(k, m),
                        content=ft.Text(
                            m_label,
                            size=11,
                            weight=ft.FontWeight.BOLD if active else ft.FontWeight.W_500,
                            color=active_pill_fg if active else p["secondary_text"],
                        ),
                    )

                (calm_tiles if tk in CALM_THEMES else swatch_tiles).append(
                    ft.Container(
                        col={"xs": 12 if tight_layout() else 6},
                        bgcolor=p["surface_alt"],
                        border=ft.Border.all(2 if is_sel else 1, p["primary"] if is_sel else p["border"]),
                        border_radius=10,
                        padding=10,
                        content=ft.Column(
                            [
                                ft.Container(
                                    on_click=lambda e, k=tk: on_theme(k, None),
                                    content=ft.Column(
                                        [
                                            ft.Row(
                                                [
                                                    ft.Container(width=14, height=14, bgcolor=s_light, border_radius=7, border=ft.Border.all(1, p["border_strong"])),
                                                    ft.Container(width=14, height=14, bgcolor=s_pri, border_radius=7),
                                                    ft.Container(width=14, height=14, bgcolor=s_dark, border_radius=7, border=ft.Border.all(1, p["border_strong"])),
                                                ],
                                                spacing=5,
                                            ),
                                            ft.Text(
                                                t(meta["label_key"]),
                                                size=12,
                                                weight=ft.FontWeight.BOLD if is_sel else ft.FontWeight.W_500,
                                                color=p["primary_text"] if is_sel else p["text"],
                                            ),
                                        ],
                                        spacing=4,
                                    ),
                                ),
                                ft.Row(
                                    [
                                        _mode_pill("Light", light_txt, is_sel and cur_mode == "Light"),
                                        _mode_pill("Dark", dark_txt, is_sel and cur_mode == "Dark"),
                                    ],
                                    spacing=6,
                                ),
                            ],
                            spacing=8,
                        ),
                    )
                )

            view_only = data_mgr.view_mode

            def row(icon: str, title: str, summary: str, on_click, trailing: Optional[ft.Control] = None) -> ft.Control:
                words: List[ft.Control] = [ft.Text(title, size=14, weight=ft.FontWeight.W_600, color=p["text"])]
                if summary:
                    words.append(ft.Text(summary, size=12, color=p["muted"], max_lines=2, overflow=ft.TextOverflow.ELLIPSIS))
                if trailing is not None and tight_layout():
                    words.append(ft.Row([trailing]))
                    trailing = ft.Container(width=0)
                return ft.Container(
                    ink=on_click is not None, on_click=on_click, padding=ft.Padding(14, 11, 12, 11),
                    content=ft.Row(
                        [
                            ft.Container(
                                content=ft.Icon(icon, size=19, color=p["primary_text"]), width=36, height=36, border_radius=10,
                                bgcolor=ft.Colors.with_opacity(0.14, p["primary"]), alignment=ft.Alignment.CENTER,
                            ),
                            ft.Column(words, spacing=1, expand=True, tight=True),
                            trailing or ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, color=p["muted"]),
                        ],
                        spacing=12,
                    ),
                )

            def group(label: str, rows: List[ft.Control]) -> List[ft.Control]:
                lined: List[ft.Control] = []
                for item in rows:
                    if lined:
                        lined.append(ft.Divider(height=1, color=p["border"]))
                    lined.append(item)
                return [
                    ft.Text(label, size=12, weight=ft.FontWeight.BOLD, color=p["primary_text"]),
                    ft.Container(
                        content=ft.Column(lined, spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                        bgcolor=p["surface_alt"], border=ft.Border.all(1, p["border"]), border_radius=14,
                        clip_behavior=ft.ClipBehavior.HARD_EDGE,  # cheaper than ANTI_ALIAS while the panel slides
                    ),
                ]

            def panel(controls: List[ft.Control], title: str = "") -> ft.Control:
                return settings_panel(p, controls, title)

            def column(controls: List[ft.Control]) -> ft.Control:
                return ft.Column(
                    controls, scroll=ft.ScrollMode.ADAPTIVE, spacing=10, tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                )

            language = LANGUAGE_LABELS.get(data_mgr.language, data_mgr.language)
            look = f"{t(COLOR_THEMES[data_mgr.color_theme]['label_key'])} · {tr_theme(lang, cur_mode)} · {int(round(data_mgr.ui_scale * 100))}%"

            def pick_spend(mode: str) -> None:
                data_mgr.set_spend_mode(mode)
                refresh_all()
                refresh_settings_in_place()

            def spend_button(mode: str, label: str) -> ft.Control:
                on = data_mgr.spend_mode == mode
                return ft.Container(
                    height=32, padding=ft.Padding(10, 0, 10, 0), border_radius=10, ink=True, alignment=ft.Alignment.CENTER,
                    bgcolor=p["primary"] if on else None,
                    on_click=None if view_only else (lambda e, m=mode: pick_spend(m)),
                    content=ft.Text(label, size=12, weight=ft.FontWeight.BOLD, color=contrast_text_for_bg(p["primary"]) if on else p["muted"]),
                )

            spend_toggle = ft.Container(
                padding=3, border_radius=13, bgcolor=p["surface"], border=ft.Border.all(1, p["border"]),
                content=ft.Row([spend_button("daily", t("spend_mode_daily")), spend_button("weekly", t("spend_mode_weekly"))], spacing=2, tight=True),
            )

            subpages = {
                "income": (t("settings_sec_income"), lambda: [panel(
                    build_income_form(lambda: finish(""), at["direct"]), t("settings_sec_income"))]),
                "period": (t("period_sec_title"), lambda: [panel(
                    build_period_form(lambda: finish("period")), t("period_sec_title"))]),
                "general": (t("settings_sec_language"), lambda: [panel([
                    ft.Row([ft.Dropdown(expand=True, label=t("settings_lbl_currency"), value=data_mgr.currency, disabled=data_mgr.has_financial_records(), options=[ft.DropdownOption(key=c, text=c) for c in CURRENCIES], on_select=on_curr)]),
                    ft.Row([ft.Dropdown(expand=True, label=t("settings_lbl_lang"), value=data_mgr.language, options=[ft.DropdownOption(key=code, text=label) for code, label in LANGUAGE_LABELS.items()], on_select=on_lang)]),
                ], t("settings_sec_language")),
                    panel([build_exchange_section(page, data_mgr, t, p, mobile=True)], t("fx_section"))]),
                "food": (t("food_section"), lambda: [panel(
                    [build_food_settings(food, t, refresh_settings_in_place, p, page=page, lang=data_mgr.language,
                                         on_time=lambda: reminders.sync(page, data_mgr, t))], t("food_section"))]),
                "look": (t("settings_cat_look"), lambda: [scale_card, panel([
                    ft.Text(t("theme_group_standard"), size=12, weight=ft.FontWeight.BOLD, color=p["muted"]),
                    ft.ResponsiveRow(swatch_tiles, spacing=8, run_spacing=8),
                    ft.Container(height=6),
                    ft.Text(t("theme_group_calm"), size=12, weight=ft.FontWeight.BOLD, color=p["muted"]),
                    ft.ResponsiveRow(calm_tiles, spacing=8, run_spacing=8),
                ], t("settings_sec_theme"))]),
                "reminders": (t("rem_title"), lambda: [panel([reminders.build_reminder_section(page, data_mgr, t, mobile=True, p=p)])]),
                "users": (t("users_section"), lambda: [panel([users_ui.build_users_section(page, p, t, mobile=True)])]),
                "sync": (t("sync_section"), lambda: [panel([sync_ui.build_sync_section(page, p, t, mobile=True)])]),
                "backup": (t("data_section"), lambda: [panel([build_backup_section(page, data_mgr, t, refresh_all, mobile=True)])]),
                "updates": (t("settings_cat_updates"), lambda: [panel([build_update_section(page, p, t, mobile=True)])]),
                "lock": (t("lock_title"), lambda: [panel([app_lock.build_lock_section(
                    page, data_mgr.base_dir, t, p, refresh_settings_in_place)], t("lock_title"))]),
                "receipt": (t("scan_section"), lambda: [panel([build_receipt_settings(
                    page, data_mgr.base_dir, t, p, show_toast, refresh_settings_in_place)], t("scan_section"))]),
            }
            if at["page"] in subpages:
                _title, make = subpages[at["page"]]  # each box inside carries its own name
                back = ft.IconButton(icon=ft.Icons.ARROW_BACK_ROUNDED, icon_color=p["text"], on_click=lambda e: go(""))
                header = ft.Row([back, ft.Text(t("settings_title"), size=18, weight=ft.FontWeight.BOLD, color=p["text"], expand=True)], spacing=4)
                return column([header, *make()])

            controller = getattr(page, "_budget_sync", None)
            account = controller.engine.account if controller else None
            users = profiles.load(page._budget_root) if getattr(page, "_budget_root", None) else None
            user = next((u for u in users["users"] if u["id"] == users["active"]), None) if users else None
            income = (
                f"{fmt_money(data_mgr.salary, 0)} • {format_hours(data_mgr.work_hours_per_month)}h"
                + (f" • {t('settings_want_limit')}: {fmt_money(data_mgr.want_limit, 0)}" if data_mgr.want_limit > 0 else "")
            )

            def open_row(name: str, icon: str, summary: str = "") -> ft.Control:
                return row(icon, subpages[name][0], summary, lambda e: go(name))

            return column([
                heading(ft.Icons.SETTINGS_OUTLINED, ft.Text(t("settings_title"), size=19, weight=ft.FontWeight.BOLD, color=p["text"])),
                *group(t("settings_cat_budget"), [
                    row(ft.Icons.PAYMENTS_OUTLINED, t("settings_sec_income"), income,
                        None if view_only else (lambda e: go("income"))),
                    row(ft.Icons.CALENDAR_VIEW_WEEK_ROUNDED, t("spend_mode_title"), "", None, trailing=spend_toggle),
                    row(ft.Icons.EVENT_REPEAT_ROUNDED, t("period_sec_title"),
                        f"{t('period_summary_tag', day=data_mgr.salary_day)} • {data_mgr.format_period(compact=True)}",
                        None if view_only else (lambda e: go("period"))),
                ]),
                *group(t("settings_cat_app"), [
                    open_row("general", ft.Icons.LANGUAGE_ROUNDED, f"{language} • {data_mgr.currency}"),
                    open_row("look", ft.Icons.PALETTE_OUTLINED, look),
                    open_row("food", ft.Icons.RESTAURANT_ROUNDED, t("settings_on" if food.enabled else "settings_off")),
                    open_row("receipt", ft.Icons.DOCUMENT_SCANNER_OUTLINED,
                             t("settings_on" if receipt_scan.load_key(data_mgr.base_dir) else "settings_off")),
                    open_row("reminders", ft.Icons.NOTIFICATIONS_OUTLINED, t("settings_on" if data_mgr.reminders_on else "settings_off")),
                ]),
                *group(t("settings_cat_data"), [
                    open_row("users", ft.Icons.PEOPLE_OUTLINE_ROUNDED, users_ui._name(t, user) if user else ""),
                    open_row("sync", ft.Icons.SYNC_ROUNDED, account["email"] if account else t("settings_off")),
                    open_row("lock", ft.Icons.LOCK_OUTLINE_ROUNDED,
                             t("settings_on" if app_lock.is_on(data_mgr.base_dir) else "settings_off")),
                    open_row("backup", ft.Icons.BACKUP_OUTLINED),
                    open_row("updates", ft.Icons.SYSTEM_UPDATE_ROUNDED, t("upd_current", version=APP_VERSION)),
                    row(ft.Icons.NEW_RELEASES_OUTLINED, t("whatsnew_row"), "", lambda e: whats_new.show_again(page, data_mgr, t, p)),
                ]),
            ])

        frame(scale_control_tree(build_settings_body()))
        hold_back(True)
        page.overlay.append(layer)
        page.update()

        async def slide_in() -> None:
            # Drawn below the screen first, so the move up animates. The pause lets the phone lay the panel out
            # before the slide begins: started at once, its first frames were dropped.
            await asyncio.sleep(0.08)
            if not at["closing"]:
                box.offset = ft.Offset(0, 0)
                scrim.bgcolor = shade_on
                page.update()
            # The + button would float over the panel. It goes once the panel is up: a second animation
            # during the slide made it stutter.
            await asyncio.sleep(SETTINGS_SLIDE_MS / 1000 + 0.05)
            if not at["closing"]:
                update_fab()
                page.update()

        page.run_task(slide_in)

    # --- Month Archive Bottom Sheet ---

    def open_month_picker_sheet():
        p = pal()
        available = data_mgr.list_available_months()

        def select_month(m_key: str):
            data_mgr.load_month(m_key)
            if not data_mgr.view_mode:
                data_mgr.sync_recurring_bills_for_current_month()
            page.pop_dialog()
            refresh_all()

        header_row = ft.Row(
            [
                heading(ft.Icons.CALENDAR_MONTH_OUTLINED, ft.Text(mt("select_month"), size=18, weight=ft.FontWeight.BOLD, color=p["text"], expand=True)),
                *(
                    [
                        ft.FilledTonalButton(
                            content=ft.Text(t("period_summary_tag", day=data_mgr.salary_day), size=12),
                            icon=ft.Icons.EVENT_REPEAT_ROUNDED,
                            on_click=lambda e: (page.pop_dialog(), open_period_sheet()),
                        )
                    ]
                    if not data_mgr.view_mode
                    else []
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        if tight_layout():
            header_row = ft.Column(header_row.controls, spacing=8, tight=True)
        tiles: List[ft.Control] = [header_row]
        for m in reversed(available):
            is_cur = m == data_mgr.current_month
            is_active = m == data_mgr.active_display_month
            base_lbl = data_mgr.format_period(m, compact=True)
            label = f"{base_lbl} {t('month_current_suffix')}" if is_cur else f"{base_lbl}{t('mode_archive')}"
            tiles.append(
                ft.ListTile(
                    leading=ft.Icon(ft.Icons.CALENDAR_MONTH_ROUNDED, color=p["primary_text"] if is_cur else p["muted"]),
                    title=ft.Text(label, weight=ft.FontWeight.BOLD if is_active else ft.FontWeight.NORMAL, color=p["text"]),
                    trailing=ft.Icon(ft.Icons.CHECK_ROUNDED, color=p["primary_text"]) if is_active else None,
                    on_click=lambda e, k=m: select_month(k),
                )
            )
        open_sheet(ft.Column(tiles, scroll=ft.ScrollMode.ADAPTIVE, spacing=4, tight=True))

    # --- First-Start Onboarding Screen (full-screen mobile-first, centered card on desktop) ---

    onboarding_active: List[bool] = [False]
    rebuild_onboarding_ref: List[Optional[Callable[[], None]]] = [None]
    swipe_area = ft.GestureDetector(content=content_area, on_horizontal_drag_end=swipe, expand=True)
    main_shell = ft.Column([view_banner_slot, section_switch_slot, period_row_slot, swipe_area], expand=True, spacing=0)

    shown_width: List[Any] = [page.width]

    def on_width_change(e):
        if onboarding_active[0] or page.width == shown_width[0]:
            return
        shown_width[0] = page.width
        update_chrome()
        tab_cache.clear()
        render_active_tab(force=True)
        page.update()

    page.on_resize = on_width_change

    def mount_main_shell():
        onboarding_active[0] = False
        rebuild_onboarding_ref[0] = None
        page.controls.clear()
        page.controls.append(main_shell)
        refresh_all()

    def open_onboarding_screen():
        onboarding_active[0] = True
        state: Dict[str, Any] = {
            "lang": data_mgr.language,
            "cur": data_mgr.currency,
            "salary_day": data_mgr.salary_day,
            "rem": "",
            "sav": "",
            "sal": "",
            "err": False,
        }

        def lt(key: str, **kwargs) -> str:
            return tr_plain(state["lang"], key, **kwargs)

        def parse_amt(raw: str) -> float:
            cleaned = str(raw or "").strip().replace(" ", "").replace("\u00a0", "").replace(",", ".")
            if not cleaned:
                return 0.0
            val = parse_amount(cleaned)
            if val < 0:
                raise ValueError
            return round(val, 2)

        def compute_preview_texts() -> Tuple[str, str]:
            today = date.today()
            next_pd = first_next_payday(today, state["salary_day"], state.get("received", False))
            first_end = next_pd - timedelta(days=1)
            days = max(1, (first_end - today).days + 1)
            period_str = format_period_label(today, first_end, lang=state["lang"], compact=True)
            next_str = nice_date(state["lang"], next_pd)
            try:
                rem_v = parse_amt(state["rem"])
            except ValueError:
                rem_v = 0.0
            try:
                sal_v = parse_amt(state["sal"])
            except ValueError:
                sal_v = 0.0

            if rem_v > 0:
                first_txt = lt(
                    "onboard_preview_first",
                    period=period_str,
                    days=days,
                    cur=state["cur"],
                    rem=f"{rem_v:,.2f}",
                    daily=f"{(rem_v / days):,.2f}",
                )
            else:
                first_txt = lt("onboard_preview_first_zero", period=period_str, days=days)

            if sal_v > 0:
                next_txt = lt(
                    "onboard_preview_next_sal",
                    next_date=next_str,
                    cur=state["cur"],
                    sal=f"{sal_v:,.2f}",
                )
            else:
                next_txt = lt("onboard_preview_next_unset", next_date=next_str)
            return first_txt, next_txt

        def render():
            p = pal()
            cur = state["cur"]
            apply_page_theme()
            page.appbar = None
            page.navigation_bar = None
            page.floating_action_button = None
            page.bgcolor = p["bg"]

            first_txt, next_txt = compute_preview_texts()
            preview_first = ft.Text(first_txt, size=13, weight=ft.FontWeight.BOLD, color=p["text"])
            preview_next = ft.Text(next_txt, size=12, color=p["muted"])
            err_txt = ft.Text(
                lt("onboard_err_invalid") if state["err"] else "",
                size=12,
                weight=ft.FontWeight.W_600,
                color=p["danger_text"],
                visible=bool(state["err"]),
            )

            def update_preview_live():
                ft1, ft2 = compute_preview_texts()
                preview_first.value = ft1
                preview_next.value = ft2
                try:
                    preview_first.update()
                    preview_next.update()
                except Exception:
                    page.update()
                if state["err"]:
                    state["err"] = False
                    err_txt.visible = False
                    try:
                        err_txt.update()
                    except Exception:
                        page.update()

            def on_lang_tap(code: str):
                if state["lang"] != code:
                    state["lang"] = code
                    render()

            def on_cur_tap(c: str):
                if c in CURRENCIES and state["cur"] != c:
                    state["cur"] = c
                    render()

            def on_payday_sel(e):
                try:
                    state["salary_day"] = int(e.control.value)
                except (TypeError, ValueError):
                    pass
                show_received()
                received_cb.update()
                update_preview_live()

            def on_received(e):
                state["received"] = bool(e.control.value)
                update_preview_live()

            received_cb = ft.Checkbox(value=state.get("received", False), on_change=on_received)

            def show_received():
                early = early_salary_date(date.today(), state["salary_day"])
                received_cb.visible = early is not None
                if early is not None:
                    received_cb.label = lt("onboard_salary_received", date=format_loc_short_date(state["lang"], early))

            show_received()

            def on_rem_chg(e):
                state["rem"] = e.control.value or ""
                update_preview_live()

            def on_sav_chg(e):
                state["sav"] = e.control.value or ""
                if state["err"]:
                    state["err"] = False
                    err_txt.visible = False
                    page.update()

            def on_sal_chg(e):
                state["sal"] = e.control.value or ""
                update_preview_live()

            def on_submit(e):
                try:
                    rem_v = parse_amt(state["rem"])
                    sav_v = parse_amt(state["sav"])
                    sal_v = parse_amt(state["sal"])
                except ValueError:
                    state["err"] = True
                    err_txt.value = lt("onboard_err_invalid")
                    err_txt.visible = True
                    page.update()
                    return
                _, _, next_pd = data_mgr.complete_onboarding(
                    salary_received=state.get("received", False),
                    remaining_money=rem_v,
                    initial_savings=sav_v,
                    monthly_salary=sal_v,
                    salary_day=state["salary_day"],
                    currency=state["cur"],
                    language=state["lang"],
                )
                mount_main_shell()
                next_str = nice_date(data_mgr.language, next_pd)
                show_toast(t("toast_onboard_done", next_date=next_str), kind="ok")
                sync_ui.show_account_tip(page, pal(), t)

            def make_chip(label: str, selected: bool, on_tap) -> ft.Container:
                bg = p["primary"] if selected else p["surface"]
                fg = contrast_text_for_bg(p["primary"]) if selected else p["text"]
                bdr = p["primary"] if selected else p["border"]
                return ft.Container(
                    content=ft.Text(
                        label,
                        size=12,
                        weight=ft.FontWeight.W_600 if selected else ft.FontWeight.NORMAL,
                        color=fg,
                    ),
                    bgcolor=bg,
                    border=ft.Border.all(1, bdr),
                    border_radius=10,
                    padding=ft.Padding(12, 6, 12, 6),
                    on_click=on_tap,
                )

            def make_num_field(
                title: str,
                hint: str,
                val: str,
                on_chg,
                bold_val: bool = False,
            ) -> ft.Column:
                tf = ft.TextField(
                    value=val,
                    hint_text="0.00",
                    prefix=ft.Text(f"{cur} ", size=14, weight=ft.FontWeight.W_600, color=p["muted"]),
                    keyboard_type=ft.KeyboardType.NUMBER,
                    text_size=15 if bold_val else 14,
                    filled=True,
                    fill_color=p["entry_bg"],
                    border=field_border(p["entry_border"], p["primary"], 10),
                    dense=True,
                    content_padding=ft.Padding(14, 12, 14, 12),
                    on_change=on_chg,
                    autofocus=False,
                )
                return ft.Column(
                    [
                        ft.Text(title, size=13, weight=ft.FontWeight.W_600, color=p["text"]),
                        tf,
                        ft.Text(hint, size=11, color=p["muted"]),
                    ],
                    spacing=5,
                    tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                )

            lang_chips = [
                make_chip(label, state["lang"] == code, lambda e, c=code: on_lang_tap(c))
                for code, label in LANGUAGE_LABELS.items()
            ]
            cur_chips = [
                make_chip(c, state["cur"] == c, lambda e, cc=c: on_cur_tap(cc))
                for c in CURRENCIES
            ]

            payday_dd = ft.Dropdown(
                value=str(state["salary_day"]),
                expand=True,
                filled=True,
                fill_color=p["entry_bg"],
                border=field_border(p["entry_border"], p["primary"], 10),
                dense=True,
                menu_height=280,
                options=[
                    ft.DropdownOption(
                        key=str(d),
                        text=lt("period_day_1_option") if d == 1 else lt("period_day_option", day=d),
                    )
                    for d in range(1, 32)
                ],
                on_select=on_payday_sel,
            )

            top_bar = ft.Row([make_pill(lt("onboard_badge").strip(), p["toast_info_bg"], p["toast_info_fg"])])

            form_card = make_card(
                padding=16,
                radius=12,
                content=ft.Column(
                    [
                        make_num_field(
                            lt("onboard_lbl_remaining", cur=cur),
                            lt("onboard_hint_remaining"),
                            state["rem"],
                            on_rem_chg,
                            bold_val=True,
                        ),
                        ft.Divider(height=1, color=p["border"]),
                        make_num_field(
                            lt("onboard_lbl_savings", cur=cur),
                            lt("onboard_hint_savings"),
                            state["sav"],
                            on_sav_chg,
                        ),
                        ft.Divider(height=1, color=p["border"]),
                        make_num_field(
                            lt("onboard_lbl_salary", cur=cur),
                            lt("onboard_hint_salary"),
                            state["sal"],
                            on_sal_chg,
                        ),
                        ft.Divider(height=1, color=p["border"]),
                        ft.Column(
                            [
                                ft.Text(
                                    lt("onboard_lbl_payday"),
                                    size=13,
                                    weight=ft.FontWeight.W_600,
                                    color=p["text"],
                                ),
                                ft.Row([payday_dd]),
                                received_cb,
                            ],
                            spacing=6,
                            tight=True,
                            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        ),
                    ],
                    spacing=12,
                    tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
            )

            preview_box = make_card(
                padding=14,
                radius=12,
                bgcolor=p["surface_alt"],
                border_color=p["primary"],
                content=ft.Column(
                    [
                        ft.Text(
                            lt("onboard_preview_hdr"),
                            size=12,
                            weight=ft.FontWeight.BOLD,
                            color=p["primary_text"],
                        ),
                        preview_first,
                        preview_next,
                    ],
                    spacing=4,
                    tight=True,
                ),
            )

            scroll_items: List[ft.Control] = [
                top_bar,
                ft.Column(
                    [
                        ft.Text(lt("onboard_heading"), size=22, weight=ft.FontWeight.BOLD, color=p["text"]),
                        ft.Text(lt("onboard_subtitle"), size=13, color=p["muted"]),
                    ],
                    spacing=4,
                    tight=True,
                ),
                ft.Column(
                    [
                        ft.Row(lang_chips, wrap=True, spacing=6, run_spacing=6),
                        ft.Row(cur_chips, wrap=True, spacing=6, run_spacing=6),
                    ],
                    spacing=6,
                    tight=True,
                ),
                form_card,
                preview_box,
                err_txt,
                ft.TextButton(
                    content=ft.Text(lt("sync_have_account"), size=13),
                    on_click=lambda _e: sync_ui.open_account_dialog(
                        page._budget_sync, p, create=False, first=sync_engine.USE_CLOUD),
                ),
                *([ft.TextButton(
                    content=ft.Text(lt("users_switch"), size=13),
                    on_click=lambda _e: users_ui.open_switcher(page, p, lt),
                )] if users_ui.several(page) else []),
                ft.Container(height=12),
            ]

            scroll_body = ft.ListView(
                controls=scroll_items,
                expand=True,
                spacing=12,
                padding=ft.Padding(16, 10, 16, 16),
            )

            save_btn = ft.FilledButton(
                content=ft.Text(
                    lt("onboard_btn_start"),
                    size=15,
                    weight=ft.FontWeight.BOLD,
                    color=contrast_text_for_bg(p["primary"]),
                ),
                height=48,
                expand=True,
                on_click=on_submit,
                style=ft.ButtonStyle(
                    bgcolor=p["primary"],
                    color=contrast_text_for_bg(p["primary"]),
                    shape=ft.RoundedRectangleBorder(radius=12),
                ),
            )

            pinned_footer = ft.Container(
                bgcolor=p["surface"],
                border=ft.Border.only(top=ft.BorderSide(1, p["border"])),
                padding=ft.Padding(16, 10, 16, 12),
                content=ft.Row([save_btn], expand=True),
            )

            screen_col = ft.Column(
                [scroll_body, pinned_footer],
                expand=True,
                spacing=0,
            )

            if is_mobile:
                root_ctrl: ft.Control = ft.SafeArea(
                    content=scale_control_tree(screen_col),
                    expand=True,
                )
            else:
                card_shell = ft.Container(
                    width=540,
                    bgcolor=p["bg"],
                    border=ft.Border.all(1, p["border"]),
                    border_radius=10,
                    clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                    content=scale_control_tree(screen_col),
                )
                root_ctrl = ft.Container(
                    expand=True,
                    alignment=ft.Alignment.CENTER,
                    padding=ft.Padding(20, 20, 20, 20),
                    content=card_shell,
                )

            page.controls.clear()
            page.controls.append(root_ctrl)
            page.update()

        rebuild_onboarding_ref[0] = render
        render()

    def on_brightness_change(e):
        if data_mgr.theme_mode == "System":
            if onboarding_active[0] and rebuild_onboarding_ref[0] is not None:
                rebuild_onboarding_ref[0]()
            else:
                refresh_all()

    page.on_platform_brightness_change = on_brightness_change

    left_at = [0.0]  # when the app was put away

    def lock_now() -> None:
        extra = [ft.TextButton(content=ft.Text(t("users_switch")),
                               on_click=lambda _e: users_ui.open_switcher(page, pal(), t))] if users_ui.several(page) else []
        controller = getattr(page, "_budget_sync", None)
        check = controller.engine.password_is_right if controller and controller.engine.account else None
        app_lock.show_lock(page, data_mgr.base_dir, t, pal(), extra, check)

    async def on_app_lifecycle(e):
        # Coming back from another app with the keyboard still open could leave the lower half of the
        # screen blank (the keyboard's space was never given back). Nudging the page padding by a
        # hair makes the app lay itself out again against the real screen size.
        if e.state in (ft.AppLifecycleState.HIDE, ft.AppLifecycleState.PAUSE):
            left_at[0] = left_at[0] or time.monotonic()
            past_edit_ui.lock_when_leaving(data_mgr, on_past_locked)
            return
        if e.state not in (ft.AppLifecycleState.RESUME, ft.AppLifecycleState.SHOW):
            return
        if left_at[0] and time.monotonic() - left_at[0] >= app_lock.RELOCK_AFTER:
            lock_now()
        left_at[0] = 0.0
        for pad in (0.5, 0):
            page.padding = pad
            page.update()
            await asyncio.sleep(0.12)

    page.on_app_lifecycle_state_change = on_app_lifecycle

    def on_notification(payload: str, action: str) -> None:
        """A tap on a system notification, or on one of its buttons."""
        if app_lock.locked(page) and action in ("done", "tomorrow"):
            # asked for on the notification itself and shows nothing: done now, drawn after the PIN
            if data_mgr.damaged or data_mgr.view_mode:
                return
            quiet = reminder_actions._replace(done=data_mgr.toggle_todo, moved=lambda: None,
                                              changed=lambda: reminders.sync(page, data_mgr, t))
            reminders.respond(data_mgr, payload, action, quiet)
            reminders.sync(page, data_mgr, t)
            then = getattr(page, "_budget_after_unlock", None)
            page._budget_after_unlock = lambda: (refresh_all(), then() if then else None)
            return
        if app_lock.locked(page):  # nothing opens over the lock: it waits for the PIN
            page._budget_after_unlock = lambda: on_notification(payload, action)
            return
        if data_mgr.damaged or not data_mgr.onboarding_completed:
            return
        if getattr(page, "_budget_settings_open", False):
            page._budget_settings_close()  # it covers the tabs
        if data_mgr.view_mode:
            return_to_current_month()  # a reminder is about now
        reminders.respond(data_mgr, payload, action, reminder_actions)

    reminders.listen(page, on_notification)

    # Mount & render
    if data_mgr.damaged:
        mount_main_shell()
        attach(page, data_mgr, t, show_toast, refresh_all, reminder_actions, popup=False)
        return
    attach(page, data_mgr, t, show_toast, refresh_all, reminder_actions, popup=False)
    tell_set_aside(page, food, t)

    def after_sync():
        if onboarding_active[0]:
            if not data_mgr.onboarding_completed:
                return
            page.controls.clear()  # signed in from the first-start screen
            mount_main_shell()
        else:
            refresh_all()

    def shared_news(lines: List[str]) -> None:
        show_toast("\n".join(lines[:4]), kind="info")
        reminders.announce(page, t, t("trip_news"), "\n".join(lines[:4]))

    sync_ui.start(page, data_mgr, t, after_sync, palette=pal).on_shared = shared_news  # before the shell is mounted
    if not data_mgr.onboarding_completed:
        open_onboarding_screen()
    else:
        mount_main_shell()
        if not getattr(page, "_budget_switched", False):
            page.run_task(notify_if_update, page, pal(), t, mobile=True)
        if data_mgr.rollover_notice:
            old_m, new_m = data_mgr.rollover_notice
            data_mgr.rollover_notice = None
            announce_new_period(old_m, new_m)
    page._budget_locked = False  # a rebuilt app (another user) starts afresh
    lock_now()  # last, so it lies over anything that popped up while opening


if __name__ == "__main__":
    ft.run(main, assets_dir=os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets"))
