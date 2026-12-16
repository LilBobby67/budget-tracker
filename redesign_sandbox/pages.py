"""Full pages that cover the tabs: notifications and settings."""
import flet as ft

import theme
import state as st
from sheets import mounted
from theme import C, W, card, chip, field, icon_tile, list_card, money, money0, muted, outline_btn, primary, segmented, txt


def back_header(x, title, back=lambda x: None):
    return ft.Row(spacing=4, controls=[
        ft.IconButton(ft.Icons.ARROW_BACK_IOS_NEW, icon_size=18, icon_color=C["ink"], on_click=lambda e: x.back()),
        txt(title, 22, weight=W.W_800)])


def notifications(x):
    s = x.s
    icons = dict(bill=(ft.Icons.RECEIPT_LONG_OUTLINED, "orange"), task=(ft.Icons.CHECKLIST, "blue"),
                 checkin=(ft.Icons.FAVORITE_BORDER, "green"), info=(ft.Icons.INFO_OUTLINE, "grey"))

    def line(n):
        ic, tone = icons[n["kind"]]

        def tap(e):
            n["seen"] = True
            x.refresh()

        return ft.Container(on_click=tap, padding=ft.Padding(0, 10, 0, 10), content=ft.Row(spacing=12, controls=[
            icon_tile(ic, tone), ft.Column(expand=True, spacing=1, controls=[txt(n["title"], 15, weight=W.W_700 if not n["seen"] else W.W_500),
                                                                           muted(n["sub"], 12)]),
            ft.Container(width=9, height=9, border_radius=5, bgcolor=C["orange"] if not n["seen"] else None)]))

    def clear(e):
        for n in s["notifications"]:
            n["seen"] = True
        x.refresh()

    return ft.Column(expand=True, spacing=12, controls=[
        back_header(x, "Notifications"),
        ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=12, controls=[
            list_card([line(n) for n in s["notifications"]]) if s["notifications"] else muted("All caught up."),
            outline_btn("Mark all as read", clear, ft.Icons.DONE_ALL)])])



def appearance(x):
    s = x.s

    def mode(dark):
        def f(e):
            s["dark"] = dark
            x.restyle()
        return f

    def accent(name):
        def f(e):
            s["accent"] = name
            x.restyle()
        return f

    def tile(dark, lab):
        on = s["dark"] == dark
        bg, fg = ("#141815", "#EEF0EC") if dark else ("#F6F5F1", "#1C1B19")
        return ft.Container(expand=True, on_click=mode(dark), height=96, border_radius=20, bgcolor=bg, padding=14,
                            border=ft.Border.all(2.5, C["green"] if on else C["line"]), content=ft.Column(spacing=8, controls=[
                                ft.Container(height=10, width=50, border_radius=5, bgcolor=C["green"]),
                                ft.Container(height=8, border_radius=4, bgcolor=fg, opacity=0.25), txt(lab, 13, fg, W.W_600)]))

    sw = [ft.Container(on_click=accent(n), width=46, height=46, border_radius=23, bgcolor=v[1] if s["dark"] else v[0],
                       border=ft.Border.all(3, C["ink"]) if n == s["accent"] else None,
                       content=ft.Icon(ft.Icons.CHECK, color="white", size=22) if n == s["accent"] else None, alignment=ft.Alignment.CENTER)
          for n, v in theme.ACCENTS.items()]
    return ft.Column(expand=True, spacing=12, controls=[back_header(x, "Appearance"), ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=12, controls=[
        card(ft.Column(spacing=12, controls=[txt("Mode", 16, weight=W.W_700), ft.Row(spacing=12, controls=[tile(False, "Light"), tile(True, "Dark")])])),
        card(ft.Column(spacing=12, controls=[txt("Accent colour", 16, weight=W.W_700), ft.Row(spacing=10, wrap=True, controls=sw)]))])])



def language(x):
    s = x.s

    def lang(v):
        def f(e):
            s["language"] = v
            x.refresh()
        return f

    def cur(code, sym):
        def f(e):
            s["currency"] = code
            theme.CURRENCY.update(symbol=sym, code=code)
            x.refresh()
        return f

    return ft.Column(expand=True, spacing=12, controls=[back_header(x, "Language and currency"), ft.Column(expand=True, spacing=12, controls=[
        muted("Language (only shown, not translated here)"),
        ft.Row(spacing=8, controls=[chip(l, s["language"] == l, lang(l)) for l in ["English", "Eesti", "Русский"]]),
        muted("Currency"),
        ft.Row(spacing=8, controls=[chip(c, s["currency"] == c, cur(c, sym)) for c, sym in [("EUR", "€"), ("USD", "$"), ("GBP", "£")]])])])



def row(icon, title, sub, tap, tone="green"):
    return ft.Container(on_click=tap, padding=ft.Padding(0, 10, 0, 10), content=ft.Row(spacing=12, controls=[
        icon_tile(icon, tone), ft.Column(expand=True, spacing=1, controls=[txt(title, 15, weight=W.W_600), muted(sub, 12)]),
        ft.Icon(ft.Icons.CHEVRON_RIGHT, color=C["muted"])]))


def switch_row(icon, title, sub, value, on_change):
    return ft.Container(padding=ft.Padding(0, 8, 0, 8), content=ft.Row(spacing=12, controls=[
        icon_tile(icon, "green"), ft.Column(expand=True, spacing=1, controls=[txt(title, 15, weight=W.W_600), muted(sub, 12)]),
        ft.Switch(value=value, active_color=C["green"], on_change=on_change)]))


def scroll_page(x, title, controls):
    return ft.Column(expand=True, spacing=12, controls=[back_header(x, title), ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=12, controls=controls)])


def settings(x):
    s = x.s
    me = s["users"][0]

    def food_toggle(e):
        s["food_on"] = e.control.value
        if not s["food_on"] and s["tab"] == 3:
            s["tab"] = 0
        x.refresh()

    return scroll_page(x, "Settings", [
        card(ft.Row(spacing=14, controls=[
            ft.Container(width=54, height=54, border_radius=27, bgcolor=me["color"], alignment=ft.Alignment.CENTER, content=txt(s["user"][0], 22, "white", W.W_700)),
            ft.Column(spacing=1, controls=[txt(s["user"], 18, weight=W.W_700), muted(s["email"] or "Not signed in", 13)])])),
        list_card([row(ft.Icons.PALETTE_OUTLINED, "Appearance", f"{'Dark' if s['dark'] else 'Light'} · {s['accent']}", lambda e: x.go_page("appearance")),
                   row(ft.Icons.PEOPLE_OUTLINE, "People", f"{len(s['users'])} on this device", lambda e: x.go_page("users")),
                   row(ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED, "Money and budget", f"{money0(st.daily(s))} a day · payday on the {s['payday']}", lambda e: x.go_page("budget")),
                   row(ft.Icons.NOTIFICATIONS_NONE, "Reminders", "On" if s["reminders_on"] else "Off", lambda e: x.go_page("reminders")),
                   switch_row(ft.Icons.RESTAURANT, "Food section", "Log calories, recipes and weight", s["food_on"], food_toggle),
                   *([row(ft.Icons.MONITOR_WEIGHT_OUTLINED, "About you and goals", f"{s['kcal_goal']:,} kcal · goal {s['weight_goal']:g} kg", lambda e: x.go_page("food_settings"))] if s["food_on"] else [])]),
        list_card([row(ft.Icons.SYNC, "Sync", s["email"] and "Up to date" or "Off", lambda e: x.go_page("sync")),
                   row(ft.Icons.BACKUP_OUTLINED, "Backup and restore", "Save everything to a file", lambda e: x.go_page("backup")),
                   row(ft.Icons.TRANSLATE, "Language and currency", f"{s['language']} · {s['currency']}", lambda e: x.go_page("language")),
                   row(ft.Icons.SYSTEM_UPDATE_ALT, "Updates", f"Last checked: {s['last_check']}", lambda e: x.go_page("updates"))]),
        list_card([row(ft.Icons.WAVING_HAND_OUTLINED, "Show the welcome tour again", "", lambda e: x.start_onboarding())]),
        muted("Daylo redesign sandbox · invented data", 12)])


def budget(x):
    s = x.s
    lim = field("Ask me to pause for wants over", f"{s['mindful_limit']:g}", keyboard_type=ft.KeyboardType.NUMBER)
    days = field("Days in a period", str(s["period_days"]), keyboard_type=ft.KeyboardType.NUMBER)

    def save(e):
        try:
            s["mindful_limit"], s["period_days"] = float(lim.value), max(7, min(62, int(float(days.value))))
        except ValueError:
            return
        x.snack("Saved")
        x.back()

    return scroll_page(x, "Money and budget", [
        card(ft.Column(spacing=6, controls=[muted("Spendable this period"), txt(money(st.budget(s)), 34, weight=W.W_800),
                                            muted(f"{money(st.daily(s))} a day · income {money0(st.income(s))} − bills {money0(st.fixed_bills(s))} − savings {money0(s['savings_plan'])}", 12)])),
        outline_btn("Change income and savings", lambda e: x.income_sheet(), ft.Icons.EDIT_OUTLINED),
        muted("Mindful pause", 13, weight=W.W_600), lim, muted("Period length", 13, weight=W.W_600), days, primary("Save", save)])


def reminders(x):
    s = x.s
    t = field("Evening check-in time", s["checkin_time"])

    def tog(e):
        s["reminders_on"] = e.control.value
        x.refresh()

    def save(e):
        s["checkin_time"] = t.value or s["checkin_time"]
        x.snack("Saved")

    def test(e):
        st.notify(s, "task", "Test reminder", "This is how a reminder looks")
        x.snack("Check the bell on the Today screen")

    return scroll_page(x, "Reminders", [list_card([switch_row(ft.Icons.NOTIFICATIONS_ACTIVE_OUTLINED, "Task reminders", "Bills, tasks and the evening check-in", s["reminders_on"], tog)]),
                                        t, primary("Save time", save), outline_btn("Send a test reminder", test, ft.Icons.SEND_OUTLINED)])


def food_settings(x):
    s = x.s
    p = s["profile"]
    age, height, goalw = field("Age", str(p["age"]), keyboard_type=ft.KeyboardType.NUMBER), field("Height, cm", str(p["height"]), keyboard_type=ft.KeyboardType.NUMBER), \
        field("Goal weight, kg", f"{s['weight_goal']:g}", keyboard_type=ft.KeyboardType.NUMBER)
    holder = ft.Column(spacing=10)

    def build():
        holder.controls = [
            muted("Sex (used for the estimate)", 13, weight=W.W_600), segmented(["Female", "Male"], p["sex"], lambda v: (p.update(sex=v), build())),
            muted("Activity", 13, weight=W.W_600), ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[chip(v, p["activity"] == v, lambda e, v=v: (p.update(activity=v), build())) for v in ["Low", "Light", "Active", "Athletic"]]),
            muted("Goal", 13, weight=W.W_600), ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[chip(v, p["goal"] == v, lambda e, v=v: (p.update(goal=v), build())) for v in ["Lose faster", "Lose slowly", "Maintain", "Gain slowly"]]),
            card(ft.Column(spacing=2, controls=[muted("Suggested calories a day"), txt(f"{int(st.suggested_kcal(s)):,} kcal", 24, weight=W.W_800), muted(f"BMI now {st.bmi(s):.1f}", 12)]), pad=14, radius=20)]
        if mounted(holder):
            holder.update()

    def save(e):
        try:
            p["age"], p["height"], s["weight_goal"] = int(float(age.value)), int(float(height.value)), float(goalw.value)
        except ValueError:
            return
        s["kcal_goal"] = int(st.suggested_kcal(s))
        x.snack("Saved. Calorie goal updated")
        x.back()

    build()
    return scroll_page(x, "About you and goals", [age, height, goalw, holder, primary("Save and update goal", save)])


def users(x):
    s = x.s
    name = field("Add someone")
    palette = ["#3C6E9E", "#B4541A", "#6C3E8E", "#2F5D50", "#9A4B2E"]

    def add(e):
        if name.value:
            s["users"].append(dict(name=name.value, color=palette[len(s["users"]) % 5]))
            x.refresh()

    def drop(u):
        def f(e):
            if len(s["users"]) > 1:
                s["users"].remove(u)
                if s["user"] == u["name"]:
                    s["user"] = s["users"][0]["name"]
                x.refresh()
        return f

    def recolor(u):
        def f(e):
            u["color"] = palette[(palette.index(u["color"]) + 1) % 5] if u["color"] in palette else palette[0]
            x.refresh()
        return f

    def row_(u):
        mine = u["name"] == s["user"]

        def pick(e):
            s["user"] = u["name"]
            x.refresh()

        return ft.Container(padding=ft.Padding(0, 7, 0, 7), content=ft.Row(spacing=10, controls=[
            ft.Container(width=40, height=40, border_radius=20, bgcolor=u["color"], alignment=ft.Alignment.CENTER, on_click=recolor(u), content=txt(u["name"][0], 16, "white", W.W_700)),
            ft.Container(expand=True, on_click=pick, content=ft.Column(spacing=0, controls=[txt(u["name"], 15, weight=W.W_600), muted("Using now" if mine else "Tap to switch · tap the circle for another colour", 11)])),
            ft.Icon(ft.Icons.CHECK_CIRCLE, color=C["green"]) if mine else ft.Container(),
            ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_color=C["muted"], on_click=drop(u)) if len(s["users"]) > 1 else ft.Container()]))

    return scroll_page(x, "People", [list_card([row_(u) for u in s["users"]]), name, primary("Add person", add), muted("Each person has their own data and sync account.", 12)])


def sync(x):
    s = x.s
    mail, pw, rk = field("Email"), field("Password", password=True, can_reveal_password=True), field("Recovery key (to restore)")

    def login(e):
        if "@" in (mail.value or ""):
            s["email"], s["synced"], s["last_check"] = mail.value, True, "just now"
            x.snack("Signed in. Everything is up to date")
            x.refresh()

    def out(e):
        s["email"], s["synced"] = "", False
        x.refresh()

    if s["email"]:
        return scroll_page(x, "Sync", [card(ft.Column(spacing=10, controls=[
            ft.Row(controls=[ft.Icon(ft.Icons.CLOUD_DONE, color=C["green"], size=30), txt("Up to date", 18, weight=W.W_700)]), muted(s["email"]),
            muted("Data is encrypted on this device before it leaves. The sandbox does not talk to any server.", 12)])),
            primary("Sync now", lambda e: x.snack("Synced a moment ago")), outline_btn("Sign out", out), outline_btn("Change password", lambda e: x.snack("Sandbox: not wired"))])
    return scroll_page(x, "Sync", [muted("Sign in to keep your data on all your devices. Only invited addresses can sign up."), mail, pw, primary("Sign in", login),
                                   outline_btn("Forgot password", lambda e: x.snack("A reset code would be sent by email")), muted("Restore from the online copy", 12), rk])


def backup(x):
    return scroll_page(x, "Backup and restore", [
        card(ft.Column(spacing=6, controls=[txt("Save everything to a file", 16, weight=W.W_700), muted("Budget, tasks, food and settings in one file you choose.", 13)])),
        primary("Save backup", lambda e: x.snack("Sandbox: nothing is written")), outline_btn("Restore from a file", lambda e: x.snack("Sandbox: nothing is read")),
        muted("The app also keeps rolling snapshots, and offers the latest one if a data file ever gets damaged.", 12)])


def updates(x):
    s = x.s

    def check(e):
        s["last_check"] = "just now"
        x.snack("You are on the latest version")
        x.refresh()

    return scroll_page(x, "Updates", [card(ft.Column(spacing=4, controls=[txt("Daylo sandbox", 18, weight=W.W_700), muted(f"Last checked: {s['last_check']}")])),
                                      primary("Check for updates", check), muted("Updates are signed and checked before they are installed.", 12)])


def onboarding(x):
    s = x.s
    stp = s.setdefault("ob_step", 0)
    sal = s.setdefault("ob_sal", field("Monthly salary", "2200", keyboard_type=ft.KeyboardType.NUMBER))

    def nxt(e):
        if stp == 1:
            try:
                s["income"] = float(sal.value)
            except ValueError:
                return
        if stp == 3:
            s["onboarded"] = True
            x.stack = []
            x.go(0)
            return
        s["ob_step"] = stp + 1
        x.refresh()

    heads = [("Welcome to Daylo", "Money, tasks and food in one calm place."), ("Your income", "We turn it into a daily amount you can spend."),
             ("Pick a look", "You can change this any time."), ("All set", "Add your first entry with the + button.")]
    body = [ft.Container(height=40)]
    if stp == 0:
        body += [ft.Container(alignment=ft.Alignment.CENTER, content=ft.Image(src="logo_mark.png", width=96, height=96)),
                 *[ft.Row(spacing=12, controls=[icon_tile(i, "green"), txt(tt, 15)]) for i, tt in [(ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED, "See what is left to spend today"), (ft.Icons.CHECKLIST, "Keep tasks and bills together"), (ft.Icons.RESTAURANT, "Log food if you want to")]]]
    elif stp == 1:
        body += [sal, muted("Payday is the 1st by default. You can change it later in Settings.")]
    elif stp == 2:
        body += [ft.Row(spacing=10, wrap=True, controls=[ft.Container(width=46, height=46, border_radius=23, bgcolor=v[0], on_click=lambda e, n=n: (s.update(accent=n), x.restyle()),
                                                                      border=ft.Border.all(3, C["ink"]) if n == s["accent"] else None) for n, v in __import__("theme").ACCENTS.items()]),
                 segmented(["Light", "Dark"], "Dark" if s["dark"] else "Light", lambda v: (s.update(dark=v == "Dark"), x.restyle()))]
    else:
        body += [card(ft.Column(spacing=4, controls=[txt(f"{money(st.daily(s))} a day", 28, weight=W.W_800), muted("is what you can spend, after bills and savings.")]))]
    dots = ft.Row(alignment=ft.MainAxisAlignment.CENTER, spacing=6, controls=[ft.Container(width=22 if i == stp else 8, height=8, border_radius=4, bgcolor=C["green"] if i == stp else C["line"]) for i in range(4)])
    return ft.Column(expand=True, spacing=12, controls=[txt(heads[stp][0], 30, weight=W.W_800), muted(heads[stp][1], 15), ft.Column(expand=True, spacing=14, controls=body), dots,
                                                        primary("Get started" if stp == 3 else "Next", nxt), ft.Container(height=8)])


PAGES = dict(notifications=notifications, settings=settings, appearance=appearance, users=users, budget=budget, sync=sync, language=language,
             reminders=reminders, food_settings=food_settings, backup=backup, updates=updates, onboarding=onboarding)
