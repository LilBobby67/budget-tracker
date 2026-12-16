"""The screens, drawn from the real data. `x` is the controller from dn_app (x.m budget data, x.n food data)."""
import calendar
from datetime import date, timedelta

import flet as ft

import dn_theme as theme
import profiles
from dn_theme import C, W, bar, card, check, hero, icon_tile, label, list_card, money, money0, muted, outline_btn, pills, \
    primary, row_item, screen_header, segmented, txt

CAT_ICON = {"Food": ft.Icons.SHOPPING_BASKET_OUTLINED, "Transport": ft.Icons.DIRECTIONS_BUS_OUTLINED, "Health": ft.Icons.FAVORITE_BORDER,
            "Medicine": ft.Icons.MEDICAL_SERVICES_OUTLINED, "Entertainment": ft.Icons.MOVIE_OUTLINED, "Gaming": ft.Icons.SPORTS_ESPORTS_OUTLINED,
            "Shopping": ft.Icons.SHOPPING_BAG_OUTLINED, "Housing": ft.Icons.HOME_OUTLINED, "Utilities": ft.Icons.BOLT_OUTLINED,
            "Subscriptions": ft.Icons.SUBSCRIPTIONS_OUTLINED, "Education": ft.Icons.SCHOOL_OUTLINED, "Alcohol": ft.Icons.LOCAL_BAR_OUTLINED,
            "Addictions": ft.Icons.SMOKING_ROOMS_OUTLINED, "Tasks": ft.Icons.CHECKLIST, "Other": ft.Icons.MORE_HORIZ}
CAT_TONE = {"Food": "green", "Transport": "blue", "Health": "orange", "Medicine": "orange", "Entertainment": "amber", "Gaming": "amber",
            "Shopping": "amber", "Housing": "blue", "Utilities": "blue", "Subscriptions": "blue"}
MEALS = ["breakfast", "lunch", "dinner", "snack"]
MOODS = ["😞", "😕", "😐", "🙂", "😄"]


def iso(d: date) -> str:
    return d.isoformat()


def parse(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def when(d) -> str:
    d = d if isinstance(d, date) else parse(d)
    if d is None:
        return ""
    off = (d - date.today()).days
    return {0: "Today", 1: "Tomorrow", -1: "Yesterday"}.get(off, d.strftime("%a, %b %d").replace(" 0", " "))


def asked(x, label_):
    """The way into everything not redrawn yet."""
    return card(ft.Column(spacing=8, controls=[txt(label_, 15, weight=W.W_700), muted("This part is still the classic screen for now.", 12),
                                                outline_btn("Open the full classic app", lambda e: x.open_classic(), ft.Icons.OPEN_IN_NEW)]))


# ------------------------------------------------------------------------------------------------ Today
def today(x):
    m, n = x.m, x.n
    ds = m.calculate_daily_budget()
    s = m.compute_summary()
    has_income = s["effective_income"] > 0
    daily = ds["daily_budget"]
    share = ds["daily_start"] or 0.0
    over = has_income and daily < 0
    frac = (ds["spent_today"] / share) if share > 0 else 0
    tag, tagbg, tagfg = ("Over today", C["warnbg"], C["orange"]) if over else ("On track", C["mint"], C["ink"] if x.prefs["dark"] else C["hero"])
    if not has_income:
        tag, tagbg, tagfg = ("Set your salary", C["warnbg"], C["orange"])
    top = card(ft.Column(spacing=8, controls=[
        ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
            txt("Left to spend today", 15, C["herosub"]),
            ft.Container(content=txt(tag, 13, tagfg, W.W_600), bgcolor=tagbg, padding=ft.Padding(12, 5, 12, 5), border_radius=20)]),
        ft.Row(vertical_alignment=ft.CrossAxisAlignment.END, spacing=8, controls=[
            txt(money(daily) if has_income else "—", 46, C["herotext"], W.W_800),
            ft.Container(padding=ft.Padding(0, 0, 0, 8), content=txt(f"of {money(share)}" if has_income else "", 15, C["herosub"]))]),
        ft.ProgressBar(value=min(1, max(0, frac)), color=C["mint"], bgcolor="#33FFFFFF", bar_height=8, border_radius=8),
        ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
            txt(f"{ds['days_left']} days to payday", 13, C["herosub"]), txt(f"{money0(s['total_spent'])} spent", 14, C["herosub"])])]),
        pad=22, radius=28, bg=C["hero"], on_click=lambda e: x.go_money("Spending"))
    due = [e for e in m.entries if e.get("type") == "Monthly Bill" and not e.get("paid")]

    def tile(name, value, go):
        return card(ft.Column(spacing=2, controls=[muted(name), txt(value, 17, weight=W.W_700, no_wrap=True)]), pad=14, radius=20, expand=True, on_click=go)

    stats_row = ft.Row(spacing=10, controls=[
        tile("Savings", money0(s["savings_balance"]), lambda e: x.go_money("Savings")),
        tile("Bills due", f"{money0(sum(float(e.get('price', 0)) for e in due))}", lambda e: x.go_money("Bills")),
        tile("Wants", money0(s["wants_spent"]), lambda e: x.go_money("Spending"))])
    open_tasks, _ = m.todo_sections()
    todays = [t for t in open_tasks if (parse(t.get("due_date")) or date.max) <= date.today()][:4] or open_tasks[:3]
    tasks = card(ft.Column(spacing=2, controls=[
        label("Up next", "All tasks", lambda e: x.go(2)), *([task_row(x, t) for t in todays] or [muted("Nothing planned. Add a task with the + button.")])]),
        pad=ft.Padding(18, 14, 18, 8))
    blocks = [top, stats_row, tasks]
    if n.enabled:
        day = iso(date.today())
        tot = n.totals(day)
        goal = int(n.data["targets"].get("kcal") or 0)
        pgoal = int(n.data["targets"].get("protein") or 0)
        blocks.append(card(ft.Column(spacing=10, controls=[
            ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
                txt("Food", 18, weight=W.W_700),
                ft.Text(spans=[ft.TextSpan(f"{round(tot['kcal']):,}", ft.TextStyle(size=16, weight=W.W_700, color=C["ink"])),
                               ft.TextSpan(f" / {goal:,} kcal" if goal else " kcal", ft.TextStyle(size=14, color=C["muted"]))])]),
            ft.Row(spacing=14, controls=[
                ft.Column(expand=True, spacing=4, controls=[muted("Calories", 12), bar(tot["kcal"] / goal if goal else 0, C["green"], 7)]),
                ft.Column(expand=True, spacing=4, controls=[muted(f"Protein {round(tot['protein'])}" + (f" / {pgoal} g" if pgoal else " g"), 12),
                                                            bar(tot["protein"] / pgoal if pgoal else 0, C["blue"], 7)])])]),
            on_click=lambda e: x.go(3)))
    head = ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
        ft.Column(spacing=0, controls=[muted(date.today().strftime("%A, %b %d").replace(" 0", " "), 14), txt("Today", 30, weight=W.W_800)]),
        ft.Container(width=44, height=44, border_radius=22, bgcolor=C["green"], alignment=ft.Alignment.CENTER, on_click=lambda e: x.go_page("settings"),
                     content=ft.Icon(ft.Icons.SETTINGS_OUTLINED, size=22, color=C["onaccent"]))])
    return ft.Column(expand=True, spacing=12, controls=[head, ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=12, controls=blocks)])


# ------------------------------------------------------------------------------------------------ Money
TABS = ["Spending", "Bills", "Wishlist", "Savings", "Stats"]


def money_view(x):
    p = x.prefs
    head = screen_header("Money", right=ft.Container(
        on_click=lambda e: x.open_classic(), padding=ft.Padding(14, 8, 14, 8), border_radius=20, bgcolor=C["card"], border=ft.Border.all(1, C["line"]),
        content=ft.Row(spacing=6, controls=[ft.Icon(ft.Icons.CALENDAR_MONTH_OUTLINED, size=16, color=C["green"]),
                                            txt(x.m.format_period(compact=True), 13, weight=W.W_600)])))

    def pick(t):
        p["money_tab"] = t
        x.refresh()

    body = {"Spending": spending, "Bills": bills, "Wishlist": wishlist, "Savings": savings, "Stats": stats}[p["money_tab"]](x)
    return ft.Column(expand=True, spacing=12, controls=[head, pills(TABS, p["money_tab"], pick),
                                                        ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=12, controls=body)])


def spending(x):
    m, p = x.m, x.prefs
    s = m.compute_summary()
    spent, inc = s["total_spent"], s["effective_income"]
    over = inc > 0 and spent > inc
    top = hero("Spent this period", money(spent), "Over income" if over else "On track", spent / inc if inc else 0,
               f"of {money0(inc)} income", f"{money0(inc - spent)} left" if not over else f"{money0(spent - inc)} over", tag_warn=over)
    query = ft.TextField(value=p["query"], hint_text="Search entries", prefix_icon=ft.Icons.SEARCH, border_radius=16, bgcolor=C["card"],
                         border_color=C["line"], color=C["ink"], hint_style=ft.TextStyle(color=C["muted"]), content_padding=ft.Padding(10, 10, 10, 10),
                         on_change=lambda e: (p.update(query=e.control.value), x.refresh_list()))

    def pick(f):
        p["filter"] = f
        x.refresh()

    x.list_box = ft.Column(spacing=12, controls=entries(x))
    lock = [ft.Container(padding=10, border_radius=14, bgcolor=C["warnbg"], content=txt("You are looking at an old period. Open the classic app to edit it.", 12, C["orange"]))] if m.view_mode else []
    return [top, ft.Row(spacing=10, controls=[
        card(ft.Column(spacing=2, controls=[muted("Needs"), txt(money(s["needs_spent"]), 18, weight=W.W_700)]), pad=14, radius=20, expand=True),
        card(ft.Column(spacing=2, controls=[muted("Wants"), txt(money(s["wants_spent"]), 18, weight=W.W_700)]), pad=14, radius=20, expand=True)]),
        *lock, query, pills(["All", "Need", "Want"], p["filter"], pick), x.list_box]


def visible_entries(x):
    p = x.prefs
    q = p["query"].strip().lower()
    out = []
    for e in x.m.entries:
        if e.get("type") == "Monthly Bill":
            continue
        want = e.get("necessity") == "Unnecessary"
        if p["filter"] != "All" and (p["filter"] == "Want") != want:
            continue
        if q and q not in (str(e.get("description", "")) + " " + str(e.get("category", "")) + " " + str(e.get("comment", ""))).lower():
            continue
        out.append(e)
    return out


def entries(x):
    rows = visible_entries(x)
    out = []
    for dt in sorted({str(e.get("date", ""))[:10] for e in rows}, reverse=True):
        day = [e for e in rows if str(e.get("date", ""))[:10] == dt]
        out.append(label(when(dt), money(sum(float(e.get("price", 0)) for e in day))))
        out.append(list_card([row_item(CAT_ICON.get(e.get("category"), ft.Icons.MORE_HORIZ), CAT_TONE.get(e.get("category"), "grey"),
                                       e.get("description", ""), f"{e.get('category', '')} · {'Want' if e.get('necessity') == 'Unnecessary' else 'Need'}",
                                       money(-float(e.get("price", 0))), on_tap=lambda ev, e=e: x.entry_sheet(e)) for e in day]))
    if not rows:
        out.append(muted("Nothing here yet. Add something with the + button."))
    return out


def bills(x):
    m = x.m
    rows = sorted([e for e in m.entries if e.get("type") == "Monthly Bill"], key=lambda e: (bool(e.get("paid")), str(e.get("date", ""))))
    total = sum(float(e.get("price", 0)) for e in rows)
    left = sum(float(e.get("price", 0)) for e in rows if not e.get("paid"))

    def flip(e_):
        m.toggle_recurring_entry_paid(e_["id"])
        x.refresh()

    def line(e):
        paid = bool(e.get("paid"))
        d = parse(e.get("date"))
        soon = (not paid) and d is not None and (d - date.today()).days <= 3
        return ft.Container(padding=ft.Padding(0, 9, 0, 9), content=ft.Row(spacing=12, controls=[
            icon_tile(ft.Icons.RECEIPT_LONG_OUTLINED, "orange" if soon else ("grey" if paid else "blue")),
            ft.Column(expand=True, spacing=1, controls=[txt(e.get("description", ""), 15, weight=W.W_600), txt(("Paid " if paid else "Due ") + when(d), 12, C["orange"] if soon else C["muted"])]),
            ft.Column(spacing=3, horizontal_alignment=ft.CrossAxisAlignment.END, controls=[
                txt(money(float(e.get("price", 0))), 15, weight=W.W_600),
                ft.Container(on_click=lambda ev, e=e: flip(e), padding=ft.Padding(12, 6, 12, 6), border_radius=16, bgcolor=C["soft"] if not paid else None,
                             content=txt("Paid" if paid else "Mark paid", 12, C["green"] if not paid else C["muted"], W.W_700))])]))

    todo, done = [e for e in rows if not e.get("paid")], [e for e in rows if e.get("paid")]
    return [card(ft.Column(spacing=8, controls=[
        ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[muted("Still to pay this period"), txt(f"{len(todo)} to go", 12, C["orange"], W.W_600)]),
        txt(money(left), 38, weight=W.W_800), bar(1 - left / total if total else 0, C["blue"]),
        ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[muted(f"{money(total - left)} paid"), muted(f"of {money(total)}")])]), pad=20, radius=26),
        label("Coming up", f"{len(todo)} bills"), list_card([line(e) for e in todo]) if todo else muted("All paid. Nice."),
        label("Paid", f"{len(done)} bills") if done else ft.Container(), list_card([line(e) for e in done]) if done else ft.Container(),
        outline_btn("Manage recurring bills", lambda e: x.go_page("bills_manage"), ft.Icons.EVENT_REPEAT)]


def wishlist(x):
    m = x.m
    saved = sum(float(r.get("price", 0)) for r in m.resisted)

    def line(w):
        h = x.wish_hours_left(w)
        status = ft.Container(padding=ft.Padding(10, 3, 10, 3), border_radius=14, bgcolor=C["soft"] if h == 0 else C["warnbg"],
                              content=txt("Ready to decide" if h == 0 else f"{h}h left", 12, C["green"] if h == 0 else C["orange"], W.W_700))
        return ft.Container(on_click=lambda e, w=w: x.wish_sheet(w), padding=ft.Padding(0, 9, 0, 9), content=ft.Row(spacing=12, controls=[
            icon_tile(ft.Icons.FAVORITE_BORDER, "green" if h == 0 else "amber"),
            ft.Column(expand=True, spacing=4, controls=[txt(w.get("description", ""), 15, weight=W.W_600), ft.Row(controls=[status])]),
            txt(money(float(w.get("price", 0))), 15, weight=W.W_600)]))

    return [card(ft.Column(spacing=6, controls=[
        ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[muted("Kept in your pocket by waiting"), txt(f"{len(m.resisted)} skipped", 12, C["green"], W.W_700)]),
        txt(money(saved), 38, C["green"], W.W_800), muted("Things you wanted, waited on, and decided against.", 12)]), pad=20, radius=26),
        outline_btn("I want something: pause first", lambda e: x.wish_add_sheet(), ft.Icons.SHIELD_OUTLINED),
        label("Waiting", f"{len(m.wishlist)} items"), list_card([line(w) for w in m.wishlist]) if m.wishlist else muted("Nothing waiting.")]


def savings(x):
    m = x.m
    bal = m.get_savings_balance()
    goal = float(getattr(m, "savings_goal", 0) or 0)
    top = hero("Savings vault", money(bal), "Carries over every period", (bal / goal) if goal else 0,
               f"Goal: {money0(goal)}" if goal else "No goal set", f"{round(bal / goal * 100)}%" if goal else "")
    log = [row_item(ft.Icons.SAVINGS_OUTLINED, "green" if e.get("type") == "deposit" else "orange",
                    "Deposit" if e.get("type") == "deposit" else "Withdrawal", (str(e.get("note") or "") or when(e.get("date"))),
                    money(float(e.get("amount", 0)) * (1 if e.get("type") == "deposit" else -1), True))
           for e in sorted(m.savings_entries, key=lambda e: str(e.get("date", "")), reverse=True)[:12]]
    return [top, ft.Row(spacing=10, controls=[
        ft.Container(expand=True, content=outline_btn("Deposit", lambda e: x.savings_sheet("deposit"), ft.Icons.ADD)),
        ft.Container(expand=True, content=outline_btn("Withdraw", lambda e: x.savings_sheet("withdraw"), ft.Icons.REMOVE))]),
        label("History"), list_card(log) if log else muted("No savings yet."),
        outline_btn("Goal and planned purchases", lambda e: x.go_page("purchases"), ft.Icons.FLAG_OUTLINED)]


def stats(x):
    m = x.m
    s = m.compute_summary()
    by = sorted(s["category_totals"].items(), key=lambda kv: -kv[1])
    tot = sum(v for _, v in by) or 1
    rows = [ft.Column(spacing=5, controls=[ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
        ft.Row(spacing=8, controls=[ft.Icon(CAT_ICON.get(c, ft.Icons.MORE_HORIZ), size=16, color=C["green"]), txt(c, 14, weight=W.W_600)]),
        txt(f"{money(v)}  ·  {round(v / tot * 100)}%", 13, C["muted"])]), bar(v / tot)]) for c, v in by[:10]]
    days = [date.today() - timedelta(days=k) for k in range(6, -1, -1)]
    vals = [sum(float(e.get("price", 0)) for e in m.entries if e.get("type") != "Monthly Bill" and str(e.get("date", ""))[:10] == iso(d)) for d in days]
    mx = max(vals) or 1
    bars = ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.END, height=130, controls=[
        ft.Column(spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.END, controls=[
            muted(f"{round(v)}" if v else "", 10), ft.Container(width=26, height=max(4, 90 * v / mx), border_radius=8, bgcolor=C["green"] if i == 6 else C["mint"]),
            muted(days[i].strftime("%a")[0], 12)]) for i, v in enumerate(vals)])
    needs, wants = s["needs_spent"], s["wants_spent"]
    split = ft.Row(spacing=2, controls=[
        ft.Container(expand=max(1, round(needs)), height=14, bgcolor=C["green"], border_radius=ft.BorderRadius.only(top_left=8, bottom_left=8)),
        ft.Container(expand=max(1, round(wants)), height=14, bgcolor=C["amber"], border_radius=ft.BorderRadius.only(top_right=8, bottom_right=8))])
    return [card(ft.Column(spacing=10, controls=[txt("Last 7 days", 16, weight=W.W_700), bars])),
            card(ft.Column(spacing=12, controls=[txt("Where it goes", 16, weight=W.W_700), *(rows or [muted("No spending yet.")])])),
            card(ft.Column(spacing=10, controls=[txt("Needs and wants", 16, weight=W.W_700), split, ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
                txt(f"Needs {money(needs)}", 13, C["green"], W.W_600), txt(f"Wants {money(wants)}", 13, C["amber"], W.W_600)])])),
            outline_btn("Yearly statistics", lambda e: x.go_page("year"), ft.Icons.INSIGHTS), outline_btn("Projects", lambda e: x.go_page("projects"), ft.Icons.FOLDER_OUTLINED),
            outline_btn("Category limits", lambda e: x.go_page("limits"), ft.Icons.SPEED)]


# ------------------------------------------------------------------------------------------------ Tasks
def span(t):
    a, b = parse(t.get("start_date")), parse(t.get("due_date"))
    if a and b and a > b:
        a = b
    return a, b


def task_row(x, t):
    m = x.m
    done = bool(t.get("done"))
    a, b = span(t)
    if done:
        title = ft.Text(t.get("title", ""), size=15, color=C["muted"], style=ft.TextStyle(decoration=ft.TextDecoration.LINE_THROUGH, color=C["muted"], size=15))
        sub = []
    else:
        title = txt(t.get("title", ""), 15, weight=W.W_500)
        late = b is not None and b < date.today()
        subs = t.get("subtasks") or []
        bits = [f"{when(a)} to {when(b)}" if a and b and a != b else (when(b) if b and b != date.today() else ""), t.get("notify_time") and f"at {t['notify_time']}",
                money(float(t["amount"])) if float(t.get("amount") or 0) else "", t.get("note", ""),
                f"{sum(1 for s_ in subs if s_.get('done'))}/{len(subs)} steps" if subs else ""]
        note = " · ".join(str(i) for i in bits if i)
        paying = float(t.get("amount") or 0) > 0
        sub = [txt(note, 12, C["orange"] if (late or paying) else C["muted"], W.W_500 if (late or paying) else None)] if note else []

    def flip(e):
        m.toggle_todo(t["id"])
        x.refresh()

    return ft.Container(padding=ft.Padding(0, 8, 0, 8), on_click=lambda e: x.task_sheet(t), content=ft.Row(spacing=14, controls=[
        check(done, flip), ft.Column(expand=True, spacing=1, controls=[title, *sub])]))


def tasks_view(x):
    p = x.prefs

    def pick(v):
        p["tasks_tab"] = v
        x.refresh()

    open_, _ = x.m.todo_sections()
    body = list_view(x) if p["tasks_tab"] == "List" else calendar_view(x)
    return ft.Column(expand=True, spacing=12, controls=[screen_header("Tasks", f"{len(open_)} open"), segmented(["List", "Calendar"], p["tasks_tab"], pick),
                                                        ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=12, controls=body)])


def list_view(x):
    p = x.prefs
    open_, done = x.m.todo_sections()

    def pick(f):
        p["task_filter"] = f
        x.refresh()

    pool = open_ if p["task_filter"] == "Open" else (done if p["task_filter"] == "Done" else open_ + done)
    out = [pills(["Open", "Done", "All"], p["task_filter"], pick)]
    if x.m.todo_folders:
        if p.get("task_folder", "All") not in ["All", *x.m.todo_folders]:
            p["task_folder"] = "All"

        def pick_folder(f):
            p["task_folder"] = f
            x.refresh()
        out.append(pills(["All", *x.m.todo_folders], p.get("task_folder", "All"), pick_folder))
        if p.get("task_folder", "All") != "All":
            pool = [t for t in pool if t.get("folder") == p["task_folder"]]
    undated = [t for t in pool if not parse(t.get("due_date"))]
    late = [t for t in pool if parse(t.get("due_date")) and parse(t["due_date"]) < date.today() and not t.get("done")]
    if late:
        out += [label("Overdue", f"{len(late)}"), card(ft.Column(spacing=0, controls=[task_row(x, t) for t in late]), pad=ft.Padding(16, 6, 16, 6))]
    rest = [t for t in pool if t not in late and t not in undated]
    for dt in sorted({parse(t["due_date"]) for t in rest}):
        day = [t for t in rest if parse(t["due_date"]) == dt]
        out += [label(when(dt)), card(ft.Column(spacing=0, controls=[task_row(x, t) for t in day]), pad=ft.Padding(16, 6, 16, 6))]
    if undated:
        out += [label("No date"), card(ft.Column(spacing=0, controls=[task_row(x, t) for t in undated]), pad=ft.Padding(16, 6, 16, 6))]
    if not pool:
        out.append(muted("Nothing here."))
    out.append(outline_btn("Task folders", lambda e: x.go_page("folders"), ft.Icons.FOLDER_OUTLINED))
    return out


def calendar_view(x):
    p, m = x.prefs, x.m
    first = p["cal_month"]
    weeks = calendar.Calendar(0).monthdatescalendar(first.year, first.month)
    today_ = date.today()
    all_tasks = m.todo_tasks

    def step(n):
        k = first.month - 1 + n
        p["cal_month"] = first.replace(year=first.year + k // 12, month=k % 12 + 1, day=1)
        x.refresh()

    def covers(t, day):
        a, b = span(t)
        a = a or b
        return a is not None and a <= day <= (b or a)

    def multi(t):
        a, b = span(t)
        return a is not None and b is not None and a < b

    palette = [C["green"], C["blue"], C["amber"]]
    LANE, TOP = 17, 40

    def cell(day, height, last_col):
        mine = [t for t in all_tasks if covers(t, day) and not multi(t)]
        sel, is_today, inside = day == p["cal_day"], day == today_, day.month == first.month
        weekend = day.weekday() >= 5

        def tap(e):
            p["cal_day"] = day
            x.refresh()

        label_ = f"{day.strftime('%b')} 1" if day.day == 1 else str(day.day)
        num = ft.Container(height=24, width=24 if day.day != 1 else 40, border_radius=12, alignment=ft.Alignment.CENTER, bgcolor=C["green"] if sel else None,
                           border=ft.Border.all(1.6, C["green"]) if is_today and not sel else None,
                           content=txt(label_, 12 if day.day == 1 else 13, C["onaccent"] if sel else (C["ink"] if inside else C["muted"]),
                                       W.W_800 if (is_today or sel or day.day == 1) else W.W_500))
        dots = ft.Row(alignment=ft.MainAxisAlignment.CENTER, spacing=2, height=6, controls=[
            ft.Container(width=5, height=5, border_radius=3, bgcolor=C["green"] if not t.get("done") else C["line"]) for t in mine[:3]])
        return ft.Container(expand=True, height=height, on_click=tap, alignment=ft.Alignment.TOP_CENTER, padding=ft.Padding(0, 3, 0, 0),
                            bgcolor=ft.Colors.with_opacity(0.55, C["track"]) if not inside else (ft.Colors.with_opacity(0.3, C["track"]) if weekend else C["card"]),
                            border=ft.Border(right=ft.BorderSide(0 if last_col else 1, C["line"]), bottom=ft.BorderSide(1, C["line"])),
                            content=ft.Column(spacing=3, horizontal_alignment=ft.CrossAxisAlignment.CENTER, controls=[num, dots]))

    def week_block(w):
        w0, w6 = w[0], w[6]
        spans = []
        for i, t in enumerate(all_tasks):
            if not multi(t):
                continue
            a_, b_ = span(t)
            if b_ < w0 or a_ > w6:
                continue
            spans.append((max((a_ - w0).days, 0), min((b_ - w0).days, 6), a_ >= w0, b_ <= w6, t, i))
        spans.sort(key=lambda sp: (sp[0], -sp[1]))
        lanes = []
        for sp in spans:
            for lane in lanes:
                if lane[-1][1] < sp[0]:
                    lane.append(sp)
                    break
            else:
                lanes.append([sp])
        lanes = lanes[:3]
        height = max(56, TOP + len(lanes) * LANE + 6)
        base = ft.Row(spacing=0, controls=[cell(d, height, k == 6) for k, d in enumerate(w)])
        bars_ = []
        for lane in lanes:
            segs, cur = [], 0
            for c0, c1, starts, ends, t, i in lane:
                if c0 > cur:
                    segs.append(ft.Container(expand=c0 - cur))
                colr = C["line"] if t.get("done") else (C["orange"] if span(t)[1] < today_ else palette[i % 3])
                segs.append(ft.Container(
                    expand=c1 - c0 + 1, height=LANE - 3, bgcolor=colr, on_click=lambda e, t=t: x.task_sheet(t),
                    margin=ft.Margin(3 if starts else 0, 0, 3 if ends else 0, 0), padding=ft.Padding(6 if starts else 0, 0, 0, 0),
                    border_radius=ft.BorderRadius.only(top_left=7 if starts else 0, bottom_left=7 if starts else 0, top_right=7 if ends else 0, bottom_right=7 if ends else 0),
                    alignment=ft.Alignment.CENTER_LEFT,
                    content=ft.Text(t.get("title", "") if (starts or c0 == 0) else "", size=10, color=C["muted"] if t.get("done") else "white", no_wrap=True,
                                    max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)))
                cur = c1 + 1
            if cur < 7:
                segs.append(ft.Container(expand=7 - cur))
            bars_.append(ft.Row(spacing=0, controls=segs))
        return ft.Container(height=height, content=ft.Stack(controls=[base, ft.Container(padding=ft.Padding(0, TOP, 0, 0), content=ft.Column(spacing=3, controls=bars_))]))

    head = ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.CENTER, controls=[
        txt(first.strftime("%B %Y"), 17, weight=W.W_700),
        ft.Row(spacing=0, controls=[
            ft.TextButton("Today", style=ft.ButtonStyle(color=C["green"], padding=ft.Padding(6, 0, 6, 0)),
                          on_click=lambda e: (p.update(cal_month=today_.replace(day=1), cal_day=today_), x.refresh())),
            ft.IconButton(ft.Icons.CHEVRON_LEFT, icon_size=22, icon_color=C["ink"], on_click=lambda e: step(-1)),
            ft.IconButton(ft.Icons.CHEVRON_RIGHT, icon_size=22, icon_color=C["ink"], on_click=lambda e: step(1))])])
    names = ft.Row(spacing=0, controls=[ft.Container(expand=True, alignment=ft.Alignment.CENTER, padding=ft.Padding(0, 6, 0, 6),
                                                     content=muted(n_, 12, weight=W.W_700 if i < 5 else W.W_500)) for i, n_ in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])])
    grid = ft.Container(border=ft.Border.all(1, C["line"]), border_radius=16, clip_behavior=ft.ClipBehavior.HARD_EDGE, content=ft.Column(spacing=0, controls=[
        ft.Container(bgcolor=ft.Colors.with_opacity(0.5, C["track"]), content=names, border=ft.Border(bottom=ft.BorderSide(1, C["line"]))),
        *[week_block(w) for w in weeks]]))
    day = p["cal_day"]
    mine = [t for t in all_tasks if covers(t, day)]
    nm = day.strftime("%A, %b %d").replace(" 0", " ")
    return [card(ft.Column(spacing=8, controls=[head, grid]), pad=12), label(nm, "Add here", lambda e: x.add_sheet(1, day=day)),
            card(ft.Column(spacing=0, controls=[task_row(x, t) for t in mine]), pad=ft.Padding(16, 6, 16, 6)) if mine else muted("Free day.")]


# ------------------------------------------------------------------------------------------------ Food
def food_view(x):
    n = x.n
    p = x.prefs
    if not n.enabled:
        return ft.Column(expand=True, spacing=12, controls=[screen_header("Food", "Switched off"), card(ft.Column(spacing=10, controls=[
            txt("Log what you eat", 18, weight=W.W_700), muted("Calories, protein, water, recipes and weight, if you want them."),
            primary("Turn on the Food section", lambda e: (n.set_enabled(True), x.refresh()))]))])

    def pick(v):
        p["food_tab"] = v
        x.refresh()

    body = food_today(x) if p["food_tab"] == "Today" else food_more(x)
    return ft.Column(expand=True, spacing=12, controls=[screen_header("Food", when(date.today())), segmented(["Today", "More"], p["food_tab"], pick),
                                                        ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=12, controls=body)])


def food_today(x):
    n = x.n
    day = iso(date.today())
    tot = n.totals(day)
    kcal, goal = round(tot["kcal"]), int(n.data["targets"].get("kcal") or 0)
    pgoal = int(n.data["targets"].get("protein") or 0)
    ring = ft.Stack(width=120, height=120, controls=[
        ft.ProgressRing(value=min(1, kcal / goal) if goal else 0, width=120, height=120, stroke_width=11, color=C["green"] if not goal or kcal <= goal else C["orange"], bgcolor=C["track"]),
        ft.Container(width=120, height=120, alignment=ft.Alignment.CENTER, content=ft.Column(spacing=0, alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                                                                                 controls=[txt(f"{kcal:,}", 24, weight=W.W_800), muted(f"of {goal:,}" if goal else "kcal", 12)]))])

    def macro(name, val, g, colr):
        return ft.Column(expand=True, spacing=4, controls=[ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[muted(name, 12), txt(f"{round(val)}" + (f"/{g}" if g else ""), 12, weight=W.W_600)]),
                                                           bar(val / g if g else 0, colr, 7)])

    top = card(ft.Row(spacing=18, controls=[ring, ft.Column(expand=True, spacing=14, controls=[macro("Protein g", tot["protein"], pgoal, C["blue"]),
                                                                                          macro("Carbs g", tot["carbs"], int(n.data["targets"].get("carbs") or 0), C["amber"])])]), pad=18, radius=26)
    blocks = [top, outline_btn("Add food", lambda e: x.food_sheet("snack"), ft.Icons.ADD)]
    for meal in MEALS:
        items = [e for e in n.entries(day) if e.get("meal") == meal]
        blocks.append(label(meal.capitalize(), f"{round(sum(e.get('kcal', 0) for e in items))} kcal · Add" if items else "Add", lambda ev, meal=meal: x.food_sheet(meal)))
        if items:
            blocks.append(list_card([row_item(ft.Icons.RESTAURANT, "green", e.get("name", ""), f"{round(e.get('grams') or 0)} g · {round(e.get('protein', 0))} g protein",
                                              f"{round(e.get('kcal', 0))} kcal", on_tap=lambda ev, e=e: x.meal_sheet(day, e)) for e in items]))
    ml = n.water(day)
    wgoal = int(n.data["targets"].get("water") or 2000)
    blocks.append(card(ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
        ft.Column(spacing=2, controls=[txt("Water", 16, weight=W.W_700), muted(f"{ml} of {wgoal} ml", 13)]),
        ft.Row(spacing=8, controls=[ft.IconButton(ft.Icons.REMOVE_CIRCLE_OUTLINE, icon_color=C["muted"], on_click=lambda e: _water(x, day, -250)),
                                    ft.IconButton(ft.Icons.ADD_CIRCLE, icon_color=C["blue"], icon_size=32, on_click=lambda e: _water(x, day, 250))])])))
    cur = (n.mood(day) or {}).get("score")
    blocks.append(card(ft.Column(spacing=10, controls=[txt("How did you feel today?", 16, weight=W.W_700), ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
        ft.Container(on_click=lambda e, i=i: (n.set_mood(day, i + 1), x.snack("Noted. Thanks for checking in"), x.refresh()), width=52, height=52, border_radius=26,
                     alignment=ft.Alignment.CENTER, bgcolor=C["soft"] if cur == i + 1 else None, border=ft.Border.all(1.5, C["green"] if cur == i + 1 else C["line"]),
                     content=txt(mm, 24)) for i, mm in enumerate(MOODS)])])))
    return blocks


def _water(x, day, ml):
    x.n.add_water(day, ml)
    x.refresh()


def food_week_card(x):
    import dn_more  # it imports this module, so only when needed
    return dn_more.food_week(x)


def food_more(x):
    n = x.n
    w = n.latest_weight()
    return [card(ft.Column(spacing=6, controls=[muted("Weight"), txt(f"{w:.1f} kg" if w else "Not logged yet", 34, weight=W.W_800),
                                                 outline_btn("Log weight", lambda e: x.weight_sheet(), ft.Icons.MONITOR_WEIGHT_OUTLINED)]), pad=20, radius=26),
            food_week_card(x),
            outline_btn("Daily targets", lambda e: x.targets_sheet(), ft.Icons.TRACK_CHANGES),
            outline_btn("Recipes", lambda e: x.go_page("recipes"), ft.Icons.MENU_BOOK_OUTLINED),
            outline_btn("My foods", lambda e: x.go_page("foods"), ft.Icons.RESTAURANT)]


# ------------------------------------------------------------------------------------------------ pages
def back_header(x, title):
    return ft.Row(spacing=4, controls=[ft.IconButton(ft.Icons.ARROW_BACK_IOS_NEW, icon_size=18, icon_color=C["ink"], on_click=lambda e: x.back()),
                                       txt(title, 22, weight=W.W_800)])


def scroll_page(x, title, controls):
    return ft.Column(expand=True, spacing=12, controls=[back_header(x, title), ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=12, controls=controls)])


def row(icon, title, sub, tap):
    return ft.Container(on_click=tap, padding=ft.Padding(0, 10, 0, 10), content=ft.Row(spacing=12, controls=[
        icon_tile(icon, "green"), ft.Column(expand=True, spacing=1, controls=[txt(title, 15, weight=W.W_600), muted(sub, 12)]), ft.Icon(ft.Icons.CHEVRON_RIGHT, color=C["muted"])]))


def settings_page(x):
    p, n = x.prefs, x.n

    def food_toggle(e):
        n.set_enabled(e.control.value)
        x.refresh()

    return scroll_page(x, "Settings", [
        card(ft.Column(spacing=6, controls=[txt("Daylo New", 18, weight=W.W_700), muted("A separate copy with its own data. It never touches the main app.", 13),
                                            muted(x.folder, 11)])),
        list_card([row(ft.Icons.PALETTE_OUTLINED, "Appearance", f"{'Dark' if p['dark'] else 'Light'} · {p['accent']}", lambda e: x.go_page("appearance")),
                   ft.Container(padding=ft.Padding(0, 8, 0, 8), content=ft.Row(spacing=12, controls=[
                       icon_tile(ft.Icons.RESTAURANT, "green"), ft.Column(expand=True, spacing=1, controls=[txt("Food section", 15, weight=W.W_600), muted("Calories, protein, water, weight", 12)]),
                       ft.Switch(value=n.enabled, active_color=C["green"], on_change=food_toggle)])),
                   row(ft.Icons.BACKUP_OUTLINED, "Save a backup", "Everything in one file, in the data folder", lambda e: x.backup())]),
        list_card([row(ft.Icons.PAYMENTS_OUTLINED, "Income and currency", "Salary, payday, extra income, mindful pause", lambda e: x.go_page("budget")),
                   row(ft.Icons.EVENT_REPEAT, "Recurring bills", f"{len(x.m.recurring_bills)} set up", lambda e: x.go_page("bills_manage")),
                   row(ft.Icons.FLAG_OUTLINED, "Planned purchases and goal", "Put money aside for bigger things", lambda e: x.go_page("purchases")),
                   row(ft.Icons.SPEED, "Category limits", "A monthly cap per category", lambda e: x.go_page("limits")),
                   row(ft.Icons.BOLT, "Quick presets", "One-tap expenses in the + sheet", lambda e: x.go_page("presets"))]),
        list_card([row(ft.Icons.INSIGHTS, "Yearly statistics", "Months, categories, savings rate", lambda e: x.go_page("year")),
                   row(ft.Icons.FOLDER_OUTLINED, "Projects", f"{len(x.m.projects)} projects", lambda e: x.go_page("projects")),
                   row(ft.Icons.CREATE_NEW_FOLDER_OUTLINED, "Task folders", f"{len(x.m.todo_folders)} folders", lambda e: x.go_page("folders")),
                   row(ft.Icons.MENU_BOOK_OUTLINED, "Recipes", "Build dishes from ingredients", lambda e: x.go_page("recipes")),
                   row(ft.Icons.RESTAURANT, "My foods and targets", "Your own foods, daily goals", lambda e: x.go_page("foods"))]),
        list_card([row(ft.Icons.GROUP_OUTLINED, "Users", f"{len(profiles.users(x.root))} on this device", lambda e: x.go_page("users")),
                   row(ft.Icons.TABLE_VIEW_OUTLINED, "Export entries (CSV)", "This period, for a spreadsheet", lambda e: x.export_csv())]),
        card(ft.Column(spacing=8, controls=[txt("Anything missing?", 16, weight=W.W_700),
                                            muted("The classic app has every screen of the main app (languages, reminders, inbox, adjustments) on the same data. Sync is not part of Daylo New yet.", 13),
                                            outline_btn("Open the classic app", lambda e: x.open_classic(), ft.Icons.OPEN_IN_NEW)]))])


def appearance_page(x):
    p = x.prefs

    def mode(dark):
        def f(e):
            p["dark"] = dark
            x.restyle()
        return f

    def accent(name):
        def f(e):
            p["accent"] = name
            x.restyle()
        return f

    def tile(dark, lab):
        on = p["dark"] == dark
        bg, fg = ("#141815", "#EEF0EC") if dark else ("#F6F5F1", "#1C1B19")
        return ft.Container(expand=True, on_click=mode(dark), height=96, border_radius=20, bgcolor=bg, padding=14, border=ft.Border.all(2.5, C["green"] if on else C["line"]),
                            content=ft.Column(spacing=8, controls=[ft.Container(height=10, width=50, border_radius=5, bgcolor=C["green"]),
                                                                   ft.Container(height=8, border_radius=4, bgcolor=fg, opacity=0.25), txt(lab, 13, fg, W.W_600)]))

    sw = [ft.Container(on_click=accent(nm), width=46, height=46, border_radius=23, bgcolor=v[1] if p["dark"] else v[0], border=ft.Border.all(3, C["ink"]) if nm == p["accent"] else None,
                       content=ft.Icon(ft.Icons.CHECK, color="white", size=22) if nm == p["accent"] else None, alignment=ft.Alignment.CENTER) for nm, v in theme.ACCENTS.items()]
    return scroll_page(x, "Appearance", [card(ft.Column(spacing=12, controls=[txt("Mode", 16, weight=W.W_700), ft.Row(spacing=12, controls=[tile(False, "Light"), tile(True, "Dark")])])),
                                         card(ft.Column(spacing=12, controls=[txt("Accent colour", 16, weight=W.W_700), ft.Row(spacing=10, wrap=True, controls=sw)]))])


def onboarding_page(x):
    m = x.m
    sal = x.ob.setdefault("sal", theme.field("Monthly salary", keyboard_type=ft.KeyboardType.NUMBER))
    day = x.ob.setdefault("day", theme.field("Payday (day of month)", "1", keyboard_type=ft.KeyboardType.NUMBER))
    rem = x.ob.setdefault("rem", theme.field("Money you have right now", keyboard_type=ft.KeyboardType.NUMBER))
    sav = x.ob.setdefault("sav", theme.field("Of that, already saved (optional)", keyboard_type=ft.KeyboardType.NUMBER))

    def num(tf):
        try:
            return max(0.0, float((tf.value or "0").replace(",", ".")))
        except ValueError:
            return 0.0

    def go(e):
        m.complete_onboarding(num(rem), num(sav), num(sal), max(1, min(28, int(num(day) or 1))))
        x.stack = []
        x.refresh()

    return ft.Column(expand=True, spacing=12, controls=[
        ft.Container(height=20), ft.Container(alignment=ft.Alignment.CENTER, content=ft.Image(src="logo_mark.png", width=84, height=84)),
        txt("Welcome to Daylo", 30, weight=W.W_800), muted("A few numbers, so Daylo can work out what you can spend each day.", 15),
        ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=12, controls=[sal, day, rem, sav, muted("You can change all of this later.", 12)]), primary("Get started", go),
        ft.Container(height=8)])


PAGES = dict(settings=settings_page, appearance=appearance_page, onboarding=onboarding_page)
