# Daylo New: the redesigned app, built beside the main one

Branch `daylo-new`. Not part of `main`; nothing here ships with a normal `v*` release.

## What it is
- `daylo_new/`: the redesign (docs/REDESIGN.md) on the **real data layer**. Phone-sized layout, also runs in a phone-sized window on PC.
  It shares the main app's modules (`budget_data_manager`, `nutrition_data`, `profiles`, ...) but has its own data folder
  (`~/DayloNewData`, or the folder in env `DAYLO_NEW_DATA`), its own preferences file and its own window title.
- `redesign_sandbox/`: the earlier clickable design sandbox on fake in-memory data (no real data layer). Kept for design experiments.
- `docs/redesign/`: HTML/PNG mockups of every page.

## Run it
    python daylo_new/dn_main.py                 # your own DayloNewData folder
    python tools/demo_here.py new               # throw-away sample data, window on the VS Code monitor
    python tools/demo_here.py sandbox           # the fake-data sandbox

`DAYLO_NEW_START` jumps to a screen for trying it: `money:Stats`, `tasks:Calendar`, `food`, `settings`, `add`, or a page name from `dn_screens.PAGES`.

## Files
- `dn_main.py`: entry. Picks the data folder, then `isolate()` patches the shared code: storage folder, updater (never offers the main app's release),
  and **sync is blocked** (`sync_cloud._request` raises "offline"). Sync is deliberately not part of Daylo New yet.
- `dn_app.py`: controller `X` (data, navigation, sheets, users, backup, door to the classic app).
- `dn_screens.py`: Today, Money (Spending, Bills, Wishlist, Savings, Stats), Tasks (list, calendar), Food, settings, appearance, onboarding.
- `dn_more.py`: recurring bills, planned purchases and goal, projects, task folders, recipes, own foods and targets, income and currency,
  category limits, presets, yearly statistics, users, CSV export.
- `dn_sheets.py`: bottom sheets (add, entry, task, food, meal, weight, savings, wishlist).
- `dn_theme.py`: palette and small widgets.
- "Open the classic app" (Settings) hands the page to the main app's own screens on the same data, with a "< New" pill to come back.
  That round trip is **not tested in a real window**.

## State
- English only. No sync. Reminders, inbox bell, adjustments and languages are only in the classic app.
- Tested headless (every form and page against a temp folder) and the EXE starts. Not tested: real mouse clicks, the classic round trip, the Android build.
- `storage.py` got one line: the lock file's folder is created if missing (this was an "[Errno 2] ... .budget.lock" crash on a fresh data folder). It is safe for the main app too.
- Build (not needed yet): `tools/build_daylo_new_exe.ps1` and `.github/workflows/daylo-new.yml` (runs on `new-v*` tags or by hand, publishes a prerelease; never touches `v*`).

## Flet notes learned
Flet 1.1.4. A `Container` without a fill only hit-tests on its children (give day cells a `bgcolor`). `Control.page` raises when the control is not mounted
(see `mounted()`). `update_todo` clears the money fields when `amount` is not passed. No `flet_charts` installed, so charts are plain containers.
