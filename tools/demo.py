"""Try the app on throw-away sample data, without touching your own.

    python tools/demo.py            PC app
    python tools/demo.py mobile     Android layout in a narrow window
    add "calendar" to open the to-do calendar straight away
    add "periods" for separate sample data whose current period starts on the 5th of this month
    add "payday" for sample data whose payday is today: a new period starts as the demo opens
             (made afresh on every run, so it happens each time)

The sample data is kept in the system temp folder between runs; delete the folder to start over.
Sync, if you sign in, uses the real server.
"""
import asyncio
import dataclasses
import os
import shutil
import sys
import tempfile
from datetime import date, timedelta

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

import flet as ft  # noqa: E402

import budget_data_manager as bdm  # noqa: E402
import updater  # noqa: E402

mobile = "mobile" in sys.argv[1:]
open_calendar = "calendar" in sys.argv[1:]
periods = "periods" in sys.argv[1:]
payday = "payday" in sys.argv[1:]
data = os.path.join(tempfile.gettempdir(), "budget-demo4-" + ("mobile" if mobile else "pc")
                    + ("-periods" if periods else "") + ("-payday" if payday else ""))
if payday:
    shutil.rmtree(data, ignore_errors=True)
os.makedirs(data, exist_ok=True)
bdm.resolve_storage_dir = lambda is_mobile=False: data
updater.check_latest = lambda *a, **k: dict(version="0.0.1")  # no update prompt in a demo


def ago(days: int) -> str:
    return (date.today() - timedelta(days=days)).isoformat()


_shift = 0
if payday:
    # Make the sample data as if it were 30 days ago, with payday on today's day of the month: when the
    # app opens, payday has come and the period rolls over (the "did your salary stay the same?" popup).
    _real_today = date.today()

    class _MonthAgo(date):
        @classmethod
        def today(cls):
            return _real_today - timedelta(days=30)

    bdm.date = _MonthAgo
    _shift = 5  # the sample purchases fall in that earlier period

if not os.path.exists(os.path.join(data, "budget_config.json")):
    m = bdm.BudgetDataManager(base_dir=data)
    m.skip_onboarding()
    if payday:
        m.set_salary_day(_real_today.day)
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
                     "necessity": necessity, "date": ago(days + _shift)})
    m.add_savings_entry("deposit", 1200, ago(20))
    m.set_savings_goal(5000)
    m.add_todo({"title": "Pay insurance", "amount": 80, "due_date": ago(-5)})
    m.add_todo({"title": "Call the bank", "note": "Ask about the card"})
    m.add_todo({"title": "Renew passport", "due_date": ago(3), "note": "Overdue: open it to move it to today"})
    # four items that overlap, to see how the calendar stacks them
    m.add_todo({"title": "Vacation", "start_date": ago(-2), "due_date": ago(-11), "note": "Flights booked"})
    m.add_todo({"title": "Conference", "start_date": ago(-4), "due_date": ago(-8)})
    m.add_todo({"title": "Course", "start_date": ago(-3), "due_date": ago(-9)})
    m.add_todo({"title": "Visitors", "start_date": ago(-5), "due_date": ago(-7)})

# folders to drag tasks between (also added to sample data made by older demo versions)
_m = bdm.BudgetDataManager(base_dir=data)
if not _m.todo_folders:
    for _folder, _title in (("Home", "Pay insurance"), ("Work", "Call the bank")):
        _task = next((x for x in _m.todo_tasks if x.get("title") == _title), None)
        if _task:
            _m.move_todo_to_folder(_task["id"], _folder)
        else:
            _m.add_todo_folder(_folder)
# a bill with an end date, to see how many months it has left
if not any(x.get("description") == "Phone instalments" for x in _m.recurring_bills):
    _m.add_recurring_bill({"description": "Phone instalments", "price": 35, "start_date": ago(40),
                           "end_date": (date.today() + timedelta(days=200)).isoformat(), "group": "Home"})
# one folder with an emoji in place of the folder icon, one with the standard icon
if "Home" in _m.todo_folders and not _m.folder_emojis:
    _m.set_folder_emoji("todo", "Home", "🏠")
# enough tasks that the list scrolls, to try dragging a task further than the screen shows
if len(_m.todo_tasks) < 15:
    for _title in ("Buy groceries", "Book dentist", "Fix the bike", "Return library books", "Plan birthday",
                   "Clean the garage", "Renew gym card", "Sort old photos"):
        _m.add_todo({"title": _title})
# a task that runs into next month, to see its bar stop at the month's edge
if not any(x.get("title") == "Trip abroad" for x in _m.todo_tasks):
    _next_month = (date.today().replace(day=28) + timedelta(days=4)).replace(day=1)
    _m.add_todo({"title": "Trip abroad", "start_date": (_next_month - timedelta(days=3)).isoformat(),
                 "due_date": (_next_month + timedelta(days=2)).isoformat()})
del _m

# "periods": the current period starts on the 5th, so this month's calendar shows the end of the previous one
if periods:
    _m = bdm.BudgetDataManager(base_dir=data)
    _start = date.today().replace(day=5)
    if _m.period_start < _start <= date.today():
        for _what, _price, _day in (("Cinema", 24, 2), ("Groceries", 41.5, 3), ("Fuel", 60, 4)):
            _m.add_entry({"description": _what, "price": _price, "category": "Other", "necessity": "Essential",
                          "date": _start.replace(day=_day).isoformat()})
        _ok, _info = _m.trigger_early_payday(_start.isoformat())
        print("periods demo:", _ok, _info)
    del _m

bdm.date = date  # back to the real date before the app starts

if mobile:
    import flet_app as ui
else:
    import budget_desktop_ui as ui


def controls_of(node, seen=None):
    seen = set() if seen is None else seen
    if isinstance(node, (list, tuple)):
        for item in node:
            yield from controls_of(item, seen)
    elif isinstance(node, ft.BaseControl) and id(node) not in seen:
        seen.add(id(node))
        yield node
        for field in dataclasses.fields(node):
            if field.name != "parent":
                yield from controls_of(getattr(node, field.name, None), seen)


def words(node) -> str:
    return " ".join(str(c.value) for c in controls_of(node) if isinstance(c, ft.Text))


async def show_calendar(page: ft.Page) -> None:
    await asyncio.sleep(2.5)
    roots = [page.controls, page.appbar, page.navigation_bar]
    todo = [c for c in controls_of(roots) if getattr(c, "on_click", None) and "To-Do" in words(c) and len(words(c)) < 20]
    for _ in todo[:1]:
        result = todo[0].on_click(ft.ControlEvent(name="click", control=todo[0], data=None))
        if asyncio.iscoroutine(result):
            await result
    await asyncio.sleep(0.8)
    if mobile:
        bars = [c for c in controls_of([page.controls, page.navigation_bar]) if isinstance(c, ft.NavigationBar)]
        bars[-1].selected_index = 1
        result = bars[-1].on_change(ft.ControlEvent(name="change", control=bars[-1], data="1"))
    else:
        buttons = [c for c in controls_of(roots) if getattr(c, "on_click", None) and words(c).strip() == "Calendar"]
        result = buttons[0].on_click(ft.ControlEvent(name="click", control=buttons[0], data=None))
    if asyncio.iscoroutine(result):
        await result


def main(page: ft.Page) -> None:
    ui.main(page)
    if open_calendar:
        page.run_task(show_calendar, page)
    if mobile:
        page.window.maximized = False
        page.window.width, page.window.height = 412, 800
        page.update()


ft.run(main, assets_dir=os.path.join(REPO, "assets"))
