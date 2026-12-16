"""The phone screens of the "calm ledger" concept. Each function returns (file name, title, html)."""
from kit import *  # noqa: F401,F403


def money_header():
    return header("Money", right=period_button())


TABS = ["Spending", "Bills", "Wishlist", "Savings", "Stats"]


def money_tab(active, inner, gap=12):
    return money_header() + pills(TABS, active) + scroll(inner, gap=gap) + nav("money")


# ---- Money ---------------------------------------------------------------------------------------
def bills():
    summary = card(
        f'<div style="display: flex; justify-content: space-between; align-items: baseline"><div style="font-size: 13px; color: {MUTED}">Still to pay this period</div>'
        f'<div style="font-size: 12px; font-weight: 600; color: {ORANGE}">2 due soon</div></div>'
        f'<div style="{NUM}; font-size: 40px; font-weight: 700; letter-spacing: -1.2px; line-height: 1">€310.99</div>'
        + bar(38, BLUE, 8) +
        f'<div style="display: flex; justify-content: space-between; font-size: 12.5px; color: {MUTED}"><span>€190.00 paid</span><span>of €500.99</span></div>')
    due = list_card([
        item("wifi", "blue", "Internet", "Due today · every month", "€29.99", "Mark paid", ORANGE),
        item("bulb", "amber", "Electricity", "Due Dec 18", "€65.00", "in 3 days"),
        item("home", "green", "Rent", "Due Dec 28", "€216.00", "in 13 days"),
    ])
    paid = list_card([
        item("film", "grey", "Streaming", "Paid Dec 3", "€12.99", "paid"),
        item("bus", "grey", "Transport pass", "Paid Dec 1", "€45.00", "paid"),
    ])
    inner = summary + day_label("Coming up", "3 bills") + due + day_label("Paid", "2 bills") + paid
    return "money-bills", "Money · Bills", page("Money · Bills", money_tab("Bills", inner))


def wishlist():
    hero_card = card(
        f'<div style="display: flex; justify-content: space-between; align-items: baseline"><div style="font-size: 13px; color: {MUTED}">Kept in your pocket by waiting</div>'
        f'<div style="font-size: 12px; font-weight: 600; color: {GREEN}">7 skipped</div></div>'
        f'<div style="{NUM}; font-size: 40px; font-weight: 700; letter-spacing: -1.2px; line-height: 1; color: {GREEN}">€184.50</div>'
        f'<div style="font-size: 12.5px; color: {MUTED}">Things you wanted, waited on, and decided against.</div>')

    def wish(icon, title, price, wait, ready):
        status = (f'<div style="font-size: 12px; font-weight: 700; color: {GREEN}; background: {SOFT}; padding: 4px 10px; border-radius: 999px; align-self: flex-start">Ready to decide</div>'
                  if ready else f'<div style="font-size: 12px; font-weight: 600; color: {ORANGE}; background: #F6E4D8; padding: 4px 10px; border-radius: 999px; align-self: flex-start">{wait}</div>')
        return (f'<div style="display: flex; align-items: center; gap: 12px; min-height: 60px">{tile(icon, "amber" if not ready else "green")}'
                f'<div style="flex: 1; display: flex; flex-direction: column; gap: 4px"><div style="font-size: 15px; font-weight: 600">{title}</div>{status}</div>'
                f'<div style="{NUM}; font-size: 15.5px; font-weight: 600">{price}</div></div>')
    wishes = list_card([
        wish("game", "Mechanical keyboard", "€89.00", "37h left", False),
        wish("bag", "Winter jacket", "€120.00", "", True),
        wish("film", "Cinema night", "€14.50", "11h left", False),
    ])
    pause = (f'<button style="height: 54px; border-radius: 16px; border: 1.5px dashed {GREEN}; background: {SOFT}; color: {DARK}; font-size: 15px; '
             f'font-weight: 700; display: flex; align-items: center; justify-content: center; gap: 8px">{svg("shield", 18)}I want something — pause first</button>')
    inner = hero_card + pause + day_label("Waiting", "3 items") + wishes
    return "money-wishlist", "Money · Wishlist", page("Money · Wishlist", money_tab("Wishlist", inner))


def savings():
    hero_card = hero("Savings vault", "€1,450.00", status="+€150 this period", bar=58, left="Goal: €2,500 emergency fund", right="58%", big_size=40)
    goals = card(
        title_row("Goals", "Add goal") +
        f'<div style="display: flex; flex-direction: column; gap: 6px"><div style="display: flex; justify-content: space-between; font-size: 14px; font-weight: 600"><span>Emergency fund</span><span style="{NUM}">€1,450 / €2,500</span></div>{bar(58)}</div>'
        f'<div style="display: flex; flex-direction: column; gap: 6px"><div style="display: flex; justify-content: space-between; font-size: 14px; font-weight: 600"><span>Holiday</span><span style="{NUM}">€320 / €900</span></div>{bar(36, BLUE)}</div>')
    proj = card(
        title_row("At this pace") +
        f'<svg viewBox="0 0 320 90" width="100%" height="60" preserveAspectRatio="none" aria-hidden="true"><path d="M0 78 C60 70 100 60 160 46 S260 18 320 8" fill="none" stroke="{GREEN}" stroke-width="3" stroke-linecap="round"></path>'
        f'<path d="M0 78 C60 70 100 60 160 46 S260 18 320 8 L320 90 L0 90Z" fill="{SOFT}" opacity="0.6"></path><circle cx="160" cy="46" r="5" fill="{GREEN}"></circle></svg>'
        f'<div style="font-size: 13px; color: {MUTED}"><b style="color: {INK}">€2,500</b> reached around <b style="color: {INK}">May 2027</b></div>')
    hist = list_card([
        item("piggy", "green", "Deposit", "Dec 1", "+€150.00"),
        item("piggy", "orange", "Withdrawal · car repair", "Nov 18", "−€80.00"),
    ])
    inner = hero_card + goals + proj + day_label("History") + hist
    return "money-savings", "Money · Savings", page("Money · Savings", money_tab("Savings", inner, gap=8))


def stats():
    donut = (f'<div style="width: 132px; height: 132px; border-radius: 66px; flex: none; background: conic-gradient({GREEN} 0 52%, {AMBER} 52% 74%, {BLUE} 74% 88%, #B8B4AA 88% 100%); '
             f'display: flex; align-items: center; justify-content: center"><div style="width: 88px; height: 88px; border-radius: 44px; background: #FFFFFF; '
             f'display: flex; flex-direction: column; align-items: center; justify-content: center"><div style="{NUM}; font-size: 19px; font-weight: 700">€812</div>'
             f'<div style="font-size: 11px; color: {MUTED}">spent</div></div></div>')

    def leg(colour, name, val):
        return (f'<div style="display: flex; align-items: center; gap: 8px; font-size: 13.5px"><span style="width: 10px; height: 10px; border-radius: 5px; background: {colour}"></span>'
                f'<span style="flex: 1">{name}</span><span style="{NUM}; font-weight: 600">{val}</span></div>')
    by_cat = card(title_row("Where it went") + f'<div style="display: flex; gap: 16px; align-items: center">{donut}<div style="flex: 1; display: flex; flex-direction: column; gap: 9px">'
                  + leg(GREEN, "Food", "€422") + leg(AMBER, "Fun", "€179") + leg(BLUE, "Bills", "€114") + leg("#B8B4AA", "Other", "€97") + "</div></div>")
    days = [("M", 40), ("T", 62), ("W", 28), ("T", 74), ("F", 50), ("S", 90), ("S", 33)]
    cols = "".join(f'<div style="flex: 1; display: flex; flex-direction: column; align-items: center; gap: 6px; justify-content: flex-end"><div style="width: 100%; max-width: 26px; height: {h}px; border-radius: 8px; background: {GREEN if d != "S" or h < 80 else ORANGE}"></div>'
                   f'<div style="font-size: 11.5px; color: {MUTED}">{d}</div></div>' for d, h in days)
    week = card(title_row("This week", "Day by day") + f'<div style="display: flex; gap: 8px; align-items: flex-end; height: 120px">{cols}</div>')
    split = card(title_row("Need vs Want") +
                 f'<div style="display: flex; height: 12px; border-radius: 6px; overflow: hidden; gap: 2px"><div style="flex: 63; background: {GREEN}"></div><div style="flex: 37; background: {AMBER}"></div></div>'
                 f'<div style="display: flex; justify-content: space-between; font-size: 13px"><span><b>Need</b> €532 · 63%</span><span><b>Want</b> €185 · 37%</span></div>')
    inner = by_cat + week + split
    return "money-stats", "Money · Stats", page("Money · Stats", money_tab("Stats", inner, gap=10))


# ---- Sheets opened from Money --------------------------------------------------------------------
def entry_detail():
    rows = "".join(
        f'<div style="display: flex; justify-content: space-between; min-height: 40px; align-items: center; font-size: 14.5px"><span style="color: {MUTED}">{a}</span><span style="font-weight: 600">{b}</span></div>'
        for a, b in [("Category", "Fun"), ("Date", "Dec 14"), ("Type", "Want"), ("Project", "Winter"), ("Comment", "Sale price")])
    inner = (f'<div style="display: flex; align-items: center; gap: 14px">{tile("game", "orange", 52)}<div style="flex: 1"><div style="font-size: 18px; font-weight: 700">Steam game</div>'
             f'<div style="font-size: 13px; color: {MUTED}">Mon, Dec 14</div></div><div style="{NUM}; font-size: 26px; font-weight: 700">−€35.00</div></div>'
             + card(rows, pad="6px 16px", gap=0)
             + f'<div style="display: grid; grid-template-columns: 1fr 1fr; gap: 10px">{outline_btn("Edit")}{outline_btn("Delete", ORANGE)}</div>'
             + text_buttons("Link to a task", "Make a preset"))
    return "entry-detail", "Entry detail", sheet_page("Entry detail", inner)


def period_sheet():
    def period(label, rem, note, on=False):
        style = f"border: 1.5px solid {GREEN}; background: {SOFT}" if on else f"border: 1px solid {TRACK}; background: #FFFFFF"
        return (f'<div style="{style}; border-radius: 18px; padding: 14px 16px; display: flex; align-items: center; justify-content: space-between">'
                f'<div><div style="font-size: 15px; font-weight: 700">{label}</div><div style="font-size: 12.5px; color: {MUTED}">{note}</div></div>'
                f'<div style="{NUM}; font-size: 17px; font-weight: 600">{rem}</div></div>')
    inner = (period("Dec 1 – Dec 31", "€1,123.40", "Current · 16 days left", True) + period("Nov 1 – Nov 30", "€212.10", "Saved · locked")
             + period("Oct 1 – Oct 31", "€98.00", "Saved · locked") + text_buttons("Unlock editing for an old period"))
    return "period-sheet", "Period list", sheet_page("Period list", inner, "Periods")


def project_sheet():
    rows = list_card([item("game", "orange", "Steam game", "Dec 14 · Want", "−€35.00"), item("bag", "orange", "Winter jacket", "Dec 9 · Need", "−€120.00"),
                      item("cart", "green", "Gloves", "Dec 9 · Need", "−€18.50")])
    inner = (card(f'<div style="display: flex; justify-content: space-between; align-items: baseline"><div style="font-size: 13px; color: {MUTED}">Spent on this project</div>'
                  f'<div style="font-size: 12px; font-weight: 600; color: {GREEN}">Open</div></div><div style="{NUM}; font-size: 36px; font-weight: 700; letter-spacing: -1px">€173.50</div>'
                  + bar(70, GREEN, 8) + f'<div style="font-size: 12.5px; color: {MUTED}">of a €250 plan · across 2 periods</div>')
             + rows + f'<div style="display: grid; grid-template-columns: 1fr 1fr; gap: 10px">{outline_btn("Make default")}{outline_btn("Close project")}</div>')
    return "projects", "Project", sheet_page("Project", inner, "Winter")


def mindful():
    inner = (f'<div style="display: flex; justify-content: center; padding-top: 6px">{tile("shield", "green", 56)}</div>'
             f'<div style="text-align: center; display: flex; flex-direction: column; gap: 6px"><div style="{NUM}; font-size: 22px; font-weight: 700">Pause before buying a want</div>'
             f'<div style="font-size: 14px; color: {MUTED}; line-height: 1.4">Mechanical keyboard · <b style="color: {INK}">€89.00</b><br>That is 1.5 days of your daily spendable.</div></div>'
             + card(switch_row("Put it on the wishlist for 48 h", "You get a reminder when the wait is over.", True), pad="4px 16px", gap=0)
             + primary("Wait 48 hours") + outline_btn("Buy it anyway", ORANGE) + text_buttons("Skip it for good"))
    return "mindful-pause", "Mindful pause", sheet_page("Mindful pause", inner)


def add_task():
    inner = (segmented(["Expense", "Task", "Food"], "Task")
             + field("Task", "Pay car insurance")
             + chips(chip("Due Dec 20", True, icon="cal"), chip("Remind 09:00", True, icon="bell"), chip("€ 84.00", True, icon="card"), chip("Folder: Home", icon="folder"),
                     chip("+ Repeat", dashed=True), chip("+ Note", dashed=True))
             + card(title_row("Steps") + f'<div style="display: flex; align-items: center; gap: 12px; min-height: 40px">{check()}<span style="font-size: 14.5px">Find the policy number</span></div>'
                    + f'<div style="display: flex; align-items: center; gap: 12px; min-height: 40px">{check()}<span style="font-size: 14.5px; color: #9C988E">Add a step</span></div>', pad="14px 16px", gap=2)
             + primary("Add task") + text_buttons("Pay it now"))
    return "add-task", "Add task", sheet_page("Add task", inner)


def add_food():
    inner = (segmented(["Expense", "Task", "Food"], "Food")
             + f'<div style="display: flex; gap: 6px; overflow: hidden">{small_chip("Oatmeal", True)}{small_chip("Egg ×2")}{small_chip("Chicken 150 g")}{small_chip("Yogurt")}</div>'
             + card(f'<div style="font-size: 12.5px; font-weight: 600; color: {MUTED}">Calories</div><div style="display: flex; align-items: baseline; gap: 10px"><div style="{NUM}; font-size: 46px; font-weight: 700; letter-spacing: -1.4px">420</div>'
                    f'<div style="font-size: 14px; color: {MUTED}">kcal</div></div>' + segmented(["Total", "Per 100 g"], "Total", 12)
                    + f'<div style="font-size: 12px; color: {MUTED}">1,680 kcal left today after this</div>', pad="16px 18px", gap=8)
             + field("What did you eat?", "Oatmeal with berries")
             + chips(chip("Breakfast", True, icon="coffee"), chip("Lunch"), chip("Dinner"), chip("Snack"), chip("+ Protein, carbs, fat", dashed=True), chip("+ Price", dashed=True))
             + primary("Add 420 kcal") + text_buttons("Pin this food", "Skip the whole day"))
    return "add-food", "Add food", sheet_page("Add food", inner)


def add_bill():
    inner = (f'<div style="{NUM}; font-size: 20px; font-weight: 700">New bill</div>'
             + card(f'<div style="font-size: 12.5px; font-weight: 600; color: {MUTED}">Amount per payment</div><div style="display: flex; align-items: baseline; gap: 10px"><div style="{NUM}; font-size: 44px; font-weight: 700; letter-spacing: -1.4px">65.00</div>'
                    f'<div style="background: {TRACK}; border-radius: 10px; padding: 6px 10px; font-size: 13px; font-weight: 700">EUR</div></div>', pad="16px 18px", gap=6)
             + field("Name", "Electricity")
             + chips(chip("Every month", True, icon="repeat"), chip("Day 18", True, icon="cal"), chip("Group: Home", icon="folder"), chip("Starts Dec 1"), chip("+ Ends", dashed=True))
             + card(switch_row("Count it in this period", "Adds the bill to the period's plan.", True), pad="4px 16px", gap=0)
             + primary("Save bill") + text_buttons("Cancel"))
    return "add-bill", "Add bill", sheet_page("Add bill", inner)


# ---- Tasks ---------------------------------------------------------------------------------------
def tasks_header(active):
    right = bell(3) + avatar()
    return header("Tasks", right=right) + pills(["List", "Calendar", "Folders"], active)


def tasks_list():
    def task(title, sub, done=False, warn=False, amount=""):
        colour = ORANGE if warn else MUTED
        weight = 600 if warn else 400
        amt = f'<div style="{NUM}; font-size: 14px; font-weight: 600">{amount}</div>' if amount else ""
        t = (f'<div style="font-size: 14.5px; font-weight: 500; color: #8A867C; text-decoration: line-through">{title}</div>' if done
             else f'<div style="font-size: 14.5px; font-weight: 500">{title}</div>')
        s = "" if done else f'<div style="font-size: 12px; color: {colour}; font-weight: {weight}">{sub}</div>'
        return (f'<div style="display: flex; align-items: center; gap: 12px; min-height: 54px">{check(done)}<div style="flex: 1; display: flex; flex-direction: column; gap: 2px">{t}{s}</div>{amt}</div>')
    overdue = card(task("Pay internet bill", "Overdue · was due Dec 14", warn=True, amount="€29.99") + task("Renew passport", "Overdue · 3 days", warn=True), pad="8px 16px", gap=0)
    today = card(task("Call the dentist", "Today · reminder 18:00 · Health") + task("Pay car insurance", "Dec 20 · €84.00", amount="€84.00")
                 + task("Buy paint for the hallway", "", done=True), pad="8px 16px", gap=0)
    inner = day_label("Overdue", "2") + overdue + day_label("Today and next", "3") + today
    body = tasks_header("List") + scroll(inner, gap=10, top=14) + nav("tasks")
    return "tasks-list", "Tasks · List", page("Tasks · List", body)


def tasks_calendar():
    head = "".join(f'<div style="text-align: center; font-size: 11.5px; font-weight: 600; color: {MUTED}">{d}</div>' for d in "MTWTFSS")
    marks = {3: 1, 8: 2, 9: 1, 14: 1, 15: 2, 18: 1, 20: 1, 22: 1, 28: 1}
    cells = []
    for i in range(1, 32):
        sel = i == 15
        bg = f"background: {GREEN}; color: #FFFFFF" if sel else f"color: {INK}"
        dots = "".join(f'<span style="width: 5px; height: 5px; border-radius: 3px; background: {"#FFFFFF" if sel else ORANGE if i in (14,) else GREEN}"></span>' for _ in range(marks.get(i, 0)))
        cells.append(f'<div style="height: 44px; border-radius: 14px; {bg}; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 3px; '
                     f'font-size: 14px; font-weight: {700 if sel else 500}"><span>{i}</span><span style="display: flex; gap: 2px; height: 5px">{dots}</span></div>')
    pad = '<div></div>' * 1
    grid = f'<div style="display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 2px">{head}{pad}{"".join(cells)}</div>'
    month = card(f'<div style="display: flex; align-items: center; justify-content: space-between"><button style="border: none; background: transparent">{svg("left", 20)}</button>'
                 f'<div style="{NUM}; font-size: 18px; font-weight: 700">December 2026</div><button style="border: none; background: transparent">{svg("right", 20)}</button></div>' + grid, pad="14px", gap=8)
    day = card(title_row("Tue, Dec 15", "+ Add") + f'<div style="display: flex; align-items: center; gap: 12px; min-height: 48px">{check()}<div style="flex: 1"><div style="font-size: 14.5px; font-weight: 500">Call the dentist</div>'
               f'<div style="font-size: 12px; color: {MUTED}">Reminder 18:00</div></div></div>'
               f'<div style="display: flex; align-items: center; gap: 12px; min-height: 48px">{check()}<div style="flex: 1"><div style="font-size: 14.5px; font-weight: 500">Spring clean</div>'
               f'<div style="font-size: 12px; color: {MUTED}">Dec 14 – Dec 16 · day 2 of 3</div></div></div>', pad="14px 16px", gap=2)
    body = tasks_header("Calendar") + scroll(month + day, gap=10, top=12) + nav("tasks")
    return "tasks-calendar", "Tasks · Calendar", page("Tasks · Calendar", body)


# ---- Food ----------------------------------------------------------------------------------------
FOOD_TABS = ["Today", "Foods", "Eating", "Body"]


def food_body(active, inner, gap=12):
    return header("Food", right=bell(1) + avatar()) + pills(FOOD_TABS, active) + scroll(inner, gap=gap, top=14) + nav("food")


def food_today():
    gauge = card(
        f'<div style="display: flex; align-items: center; gap: 18px">{ring(68, "680", "kcal left")}<div style="flex: 1; display: flex; flex-direction: column; gap: 12px">'
        f'<div><div style="font-size: 12px; color: {MUTED}">Eaten</div><div style="{NUM}; font-size: 22px; font-weight: 700">1,420 <span style="font-size: 13px; color: {MUTED}; font-weight: 500">/ 2,100</span></div></div>'
        f'<div><div style="display: flex; justify-content: space-between; font-size: 12px; color: {MUTED}"><span>Protein</span><span>86 / 120 g</span></div>{bar(72, BLUE)}</div>'
        f'<div><div style="display: flex; justify-content: space-between; font-size: 12px; color: {MUTED}"><span>Carbs</span><span>150 / 240 g</span></div>{bar(62, AMBER)}</div>'
        f'<div><div style="display: flex; justify-content: space-between; font-size: 12px; color: {MUTED}"><span>Fat</span><span>48 / 70 g</span></div>{bar(69, "#8C6AB0")}</div></div></div>', pad="16px")
    meals = list_card([
        item("coffee", "amber", "Breakfast", "Oatmeal with berries · Coffee", "420", "kcal"),
        item("fork", "green", "Lunch", "Chicken, rice, salad", "640", "kcal"),
        item("bag", "blue", "Snacks", "Yogurt · Apple", "360", "kcal"),
    ])
    mood = (f'<button style="min-height: 48px; border-radius: 16px; border: 1px dashed #C9C5BB; background: #FAF9F6; color: {INK}; font-size: 14px; font-weight: 600">'
            f'How did you feel today?</button>')
    inner = gauge + day_label("Meals", "3 logged") + meals + mood
    return "food-today", "Food · Today", page("Food · Today", food_body("Today", inner, 10))


def food_foods():
    search = (f'<div style="height: 48px; border-radius: 24px; background: #FFFFFF; display: flex; align-items: center; gap: 10px; padding: 0 16px; color: #9C988E; font-size: 15px">{svg("search", 18)}Search foods</div>')
    sub = f'<div style="display: flex; gap: 8px">{small_chip("Pinned", True)}{small_chip("Meals")}{small_chip("Recent")}{small_chip("All")}</div>'
    foods = list_card([
        item("coffee", "amber", "Oatmeal", "per 100 g · P 12 g · C 60 g · F 7 g", "372", "kcal"),
        item("fork", "green", "Chicken breast", "per 100 g · P 31 g · C 0 g · F 4 g", "165", "kcal"),
        item("heart", "orange", "Egg", "1 piece · P 6 g · C 1 g · F 5 g", "72", "kcal"),
        item("cart", "blue", "Greek yogurt", "per 100 g · P 10 g · C 4 g · F 5 g", "97", "kcal"),
    ])
    inner = search + sub + foods + outline_btn("+ New food or recipe")
    return "food-foods", "Food · Foods", page("Food · Foods", food_body("Foods", inner, 10))


def food_eating():
    days = [("M", 78, True), ("T", 96, True), ("W", 110, False), ("T", 88, True), ("F", 70, True), ("S", 0, None), ("S", 0, None)]
    cols = "".join(f'<div style="flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; gap: 6px"><div style="width: 100%; max-width: 26px; height: {h}px; border-radius: 8px; '
                   f'background: {GREEN if ok else ORANGE if ok is False else TRACK}; {"min-height: 8px" if ok is None else ""}"></div><div style="font-size: 11.5px; color: {MUTED}">{d}</div></div>' for d, h, ok in days)
    chart = card(title_row("This week", "Month") + f'<div style="position: relative; display: flex; gap: 8px; align-items: flex-end; height: 130px"><div style="position: absolute; left: 0; right: 0; bottom: 96px; border-top: 1.5px dashed #B8B4AA"></div>{cols}</div>'
                 f'<div style="font-size: 12px; color: {MUTED}">Dashed line: your 2,100 kcal target.</div>')
    stats_row = stat3([("On target", "4 / 5 days"), ("Average", "1,980"), ("Days logged", "12")])
    advice = card(f'<div style="display: flex; gap: 12px; align-items: flex-start">{tile("heart", "green")}<div><div style="font-size: 15px; font-weight: 700">Steady week</div>'
                  f'<div style="font-size: 13px; color: {MUTED}; line-height: 1.4; margin-top: 2px">You are close to your target and protein is on track. No change suggested.</div></div></div>', pad="14px 16px")
    inner = chart + stats_row + advice
    return "food-eating", "Food · Eating", page("Food · Eating", food_body("Eating", inner, 10))


def food_body_tab():
    line = (f'<svg viewBox="-8 0 336 100" width="100%" height="100" aria-hidden="true"><path d="M0 24 L50 28 L100 34 L150 33 L200 44 L250 52 L320 58" fill="none" stroke="{GREEN}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"></path>'
            + "".join(f'<circle cx="{x}" cy="{y}" r="4" fill="#FFFFFF" stroke="{GREEN}" stroke-width="2"></circle>' for x, y in [(0, 24), (50, 28), (100, 34), (150, 33), (200, 44), (250, 52), (320, 58)]) + '</svg>')
    weight = card(f'<div style="display: flex; justify-content: space-between; align-items: baseline"><div style="font-size: 13px; color: {MUTED}">Weight · 7-day average</div><div style="font-size: 12px; font-weight: 600; color: {GREEN}">−1.4 kg in 5 weeks</div></div>'
                  f'<div style="{NUM}; font-size: 36px; font-weight: 700; letter-spacing: -1px">78.6 <span style="font-size: 16px; color: {MUTED}">kg</span></div>{line}'
                  f'<div style="display: flex; justify-content: space-between; font-size: 12.5px; color: {MUTED}"><span>Goal 75 kg</span><span>About Mar 2027 at this pace</span></div>', pad="16px")
    stats_row = stat3([("BMI", "24.8"), ("Body fat", "~19%"), ("To goal", "3.6 kg")])
    mood = card(title_row("How you felt") + f'<div style="display: flex; gap: 8px">' + "".join(
        f'<div style="flex: 1; height: {h}px; border-radius: 10px; background: {c}; align-self: flex-end"></div>' for h, c in
        [(44, GREEN), (54, GREEN), (30, AMBER), (60, GREEN), (48, GREEN), (24, ORANGE), (56, GREEN)]) + '</div>'
                + f'<div style="display: flex; gap: 8px">{small_chip("Walk", True)}{small_chip("Gym")}{small_chip("Run")}{small_chip("+ Activity")}</div>', pad="16px")
    inner = weight + stats_row + mood
    return "food-body", "Food · Body", page("Food · Body", food_body("Body", inner, 10))


# ---- Bell, settings, users, sync, start ----------------------------------------------------------
def notifications():
    def entry(icon, tone, title, body, actions):
        btns = "".join(f'<button style="height: 36px; padding: 0 14px; border-radius: 18px; border: none; background: {SOFT if i == 0 else "transparent"}; color: {GREEN}; font-size: 13px; font-weight: 700">{a}</button>' for i, a in enumerate(actions))
        return card(f'<div style="display: flex; gap: 12px">{tile(icon, tone)}<div style="flex: 1"><div style="font-size: 15px; font-weight: 700">{title}</div>'
                    f'<div style="font-size: 13px; color: {MUTED}; margin-top: 2px">{body}</div></div></div><div style="display: flex; gap: 4px; margin-left: 52px">{btns}</div>', pad="14px 16px", gap=8, radius=20)
    inner = (entry("tasks", "orange", "Pay internet bill", "Due today · €29.99", ["Done", "Tomorrow", "Open"])
             + entry("heart", "green", "Evening check-in", "How did you feel, and were you active?", ["Answer", "Clear"])
             + entry("clock", "amber", "Mechanical keyboard", "The 48 hour wait is over.", ["Decide", "Clear"]))
    return "notifications", "Notifications", sheet_page("Notifications", inner + text_buttons("Clear all"), "Notifications")


def settings():
    def group(label, rows):
        return section_label(label) + card("".join(rows), pad="2px 14px", gap=0, radius=20)
    inner = (group("Budget", [setting_row("card", "Income & work hours", "€2,400", "green"), setting_row("repeat", "Budget period", "Monthly · from the 1st", "green")])
             + group("App", [setting_row("globe", "Language & currency", "English · EUR", "blue"), setting_row("palette", "Appearance", "Light · Green", "amber"),
                             setting_row("fork", "Food", "On", "green"), setting_row("bell", "Reminders", "On", "orange")])
             + group("Account & data", [setting_row("users", "Users on this device", "Anna"), setting_row("sync", "Sync between devices", "Off"),
                                        setting_row("download", "Backup & export"), setting_row("star", "Updates", "v2.18.0")]))
    body = back_header("Settings") + scroll(inner, gap=8, top=10) 
    return "settings", "Settings", page("Settings", body)


def appearance():
    def swatch(colour, on=False):
        ring_ = f"box-shadow: 0 0 0 3px {BG}, 0 0 0 5px {INK}" if on else ""
        return f'<div style="width: 38px; height: 38px; border-radius: 19px; background: {colour}; {ring_}"></div>'
    themes = "".join(swatch(c, i == 0) for i, c in enumerate(["#2F5D50", "#3C6E9E", "#7A4FD6", "#B4541A", "#A33D5B", "#3D4A52", "#8A6D1F"]))
    inner = (section_label("Mode") + segmented(["Light", "Dark", "System"], "Light")
             + section_label("Colour") + card(f'<div style="display: flex; gap: 8px; padding: 4px 2px">{themes}</div>', pad="16px")
             + section_label("Text size") + card(f'<div style="display: flex; justify-content: space-between; font-size: 13px; color: {MUTED}"><span style="font-size: 12px">A</span><span style="font-size: 20px">A</span></div>'
                                                   f'<div style="position: relative; height: 6px; border-radius: 3px; background: {TRACK}; margin: 4px 0"><div style="width: 45%; height: 100%; border-radius: 3px; background: {GREEN}"></div>'
                                                   f'<div style="position: absolute; left: 45%; top: -8px; width: 22px; height: 22px; border-radius: 11px; background: #FFFFFF; box-shadow: 0 1px 4px rgba(0,0,0,0.25)"></div></div>'
                                                   f'<div style="display: flex; justify-content: space-between"><span style="font-size: 14.5px; font-weight: 600">100 %</span><a href="#" style="font-size: 13px; font-weight: 600; text-decoration: none">Reset</a></div>', pad="16px")
             + card(f'<div style="font-size: 12px; color: {MUTED}">Preview</div><div style="{NUM}; font-size: 28px; font-weight: 700">€42.30</div><div style="font-size: 13px; color: {MUTED}">left to spend today</div>', pad="16px", gap=2))
    body = back_header("Appearance") + scroll(inner, gap=8, top=10) 
    return "settings-appearance", "Appearance", page("Appearance", body)


def users():
    def user(letter, colour, name, note, current=False):
        tag = f'<span style="font-size: 12px; font-weight: 700; color: {GREEN}; background: {SOFT}; padding: 4px 10px; border-radius: 999px">Current</span>' if current else ""
        return (f'<div style="display: flex; align-items: center; gap: 12px; min-height: 64px"><div style="width: 44px; height: 44px; border-radius: 22px; background: {colour}; color: #FFFFFF; '
                f'font-weight: 700; display: flex; align-items: center; justify-content: center">{letter}</div><div style="flex: 1"><div style="font-size: 15.5px; font-weight: 600">{name}</div>'
                f'<div style="font-size: 12.5px; color: {MUTED}">{note}</div></div>{tag}</div>')
    inner = (card(user("A", BLUE, "Anna", "Main user", True) + f'<div style="height: 1px; background: {TRACK}"></div>' + user("M", ORANGE, "Mart", "Own budget · own sync account"), pad="4px 16px", gap=0)
             + outline_btn("+ Add user")
             + f'<div style="font-size: 12.5px; color: {MUTED}; line-height: 1.45; padding: 0 4px">Each user has a separate budget and sync account. Anyone using this device can switch between them.</div>')
    body = back_header("Users on this device") + scroll(inner, gap=12, top=14) 
    return "users", "Users", page("Users", body)


def sync():
    inner = (card(f'<div style="display: flex; gap: 12px; align-items: center">{tile("sync", "green", 44)}<div style="flex: 1"><div style="font-size: 15px; font-weight: 700">Signed in</div>'
                  f'<div style="font-size: 13px; color: {MUTED}">anna@example.com</div></div><span style="font-size: 12px; font-weight: 600; color: {GREEN}">Synced 20:14</span></div>' + primary("Sync now"), pad="16px")
             + card(section_label("Your account").replace("padding: 4px 4px 0", "padding: 0") + setting_row("lock", "Recovery key", "Shown once", "amber") + f'<div style="height: 1px; background: {TRACK}"></div>'
                    + setting_row("edit", "Change password") + f'<div style="height: 1px; background: {TRACK}"></div>' + setting_row("close", "Sign out", danger=True), pad="12px 14px", gap=0)
             + f'<div style="font-size: 12.5px; color: {MUTED}; line-height: 1.45; padding: 0 4px">Everything is encrypted on this device before it is sent. Only invited email addresses can create an account.</div>')
    body = back_header("Sync between devices") + scroll(inner, gap=12, top=14) 
    return "sync", "Sync", page("Sync", body)


def onboarding():
    dots = "".join(f'<span style="width: {22 if i == 1 else 8}px; height: 8px; border-radius: 4px; background: {GREEN if i == 1 else "#CFCBC2"}"></span>' for i in range(4))
    inner = (f'<div style="display: flex; flex-direction: column; gap: 6px; padding-top: 28px"><div style="font-size: 13px; font-weight: 700; color: {GREEN}">Step 2 of 4</div>'
             f'<div style="{NUM}; font-size: 32px; font-weight: 700; letter-spacing: -0.8px; line-height: 1.1">What do you earn each month?</div>'
             f'<div style="font-size: 14.5px; color: {MUTED}; line-height: 1.45">We use it to work out what you can spend each day. You can change it any time.</div></div>'
             + card(f'<div style="font-size: 12.5px; font-weight: 600; color: {MUTED}">Net salary</div><div style="display: flex; align-items: baseline; gap: 10px"><div style="{NUM}; font-size: 46px; font-weight: 700; letter-spacing: -1.4px">2,400</div>'
                    f'<div style="background: {TRACK}; border-radius: 10px; padding: 6px 10px; font-size: 13px; font-weight: 700">EUR</div></div>', pad="18px", gap=6)
             + field("Payday", "Every month on the 1st") + card(switch_row("I already got this month's salary", "Dec 1", True), pad="4px 16px", gap=0)
             + card(f'<div style="font-size: 12px; color: {MUTED}">Preview</div><div style="display: flex; align-items: baseline; gap: 8px"><div style="{NUM}; font-size: 30px; font-weight: 700">€58.00</div><div style="font-size: 13px; color: {MUTED}">a day for 30 days</div></div>', pad="14px 16px", gap=2))
    foot = (f'<div style="padding: 12px 16px 26px; display: flex; flex-direction: column; gap: 12px; align-items: stretch"><div style="display: flex; gap: 6px; justify-content: center">{dots}</div>'
            f'{primary("Continue")}</div>')
    body = scroll(inner, gap=14, top=0) + foot
    return "onboarding", "Welcome", page("Welcome", body)


PHONE_PAGES = [bills, wishlist, savings, stats, entry_detail, period_sheet, project_sheet, mindful, add_task, add_food, add_bill,
               tasks_list, tasks_calendar, food_today, food_foods, food_eating, food_body_tab, notifications, settings, appearance, users, sync, onboarding]
