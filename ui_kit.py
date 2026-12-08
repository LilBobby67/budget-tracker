"""Visual vocabulary of the PC UI: emoji-free labels, icon pairing and calmer theme tokens."""

from __future__ import annotations

import re
from datetime import time
from typing import Callable, Dict, Optional

import flet as ft

from budget_data_manager import contrast_text_for_bg
from charts import blend_hex_colors, with_alpha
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
_backgrounds: list = []  # page/box colours of the theme on screen, set by refine_palette


def _luminance(color: str) -> float:
    channels = []
    for i in (0, 2, 4):
        c = int(color.lstrip("#")[i : i + 2], 16) / 255
        channels.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(a: str, b: str) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def readable(color: str, backgrounds: Optional[list] = None) -> str:
    """``color`` darkened or lightened until it stands out on every background of the theme."""
    grounds = _backgrounds if backgrounds is None else backgrounds
    if not grounds or not (isinstance(color, str) and color.startswith("#") and len(color) == 7):
        return color
    target = "#000000" if _luminance(grounds[0]) > 0.18 else "#FFFFFF"
    for step in range(0, 21):
        candidate = blend_hex_colors(color, target, step / 20)
        if min(contrast_ratio(candidate, g) for g in grounds) >= MIN_ICON_CONTRAST:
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


PRESET_EMOJIS = [
    "🎮", "🕹️", "☕", "🍔", "🍕", "🥗", "🛒", "🍺", "🥤", "🍫", "⛽", "🚗", "🚌", "🚕", "✈️",
    "🎬", "🎵", "📺", "📚", "🎁", "👕", "👟", "💄", "💊", "🏋️", "🐶", "🏠", "💡", "📱", "💻",
]


def with_emoji(label: str, emoji: str) -> str:
    """Label with ``emoji`` in front, replacing a leading emoji. Empty ``emoji`` removes it."""
    rest = label.strip()
    match = _EMOJI.match(rest)
    if match:
        rest = rest[match.end():].strip()
    return f"{emoji} {rest}".strip()


def emoji_picker(on_pick: Callable[[str], None], p: Dict[str, str], size: float = 16) -> ft.Row:
    """Wrapping row of emoji buttons plus a 'none' button."""
    def cell(content: ft.Control, value: str) -> ft.Container:
        return ft.Container(content=content, padding=4, border_radius=6, ink=True, on_click=lambda _e: on_pick(value))

    items = [cell(ft.Icon(ft.Icons.BLOCK_ROUNDED, size=size, color=p["muted"]), "")]
    items += [cell(ft.Text(e, size=size), e) for e in PRESET_EMOJIS]
    return ft.Row(items, wrap=True, spacing=2, run_spacing=2)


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


def tag(label: str, hue: str, p: Dict[str, str], size: float) -> ft.Container:
    """Small, faintly tinted label."""
    return ft.Container(
        content=ft.Text(label, size=size, weight=ft.FontWeight.W_500, color=blend_hex_colors(p["text"], hue, 0.6)),
        bgcolor=with_alpha(hue, 0.12),
        border_radius=6,
        padding=ft.Padding.symmetric(horizontal=7, vertical=1),
    )


DUE_HUE, OVERDUE_HUE, REMINDER_HUE = "#2563EB", "#E11D48", "#9333EA"


def date_badge(icon: str, label: str, hue: str, p: Dict[str, str], size: float) -> ft.Container:
    """A task's date label: the icon and colour tell a due date from a reminder at a glance."""
    ink = blend_hex_colors(p["text"], hue, 0.75)
    return ft.Container(
        content=ft.Row(
            [ft.Icon(icon, size=size + 3, color=ink), ft.Text(label, size=size, weight=ft.FontWeight.W_600, color=ink)],
            spacing=4,
            tight=True,
        ),
        bgcolor=with_alpha(hue, 0.14),
        border=ft.Border.all(1, with_alpha(hue, 0.45)),
        border_radius=6,
        padding=ft.Padding.symmetric(horizontal=7, vertical=2),
    )


FOLDER_COLORS = ["#E5484D", "#F97316", "#F59E0B", "#10B981", "#14B8A6", "#3B82F6", "#8B5CF6", "#EC4899"]


def folder_look(color: str, p: Dict[str, str]) -> Dict[str, object]:
    """Container colours of a folder header: faint tint and a stripe, or the plain look without a colour."""
    if not color:
        return {"bgcolor": p["surface_alt"], "border": ft.Border.all(1, p["border"])}
    edge = ft.BorderSide(1, with_alpha(color, 0.55))
    return {
        "bgcolor": blend_hex_colors(p["surface_alt"], color, 0.16),
        "border": ft.Border(left=ft.BorderSide(5, color), top=edge, right=edge, bottom=edge),
    }


def header_look(hue: str, p: Dict[str, str]) -> Dict[str, object]:
    """Main section headers: a clearly tinted band with a thick stripe, unlike the rows and folders below."""
    edge = ft.BorderSide(1, with_alpha(hue, 0.7))
    return {
        "bgcolor": blend_hex_colors(p["surface"], hue, 0.24),
        "border": ft.Border(left=ft.BorderSide(6, hue), top=edge, right=edge, bottom=edge),
    }


def heading(icon, text: ft.Text, size: float = 38) -> ft.Row:
    """Popup and sheet title: the icon in a tinted rounded square, then the text."""
    warns = str(text.color or "").upper() in _WARNING_TEXT
    hue = text.color if warns else icon_color(icon, "#6366F1")
    expand, text.expand = text.expand, True
    text.weight = ft.FontWeight.BOLD
    return ft.Row(
        [
            ft.Container(
                content=ft.Icon(icon, size=size * 0.55, color=hue),
                width=size,
                height=size,
                border_radius=10,
                bgcolor=with_alpha(hue, 0.14),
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
    _WARNING_TEXT.update(str(p[key]).upper() for key in ("warning", "danger") if key in p)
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
        "outlined_button_theme": ft.OutlinedButtonTheme(style=rounded),
        "text_button_theme": ft.TextButtonTheme(style=rounded),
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


def style_popups(page, palette: Callable[[], Dict[str, str]]) -> None:
    """Run `style_fields` on every dialog and sheet the page opens."""
    show = page.show_dialog

    def show_styled(dialog):
        style_fields(dialog, palette())
        return show(dialog)

    object.__setattr__(page, "show_dialog", show_styled)


_WARNING_TEXT: set = set()


def months_picker(choice: Dict, labels, title: str, p: Dict[str, str], size: float = 12, disabled: bool = False) -> ft.Column:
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
        [ft.Switch(label=title, label_text_style=ft.TextStyle(color=p["text"]), value=bool(choice["only"]), disabled=disabled, on_change=switched), grid],
        spacing=6,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )


def color_picker(current: str, on_pick: Callable[[str], None], p: Dict[str, str], size: float = 24) -> ft.Row:
    """Swatches plus a 'no colour' choice; the selected one is ringed."""
    row = ft.Row(wrap=True, spacing=6, run_spacing=6)

    def draw(selected: str):
        def swatch(value: str) -> ft.Container:
            return ft.Container(
                width=size,
                height=size,
                border_radius=size / 2,
                bgcolor=value or None,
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
    p = dict(p)
    # Pull the page background and the boxes on it further apart.
    r, g, b = (int(p["bg"].lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))
    if 0.299 * r + 0.587 * g + 0.114 * b < 128:  # dark theme
        p["bg"] = blend_hex_colors(p["bg"], "#000000", 0.45)
        p["surface"] = blend_hex_colors(p["surface"], "#FFFFFF", 0.04)
    else:
        p["bg"] = blend_hex_colors(p["bg"], "#0F172A", 0.10)
        p["surface"] = blend_hex_colors(p["surface"], "#FFFFFF", 0.55)
    surface, alt, muted, text = p["surface"], p["surface_alt"], p["muted"], p["text"]
    _backgrounds[:] = [surface, p["bg"], alt]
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
        btn_paid_fg=p["success"],
        btn_unpaid_bg="transparent",
        btn_unpaid_fg=muted,
    )
    # Tags keep their own hue, as a faint tint.
    tints = {"badge_rec": "#8B5CF6", "badge_bill": "#3B82F6", "badge_day": "#10B981",
             "badge_need": "#10B981", "badge_want": "#F59E0B"}
    for name, hue in tints.items():
        p[name + "_bg"] = blend_hex_colors(surface, hue, 0.13)
        p[name + "_fg"] = blend_hex_colors(text, hue, 0.6)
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


def picker_locale(lang: str) -> ft.Locale:
    """For the date and time pickers. Plain "en" means US rules, where the week starts on Sunday."""
    return ft.Locale(language_code=lang, country_code="GB" if lang == "en" else None)


class TimeField:
    """A time chosen on a 24-hour clock, never typed. `value` is "HH:MM"."""

    def __init__(
        self, page: ft.Page, p: Dict[str, str], *, label: str, value: str, lang: str,
        cancel: str, confirm: str, disabled: bool = False, on_change=None,
    ):
        self.value = value
        text = ft.Text(value, size=13, weight=ft.FontWeight.W_500, color=p["text"], expand=True)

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
                [ft.Icon(ft.Icons.SCHEDULE_ROUNDED, size=20, color=p["primary"]), text,
                 ft.Icon(ft.Icons.ARROW_DROP_DOWN_ROUNDED, size=22, color=p["muted"])],
                spacing=6,
            ),
            bgcolor=p["surface_alt"], border=ft.Border.all(1, p["border"]), border_radius=10,
            padding=ft.Padding(10, 10, 6, 10), ink=not disabled, on_click=None if disabled else open_picker,
        )
        self.control = ft.Column(
            [ft.Text(label, size=12, weight=ft.FontWeight.W_500, color=p["muted"]), box],
            spacing=4, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )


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
