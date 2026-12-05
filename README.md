# Budget Tracker

Personal budgeting app built with [Flet](https://flet.dev): one codebase, two UIs.

| | PC (Windows) | Android |
|---|---|---|
| UI file | `budget_desktop_ui.py` | `flet_app.py` |
| Layout | KPI sidebar + 7 tabs | Finance (5 bottom tabs) / To-Do (List, Calendar) |
| Output | `BudgetTracker.exe` | `BudgetTracker.apk` |

Features: transactions, recurring bills, impulse control & wishlist, savings vault, analytics,
to-do list with dated payments ("Upcoming Dues") and a calendar, EN/ET/RU, in-app updates from GitHub Releases.

## Run from source
```
pip install -r requirements.txt     # flet
python main.py                      # picks the UI by platform; --mobile / --desktop to force one
```

## Project map
| File | Responsibility |
|---|---|
| `budget_data_manager.py` | **All rules and storage.** Periods, bills, entries, savings, to-do, analytics, JSON + backups. No UI imports. |
| `translations.py` | Every user-visible string, in `en`, `et` and `ru`. |
| `budget_desktop_ui.py`, `flet_app.py` | The two UIs. Layout and event wiring only. |
| `charts.py` | Canvas chart builders + colour helpers (pure functions: data in, shapes out). |
| `win32_titlebar.py` | Windows title-bar tinting. |
| `updater.py`, `update_ui.py` | GitHub Releases updater (logic) and its Settings block (UI). |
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

## Where your data lives
PC exe: next to the exe (or `~/BudgetTrackerData` if that folder is read-only). Android: the app's private storage.
Updating replaces only the program, never the data.

## Foreign-currency entries
The add-entry form has a currency dropdown (default = main currency, set in Settings). Pick another currency,
type the amount in it, and the entry is stored converted to the main currency (original amount shown beside it).
Rates come from exchangerate-api.com: put your key in `API.env` as `EXCHANGE_API_KEY=...` next to the program
(or set that environment variable). `API.env` is git-ignored — never commit it. Without a key the free
keyless endpoint is used; rates are cached in `fx_rates.json` for offline use.
