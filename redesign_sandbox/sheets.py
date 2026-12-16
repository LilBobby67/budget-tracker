"""Money bottom sheets. Each takes the context `x` first; phone_app binds them as x.<name>_sheet."""
import flet as ft

import state as st
from screens_money import CAT_ICON, entry_sub, months_to  # noqa: F401
from theme import C, W, card, chip, field, money, money0, muted, outline_btn, primary, row_item, segmented, txt

CATS = list(CAT_ICON)


def mounted(c) -> bool:
    try:
        return c.page is not None
    except RuntimeError:  # not on a page yet
        return False


def num(tf) -> float:
    try:
        return float((tf.value or "0").replace(",", "."))
    except ValueError:
        return 0.0


def title(s, sub=None):
    return ft.Column(spacing=0, controls=[txt(s, 22, weight=W.W_800), muted(sub, 13) if sub else ft.Container()])


def link(label, tap, color=None):
    return ft.Container(on_click=tap, padding=10, alignment=ft.Alignment.CENTER, content=txt(label, 15, color or C["orange"], W.W_700))


def two(a, b):
    return ft.Row(spacing=10, controls=[ft.Container(expand=True, content=a), ft.Container(expand=True, content=b)])


def confirm(x, text, yes_label, on_yes, sub="This can't be undone."):
    """Deleting asks first, in plain words."""
    def yes(e):
        x.close()
        on_yes()
    x.sheet([title(text, sub), two(outline_btn("Keep it", lambda e: x.close()),
                                   ft.Container(height=50, border_radius=16, bgcolor=C["orange"], alignment=ft.Alignment.CENTER, on_click=yes,
                                                content=txt(yes_label, 15, "white", W.W_700)))])


def need_lock(x) -> bool:
    if st.locked(x.s):
        x.snack("This period is locked. Unlock it from the banner first")
        return True
    return False


# ----------------------------------------------------------------------------------------------- periods
def period(x):
    s = x.s

    def view(v):
        def f(e):
            s["viewing"], s["unlocked"] = v, False
            x.close()
            s["money_tab"] = "Spending"
            x.refresh()
        return f

    rows = [ft.Container(on_click=view(0), padding=ft.Padding(0, 8, 0, 8), content=ft.Row(controls=[
        ft.Column(expand=True, spacing=1, controls=[txt("This period", 15, weight=W.W_700 if s["viewing"] == 0 else W.W_500), muted("Dec 1 to Dec 31", 12)]),
        txt(money(st.spent_period(s)), 15, weight=W.W_600)]))]
    for k in sorted(s["past"], reverse=True):
        p = s["past"][k]
        rows.append(ft.Container(on_click=view(k), padding=ft.Padding(0, 8, 0, 8), content=ft.Row(controls=[
            ft.Column(expand=True, spacing=1, controls=[txt(p["label"], 15, weight=W.W_700 if s["viewing"] == k else W.W_500), muted("Closed", 12)]),
            txt(money(sum(e["amount"] for e in p["expenses"])), 15, weight=W.W_600)])))
    x.sheet([title("Periods"), *rows, link("Simulate payday", lambda e: (x.close(), x.payday_sheet()), C["green"])])


def payday(x):
    s = x.s
    amt = field("Salary this period", f"{s['income']:g}", keyboard_type=ft.KeyboardType.NUMBER)

    def start(e):
        a = num(amt)
        if not a:
            return
        spent = st.spent_period(s)
        s["past"] = {-1: dict(label="Dec 1 to Dec 31", income=st.income(s), expenses=list(s["expenses"])), -2: s["past"].get(-1, s["past"][-2])}
        s["trend"] = s["trend"][1:] + [spent]
        s["expenses"], s["spent_before"], s["income"] = [], 0.0, a
        for b in s["bills"]:
            b["paid"], b["due"] = False, b["due"] + 30 if b["due"] < 0 else b["due"]
        s["viewing"] = 0
        st.notify(s, "info", "A new period has started", f"Last period: {money0(st.budget(s) - spent)} {'under' if spent < st.budget(s) else 'over'} budget")
        x.close()
        x.snack("New period started")
        x.refresh()

    x.sheet([title("Payday", "A new period begins. Did your salary stay the same?"), amt, primary("Start the new period", start)])


def breakdown(x):
    s = x.s
    rows = [("Salary", s["income"]), *[(n, v) for n, v in s["extra"]], ("Bills", -st.fixed_bills(s)), ("Savings plan", -s["savings_plan"])]
    x.sheet([title("Where the budget comes from", f"Spendable {money(st.budget(s))} · {money(st.daily(s))} a day"),
             card(ft.Column(spacing=8, controls=[ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
                 txt(n, 15), txt(money(v, True), 15, C["green"] if v > 0 else C["ink"], W.W_600)]) for n, v in rows]), pad=16, radius=20),
             outline_btn("Change income and plan", lambda e: (x.close(), x.income_sheet()), ft.Icons.EDIT_OUTLINED)])


def income(x):
    s = x.s
    sal = field("Salary", f"{s['income']:g}", keyboard_type=ft.KeyboardType.NUMBER)
    plan = field("Savings per period", f"{s['savings_plan']:g}", keyboard_type=ft.KeyboardType.NUMBER)
    day = field("Payday (day of month)", str(s["payday"]), keyboard_type=ft.KeyboardType.NUMBER)
    en, ea = field("Extra income, e.g. Freelance"), field("Amount", keyboard_type=ft.KeyboardType.NUMBER)

    def save(e):
        s["income"], s["savings_plan"], s["payday"] = num(sal), num(plan), max(1, min(28, int(num(day) or 1)))
        x.close()
        x.snack("Saved")
        x.refresh()

    def addx(e):
        if en.value and num(ea):
            s["extra"].append((en.value, num(ea)))
            x.close()
            x.income_sheet()

    def dropx(i):
        def f(e):
            s["extra"].pop(i)
            x.close()
            x.income_sheet()
        return f

    extra = [ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[txt(f"{n} · {money(v)}", 14), ft.IconButton(ft.Icons.CLOSE, icon_size=18, on_click=dropx(i))])
             for i, (n, v) in enumerate(s["extra"])]
    x.sheet([title("Income and plan"), sal, two(plan, day), primary("Save", save), muted("Extra income this period", 13, weight=W.W_600), *extra,
             two(en, ea), outline_btn("Add extra income", addx, ft.Icons.ADD)])


# ----------------------------------------------------------------------------------------------- entries
def entry(x, e):
    s = x.s
    ro = st.locked(s)
    name, amt = field("Name", e["name"]), field("Amount", f"{e['amount']:g}", keyboard_type=ft.KeyboardType.NUMBER)
    note = field("Comment", e["comment"])
    stt = dict(cat=e["cat"], need=e["need"], project=e["project"])
    holder = ft.Column(spacing=10, tight=True)

    def build():
        holder.controls = [
            ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[chip(c, stt["cat"] == c, lambda ev, c=c: (stt.update(cat=c), build())) for c in CATS]),
            segmented(["Need", "Want"], "Need" if stt["need"] else "Want", lambda v: (stt.update(need=v == "Need"), build())),
            ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[chip("No project", stt["project"] is None, lambda ev: (stt.update(project=None), build()))] + [
                chip(p["name"], stt["project"] == i, lambda ev, i=i: (stt.update(project=i), build())) for i, p in enumerate(s["projects"])])]
        if mounted(holder):
            holder.update()

    def save(ev):
        if need_lock(x):
            return
        e.update(name=name.value or e["name"], amount=num(amt) or e["amount"], comment=note.value or "", cat=stt["cat"], need=stt["need"], project=stt["project"])
        x.close()
        x.snack("Saved")
        x.refresh()

    def gone():
        st.exps(s).remove(e)
        x.snack("Deleted")
        x.refresh()

    when = "today" if e["day"] == 0 else f"{abs(e['day'])} days ago"
    if ro:
        x.sheet([title(e["name"], f"{e['cat']} · {when}"), txt(money(-e["amount"]), 38, weight=W.W_800), muted(entry_sub(s, e)),
                 muted(e["comment"]) if e["comment"] else ft.Container(), muted("This period is locked. Unlock it from the banner to edit.", 12)])
        return
    build()
    x.sheet([title("Entry", f"{when}" + (f" · {e['orig']}" if e["orig"] else "")), name, amt, note, holder, primary("Save changes", save),
             link("Delete", lambda ev: (x.close(), confirm(x, f"Delete {e['name']}?", "Delete", gone)))])


def projects(x):
    s = x.s
    name = field("New project name")

    def add(e):
        if name.value:
            s["projects"].append(dict(name=name.value, color="#3C6E9E"))
            x.close()
            x.projects_sheet()

    def drop(i):
        def f(e):
            s["projects"].pop(i)
            for en in s["expenses"]:
                if en["project"] == i:
                    en["project"] = None
                elif en["project"] and en["project"] > i:
                    en["project"] -= 1
            s["project_filter"] = None
            x.close()
            x.projects_sheet()
        return f

    rows = [ft.Row(controls=[ft.Container(expand=True, on_click=lambda e, i=i: (x.close(), x.project_view_sheet(i)), content=ft.Column(spacing=0, controls=[
        txt(p["name"], 15, weight=W.W_600), muted(money(sum(en["amount"] for en in s["expenses"] if en["project"] == i)), 12)])),
        ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_color=C["muted"], on_click=drop(i))]) for i, p in enumerate(s["projects"])]
    x.sheet([title("Projects", "Group purchases that belong together"), *rows, name, primary("Add project", add)])


def project_view(x, i):
    s = x.s
    items = [e for e in s["expenses"] if e["project"] == i]
    x.sheet([title(s["projects"][i]["name"], f"{len(items)} purchases · {money(sum(e['amount'] for e in items))}"),
             *[row_item(CAT_ICON[e["cat"]], "amber", e["name"], st.d(e["day"]).strftime("%b %d").replace(" 0", " "), money(-e["amount"])) for e in items],
             ft.Container() if items else muted("Nothing here yet.")])


# ----------------------------------------------------------------------------------------------- bills
def bill(x, b=None):
    s = x.s
    name, amt = field("Bill name", b["name"] if b else "", autofocus=not b), field("Amount", f"{b['amount']:g}" if b else "", keyboard_type=ft.KeyboardType.NUMBER)
    day = field("Due in days", str(b["due"]) if b else "7", keyboard_type=ft.KeyboardType.NUMBER)
    stt = dict(every=b["every"] if b else "Monthly", group=b["group"] if b else "Home")
    holder = ft.Column(spacing=10, tight=True)

    def build():
        groups = sorted({g["group"] for g in s["bills"]} | {"Home", "Health", "Fun", "Transport", "Other"})
        holder.controls = [
            ft.Row(spacing=8, controls=[chip(v, stt["every"] == v, lambda e, v=v: (stt.update(every=v), build())) for v in ["Weekly", "Monthly", "Yearly"]]),
            ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[chip(g, stt["group"] == g, lambda e, g=g: (stt.update(group=g), build())) for g in groups])]
        if mounted(holder):
            holder.update()

    def save(e):
        if not name.value or not num(amt):
            return
        vals = dict(name=name.value, amount=num(amt), due=int(num(day)), every=stt["every"], group=stt["group"])
        if b:
            b.update(vals)
        else:
            s["bills"].append(dict(paid=False, **vals))
        x.close()
        x.snack("Bill saved")
        x.refresh()

    def gone():
        s["bills"].remove(b)
        x.refresh()

    build()
    x.sheet([title("Edit bill" if b else "Add a bill"), name, two(amt, day), holder, primary("Save", save)]
            + ([link("Delete", lambda e: (x.close(), confirm(x, f"Delete {b['name']}?", "Delete", gone)))] if b else []))


def groups(x):
    s = x.s
    by = {}
    for b in s["bills"]:
        by.setdefault(b["group"], []).append(b)
    x.sheet([title("Bill groups", "What each kind of bill costs each period"),
             *[row_item(ft.Icons.FOLDER_OUTLINED, "blue", g, f"{len(v)} bills", money(sum(b['amount'] for b in v))) for g, v in sorted(by.items())]])


# ----------------------------------------------------------------------------------------------- wishlist
def wish_add(x, name_=""):
    name, price = field("What do you want?", name_, autofocus=True), field("Price", keyboard_type=ft.KeyboardType.NUMBER)

    def add(e):
        if not name.value or not num(price):
            return
        x.s["wishes"].append(dict(name=name.value, price=num(price), ready_in=48))
        x.close()
        x.snack("Paused for 48 hours. Come back then")
        x.refresh()

    x.sheet([title("Pause first", "Wait 48 hours, then decide."), name, price, primary("Start the wait", add)])


def wish(x, w):
    s = x.s

    def buy():
        s["wishes"].remove(w)
        s["expenses"].insert(0, st.ex(w["name"], w["price"], "Shopping", False, 0, "From the wishlist"))
        x.snack("Bought, added to spending")
        x.refresh()

    def skip():
        s["wishes"].remove(w)
        s["saved_by_waiting"] += w["price"]
        s["skipped"] += 1
        x.snack(f"Skipped, you kept {money(w['price'])}")
        x.refresh()

    def early(e):
        w["ready_in"] = 0
        x.close()
        x.snack("Marked ready")
        x.refresh()

    ready = w["ready_in"] == 0
    x.sheet([title(w["name"], money(w["price"])), muted("Ready to decide" if ready else f"{w['ready_in']} hours left to wait"),
             two(outline_btn("Skip it", lambda e: (x.close(), skip())), primary("Buy it", lambda e: (x.close(), buy()), ready))]
            + ([link("I have waited enough (sandbox)", early, C["muted"])] if not ready else []))


def resist(x):
    amt, what = field("What was it worth?", keyboard_type=ft.KeyboardType.NUMBER, autofocus=True), field("What was it? (optional)")

    def go(e):
        if num(amt):
            x.s["saved_by_waiting"] += num(amt)
            x.s["skipped"] += 1
            x.close()
            x.snack(f"Nice. {money(num(amt))} stayed in your pocket")
            x.refresh()

    x.sheet([title("You resisted", "Count it, even if it was never on the list."), amt, what, primary("Add to what I kept", go)])


def mindful(x, data, proceed):
    """A pause before a big want."""
    x.sheet([title("Pause for a moment", f"{money(data['amount'])} for {data['name']}"),
             muted("It's a want, and bigger than your usual. Will you still want it in two days?"),
             two(outline_btn("Wait 48h", lambda e: (x.close(), x.wish_add_sheet(data["name"]))),
                 primary("Buy anyway", lambda e: (x.close(), proceed())))])


# ----------------------------------------------------------------------------------------------- savings
def goal_add(x):
    name, target = field("Goal name", autofocus=True), field("Target amount", keyboard_type=ft.KeyboardType.NUMBER)

    def add(e):
        if name.value and num(target):
            x.s["goals"].append(dict(name=name.value, saved=0.0, target=num(target)))
            x.close()
            x.refresh()

    x.sheet([title("New goal"), name, target, primary("Add goal", add)])


def goal(x, g):
    s = x.s
    name, target = field("Name", g["name"]), field("Target", f"{g['target']:g}", keyboard_type=ft.KeyboardType.NUMBER)

    def save(e):
        g.update(name=name.value or g["name"], target=num(target) or g["target"])
        x.close()
        x.refresh()

    def gone():
        s["goals"].remove(g)
        x.refresh()

    x.sheet([title(g["name"], f"{money(g['saved'])} of {money(g['target'])}"), name, target, primary("Save", save),
             two(outline_btn("Deposit", lambda e: (x.close(), x.deposit_sheet(+1, g))), outline_btn("Withdraw", lambda e: (x.close(), x.deposit_sheet(-1, g)))),
             link("Delete goal", lambda e: (x.close(), confirm(x, f"Delete {g['name']}?", "Delete", gone)))])


def deposit(x, sign, g=None):
    s = x.s
    target = g or s["goals"][0]
    amt = field("Amount", keyboard_type=ft.KeyboardType.NUMBER, autofocus=True)

    def go(e):
        a = num(amt)
        if not a:
            return

        def do():
            target["saved"] = max(0.0, target["saved"] + sign * a)
            s["savings_log"].append(("Deposit" if sign > 0 else "Withdrawal", sign * a, 0))
            x.snack(("Saved " if sign > 0 else "Took out ") + money(a))
            x.refresh()

        x.close()
        if sign < 0 and target["name"] == "Emergency fund":
            confirm(x, "Take from your emergency fund?", "Withdraw anyway", do, "It's there for real emergencies. Are you sure?")
        else:
            do()

    x.sheet([title(("Deposit to " if sign > 0 else "Withdraw from ") + target["name"], f"{money(target['saved'])} of {money(target['target'])}"), amt, primary("Confirm", go)])


def projection(x, g):
    s = x.s
    amt = field("Per period", f"{s['savings_plan']:g}", keyboard_type=ft.KeyboardType.NUMBER, autofocus=True)
    out = txt("", 15, weight=W.W_600)

    def calc(e=None):
        m = months_to(g, num(amt))
        out.value = "Enter an amount" if m is None else ("Already there" if m == 0 else f"About {int(m)} periods, around {st.d(int(m * 30)).strftime('%b %Y')}")
        if e is not None:
            out.update()

    amt.on_change = calc
    calc()
    x.sheet([title("Try another amount", f"For {g['name']}: {money(g['target'] - g['saved'])} to go"), amt, card(out, pad=14, radius=16)])
