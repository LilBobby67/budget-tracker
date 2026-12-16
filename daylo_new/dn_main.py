"""Daylo New: the redesigned app on the real data layer, kept apart from the main app.

It has its own data folder and its own Android id, so it can sit beside the real app and never touches its data.
The new screens cover the everyday flows; everything else is the full classic app, one tap away in Settings.

    python daylo_new/dn_main.py            (run from source; data lives in ~/DayloNewData unless DAYLO_NEW_DATA is set)
"""
import os
import sys

import flet as ft

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (HERE, os.path.dirname(HERE)):  # the new modules, then the main app's modules
    if p not in sys.path:
        sys.path.insert(0, p)

import budget_data_manager as bdm  # noqa: E402
import sync_cloud  # noqa: E402
import updater  # noqa: E402


def data_dir(page: ft.Page) -> str:
    mobile = page.platform in (ft.PagePlatform.ANDROID, ft.PagePlatform.IOS)
    folder = os.environ.get("FLET_APP_STORAGE_DATA", "").strip() if mobile else ""
    folder = folder or os.environ.get("DAYLO_NEW_DATA", "").strip() or os.path.join(os.path.expanduser("~"), "DayloNewData")
    os.makedirs(folder, exist_ok=True)
    return folder


def isolate(folder: str) -> None:
    """Point every part of the shared code at this app's own folder, and keep it from updating itself with the main app."""
    bdm.resolve_storage_dir = lambda is_mobile=False: folder
    updater.check_latest = lambda *a, **k: dict(version="0.0.0")  # never offer the main app's release as an update

    def no_sync(*a, **k):  # sync is left out for now: the classic screens can not reach the online account from here
        raise sync_cloud.CloudError("offline", "Sync is not part of Daylo New yet.")
    sync_cloud._request = no_sync


def main(page: ft.Page) -> None:
    folder = data_dir(page)
    isolate(folder)
    import dn_app
    dn_app.run(page, folder)


if __name__ == "__main__":
    ft.run(main, assets_dir=os.path.join(os.path.dirname(HERE), "assets"))
