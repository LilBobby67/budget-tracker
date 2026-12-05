"""Unified Flet entry point for Budget Tracker (PC Desktop & Android Mobile).

- Automatically launches the widescreen PC UI (`budget_desktop_ui.py`) on Windows/macOS/Linux
  (including `flet build windows` standalone `.exe` builds) and the mobile-first UI
  (`flet_app.py`) on Android/iOS (including `flet build apk`).
- Optional override: pass `--mobile` / `--desktop` or set `BUDGET_UI=mobile|desktop`.
"""

import os
import sys

import flet as ft


def _resolve_ui_override() -> str:
    env_mode = os.environ.get("BUDGET_UI", "").strip().lower()
    if env_mode in ("mobile", "desktop"):
        return env_mode
    args = {a.strip().lower() for a in sys.argv[1:]}
    if "--mobile" in args:
        return "mobile"
    if "--desktop" in args:
        return "desktop"
    return "auto"


def main(page: ft.Page):
    override = _resolve_ui_override()
    is_mobile = page.platform in (ft.PagePlatform.ANDROID, ft.PagePlatform.IOS)
    use_mobile = (override == "mobile") or (override == "auto" and is_mobile)

    if use_mobile:
        from flet_app import main as mobile_main

        mobile_main(page)
    else:
        from budget_desktop_ui import main as desktop_main

        desktop_main(page)


if __name__ == "__main__":
    ft.run(main, assets_dir=os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets"))
