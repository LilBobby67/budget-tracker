"""Food: Today, Eating, Recipes, Body."""
import flet as ft

import state as st
from theme import C, W, bar, card, field, label, list_card, muted, outline_btn, primary, row_item, screen_header, segmented, txt

MEALS = ["Breakfast", "Lunch", "Dinner", "Snack"]
MOODS = ["😞", "😕", "😐", "🙂", "😄"]
TABS = ["Today", "Eating", "Recipes", "Body"]


def view(x):
    s = x.s

    def pick(v):
        s["food_tab"] = v
        x.refresh()

    body = {"Today": today, "Eating": eating, "Recipes": recipes, "Body": body_tab}[s["food_tab"]](x)
    return ft.Column(expand=True, spacing=12, controls=[
        screen_header("Food", "Today"), segmented(TABS, s["food_tab"], pick),
        ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=12, controls=body)])


def macro(name, val, goal, color):
    return ft.Column(expand=True, spacing=4, controls=[
        ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[muted(name, 12), txt(f"{val}/{goal}", 12, weight=W.W_600)]),
        bar(val / goal, color, 7)])


def today(x):
    s = x.s
    k, p = st.kcal(s), st.protein(s)
    ring = ft.Stack(width=120, height=120, controls=[
        ft.ProgressRing(value=min(1, k / s["kcal_goal"]), width=120, height=120, stroke_width=11, color=C["green"] if k <= s["kcal_goal"] else C["orange"], bgcolor=C["track"]),
        ft.Container(width=120, height=120, alignment=ft.Alignment.CENTER, content=ft.Column(
            spacing=0, alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[txt(f"{k:,}", 24, weight=W.W_800), muted(f"of {s['kcal_goal']:,}", 12)]))])
    top = card(ft.Row(spacing=18, controls=[ring, ft.Column(expand=True, spacing=14, controls=[
        macro("Protein g", p, s["protein_goal"], C["blue"]),
        macro("Left kcal", max(0, s["kcal_goal"] - k), s["kcal_goal"], C["amber"])])]), pad=18, radius=26,
        on_click=lambda e: x.goals_sheet())
    meals = []
    for m in MEALS:
        items = [e for e in s["meals"] if e["meal"] == m]
        meals.append(label(m, f"{sum(e['kcal'] for e in items)} kcal · Add", lambda ev, m=m: x.food_sheet(m)) if items else label(m, "Add", lambda ev, m=m: x.food_sheet(m)))
        if items:
            meals.append(list_card([row_item(ft.Icons.RESTAURANT, "green", e["name"], f"{e['protein']} g protein", f"{e['kcal']} kcal",
                                             on_tap=lambda ev, e=e: x.meal_sheet(e)) for e in items]))
    water = card(ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
        ft.Column(spacing=2, controls=[txt("Water", 16, weight=W.W_700), muted(f"{s['water']} of 8 glasses", 13)]),
        ft.Row(spacing=8, controls=[
            ft.IconButton(ft.Icons.REMOVE_CIRCLE_OUTLINE, icon_color=C["muted"], on_click=lambda e: _water(x, -1)),
            ft.IconButton(ft.Icons.ADD_CIRCLE, icon_color=C["blue"], icon_size=32, on_click=lambda e: _water(x, 1))])]))
    mood = card(ft.Column(spacing=10, controls=[txt("How did you feel today?", 16, weight=W.W_700), ft.Row(
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
            ft.Container(on_click=lambda e, i=i: _mood(x, i), width=52, height=52, border_radius=26, alignment=ft.Alignment.CENTER,
                         bgcolor=C["soft"] if s["mood"] == i else None, border=ft.Border.all(1.5, C["green"] if s["mood"] == i else C["line"]),
                         content=txt(m, 24)) for i, m in enumerate(MOODS)])]))
    return [top, outline_btn("Add food", lambda e: x.food_sheet("Snack"), ft.Icons.ADD), *meals, water, mood]


def _water(x, n):
    x.s["water"] = max(0, x.s["water"] + n)
    x.refresh()


def _mood(x, i):
    x.s["mood"] = i
    x.snack("Noted. Thanks for checking in")
    x.refresh()


def eating(x):
    s = x.s
    q = ft.TextField(hint_text="Search foods", prefix_icon=ft.Icons.SEARCH, border_radius=16, bgcolor=C["card"], border_color=C["line"],
                     color=C["ink"], hint_style=ft.TextStyle(color=C["muted"]), content_padding=ft.Padding(12, 12, 12, 12))
    box = ft.Column(spacing=12)

    def fill(ev=None):
        needle = (q.value or "").lower()
        favs = [f for f in s["foods"] if f["fav"] and needle in f["name"].lower()]
        rest = [f for f in s["foods"] if not f["fav"] and needle in f["name"].lower()]

        def line(f):
            return ft.Container(on_click=lambda e, f=f: x.food_sheet("Snack", f), padding=ft.Padding(0, 9, 0, 9), content=ft.Row(spacing=12, controls=[
                ft.Container(width=40, height=40, border_radius=13, alignment=ft.Alignment.CENTER, bgcolor=ft.Colors.with_opacity(0.14, C["amber"]),
                             content=ft.Icon(ft.Icons.RESTAURANT_MENU, size=20, color=C["amber"])),
                ft.Column(expand=True, spacing=1, controls=[txt(f["name"], 15, weight=W.W_600), muted(f"{f['protein']} g protein · {f['kcal']} kcal", 12)]),
                ft.IconButton(ft.Icons.STAR if f["fav"] else ft.Icons.STAR_BORDER, icon_color=C["amber"], on_click=lambda e, f=f: _fav(x, f))]))

        box.controls = []
        if favs:
            box.controls += [label("Favourites"), list_card([line(f) for f in favs])]
        box.controls += [label("All foods", f"{len(rest)}"), list_card([line(f) for f in rest]) if rest else muted("No match.")]
        if ev is not None:
            box.update()

    q.on_change = fill
    fill()
    return [q, box, outline_btn("New food", lambda e: x.new_food_sheet(), ft.Icons.ADD)]


def _fav(x, f):
    f["fav"] = not f["fav"]
    x.refresh()


def per_portion(r):
    return sum(i[1] for i in r["ingredients"]) // r["portions"], sum(i[2] for i in r["ingredients"]) // r["portions"]


def recipes(x):
    s = x.s
    rows = []
    for r in s["recipes"]:
        kc, pr = per_portion(r)
        rows.append(row_item(ft.Icons.MENU_BOOK_OUTLINED, "green", r["name"], f"{r['portions']} portions · {pr} g protein"
                             + (f" · {r['prepped']} ready in the fridge" if r["prepped"] else ""), f"{kc} kcal", "per portion",
                             on_tap=lambda ev, r=r: x.recipe_sheet(r)))
    return [card(ft.Column(spacing=4, controls=[txt("Cook once, eat a few times", 16, weight=W.W_700),
                                                muted("Save a recipe, cook it in batches, and log a portion in one tap. Missing ingredients go to your shopping list.", 13)])),
            list_card(rows) if rows else muted("No recipes yet."), outline_btn("New recipe", lambda e: x.new_recipe_sheet(), ft.Icons.ADD)]


def body_tab(x):
    s = x.s
    ws = s["weights"]
    now, start = ws[-1][1], ws[0][1]
    lo, hi = min(w for _, w in ws) - 0.5, max(w for _, w in ws) + 0.2
    chart = ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.END, height=140, controls=[
        ft.Column(spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.END, controls=[
            muted(f"{w:.1f}", 10),
            ft.Container(width=26, height=max(8, 100 * (w - lo) / (hi - lo)), border_radius=10, bgcolor=C["green"] if i == len(ws) - 1 else C["mint"],
                         on_click=lambda e, i=i: _drop_weight(x, i)),
            muted("now" if o >= -1 else f"{abs(o) // 7}w", 10)]) for i, (o, w) in enumerate(ws)])
    top = card(ft.Column(spacing=6, controls=[
        ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[muted("Weight"), txt(f"{now - start:+.1f} kg since the start", 12, C["green"], W.W_700)]),
        txt(f"{now:.1f} kg", 38, weight=W.W_800), chart,
        ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[muted(f"Start {start:.1f}"), muted(f"Goal {s['weight_goal']:.1f}")]),
        muted("Tap a bar to remove that weighing.", 11)]), pad=20, radius=26)
    w = field("Today's weight, kg", keyboard_type=ft.KeyboardType.NUMBER)

    def log(e):
        try:
            v = float(w.value.replace(",", "."))
        except (ValueError, AttributeError):
            return
        s["weights"] = [p for p in ws if p[0] != 0] + [(0, v)]
        x.snack("Weight saved")
        x.refresh()

    b = st.bmi(s)
    band = "Under" if b < 18.5 else "Healthy" if b < 25 else "Over" if b < 30 else "High"
    stats = ft.Row(spacing=10, controls=[
        card(ft.Column(spacing=2, controls=[muted("BMI"), txt(f"{b:.1f}", 20, weight=W.W_700), muted(band, 12)]), pad=14, radius=20, expand=True),
        card(ft.Column(spacing=2, controls=[muted("To goal"), txt(f"{max(0, now - s['weight_goal']):.1f} kg", 20, weight=W.W_700),
                                            muted(f"~{round(max(0, now - s['weight_goal']) / 0.15)} weeks", 12)]), pad=14, radius=20, expand=True),
        card(ft.Column(spacing=2, controls=[muted("Target"), txt(f"{st.suggested_kcal(s):,.0f}", 20, weight=W.W_700), muted("kcal a day", 12)]), pad=14, radius=20, expand=True)])
    return [top, stats, card(ft.Column(spacing=10, controls=[txt("Log weight", 16, weight=W.W_700), w, primary("Save", log)])),
            outline_btn("About you and goals", lambda e: x.go_page("food_settings"), ft.Icons.TUNE)]


def _drop_weight(x, i):
    if len(x.s["weights"]) > 2:
        x.s["weights"].pop(i)
        x.snack("Removed")
        x.refresh()
