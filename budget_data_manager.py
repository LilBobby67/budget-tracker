"""Shared Data Manager for Budget Tracker.

Handles configuration, monthly data archives, rolling backups, month rollover,
color themes, recurring bill auto-sync & paid tracking, presets, wishlist cooldowns,
daily budget & work-hours math, and analytics across both PC (Desktop) and Mobile (Android / Flet) apps.
"""

import calendar
import copy
import csv
from calendar_spans import MAX_SPAN_DAYS, days_of
import functools
import io
import uuid
from datetime import date, datetime, timedelta
from functools import lru_cache
import hashlib
import json
import math
import os
import re
import shutil
import tempfile
import time
import sys
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

import nutrition_data
from storage import BudgetError, DamagedFile, Store, parse_amount, parse_document, write_atomic, next_id
from translations import (
    SHORT_MONTHS,
    INCOME_TAGS,
    canon_income_tag,
    format_short_date,
    normalize_lang,
    tr,
    tr_category,
    tr_necessity,
    tr_type,
)

LEGACY_DATA_FILE = "budget_data.json"
CONFIG_FILE = "budget_config.json"
MONTHLY_DIR = "monthly_data"
BACKUP_DIR = "backups"
AUTO_BACKUPS_KEPT = 7
DEFAULT_REMINDER_TIME = "10:00"
PAST_EDIT_IDLE_SEC = 300  # an unlocked old period locks again after this long without a change


def clock_time(value: Any) -> str:
    """A valid "HH:MM", or the default reminder time."""
    text = str(value or "")
    return text if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", text) else DEFAULT_REMINDER_TIME
MAX_ROLLING_BACKUPS = 5
WORK_HOURS_PER_MONTH = 168.0
WORK_HOURS_PER_DAY = 8.0
WORK_HOURS_MODES = ("auto", "manual")
DEFAULT_SALARY_DAY = 1
MONTH_FILE_RE = re.compile(r"^budget_(\d{4}-\d{2}(?:-\d{2})?)\.json$")
MONTH_KEY_RE = re.compile(r"^\d{4}-\d{2}(?:-\d{2})?$")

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
    "Medicine",
    "Alcohol",
    "Addictions",
    "Tasks",
    "Other",
]

# To-do list payments
TODO_CATEGORY = "Tasks"  # expense category used for task payments / debts
TODO_PAY_NONE = "none"  # plain task, no money
TODO_PAY_ON_COMPLETE = "on_complete"  # amount is spent (subtracted) when the task is completed
TODO_PAY_SCHEDULED = "scheduled"  # amount is due on a date; handled like a one-time recurring bill

EXPENSE_TYPES = ["Everyday Expense", "Monthly Bill"]
NECESSITY_LEVELS = ["Essential", "Unnecessary"]
SORT_OPTIONS = ["Newest Date", "Oldest Date", "Highest Price", "Lowest Price"]
COOLDOWN_OPTIONS = {
    "24 Hours": 24,
    "48 Hours": 48,
    "72 Hours": 72,
    "7 Days": 168,
}
CURRENCIES = ["€", "$", "£", "¥", "zł", "CHF", "C$", "A$"]
APPEARANCE_MODES = ("System", "Dark", "Light")
UI_SCALE_MIN = 0.75
UI_SCALE_MAX = 1.50
UI_SCALE_STEP = 0.05
UI_SCALE_DEFAULT = 1.00
SAVINGS_SOURCES = [
    "General",
    "Emergency Fund",
    "Investments",
    "Travel",
    "Big Purchase",
    "Bonus / Gift",
]
SAVINGS_HORIZONS = (1, 3, 5, 10)
DEFAULT_SIDEBAR_CARD_ORDER = ["salary", "spent", "balance", "savings", "daily", "burn", "want", "resisted"]
UNGROUPED_REC_GROUP_KEY = "__ungrouped__"


def _clean_fx_url(value: Any) -> str:
    """The saved exchange-rate address if it is usable, else '' (the default)."""
    import fx

    text = str(value or "").strip()
    return text if fx.valid_url(text) and text != fx.DEFAULT_URL else ""


def normalize_ui_scale(val: Any) -> float:
    """Clamp and snap UI/text scale to 5% steps within [0.75, 1.50]."""
    try:
        v = float(val)
    except (TypeError, ValueError):
        return UI_SCALE_DEFAULT
    v = max(UI_SCALE_MIN, min(UI_SCALE_MAX, v))
    return round(round(v / UI_SCALE_STEP) * UI_SCALE_STEP, 2)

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

# ---------------------------------------------------------------------------
# Color Themes (100% synced with budget_app.py)
# ---------------------------------------------------------------------------

BASE_UI_THEME: Dict[str, Tuple[str, str]] = {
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
    "ghost_hover": ("#E2E8F0", "#334155"),
    "success": ("#059669", "#10B981"),
    "success_hover": ("#047857", "#059669"),
    "teal": ("#0D9488", "#0F766E"),
    "teal_hover": ("#0F766E", "#115E59"),
    "warning": ("#D97706", "#F59E0B"),
    "warning_btn": ("#D97706", "#B45309"),
    "warning_btn_hover": ("#B45309", "#92400E"),
    "danger": ("#E11D48", "#F43F5E"),
    "danger_hover": ("#BE123C", "#E11D48"),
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
    "chip_want_bg": ("#FFFBEB", "#3B2309"),
    "chip_want_hover": ("#FEF3C7", "#52300C"),
    "chip_want_fg": ("#92400E", "#FDE68A"),
    "chip_want_border": ("#FDE68A", "#78350F"),
    "chip_need_bg": ("#EEF2FF", "#1E293B"),
    "chip_need_hover": ("#E0E7FF", "#334155"),
    "chip_need_fg": ("#3730A3", "#C7D2FE"),
    "chip_need_border": ("#C7D2FE", "#475569"),
    "toast_ok_bg": ("#DCFCE7", "#064E3B"),
    "toast_ok_fg": ("#166534", "#A7F3D0"),
    "toast_info_bg": ("#E0E7FF", "#1E1B4B"),
    "toast_info_fg": ("#3730A3", "#C7D2FE"),
    "toast_warn_bg": ("#FEF3C7", "#451A03"),
    "toast_warn_fg": ("#92400E", "#FDE68A"),
}

_SOFT_LIGHT_SEMANTICS: Dict[str, Tuple[str, str]] = {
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


def _make_theme_palette(overrides: Dict[str, Tuple[str, str]], soft_light: bool = False) -> Dict[str, Tuple[str, str]]:
    palette = copy.deepcopy(BASE_UI_THEME)
    if soft_light:
        palette.update(_SOFT_LIGHT_SEMANTICS)
    palette.update(overrides)
    return palette


def _mix(a: str, b: str, t: float) -> str:
    x = [int(a[i : i + 2], 16) for i in (1, 3, 5)]
    y = [int(b[i : i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(p + (q - p) * t):02X}" for p, q in zip(x, y))


def _calm_palette(accent: Tuple[str, str], light: Tuple[str, str, str, str, str],
                  dark: Tuple[str, str, str, str, str], sections: Dict[str, Tuple[str, str]]) -> Dict[str, Tuple[str, str]]:
    """A calm theme: paper-like ground, white boxes, dark ink and one quiet accent. The "calm" entry tells the
    screens to mute every other colour too (folders, categories, charts, tags) to at most that saturation.

    ``light`` and ``dark`` are (ground, box, line, ink, muted); ``sections`` the Transactions tab's header
    colours (income, bills, dues, other), picked to go with the accent."""
    la, da = accent
    lg, lc, ll, li, lm = light
    dg, dc, dl, di, dm = dark
    lsoft, dsoft = _mix(la, "#FFFFFF", 0.86), _mix(dc, da, 0.22)
    lsoft2, dsoft2 = _mix(la, "#FFFFFF", 0.76), _mix(dc, da, 0.32)
    ltrack, dtrack = _mix(lg, ll, 0.45), _mix(dc, dl, 0.6)
    pairs = {
        "bg": (lg, dg),
        "surface": (lc, dc),
        "surface_alt": (_mix(lg, lc, 0.5), _mix(dg, dc, 0.5)),
        "surface_hover": (ltrack, _mix(dc, dl, 0.5)),
        "border": (ll, dl),
        "border_strong": (_mix(ll, li, 0.15), _mix(dl, di, 0.15)),
        "text": (li, di),
        "muted": (lm, dm),
        "primary": (la, da),
        "primary_hover": (_mix(la, "#000000", 0.25), _mix(da, "#000000", 0.15)),
        "secondary": (lsoft, dsoft),
        "secondary_hover": (lsoft2, dsoft2),
        "secondary_text": (_mix(la, li, 0.5), di),
        "entry_bg": (lc, _mix(dg, dc, 0.5)),
        "entry_border": (ll, dl),
        "option_bg": (lg, dc),
        "option_btn": (ltrack, dtrack),
        "option_btn_hover": (ll, dl),
        "seg_bg": (ltrack, dg),
        "seg_unselected": (ltrack, dg),
        "seg_unselected_hover": (ll, dc),
        "progress_track": (ltrack, dtrack),
        "ghost_hover": (ltrack, dtrack),
        "chip_need_bg": (lsoft, dsoft),
        "chip_need_hover": (lsoft2, dsoft2),
        "chip_need_fg": (_mix(la, li, 0.4), _mix(da, di, 0.4)),
        "chip_need_border": (_mix(la, "#FFFFFF", 0.6), _mix(dc, da, 0.45)),
        "toast_info_bg": (lsoft, dsoft),
        "toast_info_fg": (_mix(la, li, 0.4), di),
        "success": ("#3D7A5F", "#7DBA9C"),
        "success_hover": ("#2F6049", "#6AA88A"),
        "teal": ("#3A7470", "#7AB3AE"),
        "teal_hover": ("#2E5C59", "#679F9A"),
        "warning": ("#B0652A", "#DDA36C"),
        "warning_btn": ("#B0652A", "#B97A45"),
        "warning_btn_hover": ("#8F5222", "#A0683A"),
        "danger": ("#A84848", "#DE8A80"),
        "danger_hover": ("#8A3A3A", "#C9766C"),
        "calm": ("0.34", "0.38"),
        **{"sec_" + name: pair for name, pair in sections.items()},
    }
    return _make_theme_palette(pairs, soft_light=True)


COLOR_THEME_ORDER = [
    "classic",
    "mint_light",
    "peach_light",
    "sky_light",
    "lavender_light",
    "rose_dark",
    "gold_dark",
    # Calm themes, each a quiet partner of the standard theme in the same place above.
    "calm_slate",
    "calm_forest",
    "calm_clay",
    "calm_ocean",
    "calm_plum",
    "calm_rose",
    "calm_brass",
]

# What someone starting fresh sees. Settings saved before keep their own theme (a missing one stays "classic").
DEFAULT_COLOR_THEME = "calm_slate"

# Themes that mute the whole app, not only its main surfaces. The theme pickers list them as a group of their own.
CALM_THEMES = ("calm_slate", "calm_forest", "calm_clay", "calm_ocean", "calm_plum", "calm_rose", "calm_brass")

LEGACY_THEME_ALIASES = {
    "ocean_dark": "sky_light",
    "forest_dark": "mint_light",
}

COLOR_THEMES: Dict[str, Dict[str, Any]] = {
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
    "calm_forest": {
        "label_key": "theme_calm_forest",
        "default_appearance": "Light",
        "swatches": ("#F2F1EC", "#2F5D50", "#141815"),
        "palette": _calm_palette(
            ("#2F5D50", "#6FB89D"),
            ("#F2F1EC", "#FFFFFF", "#DDD9D0", "#1C1B19", "#6B6860"),
            ("#121513", "#1D2320", "#303832", "#EEF0EC", "#9AA39C"),
            dict(income=("#5F8A6B", "#8DB89A"), bills=("#9A8450", "#C9B27C"), dues=("#A8705A", "#D49C86"),
                 other=("#7C8278", "#A6ADA2")),
        ),
    },
    "calm_slate": {
        "label_key": "theme_calm_slate",
        "default_appearance": "Light",
        "swatches": ("#EFF1F3", "#3B4A57", "#111417"),
        "palette": _calm_palette(
            ("#3B4A57", "#9DB0C0"),
            ("#EFF1F3", "#FFFFFF", "#D8DDE2", "#1A1D21", "#646B73"),
            ("#111417", "#1C2026", "#2E343C", "#ECEFF2", "#99A2AC"),
            dict(income=("#4F8580", "#86B5B0"), bills=("#6C7699", "#9DA6C8"), dues=("#A3845A", "#CFAF82"),
                 other=("#78818B", "#A5AEB8")),
        ),
    },
    "calm_clay": {
        "label_key": "theme_calm_clay",
        "default_appearance": "Light",
        "swatches": ("#F4F0EA", "#8E4E33", "#171311"),
        "palette": _calm_palette(
            ("#8E4E33", "#D9A084"),
            ("#F4F0EA", "#FFFFFF", "#E0D8CD", "#211B17", "#6F665E"),
            ("#171311", "#231E1A", "#38302A", "#F2EDE8", "#A89D94"),
            dict(income=("#7A8656", "#A9B57F"), bills=("#8A6470", "#BB929D"), dues=("#B58A55", "#DDB37E"),
                 other=("#8A7E73", "#B5A99E")),
        ),
    },
    "calm_ocean": {
        "label_key": "theme_calm_ocean",
        "default_appearance": "Light",
        "swatches": ("#EEF2F5", "#2F5F8A", "#0F1419"),
        "palette": _calm_palette(
            ("#2F5F8A", "#7FB0DD"),
            ("#EEF2F5", "#FFFFFF", "#D6DEE6", "#18202A", "#5F6B78"),
            ("#0F1419", "#1A2129", "#2C3641", "#EAF0F5", "#96A3B0"),
            dict(income=("#4C8577", "#82B5A8"), bills=("#6F6A9A", "#A29DC9"), dues=("#A9825A", "#D3AD84"),
                 other=("#76808A", "#A3ADB7")),
        ),
    },
    "calm_plum": {
        "label_key": "theme_calm_plum",
        "default_appearance": "Light",
        "swatches": ("#F3F0F4", "#6C4E86", "#151217"),
        "palette": _calm_palette(
            ("#6C4E86", "#B79BD2"),
            ("#F3F0F4", "#FFFFFF", "#DFD8E3", "#1F1A24", "#6A6170"),
            ("#151217", "#211C24", "#352D39", "#F0ECF2", "#A69BAB"),
            dict(income=("#5C8770", "#8CB59E"), bills=("#7E5F86", "#B394BA"), dues=("#A57E5C", "#D0A985"),
                 other=("#827A88", "#AEA6B3")),
        ),
    },
    "calm_rose": {
        "label_key": "theme_calm_rose",
        "default_appearance": "Dark",
        "swatches": ("#171113", "#B56F88", "#241B1F"),
        "palette": _calm_palette(
            ("#8E4A63", "#D59AAF"),
            ("#F5F0F1", "#FFFFFF", "#E3D7DA", "#231A1D", "#6F6266"),
            ("#171113", "#241B1F", "#3A2D32", "#F3ECEE", "#AC9CA2"),
            dict(income=("#5F8770", "#8FB59F"), bills=("#86647A", "#B997AC"), dues=("#B07D5F", "#D8A888"),
                 other=("#887B80", "#B3A6AB")),
        ),
    },
    "calm_brass": {
        "label_key": "theme_calm_brass",
        "default_appearance": "Dark",
        "swatches": ("#121212", "#B39A5E", "#1C1C1D"),
        "palette": _calm_palette(
            ("#7A6430", "#C9AE6E"),
            ("#F2F1ED", "#FFFFFF", "#DCD9D0", "#1E1D1A", "#68655D"),
            ("#121212", "#1C1C1D", "#2F2F31", "#EEEDE9", "#A3A19B"),
            dict(income=("#5E8569", "#8DB396"), bills=("#6E7290", "#A0A4C0"), dues=("#A07A4E", "#CCA678"),
                 other=("#7E7C76", "#ABA9A3")),
        ),
    },
}


def resolve_theme_palette(color_theme: str, is_dark: bool) -> Dict[str, str]:
    """Return flat {token: hex_color} dict for the chosen theme and dark/light state."""
    theme_def = COLOR_THEMES.get(color_theme, COLOR_THEMES["classic"])
    idx = 1 if is_dark else 0
    return {k: v[idx] for k, v in theme_def["palette"].items()}


def hex_rel_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return 0.5
    r, g, b = (int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))

    def _lin(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast_text_for_bg(bg_hex: str) -> str:
    """Return high-contrast text color (#FFFFFF or #0F172A) for a background hex."""
    lum = hex_rel_luminance(bg_hex)
    white = 1.05 / (lum + 0.05)
    dark = (lum + 0.05) / (hex_rel_luminance("#0F172A") + 0.05)
    # White is preferred while it reads well; on bright fills the dark text is used.
    return "#FFFFFF" if white >= 4.0 or white >= dark else "#0F172A"


# ---------------------------------------------------------------------------
# Pure Helpers
# ---------------------------------------------------------------------------

def _dir_is_writable(path: str) -> bool:
    """Verify directory exists and actually allows creating files (reliable on Windows UAC/Program Files)."""
    if not path or not os.path.isdir(path):
        return False
    probe = os.path.join(path, f".bt_write_probe_{os.getpid()}.tmp")
    try:
        with open(probe, "w", encoding="utf-8") as f:
            f.write("")
        return True
    except OSError:
        return False
    finally:
        try:
            if os.path.exists(probe):
                os.remove(probe)
        except OSError:
            pass


def resolve_storage_dir(is_mobile: bool = False) -> str:
    """Resolve writable data directory.

    - On Android/iOS (Flet packaged app): uses FLET_APP_STORAGE_DATA so user data
      persists across APK updates and never hits read-only bundle paths.
    - When packaged as a desktop executable (`sys.frozen` or Flet desktop bundle):
      stores data right next to `sys.executable` if writable, otherwise falls back
      to `FLET_APP_STORAGE_DATA` (never inside a temporary extraction directory).
    - When running from Python source on PC: uses the project directory so
      `budget_desktop_ui.py` and `flet_app.py` share data seamlessly.
    """
    app_storage = os.environ.get("FLET_APP_STORAGE_DATA", "").strip()
    if is_mobile and app_storage:
        os.makedirs(app_storage, exist_ok=True)
        return app_storage

    exe_name = os.path.basename(sys.executable or "").lower()
    is_packaged_exe = bool(getattr(sys, "frozen", False)) or (
        not is_mobile
        and bool(exe_name)
        and not exe_name.startswith(("python", "pypy"))
        and exe_name.endswith(".exe")
    )
    if is_packaged_exe:
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        if _dir_is_writable(exe_dir):
            return exe_dir
        if app_storage:
            os.makedirs(app_storage, exist_ok=True)
            return app_storage
        fallback = os.path.join(os.path.expanduser("~"), "BudgetTrackerData")
        os.makedirs(fallback, exist_ok=True)
        return fallback

    script_dir = os.path.dirname(os.path.abspath(__file__))
    if _dir_is_writable(script_dir):
        return script_dir
    if app_storage:
        os.makedirs(app_storage, exist_ok=True)
        return app_storage
    return os.getcwd()


def format_hours(val: Any) -> str:
    """Format monthly work hours cleanly (e.g. 168.0 -> '168', 160.5 -> '160.5')."""
    try:
        num = float(val)
        if num <= 0:
            num = WORK_HOURS_PER_MONTH
    except (TypeError, ValueError):
        num = WORK_HOURS_PER_MONTH
    if num.is_integer():
        return str(int(num))
    return f"{num:.2f}".rstrip("0").rstrip(".")


def normalize_salary_day(val: Any) -> int:
    """Normalize payday day-of-month to an integer in [1, 31] (default 1)."""
    try:
        d = int(val)
    except (TypeError, ValueError):
        return DEFAULT_SALARY_DAY
    return max(1, min(31, d))


def clamped_payday(year: int, month: int, salary_day: int) -> date:
    """Return the payday date in (year, month), clamping day to the month's length."""
    sd = normalize_salary_day(salary_day)
    last = calendar.monthrange(year, month)[1]
    return date(year, month, min(sd, last))


def add_months_payday(ref_date: date, months: int, salary_day: int) -> date:
    """Shift ref_date's (year, month) by `months` and snap to clamped salary_day."""
    total = (ref_date.year * 12 + (ref_date.month - 1)) + months
    ny, nm0 = divmod(total, 12)
    return clamped_payday(ny, nm0 + 1, salary_day)


def next_payday_after(ref_date: date, salary_day: int) -> date:
    """Return the first payday strictly after ref_date (used for first-start partial period)."""
    sd = normalize_salary_day(salary_day)
    cand = clamped_payday(ref_date.year, ref_date.month, sd)
    if cand > ref_date:
        return cand
    return add_months_payday(date(ref_date.year, ref_date.month, 1), 1, sd)


EARLY_SALARY_DAYS = 15


def early_salary_date(today: date, salary_day: int) -> Optional[date]:
    """The coming payday, if it is close enough that its salary may already have arrived."""
    coming = next_payday_after(today, salary_day)
    return coming if (coming - today).days <= EARLY_SALARY_DAYS else None


def first_next_payday(today: date, salary_day: int, salary_received: bool) -> date:
    """When the first period ends: skip the coming payday if its salary is already here."""
    early = early_salary_date(today, salary_day)
    return next_payday_after(early if salary_received and early else today, salary_day)


def period_bounds_for_date(ref_date: date, salary_day: int) -> Tuple[date, date, date]:
    """Return (period_start, period_end, planned_next_payday) containing ref_date.

    Periods always end the day before the next planned payday (no overlap):
    e.g., salary_day=10 -> Dec 10 – Jan 9 (planned_next_payday = Jan 10).
    """
    sd = normalize_salary_day(salary_day)
    this_pd = clamped_payday(ref_date.year, ref_date.month, sd)
    if ref_date >= this_pd:
        p_start = this_pd
        planned_next = add_months_payday(this_pd, 1, sd)
    else:
        p_start = add_months_payday(this_pd, -1, sd)
        planned_next = this_pd
    p_end = planned_next - timedelta(days=1)
    return p_start, p_end, planned_next


def period_key_for_start(start_dt: date, salary_day: int = DEFAULT_SALARY_DAY, is_early: bool = False) -> str:
    """Return 'YYYY-MM' for standard 1st-of-month periods, or 'YYYY-MM-DD' for custom/early payday periods."""
    if normalize_salary_day(salary_day) == 1 and start_dt.day == 1 and not is_early:
        return start_dt.strftime("%Y-%m")
    return start_dt.isoformat()


def format_period_label(start_dt: date, end_dt: date, lang: str = "en", compact: bool = False) -> str:
    """Format a budget period as its dates (e.g. 'Dec 1 – Dec 31' or 'Dec 10 – Jan 9')."""
    if compact:
        label = f"{format_short_date(lang, start_dt, False)} – {format_short_date(lang, end_dt, False)}"
        if date.today().year in (start_dt.year, end_dt.year):
            return label
        return f"{label} {end_dt.year}"  # otherwise last year's months would look like this year's
    if start_dt.year != end_dt.year:
        return f"{format_short_date(lang, start_dt, True)} – {format_short_date(lang, end_dt, True)}"
    return f"{format_short_date(lang, start_dt, False)} – {format_short_date(lang, end_dt, True)}"


def workday_month_for_period(
    month_key: Optional[str] = None,
    period_start: Optional[date] = None,
    period_end: Optional[date] = None,
    planned_next_payday: Optional[date] = None,
) -> str:
    """Determine the canonical YYYY-MM calendar month used for automatic workday hours."""
    if period_start is not None and period_end is not None:
        if period_start.year == period_end.year and period_start.month == period_end.month:
            return period_start.strftime("%Y-%m")
        if planned_next_payday is not None:
            prev_pd = add_months_payday(planned_next_payday, -1, 1)
            return prev_pd.strftime("%Y-%m")
        return period_start.strftime("%Y-%m")
    if isinstance(month_key, str) and MONTH_KEY_RE.match(month_key.strip()):
        return month_key.strip()[:7]
    return date.today().strftime("%Y-%m")


def count_month_workdays(month_key: Optional[str] = None) -> int:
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


def calc_auto_work_hours(month_key: Optional[str] = None) -> float:
    """Calculate automatic monthly work hours as (Mon–Fri weekdays in month) * 8h."""
    return float(count_month_workdays(month_key) * WORK_HOURS_PER_DAY)


def clean_todo_due(raw: Any, required: bool = False) -> str:
    """Validate a task due date (ISO 'YYYY-MM-DD'); '' is allowed unless `required`."""
    due = str(raw or "").strip()
    if not due:
        if required:
            raise ValueError("A scheduled payment needs a valid due date (YYYY-MM-DD).")
        return ""
    if parse_iso_date(due) is None:
        raise ValueError("Invalid due date (expected YYYY-MM-DD).")
    return due


def clean_start(raw: Any, due: str) -> str:
    """A multi-day task's start date. '' for a task on one day (also when start and end are the same)."""
    start = str(raw or "").strip()
    if not start:
        return ""
    first, last = parse_iso_date(start), parse_iso_date(due)
    if first is None:
        raise ValueError("Invalid start date (expected YYYY-MM-DD).")
    if last is None:
        raise ValueError("A start date needs an end date.")
    if first > last:
        raise ValueError("The end date cannot be before the start date.")
    if (last - first).days >= MAX_SPAN_DAYS:
        raise ValueError("A task can last at most a year.")
    return "" if first == last else start


def entry_amount(entry: Dict[str, Any]) -> float:
    """What was paid for this purchase. One counted inside a bigger purchase has a "price" of 0, so the
    money is not subtracted twice, and keeps what was paid in "linked_price"."""
    return float(entry.get("linked_price" if entry.get("part_of") else "price", 0.0) or 0.0)


def clean_subtasks(raw: Any) -> List[Dict[str, Any]]:
    """A task's child tasks: titled, with an id of their own inside the task. A shopping ingredient
    also keeps its food name, grams and price."""
    out: List[Dict[str, Any]] = []
    used: set = set()
    items = [i for i in (raw if isinstance(raw, list) else []) if isinstance(i, dict)]
    spare = max([int(i["id"]) for i in items if isinstance(i.get("id"), int)], default=0)
    for item in items:
        title = str(item.get("title", "") or "").strip()
        if not title:
            continue
        ident = item.get("id")
        if not isinstance(ident, int) or ident in used:
            spare += 1
            ident = spare
        used.add(ident)
        sub = {"id": ident, "title": title, "done": bool(item.get("done", False))}
        sub.update({k: item[k] for k in ("name", "grams", "price") if item.get(k) not in (None, "")})
        out.append(sub)
    return out


PHOTO_DIR = "task_photos"  # pictures attached to tasks, kept on this device beside the data
PHOTO_MAX_SIDE = 1600  # a picked picture is shrunk to at most this many pixels on its longer side
MAX_TASK_PHOTOS = 8
_PHOTO_NAME = re.compile(r"^[A-Za-z0-9_-]{1,40}\.(jpg|png)$")  # plain file names only: nothing can point outside the folder


def clean_photos(raw: Any) -> List[str]:
    """A task's picture file names: plain names, no repeats, a handful at most."""
    out: List[str] = []
    for name in raw if isinstance(raw, list) else []:
        if isinstance(name, str) and _PHOTO_NAME.match(name) and name not in out:
            out.append(name)
    return out[:MAX_TASK_PHOTOS]


def shrink_photo(raw: bytes) -> Optional[Tuple[bytes, str]]:
    """(bytes, extension) of a picture made at most PHOTO_MAX_SIDE pixels on its longer side, turned upright as
    its camera meant. None when it is not a picture. Without Pillow (an install that lacks it) the picture is
    kept as it is, when it is a JPEG or PNG."""
    try:
        from PIL import Image, ImageOps
    except ImportError:
        if raw[:3] == b"\xff\xd8\xff":
            return raw, "jpg"
        return (raw, "png") if raw[:8] == b"\x89PNG\r\n\x1a\n" else None
    try:
        with Image.open(io.BytesIO(raw)) as src:
            image = ImageOps.exif_transpose(src)
            image.thumbnail((PHOTO_MAX_SIDE, PHOTO_MAX_SIDE))
            out = io.BytesIO()
            if image.mode in ("RGBA", "LA", "P") and "transparency" in image.info or image.mode in ("RGBA", "LA"):
                image.convert("RGBA").save(out, "PNG", optimize=True)
                return out.getvalue(), "png"
            image.convert("RGB").save(out, "JPEG", quality=85, optimize=True)
            return out.getvalue(), "jpg"
    except Exception:
        return None


def clean_notify(data: Dict[str, Any]) -> Tuple[str, str]:
    """A task's own notification as (YYYY-MM-DD, HH:MM), or ('', '') when none is set."""
    day = str(data.get("notify_date") or "").strip()
    clock = str(data.get("notify_time") or "").strip()
    if not day and not clock:
        return "", ""
    found = re.fullmatch(r"(\d{1,2})[:.]?(\d{2})", clock)
    if parse_iso_date(day) is None or not found or int(found[1]) > 23 or int(found[2]) > 59:
        raise ValueError("A notification needs a date and a time (HH:MM).")
    return day, f"{int(found[1]):02d}:{found[2]}"


def parse_iso_date(date_str: str) -> Optional[date]:
    """Parse YYYY-MM-DD into a date object, or return None."""
    if not isinstance(date_str, str) or len(date_str) != 10 or date_str[4] != "-" or date_str[7] != "-":
        return None
    try:
        return date.fromisoformat(date_str)
    except ValueError:
        return None


def validate_iso_date(date_str: str) -> bool:
    return parse_iso_date(date_str) is not None


@lru_cache(maxsize=128)
def _default_month_bounds(month_key: str) -> Tuple[date, date]:
    """Return default (start_date, end_date) for 'YYYY-MM' or 'YYYY-MM-DD'."""
    key = month_key.strip()
    if len(key) == 10:
        d = parse_iso_date(key)
        if d is not None:
            p_end = add_months_payday(d, 1, d.day) - timedelta(days=1)
            return d, p_end
    ym = key[:7]
    year, month = map(int, ym.split("-"))
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


def month_bounds(
    month_key: str,
    period_start: Optional[date] = None,
    period_end: Optional[date] = None,
) -> Tuple[date, date]:
    """Return inclusive (period_start, period_end) for a period key or explicit bounds."""
    if period_start is not None and period_end is not None:
        return period_start, period_end
    return _default_month_bounds(month_key)


def bill_months(bill: Dict[str, Any]) -> List[int]:
    """Calendar months (1-12) a recurring bill is limited to; empty means every month."""
    raw = bill.get("months")
    if not isinstance(raw, (list, tuple, set)):
        return []
    return sorted({m for m in raw if isinstance(m, int) and 1 <= m <= 12})


def _due_in_months(start_dt: date, months: List[int], m_start: date, m_end: date) -> Optional[date]:
    """First due date inside the period that falls in one of the allowed months."""
    year, month = m_start.year, m_start.month
    while (year, month) <= (m_end.year, m_end.month):
        cand = date(year, month, min(start_dt.day, calendar.monthrange(year, month)[1]))
        if month in months and m_start <= cand <= m_end and cand >= start_dt:
            return cand
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return None


def is_recurring_bill_active(
    bill: Dict[str, Any],
    month_key: str,
    period_start: Optional[date] = None,
    period_end: Optional[date] = None,
) -> bool:
    """Check if a recurring bill applies to the specified budget period."""
    start_dt = parse_iso_date(bill.get("start_date", ""))
    if start_dt is None:
        return False
    m_start, m_end = month_bounds(month_key, period_start, period_end)
    if start_dt > m_end:
        return False
    end_str = (bill.get("end_date") or "").strip()
    if end_str:
        end_dt = parse_iso_date(end_str)
        if end_dt is None or end_dt < m_start:
            return False
    months = bill_months(bill)
    return not months or _due_in_months(start_dt, months, m_start, m_end) is not None


def recurring_bill_status(
    bill: Dict[str, Any],
    month_key: str,
    lang: str = "en",
    period_start: Optional[date] = None,
    period_end: Optional[date] = None,
    paid_now: bool = False,
    money: Optional[Callable[[float], str]] = None,
) -> Tuple[str, str]:
    """Return localized (status_text, hex_color) matching budget_app.py.
    ``paid_now``: this period's payment is already marked paid, so it no longer counts as "left".
    ``money``: formats an amount; with it a bill that has an end date also says how much is left to pay."""
    start_dt = parse_iso_date(bill.get("start_date", ""))
    if start_dt is None:
        return tr(lang, "rec_status_invalid"), "#EF4444"
    m_start, m_end = month_bounds(month_key, period_start, period_end)
    if start_dt > m_end:
        return tr(lang, "rec_status_starts", date=bill.get("start_date", "")), "#3B82F6"
    end_str = (bill.get("end_date") or "").strip()
    if end_str:
        end_dt = parse_iso_date(end_str)
        if end_dt is not None:
            if end_dt < m_start:
                return tr(lang, "rec_status_finished", date=end_str), "#6B7280"
    months = bill_months(bill)
    if months:
        names = SHORT_MONTHS.get(lang, SHORT_MONTHS["en"])
        active = _due_in_months(start_dt, months, m_start, m_end) is not None
        listed = ", ".join(names[m - 1] for m in months)
        return tr(lang, "rec_status_only", months=listed), "#10B981" if active else "#6B7280"
    if end_str:
        end_dt = parse_iso_date(end_str)
        if end_dt is not None:
            months_left = (end_dt.year - m_start.year) * 12 + (end_dt.month - m_start.month) + 1 - int(paid_now)
            if months_left <= 0:
                return tr(lang, "rec_status_paid_off"), "#10B981"
            left = money(round(float(bill.get("price", 0.0) or 0.0) * months_left, 2)) if money else ""
            if months_left == 1:
                return tr(lang, "rec_status_active_1_sum" if left else "rec_status_active_1", amount=left), "#10B981"
            return tr(lang, "rec_status_active_n_sum" if left else "rec_status_active_n", n=months_left, amount=left), "#10B981"
    return tr(lang, "rec_status_ongoing"), "#10B981"


def entry_day(entry: Dict[str, Any]) -> str:
    """The day an entry counts on in the spending calendar: a paid recurring bill sits on the day it was
    marked paid, anything else on its own date."""
    if entry.get("recurring_id") is not None and entry.get("paid"):
        paid_on = str(entry.get("paid_date", "") or "")
        if parse_iso_date(paid_on) is not None:
            return paid_on
    return str(entry.get("date", ""))


def billing_date_for_month(
    start_date_str: str,
    month_key: str,
    period_start: Optional[date] = None,
    period_end: Optional[date] = None,
    months: Optional[List[int]] = None,
) -> str:
    """Compute the billing date falling inside [period_start, period_end] for a recurring bill."""
    m_start, m_end = month_bounds(month_key, period_start, period_end)
    start_dt = parse_iso_date(start_date_str)
    day = start_dt.day if start_dt is not None else 1
    if months and start_dt is not None:
        due = _due_in_months(start_dt, months, m_start, m_end)
        if due is not None:
            return due.isoformat()

    # Check m_start's calendar month first
    last_s = calendar.monthrange(m_start.year, m_start.month)[1]
    cand_s = date(m_start.year, m_start.month, min(day, last_s))
    if m_start <= cand_s <= m_end:
        return cand_s.isoformat()

    # Check m_end's calendar month (covers cross-month payday periods like Dec 10 – Jan 9 for a bill due on the 5th)
    last_e = calendar.monthrange(m_end.year, m_end.month)[1]
    cand_e = date(m_end.year, m_end.month, min(day, last_e))
    if m_start <= cand_e <= m_end:
        return cand_e.isoformat()

    # Fallback: clamp inside period bounds
    if cand_s < m_start:
        return m_start.isoformat()
    return m_end.isoformat()


def format_cooldown_remaining(
    created_iso: str,
    cooldown_hours: int,
    now: Optional[datetime] = None,
    lang: str = "en",
) -> Tuple[int, str]:
    """Return (remaining_seconds, localized_status_string) matching budget_app.py."""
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
        days, rem_h = divmod(hours, 24)
        return rem_sec, tr(lang, "cooldown_wait_dh", d=days, h=rem_h)
    if hours > 0:
        return rem_sec, tr(lang, "cooldown_wait_hm", h=hours, m=minutes)
    return rem_sec, tr(lang, "cooldown_wait_m", m=max(1, minutes))


def _shift_ym(year: int, month: int, delta_months: int) -> Tuple[int, int]:
    total = year * 12 + (month - 1) + delta_months
    return total // 12, (total % 12) + 1


def months_to_target(
    current_balance: float,
    monthly_contrib: float,
    annual_rate_pct: float,
    target: float,
    max_months: int = 600,
) -> Optional[int]:
    """Return estimated number of months to reach `target` savings, or None if unreachable."""
    bal = max(0.0, float(current_balance or 0.0))
    tgt = float(target or 0.0)
    if tgt <= 0:
        return None
    if bal >= tgt:
        return 0
    m_add = max(0.0, float(monthly_contrib or 0.0))
    r = max(0.0, float(annual_rate_pct or 0.0)) / 100.0 / 12.0
    if m_add <= 0.0 and (r <= 0.0 or bal <= 0.0):
        return None
    for m in range(1, max_months + 1):
        bal = bal * (1.0 + r) + m_add
        if bal >= tgt - 1e-6:
            return m
    return None


def project_savings_growth(
    current_balance: float,
    monthly_contrib: float,
    extra_monthly: float,
    annual_rate_pct: float,
    years: int,
) -> Dict[str, Any]:
    """Compute month-by-month compound savings projections for 3 paces (0/mo, same pace, boosted pace)."""
    bal0 = max(0.0, float(current_balance or 0.0))
    m_same = max(0.0, float(monthly_contrib or 0.0))
    extra = max(0.0, float(extra_monthly or 0.0))
    m_boost = m_same + extra
    apy = max(0.0, min(50.0, float(annual_rate_pct or 0.0)))
    yrs = max(1, min(40, int(years or 5)))
    total_months = yrs * 12
    r = apy / 100.0 / 12.0

    months_x = list(range(total_months + 1))
    no_contrib = [round(bal0, 2)]
    same_pace = [round(bal0, 2)]
    boosted_pace = [round(bal0, 2)]

    b_no = bal0
    b_same = bal0
    b_boost = bal0
    for _ in range(total_months):
        b_no = b_no * (1.0 + r)
        b_same = b_same * (1.0 + r) + m_same
        b_boost = b_boost * (1.0 + r) + m_boost
        no_contrib.append(round(b_no, 2))
        same_pace.append(round(b_same, 2))
        boosted_pace.append(round(b_boost, 2))

    same_principal = round(bal0 + m_same * total_months, 2)
    boost_principal = round(bal0 + m_boost * total_months, 2)
    same_end = same_pace[-1]
    boost_end = boosted_pace[-1]
    same_interest = round(max(0.0, same_end - same_principal), 2)
    boost_interest = round(max(0.0, boost_end - boost_principal), 2)
    extra_gain = round(max(0.0, boost_end - same_end), 2)

    return {
        "years": yrs,
        "apy": apy,
        "monthly_same": round(m_same, 2),
        "extra_monthly": round(extra, 2),
        "monthly_boost": round(m_boost, 2),
        "months": months_x,
        "no_contrib": no_contrib,
        "same_pace": same_pace,
        "boosted_pace": boosted_pace,
        "same_end": same_end,
        "boost_end": boost_end,
        "no_contrib_end": no_contrib[-1],
        "same_principal": same_principal,
        "boost_principal": boost_principal,
        "same_interest": same_interest,
        "boost_interest": boost_interest,
        "extra_gain": extra_gain,
    }


def compute_savings_stats(
    savings_entries: List[Dict[str, Any]],
    monthly_essential_cost: float = 0.0,
    savings_goal: float = 0.0,
    annual_rate_pct: float = 4.0,
    ref_date: Optional[date] = None,
) -> Dict[str, Any]:
    """Aggregate standalone savings balance, monthly contribution series, streak, runway, and goal ETA."""
    today = ref_date if ref_date is not None else date.today()
    cur_ym = f"{today.year:04d}-{today.month:02d}"

    total_dep = 0.0
    total_wd = 0.0
    pace_dep = 0.0
    pace_count = 0
    dep_count = 0
    wd_count = 0
    month_dep: Dict[str, float] = {}
    month_wd: Dict[str, float] = {}
    earliest_ym: Optional[str] = None
    pace_earliest_ym: Optional[str] = None

    for item in savings_entries or []:
        try:
            amt = max(0.0, float(item.get("amount", 0.0) or 0.0))
        except (TypeError, ValueError):
            continue
        etype = "withdraw" if str(item.get("type", "deposit")).lower() == "withdraw" else "deposit"
        is_init = bool(item.get("is_initial", False))
        d_str = str(item.get("date", "") or "")
        ym = d_str[:7] if len(d_str) >= 7 and d_str[4] == "-" else cur_ym
        if earliest_ym is None or ym < earliest_ym:
            earliest_ym = ym
        if etype == "withdraw":
            total_wd += amt
            wd_count += 1
            pace_count += 1
            if pace_earliest_ym is None or ym < pace_earliest_ym:
                pace_earliest_ym = ym
            month_wd[ym] = month_wd.get(ym, 0.0) + amt
        else:
            total_dep += amt
            dep_count += 1
            month_dep[ym] = month_dep.get(ym, 0.0) + amt
            if not is_init:
                pace_dep += amt
                pace_count += 1
                if pace_earliest_ym is None or ym < pace_earliest_ym:
                    pace_earliest_ym = ym

    total_balance = round(total_dep - total_wd, 2)
    this_dep = round(month_dep.get(cur_ym, 0.0), 2)
    this_wd = round(month_wd.get(cur_ym, 0.0), 2)
    this_net = round(this_dep - this_wd, 2)

    # Build contiguous trailing monthly series (6 to 12 months ending at cur_ym)
    all_yms = sorted(set(month_dep.keys()) | set(month_wd.keys()) | {cur_ym})
    span_months = 6
    if earliest_ym:
        try:
            ey, em = int(earliest_ym[:4]), int(earliest_ym[5:7])
            diff = (today.year - ey) * 12 + (today.month - em) + 1
            span_months = max(6, min(12, diff))
        except (ValueError, IndexError):
            span_months = 6

    monthly_series: List[Tuple[str, float, float, float]] = []
    for offset in range(-(span_months - 1), 1):
        yy, mm = _shift_ym(today.year, today.month, offset)
        ym = f"{yy:04d}-{mm:02d}"
        d_v = round(month_dep.get(ym, 0.0), 2)
        w_v = round(month_wd.get(ym, 0.0), 2)
        monthly_series.append((ym, round(d_v - w_v, 2), d_v, w_v))

    # Active-span monthly average (excluding one-time onboarding starting balance)
    active_months = 0
    if pace_earliest_ym and pace_count > 0:
        try:
            ey, em = int(pace_earliest_ym[:4]), int(pace_earliest_ym[5:7])
            active_months = max(1, (today.year - ey) * 12 + (today.month - em) + 1)
        except (ValueError, IndexError):
            active_months = max(1, len(set(month_dep.keys()) | set(month_wd.keys())))
    raw_avg_monthly = round((pace_dep - total_wd) / active_months, 2) if active_months > 0 else 0.0
    avg_monthly = max(0.0, raw_avg_monthly)

    # Best month (net positive)
    best_month: Optional[Tuple[str, float]] = None
    for ym in all_yms:
        net = round(month_dep.get(ym, 0.0) - month_wd.get(ym, 0.0), 2)
        if net > 0 and (best_month is None or net > best_month[1]):
            best_month = (ym, net)

    # Consecutive positive-saving-month streak (counting back from cur_ym, or previous month if cur_ym has no activity yet)
    streak = 0
    start_offset = 0 if (month_dep.get(cur_ym, 0.0) - month_wd.get(cur_ym, 0.0)) > 0 else -1
    for step in range(0, 60):
        yy, mm = _shift_ym(today.year, today.month, start_offset - step)
        ym = f"{yy:04d}-{mm:02d}"
        if (month_dep.get(ym, 0.0) - month_wd.get(ym, 0.0)) > 0:
            streak += 1
        else:
            break

    ess_cost = max(0.0, float(monthly_essential_cost or 0.0))
    runway_months = round(max(0.0, total_balance) / ess_cost, 1) if ess_cost > 0 else None

    goal = max(0.0, float(savings_goal or 0.0))
    goal_pct = min(100.0, max(0.0, (total_balance / goal) * 100.0)) if goal > 0 else 0.0
    goal_eta_months = (
        months_to_target(total_balance, avg_monthly, annual_rate_pct, goal) if goal > 0 else None
    )

    return {
        "total_balance": total_balance,
        "total_deposited": round(total_dep, 2),
        "total_withdrawn": round(total_wd, 2),
        "deposit_count": dep_count,
        "withdraw_count": wd_count,
        "this_month_net": this_net,
        "this_month_deposits": this_dep,
        "this_month_withdrawals": this_wd,
        "monthly_series": monthly_series,
        "avg_monthly": avg_monthly,
        "raw_avg_monthly": raw_avg_monthly,
        "active_months": active_months,
        "best_month": best_month,
        "streak_months": streak,
        "runway_months": runway_months,
        "essential_cost": round(ess_cost, 2),
        "goal": round(goal, 2),
        "goal_pct": round(goal_pct, 1),
        "goal_eta_months": goal_eta_months,
    }


def _extract_period_ym(period_key: str, data: Optional[Dict[str, Any]] = None) -> Optional[Tuple[int, int]]:
    """Determine (year, month) for a period record using period_start or its key."""
    if isinstance(data, dict):
        ps = parse_iso_date(str(data.get("period_start", "") or ""))
        if ps is not None:
            return ps.year, ps.month
    k = str(period_key or "")
    if len(k) >= 7 and k[4] == "-":
        try:
            yy, mm = int(k[:4]), int(k[5:7])
            if 1 <= mm <= 12:
                return yy, mm
        except ValueError:
            pass
    return None


def sum_extra_incomes(items: Optional[List[Dict[str, Any]]]) -> float:
    """Return total positive amount across a period's separately stored extra_incomes list."""
    if not isinstance(items, list):
        return 0.0
    total = 0.0
    for it in items:
        if not isinstance(it, dict):
            continue
        try:
            amt = float(it.get("amount", 0.0) or 0.0)
        except (TypeError, ValueError):
            continue
        if amt > 0:
            total += amt
    return round(total, 2)



def compute_balance_curve(
    period_start: date,
    period_end: date,
    opening: float,
    entries: List[Dict[str, Any]],
    extra_incomes: Optional[List[Dict[str, Any]]] = None,
    today: Optional[date] = None,
) -> Dict[str, Any]:
    """Money left at the end of every day of a budget period.

    Starts at `opening` (salary + carryover), adds extra incomes and subtracts expenses on their dates.
    Future-dated entries (scheduled bills, upcoming dues) are included, so the line shows what is planned.
    Dates outside the period are clamped to its first/last day, which makes the final value equal to
    effective income minus everything spent (the same number the KPI cards show).
    Returns balances/dates per day, `today_index` (or None), `solid_until` (segments before it are "actual"),
    and the lowest balance with its date.
    """
    days = max(1, (period_end - period_start).days + 1)
    delta = [0.0] * days

    def _slot(raw: Any) -> int:
        d = parse_iso_date(str(raw or ""))
        if d is None:
            return 0
        return min(days - 1, max(0, (d - period_start).days))

    for e in entries or []:
        try:
            delta[_slot(e.get("date"))] -= float(e.get("price", 0.0) or 0.0)
        except (TypeError, ValueError):
            continue
    for inc in extra_incomes or []:
        try:
            amt = float(inc.get("amount", 0.0) or 0.0)
        except (TypeError, ValueError):
            continue
        if amt > 0:
            delta[_slot(inc.get("date"))] += amt

    balances: List[float] = []
    dates: List[str] = []
    running = float(opening)
    for i in range(days):
        running += delta[i]
        balances.append(round(running, 2))
        dates.append((period_start + timedelta(days=i)).isoformat())

    ref = today or date.today()
    if period_start <= ref <= period_end:
        today_index: Optional[int] = (ref - period_start).days
        solid_until = today_index
    else:
        today_index = None
        solid_until = days - 1 if ref > period_end else 0
    low_i = min(range(days), key=lambda k: balances[k])
    return {
        "balances": balances,
        "dates": dates,
        "opening": round(float(opening), 2),
        "end": balances[-1],
        "today_index": today_index,
        "solid_until": solid_until,
        "low": balances[low_i],
        "low_date": dates[low_i],
    }

def savings_set_aside(savings_entries: List[Dict[str, Any]], period_key: str) -> float:
    """Money this period's balance moved into savings (negative when more came back out).

    Only entries flagged `from_balance` count, so the starting savings and history recorded
    before this rule leave balances as they were.
    """
    total = 0.0
    for item in savings_entries or []:
        if item.get("from_balance") and item.get("period_key") == period_key:
            amount = float(item.get("amount", 0.0) or 0.0)
            total += -amount if item.get("type") == "withdraw" else amount
    return round(total, 2)


def period_carryover(data: Dict[str, Any]) -> float:
    try:
        return round(max(0.0, float(data.get("carryover", 0.0) or 0.0)), 2)
    except (TypeError, ValueError):
        return 0.0


def period_base_salary(data: Dict[str, Any], fallback: float = 0.0) -> float:
    try:
        salary = float(data.get("salary", fallback) or 0.0)
    except (TypeError, ValueError):
        salary = float(fallback or 0.0)
    carryover = period_carryover(data)
    try:
        base_salary = float(data.get("base_salary"))
    except (TypeError, ValueError):
        base_salary = None

    if data.get("salary_excludes_carryover"):
        pass
    elif base_salary is not None:
        if carryover > 0 and abs(salary - base_salary - carryover) < 0.01:
            salary = base_salary
    elif carryover > 0:
        salary = max(0.0, salary - carryover)
    return round(max(0.0, salary), 2)


_YEAR_PERIOD_FILE_CACHE: Dict[str, Tuple[int, int, Dict[str, Any]]] = {}
_YEAR_PERIOD_CACHE_MAX = 256


def _load_period_file_cached(fpath: str) -> Optional[Dict[str, Any]]:
    """Read & cache a monthly JSON dict keyed by (mtime_ns, size) to eliminate repeated disk I/O."""
    try:
        st = os.stat(fpath)
    except OSError:
        _YEAR_PERIOD_FILE_CACHE.pop(fpath, None)
        return None
    cached = _YEAR_PERIOD_FILE_CACHE.get(fpath)
    if cached is not None and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
        return cached[2]
    try:
        with open(fpath, "r", encoding="utf-8") as f:
            loaded = parse_document(f.read())
    except (OSError, ValueError, TypeError):
        return None
    if len(_YEAR_PERIOD_FILE_CACHE) >= _YEAR_PERIOD_CACHE_MAX:
        _YEAR_PERIOD_FILE_CACHE.clear()
    _YEAR_PERIOD_FILE_CACHE[fpath] = (st.st_mtime_ns, st.st_size, loaded)
    return loaded


def compute_year_analytics(
    monthly_dir: str,
    target_year: int,
    active_month_key: Optional[str] = None,
    active_override: Optional[Dict[str, Any]] = None,
    savings_entries: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Aggregate 12-month financial analytics for `target_year` across all stored period files.

    Carryover is stored separately from base salary and is excluded from annual income.
    Extra / side income entries stored separately in `extra_incomes` are added to fresh
    period income.
    """
    yr = int(target_year)
    available_years = {yr}
    period_files: Dict[str, str] = {}

    if monthly_dir and os.path.isdir(monthly_dir):
        try:
            for fname in os.listdir(monthly_dir):
                m = MONTH_FILE_RE.match(fname)
                if m:
                    period_files[m.group(1)] = os.path.join(monthly_dir, fname)
        except OSError:
            pass

    if active_month_key:
        period_files.setdefault(active_month_key, os.path.join(monthly_dir, f"budget_{active_month_key}.json"))

    monthly: List[Dict[str, Any]] = [
        {
            "month": m_num,
            "income": 0.0,
            "spent": 0.0,
            "net": 0.0,
            "essential": 0.0,
            "wants": 0.0,
            "bills": 0.0,
            "everyday_essential": 0.0,
            "everyday_want": 0.0,
            "resisted": 0.0,
            "vault_net": 0.0,
            "entry_count": 0,
            "has_data": False,
        }
        for m_num in range(1, 13)
    ]

    category_totals: Dict[str, float] = {}
    want_by_category: Dict[str, float] = {}

    for pkey, fpath in period_files.items():
        data: Optional[Dict[str, Any]] = None
        if active_month_key and pkey == active_month_key and active_override is not None:
            data = active_override
        else:
            data = _load_period_file_cached(fpath)

        ym = _extract_period_ym(pkey, data)
        if ym is None:
            continue
        py, pm = ym
        available_years.add(py)
        if py != yr or data is None:
            continue

        bucket = monthly[pm - 1]
        extra_inc_list = data.get("extra_incomes", [])
        extra_inc_total = sum_extra_incomes(extra_inc_list)
        fresh_income = period_base_salary(data) + extra_inc_total
        bucket["income"] += fresh_income

        entries = data.get("entries", [])
        if not isinstance(entries, list):
            entries = []
        resisted_list = data.get("resisted", [])
        if not isinstance(resisted_list, list):
            resisted_list = []

        if fresh_income > 0 or entries or resisted_list or (isinstance(extra_inc_list, list) and extra_inc_list):
            bucket["has_data"] = True

        for item in entries:
            if not isinstance(item, dict):
                continue
            try:
                price = float(item.get("price", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            cat = str(item.get("category", "Other") or "Other")
            nec = str(item.get("necessity", "Essential") or "Essential")
            etype = str(item.get("type", "Everyday Expense") or "Everyday Expense")

            bucket["spent"] += price
            bucket["entry_count"] += 1
            if price > 0:
                category_totals[cat] = category_totals.get(cat, 0.0) + price

            if nec == "Unnecessary":
                bucket["wants"] += price
                if price > 0:
                    want_by_category[cat] = want_by_category.get(cat, 0.0) + price
                if etype == "Everyday Expense":
                    bucket["everyday_want"] += price
            else:
                bucket["essential"] += price
                if etype == "Everyday Expense":
                    bucket["everyday_essential"] += price

            if etype == "Monthly Bill":
                bucket["bills"] += price

        for r_item in resisted_list:
            if not isinstance(r_item, dict):
                continue
            try:
                bucket["resisted"] += max(0.0, float(r_item.get("price", 0.0) or 0.0))
            except (TypeError, ValueError):
                continue

    # Standalone Savings Vault activity in target_year
    vault_dep = 0.0
    vault_wd = 0.0
    for s_item in savings_entries or []:
        if not isinstance(s_item, dict):
            continue
        dt_s = parse_iso_date(str(s_item.get("date", "") or ""))
        if dt_s is None:
            continue
        available_years.add(dt_s.year)
        if dt_s.year != yr:
            continue
        try:
            amt = max(0.0, float(s_item.get("amount", 0.0) or 0.0))
        except (TypeError, ValueError):
            continue
        if str(s_item.get("type", "deposit")).lower() == "withdraw":
            vault_wd += amt
            monthly[dt_s.month - 1]["vault_net"] -= amt
        else:
            vault_dep += amt
            monthly[dt_s.month - 1]["vault_net"] += amt

    # Finalize monthly net & yearly totals
    total_income = 0.0
    total_spent = 0.0
    total_essential = 0.0
    total_wants = 0.0
    total_bills = 0.0
    total_everyday_essential = 0.0
    total_everyday_want = 0.0
    total_resisted = 0.0
    total_entries = 0
    tracked_months = 0
    spending_months = 0
    income_months = 0
    peak_month: Optional[Tuple[int, float]] = None
    lowest_month: Optional[Tuple[int, float]] = None

    for b in monthly:
        for k in (
            "income", "spent", "essential", "wants",
            "bills", "everyday_essential", "everyday_want", "resisted", "vault_net",
        ):
            b[k] = round(b[k], 2)
        b["net"] = round(b["income"] - b["spent"], 2)

        total_income += b["income"]
        total_spent += b["spent"]
        total_essential += b["essential"]
        total_wants += b["wants"]
        total_bills += b["bills"]
        total_everyday_essential += b["everyday_essential"]
        total_everyday_want += b["everyday_want"]
        total_resisted += b["resisted"]
        total_entries += b["entry_count"]

        if b["has_data"]:
            tracked_months += 1
        if b["income"] > 0:
            income_months += 1
        if b["spent"] > 0:
            spending_months += 1
            if peak_month is None or b["spent"] > peak_month[1]:
                peak_month = (b["month"], b["spent"])
            if lowest_month is None or b["spent"] < lowest_month[1]:
                lowest_month = (b["month"], b["spent"])

    total_income = round(total_income, 2)
    total_spent = round(total_spent, 2)
    total_net = round(total_income - total_spent, 2)
    savings_rate_pct = round((total_net / total_income) * 100.0, 1) if total_income > 0 else None

    spend_denom = spending_months if spending_months > 0 else tracked_months
    avg_monthly_spent = round(total_spent / spend_denom, 2) if spend_denom > 0 else 0.0
    avg_monthly_income = round(total_income / income_months, 2) if income_months > 0 else 0.0
    annualized_spent_pace = round(avg_monthly_spent * 12.0, 2)

    category_totals = {k: round(v, 2) for k, v in category_totals.items()}
    want_by_category = {k: round(v, 2) for k, v in want_by_category.items()}

    return {
        "year": yr,
        "available_years": sorted(available_years),
        "monthly": monthly,
        "tracked_months": tracked_months,
        "spending_months": spending_months,
        "income_months": income_months,
        "total_income": total_income,
        "total_spent": total_spent,
        "total_net": total_net,
        "savings_rate_pct": savings_rate_pct,
        "total_essential": round(total_essential, 2),
        "total_wants": round(total_wants, 2),
        "total_bills": round(total_bills, 2),
        "total_everyday_essential": round(total_everyday_essential, 2),
        "total_everyday_want": round(total_everyday_want, 2),
        "total_resisted": round(total_resisted, 2),
        "total_entries": total_entries,
        "avg_monthly_spent": avg_monthly_spent,
        "avg_monthly_income": avg_monthly_income,
        "annualized_spent_pace": annualized_spent_pace,
        "category_totals": category_totals,
        "want_by_category": want_by_category,
        "peak_month": peak_month,
        "lowest_month": lowest_month,
        "vault_deposits": round(vault_dep, 2),
        "vault_withdrawals": round(vault_wd, 2),
        "vault_net": round(vault_dep - vault_wd, 2),
    }


# ---------------------------------------------------------------------------
# BudgetDataManager
# ---------------------------------------------------------------------------

BACKUP_FORMAT = "budget-tracker-backup"


def _money(value: Any) -> float:
    return round(parse_amount(value), 2)


def _csv_text(value: Any) -> str:
    """Stop spreadsheet apps from running user text as a formula."""
    text = str(value if value is not None else "")
    if text.startswith(("\t", "\r", "\n")) or text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def _transaction(rollover: str = ""):
    """Run a mutation as one locked, all-or-nothing write.

    rollover="continue": move to the new pay period first if payday has passed.
    rollover="abort": same, but refuse the action because its record ids belong to the old period.
    """

    def wrap(fn):
        @functools.wraps(fn)
        def run(self, *args, **kwargs):
            if self.store.staged is not None:  # nested inside another mutation
                return fn(self, *args, **kwargs)
            try:
                if rollover and self._rollover_due():
                    self.rollover_notice = self.check_month_rollover()
                    if rollover == "abort":
                        raise BudgetError("period_rolled")
                with self.store.lock():
                    self.store.recover()
                    if self.damaged:
                        raise BudgetError("damaged")
                    watched = (self.config_path, self.get_month_file_path(self.current_month))
                    if self.past_unlocked and self.viewed_file_path:
                        watched += (self.viewed_file_path,)
                    if any(self.store.changed_on_disk(p) for p in watched):
                        raise BudgetError("stale")
                    before = copy.deepcopy(
                        {k: v for k, v in self.__dict__.items() if k not in ("store", "error_listener")}
                    )
                    self.store.begin()
                    try:
                        result = fn(self, *args, **kwargs)
                        self._commit()
                    except BaseException:
                        self.store.abort()
                        self.__dict__.update(before)
                        raise
                    return result
            except DamagedFile as err:
                self.damaged = [err.path]
                raise self._report(BudgetError("damaged"))
            except BudgetError as err:
                if err.code == "stale":
                    self.reload()  # outside the lock: reloading takes it again
                raise self._report(err)

        return run

    return wrap

class BudgetDataManager:
    def __init__(self, base_dir: Optional[str] = None, is_mobile: bool = False):
        self.base_dir = base_dir if base_dir is not None else resolve_storage_dir(is_mobile=is_mobile)
        self.monthly_dir = os.path.join(self.base_dir, MONTHLY_DIR)
        self.backup_dir = os.path.join(self.base_dir, BACKUP_DIR)
        os.makedirs(self.monthly_dir, exist_ok=True)
        os.makedirs(self.backup_dir, exist_ok=True)
        self._months_list_cache: Optional[Tuple[int, str, List[str]]] = None
        self._backup_stems_ready: set = set()
        self.store = Store(self.base_dir)
        self.error_listener = None
        self.damaged: List[str] = []  # blocks all saving
        self.unreadable: List[str] = []  # damaged past periods: only that period is unavailable
        self.backup_failed: bool = False

        # Global Config State
        self.default_salary: float = 0.0
        self.default_want_limit: float = 0.0
        self.default_work_hours: float = WORK_HOURS_PER_MONTH
        self.work_hours_mode: str = "auto"
        self.salary_day: int = DEFAULT_SALARY_DAY
        self.active_period_start: str = ""
        self.active_period_end: str = ""
        self.planned_next_payday: str = ""
        self.currency: str = "€"
        self.language: str = "en"
        self.color_theme: str = DEFAULT_COLOR_THEME
        self.theme_mode: str = "System"
        self.ui_scale: float = UI_SCALE_DEFAULT
        self.fx_url: str = ""  # where exchange rates come from; empty = the default address
        self.mindful_check: bool = True
        self.recurring_bills_collapsed: bool = False
        self.extra_income_collapsed: bool = False
        self.dues_collapsed: bool = False  # Transactions: the upcoming-dues section
        self.todo_strip_collapsed: bool = False  # To-Do: the folder tiles
        self.recurring_groups: List[str] = []
        self.collapsed_recurring_groups: List[str] = []
        self.todo_folders: List[str] = []
        self.collapsed_todo_folders: List[str] = []
        self.hidden_panels: List[str] = []
        self.tx_side_view: str = "calendar"
        self.hold_planned: bool = False
        self.spend_mode: str = "daily"  # the big spendable figure: "daily" or "weekly"
        self.reminders_on: bool = False
        self.reminder_time: str = DEFAULT_REMINDER_TIME
        self.category_limits: Dict[str, float] = {}
        self.folder_colors: Dict[str, str] = {}  # "rec:<name>" / "todo:<name>" -> "#RRGGBB"
        self.folder_emojis: Dict[str, str] = {}  # "todo:<name>" -> emoji shown in place of the folder icon
        self.presets: List[Dict[str, Any]] = []
        self.wishlist: List[Dict[str, Any]] = []
        self.projects: List[Dict[str, Any]] = []
        self.settled_debts: List[str] = []  # shared-project debts already entered in this budget
        self.recurring_bills: List[Dict[str, Any]] = []
        self.todo_tasks: List[Dict[str, Any]] = []
        self.savings_entries: List[Dict[str, Any]] = []
        self.purchases: List[Dict[str, Any]] = []
        self.savings_goal: float = 0.0
        self.savings_apy: float = 4.0
        self.savings_proj_years: int = 5
        self.savings_proj_extra: float = 100.0
        self.sidebar_card_order: List[str] = list(DEFAULT_SIDEBAR_CARD_ORDER)
        self.sidebar_card_heights: Dict[str, int] = {}
        self.last_active_month: str = date.today().strftime("%Y-%m")
        self.onboarding_completed: bool = True
        self._extra_config_keys: Dict[str, Any] = {}

        # Current Active / Displayed Period State
        p_s, p_e, p_next = period_bounds_for_date(date.today(), DEFAULT_SALARY_DAY)
        self.current_month: str = period_key_for_start(p_s, DEFAULT_SALARY_DAY)
        self.active_display_month: str = self.current_month
        self.period_start: date = p_s
        self.period_end: date = p_e
        self.display_planned_next_payday: date = p_next
        self._period_bounds_cache: Dict[str, Tuple[date, date]] = {}
        self.view_mode: bool = False
        self.past_unlocked: bool = False  # purchases of an old period may be changed (memory only, never saved)
        self._past_touched: float = 0.0
        self._past_snapshot: Optional[Dict[str, Any]] = None  # the old period as it was when editing began
        self.last_discarded = False  # the last lock threw away unsaved changes
        self.viewed_file_path: Optional[str] = None
        self.salary: float = 0.0
        self.carryover: float = 0.0
        self.is_initial_period: bool = False
        self.work_hours_per_month: float = WORK_HOURS_PER_MONTH
        self.want_limit: float = 0.0
        self.entries: List[Dict[str, Any]] = []
        self.extra_incomes: List[Dict[str, Any]] = []
        self.resisted: List[Dict[str, Any]] = []
        self.dismissed_recurring_ids: List[int] = []
        self.rollover_notice: Optional[Tuple[str, str]] = None

        self._load_all()

    def _load_all(self) -> None:
        with self.store.lock():
            self.store.recover()
            self.damaged = []
            self.store.begin()
            try:
                self._init_storage_and_load()
            except DamagedFile as err:
                self.damaged.append(err.path)
            except BaseException:
                self.store.abort()
                raise
            if self.damaged:
                self.store.abort()  # never write on top of a file we could not read
            else:
                self._commit()

    def reload(self) -> None:
        """Drop in-memory state and read everything from disk again."""
        listener = self.error_listener
        self.__init__(self.base_dir)
        self.error_listener = listener

    def _report(self, err: BudgetError) -> BudgetError:
        if err.args[0] == err.code:
            err.args = (tr(self.language, "err_" + err.code),)
        if self.error_listener is not None and not getattr(err, "reported", False):
            err.reported = True
            self.error_listener(err)
        return err

    @property
    def config_path(self) -> str:
        return os.path.join(self.base_dir, CONFIG_FILE)

    @property
    def legacy_path(self) -> str:
        return os.path.join(self.base_dir, LEGACY_DATA_FILE)

    def get_month_file_path(self, month_key: str) -> str:
        return os.path.join(self.monthly_dir, f"budget_{month_key}.json")

    def get_period_bounds(self, period_key: Optional[str] = None) -> Tuple[date, date]:
        """Return inclusive (start_date, end_date) for any saved or active period key."""
        key = period_key or self.active_display_month
        if key == self.active_display_month:
            return self.period_start, self.period_end
        if key == self.current_month:
            s = parse_iso_date(self.active_period_start)
            e = parse_iso_date(self.active_period_end)
            if s is not None and e is not None:
                return s, e
        if key in self._period_bounds_cache:
            return self._period_bounds_cache[key]
        path = self.get_month_file_path(key)
        try:
            data = self.store.read(path)
        except DamagedFile:
            data = None
        if data is not None:
            s = parse_iso_date(str(data.get("period_start", "")))
            e = parse_iso_date(str(data.get("period_end", "")))
            if s is not None and e is not None:
                self._period_bounds_cache[key] = (s, e)
                return s, e
        bounds = month_bounds(key)
        self._period_bounds_cache[key] = bounds
        return bounds

    def format_period(self, period_key: Optional[str] = None, compact: bool = False) -> str:
        """Return localized human-readable label for a period (e.g. '2026-12' or 'Dec 10 – Jan 9')."""
        s, e = self.get_period_bounds(period_key)
        return format_period_label(s, e, lang=self.language, compact=compact)

    def get_workday_month(self) -> str:
        """Return the YYYY-MM month used for automatic work-hours calculation of the displayed period."""
        return workday_month_for_period(
            self.active_display_month,
            period_start=self.period_start,
            period_end=self.period_end,
            planned_next_payday=self.display_planned_next_payday,
        )

    def list_available_months(self) -> List[str]:
        """List all available period keys in chronological ascending order."""
        try:
            dir_mtime = os.stat(self.monthly_dir).st_mtime_ns
        except OSError:
            dir_mtime = -1
        cached = self._months_list_cache
        if cached is not None and cached[0] == dir_mtime and cached[1] == self.current_month:
            return list(cached[2])

        months = set()
        if dir_mtime != -1:
            try:
                for fname in os.listdir(self.monthly_dir):
                    m = MONTH_FILE_RE.match(fname)
                    if m:
                        months.add(m.group(1))
            except OSError:
                pass
        months.add(self.current_month)
        result = sorted(list(months), key=lambda k: (self.get_period_bounds(k)[0], k))
        self._months_list_cache = (dir_mtime, self.current_month, result)
        return list(result)

    # --- Atomic JSON & Rolling Backups (matching budget_app.py) ---

    def _next_backup_path(self, stem: str) -> str:
        os.makedirs(self.backup_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        candidate = os.path.join(self.backup_dir, f"{stem}_{stamp}.json")
        idx = 1
        while os.path.exists(candidate):
            candidate = os.path.join(self.backup_dir, f"{stem}_{stamp}_{idx:02d}.json")
            idx += 1
        return candidate

    def _prune_backups(self, stem: str):
        if not os.path.isdir(self.backup_dir):
            return
        prefix = f"{stem}_"
        try:
            matching = sorted(
                f for f in os.listdir(self.backup_dir)
                if f.startswith(prefix) and f.endswith(".json")
            )
        except OSError:
            return
        excess = len(matching) - MAX_ROLLING_BACKUPS
        for old_name in matching[:max(0, excess)]:
            try:
                os.remove(os.path.join(self.backup_dir, old_name))
            except OSError:
                pass

    def _write_json(self, path: str, payload: Dict[str, Any], create_backup: bool = True):
        serialized = json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False)
        if self.store.staged is not None:
            self.store.staged[path] = serialized
            return
        self.store.begin()
        self.store.staged[path] = serialized
        self._commit()

    def _commit(self) -> None:
        staged = dict(self.store.staged or {})
        for path in staged:  # keep one copy of what was there before the first change
            self._backup_original(path)
        self.store.commit()
        self._months_list_cache = None
        for path, text in staged.items():
            if text is None:
                continue
            stem = os.path.splitext(os.path.basename(path))[0]
            try:
                write_atomic(self._next_backup_path(stem), text)
                self._backup_stems_ready.add(stem)
                self._prune_backups(stem)
            except OSError:
                self.backup_failed = True

    def _backup_original(self, path: str) -> None:
        stem = os.path.splitext(os.path.basename(path))[0]
        if stem in self._backup_stems_ready or not os.path.exists(path):
            return
        try:
            prefix = f"{stem}_"
            has_existing = os.path.isdir(self.backup_dir) and any(
                f.startswith(prefix) and f.endswith(".json") for f in os.listdir(self.backup_dir)
            )
            if not has_existing and os.path.getsize(path) > 0:
                shutil.copy2(path, self._next_backup_path(stem))
            self._backup_stems_ready.add(stem)
        except OSError:
            self.backup_failed = True

    # --- Recovery of damaged files, full backup & restore ---

    def restore_damaged(self) -> Tuple[List[str], List[str]]:
        """Replace damaged files with their newest valid snapshot. Originals are kept aside."""
        restored: List[str] = []
        failed: List[str] = []
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        for path in self.damaged + self.unreadable:
            name = os.path.basename(path)
            stem = os.path.splitext(name)[0]
            pattern = re.compile(re.escape(stem) + r"_\d{8}_\d{6}_\d+(_\d+)?\.json$")
            snapshots = sorted((f for f in os.listdir(self.backup_dir) if pattern.match(f)), reverse=True)
            for snapshot in snapshots:
                try:
                    with open(os.path.join(self.backup_dir, snapshot), "r", encoding="utf-8") as f:
                        text = f.read()
                    parse_document(text)
                except (OSError, ValueError, TypeError):
                    continue
                with self.store.lock():
                    if os.path.exists(path):
                        shutil.copy2(path, f"{path}.corrupt-{stamp}")
                    write_atomic(path, text)
                restored.append(name)
                break
            else:
                failed.append(name)
        if restored:
            self.reload()
        return restored, failed

    def export_backup(self, include_food: bool = False) -> bytes:
        """Everything the app stores (settings, savings, tasks and every period) as one document."""
        if self.damaged:
            raise self._report(BudgetError("damaged"))
        periods: Dict[str, Any] = {}
        try:
            with self.store.lock():
                self.store.recover()
                config = self.store.read(self.config_path)
                for fname in sorted(os.listdir(self.monthly_dir)):
                    match = MONTH_FILE_RE.match(fname)
                    if match:
                        periods[match.group(1)] = self.store.read(os.path.join(self.monthly_dir, fname))
        except DamagedFile as err:
            raise self._report(BudgetError("backup_damaged", tr(self.language, "err_backup_damaged", name=str(err))))
        if config is None:
            raise self._report(BudgetError("backup_invalid"))
        payload = {"format": BACKUP_FORMAT, "version": 1, "config": config, "periods": periods}
        if include_food:  # sync, backups and the daily copy all ask for it
            food_path = os.path.join(self.base_dir, nutrition_data.FILE)
            try:
                payload["food"] = nutrition_data.read_file(food_path)
            except FileNotFoundError:
                pass  # no food data here: a backup or sync without it leaves the food data elsewhere alone
            except (OSError, ValueError):
                # never hand on an empty stand-in: sync would take it as everything deleted
                raise self._report(BudgetError("backup_damaged", tr(self.language, "err_backup_damaged", name=nutrition_data.FILE)))
        return json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")

    def _auto_backup_dir(self) -> str:
        return os.path.join(self.backup_dir, "auto")

    def auto_backup(self, today: Optional[date] = None) -> bool:
        """Once a day, keep a full backup of everything; the newest AUTO_BACKUPS_KEPT stay."""
        path = os.path.join(self._auto_backup_dir(), f"auto_{(today or date.today()).isoformat()}.json")
        if self.damaged or os.path.exists(path) or not os.path.exists(self.config_path):
            return False
        try:
            payload = self.export_backup(include_food=True)
            os.makedirs(self._auto_backup_dir(), exist_ok=True)
            write_atomic(path, payload.decode("utf-8"))
            for _day, old in self.list_auto_backups()[AUTO_BACKUPS_KEPT:]:
                os.remove(old)
        except (BudgetError, OSError):
            self.backup_failed = True
            return False
        return True

    def list_auto_backups(self) -> List[Tuple[str, str]]:
        """(date, path) of the automatic backups, newest first."""
        try:
            names = os.listdir(self._auto_backup_dir())
        except OSError:
            return []
        found = [(m.group(1), n) for n in names if (m := re.fullmatch(r"auto_(\d{4}-\d{2}-\d{2})\.json", n))]
        return [(day, os.path.join(self._auto_backup_dir(), name)) for day, name in sorted(found, reverse=True)]

    def restore_backup(self, raw: bytes, keep_copy: bool = True) -> None:
        """Replace all data with a backup. Nothing changes unless the whole backup is valid."""
        try:
            payload = parse_document(raw.decode("utf-8-sig"))
            config, periods = payload.get("config"), payload.get("periods")
            if payload.get("format") != BACKUP_FORMAT or payload.get("version") != 1:
                raise ValueError("not a budget backup")
            if not isinstance(config, dict) or not isinstance(periods, dict):
                raise ValueError("incomplete backup")
            for key, data in periods.items():
                if not MONTH_FILE_RE.match(f"budget_{key}.json") or not isinstance(data, dict):
                    raise ValueError("bad period")
                if not isinstance(data.get("entries", []), list):
                    raise ValueError("bad period")
                month_bounds(key)
            # Load it into a throw-away folder first: whatever the app cannot read is rejected here.
            with tempfile.TemporaryDirectory() as probe_dir:
                self._write_documents(probe_dir, config, periods)
                probe = BudgetDataManager(base_dir=probe_dir)
                for key in periods:
                    probe.load_month(key)
                    probe.compute_summary()
                if probe.damaged:
                    raise ValueError("unreadable data")
        except Exception as err:
            raise self._report(BudgetError("backup_invalid")) from err

        with self.store.lock():
            self.store.recover()
            if keep_copy:  # keep what is being replaced, even if it is damaged
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
                safety = os.path.join(self.backup_dir, "before_restore_" + stamp)
                os.makedirs(safety)
                if os.path.exists(self.config_path):
                    shutil.copy2(self.config_path, safety)
                shutil.copytree(self.monthly_dir, os.path.join(safety, MONTHLY_DIR))
                food_path = os.path.join(self.base_dir, nutrition_data.FILE)
                if os.path.exists(food_path):
                    shutil.copy2(food_path, safety)
            self.store.begin()
            for fname in os.listdir(self.monthly_dir):
                match = MONTH_FILE_RE.match(fname)
                if match and match.group(1) not in periods:
                    self.store.staged[os.path.join(self.monthly_dir, fname)] = None
            self.store.staged[self.config_path] = json.dumps(config, indent=2, ensure_ascii=False)
            for key, data in periods.items():
                self.store.staged[self.get_month_file_path(key)] = json.dumps(data, indent=2, ensure_ascii=False)
            if isinstance(payload.get("food"), dict):  # a backup without it leaves the food data alone
                food_path = os.path.join(self.base_dir, nutrition_data.FILE)
                self.store.staged[food_path] = json.dumps(nutrition_data.normalize(payload["food"]), indent=2, ensure_ascii=False)
            self._commit()
        self.reload()

    @staticmethod
    def _write_documents(base: str, config: Dict[str, Any], periods: Dict[str, Any]) -> None:
        write_atomic(os.path.join(base, CONFIG_FILE), json.dumps(config))
        for key, data in periods.items():
            write_atomic(os.path.join(base, MONTHLY_DIR, f"budget_{key}.json"), json.dumps(data))

    # --- Init, Migration & Period Rollover ---

    def _resolve_saved_active_period(self) -> Tuple[str, date, date, date]:
        """Resolve the currently active period (key, start, end, planned_next_payday) from config or today."""
        today = date.today()
        cfg_key = self.last_active_month if (self.last_active_month and MONTH_KEY_RE.match(self.last_active_month)) else ""
        cfg_start = parse_iso_date(self.active_period_start)
        cfg_end = parse_iso_date(self.active_period_end)
        cfg_next = parse_iso_date(self.planned_next_payday)

        if cfg_key and cfg_start is not None and cfg_end is not None:
            if cfg_next is None or cfg_next <= cfg_end:
                cfg_next = cfg_end + timedelta(days=1)
            return cfg_key, cfg_start, cfg_end, cfg_next

        if cfg_key:
            # Backward-compat: infer period bounds from saved month file or legacy YYYY-MM key
            s, e = self.get_period_bounds(cfg_key)
            return cfg_key, s, e, e + timedelta(days=1)

        p_s, p_e, p_next = period_bounds_for_date(today, self.salary_day)
        p_key = period_key_for_start(p_s, self.salary_day)
        return p_key, p_s, p_e, p_next

    def _init_storage_and_load(self):
        has_saved_month_files = os.path.isdir(self.monthly_dir) and any(
            MONTH_FILE_RE.match(fname) for fname in os.listdir(self.monthly_dir)
        )
        had_existing_data = (
            os.path.exists(self.config_path)
            or os.path.exists(self.legacy_path)
            or has_saved_month_files
        )
        if not os.path.exists(self.config_path) and os.path.exists(self.legacy_path):
            self._migrate_legacy_data()

        if not had_existing_data:
            self.onboarding_completed = False
        self.load_config()
        if self.damaged:
            return
        today = date.today()
        cur_key, cur_start, cur_end, cur_next = self._resolve_saved_active_period()

        if today >= cur_next:
            # Automatic rollover: previous period ended before next payday
            new_s, new_e, new_next = period_bounds_for_date(today, self.salary_day)
            new_key = period_key_for_start(new_s, self.salary_day)
            old_label = format_period_label(cur_start, cur_end, lang=self.language, compact=True)
            new_label = format_period_label(new_s, new_e, lang=self.language, compact=True)
            self._rollover_month(
                cur_key,
                new_key,
                live_rollover=False,
                old_end_date=cur_end,
                new_start_date=new_s,
                new_end_date=new_e,
                new_planned_next=new_next,
            )
            self.current_month = new_key
            self.active_period_start = new_s.isoformat()
            self.active_period_end = new_e.isoformat()
            self.planned_next_payday = new_next.isoformat()
            self.rollover_notice = (old_label, new_label)
        else:
            self.current_month = cur_key
            self.active_period_start = cur_start.isoformat()
            self.active_period_end = cur_end.isoformat()
            self.planned_next_payday = cur_next.isoformat()
            self.last_active_month = cur_key

        self.load_month(self.current_month)
        if self.damaged:
            return
        self._migrate_todo_modes()
        self._migrate_todo_links()
        if self.onboarding_completed:
            self.sync_recurring_bills_for_current_month()

    def _migrate_legacy_data(self):
        raw = self.store.read(self.legacy_path)  # DamagedFile keeps the app from writing
        if raw is None:
            return

        today_month = date.today().strftime("%Y-%m")
        salary = float(raw.get("salary", 0.0) or 0.0)
        want_limit = float(raw.get("want_limit", 0.0) or 0.0)
        currency = raw.get("currency", "€")
        if currency not in CURRENCIES:
            currency = "€"
        mindful_check = bool(raw.get("mindful_check", True))
        presets = raw.get("presets", copy.deepcopy(DEFAULT_PRESETS))
        wishlist = raw.get("wishlist", [])
        recurring_bills = raw.get("recurring_bills", [])

        entries_by_month: Dict[str, List[Dict[str, Any]]] = {}
        resisted_by_month: Dict[str, List[Dict[str, Any]]] = {}

        for item in raw.get("entries", []):
            d_str = str(item.get("date", ""))
            m_key = d_str[:7] if validate_iso_date(d_str) else today_month
            entries_by_month.setdefault(m_key, []).append(item)

        for item in raw.get("resisted", []):
            d_str = str(item.get("date", ""))
            m_key = d_str[:7] if validate_iso_date(d_str) else today_month
            resisted_by_month.setdefault(m_key, []).append(item)

        all_months = set(entries_by_month.keys()) | set(resisted_by_month.keys()) | {today_month}
        now_iso = datetime.now().isoformat(timespec="seconds")
        for m_key in sorted(all_months):
            closed = m_key < today_month
            ms, me = month_bounds(m_key)
            payload: Dict[str, Any] = {
                "month": m_key,
                "period_start": ms.isoformat(),
                "period_end": me.isoformat(),
                "planned_next_payday": (me + timedelta(days=1)).isoformat(),
                "closed": closed,
                "last_saved_at": now_iso,
                "salary": salary,
                "work_hours_per_month": WORK_HOURS_PER_MONTH,
                "currency": currency,
                "want_limit": want_limit,
                "entries": entries_by_month.get(m_key, []),
                "resisted": resisted_by_month.get(m_key, []),
                "dismissed_recurring_ids": [],
            }
            if closed:
                payload["closed_at"] = now_iso
            self._write_json(self.get_month_file_path(m_key), payload, create_backup=False)

        cur_s, cur_e = month_bounds(today_month)
        cfg = {
            "default_salary": salary,
            "default_want_limit": want_limit,
            "work_hours_per_month": WORK_HOURS_PER_MONTH,
            "salary_day": DEFAULT_SALARY_DAY,
            "active_period_start": cur_s.isoformat(),
            "active_period_end": cur_e.isoformat(),
            "planned_next_payday": (cur_e + timedelta(days=1)).isoformat(),
            "currency": currency,
            "language": "en",
            "color_theme": DEFAULT_COLOR_THEME,
            "theme_mode": "System",
            "mindful_check": mindful_check,
            "presets": presets,
            "wishlist": wishlist,
            "recurring_bills": recurring_bills,
            "sidebar_card_order": list(DEFAULT_SIDEBAR_CARD_ORDER),
            "sidebar_card_heights": {},
            "last_active_month": today_month,
        }
        self._write_json(self.config_path, cfg, create_backup=False)

    def _rollover_month(
        self,
        old_month: str,
        new_month: str,
        live_rollover: bool = False,
        old_end_date: Optional[date] = None,
        new_start_date: Optional[date] = None,
        new_end_date: Optional[date] = None,
        new_planned_next: Optional[date] = None,
        moved_entries: Optional[List[Dict[str, Any]]] = None,
        moved_resisted: Optional[List[Dict[str, Any]]] = None,
        moved_extra_incomes: Optional[List[Dict[str, Any]]] = None,
    ):
        now_iso = datetime.now().isoformat(timespec="seconds")
        if new_start_date is None or new_end_date is None:
            new_start_date, new_end_date = month_bounds(new_month)
        if new_planned_next is None:
            new_planned_next = new_end_date + timedelta(days=1)

        carryover = 0.0
        if live_rollover and not self.view_mode and self.current_month == old_month:
            old_spent = sum(float(e.get("price", 0.0) or 0.0) for e in self.entries)
            old_extra = sum_extra_incomes(self.extra_incomes)
            old_spent += savings_set_aside(self.savings_entries, old_month)
            carryover = round(max(0.0, float(self.salary) + self.carryover + old_extra - old_spent), 2)
            if old_end_date is not None:
                self.period_end = old_end_date
                self.active_period_end = old_end_date.isoformat()
                self.display_planned_next_payday = old_end_date + timedelta(days=1)
                self._period_bounds_cache[old_month] = (self.period_start, old_end_date)
            self.save_current_month(closed=True)
        else:
            old_path = self.get_month_file_path(old_month)
            old_data = self.store.read(old_path)
            if old_data is not None:
                old_sal = period_base_salary(old_data)
                old_carryover = period_carryover(old_data)
                old_extra = sum_extra_incomes(old_data.get("extra_incomes", []))
                old_entries = old_data.get("entries", [])
                old_spent = (
                    sum(float(e.get("price", 0.0) or 0.0) for e in old_entries)
                    if isinstance(old_entries, list)
                    else 0.0
                )
                old_spent += savings_set_aside(self.savings_entries, old_month)
                carryover = round(max(0.0, old_sal + old_carryover + old_extra - old_spent), 2)
                if old_end_date is not None:
                    old_data["period_end"] = old_end_date.isoformat()
                    old_data["planned_next_payday"] = (old_end_date + timedelta(days=1)).isoformat()
                    s_old = parse_iso_date(str(old_data.get("period_start", "")))
                    if s_old is not None:
                        self._period_bounds_cache[old_month] = (s_old, old_end_date)
                old_data["closed"] = True
                old_data["closed_at"] = now_iso
                old_data["last_saved_at"] = now_iso
                self._write_json(old_path, old_data)

        new_path = self.get_month_file_path(new_month)
        if not self.store.exists(new_path):
            wh_month = workday_month_for_period(
                new_month,
                period_start=new_start_date,
                period_end=new_end_date,
                planned_next_payday=new_planned_next,
            )
            new_hours = (
                calc_auto_work_hours(wh_month)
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
                "salary_excludes_carryover": True,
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
            ex_data = self.store.read(new_path)
            ex_data["period_start"] = new_start_date.isoformat()
            ex_data["period_end"] = new_end_date.isoformat()
            ex_data["planned_next_payday"] = new_planned_next.isoformat()
            ex_data["closed"] = False
            ex_data.setdefault("entries", []).extend(moved_entries or [])
            ex_data.setdefault("extra_incomes", []).extend(moved_extra_incomes or [])
            ex_data.setdefault("resisted", []).extend(moved_resisted or [])
            ex_data["last_saved_at"] = now_iso
            self._write_json(new_path, ex_data)

        self._period_bounds_cache[new_month] = (new_start_date, new_end_date)
        self.last_active_month = new_month
        self.active_period_start = new_start_date.isoformat()
        self.active_period_end = new_end_date.isoformat()
        self.planned_next_payday = new_planned_next.isoformat()
        self.save_config()
        return carryover

    def _rollover_due(self) -> bool:
        if self.damaged:
            return False
        planned_next = parse_iso_date(self.planned_next_payday)
        if planned_next is None:
            planned_next = self.get_period_bounds(self.current_month)[1] + timedelta(days=1)
        return date.today() >= planned_next

    def check_month_rollover(self) -> Optional[Tuple[str, str]]:
        """Check if the active payday period rolled over while the app is open."""
        return self._roll_over_now() if self._rollover_due() else None

    @_transaction()
    def _roll_over_now(self) -> Optional[Tuple[str, str]]:
        today = date.today()
        planned_next = parse_iso_date(self.planned_next_payday)
        if planned_next is None:
            _, p_end = self.get_period_bounds(self.current_month)
            planned_next = p_end + timedelta(days=1)

        if today >= planned_next:
            old_month = self.current_month
            old_start, old_end = self.get_period_bounds(old_month)
            new_s, new_e, new_next = period_bounds_for_date(today, self.salary_day)
            new_key = period_key_for_start(new_s, self.salary_day)
            old_label = format_period_label(old_start, old_end, lang=self.language, compact=True)
            new_label = format_period_label(new_s, new_e, lang=self.language, compact=True)
            self._rollover_month(
                old_month,
                new_key,
                live_rollover=True,
                old_end_date=old_end,
                new_start_date=new_s,
                new_end_date=new_e,
                new_planned_next=new_next,
            )
            self.current_month = new_key
            if not self.view_mode:
                self.load_month(self.current_month)
                self.sync_recurring_bills_for_current_month()
            return old_label, new_label
        return None

    # --- Config Load & Save ---

    def load_config(self):
        known_keys = {
            "default_salary",
            "default_want_limit",
            "work_hours_per_month",
            "work_hours_mode",
            "salary_day",
            "active_period_start",
            "active_period_end",
            "planned_next_payday",
            "currency",
            "language",
            "color_theme",
            "theme_mode",
            "ui_scale",
            "fx_url",
            "mindful_check",
            "recurring_bills_collapsed",
            "extra_income_collapsed",
            "dues_collapsed",
            "todo_strip_collapsed",
            "recurring_groups",
            "collapsed_recurring_groups",
            "todo_folders",
            "collapsed_todo_folders",
            "hidden_panels",
            "hold_planned",
            "spend_mode",
            "category_limits",
            "reminders_on",
            "reminder_time",
            "tx_side_view",
            "folder_colors",
            "folder_emojis",
            "presets",
            "projects",
            "settled_debts",
            "wishlist",
            "purchases",
            "recurring_bills",
            "todo_tasks",
            "sidebar_card_order",
            "sidebar_card_heights",
            "last_active_month",
            "onboarding_completed",
        }
        damaged = False
        if self.store.exists(self.config_path):
            try:
                cfg = self.store.read(self.config_path)
                if cfg is not None:
                    self._extra_config_keys = {k: v for k, v in cfg.items() if k not in known_keys}
                    self.default_salary = float(cfg.get("default_salary", 0.0) or 0.0)
                    self.default_want_limit = float(cfg.get("default_want_limit", 0.0) or 0.0)
                    try:
                        wh = float(cfg.get("work_hours_per_month", WORK_HOURS_PER_MONTH))
                        self.default_work_hours = wh if wh > 0 else WORK_HOURS_PER_MONTH
                    except (TypeError, ValueError):
                        self.default_work_hours = WORK_HOURS_PER_MONTH
                    raw_wh_mode = cfg.get("work_hours_mode")
                    if raw_wh_mode in WORK_HOURS_MODES:
                        self.work_hours_mode = raw_wh_mode
                    else:
                        self.work_hours_mode = (
                            "manual"
                            if abs(self.default_work_hours - WORK_HOURS_PER_MONTH) > 1e-6
                            else "auto"
                        )
                    self.salary_day = normalize_salary_day(cfg.get("salary_day", DEFAULT_SALARY_DAY))
                    self.active_period_start = str(cfg.get("active_period_start", "") or "").strip()
                    self.active_period_end = str(cfg.get("active_period_end", "") or "").strip()
                    self.planned_next_payday = str(cfg.get("planned_next_payday", "") or "").strip()
                    self.currency = cfg.get("currency", "€")
                    if self.currency not in CURRENCIES:
                        self.currency = "€"
                    self.language = normalize_lang(cfg.get("language", "en"))
                    raw_theme = cfg.get("color_theme", "classic")
                    raw_theme = LEGACY_THEME_ALIASES.get(raw_theme, raw_theme)
                    self.color_theme = raw_theme if raw_theme in COLOR_THEMES else "classic"
                    raw_mode = cfg.get("theme_mode", COLOR_THEMES[self.color_theme]["default_appearance"])
                    self.theme_mode = raw_mode if raw_mode in APPEARANCE_MODES else "System"
                    self.ui_scale = normalize_ui_scale(cfg.get("ui_scale", UI_SCALE_DEFAULT))
                    self.fx_url = _clean_fx_url(cfg.get("fx_url", ""))
                    self.mindful_check = bool(cfg.get("mindful_check", True))
                    self.recurring_bills_collapsed = bool(cfg.get("recurring_bills_collapsed", False))
                    self.extra_income_collapsed = bool(cfg.get("extra_income_collapsed", False))
                    self.dues_collapsed = bool(cfg.get("dues_collapsed", False))
                    self.todo_strip_collapsed = bool(cfg.get("todo_strip_collapsed", False))
                    for name in ("todo_folders", "collapsed_todo_folders", "hidden_panels"):
                        raw = cfg.get(name, [])
                        setattr(self, name, [str(x) for x in raw if str(x).strip()] if isinstance(raw, list) else [])
                    self.tx_side_view = "categories" if cfg.get("tx_side_view") == "categories" else "calendar"
                    self.hold_planned = bool(cfg.get("hold_planned", False))
                    self.spend_mode = "weekly" if cfg.get("spend_mode") == "weekly" else "daily"
                    self.reminders_on = bool(cfg.get("reminders_on", False))
                    self.reminder_time = clock_time(cfg.get("reminder_time"))
                    raw_limits = cfg.get("category_limits", {})
                    self.category_limits = {
                        str(k): float(v) for k, v in raw_limits.items() if isinstance(v, (int, float)) and v > 0
                    } if isinstance(raw_limits, dict) else {}
                    raw_colors = cfg.get("folder_colors", {})
                    self.folder_colors = {
                        str(k): v for k, v in raw_colors.items() if isinstance(v, str) and re.fullmatch("#[0-9A-Fa-f]{6}", v)
                    } if isinstance(raw_colors, dict) else {}
                    raw_emojis = cfg.get("folder_emojis", {})
                    self.folder_emojis = {
                        str(k): v.strip() for k, v in raw_emojis.items() if isinstance(v, str) and 0 < len(v.strip()) <= 8
                    } if isinstance(raw_emojis, dict) else {}
                    raw_groups = cfg.get("recurring_groups", [])
                    self.recurring_groups = (
                        [str(g).strip() for g in raw_groups if str(g).strip()]
                        if isinstance(raw_groups, list) else []
                    )
                    raw_collapsed_groups = cfg.get("collapsed_recurring_groups", [])
                    self.collapsed_recurring_groups = (
                        [str(g).strip() for g in raw_collapsed_groups if str(g).strip()]
                        if isinstance(raw_collapsed_groups, list) else []
                    )
                    if "presets" in cfg and isinstance(cfg["presets"], list):
                        self.presets = cfg["presets"]
                    else:
                        self.presets = copy.deepcopy(DEFAULT_PRESETS)
                    self.wishlist = cfg.get("wishlist", []) if isinstance(cfg.get("wishlist"), list) else []
                    self.projects = [
                        p for p in (cfg.get("projects") if isinstance(cfg.get("projects"), list) else [])
                        if isinstance(p, dict) and isinstance(p.get("id"), int) and str(p.get("name", "")).strip()
                    ]
                    self.settled_debts = [str(x) for x in cfg.get("settled_debts") or []]
                    self.recurring_bills = (
                        cfg.get("recurring_bills", []) if isinstance(cfg.get("recurring_bills"), list) else []
                    )
                    self.todo_tasks = (
                        [t for t in cfg["todo_tasks"] if isinstance(t, dict)]
                        if isinstance(cfg.get("todo_tasks"), list) else []
                    )
                    raw_purchases = cfg.get("purchases", [])
                    self.purchases = [
                        x for x in (raw_purchases if isinstance(raw_purchases, list) else [])
                        if isinstance(x, dict) and x.get("id") is not None and x.get("name")
                    ]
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
                    raw_order = cfg.get("sidebar_card_order")
                    if isinstance(raw_order, list):
                        valid = [k for k in raw_order if k in DEFAULT_SIDEBAR_CARD_ORDER]
                        seen = set()
                        dedup = [k for k in valid if not (k in seen or seen.add(k))]
                        for k in DEFAULT_SIDEBAR_CARD_ORDER:
                            if k not in seen:
                                dedup.append(k)
                        self.sidebar_card_order = dedup
                    else:
                        self.sidebar_card_order = list(DEFAULT_SIDEBAR_CARD_ORDER)
                    raw_heights = cfg.get("sidebar_card_heights")
                    self.sidebar_card_heights = raw_heights if isinstance(raw_heights, dict) else {}
                    self.last_active_month = cfg.get("last_active_month", self.current_month)
                    self.onboarding_completed = bool(cfg.get("onboarding_completed", True))
                    self._normalize_config_items()
                    return
            except (DamagedFile, OSError, ValueError, TypeError, AttributeError):
                damaged = True  # show defaults, but leave the file exactly as it is
                self.damaged.append(self.config_path)

        self._extra_config_keys = {}
        self.default_salary = 0.0
        self.default_want_limit = 0.0
        self.default_work_hours = WORK_HOURS_PER_MONTH
        self.work_hours_mode = "auto"
        self.salary_day = DEFAULT_SALARY_DAY
        p_s, p_e, p_next = period_bounds_for_date(date.today(), self.salary_day)
        self.active_period_start = p_s.isoformat()
        self.active_period_end = p_e.isoformat()
        self.planned_next_payday = p_next.isoformat()
        self.currency = "€"
        self.language = "en"
        self.color_theme = DEFAULT_COLOR_THEME
        self.theme_mode = "System"
        self.ui_scale = UI_SCALE_DEFAULT
        self.fx_url = ""
        self.mindful_check = True
        self.recurring_bills_collapsed = False
        self.extra_income_collapsed = False
        self.dues_collapsed = False
        self.todo_strip_collapsed = False
        self.recurring_groups = []
        self.collapsed_recurring_groups = []
        self.todo_folders = []
        self.collapsed_todo_folders = []
        self.hidden_panels = []
        self.tx_side_view = "calendar"
        self.hold_planned = False
        self.spend_mode = "daily"
        self.reminders_on = False
        self.reminder_time = DEFAULT_REMINDER_TIME
        self.category_limits = {}
        self.folder_colors = {}
        self.folder_emojis = {}
        self.presets = copy.deepcopy(DEFAULT_PRESETS)
        self.wishlist = []
        self.projects = []
        self.settled_debts = []
        self.recurring_bills = []
        self.todo_tasks = []
        self.savings_entries = []
        self.purchases = []
        self.savings_goal = 0.0
        self.savings_apy = 4.0
        self.savings_proj_years = 5
        self.savings_proj_extra = 100.0
        self.sidebar_card_order = list(DEFAULT_SIDEBAR_CARD_ORDER)
        self.sidebar_card_heights = {}
        self.last_active_month = self.current_month
        if not damaged:
            self.save_config()

    def _normalize_config_items(self):
        p_id = next_id(self.presets)
        for preset in self.presets:
            preset.setdefault("necessity", "Unnecessary")
            preset.setdefault("type", "Everyday Expense")
            preset.setdefault("category", "Other")
            preset["price"] = round(float(preset.get("price", 0.0) or 0.0), 2)
            if "id" not in preset:
                preset["id"] = p_id
                p_id += 1

        seen_groups = set()
        dedup_groups: List[str] = []
        for g in self.recurring_groups:
            gs = str(g).strip()
            if gs and gs != UNGROUPED_REC_GROUP_KEY and gs not in seen_groups:
                seen_groups.add(gs)
                dedup_groups.append(gs)

        b_id = next_id(self.recurring_bills)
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
            bill["price"] = round(float(bill.get("price", 0.0) or 0.0), 2)
            if "id" not in bill:
                bill["id"] = b_id
                b_id += 1
        self.recurring_groups = dedup_groups

        seen_cg = set()
        dedup_cg: List[str] = []
        for g in self.collapsed_recurring_groups:
            gs = str(g).strip()
            if gs and gs not in seen_cg:
                seen_cg.add(gs)
                dedup_cg.append(gs)
        self.collapsed_recurring_groups = dedup_cg

        w_id = next_id(self.wishlist)
        for w in self.wishlist:
            w.setdefault("category", "Shopping")
            w.setdefault("cooldown_hours", 48)
            w["price"] = round(float(w.get("price", 0.0) or 0.0), 2)
            if "id" not in w:
                w["id"] = w_id
                w_id += 1

        s_id = next_id(self.savings_entries)
        clean_savings: List[Dict[str, Any]] = []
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
            if parse_iso_date(d_str) is None:
                d_str = date.today().isoformat()
            eid = item.get("id")
            if not isinstance(eid, int):
                eid = s_id
                s_id += 1
            clean_savings.append({
                "id": eid,
                "date": d_str,
                "type": etype,
                "amount": amt,
                "source": src,
                "note": str(item.get("note", "") or "").strip(),
                "period_key": str(item.get("period_key", "") or "").strip(),
                **({"is_initial": True} if item.get("is_initial") else {}),
                **({"from_balance": True} if item.get("from_balance") else {}),
                **({"purchase_id": item["purchase_id"]} if isinstance(item.get("purchase_id"), int) else {}),
                **({"currency": item["currency"]} if item.get("currency") else {}),
            })
        self.savings_entries = clean_savings

    @_transaction()
    def save_config(self):
        cfg: Dict[str, Any] = {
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
            "fx_url": self.fx_url,
            "mindful_check": self.mindful_check,
            "recurring_bills_collapsed": self.recurring_bills_collapsed,
            "extra_income_collapsed": self.extra_income_collapsed,
            "dues_collapsed": self.dues_collapsed,
            "todo_strip_collapsed": self.todo_strip_collapsed,
            "recurring_groups": self.recurring_groups,
            "collapsed_recurring_groups": self.collapsed_recurring_groups,
            "todo_folders": self.todo_folders,
            "collapsed_todo_folders": self.collapsed_todo_folders,
            "hidden_panels": self.hidden_panels,
            "tx_side_view": self.tx_side_view,
            "hold_planned": self.hold_planned,
            "spend_mode": self.spend_mode,
            "reminders_on": self.reminders_on,
            "reminder_time": self.reminder_time,
            "category_limits": self.category_limits,
            "folder_colors": self.folder_colors,
            "folder_emojis": self.folder_emojis,
            "presets": self.presets,
            "projects": self.projects,
            "settled_debts": self.settled_debts,
            "wishlist": self.wishlist,
            "recurring_bills": self.recurring_bills,
            "todo_tasks": self.todo_tasks,
            "savings_entries": self.savings_entries,
            "purchases": self.purchases,
            "savings_goal": self.savings_goal,
            "savings_apy": self.savings_apy,
            "savings_proj_years": self.savings_proj_years,
            "savings_proj_extra": self.savings_proj_extra,
            "sidebar_card_order": self.sidebar_card_order,
            "sidebar_card_heights": self.sidebar_card_heights,
            "last_active_month": self.last_active_month,
            "onboarding_completed": bool(self.onboarding_completed),
        }
        for k, v in self._extra_config_keys.items():
            if k not in cfg:
                cfg[k] = v
        self._write_json(self.config_path, cfg)

    # --- Monthly Data Load & Save ---

    def _apply_period_bounds_for_load(self, month_key: str, data: Optional[Dict[str, Any]]):
        """Resolve and set (period_start, period_end, display_planned_next_payday) when loading a period."""
        f_s = parse_iso_date(str(data.get("period_start", ""))) if isinstance(data, dict) else None
        f_e = parse_iso_date(str(data.get("period_end", ""))) if isinstance(data, dict) else None
        f_n = parse_iso_date(str(data.get("planned_next_payday", ""))) if isinstance(data, dict) else None

        if not self.view_mode:
            c_s = parse_iso_date(self.active_period_start)
            c_e = parse_iso_date(self.active_period_end)
            c_n = parse_iso_date(self.planned_next_payday)
            if f_s is not None and f_e is not None:
                p_s, p_e = f_s, f_e
                p_n = f_n if (f_n is not None and f_n > p_e) else (p_e + timedelta(days=1))
            elif c_s is not None and c_e is not None:
                p_s, p_e = c_s, c_e
                p_n = c_n if (c_n is not None and c_n > p_e) else (p_e + timedelta(days=1))
            else:
                p_s, p_e = month_bounds(month_key)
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
                p_s, p_e = month_bounds(month_key)
                p_n = p_e + timedelta(days=1)
            self.period_start = p_s
            self.period_end = p_e
            self.display_planned_next_payday = p_n

        self._period_bounds_cache[month_key] = (self.period_start, self.period_end)

    def load_month(self, month_key: str):
        """Load period data for month_key. If not current period, sets view_mode = True."""
        path = self.get_month_file_path(month_key)
        try:
            data = self.store.read(path)
        except DamagedFile as err:
            if month_key != self.current_month:
                if path not in self.unreadable:
                    self.unreadable.append(path)
                raise self._report(BudgetError("damaged")) from err
            if path not in self.damaged:
                self.damaged.append(path)
            data = {}
        self.lock_past()  # a draft belongs to the data that was on screen; reloading replaces it
        self.active_display_month = month_key
        self.view_mode = month_key != self.current_month

        self.viewed_file_path = path if self.view_mode else None
        if data is not None:
            try:
                if True:
                    self._apply_period_bounds_for_load(month_key, data)
                    self.salary = period_base_salary(data, self.default_salary)
                    try:
                        self.carryover = round(max(0.0, float(data.get("carryover", 0.0) or 0.0)), 2)
                    except (TypeError, ValueError):
                        self.carryover = 0.0
                    self.is_initial_period = bool(data.get("is_initial_period", False))
                    if not self.view_mode and self.work_hours_mode == "auto":
                        self.work_hours_per_month = calc_auto_work_hours(self.get_workday_month())
                    else:
                        try:
                            wh = float(data.get("work_hours_per_month", self.default_work_hours))
                            self.work_hours_per_month = wh if wh > 0 else self.default_work_hours
                        except (TypeError, ValueError):
                            self.work_hours_per_month = self.default_work_hours
                    self.want_limit = float(data.get("want_limit", self.default_want_limit) or 0.0)
                    self.entries = data.get("entries", []) if isinstance(data.get("entries"), list) else []
                    self.extra_incomes = (
                        data.get("extra_incomes", []) if isinstance(data.get("extra_incomes"), list) else []
                    )
                    self.resisted = data.get("resisted", []) if isinstance(data.get("resisted"), list) else []
                    self.dismissed_recurring_ids = [
                        int(x) for x in data.get("dismissed_recurring_ids", [])
                        if isinstance(x, (int, float, str)) and str(x).lstrip("-").isdigit()
                    ]
                    self._normalize_entries()
                    return
            except (ValueError, TypeError, AttributeError) as err:
                raise DamagedFile(path, str(err)) from err

        # If file missing
        self._apply_period_bounds_for_load(month_key, None)
        self.salary = self.default_salary
        self.carryover = 0.0
        self.is_initial_period = False
        self.work_hours_per_month = (
            calc_auto_work_hours(self.get_workday_month())
            if self.work_hours_mode == "auto"
            else self.default_work_hours
        )
        self.want_limit = self.default_want_limit
        self.entries = []
        self.extra_incomes = []
        self.resisted = []
        self.dismissed_recurring_ids = []
        if not self.view_mode and self.onboarding_completed:
            self.save_current_month()

    def open_file_in_view_mode(self, file_path: str, label_month: Optional[str] = None) -> Tuple[bool, str]:
        """Load any saved monthly budget JSON file strictly in read-only View Mode."""
        if not file_path or not os.path.exists(file_path):
            return False, "not_found"
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = parse_document(f.read())
            if "entries" not in data:
                return False, "Not a valid monthly budget file (missing 'entries')."
        except Exception as err:
            return False, str(err)

        self.view_mode = True
        self.lock_past()
        self.viewed_file_path = file_path
        self.active_display_month = label_month or str(data.get("month") or os.path.basename(file_path))
        self._apply_period_bounds_for_load(self.active_display_month, data)

        self.salary = period_base_salary(data)
        try:
            self.carryover = round(max(0.0, float(data.get("carryover", 0.0) or 0.0)), 2)
        except (TypeError, ValueError):
            self.carryover = 0.0
        self.is_initial_period = bool(data.get("is_initial_period", False))
        self.want_limit = float(data.get("want_limit", 0.0) or 0.0)
        try:
            wh = float(data.get("work_hours_per_month", self.default_work_hours))
            self.work_hours_per_month = wh if wh > 0 else self.default_work_hours
        except (TypeError, ValueError):
            self.work_hours_per_month = self.default_work_hours
        self.entries = list(data.get("entries", [])) if isinstance(data.get("entries"), list) else []
        self.extra_incomes = (
            list(data.get("extra_incomes", [])) if isinstance(data.get("extra_incomes"), list) else []
        )
        self.resisted = list(data.get("resisted", [])) if isinstance(data.get("resisted"), list) else []
        self.dismissed_recurring_ids = []
        self._normalize_entries()
        return True, ""

    @_transaction()
    def set_sidebar_card_order(self, order: List[str]):
        """Persist validated sidebar KPI card order to budget_config.json."""
        valid = [k for k in order if k in DEFAULT_SIDEBAR_CARD_ORDER]
        seen = set()
        dedup = [k for k in valid if not (k in seen or seen.add(k))]
        for k in DEFAULT_SIDEBAR_CARD_ORDER:
            if k not in seen:
                dedup.append(k)
        self.sidebar_card_order = dedup
        self.save_config()

    @_transaction()
    def set_sidebar_card_height(self, card_key: str, height: Optional[int]):
        """Persist or clear custom sidebar KPI card height in budget_config.json."""
        if card_key not in DEFAULT_SIDEBAR_CARD_ORDER:
            return
        if height is None:
            self.sidebar_card_heights.pop(card_key, None)
        else:
            self.sidebar_card_heights[card_key] = max(72, min(260, int(round(height))))
        self.save_config()

    def _normalize_entries(self):
        e_id = next_id(self.entries)
        seen_ids = set()
        for item in self.entries:
            item.setdefault("necessity", "Essential")
            if item["necessity"] not in NECESSITY_LEVELS:
                item["necessity"] = "Essential"
            item.setdefault("category", "Other")
            item.setdefault("type", "Everyday Expense")
            item.setdefault("comment", "")
            item["price"] = round(float(item.get("price", 0.0) or 0.0), 2)
            if item.get("recurring_id") is not None:
                item["paid"] = bool(item.get("paid", False))
            item_id = item.get("id")
            if item_id is None or item_id in seen_ids:
                item["id"] = e_id
                e_id += 1
            seen_ids.add(item["id"])

        r_id = next_id(self.resisted)
        seen_r = set()
        for r in self.resisted:
            r.setdefault("category", "Other")
            r.setdefault("date", date.today().isoformat())
            r["price"] = round(float(r.get("price", 0.0) or 0.0), 2)
            rid = r.get("id")
            if rid is None or rid in seen_r:
                r["id"] = r_id
                r_id += 1
            seen_r.add(r["id"])

        xi_id = next_id(self.extra_incomes)
        seen_xi = set()
        clean_xi: List[Dict[str, Any]] = []
        for xi in self.extra_incomes:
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
            if parse_iso_date(d_str) is None:
                d_str = date.today().isoformat()
            xid = xi.get("id")
            if not isinstance(xid, int) or xid in seen_xi:
                xid = xi_id
                xi_id += 1
            seen_xi.add(xid)
            clean_xi.append({
                "id": xid,
                "date": d_str,
                "amount": amt,
                "tag": tag,
                "comment": str(xi.get("comment", "") or "").strip(),
                **({"currency": xi["currency"]} if xi.get("currency") else {}),
            })
        self.extra_incomes = clean_xi

    @_transaction()
    def save_current_month(self, closed: bool = False):
        if self.view_mode:
            if not self.entries_locked:
                self._past_touched = time.monotonic()  # kept in memory until it is saved on purpose
            return
        path = self.get_month_file_path(self.current_month)
        now_iso = datetime.now().isoformat(timespec="seconds")
        payload: Dict[str, Any] = {
            "month": self.current_month,
            "period_start": self.period_start.isoformat(),
            "period_end": self.period_end.isoformat(),
            "planned_next_payday": self.display_planned_next_payday.isoformat(),
            "closed": bool(closed),
            "last_saved_at": now_iso,
            "salary": self.salary,
            "base_salary": self.default_salary,
            "salary_excludes_carryover": True,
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

    # --- Fixing a mistake in an old period ---

    @property
    def entries_locked(self) -> bool:
        """True while purchases and extra income cannot be changed: an old period is open and it
        has not been unlocked (or the unlock ran out after a few minutes without changes)."""
        if not self.view_mode:
            return False
        if self.past_unlocked and time.monotonic() - self._past_touched <= PAST_EDIT_IDLE_SEC:
            return False
        self.lock_past()
        return True

    def default_entry_date(self) -> str:
        """Today, or the nearest day of the period on screen when that is an old one."""
        today = date.today()
        if self.view_mode:
            if today < self.period_start:
                return self.period_start.isoformat()
            if today > self.period_end:
                return self.period_end.isoformat()
        return today.isoformat()

    def can_unlock_past(self) -> bool:
        """A saved period of its own (not a file opened from elsewhere) that is not the current one."""
        return bool(
            self.view_mode
            and not self.damaged
            and self.viewed_file_path
            and self.active_display_month != self.current_month
            and os.path.abspath(self.viewed_file_path) == os.path.abspath(self.get_month_file_path(self.active_display_month))
        )

    def unlock_past(self) -> bool:
        if not self.can_unlock_past():
            return False
        self.past_unlocked, self._past_touched = True, time.monotonic()
        self._past_snapshot = copy.deepcopy(
            {"entries": self.entries, "extra_incomes": self.extra_incomes, "resisted": self.resisted}
        )
        self.last_discarded = False
        return True

    def lock_past(self) -> bool:
        """Lock again and throw away whatever was not saved. True if it was unlocked."""
        was, self.past_unlocked = self.past_unlocked, False
        snap, self._past_snapshot = self._past_snapshot, None
        if was and snap is not None:
            self.last_discarded = self._past_dirty(snap)
            self.entries, self.extra_incomes, self.resisted = snap["entries"], snap["extra_incomes"], snap["resisted"]
        return was

    def _past_dirty(self, snap: Dict[str, Any]) -> bool:
        return any(getattr(self, k) != snap[k] for k in ("entries", "extra_incomes", "resisted"))

    @property
    def past_has_changes(self) -> bool:
        return bool(self.past_unlocked and self._past_snapshot is not None and self._past_dirty(self._past_snapshot))

    def past_seconds_left(self) -> float:
        if not self.past_unlocked:
            return 0.0
        return max(0.0, PAST_EDIT_IDLE_SEC - (time.monotonic() - self._past_touched))

    def past_changes(self) -> List[Dict[str, Any]]:
        """What was added, removed or changed since editing began (for the save confirmation)."""
        snap = self._past_snapshot
        if not self.past_unlocked or snap is None:
            return []
        out: List[Dict[str, Any]] = []
        for kind, key, amount, label in (
            ("entry", "entries", "price", lambda r: str(r.get("description") or r.get("category") or "")),
            ("income", "extra_incomes", "amount", lambda r: str(r.get("comment") or r.get("tag") or "")),
        ):
            old = {r.get("id"): r for r in snap[key]}
            new = {r.get("id"): r for r in getattr(self, key)}
            for rid, r in new.items():
                if rid not in old:
                    out.append({"kind": kind, "op": "added", "label": label(r), "date": r.get("date", ""), "old": None, "new": float(r.get(amount, 0) or 0)})
                elif r != old[rid]:
                    out.append({"kind": kind, "op": "changed", "label": label(r), "date": r.get("date", ""),
                                "old": float(old[rid].get(amount, 0) or 0), "new": float(r.get(amount, 0) or 0)})
            for rid, r in old.items():
                if rid not in new:
                    out.append({"kind": kind, "op": "removed", "label": label(r), "date": r.get("date", ""), "old": float(r.get(amount, 0) or 0), "new": None})
        return out

    @staticmethod
    def _carry_out(doc: Dict[str, Any], key: str, savings_entries: List[Dict[str, Any]]) -> float:
        """What a period passes on to the next one: the same sum the payday rollover makes."""
        entries = doc.get("entries", [])
        spent = sum(float(e.get("price", 0.0) or 0.0) for e in entries) if isinstance(entries, list) else 0.0
        spent += savings_set_aside(savings_entries, key)
        extra = sum_extra_incomes(doc.get("extra_incomes", []))
        return round(max(0.0, period_base_salary(doc) + period_carryover(doc) + extra - spent), 2)

    def _plan_past(self) -> Tuple[List[Tuple[str, Dict[str, Any]]], List[Dict[str, Any]]]:
        """What saving the draft would write: the old period, then each later period whose starting
        money changes (each takes over what the one before it passes on). Nothing is written here."""
        key = self.active_display_month
        path = self.get_month_file_path(key)
        doc = self.store.read(path)
        if doc is None:
            return [], []
        doc = copy.deepcopy(doc)
        before = self._carry_out(doc, key, self.savings_entries)
        doc["entries"] = copy.deepcopy(self.entries)
        doc["extra_incomes"] = copy.deepcopy(self.extra_incomes)
        doc["resisted"] = copy.deepcopy(self.resisted)
        doc["last_saved_at"] = datetime.now().isoformat(timespec="seconds")
        writes: List[Tuple[str, Dict[str, Any]]] = [(path, doc)]
        changes: List[Dict[str, Any]] = []
        after = self._carry_out(doc, key, self.savings_entries)
        if abs(after - before) < 0.005:
            return writes, changes
        chain = []
        for other in self.list_available_months():
            other_path = self.get_month_file_path(other)
            other_doc = self.store.read(other_path)
            if not isinstance(other_doc, dict):
                continue
            start = parse_iso_date(str(other_doc.get("period_start", ""))) or month_bounds(other)[0]
            chain.append((start, other, other_path, copy.deepcopy(other_doc)))
        chain.sort(key=lambda item: (item[0], item[1]))
        keys = [item[1] for item in chain]
        if key not in keys:
            return writes, changes
        carried = after
        for _start, other, other_path, other_doc in chain[keys.index(key) + 1:]:
            old = period_carryover(other_doc)
            if abs(carried - old) < 0.005:
                break  # nothing changes from here on
            if not other_doc.get("salary_excludes_carryover"):
                other_doc["salary"] = period_base_salary(other_doc)  # keep the pay apart from the carryover
                other_doc["salary_excludes_carryover"] = True
            other_doc["carryover"] = carried
            other_doc["last_saved_at"] = datetime.now().isoformat(timespec="seconds")
            writes.append((other_path, other_doc))
            changes.append(
                {"period": other, "label": self.format_period(other, compact=True), "old": old, "new": carried,
                 "current": other == self.current_month}
            )
            carried = self._carry_out(other_doc, other, self.savings_entries)
        return writes, changes

    def past_impact(self) -> List[Dict[str, Any]]:
        """Which later periods would get a different starting money if the draft were saved."""
        if not self.past_has_changes:
            return []
        return self._plan_past()[1]

    @_transaction()
    def commit_past(self) -> List[Dict[str, Any]]:
        """Save the draft (all periods together, or none), then lock. Returns the starting-money changes."""
        if self.entries_locked:
            raise BudgetError("period_locked")
        writes, changes = self._plan_past()
        if not writes:  # the period file is gone: nothing to save into
            raise BudgetError("stale")
        for path, doc in writes:
            self._write_json(path, doc)
        self.past_unlocked, self._past_snapshot, self.last_discarded = False, None, False
        return changes

    @_transaction()
    def manual_save(self) -> Optional[str]:
        if self.view_mode:
            return None
        self.save_current_month()
        self.save_config()
        return datetime.now().strftime("%H:%M:%S")

    @_transaction()
    def complete_onboarding(
        self,
        remaining_money: float,
        initial_savings: float = 0.0,
        monthly_salary: float = 0.0,
        salary_day: int = DEFAULT_SALARY_DAY,
        currency: Optional[str] = None,
        language: Optional[str] = None,
        salary_received: bool = False,
    ) -> Tuple[date, date, date]:
        """Configure first-start partial period from today until the day before next payday."""
        today = date.today()
        remaining_money = _money(remaining_money or 0.0)
        initial_savings = _money(initial_savings or 0.0)
        monthly_salary = _money(monthly_salary or 0.0)
        if currency in CURRENCIES and currency != self.currency:
            if self.has_financial_records():
                raise BudgetError("currency_locked")
            self.currency = currency
        if language is not None:
            self.language = normalize_lang(language)

        sd = normalize_salary_day(salary_day)
        self.salary_day = sd

        first_start = today
        first_next = first_next_payday(today, sd, salary_received)
        first_end = first_next - timedelta(days=1)
        first_key = (
            first_start.strftime("%Y-%m")
            if (sd == 1 and first_start.day == 1)
            else first_start.isoformat()
        )

        # Clean up any empty placeholder month file if key changed
        old_key = self.current_month
        if old_key and old_key != first_key:
            old_path = self.get_month_file_path(old_key)
            old_data = self.store.read(old_path)
            if (
                old_data is not None
                and not old_data.get("entries")
                and not old_data.get("extra_incomes")
                and not old_data.get("resisted")
            ):
                self.store.staged[old_path] = None
                self._period_bounds_cache.pop(old_key, None)

        self.view_mode = False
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
            self.work_hours_per_month = calc_auto_work_hours(self.get_workday_month())

        sav_amt = round(max(0.0, float(initial_savings or 0.0)), 2)
        if sav_amt > 0:
            self.savings_entries.insert(
                0,
                {
                    "id": next_id(self.savings_entries),
                    "date": today.isoformat(),
                    "type": "deposit",
                    "amount": sav_amt,
                    "source": "General",
                    "note": tr(self.language, "onboard_initial_savings_note"),
                    "period_key": first_key,
                    "is_initial": True,
                },
            )

        self.onboarding_completed = True
        self.save_current_month()
        self.save_config()
        self.sync_recurring_bills_for_current_month()
        return first_start, first_end, first_next

    @_transaction()
    def skip_onboarding(self):
        """Mark onboarding complete without changing default period settings."""
        self.onboarding_completed = True
        self.save_current_month()
        self.save_config()
        self.sync_recurring_bills_for_current_month()

    # --- Settings, Payday Period & Income Mutations ---

    @_transaction("continue")
    def set_salary(self, value: float, remember: bool = True):
        """Salary of the open period. ``remember``: also the salary of the periods to come (otherwise
        only this period's salary differs, e.g. a bonus month)."""
        if self.view_mode:
            return
        new_val = _money(value)
        if abs(new_val - round(self.salary, 2)) < 0.01 and (not remember or abs(new_val - self.default_salary) < 0.01):
            return
        self.salary = new_val
        if remember and not (self.is_initial_period and self.default_salary > 0):
            self.default_salary = self.salary
        self.save_current_month()
        self.save_config()

    @_transaction("continue")
    def set_default_salary(self, value: float):
        """The salary new periods start with (Settings). The running period follows along only while
        it still has the old default: a salary corrected for this period alone is left as it is, and so
        is the first period's starting balance."""
        if self.view_mode:
            return
        new_val = _money(value)
        old = round(self.default_salary, 2)
        if abs(new_val - old) < 0.01:
            return
        follows = not self.is_initial_period and abs(round(self.salary, 2) - old) < 0.01
        self.default_salary = new_val
        if follows:
            self.salary = new_val
            self.save_current_month()
        self.save_config()

    @_transaction("continue")
    def set_salary_day(self, day: int) -> Tuple[date, date, date]:
        """Set payday day-of-month (1–31) and adjust the active period's planned end cleanly."""
        sd = normalize_salary_day(day)
        self.salary_day = sd
        if self.view_mode:
            self.save_config()
            return self.period_start, self.period_end, self.display_planned_next_payday

        today = date.today()
        cand1 = clamped_payday(today.year, today.month, sd)
        cand2 = add_months_payday(date(today.year, today.month, 1), 1, sd)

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

        # If currently on a calendar-month start (1st) and payday already passed this month,
        # align start to this month's payday if no non-recurring entries exist before it.
        if (
            sd > 1
            and self.period_start == date(today.year, today.month, 1)
            and cand1 <= today
        ):
            has_earlier = any(
                (parse_iso_date(str(e.get("date", ""))) or cand1) < cand1
                for e in self.entries
                if e.get("recurring_id") is None
            )
            if not has_earlier:
                new_start = cand1

        if new_end < new_start:
            new_next = add_months_payday(new_start, 1, sd)
            new_end = new_next - timedelta(days=1)

        self.period_start = new_start
        self.period_end = new_end
        self.display_planned_next_payday = new_next
        self.active_period_start = new_start.isoformat()
        self.active_period_end = new_end.isoformat()
        self.planned_next_payday = new_next.isoformat()
        self._period_bounds_cache[self.current_month] = (new_start, new_end)

        if self.work_hours_mode == "auto":
            self.work_hours_per_month = calc_auto_work_hours(self.get_workday_month())

        self.save_current_month()
        self.save_config()
        self.sync_recurring_bills_for_current_month()
        return new_start, new_end, new_next

    def preview_early_payday(self, early_date_str: str) -> Tuple[bool, Union[str, Dict[str, Any]]]:
        """Validate an early payday date and compute exact close/start bounds without mutating state."""
        if self.view_mode:
            return False, tr(self.language, "toast_save_blocked_view")
        early_dt = parse_iso_date((early_date_str or "").strip())
        if early_dt is None:
            return False, tr(self.language, "dlg_early_invalid_date")

        cur_start = self.period_start
        cur_next = self.display_planned_next_payday
        same_day_initial = bool(self.is_initial_period and early_dt == cur_start)
        if early_dt < cur_start or (early_dt == cur_start and not same_day_initial):
            return False, tr(self.language, "dlg_early_too_early", start=cur_start.isoformat())
        if early_dt > cur_next:
            return False, tr(self.language, "dlg_early_too_late", planned=cur_next.isoformat())

        new_start = early_dt
        if self.is_initial_period:
            cand_next = next_payday_after(early_dt, self.salary_day)
            if (cand_next - early_dt).days < 14:
                new_planned_next = add_months_payday(cand_next, 1, self.salary_day)
            else:
                new_planned_next = cand_next
        else:
            new_planned_next = add_months_payday(cur_next, 1, self.salary_day)
        new_end = new_planned_next - timedelta(days=1)

        if same_day_initial:
            close_end = cur_start
            moved_count = 0
            carryover = round(max(0.0, float(self.salary) + self.carryover - savings_set_aside(self.savings_entries, self.current_month)), 2)
            new_salary = round(self.default_salary, 2)
        else:
            close_end = early_dt - timedelta(days=1)
            moved_count = 0
            stay_spent = 0.0
            for e in self.entries:
                e_dt = parse_iso_date(str(e.get("date", "")))
                if e.get("recurring_id") is None and e_dt is not None and e_dt >= early_dt:
                    moved_count += 1
                else:
                    stay_spent += float(e.get("price", 0.0) or 0.0)
            stay_extra = 0.0
            for xi in self.extra_incomes:
                xi_dt = parse_iso_date(str(xi.get("date", "")))
                if xi_dt is not None and xi_dt >= early_dt:
                    moved_count += 1
                else:
                    stay_extra += max(0.0, float(xi.get("amount", 0.0) or 0.0))
            stay_spent += savings_set_aside(self.savings_entries, self.current_month)
            carryover = round(max(0.0, float(self.salary) + self.carryover + stay_extra - stay_spent), 2)
            new_salary = round(self.default_salary, 2)

        return True, {
            "early_date": early_dt,
            "close_end": close_end,
            "new_start": new_start,
            "new_end": new_end,
            "new_planned_next": new_planned_next,
            "old_range": format_period_label(cur_start, close_end, lang=self.language, compact=False),
            "new_range": format_period_label(new_start, new_end, lang=self.language, compact=False),
            "old_range_compact": format_period_label(cur_start, close_end, lang=self.language, compact=True),
            "new_range_compact": format_period_label(new_start, new_end, lang=self.language, compact=True),
            "moved_count": moved_count,
            "carryover": carryover,
            "new_salary": new_salary,
            "same_day_initial": same_day_initial,
        }

    @_transaction("continue")
    def trigger_early_payday(self, early_date_str: str) -> Tuple[bool, Union[str, Tuple[str, str]]]:
        """Close current period on (early_date - 1) and open the new period from early_date to (next_payday - 1)."""
        ok, info = self.preview_early_payday(early_date_str)
        if not ok or not isinstance(info, dict):
            return False, str(info)

        early_dt: date = info["early_date"]
        close_end: date = info["close_end"]
        new_start: date = info["new_start"]
        new_end: date = info["new_end"]
        new_planned_next: date = info["new_planned_next"]

        if info.get("same_day_initial"):
            old_key = self.current_month
            old_path = self.get_month_file_path(old_key)
            is_early = new_start.day != self.salary_day
            new_key = period_key_for_start(new_start, self.salary_day, is_early=is_early)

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
                self.work_hours_per_month = calc_auto_work_hours(self.get_workday_month())
            if new_key != old_key:
                self._period_bounds_cache.pop(old_key, None)
                self.store.staged[old_path] = None
            self._period_bounds_cache[new_key] = (new_start, new_end)
            self.save_current_month()
            self.save_config()
            self.sync_recurring_bills_for_current_month()
            return True, ("", info["new_range_compact"])

        # Move non-recurring expenses, resisted items, & extra incomes dated >= early_dt into the new period
        # so the closed period strictly ends on close_end with zero double-counting.
        stay_entries: List[Dict[str, Any]] = []
        moved_entries: List[Dict[str, Any]] = []
        for e in self.entries:
            e_dt = parse_iso_date(str(e.get("date", "")))
            if e.get("recurring_id") is None and e_dt is not None and e_dt >= early_dt:
                moved_entries.append(e)
            else:
                stay_entries.append(e)
        self.entries = stay_entries

        stay_extra_incomes: List[Dict[str, Any]] = []
        moved_extra_incomes: List[Dict[str, Any]] = []
        for xi in self.extra_incomes:
            xi_dt = parse_iso_date(str(xi.get("date", "")))
            if xi_dt is not None and xi_dt >= early_dt:
                moved_extra_incomes.append(xi)
            else:
                stay_extra_incomes.append(xi)
        self.extra_incomes = stay_extra_incomes

        stay_resisted: List[Dict[str, Any]] = []
        moved_resisted: List[Dict[str, Any]] = []
        for r in self.resisted:
            r_dt = parse_iso_date(str(r.get("date", "")))
            if r_dt is not None and r_dt >= early_dt:
                moved_resisted.append(r)
            else:
                stay_resisted.append(r)
        self.resisted = stay_resisted

        old_key = self.current_month
        is_early = early_dt < self.display_planned_next_payday
        new_key = period_key_for_start(new_start, self.salary_day, is_early=is_early)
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
        self.load_month(self.current_month)
        self.sync_recurring_bills_for_current_month()
        return True, (info["old_range_compact"], info["new_range_compact"])

    @_transaction("continue")
    def set_work_hours_mode(self, mode: str) -> float:
        """Switch monthly work hours between 'auto' (Mon-Fri * 8h) and 'manual'."""
        if self.view_mode or mode not in WORK_HOURS_MODES:
            return self.work_hours_per_month
        self.work_hours_mode = mode
        if mode == "auto":
            self.work_hours_per_month = calc_auto_work_hours(self.get_workday_month())
        else:
            self.work_hours_per_month = (
                self.default_work_hours if self.default_work_hours > 0 else WORK_HOURS_PER_MONTH
            )
        self.save_current_month()
        self.save_config()
        return self.work_hours_per_month

    @_transaction("continue")
    def set_work_hours(self, value: Optional[float]) -> float:
        """Set manual monthly work hours (0 < val <= 744). None resets to 168.0."""
        if self.view_mode:
            return self.work_hours_per_month
        hours = WORK_HOURS_PER_MONTH if value is None else _money(value)
        if hours <= 0 or hours > 744:
            raise ValueError("Work hours must be between 0 and 744")
        self.work_hours_mode = "manual"
        self.work_hours_per_month = hours
        self.default_work_hours = hours
        self.save_current_month()
        self.save_config()
        return hours

    @_transaction("continue")
    def set_want_limit(self, value: float):
        if self.view_mode:
            return
        self.want_limit = max(0.0, _money(value))
        self.default_want_limit = self.want_limit
        self.save_current_month()
        self.save_config()

    def quote_conversion(self, amount: float, symbol: str) -> Optional[Dict[str, Any]]:
        """Convert into the main currency and say which rate was used and how old it is.

        Blocks on the network when the cache is old: call it from a background thread.
        Returns {"amount", "rate", "ts", "stale"} or None if no rate is available.
        """
        import fx

        value = parse_amount(amount)
        main_iso, from_iso = fx.iso_code(self.currency), fx.iso_code(symbol)
        if from_iso == main_iso:
            return {"amount": round(value, 2), "rate": 1.0, "ts": 0.0, "stale": False}
        quote = fx.get_quote(main_iso, self.base_dir, url=self.fx_url or None)
        converted = fx.to_main(value, from_iso, main_iso, quote["rates"])
        if converted is None:
            return None
        return {"amount": converted, "rate": quote["rates"][from_iso], "ts": quote["ts"], "stale": quote["stale"]}

    def convert_to_main(self, amount: float, symbol: str) -> Optional[float]:
        """Convert with a current rate only (None if there is no rate or it is out of date)."""
        quote = self.quote_conversion(amount, symbol)
        return None if quote is None or quote["stale"] else quote["amount"]

    def has_financial_records(self) -> bool:
        """True once any amount exists that a currency change would silently relabel."""
        if any((self.salary, self.default_salary, self.carryover, self.want_limit, self.savings_goal)):
            return True
        if self.entries or self.extra_incomes or self.resisted or self.savings_entries or self.purchases:
            return True
        if self.recurring_bills or self.wishlist or any(t.get("amount") for t in self.todo_tasks):
            return True
        for key in self.list_available_months():
            try:
                data = self.store.read(self.get_month_file_path(key))
            except DamagedFile:
                return True
            if data and any(data.get(k) for k in ("entries", "extra_incomes", "resisted", "salary", "carryover")):
                return True
        return False

    def prefetch_rates(self) -> None:
        """Warm the rate cache (call from a background thread)."""
        import fx

        fx.get_rates(fx.iso_code(self.currency), self.base_dir, url=self.fx_url or None)

    @_transaction("continue")
    def set_currency(self, currency: str):
        if currency in CURRENCIES and currency != self.currency:
            if self.has_financial_records():
                raise BudgetError("currency_locked")
            self.currency = currency
            self.save_config()
            if not self.view_mode:
                self.save_current_month()

    @_transaction()
    def set_language(self, lang: str):
        self.language = normalize_lang(lang)
        self.save_config()

    @_transaction()
    def set_color_theme(
        self,
        theme_key: str,
        appearance_mode: Optional[str] = None,
        apply_default_appearance: bool = False,
    ):
        if theme_key not in COLOR_THEMES:
            theme_key = "classic"
        self.color_theme = theme_key
        if appearance_mode in APPEARANCE_MODES:
            self.theme_mode = appearance_mode
        elif apply_default_appearance:
            self.theme_mode = COLOR_THEMES[theme_key]["default_appearance"]
        self.save_config()

    @_transaction()
    def set_theme_mode(self, mode: str):
        if mode in APPEARANCE_MODES:
            self.theme_mode = mode
            self.save_config()

    @_transaction()
    def set_fx_url(self, url: str) -> str:
        """Choose where exchange rates come from; '' goes back to the default. Returns what was saved."""
        self.fx_url = _clean_fx_url(url)
        self.save_config()
        return self.fx_url

    @_transaction()
    def set_ui_scale(self, scale: float) -> float:
        target = normalize_ui_scale(scale)
        if abs(target - self.ui_scale) >= 1e-4:
            self.ui_scale = target
            self.save_config()
        return self.ui_scale

    @_transaction()
    def set_mindful_check(self, enabled: bool):
        self.mindful_check = bool(enabled)
        self.save_config()

    @_transaction()
    def set_recurring_bills_collapsed(self, collapsed: bool) -> bool:
        target = bool(collapsed)
        if target != self.recurring_bills_collapsed:
            self.recurring_bills_collapsed = target
            self.save_config()
        return self.recurring_bills_collapsed

    # --- Entry Mutations ---

    @_transaction("continue")
    def add_entry(self, entry_data: Dict[str, Any]) -> Dict[str, Any]:
        """Add an entry at index 0 of the current month (matching budget_app.py)."""
        if self.entries_locked:
            raise BudgetError("period_locked")
        new_entry: Dict[str, Any] = {
            "id": next_id(self.entries),
            "uid": uuid.uuid4().hex,
            "currency": self.currency,
            "date": entry_data.get("date", date.today().isoformat()),
            "description": entry_data.get("description", "").strip(),
            "category": entry_data.get("category", "Other"),
            "type": entry_data.get("type", "Everyday Expense"),
            "necessity": entry_data.get("necessity", "Essential"),
            "price": _money(entry_data.get("price", 0.0)),
            "comment": entry_data.get("comment", "").strip(),
        }
        if entry_data.get("orig_currency") and float(entry_data.get("orig_amount", 0) or 0) > 0:
            # Foreign-currency purchase: "price" is already converted to the main currency.
            new_entry["orig_currency"] = str(entry_data["orig_currency"])
            new_entry["orig_amount"] = _money(entry_data["orig_amount"])
            for key in ("fx_rate", "fx_ts"):
                if entry_data.get(key):
                    new_entry[key] = parse_amount(entry_data[key]) if key == "fx_rate" else float(entry_data[key])
        if entry_data.get("recurring_id") is not None:
            new_entry["recurring_id"] = entry_data["recurring_id"]
            new_entry["paid"] = bool(entry_data.get("paid", False))
            new_entry["recurring_group"] = str(entry_data.get("recurring_group", "") or "").strip()
        if self.get_project(entry_data.get("project")) is not None:
            new_entry["project"] = entry_data["project"]
        self.entries.insert(0, new_entry)
        self.save_current_month()
        return new_entry

    @_transaction("abort")
    def update_entry(self, entry_id: int, entry_data: Dict[str, Any]) -> bool:
        """Update an existing entry."""
        if self.entries_locked:
            raise BudgetError("period_locked")
        for item in self.entries:
            if item.get("id") == entry_id:
                item["date"] = entry_data.get("date", item["date"])
                item["description"] = entry_data.get("description", item["description"]).strip()
                item["category"] = entry_data.get("category", item["category"])
                item["type"] = entry_data.get("type", item["type"])
                item["necessity"] = entry_data.get("necessity", item["necessity"])
                new_price = _money(entry_data.get("price", entry_amount(item)))
                if new_price != entry_amount(item):
                    item.pop("orig_currency", None)  # price edited in main currency: foreign note is stale
                    item.pop("orig_amount", None)
                    item.pop("fx_rate", None)
                    item.pop("fx_ts", None)
                if item.get("part_of"):
                    item["linked_price"], item["price"] = new_price, 0.0  # still inside the bigger purchase
                else:
                    item["price"] = new_price
                item["comment"] = entry_data.get("comment", item.get("comment", "")).strip()
                if "project" in entry_data:
                    if self.get_project(entry_data["project"]) is not None:
                        item["project"] = entry_data["project"]
                    else:
                        item.pop("project", None)
                self.save_current_month()
                return True
        return False

    @_transaction("abort")
    def delete_entry(self, entry_id: int) -> Optional[Dict[str, Any]]:
        """Delete an entry. If it was a recurring entry, mark its recurring_id dismissed for this month."""
        if self.entries_locked:
            raise BudgetError("period_locked")
        target = next((e for e in self.entries if e.get("id") == entry_id), None)
        if not target:
            return None
        rec_id = target.get("recurring_id")
        if rec_id is not None and rec_id not in self.dismissed_recurring_ids:
            self.dismissed_recurring_ids.append(rec_id)
        for child in self.linked_children(target):
            self._unlink(child)  # they count on their own again
        self.entries = [e for e in self.entries if e.get("id") != entry_id]
        self.save_current_month()
        return target

    # --- A purchase counted inside a bigger one ---

    def linked_children(self, entry: Dict[str, Any]) -> List[Dict[str, Any]]:
        uid = entry.get("uid")
        return [e for e in self.entries if uid and e.get("part_of") == uid]

    def linked_parent(self, entry: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        uid = entry.get("part_of")
        return next((e for e in self.entries if uid and e.get("uid") == uid), None)

    def _fits_inside(self, small: Dict[str, Any], big: Dict[str, Any]) -> bool:
        """Both are one-off purchases, ``big`` is not inside another one and ``small`` holds nothing
        itself, and what is left of ``big`` covers it."""
        if small is big or small.get("recurring_id") is not None or big.get("recurring_id") is not None:
            return False
        if small.get("part_of") or big.get("part_of") or self.linked_children(small):
            return False
        used = sum(entry_amount(e) for e in self.linked_children(big))
        return 0 < float(small.get("price", 0) or 0) <= float(big.get("price", 0) or 0) - used + 0.005

    def link_candidates(self, entry_id: int) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """(purchases that could be inside this one, purchases this one could be inside), newest first."""
        entry = next((e for e in self.entries if e.get("id") == entry_id), None)
        if entry is None:
            return [], []
        newest = sorted(self.entries, key=lambda e: e.get("date", ""), reverse=True)
        return ([e for e in newest if self._fits_inside(e, entry)], [e for e in newest if self._fits_inside(entry, e)])

    @_transaction("abort")
    def link_entry(self, entry_id: int, into_id: int) -> bool:
        """Count a purchase inside a bigger one: its amount comes back to the balance."""
        small = next((e for e in self.entries if e.get("id") == entry_id), None)
        big = next((e for e in self.entries if e.get("id") == into_id), None)
        if self.view_mode or small is None or big is None or not self._fits_inside(small, big):
            return False
        small["part_of"] = big.setdefault("uid", uuid.uuid4().hex)
        small["linked_price"], small["price"] = small["price"], 0.0
        self.save_current_month()
        return True

    @staticmethod
    def _unlink(entry: Dict[str, Any]) -> None:
        entry["price"] = _money(entry.pop("linked_price", entry.get("price", 0.0)))
        entry.pop("part_of", None)

    @_transaction("abort")
    def unlink_entry(self, entry_id: int) -> bool:
        entry = next((e for e in self.entries if e.get("id") == entry_id), None)
        if self.view_mode or entry is None or not entry.get("part_of"):
            return False
        self._unlink(entry)
        self.save_current_month()
        return True

    @_transaction("abort")
    def toggle_recurring_entry_paid(self, entry_id: int) -> Optional[Dict[str, Any]]:
        """Toggle the paid flag on a recurring bill entry."""
        if self.view_mode:
            return None
        target = next((e for e in self.entries if e.get("id") == entry_id), None)
        if not target or target.get("recurring_id") is None:
            return None
        target["paid"] = not bool(target.get("paid", False))
        if target["paid"]:
            target["paid_date"] = date.today().isoformat()
        else:
            target.pop("paid_date", None)
        self.save_current_month()
        # Keep a linked to-do task in step with its bill entry.
        bill = next((b for b in self.recurring_bills if b.get("id") == target.get("recurring_id")), None)
        if bill is not None and bill.get("todo_id") is not None:
            bill["paid"] = bool(target["paid"])
            task = self._todo_by_id(bill["todo_id"])
            if task is not None:
                task["done"] = bool(target["paid"])
                task["done_date"] = date.today().isoformat() if task["done"] else ""
            self.save_config()
        return target

    # --- Recurring Bills & Auto-Sync ---

    def sync_recurring_bills_for_current_month(self, force_restore_dismissed: bool = False) -> int:
        """Auto-sync active recurring bills into current month's entries (matching budget_app.py)."""
        if self.view_mode or self.damaged:
            return 0
        return self._sync_recurring_bills(force_restore_dismissed)

    @_transaction()
    def _sync_recurring_bills(self, force_restore_dismissed: bool) -> int:
        if force_restore_dismissed:
            self.dismissed_recurring_ids = []

        existing_by_rec: Dict[int, Dict[str, Any]] = {}
        for entry in self.entries:
            rid = entry.get("recurring_id")
            if rid is not None and rid not in existing_by_rec:
                existing_by_rec[rid] = entry

        added = 0
        changed = False
        for bill in self.recurring_bills:
            bid = bill.get("id")
            if bid is None:
                continue
            if not is_recurring_bill_active(bill, self.current_month, self.period_start, self.period_end):
                continue
            if bid in self.dismissed_recurring_ids:
                continue

            b_date = billing_date_for_month(bill.get("start_date", ""), self.current_month, self.period_start, self.period_end, bill_months(bill))
            b_price = round(float(bill.get("price", 0.0)), 2)
            b_desc = bill.get("description", "")
            b_cat = bill.get("category", "Housing")
            b_nec = bill.get("necessity", "Essential")
            b_comm = bill.get("comment", "")
            b_group = str(bill.get("group", "") or "").strip()

            if bid in existing_by_rec:
                entry = existing_by_rec[bid]
                updates = {
                    "description": b_desc,
                    "price": b_price,
                    "category": b_cat,
                    "necessity": b_nec,
                    "comment": b_comm,
                    "date": b_date,
                    "recurring_group": b_group,
                }
                if bill.get("todo_id") is not None:
                    updates["paid"] = bool(bill.get("paid", False))
                    updates["todo_id"] = bill["todo_id"]
                for k, v in updates.items():
                    if entry.get(k) != v:
                        entry[k] = v
                        changed = True
                if "paid" not in entry:
                    entry["paid"] = False
                    changed = True
            else:
                new_entry = {
                    "id": next_id(self.entries),
                    "date": b_date,
                    "description": b_desc,
                    "category": b_cat,
                    "type": "Monthly Bill",
                    "necessity": b_nec,
                    "price": b_price,
                    "comment": b_comm,
                    "recurring_id": bid,
                    "recurring_group": b_group,
                    "paid": bool(bill.get("paid", False)) if bill.get("todo_id") is not None else False,
                }
                if bill.get("todo_id") is not None:
                    new_entry["todo_id"] = bill["todo_id"]
                self.entries.insert(0, new_entry)
                existing_by_rec[bid] = new_entry
                added += 1
                changed = True

        if changed or force_restore_dismissed:
            self.save_current_month()
        return added

    @_transaction("continue")
    def add_recurring_bill(self, bill_data: Dict[str, Any]) -> Dict[str, Any]:
        grp = str(bill_data.get("group", "") or "").strip()
        if grp == UNGROUPED_REC_GROUP_KEY:
            grp = ""
        if grp and grp not in self.recurring_groups:
            self.recurring_groups.append(grp)
        bill = {
            "id": next_id(self.recurring_bills),
            "description": bill_data.get("description", "").strip(),
            "price": _money(bill_data.get("price", 0.0)),
            "currency": self.currency,
            "category": bill_data.get("category", "Housing"),
            "necessity": bill_data.get("necessity", "Essential"),
            "start_date": bill_data.get("start_date", date.today().isoformat()).strip(),
            "end_date": bill_data.get("end_date", "").strip(),
            "comment": bill_data.get("comment", "").strip(),
            "group": grp,
            "months": bill_months(bill_data),
        }
        self.recurring_bills.insert(0, bill)
        self.save_config()
        self.sync_recurring_bills_for_current_month()
        return bill

    @_transaction("continue")
    def update_recurring_bill(self, bill_id: int, bill_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        target = next((b for b in self.recurring_bills if b.get("id") == bill_id), None)
        if not target:
            return None
        target["description"] = bill_data.get("description", target["description"]).strip()
        target["price"] = _money(bill_data.get("price", target["price"]))
        target["category"] = bill_data.get("category", target["category"])
        target["necessity"] = bill_data.get("necessity", target["necessity"])
        target["start_date"] = bill_data.get("start_date", target["start_date"]).strip()
        target["end_date"] = bill_data.get("end_date", "").strip()
        target["comment"] = bill_data.get("comment", "").strip()
        if "months" in bill_data:
            target["months"] = bill_months(bill_data)
        if "group" in bill_data:
            grp = str(bill_data.get("group", "") or "").strip()
            if grp == UNGROUPED_REC_GROUP_KEY:
                grp = ""
            target["group"] = grp
            if grp and grp not in self.recurring_groups:
                self.recurring_groups.append(grp)

        if not self.view_mode and not is_recurring_bill_active(target, self.current_month, self.period_start, self.period_end):
            before = len(self.entries)
            self.entries = [e for e in self.entries if e.get("recurring_id") != bill_id]
            if len(self.entries) != before:
                self.save_current_month()

        self.save_config()
        self.sync_recurring_bills_for_current_month()
        return target

    def has_recurring_entry_in_month(self, bill_id: int) -> bool:
        return any(e.get("recurring_id") == bill_id for e in self.entries)

    @_transaction("continue")
    def delete_recurring_bill(self, bill_id: int, remove_from_month: bool = False) -> Optional[Dict[str, Any]]:
        target = next((b for b in self.recurring_bills if b.get("id") == bill_id), None)
        if not target:
            return None
        self.recurring_bills = [b for b in self.recurring_bills if b.get("id") != bill_id]
        self.save_config()
        if remove_from_month and not self.view_mode:
            before = len(self.entries)
            self.entries = [e for e in self.entries if e.get("recurring_id") != bill_id]
            if len(self.entries) != before:
                self.save_current_month()
        return target

    def is_bill_logged_this_month(self, bill_id: int) -> bool:
        return self.has_recurring_entry_in_month(bill_id)

    @_transaction("continue")
    def log_recurring_bill_to_month(self, bill_id: int) -> Optional[Dict[str, Any]]:
        bill = next((b for b in self.recurring_bills if b.get("id") == bill_id), None)
        if not bill or self.view_mode:
            return None
        if bill_id in self.dismissed_recurring_ids:
            self.dismissed_recurring_ids = [x for x in self.dismissed_recurring_ids if x != bill_id]
        b_date = billing_date_for_month(bill.get("start_date", ""), self.active_display_month, self.period_start, self.period_end, bill_months(bill))
        return self.add_entry({
            "date": b_date,
            "description": bill.get("description", ""),
            "category": bill.get("category", "Housing"),
            "type": "Monthly Bill",
            "necessity": bill.get("necessity", "Essential"),
            "price": bill.get("price", 0.0),
            "comment": bill.get("comment", ""),
            "recurring_id": bill["id"],
            "recurring_group": str(bill.get("group", "") or "").strip(),
            "paid": False,
        })

    # --- To-Do List (plain tasks, spend-on-completion tasks, dated payments) ---

    @property
    def visible_recurring_bills(self) -> List[Dict[str, Any]]:
        """Recurring bills the user manages directly (excludes payments owned by a to-do task)."""
        return [b for b in self.recurring_bills if b.get("todo_id") is None]

    def _todo_by_id(self, task_id: Any) -> Optional[Dict[str, Any]]:
        return next((t for t in self.todo_tasks if t.get("id") == task_id), None)

    def _todo_bill(self, task: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        bid = task.get("bill_id")
        if bid is None:
            return None
        return next((b for b in self.recurring_bills if b.get("id") == bid), None)

    @staticmethod
    def _clean_todo_money(data: Dict[str, Any]) -> Tuple[float, str, str]:
        """Return (amount, pay_mode, due_date). The pay mode is derived, never chosen by the user:

        - no amount            -> plain task (an optional due date is just a deadline)
        - amount, no due date  -> spent when the task is completed
        - amount + due date    -> dated payment, handled as a one-time bill ("Upcoming Dues")
        """
        try:
            amount = max(0.0, _money(data.get("amount", 0.0) or 0.0))
        except (TypeError, ValueError) as err:
            raise BudgetError("invalid_amount") from err
        due = clean_todo_due(data.get("due_date"))
        if amount <= 0:
            return 0.0, TODO_PAY_NONE, due
        return amount, (TODO_PAY_SCHEDULED if due else TODO_PAY_ON_COMPLETE), due

    def _migrate_todo_modes(self) -> None:
        """Bring open tasks created before the 'derived mode' rule in line with it (idempotent)."""
        if self.view_mode:
            return
        for task in self.todo_tasks:
            if task.get("done") or float(task.get("amount", 0.0) or 0.0) <= 0:
                continue
            want = TODO_PAY_SCHEDULED if task.get("due_date") else TODO_PAY_ON_COMPLETE
            if task.get("pay_mode") != want:
                task["pay_mode"] = want
                self._sync_todo_bill(task)

    def _task_entry(self, task: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """The expense this task created, if it is still here. Ids are reused, so match the uid."""
        uid = task.get("entry_uid")
        return next((e for e in self.entries if uid and e.get("uid") == uid), None)

    def _migrate_todo_links(self) -> None:
        """Give old task -> expense links a stable uid, only where the expense is clearly the same."""
        if self.view_mode:
            return
        changed = False
        for task in self.todo_tasks:
            if not task.get("entry_id") or task.get("entry_uid") or task.get("entry_month") != self.current_month:
                continue
            entry = next((e for e in self.entries if e.get("id") == task["entry_id"]), None)
            if (
                entry is not None
                and entry.get("category") == TODO_CATEGORY
                and entry.get("recurring_id") is None
                and entry.get("description") == str(task.get("title", "")).strip()
                and abs(float(entry.get("price", 0.0)) - float(task.get("amount", 0.0) or 0.0)) < 0.005
            ):
                entry.setdefault("uid", uuid.uuid4().hex)
                task["entry_uid"] = entry["uid"]
            else:
                task["entry_id"] = None
                task["entry_month"] = ""
            changed = True
        if changed:
            self.save_current_month()
            self.save_config()

    def _sync_todo_bill(self, task: Dict[str, Any]) -> None:
        """Create/update/remove the one-time bill that backs a scheduled task."""
        bill = self._todo_bill(task)
        if task["pay_mode"] != TODO_PAY_SCHEDULED:
            if bill is not None:
                self.delete_recurring_bill(bill["id"], remove_from_month=True)
            task["bill_id"] = None
            return
        payload = {
            "description": task["title"],
            "price": task["amount"],
            "category": TODO_CATEGORY,
            "necessity": "Essential",
            "start_date": task.get("start_date") or task["due_date"],  # a trip is paid for before it starts
            "end_date": task.get("start_date") or task["due_date"],
            "comment": task.get("note", ""),
        }
        if bill is None:
            bill = self.add_recurring_bill(payload)
            bill["todo_id"] = task["id"]
            task["bill_id"] = bill["id"]
        else:
            self.update_recurring_bill(bill["id"], payload)
        bill["paid"] = bool(task.get("done", False))
        self.save_config()
        self.sync_recurring_bills_for_current_month()

    @_transaction("continue")
    def add_todo(self, data: Dict[str, Any]) -> Dict[str, Any]:
        title = str(data.get("title", "") or "").strip()
        if not title:
            raise ValueError("A task needs a title.")
        amount, mode, due = self._clean_todo_money(data)
        notify_date, notify_time = clean_notify(data)
        start_date = clean_start(data.get("start_date"), due)
        task: Dict[str, Any] = {
            "id": next_id(self.todo_tasks),
            "title": title,
            "note": str(data.get("note", "") or "").strip(),
            "done": False,
            "created": date.today().isoformat(),
            "done_date": "",
            "amount": amount,
            "pay_mode": mode,
            "due_date": due,
            "start_date": start_date,
            "notify_date": notify_date,
            "notify_time": notify_time,
            "bill_id": None,
            "entry_id": None,
            "entry_month": "",
            "folder": self._register_todo_folder(data.get("folder", "")),
            "subtasks": clean_subtasks(data.get("subtasks")),
            "photos": clean_photos(data.get("photos")),
        }
        if data.get("category") in CATEGORIES:
            task["category"] = data["category"]  # where its expense goes instead of "Tasks"
        self.todo_tasks.insert(0, task)
        self._sync_todo_bill(task)
        self.save_config()
        return task

    # --- Pictures on tasks: files in task_photos, only their names live in the task ---

    @property
    def photo_dir(self) -> str:
        return os.path.join(self.base_dir, PHOTO_DIR)

    def photo_path(self, name: str) -> str:
        """Where a picture is kept; "" for anything that is not a plain picture name."""
        return os.path.join(self.photo_dir, name) if _PHOTO_NAME.match(str(name)) else ""

    def save_task_photo(self, raw: bytes) -> Optional[str]:
        """Shrink and keep a picked picture; its file name, or None when it is not a picture. It belongs to no
        task yet: the task that is saved with this name owns it from then on."""
        shrunk = shrink_photo(bytes(raw))
        if shrunk is None:
            return None
        data, ext = shrunk
        name = f"{uuid.uuid4().hex[:16]}.{ext}"
        path = self.photo_path(name)
        os.makedirs(self.photo_dir, exist_ok=True)
        tmp = f"{path}.tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
        return name

    def delete_photo_files(self, names: Any) -> None:
        """Remove picture files; one that is already gone is no error."""
        for name in clean_photos(names):
            try:
                os.remove(self.photo_path(name))
            except OSError:
                pass

    def sweep_task_photos(self) -> int:
        """Remove picture files no task points to (left by a task that went elsewhere, or a sheet closed without
        saving). Run once at start-up, never while a sheet may hold pictures not yet saved. Returns how many."""
        try:
            files = os.listdir(self.photo_dir)
        except OSError:
            return 0
        used = {n for task in self.todo_tasks for n in clean_photos(task.get("photos"))}
        gone = [n for n in files if _PHOTO_NAME.match(n) and n not in used]
        self.delete_photo_files(gone)
        for n in files:  # half-written files of a crashed save
            if n.endswith(".tmp"):
                try:
                    os.remove(os.path.join(self.photo_dir, n))
                except OSError:
                    pass
        return len(gone)

    @staticmethod
    def _start_for(task: Dict[str, Any], data: Dict[str, Any]) -> str:
        """The start date to keep: the one given, else the old one while there is still an end date."""
        if "start_date" in data:
            return clean_start(data["start_date"], task["due_date"])
        return clean_start(task.get("start_date", ""), task["due_date"]) if task["due_date"] else ""

    @_transaction("continue")
    def update_todo(self, task_id: int, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        task = self._todo_by_id(task_id)
        if task is None or self.view_mode:
            return None
        title = str(data.get("title", task["title"]) or "").strip()
        if not title:
            raise ValueError("A task needs a title.")
        if "notify_date" in data:
            task["notify_date"], task["notify_time"] = clean_notify(data)
        task["title"] = title
        task["note"] = str(data.get("note", task.get("note", "")) or "").strip()
        removed = 0.0  # price of the priced child tasks taken away by this edit
        if "subtasks" in data:
            subtasks = clean_subtasks(data["subtasks"])
            kept = {sub["id"] for sub in subtasks}
            removed = sum(float(sub.get("price", 0) or 0) for sub in task.get("subtasks", []) if sub["id"] not in kept)
            task["subtasks"] = subtasks
        dropped: List[str] = []
        if "photos" in data:
            kept_photos = clean_photos(data["photos"])
            dropped = [n for n in clean_photos(task.get("photos")) if n not in kept_photos]
            task["photos"] = kept_photos
        if "folder" in data:
            task["folder"] = self._register_todo_folder(data["folder"])
        # Money settings are locked once a task is done (the payment already happened / was marked paid).
        if not task.get("done"):
            amount = float(data.get("amount", 0) or 0)
            if removed and abs(amount - float(task.get("amount", 0) or 0)) < 0.005:
                data = {**data, "amount": max(0.0, _money(amount - removed))}  # the total was not retyped
            amount, mode, due = self._clean_todo_money(data)
            task["amount"], task["pay_mode"], task["due_date"] = amount, mode, due
            task["start_date"] = self._start_for(task, data)
        elif task.get("pay_mode") != TODO_PAY_SCHEDULED:
            task["due_date"] = clean_todo_due(data.get("due_date", task.get("due_date", "")))
            task["start_date"] = self._start_for(task, data)
        self._sync_todo_bill(task)
        self.save_config()
        self.delete_photo_files(dropped)  # the saved task no longer points at them
        return task

    @_transaction("continue")
    def snooze_todo(self, task_id: int, day: str, clock: str) -> bool:
        """Remind about an open task on another day. Its dates and money stay as they are."""
        task = self._todo_by_id(task_id)
        if task is None or self.view_mode:
            return False
        task["notify_date"], task["notify_time"] = clean_notify({"notify_date": day, "notify_time": clock})
        self.save_config()
        return True

    @_transaction("continue")
    def move_todo_to_folder(self, task_id: int, folder: str) -> Optional[Dict[str, Any]]:
        """Put a task at the end of ``folder`` ("" = no folder), also when it had no folder before."""
        return self._place_todo(task_id, None, folder)

    @_transaction("continue")
    def place_todo(self, task_id: int, target_id: int) -> Optional[Dict[str, Any]]:
        """Drop an open task onto another one: it takes that task's place in the list (and its folder)."""
        return self._place_todo(task_id, target_id, None)

    def _todo_display_order(self) -> List[Dict[str, Any]]:
        """Open tasks in the order the list shows them (folder by folder when there are folders)."""
        open_t = self.todo_sections()[0]
        if not self.todo_folders:
            return open_t
        return [t for _name, items in self.todo_folder_buckets(open_t) for t in items]

    def todo_drop_side(self, task_id: int, target_id: int) -> Optional[str]:
        """Where a task dropped on ``target_id`` lands: "after" when it moves down inside the same folder,
        otherwise "before". None when the drop would do nothing (onto itself, or not an open task)."""
        seq = self._todo_display_order()
        pos = {t["id"]: i for i, t in enumerate(seq)}
        if task_id == target_id or task_id not in pos or target_id not in pos:
            return None
        task, target = seq[pos[task_id]], seq[pos[target_id]]
        same = (task.get("folder") or "") == (target.get("folder") or "")
        return "after" if same and pos[task_id] < pos[target_id] else "before"

    def _place_todo(self, task_id: int, target_id: Optional[int], folder: Optional[str]) -> Optional[Dict[str, Any]]:
        task = self._todo_by_id(task_id)
        if task is None or self.view_mode or task.get("done"):
            return None
        side = None
        if target_id is not None:
            side = self.todo_drop_side(task_id, target_id)
            if side is None:
                return None
            folder = str(self._todo_by_id(target_id).get("folder") or "")
        seq = self._todo_display_order()
        task["folder"] = self._register_todo_folder(folder or "")
        rest = [t for t in seq if t["id"] != task_id]
        if target_id is not None:
            at = next(i for i, t in enumerate(rest) if t["id"] == target_id)
            at += 1 if side == "after" else 0
        else:
            same = [i for i, t in enumerate(rest) if (t.get("folder") or "") == task["folder"]]
            at = same[-1] + 1 if same else len(rest)
        rest.insert(at, task)
        for i, t in enumerate(rest):
            t["order"] = i
        self.save_config()
        return task

    @_transaction("continue")
    def move_todo_to_day(self, task_id: int, day: date) -> Optional[Dict[str, Any]]:
        """Give an open task a date. A multi-day task starts that day and keeps its length; its
        notification date moves by the same number of days."""
        task = self._todo_by_id(task_id)
        if task is None or self.view_mode or task.get("done"):
            return None
        due = parse_iso_date(str(task.get("due_date") or ""))
        start = parse_iso_date(str(task.get("start_date") or "")) if due else None
        first = start or due
        if first == day:
            return None
        task["due_date"] = (day + (due - first) if due else day).isoformat()
        if start:
            task["start_date"] = day.isoformat()
        notify = parse_iso_date(str(task.get("notify_date") or ""))
        if notify and first:
            task["notify_date"] = (notify + (day - first)).isoformat()
        self._sync_todo_bill(task)
        self.save_config()
        return task

    @_transaction("continue")
    def move_todo_to_today(self, task_id: int, today: Optional[date] = None) -> Optional[Dict[str, Any]]:
        """Put an overdue open task on today. A multi-day task starts today and keeps its length; its
        notification date moves by the same number of days."""
        task = self._todo_by_id(task_id)
        today = today or date.today()
        due = parse_iso_date(str(task.get("due_date") or "")) if task else None
        if task is None or self.view_mode or task.get("done") or due is None or due >= today:
            return None
        start = parse_iso_date(str(task.get("start_date") or ""))
        shift = today - (start or due)
        task["due_date"] = (due + shift).isoformat()
        if start:
            task["start_date"] = (start + shift).isoformat()
        notify = parse_iso_date(str(task.get("notify_date") or ""))
        if notify:
            task["notify_date"] = (notify + shift).isoformat()
        self._sync_todo_bill(task)
        self.save_config()
        return task

    @_transaction("continue")
    def toggle_todo(self, task_id: int) -> Optional[Dict[str, Any]]:
        """Complete / re-open a task. Returns {'task', 'done', 'charged', 'refunded', 'entry_kept'}."""
        task = self._todo_by_id(task_id)
        if task is None or self.view_mode:
            return None
        new_done = not bool(task.get("done", False))
        amount = float(task.get("amount", 0.0) or 0.0)
        result = {"task": task, "done": new_done, "charged": 0.0, "refunded": 0.0, "entry_kept": False}
        mode = task.get("pay_mode", TODO_PAY_NONE)
        if mode == TODO_PAY_ON_COMPLETE:
            if new_done:
                if not task.get("entry_id"):
                    entry = self.add_entry({
                        "date": date.today().isoformat(),
                        "description": task["title"],
                        "category": task.get("category") or TODO_CATEGORY,
                        "type": "Everyday Expense",
                        "necessity": "Essential",
                        "price": amount,
                        "comment": task.get("note", ""),
                    })
                    task["entry_id"] = entry["id"]
                    task["entry_uid"] = entry["uid"]
                    task["entry_month"] = self.current_month
                    result["charged"] = amount
            elif task.get("entry_id"):
                entry = self._task_entry(task)
                if entry is not None:
                    self.delete_entry(entry["id"])
                    result["refunded"] = float(entry.get("price", amount))
                elif task.get("entry_month") != self.current_month:
                    result["entry_kept"] = True  # charged in another period; leave that history alone
                if not result["entry_kept"]:
                    task["entry_id"] = None
                    task["entry_uid"] = None
                    task["entry_month"] = ""
        elif mode == TODO_PAY_SCHEDULED:
            bill = self._todo_bill(task)
            if bill is not None:
                bill["paid"] = new_done
            changed = False
            for e in self.entries:
                if task.get("bill_id") is not None and e.get("recurring_id") == task["bill_id"]:
                    e["paid"] = new_done
                    if new_done:
                        e["paid_date"] = date.today().isoformat()
                    else:
                        e.pop("paid_date", None)
                    changed = True
            if changed:
                self.save_current_month()
        task["done"] = new_done
        task["done_date"] = date.today().isoformat() if new_done else ""
        self.save_config()
        return result

    @_transaction("continue")
    def toggle_subtask(self, task_id: int, sub_id: int) -> Optional[Dict[str, Any]]:
        """Tick or untick one child task. The task itself is only done when it is ticked itself."""
        task = self._todo_by_id(task_id)
        if task is None or self.view_mode:
            return None
        sub = next((x for x in task.get("subtasks", []) if x.get("id") == sub_id), None)
        if sub is None:
            return None
        sub["done"] = not bool(sub.get("done"))
        self.save_config()
        return sub

    @_transaction("continue")
    def delete_todo(self, task_id: int) -> Optional[Dict[str, Any]]:
        task = self._todo_by_id(task_id)
        if task is None or self.view_mode:
            return None
        if task.get("bill_id") is not None:
            # Unpaid scheduled payment disappears from this period; a paid one stays as history.
            self.delete_recurring_bill(task["bill_id"], remove_from_month=not task.get("done"))
        self.todo_tasks = [t for t in self.todo_tasks if t.get("id") != task_id]
        self.save_config()
        self.delete_photo_files(task.get("photos"))  # after the task is saved away: its pictures go with it
        return task

    # --- To-Do folders & collapsible panels ---

    def _register_todo_folder(self, name: Any) -> str:
        """Return the canonical folder name for ``name``, creating the folder if it is new."""
        clean = str(name or "").strip()
        if not clean:
            return ""
        for folder in self.todo_folders:
            if folder.lower() == clean.lower():
                return folder
        self.todo_folders.append(clean)
        return clean

    @_transaction()
    def add_todo_folder(self, name: str) -> bool:
        before = len(self.todo_folders)
        self._register_todo_folder(name)
        if len(self.todo_folders) == before:
            return False
        self.save_config()
        return True

    @_transaction()
    def rename_todo_folder(self, old: str, new: str) -> bool:
        new = str(new or "").strip()
        if old not in self.todo_folders or not new:
            return False
        if any(f.lower() == new.lower() and f != old for f in self.todo_folders):
            return False
        self.todo_folders = [new if f == old else f for f in self.todo_folders]
        self._move_folder_color("todo", old, new)
        self.collapsed_todo_folders = [new if f == old else f for f in self.collapsed_todo_folders]
        for task in self.todo_tasks:
            if task.get("folder") == old:
                task["folder"] = new
        self.save_config()
        return True

    @_transaction()
    def move_todo_folder(self, name: str, step: int) -> bool:
        """Move a folder ``step`` places along (negative: towards the front). False when it cannot move."""
        if name not in self.todo_folders:
            return False
        at = self.todo_folders.index(name)
        to = at + step
        if not 0 <= to < len(self.todo_folders) or to == at:
            return False
        self.todo_folders.insert(to, self.todo_folders.pop(at))
        self.save_config()
        return True

    @_transaction()
    def delete_todo_folder(self, name: str) -> bool:
        """Remove the folder; its tasks are kept, outside any folder."""
        if name not in self.todo_folders:
            return False
        self.todo_folders = [f for f in self.todo_folders if f != name]
        self._move_folder_color("todo", name, None)
        self.collapsed_todo_folders = [f for f in self.collapsed_todo_folders if f != name]
        for task in self.todo_tasks:
            if task.get("folder") == name:
                task["folder"] = ""
        self.save_config()
        return True

    @_transaction()
    def toggle_todo_folder_collapsed(self, name: str) -> bool:
        if name in self.collapsed_todo_folders:
            self.collapsed_todo_folders = [f for f in self.collapsed_todo_folders if f != name]
        else:
            self.collapsed_todo_folders = self.collapsed_todo_folders + [name]
        self.save_config()
        return name in self.collapsed_todo_folders

    def todo_folder_buckets(self, tasks: List[Dict[str, Any]]) -> List[Tuple[str, List[Dict[str, Any]]]]:
        """[(folder, tasks)] in folder order (empty folders included), then ("", unfiled tasks)."""
        buckets = [(f, [t for t in tasks if t.get("folder") == f]) for f in self.todo_folders]
        loose = [t for t in tasks if t.get("folder") not in self.todo_folders]
        return buckets + ([("", loose)] if loose else [])

    @_transaction()
    def toggle_panel(self, name: str) -> bool:
        """Show or hide an optional panel; returns True when it is now visible."""
        if name in self.hidden_panels:
            self.hidden_panels = [p for p in self.hidden_panels if p != name]
        else:
            self.hidden_panels = self.hidden_panels + [name]
        self.save_config()
        return name not in self.hidden_panels

    @_transaction()
    def set_tx_side_view(self, view: str):
        self.tx_side_view = "categories" if view == "categories" else "calendar"
        self.save_config()

    @_transaction()
    def set_spend_mode(self, mode: str):
        self.spend_mode = "weekly" if mode == "weekly" else "daily"
        self.save_config()

    @_transaction()
    def set_hold_planned(self, on: bool):
        self.hold_planned = bool(on)
        self.save_config()

    @_transaction()
    def set_reminders(self, on: bool):
        self.reminders_on = bool(on)
        self.save_config()

    @_transaction()
    def set_reminder_time(self, value: str):
        self.reminder_time = clock_time(value)
        self.save_config()

    @_transaction()
    def set_category_limits(self, limits: Dict[str, float]):
        """Monthly spending limit per category; zero or empty removes one."""
        clean = {c: _money(v) for c, v in limits.items() if c in CATEGORIES}
        self.category_limits = {c: v for c, v in clean.items() if v > 0}
        self.save_config()

    def bill_entry_paid(self, bill_id: int) -> bool:
        """Is this recurring bill's payment in the displayed period marked paid?"""
        return any(e.get("recurring_id") == bill_id and e.get("paid") for e in self.entries)

    def spend_by_day(self) -> Dict[str, float]:
        """ISO date -> total spent in the displayed period."""
        out: Dict[str, float] = {}
        for entry in self.entries:
            day = entry_day(entry)
            out[day] = round(out.get(day, 0.0) + float(entry.get("price", 0.0) or 0.0), 2)
        return out

    def spend_by_category(self) -> List[Tuple[str, float]]:
        """(category, total) of the displayed period, largest first."""
        out: Dict[str, float] = {}
        for entry in self.entries:
            cat = str(entry.get("category", "Other"))
            out[cat] = round(out.get(cat, 0.0) + float(entry.get("price", 0.0) or 0.0), 2)
        return sorted(out.items(), key=lambda kv: kv[1], reverse=True)

    def folder_color(self, kind: str, name: str) -> str:
        """Chosen colour of a folder, "" if none. ``kind`` is "rec" or "todo"."""
        return self.folder_colors.get(f"{kind}:{name}", "")

    @_transaction()
    def set_folder_color(self, kind: str, name: str, color: str):
        self._move_folder_color(kind, name, None)
        if name and color:
            self.folder_colors = {**self.folder_colors, f"{kind}:{name}": color}
        self.save_config()

    def folder_emoji(self, kind: str, name: str) -> str:
        """Emoji chosen for a folder, "" for the standard folder icon."""
        return self.folder_emojis.get(f"{kind}:{name}", "")

    @_transaction()
    def set_folder_emoji(self, kind: str, name: str, emoji: str):
        emojis = dict(self.folder_emojis)
        emojis.pop(f"{kind}:{name}", None)
        if name and emoji.strip():
            emojis[f"{kind}:{name}"] = emoji.strip()
        self.folder_emojis = emojis
        self.save_config()

    def _move_folder_color(self, kind: str, old: str, new: Optional[str]) -> None:
        """Carry a folder's colour and emoji over on rename; drop them when ``new`` is None."""
        for attr in ("folder_colors", "folder_emojis"):
            values = dict(getattr(self, attr))
            value = values.pop(f"{kind}:{old}", "")
            if value and new:
                values[f"{kind}:{new}"] = value
            setattr(self, attr, values)

    def todo_sections(self) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """(open, done). Open: in the order the user arranged them; without one, dated payments first
        (soonest due), then newest. Done: most recent first."""
        open_t = [t for t in self.todo_tasks if not t.get("done")]
        done_t = [t for t in self.todo_tasks if t.get("done")]
        open_t.sort(key=lambda t: (0, t.get("due_date", "")) if t.get("pay_mode") == TODO_PAY_SCHEDULED else (1, ""))
        # Once the user has rearranged tasks, their order wins; tasks added since stay on top.
        open_t.sort(key=lambda t: (0, 0) if t.get("order") is None else (1, int(t["order"])))
        done_t.sort(key=lambda t: t.get("done_date", ""), reverse=True)
        return open_t, done_t

    def todo_tasks_by_date(self) -> Dict[str, List[Dict[str, Any]]]:
        """Tasks by ISO date, a multi-day task on each of its days (open first, then done; alphabetical)."""
        out: Dict[str, List[Dict[str, Any]]] = {}
        for t in self.todo_tasks:
            for day in days_of(t):
                out.setdefault(day.isoformat(), []).append(t)
        for lst in out.values():
            lst.sort(key=lambda t: (bool(t.get("done")), str(t.get("title", "")).lower()))
        return out

    @staticmethod
    def is_todo_overdue(task: Dict[str, Any], today: Optional[date] = None) -> bool:
        due = parse_iso_date(str(task.get("due_date") or ""))
        return bool(due and not task.get("done") and due < (today or date.today()))

    def todo_pending_total(self) -> float:
        """Money still to be paid by open tasks."""
        return round(sum(float(t.get("amount", 0.0) or 0.0) for t in self.todo_tasks if not t.get("done")), 2)

    # --- Recurring Bill Folders / Groups ---

    def get_entry_recurring_group(self, entry: Dict[str, Any]) -> str:
        """Resolve the folder name for a recurring transaction entry (live bill lookup with archived fallback)."""
        rid = entry.get("recurring_id")
        if rid is not None:
            for bill in self.recurring_bills:
                if bill.get("id") == rid:
                    return str(bill.get("group", "") or "").strip()
        grp = str(entry.get("recurring_group", "") or "").strip()
        return "" if grp == UNGROUPED_REC_GROUP_KEY else grp

    def is_recurring_group_collapsed(self, group_key: str) -> bool:
        return group_key in self.collapsed_recurring_groups

    @_transaction()
    def toggle_recurring_group_collapsed(self, group_key: str) -> bool:
        """Toggle collapsed state for a recurring bill folder and persist in config."""
        if not group_key:
            group_key = UNGROUPED_REC_GROUP_KEY
        if group_key in self.collapsed_recurring_groups:
            self.collapsed_recurring_groups = [g for g in self.collapsed_recurring_groups if g != group_key]
            collapsed = False
        else:
            self.collapsed_recurring_groups.append(group_key)
            collapsed = True
        self.save_config()
        return collapsed

    def count_bills_in_group(self, name: str) -> int:
        return sum(1 for b in self.recurring_bills if str(b.get("group", "") or "").strip() == name)

    @_transaction()
    def add_recurring_group(self, name: str) -> bool:
        clean = str(name or "").strip()
        if not clean or clean == UNGROUPED_REC_GROUP_KEY:
            return False
        if any(g.lower() == clean.lower() for g in self.recurring_groups):
            return False
        self.recurring_groups.append(clean)
        self.save_config()
        return True

    @_transaction()
    def rename_recurring_group(self, old_name: str, new_name: str) -> bool:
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

        self.recurring_groups = [new_clean if g == old_clean else g for g in self.recurring_groups]
        self._move_folder_color("rec", old_clean, new_clean)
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
        return True

    @_transaction()
    def delete_recurring_group(self, name: str) -> bool:
        clean = str(name or "").strip()
        if not clean or clean not in self.recurring_groups:
            return False
        self.recurring_groups = [g for g in self.recurring_groups if g != clean]
        self._move_folder_color("rec", clean, None)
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
        return True

    def bucket_recurring_items(
        self,
        items: List[Dict[str, Any]],
        is_entries: bool = True,
    ) -> Tuple[bool, List[Tuple[str, str, List[Dict[str, Any]]]]]:
        """Group recurring entries or bill definitions by folder in configured order.

        Returns (has_named_groups, buckets) where each bucket is (group_key, group_name, items_list).
        For ungrouped items, group_key == UNGROUPED_REC_GROUP_KEY and group_name == "".
        """
        by_group: Dict[str, List[Dict[str, Any]]] = {}
        extra_order: List[str] = []
        has_named = False
        for item in items:
            grp = (
                self.get_entry_recurring_group(item)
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

        buckets: List[Tuple[str, str, List[Dict[str, Any]]]] = []
        for g in self.recurring_groups:
            if g in by_group:
                buckets.append((g, g, by_group[g]))
        for g in extra_order:
            if g in by_group:
                buckets.append((g, g, by_group[g]))
        if "" in by_group:
            buckets.append((UNGROUPED_REC_GROUP_KEY, "", by_group[""]))
        return True, buckets

    # --- Projects: a label that gathers purchases from any period ---

    def get_project(self, project_id: Any) -> Optional[Dict[str, Any]]:
        if not isinstance(project_id, int) or isinstance(project_id, bool):
            return None
        return next((p for p in self.projects if p.get("id") == project_id), None)

    def project_is_default(self, project: Dict[str, Any], today: Optional[date] = None) -> bool:
        """New purchases start with the project chosen only while it is switched on and today is
        inside its optional dates."""
        if not project.get("active") or project.get("closed"):
            return False
        today = today or date.today()
        start, end = parse_iso_date(str(project.get("start", "") or "")), parse_iso_date(str(project.get("end", "") or ""))
        return (start is None or today >= start) and (end is None or today <= end)

    def default_project_id(self, today: Optional[date] = None) -> Optional[int]:
        return next((p["id"] for p in self.projects if self.project_is_default(p, today)), None)

    @staticmethod
    def _project_dates(start: Any, end: Any) -> Tuple[str, str]:
        s, e = parse_iso_date(str(start or "")), parse_iso_date(str(end or ""))
        if s is not None and e is not None and e < s:
            s, e = e, s
        return (s.isoformat() if s else ""), (e.isoformat() if e else "")

    @_transaction()
    def add_project(self, name: str, start: str = "", end: str = "") -> Optional[Dict[str, Any]]:
        """A new project, switched off. A name that already exists gives that project back."""
        name = " ".join(str(name or "").split())[:40]
        if not name:
            return None
        same = next((p for p in self.projects if p["name"].casefold() == name.casefold()), None)
        if same is not None:
            return same
        s, e = self._project_dates(start, end)
        project = {"id": next_id(self.projects), "name": name, "active": False, "closed": False, "start": s, "end": e}
        self.projects.append(project)
        self.save_config()
        return project

    @_transaction()
    def update_project(self, project_id: int, **fields: Any) -> Optional[Dict[str, Any]]:
        """Change name, active, start, end or closed. Only one project at a time is the default.
        A closed project is kept as it is until it is reactivated."""
        target = self.get_project(project_id)
        if target is None:
            return None
        if "closed" in fields:
            target["closed"] = bool(fields["closed"])
            if target["closed"]:
                target["active"] = False  # finished: never the default again
        if target.get("closed"):
            self.save_config()
            return target
        if "name" in fields:
            name = " ".join(str(fields["name"] or "").split())[:40]
            if name and not any(p is not target and p["name"].casefold() == name.casefold() for p in self.projects):
                target["name"] = name
        if "start" in fields or "end" in fields:
            target["start"], target["end"] = self._project_dates(
                fields.get("start", target.get("start", "")), fields.get("end", target.get("end", ""))
            )
        if "active" in fields:
            target["active"] = bool(fields["active"])
            if target["active"]:
                for other in self.projects:
                    if other is not target:
                        other["active"] = False
        self.save_config()
        return target

    @_transaction()
    def set_project_share(self, project_id: int, share: Optional[Dict[str, str]]) -> None:
        """Mark a project as shared with other accounts, or (None) as this account's own again."""
        target = self.get_project(project_id)
        if target is None:
            return
        if share:
            target["share"] = dict(share)
        else:
            target.pop("share", None)
        self.save_config()

    UNDO_LISTS = ("entries", "extra_incomes", "resisted", "recurring_bills", "todo_tasks", "savings_entries", "wishlist")

    def undo_point(self) -> Dict[str, Any]:
        """The records a delete can touch, as they are now. Take one before and one after, then ``undo``."""
        point: Dict[str, Any] = {name: copy.deepcopy(getattr(self, name)) for name in self.UNDO_LISTS}
        point["dismissed"] = list(self.dismissed_recurring_ids)
        point["period"] = (self.current_month, self.active_display_month)
        return point

    @_transaction("abort")
    def undo(self, before: Dict[str, Any], after: Dict[str, Any]) -> bool:
        """Put back what changed between the two points; anything changed since stays as it is."""
        if before["period"] != (self.current_month, self.active_display_month) or self.entries_locked:
            return False
        for name in self.UNDO_LISTS:
            records = list(getattr(self, name))
            then = {r.get("id"): r for r in after[name]}
            for place, old in enumerate(before[name]):
                key = old.get("id")
                here = next((i for i, r in enumerate(records) if r.get("id") == key), None)
                if key not in then and here is None:
                    records.insert(min(place, len(records)), copy.deepcopy(old))
                elif key in then and then[key] != old and here is not None and records[here] == then[key]:
                    records[here] = copy.deepcopy(old)
            setattr(self, name, records)
        added = set(after["dismissed"]) - set(before["dismissed"])
        self.dismissed_recurring_ids = [x for x in self.dismissed_recurring_ids if x not in added]
        self.save_config()
        self.save_current_month()
        return True

    def history_hints(self) -> Dict[str, Tuple[str, str]]:
        """Description (lower case) -> category and need/want of the newest purchase called that."""
        hints: Dict[str, Tuple[str, str]] = {}
        newest: Dict[str, str] = {}
        for key in self.list_available_months():
            items = self.entries
            if key != self.active_display_month:
                try:
                    data = self.store.read(self.get_month_file_path(key))
                except DamagedFile:
                    continue
                items = data.get("entries", []) if isinstance(data, dict) else []
            for e in items:
                if not isinstance(e, dict) or e.get("recurring_id") is not None:
                    continue
                word, day = str(e.get("description", "")).strip().casefold(), str(e.get("date", ""))
                if word and day >= newest.get(word, ""):
                    newest[word] = day
                    hints[word] = (str(e.get("category", "Other")), str(e.get("necessity", "Essential")))
        return hints

    @_transaction("abort")
    def settle_debt(self, key: str, paying: bool, amount: float, description: str, category: str = "Other") -> bool:
        """Enter a repaid share once: an expense for the one paying, extra income for the one paid back.
        The record's id comes from ``key``, so two devices that both enter it make the same one."""
        if self.view_mode or key in self.settled_debts:
            return False
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        number, uid = 10**9 + int(digest[:10], 16), "debt-" + digest[:27]
        today = date.today()
        day = (today if self.period_start <= today <= self.period_end else self.period_start).isoformat()
        records = self.entries if paying else self.extra_incomes
        if _money(amount) > 0 and not any(r.get("uid") == uid for r in records):
            record = {"id": number, "uid": uid, "currency": self.currency, "date": day}
            if paying:
                records.insert(0, {**record, "description": description, "category": category,
                                   "type": "Everyday Expense", "necessity": "Essential",
                                   "price": _money(amount), "comment": ""})
            else:
                records.append({**record, "amount": _money(amount), "tag": "Refund", "comment": description})
            self.save_current_month()
        self.settled_debts.append(key)
        self.save_config()
        return True

    def project_entries(self, project_id: int) -> List[Dict[str, Any]]:
        """Every purchase with this project from all periods, newest first. ``editable`` is true
        only for the period that is open for changes."""
        out: List[Dict[str, Any]] = []
        for key in self.list_available_months():
            if key == self.active_display_month:
                items = self.entries
            else:
                try:
                    data = self.store.read(self.get_month_file_path(key))
                except DamagedFile:
                    continue
                items = data.get("entries", []) if isinstance(data, dict) else []
            editable = key == self.current_month and not self.view_mode
            out += [
                {"month": key, "entry": e, "editable": editable}
                for e in items if isinstance(e, dict) and e.get("project") == project_id
            ]
        out.sort(key=lambda r: (str(r["entry"].get("date", "")), r["entry"].get("id") or 0), reverse=True)
        return out

    def project_summary(self, project_id: int) -> Dict[str, Any]:
        """Total, number of purchases, first/last date and the total per category."""
        rows = self.project_entries(project_id)
        by_cat: Dict[str, float] = {}
        total = 0.0
        for r in rows:
            amount = entry_amount(r["entry"])
            total += amount
            cat = str(r["entry"].get("category", "Other"))
            by_cat[cat] = by_cat.get(cat, 0.0) + amount
        dates = sorted(str(r["entry"].get("date", "")) for r in rows if r["entry"].get("date"))
        return {
            "count": len(rows),
            "total": round(total, 2),
            "first": dates[0] if dates else "",
            "last": dates[-1] if dates else "",
            "by_category": sorted(((c, round(v, 2)) for c, v in by_cat.items()), key=lambda kv: -kv[1]),
        }

    @_transaction()
    def delete_project(self, project_id: int) -> bool:
        """Only a project without purchases can go: purchases in past periods keep its number."""
        target = self.get_project(project_id)
        if target is None or target.get("share") or self.project_entries(project_id):  # leave a shared one first
            return False
        self.projects = [p for p in self.projects if p.get("id") != project_id]
        self.save_config()
        return True

    # --- Presets CRUD ---

    @_transaction()
    def add_preset(self, preset_data: Dict[str, Any]) -> Dict[str, Any]:
        label = (preset_data.get("label") or "").strip()
        desc = (preset_data.get("description") or "").strip()
        if not label:
            label = desc
        if not desc:
            desc = label
        preset = {
            "id": next_id(self.presets),
            "label": label,
            "description": desc,
            "price": _money(preset_data.get("price", 0.0) or 0.0),
            "category": preset_data.get("category", "Other"),
            "type": preset_data.get("type", "Everyday Expense"),
            "necessity": preset_data.get("necessity", "Unnecessary"),
        }
        self.presets.append(preset)
        self.save_config()
        return preset

    @_transaction()
    def update_preset(self, preset_id: int, preset_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        target = next((p for p in self.presets if p.get("id") == preset_id), None)
        if not target:
            return None
        label = (preset_data.get("label") or "").strip()
        desc = (preset_data.get("description") or "").strip()
        if not label:
            label = desc
        if not desc:
            desc = label
        target["label"] = label
        target["description"] = desc
        target["price"] = _money(preset_data.get("price", 0.0) or 0.0)
        target["category"] = preset_data.get("category", target.get("category", "Other"))
        target["type"] = preset_data.get("type", target.get("type", "Everyday Expense"))
        target["necessity"] = preset_data.get("necessity", target.get("necessity", "Unnecessary"))
        self.save_config()
        return target

    @_transaction()
    def delete_preset(self, preset_id: int) -> bool:
        before = len(self.presets)
        self.presets = [p for p in self.presets if p.get("id") != preset_id]
        if len(self.presets) != before:
            self.save_config()
            return True
        return False

    @_transaction()
    def restore_default_presets(self):
        self.presets = copy.deepcopy(DEFAULT_PRESETS)
        self.save_config()

    @_transaction()
    def save_form_as_preset(self, desc: str, price: float, category: str, entry_type: str, necessity: str) -> Dict[str, Any]:
        return self.add_preset({
            "label": f"⭐ {desc.strip()[:20]}",
            "description": desc.strip(),
            "price": max(0.0, _money(price)),
            "category": category,
            "type": entry_type,
            "necessity": necessity,
        })

    # --- Wishlist & Resisted ---

    @_transaction("continue")
    def add_wishlist_item(self, item_data: Dict[str, Any]) -> Dict[str, Any]:
        item = {
            "id": next_id(self.wishlist),
            "description": item_data.get("description", "").strip(),
            "price": _money(item_data.get("price", 0.0)),
            "currency": self.currency,
            "category": item_data.get("category", "Shopping"),
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "cooldown_hours": int(item_data.get("cooldown_hours", 48)),
        }
        self.wishlist.insert(0, item)
        self.save_config()
        return item

    @_transaction()
    def delete_wishlist_item(self, item_id: int) -> bool:
        before = len(self.wishlist)
        self.wishlist = [w for w in self.wishlist if w.get("id") != item_id]
        if len(self.wishlist) != before:
            self.save_config()
            return True
        return False

    @_transaction("continue")
    def log_resisted_impulse(
        self,
        description: str,
        price: float,
        category: str = "Shopping",
        wishlist_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Record an avoided impulse purchase (inserted at index 0, matching budget_app.py)."""
        res_item = {
            "id": next_id(self.resisted),
            "date": date.today().isoformat(),
            "description": description.strip(),
            "category": category,
            "price": _money(price),
            "currency": self.currency,
        }
        self.resisted.insert(0, res_item)
        if wishlist_id is not None:
            self.delete_wishlist_item(wishlist_id)
        self.save_current_month()
        return res_item

    @_transaction("abort")
    def delete_resisted_item(self, resisted_id: int) -> bool:
        before = len(self.resisted)
        self.resisted = [r for r in self.resisted if r.get("id") != resisted_id]
        if len(self.resisted) != before:
            self.save_current_month()
            return True
        return False

    # --- Additional / Side Income (stored separately per period, added to period totals) ---

    def get_extra_income_total(self) -> float:
        return sum_extra_incomes(self.extra_incomes)

    def get_effective_income(self) -> float:
        return round(float(self.salary) + self.carryover + self.get_extra_income_total(), 2)

    @_transaction()
    def set_extra_income_collapsed(self, collapsed: bool):
        self.extra_income_collapsed = bool(collapsed)
        self.save_config()

    @_transaction()
    def set_dues_collapsed(self, collapsed: bool):
        self.dues_collapsed = bool(collapsed)
        self.save_config()

    @_transaction()
    def set_todo_strip_collapsed(self, collapsed: bool):
        self.todo_strip_collapsed = bool(collapsed)
        self.save_config()

    @_transaction("continue")
    def add_extra_income(
        self,
        amount: float,
        tag: str = "Side Income",
        comment: str = "",
        entry_date: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        if self.entries_locked:
            return None
        amt = _money(amount)
        if amt <= 0:
            return None
        c_tag = canon_income_tag(str(tag or "Side Income").strip())
        if c_tag not in INCOME_TAGS:
            c_tag = "Side Income"
        d_str = str(entry_date or "").strip()
        if parse_iso_date(d_str) is None:
            today = date.today()
            if self.period_start <= today <= self.period_end:
                d_str = today.isoformat()
            else:
                d_str = self.period_start.isoformat()
        item: Dict[str, Any] = {
            "id": next_id(self.extra_incomes),
            "date": d_str,
            "amount": amt,
            "tag": c_tag,
            "comment": str(comment or "").strip(),
            "currency": self.currency,
        }
        self.extra_incomes.append(item)
        self.save_current_month()
        return item

    @_transaction("abort")
    def update_extra_income(
        self,
        item_id: int,
        amount: float,
        tag: str = "Side Income",
        comment: str = "",
        entry_date: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        if self.entries_locked:
            return None
        amt = _money(amount)
        if amt <= 0:
            return None
        c_tag = canon_income_tag(str(tag or "Side Income").strip())
        if c_tag not in INCOME_TAGS:
            c_tag = "Side Income"
        for item in self.extra_incomes:
            if item.get("id") == item_id:
                item["amount"] = amt
                item["tag"] = c_tag
                item["comment"] = str(comment or "").strip()
                d_str = str(entry_date or "").strip()
                if parse_iso_date(d_str) is not None:
                    item["date"] = d_str
                self.save_current_month()
                return item
        return None

    @_transaction("abort")
    def delete_extra_income(self, item_id: int) -> Optional[Dict[str, Any]]:
        if self.entries_locked:
            return None
        for idx, item in enumerate(self.extra_incomes):
            if item.get("id") == item_id:
                removed = self.extra_incomes.pop(idx)
                self.save_current_month()
                return removed
        return None

    # --- Exact Formulas (synced with budget_app.py) ---

    def balance_curve(self, today: Optional[date] = None) -> Dict[str, Any]:
        """Day-by-day balance for the displayed period (see `compute_balance_curve`)."""
        return compute_balance_curve(
            self.period_start,
            self.period_end,
            float(self.salary) + float(self.carryover) - self.get_set_aside(),
            self.entries,
            self.extra_incomes,
            today,
        )

    def get_set_aside(self) -> float:
        """What the displayed period has moved from its balance into savings."""
        return savings_set_aside(self.savings_entries, self.active_display_month if self.view_mode else self.current_month)

    def calculate_daily_budget(self, exclude_entry_id: Optional[int] = None) -> Dict[str, Any]:
        """Exact daily budget calculation matching budget_app.py:_calculate_daily_budget."""
        bills_total = 0.0
        other_total = 0.0
        seen_rec_ids = set()

        for e in self.entries:
            if exclude_entry_id is not None and e.get("id") == exclude_entry_id:
                continue
            price = float(e.get("price", 0.0))
            rid = e.get("recurring_id")
            if rid is not None:
                seen_rec_ids.add(rid)
            if e.get("type") == "Monthly Bill" or rid is not None:
                bills_total += price
            else:
                other_total += price

        if not self.view_mode:
            for bill in self.recurring_bills:
                bid = bill.get("id")
                if bid is None or bid in seen_rec_ids or bid in self.dismissed_recurring_ids:
                    continue
                if is_recurring_bill_active(bill, self.current_month, self.period_start, self.period_end):
                    bills_total += round(float(bill.get("price", 0.0)), 2)

        total_committed = bills_total + other_total
        eff_income = self.get_effective_income()
        remaining = eff_income - total_committed - self.get_set_aside()

        if self.view_mode:
            days_left = max(1, (self.period_end - self.period_start).days + 1)
        else:
            today = date.today()
            eff_today = max(today, self.period_start)
            days_left = max(1, (self.period_end - eff_today).days + 1)

        # Optionally hold back what planned purchases still need this period
        held = 0.0
        if self.hold_planned and not self.view_mode:
            held = round(sum(self.purchase_plan(x)["due_now"] for x in self.purchases if not x.get("done")), 2)
        spendable = max(0.0, remaining - held) if held > 0 else remaining
        daily_budget = (spendable / days_left) if eff_income > 0 else 0.0
        # Today's share as it stood at the start of the day, and what has been bought since. Bills are
        # planned money, so only the everyday purchases dated today count.
        spent_today = 0.0
        if not self.view_mode:
            today_iso = date.today().isoformat()
            spent_today = round(sum(
                float(e.get("price", 0.0)) for e in self.entries
                if e.get("id") != exclude_entry_id and e.get("type") != "Monthly Bill"
                and e.get("recurring_id") is None and str(e.get("date", ""))[:10] == today_iso
            ), 2)
        daily_start = ((spendable + spent_today) / days_left) if eff_income > 0 else None
        # Days of this period on which the everyday purchases went past that day's share. The share is worked
        # out again from the entries: what was spendable before that day's purchases, over the days left then.
        over_days: set = set()
        days_over = None
        week = None
        weeks_over = None
        if not self.view_mode and eff_income > 0:
            bought: Dict[date, float] = {}
            for e in self.entries:
                if e.get("id") == exclude_entry_id or e.get("type") == "Monthly Bill" or e.get("recurring_id") is not None:
                    continue
                try:
                    day = date.fromisoformat(str(e.get("date", ""))[:10])
                except ValueError:
                    continue
                if self.period_start <= day <= date.today():
                    bought[day] = bought.get(day, 0.0) + float(e.get("price", 0.0))
            since = 0.0
            for day in sorted(bought, reverse=True):
                since += bought[day]
                share = (spendable + since) / max(1, (self.period_end - day).days + 1)
                if bought[day] > share + 0.005:
                    over_days.add(day.isoformat())
            days_over = len(over_days)

            # The week (Monday to Sunday, cut off by the period): its share is the money left at the week's start,
            # spread over the days left then, times the days this week has in the period. A short first or last
            # week gets its fair share that way, with nothing to merge.
            def week_span(day: date) -> Tuple[date, date]:
                monday = day - timedelta(days=day.weekday())
                return max(monday, self.period_start), min(monday + timedelta(days=6), self.period_end)

            def week_share(first: date, last: date, bought_since: float) -> float:
                left_then = spendable + bought_since
                return left_then / max(1, (self.period_end - first).days + 1) * ((last - first).days + 1)

            first, last = week_span(max(date.today(), self.period_start))
            spent_week = round(sum(v for d, v in bought.items() if d >= first), 2)
            budget = week_share(first, last, spent_week)
            week = {"start": first, "end": last, "days": (last - first).days + 1, "budget": budget,
                    "spent": spent_week, "left": budget - spent_week}
            by_week: Dict[date, float] = {}
            for d, v in bought.items():
                by_week[week_span(d)[0]] = by_week.get(week_span(d)[0], 0.0) + v
            since = 0.0
            weeks_over = 0
            for first_day in sorted(by_week, reverse=True):
                since += by_week[first_day]
                if by_week[first_day] > week_share(first_day, week_span(first_day)[1], since) + 0.005:
                    weeks_over += 1
        return {
            "week": week,
            "weeks_over": weeks_over,
            "over_days": over_days,
            "days_over": days_over,
            "spent_today": spent_today,
            "daily_start": daily_start,
            "held": held,
            "bills_total": bills_total,
            "other_total": other_total,
            "total_committed": total_committed,
            "remaining": remaining,
            "days_left": days_left,
            "daily_budget": daily_budget,
        }

    # --- Standalone Savings Vault (carries over across all periods) ---

    def get_savings_balance(self) -> float:
        total = 0.0
        for item in self.savings_entries:
            amt = float(item.get("amount", 0.0) or 0.0)
            if item.get("type") == "withdraw":
                total -= amt
            else:
                total += amt
        return round(total, 2)

    @_transaction("continue")
    def add_savings_entry(
        self,
        entry_type: str,
        amount: float,
        date_str: str = "",
        note: str = "",
        source: str = "General",
        from_balance: bool = True,
        purchase_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        amt = _money(amount)
        if amt <= 0:
            raise ValueError("Savings amount must be positive")
        etype = "withdraw" if str(entry_type).lower() == "withdraw" else "deposit"
        if etype == "withdraw":
            bal = self.get_savings_balance()
            if amt > bal + 1e-6:
                raise ValueError("Insufficient savings balance")
        d_clean = str(date_str or "").strip()
        if parse_iso_date(d_clean) is None:
            d_clean = date.today().isoformat()
        src = str(source or "General").strip()
        if src not in SAVINGS_SOURCES:
            src = "General"
        item = {
            "id": next_id(self.savings_entries),
            "date": d_clean,
            "type": etype,
            "amount": amt,
            "source": src,
            "note": str(note or "").strip(),
            "period_key": self.current_month,
            "currency": self.currency,
        }
        if from_balance:
            item["from_balance"] = True
        if purchase_id is not None:
            item["purchase_id"] = purchase_id
        self.savings_entries.append(item)
        self.save_config()
        return item

    # --- Planned purchases: money set aside for them is part of total savings ---

    def purchase_plan(self, item: Dict[str, Any], today: Optional[date] = None) -> Dict[str, Any]:
        """What is still missing and how much that is per payday left before the due date."""
        today = today or date.today()
        remaining = max(0.0, round(float(item.get("price", 0.0)) - float(item.get("saved", 0.0)), 2))
        due = parse_iso_date(item.get("due_date", ""))
        paydays = 0
        if due is not None:
            year, month = today.year, today.month
            while (year, month) <= (due.year, due.month):
                payday = date(year, month, min(max(1, self.salary_day), calendar.monthrange(year, month)[1]))
                if today < payday <= due:
                    paydays += 1
                year, month = (year + 1, 1) if month == 12 else (year, month + 1)
        months = max(1, paydays)
        # The monthly amount is fixed from what was missing when this period began
        added = float(item.get("added", {}).get(self.current_month, 0.0))
        per_month = math.ceil((remaining + added) / months * 100 - 1e-6) / 100
        due_now = max(0.0, round(per_month - added, 2)) if remaining > 0 else 0.0
        if added > per_month + 0.005:  # paid ahead: spread what is left over the later paydays
            per_month = math.ceil(remaining / max(1, months - 1) * 100 - 1e-6) / 100
        elif 0 < added < per_month - 0.005:  # a smaller deposit: show what later months will need
            per_month = math.ceil(remaining / max(1, months - 1) * 100 - 1e-6) / 100
        return {
            "remaining": remaining,
            "months": months,
            "per_month": per_month if remaining > 0 else 0.0,
            "due_now": min(due_now, remaining),
            "month_done": remaining > 0 and added > 0 and due_now <= 0,
            "overdue": due is not None and due < today and remaining > 0,
        }

    def preview_deposit(self, item: Dict[str, Any], amount: float) -> Dict[str, Any]:
        """For a deposit below this month's amount: what is still missing now, and the later monthly
        amount if it is left at that (`later_months` is 0 when this is the last month)."""
        plan = self.purchase_plan(item)
        later_months = plan["months"] - 1
        left = max(0.0, round(plan["remaining"] - amount, 2))
        return {
            "short": max(0.0, round(plan["due_now"] - amount, 2)),
            "later_months": later_months,
            "later_per_month": math.ceil(left / max(1, later_months) * 100 - 1e-6) / 100,
        }

    def _purchase(self, purchase_id: int) -> Optional[Dict[str, Any]]:
        return next((x for x in self.purchases if x.get("id") == purchase_id), None)

    @_transaction("continue")
    def add_purchase(
        self, name: str, price: float, due_date: str, set_aside: float = 0.0, emoji: str = ""
    ) -> Dict[str, Any]:
        have = _money(set_aside)
        claimed = sum(float(x.get("saved", 0.0)) for x in self.purchases if not x.get("done"))
        shortfall = round(have - max(0.0, self.get_savings_balance() - claimed), 2)
        item = {
            "id": next_id(self.purchases),
            "name": name.strip(),
            "emoji": emoji,
            "price": _money(price),
            "due_date": due_date,
            "saved": have,
            "done": False,
        }
        if shortfall > 0:  # money that savings does not hold yet
            self.add_savings_entry("deposit", shortfall, note=item["name"], purchase_id=item["id"])
        self.purchases.append(item)
        self.save_config()
        return item

    @_transaction("continue")
    def update_purchase(self, purchase_id: int, name: str, price: float, due_date: str, emoji: str = ""):
        item = self._purchase(purchase_id)
        if item:
            item.update(name=name.strip(), emoji=emoji, price=_money(price), due_date=due_date)
            self.save_config()

    @_transaction("continue")
    def fund_purchase(self, purchase_id: int, amount: float):
        item = self._purchase(purchase_id)
        if item:
            self.add_savings_entry("deposit", amount, note=item["name"], purchase_id=purchase_id)
            item = self._purchase(purchase_id)
            item["saved"] = round(float(item.get("saved", 0.0)) + _money(amount), 2)
            added = item.setdefault("added", {})
            added[self.current_month] = round(added.get(self.current_month, 0.0) + _money(amount), 2)
            self.save_config()

    def purchase_payment(self, item: Dict[str, Any]) -> Dict[str, float]:
        """Figures for buying it now: what is missing, and the least this month's budget must cover."""
        price = _money(item.get("price", 0.0))
        saved = float(item.get("saved", 0.0))
        balance = self.get_savings_balance()
        claimed = sum(float(x.get("saved", 0.0)) for x in self.purchases if not x.get("done") and x is not item)
        return {
            "price": price,
            "missing": max(0.0, round(price - saved, 2)),
            "savings": balance,
            "others": round(claimed, 2),
            "min_from_budget": max(0.0, round(price - balance, 2)),
        }

    @_transaction("continue")
    def complete_purchase(self, purchase_id: int, from_budget: float = 0.0):
        """The item was bought. The price comes out of savings, apart from `from_budget`, which this
        month's remaining balance covers. Neither part is counted as spending."""
        item = self._purchase(purchase_id)
        if not item or item.get("done"):
            return
        price = _money(item.get("price", 0.0))
        extra = min(_money(from_budget), price)
        if self.get_savings_balance() + extra < price - 0.005:
            raise ValueError("Insufficient savings balance")
        if extra > 0:  # passes through savings, so it lowers the remaining balance
            self.add_savings_entry("deposit", extra, note=item["name"])
        # The money pays for the item, so it does not return to the spendable balance
        self.add_savings_entry("withdraw", price, note=self._purchase(purchase_id)["name"], from_balance=False)
        self._purchase(purchase_id)["done"] = True
        self.save_config()

    @_transaction("continue")
    def delete_purchase(self, purchase_id: int):
        """Forget the plan; any money set aside stays in savings."""
        self.purchases = [x for x in self.purchases if x.get("id") != purchase_id]
        self.save_config()

    @_transaction("continue")
    def delete_savings_entry(self, entry_id: int) -> Optional[Dict[str, Any]]:
        removed = None
        remaining = []
        for item in self.savings_entries:
            if item.get("id") == entry_id and removed is None:
                removed = item
            else:
                remaining.append(item)
        if removed is not None:
            self.savings_entries = remaining
            plan = self._purchase(removed.get("purchase_id"))
            if plan and not plan.get("done") and removed.get("type") == "deposit":
                amount = float(removed.get("amount", 0.0))
                plan["saved"] = round(max(0.0, float(plan.get("saved", 0.0)) - amount), 2)
                key = removed.get("period_key", "")
                added = plan.get("added", {})
                if key in added:
                    added[key] = round(max(0.0, added[key] - amount), 2)
            self.save_config()
        return removed

    @_transaction("continue")
    def set_savings_goal(self, goal: float):
        self.savings_goal = max(0.0, _money(goal or 0.0))
        self.save_config()

    @_transaction()
    def set_savings_projection_prefs(
        self,
        apy: Optional[float] = None,
        years: Optional[int] = None,
        extra: Optional[float] = None,
    ):
        changed = False
        if apy is not None:
            new_apy = max(0.0, min(50.0, _money(apy)))
            if abs(new_apy - self.savings_apy) > 1e-6:
                self.savings_apy = new_apy
                changed = True
        if years is not None:
            yr = int(years)
            if yr in SAVINGS_HORIZONS and yr != self.savings_proj_years:
                self.savings_proj_years = yr
                changed = True
        if extra is not None:
            new_ex = max(0.0, _money(extra))
            if abs(new_ex - self.savings_proj_extra) > 1e-6:
                self.savings_proj_extra = new_ex
                changed = True
        if changed:
            self.save_config()

    def _past_essential_average(self) -> float:
        """Average Essential spending of up to three last full periods; 0.0 if there are none."""
        try:
            names = os.listdir(self.monthly_dir)
        except OSError:
            return 0.0
        keys = sorted((m.group(1) for m in map(MONTH_FILE_RE.match, names) if m), reverse=True)
        totals: List[float] = []
        for key in keys:
            if key >= self.current_month:
                continue
            try:
                data = self.store.read(self.get_month_file_path(key)) or {}
                if data.get("is_initial_period"):  # starts mid-month, so it would pull the average down
                    continue
                total = sum(
                    float(e.get("price", 0.0) or 0.0)
                    for e in data.get("entries", [])
                    if e.get("necessity", "Essential") == "Essential"
                )
            except (DamagedFile, OSError, TypeError, ValueError, AttributeError):
                continue
            if total > 0:
                totals.append(total)
            if len(totals) == 3:
                break
        return round(sum(totals) / len(totals), 2) if totals else 0.0

    def _estimate_monthly_essential_cost(self) -> float:
        """Last full periods' average; without history, this period's essentials or the essential recurring bills."""
        average = self._past_essential_average()
        if average > 0:
            return average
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

    def get_savings_stats(self, ref_date: Optional[date] = None) -> Dict[str, Any]:
        return compute_savings_stats(
            self.savings_entries,
            monthly_essential_cost=self._estimate_monthly_essential_cost(),
            savings_goal=0.0,
            annual_rate_pct=self.savings_apy,
            ref_date=ref_date,
        )

    def compute_summary(self) -> Dict[str, Any]:
        """Compute all aggregates for KPI cards, charts, and 6 Smart Insights."""
        bills_total = 0.0
        everyday_total = 0.0
        essential_total = 0.0
        want_total = 0.0
        everyday_essential = 0.0
        everyday_want = 0.0
        category_totals: Dict[str, float] = {}
        want_by_category: Dict[str, float] = {}
        daily_totals: Dict[str, float] = {}

        for e in self.entries:
            price = float(e.get("price", 0.0))
            cat = e.get("category", "Other")
            typ = e.get("type", "Everyday Expense")
            nec = e.get("necessity", "Essential")
            dt = e.get("date", "")

            if typ == "Monthly Bill":
                bills_total += price
            elif typ == "Everyday Expense":
                everyday_total += price

            if nec == "Unnecessary":
                want_total += price
                if price > 0:
                    want_by_category[cat] = want_by_category.get(cat, 0.0) + price
                if typ == "Everyday Expense":
                    everyday_want += price
            else:
                essential_total += price
                if typ == "Everyday Expense":
                    everyday_essential += price

            if price > 0:
                category_totals[cat] = category_totals.get(cat, 0.0) + price
            if dt:
                daily_totals[dt] = daily_totals.get(dt, 0.0) + price

        total_spent = essential_total + want_total
        extra_income_total = self.get_extra_income_total()
        effective_income = round(float(self.salary) + self.carryover + extra_income_total, 2)
        set_aside = self.get_set_aside()
        remaining_salary = effective_income - total_spent - set_aside
        remaining_wants = (self.want_limit - want_total) if self.want_limit > 0 else 0.0
        total_resisted = sum(float(r.get("price", 0.0)) for r in self.resisted)
        net_savings = max(0.0, effective_income - (bills_total + everyday_essential + everyday_want))

        hours_base = self.work_hours_per_month if self.work_hours_per_month > 0 else WORK_HOURS_PER_MONTH
        rate_salary = self.default_salary if (self.is_initial_period and self.default_salary > 0) else self.salary
        hourly_rate = (rate_salary / hours_base) if rate_salary > 0 else 0.0

        daily_stats = self.calculate_daily_budget()
        days_left = daily_stats["days_left"]

        burn_raw_pct = ((total_spent / effective_income) * 100.0) if effective_income > 0 else 0.0
        burn_clamped = min(1.0, max(0.0, total_spent / effective_income)) if effective_income > 0 else 0.0

        savings_stats = compute_savings_stats(
            self.savings_entries,
            monthly_essential_cost=self._estimate_monthly_essential_cost(),
            savings_goal=0.0,
            annual_rate_pct=self.savings_apy,
        )

        return {
            "month": self.active_display_month,
            "period_label": self.format_period(compact=True),
            "period_start": self.period_start.isoformat(),
            "period_end": self.period_end.isoformat(),
            "is_view_mode": self.view_mode,
            "is_initial_period": bool(self.is_initial_period),
            "default_salary": self.default_salary,
            "salary": self.salary,
            "base_salary": self.salary,
            "effective_income": effective_income,
            "extra_income_total": extra_income_total,
            "extra_income_count": len(self.extra_incomes),
            "carryover": self.carryover,
            "work_hours_per_month": hours_base,
            "hourly_rate": hourly_rate,
            "total_spent": total_spent,
            "bills_total": bills_total,
            "everyday_total": everyday_total,
            "needs_spent": essential_total,
            "wants_spent": want_total,
            "everyday_essential": everyday_essential,
            "everyday_want": everyday_want,
            "net_savings": net_savings,
            "remaining_salary": remaining_salary,
            "set_aside": set_aside,
            "want_limit": self.want_limit,
            "remaining_wants": remaining_wants,
            "total_resisted": total_resisted,
            "resisted_count": len(self.resisted),
            "wishlist_count": len(self.wishlist),
            "entries_count": len(self.entries),
            "days_left": days_left,
            "daily_stats": daily_stats,
            "burn_raw_pct": burn_raw_pct,
            "burn_clamped": burn_clamped,
            "category_totals": category_totals,
            "want_by_category": want_by_category,
            "daily_totals": daily_totals,
            "savings_balance": savings_stats["total_balance"],
            "savings_month_net": savings_stats["this_month_net"],
            "savings_deposit_count": savings_stats["deposit_count"],
            "savings_goal": savings_stats["goal"],
            "savings_goal_pct": savings_stats["goal_pct"],
            "savings_stats": savings_stats,
        }

    def compute_year_analytics(self, year: Optional[int] = None) -> Dict[str, Any]:
        """Return 12-month aggregated analytics for `year` (defaults to active displayed period's year)."""
        target_yr = int(year) if year is not None else int(self.period_start.year)
        active_override = {
            "period_start": self.period_start.isoformat(),
            "salary": self.salary,
            "base_salary": self.salary,
            "salary_excludes_carryover": True,
            "carryover": self.carryover,
            "entries": self.entries,
            "extra_incomes": self.extra_incomes,
            "resisted": self.resisted,
        }
        return compute_year_analytics(
            monthly_dir=self.monthly_dir,
            target_year=target_yr,
            active_month_key=self.active_display_month,
            active_override=active_override,
            savings_entries=self.savings_entries,
        )

    def _linked_note(self, entry: Dict[str, Any]) -> str:
        parent = self.linked_parent(entry)
        if parent is None:
            return ""
        return f"[{entry_amount(entry):.2f} {self.currency} → {parent.get('description', '')}]"

    def export_csv(self, file_path: str):
        """Export active month's entries to a CSV file with localized headers."""
        lang = self.language
        with open(file_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow([
                tr(lang, "csv_id"),
                tr(lang, "csv_date"),
                tr(lang, "csv_desc"),
                tr(lang, "csv_cat"),
                tr(lang, "csv_type"),
                tr(lang, "csv_nec"),
                tr(lang, "csv_price", cur=self.currency),
                tr(lang, "csv_comment"),
            ])
            for e in self.entries:
                writer.writerow([
                    e.get("id", ""),
                    _csv_text(e.get("date", "")),
                    _csv_text(e.get("description", "")),
                    _csv_text(tr_category(lang, e.get("category", "Other"))),
                    tr_type(lang, e.get("type", "Everyday Expense")),
                    tr_necessity(lang, e.get("necessity", "Essential")),
                    f"{float(e.get('price', 0.0)):.2f}",
                    _csv_text(" ".join(x for x in (e.get("comment", ""), self._linked_note(e)) if x)),
                ])
