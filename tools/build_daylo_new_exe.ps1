# Builds DayloNew.exe, the redesigned app in daylo_new/, apart from the main BudgetTracker.exe. Run from the repo root.
#   .\tools\build_daylo_new_exe.ps1            -> .\exe_build_new\dist\DayloNew.exe
# It shares the main app's modules (data rules, classic screens) but has its own entry point, its own name and its own
# data folder (~/DayloNewData), and it never offers the main app's updates, so the two cannot interfere.
param([string]$Flet = "flet")
$ErrorActionPreference = "Stop"
$src     = Split-Path -Parent $PSScriptRoot
$work    = Join-Path $src "exe_build_new"
$staging = Join-Path $work "staging"
$dist    = Join-Path $work "dist"

if (Test-Path $staging) { Remove-Item $staging -Recurse -Force }
New-Item -ItemType Directory -Force $staging | Out-Null

# The main app's modules (both its screens, the classic ones stay reachable) ...
$shared = "budget_data_manager","translations","app_version","updater","update_ui","charts","win32_titlebar","fx","budget_desktop_ui","flet_app","storage","data_ui","ed25519","ui_kit","purchases_ui","projects_ui","past_edit_ui","category_ui","reminders","inbox_ui","calendar_spans","salary_check","nutrition_data","nutrition_foods","nutrition_ui","sync_merge","sync_crypto","sync_cloud","sync_engine","sync_ui","profiles","users_ui"
foreach ($f in $shared) { Copy-Item (Join-Path $src "$f.py") $staging }
# ... and the new screens.
$new = "dn_main","dn_app","dn_screens","dn_sheets","dn_more","dn_money","dn_theme"
foreach ($f in $new) { Copy-Item (Join-Path $src "daylo_new\$f.py") $staging }
Copy-Item (Join-Path $src "assets") (Join-Path $staging "assets") -Recurse

@'
"""Frozen entry point for Daylo New (built with `flet pack`)."""
import os
import sys

import flet as ft
from dn_main import main

if __name__ == "__main__":
    ft.run(main, assets_dir=os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets"))
'@ | Set-Content -Path (Join-Path $staging "DayloNew.py") -Encoding UTF8

$ver = (Select-String -Path (Join-Path $src "app_version.py") -Pattern 'APP_VERSION\s*=\s*"([^"]+)"').Matches[0].Groups[1].Value
$fileVer = ($ver + ".0.0.0").Split(".")[0..3] -join "."

$packArgs = @("pack", "DayloNew.py", "--name", "DayloNew", "--icon", "assets\app_icon.ico", "--add-data", "assets;assets")
foreach ($f in ($shared + $new)) { $packArgs += @("--hidden-import", $f) }
$packArgs += @("--product-name", "Daylo New", "--file-description", "Daylo New", "--product-version", $ver, "--file-version", $fileVer,
               "--company-name", "Daylo", "--copyright", "(c) Daylo", "--distpath", $dist, "--yes")
Push-Location $staging
try {
    & $Flet @packArgs
    if ($LASTEXITCODE -ne 0) { throw "flet pack failed with exit code $LASTEXITCODE" }
} finally { Pop-Location }
Get-ChildItem $dist | Format-Table Name, Length, LastWriteTime -AutoSize
