"""PC desktop UI for Budget Tracker (Flet 1.x): widescreen layout with a KPI sidebar and 7 workspaces.

Tabs: Transactions, Recurring, Impulse, Savings, Analytics, To-Do, Calendar.
Data/rules live in `budget_data_manager.py`; chart drawing in `charts.py`; strings in `translations.py`.
Launched through `main.py` (never import this file under the name `flet_desktop`, which is Flet's own package).
"""

from __future__ import annotations

import asyncio
import calendar
from datetime import date, timedelta
import os
import sys
import threading

import fx
import past_edit_ui
import time

import app_lock
import receipt_scan
from typing import Any, Callable, Dict, List, Optional, Tuple

import flet as ft

from charts import (
    hue as tone,
    blend_hex_colors,
    build_balance_curve_chart,
    build_donut_chart,
    build_savings_growth_chart,
    build_savings_monthly_chart,
    build_vertical_bar_chart,
    build_year_trend_chart,
    with_alpha,
)
from update_ui import build_update_section, notify_if_update
import profiles
import salary_check
import sync_engine
import sync_ui
import users_ui
from projects_ui import build_project_chips, build_project_list, build_project_view, project_tag
from purchases_ui import build_purchases_card
from photos_ui import build_photo_box, pick_images
from receipt_ui import build_receipt_settings, receipt_scan_error
from shared_projects import owed
from shared_ui import build_join, build_shared
from ui_kit import (
    day_picker,
    weeks_over_note,
    ink,
    keep_scroll,
    SubtaskEditor,
    daily_today_view,
    days_over_note,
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
    CATEGORY_COLORS,
    build_scaled_text_theme,
    popup_themes,
    style_popups,
    heading,
    months_picker,
    color_picker, FOLDER_RADIUS, logo_mark, section_header_look, emoji_choice, emoji_picker, folder_look, icon_color, readable, refine_palette, strip_emoji, tag, titled,
    toggle_mark, tr_plain, with_emoji,
)
from data_ui import attach, build_backup_section, build_exchange_section, convert_foreign
from nutrition_data import Nutrition
from nutrition_ui import build_food_settings, build_food_view, tell_set_aside
from category_ui import build_category_legend
import inbox_ui
import reminders
from calendar_spans import color_indexes, is_weekend, span_of, week_lanes
from storage import parse_amount
from win32_titlebar import apply_win32_dwm_titlebar, find_flet_windows_hwnd

from budget_data_manager import (
    BudgetError,
    clean_photos,
    shrink_photo,
    entry_amount,
    BudgetDataManager,
    CATEGORIES,
    clean_notify,
    COLOR_THEMES,
    DEFAULT_SIDEBAR_CARD_ORDER,
    CALM_THEMES,
    COLOR_THEME_ORDER,
    CURRENCIES,
    EXPENSE_TYPES,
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
    entry_day,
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
    format_short_date as format_loc_short_date,
    nice_date,
    tr_category,
    tr_cooldown,
    tr_income_tag,
    tr_necessity,
    tr_savings_source,
    tr_sort,
    tr_theme,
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
    "Medicine": ft.Icons.MEDICATION_ROUNDED,
    "Alcohol": ft.Icons.LOCAL_BAR_ROUNDED,
    "Addictions": ft.Icons.SMOKING_ROOMS_ROUNDED,
    "Tasks": ft.Icons.CHECKLIST_ROUNDED,
    "Other": ft.Icons.CATEGORY_ROUNDED,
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

TX_PAGE_SIZE = 40
IDX_TODO = 5  # To-Do list tab
IDX_CAL = 6  # To-Do calendar tab
IDX_FOOD, IDX_FOOD_LIB, IDX_FOOD_PROG, IDX_FOOD_BODY = 7, 8, 9, 10  # Food: today, foods, eating statistics, body
IDX_HOME = 11  # Today: money, tasks and food of the day side by side
FOOD_VIEWS = {IDX_FOOD: "meals", IDX_FOOD_LIB: "library", IDX_FOOD_PROG: "progress", IDX_FOOD_BODY: "health"}
# Screens that share a page with another one: asking for them opens that page.
MERGED = {1: 0, 2: 3, IDX_CAL: IDX_TODO, IDX_FOOD_LIB: IDX_FOOD, IDX_FOOD_PROG: IDX_FOOD_BODY}
# Canvas charts: sample resize events sparsely and redraw only once the window stops moving.
CANVAS_RESIZE_INTERVAL_MS = 200
CANVAS_RESIZE_SETTLE_SEC = 0.25














# ---------------------------------------------------------------------------
# GPU-Accelerated Native Flet Canvas Charts (60fps, Zero Matplotlib)
# ---------------------------------------------------------------------------















# ---------------------------------------------------------------------------
# Desktop Application Main Entry Point
# ---------------------------------------------------------------------------

def main(page: ft.Page):
    root_dir = profiles.storage_root(is_mobile=False)
    data_mgr = BudgetDataManager(base_dir=profiles.data_dir(root_dir))
    page._budget_root = root_dir
    page._budget_restart = lambda: main(page)
    page._budget_language = lambda: data_mgr.language

    # Desktop Window Configuration
    page.padding = 0
    page.spacing = 0
    try:
        if not getattr(page, "_budget_switched", False):  # switching user must not resize the window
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
        "section_tab": {"finance": 0, "todo": IDX_TODO, "food": IDX_FOOD},
        "active_tab": IDX_HOME,  # 0=Money, 3=Savings & wishlist, 4=Analytics, IDX_TODO=Planner, IDX_HOME=Today
        "tx_panel": "overview",  # the right side of Money: "overview", "form" (a purchase) or "bill"
        "xi_open": False,  # the extra income form over the list: opened when wanted
        "money_view": "ledger",  # or "bills": the list of recurring bills in place of the transactions
        "planner_day": False,  # the Planner's left column shows the chosen day, not the whole list
        "tx_left_width": 344.0,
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
        "tx_cur": "",
        "tx_date": date.today().isoformat(),
        "tx_cat": CATEGORIES[0],
        "tx_type": EXPENSE_TYPES[0],
        "tx_nec": "Essential",
        "tx_comment": "",
        "tx_project": "auto",  # "auto": the project that is switched on, else a project id or None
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
        "rec_months": {"only": False, "months": set()},
        "rec_comment": "",
        # To-do tab form
        "editing_todo_id": None,
        "todo_title": "",
        "todo_note": "",
        "todo_amount": "",
        "todo_due": "",
        "todo_start": "",
        "todo_notify_on": False,
        "todo_notify_date": "",
        "todo_notify_time": "",
        "todo_folder": "",
        "todo_new_folder": "",
        "todo_open_collapsed": False,
        "todo_done_collapsed": False,
        "due_sec_collapsed": False,
        "other_sec_collapsed": False,
        "filter_date": "",
        "tx_cal_month": None,
        "has_side": True,
        "cal_year": date.today().year,
        "cal_month": date.today().month,
        "cal_selected": date.today().isoformat(),
        "cal_adding": False,  # the calendar's right panel shows the add-task form instead of the day's tasks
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
        return tr_plain(data_mgr.language, key, **kwargs)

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

    def sc(px: float) -> float:
        """Scale spacing/dimension smoothly with ui_scale."""
        return round(px * data_mgr.ui_scale, 1)

    def fsc(px: float) -> float:
        """Scale font size smoothly with ui_scale."""
        return round(max(9.0, px * data_mgr.ui_scale), 1)

    def ic_sc(px: float) -> float:
        """Scale icon size subtly with ui_scale."""
        return round(max(14.0, px * 1.2 * (1.0 + (data_mgr.ui_scale - 1.0) * 0.6)), 1)

    win_titlebar_state: Dict[str, Any] = {"hwnd": None, "args": None, "thread_active": False}

    def sync_windows_titlebar(p: Dict[str, str], is_dark: bool, title_hint: str):
        if sys.platform != "win32" or getattr(page, "web", False):
            return
        caption_hex = p.get("bg", "")
        text_hex = p.get("text", "")
        border_base = p.get("border_strong", p.get("border", ""))
        primary_hex = p.get("primary", "")
        border_hex = blend_hex_colors(border_base, primary_hex, 0.42) if border_base and primary_hex else border_base
        win_titlebar_state["args"] = (is_dark, caption_hex, text_hex, border_hex, title_hint)

        hwnd = win_titlebar_state.get("hwnd")
        if hwnd and apply_win32_dwm_titlebar(hwnd, is_dark, caption_hex, text_hex, border_hex):
            return
        hwnd = find_flet_windows_hwnd(title_hint)
        if hwnd and apply_win32_dwm_titlebar(hwnd, is_dark, caption_hex, text_hex, border_hex):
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
                        h = find_flet_windows_hwnd(ltitle)
                        if h and apply_win32_dwm_titlebar(h, ld, lc, lt, lb):
                            win_titlebar_state["hwnd"] = h
                            return
                finally:
                    win_titlebar_state["thread_active"] = False

            threading.Thread(target=_retry_worker, daemon=True).start()

    style_popups(page, lambda: pal())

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
                    ft.ControlState.DEFAULT: with_alpha(tp["border_strong"], 0.42 if is_dark_mode else 0.48),
                    ft.ControlState.HOVERED: with_alpha(tp["primary"], 0.68),
                    ft.ControlState.DRAGGED: tp["primary"],
                },
                track_color="transparent",
                track_border_color="transparent",
                interactive=True,
            )

        def _popup_themes(tp: Dict[str, str]) -> Dict[str, Any]:
            themes = popup_themes(tp)
            style = ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8), visual_density=ft.VisualDensity.COMFORTABLE)
            themes["filled_button_theme"] = ft.FilledButtonTheme(style=style)
            themes["outlined_button_theme"] = ft.OutlinedButtonTheme(style=style)
            themes["text_button_theme"] = ft.TextButtonTheme(style=style)
            themes["visual_density"] = ft.VisualDensity.STANDARD
            return themes

        page.theme = ft.Theme(
            color_scheme_seed=light_pal["primary"],
            scaffold_bgcolor=light_pal["bg"],
            card_bgcolor=light_pal["surface"],
            text_theme=build_scaled_text_theme(data_mgr.ui_scale, light_pal["text"]),
            font_family=desktop_font,
            scrollbar_theme=_build_scrollbar_theme(light_pal, False),
            use_material3=True,
            **_popup_themes(light_pal),
        )
        page.dark_theme = ft.Theme(
            color_scheme_seed=dark_pal["primary"],
            scaffold_bgcolor=dark_pal["bg"],
            card_bgcolor=dark_pal["surface"],
            text_theme=build_scaled_text_theme(data_mgr.ui_scale, dark_pal["text"]),
            font_family=desktop_font,
            scrollbar_theme=_build_scrollbar_theme(dark_pal, True),
            use_material3=True,
            **_popup_themes(dark_pal),
        )
        page.bgcolor = p["bg"]
        page.title = t("app_title")
        sync_windows_titlebar(p, is_effective_dark(), page.title)

    # --- Inline Auto-Fading Toast Pill (in Top Header Bar) ---
    toast_text = ft.Text("", size=11, weight=ft.FontWeight.W_600)
    toast_undo = ft.TextButton(content=ft.Text("", size=11, weight=ft.FontWeight.BOLD), visible=False)
    toast_pill = ft.Container(
        content=ft.Row([toast_text, toast_undo], spacing=10, tight=True),
        border_radius=10,
        padding=ft.Padding.symmetric(horizontal=11, vertical=4),
        opacity=0.0,
        visible=False,
        animate_opacity=220,
    )

    def show_toast(message: str, kind: str = "ok", duration_sec: float = 3.0, on_undo: Optional[Callable[[], None]] = None):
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
        toast_undo.visible = on_undo is not None
        if on_undo is not None:
            duration_sec = 8.0

            def take_back(_e=None) -> None:
                toast_pill.visible = False
                on_undo()
                page.update()

            toast_undo.content = ft.Text(t("btn_undo"), size=fsc(11), weight=ft.FontWeight.BOLD, color=fg)
            toast_undo.on_click = take_back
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

    def delete_with_undo(do: Callable[[], Any], message: str, refresh: Callable[[], None], kind: str = "info",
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

    def show_alert(title: str, message: str):
        p = pal()
        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=p["surface"],
            title=heading(ft.Icons.INFO_OUTLINE_ROUNDED, ft.Text(title, size=fsc(15), weight=ft.FontWeight.BOLD, color=p["text"])),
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
        radius: int = 8,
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
            content=ft.Text(text, size=fsc(font_size), weight=ft.FontWeight.W_600, color=fg if fg == "#FFFFFF" else ink(fg)),
            bgcolor=bg,
            border=ft.Border.all(1, border_color) if border_color else None,
            border_radius=6,
            padding=ft.Padding.symmetric(horizontal=7, vertical=2),
            ink=on_click is not None,
            on_click=on_click,
            tooltip=tooltip,
        )

    def _input_border(p: Dict[str, str], disabled: bool = False) -> Dict[ft.ControlState, ft.OutlineInputBorder]:
        base_col = p["border"] if disabled else p["entry_border"]
        return {
            ft.ControlState.DEFAULT: ft.OutlineInputBorder(
                border_radius=6,
                side=ft.BorderSide(1, base_col),
            ),
            ft.ControlState.FOCUSED: ft.OutlineInputBorder(
                border_radius=6,
                side=ft.BorderSide(1.5, base_col if disabled else p["primary"]),
            ),
        }

    CONTROL_H = 40  # date pickers and inline buttons
    # Text fields and dropdowns: Flet insets their box by 4px top and bottom (so it looks CONTROL_H tall),
    # and always centres the dropdown arrow 24px from the top, hence the fixed, unscaled 48.
    FIELD_H = 48

    def is_narrow() -> bool:
        """True when the one-line filter, extra income and wishlist rows no longer fit (large UI size or small window)."""
        width = page.width if isinstance(page.width, (int, float)) and page.width > 0 else 1536
        return width < 1450 * data_mgr.ui_scale


    def wide_screen() -> bool:
        width = page.width if isinstance(page.width, (int, float)) and page.width > 0 else 1536
        return width >= 1500 * data_mgr.ui_scale  # room for category and project columns

    def side_panel_fits() -> bool:
        width = page.width if isinstance(page.width, (int, float)) and page.width > 0 else 1536
        return width >= 1250 * data_mgr.ui_scale

    def field_pad_v() -> float:
        """Vertical padding of a text field: what is left of its fixed height around one line of text, so
        a larger UI size cannot push the bottom of the text out of the box."""
        return max(1.0, min(10.0, (FIELD_H - 8 - 1.5 * fsc(12.5)) / 2))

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
            height=FIELD_H,
            content_padding=ft.Padding.symmetric(horizontal=10, vertical=field_pad_v()),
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
        tooltip: Optional[str] = None,
    ) -> ft.Dropdown:
        p = pal()
        arrow = ft.Icon(ft.Icons.ARROW_DROP_DOWN_ROUNDED, size=ic_sc(18), color=p["muted"])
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
            height=FIELD_H,
            content_padding=ft.Padding.symmetric(horizontal=10, vertical=sc(10)),
            trailing_icon=arrow,
            selected_trailing_icon=arrow,
            on_select=on_select,
            tooltip=tooltip,
        )

    # Splitter drags only move a thin guide line (page overlay, window coordinates). The panel size
    # is applied once on release, so the layout is not re-measured on every pointer move.
    drag_ghost = ft.Container(visible=False, left=0, top=0, width=3, height=3, border_radius=2)
    page.overlay.append(drag_ghost)

    def _ghost_place(x: float, y: float, w: float, h: float, visible: bool = True):
        drag_ghost.bgcolor = with_alpha(pal()["primary"], 0.55)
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
        idle_col = with_alpha(p["border_strong"], 0.62)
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

    def make_date_field(
        label: str = "",
        value: str = "",
        placeholder: str = "",
        allow_clear: bool = False,
        disabled: bool = False,
        on_change_cb: Optional[Callable[[str], None]] = None,
        width: Optional[float] = None,
        expand: Any = None,
        fs: Optional[Callable[[float], float]] = None,
    ):
        """Compact desktop date selector backed by native ft.DatePicker."""
        p = pal()
        fs = fs or fsc
        lang = data_mgr.language
        ph_text = placeholder or t("cal_pick_date")

        val_txt = ft.Text(
            "",
            size=fs(12),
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
        drop_icon = ft.Icon(ft.Icons.ARROW_DROP_DOWN_ROUNDED, size=ic_sc(16), color=icon_color(ft.Icons.ARROW_DROP_DOWN_ROUNDED, p["muted"]))

        box = ft.Container(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.CALENDAR_MONTH_ROUNDED, size=ic_sc(15), color=p["muted"] if disabled else p["primary_text"]),
                    val_txt,
                    clear_btn,
                    drop_icon,
                ],
                spacing=5,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=p["entry_bg"],
            border=ft.Border.all(1, p["entry_border"]),
            border_radius=6,
            height=sc(CONTROL_H),
            padding=ft.Padding(9, 0, 5, 0),
            ink=not disabled,
            opacity=0.6 if disabled else 1.0,
            tooltip=t("cal_tip_open"),
        )

        items_col: List[ft.Control] = []
        if label:
            items_col.append(ft.Text(label, size=fs(11), weight=ft.FontWeight.W_600, color=p["muted"]))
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
                    val_txt.value = format_loc_short_date(lang, dt, include_year=dt.year != date.today().year)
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
                lg = data_mgr.language
                page.show_dialog(day_picker(
                    page, parse_iso_date(self._value) or date.today(), label or t("cal_pick_date"), FULL_MONTHS.get(lg, FULL_MONTHS["en"]),
                    SHORT_WEEKDAYS.get(lg, SHORT_WEEKDAYS["en"]), pal(), t("cal_today"), t("cal_cancel"),
                    lambda picked: self.set_date(picked.isoformat(), update_ui=True, fire_cb=True)))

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
            border=ft.Border.all(1, with_alpha(p["success"] if is_paid else p["muted"], 0.4)),
            border_radius=6,
            padding=ft.Padding.symmetric(horizontal=8, vertical=4),
            ink=not disabled,
            opacity=0.6 if disabled else 1.0,
            tooltip=tip,
            on_click=None if disabled else on_click,
        )

    # --- Top-level Layout Slots (updated in place for crisp 60fps reactivity) ---
    food = Nutrition(data_mgr.base_dir)
    top_bar_slot = ft.Container()
    section_switch_slot = ft.Container()  # Finance | To-Do, inside the top bar
    view_banner_slot = ft.Container(visible=False)
    sidebar_content_col = ft.Column(spacing=0, tight=True)
    sidebar_container = ft.Container(content=sidebar_content_col, padding=ft.Padding(12, 4, 12, 2))
    tab_slots: List[ft.Container] = [
        ft.Container(visible=(i == IDX_HOME), padding=ft.Padding(12, 6, 12, 12))
        for i in range(IDX_HOME + 1)
    ]
    tab_versions: List[int] = [-1] * (IDX_HOME + 1)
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
        next_payday_str = nice_date(data_mgr.language, info["new_planned_next"])
        if info.get("same_day_initial"):
            body = t(
                "dlg_early_confirm_initial_same_day",
                new_range=new_range,
                next_payday=next_payday_str,
            )
        else:
            body = t(
                "dlg_early_confirm_msg",
                close_end=nice_date(data_mgr.language, info["close_end"]),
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
            body += t("dlg_early_confirm_moved", count=info["moved_count"], early_date=nice_date(data_mgr.language, early_date_str))

        p = pal()
        # "Did your salary stay the same?" (only when a salary is set)
        ask, read_salary = salary_check.question(p, t, cur, data_mgr.default_salary, fs=fsc) if salary_check.wanted(data_mgr) else (None, lambda: None)

        def _confirm(_e):
            try:
                salary_answer = read_salary()
            except ValueError:
                return  # the field says what is wrong
            page.pop_dialog()
            ok2, res2 = data_mgr.trigger_early_payday(early_date_str)
            if not ok2:
                show_alert(t("dlg_early_invalid_title"), str(res2))
                return
            salary_check.apply(data_mgr, salary_answer)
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
            title=heading(ft.Icons.PAYMENTS_OUTLINED, ft.Text(t("dlg_early_confirm_title"), size=fsc(15), weight=ft.FontWeight.BOLD, color=p["text"])),
            content=ft.Container(
                content=ft.Column([ft.Text(body, size=fsc(13), color=p["text"]), *([ask] if ask else [])], spacing=14, tight=True),
                width=440,
            ),
            actions=[
                ft.TextButton(content=ft.Text(t("cal_cancel"), size=fsc(12)), on_click=lambda _e: page.pop_dialog()),
                ft.FilledButton(
                    content=ft.Text(t("period_early_btn"), size=fsc(12), weight=ft.FontWeight.BOLD),
                    bgcolor=p["success"],
                    color=contrast_text_for_bg(p["success"]),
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
        if data_mgr.active_display_month not in months:
            months = [data_mgr.active_display_month, *months]

        def select_period(mk: str):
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

        money = current_section() == "finance"  # the period and Payday mean nothing to the to-do list

        def header_box(content: ft.Control, **kwargs) -> ft.Container:
            """The period picker and the payday button share one size."""
            return ft.Container(
                content=content,
                height=sc(CONTROL_H),
                border_radius=8,
                padding=ft.Padding.symmetric(horizontal=12),
                alignment=ft.Alignment.CENTER,
                **kwargs,
            )

        def period_item(mk: str) -> ft.PopupMenuItem:
            label = data_mgr.format_period(mk, compact=True)
            if mk == data_mgr.current_month:
                label = f"{label} {cur_suffix}"
            return ft.PopupMenuItem(
                content=ft.Text(label, size=fsc(12.5), color=p["text"], weight=ft.FontWeight.BOLD if mk == data_mgr.active_display_month else None),
                on_click=lambda _e, k=mk: select_period(k),
            )

        period_label = data_mgr.format_period(compact=True) + (t("mode_archive") if data_mgr.view_mode else "")
        period_dd = ft.PopupMenuButton(
            items=[period_item(mk) for mk in months],
            tooltip=t("tip_pick_period"),
            bgcolor=p["surface"],
            menu_position=ft.PopupMenuPosition.UNDER,
            padding=0,
            content=header_box(
                ft.Row(
                    [
                        ft.Icon(ft.Icons.INSERT_CHART_OUTLINED_ROUNDED, size=ic_sc(15), color=icon_color(ft.Icons.INSERT_CHART_OUTLINED_ROUNDED)),
                        ft.Text(period_label, size=fsc(13.5), weight=ft.FontWeight.BOLD, color=p["text"]),
                        ft.Icon(ft.Icons.ARROW_DROP_DOWN_ROUNDED, size=ic_sc(15), color=p["muted"]),
                    ],
                    spacing=6,
                    tight=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                border=ft.Border.all(1, p["border"]),
            ),
        )

        def ghost(icon: str, tooltip: str, on_click, disabled: bool = False, size: float = 17) -> ft.IconButton:
            return ft.IconButton(
                icon=icon,
                icon_size=ic_sc(size),
                icon_color=p["muted"],
                tooltip=tooltip,
                disabled=disabled,
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=6),
                on_click=on_click,
            )

        salary_today_btn = header_box(
            titled(
                ft.Icons.PAYMENTS_OUTLINED,
                ft.Text(t("btn_salary_today"), size=fsc(12), weight=ft.FontWeight.BOLD, color=contrast_text_for_bg(p["primary"])),
                ic_sc(15),
            ),
            bgcolor=p["primary"],
            ink=not data_mgr.view_mode,
            opacity=0.5 if data_mgr.view_mode else 1.0,
            tooltip=t("tip_salary_today"),
            on_click=None if data_mgr.view_mode else (lambda _e: trigger_early_payday_flow(date.today().isoformat())),
        )
        # titled() colours the icon by meaning; on the filled button it must match the label instead
        salary_today_btn.content.controls[0].color = contrast_text_for_bg(p["primary"])

        sync_btn = sync_ui.bar_button(
            page, p, t, color=p["muted"], size=ic_sc(17),
            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=6),
        )

        users_btn = users_ui.bar_button(page, p, t, color=p["muted"], size=ic_sc(17), font=fsc(12.5))
        bell_btn = inbox_ui.bell(page, data_mgr, t, p, reminder_actions, color=p["muted"], size=ic_sc(20))

        new_btn = header_box(
            ft.Text(f"+ {t('form_add_entry')}", size=fsc(12), weight=ft.FontWeight.BOLD, color=contrast_text_for_bg(p["primary"])),
            bgcolor=p["primary"], ink=True, tooltip="Ctrl+N",
            opacity=0.5 if data_mgr.entries_locked else 1.0,
            on_click=None if data_mgr.entries_locked else open_new_entry,
        )
        return ft.Container(
            height=sc(64),
            padding=ft.Padding(18, 8, 12, 0),
            content=ft.Row(
                [
                    ft.Row(
                        [ft.Text(screen_name(state["active_tab"]), size=fsc(21), weight=ft.FontWeight.BOLD, color=p["text"],
                                 max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), toast_pill],
                        spacing=14, expand=True, vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Row(
                        [
                            *([period_dd, salary_today_btn] if money else []),
                            *([new_btn] if state["active_tab"] in (0, IDX_HOME) else []),
                            bell_btn,
                            *([sync_btn] if sync_btn else []),
                            *([users_btn] if users_btn else []),
                            ghost(ft.Icons.FOLDER_OPEN_OUTLINED, t("btn_view_file"), on_view_file_click),
                            ghost(ft.Icons.FILE_DOWNLOAD_OUTLINED, t("btn_export_csv"), on_export_csv_click),
                            ghost(ft.Icons.SAVE_OUTLINED, t("tip_save_now"), do_manual_save, data_mgr.view_mode),
                        ],
                        spacing=6,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        tight=True,
                    ),
                ],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

    def on_past_locked():
        render_all()
        show_toast(past_edit_ui.locked_note(data_mgr, t), kind="info", duration_sec=5.0)

    def on_past_saved():
        render_all()
        show_toast(t("past_saved_toast"), kind="info", duration_sec=5.0)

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
        editing_now = past_edit_ui.editing(data_mgr)
        edit_btns = past_edit_ui.edit_buttons(
            page, data_mgr, t, p, fmt_money, on_changed=render_all, on_locked=on_past_locked, on_saved=on_past_saved, size=fsc(11.5))
        banner_fg = p["danger_text"] if editing_now else p["toast_warn_fg"]
        view_banner_slot.visible = True
        view_banner_slot.content = ft.Container(
            bgcolor=ft.Colors.with_opacity(0.16, p["danger"]) if editing_now else p["toast_warn_bg"],
            border=ft.Border.all(1, p["danger"] if editing_now else p["warning"]),
            border_radius=8,
            margin=ft.Margin(12, 6, 12, 2),
            padding=ft.Padding.symmetric(horizontal=14, vertical=7),
            content=ft.Row(
                [
                    ft.Text(
                        past_edit_ui.banner_text(data_mgr, t) or t(
                            "view_banner_full",
                            month=data_mgr.format_period(data_mgr.active_display_month, compact=True),
                            fname=fname,
                            current=data_mgr.format_period(data_mgr.current_month, compact=True),
                        ),
                        size=fsc(12),
                        weight=ft.FontWeight.W_600,
                        color=banner_fg,
                        expand=True,
                    ),
                    *edit_btns,
                    *([] if editing_now else [ft.FilledButton(
                        content=ft.Text(t("btn_back_current"), size=fsc(11.5), weight=ft.FontWeight.BOLD),
                        bgcolor=tone("#EA580C"),
                        color=contrast_text_for_bg(tone("#EA580C")),
                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                        on_click=return_to_current_month,
                    )]),
                ],
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

    # --- Left KPI Sidebar (8 cards, reordered with their arrows) ---

    def _push_sidebar():
        try:
            sidebar_container.update()
        except Exception:
            try:
                page.update()
            except Exception:
                pass

    def card_order() -> List[str]:
        order = list(data_mgr.sidebar_card_order)
        if order == list(DEFAULT_SIDEBAR_CARD_ORDER):  # never rearranged: lead with what matters day to day
            order = ["balance", "daily", "spent", "want", "salary", "savings", "burn", "resisted"]
        return order

    def move_kpi_card(card_key: str, delta: int):
        order = card_order()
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
        def _arrow(icon: str, tip: str, delta: int, enabled: bool) -> ft.Container:
            return ft.Container(
                content=ft.Icon(icon, size=ic_sc(19), color=with_alpha(p["muted"], 0.85 if enabled else 0.25)),
                width=sc(20),
                height=sc(22),
                alignment=ft.Alignment.CENTER,
                border_radius=6,
                ink=enabled,
                tooltip=tip,
                on_click=(lambda _e, k=card_key: move_kpi_card(k, delta)) if enabled else None,
            )

        kpi_icons = {
            "salary": ft.Icons.PAYMENTS_OUTLINED,
            "spent": ft.Icons.RECEIPT_LONG_OUTLINED,
            "balance": ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED,
            "savings": ft.Icons.SAVINGS_OUTLINED,
            "daily": ft.Icons.TODAY_OUTLINED,
            "burn": ft.Icons.DONUT_LARGE_OUTLINED,
            "want": ft.Icons.SHOPPING_BAG_OUTLINED,
            "resisted": ft.Icons.SHIELD_OUTLINED,
        }
        everything = bool(state.get("all_stats"))

        hdr_items: List[ft.Control] = [
            ft.Icon(kpi_icons.get(card_key, ft.Icons.CIRCLE_OUTLINED), size=ic_sc(13), color=icon_color(kpi_icons.get(card_key), p["muted"])),
            ft.Text(title.upper(), size=fsc(9.5), weight=ft.FontWeight.W_600, color=p["muted"], expand=True,
                    max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
        ]
        if badge_right is not None:
            hdr_items.append(badge_right)

        texts_in = [c for c in body_controls if isinstance(c, ft.Text) and c.value]
        bars = [c for c in body_controls if isinstance(c, ft.ProgressBar)]
        for bar in bars:
            bar.bar_height = 3
        if texts_in and texts_in[0].size == fsc(21):
            texts_in[0].size = fsc(16)  # the figure itself

        if everything:  # every figure with all its lines; the order is changed here
            hdr_items.append(ft.Row([
                _arrow(ft.Icons.KEYBOARD_ARROW_LEFT_ROUNDED, t("tip_move_card_up"), -1, idx > 0),
                _arrow(ft.Icons.KEYBOARD_ARROW_RIGHT_ROUNDED, t("tip_move_card_down"), 1, idx < total_cards - 1),
            ], spacing=0, tight=True))
            body: List[ft.Control] = [*texts_in, *bars]
            hint = None
        else:  # one line under the name: the figure and the most pressing note; the rest on hover
            line = texts_in[:2]
            for i, text in enumerate(line):
                text.max_lines, text.overflow = 1, ft.TextOverflow.ELLIPSIS
                if i:
                    text.expand = True
            body = [ft.Row(line, spacing=8, vertical_alignment=ft.CrossAxisAlignment.END), *bars]
            hint = "\n".join(str(c.value) for c in texts_in[1:]) or None

        return ft.Container(
            padding=ft.Padding(sc(10), sc(5), sc(8), sc(6)),
            border_radius=6,
            ink=on_card_click is not None,
            on_click=on_card_click,
            tooltip=hint,
            content=ft.Column(
                [ft.Row(hdr_items, spacing=5, vertical_alignment=ft.CrossAxisAlignment.CENTER), *body],
                spacing=2,
                tight=True,
            ),
        )

    def render_sidebar(summary: Optional[Dict[str, Any]] = None):
        p = pal()
        cur = data_mgr.currency
        s = summary if summary is not None else data_mgr.compute_summary()
        sav = s["savings_stats"]
        daily = s["daily_stats"]
        controls: List[ft.Control] = []

        order = card_order()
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
                        p["text"],
                        [
                            ft.Text(val_txt, size=fsc(21), weight=ft.FontWeight.W_600, color=p["text"]),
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
                        p["text"],
                        [
                            ft.Text(fmt_money(s["total_spent"]), size=fsc(21), weight=ft.FontWeight.W_600, color=p["text"]),
                            ft.Text(sub, size=fsc(10.5), color=p["muted"]),
                        ],
                    )
                )
            elif k == "balance":
                rem = s["remaining_salary"]
                bal_col = p["danger"] if rem < 0 else p["text"]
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
                            ft.Text(fmt_money(rem), size=fsc(21), weight=ft.FontWeight.W_600, color=bal_col),
                            ft.Text(sub, size=fsc(10.5), color=p["danger_text"] if rem < 0 else p["muted"]),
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
                        p["text"],
                        [
                            ft.Text(fmt_money(sav["total_balance"]), size=fsc(21), weight=ft.FontWeight.W_600, color=p["text"]),
                            ft.Text(sub, size=fsc(10.5), color=p["muted"]),
                        ],
                        on_card_click=lambda _e: switch_tab(3),
                    )
                )
            elif k == "daily":
                d_title, d_extra = t("kpi_daily_title"), []
                if s["effective_income"] <= 0 and not data_mgr.view_mode:
                    d_val = fmt_money(0.0)
                    d_sub = t("kpi_daily_sub_default")
                    d_col = p["text"]
                elif data_mgr.view_mode:
                    days_total = max(1, (data_mgr.period_end - data_mgr.period_start).days + 1)
                    avg_d = s["total_spent"] / days_total
                    d_val = fmt_money(avg_d)
                    d_sub = t("kpi_daily_sub_view", days=days_total)
                    d_col = p["text"]
                elif daily["remaining"] < 0:
                    d_val = fmt_money(0.0)
                    d_sub = t("kpi_daily_sub_over", cur=cur, over=f"{abs(daily['remaining']):,.2f}", days=daily["days_left"])
                    d_col = p["danger"]
                else:
                    d_val = fmt_money(daily["daily_budget"])
                    d_sub = t("kpi_daily_sub_ok", cur=cur, rem=f"{daily['remaining']:,.0f}", days=daily["days_left"])
                    if daily["held"] > 0:
                        d_sub += "\n" + t("buy_held_note", cur=cur, amount=f"{daily['held']:,.2f}")
                    d_col = p["text"]
                    view = daily_today_view(daily, cur, t)
                    if view:  # something was bought today: what is left of today leads, the daily amount follows
                        d_val, d_title = fmt_money(view["left"]), view["title"]
                        d_col = p["danger"] if view["over"] else p["text"]
                        d_extra = [ft.Text(view["note"], size=fsc(10.5), weight=ft.FontWeight.W_600, color=p["danger_text"])] if view["note"] else []
                        d_extra.append(ft.Text(view["small"], size=fsc(10.5), weight=ft.FontWeight.W_600, color=p["text"]))
                tally = days_over_note(daily, t)
                week = daily.get("week") if not data_mgr.view_mode and s["effective_income"] > 0 else None
                if week is not None:
                    line = dict(size=fsc(10.5), weight=ft.FontWeight.W_600)
                    if data_mgr.spend_mode == "weekly":  # the week leads, today follows
                        left, share = week["left"], daily.get("daily_start")
                        d_title, d_val = t("kpi_week_title"), fmt_money(max(0.0, left))
                        d_col = p["danger"] if left < 0 else p["text"]
                        small = (t("kpi_daily_of", cur=cur, left=f"{max(0.0, share - daily['spent_today']):,.2f}", of=f"{share:,.2f}")
                                 if share else t("kpi_daily_small", cur=cur, daily=f"{daily['daily_budget']:,.2f}"))
                        d_extra = [ft.Text(t("kpi_week_over", cur=cur, over=f"{-left:,.2f}"), color=p["danger_text"], **line)] if left < 0 else []
                        d_extra.append(ft.Text(small, color=p["text"], **line))
                        d_sub = ""
                        tally = weeks_over_note(daily, t)
                    else:
                        d_extra.append(ft.Text(t("kpi_week_of", cur=cur, left=f"{max(0.0, week['left']):,.2f}",
                                                 of=f"{week['budget']:,.2f}"), color=p["text"], **line))
                share = daily.get("daily_start") if not data_mgr.view_mode and s["effective_income"] > 0 else 0
                d_bar = [ft.ProgressBar(value=min(1.0, daily["spent_today"] / share), color=p["danger"] if daily["spent_today"] > share else p["primary"],
                                        bgcolor=p["progress_track"], border_radius=2)] if share else []
                d_tally = [ft.Text(tally[0], size=fsc(10.5), weight=ft.FontWeight.W_600,
                                   color=p["success_text"] if tally[1] else ink(OVER_DAYS_HUE))] if tally else []
                controls.append(
                    build_kpi_card_shell(
                        "daily",
                        idx,
                        total_cards,
                        d_title,
                        d_col,
                        [
                            ft.Text(d_val, size=fsc(21), weight=ft.FontWeight.W_600, color=d_col),
                            *d_extra,
                            ft.Text(d_sub, size=fsc(10.5), color=p["danger_text"] if d_col == p["danger"] and not d_extra else p["muted"]),
                            *d_tally,
                            *d_bar,
                        ],
                    )
                )
            elif k == "burn":
                pct = s["burn_raw_pct"]
                bar_col = p["danger"] if pct > 100 else (p["warning"] if pct >= 80 else p["primary"])
                if s["effective_income"] <= 0:
                    burn_txt = t("kpi_burn_nosalary", cur=cur, spent=f"{s['total_spent']:,.2f}") if s["total_spent"] > 0 else t("kpi_burn_default")
                elif data_mgr.view_mode:
                    burn_txt = t("kpi_burn_view", pct=f"{pct:.0f}", cur=cur, rem=f"{s['remaining_salary']:,.2f}")
                elif s["remaining_salary"] < 0:
                    burn_txt = t("kpi_burn_over", cur=cur, over=f"{abs(s['remaining_salary']):,.2f}", spent=f"{s['total_spent']:,.0f}", salary=f"{s['effective_income']:,.0f}")
                else:
                    burn_txt = t("kpi_burn_ok", days=daily["days_left"], cur=cur, spent=f"{s['total_spent']:,.0f}", salary=f"{s['effective_income']:,.0f}")
                controls.append(
                    build_kpi_card_shell(
                        "burn",
                        idx,
                        total_cards,
                        t("kpi_burn_title"),
                        bar_col,
                        [
                            ft.ProgressBar(value=s["burn_clamped"], color=bar_col, bgcolor=p["progress_track"], height=6, border_radius=3),
                            ft.Text(burn_txt, size=fsc(10.5), color=p["muted"]),
                        ],
                        badge_right=ft.Text(f"{pct:.0f}%", size=fsc(11), weight=ft.FontWeight.BOLD, color=ink(bar_col)),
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
                        w_col = p["text"]
                elif s["total_spent"] > 0:
                    share = (w_spent / s["total_spent"]) * 100.0
                    w_sub = t("kpi_want_sub_share", share=f"{share:.0f}")
                    w_col = p["text"]
                else:
                    w_sub = t("kpi_want_sub_default")
                    w_col = p["text"]
                controls.append(
                    build_kpi_card_shell(
                        "want",
                        idx,
                        total_cards,
                        t("kpi_want_title"),
                        w_col,
                        [
                            ft.Text(fmt_money(w_spent), size=fsc(21), weight=ft.FontWeight.W_600, color=w_col),
                            ft.Text(w_sub, size=fsc(10.5), color=p["danger_text"] if w_col == p["danger"] else p["muted"]),
                            *([ft.ProgressBar(value=min(1.0, w_spent / cap), color=p["danger"] if w_spent > cap else p["primary"],
                                              bgcolor=p["progress_track"], border_radius=2)] if cap > 0 else []),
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
                        p["text"],
                        [
                            ft.Text(fmt_money(s["total_resisted"]), size=fsc(21), weight=ft.FontWeight.W_600, color=p["text"]),
                            ft.Text(sub, size=fsc(10.5), color=p["muted"]),
                        ],
                        on_card_click=lambda _e: switch_tab(2),
                    )
                )

        everything = bool(state.get("all_stats"))
        shown = controls if everything else controls[:4]

        def segment(i: int, content: ft.Control) -> ft.Container:
            return ft.Container(content=content, expand=True,
                                border=ft.Border.only(left=ft.BorderSide(1, p["border"])) if i % 4 else None)

        rows = [
            ft.Row([segment(i, card) for i, card in enumerate(shown[start:start + 4])], spacing=4,
                   intrinsic_height=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH)
            for start in range(0, len(shown), 4)
        ]

        def toggle_all(_e) -> None:
            state["all_stats"] = not everything
            render_sidebar()
            _push_sidebar()

        more = ft.IconButton(
            icon=ft.Icons.EXPAND_LESS_ROUNDED if everything else ft.Icons.EXPAND_MORE_ROUNDED,
            icon_size=ic_sc(18), icon_color=p["muted"], tooltip=t("stats_fewer" if everything else "stats_all"),
            on_click=toggle_all,
        )
        sidebar_content_col.controls = [ft.Container(
            bgcolor=p["surface"], border=ft.Border.all(1, p["border"]), border_radius=8, padding=ft.Padding(2, 2, 2, 2),
            content=ft.Row([ft.Column(rows, spacing=6, tight=True, expand=True), more],
                           spacing=2, vertical_alignment=ft.CrossAxisAlignment.CENTER))]

    # --- The left menu: every screen one click away ---

    def current_section() -> str:
        if state["active_tab"] in FOOD_VIEWS:
            return "food"
        return "todo" if state["active_tab"] == IDX_TODO else "finance"

    def kpi_visible() -> bool:
        """The money boxes belong to Today, Money and Analytics (Savings has boxes of its own)."""
        return state["active_tab"] in (IDX_HOME, 0, 4)

    def screens() -> List[Tuple[str, List[Tuple[int, str, str]]]]:
        groups = [
            ("", [(IDX_HOME, ft.Icons.TODAY_ROUNDED, t("nav_today"))]),
            (t("todo_sec_finance"), [
                (0, ft.Icons.RECEIPT_LONG_OUTLINED, t("nav_money")),
                (3, ft.Icons.SAVINGS_OUTLINED, t("nav_savings")),
                (4, ft.Icons.INSERT_CHART_OUTLINED_ROUNDED, t("tab_analytics")),
            ]),
            (t("todo_sec_todo"), [(IDX_TODO, ft.Icons.CHECKLIST_ROUNDED, t("nav_planner"))]),
        ]
        if food.enabled:
            groups.append((t("food_section"), [
                (IDX_FOOD, ft.Icons.RESTAURANT_ROUNDED, t("nav_meals")),
                (IDX_FOOD_BODY, ft.Icons.MONITOR_WEIGHT_OUTLINED, t("nav_body")),
            ]))
        return groups

    def screen_name(idx: int) -> str:
        return next((label for _g, items in screens() for i, _icon, label in items if i == idx), "")

    def nav_row(icon: str, label: str, active: bool, on_click, badge: str = "", warn: bool = False) -> ft.Control:
        p = pal()
        parts: List[ft.Control] = [
            ft.Icon(icon, size=ic_sc(17), color=p["primary_text"] if active else p["muted"]),
            ft.Text(label, size=fsc(12.5), color=p["text"] if active else p["muted"], expand=True, max_lines=2,
                    weight=ft.FontWeight.BOLD if active else ft.FontWeight.W_500),
        ]
        if badge:
            parts.append(ft.Container(
                content=ft.Text(badge, size=fsc(10.5), weight=ft.FontWeight.BOLD,
                                color=contrast_text_for_bg(p["warning"]) if warn else p["muted"]),
                bgcolor=p["warning"] if warn else None, border_radius=9, padding=ft.Padding.symmetric(horizontal=6)))
        return ft.Container(
            content=ft.Row(parts, spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            bgcolor=with_alpha(p["primary"], 0.18) if active else None,
            border_radius=8, padding=ft.Padding(10, 7, 8, 7), ink=True, on_click=on_click,
        )

    def render_section_switch():
        """The whole menu: the current screen is marked and the counts are fresh."""
        p = pal()
        open_cnt = sum(1 for x in data_mgr.todo_tasks if not x.get("done"))
        counts = {IDX_TODO: str(open_cnt) if open_cnt else ""}
        items: List[ft.Control] = []
        for group, entries in screens():
            if group:
                items.append(ft.Container(
                    content=ft.Text(group.upper(), size=fsc(10), weight=ft.FontWeight.W_600, color=p["muted"]),
                    padding=ft.Padding(10, 10, 0, 2)))
            items += [nav_row(icon, label, state["active_tab"] == idx, lambda _e, i=idx: switch_tab(i), counts.get(idx, ""))
                      for idx, icon, label in entries]
        waiting = str(sum(owed(data_mgr).values()) or "")
        section_switch_slot.content = ft.Container(
            width=round(216 * (0.4 + 0.6 * data_mgr.ui_scale)),
            bgcolor=p["surface_alt"],
            border=ft.Border.only(right=ft.BorderSide(1, p["border"])),
            padding=ft.Padding(10, 12, 10, 10),
            content=ft.Column(
                [
                    ft.Container(
                        content=ft.Row([logo_mark(sc(32)), wordmark(p, sc(32) * 0.8)], spacing=8, tight=True,
                                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        padding=ft.Padding(4, 0, 0, 0)),
                    ft.Column(items, spacing=2, scroll=ft.ScrollMode.AUTO, expand=True,
                              horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                    ft.Divider(height=1, color=p["border"]),
                    nav_row(ft.Icons.FOLDER_SPECIAL_OUTLINED, t("proj_btn"), False,
                            lambda _e: open_project_list_dialog(), waiting, warn=True),
                    nav_row(ft.Icons.SETTINGS_OUTLINED, t("tip_settings"), False, lambda _e: open_settings_dialog()),
                ],
                spacing=4,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
        )

    def switch_tab(idx: int):
        idx = MERGED.get(idx, idx)
        old_idx = state["active_tab"]
        if idx == old_idx:
            return
        if food.week:  # leaving the Progress tab: its chart opens on the current week next time
            food.week = 0
            tab_versions[old_idx] = -1
        state["active_tab"] = idx
        state["section_tab"][current_section()] = idx
        save_place(data_mgr.base_dir, {"tab": idx, "section_tab": state["section_tab"]})
        tab_slots[old_idx].visible = False
        tab_slots[idx].visible = True
        if tab_slots[idx].content is None or tab_versions[idx] != state["data_version"]:
            tab_slots[idx].content = build_tab_by_index(idx)
            tab_versions[idx] = state["data_version"]
        render_section_switch()
        sidebar_container.visible = kpi_visible()
        top_bar_slot.content = build_top_bar()
        page.update()

    def switch_section(key: str) -> None:
        if key != current_section():
            switch_tab(state["section_tab"][key])  # back to the screen last used there

    def open_new_entry(_e=None) -> None:
        if data_mgr.entries_locked:
            return
        reset_tx_form()
        reset_rec_form()
        state["tx_panel"], state["money_view"] = "form", "ledger"
        if state["active_tab"] != 0:
            tab_versions[0] = -1
            switch_tab(0)
        else:
            render_active_tab(push=True)

    def close_entry_panel() -> None:
        reset_tx_form()
        reset_rec_form()
        state["tx_panel"] = "overview"
        render_active_tab(push=True)

    def open_new_bill(_e=None) -> None:
        if data_mgr.view_mode:
            return
        reset_tx_form()
        reset_rec_form()
        state["tx_panel"] = "bill"
        render_active_tab(push=True)

    def show_bills(on: bool) -> None:
        state["money_view"] = "bills" if on else "ledger"
        render_active_tab(push=True)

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
        state["tx_project"] = "auto"
        state["tx_cur"] = ""
        state["tx_picked"] = False

    def tx_project() -> Optional[int]:
        return data_mgr.default_project_id() if state["tx_project"] == "auto" else state["tx_project"]

    def load_entry_for_edit(item: Dict[str, Any]):
        if data_mgr.entries_locked:
            return
        reset_rec_form()
        state["editing_entry_id"] = item["id"]
        state["tx_panel"] = "form"
        state["tx_desc"] = str(item.get("description", ""))
        state["tx_price"] = f"{entry_amount(item):.2f}"
        state["tx_date"] = str(item.get("date", date.today().isoformat()))
        state["tx_cat"] = str(item.get("category", CATEGORIES[0]))
        state["tx_type"] = str(item.get("type", EXPENSE_TYPES[0]))
        state["tx_nec"] = str(item.get("necessity", "Essential"))
        state["tx_comment"] = str(item.get("comment", ""))
        state["tx_project"] = item.get("project")
        render_active_tab(push=True)

    def commit_entry_data(entry_data: Dict[str, Any], edit_id: Optional[int] = None):
        if edit_id is not None:
            data_mgr.update_entry(edit_id, entry_data)
            state["tx_panel"] = "overview"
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
        if data_mgr.view_mode:  # today's daily budget says nothing about an old period
            on_confirm()
            return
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
            title=heading(ft.Icons.WARNING_AMBER_ROUNDED, ft.Text(t("dlg_daily_over_title"), size=fsc(15), weight=ft.FontWeight.BOLD, color=p["warning_text"])),
            content=ft.Container(content=ft.Text(msg, size=fsc(13), color=p["text"]), width=440),
            actions=[
                ft.TextButton(content=ft.Text(t("cal_cancel"), size=fsc(12)), on_click=lambda _e: page.pop_dialog()),
                ft.FilledButton(
                    content=titled(ft.Icons.SHOPPING_CART_OUTLINED, ft.Text(t("mc_btn_buy"), size=fsc(12), weight=ft.FontWeight.BOLD), ic_sc(15)),
                    bgcolor=p["warning_btn"],
                    color=contrast_text_for_bg(p["warning_btn"]),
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
            ft.Row([make_pill(t("mc_badge"), p["badge_want_bg"], p["badge_want_fg"], font_size=10.5)]),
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
                    border_radius=8,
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
        details.append(
            ft.Container(
                bgcolor=p["surface_alt"],
                border=ft.Border.all(1, p["border"]),
                border_radius=8,
                padding=10,
                content=ft.Text(w_msg, size=fsc(12), color=p["text"] if w_col == p["muted"] else w_col),
            )
        )
        details.append(ft.Text(t("mc_question"), size=fsc(12.5), color=p["text"]))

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
            title=heading(ft.Icons.SELF_IMPROVEMENT_ROUNDED, ft.Text(t("mc_title"), size=fsc(15), weight=ft.FontWeight.BOLD, color=p["text"])),
            content=ft.Container(width=470, content=ft.Column(details, spacing=10, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)),
            actions=[
                ft.FilledButton(
                    content=ft.Text(t("mc_btn_resist"), size=fsc(11.5), weight=ft.FontWeight.BOLD),
                    bgcolor=p["success"],
                    color=contrast_text_for_bg(p["success"]),
                    on_click=_resist,
                ),
                ft.FilledButton(
                    content=titled(ft.Icons.HOURGLASS_EMPTY_ROUNDED, ft.Text(t("mc_btn_wait"), size=fsc(11.5), weight=ft.FontWeight.W_600), ic_sc(15)),
                    bgcolor=p["primary"],
                    color=contrast_text_for_bg(p["primary"]),
                    on_click=_wait_48h,
                ),
                ft.OutlinedButton(
                    content=titled(ft.Icons.SHOPPING_CART_OUTLINED, ft.Text(t("mc_btn_buy"), size=fsc(11.5), color=p["danger_text"]), ic_sc(15)),
                    on_click=_buy_anyway,
                ),
                ft.TextButton(content=ft.Text(t("mc_btn_cancel"), size=fsc(11.5)), on_click=lambda _e: page.pop_dialog()),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        page.show_dialog(dlg)

    def confirm_delete_entry(item: Dict[str, Any]):
        if data_mgr.entries_locked:
            return
        p = pal()
        desc = item.get("description", "")
        price = entry_amount(item)

        def _yes(_e):
            page.pop_dialog()
            if state["editing_entry_id"] == item["id"]:
                reset_tx_form()
            delete_with_undo(lambda: data_mgr.delete_entry(item["id"]), t("toast_entry_deleted", desc=desc), render_data_change)

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=p["surface"],
            title=heading(ft.Icons.DELETE_OUTLINE_ROUNDED, ft.Text(t("dlg_del_confirm_title"), size=fsc(15), weight=ft.FontWeight.BOLD, color=p["text"])),
            content=ft.Text(t("dlg_del_entry_msg", desc=desc, cur=data_mgr.currency, price=f"{price:,.2f}"), size=fsc(13), color=p["text"]),
            actions=[
                ft.TextButton(content=ft.Text(t("cal_cancel"), size=fsc(12)), on_click=lambda _e: page.pop_dialog()),
                ft.FilledButton(content=ft.Text("Delete", size=fsc(12)), bgcolor=p["danger"], color=contrast_text_for_bg(p["danger"]), on_click=_yes),
            ],
        )
        page.show_dialog(dlg)

    def scale_texts(node: Any) -> Any:
        """The shared-project blocks are written in plain sizes: bring their text to the app's UI size."""
        if isinstance(node, ft.Text):
            if node.size:
                node.size = fsc(node.size)
        else:
            for child in [*(getattr(node, "controls", None) or []), getattr(node, "content", None)]:
                if isinstance(child, ft.Control):
                    scale_texts(child)
        return node

    def open_project_list_dialog():
        p = pal()
        waiting = owed(data_mgr)
        listing = build_project_list(
            data_mgr, t, p, fmt_money,
            on_open=lambda pid: (page.pop_dialog(), open_project_view_dialog(pid)),
            on_close=lambda: page.pop_dialog(),
            fs=fsc,
            note_for=lambda project: t("trip_to_pay", n=waiting[project["share"]["trip"]])
            if project.get("share") and project["share"]["trip"] in waiting else "",
        )
        join = build_join(page, data_mgr, t, p, lambda pid: (page.pop_dialog(), render_data_change(), open_project_view_dialog(pid)))
        body = ft.Column([listing, join], spacing=10, scroll=ft.ScrollMode.ADAPTIVE, width=sc(460), height=sc(460),
                         horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        page.show_dialog(ft.AlertDialog(modal=False, bgcolor=p["surface"], content=body, content_padding=ft.Padding(18, 14, 18, 14)))

    def open_project_view_dialog(project_id: int):
        p = pal()

        def edit(item: Dict[str, Any]):
            page.pop_dialog()
            load_entry_for_edit(item)

        together = build_shared(page, data_mgr, t, p, project_id, show_toast, render_data_change, scale=scale_texts)
        body = build_project_view(
            page, data_mgr, t, p, project_id, fmt_money,
            on_edit=edit,
            on_changed=render_data_change,
            on_close=lambda: page.pop_dialog(),
            date_field=lambda label, value: make_date_field(label, value, allow_clear=True),
            lang=data_mgr.language,
            fs=fsc,
            below_title=together,
        )
        holder = ft.Column([ft.Container(body, padding=ft.Padding(0, 0, 14, 0))],  # clear of the scrollbar
                           scroll=ft.ScrollMode.ADAPTIVE, width=sc(520), height=sc(560), horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        page.show_dialog(ft.AlertDialog(modal=False, bgcolor=p["surface"], content=holder, content_padding=ft.Padding(18, 14, 18, 14)))

    def open_link_dialog(entry_id: int):
        link_dialog(
            page, data_mgr, entry_id, p=pal(), t=t, money=fmt_money, amount=entry_amount, size=fsc,
            when=lambda iso: format_loc_short_date(data_mgr.language, parse_iso_date(iso), include_year=False) if parse_iso_date(iso) else iso,
            on_changed=render_data_change,
        )

    def panel_switch(on: str) -> ft.Control:
        """Above the form on Money: a purchase, or a bill that repeats every month."""
        p = pal()

        def pick(kind: str, label: str) -> ft.Control:
            chosen = kind == on
            return ft.Container(
                expand=True, alignment=ft.Alignment.CENTER, height=sc(CONTROL_H), border_radius=8, ink=True,
                bgcolor=p["primary"] if chosen else p["surface_alt"],
                border=ft.Border.all(1, p["primary"] if chosen else p["border"]),
                content=ft.Text(label, size=fsc(12), weight=ft.FontWeight.W_600,
                                color=contrast_text_for_bg(p["primary"]) if chosen else p["text"]),
                on_click=None if chosen else (lambda _e: open_new_entry() if kind == "tx" else open_new_bill()),
            )

        return ft.Row([
            pick("tx", t("money_purchase")), pick("bill", t("money_bill")),
            ft.IconButton(icon=ft.Icons.CLOSE_ROUNDED, icon_size=ic_sc(16), icon_color=p["muted"], tooltip=t("cal_cancel"),
                          on_click=lambda _e: close_entry_panel()),
        ], spacing=6)

    def build_transactions_tab() -> ft.Control:
        p = pal()
        lang = data_mgr.language
        cur = data_mgr.currency
        vm = data_mgr.entries_locked  # purchases and extra income follow the unlock of an old period
        vm_all = data_mgr.view_mode  # everything else on this tab stays read-only
        is_edit = state["editing_entry_id"] is not None
        if vm_all and not is_edit:  # a new purchase in an old period starts inside that period
            for key in ("tx_date",):
                if not (data_mgr.period_start.isoformat() <= str(state[key]) <= data_mgr.period_end.isoformat()):
                    state[key] = data_mgr.default_entry_date()
        if vm_all and state["editing_extra_inc_id"] is None:
            if not (data_mgr.period_start.isoformat() <= str(state["xi_date"]) <= data_mgr.period_end.isoformat()):
                state["xi_date"] = data_mgr.default_entry_date()
        tx_cache: Dict[str, Any] = {
            "data_version": None,
            "entries": None,
            "search_text": None,
            "sorted_entries": {},
        }

        # --- LEFT COLUMN: Add/Edit Entry Form + Quick Presets ---
        hints: Dict[str, Tuple[str, str]] = {}

        def on_desc(e) -> None:
            state["tx_desc"] = e.control.value or ""
            if is_edit or state.get("tx_picked"):
                return
            if not hints:
                hints.update(data_mgr.history_hints())
            found = hints.get(state["tx_desc"].strip().casefold())  # a name used before brings its choices along
            if found and found[0] in CATEGORIES:
                state["tx_cat"], cat_dd.value = found[0], found[0]
                set_tx_nec(found[1])
                cat_dd.update()

        desc_tf = make_textfield(
            value=state["tx_desc"],
            hint_text=t("ph_desc"),
            disabled=vm,
            on_change=on_desc,
        )
        price_tf = make_textfield(
            value=state["tx_price"],
            hint_text=t("ph_price_plain"),
            disabled=vm,
            expand=2,
            on_change=lambda e: state.__setitem__("tx_price", e.control.value or ""),
        )
        date_h = make_date_field(
            value=state["tx_date"],
            disabled=vm,
            expand=3,
            on_change_cb=lambda v: state.__setitem__("tx_date", v or date.today().isoformat()),
        )
        if not is_edit:
            threading.Thread(target=lambda: data_mgr.prefetch_rates(), daemon=True).start()
        cur_dd = make_dropdown(
            options=[ft.DropdownOption(key=c, text=c) for c in fx.ENTRY_CURRENCIES],
            value=state["tx_cur"] if state["tx_cur"] in fx.ENTRY_CURRENCIES else fx.iso_code(cur),
            disabled=vm,
            width=sc(92),
            on_select=lambda e: state.__setitem__("tx_cur", e.control.value or fx.iso_code(cur)),
        )
        cat_dd = make_dropdown(
            options=[ft.DropdownOption(key=c, text=tr_category(lang, c)) for c in CATEGORIES],
            value=state["tx_cat"] if state["tx_cat"] in CATEGORIES else CATEGORIES[0],
            disabled=vm,
            expand=True,
            on_select=lambda e: state.update(tx_cat=e.control.value or CATEGORIES[0], tx_picked=True),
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
            border_radius=6,
            height=sc(CONTROL_H),
            expand=True,
            alignment=ft.Alignment.CENTER,
            ink=not vm,
        )
        want_txt = ft.Text(
            t("badge_want"),
            size=fsc(11.5),
            weight=ft.FontWeight.BOLD,
            color=contrast_text_for_bg(p["warning_btn"]) if state["tx_nec"] == "Unnecessary" else p["muted"],
            text_align=ft.TextAlign.CENTER,
        )
        want_btn = ft.Container(
            content=want_txt,
            bgcolor=p["warning_btn"] if state["tx_nec"] == "Unnecessary" else p["seg_unselected"],
            border_radius=6,
            height=sc(CONTROL_H),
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
            want_txt.color = contrast_text_for_bg(p["warning_btn"]) if not is_ess else p["muted"]
            if push:
                try:
                    nec_row.update()
                except Exception:
                    pass

        def pick_nec(val: str) -> None:
            state["tx_picked"] = True
            set_tx_nec(val)

        need_btn.on_click = None if vm else (lambda _e: pick_nec("Essential"))
        want_btn.on_click = None if vm else (lambda _e: pick_nec("Unnecessary"))

        async def on_submit_tx(_e=None):
            if vm:
                return
            desc = (state["tx_desc"] or "").strip()
            if not desc:
                show_alert(t("dlg_missing_desc_title"), t("dlg_missing_desc_entry"))
                return
            try:
                price = round(parse_amount(str(state["tx_price"]).replace(",", ".").strip()), 2)
                if price < 0:
                    raise ValueError
            except ValueError:
                show_alert(t("dlg_invalid_price_title"), t("dlg_invalid_price_nonneg"))
                return
            d_str = state["tx_date"] or date.today().isoformat()
            if not validate_iso_date(d_str):
                show_alert(t("dlg_invalid_date_title"), t("dlg_invalid_date_msg"))
                return
            foreign = state["tx_cur"] if state["editing_entry_id"] is None and state["tx_cur"] in fx.ENTRY_CURRENCIES and state["tx_cur"] != fx.iso_code(data_mgr.currency) else ""
            entry_data = {
                "description": desc,
                "price": price,
                "date": d_str,
                "category": state["tx_cat"],
                "type": state["tx_type"],
                "necessity": state["tx_nec"],
                "comment": (state["tx_comment"] or "").strip(),
                "project": tx_project(),
            }
            if foreign:
                converted = await convert_foreign(page, data_mgr, t, show_toast, price, foreign)
                if converted is None:
                    return
                entry_data.update(converted)
                price = converted["price"]
            edit_id = state["editing_entry_id"]
            if edit_id is None and entry_data["necessity"] == "Unnecessary" and data_mgr.mindful_check and price > 0 and not data_mgr.view_mode:
                open_mindful_pause_dialog(entry_data)
                return
            if any(e.get("id") == edit_id and e.get("part_of") for e in data_mgr.entries):
                commit_entry_data(entry_data, edit_id=edit_id)  # inside a bigger purchase: the balance does not move
                return
            run_daily_budget_check(
                desc,
                price,
                lambda: commit_entry_data(entry_data, edit_id=edit_id),
                exclude_entry_id=edit_id,
            )

        def on_wait_48h(_e=None):
            if vm_all:
                return
            desc = (state["tx_desc"] or "").strip()
            if not desc:
                show_alert(t("dlg_missing_desc_title"), t("dlg_missing_desc_wish"))
                return
            try:
                price = round(parse_amount(str(state["tx_price"]).replace(",", ".").strip()), 2)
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
            if vm_all:
                return
            desc = (state["tx_desc"] or "").strip()
            if not desc:
                show_alert(t("dlg_missing_desc_title"), t("dlg_missing_desc_preset"))
                return
            try:
                price = round(parse_amount(str(state["tx_price"] or "0").replace(",", ".").strip()), 2)
                if price < 0:
                    price = 0.0
            except ValueError:
                price = 0.0
            data_mgr.save_form_as_preset(desc, price, state["tx_cat"], state["tx_type"], state["tx_nec"])
            state["data_version"] += 1
            render_active_tab(push=True)
            show_toast(t("toast_preset_saved", desc=desc), kind="ok")

        def on_cancel_edit(_e=None):
            state["tx_panel"] = "overview"
            reset_tx_form()
            render_active_tab(push=True)
            show_toast(t("toast_edit_cancelled"), kind="info", duration_sec=1.8)

        desc_tf.on_submit = on_submit_tx
        price_tf.on_submit = on_submit_tx
        comment_tf.on_submit = on_submit_tx

        form_hdr_text = (
            t("form_edit_entry", desc=state["tx_desc"][:24]) if is_edit else t("form_add_entry")
        )
        preset_by_key = {str(pr.get("id")): pr for pr in data_mgr.presets}

        def _preset_text(pr: Dict[str, Any]) -> str:
            price = float(pr.get("price", 0.0) or 0.0)
            label = str(pr.get("label") or pr.get("description", ""))
            return f"{label}  ·  {fmt_money(price)}" if price > 0 else label

        preset_dd = make_dropdown(
            options=[ft.DropdownOption(key=k, text=_preset_text(pr)) for k, pr in preset_by_key.items()],
            label=t("hdr_quick_presets"),
            disabled=vm_all,
            expand=True,
            on_select=lambda e: apply_preset(preset_by_key[e.control.value]) if e.control.value in preset_by_key else None,
        )
        preset_row = ft.Row(
            [
                preset_dd,
                # the dropdown's box sits a little above the middle of the room it takes: lift the
                # button by the same amount so the two line up
                ft.Container(
                    padding=ft.Padding(0, 0, 0, sc(10)),
                    content=ft.IconButton(
                        icon=ft.Icons.SETTINGS_OUTLINED,
                        icon_size=ic_sc(18),
                        icon_color=p["muted"],
                        tooltip=t("btn_manage"),
                        disabled=vm_all,
                        on_click=lambda _e: open_preset_manager_dialog(),
                    ),
                ),
            ],
            spacing=4,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        async def scan_receipt(_e=None) -> None:
            if not receipt_scan.load_key(data_mgr.base_dir):
                state["settings_page"] = "general"
                open_settings_dialog()
                return
            chosen = await pick_images(page, many=False)
            if not chosen:
                return
            shrunk = shrink_photo(chosen[0])
            if shrunk is None:
                show_toast(t("todo_photo_bad"), kind="warn")
                return
            show_toast(t("scan_reading"), kind="info", duration_sec=60)
            try:
                found = await asyncio.to_thread(
                    receipt_scan.read_receipt, receipt_scan.load_key(data_mgr.base_dir), shrunk[0],
                    "image/png" if shrunk[1] == "png" else "image/jpeg", CATEGORIES, fx.ENTRY_CURRENCIES, date.today())
            except receipt_scan.ScanError as err:
                show_toast(receipt_scan_error(t, err), kind="warn", duration_sec=6)
                return
            state["tx_price"], state["tx_picked"] = f"{found['total']:.2f}", True
            for key, name in (("description", "tx_desc"), ("currency", "tx_cur"), ("category", "tx_cat"),
                              ("necessity", "tx_nec"), ("date", "tx_date")):
                if key in found:
                    state[name] = found[key]
            render_active_tab(push=True)  # nothing is saved until Add entry
            show_toast(t("scan_done"), kind="ok")

        scan_row = [] if is_edit else [ft.OutlinedButton(
            content=titled(ft.Icons.DOCUMENT_SCANNER_OUTLINED, ft.Text(t("scan_button"), size=fsc(11.5), color=p["text"]), ic_sc(15)),
            disabled=vm, height=sc(CONTROL_H), on_click=scan_receipt,
            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)))]

        form_controls: List[ft.Control] = [
            ft.Row([
                ft.Text(form_hdr_text, size=fsc(15), weight=ft.FontWeight.BOLD, color=p["primary_text"] if is_edit else p["text"], expand=True),
                ft.IconButton(icon=ft.Icons.CLOSE_ROUNDED, icon_size=ic_sc(17), icon_color=p["muted"], tooltip="Esc",
                              on_click=lambda _e: close_entry_panel()),
            ]),
            preset_row,
            ft.Divider(height=1, color=p["border"]),
            *scan_row,
            desc_tf,
            ft.Row([price_tf] if is_edit else [price_tf, cur_dd], spacing=8),
            date_h.control,
            ft.Row([cat_dd]),
            nec_row,
            comment_tf,
            build_project_chips(
                page, data_mgr, t, p, tx_project(), lambda pid: state.__setitem__("tx_project", pid),
                fs=fsc, disabled=vm,
            ),
            ft.Container(height=2),
            ft.FilledButton(
                content=ft.Text(t("btn_save_changes") if is_edit else t("btn_add_entry"), size=fsc(12.5), weight=ft.FontWeight.BOLD),
                bgcolor=p["success"] if is_edit else p["primary"],
                color=contrast_text_for_bg(p["success"] if is_edit else p["primary"]),
                disabled=vm,
                width=float("inf"),
                height=sc(CONTROL_H),
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=ft.Padding.symmetric(vertical=0)),
                on_click=on_submit_tx,
            ),
            ft.Row(
                [
                    ft.OutlinedButton(
                        content=titled(ft.Icons.HOURGLASS_EMPTY_ROUNDED, ft.Text(t("btn_wait_48h"), size=fsc(11), color=p["text"]), ic_sc(15)),
                        disabled=vm_all,
                        expand=True,
                        height=sc(CONTROL_H),
                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=ft.Padding.symmetric(horizontal=6, vertical=0)),
                        on_click=on_wait_48h,
                    ),
                    ft.OutlinedButton(
                        content=titled(ft.Icons.STAR_OUTLINE_ROUNDED, ft.Text(t("btn_save_preset"), size=fsc(11), color=p["text"]), ic_sc(15)),
                        disabled=vm_all,
                        expand=True,
                        height=sc(CONTROL_H),
                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=ft.Padding.symmetric(horizontal=6, vertical=0)),
                        on_click=on_save_as_preset,
                    ),
                ],
                spacing=6,
            ),
        ]
        if is_edit:
            form_controls.append(
                ft.TextButton(
                    content=ft.Text(t("btn_cancel_edit"), size=fsc(11.5), color=p["danger_text"]),
                    on_click=on_cancel_edit,
                )
            )

        form_card = make_card(
            padding=16,
            expand=True,
            border_color=p["primary"] if is_edit else p["border"],
            content=ft.Column(form_controls, horizontal_alignment=ft.CrossAxisAlignment.STRETCH, spacing=12, scroll=ft.ScrollMode.AUTO, expand=True),
        )

        # Fill the form from a preset (in place unless we are leaving edit mode)
        def apply_preset(pr: Dict[str, Any]):
            if vm_all:
                return
            was_edit = state["editing_entry_id"] is not None
            state["editing_entry_id"] = None
            state["tx_desc"] = str(pr.get("description", ""))
            pr_p = float(pr.get("price", 0.0) or 0.0)
            state["tx_price"] = f"{pr_p:.2f}" if pr_p > 0 else ""
            state["tx_cat"] = str(pr.get("category", CATEGORIES[0]))
            state["tx_type"] = EXPENSE_TYPES[0]
            state["tx_nec"] = str(pr.get("necessity", "Unnecessary"))
            if was_edit:
                render_active_tab(push=True)
            else:
                desc_tf.value = state["tx_desc"]
                price_tf.value = state["tx_price"]
                cat_dd.value = state["tx_cat"] if state["tx_cat"] in CATEGORIES else CATEGORIES[0]
                set_tx_nec(state["tx_nec"], push=False)
                try:
                    form_card.update()
                except Exception:
                    pass
            show_toast(t("toast_preset_loaded", desc=state["tx_desc"]), kind="info", duration_sec=2.0)

        # --- RIGHT COLUMN: Filter Bar + Extra Income Bar + Grouped List ---

        count_txt_ctrl = ft.Text("", size=fsc(11.5), weight=ft.FontWeight.W_600, color=p["muted"])
        tx_list_slot = ft.Container(expand=True)

        # Side panel beside the list: spending calendar or category summary
        side_card = make_card(padding=12, expand=True, content=ft.Column([]))

        def pick_day(iso: str):
            state["filter_date"] = "" if state["filter_date"] == iso else iso
            state["tx_visible_limit"] = TX_PAGE_SIZE
            rebuild_side(push=True)
            _rebuild_tx_list(push=True)

        def pick_view(view: str):
            data_mgr.set_tx_side_view(view)
            if view != "calendar" and state["filter_date"]:
                state["filter_date"] = ""
                _rebuild_tx_list(push=True)
            rebuild_side(push=True)

        def move_month(delta: int):
            year, month = state["tx_cal_month"]
            year, month0 = divmod(year * 12 + month - 1 + delta, 12)
            state["tx_cal_month"] = (year, month0 + 1)
            rebuild_side(push=True)

        def view_button(view: str, icon, label: str) -> ft.Control:
            active = data_mgr.tx_side_view == view
            return ft.Container(
                content=titled(icon, ft.Text(label, size=fsc(11.5), weight=ft.FontWeight.W_600, color=p["text"] if active else p["muted"]), ic_sc(15)),
                bgcolor=p["surface"] if active else "transparent",
                border=ft.Border.all(1, p["primary"] if active else "transparent"),
                border_radius=6,
                padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                ink=True,
                on_click=lambda _e: pick_view(view),
            )

        def calendar_view() -> List[ft.Control]:
            if state["tx_cal_month"] is None:
                anchor = min(max(date.today(), data_mgr.period_start), data_mgr.period_end)
                state["tx_cal_month"] = (anchor.year, anchor.month)
            year, month = state["tx_cal_month"]
            totals = data_mgr.spend_by_day()
            peak = max(totals.values(), default=0.0)
            over = data_mgr.calculate_daily_budget()["over_days"]

            def cell(day: int, weekend: bool = False) -> ft.Control:
                if not day:
                    return ft.Container(expand=True, height=sc(46))
                d = date(year, month, day)
                iso = d.isoformat()
                spent = totals.get(iso, 0.0)
                selected = state["filter_date"] == iso
                is_today = d == date.today()
                # Days of the shown period look like normal cells; days outside it are faded and flat.
                in_period = data_mgr.period_start <= d <= data_mgr.period_end
                heat = 0.08 + 0.3 * (spent / peak) if spent > 0 and peak > 0 else 0.0
                day_color = weekend_text(p) if weekend else p["text"]
                if is_today:
                    day_color = contrast_text_for_bg(p["primary"])
                elif not in_period:
                    day_color = p["muted"]
                # Today: the number sits in a filled pill (the clicked day gets a thick border instead).
                lines: List[ft.Control] = [
                    ft.Container(
                        content=ft.Text(str(day), size=fsc(13), weight=ft.FontWeight.BOLD, color=day_color),
                        bgcolor=p["primary"] if is_today else None,
                        border_radius=6,
                        padding=ft.Padding.symmetric(horizontal=6, vertical=0),
                    )
                ]
                if spent:
                    lines.append(ft.Text(fmt_money(spent, 0), size=fsc(11.5), weight=ft.FontWeight.W_600,
                                         color=ink(OVER_DAYS_HUE) if iso in over else p["text"], max_lines=1))
                base = weekend_fill(p, p["surface"]) if weekend else p["surface"]
                if in_period:
                    # tinted towards the main colour, with a coloured edge
                    fill, edge = blend_hex_colors(base, p["primary"], max(heat, 0.07)), with_alpha(p["primary"], 0.45)
                else:
                    # no fill, a faint edge only
                    fill, edge = "transparent", with_alpha(p["border"], 0.6)
                return ft.Container(
                    expand=True,
                    height=sc(46),
                    border_radius=6,
                    bgcolor=fill,
                    border=ft.Border.all(2 if selected or iso in over else 1,
                                         p["primary"] if selected else OVER_DAYS_HUE if iso in over else edge),
                    tooltip=t("cal_over_legend") if iso in over else t("todo_cal_today") if is_today else None,
                    opacity=1.0 if in_period or selected else 0.55,
                    ink=True,
                    on_click=lambda _e: pick_day(iso),
                    content=ft.Column(lines, spacing=0, horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER),
                )

            weekdays = SHORT_WEEKDAYS.get(lang, SHORT_WEEKDAYS["en"])
            out: List[ft.Control] = [
                ft.Row(
                    [
                        ft.IconButton(icon=ft.Icons.CHEVRON_LEFT_ROUNDED, icon_size=ic_sc(18), icon_color=p["muted"], on_click=lambda _e: move_month(-1)),
                        ft.Text(f"{FULL_MONTHS.get(lang, FULL_MONTHS['en'])[month - 1]} {year}", size=fsc(13), weight=ft.FontWeight.BOLD, color=p["text"], expand=True, text_align=ft.TextAlign.CENTER),
                        ft.IconButton(icon=ft.Icons.CHEVRON_RIGHT_ROUNDED, icon_size=ic_sc(18), icon_color=p["muted"], on_click=lambda _e: move_month(1)),
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Row([ft.Container(expand=True, content=ft.Text(d, size=fsc(12), weight=ft.FontWeight.BOLD, color=weekend_text(p) if i >= 5 else p["text"], text_align=ft.TextAlign.CENTER)) for i, d in enumerate(weekdays)], spacing=3),
            ]
            out += [ft.Row([cell(d, i >= 5) for i, d in enumerate(week)], spacing=3) for week in calendar.monthcalendar(year, month)]
            if over:
                out.append(ft.Text(t("cal_over_legend"), size=fsc(11.5), weight=ft.FontWeight.W_600, color=ink(OVER_DAYS_HUE)))
            if state["filter_date"]:
                day_total = totals.get(state["filter_date"], 0.0)
                out.append(ft.Text(f"{state['filter_date']}: {fmt_money(day_total)}", size=fsc(12), weight=ft.FontWeight.W_600, color=p["text"]))
            else:
                out.append(ft.Text(t("side_cal_hint"), size=fsc(11.5), color=p["text"]))
            return out

        def category_view() -> List[ft.Control]:
            totals = data_mgr.spend_by_category()
            whole = sum(v for _, v in totals)
            colours = {c: readable(v) for c, v in CATEGORY_COLORS.items()}
            out: List[ft.Control] = []
            if whole > 0:
                slices = [(cat, amount, colours.get(cat, tone("#64748B"))) for cat, amount in totals]
                donut = build_donut_chart(slices, fmt_money(whole, 0), t("chart_total_spent"), p, scale=data_mgr.ui_scale, size=200.0)
                out.append(ft.Row([donut], alignment=ft.MainAxisAlignment.CENTER))
            else:
                out.append(ft.Text(t("empty_trans_none"), size=fsc(12), color=p["muted"]))
            legend = build_category_legend(page, data_mgr, p, t, fmt_money, dict(totals), colours, CATEGORY_ICONS, render_all, size=fsc)
            # Kept narrow so names and amounts stay close on wide screens
            out.append(legend)
            return out

        def rebuild_side(push: bool = False):
            body = calendar_view() if data_mgr.tx_side_view == "calendar" else category_view()
            toggle = ft.Container(
                bgcolor=p["seg_bg"],
                border=ft.Border.all(1, p["border"]),
                border_radius=8,
                padding=3,
                content=ft.Row(
                    [
                        view_button("calendar", ft.Icons.CALENDAR_MONTH_OUTLINED, t("side_calendar")),
                        view_button("categories", ft.Icons.DONUT_LARGE_OUTLINED, t("side_categories")),
                    ],
                    spacing=2,
                    tight=True,
                ),
            )
            top: List[ft.Control] = [toggle, ft.Container(expand=True)]
            if data_mgr.tx_side_view == "calendar":
                picked = state["filter_date"]
                # a narrow side panel has no room for the word beside the two view buttons
                roomy = not isinstance(page.width, (int, float)) or page.width >= 1360 * data_mgr.ui_scale
                clear_icon = ft.Icon(ft.Icons.CLOSE_ROUNDED, size=ic_sc(14), color=p["danger_text"] if picked else p["muted"])
                top.append(
                    ft.OutlinedButton(
                        content=titled(ft.Icons.CLOSE_ROUNDED, ft.Text(t("side_clear"), size=fsc(11.5), color=p["danger_text"] if picked else p["muted"]), ic_sc(14)) if roomy else clear_icon,
                        tooltip=None if roomy else t("side_clear"),
                        disabled=not picked,
                        height=sc(CONTROL_H),
                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=ft.Padding.symmetric(horizontal=10, vertical=0)),
                        on_click=lambda _e: pick_day(state["filter_date"]),
                    )
                )
            side_card.content = ft.Column([ft.Row(top, vertical_alignment=ft.CrossAxisAlignment.CENTER), *body], spacing=7, scroll=ft.ScrollMode.AUTO, expand=True)
            if push:
                try:
                    side_card.update()
                except Exception:
                    pass

        row_no = [0]

        # Helper to render a single expense row
        def make_entry_row(item: Dict[str, Any], is_rec: bool = False) -> ft.Container:
            row_no[0] += 1
            is_paid = bool(item.get("paid", False)) if is_rec else False
            cat = item.get("category", "Other")
            cat_col = readable(CATEGORY_COLORS.get(cat, tone("#64748B")))
            is_want = item.get("necessity") == "Unnecessary"

            roomy = wide_screen()
            category_tag = tag(tr_category(lang, cat), cat_col, p, fsc(10))
            tags: List[ft.Control] = [] if roomy else [category_tag]
            if is_want:
                tags.append(tag(t("badge_want"), tone("#F59E0B"), p, fsc(10)))
            proj_chip = project_tag(data_mgr, item, p, fsc(10), on_click=lambda pid: open_project_view_dialog(pid))
            if proj_chip is not None and not roomy:
                tags.append(proj_chip)
            meta: List[str] = []
            cmt = (item.get("comment") or "").strip()
            if cmt:
                meta.append(cmt)
            fx_txt = fx.foreign_note(item)
            if fx_txt:
                meta.append(fx_txt)

            right_actions: List[ft.Control] = []
            # With the calendar beside the list a row is narrow: "Mark paid" goes under the amount and the
            # icon buttons sit closer, so names, dates and categories are not cut.
            tight = not roomy
            btn_w = sc(30) if tight else None
            btn_pad = 0 if tight else None
            paid_btn: Optional[ft.Control] = None
            if is_rec:
                def _toggle_p(_e, eid=item["id"]):
                    if vm_all:
                        return
                    upd = data_mgr.toggle_recurring_entry_paid(eid)
                    render_data_change()
                    if upd:
                        key = "toast_rec_paid" if upd.get("paid") else "toast_rec_unpaid"
                        show_toast(t(key, desc=upd.get("description", "")), kind="ok" if upd.get("paid") else "info")

                paid_btn = make_paid_toggle_btn(is_paid, on_click=_toggle_p, disabled=vm_all)
                if not tight:
                    right_actions.append(paid_btn)

            parent = data_mgr.linked_parent(item)
            children = data_mgr.linked_children(item)
            if parent is not None:
                tags.append(tag(t("link_tag_part", name=parent.get("description", "")), p["primary"], p, fsc(10)))
            elif children:
                tags.append(tag(t("link_tag_includes", total=fmt_money(sum(map(entry_amount, children)))), p["primary"], p, fsc(10)))

            amount_box = ft.Container(
                width=sc(96),
                alignment=ft.Alignment.CENTER_RIGHT,
                content=ft.Text(
                    fmt_money(entry_amount(item)),
                    size=fsc(13.5),
                    weight=ft.FontWeight.W_600,
                    color=p["muted"] if is_paid or parent is not None else p["text"],
                    style=ft.TextStyle(decoration=ft.TextDecoration.LINE_THROUGH) if parent is not None else None,
                ),
            )
            right_actions.extend([
                ft.Column([amount_box, paid_btn], spacing=3, tight=True, horizontal_alignment=ft.CrossAxisAlignment.END)
                if tight and paid_btn is not None else amount_box,
                ft.IconButton(
                    icon=ft.Icons.EDIT_OUTLINED,
                    icon_size=ic_sc(15),
                    width=btn_w,
                    padding=btn_pad,
                    icon_color=icon_color(ft.Icons.EDIT_OUTLINED),
                    disabled=vm,
                    on_click=lambda _e, it=item: load_entry_for_edit(it),
                ),
                *([] if is_rec else [ft.IconButton(
                    icon=ft.Icons.LINK_ROUNDED,
                    icon_size=ic_sc(15),
                    width=btn_w,
                    padding=btn_pad,
                    icon_color=p["primary"] if parent is not None or children else p["muted"],
                    tooltip=t("link_tip"),
                    disabled=vm_all,
                    on_click=lambda _e, eid=item["id"]: open_link_dialog(eid),
                )]),
                ft.IconButton(
                    icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
                    icon_size=ic_sc(15),
                    width=btn_w,
                    padding=btn_pad,
                    icon_color=icon_color(ft.Icons.DELETE_OUTLINE_ROUNDED),
                    disabled=vm,
                    on_click=lambda _e, it=item: confirm_delete_entry(it),
                ),
            ])

            status_col = p["success"] if is_paid else p["warning"]
            name = ft.Text(str(item.get("description", "")), size=fsc(12.5), weight=ft.FontWeight.W_600, color=p["text"],
                           max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
            under = tags + ([ft.Text("  ·  ".join(str(m) for m in meta), size=fsc(10.5), color=p["muted"])] if meta else [])
            cells: List[ft.Control] = [
                ft.Container(width=sc(62), content=ft.Text(nice_date(lang, item.get("date", "")), size=fsc(11), color=p["muted"])),
                ft.Column([name, *([ft.Row(under, spacing=5, run_spacing=3, wrap=True)] if under else [])],
                          spacing=2, expand=True),
            ]
            if roomy:
                cells += [ft.Row([category_tag], width=sc(130)),
                          ft.Row([proj_chip] if proj_chip is not None else [], width=sc(120))]
            cells.append(ft.Row(right_actions, spacing=0 if tight else 2, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER))
            return ft.Container(
                bgcolor=with_alpha(p["primary"], 0.16) if state["editing_entry_id"] == item["id"] else None,
                border=ft.Border.only(bottom=ft.BorderSide(1, p["border"]),
                                      left=ft.BorderSide(2, status_col if is_rec else ft.Colors.TRANSPARENT)),
                padding=ft.Padding(10, 5, 4, 5),
                ink=not vm,
                on_click=None if vm else (lambda _e, it=item: load_entry_for_edit(it)),
                content=ft.Row(cells, spacing=6 if tight else 10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            )

        def section_header(icon, title: str, meta: str, meta_col: str, collapsed: bool, on_toggle, tooltip: Optional[str] = None) -> ft.Control:
            """One header design for every collapsible list on the Transactions tab."""
            label = titled(icon, ft.Text(title, size=fsc(13.5), weight=ft.FontWeight.BOLD, color=p["text"], expand=True), ic_sc(15))
            label.expand = True
            return ft.Container(
                **section_header_look(icon, label, p),
                margin=ft.Margin(0, 6, 0, 0),
                padding=ft.Padding(12, 9, 8, 9),
                ink=True,
                on_click=on_toggle,
                tooltip=tooltip,
                content=ft.Row(
                    [label, ft.Text(meta, size=fsc(12.5), weight=ft.FontWeight.BOLD, color=p["text"]), toggle_mark(collapsed, p)],
                    spacing=8,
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
                            nice_date(lang, entry.get("date", "")),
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

            row_no[0] = 0
            filtered: List[Dict[str, Any]] = []
            for entry in ordered_entries:
                if state["filter_date"] and entry_day(entry) != state["filter_date"]:
                    continue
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
            is_filtered = bool(q or state["filter_date"] or state["filter_type"] != "All" or state["filter_necessity"] != "All" or state["filter_category"] != "All")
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
                    section_header(
                        ft.Icons.PAYMENTS_OUTLINED,
                        t("trans_sec_extra_income", count=len(data_mgr.extra_incomes)),
                        t("trans_sec_extra_income_meta", cur=cur, amount=f"{xi_total:,.2f}"),
                        p["success"],
                        xi_collapsed,
                        _toggle_xi,
                        t("tip_extra_inc_expand") if xi_collapsed else t("tip_extra_inc_minimize"),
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
                            delete_with_undo(lambda: data_mgr.delete_extra_income(item["id"]), t("toast_extra_inc_deleted"),
                                             render_data_change)
                            if state["editing_extra_inc_id"] == item["id"]:
                                state["editing_extra_inc_id"] = None

                        list_controls.append(
                            ft.Container(
                                bgcolor=p["surface"],
                                border=ft.Border.all(1, p["border"]),
                                border_radius=8,
                                padding=ft.Padding.symmetric(horizontal=12, vertical=7),
                                content=ft.Row(
                                    [
                                        make_pill(tr_income_tag(lang, xi.get("tag", "Side Income")), p["badge_day_bg"], p["badge_day_fg"]),
                                        ft.Text(nice_date(lang, xi.get("date", "")), size=fsc(11), color=p["muted"]),
                                        ft.Text(
                                            xi.get("comment", "") or tr_income_tag(lang, xi.get("tag", "Side Income")),
                                            size=fsc(12),
                                            color=p["text"],
                                            expand=True,
                                            max_lines=1,
                                            overflow=ft.TextOverflow.ELLIPSIS,
                                        ),
                                        ft.Text(f"+{fmt_money(float(xi['amount']))}", size=fsc(13), weight=ft.FontWeight.BOLD, color=p["success_text"]),
                                        ft.IconButton(icon=ft.Icons.EDIT_OUTLINED, icon_size=ic_sc(16), icon_color=icon_color(ft.Icons.EDIT_OUTLINED), disabled=vm, on_click=_edit_xi),
                                        ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_size=ic_sc(16), icon_color=icon_color(ft.Icons.DELETE_OUTLINE_ROUNDED), disabled=vm, on_click=_del_xi),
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
                    section_header(
                        ft.Icons.AUTORENEW_ROUNDED,
                        t("trans_sec_recurring", count=len(rec_entries)),
                        t("trans_sec_recurring_meta", paid=paid_cnt, total=len(rec_entries), cur=cur, amount=f"{rec_sum:,.2f}"),
                        p["success"] if paid_cnt == len(rec_entries) else p["muted"],
                        rec_collapsed,
                        _toggle_rec_sec,
                        t("tip_rec_expand") if rec_collapsed else t("tip_rec_minimize"),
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
                                    **folder_look(data_mgr.folder_color("rec", g_name), p),
                                    margin=ft.Margin(10, 2, 0, 0),
                                    padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                                    ink=True,
                                    on_click=_toggle_grp,
                                    tooltip=t("tip_rec_group_expand") if g_col else t("tip_rec_group_minimize"),
                                    content=ft.Row(
                                        [
                                            toggle_mark(g_col, p),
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
                    section_header(
                        ft.Icons.CALENDAR_MONTH_OUTLINED,
                        t("trans_sec_due", count=len(due_entries)),
                        t("trans_sec_due_meta", paid=due_paid, total=len(due_entries), cur=cur, amount=f"{due_sum:,.2f}"),
                        p["muted"],
                        due_collapsed,
                        _toggle_due_sec,
                        t("todo_tip_expand") if due_collapsed else t("todo_tip_minimize"),
                    )
                )
                if not due_collapsed:
                    for d_item in due_entries:
                        list_controls.append(make_entry_row(d_item, is_rec=True))

            # 3. Other Expenses Section (with pagination)
            if other_entries:
                other_collapsed = bool(state.get("other_sec_collapsed"))

                def _toggle_other_sec(_e):
                    state["other_sec_collapsed"] = not bool(state.get("other_sec_collapsed"))
                    _rebuild_tx_list(push=True)

                list_controls.append(
                    section_header(
                        ft.Icons.RECEIPT_LONG_OUTLINED,
                        t("trans_sec_other", count=len(other_entries)),
                        fmt_money(sum(float(e.get("price", 0.0)) for e in other_entries)),
                        p["muted"],
                        other_collapsed,
                        _toggle_other_sec,
                    )
                )
                limit = 0 if other_collapsed else int(state["tx_visible_limit"])
                previous_date = None
                for o_item in other_entries[:limit]:
                    if day_changes(previous_date, o_item.get("date", ""), state["sort_option"]):
                        list_controls.append(day_gap(p))
                    previous_date = o_item.get("date", "")
                    list_controls.append(make_entry_row(o_item, is_rec=False))
                rem_count = len(other_entries) - limit
                if rem_count > 0 and not other_collapsed:
                    list_controls.append(
                        ft.Container(
                            alignment=ft.Alignment.CENTER,
                            padding=ft.Padding(0, 6, 0, 4),
                            content=ft.OutlinedButton(
                                content=ft.Text(t("btn_show_more", remaining=rem_count), size=fsc(12), color=p["primary_text"]),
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

            tx_list_slot.content = ft.ListView(controls=list_controls, spacing=2, expand=True)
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
                padding=ft.Padding.symmetric(horizontal=9),
                height=sc(CONTROL_H - 8),
                alignment=ft.Alignment.CENTER,
                ink=True,
            )
            type_seg_items.append((key, t_box, t_txt))

        type_seg = ft.Container(
            bgcolor=p["seg_bg"],
            border=ft.Border.all(1, p["border"]),
            border_radius=6,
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
            state["filter_date"] = ""
            rebuild_side(push=True)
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

        narrow = state["narrow"] = is_narrow()
        if narrow:  # the dropdowns share the row; the entry count moves below them
            for dd in (nec_filter_dd, cat_filter_dd, sort_dd):
                dd.width, dd.expand = None, True
            filter_rows = [ft.Row([nec_filter_dd, cat_filter_dd, sort_dd, count_txt_ctrl], spacing=8,
                                  vertical_alignment=ft.CrossAxisAlignment.CENTER)]
        else:
            filter_rows = [
                ft.Row(
                    [nec_filter_dd, cat_filter_dd, sort_dd, ft.Container(expand=True), count_txt_ctrl],
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )
            ]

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
                                height=sc(CONTROL_H),
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=ft.Padding.symmetric(horizontal=10, vertical=0)),
                                on_click=reset_filters,
                            ),
                        ],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    *filter_rows,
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
                amt = round(parse_amount(str(state["xi_amount"]).replace(",", ".").strip()), 2)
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
                bgcolor=p["success"] if xi_edit else p["primary"],
                color=contrast_text_for_bg(p["success"] if xi_edit else p["primary"]),
                disabled=vm,
                height=sc(CONTROL_H),
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=ft.Padding.symmetric(horizontal=12, vertical=0)),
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

        xi_title = titled(ft.Icons.PAYMENTS_OUTLINED, ft.Text(t("extra_inc_bar_title"), size=fsc(11.5), weight=ft.FontWeight.BOLD, color=p["success_text"]), ic_sc(15))

        def _xi_row(items: List[ft.Control]) -> ft.Row:
            return ft.Row(items, spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        if narrow:
            xi_amt_tf.width, xi_amt_tf.expand = None, True
            xi_tag_dd.width, xi_tag_dd.expand = None, True
            xi_content: ft.Control = ft.Column(
                [xi_title, _xi_row([xi_amt_tf, xi_tag_dd, xi_date_h.control]), _xi_row([xi_cmt_tf, *xi_btns])],
                spacing=7,
                tight=True,
            )
        else:
            xi_content = _xi_row([xi_title, xi_amt_tf, xi_tag_dd, xi_date_h.control, xi_cmt_tf, *xi_btns])

        extra_inc_bar = make_card(
            padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            bgcolor=p["surface_alt"],
            border_color=p["success"] if xi_edit else p["border"],
            content=xi_content,
        )

        # Populate initial grouped transactions list
        if state.get("tx_cal_period") != data_mgr.period_start:  # another period is on screen
            state["tx_cal_period"] = data_mgr.period_start
            state["tx_cal_month"], state["filter_date"] = None, ""
        if state["filter_date"] and (data_mgr.tx_side_view != "calendar" or not side_panel_fits()):
            state["filter_date"] = ""  # never filter by a day the user cannot see
        _rebuild_tx_list(push=False)

        bills_view = state["money_view"] == "bills"
        bill_form = state["editing_rec_id"] is not None or (state["tx_panel"] == "bill" and not is_edit)
        if bills_view or bill_form:
            build_recurring_tab()  # rec_live now holds its form and its list
        if bills_view:
            tx_list_card = make_card(padding=13, expand=True, content=rec_live["right"])
        else:
            tx_list_card = make_card(padding=10, expand=True, content=tx_list_slot)

        def panel_button(name: str, icon, label: str) -> ft.Control:
            hidden = name in data_mgr.hidden_panels

            def _toggle(_e):
                data_mgr.toggle_panel(name)
                render_active_tab(push=True)

            return ft.Container(
                content=ft.Row(
                    [titled(icon, ft.Text(label, size=fsc(11.5), weight=ft.FontWeight.W_600, color=p["text"]), ic_sc(15)), toggle_mark(hidden, p, ic_sc(13))],
                    spacing=8,
                    tight=True,
                ),
                bgcolor=p["surface"],
                border=ft.Border.all(1, p["border"]),
                border_radius=8,
                padding=ft.Padding(10, 5, 6, 5),
                ink=True,
                on_click=_toggle,
            )

        def income_button() -> ft.Control:
            opened = state["xi_open"] or xi_edit

            def _toggle(_e):
                state["xi_open"] = not state["xi_open"]
                render_active_tab(push=True)

            return ft.Container(
                content=ft.Row(
                    [titled(ft.Icons.PAYMENTS_OUTLINED, ft.Text(t("extra_inc_bar_title"), size=fsc(11.5), weight=ft.FontWeight.W_600, color=p["text"]), ic_sc(15)),
                     toggle_mark(not opened, p, ic_sc(13))], spacing=8, tight=True),
                bgcolor=p["surface"], border=ft.Border.all(1, p["border"]), border_radius=8,
                padding=ft.Padding(10, 5, 6, 5), ink=True, on_click=_toggle)

        panel_bar = ft.Row(
            [
                panel_button("search", ft.Icons.SEARCH_ROUNDED, t("panel_search")),
                income_button(),
                ft.Container(expand=True),
                ft.OutlinedButton(
                    content=titled(ft.Icons.RECEIPT_LONG_OUTLINED if bills_view else ft.Icons.AUTORENEW_ROUNDED,
                                   ft.Text(t("money_show_tx") if bills_view else t("money_all_bills"), size=fsc(11.5), color=p["text"]), ic_sc(15)),
                    on_click=lambda _e: show_bills(state["money_view"] != "bills"),
                ),
                ft.OutlinedButton(
                    content=titled(ft.Icons.ADD_ROUNDED, ft.Text(t("money_add_bill"), size=fsc(11.5), color=p["text"]), ic_sc(15)),
                    disabled=vm, on_click=open_new_bill,
                ),
            ],
            spacing=8,
        )
        filter_card.visible = "search" not in data_mgr.hidden_panels and not bills_view
        extra_inc_bar.visible = (state["xi_open"] or xi_edit) and not bills_view
        state["has_side"] = side_panel_fits()
        state["wide"] = wide_screen()
        if narrow:  # the buttons wrap onto a second line rather than run under the right panel
            panel_bar.controls = [c for c in panel_bar.controls if not (isinstance(c, ft.Container) and c.content is None)]
            panel_bar.wrap, panel_bar.run_spacing = True, 8
        list_column = ft.Column([panel_bar, filter_card, extra_inc_bar, tx_list_card], spacing=8, expand=True,
                                horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        if bill_form:
            bill_box = rec_live["left"]
            bill_box.width, bill_box.expand = None, True
            parts: List[ft.Control] = [panel_switch("bill"), bill_box]
        elif is_edit:
            parts = [form_card]
        elif state.get("tx_panel") == "form":
            desc_tf.autofocus = True
            parts = [panel_switch("tx"), form_card]
        elif state["has_side"]:
            rebuild_side(push=False)
            parts = [side_card]
        else:  # no room for the calendar beside the list: the list has the whole width
            parts = []
        room = page.width if isinstance(page.width, (int, float)) and page.width > 0 else 1536
        right_panel = ft.Container(width=min(sc(350), max(300, room * 0.34)), content=ft.Column(parts, spacing=8, expand=True,
                                                                  horizontal_alignment=ft.CrossAxisAlignment.STRETCH))
        return ft.Row([list_column, *([right_panel] if parts else [])], spacing=12, expand=True,
                      vertical_alignment=ft.CrossAxisAlignment.STRETCH)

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
        state["rec_months"] = {"only": False, "months": set()}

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
            gone_too = bool(rem_chk.value) if in_month else False
            delete_with_undo(lambda: data_mgr.delete_recurring_bill(bid, remove_from_month=gone_too),
                             t("toast_rec_deleted", desc=desc), render_data_change)

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=p["surface"],
            title=heading(ft.Icons.DELETE_OUTLINE_ROUNDED, ft.Text(t("dlg_del_rec_title"), size=fsc(15), weight=ft.FontWeight.BOLD, color=p["text"])),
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
                ft.FilledButton(content=ft.Text("Delete", size=fsc(12)), bgcolor=p["danger"], color=contrast_text_for_bg(p["danger"]), on_click=_do_del),
            ],
        )
        page.show_dialog(dlg)

    # The Recurring tab's form, header and bills list on screen. After an edit they are refilled in place:
    # rebuilding the tab would start the list at the top again.
    rec_live: Dict[str, Any] = {}
    cal_live: Dict[str, Any] = {}
    impulse_live: Dict[str, Any] = {}
    savings_live: Dict[str, Any] = {}
    drawn: Dict[int, str] = {}  # tab -> "bills" when it last showed the list of bills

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
            ft.DropdownOption(key=g, text=g) for g in data_mgr.recurring_groups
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
                price = round(parse_amount(str(state["rec_price"]).replace(",", ".").strip()), 2)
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

            choice = state["rec_months"]
            if choice["only"] and not choice["months"]:
                show_alert(t("rec_only_months"), t("rec_months_none"))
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
                "months": sorted(choice["months"]) if choice["only"] else [],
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
                color=p["primary_text"] if is_edit else p["text"],
            ),
            ft.Text(t("rec_form_subtitle"), size=fsc(11), color=p["muted"]),
            rec_desc_tf,
            ft.Row([rec_price_tf, rec_cat_dd], spacing=8),
            ft.Row([rec_nec_dd, rec_grp_dd], spacing=8),
            rec_new_grp_tf,
            ft.Row([rec_start_h.control, rec_end_h.control], spacing=8),
            months_picker(state["rec_months"], SHORT_MONTHS.get(lang, SHORT_MONTHS["en"]), t("rec_only_months"), p, fsc(11.5), disabled=vm),
            rec_cmt_tf,
            ft.FilledButton(
                content=ft.Text(t("btn_save_rec") if is_edit else t("btn_add_rec"), size=fsc(12.5), weight=ft.FontWeight.BOLD),
                bgcolor=p["success"] if is_edit else p["primary"],
                color=contrast_text_for_bg(p["success"] if is_edit else p["primary"]),
                disabled=vm,
                width=float("inf"),
                height=sc(CONTROL_H),
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=ft.Padding.symmetric(vertical=0)),
                on_click=on_submit_rec,
            ),
            ft.OutlinedButton(
                content=ft.Text(t("btn_sync_rec"), size=fsc(11.5), color=p["primary_text"]),
                disabled=vm,
                width=float("inf"),
                height=sc(CONTROL_H),
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=ft.Padding.symmetric(vertical=0)),
                on_click=on_sync_rec,
            ),
        ]
        if is_edit:
            form_items.append(
                ft.TextButton(
                    content=ft.Text(t("btn_cancel_edit"), size=fsc(11.5), color=p["danger_text"]),
                    on_click=lambda _e: (reset_rec_form(), refresh_rec_view(), show_toast(t("toast_rec_edit_cancelled"), kind="info")),
                )
            )

        left_col = ft.Container(
            width=sc(360),
            content=make_card(
                padding=14,
                border_color=p["primary"] if is_edit else p["border"],
                content=ft.Column(form_items, horizontal_alignment=ft.CrossAxisAlignment.STRETCH, spacing=8, scroll=ft.ScrollMode.AUTO),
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
                    content=titled(ft.Icons.AUTORENEW_ROUNDED, ft.Text(t("rec_empty"), size=fsc(13), color=p["muted"], text_align=ft.TextAlign.CENTER), ic_sc(15)),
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
                            **folder_look(data_mgr.folder_color("rec", g_name), p),
                            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                            content=ft.Row(
                                [
                                    ft.Text(g_lbl, size=fsc(12), weight=ft.FontWeight.BOLD, color=p["text"], expand=True),
                                    ft.Text(f"{fmt_money(g_sum)}{t('per_month_suffix')}", size=fsc(11.5), weight=ft.FontWeight.W_600, color=p["primary_text"]),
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
                        paid_now=data_mgr.bill_entry_paid(b["id"]),
                    )
                    st_txt = strip_emoji(st_txt)
                    st_bg = p["badge_day_bg"] if st_kind == "active" else (p["badge_want_bg"] if st_kind == "upcoming" else p["badge_need_bg"])
                    st_fg = p["badge_day_fg"] if st_kind == "active" else (p["badge_want_fg"] if st_kind == "upcoming" else p["badge_need_fg"])
                    cat = b.get("category", "Other")
                    cat_col = readable(CATEGORY_COLORS.get(cat, tone("#64748B")))
                    end_lbl = nice_date(lang, b["end_date"]) if b.get("end_date") else t("rec_ongoing_word")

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
                        picked = set(item.get("months") or [])
                        state["rec_months"] = {"only": bool(picked), "months": picked}
                        reset_tx_form()
                        state["tx_panel"] = "bill"
                        refresh_rec_view()

                    rec_rows.append(
                        ft.Container(
                            bgcolor=p["surface"],
                            border=ft.Border.all(1, p["border"]),
                            border_radius=8,
                            padding=ft.Padding(12, 9, 8, 9),
                            content=ft.Row(
                                [
                                    ft.Container(
                                        width=sc(34),
                                        height=sc(34),
                                        border_radius=6,
                                        bgcolor=p["surface_alt"],
                                        alignment=ft.Alignment.CENTER,
                                        content=ft.Icon(CATEGORY_ICONS.get(cat, ft.Icons.REPEAT_ROUNDED), size=ic_sc(18), color=cat_col),
                                    ),
                                    ft.Column(
                                        [
                                            ft.Row(
                                                [
                                                    ft.Text(str(b.get("description", "")), size=fsc(13), weight=ft.FontWeight.BOLD, color=p["text"]),
                                                    make_pill(st_txt, st_bg, st_fg, font_size=10),
                                                    make_pill(tr_category(lang, cat), p["surface_alt"], p["muted"], font_size=10),
                                                ],
                                                spacing=6,
                                                wrap=True,
                                            ),
                                            ft.Text(
                                                f"{nice_date(lang, b.get('start_date', ''))} → {end_lbl}" + (f"  ·  {b.get('comment')}" if b.get("comment") else ""),
                                                size=fsc(11),
                                                color=p["muted"],
                                            ),
                                        ],
                                        spacing=3,
                                        expand=True,
                                    ),
                                    ft.Text(f"{fmt_money(float(b.get('price', 0.0)))}{t('per_month_suffix')}", size=fsc(13.5), weight=ft.FontWeight.BOLD, color=p["rec_accent"]),
                                    ft.IconButton(icon=ft.Icons.EDIT_OUTLINED, icon_size=ic_sc(16), icon_color=icon_color(ft.Icons.EDIT_OUTLINED), disabled=vm, on_click=_edit_bill),
                                    ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_size=ic_sc(16), icon_color=icon_color(ft.Icons.DELETE_OUTLINE_ROUNDED), disabled=vm, on_click=lambda _e, item=b: confirm_delete_recurring(item)),
                                ],
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                        )
                    )

        rec_list = ft.Column(controls=rec_rows, spacing=7, expand=True, scroll=ft.ScrollMode.AUTO,
                             horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        rec_right = ft.Column(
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
                                content=titled(ft.Icons.FOLDER_OUTLINED, ft.Text(t("btn_manage_rec_groups"), size=fsc(11.5), color=p["text"]), ic_sc(15)),
                                disabled=vm,
                                height=sc(CONTROL_H),
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=ft.Padding.symmetric(horizontal=10, vertical=0)),
                                on_click=lambda _e: open_recurring_groups_dialog(),
                            ),
                        ],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Divider(height=1, color=p["border"]),
                    rec_list,
                ],
                spacing=9,
                expand=True,
            )
        right_card = make_card(padding=13, expand=True, content=rec_right)
        rec_live.update(left=left_col, right=rec_right, list=rec_list)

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
                v = round(parse_amount(raw), 2)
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
                    titled(ft.Icons.FLAG_OUTLINED, ft.Text(t("cap_header"), size=fsc(13), weight=ft.FontWeight.BOLD, color=p["text"]), ic_sc(15)),
                    ft.Row(
                        [
                            cap_tf,
                            ft.FilledButton(
                                content=ft.Text(t("btn_set_cap"), size=fsc(11.5), weight=ft.FontWeight.BOLD),
                                bgcolor=p["primary"],
                                color=contrast_text_for_bg(p["primary"]),
                                disabled=vm,
                                height=sc(CONTROL_H),
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=ft.Padding.symmetric(horizontal=12, vertical=0)),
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
            expand=True,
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
                pr_v = round(parse_amount(str(state["wish_price"]).replace(",", ".").strip()), 2)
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
            titled(ft.Icons.HOURGLASS_EMPTY_ROUNDED, ft.Text(t("wish_add_header"), size=fsc(13), weight=ft.FontWeight.BOLD, color=p["text"]), ic_sc(15)),
        ]
        if wp_chips:
            adder_controls.append(ft.Row(wp_chips, spacing=5, run_spacing=5, wrap=True))
        adder_controls.extend([
            w_desc_tf,
            ft.Row([w_price_tf, w_cat_dd], spacing=8),
            ft.Row([w_cd_dd]),
            ft.FilledButton(
                content=titled(ft.Icons.HOURGLASS_EMPTY_ROUNDED, ft.Text(t("btn_put_wishlist"), size=fsc(12), weight=ft.FontWeight.BOLD), ic_sc(15)),
                bgcolor=p["primary"],
                color=contrast_text_for_bg(p["primary"]),
                disabled=vm,
                width=float("inf"),
                height=sc(CONTROL_H),
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=ft.Padding.symmetric(vertical=0)),
                on_click=on_put_wishlist,
            ),
            ft.FilledButton(
                content=ft.Text(t("btn_resist_now"), size=fsc(12), weight=ft.FontWeight.BOLD),
                bgcolor=p["success"],
                color=contrast_text_for_bg(p["success"]),
                disabled=vm,
                width=float("inf"),
                height=sc(CONTROL_H),
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=ft.Padding.symmetric(vertical=0)),
                on_click=on_resist_now,
            ),
        ])

        adder_card = make_card(padding=13, expand=True, content=ft.Column(adder_controls, horizontal_alignment=ft.CrossAxisAlignment.STRETCH, spacing=8, scroll=ft.ScrollMode.AUTO))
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
                cd_txt = strip_emoji(cd_txt)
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
                            title=heading(ft.Icons.HOURGLASS_EMPTY_ROUNDED, ft.Text(t("dlg_cooldown_not_done_title"), size=fsc(15), weight=ft.FontWeight.BOLD, color=p["warning_text"])),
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
                                    content=titled(ft.Icons.SHOPPING_CART_OUTLINED, ft.Text(t("btn_wish_buy"), size=fsc(12)), ic_sc(15)),
                                    bgcolor=p["warning_btn"],
                                    color=contrast_text_for_bg(p["warning_btn"]),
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
                    delete_with_undo(lambda: data_mgr.delete_wishlist_item(wid), t("toast_removed"), render_data_change)

                narrow = state["narrow"] = is_narrow()
                w_info = ft.Column(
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
                    expand=not narrow,
                )
                w_actions: List[ft.Control] = [
                    ft.Text(fmt_money(w_price), size=fsc(13.5), weight=ft.FontWeight.W_600, color=p["text"]),
                    ft.FilledButton(
                        content=ft.Text(t("btn_wish_resist"), size=fsc(11), weight=ft.FontWeight.BOLD),
                        bgcolor=p["success"],
                        color=contrast_text_for_bg(p["success"]),
                        disabled=vm,
                        height=sc(CONTROL_H),
                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=ft.Padding.symmetric(horizontal=9, vertical=0)),
                        on_click=_on_w_resist,
                    ),
                    ft.OutlinedButton(
                        content=titled(ft.Icons.SHOPPING_CART_OUTLINED, ft.Text(t("btn_wish_buy"), size=fsc(11), color=p["text"]), ic_sc(15)),
                        disabled=vm,
                        height=sc(CONTROL_H),
                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=ft.Padding.symmetric(horizontal=9, vertical=0)),
                        on_click=_on_w_buy,
                    ),
                    ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_size=ic_sc(16), icon_color=icon_color(ft.Icons.DELETE_OUTLINE_ROUNDED), disabled=vm, on_click=_on_w_del),
                ]
                wish_rows.append(
                    ft.Container(
                        bgcolor=p["surface_alt"],
                        border=ft.Border.all(1, p["success"] if is_done else p["border"]),
                        border_radius=8,
                        padding=ft.Padding(12, 8, 8, 8),
                        content=(
                            ft.Column([w_info, ft.Row(w_actions, spacing=8, wrap=True)], spacing=8, tight=True)
                            if narrow
                            else ft.Row([w_info, *w_actions], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)
                        ),
                    )
                )

        wishlist_card = make_card(
            padding=13,
            expand=3,
            content=ft.Column(
                [
                    titled(ft.Icons.HOURGLASS_EMPTY_ROUNDED, ft.Text(
                        t("wish_list_header", count=len(data_mgr.wishlist), cur=cur, total=f"{wish_total:,.2f}"),
                        size=fsc(13),
                        weight=ft.FontWeight.BOLD,
                        color=p["text"],
                    ), ic_sc(15)),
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
                    delete_with_undo(lambda: data_mgr.delete_resisted_item(rid), t("toast_removed"), render_data_change)

                res_rows.append(
                    ft.Container(
                        bgcolor=p["surface_alt"],
                        border=ft.Border.all(1, p["border"]),
                        border_radius=6,
                        padding=ft.Padding(10, 6, 6, 6),
                        content=ft.Row(
                            [
                                ft.Icon(ft.Icons.SHIELD_ROUNDED, size=ic_sc(16), color=p["success_text"]),
                                ft.Text(str(r_item.get("description", "")), size=fsc(12.5), weight=ft.FontWeight.W_600, color=p["text"], expand=True),
                                make_pill(tr_category(lang, r_item.get("category", "Other")), p["badge_need_bg"], p["badge_need_fg"], font_size=10),
                                ft.Text(nice_date(lang, r_item.get("date", "")), size=fsc(10.5), color=p["muted"]),
                                ft.Text(f"+{fmt_money(float(r_item.get('price', 0.0)))}", size=fsc(13), weight=ft.FontWeight.BOLD, color=p["success_text"]),
                                ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_size=ic_sc(15), icon_color=icon_color(ft.Icons.DELETE_OUTLINE_ROUNDED), disabled=vm, on_click=_del_res),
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
                            ft.Text(t("kpi_resisted_title"), size=fsc(12.5), weight=ft.FontWeight.BOLD, color=p["text"], expand=True),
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
        impulse_live.update(cap=cap_card, adder=adder_card, wishlist=wishlist_card, resisted=resisted_card)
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
            title=titled(ft.Icons.WARNING_AMBER_ROUNDED, ft.Text(t("sav_withdraw_warn_title"), size=fsc(15), weight=ft.FontWeight.BOLD, color=p["danger_text"]), ic_sc(15)),
            content=ft.Container(
                width=450,
                content=ft.Column(
                    [
                        make_pill(t("sav_withdraw_warn_badge"), p["toast_warn_bg"], p["danger"], font_size=10.5),
                        ft.Text(t("sav_withdraw_warn_prompt", cur=cur, amount=f"{amount:,.2f}"), size=fsc(13), weight=ft.FontWeight.W_600, color=p["text"]),
                        ft.Container(
                            bgcolor=p["surface_alt"],
                            border=ft.Border.all(1, p["border"]),
                            border_radius=8,
                            padding=10,
                            content=ft.Column(
                                [
                                    ft.Text(
                                        t("sav_withdraw_warn_balance", cur=cur, before=f"{bal:,.2f}", after=f"{after:,.2f}", pct=f"{pct_drop:.1f}"),
                                        size=fsc(12),
                                        weight=ft.FontWeight.W_600,
                                        color=p["danger_text"],
                                    ),
                                    ft.Text(
                                        t("sav_withdraw_warn_growth", apy=f"{apy:.1f}", years=yrs, cur=cur, amount=f"{amount:,.2f}", future=f"{future_val:,.2f}"),
                                        size=fsc(12),
                                        color=p["warning_text"],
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
                    color=contrast_text_for_bg(p["success"]),
                    on_click=lambda _e: page.pop_dialog(),
                ),
                ft.OutlinedButton(
                    content=ft.Text(t("sav_withdraw_confirm_btn"), size=fsc(12), color=p["danger_text"]),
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
            return ft.Container(
                expand=True,
                padding=ft.Padding(sc(10), sc(5), sc(8), sc(6)),
                tooltip=sub,
                content=ft.Column(
                    [
                        ft.Text(title.upper(), size=fsc(9.5), weight=ft.FontWeight.W_600, color=p["muted"], max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS),
                        ft.Row([
                            ft.Text(val, size=fsc(16), weight=ft.FontWeight.W_600,
                                    color=p["danger_text"] if accent == p["danger"] else p["text"]),
                            ft.Text(sub, size=fsc(10.5), color=p["muted"], max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,
                                    expand=True),
                        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.END),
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
                    tone("#14B8A6"),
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
                    tone("#0EA5E9"),
                ),
            ],
            spacing=10,
        )
        for segment in kpi_strip.controls[1:]:
            segment.border = ft.Border.only(left=ft.BorderSide(1, p["border"]))
        kpi_strip = ft.Container(bgcolor=p["surface"], border=ft.Border.all(1, p["border"]), border_radius=8,
                                 padding=ft.Padding(2, 2, 2, 2), content=kpi_strip)

        # --- LEFT COLUMN: Deposit/Withdraw Form + Goal + History ---
        is_wd = state["sav_mode"] == "withdraw"
        sav_amt_tf = make_textfield(
            value=state["sav_amount"],
            hint_text=t("sav_ph_amount"),
            disabled=vm,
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
                amt = round(parse_amount(str(state["sav_amount"]).replace(",", ".").strip()), 2)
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
        dep_txt = ft.Text(t("sav_btn_deposit"), size=fsc(11.5), weight=ft.FontWeight.BOLD, color=contrast_text_for_bg(p["success"]) if not is_wd else p["muted"], text_align=ft.TextAlign.CENTER)
        dep_tab = ft.Container(
            content=dep_txt,
            bgcolor=p["success"] if not is_wd else p["seg_unselected"],
            border_radius=6,
            height=sc(CONTROL_H),
            expand=True,
            alignment=ft.Alignment.CENTER,
            ink=not vm,
        )
        wd_txt = ft.Text(t("sav_btn_withdraw"), size=fsc(11.5), weight=ft.FontWeight.BOLD, color=contrast_text_for_bg(p["danger"]) if is_wd else p["muted"], text_align=ft.TextAlign.CENTER)
        wd_tab = ft.Container(
            content=wd_txt,
            bgcolor=p["danger"] if is_wd else p["seg_unselected"],
            border_radius=6,
            height=sc(CONTROL_H),
            expand=True,
            alignment=ft.Alignment.CENTER,
            ink=not vm,
        )
        sav_submit_txt = ft.Text(t("sav_btn_withdraw") if is_wd else t("sav_btn_deposit"), size=fsc(12), weight=ft.FontWeight.BOLD)
        sav_submit_btn = ft.FilledButton(
            content=sav_submit_txt,
            bgcolor=p["danger"] if is_wd else p["success"],
            color=contrast_text_for_bg(p["danger"] if is_wd else p["success"]),
            disabled=vm,
            width=float("inf"),
            height=sc(CONTROL_H),
            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=ft.Padding.symmetric(vertical=0)),
            on_click=on_submit_savings,
        )

        def _set_sav_mode(mode_v: str):
            if vm or state["sav_mode"] == mode_v:
                return
            state["sav_mode"] = mode_v
            wd_now = mode_v == "withdraw"
            dep_tab.bgcolor = p["success"] if not wd_now else p["seg_unselected"]
            dep_txt.color = contrast_text_for_bg(p["success"]) if not wd_now else p["muted"]
            wd_tab.bgcolor = p["danger"] if wd_now else p["seg_unselected"]
            wd_txt.color = contrast_text_for_bg(p["danger"]) if wd_now else p["muted"]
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
                    ft.Row(
                        [
                            ft.Column(
                                [ft.Text(t("sav_lbl_amount", cur=cur), size=fsc(11), weight=ft.FontWeight.W_600, color=p["muted"]), sav_amt_tf], horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                                spacing=3,
                                tight=True,
                                expand=True,
                            ),
                            sav_date_h.control,
                        ],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                    ft.Row([ft.Text(t("sav_quick_lbl"), size=fsc(10.5), color=p["muted"]), *quick_chips], spacing=5, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    sav_bucket_dd,
                    sav_note_tf,
                    sav_submit_btn,
                ], horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                spacing=7,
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
                    delete_with_undo(lambda: data_mgr.delete_savings_entry(it["id"]),
                                     t("sav_toast_deleted", cur=cur, amount=f"{float(it.get('amount', 0.0)):,.2f}"), render_data_change)

                hist_rows.append(
                    ft.Container(
                        bgcolor=p["surface_alt"],
                        border=ft.Border.all(1, p["border"]),
                        border_radius=6,
                        padding=ft.Padding(9, 6, 4, 6),
                        content=ft.Row(
                            [
                                ft.Icon(ft.Icons.ARROW_UPWARD_ROUNDED if not is_w else ft.Icons.ARROW_DOWNWARD_ROUNDED, size=ic_sc(15), color=p["success_text"] if not is_w else p["danger_text"]),
                                ft.Column(
                                    [
                                        ft.Text(tr_savings_source(lang, item.get("source", "General")), size=fsc(11.5), weight=ft.FontWeight.W_600, color=p["text"]),
                                        ft.Text(
                                            nice_date(lang, item.get("date", "")) + (f" • {item.get('note')}" if item.get("note") else ""),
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
                                    color=p["danger_text"] if is_w else p["success_text"],
                                ),
                                ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_size=ic_sc(15), icon_color=icon_color(ft.Icons.DELETE_OUTLINE_ROUNDED), disabled=vm, on_click=_del_sav),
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

        left_col = ft.Container(width=sc(390), content=ft.Column([sav_form_card, hist_card], spacing=9, expand=True))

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
                border_radius=6,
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
                mv = max(0.0, round(parse_amount((m_tf.value or "0").replace(",", ".").strip()), 2))
                state["sav_custom_monthly"] = mv
            except ValueError:
                pass
            try:
                ev = max(0.0, round(parse_amount((ex_tf.value or "0").replace(",", ".").strip()), 2))
            except ValueError:
                ev = data_mgr.savings_proj_extra
            try:
                av = max(0.0, min(50.0, round(parse_amount((apy_tf.value or "0").replace(",", ".").strip()), 2)))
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
                    content=ft.Text(t("sav_proj_auto_btn"), size=fsc(11), color=p["primary_text"]),
                    on_click=_set_auto_monthly,
                ),
                ex_tf,
                apy_tf,
                ft.FilledButton(
                    content=ft.Text("↻", size=fsc(13), weight=ft.FontWeight.BOLD),
                    bgcolor=p["primary"],
                    color=contrast_text_for_bg(p["primary"]),
                    height=sc(CONTROL_H),
                    style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=ft.Padding.symmetric(horizontal=10, vertical=0)),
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
                build_purchases_card(page, data_mgr, p, t, fmt_money, make_date_field, render_data_change, size=fsc, card_width=sc(380)),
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

        savings_live.update(kpi=kpi_strip, form=sav_form_card, history=hist_card, right=list(right_col.controls))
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

    def build_goals_tab(summary: Optional[Dict[str, Any]] = None) -> ft.Control:
        """Savings & wishlist: what is being put by on the left, what is being wished for on the right."""
        build_impulse_tab(summary=summary)
        build_savings_tab(summary=summary)
        sav, wish = savings_live, impulse_live
        # inside a scrolling column nothing can stretch to the window: the lists get a height of their own
        wish["adder"].expand = None
        wish["adder"].content.scroll = None
        wish["adder"].content.tight = True
        # as tall as what is in them, up to a limit; then the list scrolls
        for card, count, base, each, most in ((sav["history"], len(data_mgr.savings_entries), 90, 56, 340),
                                              (wish["wishlist"], len(data_mgr.wishlist), 130, 110, 460),
                                              (wish["resisted"], len(data_mgr.resisted), 110, 46, 300)):
            card.expand, card.height = None, sc(min(most, base + each * max(count, 1)))
        def column(items: List[ft.Control], **kw) -> ft.Column:
            return ft.Column(items, spacing=10, scroll=ft.ScrollMode.AUTO,
                             horizontal_alignment=ft.CrossAxisAlignment.STRETCH, **kw)

        purchases, *growth = sav["right"]
        left = ft.Container(width=sc(390), content=column([sav["form"], sav["history"], wish["cap"], wish["adder"]], expand=True))
        right = column([purchases, wish["wishlist"], wish["resisted"], *growth], expand=True)
        body = ft.Row([left, right], spacing=10, expand=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH)
        return ft.Column([sav["kpi"], body], spacing=10, expand=True)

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
                border_radius=8,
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
                            border_radius=6,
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
                            border_radius=6,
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
                        ft.Row([ft.Text(title, size=fsc(11), weight=ft.FontWeight.BOLD, color=p["muted"], expand=True)], spacing=6),
                        ft.Text(value, size=fsc(12.5), weight=ft.FontWeight.W_600, color=p["danger_text"] if accent == p["danger"] else p["text"]),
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
                cc = readable(CATEGORY_COLORS.get(cat, tone("#64748B")))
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

            # Chart 1: Spending by Category (Donut + limits)
            if (cat_totals and tot_spent > 0) or data_mgr.category_limits:
                colours = {c: readable(v) for c, v in CATEGORY_COLORS.items()}
                donut_items = [
                    (cat, amt, colours.get(cat, tone("#64748B")))
                    for cat, amt in sorted(cat_totals.items(), key=lambda kv: kv[1], reverse=True)
                ]
                legend = build_category_legend(page, data_mgr, p, t, fmt_money, cat_totals, colours, CATEGORY_ICONS, render_all, size=fsc)
                legend.expand = True
                cat_body: ft.Control = ft.Row(
                    [
                        build_donut_chart(donut_items, fmt_money(tot_spent, 0), t("chart_total_spent"), p, scale=data_mgr.ui_scale),
                        legend,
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
                                (t("chart_lbl_essential"), s["needs_spent"], tone("#6366F1")),
                                (t("chart_lbl_unnecessary"), s["wants_spent"], tone("#F59E0B")),
                                (t("chart_lbl_resisted"), s["total_resisted"], tone("#10B981")),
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

            # Chart 3: balance through the period (what is left after each day, incl. planned bills & dues)
            curve = data_mgr.balance_curve()
            n_days = len(curve["dates"])

            def _short(iso: str) -> str:
                d_ = parse_iso_date(iso)
                return format_loc_short_date(lang, d_) if d_ else iso

            bal_card = make_card(
                padding=14,
                content=ft.Column(
                    [
                        ft.Text(t("chart_bal_title"), size=fsc(13.5), weight=ft.FontWeight.BOLD, color=p["text"]),
                        build_balance_curve_chart(
                            curve["balances"],
                            curve["solid_until"],
                            curve["today_index"],
                            [(0, _short(curve["dates"][0])), (n_days // 2, _short(curve["dates"][n_days // 2])), (n_days - 1, _short(curve["dates"][-1]))],
                            t("todo_cal_today"),
                            p,
                            scale=data_mgr.ui_scale,
                            cur=cur,
                            height=sc(200),
                        ),
                        ft.Text(
                            t("chart_bal_caption", start=fmt_money(curve["opening"], 0), low=fmt_money(curve["low"], 0), low_date=_short(curve["low_date"]), end=fmt_money(curve["end"], 0)),
                            size=fsc(10.5),
                            color=p["muted"],
                        ),
                        ft.Text(t("chart_bal_hint"), size=fsc(10), color=p["muted"]),
                    ],
                    spacing=6,
                ),
            )

            charts_col = ft.Column([cat_card, bal_card, nwr_card], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True)

            # 6 Monthly Smart Insights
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
                    border_radius=8,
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
                            ft.Row([ft.Text(title.upper(), size=fsc(10), weight=ft.FontWeight.W_600, color=p["muted"])], spacing=5),
                            ft.Text(val, size=fsc(18), weight=ft.FontWeight.W_600, color=p["danger_text"] if accent == p["danger"] else p["text"]),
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
                        _yr_kpi(t("ana_yr_kpi_income"), fmt_money(yr_data["total_income"], 0), t("ana_yr_kpi_income_sub", count=yr_data["tracked_months"]), tone("#10B981")),
                        _yr_kpi(t("ana_yr_kpi_spent"), fmt_money(tot_spent, 0), t("ana_yr_kpi_spent_sub", cur=cur, avg=f"{yr_data['avg_monthly_spent']:,.0f}"), tone("#F43F5E")),
                        _yr_kpi(t("ana_yr_kpi_net"), fmt_money(tot_net, 0), net_sub, net_col),
                        _yr_kpi(
                            t("ana_yr_kpi_vault", year=yr),
                            f"{v_sign}{fmt_money(abs(v_net), 0)}",
                            t("ana_yr_kpi_vault_sub", cur=cur, dep=f"{yr_data['vault_deposits']:,.0f}", wd=f"{yr_data['vault_withdrawals']:,.0f}"),
                            tone("#14B8A6"),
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
                                make_pill(f"■ {t('ana_yr_chart_income')}", p["badge_day_bg"], tone("#10B981"), font_size=10),
                                make_pill(f"■ {t('ana_yr_chart_spent')}", p["toast_warn_bg"], tone("#F43F5E"), font_size=10),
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
                donut_items = [(c, a, readable(CATEGORY_COLORS.get(c, tone("#64748B")))) for c, a in sorted(cat_totals.items(), key=lambda kv: kv[1], reverse=True)]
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

            charts_col = ft.Column([trend_card, yr_cat_card], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True)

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
        nec_dd = make_dropdown(
            options=[ft.DropdownOption(key=n, text=tr_necessity(lang, n)) for n in NECESSITY_LEVELS],
            value=str(editing_obj.get("necessity", "Unnecessary")) if editing_obj else "Unnecessary",
            expand=True,
        )

        def _pick_emoji(emoji: str):
            lbl_tf.value = with_emoji(lbl_tf.value or desc_tf.value or "", emoji)
            lbl_tf.update()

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
            dsc = dsc or strip_emoji(lbl) or lbl
            raw_p = (price_tf.value or "").strip().replace(",", ".")
            try:
                pv = round(parse_amount(raw_p), 2) if raw_p else 0.0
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
                "type": EXPENSE_TYPES[0],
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
                        border_radius=6,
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
                                ft.IconButton(icon=ft.Icons.EDIT_OUTLINED, icon_size=ic_sc(16), icon_color=icon_color(ft.Icons.EDIT_OUTLINED), on_click=lambda _e, pid=pr["id"]: _reopen(pid)),
                                ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_size=ic_sc(16), icon_color=icon_color(ft.Icons.DELETE_OUTLINE_ROUNDED), on_click=lambda _e, pid=pr["id"]: (data_mgr.delete_preset(pid), _reopen(None, mutated=True))),
                            ],
                            spacing=4,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    )
                )

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=p["surface"],
            title=heading(ft.Icons.STAR_OUTLINE_ROUNDED, ft.Text(t("pm_title"), size=fsc(15.5), weight=ft.FontWeight.BOLD, color=p["text"])),
            content=ft.Container(
                width=540,
                height=520,
                content=ft.Column(
                    [
                        ft.Text(
                            t("pm_edit_hdr", label=editing_obj.get("label", "")) if editing_obj else t("pm_add_hdr"),
                            size=fsc(12.5),
                            weight=ft.FontWeight.BOLD,
                            color=p["primary_text"] if editing_obj else p["text"],
                        ),
                        lbl_tf,
                        emoji_picker(_pick_emoji, p, fsc(15)),
                        desc_tf,
                        ft.Row([price_tf, cat_dd], spacing=8),
                        ft.Row([nec_dd], spacing=8),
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
                    ], horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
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

        picked = [data_mgr.folder_color("rec", rename_target) if rename_target else ""]

        def _ask_delete_group(nm: str):
            def _do(_ev):
                page.pop_dialog()  # the question, then _reopen replaces the folder list under it
                data_mgr.delete_recurring_group(nm)
                show_toast(t("toast_rg_deleted", name=nm), kind="info")
                _reopen(None, mutated=True)

            ask_delete(t("dlg_rg_del_title"), t("dlg_rg_del_msg", name=nm), _do)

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
            if changed or nm == rename_target:
                data_mgr.set_folder_color("rec", nm, picked[0])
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
                        **folder_look(data_mgr.folder_color("rec", g), p),
                        padding=ft.Padding(10, 7, 6, 7),
                        content=ft.Row(
                            [
                                ft.Text(g, size=fsc(12.5), weight=ft.FontWeight.W_600, color=p["text"], expand=True),
                                make_pill(cnt_lbl, p["badge_rec_bg"], p["badge_rec_fg"], font_size=10),
                                ft.IconButton(icon=ft.Icons.EDIT_OUTLINED, icon_size=ic_sc(16), icon_color=icon_color(ft.Icons.EDIT_OUTLINED), on_click=lambda _e, nm=g: _reopen(nm)),
                                ft.IconButton(
                                    icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
                                    icon_size=ic_sc(16),
                                    icon_color=p["danger"],
                                    on_click=lambda _e, nm=g: _ask_delete_group(nm),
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
            title=heading(ft.Icons.FOLDER_OUTLINED, ft.Text(t("rg_title"), size=fsc(15.5), weight=ft.FontWeight.BOLD, color=p["text"])),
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
                        color_picker(picked[0], lambda c: picked.__setitem__(0, c), p),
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

        def fsz(px: float) -> float:
            """The dialog has room to spare: its text is a step larger than on the tabs."""
            return fsc(px * 1.22)

        def roomy(field):
            field.text_size = fsz(12.5)
            field.content_padding = ft.Padding.symmetric(horizontal=12, vertical=8)
            return field

        def captioned(field) -> ft.Control:
            """The name above the field as plain text: a label on the border is drawn at three quarters size."""
            name, field.label = field.label, None
            expand, field.expand = field.expand, True
            return ft.Column(
                [ft.Text(name, size=fsz(11.5), color=p["muted"]), ft.Row([field])],
                spacing=4, tight=True, expand=expand, width=field.width,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            )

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
        roomy(sal_tf)
        # this period alone (a bonus, a cut), in a popup: the default above stays for the periods to come
        period_btn = salary_check.period_button(page, p, t, data_mgr, _reopen_settings, fs=fsz)
        wh_mode = data_mgr.work_hours_mode
        wd_days = count_month_workdays(data_mgr.get_workday_month())
        auto_hrs = calc_auto_work_hours(data_mgr.get_workday_month())
        is_auto_wh = wh_mode == "auto"
        wh_tf = make_textfield(
            value=format_hours(auto_hrs if is_auto_wh else data_mgr.default_work_hours),
            label=t("lbl_work_hours"),
            disabled=vm or is_auto_wh,
            read_only=is_auto_wh,
            width=sc(170),
        )
        roomy(wh_tf)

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
                sv = round(parse_amount((sal_tf.value or "0").replace(",", ".").strip()), 2)
                if sv <= 0:
                    raise ValueError
            except ValueError:
                show_alert(t("dlg_invalid_salary_title"), t("dlg_invalid_salary_msg"))
                return
            data_mgr.set_default_salary(sv)
            if data_mgr.work_hours_mode == "manual":
                try:
                    hv = parse_amount((wh_tf.value or "").replace(",", ".").strip())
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
        roomy(payday_dd)

        early_date_h = make_date_field(
            value=date.today().isoformat(),
            disabled=vm,
            expand=True,
            fs=fsz,
        )

        # Section 3: Currency, Language, UI Scale
        cur_dd = make_dropdown(
            options=[ft.DropdownOption(key=c, text=c) for c in CURRENCIES],
            value=cur,
            label=t("settings_lbl_currency"),
            disabled=vm or data_mgr.has_financial_records(),
            tooltip=t("cur_locked_hint") if data_mgr.has_financial_records() else None,
            width=sc(140),
            on_select=lambda e: (data_mgr.set_currency(e.control.value), _reopen_settings(), show_toast(t("toast_currency_set", cur=e.control.value), kind="info")) if e.control.value else None,
        )
        lang_dd = make_dropdown(
            options=[ft.DropdownOption(key=code, text=lbl) for code, lbl in LANGUAGE_LABELS.items()],
            value=lang,
            label=t("settings_lbl_lang"),
            expand=True,
            on_select=lambda e: (data_mgr.set_language(e.control.value), _reopen_settings(), show_toast(t("toast_lang_changed", lang=LANGUAGE_LABELS.get(e.control.value, e.control.value)), kind="info")) if e.control.value else None,
        )

        roomy(cur_dd)
        roomy(lang_dd)

        # Section 4: 7 Color Themes (individual Light / Dark choice per color)
        eff_dark = is_effective_dark()
        theme_cards: List[ft.Control] = []
        calm_cards: List[ft.Control] = []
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

            (calm_cards if tk_key in CALM_THEMES else theme_cards).append(
                ft.Container(
                    bgcolor=p["surface_alt"],
                    border=ft.Border.all(2 if selected else 1, p["primary"] if selected else p["border"]),
                    border_radius=8,
                    padding=ft.Padding(10, 7, 10, 7),
                    width=sc(190),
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
                                    ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED, size=15, color=p["primary_text"], visible=selected),
                                ],
                                spacing=4,
                            ),
                            ft.Text(lbl, size=fsz(11.5), weight=ft.FontWeight.BOLD if selected else ft.FontWeight.W_500, color=p["text"]),
                            ft.Row(
                                [
                                    ft.Container(
                                        content=ft.Text(
                                            tr_theme(lang, 'Light'),
                                            size=fsz(9.5),
                                            weight=ft.FontWeight.BOLD if light_active else ft.FontWeight.W_500,
                                            color=contrast_text_for_bg(p["primary"]) if light_active else p["text"],
                                        ),
                                        bgcolor=p["primary"] if light_active else p["surface"],
                                        border=ft.Border.all(1, p["primary"] if light_active else p["border"]),
                                        border_radius=8,
                                        padding=ft.Padding.symmetric(horizontal=6, vertical=4),
                                        alignment=ft.Alignment.CENTER,
                                        expand=True,
                                        ink=True,
                                        on_click=lambda _e, k=tk_key: _pick_theme(_e, k, "Light"),
                                    ),
                                    ft.Container(
                                        content=ft.Text(
                                            tr_theme(lang, 'Dark'),
                                            size=fsz(9.5),
                                            weight=ft.FontWeight.BOLD if dark_active else ft.FontWeight.W_500,
                                            color=contrast_text_for_bg(p["primary"]) if dark_active else p["text"],
                                        ),
                                        bgcolor=p["primary"] if dark_active else p["surface"],
                                        border=ft.Border.all(1, p["primary"] if dark_active else p["border"]),
                                        border_radius=8,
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

        # once each, not inside the page builders: those run again on every visit and the name would be gone
        sal_box, wh_box, payday_box, cur_box, lang_box = map(captioned, (sal_tf, wh_tf, payday_dd, cur_dd, lang_dd))

        def panel(controls: List[ft.Control], title: str = "") -> ft.Control:
            return settings_panel(p, controls, title, fsz(13))

        def general_page() -> List[ft.Control]:
            return [
                panel([ft.Row([cur_box, lang_box], spacing=8)], t("settings_sec_language")),
                panel([build_exchange_section(page, data_mgr, t, p, mobile=False, fs=fsz)], t("fx_section")),
                panel([reminders.build_reminder_section(page, data_mgr, t, mobile=False, fs=fsz)]),
                panel([build_receipt_settings(page, data_mgr.base_dir, t, p, show_toast, _reopen_settings)], t("scan_section")),
            ]

        def food_page() -> List[ft.Control]:
            return [panel([build_food_settings(food, t, _reopen_settings, p, fsz, page=page, lang=data_mgr.language)], t("food_section"))]

        def look_page() -> List[ft.Control]:
            return [
                panel([
                    ft.Row(
                        [
                            ft.Text(t("settings_lbl_ui_scale"), size=fsz(12), color=p["text"], expand=True),
                            ft.OutlinedButton(content=ft.Text("A−", size=fsz(11.5)), on_click=lambda _e: (step_ui_scale(-UI_SCALE_STEP), _reopen_settings())),
                            ft.Text(f"{int(round(data_mgr.ui_scale * 100))}%", size=fsz(12.5), weight=ft.FontWeight.BOLD, color=p["primary_text"]),
                            ft.OutlinedButton(content=ft.Text("A+", size=fsz(11.5)), on_click=lambda _e: (step_ui_scale(UI_SCALE_STEP), _reopen_settings())),
                            ft.TextButton(content=ft.Text(t("settings_btn_reset_scale"), size=fsz(11.5)), on_click=lambda _e: (reset_ui_scale(), _reopen_settings())),
                        ],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                ]),
                panel([
                    ft.Text(t("theme_group_standard"), size=fsz(12), weight=ft.FontWeight.BOLD, color=p["muted"]),
                    ft.Row(theme_cards, spacing=8, run_spacing=8, wrap=True),
                    ft.Container(height=sc(4)),
                    ft.Text(t("theme_group_calm"), size=fsz(12), weight=ft.FontWeight.BOLD, color=p["muted"]),
                    ft.Row(calm_cards, spacing=8, run_spacing=8, wrap=True),
                ], t("settings_sec_theme")),
            ]

        def budget_page() -> List[ft.Control]:
            return [
                *([make_pill(t("settings_view_mode_note"), p["toast_warn_bg"], p["toast_warn_fg"], font_size=fsz(11) / fsc(1))] if vm else []),
                panel([
                    ft.Row([sal_box, wh_box], spacing=8, vertical_alignment=ft.CrossAxisAlignment.START),
                    # not the field's own helper: the field has a fixed height, which the helper line would squeeze
                    ft.Text(t("hint_salary_default"), size=fsz(11), color=p["muted"]),
                    ft.Row([
                        ft.Text(t("spend_mode_title"), size=fsz(12), color=p["text"], expand=True),
                        *[ft.Container(
                            content=ft.Text(t("spend_mode_" + mode), size=fsz(11), weight=ft.FontWeight.BOLD,
                                            color=contrast_text_for_bg(p["primary"]) if data_mgr.spend_mode == mode else p["muted"]),
                            bgcolor=p["primary"] if data_mgr.spend_mode == mode else p["seg_unselected"],
                            border_radius=6, padding=ft.Padding.symmetric(horizontal=10, vertical=5), ink=not vm,
                            on_click=None if vm else (lambda _e, m=mode: (data_mgr.set_spend_mode(m), render_all(), _reopen_settings())),
                        )
                          for mode in ("daily", "weekly")],
                    ], spacing=6),
                    *([ft.Row([period_btn])] if period_btn else []),
                    ft.Row(
                        [
                            ft.Container(
                                content=ft.Text(t("wh_mode_auto"), size=fsz(11), weight=ft.FontWeight.BOLD, color=contrast_text_for_bg(p["primary"]) if wh_mode == "auto" else p["muted"]),
                                bgcolor=p["primary"] if wh_mode == "auto" else p["seg_unselected"],
                                border_radius=6,
                                padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                                ink=not vm,
                                on_click=None if vm else (lambda _e: _set_wh_mode("auto")),
                            ),
                            ft.Container(
                                content=ft.Text(t("wh_mode_manual"), size=fsz(11), weight=ft.FontWeight.BOLD, color=contrast_text_for_bg(p["primary"]) if wh_mode == "manual" else p["muted"]),
                                bgcolor=p["primary"] if wh_mode == "manual" else p["seg_unselected"],
                                border_radius=6,
                                padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                                ink=not vm,
                                on_click=None if vm else (lambda _e: _set_wh_mode("manual")),
                            ),
                            ft.Text(
                                t("wh_auto_detail", hours=format_hours(auto_hrs), days=wd_days) if wh_mode == "auto" else "",
                                size=fsz(10.5),
                                color=p["muted"],
                                expand=True,
                            ),
                            ft.FilledButton(
                                content=ft.Text(t("settings_btn_save_income"), size=fsz(11.5), weight=ft.FontWeight.BOLD),
                                bgcolor=p["primary"],
                                color=contrast_text_for_bg(p["primary"]),
                                disabled=vm,
                                on_click=_save_income_hours,
                            ),
                        ],
                        spacing=6,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                ], t("settings_sec_income")),
                panel([
                    payday_box,
                    ft.Text(
                        f"{t('period_active_info', range=data_mgr.format_period(compact=True))}  •  {t('period_next_payday_info', date=data_mgr.display_planned_next_payday.isoformat())}",
                        size=fsz(11),
                        color=p["muted"],
                    ),
                    ft.Text(t("period_early_hdr"), size=fsz(11.5), weight=ft.FontWeight.W_600, color=p["text"]),
                    ft.Row(
                        [
                            early_date_h.control,
                            ft.FilledButton(
                                content=ft.Text(t("period_early_btn"), size=fsz(11.5), weight=ft.FontWeight.BOLD),
                                bgcolor=p["success"],
                                color=contrast_text_for_bg(p["success"]),
                                disabled=vm,
                                on_click=lambda _e: (page.pop_dialog(), trigger_early_payday_flow(early_date_h.value)),
                            ),
                        ],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                ], t("period_sec_title")),
            ]

        def account_page() -> List[ft.Control]:
            return [
                panel([users_ui.build_users_section(page, p, t, mobile=False, fs=fsz)]),
                panel([app_lock.build_lock_section(page, data_mgr.base_dir, t, p, _reopen_settings),
                       ft.Text(t("lock_shortcut"), size=fsz(10.5), color=p["muted"])], t("lock_title")),
                panel([sync_ui.build_sync_section(page, p, t, mobile=False, fs=fsz)]),
            ]

        def backup_page() -> List[ft.Control]:
            return [
                panel([build_backup_section(page, data_mgr, t, render_all, mobile=False, fs=fsz)]),
                panel([
                    ft.Row(
                        [
                            ft.OutlinedButton(
                                content=ft.Text(t("btn_export_csv"), size=fsz(11.5), color=p["secondary_text"]),
                                style=ft.ButtonStyle(
                                    bgcolor=p["secondary"],
                                    side=ft.BorderSide(1, p["border"]),
                                    shape=ft.RoundedRectangleBorder(radius=6),
                                    padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                                ),
                                on_click=_export_csv_from_settings,
                            ),
                        ],
                        spacing=8,
                    ),
                ], t("settings_sec_export")),
            ]

        def updates_page() -> List[ft.Control]:
            return [panel([build_update_section(page, p, t, mobile=False, fs=fsz)])]

        # categories on the left, the chosen one on the right
        pages = (
            ("general", ft.Icons.TUNE_ROUNDED, t("settings_cat_general"), general_page),
            ("look", ft.Icons.PALETTE_OUTLINED, t("settings_cat_look"), look_page),
            ("budget", ft.Icons.PAYMENTS_OUTLINED, t("settings_cat_budget"), budget_page),
            ("food", ft.Icons.RESTAURANT_ROUNDED, t("food_section"), food_page),
            ("account", ft.Icons.PEOPLE_OUTLINE_ROUNDED, t("settings_cat_account"), account_page),
            ("backup", ft.Icons.BACKUP_OUTLINED, t("data_section"), backup_page),
            ("updates", ft.Icons.SYSTEM_UPDATE_ROUNDED, t("settings_cat_updates"), updates_page),
        )
        nav = ft.Column([], spacing=4, width=220)
        content = ft.Container(expand=True, padding=ft.Padding(14, 0, 0, 0))

        def show(key: str, push: bool = True) -> None:
            state["settings_page"] = key

            def item(k: str, icon: str, label: str) -> ft.Control:
                active = k == key
                color = p["primary"] if active else p["muted"]
                return ft.Container(
                    content=ft.Row(
                        [
                            ft.Icon(icon, size=ic_sc(20), color=color),
                            ft.Text(label, size=fsz(12.5), color=p["text"] if active else p["muted"], expand=True,
                                    weight=ft.FontWeight.BOLD if active else ft.FontWeight.W_500),
                        ],
                        spacing=9,
                    ),
                    bgcolor=with_alpha(p["primary"], 0.16) if active else None,
                    border_radius=8, padding=ft.Padding(12, 11, 8, 11), ink=True,
                    on_click=lambda _e: show(k),
                )

            nav.controls = [item(k, icon, label) for k, icon, label, _make in pages]
            make = next(make for k, _icon, _label, make in pages if k == key)
            content.content = ft.Column(
                make(), spacing=10, scroll=ft.ScrollMode.AUTO, expand=True,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            )
            if push:
                nav.update()
                content.update()

        show(state.get("settings_page", "general"), push=False)

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=p["surface"],
            title=titled(ft.Icons.SETTINGS_OUTLINED, ft.Text(t("settings_title"), size=fsz(16), weight=ft.FontWeight.BOLD, color=p["text"]), ic_sc(17)),
            content=ft.Container(
                width=920,
                height=640,
                content=ft.Row(
                    [nav, ft.VerticalDivider(width=1, color=p["border"]), content],
                    spacing=0, vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
            ),
            actions=[
                ft.FilledButton(
                    content=ft.Text(t("settings_btn_close"), size=fsz(12), weight=ft.FontWeight.W_600),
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
            "received": False,
        }

        def _render_ob():
            lang = ob_state["lang"]
            cur = ob_state["cur"]
            _t = lambda k, **kw: tr_plain(lang, k, **kw)

            rem_tf = make_textfield(value=ob_state["rem"], label=_t("onboard_lbl_remaining", cur=cur), hint_text="e.g. 650")
            sal_tf = make_textfield(value=ob_state["sal"], label=_t("onboard_lbl_salary", cur=cur), hint_text="e.g. 2000")
            sav_tf = make_textfield(value=ob_state["sav"], label=_t("onboard_lbl_savings", cur=cur), hint_text="e.g. 1500")
            preview_txt = ft.Text("", size=fsc(11.5), color=p["text"])
            preview_next_txt = ft.Text("", size=fsc(11), color=p["muted"])
            received_cb = ft.Checkbox(value=ob_state["received"])

            def _update_preview(_e=None):
                ob_state["received"] = bool(received_cb.value)
                early = early_salary_date(date.today(), int(ob_state["payday"]))
                received_cb.visible = early is not None
                if early is not None:
                    received_cb.label = _t("onboard_salary_received", date=format_loc_short_date(lang, early))
                ob_state["rem"] = rem_tf.value or ""
                ob_state["sal"] = sal_tf.value or ""
                ob_state["sav"] = sav_tf.value or ""
                today = date.today()
                sd = int(ob_state["payday"])
                nxt = first_next_payday(today, sd, ob_state["received"])
                end_dt = nxt - timedelta(days=1)
                days = max(1, (end_dt - today).days + 1)
                p_lbl = format_period_label(today, end_dt, lang, compact=True)
                try:
                    rv = max(0.0, parse_amount((ob_state["rem"] or "0").replace(",", ".").strip() or 0.0))
                except ValueError:
                    rv = 0.0
                try:
                    sv = max(0.0, parse_amount((ob_state["sal"] or "0").replace(",", ".").strip() or 0.0))
                except ValueError:
                    sv = 0.0
                if rv > 0:
                    preview_txt.value = _t("onboard_preview_first", period=p_lbl, days=days, cur=cur, rem=f"{rv:,.2f}", daily=f"{rv / days:,.2f}")
                else:
                    preview_txt.value = _t("onboard_preview_first_zero", period=p_lbl, days=days)
                if sv > 0:
                    preview_next_txt.value = _t("onboard_preview_next_sal", next_date=nice_date(lang, nxt), cur=cur, sal=f"{sv:,.2f}")
                else:
                    preview_next_txt.value = _t("onboard_preview_next_unset", next_date=nice_date(lang, nxt))
                try:
                    received_cb.update()
                    preview_txt.update()
                    preview_next_txt.update()
                except Exception:
                    pass

            rem_tf.on_change = _update_preview
            sal_tf.on_change = _update_preview
            sav_tf.on_change = _update_preview
            received_cb.on_change = _update_preview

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
                    rv = round(parse_amount((rem_tf.value or "0").replace(",", ".").strip() or 0.0), 2)
                    sv = round(parse_amount((sal_tf.value or "0").replace(",", ".").strip() or 0.0), 2)
                    sav_v = round(parse_amount((sav_tf.value or "0").replace(",", ".").strip() or 0.0), 2)
                    if rv < 0 or sv < 0 or sav_v < 0:
                        raise ValueError
                except ValueError:
                    show_alert(_t("onboard_title"), _t("onboard_err_invalid"))
                    return
                page.pop_dialog()
                onboarding_open[0] = False
                _, _, nxt = data_mgr.complete_onboarding(
                    salary_received=ob_state["received"],
                    remaining_money=rv,
                    initial_savings=sav_v,
                    monthly_salary=sv,
                    salary_day=int(ob_state["payday"]),
                    currency=ob_state["cur"],
                    language=ob_state["lang"],
                )
                apply_page_theme()
                render_all()
                show_toast(t("toast_onboard_done", next_date=nice_date(lang, nxt)), kind="ok", duration_sec=4.0)
                sync_ui.show_account_tip(page, pal(), t)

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
                            ft.Text(_t("salary_net_note"), size=fsc(11), color=p["muted"]),
                            sav_tf,
                            payday_dd,
                            received_cb,
                            ft.Container(
                                bgcolor=p["surface_alt"],
                                border=ft.Border.all(1, p["border"]),
                                border_radius=8,
                                padding=10,
                                content=ft.Column(
                                    [
                                        ft.Text(_t("onboard_preview_hdr"), size=fsc(11.5), weight=ft.FontWeight.BOLD, color=p["primary_text"]),
                                        preview_txt,
                                        preview_next_txt,
                                    ],
                                    spacing=4,
                                    tight=True,
                                ),
                            ),
                        ], horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        spacing=8,
                        tight=True,
                        scroll=ft.ScrollMode.AUTO,
                    ),
                ),
                actions=[
                    ft.TextButton(
                        content=ft.Text(_t("sync_have_account"), size=fsc(12)),
                        on_click=lambda _e: sync_ui.open_account_dialog(
                            page._budget_sync, p, create=False, first=sync_engine.USE_CLOUD),
                    ),
                    *([ft.TextButton(
                        content=ft.Text(_t("users_switch"), size=fsc(12)),
                        on_click=lambda _e: users_ui.open_switcher(page, p, _t),
                    )] if users_ui.several(page) else []),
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

    def reset_todo_form(due: str = "", start: str = ""):
        state["editing_todo_id"] = None
        state["todo_title"] = ""
        state["todo_note"] = ""
        state["todo_amount"] = ""
        state["todo_due"] = due
        state["todo_start"] = start
        state["todo_notify_on"] = False
        state["todo_notify_date"] = state["todo_notify_time"] = ""
        state["todo_folder"] = ""
        state["todo_new_folder"] = ""
        state["todo_subs"] = {"items": [], "new": ""}
        draft = state.pop("todo_photos", None)
        if draft:
            data_mgr.delete_photo_files(draft["added"])  # picked but never saved

    def _parse_todo_amount(raw: str) -> float:
        raw = (raw or "").replace(",", ".").strip()
        if not raw:
            return 0.0
        return parse_amount(raw)

    def load_todo_for_edit(task: Dict[str, Any]):
        if data_mgr.view_mode:
            return
        state["editing_todo_id"] = task["id"]
        state["todo_title"] = str(task.get("title", ""))
        state["todo_note"] = str(task.get("note", ""))
        amt = float(task.get("amount", 0.0) or 0.0)
        state["todo_amount"] = f"{amt:.2f}" if amt > 0 else ""
        state["todo_due"] = str(task.get("due_date") or "")
        state["todo_start"] = str(task.get("start_date") or "")
        state["todo_notify_on"] = bool(task.get("notify_date"))
        state["todo_notify_date"] = str(task.get("notify_date") or "")
        state["todo_notify_time"] = str(task.get("notify_time") or "")
        state["todo_folder"] = str(task.get("folder") or "")
        state["todo_new_folder"] = ""
        state["todo_subs"] = {"items": [dict(x) for x in task.get("subtasks", [])], "new": ""}
        state["cal_adding"] = False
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
        refill_todo_list(money_changed=True)  # on the To-Do tab: keeps the list where it was scrolled
        title = res["task"].get("title", "")
        if res["charged"] > 0:
            show_toast(t("todo_toast_charged", desc=title, amount=fmt_money(res["charged"])), kind="info")
        elif res["refunded"] > 0:
            show_toast(t("todo_toast_refunded", desc=title, amount=fmt_money(res["refunded"])), kind="info")
        elif res["entry_kept"]:
            show_toast(t("todo_toast_kept"), kind="warn")

    def reminder_done(task_id: int):
        on_toggle_todo(task_id)
        render_all()

    def reminder_open(task_id: int):
        task = next((x for x in data_mgr.todo_tasks if x.get("id") == task_id), None)
        if task is None or data_mgr.view_mode:
            switch_section("todo")
        else:
            load_todo_for_edit(task)

    def reminder_food(view: str):
        if food.enabled:
            switch_tab(IDX_FOOD_BODY if view == "body" else IDX_FOOD)

    reminder_actions = reminders.Actions(done=reminder_done, open=reminder_open, changed=lambda: render_all(), open_food=reminder_food)

    def ask_delete(title: str, message: str, on_yes, on_no=None):
        p = pal()
        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                bgcolor=p["surface"],
                title=heading(ft.Icons.DELETE_OUTLINE_ROUNDED, ft.Text(title, size=fsc(15), weight=ft.FontWeight.BOLD, color=p["text"])),
                content=ft.Container(width=380, content=ft.Text(message, size=fsc(13), color=p["text"])),
                actions=[
                    ft.TextButton(content=ft.Text(t("todo_btn_cancel"), size=fsc(12)), on_click=on_no or (lambda _e: page.pop_dialog())),
                    ft.FilledButton(content=ft.Text(t("btn_delete"), size=fsc(12)), bgcolor=p["danger"], color=contrast_text_for_bg(p["danger"]), on_click=on_yes),
                ],
            )
        )

    def confirm_delete_todo(task: Dict[str, Any]):
        p = pal()
        paid_note = t("todo_del_paid_note") if task.get("done") and float(task.get("amount", 0) or 0) > 0 else ""

        def _do(_e):
            page.pop_dialog()
            editing = state["editing_todo_id"] == task["id"]
            if editing:
                reset_todo_form()
            # The form showed the deleted task, or it comes back by undo: rebuild the whole tab then.
            refresh = render_data_change if editing else (lambda: refill_todo_list(money_changed=True))
            delete_with_undo(lambda: data_mgr.delete_todo(task["id"]), t("todo_toast_deleted"), refresh,
                             kind="warn", photos=task.get("photos"))

        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                bgcolor=p["surface"],
                title=heading(ft.Icons.DELETE_OUTLINE_ROUNDED, ft.Text(t("todo_del_title"), size=fsc(15), weight=ft.FontWeight.BOLD, color=p["text"])),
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
                    ft.FilledButton(content=ft.Text(t("btn_delete"), size=fsc(12)), bgcolor=p["danger"], color=contrast_text_for_bg(p["danger"]), on_click=_do),
                ],
            )
        )

    todo_toggled_subs: set = set()  # tasks whose child tasks were opened or closed by hand
    todo_live: Dict[str, Any] = {"list": None, "head": None}  # To-Do list and its header on screen, refilled in place
    todo_auto = AutoScroll(page)  # scrolls the To-Do list while a dragged task is near its top or bottom

    def refill_todo_list(money_changed: bool = False):
        """After a drag or a tick: put fresh rows into the list already on screen instead of rebuilding the
        tab, so the list keeps its scroll position without a visible jump. ``money_changed``: also refresh
        the sidebar totals (completing a task can charge or refund its price)."""
        old, old_head = todo_live["list"], todo_live["head"]
        if old is None or state["active_tab"] != IDX_TODO or data_mgr.rollover_notice:
            render_data_change()
            return
        binding = todo_auto.bound()
        box = cal_live.get("box")
        build_todo_calendar_tab()  # a ticked or moved task looks different there too
        build_todo_tab()  # builds a fresh tree; todo_live now points at its list and header
        todo_auto.rebind(binding)
        fresh, fresh_head = todo_live["list"], todo_live["head"]
        state["data_version"] += 1  # other tabs (calendar, transactions) rebuild when opened
        old.controls = list(fresh.controls)
        todo_live["list"] = old
        if old_head is not None and fresh_head is not None:
            old_head.controls = list(fresh_head.controls)
            todo_live["head"] = old_head
        tab_versions[IDX_TODO] = state["data_version"]
        try:
            if money_changed:
                render_sidebar(summary=data_mgr.compute_summary())
                sidebar_container.update()
            render_section_switch()  # the open-task count
            section_switch_slot.update()
            old.update()
            if old_head is not None:
                old_head.update()
            if box is not None:
                box.content = cal_live["cal"]
                cal_live["box"] = box
                box.update()
        except Exception:
            render_data_change()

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
        due_txt = nice_date(lang, due_dt) if due_dt else ""
        overdue = bool(due_dt and not done and due_dt < today)
        badges: List[ft.Control] = []
        if amount > 0:
            if mode == TODO_PAY_SCHEDULED and done:
                badges.append(make_pill(t("todo_badge_paid"), with_alpha(p["success"], 0.16), p["success"], font_size=10))
            elif mode == TODO_PAY_ON_COMPLETE:
                if done:
                    badges.append(make_pill(t("todo_badge_spent"), with_alpha(p["success"], 0.16), p["success"], font_size=10))
                else:
                    badges.append(make_pill(t("todo_badge_complete"), p["badge_want_bg"], p["badge_want_fg"], font_size=10))
        if due_dt and not (done and mode == TODO_PAY_NONE):
            if overdue:
                badges.append(date_badge(ft.Icons.EVENT_BUSY_ROUNDED, t("todo_badge_overdue", date=due_txt), OVERDUE_HUE, p, fsc(10)))
            elif span_of(task):
                first = nice_date(lang, span_of(task)[0])
                badges.append(date_badge(ft.Icons.DATE_RANGE_ROUNDED, t("todo_badge_span", start=first, end=due_txt), DUE_HUE, p, fsc(10)))
            else:
                badges.append(date_badge(ft.Icons.EVENT_ROUNDED, t("todo_badge_due", date=due_txt), DUE_HUE, p, fsc(10)))
        notify_dt = parse_iso_date(task.get("notify_date", ""))
        if notify_dt and not done:
            when = f"{nice_date(lang, notify_dt)} {task.get('notify_time', '')}"
            badges.append(date_badge(ft.Icons.NOTIFICATIONS_ACTIVE_OUTLINED, t("todo_badge_notify", when=when), REMINDER_HUE, p, fsc(10)))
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
            text_col.append(ft.Text(note, size=fsc(11), color=p["muted"], max_lines=2, overflow=ft.TextOverflow.ELLIPSIS))
        subtasks = task.get("subtasks") or []
        if subtasks:
            def expand(tid=task["id"]):
                todo_toggled_subs.symmetric_difference_update({tid})
                refill_todo_list()

            def tick(sub_id, tid=task["id"]):
                data_mgr.toggle_subtask(tid, sub_id)
                refill_todo_list()

            text_col.append(subtask_list(
                subtasks, p, label=t("todo_subtasks_count", done=sum(bool(x.get("done")) for x in subtasks), total=len(subtasks)),
                expanded=(not done) != (task["id"] in todo_toggled_subs), on_expand=expand, on_tick=tick, money=fmt_money,
                size=ic_sc, disabled=vm,
            ))
        right: List[ft.Control] = []
        if amount > 0:
            right.append(ft.Text(fmt_money(amount), size=fsc(13.5), weight=ft.FontWeight.BOLD, color=p["muted"] if done else p["text"]))
        right.extend([
            ft.IconButton(icon=ft.Icons.EDIT_OUTLINED, icon_size=ic_sc(16), icon_color=icon_color(ft.Icons.EDIT_OUTLINED), disabled=vm, on_click=lambda _e, tk=task: load_todo_for_edit(tk)),
            ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_size=ic_sc(16), icon_color=icon_color(ft.Icons.DELETE_OUTLINE_ROUNDED), disabled=vm, on_click=lambda _e, tk=task: confirm_delete_todo(tk)),
        ])
        return ft.Container(
            bgcolor=p["surface_alt"],
            border=ft.Border.all(1, with_alpha(p["danger"], 0.5) if overdue and not done else p["border"]),
            border_radius=8,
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
                # a tall card with child tasks keeps its tick, price and buttons beside the title
                vertical_alignment=ft.CrossAxisAlignment.START if subtasks else ft.CrossAxisAlignment.CENTER,
            ),
        )

    def close_calendar_form():
        state["cal_adding"] = False
        reset_todo_form()

    def build_todo_form(in_calendar: bool = False) -> List[ft.Control]:
        """The add/edit task form: on the List tab, or (``in_calendar``) in the Calendar's right panel."""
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
        due_h = make_date_field(
            label=t("todo_lbl_due_opt"),
            value=state["todo_due"],
            placeholder=t("todo_lbl_due_opt"),
            allow_clear=True,
            disabled=vm or due_locked,
            on_change_cb=lambda v: state.__setitem__("todo_due", v or ""),
        )
        start_h = make_date_field(
            label=t("todo_lbl_start_opt"),
            value=state["todo_start"],
            placeholder=t("todo_lbl_start_opt"),
            allow_clear=True,
            disabled=vm or due_locked,
            on_change_cb=lambda v: state.__setitem__("todo_start", v or ""),
        )
        hint_txt = ft.Text(t("todo_hint_money"), size=fsc(10.5), color=p["muted"])
        notify_date_h = make_date_field(
            label=t("todo_lbl_notify_date"),
            value=state["todo_notify_date"],
            placeholder=t("cal_pick_date"),
            allow_clear=True,
            disabled=vm,
            expand=True,
            on_change_cb=lambda v: state.__setitem__("todo_notify_date", v or ""),
        )
        notify_time_h = TimeField(
            page, p, label=t("todo_lbl_notify_time"), lang=data_mgr.language,
            look=dict(
                label_size=fsc(11), label_weight=ft.FontWeight.W_600, text_size=fsc(12), icon_size=ic_sc(15), height=sc(CONTROL_H),
                radius=6, bgcolor=p["entry_bg"], border=p["entry_border"], padding=ft.Padding(9, 0, 5, 0), spacing=5, label_gap=3,
            ),
            value=state["todo_notify_time"] or data_mgr.reminder_time,
            cancel=t("cal_cancel"), confirm=t("cal_confirm"), disabled=vm,
            on_change=lambda v: state.__setitem__("todo_notify_time", v),
        )
        notify_box = ft.Row(
            [notify_date_h.control, ft.Container(notify_time_h.control, width=sc(112))], spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.END, visible=state["todo_notify_on"],
        )

        def toggle_notify(e):
            state["todo_notify_on"] = bool(e.control.value)
            notify_box.visible = state["todo_notify_on"]
            page.update()

        notify_cb = ft.Checkbox(
            label=t("todo_notify_at"), value=state["todo_notify_on"], disabled=vm, on_change=toggle_notify)
        folder_dd = make_dropdown(
            options=[ft.DropdownOption(key="-", text=t("todo_no_folder"))]
            + [ft.DropdownOption(key=f, text=f) for f in data_mgr.todo_folders],
            value=state["todo_folder"] if state["todo_folder"] in data_mgr.todo_folders else "-",
            label=t("todo_lbl_folder"),
            disabled=vm,
            expand=True,
            on_select=lambda e: state.__setitem__("todo_folder", "" if e.control.value == "-" else e.control.value or ""),
        )
        new_folder_tf = make_textfield(
            value=state["todo_new_folder"],
            hint_text=t("todo_ph_new_folder"),
            disabled=vm,
            on_change=lambda e: state.__setitem__("todo_new_folder", e.control.value or ""),
        )

        def _refresh_money(push: bool):
            try:
                has_amt = _parse_todo_amount(state["todo_amount"]) > 0
            except ValueError:
                has_amt = False
            hint_txt.visible = has_amt
            if push:
                try:
                    hint_txt.update()
                except Exception:
                    pass

        amount_tf = make_textfield(
            value=state["todo_amount"],
            label=t("todo_lbl_amount", cur=cur),
            disabled=vm or money_locked,
            on_change=lambda e: (state.__setitem__("todo_amount", e.control.value or ""), _refresh_money(True)),
        )
        _refresh_money(False)
        subs = SubtaskEditor(
            p, state.setdefault("todo_subs", {"items": [], "new": ""}), add_label=t("todo_add_subtask"),
            field=lambda **kw: make_textfield(disabled=vm, **kw), size=ic_sc,
        )

        # one list per task being edited: it survives the form being rebuilt while filling it in
        draft = state.get("todo_photos")
        if draft is None or draft["task"] != state["editing_todo_id"]:
            if draft is not None:
                data_mgr.delete_photo_files(draft["added"])  # left unsaved
            saved = next((x for x in data_mgr.todo_tasks if x.get("id") == state["editing_todo_id"]), None)
            draft = state["todo_photos"] = {"task": state["editing_todo_id"],
                                            "photos": list(clean_photos((saved or {}).get("photos"))), "added": []}
        photo_box = build_photo_box(page, data_mgr, t, p, draft["photos"], draft["added"], show_toast, read_only=vm)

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
            due = (state["todo_due"] or "").strip()
            if due and not validate_iso_date(due):
                show_alert(t("todo_add_header"), t("todo_err_due"))
                return
            start = (state["todo_start"] or "").strip()
            if start and not due:
                show_alert(t("todo_add_header"), t("todo_err_span_end"))
                return
            if start and start > due:
                show_alert(t("todo_add_header"), t("todo_err_span_order"))
                return
            folder = (state["todo_new_folder"] or "").strip() or state["todo_folder"]
            payload = {"title": title, "note": state["todo_note"], "amount": amount, "due_date": due,
                       "start_date": start, "folder": folder, "subtasks": subs.values(), "photos": list(draft["photos"])}
            on = state["todo_notify_on"]
            try:
                notify_d, notify_t = clean_notify({
                    "notify_date": state["todo_notify_date"] if on else "",
                    "notify_time": (state["todo_notify_time"] or data_mgr.reminder_time) if on else "",
                }) if (not on or state["todo_notify_date"]) else (None, None)
                if notify_d is None:
                    raise ValueError
            except ValueError:
                show_alert(t("todo_add_header"), t("todo_err_notify"))
                return
            payload.update(notify_date=notify_d, notify_time=notify_t)
            try:
                if state["editing_todo_id"] is not None:
                    data_mgr.update_todo(state["editing_todo_id"], payload)
                else:
                    data_mgr.add_todo(payload)
            except ValueError as err:
                show_alert(t("todo_add_header"), str(err))
                return
            state["todo_photos"] = None  # saved: they belong to the task now
            if in_calendar:
                close_calendar_form()  # back to the chosen day's tasks
            else:
                reset_todo_form()
            render_data_change()
            show_toast(t("todo_toast_added"), kind="ok")

        overdue_note: Optional[ft.Control] = None
        if edit_task and not vm and not edit_task.get("done") and data_mgr.is_todo_overdue(edit_task):
            def move_to_today(_e=None):
                moved = data_mgr.move_todo_to_today(edit_task["id"])
                if moved is None:
                    return
                render_data_change()
                load_todo_for_edit(next(x for x in data_mgr.todo_tasks if x.get("id") == edit_task["id"]))
                show_toast(t("todo_toast_moved"), kind="ok")

            overdue_note = ft.Container(
                bgcolor=with_alpha(p["danger"], 0.12), border=ft.Border.all(1, with_alpha(p["danger"], 0.5)),
                border_radius=8, padding=10,
                content=ft.Column([
                    ft.Text(t("todo_overdue_note", date=nice_date(data_mgr.language, edit_task["due_date"])),
                        size=fsc(11.5), color=p["text"]),
                    ft.OutlinedButton(content=ft.Text(t("todo_btn_move_today"), size=fsc(11.5)), on_click=move_to_today),
                ], spacing=6, tight=True),
            )
        form_items: List[ft.Control] = [
            ft.Text(
                t("todo_edit_header") if is_edit else t("todo_add_header"),
                size=fsc(13.5),
                weight=ft.FontWeight.BOLD,
                color=p["primary_text"] if is_edit else p["text"],
            ),
            *([overdue_note] if overdue_note else []),
            title_tf,
            ft.Text(t("todo_subtasks"), size=fsc(11.5), weight=ft.FontWeight.W_600, color=p["text"]),
            subs.control,
            amount_tf,
            start_h.control,
            due_h.control,
            hint_txt,
            notify_cb,
            notify_box,
            ft.Row([folder_dd]),
            new_folder_tf,
            note_tf,
            photo_box,
            ft.FilledButton(
                content=ft.Text(t("todo_btn_save") if is_edit else t("todo_btn_add"), size=fsc(12.5), weight=ft.FontWeight.BOLD),
                bgcolor=p["success"] if is_edit else p["primary"],
                color=contrast_text_for_bg(p["success"] if is_edit else p["primary"]),
                disabled=vm,
                width=float("inf"),
                height=sc(CONTROL_H),
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=ft.Padding.symmetric(vertical=0)),
                on_click=on_submit_todo,
            ),
        ]
        if is_edit or in_calendar:
            form_items.append(
                ft.TextButton(
                    content=ft.Text(t("todo_btn_cancel"), size=fsc(11.5), color=p["danger_text"]),
                    on_click=lambda _e: (close_calendar_form() if in_calendar else reset_todo_form(), render_active_tab(push=True)),
                )
            )
        return form_items

    def quick_task_field() -> ft.TextField:
        """A title and Enter: a task with nothing else to fill in."""
        def add(e):
            title = (e.control.value or "").strip()
            if not title or data_mgr.view_mode:
                return
            data_mgr.add_todo({"title": title})
            e.control.value = ""
            render_data_change()
            show_toast(t("todo_toast_added"), kind="ok")

        return make_textfield(hint_text=t("plan_quick_add"), disabled=data_mgr.view_mode, on_submit=add)

    def new_task(_e=None, due: str = "") -> None:
        if data_mgr.view_mode:
            return
        reset_todo_form(due=due)
        state["cal_adding"] = True
        render_active_tab(push=True)

    def build_todo_tab() -> ft.Control:
        p = pal()
        vm = data_mgr.view_mode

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
                border_radius=6,
                padding=ft.Padding.symmetric(horizontal=6, vertical=4),
                content=ft.Row(
                    [
                        toggle_mark(collapsed, p),
                        ft.Text(label, size=fsc(12), weight=ft.FontWeight.BOLD, color=p["muted"]),
                    ],
                    spacing=4,
                ),
            )

        def rename_folder(name: str):
            name_tf = make_textfield(value=name, hint_text=t("todo_ph_new_folder"))

            picked = [data_mgr.folder_color("todo", name)]
            emoji_box, emoji_grid, emoji = emoji_choice(page, p, data_mgr.folder_emoji("todo", name), t("folder_emoji"), fsc(15))
            name_tf.expand = True

            def _save(_e):
                new_name = (name_tf.value or "").strip()
                if not data_mgr.rename_todo_folder(name, new_name):
                    return
                data_mgr.set_folder_color("todo", new_name, picked[0])
                data_mgr.set_folder_emoji("todo", new_name, emoji["emoji"])
                page.pop_dialog()
                render_data_change()

            page.show_dialog(
                ft.AlertDialog(
                    modal=True,
                    bgcolor=p["surface"],
                    title=heading(ft.Icons.FOLDER_OUTLINED, ft.Text(t("todo_lbl_folder"), size=fsc(15), color=p["text"])),
                    content=ft.Container(width=320, content=ft.Column([
                        ft.Row([emoji_box, name_tf], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        emoji_grid,
                        color_picker(picked[0], lambda c: picked.__setitem__(0, c), p),
                    ], spacing=12, tight=True)),
                    actions=[
                        ft.TextButton(content=ft.Text(t("cal_cancel")), on_click=lambda _e: page.pop_dialog()),
                        ft.FilledButton(content=ft.Text(t("todo_btn_save")), bgcolor=p["primary"], color=contrast_text_for_bg(p["primary"]), on_click=_save),
                    ],
                )
            )

        def folder_header(name: str, tasks: List[Dict[str, Any]]) -> ft.Control:
            # Same design as a recurring-bill folder: +/- , name (count), total.
            collapsed = name in data_mgr.collapsed_todo_folders
            total = sum(float(x.get("amount", 0.0) or 0.0) for x in tasks)

            def _toggle(_e):
                data_mgr.toggle_todo_folder_collapsed(name)
                render_data_change()

            def _delete(_e):
                def _do(_ev):
                    page.pop_dialog()
                    data_mgr.delete_todo_folder(name)
                    render_data_change()

                ask_delete(t("todo_folder_del_title"), t("todo_folder_del_msg", name=name), _do)

            color = data_mgr.folder_color("todo", name)
            emoji = data_mgr.folder_emoji("todo", name) if name else ""
            items: List[ft.Control] = [
                toggle_mark(collapsed, p),
                ft.Text(emoji, size=fsc(14)) if emoji else
                ft.Icon(ft.Icons.FOLDER_ROUNDED if name else ft.Icons.FOLDER_OFF_OUTLINED, size=ic_sc(17), color=color or p["muted"]),
                ft.Text(f"{name or t('todo_no_folder')} ({len(tasks)})", size=fsc(12.5), weight=ft.FontWeight.BOLD, color=p["text"], expand=True),
            ]
            if total > 0:
                items.append(ft.Text(fmt_money(total), size=fsc(11), color=p["muted"]))
            if name:
                items += [
                    ft.IconButton(icon=ft.Icons.EDIT_OUTLINED, icon_size=ic_sc(15), icon_color=icon_color(ft.Icons.EDIT_OUTLINED), disabled=vm, on_click=lambda _e: rename_folder(name)),
                    ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_size=ic_sc(15), icon_color=icon_color(ft.Icons.DELETE_OUTLINE_ROUNDED), tooltip=t("todo_tip_del_folder"), disabled=vm, on_click=_delete),
                ]
            # Without a colour of its own a folder would share the task rows' look: give it a band of
            # its own (darker fill, a grey outline) so it reads as a heading, not as one more task.
            look = folder_look(color, p) if color else {
                "bgcolor": blend_hex_colors(p["surface"], p["text"], 0.07),
                "border": ft.Border.all(1.2, blend_hex_colors(p["border"], p["muted"], 0.5)),
                "border_radius": FOLDER_RADIUS,
            }
            return ft.Container(
                **look,
                padding=ft.Padding(10, 3, 8, 3),
                height=sc(36),
                ink=True,
                on_click=_toggle,
                content=ft.Row(items, spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            )

        def drop_task(task_id: int, folder: str = "", target: Optional[int] = None):
            """Dropped on a task: take its place. Dropped on a folder header: end of that folder."""
            if target is not None:
                moved = data_mgr.place_todo(task_id, target)
            else:
                moved = data_mgr.move_todo_to_folder(task_id, folder)
            if moved is not None:
                refill_todo_list()

        def movable_row(tk: Dict[str, Any]) -> ft.Control:
            if vm:
                return build_todo_row(tk)
            row = drag_task(build_todo_row(tk), tk["id"], str(tk.get("title", "")), p, auto=todo_auto)
            return drop_here(
                row,
                lambda tid, target=tk["id"]: drop_task(tid, target=target),
                p,
                side=lambda tid, target=tk["id"]: data_mgr.todo_drop_side(tid, target),
                gap=6,
                auto=todo_auto,
            )

        rows: List[ft.Control] = []
        if not data_mgr.todo_tasks and not data_mgr.todo_folders:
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
                if data_mgr.todo_folders:
                    for name, items in data_mgr.todo_folder_buckets(open_tasks):
                        rows.append(drop_here(folder_header(name, items), lambda tid, n=name: drop_task(tid, folder=n), p, auto=todo_auto))
                        if name not in data_mgr.collapsed_todo_folders:
                            rows.extend(movable_row(tk) for tk in items)
                else:
                    rows.extend(movable_row(tk) for tk in open_tasks)
            if done_tasks:
                rows.append(section_header(t("todo_done_hdr", count=len(done_tasks)), "todo_done_collapsed"))
                if not state.get("todo_done_collapsed"):
                    rows.extend(build_todo_row(tk) for tk in done_tasks)

        todo_list = ft.ListView(controls=rows, spacing=6, expand=True)
        todo_live["list"] = todo_list
        header_items: List[ft.Control] = [
            ft.Text(t("todo_tab"), size=fsc(14), weight=ft.FontWeight.BOLD, color=p["text"], expand=True),
        ]
        if pending > 0:
            header_items.append(make_pill(t("todo_pending", amount=fmt_money(pending)), p["badge_want_bg"], p["badge_want_fg"], font_size=11))
        todo_head = ft.Row(header_items, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        todo_live["head"] = todo_head
        add_row = ft.Row([
            ft.Container(quick_task_field(), expand=True),
            ft.FilledButton(content=ft.Text(t("plan_new_task"), size=fsc(12), weight=ft.FontWeight.BOLD), bgcolor=p["primary"],
                            color=contrast_text_for_bg(p["primary"]), disabled=vm, height=sc(CONTROL_H), on_click=new_task,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6))),
        ], spacing=6)
        return ft.Column(
            [
                make_card(padding=ft.Padding(14, 10, 14, 10), content=ft.Column([todo_head, add_row], spacing=8, tight=True)),
                make_card(padding=10, expand=True, content=todo_auto.wrap(todo_list)),
            ],
            spacing=8,
            expand=True,
        )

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
            state["planner_day"] = True
            render_active_tab(push=True)

        def _move_here(task_id: int, iso: str):
            if data_mgr.move_todo_to_day(task_id, date.fromisoformat(iso)) is None:
                return
            state["cal_selected"] = iso
            render_data_change()
            show_toast(t("plan_toast_moved", date=nice_date(lang, date.fromisoformat(iso))), kind="ok")

        def chip(task: Dict[str, Any]) -> ft.Control:
            done = bool(task.get("done"))
            overdue = data_mgr.is_todo_overdue(task, today)
            col = p["success"] if done else (p["danger"] if overdue else (p["warning"] if float(task.get("amount", 0) or 0) > 0 else p["primary"]))
            # An even outline keeps the corners round (a one-sided stripe drops them; clipping one round is slow).
            return ft.Container(
                bgcolor=with_alpha(col, 0.22),
                border=ft.Border.all(1, with_alpha(col, 0.8)),
                border_radius=5,
                content=ft.Container(
                    padding=ft.Padding.symmetric(horizontal=4, vertical=1),
                    content=ft.Text(
                        str(task.get("title", "")),
                        size=fsc(11),
                        weight=ft.FontWeight.W_600,
                        color=p["text"],
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                        style=ft.TextStyle(decoration=ft.TextDecoration.LINE_THROUGH) if done else None,
                    ),
                ),
            )

        bar_h = sc(17)

        def _add_range(first: str, last: str):
            # days picked by dragging: a new task over them (one day: an ordinary task on that day)
            state["cal_selected"] = first
            reset_todo_form(due=last, start=first if first != last else "")
            state["cal_adding"] = True
            render_active_tab(push=True)

        days_pick = None if vm else DayRange(page, p, _add_range)

        weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(year, month)
        # the month fills the window: what is left under the headings is shared between its weeks
        tall = max(sc(78), ((page.height or 0) - sc(265)) / len(weeks) - 4)

        def day_cell(d: Optional[date], reserve: float, room: float) -> ft.Control:
            """``reserve``: the space this week's bars take under the day number (chips go below it);
            ``room``: the bar space of the busiest week, which sets the same height for every week."""
            if d is None:
                return ft.Container(expand=True, height=max(tall, sc(58) + room), margin=2)
            iso = d.isoformat()
            tasks = [tk for tk in by_date.get(iso, []) if span_of(tk) is None]
            is_today = d == today
            is_sel = iso == sel_iso
            shown = tasks[:max(2, int((max(tall, sc(58) + room) - reserve - sc(46)) / sc(19)))]
            # Chips and bars run to the cell's edge; only the day number is inset.
            body: List[ft.Control] = [
                ft.Container(
                    padding=ft.Padding(4, 0, 0, 0),
                    alignment=ft.Alignment.CENTER_LEFT,
                    content=ft.Container(
                        content=ft.Text(
                            str(d.day),
                            size=fsc(13),
                            weight=ft.FontWeight.BOLD,
                            color=contrast_text_for_bg(p["primary"]) if is_today else (weekend_text(p) if is_weekend(d) else p["text"]),
                        ),
                        bgcolor=p["primary"] if is_today else None,
                        border_radius=6,
                        padding=ft.Padding.symmetric(horizontal=6, vertical=1),
                    ),
                )
            ]
            if reserve:
                body.append(ft.Container(height=reserve - 2))
            body.extend(chip(tk) for tk in shown)
            if len(tasks) > len(shown):
                body.append(ft.Container(padding=ft.Padding(4, 0, 0, 0), content=ft.Text(t("todo_cal_more", n=len(tasks) - len(shown)), size=fsc(10.5), color=p["text"])))
            cell = ft.Container(
                expand=True,
                height=max(tall, sc(58) + room),
                margin=2,
                bgcolor=with_alpha(p["primary"], 0.10) if is_sel else (weekend_fill(p, p["surface_alt"]) if is_weekend(d) else p["surface_alt"]),
                border=ft.Border.all(2 if is_sel else 1, p["primary"] if is_sel else p["border"]),
                border_radius=6,
                padding=ft.Padding(0, 4, 0, 4),
                ink=True,
                on_click=lambda _e, i=iso: _select(i),
                content=ft.Column(body, spacing=2, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
            )
            if not days_pick:
                return cell
            wrapper = days_pick.wrap(iso, cell)
            # a task from the list dropped on the day gets that date
            wrapper.content = drop_here(wrapper.content, lambda tid, i=iso: _move_here(tid, i), p, auto=todo_auto)
            return wrapper

        wd = SHORT_WEEKDAYS.get(lang, SHORT_WEEKDAYS["en"])
        grid: List[ft.Control] = [
            ft.Row(
                [ft.Container(expand=True, alignment=ft.Alignment.CENTER, content=ft.Text(w, size=fsc(12.5), weight=ft.FontWeight.BOLD, color=weekend_text(p) if i >= 5 else p["text"])) for i, w in enumerate(wd)],
                spacing=0,
            )
        ]
        span_colors = color_indexes(data_mgr.todo_tasks, len(SPAN_COLORS))
        # Bars stop at the month's edge. Every week gets the room of the busiest one, so the grid stays
        # even (a week with more bars no longer makes its own row taller than the rest).
        week_bars = [week_lanes(data_mgr.todo_tasks, week, 2, month=month) for week in weeks]
        room = max((span_height(lanes, hidden, bar_h) for lanes, hidden in week_bars), default=0)
        for week, (lanes, hidden) in zip(weeks, week_bars):
            reserve = span_height(lanes, hidden, bar_h)
            cells = ft.Row([day_cell(d if d.month == month else None, reserve, room) for d in week], spacing=0)
            bars = span_overlay(lanes, hidden, p, today, top=sc(30), bar_h=bar_h, size=fsc(11),
                                more=lambda n: t("todo_cal_more", n=n), colors=span_colors)
            grid.append(ft.Stack([cells, bars]) if bars else cells)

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
            content=ft.Column([nav, ft.Column(grid, spacing=4, scroll=ft.ScrollMode.AUTO, expand=True), ft.Text(t("todo_cal_hint"), size=fsc(11.5), color=p["text"])], spacing=8, expand=True),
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
            state["cal_adding"] = True
            render_active_tab(push=True)

        def _whole_list(_e):
            state["planner_day"] = False
            render_active_tab(push=True)

        day_panel = ft.Container(
            expand=True,
            content=make_card(
                padding=12,
                content=ft.Column(
                    [
                        ft.Row([
                            ft.IconButton(icon=ft.Icons.ARROW_BACK_ROUNDED, icon_size=ic_sc(17), icon_color=p["muted"],
                                          tooltip=t("plan_all_tasks"), on_click=_whole_list),
                            ft.Text(nice_date(lang, sel_dt), size=fsc(14), weight=ft.FontWeight.BOLD, color=p["text"], expand=True),
                        ], spacing=4),
                        ft.ListView(controls=day_rows, spacing=6, expand=True),
                        ft.FilledButton(
                            content=ft.Text(t("todo_cal_add"), size=fsc(12), weight=ft.FontWeight.BOLD),
                            bgcolor=p["primary"],
                            color=contrast_text_for_bg(p["primary"]),
                            disabled=vm,
                            width=float("inf"),
                            height=sc(CONTROL_H),
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6), padding=ft.Padding.symmetric(vertical=0)),
                            on_click=_add_on_day,
                        ),
                    ],
                    spacing=8,
                    expand=True,
                ),
            ),
        )
        state["cal_height"] = page.height
        cal_live.update(cal=cal_card, day=day_panel)
        return cal_card

    def build_planner_tab() -> ft.Control:
        """Tasks on the left (the list, the form, or one day), the calendar on the right."""
        p = pal()
        editing = state["editing_todo_id"] is not None
        adding = bool(state["cal_adding"]) and not data_mgr.view_mode
        build_todo_calendar_tab()
        if editing or adding or state["planner_day"]:
            todo_live["list"] = todo_live["head"] = None  # not on screen: a change redraws the page
        if editing or adding:
            left: ft.Control = make_card(
                padding=14, expand=True, border_color=p["primary"] if editing else p["border"],
                content=ft.Column(build_todo_form(in_calendar=not editing), horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                                  spacing=8, scroll=ft.ScrollMode.AUTO))
        elif state["planner_day"]:
            left = cal_live["day"]
        else:
            left = build_todo_tab()
        box = ft.Container(content=cal_live["cal"], expand=True)
        cal_live["box"] = box
        return ft.Row(
            [ft.Container(width=min(sc(390), max(300, (page.width or 1536) * 0.3)),
                          content=ft.Column([left], expand=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)), box],
            spacing=10, expand=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH)

    def build_home_tab() -> ft.Control:
        """Today: what was spent and has to be paid, what has to be done, what was eaten."""
        p = pal()
        lang = data_mgr.language
        vm = data_mgr.view_mode
        today = date.today()
        iso = today.isoformat()

        def section(title: str, rows: List[ft.Control], empty: str = "") -> ft.Control:
            body = rows or [ft.Text(empty, size=fsc(12), color=p["muted"])]
            return make_card(padding=12, content=ft.Column(
                [ft.Text(title, size=fsc(13.5), weight=ft.FontWeight.BOLD, color=p["text"]), *body],
                spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH, tight=True))

        def line(icon: str, title: str, note: str, end: ft.Control, on_click=None) -> ft.Control:
            return ft.Container(
                ink=on_click is not None, on_click=on_click, border_radius=8, padding=ft.Padding(8, 6, 6, 6),
                bgcolor=p["surface_alt"],
                content=ft.Row([
                    ft.Icon(icon, size=ic_sc(17), color=p["muted"]),
                    ft.Column([ft.Text(title, size=fsc(12.5), color=p["text"], max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                               ft.Text(note, size=fsc(10.5), color=p["muted"], max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)],
                              spacing=0, tight=True, expand=True),
                    end,
                ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER))

        def money_text(value: float) -> ft.Text:
            return ft.Text(fmt_money(value), size=fsc(12.5), weight=ft.FontWeight.BOLD, color=p["text"])

        # --- money ---
        def edit_entry(item: Dict[str, Any]):
            switch_tab(0)
            load_entry_for_edit(item)

        spent = [e for e in data_mgr.entries if str(e.get("date", "")) == iso and e.get("recurring_id") is None]
        spent_rows = [
            line(CATEGORY_ICONS.get(str(e.get("category", "Other")), ft.Icons.RECEIPT_LONG_OUTLINED), str(e.get("description", "")),
                 tr_category(lang, str(e.get("category", "Other"))), money_text(entry_amount(e)),
                 None if data_mgr.entries_locked else (lambda _e, it=e: edit_entry(it)))
            for e in spent
        ]

        def mark_paid(entry_id: int):
            if vm:
                return
            data_mgr.toggle_recurring_entry_paid(entry_id)
            render_data_change()

        unpaid = sorted((e for e in data_mgr.entries if e.get("recurring_id") is not None and not e.get("paid")),
                        key=lambda e: str(e.get("date", "")))
        coming_rows = [
            line(ft.Icons.AUTORENEW_ROUNDED, str(e.get("description", "")),
                 f"{nice_date(lang, e.get('date', ''))} · {fmt_money(entry_amount(e))}",
                 ft.OutlinedButton(content=ft.Text(t("home_mark_paid"), size=fsc(11)), disabled=vm,
                                   on_click=lambda _e, i=e["id"]: mark_paid(i)))
            for e in unpaid[:6]
        ]
        if len(unpaid) > 6:
            coming_rows.append(ft.TextButton(content=ft.Text(t("todo_cal_more", n=len(unpaid) - 6), size=fsc(11.5)),
                                             on_click=lambda _e: switch_tab(0)))
        money_col: List[ft.Control] = [
            section(t("home_spent_today"), spent_rows, t("home_spent_none")),
            ft.FilledButton(content=titled(ft.Icons.ADD_ROUNDED, ft.Text(t("form_add_entry"), size=fsc(12), weight=ft.FontWeight.BOLD), ic_sc(16)),
                            bgcolor=p["primary"], color=contrast_text_for_bg(p["primary"]), disabled=data_mgr.entries_locked,
                            height=sc(CONTROL_H), on_click=open_new_entry, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6))),
            section(t("home_coming_up"), coming_rows, t("home_coming_none")),
        ]

        # --- tasks ---
        by_date = data_mgr.todo_tasks_by_date()
        overdue = sorted((tk for tk in data_mgr.todo_tasks if data_mgr.is_todo_overdue(tk, today)), key=lambda tk: str(tk.get("due_date")))
        seen = {tk["id"] for tk in overdue}
        due_today = [tk for tk in by_date.get(iso, []) if tk["id"] not in seen]
        seen |= {tk["id"] for tk in due_today}
        coming: List[ft.Control] = []
        for ahead in range(1, 8):
            day = today + timedelta(days=ahead)
            for tk in by_date.get(day.isoformat(), []):
                if tk["id"] in seen or tk.get("done"):
                    continue
                seen.add(tk["id"])
                coming.append(line(ft.Icons.EVENT_OUTLINED, str(tk.get("title", "")), nice_date(lang, day), ft.Container(),
                                   None if vm else (lambda _e, task=tk: load_todo_for_edit(task))))
        task_col: List[ft.Control] = [
            section(t("home_tasks_today"), [build_todo_row(tk) for tk in [*overdue, *due_today]], t("home_tasks_none")),
            quick_today_field(),
            section(t("home_next_7"), coming, t("home_next_none")),
        ]

        # --- food and what is owed ---
        food_col: List[ft.Control] = []
        if food.enabled:
            food_col += build_food_view(page, data_mgr, food, "glance", p=p, t=t, on_changed=render_data_change, mobile=False, size=fsc).controls
        waiting = owed(data_mgr)
        if waiting:
            rows = [
                line(ft.Icons.FOLDER_SPECIAL_OUTLINED, project["name"], t("home_owed_count", n=waiting[project["share"]["trip"]]),
                     ft.OutlinedButton(content=ft.Text(t("home_open"), size=fsc(11)),
                                       on_click=lambda _e, pid=project["id"]: open_project_view_dialog(pid)))
                for project in data_mgr.projects
                if project.get("share") and project["share"].get("trip") in waiting
            ]
            food_col.append(section(t("home_you_owe"), rows))

        def column(items: List[ft.Control]) -> ft.Column:
            return ft.Column(items, spacing=10, expand=True, scroll=ft.ScrollMode.AUTO,
                             horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        return ft.Row([column(money_col), column(task_col), *([column(food_col)] if food_col else [])],
                      spacing=12, expand=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH)

    def quick_today_field() -> ft.TextField:
        def add(e):
            title = (e.control.value or "").strip()
            if not title or data_mgr.view_mode:
                return
            data_mgr.add_todo({"title": title, "due_date": date.today().isoformat()})
            render_data_change()
            show_toast(t("todo_toast_added"), kind="ok")

        return make_textfield(hint_text=t("home_quick_add"), disabled=data_mgr.view_mode, on_submit=add)

    # --- Render & Shell Assembly ---

    def build_tab_by_index(idx: int, summary: Optional[Dict[str, Any]] = None) -> ft.Control:
        if idx == IDX_HOME:
            return build_home_tab()
        if idx == 0:
            return build_transactions_tab()
        if idx == 3:
            return build_goals_tab(summary=summary)
        if idx == IDX_TODO:
            return build_planner_tab()
        if idx in FOOD_VIEWS:
            return build_food_view(page, data_mgr, food, FOOD_VIEWS[idx], p=pal(), t=t, on_changed=render_data_change, mobile=False, size=fsc)
        return build_analytics_tab(summary=summary)

    def render_active_tab(summary: Optional[Dict[str, Any]] = None, push: bool = False):
        idx = state["active_tab"]
        slot = tab_slots[idx]
        old = dict(rec_live)
        view = build_tab_by_index(idx, summary=summary)
        bills = idx == 0 and state["money_view"] == "bills"
        if (bills and drawn.get(0) == "bills" and slot.content is not None and old
                and len(slot.content.controls) == len(view.controls) == 2):
            # the list of bills stays where it was scrolled: it is refilled, and the right side swapped
            fresh = dict(rec_live)
            slot.content.controls[1].content = view.controls[1].content
            old["list"].controls = list(fresh["list"].controls)
            old["right"].controls = [*fresh["right"].controls[:-1], old["list"]]
            rec_live.update(right=old["right"], list=old["list"])
        elif idx in (0, 4, IDX_TODO) or not keep_scroll(slot.content, view):
            slot.content = view
        drawn[idx] = "bills" if bills else ""
        tab_versions[idx] = state["data_version"]
        if push:
            try:
                slot.update()
            except Exception:
                page.update()

    def announce_new_period(old_m: str, new_m: str):
        """Payday passed and a new period started by itself: ask whether the salary stayed the same."""
        if salary_check.wanted(data_mgr):
            salary_check.ask_after_rollover(page, pal(), t, data_mgr, old_m, new_m, render_all, fs=fsc)
        else:
            show_toast(t("dlg_new_month_title") + f": {old_m} → {new_m}", kind="info", duration_sec=5.0)

    def refresh_rec_view() -> None:
        """The bill form or the list of bills changed: draw Money again, scrolled as it was."""
        render_active_tab(push=True)

    def render_data_change():
        _render_data_change()


    def _render_data_change():
        if data_mgr.rollover_notice:  # payday passed while the app was open
            old_m, new_m = data_mgr.rollover_notice
            data_mgr.rollover_notice = None
            render_all()
            announce_new_period(old_m, new_m)
            return
        state["data_version"] += 1
        s = data_mgr.compute_summary()
        render_sidebar(summary=s)
        render_section_switch()
        try:
            section_switch_slot.update()
        except Exception:
            pass
        idx = state["active_tab"]
        render_active_tab(summary=s, push=False)
        try:
            sidebar_container.update()
            tab_slots[idx].update()
        except Exception:
            page.update()

    def render_all():
        food.reload()  # a restored backup replaces the file
        tell_set_aside(page, food, t)
        if state["active_tab"] in FOOD_VIEWS and not food.enabled:
            state["active_tab"] = IDX_HOME
        state["data_version"] += 1
        active_idx = state["active_tab"]
        for i, slot in enumerate(tab_slots):
            slot.visible = i == active_idx
            if i != active_idx:
                slot.content = None
                tab_versions[i] = -1
        s = data_mgr.compute_summary()
        sidebar_container.visible = kpi_visible()
        top_bar_slot.content = build_top_bar()
        build_view_banner()
        render_sidebar(summary=s)
        render_section_switch()
        render_active_tab(summary=s, push=False)
        page.update()

    # Global Keyboard Shortcuts (Ctrl+F, Ctrl+S, Ctrl++/-/0, Esc)
    def lock_now() -> None:
        extra = [ft.TextButton(content=ft.Text(t("users_switch")), on_click=lambda _e: users_ui.open_switcher(page, pal(), t))
                 ] if users_ui.several(page) else []
        controller = getattr(page, "_budget_sync", None)
        check = controller.engine.password_is_right if controller and controller.engine.account else None
        app_lock.show_lock(page, data_mgr.base_dir, t, pal(), extra, check)

    minimised_at = [0.0]

    def on_window_event(e) -> None:
        kind = str(getattr(e, "type", "")).lower()
        if "minimize" in kind:
            minimised_at[0] = time.monotonic()
        elif "restore" in kind and minimised_at[0]:
            if time.monotonic() - minimised_at[0] >= app_lock.RELOCK_AFTER:
                lock_now()
            minimised_at[0] = 0.0

    page.window.on_event = on_window_event

    async def on_keyboard_event(e: ft.KeyboardEvent):
        if app_lock.locked(page):
            return  # no shortcuts behind the lock
        key_u = (e.key or "").upper()
        if e.ctrl and key_u == "L":
            lock_now()
            return
        if e.ctrl:
            if key_u == "S":
                do_manual_save()
            elif key_u == "N":
                open_new_entry()
            elif key_u == "F":
                if state["active_tab"] != 0:
                    switch_tab(0)
                if state["money_view"] == "bills" or "search" in data_mgr.hidden_panels:
                    if "search" in data_mgr.hidden_panels:
                        data_mgr.toggle_panel("search")
                    state["money_view"] = "ledger"
                    render_active_tab(push=True)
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
            if (state["active_tab"] == 0 and state.get("tx_panel") in ("form", "bill") and state["editing_entry_id"] is None
                    and state["editing_rec_id"] is None):
                close_entry_panel()
                return
            changed = False
            if state["editing_entry_id"] is not None:
                state["tx_panel"] = "overview"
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

    def on_window_resize(_e):
        if state["active_tab"] in (0, 3) and (is_narrow() != state.get("narrow") or (state["active_tab"] == 0 and (side_panel_fits() != state["has_side"] or wide_screen() != state.get("wide")))):
            render_active_tab(push=True)
        elif state["active_tab"] == IDX_TODO and abs((page.height or 0) - (state.get("cal_height") or 0)) > 20:
            render_active_tab(push=True)

    page.on_resize = on_window_resize

    def on_brightness_change(_e):
        if data_mgr.theme_mode == "System":
            apply_page_theme()
            render_all()

    page.on_platform_brightness_change = on_brightness_change

    # Mount Root Layout
    apply_page_theme()
    workspace = ft.Column(
        [top_bar_slot, view_banner_slot, sidebar_container, tab_stack],
        spacing=0,
        expand=True,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
    root = ft.Row(
        [section_switch_slot, workspace],
        spacing=0,
        expand=True,
        vertical_alignment=ft.CrossAxisAlignment.STRETCH,
    )
    page.add(root)
    # open where the app was closed (render_all steps back from Food if it has been switched off since)
    place = load_place(data_mgr.base_dir)
    valid = range(len(tab_slots))
    for section, idx in (place.get("section_tab") or {}).items():
        if section in state["section_tab"] and idx in valid:
            state["section_tab"][section] = MERGED.get(idx, idx)
    if place.get("tab") in valid:
        state["active_tab"] = MERGED.get(place["tab"], place["tab"])
    render_all()


    # Startup notices / onboarding
    attach(page, data_mgr, t, show_toast, render_all, reminder_actions)
    tell_set_aside(page, food, t)
    if data_mgr.damaged:
        return
    onboarding_open = [not data_mgr.onboarding_completed]

    def after_sync():
        if onboarding_open[0] and data_mgr.onboarding_completed:
            onboarding_open[0] = False
            page.pop_dialog()  # signed in from the first-start screen
        apply_page_theme()
        render_all()

    controller = sync_ui.start(page, data_mgr, t, after_sync, palette=pal)
    controller.on_shared = lambda lines: show_toast("\n".join(lines[:4]), kind="info", duration_sec=6)
    if controller.signed_in:
        render_all()  # show the top bar button
    if not data_mgr.onboarding_completed:
        open_onboarding_dialog()
        return
    if not getattr(page, "_budget_switched", False):
        page.run_task(notify_if_update, page, pal(), t, mobile=False, fs=fsc)
    if data_mgr.rollover_notice:
        old_m, new_m = data_mgr.rollover_notice
        data_mgr.rollover_notice = None
        announce_new_period(old_m, new_m)
    page._budget_locked = False  # a rebuilt app (another user) starts afresh
    lock_now()  # last, so it lies over anything that popped up while opening


if __name__ == "__main__":
    ft.run(
        main,
        assets_dir=os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets"),
    )
