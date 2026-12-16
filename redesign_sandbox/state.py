"""Invented sample data for the sandbox. Everything is in memory only."""
from datetime import date, timedelta

RATES = {"EUR": 1.0, "USD": 0.92, "GBP": 1.17}
CATS = ["Food", "Transport", "Health", "Fun", "Shopping", "Bills", "Other"]


def d(offset: int) -> date:
    return date.today() + timedelta(days=offset)


def ex(name, amount, cat, need, day, comment="", project=None, orig=None):
    return dict(name=name, amount=amount, cat=cat, need=need, day=day, comment=comment, project=project, orig=orig)


def tk(title, day=0, note="", done=False, bill=False, time="", cat="Personal", prio=0, repeat="", subs=None, start=None):
    """day is the due (end) date as days from today; start is optional and never later than day."""
    return dict(title=title, note=note, day=day, start=start, done=done, bill=bill, time=time, cat=cat, prio=prio, repeat=repeat, subs=subs or [])


def make() -> dict:
    return dict(
        tab=0, page=None, money_tab="Spending", tasks_tab="List", food_tab="Today", filter="All", task_filter="Open",
        task_cat="All", query="", project_filter=None, viewing=0, unlocked=False,
        cal_month=date.today().replace(day=1), cal_day=date.today(),
        dark=False, accent="Forest", user="Alex", food_on=True, reminders_on=True, checkin_time="20:00", onboarded=True,
        income=2200.0, extra=[("Freelance", 150.0)], savings_plan=150.0, payday=1, period_days=31,
        kcal_goal=2100, protein_goal=120, profile=dict(sex="Female", age=34, height=168, activity="Light", goal="Lose slowly"),
        projects=[dict(name="Hallway makeover", color="#B4541A"), dict(name="Holiday", color="#3C6E9E")],
        expenses=[
            ex("Groceries", 34.20, "Food", True, 0), ex("Coffee", 3.20, "Food", False, 0), ex("Bus ticket", 2.10, "Transport", True, 0),
            ex("Lunch", 8.90, "Food", False, -1), ex("Pharmacy", 14.60, "Health", True, -1, "Vitamin D"),
            ex("Cinema", 14.50, "Fun", False, -2), ex("Groceries", 52.30, "Food", True, -3),
            ex("Paint, 2 buckets", 46.00, "Shopping", True, -3, "Hallway", 0), ex("Phone case", 19.90, "Shopping", False, -4),
            ex("Fuel", 48.00, "Transport", True, -6), ex("Brushes and tape", 17.40, "Shopping", True, -6, "", 0),
            ex("Groceries", 61.40, "Food", True, -7), ex("Dinner out", 36.00, "Food", False, -9),
            ex("Swimsuit", 29.00, "Shopping", False, -10, "", 1)],
        spent_before=380.0,
        past={-1: dict(label="Nov 1 to Nov 30", income=2350.0, expenses=[
            ex("Groceries", 74.10, "Food", True, -40), ex("Rent share", 216.00, "Bills", True, -41), ex("Fuel", 51.00, "Transport", True, -38),
            ex("Dinner out", 44.50, "Food", False, -36), ex("Winter boots", 89.00, "Shopping", False, -33), ex("Pharmacy", 22.30, "Health", True, -30)]),
              -2: dict(label="Oct 1 to Oct 31", income=2200.0, expenses=[
                  ex("Groceries", 81.00, "Food", True, -70), ex("Concert", 55.00, "Fun", False, -66), ex("Fuel", 47.00, "Transport", True, -62)])},
        trend=[1402.0, 1328.0, 1254.0, 1366.0, 1301.0],
        bills=[dict(name="Internet", amount=29.99, due=0, paid=False, every="Monthly", group="Home"),
               dict(name="Electricity", amount=65.00, due=3, paid=False, every="Monthly", group="Home"),
               dict(name="Rent", amount=216.00, due=13, paid=False, every="Monthly", group="Home"),
               dict(name="Gym", amount=24.00, due=9, paid=False, every="Monthly", group="Health"),
               dict(name="Streaming", amount=12.99, due=-12, paid=True, every="Monthly", group="Fun"),
               dict(name="Transport pass", amount=45.00, due=-14, paid=True, every="Monthly", group="Transport")],
        wishes=[dict(name="Mechanical keyboard", price=89.0, ready_in=37), dict(name="Winter jacket", price=120.0, ready_in=0),
                dict(name="Cinema night", price=14.5, ready_in=11)],
        saved_by_waiting=184.50, skipped=7, mindful_limit=30.0,
        goals=[dict(name="Emergency fund", saved=1450.0, target=2500.0), dict(name="Holiday", saved=320.0, target=900.0)],
        savings_log=[("Deposit", 150.0, -14), ("Withdrawal · car repair", -80.0, -27)],
        tasks=[tk("Pay internet bill", 0, "€29.99", bill=True, cat="Bills"),
               tk("Call the dentist", 0, "", time="18:00", cat="Health", prio=1),
               tk("Buy paint for the hallway", 0, "", done=True, cat="Home", start=-3),
               tk("Renew library card", 2, start=-1), tk("Book car service", 5, "Garage opens 8:00", cat="Home",
                                                subs=[["Check mileage", False], ["Find the booklet", True]]),
               tk("Plan weekend trip", 6, "", cat="Personal", start=2, subs=[["Pick a place", False], ["Book a room", False], ["Pack", False]]),
               tk("Water the plants", -1, "", repeat="Weekly", cat="Home"),
               tk("Buy olive oil", 1, "", cat="Shopping"), tk("Buy oats", 1, "", cat="Shopping")],
        meals=[dict(meal="Breakfast", name="Oatmeal with berries", kcal=340, protein=12),
               dict(meal="Lunch", name="Chicken salad", kcal=520, protein=42), dict(meal="Lunch", name="Apple", kcal=95, protein=0),
               dict(meal="Snack", name="Greek yoghurt", kcal=150, protein=15),
               dict(meal="Dinner", name="Pasta with tomato sauce", kcal=315, protein=17)],
        foods=[dict(name="Oatmeal with berries", kcal=340, protein=12, fav=True), dict(name="Chicken salad", kcal=520, protein=42, fav=True),
               dict(name="Greek yoghurt", kcal=150, protein=15, fav=False), dict(name="Banana", kcal=105, protein=1, fav=False),
               dict(name="Scrambled eggs (2)", kcal=190, protein=13, fav=False), dict(name="Rye bread slice", kcal=80, protein=3, fav=False),
               dict(name="Pasta with tomato sauce", kcal=315, protein=17, fav=False), dict(name="Almonds, 30 g", kcal=175, protein=6, fav=False)],
        recipes=[dict(name="Chicken pasta", portions=4, prepped=0, ingredients=[("Chicken breast, 500 g", 550, 110), ("Pasta, 300 g", 1050, 36), ("Tomato sauce jar", 220, 8), ("Olive oil", 120, 0)]),
                 dict(name="Lentil soup", portions=5, prepped=2, ingredients=[("Red lentils, 300 g", 1050, 75), ("Carrots, 3", 75, 2), ("Onion", 45, 1), ("Stock cube", 20, 1)])],
        mood=None, water=5, weight_goal=70.0,
        weights=[(-42, 81.4), (-35, 81.0), (-28, 80.6), (-21, 80.5), (-14, 80.1), (-7, 79.8), (-1, 79.6)],
        presets=[("Coffee", 3.20), ("Lunch", 8.90), ("Groceries", 0.0)],
        notifications=[dict(kind="bill", title="Internet bill is due today", sub="€29.99", seen=False),
                       dict(kind="task", title="Call the dentist", sub="Reminder at 18:00", seen=False),
                       dict(kind="checkin", title="How did today go?", sub="Evening check-in", seen=False),
                       dict(kind="info", title="Period summary is ready", sub="Last period: €72 under budget", seen=True)],
        users=[dict(name="Alex", color="#3C6E9E"), dict(name="Sam", color="#B4541A")], synced=True, email="",
        language="English", currency="EUR", last_check="never")


# ---------------------------------------------------------------- money maths
def exps(s):
    """The entries of the period being looked at."""
    return s["expenses"] if s["viewing"] == 0 else s["past"][s["viewing"]]["expenses"]


def locked(s) -> bool:
    return s["viewing"] != 0 and not s["unlocked"]


def fixed_bills(s):
    return sum(b["amount"] for b in s["bills"])


def income(s):
    return s["income"] + sum(v for _, v in s["extra"])


def budget(s):
    return income(s) - fixed_bills(s) - s["savings_plan"]


def daily(s):
    return budget(s) / s["period_days"]


def spent_today(s):
    return sum(e["amount"] for e in s["expenses"] if e["day"] == 0)


def spent_period(s):
    return s["spent_before"] + sum(e["amount"] for e in s["expenses"])


def left_today(s):
    return daily(s) - spent_today(s)


def wants_total(s):
    return sum(e["amount"] for e in s["expenses"] if not e["need"])


def kcal(s):
    return sum(m["kcal"] for m in s["meals"])


def protein(s):
    return sum(m["protein"] for m in s["meals"])


def unseen(s):
    return sum(1 for n in s["notifications"] if not n["seen"])


def notify(s, kind, title, sub=""):
    s["notifications"].insert(0, dict(kind=kind, title=title, sub=sub, seen=False))


# ---------------------------------------------------------------- body maths
def bmi(s):
    h = s["profile"]["height"] / 100
    return s["weights"][-1][1] / (h * h)


def suggested_kcal(s):
    p = s["profile"]
    w = s["weights"][-1][1]
    bmr = 10 * w + 6.25 * p["height"] - 5 * p["age"] + (5 if p["sex"] == "Male" else -161)
    mult = dict(Low=1.2, Light=1.375, Active=1.55, Athletic=1.725)[p["activity"]]
    adj = dict(**{"Lose slowly": -300, "Lose faster": -550, "Maintain": 0, "Gain slowly": 250})[p["goal"]]
    return round(bmr * mult + adj, -1)
