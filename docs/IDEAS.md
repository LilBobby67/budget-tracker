# Ideas and features not built yet

Collected on 2026-12-10 from the conversations so far. Nothing here is approved work: ask before building.

## Wanted later (the owner said so)
- **CSV import of bank statements as a statistics setup** (discussed 2026-12-14, nothing built). Needs the banks
  used and an anonymised sample export from each. Decided direction:
  - It does **not** create purchases. Imported history is only for statistics from before the person started
    using the app: it never changes balances, carryover or the period files. Transfers between a person's own
    accounts must be skipped.
  - Rejected by the owner: reading bank-app notifications (too intrusive, needs a native Android service and a
    sensitive permission) and regular CSV imports as a way to enter data (more work than entering it directly).
    Open-banking APIs (PSD2 through an aggregator) were judged too costly and complex for now.
  - **A guided setup, closed when finished**: (1) choose the file, detect encoding, delimiter and header row,
    confirm the date, amount and description columns, remember the mapping per bank; (2) a few questions:
    currency, whether it is the main account, payday so the periods match the app's, keep raw rows or only
    monthly totals; (3) incoming money: mark salary, refunds and own transfers; (4) **vendors, not transactions**,
    sorted by total spent, each with a guessed category and a dropdown, a progress line such as "covers 82% of
    your spending", "rest as Other", search and merge; (5) a quick check of one-off payments, possible
    subscriptions and transfers; (6) summary, Finish, then open the statistics. Nothing is stored until Finish.
  - Guessing: a keyword list for common local vendors plus the person's earlier choices (a second import should
    need far fewer clicks). Clean vendor names (strip numbers, city, card codes) before grouping. Use the app's
    own categories so history compares with real data later. Re-running with another file skips rows already seen.
  - **Statistics to show**: spending and income per period over time, category mix over time, savings rate and
    how steady it is, top vendors, subscriptions and repeat payments (can pre-fill recurring bills), spending
    rhythm across the pay period and weekdays, spikes and one-offs shown apart, and a before/after comparison with
    the person's own periods once there are a few.
  - **Recommendations by rules, not AI**, each explained with its numbers: per-category limits suggested from the
    typical spend, a daily budget that follows the person's pattern, "these N payments look like subscriptions"
    with a button to add them as bills. Profiling only as neutral descriptions (steady or uneven months, spending
    early or evenly in the period); no labels or scores.
  - Privacy: parse on the device, never upload, do not keep the file path. Open question for the owner: should the
    history sync between devices or stay on the one where it was imported (local is simpler and safer).
  - Risks: categorising is the hard part, cash never appears in a bank file, banks usually export only 12-24
    months, several accounts need several imports, and a long vendor list with dropdowns needs a phone-friendly
    layout (probably a tap-to-pick sheet) checked on a real phone.
  - Build order: import with column mapping, merchant and category review, the first two charts, subscription
    detection and suggested limits, then the before/after comparison. Shared module for both apps, like
    `nutrition_ui.py`.
- **Camera scanning** of barcodes or nutrition labels: "maybe come back to that a lot later". Input is mainly
  on the phone.

## Food
- **Barcode and online food search** (Open Food Facts). Suggested because the built-in list is small.
- **Measured burn** (offered on 2026-12-13, to follow the weight prompt): after about 3 weeks of food logs and
  weigh-ins, work out what the person really burns from intake against the weight trend, using well-logged days
  only, and base suggestions on it, with the formula as fallback. It would also cover metabolic adaptation.
- **"Lose fat and build muscle"** as a fourth goal: left out "for now". About maintenance to 300 kcal under,
  protein 1.8-2.2 g/kg, progress judged by waist and body fat more than the scale, no goal weight needed.
- **Workout log** (exercises, sets, reps, weight, progress per exercise): only if wanted after using the activity
  marks. Ready-made programmes were advised against.
- From the check of the formulas against published sources (2026-12-14), judged low to medium and not done:
  call the "there by" date the earliest one (7,700 kcal/kg overstates loss over time). The activity
  multipliers were kept. The wellbeing thresholds, the 150 kcal steps and the 100 kcal prompt threshold are
  design choices with no research behind the exact numbers.
- The original plan is in `nutrition_module_plan.md`. It was a starting point; the built module differs
  (one `nutrition_ui.py` for both apps, food syncs with the budget). The "kcal avoided" idea was dropped.

## Offered and not taken up
- To-do: a daily reminder for overdue tasks, and an "Overdue (n)" heading. ("Move to today" was built.)
- Users: an optional PIN per user.
- Sync: when the same item is edited on two devices, keep the later edit (now the last device to sync wins).
- Spell out "mo left" in the savings goal estimate, as was done for bills.
- Food: removing a single prepped portion without removing the whole batch.

## Skipped for now
- Deleting the downloaded APK after an update.
- Windows code signing (removes the "Windows protected your PC" warning; free options need an open-source
  licence, which is the owner's call).

## iPhone version (asked about, nothing done)
- Free and lasting: a home-screen web app, without timed reminders.
- Free, own phone only: sideloading (SideStore).
- Reliable for other people: Apple developer account (99 USD a year) and TestFlight or the App Store.
