# Nutrition & Calorie Module Plan (Life Tracker Expansion)

## 1. Vision

Expand the existing **Budget + To-Do** app into a modular **Life Tracker** by adding an optional **Nutrition / Calorie Tracking** workspace. The module must match the existing light-mode card UI (`ui_kit.py`, `charts.py`) and be cleanly toggleable per profile so users who only want Finance/To-Do experience zero UI clutter or sync overhead.

## 2. Modular Architecture (Avoid Monoliths)

Do **not** add nutrition logic, models, or views directly into `flet_app.py`, `budget_desktop_ui.py`, or `budget_data_manager.py`. Keep the module isolated and only import its entry points into the existing shells:

* `nutrition_data.py` — Data models, local persistence, daily/weekly calorie math, raw-to-cooked recipe calculations, and 7-day weight moving average.

* `nutrition_flet_ui.py` — Flet mobile/cross-platform views (Dashboard, Log/Search, Verify Scan, Progress).

* `nutrition_desktop_ui.py` — Desktop UI views mirroring the Flet functionality.

* `nutrition_scanner.py` — Barcode lookup (Open Food Facts API) and optional OCR nutrition-label parser.

* **Shared Layer Reuse:**

  * Use `ui_kit.py` and `charts.py` for cards, macro progress bars, and weight trend lines.

  * Namespace all new strings in `translations.py` (e.g., `cal_remaining`, `cal_quick_log`, `cal_scan_verify`).

## 3. Feature Toggle (`profiles.py` & `storage.py`)

Add a per-profile module configuration stored in the profile config:

```
"enabled_modules": {
    "finance": True,
    "todo": True,
    "calories": False,  # Default off until opted in
}

```

* **Dynamic Navigation:** The top segmented workspace switcher (`Finance` | `To-Do` | `Food`) reads `enabled_modules`. When `calories` is `False`, do not render the tab or initialize nutrition views. Keep tab labels short so 3 tabs fit cleanly on mobile screens.

* **Non-Destructive Toggle:** Turning `calories` off must **only hide the UI and skip loading/syncing**—never delete stored nutrition logs, recipes, or weight history.

## 4. Decoupled Sync & Schema (`supabase/schema.sql`, `sync_engine.py`, `sync_merge.py`)

* **Separate Namespace:** Store nutrition data (food logs, custom foods/recipes, weight entries, nutrition settings) in its own tables/JSON payload rather than nesting it inside the finance state.

* **Independent Merging:** Handle nutrition merge logic separately in `sync_merge.py` so food entries cannot conflict with bills or transactions.

* **Conditional Sync:** In `sync_engine.py`, skip pushing/pulling nutrition data when `enabled_modules["calories"]` is `False`.

## 5. Core Functionality

### V1 (MVP)

* **Dashboard:** Glanceable **Calories Remaining** card + **Protein / Carbs / Fat** progress bars, meal feed (grouped by Breakfast, Lunch, Dinner, Snacks or recurring prepped meals), and a quick water counter (`+250ml` / `+500ml`).

* **Speed-First Logging:**

  * **Pinned Staples** (top 5–10 frequent foods) for one-tap logging.

  * **Copy Yesterday / Duplicate Meal** in one tap.

  * **Quick Add** (manual calories + protein only, for eating out).

* **Barcode & Label Scanning (No LLM required):**

  * Barcode decode (`pyzbar` / `OpenCV` or native mobile scanner) $\rightarrow$ **Open Food Facts API** (`https://world.openfoodfacts.org/api/v2/product/{barcode}.json`).

  * Fallback OCR (`RapidOCR` / `pytesseract` + Regex) for nutrition tables, **always** routed to a **Verify & Edit** confirmation screen before saving.

* **Home Cooking:**

  * **Raw-to-Cooked Recipe Calculator:** Enter raw ingredients + final cooked weight; log any gram portion with auto-calculated macros.

  * **Custom Portion Presets** (e.g., `1 scoop = 30g`, `1 slice`).

* **Flexible Budgeting & Progress:**

  * **Weekly Calorie Bank** (rolling 7-day balance alongside daily target).

  * **Protein-First Mode** (optional setting to hide Carbs/Fat and show only Calories + Protein).

  * **Weight Tracking:** Daily weigh-in dots + **7-day moving average** trend line.

### V2 (Follow-Up)

* **Meal Prep Multi-Day Split:** Schedule a cooked batch across upcoming days (similar to Recurring Bills).

* **Adaptive TDEE Nudge:** Weekly target suggestion comparing average intake vs. 7-day weight trend.

* **Cost-Per-Meal & Cost-Per-Protein Analytics:** Compare home-cooked vs. eating-out cost and protein efficiency.

## 6. Soft Cross-Module Integrations

To keep the `calories` toggle completely safe, **never use hard foreign keys** between Finance, To-Do, and Nutrition. Use optional string references (`linked_expense_id`, `linked_meal_id`) so disabling Nutrition leaves Finance/To-Do 100% intact.

1. **One-Tap Dual Logging:** Optional `€` price field on food log $\rightarrow$ toggle to auto-create a matching expense in Finance under the `Food` category.

2. **Dual-Win Impulse Resistance:** Resisting a food/delivery craving in the **Impulse** tab logs both **€ saved** (Finance) and **kcal avoided** (Nutrition).

3. **Recipe** $\rightarrow$ **To-Do Shopping List:** Button on any saved recipe to push missing ingredients into a `Groceries` folder in the **To-Do** tab.

## 7. Build & Packaging Guardrails

* Before adding native C/C++ packages (`OpenCV`, `pyzbar`, `Tesseract`) to `requirements.txt`, test them in a separate branch against `.github/workflows/test-apk.yml` and `tools/android_smoke.sh`.

* To avoid bloating the Android `.apk` for users who disable the calorie module, prefer a native mobile barcode plugin or a lightweight backend endpoint for OCR if native Python wheels cause build issues.