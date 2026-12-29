# Continuing work on another PC

State as of 2026-12-28: `main` is the working branch and v2.23.0 is the latest tag (v2.18.1 only makes the data folder
before its lock file, which crashed a fresh folder). Older `feature/*`, `fix/*` and `ui/*` branches are finished work.

**Redesign work lives on the branch `daylo-new`** (not in `main`): a separate phone-layout app on the real data layer,
a clickable fake-data sandbox and mockups of every page. Start with `docs/DAYLO_NEW.md` on that branch
(`git fetch && git checkout daylo-new`). It is not approved or released; sync is left out of it on purpose.

## Where things stand

Nothing is half done: everything built so far is committed and released. The owner's plan is to use the app and
improve comfort and looks in small steps (see "Comfort suggestions" in IDEAS.md). CSV import comes some other time.

v2.16.0:

- Renamed to **Daylo**, with new lettering drawn by `tools/make_wordmark.py`.
- Comfort fixes: calendar "+N more" under the right days, no cut-off rows in PC Transactions, shorter phone
  filters, "Need / Want" everywhere, short dates ("Dec 14", `translations.nice_date`), safer deleting (folders
  ask first), and "Done" / "Tomorrow" / "Open" on the reminder popup.
- Not yet tried on a real phone. "Done" and "Tomorrow" were only checked by tests. The Estonian and Russian
  wording has not been read by a speaker.

To check from earlier versions:

- The phone layout of the new Food features has not been checked on a real phone or in screenshots: quick add by
  weight, editing food, the goal window, activity card and charts, and the advice cards.
- Wellbeing reminder (v2.12.0) not yet seen on a real phone.
- A build-muscle or maintain target saved before v2.14.0 is 5 % low until "Use as my daily targets" is tapped.

## Projects and editing old periods (v2.15.0)

- **Projects**: a label on purchases that can span periods (config list `projects`, entries carry `project` id).
  Closed projects are archived (look only). One project at a time can be the default for new purchases.
- **Editing an old period**: the banner has "Unlock editing". Only purchases and extra income can be changed, as a
  draft in memory. Save shows the changes and the effect on the starting money of later periods; Confirm writes the
  period and the later periods together. Cancel, switching period, 5 minutes idle, the app going to the background
  (Android) or a reload discard the draft. See `past_edit_ui.py` and "Fixing a mistake in an old period" in
  `budget_data_manager.py`.
- Not yet seen on a real phone: the banner with Save/Cancel, the save popup, and the keyboard-blank fix on the
  to-do screen. The Estonian and Russian texts have not been read by a speaker.

v2.15.1 fixes a crash when searching for an ingredient while making a recipe (seen on a real phone).

## v2.17.0: bell, daily check-in, user colours, notification icon

- **Bell** (`inbox_ui.py`, data in `reminders.inbox`) at the top of both apps. Due tasks stay until done or their
  date moves; the evening check-in until what it asks about is filled in; bills, payday and planned purchases until
  cleared (today only). The phone has no popup any more (the system notification plus the bell); the PC keeps its
  popup and closing it leaves the entry in the bell.
- **Daily check-in**: one reminder (the old "wellbeing reminder" switch, same stored keys `reminders.mood_on` and
  `mood_at`) that asks about wellbeing, activity or both, whichever is tracked and still open
  (`Nutrition.checkin_kind`). New switch "Track wellbeing" (`mood_track`) hides the ratings, chart and advice. The
  once-a-day questions on the Today tab are gone; both live on the Body tab. Text is now "How did you feel today?".
- **Rest day** chip on the activity card (`rest_days`): answers the activity question without counting as active.
- **Phone**: no reminder popups or startup toasts (system notification and the bell only); notification numbers
  follow their content (`reminders.notification_id`) so a new one no longer replaces one still in the shade; the
  back gesture on a Settings subpage goes back to the list like the arrow (`open_settings_sheet`: the sheet
  is closed and shown again without animation, and closing Settings has no slide-out). The Settings sheet has one
  fixed height. Back and a drag arrive as the same "closed": a close within 3 s of a touch on the handle
  (`on_long_press_down`, which does not block the drag) counts as a drag and leaves Settings. Not tried on a phone.
- **Users**: each user has a colour (`profiles.COLORS`). The phone shows only a coloured icon; the PC shows the
  icon in that colour with the name.
- **Notification icon**: white logo silhouette in `android_res/` (made by `tools/make_notification_icon.py`, wired
  through `pyproject.toml`). Only visible in a real APK; use the test-apk workflow to look at it first.
- Only checked in tests: the phone top bar with the extra bell (crowding on a narrow screen), the bell panel on a
  phone, and the Estonian and Russian texts.

## v2.17.1: notification sound, popup field colours

- **Phone notifications** go to our own channel `daylo_reminders` ("Reminders", high importance, sound and
  vibration; `reminders.CHANNEL_ID`). Android fixes a channel's sound when it is first made: a different setup needs
  a new id. Not yet heard on a phone.
- **Popup field colours**: `ui_kit.style_popups` hooks `page.show_dialog` only once and uses the newest palette.
  Before, every restart for another user added a hook, and the oldest one painted the fields in the previous
  user's theme (pale fields with light text in the first-time setup).

## v2.18.0: tidier phone forms, no keyboard jumping up

- **Keyboard**: on the phone no popup field takes the focus by itself (`ui_kit.no_autofocus`, run by the
  `style_popups` hook with `keyboard=False`). The one exception is a new task's title, marked with `data=KEEP_FOCUS`.
- **Add task (phone)**: title and note, then chips (Due date, Remind, Folder, Price, Subtasks) that open their fields;
  a chip switched off leaves that part out of the task. "+ Start date" under the due date, reminder date and time
  on one row, "+ New folder…" in the folder list. The PC form is unchanged.
- **Add entry (phone)**: Category and Date share a row; every box is one height (`ENTRY_ROW_H`) and carries its name
  on the top edge. Flet has no setting to keep a label there, so `edge_label` draws it over the box. Text boxes and
  dropdowns draw their outline 4 px inside their height, so the date box is 4 px lower.
- **Food quick add (both apps)**: Meal and Price share a row, the per-100 g total sits in a tinted box, and the
  ready-made and price notes only show once a ready-made food is picked or a price typed.
- Not yet seen on a real phone.

## PC: phone features brought over (after v2.24.0, not released)

The PC app now has: shared projects (invite codes, splitting, paying, member removal, news as a
toast), receipt scan from a picture file, task photos, PIN lock (on opening, after a minute
minimised, Ctrl+L), undo after deletes, category auto-fill, the daily/weekly figure, and the
one-tap date picker. `photos_ui.py` holds the PC photo block.

Left out on purpose as touch or phone things: swipe between tabs, the + that hides on scroll,
system notification buttons, taking a photo with the camera.

PC layout redesign (released in v2.25.0): left menu with seven screens, a header per screen and
the money figures as one slim bar on Today, Money and Analytics (the arrow opens all eight).
- Today (`IDX_HOME`): today's purchases and unpaid bills, today's and the next tasks, food and water, what you owe.
- Money: transactions table; the right panel switches between Purchase and Recurring bill; "All bills" shows the
  bill list in place of the transactions.
- Savings & wishlist: savings and impulse control on one page.
- Planner: task list, form or chosen day on the left, calendar on the right (multi-day tasks inside the day boxes);
  a task dragged from the list onto a day gets that date (`move_todo_to_day`).
- Meals: the day with saved foods beside it. Body & progress: eating statistics and body figures together.
Old tab numbers still work: `MERGED` in `budget_desktop_ui.py` sends them to the page that now holds them.
Mockups: the private artifact "Quillo PC redesign". Copies of the files from before each step are in
`../pc_before_redesign/` and `../pc_before_merge/`.
On PC the Extra income form starts closed (its button opens it).

Android notifications (released in v2.25.0, untried on a phone): a tap opens the app and leaves the
notification in the shade; a task's Done and Tomorrow buttons remove it without opening the app. With the app
closed, Android keeps the press and it is applied at the next opening, so a "Tomorrow" reminder is only planned
then. Scheduling it at once would need a changed copy of the flet-notifications Dart code.

## Setup

The budget data and `API.env` are not in the repository (it is public). Data comes over with the app's sync;
`API.env` is only needed where the exchange-rate key is used and has to be copied by hand.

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

- **v2.8.0 is a mistake**: its tag was pushed before the commit existed, so it holds the v2.7.0 code. Delete that
  release and tag if they are still there.
- **v2.9.0** adds the in-app Android update (see "Updating the Android app from inside the app"; the release
  workflow builds `ext/` for the first time with this tag, so check that the release run went through), the
  Ticky wordmark in the top bars (`wordmark_on_dark.png` / `wordmark_on_light.png`, picked by the theme's text
  colour through `ui_kit.wordmark`) and the daily card change below. None of it has been tried on a real phone
  except the installer, which was tried with a test build.
- **v2.14.0**, Food on both apps:
  - The goal is chosen (Lose weight, Build muscle, Maintain; `goal.kind`). Building shows every macro, counts
    falling short as the miss, and after 3 weeks of weigh-ins suggests more or less food (`weight_advice`).
    A "lose fat and build muscle" choice was discussed and left out.
  - The 5% safety margin (`SAFETY`) is used only for losing. Saved targets do not change by themselves.
  - When the weight has moved the suggestion by 100 kcal, Today offers a new target (`target_advice`, `target_kg`).
  - Activity (gym, run, walk, ...) is marked on Today and charted on the Body tab; it never changes calories.
  - Wellbeing and activity charts cover the current week, month or year, with arrows to earlier ones.
  - Logged food can be edited, and deleting it asks first.
  - Not built: a measured burn from food logs and weigh-ins, and a workout log. The phone layout was not looked at
    in screenshots, and the Estonian and Russian wording is unchecked.
- **v2.13.0** lets quick add take either total calories or kcal per 100 g plus the weight, on both apps.
  Macros are then per 100 g too, and the entry keeps its grams so it can be re-weighed. The last way used is
  remembered (`quick_per100`). The phone layout was not looked at.
- **v2.12.0** adds wellbeing ratings and diet breaks to Food, on both apps. A day is rated 1-5 with optional tags
  (`mood` in `nutrition.json`); the Today tab asks until "Done" is tapped, and the Body tab holds the rating and a
  week / month / year chart. A low week while dieting brings a suggestion (`Nutrition.mood_advice`: more food, a
  diet break, rest, or a doctor; never less food). Its thresholds are our own choice, not from research. A diet
  break (`diet_break`, finished ones in `breaks`) eats at maintenance for 1 or 2 weeks and then restores the diet
  targets; `targets_on(day)` gives the target that counted on a day. A wellbeing reminder (20:00 by default, on
  when Food is on) has its switch and time in Settings > Food. The food logging streak is gone: that box now shows
  days logged. Not tried on a real phone, including the notification; the phone layout was only seen in the demo.
- **v2.11.0** counts the days of the period that went over the daily spendable (`over_days` / `days_over` in
  `calculate_daily_budget`, bills and recurring payments left out), shows the count on the daily card and marks
  those days orange in the spending calendar on both apps. The phone gets that calendar too: an icon beside search
  opens it, and tapping a day filters the list. Past-period archives have no marks. `ui_kit.ink` now remembers its
  results: recalculating colours on every redraw made the phone's to-do list lag. Neither the calendar nor the
  speed-up has been tried on a real phone, and the PC calendar marks were not checked on screen.
- **v2.10.0** redesigns the PC Food tabs (layout only; the phone layout is unchanged) and adds "Skip the whole day"
  on both apps. A skipped day is stored in `nutrition.json` as `skipped` (list of dates, merged as a set in
  `sync_merge`). It is left out of averages, on-target and protein counts, the week bank and the dinner reminder,
  and keeps the streak going without adding to it; logging food on the day takes the mark off. In the simple PC
  view (calories only) the gauges are compact with a "This week" chart beside them.
- **v2.9.1** adds a hairline between days in the transaction list ("Other expenses", only when sorted by date;
  `ui_kit.day_gap` / `day_changes`, 2 px at 55 % of the muted colour, chosen by the owner in the demos).
- **Daily card:** once an everyday purchase dated today exists (bills do not count), the card's big number is
  what is left of today's share ("LEFT TODAY"; 0 and a red "Over today by" note when it is used up) and the
  usual daily spendable becomes the small line. Today's share is the figure from the start of the day
  (`daily_start` in `calculate_daily_budget`); `ui_kit.daily_today_view` builds the texts for both apps.
- **v2.8.1** is described below under "What changed in v2.8.1". It has only been checked in the demos on PC:
  nothing in it has been tried on a real phone yet.
- **v2.7.0** added meal prep (a cooked batch split into planned portions, `prepped` in `nutrition.json`) and a
  fix for white text on light themes at other UI sizes. Not yet checked on a real phone: meal prep and its
  sync between PC and phone. A device on an older version does not show planned portions.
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

## Renamed to Daylo (v2.16.0)

The visible name is now **Daylo** (was Ticky). Package id, `BudgetTracker` file names and data folders are
unchanged. The wordmark pictures were redrawn; the triangle logo is the same. A small iPad app also uses the name
"Daylo", which matters only if the app is ever published in a store.

## What changed in v2.8.1

**Name and logo**
- The app is now called **Ticky**. As with the earlier renames, only the visible name changed: package id,
  `BudgetTracker.exe`/`.apk` and data folders stay, so updates and data carry over.
- New logo, the owner's penrose-style triangle: `assets/icon.png` (1024, transparent, fitted for round
  launcher icons, white background in the two build workflows), `assets/logo_mark.png` (top bar) and
  `assets/app_icon.ico` (Windows). The white parts of the drawing are kept as drawn.

**Food: money removed**
- Food has no stored prices: prices differ by shop and change too often. Only quick add takes a price, for
  eating out. Do not bring back price lists, recipe costs or amounts on shopping tasks. Shopping lists made
  before this still carry their estimated totals, and ticking them records the spending.

**Food: adding**
- The + on the phone's Today tab is quick add. "Add from list" opens one popup with tabs Pinned / Meals /
  Recent / All; each row has a + that opens a confirm window (amount and meal). Names are not tappable.
- Quick add has ready-made presets (`EATING_OUT` in `nutrition_data.py`): eating out and shop sandwiches and
  filled buns, with emoji. Calories are shown about 10 % high on purpose. The figures are rough estimates.

**Food: screens**
- Own Food settings page (PC settings nav, phone settings list): section on/off, Simple view, "Show protein"
  (simple view only, off by default) and Track water. Simple view has larger gauges.
- Meal cards and Foods tab sections share one design with a tinted header. Foods rows are compact (phone: name,
  +, three-dot menu). Phone has a full-width "New food | New recipe" bar.
- Meal prep shows each batch with day chips. Skipping a day moves that and the later portions of the batch
  forward. There is no way to remove one portion only (offered, not asked for).

**Readability**
- Text colours are made readable for every theme: `refine_palette` adds `primary_text`, `success_text`,
  `warning_text` and `danger_text`; `ui_kit.ink(colour)` does the same for any other hue. Use these for text
  and keep `primary`, `success` and so on for fills. Labels on filled buttons use
  `contrast_text_for_bg(fill)`, which gives dark text on bright fills.
- `python tools/contrast_check.py` checks all themes in both apps. At the 3.5:1 limit it found nothing at
  release; it has not been run at the stricter 4.5:1.

## Updating the Android app from inside the app

- `ext/` is a small Flet extension (`flet_apk_install`, Python plus a Flutter/Android part) that opens Android's
  installer for an APK in the app's own cache. The update button downloads the APK there, checks it against the
  signed checksum, opens the installer and deletes the file at the next start (`update_ui.py`, `updater.py`).
  Without the extension in a build, or if the installer fails, it falls back to the browser download.
- Both build workflows turn `ext/` into a wheel and append it to `requirements.txt` on the runner (the Android
  build cannot install from a folder). It is excluded from the APK itself. The extension uses its own
  `ApkFileProvider` class: Flet's app template already declares the standard one.
- A phone on an older version still gets the old browser download once; after it has this version, updates
  install from inside the app. Android asks once to allow the app to install apps.
- Tried on a real phone with a test build ("Ticky Test" from a `feature/**` branch builds beside the real app):
  permission, download, installer and the cleanup at start all worked.

## How releases go

Commit to `main`, then push a `v*` tag. GitHub tests, builds, signs and publishes the release (about
20 minutes). Installed apps then offer the update.

## Not in the repository

- Nothing else is needed: exchange rates use a public address without a key (`API.env` is no longer read).
- Personal data (`budget_data.json`, `budget_config.json`, `monthly_data/`, `backups/`) is git-ignored too.

## Phone layout: header, large text, narrow screens (v2.23.0)

Android only (`flet_app.py`; changes in shared modules are gated to the phone). The top bar is logo and name on every
tab; the period and Payday have their own row on Finance. `tight_layout()` (UI size over 115% or width under 350)
stacks what was side by side, `_ui_scale_cap` on a control limits how far a dense block grows. Bottom sheets keep
above the three navigation buttons (`SafeArea`). Not yet checked on a real phone: three-button navigation, the top
bar while scrolling, the system font size setting.

## Renamed to Quillo (v2.23.0)

The visible name is now **Quillo** (was Daylo): `translations.py` (app title, pill, onboarding, reminders, What's new),
wordmark pictures (`tools/make_wordmark.py` draws Q-u-i-l-l-o, the triangle sits in the final o; calm copies via
`tools/make_calm_logos.py`), product name in `release.yml`, `test-apk.yml`, `tools/build_windows_exe.ps1`, README, CLAUDE.md.
Unchanged on purpose: package id, `BudgetTracker` file names, data folders, notification channel `daylo_reminders`
(renaming a channel resets users' sound settings), the old Daylo name in earlier sections and `docs/redesign/`.

## v2.22.0: weekly spendable, task photos, view sheet, What's new popup

- Weekly/daily spendable toggle in Settings (`spend_mode`, local-only); Monday weeks prorated by day count.
- To-Do: read-only task view sheet (Edit button opens the editor); local-only photos in `task_photos/` (1600px, max 8, camera via `flet_camera` on phone, swept at start-up, not synced/backed up).
- Bell: Clear button dismisses a task reminder until its date/time moves.
- Coloured gradient hero card, harmonised section colours, new filter panel, outlined rows, bill sums left.
- `whats_new.py`: one-time popup after update; add a `NOTES` entry (en/et/ru) per release, keyed by version.
- Unverified on device: camera/picker, APK build with `flet-camera`.

## v2.21.0: folder tiles on To-Do, outline category icons, Savings buttons

- To-Do (phone): an Open / Done toggle across the top, then the folders as wrapping tiles (no sideways scroll) with
  counts. A tile filters the list; a "+ New" tile makes a folder; the selected tile has a pencil (long-press also edits)
  and the edit dialog moves a folder left/right (`move_todo_folder`). A chevron collapses the tiles to one line
  (`todo_strip_collapsed`). The title card is gone; "Still to pay" follows the picked folder. Under All the cards are
  listed folder by folder (the order that is stored) and cannot be dragged; drag inside one folder or onto a tile.
- Transactions: the upcoming-dues section remembers being minimized (`dues_collapsed`; it was kept in memory only and
  reset on every launch). Both new flags are device-local (`sync_merge.LOCAL_ONLY`).
- Category icons are outlined (colours unchanged). Savings hero: tinted Deposit / Withdraw buttons.
- Not confirmed on the phone. Folder order across synced devices was not tested. The PC app is unchanged.

## v2.20.2: lighter Settings slide on the phone

- v2.20.1 fixed list scrolling, but the Settings panel still slid at a low frame rate. Now: the shade fades by its
  colour (`animate`) instead of its opacity (a full-screen opacity fade redraws off screen every frame), the slide
  starts 80 ms after the panel is added (was 20 ms; the first frames were dropped while the phone laid it out), and
  the setting groups clip with `HARD_EDGE` instead of `ANTI_ALIAS`. Not yet confirmed on the phone.

## v2.20.1: smoother phone scrolling and Settings slide

- v2.20.0 felt laggy on the phone (lower frame rate when scrolling Transactions / To-Do and when Settings slides).
  Python-side build times were unchanged (measured against v2.19.0, also on a large data set), so the suspects were
  drawing costs it added: accent stripes clipped round (`ClipBehavior.ANTI_ALIAS` on overdue cards, savings rows,
  calendar bars) and the + button hiding in the same moment the Settings panel slides. Accent cards now use an even
  accent outline and a faint tint, no clipping; the + button goes after the slide in and returns after the slide out.
  Not yet confirmed on the phone.

## v2.20.0: calm themes, rounded headers, phone fixes

- **Calm themes**: seven muted themes (`CALM_THEMES` in `budget_data_manager.py`, built by `_calm_palette`), one
  partner per standard theme, listed as their own group in both theme pickers. New users start on Calm Slate
  (`DEFAULT_COLOR_THEME`); saved settings keep their theme. A calm palette carries `"calm"` (a saturation cap):
  `refine_palette` turns it on with `charts.set_calm`, and `charts.hue` then mutes every colour, also the fixed ones
  (categories, folders, charts, tags, avatars). `blend_hex_colors`, `with_alpha`, `readable`, `ink` and canvas
  `charts.paint` pass colours through it; hard-coded hex in the UI files is wrapped in `tone(...)`. It is process-wide
  state, so `conftest.py` resets it for every test. Calm themes have their own Transactions header colours
  (`sec_income` etc., `ui_kit.section_hue`) and muted logo pictures (`assets/*_calm.png`, made by
  `tools/make_calm_logos.py`).
- **Rounded headers**: section headers, folders and accent cards had a thicker left border, which makes Flutter drop
  the rounded corners. Headers and folders now have an even border (`HEADER_RADIUS`, `FOLDER_RADIUS`); accent cards,
  calendar chips and multi-day bars keep their stripe inside a rounded box that clips it. Phone list headers share
  one height, `HEADER_H` in `flet_app.py`.
- **Phone fixes**: the Wishlist "+" form crashed (`titled()` wrapped around a `heading()`, also in two other places).
  The Settings panel fills the space under the app bar (the overlay starts below it; a height from the whole screen
  pushed its top under the bar), the settings button closes it again, and the + button hides while it is open.

## v2.19.0: food data safety, sync guard, phone Settings panel

- **Food data lost after an update** (seen once on a phone; yesterday's automatic backup still had it). Likely
  cause: a background reader (bell, reminders) found `nutrition.json` unreadable while it was being saved, set it
  aside as `.damaged-<time>` and started empty, and sync then spread the empty file as deletions. Now:
  - `storage.write_atomic` uses a temp name per thread as well as per process (threads collided before).
  - `nutrition_data.read_file` tries again (5 x 0.1 s) before calling a file unreadable. Only the app's own copy
    (`Nutrition(..., rescue=True)`) ever sets a file aside, and then it says so once (`nutrition_ui.tell_set_aside`).
    Lookup copies in `reminders.py` use `rescue=False`.
  - A backup stops with an error instead of leaving Food out when the food file cannot be read.
  - **Sync guard** for all data (`sync_merge.counts` / `drops`, `sync_engine.DataDrop`): when a kind with at least
    10 records would lose more than half, sync pauses before uploading and asks; "Sync anyway" goes on.
- **Phone Settings** is now its own sliding panel over the page (`open_settings_sheet`), not a system sheet: the
  back button (root view `can_pop` / `on_confirm_pop`) steps back from a subpage like the arrow, and on the list it
  slides the panel down; the handle drags it, a tap on the dimmed page closes it. Escape stands in for back in the
  demo. Not tried on a phone: check the keyboard over the Income fields.

## Phone: subtask entry and notification taps (v2.23.0, not yet tried on a phone)

- Enter in a subtask box moves to the next empty one and keeps the keyboard (`SubtaskEditor(keep_keyboard=True)`).
- Each Android notification has a payload; a tap opens its tab, and task ones have Done / Tomorrow / Open
  (`reminders.respond`). The buttons open the app, because Python does not run in the background.
- Check on a phone: the keyboard stays up and the box stays visible above it; taps work with the app open, in the
  background and closed; the arrow shows the three buttons. A sheet left open stays on top of the new tab.

## Phone: calmer Add Entry form (v2.23.0)

Presets (pick, save, manage) are one button beside the title; Comment and Project are behind chips
(`option_chip`, shared with the task form); Wait 48h sits beside Add Entry.

The phone's food Quick add follows the same pattern: ready-made foods in a button by the title, macros and
price behind chips (the macro chip is remembered, `quick_macros`). The PC popup is unchanged.

## Phone: forms are bottom sheets

On the phone anything you fill in opens as a sheet (`ui_kit.form_sheet` / `bottom_sheet`); yes/no questions stay
popups. The food and purchase `dialog` helpers pick by `has_inputs`. The new-profile name prompt is still a popup.

## Estonian and Russian wording pass (v2.23.0)

All strings in both languages were reread and the unnatural ones rewritten. Russian shows its own units
(`nutrition_ui.RUSSIAN_UNITS`). Phone clipping at large text or long labels is fixed on the Food day (buttons,
meal headers) and folder tiles. Not yet read by a native speaker.

## Pillow in the Android build

Task photos are shrunk and turned by Pillow, which the APK only has if `requirements.txt` lists it. It was
missing in v2.22.0 and v2.23.0: the phone kept photos at full size and took only JPEG and PNG. Photos added
on those versions stay as they were.

## Receipt scanning, phone (v2.24.0)

`receipt_scan.py` sends a shrunk photo to Gemini's Interactions API (`store: false`) with the user's own key,
kept in `gemini_key.txt` in the profile folder (git-ignored, not in backup or sync). It only fills the Add Entry
form. Google's terms allow only paid (billing-enabled) use when an app is offered to people in the EEA, the UK
or Switzerland: settle that before releasing it to others.

## Phone comforts (v2.24.0)

- The + button hides while a list is scrolled down. Sideways swipes change the bottom tabs.
- Undo after deleting (`undo_point` / `undo`, `delete_with_undo` in `flet_app.py`; food log in `nutrition_ui.py`).
- A new purchase takes category and need/want from the last one with the same description.
- Optional PIN (`app_lock.py`, `lock.json`, per user and device, never synced). A screen lock, not encryption.
  A forgotten PIN: the recovery code, or (signed in to sync) the account password.
- A calmer home card was compared and turned down: the old one stays.
- Fixed on the way: `sync_ui.start` replaced the app's lifecycle handler, so it never ran.

## Shared projects, phone (v2.24.0)

`shared_projects.py` / `shared_ui.py`. A project with `share` is published to three Supabase tables
(`trips`, `trip_members`, `trip_items`, sealed with a key carried in the invite code). **`supabase/schema.sql`
has to be run again in the SQL Editor before this works.** Publishing mirrors this account's purchases of the
project; it runs after each sync and when the project is opened. Next steps discussed: who paid for whom,
then marking debts paid. The PC app publishes but has no screens for it.
Splitting (table `trip_debts`): the buyer asks members for shares of a purchase; a share costs nothing until the
debtor taps Paid, then it is their expense and the buyer's extra income (`settle_debt`, once per debt, remembered
in `settled_debts`). Other currencies are not converted. No push: each side learns of it at its next sync.
The trip's creator can remove a person; `trip_removed` then stops that account rejoining with the old code.
