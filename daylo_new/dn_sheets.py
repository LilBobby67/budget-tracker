"""Bottom sheets. Every change goes through the real data manager, so the classic app sees it too."""
import threading
from datetime import date, datetime, time, timedelta

import flet as ft

import data_ui
import fx

from budget_data_manager import CATEGORIES
from dn_screens import MEALS, iso, parse, when
from dn_theme import C, W, card, chip, field, money, muted, outline_btn, primary, segmented, txt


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


def project_row(m, stt, rebuild):
    """Chips for the open projects; nothing when there are none."""
    open_ = [p for p in m.projects if not p.get("closed")]
    if not open_:
        return ft.Container()
    return ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[chip("No project", stt.get("project") is None, lambda ev: (stt.update(project=None), rebuild()))] + [
        chip(p["name"], stt.get("project") == p["id"], lambda ev, p=p: (stt.update(project=p["id"]), rebuild())) for p in open_])


def folder_row(m, stt, rebuild):
    if not m.todo_folders:
        return ft.Container()
    return ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[chip("No folder", not stt.get("folder"), lambda ev: (stt.update(folder=""), rebuild()))] + [
        chip(f, stt.get("folder") == f, lambda ev, f=f: (stt.update(folder=f), rebuild())) for f in m.todo_folders])


def two(a, b):
    return ft.Row(spacing=10, controls=[ft.Container(expand=True, content=a), ft.Container(expand=True, content=b)])


def attempt(x, fn, done_msg=None) -> bool:
    """Run a data change; the manager refuses some (a locked period, a bad amount). Say so in plain words."""
    try:
        fn()
    except Exception as err:  # noqa: BLE001 - the data manager raises its own error types
        x.snack(str(err) if str(err) and not str(err).startswith("period_") else "This period is locked. Unlock it at the top of Money > Spending first.")
        return False
    if done_msg:
        x.snack(done_msg)
    return True


def confirm(x, text, yes_label, on_yes, sub="This can't be undone."):
    def yes(e):
        x.close()
        on_yes()
    x.sheet([title(text, sub), two(outline_btn("Keep it", lambda e: x.close()),
                                   ft.Container(height=50, border_radius=16, bgcolor=C["orange"], alignment=ft.Alignment.CENTER, on_click=yes,
                                                content=txt(yes_label, 15, "white", W.W_700)))])


# ------------------------------------------------------------------------------------------------ entries
def entry(x, e):
    m = x.m
    name, amt = field("Name", e.get("description", "")), field("Amount", f"{float(e.get('price', 0)):g}", keyboard_type=ft.KeyboardType.NUMBER)
    note = field("Comment", e.get("comment", ""))
    stt = dict(cat=e.get("category", "Other"), want=e.get("necessity") == "Unnecessary", project=e.get("project"))
    holder = ft.Column(spacing=10, tight=True)

    def build():
        holder.controls = [ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[chip(c, stt["cat"] == c, lambda ev, c=c: (stt.update(cat=c), build())) for c in CATEGORIES]),
                           segmented(["Need", "Want"], "Want" if stt["want"] else "Need", lambda v: (stt.update(want=v == "Want"), build())), project_row(m, stt, build)]
        if mounted(holder):
            holder.update()

    def save(ev):
        ok = attempt(x, lambda: m.update_entry(e["id"], dict(description=name.value or e.get("description", ""), price=num(amt) or float(e.get("price", 0)), comment=note.value or "",
                                                              category=stt["cat"], necessity="Unnecessary" if stt["want"] else "Essential", project=stt["project"])), "Saved")
        if ok:
            x.close()
            x.refresh()

    def gone():
        if attempt(x, lambda: m.delete_entry(e["id"]), "Deleted"):
            x.refresh()

    d = parse(e.get("date"))
    build()
    x.sheet([title("Entry", when(d) + (f" · {e['orig_amount']:g} {e['orig_currency']}" if e.get("orig_currency") else "")), name, amt, note, holder, primary("Save changes", save),
             *links(x, e), link("Delete", lambda ev: (x.close(), confirm(x, f"Delete {e.get('description', 'this entry')}?", "Delete", gone)))])


def links(x, e):
    """A purchase counted inside a bigger one (a coffee on a trip): its own price comes back, the big one holds it."""
    m = x.m
    if m.view_mode:
        return []
    parent, kids = m.linked_parent(e), m.linked_children(e)
    if parent is not None:
        def unlink(ev):
            if attempt(x, lambda: m.unlink_entry(e["id"]), "Counted on its own again"):
                x.close()
                x.refresh()
        return [card(ft.Column(spacing=6, controls=[muted(f"Part of {parent.get('description', '')} ({money(float(parent.get('price', 0)))})", 13),
                                                     outline_btn("Count it on its own", unlink, ft.Icons.LINK_OFF)]), pad=14, radius=18)]
    out = []
    if kids:
        out.append(card(muted("Holds " + ", ".join(f"{k.get('description', '')} {money(float(k.get('linked_price', 0)))}" for k in kids), 13), pad=14, radius=18))
    bigger = m.link_candidates(e["id"])[1]
    if bigger:
        def pick(ev):
            def into(big):
                def f(e2):
                    x.close()
                    if attempt(x, lambda: m.link_entry(e["id"], big["id"]), f"Counted inside {big.get('description', '')}"):
                        x.refresh()
                return f
            x.close()
            x.sheet([title("Part of which purchase?", "Its price then comes back to your balance."), ft.Column(spacing=0, controls=[
                ft.Container(on_click=into(b), padding=ft.Padding(0, 10, 0, 10), content=ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
                    ft.Column(expand=True, spacing=0, controls=[txt(b.get("description", ""), 15, weight=W.W_600), muted(when(b.get("date")), 12)]),
                    txt(money(float(b.get("price", 0))), 15, weight=W.W_600)])) for b in bigger[:12]])])
        out.append(outline_btn("Part of a bigger purchase", pick, ft.Icons.LINK))
    return out


def day_chips(x, stt, rebuild):
    """Today, yesterday or any day from the picker, for when the money was spent."""
    td = date.today()
    picked = stt["on"] not in (td, td - timedelta(days=1))

    def got(e2):
        if e2.control.value:
            stt["on"] = e2.control.value.date()
            rebuild()

    def pick(ev):
        x.page.show_dialog(ft.DatePicker(value=datetime.combine(stt["on"], time(12)), on_change=got))
    return [chip("Today", stt["on"] == td, lambda ev: (stt.update(on=td), rebuild())),
            chip("Yesterday", stt["on"] == td - timedelta(days=1), lambda ev: (stt.update(on=td - timedelta(days=1)), rebuild())),
            chip(when(stt["on"]) if picked else "Pick a day", picked, pick)]


def add(x, kind=0, day=None):
    m = x.m
    day = day or date.today()
    spent_on = parse(m.default_entry_date()) or date.today()  # an old period's own days
    stt = dict(kind=kind, want=False, cat="Food", on=spent_on, comment=False, due=day if kind == 1 else None, project=m.default_project_id(), folder="",
               cur=fx.iso_code(m.currency))
    threading.Thread(target=m.prefetch_rates, daemon=True).start()  # a foreign price converts without waiting
    price = ft.TextField(value="", hint_text="0.00", text_align=ft.TextAlign.CENTER, border=ft.NoInputBorder(), text_size=44, keyboard_type=ft.KeyboardType.NUMBER, autofocus=True,
                         color=C["ink"], content_padding=0, width=190, text_style=ft.TextStyle(weight=W.W_800, color=C["ink"]), hint_style=ft.TextStyle(color=C["line"]))
    desc, note, task_title = field("What was it?"), field("Comment"), field("What needs doing?", autofocus=True)
    after = txt("", 13, C["muted"], text_align=ft.TextAlign.CENTER)
    btn = ft.Container(height=54, border_radius=18, bgcolor=C["green"], alignment=ft.Alignment.CENTER, content=txt("", 17, C["onaccent"], W.W_700))
    inner = ft.Column(spacing=14, tight=True)
    seg_host = ft.Container()

    def left_now():
        return m.calculate_daily_budget()["daily_budget"]

    def refresh(e=None):
        if stt["kind"] == 0:
            foreign = stt["cur"] != fx.iso_code(m.currency)
            rest = left_now() - num(price)
            after.value = ("Converted when you add it" if foreign else f"{money(rest)} left today after this") if m.compute_summary()["effective_income"] > 0 else ""
            after.color = C["muted"] if rest >= 0 else C["orange"]
            shown = f"{num(price):g} {stt['cur']}" if foreign else money(num(price))
            btn.content.value, btn.opacity = (f"Add {shown}" if num(price) else "Add"), 1 if num(price) else 0.45
        else:
            btn.content.value, btn.opacity = "Add task", 1 if (task_title.value or "").strip() else 0.45
        if mounted(inner):
            inner.update()
            btn.update()
            after.update()

    price.on_change = task_title.on_change = refresh

    def fill(p):
        def f(ev):
            desc.value = p.get("description", "")
            price.value = f"{float(p.get('price', 0)):.2f}"
            stt.update(cat=p.get("category", stt["cat"]), want=p.get("necessity") == "Unnecessary")
            build()
        return f

    async def commit(ev):
        if stt["kind"] == 0:
            a = num(price)
            if a <= 0:
                return
            data = dict(description=desc.value or stt["cat"], price=a, category=stt["cat"], necessity="Unnecessary" if stt["want"] else "Essential",
                        date=iso(stt["on"]), comment=note.value or "")
            if stt["project"] is not None:
                data["project"] = stt["project"]
            if stt["cur"] != fx.iso_code(m.currency):
                converted = await data_ui.convert_foreign(x.page, m, x.t, x.toast, a, stt["cur"])
                if converted is None:
                    return
                data.update(converted)
            x.close()

            def go():
                if attempt(x, lambda: m.add_entry(data), f"Added {money(data['price'])}"):
                    x.refresh()
            import dn_money  # it imports this module
            if stt["want"] and m.mindful_check and not m.view_mode:
                dn_money.mindful_sheet(x, data, go)
            else:
                dn_money.budget_check(x, data["description"], data["price"], go)
        else:
            t = (task_title.value or "").strip()
            if not t:
                return
            data = dict(title=t, due_date=iso(stt["due"]) if stt["due"] else "", folder=stt["folder"])
            if attempt(x, lambda: m.add_todo(data), "Task added"):
                x.close()
                x.refresh()

    btn.on_click = commit

    def pick_currency(ev):
        def choose(code):
            def f(e):
                stt["cur"] = code
                x.page.pop_dialog()
                build()
            return f
        x.page.show_dialog(ft.AlertDialog(title=txt("Paid in", 18, weight=W.W_700), bgcolor=C["card"], content=ft.Container(width=320, content=ft.Row(
            wrap=True, spacing=8, run_spacing=8, controls=[chip(c, c == stt["cur"], choose(c)) for c in fx.ENTRY_CURRENCIES]))))

    def build():
        if stt["kind"] == 0:
            def nw(ev):
                stt["want"] = not stt["want"]
                build()

            half = lambda lab, on: ft.Container(padding=ft.Padding(16, 8, 16, 8), bgcolor=C["ink"] if on else C["card"], on_click=nw, content=txt(lab, 14, C["ground"] if on else C["muted"], W.W_600))
            inner.controls = [
                muted("Presets", 13, weight=W.W_600),
                ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[chip(f"{p.get('description', '')} · {money(float(p.get('price', 0)))}", tap=fill(p)) for p in m.presets]),
                card(ft.Column(spacing=0, horizontal_alignment=ft.CrossAxisAlignment.CENTER, controls=[
                    muted("Price", 14), ft.Row(alignment=ft.MainAxisAlignment.CENTER, spacing=6, controls=[
                        price, ft.Container(bgcolor=C["track"], border_radius=12, padding=ft.Padding(10, 6, 10, 6), on_click=pick_currency,
                                            content=ft.Row(spacing=2, tight=True, controls=[txt(m.currency if stt["cur"] == fx.iso_code(m.currency) else stt["cur"], 14, weight=W.W_700),
                                                                                            ft.Icon(ft.Icons.ARROW_DROP_DOWN, size=18, color=C["muted"])]))]),
                    after]), pad=14, radius=24),
                desc,
                ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[chip(c, stt["cat"] == c, lambda ev, c=c: (stt.update(cat=c), build())) for c in CATEGORIES]),
                ft.Row(wrap=True, spacing=8, run_spacing=8, controls=[
                    ft.Container(border_radius=22, border=ft.Border.all(1.3, C["line"]), clip_behavior=ft.ClipBehavior.HARD_EDGE,
                                 content=ft.Row(spacing=0, controls=[half("Need", not stt["want"]), half("Want", stt["want"])])),
                    *day_chips(x, stt, build),
                    chip("+ Comment" if not stt["comment"] else "Comment", stt["comment"], lambda ev: (stt.update(comment=not stt["comment"]), build()))]),
                project_row(m, stt, build), note if stt["comment"] else ft.Container(), btn]
        else:
            def setdue(v):
                return lambda ev: (stt.update(due=v), build())
            inner.controls = [task_title, folder_row(m, stt, build), ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[
                chip("Today", stt["due"] == date.today(), setdue(date.today())), chip("Tomorrow", stt["due"] == date.today() + timedelta(days=1), setdue(date.today() + timedelta(days=1))),
                chip("In a week", stt["due"] == date.today() + timedelta(days=7), setdue(date.today() + timedelta(days=7))), chip("No date", stt["due"] is None, setdue(None))]),
                btn, outline_btn("More options", lambda ev: (x.close(), x.task_sheet(None, stt["due"], task_title.value or "")), ft.Icons.TUNE)]
        refresh()

    def pick(v):
        i = ["Expense", "Task", "Food"].index(v)
        if i == 2:
            x.close()
            x.food_sheet("snack")
            return
        stt["kind"] = i
        if i == 1 and stt["due"] is None:
            stt["due"] = date.today()
        seg_host.content = segmented(["Expense", "Task", "Food"], v, pick)
        build()
        seg_host.update()

    seg_host.content = segmented(["Expense", "Task", "Food"], ["Expense", "Task", "Food"][kind], pick)
    build()
    x.sheet([seg_host, inner], pad_top=0)


# ------------------------------------------------------------------------------------------------ tasks
def task(x, t=None, day=None, title_=""):
    """One form for a new task and for editing: end date, start date, reminder time, steps."""
    m = x.m
    new = t is None
    stt = dict(due=parse(t.get("due_date")) if t else day, start=parse(t.get("start_date")) if t else None, time=(t or {}).get("notify_time", ""),
               ndate=parse((t or {}).get("notify_date")),
               subs=[dict(s_) for s_ in (t or {}).get("subtasks", [])], folder=(t or {}).get("folder", ""))
    pay = field("Payment (optional, spent when done or due)", f"{float(t.get('amount') or 0):g}" if t and float(t.get("amount") or 0) else "", keyboard_type=ft.KeyboardType.NUMBER)
    name = field("What needs doing?", t["title"] if t else title_, autofocus=new)
    note = field("Note", t.get("note", "") if t else "")
    sub_in = field("Add a step")
    holder = ft.Column(spacing=10, tight=True)

    def pick_date(which):
        def f(ev):
            def got(e2):
                v = e2.control.value
                if v:
                    stt[which] = v.date()
                    if which == "start" and stt["due"] and stt["start"] > stt["due"]:
                        stt["due"] = stt["start"]
                    if which == "due" and stt["start"] and stt["start"] > stt["due"]:
                        stt["start"] = stt["due"]
                    build()
            x.page.show_dialog(ft.DatePicker(value=datetime.combine(stt[which] or date.today(), time(12)), on_change=got))
        return f

    def pick_time(ev):
        def got(e2):
            if e2.control.value:
                stt["time"] = e2.control.value.strftime("%H:%M")
                build()
        x.page.show_dialog(ft.TimePicker(on_change=got))

    def set_due(v):
        stt["due"] = v
        if v is None or (stt["start"] and stt["start"] > v):
            stt["start"] = None if v is None else v
        build()

    def add_sub(ev):
        if sub_in.value:
            stt["subs"].append(dict(title=sub_in.value, done=False))
            sub_in.value = ""
            build()

    def build():
        td = date.today()
        presets = [td, td + timedelta(days=1), td + timedelta(days=7)]
        steps = [ft.Row(spacing=8, controls=[ft.Checkbox(value=bool(v.get("done")), on_change=lambda ev, v=v: v.__setitem__("done", ev.control.value), active_color=C["green"]),
                                             ft.Container(expand=True, content=txt(v.get("title", ""), 14)),
                                             ft.IconButton(ft.Icons.CLOSE, icon_size=16, icon_color=C["muted"], on_click=lambda ev, i=i: (stt["subs"].pop(i), build()))])
                 for i, v in enumerate(stt["subs"])]
        holder.controls = [
            folder_row(m, stt, build), pay,
            muted("End date (due)", 13, weight=W.W_600),
            ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[
                chip("No date", stt["due"] is None, lambda ev: set_due(None)), chip("Today", stt["due"] == presets[0], lambda ev: set_due(presets[0])),
                chip("Tomorrow", stt["due"] == presets[1], lambda ev: set_due(presets[1])), chip("In a week", stt["due"] == presets[2], lambda ev: set_due(presets[2])),
                chip("Pick a date" if stt["due"] in presets or stt["due"] is None else "Date · " + when(stt["due"]), stt["due"] not in presets and stt["due"] is not None, pick_date("due"))]),
            muted("Start date (optional)", 13, weight=W.W_600),
            ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[chip("No start date", stt["start"] is None, lambda ev: (stt.update(start=None), build())),
                                                                   chip("Starts " + when(stt["start"]) if stt["start"] else "Pick a start date", stt["start"] is not None, pick_date("start"))]),
            ft.Row(wrap=True, spacing=8, run_spacing=8, controls=[chip(f"Reminder {stt['time']}" if stt["time"] else "+ Reminder", bool(stt["time"]), pick_time)] + (
                [chip("on " + when(stt["ndate"] or stt["due"] or date.today()), True, pick_date("ndate")),
                 chip("Clear reminder", False, lambda ev: (stt.update(time="", ndate=None), build()))] if stt["time"] else [])),
            muted("Steps", 13, weight=W.W_600), *steps, ft.Row(spacing=8, controls=[ft.Container(expand=True, content=sub_in), ft.IconButton(ft.Icons.ADD_CIRCLE, icon_color=C["green"], on_click=add_sub)])]
        if mounted(holder):
            holder.update()

    def save(ev):
        if not (name.value or "").strip():
            return
        data = dict(title=name.value.strip(), note=note.value or "", due_date=iso(stt["due"]) if stt["due"] else "", start_date=iso(stt["start"]) if stt["start"] else "",
                    subtasks=stt["subs"], amount=num(pay), folder=stt["folder"])
        if stt["time"]:
            data["notify_date"], data["notify_time"] = iso(stt["ndate"] or stt["due"] or date.today()), stt["time"]
        elif t is not None:
            data["notify_date"], data["notify_time"] = "", ""
        if attempt(x, (lambda: m.add_todo(data)) if new else (lambda: m.update_todo(t["id"], data)), "Task added" if new else "Task saved"):
            x.close()
            x.refresh()

    def gone():
        if attempt(x, lambda: m.delete_todo(t["id"]), "Deleted"):
            x.refresh()

    build()
    ctrls = [title("New task" if new else "Task", (f"{money(float(t['amount']))} payment" if t and float(t.get("amount") or 0) else None)), name, note, holder, primary("Add task" if new else "Save", save)]
    if not new and not t.get("done") and m.is_todo_overdue(t):
        ctrls.append(outline_btn("Move to today", lambda ev: (attempt(x, lambda: m.move_todo_to_today(t["id"]), "Moved to today"), x.close(), x.refresh()), ft.Icons.TODAY))
    if not new:
        ctrls += [outline_btn("Mark done" if not t.get("done") else "Mark open", lambda ev: (x.close(), x.toggle_task(t["id"]))),
                  link("Delete", lambda ev: (x.close(), confirm(x, f"Delete {t['title']}?", "Delete", gone)))]
    x.sheet(ctrls)


# ------------------------------------------------------------------------------------------------ food
def food(x, meal="snack"):
    n = x.n
    day = iso(date.today())
    stt = dict(meal=meal, pick=None)
    q = field("Search a food", autofocus=True)
    grams = field("Grams", "100", keyboard_type=ft.KeyboardType.NUMBER)
    qname, qkcal, qprot = field("Name"), field("kcal", keyboard_type=ft.KeyboardType.NUMBER, expand=True), field("protein g", keyboard_type=ft.KeyboardType.NUMBER, expand=True)
    results = ft.Column(spacing=0, tight=True)
    meals = ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8)
    quick = ft.Column(spacing=10, tight=True, visible=False)

    def chips():
        meals.controls = [chip(mm.capitalize(), stt["meal"] == mm, lambda ev, mm=mm: (stt.update(meal=mm), chips())) for mm in MEALS]
        if mounted(meals):
            meals.update()

    def found(ev=None):
        hits = n.search(q.value or "", "en", 8) if (q.value or "").strip() else n.pinned_foods("en")[:8] + n.recent_foods(stt["meal"], "en", 5)
        results.controls = [ft.Container(on_click=lambda e2, f=f: choose(f), padding=ft.Padding(0, 8, 0, 8), content=ft.Row(controls=[
            ft.Column(expand=True, spacing=0, controls=[txt(f.get("name", ""), 14, weight=W.W_600), muted(f"{round(f.get('kcal', 0))} kcal · {round(f.get('protein', 0))} g protein per 100 g", 11)])]))
            for f in hits[:8]] or [muted("No match. Use the quick add below.")]
        if mounted(results):
            results.update()

    def choose(f):
        stt["pick"] = f
        q.value = f.get("name", "")
        grams.value = f"{n.usual_grams(f):g}"
        results.controls = [muted(f"{f.get('name', '')} · {round(f.get('kcal', 0))} kcal per 100 g", 13)]
        q.update()
        grams.update()
        results.update()

    def add_found(ev):
        f = stt["pick"]
        if not f or not num(grams):
            return
        if attempt(x, lambda: n.log_food(day, stt["meal"], f, num(grams)), "Food added"):
            x.close()
            x.refresh()

    def add_quick(ev):
        if not qname.value or not num(qkcal):
            return
        if attempt(x, lambda: n.quick_add(day, stt["meal"], qname.value, num(qkcal), num(qprot)), "Food added"):
            x.close()
            x.refresh()

    q.on_change = found
    quick.controls = [qname, two(qkcal, qprot), outline_btn("Add without a grams amount", add_quick)]
    chips()
    found()
    x.sheet([title("Add food"), meals, q, results, two(grams, primary("Add", add_found)),
             ft.Container(on_click=lambda ev: (setattr(quick, "visible", not quick.visible), quick.update()), padding=6, content=txt("Quick add by calories", 14, C["green"], W.W_700)), quick])


# ------------------------------------------------------------------------------------------------ savings and wishes
def savings(x, kind):
    m = x.m
    amt, note = field("Amount", keyboard_type=ft.KeyboardType.NUMBER, autofocus=True), field("Note (optional)")

    def go(ev):
        a = num(amt)
        if not a:
            return
        if attempt(x, lambda: m.add_savings_entry(kind, a, iso(date.today()), note.value or ""), ("Saved " if kind == "deposit" else "Took out ") + money(a)):
            x.close()
            x.refresh()

    x.sheet([title("Deposit" if kind == "deposit" else "Withdraw", f"Balance {money(m.get_savings_balance())}"), amt, note, primary("Confirm", go)])


def wish_add(x, name_=""):
    name, price = field("What do you want?", name_, autofocus=True), field("Price", keyboard_type=ft.KeyboardType.NUMBER)

    def add_(ev):
        if name.value and num(price) and attempt(x, lambda: x.m.add_wishlist_item(dict(description=name.value, price=num(price))), "Paused for 48 hours. Come back then"):
            x.close()
            x.refresh()

    x.sheet([title("Pause first", "Wait 48 hours, then decide."), name, price, primary("Start the wait", add_)])


def wish(x, w):
    m = x.m
    h = x.wish_hours_left(w)

    def buy():
        d = dict(description=w.get("description", ""), price=float(w.get("price", 0)), category=w.get("category", "Shopping"), necessity="Unnecessary", date=iso(date.today()),
                 comment="From the wishlist")
        if attempt(x, lambda: (m.add_entry(d), m.delete_wishlist_item(w["id"])), "Bought, added to spending"):
            x.refresh()

    def skip():
        if attempt(x, lambda: m.log_resisted_impulse(w.get("description", ""), float(w.get("price", 0)), w.get("category", "Shopping"), w["id"]), f"Skipped, you kept {money(float(w.get('price', 0)))}"):
            x.refresh()

    x.sheet([title(w.get("description", ""), money(float(w.get("price", 0)))), muted("Ready to decide" if h == 0 else f"{h} hours left to wait"),
             two(outline_btn("Skip it", lambda ev: (x.close(), skip())), primary("Buy it", lambda ev: (x.close(), buy()), h == 0))])
