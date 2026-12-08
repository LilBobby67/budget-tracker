"""Try the app on throw-away sample data, without touching your own.

    python tools/demo.py            PC app
    python tools/demo.py mobile     Android layout in a narrow window

The sample data is kept in the system temp folder between runs; delete the folder to start over.
Sync, if you sign in, uses the real server.
"""
import os
import sys
import tempfile
from datetime import date, timedelta

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

import flet as ft  # noqa: E402

import budget_data_manager as bdm  # noqa: E402
import updater  # noqa: E402

mobile = "mobile" in sys.argv[1:]
data = os.path.join(tempfile.gettempdir(), "budget-demo-" + ("mobile" if mobile else "pc"))
os.makedirs(data, exist_ok=True)
bdm.resolve_storage_dir = lambda is_mobile=False: data
updater.check_latest = lambda *a, **k: dict(version="0.0.1")  # no update prompt in a demo


def ago(days: int) -> str:
    return (date.today() - timedelta(days=days)).isoformat()


if not os.path.exists(os.path.join(data, "budget_config.json")):
    m = bdm.BudgetDataManager(base_dir=data)
    m.skip_onboarding()
    m.set_salary(2400)
    m.set_want_limit(300)
    m.add_recurring_bill({"description": "Rent", "price": 650, "start_date": ago(40), "group": "Home"})
    for what, price, category, necessity, days in (
        ("Groceries", 54.2, "Food", "Essential", 0),
        ("Bus card", 30, "Transport", "Essential", 1),
        ("Headphones", 89, "Shopping", "Unnecessary", 2),
        ("Pharmacy", 12.8, "Medicine", "Essential", 4),
    ):
        m.add_entry({"description": what, "price": price, "category": category,
                     "necessity": necessity, "date": ago(days)})
    m.add_savings_entry("deposit", 1200, ago(20))
    m.set_savings_goal(5000)
    m.add_todo({"title": "Pay insurance", "amount": 80, "due_date": ago(-5)})
    m.add_todo({"title": "Call the bank", "note": "Ask about the card"})

if mobile:
    import flet_app as ui
else:
    import budget_desktop_ui as ui


def main(page: ft.Page) -> None:
    ui.main(page)
    if mobile:
        page.window.maximized = False
        page.window.width, page.window.height = 412, 800
        page.update()


ft.run(main, assets_dir=os.path.join(REPO, "assets"))
