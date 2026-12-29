"""Visual vocabulary of the PC UI: emoji-free labels, icon pairing and calmer theme tokens."""

from __future__ import annotations

from functools import lru_cache
import dataclasses
import os

import json

import asyncio
import calendar
import re
from datetime import date, time
from typing import Any, List, Callable, Dict, Optional, Tuple

import colorsys
import flet as ft

from storage import write_atomic

from budget_data_manager import contrast_text_for_bg
from charts import blend_hex_colors, calm, hue, set_calm, with_alpha
from translations import tr

_EMOJI = re.compile(
    "(?:[\U0001F000-\U0001FAFF⌀-⏿☀-➿⬀-⯿■-◿➕-➗]"
    "[️‍⃣]*)+[ \t]*"
)


def strip_emoji(text: str) -> str:
    return _EMOJI.sub("", text).strip(" ")


def tr_plain(lang: str, key: str, /, **kwargs) -> str:
    """Translate, removing emoji from the template only: values the user typed are left alone."""
    template = tr(lang, key)
    clean = strip_emoji(template)
    if not kwargs:
        return clean
    full = tr(lang, key, **kwargs)  # keeps tr()'s plural handling
    for emoji in _EMOJI.findall(template):
        full = full.replace(emoji, "", 1)
    return full.strip(" ")


# Icon colour by what it depicts.
_GREEN, _RED, _AMBER, _BLUE, _VIOLET, _TEAL, _PINK, _ORANGE = (
    "#10B981", "#E5484D", "#F59E0B", "#3B82F6", "#8B5CF6", "#14B8A6", "#EC4899", "#F97316")
_ICON_FAMILIES = {
    "PAYMENTS": _GREEN, "ATTACH_MONEY": _GREEN, "ACCOUNT_BALANCE_WALLET": _GREEN, "ADD_CARD": _GREEN,
    "CHECK": _GREEN, "TRENDING_UP": _GREEN, "ARROW_UPWARD": _GREEN,
    "SAVINGS": _TEAL, "SHIELD": _TEAL, "SYNC": _TEAL, "SAVE": _TEAL,
    "DELETE": _RED, "WARNING": _RED, "ARROW_DOWNWARD": _RED,
    "BOLT": _AMBER, "LIGHTBULB": _AMBER, "STAR": _AMBER, "HOURGLASS": _AMBER, "TIMER": _AMBER,
    "FOLDER": _AMBER, "EMOJI_EVENTS": _AMBER,
    "RECEIPT": _BLUE, "CALENDAR": _BLUE, "TODAY": _BLUE, "SEARCH": _BLUE, "EDIT": _BLUE, "VISIBILITY": _BLUE,
    "INSERT_CHART": _VIOLET, "INSIGHTS": _VIOLET, "PIE_CHART": _VIOLET, "DONUT": _VIOLET,
    "AUTORENEW": _VIOLET, "REPEAT": _VIOLET, "EVENT_REPEAT": _VIOLET,
    "SHOPPING": _ORANGE, "FLAG": _PINK, "CHECKLIST": _PINK,
}


MIN_ICON_CONTRAST = 3.0  # WCAG minimum for graphics
MIN_TEXT_CONTRAST = 4.5  # WCAG minimum for text
_backgrounds: list = []  # page/box colours of the theme on screen, set by refine_palette


@lru_cache(maxsize=4096)
def _luminance(color: str) -> float:
    channels = []
    for i in (0, 2, 4):
        c = int(color.lstrip("#")[i : i + 2], 16) / 255
        channels.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


WORDMARK_RATIO = 720 / 290  # width over height of the wordmark pictures


def wordmark(p: Dict[str, str], height: float) -> ft.Image:
    """The app name as drawn in the logo: white letters for dark themes, deep blue for light ones."""
    name = "wordmark_on_dark" if _luminance(p["text"]) > 0.4 else "wordmark_on_light"
    return ft.Image(src=_logo_file(name), height=height, width=round(height * WORDMARK_RATIO, 1), fit=ft.BoxFit.CONTAIN)


def logo_mark(size: float) -> ft.Image:
    """The triangle of the logo."""
    return ft.Image(src=_logo_file("logo_mark"), height=size, width=size, fit=ft.BoxFit.CONTAIN)


def _logo_file(stem: str) -> str:
    """Calm themes show muted copies of the logo pictures (made by tools/make_calm_logos.py)."""
    return f"{stem}_calm.png" if calm() else f"{stem}.png"


def daily_today_view(daily: Dict[str, object], cur: str, t: Callable[..., str]) -> Optional[Dict[str, object]]:
    """The daily card after something was bought today: what is left of today's share becomes the big number
    and the ordinary daily spendable the small one. None until something was bought today, and when there
    is no share to speak of (no salary, or the budget is already used up)."""
    spent = float(daily.get("spent_today") or 0.0)
    start = daily.get("daily_start")
    if spent <= 0 or start is None or start <= 0:
        return None
    left = start - spent
    return {
        "left": max(0.0, left),
        "over": left < 0,
        "title": t("kpi_left_today_title"),
        "note": t("kpi_today_over", cur=cur, over=f"{-left:,.2f}") if left < 0 else "",
        "small": t("kpi_daily_small", cur=cur, daily=f"{float(daily.get('daily_budget') or 0.0):,.2f}"),
    }


OVER_DAYS_HUE = "#EA580C"  # orange; ``ink`` shades it to read on the theme's boxes


def days_over_note(daily: Dict[str, object], t: Callable[..., str]) -> Optional[Tuple[str, bool]]:
    """The daily card's small tally: (text, True while no day has gone over). None without a share to go over."""
    days = daily.get("days_over")
    if days is None:
        return None
    return (t("kpi_days_over", n=days), False) if days else (t("kpi_days_over_none"), True)


def weeks_over_note(daily: Dict[str, object], t: Callable[..., str]) -> Optional[Tuple[str, bool]]:
    """The weekly counterpart of ``days_over_note``."""
    weeks = daily.get("weeks_over")
    if weeks is None:
        return None
    return (t("kpi_weeks_over", n=weeks), False) if weeks else (t("kpi_weeks_over_none"), True)


def day_gap(p: Dict[str, str]) -> ft.Control:
    """A hairline between two days of purchases: the slightest cue that the day changed."""
    return ft.Container(height=2, margin=ft.Margin(10, 1, 10, 1), border_radius=1, bgcolor=ft.Colors.with_opacity(0.55, p["muted"]))


def day_changes(previous: object, current: object, sort_option: str) -> bool:
    """Whether a list sorted by date moves to another day here; lists sorted by price have no days to separate."""
    return (
        sort_option in ("Newest Date", "Oldest Date")
        and previous is not None
        and str(previous)[:10] != str(current)[:10]
    )


def contrast_ratio(a: str, b: str) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def readable(color: str, backgrounds: Optional[list] = None) -> str:
    """``color`` darkened or lightened until it stands out on every background of the theme."""
    color = hue(color)
    grounds = _backgrounds if backgrounds is None else backgrounds
    if not grounds or not (isinstance(color, str) and color.startswith("#") and len(color) == 7):
        return color
    target = "#000000" if _luminance(grounds[0]) > 0.18 else "#FFFFFF"
    for step in range(0, 21):
        candidate = blend_hex_colors(color, target, step / 20)
        if min(contrast_ratio(candidate, g) for g in grounds) >= MIN_ICON_CONTRAST:
            return candidate
    return target


_text_grounds: list = []  # everything text can sit on, including the accent tints


def ink(color: str, grounds: Optional[list] = None) -> str:
    """``color`` as a text colour: darkened or lightened until it reads on boxes and tinted headers."""
    if color in ("#FFFFFF", "#0F172A"):  # labels on filled buttons, not on the theme's boxes
        return color
    color = hue(color)
    grounds = _text_grounds if grounds is None else grounds
    if not grounds or not (isinstance(color, str) and color.startswith("#") and len(color) == 7):
        return color
    return _inked(color, tuple(grounds))


@lru_cache(maxsize=2048)
def _inked(color: str, grounds: tuple) -> str:
    """The search behind ``ink``. Remembered: every redraw asks for the same colours hundreds of times,
    which is what made long lists sluggish on the phone."""
    dark_theme = _luminance(grounds[0]) < 0.18
    target = "#FFFFFF" if dark_theme else "#000000"
    grounds = [*grounds, blend_hex_colors(grounds[0], color, 0.2)]
    for step in range(0, 21):
        candidate = blend_hex_colors(color, target, step / 20)
        if min(contrast_ratio(candidate, g) for g in grounds) >= MIN_TEXT_CONTRAST:
            return candidate
    return target


def icon_color(icon, fallback: Optional[str] = None) -> Optional[str]:
    name = getattr(icon, "name", str(icon))
    for prefix in sorted(_ICON_FAMILIES, key=len, reverse=True):
        if name.startswith(prefix):
            return readable(_ICON_FAMILIES[prefix])
    return readable(fallback) if fallback else fallback


def colored_icon(icon, size: float = 27) -> ft.Icon:
    return ft.Icon(icon, size=size, color=icon_color(icon))


def toggle_mark(collapsed: bool, p: Dict[str, str], size: float = 14) -> ft.Container:
    """The + / - control of every collapsible list."""
    return ft.Container(
        content=ft.Icon(ft.Icons.ADD_ROUNDED if collapsed else ft.Icons.REMOVE_ROUNDED, size=size, color=p["text"]),
        border=ft.Border.all(1, p["border"]),
        border_radius=6,
        bgcolor=p["surface"],
        padding=2,
    )


# Grouped by theme. Kept to long-standing emoji (no flags or combined ones), so Windows and older phones draw them all.
PRESET_EMOJIS = (
    # food and drink
    "☕ 🍵 🥤 🧃 🍺 🍻 🍷 🍸 🍹 🥂 🍾 🥛 🍔 🍟 🍕 🌭 🥪 🌮 🌯 🥙 🍝 🍜 🍲 🍛 🍣 🍱 🍤 🥟 🍙 🍚 "
    "🥗 🍿 🥞 🧇 🥓 🥩 🍗 🍖 🧀 🥚 🍳 🥐 🍞 🥖 🥨 🍩 🍪 🎂 🍰 🧁 🍫 🍬 🍭 🍦 🍨 🍯 "
    "🍎 🍐 🍊 🍋 🍌 🍉 🍇 🍓 🍒 🍑 🍍 🥝 🥑 🍅 🥕 🌽 🥦 🥒 🥔 🍆 🍄 🥜 "
    # shopping, clothes and care
    "🛒 🛍️ 🎁 👕 👚 👔 👖 👗 🧥 🧣 🧤 🧦 👟 👞 👠 👢 👓 🕶️ 👜 🎒 👑 🧢 💍 💎 ⌚ "
    "💄 💅 💇 🧴 🧼 🪒 🧽 🧻 💊 💉 🩺 🦷 🏥 "
    # home
    "🏠 🏡 🏢 🔑 🛋️ 🛏️ 🚪 🚿 🛁 🚽 💡 🔌 🔥 💧 ❄️ 🧹 🧺 🔨 🔧 🛠️ 🧰 🪴 🌱 🌷 🌹 🌻 🌳 🎄 "
    # travel and transport
    "🚗 🚙 🚕 🚌 🚎 🚐 🚚 🏍️ 🛵 🚲 🛴 ⛽ 🅿️ 🚆 🚇 🚊 ✈️ 🚀 🚢 ⛵ 🚁 🗺️ 🧳 🏖️ 🏝️ ⛰️ 🏕️ ⛺ 🏨 🗼 "
    # fun, sport and hobbies
    "🎮 🕹️ 🎲 🧩 ♟️ 🎯 🎳 🎬 🎞️ 📺 🎭 🎨 🖌️ 🎵 🎧 🎤 🎸 🎹 🥁 🎺 🎻 📷 📸 🎥 📚 📖 🎟️ 🎪 🎡 🎢 "
    "⚽ 🏀 🏈 ⚾ 🎾 🏐 🏓 🏸 🏒 ⛳ 🥊 🥋 🏋️ 🧘 🏊 🏄 🚴 🧗 🎿 🏂 ⛸️ 🎣 🏆 🥇 "
    # work, tech and money
    "💻 🖥️ ⌨️ 🖱️ 🖨️ 📱 ☎️ 🔋 💾 📡 💼 📁 📂 🗂️ 📅 📌 📎 ✂️ ✏️ 🖊️ 📝 📊 📈 📉 📦 ✉️ 📮 🔒 "
    "💰 💵 💶 💷 💳 🪙 🏦 🧾 🐷 🎓 🏫 "
    # family, pets and animals
    "👶 🍼 🧸 🎈 🎉 🎊 💒 👪 🐶 🐱 🐭 🐹 🐰 🦊 🐻 🐼 🐨 🐯 🦁 🐮 🐴 🦄 🐔 🐦 🐠 🐟 🐢 🦎 🐾 🦋 "
    # symbols
    "❤️ 🧡 💛 💚 💙 💜 🖤 ⭐ 🌟 ✨ ⚡ 🌈 ☀️ 🌙 ☁️ ✅ ❗ ❓ ⚠️ ⏰ ⏳ 🔔 🚩 🔴 🟢 🔵 ♻️ 🙏 👍 💪"
).split()


def with_emoji(label: str, emoji: str) -> str:
    """Label with ``emoji`` in front, replacing a leading emoji. Empty ``emoji`` removes it."""
    rest = label.strip()
    match = _EMOJI.match(rest)
    if match:
        rest = rest[match.end():].strip()
    return f"{emoji} {rest}".strip()


def emoji_picker(on_pick: Callable[[str], None], p: Dict[str, str], size: float = 16) -> ft.Container:
    """Scrolling box of emoji buttons, the 'none' button first."""
    def cell(content: ft.Control, value: str) -> ft.Container:
        return ft.Container(content=content, padding=4, border_radius=6, ink=True, on_click=lambda _e: on_pick(value))

    items = [cell(ft.Icon(ft.Icons.BLOCK_ROUNDED, size=size, color=p["muted"]), "")]
    items += [cell(ft.Text(e, size=size), e) for e in PRESET_EMOJIS]
    return ft.Container(
        content=ft.Column(
            [ft.Row(items, wrap=True, spacing=2, run_spacing=2)],
            scroll=ft.ScrollMode.AUTO, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        ),
        height=size * 10, border=ft.Border.all(1, p["border"]), border_radius=8, padding=4,
    )


def emoji_choice(page: ft.Page, p: Dict[str, str], current: str, tooltip: str, size: float = 16,
                 empty_icon=ft.Icons.FOLDER_ROUNDED, empty_color: Optional[str] = None):
    """(box, picker, chosen): a square showing the chosen emoji (or ``empty_icon``) that opens
    ``emoji_picker`` below it. ``chosen["emoji"]`` holds the pick ("" = none)."""
    chosen = {"emoji": current}

    def mark() -> ft.Control:
        if chosen["emoji"]:
            return ft.Text(chosen["emoji"], size=size * 1.4)
        return ft.Icon(empty_icon, size=size * 1.4, color=empty_color or p["muted"])

    def toggle(_e) -> None:
        picker.visible = not picker.visible
        page.update()

    def pick(value: str) -> None:
        chosen["emoji"] = value
        box.content = mark()
        picker.visible = False
        page.update()

    box = ft.Container(
        content=mark(), width=size * 3, height=size * 3, border=ft.Border.all(1, p["border"]), border_radius=8,
        bgcolor=p.get("surface_alt", p["surface"]), alignment=ft.Alignment.CENTER, ink=True, tooltip=tooltip, on_click=toggle,
    )
    picker = emoji_picker(pick, p, size)
    picker.visible = False
    return box, picker, chosen


def _title_icon_color(icon, text_color: Optional[str]) -> Optional[str]:
    # Labels on filled buttons (no colour, or white) keep a matching icon so it stays readable.
    if text_color is None or str(text_color).upper() == "#FFFFFF":
        return text_color
    return icon_color(icon, text_color)


def titled(icon: str, text: ft.Text, size: float = 19) -> ft.Row:
    """Put a small outline icon in front of a heading or button label."""
    expand, text.expand = text.expand, None
    if expand:
        text.expand = True
    return ft.Row(
        [ft.Icon(icon, size=size, color=_title_icon_color(icon, text.color)), text],
        spacing=6,
        expand=expand,
        tight=not expand,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )


def tag(label: str, tint: str, p: Dict[str, str], size: float) -> ft.Container:
    """Small, faintly tinted label."""
    return ft.Container(
        content=ft.Text(label, size=size, weight=ft.FontWeight.W_500, color=ink(blend_hex_colors(p["text"], tint, 0.6))),
        bgcolor=with_alpha(tint, 0.12),
        border_radius=6,
        padding=ft.Padding.symmetric(horizontal=7, vertical=1),
    )


DUE_HUE, OVERDUE_HUE, REMINDER_HUE = "#2563EB", "#E11D48", "#9333EA"


def date_badge(icon: str, label: str, tint: str, p: Dict[str, str], size: float) -> ft.Container:
    """A task's date label: the icon and colour tell a due date from a reminder at a glance."""
    shade = ink(blend_hex_colors(p["text"], tint, 0.75))
    return ft.Container(
        content=ft.Row(
            [ft.Icon(icon, size=size + 3, color=shade), ft.Text(label, size=size, weight=ft.FontWeight.W_600, color=shade)],
            spacing=4,
            tight=True,
        ),
        bgcolor=with_alpha(tint, 0.14),
        border=ft.Border.all(1, with_alpha(tint, 0.45)),
        border_radius=6,
        padding=ft.Padding.symmetric(horizontal=7, vertical=2),
    )


HEADER_RADIUS, FOLDER_RADIUS = 12, 10
FOLDER_COLORS = ["#E5484D", "#F97316", "#F59E0B", "#10B981", "#14B8A6", "#3B82F6", "#8B5CF6", "#EC4899"]


def folder_look(color: str, p: Dict[str, str]) -> Dict[str, object]:
    """Look of a folder header: a rounded band, faintly tinted in the folder's colour, or plain without one.
    The border is even on every side: Flutter cannot round the corners of a box whose sides differ."""
    if not color:
        return {"bgcolor": p["surface_alt"], "border": ft.Border.all(1, p["border"]), "border_radius": FOLDER_RADIUS}
    color = hue(color)
    return {
        "bgcolor": blend_hex_colors(p["surface_alt"], color, 0.12 if calm() else 0.18),
        "border": ft.Border.all(1.2, with_alpha(color, 0.6)),
        "border_radius": FOLDER_RADIUS,
    }


# Transactions tab sections by their icon. Calm themes bring their own colours for them ("sec_..." in the palette).
_SECTIONS = {"PAYMENTS": "sec_income", "AUTORENEW": "sec_bills", "CALENDAR": "sec_dues", "RECEIPT": "sec_other"}


# Section colours of the themes that have none of their own, worked out from the theme's colour.
# Each section keeps the meaning its old colour had (income green, bills violet, dues amber, other grey), but is
# drawn the way Material 3 "harmonizes" a fixed colour with a brand colour: its hue is turned up to 15 degrees
# towards the theme's hue, and its saturation and lightness follow the theme, so the four sit in one family.
_SECTION_HUES = {"sec_income": 152.0, "sec_bills": 265.0, "sec_dues": 36.0, "sec_other": None}


@lru_cache(maxsize=256)
def _section_tint(key: str, primary: str, dark: bool) -> str:
    r, g, b = (int(primary.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4))
    ph, _pl, ps = colorsys.rgb_to_hls(r, g, b)
    ph *= 360
    sat = min(0.5, max(0.26, ps * 0.62))  # as colourful as the theme, but never loud
    light = 0.68 if dark else 0.42
    anchor = _SECTION_HUES[key]
    if anchor is None:  # "other": the theme's own hue, nearly grey
        hue_deg, sat = ph, 0.10
    else:
        gap = (ph - anchor + 180) % 360 - 180  # signed distance to the theme's hue, -180..180
        hue_deg = (anchor + max(-15.0, min(15.0, gap * 0.5))) % 360
    r, g, b = colorsys.hls_to_rgb(hue_deg / 360, light, sat)
    return "#%02X%02X%02X" % (round(r * 255), round(g * 255), round(b * 255))


def section_hue(icon, p: Dict[str, str]) -> str:
    """Colour of a Transactions section header: the theme's own, worked out from its colour when it has none."""
    name = getattr(icon, "name", str(icon))
    for prefix, key in _SECTIONS.items():
        if name.startswith(prefix):
            if key in p:
                return p[key]
            dark = _luminance(p["bg"]) < 0.18
            return _section_tint(key, hue(p["primary"]), dark)
    return icon_color(icon, p["primary"])


def section_header_look(icon, label: ft.Row, p: Dict[str, str]) -> Dict[str, object]:
    """``header_look`` for a Transactions section, with the label's icon in the same colour."""
    tint = section_hue(icon, p)
    label.controls[0].color = readable(tint)
    return header_look(tint, p)


def header_look(tint: str, p: Dict[str, str]) -> Dict[str, object]:
    """Main section headers: a clearly tinted rounded band, stronger than the folders below."""
    tint = hue(tint)
    return {
        "bgcolor": blend_hex_colors(p["surface"], tint, 0.28 if calm() else 0.36),
        "border": ft.Border.all(1.4, with_alpha(tint, 0.65 if calm() else 0.85)),
        "border_radius": HEADER_RADIUS,
    }


def heading(icon, text: ft.Text, size: float = 38) -> ft.Row:
    """Popup and sheet title: the icon in a tinted rounded square, then the text."""
    warns = str(text.color or "").upper() in _WARNING_TEXT
    tint = text.color if warns else icon_color(icon, "#6366F1")
    expand, text.expand = text.expand, True
    text.weight = ft.FontWeight.BOLD
    return ft.Row(
        [
            ft.Container(
                content=ft.Icon(icon, size=size * 0.55, color=tint),
                width=size,
                height=size,
                border_radius=10,
                bgcolor=with_alpha(tint, 0.14),
                alignment=ft.Alignment.CENTER,
            ),
            text,
        ],
        spacing=10,
        expand=expand,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )


def popup_themes(p: Dict[str, str]) -> Dict[str, object]:
    """Theme entries that give dialogs, sheets, menus and date pickers the card look."""
    edge = ft.BorderSide(1, p["border"])
    rounded = ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8))
    _WARNING_TEXT.update(str(p[key]).upper() for key in ("warning", "danger", "warning_text", "danger_text") if key in p)
    accent = ink(p["primary"], [p["surface"], p["surface_hover"]])
    labelled = ft.ButtonStyle(color=accent, shape=ft.RoundedRectangleBorder(radius=8))
    return {
        "dialog_theme": ft.DialogTheme(bgcolor=p["surface"], shape=ft.RoundedRectangleBorder(radius=14, side=edge)),
        "bottom_sheet_theme": ft.BottomSheetTheme(
            bgcolor=p["surface"],
            shape=ft.RoundedRectangleBorder(radius=ft.BorderRadius.only(top_left=18, top_right=18), side=edge),
        ),
        "popup_menu_theme": ft.PopupMenuTheme(color=p["surface"], shape=ft.RoundedRectangleBorder(radius=10, side=edge)),
        "date_picker_theme": ft.DatePickerTheme(bgcolor=p["surface"], shape=ft.RoundedRectangleBorder(radius=14, side=edge)),
        # The unselected hour/minute box takes this scheme colour.
        "color_scheme": ft.ColorScheme(surface_container_highest=p["surface_alt"]),
        # Hour/minute boxes keep their default colours: a single colour here would hide the selection.
        "time_picker_theme": ft.TimePickerTheme(
            bgcolor=p["surface"], shape=ft.RoundedRectangleBorder(radius=14, side=edge),
            dial_bgcolor=p["surface_alt"], entry_mode_icon_color=p["muted"],
            # A soft accent under the hand, so one number colour reads on it and off it.
            dial_hand_color=blend_hex_colors(p["surface"], p["primary"], 0.55), dial_text_color=p["text"],
            hour_minute_shape=ft.RoundedRectangleBorder(radius=10),
            help_text_style=ft.TextStyle(size=16, weight=ft.FontWeight.BOLD, color=p["text"]),
            cancel_button_style=ft.ButtonStyle(color=p["muted"], shape=ft.RoundedRectangleBorder(radius=8)),
            confirm_button_style=ft.ButtonStyle(
                color=contrast_text_for_bg(p["primary"]), bgcolor=p["primary"],
                shape=ft.RoundedRectangleBorder(radius=8),
            ),
        ),
        "filled_button_theme": ft.FilledButtonTheme(style=rounded),
        "outlined_button_theme": ft.OutlinedButtonTheme(style=labelled),
        "text_button_theme": ft.TextButtonTheme(style=labelled),
        "segmented_button_theme": ft.SegmentedButtonTheme(style=rounded),
    }


def field_border(color: str, focus: str, radius: float = 8) -> Dict[ft.ControlState, ft.InputBorder]:
    """Outline of a text field or dropdown, with its own colour while focused."""

    def outline(side_color: str, width: float) -> ft.InputBorder:
        return ft.OutlineInputBorder(border_radius=radius, side=ft.BorderSide(width, side_color))

    return {ft.ControlState.DEFAULT: outline(color, 1), ft.ControlState.FOCUSED: outline(focus, 2)}


def style_fields(root, p: Dict[str, str]) -> None:
    """Rounded, softly filled inputs for everything inside a dialog or sheet."""
    stack, seen = [root], set()
    while stack:
        node = stack.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, (ft.TextField, ft.Dropdown)):
            node.filled = True
            node.fill_color = p["surface_alt"]
            node.border = field_border(p["border"], p["primary"])
        for name in ("title", "content", "controls", "actions"):
            value = getattr(node, name, None)
            stack.extend(x for x in (value if isinstance(value, list) else [value]) if isinstance(x, ft.Control))


KEEP_FOCUS = "keep_focus"  # a field's `data`: it still takes the focus on a phone (opening the keyboard)


def no_autofocus(root) -> None:
    """Stop every field under `root` from taking the focus when it appears (on a phone that opens the keyboard),
    except a field marked with `KEEP_FOCUS`."""
    stack, seen = [root], set()
    while stack:
        node = stack.pop()
        if isinstance(node, (list, tuple)):
            stack.extend(node)
            continue
        if not isinstance(node, ft.BaseControl) or id(node) in seen:
            continue
        seen.add(id(node))
        if getattr(node, "autofocus", False) and getattr(node, "data", None) != KEEP_FOCUS:
            node.autofocus = False
        for field in dataclasses.fields(node):
            if field.name not in ("parent", "page"):
                stack.append(getattr(node, field.name, None))


def style_popups(page, palette: Callable[[], Dict[str, str]], keyboard: bool = True) -> None:
    """Run `style_fields` on every dialog and sheet the page opens.

    With `keyboard` False (the phone) no field takes the focus when a popup opens, so the keyboard stays down
    until the user taps a field.

    Called again when the app restarts for another user: the page keeps one hook, which then uses the
    newest palette (a second hook would restyle every dialog in the previous user's colours).
    """
    object.__setattr__(page, "_budget_popup_palette", palette)
    object.__setattr__(page, "_budget_popup_keyboard", keyboard)
    if vars(page).get("_budget_popups_styled"):
        return
    show = page.show_dialog

    def show_styled(dialog):
        style_fields(dialog, page._budget_popup_palette())
        if not page._budget_popup_keyboard:
            no_autofocus(dialog)
        return show(dialog)

    object.__setattr__(page, "show_dialog", show_styled)
    object.__setattr__(page, "_budget_popups_styled", True)


_WARNING_TEXT: set = set()


def months_picker(choice: Dict, labels, title: str, p: Dict[str, str], size: float = 12, disabled: bool = False,
                  wrap_title: bool = False) -> ft.Column:
    """'Only certain months?' switch plus a 12-month toggle grid.

    `choice` is {"only": bool, "months": set of 1-12}; it is updated in place.
    """
    grid = ft.Column([], spacing=6, visible=bool(choice["only"]))

    def paint(box: ft.Container, month: int) -> None:
        on = month in choice["months"]
        box.bgcolor = p["primary"] if on else p["surface_alt"]
        box.border = ft.Border.all(1, p["primary"] if on else p["border"])
        box.content.color = contrast_text_for_bg(p["primary"]) if on else p["text"]

    def toggle(e, month: int) -> None:
        choice["months"].symmetric_difference_update({month})
        paint(e.control, month)
        e.control.update()

    for first in (1, 5, 9):
        row = []
        for month in range(first, first + 4):
            box = ft.Container(
                content=ft.Text(labels[month - 1], size=size, weight=ft.FontWeight.BOLD),
                expand=True,
                height=size * 2.8,
                border_radius=6,
                alignment=ft.Alignment.CENTER,
                ink=not disabled,
                on_click=None if disabled else (lambda e, m=month: toggle(e, m)),
            )
            paint(box, month)
            row.append(box)
        grid.controls.append(ft.Row(row, spacing=6))

    def switched(e) -> None:
        choice["only"] = bool(e.control.value)
        grid.visible = choice["only"]
        grid.update()

    return ft.Column(
        [ft.Row([ft.Switch(value=bool(choice["only"]), disabled=disabled, on_change=switched), ft.Text(title, color=p["text"], expand=True)], spacing=8)
         if wrap_title else ft.Switch(label=title, label_text_style=ft.TextStyle(color=p["text"]), value=bool(choice["only"]), disabled=disabled, on_change=switched), grid],
        spacing=6,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )


def day_picker(page, value: date, title: str, months, weekdays, p: Dict[str, str], today_label: str, cancel_label: str,
               on_pick: Callable[[date], None], weekend: str = "", scale: Callable[[Any], Any] = lambda c: c,
               first_year: int = 2000, last_year: int = 2055) -> ft.AlertDialog:
    """A month of days where one tap picks the day and closes the calendar. Arrows step a month or a year."""
    shown = [value.year, value.month]
    done = [False]
    body = ft.Column([], spacing=2, tight=True, width=300)
    body._ui_scale_cap = 1.15  # seven days across: no room to grow further

    def pick(day: Optional[date]) -> None:
        if done[0]:  # a second tap while closing must not close the form underneath
            return
        done[0] = True
        page.pop_dialog()
        if day is not None:
            on_pick(day)

    def step(months_on: int) -> None:
        year, month0 = divmod(shown[0] * 12 + shown[1] - 1 + months_on, 12)
        if first_year <= year <= last_year:
            shown[:] = [year, month0 + 1]
            fill()
            body.update()

    def arrow(icon: str, months_on: int) -> ft.Control:
        return ft.IconButton(icon=icon, icon_size=22, icon_color=p["text"], width=36, height=36, padding=0,
                             on_click=lambda e: step(months_on))

    def cell(day: date) -> ft.Control:
        if day.month != shown[1]:
            return ft.Container(expand=True, height=38)
        on, now = day == value, day == date.today()
        color = contrast_text_for_bg(p["primary"]) if on else (weekend if weekend and day.weekday() >= 5 else p["text"])
        return ft.Container(
            expand=True, height=38, border_radius=19, alignment=ft.Alignment.CENTER, ink=True, data=day.isoformat(),
            bgcolor=p["primary"] if on else None,
            border=ft.Border.all(1.5, p["primary"]) if now and not on else None,
            content=ft.Text(str(day.day), size=13, color=color, weight=ft.FontWeight.BOLD if on or now else None),
            on_click=lambda e, d=day: pick(d),
        )

    def fill() -> None:
        year, month = shown
        weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(year, month)
        blank = [ft.Row([ft.Container(expand=True, height=38)], spacing=0)] * (6 - len(weeks))  # the height stays put
        body.controls = [scale(c) for c in [
            ft.Row([
                arrow(ft.Icons.KEYBOARD_DOUBLE_ARROW_LEFT_ROUNDED, -12),
                arrow(ft.Icons.CHEVRON_LEFT_ROUNDED, -1),
                ft.Text(f"{months[month - 1]} {year}", size=14, weight=ft.FontWeight.BOLD, color=p["text"], expand=True,
                        text_align=ft.TextAlign.CENTER),
                arrow(ft.Icons.CHEVRON_RIGHT_ROUNDED, 1),
                arrow(ft.Icons.KEYBOARD_DOUBLE_ARROW_RIGHT_ROUNDED, 12),
            ], spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([ft.Text(name, size=11, weight=ft.FontWeight.BOLD, expand=True, text_align=ft.TextAlign.CENTER,
                            color=weekend if weekend and i >= 5 else p["muted"]) for i, name in enumerate(weekdays)], spacing=0),
            *[ft.Row([cell(d) for d in week], spacing=0) for week in weeks],
            *blank,
        ]]

    fill()
    dialog = ft.AlertDialog(
        bgcolor=p["surface"], inset_padding=ft.Padding(16, 24, 16, 24), content_padding=ft.Padding(10, 8, 10, 0),
        title=scale(ft.Text(title, size=14, weight=ft.FontWeight.BOLD, color=p["muted"])),
        content=body,
        actions=[scale(ft.TextButton(content=ft.Text(cancel_label), on_click=lambda e: pick(None))),
                 scale(ft.TextButton(content=ft.Text(today_label), on_click=lambda e: pick(date.today())))],
    )
    page.show_dialog(dialog)
    return dialog


def camera_dialog(page, p: Dict[str, str], t: Callable[..., str], on_shot: Callable[[bytes], None],
                  sharp: bool = False) -> None:
    """The phone's camera in a popup. ``sharp`` asks for more pixels, for small print."""
    import flet_camera as fc  # only the phone build has it

    camera = fc.Camera(expand=True)
    status = ft.Text("", size=12, color=p["danger_text"])

    async def shoot(_ev=None):
        try:
            raw = await camera.take_picture()
        except Exception as err:
            status.value = str(err)
            page.update()
            return
        page.pop_dialog()
        on_shot(raw)

    async def start():
        try:
            found = await camera.get_available_cameras()
            if not found:
                raise RuntimeError(t("todo_photo_no_camera"))
            back = next((c for c in found if c.lens_direction == fc.CameraLensDirection.BACK), found[0])
            await camera.initialize(back, fc.ResolutionPreset.VERY_HIGH if sharp else fc.ResolutionPreset.HIGH, enable_audio=False)
        except Exception as err:
            status.value = str(err)
            page.update()

    page.show_dialog(ft.AlertDialog(
        bgcolor=p["surface"], content_padding=8,
        content=ft.Column([
            ft.Container(camera, width=min(page.width or 400, 520) - 60, height=min((page.height or 800) * 0.55, 480),
                         border_radius=10, clip_behavior=ft.ClipBehavior.HARD_EDGE, bgcolor="#000000"),
            status,
        ], tight=True, spacing=6),
        actions=[ft.TextButton(content=ft.Text(t("cal_cancel")), on_click=lambda _ev: page.pop_dialog()),
                 ft.FilledButton(content=ft.Text(t("todo_photo_take")), icon=ft.Icons.CAMERA_ALT_OUTLINED, bgcolor=p["primary"],
                                 color=contrast_text_for_bg(p["primary"]), on_click=shoot)],
    ))
    page.run_task(start)


def color_picker(current: str, on_pick: Callable[[str], None], p: Dict[str, str], size: float = 24) -> ft.Row:
    """Swatches plus a 'no colour' choice; the selected one is ringed."""
    row = ft.Row(wrap=True, spacing=6, run_spacing=6)

    def draw(selected: str):
        def swatch(value: str) -> ft.Container:
            return ft.Container(
                width=size,
                height=size,
                border_radius=size / 2,
                bgcolor=hue(value) or None,
                border=ft.Border.all(3 if value == selected else 1, p["text"] if value == selected else p["border"]),
                content=None if value else ft.Icon(ft.Icons.BLOCK_ROUNDED, size=size * 0.6, color=p["muted"]),
                alignment=ft.Alignment.CENTER,
                ink=True,
                on_click=lambda _e: choose(value),
            )

        row.controls = [swatch(v) for v in ["", *FOLDER_COLORS]]

    def choose(value: str):
        draw(value)
        try:
            row.update()
        except Exception:
            pass
        on_pick(value)

    draw(current)
    return row


def refine_palette(p: Dict[str, str]) -> Dict[str, str]:
    """Same theme colours, applied with restraint: hairline borders and neutral surfaces."""
    cap = p.pop("calm", None)
    set_calm(float(cap) if cap else None)
    p = {k: hue(v) for k, v in p.items()}
    # Pull the page background and the boxes on it further apart (calm themes are drawn that way already).
    r, g, b = (int(p["bg"].lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))
    if cap:
        pass
    elif 0.299 * r + 0.587 * g + 0.114 * b < 128:  # dark theme
        p["bg"] = blend_hex_colors(p["bg"], "#000000", 0.45)
        p["surface"] = blend_hex_colors(p["surface"], "#FFFFFF", 0.04)
    else:
        p["bg"] = blend_hex_colors(p["bg"], "#0F172A", 0.10)
        p["surface"] = blend_hex_colors(p["surface"], "#FFFFFF", 0.55)
    surface, alt, muted, text = p["surface"], p["surface_alt"], p["muted"], p["text"]
    _backgrounds[:] = [surface, p["bg"], alt]
    _text_grounds[:] = [surface, p["bg"], alt, p["surface_hover"], blend_hex_colors(surface, p["primary"], 0.2)]
    muted = p["muted"] = ink(muted)
    # Accents stay as they are for fills; text drawn in them uses these.
    for name in ("primary", "success", "warning", "danger"):
        p[name + "_text"] = ink(p[name])
    hairline = blend_hex_colors(surface, p["border"], 0.8)
    p.update(
        border=hairline,
        entry_border=blend_hex_colors(surface, p["entry_border"], 0.6),
        rec_bg=surface,
        rec_paid_bg=surface,
        rec_border=hairline,
        rec_paid_border=hairline,
        rec_accent=text,
        rec_paid_accent=muted,
        secondary=surface,
        btn_paid_bg="transparent",
        btn_paid_fg=p["success_text"],
        btn_unpaid_bg="transparent",
        btn_unpaid_fg=muted,
    )
    # Tags keep their own hue, as a faint tint.
    tints = {"badge_rec": "#8B5CF6", "badge_bill": "#3B82F6", "badge_day": "#10B981",
             "badge_need": "#10B981", "badge_want": "#F59E0B"}
    for name, tint in tints.items():
        p[name + "_bg"] = blend_hex_colors(surface, tint, 0.13)
        p[name + "_fg"] = blend_hex_colors(text, tint, 0.6)
    for name in ("chip_want", "chip_need"):
        p[name + "_bg"] = alt
    p["chip_want_fg"] = p["chip_need_fg"] = text
    p["chip_want_border"] = p["chip_need_border"] = hairline
    return p


def nav_tab(
    label: str, icon: str, active: bool, p: Dict[str, str], size: float, icon_size: float, on_click: Optional[Callable]
) -> ft.Container:
    color = p["text"] if active else p["muted"]
    return ft.Container(
        content=titled(
            icon,
            ft.Text(label, size=size, weight=ft.FontWeight.W_600 if active else ft.FontWeight.W_500, color=color),
            icon_size,
        ),
        bgcolor=blend_hex_colors(p["surface"], p["primary"], 0.20 if active else 0.05),
        border=ft.Border.all(2 if active else 1, p["primary"] if active else p["border"]),
        border_radius=8,
        padding=ft.Padding(11, 7, 12, 7) if active else ft.Padding(12, 8, 13, 8),
        ink=True,
        on_click=on_click,
    )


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
    "Medicine": "#EF4444",
    "Alcohol": "#B45309",
    "Addictions": "#BE185D",
    "Tasks": "#E11D48",
    "Other": "#64748B",
}


SPAN_COLORS = ("#6366F1", "#10B981", "#F59E0B", "#EC4899", "#06B6D4", "#8B5CF6")


def weekend_fill(p: Dict[str, str], base: str) -> str:
    """Saturday and Sunday cells: the usual fill with a touch of red."""
    return blend_hex_colors(base, p["danger"], 0.10)


def weekend_text(p: Dict[str, str]) -> str:
    return blend_hex_colors(p["text"], p["danger"], 0.55)


def span_color(p: Dict[str, str], task: Dict[str, object], today: date, index: int = 0) -> str:
    if task.get("done"):
        return p["success"]
    if str(task.get("due_date") or "") < today.isoformat():
        return p["danger"]
    return hue(SPAN_COLORS[index % len(SPAN_COLORS)])


def span_overlay(
    lanes, hidden: List[int], p: Dict[str, str], today: date, *, top: float, bar_h: float, size: float,
    more: Callable[[int], str],
    colors: Optional[Dict] = None, gap: float = 2,
) -> Optional[ft.Control]:
    """The bars of multi-day tasks for one week, to lay over the week's seven cells in a Stack.

    The cells must have no gap between them (give each a margin of `gap` instead), so that a bar
    spanning n cells is exactly n columns wide and lines up with them.
    """
    if not lanes:
        return None
    rows = []
    for row in lanes:
        parts, column = [], 0
        for seg in row:
            if seg.first > column:
                parts.append(ft.Container(expand=seg.first - column))
            color = span_color(p, seg.task, today, (colors or {}).get(seg.task.get("id"), 0))
            round_left, round_right = 0 if seg.from_before else 5, 0 if seg.goes_on else 5
            # An even outline, not a stripe on one side: that drops the rounded corners, and clipping it round is slow.
            parts.append(ft.Container(
                expand=seg.last - seg.first + 1,
                height=bar_h,
                bgcolor=with_alpha(color, 0.32),
                border=ft.Border.all(1, with_alpha(color, 0.8)),
                border_radius=ft.BorderRadius(top_left=round_left, top_right=round_right, bottom_left=round_left, bottom_right=round_right),
                margin=ft.Margin(gap, 0, gap, 0),  # the same inset as the day cells, so every bar lines up
                content=ft.Container(
                    padding=ft.Padding(6, 0, 2, 0),
                    alignment=ft.Alignment.CENTER_LEFT,
                    content=ft.Text(
                        str(seg.task.get("title", "")), size=size, weight=ft.FontWeight.W_600, color=p["text"],
                        max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,
                        style=ft.TextStyle(decoration=ft.TextDecoration.LINE_THROUGH) if seg.task.get("done") else None,
                    ),
                ),
            ))
            column = seg.last + 1
        if column < 7:
            parts.append(ft.Container(expand=7 - column))  # the rest of the week: keeps the bar its own width
        rows.append(ft.Row(parts, spacing=0))
    if hidden:  # under the days that have more, not at the start of the week
        rows.append(ft.Row([
            ft.Container(expand=1, height=bar_h, padding=ft.Padding(gap + 2, 0, 0, 0),
                         content=ft.Text(more(n), size=size, color=p["text"], max_lines=1) if n else None)
            for n in hidden
        ], spacing=0))
    return ft.Container(
        left=0, right=0, top=top, ignore_interactions=True, content=ft.Column(rows, spacing=2),
    )


def span_height(lanes, hidden: List[int], bar_h: float) -> float:
    """Room to keep free in each cell of a week for its bars."""
    return (len(lanes) + (1 if hidden else 0)) * (bar_h + 2)


class DayRange:
    """Drag across calendar days to pick several of them, for a multi-day task.

    ``wrap(iso, cell)`` makes a day cell a start and an end of the drag; a tap on the cell still does
    what it did before. While dragging, the days from the first one to the one under the pointer are
    lit; on release ``on_pick(first_iso, last_iso)`` is called with the earlier day first.
    ``sideways`` (phone): only a sideways pull starts it, so a vertical swipe still scrolls.
    """

    GROUP = "day_range"

    def __init__(self, page, p: Dict[str, str], on_pick: Callable[[str, str], None], sideways: bool = False):
        self.page, self.p, self.on_pick, self.sideways = page, p, on_pick, sideways
        self.cells: Dict[str, tuple] = {}  # iso -> (cell, its own fill, its own border)
        self.anchor: Optional[str] = None
        self.hover: Optional[str] = None
        self.lit: set = set()

    def wrap(self, iso: str, cell: ft.Container) -> ft.Control:
        self.cells[iso] = (cell, cell.bgcolor, cell.border)
        cell.expand = None  # the outer control takes the cell's share of the row
        chip = ft.Card(
            bgcolor=self.p["primary"],
            elevation=6,
            shape=ft.RoundedRectangleBorder(radius=8),
            content=ft.Container(padding=8, content=ft.Icon(ft.Icons.DATE_RANGE_ROUNDED, size=20, color=contrast_text_for_bg(self.p["primary"]))),
        )
        drag = ft.Draggable(
            group=self.GROUP,
            data=iso,
            content=cell,
            content_feedback=chip,
            affinity=ft.Axis.HORIZONTAL if self.sideways else None,
            on_drag_start=lambda _e: self._start(iso),
        )
        # A plain Container takes the cell's share of the row (DragTarget itself does not stretch).
        return ft.Container(
            expand=True,
            content=ft.DragTarget(
                group=self.GROUP,
                content=drag,
                on_will_accept=lambda _e: self._over(iso),
                on_leave=lambda _e: self._leave(iso),
                on_accept=lambda _e: self._drop(iso),
            ),
        )

    def _start(self, iso: str) -> None:
        self.anchor = self.hover = iso
        self._paint()

    def _over(self, iso: str) -> None:
        if self.anchor is None or iso == self.hover:
            return
        self.hover = iso
        self._paint()

    def _leave(self, iso: str) -> None:
        if self.hover == iso:
            self.hover = None
            self.page.run_task(self._clear_if_gone)

    async def _clear_if_gone(self) -> None:
        # Moving to the next day leaves this one first: wait a moment before treating it as "left the calendar".
        await asyncio.sleep(0.15)
        if self.hover is None:
            self._paint()

    def _drop(self, iso: str) -> None:
        first = self.anchor or iso
        self.anchor = self.hover = None
        self._paint()
        a, b = sorted((first, iso))
        self.on_pick(a, b)

    def _paint(self) -> None:
        want = set()
        if self.anchor and self.hover:
            a, b = sorted((self.anchor, self.hover))
            want = {iso for iso in self.cells if a <= iso <= b}
        changed = []
        for iso in want ^ self.lit:
            cell, fill, border = self.cells[iso]
            if iso in want:
                cell.bgcolor = with_alpha(self.p["primary"], 0.30)
                cell.border = ft.Border.all(2, self.p["primary"])
            else:
                cell.bgcolor, cell.border = fill, border
            changed.append(cell)
        self.lit = want
        if changed:
            try:
                self.page.update(*changed)
            except Exception:
                pass  # the calendar was rebuilt meanwhile


def drag_task(
    content: ft.Control, task_id: int, title: str, p: Dict[str, str], sideways: bool = False, auto: Optional["AutoScroll"] = None,
    grip: bool = False,
) -> ft.Draggable:
    """Make a task row draggable. ``sideways``: only a sideways pull lifts it, so a vertical swipe still
    scrolls the list. ``grip``: ``content`` is a small handle that lifts the task the moment it is touched
    (a phone list that scrolls cannot tell a sideways pull from a scroll, and Flet has no press-and-hold).
    ``auto``: the list's AutoScroll, told when a drag starts and ends."""
    # A Card, not a bare Container: the chip floats outside the page, and text there without a
    # Material behind it is drawn with a debug underline.
    chip = ft.Card(
        bgcolor=p["primary"],
        elevation=6,
        shape=ft.RoundedRectangleBorder(radius=8),
        content=ft.Container(
            padding=ft.Padding(12, 8, 12, 8),
            content=ft.Text(title, size=13, no_wrap=True, max_lines=1, color=contrast_text_for_bg(p["primary"]), weight=ft.FontWeight.W_600),
        ),
    )
    return ft.Draggable(
        group="todo",
        data=task_id,
        content=content,
        content_feedback=chip,
        affinity=ft.Axis.HORIZONTAL if sideways and not grip else None,
        on_drag_start=auto.touch if auto else None,
        on_drag_complete=auto.end if auto else None,
    )


def drop_here(
    content: ft.Control,
    on_drop: Callable[[int], None],
    p: Dict[str, str],
    side: Optional[Callable[[int], Optional[str]]] = None,
    gap: float = 6,
    auto: Optional["AutoScroll"] = None,
) -> ft.DragTarget:
    """Accept a dragged task (``on_drop(task_id)``).

    Without ``side`` (a folder header) the content is outlined while a task is over it. With ``side``
    (a task row) a line is drawn in the gap above ("before") or below ("after") the row instead, where
    ``side(dragged_id)`` says the task will land. ``auto`` is kept informed that a drag is going on.
    Only entering and leaving are reported, not every pointer movement: each event is a round trip to
    Python, and per-movement events made dragging lag badly."""
    alive = auto.touch if auto else (lambda _e=None: None)
    # The drop itself hides the edge zones: the dragged row is rebuilt at once, so the Draggable's own
    # "drag completed" event never arrives.
    finished = auto.end if auto else (lambda _e=None: None)
    if side is not None:
        line = ft.Container(height=3, left=6, right=6, border_radius=2, bgcolor=p["primary"], visible=False)
        holder = ft.Stack([content, line], clip_behavior=ft.ClipBehavior.NONE)

        def _line(e, on: bool):
            where = None
            if on:
                alive()
                try:
                    where = side(int(e.src.data))
                except (AttributeError, TypeError, ValueError):
                    where = None
            line.visible = where is not None
            edge = -(gap / 2) - 1.5
            line.top, line.bottom = (edge, None) if where == "before" else (None, edge)
            line.update()

        def _drop_row(e):
            _line(e, False)
            finished()
            try:
                task_id = int(e.src.data)
            except (TypeError, ValueError):
                return
            on_drop(task_id)

        return ft.DragTarget(
            group="todo",
            content=holder,
            on_will_accept=lambda e: _line(e, True),
            on_leave=lambda e: _line(e, False),
            on_accept=_drop_row,
        )

    box = content.content if isinstance(content, ft.Draggable) else content
    saved = {}

    def _mark(on: bool):
        if on:
            alive()
        if not hasattr(box, "border"):
            return
        if on:
            saved.setdefault("border", box.border)
            box.border = ft.Border.all(2, p["primary"])
        elif "border" in saved:
            box.border = saved.pop("border")
        box.update()

    def _drop(e):
        _mark(False)
        finished()
        try:
            task_id = int(e.src.data)
        except (TypeError, ValueError):
            return
        on_drop(task_id)

    return ft.DragTarget(
        group="todo",
        content=content,
        on_will_accept=lambda e: _mark(True),
        on_leave=lambda e: _mark(False),
        on_accept=_drop,
    )


def glide_plan(speed: float, pos=None):
    """Where to glide and how long it takes, for auto-scroll at ``speed`` px/s (negative = up).
    ``pos`` is [pixels, min, max] of the list when known. Returns (offset, milliseconds), or None when
    the list is already at that end. Offset -1 means "the very end" (used while the range is unknown)."""
    if not speed:
        return None
    if pos is None:
        return (-1 if speed > 0 else 0), int(3000 / abs(speed) * 1000)
    pixels, lo, hi = pos
    target = hi if speed > 0 else lo
    distance = abs(target - pixels)
    if distance < 1:
        return None
    return target, max(1, int(distance / abs(speed) * 1000))


def subtask_list(
    subtasks: list, p: Dict[str, str], *, label: str, expanded: bool, on_expand, on_tick,
    money: Callable[[float], str], size: Callable[[float], float] = lambda x: x, disabled: bool = False,
) -> ft.Control:
    """The child tasks on a task card: a "2/5 done" line that opens them, each with its own tick.
    ``on_expand()`` and ``on_tick(sub_id)`` redraw the card."""
    head = ft.Container(
        ink=True, border_radius=6, padding=ft.Padding(0, 2, 8, 2), on_click=lambda _e: on_expand(),
        content=ft.Row(
            [
                ft.Icon(ft.Icons.EXPAND_LESS_ROUNDED if expanded else ft.Icons.EXPAND_MORE_ROUNDED, size=size(18), color=p["primary_text"]),
                ft.Text(label, size=size(12), weight=ft.FontWeight.W_600, color=p["primary_text"]),
            ],
            spacing=4, tight=True,
        ),
    )
    rows: list = [head]
    for sub in subtasks if expanded else []:
        done = bool(sub.get("done"))
        line = [
            ft.Icon(
                ft.Icons.CHECK_BOX_ROUNDED if done else ft.Icons.CHECK_BOX_OUTLINE_BLANK_ROUNDED,
                size=size(19), color=p["success_text"] if done else p["muted"],
            ),
            ft.Text(
                str(sub.get("title", "")), size=size(12.5), color=p["muted"] if done else p["text"], expand=True,
                style=ft.TextStyle(decoration=ft.TextDecoration.LINE_THROUGH) if done else None,
            ),
        ]
        if sub.get("price"):
            line.append(ft.Text(money(float(sub["price"])), size=size(11.5), color=p["muted"]))
        rows.append(ft.Container(
            ink=not disabled, border_radius=6, padding=ft.Padding(2, 4, 6, 4),
            on_click=None if disabled else (lambda _e, sid=sub["id"]: on_tick(sid)),
            content=ft.Row(line, spacing=7),
        ))
    return ft.Column(rows, spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)


def link_dialog(
    page: ft.Page, data_mgr, entry_id: int, *, p: Dict[str, str], t: Callable[..., str],
    money: Callable[[float], str], when: Callable[[str], str], amount: Callable[[dict], float],
    on_changed: Callable[[], None], size: Callable[[float], float] = lambda x: x,
) -> None:
    """Connect purchases: count a smaller one (say a recipe) inside a bigger grocery shop, so its amount
    is not subtracted twice."""
    body = ft.Column([], spacing=6, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def text(value: str, points: float = 12.5, color: str = "", **kw) -> ft.Text:
        return ft.Text(value, size=size(points), color=ink(color or p["text"]), **kw)

    def purchase(item: dict, trailing: ft.Control, on_click=None) -> ft.Control:
        return ft.Container(
            ink=on_click is not None, on_click=on_click, border_radius=8, padding=ft.Padding(10, 6, 6, 6),
            border=ft.Border.all(1, p["border"]),
            content=ft.Row([
                ft.Column([
                    text(str(item.get("description", "")), weight=ft.FontWeight.W_600),
                    text(when(item.get("date", "")), 10.5, p["muted"]),
                ], spacing=0, tight=True, expand=True),
                text(money(amount(item)), weight=ft.FontWeight.BOLD),
                trailing,
            ], spacing=8),
        )

    def title(value: str) -> ft.Control:
        return text(value, 12, p["primary"], weight=ft.FontWeight.BOLD)

    def act(change, *ids):
        def handler(_e):
            change(*ids)
            fill()
            on_changed()
            column.update()
        return handler

    def unlink_button(item: dict) -> ft.Control:
        return ft.IconButton(
            icon=ft.Icons.LINK_OFF_ROUNDED, icon_size=size(18), icon_color=p["danger"], tooltip=t("link_remove"),
            on_click=act(data_mgr.unlink_entry, item["id"]),
        )

    def plus() -> ft.Control:
        return ft.Icon(ft.Icons.ADD_LINK_ROUNDED, size=size(20), color=p["primary_text"])

    limit = 5  # newest purchases shown in each list before "Show more"
    opened: set = set()  # lists shown in full

    def typed(_e):
        fill()
        column.update()

    search = ft.TextField(
        hint_text=t("link_search"), prefix_icon=ft.Icons.SEARCH, dense=True, color=p["text"], text_size=size(12.5), on_change=typed)

    def candidates(key: str, heading_key: str, items: list, link) -> list:
        """One list of purchases to link with: matching the search, newest first, the rest on request."""
        wanted = (search.value or "").strip().casefold()
        found = [e for e in items if wanted in str(e.get("description", "")).casefold()]
        if not found:
            return []
        shown = found if key in opened else found[:limit]

        def more(_e):
            opened.add(key)
            fill()
            column.update()

        rows = [title(t(heading_key)), *(purchase(e, plus(), link(e)) for e in shown)]
        if len(found) > len(shown):
            rows.append(ft.TextButton(content=text(t("link_more", n=len(found) - len(shown)), color=p["primary_text"]), on_click=more))
        return rows

    top = ft.Container(border_radius=8, padding=ft.Padding(10, 6, 6, 6), border=ft.Border.all(1, p["primary"]))  # this purchase
    column = ft.Column([top, search, body], spacing=8, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def fill() -> None:
        search.visible = False
        entry = next((e for e in data_mgr.entries if e.get("id") == entry_id), None)
        if entry is None:
            body.controls = []
            return
        top.content = purchase(entry, ft.Container()).content
        rows: list = []
        parent = data_mgr.linked_parent(entry)
        if parent is not None:
            rows += [title(t("link_part_of")), purchase(parent, unlink_button(entry)), text(t("link_help_done"), 11, p["muted"])]
        else:
            children = data_mgr.linked_children(entry)
            smaller, bigger = data_mgr.link_candidates(entry_id)
            if children:
                rows += [title(t("link_included", total=money(sum(amount(c) for c in children))))]
                rows += [purchase(c, unlink_button(c)) for c in children]
            search.visible = bool(smaller or bigger)
            matches = candidates("smaller", "link_add_smaller", smaller, lambda e: act(data_mgr.link_entry, e["id"], entry_id))
            matches += candidates("bigger", "link_into_bigger", bigger, lambda e: act(data_mgr.link_entry, entry_id, e["id"]))
            rows += matches
            if (smaller or bigger) and not matches:
                rows += [text(t("link_no_match"), 12, p["muted"])]
            if not (children or smaller or bigger):
                rows += [text(t("link_none"), 12, p["muted"])]
            rows.append(text(t("link_help"), 11, p["muted"]))
        body.controls = rows

    fill()
    page.show_dialog(ft.AlertDialog(
        modal=True, scrollable=True, bgcolor=p["surface"],
        title=heading(ft.Icons.LINK_ROUNDED, text(t("link_title"), 15, weight=ft.FontWeight.BOLD), 32),
        content=ft.Container(width=400, content=column),
        actions=[ft.TextButton(content=text(t("link_close")), on_click=lambda _e: page.pop_dialog())],
    ))


class SubtaskEditor:
    """The child tasks in the add/edit task form. ``draft`` is {"items": [...], "new": ""} and is kept up
    to date while typing, so the form can be rebuilt without losing anything."""

    def __init__(self, p: Dict[str, str], draft: dict, *, add_label: str, field: Callable[..., ft.TextField],
                 size: Callable[[float], float] = lambda x: x, style: Optional[Callable] = None,
                 keep_keyboard: bool = False, added: Optional[Callable] = None) -> None:
        self.p, self.draft, self.add_label, self.field, self.size, self.style = p, draft, add_label, field, size, style
        # The phone: Enter goes on to the next empty box and the keyboard stays up. ``added`` is awaited after Enter
        # put a new row above the box being typed in, so the form can scroll the box back into sight.
        self.keep_keyboard, self.added = keep_keyboard, added
        self.control = ft.Column([], spacing=6, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        self._fill()  # not styled: the caller styles the whole form it goes into

    def values(self) -> list:
        """Everything listed, including a title typed but not added yet."""
        typed = self.draft.get("new", "").strip()
        return [*self.draft["items"], *([{"title": typed}] if typed else [])]

    def _enter(self, handler: Callable) -> dict:
        """What makes Enter call ``handler`` without the keyboard closing: a field whose key says "done" gives up
        the focus, one with no action of its own keeps it."""
        if not self.keep_keyboard:
            return {}
        return {"on_submit": handler, "text_input_action": ft.TextInputAction.UNSPECIFIED}

    def _item_row(self, item: dict) -> ft.Row:
        def rename(e):
            item["title"] = e.control.value or ""

        def remove(_e):
            self.draft["items"].remove(item)
            self._refresh()

        async def onward(_e):
            fields = [row.controls[0] for row in self.control.controls]
            after = fields[self.draft["items"].index(item) + 1:]
            await next((f for f in after[:-1] if not (f.value or "").strip()), after[-1]).focus()

        name = self.field(value=item.get("title", ""), on_change=rename, **self._enter(onward))
        name.expand = True
        return ft.Row(
            [name, ft.IconButton(icon=ft.Icons.CLOSE_ROUNDED, icon_size=self.size(18), icon_color=self.p["muted"], on_click=remove)],
            spacing=4,
        )

    def _fill(self, restyle: bool = False) -> None:
        rows: list = [self._item_row(item) for item in self.draft["items"]]

        def typed(e):
            self.draft["new"] = e.control.value or ""

        def add(_e) -> bool:
            title = self.draft.get("new", "").strip()
            if not title:
                return False
            item = {"title": title, "done": False}
            self.draft["items"].append(item)
            self.draft["new"] = ""
            if not self.keep_keyboard:
                self._refresh()
                return True
            # Rebuilding would replace the box being typed in and close the keyboard: put the row above it instead
            row = self._item_row(item)
            if self.style:
                self.style(row)
            self.control.controls.insert(len(self.control.controls) - 1, row)
            new.value = ""
            self.control.update()
            return True

        async def entered(e):
            if add(e) and self.added:
                await self.added()

        enter = self._enter(entered) or {"on_submit": add}
        new = self.field(value=self.draft.get("new", ""), hint_text=self.add_label, on_change=typed, **enter)
        new.expand = True
        rows.append(ft.Row(
            [new, ft.IconButton(icon=ft.Icons.ADD_ROUNDED, icon_size=self.size(22), icon_color=self.p["primary"], tooltip=self.add_label, on_click=add)],
            spacing=4,
        ))
        if restyle and self.style:  # rows made after the form was shown
            for row in rows:
                self.style(row)
        self.control.controls = rows

    def _refresh(self) -> None:
        self._fill(restyle=True)
        self.control.update()


def bottom_sheet(p: Dict[str, str], body: ft.Control, max_height: Optional[int] = None,
                 on_dismiss=None) -> Tuple[ft.BottomSheet, ft.Container]:
    """The sheet that slides up from the bottom of the phone: what every form there opens in."""
    container = ft.Container(content=body, padding=ft.Padding(18, 4, 18, 22), bgcolor=p["surface"])
    if max_height is not None:
        container.height = max_height
    sheet = ft.BottomSheet(
        content=ft.SafeArea(container, avoid_intrusions_top=False),
        bgcolor=p["surface"],
        show_drag_handle=True,
        scrollable=True,
        use_safe_area=True,
        maintain_bottom_view_insets_padding=True,
        on_dismiss=on_dismiss,
    )
    return sheet, container


def form_sheet(p: Dict[str, str], head: ft.Control, controls: List[ft.Control], ok: Optional[ft.Control] = None,
               others: tuple = (), stacked: bool = False) -> ft.BottomSheet:
    """A sheet with a title, the fields, and the main button with any lesser ones beside it (under it when
    ``stacked``). Swiping it down or tapping outside cancels."""
    buttons: List[ft.Control] = [b for b in (ok,) if b is not None]
    for b in (*buttons, *others):
        b.height = 48
    if stacked or not others:
        buttons += list(others)
    else:
        if ok is not None:
            ok.expand = True
        buttons = [ft.Row([*others, *buttons], spacing=8)]
    column = ft.Column([head, *controls, ft.Container(height=2), *buttons], scroll=ft.ScrollMode.ADAPTIVE,
                       spacing=10, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    return bottom_sheet(p, column)[0]


def has_inputs(controls) -> bool:
    """Whether there is anything to fill in: what tells a form from a question."""
    stack = list(controls)
    while stack:
        node = stack.pop()
        if isinstance(node, (ft.TextField, ft.Dropdown, ft.Checkbox, ft.Switch, ft.Slider)):
            return True
        for name in ("content", "controls"):
            value = getattr(node, name, None)
            stack.extend(x for x in (value if isinstance(value, list) else [value]) if isinstance(x, ft.Control))
    return False


def option_chip(p: Dict[str, str], icon: str, label: str, on: bool, on_click, size: float = 13) -> ft.Container:
    """A part of a form that can be switched on. Without ``on_click`` it is fixed as it is."""
    return ft.Container(
        content=ft.Row([ft.Icon(icon, size=size + 3, color=p["primary_text"] if on else p["muted"]),
                        ft.Text(label, size=size, weight=ft.FontWeight.W_600 if on else ft.FontWeight.W_500,
                                color=p["text"] if on else p["muted"])],
                       spacing=5, tight=True),
        bgcolor=ft.Colors.with_opacity(0.14, p["primary"]) if on else p["surface_alt"],
        border=ft.Border.all(1, p["primary"] if on else p["border"]),
        border_radius=999, padding=ft.Padding(11, 7, 13, 7),
        ink=on_click is not None, opacity=1.0 if on_click else 0.55,
        on_click=on_click,
    )


def menu_pill(p: Dict[str, str], icon: str, label: str, size: float = 13, **kw) -> ft.PopupMenuButton:
    """A small button beside a form's title that opens a list of ready-made choices."""
    return ft.PopupMenuButton(
        content=ft.Container(
            ft.Row([ft.Icon(icon, size=size + 3, color=p["primary_text"]),
                    ft.Text(label, size=size, weight=ft.FontWeight.W_600, color=p["text"]),
                    ft.Icon(ft.Icons.ARROW_DROP_DOWN_ROUNDED, size=18, color=p["muted"])],
                   spacing=4, tight=True),
            bgcolor=p["surface_alt"], border=ft.Border.all(1, p["border"]), border_radius=999,
            padding=ft.Padding(11, 7, 7, 7),
        ),
        **kw,
    )


def settings_panel(p: Dict[str, str], controls: list, title: str = "", size: float = 13) -> ft.Container:
    """One framed group on a settings screen."""
    if title:
        controls = [ft.Text(title, size=size, weight=ft.FontWeight.BOLD, color=p["text"]), *controls]
    return ft.Container(
        content=ft.Column(controls, spacing=10, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
        bgcolor=p["surface_alt"], border=ft.Border.all(1, p["border"]), border_radius=12, padding=14,
    )


PLACE_FILE = "last_view.json"  # the tab that was open, per profile and per device (never synced)


def load_place(base_dir: str) -> dict:
    try:
        with open(os.path.join(base_dir, PLACE_FILE), "r", encoding="utf-8") as f:
            place = json.load(f)
        return place if isinstance(place, dict) else {}
    except (OSError, ValueError):
        return {}


def save_place(base_dir: str, place: dict) -> None:
    try:
        write_atomic(os.path.join(base_dir, PLACE_FILE), json.dumps(place))
    except OSError:
        pass  # only a convenience: never in the way of switching tabs


def keep_scroll(shown, fresh) -> bool:
    """Redraw a screen without losing its scroll position: move the freshly built controls into the
    scrolling columns already on screen. False when there is no such column; then show ``fresh``."""
    if type(shown) is not type(fresh):
        return False
    if isinstance(shown, ft.Column) and shown.scroll:
        shown.controls = list(fresh.controls)
        return True
    if isinstance(shown, ft.Container):
        return keep_scroll(shown.content, fresh.content)
    if isinstance(shown, (ft.Row, ft.Column)) and len(shown.controls) == len(fresh.controls):
        kept, controls = False, []
        for old, new in zip(shown.controls, fresh.controls):
            same = keep_scroll(old, new)
            kept = kept or same
            controls.append(old if same else new)
        if kept:
            shown.controls = controls
        return kept
    return False


class AutoScroll:
    """While a dragged task is near the top or bottom of a list, scroll the list that way so the task can
    be carried further than the screen shows.

    Two thin drop zones lie over the list's top and bottom edges, shown only while a task is being dragged
    (they would block clicks otherwise). A task over one of them makes the list glide towards that end; the
    glide is animated by the app window itself, so Python sends one message when the task enters an edge
    and one when it leaves, nothing in between (step-by-step scrolling, or adjusting the speed on every
    pointer movement, queued up messages and made the PC version lag). Zones hide again on any drop;
    after a drop outside the list, the first click on one hides it.
    One AutoScroll serves the list for the app's lifetime; ``wrap`` attaches it to a newly built list."""

    SPEED = 700  # px/s

    def __init__(self, page, zone: float = 48):
        self.page = page
        self.zone = zone
        self.list = None
        self.zones: list = []
        self.gliding = 0  # -1 up, 1 down, 0 still
        self.pos = None  # [pixels, min, max] of the list's scroll range, from its scroll events

    def wrap(self, lst: ft.Control) -> ft.Control:
        self.list = lst
        self.pos = None
        lst.scroll_interval = 250
        lst.on_scroll = self._scrolled
        self.zones = [
            ft.Container(left=0, right=0, top=0, height=self.zone, visible=False, content=self._edge(up=True)),
            ft.Container(left=0, right=0, bottom=0, height=self.zone, visible=False, content=self._edge(up=False)),
        ]
        # Catches a task dropped in a gap between rows, so the zones still go away.
        body = ft.DragTarget(group="todo", content=ft.Container(content=lst, expand=True), on_accept=self.end)
        return ft.Stack([body, *self.zones], expand=True, fit=ft.StackFit.EXPAND)

    def bound(self):
        return self.list, self.zones, self.pos

    def rebind(self, binding) -> None:
        """Point back at the list on screen after a fresh list was built only to take its rows."""
        self.list, self.zones, self.pos = binding

    def _scrolled(self, e) -> None:
        try:
            self.pos = [float(e.pixels), float(e.min_scroll_extent), float(e.max_scroll_extent)]
        except (TypeError, ValueError):
            pass

    def _edge(self, up: bool) -> ft.DragTarget:
        return ft.DragTarget(
            group="todo",
            content=ft.Container(height=self.zone, on_click=self.end),
            on_will_accept=lambda e: self._glide(-1 if up else 1),
            on_leave=self._stop,
            on_accept=self.end,
        )

    def _show(self, on: bool) -> None:
        for zone in self.zones:
            if zone.visible != on:
                zone.visible = on
                try:
                    zone.update()
                except Exception:
                    pass

    def touch(self, _e=None) -> None:
        """A drag is going on: show the zones (until the drop)."""
        self._show(True)
        if self.pos is None and self.list is not None:
            # The list reports its length only when it scrolls: nudge it so the first glide knows how far
            # it can go (otherwise it guesses, and a wrong guess makes it crawl).
            self.page.run_task(self._probe)

    async def _probe(self) -> None:
        try:
            await self.list.scroll_to(delta=1, duration=0)
            await self.list.scroll_to(delta=-1, duration=0)
        except Exception:
            pass

    def end(self, _e=None) -> None:
        self._stop()
        self._show(False)

    def _stop(self, _e=None) -> None:
        if self.gliding:
            self.gliding = 0
            self.page.run_task(self._send, None)

    def _glide(self, direction: int) -> None:
        if direction == self.gliding:
            return
        self.gliding = direction
        self.page.run_task(self._send, glide_plan(direction * self.SPEED, self.pos))

    async def _send(self, plan) -> None:
        if self.list is None:
            return
        try:
            if plan is None:
                await self.list.scroll_to(delta=0, duration=0)  # stops a glide where it is
            else:
                offset, ms = plan
                await self.list.scroll_to(offset=offset, duration=ms, curve=ft.AnimationCurve.LINEAR)
        except Exception:
            pass  # e.g. the list was replaced meanwhile, or a long glide outlived the call's time limit


def picker_locale(lang: str) -> ft.Locale:
    """For the date and time pickers. Plain "en" means US rules, where the week starts on Sunday."""
    return ft.Locale(language_code=lang, country_code="GB" if lang == "en" else None)


class TimeField:
    """A time chosen on a 24-hour clock, never typed. `value` is "HH:MM"."""

    def __init__(
        self, page: ft.Page, p: Dict[str, str], *, label: str, value: str, lang: str,
        cancel: str, confirm: str, disabled: bool = False, on_change=None, look: Optional[Dict] = None,
    ):
        """``look`` overrides the field's style to match the neighbouring date fields: label_size,
        label_weight, text_size, icon_size, height, radius, bgcolor, border, spacing."""
        look = look or {}
        self.value = value
        text = ft.Text(value, size=look.get("text_size", 13), weight=ft.FontWeight.W_500, color=p["text"], expand=True)

        def chosen(value_now: str) -> None:
            self.value = text.value = value_now
            text.update()
            if on_change:
                on_change(self.value)

        def open_picker(_e=None) -> None:
            page.show_dialog(ft.TimePicker(
                value=time.fromisoformat(self.value), hour_format=ft.TimePickerHourFormat.H24,
                locale=picker_locale(lang), help_text=label, cancel_text=cancel, confirm_text=confirm,
                on_change=lambda e: e.control.value and chosen(e.control.value.strftime("%H:%M")),
            ))

        self.open_picker = open_picker
        box = ft.Container(
            content=ft.Row(
                [ft.Icon(ft.Icons.SCHEDULE_ROUNDED, size=look.get("icon_size", 20), color=p["primary_text"]), text,
                 ft.Icon(ft.Icons.ARROW_DROP_DOWN_ROUNDED, size=look.get("icon_size", 20) + 2, color=p["muted"])],
                spacing=look.get("spacing", 6), vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=look.get("bgcolor", p["surface_alt"]), border=ft.Border.all(1, look.get("border", p["border"])),
            border_radius=look.get("radius", 10), height=look.get("height"),
            padding=look.get("padding", ft.Padding(10, 10, 6, 10)), ink=not disabled,
            on_click=None if disabled else open_picker,
        )
        self.control = ft.Column(
            [ft.Text(label, size=look.get("label_size", 12), weight=look.get("label_weight", ft.FontWeight.W_500), color=p["muted"]), box],
            spacing=look.get("label_gap", 4), tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )


def build_scaled_text_theme(scale: float, color: str) -> Optional[ft.TextTheme]:
    """Text sizes for a UI size other than 100%. ``color`` is the theme's text colour: these styles replace
    the built-in ones, and without a colour of their own plain texts are drawn white, even on light themes."""
    if abs(scale - 1.0) < 1e-3:
        return None

    def _ts(base: float) -> ft.TextStyle:
        return ft.TextStyle(size=round(max(10.0, base * scale), 1), color=color)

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
