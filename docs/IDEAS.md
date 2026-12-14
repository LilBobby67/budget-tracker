# Ideas and features not built yet

Collected on 2026-12-10 from the conversations so far. Nothing here is approved work: ask before building.

## Wanted later (the owner said so)
- **CSV import of bank statements**, for statistics from before someone started using the app. Needs the banks
  used and a sample export with made-up details. Imported history must not change balances; transfers
  between a person's own accounts must be skipped.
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
