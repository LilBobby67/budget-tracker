"""Visual vocabulary of the PC UI: emoji-free labels, icon pairing and calmer theme tokens."""

from __future__ import annotations

import re
from typing import Callable, Dict, Optional

import flet as ft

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


def titled(icon: str, text: ft.Text, size: float = 16) -> ft.Row:
    """Put a small outline icon in front of a heading or button label."""
    expand, text.expand = text.expand, None
    if expand:
        text.expand = True
    return ft.Row(
        [ft.Icon(icon, size=size, color=text.color), text],
        spacing=6,
        expand=expand,
        tight=not expand,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )


def refine_palette(p: Dict[str, str]) -> Dict[str, str]:
    """Same theme colours, applied with restraint: hairline borders and neutral surfaces."""
    p = dict(p)
    surface, alt, muted, text = p["surface"], p["surface_alt"], p["muted"], p["text"]
    hairline = blend_hex_colors(surface, p["border"], 0.55)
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
    for name in ("badge_rec", "badge_bill", "badge_day", "badge_need", "chip_want", "chip_need"):
        p[name + "_bg"] = alt
        p[name + "_fg"] = muted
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
        border=ft.Border.only(bottom=ft.BorderSide(2, p["primary"] if active else with_alpha(p["primary"], 0.0))),
        padding=ft.Padding(10, 9, 10, 8),
        ink=True,
        on_click=on_click,
    )
