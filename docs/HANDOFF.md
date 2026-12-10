# Continuing work on another PC

State as of 2026-12-11: `main` is the working branch and v2.7.0 is the latest tag. Older `feature/*`,
`fix/*` and `ui/*` branches are finished work.

## Setup

1. Install Git and Python 3.13.
2. `git clone https://github.com/LilBobby67/budget-tracker` (or `git pull` in an existing copy).
3. `pip install -r requirements-desktop.txt -r requirements-dev.txt`
4. Check: `python -m pytest -q` and `python -m pyflakes *.py`
5. Try it on sample data: `python tools/demo.py` and `python tools/demo.py mobile`

Before the first commit, set the git author for this repository to the GitHub no-reply address, so a
private email address does not end up in the public history.

Releases are built on GitHub from a `v*` tag (see README), so no signing keys are needed to develop or
release. Keep your own safe copy of the keys; never put them in this folder.

## Services outside this repository

- **Supabase** holds sync accounts. Tables and the invite list: `supabase/schema.sql` and README.
- **Reset emails** go through a separate Gmail account set as Supabase custom SMTP with an app password.
  Changing that account's Google password removes the app password, so a new one has to be entered in
  Supabase. The "Reset password" email template must contain `{{ .Token }}`.

## Open items

Ideas not built yet are in [IDEAS.md](IDEAS.md).

- **v2.7.0** adds meal prep (a cooked batch split into planned portions, `prepped` in `nutrition.json`), a new
  logo and a fix for white text on light themes at other UI sizes. Not yet checked on a real phone: meal prep,
  its sync between PC and phone, and the new home screen icon. A device on an older version does not show
  planned portions.
- The logo files are `assets/icon.png` (1024, also the Android icon, white background in the two build
  workflows), `assets/logo_mark.png` (top bar) and `assets/app_icon.ico` (Windows). The thin lines are faint at
  the smallest phone top-bar size; a thicker-line variant was offered, not asked for.
- **v2.6.1** (remembered tab, new settings screens) has only been checked in the demos. Not yet tried on a real
  phone: swiping the settings panel closed (its handle is now drawn by the app), and the new Income and Budget
  period settings pages.
- Estonian and Russian wording of the newer features has not been checked by a speaker.
- Password-reset e-mails still name the sender "Budget Tracker". Change the sender name in Supabase first, then
  the `sync_forgot_sender` text.
- Emoji pickers have not been checked on a real phone.
- **Food / calorie module** is released with v2.6.0, together with the rename to Life Tracker (visible name
  only: package id, file names and data folders keep the old name). Its data syncs with the budget. Camera
  scanning, barcode and online food search are left out; input is mainly on the phone. Food reminders,
  food sync and the new Finance linking have not yet been checked on a real phone.
- **CSV import of bank statements** (history for statistics): parked, not started. Needs to know which
  banks are used and a sample export with made-up details. Imported history must not change balances.
- Phone notifications were confirmed on a real phone with v2.4.1, including with the app swiped closed.
- v2.5.0 (multi-day to-do tasks with a calendar, salary check at each new period) is tagged; the
  release workflow builds the Windows EXE and Android APK from the tag.
- Multi-day task reminders have not yet been checked on a real phone.
- New Python modules must be added by hand to both lists in `tools/build_windows_exe.ps1`
  (the Android build takes every file).
- Android: expense comments and the foreign-currency note are still italic, which looks warped.
- Android: the summary card at the top of the Bills tab does not reach full width.

## Not in the repository

- `API.env` (exchange-rate key) is git-ignored. Copy it into the project folder by hand if needed.
- Personal data (`budget_data.json`, `budget_config.json`, `monthly_data/`, `backups/`) is git-ignored too.
