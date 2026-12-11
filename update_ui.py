"""Shared 'App updates' block for the Settings screens of the PC and Android apps."""

from __future__ import annotations

import asyncio
import os
from typing import Callable, Dict, Optional

import flet as ft

from ui_kit import heading

import app_version
import updater
from app_version import APP_VERSION


def _launcher(page: ft.Page) -> ft.UrlLauncher:
    existing = getattr(page, "_budget_url_launcher", None)
    if existing is None:
        existing = ft.UrlLauncher()
        page.services.append(existing)
        page._budget_url_launcher = existing
    return existing


def _installer(page: ft.Page):
    """The service that opens Android's installer, or None where the build does not have it."""
    if page.platform != ft.PagePlatform.ANDROID:
        return None
    existing = getattr(page, "_budget_apk_installer", False)
    if existing is False:
        try:
            import flet_apk_install

            existing = flet_apk_install.ApkInstaller()
            page.services.append(existing)
        except Exception:
            existing = None
        page._budget_apk_installer = existing
    return existing


def build_update_section(
    page: ft.Page,
    p: Dict[str, str],
    t: Callable[..., str],
    *,
    mobile: bool,
    fs: Callable[[float], float] = lambda x: x,
    found: Optional[Dict[str, str]] = None,
) -> ft.Control:
    """`found` is a newer release already looked up: show it with its install button only."""
    test_build = app_version.TEST_BUILD
    if test_build and not (mobile and _installer(page)):
        return ft.Text(t("upd_test_build"), size=fs(12), color=p["muted"])
    if mobile:
        # We are running, so any APK left from a previous update is no longer needed.
        removed_at_start = updater.cleanup_downloaded_apks()
    status = ft.Text("", size=fs(11.5), color=p["muted"])
    action_slot = ft.Row([], spacing=8)
    busy = {"v": False}
    info_ref: Dict[str, Dict[str, str]] = {}

    def _set(msg: str, color: str = ""):
        status.value = msg
        status.color = color or p["muted"]
        try:
            status.update()
        except Exception:
            pass

    def _set_actions(*controls: ft.Control):
        action_slot.controls = list(controls)
        try:
            action_slot.update()
        except Exception:
            pass

    async def _android_install(info: Dict[str, str]):
        """Download the update into the app's own folder, check it, and open Android's installer."""
        installer = _installer(page)
        try:
            if not await installer.can_install():  # Android asks once, in its own settings page
                _set(t("upd_allow_install"), p["warning"])
                await installer.allow_settings()
                return
            _set(t("upd_downloading"), p["muted"])
            _set_actions()
            path = os.path.join(updater.private_update_dir(), updater.APK_UPDATE_NAME)
            sha = await asyncio.to_thread(
                updater.fetch_expected_sha256, info["sums_url"], updater.APK_ASSET, info["sig_url"], info["version"]
            )
            await asyncio.to_thread(updater.download_verified, info["apk_url"], path, sha)
            await installer.install(path)
            _set(t("upd_android_installing"), p["success"])
        except updater.UpdateError as err:
            _set(t("upd_failed", err=err), p["danger"])
        except Exception as err:  # the installer could not be opened: let the browser download it instead
            _set(t("upd_failed", err=err), p["warning"])
            await _launcher(page).launch_url(info["apk_url"])

    async def _test_installer(_e=None):
        """Test build only: run the whole install on the latest release, whatever its version."""
        if busy["v"]:
            return
        busy["v"] = True
        try:
            _set(t("upd_checking"))
            info = await asyncio.to_thread(updater.check_latest)
            if not info["apk_url"]:
                _set(t("upd_failed", err="no APK in release"), p["danger"])
                return
            await _android_install(info)
        except updater.UpdateError:
            _set(t("upd_offline"), p["warning"])
        finally:
            busy["v"] = False

    async def _confirm_install(_e=None):
        if mobile:
            await _download_and_install()
            return

        async def _go(_ev):
            page.pop_dialog()
            await _download_and_install()

        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                bgcolor=p.get("surface"),
                title=heading(ft.Icons.SYSTEM_UPDATE_ROUNDED, ft.Text(t("upd_confirm_title"), size=fs(15), weight=ft.FontWeight.BOLD, color=p["text"])),
                content=ft.Text(t("upd_confirm_body"), size=fs(13), color=p["text"]),
                actions=[
                    ft.TextButton(content=ft.Text(t("cal_cancel"), size=fs(12)), on_click=lambda _ev: page.pop_dialog()),
                    ft.FilledButton(
                        content=ft.Text(t("upd_btn_install"), size=fs(12), weight=ft.FontWeight.BOLD),
                        bgcolor=p["primary"],
                        color="#FFFFFF",
                        on_click=_go,
                    ),
                ],
            )
        )

    async def _download_and_install(_e=None):
        if busy["v"]:
            return
        info = info_ref["info"]
        busy["v"] = True
        try:
            if mobile:
                if not info["apk_url"]:
                    _set(t("upd_failed", err="no APK in release"), p["danger"])
                    return
                if _installer(page) is not None:
                    await _android_install(info)
                    return
                await _launcher(page).launch_url(info["apk_url"])
                _set(t("upd_android_note"), p["muted"])
                return
            if not updater.can_self_update():
                _set(t("upd_dev_note"), p["warning"])
                await _launcher(page).launch_url(info["page"])
                return
            if not info["exe_url"]:
                _set(t("upd_failed", err="no EXE in release"), p["danger"])
                return
            _set(t("upd_downloading"), p["muted"])
            _set_actions()
            new_exe = os.path.join(os.path.dirname(updater.current_exe_path()), updater.EXE_ASSET + ".new")
            sha = await asyncio.to_thread(
                updater.fetch_expected_sha256, info["sums_url"], updater.EXE_ASSET, info["sig_url"], info["version"]
            )
            await asyncio.to_thread(updater.download_verified, info["exe_url"], new_exe, sha)
            _set(t("upd_restarting"), p["success"])
            updater.launch_windows_swap(new_exe)
            await asyncio.sleep(0.4)
            try:
                await page.window.destroy()
            finally:
                os._exit(0)
        except updater.UpdateError as err:
            _set(t("upd_failed", err=err), p["danger"])
        finally:
            busy["v"] = False

    async def _check(_e=None):
        if busy["v"]:
            return
        busy["v"] = True
        _set(t("upd_checking"))
        _set_actions()
        try:
            info = await asyncio.to_thread(updater.check_latest)
        except updater.UpdateError:
            _set(t("upd_offline"), p["warning"])
            return
        finally:
            busy["v"] = False
        if updater.is_newer(info["version"]):
            _offer(info)
        else:
            _set(t("upd_latest"), p["muted"])

    def _offer(info: Dict[str, str]):
        info_ref["info"] = info
        _set(t("upd_available", version=info["version"]), p["success"])
        _set_actions(
            ft.FilledButton(
                content=ft.Text(t("upd_btn_install"), size=fs(11.5), weight=ft.FontWeight.BOLD),
                bgcolor=p["primary"],
                color="#FFFFFF",
                on_click=_confirm_install,
            )
        )

    if test_build:  # the test app never offers real updates; it only tries the installer
        return ft.Column(
            [
                ft.Text(t("upd_test_install_note"), size=fs(12), color=p["muted"]),
                ft.Text(t("upd_test_removed", n=getattr(page, "_budget_removed_at_start", 0) + removed_at_start),
                        size=fs(12), color=p["muted"]),
                ft.OutlinedButton(content=ft.Text(t("upd_test_install"), size=fs(11.5), color=p["text"]), on_click=_test_installer),
                status,
            ],
            spacing=8,
            tight=True,
        )

    if found is not None:
        _offer(found)
        return ft.Column(
            [status, ft.Text(t("upd_current", version=APP_VERSION), size=fs(12), color=p["muted"]), action_slot],
            spacing=8,
            tight=True,
        )

    return ft.Column(
        [
            ft.Text(t("upd_section"), size=fs(13), weight=ft.FontWeight.BOLD, color=p["primary_text"] if mobile else p["text"]),
            ft.Text(t("upd_current", version=APP_VERSION), size=fs(12), color=p["text"]),
            ft.Row(
                [
                    ft.OutlinedButton(
                        content=ft.Text(t("upd_btn_check"), size=fs(11.5), color=p["secondary_text"] if "secondary_text" in p else p["text"]),
                        on_click=_check,
                    ),
                    action_slot,
                ],
                spacing=8,
                wrap=True,
            ),
            status,
        ],
        spacing=6,
    )


async def notify_if_update(
    page: ft.Page,
    p: Dict[str, str],
    t: Callable[..., str],
    *,
    mobile: bool,
    fs: Callable[[float], float] = lambda x: x,
) -> None:
    """Start-up check: pop up only when a newer release exists; stay silent when offline."""
    if mobile:  # a downloaded update that has been installed or given up on is no longer needed
        page._budget_removed_at_start = await asyncio.to_thread(updater.cleanup_downloaded_apks)
    if app_version.TEST_BUILD:
        return
    try:
        info = await asyncio.to_thread(updater.check_latest)
    except updater.UpdateError:
        return
    if not updater.is_newer(info["version"]):
        return
    title = ft.Row(
        [
            ft.Text(t("upd_section"), size=fs(15), weight=ft.FontWeight.BOLD, color=p["text"], expand=True),
            ft.IconButton(
                icon=ft.Icons.CLOSE_ROUNDED,
                icon_color=p["muted"],
                tooltip=t("cal_cancel"),
                on_click=lambda _e: page.pop_dialog(),
            ),
        ]
    )
    body = build_update_section(page, p, t, mobile=mobile, fs=fs, found=info)
    page.show_dialog(
        ft.AlertDialog(modal=True, bgcolor=p.get("surface"), title=title, content=ft.Container(width=340, content=body))
    )
    page.update()
