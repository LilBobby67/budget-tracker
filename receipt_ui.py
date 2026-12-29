"""Receipt scanning on screen: its Settings box and the wording of what can go wrong."""
from __future__ import annotations

import asyncio
from typing import Any, Callable, Dict

import flet as ft

import receipt_scan
from budget_data_manager import contrast_text_for_bg


def receipt_scan_error(t: Callable[..., str], err: receipt_scan.ScanError) -> str:
    return t(f"scan_err_{err.reason}", detail=err.detail or "?")


def build_receipt_settings(page: ft.Page, folder: str, t: Callable[..., str], p: Dict[str, str],
                           toast: Callable[..., Any], repaint: Callable[[], None]) -> ft.Control:
    saved = bool(receipt_scan.load_key(folder))
    key_in = ft.TextField(label=t("scan_key_label"), password=True, can_reveal_password=True, color=p["text"],
                          autocorrect=False, enable_suggestions=False)
    save_label = ft.Text(t("scan_save"), size=13, weight=ft.FontWeight.W_600)
    save_btn = ft.FilledButton(content=save_label, bgcolor=p["primary"], color=contrast_text_for_bg(p["primary"]))

    async def save(_e=None):
        key = (key_in.value or "").strip()
        if not receipt_scan.usable_key(key):
            key_in.error = t("scan_err_key")
            page.update()
            return
        key_in.error, save_btn.disabled, save_label.value = None, True, t("scan_checking")
        page.update()
        try:
            await asyncio.to_thread(receipt_scan.check_key, key)
        except receipt_scan.ScanError as err:
            save_btn.disabled, save_label.value = False, t("scan_save")
            key_in.error = receipt_scan_error(t, err)
            page.update()
            return
        receipt_scan.save_key(folder, key)
        toast(t("scan_key_ok"), kind="ok")
        repaint()

    async def get_key(_e=None):
        launcher = getattr(page, "_budget_url_launcher", None)
        if launcher is None:
            launcher = ft.UrlLauncher()
            page.services.append(launcher)
            page._budget_url_launcher = launcher
        await launcher.launch_url(receipt_scan.KEY_PAGE)

    def remove(_e=None):
        receipt_scan.save_key(folder, "")
        toast(t("scan_key_removed"), kind="info")
        repaint()

    save_btn.on_click = save
    return ft.Column([
        ft.Text(t("scan_help"), size=12.5, color=p["muted"]),
        ft.TextButton(content=ft.Text(t("scan_get_key")), icon=ft.Icons.OPEN_IN_NEW_ROUNDED, on_click=get_key),
        *([ft.Text(t("scan_key_saved"), size=12.5, color=p["text"])] if saved else []),
        key_in,
        save_btn,
        *([ft.OutlinedButton(content=ft.Text(t("scan_remove")), on_click=remove)] if saved else []),
    ], spacing=8, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
