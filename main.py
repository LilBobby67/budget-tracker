"""Unified Flet entry point for Budget Tracker (PC Desktop & Android Mobile).

- Automatically launches the widescreen PC UI (`flet_desktop.py`) on Windows/macOS/Linux
  (including `flet build windows` standalone `.exe` builds) and the mobile-first UI
  (`flet_app.py`) on Android/iOS (including `flet build apk`).
- Optional override: pass `--mobile` / `--desktop` or set `BUDGET_UI=mobile|desktop`.
"""

import importlib.util
import os
import sys


def _preload_real_flet_desktop_runtime() -> None:
    """Load site-packages `flet_desktop` before `ft.run` so local `flet_desktop.py` never shadows it."""
    this_dir = os.path.normcase(os.path.dirname(os.path.abspath(__file__)))
    saved_path = list(sys.path)
    try:
        sys.path = [
            p for p in sys.path
            if os.path.normcase(os.path.abspath(p or ".")) != this_dir
        ]
        existing = sys.modules.get("flet_desktop")
        if existing is not None and not hasattr(existing, "open_flet_view_async"):
            sys.modules.pop("flet_desktop", None)
        from flet.utils.pip import ensure_flet_desktop_package_installed

        ensure_flet_desktop_package_installed()
        import flet_desktop as _real_fd  # noqa: F401
        import flet_desktop.version as _real_fd_ver  # noqa: F401
    finally:
        sys.path = saved_path


def _load_desktop_main():
    """Load `flet_desktop.py` under an isolated module name to avoid shadowing `flet_desktop`."""
    mod_name = "_budget_flet_desktop_ui"
    cached = sys.modules.get(mod_name)
    if cached is not None:
        return cached.main
    script_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "flet_desktop.py")
    spec = importlib.util.spec_from_file_location(mod_name, script_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load desktop UI from {script_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = module
    spec.loader.exec_module(module)
    return module.main


if sys.platform not in ("android", "ios") and os.environ.get("FLET_PLATFORM", "").lower() not in ("android", "ios"):
    _preload_real_flet_desktop_runtime()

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
        desktop_main = _load_desktop_main()
        desktop_main(page)


if __name__ == "__main__":
    ft.run(main, assets_dir=os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets"))
