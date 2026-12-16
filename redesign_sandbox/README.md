# Redesign sandbox

The phone app of the "calm ledger" concept (docs/REDESIGN.md), as a separate Flet app on invented data.
It imports nothing from the real app and never reads or writes your data; everything is gone when the window closes.

    python tools/demo_here.py sandbox            open it on the screen that holds VS Code
    python redesign_sandbox/phone_app.py money:Stats

What works: Today; Money (spending with search, projects, need/want, edit and delete, past periods you can unlock; bills with groups
and pay-adds-spending; wishlist with the 48 h pause and "I resisted"; savings goals with projections and a withdraw warning; stats with
trend and projects); income, extra income and payday rollover; Tasks (steps, reminders, repeat, categories, calendar with bills, shopping list);
Food (meals, portions, favourites, recipes with batch cooking and shopping list, weight and BMI, goals from your profile); notifications;
settings (dark mode, accents, people, sync sign-in form, backup, updates, reminders, food on/off, welcome tour). Mindful pause on big wants.

Start screens: today (default), money[:Spending|Bills|Wishlist|Savings|Stats], tasks[:List|Calendar],
food[:Today|Eating|Recipes|Body], add[:0|1], notifications, settings, onboarding, payday, reminders, food_settings, backup, updates, appearance, users, budget, sync, language, dark.

Files: theme.py (colours, blocks), state.py (sample data), screens_*.py (tabs), sheets.py (bottom sheets),
pages.py (notifications and settings), phone_app.py (shell and navigation).
