"""Data-safety UI shared by the PC and Android apps: refused actions, recovery, backup, old rates."""

from __future__ import annotations

import asyncio
import os
import time
from datetime import date
from typing import Any, Callable, Dict, Optional

import flet as ft

from ui_kit import heading
from flet.messaging.session import Session

import reminders
import updater
from storage import BudgetError

Translate = Callable[..., str]


def _install_error_guard() -> None:
    """Flet treats any exception in a handler as a crashed session. A BudgetError is a refusal
    that was already shown to the user, so it must only abort the handler."""
    if getattr(Session, "_budget_guard", False):
        return
    original = Session.error

    def error(self, message: str):
        if "BudgetError: " not in message:
            original(self, message)

    Session.error = error
    Session._budget_guard = True


def show_recovery(page: ft.Page, data_mgr: Any, t: Translate, toast: Callable, refresh: Callable) -> None:
    files = ", ".join(os.path.basename(p) for p in data_mgr.damaged + data_mgr.unreadable)

    def restore(_e):
        page.pop_dialog()
        restored, failed = data_mgr.restore_damaged()
        if restored:
            refresh()
            toast(t("recover_done", files=", ".join(restored)), kind="ok")
        if failed:
            toast(t("recover_none", files=", ".join(failed)), kind="warn")

    page.show_dialog(
        ft.AlertDialog(
            modal=True,
            title=heading(ft.Icons.WARNING_AMBER_ROUNDED, ft.Text(t("recover_title"))),
            content=ft.Text(t("recover_body", files=files)),
            actions=[
                ft.TextButton(content=ft.Text(t("cal_cancel")), on_click=lambda _e: page.pop_dialog()),
                ft.FilledButton(content=ft.Text(t("recover_btn")), on_click=restore),
            ],
        )
    )


def attach(page: ft.Page, data_mgr: Any, t: Translate, toast: Callable, refresh: Callable) -> None:
    """Call once after the first render."""
    _install_error_guard()

    def on_refused(err: BudgetError) -> None:
        if err.code in ("stale", "period_rolled"):
            data_mgr.rollover_notice = None
            refresh()
        if err.code == "damaged":
            show_recovery(page, data_mgr, t, toast, refresh)
        else:
            toast(str(err), kind="warn")

    data_mgr.error_listener = on_refused
    data_mgr.auto_backup()
    reminders.startup(page, data_mgr, t, toast)
    if data_mgr.damaged:
        show_recovery(page, data_mgr, t, toast, refresh)
    elif data_mgr.backup_failed:
        toast(t("data_backup_warning"), kind="warn")
    if updater.can_self_update() and updater.take_failed_update():
        toast(t("upd_swap_failed"), kind="warn")


def _picker(page: ft.Page) -> ft.FilePicker:
    existing = getattr(page, "_budget_backup_picker", None)
    if existing is None:
        existing = ft.FilePicker()
        page.services.append(existing)
        page._budget_backup_picker = existing
    return existing


def build_backup_section(
    page: ft.Page,
    data_mgr: Any,
    t: Translate,
    refresh: Callable,
    *,
    mobile: bool,
    fs: Callable[[float], float] = lambda x: x,
) -> ft.Control:
    status = ft.Text("", size=fs(11.5))

    def say(message: str) -> None:
        status.value = message
        try:
            status.update()
        except Exception:
            pass

    async def export(_e=None):
        try:
            payload = data_mgr.export_backup(include_food=True)
            path = await _picker(page).save_file(
                file_name=f"budget_backup_{date.today().isoformat()}.json",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["json"],
                src_bytes=payload,
            )
            if not path:
                return
            if not mobile:
                with open(path, "wb") as f:
                    f.write(payload)
            say(t("data_exported"))
        except Exception as err:
            say(t("data_failed", err=err))

    async def restore(_e=None):
        try:
            files = await _picker(page).pick_files(
                file_type=ft.FilePickerFileType.CUSTOM, allowed_extensions=["json"], with_data=True
            )
            if not files:
                return
            raw = files[0].bytes
            if raw is None:
                with open(files[0].path, "rb") as f:
                    raw = f.read()
        except Exception as err:
            say(t("data_failed", err=err))
            return

        ask_restore(raw)

    def ask_restore(raw: bytes) -> None:
        def confirm(_ev):
            page.pop_dialog()
            try:
                data_mgr.restore_backup(raw)
            except BudgetError as err:
                say(str(err))
                return
            except OSError as err:
                say(t("data_failed", err=err))
                return
            refresh()
            say(t("data_restored"))

        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=heading(ft.Icons.SYNC_ROUNDED, ft.Text(t("data_restore"))),
                content=ft.Text(t("data_restore_confirm")),
                actions=[
                    ft.TextButton(content=ft.Text(t("cal_cancel")), on_click=lambda _ev: page.pop_dialog()),
                    ft.FilledButton(content=ft.Text(t("data_restore")), on_click=confirm),
                ],
            )
        )

    def show_automatic(_e=None):
        def pick(path: str):
            def handler(_ev):
                page.pop_dialog()
                try:
                    with open(path, "rb") as f:
                        raw = f.read()
                except OSError as err:
                    say(t("data_failed", err=err))
                    return
                ask_restore(raw)

            return handler

        saved = data_mgr.list_auto_backups()
        rows = [
            ft.OutlinedButton(content=ft.Text(day, size=fs(12.5)), width=fs(240), on_click=pick(path))
            for day, path in saved
        ]
        note = ft.Text(t("data_auto_note" if saved else "data_auto_none"), size=fs(11.5))
        page.show_dialog(
            ft.AlertDialog(
                title=heading(ft.Icons.HISTORY_ROUNDED, ft.Text(t("data_auto"))),
                content=ft.Column([note, *rows], tight=True, spacing=8, width=fs(280), scroll=ft.ScrollMode.AUTO),
                actions=[ft.TextButton(content=ft.Text(t("cal_cancel")), on_click=lambda _ev: page.pop_dialog())],
            )
        )

    return ft.Column(
        [
            ft.Text(t("data_section"), size=fs(13), weight=ft.FontWeight.BOLD),
            ft.Row(
                [
                    ft.OutlinedButton(content=ft.Text(t("data_export"), size=fs(11.5)), on_click=export),
                    ft.OutlinedButton(content=ft.Text(t("data_restore"), size=fs(11.5)), on_click=restore),
                    ft.OutlinedButton(content=ft.Text(t("data_auto"), size=fs(11.5)), on_click=show_automatic),
                ],
                spacing=8,
                wrap=True,
            ),
            status,
        ],
        spacing=6,
    )


def format_age(seconds: float) -> str:
    if seconds < 3600:
        return f"{max(0, int(seconds // 60))} min"
    if seconds < 48 * 3600:
        return f"{int(seconds // 3600)} h"
    return f"{int(seconds // 86400)} d"


async def convert_foreign(
    page: ft.Page, data_mgr: Any, t: Translate, toast: Callable, amount: float, currency: str
) -> Optional[Dict[str, Any]]:
    """Look up the rate without freezing the UI.

    Returns the entry fields to save, or None if there is no rate or the user refused an old one.
    """
    if getattr(page, "_budget_fx_busy", False):
        return None
    page._budget_fx_busy = True
    try:
        toast(t("fx_fetching"), kind="info")
        quote = await asyncio.to_thread(data_mgr.quote_conversion, amount, currency)
        if quote is None:
            toast(t("fx_unavailable"), kind="warn")
            return None
        info = {
            "main": data_mgr.currency,
            "cur": currency,
            "rate": f"{quote['rate']:.4f}",
            "age": format_age(time.time() - quote["ts"]),
        }
        if quote["stale"]:
            answer: asyncio.Future = asyncio.get_running_loop().create_future()

            def choose(use: bool):
                page.pop_dialog()
                if not answer.done():
                    answer.set_result(use)

            page.show_dialog(
                ft.AlertDialog(
                    modal=True,
                    title=heading(ft.Icons.CURRENCY_EXCHANGE_ROUNDED, ft.Text(t("fx_stale_title"))),
                    content=ft.Text(t("fx_stale_body", **info)),
                    actions=[
                        ft.TextButton(content=ft.Text(t("cal_cancel")), on_click=lambda _e: choose(False)),
                        ft.FilledButton(content=ft.Text(t("fx_stale_use")), on_click=lambda _e: choose(True)),
                    ],
                )
            )
            if not await answer:
                return None
        toast(t("fx_used", **info), kind="info")
        return {
            "price": quote["amount"],
            "orig_currency": currency,
            "orig_amount": amount,
            "fx_rate": quote["rate"],
            "fx_ts": quote["ts"],
        }
    finally:
        page._budget_fx_busy = False
