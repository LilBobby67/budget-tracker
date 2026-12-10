# Continuing work on another PC

State as of 2026-12-10: `main` is the working branch and v2.5.5 is the latest tag. Older `feature/*`,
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

- **Food / calorie module** is being built on `feature/food`, not on main. Tags (releases) only go on
  main. Fix finance and to-do things on main and merge main into the branch. Pushing the branch builds
  "Life Tracker Test" (Actions > Test APK), a separate app with its own data and no update offers.
  The rename to Life Tracker (visible name only) is on this branch too. Package id, file names and data
  folders must keep the old name. Camera scanning is left out; input is mainly on the phone; sync of
  food data comes late.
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
