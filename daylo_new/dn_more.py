"""The rest of the main app's features on the new screens: recurring bills, planned purchases, projects, task folders,
income and currency, category limits, presets, yearly statistics and users. Sync is left out on purpose."""
import os

import data_ui
import dn_money
from datetime import date, datetime, time

import flet as ft
import profiles

import dn_theme as theme
from budget_data_manager import CATEGORIES, CURRENCIES, INCOME_TAGS
from dn_screens import CAT_ICON, CAT_TONE, iso, parse, scroll_page, when
from dn_sheets import attempt, confirm, link, mounted, num, title
from dn_theme import C, W, bar, card, chip, field, icon_tile, list_card, money, money0, muted, outline_btn, primary, segmented, txt

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def pick_date(x, current, got):
    """A tap handler that opens the date picker and hands the chosen day to `got`."""
    def f(ev):
        def on(e2):
            if e2.control.value:
                got(e2.control.value.date())
        x.page.show_dialog(ft.DatePicker(value=datetime.combine(current or date.today(), time(12)), on_change=on))
    return f


def add_button(label, tap):
    return outline_btn(label, tap, ft.Icons.ADD)


def empty(text):
    return card(muted(text, 14))


def need_want(stt, rebuild):
    return segmented(["Need", "Want"], "Want" if stt["want"] else "Need", lambda v: (stt.update(want=v == "Want"), rebuild()))


def cat_chips(stt, rebuild):
    return ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[chip(c, stt["cat"] == c, lambda ev, c=c: (stt.update(cat=c), rebuild())) for c in CATEGORIES])


def host(holder):
    if mounted(holder):
        holder.update()


# ================================================================================================ recurring bills
def bills_page(x):
    m = x.m
    groups = {}
    for b in m.recurring_bills:
        groups.setdefault(b.get("group", ""), []).append(b)

    def line(b):
        every = "Every month" if not b.get("months") else ", ".join(MONTHS[i - 1] for i in b["months"])
        ends = f" · until {when(b['end_date'])}" if b.get("end_date") else ""
        return row_btn(CAT_ICON.get(b.get("category"), ft.Icons.EVENT_REPEAT), CAT_TONE.get(b.get("category"), "blue"), b["description"], f"{every}{ends}", money(float(b["price"])),
                       lambda e, b=b: x.bill_sheet(b))

    blocks = []
    for g in [g for g in m.recurring_groups if g in groups] + (["" ] if "" in groups else []):
        blocks += [muted(g or "No group", 13, weight=W.W_600), list_card([line(b) for b in groups[g]])]
    total = sum(float(b["price"]) for b in m.recurring_bills if not b.get("months"))
    return scroll_page(x, "Recurring bills", [
        card(ft.Column(spacing=2, controls=[muted("Every-month bills together", 13), txt(money(total), 26, weight=W.W_800)])),
        ft.Row(spacing=10, controls=[ft.Container(expand=True, content=add_button("New bill", lambda e: x.bill_sheet(None))),
                                     ft.Container(expand=True, content=outline_btn("Groups", lambda e: x.go_page("bill_groups"), ft.Icons.FOLDER_OUTLINED))]),
        *(blocks or [empty("No recurring bills yet. Rent, subscriptions and the like go here, and they appear in Money > Bills each period.")])])


def bill_groups_page(x):
    """Groups put recurring bills together (home, car, subscriptions). Deleting one keeps its bills."""
    m = x.m
    rows = [row_btn(ft.Icons.FOLDER_OUTLINED, "blue", g, f"{m.count_bills_in_group(g)} bills", "", lambda e, g=g: x.bill_group_sheet(g)) for g in m.recurring_groups]
    return scroll_page(x, "Bill groups", [muted("Groups sort the bills in Money > Bills. Deleting a group keeps its bills.", 13),
                                          add_button("New group", lambda e: x.bill_group_sheet(None)), list_card(rows) if rows else empty("No groups yet.")])


def bill_group(x, name=None):
    m = x.m
    new = name is None
    f = field("Group name", name or "", autofocus=True)

    def save(ev):
        v = (f.value or "").strip()
        if not v:
            return
        def go():
            if not (m.add_recurring_group(v) if new else m.rename_recurring_group(name, v)):
                raise ValueError("A group with that name already exists.")
        if attempt(x, go, "Saved"):
            x.close()
            x.refresh()

    def gone():
        if attempt(x, lambda: m.delete_recurring_group(name), "Group deleted"):
            x.refresh()

    x.sheet([title("New group" if new else "Group"), f, primary("Add" if new else "Save", save)] + (
        [] if new else [link("Delete", lambda ev: (x.close(), confirm(x, f"Delete the group {name}?", "Delete", gone, "Its bills are kept.")))]))


def row_btn(icon, tone, name, sub, right, tap):
    return theme.row_item(icon, tone, name, sub, right, on_tap=tap)


def bill(x, b=None):
    m = x.m
    new = b is None
    name = field("Name", b["description"] if b else "", autofocus=new)
    amt = field("Amount", f"{float(b['price']):g}" if b else "", keyboard_type=ft.KeyboardType.NUMBER)
    note = field("Comment", b.get("comment", "") if b else "")
    gnew = field("Or a new group")
    stt = dict(cat=b.get("category", "Housing") if b else "Housing", want=bool(b) and b.get("necessity") == "Unnecessary", start=parse(b["start_date"]) if b else date.today(),
               end=parse(b.get("end_date")) if b else None, group=b.get("group", "") if b else "", months=list(b.get("months", [])) if b else [])
    holder = ft.Column(spacing=10, tight=True)

    def flip(i):
        stt["months"] = [k for k in stt["months"] if k != i] if i in stt["months"] else sorted(stt["months"] + [i])
        build()

    def build():
        holder.controls = [
            cat_chips(stt, build), need_want(stt, build),
            muted("Starts", 13, weight=W.W_600),
            ft.Row(spacing=8, controls=[chip(when(stt["start"]) if stt["start"] else "Pick a day", True, pick_date(x, stt["start"], lambda d: (stt.update(start=d), build())))]),
            muted("Ends (optional)", 13, weight=W.W_600),
            ft.Row(spacing=8, controls=[chip("Never", stt["end"] is None, lambda ev: (stt.update(end=None), build())),
                                        chip(when(stt["end"]) if stt["end"] else "Pick a day", stt["end"] is not None, pick_date(x, stt["end"], lambda d: (stt.update(end=d), build())))]),
            muted("Months" + (" (every month)" if not stt["months"] else ""), 13, weight=W.W_600),
            ft.Row(wrap=True, spacing=6, run_spacing=6, controls=[chip(MONTHS[i - 1], i in stt["months"], lambda ev, i=i: flip(i)) for i in range(1, 13)]),
            *([muted("Group", 13, weight=W.W_600), ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[chip("None", not stt["group"], lambda ev: (stt.update(group=""), build()))] + [
                chip(g, stt["group"] == g, lambda ev, g=g: (stt.update(group=g), build())) for g in m.recurring_groups])] if m.recurring_groups else []), gnew, note]
        host(holder)

    def save(ev):
        a = num(amt)
        if not (name.value or "").strip() or a <= 0:
            return
        data = dict(description=name.value.strip(), price=a, category=stt["cat"], necessity="Unnecessary" if stt["want"] else "Essential", start_date=iso(stt["start"] or date.today()),
                    end_date=iso(stt["end"]) if stt["end"] else "", comment=note.value or "", months=stt["months"], group=(gnew.value or "").strip() or stt["group"])
        if attempt(x, (lambda: m.add_recurring_bill(data)) if new else (lambda: m.update_recurring_bill(b["id"], data)), "Bill added" if new else "Bill saved"):
            x.close()
            x.refresh()

    def gone(also):
        if attempt(x, lambda: m.delete_recurring_bill(b["id"], remove_from_month=also), "Bill deleted"):
            x.refresh()

    def ask_delete(ev):
        x.close()
        x.sheet([title(f"Delete {b['description']}?", "Past periods keep what was already paid."),
                 outline_btn("Stop it from now on, keep this period's entry", lambda e: (x.close(), gone(False))),
                 outline_btn("Delete it and remove this period's entry too", lambda e: (x.close(), gone(True))),
                 link("Keep it", lambda e: x.close())])

    build()
    ctrls = [title("New recurring bill" if new else "Recurring bill"), name, amt, holder, primary("Add bill" if new else "Save", save)]
    if not new:
        ctrls.append(link("Delete", ask_delete))
    x.sheet(ctrls)


# ================================================================================================ planned purchases and savings goal
def purchases_page(x):
    m = x.m
    goal = field("Savings goal (optional)", f"{m.savings_goal:g}" if m.savings_goal else "", keyboard_type=ft.KeyboardType.NUMBER)
    bal = m.get_savings_balance()

    def save_goal(ev):
        if attempt(x, lambda: m.set_savings_goal(num(goal)), "Goal saved"):
            x.refresh()

    def line(p):
        plan = m.purchase_plan(p)
        frac = float(p.get("saved", 0)) / max(0.01, float(p["price"]))
        sub = "Overdue" if plan["overdue"] else (f"{money(plan['per_month'])} a month · {plan['months']} paydays left" if plan["remaining"] > 0 else "Fully saved")
        return ft.Container(on_click=lambda e, p=p: x.purchase_sheet(p), padding=ft.Padding(0, 10, 0, 10), content=ft.Column(spacing=6, controls=[
            ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[txt(f"{p.get('emoji', '')} {p['name']}".strip(), 15, weight=W.W_600), txt(money(float(p["price"])), 15, weight=W.W_600)]),
            bar(frac), ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[txt(sub, 12, C["orange"] if plan["overdue"] else C["muted"]), muted(f"by {when(p['due_date'])}", 12)])]))

    open_ = [p for p in m.purchases if not p.get("done")]
    done = [p for p in m.purchases if p.get("done")]
    return scroll_page(x, "Planned purchases", [
        card(ft.Column(spacing=10, controls=[muted("In savings now", 13), txt(money(bal), 26, weight=W.W_800), *( [bar(bal / m.savings_goal), muted(f"Goal {money(m.savings_goal)}", 12)] if m.savings_goal else []),
                                             goal, outline_btn("Save the goal", save_goal)])),
        add_button("Plan a purchase", lambda e: x.purchase_sheet(None)),
        list_card([line(p) for p in open_]) if open_ else empty("Nothing planned. Plan a bigger purchase and Daylo works out what to put aside each payday."),
        *([muted("Bought", 13, weight=W.W_600), list_card([theme.row_item(ft.Icons.CHECK_CIRCLE_OUTLINE, "green", p["name"], "Bought", money(float(p["price"]))) for p in done])] if done else [])])


def purchase(x, p=None):
    m = x.m
    new = p is None
    name = field("What is it?", p["name"] if p else "", autofocus=new)
    price = field("Price", f"{float(p['price']):g}" if p else "", keyboard_type=ft.KeyboardType.NUMBER)
    aside = field("Already set aside (optional)", keyboard_type=ft.KeyboardType.NUMBER)
    add = field("Put money towards it", keyboard_type=ft.KeyboardType.NUMBER)
    stt = dict(due=parse(p["due_date"]) if p else date.today())
    host_ = ft.Column(spacing=10, tight=True)

    def build():
        host_.controls = [ft.Row(spacing=8, controls=[chip("Needed by " + when(stt["due"]), True, pick_date(x, stt["due"], lambda d: (stt.update(due=d), build())))])]
        host(host_)

    def save(ev):
        if not (name.value or "").strip() or num(price) <= 0:
            return
        if new:
            ok = attempt(x, lambda: m.add_purchase(name.value, num(price), iso(stt["due"]), num(aside)), "Planned")
        else:
            ok = attempt(x, lambda: m.update_purchase(p["id"], name.value, num(price), iso(stt["due"]), p.get("emoji", "")), "Saved")
        if ok:
            x.close()
            x.refresh()

    def fund(ev):
        if num(add) <= 0:
            return
        if attempt(x, lambda: m.fund_purchase(p["id"], num(add)), "Added"):
            x.close()
            x.refresh()

    def buy(ev):
        pay = m.purchase_payment(p)
        if attempt(x, lambda: m.complete_purchase(p["id"], from_budget=pay["min_from_budget"]), "Marked as bought"):
            x.close()
            x.refresh()

    def gone():
        if attempt(x, lambda: m.delete_purchase(p["id"]), "Removed"):
            x.refresh()

    build()
    ctrls = [title("Plan a purchase" if new else p["name"]), name, price, host_]
    if new:
        ctrls += [aside, primary("Plan it", save)]
    else:
        plan = m.purchase_plan(p)
        pay = m.purchase_payment(p)
        ctrls += [muted(f"Saved {money(float(p.get('saved', 0)))} of {money(float(p['price']))} · {money(plan['per_month'])} a month", 13), primary("Save changes", save)]
        if not p.get("done"):
            ctrls += [add, outline_btn("Put it aside", fund), outline_btn("I bought it" + (f" (needs {money(pay['min_from_budget'])} from this period)" if pay["min_from_budget"] > 0 else ""), buy)]
        ctrls.append(link("Delete", lambda ev: (x.close(), confirm(x, f"Remove {p['name']} from the plans?", "Remove", gone, "Money already put aside stays in savings."))))
    x.sheet(ctrls)


# ================================================================================================ projects
def projects_page(x):
    m = x.m

    def line(p):
        s = m.project_summary(p["id"])
        sub = " · ".join(b for b in [("Default" if p.get("active") else ""), ("Closed" if p.get("closed") else ""), f"{s['count']} purchases"] if b)
        return row_btn(ft.Icons.FOLDER_OUTLINED, "blue" if not p.get("closed") else "grey", p["name"], sub, money(s["total"]), lambda e, p=p: x.project_sheet(p))

    return scroll_page(x, "Projects", [
        muted("Group purchases that belong together, like a trip or a renovation. The default project is picked automatically for new expenses.", 13),
        add_button("New project", lambda e: x.project_sheet(None)),
        list_card([line(p) for p in m.projects]) if m.projects else empty("No projects yet.")])


def project(x, p=None):
    m = x.m
    new = p is None
    name = field("Project name", p["name"] if p else "", autofocus=new)
    stt = dict(start=parse(p.get("start")) if p else None, end=parse(p.get("end")) if p else None, active=bool(p and p.get("active")))
    holder = ft.Column(spacing=10, tight=True)

    def build():
        holder.controls = [ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[
            chip("Starts " + when(stt["start"]) if stt["start"] else "Start day", stt["start"] is not None, pick_date(x, stt["start"], lambda d: (stt.update(start=d), build()))),
            chip("Ends " + when(stt["end"]) if stt["end"] else "End day", stt["end"] is not None, pick_date(x, stt["end"], lambda d: (stt.update(end=d), build()))),
            chip("Clear days", False, lambda ev: (stt.update(start=None, end=None), build()))]),
            ft.Row(spacing=10, controls=[ft.Switch(value=stt["active"], active_color=C["green"], on_change=lambda ev: stt.update(active=ev.control.value)), txt("Default for new expenses", 14)])]
        host(holder)

    def save(ev):
        if not (name.value or "").strip():
            return
        s, e_ = iso(stt["start"]) if stt["start"] else "", iso(stt["end"]) if stt["end"] else ""
        if new:
            def make():
                made = m.add_project(name.value, s, e_)
                if made and stt["active"]:
                    m.update_project(made["id"], active=True)
            ok = attempt(x, make, "Project added")
        else:
            ok = attempt(x, lambda: m.update_project(p["id"], name=name.value, start=s, end=e_, active=stt["active"]), "Saved")
        if ok:
            x.close()
            x.refresh()

    def close_open(ev):
        if attempt(x, lambda: m.update_project(p["id"], closed=not p.get("closed")), "Done"):
            x.close()
            x.refresh()

    def gone():
        if m.delete_project(p["id"]):
            x.snack("Project deleted")
        else:
            x.snack("A project with purchases can't be deleted. Close it instead.")
        x.refresh()

    build()
    ctrls = [title("New project" if new else p["name"]), name, holder]
    if not new:
        s = m.project_summary(p["id"])
        ctrls.append(card(ft.Column(spacing=6, controls=[txt(f"{money(s['total'])} in {s['count']} purchases", 15, weight=W.W_700)] + [
            ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[muted(c, 13), muted(money(v), 13)]) for c, v in s["by_category"][:6]])))
        rows = m.project_entries(p["id"])[:6]
        if rows:
            ctrls.append(list_card([theme.row_item(CAT_ICON.get(r["entry"].get("category"), ft.Icons.MORE_HORIZ), "green", r["entry"].get("description", ""), when(r["entry"].get("date", "")),
                                                   money(float(r["entry"].get("price", 0)))) for r in rows]))
    ctrls.append(primary("Add project" if new else "Save", save))
    if not new:
        ctrls += [outline_btn("Reopen it" if p.get("closed") else "Close it (finished)", close_open), link("Delete", lambda ev: (x.close(), confirm(x, f"Delete {p['name']}?", "Delete", gone)))]
    x.sheet(ctrls)


# ================================================================================================ task folders
def folders_page(x):
    m = x.m
    counts = {f: len([t for t in m.todo_tasks if t.get("folder") == f and not t.get("done")]) for f in m.todo_folders}
    return scroll_page(x, "Task folders", [
        muted("Folders sort your tasks. A deleted folder keeps its tasks.", 13), add_button("New folder", lambda e: x.folder_sheet(None)),
        list_card([row_btn(ft.Icons.FOLDER_OUTLINED, "amber", f, f"{counts[f]} open", "", lambda e, f=f: x.folder_sheet(f)) for f in m.todo_folders]) if m.todo_folders else empty("No folders yet.")])


def folder(x, name=None):
    m = x.m
    new = name is None
    f = field("Folder name", name or "", autofocus=True)

    def save(ev):
        if not (f.value or "").strip():
            return
        ok = attempt(x, lambda: m.add_todo_folder(f.value.strip()) if new else m.rename_todo_folder(name, f.value.strip()), "Saved")
        if ok:
            x.close()
            x.refresh()

    def gone():
        if attempt(x, lambda: m.delete_todo_folder(name), "Folder deleted"):
            x.refresh()

    x.sheet([title("New folder" if new else "Folder"), f, primary("Add" if new else "Save", save)] + ([] if new else [link("Delete", lambda ev: (x.close(), confirm(x, f"Delete the folder {name}?", "Delete", gone, "Its tasks are kept.")))]))


# ================================================================================================ income, payday, currency
def budget_page(x):
    m = x.m
    cur = field("Salary for new periods", f"{m.default_salary:g}", keyboard_type=ft.KeyboardType.NUMBER)
    now = field("Salary of this period", f"{m.salary:g}", keyboard_type=ft.KeyboardType.NUMBER)
    day = field("Payday (day of month)", str(m.salary_day), keyboard_type=ft.KeyboardType.NUMBER)

    def save(ev):
        def go():
            m.set_default_salary(num(cur))
            m.set_salary(num(now), remember=False)
            d = int(num(day) or m.salary_day)
            if d != m.salary_day:
                m.set_salary_day(max(1, min(31, d)))
        if attempt(x, go, "Saved"):
            x.refresh()

    def set_cur(c):
        def f(ev):
            m.set_currency(c)
            theme.CURRENCY.update(symbol=m.currency)
            x.refresh()
        return f

    def mindful(ev):
        m.set_mindful_check(ev.control.value)

    return scroll_page(x, "Income and currency", [
        card(ft.Column(spacing=10, controls=[txt("Income", 16, weight=W.W_700), cur, now, day, primary("Save", save), outline_btn("Add extra income this period", lambda e: x.income_sheet(), ft.Icons.ADD)])),
        card(ft.Column(spacing=10, controls=[txt("Currency", 16, weight=W.W_700), ft.Row(wrap=True, spacing=8, run_spacing=8, controls=[chip(c, c == m.currency, set_cur(c)) for c in CURRENCIES]),
                                             muted("Only the symbol changes: amounts are not converted.", 12)])),
        card(data_ui.build_exchange_section(x.page, m, x.t, x.cp(), mobile=True)),
        dn_money.work_card(x),
        outline_btn(f"Payday: day {m.salary_day}", lambda e: x.go_page("payday"), ft.Icons.EVENT_REPEAT),
        card(ft.Row(spacing=12, controls=[ft.Column(expand=True, spacing=1, controls=[txt("Mindful pause", 15, weight=W.W_600), muted("Ask for a moment before a spend you chose as a want", 12)]),
                                          ft.Switch(value=m.mindful_check, active_color=C["green"], on_change=mindful)])),
        outline_btn("Planned purchases and savings goal", lambda e: x.go_page("purchases"), ft.Icons.SAVINGS_OUTLINED)])


def income(x, item=None):
    """Extra income of this period: a new one, or one to change or delete."""
    m = x.m
    new = item is None
    amt = field("Amount", f"{float(item['amount']):g}" if item else "", keyboard_type=ft.KeyboardType.NUMBER, autofocus=new)
    note = field("Comment", (item or {}).get("comment", ""))
    stt = dict(tag=(item or {}).get("tag") or (INCOME_TAGS[0] if INCOME_TAGS else "Side Income"), on=parse((item or {}).get("date")) or parse(m.default_entry_date()))
    holder = ft.Column(spacing=10, tight=True)

    def build():
        holder.controls = [ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[chip(t, stt["tag"] == t, lambda ev, t=t: (stt.update(tag=t), build())) for t in INCOME_TAGS]),
                           ft.Row(controls=[chip("Received " + when(stt["on"]), True, pick_date(x, stt["on"], lambda d: (stt.update(on=d), build())))])]
        host(holder)

    def save(ev):
        if num(amt) <= 0:
            return
        if new:
            ok = attempt(x, lambda: m.add_extra_income(num(amt), stt["tag"], note.value or "", iso(stt["on"])), "Income added")
        else:
            ok = attempt(x, lambda: m.update_extra_income(item["id"], num(amt), stt["tag"], note.value or "", iso(stt["on"])), "Saved")
        if ok:
            x.close()
            x.refresh()

    def gone():
        if attempt(x, lambda: m.delete_extra_income(item["id"]), "Deleted"):
            x.refresh()

    build()
    x.sheet([title("Extra income" if new else "Extra income", "Counts towards this period only."), amt, holder, note, primary("Add" if new else "Save", save)] + (
        [] if new else [link("Delete", lambda ev: (x.close(), confirm(x, "Delete this income?", "Delete", gone)))]))


# ================================================================================================ category limits
def limits_page(x):
    m = x.m
    spent = m.compute_summary()["category_totals"]
    fields = {c: field(c, f"{m.category_limits.get(c, 0):g}" if m.category_limits.get(c) else "", keyboard_type=ft.KeyboardType.NUMBER, expand=True) for c in CATEGORIES}

    def save(ev):
        if attempt(x, lambda: m.set_category_limits({c: num(f) for c, f in fields.items()}), "Limits saved"):
            x.refresh()

    rows = []
    for c in CATEGORIES:
        lim = m.category_limits.get(c, 0)
        used = float(spent.get(c, 0))
        rows.append(ft.Column(spacing=4, controls=[ft.Row(spacing=10, controls=[icon_tile(CAT_ICON.get(c, ft.Icons.MORE_HORIZ), CAT_TONE.get(c, "grey"), 36), fields[c]]),
                                                    *( [bar(used / lim, C["orange"] if used > lim else C["green"]), muted(f"{money(used)} of {money(lim)} this period", 12)] if lim else [])]))
    return scroll_page(x, "Category limits", [muted("A monthly limit for a category. Leave empty for none.", 13), card(ft.Column(spacing=14, controls=rows)), primary("Save limits", save), ft.Container(height=10)])


# ================================================================================================ quick presets
def presets_page(x):
    m = x.m
    return scroll_page(x, "Quick presets", [
        muted("Presets appear above the price in the + sheet, one tap to fill the form.", 13), add_button("New preset", lambda e: x.preset_sheet(None)),
        list_card([row_btn(CAT_ICON.get(p.get("category"), ft.Icons.BOLT), CAT_TONE.get(p.get("category"), "green"), p.get("description", ""), p.get("category", ""), money(float(p.get("price", 0))),
                           lambda e, p=p: x.preset_sheet(p)) for p in m.presets]) if m.presets else empty("No presets."),
        outline_btn("Restore the starter presets", lambda e: (attempt(x, m.restore_default_presets, "Restored"), x.refresh()))])


def preset(x, p=None):
    m = x.m
    new = p is None
    name = field("Name", p.get("description", "") if p else "", autofocus=new)
    amt = field("Amount", f"{float(p.get('price', 0)):g}" if p else "", keyboard_type=ft.KeyboardType.NUMBER)
    stt = dict(cat=p.get("category", "Other") if p else "Other", want=bool(p) and p.get("necessity") == "Unnecessary")
    holder = ft.Column(spacing=10, tight=True)

    def build():
        holder.controls = [cat_chips(stt, build), need_want(stt, build)]
        host(holder)

    def save(ev):
        if not (name.value or "").strip():
            return
        data = dict(label=name.value.strip(), description=name.value.strip(), price=num(amt), category=stt["cat"], type="Everyday Expense", necessity="Unnecessary" if stt["want"] else "Essential")
        if attempt(x, (lambda: m.add_preset(data)) if new else (lambda: m.update_preset(p["id"], data)), "Saved"):
            x.close()
            x.refresh()

    def gone():
        if attempt(x, lambda: m.delete_preset(p["id"]), "Deleted"):
            x.refresh()

    build()
    x.sheet([title("New preset" if new else "Preset"), name, amt, holder, primary("Add" if new else "Save", save)] + ([] if new else [link("Delete", lambda ev: (x.close(), confirm(x, f"Delete {p.get('description', '')}?", "Delete", gone)))]))


# ================================================================================================ yearly statistics
def year_page(x):
    m = x.m
    yr = x.prefs.setdefault("year", date.today().year)
    a = m.compute_year_analytics(yr)
    years = a["available_years"]

    def pick(v):
        x.prefs["year"] = int(v)
        x.refresh()

    mon = a["monthly"]
    top = max([max(b["income"], b["spent"]) for b in mon] + [1])
    chart = ft.Row(spacing=0, vertical_alignment=ft.CrossAxisAlignment.END, height=150, controls=[
        ft.Column(expand=True, spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.END, controls=[
            ft.Row(spacing=1, tight=True, alignment=ft.MainAxisAlignment.CENTER, vertical_alignment=ft.CrossAxisAlignment.END, controls=[
                ft.Container(width=6, height=max(3, 110 * b["income"] / top), border_radius=3, bgcolor=C["mint"]), ft.Container(width=6, height=max(3, 110 * b["spent"] / top), border_radius=3, bgcolor=C["green"])]),
            muted(MONTHS[i][0], 11)]) for i, b in enumerate(mon)])
    cats = sorted(a["category_totals"].items(), key=lambda kv: -kv[1])[:8]
    tot = sum(v for _, v in cats) or 1
    return scroll_page(x, "Yearly statistics", [
        theme.pills([str(y) for y in years], str(yr), pick),
        card(ft.Column(spacing=10, controls=[ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
            ft.Column(spacing=0, controls=[muted("Spent", 12), txt(money0(a["total_spent"]), 20, weight=W.W_800)]),
            ft.Column(spacing=0, horizontal_alignment=ft.CrossAxisAlignment.END, controls=[muted("Income", 12), txt(money0(a["total_income"]), 20, weight=W.W_800)])]),
            chart, ft.Row(spacing=14, controls=[txt("■ Income", 12, C["mint"]), txt("■ Spent", 12, C["green"])])])),
        ft.Row(spacing=10, controls=[ft.Container(expand=True, content=card(ft.Column(spacing=2, controls=[muted("Saved", 12), txt(money0(a["total_net"]), 17, weight=W.W_700)]), pad=14)),
                                     ft.Container(expand=True, content=card(ft.Column(spacing=2, controls=[muted("Savings rate", 12), txt(f"{a['savings_rate_pct']:.0f}%", 17, weight=W.W_700)]), pad=14))]),
        ft.Row(spacing=10, controls=[ft.Container(expand=True, content=card(ft.Column(spacing=2, controls=[muted("Average a month", 12), txt(money0(a["avg_monthly_spent"]), 17, weight=W.W_700)]), pad=14)),
                                     ft.Container(expand=True, content=card(ft.Column(spacing=2, controls=[muted("Impulses resisted", 12), txt(money0(a["total_resisted"]), 17, weight=W.W_700)]), pad=14))]),
        card(ft.Column(spacing=12, controls=[txt("Where it went", 16, weight=W.W_700)] + [ft.Column(spacing=5, controls=[ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
            txt(c, 14, weight=W.W_600), muted(f"{money0(v)} · {round(v / tot * 100)}%", 13)]), bar(v / tot)]) for c, v in cats] or [muted("Nothing recorded.")])),
        card(ft.Column(spacing=8, controls=[txt("Needs and wants", 16, weight=W.W_700), ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
            txt(f"Needs {money0(a['total_essential'])}", 13, C["green"]), txt(f"Wants {money0(a['total_wants'])}", 13, C["amber"])]),
            muted(f"Bills {money0(a['total_bills'])}", 13)]))])


# ================================================================================================ users
def users_page(x):
    root = x.root
    data = profiles.load(root)
    active = data["active"]

    def line(u):
        mark = "Active" if u["id"] == active else "Switch"
        return ft.Container(padding=ft.Padding(0, 9, 0, 9), content=ft.Row(spacing=12, controls=[
            ft.Container(width=40, height=40, border_radius=20, bgcolor=u["color"] or C["green"], alignment=ft.Alignment.CENTER, content=txt((u["name"] or "Me")[:1].upper(), 16, "white", W.W_700)),
            ft.Column(expand=True, spacing=1, controls=[txt(u["name"] or "Main user", 15, weight=W.W_600), muted(mark, 12)]),
            ft.IconButton(ft.Icons.EDIT_OUTLINED, icon_color=C["muted"], on_click=lambda e, u=u: x.user_sheet(u)),
            *( [] if u["id"] == active else [outline_btn("Switch", lambda e, u=u: x.switch_user(u["id"]))])]))

    return scroll_page(x, "Users", [muted("Each user has their own budget, tasks and food, kept apart.", 13), add_button("Add a user", lambda e: x.user_sheet(None)), list_card([line(u) for u in data["users"]])])


def user(x, u=None):
    new = u is None
    name = field("Name", u["name"] if u else "", autofocus=True)
    stt = dict(color=(u or {}).get("color") or profiles.next_color(profiles.users(x.root)))
    swatches = ft.Row(wrap=True, spacing=10, run_spacing=10)

    def paint():
        swatches.controls = [ft.Container(width=38, height=38, border_radius=19, bgcolor=c, on_click=lambda e, c=c: (stt.update(color=c), paint()),
                                          border=ft.Border.all(3, C["ink"]) if c == stt["color"] else None, alignment=ft.Alignment.CENTER,
                                          content=ft.Icon(ft.Icons.CHECK, color="white", size=18) if c == stt["color"] else None) for c in profiles.COLORS]
        host(swatches)

    def save(ev):
        if not (name.value or "").strip() and new:
            return
        if new:
            profiles.add(x.root, name.value, x.m.language, stt["color"])
            x.close()
            x.reload_user()
        else:
            profiles.rename(x.root, u["id"], name.value, stt["color"])
            x.close()
            x.refresh()

    def gone():
        x.snack("User removed" if profiles.remove(x.root, u["id"]) else "The active user can't be removed.")
        x.refresh()

    paint()
    ctrls = [title("Add a user" if new else "User", "A new user starts with their own set-up." if new else None), name, muted("Colour", 13, weight=W.W_600), swatches,
             primary("Add and switch" if new else "Save", save)]
    if not new and u["id"] != profiles.MAIN:
        ctrls.append(link("Remove", lambda ev: (x.close(), confirm(x, f"Remove {u['name'] or 'this user'}?", "Remove", gone, "Their data is kept in a folder, not deleted."))))
    x.sheet(ctrls)


# ================================================================================================ export
def export_csv(x):
    try:
        folder_ = os.path.join(x.folder, "exports")
        os.makedirs(folder_, exist_ok=True)
        path = os.path.join(folder_, f"daylo_new_entries_{datetime.now():%Y%m%d_%H%M}.csv")
        x.m.export_csv(path)
        x.snack("Saved: " + path)
    except Exception as err:  # noqa: BLE001
        x.snack(f"Could not export: {err}")


PAGES = dict(bill_groups=bill_groups_page, bills_manage=bills_page, purchases=purchases_page, projects=projects_page, folders=folders_page, budget=budget_page,
             limits=limits_page, presets=presets_page, year=year_page, users=users_page)
SHEETS = dict(bill_group=bill_group, bill=bill, purchase=purchase, project=project, folder=folder, income=income, preset=preset, user=user)
