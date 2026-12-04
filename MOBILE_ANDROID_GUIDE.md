# Android & PC Cross-Platform Guide

The Budget Tracker includes a full-featured cross-platform application in [`flet_app.py`](flet_app.py) powered by **Flet 1.x** (`main.py` entry point).

On PC it shares the exact same database, rolling backups, and configuration (`budget_config.json`, `monthly_data/budget_YYYY-MM.json`, `backups/`) with the desktop CustomTkinter app (`budget_app.py`). On Android it stores persistent user data safely in Android's app storage (`FLET_APP_STORAGE_DATA`) so updates preserve your history.

---

## 🚀 Running on PC

Launch the new Flet desktop UI on PC:
```powershell
..\..\.venv\Scripts\python.exe main.py
```
or double-click `..\run_flet_app.bat`.

To launch the older CustomTkinter app instead:
```powershell
..\..\.venv\Scripts\python.exe budget_app.py
```

---

## 📱 Running on Android Phones

### Method 1: Instant Run via Flet Mobile App (No Build Required)

1. Install **Flet** from the **Google Play Store** on your Android phone.
2. Run on your PC:
   ```powershell
   ..\..\.venv\Scripts\flet.exe run flet_app.py --port 8550
   ```
3. On your phone (same Wi-Fi), open `http://<YOUR_PC_IP_ADDRESS>:8550` in the Flet app or browser.

---

### Method 2: Building a Standalone Android APK

1. Ensure the Flet virtual environment is active/ready (`..\..\.venv\Scripts\flet.exe --version`).
2. Build the APK package (or double-click `..\build_apk.bat`):
   ```powershell
   ..\..\.venv\Scripts\flet.exe build apk
   ```
3. Transfer the generated `.apk` from `build/apk/` to your Android device and install.

---

## ✨ Synced Feature Parity with Desktop (`budget_app.py`)

* **All 7 Color Themes + System/Light/Dark Modes**: Classic Indigo, Soft Mint, Warm Peach, Sky Breeze, Lavender Blossom, Rose Velvet, and Obsidian Gold — synced live with `budget_config.json`.
* **7 KPI Dashboard Cards**: Daily Budget (including active recurring bills), Total Spent (Bills vs. Everyday), Remaining Balance (savings rate / over-budget alert), Monthly Salary (with hourly rate & customizable `work_hours_per_month`), Budget Progress / Burn Rate, Unnecessary "Want" Spending vs. Cap, and Impulse Resisted total.
* **Transactions**: Recurring Bills vs. Other Expenses section grouping, inline **Paid / Unpaid** toggle on recurring bills (`✅` / `🔁`), search (including localized categories), Type/Necessity/Category filters, 4 sort modes, Reset Filters, Mindful Spending Pause dialog (with work-hours cost & 4 choices), Daily Budget overspend confirmation, quick presets bar, and full Preset Manager (Add/Edit/Delete/Restore Defaults).
* **Recurring Bills**: Automatic monthly sync & rollover, status badges (Ongoing, Active N months left, Upcoming, Finished), Edit/Delete (with optional current-month removal), and Manual Sync button.
* **Impulse Control & Wishlist**: Monthly Want Cap bar & Mindful Pause toggle, Quick Want Presets bar, Add to Wishlist & Instant Resist actions, cooldown timer + work-hours cost on wishlist cards, early-buy confirmation, and Resisted Purchases history list.
* **Analytics & Smart Insights**: All 6 Smart Insight cards + Spending by Category breakdown, Need vs. Want vs. Resisted comparison (with Want Cap), and Monthly Cashflow Overview.
* **Multilingual & Archives**: Full English, Estonian, and Russian localization (`translations.py`), Month Archive switcher with read-only View Mode banner, and atomic JSON writes with 5-file rolling backups.
