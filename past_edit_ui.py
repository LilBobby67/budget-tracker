"""Fixing a mistake in an old period: the unlock button, its confirmation, and the automatic lock.

Shared by the PC and Android apps. An old period is read-only by default. Unlocking it lets
purchases and extra income be changed, and it locks again by itself (see ``budget_data_manager``).
Nothing here is saved: a restart always starts locked.
"""
from __future__ import annotations

import threading
from typing import Any, Callable, Dict, Optional

import flet as ft

from budget_data_manager import PAST_EDIT_IDLE_SEC, contrast_text_for_bg
from translations import nice_date
from ui_kit import heading

_watch: Dict[str, Any] = {"timer": None, "month": ""}


def minutes() -> int:
    return max(1, round(PAST_EDIT_IDLE_SEC / 60))


def editing(data_mgr) -> bool:
    """An old period is open and unlocked."""
    return bool(data_mgr.view_mode and not data_mgr.entries_locked)


def banner_text(data_mgr, t: Callable[..., str]) -> Optional[str]:
    if not editing(data_mgr):
        return None
    return t("past_banner", period=data_mgr.format_period(data_mgr.active_display_month, compact=True), minutes=minutes())


def locked_note(data_mgr, t: Callable[..., str]) -> str:
    """The toast for editing that locked itself again."""
    return t("past_discarded_toast") if data_mgr.last_discarded else t("past_locked_toast")


def stop_watching() -> None:
    timer, _watch["timer"] = _watch["timer"], None
    if timer is not None:
        timer.cancel()


def watch(data_mgr, on_locked: Callable[[], None]) -> None:
    """Call ``on_locked`` once the unlock has run out. Each change keeps it open a little longer."""
    stop_watching()
    _watch["month"] = data_mgr.active_display_month

    def arm(seconds: float) -> None:
        timer = threading.Timer(seconds, tick)
        timer.daemon = True
        _watch["timer"] = timer
        timer.start()

    def tick() -> None:
        _watch["timer"] = None
        if not data_mgr.view_mode or data_mgr.active_display_month != _watch["month"]:
            return  # another period is on screen: it was locked when it was left
        left = data_mgr.past_seconds_left()
        if left > 0:
            arm(left + 0.5)
            return
        data_mgr.lock_past()
        on_locked()

    arm(data_mgr.past_seconds_left() + 0.5)


def lock_when_leaving(data_mgr, on_locked: Callable[[], None]) -> None:
    """The app went to the background."""
    if data_mgr.lock_past():
        stop_watching()
        on_locked()


def _changes_view(data_mgr, t, p, fmt_money, changes, impact) -> ft.Control:
    sign = {"added": "+", "removed": "−", "changed": "~"}
    rows: list = []
    for c in changes:
        what = c["label"] or t("past_no_name")
        if c["op"] == "changed":
            money = f"{fmt_money(c['old'])} → {fmt_money(c['new'])}" if abs(c["old"] - c["new"]) >= 0.005 else fmt_money(c["new"])
        else:
            money = fmt_money(c["new"] if c["new"] is not None else c["old"])
        rows.append(ft.Text(f"{sign[c['op']]} {what} · {nice_date(data_mgr.language, c['date'])} · {money}", size=13, color=p["text"]))
    rows.append(ft.Divider(height=10, color=p["border"]))
    rows.append(ft.Text(t("past_impact_title"), size=13, weight=ft.FontWeight.BOLD, color=p["text"]))
    if not impact:
        rows.append(ft.Text(t("past_nochange_msg"), size=13, color=p["muted"]))
    for c in impact:
        delta = c["new"] - c["old"]
        line = t(
            "past_carry_msg", period=c["label"], old=fmt_money(c["old"]), new=fmt_money(c["new"]),
            delta=("+" if delta >= 0 else "−") + fmt_money(abs(delta)),
        )
        rows.append(ft.Text(line + (f" — {t('past_current_mark')}" if c["current"] else ""), size=13, color=p["text"]))
    return ft.Container(width=420, content=ft.Column(rows, spacing=4, tight=True, scroll=ft.ScrollMode.AUTO), height=min(380, 70 + 24 * (len(changes) + len(impact) + 2)))


def edit_buttons(
    page: ft.Page,
    data_mgr,
    t: Callable[..., str],
    p: Dict[str, str],
    fmt_money: Callable[[float], str],
    *,
    on_changed: Callable[[], None],
    on_locked: Callable[[], None],
    on_saved: Callable[[], None],
    size: float = 12,
) -> list:
    """The buttons for the banner of an old period: Unlock, or Save and Cancel while editing.
    Empty when the period can't be unlocked."""
    if not data_mgr.can_unlock_past():
        return []
    if editing(data_mgr):
        def cancel(_e=None) -> None:
            data_mgr.lock_past()  # throws the draft away
            stop_watching()
            on_locked()

        def confirm(_e=None) -> None:
            page.pop_dialog()
            try:
                data_mgr.commit_past()
            except Exception:
                stop_watching()
                on_changed()  # the error was reported; a stale file was reloaded
                return
            stop_watching()
            on_saved()

        def save(_e=None) -> None:
            changes = data_mgr.past_changes()
            if not changes:  # nothing to save: just leave edit mode
                cancel()
                return
            page.show_dialog(ft.AlertDialog(
                modal=True,
                bgcolor=p["surface"],
                title=heading(ft.Icons.SAVE_OUTLINED, ft.Text(
                    t("past_save_title", period=data_mgr.format_period(data_mgr.active_display_month, compact=True)),
                    size=16, color=p["text"])),
                content=_changes_view(data_mgr, t, p, fmt_money, changes, data_mgr.past_impact()),
                actions=[
                    ft.TextButton(content=ft.Text(t("cal_cancel")), on_click=lambda _e: page.pop_dialog()),
                    ft.FilledButton(
                        content=ft.Text(t("past_confirm_btn"), weight=ft.FontWeight.BOLD),
                        bgcolor=p["primary"], color=contrast_text_for_bg(p["primary"]), on_click=confirm,
                    ),
                ],
            ))

        return [
            ft.FilledButton(
                content=ft.Text(t("past_save_btn"), size=size, weight=ft.FontWeight.BOLD),
                icon=ft.Icons.SAVE_OUTLINED, bgcolor=p["primary"], color=contrast_text_for_bg(p["primary"]), on_click=save),
            ft.OutlinedButton(content=ft.Text(t("past_cancel_btn"), size=size, weight=ft.FontWeight.W_600), on_click=cancel),
        ]

    def unlock(_e=None) -> None:
        page.pop_dialog()
        if data_mgr.unlock_past():
            watch(data_mgr, on_locked)
            on_changed()

    def ask(_e=None) -> None:
        page.show_dialog(ft.AlertDialog(
            modal=True,
            bgcolor=p["surface"],
            title=heading(ft.Icons.EDIT_OUTLINED, ft.Text(t("past_confirm_title"), size=16, color=p["text"])),
            content=ft.Text(
                t("past_confirm_msg", period=data_mgr.format_period(data_mgr.active_display_month, compact=True), minutes=minutes()),
                size=13, color=p["text"],
            ),
            actions=[
                ft.TextButton(content=ft.Text(t("cal_cancel")), on_click=lambda _e: page.pop_dialog()),
                ft.FilledButton(
                    content=ft.Text(t("past_unlock_btn"), weight=ft.FontWeight.BOLD),
                    bgcolor=p["primary"],
                    color=contrast_text_for_bg(p["primary"]),
                    on_click=unlock,
                ),
            ],
        ))

    return [ft.FilledButton(
        content=ft.Text(t("past_unlock_btn"), size=size, weight=ft.FontWeight.BOLD),
        icon=ft.Icons.EDIT_OUTLINED,
        bgcolor=p["primary"],
        color=contrast_text_for_bg(p["primary"]),
        on_click=ask,
    )]
