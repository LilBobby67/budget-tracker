# Quillo

Personal budgeting, to-do and calorie tracking app built with [Flet](https://flet.dev): one codebase, two UIs.

| | PC (Windows) | Android |
|---|---|---|
| UI file | `budget_desktop_ui.py` | `flet_app.py` |
| Layout | KPI sidebar + 7 tabs | Finance (5 bottom tabs) / To-Do (List, Calendar) |
| Output | `BudgetTracker.exe` | `BudgetTracker.apk` |

Features: transactions, recurring bills, impulse control & wishlist, savings vault, analytics,
to-do list with subtasks, dated payments ("Upcoming Dues") and a calendar, EN/ET/RU, in-app updates from GitHub Releases.

An optional Food section (switched on in Settings) logs calories and macros, keeps recipes and
turns them into shopping tasks, and follows weight, BMI and a calorie goal.

## Run from source
```
pip install -r requirements-desktop.txt
python main.py                      # picks the UI by platform; --mobile / --desktop to force one
```

## Project map
| File | Responsibility |
|---|---|
| `budget_data_manager.py` | **All rules and storage.** Periods, bills, entries, savings, to-do, analytics, JSON + backups. No UI imports. |
| `nutrition_data.py`, `nutrition_foods.py` | Food rules and storage (`nutrition.json`), and the built-in food list. No UI imports. |
| `nutrition_ui.py` | The Food screens, shared by both UIs. |
| `projects_ui.py` | Project labels for purchases (chips, project view, list), shared by both UIs. |
| `past_edit_ui.py` | Unlocking an old period, its Save/Cancel buttons and the save confirmation, shared by both UIs. |
| `translations.py` | Every user-visible string, in `en`, `et` and `ru`. |
| `budget_desktop_ui.py`, `flet_app.py` | The two UIs. Layout and event wiring only. |
| `charts.py` | Canvas chart builders + colour helpers (pure functions: data in, shapes out). |
| `win32_titlebar.py` | Windows title-bar tinting. |
| `storage.py` | Amount validation, file locking, all-or-nothing writes. |
| `data_ui.py` | Shared recovery, backup/restore and old-rate dialogs. |
| `ed25519.py` | Verifies the publisher signature on updates. |
| `updater.py`, `update_ui.py` | GitHub Releases updater (logic) and its Settings block (UI). |
| `tools/contrast_check.py` | Lists hard-to-read text in every screen and theme. |
| `app_version.py` | Version string; the release workflow rewrites it from the git tag. |
| `archive_tkinter/` | Retired CustomTkinter app, kept for reference only. |

## Rules that keep it clean
1. **Logic goes in `budget_data_manager.py` with a test**, not inside UI closures. UIs call it and draw the result.
2. **Anything shared by both UIs lives in one place** (`charts.py`, `update_ui.py`, the data manager). Fix a bug once.
3. **New text = new key in all three languages** in `translations.py`. Delete keys when the UI that used them goes.
4. A feature that helps both platforms is built for both; a platform-specific fix touches only that UI.
5. **Never commit personal data.** `.gitignore` excludes `budget_data.json`, `budget_config.json`, `monthly_data/`, `backups/`.
6. Do not name a file `flet_desktop.py` (that is Flet's own package).
7. Before pushing: `python -m pytest -q` and `python -m pyflakes *.py` must be clean (CI checks both).

## Test
```
pip install -r requirements-dev.txt
python -m pytest -q
python -m pyflakes *.py
```

## Release
Push a tag; GitHub Actions builds the signed APK and the EXE and publishes a Release.
```
git tag v1.4.0 && git push origin v1.4.0
```
Apps update themselves from *Settings -> Check for updates*. Android signing uses the repository secrets
`ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_PASSWORD`, `ANDROID_KEY_ALIAS` (keep a backup of the keystore!).

Dependencies are pinned in `constraints.txt`; every requirements file resolves against it
(`requirements.txt` stays minimal because the APK build reads it). The release audits those pins.

### One-time: update signing key
The Windows app installs an update only if its checksum file is signed by the publisher.
1. `python tools/make_update_key.py <path outside the repo>\update_key.pem`
2. Put the printed value into `PUBLIC_KEY` in `updater.py` and commit it.
3. Save the `.pem` contents as the repository secret `UPDATE_SIGNING_KEY`, and keep an offline backup.

Until this is done the release workflow fails at "Sign checksums". Versions released before signing
update normally to the first signed release.

## Sync between devices
Optional. The budget, tasks and food data are encrypted on the device (`sync_crypto.py`), merged record by record
(`sync_merge.py`) and stored in Supabase; `supabase/schema.sql` holds the database rules.

Only invited addresses can create an account. To invite someone, run this in the Supabase
SQL Editor, in lowercase (do not save real addresses in this repository):

```sql
insert into private.invites (email) values ('friend@example.com') on conflict do nothing;
```

See the list with `select email from private.invites;` and withdraw an invitation with
`delete from private.invites where email = 'friend@example.com';`. Withdrawing it does not remove
an existing account: delete that under Authentication > Users.

A password can be changed from any device that is still signed in. A forgotten password is reset with a code sent by email plus the recovery key. Without the recovery key the online copy cannot be read, and can only be replaced with the data on the device. The email needs a custom SMTP service in Supabase and `{{ .Token }}` in its Reset password template.

## Several users on one device
`profiles.py` gives each user their own data folder and sync account. The first user keeps the
data folder itself; others live in `profiles/<id>/`. There is no PIN: anyone on the device can switch.

## Backups and damaged files
*Settings -> Backup & restore* saves everything to a file you choose. The app also keeps rolling snapshots
in `backups/`. A data file that cannot be read is never overwritten: the app offers to restore the latest
snapshot and keeps the damaged copy as `*.corrupt-<time>`.

## Where your data lives
PC exe: next to the exe (or `~/BudgetTrackerData` if that folder is read-only). Android: the app's private storage.
Updating replaces only the program, never the data.

## Foreign-currency entries
The add-entry form has a currency dropdown (default = main currency, set in Settings). Pick another currency,
type the amount in it, and the entry is stored converted to the main currency (original amount shown beside it).
Rates come from the open access address of exchangerate-api.com, which needs no key (see `fx.py`). The address can be
changed in Settings if it ever closes. Rates are cached in `fx_rates.json` for offline use and a failed address is left
alone for an hour.
