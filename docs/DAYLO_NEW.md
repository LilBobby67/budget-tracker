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
    python tools/demo_here.py new               # the main demo's sample data (compare with `demo_here.py mobile`), window on the VS Code monitor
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
- **Parked (December 2026).** The owner decided not to switch to this design; it serves as inspiration for the main app
  (main's calm colour themes in v2.20.x came from it). Keep it on this branch: never merge it into `main`, never tag or publish it.
  It is merged with `main` up to v2.19.0 only; `main` has moved on since.
- No sync (on purpose: its own data folder must never merge into the real account). Updates come from `new-v*` prereleases only.
- Tested headless (`test_daylo_new.py`: every screen, page and form, the back button). Not tested: real clicks, the classic round trip, the Android build.
- `storage.py` got one line: the lock file's folder is created if missing (this was an "[Errno 2] ... .budget.lock" crash on a fresh data folder). It is safe for the main app too.
- Build (not needed yet): `tools/build_daylo_new_exe.ps1` and `.github/workflows/daylo-new.yml` (runs on `new-v*` tags or by hand, publishes a prerelease; never touches `v*`).

## Parity with the main app (goal: everything the main app does, so the two designs can be compared)
Shared screens reused in the new colours (`dn_theme.classic_palette`): the whole Food section (Today, Library, Progress, Body),
food settings, reminders settings, backups and restore, exchange rates, the bell; phone reminders, the daily backup and damaged-file
rescue (`data_ui.attach`). They follow the main app's layout; a redraw in the new style can come later.

Done natively: daily budget, spending list and search, entry edit, bills (mark paid, recurring bills with months and groups,
group rename and delete), wishlist (48 h wait, buy or skip, "I resisted", resisted list), savings (deposit, withdraw, goal, planned
purchases, monthly figures and chart, growth forecast, delete an entry), stats (month insights, balance through the period,
7 days, categories), yearly statistics, projects, category limits, presets, periods (choose any, old ones read-only, unlock,
save or cancel via `past_edit_ui`), payday and early payday, salary question after a new period (`salary_check`), work hours and
want limit, "your numbers" sheet (tap the spending figure), extra income list (add, edit, delete), expenses on any day, in a
foreign currency (`data_ui.convert_foreign`), mindful pause before a want, the over-today's-budget warning, a purchase inside a
bigger one (links), task list and calendar (folders, steps, start/end dates, reminder time and day, payment with spent/refund
notes, move overdue to today), users with colours, CSV export, appearance (light/dark, accent, size), onboarding, the Android
back button (Escape on PC). `python tools/demo_here.py new` shows it on the same sample data as the main demo.

Still missing:
- [ ] Languages: Daylo New's own screens are English only (the shared ones follow the language setting); no language picker.
- [ ] Sync: off on purpose, see above.
- [ ] Food is the main app's layout in the new colours, not redrawn.

## Flet notes learned
Flet 1.1.4. A `Container` without a fill only hit-tests on its children (give day cells a `bgcolor`). `Control.page` raises when the control is not mounted
(see `mounted()`). `update_todo` clears the money fields when `amount` is not passed. No `flet_charts` installed, so charts are plain containers.
