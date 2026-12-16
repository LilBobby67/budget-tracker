"""Money: Spending, Bills, Wishlist, Savings, Stats."""
import flet as ft

import state as st
from theme import C, W, bar, card, hero, icon_tile, label, list_card, money, money0, muted, outline_btn, pills, \
    row_item, screen_header, segmented, txt

CAT_ICON = {"Food": ft.Icons.SHOPPING_BASKET_OUTLINED, "Transport": ft.Icons.DIRECTIONS_BUS_OUTLINED,
            "Health": ft.Icons.FAVORITE_BORDER, "Fun": ft.Icons.MOVIE_OUTLINED, "Shopping": ft.Icons.SHOPPING_BAG_OUTLINED,
            "Bills": ft.Icons.RECEIPT_LONG_OUTLINED, "Other": ft.Icons.MORE_HORIZ}
CAT_TONE = {"Food": "green", "Transport": "blue", "Health": "orange", "Fun": "amber", "Shopping": "amber", "Bills": "blue", "Other": "grey"}
TABS = ["Spending", "Bills", "Wishlist", "Savings", "Stats"]


def day_name(off: int) -> str:
    return {0: "Today", -1: "Yesterday"}.get(off, st.d(off).strftime("%a, %b %d").replace(" 0", " "))


def due_text(off: int, paid: bool) -> str:
    if paid:
        return "Paid " + st.d(off).strftime("%b %d").replace(" 0", " ")
    if off == 0:
        return "Due today"
    if off < 0:
        return f"Overdue by {-off} days"
    return f"Due {st.d(off).strftime('%b %d').replace(' 0', ' ')} · in {off} days"


def view(x):
    s = x.s
    head = screen_header("Money", right=ft.Container(
        on_click=lambda e: x.period_sheet(), padding=ft.Padding(14, 8, 14, 8), border_radius=20, bgcolor=C["card"],
        border=ft.Border.all(1, C["line"]), content=ft.Row(spacing=6, controls=[
            ft.Icon(ft.Icons.CALENDAR_MONTH_OUTLINED, size=16, color=C["green"]),
            txt("This period" if s["viewing"] == 0 else s["past"][s["viewing"]]["label"].split(" to ")[0], 13, weight=W.W_600)])))

    def pick(t):
        s["money_tab"] = t
        x.refresh()

    body = {"Spending": spending, "Bills": bills, "Wishlist": wishlist, "Savings": savings, "Stats": stats}[s["money_tab"]](x)
    return ft.Column(expand=True, spacing=12, controls=[
        head, pills(TABS, s["money_tab"], pick), ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=12, controls=body)])


# ---------------------------------------------------------------------------------------------- Spending
def past_banner(x):
    s = x.s
    if s["viewing"] == 0:
        return []

    def back(e):
        s["viewing"], s["unlocked"] = 0, False
        x.refresh()

    def unlock(e):
        s["unlocked"] = not s["unlocked"]
        x.snack("Editing unlocked. Changes to an old period are kept" if s["unlocked"] else "Locked again")
        x.refresh()

    return [card(ft.Column(spacing=8, controls=[
        ft.Row(spacing=8, controls=[ft.Icon(ft.Icons.HISTORY, size=18, color=C["orange"]),
                                    txt(f"Viewing {s['past'][s['viewing']]['label']}", 14, weight=W.W_700)]),
        muted("Read only. Unlock to fix a mistake in an old period." if not s["unlocked"] else "Unlocked: edits are allowed.", 12),
        ft.Row(spacing=10, controls=[ft.Container(expand=True, content=outline_btn("Unlock editing" if not s["unlocked"] else "Lock again", unlock)),
                                     ft.Container(expand=True, content=outline_btn("Back to now", back))])]), pad=14, radius=20,
        bg=C["warnbg"])]


def visible(s):
    q = s["query"].strip().lower()
    out = []
    for e in st.exps(s):
        if s["filter"] != "All" and (s["filter"] == "Need") != e["need"]:
            continue
        if s["project_filter"] is not None and e["project"] != s["project_filter"]:
            continue
        if q and q not in (e["name"] + " " + e["cat"] + " " + e["comment"]).lower():
            continue
        out.append(e)
    return out


def spending(x):
    s = x.s
    items = st.exps(s)
    if s["viewing"] == 0:
        spent, budget = st.spent_period(s), st.budget(s)
        over = spent > budget
        top = hero("Spent this period", money(spent), "Over budget" if over else "On track", spent / budget,
                   f"of {money0(budget)} budget", f"{money0(budget - spent)} left" if not over else f"{money0(spent - budget)} over", tag_warn=over)
    else:
        p = s["past"][s["viewing"]]
        spent = sum(e["amount"] for e in items)
        top = hero(p["label"], money(spent), "Closed", spent / p["income"], f"of {money0(p['income'])} income", f"{money0(p['income'] - spent)} kept")
    top.on_click = lambda e: x.breakdown_sheet()
    needs = sum(e["amount"] for e in items if e["need"])
    wants = sum(e["amount"] for e in items if not e["need"])

    def pick(f):
        s["filter"] = f
        x.refresh()

    def search(e):
        s["query"] = e.control.value
        x.refresh_list()

    q = ft.TextField(value=s["query"], hint_text="Search entries", prefix_icon=ft.Icons.SEARCH, border_radius=16, bgcolor=C["card"],
                     border_color=C["line"], color=C["ink"], hint_style=ft.TextStyle(color=C["muted"]), content_padding=ft.Padding(10, 10, 10, 10),
                     on_change=search)
    proj = []
    if s["projects"]:
        def pp(i):
            def f(e):
                s["project_filter"] = None if s["project_filter"] == i else i
                x.refresh()
            return f
        from theme import chip
        proj = [ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[
            chip(p["name"], s["project_filter"] == i, pp(i)) for i, p in enumerate(s["projects"])] + [
            chip("Manage projects", tap=lambda e: x.projects_sheet())])]
    x.list_box = ft.Column(spacing=12, controls=entries(x))
    return [*past_banner(x), top, ft.Row(spacing=10, controls=[
        card(ft.Column(spacing=2, controls=[muted("Needs"), txt(money(needs), 18, weight=W.W_700)]), pad=14, radius=20, expand=True),
        card(ft.Column(spacing=2, controls=[muted("Wants"), txt(money(wants), 18, weight=W.W_700)]), pad=14, radius=20, expand=True)]),
        q, pills(["All", "Need", "Want"], s["filter"], pick), *proj, x.list_box]


def entries(x):
    s = x.s
    rows = visible(s)
    out = []
    for off in sorted({e["day"] for e in rows}, reverse=True):
        day = [e for e in rows if e["day"] == off]
        out.append(label(day_name(off), money(sum(e["amount"] for e in day))))
        out.append(list_card([row_item(CAT_ICON[e["cat"]], CAT_TONE[e["cat"]], e["name"], entry_sub(s, e), money(-e["amount"]),
                                       on_tap=lambda ev, e=e: x.entry_sheet(e)) for e in day]))
    if not rows:
        out.append(muted("Nothing matches."))
    return out


def entry_sub(s, e):
    bits = [e["cat"], "Need" if e["need"] else "Want"]
    if e["project"] is not None and e["project"] < len(s["projects"]):
        bits.append(s["projects"][e["project"]]["name"])
    if e["orig"]:
        bits.append(e["orig"])
    return " · ".join(bits)


# ---------------------------------------------------------------------------------------------- Bills
def bills(x):
    s = x.s
    todo = sorted([b for b in s["bills"] if not b["paid"]], key=lambda b: b["due"])
    done = [b for b in s["bills"] if b["paid"]]
    total, left = sum(b["amount"] for b in s["bills"]), sum(b["amount"] for b in todo)

    def pay(b):
        b["paid"] = True
        s["expenses"].insert(0, st.ex(b["name"], b["amount"], "Bills", True, 0, "Recurring bill"))
        x.snack(f"{b['name']} paid and added to spending")
        x.refresh()

    def line(b):
        soon = b["due"] <= 3 and not b["paid"]
        right = ft.Container(
            on_click=(lambda e, b=b: pay(b)) if not b["paid"] else None, padding=ft.Padding(12, 6, 12, 6), border_radius=16,
            bgcolor=C["soft"] if not b["paid"] else None,
            content=txt("Mark paid" if not b["paid"] else "Paid", 12, C["green"] if not b["paid"] else C["muted"], W.W_700))
        return ft.Container(on_click=lambda e, b=b: x.bill_sheet(b), padding=ft.Padding(0, 9, 0, 9), content=ft.Row(spacing=12, controls=[
            icon_tile(ft.Icons.RECEIPT_LONG_OUTLINED, "orange" if soon else ("grey" if b["paid"] else "blue")),
            ft.Column(expand=True, spacing=1, controls=[txt(b["name"], 15, weight=W.W_600),
                                                        txt(due_text(b["due"], b["paid"]), 12, C["orange"] if soon else C["muted"]),
                                                        txt(f"{b['every']} · {b['group']}", 11, C["muted"])]),
            ft.Column(spacing=3, horizontal_alignment=ft.CrossAxisAlignment.END, controls=[txt(money(b["amount"]), 15, weight=W.W_600), right])]))

    return [card(ft.Column(spacing=8, controls=[
        ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
            muted("Still to pay this period"), txt(f"{sum(1 for b in todo if b['due'] <= 3)} due soon", 12, C["orange"], W.W_600)]),
        txt(money(left), 38, weight=W.W_800), bar(1 - left / total if total else 0, C["blue"]),
        ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[muted(f"{money(total - left)} paid"), muted(f"of {money(total)}")])]), pad=20, radius=26),
        ft.Row(spacing=10, controls=[ft.Container(expand=True, content=outline_btn("Add a bill", lambda e: x.bill_sheet(), ft.Icons.ADD)),
                                     ft.Container(expand=True, content=outline_btn("Groups", lambda e: x.groups_sheet(), ft.Icons.FOLDER_OUTLINED))]),
        label("Coming up", f"{len(todo)} bills"), list_card([line(b) for b in todo]) if todo else muted("All paid. Nice."),
        label("Paid", f"{len(done)} bills") if done else ft.Container(), list_card([line(b) for b in done]) if done else ft.Container()]


# ---------------------------------------------------------------------------------------------- Wishlist
def wishlist(x):
    s = x.s

    def line(w):
        ready = w["ready_in"] == 0
        status = ft.Container(padding=ft.Padding(10, 3, 10, 3), border_radius=14, bgcolor=C["soft"] if ready else C["warnbg"],
                              content=txt("Ready to decide" if ready else f"{w['ready_in']}h left", 12, C["green"] if ready else C["orange"], W.W_700))
        return ft.Container(on_click=lambda e, w=w: x.wish_sheet(w), padding=ft.Padding(0, 9, 0, 9), content=ft.Row(spacing=12, controls=[
            icon_tile(ft.Icons.FAVORITE_BORDER, "green" if ready else "amber"),
            ft.Column(expand=True, spacing=4, controls=[txt(w["name"], 15, weight=W.W_600), ft.Row(controls=[status])]),
            txt(money(w["price"]), 15, weight=W.W_600)]))

    return [card(ft.Column(spacing=6, controls=[
        ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
            muted("Kept in your pocket by waiting"), txt(f"{s['skipped']} skipped", 12, C["green"], W.W_700)]),
        txt(money(s["saved_by_waiting"]), 38, C["green"], W.W_800),
        muted("Things you wanted, waited on, and decided against.", 12)]), pad=20, radius=26),
        outline_btn("I want something: pause first", lambda e: x.wish_add_sheet(), ft.Icons.SHIELD_OUTLINED),
        outline_btn("I just resisted something", lambda e: x.resist_sheet(), ft.Icons.BACK_HAND_OUTLINED),
        label("Waiting", f"{len(s['wishes'])} items"),
        list_card([line(w) for w in s["wishes"]]) if s["wishes"] else muted("Nothing waiting.")]


# ---------------------------------------------------------------------------------------------- Savings
def months_to(goal, monthly):
    left = goal["target"] - goal["saved"]
    return 0 if left <= 0 else (None if monthly <= 0 else -(-left // monthly))


def savings(x):
    s = x.s
    total = sum(g["saved"] for g in s["goals"])
    first = s["goals"][0] if s["goals"] else None
    top = hero("Savings vault", money(total), f"+{money0(s['savings_plan'])} each period", (first["saved"] / first["target"]) if first else 0,
               f"Goal: {money0(first['target'])} {first['name'].lower()}" if first else "No goal yet",
               f"{round(first['saved'] / first['target'] * 100)}%" if first else "")

    def goal(g):
        return ft.Container(on_click=lambda e, g=g: x.goal_sheet(g), content=ft.Column(spacing=6, controls=[
            ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
                txt(g["name"], 14, weight=W.W_600), txt(f"{money0(g['saved'])} / {money0(g['target'])}", 14, weight=W.W_600)]),
            bar(g["saved"] / g["target"], C["green"] if g is first else C["blue"])]))

    proj = []
    if first:
        m = months_to(first, s["savings_plan"])
        when = "already there" if m == 0 else ("never at this pace" if m is None else st.d(int(m * 30)).strftime("around %b %Y"))
        proj = [card(ft.Column(spacing=6, controls=[
            txt("At this pace", 16, weight=W.W_700),
            muted(f"{money0(first['target'])} for {first['name'].lower()} is {when} if you keep saving {money0(s['savings_plan'])} a period."),
            outline_btn("Try another amount", lambda e: x.projection_sheet(first), ft.Icons.TUNE)]))]
    log = [row_item(ft.Icons.SAVINGS_OUTLINED, "green" if v > 0 else "orange", n, st.d(o).strftime("%b %d").replace(" 0", " "),
                    money(v, True)) for n, v, o in sorted(s["savings_log"], key=lambda r: -r[2])]
    return [top, card(ft.Column(spacing=14, controls=[label("Goals", "Add goal", lambda e: x.goal_add_sheet()), *[goal(g) for g in s["goals"]]])),
            ft.Row(spacing=10, controls=[ft.Container(expand=True, content=outline_btn("Deposit", lambda e: x.deposit_sheet(+1), ft.Icons.ADD)),
                                         ft.Container(expand=True, content=outline_btn("Withdraw", lambda e: x.deposit_sheet(-1), ft.Icons.REMOVE))]),
            *proj, label("History"), list_card(log)]


# ---------------------------------------------------------------------------------------------- Stats
def stats(x):
    s = x.s
    mode = s.setdefault("stats_mode", "Categories")

    def pick(v):
        s["stats_mode"] = v
        x.refresh()

    body = {"Categories": cats_view, "Trend": trend_view, "Projects": projects_view}[mode](x)
    return [segmented(["Categories", "Trend", "Projects"], mode, pick), *body]


def cats_view(x):
    s = x.s
    items = st.exps(s)
    by = {}
    for e in items:
        by[e["cat"]] = by.get(e["cat"], 0) + e["amount"]
    tot = sum(by.values()) or 1
    rows = []
    for c, v in sorted(by.items(), key=lambda kv: -kv[1]):
        rows.append(ft.Column(spacing=5, controls=[
            ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
                ft.Row(spacing=8, controls=[ft.Icon(CAT_ICON[c], size=16, color=C["green"]), txt(c, 14, weight=W.W_600)]),
                txt(f"{money(v)}  ·  {round(v / tot * 100)}%", 13, C["muted"])]),
            bar(v / tot, C["green"])]))
    week = [sum(e["amount"] for e in s["expenses"] if e["day"] == -k) for k in range(6, -1, -1)]
    mx = max(week) or 1
    days = [st.d(-k).strftime("%a")[0] for k in range(6, -1, -1)]
    bars = ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.END, height=130, controls=[
        ft.Column(spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.END, controls=[
            muted(f"{round(v)}" if v else "", 10),
            ft.Container(width=26, height=max(4, 90 * v / mx), border_radius=8, bgcolor=C["green"] if i == 6 else C["mint"]),
            muted(days[i], 12)]) for i, v in enumerate(week)])
    needs = sum(e["amount"] for e in items if e["need"])
    wants = sum(e["amount"] for e in items if not e["need"])
    split = ft.Row(spacing=2, controls=[
        ft.Container(expand=max(1, round(needs)), height=14, bgcolor=C["green"], border_radius=ft.BorderRadius.only(top_left=8, bottom_left=8)),
        ft.Container(expand=max(1, round(wants)), height=14, bgcolor=C["amber"], border_radius=ft.BorderRadius.only(top_right=8, bottom_right=8))])
    return [card(ft.Column(spacing=10, controls=[txt("Last 7 days", 16, weight=W.W_700), bars])) if s["viewing"] == 0 else ft.Container(),
            card(ft.Column(spacing=12, controls=[txt("Where it goes", 16, weight=W.W_700), *rows])),
            card(ft.Column(spacing=10, controls=[
                txt("Needs and wants", 16, weight=W.W_700), split,
                ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
                    txt(f"Needs {money(needs)}", 13, C["green"], W.W_600), txt(f"Wants {money(wants)}", 13, C["amber"], W.W_600)])]))]


def trend_view(x):
    s = x.s
    vals = s["trend"] + [st.spent_period(s)]
    names = [st.d(-30 * (len(vals) - 1 - i)).strftime("%b") for i in range(len(vals))]
    mx = max(vals)
    bars = ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.END, height=170, controls=[
        ft.Column(spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.END, controls=[
            muted(money0(v), 11), ft.Container(width=34, height=max(6, 120 * v / mx), border_radius=10,
                                               bgcolor=C["green"] if i == len(vals) - 1 else C["mint"]), muted(names[i], 12)]) for i, v in enumerate(vals)])
    avg = sum(s["trend"]) / len(s["trend"])
    cur = vals[-1]
    return [card(ft.Column(spacing=10, controls=[txt("Spending by period", 16, weight=W.W_700), bars])),
            card(ft.Column(spacing=4, controls=[txt("Compared with your usual", 16, weight=W.W_700),
                                                muted(f"Past periods average {money0(avg)}. This one is at {money0(cur)} so far, "
                                                      f"{money0(abs(cur - avg))} {'above' if cur > avg else 'below'} that.")]))]


def projects_view(x):
    s = x.s
    rows = []
    for i, p in enumerate(s["projects"]):
        items = [e for e in s["expenses"] if e["project"] == i]
        rows.append(row_item(ft.Icons.FOLDER_OUTLINED, "amber", p["name"], f"{len(items)} purchases", money(sum(e["amount"] for e in items)),
                             on_tap=lambda ev, i=i: x.project_view_sheet(i)))
    return [list_card(rows) if rows else muted("No projects yet."), outline_btn("New project", lambda e: x.projects_sheet(), ft.Icons.ADD)]
