"""Tasks: list, calendar, shopping."""
import calendar
from datetime import date

import flet as ft

import state as st
from theme import C, W, card, check, label, muted, outline_btn, pills, screen_header, segmented, txt

CATS = ["All", "Personal", "Home", "Health", "Bills", "Shopping"]


def when(off: int) -> str:
    return {0: "Today", 1: "Tomorrow", -1: "Yesterday"}.get(off, st.d(off).strftime("%a, %b %d").replace(" 0", " "))


def flip(x, t):
    """Ticking a repeating task moves it on instead of finishing it."""
    if t["repeat"] and not t["done"]:
        step = 1 if t["repeat"] == "Daily" else 7
        t["day"] += step
        if t["start"] is not None:
            t["start"] += step
        for sub in t["subs"]:
            sub[1] = False
        x.snack(f"Next one is {when(t['day']).lower()}")
    else:
        t["done"] = not t["done"]
    x.refresh()


def task_row(x, t):
    if t["done"]:
        title = ft.Text(t["title"], size=15, color=C["muted"], style=ft.TextStyle(decoration=ft.TextDecoration.LINE_THROUGH, color=C["muted"], size=15))
        sub = []
    else:
        title = ft.Row(spacing=6, controls=[txt(t["title"], 15, weight=W.W_500), ft.Icon(ft.Icons.FLAG, size=14, color=C["orange"]) if t["prio"] else ft.Container(),
                                            ft.Icon(ft.Icons.REPEAT, size=14, color=C["muted"]) if t["repeat"] else ft.Container()])
        late = t["day"] < 0
        done_subs = sum(1 for _, d in t["subs"] if d)
        span = f"{when(t['start'])} to {when(t['day'])}" if t["start"] is not None and t["start"] != t["day"] else ""
        bits = [span or (when(t["day"]) if t["day"] != 0 else ""), t["time"] and f"at {t['time']}", t["note"],
                f"{done_subs}/{len(t['subs'])} steps" if t["subs"] else "", t["cat"] if t["cat"] not in ("Personal",) else ""]
        note = " · ".join(b for b in bits if b)
        sub = [txt(note, 12, C["orange"] if (t["bill"] or late) else C["muted"], W.W_500 if (t["bill"] or late) else None)] if note else []
    return ft.Container(padding=ft.Padding(0, 8, 0, 8), on_click=lambda e: x.task_sheet(t), content=ft.Row(spacing=14, controls=[
        check(t["done"], lambda e: flip(x, t)), ft.Column(expand=True, spacing=1, controls=[title, *sub])]))


def view(x):
    s = x.s

    def pick(v):
        s["tasks_tab"] = v
        x.refresh()

    body = {"List": list_view, "Calendar": calendar_view, "Shopping": shopping_view}[s["tasks_tab"]](x)
    return ft.Column(expand=True, spacing=12, controls=[
        screen_header("Tasks", f"{sum(1 for t in s['tasks'] if not t['done'])} open"),
        segmented(["List", "Calendar", "Shopping"], s["tasks_tab"], pick),
        ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=12, controls=body)])


def list_view(x):
    s = x.s

    def pick(f):
        s["task_filter"] = f
        x.refresh()

    def cat(c):
        s["task_cat"] = c
        x.refresh()

    q = (s.get("task_query") or "").lower()
    ts = [t for t in s["tasks"] if t["cat"] != "Shopping" and (s["task_filter"] == "All" or (s["task_filter"] == "Done") == t["done"])
          and (s["task_cat"] in ("All", t["cat"])) and q in t["title"].lower()]
    search = ft.TextField(value=s.get("task_query", ""), hint_text="Search tasks", prefix_icon=ft.Icons.SEARCH, border_radius=16, bgcolor=C["card"],
                          border_color=C["line"], color=C["ink"], hint_style=ft.TextStyle(color=C["muted"]), content_padding=ft.Padding(10, 10, 10, 10),
                          on_submit=lambda e: (s.update(task_query=e.control.value), x.refresh()),
                          on_blur=lambda e: (s.update(task_query=e.control.value), x.refresh()))
    out = [search, pills(["Open", "Done", "All"], s["task_filter"], pick), pills(CATS[:5], s["task_cat"], cat)]
    dues = [b for b in s["bills"] if not b["paid"] and b["due"] <= 7] if s["task_filter"] != "Done" and s["task_cat"] in ("All", "Bills") else []
    if dues:
        out += [label("Upcoming dues", f"{len(dues)}"), card(ft.Column(spacing=0, controls=[
            ft.Container(padding=ft.Padding(0, 8, 0, 8), on_click=lambda e: (s.update(money_tab="Bills"), x.go(1)), content=ft.Row(spacing=12, controls=[
                ft.Icon(ft.Icons.RECEIPT_LONG_OUTLINED, color=C["orange"] if b["due"] <= 0 else C["blue"]),
                ft.Column(expand=True, spacing=0, controls=[txt(b["name"], 15, weight=W.W_500), txt(when(b["due"]) + f" · €{b['amount']:.2f}", 12, C["muted"])])]))
            for b in sorted(dues, key=lambda b: b["due"])]), pad=ft.Padding(16, 6, 16, 6))]
    late = sorted([t for t in ts if t["day"] < 0 and not t["done"]], key=lambda t: t["day"])
    if late:
        out += [label("Overdue", f"{len(late)}"), card(ft.Column(spacing=0, controls=[task_row(x, t) for t in late]), pad=ft.Padding(16, 6, 16, 6))]
    rest = [t for t in ts if t not in late]
    for off in sorted({t["day"] for t in rest}):
        day = sorted([t for t in rest if t["day"] == off], key=lambda t: (t["done"], -t["prio"], t["time"] or "99"))
        out += [label(when(off)), card(ft.Column(spacing=0, controls=[task_row(x, t) for t in day]), pad=ft.Padding(16, 6, 16, 6))]
    if not ts:
        out.append(muted("Nothing here."))
    return out


def shopping_view(x):
    s = x.s
    items = [t for t in s["tasks"] if t["cat"] == "Shopping"]
    todo, done = [t for t in items if not t["done"]], [t for t in items if t["done"]]

    def clear(e):
        for t in done:
            s["tasks"].remove(t)
        x.refresh()

    out = [outline_btn("Add item", lambda e: x.add_sheet(1, "Shopping"), ft.Icons.ADD)]
    out += [card(ft.Column(spacing=0, controls=[task_row(x, t) for t in todo]), pad=ft.Padding(16, 6, 16, 6)) if todo else muted("The list is empty.")]
    if done:
        out += [label("In the basket", f"{len(done)}"), card(ft.Column(spacing=0, controls=[task_row(x, t) for t in done]), pad=ft.Padding(16, 6, 16, 6)),
                outline_btn("Clear the basket", clear, ft.Icons.DELETE_SWEEP_OUTLINED)]
    return out


def calendar_view(x):
    s = x.s
    first = s["cal_month"]
    weeks = calendar.Calendar(0).monthdatescalendar(first.year, first.month)
    today = date.today()

    def step(n):
        m = first.month - 1 + n
        s["cal_month"] = first.replace(year=first.year + m // 12, month=m % 12 + 1, day=1)
        x.refresh()

    def stuff(day):
        return [t for t in s["tasks"] if st.d(t["start"] if t["start"] is not None else t["day"]) <= day <= st.d(t["day"])] + [
            b for b in s["bills"] if not b["paid"] and st.d(b["due"]) == day]

    def multi(tk_):
        return tk_["start"] is not None and tk_["start"] < tk_["day"]

    palette = [C["green"], C["blue"], C["amber"]]
    LANE, TOP = 17, 40

    def cell(day, height, last_col):
        """One boxed day: its number (a circle for today and the picked day), dots for single-day items, a line around it."""
        mine = [m for m in stuff(day) if "title" not in m or not multi(m)]
        sel, is_today, inside = day == s["cal_day"], day == today, day.month == first.month
        weekend = day.weekday() >= 5

        def tap(e):
            s["cal_day"] = day
            x.refresh()

        label_ = f"{day.strftime('%b')} 1" if day.day == 1 else str(day.day)
        num = ft.Container(
            height=24, width=24 if day.day != 1 else 40, border_radius=12, alignment=ft.Alignment.CENTER, bgcolor=C["green"] if sel else None,
            border=ft.Border.all(1.6, C["green"]) if is_today and not sel else None,
            content=txt(label_, 12 if day.day == 1 else 13, C["onaccent"] if sel else (C["ink"] if inside else C["muted"]),
                        W.W_800 if (is_today or sel or day.day == 1) else W.W_500))
        dots = ft.Row(alignment=ft.MainAxisAlignment.CENTER, spacing=2, height=6, controls=[
            ft.Container(width=5, height=5, border_radius=3, bgcolor=C["orange"] if "amount" in m else (C["green"] if not m["done"] else C["line"])) for m in mine[:3]])
        return ft.Container(
            expand=True, height=height, on_click=tap, alignment=ft.Alignment.TOP_CENTER, padding=ft.Padding(0, 3, 0, 0),
            bgcolor=ft.Colors.with_opacity(0.55, C["track"]) if not inside else (ft.Colors.with_opacity(0.3, C["track"]) if weekend else C["card"]),  # a filled box takes taps on its whole area
            border=ft.Border(right=ft.BorderSide(0 if last_col else 1, C["line"]), bottom=ft.BorderSide(1, C["line"])),
            content=ft.Column(spacing=3, horizontal_alignment=ft.CrossAxisAlignment.CENTER, controls=[num, dots]))

    def week_block(w):
        """A week of boxed days with a continuous bar over them for every task that spans several days."""
        w0, w6 = w[0], w[6]
        spans = []
        for i, tk_ in enumerate(s["tasks"]):
            if not multi(tk_):
                continue
            a_, b_ = st.d(tk_["start"]), st.d(tk_["day"])
            if b_ < w0 or a_ > w6:
                continue
            spans.append((max((a_ - w0).days, 0), min((b_ - w0).days, 6), a_ >= w0, b_ <= w6, tk_, i))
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
        bars = []
        for lane in lanes:
            segs, cur = [], 0
            for c0, c1, starts, ends, tk_, i in lane:
                if c0 > cur:
                    segs.append(ft.Container(expand=c0 - cur))
                col = C["line"] if tk_["done"] else (C["orange"] if tk_["day"] < 0 else palette[i % 3])
                segs.append(ft.Container(
                    expand=c1 - c0 + 1, height=LANE - 3, bgcolor=col, on_click=lambda e, tk_=tk_: x.task_sheet(tk_),
                    margin=ft.Margin(3 if starts else 0, 0, 3 if ends else 0, 0), padding=ft.Padding(6 if starts else 0, 0, 0, 0),
                    border_radius=ft.BorderRadius.only(top_left=7 if starts else 0, bottom_left=7 if starts else 0,
                                                       top_right=7 if ends else 0, bottom_right=7 if ends else 0),
                    alignment=ft.Alignment.CENTER_LEFT,
                    content=ft.Text(tk_["title"] if (starts or c0 == 0) else "", size=10, color=C["muted"] if tk_["done"] else "white",
                                    no_wrap=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)))
                cur = c1 + 1
            if cur < 7:
                segs.append(ft.Container(expand=7 - cur))
            bars.append(ft.Row(spacing=0, controls=segs))
        return ft.Container(height=height, content=ft.Stack(controls=[
            base, ft.Container(padding=ft.Padding(0, TOP, 0, 0), content=ft.Column(spacing=3, controls=bars))]))

    head = ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.CENTER, controls=[
        txt(first.strftime("%B %Y"), 17, weight=W.W_700),
        ft.Row(spacing=0, controls=[ft.TextButton("Today", style=ft.ButtonStyle(color=C["green"], padding=ft.Padding(6, 0, 6, 0)), on_click=lambda e: (s.update(cal_month=today.replace(day=1), cal_day=today), x.refresh())),
                                    ft.IconButton(ft.Icons.CHEVRON_LEFT, icon_size=22, icon_color=C["ink"], on_click=lambda e: step(-1)),
                                    ft.IconButton(ft.Icons.CHEVRON_RIGHT, icon_size=22, icon_color=C["ink"], on_click=lambda e: step(1))])])
    names = ft.Row(spacing=0, controls=[ft.Container(expand=True, alignment=ft.Alignment.CENTER, padding=ft.Padding(0, 6, 0, 6),
                                                     content=muted(n, 12, weight=W.W_700 if i < 5 else W.W_500)) for i, n in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])])
    grid = ft.Container(border=ft.Border.all(1, C["line"]), border_radius=16, clip_behavior=ft.ClipBehavior.HARD_EDGE,
                        content=ft.Column(spacing=0, controls=[
                            ft.Container(bgcolor=ft.Colors.with_opacity(0.5, C["track"]), content=names, border=ft.Border(bottom=ft.BorderSide(1, C["line"]))),
                            *[week_block(w) for w in weeks]]))
    day = s["cal_day"]
    mine = stuff(day)
    nm = day.strftime("%A, %b %d").replace(" 0", " ")
    rows = [task_row(x, t) if "title" in t else ft.Container(padding=ft.Padding(0, 8, 0, 8), content=ft.Row(spacing=14, controls=[
        ft.Icon(ft.Icons.RECEIPT_LONG_OUTLINED, color=C["orange"]), txt(f"{t['name']} due · €{t['amount']:.2f}", 15, weight=W.W_500)])) for t in mine]
    return [card(ft.Column(spacing=8, controls=[head, grid]), pad=12),
            label(nm, "Add here", lambda e: x.add_sheet(1, day=(day - today).days)),
            card(ft.Column(spacing=0, controls=rows), pad=ft.Padding(16, 6, 16, 6)) if rows else muted("Free day.")]
