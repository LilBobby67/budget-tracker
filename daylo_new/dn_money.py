"""Money features that were still only in the main app: choosing a period, editing an old one, payday and early payday,
work hours and the want limit, and the salary question when a new period starts by itself."""
from datetime import date

import flet as ft

import past_edit_ui
import salary_check
from budget_data_manager import calc_auto_work_hours, count_month_workdays, format_hours
from dn_screens import scroll_page, when
from dn_sheets import attempt, confirm, link, num, title
from dn_theme import C, W, card, chip, field, money, muted, outline_btn, primary, segmented, txt
from translations import nice_date


# ================================================================================================ periods
def period_sheet(x):
    """Every period there is, newest first: tap one to look at it (an old one opens read-only)."""
    m = x.m

    def pick(key):
        def f(e):
            x.close()
            if attempt(x, lambda: m.load_month(key)):
                if not m.view_mode:
                    m.sync_recurring_bills_for_current_month()
            x.refresh()
        return f

    rows = []
    for key in reversed(m.list_available_months()):
        on = key == m.active_display_month
        rows.append(ft.Container(on_click=pick(key), padding=ft.Padding(14, 12, 14, 12), border_radius=16, bgcolor=C["soft"] if on else None, content=ft.Row(controls=[
            ft.Icon(ft.Icons.CALENDAR_MONTH_OUTLINED, size=20, color=C["green"] if key == m.current_month else C["muted"]),
            ft.Column(expand=True, spacing=0, controls=[txt(m.format_period(key, compact=True), 15, weight=W.W_700 if on else W.W_500),
                                                        muted("Current period" if key == m.current_month else "Earlier period", 12)]),
            ft.Icon(ft.Icons.CHECK, color=C["green"]) if on else ft.Container()])))
    extra = [] if m.view_mode else [outline_btn(f"Payday: day {m.salary_day}", lambda e: (x.close(), x.go_page("payday")), ft.Icons.EVENT_REPEAT)]
    x.sheet([title("Periods", "An earlier period opens read-only. You can unlock it to fix a mistake."), ft.Column(spacing=2, controls=rows), *extra])


def old_period_banner(x):
    """Above the spending list of an old period: which one it is, unlock or save and cancel, and the way back."""
    m = x.m
    if not m.view_mode:
        return []
    p = x.cp()

    def locked():
        x.snack(past_edit_ui.locked_note(m, x.t))
        x.refresh()

    def saved():
        x.snack(x.t("past_saved_toast"))
        x.refresh()

    def to_current(e):
        past_edit_ui.lock_when_leaving(m, lambda: None)
        m.load_month(m.current_month)
        m.sync_recurring_bills_for_current_month()
        x.refresh()

    editing = past_edit_ui.editing(m)
    note = past_edit_ui.banner_text(m, x.t) if editing else "You are looking at an earlier period."
    buttons = past_edit_ui.edit_buttons(x.page, m, x.t, p, money, on_changed=x.refresh, on_locked=locked, on_saved=saved, size=13)
    return [card(ft.Column(spacing=10, controls=[
        ft.Row(spacing=10, controls=[ft.Icon(ft.Icons.HISTORY, color=C["orange"]), ft.Column(expand=True, spacing=0, controls=[
            txt(m.format_period(compact=True), 15, weight=W.W_700), muted(note, 12)])]),
        ft.Row(wrap=True, spacing=8, run_spacing=8, controls=[*buttons, ft.TextButton(content=txt("Back to the current period", 14, C["green"], W.W_700), on_click=to_current)])]),
        bg=C["warnbg"], pad=14, radius=20)]


# ================================================================================================ payday
def payday_page(x):
    m = x.m
    lang = m.language
    stt = x.prefs.setdefault("early_day", date.today())

    def set_day(d):
        def f(e):
            if attempt(x, lambda: m.set_salary_day(d)):
                x.snack(f"Payday is now day {m.salary_day}. This period: {m.format_period(compact=True)}")
                x.refresh()
        return f

    def pick_early(d):
        x.prefs["early_day"] = d
        x.refresh()

    def early(e):
        raw = x.prefs["early_day"].isoformat()
        ok, info = m.preview_early_payday(raw)
        if not ok or not isinstance(info, dict):
            x.snack(str(info))
            return
        if info.get("same_day_initial"):
            msg = x.t("dlg_early_confirm_initial_same_day", new_range=info["new_range"], next_payday=nice_date(lang, info["new_planned_next"]))
        else:
            msg = x.t("dlg_early_confirm_msg", close_end=nice_date(lang, info["close_end"]), old_range=info["old_range"], new_range=info["new_range"],
                      next_payday=nice_date(lang, info["new_planned_next"]))
        if info["moved_count"] > 0:
            msg += x.t("dlg_early_confirm_moved", count=info["moved_count"], early_date=nice_date(lang, info["early_date"]))
        if info.get("carryover", 0.0) > 0:
            msg += x.t("dlg_early_confirm_carryover", cur=m.currency, carryover=f"{info['carryover']:,.2f}", new_salary=f"{info['new_salary']:,.2f}")
        ask, read = salary_check.question(x.cp(), x.t, m.currency, m.default_salary) if salary_check.wanted(m) else (None, lambda: None)

        def go(ev):
            try:
                answer = read()
            except ValueError:
                return  # the field says what is wrong
            x.close()
            ok2, res = m.trigger_early_payday(raw)
            if ok2 and isinstance(res, tuple):
                salary_check.apply(m, answer)
                x.snack(f"A new period has started: {res[1]}")
            else:
                x.snack(str(res))
            x.stack = []
            x.refresh()

        x.sheet([title("Start the new period now?"), muted(msg, 13), *([ask] if ask else []), primary("Start the new period", go)])

    days = ft.Row(wrap=True, spacing=6, run_spacing=6, controls=[chip(str(d), d == m.salary_day, set_day(d)) for d in range(1, 32)])
    return scroll_page(x, "Payday", [
        card(ft.Column(spacing=10, controls=[txt("Day of the month you are paid", 16, weight=W.W_700), days,
                                             muted(f"This period: {m.format_period(compact=False)}. Next payday {nice_date(lang, m.display_planned_next_payday)}.", 12)])),
        card(ft.Column(spacing=10, controls=[txt("Paid early?", 16, weight=W.W_700),
                                             muted("Start the next period on the day the money came. The current one closes the day before.", 12),
                                             ft.Row(controls=[chip("Paid on " + when(stt), True, _date_tap(x, stt, pick_early))]),
                                             outline_btn("Start the new period", early, ft.Icons.FAST_FORWARD)]))])


def _date_tap(x, current, got):
    import dn_more
    return dn_more.pick_date(x, current, got)


# ================================================================================================ work hours and the want limit
def work_card(x):
    """Work hours turn a price into the hours it costs; the want limit caps spending on wants each period."""
    m = x.m
    month = m.get_workday_month()
    mode = x.prefs.setdefault("wh_mode", m.work_hours_mode)
    hours = field("Hours a month", format_hours(m.default_work_hours if m.work_hours_mode == "auto" else m.work_hours_per_month),
                  keyboard_type=ft.KeyboardType.NUMBER)
    want = field(f"Want limit a period ({m.currency})", f"{m.want_limit:g}" if m.want_limit > 0 else "", keyboard_type=ft.KeyboardType.NUMBER)

    def pick(v):
        x.prefs["wh_mode"] = "auto" if v == "Workdays" else "manual"
        x.refresh()

    def save(e):
        def go():
            if x.prefs["wh_mode"] == "auto":
                m.set_work_hours_mode("auto")
            elif (hours.value or "").strip():
                h = num(hours)
                if not 0 < h <= 744:
                    raise ValueError("Hours must be between 0 and 744.")
                m.set_work_hours(h)
            else:
                m.set_work_hours(None)
            m.set_want_limit(max(0.0, num(want)))
        if attempt(x, go, "Saved"):
            x.prefs.pop("wh_mode", None)
            x.refresh()

    auto = muted(f"{format_hours(calc_auto_work_hours(month))} h from {count_month_workdays(month)} workdays this month", 13)
    return card(ft.Column(spacing=10, controls=[
        txt("Work hours", 16, weight=W.W_700), muted("Used to show what a want costs in hours of work.", 12),
        segmented(["Workdays", "My own"], "Workdays" if mode == "auto" else "My own", pick), auto if mode == "auto" else hours,
        txt("Want limit", 16, weight=W.W_700), muted("Leave empty for no limit.", 12), want, primary("Save", save)]))


def after_rollover(x, rolled):
    """A new period started by itself: ask about the salary, as the main app does."""
    if salary_check.wanted(x.m):
        salary_check.ask_after_rollover(x.page, x.cp(), x.t, x.m, rolled[0], rolled[1], x.refresh)
    else:
        x.snack(f"A new period has started: {rolled[1]}")


# ================================================================================================ before money goes out
def budget_check(x, desc, price, go, exclude=None):
    """More than what is left for today: say what it does to the days ahead, then go on only if asked."""
    m = x.m
    if m.view_mode or m.get_effective_income() <= 0:
        go()
        return
    st = m.calculate_daily_budget(exclude_entry_id=exclude)
    if price <= st["daily_budget"] + 1e-9:
        go()
        return
    daily = max(0.0, st["daily_budget"])
    rest = st["remaining"] - price
    after = max(0.0, rest / st["days_left"]) if st["days_left"] else 0.0
    x.sheet([title("More than today's budget", desc), muted(
        f"{money(price)} is {money(price - daily)} over what is left for today ({money(daily)}). Afterwards {money(rest)} is left "
        f"for {st['days_left']} days: {money(after)} a day.", 14),
        ft.Row(spacing=10, controls=[ft.Container(expand=True, content=outline_btn("Cancel", lambda e: x.close())),
                                     ft.Container(expand=True, content=primary("Buy it", lambda e: (x.close(), go())))])])


def mindful_sheet(x, data, go):
    """A want, with the mindful pause on: what it costs in work and against the want limit, then wait, resist or buy."""
    m = x.m
    price, desc, cat = float(data["price"]), data["description"], data["category"]
    wants = sum(float(e.get("price", 0)) for e in m.entries if e.get("necessity") == "Unnecessary") + price
    facts = []
    if m.salary > 0:
        hourly = m.salary / (m.work_hours_per_month if m.work_hours_per_month > 0 else 168.0)
        facts.append(f"That is {price / hourly:.1f} hours of work, {price / m.salary * 100:.1f}% of this period's salary.")
    if m.want_limit > 0:
        facts.append(f"Wants would reach {money(wants)}: {money(wants - m.want_limit)} over your limit of {money(m.want_limit)}." if wants > m.want_limit
                     else f"Wants would reach {money(wants)} of your {money(m.want_limit)} limit ({wants / m.want_limit * 100:.0f}%).")
    else:
        facts.append(f"Wants this period would reach {money(wants)}.")

    def wait(e):
        x.close()
        if attempt(x, lambda: m.add_wishlist_item(dict(description=desc, price=price, category=cat, cooldown_hours=48)), "On the wishlist for 48 hours"):
            x.refresh()

    def resist(e):
        x.close()
        if attempt(x, lambda: m.log_resisted_impulse(desc, price, cat), f"Resisted. You kept {money(price)}"):
            x.refresh()

    def buy(e):
        x.close()
        budget_check(x, desc, price, go)

    x.sheet([title(desc, f"A want · {money(price)}"), card(ft.Column(spacing=6, controls=[muted(f, 13) for f in facts]), bg=C["soft"], pad=14, radius=18),
             txt("Do you really need it now?", 15, weight=W.W_600), primary("Wait 48 hours first", wait), outline_btn("I'll skip it", resist, ft.Icons.SHIELD_OUTLINED),
             outline_btn("Buy it anyway", buy, ft.Icons.SHOPPING_CART_OUTLINED)])


def resist_sheet(x):
    """Wanted something and let it go just now: count what was kept."""
    import dn_more
    m = x.m
    name, price = field("What did you not buy?", autofocus=True), field("Price", keyboard_type=ft.KeyboardType.NUMBER)
    stt = dict(cat="Shopping")
    holder = ft.Column(spacing=10, tight=True)

    def build():
        holder.controls = [dn_more.cat_chips(stt, build)]
        dn_more.host(holder)

    def save(e):
        if (name.value or "").strip() and num(price) > 0 and attempt(x, lambda: m.log_resisted_impulse(name.value.strip(), num(price), stt["cat"]),
                                                                     f"Well done. You kept {money(num(price))}"):
            x.close()
            x.refresh()

    build()
    x.sheet([title("I resisted", "Something you wanted and let go: it counts as money kept."), name, price, holder, primary("Count it", save)])


def resisted_list(x):
    """What was let go this period, each removable."""
    m = x.m

    def gone(r):
        if attempt(x, lambda: m.delete_resisted_item(r["id"]), "Removed"):
            x.refresh()

    from dn_theme import list_card, row_item
    rows = [ft.Row(controls=[ft.Container(expand=True, content=row_item(ft.Icons.SHIELD_OUTLINED, "green", r.get("description", ""), when(r.get("date", "")),
                                                                         money(float(r.get("price", 0))))),
                             ft.IconButton(ft.Icons.CLOSE, icon_size=16, icon_color=C["muted"], on_click=lambda e, r=r: gone(r))])
            for r in sorted(m.resisted, key=lambda r: str(r.get("date", "")), reverse=True)]
    return [muted("Resisted this period", 13, weight=W.W_600), list_card(rows)] if rows else []


# ================================================================================================ what the numbers mean
def numbers_sheet(x):
    """Where the figures on Today and Money come from, each in a line, with the way to change the income."""
    m = x.m
    s = m.compute_summary()
    d = s["daily_stats"]
    inc, rest = s["effective_income"], s["remaining_salary"]

    def line(name, value, sub, warn=False):
        return ft.Container(padding=ft.Padding(0, 9, 0, 9), content=ft.Row(spacing=12, controls=[
            ft.Column(expand=True, spacing=1, controls=[txt(name, 15, weight=W.W_600), muted(sub, 12)]),
            txt(value, 16, C["orange"] if warn else C["ink"], W.W_700)]))
    if s["is_initial_period"]:
        sal = "Money you had at the start, until the first payday"
    elif s["salary"] > 0:
        sal = f"{money(s['hourly_rate'])} an hour over {format_hours(s['work_hours_per_month'])} h" + (f" · {money(s['carryover'])} carried over" if s["carryover"] > 0 else "")
    else:
        sal = "No salary set"
    if inc > 0 and d["remaining"] > 0:
        day = (money(d["daily_budget"]), f"{money(d['remaining'])} left for {d['days_left']} days" + (f" · {money(d['held'])} held for planned buys" if d["held"] > 0 else ""), d["daily_budget"] < 0)
    elif inc > 0:
        day = (money(0), f"{money(abs(d['remaining']))} over for the {d['days_left']} days left", True)
    else:
        day = ("—", "Set your salary to see this", False)
    lim = s["want_limit"]
    wants = (f"{s['wants_spent'] / lim * 100:.0f}% of your {money(lim)} limit" if lim > 0
             else f"{(s['wants_spent'] / s['total_spent'] * 100) if s['total_spent'] else 0:.0f}% of all spending")
    rows = [line("Income", money(inc), sal + (f" · {money(s['extra_income_total'])} extra" if s["extra_income_total"] else "")),
            line("Spent", money(s["total_spent"]), f"Bills {money(s['bills_total'])} · everyday {money(s['everyday_total'])}"),
            line("Left this period", money(rest), (f"{rest / inc * 100:.1f}% of income kept" if rest >= 0 else f"{money(-rest)} over income") if inc > 0 else "Set your salary", rest < 0),
            line("For each day", *day),
            line("Wants", money(s["wants_spent"]), wants, lim > 0 and s["wants_spent"] > lim),
            line("Resisted", money(s["total_resisted"]), f"{s['resisted_count']} let go · {s['wishlist_count']} on the wishlist"),
            line("Savings", money(s["savings_balance"]), f"{money(s['savings_month_net'], True)} this period")]
    from dn_theme import list_card
    acts = [] if m.view_mode else [ft.Row(spacing=10, controls=[
        ft.Container(expand=True, content=outline_btn("Extra income", lambda e: (x.close(), x.income_sheet()), ft.Icons.ADD)),
        ft.Container(expand=True, content=outline_btn("Income", lambda e: (x.close(), x.go_page("budget")), ft.Icons.EDIT_OUTLINED))])]
    x.sheet([title("Your numbers", m.format_period(compact=False)), list_card(rows), *acts])


# ================================================================================================ month insights
def balance_card(x):
    """The money left, day by day through the period: solid up to today, faint after (what bills already planned will do)."""
    c = x.m.balance_curve()
    vals = c["balances"]
    if not vals:
        return []
    top, low = max(vals + [c["opening"], 1]), min(vals + [0])
    span = (top - low) or 1
    bars = ft.Row(spacing=1, height=110, vertical_alignment=ft.CrossAxisAlignment.END, controls=[
        ft.Container(expand=True, height=max(2, 100 * (v - low) / span), border_radius=2,
                     bgcolor=(C["orange"] if v < 0 else C["green"]) if i <= c["solid_until"] else C["mint"]) for i, v in enumerate(vals)])
    return [card(ft.Column(spacing=8, controls=[
        ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[txt("Balance through the period", 16, weight=W.W_700), muted(f"ends at {money(c['end'])}", 12)]),
        bars, ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[muted(when(c["dates"][0]), 11), muted(f"lowest {money(c['low'])} {when(c['low_date'])}", 11),
                                                                            muted(when(c["dates"][-1]), 11)])]))]


def insights(x):
    """A few plain sentences about this period."""
    m = x.m
    s = m.compute_summary()
    spent = s["total_spent"]
    if spent <= 0:
        return []
    days = max(1, (min(date.today(), m.period_end) - m.period_start).days + 1)
    cats = sorted(s["category_totals"].items(), key=lambda kv: -kv[1])
    wants = sorted(s["want_by_category"].items(), key=lambda kv: -kv[1])
    d = s["daily_stats"]
    lines = [("Average a day", f"{money(s['everyday_total'] / days)} on everyday spending over {days} days"),
             ("Most went to", f"{cats[0][0]}: {money(cats[0][1])}, {cats[0][1] / spent * 100:.0f}% of all" if cats else "—"),
             ("Needs and wants", f"{s['needs_spent'] / spent * 100:.0f}% needs, {s['wants_spent'] / spent * 100:.0f}% wants")]
    if wants:
        lines.append(("Biggest want", f"{wants[0][0]}: {money(wants[0][1])}"))
    if d.get("days_over"):
        lines.append(("Days over budget", f"{d['days_over']} so far this period"))
    lines.append(("Resisted", f"{money(s['total_resisted'])} kept in {s['resisted_count']} times" if s["resisted_count"] else "Nothing let go yet: try the wishlist"))
    return [card(ft.Column(spacing=10, controls=[txt("This period", 16, weight=W.W_700)] + [
        ft.Column(spacing=1, controls=[muted(a, 12), txt(b, 14, weight=W.W_600)]) for a, b in lines]))]


# ================================================================================================ savings
def savings_figures(x):
    """This month, the usual month, and how long the savings would cover the needs."""
    st = x.m.get_savings_stats()
    runway = st["runway_months"]

    def tile(name, value, sub=""):
        return ft.Container(expand=True, content=card(ft.Column(spacing=1, controls=[muted(name, 12), txt(value, 17, weight=W.W_700), *([muted(sub, 11)] if sub else [])]),
                                                       pad=14, radius=20))
    series = st["monthly_series"]
    top = max([abs(v[1]) for v in series] + [1])
    from dn_more import MONTHS
    chart = ft.Row(spacing=0, height=110, vertical_alignment=ft.CrossAxisAlignment.END, controls=[
        ft.Column(expand=True, spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.END, controls=[
            muted(f"{round(net):+}" if net else "", 10),
            ft.Container(width=18, height=max(3, 70 * abs(net) / top), border_radius=6, bgcolor=C["green"] if net >= 0 else C["orange"]),
            muted(MONTHS[int(key[5:7]) - 1], 11)]) for key, net, *_ in series])
    streak = st["streak_months"]
    return [ft.Row(spacing=10, vertical_alignment=ft.CrossAxisAlignment.START, controls=[
        tile("This month", money(st["this_month_net"], True)), tile("Usual month", money(st["avg_monthly"]), f"{streak} month{'s' if streak != 1 else ''} in a row"),
        tile("Would last", f"{runway:.1f}" if runway else "—", "months of your needs")]),
            card(ft.Column(spacing=10, controls=[txt("Saved each month", 16, weight=W.W_700), chart]))]


def savings_forecast(x):
    """Where the savings go with interest: no more deposits, the same pace, or a bit more each month."""
    from budget_data_manager import project_savings_growth
    m = x.m
    st = m.get_savings_stats()
    apy = field("Interest a year %", f"{m.savings_apy:g}", keyboard_type=ft.KeyboardType.NUMBER, expand=True)
    years = field("Years", str(m.savings_proj_years), keyboard_type=ft.KeyboardType.NUMBER, expand=True)
    extra = field("And more each month", f"{m.savings_proj_extra:g}" if m.savings_proj_extra else "", keyboard_type=ft.KeyboardType.NUMBER)
    g = project_savings_growth(st["total_balance"], st["avg_monthly"], m.savings_proj_extra, m.savings_apy, m.savings_proj_years)

    def save(e):
        if attempt(x, lambda: m.set_savings_projection_prefs(num(apy), int(num(years) or 5), num(extra))):
            x.refresh()

    def line(name, value, colour=None):
        return ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[muted(name, 13), txt(money(value), 15, colour, W.W_700)])
    return [card(ft.Column(spacing=10, controls=[
        txt(f"In {m.savings_proj_years} years", 16, weight=W.W_700),
        line("Without more deposits", g["no_contrib"][-1]), line(f"At your pace ({money(st['avg_monthly'])} a month)", g["same_pace"][-1]),
        *([line(f"With {money(m.savings_proj_extra)} more a month", g["boosted_pace"][-1], C["green"])] if m.savings_proj_extra else []),
        ft.Row(spacing=10, controls=[apy, years]), extra, outline_btn("Work it out", save, ft.Icons.CALCULATE_OUTLINED)]))]


def saving_sheet(x, e):
    """One savings deposit or withdrawal: what it was, and a way to delete it."""
    m = x.m

    def gone():
        if attempt(x, lambda: m.delete_savings_entry(e["id"]), "Deleted"):
            x.refresh()
    kind = "Deposit" if e.get("type") == "deposit" else "Withdrawal"
    x.sheet([title(f"{kind} · {money(float(e.get('amount', 0)))}", " · ".join(b for b in (when(e.get("date")), str(e.get("note") or "")) if b)),
             link("Delete", lambda ev: (x.close(), confirm(x, f"Delete this {kind.lower()}?", "Delete", gone)))])


PAGES = dict(payday=payday_page)
SHEETS = dict(numbers=numbers_sheet, period=period_sheet, resist=resist_sheet, saving=saving_sheet)
