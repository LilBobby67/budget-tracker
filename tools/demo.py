"""Try the app on throw-away sample data, without touching your own.

    python tools/demo.py            PC app
    python tools/demo.py mobile     Android layout in a narrow window
    python tools/demo.py new        Daylo New (branch daylo-new) on the same kind of sample data, to compare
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
from nutrition_data import Nutrition  # noqa: E402
import updater  # noqa: E402

new_design = "new" in sys.argv[1:]
mobile = "mobile" in sys.argv[1:] or new_design
open_calendar = "calendar" in sys.argv[1:]
periods = "periods" in sys.argv[1:]
payday = "payday" in sys.argv[1:]
data = os.path.join(tempfile.gettempdir(), "budget-demo4-" + ("new" if new_design else "mobile" if mobile else "pc")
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

# sample food data, so the Food section has something to show (it starts switched off in a real install)
_food = Nutrition(data)
if not _food.data["log"] and not _food.data["targets"]["kcal"]:
    _food.set_enabled(True)
    _food.set_settings({"kcal": 2200, "protein": 140, "carbs": 220, "fat": 70, "water": 2000}, False)
    _basic = {f["key"]: f for f in _food.basic_foods("en")}
    _yesterday = (date.today() - timedelta(days=1)).isoformat()
    for _day, _meal, _key, _grams in (
        (_yesterday, "breakfast", "b:oats", 60), (_yesterday, "breakfast", "b:milk", 250),
        (_yesterday, "lunch", "b:chicken", 180), (_yesterday, "lunch", "b:rice", 220),
        (_yesterday, "dinner", "b:salmon", 150), (_yesterday, "dinner", "b:potato", 270),
        (date.today().isoformat(), "breakfast", "b:egg", 110), (date.today().isoformat(), "breakfast", "b:bread_rye", 70),
        (date.today().isoformat(), "lunch", "b:soup", 350),
    ):
        _food.log_food(_day, _meal, _basic[_key], _grams)
    for _key in ("b:coffee", "b:whey", "b:banana"):
        _food.toggle_pin(_key)
    _food.add_water(date.today().isoformat(), 750)
    _food.save_food({"name": "Protein bar", "kcal": 360, "protein": 33, "carbs": 34, "fat": 11, "portions": [["bar", 60]]})
    _food.save_recipe("Chicken rice pot", [
        {"name": _basic[_k]["name"], "grams": _g, **{m: _basic[_k][m] for m in ("kcal", "protein", "carbs", "fat")}}
        for _k, _g in (("b:chicken", 600), ("b:rice_dry", 300), ("b:pepper", 300), ("b:oil", 20))
    ], 1900)
    for _ago, _kg in ((24, 84.6), (21, 84.1), (18, 84.3), (14, 83.4), (11, 83.6), (8, 82.9), (4, 82.7), (1, 82.2)):
        _food.set_weight((date.today() - timedelta(days=_ago)).isoformat(), _kg)

_food.set_enabled(True)  # a demo always shows the section, even if it was switched off last time

if not _food.data["height_cm"]:
    _food.set_height(180)  # so the BMI card has something to show

if not _food.data["body"]["sex"]:
    _food.set_body(sex="male", birth_year=date.today().year - 32, waist=88, neck=39)

# a goal and a saved meal, for the plan card and the quick chips
if not _food.data["goal"]["weight"]:
    _food.set_body(activity="light")
    _food.set_goal(weight=78)
if not _food.data["meals"] and any(e["meal"] == "breakfast" for e in _food.entries((date.today() - timedelta(days=1)).isoformat())):
    _food.save_meal("Usual breakfast", (date.today() - timedelta(days=1)).isoformat(), "breakfast")
# a cooked batch split over the next days, with the first portion waiting today
if not _food.data["prepped"] and _food.data["recipes"]:
    _dish = _food.recipe_foods()[0]
    _food.plan_batch(_dish, _food.data["recipes"][0]["cooked_g"] or 1000, 4, "dinner", date.today().isoformat())

# a few weeks of history for the statistics, added beside whatever was already typed into the demo
if len(_food.data["log"]) < 5:
    _basic = {f["key"]: f for f in _food.basic_foods("en")}
    _menus = (
        (("breakfast", "b:oats", 70), ("breakfast", "b:milk", 250), ("lunch", "b:chicken", 200), ("lunch", "b:rice", 250),
         ("dinner", "b:salmon", 160), ("dinner", "b:potato", 300), ("snack", "b:banana", 120)),
        (("breakfast", "b:egg", 165), ("breakfast", "b:bread_rye", 100), ("lunch", "b:soup", 450), ("lunch", "b:bread_rye", 60),
         ("dinner", "b:chicken", 220), ("dinner", "b:rice", 200), ("snack", "b:whey", 40)),
        (("breakfast", "b:oats", 80), ("breakfast", "b:banana", 120), ("lunch", "b:salmon", 180), ("lunch", "b:potato", 350),
         ("dinner", "b:soup", 400), ("snack", "b:bread_rye", 70)),
    )
    for _ago in range(2, 24):
        _day = (date.today() - timedelta(days=_ago)).isoformat()
        if _ago in (9, 17) or _food.entries(_day):
            continue  # a couple of days stay unlogged
        for _meal, _key, _grams in _menus[_ago % len(_menus)]:
            _food.log_food(_day, _meal, _basic[_key], round(_grams * (1.2 + 0.1 * (_ago % 3))))
        _food.add_water(_day, 1500 + 250 * (_ago % 4))

# wellbeing ratings: a good few months, then a low week of hunger, so the suggestion shows
if not _food.data["target_kg"] and _food.data["targets"]["kcal"] and _food.latest_weight():
    _food.data["target_kg"] = _food.latest_weight() + 10  # so the "your weight has changed" card shows
    _food.save()

if not _food.data["workouts"]:  # months of activity for the Body tab's chart
    for _ago in range(1, 300):
        _day = (date.today() - timedelta(days=_ago)).isoformat()
        for _kind, _every in (("gym", 3), ("walk", 4), ("run", 7)):
            if (_ago + _ago // 25) % _every == 1:
                _food.toggle_workout(_day, _kind)

if not _food.data["mood"]:
    for _ago in range(300, -1, -1):
        _day = (date.today() - timedelta(days=_ago)).isoformat()
        _low = _ago < 7
        _food.set_mood(_day, (1, 2, 2, 3, 2)[_ago % 5] if _low else (4, 3, 4, 5, 3, 4, 2)[(_ago + _ago // 30) % 7])
        if _low:
            _food.toggle_mood_tag(_day, "hungry")

# a grocery shop to link a recipe's cost into, and a task with subtasks
_m = bdm.BudgetDataManager(base_dir=data)
if not any(e.get("description") == "Weekly grocery shop" for e in _m.entries):
    _m.add_entry({"description": "Weekly grocery shop", "price": 46.3, "category": "Food", "necessity": "Essential", "date": ago(0)})
# enough small purchases that the linking popup has more than it shows at once
if not any(e.get("description") == "Bakery" for e in _m.entries):
    for _what, _price, _day in (("Bakery", 3.4, 0), ("Coffee beans", 8.9, 1), ("Dish soap", 2.6, 2),
                                ("Vegetables", 6.2, 3), ("Batteries", 4.5, 5), ("Stamps", 1.9, 6)):
        _m.add_entry({"description": _what, "price": _price, "category": "Shopping", "necessity": "Essential", "date": ago(_day)})
if not any(x.get("subtasks") for x in _m.todo_tasks):
    _m.add_todo({"title": "Prepare for the weekend", "subtasks": [
        {"title": "Charge the camera", "done": True}, {"title": "Pack bags"}, {"title": "Water the plants"}]})
del _m

bdm.date = date  # back to the real date before the app starts

if new_design:
    sys.path.insert(0, os.path.join(REPO, "daylo_new"))
    import dn_main
    dn_main.isolate(data)

    class ui:  # noqa: N801 - stands in for the app module below
        @staticmethod
        def main(page):
            import dn_app
            dn_app.run(page, data)
elif mobile:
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
