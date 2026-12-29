# Builds a standalone BudgetTracker.exe with `flet pack` (PyInstaller). Run from the repo root.
#   .\tools\build_windows_exe.ps1            -> .\exe_build\dist\BudgetTracker.exe
param([string]$Flet = "flet")
$ErrorActionPreference = "Stop"
$src     = Split-Path -Parent $PSScriptRoot
$work    = Join-Path $src "exe_build"
$staging = Join-Path $work "staging"
$dist    = Join-Path $work "dist"

if (Test-Path $staging) { Remove-Item $staging -Recurse -Force }
New-Item -ItemType Directory -Force $staging | Out-Null

foreach ($f in "budget_data_manager.py","translations.py","app_version.py","updater.py","update_ui.py","charts.py","win32_titlebar.py","fx.py","budget_desktop_ui.py","storage.py","data_ui.py","ed25519.py","selftest.py","ui_kit.py","purchases_ui.py","projects_ui.py","past_edit_ui.py","category_ui.py","reminders.py","inbox_ui.py","whats_new.py","calendar_spans.py","salary_check.py","nutrition_data.py","nutrition_foods.py","nutrition_ui.py","sync_merge.py","sync_crypto.py","sync_cloud.py","sync_engine.py","sync_ui.py","profiles.py","users_ui.py","receipt_scan.py","receipt_ui.py","shared_projects.py","shared_ui.py","app_lock.py","photos_ui.py") {
    Copy-Item (Join-Path $src $f) $staging
}
Copy-Item (Join-Path $src "assets") (Join-Path $staging "assets") -Recurse

@'
"""Frozen entry point for the Budget Tracker desktop exe (built with `flet pack`)."""
import os
import sys

import flet as ft
from budget_desktop_ui import main

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--self-test":  # release gate, no window
        import selftest

        sys.exit(selftest.run(sys.argv[2]))
    ft.run(main, assets_dir=os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets"))
'@ | Set-Content -Path (Join-Path $staging "BudgetTracker.py") -Encoding UTF8

$ver = (Select-String -Path (Join-Path $src "app_version.py") -Pattern 'APP_VERSION\s*=\s*"([^"]+)"').Matches[0].Groups[1].Value
$fileVer = ($ver + ".0.0.0").Split(".")[0..3] -join "."

$packArgs = @(
    "pack", "BudgetTracker.py",
    "--name", "BudgetTracker",
    "--icon", "assets\app_icon.ico",
    "--add-data", "assets;assets",
    "--hidden-import", "budget_desktop_ui",
    "--hidden-import", "budget_data_manager",
    "--hidden-import", "translations",
    "--hidden-import", "app_version",
    "--hidden-import", "updater",
    "--hidden-import", "update_ui",
    "--hidden-import", "charts",
    "--hidden-import", "win32_titlebar",
    "--hidden-import", "fx",
    "--hidden-import", "storage",
    "--hidden-import", "data_ui",
    "--hidden-import", "ed25519",
    "--hidden-import", "selftest",
    "--hidden-import", "ui_kit",
    "--hidden-import", "purchases_ui",
    "--hidden-import", "projects_ui",
    "--hidden-import", "past_edit_ui",
    "--hidden-import", "category_ui",
    "--hidden-import", "reminders",
    "--hidden-import", "inbox_ui",
    "--hidden-import", "whats_new",
    "--hidden-import", "app_lock", "--hidden-import", "photos_ui", "--hidden-import", "receipt_scan",
    "--hidden-import", "receipt_ui",
    "--hidden-import", "shared_projects",
    "--hidden-import", "calendar_spans",
    "--hidden-import", "salary_check",
    "--hidden-import", "nutrition_data",
    "--hidden-import", "nutrition_foods",
    "--hidden-import", "nutrition_ui",
    "--hidden-import", "sync_engine",
    "--hidden-import", "sync_ui",
    "--hidden-import", "profiles",
    "--hidden-import", "users_ui",
    "--hidden-import", "sync_merge",
    "--hidden-import", "sync_crypto",
    "--hidden-import", "sync_cloud",
    "--product-name", "Quillo",
    "--file-description", "Quillo",
    "--product-version", $ver,
    "--file-version", $fileVer,
    "--company-name", "Quillo",
    "--copyright", "(c) Quillo",
    "--distpath", $dist,
    "--yes"
)
Push-Location $staging
try {
    & $Flet @packArgs
    if ($LASTEXITCODE -ne 0) { throw "flet pack failed with exit code $LASTEXITCODE" }
} finally { Pop-Location }
Get-ChildItem $dist | Format-Table Name, Length, LastWriteTime -AutoSize
