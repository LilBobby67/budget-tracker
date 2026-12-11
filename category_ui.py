"""Category legend with monthly limits, and the dialog that sets them. Shared by PC and Android."""

from __future__ import annotations

from typing import Any, Callable, Dict, List

import flet as ft

from budget_data_manager import CATEGORIES, contrast_text_for_bg, parse_amount
from translations import tr_category
from ui_kit import heading, titled


def build_category_legend(
    page: ft.Page,
    data_mgr: Any,
    p: Dict[str, str],
    t: Callable[..., str],
    money: Callable[[float], str],
    spent: Dict[str, float],
    colors: Dict[str, str],
    icons: Dict[str, Any],
    on_changed: Callable[[], None],
    size: Callable[[float], float] = lambda x: x,
) -> ft.Control:
    """One row per category with spending or a limit; limited ones show their progress."""
    limits = data_mgr.category_limits
    total = sum(spent.values())
    shown = sorted(
        {c for c, v in spent.items() if v > 0} | set(limits), key=lambda c: spent.get(c, 0.0), reverse=True
    )

    def text(value: str, points: float = 12, color: str = "", bold: bool = False, **kw) -> ft.Text:
        weight = ft.FontWeight.W_600 if bold else None
        return ft.Text(value, size=size(points), color=color or p["text"], weight=weight, **kw)

    def row(cat: str) -> ft.Control:
        amount, limit = spent.get(cat, 0.0), limits.get(cat, 0.0)
        colour = colors.get(cat, "#64748B")
        share = amount / total * 100 if total > 0 else 0.0
        parts: List[ft.Control] = [
            ft.Row(
                [
                    ft.Icon(icons.get(cat, ft.Icons.CATEGORY_ROUNDED), size=size(16), color=colour),
                    text(tr_category(data_mgr.language, cat), 12, bold=True, expand=True),
                    text(f"{money(amount)}  ·  {share:.0f}%", 11.5, bold=True),
                ],
                spacing=6,
            )
        ]
        if limit > 0:
            used = amount / limit
            bar = p["danger"] if used > 1 else (p["warning"] if used >= 0.8 else p["success"])
            note = (
                t("cat_over", over=money(amount - limit)) if used > 1 else t("cat_left", left=money(limit - amount))
            )
            parts.append(
                ft.ProgressBar(value=min(1.0, used), color=bar, bgcolor=p["progress_track"], height=6, border_radius=3)
            )
            parts.append(
                ft.Row(
                    [
                        text(t("cat_of", spent=money(amount), limit=money(limit)), 10.5, p["muted"], expand=True),
                        text(note, 10.5, p["danger"] if used > 1 else p["muted"], used > 1),
                    ],
                    spacing=6,
                )
            )
        return ft.Column(parts, spacing=3, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    rows: List[ft.Control] = [row(c) for c in shown]
    if not data_mgr.view_mode:
        rows.append(
            ft.Row(
                [
                    ft.OutlinedButton(
                        content=titled(ft.Icons.TUNE_ROUNDED, text(t("cat_limits"), 11.5, bold=True), size(15)),
                        on_click=lambda e: open_limits(page, data_mgr, p, t, colors, icons, on_changed, size),
                    )
                ],
                alignment=ft.MainAxisAlignment.CENTER,
            )
        )
    return ft.Column(rows, spacing=9, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)


def open_limits(page, data_mgr, p, t, colors, icons, on_changed, size=lambda x: x) -> None:
    fields = {
        cat: ft.TextField(
            label=tr_category(data_mgr.language, cat),
            value=f"{data_mgr.category_limits[cat]:g}" if cat in data_mgr.category_limits else "",
            prefix_icon=ft.Icon(icons.get(cat, ft.Icons.CATEGORY_ROUNDED), color=colors.get(cat, "#64748B")),
            suffix=ft.Text(data_mgr.currency),
            keyboard_type=ft.KeyboardType.NUMBER,
            dense=True,
        )
        for cat in CATEGORIES
    }

    def save(_e) -> None:
        values, bad = {}, False
        for cat, field in fields.items():
            field.error = None
            raw = (field.value or "").strip()
            if not raw:
                continue
            try:
                values[cat] = parse_amount(raw)
                if values[cat] < 0:
                    raise ValueError
            except ValueError:
                field.error, bad = "!", True
        if bad:
            page.update()
            return
        data_mgr.set_category_limits(values)
        page.pop_dialog()
        on_changed()

    page.show_dialog(
        ft.AlertDialog(
            modal=True,
            bgcolor=p["surface"],
            title=heading(ft.Icons.TUNE_ROUNDED, ft.Text(t("cat_limits"), size=size(15), color=p["text"])),
            content=ft.Container(
                width=340,
                content=ft.Column(
                    [ft.Text(t("cat_limits_hint"), size=size(11.5), color=p["muted"]), *fields.values()],
                    spacing=10,
                    tight=True,
                    scroll=ft.ScrollMode.AUTO,
                ),
            ),
            actions=[
                ft.TextButton(content=ft.Text(t("cal_cancel"), color=p["primary_text"]), on_click=lambda e: page.pop_dialog()),
                ft.FilledButton(
                    content=ft.Text(t("cat_save"), color=contrast_text_for_bg(p["primary"])),
                    bgcolor=p["primary"],
                    on_click=save,
                ),
            ],
        )
    )
