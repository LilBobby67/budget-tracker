"""The Today screen."""
from datetime import date

import flet as ft

import state as st
from screens_tasks import task_row
from theme import C, W, bar, card, label, money, money0, muted, txt


def view(x):
    s = x.s
    left = st.left_today(s)
    frac = st.spent_today(s) / st.daily(s)
    over = left < 0
    tag, tagbg, tagfg = ("Over today", C["warnbg"], C["orange"]) if over else ("On track", C["mint"], C["ink"] if C["ground"] != "#F6F5F1" else C["hero"])
    top = card(ft.Column(spacing=8, controls=[
        ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
            txt("Left to spend today", 15, C["herosub"]),
            ft.Container(content=txt(tag, 13, tagfg, W.W_600), bgcolor=tagbg, padding=ft.Padding(12, 5, 12, 5), border_radius=20)]),
        ft.Row(vertical_alignment=ft.CrossAxisAlignment.END, spacing=8, controls=[
            txt(money(left), 46, C["herotext"], W.W_800),
            ft.Container(padding=ft.Padding(0, 0, 0, 8), content=txt(f"of {money(st.daily(s))}", 15, C["herosub"]))]),
        ft.ProgressBar(value=min(1, frac), color=C["mint"], bgcolor="#33FFFFFF", bar_height=8, border_radius=8),
        ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
            txt(f"{max(1, s['period_days'] - 15)} days to payday", 13, C["herosub"]), txt(f"{money0(st.spent_period(s))} spent", 14, C["herosub"])])]),
        pad=22, radius=28, bg=C["hero"], on_click=lambda e: x.breakdown_sheet())

    def tile(name, value, go=None):
        return card(ft.Column(spacing=2, controls=[muted(name), txt(value, 17, weight=W.W_700, no_wrap=True)]), pad=14, radius=20, expand=True, on_click=go)

    due = [b for b in s["bills"] if not b["paid"] and b["due"] <= 7]
    stats = ft.Row(spacing=10, controls=[
        tile("Savings", money0(sum(g["saved"] for g in s["goals"])), lambda e: (s.update(money_tab="Savings"), x.go(1))),
        tile("Bills due", f"{len(due)} · {money0(sum(b['amount'] for b in due))}", lambda e: (s.update(money_tab="Bills"), x.go(1))),
        tile("Wants", money0(st.wants_total(s)), lambda e: (s.update(money_tab="Spending", filter="Want"), x.go(1)))])
    todays = [t for t in s["tasks"] if t["day"] <= 0 and (not t["done"] or t["day"] == 0)][:4]
    tasks = card(ft.Column(spacing=2, controls=[
        label("Up next", "All tasks", lambda e: x.go(2)),
        *([task_row(x, t) for t in todays] or [muted("Nothing planned for today.")])]), pad=ft.Padding(18, 14, 18, 8))
    k, p = st.kcal(s), st.protein(s)
    food = ft.Container() if not s["food_on"] else card(ft.Column(spacing=10, controls=[
        ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
            txt("Food", 18, weight=W.W_700),
            ft.Text(spans=[ft.TextSpan(f"{k:,}", ft.TextStyle(size=16, weight=W.W_700, color=C["ink"])),
                           ft.TextSpan(f" / {s['kcal_goal']:,} kcal", ft.TextStyle(size=14, color=C["muted"]))])]),
        ft.Row(spacing=14, controls=[
            ft.Column(expand=True, spacing=4, controls=[muted("Calories", 12), bar(k / s["kcal_goal"], C["green"], 7)]),
            ft.Column(expand=True, spacing=4, controls=[muted(f"Protein {p} / {s['protein_goal']} g", 12), bar(p / s["protein_goal"], C["blue"], 7)])]),
        ft.Container(border=ft.Border.all(1.2, C["line"]), border_radius=14, padding=12, alignment=ft.Alignment.CENTER,
                     on_click=lambda e: (s.update(food_tab="Today"), x.go(3)),
                     content=txt("How did you feel today?" if s["mood"] is None else "Thanks for checking in", 14, weight=W.W_600))]),
        on_click=lambda e: x.go(3))
    unread = st.unseen(s)
    bell = ft.Stack(width=48, height=48, controls=[
        ft.Container(width=44, height=44, border_radius=22, bgcolor=C["card"], alignment=ft.Alignment.CENTER, on_click=lambda e: x.go_page("notifications"),
                     content=ft.Icon(ft.Icons.NOTIFICATIONS_NONE, size=22, color=C["ink"])),
        ft.Container(right=0, top=0, width=20, height=20, border_radius=10, bgcolor=C["orange"], alignment=ft.Alignment.CENTER,
                     content=txt(str(unread), 11, "white", W.W_700)) if unread else ft.Container()])
    avatar = ft.Container(width=44, height=44, border_radius=22, bgcolor=s["users"][0]["color"], alignment=ft.Alignment.CENTER,
                          on_click=lambda e: x.go_page("settings"), content=txt(s["user"][0], 17, "white", W.W_700))
    head = ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
        ft.Column(spacing=0, controls=[muted(date.today().strftime("%A, %b %d").replace(" 0", " "), 14), txt("Today", 30, weight=W.W_800)]),
        ft.Row(spacing=8, controls=[bell, avatar])])
    return ft.Column(expand=True, spacing=12, controls=[head, ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=12, controls=[top, stats, tasks, food])])
