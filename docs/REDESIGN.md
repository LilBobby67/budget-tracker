# Redesign concept: "calm ledger"

Proposed on 2026-12-15. **Nothing is approved or built**: this is a concept for the owner to look at. Do not change
code for it until the owner asks. The idea is a new look and layout with **exactly the same functionality**.

## Where the mockups are

All in `docs/redesign/` in this repository:

| Screen | Picture | Open in a browser |
| --- | --- | --- |
| Today (new home screen) | `redesign/today.png` | `redesign/today.html` |
| Money (finance section) | `redesign/money.png` | `redesign/money.html` |
| One "+" sheet, adding an expense | `redesign/add-sheet.png` | `redesign/add-sheet.html` |

**Every screen of the app is drawn** (added 2026-12-15): open `redesign/overview.html` for all of them on one
page. The first three pages above were made by hand; the rest are generated:

- Phone (390 x 844): Money tabs (Bills, Wishlist, Savings, Stats), sheets (entry detail, period list, project,
  mindful pause, add task, add food, add bill), Tasks (list, calendar), Food (Today, Foods, Eating, Body),
  notifications, Settings, Appearance, Users, Sync and the first-start screen.
- PC (1440 x 900): Today, Money (Spending, Bills, Wishlist, Savings, Stats), Tasks, Food (Today, Eating, Body),
  the Add panel, notifications and Settings. The real Daylo logo and lettering from `assets/` are used.
- To change them: edit `redesign/kit.py` (shared pieces), `phone_pages.py` or `pc_pages.py`, then run
  `python build.py` in `docs/redesign/` (pictures need Microsoft Edge installed; `python build.py pc-today`
  makes one page).

The `.html` files are plain, self-contained pages (only the Inter and Space Grotesk fonts load from Google
Fonts). The numbers in them are made up. The same three screens are also on the owner's private Claude design
canvas "Daylo redesign concept" (claude.ai), which only the owner can open; the files here are the full copy.

![Today](redesign/today.png) ![Money](redesign/money.png) ![Add sheet](redesign/add-sheet.png)

## The direction

Today the app is built like a form: many equal boxes, borders and labels. The concept makes it feel like a quiet
notebook: one big number that matters per screen, more space, details only when asked for.

### 1. Navigation: one home, one "+"

- Bottom bar: **Today · Money · + · Tasks · Food**. It replaces the Finance / To-Do / Food switch plus the tabs
  inside each section.
- **Today** is a new home screen that answers "how am I doing today?": money left today, the next tasks, food
  progress and the evening check-in question.
- The **+** is always in the same place and opens one sheet with **Expense / Task / Food** tabs, instead of a
  different + in each section.
- Settings and switching user sit behind the coloured user icon at the top; the notification bell stays.

### 2. Visual language

- Warm off-white ground (`#F6F5F1`), white cards without borders, text `#1C1B19`, muted text `#6B6860`.
- One accent: deep green `#2F5D50` (dark hero cards `#1F3B34`). Orange `#B4541A` only for warnings (overdue,
  over budget). Blue `#3C6E9E` as a second data colour (protein, bills).
- Fonts: **Space Grotesk** for numbers and headings (money is the main thing on most screens), **Inter** for text.
- Each section has one dark **hero card** with its key figure ("€42.30 left today", "€1,123.40 remaining").
- Lists are grouped by day with the day's total; each row has a soft coloured icon tile for its category instead
  of text badges.
- **Chips instead of boxes** for category, date, Need/Want, project and comment (the same idea as the phone's
  new task popup in v2.18.0), everywhere.
- Rounded corners: cards 20–24 px, chips fully round, touch targets at least 44 px.

### 3. Adding things

- The amount is large in the middle of the sheet, the currency a small chip beside it.
- While typing, the effect is shown: "€30.80 left today after this" (today that check only comes after saving).
- Presets are one-tap chips ("Coffee · €3.20") instead of a dropdown.
- The save button repeats the amount ("Add €12.50"). "Wait 48h" and "Save as preset" are text buttons under it.

### 4. Money section

- A single button at the top shows the period ("Dec 1 – Dec 31") and opens the period list.
- Spending / Bills / Wishlist / Savings / Stats become a row of pill tabs that can be swiped.
- One split bar shows Need / Want / Bills against the salary, instead of several separate summary cards.

### 5. PC version

Same colours and fonts; a left side menu (Today, Money, Tasks, Food, then Notifications, Settings and the user)
instead of the bottom bar; Today as a dashboard; adding opens the same Expense / Task / Food panel from the side.
Drawn in `redesign/pc-*.png`.

## How it would be built (when the owner asks)

1. **Design tokens** in one place: colours, fonts, radii, spacing. The 7 colour themes stay, as variations of the
   new palette (light and dark).
2. **Shared building blocks** used by both apps: hero card, list row, chip, labelled box, section header, bottom
   bar, sheet with tabs (about ten).
3. **Order of work**: the Today screen and the unified "+" sheet first, then one section at a time. Each step is
   shown in the demos (`tools/demo_here.py` and `tools/demo_here.py mobile`) before anything is released.

## Not decided yet

- Whether the owner wants this direction at all, or parts of it (for example only the unified "+" sheet).
- A dark version was offered but not drawn. The Foods tab on PC, recipes, meal prep, past-period editing and the
  Food settings pages are not drawn either.
- The green palette does not match the Daylo logo (purple, teal, coral); decide whether to bring the logo colours
  into the accents.
