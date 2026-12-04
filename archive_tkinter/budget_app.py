import calendar
import copy
import csv
from datetime import date, datetime, timedelta
from functools import lru_cache
import json
import os
import re
import shutil
import sys
import time
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk

from budget_data_manager import (
    SAVINGS_HORIZONS,
    SAVINGS_SOURCES,
    compute_savings_stats,
    compute_year_analytics,
    months_to_target,
    period_base_salary,
    period_carryover,
    project_savings_growth,
    sum_extra_incomes,
)
from translations import (
    COOLDOWN_HOURS_ORDER,
    FULL_MONTHS,
    INCOME_TAGS,
    LABEL_TO_LANG,
    LANGUAGE_LABELS,
    LANGUAGES,
    SHORT_MONTHS,
    SHORT_WEEKDAYS,
    canon_category,
    canon_cooldown,
    canon_income_tag,
    canon_necessity,
    canon_savings_source,
    canon_sort,
    canon_theme,
    canon_type,
    format_short_date,
    normalize_lang,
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

# --- Configuration & Constants ---
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
    _RESOURCE_DIR = getattr(sys, "_MEIPASS", BASE_DIR)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    _RESOURCE_DIR = BASE_DIR
LEGACY_DATA_FILE = os.path.join(BASE_DIR, "budget_data.json")
CONFIG_FILE = os.path.join(BASE_DIR, "budget_config.json")
MONTHLY_DIR = os.path.join(BASE_DIR, "monthly_data")
BACKUP_DIR = os.path.join(BASE_DIR, "backups")
ASSETS_DIR = os.path.join(_RESOURCE_DIR, "assets")
MAX_ROLLING_BACKUPS = 5
MONTH_FILE_RE = re.compile(r"^budget_(\d{4}-\d{2}(?:-\d{2})?)\.json$")
MONTH_KEY_RE = re.compile(r"^\d{4}-\d{2}(?:-\d{2})?$")
WORK_HOURS_PER_MONTH = 168.0
WORK_HOURS_PER_DAY = 8.0
WORK_HOURS_MODES = ("auto", "manual")
DEFAULT_SALARY_DAY = 1


def _normalize_salary_day(val) -> int:
    try:
        d = int(val)
    except (TypeError, ValueError):
        return DEFAULT_SALARY_DAY
    return max(1, min(31, d))


def _clamped_payday(year: int, month: int, salary_day: int) -> date:
    sd = _normalize_salary_day(salary_day)
    last = calendar.monthrange(year, month)[1]
    return date(year, month, min(sd, last))


def _add_months_payday(ref_date: date, months: int, salary_day: int) -> date:
    total = (ref_date.year * 12 + (ref_date.month - 1)) + months
    ny, nm0 = divmod(total, 12)
    return _clamped_payday(ny, nm0 + 1, salary_day)


def _next_payday_after(ref_date: date, salary_day: int) -> date:
    """Return the first payday strictly after ref_date (used for first-start partial period)."""
    sd = _normalize_salary_day(salary_day)
    cand = _clamped_payday(ref_date.year, ref_date.month, sd)
    if cand > ref_date:
        return cand
    return _add_months_payday(date(ref_date.year, ref_date.month, 1), 1, sd)


def _period_bounds_for_date(ref_date: date, salary_day: int):
    """Return (period_start, period_end, planned_next_payday) ending the day before next payday."""
    sd = _normalize_salary_day(salary_day)
    this_pd = _clamped_payday(ref_date.year, ref_date.month, sd)
    if ref_date >= this_pd:
        p_start = this_pd
        planned_next = _add_months_payday(this_pd, 1, sd)
    else:
        p_start = _add_months_payday(this_pd, -1, sd)
        planned_next = this_pd
    p_end = planned_next - timedelta(days=1)
    return p_start, p_end, planned_next


def _period_key_for_start(start_dt: date, salary_day: int = DEFAULT_SALARY_DAY, is_early: bool = False) -> str:
    if _normalize_salary_day(salary_day) == 1 and start_dt.day == 1 and not is_early:
        return start_dt.strftime("%Y-%m")
    return start_dt.isoformat()


def _is_full_calendar_month(start_dt: date, end_dt: date) -> bool:
    return (
        start_dt.day == 1
        and start_dt.year == end_dt.year
        and start_dt.month == end_dt.month
        and end_dt.day == calendar.monthrange(start_dt.year, start_dt.month)[1]
    )


def _format_period_label(start_dt: date, end_dt: date, lang: str = "en", compact: bool = False) -> str:
    if _is_full_calendar_month(start_dt, end_dt):
        return start_dt.strftime("%Y-%m")
    if compact:
        return f"{format_short_date(lang, start_dt, False)} – {format_short_date(lang, end_dt, False)}"
    if start_dt.year != end_dt.year:
        return f"{format_short_date(lang, start_dt, True)} – {format_short_date(lang, end_dt, True)}"
    return f"{format_short_date(lang, start_dt, False)} – {format_short_date(lang, end_dt, True)}"


def _workday_month_for_period(month_key=None, period_start=None, period_end=None, planned_next_payday=None) -> str:
    if period_start is not None and period_end is not None:
        if period_start.year == period_end.year and period_start.month == period_end.month:
            return period_start.strftime("%Y-%m")
        if planned_next_payday is not None:
            return _add_months_payday(planned_next_payday, -1, 1).strftime("%Y-%m")
        return period_start.strftime("%Y-%m")
    if isinstance(month_key, str) and MONTH_KEY_RE.match(month_key.strip()):
        return month_key.strip()[:7]
    return date.today().strftime("%Y-%m")


def _count_month_workdays(month_key=None) -> int:
    """Count Monday–Friday weekdays in the given YYYY-MM (or YYYY-MM-DD's month)."""
    today = date.today()
    year, month = today.year, today.month
    if isinstance(month_key, str) and MONTH_KEY_RE.match(month_key.strip()):
        try:
            ym = month_key.strip()[:7]
            y_s, m_s = ym.split("-")
            y_i, m_i = int(y_s), int(m_s)
            if 1 <= m_i <= 12 and 1900 <= y_i <= 9999:
                year, month = y_i, m_i
        except ValueError:
            pass
    _, days_in_month = calendar.monthrange(year, month)
    return sum(1 for d in range(1, days_in_month + 1) if date(year, month, d).weekday() < 5)


def _calc_auto_work_hours(month_key=None) -> float:
    """Calculate automatic monthly work hours as (Mon–Fri weekdays in month) * 8h."""
    return float(_count_month_workdays(month_key) * WORK_HOURS_PER_DAY)


def _asset_path(filename: str) -> str:
    """Resolve a bundled asset path (works both from source and PyInstaller --onefile)."""
    candidate = os.path.join(ASSETS_DIR, filename)
    if os.path.exists(candidate):
        return candidate
    return os.path.join(BASE_DIR, "assets", filename)


def _load_pil_image(filename: str):
    """Load an RGBA Pillow Image from assets, or return None if unavailable."""
    path = _asset_path(filename)
    if not os.path.exists(path):
        return None
    try:
        from PIL import Image
        return Image.open(path).convert("RGBA")
    except Exception:
        return None


def _apply_window_icon(win) -> None:
    """Apply the custom square Budget Tracker icon to a Tk/CTk window and taskbar."""
    ico_path = _asset_path("app_icon.ico")
    png_path = _asset_path("icon.png")

    def _set_icons():
        try:
            if not win.winfo_exists():
                return
        except Exception:
            return
        if sys.platform == "win32" and os.path.exists(ico_path):
            try:
                win.iconbitmap(default=ico_path)
            except Exception:
                try:
                    win.iconbitmap(ico_path)
                except Exception:
                    pass
        if os.path.exists(png_path):
            try:
                from PIL import Image, ImageTk
                img = Image.open(png_path).convert("RGBA")
                photo_lg = ImageTk.PhotoImage(img.resize((64, 64), Image.Resampling.LANCZOS))
                photo_sm = ImageTk.PhotoImage(img.resize((32, 32), Image.Resampling.LANCZOS))
                win._app_icon_photos = (photo_lg, photo_sm)
                win.iconphoto(True, photo_lg, photo_sm)
            except Exception:
                pass

    _set_icons()
    # CustomTkinter sets its own default icon ~200ms after init; re-apply right after.
    try:
        win.after(250, _set_icons)
    except Exception:
        pass

# Rendering & Performance Tuning
TRANS_SYNC_BATCH = 12
TRANS_CHUNK_SIZE = 12
MAX_TRANS_POOL = 120
REC_SYNC_BATCH = 10
REC_CHUNK_SIZE = 10
SAV_SYNC_BATCH = 12
SAV_CHUNK_SIZE = 12
IMPULSE_SYNC_BATCH = 10
IMPULSE_CHUNK_SIZE = 10
SEARCH_DEBOUNCE_MS = 120

CATEGORIES = [
    "Food",
    "Gaming",
    "Housing",
    "Utilities",
    "Subscriptions",
    "Transport",
    "Shopping",
    "Entertainment",
    "Health",
    "Education",
    "Other",
]
EXPENSE_TYPES = ["Everyday Expense", "Monthly Bill"]
DEFAULT_SIDEBAR_CARD_ORDER = [
    "salary",
    "spent",
    "balance",
    "savings",
    "daily",
    "burn",
    "want",
    "resisted",
]
UNGROUPED_REC_GROUP_KEY = "__ungrouped__"


def _normalize_sidebar_card_order(order):
    valid = set(DEFAULT_SIDEBAR_CARD_ORDER)
    result = []
    if isinstance(order, list):
        for k in order:
            if k in valid and k not in result:
                result.append(k)
    for k in DEFAULT_SIDEBAR_CARD_ORDER:
        if k not in result:
            result.append(k)
    return result


MIN_SIDEBAR_CARD_HEIGHT = 64
MAX_SIDEBAR_CARD_HEIGHT = 260
COMPACT_SIDEBAR_CARD_THRESHOLD = 78

UI_SCALE_MIN = 0.75
UI_SCALE_MAX = 1.50
UI_SCALE_STEP = 0.05
UI_SCALE_DEFAULT = 1.0


def _normalize_ui_scale(val):
    try:
        s = float(val)
    except (TypeError, ValueError):
        return UI_SCALE_DEFAULT
    s = max(UI_SCALE_MIN, min(UI_SCALE_MAX, s))
    # Snap to nearest 0.05 step to prevent float drift (e.g. 1.1500000000000001)
    return round(round(s / UI_SCALE_STEP) * UI_SCALE_STEP, 2)


def _normalize_sidebar_card_heights(raw):
    valid = set(DEFAULT_SIDEBAR_CARD_ORDER)
    out = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            if k in valid:
                try:
                    h = int(round(float(v)))
                except (TypeError, ValueError):
                    continue
                out[k] = max(MIN_SIDEBAR_CARD_HEIGHT, min(MAX_SIDEBAR_CARD_HEIGHT, h))
    return out
NECESSITY_LEVELS = ["Essential", "Unnecessary"]
COOLDOWN_OPTIONS = {
    "24 Hours": 24,
    "48 Hours": 48,
    "72 Hours": 72,
    "7 Days": 168,
}
CURRENCIES = ["€", "$", "£", "¥", "zł", "CHF", "C$", "A$"]
CHART_COLORS = [
    "#6366F1",  # Indigo
    "#10B981",  # Emerald
    "#F59E0B",  # Amber
    "#F43F5E",  # Rose
    "#8B5CF6",  # Violet
    "#0EA5E9",  # Sky
    "#14B8A6",  # Teal
    "#EC4899",  # Pink
    "#F97316",  # Orange
    "#84CC16",  # Lime
    "#06B6D4",  # Cyan
]

# Cohesive Dual-Mode (Light, Dark) UI Palette
UI_THEME = {
    "bg": ("#F1F5F9", "#0F172A"),
    "surface": ("#FFFFFF", "#1E293B"),
    "surface_alt": ("#F8FAFC", "#162032"),
    "surface_hover": ("#F1F5F9", "#273549"),
    "border": ("#E2E8F0", "#334155"),
    "border_strong": ("#CBD5E1", "#475569"),
    "text": ("#0F172A", "#F1F5F9"),
    "muted": ("#64748B", "#94A3B8"),
    "primary": ("#4F46E5", "#6366F1"),
    "primary_hover": ("#4338CA", "#4F46E5"),
    "secondary": ("#E2E8F0", "#334155"),
    "secondary_hover": ("#CBD5E1", "#475569"),
    "secondary_text": ("#1E293B", "#F1F5F9"),
    "entry_bg": ("#F8FAFC", "#0F172A"),
    "entry_border": ("#CBD5E1", "#334155"),
    "option_bg": ("#F1F5F9", "#273549"),
    "option_btn": ("#E2E8F0", "#334155"),
    "option_btn_hover": ("#CBD5E1", "#475569"),
    "seg_bg": ("#E2E8F0", "#0F172A"),
    "seg_unselected": ("#E2E8F0", "#0F172A"),
    "seg_unselected_hover": ("#CBD5E1", "#1E293B"),
    "progress_track": ("#E2E8F0", "#334155"),
    "success": ("#059669", "#10B981"),
    "success_hover": ("#047857", "#059669"),
    "teal": ("#0D9488", "#0F766E"),
    "teal_hover": ("#0F766E", "#115E59"),
    "warning": ("#D97706", "#F59E0B"),
    "warning_btn": ("#D97706", "#B45309"),
    "warning_btn_hover": ("#B45309", "#92400E"),
    "danger": ("#E11D48", "#F43F5E"),
    "danger_hover": ("#BE123C", "#E11D48"),
    "ghost_hover": ("#E2E8F0", "#334155"),
    "rec_bg": ("#F5F3FF", "#231B3E"),
    "rec_border": ("#A78BFA", "#7C3AED"),
    "rec_accent": ("#6D28D9", "#C4B5FD"),
    "rec_paid_bg": ("#ECFDF5", "#0B2922"),
    "rec_paid_border": ("#34D399", "#059669"),
    "rec_paid_accent": ("#047857", "#6EE7B7"),
    "btn_paid_bg": ("#D1FAE5", "#065F46"),
    "btn_paid_hover": ("#A7F3D0", "#047857"),
    "btn_paid_fg": ("#065F46", "#A7F3D0"),
    "btn_unpaid_bg": ("#EDE9FE", "#3B1F7A"),
    "btn_unpaid_hover": ("#DDD6FE", "#4C1D95"),
    "btn_unpaid_fg": ("#6D28D9", "#DDD6FE"),
    # Soft pill badges
    "badge_want_bg": ("#FEF3C7", "#451A03"),
    "badge_want_fg": ("#B45309", "#FBBF24"),
    "badge_need_bg": ("#F1F5F9", "#334155"),
    "badge_need_fg": ("#475569", "#CBD5E1"),
    "badge_rec_bg": ("#EDE9FE", "#3B1F7A"),
    "badge_rec_fg": ("#6D28D9", "#DDD6FE"),
    "badge_bill_bg": ("#DBEAFE", "#172554"),
    "badge_bill_fg": ("#1D4ED8", "#93C5FD"),
    "badge_day_bg": ("#D1FAE5", "#064E3B"),
    "badge_day_fg": ("#047857", "#6EE7B7"),
    # Preset chips
    "chip_want_bg": ("#FFFBEB", "#3B2309"),
    "chip_want_hover": ("#FEF3C7", "#52300C"),
    "chip_want_fg": ("#92400E", "#FDE68A"),
    "chip_want_border": ("#FDE68A", "#78350F"),
    "chip_need_bg": ("#EEF2FF", "#1E293B"),
    "chip_need_hover": ("#E0E7FF", "#334155"),
    "chip_need_fg": ("#3730A3", "#C7D2FE"),
    "chip_need_border": ("#C7D2FE", "#475569"),
    # Toast pills
    "toast_ok_bg": ("#DCFCE7", "#064E3B"),
    "toast_ok_fg": ("#166534", "#A7F3D0"),
    "toast_info_bg": ("#E0E7FF", "#1E1B4B"),
    "toast_info_fg": ("#3730A3", "#C7D2FE"),
    "toast_warn_bg": ("#FEF3C7", "#451A03"),
    "toast_warn_fg": ("#92400E", "#FDE68A"),
}

BASE_UI_THEME = copy.deepcopy(UI_THEME)


_SOFT_LIGHT_SEMANTICS = {
    "success": ("#2C7A5B", "#10B981"),
    "success_hover": ("#23634A", "#059669"),
    "teal": ("#2A7B76", "#0F766E"),
    "teal_hover": ("#22635F", "#115E59"),
    "warning": ("#B06A22", "#F59E0B"),
    "warning_btn": ("#B06A22", "#B45309"),
    "warning_btn_hover": ("#945619", "#92400E"),
    "danger": ("#B83B54", "#F43F5E"),
    "danger_hover": ("#9B2E44", "#E11D48"),
    "rec_bg": ("#E3DDF0", "#231B3E"),
    "rec_border": ("#9D8AC4", "#7C3AED"),
    "rec_accent": ("#5B3E90", "#C4B5FD"),
    "rec_paid_bg": ("#D8EAE2", "#0B2922"),
    "rec_paid_border": ("#6CA890", "#059669"),
    "rec_paid_accent": ("#23634A", "#6EE7B7"),
    "btn_paid_bg": ("#CBE3D7", "#065F46"),
    "btn_paid_hover": ("#B7D6C7", "#047857"),
    "btn_paid_fg": ("#1E543F", "#A7F3D0"),
    "btn_unpaid_bg": ("#DDD5EB", "#3B1F7A"),
    "btn_unpaid_hover": ("#CEC3E2", "#4C1D95"),
    "btn_unpaid_fg": ("#533686", "#DDD6FE"),
    "badge_want_bg": ("#EAE0C8", "#451A03"),
    "badge_want_fg": ("#8A541A", "#FBBF24"),
    "badge_need_bg": ("#DCE2E8", "#334155"),
    "badge_need_fg": ("#455464", "#CBD5E1"),
    "badge_rec_bg": ("#DDD5EB", "#3B1F7A"),
    "badge_rec_fg": ("#533686", "#DDD6FE"),
    "badge_bill_bg": ("#D2DFEE", "#172554"),
    "badge_bill_fg": ("#295182", "#93C5FD"),
    "badge_day_bg": ("#CCE3D8", "#064E3B"),
    "badge_day_fg": ("#215E46", "#6EE7B7"),
    "chip_want_bg": ("#EDE4D0", "#3B2309"),
    "chip_want_hover": ("#E4D7BC", "#52300C"),
    "chip_want_fg": ("#7D4B19", "#FDE68A"),
    "chip_want_border": ("#D1BE96", "#78350F"),
    "toast_ok_bg": ("#CDE3D8", "#064E3B"),
    "toast_ok_fg": ("#1E543F", "#A7F3D0"),
    "toast_warn_bg": ("#EAE0C8", "#451A03"),
    "toast_warn_fg": ("#7D4B19", "#FDE68A"),
}


def _make_theme_palette(overrides, soft_light=False):
    pal = copy.deepcopy(BASE_UI_THEME)
    if soft_light:
        pal.update(_SOFT_LIGHT_SEMANTICS)
    pal.update(overrides)
    return pal


COLOR_THEME_ORDER = [
    "classic",
    "mint_light",
    "peach_light",
    "sky_light",
    "lavender_light",
    "rose_dark",
    "gold_dark",
]

LEGACY_THEME_ALIASES = {
    "ocean_dark": "sky_light",
    "forest_dark": "mint_light",
}

COLOR_THEMES = {
    "classic": {
        "label_key": "theme_classic",
        "default_appearance": "System",
        "swatches": ("#F1F5F9", "#4F46E5", "#1E293B"),
        "palette": copy.deepcopy(BASE_UI_THEME),
    },
    "mint_light": {
        "label_key": "theme_mint_light",
        "default_appearance": "Light",
        "swatches": ("#DCE7E1", "#2B7A62", "#5C9A86"),
        "palette": _make_theme_palette(
            {
                "bg": ("#DCE7E1", "#081A14"),
                "surface": ("#E8F0EC", "#102820"),
                "surface_alt": ("#E1EBE6", "#0C2019"),
                "surface_hover": ("#D2E0D8", "#18382C"),
                "border": ("#BACDC3", "#1F4436"),
                "border_strong": ("#9BB6A8", "#2E5E4B"),
                "text": ("#1B352C", "#ECFDF5"),
                "muted": ("#516B60", "#86B8A3"),
                "primary": ("#2B7A62", "#10B981"),
                "primary_hover": ("#22634F", "#059669"),
                "secondary": ("#CEE0D7", "#1F4436"),
                "secondary_hover": ("#BDD3C8", "#2E5E4B"),
                "secondary_text": ("#1E4035", "#ECFDF5"),
                "entry_bg": ("#EEF4F1", "#081A14"),
                "entry_border": ("#AEC3B8", "#1F4436"),
                "option_bg": ("#DFEBE4", "#18382C"),
                "option_btn": ("#C9DCD2", "#1F4436"),
                "option_btn_hover": ("#B5CEC1", "#2E5E4B"),
                "seg_bg": ("#CFDCD5", "#081A14"),
                "seg_unselected": ("#CFDCD5", "#081A14"),
                "seg_unselected_hover": ("#C0D2C9", "#102820"),
                "progress_track": ("#C9DCD2", "#1F4436"),
                "ghost_hover": ("#CFDCD5", "#1F4436"),
                "chip_need_bg": ("#D8E7DF", "#133025"),
                "chip_need_hover": ("#C8DDD2", "#1D4637"),
                "chip_need_fg": ("#1E5242", "#A7F3D0"),
                "chip_need_border": ("#A7C3B5", "#2E5E4B"),
                "toast_info_bg": ("#CEE3D8", "#064E3B"),
                "toast_info_fg": ("#1E5242", "#A7F3D0"),
            },
            soft_light=True,
        ),
    },
    "peach_light": {
        "label_key": "theme_peach_light",
        "default_appearance": "Light",
        "swatches": ("#EAE0D7", "#B85D34", "#C98952"),
        "palette": _make_theme_palette(
            {
                "bg": ("#EAE0D7", "#1C120D"),
                "surface": ("#F3ECE6", "#2B1B14"),
                "surface_alt": ("#EEE5DD", "#231610"),
                "surface_hover": ("#E2D4C8", "#3B261C"),
                "border": ("#D1BFB0", "#4E3326"),
                "border_strong": ("#BDA490", "#694534"),
                "text": ("#3A2419", "#FFF7ED"),
                "muted": ("#735A4C", "#C9A28A"),
                "primary": ("#B85D34", "#F97316"),
                "primary_hover": ("#9C4C28", "#EA580C"),
                "secondary": ("#E0D0C2", "#4E3326"),
                "secondary_hover": ("#D3BEA9", "#694534"),
                "secondary_text": ("#462617", "#FFF7ED"),
                "entry_bg": ("#F6F0EB", "#1C120D"),
                "entry_border": ("#C7B2A0", "#4E3326"),
                "option_bg": ("#ECE2D9", "#3B261C"),
                "option_btn": ("#DDD0C3", "#4E3326"),
                "option_btn_hover": ("#CEBDAE", "#694534"),
                "seg_bg": ("#DFCFC1", "#1C120D"),
                "seg_unselected": ("#DFCFC1", "#1C120D"),
                "seg_unselected_hover": ("#D2BFAF", "#2B1B14"),
                "progress_track": ("#DDD0C3", "#4E3326"),
                "ghost_hover": ("#DFCFC1", "#4E3326"),
                "chip_need_bg": ("#E8D9CC", "#352117"),
                "chip_need_hover": ("#DDC9B8", "#4B3022"),
                "chip_need_fg": ("#7C3A1E", "#FDBA74"),
                "chip_need_border": ("#C8AE98", "#694534"),
                "toast_info_bg": ("#E5D2C2", "#431407"),
                "toast_info_fg": ("#7C3A1E", "#FDBA74"),
            },
            soft_light=True,
        ),
    },
    "sky_light": {
        "label_key": "theme_sky_light",
        "default_appearance": "Light",
        "swatches": ("#DCE5EE", "#2B6EA3", "#5B95C2"),
        "palette": _make_theme_palette(
            {
                "bg": ("#DCE5EE", "#0A1726"),
                "surface": ("#E8EFF6", "#13263D"),
                "surface_alt": ("#E1EAF2", "#0E1E31"),
                "surface_hover": ("#D1DFEC", "#1B3452"),
                "border": ("#BACBDE", "#234366"),
                "border_strong": ("#9BB3CD", "#325B87"),
                "text": ("#1B2F44", "#F0F9FF"),
                "muted": ("#52687E", "#8BB0D4"),
                "primary": ("#2B6EA3", "#38BDF8"),
                "primary_hover": ("#225A87", "#0EA5E9"),
                "secondary": ("#CEDCEB", "#234366"),
                "secondary_hover": ("#BCCFE3", "#325B87"),
                "secondary_text": ("#1C3D5A", "#F0F9FF"),
                "entry_bg": ("#EEF3F8", "#0A1726"),
                "entry_border": ("#AFC2D6", "#234366"),
                "option_bg": ("#DFE9F2", "#1B3452"),
                "option_btn": ("#CADAE9", "#234366"),
                "option_btn_hover": ("#B6CBE0", "#325B87"),
                "seg_bg": ("#CFDDED", "#0A1726"),
                "seg_unselected": ("#CFDDED", "#0A1726"),
                "seg_unselected_hover": ("#C0D2E6", "#13263D"),
                "progress_track": ("#CADAE9", "#234366"),
                "ghost_hover": ("#CFDDED", "#234366"),
                "chip_need_bg": ("#D8E5F2", "#142D47"),
                "chip_need_hover": ("#C7D9EC", "#1E4063"),
                "chip_need_fg": ("#1E4D73", "#7DD3FC"),
                "chip_need_border": ("#A6C0DA", "#325B87"),
                "toast_info_bg": ("#CEE0F0", "#0C4A6E"),
                "toast_info_fg": ("#1E4D73", "#BAE6FD"),
            },
            soft_light=True,
        ),
    },
    "lavender_light": {
        "label_key": "theme_lavender_light",
        "default_appearance": "Light",
        "swatches": ("#E4E0EC", "#6E4EA8", "#9D6CA8"),
        "palette": _make_theme_palette(
            {
                "bg": ("#E4E0EC", "#160F24"),
                "surface": ("#EEEBF4", "#231938"),
                "surface_alt": ("#E8E4F0", "#1C142E"),
                "surface_hover": ("#DBD4E8", "#30234D"),
                "border": ("#C7BED8", "#3D2D61"),
                "border_strong": ("#AEA1C7", "#543F82"),
                "text": ("#2C1F42", "#F5F3FF"),
                "muted": ("#63567A", "#A898C4"),
                "primary": ("#6E4EA8", "#A78BFA"),
                "primary_hover": ("#5B3E90", "#8B5CF6"),
                "secondary": ("#D9D1E8", "#3D2D61"),
                "secondary_hover": ("#C9BEDE", "#543F82"),
                "secondary_text": ("#392259", "#F5F3FF"),
                "entry_bg": ("#F2F0F7", "#160F24"),
                "entry_border": ("#BDB2D2", "#3D2D61"),
                "option_bg": ("#E7E2F0", "#30234D"),
                "option_btn": ("#D6CEE6", "#3D2D61"),
                "option_btn_hover": ("#C4B8DB", "#543F82"),
                "seg_bg": ("#DAD2E8", "#160F24"),
                "seg_unselected": ("#DAD2E8", "#160F24"),
                "seg_unselected_hover": ("#CBC1DF", "#231938"),
                "progress_track": ("#D6CEE6", "#3D2D61"),
                "ghost_hover": ("#DAD2E8", "#3D2D61"),
                "chip_need_bg": ("#E1DAEE", "#281C42"),
                "chip_need_hover": ("#D3C9E6", "#39295C"),
                "chip_need_fg": ("#4C307D", "#DDD6FE"),
                "chip_need_border": ("#B7A9D4", "#543F82"),
                "toast_info_bg": ("#D9D0EB", "#2E1065"),
                "toast_info_fg": ("#4C307D", "#DDD6FE"),
            },
            soft_light=True,
        ),
    },
    "rose_dark": {
        "label_key": "theme_rose_dark",
        "default_appearance": "Dark",
        "swatches": ("#170C12", "#EC4899", "#26141E"),
        "palette": _make_theme_palette(
            {
                "bg": ("#F0E3E9", "#170C12"),
                "surface": ("#F8F0F4", "#26141E"),
                "surface_alt": ("#F3E8EE", "#1E1018"),
                "surface_hover": ("#E7D5DE", "#351C2A"),
                "border": ("#D4B8C6", "#4B273B"),
                "border_strong": ("#BA96A8", "#693753"),
                "text": ("#351526", "#FFF1F6"),
                "muted": ("#755264", "#C794AD"),
                "primary": ("#BE185D", "#EC4899"),
                "primary_hover": ("#9D174D", "#DB2777"),
                "secondary": ("#E5D1DC", "#4B273B"),
                "secondary_hover": ("#D7BCCB", "#693753"),
                "secondary_text": ("#4A1933", "#FFF1F6"),
                "entry_bg": ("#FAF4F7", "#170C12"),
                "entry_border": ("#CBAAB9", "#4B273B"),
                "option_bg": ("#EFE0E8", "#351C2A"),
                "option_btn": ("#E1CBD7", "#4B273B"),
                "option_btn_hover": ("#D1B5C4", "#693753"),
                "seg_bg": ("#E4CFD9", "#170C12"),
                "seg_unselected": ("#E4CFD9", "#170C12"),
                "seg_unselected_hover": ("#D7BDCA", "#26141E"),
                "progress_track": ("#E1CBD7", "#4B273B"),
                "ghost_hover": ("#E4CFD9", "#4B273B"),
                "chip_need_bg": ("#ECD9E3", "#321827"),
                "chip_need_hover": ("#E0C7D4", "#472237"),
                "chip_need_fg": ("#831843", "#FBCFE8"),
                "chip_need_border": ("#CFA7BC", "#693753"),
                "toast_info_bg": ("#EAD3DF", "#500724"),
                "toast_info_fg": ("#831843", "#FBCFE8"),
            },
            soft_light=True,
        ),
    },
    "gold_dark": {
        "label_key": "theme_gold_dark",
        "default_appearance": "Dark",
        "swatches": ("#121214", "#CA8A04", "#1E1E22"),
        "palette": _make_theme_palette(
            {
                "bg": ("#ECE9E0", "#121214"),
                "surface": ("#F7F5EF", "#1C1C20"),
                "surface_alt": ("#F1EFE7", "#16161A"),
                "surface_hover": ("#E3DFD3", "#27272D"),
                "border": ("#CEC8B8", "#34343C"),
                "border_strong": ("#B5AD98", "#4A4A55"),
                "text": ("#1F1D18", "#F5F3EC"),
                "muted": ("#615C4F", "#A5A196"),
                "primary": ("#9A6B06", "#CA8A04"),
                "primary_hover": ("#7D5604", "#A16207"),
                "secondary": ("#DFDACB", "#303038"),
                "secondary_hover": ("#D0C9B5", "#44444F"),
                "secondary_text": ("#2E291C", "#F5F3EC"),
                "entry_bg": ("#FAF9F5", "#121214"),
                "entry_border": ("#C4BDA9", "#34343C"),
                "option_bg": ("#E9E5DA", "#27272D"),
                "option_btn": ("#DBD5C5", "#303038"),
                "option_btn_hover": ("#CBC3AF", "#44444F"),
                "seg_bg": ("#DFDACB", "#121214"),
                "seg_unselected": ("#DFDACB", "#121214"),
                "seg_unselected_hover": ("#D2CCB9", "#1C1C20"),
                "progress_track": ("#DBD5C5", "#34343C"),
                "ghost_hover": ("#DFDACB", "#303038"),
                "chip_need_bg": ("#E8E2CF", "#27241A"),
                "chip_need_hover": ("#DCD4BC", "#383322"),
                "chip_need_fg": ("#6B4A04", "#FDE68A"),
                "chip_need_border": ("#C7BA96", "#5C4D24"),
                "toast_info_bg": ("#E6DEC7", "#33280B"),
                "toast_info_fg": ("#6B4A04", "#FDE68A"),
            },
            soft_light=True,
        ),
    },
}

_RETHEME_PROP_KEYS = {
    "border_color": (
        "border",
        "border_strong",
        "entry_border",
        "rec_border",
        "rec_paid_border",
        "chip_want_border",
        "chip_need_border",
        "primary",
        "success",
    ),
    "fg_color": (
        "bg",
        "surface",
        "surface_alt",
        "surface_hover",
        "entry_bg",
        "option_bg",
        "seg_bg",
        "primary",
        "secondary",
        "success",
        "success_hover",
        "teal",
        "warning_btn",
        "danger",
        "rec_bg",
        "rec_paid_bg",
        "btn_paid_bg",
        "btn_unpaid_bg",
        "badge_want_bg",
        "badge_need_bg",
        "badge_rec_bg",
        "badge_bill_bg",
        "badge_day_bg",
        "chip_want_bg",
        "chip_need_bg",
        "toast_ok_bg",
        "toast_info_bg",
        "toast_warn_bg",
        "progress_track",
    ),
    "hover_color": (
        "primary_hover",
        "secondary_hover",
        "success",
        "success_hover",
        "teal_hover",
        "warning_btn_hover",
        "danger_hover",
        "ghost_hover",
        "btn_paid_bg",
        "btn_paid_hover",
        "btn_unpaid_hover",
        "chip_want_hover",
        "chip_need_hover",
    ),
    "text_color": (
        "text",
        "muted",
        "secondary_text",
        "primary",
        "success",
        "warning",
        "danger",
        "rec_accent",
        "rec_paid_accent",
        "btn_paid_fg",
        "btn_unpaid_fg",
        "badge_want_fg",
        "badge_need_fg",
        "badge_rec_fg",
        "badge_bill_fg",
        "badge_day_fg",
        "chip_want_fg",
        "chip_need_fg",
        "toast_ok_fg",
        "toast_info_fg",
        "toast_warn_fg",
    ),
    "button_color": ("option_btn", "primary", "secondary"),
    "button_hover_color": ("option_btn_hover", "primary_hover", "secondary_hover"),
    "selected_color": ("primary",),
    "selected_hover_color": ("primary_hover",),
    "unselected_color": ("seg_unselected", "surface_alt"),
    "unselected_hover_color": ("seg_unselected_hover", "surface_hover"),
    "segmented_button_fg_color": ("seg_bg", "surface_alt"),
    "segmented_button_selected_color": ("primary",),
    "segmented_button_selected_hover_color": ("primary_hover",),
    "segmented_button_unselected_color": ("seg_unselected", "surface_alt"),
    "segmented_button_unselected_hover_color": ("seg_unselected_hover", "surface_hover"),
    "progress_color": ("primary", "success", "warning", "danger"),
}


def _hex_rel_luminance(hex_color: str) -> float:
    h = str(hex_color).lstrip("#")
    if len(h) != 6:
        return 0.5
    vals = []
    for i in (0, 2, 4):
        c = int(h[i : i + 2], 16) / 255.0
        vals.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]


def _pick_contrast_hex(bg_hex: str, light_fg: str = "#FFFFFF", dark_fg: str = "#0F172A") -> str:
    lum_bg = _hex_rel_luminance(bg_hex)
    lum_light = _hex_rel_luminance(light_fg)
    lum_dark = _hex_rel_luminance(dark_fg)
    c_light = (max(lum_bg, lum_light) + 0.05) / (min(lum_bg, lum_light) + 0.05)
    c_dark = (max(lum_bg, lum_dark) + 0.05) / (min(lum_bg, lum_dark) + 0.05)
    return light_fg if c_light >= c_dark else dark_fg


def _contrast_text_for_bg(bg_color):
    """Return a high-contrast (light_mode_fg, dark_mode_fg) text color pair for a given bg color."""
    if isinstance(bg_color, (list, tuple)) and len(bg_color) == 2:
        return (_pick_contrast_hex(bg_color[0]), _pick_contrast_hex(bg_color[1]))
    if isinstance(bg_color, str) and bg_color.startswith("#"):
        return _pick_contrast_hex(bg_color)
    return ("#FFFFFF", "#FFFFFF")


def _sync_segmented_button_colors(seg):
    """Ensure the active segment button has high-contrast text against selected_color, while inactive segments use text_color."""
    try:
        buttons = getattr(seg, "_buttons_dict", None)
        if not buttons:
            return
        cur_val = getattr(seg, "_current_value", None)
        sel_text = _contrast_text_for_bg(getattr(seg, "_sb_selected_color", UI_THEME["primary"]))
        unsel_text = getattr(seg, "_sb_text_color", UI_THEME["text"])
        for val, btn in buttons.items():
            btn.configure(text_color=sel_text if val == cur_val else unsel_text)
    except Exception:
        pass


def _attach_segmented_contrast(seg):
    """Wrap CTkSegmentedButton selection methods so active/inactive text contrast stays crisp automatically."""
    if getattr(seg, "_contrast_hooked", False):
        _sync_segmented_button_colors(seg)
        return
    seg._contrast_hooked = True
    orig_select = seg._select_button_by_value
    orig_unselect = seg._unselect_button_by_value
    orig_configure = seg.configure
    orig_insert = seg.insert

    def _wrapped_select(value):
        orig_select(value)
        _sync_segmented_button_colors(seg)

    def _wrapped_unselect(value):
        orig_unselect(value)
        _sync_segmented_button_colors(seg)

    def _wrapped_configure(**kwargs):
        orig_configure(**kwargs)
        _sync_segmented_button_colors(seg)

    def _wrapped_insert(index, value):
        orig_insert(index, value)
        _sync_segmented_button_colors(seg)

    seg._select_button_by_value = _wrapped_select
    seg._unselect_button_by_value = _wrapped_unselect
    seg.configure = _wrapped_configure
    seg.insert = _wrapped_insert
    _sync_segmented_button_colors(seg)


_WIDGET_RETHEME_PROPS = (
    (ctk.CTkTabview, ("fg_color", "border_color")),
    (ctk.CTkScrollableFrame, ("fg_color", "border_color")),
    # Must come BEFORE CTkFrame because CTkSegmentedButton inherits from CTkFrame
    (ctk.CTkSegmentedButton, (
        "fg_color",
        "selected_color",
        "selected_hover_color",
        "unselected_color",
        "unselected_hover_color",
        "text_color",
    )),
    (ctk.CTkFrame, ("fg_color", "border_color")),
    (ctk.CTkLabel, ("fg_color", "text_color")),
    (ctk.CTkButton, ("fg_color", "hover_color", "text_color", "border_color")),
    (ctk.CTkEntry, ("fg_color", "border_color", "text_color")),
    (ctk.CTkOptionMenu, ("fg_color", "button_color", "button_hover_color", "text_color")),
    (ctk.CTkProgressBar, ("fg_color", "progress_color")),
    (ctk.CTkSlider, ("fg_color", "progress_color", "button_color", "button_hover_color")),
    (ctk.CTkSwitch, ("progress_color", "text_color")),
    ((ctk.CTk, ctk.CTkToplevel), ("fg_color",)),
)


_RETHEME_LEAF_TYPES = (
    ctk.CTkSegmentedButton,
    ctk.CTkButton,
    ctk.CTkLabel,
    ctk.CTkEntry,
    ctk.CTkOptionMenu,
    ctk.CTkProgressBar,
    ctk.CTkSlider,
    ctk.CTkSwitch,
    ctk.CTkCheckBox,
)
_RETHEME_TYPE_CACHE = {}


def _retheme_props_for_type(cls):
    cached = _RETHEME_TYPE_CACHE.get(cls, False)
    if cached is not False:
        return cached
    props = None
    for cls_spec, cls_props in _WIDGET_RETHEME_PROPS:
        if issubclass(cls, cls_spec):
            props = cls_props
            break
    _RETHEME_TYPE_CACHE[cls] = props
    return props


def _retheme_widget_tree(root, old_palette, new_palette, skip_roots=None):
    """Live-remap CustomTkinter widget colors from old_palette to new_palette without rebuilding."""
    prop_maps = {}
    for prop, keys in _RETHEME_PROP_KEYS.items():
        mapping = {}
        for k in keys:
            old_v = old_palette.get(k)
            new_v = new_palette.get(k)
            if isinstance(old_v, (list, tuple)) and len(old_v) == 2:
                key_t = (old_v[0].upper(), old_v[1].upper())
                if key_t not in mapping and old_v != new_v:
                    mapping[key_t] = new_v
        if mapping:
            prop_maps[prop] = mapping

    if not prop_maps:
        return

    stack = [root]
    visited = set()
    skip_ids = skip_roots if skip_roots else ()
    transparent_scrollables = []
    while stack:
        w = stack.pop()
        wid = id(w)
        if wid in visited or wid in skip_ids:
            continue
        visited.add(wid)

        # Skip descending into leaf CTk widgets (their internal canvas/label children
        # are managed by the widget's own configure() call — avoids ~60% redundant traversal).
        if not isinstance(w, _RETHEME_LEAF_TYPES):
            try:
                children = w.winfo_children()
                if children:
                    stack.extend(children)
            except Exception:
                pass
            if isinstance(w, ctk.CTkTabview):
                seg = getattr(w, "_segmented_button", None)
                if seg is not None:
                    stack.append(seg)

        props = _retheme_props_for_type(type(w))
        if props is None:
            continue

        updates = {}
        for prop in props:
            mapping = prop_maps.get(prop)
            if not mapping:
                continue
            try:
                cur = w.cget(prop)
            except Exception:
                continue
            if isinstance(cur, (list, tuple)) and len(cur) == 2:
                cur_t = (str(cur[0]).upper(), str(cur[1]).upper())
                if cur_t in mapping:
                    updates[prop] = mapping[cur_t]
        if updates:
            try:
                w.configure(**updates)
            except Exception:
                for k, v in updates.items():
                    try:
                        w.configure(**{k: v})
                    except Exception:
                        pass
            if isinstance(w, ctk.CTkTabview):
                try:
                    w._configure_segmented_button_background_corners()
                except Exception:
                    pass
        if isinstance(w, ctk.CTkSegmentedButton):
            _sync_segmented_button_colors(w)
        if isinstance(w, ctk.CTkScrollableFrame):
            try:
                if w.cget("fg_color") == "transparent":
                    transparent_scrollables.append(w)
            except Exception:
                pass

    # Refresh transparent CTkScrollableFrame canvases so they inherit updated parent surfaces
    for sf in transparent_scrollables:
        try:
            sf.configure(fg_color="transparent")
        except Exception:
            pass


DEFAULT_PRESETS = [
    {
        "id": 1,
        "label": "🎮 Steam Game",
        "description": "Steam Game",
        "price": 29.99,
        "category": "Gaming",
        "type": "Everyday Expense",
        "necessity": "Unnecessary",
    },
    {
        "id": 2,
        "label": "🍔 Fast Food / Delivery",
        "description": "Food Delivery / Takeout",
        "price": 18.00,
        "category": "Food",
        "type": "Everyday Expense",
        "necessity": "Unnecessary",
    },
    {
        "id": 3,
        "label": "☕ Coffee / Snack",
        "description": "Coffee & Snack",
        "price": 5.50,
        "category": "Food",
        "type": "Everyday Expense",
        "necessity": "Unnecessary",
    },
    {
        "id": 4,
        "label": "🛍️ Online Impulse Buy",
        "description": "Online Impulse Purchase",
        "price": 35.00,
        "category": "Shopping",
        "type": "Everyday Expense",
        "necessity": "Unnecessary",
    },
    {
        "id": 5,
        "label": "🎬 Streaming Sub",
        "description": "Streaming Subscription",
        "price": 12.99,
        "category": "Subscriptions",
        "type": "Monthly Bill",
        "necessity": "Unnecessary",
    },
    {
        "id": 6,
        "label": "🛒 Groceries",
        "description": "Weekly Groceries",
        "price": 65.00,
        "category": "Food",
        "type": "Everyday Expense",
        "necessity": "Essential",
    },
    {
        "id": 7,
        "label": "⛽ Fuel / Gas",
        "description": "Fuel / Gas",
        "price": 50.00,
        "category": "Transport",
        "type": "Everyday Expense",
        "necessity": "Essential",
    },
    {
        "id": 8,
        "label": "🏠 Rent / Mortgage",
        "description": "Monthly Rent",
        "price": 800.00,
        "category": "Housing",
        "type": "Monthly Bill",
        "necessity": "Essential",
    },
    {
        "id": 9,
        "label": "💡 Utilities / Internet",
        "description": "Electricity & Internet",
        "price": 75.00,
        "category": "Utilities",
        "type": "Monthly Bill",
        "necessity": "Essential",
    },
    {
        "id": 10,
        "label": "🏋️ Gym / Health",
        "description": "Gym Membership",
        "price": 35.00,
        "category": "Health",
        "type": "Monthly Bill",
        "necessity": "Essential",
    },
]

ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")


# --- Pure Helpers ---
def _next_id(items):
    """Generate a guaranteed unique, monotonically increasing integer ID."""
    max_id = 0
    for item in items:
        try:
            val = int(item.get("id", 0))
            if val > max_id:
                max_id = val
        except (TypeError, ValueError):
            continue
    return max_id + 1


def _parse_iso_date(date_str):
    """Parse strict YYYY-MM-DD into a date object, or return None if invalid."""
    if not isinstance(date_str, str) or len(date_str) != 10 or date_str[4] != "-" or date_str[7] != "-":
        return None
    try:
        return date.fromisoformat(date_str)
    except ValueError:
        return None


def _validate_iso_date(date_str):
    """Return True if date_str is a valid YYYY-MM-DD date."""
    return _parse_iso_date(date_str) is not None


@lru_cache(maxsize=128)
def _default_month_bounds(month_key):
    """Return default (start_date, end_date) for 'YYYY-MM' or 'YYYY-MM-DD'."""
    key = str(month_key).strip()
    if len(key) == 10:
        d = _parse_iso_date(key)
        if d is not None:
            return d, _add_months_payday(d, 1, d.day) - timedelta(days=1)
    ym = key[:7]
    year, month = map(int, ym.split("-"))
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


def _month_bounds(month_key, period_start=None, period_end=None):
    """Return inclusive (period_start, period_end) for a period key or explicit bounds."""
    if period_start is not None and period_end is not None:
        return period_start, period_end
    return _default_month_bounds(month_key)


def _is_recurring_bill_active(bill, month_key, period_start=None, period_end=None):
    """Return True if a recurring bill is active during the given budget period."""
    start_dt = _parse_iso_date(bill.get("start_date", ""))
    if start_dt is None:
        return False

    month_start, month_end = _month_bounds(month_key, period_start, period_end)
    if start_dt > month_end:
        return False

    end_str = (bill.get("end_date") or "").strip()
    if end_str:
        end_dt = _parse_iso_date(end_str)
        if end_dt is None or end_dt < month_start:
            return False

    return True


def _recurring_bill_status(bill, month_key, lang="en", period_start=None, period_end=None):
    """Return (status_text, color_hex) for a recurring bill relative to the budget period."""
    start_str = bill.get("start_date", "")
    start_dt = _parse_iso_date(start_str)
    if start_dt is None:
        return tr(lang, "rec_status_invalid"), "#EF4444"

    month_start, month_end = _month_bounds(month_key, period_start, period_end)
    if start_dt > month_end:
        return tr(lang, "rec_status_starts", date=start_str), "#3B82F6"

    end_str = (bill.get("end_date") or "").strip()
    if end_str:
        end_dt = _parse_iso_date(end_str)
        if end_dt is not None:
            if end_dt < month_start:
                return tr(lang, "rec_status_finished", date=end_str), "#6B7280"
            months_left = (end_dt.year - month_start.year) * 12 + (end_dt.month - month_start.month) + 1
            if months_left <= 1:
                return tr(lang, "rec_status_active_1"), "#10B981"
            return tr(lang, "rec_status_active_n", n=months_left), "#10B981"

    return tr(lang, "rec_status_ongoing"), "#10B981"


def _billing_date_for_month(start_date_str, month_key, period_start=None, period_end=None):
    """Compute the YYYY-MM-DD billing date falling inside [period_start, period_end]."""
    month_start, month_end = _month_bounds(month_key, period_start, period_end)
    start_dt = _parse_iso_date(start_date_str)
    day = start_dt.day if start_dt is not None else 1

    last_s = calendar.monthrange(month_start.year, month_start.month)[1]
    cand_s = date(month_start.year, month_start.month, min(day, last_s))
    if month_start <= cand_s <= month_end:
        return cand_s.isoformat()

    last_e = calendar.monthrange(month_end.year, month_end.month)[1]
    cand_e = date(month_end.year, month_end.month, min(day, last_e))
    if month_start <= cand_e <= month_end:
        return cand_e.isoformat()

    if cand_s < month_start:
        return month_start.isoformat()
    return month_end.isoformat()


def _format_cooldown_remaining(created_iso, cooldown_hours, now=None, lang="en"):
    """Return (remaining_seconds, human_readable_status) for a wishlist item."""
    try:
        created_dt = datetime.fromisoformat(created_iso)
    except (ValueError, TypeError):
        return 0, tr(lang, "cooldown_ready_short")

    unlock_dt = created_dt + timedelta(hours=int(cooldown_hours or 48))
    delta = unlock_dt - (now if now is not None else datetime.now())
    rem_sec = int(delta.total_seconds())
    if rem_sec <= 0:
        return 0, tr(lang, "cooldown_done")

    hours, rem = divmod(rem_sec, 3600)
    minutes = rem // 60
    if hours >= 24:
        days, rem_hours = divmod(hours, 24)
        return rem_sec, tr(lang, "cooldown_wait_dh", d=days, h=rem_hours)
    if hours > 0:
        return rem_sec, tr(lang, "cooldown_wait_hm", h=hours, m=minutes)
    return rem_sec, tr(lang, "cooldown_wait_m", m=max(1, minutes))


_SMOOTH_RESIZE_PATCHED = False


def _install_smooth_resize_patches():
    """Patch CustomTkinter hot paths that cause recursive flushes & redundant relayouts during resize/retheme."""
    global _SMOOTH_RESIZE_PATCHED
    if _SMOOTH_RESIZE_PATCHED:
        return
    _SMOOTH_RESIZE_PATCHED = True

    try:
        from customtkinter.windows.widgets.core_widget_classes.ctk_base_class import CTkBaseClass
        from customtkinter.windows.widgets.appearance_mode.appearance_mode_base_class import (
            CTkAppearanceModeBaseClass,
        )
        from customtkinter.windows.widgets.core_rendering.ctk_canvas import CTkCanvas

        def _ensure_deferred_map_bind(widget):
            if getattr(widget, "_deferred_map_bound", False):
                return
            widget._deferred_map_bound = True

            def _on_map(_e, w=widget):
                need_color = getattr(w, "_deferred_color_draw", False)
                need_dim = getattr(w, "_deferred_dim_draw", False)
                if need_color or need_dim:
                    w._deferred_color_draw = False
                    w._deferred_dim_draw = False
                    try:
                        if w.winfo_exists():
                            w._draw(no_color_updates=not need_color)
                    except Exception:
                        pass

            tk.Frame.bind(widget, "<Map>", _on_map, add="+")

        # 1. Remove recursive update_idletasks() from CTkScrollbar._draw & deduplicate .set()
        def _fast_scrollbar_set(self, start_value: float, end_value: float):
            sv = float(start_value)
            ev = float(end_value)
            if (
                getattr(self, "_sb_drawn_once", False)
                and abs(sv - self._start_value) < 1e-4
                and abs(ev - self._end_value) < 1e-4
            ):
                return
            self._start_value = sv
            self._end_value = ev
            self._sb_drawn_once = True
            self._draw(no_color_updates=True)

        def _fast_scrollbar_draw(self, no_color_updates=False):
            CTkBaseClass._draw(self, no_color_updates)
            corrected_start_value, corrected_end_value = self._get_scrollbar_values_for_minimum_pixel_size()
            requires_recoloring = self._draw_engine.draw_rounded_scrollbar(
                self._apply_widget_scaling(self._current_width),
                self._apply_widget_scaling(self._current_height),
                self._apply_widget_scaling(self._corner_radius),
                self._apply_widget_scaling(self._border_spacing),
                corrected_start_value,
                corrected_end_value,
                self._orientation,
            )
            if no_color_updates is False or requires_recoloring:
                btn_color = self._apply_appearance_mode(
                    self._button_hover_color if self._hover_state is True else self._button_color
                )
                self._canvas.itemconfig("scrollbar_parts", fill=btn_color, outline=btn_color)
                bg_color = self._apply_appearance_mode(
                    self._bg_color if self._fg_color == "transparent" else self._fg_color
                )
                self._canvas.configure(bg=bg_color)
                self._canvas.itemconfig("border_parts", fill=bg_color, outline=bg_color)

        ctk.CTkScrollbar.set = _fast_scrollbar_set
        ctk.CTkScrollbar._draw = _fast_scrollbar_draw

        # 2. Remove recursive update_idletasks() from CTkOptionMenu._draw (eliminates O(N^2) scale/resize storms)
        def _fast_optionmenu_draw(self, no_color_updates=False):
            CTkBaseClass._draw(self, no_color_updates)
            left_section_width = max(0, self._current_width - self._current_height)
            requires_recoloring = self._draw_engine.draw_rounded_rect_with_border_vertical_split(
                self._apply_widget_scaling(self._current_width),
                self._apply_widget_scaling(self._current_height),
                self._apply_widget_scaling(self._corner_radius),
                0,
                self._apply_widget_scaling(left_section_width),
            )
            requires_recoloring_2 = self._draw_engine.draw_dropdown_arrow(
                self._apply_widget_scaling(self._current_width - (self._current_height / 2)),
                self._apply_widget_scaling(self._current_height / 2),
                self._apply_widget_scaling(self._current_height / 3),
            )
            if no_color_updates is False or requires_recoloring or requires_recoloring_2:
                self._canvas.configure(bg=self._apply_appearance_mode(self._bg_color))
                fg = self._apply_appearance_mode(self._fg_color)
                self._canvas.itemconfig("inner_parts_left", outline=fg, fill=fg)
                btn = self._apply_appearance_mode(self._button_color)
                self._canvas.itemconfig("inner_parts_right", outline=btn, fill=btn)
                tc = self._apply_appearance_mode(
                    self._text_color_disabled if self._state == tk.DISABLED else self._text_color
                )
                self._text_label.configure(fg=tc, bg=fg)
                self._canvas.itemconfig("dropdown_arrow", fill=tc)

        ctk.CTkOptionMenu._draw = _fast_optionmenu_draw

        # 3. Cache tag->id and AA circle radius in CTkCanvas.coords (skips redundant Tcl + GDI font reconfigs)
        orig_canvas_delete = tk.Canvas.delete

        def _fast_canvas_delete(self, *args):
            c = getattr(self, "_tag_id_cache", None)
            if c:
                c.clear()
            rc = getattr(self, "_aa_radius_cache", None)
            if rc:
                rc.clear()
            return orig_canvas_delete(self, *args)

        def _fast_canvas_coords(self, tag_or_id, *args):
            if type(tag_or_id) is str:
                cache = getattr(self, "_tag_id_cache", None)
                if cache is None:
                    cache = {}
                    self._tag_id_cache = cache
                info = cache.get(tag_or_id)
                if info is None:
                    ids = self.find_withtag(tag_or_id)
                    if ids:
                        cid = ids[0]
                        is_aa = "ctk_aa_circle_font_element" in self.gettags(cid)
                        info = (cid, is_aa)
                        cache[tag_or_id] = info
                    else:
                        return tk.Canvas.coords(self, tag_or_id, *args)
                cid, is_aa = info
                if is_aa:
                    res = tk.Canvas.coords(self, cid, *args[:2])
                    if len(args) == 3:
                        r = int(args[2])
                        rc = getattr(self, "_aa_radius_cache", None)
                        if rc is None:
                            rc = {}
                            self._aa_radius_cache = rc
                        if rc.get(cid) != r:
                            rc[cid] = r
                            tk.Canvas.itemconfigure(
                                self,
                                cid,
                                font=("CustomTkinter_shapes_font", -r * 2),
                                text=self._get_char_from_radius(r),
                            )
                    return res
                return tk.Canvas.coords(self, cid, *args)
            elif type(tag_or_id) is int and tag_or_id in self._aa_circle_canvas_ids:
                res = tk.Canvas.coords(self, tag_or_id, *args[:2])
                if len(args) == 3:
                    r = int(args[2])
                    rc = getattr(self, "_aa_radius_cache", None)
                    if rc is None:
                        rc = {}
                        self._aa_radius_cache = rc
                    if rc.get(tag_or_id) != r:
                        rc[tag_or_id] = r
                        tk.Canvas.itemconfigure(
                            self,
                            tag_or_id,
                            font=("CustomTkinter_shapes_font", -r * 2),
                            text=self._get_char_from_radius(r),
                        )
                return res
            return tk.Canvas.coords(self, tag_or_id, *args)

        CTkCanvas.delete = _fast_canvas_delete
        CTkCanvas.coords = _fast_canvas_coords

        # 4. Transparent borderless fast-path for CTkFrame._draw & CTkLabel._draw
        orig_frame_draw = ctk.CTkFrame._draw

        def _fast_frame_draw(self, no_color_updates=False):
            if (
                self._fg_color == "transparent"
                and self._border_width == 0
                and self._background_corner_colors is None
            ):
                CTkBaseClass._draw(self, no_color_updates)
                if not self._canvas.winfo_exists():
                    return
                if not no_color_updates:
                    self._canvas.configure(bg=self._apply_appearance_mode(self._bg_color))
                    if getattr(self, "_had_drawn_parts", False):
                        self._canvas.delete("all")
                        self._had_drawn_parts = False
                return
            self._had_drawn_parts = True
            orig_frame_draw(self, no_color_updates)

        ctk.CTkFrame._draw = _fast_frame_draw

        orig_label_draw = ctk.CTkLabel._draw

        def _fast_label_draw(self, no_color_updates=False):
            if self._fg_color == "transparent" and self._border_width == 0:
                CTkBaseClass._draw(self, no_color_updates)
                if not no_color_updates:
                    bg = self._apply_appearance_mode(self._bg_color)
                    self._canvas.configure(bg=bg)
                    self._label.configure(
                        fg=self._apply_appearance_mode(self._text_color),
                        disabledforeground=self._apply_appearance_mode(self._text_color_disabled),
                        bg=bg,
                    )
                    if getattr(self, "_had_drawn_parts", False):
                        self._canvas.delete("all")
                        self._had_drawn_parts = False
                return
            self._had_drawn_parts = True
            orig_label_draw(self, no_color_updates)

        ctk.CTkLabel._draw = _fast_label_draw

        # 5. Defer canvas redraws on unmapped widgets (hidden tabs / off-screen rows) until <Map>
        def _fast_update_dimensions_event(self, event):
            rw = self._reverse_widget_scaling(event.width)
            rh = self._reverse_widget_scaling(event.height)
            if round(self._current_width) != round(rw) or round(self._current_height) != round(rh):
                self._current_width = rw
                self._current_height = rh
                if not self.winfo_ismapped():
                    self._deferred_dim_draw = True
                    _ensure_deferred_map_bind(self)
                    return
                self._deferred_dim_draw = False
                self._draw(no_color_updates=True)

        CTkBaseClass._update_dimensions_event = _fast_update_dimensions_event

        # 6. Remove per-widget update_idletasks() during appearance-mode flips (eliminates 1,500+ intermediate repaints)
        def _fast_set_appearance_mode(self, mode_string):
            CTkAppearanceModeBaseClass._set_appearance_mode(self, mode_string)
            if not self.winfo_ismapped():
                self._deferred_color_draw = True
                _ensure_deferred_map_bind(self)
                return
            self._deferred_color_draw = False
            self._deferred_dim_draw = False
            self._draw()

        CTkBaseClass._set_appearance_mode = _fast_set_appearance_mode

        # 6. Skip child-widget <Configure> bubbles in root CTk._update_dimensions_event
        orig_tk_upd = ctk.CTk._update_dimensions_event

        def _fast_tk_upd(self, event=None):
            if event is not None and event.widget is not self:
                return
            return orig_tk_upd(self, event)

        ctk.CTk._update_dimensions_event = _fast_tk_upd
    except Exception:
        pass

    try:
        def _fast_fit_frame_dimensions_to_canvas(self, event):
            if self._orientation == "horizontal":
                h = event.height if event is not None and getattr(event, "height", 0) > 0 else self._parent_canvas.winfo_height()
                if h > 1 and getattr(self, "_last_fit_dim", None) != h:
                    self._last_fit_dim = h
                    self._parent_canvas.itemconfigure(self._create_window_id, height=h)
            elif self._orientation == "vertical":
                w = event.width if event is not None and getattr(event, "width", 0) > 0 else self._parent_canvas.winfo_width()
                if w > 1 and getattr(self, "_last_fit_dim", None) != w:
                    self._last_fit_dim = w
                    self._parent_canvas.itemconfigure(self._create_window_id, width=w)

        ctk.CTkScrollableFrame._fit_frame_dimensions_to_canvas = _fast_fit_frame_dimensions_to_canvas
    except Exception:
        pass

    try:
        # 7. Apply seamless themed Windows 11 titlebar & Budget Tracker icon to all CTkToplevel dialogs
        ctk.CTkToplevel._windows_set_titlebar_color = lambda self, color_mode: _apply_windows_titlebar_mode(self, color_mode)
        ctk.CTkToplevel._windows_set_titlebar_icon = lambda self: _apply_window_icon(self)
    except Exception:
        pass


def _tune_scrollable(scroll_frame):
    """Make CTkScrollableFrame scrolling smoother and coalesce scrollregion updates during resize."""
    parent_canvas = getattr(scroll_frame, "_parent_canvas", None)
    if parent_canvas is not None:
        if sys.platform.startswith("win"):
            try:
                parent_canvas.configure(yscrollincrement=2)
            except Exception:
                pass
        try:
            scroll_frame._sr_after_id = None
            scroll_frame._last_scrollregion = None

            def _apply_scrollregion():
                scroll_frame._sr_after_id = None
                try:
                    if not scroll_frame.winfo_exists() or not parent_canvas.winfo_exists():
                        return
                    bbox = parent_canvas.bbox("all")
                    if bbox is not None and bbox != scroll_frame._last_scrollregion:
                        scroll_frame._last_scrollregion = bbox
                        parent_canvas.configure(scrollregion=bbox)
                except Exception:
                    pass

            def _schedule_scrollregion(_event=None):
                if scroll_frame._sr_after_id is not None:
                    return
                try:
                    scroll_frame._sr_after_id = scroll_frame.after_idle(_apply_scrollregion)
                except Exception:
                    _apply_scrollregion()

            scroll_frame.bind("<Configure>", _schedule_scrollregion)
        except Exception:
            pass
    return scroll_frame


def _center_window(win, parent, width, height):
    """Center a modal dialog cleanly over its parent window, respecting active UI scale."""
    scale = float(getattr(parent, "ui_scale", 1.0) or 1.0)
    try:
        sw = max(640, parent.winfo_screenwidth() - 80)
        sh = max(480, parent.winfo_screenheight() - 100)
    except Exception:
        sw, sh = 1600, 900
    w = min(sw, max(360, int(round(width * scale))))
    h = min(sh, max(280, int(round(height * scale))))
    try:
        parent.update_idletasks()
        px = parent.winfo_rootx()
        py = parent.winfo_rooty()
        pw = parent.winfo_width()
        ph = parent.winfo_height()
        if pw > 100 and ph > 100:
            x = max(20, px + (pw - w) // 2)
            y = max(20, py + (ph - h) // 2)
            win.geometry(f"{w}x{h}+{x}+{y}")
            return
    except Exception:
        pass
    win.geometry(f"{w}x{h}")


def _card_kwargs(radius=12, surface="surface"):
    return {
        "fg_color": UI_THEME[surface],
        "border_width": 1,
        "border_color": UI_THEME["border"],
        "corner_radius": radius,
    }


def _entry_kwargs(height=32):
    return {
        "height": height,
        "corner_radius": 8,
        "fg_color": UI_THEME["entry_bg"],
        "border_color": UI_THEME["entry_border"],
        "border_width": 1,
    }


def _option_kwargs(height=30):
    return {
        "height": height,
        "corner_radius": 8,
        "fg_color": UI_THEME["option_bg"],
        "button_color": UI_THEME["option_btn"],
        "button_hover_color": UI_THEME["option_btn_hover"],
        "text_color": UI_THEME["text"],
    }


def _secondary_btn_kwargs(height=30):
    return {
        "height": height,
        "corner_radius": 8,
        "fg_color": UI_THEME["secondary"],
        "hover_color": UI_THEME["secondary_hover"],
        "text_color": UI_THEME["secondary_text"],
    }


def _format_hours(val):
    """Format monthly work hours cleanly (e.g. 168.0 -> '168', 168.5 -> '168.5')."""
    try:
        num = float(val)
    except (TypeError, ValueError):
        num = WORK_HOURS_PER_MONTH
    if num <= 0:
        num = WORK_HOURS_PER_MONTH
    return f"{int(num)}" if num.is_integer() else f"{num:.2f}".rstrip("0").rstrip(".")


_UI_FONT_CACHE = None


def _ui_font_families():
    """Pick the cleanest cross-language UI fonts available on the host OS.

    On Windows 11, 'Segoe UI Variable Text' / 'Segoe UI Variable Display' give
    crisper Latin, Estonian (õ ä ö ü š ž), and Cyrillic (А-Я ё) rendering and
    slightly tighter horizontal metrics than legacy Segoe UI, with automatic
    fallback to Segoe UI on Windows 10.
    """
    global _UI_FONT_CACHE
    if _UI_FONT_CACHE is not None:
        return _UI_FONT_CACHE
    if not sys.platform.startswith("win"):
        _UI_FONT_CACHE = (None, None)
        return _UI_FONT_CACHE
    try:
        from tkinter import font as tkfont

        avail = set(tkfont.families())
        text_fam = "Segoe UI Variable Text" if "Segoe UI Variable Text" in avail else "Segoe UI"
        display_fam = "Segoe UI Variable Display" if "Segoe UI Variable Display" in avail else text_fam
        _UI_FONT_CACHE = (text_fam, display_fam)
        return _UI_FONT_CACHE
    except Exception:
        return ("Segoe UI", "Segoe UI")


class _ToolTip:
    """Lightweight theme-aware hover tooltip for CustomTkinter widgets."""

    def __init__(self, widget, text, delay_ms=350):
        self.widget = widget
        self._text = text
        self._delay_ms = delay_ms
        self._after_id = None
        self._tip_win = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")
        widget.bind("<Destroy>", self._hide, add="+")

    def _resolve_text(self):
        return self._text() if callable(self._text) else str(self._text or "")

    def _schedule(self, _event=None):
        self._cancel()
        try:
            self._after_id = self.widget.after(self._delay_ms, self._show)
        except Exception:
            self._after_id = None

    def _cancel(self):
        if self._after_id is not None:
            try:
                self.widget.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def _show(self):
        self._after_id = None
        msg = self._resolve_text().strip()
        if not msg:
            return
        try:
            if not self.widget.winfo_exists() or not self.widget.winfo_viewable():
                return
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        except Exception:
            return
        self._hide()
        is_dark = ctk.get_appearance_mode() == "Dark"
        bg = "#0F172A" if is_dark else "#1E293B"
        fg = "#F8FAFC"
        border = "#334155" if is_dark else "#475569"
        win = tk.Toplevel(self.widget)
        win.wm_overrideredirect(True)
        try:
            win.wm_attributes("-topmost", True)
        except Exception:
            pass
        win.wm_geometry(f"+{x}+{y}")
        frame = tk.Frame(win, bg=border, padx=1, pady=1)
        frame.pack()
        try:
            tip_scale = float(ctk.ScalingTracker.get_widget_scaling(self.widget))
        except Exception:
            tip_scale = 1.0
        tip_font_size = max(8, int(round(9 * tip_scale)))
        tip_wrap = max(200, int(round(280 * tip_scale)))
        tip_fam = _ui_font_families()[0] or "Segoe UI"
        tk.Label(
            frame,
            text=msg,
            bg=bg,
            fg=fg,
            font=(tip_fam, tip_font_size),
            justify="left",
            padx=max(6, int(round(8 * tip_scale))),
            pady=max(3, int(round(4 * tip_scale))),
            wraplength=tip_wrap,
        ).pack()
        self._tip_win = win

    def _hide(self, _event=None):
        self._cancel()
        if self._tip_win is not None:
            try:
                self._tip_win.destroy()
            except Exception:
                pass
            self._tip_win = None


# --- Dialogs ---
class MindfulCheckDialog(ctk.CTkToplevel):
    """Reality-check pause modal shown before committing an Unnecessary (Want) purchase."""

    def __init__(
        self,
        parent,
        desc,
        price,
        category,
        currency,
        salary,
        want_spent,
        want_limit,
        lang=None,
        work_hours_per_month=WORK_HOURS_PER_MONTH,
    ):
        super().__init__(parent)
        lang = normalize_lang(lang if lang is not None else getattr(parent, "language", "en"))
        self.title(tr(lang, "mc_title"))
        self.configure(fg_color=UI_THEME["bg"])
        _center_window(self, parent, 530, 410)
        self.resizable(False, False)
        self.transient(parent)
        self.result = "cancel"

        fonts = getattr(parent, "fonts", None)
        f18b = fonts["18b"] if fonts else ctk.CTkFont(size=18, weight="bold")
        f13 = fonts["13"] if fonts else ctk.CTkFont(size=13)
        f12 = fonts["12"] if fonts else ctk.CTkFont(size=12)
        f12b = fonts["12b"] if fonts else ctk.CTkFont(size=12, weight="bold")

        badge = ctk.CTkLabel(
            self,
            text=tr(lang, "mc_badge"),
            font=f12b,
            fg_color=UI_THEME["badge_want_bg"],
            text_color=UI_THEME["badge_want_fg"],
            corner_radius=12,
            height=26,
        )
        badge.pack(pady=(20, 10))

        ctk.CTkLabel(
            self,
            text=tr(lang, "mc_prompt", cur=currency, price=f"{price:,.2f}"),
            font=f13,
            text_color=UI_THEME["muted"],
        ).pack(pady=(0, 2))

        ctk.CTkLabel(
            self,
            text=f"“{desc}”  •  {tr_category(lang, category)}",
            font=f18b,
            text_color=UI_THEME["text"],
        ).pack(pady=(0, 14))

        info_frame = ctk.CTkFrame(self, **_card_kwargs(radius=12))
        info_frame.pack(fill="x", padx=24, pady=(0, 16))

        lines = []
        if salary > 0:
            hours_base = (
                float(work_hours_per_month)
                if work_hours_per_month and float(work_hours_per_month) > 0
                else WORK_HOURS_PER_MONTH
            )
            hourly_rate = salary / hours_base
            work_hours = price / hourly_rate if hourly_rate > 0 else 0
            salary_pct = (price / salary) * 100
            lines.append(tr(lang, "mc_work_time", hrs=f"{work_hours:.1f}", pct=f"{salary_pct:.1f}"))

        projected_want = want_spent + price
        if want_limit > 0:
            pct = (projected_want / want_limit) * 100
            if projected_want > want_limit:
                over = projected_want - want_limit
                lines.append(
                    tr(lang, "mc_want_over", cur=currency, cap=f"{want_limit:,.2f}", over=f"{over:,.2f}")
                )
            else:
                lines.append(
                    tr(
                        lang,
                        "mc_want_after",
                        cur=currency,
                        proj=f"{projected_want:,.2f}",
                        cap=f"{want_limit:,.2f}",
                        pct=f"{pct:.0f}",
                    )
                )
        else:
            lines.append(tr(lang, "mc_want_total", cur=currency, proj=f"{projected_want:,.2f}"))

        lines.append(tr(lang, "mc_question"))

        for idx, line in enumerate(lines):
            ctk.CTkLabel(
                info_frame,
                text=line,
                font=f12,
                text_color=UI_THEME["text"],
                justify="left",
                anchor="w",
                wraplength=430,
            ).pack(fill="x", padx=14, pady=(10 if idx == 0 else 4, 10 if idx == len(lines) - 1 else 4))

        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(fill="x", padx=24, pady=(0, 12))
        btn_frame.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkButton(
            btn_frame,
            text=tr(lang, "mc_btn_wait"),
            fg_color=UI_THEME["primary"],
            hover_color=UI_THEME["primary_hover"],
            font=f12b,
            height=38,
            corner_radius=9,
            command=lambda: self._choose("wishlist"),
        ).grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))

        ctk.CTkButton(
            btn_frame,
            text=tr(lang, "mc_btn_resist"),
            fg_color=UI_THEME["success"],
            hover_color=UI_THEME["success_hover"],
            font=f12b,
            height=36,
            corner_radius=9,
            command=lambda: self._choose("resisted"),
        ).grid(row=1, column=0, sticky="ew", padx=(0, 5))

        ctk.CTkButton(
            btn_frame,
            text=tr(lang, "mc_btn_buy"),
            fg_color=UI_THEME["warning_btn"],
            hover_color=UI_THEME["warning_btn_hover"],
            font=f12b,
            height=36,
            corner_radius=9,
            command=lambda: self._choose("buy"),
        ).grid(row=1, column=1, sticky="ew", padx=(5, 0))

        ctk.CTkButton(
            self,
            text=tr(lang, "mc_btn_cancel"),
            fg_color="transparent",
            hover_color=UI_THEME["ghost_hover"],
            text_color=UI_THEME["muted"],
            font=f12,
            height=28,
            corner_radius=8,
            command=lambda: self._choose("cancel"),
        ).pack(pady=(0, 10))

        self.bind("<Escape>", lambda _e: self._choose("cancel"))
        self.protocol("WM_DELETE_WINDOW", lambda: self._choose("cancel"))
        self.grab_set()
        self.focus_force()

    def _choose(self, action):
        self.result = action
        self.grab_release()
        self.destroy()


class SavingsWithdrawWarningDialog(ctk.CTkToplevel):
    """Explicit warning modal shown before withdrawing funds from standalone savings."""

    def __init__(
        self,
        parent,
        amount,
        current_balance,
        currency,
        apy=4.0,
        years=5,
        source="General",
        note="",
        lang=None,
    ):
        super().__init__(parent)
        lang = normalize_lang(lang if lang is not None else getattr(parent, "language", "en"))
        self.title(tr(lang, "sav_withdraw_warn_title"))
        self.configure(fg_color=UI_THEME["bg"])
        _center_window(self, parent, 530, 395)
        self.resizable(False, False)
        self.transient(parent)
        self.confirmed = False

        fonts = getattr(parent, "fonts", None)
        f18b = fonts["18b"] if fonts else ctk.CTkFont(size=18, weight="bold")
        f13 = fonts["13"] if fonts else ctk.CTkFont(size=13)
        f12 = fonts["12"] if fonts else ctk.CTkFont(size=12)
        f12b = fonts["12b"] if fonts else ctk.CTkFont(size=12, weight="bold")

        badge = ctk.CTkLabel(
            self,
            text=tr(lang, "sav_withdraw_warn_badge"),
            font=f12b,
            fg_color=("#FEE2E2", "#450A0A"),
            text_color=("#B91C1C", "#FCA5A5"),
            corner_radius=12,
            height=28,
        )
        badge.pack(pady=(20, 10))

        ctk.CTkLabel(
            self,
            text=tr(lang, "sav_withdraw_warn_prompt", cur=currency, amount=f"{amount:,.2f}"),
            font=f13,
            text_color=UI_THEME["muted"],
        ).pack(pady=(0, 2))

        title_detail = tr_savings_source(lang, source)
        if note:
            title_detail = f"“{note}”  •  {title_detail}"
        ctk.CTkLabel(
            self,
            text=title_detail,
            font=f18b,
            text_color=UI_THEME["text"],
        ).pack(pady=(0, 14))

        info_frame = ctk.CTkFrame(
            self,
            fg_color=UI_THEME["surface"],
            border_width=1,
            border_color=("#FCA5A5", "#7F1D1D"),
            corner_radius=12,
        )
        info_frame.pack(fill="x", padx=24, pady=(0, 16))

        after_bal = max(0.0, round(current_balance - amount, 2))
        drop_pct = (amount / current_balance * 100.0) if current_balance > 0 else 100.0
        lines = [
            tr(
                lang,
                "sav_withdraw_warn_balance",
                cur=currency,
                before=f"{current_balance:,.2f}",
                after=f"{after_bal:,.2f}",
                pct=f"{drop_pct:.1f}",
            ),
            tr(lang, "sav_withdraw_warn_note"),
        ]
        if apy > 0 and years > 0:
            future_val = amount * ((1.0 + apy / 100.0 / 12.0) ** (years * 12))
            lines.append(
                tr(
                    lang,
                    "sav_withdraw_warn_growth",
                    apy=f"{apy:g}",
                    years=years,
                    cur=currency,
                    amount=f"{amount:,.2f}",
                    future=f"{future_val:,.2f}",
                )
            )
        lines.append(tr(lang, "sav_withdraw_warn_question"))

        for idx, line in enumerate(lines):
            ctk.CTkLabel(
                info_frame,
                text=line,
                font=f12b if idx == 0 else f12,
                text_color=("#B91C1C", "#FCA5A5") if idx == 0 else UI_THEME["text"],
                justify="left",
                anchor="w",
                wraplength=445,
            ).pack(fill="x", padx=14, pady=(10 if idx == 0 else 4, 10 if idx == len(lines) - 1 else 4))

        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(fill="x", padx=24, pady=(0, 16))
        btn_frame.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkButton(
            btn_frame,
            text=tr(lang, "sav_withdraw_cancel_btn"),
            fg_color=("#0D9488", "#14B8A6"),
            hover_color=("#0F766E", "#0D9488"),
            text_color="#FFFFFF",
            font=f12b,
            height=38,
            corner_radius=9,
            command=lambda: self._finish(False),
        ).grid(row=0, column=0, sticky="ew", padx=(0, 6))

        ctk.CTkButton(
            btn_frame,
            text=tr(lang, "sav_withdraw_confirm_btn"),
            fg_color=UI_THEME["danger"],
            hover_color=UI_THEME["danger_hover"],
            text_color="#FFFFFF",
            font=f12b,
            height=38,
            corner_radius=9,
            command=lambda: self._finish(True),
        ).grid(row=0, column=1, sticky="ew", padx=(6, 0))

        self.bind("<Escape>", lambda _e: self._finish(False))
        self.protocol("WM_DELETE_WINDOW", lambda: self._finish(False))
        self.grab_set()
        self.focus_force()

    def _finish(self, confirmed):
        self.confirmed = bool(confirmed)
        self.grab_release()
        self.destroy()


class PresetManagerDialog(ctk.CTkToplevel):
    """Modal dialog for viewing, adding, editing, and deleting quick spending presets."""

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.lang = app.language
        self.fonts = app.fonts
        self.editing_preset_id = None
        self._row_pool = []
        self._empty_label = None

        self.title(tr(self.lang, "pm_title"))
        self.configure(fg_color=UI_THEME["bg"])
        _center_window(self, parent, 770, 595)
        self.minsize(660, 490)
        self.transient(parent)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_form()
        self._build_list()
        self._render_list()

        self.bind("<Escape>", lambda _e: self._close())
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.grab_set()
        self.focus_force()

    def _build_form(self):
        form = ctk.CTkFrame(self, **_card_kwargs(radius=12))
        form.grid(row=0, column=0, padx=16, pady=(14, 10), sticky="ew")
        form.grid_columnconfigure((0, 1, 2), weight=1)

        self.header_lbl = ctk.CTkLabel(
            form,
            text=tr(self.lang, "pm_add_hdr"),
            font=self.fonts["15b"],
            text_color=UI_THEME["text"],
        )
        self.header_lbl.grid(row=0, column=0, columnspan=3, padx=14, pady=(12, 8), sticky="w")

        self.label_entry = ctk.CTkEntry(
            form, placeholder_text=tr(self.lang, "pm_ph_label"), **_entry_kwargs(32)
        )
        self.label_entry.grid(row=1, column=0, padx=(14, 6), pady=(0, 8), sticky="ew")

        self.desc_entry = ctk.CTkEntry(
            form, placeholder_text=tr(self.lang, "pm_ph_desc"), **_entry_kwargs(32)
        )
        self.desc_entry.grid(row=1, column=1, padx=6, pady=(0, 8), sticky="ew")

        self.price_entry = ctk.CTkEntry(
            form, placeholder_text=tr(self.lang, "pm_ph_price", cur=self.app.currency), **_entry_kwargs(32)
        )
        self.price_entry.grid(row=1, column=2, padx=(6, 14), pady=(0, 8), sticky="ew")

        self.cat_menu = ctk.CTkOptionMenu(
            form, values=[tr_category(self.lang, c) for c in CATEGORIES], **_option_kwargs(30)
        )
        self.cat_menu.set(tr_category(self.lang, "Gaming"))
        self.cat_menu.grid(row=2, column=0, padx=(14, 6), pady=(0, 10), sticky="ew")

        self.type_menu = ctk.CTkOptionMenu(
            form, values=[tr_type(self.lang, t) for t in EXPENSE_TYPES], **_option_kwargs(30)
        )
        self.type_menu.set(tr_type(self.lang, "Everyday Expense"))
        self.type_menu.grid(row=2, column=1, padx=6, pady=(0, 10), sticky="ew")

        self.nec_menu = ctk.CTkOptionMenu(
            form, values=[tr_necessity(self.lang, n) for n in NECESSITY_LEVELS], **_option_kwargs(30)
        )
        self.nec_menu.set(tr_necessity(self.lang, "Unnecessary"))
        self.nec_menu.grid(row=2, column=2, padx=(6, 14), pady=(0, 10), sticky="ew")

        actions = ctk.CTkFrame(form, fg_color="transparent")
        actions.grid(row=3, column=0, columnspan=3, padx=14, pady=(0, 14), sticky="ew")

        self.save_btn = ctk.CTkButton(
            actions,
            text=tr(self.lang, "pm_btn_add"),
            command=self._save_preset,
            fg_color=UI_THEME["primary"],
            hover_color=UI_THEME["primary_hover"],
            font=self.fonts["12b"],
            height=34,
            corner_radius=8,
        )
        self.save_btn.pack(side="left", padx=(0, 8))

        self.cancel_edit_btn = ctk.CTkButton(
            actions,
            text=tr(self.lang, "pm_btn_cancel"),
            font=self.fonts["12"],
            command=self._reset_form,
            **_secondary_btn_kwargs(34),
        )
        self.cancel_edit_btn.pack_forget()

        ctk.CTkButton(
            actions,
            text=tr(self.lang, "pm_btn_restore"),
            font=self.fonts["12"],
            command=self._restore_defaults,
            **_secondary_btn_kwargs(34),
        ).pack(side="right")

    def _build_list(self):
        container = ctk.CTkFrame(self, **_card_kwargs(radius=12))
        container.grid(row=1, column=0, padx=16, pady=(0, 14), sticky="nsew")
        container.grid_columnconfigure(0, weight=1)
        container.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            container,
            text=tr(self.lang, "pm_list_hdr"),
            font=self.fonts["14b"],
            text_color=UI_THEME["text"],
        ).grid(row=0, column=0, padx=14, pady=(12, 6), sticky="w")

        self.list_scroll = _tune_scrollable(ctk.CTkScrollableFrame(container, fg_color="transparent"))
        self.list_scroll.grid(row=1, column=0, padx=8, pady=(0, 10), sticky="nsew")
        self.list_scroll.grid_columnconfigure(0, weight=1)

    def _create_preset_row(self):
        slot = {"pid": None, "sig": None, "nec_is_want": None, "visible": False}
        row = ctk.CTkFrame(self.list_scroll, **_card_kwargs(radius=10, surface="surface_alt"))
        row.grid_columnconfigure(1, weight=1)

        lbl_name = ctk.CTkLabel(
            row, text="", font=self.fonts["13b"], text_color=UI_THEME["text"], width=170, anchor="w"
        )
        lbl_name.grid(row=0, column=0, padx=(12, 6), pady=8, sticky="w")

        lbl_info = ctk.CTkLabel(
            row, text="", font=self.fonts["12"], text_color=UI_THEME["muted"], anchor="w"
        )
        lbl_info.grid(row=0, column=1, padx=6, pady=8, sticky="ew")

        lbl_nec = ctk.CTkLabel(
            row,
            text="",
            font=self.fonts["11b"],
            width=88,
            height=22,
            corner_radius=6,
        )
        lbl_nec.grid(row=0, column=2, padx=6, pady=8)

        ctk.CTkButton(
            row,
            text="✎",
            width=30,
            height=28,
            corner_radius=7,
            fg_color="transparent",
            hover_color=UI_THEME["ghost_hover"],
            text_color=UI_THEME["muted"],
            command=lambda s=slot: self._start_edit(s["pid"]),
        ).grid(row=0, column=3, padx=(2, 2), pady=7)

        ctk.CTkButton(
            row,
            text="✕",
            width=30,
            height=28,
            corner_radius=7,
            fg_color="transparent",
            hover_color=UI_THEME["danger"],
            text_color=UI_THEME["danger"],
            command=lambda s=slot: self._delete_preset(s["pid"]),
        ).grid(row=0, column=4, padx=(2, 10), pady=7)

        slot.update({"frame": row, "lbl_name": lbl_name, "lbl_info": lbl_info, "lbl_nec": lbl_nec})
        return slot

    def _render_list(self):
        presets = self.app.presets
        if not presets:
            for slot in self._row_pool:
                if slot["visible"]:
                    slot["frame"].grid_remove()
                    slot["visible"] = False
            if self._empty_label is None:
                self._empty_label = ctk.CTkLabel(
                    self.list_scroll,
                    text=tr(self.lang, "pm_empty"),
                    text_color=UI_THEME["muted"],
                    font=self.fonts["12"],
                )
            self._empty_label.grid(row=0, column=0, pady=24)
            return

        if self._empty_label is not None:
            self._empty_label.grid_remove()

        currency = self.app.currency
        for idx, preset in enumerate(presets):
            if idx < len(self._row_pool):
                slot = self._row_pool[idx]
            else:
                slot = self._create_preset_row()
                self._row_pool.append(slot)

            pid = preset.get("id")
            nec = preset.get("necessity", "Essential")
            is_want = nec == "Unnecessary"
            label_text = preset.get("label", preset.get("description", "Preset"))
            price_val = float(preset.get("price", 0.0))
            price_str = f"{currency}{price_val:,.2f}" if price_val > 0 else tr(self.lang, "pm_var_price")
            cat_disp = tr_category(self.lang, preset.get("category", "Other"))
            info_text = f"{preset.get('description', '')} • {cat_disp} • {price_str}"

            sig = (pid, label_text, info_text, is_want, self.lang)
            if slot["sig"] != sig:
                slot["pid"] = pid
                slot["lbl_name"].configure(text=label_text)
                slot["lbl_info"].configure(text=info_text)
                if slot["nec_is_want"] != is_want:
                    slot["lbl_nec"].configure(
                        text=tr(self.lang, "pm_badge_want") if is_want else tr(self.lang, "pm_badge_need"),
                        fg_color=UI_THEME["badge_want_bg"] if is_want else UI_THEME["badge_need_bg"],
                        text_color=UI_THEME["badge_want_fg"] if is_want else UI_THEME["badge_need_fg"],
                    )
                    slot["nec_is_want"] = is_want
                slot["sig"] = sig

            if not slot["visible"]:
                slot["frame"].grid(row=idx, column=0, pady=4, sticky="ew")
                slot["visible"] = True

        for idx in range(len(presets), len(self._row_pool)):
            slot = self._row_pool[idx]
            if slot["visible"]:
                slot["frame"].grid_remove()
                slot["visible"] = False

    def _save_preset(self):
        label = self.label_entry.get().strip()
        desc = self.desc_entry.get().strip()
        raw_price = self.price_entry.get().strip().replace(",", ".")

        if not label and not desc:
            messagebox.showwarning(
                tr(self.lang, "dlg_missing_info_title"),
                tr(self.lang, "dlg_missing_preset_info"),
                parent=self,
            )
            return
        if not label:
            label = desc
        if not desc:
            desc = label

        price = 0.0
        if raw_price:
            try:
                price = float(raw_price)
                if price < 0:
                    raise ValueError
            except ValueError:
                messagebox.showwarning(
                    tr(self.lang, "dlg_invalid_price_title"),
                    tr(self.lang, "dlg_invalid_preset_price"),
                    parent=self,
                )
                return

        preset_data = {
            "label": label,
            "description": desc,
            "price": round(price, 2),
            "category": canon_category(self.cat_menu.get()),
            "type": canon_type(self.type_menu.get()),
            "necessity": canon_necessity(self.nec_menu.get()),
        }

        if self.editing_preset_id is not None:
            for item in self.app.presets:
                if item.get("id") == self.editing_preset_id:
                    item.update(preset_data)
                    break
        else:
            preset_data["id"] = _next_id(self.app.presets)
            self.app.presets.append(preset_data)

        self.app.save_config()
        self.app.render_presets_bar()
        self.app.render_wishlist_preset_bar()
        self._reset_form()
        self._render_list()

    def _start_edit(self, preset_id):
        target = next((p for p in self.app.presets if p.get("id") == preset_id), None)
        if not target:
            return

        self.editing_preset_id = preset_id
        self.header_lbl.configure(text=tr(self.lang, "pm_edit_hdr", label=target.get("label", "")))
        self.save_btn.configure(text=tr(self.lang, "pm_btn_save"))
        self.cancel_edit_btn.pack(side="left", padx=(0, 8))

        self.label_entry.delete(0, "end")
        self.label_entry.insert(0, target.get("label", ""))

        self.desc_entry.delete(0, "end")
        self.desc_entry.insert(0, target.get("description", ""))

        self.price_entry.delete(0, "end")
        if float(target.get("price", 0.0)) > 0:
            self.price_entry.insert(0, f"{float(target['price']):.2f}")

        cat = target.get("category", "Other")
        self.cat_menu.set(tr_category(self.lang, cat if cat in CATEGORIES else "Other"))
        self.type_menu.set(tr_type(self.lang, target.get("type", "Everyday Expense")))
        self.nec_menu.set(tr_necessity(self.lang, target.get("necessity", "Unnecessary")))

    def _reset_form(self):
        self.editing_preset_id = None
        self.header_lbl.configure(text=tr(self.lang, "pm_add_hdr"))
        self.save_btn.configure(text=tr(self.lang, "pm_btn_add"))
        self.cancel_edit_btn.pack_forget()

        self.label_entry.delete(0, "end")
        self.desc_entry.delete(0, "end")
        self.price_entry.delete(0, "end")

    def _delete_preset(self, preset_id):
        if self.editing_preset_id == preset_id:
            self._reset_form()
        self.app.presets = [p for p in self.app.presets if p.get("id") != preset_id]
        self.app.save_config()
        self.app.render_presets_bar()
        self.app.render_wishlist_preset_bar()
        self._render_list()

    def _restore_defaults(self):
        if messagebox.askyesno(
            tr(self.lang, "pm_restore_title"),
            tr(self.lang, "pm_restore_msg"),
            parent=self,
        ):
            self.app.presets = copy.deepcopy(DEFAULT_PRESETS)
            self.app.save_config()
            self.app.render_presets_bar()
            self.app.render_wishlist_preset_bar()
            self._reset_form()
            self._render_list()

    def _close(self):
        self.grab_release()
        self.destroy()


class RecurringGroupsManagerDialog(ctk.CTkToplevel):
    """Modal dialog for creating, renaming, and deleting custom recurring bill folders."""

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.lang = app.language
        self.fonts = app.fonts
        self.editing_group_name = None

        self.title(tr(self.lang, "rg_title"))
        self.configure(fg_color=UI_THEME["bg"])
        _center_window(self, parent, 540, 480)
        self.minsize(460, 400)
        self.transient(parent)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_form()
        self._build_list()
        self._render_list()

        self.bind("<Escape>", lambda _e: self._close())
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.grab_set()
        self.focus_force()

    def _build_form(self):
        form = ctk.CTkFrame(self, **_card_kwargs(radius=12))
        form.grid(row=0, column=0, padx=16, pady=(14, 10), sticky="ew")
        form.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            form,
            text=tr(self.lang, "rg_title"),
            font=self.fonts["15b"],
            text_color=UI_THEME["text"],
            anchor="w",
        ).grid(row=0, column=0, columnspan=3, padx=14, pady=(12, 2), sticky="ew")

        ctk.CTkLabel(
            form,
            text=tr(self.lang, "rg_subtitle"),
            font=self.fonts["11"],
            text_color=UI_THEME["muted"],
            anchor="w",
            wraplength=480,
            justify="left",
        ).grid(row=1, column=0, columnspan=3, padx=14, pady=(0, 10), sticky="ew")

        self.name_entry = ctk.CTkEntry(
            form,
            placeholder_text=tr(self.lang, "rg_ph_name"),
            font=self.fonts["12"],
            **_entry_kwargs(34),
        )
        self.name_entry.grid(row=2, column=0, padx=(14, 6), pady=(0, 14), sticky="ew")
        self.name_entry.bind("<Return>", lambda _e: self._save_group())

        self.save_btn = ctk.CTkButton(
            form,
            text=tr(self.lang, "rg_btn_add"),
            width=96,
            height=34,
            corner_radius=9,
            fg_color=UI_THEME["primary"],
            hover_color=UI_THEME["primary_hover"],
            font=self.fonts["12b"],
            command=self._save_group,
        )
        self.save_btn.grid(row=2, column=1, padx=(0, 6), pady=(0, 14))

        self.cancel_btn = ctk.CTkButton(
            form,
            text=tr(self.lang, "rg_btn_cancel"),
            width=76,
            font=self.fonts["12"],
            command=self._reset_form,
            **_secondary_btn_kwargs(34),
        )
        self.cancel_btn.grid(row=2, column=2, padx=(0, 14), pady=(0, 14))
        self.cancel_btn.grid_remove()

    def _build_list(self):
        list_card = ctk.CTkFrame(self, **_card_kwargs(radius=12))
        list_card.grid(row=1, column=0, padx=16, pady=(0, 10), sticky="nsew")
        list_card.grid_columnconfigure(0, weight=1)
        list_card.grid_rowconfigure(0, weight=1)

        self.scroll = _tune_scrollable(ctk.CTkScrollableFrame(list_card, fg_color="transparent"))
        self.scroll.grid(row=0, column=0, padx=8, pady=8, sticky="nsew")
        self.scroll.grid_columnconfigure(0, weight=1)

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=2, column=0, padx=16, pady=(0, 14), sticky="ew")
        ctk.CTkButton(
            footer,
            text=tr(self.lang, "rg_btn_close"),
            width=100,
            font=self.fonts["12b"],
            command=self._close,
            **_secondary_btn_kwargs(32),
        ).pack(side="right")

    def _render_list(self):
        for child in self.scroll.winfo_children():
            child.destroy()

        groups = list(self.app.recurring_groups)
        if not groups:
            ctk.CTkLabel(
                self.scroll,
                text=tr(self.lang, "rg_empty"),
                font=self.fonts["12"],
                text_color=UI_THEME["muted"],
                justify="center",
            ).grid(row=0, column=0, pady=36)
            return

        for idx, gname in enumerate(groups):
            row = ctk.CTkFrame(self.scroll, **_card_kwargs(radius=10, surface="surface_alt"))
            row.grid(row=idx, column=0, padx=2, pady=4, sticky="ew")
            row.grid_columnconfigure(0, weight=1)

            ctk.CTkLabel(
                row,
                text=f"📁  {gname}",
                font=self.fonts["13b"],
                text_color=UI_THEME["text"],
                anchor="w",
            ).grid(row=0, column=0, padx=(12, 8), pady=9, sticky="ew")

            cnt = self.app.count_bills_in_group(gname)
            cnt_txt = tr(self.lang, "rg_bills_count_1") if cnt == 1 else tr(self.lang, "rg_bills_count", count=cnt)
            ctk.CTkLabel(
                row,
                text=cnt_txt,
                font=self.fonts["11b"],
                fg_color=UI_THEME["badge_rec_bg"],
                text_color=UI_THEME["badge_rec_fg"],
                corner_radius=6,
                height=22,
                padx=8,
            ).grid(row=0, column=1, padx=(4, 6), pady=9)

            ctk.CTkButton(
                row,
                text="✎",
                width=28,
                height=26,
                corner_radius=7,
                fg_color="transparent",
                hover_color=UI_THEME["ghost_hover"],
                text_color=UI_THEME["muted"],
                command=lambda n=gname: self._start_edit(n),
            ).grid(row=0, column=2, padx=(2, 2), pady=9)

            ctk.CTkButton(
                row,
                text="✕",
                width=28,
                height=26,
                corner_radius=7,
                fg_color="transparent",
                hover_color=UI_THEME["danger"],
                text_color=UI_THEME["danger"],
                command=lambda n=gname: self._delete_group(n),
            ).grid(row=0, column=3, padx=(2, 10), pady=9)

    def _start_edit(self, name):
        self.editing_group_name = name
        self.name_entry.delete(0, "end")
        self.name_entry.insert(0, name)
        self.save_btn.configure(text=tr(self.lang, "rg_btn_save"))
        self.cancel_btn.grid()
        self.name_entry.focus()

    def _reset_form(self):
        self.editing_group_name = None
        self.name_entry.delete(0, "end")
        self.save_btn.configure(text=tr(self.lang, "rg_btn_add"))
        self.cancel_btn.grid_remove()

    def _save_group(self):
        name = self.name_entry.get().strip()
        if not name or name == UNGROUPED_REC_GROUP_KEY:
            messagebox.showwarning(
                tr(self.lang, "dlg_rg_missing_title"),
                tr(self.lang, "dlg_rg_missing_msg"),
                parent=self,
            )
            return

        if self.editing_group_name is not None:
            old_name = self.editing_group_name
            if not self.app.rename_recurring_group(old_name, name):
                messagebox.showwarning(
                    tr(self.lang, "dlg_rg_dup_title"),
                    tr(self.lang, "dlg_rg_dup_msg", name=name),
                    parent=self,
                )
                return
            self.app._show_toast(tr(self.lang, "toast_rg_renamed", name=name))
        else:
            if not self.app.add_recurring_group(name):
                messagebox.showwarning(
                    tr(self.lang, "dlg_rg_dup_title"),
                    tr(self.lang, "dlg_rg_dup_msg", name=name),
                    parent=self,
                )
                return
            self.app._show_toast(tr(self.lang, "toast_rg_added", name=name))

        self._reset_form()
        self._render_list()

    def _delete_group(self, name):
        if not messagebox.askyesno(
            tr(self.lang, "dlg_rg_del_title"),
            tr(self.lang, "dlg_rg_del_msg", name=name),
            parent=self,
        ):
            return
        if self.editing_group_name == name:
            self._reset_form()
        if self.app.delete_recurring_group(name):
            self.app._show_toast(tr(self.lang, "toast_rg_deleted", name=name), kind="warn")
        self._render_list()

    def _close(self):
        self.grab_release()
        self.destroy()


def _hex_to_win32_colorref(hex_color: str):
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


def _resolve_theme_color(color_entry, is_dark: bool) -> str:
    """Resolve a (light, dark) tuple or single hex string from UI_THEME."""
    if isinstance(color_entry, (tuple, list)) and len(color_entry) >= 2:
        return color_entry[1] if is_dark else color_entry[0]
    return str(color_entry or "")


def _apply_dwm_titlebar_colors(hwnd: int, is_dark: bool, caption_hex: str, text_hex: str, border_hex: str) -> bool:
    """Apply Windows 11/10 DWM dark/light glyph mode, caption color, text color, border color, and rounded corners."""
    if not sys.platform.startswith("win") or not hwnd:
        return False
    try:
        import ctypes

        dwmapi = ctypes.windll.dwmapi
        user32 = ctypes.windll.user32

        # 1. Dark/light mode for native minimize/maximize/close glyphs & hover plates
        dark_val = ctypes.c_int(1 if is_dark else 0)
        if dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark_val), ctypes.sizeof(dark_val)) != 0:
            dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(dark_val), ctypes.sizeof(dark_val))

        # 2. Windows 11 rounded corners (DWMWA_WINDOW_CORNER_PREFERENCE = 33, DWMWCP_ROUND = 2)
        corner_pref = ctypes.c_int(2)
        dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner_pref), ctypes.sizeof(corner_pref))

        # 3. Windows 11 seamless themed caption bar (DWMWA_CAPTION_COLOR = 35)
        cap_ref = _hex_to_win32_colorref(caption_hex)
        if cap_ref is not None:
            c_cap = ctypes.c_uint32(cap_ref)
            dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(c_cap), ctypes.sizeof(c_cap))

        # 4. Windows 11 themed caption title text (DWMWA_TEXT_COLOR = 36)
        txt_ref = _hex_to_win32_colorref(text_hex)
        if txt_ref is not None:
            c_txt = ctypes.c_uint32(txt_ref)
            dwmapi.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(c_txt), ctypes.sizeof(c_txt))

        # 5. Windows 11 subtle theme-accented 1px outer window border (DWMWA_BORDER_COLOR = 34)
        brd_ref = _hex_to_win32_colorref(border_hex)
        if brd_ref is not None:
            c_brd = ctypes.c_uint32(brd_ref)
            dwmapi.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(c_brd), ctypes.sizeof(c_brd))

        # Repaint non-client titlebar frame without withdrawing or deactivating the window
        # SWP_NOSIZE (0x01) | SWP_NOMOVE (0x02) | SWP_NOZORDER (0x04) | SWP_NOACTIVATE (0x10) | SWP_FRAMECHANGED (0x20)
        user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0037)
        return True
    except Exception:
        return False


def _apply_windows_titlebar_mode(widget, color_mode: str = None):
    """Update Windows 11/10 DWM titlebar colors & dark/light glyph mode in-place without calling withdraw()."""
    if not sys.platform.startswith("win"):
        return
    try:
        if not widget.winfo_exists():
            return
    except Exception:
        return

    mode = (color_mode or "").lower()
    if mode not in ("dark", "light"):
        try:
            mode = (ctk.get_appearance_mode() or "dark").lower()
        except Exception:
            mode = "dark"
    is_dark = mode == "dark"

    caption_hex = _resolve_theme_color(UI_THEME.get("bg"), is_dark)
    text_hex = _resolve_theme_color(UI_THEME.get("text"), is_dark)
    border_base = _resolve_theme_color(UI_THEME.get("border_strong"), is_dark)
    primary_hex = _resolve_theme_color(UI_THEME.get("primary"), is_dark)
    border_hex = _blend_hex_colors(border_base, primary_hex, 0.42) if border_base and primary_hex else border_base

    try:
        import ctypes

        wid = widget.winfo_id()
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(wid) or user32.GetAncestor(wid, 2)
        if not hwnd:
            if not getattr(widget, "_titlebar_retry_pending", False):
                widget._titlebar_retry_pending = True

                def _retry():
                    try:
                        widget._titlebar_retry_pending = False
                        _apply_windows_titlebar_mode(widget, None)
                    except Exception:
                        pass

                widget.after(20, _retry)
            return
        _apply_dwm_titlebar_colors(hwnd, is_dark, caption_hex, text_hex, border_hex)
    except Exception:
        pass


class CalendarPickerPopup(ctk.CTkToplevel):
    """Themed, localized visual calendar popup with fast month/year switching."""

    def __init__(
        self,
        master,
        *,
        anchor_widget,
        lang_getter,
        initial_date=None,
        on_select=None,
        allow_clear=False,
        fonts=None,
        title=None,
    ):
        super().__init__(master)
        self._anchor = anchor_widget
        self._lang_getter = lang_getter
        self._on_select = on_select
        self._allow_clear = bool(allow_clear)
        self._fonts = fonts or {}
        self._today = date.today()
        self._selected = initial_date if isinstance(initial_date, date) else None
        base_dt = self._selected or self._today
        self._view_year = base_dt.year
        self._view_month = base_dt.month

        lang = self._lang()
        self.title(title or tr(lang, "cal_pick_date"))
        self.resizable(False, False)
        self.configure(fg_color=UI_THEME["bg"])
        try:
            self.transient(master)
        except Exception:
            pass
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Escape>", lambda _e: self._close())

        self._day_buttons = []
        self._cal = calendar.Calendar(firstweekday=0)
        self._build_ui()
        self._render_month()
        self._position_near_anchor()
        self.after(20, self._ensure_visible)

    def _lang(self):
        try:
            return normalize_lang(self._lang_getter())
        except Exception:
            return "en"

    def _t(self, key, **kwargs):
        return tr(self._lang(), key, **kwargs)

    def _font(self, key, fallback_size=12, bold=False):
        if key in self._fonts:
            return self._fonts[key]
        return ctk.CTkFont(
            family=UI_FONT_FAMILY,
            size=fallback_size,
            weight="bold" if bold else "normal",
        )

    def _ensure_visible(self):
        try:
            if not self.winfo_exists():
                return
            _apply_windows_titlebar_mode(self)
            self.lift()
            self.focus_force()
            self.grab_set()
        except Exception:
            pass

    def _position_near_anchor(self):
        self.update_idletasks()
        req_w = max(316, self.winfo_reqwidth())
        req_h = max(324, self.winfo_reqheight())
        scr_w = self.winfo_screenwidth()
        scr_h = self.winfo_screenheight()

        try:
            ax = self._anchor.winfo_rootx()
            ay = self._anchor.winfo_rooty()
            ah = self._anchor.winfo_height()
            x = ax
            y = ay + ah + 4
            if y + req_h > scr_h - 48:
                y = ay - req_h - 4
        except Exception:
            x = (scr_w - req_w) // 2
            y = (scr_h - req_h) // 2

        x = max(8, min(x, scr_w - req_w - 8))
        y = max(8, min(y, scr_h - req_h - 48))
        self.geometry(f"{req_w}x{req_h}+{x}+{y}")

    def _build_ui(self):
        lang = self._lang()
        card = ctk.CTkFrame(self, **_card_kwargs(radius=12))
        card.pack(fill="both", expand=True, padx=10, pady=10)
        card.grid_columnconfigure(0, weight=1)

        # Navigation bar: [ ‹ ] [ Month ▼ ] [ Year ▼ ] [ › ]
        nav = ctk.CTkFrame(card, fg_color="transparent")
        nav.grid(row=0, column=0, padx=10, pady=(10, 8), sticky="ew")
        nav.grid_columnconfigure(1, weight=1)

        self._prev_btn = ctk.CTkButton(
            nav,
            text="‹",
            width=30,
            command=self._prev_month,
            font=self._font("14b", 14, True),
            **_secondary_btn_kwargs(30),
        )
        self._prev_btn.grid(row=0, column=0, padx=(0, 6))
        _ToolTip(self._prev_btn, lambda: self._t("cal_prev_month"))

        self._month_names = list(FULL_MONTHS.get(lang, FULL_MONTHS["en"]))
        self._month_menu = ctk.CTkOptionMenu(
            nav,
            values=self._month_names,
            command=self._on_month_selected,
            width=126,
            font=self._font("12b", 12, True),
            **_option_kwargs(30),
        )
        self._month_menu.grid(row=0, column=1, padx=(0, 6), sticky="ew")

        min_yr = min(self._today.year - 10, self._view_year - 2)
        max_yr = max(self._today.year + 20, self._view_year + 5)
        self._year_values = [str(y) for y in range(min_yr, max_yr + 1)]
        self._year_menu = ctk.CTkOptionMenu(
            nav,
            values=self._year_values,
            command=self._on_year_selected,
            width=82,
            font=self._font("12b", 12, True),
            **_option_kwargs(30),
        )
        self._year_menu.grid(row=0, column=2, padx=(0, 6))

        self._next_btn = ctk.CTkButton(
            nav,
            text="›",
            width=30,
            command=self._next_month,
            font=self._font("14b", 14, True),
            **_secondary_btn_kwargs(30),
        )
        self._next_btn.grid(row=0, column=3)
        _ToolTip(self._next_btn, lambda: self._t("cal_next_month"))

        # Weekday headers (Mon..Sun)
        wk_frame = ctk.CTkFrame(card, fg_color="transparent")
        wk_frame.grid(row=1, column=0, padx=10, pady=(0, 4), sticky="ew")
        weekdays = SHORT_WEEKDAYS.get(lang, SHORT_WEEKDAYS["en"])
        for col, wd in enumerate(weekdays):
            wk_frame.grid_columnconfigure(col, weight=1, uniform="cal_col")
            ctk.CTkLabel(
                wk_frame,
                text=wd,
                font=self._font("11b", 11, True),
                text_color=UI_THEME["muted"],
                anchor="center",
            ).grid(row=0, column=col, sticky="ew")

        # 6x7 day grid (fixed row count prevents jitter across months)
        grid_frame = ctk.CTkFrame(card, fg_color="transparent")
        grid_frame.grid(row=2, column=0, padx=10, pady=(0, 8), sticky="nsew")
        for col in range(7):
            grid_frame.grid_columnconfigure(col, weight=1, uniform="cal_col")
        for row in range(6):
            row_btns = []
            for col in range(7):
                btn = ctk.CTkButton(
                    grid_frame,
                    text="",
                    width=36,
                    height=32,
                    corner_radius=8,
                    fg_color="transparent",
                    hover_color=UI_THEME["surface_hover"],
                    text_color=UI_THEME["text"],
                    font=self._font("12", 12, False),
                )
                btn.grid(row=row, column=col, padx=2, pady=2, sticky="ew")
                row_btns.append(btn)
            self._day_buttons.append(row_btns)

        # Footer: Today | [Clear] | Cancel
        footer = ctk.CTkFrame(card, fg_color="transparent")
        footer.grid(row=3, column=0, padx=10, pady=(2, 10), sticky="ew")
        footer.grid_columnconfigure(0, weight=1)

        left_btns = ctk.CTkFrame(footer, fg_color="transparent")
        left_btns.grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            left_btns,
            text=self._t("cal_today"),
            width=76,
            fg_color=UI_THEME["primary"],
            hover_color=UI_THEME["primary_hover"],
            text_color="#FFFFFF",
            font=self._font("11b", 11, True),
            height=28,
            corner_radius=8,
            command=self._pick_today,
        ).pack(side="left", padx=(0, 6))

        if self._allow_clear:
            ctk.CTkButton(
                left_btns,
                text=self._t("cal_clear"),
                width=72,
                font=self._font("11", 11, False),
                command=self._pick_clear,
                **_secondary_btn_kwargs(28),
            ).pack(side="left")

        ctk.CTkButton(
            footer,
            text=self._t("cal_cancel"),
            width=72,
            font=self._font("11", 11, False),
            command=self._close,
            **_secondary_btn_kwargs(28),
        ).grid(row=0, column=1, sticky="e")

    def _render_month(self):
        self._month_menu.set(self._month_names[self._view_month - 1])
        yr_str = str(self._view_year)
        if yr_str not in self._year_values:
            self._year_values = sorted(set(self._year_values + [yr_str]), key=int)
            self._year_menu.configure(values=self._year_values)
        self._year_menu.set(yr_str)

        weeks = self._cal.monthdatescalendar(self._view_year, self._view_month)
        while len(weeks) < 6:
            last_day = weeks[-1][-1]
            weeks.append([last_day + timedelta(days=i) for i in range(1, 8)])

        f_norm = self._font("12", 12, False)
        f_bold = self._font("12b", 12, True)

        for r_idx in range(6):
            for c_idx in range(7):
                day_dt = weeks[r_idx][c_idx]
                btn = self._day_buttons[r_idx][c_idx]
                in_month = day_dt.month == self._view_month
                is_selected = self._selected == day_dt
                is_today = day_dt == self._today

                if is_selected:
                    btn.configure(
                        text=str(day_dt.day),
                        fg_color=UI_THEME["primary"],
                        hover_color=UI_THEME["primary_hover"],
                        text_color="#FFFFFF",
                        border_width=0,
                        font=f_bold,
                        command=lambda d=day_dt: self._pick_date(d),
                    )
                elif is_today:
                    btn.configure(
                        text=str(day_dt.day),
                        fg_color=UI_THEME["surface_alt"],
                        hover_color=UI_THEME["surface_hover"],
                        text_color=UI_THEME["primary"],
                        border_width=2,
                        border_color=UI_THEME["primary"],
                        font=f_bold,
                        command=lambda d=day_dt: self._pick_date(d),
                    )
                elif in_month:
                    btn.configure(
                        text=str(day_dt.day),
                        fg_color="transparent",
                        hover_color=UI_THEME["surface_hover"],
                        text_color=UI_THEME["text"],
                        border_width=0,
                        font=f_norm,
                        command=lambda d=day_dt: self._pick_date(d),
                    )
                else:
                    btn.configure(
                        text=str(day_dt.day),
                        fg_color="transparent",
                        hover_color=UI_THEME["surface_hover"],
                        text_color=UI_THEME["muted"],
                        border_width=0,
                        font=f_norm,
                        command=lambda d=day_dt: self._pick_date(d),
                    )

    def _prev_month(self):
        if self._view_month == 1:
            self._view_month = 12
            self._view_year -= 1
        else:
            self._view_month -= 1
        self._render_month()

    def _next_month(self):
        if self._view_month == 12:
            self._view_month = 1
            self._view_year += 1
        else:
            self._view_month += 1
        self._render_month()

    def _on_month_selected(self, label):
        try:
            self._view_month = self._month_names.index(label) + 1
            self._render_month()
        except ValueError:
            pass

    def _on_year_selected(self, label):
        try:
            self._view_year = int(label)
            self._render_month()
        except ValueError:
            pass

    def _pick_date(self, picked: date):
        cb = self._on_select
        self._close()
        if cb:
            cb(picked)

    def _pick_today(self):
        self._pick_date(date.today())

    def _pick_clear(self):
        cb = self._on_select
        self._close()
        if cb:
            cb(None)

    def _close(self):
        try:
            self.grab_release()
        except Exception:
            pass
        try:
            if self.winfo_exists():
                self.destroy()
        except Exception:
            pass


class DatePickerField(ctk.CTkFrame):
    """Drop-in CTkEntry-compatible date picker field backed by CalendarPickerPopup.

    Exposes `.get()` (returns strict 'YYYY-MM-DD' or ''), `.delete(0, 'end')`,
    `.insert(0, iso_str)`, `.set_date(...)`, `.configure(state=..., placeholder_text=...)`,
    and `.refresh_locale()` so existing form logic works seamlessly.
    """

    def __init__(
        self,
        master,
        *,
        lang_getter,
        fonts=None,
        placeholder_text="",
        allow_clear=False,
        height=32,
        font=None,
        initial_date="",
        on_change=None,
        popup_title_getter=None,
        **kwargs,
    ):
        frame_kw = {
            "height": height,
            "corner_radius": 8,
            "fg_color": UI_THEME["entry_bg"],
            "border_color": UI_THEME["entry_border"],
            "border_width": 1,
        }
        frame_kw.update(kwargs)
        super().__init__(master, **frame_kw)
        self.grid_propagate(False)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._lang_getter = lang_getter
        self._fonts = fonts or {}
        self._placeholder_text = str(placeholder_text or "")
        self._allow_clear = bool(allow_clear)
        self._on_change = on_change
        self._popup_title_getter = popup_title_getter
        self._state = "normal"
        self._iso_value = ""
        self._popup = None

        btn_font = font or self._fonts.get("12") or ctk.CTkFont(family=UI_FONT_FAMILY, size=12)
        inner_h = max(22, height - 4)

        self._btn = ctk.CTkButton(
            self,
            text="",
            height=inner_h,
            corner_radius=6,
            fg_color="transparent",
            hover_color=UI_THEME["surface_hover"],
            text_color=UI_THEME["text"],
            anchor="w",
            font=btn_font,
            command=self.open_calendar,
        )
        self._btn.grid(row=0, column=0, padx=(2, 2), pady=1, sticky="nsew")
        _ToolTip(self._btn, lambda: tr(self._lang(), "cal_tip_open"))

        self._clear_btn = ctk.CTkButton(
            self,
            text="✕",
            width=26,
            height=max(20, height - 6),
            corner_radius=6,
            fg_color="transparent",
            hover_color=UI_THEME["surface_hover"],
            text_color=UI_THEME["muted"],
            font=self._fonts.get("11b") or ctk.CTkFont(family=UI_FONT_FAMILY, size=11, weight="bold"),
            command=self.clear,
        )
        _ToolTip(self._clear_btn, lambda: tr(self._lang(), "cal_tip_clear"))

        self.set_date(initial_date, fire_callback=False)

    def _lang(self):
        try:
            return normalize_lang(self._lang_getter())
        except Exception:
            return "en"

    @staticmethod
    def _parse_iso(val):
        if isinstance(val, datetime):
            return val.date()
        if isinstance(val, date):
            return val
        s = str(val or "").strip()
        if not s:
            return None
        try:
            return datetime.strptime(s[:10], "%Y-%m-%d").date()
        except ValueError:
            return None

    def _refresh_display(self):
        dt = self._parse_iso(self._iso_value)
        if dt is not None:
            disp = format_short_date(self._lang(), dt, include_year=True)
            self._btn.configure(text=f"📅  {disp}", text_color=UI_THEME["text"])
            if self._allow_clear and self._state != "disabled":
                self._clear_btn.grid(row=0, column=1, padx=(0, 3), pady=2, sticky="e")
            else:
                self._clear_btn.grid_forget()
        else:
            ph = self._placeholder_text or tr(self._lang(), "cal_pick_date")
            self._btn.configure(text=f"📅  {ph}", text_color=UI_THEME["muted"])
            self._clear_btn.grid_forget()

    def get(self) -> str:
        return self._iso_value

    def set_date(self, val, fire_callback=False):
        dt = self._parse_iso(val)
        new_iso = dt.isoformat() if dt is not None else ""
        changed = new_iso != self._iso_value
        self._iso_value = new_iso
        self._refresh_display()
        if fire_callback and changed and self._on_change:
            self._on_change(self._iso_value)

    def clear(self):
        if self._state == "disabled":
            return
        self.set_date("", fire_callback=True)

    def delete(self, first, last=None):
        self.set_date("", fire_callback=False)

    def insert(self, index, text):
        self.set_date(text, fire_callback=False)

    def refresh_locale(self):
        self._refresh_display()

    def open_calendar(self):
        if self._state == "disabled":
            return
        if self._popup is not None:
            try:
                if self._popup.winfo_exists():
                    self._popup.lift()
                    self._popup.focus_force()
                    return
            except Exception:
                pass
            self._popup = None

        title = None
        if self._popup_title_getter:
            try:
                title = self._popup_title_getter()
            except Exception:
                title = None

        def _on_picked(picked):
            self._popup = None
            self.set_date(picked, fire_callback=True)

        self._popup = CalendarPickerPopup(
            self.winfo_toplevel(),
            anchor_widget=self,
            lang_getter=self._lang_getter,
            initial_date=self._parse_iso(self._iso_value),
            on_select=_on_picked,
            allow_clear=self._allow_clear,
            fonts=self._fonts,
            title=title,
        )

    def configure(self, require_redraw=False, **kwargs):
        if "state" in kwargs:
            self._state = kwargs.pop("state")
            self._btn.configure(state=self._state)
            self._clear_btn.configure(state=self._state)
            self._refresh_display()
        if "placeholder_text" in kwargs:
            self._placeholder_text = str(kwargs.pop("placeholder_text") or "")
            self._refresh_display()
        if "font" in kwargs:
            self._btn.configure(font=kwargs.pop("font"))
        if kwargs:
            super().configure(require_redraw=require_redraw, **kwargs)

    def cget(self, attribute_name: str):
        if attribute_name == "state":
            return self._state
        if attribute_name == "placeholder_text":
            return self._placeholder_text
        return super().cget(attribute_name)

    def bind(self, sequence=None, command=None, add="+"):
        eff_add = "+" if add is None else add
        super().bind(sequence=sequence, command=command, add=eff_add)
        try:
            self._btn.bind(sequence=sequence, command=command, add=eff_add)
        except Exception:
            pass


class SettingsDialog(ctk.CTkToplevel):
    """Unified Settings window for Salary, Monthly Hours, Currency, Language, Mode, and Color Themes."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title(self._t("settings_title"))
        self.resizable(True, True)
        self.configure(fg_color=UI_THEME["bg"])
        self.transient(app)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Escape>", lambda _e: self._close())

        self._theme_cards = {}
        self._theme_labels = {}
        self._theme_mode_btns = {}
        self._build_ui()
        self._center_over_parent()
        self.after(20, self._ensure_visible)

    def _windows_set_titlebar_color(self, color_mode: str):
        _apply_windows_titlebar_mode(self, color_mode)

    def _ensure_visible(self):
        try:
            if self.winfo_exists():
                _apply_windows_titlebar_mode(self)
                self.deiconify()
                self.lift()
                self.focus_force()
        except Exception:
            pass

    def _t(self, key, /, **kwargs):
        return tr(self.app.language, key, **kwargs)

    def _center_over_parent(self):
        _center_window(self, self.app, 580, 720)
        scale = float(getattr(self.app, "ui_scale", 1.0) or 1.0)
        self.minsize(max(440, int(round(480 * scale))), max(440, int(round(520 * scale))))

    def _build_ui(self):
        f = self.app.fonts
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        body = _tune_scrollable(ctk.CTkScrollableFrame(self, fg_color="transparent"))
        body.grid(row=0, column=0, padx=14, pady=(12, 6), sticky="nsew")
        body.grid_columnconfigure(0, weight=1)

        # --- Section 1: Income & Work Hours ---
        inc_card = ctk.CTkFrame(body, **_card_kwargs(radius=12))
        inc_card.grid(row=0, column=0, pady=(0, 10), sticky="ew")
        inc_card.grid_columnconfigure((0, 1), weight=1)

        self.sec_income_lbl = ctk.CTkLabel(
            inc_card,
            text=self._t("settings_sec_income"),
            font=f["13b"],
            text_color=UI_THEME["text"],
            anchor="w",
        )
        self.sec_income_lbl.grid(row=0, column=0, columnspan=2, padx=14, pady=(12, 8), sticky="ew")

        self.salary_lbl = ctk.CTkLabel(
            inc_card, text=self._t("lbl_salary"), font=f["11b"], text_color=UI_THEME["muted"], anchor="w"
        )
        self.salary_lbl.grid(row=1, column=0, padx=(14, 6), pady=(0, 3), sticky="ew")

        self.currency_lbl = ctk.CTkLabel(
            inc_card,
            text=self._t("settings_lbl_currency"),
            font=f["11b"],
            text_color=UI_THEME["muted"],
            anchor="w",
        )
        self.currency_lbl.grid(row=1, column=1, padx=(6, 14), pady=(0, 3), sticky="ew")

        self.salary_entry = ctk.CTkEntry(
            inc_card, placeholder_text="0.00", font=f["12"], **_entry_kwargs(32)
        )
        if self.app.salary > 0:
            self.salary_entry.insert(0, f"{self.app.salary:.2f}")
        self.salary_entry.grid(row=2, column=0, padx=(14, 6), pady=(0, 10), sticky="ew")
        self.salary_entry.bind("<Return>", lambda _e: self._save_income_and_hours())

        self.currency_menu = ctk.CTkOptionMenu(
            inc_card,
            values=CURRENCIES,
            font=f["12b"],
            command=self._on_currency_change,
            **_option_kwargs(32),
        )
        self.currency_menu.set(self.app.currency)
        self.currency_menu.grid(row=2, column=1, padx=(6, 14), pady=(0, 10), sticky="ew")

        # Work Hours header + Automatic / Manual segmented toggle
        wh_hdr = ctk.CTkFrame(inc_card, fg_color="transparent")
        wh_hdr.grid(row=3, column=0, columnspan=2, padx=14, pady=(0, 5), sticky="ew")
        wh_hdr.grid_columnconfigure(0, weight=1)

        self.work_hours_lbl = ctk.CTkLabel(
            wh_hdr, text=self._t("lbl_work_hours"), font=f["11b"], text_color=UI_THEME["muted"], anchor="w"
        )
        self.work_hours_lbl.grid(row=0, column=0, sticky="w")

        auto_lbl = self._t("wh_mode_auto")
        manual_lbl = self._t("wh_mode_manual")
        self.work_hours_mode_seg = ctk.CTkSegmentedButton(
            wh_hdr,
            values=[auto_lbl, manual_lbl],
            height=28,
            font=f["11b"],
            fg_color=UI_THEME["seg_bg"],
            selected_color=UI_THEME["primary"],
            selected_hover_color=UI_THEME["primary_hover"],
            unselected_color=UI_THEME["seg_unselected"],
            unselected_hover_color=UI_THEME["seg_unselected_hover"],
            text_color=UI_THEME["text"],
            command=self._on_work_hours_mode_change,
        )
        self.work_hours_mode_seg.set(auto_lbl if self.app.work_hours_mode == "auto" else manual_lbl)
        _attach_segmented_contrast(self.work_hours_mode_seg)
        self.work_hours_mode_seg.grid(row=0, column=1, sticky="e")

        # Row 4: Manual input OR Automatic calculated breakdown
        self.work_hours_entry = ctk.CTkEntry(
            inc_card,
            placeholder_text=_format_hours(WORK_HOURS_PER_MONTH),
            font=f["12"],
            **_entry_kwargs(32),
        )
        manual_val = self.app.default_work_hours if self.app.work_hours_mode == "auto" else self.app.work_hours_per_month
        self.work_hours_entry.insert(0, _format_hours(manual_val))
        self.work_hours_entry.bind("<Return>", lambda _e: self._save_income_and_hours())

        self.work_hours_auto_box = ctk.CTkFrame(
            inc_card,
            fg_color=UI_THEME["surface_alt"],
            border_width=1,
            border_color=UI_THEME["border"],
            corner_radius=8,
            height=32,
        )
        self.work_hours_auto_box.grid_columnconfigure(0, weight=1)
        self.work_hours_auto_lbl = ctk.CTkLabel(
            self.work_hours_auto_box,
            text="",
            font=f["12b"],
            text_color=UI_THEME["primary"],
            anchor="w",
        )
        self.work_hours_auto_lbl.grid(row=0, column=0, padx=10, pady=5, sticky="ew")

        self._refresh_work_hours_mode_ui()

        self.save_income_btn = ctk.CTkButton(
            inc_card,
            text=self._t("settings_btn_save_income"),
            height=32,
            corner_radius=8,
            fg_color=UI_THEME["primary"],
            hover_color=UI_THEME["primary_hover"],
            font=f["12b"],
            command=self._save_income_and_hours,
        )
        self.save_income_btn.grid(row=5, column=0, columnspan=2, padx=14, pady=(0, 12), sticky="ew")

        self.view_mode_note_lbl = ctk.CTkLabel(
            inc_card,
            text=self._t("settings_view_mode_note"),
            font=f["11"],
            text_color=UI_THEME["warning"],
            anchor="w",
        )
        if self.app.view_mode:
            self.view_mode_note_lbl.grid(row=6, column=0, columnspan=2, padx=14, pady=(0, 10), sticky="ew")

        # --- Section 2: Budget Period (Payday & Early Salary) ---
        period_card = ctk.CTkFrame(body, **_card_kwargs(radius=12))
        period_card.grid(row=1, column=0, pady=(0, 10), sticky="ew")
        period_card.grid_columnconfigure((0, 1), weight=1)

        self.sec_period_lbl = ctk.CTkLabel(
            period_card,
            text=self._t("period_sec_title"),
            font=f["13b"],
            text_color=UI_THEME["text"],
            anchor="w",
        )
        self.sec_period_lbl.grid(row=0, column=0, columnspan=2, padx=14, pady=(12, 8), sticky="ew")

        self.salary_day_lbl = ctk.CTkLabel(
            period_card,
            text=self._t("lbl_salary_day"),
            font=f["11b"],
            text_color=UI_THEME["muted"],
            anchor="w",
        )
        self.salary_day_lbl.grid(row=1, column=0, columnspan=2, padx=14, pady=(0, 3), sticky="ew")

        self._salary_day_label_to_int = {}
        day_values = self._build_salary_day_options()
        self.salary_day_menu = ctk.CTkOptionMenu(
            period_card,
            values=day_values,
            font=f["12b"],
            command=self._on_salary_day_change,
            **_option_kwargs(32),
        )
        self.salary_day_menu.set(self._salary_day_label(self.app.salary_day))
        self.salary_day_menu.grid(row=2, column=0, columnspan=2, padx=14, pady=(0, 8), sticky="ew")

        # Live active period + next planned payday summary box
        period_info_box = ctk.CTkFrame(
            period_card,
            fg_color=UI_THEME["surface_alt"],
            border_width=1,
            border_color=UI_THEME["border"],
            corner_radius=8,
        )
        period_info_box.grid(row=3, column=0, columnspan=2, padx=14, pady=(0, 10), sticky="ew")
        period_info_box.grid_columnconfigure(0, weight=1)

        self.period_active_lbl = ctk.CTkLabel(
            period_info_box, text="", font=f["12b"], text_color=UI_THEME["primary"], anchor="w"
        )
        self.period_active_lbl.grid(row=0, column=0, padx=10, pady=(6, 1), sticky="ew")

        self.period_next_lbl = ctk.CTkLabel(
            period_info_box, text="", font=f["11"], text_color=UI_THEME["muted"], anchor="w"
        )
        self.period_next_lbl.grid(row=1, column=0, padx=10, pady=(0, 6), sticky="ew")

        # Early payday input + action button
        self.period_early_lbl = ctk.CTkLabel(
            period_card,
            text=self._t("period_early_hdr"),
            font=f["11b"],
            text_color=UI_THEME["text"],
            anchor="w",
        )
        self.period_early_lbl.grid(row=4, column=0, columnspan=2, padx=14, pady=(0, 2), sticky="ew")

        self.period_early_hint_lbl = ctk.CTkLabel(
            period_card,
            text=self._t("period_early_hint"),
            font=f["11"],
            text_color=UI_THEME["muted"],
            anchor="w",
            justify="left",
            wraplength=420,
        )
        self.period_early_hint_lbl.grid(row=5, column=0, columnspan=2, padx=14, pady=(0, 6), sticky="ew")

        early_row = ctk.CTkFrame(period_card, fg_color="transparent")
        early_row.grid(row=6, column=0, columnspan=2, padx=14, pady=(0, 12), sticky="ew")
        early_row.grid_columnconfigure(0, weight=1)

        self.early_payday_entry = DatePickerField(
            early_row,
            lang_getter=lambda: self.app.language,
            fonts=f,
            placeholder_text=self._t("ph_date"),
            initial_date=date.today().isoformat(),
            height=32,
            font=f["12"],
            popup_title_getter=lambda: self._t("period_early_hdr"),
        )
        self.early_payday_entry.grid(row=0, column=0, padx=(0, 8), sticky="ew")
        self.early_payday_entry.bind("<Return>", lambda _e: self._on_early_payday_click())

        self.early_payday_btn = ctk.CTkButton(
            early_row,
            text=self._t("period_early_btn"),
            height=32,
            corner_radius=8,
            fg_color=UI_THEME["warning_btn"],
            hover_color=UI_THEME["warning_btn_hover"],
            text_color="#FFFFFF",
            font=f["12b"],
            command=self._on_early_payday_click,
        )
        self.early_payday_btn.grid(row=0, column=1, sticky="e")

        self._refresh_period_ui()

        # --- Section 3: Language & Appearance ---
        pref_card = ctk.CTkFrame(body, **_card_kwargs(radius=12))
        pref_card.grid(row=2, column=0, pady=(0, 10), sticky="ew")
        pref_card.grid_columnconfigure((0, 1), weight=1)

        self.sec_prefs_lbl = ctk.CTkLabel(
            pref_card,
            text=self._t("settings_sec_prefs"),
            font=f["13b"],
            text_color=UI_THEME["text"],
            anchor="w",
        )
        self.sec_prefs_lbl.grid(row=0, column=0, columnspan=2, padx=14, pady=(12, 8), sticky="ew")

        self.lang_lbl = ctk.CTkLabel(
            pref_card, text=self._t("settings_lbl_lang"), font=f["11b"], text_color=UI_THEME["muted"], anchor="w"
        )
        self.lang_lbl.grid(row=1, column=0, columnspan=2, padx=14, pady=(0, 3), sticky="ew")

        self.lang_menu = ctk.CTkOptionMenu(
            pref_card,
            values=[LANGUAGE_LABELS[code] for code in LANGUAGES],
            font=f["12b"],
            command=self._on_language_change,
            **_option_kwargs(32),
        )
        self.lang_menu.set(LANGUAGE_LABELS[self.app.language])
        self.lang_menu.grid(row=2, column=0, columnspan=2, padx=14, pady=(0, 12), sticky="ew")

        # UI & Text Scaling row
        scale_hdr = ctk.CTkFrame(pref_card, fg_color="transparent")
        scale_hdr.grid(row=3, column=0, columnspan=2, padx=14, pady=(2, 4), sticky="ew")
        scale_hdr.grid_columnconfigure(0, weight=1)

        self.ui_scale_lbl = ctk.CTkLabel(
            scale_hdr,
            text=self._t("settings_lbl_ui_scale"),
            font=f["11b"],
            text_color=UI_THEME["muted"],
            anchor="w",
        )
        self.ui_scale_lbl.grid(row=0, column=0, sticky="w")

        self.ui_scale_val_lbl = ctk.CTkLabel(
            scale_hdr,
            text=f"{int(round(self.app.ui_scale * 100))}%",
            font=f["12b"],
            text_color=UI_THEME["primary"],
            anchor="e",
        )
        self.ui_scale_val_lbl.grid(row=0, column=1, sticky="e")

        scale_row = ctk.CTkFrame(pref_card, fg_color="transparent")
        scale_row.grid(row=4, column=0, columnspan=2, padx=14, pady=(0, 12), sticky="ew")
        scale_row.grid_columnconfigure((0, 1, 2), weight=1)

        self.scale_dec_btn = ctk.CTkButton(
            scale_row,
            text="A−",
            font=f["12b"],
            command=lambda: self.app.step_ui_scale(-UI_SCALE_STEP),
            **_secondary_btn_kwargs(30),
        )
        self.scale_dec_btn.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        _ToolTip(self.scale_dec_btn, lambda: self._t("tip_scale_down"))

        self.scale_inc_btn = ctk.CTkButton(
            scale_row,
            text="A+",
            font=f["12b"],
            command=lambda: self.app.step_ui_scale(UI_SCALE_STEP),
            **_secondary_btn_kwargs(30),
        )
        self.scale_inc_btn.grid(row=0, column=1, padx=(0, 6), sticky="ew")
        _ToolTip(self.scale_inc_btn, lambda: self._t("tip_scale_up"))

        self.scale_reset_btn = ctk.CTkButton(
            scale_row,
            text=self._t("settings_btn_reset_scale"),
            font=f["11b"],
            command=self.app.reset_ui_scale,
            **_secondary_btn_kwargs(30),
        )
        self.scale_reset_btn.grid(row=0, column=2, sticky="ew")
        _ToolTip(self.scale_reset_btn, lambda: self._t("tip_scale_reset"))

        # --- Section 4: Color Theme Swatches (Per-Color Light / Dark Choice) ---
        theme_card = ctk.CTkFrame(body, **_card_kwargs(radius=12))
        theme_card.grid(row=3, column=0, pady=(0, 6), sticky="ew")
        theme_card.grid_columnconfigure((0, 1), weight=1)

        self.sec_theme_lbl = ctk.CTkLabel(
            theme_card,
            text=self._t("settings_sec_theme"),
            font=f["13b"],
            text_color=UI_THEME["text"],
            anchor="w",
        )
        self.sec_theme_lbl.grid(row=0, column=0, columnspan=2, padx=14, pady=(12, 8), sticky="ew")

        cur_mode = self.app._effective_appearance_mode()
        light_txt = f"☀ {tr_theme(self.app.language, 'Light')}"
        dark_txt = f"🌙 {tr_theme(self.app.language, 'Dark')}"

        for idx, tkey in enumerate(COLOR_THEME_ORDER):
            r, c = divmod(idx, 2)
            tinfo = COLOR_THEMES[tkey]
            tpal = tinfo["palette"]
            light_dot_hex = tpal["bg"][0]
            pri_dot_hex = tpal["primary"][0]
            dark_dot_hex = tpal["bg"][1]
            is_active = tkey == self.app.color_theme

            tile = ctk.CTkFrame(
                theme_card,
                fg_color=UI_THEME["surface_alt"],
                border_width=2 if is_active else 1,
                border_color=UI_THEME["primary"] if is_active else UI_THEME["border"],
                corner_radius=10,
            )
            pad_l = 14 if c == 0 else 5
            pad_r = 5 if c == 0 else 14
            tile.grid(row=r + 1, column=c, padx=(pad_l, pad_r), pady=(0, 8), sticky="ew")
            tile.grid_columnconfigure(0, weight=1)

            hdr = ctk.CTkFrame(tile, fg_color="transparent", cursor="hand2")
            hdr.grid(row=0, column=0, padx=10, pady=(8, 4), sticky="ew")
            hdr.grid_columnconfigure(3, weight=1)

            dot1 = ctk.CTkFrame(
                hdr, width=13, height=13, corner_radius=7, fg_color=light_dot_hex, border_width=1, border_color="#94A3B8"
            )
            dot1.grid(row=0, column=0, padx=(0, 3))
            dot1.grid_propagate(False)

            dot2 = ctk.CTkFrame(hdr, width=13, height=13, corner_radius=7, fg_color=pri_dot_hex)
            dot2.grid(row=0, column=1, padx=(0, 3))
            dot2.grid_propagate(False)

            dot3 = ctk.CTkFrame(
                hdr, width=13, height=13, corner_radius=7, fg_color=dark_dot_hex, border_width=1, border_color="#64748B"
            )
            dot3.grid(row=0, column=2, padx=(0, 7))
            dot3.grid_propagate(False)

            lbl = ctk.CTkLabel(
                hdr,
                text=self._t(tinfo["label_key"]),
                font=f["12b"] if is_active else f["12"],
                text_color=UI_THEME["text"],
                anchor="w",
            )
            lbl.grid(row=0, column=3, sticky="ew")

            for w in (hdr, dot1, dot2, dot3, lbl):
                w.bind("<Button-1>", lambda _e, k=tkey: self._on_color_theme_click(k, None))

            mode_row = ctk.CTkFrame(tile, fg_color="transparent")
            mode_row.grid(row=1, column=0, padx=10, pady=(2, 9), sticky="ew")
            mode_row.grid_columnconfigure((0, 1), weight=1)

            btn_light = ctk.CTkButton(
                mode_row,
                text=light_txt,
                height=26,
                corner_radius=7,
                command=lambda k=tkey: self._on_color_theme_click(k, "Light"),
            )
            btn_light.grid(row=0, column=0, padx=(0, 4), sticky="ew")

            btn_dark = ctk.CTkButton(
                mode_row,
                text=dark_txt,
                height=26,
                corner_radius=7,
                command=lambda k=tkey: self._on_color_theme_click(k, "Dark"),
            )
            btn_dark.grid(row=0, column=1, padx=(4, 0), sticky="ew")

            self._style_theme_mode_btn(btn_light, is_active and cur_mode == "Light")
            self._style_theme_mode_btn(btn_dark, is_active and cur_mode == "Dark")

            self._theme_cards[tkey] = tile
            self._theme_labels[tkey] = lbl
            self._theme_mode_btns[tkey] = {"Light": btn_light, "Dark": btn_dark}

        # Footer Close Button
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=1, column=0, padx=16, pady=(4, 14), sticky="ew")
        self.close_btn = ctk.CTkButton(
            footer,
            text=self._t("settings_btn_close"),
            width=100,
            font=f["12b"],
            command=self._close,
            **_secondary_btn_kwargs(32),
        )
        self.close_btn.pack(side="right")

        self._apply_view_mode_state()

    def _style_theme_mode_btn(self, btn, is_selected):
        f = self.app.fonts
        if is_selected:
            btn.configure(
                fg_color=UI_THEME["primary"],
                hover_color=UI_THEME["primary_hover"],
                text_color=_contrast_text_for_bg(UI_THEME["primary"]),
                font=f["11b"],
            )
        else:
            btn.configure(
                fg_color=UI_THEME["secondary"],
                hover_color=UI_THEME["secondary_hover"],
                text_color=UI_THEME["secondary_text"],
                font=f["11"],
            )

    def _refresh_work_hours_mode_ui(self):
        mode = self.app.work_hours_mode
        auto_lbl = self._t("wh_mode_auto")
        manual_lbl = self._t("wh_mode_manual")
        try:
            self.work_hours_mode_seg.set(auto_lbl if mode == "auto" else manual_lbl)
        except Exception:
            pass

        if mode == "auto":
            wh_month = self.app.get_workday_month()
            days = _count_month_workdays(wh_month)
            hrs = _calc_auto_work_hours(wh_month)
            self.work_hours_auto_lbl.configure(
                text=self._t("wh_auto_detail", hours=_format_hours(hrs), days=days)
            )
            self.work_hours_entry.grid_remove()
            self.work_hours_auto_box.grid(row=4, column=0, columnspan=2, padx=14, pady=(0, 10), sticky="ew")
        else:
            self.work_hours_auto_box.grid_remove()
            self.work_hours_entry.grid(row=4, column=0, columnspan=2, padx=14, pady=(0, 10), sticky="ew")

    def _salary_day_label(self, day):
        d = _normalize_salary_day(day)
        if d == 1:
            return self._t("period_day_1_option")
        return self._t("period_day_option", day=d)

    def _build_salary_day_options(self):
        self._salary_day_label_to_int = {}
        vals = []
        for d in range(1, 32):
            lbl = self._salary_day_label(d)
            self._salary_day_label_to_int[lbl] = d
            vals.append(lbl)
        return vals

    def _refresh_period_ui(self):
        if not hasattr(self, "period_active_lbl"):
            return
        rng = _format_period_label(
            self.app.period_start,
            self.app.period_end,
            lang=self.app.language,
            compact=False,
        )
        next_pd = format_short_date(self.app.language, self.app.display_planned_next_payday, include_year=True)
        self.period_active_lbl.configure(text=self._t("period_active_info", range=rng))
        self.period_next_lbl.configure(text=self._t("period_next_payday_info", date=next_pd))
        try:
            self.salary_day_menu.set(self._salary_day_label(self.app.salary_day))
        except Exception:
            pass

    def _on_salary_day_change(self, choice):
        if self.app.view_mode:
            self._refresh_period_ui()
            return
        day = self._salary_day_label_to_int.get(choice, self.app.salary_day)
        self.app.set_salary_day(day)
        self.sync_income_fields()

    def _on_early_payday_click(self):
        if self.app.view_mode:
            return
        raw_date = self.early_payday_entry.get().strip()
        ok, info = self.app.preview_early_payday(raw_date)
        if not ok or not isinstance(info, dict):
            messagebox.showwarning(
                self._t("dlg_early_invalid_title"),
                str(info),
                parent=self,
            )
            return
        if info.get("same_day_initial"):
            msg = self._t(
                "dlg_early_confirm_initial_same_day",
                new_range=info["new_range"],
                next_payday=format_short_date(self.app.language, info["new_planned_next"], include_year=True),
            )
        else:
            msg = self._t(
                "dlg_early_confirm_msg",
                close_end=format_short_date(self.app.language, info["close_end"], include_year=True),
                old_range=info["old_range"],
                new_range=info["new_range"],
                next_payday=format_short_date(self.app.language, info["new_planned_next"], include_year=True),
            )
        if info["moved_count"] > 0:
            msg += self._t(
                "dlg_early_confirm_moved",
                count=info["moved_count"],
                early_date=info["early_date"].isoformat(),
            )
        if info.get("carryover", 0.0) > 0:
            msg += self._t(
                "dlg_early_confirm_carryover",
                cur=self.app.currency,
                carryover=f"{info['carryover']:,.2f}",
                new_salary=f"{info['new_salary']:,.2f}",
            )
        if not messagebox.askyesno(self._t("dlg_early_confirm_title"), msg, parent=self):
            return
        self.app.trigger_early_payday(raw_date, parent=self)
        self.sync_income_fields()

    def _on_work_hours_mode_change(self, choice):
        if self.app.view_mode:
            self._refresh_work_hours_mode_ui()
            return
        mode = "auto" if choice == self._t("wh_mode_auto") else "manual"
        self.app.set_work_hours_mode(mode)
        self.sync_income_fields()
        if mode == "manual":
            try:
                self.work_hours_entry.focus_set()
                self.work_hours_entry.select_range(0, "end")
            except Exception:
                pass

    def _apply_view_mode_state(self):
        state = "disabled" if self.app.view_mode else "normal"
        for w in (
            self.salary_entry,
            self.work_hours_entry,
            self.work_hours_mode_seg,
            self.currency_menu,
            self.save_income_btn,
            self.salary_day_menu,
            self.early_payday_entry,
            self.early_payday_btn,
        ):
            try:
                w.configure(state=state)
            except Exception:
                pass

    def _save_income_and_hours(self):
        if self.app.view_mode:
            return
        sal_raw = self.salary_entry.get()
        hrs_raw = self.work_hours_entry.get()
        sal_ok = self.app.update_salary(raw_value=sal_raw, parent=self)
        if not sal_ok:
            return
        if self.app.work_hours_mode == "manual":
            hrs_ok = self.app.update_work_hours(raw_value=hrs_raw, parent=self)
            if not hrs_ok:
                return
        self.sync_income_fields()

    def sync_income_fields(self):
        prev_s = self.salary_entry.cget("state")
        self.salary_entry.configure(state="normal")
        self.salary_entry.delete(0, "end")
        if self.app.salary > 0:
            self.salary_entry.insert(0, f"{self.app.salary:.2f}")
        self.salary_entry.configure(state=prev_s)

        prev_h = self.work_hours_entry.cget("state")
        self.work_hours_entry.configure(state="normal")
        self.work_hours_entry.delete(0, "end")
        manual_val = (
            self.app.default_work_hours
            if self.app.work_hours_mode == "auto"
            else self.app.work_hours_per_month
        )
        self.work_hours_entry.insert(0, _format_hours(manual_val))
        self.work_hours_entry.configure(state=prev_h)
        self.currency_menu.set(self.app.currency)
        self._refresh_work_hours_mode_ui()
        self._refresh_period_ui()

    def _on_currency_change(self, new_cur):
        self.app.change_currency(new_cur)

    def _on_language_change(self, choice):
        self.app.change_language(choice)

    def _on_color_theme_click(self, theme_key, appearance_mode=None):
        self.app.change_color_theme(theme_key, appearance_mode=appearance_mode)

    def refresh_ui_scale(self):
        scale = self.app.ui_scale
        try:
            self.ui_scale_val_lbl.configure(text=f"{int(round(scale * 100))}%")
            self._center_over_parent()
        except Exception:
            pass

    def refresh_language(self):
        lang = self.app.language
        self.title(self._t("settings_title"))
        self.sec_income_lbl.configure(text=self._t("settings_sec_income"))
        self.salary_lbl.configure(text=self._t("lbl_salary"))
        self.work_hours_lbl.configure(text=self._t("lbl_work_hours"))
        auto_lbl = self._t("wh_mode_auto")
        manual_lbl = self._t("wh_mode_manual")
        self.work_hours_mode_seg.configure(values=[auto_lbl, manual_lbl])
        self._refresh_work_hours_mode_ui()
        self.currency_lbl.configure(text=self._t("settings_lbl_currency"))
        self.save_income_btn.configure(text=self._t("settings_btn_save_income"))
        self.view_mode_note_lbl.configure(text=self._t("settings_view_mode_note"))
        self.sec_period_lbl.configure(text=self._t("period_sec_title"))
        self.salary_day_lbl.configure(text=self._t("lbl_salary_day"))
        self.salary_day_menu.configure(values=self._build_salary_day_options())
        self.period_early_lbl.configure(text=self._t("period_early_hdr"))
        self.period_early_hint_lbl.configure(text=self._t("period_early_hint"))
        self.early_payday_entry.configure(placeholder_text=self._t("ph_date"))
        self.early_payday_btn.configure(text=self._t("period_early_btn"))
        self._refresh_period_ui()
        self.sec_prefs_lbl.configure(text=self._t("settings_sec_prefs"))
        self.lang_lbl.configure(text=self._t("settings_lbl_lang"))
        self.ui_scale_lbl.configure(text=self._t("settings_lbl_ui_scale"))
        self.scale_reset_btn.configure(text=self._t("settings_btn_reset_scale"))
        self.lang_menu.set(LANGUAGE_LABELS[lang])
        self.sec_theme_lbl.configure(text=self._t("settings_sec_theme"))
        light_txt = f"☀ {tr_theme(lang, 'Light')}"
        dark_txt = f"🌙 {tr_theme(lang, 'Dark')}"
        for tkey, lbl in self._theme_labels.items():
            lbl.configure(text=self._t(COLOR_THEMES[tkey]["label_key"]))
        for btns in self._theme_mode_btns.values():
            btns["Light"].configure(text=light_txt)
            btns["Dark"].configure(text=dark_txt)
        self.close_btn.configure(text=self._t("settings_btn_close"))

    def refresh_theme_selection(self):
        f = self.app.fonts
        cur_mode = self.app._effective_appearance_mode()
        for tkey, tile in self._theme_cards.items():
            is_active = tkey == self.app.color_theme
            tile.configure(
                border_width=2 if is_active else 1,
                border_color=UI_THEME["primary"] if is_active else UI_THEME["border"],
            )
            self._theme_labels[tkey].configure(font=f["12b"] if is_active else f["12"])
            btns = self._theme_mode_btns.get(tkey)
            if btns:
                self._style_theme_mode_btn(btns["Light"], is_active and cur_mode == "Light")
                self._style_theme_mode_btn(btns["Dark"], is_active and cur_mode == "Dark")

    def _close(self):
        self.app._settings_dialog = None
        self.destroy()


class FirstStartOnboardingDialog(ctk.CTkToplevel):
    """First-start welcome setup modal for new users.

    Collects current remaining money until next payday, existing savings, regular
    monthly salary, and payday day-of-month, then creates an initial partial period
    running from today until the day before the next salary.
    """

    def __init__(self, parent):
        super().__init__(parent)
        self.app = parent
        self._lang = parent.language
        self._currency = parent.currency
        self._salary_day = parent.salary_day
        self._submitted = False

        self.configure(fg_color=UI_THEME["bg"])
        self.resizable(True, True)
        self.minsize(460, 440)
        self.transient(parent)
        _apply_window_icon(self)
        _center_window(self, parent, 600, 740)
        self.title(self._t("onboard_title"))

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=0)

        f = parent.fonts

        # Scrollable main body so nothing is ever clipped on smaller displays or higher DPI/UI scales
        scroll = ctk.CTkScrollableFrame(
            self,
            fg_color="transparent",
            scrollbar_button_color=UI_THEME["border_strong"],
            scrollbar_button_hover_color=UI_THEME["muted"],
        )
        scroll.grid(row=0, column=0, sticky="nsew", padx=(14, 8), pady=(10, 6))
        scroll.grid_columnconfigure(0, weight=1)

        outer = ctk.CTkFrame(scroll, fg_color="transparent")
        outer.grid(row=0, column=0, sticky="nsew", padx=(6, 10), pady=(4, 6))
        outer.grid_columnconfigure(0, weight=1)

        # Top bar: Welcome badge + quick Language & Currency selectors
        top_row = ctk.CTkFrame(outer, fg_color="transparent")
        top_row.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        top_row.grid_columnconfigure(0, weight=1)

        self.badge_lbl = ctk.CTkLabel(
            top_row,
            text=self._t("onboard_badge"),
            font=f["11b"],
            fg_color=UI_THEME["toast_info_bg"],
            text_color=UI_THEME["toast_info_fg"],
            corner_radius=12,
            height=26,
        )
        self.badge_lbl.grid(row=0, column=0, sticky="w")

        quick_prefs = ctk.CTkFrame(top_row, fg_color="transparent")
        quick_prefs.grid(row=0, column=1, sticky="e")

        self.lang_menu = ctk.CTkOptionMenu(
            quick_prefs,
            values=[LANGUAGE_LABELS[code] for code in LANGUAGES],
            width=124,
            font=f["11b"],
            command=self._on_lang_change,
            **_option_kwargs(28),
        )
        self.lang_menu.set(LANGUAGE_LABELS[self._lang])
        self.lang_menu.pack(side="left", padx=(0, 6))

        self.cur_menu = ctk.CTkOptionMenu(
            quick_prefs,
            values=CURRENCIES,
            width=74,
            font=f["11b"],
            command=self._on_currency_change,
            **_option_kwargs(28),
        )
        self.cur_menu.set(self._currency)
        self.cur_menu.pack(side="left")

        # Heading & subtitle
        self.heading_lbl = ctk.CTkLabel(
            outer,
            text=self._t("onboard_heading"),
            font=f["20b"],
            text_color=UI_THEME["text"],
            anchor="w",
        )
        self.heading_lbl.grid(row=1, column=0, sticky="ew", pady=(2, 4))

        self.subtitle_lbl = ctk.CTkLabel(
            outer,
            text=self._t("onboard_subtitle"),
            font=f["12"],
            text_color=UI_THEME["muted"],
            anchor="w",
            justify="left",
            wraplength=520,
        )
        self.subtitle_lbl.grid(row=2, column=0, sticky="ew", pady=(0, 12))

        # Main Form Card
        card = ctk.CTkFrame(outer, **_card_kwargs(radius=14))
        card.grid(row=3, column=0, sticky="ew", pady=(0, 12))
        card.grid_columnconfigure(0, weight=1)
        card.grid_columnconfigure(1, weight=1)

        # Field 1: Remaining money until next payday
        self.rem_lbl = ctk.CTkLabel(
            card,
            text=self._t("onboard_lbl_remaining", cur=self._currency),
            font=f["12b"],
            text_color=UI_THEME["text"],
            anchor="w",
        )
        self.rem_lbl.grid(row=0, column=0, columnspan=2, padx=16, pady=(14, 3), sticky="ew")

        self.rem_entry = ctk.CTkEntry(
            card,
            placeholder_text="0.00",
            font=f["13b"],
            **_entry_kwargs(36),
        )
        self.rem_entry.grid(row=1, column=0, columnspan=2, padx=16, pady=(0, 2), sticky="ew")
        self.rem_entry.bind("<KeyRelease>", lambda _e: self._refresh_preview())
        self.rem_entry.bind("<Return>", lambda _e: self._on_submit())

        self.rem_hint_lbl = ctk.CTkLabel(
            card,
            text=self._t("onboard_hint_remaining"),
            font=f["11"],
            text_color=UI_THEME["muted"],
            anchor="w",
            justify="left",
            wraplength=490,
        )
        self.rem_hint_lbl.grid(row=2, column=0, columnspan=2, padx=16, pady=(0, 10), sticky="ew")

        # Field 2: Current savings (optional)
        self.sav_lbl = ctk.CTkLabel(
            card,
            text=self._t("onboard_lbl_savings", cur=self._currency),
            font=f["12b"],
            text_color=UI_THEME["text"],
            anchor="w",
        )
        self.sav_lbl.grid(row=3, column=0, columnspan=2, padx=16, pady=(0, 3), sticky="ew")

        self.sav_entry = ctk.CTkEntry(
            card,
            placeholder_text="0.00",
            font=f["13"],
            **_entry_kwargs(34),
        )
        self.sav_entry.grid(row=4, column=0, columnspan=2, padx=16, pady=(0, 2), sticky="ew")
        self.sav_entry.bind("<Return>", lambda _e: self._on_submit())

        self.sav_hint_lbl = ctk.CTkLabel(
            card,
            text=self._t("onboard_hint_savings"),
            font=f["11"],
            text_color=UI_THEME["muted"],
            anchor="w",
            justify="left",
            wraplength=490,
        )
        self.sav_hint_lbl.grid(row=5, column=0, columnspan=2, padx=16, pady=(0, 10), sticky="ew")

        # Row 3: Regular Monthly Salary | Usual Payday
        self.sal_lbl = ctk.CTkLabel(
            card,
            text=self._t("onboard_lbl_salary", cur=self._currency),
            font=f["11b"],
            text_color=UI_THEME["text"],
            anchor="w",
        )
        self.sal_lbl.grid(row=6, column=0, padx=(16, 8), pady=(0, 3), sticky="ew")

        self.payday_lbl = ctk.CTkLabel(
            card,
            text=self._t("onboard_lbl_payday"),
            font=f["11b"],
            text_color=UI_THEME["text"],
            anchor="w",
        )
        self.payday_lbl.grid(row=6, column=1, padx=(8, 16), pady=(0, 3), sticky="ew")

        self.sal_entry = ctk.CTkEntry(
            card,
            placeholder_text="0.00",
            font=f["12"],
            **_entry_kwargs(34),
        )
        self.sal_entry.grid(row=7, column=0, padx=(16, 8), pady=(0, 2), sticky="ew")
        self.sal_entry.bind("<KeyRelease>", lambda _e: self._refresh_preview())
        self.sal_entry.bind("<Return>", lambda _e: self._on_submit())

        self.payday_menu = ctk.CTkOptionMenu(
            card,
            values=self._build_payday_options(),
            font=f["12b"],
            command=self._on_payday_change,
            **_option_kwargs(34),
        )
        self.payday_menu.set(self._payday_label(self._salary_day))
        self.payday_menu.grid(row=7, column=1, padx=(8, 16), pady=(0, 2), sticky="ew")

        self.sal_hint_lbl = ctk.CTkLabel(
            card,
            text=self._t("onboard_hint_salary"),
            font=f["11"],
            text_color=UI_THEME["muted"],
            anchor="w",
            justify="left",
            wraplength=490,
        )
        self.sal_hint_lbl.grid(row=8, column=0, columnspan=2, padx=16, pady=(0, 14), sticky="ew")

        # Live First-Period Preview Card
        preview_card = ctk.CTkFrame(
            outer,
            fg_color=UI_THEME["surface_alt"],
            border_width=1,
            border_color=UI_THEME["primary"],
            corner_radius=12,
        )
        preview_card.grid(row=4, column=0, sticky="ew", pady=(0, 4))
        preview_card.grid_columnconfigure(0, weight=1)

        self.preview_hdr_lbl = ctk.CTkLabel(
            preview_card,
            text=self._t("onboard_preview_hdr"),
            font=f["12b"],
            text_color=UI_THEME["primary"],
            anchor="w",
        )
        self.preview_hdr_lbl.grid(row=0, column=0, padx=14, pady=(10, 3), sticky="ew")

        self.preview_first_lbl = ctk.CTkLabel(
            preview_card,
            text="",
            font=f["12b"],
            text_color=UI_THEME["text"],
            anchor="w",
            justify="left",
            wraplength=490,
        )
        self.preview_first_lbl.grid(row=1, column=0, padx=14, pady=(0, 2), sticky="ew")

        self.preview_next_lbl = ctk.CTkLabel(
            preview_card,
            text="",
            font=f["11"],
            text_color=UI_THEME["muted"],
            anchor="w",
            justify="left",
            wraplength=490,
        )
        self.preview_next_lbl.grid(row=2, column=0, padx=14, pady=(0, 10), sticky="ew")

        # Pinned Bottom Footer (always visible regardless of window height)
        footer_wrap = ctk.CTkFrame(self, fg_color=UI_THEME["surface"], corner_radius=0)
        footer_wrap.grid(row=1, column=0, sticky="ew")
        footer_wrap.grid_columnconfigure(0, weight=1)

        ctk.CTkFrame(footer_wrap, fg_color=UI_THEME["border"], height=1, corner_radius=0).grid(
            row=0, column=0, sticky="ew"
        )

        # Inline error label (collapsed until validation error)
        self.error_lbl = ctk.CTkLabel(
            footer_wrap,
            text="",
            font=f["11b"],
            text_color=UI_THEME["danger"],
            anchor="w",
            height=0,
        )
        self.error_lbl.grid(row=1, column=0, sticky="ew", padx=22, pady=(4, 0))

        # Action buttons
        btn_row = ctk.CTkFrame(footer_wrap, fg_color="transparent")
        btn_row.grid(row=2, column=0, sticky="ew", padx=22, pady=(8, 14))
        btn_row.grid_columnconfigure(0, weight=1)
        btn_row.grid_columnconfigure(1, weight=2)

        self.skip_btn = ctk.CTkButton(
            btn_row,
            text=self._t("onboard_btn_skip"),
            font=f["12"],
            command=self._on_skip,
            **_secondary_btn_kwargs(40),
        )
        self.skip_btn.grid(row=0, column=0, padx=(0, 10), sticky="ew")

        self.start_btn = ctk.CTkButton(
            btn_row,
            text=self._t("onboard_btn_start"),
            height=40,
            corner_radius=9,
            fg_color=UI_THEME["primary"],
            hover_color=UI_THEME["primary_hover"],
            text_color="#FFFFFF",
            font=f["13b"],
            command=self._on_submit,
        )
        self.start_btn.grid(row=0, column=1, sticky="ew")

        self._last_wrap_w = 0
        self.bind("<Configure>", self._on_resize)
        self._refresh_preview()
        self.protocol("WM_DELETE_WINDOW", self._on_skip)
        self.bind("<Escape>", lambda _e: self._on_skip())
        self.after(20, lambda: _apply_windows_titlebar_mode(self, self.app._effective_appearance_mode()))
        self.after(40, self._focus_first_field)
        self.grab_set()

    def _on_resize(self, event=None):
        if event is not None and event.widget is not self:
            return
        try:
            scale = float(getattr(self.app, "ui_scale", 1.0) or 1.0)
            w = int(self.winfo_width() / max(0.5, scale))
        except Exception:
            return
        if w < 260 or abs(w - self._last_wrap_w) < 12:
            return
        self._last_wrap_w = w
        outer_wrap = max(240, w - 82)
        inner_wrap = max(220, w - 114)
        for lbl in (self.subtitle_lbl,):
            lbl.configure(wraplength=outer_wrap)
        for lbl in (
            self.rem_hint_lbl,
            self.sav_hint_lbl,
            self.sal_hint_lbl,
            self.preview_first_lbl,
            self.preview_next_lbl,
        ):
            lbl.configure(wraplength=inner_wrap)

    def _t(self, key, /, **kwargs):
        return tr(self._lang, key, **kwargs)

    def _focus_first_field(self):
        try:
            self.lift()
            self.focus_force()
            self.rem_entry.focus_set()
        except Exception:
            pass

    def _payday_label(self, day):
        d = _normalize_salary_day(day)
        if d == 1:
            return self._t("period_day_1_option")
        return self._t("period_day_option", day=d)

    def _build_payday_options(self):
        return [self._payday_label(d) for d in range(1, 32)]

    def _parse_amount(self, raw):
        cleaned = str(raw or "").strip().replace(" ", "").replace("\u00a0", "").replace(",", ".")
        if not cleaned:
            return 0.0
        val = float(cleaned)
        if val < 0:
            raise ValueError
        return round(val, 2)

    def _on_lang_change(self, choice):
        self._lang = LABEL_TO_LANG.get(choice, "en")
        self.title(self._t("onboard_title"))
        self.badge_lbl.configure(text=self._t("onboard_badge"))
        self.heading_lbl.configure(text=self._t("onboard_heading"))
        self.subtitle_lbl.configure(text=self._t("onboard_subtitle"))
        self.rem_lbl.configure(text=self._t("onboard_lbl_remaining", cur=self._currency))
        self.rem_hint_lbl.configure(text=self._t("onboard_hint_remaining"))
        self.sav_lbl.configure(text=self._t("onboard_lbl_savings", cur=self._currency))
        self.sav_hint_lbl.configure(text=self._t("onboard_hint_savings"))
        self.sal_lbl.configure(text=self._t("onboard_lbl_salary", cur=self._currency))
        self.sal_hint_lbl.configure(text=self._t("onboard_hint_salary"))
        self.payday_lbl.configure(text=self._t("onboard_lbl_payday"))
        self.payday_menu.configure(values=self._build_payday_options())
        self.payday_menu.set(self._payday_label(self._salary_day))
        self.preview_hdr_lbl.configure(text=self._t("onboard_preview_hdr"))
        self.skip_btn.configure(text=self._t("onboard_btn_skip"))
        self.start_btn.configure(text=self._t("onboard_btn_start"))
        if self.error_lbl.cget("text"):
            self.error_lbl.configure(text=self._t("onboard_err_invalid"))
        self._refresh_preview()

    def _on_currency_change(self, new_cur):
        if new_cur in CURRENCIES:
            self._currency = new_cur
            self.rem_lbl.configure(text=self._t("onboard_lbl_remaining", cur=self._currency))
            self.sav_lbl.configure(text=self._t("onboard_lbl_savings", cur=self._currency))
            self.sal_lbl.configure(text=self._t("onboard_lbl_salary", cur=self._currency))
            self._refresh_preview()

    def _on_payday_change(self, choice):
        m = re.search(r"(\d+)", str(choice or ""))
        if m:
            self._salary_day = _normalize_salary_day(int(m.group(1)))
            self._refresh_preview()

    def _refresh_preview(self):
        today = date.today()
        next_pd = _next_payday_after(today, self._salary_day)
        first_end = next_pd - timedelta(days=1)
        days = max(1, (first_end - today).days + 1)
        period_str = _format_period_label(today, first_end, lang=self._lang, compact=True)
        next_str = format_short_date(self._lang, next_pd, include_year=True)

        try:
            rem_val = self._parse_amount(self.rem_entry.get())
        except ValueError:
            rem_val = 0.0
        try:
            sal_val = self._parse_amount(self.sal_entry.get())
        except ValueError:
            sal_val = 0.0

        if rem_val > 0:
            daily = rem_val / days
            first_txt = self._t(
                "onboard_preview_first",
                period=period_str,
                days=days,
                cur=self._currency,
                rem=f"{rem_val:,.2f}",
                daily=f"{daily:,.2f}",
            )
        else:
            first_txt = self._t("onboard_preview_first_zero", period=period_str, days=days)

        if sal_val > 0:
            next_txt = self._t(
                "onboard_preview_next_sal",
                next_date=next_str,
                cur=self._currency,
                sal=f"{sal_val:,.2f}",
            )
        else:
            next_txt = self._t("onboard_preview_next_unset", next_date=next_str)

        self.preview_first_lbl.configure(text=first_txt)
        self.preview_next_lbl.configure(text=next_txt)

    def _on_submit(self):
        try:
            rem_val = self._parse_amount(self.rem_entry.get())
            sav_val = self._parse_amount(self.sav_entry.get())
            sal_val = self._parse_amount(self.sal_entry.get())
        except ValueError:
            self.error_lbl.configure(text=self._t("onboard_err_invalid"))
            return

        self.error_lbl.configure(text="")
        self._submitted = True
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()
        self.app.complete_onboarding(
            remaining_money=rem_val,
            initial_savings=sav_val,
            monthly_salary=sal_val,
            salary_day=self._salary_day,
            currency=self._currency,
            language=self._lang,
        )

    def _on_skip(self):
        if self._submitted:
            return
        self._submitted = True
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()
        self.app.skip_onboarding(currency=self._currency, language=self._lang)


# --- Main Application ---
class BudgetApp(ctk.CTk):
    def _windows_set_titlebar_color(self, color_mode: str):
        _apply_windows_titlebar_mode(self, color_mode)

    def _refresh_all_window_titlebars(self):
        """Re-apply theme-matched Windows titlebar colors to the main window and all open dialogs."""
        if not sys.platform.startswith("win"):
            return
        eff_mode = self._effective_appearance_mode()
        _apply_windows_titlebar_mode(self, eff_mode)
        try:
            for child in self.winfo_children():
                if isinstance(child, (tk.Toplevel, ctk.CTkToplevel)):
                    _apply_windows_titlebar_mode(child, eff_mode)
        except Exception:
            pass

    def __init__(self):
        if sys.platform == "win32":
            try:
                import ctypes
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("BudgetTracker.Desktop.App")
            except Exception:
                pass
        _install_smooth_resize_patches()
        super().__init__()
        self._brand_logo_image = None
        _apply_window_icon(self)

        self.language = "en"
        self.theme_mode = "System"
        self.color_theme = "classic"
        self.ui_scale = UI_SCALE_DEFAULT
        self._settings_dialog = None
        self.title(self._t("app_title"))
        self.geometry("1380x780")
        self.minsize(1060, 620)
        self.configure(fg_color=UI_THEME["bg"])

        # Shared font cache (prevents allocating hundreds of Tk named fonts & DPI callbacks)
        self._init_fonts()

        # Shared Global State (persisted in budget_config.json)
        self.default_salary = 0.0
        self.default_want_limit = 0.0
        self.default_work_hours = WORK_HOURS_PER_MONTH
        self.work_hours_mode = "auto"
        self.salary_day = DEFAULT_SALARY_DAY
        self.active_period_start = ""
        self.active_period_end = ""
        self.planned_next_payday = ""
        self.currency = "€"
        self.mindful_check = True
        self.recurring_bills_collapsed = False
        self.extra_income_collapsed = False
        self.recurring_groups = []
        self.collapsed_recurring_groups = []
        self.presets = []
        self.wishlist = []
        self.recurring_bills = []
        self.savings_entries = []
        self.savings_goal = 0.0
        self.savings_apy = 4.0
        self.savings_proj_years = 5
        self.savings_proj_extra = 100.0
        self.savings_proj_monthly_override = None
        self.sidebar_card_order = list(DEFAULT_SIDEBAR_CARD_ORDER)
        self.sidebar_card_heights = {}
        self._sidebar_cards = {}
        self._sidebar_card_move_btns = {}
        self._sidebar_card_subs = {}
        self._sidebar_card_propagating = {}
        self._sidebar_card_sub_hidden = {}
        self._drag_card_key = None
        self._drag_start_y = 0
        self._drag_moved = False
        self._resize_card_key = None
        self._resize_start_y = 0
        self._resize_start_h = 0
        self._resize_changed = False
        self._resize_pending_h = None
        self._resize_after_id = None
        self.last_active_month = date.today().strftime("%Y-%m")
        self.onboarding_completed = True
        self._onboarding_dialog = None

        # Active Period & View-Mode State (persisted per-period in monthly_data/budget_<key>.json)
        _ps, _pe, _pnext = _period_bounds_for_date(date.today(), DEFAULT_SALARY_DAY)
        self.current_month = _period_key_for_start(_ps, DEFAULT_SALARY_DAY)
        self.active_display_month = self.current_month
        self.period_start = _ps
        self.period_end = _pe
        self.display_planned_next_payday = _pnext
        self._period_bounds_cache = {}
        self._month_label_to_key = {}
        self.view_mode = False
        self.viewed_file_path = None

        # Displayed Month Data (either current live month OR read-only archive)
        self.salary = 0.0
        self.carryover = 0.0
        self.is_initial_period = False
        self.want_limit = 0.0
        self.work_hours_per_month = WORK_HOURS_PER_MONTH
        self.entries = []
        self.extra_incomes = []
        self.resisted = []
        self.dismissed_recurring_ids = []

        # UI / Filter State (always canonical English keys internally)
        self.editing_entry_id = None
        self.editing_recurring_id = None
        self.editing_extra_income_id = None
        self.current_type_filter = "All"
        self.current_necessity_filter = "All Needs/Wants"
        self.current_category_filter = "All Categories"
        self.sort_by = "Newest Date"
        self._tab_names = {}

        self.paned_windows = []
        self._scaled_panes = []
        # Smooth top-level window resize tracking
        self._win_last_size = (0, 0)
        self._win_last_cfg_ts = 0.0
        self._win_resize_frozen = False
        self._win_resize_after_id = None
        # Lazy-loaded Matplotlib references & reusable figure/canvas
        self._mpl_Figure = None
        self._mpl_FigureCanvasTkAgg = None
        self.fig = None
        self.ax1 = None
        self.ax2 = None
        self.ax3 = None
        self.canvas = None
        self._last_analytics_sig = None
        self.analytics_scope = "month"  # "month" or "year"
        self.analytics_year = None
        self._analytics_available_years = []
        self.savings_fig = None
        self.sav_ax1 = None
        self.sav_ax2 = None
        self.savings_canvas = None
        self._last_savings_chart_sig = None

        # Scheduled timer IDs
        self._rollover_after_id = None
        self._search_after_id = None
        self._trans_chunk_after_id = None
        self._rec_chunk_after_id = None
        self._sav_chunk_after_id = None
        self._impulse_chunk_after_id = None
        self._chart_defer_after_id = None
        self._theme_after_id = None
        self._toast_after_id = None
        self._insights_resize_after_id = None
        self._insights_pending_width = 0
        self._mpl_resize_after_id = None
        self._mpl_pending_size = None
        self._sav_mpl_resize_after_id = None
        self._sav_mpl_pending_size = None
        self._ui_scale_after_id = None
        self._ui_scale_post_after_id = None
        self._ui_scale_pending = None
        self._ui_scale_pending_toast = False

        # Caching, Dirty Flags & Reusable Widget Pools
        self._dirty_tabs = {
            "trans": True,
            "recurring": True,
            "impulse": True,
            "savings": True,
            "analytics": True,
        }
        self._pending_tab_retheme = {}
        self._pending_row_retheme = {}
        self._row_retheme_after_id = None
        self._row_retheme_gen = 0
        self._wishlist_presets_dirty = False
        self._backup_stems_ready = set()
        self._impulse_last_rendered_at = 0.0
        self._last_search_query = ""
        self._trans_render_gen = 0
        self._rec_render_gen = 0
        self._sav_render_gen = 0
        self._impulse_render_gen = 0
        self._applied_view_mode = False
        self._monthly_dir_ensured = False
        self._month_dirty = False
        self._config_dirty = False
        self._kpi_cache = {}
        self._default_row_style = None

        self._trans_row_pool = []
        self._trans_group_header_pool = []
        self._trans_empty_label = None
        self._trans_extra_inc_header = None
        self._trans_extra_inc_title_lbl = None
        self._trans_extra_inc_meta_lbl = None
        self._trans_extra_inc_toggle_btn = None
        self._trans_extra_inc_divider = None
        self._extra_inc_row_pool = []
        self._trans_rec_header = None
        self._trans_rec_title_lbl = None
        self._trans_rec_meta_lbl = None
        self._trans_rec_folders_btn = None
        self._trans_rec_toggle_btn = None
        self._trans_section_divider = None
        self._trans_other_header = None
        self._trans_other_title_lbl = None
        self._trans_other_meta_lbl = None
        self._rec_row_pool = []
        self._rec_group_header_pool = []
        self._rec_empty_label = None
        self._wish_row_pool = []
        self._wish_empty_label = None
        self._res_row_pool = []
        self._res_empty_label = None
        self._savings_row_pool = []
        self._savings_empty_label = None
        self._preset_buttons = []
        self._wishlist_preset_buttons = []

        self._init_storage_and_load()
        # Apply saved color theme, appearance mode & UI scale before building UI (zero flash)
        UI_THEME.clear()
        UI_THEME.update(COLOR_THEMES.get(self.color_theme, COLOR_THEMES["classic"])["palette"])
        ctk.set_appearance_mode(self.theme_mode)
        if abs(self.ui_scale - UI_SCALE_DEFAULT) > 1e-3:
            ctk.set_widget_scaling(self.ui_scale)
        self._apply_window_minsize()
        self.configure(fg_color=UI_THEME["bg"])
        self.title(self._t("app_title"))
        self._build_ui()
        self.refresh_ui()
        self._refresh_all_window_titlebars()
        self.after(30, self._refresh_all_window_titlebars)
        self.bind("<Configure>", self._on_window_configure, add="+")

        # Convenient keyboard shortcuts
        self.bind("<Control-f>", self._focus_search)
        self.bind("<Control-F>", self._focus_search)
        self.bind("<Control-s>", self._on_save_shortcut)
        self.bind("<Control-S>", self._on_save_shortcut)
        self.bind("<Escape>", self._on_escape_key)
        self.bind_all("<Control-plus>", lambda _e: self._on_scale_shortcut(UI_SCALE_STEP))
        self.bind_all("<Control-equal>", lambda _e: self._on_scale_shortcut(UI_SCALE_STEP))
        self.bind_all("<Control-KP_Add>", lambda _e: self._on_scale_shortcut(UI_SCALE_STEP))
        self.bind_all("<Control-minus>", lambda _e: self._on_scale_shortcut(-UI_SCALE_STEP))
        self.bind_all("<Control-KP_Subtract>", lambda _e: self._on_scale_shortcut(-UI_SCALE_STEP))
        self.bind_all("<Control-0>", lambda _e: self._on_scale_reset_shortcut())
        self.bind_all("<Control-KP_0>", lambda _e: self._on_scale_reset_shortcut())
        self.bind_all("<Control-MouseWheel>", self._on_ctrl_mousewheel)

        # Check every 60 seconds for automatic month-end rollover while open
        self._rollover_after_id = self.after(60_000, self._periodic_month_check)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        if not self.onboarding_completed:
            self.after(120, self._maybe_open_onboarding)

    def _t(self, key, /, **kwargs):
        return tr(self.language, key, **kwargs)

    def _active_tab_key(self):
        cur = self.tabview.get()
        for key, name in self._tab_names.items():
            if cur == name:
                return key
        return "trans"

    def _init_fonts(self):
        text_fam, display_fam = _ui_font_families()
        tkw = {"family": text_fam} if text_fam else {}
        dkw = {"family": display_fam} if display_fam else {}
        self.fonts = {
            "10": ctk.CTkFont(size=10, **tkw),
            "10b": ctk.CTkFont(size=10, weight="bold", **tkw),
            "11": ctk.CTkFont(size=11, **tkw),
            "11b": ctk.CTkFont(size=11, weight="bold", **tkw),
            "12": ctk.CTkFont(size=12, **tkw),
            "12b": ctk.CTkFont(size=12, weight="bold", **tkw),
            "13": ctk.CTkFont(size=13, **tkw),
            "13b": ctk.CTkFont(size=13, weight="bold", **tkw),
            "14b": ctk.CTkFont(size=14, weight="bold", **tkw),
            "15b": ctk.CTkFont(size=15, weight="bold", **tkw),
            "16b": ctk.CTkFont(size=16, weight="bold", **dkw),
            "18b": ctk.CTkFont(size=18, weight="bold", **dkw),
            "19b": ctk.CTkFont(size=19, weight="bold", **dkw),
            "20b": ctk.CTkFont(size=20, weight="bold", **dkw),
        }

    def _show_toast(self, message, kind="success", duration_ms=3400):
        """Display a non-blocking auto-fading status pill in the top header bar."""
        if not hasattr(self, "toast_label"):
            return
        if self._toast_after_id is not None:
            try:
                self.after_cancel(self._toast_after_id)
            except Exception:
                pass
            self._toast_after_id = None

        bg_key = "toast_ok_bg" if kind == "success" else ("toast_warn_bg" if kind == "warn" else "toast_info_bg")
        fg_key = "toast_ok_fg" if kind == "success" else ("toast_warn_fg" if kind == "warn" else "toast_info_fg")
        self.toast_label.configure(
            text=f"  {message}  ",
            fg_color=UI_THEME[bg_key],
            text_color=UI_THEME[fg_key],
        )
        self.toast_label.pack(side="left", padx=(10, 4))
        self._toast_after_id = self.after(duration_ms, self._clear_toast)

    def _clear_toast(self):
        self._toast_after_id = None
        if hasattr(self, "toast_label"):
            self.toast_label.pack_forget()

    def _focus_search(self, _event=None):
        if self._active_tab_key() != "trans":
            self.tabview.set(self._tab_names["trans"])
            self._on_tab_changed()
        self.search_entry.focus_set()
        self.search_entry.select_range(0, "end")
        return "break"

    def _on_escape_key(self, _event=None):
        if self.editing_entry_id is not None:
            self.cancel_edit()
            self._show_toast(self._t("toast_edit_cancelled"), kind="info", duration_ms=2000)
        elif self.editing_recurring_id is not None:
            self.cancel_recurring_edit()
            self._show_toast(self._t("toast_rec_edit_cancelled"), kind="info", duration_ms=2000)
        elif self.focus_get() == self.search_entry._entry and self.search_entry.get():
            self._reset_filters()

    def _ensure_matplotlib(self):
        if self._mpl_Figure is None:
            import matplotlib
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
            from matplotlib.figure import Figure

            if sys.platform.startswith("win"):
                # Segoe UI static TTFs render Latin, Estonian, and Cyrillic crisply
                # and more compactly than Matplotlib's wide default DejaVu Sans.
                matplotlib.rcParams["font.sans-serif"] = ["Segoe UI", "DejaVu Sans"]
                matplotlib.rcParams["axes.unicode_minus"] = False

            self._mpl_Figure = Figure
            self._mpl_FigureCanvasTkAgg = FigureCanvasTkAgg

    def _attach_debounced_mpl_resize(self, mpl_canvas, tk_canvas):
        """Debounce Matplotlib Agg figure re-rasterization during rapid window/pane resizing."""
        orig_resize = mpl_canvas.resize
        last_applied = [0, 0]

        def _flush_mpl_resize():
            self._mpl_resize_after_id = None
            size = self._mpl_pending_size
            self._mpl_pending_size = None
            if not size or self.canvas is not mpl_canvas:
                return
            w, h = size
            if w <= 10 or h <= 10 or (w == last_applied[0] and h == last_applied[1]):
                return
            if hasattr(self, "tabview") and self._active_tab_key() != "analytics":
                self._dirty_tabs["analytics"] = True
                return
            try:
                if not tk_canvas.winfo_exists():
                    return
                last_applied[0], last_applied[1] = w, h
                if hasattr(mpl_canvas, "_resize_figure_for_canvas_size"):
                    mpl_canvas._resize_figure_for_canvas_size(w, h)
                else:
                    class _Evt:
                        pass
                    ev = _Evt()
                    ev.width = w
                    ev.height = h
                    orig_resize(ev)
            except Exception:
                pass

        def _on_mpl_configure(event):
            w, h = getattr(event, "width", 0), getattr(event, "height", 0)
            if w <= 10 or h <= 10:
                return
            if hasattr(self, "tabview") and self._active_tab_key() != "analytics":
                self._mpl_pending_size = (w, h)
                self._dirty_tabs["analytics"] = True
                return
            if last_applied[0] == 0 and last_applied[1] == 0:
                last_applied[0], last_applied[1] = w, h
                try:
                    orig_resize(event)
                except Exception:
                    pass
                return
            self._mpl_pending_size = (w, h)
            if self._mpl_resize_after_id is not None:
                try:
                    self.after_cancel(self._mpl_resize_after_id)
                except Exception:
                    pass
            self._mpl_resize_after_id = self.after(90, _flush_mpl_resize)

        tk_canvas.bind("<Configure>", _on_mpl_configure)

    def _attach_debounced_savings_mpl_resize(self, mpl_canvas, tk_canvas):
        """Debounce Matplotlib Agg figure re-rasterization for the Savings charts canvas."""
        orig_resize = mpl_canvas.resize
        last_applied = [0, 0]

        def _flush_sav_resize():
            self._sav_mpl_resize_after_id = None
            size = self._sav_mpl_pending_size
            self._sav_mpl_pending_size = None
            if not size or self.savings_canvas is not mpl_canvas:
                return
            w, h = size
            if w <= 10 or h <= 10 or (w == last_applied[0] and h == last_applied[1]):
                return
            if hasattr(self, "tabview") and self._active_tab_key() != "savings":
                self._dirty_tabs["savings"] = True
                return
            try:
                if not tk_canvas.winfo_exists():
                    return
                last_applied[0], last_applied[1] = w, h
                if hasattr(mpl_canvas, "_resize_figure_for_canvas_size"):
                    mpl_canvas._resize_figure_for_canvas_size(w, h)
                else:
                    class _Evt:
                        pass
                    ev = _Evt()
                    ev.width = w
                    ev.height = h
                    orig_resize(ev)
            except Exception:
                pass

        def _on_sav_configure(event):
            w, h = getattr(event, "width", 0), getattr(event, "height", 0)
            if w <= 10 or h <= 10:
                return
            if hasattr(self, "tabview") and self._active_tab_key() != "savings":
                self._sav_mpl_pending_size = (w, h)
                self._dirty_tabs["savings"] = True
                return
            if last_applied[0] == 0 and last_applied[1] == 0:
                last_applied[0], last_applied[1] = w, h
                try:
                    orig_resize(event)
                except Exception:
                    pass
                return
            self._sav_mpl_pending_size = (w, h)
            if self._sav_mpl_resize_after_id is not None:
                try:
                    self.after_cancel(self._sav_mpl_resize_after_id)
                except Exception:
                    pass
            self._sav_mpl_resize_after_id = self.after(90, _flush_sav_resize)

        tk_canvas.bind("<Configure>", _on_sav_configure)

    def _on_close(self):
        pending_scale_save = self._ui_scale_post_after_id is not None or self._ui_scale_pending is not None
        if self._ui_scale_pending is not None:
            self.ui_scale = self._ui_scale_pending
            self._ui_scale_pending = None
        for timer_id in (
            self._rollover_after_id,
            self._search_after_id,
            self._trans_chunk_after_id,
            self._theme_after_id,
            self._toast_after_id,
            self._resize_after_id,
            self._win_resize_after_id,
            self._insights_resize_after_id,
            self._mpl_resize_after_id,
            self._sav_mpl_resize_after_id,
            self._ui_scale_after_id,
            self._ui_scale_post_after_id,
        ):
            if timer_id is not None:
                try:
                    self.after_cancel(timer_id)
                except Exception:
                    pass
        if pending_scale_save:
            self.save_config()
        if not self.view_mode:
            if self._month_dirty:
                self.save_current_month()
            if self._config_dirty:
                self.save_config()
        if self.fig is not None:
            self.fig.clear()
            self.fig = None
            self.canvas = None
        if self.savings_fig is not None:
            self.savings_fig.clear()
            self.savings_fig = None
            self.savings_canvas = None
        self.quit()
        self.destroy()

    # --- Monthly File Management & Persistence ---
    def _ensure_monthly_dir(self):
        if not self._monthly_dir_ensured:
            os.makedirs(MONTHLY_DIR, exist_ok=True)
            self._monthly_dir_ensured = True

    def get_month_file_path(self, month_key):
        return os.path.join(MONTHLY_DIR, f"budget_{month_key}.json")

    def get_period_bounds(self, period_key=None):
        """Return inclusive (start_date, end_date) for any saved or active period key."""
        key = period_key or self.active_display_month
        if key == self.active_display_month:
            return self.period_start, self.period_end
        if key == self.current_month:
            s = _parse_iso_date(self.active_period_start)
            e = _parse_iso_date(self.active_period_end)
            if s is not None and e is not None:
                return s, e
        if key in self._period_bounds_cache:
            return self._period_bounds_cache[key]
        path = self.get_month_file_path(key)
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    s = _parse_iso_date(str(data.get("period_start", "")))
                    e = _parse_iso_date(str(data.get("period_end", "")))
                    if s is not None and e is not None:
                        self._period_bounds_cache[key] = (s, e)
                        return s, e
            except (json.JSONDecodeError, OSError):
                pass
        bounds = _month_bounds(key)
        self._period_bounds_cache[key] = bounds
        return bounds

    def format_period(self, period_key=None, compact=False):
        """Return localized human-readable label for a period (e.g. '2026-12' or 'Dec 10 – Jan 9')."""
        s, e = self.get_period_bounds(period_key)
        return _format_period_label(s, e, lang=self.language, compact=compact)

    def get_workday_month(self):
        return _workday_month_for_period(
            self.active_display_month,
            period_start=self.period_start,
            period_end=self.period_end,
            planned_next_payday=self.display_planned_next_payday,
        )

    def list_available_months(self):
        """Return sorted list (newest first) of period keys found in monthly_data/ plus current_month."""
        self._ensure_monthly_dir()
        months = {self.current_month}
        try:
            for fname in os.listdir(MONTHLY_DIR):
                m = MONTH_FILE_RE.match(fname)
                if m:
                    months.add(m.group(1))
        except OSError:
            pass
        return sorted(months, key=lambda k: (self.get_period_bounds(k)[0], k), reverse=True)

    def _resolve_saved_active_period(self):
        today = date.today()
        cfg_key = self.last_active_month if (self.last_active_month and MONTH_KEY_RE.match(self.last_active_month)) else ""
        cfg_start = _parse_iso_date(self.active_period_start)
        cfg_end = _parse_iso_date(self.active_period_end)
        cfg_next = _parse_iso_date(self.planned_next_payday)

        if cfg_key and cfg_start is not None and cfg_end is not None:
            if cfg_next is None or cfg_next <= cfg_end:
                cfg_next = cfg_end + timedelta(days=1)
            return cfg_key, cfg_start, cfg_end, cfg_next

        if cfg_key:
            s, e = self.get_period_bounds(cfg_key)
            return cfg_key, s, e, e + timedelta(days=1)

        p_s, p_e, p_next = _period_bounds_for_date(today, self.salary_day)
        p_key = _period_key_for_start(p_s, self.salary_day)
        return p_key, p_s, p_e, p_next

    def _init_storage_and_load(self):
        self._ensure_monthly_dir()
        today = date.today()
        today_month = today.strftime("%Y-%m")

        has_saved_month_files = os.path.isdir(MONTHLY_DIR) and any(
            MONTH_FILE_RE.match(fname) for fname in os.listdir(MONTHLY_DIR)
        )
        had_existing_data = (
            os.path.exists(CONFIG_FILE)
            or os.path.exists(LEGACY_DATA_FILE)
            or has_saved_month_files
        )

        # 1. Migrate legacy budget_data.json if config doesn't exist yet
        if not os.path.exists(CONFIG_FILE) and os.path.exists(LEGACY_DATA_FILE):
            self._migrate_legacy_data(today_month)

        if not had_existing_data:
            self.onboarding_completed = False

        # 2. Load global config
        self.load_config()

        # 3. Resolve saved active period & handle automatic payday rollover if planned payday passed
        cur_key, cur_start, cur_end, cur_next = self._resolve_saved_active_period()
        if today >= cur_next:
            new_s, new_e, new_next = _period_bounds_for_date(today, self.salary_day)
            new_key = _period_key_for_start(new_s, self.salary_day)
            self._rollover_month(
                old_month=cur_key,
                new_month=new_key,
                old_end_date=cur_end,
                new_start_date=new_s,
                new_end_date=new_e,
                new_planned_next=new_next,
            )
            self.current_month = new_key
            self.active_period_start = new_s.isoformat()
            self.active_period_end = new_e.isoformat()
            self.planned_next_payday = new_next.isoformat()
        else:
            self.current_month = cur_key
            self.active_period_start = cur_start.isoformat()
            self.active_period_end = cur_end.isoformat()
            self.planned_next_payday = cur_next.isoformat()
            self.last_active_month = cur_key

        # 4. Ensure current period file exists & load it
        self.load_month_live(self.current_month)
        if self.onboarding_completed:
            self.sync_recurring_bills_for_current_month()

    def _migrate_legacy_data(self, today_month):
        """One-time migration from legacy single budget_data.json to config + per-month files."""
        try:
            with open(LEGACY_DATA_FILE, "r", encoding="utf-8") as f:
                legacy = json.load(f)
        except (json.JSONDecodeError, OSError):
            return

        if isinstance(legacy, list):
            salary = 0.0
            currency = "€"
            want_limit = 0.0
            mindful_check = True
            presets = copy.deepcopy(DEFAULT_PRESETS)
            wishlist = []
            entries = legacy
            resisted = []
        elif isinstance(legacy, dict):
            salary = float(legacy.get("salary", 0.0))
            currency = legacy.get("currency", "€")
            want_limit = float(legacy.get("want_limit", 0.0))
            mindful_check = bool(legacy.get("mindful_check", True))
            presets = legacy.get("presets") if isinstance(legacy.get("presets"), list) else copy.deepcopy(DEFAULT_PRESETS)
            wishlist = legacy.get("wishlist", [])
            entries = legacy.get("entries", [])
            resisted = legacy.get("resisted", [])
        else:
            return

        # Group entries and resisted by YYYY-MM
        months_bucket = {}
        for item in entries:
            d_str = str(item.get("date", ""))
            m_key = d_str[:7] if len(d_str) >= 7 and _validate_iso_date(d_str[:10]) else today_month
            months_bucket.setdefault(m_key, {"entries": [], "resisted": []})["entries"].append(item)

        for r in resisted:
            d_str = str(r.get("date", ""))
            m_key = d_str[:7] if len(d_str) >= 7 and _validate_iso_date(d_str[:10]) else today_month
            months_bucket.setdefault(m_key, {"entries": [], "resisted": []})["resisted"].append(r)

        if today_month not in months_bucket:
            months_bucket[today_month] = {"entries": [], "resisted": []}

        now_iso = datetime.now().isoformat(timespec="seconds")
        for m_key, bucket in months_bucket.items():
            path = self.get_month_file_path(m_key)
            if not os.path.exists(path):
                payload = {
                    "month": m_key,
                    "closed": m_key < today_month,
                    "last_saved_at": now_iso,
                    "salary": salary,
                    "currency": currency,
                    "want_limit": want_limit,
                    "entries": bucket["entries"],
                    "resisted": bucket["resisted"],
                    "dismissed_recurring_ids": [],
                }
                self._write_json(path, payload)

        cfg = {
            "default_salary": salary,
            "default_want_limit": want_limit,
            "currency": currency,
            "language": "en",
            "mindful_check": mindful_check,
            "presets": presets,
            "wishlist": wishlist,
            "recurring_bills": [],
            "last_active_month": today_month,
        }
        self._write_json(CONFIG_FILE, cfg)

    def _next_backup_path(self, stem):
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        candidate = os.path.join(BACKUP_DIR, f"{stem}_{ts}.json")
        idx = 1
        while os.path.exists(candidate):
            candidate = os.path.join(BACKUP_DIR, f"{stem}_{ts}_{idx:02d}.json")
            idx += 1
        return candidate

    def _prune_backups(self, stem):
        prefix = f"{stem}_"
        try:
            files = sorted(
                f for f in os.listdir(BACKUP_DIR) if f.startswith(prefix) and f.endswith(".json")
            )
            excess = len(files) - MAX_ROLLING_BACKUPS
            for old_name in files[: max(0, excess)]:
                try:
                    os.remove(os.path.join(BACKUP_DIR, old_name))
                except OSError:
                    pass
        except OSError:
            pass

    def _write_json(self, path, payload, create_backup=True):
        serialized = json.dumps(payload, indent=2, ensure_ascii=False)
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)

        stem = os.path.splitext(os.path.basename(path))[0]

        # If this is the very first backup for an existing file, snapshot the pre-existing file first
        if create_backup and stem not in self._backup_stems_ready and os.path.exists(path):
            try:
                if os.path.getsize(path) > 0:
                    os.makedirs(BACKUP_DIR, exist_ok=True)
                    prefix = f"{stem}_"
                    has_prior = any(
                        f.startswith(prefix) and f.endswith(".json") for f in os.listdir(BACKUP_DIR)
                    )
                    if not has_prior:
                        shutil.copy2(path, self._next_backup_path(stem))
                    self._backup_stems_ready.add(stem)
            except OSError:
                pass

        # Atomic write via temp file + fsync + os.replace to prevent crash corruption
        tmp_path = f"{path}.tmp.{os.getpid()}"
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                f.write(serialized)
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass
            os.replace(tmp_path, path)
        except Exception:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except OSError:
                pass
            raise

        # Save rolling backup copy of the newly written JSON and retain last MAX_ROLLING_BACKUPS saves
        if create_backup:
            try:
                os.makedirs(BACKUP_DIR, exist_ok=True)
                backup_path = self._next_backup_path(stem)
                with open(backup_path, "w", encoding="utf-8") as bf:
                    bf.write(serialized)
                self._backup_stems_ready.add(stem)
                self._prune_backups(stem)
            except OSError:
                pass

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                if isinstance(cfg, dict):
                    self.default_salary = float(cfg.get("default_salary", 0.0))
                    self.default_want_limit = float(cfg.get("default_want_limit", 0.0))
                    raw_hrs = float(cfg.get("work_hours_per_month", WORK_HOURS_PER_MONTH))
                    self.default_work_hours = raw_hrs if raw_hrs > 0 else WORK_HOURS_PER_MONTH
                    raw_wh_mode = cfg.get("work_hours_mode")
                    if raw_wh_mode in WORK_HOURS_MODES:
                        self.work_hours_mode = raw_wh_mode
                    else:
                        self.work_hours_mode = (
                            "manual"
                            if abs(self.default_work_hours - WORK_HOURS_PER_MONTH) > 1e-6
                            else "auto"
                        )
                    self.salary_day = _normalize_salary_day(cfg.get("salary_day", DEFAULT_SALARY_DAY))
                    self.active_period_start = str(cfg.get("active_period_start", "") or "").strip()
                    self.active_period_end = str(cfg.get("active_period_end", "") or "").strip()
                    self.planned_next_payday = str(cfg.get("planned_next_payday", "") or "").strip()
                    self.currency = cfg.get("currency", "€")
                    if self.currency not in CURRENCIES:
                        self.currency = "€"
                    self.language = normalize_lang(cfg.get("language", "en"))
                    saved_theme = cfg.get("color_theme", "classic")
                    saved_theme = LEGACY_THEME_ALIASES.get(saved_theme, saved_theme)
                    self.color_theme = saved_theme if saved_theme in COLOR_THEMES else "classic"
                    saved_mode = cfg.get("theme_mode", COLOR_THEMES[self.color_theme]["default_appearance"])
                    self.theme_mode = saved_mode if saved_mode in ("System", "Dark", "Light") else "System"
                    self.ui_scale = _normalize_ui_scale(cfg.get("ui_scale", UI_SCALE_DEFAULT))
                    self.mindful_check = bool(cfg.get("mindful_check", True))
                    self.recurring_bills_collapsed = bool(cfg.get("recurring_bills_collapsed", False))
                    self.extra_income_collapsed = bool(cfg.get("extra_income_collapsed", False))
                    raw_groups = cfg.get("recurring_groups", [])
                    self.recurring_groups = (
                        [str(g).strip() for g in raw_groups if str(g).strip()]
                        if isinstance(raw_groups, list) else []
                    )
                    raw_cg = cfg.get("collapsed_recurring_groups", [])
                    self.collapsed_recurring_groups = (
                        [str(g).strip() for g in raw_cg if str(g).strip()]
                        if isinstance(raw_cg, list) else []
                    )
                    if "presets" in cfg and isinstance(cfg["presets"], list):
                        self.presets = cfg["presets"]
                    else:
                        self.presets = copy.deepcopy(DEFAULT_PRESETS)
                    self.wishlist = cfg.get("wishlist", [])
                    self.recurring_bills = cfg.get("recurring_bills", [])
                    self.savings_entries = (
                        cfg.get("savings_entries", []) if isinstance(cfg.get("savings_entries"), list) else []
                    )
                    try:
                        self.savings_goal = max(0.0, round(float(cfg.get("savings_goal", 0.0) or 0.0), 2))
                    except (TypeError, ValueError):
                        self.savings_goal = 0.0
                    try:
                        self.savings_apy = max(0.0, min(50.0, round(float(cfg.get("savings_apy", 4.0)), 2)))
                    except (TypeError, ValueError):
                        self.savings_apy = 4.0
                    try:
                        yr = int(cfg.get("savings_proj_years", 5))
                        self.savings_proj_years = yr if yr in SAVINGS_HORIZONS else 5
                    except (TypeError, ValueError):
                        self.savings_proj_years = 5
                    try:
                        self.savings_proj_extra = max(0.0, round(float(cfg.get("savings_proj_extra", 100.0)), 2))
                    except (TypeError, ValueError):
                        self.savings_proj_extra = 100.0
                    self.sidebar_card_order = _normalize_sidebar_card_order(cfg.get("sidebar_card_order"))
                    self.sidebar_card_heights = _normalize_sidebar_card_heights(cfg.get("sidebar_card_heights"))
                    self.last_active_month = cfg.get("last_active_month", self.current_month)
                    self.onboarding_completed = bool(cfg.get("onboarding_completed", True))
                    self._normalize_config_items()
                    self._config_dirty = False
                    return
            except (json.JSONDecodeError, OSError, ValueError):
                pass

        self.default_salary = 0.0
        self.default_want_limit = 0.0
        self.default_work_hours = WORK_HOURS_PER_MONTH
        self.work_hours_mode = "auto"
        self.salary_day = DEFAULT_SALARY_DAY
        _ps, _pe, _pn = _period_bounds_for_date(date.today(), self.salary_day)
        self.active_period_start = _ps.isoformat()
        self.active_period_end = _pe.isoformat()
        self.planned_next_payday = _pn.isoformat()
        self.currency = "€"
        self.language = "en"
        self.color_theme = "classic"
        self.theme_mode = "System"
        self.ui_scale = UI_SCALE_DEFAULT
        self.mindful_check = True
        self.recurring_bills_collapsed = False
        self.extra_income_collapsed = False
        self.recurring_groups = []
        self.collapsed_recurring_groups = []
        self.presets = copy.deepcopy(DEFAULT_PRESETS)
        self.wishlist = []
        self.recurring_bills = []
        self.savings_entries = []
        self.savings_goal = 0.0
        self.savings_apy = 4.0
        self.savings_proj_years = 5
        self.savings_proj_extra = 100.0
        self.sidebar_card_order = list(DEFAULT_SIDEBAR_CARD_ORDER)
        self.sidebar_card_heights = {}
        self.last_active_month = self.current_month
        self.save_config()

    def _normalize_config_items(self):
        next_preset_id = _next_id(self.presets)
        for preset in self.presets:
            preset.setdefault("necessity", "Unnecessary")
            preset.setdefault("type", "Everyday Expense")
            preset.setdefault("category", "Other")
            preset["price"] = round(float(preset.get("price", 0.0)), 2)
            if "id" not in preset:
                preset["id"] = next_preset_id
                next_preset_id += 1

        seen_groups = set()
        dedup_groups = []
        for g in self.recurring_groups:
            gs = str(g).strip()
            if gs and gs != UNGROUPED_REC_GROUP_KEY and gs not in seen_groups:
                seen_groups.add(gs)
                dedup_groups.append(gs)

        next_bill_id = _next_id(self.recurring_bills)
        for bill in self.recurring_bills:
            bill.setdefault("necessity", "Essential")
            bill.setdefault("category", "Housing")
            bill.setdefault("comment", "")
            bill.setdefault("end_date", "")
            grp = str(bill.get("group", "") or "").strip()
            if grp == UNGROUPED_REC_GROUP_KEY:
                grp = ""
            bill["group"] = grp
            if grp and grp not in seen_groups:
                seen_groups.add(grp)
                dedup_groups.append(grp)
            bill["price"] = round(float(bill.get("price", 0.0)), 2)
            if "id" not in bill:
                bill["id"] = next_bill_id
                next_bill_id += 1
        self.recurring_groups = dedup_groups

        seen_cg = set()
        dedup_cg = []
        for g in self.collapsed_recurring_groups:
            gs = str(g).strip()
            if gs and gs not in seen_cg:
                seen_cg.add(gs)
                dedup_cg.append(gs)
        self.collapsed_recurring_groups = dedup_cg

        next_sav_id = _next_id(self.savings_entries)
        clean_savings = []
        for item in self.savings_entries:
            if not isinstance(item, dict):
                continue
            try:
                amt = round(float(item.get("amount", 0.0) or 0.0), 2)
            except (TypeError, ValueError):
                continue
            if amt <= 0:
                continue
            etype = "withdraw" if str(item.get("type", "deposit")).lower() == "withdraw" else "deposit"
            src = str(item.get("source", "General") or "General").strip()
            if src not in SAVINGS_SOURCES:
                src = "General"
            d_str = str(item.get("date", "") or "").strip()
            if _parse_iso_date(d_str) is None:
                d_str = date.today().isoformat()
            eid = item.get("id")
            if not isinstance(eid, int):
                eid = next_sav_id
                next_sav_id += 1
            clean_savings.append({
                "id": eid,
                "date": d_str,
                "type": etype,
                "amount": amt,
                "source": src,
                "note": str(item.get("note", "") or "").strip(),
                "period_key": str(item.get("period_key", "") or "").strip(),
                **({"is_initial": True} if item.get("is_initial") else {}),
            })
        self.savings_entries = clean_savings

    def save_config(self):
        cfg = {
            "default_salary": self.default_salary,
            "default_want_limit": self.default_want_limit,
            "work_hours_per_month": self.default_work_hours,
            "work_hours_mode": self.work_hours_mode,
            "salary_day": self.salary_day,
            "active_period_start": self.active_period_start,
            "active_period_end": self.active_period_end,
            "planned_next_payday": self.planned_next_payday,
            "currency": self.currency,
            "language": self.language,
            "color_theme": self.color_theme,
            "theme_mode": self.theme_mode,
            "ui_scale": self.ui_scale,
            "mindful_check": self.mindful_check,
            "recurring_bills_collapsed": self.recurring_bills_collapsed,
            "extra_income_collapsed": self.extra_income_collapsed,
            "recurring_groups": self.recurring_groups,
            "collapsed_recurring_groups": self.collapsed_recurring_groups,
            "presets": self.presets,
            "wishlist": self.wishlist,
            "recurring_bills": self.recurring_bills,
            "savings_entries": self.savings_entries,
            "savings_goal": self.savings_goal,
            "savings_apy": self.savings_apy,
            "savings_proj_years": self.savings_proj_years,
            "savings_proj_extra": self.savings_proj_extra,
            "sidebar_card_order": list(self.sidebar_card_order),
            "sidebar_card_heights": dict(self.sidebar_card_heights),
            "last_active_month": self.last_active_month,
            "onboarding_completed": bool(self.onboarding_completed),
        }
        self._write_json(CONFIG_FILE, cfg)
        self._config_dirty = False

    def _normalize_entries(self, entries):
        seen_ids = set()
        next_entry_id = _next_id(entries)
        for item in entries:
            item.setdefault("necessity", "Essential")
            if item["necessity"] not in NECESSITY_LEVELS:
                item["necessity"] = "Essential"
            item.setdefault("category", "Other")
            item.setdefault("type", "Everyday Expense")
            item.setdefault("comment", "")
            item["price"] = round(float(item.get("price", 0.0)), 2)
            if item.get("recurring_id") is not None:
                item["paid"] = bool(item.get("paid", False))
            item_id = item.get("id")
            if item_id is None or item_id in seen_ids:
                item["id"] = next_entry_id
                next_entry_id += 1
            seen_ids.add(item["id"])

    def _apply_period_bounds_for_load(self, month_key, data):
        """Resolve and set (period_start, period_end, display_planned_next_payday) when loading a period."""
        f_s = _parse_iso_date(str(data.get("period_start", ""))) if isinstance(data, dict) else None
        f_e = _parse_iso_date(str(data.get("period_end", ""))) if isinstance(data, dict) else None
        f_n = _parse_iso_date(str(data.get("planned_next_payday", ""))) if isinstance(data, dict) else None

        if not self.view_mode:
            c_s = _parse_iso_date(self.active_period_start)
            c_e = _parse_iso_date(self.active_period_end)
            c_n = _parse_iso_date(self.planned_next_payday)
            if f_s is not None and f_e is not None:
                p_s, p_e = f_s, f_e
                p_n = f_n if (f_n is not None and f_n > p_e) else (p_e + timedelta(days=1))
            elif c_s is not None and c_e is not None:
                p_s, p_e = c_s, c_e
                p_n = c_n if (c_n is not None and c_n > p_e) else (p_e + timedelta(days=1))
            else:
                p_s, p_e = _month_bounds(month_key)
                p_n = p_e + timedelta(days=1)
            self.period_start = p_s
            self.period_end = p_e
            self.display_planned_next_payday = p_n
            self.active_period_start = p_s.isoformat()
            self.active_period_end = p_e.isoformat()
            self.planned_next_payday = p_n.isoformat()
        else:
            if f_s is not None and f_e is not None:
                p_s, p_e = f_s, f_e
                p_n = f_n if (f_n is not None and f_n > p_e) else (p_e + timedelta(days=1))
            else:
                p_s, p_e = _month_bounds(month_key)
                p_n = p_e + timedelta(days=1)
            self.period_start = p_s
            self.period_end = p_e
            self.display_planned_next_payday = p_n

        self._period_bounds_cache[month_key] = (self.period_start, self.period_end)

    def get_extra_income_total(self):
        return sum_extra_incomes(self.extra_incomes)

    def get_effective_income(self):
        return round(float(self.salary) + self.carryover + self.get_extra_income_total(), 2)

    def _normalize_extra_incomes(self, items):
        if not isinstance(items, list):
            return []
        xi_id = _next_id(items)
        seen = set()
        clean = []
        for xi in items:
            if not isinstance(xi, dict):
                continue
            try:
                amt = round(float(xi.get("amount", 0.0) or 0.0), 2)
            except (TypeError, ValueError):
                continue
            if amt <= 0:
                continue
            tag = canon_income_tag(str(xi.get("tag", "Side Income") or "Side Income").strip())
            if tag not in INCOME_TAGS:
                tag = "Side Income"
            d_str = str(xi.get("date", "") or "").strip()
            if _parse_iso_date(d_str) is None:
                d_str = date.today().isoformat()
            xid = xi.get("id")
            if not isinstance(xid, int) or xid in seen:
                xid = xi_id
                xi_id += 1
            seen.add(xid)
            clean.append({
                "id": xid,
                "date": d_str,
                "amount": amt,
                "tag": tag,
                "comment": str(xi.get("comment", "") or "").strip(),
            })
        return clean

    def load_month_live(self, month_key):
        """Load the current live period file (creating a fresh one if missing)."""
        self.view_mode = False
        self.viewed_file_path = None
        self.current_month = month_key
        self.active_display_month = month_key

        path = self.get_month_file_path(month_key)
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    self._apply_period_bounds_for_load(month_key, data)
                    self.salary = period_base_salary(data, self.default_salary)
                    try:
                        self.carryover = round(max(0.0, float(data.get("carryover", 0.0) or 0.0)), 2)
                    except (TypeError, ValueError):
                        self.carryover = 0.0
                    self.is_initial_period = bool(data.get("is_initial_period", False))
                    self.want_limit = float(data.get("want_limit", self.default_want_limit))
                    if self.work_hours_mode == "auto":
                        self.work_hours_per_month = _calc_auto_work_hours(self.get_workday_month())
                    else:
                        raw_hrs = float(data.get("work_hours_per_month", self.default_work_hours))
                        self.work_hours_per_month = raw_hrs if raw_hrs > 0 else self.default_work_hours
                    self.entries = data.get("entries", [])
                    self.extra_incomes = self._normalize_extra_incomes(data.get("extra_incomes", []))
                    self.resisted = data.get("resisted", [])
                    self.dismissed_recurring_ids = list(data.get("dismissed_recurring_ids", []))
                    self._normalize_entries(self.entries)
                    self._month_dirty = False
                    return
            except (json.JSONDecodeError, OSError, ValueError):
                pass

        # Create brand-new clear file for this period
        self._apply_period_bounds_for_load(month_key, None)
        self.salary = self.default_salary
        self.carryover = 0.0
        self.is_initial_period = False
        self.want_limit = self.default_want_limit
        self.work_hours_per_month = (
            _calc_auto_work_hours(self.get_workday_month())
            if self.work_hours_mode == "auto"
            else self.default_work_hours
        )
        self.entries = []
        self.extra_incomes = []
        self.resisted = []
        self.dismissed_recurring_ids = []
        if self.onboarding_completed:
            self.save_current_month()

    def save_current_month(self, closed=False):
        """Save live current period data. Strictly blocked in View Mode so archived & current data never mix."""
        if self.view_mode:
            return
        path = self.get_month_file_path(self.current_month)
        now_iso = datetime.now().isoformat(timespec="seconds")
        payload = {
            "month": self.current_month,
            "period_start": self.period_start.isoformat(),
            "period_end": self.period_end.isoformat(),
            "planned_next_payday": self.display_planned_next_payday.isoformat(),
            "closed": bool(closed),
            "last_saved_at": now_iso,
            "salary": self.salary,
            "base_salary": self.default_salary,
            "carryover": self.carryover,
            "is_initial_period": bool(self.is_initial_period),
            "work_hours_per_month": self.work_hours_per_month,
            "work_hours_mode": self.work_hours_mode,
            "currency": self.currency,
            "want_limit": self.want_limit,
            "entries": self.entries,
            "extra_incomes": self.extra_incomes,
            "resisted": self.resisted,
            "dismissed_recurring_ids": self.dismissed_recurring_ids,
        }
        if closed:
            payload["closed_at"] = now_iso
        self._write_json(path, payload)
        self._month_dirty = False

    def manual_save(self):
        """Manually save current month data & config immediately, creating rolling backups."""
        if self.view_mode:
            self._show_toast(self._t("toast_save_blocked_view"), kind="warn", duration_ms=2600)
            return False
        self.save_current_month()
        self.save_config()
        now_str = datetime.now().strftime("%H:%M:%S")
        self._show_toast(self._t("toast_manual_saved", time=now_str), kind="ok", duration_ms=2400)
        return True

    def _on_save_shortcut(self, _event=None):
        self.manual_save()
        return "break"

    def _rollover_month(
        self,
        old_month,
        new_month,
        live_rollover=False,
        old_end_date=None,
        new_start_date=None,
        new_end_date=None,
        new_planned_next=None,
        moved_entries=None,
        moved_resisted=None,
        moved_extra_incomes=None,
    ):
        """Make final save in ending period's file and create a fresh new period file with unspent carryover."""
        old_path = self.get_month_file_path(old_month)
        now_iso = datetime.now().isoformat(timespec="seconds")

        if new_start_date is None or new_end_date is None:
            def_s, def_e = _month_bounds(new_month)
            new_start_date = new_start_date or def_s
            new_end_date = new_end_date or def_e
        if new_planned_next is None:
            new_planned_next = new_end_date + timedelta(days=1)

        carryover = 0.0
        if live_rollover and not self.view_mode and self.current_month == old_month:
            old_spent = sum(float(e.get("price", 0.0) or 0.0) for e in self.entries)
            old_extra = self.get_extra_income_total()
            carryover = round(max(0.0, float(self.salary) + self.carryover + old_extra - old_spent), 2)
            if old_end_date is not None:
                self.period_end = old_end_date
                self.active_period_end = old_end_date.isoformat()
                self.display_planned_next_payday = old_end_date + timedelta(days=1)
                self._period_bounds_cache[old_month] = (self.period_start, old_end_date)
            self.save_current_month(closed=True)
        elif os.path.exists(old_path):
            try:
                with open(old_path, "r", encoding="utf-8") as f:
                    old_data = json.load(f)
                if isinstance(old_data, dict):
                    old_sal = period_base_salary(old_data)
                    old_carryover = period_carryover(old_data)
                    old_extra = sum_extra_incomes(old_data.get("extra_incomes", []))
                    old_entries = old_data.get("entries", [])
                    old_spent = (
                        sum(float(e.get("price", 0.0) or 0.0) for e in old_entries)
                        if isinstance(old_entries, list)
                        else 0.0
                    )
                    carryover = round(max(0.0, old_sal + old_carryover + old_extra - old_spent), 2)
                    if old_end_date is not None:
                        old_data["period_end"] = old_end_date.isoformat()
                        old_data["planned_next_payday"] = (old_end_date + timedelta(days=1)).isoformat()
                        s_old = _parse_iso_date(str(old_data.get("period_start", "")))
                        if s_old is not None:
                            self._period_bounds_cache[old_month] = (s_old, old_end_date)
                    old_data["closed"] = True
                    old_data["closed_at"] = now_iso
                    old_data["last_saved_at"] = now_iso
                    self._write_json(old_path, old_data)
            except (json.JSONDecodeError, OSError):
                pass

        # Create clean new period file if it does not exist yet
        new_path = self.get_month_file_path(new_month)
        if not os.path.exists(new_path):
            wh_month = _workday_month_for_period(
                new_month,
                period_start=new_start_date,
                period_end=new_end_date,
                planned_next_payday=new_planned_next,
            )
            new_hours = (
                _calc_auto_work_hours(wh_month)
                if self.work_hours_mode == "auto"
                else self.default_work_hours
            )
            new_salary = round(self.default_salary, 2)
            fresh_payload = {
                "month": new_month,
                "period_start": new_start_date.isoformat(),
                "period_end": new_end_date.isoformat(),
                "planned_next_payday": new_planned_next.isoformat(),
                "closed": False,
                "last_saved_at": now_iso,
                "salary": new_salary,
                "base_salary": self.default_salary,
                "carryover": carryover,
                "is_initial_period": False,
                "work_hours_per_month": new_hours,
                "work_hours_mode": self.work_hours_mode,
                "currency": self.currency,
                "want_limit": self.default_want_limit,
                "entries": list(moved_entries or []),
                "extra_incomes": list(moved_extra_incomes or []),
                "resisted": list(moved_resisted or []),
                "dismissed_recurring_ids": [],
            }
            self._write_json(new_path, fresh_payload)
        elif moved_entries or moved_resisted or moved_extra_incomes:
            try:
                with open(new_path, "r", encoding="utf-8") as f:
                    ex_data = json.load(f)
                if isinstance(ex_data, dict):
                    ex_data["period_start"] = new_start_date.isoformat()
                    ex_data["period_end"] = new_end_date.isoformat()
                    ex_data["planned_next_payday"] = new_planned_next.isoformat()
                    ex_data["closed"] = False
                    ex_data.setdefault("entries", []).extend(moved_entries or [])
                    ex_data.setdefault("extra_incomes", []).extend(moved_extra_incomes or [])
                    ex_data.setdefault("resisted", []).extend(moved_resisted or [])
                    ex_data["last_saved_at"] = now_iso
                    self._write_json(new_path, ex_data)
            except (json.JSONDecodeError, OSError):
                pass

        self._period_bounds_cache[new_month] = (new_start_date, new_end_date)
        self.last_active_month = new_month
        self.active_period_start = new_start_date.isoformat()
        self.active_period_end = new_end_date.isoformat()
        self.planned_next_payday = new_planned_next.isoformat()
        self.save_config()
        return carryover

    def _periodic_month_check(self):
        """Periodically checks if the active payday period rolled over while the app stayed open."""
        today = date.today()
        planned_next = _parse_iso_date(self.planned_next_payday)
        if planned_next is None:
            _, p_end = self.get_period_bounds(self.current_month)
            planned_next = p_end + timedelta(days=1)

        if today >= planned_next:
            old_month = self.current_month
            old_start, old_end = self.get_period_bounds(old_month)
            new_s, new_e, new_next = _period_bounds_for_date(today, self.salary_day)
            new_key = _period_key_for_start(new_s, self.salary_day)
            old_label = _format_period_label(old_start, old_end, lang=self.language, compact=True)
            new_label = _format_period_label(new_s, new_e, lang=self.language, compact=True)
            was_viewing = self.view_mode
            self._rollover_month(
                old_month=old_month,
                new_month=new_key,
                live_rollover=True,
                old_end_date=old_end,
                new_start_date=new_s,
                new_end_date=new_e,
                new_planned_next=new_next,
            )
            self.current_month = new_key

            if not was_viewing:
                self.load_month_live(new_key)
                self.sync_recurring_bills_for_current_month()
                self._sync_inputs_from_state()
                self._refresh_month_selector()
                self.refresh_ui()
                msg = self._t("dlg_new_month_msg", old=old_label, new=new_label)
                if self.carryover > 0:
                    msg += self._t(
                        "dlg_early_confirm_carryover",
                        cur=self.currency,
                        carryover=f"{self.carryover:,.2f}",
                        new_salary=f"{self.salary:,.2f}",
                    )
                messagebox.showinfo(self._t("dlg_new_month_title"), msg)
            else:
                self._refresh_month_selector()

        self._rollover_after_id = self.after(60_000, self._periodic_month_check)

    # --- View Mode (Read-Only Archive Inspection) ---
    def open_month_in_view_mode(self, file_path, label_month=None):
        """Load any saved period file in strict read-only View Mode without touching current period data."""
        if not os.path.exists(file_path):
            messagebox.showwarning(
                self._t("dlg_file_not_found_title"),
                self._t("dlg_file_not_found_msg", path=file_path),
            )
            return

        # Persist current live period before switching away (only if unsaved changes exist)
        if not self.view_mode:
            if self._month_dirty:
                self.save_current_month()
            if self._config_dirty:
                self.save_config()
            if self.editing_entry_id is not None:
                self.cancel_edit()
            if self.editing_recurring_id is not None:
                self.cancel_recurring_edit()
            if self.editing_extra_income_id is not None:
                self.cancel_extra_income_edit()

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict) or "entries" not in data:
                raise ValueError("Not a valid monthly budget file (missing 'entries').")
        except Exception as err:
            messagebox.showerror(
                self._t("dlg_cannot_open_title"),
                self._t("dlg_cannot_open_msg", err=err),
            )
            return

        self.view_mode = True
        self.viewed_file_path = file_path
        self.active_display_month = label_month or data.get("month") or os.path.basename(file_path)
        self._apply_period_bounds_for_load(self.active_display_month, data)

        # Populate display state purely from archive (never saved back!)
        self.salary = period_base_salary(data)
        try:
            self.carryover = round(max(0.0, float(data.get("carryover", 0.0) or 0.0)), 2)
        except (TypeError, ValueError):
            self.carryover = 0.0
        self.is_initial_period = bool(data.get("is_initial_period", False))
        self.want_limit = float(data.get("want_limit", 0.0))
        raw_hrs = float(data.get("work_hours_per_month", self.default_work_hours))
        self.work_hours_per_month = raw_hrs if raw_hrs > 0 else self.default_work_hours
        self.entries = list(data.get("entries", []))
        self.extra_incomes = self._normalize_extra_incomes(data.get("extra_incomes", []))
        self.resisted = list(data.get("resisted", []))
        self.dismissed_recurring_ids = []
        self._normalize_entries(self.entries)
        if self.editing_extra_income_id is not None:
            self.cancel_extra_income_edit(show_toast=False)

        self._sync_inputs_from_state()
        self._apply_view_mode_ui_state()
        self.refresh_ui()

    def return_to_current_month(self):
        """Exit View Mode and reload the live current period cleanly."""
        self.load_month_live(self.current_month)
        self.sync_recurring_bills_for_current_month()
        self._refresh_month_selector()
        self._sync_inputs_from_state()
        self._apply_view_mode_ui_state()
        self.refresh_ui()

    def open_archive_file_dialog(self):
        self._ensure_monthly_dir()
        path = filedialog.askopenfilename(
            title=self._t("dlg_open_archive_title"),
            initialdir=os.path.abspath(MONTHLY_DIR),
            filetypes=[(self._t("dlg_json_files"), "*.json"), (self._t("dlg_all_files"), "*.*")],
        )
        if not path:
            return

        current_abs = os.path.abspath(self.get_month_file_path(self.current_month))
        if os.path.abspath(path) == current_abs:
            if self.view_mode:
                self.return_to_current_month()
            else:
                messagebox.showinfo(self._t("dlg_current_month_title"), self._t("dlg_current_month_msg"))
            return

        self.open_month_in_view_mode(path)

    def _on_month_selected(self, choice):
        month_key = self._month_label_to_key.get(choice, choice.split()[0])
        if month_key == self.current_month:
            if self.view_mode:
                self.return_to_current_month()
            return
        path = self.get_month_file_path(month_key)
        self.open_month_in_view_mode(path, label_month=month_key)

    def _refresh_month_selector(self):
        if not hasattr(self, "month_menu"):
            return
        months = self.list_available_months()
        cur_suffix = self._t("month_current_suffix")
        label_map = {}
        key_to_label = {}
        values = []
        for m in months:
            base_lbl = self.format_period(m, compact=True)
            lbl = f"{base_lbl} {cur_suffix}" if m == self.current_month else base_lbl
            if lbl in label_map:
                lbl = f"{base_lbl} ({m})"
            label_map[lbl] = m
            key_to_label[m] = lbl
            values.append(lbl)
        self._month_label_to_key = label_map
        self.month_menu.configure(values=values)
        if not self.view_mode and self.current_month in key_to_label:
            self.month_menu.set(key_to_label[self.current_month])
        elif self.active_display_month in key_to_label:
            self.month_menu.set(key_to_label[self.active_display_month])

    def _sync_inputs_from_state(self):
        """Sync open settings dialog and want_limit input field to match currently displayed month."""
        if self._settings_dialog is not None and self._settings_dialog.winfo_exists():
            self._settings_dialog.sync_income_fields()

        if hasattr(self, "want_limit_entry"):
            prev_state = self.want_limit_entry.cget("state")
            self.want_limit_entry.configure(state="normal")
            self.want_limit_entry.delete(0, "end")
            if self.want_limit > 0:
                self.want_limit_entry.insert(0, f"{self.want_limit:.2f}")
            self.want_limit_entry.configure(state=prev_state)

    def _set_preset_buttons_state(self, state):
        for btn in self._preset_buttons:
            try:
                btn.configure(state=state)
            except Exception:
                pass
        for btn in self._wishlist_preset_buttons:
            try:
                btn.configure(state=state)
            except Exception:
                pass

    def _apply_view_mode_ui_state(self):
        """Show/hide View Mode banner and enable/disable editing widgets only when mode actually changes."""
        if self._win_resize_frozen:
            self._finish_window_resize(force=True)
        if self.view_mode:
            fname = os.path.basename(self.viewed_file_path) if self.viewed_file_path else self.active_display_month
            self.view_banner_label.configure(
                text=self._t(
                    "view_banner_full",
                    month=self.format_period(self.active_display_month, compact=True),
                    fname=fname,
                    current=self.format_period(self.current_month, compact=True),
                )
            )
            self.view_banner.grid()
        else:
            self.view_banner.grid_remove()

        if self._applied_view_mode == self.view_mode:
            return
        self._applied_view_mode = self.view_mode

        state = "disabled" if self.view_mode else "normal"
        widgets_to_toggle = (
            self.salary_today_btn,
            self.save_now_btn,
            self.manage_presets_btn,
            self.desc_entry,
            self.price_entry,
            self.comment_entry,
            self.category_menu,
            self.type_menu,
            self.necessity_menu,
            self.date_entry,
            self.submit_btn,
            self.send_wishlist_btn,
            self.save_preset_btn,
            self.extra_inc_amt_entry,
            self.extra_inc_tag_menu,
            self.extra_inc_comment_entry,
            self.extra_inc_add_btn,
            self.want_limit_entry,
            self.want_limit_btn,
            self.mindful_switch,
            self.wish_desc_entry,
            self.wish_price_entry,
            self.wish_cat_menu,
            self.wish_cooldown_menu,
            self.wish_add_btn,
            self.wish_resist_now_btn,
            self.rec_desc_entry,
            self.rec_price_entry,
            self.rec_cat_menu,
            self.rec_nec_menu,
            self.rec_group_menu,
            self.rec_manage_groups_btn,
            self.rec_list_groups_btn,
            self.rec_start_entry,
            self.rec_end_entry,
            self.rec_comment_entry,
            self.rec_submit_btn,
            self.rec_sync_btn,
            self.sav_amount_entry,
            self.sav_date_entry,
            self.sav_source_menu,
            self.sav_note_entry,
            self.sav_deposit_btn,
            self.sav_withdraw_btn,
            self.sav_goal_entry,
            self.sav_goal_set_btn,
            self.sav_goal_clear_btn,
        )
        for w in widgets_to_toggle:
            try:
                w.configure(state=state)
            except Exception:
                pass
        if self._trans_rec_folders_btn is not None:
            try:
                self._trans_rec_folders_btn.configure(state=state)
            except Exception:
                pass

        self._set_preset_buttons_state(state)
        if self._settings_dialog is not None and self._settings_dialog.winfo_exists():
            self._settings_dialog._apply_view_mode_state()

    # --- Recurring Monthly Bills Sync ---
    def sync_recurring_bills_for_current_month(self, force_restore_dismissed=False):
        """Auto-materialize active recurring bills that haven't finished yet into current period's entries."""
        if self.view_mode:
            return 0

        if force_restore_dismissed:
            self.dismissed_recurring_ids = []

        added_count = 0
        changed = False
        existing_by_rec_id = {
            e.get("recurring_id"): e for e in self.entries if e.get("recurring_id") is not None
        }

        for bill in self.recurring_bills:
            bid = bill.get("id")
            if not _is_recurring_bill_active(bill, self.current_month, self.period_start, self.period_end):
                continue
            if bid in self.dismissed_recurring_ids:
                continue

            billing_date = _billing_date_for_month(
                bill.get("start_date", ""), self.current_month, self.period_start, self.period_end
            )
            b_group = str(bill.get("group", "") or "").strip()
            if bid in existing_by_rec_id:
                # Keep synced entry updated if recurring bill was modified (preserve paid status)
                entry = existing_by_rec_id[bid]
                for field in ("description", "price", "category", "necessity", "comment"):
                    if entry.get(field) != bill.get(field):
                        entry[field] = bill.get(field)
                        changed = True
                if entry.get("recurring_group", "") != b_group:
                    entry["recurring_group"] = b_group
                    changed = True
                if entry.get("date") != billing_date:
                    entry["date"] = billing_date
                    changed = True
                if "paid" not in entry:
                    entry["paid"] = False
                    changed = True
            else:
                new_entry = {
                    "id": _next_id(self.entries),
                    "date": billing_date,
                    "description": bill["description"],
                    "category": bill.get("category", "Housing"),
                    "type": "Monthly Bill",
                    "necessity": bill.get("necessity", "Essential"),
                    "price": round(float(bill["price"]), 2),
                    "comment": bill.get("comment", ""),
                    "recurring_id": bid,
                    "recurring_group": b_group,
                    "paid": False,
                }
                self.entries.insert(0, new_entry)
                existing_by_rec_id[bid] = new_entry
                added_count += 1
                changed = True

        if changed or force_restore_dismissed:
            self.save_current_month()

        return added_count

    # --- Recurring Bill Folders / Groups ---
    def _get_entry_recurring_group(self, entry):
        rid = entry.get("recurring_id")
        if rid is not None:
            for bill in self.recurring_bills:
                if bill.get("id") == rid:
                    return str(bill.get("group", "") or "").strip()
        grp = str(entry.get("recurring_group", "") or "").strip()
        return "" if grp == UNGROUPED_REC_GROUP_KEY else grp

    def _bucket_recurring_items(self, items, is_entries=True):
        by_group = {}
        extra_order = []
        has_named = False
        for item in items:
            grp = (
                self._get_entry_recurring_group(item)
                if is_entries
                else str(item.get("group", "") or "").strip()
            )
            if grp == UNGROUPED_REC_GROUP_KEY:
                grp = ""
            if grp:
                has_named = True
                if grp not in self.recurring_groups and grp not in extra_order:
                    extra_order.append(grp)
            by_group.setdefault(grp, []).append(item)

        if not has_named:
            return False, []

        buckets = []
        for g in self.recurring_groups:
            if g in by_group:
                buckets.append((g, g, by_group[g]))
        for g in extra_order:
            if g in by_group:
                buckets.append((g, g, by_group[g]))
        if "" in by_group:
            buckets.append((UNGROUPED_REC_GROUP_KEY, "", by_group[""]))
        return True, buckets

    def toggle_recurring_group(self, group_key):
        if not group_key:
            group_key = UNGROUPED_REC_GROUP_KEY
        if group_key in self.collapsed_recurring_groups:
            self.collapsed_recurring_groups = [g for g in self.collapsed_recurring_groups if g != group_key]
        else:
            self.collapsed_recurring_groups.append(group_key)
        self.save_config()
        self.render_transactions_list()

    def count_bills_in_group(self, name):
        return sum(1 for b in self.recurring_bills if str(b.get("group", "") or "").strip() == name)

    def add_recurring_group(self, name):
        clean = str(name or "").strip()
        if not clean or clean == UNGROUPED_REC_GROUP_KEY:
            return False
        if any(g.lower() == clean.lower() for g in self.recurring_groups):
            return False
        self.recurring_groups.append(clean)
        self.save_config()
        self._refresh_rec_group_menu()
        return True

    def rename_recurring_group(self, old_name, new_name):
        old_clean = str(old_name or "").strip()
        new_clean = str(new_name or "").strip()
        if not old_clean or not new_clean or new_clean == UNGROUPED_REC_GROUP_KEY:
            return False
        if old_clean not in self.recurring_groups:
            return False
        if old_clean == new_clean:
            return True
        if any(g.lower() == new_clean.lower() and g != old_clean for g in self.recurring_groups):
            return False

        selected_before = self._selected_rec_group()
        self.recurring_groups = [new_clean if g == old_clean else g for g in self.recurring_groups]
        self.collapsed_recurring_groups = [
            new_clean if g == old_clean else g for g in self.collapsed_recurring_groups
        ]
        for bill in self.recurring_bills:
            if str(bill.get("group", "") or "").strip() == old_clean:
                bill["group"] = new_clean
        month_changed = False
        if not self.view_mode:
            for entry in self.entries:
                if str(entry.get("recurring_group", "") or "").strip() == old_clean:
                    entry["recurring_group"] = new_clean
                    month_changed = True
        self.save_config()
        if month_changed:
            self.save_current_month()
        self._refresh_rec_group_menu(selected=new_clean if selected_before == old_clean else selected_before)
        self.refresh_ui(dirty=("recurring", "trans"))
        return True

    def delete_recurring_group(self, name):
        clean = str(name or "").strip()
        if not clean or clean not in self.recurring_groups:
            return False
        selected_before = self._selected_rec_group()
        self.recurring_groups = [g for g in self.recurring_groups if g != clean]
        self.collapsed_recurring_groups = [g for g in self.collapsed_recurring_groups if g != clean]
        for bill in self.recurring_bills:
            if str(bill.get("group", "") or "").strip() == clean:
                bill["group"] = ""
        month_changed = False
        if not self.view_mode:
            for entry in self.entries:
                if str(entry.get("recurring_group", "") or "").strip() == clean:
                    entry["recurring_group"] = ""
                    month_changed = True
        self.save_config()
        if month_changed:
            self.save_current_month()
        self._refresh_rec_group_menu(selected="" if selected_before == clean else selected_before)
        self.refresh_ui(dirty=("recurring", "trans"))
        return True

    # --- Resizable PanedWindow Helper (Sleek Minimal Dividers with Hover Highlight) ---
    def _sash_color(self):
        return UI_THEME["border"][1 if ctk.get_appearance_mode() == "Dark" else 0]

    def _sash_hover_color(self):
        return UI_THEME["primary"][1 if ctk.get_appearance_mode() == "Dark" else 0]

    def _create_paned(self, parent, orient=tk.VERTICAL):
        cursor = "sb_v_double_arrow" if orient == tk.VERTICAL else "sb_h_double_arrow"
        pw = tk.PanedWindow(
            parent,
            orient=orient,
            sashwidth=6,
            sashpad=1,
            sashrelief="flat",
            showhandle=False,
            bd=0,
            opaqueresize=False,
            sashcursor=cursor,
            bg=self._sash_color(),
        )
        try:
            pw.configure(
                proxybackground=self._sash_hover_color(),
                proxyborderwidth=0,
                proxyrelief="flat",
            )
        except Exception:
            pass
        pw.bind("<Enter>", lambda _e, w=pw: w.configure(bg=self._sash_hover_color()))
        pw.bind("<Leave>", lambda _e, w=pw: w.configure(bg=self._sash_color()))
        self.paned_windows.append(pw)
        return pw

    def _update_paned_colors(self):
        color = self._sash_color()
        proxy_color = self._sash_hover_color()
        for pw in self.paned_windows:
            try:
                pw.configure(bg=color)
                pw.configure(proxybackground=proxy_color)
            except Exception:
                pass

    def _apply_window_minsize(self):
        try:
            sw = max(800, self.winfo_screenwidth() - 60)
            sh = max(560, self.winfo_screenheight() - 80)
        except Exception:
            sw, sh = 1600, 900
        # Keep minimum window size comfortable yet always smaller than screen
        s = min(self.ui_scale, 1.15)
        mw = min(sw, max(820, int(round(1060 * s))))
        mh = min(sh, max(500, int(round(620 * s))))
        try:
            self.minsize(mw, mh)
        except Exception:
            pass

    def _add_scaled_pane(self, pw, child, minsize=None, width=None, height=None, **kwargs):
        stretch = kwargs.get("stretch", "always")
        s = self.ui_scale
        add_kw = dict(kwargs)
        if minsize is not None:
            ms_factor = s if stretch == "never" else min(s, 1.15)
            add_kw["minsize"] = max(80, int(round(minsize * ms_factor)))
        if width is not None:
            add_kw["width"] = max(120, int(round(width * s)))
        if height is not None:
            add_kw["height"] = max(80, int(round(height * s)))
        pw.add(child, **add_kw)
        self._scaled_panes.append(
            {
                "pw": pw,
                "child": child,
                "minsize": minsize,
                "width": width,
                "height": height,
                "stretch": stretch,
            }
        )

    def _apply_paned_scaling(self):
        s = self.ui_scale
        for entry in self._scaled_panes:
            pw = entry["pw"]
            child = entry["child"]
            try:
                if not pw.winfo_exists() or not child.winfo_exists():
                    continue
                cfg = {}
                if entry["minsize"] is not None:
                    ms_factor = s if entry["stretch"] == "never" else min(s, 1.15)
                    cfg["minsize"] = max(80, int(round(entry["minsize"] * ms_factor)))
                if entry["width"] is not None:
                    cfg["width"] = max(120, int(round(entry["width"] * s)))
                if entry["height"] is not None:
                    cfg["height"] = max(80, int(round(entry["height"] * s)))
                if cfg:
                    pw.paneconfigure(child, **cfg)
            except Exception:
                pass

    def _refresh_scale_indicators(self, preview_scale=None):
        val = self.ui_scale if preview_scale is None else preview_scale
        pct_text = f"{int(round(val * 100))}%"
        if hasattr(self, "scale_pct_btn"):
            try:
                self.scale_pct_btn.configure(text=pct_text)
            except Exception:
                pass
        if preview_scale is None and self._settings_dialog is not None and self._settings_dialog.winfo_exists():
            self._settings_dialog.refresh_ui_scale()

    def schedule_ui_scale(self, new_scale, delay_ms=80, show_toast=True):
        """Show instant % feedback and coalesce rapid slider/button/wheel scale ticks into one smooth redraw."""
        target = _normalize_ui_scale(new_scale)
        self._ui_scale_pending = target
        self._ui_scale_pending_toast = bool(show_toast or self._ui_scale_pending_toast)
        self._refresh_scale_indicators(preview_scale=target)
        if self._ui_scale_after_id is not None:
            try:
                self.after_cancel(self._ui_scale_after_id)
            except Exception:
                pass
        self._ui_scale_after_id = self.after(delay_ms, self._flush_scheduled_ui_scale)

    def _flush_scheduled_ui_scale(self):
        self._ui_scale_after_id = None
        target = self._ui_scale_pending
        show_toast = self._ui_scale_pending_toast
        self._ui_scale_pending = None
        self._ui_scale_pending_toast = False
        if target is not None:
            self.change_ui_scale(target, show_toast=show_toast)

    def _finish_ui_scale_post(self):
        self._ui_scale_post_after_id = None
        self.save_config()
        if hasattr(self, "tabview"):
            active = self._active_tab_key()
            if active == "analytics":
                self.draw_analytics_charts()
            elif active == "savings":
                self.render_savings_tab()

    def change_ui_scale(self, new_scale, show_toast=True):
        if self._ui_scale_after_id is not None:
            try:
                self.after_cancel(self._ui_scale_after_id)
            except Exception:
                pass
            self._ui_scale_after_id = None
        self._ui_scale_pending = None
        self._ui_scale_pending_toast = False

        target = _normalize_ui_scale(new_scale)
        if abs(target - self.ui_scale) < 1e-3:
            self._refresh_scale_indicators()
            return
        self.ui_scale = target
        ctk.set_widget_scaling(self.ui_scale)
        self._apply_window_minsize()
        self._apply_paned_scaling()
        self._apply_all_sidebar_card_heights()
        if hasattr(self, "insights_frame"):
            self._last_insight_wrap = 0
            self._apply_insights_resize()
        self._refresh_scale_indicators()

        # Defer config write & chart re-rasterization so UI unlocks immediately
        self._dirty_tabs["analytics"] = True
        self._dirty_tabs["savings"] = True
        self._last_analytics_sig = None
        self._last_savings_chart_sig = None
        if self._ui_scale_post_after_id is not None:
            try:
                self.after_cancel(self._ui_scale_post_after_id)
            except Exception:
                pass
        self._ui_scale_post_after_id = self.after(120, self._finish_ui_scale_post)

        if show_toast:
            self._show_toast(
                self._t("toast_scale_changed", pct=int(round(self.ui_scale * 100))),
                kind="info",
                duration_ms=2200,
            )

    def step_ui_scale(self, delta):
        base = self._ui_scale_pending if self._ui_scale_pending is not None else self.ui_scale
        self.schedule_ui_scale(base + delta, delay_ms=55, show_toast=True)

    def reset_ui_scale(self):
        self.change_ui_scale(UI_SCALE_DEFAULT, show_toast=True)

    def _on_scale_shortcut(self, delta):
        self.step_ui_scale(delta)
        return "break"

    def _on_scale_reset_shortcut(self):
        self.reset_ui_scale()
        return "break"

    def _on_ctrl_mousewheel(self, event):
        delta = getattr(event, "delta", 0)
        if delta > 0:
            base = self._ui_scale_pending if self._ui_scale_pending is not None else self.ui_scale
            self.schedule_ui_scale(base + UI_SCALE_STEP, delay_ms=90, show_toast=True)
        elif delta < 0:
            base = self._ui_scale_pending if self._ui_scale_pending is not None else self.ui_scale
            self.schedule_ui_scale(base - UI_SCALE_STEP, delay_ms=90, show_toast=True)
        return "break"

    def _on_window_configure(self, event):
        """Keep top-level window resizing fluid by deferring heavy inner-pane relayout until drag pauses."""
        if event is None or event.widget is not self:
            return
        w, h = event.width, event.height
        if w < 100 or h < 100:
            return
        prev_w, prev_h = self._win_last_size
        if w == prev_w and h == prev_h:
            return

        now = time.perf_counter()
        dt = now - self._win_last_cfg_ts
        self._win_last_size = (w, h)
        self._win_last_cfg_ts = now

        if prev_w == 0 or prev_h == 0:
            return

        try:
            win_state = self.state()
        except Exception:
            win_state = "normal"

        if win_state != "normal":
            if self._win_resize_frozen:
                self._finish_window_resize(force=True)
            return

        jump = max(abs(w - prev_w), abs(h - prev_h))
        just_pinned = False
        if not self._win_resize_frozen and (jump < 140 or dt < 0.6) and hasattr(self, "main_paned"):
            try:
                if self.main_paned.winfo_ismapped():
                    mx = self.main_paned.winfo_x()
                    my = self.main_paned.winfo_y()
                    mw = self.main_paned.winfo_width()
                    mh = self.main_paned.winfo_height()
                    if mw > 100 and mh > 100:
                        self._win_resize_frozen = True
                        just_pinned = True
                        # Direct grid->place takeover keeps main_paned fixed during both shrink and grow drags
                        self.main_paned.place(x=mx, y=my, width=mw, height=mh)
            except Exception:
                self._win_resize_frozen = False

        if self._win_resize_frozen:
            self._win_resize_gen = getattr(self, "_win_resize_gen", 0) + 1
            gen = self._win_resize_gen
            delay_ms = 110 if just_pinned else 80
            if self._win_resize_after_id is not None:
                try:
                    self.after_cancel(self._win_resize_after_id)
                except Exception:
                    pass
                self._win_resize_after_id = None
            self._win_resize_after_id = self.after(
                1, lambda g=gen, d=delay_ms: self._arm_window_resize_settle(g, d)
            )

    def _arm_window_resize_settle(self, gen, delay_ms=80):
        if not self._win_resize_frozen or getattr(self, "_win_resize_gen", 0) != gen:
            return
        self._win_resize_after_id = self.after(
            delay_ms, lambda g=gen: self._finish_window_resize(expected_gen=g)
        )

    def _finish_window_resize(self, force=False, expected_gen=None):
        """Restore main_paned back into responsive grid layout for a single crisp atomic redraw after resize settles."""
        if not force and expected_gen is not None and getattr(self, "_win_resize_gen", 0) != expected_gen:
            return
        if self._win_resize_after_id is not None:
            try:
                self.after_cancel(self._win_resize_after_id)
            except Exception:
                pass
            self._win_resize_after_id = None
        if not self._win_resize_frozen:
            return
        self._win_resize_frozen = False
        try:
            if hasattr(self, "main_paned") and self.main_paned.winfo_exists():
                self.main_paned.grid(row=2, column=0, padx=14, pady=(6, 12), sticky="nsew")
        except Exception:
            pass

    # --- UI Construction (16:9 Multi-Column Widescreen Layout) ---
    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # Row 0: Compact Top Header Bar
        self._build_top_bar()

        # Row 1: View Mode Banner (hidden unless viewing an archived month)
        self._build_view_banner()

        # Row 2: Main Resizable Horizontal 2-Column Split (Left Vertical Dashboard Sidebar <-> Right Workspace Tabs)
        self.main_paned = self._create_paned(self, orient=tk.HORIZONTAL)
        self.main_paned.grid(row=2, column=0, padx=14, pady=(6, 12), sticky="nsew")

        # Left Sidebar Pane (Vertical Summary HUD — frees vertical height for 16:9!)
        sidebar_pane = ctk.CTkFrame(self.main_paned, fg_color=UI_THEME["bg"], corner_radius=0)
        sidebar_pane.grid_columnconfigure(0, weight=1)
        sidebar_pane.grid_rowconfigure(0, weight=1)

        sidebar_scroll = _tune_scrollable(ctk.CTkScrollableFrame(sidebar_pane, fg_color="transparent"))
        sidebar_scroll.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        sidebar_scroll.grid_columnconfigure(0, weight=1)

        self._build_sidebar_dashboard(sidebar_scroll)

        # Right Main Workspace Pane (Full-height Tabs)
        tabs_pane = ctk.CTkFrame(self.main_paned, fg_color=UI_THEME["bg"], corner_radius=0)
        tabs_pane.grid_columnconfigure(0, weight=1)
        tabs_pane.grid_rowconfigure(0, weight=1)

        self.tabview = ctk.CTkTabview(
            tabs_pane,
            command=self._on_tab_changed,
            fg_color=UI_THEME["surface_alt"],
            border_width=1,
            border_color=UI_THEME["border"],
            corner_radius=12,
            segmented_button_fg_color=UI_THEME["seg_bg"],
            segmented_button_selected_color=UI_THEME["primary"],
            segmented_button_selected_hover_color=UI_THEME["primary_hover"],
            segmented_button_unselected_color=UI_THEME["seg_unselected"],
            segmented_button_unselected_hover_color=UI_THEME["seg_unselected_hover"],
            text_color=UI_THEME["text"],
        )
        self.tabview.grid(row=0, column=0, sticky="nsew", padx=(4, 0))

        self._tab_names = {
            "trans": self._t("tab_trans"),
            "recurring": self._t("tab_recurring"),
            "impulse": self._t("tab_impulse"),
            "savings": self._t("tab_savings"),
            "analytics": self._t("tab_analytics"),
        }
        self.tab_trans = self.tabview.add(self._tab_names["trans"])
        self.tab_recurring = self.tabview.add(self._tab_names["recurring"])
        self.tab_impulse = self.tabview.add(self._tab_names["impulse"])
        self.tab_savings = self.tabview.add(self._tab_names["savings"])
        self.tab_analytics = self.tabview.add(self._tab_names["analytics"])
        _attach_segmented_contrast(self.tabview._segmented_button)

        self._build_transactions_tab()
        self._build_recurring_tab()
        self._build_impulse_tab()
        self._build_savings_tab()
        self._build_analytics_tab()

        self._add_scaled_pane(self.main_paned, sidebar_pane, minsize=240, width=282, stretch="never")
        self._add_scaled_pane(self.main_paned, tabs_pane, minsize=680, stretch="always")

        self._refresh_month_selector()
        self._apply_view_mode_ui_state()

    def _build_top_bar(self):
        top_bar = ctk.CTkFrame(self, **_card_kwargs(radius=12))
        top_bar.grid(row=0, column=0, padx=14, pady=(6, 4), sticky="ew")

        left_frame = ctk.CTkFrame(top_bar, fg_color="transparent")
        left_frame.pack(side="left", padx=(14, 6), pady=8)

        wide_light = _load_pil_image("logo_wide_light.png")
        wide_dark = _load_pil_image("logo_wide_dark.png") or _load_pil_image("logo_wide.png")
        if wide_light is None:
            wide_light = wide_dark
        if wide_dark is None:
            wide_dark = wide_light
        if wide_light is not None and wide_dark is not None:
            logo_h = 30
            logo_w = max(1, int(round(logo_h * (wide_dark.width / wide_dark.height))))
            self._brand_logo_image = ctk.CTkImage(
                light_image=wide_light,
                dark_image=wide_dark,
                size=(logo_w, logo_h),
            )
            self.brand_pill = ctk.CTkLabel(
                left_frame,
                text="",
                image=self._brand_logo_image,
                fg_color="transparent",
                height=logo_h,
            )
        else:
            self._brand_logo_image = None
            self.brand_pill = ctk.CTkLabel(
                left_frame,
                text=self._t("brand_pill"),
                font=self.fonts["15b"],
                fg_color=UI_THEME["primary"],
                text_color="#FFFFFF",
                corner_radius=8,
                height=30,
            )
        self.brand_pill.pack(side="left", padx=(0, 12))

        ctk.CTkLabel(left_frame, text="📅", font=self.fonts["13"], text_color=UI_THEME["muted"]).pack(
            side="left", padx=(0, 4)
        )
        self.month_menu = ctk.CTkOptionMenu(
            left_frame,
            values=[f"{self.format_period(self.current_month, compact=True)} {self._t('month_current_suffix')}"],
            width=196,
            font=self.fonts["12b"],
            command=self._on_month_selected,
            **_option_kwargs(30),
        )
        self.month_menu.pack(side="left", padx=(0, 6))

        self.salary_today_btn = ctk.CTkButton(
            left_frame,
            text=self._t("btn_salary_today"),
            width=108,
            height=30,
            corner_radius=8,
            fg_color=("#059669", "#10B981"),
            hover_color=("#047857", "#059669"),
            text_color="#FFFFFF",
            font=self.fonts["12b"],
            command=self.trigger_salary_today,
        )
        self.salary_today_btn.pack(side="left", padx=(0, 6))
        _ToolTip(self.salary_today_btn, lambda: self._t("tip_salary_today"))

        self.view_file_btn = ctk.CTkButton(
            left_frame,
            text=self._t("btn_view_file"),
            width=100,
            font=self.fonts["12"],
            command=self.open_archive_file_dialog,
            **_secondary_btn_kwargs(30),
        )
        self.view_file_btn.pack(side="left", padx=(0, 8))

        # Non-blocking inline toast pill (auto-hides after a few seconds)
        self.toast_label = ctk.CTkLabel(
            left_frame,
            text="",
            font=self.fonts["11b"],
            corner_radius=12,
            height=26,
        )
        self.toast_label.pack_forget()

        right_frame = ctk.CTkFrame(top_bar, fg_color="transparent")
        right_frame.pack(side="right", padx=(6, 14), pady=8)

        # Compact UI & text size quick-adjust pill (A- | 100% | A+)
        zoom_pill = ctk.CTkFrame(
            right_frame,
            fg_color=UI_THEME["surface_alt"],
            border_width=1,
            border_color=UI_THEME["border"],
            corner_radius=8,
            height=30,
        )
        zoom_pill.pack(side="left", padx=(0, 6))

        self.scale_down_btn = ctk.CTkButton(
            zoom_pill,
            text="A−",
            width=30,
            height=26,
            corner_radius=6,
            fg_color="transparent",
            hover_color=UI_THEME["ghost_hover"],
            text_color=UI_THEME["text"],
            font=self.fonts["11b"],
            command=lambda: self.step_ui_scale(-UI_SCALE_STEP),
        )
        self.scale_down_btn.pack(side="left", padx=(2, 0), pady=2)
        _ToolTip(self.scale_down_btn, lambda: self._t("tip_scale_down"))

        self.scale_pct_btn = ctk.CTkButton(
            zoom_pill,
            text=f"{int(round(self.ui_scale * 100))}%",
            width=44,
            height=26,
            corner_radius=6,
            fg_color="transparent",
            hover_color=UI_THEME["ghost_hover"],
            text_color=UI_THEME["muted"],
            font=self.fonts["11b"],
            command=self.reset_ui_scale,
        )
        self.scale_pct_btn.pack(side="left", padx=0, pady=2)
        _ToolTip(self.scale_pct_btn, lambda: self._t("tip_scale_reset"))

        self.scale_up_btn = ctk.CTkButton(
            zoom_pill,
            text="A+",
            width=30,
            height=26,
            corner_radius=6,
            fg_color="transparent",
            hover_color=UI_THEME["ghost_hover"],
            text_color=UI_THEME["text"],
            font=self.fonts["11b"],
            command=lambda: self.step_ui_scale(UI_SCALE_STEP),
        )
        self.scale_up_btn.pack(side="left", padx=(0, 2), pady=2)
        _ToolTip(self.scale_up_btn, lambda: self._t("tip_scale_up"))

        self.save_now_btn = ctk.CTkButton(
            right_frame,
            text=self._t("btn_save_now"),
            width=106,
            font=self.fonts["12b"],
            command=self.manual_save,
            **_secondary_btn_kwargs(30),
        )
        self.save_now_btn.pack(side="left", padx=(0, 6))
        _ToolTip(self.save_now_btn, lambda: self._t("tip_save_now"))

        self.export_csv_btn = ctk.CTkButton(
            right_frame,
            text=self._t("btn_export_csv"),
            width=122,
            font=self.fonts["12"],
            command=self.export_csv,
            **_secondary_btn_kwargs(30),
        )
        self.export_csv_btn.pack(side="left", padx=(0, 6))

        self.settings_btn = ctk.CTkButton(
            right_frame,
            text="⚙",
            width=36,
            font=self.fonts["16b"],
            command=self.open_settings_dialog,
            **_secondary_btn_kwargs(30),
        )
        self.settings_btn.pack(side="left")
        _ToolTip(self.settings_btn, lambda: self._t("tip_settings"))

    def _build_view_banner(self):
        self.view_banner = ctk.CTkFrame(
            self,
            fg_color=("#FEF3C7", "#451A03"),
            border_width=1,
            border_color=("#F59E0B", "#B45309"),
            corner_radius=10,
        )
        self.view_banner.grid(row=1, column=0, padx=14, pady=(2, 4), sticky="ew")
        self.view_banner.grid_columnconfigure(0, weight=1)

        self.view_banner_label = ctk.CTkLabel(
            self.view_banner,
            text=self._t("view_banner_short"),
            font=self.fonts["12b"],
            text_color=("#92400E", "#FEF3C7"),
            anchor="w",
        )
        self.view_banner_label.grid(row=0, column=0, padx=14, pady=7, sticky="ew")

        self.back_current_btn = ctk.CTkButton(
            self.view_banner,
            text=self._t("btn_back_current"),
            width=192,
            height=28,
            corner_radius=8,
            fg_color="#EA580C",
            hover_color="#C2410C",
            font=self.fonts["12b"],
            command=self.return_to_current_month,
        )
        self.back_current_btn.grid(row=0, column=1, padx=10, pady=5)

        self.view_banner.grid_remove()

    def _build_sidebar_dashboard(self, parent):
        """Vertical KPI sidebar optimized for 16:9 widescreen aspect ratio (cards can be reordered & resized)."""
        self._sidebar_cards = {}
        self._sidebar_card_move_btns = {}
        self._sidebar_card_subs = {}

        self.sidebar_month_label = ctk.CTkLabel(
            parent,
            text=self._t("sidebar_overview", month=self.format_period(self.current_month, compact=True)),
            font=self.fonts["14b"],
            text_color=UI_THEME["text"],
            anchor="w",
        )
        self.sidebar_month_label.grid(row=0, column=0, padx=6, pady=(2, 8), sticky="ew")

        self.kpi_title_salary, self.salary_card_val, self.salary_card_sub = self._create_sidebar_card(
            parent, "salary", self._t("kpi_salary_title"), "#10B981", self._t("kpi_salary_sub_default")
        )
        self.kpi_title_spent, self.spent_card_val, self.spent_card_sub = self._create_sidebar_card(
            parent, "spent", self._t("kpi_spent_title"), "#F43F5E", self._t("kpi_spent_sub_default")
        )
        self.kpi_title_balance, self.balance_card_val, self.balance_card_sub = self._create_sidebar_card(
            parent, "balance", self._t("kpi_balance_title"), "#6366F1", self._t("kpi_balance_sub_default")
        )
        self.kpi_title_savings, self.savings_card_val, self.savings_card_sub = self._create_sidebar_card(
            parent, "savings", self._t("kpi_savings_title"), "#14B8A6", self._t("kpi_savings_sub_default")
        )
        self.savings_card_val.configure(cursor="hand2")
        self.savings_card_val.bind("<Button-1>", lambda _e: self._open_savings_tab())
        self.kpi_title_daily, self.daily_card_val, self.daily_card_sub = self._create_sidebar_card(
            parent, "daily", self._t("kpi_daily_title"), "#0EA5E9", self._t("kpi_daily_sub_default")
        )

        # Compact Budget Burn Card inside Sidebar
        bar_frame = ctk.CTkFrame(parent, **_card_kwargs(radius=12))
        bar_frame.grid_columnconfigure(0, weight=1)
        bar_frame.grid_rowconfigure(2, weight=1)

        bar_hdr = ctk.CTkFrame(bar_frame, fg_color="transparent")
        bar_hdr.grid(row=0, column=0, padx=(12, 6), pady=(8, 4), sticky="ew")

        self.kpi_title_burn = ctk.CTkLabel(
            bar_hdr,
            text=self._t("kpi_burn_title"),
            font=self.fonts["10b"],
            text_color=UI_THEME["muted"],
            cursor="fleur",
        )
        self.kpi_title_burn.pack(side="left")

        up_btn, down_btn = self._make_card_move_buttons(bar_hdr, "burn")
        self._sidebar_cards["burn"] = bar_frame
        self._sidebar_card_move_btns["burn"] = (up_btn, down_btn)

        self.burn_pct_badge = ctk.CTkLabel(
            bar_hdr,
            text="0%",
            font=self.fonts["11b"],
            text_color=UI_THEME["muted"],
        )
        self.burn_pct_badge.pack(side="right", padx=(4, 4))

        self.burn_bar = ctk.CTkProgressBar(
            bar_frame,
            height=11,
            corner_radius=6,
            fg_color=UI_THEME["progress_track"],
            progress_color=UI_THEME["success"],
        )
        self.burn_bar.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="ew")
        self.burn_bar.set(0.0)

        self.burn_text_label = ctk.CTkLabel(
            bar_frame,
            text=self._t("kpi_burn_default"),
            font=self.fonts["11"],
            text_color=UI_THEME["muted"],
            anchor="w",
            justify="left",
            wraplength=226,
        )
        self.burn_text_label.grid(row=2, column=0, padx=12, pady=(0, 12), sticky="new")
        self._sidebar_card_subs["burn"] = self.burn_text_label
        self._bind_sidebar_card_drag("burn", bar_frame, bar_hdr, self.kpi_title_burn, self.burn_pct_badge)
        self._attach_sidebar_card_resize_handle(bar_frame, "burn")

        self.kpi_title_want, self.want_card_val, self.want_card_sub = self._create_sidebar_card(
            parent, "want", self._t("kpi_want_title"), "#F59E0B", self._t("kpi_want_sub_default")
        )
        self.kpi_title_resisted, self.resisted_card_val, self.resisted_card_sub = self._create_sidebar_card(
            parent, "resisted", self._t("kpi_resisted_title"), "#8B5CF6", self._t("kpi_resisted_sub_default")
        )

        self._apply_sidebar_card_order()
        self._apply_all_sidebar_card_heights()

    def _make_card_move_buttons(self, header_parent, card_key):
        down_btn = ctk.CTkButton(
            header_parent,
            text="▼",
            width=20,
            height=18,
            corner_radius=4,
            font=self.fonts["10b"],
            fg_color="transparent",
            hover_color=UI_THEME["ghost_hover"],
            text_color=UI_THEME["muted"],
            text_color_disabled=UI_THEME["border_strong"],
            command=lambda k=card_key: self.move_sidebar_card(k, 1),
        )
        down_btn.pack(side="right", padx=(1, 0))
        _ToolTip(down_btn, lambda: self._t("tip_move_card_down"))

        up_btn = ctk.CTkButton(
            header_parent,
            text="▲",
            width=20,
            height=18,
            corner_radius=4,
            font=self.fonts["10b"],
            fg_color="transparent",
            hover_color=UI_THEME["ghost_hover"],
            text_color=UI_THEME["muted"],
            text_color_disabled=UI_THEME["border_strong"],
            command=lambda k=card_key: self.move_sidebar_card(k, -1),
        )
        up_btn.pack(side="right", padx=(2, 0))
        _ToolTip(up_btn, lambda: self._t("tip_move_card_up"))
        return up_btn, down_btn

    def _bind_sidebar_card_drag(self, card_key, *widgets):
        for w in widgets:
            w.bind("<ButtonPress-1>", lambda e, k=card_key: self._on_card_drag_start(k, e), add="+")
            w.bind("<B1-Motion>", lambda e, k=card_key: self._on_card_drag_motion(k, e), add="+")
            w.bind("<ButtonRelease-1>", lambda e, k=card_key: self._on_card_drag_end(k, e), add="+")

    def _on_card_drag_start(self, card_key, event):
        self._drag_card_key = card_key
        self._drag_start_y = event.y_root
        self._drag_moved = False

    def _on_card_drag_motion(self, card_key, event):
        if self._drag_card_key != card_key or card_key not in self.sidebar_card_order:
            return
        if not self._drag_moved:
            if abs(event.y_root - self._drag_start_y) < 10:
                return
            self._drag_moved = True
            card = self._sidebar_cards.get(card_key)
            if card is not None:
                card.configure(border_width=2, border_color=UI_THEME["primary"])

        idx = self.sidebar_card_order.index(card_key)
        if idx > 0:
            prev_card = self._sidebar_cards.get(self.sidebar_card_order[idx - 1])
            if prev_card is not None:
                prev_mid = prev_card.winfo_rooty() + prev_card.winfo_height() // 2
                if event.y_root < prev_mid:
                    self.sidebar_card_order[idx], self.sidebar_card_order[idx - 1] = (
                        self.sidebar_card_order[idx - 1],
                        self.sidebar_card_order[idx],
                    )
                    self._apply_sidebar_card_order()
                    return
        if idx < len(self.sidebar_card_order) - 1:
            next_card = self._sidebar_cards.get(self.sidebar_card_order[idx + 1])
            if next_card is not None:
                next_mid = next_card.winfo_rooty() + next_card.winfo_height() // 2
                if event.y_root > next_mid:
                    self.sidebar_card_order[idx], self.sidebar_card_order[idx + 1] = (
                        self.sidebar_card_order[idx + 1],
                        self.sidebar_card_order[idx],
                    )
                    self._apply_sidebar_card_order()

    def _on_card_drag_end(self, card_key, _event):
        if self._drag_card_key != card_key:
            return
        was_moved = self._drag_moved
        self._drag_card_key = None
        self._drag_moved = False
        card = self._sidebar_cards.get(card_key)
        if card is not None:
            card.configure(border_width=1, border_color=UI_THEME["border"])
        if was_moved:
            self.save_config()

    def _apply_sidebar_card_order(self):
        self.sidebar_card_order = _normalize_sidebar_card_order(self.sidebar_card_order)
        last_idx = len(self.sidebar_card_order) - 1
        for idx, key in enumerate(self.sidebar_card_order):
            card = self._sidebar_cards.get(key)
            if card is not None:
                card.grid(row=idx + 1, column=0, padx=2, pady=5, sticky="ew")
            btns = self._sidebar_card_move_btns.get(key)
            if btns is not None:
                up_btn, down_btn = btns
                up_btn.configure(state="disabled" if idx == 0 else "normal")
                down_btn.configure(state="disabled" if idx == last_idx else "normal")

    def move_sidebar_card(self, card_key, delta):
        """Move a sidebar KPI card up (delta=-1) or down (delta=+1) and persist the order."""
        if card_key not in self.sidebar_card_order:
            return False
        idx = self.sidebar_card_order.index(card_key)
        new_idx = idx + delta
        if not (0 <= new_idx < len(self.sidebar_card_order)):
            return False
        self.sidebar_card_order[idx], self.sidebar_card_order[new_idx] = (
            self.sidebar_card_order[new_idx],
            self.sidebar_card_order[idx],
        )
        self._apply_sidebar_card_order()
        self.save_config()
        return True

    def _attach_sidebar_card_resize_handle(self, card, card_key):
        grip = ctk.CTkFrame(card, fg_color="transparent", height=9, corner_radius=0, cursor="sb_v_double_arrow")
        grip.place(relx=0.5, rely=1.0, y=-1, anchor="s", relwidth=0.90)

        grip_bar = ctk.CTkFrame(
            grip,
            width=36,
            height=3,
            corner_radius=2,
            fg_color=UI_THEME["border"],
            cursor="sb_v_double_arrow",
        )
        grip_bar.place(relx=0.5, rely=0.5, anchor="center")
        grip.lift()

        def _on_enter(_e):
            grip_bar.configure(fg_color=UI_THEME["primary"])

        def _on_leave(_e):
            if self._resize_card_key != card_key:
                grip_bar.configure(fg_color=UI_THEME["border"])

        for w in (grip, grip_bar):
            w.bind("<Enter>", _on_enter, add="+")
            w.bind("<Leave>", _on_leave, add="+")
            w.bind(
                "<ButtonPress-1>",
                lambda e, k=card_key, gb=grip_bar: self._on_card_resize_start(k, gb, e),
                add="+",
            )
            w.bind(
                "<B1-Motion>",
                lambda e, k=card_key: self._on_card_resize_motion(k, e),
                add="+",
            )
            w.bind(
                "<ButtonRelease-1>",
                lambda e, k=card_key, gb=grip_bar: self._on_card_resize_end(k, gb, e),
                add="+",
            )
            w.bind(
                "<Double-Button-1>",
                lambda _e, k=card_key: self._on_card_resize_reset(k),
                add="+",
            )
            _ToolTip(w, lambda: self._t("tip_resize_card"))

    def _on_card_resize_start(self, card_key, grip_bar, event):
        card = self._sidebar_cards.get(card_key)
        if card is None:
            return "break"
        if self._resize_after_id is not None:
            try:
                self.after_cancel(self._resize_after_id)
            except Exception:
                pass
            self._resize_after_id = None
        scaling = card._get_widget_scaling() if hasattr(card, "_get_widget_scaling") else 1.0
        cur_h = self.sidebar_card_heights.get(card_key)
        if cur_h is None:
            cur_h = max(MIN_SIDEBAR_CARD_HEIGHT, int(round(card.winfo_height() / max(0.5, scaling))))
        self._resize_card_key = card_key
        self._resize_start_y = event.y_root
        self._resize_start_h = cur_h
        self._resize_changed = False
        self._resize_pending_h = None
        grip_bar.configure(fg_color=UI_THEME["primary"])
        card.configure(border_width=2, border_color=UI_THEME["primary"])
        return "break"

    def _on_card_resize_motion(self, card_key, event):
        if self._resize_card_key != card_key:
            return "break"
        card = self._sidebar_cards.get(card_key)
        if card is None:
            return "break"
        scaling = card._get_widget_scaling() if hasattr(card, "_get_widget_scaling") else 1.0
        delta = (event.y_root - self._resize_start_y) / max(0.5, scaling)
        new_h = max(MIN_SIDEBAR_CARD_HEIGHT, min(MAX_SIDEBAR_CARD_HEIGHT, int(round(self._resize_start_h + delta))))
        if self.sidebar_card_heights.get(card_key) != new_h or self._resize_pending_h != new_h:
            self._resize_changed = True
            self._resize_pending_h = new_h
            if self._resize_after_id is None:
                self._resize_after_id = self.after(33, self._flush_card_resize)
        return "break"

    def _flush_card_resize(self):
        self._resize_after_id = None
        card_key = self._resize_card_key
        pending_h = self._resize_pending_h
        self._resize_pending_h = None
        if card_key is not None and pending_h is not None:
            if self.sidebar_card_heights.get(card_key) != pending_h:
                self.set_sidebar_card_height(card_key, pending_h, save=False)

    def _on_card_resize_end(self, card_key, grip_bar, _event):
        if self._resize_card_key != card_key:
            return "break"
        if self._resize_after_id is not None:
            try:
                self.after_cancel(self._resize_after_id)
            except Exception:
                pass
            self._resize_after_id = None
        pending_h = self._resize_pending_h
        self._resize_pending_h = None
        if pending_h is not None and self.sidebar_card_heights.get(card_key) != pending_h:
            self.set_sidebar_card_height(card_key, pending_h, save=False)
        changed = self._resize_changed
        self._resize_card_key = None
        self._resize_changed = False
        grip_bar.configure(fg_color=UI_THEME["border"])
        card = self._sidebar_cards.get(card_key)
        if card is not None:
            card.configure(border_width=1, border_color=UI_THEME["border"])
        if changed:
            self.save_config()
        return "break"

    def _on_card_resize_reset(self, card_key):
        if self._resize_after_id is not None:
            try:
                self.after_cancel(self._resize_after_id)
            except Exception:
                pass
            self._resize_after_id = None
        self._resize_pending_h = None
        self._resize_card_key = None
        self._resize_changed = False
        self.reset_sidebar_card_height(card_key)
        return "break"

    def _apply_sidebar_card_height(self, card_key):
        card = self._sidebar_cards.get(card_key)
        if card is None:
            return
        sub = self._sidebar_card_subs.get(card_key)
        custom_h = self.sidebar_card_heights.get(card_key)
        if custom_h is not None:
            clamped = max(MIN_SIDEBAR_CARD_HEIGHT, min(MAX_SIDEBAR_CARD_HEIGHT, int(custom_h)))
            self.sidebar_card_heights[card_key] = clamped
            if self._sidebar_card_propagating.get(card_key, True):
                card.grid_propagate(False)
                self._sidebar_card_propagating[card_key] = False
            card.configure(height=clamped)
            if sub is not None:
                want_hidden = clamped < COMPACT_SIDEBAR_CARD_THRESHOLD
                if self._sidebar_card_sub_hidden.get(card_key, False) != want_hidden:
                    if want_hidden:
                        sub.grid_remove()
                    else:
                        sub.grid()
                    self._sidebar_card_sub_hidden[card_key] = want_hidden
        else:
            if not self._sidebar_card_propagating.get(card_key, True):
                card.grid_propagate(True)
                self._sidebar_card_propagating[card_key] = True
            if sub is not None and self._sidebar_card_sub_hidden.get(card_key, False):
                sub.grid()
                self._sidebar_card_sub_hidden[card_key] = False

    def _apply_all_sidebar_card_heights(self):
        for key in DEFAULT_SIDEBAR_CARD_ORDER:
            self._apply_sidebar_card_height(key)

    def set_sidebar_card_height(self, card_key, height, save=True):
        """Set a custom vertical height (clamped) for a sidebar card and optionally persist it."""
        if card_key not in self._sidebar_cards:
            return False
        clamped = max(MIN_SIDEBAR_CARD_HEIGHT, min(MAX_SIDEBAR_CARD_HEIGHT, int(round(height))))
        self.sidebar_card_heights[card_key] = clamped
        self._apply_sidebar_card_height(card_key)
        if save:
            self.save_config()
        return True

    def reset_sidebar_card_height(self, card_key):
        """Reset a sidebar card back to its default automatic height and persist config."""
        if card_key in self.sidebar_card_heights:
            del self.sidebar_card_heights[card_key]
            self._apply_sidebar_card_height(card_key)
            self.save_config()
            return True
        self._apply_sidebar_card_height(card_key)
        return False

    def _create_sidebar_card(self, parent, card_key, title, accent_color, subtitle):
        card = ctk.CTkFrame(parent, **_card_kwargs(radius=12))
        card.grid_columnconfigure(1, weight=1)
        card.grid_rowconfigure(2, weight=1)

        # Crisp vertical left accent bar
        stripe = ctk.CTkFrame(card, width=4, fg_color=accent_color, corner_radius=3)
        stripe.grid(row=0, column=0, rowspan=3, padx=(8, 0), pady=(9, 12), sticky="ns")

        hdr = ctk.CTkFrame(card, fg_color="transparent")
        hdr.grid(row=0, column=1, padx=(10, 6), pady=(7, 0), sticky="ew")

        title_label = ctk.CTkLabel(
            hdr,
            text=title,
            font=self.fonts["10b"],
            text_color=UI_THEME["muted"],
            anchor="w",
            cursor="fleur",
        )
        title_label.pack(side="left", fill="x", expand=True)

        up_btn, down_btn = self._make_card_move_buttons(hdr, card_key)

        val_label = ctk.CTkLabel(
            card,
            text=f"{self.currency}0.00",
            font=self.fonts["20b"],
            text_color=accent_color,
            anchor="w",
        )
        val_label.grid(row=1, column=1, padx=(10, 10), pady=(1, 1), sticky="ew")
        sub_label = ctk.CTkLabel(
            card,
            text=subtitle,
            font=self.fonts["11"],
            text_color=UI_THEME["muted"],
            anchor="w",
            justify="left",
            wraplength=216,
        )
        sub_label.grid(row=2, column=1, padx=(10, 10), pady=(0, 12), sticky="new")

        self._sidebar_cards[card_key] = card
        self._sidebar_card_move_btns[card_key] = (up_btn, down_btn)
        self._sidebar_card_subs[card_key] = sub_label
        self._bind_sidebar_card_drag(card_key, card, hdr, title_label, val_label, sub_label)
        self._attach_sidebar_card_resize_handle(card, card_key)
        return title_label, val_label, sub_label

    # --- Tab 1: Transactions (16:9 Two-Column Layout with Resizable Handles) ---
    def _build_transactions_tab(self):
        self.tab_trans.grid_columnconfigure(0, weight=1)
        self.tab_trans.grid_rowconfigure(0, weight=1)

        # Horizontal Split: Left Column (Form + Presets) <-> Right Column (Filter + Tall List)
        self.trans_h_paned = self._create_paned(self.tab_trans, orient=tk.HORIZONTAL)
        self.trans_h_paned.grid(row=0, column=0, padx=6, pady=6, sticky="nsew")

        # Left Column: Vertical Split between Entry Form (top) & Quick Presets (bottom)
        self.trans_left_v_paned = self._create_paned(self.trans_h_paned, orient=tk.VERTICAL)

        # Top-Left: Vertical Entry Form (wrapped so it scrolls cleanly if shrunk)
        form_outer = ctk.CTkFrame(self.trans_left_v_paned, **_card_kwargs(radius=12))
        form_outer.grid_columnconfigure(0, weight=1)
        form_outer.grid_rowconfigure(0, weight=1)

        form_frame = _tune_scrollable(ctk.CTkScrollableFrame(form_outer, fg_color="transparent"))
        form_frame.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
        form_frame.grid_columnconfigure((0, 1), weight=1)

        self.form_header = ctk.CTkLabel(
            form_frame,
            text=self._t("form_add_entry"),
            font=self.fonts["14b"],
            text_color=UI_THEME["text"],
            anchor="w",
        )
        self.form_header.grid(row=0, column=0, columnspan=2, padx=6, pady=(4, 8), sticky="ew")

        self.desc_entry = ctk.CTkEntry(
            form_frame,
            placeholder_text=self._t("ph_desc"),
            font=self.fonts["12"],
            **_entry_kwargs(32),
        )
        self.desc_entry.grid(row=1, column=0, columnspan=2, padx=6, pady=(0, 7), sticky="ew")

        self.price_entry = ctk.CTkEntry(
            form_frame,
            placeholder_text=self._t("ph_price", cur=self.currency),
            font=self.fonts["12"],
            **_entry_kwargs(32),
        )
        self.price_entry.grid(row=2, column=0, padx=(6, 4), pady=(0, 7), sticky="ew")
        self.price_entry.bind("<Return>", lambda _e: self.add_or_update_entry())

        self.date_entry = DatePickerField(
            form_frame,
            lang_getter=lambda: self.language,
            fonts=self.fonts,
            placeholder_text=self._t("ph_date"),
            initial_date=date.today().isoformat(),
            height=32,
            font=self.fonts["12"],
            popup_title_getter=lambda: self._t("csv_date"),
        )
        self.date_entry.grid(row=2, column=1, padx=(4, 6), pady=(0, 7), sticky="ew")

        self.category_menu = ctk.CTkOptionMenu(
            form_frame,
            values=[tr_category(self.language, c) for c in CATEGORIES],
            font=self.fonts["12"],
            **_option_kwargs(30),
        )
        self.category_menu.set(tr_category(self.language, "Food"))
        self.category_menu.grid(row=3, column=0, padx=(6, 4), pady=(0, 7), sticky="ew")

        self.type_menu = ctk.CTkOptionMenu(
            form_frame,
            values=[tr_type(self.language, t) for t in EXPENSE_TYPES],
            font=self.fonts["12"],
            **_option_kwargs(30),
        )
        self.type_menu.set(tr_type(self.language, "Everyday Expense"))
        self.type_menu.grid(row=3, column=1, padx=(4, 6), pady=(0, 7), sticky="ew")

        self.trans_nec_lbl = ctk.CTkLabel(
            form_frame, text=self._t("lbl_necessity"), font=self.fonts["11b"], text_color=UI_THEME["muted"]
        )
        self.trans_nec_lbl.grid(row=4, column=0, padx=(8, 4), pady=(0, 7), sticky="w")
        self.necessity_menu = ctk.CTkOptionMenu(
            form_frame,
            values=[tr_necessity(self.language, n) for n in NECESSITY_LEVELS],
            font=self.fonts["12"],
            **_option_kwargs(30),
        )
        self.necessity_menu.set(tr_necessity(self.language, "Essential"))
        self.necessity_menu.grid(row=4, column=1, padx=(4, 6), pady=(0, 7), sticky="ew")

        self.comment_entry = ctk.CTkEntry(
            form_frame,
            placeholder_text=self._t("ph_comment"),
            font=self.fonts["12"],
            **_entry_kwargs(32),
        )
        self.comment_entry.grid(row=5, column=0, columnspan=2, padx=6, pady=(0, 10), sticky="ew")
        self.comment_entry.bind("<Return>", lambda _e: self.add_or_update_entry())

        # Primary + Secondary Action Buttons
        btn_stack = ctk.CTkFrame(form_frame, fg_color="transparent")
        btn_stack.grid(row=6, column=0, columnspan=2, padx=6, pady=(0, 4), sticky="ew")

        self.submit_btn = ctk.CTkButton(
            btn_stack,
            text=self._t("btn_add_entry"),
            command=self.add_or_update_entry,
            height=36,
            corner_radius=9,
            fg_color=UI_THEME["primary"],
            hover_color=UI_THEME["primary_hover"],
            font=self.fonts["13b"],
        )
        self.submit_btn.pack(fill="x", pady=(0, 6))

        sub_btns = ctk.CTkFrame(btn_stack, fg_color="transparent")
        sub_btns.pack(fill="x", pady=(0, 4))
        sub_btns.grid_columnconfigure((0, 1), weight=1)

        self.send_wishlist_btn = ctk.CTkButton(
            sub_btns,
            text=self._t("btn_wait_48h"),
            command=self.send_form_to_wishlist,
            height=30,
            corner_radius=8,
            fg_color=UI_THEME["teal"],
            hover_color=UI_THEME["teal_hover"],
            font=self.fonts["12b"],
        )
        self.send_wishlist_btn.grid(row=0, column=0, padx=(0, 4), sticky="ew")

        self.save_preset_btn = ctk.CTkButton(
            sub_btns,
            text=self._t("btn_save_preset"),
            command=self.save_current_form_as_preset,
            font=self.fonts["12"],
            **_secondary_btn_kwargs(30),
        )
        self.save_preset_btn.grid(row=0, column=1, padx=(4, 0), sticky="ew")

        self.cancel_btn = ctk.CTkButton(
            btn_stack,
            text=self._t("btn_cancel_edit"),
            command=self.cancel_edit,
            font=self.fonts["12"],
            **_secondary_btn_kwargs(30),
        )
        self.cancel_btn.pack_forget()

        # Bottom-Left: Quick Presets (2-Column Grid)
        presets_box = ctk.CTkFrame(self.trans_left_v_paned, **_card_kwargs(radius=12))
        presets_box.grid_columnconfigure(0, weight=1)
        presets_box.grid_rowconfigure(1, weight=1)

        presets_header = ctk.CTkFrame(presets_box, fg_color="transparent")
        presets_header.grid(row=0, column=0, padx=10, pady=(8, 4), sticky="ew")

        self.presets_hdr_lbl = ctk.CTkLabel(
            presets_header,
            text=self._t("hdr_quick_presets"),
            font=self.fonts["13b"],
            text_color=UI_THEME["text"],
        )
        self.presets_hdr_lbl.pack(side="left")

        self.manage_presets_btn = ctk.CTkButton(
            presets_header,
            text=self._t("btn_manage"),
            width=104,
            font=self.fonts["11b"],
            command=self.open_preset_manager,
            **_secondary_btn_kwargs(26),
        )
        self.manage_presets_btn.pack(side="right")

        self.presets_scroll = _tune_scrollable(ctk.CTkScrollableFrame(presets_box, fg_color="transparent"))
        self.presets_scroll.grid(row=1, column=0, padx=6, pady=(0, 6), sticky="nsew")
        self.presets_scroll.grid_columnconfigure(0, weight=1)
        self.render_presets_bar()

        self._add_scaled_pane(self.trans_left_v_paned, form_outer, minsize=230, height=345, stretch="always")
        self._add_scaled_pane(self.trans_left_v_paned, presets_box, minsize=120, height=215, stretch="always")

        # Right Column: Filter Card + Quick Extra Income Bar + Full-Height Transactions List
        list_pane = ctk.CTkFrame(self.trans_h_paned, fg_color=UI_THEME["surface_alt"], corner_radius=0)
        list_pane.grid_columnconfigure(0, weight=1)
        list_pane.grid_rowconfigure(2, weight=1)

        filter_card = ctk.CTkFrame(list_pane, **_card_kwargs(radius=12))
        filter_card.grid(row=0, column=0, padx=(4, 2), pady=(0, 6), sticky="ew")
        filter_card.grid_columnconfigure(0, weight=1)

        filter_row1 = ctk.CTkFrame(filter_card, fg_color="transparent")
        filter_row1.grid(row=0, column=0, padx=10, pady=(9, 6), sticky="ew")

        self.search_entry = ctk.CTkEntry(
            filter_row1,
            placeholder_text=self._t("ph_search"),
            width=210,
            font=self.fonts["12"],
            **_entry_kwargs(30),
        )
        self.search_entry.pack(side="left", padx=(0, 8), fill="x", expand=True)
        self.search_entry.bind("<KeyRelease>", self._on_search_key_release)

        self.filter_seg = ctk.CTkSegmentedButton(
            filter_row1,
            values=[tr_type(self.language, v) for v in ("All", "Monthly Bill", "Everyday Expense")],
            command=self._on_type_filter_changed,
            font=self.fonts["11b"],
            height=30,
            corner_radius=8,
            fg_color=UI_THEME["seg_bg"],
            selected_color=UI_THEME["primary"],
            selected_hover_color=UI_THEME["primary_hover"],
            unselected_color=UI_THEME["seg_unselected"],
            unselected_hover_color=UI_THEME["seg_unselected_hover"],
            text_color=UI_THEME["text"],
        )
        self.filter_seg.set(tr_type(self.language, "All"))
        _attach_segmented_contrast(self.filter_seg)
        self.filter_seg.pack(side="left", padx=(0, 8))

        self.count_label = ctk.CTkLabel(
            filter_row1,
            text="",
            font=self.fonts["11b"],
            fg_color=UI_THEME["surface_alt"],
            text_color=UI_THEME["muted"],
            corner_radius=8,
            height=26,
            padx=8,
        )
        self.count_label.pack(side="right")

        filter_row2 = ctk.CTkFrame(filter_card, fg_color="transparent")
        filter_row2.grid(row=1, column=0, padx=10, pady=(0, 9), sticky="ew")

        self.nec_filter_menu = ctk.CTkOptionMenu(
            filter_row2,
            values=[tr_necessity(self.language, v) for v in ("All Needs/Wants", "Essential", "Unnecessary")],
            command=self._on_nec_filter_changed,
            width=158,
            font=self.fonts["11"],
            **_option_kwargs(27),
        )
        self.nec_filter_menu.set(tr_necessity(self.language, "All Needs/Wants"))
        self.nec_filter_menu.pack(side="left", padx=(0, 6))

        self.cat_filter_menu = ctk.CTkOptionMenu(
            filter_row2,
            values=[self._t("all_categories")] + [tr_category(self.language, c) for c in CATEGORIES],
            command=self._on_cat_filter_changed,
            width=142,
            font=self.fonts["11"],
            **_option_kwargs(27),
        )
        self.cat_filter_menu.set(self._t("all_categories"))
        self.cat_filter_menu.pack(side="left", padx=(0, 6))

        self.sort_menu = ctk.CTkOptionMenu(
            filter_row2,
            values=[
                tr_sort(self.language, s)
                for s in ("Newest Date", "Oldest Date", "Highest Price", "Lowest Price")
            ],
            command=self._on_sort_changed,
            width=150,
            font=self.fonts["11"],
            **_option_kwargs(27),
        )
        self.sort_menu.set(tr_sort(self.language, "Newest Date"))
        self.sort_menu.pack(side="left", padx=(0, 6))

        self.reset_filters_btn = ctk.CTkButton(
            filter_row2,
            text=self._t("btn_reset_filters"),
            width=82,
            font=self.fonts["11b"],
            command=self._reset_filters,
            **_secondary_btn_kwargs(27),
        )
        self.reset_filters_btn.pack_forget()

        self.rec_legend_lbl = ctk.CTkLabel(
            filter_row2,
            text=self._t("badge_rec_legend"),
            font=self.fonts["11b"],
            fg_color=UI_THEME["badge_rec_bg"],
            text_color=UI_THEME["badge_rec_fg"],
            corner_radius=8,
            height=24,
        )
        self.rec_legend_lbl.pack(side="right", padx=2)

        # Row 1: Quick Add Extra / Side Income Bar (adds to period income, stored separately)
        self.extra_inc_bar = ctk.CTkFrame(
            list_pane,
            fg_color=UI_THEME["surface"],
            corner_radius=12,
            border_width=1,
            border_color=UI_THEME["rec_paid_border"],
        )
        self.extra_inc_bar.grid(row=1, column=0, padx=(4, 2), pady=(0, 6), sticky="ew")
        self.extra_inc_bar.grid_columnconfigure(3, weight=1)

        self.extra_inc_bar_lbl = ctk.CTkLabel(
            self.extra_inc_bar,
            text=self._t("extra_inc_bar_title"),
            font=self.fonts["12b"],
            text_color=UI_THEME["success"],
        )
        self.extra_inc_bar_lbl.grid(row=0, column=0, padx=(10, 6), pady=7, sticky="w")

        self.extra_inc_amt_entry = ctk.CTkEntry(
            self.extra_inc_bar,
            placeholder_text=self._t("extra_inc_ph_amount", cur=self.currency),
            width=102,
            font=self.fonts["12"],
            **_entry_kwargs(30),
        )
        self.extra_inc_amt_entry.grid(row=0, column=1, padx=(0, 6), pady=7, sticky="w")
        self.extra_inc_amt_entry.bind("<Return>", lambda _e: self.add_or_update_extra_income())

        self.extra_inc_tag_menu = ctk.CTkOptionMenu(
            self.extra_inc_bar,
            values=[tr_income_tag(self.language, t) for t in INCOME_TAGS],
            width=142,
            font=self.fonts["11b"],
            **_option_kwargs(30),
        )
        self.extra_inc_tag_menu.set(tr_income_tag(self.language, "Side Income"))
        self.extra_inc_tag_menu.grid(row=0, column=2, padx=(0, 6), pady=7, sticky="w")

        self.extra_inc_comment_entry = ctk.CTkEntry(
            self.extra_inc_bar,
            placeholder_text=self._t("extra_inc_ph_comment"),
            font=self.fonts["12"],
            **_entry_kwargs(30),
        )
        self.extra_inc_comment_entry.grid(row=0, column=3, padx=(0, 6), pady=7, sticky="ew")
        self.extra_inc_comment_entry.bind("<Return>", lambda _e: self.add_or_update_extra_income())

        self.extra_inc_add_btn = ctk.CTkButton(
            self.extra_inc_bar,
            text=self._t("extra_inc_btn_add"),
            width=96,
            height=30,
            corner_radius=8,
            fg_color=UI_THEME["success"],
            hover_color=UI_THEME["success_hover"],
            text_color="#FFFFFF",
            font=self.fonts["12b"],
            command=self.add_or_update_extra_income,
        )
        self.extra_inc_add_btn.grid(row=0, column=4, padx=(0, 8), pady=7, sticky="e")

        self.extra_inc_cancel_btn = ctk.CTkButton(
            self.extra_inc_bar,
            text="✕",
            width=28,
            font=self.fonts["11b"],
            command=self.cancel_extra_income_edit,
            **_secondary_btn_kwargs(30),
        )
        self.extra_inc_cancel_btn.grid(row=0, column=5, padx=(0, 8), pady=7, sticky="e")
        self.extra_inc_cancel_btn.grid_remove()

        self.scroll_frame = _tune_scrollable(ctk.CTkScrollableFrame(list_pane, fg_color="transparent"))
        self.scroll_frame.grid(row=2, column=0, padx=(2, 0), sticky="nsew")
        self.scroll_frame.grid_columnconfigure(0, weight=1)

        self._add_scaled_pane(self.trans_h_paned, self.trans_left_v_paned, minsize=290, width=344, stretch="never")
        self._add_scaled_pane(self.trans_h_paned, list_pane, minsize=400, stretch="always")

    def render_presets_bar(self):
        self._preset_buttons.clear()
        for w in self.presets_scroll.winfo_children():
            w.destroy()

        if not self.presets:
            ctk.CTkLabel(
                self.presets_scroll,
                text=self._t("empty_presets_bar"),
                text_color=UI_THEME["muted"],
                font=self.fonts["11"],
            ).grid(row=0, column=0, pady=14)
            return

        btn_state = "disabled" if self.view_mode else "normal"
        f11b = self.fonts["11b"]
        for idx, preset in enumerate(self.presets):
            is_want = preset.get("necessity", "Unnecessary") == "Unnecessary"
            fg = UI_THEME["chip_want_bg"] if is_want else UI_THEME["chip_need_bg"]
            hover = UI_THEME["chip_want_hover"] if is_want else UI_THEME["chip_need_hover"]
            txt = UI_THEME["chip_want_fg"] if is_want else UI_THEME["chip_need_fg"]
            bdr = UI_THEME["chip_want_border"] if is_want else UI_THEME["chip_need_border"]
            price_val = float(preset.get("price", 0.0))
            label_text = preset.get("label", preset.get("description", "Preset"))
            btn_text = f" {label_text}  ({self.currency}{price_val:g})" if price_val > 0 else f" {label_text}"

            btn = ctk.CTkButton(
                self.presets_scroll,
                text=btn_text,
                anchor="w",
                height=30,
                corner_radius=8,
                font=f11b,
                fg_color=fg,
                hover_color=hover,
                text_color=txt,
                border_width=1,
                border_color=bdr,
                state=btn_state,
                command=lambda p=preset: self.apply_preset_to_form(p),
            )
            btn.grid(row=idx, column=0, padx=3, pady=3, sticky="ew")
            tip_parts = [preset.get("description", label_text)]
            if price_val > 0:
                tip_parts.append(f"{self.currency}{price_val:,.2f}")
            tip_parts.append(tr_category(self.language, preset.get("category", "Other")))
            _ToolTip(btn, "  •  ".join(tip_parts))
            self._preset_buttons.append(btn)

    # --- Tab 2: Recurring Monthly Bills (16:9 Two-Column Layout) ---
    def _build_recurring_tab(self):
        self.tab_recurring.grid_columnconfigure(0, weight=1)
        self.tab_recurring.grid_rowconfigure(0, weight=1)

        self.rec_h_paned = self._create_paned(self.tab_recurring, orient=tk.HORIZONTAL)
        self.rec_h_paned.grid(row=0, column=0, padx=6, pady=6, sticky="nsew")

        # Left Column: Add / Edit Recurring Bill Form
        form_outer = ctk.CTkFrame(self.rec_h_paned, **_card_kwargs(radius=12))
        form_outer.grid_columnconfigure(0, weight=1)
        form_outer.grid_rowconfigure(0, weight=1)

        form = _tune_scrollable(ctk.CTkScrollableFrame(form_outer, fg_color="transparent"))
        form.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
        form.grid_columnconfigure((0, 1), weight=1)

        self.rec_form_header = ctk.CTkLabel(
            form,
            text=self._t("rec_form_add"),
            font=self.fonts["14b"],
            text_color=UI_THEME["text"],
            anchor="w",
        )
        self.rec_form_header.grid(row=0, column=0, columnspan=2, padx=6, pady=(6, 2), sticky="ew")

        self.rec_form_sub_lbl = ctk.CTkLabel(
            form,
            text=self._t("rec_form_subtitle"),
            font=self.fonts["11"],
            text_color=UI_THEME["muted"],
            anchor="w",
        )
        self.rec_form_sub_lbl.grid(row=1, column=0, columnspan=2, padx=6, pady=(0, 10), sticky="ew")

        self.rec_desc_entry = ctk.CTkEntry(
            form,
            placeholder_text=self._t("ph_rec_desc"),
            font=self.fonts["12"],
            **_entry_kwargs(32),
        )
        self.rec_desc_entry.grid(row=2, column=0, columnspan=2, padx=6, pady=(0, 7), sticky="ew")

        self.rec_price_entry = ctk.CTkEntry(
            form,
            placeholder_text=self._t("ph_rec_price", cur=self.currency),
            font=self.fonts["12"],
            **_entry_kwargs(32),
        )
        self.rec_price_entry.grid(row=3, column=0, padx=(6, 4), pady=(0, 7), sticky="ew")

        self.rec_cat_menu = ctk.CTkOptionMenu(
            form,
            values=[tr_category(self.language, c) for c in CATEGORIES],
            font=self.fonts["12"],
            **_option_kwargs(30),
        )
        self.rec_cat_menu.set(tr_category(self.language, "Housing"))
        self.rec_cat_menu.grid(row=3, column=1, padx=(4, 6), pady=(0, 7), sticky="ew")

        self.rec_nec_lbl = ctk.CTkLabel(
            form, text=self._t("lbl_necessity"), font=self.fonts["11b"], text_color=UI_THEME["muted"]
        )
        self.rec_nec_lbl.grid(row=4, column=0, padx=(8, 4), pady=(0, 7), sticky="w")
        self.rec_nec_menu = ctk.CTkOptionMenu(
            form,
            values=[tr_necessity(self.language, n) for n in NECESSITY_LEVELS],
            font=self.fonts["12"],
            **_option_kwargs(30),
        )
        self.rec_nec_menu.set(tr_necessity(self.language, "Essential"))
        self.rec_nec_menu.grid(row=4, column=1, padx=(4, 6), pady=(0, 7), sticky="ew")

        self.rec_group_lbl = ctk.CTkLabel(
            form, text=self._t("lbl_rec_group"), font=self.fonts["11b"], text_color=UI_THEME["muted"]
        )
        self.rec_group_lbl.grid(row=5, column=0, padx=(8, 4), pady=(0, 7), sticky="w")

        grp_ctrl = ctk.CTkFrame(form, fg_color="transparent")
        grp_ctrl.grid(row=5, column=1, padx=(4, 6), pady=(0, 7), sticky="ew")
        grp_ctrl.grid_columnconfigure(0, weight=1)

        self.rec_group_menu = ctk.CTkOptionMenu(
            grp_ctrl,
            values=[self._t("rec_group_none")] + list(self.recurring_groups),
            font=self.fonts["12"],
            **_option_kwargs(30),
        )
        self.rec_group_menu.set(self._t("rec_group_none"))
        self.rec_group_menu.grid(row=0, column=0, padx=(0, 4), sticky="ew")

        self.rec_manage_groups_btn = ctk.CTkButton(
            grp_ctrl,
            text="📁",
            width=32,
            font=self.fonts["13"],
            command=self.open_recurring_groups_manager,
            **_secondary_btn_kwargs(30),
        )
        self.rec_manage_groups_btn.grid(row=0, column=1)
        _ToolTip(self.rec_manage_groups_btn, lambda: self._t("rg_title"))

        self.rec_start_lbl = ctk.CTkLabel(
            form, text=self._t("lbl_start_date"), font=self.fonts["11"], text_color=UI_THEME["muted"]
        )
        self.rec_start_lbl.grid(row=6, column=0, padx=(8, 4), pady=(2, 2), sticky="w")
        self.rec_end_lbl = ctk.CTkLabel(
            form, text=self._t("lbl_end_date"), font=self.fonts["11"], text_color=UI_THEME["muted"]
        )
        self.rec_end_lbl.grid(row=6, column=1, padx=(4, 6), pady=(2, 2), sticky="w")

        self.rec_start_entry = DatePickerField(
            form,
            lang_getter=lambda: self.language,
            fonts=self.fonts,
            placeholder_text=self._t("ph_date"),
            initial_date=date.today().isoformat(),
            height=32,
            font=self.fonts["12"],
            popup_title_getter=lambda: self._t("lbl_start_date"),
        )
        self.rec_start_entry.grid(row=7, column=0, padx=(6, 4), pady=(0, 7), sticky="ew")

        self.rec_end_entry = DatePickerField(
            form,
            lang_getter=lambda: self.language,
            fonts=self.fonts,
            placeholder_text=self._t("ph_ongoing"),
            allow_clear=True,
            initial_date="",
            height=32,
            font=self.fonts["12"],
            popup_title_getter=lambda: self._t("lbl_end_date"),
        )
        self.rec_end_entry.grid(row=7, column=1, padx=(4, 6), pady=(0, 7), sticky="ew")

        self.rec_comment_entry = ctk.CTkEntry(
            form,
            placeholder_text=self._t("ph_comment"),
            font=self.fonts["12"],
            **_entry_kwargs(32),
        )
        self.rec_comment_entry.grid(row=8, column=0, columnspan=2, padx=6, pady=(0, 12), sticky="ew")
        self.rec_comment_entry.bind("<Return>", lambda _e: self.add_or_update_recurring_bill())

        rec_btns = ctk.CTkFrame(form, fg_color="transparent")
        rec_btns.grid(row=9, column=0, columnspan=2, padx=6, pady=(0, 6), sticky="ew")

        self.rec_submit_btn = ctk.CTkButton(
            rec_btns,
            text=self._t("btn_add_rec"),
            command=self.add_or_update_recurring_bill,
            height=36,
            corner_radius=9,
            fg_color=UI_THEME["primary"],
            hover_color=UI_THEME["primary_hover"],
            font=self.fonts["13b"],
        )
        self.rec_submit_btn.pack(fill="x", pady=(0, 6))

        self.rec_cancel_btn = ctk.CTkButton(
            rec_btns,
            text=self._t("btn_cancel_edit"),
            font=self.fonts["12"],
            command=self.cancel_recurring_edit,
            **_secondary_btn_kwargs(30),
        )
        self.rec_cancel_btn.pack_forget()

        self.rec_sync_btn = ctk.CTkButton(
            rec_btns,
            text=self._t("btn_sync_rec"),
            font=self.fonts["12"],
            command=self.manual_sync_recurring_bills,
            **_secondary_btn_kwargs(30),
        )
        self.rec_sync_btn.pack(fill="x", pady=(4, 0))

        # Right Column: Scheduled Recurring Bills List
        list_box = ctk.CTkFrame(self.rec_h_paned, **_card_kwargs(radius=12))
        list_box.grid_columnconfigure(0, weight=1)
        list_box.grid_rowconfigure(1, weight=1)

        list_hdr = ctk.CTkFrame(list_box, fg_color="transparent")
        list_hdr.grid(row=0, column=0, padx=14, pady=(12, 6), sticky="ew")

        self.rec_list_header = ctk.CTkLabel(
            list_hdr,
            text=self._t("rec_list_header", count=0),
            font=self.fonts["14b"],
            text_color=UI_THEME["text"],
        )
        self.rec_list_header.pack(side="left")

        self.rec_total_label = ctk.CTkLabel(
            list_hdr,
            text="",
            font=self.fonts["12b"],
            fg_color=UI_THEME["badge_rec_bg"],
            text_color=UI_THEME["badge_rec_fg"],
            corner_radius=8,
            height=26,
            padx=10,
        )
        self.rec_total_label.pack(side="right")

        self.rec_list_groups_btn = ctk.CTkButton(
            list_hdr,
            text=self._t("btn_manage_rec_groups"),
            width=92,
            font=self.fonts["11b"],
            command=self.open_recurring_groups_manager,
            **_secondary_btn_kwargs(26),
        )
        self.rec_list_groups_btn.pack(side="right", padx=(0, 8))
        _ToolTip(self.rec_list_groups_btn, lambda: self._t("rg_title"))

        self.recurring_scroll = _tune_scrollable(ctk.CTkScrollableFrame(list_box, fg_color="transparent"))
        self.recurring_scroll.grid(row=1, column=0, padx=8, pady=(0, 10), sticky="nsew")
        self.recurring_scroll.grid_columnconfigure(0, weight=1)

        self._add_scaled_pane(self.rec_h_paned, form_outer, minsize=280, width=342, stretch="never")
        self._add_scaled_pane(self.rec_h_paned, list_box, minsize=400, stretch="always")

    # --- Tab 3: Impulse Control & Wishlist (16:9 Two-Column + Right Vertical Split) ---
    def _build_impulse_tab(self):
        self.tab_impulse.grid_columnconfigure(0, weight=1)
        self.tab_impulse.grid_rowconfigure(0, weight=1)

        self.impulse_h_paned = self._create_paned(self.tab_impulse, orient=tk.HORIZONTAL)
        self.impulse_h_paned.grid(row=0, column=0, padx=6, pady=6, sticky="nsew")

        # Left Column: Want Cap Controls + Temptation Adder
        left_outer = ctk.CTkFrame(self.impulse_h_paned, fg_color=UI_THEME["surface_alt"], corner_radius=0)
        left_outer.grid_columnconfigure(0, weight=1)
        left_outer.grid_rowconfigure(0, weight=1)

        left_scroll = _tune_scrollable(ctk.CTkScrollableFrame(left_outer, fg_color="transparent"))
        left_scroll.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        left_scroll.grid_columnconfigure(0, weight=1)

        cap_frame = ctk.CTkFrame(left_scroll, **_card_kwargs(radius=12))
        cap_frame.grid(row=0, column=0, pady=(0, 10), sticky="ew")
        cap_frame.grid_columnconfigure(0, weight=1)

        self.cap_hdr_lbl = ctk.CTkLabel(
            cap_frame,
            text=self._t("cap_header"),
            font=self.fonts["13b"],
            text_color=UI_THEME["text"],
            anchor="w",
        )
        self.cap_hdr_lbl.grid(row=0, column=0, padx=12, pady=(10, 6), sticky="ew")

        cap_input_row = ctk.CTkFrame(cap_frame, fg_color="transparent")
        cap_input_row.grid(row=1, column=0, padx=12, pady=(0, 8), sticky="ew")

        self.want_limit_entry = ctk.CTkEntry(
            cap_input_row, width=110, placeholder_text=self._t("ph_cap"), font=self.fonts["12"], **_entry_kwargs(30)
        )
        if self.want_limit > 0:
            self.want_limit_entry.insert(0, f"{self.want_limit:.2f}")
        self.want_limit_entry.pack(side="left", padx=(0, 6), fill="x", expand=True)
        self.want_limit_entry.bind("<Return>", lambda _e: self.update_want_limit())

        self.want_limit_btn = ctk.CTkButton(
            cap_input_row,
            text=self._t("btn_set_cap"),
            width=82,
            height=30,
            corner_radius=8,
            fg_color=UI_THEME["primary"],
            hover_color=UI_THEME["primary_hover"],
            font=self.fonts["12b"],
            command=self.update_want_limit,
        )
        self.want_limit_btn.pack(side="left")

        self.want_cap_bar = ctk.CTkProgressBar(
            cap_frame,
            height=11,
            corner_radius=6,
            fg_color=UI_THEME["progress_track"],
            progress_color=UI_THEME["success"],
        )
        self.want_cap_bar.grid(row=2, column=0, padx=12, pady=(0, 6), sticky="ew")
        self.want_cap_bar.set(0.0)

        self.want_cap_label = ctk.CTkLabel(
            cap_frame,
            text=self._t("cap_default_msg"),
            font=self.fonts["11"],
            text_color=UI_THEME["muted"],
            anchor="w",
            justify="left",
            wraplength=290,
        )
        self.want_cap_label.grid(row=3, column=0, padx=12, pady=(0, 8), sticky="ew")

        self.mindful_switch = ctk.CTkSwitch(
            cap_frame,
            text=self._t("mindful_switch"),
            font=self.fonts["12"],
            text_color=UI_THEME["text"],
            progress_color=UI_THEME["primary"],
            command=self.toggle_mindful_check,
        )
        if self.mindful_check:
            self.mindful_switch.select()
        else:
            self.mindful_switch.deselect()
        self.mindful_switch.grid(row=4, column=0, padx=12, pady=(2, 12), sticky="w")

        # Temptation Adder Card
        add_box = ctk.CTkFrame(left_scroll, **_card_kwargs(radius=12))
        add_box.grid(row=1, column=0, sticky="ew")
        add_box.grid_columnconfigure((0, 1), weight=1)

        self.wish_add_hdr_lbl = ctk.CTkLabel(
            add_box,
            text=self._t("wish_add_header"),
            font=self.fonts["13b"],
            text_color=UI_THEME["text"],
            anchor="w",
        )
        self.wish_add_hdr_lbl.grid(row=0, column=0, columnspan=2, padx=12, pady=(10, 6), sticky="ew")

        self.wishlist_presets_frame = ctk.CTkFrame(add_box, fg_color="transparent")
        self.wishlist_presets_frame.grid(row=1, column=0, columnspan=2, padx=9, pady=(0, 6), sticky="ew")
        self.wishlist_presets_frame.grid_columnconfigure(0, weight=1)
        self.render_wishlist_preset_bar()

        self.wish_desc_entry = ctk.CTkEntry(
            add_box,
            placeholder_text=self._t("ph_wish_desc"),
            font=self.fonts["12"],
            **_entry_kwargs(32),
        )
        self.wish_desc_entry.grid(row=2, column=0, columnspan=2, padx=12, pady=(0, 7), sticky="ew")

        self.wish_price_entry = ctk.CTkEntry(
            add_box,
            placeholder_text=self._t("ph_price", cur=self.currency),
            font=self.fonts["12"],
            **_entry_kwargs(32),
        )
        self.wish_price_entry.grid(row=3, column=0, padx=(12, 4), pady=(0, 7), sticky="ew")
        self.wish_price_entry.bind("<Return>", lambda _e: self.add_wishlist_from_tab())

        self.wish_cat_menu = ctk.CTkOptionMenu(
            add_box,
            values=[tr_category(self.language, c) for c in CATEGORIES],
            font=self.fonts["12"],
            **_option_kwargs(30),
        )
        self.wish_cat_menu.set(tr_category(self.language, "Gaming"))
        self.wish_cat_menu.grid(row=3, column=1, padx=(4, 12), pady=(0, 7), sticky="ew")

        self.wish_cooldown_lbl = ctk.CTkLabel(
            add_box, text=self._t("lbl_cooldown"), font=self.fonts["11b"], text_color=UI_THEME["muted"]
        )
        self.wish_cooldown_lbl.grid(row=4, column=0, padx=(14, 4), pady=(0, 10), sticky="w")
        self.wish_cooldown_menu = ctk.CTkOptionMenu(
            add_box,
            values=[tr_cooldown(self.language, h) for h in COOLDOWN_HOURS_ORDER],
            font=self.fonts["12"],
            **_option_kwargs(30),
        )
        self.wish_cooldown_menu.set(tr_cooldown(self.language, 48))
        self.wish_cooldown_menu.grid(row=4, column=1, padx=(4, 12), pady=(0, 10), sticky="ew")

        self.wish_add_btn = ctk.CTkButton(
            add_box,
            text=self._t("btn_put_wishlist"),
            command=self.add_wishlist_from_tab,
            height=34,
            corner_radius=9,
            fg_color=UI_THEME["primary"],
            hover_color=UI_THEME["primary_hover"],
            font=self.fonts["12b"],
        )
        self.wish_add_btn.grid(row=5, column=0, columnspan=2, padx=12, pady=(0, 6), sticky="ew")

        self.wish_resist_now_btn = ctk.CTkButton(
            add_box,
            text=self._t("btn_resist_now"),
            fg_color=UI_THEME["success"],
            hover_color=UI_THEME["success_hover"],
            font=self.fonts["12b"],
            command=self.log_instant_resist,
            height=34,
            corner_radius=9,
        )
        self.wish_resist_now_btn.grid(row=6, column=0, columnspan=2, padx=12, pady=(0, 12), sticky="ew")

        # Right Column: Vertical Split between Active Wishlist (Top) and Resisted Wins (Bottom)
        self.impulse_right_v_paned = self._create_paned(self.impulse_h_paned, orient=tk.VERTICAL)

        top_right = ctk.CTkFrame(self.impulse_right_v_paned, **_card_kwargs(radius=12))
        top_right.grid_columnconfigure(0, weight=1)
        top_right.grid_rowconfigure(1, weight=1)

        self.wish_header = ctk.CTkLabel(
            top_right,
            text=self._t("wish_list_header", count=0, cur=self.currency, total="0.00"),
            font=self.fonts["14b"],
            text_color=UI_THEME["text"],
        )
        self.wish_header.grid(row=0, column=0, padx=14, pady=(10, 6), sticky="w")

        self.wishlist_scroll = _tune_scrollable(ctk.CTkScrollableFrame(top_right, fg_color="transparent"))
        self.wishlist_scroll.grid(row=1, column=0, padx=8, pady=(0, 8), sticky="nsew")
        self.wishlist_scroll.grid_columnconfigure(0, weight=1)

        bot_right = ctk.CTkFrame(self.impulse_right_v_paned, **_card_kwargs(radius=12))
        bot_right.grid_columnconfigure(0, weight=1)
        bot_right.grid_rowconfigure(1, weight=1)

        self.resisted_header = ctk.CTkLabel(
            bot_right,
            text=self._t("resisted_list_header", count=0, cur=self.currency, total="0.00"),
            font=self.fonts["14b"],
            text_color=UI_THEME["success"],
        )
        self.resisted_header.grid(row=0, column=0, padx=14, pady=(10, 6), sticky="w")

        self.resisted_scroll = _tune_scrollable(ctk.CTkScrollableFrame(bot_right, fg_color="transparent"))
        self.resisted_scroll.grid(row=1, column=0, padx=8, pady=(0, 8), sticky="nsew")
        self.resisted_scroll.grid_columnconfigure(0, weight=1)

        self._add_scaled_pane(self.impulse_right_v_paned, top_right, minsize=160, stretch="always")
        self._add_scaled_pane(self.impulse_right_v_paned, bot_right, minsize=150, stretch="always")

        self._add_scaled_pane(self.impulse_h_paned, left_outer, minsize=295, width=355, stretch="never")
        self._add_scaled_pane(self.impulse_h_paned, self.impulse_right_v_paned, minsize=380, stretch="always")

    def render_wishlist_preset_bar(self):
        if not hasattr(self, "wishlist_presets_frame"):
            return
        self._wishlist_preset_buttons.clear()
        for w in self.wishlist_presets_frame.winfo_children():
            w.destroy()

        want_presets = [p for p in self.presets if p.get("necessity") == "Unnecessary"]
        if not want_presets:
            return

        btn_state = "disabled" if self.view_mode else "normal"
        f11 = self.fonts["11b"]
        for idx, preset in enumerate(want_presets[:6]):
            label_text = preset.get("label", preset.get("description", "Item"))
            price_val = float(preset.get("price", 0.0))
            btn_text = f" {label_text}  ({self.currency}{price_val:g})" if price_val > 0 else f" {label_text}"
            btn = ctk.CTkButton(
                self.wishlist_presets_frame,
                text=btn_text,
                anchor="w",
                height=28,
                corner_radius=8,
                font=f11,
                fg_color=UI_THEME["chip_want_bg"],
                hover_color=UI_THEME["chip_want_hover"],
                text_color=UI_THEME["chip_want_fg"],
                border_width=1,
                border_color=UI_THEME["chip_want_border"],
                state=btn_state,
                command=lambda p=preset: self._prefill_wishlist_from_preset(p),
            )
            btn.grid(row=idx, column=0, padx=3, pady=3, sticky="ew")
            tip_parts = [preset.get("description", label_text)]
            if price_val > 0:
                tip_parts.append(f"{self.currency}{price_val:,.2f}")
            tip_parts.append(tr_category(self.language, preset.get("category", "Other")))
            _ToolTip(btn, "  •  ".join(tip_parts))
            self._wishlist_preset_buttons.append(btn)

    def _prefill_wishlist_from_preset(self, preset):
        if self.view_mode:
            return
        self.wish_desc_entry.delete(0, "end")
        self.wish_desc_entry.insert(0, preset.get("description", ""))
        self.wish_price_entry.delete(0, "end")
        price = float(preset.get("price", 0.0))
        if price > 0:
            self.wish_price_entry.insert(0, f"{price:.2f}")
        cat = preset.get("category", "Other")
        self.wish_cat_menu.set(tr_category(self.language, cat if cat in CATEGORIES else "Other"))
        self.wish_price_entry.focus()

    def _open_savings_tab(self):
        if "savings" in self._tab_names:
            self.tabview.set(self._tab_names["savings"])
            self._on_tab_changed()

    # --- Tab 4: Standalone Savings Vault & Growth Projections ---
    def _build_savings_tab(self):
        self.tab_savings.grid_columnconfigure(0, weight=1)
        self.tab_savings.grid_rowconfigure(1, weight=1)

        # Row 0: Compact 4-card KPI Summary Strip
        kpi_bar = ctk.CTkFrame(self.tab_savings, fg_color="transparent")
        kpi_bar.grid(row=0, column=0, padx=6, pady=(6, 4), sticky="ew")
        kpi_bar.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="sav_kpi")

        def _make_sav_kpi(col, title_key, accent):
            card = ctk.CTkFrame(kpi_bar, **_card_kwargs(radius=10))
            card.grid(row=0, column=col, padx=(0 if col == 0 else 4, 0 if col == 3 else 4), sticky="ew")
            card.grid_columnconfigure(1, weight=1)
            ctk.CTkFrame(card, width=4, fg_color=accent, corner_radius=2).grid(
                row=0, column=0, rowspan=3, padx=(8, 0), pady=8, sticky="ns"
            )
            t_lbl = ctk.CTkLabel(
                card,
                text=self._t(title_key),
                font=self.fonts["10b"],
                text_color=UI_THEME["muted"],
                anchor="w",
            )
            t_lbl.grid(row=0, column=1, padx=(10, 10), pady=(7, 0), sticky="ew")
            v_lbl = ctk.CTkLabel(
                card,
                text="—",
                font=self.fonts["18b"],
                text_color=accent,
                anchor="w",
            )
            v_lbl.grid(row=1, column=1, padx=(10, 10), pady=(0, 0), sticky="ew")
            s_lbl = ctk.CTkLabel(
                card,
                text="",
                font=self.fonts["10"],
                text_color=UI_THEME["muted"],
                anchor="w",
            )
            s_lbl.grid(row=2, column=1, padx=(10, 10), pady=(0, 7), sticky="ew")
            return t_lbl, v_lbl, s_lbl

        self.sav_kpi_total_t, self.sav_kpi_total_v, self.sav_kpi_total_s = _make_sav_kpi(
            0, "sav_kpi_total", "#14B8A6"
        )
        self.sav_kpi_month_t, self.sav_kpi_month_v, self.sav_kpi_month_s = _make_sav_kpi(
            1, "sav_kpi_month", "#10B981"
        )
        self.sav_kpi_avg_t, self.sav_kpi_avg_v, self.sav_kpi_avg_s = _make_sav_kpi(
            2, "sav_kpi_avg", "#6366F1"
        )
        self.sav_kpi_runway_t, self.sav_kpi_runway_v, self.sav_kpi_runway_s = _make_sav_kpi(
            3, "sav_kpi_runway", "#0EA5E9"
        )

        # Row 1: Two-Column Resizable Paned Split (Left: Entry/Goal/History <-> Right: Controls & Charts)
        self.savings_h_paned = self._create_paned(self.tab_savings, orient=tk.HORIZONTAL)
        self.savings_h_paned.grid(row=1, column=0, padx=6, pady=(2, 6), sticky="nsew")

        # --- Left Pane: Deposit/Withdraw Form + Goal + Activity History ---
        left_pane = ctk.CTkFrame(self.savings_h_paned, fg_color="transparent")
        left_pane.grid_columnconfigure(0, weight=1)
        left_pane.grid_rowconfigure(2, weight=1)

        # 1. Deposit / Withdraw Form Card
        form_card = ctk.CTkFrame(left_pane, **_card_kwargs(radius=12))
        form_card.grid(row=0, column=0, padx=(0, 4), pady=(0, 6), sticky="ew")
        form_card.grid_columnconfigure((0, 1), weight=1)

        self.sav_form_hdr = ctk.CTkLabel(
            form_card,
            text=self._t("sav_form_title"),
            font=self.fonts["13b"],
            text_color=UI_THEME["text"],
            anchor="w",
        )
        self.sav_form_hdr.grid(row=0, column=0, columnspan=2, padx=12, pady=(10, 6), sticky="ew")

        self.sav_amount_lbl = ctk.CTkLabel(
            form_card,
            text=self._t("sav_lbl_amount", cur=self.currency),
            font=self.fonts["10b"],
            text_color=UI_THEME["muted"],
            anchor="w",
        )
        self.sav_amount_lbl.grid(row=1, column=0, padx=(12, 4), pady=(0, 2), sticky="ew")

        self.sav_date_lbl = ctk.CTkLabel(
            form_card,
            text=self._t("sav_lbl_date"),
            font=self.fonts["10b"],
            text_color=UI_THEME["muted"],
            anchor="w",
        )
        self.sav_date_lbl.grid(row=1, column=1, padx=(4, 12), pady=(0, 2), sticky="ew")

        self.sav_amount_entry = ctk.CTkEntry(
            form_card,
            placeholder_text=self._t("sav_ph_amount"),
            font=self.fonts["13b"],
            **_entry_kwargs(32),
        )
        self.sav_amount_entry.grid(row=2, column=0, padx=(12, 4), pady=(0, 6), sticky="ew")
        self.sav_amount_entry.bind("<Return>", lambda _e: self.deposit_savings())

        self.sav_date_entry = DatePickerField(
            form_card,
            lang_getter=lambda: self.language,
            fonts=self.fonts,
            placeholder_text=self._t("ph_date"),
            initial_date=date.today().isoformat(),
            height=32,
            font=self.fonts["12"],
            popup_title_getter=lambda: self._t("sav_lbl_date"),
        )
        self.sav_date_entry.grid(row=2, column=1, padx=(4, 12), pady=(0, 6), sticky="ew")

        # Quick-amount chips
        quick_row = ctk.CTkFrame(form_card, fg_color="transparent")
        quick_row.grid(row=3, column=0, columnspan=2, padx=12, pady=(0, 6), sticky="ew")
        self.sav_quick_lbl = ctk.CTkLabel(
            quick_row,
            text=self._t("sav_quick_lbl"),
            font=self.fonts["10b"],
            text_color=UI_THEME["muted"],
        )
        self.sav_quick_lbl.pack(side="left", padx=(0, 6))
        self._sav_quick_btns = []
        for q_amt in (25, 50, 100, 250):
            qb = ctk.CTkButton(
                quick_row,
                text=f"+{self.currency}{q_amt}",
                width=52,
                height=24,
                corner_radius=6,
                font=self.fonts["11b"],
                fg_color=UI_THEME["surface_alt"],
                hover_color=UI_THEME["surface_hover"],
                border_width=1,
                border_color=UI_THEME["border"],
                text_color=UI_THEME["text"],
                command=lambda a=q_amt: self._sav_quick_fill(a),
            )
            qb.pack(side="left", padx=2)
            self._sav_quick_btns.append((qb, q_amt))

        self.sav_source_lbl = ctk.CTkLabel(
            form_card,
            text=self._t("sav_lbl_bucket"),
            font=self.fonts["10b"],
            text_color=UI_THEME["muted"],
            anchor="w",
        )
        self.sav_source_lbl.grid(row=4, column=0, padx=(12, 4), pady=(0, 2), sticky="ew")

        self.sav_note_lbl = ctk.CTkLabel(
            form_card,
            text=self._t("sav_lbl_note"),
            font=self.fonts["10b"],
            text_color=UI_THEME["muted"],
            anchor="w",
        )
        self.sav_note_lbl.grid(row=4, column=1, padx=(4, 12), pady=(0, 2), sticky="ew")

        self.sav_source_menu = ctk.CTkOptionMenu(
            form_card,
            values=[tr_savings_source(self.language, s) for s in SAVINGS_SOURCES],
            font=self.fonts["12"],
            **_option_kwargs(30),
        )
        self.sav_source_menu.set(tr_savings_source(self.language, "General"))
        self.sav_source_menu.grid(row=5, column=0, padx=(12, 4), pady=(0, 8), sticky="ew")

        self.sav_note_entry = ctk.CTkEntry(
            form_card,
            placeholder_text=self._t("sav_ph_note"),
            font=self.fonts["12"],
            **_entry_kwargs(30),
        )
        self.sav_note_entry.grid(row=5, column=1, padx=(4, 12), pady=(0, 8), sticky="ew")
        self.sav_note_entry.bind("<Return>", lambda _e: self.deposit_savings())

        btn_row = ctk.CTkFrame(form_card, fg_color="transparent")
        btn_row.grid(row=6, column=0, columnspan=2, padx=12, pady=(0, 10), sticky="ew")
        btn_row.grid_columnconfigure(0, weight=3)
        btn_row.grid_columnconfigure(1, weight=2)

        self.sav_deposit_btn = ctk.CTkButton(
            btn_row,
            text=self._t("sav_btn_deposit"),
            height=34,
            corner_radius=8,
            fg_color=("#0D9488", "#14B8A6"),
            hover_color=("#0F766E", "#0D9488"),
            text_color="#FFFFFF",
            font=self.fonts["12b"],
            command=self.deposit_savings,
        )
        self.sav_deposit_btn.grid(row=0, column=0, padx=(0, 4), sticky="ew")

        self.sav_withdraw_btn = ctk.CTkButton(
            btn_row,
            text=self._t("sav_btn_withdraw"),
            height=34,
            corner_radius=8,
            fg_color=("#FEE2E2", "#450A0A"),
            hover_color=("#FECACA", "#7F1D1D"),
            border_width=1,
            border_color=("#F87171", "#DC2626"),
            text_color=("#B91C1C", "#FCA5A5"),
            font=self.fonts["12b"],
            command=self.withdraw_savings,
        )
        self.sav_withdraw_btn.grid(row=0, column=1, padx=(4, 0), sticky="ew")

        # 2. Savings Goal Card
        goal_card = ctk.CTkFrame(left_pane, **_card_kwargs(radius=12))
        goal_card.grid(row=1, column=0, padx=(0, 4), pady=(0, 6), sticky="ew")
        goal_card.grid_columnconfigure(0, weight=1)

        self.sav_goal_hdr = ctk.CTkLabel(
            goal_card,
            text=self._t("sav_goal_title"),
            font=self.fonts["12b"],
            text_color=UI_THEME["text"],
            anchor="w",
        )
        self.sav_goal_hdr.grid(row=0, column=0, padx=12, pady=(8, 4), sticky="ew")

        self.sav_goal_bar = ctk.CTkProgressBar(
            goal_card,
            height=10,
            corner_radius=5,
            fg_color=UI_THEME["progress_track"],
            progress_color="#14B8A6",
        )
        self.sav_goal_bar.grid(row=1, column=0, padx=12, pady=(0, 4), sticky="ew")
        self.sav_goal_bar.set(0.0)

        self.sav_goal_status_lbl = ctk.CTkLabel(
            goal_card,
            text=self._t("sav_goal_unset"),
            font=self.fonts["11"],
            text_color=UI_THEME["muted"],
            anchor="w",
            justify="left",
            wraplength=310,
        )
        self.sav_goal_status_lbl.grid(row=2, column=0, padx=12, pady=(0, 6), sticky="ew")

        goal_ctrl = ctk.CTkFrame(goal_card, fg_color="transparent")
        goal_ctrl.grid(row=3, column=0, padx=12, pady=(0, 9), sticky="ew")
        goal_ctrl.grid_columnconfigure(0, weight=1)

        self.sav_goal_entry = ctk.CTkEntry(
            goal_ctrl,
            placeholder_text=self._t("sav_goal_ph"),
            font=self.fonts["12"],
            **_entry_kwargs(28),
        )
        if self.savings_goal > 0:
            self.sav_goal_entry.insert(0, f"{self.savings_goal:.2f}")
        self.sav_goal_entry.grid(row=0, column=0, padx=(0, 4), sticky="ew")
        self.sav_goal_entry.bind("<Return>", lambda _e: self.save_savings_goal())

        self.sav_goal_set_btn = ctk.CTkButton(
            goal_ctrl,
            text=self._t("sav_goal_set_btn"),
            width=74,
            height=28,
            corner_radius=7,
            fg_color=UI_THEME["primary"],
            hover_color=UI_THEME["primary_hover"],
            text_color="#FFFFFF",
            font=self.fonts["11b"],
            command=self.save_savings_goal,
        )
        self.sav_goal_set_btn.grid(row=0, column=1, padx=(0, 4))

        self.sav_goal_clear_btn = ctk.CTkButton(
            goal_ctrl,
            text=self._t("sav_goal_clear_btn"),
            width=70,
            font=self.fonts["11"],
            command=self.clear_savings_goal,
            **_secondary_btn_kwargs(28),
        )
        self.sav_goal_clear_btn.grid(row=0, column=2)

        # 3. Savings Activity History List Card
        hist_card = ctk.CTkFrame(left_pane, **_card_kwargs(radius=12))
        hist_card.grid(row=2, column=0, padx=(0, 4), pady=0, sticky="nsew")
        hist_card.grid_columnconfigure(0, weight=1)
        hist_card.grid_rowconfigure(1, weight=1)

        hist_hdr = ctk.CTkFrame(hist_card, fg_color="transparent")
        hist_hdr.grid(row=0, column=0, padx=12, pady=(8, 4), sticky="ew")
        self.sav_history_hdr = ctk.CTkLabel(
            hist_hdr,
            text=self._t("sav_history_title"),
            font=self.fonts["12b"],
            text_color=UI_THEME["text"],
        )
        self.sav_history_hdr.pack(side="left")

        self.sav_history_count_lbl = ctk.CTkLabel(
            hist_hdr,
            text=self._t("sav_history_count", count=0),
            font=self.fonts["11"],
            text_color=UI_THEME["muted"],
        )
        self.sav_history_count_lbl.pack(side="right")

        self.savings_history_frame = _tune_scrollable(ctk.CTkScrollableFrame(hist_card, fg_color="transparent"))
        self.savings_history_frame.grid(row=1, column=0, padx=6, pady=(0, 6), sticky="nsew")
        self.savings_history_frame.grid_columnconfigure(0, weight=1)

        # --- Right Pane: Interactive Growth Simulator Controls + 2 Matplotlib Charts + Summary ---
        right_pane = ctk.CTkFrame(self.savings_h_paned, **_card_kwargs(radius=12))
        right_pane.grid_columnconfigure(0, weight=1)
        right_pane.grid_rowconfigure(2, weight=1)

        # Controls Header
        ctrl_top = ctk.CTkFrame(right_pane, fg_color="transparent")
        ctrl_top.grid(row=0, column=0, padx=12, pady=(10, 4), sticky="ew")

        self.sav_charts_hdr = ctk.CTkLabel(
            ctrl_top,
            text=self._t("sav_charts_title"),
            font=self.fonts["14b"],
            text_color=UI_THEME["text"],
        )
        self.sav_charts_hdr.pack(side="left")

        self.sav_horizon_seg = ctk.CTkSegmentedButton(
            ctrl_top,
            values=[self._t("sav_proj_yr_short", y=y) for y in SAVINGS_HORIZONS],
            command=self._on_savings_horizon_change,
            font=self.fonts["11b"],
            height=28,
            fg_color=UI_THEME["seg_bg"],
            selected_color=UI_THEME["primary"],
            selected_hover_color=UI_THEME["primary_hover"],
            unselected_color=UI_THEME["seg_unselected"],
            unselected_hover_color=UI_THEME["seg_unselected_hover"],
            text_color=UI_THEME["text"],
        )
        self.sav_horizon_seg.set(self._t("sav_proj_yr_short", y=self.savings_proj_years))
        self.sav_horizon_seg.pack(side="right")
        _attach_segmented_contrast(self.sav_horizon_seg)

        # Controls Inputs Bar (Monthly Base, Extra Boost, APY %)
        ctrl_bar = ctk.CTkFrame(
            right_pane,
            fg_color=UI_THEME["surface_alt"],
            border_width=1,
            border_color=UI_THEME["border"],
            corner_radius=10,
        )
        ctrl_bar.grid(row=1, column=0, padx=12, pady=(2, 6), sticky="ew")

        self.sav_proj_monthly_lbl = ctk.CTkLabel(
            ctrl_bar,
            text=self._t("sav_proj_monthly", cur=self.currency),
            font=self.fonts["11b"],
            text_color=UI_THEME["muted"],
        )
        self.sav_proj_monthly_lbl.pack(side="left", padx=(10, 4), pady=7)

        self.sav_proj_monthly_entry = ctk.CTkEntry(
            ctrl_bar,
            width=74,
            font=self.fonts["12b"],
            **_entry_kwargs(28),
        )
        self.sav_proj_monthly_entry.pack(side="left", padx=(0, 4), pady=7)
        self.sav_proj_monthly_entry.bind("<Return>", lambda _e: self._on_savings_proj_input())
        self.sav_proj_monthly_entry.bind("<FocusOut>", lambda _e: self._on_savings_proj_input())

        self.sav_proj_auto_btn = ctk.CTkButton(
            ctrl_bar,
            text=self._t("sav_proj_auto_btn"),
            width=80,
            font=self.fonts["10b"],
            command=self._reset_savings_monthly_auto,
            **_secondary_btn_kwargs(26),
        )
        self.sav_proj_auto_btn.pack(side="left", padx=(0, 10), pady=7)

        self.sav_proj_boost_lbl = ctk.CTkLabel(
            ctrl_bar,
            text=self._t("sav_proj_boost", cur=self.currency),
            font=self.fonts["11b"],
            text_color=UI_THEME["muted"],
        )
        self.sav_proj_boost_lbl.pack(side="left", padx=(0, 4), pady=7)

        self.sav_proj_extra_entry = ctk.CTkEntry(
            ctrl_bar,
            width=68,
            font=self.fonts["12b"],
            **_entry_kwargs(28),
        )
        self.sav_proj_extra_entry.insert(0, f"{self.savings_proj_extra:g}")
        self.sav_proj_extra_entry.pack(side="left", padx=(0, 10), pady=7)
        self.sav_proj_extra_entry.bind("<Return>", lambda _e: self._on_savings_proj_input())
        self.sav_proj_extra_entry.bind("<FocusOut>", lambda _e: self._on_savings_proj_input())

        self.sav_proj_apy_lbl = ctk.CTkLabel(
            ctrl_bar,
            text=self._t("sav_proj_apy"),
            font=self.fonts["11b"],
            text_color=UI_THEME["muted"],
        )
        self.sav_proj_apy_lbl.pack(side="left", padx=(0, 4), pady=7)

        self.sav_proj_apy_entry = ctk.CTkEntry(
            ctrl_bar,
            width=54,
            font=self.fonts["12b"],
            **_entry_kwargs(28),
        )
        self.sav_proj_apy_entry.insert(0, f"{self.savings_apy:g}")
        self.sav_proj_apy_entry.pack(side="left", padx=(0, 4), pady=7)
        self.sav_proj_apy_entry.bind("<Return>", lambda _e: self._on_savings_proj_input())
        self.sav_proj_apy_entry.bind("<FocusOut>", lambda _e: self._on_savings_proj_input())

        for apy_preset in (0, 4, 7):
            ctk.CTkButton(
                ctrl_bar,
                text=f"{apy_preset}%",
                width=36,
                height=24,
                corner_radius=6,
                font=self.fonts["10b"],
                fg_color=UI_THEME["surface"],
                hover_color=UI_THEME["surface_hover"],
                border_width=1,
                border_color=UI_THEME["border"],
                text_color=UI_THEME["text"],
                command=lambda r=apy_preset: self._set_savings_apy_preset(r),
            ).pack(side="left", padx=2, pady=7)

        # Charts Container
        self.savings_charts_pane = right_pane
        self.savings_charts_frame = ctk.CTkFrame(right_pane, fg_color="transparent")
        self.savings_charts_frame.grid(row=2, column=0, sticky="nsew", padx=8, pady=(0, 4))
        self.savings_charts_frame.grid_columnconfigure(0, weight=1)
        self.savings_charts_frame.grid_rowconfigure(0, weight=1)

        # Bottom Projection Summary Strip
        proj_strip = ctk.CTkFrame(
            right_pane,
            fg_color=UI_THEME["surface_alt"],
            border_width=1,
            border_color=UI_THEME["border"],
            corner_radius=10,
        )
        proj_strip.grid(row=3, column=0, padx=12, pady=(2, 10), sticky="ew")
        proj_strip.grid_columnconfigure((0, 1, 2), weight=1)

        self.sav_proj_sum_same = ctk.CTkLabel(
            proj_strip,
            text="—",
            font=self.fonts["11b"],
            text_color="#14B8A6",
            anchor="w",
        )
        self.sav_proj_sum_same.grid(row=0, column=0, padx=(10, 6), pady=7, sticky="ew")

        self.sav_proj_sum_boost = ctk.CTkLabel(
            proj_strip,
            text="—",
            font=self.fonts["11b"],
            text_color="#6366F1",
            anchor="w",
        )
        self.sav_proj_sum_boost.grid(row=0, column=1, padx=6, pady=7, sticky="ew")

        self.sav_proj_sum_gain = ctk.CTkLabel(
            proj_strip,
            text="—",
            font=self.fonts["11b"],
            text_color="#10B981",
            anchor="e",
        )
        self.sav_proj_sum_gain.grid(row=0, column=2, padx=(6, 10), pady=7, sticky="ew")

        self._add_scaled_pane(self.savings_h_paned, left_pane, minsize=310, width=360, stretch="never")
        self._add_scaled_pane(self.savings_h_paned, right_pane, minsize=440, stretch="always")

    # --- Tab 5: Analytics & Visuals (This Month / Year Toggle + Widescreen Charts <-> Smart Insights) ---
    def _build_analytics_tab(self):
        self.tab_analytics.grid_columnconfigure(0, weight=1)
        self.tab_analytics.grid_rowconfigure(0, weight=0)
        self.tab_analytics.grid_rowconfigure(1, weight=0)
        self.tab_analytics.grid_rowconfigure(2, weight=1)

        # Row 0: Compact Scope Toggle Bar ("This Month" | "Year" + Year stepper + context badge)
        self.analytics_toolbar = ctk.CTkFrame(self.tab_analytics, **_card_kwargs(radius=12))
        self.analytics_toolbar.grid(row=0, column=0, padx=6, pady=(6, 4), sticky="ew")
        self.analytics_toolbar.grid_columnconfigure(2, weight=1)

        self.analytics_scope_seg = ctk.CTkSegmentedButton(
            self.analytics_toolbar,
            values=[self._t("ana_scope_month"), self._t("ana_scope_year")],
            command=self._on_analytics_scope_change,
            font=self.fonts["12b"],
            fg_color=UI_THEME["seg_bg"],
            selected_color=UI_THEME["primary"],
            selected_hover_color=UI_THEME["primary_hover"],
            unselected_color=UI_THEME["seg_unselected"],
            unselected_hover_color=UI_THEME["seg_unselected_hover"],
            text_color=UI_THEME["text"],
            height=30,
        )
        self.analytics_scope_seg.set(self._t("ana_scope_month"))
        self.analytics_scope_seg.grid(row=0, column=0, padx=(10, 8), pady=7, sticky="w")

        # Year stepper (only shown in Year mode)
        self.analytics_year_ctrl = ctk.CTkFrame(self.analytics_toolbar, fg_color="transparent")
        self.ana_year_prev_btn = ctk.CTkButton(
            self.analytics_year_ctrl,
            text="◀",
            width=28,
            height=28,
            corner_radius=8,
            font=self.fonts["11b"],
            fg_color=UI_THEME["secondary"],
            hover_color=UI_THEME["secondary_hover"],
            text_color=UI_THEME["secondary_text"],
            command=lambda: self._step_analytics_year(-1),
        )
        self.ana_year_prev_btn.pack(side="left", padx=(0, 4))

        self.ana_year_lbl = ctk.CTkLabel(
            self.analytics_year_ctrl,
            text=str(self.period_start.year),
            font=self.fonts["13b"],
            text_color=UI_THEME["primary"],
            width=52,
        )
        self.ana_year_lbl.pack(side="left", padx=2)

        self.ana_year_next_btn = ctk.CTkButton(
            self.analytics_year_ctrl,
            text="▶",
            width=28,
            height=28,
            corner_radius=8,
            font=self.fonts["11b"],
            fg_color=UI_THEME["secondary"],
            hover_color=UI_THEME["secondary_hover"],
            text_color=UI_THEME["secondary_text"],
            command=lambda: self._step_analytics_year(1),
        )
        self.ana_year_next_btn.pack(side="left", padx=(4, 0))

        self.analytics_scope_badge = ctk.CTkLabel(
            self.analytics_toolbar,
            text="",
            font=self.fonts["11b"],
            text_color=UI_THEME["muted"],
            anchor="e",
        )
        self.analytics_scope_badge.grid(row=0, column=2, padx=(8, 12), pady=7, sticky="e")

        # Row 1: 4-Card Annual Summary KPI Strip (only visible in Year mode)
        self.analytics_year_kpi_strip = ctk.CTkFrame(self.tab_analytics, fg_color="transparent")
        self.analytics_year_kpi_strip.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="ana_yr_kpi")

        def _make_yr_kpi(col, title_key, accent):
            card = ctk.CTkFrame(self.analytics_year_kpi_strip, **_card_kwargs(radius=11))
            card.grid(row=0, column=col, padx=(0 if col == 0 else 4, 0 if col == 3 else 4), pady=(0, 4), sticky="ew")
            card.grid_columnconfigure(1, weight=1)
            ctk.CTkFrame(card, width=4, fg_color=accent, corner_radius=2).grid(
                row=0, column=0, rowspan=3, padx=(8, 0), pady=8, sticky="ns"
            )
            t_lbl = ctk.CTkLabel(
                card, text=self._t(title_key), font=self.fonts["10b"], text_color=UI_THEME["muted"], anchor="w"
            )
            t_lbl.grid(row=0, column=1, padx=(9, 10), pady=(7, 0), sticky="ew")
            v_lbl = ctk.CTkLabel(
                card, text="—", font=self.fonts["16b"], text_color=accent, anchor="w"
            )
            v_lbl.grid(row=1, column=1, padx=(9, 10), pady=(1, 0), sticky="ew")
            s_lbl = ctk.CTkLabel(
                card, text="", font=self.fonts["10"], text_color=UI_THEME["muted"], anchor="w"
            )
            s_lbl.grid(row=2, column=1, padx=(9, 10), pady=(0, 7), sticky="ew")
            return t_lbl, v_lbl, s_lbl

        self.ana_yr_inc_title, self.ana_yr_inc_val, self.ana_yr_inc_sub = _make_yr_kpi(
            0, "ana_yr_kpi_income", "#10B981"
        )
        self.ana_yr_spent_title, self.ana_yr_spent_val, self.ana_yr_spent_sub = _make_yr_kpi(
            1, "ana_yr_kpi_spent", "#F43F5E"
        )
        self.ana_yr_net_title, self.ana_yr_net_val, self.ana_yr_net_sub = _make_yr_kpi(
            2, "ana_yr_kpi_net", "#6366F1"
        )
        self.ana_yr_vault_title, self.ana_yr_vault_val, self.ana_yr_vault_sub = _make_yr_kpi(
            3, "ana_yr_kpi_vault", "#14B8A6"
        )

        # Row 2: Main Responsive Split (Charts Left <-> Insights Column Right)
        self.analytics_h_paned = self._create_paned(self.tab_analytics, orient=tk.HORIZONTAL)
        self.analytics_h_paned.grid(row=2, column=0, padx=6, pady=(2, 6), sticky="nsew")

        # Left Pane: Responsive Widescreen Charts Container (FigureCanvasTkAgg handles resizing natively via draw_idle)
        self.charts_pane = ctk.CTkFrame(self.analytics_h_paned, **_card_kwargs(radius=12))
        self.charts_pane.grid_columnconfigure(0, weight=1)
        self.charts_pane.grid_rowconfigure(0, weight=1)

        self.charts_frame = ctk.CTkFrame(self.charts_pane, fg_color="transparent")
        self.charts_frame.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
        self.charts_frame.grid_columnconfigure(0, weight=1)
        self.charts_frame.grid_rowconfigure(0, weight=1)

        # Right Pane: Vertical Smart Insights Column
        insights_pane = ctk.CTkFrame(self.analytics_h_paned, **_card_kwargs(radius=12))
        insights_pane.grid_columnconfigure(0, weight=1)
        insights_pane.grid_rowconfigure(1, weight=1)

        self.insights_hdr_lbl = ctk.CTkLabel(
            insights_pane,
            text=self._t("insights_header"),
            font=self.fonts["14b"],
            text_color=UI_THEME["text"],
        )
        self.insights_hdr_lbl.grid(row=0, column=0, padx=14, pady=(12, 6), sticky="w")

        self.insights_frame = _tune_scrollable(ctk.CTkScrollableFrame(insights_pane, fg_color="transparent"))
        self.insights_frame.grid(row=1, column=0, padx=6, pady=(0, 8), sticky="nsew")
        self.insights_frame.grid_columnconfigure(0, weight=1)

        self._insight_wrap_labels = []
        self._last_insight_wrap = 0
        self.insight_title_labels = []
        t0, self.insight_top_cat = self._create_insight_row(
            self.insights_frame, 0, self._t("ins_top_cat_title"), "#6366F1"
        )
        t1, self.insight_top_want = self._create_insight_row(
            self.insights_frame, 1, self._t("ins_top_want_title"), "#F59E0B"
        )
        t2, self.insight_resist = self._create_insight_row(
            self.insights_frame, 2, self._t("ins_resist_title"), "#10B981"
        )
        t3, self.insight_ratio = self._create_insight_row(
            self.insights_frame, 3, self._t("ins_ratio_title"), "#0EA5E9"
        )
        t4, self.insight_avg = self._create_insight_row(
            self.insights_frame, 4, self._t("ins_avg_title"), "#8B5CF6"
        )
        t5, self.insight_daily_burn = self._create_insight_row(
            self.insights_frame, 5, self._t("ins_daily_title"), "#14B8A6"
        )
        self.insight_title_labels = [
            (t0, "ins_top_cat_title"),
            (t1, "ins_top_want_title"),
            (t2, "ins_resist_title"),
            (t3, "ins_ratio_title"),
            (t4, "ins_avg_title"),
            (t5, "ins_daily_title"),
        ]
        self.insights_frame.bind("<Configure>", self._on_insights_resize, add="+")

        self._add_scaled_pane(self.analytics_h_paned, self.charts_pane, minsize=430, stretch="always")
        self._add_scaled_pane(self.analytics_h_paned, insights_pane, minsize=275, width=320, stretch="never")

    def _on_analytics_scope_change(self, selected_label):
        new_scope = "year" if selected_label == self._t("ana_scope_year") else "month"
        if new_scope == self.analytics_scope:
            return
        self.analytics_scope = new_scope
        if new_scope == "year" and self.analytics_year is None:
            self.analytics_year = int(self.period_start.year)
        self._last_analytics_sig = None
        self._kpi_cache.clear()
        self.draw_analytics_charts()

    def _step_analytics_year(self, delta):
        cur_yr = int(self.analytics_year if self.analytics_year is not None else self.period_start.year)
        avail = list(self._analytics_available_years) if self._analytics_available_years else [cur_yr]
        if cur_yr in avail:
            idx = avail.index(cur_yr) + delta
            if 0 <= idx < len(avail):
                new_yr = avail[idx]
            else:
                new_yr = cur_yr + delta
        else:
            new_yr = cur_yr + delta
        if new_yr < 2000 or new_yr > 2100:
            return
        self.analytics_year = new_yr
        self._last_analytics_sig = None
        self._kpi_cache.clear()
        self.draw_analytics_charts()

    def _on_insights_resize(self, event=None):
        if event is None or event.width < 80:
            return
        self._insights_pending_width = event.width
        if self._insights_resize_after_id is not None:
            try:
                self.after_cancel(self._insights_resize_after_id)
            except Exception:
                pass
        self._insights_resize_after_id = self.after(60, self._apply_insights_resize)

    def _apply_insights_resize(self):
        self._insights_resize_after_id = None
        width = self._insights_pending_width
        if width < 80 and hasattr(self, "insights_frame"):
            try:
                width = self.insights_frame.winfo_width()
            except Exception:
                width = 0
        if width < 80:
            return
        try:
            scale = max(0.5, float(ctk.ScalingTracker.get_widget_scaling(self.insights_frame)))
        except Exception:
            scale = 1.0
        # Account for card padx, left accent bar, and inner label padding
        new_wrap = max(140, int(width / scale) - 48)
        if abs(new_wrap - self._last_insight_wrap) < 6:
            return
        self._last_insight_wrap = new_wrap
        for lbl in self._insight_wrap_labels:
            try:
                lbl.configure(wraplength=new_wrap)
            except Exception:
                pass

    def _create_insight_row(self, parent, row, label_text, accent_color="#6366F1"):
        card = ctk.CTkFrame(parent, **_card_kwargs(radius=10, surface="surface_alt"))
        card.grid(row=row, column=0, padx=4, pady=4, sticky="ew")
        card.grid_columnconfigure(1, weight=1)

        ctk.CTkFrame(card, width=3, fg_color=accent_color, corner_radius=2).grid(
            row=0, column=0, rowspan=2, padx=(7, 0), pady=8, sticky="ns"
        )
        title_lbl = ctk.CTkLabel(
            card,
            text=label_text,
            font=self.fonts["11b"],
            text_color=UI_THEME["muted"],
            wraplength=235,
            justify="left",
            anchor="w",
        )
        title_lbl.grid(row=0, column=1, padx=(9, 10), pady=(8, 2), sticky="ew")
        val_label = ctk.CTkLabel(
            card,
            text="—",
            font=self.fonts["12b"],
            text_color=UI_THEME["text"],
            wraplength=235,
            justify="left",
            anchor="w",
        )
        val_label.grid(row=1, column=1, padx=(9, 10), pady=(0, 8), sticky="ew")
        self._insight_wrap_labels.extend((title_lbl, val_label))
        return title_lbl, val_label

    def _tab_frame_map(self):
        return {
            "trans": self.tab_trans,
            "recurring": self.tab_recurring,
            "impulse": self.tab_impulse,
            "savings": self.tab_savings,
            "analytics": self.tab_analytics,
        }

    def _tab_row_pools_with_batch(self, tab_key):
        if tab_key == "trans":
            return ((self._trans_row_pool, TRANS_SYNC_BATCH),)
        if tab_key == "recurring":
            return ((self._rec_row_pool, REC_SYNC_BATCH),)
        if tab_key == "impulse":
            return (
                (self._wish_row_pool, IMPULSE_SYNC_BATCH),
                (self._res_row_pool, IMPULSE_SYNC_BATCH),
            )
        if tab_key == "savings":
            return ((self._savings_row_pool, SAV_SYNC_BATCH),)
        return ()

    def _flush_single_row_retheme(self, frame):
        if not self._pending_row_retheme:
            return
        entry = self._pending_row_retheme.pop(id(frame), None)
        if entry is not None:
            f, row_old = entry
            try:
                if f.winfo_exists():
                    _retheme_widget_tree(f, row_old, UI_THEME)
            except Exception:
                pass

    def _schedule_row_retheme_flush(self):
        if not self._pending_row_retheme:
            return
        self._row_retheme_gen += 1
        gen = self._row_retheme_gen
        if self._row_retheme_after_id is not None:
            try:
                self.after_cancel(self._row_retheme_after_id)
            except Exception:
                pass
            self._row_retheme_after_id = None
        self._row_retheme_after_id = self.after(1, lambda g=gen: self._flush_row_retheme_chunk(g))

    def _flush_row_retheme_chunk(self, gen):
        self._row_retheme_after_id = None
        if gen != self._row_retheme_gen or not self._pending_row_retheme:
            return
        batch_keys = list(self._pending_row_retheme.keys())[:10]
        for k in batch_keys:
            entry = self._pending_row_retheme.pop(k, None)
            if entry is None:
                continue
            f, row_old = entry
            try:
                if f.winfo_exists():
                    _retheme_widget_tree(f, row_old, UI_THEME)
            except Exception:
                pass
        if self._pending_row_retheme:
            self._row_retheme_after_id = self.after(1, lambda g=gen: self._flush_row_retheme_chunk(g))

    def _flush_pending_tab_retheme(self, tab_key):
        pending_old = self._pending_tab_retheme.pop(tab_key, None)
        if pending_old is not None:
            tab_frame = self._tab_frame_map().get(tab_key)
            if tab_frame is not None:
                skip_ids = set(self._pending_row_retheme.keys())
                for pool, batch in self._tab_row_pools_with_batch(tab_key):
                    for slot in pool[batch:]:
                        f = slot["frame"]
                        fid = id(f)
                        self._pending_row_retheme.setdefault(fid, (f, pending_old))
                        skip_ids.add(fid)
                _retheme_widget_tree(tab_frame, pending_old, UI_THEME, skip_roots=skip_ids)
                if self._pending_row_retheme:
                    self._schedule_row_retheme_flush()

    def _cancel_deferred_chart(self):
        if self._chart_defer_after_id is not None:
            try:
                self.after_cancel(self._chart_defer_after_id)
            except Exception:
                pass
            self._chart_defer_after_id = None

    def _deferred_draw_analytics(self):
        self._chart_defer_after_id = None
        if self._active_tab_key() == "analytics":
            self.draw_analytics_charts()

    def _deferred_draw_savings_charts(self):
        self._chart_defer_after_id = None
        if self._active_tab_key() == "savings":
            self.draw_savings_charts()

    def _on_tab_changed(self):
        tab_key = self._active_tab_key()
        self._cancel_deferred_chart()
        self._flush_pending_tab_retheme(tab_key)

        if tab_key == "trans":
            if self._dirty_tabs["trans"]:
                self.render_transactions_list()
        elif tab_key == "recurring":
            if self._dirty_tabs["recurring"]:
                self.render_recurring_bills_list()
        elif tab_key == "impulse":
            if self._wishlist_presets_dirty:
                self._wishlist_presets_dirty = False
                self.render_wishlist_preset_bar()
            # Re-render if dirty or if active wishlist cooldown timers are >30s stale
            stale = bool(self.wishlist) and (time.monotonic() - self._impulse_last_rendered_at) >= 30.0
            if self._dirty_tabs["impulse"] or stale:
                self.render_impulse_lists()
        elif tab_key == "savings":
            if self._dirty_tabs["savings"] or self.savings_canvas is None:
                self.render_savings_tab(defer_charts=(self.savings_canvas is None))
        elif tab_key == "analytics":
            if self._dirty_tabs["analytics"] or self.canvas is None or self.analytics_scope == "year":
                if self.canvas is None:
                    self._chart_defer_after_id = self.after(15, self._deferred_draw_analytics)
                else:
                    self.draw_analytics_charts()

    # --- Language Switcher ---
    def change_language(self, choice):
        """Switch UI language live (EN / ET / RU) while preserving canonical JSON data & active state."""
        new_lang = LABEL_TO_LANG.get(choice, normalize_lang(choice))
        if new_lang == self.language:
            return
        self.language = new_lang
        self.save_config()
        self._apply_language_to_ui()
        if self._settings_dialog is not None and self._settings_dialog.winfo_exists():
            self._settings_dialog.refresh_language()
        self._show_toast(
            self._t("toast_lang_changed", lang=LANGUAGE_LABELS[self.language]),
            kind="info",
            duration_ms=2200,
        )

    def _apply_language_to_ui(self):
        lang = self.language
        cur = self.currency

        # Window title & Top bar
        self.title(self._t("app_title"))
        if self._brand_logo_image is None:
            self.brand_pill.configure(text=self._t("brand_pill"))
        self.salary_today_btn.configure(text=self._t("btn_salary_today"))
        self.view_file_btn.configure(text=self._t("btn_view_file"))
        self.save_now_btn.configure(text=self._t("btn_save_now"))
        self.export_csv_btn.configure(text=self._t("btn_export_csv"))
        self.back_current_btn.configure(text=self._t("btn_back_current"))

        # Rename tabs while keeping active tab selected
        active_key = self._active_tab_key()
        new_tab_names = {
            "trans": self._t("tab_trans"),
            "recurring": self._t("tab_recurring"),
            "impulse": self._t("tab_impulse"),
            "savings": self._t("tab_savings"),
            "analytics": self._t("tab_analytics"),
        }
        for key, new_name in new_tab_names.items():
            old_name = self._tab_names.get(key)
            if old_name and old_name != new_name:
                self.tabview.rename(old_name, new_name)
        self._tab_names = new_tab_names
        if active_key in self._tab_names:
            self.tabview.set(self._tab_names[active_key])

        # Sidebar static KPI titles
        self.kpi_title_salary.configure(text=self._t("kpi_salary_title"))
        self.kpi_title_spent.configure(text=self._t("kpi_spent_title"))
        self.kpi_title_balance.configure(text=self._t("kpi_balance_title"))
        self.kpi_title_savings.configure(text=self._t("kpi_savings_title"))
        self.kpi_title_daily.configure(text=self._t("kpi_daily_title"))
        self.kpi_title_burn.configure(text=self._t("kpi_burn_title"))
        self.kpi_title_want.configure(text=self._t("kpi_want_title"))
        self.kpi_title_resisted.configure(text=self._t("kpi_resisted_title"))

        # Tab 1: Transactions form, presets, filters
        if self.editing_entry_id is not None:
            edit_item = next((e for e in self.entries if e.get("id") == self.editing_entry_id), None)
            edit_desc = edit_item["description"] if edit_item else self.desc_entry.get().strip()
            self.form_header.configure(text=self._t("form_edit_entry", desc=edit_desc))
            self.submit_btn.configure(text=self._t("btn_save_changes"))
        else:
            self.form_header.configure(text=self._t("form_add_entry"))
            self.submit_btn.configure(text=self._t("btn_add_entry"))

        self.desc_entry.configure(placeholder_text=self._t("ph_desc"))
        self.price_entry.configure(placeholder_text=self._t("ph_price", cur=cur))
        self.date_entry.configure(placeholder_text=self._t("ph_date"))
        self.comment_entry.configure(placeholder_text=self._t("ph_comment"))
        self.trans_nec_lbl.configure(text=self._t("lbl_necessity"))

        cur_cat = canon_category(self.category_menu.get())
        self.category_menu.configure(values=[tr_category(lang, c) for c in CATEGORIES])
        self.category_menu.set(tr_category(lang, cur_cat if cur_cat in CATEGORIES else "Food"))

        cur_type = canon_type(self.type_menu.get())
        self.type_menu.configure(values=[tr_type(lang, t) for t in EXPENSE_TYPES])
        self.type_menu.set(tr_type(lang, cur_type if cur_type in EXPENSE_TYPES else "Everyday Expense"))

        cur_nec = canon_necessity(self.necessity_menu.get())
        self.necessity_menu.configure(values=[tr_necessity(lang, n) for n in NECESSITY_LEVELS])
        self.necessity_menu.set(tr_necessity(lang, cur_nec if cur_nec in NECESSITY_LEVELS else "Essential"))

        self.send_wishlist_btn.configure(text=self._t("btn_wait_48h"))
        self.save_preset_btn.configure(text=self._t("btn_save_preset"))
        self.cancel_btn.configure(text=self._t("btn_cancel_edit"))
        self.presets_hdr_lbl.configure(text=self._t("hdr_quick_presets"))
        self.manage_presets_btn.configure(text=self._t("btn_manage"))

        self.search_entry.configure(placeholder_text=self._t("ph_search"))
        self.filter_seg.configure(values=[tr_type(lang, v) for v in ("All", "Monthly Bill", "Everyday Expense")])
        self.filter_seg.set(tr_type(lang, self.current_type_filter))

        self.nec_filter_menu.configure(
            values=[tr_necessity(lang, v) for v in ("All Needs/Wants", "Essential", "Unnecessary")]
        )
        self.nec_filter_menu.set(tr_necessity(lang, self.current_necessity_filter))

        self.cat_filter_menu.configure(
            values=[self._t("all_categories")] + [tr_category(lang, c) for c in CATEGORIES]
        )
        self.cat_filter_menu.set(
            self._t("all_categories")
            if self.current_category_filter == "All Categories"
            else tr_category(lang, self.current_category_filter)
        )

        self.sort_menu.configure(
            values=[tr_sort(lang, s) for s in ("Newest Date", "Oldest Date", "Highest Price", "Lowest Price")]
        )
        self.sort_menu.set(tr_sort(lang, self.sort_by))

        self.reset_filters_btn.configure(text=self._t("btn_reset_filters"))
        self.rec_legend_lbl.configure(text=self._t("badge_rec_legend"))

        # Quick Add Extra Income bar
        self.extra_inc_bar_lbl.configure(text=self._t("extra_inc_bar_title"))
        self.extra_inc_amt_entry.configure(placeholder_text=self._t("extra_inc_ph_amount", cur=cur))
        self.extra_inc_comment_entry.configure(placeholder_text=self._t("extra_inc_ph_comment"))
        cur_inc_tag = canon_income_tag(self.extra_inc_tag_menu.get())
        self.extra_inc_tag_menu.configure(values=[tr_income_tag(lang, t) for t in INCOME_TAGS])
        self.extra_inc_tag_menu.set(tr_income_tag(lang, cur_inc_tag if cur_inc_tag in INCOME_TAGS else "Side Income"))
        self.extra_inc_add_btn.configure(
            text=self._t("extra_inc_btn_save" if self.editing_extra_income_id is not None else "extra_inc_btn_add")
        )

        # Tab 2: Recurring Bills
        if self.editing_recurring_id is not None:
            edit_bill = next((b for b in self.recurring_bills if b.get("id") == self.editing_recurring_id), None)
            edit_bdesc = edit_bill["description"] if edit_bill else self.rec_desc_entry.get().strip()
            self.rec_form_header.configure(text=self._t("rec_form_edit", desc=edit_bdesc))
            self.rec_submit_btn.configure(text=self._t("btn_save_rec"))
        else:
            self.rec_form_header.configure(text=self._t("rec_form_add"))
            self.rec_submit_btn.configure(text=self._t("btn_add_rec"))

        self.rec_form_sub_lbl.configure(text=self._t("rec_form_subtitle"))
        self.rec_desc_entry.configure(placeholder_text=self._t("ph_rec_desc"))
        self.rec_price_entry.configure(placeholder_text=self._t("ph_rec_price", cur=cur))
        self.rec_nec_lbl.configure(text=self._t("lbl_necessity"))
        self.rec_group_lbl.configure(text=self._t("lbl_rec_group"))
        self.rec_list_groups_btn.configure(text=self._t("btn_manage_rec_groups"))
        if self._trans_rec_folders_btn is not None:
            self._trans_rec_folders_btn.configure(text=self._t("btn_manage_rec_groups"))
        self.rec_start_lbl.configure(text=self._t("lbl_start_date"))
        self.rec_end_lbl.configure(text=self._t("lbl_end_date"))
        self.rec_start_entry.configure(placeholder_text=self._t("ph_date"))
        self.rec_end_entry.configure(placeholder_text=self._t("ph_ongoing"))
        self.rec_comment_entry.configure(placeholder_text=self._t("ph_comment"))
        self.rec_cancel_btn.configure(text=self._t("btn_cancel_edit"))
        self.rec_sync_btn.configure(text=self._t("btn_sync_rec"))

        cur_rec_cat = canon_category(self.rec_cat_menu.get())
        self.rec_cat_menu.configure(values=[tr_category(lang, c) for c in CATEGORIES])
        self.rec_cat_menu.set(tr_category(lang, cur_rec_cat if cur_rec_cat in CATEGORIES else "Housing"))

        cur_rec_nec = canon_necessity(self.rec_nec_menu.get())
        self.rec_nec_menu.configure(values=[tr_necessity(lang, n) for n in NECESSITY_LEVELS])
        self.rec_nec_menu.set(tr_necessity(lang, cur_rec_nec if cur_rec_nec in NECESSITY_LEVELS else "Essential"))
        self._refresh_rec_group_menu()

        # Tab 3: Impulse Control & Wishlist
        self.cap_hdr_lbl.configure(text=self._t("cap_header"))
        self.want_limit_entry.configure(placeholder_text=self._t("ph_cap"))
        self.want_limit_btn.configure(text=self._t("btn_set_cap"))
        self.mindful_switch.configure(text=self._t("mindful_switch"))
        self.wish_add_hdr_lbl.configure(text=self._t("wish_add_header"))
        self.wish_desc_entry.configure(placeholder_text=self._t("ph_wish_desc"))
        self.wish_price_entry.configure(placeholder_text=self._t("ph_price", cur=cur))
        self.wish_cooldown_lbl.configure(text=self._t("lbl_cooldown"))
        self.wish_add_btn.configure(text=self._t("btn_put_wishlist"))
        self.wish_resist_now_btn.configure(text=self._t("btn_resist_now"))

        cur_wish_cat = canon_category(self.wish_cat_menu.get())
        self.wish_cat_menu.configure(values=[tr_category(lang, c) for c in CATEGORIES])
        self.wish_cat_menu.set(tr_category(lang, cur_wish_cat if cur_wish_cat in CATEGORIES else "Gaming"))

        cur_cd = canon_cooldown(self.wish_cooldown_menu.get())
        self.wish_cooldown_menu.configure(values=[tr_cooldown(lang, h) for h in COOLDOWN_HOURS_ORDER])
        self.wish_cooldown_menu.set(tr_cooldown(lang, cur_cd))

        # Tab 4: Savings Vault & Growth Projections
        self.sav_kpi_total_t.configure(text=self._t("sav_kpi_total"))
        self.sav_kpi_month_t.configure(text=self._t("sav_kpi_month"))
        self.sav_kpi_avg_t.configure(text=self._t("sav_kpi_avg"))
        self.sav_kpi_runway_t.configure(text=self._t("sav_kpi_runway"))
        self.sav_form_hdr.configure(text=self._t("sav_form_title"))
        self.sav_amount_lbl.configure(text=self._t("sav_lbl_amount", cur=cur))
        self.sav_date_lbl.configure(text=self._t("sav_lbl_date"))
        self.sav_amount_entry.configure(placeholder_text=self._t("sav_ph_amount"))
        self.sav_date_entry.configure(placeholder_text=self._t("ph_date"))
        self.sav_quick_lbl.configure(text=self._t("sav_quick_lbl"))
        for qb, q_amt in self._sav_quick_btns:
            qb.configure(text=f"+{cur}{q_amt}")
        self.sav_source_lbl.configure(text=self._t("sav_lbl_bucket"))
        self.sav_note_lbl.configure(text=self._t("sav_lbl_note"))
        self.sav_note_entry.configure(placeholder_text=self._t("sav_ph_note"))
        cur_src = canon_savings_source(self.sav_source_menu.get())
        self.sav_source_menu.configure(values=[tr_savings_source(lang, s) for s in SAVINGS_SOURCES])
        self.sav_source_menu.set(tr_savings_source(lang, cur_src if cur_src in SAVINGS_SOURCES else "General"))
        self.sav_deposit_btn.configure(text=self._t("sav_btn_deposit"))
        self.sav_withdraw_btn.configure(text=self._t("sav_btn_withdraw"))
        self.sav_goal_hdr.configure(text=self._t("sav_goal_title"))
        self.sav_goal_entry.configure(placeholder_text=self._t("sav_goal_ph"))
        self.sav_goal_set_btn.configure(text=self._t("sav_goal_set_btn"))
        self.sav_goal_clear_btn.configure(text=self._t("sav_goal_clear_btn"))
        self.sav_history_hdr.configure(text=self._t("sav_history_title"))
        self.sav_charts_hdr.configure(text=self._t("sav_charts_title"))
        self.sav_horizon_seg.configure(values=[self._t("sav_proj_yr_short", y=y) for y in SAVINGS_HORIZONS])
        self.sav_horizon_seg.set(self._t("sav_proj_yr_short", y=self.savings_proj_years))
        self.sav_proj_monthly_lbl.configure(text=self._t("sav_proj_monthly", cur=cur))
        self.sav_proj_auto_btn.configure(text=self._t("sav_proj_auto_btn"))
        self.sav_proj_boost_lbl.configure(text=self._t("sav_proj_boost", cur=cur))
        self.sav_proj_apy_lbl.configure(text=self._t("sav_proj_apy"))

        # Tab 5: Analytics & Smart Insights
        self.analytics_scope_seg.configure(values=[self._t("ana_scope_month"), self._t("ana_scope_year")])
        self.analytics_scope_seg.set(
            self._t("ana_scope_year") if self.analytics_scope == "year" else self._t("ana_scope_month")
        )
        self.ana_yr_inc_title.configure(text=self._t("ana_yr_kpi_income"))
        self.ana_yr_spent_title.configure(text=self._t("ana_yr_kpi_spent"))
        self.ana_yr_net_title.configure(text=self._t("ana_yr_kpi_net"))
        if self.analytics_scope == "month":
            self.insights_hdr_lbl.configure(text=self._t("insights_header"))
            for title_lbl, key in self.insight_title_labels:
                title_lbl.configure(text=self._t(key))

        # Invalidate caches & refresh all dynamic views
        self._kpi_cache.clear()
        self._last_analytics_sig = None
        self._last_savings_chart_sig = None
        self._refresh_month_selector()
        self._apply_view_mode_ui_state()
        self.render_presets_bar()
        self.render_wishlist_preset_bar()
        self.refresh_ui()

    # --- First-Start Onboarding ---
    def _maybe_open_onboarding(self):
        if self.onboarding_completed:
            return
        if self._onboarding_dialog is not None and self._onboarding_dialog.winfo_exists():
            return
        self._onboarding_dialog = FirstStartOnboardingDialog(self)

    def complete_onboarding(
        self,
        remaining_money,
        initial_savings=0.0,
        monthly_salary=0.0,
        salary_day=DEFAULT_SALARY_DAY,
        currency=None,
        language=None,
    ):
        """Apply first-start setup: partial first period from today until day before next payday."""
        self._onboarding_dialog = None
        today = date.today()
        lang_changed = False
        if currency in CURRENCIES:
            self.currency = currency
        if language is not None:
            new_lang = normalize_lang(language)
            if new_lang != self.language:
                self.language = new_lang
                lang_changed = True

        sd = _normalize_salary_day(salary_day)
        self.salary_day = sd

        first_start = today
        first_next = _next_payday_after(today, sd)
        first_end = first_next - timedelta(days=1)
        first_key = (
            first_start.strftime("%Y-%m")
            if (sd == 1 and first_start.day == 1)
            else first_start.isoformat()
        )

        # Remove any empty placeholder period file if period key changed
        old_key = self.current_month
        if old_key and old_key != first_key:
            old_path = self.get_month_file_path(old_key)
            if os.path.exists(old_path):
                try:
                    with open(old_path, "r", encoding="utf-8") as f:
                        old_data = json.load(f)
                    if (
                        isinstance(old_data, dict)
                        and not old_data.get("entries")
                        and not old_data.get("extra_incomes")
                        and not old_data.get("resisted")
                    ):
                        os.remove(old_path)
                        self._period_bounds_cache.pop(old_key, None)
                except (OSError, json.JSONDecodeError):
                    pass

        self.view_mode = False
        self.viewed_file_path = None
        self.current_month = first_key
        self.active_display_month = first_key
        self.last_active_month = first_key
        self.period_start = first_start
        self.period_end = first_end
        self.display_planned_next_payday = first_next
        self.active_period_start = first_start.isoformat()
        self.active_period_end = first_end.isoformat()
        self.planned_next_payday = first_next.isoformat()
        self._period_bounds_cache[first_key] = (first_start, first_end)

        self.salary = round(max(0.0, float(remaining_money or 0.0)), 2)
        self.default_salary = round(max(0.0, float(monthly_salary or 0.0)), 2)
        self.carryover = 0.0
        self.is_initial_period = True
        if self.work_hours_mode == "auto":
            self.work_hours_per_month = _calc_auto_work_hours(self.get_workday_month())

        sav_amt = round(max(0.0, float(initial_savings or 0.0)), 2)
        if sav_amt > 0:
            self.savings_entries.insert(
                0,
                {
                    "id": _next_id(self.savings_entries),
                    "date": today.isoformat(),
                    "type": "deposit",
                    "amount": sav_amt,
                    "source": "General",
                    "note": self._t("onboard_initial_savings_note"),
                    "period_key": first_key,
                    "is_initial": True,
                },
            )

        self.onboarding_completed = True
        self.save_current_month()
        self.save_config()
        self.sync_recurring_bills_for_current_month()
        if lang_changed:
            self.apply_language()
        else:
            self._refresh_month_selector()
            self._sync_inputs_from_state()
            self.refresh_ui()
        next_str = format_short_date(self.language, first_next, include_year=True)
        self._show_toast(self._t("toast_onboard_done", next_date=next_str), kind="ok", duration_ms=4200)

    def skip_onboarding(self, currency=None, language=None):
        """Mark first-start onboarding done without modifying the default period."""
        self._onboarding_dialog = None
        lang_changed = False
        if currency in CURRENCIES:
            self.currency = currency
        if language is not None:
            new_lang = normalize_lang(language)
            if new_lang != self.language:
                self.language = new_lang
                lang_changed = True
        self.onboarding_completed = True
        self.save_current_month()
        self.save_config()
        self.sync_recurring_bills_for_current_month()
        if lang_changed:
            self.apply_language()
        else:
            self._refresh_month_selector()
            self._sync_inputs_from_state()
            self.refresh_ui()

    # --- Settings & Export Actions ---
    def open_settings_dialog(self):
        if self._settings_dialog is not None and self._settings_dialog.winfo_exists():
            try:
                self._settings_dialog.lift()
                self._settings_dialog.focus_force()
            except Exception:
                pass
            return
        self._settings_dialog = SettingsDialog(self)

    def update_salary(self, raw_value=None, parent=None):
        if self.view_mode:
            return False
        if raw_value is None:
            if self._settings_dialog is not None and self._settings_dialog.winfo_exists():
                raw_value = self._settings_dialog.salary_entry.get()
            else:
                return False
        raw = str(raw_value).strip().replace(",", ".")
        if not raw:
            self.salary = 0.0
            if not (self.is_initial_period and self.default_salary > 0):
                self.default_salary = 0.0
            self.carryover = 0.0
            self._sync_inputs_from_state()
            self.save_current_month()
            self.save_config()
            self.refresh_ui()
            return True

        try:
            val = float(raw)
            if val < 0:
                raise ValueError
            new_val = round(val, 2)
            if abs(new_val - round(self.salary, 2)) < 0.01:
                return True
            self.salary = new_val
            if not (self.is_initial_period and self.default_salary > 0):
                self.default_salary = self.salary
            self.carryover = 0.0
            self._sync_inputs_from_state()
            self.save_current_month()
            self.save_config()
            self.refresh_ui()
            self._show_toast(self._t("toast_salary_set", cur=self.currency, amount=f"{self.salary:,.2f}"))
            return True
        except ValueError:
            messagebox.showwarning(
                self._t("dlg_invalid_salary_title"),
                self._t("dlg_invalid_salary_msg"),
                parent=parent or self,
            )
            return False

    def set_salary_day(self, day):
        """Set payday day-of-month (1–31) and adjust active period bounds cleanly without overlap."""
        sd = _normalize_salary_day(day)
        self.salary_day = sd
        if self.view_mode:
            self.save_config()
            return self.period_start, self.period_end, self.display_planned_next_payday

        today = date.today()
        cand1 = _clamped_payday(today.year, today.month, sd)
        cand2 = _add_months_payday(date(today.year, today.month, 1), 1, sd)

        if cand1 > today and (
            self.is_initial_period
            or (cand1 - self.period_start).days >= 7
            or self.period_start == date(today.year, today.month, 1)
        ):
            new_next = cand1
        else:
            new_next = cand2

        new_end = new_next - timedelta(days=1)
        new_start = self.period_start

        if (
            sd > 1
            and self.period_start == date(today.year, today.month, 1)
            and cand1 <= today
        ):
            has_earlier = any(
                (_parse_iso_date(str(e.get("date", ""))) or cand1) < cand1
                for e in self.entries
                if e.get("recurring_id") is None
            )
            if not has_earlier:
                new_start = cand1

        if new_end < new_start:
            new_next = _add_months_payday(new_start, 1, sd)
            new_end = new_next - timedelta(days=1)

        self.period_start = new_start
        self.period_end = new_end
        self.display_planned_next_payday = new_next
        self.active_period_start = new_start.isoformat()
        self.active_period_end = new_end.isoformat()
        self.planned_next_payday = new_next.isoformat()
        self._period_bounds_cache[self.current_month] = (new_start, new_end)

        if self.work_hours_mode == "auto":
            self.work_hours_per_month = _calc_auto_work_hours(self.get_workday_month())

        self.save_current_month()
        self.save_config()
        self.sync_recurring_bills_for_current_month()
        self._refresh_month_selector()
        self._sync_inputs_from_state()
        self.refresh_ui()
        self._show_toast(
            self._t("toast_salary_day_set", day=sd, range=self.format_period(compact=True)),
            kind="info",
        )
        return new_start, new_end, new_next

    def preview_early_payday(self, early_date_str):
        """Validate an early payday date and compute exact close/start bounds without mutating state."""
        if self.view_mode:
            return False, self._t("toast_save_blocked_view")
        early_dt = _parse_iso_date((early_date_str or "").strip())
        if early_dt is None:
            return False, self._t("dlg_early_invalid_date")

        cur_start = self.period_start
        cur_next = self.display_planned_next_payday
        same_day_initial = bool(self.is_initial_period and early_dt == cur_start)
        if early_dt < cur_start or (early_dt == cur_start and not same_day_initial):
            return False, self._t("dlg_early_too_early", start=cur_start.isoformat())
        if early_dt > cur_next:
            return False, self._t("dlg_early_too_late", planned=cur_next.isoformat())

        new_start = early_dt
        if self.is_initial_period:
            cand_next = _next_payday_after(early_dt, self.salary_day)
            if (cand_next - early_dt).days < 14:
                new_planned_next = _add_months_payday(cand_next, 1, self.salary_day)
            else:
                new_planned_next = cand_next
        else:
            new_planned_next = _add_months_payday(cur_next, 1, self.salary_day)
        new_end = new_planned_next - timedelta(days=1)

        if same_day_initial:
            close_end = cur_start
            moved_count = 0
            carryover = round(max(0.0, float(self.salary) + self.carryover), 2)
            new_salary = round(self.default_salary, 2)
        else:
            close_end = early_dt - timedelta(days=1)
            moved_count = 0
            stay_spent = 0.0
            for e in self.entries:
                e_dt = _parse_iso_date(str(e.get("date", "")))
                if e.get("recurring_id") is None and e_dt is not None and e_dt >= early_dt:
                    moved_count += 1
                else:
                    stay_spent += float(e.get("price", 0.0) or 0.0)
            stay_extra = 0.0
            for inc in self.extra_incomes:
                inc_dt = _parse_iso_date(str(inc.get("date", "")))
                if inc_dt is not None and inc_dt >= early_dt:
                    moved_count += 1
                else:
                    stay_extra += float(inc.get("amount", 0.0) or 0.0)
            carryover = round(max(0.0, float(self.salary) + self.carryover + stay_extra - stay_spent), 2)
            new_salary = round(self.default_salary, 2)

        return True, {
            "early_date": early_dt,
            "close_end": close_end,
            "new_start": new_start,
            "new_end": new_end,
            "new_planned_next": new_planned_next,
            "old_range": _format_period_label(cur_start, close_end, lang=self.language, compact=False),
            "new_range": _format_period_label(new_start, new_end, lang=self.language, compact=False),
            "old_range_compact": _format_period_label(cur_start, close_end, lang=self.language, compact=True),
            "new_range_compact": _format_period_label(new_start, new_end, lang=self.language, compact=True),
            "moved_count": moved_count,
            "carryover": carryover,
            "new_salary": new_salary,
            "same_day_initial": same_day_initial,
        }

    def trigger_early_payday(self, early_date_str, parent=None):
        """Close current period on (early_date - 1) and open the new period from early_date to (next_payday - 1)."""
        ok, info = self.preview_early_payday(early_date_str)
        if not ok or not isinstance(info, dict):
            messagebox.showwarning(
                self._t("dlg_early_invalid_title"),
                str(info),
                parent=parent or self,
            )
            return False

        early_dt = info["early_date"]
        close_end = info["close_end"]
        new_start = info["new_start"]
        new_end = info["new_end"]
        new_planned_next = info["new_planned_next"]

        if info.get("same_day_initial"):
            old_key = self.current_month
            old_path = self.get_month_file_path(old_key)
            is_early = new_start.day != self.salary_day
            new_key = _period_key_for_start(new_start, self.salary_day, is_early=is_early)

            self.is_initial_period = False
            self.carryover = float(info["carryover"])
            self.salary = float(info["new_salary"])
            self.period_start = new_start
            self.period_end = new_end
            self.display_planned_next_payday = new_planned_next
            self.current_month = new_key
            self.active_display_month = new_key
            self.last_active_month = new_key
            self.active_period_start = new_start.isoformat()
            self.active_period_end = new_end.isoformat()
            self.planned_next_payday = new_planned_next.isoformat()
            if self.work_hours_mode == "auto":
                self.work_hours_per_month = _calc_auto_work_hours(self.get_workday_month())
            if new_key != old_key:
                self._period_bounds_cache.pop(old_key, None)
                if os.path.exists(old_path):
                    try:
                        os.remove(old_path)
                    except OSError:
                        pass
            self._period_bounds_cache[new_key] = (new_start, new_end)
            self.save_current_month()
            self.save_config()
            self.sync_recurring_bills_for_current_month()
            self._refresh_month_selector()
            self._sync_inputs_from_state()
            self.refresh_ui()
            toast_txt = self._t("toast_early_payday_initial_done", new=info["new_range_compact"])
            if self.carryover > 0:
                toast_txt += self._t(
                    "toast_carryover_suffix", cur=self.currency, carryover=f"{self.carryover:,.2f}"
                )
            self._show_toast(toast_txt, kind="ok", duration_ms=3600)
            return True

        stay_entries = []
        moved_entries = []
        for e in self.entries:
            e_dt = _parse_iso_date(str(e.get("date", "")))
            if e.get("recurring_id") is None and e_dt is not None and e_dt >= early_dt:
                moved_entries.append(e)
            else:
                stay_entries.append(e)
        self.entries = stay_entries

        stay_extra_incomes = []
        moved_extra_incomes = []
        for inc in self.extra_incomes:
            inc_dt = _parse_iso_date(str(inc.get("date", "")))
            if inc_dt is not None and inc_dt >= early_dt:
                moved_extra_incomes.append(inc)
            else:
                stay_extra_incomes.append(inc)
        self.extra_incomes = stay_extra_incomes

        stay_resisted = []
        moved_resisted = []
        for r in self.resisted:
            r_dt = _parse_iso_date(str(r.get("date", "")))
            if r_dt is not None and r_dt >= early_dt:
                moved_resisted.append(r)
            else:
                stay_resisted.append(r)
        self.resisted = stay_resisted

        old_key = self.current_month
        is_early = early_dt < self.display_planned_next_payday
        new_key = _period_key_for_start(new_start, self.salary_day, is_early=is_early)
        if new_key == old_key:
            new_key = new_start.isoformat()

        self._rollover_month(
            old_month=old_key,
            new_month=new_key,
            live_rollover=True,
            old_end_date=close_end,
            new_start_date=new_start,
            new_end_date=new_end,
            new_planned_next=new_planned_next,
            moved_entries=moved_entries,
            moved_resisted=moved_resisted,
            moved_extra_incomes=moved_extra_incomes,
        )
        self.current_month = new_key
        self.load_month_live(self.current_month)
        self.sync_recurring_bills_for_current_month()
        self._refresh_month_selector()
        self._sync_inputs_from_state()
        self.refresh_ui()
        toast_txt = self._t(
            "toast_early_payday_done", old=info["old_range_compact"], new=info["new_range_compact"]
        )
        if self.carryover > 0:
            toast_txt += self._t(
                "toast_carryover_suffix", cur=self.currency, carryover=f"{self.carryover:,.2f}"
            )
        self._show_toast(toast_txt, kind="ok", duration_ms=3600)
        return True

    def trigger_salary_today(self):
        """One-click top-ribbon action: mark today as payday, close current period on yesterday, start new period."""
        if self.view_mode:
            self._show_toast(self._t("toast_save_blocked_view"), kind="warn", duration_ms=2600)
            return False
        today_str = date.today().isoformat()
        ok, info = self.preview_early_payday(today_str)
        if not ok or not isinstance(info, dict):
            messagebox.showwarning(
                self._t("dlg_early_invalid_title"),
                str(info),
                parent=self,
            )
            return False
        if info.get("same_day_initial"):
            msg = self._t(
                "dlg_early_confirm_initial_same_day",
                new_range=info["new_range"],
                next_payday=format_short_date(self.language, info["new_planned_next"], include_year=True),
            )
        else:
            msg = self._t(
                "dlg_early_confirm_msg",
                close_end=format_short_date(self.language, info["close_end"], include_year=True),
                old_range=info["old_range"],
                new_range=info["new_range"],
                next_payday=format_short_date(self.language, info["new_planned_next"], include_year=True),
            )
        if info["moved_count"] > 0:
            msg += self._t(
                "dlg_early_confirm_moved",
                count=info["moved_count"],
                early_date=info["early_date"].isoformat(),
            )
        if info.get("carryover", 0.0) > 0:
            msg += self._t(
                "dlg_early_confirm_carryover",
                cur=self.currency,
                carryover=f"{info['carryover']:,.2f}",
                new_salary=f"{info['new_salary']:,.2f}",
            )
        if not messagebox.askyesno(self._t("dlg_early_confirm_title"), msg, parent=self):
            return False
        return self.trigger_early_payday(today_str, parent=self)

    def set_work_hours_mode(self, mode):
        """Switch monthly work hours between 'auto' (Mon–Fri * 8h) and 'manual'."""
        if self.view_mode or mode not in WORK_HOURS_MODES:
            return False
        self.work_hours_mode = mode
        if mode == "auto":
            days = _count_month_workdays(self.get_workday_month())
            self.work_hours_per_month = float(days * WORK_HOURS_PER_DAY)
            self._sync_inputs_from_state()
            self.save_current_month()
            self.save_config()
            self.refresh_ui()
            self._show_toast(
                self._t("toast_work_hours_auto", hours=_format_hours(self.work_hours_per_month), days=days),
                kind="info",
            )
        else:
            self.work_hours_per_month = (
                self.default_work_hours if self.default_work_hours > 0 else WORK_HOURS_PER_MONTH
            )
            self._sync_inputs_from_state()
            self.save_current_month()
            self.save_config()
            self.refresh_ui()
        return True

    def update_work_hours(self, raw_value=None, parent=None):
        if self.view_mode:
            return False
        if raw_value is None:
            if self._settings_dialog is not None and self._settings_dialog.winfo_exists():
                raw_value = self._settings_dialog.work_hours_entry.get()
            else:
                return False
        raw = str(raw_value).strip().replace(",", ".")
        if not raw:
            self.work_hours_mode = "manual"
            self.work_hours_per_month = WORK_HOURS_PER_MONTH
            self.default_work_hours = WORK_HOURS_PER_MONTH
            self._sync_inputs_from_state()
            self.save_current_month()
            self.save_config()
            self.refresh_ui()
            self._show_toast(
                self._t("toast_work_hours_reset", hours=_format_hours(self.work_hours_per_month)),
                kind="info",
            )
            return True

        try:
            val = float(raw)
            if val <= 0 or val > 744:
                raise ValueError
            self.work_hours_mode = "manual"
            self.work_hours_per_month = round(val, 2)
            self.default_work_hours = self.work_hours_per_month
            self._sync_inputs_from_state()
            self.save_current_month()
            self.save_config()
            self.refresh_ui()
            self._show_toast(
                self._t("toast_work_hours_set", hours=_format_hours(self.work_hours_per_month))
            )
            return True
        except ValueError:
            messagebox.showwarning(
                self._t("dlg_invalid_hours_title"),
                self._t("dlg_invalid_hours_msg"),
                parent=parent or self,
            )
            return False

    def update_want_limit(self):
        if self.view_mode:
            return
        raw = self.want_limit_entry.get().strip().replace(",", ".")
        if not raw:
            self.want_limit = 0.0
            self.default_want_limit = 0.0
            self.save_current_month()
            self.save_config()
            self.refresh_ui()
            self._show_toast(self._t("toast_cap_cleared"), kind="info")
            return

        try:
            val = float(raw)
            if val < 0:
                raise ValueError
            self.want_limit = round(val, 2)
            self.default_want_limit = self.want_limit
            self.save_current_month()
            self.save_config()
            self.refresh_ui()
            self._show_toast(self._t("toast_cap_set", cur=self.currency, amount=f"{self.want_limit:,.2f}"))
        except ValueError:
            messagebox.showwarning(self._t("dlg_invalid_limit_title"), self._t("dlg_invalid_limit_msg"))

    def toggle_mindful_check(self):
        if self.view_mode:
            return
        self.mindful_check = bool(self.mindful_switch.get())
        self.save_config()
        toast_key = "toast_mindful_on" if self.mindful_check else "toast_mindful_off"
        self._show_toast(self._t(toast_key), kind="info", duration_ms=2200)

    def change_currency(self, new_currency):
        if self.view_mode:
            return
        self.currency = new_currency
        self.price_entry.configure(placeholder_text=self._t("ph_price", cur=self.currency))
        self.extra_inc_amt_entry.configure(placeholder_text=self._t("extra_inc_ph_amount", cur=self.currency))
        self.wish_price_entry.configure(placeholder_text=self._t("ph_price", cur=self.currency))
        self.rec_price_entry.configure(placeholder_text=self._t("ph_rec_price", cur=self.currency))
        self.sav_amount_lbl.configure(text=self._t("sav_lbl_amount", cur=self.currency))
        self.sav_proj_monthly_lbl.configure(text=self._t("sav_proj_monthly", cur=self.currency))
        self.sav_proj_boost_lbl.configure(text=self._t("sav_proj_boost", cur=self.currency))
        for qb, q_amt in self._sav_quick_btns:
            qb.configure(text=f"+{self.currency}{q_amt}")
        self._last_savings_chart_sig = None
        self.save_current_month()
        self.save_config()
        self.render_presets_bar()
        self.render_wishlist_preset_bar()
        self.refresh_ui()
        self._show_toast(self._t("toast_currency_set", cur=new_currency), kind="info", duration_ms=2200)

    def _restore_settings_dialog(self):
        if self._settings_dialog is not None:
            try:
                if self._settings_dialog.winfo_exists():
                    self._settings_dialog._ensure_visible()
            except Exception:
                pass

    def _effective_appearance_mode(self):
        if self.theme_mode in ("Light", "Dark"):
            return self.theme_mode
        try:
            cur = ctk.get_appearance_mode()
            if cur in ("Light", "Dark"):
                return cur
        except Exception:
            pass
        return "Dark"

    def change_theme(self, new_theme):
        canon = canon_theme(new_theme)
        prev_mode = self.theme_mode
        self.theme_mode = canon
        if prev_mode != canon or (canon in ("Dark", "Light") and ctk.get_appearance_mode() != canon):
            ctk.set_appearance_mode(canon)
        self._refresh_all_window_titlebars()
        self.save_config()
        if self._settings_dialog is not None and self._settings_dialog.winfo_exists():
            self._settings_dialog.refresh_theme_selection()
            self.after(20, self._restore_settings_dialog)
        self._dirty_tabs["analytics"] = True
        self._dirty_tabs["savings"] = True
        self._last_analytics_sig = None
        self._last_savings_chart_sig = None
        if self._theme_after_id is not None:
            try:
                self.after_cancel(self._theme_after_id)
            except Exception:
                pass
        self._theme_after_id = self.after(140, self._apply_theme_deferred)

    def change_color_theme(self, theme_key, appearance_mode=None, apply_default_appearance=False):
        if theme_key not in COLOR_THEMES:
            return
        prev_mode = self.theme_mode
        if appearance_mode in ("Light", "Dark"):
            target_mode = appearance_mode
        elif apply_default_appearance:
            target_mode = COLOR_THEMES[theme_key]["default_appearance"]
        else:
            target_mode = self._effective_appearance_mode()

        needs_palette = theme_key != self.color_theme
        needs_appearance = prev_mode != target_mode or (
            target_mode in ("Light", "Dark") and ctk.get_appearance_mode() != target_mode
        )
        if not needs_palette and not needs_appearance:
            if self._settings_dialog is not None and self._settings_dialog.winfo_exists():
                self._settings_dialog.refresh_theme_selection()
            return

        dlg = self._settings_dialog if (self._settings_dialog is not None and self._settings_dialog.winfo_exists()) else None
        self.theme_mode = target_mode
        if not needs_palette:
            if needs_appearance:
                ctk.set_appearance_mode(self.theme_mode)
            self._refresh_all_window_titlebars()
            if dlg is not None:
                dlg.refresh_theme_selection()
            self._update_paned_colors()
            self.save_config()
            if dlg is not None:
                self.after(20, self._restore_settings_dialog)
            self._dirty_tabs["analytics"] = True
            self._dirty_tabs["savings"] = True
            self._last_analytics_sig = None
            self._last_savings_chart_sig = None
            if self._theme_after_id is not None:
                try:
                    self.after_cancel(self._theme_after_id)
                except Exception:
                    pass
            self._theme_after_id = self.after(140, self._apply_theme_deferred)
            mode_disp = tr_theme(self.language, self._effective_appearance_mode())
            self._show_toast(
                self._t("toast_theme_changed", theme=f"{self._t(COLOR_THEMES[theme_key]['label_key'])} ({mode_disp})"),
                kind="info",
                duration_ms=2200,
            )
            return

        old_palette = copy.deepcopy(UI_THEME)
        new_palette = COLOR_THEMES[theme_key]["palette"]
        self.color_theme = theme_key
        UI_THEME.clear()
        UI_THEME.update(new_palette)

        if needs_appearance:
            ctk.set_appearance_mode(self.theme_mode)
        self._refresh_all_window_titlebars()

        # Retheme chrome, active tab visible rows, and open dialogs immediately;
        # defer inactive tabs until visited and off-screen pooled rows to background chunks.
        active_key = self._active_tab_key()
        tab_frames = self._tab_frame_map()
        skip_ids = set(self._pending_row_retheme.keys())
        for k, tframe in tab_frames.items():
            if k != active_key:
                skip_ids.add(id(tframe))
                self._pending_tab_retheme.setdefault(k, old_palette)

        active_pending_old = self._pending_tab_retheme.pop(active_key, None)
        active_base_old = active_pending_old if active_pending_old is not None else old_palette
        for pool, batch in self._tab_row_pools_with_batch(active_key):
            # Visible rows: if previously deferred, flush from their exact earlier palette now
            for slot in pool[:batch]:
                f = slot["frame"]
                fid = id(f)
                prev_entry = self._pending_row_retheme.pop(fid, None)
                if prev_entry is not None:
                    _retheme_widget_tree(f, prev_entry[1], new_palette)
                    skip_ids.add(fid)
            # Off-screen pooled rows: defer to background chunks
            for slot in pool[batch:]:
                f = slot["frame"]
                fid = id(f)
                self._pending_row_retheme.setdefault(fid, (f, active_base_old))
                skip_ids.add(fid)

        if active_pending_old is not None and active_key in tab_frames:
            skip_ids.add(id(tab_frames[active_key]))
            _retheme_widget_tree(tab_frames[active_key], active_pending_old, new_palette, skip_roots=skip_ids)

        # _retheme_widget_tree traverses SettingsDialog too since it is a Tk child of self
        _retheme_widget_tree(self, old_palette, new_palette, skip_roots=skip_ids)
        if self._pending_row_retheme:
            self._schedule_row_retheme_flush()
        if dlg is not None:
            dlg.refresh_theme_selection()

        # Invalidate cached row styles and re-render dynamic views with new palette
        self._default_row_style = None
        for slot in self._trans_row_pool:
            slot["row_style"] = None
            slot["sig"] = None
            slot["nec_is_want"] = None
            slot["type_kind"] = None
            slot["paid_key"] = None
        for slot in self._trans_group_header_pool:
            slot["sig"] = None
        for slot in self._rec_group_header_pool:
            slot["sig"] = None
        for slot in self._rec_row_pool:
            slot["sig"] = None
        for slot in self._wish_row_pool:
            slot["sig"] = None
            slot["meta_color"] = None
        for slot in self._res_row_pool:
            slot["sig"] = None
        for slot in self._savings_row_pool:
            slot["sig"] = None

        self._kpi_cache.clear()
        self._dirty_tabs = {
            "trans": True,
            "recurring": True,
            "impulse": True,
            "savings": True,
            "analytics": True,
        }
        self._last_analytics_sig = None
        self._last_savings_chart_sig = None
        self.render_presets_bar()
        if active_key == "impulse":
            self._wishlist_presets_dirty = False
            self.render_wishlist_preset_bar()
        else:
            self._wishlist_presets_dirty = True
        self._update_paned_colors()
        self.refresh_ui()

        self.save_config()
        if dlg is not None:
            self.after(20, self._restore_settings_dialog)
        if self._theme_after_id is not None:
            try:
                self.after_cancel(self._theme_after_id)
            except Exception:
                pass
        self._theme_after_id = self.after(140, self._apply_theme_deferred)
        mode_disp = tr_theme(self.language, self._effective_appearance_mode())
        self._show_toast(
            self._t("toast_theme_changed", theme=f"{self._t(COLOR_THEMES[theme_key]['label_key'])} ({mode_disp})"),
            kind="info",
            duration_ms=2200,
        )

    def _apply_theme_deferred(self):
        self._theme_after_id = None
        self._update_paned_colors()
        self._refresh_all_window_titlebars()
        active = self._active_tab_key()
        if active == "analytics":
            self.draw_analytics_charts()
        elif active == "savings":
            self.render_savings_tab()

    def export_csv(self):
        if not self.entries:
            messagebox.showinfo(self._t("dlg_export_title"), self._t("dlg_export_empty"))
            return

        file_path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[
                (self._t("dlg_csv_files"), "*.csv"),
                (self._t("dlg_all_files"), "*.*"),
            ],
            initialfile=f"budget_{self.active_display_month}.csv",
        )
        if not file_path:
            return

        try:
            with open(file_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow([
                    self._t("csv_id"),
                    self._t("csv_date"),
                    self._t("csv_desc"),
                    self._t("csv_cat"),
                    self._t("csv_type"),
                    self._t("csv_nec"),
                    self._t("csv_price", cur=self.currency),
                    self._t("csv_comment"),
                ])
                for item in self.entries:
                    writer.writerow([
                        item.get("id", ""),
                        item.get("date", ""),
                        item.get("description", ""),
                        tr_category(self.language, item.get("category", "")),
                        tr_type(self.language, item.get("type", "")),
                        tr_necessity(self.language, item.get("necessity", "Essential")),
                        item.get("price", 0.0),
                        item.get("comment", ""),
                    ])
            messagebox.showinfo(
                self._t("dlg_export_done_title"),
                self._t("dlg_export_done_msg", count=len(self.entries), path=file_path),
            )
        except Exception as err:
            messagebox.showerror(self._t("dlg_export_fail_title"), self._t("dlg_export_fail_msg", err=err))

    # --- Preset Actions ---
    def open_preset_manager(self):
        if self.view_mode:
            return
        PresetManagerDialog(self, self)

    def apply_preset_to_form(self, preset):
        if self.view_mode:
            return
        if self.editing_entry_id is not None:
            self.cancel_edit()

        self.desc_entry.delete(0, "end")
        self.desc_entry.insert(0, preset.get("description", ""))

        self.price_entry.delete(0, "end")
        price_val = float(preset.get("price", 0.0))
        if price_val > 0:
            self.price_entry.insert(0, f"{price_val:.2f}")

        cat = preset.get("category", "Other")
        self.category_menu.set(tr_category(self.language, cat if cat in CATEGORIES else "Other"))
        self.type_menu.set(tr_type(self.language, preset.get("type", "Everyday Expense")))
        self.necessity_menu.set(tr_necessity(self.language, preset.get("necessity", "Unnecessary")))

        self.price_entry.focus()
        self.price_entry.select_range(0, "end")
        self._show_toast(
            self._t("toast_preset_loaded", desc=preset.get("description", "")),
            kind="info",
            duration_ms=2200,
        )

    def save_current_form_as_preset(self):
        if self.view_mode:
            return
        desc = self.desc_entry.get().strip()
        raw_price = self.price_entry.get().strip().replace(",", ".")

        if not desc:
            messagebox.showwarning(self._t("dlg_missing_desc_title"), self._t("dlg_missing_desc_preset"))
            return

        price = 0.0
        if raw_price:
            try:
                price = float(raw_price)
                if price < 0:
                    raise ValueError
            except ValueError:
                messagebox.showwarning(self._t("dlg_invalid_price_title"), self._t("dlg_invalid_price_nonneg"))
                return

        new_preset = {
            "id": _next_id(self.presets),
            "label": f"⭐ {desc[:20]}",
            "description": desc,
            "price": round(price, 2),
            "category": canon_category(self.category_menu.get()),
            "type": canon_type(self.type_menu.get()),
            "necessity": canon_necessity(self.necessity_menu.get()),
        }
        self.presets.append(new_preset)
        self.save_config()
        self.render_presets_bar()
        self.render_wishlist_preset_bar()
        self._show_toast(self._t("toast_preset_saved", desc=desc))

    # --- Entry CRUD ---
    def add_or_update_entry(self):
        if self.view_mode:
            return
        desc = self.desc_entry.get().strip()
        raw_price = self.price_entry.get().strip().replace(",", ".")
        entry_date = self.date_entry.get().strip() or date.today().isoformat()
        comment = self.comment_entry.get().strip()
        category = canon_category(self.category_menu.get())
        entry_type = canon_type(self.type_menu.get())
        necessity = canon_necessity(self.necessity_menu.get())

        if not desc:
            messagebox.showwarning(self._t("dlg_missing_desc_title"), self._t("dlg_missing_desc_entry"))
            return

        if not _validate_iso_date(entry_date):
            messagebox.showwarning(self._t("dlg_invalid_date_title"), self._t("dlg_invalid_date_msg"))
            return

        try:
            price = float(raw_price)
            if price <= 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning(self._t("dlg_invalid_price_title"), self._t("dlg_invalid_price_pos"))
            return

        price = round(price, 2)

        if self.editing_entry_id is not None:
            target_item = next((i for i in self.entries if i.get("id") == self.editing_entry_id), None)
            if (
                target_item is not None
                and entry_type != "Monthly Bill"
                and price > float(target_item.get("price", 0.0))
            ):
                if not self._confirm_daily_budget_check(desc, price, exclude_entry_id=self.editing_entry_id):
                    return
            for item in self.entries:
                if item.get("id") == self.editing_entry_id:
                    item["description"] = desc
                    item["price"] = price
                    item["category"] = category
                    item["type"] = entry_type
                    item["necessity"] = necessity
                    item["date"] = entry_date
                    item["comment"] = comment
                    break
            self.cancel_edit()
            self.save_current_month()
            self.refresh_ui(dirty=("trans", "analytics"))
            self._show_toast(
                self._t("toast_entry_updated", desc=desc, cur=self.currency, price=f"{price:,.2f}")
            )
            return

        # Mindful pause check for new Unnecessary (Want) purchases
        if necessity == "Unnecessary" and self.mindful_check:
            want_spent = sum(e["price"] for e in self.entries if e.get("necessity") == "Unnecessary")
            rate_salary = self.default_salary if (self.is_initial_period and self.default_salary > 0) else self.salary
            dlg = MindfulCheckDialog(
                self,
                desc=desc,
                price=price,
                category=category,
                currency=self.currency,
                salary=rate_salary,
                want_spent=want_spent,
                want_limit=self.want_limit,
                lang=self.language,
                work_hours_per_month=self.work_hours_per_month,
            )
            self.wait_window(dlg)
            if dlg.result == "cancel":
                return
            elif dlg.result == "wishlist":
                self.add_to_wishlist(desc, price, category, cooldown_hours=48)
                self._clear_entry_form()
                self._show_toast(self._t("toast_wish_48h", desc=desc), kind="info")
                return
            elif dlg.result == "resisted":
                self.record_resisted_purchase(desc, price, category)
                self._clear_entry_form()
                self._show_toast(
                    self._t("toast_resisted", desc=desc, cur=self.currency, price=f"{price:,.2f}")
                )
                return

        if entry_type != "Monthly Bill":
            if not self._confirm_daily_budget_check(desc, price):
                return

        self._commit_new_entry(desc, price, category, entry_type, necessity, entry_date, comment=comment)
        self._clear_entry_form()

    def _calculate_daily_budget(self, exclude_entry_id=None):
        """Calculate spendable amount per remaining day: (effective income - all monthly bills - other spending) / days left."""
        bills_total = 0.0
        other_total = 0.0
        seen_rec_ids = set()
        for e in self.entries:
            if exclude_entry_id is not None and e.get("id") == exclude_entry_id:
                continue
            p = float(e.get("price", 0.0))
            rec_id = e.get("recurring_id")
            if rec_id is not None:
                seen_rec_ids.add(rec_id)
            if e.get("type") == "Monthly Bill" or rec_id is not None:
                bills_total += p
            else:
                other_total += p

        # Include any active non-dismissed recurring bills for the current period not yet materialized in entries
        if not self.view_mode:
            for bill in self.recurring_bills:
                bid = bill.get("id")
                if bid in seen_rec_ids or bid in self.dismissed_recurring_ids:
                    continue
                if _is_recurring_bill_active(bill, self.current_month, self.period_start, self.period_end):
                    bills_total += round(float(bill.get("price", 0.0)), 2)

        eff_income = self.get_effective_income()
        total_committed = bills_total + other_total
        remaining = eff_income - total_committed

        if self.view_mode:
            days_left = max(1, (self.period_end - self.period_start).days + 1)
        else:
            today = date.today()
            ref_today = max(today, self.period_start)
            days_left = max(1, (self.period_end - ref_today).days + 1)

        daily_budget = (remaining / days_left) if eff_income > 0 else 0.0
        return {
            "bills_total": bills_total,
            "other_total": other_total,
            "total_committed": total_committed,
            "remaining": remaining,
            "days_left": days_left,
            "daily_budget": daily_budget,
        }

    def _confirm_daily_budget_check(self, desc, price, exclude_entry_id=None):
        """Show a warning popup if a purchase exceeds the current daily spendable budget."""
        if self.view_mode or self.get_effective_income() <= 0:
            return True
        stats = self._calculate_daily_budget(exclude_entry_id=exclude_entry_id)
        daily = stats["daily_budget"]
        if price <= daily + 1e-9:
            return True

        safe_daily = max(0.0, daily)
        over_by = price - safe_daily
        days_left = stats["days_left"]
        new_remaining = stats["remaining"] - price
        new_daily = max(0.0, new_remaining / days_left)
        cur = self.currency
        return bool(
            messagebox.askyesno(
                self._t("dlg_daily_over_title"),
                self._t(
                    "dlg_daily_over_msg",
                    desc=desc,
                    cur=cur,
                    price=f"{price:,.2f}",
                    daily=f"{safe_daily:,.2f}",
                    over=f"{over_by:,.2f}",
                    new_rem=f"{new_remaining:,.2f}",
                    days=days_left,
                    new_daily=f"{new_daily:,.2f}",
                ),
                icon="warning",
                parent=self,
            )
        )

    def _commit_new_entry(
        self,
        desc,
        price,
        category,
        entry_type,
        necessity,
        entry_date,
        comment="",
        dirty=("trans", "analytics"),
    ):
        if self.view_mode:
            return
        rounded_price = round(price, 2)
        new_item = {
            "id": _next_id(self.entries),
            "date": entry_date,
            "description": desc,
            "category": canon_category(category),
            "type": canon_type(entry_type),
            "necessity": canon_necessity(necessity),
            "price": rounded_price,
            "comment": comment.strip(),
        }
        self.entries.insert(0, new_item)
        self.save_current_month()
        self.refresh_ui(dirty=dirty)
        self._show_toast(
            self._t("toast_entry_added", desc=desc, cur=self.currency, price=f"{rounded_price:,.2f}")
        )

    def _clear_entry_form(self):
        self.desc_entry.delete(0, "end")
        self.price_entry.delete(0, "end")
        self.comment_entry.delete(0, "end")
        self.desc_entry.focus()

    def send_form_to_wishlist(self):
        if self.view_mode:
            return
        desc = self.desc_entry.get().strip()
        raw_price = self.price_entry.get().strip().replace(",", ".")
        category = canon_category(self.category_menu.get())

        if not desc:
            messagebox.showwarning(self._t("dlg_missing_desc_title"), self._t("dlg_missing_desc_wish"))
            return
        try:
            price = float(raw_price)
            if price <= 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning(self._t("dlg_invalid_price_title"), self._t("dlg_invalid_price_wish"))
            return

        self.add_to_wishlist(desc, round(price, 2), category, cooldown_hours=48)
        self._clear_entry_form()
        self._show_toast(
            self._t("toast_wish_48h_price", desc=desc, cur=self.currency, price=f"{price:,.2f}"),
            kind="info",
        )

    def start_edit_entry(self, item_id):
        if self.view_mode:
            return
        item = next((e for e in self.entries if e.get("id") == item_id), None)
        if not item:
            return

        self.editing_entry_id = item_id
        self.form_header.configure(text=self._t("form_edit_entry", desc=item["description"]))
        self.submit_btn.configure(text=self._t("btn_save_changes"))
        self.cancel_btn.pack(fill="x", pady=(2, 0))

        self.desc_entry.delete(0, "end")
        self.desc_entry.insert(0, item["description"])

        self.price_entry.delete(0, "end")
        self.price_entry.insert(0, f"{float(item['price']):.2f}")

        self.comment_entry.delete(0, "end")
        if item.get("comment"):
            self.comment_entry.insert(0, item["comment"])

        cat = item.get("category", "Other")
        self.category_menu.set(tr_category(self.language, cat if cat in CATEGORIES else "Other"))
        self.type_menu.set(tr_type(self.language, item.get("type", "Everyday Expense")))
        self.necessity_menu.set(tr_necessity(self.language, item.get("necessity", "Essential")))

        self.date_entry.delete(0, "end")
        self.date_entry.insert(0, item.get("date", date.today().isoformat()))

        self.desc_entry.focus()

    def cancel_edit(self):
        self.editing_entry_id = None
        self.form_header.configure(text=self._t("form_add_entry"))
        self.submit_btn.configure(text=self._t("btn_add_entry"))
        self.cancel_btn.pack_forget()

        if not self.view_mode:
            self.desc_entry.delete(0, "end")
            self.price_entry.delete(0, "end")
            self.comment_entry.delete(0, "end")
            self.date_entry.delete(0, "end")
            self.date_entry.insert(0, date.today().isoformat())

    def delete_entry_by_id(self, item_id):
        if self.view_mode:
            return
        target = next((e for e in self.entries if e.get("id") == item_id), None)
        if not target:
            return

        confirm = messagebox.askyesno(
            self._t("dlg_del_confirm_title"),
            self._t(
                "dlg_del_entry_msg",
                desc=target["description"],
                cur=self.currency,
                price=f"{target['price']:,.2f}",
            ),
        )
        if confirm:
            if self.editing_entry_id == item_id:
                self.cancel_edit()
            rec_id = target.get("recurring_id")
            if rec_id is not None and rec_id not in self.dismissed_recurring_ids:
                self.dismissed_recurring_ids.append(rec_id)
            self.entries = [e for e in self.entries if e.get("id") != item_id]
            self.save_current_month()
            self.refresh_ui(dirty=("trans", "analytics"))
            self._show_toast(self._t("toast_entry_deleted", desc=target["description"]), kind="warn")

    def toggle_recurring_entry_paid(self, item_id):
        if self.view_mode:
            return
        target = next((e for e in self.entries if e.get("id") == item_id), None)
        if not target or target.get("recurring_id") is None:
            return
        new_paid = not bool(target.get("paid", False))
        target["paid"] = new_paid
        self.save_current_month()
        self.refresh_ui(dirty=("trans",))
        if new_paid:
            self._show_toast(self._t("toast_rec_paid", desc=target["description"]))
        else:
            self._show_toast(self._t("toast_rec_unpaid", desc=target["description"]), kind="info")

    # --- Recurring Bills CRUD ---
    def add_or_update_recurring_bill(self):
        if self.view_mode:
            return
        desc = self.rec_desc_entry.get().strip()
        raw_price = self.rec_price_entry.get().strip().replace(",", ".")
        start_str = self.rec_start_entry.get().strip()
        end_str = self.rec_end_entry.get().strip()
        comment = self.rec_comment_entry.get().strip()
        category = canon_category(self.rec_cat_menu.get())
        necessity = canon_necessity(self.rec_nec_menu.get())
        group_name = self._selected_rec_group()

        if not desc:
            messagebox.showwarning(self._t("dlg_missing_bill_title"), self._t("dlg_missing_bill_msg"))
            return

        try:
            price = float(raw_price)
            if price <= 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning(self._t("dlg_invalid_amount_title"), self._t("dlg_invalid_amount_msg"))
            return

        start_dt = _parse_iso_date(start_str)
        if start_dt is None:
            messagebox.showwarning(self._t("dlg_invalid_start_title"), self._t("dlg_invalid_start_msg"))
            return

        if end_str:
            end_dt = _parse_iso_date(end_str)
            if end_dt is None:
                messagebox.showwarning(self._t("dlg_invalid_end_title"), self._t("dlg_invalid_end_msg"))
                return
            if end_dt < start_dt:
                messagebox.showwarning(self._t("dlg_invalid_range_title"), self._t("dlg_invalid_range_msg"))
                return

        if group_name and group_name not in self.recurring_groups:
            self.recurring_groups.append(group_name)

        bill_data = {
            "description": desc,
            "price": round(price, 2),
            "category": category,
            "necessity": necessity,
            "start_date": start_str,
            "end_date": end_str,
            "comment": comment,
            "group": group_name,
        }

        if self.editing_recurring_id is not None:
            bid = self.editing_recurring_id
            updated_bill = None
            for b in self.recurring_bills:
                if b.get("id") == bid:
                    b.update(bill_data)
                    updated_bill = b
                    break
            # If the bill is no longer active for current period, remove its auto-generated entry
            if updated_bill and not _is_recurring_bill_active(
                updated_bill, self.current_month, self.period_start, self.period_end
            ):
                self.entries = [e for e in self.entries if e.get("recurring_id") != bid]
                self.save_current_month()
            self.cancel_recurring_edit()
        else:
            bill_data["id"] = _next_id(self.recurring_bills)
            self.recurring_bills.insert(0, bill_data)
            self._clear_recurring_form()

        self.save_config()
        self.sync_recurring_bills_for_current_month()
        self.refresh_ui(dirty=("recurring", "trans", "analytics"))
        self._show_toast(self._t("toast_rec_saved", desc=desc))

    def _selected_rec_group(self):
        val = (self.rec_group_menu.get() or "").strip()
        none_labels = {
            self._t("rec_group_none"),
            "(No Folder)",
            "(Kaustata)",
            "(Без папки)",
            "",
            UNGROUPED_REC_GROUP_KEY,
        }
        return "" if val in none_labels else val

    def _refresh_rec_group_menu(self, selected=None):
        none_lbl = self._t("rec_group_none")
        values = [none_lbl] + list(self.recurring_groups)
        if selected is None:
            current = self._selected_rec_group()
        else:
            current = str(selected or "").strip()
        self.rec_group_menu.configure(values=values)
        if current and current in self.recurring_groups:
            self.rec_group_menu.set(current)
        else:
            self.rec_group_menu.set(none_lbl)

    def open_recurring_groups_manager(self):
        if self.view_mode:
            return
        RecurringGroupsManagerDialog(self, self)

    def _clear_recurring_form(self):
        self.rec_desc_entry.delete(0, "end")
        self.rec_price_entry.delete(0, "end")
        self.rec_end_entry.delete(0, "end")
        self.rec_comment_entry.delete(0, "end")
        self.rec_start_entry.delete(0, "end")
        self.rec_start_entry.insert(0, date.today().isoformat())
        self._refresh_rec_group_menu(selected="")

    def start_edit_recurring_bill(self, bill_id):
        if self.view_mode:
            return
        bill = next((b for b in self.recurring_bills if b.get("id") == bill_id), None)
        if not bill:
            return

        self.editing_recurring_id = bill_id
        self.rec_form_header.configure(text=self._t("rec_form_edit", desc=bill["description"]))
        self.rec_submit_btn.configure(text=self._t("btn_save_rec"))
        self.rec_cancel_btn.pack(fill="x", pady=(0, 4))

        self.rec_desc_entry.delete(0, "end")
        self.rec_desc_entry.insert(0, bill["description"])

        self.rec_price_entry.delete(0, "end")
        self.rec_price_entry.insert(0, f"{float(bill['price']):.2f}")

        cat = bill.get("category", "Housing")
        self.rec_cat_menu.set(tr_category(self.language, cat if cat in CATEGORIES else "Other"))
        self.rec_nec_menu.set(tr_necessity(self.language, bill.get("necessity", "Essential")))
        self._refresh_rec_group_menu(selected=bill.get("group", ""))

        self.rec_start_entry.delete(0, "end")
        self.rec_start_entry.insert(0, bill.get("start_date", date.today().isoformat()))

        self.rec_end_entry.delete(0, "end")
        if bill.get("end_date"):
            self.rec_end_entry.insert(0, bill["end_date"])

        self.rec_comment_entry.delete(0, "end")
        if bill.get("comment"):
            self.rec_comment_entry.insert(0, bill["comment"])

        self.rec_desc_entry.focus()

    def cancel_recurring_edit(self):
        self.editing_recurring_id = None
        self.rec_form_header.configure(text=self._t("rec_form_add"))
        self.rec_submit_btn.configure(text=self._t("btn_add_rec"))
        self.rec_cancel_btn.pack_forget()
        if not self.view_mode:
            self._clear_recurring_form()

    def delete_recurring_bill(self, bill_id):
        if self.view_mode:
            return
        target = next((b for b in self.recurring_bills if b.get("id") == bill_id), None)
        if not target:
            return

        if not messagebox.askyesno(
            self._t("dlg_del_rec_title"),
            self._t(
                "dlg_del_rec_msg",
                desc=target["description"],
                cur=self.currency,
                price=f"{target['price']:,.2f}",
            ),
        ):
            return

        if self.editing_recurring_id == bill_id:
            self.cancel_recurring_edit()

        self.recurring_bills = [b for b in self.recurring_bills if b.get("id") != bill_id]
        self.save_config()

        # Also offer to remove its auto-generated entry from current period if present
        if any(e.get("recurring_id") == bill_id for e in self.entries):
            if messagebox.askyesno(
                self._t("dlg_del_rec_month_title"),
                self._t(
                    "dlg_del_rec_month_msg",
                    desc=target["description"],
                    month=self.format_period(self.current_month, compact=True),
                ),
            ):
                self.entries = [e for e in self.entries if e.get("recurring_id") != bill_id]
                self.save_current_month()

        self.refresh_ui(dirty=("recurring", "trans", "analytics"))
        self._show_toast(self._t("toast_rec_deleted", desc=target["description"]), kind="warn")

    def manual_sync_recurring_bills(self):
        if self.view_mode:
            return
        added = self.sync_recurring_bills_for_current_month(force_restore_dismissed=True)
        self.refresh_ui(dirty=("recurring", "trans", "analytics"))
        self._show_toast(
            self._t("toast_rec_synced", month=self.format_period(self.current_month, compact=True), added=added)
        )

    # --- Wishlist & Impulse Resistance Actions ---
    def add_to_wishlist(self, desc, price, category, cooldown_hours=48):
        if self.view_mode:
            return
        item = {
            "id": _next_id(self.wishlist),
            "description": desc,
            "price": round(float(price), 2),
            "category": canon_category(category),
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "cooldown_hours": int(cooldown_hours),
        }
        self.wishlist.insert(0, item)
        self.save_config()
        self.refresh_ui(dirty=("impulse",))

    def add_wishlist_from_tab(self):
        if self.view_mode:
            return
        desc = self.wish_desc_entry.get().strip()
        raw_price = self.wish_price_entry.get().strip().replace(",", ".")
        category = canon_category(self.wish_cat_menu.get())
        cooldown_hours = canon_cooldown(self.wish_cooldown_menu.get())

        if not desc:
            messagebox.showwarning(self._t("dlg_missing_desc_title"), self._t("dlg_wish_missing_desc"))
            return
        try:
            price = float(raw_price)
            if price <= 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning(self._t("dlg_invalid_price_title"), self._t("dlg_wish_invalid_price"))
            return

        self.add_to_wishlist(desc, price, category, cooldown_hours=cooldown_hours)
        self.wish_desc_entry.delete(0, "end")
        self.wish_price_entry.delete(0, "end")
        self._show_toast(self._t("toast_wish_hours", desc=desc, hours=cooldown_hours), kind="info")

    def log_instant_resist(self):
        if self.view_mode:
            return
        desc = self.wish_desc_entry.get().strip()
        raw_price = self.wish_price_entry.get().strip().replace(",", ".")
        category = canon_category(self.wish_cat_menu.get())

        if not desc:
            messagebox.showwarning(self._t("dlg_missing_desc_title"), self._t("dlg_resist_missing_desc"))
            return
        try:
            price = float(raw_price)
            if price <= 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning(self._t("dlg_invalid_price_title"), self._t("dlg_resist_invalid_price"))
            return

        self.record_resisted_purchase(desc, price, category)
        self.wish_desc_entry.delete(0, "end")
        self.wish_price_entry.delete(0, "end")
        self._show_toast(
            self._t("toast_resisted_instant", cur=self.currency, price=f"{price:,.2f}", desc=desc)
        )

    def record_resisted_purchase(self, desc, price, category):
        if self.view_mode:
            return
        win = {
            "id": _next_id(self.resisted),
            "date": date.today().isoformat(),
            "description": desc,
            "category": canon_category(category),
            "price": round(float(price), 2),
        }
        self.resisted.insert(0, win)
        self.save_current_month()
        self.refresh_ui(dirty=("impulse", "analytics"))

    def resist_wishlist_item(self, wish_id):
        if self.view_mode:
            return
        target = next((w for w in self.wishlist if w.get("id") == wish_id), None)
        if not target:
            return
        self.wishlist = [w for w in self.wishlist if w.get("id") != wish_id]
        self.save_config()
        self.record_resisted_purchase(target["description"], target["price"], target.get("category", "Other"))
        self._show_toast(
            self._t(
                "toast_resisted",
                desc=target["description"],
                cur=self.currency,
                price=f"{target['price']:,.2f}",
            )
        )

    def buy_wishlist_item(self, wish_id):
        if self.view_mode:
            return
        target = next((w for w in self.wishlist if w.get("id") == wish_id), None)
        if not target:
            return

        rem_sec, status = _format_cooldown_remaining(
            target.get("created_at", ""), target.get("cooldown_hours", 48), lang=self.language
        )
        if rem_sec > 0:
            proceed = messagebox.askyesno(
                self._t("dlg_cooldown_not_done_title"),
                self._t(
                    "dlg_cooldown_not_done_msg",
                    desc=target["description"],
                    status=status,
                    cur=self.currency,
                    price=f"{target['price']:,.2f}",
                ),
            )
            if not proceed:
                return

        if not self._confirm_daily_budget_check(target["description"], float(target["price"])):
            return

        self.wishlist = [w for w in self.wishlist if w.get("id") != wish_id]
        self.save_config()
        self._commit_new_entry(
            desc=target["description"],
            price=target["price"],
            category=target.get("category", "Other"),
            entry_type="Everyday Expense",
            necessity="Unnecessary",
            entry_date=date.today().isoformat(),
            dirty=("trans", "impulse", "analytics"),
        )

    def remove_wishlist_item(self, wish_id):
        if self.view_mode:
            return
        self.wishlist = [w for w in self.wishlist if w.get("id") != wish_id]
        self.save_config()
        self.refresh_ui(dirty=("impulse",))

    def remove_resisted_item(self, res_id):
        if self.view_mode:
            return
        self.resisted = [r for r in self.resisted if r.get("id") != res_id]
        self.save_current_month()
        self.refresh_ui(dirty=("impulse", "analytics"))

    # --- Filter Callbacks ---
    def _on_search_key_release(self, _event=None):
        query = self.search_entry.get().strip().lower()
        if query == self._last_search_query:
            return
        self._last_search_query = query
        if self._search_after_id is not None:
            try:
                self.after_cancel(self._search_after_id)
            except Exception:
                pass
        self._search_after_id = self.after(SEARCH_DEBOUNCE_MS, self._run_debounced_search)

    def _run_debounced_search(self):
        self._search_after_id = None
        self.render_transactions_list(reset_scroll=True)

    def _on_filter_changed(self):
        self.render_transactions_list(reset_scroll=True)

    def _on_type_filter_changed(self, value):
        self.current_type_filter = canon_type(value)
        self.render_transactions_list(reset_scroll=True)

    def _on_nec_filter_changed(self, value):
        self.current_necessity_filter = canon_necessity(value)
        self.render_transactions_list(reset_scroll=True)

    def _on_cat_filter_changed(self, value):
        self.current_category_filter = canon_category(value)
        self.render_transactions_list(reset_scroll=True)

    def _on_sort_changed(self, value):
        self.sort_by = canon_sort(value)
        self.render_transactions_list(reset_scroll=True)

    def _reset_filters(self):
        self.search_entry.delete(0, "end")
        self._last_search_query = ""
        self.current_type_filter = "All"
        self.current_necessity_filter = "All Needs/Wants"
        self.current_category_filter = "All Categories"
        self.sort_by = "Newest Date"
        self.filter_seg.set(tr_type(self.language, "All"))
        self.nec_filter_menu.set(tr_necessity(self.language, "All Needs/Wants"))
        self.cat_filter_menu.set(self._t("all_categories"))
        self.sort_menu.set(tr_sort(self.language, "Newest Date"))
        self.render_transactions_list(reset_scroll=True)
        self._show_toast(self._t("toast_filters_cleared"), kind="info", duration_ms=1800)

    # --- UI Refresh & Rendering ---
    def _set_label_cached(self, key, label, text, text_color=None):
        prev = self._kpi_cache.get(key)
        if prev is not None and prev[0] == text and prev[1] == text_color:
            return
        if text_color is not None and (prev is None or prev[1] != text_color):
            label.configure(text=text, text_color=text_color)
        else:
            label.configure(text=text)
        self._kpi_cache[key] = (text, text_color)

    def _set_bar_cached(self, key, bar, value, progress_color=None):
        prev = self._kpi_cache.get(key)
        if prev is not None and prev[0] == value and prev[1] == progress_color:
            return
        if prev is None or prev[0] != value:
            bar.set(value)
        if progress_color is not None and (prev is None or prev[1] != progress_color):
            bar.configure(progress_color=progress_color)
        self._kpi_cache[key] = (value, progress_color)

    def refresh_ui(self, dirty=None):
        bills_total = 0.0
        everyday_total = 0.0
        want_total = 0.0
        for e in self.entries:
            price = e["price"]
            etype = e.get("type")
            if etype == "Monthly Bill":
                bills_total += price
            elif etype == "Everyday Expense":
                everyday_total += price
            if e.get("necessity") == "Unnecessary":
                want_total += price

        total_spent = bills_total + everyday_total
        resisted_total = sum(r["price"] for r in self.resisted)
        extra_total = self.get_extra_income_total()
        eff_income = self.get_effective_income()
        remaining = eff_income - total_spent

        today = date.today()
        if self.view_mode:
            days_left = max(1, (self.period_end - self.period_start).days + 1)
        else:
            ref_today = max(today, self.period_start)
            days_left = max(1, (self.period_end - ref_today).days + 1)
        cur = self.currency

        # 1. Summary Cards (diff-cached to avoid unnecessary CTkCanvas redraws)
        mode_tag = self._t("mode_archive") if self.view_mode else ""
        self._set_label_cached(
            "sidebar_month",
            self.sidebar_month_label,
            self._t("sidebar_month_hdr", month=self.format_period(compact=True), mode_tag=mode_tag),
        )

        sal_title_txt = (
            self._t("kpi_salary_title_initial") if self.is_initial_period else self._t("kpi_salary_title")
        )
        self._set_label_cached("salary_title", self.kpi_title_salary, sal_title_txt)
        self._set_label_cached("salary_val", self.salary_card_val, f"{cur}{self.salary:,.2f}")
        if self.is_initial_period:
            if self.default_salary > 0:
                sal_sub = self._t(
                    "kpi_salary_sub_initial_next",
                    cur=cur,
                    next_sal=f"{self.default_salary:,.0f}",
                )
            else:
                sal_sub = self._t("kpi_salary_sub_initial")
            self._set_label_cached("salary_sub", self.salary_card_sub, sal_sub)
        elif self.salary > 0:
            hours_base = self.work_hours_per_month if self.work_hours_per_month > 0 else WORK_HOURS_PER_MONTH
            hourly = self.salary / hours_base
            sal_sub = self._t(
                "kpi_salary_sub_hourly",
                cur=cur,
                hourly=f"{hourly:,.2f}",
                hours=_format_hours(hours_base),
            )
            if self.carryover > 0:
                sal_sub += "  •  " + self._t(
                    "kpi_salary_carryover_tag", cur=cur, amount=f"{self.carryover:,.2f}"
                )
            self._set_label_cached("salary_sub", self.salary_card_sub, sal_sub)
        else:
            self._set_label_cached("salary_sub", self.salary_card_sub, self._t("kpi_salary_sub_unset"))

        self._set_label_cached("spent_val", self.spent_card_val, f"{cur}{total_spent:,.2f}")
        self._set_label_cached(
            "spent_sub",
            self.spent_card_sub,
            self._t(
                "kpi_spent_sub_detail",
                cur=cur,
                bills=f"{bills_total:,.0f}",
                everyday=f"{everyday_total:,.0f}",
            ),
        )

        if eff_income > 0:
            savings_rate = (remaining / eff_income) * 100
            if remaining >= 0:
                bal_color = "#10B981"
                bal_sub = self._t("kpi_balance_sub_rate", rate=f"{savings_rate:.1f}")
            else:
                bal_color = "#F43F5E"
                bal_sub = self._t("kpi_balance_sub_over", cur=cur, over=f"{abs(remaining):,.2f}")
            if extra_total > 0:
                bal_sub += "  •  " + self._t(
                    "kpi_salary_extra_tag", cur=cur, amount=f"{extra_total:,.2f}"
                )
        else:
            bal_color = "#6366F1"
            bal_sub = self._t("kpi_balance_sub_unset")
        self._set_label_cached("balance_val", self.balance_card_val, f"{cur}{remaining:,.2f}", bal_color)
        self._set_label_cached("balance_sub", self.balance_card_sub, bal_sub)

        sav_stats = self._get_savings_stats()
        sav_bal = sav_stats["total_balance"]
        sav_mo = sav_stats["this_month_net"]
        sav_sign = "+" if sav_mo >= 0 else "-"
        if sav_stats["goal"] > 0:
            sav_sub = self._t(
                "kpi_savings_sub_goal",
                sign=sav_sign,
                cur=cur,
                month_net=f"{abs(sav_mo):,.0f}",
                pct=f"{sav_stats['goal_pct']:.0f}",
            )
        elif sav_stats["deposit_count"] > 0 or sav_stats["withdraw_count"] > 0:
            sav_sub = self._t(
                "kpi_savings_sub_month",
                sign=sav_sign,
                cur=cur,
                month_net=f"{abs(sav_mo):,.0f}",
                count=sav_stats["deposit_count"],
            )
        else:
            sav_sub = self._t("kpi_savings_sub_empty")
        sav_col = "#14B8A6" if sav_bal >= 0 else "#F43F5E"
        self._set_label_cached("savings_val", self.savings_card_val, f"{cur}{sav_bal:,.2f}", sav_col)
        self._set_label_cached("savings_sub", self.savings_card_sub, sav_sub)

        daily_stats = self._calculate_daily_budget()
        d_rem = daily_stats["remaining"]
        d_days = daily_stats["days_left"]
        d_val = daily_stats["daily_budget"]
        if eff_income > 0:
            if self.view_mode:
                d_color = "#0EA5E9" if d_rem >= 0 else "#F43F5E"
                d_text = f"{cur}{max(0.0, d_val):,.2f}"
                d_sub = self._t("kpi_daily_sub_view", days=d_days)
            elif d_rem > 0:
                d_color = "#F59E0B" if (d_rem / eff_income) < 0.15 else "#0EA5E9"
                d_text = f"{cur}{d_val:,.2f}"
                d_sub = self._t("kpi_daily_sub_ok", cur=cur, rem=f"{d_rem:,.0f}", days=d_days)
            else:
                d_color = "#F43F5E"
                d_text = f"{cur}0.00"
                d_sub = self._t("kpi_daily_sub_over", cur=cur, over=f"{abs(d_rem):,.2f}", days=d_days)
        else:
            d_color = UI_THEME["muted"]
            d_text = "—"
            d_sub = self._t("kpi_daily_sub_default")
        self._set_label_cached("daily_val", self.daily_card_val, d_text, d_color)
        self._set_label_cached("daily_sub", self.daily_card_sub, d_sub)

        if self.want_limit > 0:
            want_pct = (want_total / self.want_limit) * 100
            if want_total > self.want_limit:
                w_color = "#F43F5E"
                w_sub = self._t(
                    "kpi_want_sub_over", cur=cur, cap=f"{self.want_limit:,.0f}", pct=f"{want_pct:.0f}"
                )
            elif want_pct >= 80:
                w_color = "#F59E0B"
                w_sub = self._t(
                    "kpi_want_sub_pct", pct=f"{want_pct:.0f}", cur=cur, cap=f"{self.want_limit:,.0f}"
                )
            else:
                w_color = "#10B981"
                w_sub = self._t(
                    "kpi_want_sub_pct", pct=f"{want_pct:.0f}", cur=cur, cap=f"{self.want_limit:,.0f}"
                )
        else:
            share = (want_total / total_spent * 100) if total_spent > 0 else 0
            w_color = "#F59E0B"
            w_sub = self._t("kpi_want_sub_share", share=f"{share:.0f}")
        self._set_label_cached("want_val", self.want_card_val, f"{cur}{want_total:,.2f}", w_color)
        self._set_label_cached("want_sub", self.want_card_sub, w_sub)

        self._set_label_cached("resisted_val", self.resisted_card_val, f"{cur}{resisted_total:,.2f}")
        self._set_label_cached(
            "resisted_sub",
            self.resisted_card_sub,
            self._t("kpi_resisted_sub_detail", resisted=len(self.resisted), wishlist=len(self.wishlist)),
        )

        # 2. Overall Budget Burn Bar
        if eff_income > 0:
            raw_pct = (total_spent / eff_income) * 100
            burn_pct = min(1.0, max(0.0, total_spent / eff_income))
            if burn_pct < 0.75:
                burn_color = "#10B981"
            elif burn_pct < 0.95:
                burn_color = "#F59E0B"
            else:
                burn_color = "#F43F5E"
            self._set_bar_cached("burn_bar", self.burn_bar, burn_pct, burn_color)
            self._set_label_cached("burn_pct", self.burn_pct_badge, f"{raw_pct:.0f}%", burn_color)

            if self.view_mode:
                burn_msg = self._t("kpi_burn_view", pct=f"{raw_pct:.1f}", cur=cur, rem=f"{remaining:,.2f}")
            elif remaining >= 0:
                daily_allowance = remaining / days_left
                burn_msg = self._t(
                    "kpi_burn_ok", days=days_left, cur=cur, daily=f"{daily_allowance:,.2f}"
                )
            else:
                burn_msg = self._t(
                    "kpi_burn_over",
                    cur=cur,
                    over=f"{abs(remaining):,.2f}",
                    spent=f"{total_spent:,.2f}",
                    salary=f"{eff_income:,.2f}",
                )
            self._set_label_cached("burn_text", self.burn_text_label, burn_msg)
        else:
            self._set_bar_cached("burn_bar", self.burn_bar, 0.0)
            self._set_label_cached("burn_pct", self.burn_pct_badge, "—", UI_THEME["muted"])
            self._set_label_cached(
                "burn_text",
                self.burn_text_label,
                self._t("kpi_burn_nosalary", cur=cur, spent=f"{total_spent:,.2f}"),
            )

        # 3. Want Cap Bar
        if self.want_limit > 0:
            w_pct = min(1.0, max(0.0, want_total / self.want_limit))
            if w_pct < 0.75:
                wbar_color = "#10B981"
            elif w_pct < 1.0:
                wbar_color = "#F59E0B"
            else:
                wbar_color = "#F43F5E"
            self._set_bar_cached("want_cap_bar", self.want_cap_bar, w_pct, wbar_color)

            left_want = self.want_limit - want_total
            if left_want >= 0:
                wcap_msg = self._t(
                    "cap_ok_msg",
                    cur=cur,
                    spent=f"{want_total:,.2f}",
                    cap=f"{self.want_limit:,.2f}",
                    pct=f"{(want_total / self.want_limit) * 100:.1f}",
                    left=f"{left_want:,.2f}",
                )
            else:
                wcap_msg = self._t(
                    "cap_over_msg",
                    cur=cur,
                    over=f"{abs(left_want):,.2f}",
                    spent=f"{want_total:,.2f}",
                    cap=f"{self.want_limit:,.2f}",
                )
            self._set_label_cached("want_cap_label", self.want_cap_label, wcap_msg)
        else:
            self._set_bar_cached("want_cap_bar", self.want_cap_bar, 0.0)
            self._set_label_cached(
                "want_cap_label",
                self.want_cap_label,
                self._t("cap_unset_msg", cur=cur, spent=f"{want_total:,.2f}"),
            )

        # 4. Mark dirty tabs and render ONLY the currently visible tab immediately
        target_tabs = ("trans", "recurring", "impulse", "savings", "analytics") if dirty is None else dirty
        for key in target_tabs:
            self._dirty_tabs[key] = True
            if key == "analytics":
                self._last_analytics_sig = None
            elif key == "savings":
                self._last_savings_chart_sig = None

        active_tab = self._active_tab_key()
        if active_tab == "trans":
            if self._dirty_tabs["trans"]:
                self.render_transactions_list()
        elif active_tab == "recurring":
            if self._dirty_tabs["recurring"]:
                self.render_recurring_bills_list()
        elif active_tab == "impulse":
            if self._dirty_tabs["impulse"]:
                self.render_impulse_lists()
        elif active_tab == "savings":
            if self._dirty_tabs["savings"]:
                self.render_savings_tab()
        elif active_tab == "analytics":
            if self._dirty_tabs["analytics"]:
                self.draw_analytics_charts()

    # --- Pooled Transactions List Renderer ---
    def _create_trans_row(self):
        slot = {
            "item_id": None,
            "sig": None,
            "row_style": "normal",
            "has_comment": False,
            "action_state": "normal",
            "nec_is_want": None,
            "type_kind": None,
            "paid_key": None,
            "paid_visible": False,
            "visible": False,
            "grid_row": None,
            "indented": False,
            "comment_lbl": None,
            "comment_color": None,
        }
        row = ctk.CTkFrame(self.scroll_frame, **_card_kwargs(radius=10))
        row.grid_columnconfigure(1, weight=1)

        date_lbl = ctk.CTkLabel(
            row, text="", font=self.fonts["11"], text_color=UI_THEME["muted"], width=82
        )
        date_lbl.grid(row=0, column=0, padx=(12, 6), pady=8)

        desc_lbl = ctk.CTkLabel(
            row, text="", font=self.fonts["13"], text_color=UI_THEME["text"], anchor="w"
        )
        desc_lbl.grid(row=0, column=1, padx=6, pady=8, sticky="ew")

        nec_lbl = ctk.CTkLabel(
            row,
            text="",
            font=self.fonts["10b"],
            width=76,
            height=22,
            corner_radius=6,
        )
        nec_lbl.grid(row=0, column=2, padx=4, pady=8)

        type_lbl = ctk.CTkLabel(
            row,
            text="",
            font=self.fonts["10b"],
            width=112,
            height=22,
            corner_radius=6,
        )
        type_lbl.grid(row=0, column=3, padx=4, pady=8)

        price_lbl = ctk.CTkLabel(
            row, text="", font=self.fonts["13b"], text_color=UI_THEME["text"], width=94, anchor="e"
        )
        price_lbl.grid(row=0, column=4, padx=(6, 6), pady=8)

        paid_btn = ctk.CTkButton(
            row,
            text="",
            width=112,
            height=28,
            corner_radius=8,
            border_width=2,
            border_color=UI_THEME["success"],
            fg_color=UI_THEME["surface"],
            hover_color=UI_THEME["btn_paid_bg"],
            text_color=UI_THEME["rec_paid_accent"],
            font=self.fonts["11b"],
            cursor="hand2",
            command=lambda s=slot: self.toggle_recurring_entry_paid(s["item_id"]),
        )
        _ToolTip(
            paid_btn,
            lambda s=slot: (
                ""
                if s["action_state"] == "disabled"
                else (
                    self._t("tip_mark_unpaid")
                    if (s["paid_key"] and s["paid_key"][0])
                    else self._t("tip_mark_paid")
                )
            ),
        )
        # Shown only for recurring bill rows (in column 5, grouped with row actions)

        edit_btn = ctk.CTkButton(
            row,
            text="✎",
            width=28,
            height=26,
            corner_radius=7,
            fg_color="transparent",
            hover_color=UI_THEME["ghost_hover"],
            text_color=UI_THEME["muted"],
            font=self.fonts["13"],
            command=lambda s=slot: self.start_edit_entry(s["item_id"]),
        )
        edit_btn.grid(row=0, column=6, padx=(2, 2), pady=8)

        del_btn = ctk.CTkButton(
            row,
            text="✕",
            width=28,
            height=26,
            corner_radius=7,
            fg_color="transparent",
            hover_color=UI_THEME["danger"],
            text_color=UI_THEME["danger"],
            font=self.fonts["12b"],
            command=lambda s=slot: self.delete_entry_by_id(s["item_id"]),
        )
        del_btn.grid(row=0, column=7, padx=(2, 10), pady=8)

        if self._default_row_style is None:
            self._default_row_style = (
                UI_THEME["surface"],
                1,
                UI_THEME["border"],
                UI_THEME["text"],
            )

        slot.update(
            {
                "frame": row,
                "date_lbl": date_lbl,
                "desc_lbl": desc_lbl,
                "nec_lbl": nec_lbl,
                "type_lbl": type_lbl,
                "paid_btn": paid_btn,
                "price_lbl": price_lbl,
                "edit_btn": edit_btn,
                "del_btn": del_btn,
                "row_widgets": (date_lbl, desc_lbl, nec_lbl, type_lbl, price_lbl, edit_btn, del_btn),
            }
        )
        return slot

    def _bind_trans_row(self, slot, idx, item, action_state, indented=False):
        self._flush_single_row_retheme(slot["frame"])
        item_id = item.get("id")
        is_recurring = item.get("recurring_id") is not None
        is_paid = bool(item.get("paid", False)) if is_recurring else False
        comment_text = (item.get("comment") or "").strip()
        has_comment = bool(comment_text)
        date_str = item.get("date", "")
        desc = item["description"]
        cat = item["category"]
        cat_disp = tr_category(self.language, cat)
        necessity = item.get("necessity", "Essential")
        etype = item.get("type", "")
        price = item["price"]

        sig = (
            item_id,
            date_str,
            desc,
            cat,
            necessity,
            etype,
            price,
            self.currency,
            comment_text,
            is_recurring,
            is_paid,
            action_state,
            self.language,
        )
        if slot["sig"] == sig:
            if not slot["visible"] or slot["grid_row"] != idx or slot["indented"] != indented:
                slot["frame"].grid(
                    row=idx,
                    column=0,
                    padx=(18, 4) if indented else (2, 4),
                    pady=3,
                    sticky="ew",
                )
                slot["visible"] = True
                slot["grid_row"] = idx
                slot["indented"] = indented
            return

        slot["item_id"] = item_id
        if self._default_row_style is None:
            self._default_row_style = (
                UI_THEME["surface"],
                1,
                UI_THEME["border"],
                UI_THEME["text"],
            )
        def_fg, def_bw, def_bc, def_price_color = self._default_row_style

        # Only touch styling attributes when row style actually flips (avoids canvas redraws)
        row_style = "rec_paid" if (is_recurring and is_paid) else ("rec_unpaid" if is_recurring else "normal")
        if slot["row_style"] != row_style:
            if row_style == "rec_paid":
                slot["frame"].configure(
                    fg_color=UI_THEME["rec_paid_bg"],
                    border_width=1,
                    border_color=UI_THEME["rec_paid_border"],
                )
                slot["date_lbl"].configure(text_color=UI_THEME["rec_paid_accent"])
                slot["desc_lbl"].configure(font=self.fonts["13b"])
                slot["price_lbl"].configure(text_color=UI_THEME["rec_paid_accent"])
            elif row_style == "rec_unpaid":
                slot["frame"].configure(
                    fg_color=UI_THEME["rec_bg"],
                    border_width=1,
                    border_color=UI_THEME["rec_border"],
                )
                slot["date_lbl"].configure(text_color=UI_THEME["rec_accent"])
                slot["desc_lbl"].configure(font=self.fonts["13b"])
                slot["price_lbl"].configure(text_color=UI_THEME["rec_accent"])
            else:
                slot["frame"].configure(fg_color=def_fg, border_width=def_bw, border_color=def_bc)
                slot["date_lbl"].configure(text_color=UI_THEME["muted"])
                slot["desc_lbl"].configure(font=self.fonts["13"])
                slot["price_lbl"].configure(text_color=def_price_color)
            slot["row_style"] = row_style

        # Text updates (cheap: CTkLabel skips canvas redraw when only text changes)
        if is_recurring:
            rec_prefix = "✅ " if is_paid else "🔁 "
        else:
            rec_prefix = ""
        slot["date_lbl"].configure(text=date_str)
        slot["desc_lbl"].configure(text=f"{rec_prefix}{desc}   •   {cat_disp}")

        is_want = necessity == "Unnecessary"
        nec_key = (is_want, self.language)
        if slot["nec_is_want"] != nec_key:
            slot["nec_lbl"].configure(
                text=self._t("badge_want") if is_want else self._t("badge_need"),
                fg_color=UI_THEME["badge_want_bg"] if is_want else UI_THEME["badge_need_bg"],
                text_color=UI_THEME["badge_want_fg"] if is_want else UI_THEME["badge_need_fg"],
            )
            slot["nec_is_want"] = nec_key

        if is_recurring:
            type_kind = "rec"
        elif etype == "Monthly Bill":
            type_kind = "bill"
        else:
            type_kind = "day"

        type_key = (type_kind, self.language)
        if slot["type_kind"] != type_key:
            if type_kind == "rec":
                slot["type_lbl"].configure(
                    text=self._t("badge_recurring"),
                    fg_color=UI_THEME["badge_rec_bg"],
                    text_color=UI_THEME["badge_rec_fg"],
                )
            elif type_kind == "bill":
                slot["type_lbl"].configure(
                    text=self._t("badge_bill"),
                    fg_color=UI_THEME["badge_bill_bg"],
                    text_color=UI_THEME["badge_bill_fg"],
                )
            else:
                slot["type_lbl"].configure(
                    text=self._t("badge_everyday"),
                    fg_color=UI_THEME["badge_day_bg"],
                    text_color=UI_THEME["badge_day_fg"],
                )
            slot["type_kind"] = type_key

        top_pad = (8, 2) if has_comment else 8

        if is_recurring:
            paid_key = (is_paid, self.language)
            if slot["paid_key"] != paid_key:
                if is_paid:
                    slot["paid_btn"].configure(
                        text=self._t("btn_paid"),
                        fg_color=UI_THEME["success_hover"],
                        hover_color=UI_THEME["success"],
                        text_color="#FFFFFF",
                        border_width=0,
                    )
                else:
                    slot["paid_btn"].configure(
                        text=self._t("btn_mark_paid"),
                        fg_color=UI_THEME["surface"],
                        hover_color=UI_THEME["btn_paid_bg"],
                        text_color=UI_THEME["rec_paid_accent"],
                        border_width=2,
                        border_color=UI_THEME["success"],
                    )
                slot["paid_key"] = paid_key
            if not slot["paid_visible"] or slot["has_comment"] != has_comment:
                slot["paid_btn"].grid(row=0, column=5, padx=(4, 6), pady=top_pad)
                slot["paid_visible"] = True
        elif slot["paid_visible"]:
            slot["paid_btn"].grid_remove()
            slot["paid_visible"] = False

        slot["price_lbl"].configure(text=f"{self.currency}{price:,.2f}")

        if slot["action_state"] != action_state:
            slot["paid_btn"].configure(
                state=action_state,
                cursor="hand2" if action_state == "normal" else "arrow",
            )
            slot["edit_btn"].configure(state=action_state)
            slot["del_btn"].configure(state=action_state)
            slot["action_state"] = action_state

        # Adjust row padding only when comment presence changes
        if slot["has_comment"] != has_comment:
            for w in slot["row_widgets"]:
                w.grid_configure(pady=top_pad)
            slot["has_comment"] = has_comment

        # Comment label: lazily created & shown ONLY when a comment exists
        if has_comment:
            if is_recurring:
                c_color = UI_THEME["rec_paid_accent"] if is_paid else UI_THEME["rec_accent"]
            else:
                c_color = UI_THEME["muted"]
            c_lbl = slot["comment_lbl"]
            if c_lbl is None:
                c_lbl = ctk.CTkLabel(
                    slot["frame"],
                    text=f"💬 {comment_text}",
                    font=self.fonts["11"],
                    text_color=c_color,
                    anchor="w",
                    justify="left",
                    wraplength=600,
                )
                c_lbl.grid(row=1, column=1, columnspan=7, padx=(6, 12), pady=(0, 8), sticky="ew")
                slot["comment_lbl"] = c_lbl
                slot["comment_color"] = c_color
            else:
                if slot["comment_color"] != c_color:
                    c_lbl.configure(text=f"💬 {comment_text}", text_color=c_color)
                    slot["comment_color"] = c_color
                else:
                    c_lbl.configure(text=f"💬 {comment_text}")
                c_lbl.grid(row=1, column=1, columnspan=7, padx=(6, 12), pady=(0, 8), sticky="ew")
        elif slot["comment_lbl"] is not None:
            slot["comment_lbl"].grid_remove()

        slot["sig"] = sig
        if not slot["visible"] or slot["grid_row"] != idx or slot["indented"] != indented:
            slot["frame"].grid(
                row=idx,
                column=0,
                padx=(18, 4) if indented else (2, 4),
                pady=3,
                sticky="ew",
            )
            slot["visible"] = True
            slot["grid_row"] = idx
            slot["indented"] = indented

    def _hide_trans_section_chrome(self):
        for widget in (
            self._trans_extra_inc_header,
            self._trans_extra_inc_divider,
            self._trans_rec_header,
            self._trans_section_divider,
            self._trans_other_header,
        ):
            if widget is not None:
                widget.grid_remove()
        for gslot in self._trans_group_header_pool:
            if gslot["visible"]:
                gslot["frame"].grid_remove()
                gslot["visible"] = False
        for eslot in self._extra_inc_row_pool:
            if eslot["visible"]:
                eslot["frame"].grid_remove()
                eslot["visible"] = False

    def toggle_recurring_section(self):
        self.recurring_bills_collapsed = not self.recurring_bills_collapsed
        self.save_config()
        self.render_transactions_list()

    def toggle_extra_income_section(self):
        self.extra_income_collapsed = not self.extra_income_collapsed
        self.save_config()
        self.render_transactions_list()

    # --- Extra / Side Income CRUD ---
    def add_or_update_extra_income(self):
        if self.view_mode:
            return
        raw_amt = self.extra_inc_amt_entry.get().strip().replace(",", ".")
        comment = self.extra_inc_comment_entry.get().strip()
        tag = canon_income_tag(self.extra_inc_tag_menu.get())
        try:
            amt = float(raw_amt)
            if amt <= 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning(
                self._t("dlg_invalid_amount_title"),
                self._t("err_extra_inc_amount"),
                parent=self,
            )
            return

        amt = round(amt, 2)
        tag_disp = tr_income_tag(self.language, tag)

        if self.editing_extra_income_id is not None:
            for inc in self.extra_incomes:
                if inc.get("id") == self.editing_extra_income_id:
                    inc["amount"] = amt
                    inc["tag"] = tag
                    inc["comment"] = comment
                    break
            self.cancel_extra_income_edit(show_toast=False)
            self.save_current_month()
            self.refresh_ui(dirty=("trans", "analytics", "impulse"))
            self._show_toast(
                self._t("toast_extra_inc_updated", cur=self.currency, amount=f"{amt:,.2f}", tag=tag_disp)
            )
            return

        entry_date = date.today().isoformat()
        self.extra_incomes.append(
            {
                "id": _next_id(self.extra_incomes),
                "date": entry_date,
                "amount": amt,
                "tag": tag,
                "comment": comment,
            }
        )
        self.extra_inc_amt_entry.delete(0, "end")
        self.extra_inc_comment_entry.delete(0, "end")
        self.save_current_month()
        self.refresh_ui(dirty=("trans", "analytics", "impulse"))
        self._show_toast(
            self._t("toast_extra_inc_added", cur=self.currency, amount=f"{amt:,.2f}", tag=tag_disp)
        )

    def start_edit_extra_income(self, item_id):
        if self.view_mode:
            return
        target = next((x for x in self.extra_incomes if x.get("id") == item_id), None)
        if target is None:
            return
        self.editing_extra_income_id = item_id
        self.extra_inc_amt_entry.delete(0, "end")
        self.extra_inc_amt_entry.insert(0, f"{float(target.get('amount', 0.0)):.2f}")
        self.extra_inc_tag_menu.set(tr_income_tag(self.language, target.get("tag", "Side Income")))
        self.extra_inc_comment_entry.delete(0, "end")
        self.extra_inc_comment_entry.insert(0, str(target.get("comment", "") or ""))
        self.extra_inc_add_btn.configure(text=self._t("extra_inc_btn_save"))
        self.extra_inc_cancel_btn.grid(row=0, column=5, padx=(0, 8), pady=7, sticky="e")
        try:
            self.extra_inc_amt_entry.focus_set()
        except Exception:
            pass

    def cancel_extra_income_edit(self, show_toast=True):
        self.editing_extra_income_id = None
        self.extra_inc_amt_entry.delete(0, "end")
        self.extra_inc_comment_entry.delete(0, "end")
        self.extra_inc_tag_menu.set(tr_income_tag(self.language, "Side Income"))
        self.extra_inc_add_btn.configure(text=self._t("extra_inc_btn_add"))
        self.extra_inc_cancel_btn.grid_remove()
        if show_toast:
            self._show_toast(self._t("toast_edit_cancelled"), kind="info", duration_ms=1800)

    def delete_extra_income(self, item_id):
        if self.view_mode:
            return
        target = next((x for x in self.extra_incomes if x.get("id") == item_id), None)
        if target is None:
            return
        amt = float(target.get("amount", 0.0))
        tag_disp = tr_income_tag(self.language, target.get("tag", "Side Income"))
        if not messagebox.askyesno(
            self._t("dlg_del_extra_inc_title"),
            self._t("dlg_del_extra_inc_msg", cur=self.currency, amount=f"{amt:,.2f}", tag=tag_disp),
            parent=self,
        ):
            return
        self.extra_incomes = [x for x in self.extra_incomes if x.get("id") != item_id]
        if self.editing_extra_income_id == item_id:
            self.cancel_extra_income_edit(show_toast=False)
        self.save_current_month()
        self.refresh_ui(dirty=("trans", "analytics", "impulse"))
        self._show_toast(self._t("toast_extra_inc_deleted"), kind="info")

    def _create_extra_inc_row(self):
        slot = {
            "item_id": None,
            "sig": None,
            "action_state": "normal",
            "visible": False,
            "grid_row": None,
        }
        row = ctk.CTkFrame(
            self.scroll_frame,
            fg_color=UI_THEME["rec_paid_bg"],
            corner_radius=10,
            border_width=1,
            border_color=UI_THEME["rec_paid_border"],
        )
        row.grid_columnconfigure(3, weight=1)

        accent_bar = ctk.CTkFrame(row, width=4, height=22, corner_radius=2, fg_color=UI_THEME["success"])
        accent_bar.grid(row=0, column=0, padx=(6, 4), pady=8, sticky="ns")

        date_lbl = ctk.CTkLabel(
            row, text="", font=self.fonts["11"], text_color=UI_THEME["muted"], width=78, anchor="w"
        )
        date_lbl.grid(row=0, column=1, padx=(2, 6), pady=8, sticky="w")

        tag_lbl = ctk.CTkLabel(
            row,
            text="",
            font=self.fonts["11b"],
            fg_color=UI_THEME["btn_paid_bg"],
            text_color=UI_THEME["btn_paid_fg"],
            corner_radius=7,
            height=22,
            padx=8,
        )
        tag_lbl.grid(row=0, column=2, padx=(0, 8), pady=8, sticky="w")

        comment_lbl = ctk.CTkLabel(
            row, text="", font=self.fonts["12"], text_color=UI_THEME["text"], anchor="w"
        )
        comment_lbl.grid(row=0, column=3, padx=(0, 8), pady=8, sticky="ew")

        amt_lbl = ctk.CTkLabel(
            row, text="", font=self.fonts["13b"], text_color=UI_THEME["success"], width=94, anchor="e"
        )
        amt_lbl.grid(row=0, column=4, padx=(4, 6), pady=8, sticky="e")

        edit_btn = ctk.CTkButton(
            row,
            text="✎",
            width=28,
            height=26,
            corner_radius=7,
            font=self.fonts["12"],
            fg_color="transparent",
            hover_color=UI_THEME["ghost_hover"],
            text_color=UI_THEME["muted"],
            command=lambda s=slot: self.start_edit_extra_income(s["item_id"]),
        )
        edit_btn.grid(row=0, column=5, padx=(2, 2), pady=8)

        del_btn = ctk.CTkButton(
            row,
            text="✕",
            width=28,
            height=26,
            corner_radius=7,
            font=self.fonts["12"],
            fg_color="transparent",
            hover_color=UI_THEME["danger"],
            text_color=UI_THEME["muted"],
            command=lambda s=slot: self.delete_extra_income(s["item_id"]),
        )
        del_btn.grid(row=0, column=6, padx=(0, 8), pady=8)

        slot.update(
            {
                "frame": row,
                "date_lbl": date_lbl,
                "tag_lbl": tag_lbl,
                "comment_lbl": comment_lbl,
                "amt_lbl": amt_lbl,
                "edit_btn": edit_btn,
                "del_btn": del_btn,
            }
        )
        return slot

    def _bind_extra_inc_row(self, slot, grid_row, item, action_state):
        iid = item.get("id")
        dt = str(item.get("date", "") or "")
        tag = str(item.get("tag", "Side Income") or "Side Income")
        tag_disp = tr_income_tag(self.language, tag)
        comment = str(item.get("comment", "") or "").strip()
        amt = float(item.get("amount", 0.0) or 0.0)

        sig = (iid, dt, tag_disp, comment, amt, self.currency, action_state, self.color_theme, self.theme_mode)
        slot["item_id"] = iid
        if slot["sig"] != sig:
            slot["date_lbl"].configure(text=dt)
            slot["tag_lbl"].configure(text=tag_disp)
            slot["comment_lbl"].configure(
                text=f"💬 {comment}" if comment else "—",
                text_color=UI_THEME["text"] if comment else UI_THEME["muted"],
            )
            slot["amt_lbl"].configure(text=f"+{self.currency}{amt:,.2f}")
            if slot["action_state"] != action_state:
                slot["edit_btn"].configure(state=action_state)
                slot["del_btn"].configure(state=action_state)
                slot["action_state"] = action_state
            slot["sig"] = sig

        if not slot["visible"] or slot["grid_row"] != grid_row:
            slot["frame"].grid(row=grid_row, column=0, padx=(2, 4), pady=3, sticky="ew")
            slot["visible"] = True
            slot["grid_row"] = grid_row

    def _create_trans_group_header(self):
        slot = {
            "group_key": None,
            "collapsed": False,
            "sig": None,
            "visible": False,
            "grid_row": None,
        }
        hdr = ctk.CTkFrame(
            self.scroll_frame,
            fg_color=UI_THEME["surface_alt"],
            corner_radius=8,
            border_width=1,
            border_color=UI_THEME["rec_border"],
            cursor="hand2",
        )
        hdr.grid_columnconfigure(0, weight=1)

        title_lbl = ctk.CTkLabel(
            hdr,
            text="",
            font=self.fonts["12b"],
            text_color=UI_THEME["rec_accent"],
            anchor="w",
            cursor="hand2",
        )
        title_lbl.grid(row=0, column=0, padx=(10, 8), pady=5, sticky="w")

        meta_lbl = ctk.CTkLabel(
            hdr,
            text="",
            font=self.fonts["11b"],
            text_color=UI_THEME["rec_accent"],
            anchor="e",
            cursor="hand2",
        )
        meta_lbl.grid(row=0, column=1, padx=(8, 6), pady=5, sticky="e")

        toggle_btn = ctk.CTkButton(
            hdr,
            text=self._t("btn_minimize_rec"),
            width=78,
            height=22,
            corner_radius=6,
            font=self.fonts["10b"],
            fg_color=UI_THEME["badge_rec_bg"],
            hover_color=UI_THEME["btn_unpaid_hover"],
            text_color=UI_THEME["badge_rec_fg"],
            command=lambda s=slot: self.toggle_recurring_group(s["group_key"]),
        )
        toggle_btn.grid(row=0, column=2, padx=(4, 6), pady=4, sticky="e")
        _ToolTip(
            toggle_btn,
            lambda s=slot: self._t("tip_rec_group_expand" if s["collapsed"] else "tip_rec_group_minimize"),
        )

        for w in (hdr, title_lbl, meta_lbl):
            w.bind("<Button-1>", lambda _e, s=slot: self.toggle_recurring_group(s["group_key"]))

        slot.update(
            {
                "frame": hdr,
                "title_lbl": title_lbl,
                "meta_lbl": meta_lbl,
                "toggle_btn": toggle_btn,
            }
        )
        return slot

    def _ensure_trans_section_headers(self):
        if self._trans_extra_inc_header is None:
            ehdr = ctk.CTkFrame(
                self.scroll_frame,
                fg_color="transparent",
                corner_radius=9,
                border_width=0,
                cursor="hand2",
            )
            ehdr.grid_columnconfigure(0, weight=1)
            self._trans_extra_inc_title_lbl = ctk.CTkLabel(
                ehdr,
                text="",
                font=self.fonts["12b"],
                text_color=UI_THEME["rec_paid_accent"],
                anchor="w",
                cursor="hand2",
            )
            self._trans_extra_inc_title_lbl.grid(row=0, column=0, padx=(8, 8), pady=5, sticky="w")
            self._trans_extra_inc_meta_lbl = ctk.CTkLabel(
                ehdr,
                text="",
                font=self.fonts["12b"],
                text_color=UI_THEME["success"],
                anchor="e",
                cursor="hand2",
            )
            self._trans_extra_inc_meta_lbl.grid(row=0, column=1, padx=(8, 6), pady=5, sticky="e")
            self._trans_extra_inc_toggle_btn = ctk.CTkButton(
                ehdr,
                text=self._t("btn_minimize_rec"),
                width=86,
                height=24,
                corner_radius=7,
                font=self.fonts["11b"],
                fg_color=UI_THEME["btn_paid_bg"],
                hover_color=UI_THEME["btn_paid_hover"],
                text_color=UI_THEME["btn_paid_fg"],
                command=self.toggle_extra_income_section,
            )
            self._trans_extra_inc_toggle_btn.grid(row=0, column=2, padx=(4, 6), pady=4, sticky="e")
            _ToolTip(
                self._trans_extra_inc_toggle_btn,
                lambda: self._t(
                    "tip_extra_inc_expand" if self.extra_income_collapsed else "tip_extra_inc_minimize"
                ),
            )
            for w in (ehdr, self._trans_extra_inc_title_lbl, self._trans_extra_inc_meta_lbl):
                w.bind("<Button-1>", lambda _e: self.toggle_extra_income_section())
            self._trans_extra_inc_header = ehdr

        if self._trans_extra_inc_divider is None:
            self._trans_extra_inc_divider = ctk.CTkFrame(
                self.scroll_frame,
                height=2,
                corner_radius=1,
                fg_color=UI_THEME["rec_paid_border"],
            )

        if self._trans_rec_header is None:
            hdr = ctk.CTkFrame(
                self.scroll_frame,
                fg_color="transparent",
                corner_radius=9,
                border_width=0,
                cursor="hand2",
            )
            hdr.grid_columnconfigure(0, weight=1)
            self._trans_rec_title_lbl = ctk.CTkLabel(
                hdr,
                text="",
                font=self.fonts["12b"],
                text_color=UI_THEME["rec_accent"],
                anchor="w",
                cursor="hand2",
            )
            self._trans_rec_title_lbl.grid(row=0, column=0, padx=(8, 8), pady=5, sticky="w")
            self._trans_rec_meta_lbl = ctk.CTkLabel(
                hdr,
                text="",
                font=self.fonts["11b"],
                text_color=UI_THEME["rec_accent"],
                anchor="e",
                cursor="hand2",
            )
            self._trans_rec_meta_lbl.grid(row=0, column=1, padx=(8, 6), pady=5, sticky="e")
            self._trans_rec_folders_btn = ctk.CTkButton(
                hdr,
                text=self._t("btn_manage_rec_groups"),
                width=82,
                height=24,
                corner_radius=7,
                font=self.fonts["11b"],
                fg_color=UI_THEME["surface_alt"],
                hover_color=UI_THEME["ghost_hover"],
                text_color=UI_THEME["text"],
                border_width=1,
                border_color=UI_THEME["border"],
                state="disabled" if self.view_mode else "normal",
                command=self.open_recurring_groups_manager,
            )
            self._trans_rec_folders_btn.grid(row=0, column=2, padx=(4, 2), pady=4, sticky="e")
            _ToolTip(self._trans_rec_folders_btn, lambda: self._t("rg_title"))
            self._trans_rec_toggle_btn = ctk.CTkButton(
                hdr,
                text=self._t("btn_minimize_rec"),
                width=86,
                height=24,
                corner_radius=7,
                font=self.fonts["11b"],
                fg_color=UI_THEME["badge_rec_bg"],
                hover_color=UI_THEME["btn_unpaid_hover"],
                text_color=UI_THEME["badge_rec_fg"],
                command=self.toggle_recurring_section,
            )
            self._trans_rec_toggle_btn.grid(row=0, column=3, padx=(4, 6), pady=4, sticky="e")
            _ToolTip(
                self._trans_rec_toggle_btn,
                lambda: self._t("tip_rec_expand" if self.recurring_bills_collapsed else "tip_rec_minimize"),
            )
            for w in (hdr, self._trans_rec_title_lbl, self._trans_rec_meta_lbl):
                w.bind("<Button-1>", lambda _e: self.toggle_recurring_section())
            self._trans_rec_header = hdr

        if self._trans_section_divider is None:
            self._trans_section_divider = ctk.CTkFrame(
                self.scroll_frame,
                height=2,
                corner_radius=1,
                fg_color=UI_THEME["border_strong"],
            )

        if self._trans_other_header is None:
            hdr = ctk.CTkFrame(self.scroll_frame, fg_color="transparent")
            hdr.grid_columnconfigure(0, weight=1)
            self._trans_other_title_lbl = ctk.CTkLabel(
                hdr,
                text="",
                font=self.fonts["12b"],
                text_color=UI_THEME["muted"],
                anchor="w",
            )
            self._trans_other_title_lbl.grid(row=0, column=0, padx=(6, 8), sticky="w")
            self._trans_other_meta_lbl = ctk.CTkLabel(
                hdr,
                text="",
                font=self.fonts["11b"],
                text_color=UI_THEME["muted"],
                anchor="e",
            )
            self._trans_other_meta_lbl.grid(row=0, column=1, padx=(8, 6), sticky="e")
            self._trans_other_header = hdr

    def _render_trans_chunk(self, gen, render_items, start_idx, action_state):
        self._trans_chunk_after_id = None
        if gen != self._trans_render_gen:
            return
        end_idx = min(len(render_items), start_idx + TRANS_CHUNK_SIZE)
        for idx in range(start_idx, end_idx):
            if idx < len(self._trans_row_pool):
                slot = self._trans_row_pool[idx]
            else:
                slot = self._create_trans_row()
                self._trans_row_pool.append(slot)
            grid_row, item, indented = render_items[idx]
            self._bind_trans_row(slot, grid_row, item, action_state, indented=indented)

        if end_idx < len(render_items):
            self._trans_chunk_after_id = self.after(
                1, self._render_trans_chunk, gen, render_items, end_idx, action_state
            )

    def render_transactions_list(self, reset_scroll=False):
        self._dirty_tabs["trans"] = False
        self._trans_render_gen += 1
        gen = self._trans_render_gen

        if self._trans_chunk_after_id is not None:
            try:
                self.after_cancel(self._trans_chunk_after_id)
            except Exception:
                pass
            self._trans_chunk_after_id = None

        if reset_scroll and hasattr(self.scroll_frame, "_parent_canvas"):
            try:
                self.scroll_frame._parent_canvas.yview_moveto(0.0)
            except Exception:
                pass

        search_query = self.search_entry.get().strip().lower()
        self._last_search_query = search_query

        type_f = self.current_type_filter
        nec_f = self.current_necessity_filter
        cat_f = self.current_category_filter

        # Show Reset Filters button only when any filter or search is active
        filters_active = bool(
            search_query
            or type_f != "All"
            or nec_f != "All Needs/Wants"
            or cat_f != "All Categories"
            or self.sort_by != "Newest Date"
        )
        if filters_active:
            if not self.reset_filters_btn.winfo_manager():
                self.reset_filters_btn.pack(side="left", padx=(0, 6))
        elif self.reset_filters_btn.winfo_manager():
            self.reset_filters_btn.pack_forget()

        filtered = []
        filtered_sum = 0.0
        for item in self.entries:
            if type_f != "All" and item.get("type") != type_f:
                continue
            if nec_f != "All Needs/Wants" and item.get("necessity", "Essential") != nec_f:
                continue
            if cat_f != "All Categories" and item.get("category") != cat_f:
                continue
            if search_query:
                raw_cat = item.get("category", "")
                rec_grp = self._get_entry_recurring_group(item).lower() if item.get("recurring_id") is not None else ""
                if (
                    search_query not in item.get("description", "").lower()
                    and search_query not in raw_cat.lower()
                    and search_query not in tr_category(self.language, raw_cat).lower()
                    and search_query not in item.get("comment", "").lower()
                    and (not rec_grp or search_query not in rec_grp)
                ):
                    continue
            filtered.append(item)
            filtered_sum += float(item.get("price", 0.0))

        # Filter additional / side income entries (visible when type filter is All)
        filtered_extra = []
        if type_f == "All":
            for inc in self.extra_incomes:
                if search_query:
                    raw_tag = str(inc.get("tag", "") or "")
                    if (
                        search_query not in raw_tag.lower()
                        and search_query not in tr_income_tag(self.language, raw_tag).lower()
                        and search_query not in str(inc.get("comment", "") or "").lower()
                        and search_query not in str(inc.get("date", "") or "").lower()
                    ):
                        continue
                filtered_extra.append(inc)

        if self.sort_by == "Newest Date":
            filtered.sort(key=lambda x: str(x.get("date", "")), reverse=True)
            filtered_extra.sort(key=lambda x: (str(x.get("date", "")), int(x.get("id", 0) or 0)), reverse=True)
        elif self.sort_by == "Oldest Date":
            filtered.sort(key=lambda x: str(x.get("date", "")))
            filtered_extra.sort(key=lambda x: (str(x.get("date", "")), int(x.get("id", 0) or 0)))
        elif self.sort_by == "Highest Price":
            filtered.sort(key=lambda x: float(x.get("price", 0.0)), reverse=True)
            filtered_extra.sort(key=lambda x: float(x.get("amount", 0.0)), reverse=True)
        elif self.sort_by == "Lowest Price":
            filtered.sort(key=lambda x: float(x.get("price", 0.0)))
            filtered_extra.sort(key=lambda x: float(x.get("amount", 0.0)))

        count_text = (
            self._t(
                "count_entries_filtered",
                shown=len(filtered),
                total=len(self.entries),
                cur=self.currency,
                amount=f"{filtered_sum:,.2f}",
            )
            if len(filtered) != len(self.entries)
            else self._t(
                "count_entries_all",
                total=len(self.entries),
                cur=self.currency,
                amount=f"{filtered_sum:,.2f}",
            )
        )
        self._set_label_cached("trans_count", self.count_label, count_text)

        if not filtered and not filtered_extra:
            self._hide_trans_section_chrome()
            for slot in self._trans_row_pool:
                if slot["visible"]:
                    slot["frame"].grid_remove()
                    slot["visible"] = False
            empty_msg = (
                self._t("empty_trans_filtered")
                if (self.entries or self.extra_incomes)
                else self._t("empty_trans_none")
            )
            if self._trans_empty_label is None:
                self._trans_empty_label = ctk.CTkLabel(
                    self.scroll_frame,
                    text=empty_msg,
                    text_color=UI_THEME["muted"],
                    font=self.fonts["13"],
                    justify="center",
                )
            else:
                self._trans_empty_label.configure(text=empty_msg)
            self._trans_empty_label.grid(row=0, column=0, pady=36)
            return

        if self._trans_empty_label is not None:
            self._trans_empty_label.grid_remove()

        # Separate recurring bills and other expenses into clear sections
        recurring_items = [x for x in filtered if x.get("recurring_id") is not None]
        other_items = [x for x in filtered if x.get("recurring_id") is None]

        self._ensure_trans_section_headers()
        action_state = "disabled" if self.view_mode else "normal"
        next_row = 0
        render_items = []
        used_group_headers = 0
        used_extra_rows = 0

        # Section 0: Collapsible Additional / Side Income
        if filtered_extra:
            inc_collapsed = bool(self.extra_income_collapsed)
            inc_sum = sum(float(x.get("amount", 0.0) or 0.0) for x in filtered_extra)
            self._trans_extra_inc_header.configure(
                fg_color=UI_THEME["rec_paid_bg"] if inc_collapsed else "transparent",
                border_width=1 if inc_collapsed else 0,
                border_color=UI_THEME["rec_paid_border"],
            )
            self._trans_extra_inc_title_lbl.configure(
                text=self._t("trans_sec_extra_income", count=len(filtered_extra)),
            )
            self._trans_extra_inc_meta_lbl.configure(
                text=self._t("trans_sec_extra_income_meta", cur=self.currency, amount=f"{inc_sum:,.2f}"),
            )
            self._trans_extra_inc_toggle_btn.configure(
                text=self._t("btn_expand_rec" if inc_collapsed else "btn_minimize_rec"),
            )
            self._trans_extra_inc_header.grid(
                row=next_row,
                column=0,
                padx=(2, 4),
                pady=(2, 4 if not inc_collapsed else 2),
                sticky="ew",
            )
            next_row += 1
            if not inc_collapsed:
                for inc in filtered_extra:
                    if used_extra_rows < len(self._extra_inc_row_pool):
                        eslot = self._extra_inc_row_pool[used_extra_rows]
                    else:
                        eslot = self._create_extra_inc_row()
                        self._extra_inc_row_pool.append(eslot)
                    self._bind_extra_inc_row(eslot, next_row, inc, action_state)
                    used_extra_rows += 1
                    next_row += 1
        else:
            self._trans_extra_inc_header.grid_remove()

        for idx in range(used_extra_rows, len(self._extra_inc_row_pool)):
            eslot = self._extra_inc_row_pool[idx]
            if eslot["visible"]:
                eslot["frame"].grid_remove()
                eslot["visible"] = False

        if filtered_extra and filtered:
            ediv_pad = (6, 6) if self.extra_income_collapsed else (8, 8)
            self._trans_extra_inc_divider.grid(row=next_row, column=0, padx=(8, 10), pady=ediv_pad, sticky="ew")
            next_row += 1
        else:
            self._trans_extra_inc_divider.grid_remove()

        if recurring_items:
            collapsed = bool(self.recurring_bills_collapsed)
            rec_sum = sum(float(x.get("price", 0.0)) for x in recurring_items)
            rec_paid = sum(1 for x in recurring_items if x.get("paid"))
            all_paid = rec_paid == len(recurring_items)
            rec_meta_color = UI_THEME["success"] if all_paid else UI_THEME["rec_accent"]
            rec_title_color = UI_THEME["rec_paid_accent"] if (collapsed and all_paid) else UI_THEME["rec_accent"]
            self._trans_rec_header.configure(
                fg_color=(UI_THEME["rec_paid_bg"] if all_paid else UI_THEME["rec_bg"]) if collapsed else "transparent",
                border_width=1 if collapsed else 0,
                border_color=UI_THEME["rec_paid_border"] if all_paid else UI_THEME["rec_border"],
            )
            self._trans_rec_title_lbl.configure(
                text=self._t("trans_sec_recurring", count=len(recurring_items)),
                text_color=rec_title_color,
            )
            self._trans_rec_meta_lbl.configure(
                text=self._t(
                    "trans_sec_recurring_meta",
                    paid=rec_paid,
                    total=len(recurring_items),
                    cur=self.currency,
                    amount=f"{rec_sum:,.2f}",
                ),
                text_color=rec_meta_color,
            )
            self._trans_rec_folders_btn.configure(
                text=self._t("btn_manage_rec_groups"),
                state="disabled" if self.view_mode else "normal",
            )
            self._trans_rec_toggle_btn.configure(
                text=self._t("btn_expand_rec" if collapsed else "btn_minimize_rec"),
                fg_color=UI_THEME["btn_paid_bg"] if all_paid else UI_THEME["badge_rec_bg"],
                hover_color=UI_THEME["btn_paid_hover"] if all_paid else UI_THEME["btn_unpaid_hover"],
                text_color=UI_THEME["btn_paid_fg"] if all_paid else UI_THEME["badge_rec_fg"],
            )
            self._trans_rec_header.grid(
                row=next_row,
                column=0,
                padx=(2, 4),
                pady=(2, 4 if not collapsed else 2),
                sticky="ew",
            )
            next_row += 1
            if not collapsed:
                has_groups, buckets = self._bucket_recurring_items(recurring_items, is_entries=True)
                if has_groups:
                    for g_idx, (gkey, gname, g_items) in enumerate(buckets):
                        if used_group_headers < len(self._trans_group_header_pool):
                            gslot = self._trans_group_header_pool[used_group_headers]
                        else:
                            gslot = self._create_trans_group_header()
                            self._trans_group_header_pool.append(gslot)
                        used_group_headers += 1

                        g_collapsed = gkey in self.collapsed_recurring_groups
                        g_sum = sum(float(x.get("price", 0.0)) for x in g_items)
                        g_paid = sum(1 for x in g_items if x.get("paid"))
                        g_all_paid = g_paid == len(g_items)
                        g_title = (
                            self._t("trans_sec_rec_group", name=gname, count=len(g_items))
                            if gname
                            else self._t("trans_sec_rec_ungrouped", count=len(g_items))
                        )
                        g_meta = self._t(
                            "trans_sec_recurring_meta",
                            paid=g_paid,
                            total=len(g_items),
                            cur=self.currency,
                            amount=f"{g_sum:,.2f}",
                        )
                        g_btn_txt = self._t("btn_expand_rec" if g_collapsed else "btn_minimize_rec")
                        gsig = (
                            gkey,
                            g_title,
                            g_meta,
                            g_btn_txt,
                            g_collapsed,
                            g_all_paid,
                            self.color_theme,
                            self.theme_mode,
                        )
                        gslot["group_key"] = gkey
                        gslot["collapsed"] = g_collapsed
                        if gslot["sig"] != gsig:
                            gslot["frame"].configure(
                                fg_color=(
                                    (UI_THEME["rec_paid_bg"] if g_all_paid else UI_THEME["rec_bg"])
                                    if g_collapsed
                                    else UI_THEME["surface_alt"]
                                ),
                                border_color=UI_THEME["rec_paid_border"] if g_all_paid else UI_THEME["rec_border"],
                            )
                            gslot["title_lbl"].configure(
                                text=g_title,
                                text_color=UI_THEME["rec_paid_accent"] if g_all_paid else UI_THEME["rec_accent"],
                            )
                            gslot["meta_lbl"].configure(
                                text=g_meta,
                                text_color=UI_THEME["success"] if g_all_paid else UI_THEME["rec_accent"],
                            )
                            gslot["toggle_btn"].configure(
                                text=g_btn_txt,
                                fg_color=UI_THEME["btn_paid_bg"] if g_all_paid else UI_THEME["badge_rec_bg"],
                                hover_color=UI_THEME["btn_paid_hover"] if g_all_paid else UI_THEME["btn_unpaid_hover"],
                                text_color=UI_THEME["btn_paid_fg"] if g_all_paid else UI_THEME["badge_rec_fg"],
                            )
                            gslot["sig"] = gsig
                        top_pad = 2 if g_idx == 0 else 7
                        bot_pad = 2 if g_collapsed else 3
                        if not gslot["visible"] or gslot["grid_row"] != next_row:
                            gslot["frame"].grid(
                                row=next_row,
                                column=0,
                                padx=(10, 4),
                                pady=(top_pad, bot_pad),
                                sticky="ew",
                            )
                            gslot["visible"] = True
                            gslot["grid_row"] = next_row
                        next_row += 1

                        if not g_collapsed:
                            for item in g_items:
                                render_items.append((next_row, item, True))
                                next_row += 1
                else:
                    for item in recurring_items:
                        render_items.append((next_row, item, False))
                        next_row += 1
        else:
            self._trans_rec_header.grid_remove()

        # Hide excess pooled folder headers
        for idx in range(used_group_headers, len(self._trans_group_header_pool)):
            gslot = self._trans_group_header_pool[idx]
            if gslot["visible"]:
                gslot["frame"].grid_remove()
                gslot["visible"] = False

        if recurring_items and other_items:
            div_pad = (6, 6) if self.recurring_bills_collapsed else (10, 8)
            self._trans_section_divider.grid(row=next_row, column=0, padx=(8, 10), pady=div_pad, sticky="ew")
            next_row += 1
        else:
            self._trans_section_divider.grid_remove()

        if other_items:
            other_sum = sum(float(x.get("price", 0.0)) for x in other_items)
            self._trans_other_title_lbl.configure(
                text=self._t("trans_sec_other", count=len(other_items))
            )
            self._trans_other_meta_lbl.configure(text=f"{self.currency}{other_sum:,.2f}")
            top_pad = 0 if recurring_items else 2
            self._trans_other_header.grid(row=next_row, column=0, padx=(2, 4), pady=(top_pad, 4), sticky="ew")
            next_row += 1
            for item in other_items:
                render_items.append((next_row, item, False))
                next_row += 1
        else:
            self._trans_other_header.grid_remove()

        sync_end = min(len(render_items), TRANS_SYNC_BATCH)
        for idx in range(sync_end):
            if idx < len(self._trans_row_pool):
                slot = self._trans_row_pool[idx]
            else:
                slot = self._create_trans_row()
                self._trans_row_pool.append(slot)
            grid_row, item, indented = render_items[idx]
            self._bind_trans_row(slot, grid_row, item, action_state, indented=indented)

        # Hide excess pooled rows beyond total filtered count
        for idx in range(len(render_items), len(self._trans_row_pool)):
            slot = self._trans_row_pool[idx]
            if slot["visible"]:
                slot["frame"].grid_remove()
                slot["visible"] = False

        # Trim pool if it grew far above MAX_TRANS_POOL
        if len(self._trans_row_pool) > MAX_TRANS_POOL and len(render_items) <= MAX_TRANS_POOL:
            for slot in self._trans_row_pool[MAX_TRANS_POOL:]:
                slot["frame"].destroy()
            del self._trans_row_pool[MAX_TRANS_POOL:]

        # Incrementally render remaining rows without blocking the UI thread
        if sync_end < len(render_items):
            self._trans_chunk_after_id = self.after(
                1, self._render_trans_chunk, gen, render_items, sync_end, action_state
            )

    # --- Pooled Recurring Bills List Renderer ---
    def _create_rec_row(self):
        slot = {
            "bill_id": None,
            "sig": None,
            "status_color": None,
            "nec_is_want": None,
            "action_state": "normal",
            "has_comment": False,
            "visible": False,
            "grid_row": None,
            "indented": False,
            "comment_lbl": None,
        }
        row = ctk.CTkFrame(self.recurring_scroll, **_card_kwargs(radius=10, surface="surface_alt"))
        row.grid_columnconfigure(1, weight=1)

        status_lbl = ctk.CTkLabel(row, text="", font=self.fonts["11b"], width=158, anchor="w")
        status_lbl.grid(row=0, column=0, padx=(12, 6), pady=9, sticky="w")

        info_lbl = ctk.CTkLabel(
            row, text="", font=self.fonts["13"], text_color=UI_THEME["text"], anchor="w"
        )
        info_lbl.grid(row=0, column=1, padx=6, pady=9, sticky="ew")

        nec_lbl = ctk.CTkLabel(
            row,
            text="",
            font=self.fonts["10b"],
            width=76,
            height=22,
            corner_radius=6,
        )
        nec_lbl.grid(row=0, column=2, padx=4, pady=9)

        price_lbl = ctk.CTkLabel(
            row, text="", font=self.fonts["13b"], text_color=UI_THEME["text"], width=108, anchor="e"
        )
        price_lbl.grid(row=0, column=3, padx=6, pady=9)

        edit_btn = ctk.CTkButton(
            row,
            text="✎",
            width=28,
            height=26,
            corner_radius=7,
            fg_color="transparent",
            hover_color=UI_THEME["ghost_hover"],
            text_color=UI_THEME["muted"],
            command=lambda s=slot: self.start_edit_recurring_bill(s["bill_id"]),
        )
        edit_btn.grid(row=0, column=4, padx=(2, 2), pady=9)

        del_btn = ctk.CTkButton(
            row,
            text="✕",
            width=28,
            height=26,
            corner_radius=7,
            fg_color="transparent",
            hover_color=UI_THEME["danger"],
            text_color=UI_THEME["danger"],
            command=lambda s=slot: self.delete_recurring_bill(s["bill_id"]),
        )
        del_btn.grid(row=0, column=5, padx=(2, 10), pady=9)

        slot.update(
            {
                "frame": row,
                "status_lbl": status_lbl,
                "info_lbl": info_lbl,
                "nec_lbl": nec_lbl,
                "price_lbl": price_lbl,
                "edit_btn": edit_btn,
                "del_btn": del_btn,
                "row_widgets": (status_lbl, info_lbl, nec_lbl, price_lbl, edit_btn, del_btn),
            }
        )
        return slot

    def _create_rec_group_header(self):
        hdr = ctk.CTkFrame(
            self.recurring_scroll,
            fg_color=UI_THEME["rec_bg"],
            corner_radius=8,
            border_width=1,
            border_color=UI_THEME["rec_border"],
        )
        hdr.grid_columnconfigure(0, weight=1)
        title_lbl = ctk.CTkLabel(
            hdr,
            text="",
            font=self.fonts["12b"],
            text_color=UI_THEME["rec_accent"],
            anchor="w",
        )
        title_lbl.grid(row=0, column=0, padx=(10, 8), pady=5, sticky="w")
        meta_lbl = ctk.CTkLabel(
            hdr,
            text="",
            font=self.fonts["11b"],
            text_color=UI_THEME["rec_accent"],
            anchor="e",
        )
        meta_lbl.grid(row=0, column=1, padx=(8, 10), pady=5, sticky="e")
        return {
            "frame": hdr,
            "title_lbl": title_lbl,
            "meta_lbl": meta_lbl,
            "sig": None,
            "visible": False,
            "grid_row": None,
        }

    def _bind_rec_row(self, idx, grid_row, bill, indented, ref_month, p_s, p_e, action_state):
        if idx < len(self._rec_row_pool):
            slot = self._rec_row_pool[idx]
        else:
            slot = self._create_rec_row()
            self._rec_row_pool.append(slot)
        self._flush_single_row_retheme(slot["frame"])

        bid = bill.get("id")
        comment_text = (bill.get("comment") or "").strip()
        has_comment = bool(comment_text)
        status_text, status_color = _recurring_bill_status(
            bill, ref_month, lang=self.language, period_start=p_s, period_end=p_e
        )
        start_s = bill.get("start_date", "")
        end_s = (bill.get("end_date") or "").strip() or self._t("rec_ongoing_word")
        nec = bill.get("necessity", "Essential")
        is_want = nec == "Unnecessary"
        cat_disp = tr_category(self.language, bill.get("category", "Other"))
        info_text = f"{bill['description']}   •   {cat_disp}   •   {start_s} → {end_s}"
        price_text = f"{self.currency}{bill['price']:,.2f}{self._t('per_month_suffix')}"

        sig = (
            bid,
            status_text,
            status_color,
            info_text,
            is_want,
            price_text,
            comment_text,
            action_state,
            self.language,
            self.color_theme,
        )
        if slot["sig"] != sig:
            slot["bill_id"] = bid
            if slot["status_color"] != status_color:
                slot["status_lbl"].configure(text=status_text, text_color=status_color)
                slot["status_color"] = status_color
            else:
                slot["status_lbl"].configure(text=status_text)

            slot["info_lbl"].configure(text=info_text)

            nec_key = (is_want, self.language, self.color_theme)
            if slot["nec_is_want"] != nec_key:
                slot["nec_lbl"].configure(
                    text=self._t("badge_want") if is_want else self._t("badge_need"),
                    fg_color=UI_THEME["badge_want_bg"] if is_want else UI_THEME["badge_need_bg"],
                    text_color=UI_THEME["badge_want_fg"] if is_want else UI_THEME["badge_need_fg"],
                )
                slot["nec_is_want"] = nec_key

            slot["price_lbl"].configure(text=price_text)

            if slot["action_state"] != action_state:
                slot["edit_btn"].configure(state=action_state)
                slot["del_btn"].configure(state=action_state)
                slot["action_state"] = action_state

            if slot["has_comment"] != has_comment:
                top_pad = (9, 2) if has_comment else 9
                for w in slot["row_widgets"]:
                    w.grid_configure(pady=top_pad)
                slot["has_comment"] = has_comment

            if has_comment:
                c_lbl = slot["comment_lbl"]
                if c_lbl is None:
                    c_lbl = ctk.CTkLabel(
                        slot["frame"],
                        text=f"💬 {comment_text}",
                        font=self.fonts["11"],
                        text_color=UI_THEME["muted"],
                        anchor="w",
                        justify="left",
                        wraplength=760,
                    )
                    c_lbl.grid(row=1, column=1, columnspan=5, padx=(6, 12), pady=(0, 8), sticky="ew")
                    slot["comment_lbl"] = c_lbl
                else:
                    c_lbl.configure(text=f"💬 {comment_text}")
                    c_lbl.grid(row=1, column=1, columnspan=5, padx=(6, 12), pady=(0, 8), sticky="ew")
            elif slot["comment_lbl"] is not None:
                slot["comment_lbl"].grid_remove()

            slot["sig"] = sig

        if not slot["visible"] or slot["grid_row"] != grid_row or slot["indented"] != indented:
            slot["frame"].grid(
                row=grid_row,
                column=0,
                padx=(14, 2) if indented else 2,
                pady=4,
                sticky="ew",
            )
            slot["visible"] = True
            slot["grid_row"] = grid_row
            slot["indented"] = indented

    def _render_rec_chunk(self, gen, render_rows, start_idx, ref_month, p_s, p_e, action_state):
        self._rec_chunk_after_id = None
        if gen != self._rec_render_gen:
            return
        end_idx = min(start_idx + REC_CHUNK_SIZE, len(render_rows))
        for idx in range(start_idx, end_idx):
            grid_row, bill, indented = render_rows[idx]
            self._bind_rec_row(idx, grid_row, bill, indented, ref_month, p_s, p_e, action_state)
        if end_idx < len(render_rows):
            self._rec_chunk_after_id = self.after(
                1,
                lambda: self._render_rec_chunk(gen, render_rows, end_idx, ref_month, p_s, p_e, action_state),
            )

    def render_recurring_bills_list(self):
        self._dirty_tabs["recurring"] = False
        self._rec_render_gen += 1
        gen = self._rec_render_gen
        if self._rec_chunk_after_id is not None:
            try:
                self.after_cancel(self._rec_chunk_after_id)
            except Exception:
                pass
            self._rec_chunk_after_id = None

        ref_month = (
            self.active_display_month
            if self.view_mode and MONTH_KEY_RE.match(self.active_display_month)
            else self.current_month
        )
        p_s, p_e = self.period_start, self.period_end
        active_total = sum(
            float(b["price"]) for b in self.recurring_bills if _is_recurring_bill_active(b, ref_month, p_s, p_e)
        )
        self._set_label_cached(
            "rec_total",
            self.rec_total_label,
            self._t(
                "rec_active_total",
                month=self.format_period(ref_month, compact=True),
                cur=self.currency,
                amount=f"{active_total:,.2f}",
            ),
        )
        self._set_label_cached(
            "rec_header",
            self.rec_list_header,
            self._t("rec_list_header", count=len(self.recurring_bills)),
        )

        if not self.recurring_bills:
            for gslot in self._rec_group_header_pool:
                if gslot["visible"]:
                    gslot["frame"].grid_remove()
                    gslot["visible"] = False
            for slot in self._rec_row_pool:
                if slot["visible"]:
                    slot["frame"].grid_remove()
                    slot["visible"] = False
            if self._rec_empty_label is None:
                self._rec_empty_label = ctk.CTkLabel(
                    self.recurring_scroll,
                    text=self._t("rec_empty"),
                    text_color=UI_THEME["muted"],
                    font=self.fonts["12"],
                    justify="center",
                )
            else:
                self._rec_empty_label.configure(text=self._t("rec_empty"))
            self._rec_empty_label.grid(row=0, column=0, pady=36)
            return

        if self._rec_empty_label is not None:
            self._rec_empty_label.grid_remove()

        action_state = "disabled" if self.view_mode else "normal"
        has_groups, buckets = self._bucket_recurring_items(self.recurring_bills, is_entries=False)

        render_rows = []
        used_gheaders = 0
        next_row = 0

        if has_groups:
            for g_idx, (_gkey, gname, g_bills) in enumerate(buckets):
                if used_gheaders < len(self._rec_group_header_pool):
                    gslot = self._rec_group_header_pool[used_gheaders]
                else:
                    gslot = self._create_rec_group_header()
                    self._rec_group_header_pool.append(gslot)
                used_gheaders += 1

                g_title = (
                    self._t("trans_sec_rec_group", name=gname, count=len(g_bills))
                    if gname
                    else self._t("trans_sec_rec_ungrouped", count=len(g_bills))
                )
                g_sum = sum(float(b["price"]) for b in g_bills)
                g_meta = f"{self.currency}{g_sum:,.2f}{self._t('per_month_suffix')}"
                gsig = (g_title, g_meta, self.color_theme, self.theme_mode)
                if gslot["sig"] != gsig:
                    gslot["frame"].configure(
                        fg_color=UI_THEME["rec_bg"],
                        border_color=UI_THEME["rec_border"],
                    )
                    gslot["title_lbl"].configure(text=g_title, text_color=UI_THEME["rec_accent"])
                    gslot["meta_lbl"].configure(text=g_meta, text_color=UI_THEME["rec_accent"])
                    gslot["sig"] = gsig
                top_pad = 2 if g_idx == 0 else 10
                if not gslot["visible"] or gslot["grid_row"] != next_row:
                    gslot["frame"].grid(row=next_row, column=0, padx=2, pady=(top_pad, 4), sticky="ew")
                    gslot["visible"] = True
                    gslot["grid_row"] = next_row
                next_row += 1

                for bill in g_bills:
                    render_rows.append((next_row, bill, True))
                    next_row += 1
        else:
            for bill in self.recurring_bills:
                render_rows.append((next_row, bill, False))
                next_row += 1

        for idx in range(used_gheaders, len(self._rec_group_header_pool)):
            gslot = self._rec_group_header_pool[idx]
            if gslot["visible"]:
                gslot["frame"].grid_remove()
                gslot["visible"] = False

        for idx in range(len(render_rows), len(self._rec_row_pool)):
            slot = self._rec_row_pool[idx]
            if slot["visible"]:
                slot["frame"].grid_remove()
                slot["visible"] = False

        sync_limit = (
            len(render_rows)
            if len(self._rec_row_pool) >= len(render_rows) and len(render_rows) <= 40
            else min(REC_SYNC_BATCH, len(render_rows))
        )
        for idx in range(sync_limit):
            grid_row, bill, indented = render_rows[idx]
            self._bind_rec_row(idx, grid_row, bill, indented, ref_month, p_s, p_e, action_state)

        if sync_limit < len(render_rows):
            self._rec_chunk_after_id = self.after(
                1,
                lambda: self._render_rec_chunk(gen, render_rows, sync_limit, ref_month, p_s, p_e, action_state),
            )

    # --- Pooled Wishlist & Resisted Lists Renderer ---
    def _create_wish_card(self):
        slot = {
            "wish_id": None,
            "sig": None,
            "meta_color": None,
            "action_state": "normal",
            "visible": False,
            "lang": self.language,
        }
        card = ctk.CTkFrame(self.wishlist_scroll, **_card_kwargs(radius=10, surface="surface_alt"))
        card.grid_columnconfigure(0, weight=1)

        title_lbl = ctk.CTkLabel(
            card, text="", font=self.fonts["13b"], text_color=UI_THEME["text"], anchor="w"
        )
        title_lbl.grid(row=0, column=0, padx=12, pady=(9, 2), sticky="ew")

        meta_lbl = ctk.CTkLabel(card, text="", font=self.fonts["11"], anchor="w")
        meta_lbl.grid(row=1, column=0, padx=12, pady=(0, 7), sticky="ew")

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.grid(row=2, column=0, padx=12, pady=(0, 9), sticky="ew")

        resist_btn = ctk.CTkButton(
            btn_row,
            text=self._t("btn_wish_resist"),
            height=28,
            width=148,
            corner_radius=8,
            fg_color=UI_THEME["success"],
            hover_color=UI_THEME["success_hover"],
            font=self.fonts["11b"],
            command=lambda s=slot: self.resist_wishlist_item(s["wish_id"]),
        )
        resist_btn.pack(side="left", padx=(0, 6))

        buy_btn = ctk.CTkButton(
            btn_row,
            text=self._t("btn_wish_buy"),
            height=28,
            width=92,
            corner_radius=8,
            fg_color=UI_THEME["warning_btn"],
            hover_color=UI_THEME["warning_btn_hover"],
            font=self.fonts["11b"],
            command=lambda s=slot: self.buy_wishlist_item(s["wish_id"]),
        )
        buy_btn.pack(side="left", padx=(0, 6))

        del_btn = ctk.CTkButton(
            btn_row,
            text="✕",
            height=28,
            width=28,
            corner_radius=8,
            fg_color="transparent",
            hover_color=UI_THEME["danger"],
            text_color=UI_THEME["muted"],
            command=lambda s=slot: self.remove_wishlist_item(s["wish_id"]),
        )
        del_btn.pack(side="right")

        slot.update(
            {
                "frame": card,
                "title_lbl": title_lbl,
                "meta_lbl": meta_lbl,
                "resist_btn": resist_btn,
                "buy_btn": buy_btn,
                "del_btn": del_btn,
            }
        )
        return slot

    def _create_resisted_row(self):
        slot = {
            "res_id": None,
            "sig": None,
            "action_state": "normal",
            "visible": False,
        }
        row = ctk.CTkFrame(self.resisted_scroll, **_card_kwargs(radius=10, surface="surface_alt"))
        row.grid_columnconfigure(1, weight=1)

        date_lbl = ctk.CTkLabel(
            row, text="", font=self.fonts["11"], text_color=UI_THEME["muted"], width=78, anchor="w"
        )
        date_lbl.grid(row=0, column=0, padx=(12, 4), pady=8)

        desc_lbl = ctk.CTkLabel(
            row, text="", font=self.fonts["12b"], text_color=UI_THEME["text"], anchor="w"
        )
        desc_lbl.grid(row=0, column=1, padx=4, pady=8, sticky="ew")

        price_lbl = ctk.CTkLabel(
            row, text="", font=self.fonts["12b"], text_color=UI_THEME["success"], width=86, anchor="e"
        )
        price_lbl.grid(row=0, column=2, padx=6, pady=8)

        del_btn = ctk.CTkButton(
            row,
            text="✕",
            width=28,
            height=26,
            corner_radius=8,
            fg_color="transparent",
            hover_color=UI_THEME["danger"],
            text_color=UI_THEME["muted"],
            command=lambda s=slot: self.remove_resisted_item(s["res_id"]),
        )
        del_btn.grid(row=0, column=3, padx=(2, 10), pady=8)

        slot.update(
            {
                "frame": row,
                "date_lbl": date_lbl,
                "desc_lbl": desc_lbl,
                "price_lbl": price_lbl,
                "del_btn": del_btn,
            }
        )
        return slot

    def _bind_wish_row(self, idx, item, now, hourly_rate, action_state):
        if idx < len(self._wish_row_pool):
            slot = self._wish_row_pool[idx]
        else:
            slot = self._create_wish_card()
            self._wish_row_pool.append(slot)
        self._flush_single_row_retheme(slot["frame"])

        wid = item.get("id")
        rem_sec, status_str = _format_cooldown_remaining(
            item.get("created_at", ""),
            item.get("cooldown_hours", 48),
            now=now,
            lang=self.language,
        )
        if hourly_rate > 0:
            item_price = float(item["price"])
            pct_base = self.salary if self.salary > 0 else (self.default_salary if self.default_salary > 0 else 1.0)
            work_str = self._t(
                "wish_work_hrs",
                hrs=f"{item_price / hourly_rate:.1f}",
                pct=f"{(item_price / pct_base) * 100:.1f}",
            )
        else:
            work_str = ""
        cat_disp = tr_category(self.language, item.get("category", "Other"))
        title_text = f"{item['description']}  —  {self.currency}{item['price']:,.2f}"
        meta_text = f"{cat_disp}{work_str}  •  {status_str}"
        meta_color = UI_THEME["success"] if rem_sec <= 0 else UI_THEME["warning"]

        sig = (wid, title_text, meta_text, meta_color, action_state, self.language)
        if slot["sig"] != sig:
            slot["wish_id"] = wid
            slot["title_lbl"].configure(text=title_text)
            if slot["meta_color"] != meta_color:
                slot["meta_lbl"].configure(text=meta_text, text_color=meta_color)
                slot["meta_color"] = meta_color
            else:
                slot["meta_lbl"].configure(text=meta_text)
            if slot.get("lang") != self.language:
                slot["resist_btn"].configure(text=self._t("btn_wish_resist"))
                slot["buy_btn"].configure(text=self._t("btn_wish_buy"))
                slot["lang"] = self.language
            if slot["action_state"] != action_state:
                slot["resist_btn"].configure(state=action_state)
                slot["buy_btn"].configure(state=action_state)
                slot["del_btn"].configure(state=action_state)
                slot["action_state"] = action_state
            slot["sig"] = sig

        if not slot["visible"]:
            slot["frame"].grid(row=idx, column=0, padx=2, pady=4, sticky="ew")
            slot["visible"] = True

    def _bind_resisted_row(self, idx, item, action_state):
        if idx < len(self._res_row_pool):
            slot = self._res_row_pool[idx]
        else:
            slot = self._create_resisted_row()
            self._res_row_pool.append(slot)
        self._flush_single_row_retheme(slot["frame"])

        rid = item.get("id")
        date_text = item.get("date", "")
        cat_disp = tr_category(self.language, item.get("category", "Other"))
        desc_text = f"{item['description']} ({cat_disp})"
        price_text = f"+{self.currency}{item['price']:,.2f}"

        sig = (rid, date_text, desc_text, price_text, action_state)
        if slot["sig"] != sig:
            slot["res_id"] = rid
            slot["date_lbl"].configure(text=date_text)
            slot["desc_lbl"].configure(text=desc_text)
            slot["price_lbl"].configure(text=price_text)
            if slot["action_state"] != action_state:
                slot["del_btn"].configure(state=action_state)
                slot["action_state"] = action_state
            slot["sig"] = sig

        if not slot["visible"]:
            slot["frame"].grid(row=idx, column=0, padx=2, pady=3, sticky="ew")
            slot["visible"] = True

    def _render_impulse_chunk(self, gen, wish_items, wish_start, res_items, res_start, now, hourly_rate, action_state):
        self._impulse_chunk_after_id = None
        if gen != self._impulse_render_gen:
            return
        budget = IMPULSE_CHUNK_SIZE
        if wish_start < len(wish_items):
            w_end = min(wish_start + budget, len(wish_items))
            for idx in range(wish_start, w_end):
                self._bind_wish_row(idx, wish_items[idx], now, hourly_rate, action_state)
            budget -= (w_end - wish_start)
            wish_start = w_end
        if budget > 0 and res_start < len(res_items):
            r_end = min(res_start + budget, len(res_items))
            for idx in range(res_start, r_end):
                self._bind_resisted_row(idx, res_items[idx], action_state)
            res_start = r_end
        if wish_start < len(wish_items) or res_start < len(res_items):
            self._impulse_chunk_after_id = self.after(
                1,
                lambda: self._render_impulse_chunk(
                    gen, wish_items, wish_start, res_items, res_start, now, hourly_rate, action_state
                ),
            )

    def render_impulse_lists(self):
        self._dirty_tabs["impulse"] = False
        self._impulse_last_rendered_at = time.monotonic()
        self._impulse_render_gen += 1
        gen = self._impulse_render_gen
        if self._impulse_chunk_after_id is not None:
            try:
                self.after_cancel(self._impulse_chunk_after_id)
            except Exception:
                pass
            self._impulse_chunk_after_id = None

        action_state = "disabled" if self.view_mode else "normal"
        now = datetime.now()

        # 1. Cooling-Off Wishlist
        wish_items = list(self.wishlist)
        wish_total = sum(float(w.get("price", 0.0)) for w in wish_items)
        self._set_label_cached(
            "wish_header",
            self.wish_header,
            self._t(
                "wish_list_header",
                count=len(wish_items),
                cur=self.currency,
                total=f"{wish_total:,.2f}",
            ),
        )

        hours_base = self.work_hours_per_month if self.work_hours_per_month > 0 else WORK_HOURS_PER_MONTH
        rate_salary = self.default_salary if (self.is_initial_period and self.default_salary > 0) else self.salary
        hourly_rate = (rate_salary / hours_base) if rate_salary > 0 else 0.0
        wish_rendered = 0

        if not wish_items:
            for slot in self._wish_row_pool:
                if slot["visible"]:
                    slot["frame"].grid_remove()
                    slot["visible"] = False
            if self._wish_empty_label is None:
                self._wish_empty_label = ctk.CTkLabel(
                    self.wishlist_scroll,
                    text=self._t("wish_empty"),
                    text_color=UI_THEME["muted"],
                    font=self.fonts["12"],
                    justify="center",
                )
            else:
                self._wish_empty_label.configure(text=self._t("wish_empty"))
            self._wish_empty_label.grid(row=0, column=0, pady=28)
        else:
            if self._wish_empty_label is not None:
                self._wish_empty_label.grid_remove()
            for idx in range(len(wish_items), len(self._wish_row_pool)):
                slot = self._wish_row_pool[idx]
                if slot["visible"]:
                    slot["frame"].grid_remove()
                    slot["visible"] = False
            wish_rendered = (
                len(wish_items)
                if len(self._wish_row_pool) >= len(wish_items) and len(wish_items) <= 30
                else min(IMPULSE_SYNC_BATCH, len(wish_items))
            )
            for idx in range(wish_rendered):
                self._bind_wish_row(idx, wish_items[idx], now, hourly_rate, action_state)

        # 2. Resisted Wins List
        res_items = list(self.resisted)
        res_total = sum(float(r.get("price", 0.0)) for r in res_items)
        self._set_label_cached(
            "resisted_header",
            self.resisted_header,
            self._t(
                "resisted_list_header",
                count=len(res_items),
                cur=self.currency,
                total=f"{res_total:,.2f}",
            ),
        )

        res_rendered = 0
        if not res_items:
            for slot in self._res_row_pool:
                if slot["visible"]:
                    slot["frame"].grid_remove()
                    slot["visible"] = False
            if self._res_empty_label is None:
                self._res_empty_label = ctk.CTkLabel(
                    self.resisted_scroll,
                    text=self._t("resisted_empty"),
                    text_color=UI_THEME["muted"],
                    font=self.fonts["12"],
                    justify="center",
                )
            else:
                self._res_empty_label.configure(text=self._t("resisted_empty"))
            self._res_empty_label.grid(row=0, column=0, pady=28)
        else:
            if self._res_empty_label is not None:
                self._res_empty_label.grid_remove()
            for idx in range(len(res_items), len(self._res_row_pool)):
                slot = self._res_row_pool[idx]
                if slot["visible"]:
                    slot["frame"].grid_remove()
                    slot["visible"] = False
            res_rendered = (
                len(res_items)
                if len(self._res_row_pool) >= len(res_items) and len(res_items) <= 30
                else min(IMPULSE_SYNC_BATCH, len(res_items))
            )
            for idx in range(res_rendered):
                self._bind_resisted_row(idx, res_items[idx], action_state)

        if wish_rendered < len(wish_items) or res_rendered < len(res_items):
            self._impulse_chunk_after_id = self.after(
                1,
                lambda: self._render_impulse_chunk(
                    gen, wish_items, wish_rendered, res_items, res_rendered, now, hourly_rate, action_state
                ),
            )

    # --- Standalone Savings Vault Actions, History & Growth Charts ---
    def _estimate_monthly_essential_cost(self):
        ess_entries = sum(
            float(e.get("price", 0.0) or 0.0)
            for e in self.entries
            if e.get("necessity", "Essential") == "Essential"
        )
        if ess_entries > 0:
            return round(ess_entries, 2)
        ess_bills = sum(
            float(b.get("price", 0.0) or 0.0)
            for b in self.recurring_bills
            if b.get("necessity", "Essential") == "Essential"
        )
        return round(ess_bills, 2)

    def _get_savings_stats(self):
        return compute_savings_stats(
            self.savings_entries,
            monthly_essential_cost=self._estimate_monthly_essential_cost(),
            savings_goal=self.savings_goal,
            annual_rate_pct=self.savings_apy,
        )

    def _sav_quick_fill(self, amount):
        if self.view_mode:
            return
        cur_txt = self.sav_amount_entry.get().strip().replace(",", ".")
        try:
            cur_val = float(cur_txt) if cur_txt else 0.0
            if cur_val < 0:
                cur_val = 0.0
        except ValueError:
            cur_val = 0.0
        new_val = round(cur_val + float(amount), 2)
        self.sav_amount_entry.delete(0, "end")
        self.sav_amount_entry.insert(0, f"{new_val:.2f}")
        self.sav_amount_entry.focus()

    def _parse_savings_form(self):
        raw_amt = self.sav_amount_entry.get().strip().replace(",", ".")
        try:
            amount = round(float(raw_amt), 2)
            if amount <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror(self._t("dlg_invalid_amount_title"), self._t("sav_err_invalid_amount"))
            return None

        raw_date = self.sav_date_entry.get().strip() or date.today().isoformat()
        if _parse_iso_date(raw_date) is None:
            messagebox.showerror(self._t("dlg_invalid_date_title"), self._t("dlg_invalid_date_msg"))
            return None

        source = canon_savings_source(self.sav_source_menu.get())
        if source not in SAVINGS_SOURCES:
            source = "General"
        note = self.sav_note_entry.get().strip()
        return amount, raw_date, source, note

    def _clear_savings_form(self):
        self.sav_amount_entry.delete(0, "end")
        self.sav_note_entry.delete(0, "end")
        self.sav_date_entry.delete(0, "end")
        self.sav_date_entry.insert(0, date.today().isoformat())

    def deposit_savings(self):
        if self.view_mode:
            return
        parsed = self._parse_savings_form()
        if parsed is None:
            return
        amount, d_str, source, note = parsed
        item = {
            "id": _next_id(self.savings_entries),
            "date": d_str,
            "type": "deposit",
            "amount": amount,
            "source": source,
            "note": note,
            "period_key": self.current_month,
        }
        self.savings_entries.append(item)
        self.save_config()
        self._clear_savings_form()
        self._last_savings_chart_sig = None
        self.refresh_ui(dirty=("savings",))
        total = self._get_savings_stats()["total_balance"]
        self._show_toast(
            self._t("sav_toast_deposited", cur=self.currency, amount=f"{amount:,.2f}", total=f"{total:,.2f}"),
            kind="ok",
            duration_ms=3000,
        )

    def withdraw_savings(self):
        if self.view_mode:
            return
        parsed = self._parse_savings_form()
        if parsed is None:
            return
        amount, d_str, source, note = parsed
        bal = self._get_savings_stats()["total_balance"]
        if amount > bal + 1e-6:
            messagebox.showwarning(
                self._t("sav_err_insufficient_title"),
                self._t("sav_err_insufficient_msg", cur=self.currency, amount=f"{amount:,.2f}", bal=f"{bal:,.2f}"),
            )
            return

        dlg = SavingsWithdrawWarningDialog(
            self,
            amount=amount,
            current_balance=bal,
            currency=self.currency,
            apy=self.savings_apy,
            years=self.savings_proj_years,
            source=source,
            note=note,
            lang=self.language,
        )
        self.wait_window(dlg)
        if not dlg.confirmed:
            return

        item = {
            "id": _next_id(self.savings_entries),
            "date": d_str,
            "type": "withdraw",
            "amount": amount,
            "source": source,
            "note": note,
            "period_key": self.current_month,
        }
        self.savings_entries.append(item)
        self.save_config()
        self._clear_savings_form()
        self._last_savings_chart_sig = None
        self.refresh_ui(dirty=("savings",))
        total = self._get_savings_stats()["total_balance"]
        self._show_toast(
            self._t("sav_toast_withdrawn", cur=self.currency, amount=f"{amount:,.2f}", total=f"{total:,.2f}"),
            kind="warn",
            duration_ms=3600,
        )

    def delete_savings_entry(self, entry_id):
        if self.view_mode:
            return
        item = next((s for s in self.savings_entries if s.get("id") == entry_id), None)
        if not item:
            return
        kind_lbl = (
            self._t("sav_badge_withdraw")
            if item.get("type") == "withdraw"
            else self._t("sav_badge_deposit")
        )
        if not messagebox.askyesno(
            self._t("sav_del_title"),
            self._t(
                "sav_del_msg",
                kind=kind_lbl,
                cur=self.currency,
                amount=f"{float(item.get('amount', 0.0)):,.2f}",
                date=item.get("date", ""),
            ),
        ):
            return
        self.savings_entries = [s for s in self.savings_entries if s.get("id") != entry_id]
        self.save_config()
        self._last_savings_chart_sig = None
        self.refresh_ui(dirty=("savings",))
        self._show_toast(
            self._t("sav_toast_deleted", cur=self.currency, amount=f"{float(item.get('amount', 0.0)):,.2f}"),
            kind="info",
            duration_ms=2600,
        )

    def save_savings_goal(self):
        if self.view_mode:
            return
        raw = self.sav_goal_entry.get().strip().replace(",", ".")
        if not raw:
            self.clear_savings_goal()
            return
        try:
            goal = round(float(raw), 2)
            if goal < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror(self._t("dlg_invalid_amount_title"), self._t("sav_err_invalid_goal"))
            return
        self.savings_goal = goal
        self.save_config()
        self._last_savings_chart_sig = None
        self.refresh_ui(dirty=("savings",))
        if goal > 0:
            self._show_toast(
                self._t("sav_toast_goal_set", cur=self.currency, goal=f"{goal:,.2f}"),
                kind="ok",
                duration_ms=2600,
            )
        else:
            self._show_toast(self._t("sav_toast_goal_cleared"), kind="info", duration_ms=2200)

    def clear_savings_goal(self):
        if self.view_mode:
            return
        self.savings_goal = 0.0
        self.sav_goal_entry.delete(0, "end")
        self.save_config()
        self._last_savings_chart_sig = None
        self.refresh_ui(dirty=("savings",))
        self._show_toast(self._t("sav_toast_goal_cleared"), kind="info", duration_ms=2200)

    def _on_savings_horizon_change(self, label):
        for y in SAVINGS_HORIZONS:
            if label == self._t("sav_proj_yr_short", y=y):
                self.savings_proj_years = y
                break
        self.save_config()
        self._last_savings_chart_sig = None
        self.draw_savings_charts()

    def _set_savings_apy_preset(self, rate):
        self.savings_apy = float(rate)
        self.sav_proj_apy_entry.delete(0, "end")
        self.sav_proj_apy_entry.insert(0, f"{self.savings_apy:g}")
        self.save_config()
        self._last_savings_chart_sig = None
        self.render_savings_tab()

    def _reset_savings_monthly_auto(self):
        self.savings_proj_monthly_override = None
        self.sav_proj_monthly_entry.delete(0, "end")
        self._last_savings_chart_sig = None
        self.draw_savings_charts()

    def _on_savings_proj_input(self):
        changed_cfg = False
        raw_m = self.sav_proj_monthly_entry.get().strip().replace(",", ".")
        if not raw_m:
            self.savings_proj_monthly_override = None
        else:
            try:
                mv = max(0.0, round(float(raw_m), 2))
                self.savings_proj_monthly_override = mv
            except ValueError:
                pass

        raw_ex = self.sav_proj_extra_entry.get().strip().replace(",", ".")
        try:
            ex = max(0.0, round(float(raw_ex), 2)) if raw_ex else 0.0
            if abs(ex - self.savings_proj_extra) > 1e-6:
                self.savings_proj_extra = ex
                changed_cfg = True
        except ValueError:
            pass

        raw_apy = self.sav_proj_apy_entry.get().strip().replace(",", ".")
        try:
            apy = max(0.0, min(50.0, round(float(raw_apy), 2))) if raw_apy else 0.0
            if abs(apy - self.savings_apy) > 1e-6:
                self.savings_apy = apy
                changed_cfg = True
        except ValueError:
            pass

        if changed_cfg:
            self.save_config()
        self._last_savings_chart_sig = None
        self.draw_savings_charts()

    def _create_savings_row(self):
        slot = {"item_id": None, "sig": None, "visible": False}
        row = ctk.CTkFrame(self.savings_history_frame, **_card_kwargs(radius=9, surface="surface_alt"))
        row.grid_columnconfigure(1, weight=1)

        stripe = ctk.CTkFrame(row, width=4, corner_radius=2, fg_color="#14B8A6")
        stripe.grid(row=0, column=0, rowspan=2, padx=(6, 0), pady=6, sticky="ns")

        top_line = ctk.CTkFrame(row, fg_color="transparent")
        top_line.grid(row=0, column=1, padx=(8, 4), pady=(6, 0), sticky="ew")

        badge_lbl = ctk.CTkLabel(
            top_line,
            text="",
            font=self.fonts["10b"],
            corner_radius=6,
            height=18,
            padx=6,
        )
        badge_lbl.pack(side="left", padx=(0, 6))

        src_lbl = ctk.CTkLabel(
            top_line,
            text="",
            font=self.fonts["11b"],
            text_color=UI_THEME["text"],
            anchor="w",
        )
        src_lbl.pack(side="left")

        amt_lbl = ctk.CTkLabel(
            top_line,
            text="",
            font=self.fonts["13b"],
            anchor="e",
        )
        amt_lbl.pack(side="right")

        sub_lbl = ctk.CTkLabel(
            row,
            text="",
            font=self.fonts["10"],
            text_color=UI_THEME["muted"],
            anchor="w",
        )
        sub_lbl.grid(row=1, column=1, padx=(8, 4), pady=(1, 6), sticky="ew")

        del_btn = ctk.CTkButton(
            row,
            text="✕",
            width=26,
            height=26,
            corner_radius=6,
            fg_color="transparent",
            hover_color=("#FEE2E2", "#450A0A"),
            text_color=UI_THEME["muted"],
            font=self.fonts["11b"],
            command=lambda s=slot: self.delete_savings_entry(s["item_id"]),
        )
        del_btn.grid(row=0, column=2, rowspan=2, padx=(2, 6), pady=6)

        slot.update({
            "frame": row,
            "stripe": stripe,
            "badge": badge_lbl,
            "src": src_lbl,
            "amt": amt_lbl,
            "sub": sub_lbl,
            "del_btn": del_btn,
        })
        return slot

    def _bind_savings_row(self, idx, item, cur, lang, del_state):
        if idx >= len(self._savings_row_pool):
            self._savings_row_pool.append(self._create_savings_row())
        slot = self._savings_row_pool[idx]
        self._flush_single_row_retheme(slot["frame"])
        slot["item_id"] = item.get("id")
        is_wd = item.get("type") == "withdraw"
        amt = float(item.get("amount", 0.0) or 0.0)
        src_disp = tr_savings_source(lang, item.get("source", "General"))
        note = str(item.get("note", "") or "").strip()
        d_str = str(item.get("date", "") or "")
        sig = (item.get("id"), is_wd, amt, src_disp, note, d_str, cur, lang, del_state, self.color_theme)

        if slot["sig"] != sig:
            slot["sig"] = sig
            if is_wd:
                slot["stripe"].configure(fg_color="#F43F5E")
                slot["badge"].configure(
                    text=self._t("sav_badge_withdraw"),
                    fg_color=("#FEE2E2", "#450A0A"),
                    text_color=("#B91C1C", "#FCA5A5"),
                )
                slot["amt"].configure(text=f"-{cur}{amt:,.2f}", text_color="#F43F5E")
            else:
                slot["stripe"].configure(fg_color="#14B8A6")
                slot["badge"].configure(
                    text=self._t("sav_badge_deposit"),
                    fg_color=("#CCFBF1", "#134E4A"),
                    text_color=("#0F766E", "#5EEAD4"),
                )
                slot["amt"].configure(text=f"+{cur}{amt:,.2f}", text_color="#10B981")

            slot["src"].configure(text=src_disp)
            sub_parts = [d_str]
            if note:
                sub_parts.append(note)
            slot["sub"].configure(text="  •  ".join(sub_parts))
            slot["del_btn"].configure(state=del_state)

        if not slot["visible"]:
            slot["frame"].grid(row=idx, column=0, padx=4, pady=3, sticky="ew")
            slot["visible"] = True

    def _render_savings_chunk(self, gen, ordered, start_idx, cur, lang, del_state):
        self._sav_chunk_after_id = None
        if gen != self._sav_render_gen:
            return
        end_idx = min(start_idx + SAV_CHUNK_SIZE, len(ordered))
        for idx in range(start_idx, end_idx):
            self._bind_savings_row(idx, ordered[idx], cur, lang, del_state)
        if end_idx < len(ordered):
            self._sav_chunk_after_id = self.after(
                1,
                lambda: self._render_savings_chunk(gen, ordered, end_idx, cur, lang, del_state),
            )

    def render_savings_history(self):
        self._sav_render_gen += 1
        gen = self._sav_render_gen
        if self._sav_chunk_after_id is not None:
            try:
                self.after_cancel(self._sav_chunk_after_id)
            except Exception:
                pass
            self._sav_chunk_after_id = None

        cur = self.currency
        lang = self.language
        ordered = sorted(
            self.savings_entries,
            key=lambda x: (str(x.get("date", "")), int(x.get("id", 0))),
            reverse=True,
        )
        self.sav_history_count_lbl.configure(text=self._t("sav_history_count", count=len(ordered)))

        if not ordered:
            for slot in self._savings_row_pool:
                if slot["visible"]:
                    slot["frame"].grid_remove()
                    slot["visible"] = False
            if self._savings_empty_label is None:
                self._savings_empty_label = ctk.CTkLabel(
                    self.savings_history_frame,
                    text=self._t("sav_history_empty"),
                    font=self.fonts["12"],
                    text_color=UI_THEME["muted"],
                    justify="center",
                    wraplength=290,
                )
            else:
                self._savings_empty_label.configure(text=self._t("sav_history_empty"))
            self._savings_empty_label.grid(row=0, column=0, padx=12, pady=24, sticky="ew")
            return

        if self._savings_empty_label is not None:
            self._savings_empty_label.grid_remove()

        for idx in range(len(ordered), len(self._savings_row_pool)):
            slot = self._savings_row_pool[idx]
            if slot["visible"]:
                slot["frame"].grid_remove()
                slot["visible"] = False

        del_state = "disabled" if self.view_mode else "normal"
        sync_limit = (
            len(ordered)
            if len(self._savings_row_pool) >= len(ordered) and len(ordered) <= 40
            else min(SAV_SYNC_BATCH, len(ordered))
        )
        for idx in range(sync_limit):
            self._bind_savings_row(idx, ordered[idx], cur, lang, del_state)

        if sync_limit < len(ordered):
            self._sav_chunk_after_id = self.after(
                1,
                lambda: self._render_savings_chunk(gen, ordered, sync_limit, cur, lang, del_state),
            )

    def render_savings_tab(self, defer_charts=False):
        self._dirty_tabs["savings"] = False
        cur = self.currency
        stats = self._get_savings_stats()

        # 1. KPI Strip
        bal = stats["total_balance"]
        self.sav_kpi_total_v.configure(
            text=f"{cur}{bal:,.2f}",
            text_color="#14B8A6" if bal >= 0 else "#F43F5E",
        )
        self.sav_kpi_total_s.configure(
            text=self._t("sav_kpi_total_sub", dep=stats["deposit_count"], wd=stats["withdraw_count"])
        )

        m_net = stats["this_month_net"]
        m_sign = "+" if m_net >= 0 else "-"
        self.sav_kpi_month_v.configure(
            text=f"{m_sign}{cur}{abs(m_net):,.2f}",
            text_color="#10B981" if m_net >= 0 else "#F43F5E",
        )
        self.sav_kpi_month_s.configure(
            text=self._t(
                "sav_kpi_month_sub",
                cur=cur,
                dep=f"{stats['this_month_deposits']:,.0f}",
                wd=f"{stats['this_month_withdrawals']:,.0f}",
            )
        )

        avg_m = stats["avg_monthly"]
        self.sav_kpi_avg_v.configure(text=f"{cur}{avg_m:,.2f}")
        if stats["best_month"] is not None:
            best_str = f"{cur}{stats['best_month'][1]:,.0f}"
            self.sav_kpi_avg_s.configure(
                text=self._t("sav_kpi_avg_sub", streak=stats["streak_months"], best=best_str)
            )
        else:
            self.sav_kpi_avg_s.configure(text=self._t("sav_kpi_avg_none"))

        if stats["runway_months"] is not None:
            self.sav_kpi_runway_v.configure(text=self._t("sav_kpi_runway_val", months=f"{stats['runway_months']:.1f}"))
            self.sav_kpi_runway_s.configure(
                text=self._t("sav_kpi_runway_sub", cur=cur, cost=f"{stats['essential_cost']:,.0f}")
            )
        else:
            self.sav_kpi_runway_v.configure(text="—")
            self.sav_kpi_runway_s.configure(text=self._t("sav_kpi_runway_na"))

        # 2. Goal Bar
        goal = stats["goal"]
        if goal > 0:
            pct = stats["goal_pct"]
            self.sav_goal_bar.set(min(1.0, max(0.0, pct / 100.0)))
            if bal >= goal:
                self.sav_goal_bar.configure(progress_color="#10B981")
                self.sav_goal_status_lbl.configure(
                    text=self._t("sav_goal_reached", cur=cur, total=f"{bal:,.2f}", goal=f"{goal:,.2f}"),
                    text_color="#10B981",
                )
            else:
                self.sav_goal_bar.configure(progress_color="#14B8A6")
                eta = stats["goal_eta_months"]
                if eta is not None:
                    g_txt = self._t("sav_goal_eta", pct=f"{pct:.0f}", cur=cur, goal=f"{goal:,.0f}", months=eta)
                else:
                    left = max(0.0, goal - bal)
                    g_txt = self._t(
                        "sav_goal_progress_no_eta",
                        pct=f"{pct:.0f}",
                        cur=cur,
                        goal=f"{goal:,.0f}",
                        left=f"{left:,.0f}",
                    )
                self.sav_goal_status_lbl.configure(text=g_txt, text_color=UI_THEME["text"])
        else:
            self.sav_goal_bar.set(0.0)
            self.sav_goal_status_lbl.configure(text=self._t("sav_goal_unset"), text_color=UI_THEME["muted"])

        # Keep Auto Monthly projection box synced when not overridden
        if self.savings_proj_monthly_override is None:
            cur_box = self.sav_proj_monthly_entry.get().strip()
            auto_txt = f"{avg_m:g}" if avg_m > 0 else "100"
            if cur_box != auto_txt:
                self.sav_proj_monthly_entry.delete(0, "end")
                self.sav_proj_monthly_entry.insert(0, auto_txt)

        # 3. History & Charts
        self.render_savings_history()
        if defer_charts:
            self._cancel_deferred_chart()
            self._chart_defer_after_id = self.after(15, self._deferred_draw_savings_charts)
        else:
            self.draw_savings_charts(stats=stats)

    def draw_savings_charts(self, stats=None):
        if stats is None:
            stats = self._get_savings_stats()
        cur = self.currency
        lang = self.language
        appearance = ctk.get_appearance_mode()

        monthly_base = (
            self.savings_proj_monthly_override
            if self.savings_proj_monthly_override is not None
            else (stats["avg_monthly"] if stats["avg_monthly"] > 0 else 100.0)
        )
        proj = project_savings_growth(
            current_balance=stats["total_balance"],
            monthly_contrib=monthly_base,
            extra_monthly=self.savings_proj_extra,
            annual_rate_pct=self.savings_apy,
            years=self.savings_proj_years,
        )

        # Update Projection Summary Strip
        self.sav_proj_sum_same.configure(
            text=self._t(
                "sav_proj_summary_same",
                years=proj["years"],
                cur=cur,
                m=f"{proj['monthly_same']:,.0f}",
                total=f"{proj['same_end']:,.0f}",
            )
        )
        self.sav_proj_sum_boost.configure(
            text=self._t(
                "sav_proj_summary_boost",
                cur=cur,
                extra=f"{proj['extra_monthly']:,.0f}",
                m=f"{proj['monthly_boost']:,.0f}",
                total=f"{proj['boost_end']:,.0f}",
            )
        )
        gain_txt = self._t("sav_proj_summary_gain", cur=cur, diff=f"{proj['extra_gain']:,.0f}")
        if proj["boost_interest"] > 0:
            gain_txt += "  •  " + self._t("sav_proj_summary_interest", cur=cur, interest=f"{proj['boost_interest']:,.0f}")
        self.sav_proj_sum_gain.configure(text=gain_txt)

        sig = (
            appearance,
            self.color_theme,
            lang,
            cur,
            round(self.ui_scale, 2),
            stats["total_balance"],
            stats["avg_monthly"],
            stats["goal"],
            tuple(stats["monthly_series"]),
            proj["years"],
            proj["apy"],
            proj["monthly_same"],
            proj["extra_monthly"],
        )
        if self.savings_canvas is not None and self._last_savings_chart_sig == sig:
            return
        self._last_savings_chart_sig = sig

        self._ensure_matplotlib()

        if appearance == "Dark":
            bg_color = UI_THEME["surface"][1]
            chart_facecolor = UI_THEME["surface"][1]
            text_color = UI_THEME["text"][1]
            muted_color = UI_THEME["muted"][1]
            spine_color = UI_THEME["border"][1]
            grid_color = UI_THEME["border"][1]
        else:
            bg_color = UI_THEME["surface"][0]
            chart_facecolor = UI_THEME["surface"][0]
            text_color = UI_THEME["text"][0]
            muted_color = UI_THEME["muted"][0]
            spine_color = UI_THEME["border_strong"][0]
            grid_color = UI_THEME["border"][0]

        if self.savings_fig is None or self.savings_canvas is None:
            dpi = 96
            pane_w = self.savings_charts_pane.winfo_width()
            pane_h = self.savings_charts_pane.winfo_height()
            if pane_w >= 260 and pane_h >= 240:
                fig_w = max(4.8, (pane_w - 28) / dpi)
                fig_h = max(3.6, (pane_h - 130) / dpi)
            else:
                fig_w, fig_h = 7.4, 4.8

            self.savings_fig = self._mpl_Figure(figsize=(fig_w, fig_h), dpi=dpi, facecolor=bg_color)
            gs = self.savings_fig.add_gridspec(2, 1, height_ratios=[1.0, 1.25], hspace=0.46)
            self.sav_ax1 = self.savings_fig.add_subplot(gs[0, 0])
            self.sav_ax2 = self.savings_fig.add_subplot(gs[1, 0])
            self.savings_fig.subplots_adjust(left=0.10, right=0.97, top=0.90, bottom=0.11)

            self.savings_canvas = self._mpl_FigureCanvasTkAgg(self.savings_fig, master=self.savings_charts_frame)
            tk_canvas = self.savings_canvas.get_tk_widget()
            tk_canvas.pack(fill="both", expand=True, padx=2, pady=2)
            self._attach_debounced_savings_mpl_resize(self.savings_canvas, tk_canvas)
        else:
            self.savings_fig.set_facecolor(bg_color)
            self.sav_ax1.clear()
            self.sav_ax2.clear()

        ax1, ax2 = self.sav_ax1, self.sav_ax2
        fs = self.ui_scale

        def _pt(base):
            return round(base * fs, 1)

        def _style_axes(ax, title_text):
            ax.set_facecolor(chart_facecolor)
            ax.set_title(title_text, color=text_color, fontsize=_pt(10.5), fontweight="bold", pad=8, loc="left")
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.spines["left"].set_color(spine_color)
            ax.spines["bottom"].set_color(spine_color)
            ax.spines["left"].set_linewidth(0.8)
            ax.spines["bottom"].set_linewidth(0.8)
            ax.yaxis.grid(True, linestyle="--", alpha=0.45, color=grid_color, linewidth=0.8)
            ax.set_axisbelow(True)
            ax.tick_params(axis="x", colors=text_color, labelsize=_pt(8.3), length=0, pad=5)
            ax.tick_params(axis="y", colors=muted_color, labelsize=_pt(8.0), length=0, pad=5)

        def _fmt_k(val):
            av = abs(val)
            if av >= 1_000_000:
                return f"{cur}{val / 1_000_000:.1f}M"
            if av >= 10_000:
                return f"{cur}{val / 1_000:.0f}k"
            if av >= 1_000:
                return f"{cur}{val / 1_000:.1f}k"
            return f"{cur}{val:,.0f}"

        # --- Chart 1: Monthly Net Contributions Bar Chart ---
        _style_axes(ax1, self._t("sav_chart_monthly_title"))
        series = stats["monthly_series"]
        has_activity = any(abs(net) > 0 or dep > 0 or wd > 0 for _, net, dep, wd in series)
        if has_activity:
            x_idx = list(range(len(series)))
            x_labels = []
            vals = []
            bar_colors = []
            for ym, net, _dep, _wd in series:
                try:
                    dt_m = date(int(ym[:4]), int(ym[5:7]), 1)
                    x_labels.append(format_short_date(lang, dt_m).replace(" 1", "").replace("1. ", "").strip())
                except Exception:
                    x_labels.append(ym[5:])
                vals.append(net)
                bar_colors.append("#14B8A6" if net >= 0 else "#F43F5E")

            bars = ax1.bar(x_idx, vals, width=0.56, color=bar_colors, edgecolor="none", zorder=3)
            ax1.axhline(0, color=spine_color, linewidth=0.9, zorder=2)
            ax1.set_xticks(x_idx)
            ax1.set_xticklabels(x_labels)

            if stats["avg_monthly"] > 0:
                ax1.axhline(
                    stats["avg_monthly"],
                    color="#6366F1",
                    linestyle="--",
                    linewidth=1.3,
                    alpha=0.85,
                    zorder=4,
                    label=self._t("sav_chart_monthly_avg", cur=cur, avg=f"{stats['avg_monthly']:,.0f}"),
                )
                ax1.legend(
                    loc="upper left",
                    frameon=False,
                    fontsize=_pt(8.0),
                    labelcolor=text_color,
                )

            max_v = max([abs(v) for v in vals] + [stats["avg_monthly"], 1.0])
            min_v = min(vals + [0.0])
            ax1.set_ylim(min_v * 1.25 if min_v < 0 else 0.0, max_v * 1.28)
            for bar, v in zip(bars, vals):
                if abs(v) < 0.01:
                    continue
                y_pos = v + max_v * 0.04 if v >= 0 else v - max_v * 0.10
                va = "bottom" if v >= 0 else "top"
                sign = "+" if v > 0 else ""
                ax1.text(
                    bar.get_x() + bar.get_width() / 2.0,
                    y_pos,
                    f"{sign}{cur}{v:,.0f}",
                    ha="center",
                    va=va,
                    color=text_color,
                    fontsize=_pt(7.8),
                    fontweight="bold",
                )
            ax1.yaxis.set_major_formatter(lambda x, _pos: _fmt_k(x))
        else:
            ax1.text(
                0.5,
                0.5,
                self._t("sav_chart_monthly_empty"),
                ha="center",
                va="center",
                color=muted_color,
                fontsize=_pt(9.5),
                transform=ax1.transAxes,
            )
            ax1.set_xticks([])
            ax1.set_yticks([])

        # --- Chart 2: Future Compound Growth Projection ---
        _style_axes(
            ax2,
            self._t("sav_chart_growth_title", years=proj["years"], apy=f"{proj['apy']:g}"),
        )
        if proj["boost_end"] > 0 or proj["same_end"] > 0 or proj["no_contrib_end"] > 0:
            x_yrs = [m / 12.0 for m in proj["months"]]
            y_no = proj["no_contrib"]
            y_same = proj["same_pace"]
            y_boost = proj["boosted_pace"]

            ax2.plot(
                x_yrs,
                y_no,
                color=muted_color,
                linestyle=":",
                linewidth=1.4,
                label=self._t("sav_chart_growth_now", cur=cur),
                zorder=2,
            )
            ax2.plot(
                x_yrs,
                y_same,
                color="#14B8A6",
                linewidth=2.2,
                label=self._t("sav_chart_growth_same", cur=cur, m=f"{proj['monthly_same']:,.0f}"),
                zorder=3,
            )
            ax2.fill_between(x_yrs, y_no, y_same, color="#14B8A6", alpha=0.10, zorder=1)

            if proj["extra_monthly"] > 0:
                ax2.plot(
                    x_yrs,
                    y_boost,
                    color="#6366F1",
                    linewidth=2.4,
                    label=self._t("sav_chart_growth_boost", cur=cur, m=f"{proj['monthly_boost']:,.0f}"),
                    zorder=4,
                )
                ax2.fill_between(x_yrs, y_same, y_boost, color="#6366F1", alpha=0.14, zorder=2)

            if stats["goal"] > 0:
                ax2.axhline(
                    stats["goal"],
                    color="#F59E0B",
                    linestyle="--",
                    linewidth=1.3,
                    alpha=0.9,
                    label=self._t("sav_chart_growth_goal", cur=cur, goal=f"{stats['goal']:,.0f}"),
                    zorder=3,
                )

            # End-point annotations
            ax2.scatter([x_yrs[-1]], [y_same[-1]], color="#14B8A6", s=26, zorder=5)
            ax2.annotate(
                _fmt_k(y_same[-1]),
                xy=(x_yrs[-1], y_same[-1]),
                xytext=(-6, -12 if proj["extra_monthly"] > 0 else 6),
                textcoords="offset points",
                ha="right",
                color="#14B8A6",
                fontsize=_pt(8.0),
                fontweight="bold",
            )
            if proj["extra_monthly"] > 0:
                ax2.scatter([x_yrs[-1]], [y_boost[-1]], color="#6366F1", s=28, zorder=5)
                ax2.annotate(
                    _fmt_k(y_boost[-1]),
                    xy=(x_yrs[-1], y_boost[-1]),
                    xytext=(-6, 6),
                    textcoords="offset points",
                    ha="right",
                    color="#6366F1",
                    fontsize=_pt(8.2),
                    fontweight="bold",
                )

            # Clean integer year ticks
            yrs_n = proj["years"]
            step = 1 if yrs_n <= 5 else 2
            ticks = list(range(0, yrs_n + 1, step))
            if yrs_n not in ticks:
                ticks.append(yrs_n)
            ax2.set_xticks(ticks)
            ax2.set_xticklabels([self._t("sav_proj_yr_short", y=y) for y in ticks])
            ax2.set_xlim(0, yrs_n * 1.03)
            top_y = max(y_boost[-1], y_same[-1], stats["goal"], 1.0)
            ax2.set_ylim(0, top_y * 1.18)
            ax2.yaxis.set_major_formatter(lambda x, _pos: _fmt_k(x))
            ax2.legend(
                loc="upper left",
                frameon=False,
                fontsize=_pt(8.0),
                labelcolor=text_color,
            )
        else:
            ax2.text(
                0.5,
                0.5,
                self._t("sav_chart_growth_empty"),
                ha="center",
                va="center",
                color=muted_color,
                fontsize=_pt(9.5),
                transform=ax2.transAxes,
            )
            ax2.set_xticks([])
            ax2.set_yticks([])

        self.savings_canvas.draw_idle()

    # --- Analytics & Visual Charts (This Month / Year Toggle + Reused Canvas) ---
    def _ensure_analytics_canvas(self, bg_color):
        self._ensure_matplotlib()
        if self.fig is None or self.canvas is None:
            dpi = 96
            pane_w = self.charts_pane.winfo_width()
            pane_h = self.charts_pane.winfo_height()
            if pane_w >= 260 and pane_h >= 220:
                fig_w = max(5.2, (pane_w - 24) / dpi)
                fig_h = max(4.2, (pane_h - 24) / dpi)
            else:
                fig_w, fig_h = 8.0, 5.6

            self.fig = self._mpl_Figure(figsize=(fig_w, fig_h), dpi=dpi, facecolor=bg_color)
            gs = self.fig.add_gridspec(2, 2, height_ratios=[1.05, 1.0], hspace=0.44, wspace=0.30)
            self.ax1 = self.fig.add_subplot(gs[0, 0])
            self.ax2 = self.fig.add_subplot(gs[0, 1])
            self.ax3 = self.fig.add_subplot(gs[1, :])
            self.fig.subplots_adjust(left=0.07, right=0.96, top=0.91, bottom=0.10)

            self.canvas = self._mpl_FigureCanvasTkAgg(self.fig, master=self.charts_frame)
            tk_canvas = self.canvas.get_tk_widget()
            tk_canvas.pack(fill="both", expand=True, padx=4, pady=4)
            self._attach_debounced_mpl_resize(self.canvas, tk_canvas)
        else:
            self.fig.set_facecolor(bg_color)
            self.ax1.clear()
            self.ax2.clear()
            self.ax3.clear()

    def _compute_year_analytics_data(self):
        target_yr = int(self.analytics_year if self.analytics_year is not None else self.period_start.year)
        active_override = {
            "period_start": self.period_start.isoformat(),
            "salary": self.salary,
            "base_salary": self.salary,
            "carryover": self.carryover,
            "entries": self.entries,
            "extra_incomes": self.extra_incomes,
            "resisted": self.resisted,
        }
        return compute_year_analytics(
            monthly_dir=MONTHLY_DIR,
            target_year=target_yr,
            active_month_key=self.active_display_month,
            active_override=active_override,
            savings_entries=self.savings_entries,
        )

    def _draw_year_analytics_charts(self, appearance):
        yr_data = self._compute_year_analytics_data()
        yr = yr_data["year"]
        self.analytics_year = yr
        self._analytics_available_years = list(yr_data["available_years"])

        # Show year stepper & 4-card annual KPI strip
        if not self.analytics_year_ctrl.winfo_manager():
            self.analytics_year_ctrl.grid(row=0, column=1, padx=(4, 8), pady=7, sticky="w")
        if not self.analytics_year_kpi_strip.winfo_manager():
            self.analytics_year_kpi_strip.grid(row=1, column=0, padx=6, pady=(0, 2), sticky="ew")

        self.ana_year_lbl.configure(text=str(yr))
        self.analytics_scope_badge.configure(
            text=f"{yr} • {self._t('ana_yr_kpi_income_sub', count=yr_data['tracked_months'])}"
        )

        # Update 4 Annual Summary KPI Cards
        cur = self.currency
        tot_inc = yr_data["total_income"]
        tot_spent = yr_data["total_spent"]
        tot_net = yr_data["total_net"]
        sr_pct = yr_data["savings_rate_pct"]
        v_net = yr_data["vault_net"]

        self.ana_yr_inc_title.configure(text=self._t("ana_yr_kpi_income"))
        self.ana_yr_inc_val.configure(text=f"{cur}{tot_inc:,.0f}")
        self.ana_yr_inc_sub.configure(text=self._t("ana_yr_kpi_income_sub", count=yr_data["tracked_months"]))

        self.ana_yr_spent_title.configure(text=self._t("ana_yr_kpi_spent"))
        self.ana_yr_spent_val.configure(text=f"{cur}{tot_spent:,.0f}")
        self.ana_yr_spent_sub.configure(text=self._t("ana_yr_kpi_spent_sub", cur=cur, avg=f"{yr_data['avg_monthly_spent']:,.0f}"))

        self.ana_yr_net_title.configure(text=self._t("ana_yr_kpi_net"))
        net_sign = "+" if tot_net > 0 else ("-" if tot_net < 0 else "")
        net_col = "#10B981" if tot_net >= 0 else "#F43F5E"
        self.ana_yr_net_val.configure(text=f"{net_sign}{cur}{abs(tot_net):,.0f}", text_color=net_col)
        if sr_pct is not None and tot_net >= 0:
            self.ana_yr_net_sub.configure(text=self._t("ana_yr_kpi_net_rate", rate=f"{sr_pct:.1f}"))
        elif sr_pct is not None:
            self.ana_yr_net_sub.configure(text=self._t("ana_yr_kpi_net_over", cur=cur, over=f"{abs(tot_net):,.0f}"))
        else:
            self.ana_yr_net_sub.configure(text=self._t("ana_yr_kpi_net_unset"))

        self.ana_yr_vault_title.configure(text=self._t("ana_yr_kpi_vault", year=yr))
        v_sign = "+" if v_net >= 0 else "-"
        self.ana_yr_vault_val.configure(
            text=f"{v_sign}{cur}{abs(v_net):,.0f}",
            text_color="#14B8A6" if v_net >= 0 else "#F43F5E",
        )
        if yr_data["vault_deposits"] > 0 or yr_data["vault_withdrawals"] > 0:
            self.ana_yr_vault_sub.configure(
                text=self._t(
                    "ana_yr_kpi_vault_sub",
                    cur=cur,
                    dep=f"{yr_data['vault_deposits']:,.0f}",
                    wd=f"{yr_data['vault_withdrawals']:,.0f}",
                )
            )
        else:
            self.ana_yr_vault_sub.configure(
                text=self._t("ana_yr_kpi_resisted_sub", cur=cur, res=f"{yr_data['total_resisted']:,.0f}")
            )

        sig = (
            "year",
            yr,
            appearance,
            self.color_theme,
            self.language,
            self.currency,
            round(self.ui_scale, 2),
            self.want_limit,
            tot_inc,
            tot_spent,
            yr_data["total_resisted"],
            v_net,
            tuple(sorted(yr_data["category_totals"].items())),
            tuple((m["income"], m["spent"], m["essential"], m["wants"]) for m in yr_data["monthly"]),
        )
        if self.canvas is not None and self._last_analytics_sig == sig:
            return
        self._last_analytics_sig = sig

        if appearance == "Dark":
            bg_color = UI_THEME["surface"][1]
            chart_facecolor = UI_THEME["surface"][1]
            text_color = UI_THEME["text"][1]
            muted_color = UI_THEME["muted"][1]
            spine_color = UI_THEME["border"][1]
            grid_color = UI_THEME["border"][1]
        else:
            bg_color = UI_THEME["surface"][0]
            chart_facecolor = UI_THEME["surface"][0]
            text_color = UI_THEME["text"][0]
            muted_color = UI_THEME["muted"][0]
            spine_color = UI_THEME["border_strong"][0]
            grid_color = UI_THEME["border"][0]

        self._ensure_analytics_canvas(bg_color)
        ax1, ax2, ax3 = self.ax1, self.ax2, self.ax3
        for ax in (ax1, ax2, ax3):
            ax.set_facecolor(chart_facecolor)

        fs = self.ui_scale

        def _pt(base):
            return round(base * fs, 1)

        def _style_bar_axes(ax, title_text):
            ax.set_title(title_text, color=text_color, fontsize=_pt(10.5), fontweight="bold", pad=10, loc="left")
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.spines["left"].set_color(spine_color)
            ax.spines["bottom"].set_color(spine_color)
            ax.spines["left"].set_linewidth(0.8)
            ax.spines["bottom"].set_linewidth(0.8)
            ax.yaxis.grid(True, linestyle="--", alpha=0.45, color=grid_color, linewidth=0.8)
            ax.set_axisbelow(True)
            ax.tick_params(axis="x", colors=text_color, labelsize=_pt(8.0), length=0, pad=5)
            ax.tick_params(axis="y", colors=muted_color, labelsize=_pt(8.0), length=0, pad=5)

        month_labels = list(SHORT_MONTHS.get(self.language, SHORT_MONTHS["en"]))
        monthly = yr_data["monthly"]
        xs = list(range(12))

        # Chart 1 (Top-Left): Annual Spending by Category Donut
        cat_totals = yr_data["category_totals"]
        if cat_totals and tot_spent > 0:
            sorted_cats = sorted(cat_totals.items(), key=lambda x: x[1], reverse=True)
            sizes = [v for _, v in sorted_cats]
            colors = [CHART_COLORS[i % len(CHART_COLORS)] for i in range(len(sorted_cats))]

            wedges, _texts, _autotexts = ax1.pie(
                sizes,
                autopct=lambda p: f"{p:.0f}%" if p >= 5 else "",
                startangle=135,
                pctdistance=0.79,
                colors=colors,
                textprops={"color": "#FFFFFF", "fontsize": _pt(7.8), "weight": "bold"},
                wedgeprops={"width": 0.40, "edgecolor": bg_color, "linewidth": 2.0},
            )
            ax1.text(
                0, 0.08, f"{cur}{tot_spent:,.0f}",
                ha="center", va="center", color=text_color, fontsize=_pt(10.5), fontweight="bold",
            )
            ax1.text(
                0, -0.16, str(yr),
                ha="center", va="center", color=muted_color, fontsize=_pt(7.8),
            )
            ax1.legend(
                wedges,
                [f"{tr_category(self.language, k)} ({cur}{v:,.0f})" for k, v in sorted_cats[:8]],
                loc="center left",
                bbox_to_anchor=(0.94, 0.5),
                frameon=False,
                fontsize=_pt(7.8),
                labelcolor=text_color,
                handlelength=1.1,
                handletextpad=0.6,
            )
            ax1.set_title(
                self._t("ana_yr_chart_cat_title", year=yr),
                color=text_color,
                fontsize=_pt(10.5),
                fontweight="bold",
                pad=8,
            )
        else:
            ax1.text(
                0.5, 0.5, self._t("ana_yr_chart_empty", year=yr),
                ha="center", va="center", color=muted_color, fontsize=_pt(9.5),
            )
            ax1.axis("off")

        # Chart 2 (Top-Right): Monthly Essential vs. Wants Stacked Bar (Jan–Dec)
        ess_vals = [m["essential"] for m in monthly]
        want_vals = [m["wants"] for m in monthly]
        ax2.bar(xs, ess_vals, width=0.58, color="#6366F1", label=self._t("chart_lbl_essential"), linewidth=0)
        ax2.bar(xs, want_vals, bottom=ess_vals, width=0.58, color="#F59E0B", label=self._t("chart_lbl_unnecessary"), linewidth=0)
        if self.want_limit > 0:
            ax2.axhline(
                self.want_limit,
                color="#F43F5E",
                linestyle="--",
                linewidth=1.1,
                alpha=0.85,
                label=self._t("chart_want_cap", cur=cur, cap=f"{self.want_limit:,.0f}"),
            )
        ax2.set_xticks(xs)
        ax2.set_xticklabels(month_labels)
        _style_bar_axes(ax2, self._t("ana_yr_chart_nw_title", year=yr))
        max_stack = max([e + w for e, w in zip(ess_vals, want_vals)] + ([self.want_limit] if self.want_limit > 0 else [0]))
        ax2.set_ylim(0, (max_stack if max_stack > 0 else 100) * 1.28)
        ax2.legend(frameon=False, fontsize=_pt(7.6), labelcolor=text_color, loc="upper left", ncol=2)

        # Chart 3 (Bottom Full-Width): 12-Month Income vs. Spending Trend + Avg Spent Line
        inc_vals = [m["income"] for m in monthly]
        sp_vals = [m["spent"] for m in monthly]
        w_bar = 0.36
        x_inc = [x - w_bar / 2 for x in xs]
        x_sp = [x + w_bar / 2 for x in xs]

        bars_inc = ax3.bar(x_inc, inc_vals, width=w_bar, color="#10B981", label=self._t("ana_yr_chart_income"), linewidth=0)
        bars_sp = ax3.bar(x_sp, sp_vals, width=w_bar, color="#F43F5E", label=self._t("ana_yr_chart_spent"), linewidth=0)

        avg_sp = yr_data["avg_monthly_spent"]
        if avg_sp > 0:
            ax3.axhline(
                avg_sp,
                color="#0EA5E9",
                linestyle="--",
                linewidth=1.4,
                label=self._t("ana_yr_chart_avg_line", cur=cur, avg=f"{avg_sp:,.0f}"),
            )

        ax3.set_xticks(xs)
        ax3.set_xticklabels(month_labels)
        _style_bar_axes(ax3, self._t("ana_yr_chart_trend_title", year=yr))
        max_tr = max(inc_vals + sp_vals + [avg_sp, 0.0])
        ax3.set_ylim(0, (max_tr if max_tr > 0 else 100) * 1.28)
        ax3.legend(frameon=False, fontsize=_pt(8.0), labelcolor=text_color, loc="upper left", ncol=3)

        for idx in xs:
            for bar, val in ((bars_inc[idx], inc_vals[idx]), (bars_sp[idx], sp_vals[idx])):
                if val > 0:
                    lbl = f"{cur}{val/1000:.1f}k" if val >= 10000 else f"{cur}{val:,.0f}"
                    ax3.annotate(
                        lbl,
                        xy=(bar.get_x() + bar.get_width() / 2, val),
                        xytext=(0, 3),
                        textcoords="offset points",
                        ha="center",
                        va="bottom",
                        fontsize=_pt(7.2),
                        fontweight="bold",
                        color=text_color,
                    )

        self.canvas.draw_idle()
        self._update_year_insights(yr_data)

    def _update_year_insights(self, yr_data):
        yr = yr_data["year"]
        cur = self.currency
        month_names = SHORT_MONTHS.get(self.language, SHORT_MONTHS["en"])

        self.insights_hdr_lbl.configure(text=self._t("ana_yr_insights_header", year=yr))
        yr_title_keys = [
            ("ins_yr_rate_title", {}),
            ("ins_yr_avg_title", {}),
            ("ins_yr_extremes_title", {}),
            ("ins_yr_top_cat_title", {}),
            ("ins_yr_ratio_title", {}),
            ("ins_yr_impulse_title", {"year": yr}),
        ]
        for (title_lbl, _old_key), (new_key, kw) in zip(self.insight_title_labels, yr_title_keys):
            title_lbl.configure(text=self._t(new_key, **kw))

        # 1. Annual Savings Rate
        tot_inc = yr_data["total_income"]
        tot_net = yr_data["total_net"]
        sr_pct = yr_data["savings_rate_pct"]
        if sr_pct is not None and tot_net >= 0:
            self._set_label_cached(
                "ins_top_cat",
                self.insight_top_cat,
                self._t("ins_yr_rate_ok", rate=f"{sr_pct:.1f}", cur=cur, net=f"{tot_net:,.0f}"),
                UI_THEME["success"] if sr_pct >= 20 else UI_THEME["warning"],
            )
        elif sr_pct is not None:
            self._set_label_cached(
                "ins_top_cat",
                self.insight_top_cat,
                self._t("ins_yr_rate_over", cur=cur, over=f"{abs(tot_net):,.0f}", rate=f"{sr_pct:.1f}"),
                UI_THEME["danger"],
            )
        else:
            self._set_label_cached(
                "ins_top_cat", self.insight_top_cat, self._t("ins_yr_rate_unset"), UI_THEME["muted"]
            )

        # 2. Monthly Burn & Annual Pace
        if yr_data["total_spent"] > 0:
            cnt = yr_data["spending_months"] or yr_data["tracked_months"]
            self._set_label_cached(
                "ins_top_want",
                self.insight_top_want,
                self._t(
                    "ins_yr_avg_val",
                    cur=cur,
                    avg=f"{yr_data['avg_monthly_spent']:,.0f}",
                    count=cnt,
                    pace=f"{yr_data['annualized_spent_pace']:,.0f}",
                ),
                UI_THEME["primary"],
            )
        else:
            self._set_label_cached(
                "ins_top_want", self.insight_top_want, self._t("ins_no_expenses"), UI_THEME["muted"]
            )

        # 3. Peak vs Lowest Month
        pk = yr_data["peak_month"]
        lo = yr_data["lowest_month"]
        if pk is not None and lo is not None and pk[0] != lo[0]:
            self._set_label_cached(
                "ins_resist",
                self.insight_resist,
                self._t(
                    "ins_yr_extremes_val",
                    hi_m=month_names[pk[0] - 1],
                    cur=cur,
                    hi=f"{pk[1]:,.0f}",
                    lo_m=month_names[lo[0] - 1],
                    lo=f"{lo[1]:,.0f}",
                ),
                UI_THEME["warning"],
            )
        elif pk is not None:
            self._set_label_cached(
                "ins_resist",
                self.insight_resist,
                self._t("ins_yr_extremes_single", hi_m=month_names[pk[0] - 1], cur=cur, hi=f"{pk[1]:,.0f}"),
                UI_THEME["primary"],
            )
        else:
            self._set_label_cached("ins_resist", self.insight_resist, self._t("ins_na"), UI_THEME["muted"])

        # 4. Top Annual Category
        cat_totals = yr_data["category_totals"]
        tot_spent = yr_data["total_spent"]
        if cat_totals and tot_spent > 0:
            tc, ta = max(cat_totals.items(), key=lambda x: x[1])
            pct = (ta / tot_spent) * 100.0
            denom = max(1, yr_data["spending_months"] or yr_data["tracked_months"] or 1)
            self._set_label_cached(
                "ins_ratio",
                self.insight_ratio,
                self._t(
                    "ins_yr_top_cat_val",
                    cat=tr_category(self.language, tc),
                    cur=cur,
                    amt=f"{ta:,.0f}",
                    pct=f"{pct:.0f}",
                    per_mo=f"{ta / denom:,.0f}",
                ),
                UI_THEME["primary"],
            )
        else:
            self._set_label_cached("ins_ratio", self.insight_ratio, self._t("ins_no_expenses"), UI_THEME["muted"])

        # 5. Annual Need vs Want Split
        if tot_spent > 0:
            ess_pct = (yr_data["total_essential"] / tot_spent) * 100.0
            want_pct = (yr_data["total_wants"] / tot_spent) * 100.0
            self._set_label_cached(
                "ins_avg",
                self.insight_avg,
                self._t(
                    "ins_yr_ratio_val",
                    ess=f"{ess_pct:.0f}",
                    want=f"{want_pct:.0f}",
                    cur=cur,
                    want_amt=f"{yr_data['total_wants']:,.0f}",
                ),
                UI_THEME["success"] if want_pct <= 25 else UI_THEME["warning"],
            )
        else:
            self._set_label_cached("ins_avg", self.insight_avg, self._t("ins_na"), UI_THEME["muted"])

        # 6. Impulse Shield & Vault (Year)
        tot_res = yr_data["total_resisted"]
        tot_w = yr_data["total_wants"]
        v_net = yr_data["vault_net"]
        v_sign = "+" if v_net >= 0 else "-"
        if tot_w + tot_res > 0:
            r_rate = (tot_res / (tot_w + tot_res)) * 100.0
            self._set_label_cached(
                "ins_daily",
                self.insight_daily_burn,
                self._t(
                    "ins_yr_impulse_val",
                    rate=f"{r_rate:.0f}",
                    cur=cur,
                    res=f"{tot_res:,.0f}",
                    sign=v_sign,
                    vault=f"{abs(v_net):,.0f}",
                ),
                UI_THEME["success"] if r_rate >= 50 or v_net > 0 else UI_THEME["warning"],
            )
        elif v_net != 0:
            self._set_label_cached(
                "ins_daily",
                self.insight_daily_burn,
                self._t("ins_yr_impulse_vault_only", sign=v_sign, cur=cur, vault=f"{abs(v_net):,.0f}", year=yr),
                "#14B8A6" if v_net > 0 else UI_THEME["danger"],
            )
        else:
            self._set_label_cached(
                "ins_daily", self.insight_daily_burn, self._t("ins_resist_empty"), UI_THEME["muted"]
            )

    def draw_analytics_charts(self):
        self._dirty_tabs["analytics"] = False
        appearance = ctk.get_appearance_mode()

        if self.analytics_scope == "year":
            self._draw_year_analytics_charts(appearance)
            return

        # Month mode: hide year-only controls & restore monthly insight titles
        if self.analytics_year_ctrl.winfo_manager():
            self.analytics_year_ctrl.grid_forget()
        if self.analytics_year_kpi_strip.winfo_manager():
            self.analytics_year_kpi_strip.grid_forget()
        self.analytics_scope_badge.configure(text=self.format_period(compact=False))
        self.insights_hdr_lbl.configure(text=self._t("insights_header"))
        for title_lbl, key in self.insight_title_labels:
            title_lbl.configure(text=self._t(key))

        # Single-pass aggregation for all 3 charts & insights
        category_totals = {}
        want_by_category = {}
        essential_total = 0.0
        want_total = 0.0
        bills_total = 0.0
        everyday_essential = 0.0
        everyday_want = 0.0

        for item in self.entries:
            cat = item.get("category", "Other")
            price = float(item.get("price", 0.0))
            nec = item.get("necessity", "Essential")
            etype = item.get("type")

            if price > 0:
                category_totals[cat] = category_totals.get(cat, 0.0) + price

            if nec == "Unnecessary":
                want_total += price
                if price > 0:
                    want_by_category[cat] = want_by_category.get(cat, 0.0) + price
                if etype == "Everyday Expense":
                    everyday_want += price
            else:
                essential_total += price
                if etype == "Everyday Expense":
                    everyday_essential += price

            if etype == "Monthly Bill":
                bills_total += price

        resisted_total = sum(float(r.get("price", 0.0)) for r in self.resisted)
        eff_income = self.get_effective_income()

        sig = (
            "month",
            appearance,
            self.color_theme,
            self.language,
            self.currency,
            round(self.ui_scale, 2),
            self.active_display_month,
            self.period_start.isoformat(),
            self.period_end.isoformat(),
            eff_income,
            self.want_limit,
            len(self.entries),
            len(self.resisted),
            tuple(sorted(category_totals.items())),
            round(essential_total, 2),
            round(want_total, 2),
            round(resisted_total, 2),
            round(bills_total, 2),
            round(everyday_essential, 2),
            round(everyday_want, 2),
        )
        if self.canvas is not None and self._last_analytics_sig == sig:
            return
        self._last_analytics_sig = sig

        if appearance == "Dark":
            bg_color = UI_THEME["surface"][1]
            chart_facecolor = UI_THEME["surface"][1]
            text_color = UI_THEME["text"][1]
            muted_color = UI_THEME["muted"][1]
            spine_color = UI_THEME["border"][1]
            grid_color = UI_THEME["border"][1]
        else:
            bg_color = UI_THEME["surface"][0]
            chart_facecolor = UI_THEME["surface"][0]
            text_color = UI_THEME["text"][0]
            muted_color = UI_THEME["muted"][0]
            spine_color = UI_THEME["border_strong"][0]
            grid_color = UI_THEME["border"][0]

        self._ensure_analytics_canvas(bg_color)

        ax1, ax2, ax3 = self.ax1, self.ax2, self.ax3
        for ax in (ax1, ax2, ax3):
            ax.set_facecolor(chart_facecolor)

        fs = self.ui_scale

        def _pt(base):
            return round(base * fs, 1)

        def _style_bar_axes(ax, title_text):
            ax.set_title(title_text, color=text_color, fontsize=_pt(10.5), fontweight="bold", pad=10, loc="left")
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.spines["left"].set_color(spine_color)
            ax.spines["bottom"].set_color(spine_color)
            ax.spines["left"].set_linewidth(0.8)
            ax.spines["bottom"].set_linewidth(0.8)
            ax.yaxis.grid(True, linestyle="--", alpha=0.45, color=grid_color, linewidth=0.8)
            ax.set_axisbelow(True)
            ax.tick_params(axis="x", colors=text_color, labelsize=_pt(8.5), length=0, pad=5)
            ax.tick_params(axis="y", colors=muted_color, labelsize=_pt(8.0), length=0, pad=5)

        # Chart 1: Spending by Category (Modern Donut Chart)
        if category_totals:
            sorted_cats = sorted(category_totals.items(), key=lambda x: x[1], reverse=True)
            labels = [tr_category(self.language, k) for k, _ in sorted_cats]
            sizes = [v for _, v in sorted_cats]
            total_cat = sum(sizes)
            colors = [CHART_COLORS[i % len(CHART_COLORS)] for i in range(len(labels))]

            wedges, _texts, _autotexts = ax1.pie(
                sizes,
                autopct=lambda p: f"{p:.0f}%" if p >= 5 else "",
                startangle=135,
                pctdistance=0.79,
                colors=colors,
                textprops={"color": "#FFFFFF", "fontsize": _pt(8.0), "weight": "bold"},
                wedgeprops={"width": 0.40, "edgecolor": bg_color, "linewidth": 2.0},
            )
            ax1.text(
                0,
                0.08,
                f"{self.currency}{total_cat:,.0f}",
                ha="center",
                va="center",
                color=text_color,
                fontsize=_pt(11.0),
                fontweight="bold",
            )
            ax1.text(
                0,
                -0.16,
                self._t("chart_total_spent"),
                ha="center",
                va="center",
                color=muted_color,
                fontsize=_pt(7.5),
            )
            ax1.legend(
                wedges,
                [f"{tr_category(self.language, k)} ({self.currency}{v:,.0f})" for k, v in sorted_cats],
                loc="center left",
                bbox_to_anchor=(0.94, 0.5),
                frameon=False,
                fontsize=_pt(8.0),
                labelcolor=text_color,
                handlelength=1.1,
                handletextpad=0.6,
            )
            ax1.set_title(
                self._t("chart_cat_title", month=self.active_display_month),
                color=text_color,
                fontsize=_pt(10.5),
                fontweight="bold",
                pad=8,
            )
        else:
            ax1.text(
                0.5,
                0.5,
                self._t("chart_no_data"),
                ha="center",
                va="center",
                color=muted_color,
                fontsize=_pt(10.0),
            )
            ax1.axis("off")

        # Chart 2: Essential vs Unnecessary vs Resisted
        imp_labels = [
            self._t("chart_lbl_essential"),
            self._t("chart_lbl_unnecessary"),
            self._t("chart_lbl_resisted"),
        ]
        imp_values = [essential_total, want_total, resisted_total]
        imp_colors = ["#6366F1", "#F59E0B", "#10B981"]

        bars2 = ax2.bar(imp_labels, imp_values, color=imp_colors, width=0.48, linewidth=0)
        if self.want_limit > 0:
            ax2.axhline(
                self.want_limit,
                color="#F43F5E",
                linestyle="--",
                linewidth=1.3,
                label=self._t("chart_want_cap", cur=self.currency, cap=f"{self.want_limit:,.0f}"),
            )
            ax2.legend(frameon=False, fontsize=_pt(8.0), labelcolor=text_color, loc="upper right")

        _style_bar_axes(ax2, self._t("chart_nwr_title"))

        max_imp = max(imp_values + ([self.want_limit] if self.want_limit > 0 else [0]))
        ax2.set_ylim(0, (max_imp if max_imp > 0 else 100) * 1.28)
        for bar in bars2:
            h = bar.get_height()
            ax2.annotate(
                f"{self.currency}{h:,.0f}",
                xy=(bar.get_x() + bar.get_width() / 2, h),
                xytext=(0, 5),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=_pt(8.5),
                fontweight="bold",
                color=text_color,
            )

        # Chart 3: Monthly Cashflow Breakdown
        total_spent = bills_total + everyday_essential + everyday_want
        net_savings = max(0.0, eff_income - total_spent)

        cf_labels = [
            self._t("chart_cf_salary"),
            self._t("chart_cf_bills"),
            self._t("chart_cf_day_need"),
            self._t("chart_cf_day_want"),
            self._t("chart_cf_savings"),
        ]
        cf_values = [eff_income, bills_total, everyday_essential, everyday_want, net_savings]
        cf_colors = ["#10B981", "#6366F1", "#0EA5E9", "#F59E0B", "#8B5CF6"]

        bars3 = ax3.bar(cf_labels, cf_values, color=cf_colors, width=0.46, linewidth=0)
        _style_bar_axes(ax3, self._t("chart_cf_title"))

        max_cf = max(cf_values) if cf_values and max(cf_values) > 0 else 100
        ax3.set_ylim(0, max_cf * 1.26)
        for bar in bars3:
            h = bar.get_height()
            ax3.annotate(
                f"{self.currency}{h:,.2f}",
                xy=(bar.get_x() + bar.get_width() / 2, h),
                xytext=(0, 5),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=_pt(8.5),
                fontweight="bold",
                color=text_color,
            )

        self.canvas.draw_idle()
        self._update_insights(category_totals, want_by_category, essential_total, want_total, resisted_total)

    def _update_insights(self, category_totals, want_by_category, essential_total, want_total, resisted_total):
        total_spent = essential_total + want_total

        if category_totals and total_spent > 0:
            top_cat = max(category_totals.items(), key=lambda x: x[1])
            pct = (top_cat[1] / total_spent) * 100
            self._set_label_cached(
                "ins_top_cat",
                self.insight_top_cat,
                f"{tr_category(self.language, top_cat[0])}: {self.currency}{top_cat[1]:,.2f} ({pct:.1f}%)",
                UI_THEME["primary"],
            )
        else:
            self._set_label_cached(
                "ins_top_cat", self.insight_top_cat, self._t("ins_no_expenses"), UI_THEME["muted"]
            )

        if want_by_category and want_total > 0:
            top_w = max(want_by_category.items(), key=lambda x: x[1])
            pct_w = (top_w[1] / want_total) * 100
            self._set_label_cached(
                "ins_top_want",
                self.insight_top_want,
                self._t(
                    "ins_top_want_val",
                    cat=tr_category(self.language, top_w[0]),
                    cur=self.currency,
                    amount=f"{top_w[1]:,.2f}",
                    pct=f"{pct_w:.0f}",
                ),
                UI_THEME["warning"],
            )
        else:
            self._set_label_cached(
                "ins_top_want", self.insight_top_want, self._t("ins_zero_want"), UI_THEME["success"]
            )

        total_impulse_decisions = want_total + resisted_total
        if total_impulse_decisions > 0:
            resist_rate = (resisted_total / total_impulse_decisions) * 100
            self._set_label_cached(
                "ins_resist",
                self.insight_resist,
                self._t(
                    "ins_resist_val",
                    rate=f"{resist_rate:.0f}",
                    cur=self.currency,
                    saved=f"{resisted_total:,.2f}",
                ),
                UI_THEME["success"] if resist_rate >= 50 else UI_THEME["warning"],
            )
        else:
            self._set_label_cached(
                "ins_resist", self.insight_resist, self._t("ins_resist_empty"), UI_THEME["muted"]
            )

        if total_spent > 0:
            ess_pct = (essential_total / total_spent) * 100
            want_pct = (want_total / total_spent) * 100
            self._set_label_cached(
                "ins_ratio",
                self.insight_ratio,
                self._t("ins_ratio_val", ess=f"{ess_pct:.0f}", want=f"{want_pct:.0f}"),
                UI_THEME["success"] if want_pct <= 25 else UI_THEME["warning"],
            )
        else:
            self._set_label_cached("ins_ratio", self.insight_ratio, self._t("ins_na"), UI_THEME["muted"])

        if self.entries:
            avg_expense = total_spent / len(self.entries)
            self._set_label_cached(
                "ins_avg",
                self.insight_avg,
                self._t(
                    "ins_avg_val",
                    cur=self.currency,
                    avg=f"{avg_expense:,.2f}",
                    count=len(self.entries),
                ),
                UI_THEME["primary"],
            )
        else:
            self._set_label_cached("ins_avg", self.insight_avg, self._t("ins_na"), UI_THEME["muted"])

        today = date.today()
        if self.view_mode:
            days_left = max(1, (self.period_end - self.period_start).days + 1)
        else:
            ref_today = max(today, self.period_start)
            days_left = max(1, (self.period_end - ref_today).days + 1)
        eff_income = self.get_effective_income()
        remaining = eff_income - total_spent

        if eff_income > 0:
            if remaining >= 0:
                daily_burn = remaining / days_left
                self._set_label_cached(
                    "ins_daily",
                    self.insight_daily_burn,
                    self._t("ins_daily_ok", cur=self.currency, daily=f"{daily_burn:,.2f}", days=days_left),
                    UI_THEME["success"],
                )
            else:
                self._set_label_cached(
                    "ins_daily",
                    self.insight_daily_burn,
                    self._t("ins_daily_over", cur=self.currency, over=f"{abs(remaining):,.2f}"),
                    UI_THEME["danger"],
                )
        else:
            self._set_label_cached(
                "ins_daily", self.insight_daily_burn, self._t("ins_daily_unset"), UI_THEME["muted"]
            )


if __name__ == "__main__":
    app = BudgetApp()
    app.mainloop()