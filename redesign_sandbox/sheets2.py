"""Task, food and "+" sheets."""
from datetime import date, datetime, time

import flet as ft

import state as st
from screens_food import MEALS, per_portion
from sheets import CATS, confirm, link, mounted, num, title, two
from theme import C, W, card, chip, field, money, muted, outline_btn, primary, segmented, txt

TASK_CATS = ["Personal", "Home", "Health", "Bills", "Shopping"]


# ----------------------------------------------------------------------------------------------- tasks
def task(x, t=None, day=0, cat="Personal", title_=""):
    """One form for a new task and for editing."""
    s = x.s
    new = t is None
    stt = dict(day=t["day"] if t else day, start=t["start"] if t else None, time=t["time"] if t else "", cat=t["cat"] if t else cat, prio=t["prio"] if t else 0,
               repeat=t["repeat"] if t else "", subs=[list(v) for v in t["subs"]] if t else [])
    name = field("What needs doing?", t["title"] if t else title_, autofocus=new)
    note = field("Note", t["note"] if t else "")
    sub_in = field("Add a step")
    holder = ft.Column(spacing=10, tight=True)

    def pick_date(e):
        def got(ev):
            v = ev.control.value
            if v:
                set_day((v.date() - date.today()).days)
        x.page.show_dialog(ft.DatePicker(value=datetime.combine(st.d(stt["day"]), time(12)), on_change=got))

    def pick_start(e):
        def got(ev):
            v = ev.control.value
            if v:
                stt["start"] = (v.date() - date.today()).days
                stt["day"] = max(stt["day"], stt["start"])
                build()
        x.page.show_dialog(ft.DatePicker(value=datetime.combine(st.d(stt["start"] if stt["start"] is not None else 0), time(12)), on_change=got))

    def set_day(v):
        stt["day"] = v
        if stt["start"] is not None and stt["start"] > v:
            stt["start"] = v
        build()

    def pick_time(e):
        def got(ev):
            v = ev.control.value
            if v:
                stt["time"] = v.strftime("%H:%M")
                build()
        x.page.show_dialog(ft.TimePicker(on_change=got))

    def add_sub(e):
        if sub_in.value:
            stt["subs"].append([sub_in.value, False])
            sub_in.value = ""
            build()

    def build():
        dayname = {0: "Today", 1: "Tomorrow"}.get(stt["day"], st.d(stt["day"]).strftime("%b %d").replace(" 0", " "))
        steps = [ft.Row(spacing=8, controls=[
            ft.Checkbox(value=v[1], on_change=lambda ev, v=v: v.__setitem__(1, ev.control.value), active_color=C["green"]),
            ft.Container(expand=True, content=txt(v[0], 14)),
            ft.IconButton(ft.Icons.CLOSE, icon_size=16, icon_color=C["muted"], on_click=lambda ev, i=i: (stt["subs"].pop(i), build()))])
            for i, v in enumerate(stt["subs"])]
        holder.controls = [
            muted("End date (due)", 13, weight=W.W_600),
            ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[
                chip("Today", stt["day"] == 0, lambda ev: set_day(0)), chip("Tomorrow", stt["day"] == 1, lambda ev: set_day(1)),
                chip("In a week", stt["day"] == 7, lambda ev: set_day(7)),
                chip(f"Pick a date · {dayname}" if stt["day"] not in (0, 1, 7) else "Pick a date", stt["day"] not in (0, 1, 7), pick_date)]),
            muted("Start date (optional)", 13, weight=W.W_600),
            ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[
                chip("No start date", stt["start"] is None, lambda ev: (stt.update(start=None), build())),
                chip("Starts " + st.d(stt["start"]).strftime("%b %d").replace(" 0", " ") if stt["start"] is not None else "Pick a start date", stt["start"] is not None, pick_start)]),
            ft.Row(spacing=8, controls=[chip(f"Reminder {stt['time']}" if stt["time"] else "+ Reminder", bool(stt["time"]), pick_time),
                                        chip("Important", bool(stt["prio"]), lambda ev: (stt.update(prio=1 - stt["prio"]), build()))]),
            ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[chip(c, stt["cat"] == c, lambda ev, c=c: (stt.update(cat=c), build())) for c in TASK_CATS]),
            ft.Row(spacing=8, controls=[chip(r or "No repeat", stt["repeat"] == r, lambda ev, r=r: (stt.update(repeat=r), build())) for r in ["", "Daily", "Weekly"]]),
            muted("Steps", 13, weight=W.W_600), *steps, ft.Row(spacing=8, controls=[ft.Container(expand=True, content=sub_in),
                                                                                     ft.IconButton(ft.Icons.ADD_CIRCLE, icon_color=C["green"], on_click=add_sub)])]
        if mounted(holder):
            holder.update()

    def save(e):
        if not (name.value or "").strip():
            return
        vals = dict(title=name.value.strip(), note=note.value or "", day=stt["day"], start=stt["start"], time=stt["time"], cat=stt["cat"], prio=stt["prio"],
                    repeat=stt["repeat"], subs=stt["subs"])
        if new:
            s["tasks"].append(st.tk(**vals))
        else:
            t.update(vals)
        if stt["time"] and s["reminders_on"]:
            st.notify(s, "task", vals["title"], f"Reminder at {stt['time']}")
        x.close()
        x.snack("Task saved" if not new else "Task added")
        x.refresh()

    def gone():
        s["tasks"].remove(t)
        x.snack("Deleted")
        x.refresh()

    def tomorrow(e):
        t["day"] += 1
        x.close()
        x.snack("Moved to tomorrow")
        x.refresh()

    build()
    ctrls = [title("New task" if new else "Task"), name, note, holder, primary("Add task" if new else "Save", save)]
    if not new:
        ctrls += [two(outline_btn("Tomorrow", tomorrow), outline_btn("Mark done", lambda e: (t.update(done=True), x.close(), x.refresh()))),
                  link("Delete", lambda e: (x.close(), confirm(x, f"Delete {t['title']}?", "Delete", gone)))]
    x.sheet(ctrls)


# ----------------------------------------------------------------------------------------------- food
def food(x, meal="Snack", preset=None):
    stt = dict(meal=meal, mult=1.0)
    name = field("What did you eat?", preset["name"] if preset else "", autofocus=not preset)
    kcal = field("kcal", str(preset["kcal"]) if preset else "", keyboard_type=ft.KeyboardType.NUMBER, expand=True)
    prot = field("protein g", str(preset["protein"]) if preset else "", keyboard_type=ft.KeyboardType.NUMBER, expand=True)
    base = (preset["kcal"], preset["protein"]) if preset else None
    holder = ft.Column(spacing=10, tight=True)

    def build():
        rows = [ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[chip(m, stt["meal"] == m, lambda e, m=m: (stt.update(meal=m), build())) for m in MEALS])]
        if base:
            rows.append(ft.Row(spacing=8, controls=[chip(f"{m:g}×", stt["mult"] == m, lambda e, m=m: setmult(m)) for m in (0.5, 1.0, 1.5, 2.0)]))
        holder.controls = rows
        if mounted(holder):
            holder.update()

    def setmult(m):
        stt["mult"] = m
        kcal.value, prot.value = str(round(base[0] * m)), str(round(base[1] * m))
        if mounted(kcal):
            kcal.update()
            prot.update()
        build()

    def add(e):
        if not name.value or not num(kcal):
            return
        x.s["meals"].append(dict(meal=stt["meal"], name=name.value, kcal=int(num(kcal)), protein=int(num(prot))))
        x.close()
        x.snack("Food added")
        x.refresh()

    build()
    x.sheet([title("Add food"), holder, name, two(kcal, prot), primary("Add food", add)])


def meal(x, m):
    s = x.s

    def gone(e):
        s["meals"].remove(m)
        x.close()
        x.snack("Removed")
        x.refresh()

    def save_food(e):
        if not any(f["name"] == m["name"] for f in s["foods"]):
            s["foods"].append(dict(name=m["name"], kcal=m["kcal"], protein=m["protein"], fav=False))
        x.close()
        x.snack("Saved to your foods")

    x.sheet([title(m["name"], f"{m['meal']} · {m['kcal']} kcal · {m['protein']} g protein"),
             outline_btn("Save to my foods", save_food, ft.Icons.BOOKMARK_BORDER), link("Remove", gone)])


def new_food(x):
    name = field("Food name", autofocus=True)
    kcal = field("kcal", keyboard_type=ft.KeyboardType.NUMBER, expand=True)
    prot = field("protein g", keyboard_type=ft.KeyboardType.NUMBER, expand=True)

    def add(e):
        if name.value and num(kcal):
            x.s["foods"].append(dict(name=name.value, kcal=int(num(kcal)), protein=int(num(prot)), fav=False))
            x.close()
            x.refresh()

    x.sheet([title("New food", "Saved to your foods"), name, two(kcal, prot), primary("Save food", add)])


def goals(x):
    s = x.s
    k, p = field("Calories a day", str(s["kcal_goal"]), keyboard_type=ft.KeyboardType.NUMBER), field("Protein g a day", str(s["protein_goal"]), keyboard_type=ft.KeyboardType.NUMBER)

    def save(e):
        s["kcal_goal"], s["protein_goal"] = int(num(k) or s["kcal_goal"]), int(num(p) or s["protein_goal"])
        x.close()
        x.refresh()

    def use(e):
        k.value = str(int(st.suggested_kcal(s)))
        if mounted(k):
            k.update()

    x.sheet([title("Daily goals"), k, p, outline_btn(f"Use suggested {int(st.suggested_kcal(s)):,} kcal", use, ft.Icons.AUTO_AWESOME), primary("Save", save)])


def recipe(x, r):
    s = x.s
    kc, pr = per_portion(r)
    stt = dict(meal="Dinner")
    holder = ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8)

    def chips():
        holder.controls = [chip(m, stt["meal"] == m, lambda e, m=m: (stt.update(meal=m), chips())) for m in MEALS]
        if mounted(holder):
            holder.update()

    def log(prepped=False):
        def f(e):
            if prepped:
                r["prepped"] -= 1
            s["meals"].append(dict(meal=stt["meal"], name=r["name"], kcal=kc, protein=pr))
            x.close()
            x.snack("Logged a portion")
            x.refresh()
        return f

    def cook(e):
        r["prepped"] += r["portions"]
        x.close()
        x.snack(f"Cooked: {r['portions']} portions ready")
        x.refresh()

    def shop(e):
        have = {t["title"] for t in s["tasks"] if t["cat"] == "Shopping" and not t["done"]}
        added = 0
        for n, _, _ in r["ingredients"]:
            if n not in have:
                s["tasks"].append(st.tk(n, 1, cat="Shopping"))
                added += 1
        x.close()
        x.snack(f"{added} items added to your shopping list")
        x.refresh()

    def gone():
        s["recipes"].remove(r)
        x.refresh()

    chips()
    ing = [ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[txt(n, 14), muted(f"{k} kcal", 13)]) for n, k, _ in r["ingredients"]]
    x.sheet([title(r["name"], f"{r['portions']} portions · {kc} kcal · {pr} g protein each"), card(ft.Column(spacing=6, controls=ing), pad=14, radius=18),
             holder, primary("Log one portion", log()),
             *( [outline_btn(f"Eat a ready portion ({r['prepped']} left)", log(True), ft.Icons.KITCHEN)] if r["prepped"] else []),
             two(outline_btn("Cooked a batch", cook, ft.Icons.SOUP_KITCHEN_OUTLINED), outline_btn("Shopping list", shop, ft.Icons.SHOPPING_CART_OUTLINED)),
             link("Delete recipe", lambda e: (x.close(), confirm(x, f"Delete {r['name']}?", "Delete", gone)))])


def new_recipe(x):
    name, portions = field("Recipe name", autofocus=True), field("Portions", "4", keyboard_type=ft.KeyboardType.NUMBER)
    lines = ft.TextField(multiline=True, min_lines=4, max_lines=6, hint_text="One ingredient per line:\nname, kcal, protein\nOats 100 g, 370, 13", border_radius=16,
                         bgcolor=C["card"], border_color=C["line"], color=C["ink"], hint_style=ft.TextStyle(color=C["muted"]))

    def add(e):
        ing = []
        for ln in (lines.value or "").splitlines():
            bits = [b.strip() for b in ln.split(",")]
            if len(bits) >= 2:
                try:
                    ing.append((bits[0], int(float(bits[1])), int(float(bits[2])) if len(bits) > 2 else 0))
                except ValueError:
                    pass
        if name.value and ing:
            x.s["recipes"].append(dict(name=name.value, portions=max(1, int(num(portions) or 1)), prepped=0, ingredients=ing))
            x.close()
            x.snack("Recipe saved")
            x.refresh()

    x.sheet([title("New recipe"), name, portions, lines, primary("Save recipe", add)])


# ----------------------------------------------------------------------------------------------- the + sheet
def presets(x):
    s = x.s

    def drop(i):
        def f(e):
            s["presets"].pop(i)
            x.close()
            x.presets_sheet()
        return f

    x.sheet([title("Presets", "One-tap entries"), *[ft.Row(controls=[
        ft.Container(expand=True, content=txt(f"{n} · {money(a)}" if a else n, 15)), ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_color=C["muted"], on_click=drop(i))])
        for i, (n, a) in enumerate(s["presets"])], muted("Add one from the + sheet with Save as preset.", 12)])


def add(x, kind=0, cat_="Personal", day=0):
    s = x.s
    stt = dict(kind=kind, need=True, cur="EUR", when=0, comment=False, project=None, cat="Food")
    price = ft.TextField(value="", hint_text="0.00", text_align=ft.TextAlign.CENTER, border=ft.InputBorder.NONE, text_size=44,
                         keyboard_type=ft.KeyboardType.NUMBER, autofocus=True, color=C["ink"], content_padding=0, width=190,
                         text_style=ft.TextStyle(weight=W.W_800, color=C["ink"]), hint_style=ft.TextStyle(color=C["line"]))
    desc, note = field("What was it?"), field("Comment")
    task_title = field("What needs doing?", autofocus=True)
    tstt = dict(day=day, cat=cat_)
    after = txt("", 13, C["muted"], text_align=ft.TextAlign.CENTER)
    btn = ft.Container(height=54, border_radius=18, bgcolor=C["green"], alignment=ft.Alignment.CENTER, content=txt("", 17, C["onaccent"], W.W_700))
    inner = ft.Column(spacing=14, tight=True)
    seg_host = ft.Container()

    def amount():
        return num(price) * st.RATES[stt["cur"]]

    def refresh(e=None):
        if stt["kind"] == 0:
            rest = st.left_today(s) - amount()
            after.value = (f"≈ {money(amount())} · " if stt["cur"] != "EUR" else "") + f"{money(rest)} left today after this"
            after.color = C["muted"] if rest >= 0 else C["orange"]
            btn.content.value, btn.opacity = (f"Add {money(amount())}" if amount() else "Add"), 1 if amount() else 0.45
        else:
            btn.content.value, btn.opacity = "Add task", 1 if (task_title.value or "").strip() else 0.45
        if mounted(inner):
            inner.update()
            btn.update()
            after.update()

    price.on_change = task_title.on_change = refresh

    def fill(n, a):
        def f(e):
            desc.value = n
            if a:
                price.value = f"{a:.2f}"
            build()
        return f

    def save_preset(e):
        if num(price) and desc.value:
            s["presets"].append((desc.value, amount()))
            build()
            x.snack("Preset saved")

    def commit(e):
        if stt["kind"] == 0:
            if st.locked(s):
                x.snack("Switch back to the current period first")
                return
            a = amount()
            if not a:
                return
            entry = st.ex(desc.value or stt["cat"], round(a, 2), stt["cat"], stt["need"], -stt["when"], note.value or "", stt["project"],
                          f"{num(price):g} {stt['cur']}" if stt["cur"] != "EUR" else None)

            def do():
                s["expenses"].insert(0, entry)
                x.close()
                x.snack(f"Added {money(a)}")
                x.refresh()

            if not stt["need"] and a >= s["mindful_limit"]:
                x.close()
                x.mindful_sheet(entry, do)
            else:
                do()
        else:
            t = (task_title.value or "").strip()
            if not t:
                return
            s["tasks"].append(st.tk(t, tstt["day"], cat=tstt["cat"]))
            x.close()
            x.snack("Task added")
            x.refresh()

    btn.on_click = commit

    def build():
        if stt["kind"] == 0:
            def nw(e):
                stt["need"] = not stt["need"]
                build()

            half = lambda lab, on: ft.Container(padding=ft.Padding(16, 8, 16, 8), bgcolor=C["ink"] if on else C["card"], on_click=nw,
                                                content=txt(lab, 14, C["ground"] if on else C["muted"], W.W_600))
            opts = [ft.Container(border_radius=22, border=ft.Border.all(1.3, C["line"]), clip_behavior=ft.ClipBehavior.HARD_EDGE,
                                 content=ft.Row(spacing=0, controls=[half("Need", stt["need"]), half("Want", not stt["need"])])),
                    chip("Today" if stt["when"] == 0 else "Yesterday", True, lambda e: (stt.update(when=1 - stt["when"]), build())),
                    chip("+ Comment" if not stt["comment"] else "Comment", stt["comment"], lambda e: (stt.update(comment=not stt["comment"]), build()))]
            inner.controls = [
                muted("Presets", 13, weight=W.W_600),
                ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[chip(f"{n} · {money(a)}" if a else n, tap=fill(n, a)) for n, a in s["presets"]]),
                card(ft.Column(spacing=0, horizontal_alignment=ft.CrossAxisAlignment.CENTER, controls=[
                    muted("Price", 14), ft.Row(alignment=ft.MainAxisAlignment.CENTER, spacing=6, controls=[
                        price, ft.PopupMenuButton(content=ft.Container(bgcolor=C["track"], border_radius=12, padding=ft.Padding(10, 6, 10, 6), content=txt(stt["cur"] + " ▾", 14, weight=W.W_700)),
                                                  items=[ft.PopupMenuItem(content=c, on_click=lambda e, c=c: (stt.update(cur=c), build())) for c in st.RATES])]), after]), pad=14, radius=24),
                desc,
                ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[chip(c, stt["cat"] == c, lambda e, c=c: (stt.update(cat=c), build())) for c in CATS]),
                ft.Row(wrap=True, spacing=8, run_spacing=8, controls=opts),
                note if stt["comment"] else ft.Container(),
                ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[chip("+ Project" if stt["project"] is None else "Project", stt["project"] is not None, lambda e: (stt.update(project=None), build()))] + [
                    chip(p["name"], stt["project"] == i, lambda e, i=i: (stt.update(project=i), build())) for i, p in enumerate(s["projects"])]) if s["projects"] else ft.Container(),
                btn, ft.Row(alignment=ft.MainAxisAlignment.CENTER, spacing=14, controls=[
                    ft.TextButton("Wait 48h", style=ft.ButtonStyle(color=C["green"]), on_click=lambda e: (x.close(), x.wish_add_sheet(desc.value or ""))),
                    ft.TextButton("Save as preset", style=ft.ButtonStyle(color=C["green"]), on_click=save_preset),
                    ft.TextButton("Edit presets", style=ft.ButtonStyle(color=C["green"]), on_click=lambda e: (x.close(), x.presets_sheet()))])]
        else:
            def setday(v):
                return lambda e: (tstt.update(day=v), build())
            inner.controls = [task_title, ft.Row(spacing=8, controls=[
                chip("Today", tstt["day"] == 0, setday(0)), chip("Tomorrow", tstt["day"] == 1, setday(1)), chip("In a week", tstt["day"] == 7, setday(7))]),
                ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[chip(c, tstt["cat"] == c, lambda e, c=c: (tstt.update(cat=c), build())) for c in TASK_CATS]),
                btn, outline_btn("More options", lambda e: (x.close(), x.task_sheet(None, tstt["day"], tstt["cat"], task_title.value or "")), ft.Icons.TUNE)]
        refresh()

    def pick(v):
        i = ["Expense", "Task", "Food"].index(v)
        if i == 2:
            x.close()
            x.food_sheet("Snack")
            return
        stt["kind"] = i
        seg_host.content = segmented(["Expense", "Task", "Food"], v, pick)
        build()
        seg_host.update()

    seg_host.content = segmented(["Expense", "Task", "Food"], ["Expense", "Task", "Food"][kind], pick)
    build()
    x.sheet([seg_host, inner], pad_top=0)
