"""Food section screens and dialogs, shared by the PC and Android apps.

Views: "today" (log a day), "library" (own foods, recipes and meals), "progress" (eating statistics),
"body" (weight, goal and BMI).
"""

from __future__ import annotations

import os

from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple

import flet as ft
import flet.canvas as cv

from budget_data_manager import contrast_text_for_bg, parse_amount
from charts import build_vertical_bar_chart, hue as tone, make_responsive_canvas, paint, with_alpha
from nutrition_data import (
    ACTIVITY, ADULT_AGE, BREAK_WEEKS, FLOOR, KINDS, MAX_PORTIONS, MEALS, MOOD_TAGS, WORKOUTS, Nutrition, bmi, bmi_body_fat, bmi_category, healthy_weights, meal_for_hour, recipe_per100,
    recipe_totals, scaled, tape_body_fat, waist_category, eating_out,
)
from translations import SHORT_MONTHS, SHORT_WEEKDAYS, format_short_date
from ui_kit import ink, TimeField, form_sheet, has_inputs, heading, menu_pill, option_chip, titled

VIEWS = ("today", "library", "progress", "body")
PROTEIN_HUE, CARBS_HUE, FAT_HUE, WATER_HUE = "#10B981", "#F59E0B", "#EC4899", "#0EA5E9"
_HUES = {"protein": PROTEIN_HUE, "carbs": CARBS_HUE, "fat": FAT_HUE}


WORKOUT_ICONS = {
    "gym": ft.Icons.FITNESS_CENTER_ROUNDED, "run": ft.Icons.DIRECTIONS_RUN_ROUNDED,
    "walk": ft.Icons.DIRECTIONS_WALK_ROUNDED, "bike": ft.Icons.DIRECTIONS_BIKE_ROUNDED,
    "swim": ft.Icons.POOL_ROUNDED, "sport": ft.Icons.SPORTS_TENNIS_ROUNDED, "other": ft.Icons.MORE_HORIZ_ROUNDED,
}
MOODS = (  # rating 1 to 5: face and colour
    (ft.Icons.SENTIMENT_VERY_DISSATISFIED, "#EF4444"), (ft.Icons.SENTIMENT_DISSATISFIED, "#F97316"),
    (ft.Icons.SENTIMENT_NEUTRAL, "#EAB308"), (ft.Icons.SENTIMENT_SATISFIED, "#84CC16"),
    (ft.Icons.SENTIMENT_VERY_SATISFIED, "#10B981"),
)
BMI_HUES = {"under": "#0EA5E9", "normal": "#10B981", "over": "#F59E0B", "obese": "#EF4444"}
WAIST_HUES = {"low": "#0EA5E9", "healthy": "#10B981", "raised": "#F59E0B", "high": "#EF4444"}


def _num(value: float) -> str:
    return f"{value:,.0f}" if abs(value) >= 10 or value == int(value) else f"{value:.1f}"


RUSSIAN_UNITS = {"kcal": "ккал", "g": "г", "ml": "мл", "kg": "кг"}


class _Screen:
    def __init__(self, page, data_mgr, store: Nutrition, p, t, mobile: bool, size, on_changed):
        self.page, self.data_mgr, self.store = page, data_mgr, store
        self.p, self.t, self.mobile, self.size, self.on_changed = p, t, mobile, size, on_changed

    # --- small parts ---

    def unit(self, name: str) -> str:
        """kcal, g, ml or kg as the chosen language writes it."""
        russian = getattr(self.data_mgr, "language", "en") == "ru"
        return RUSSIAN_UNITS[name] if russian else name

    def text(self, value: str, points: float = 12.5, color: str = "", bold: bool = False, **kw) -> ft.Text:
        weight = ft.FontWeight.BOLD if bold else None
        color = color or self.p["text"]
        return ft.Text(value, size=self.size(points), color=ink(color), weight=weight, **kw)

    def muted(self, value: str, points: float = 11.5, **kw) -> ft.Text:
        return self.text(value, points, self.p["muted"], **kw)

    def button(self, label: str, on_click, filled: bool = False, icon=None) -> ft.Control:
        p = self.p
        color = contrast_text_for_bg(p["primary"]) if filled else p["text"]
        content: ft.Control = self.text(label, 12.5, color, True)
        if icon:
            content = titled(icon, content, self.size(16))
            content.controls[0].color = color
        shape = ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8))
        if filled:
            return ft.FilledButton(content=content, bgcolor=p["primary"], style=shape, on_click=on_click)
        return ft.OutlinedButton(content=content, style=shape, on_click=on_click)

    def icon_button(self, icon, on_click, tooltip: str = "", color: str = "", points: float = 18) -> ft.IconButton:
        return ft.IconButton(icon=icon, icon_size=self.size(points), icon_color=color or self.p["muted"], tooltip=tooltip or None, on_click=on_click)

    def card(self, controls: List[ft.Control], **kw) -> ft.Container:
        return ft.Container(
            content=ft.Column(controls, spacing=8, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
            bgcolor=self.p["surface"], border=ft.Border.all(1, self.p["border"]), border_radius=12, padding=14, **kw,
        )

    def field(self, label: str, value: Any = "", number: bool = False, **kw) -> ft.TextField:
        if isinstance(value, (int, float)):
            value = f"{value:g}" if value else ""
        return ft.TextField(
            label=label, value=value, color=self.p["text"],
            keyboard_type=ft.KeyboardType.NUMBER if number else ft.KeyboardType.TEXT, **kw,
        )

    def read(self, field: ft.TextField, required: bool = False) -> Optional[float]:
        """The number typed, 0 for an empty optional field, None (with the field marked) if wrong."""
        raw = (field.value or "").strip().replace(",", ".")
        try:
            value = parse_amount(raw) if raw else 0.0
            if value < 0 or (required and value <= 0):
                raise ValueError
        except (ValueError, TypeError):
            field.error = self.t("food_bad_number")
            self.page.update()
            return None
        field.error = None
        return float(value)

    def measurements(self) -> None:
        """Everything BMI and body fat are worked out from."""
        body, today = self.store.data["body"], date.today()
        height = self.field(self.t("food_height"), self.store.data["height_cm"], number=True)
        born = self.field(self.t("food_birth_year"), body["birth_year"], number=True)
        sex = ft.Dropdown(
            label=self.t("food_sex"), value=body["sex"] or "none",
            options=[ft.DropdownOption(key=k, text=self.t(f"food_sex_{k}")) for k in ("female", "male", "none")],
        )
        tape = {k: self.field(self.t(f"food_{k}"), body[k], number=True) for k in ("waist", "neck", "hip")}
        lower = ft.Checkbox(label=self.t("food_lower_limits"), value=body["lower_limits"])
        allowed = {height: (100, 250), born: (today.year - 110, today.year - 5),
                   tape["waist"]: (40, 250), tape["neck"]: (20, 80), tape["hip"]: (50, 250)}

        def save(e) -> None:
            values = {}
            for box, (low, high) in allowed.items():
                number = self.read(box)
                if number is None:
                    return
                if number and not low <= number <= high:
                    box.error = self.t("food_out_of_range", low=low, high=high)
                    self.page.update()
                    return
                values[box] = number
            self.store.set_height(values[height])
            self.store.set_body(
                sex="" if sex.value == "none" else sex.value, birth_year=int(values[born]),
                lower_limits=bool(lower.value), **{k: round(values[box], 1) for k, box in tape.items()},
            )
            self.close()

        self.dialog(
            ft.Icons.STRAIGHTEN, self.t("food_measurements"),
            [height, born, sex, self.muted(self.t("food_tape_help"), 10.5), *tape.values(), lower,
             self.muted(self.t("food_lower_help"), 10.5),
             self.muted(self.t("food_private_help"), 10.5)],
            self.t("food_save"), save,
        )

    def meal_dropdown(self, value: str) -> ft.Dropdown:
        return ft.Dropdown(
            label=self.t("food_meal"), value=value,
            options=[ft.DropdownOption(key=m, text=self.t(f"food_meal_{m}")) for m in MEALS],
        )

    def macro_line(self, values: Dict[str, float]) -> str:
        short = {"protein": "food_p_short", "carbs": "food_c_short", "fat": "food_f_short"}
        parts = [f"{_num(values.get('kcal', 0))} {self.unit('kcal')}"]
        parts += [f"{self.t(short[k])} {_num(values.get(k, 0))}" for k in self.store.shown_macros()]
        return " · ".join(parts)

    def portion_label(self, label: str) -> str:
        return self.t(label) if label.startswith("food_unit_") else label

    def pill(self, label: str, on: bool, on_click) -> ft.Container:
        """One of a row of choices."""
        return ft.Container(
            content=self.text(self.t(label), 11.5, self.p["primary"] if on else self.p["muted"], on),
            expand=True, ink=True, on_click=on_click, border_radius=8, padding=ft.Padding(2, 8, 2, 8),
            alignment=ft.Alignment(0, 0), bgcolor=with_alpha(self.p["primary"], 0.14) if on else None,
            border=ft.Border.all(1, self.p["primary"] if on else self.p["border"]),
        )

    # --- which way is good: under the target while dieting, up to it while building ---

    def left_hue(self, left: float) -> str:
        return self.p["danger"] if left < 0 and not self.store.building() else self.p["primary"]

    def left_word(self, left: float) -> str:
        if self.store.building():
            return self.t("food_kcal_to_go" if left >= 0 else "food_kcal_above")
        return self.t("food_kcal_left" if left >= 0 else "food_kcal_over")

    def day_hue(self, day: str, kcal: float, limit: float) -> str:
        """A day's bar in a week chart: marked when over, or when building and a finished day fell short."""
        if not limit:
            return self.p["primary"]
        missed = 0 < kcal < limit * 0.9 and day < date.today().isoformat() if self.store.building() else kcal > limit
        return self.p["danger"] if missed else self.p["primary"]

    def bank_note(self, bank: float) -> ft.Control:
        if self.store.building():
            key = "food_bank_short" if bank > 0 else "food_bank_above"
        else:
            key = "food_bank_saved" if bank >= 0 else "food_bank_spent"
        return self.muted(self.t(key, kcal=_num(abs(bank))))

    # --- dialogs ---

    def narrow_form(self) -> bool:
        """Little room per letter on the phone: things side by side are stacked."""
        return self.mobile and (self.data_mgr.ui_scale > 1.15 or (self.page.width or 400) < 350)

    def dialog(self, icon, title: str, controls: List[ft.Control], ok_label: str = "", on_ok=None, other: tuple = (),
               corner: Optional[ft.Control] = None) -> None:
        head: ft.Control
        sheet = self.mobile and has_inputs(controls)  # a form slides up; a question stays a popup
        head = heading(icon, self.text(title, 18, bold=True)) if sheet else heading(icon, self.text(title, 15, bold=True), 32)
        if corner is not None:  # a button at the title's right, under it when there is little room
            if self.narrow_form():
                head = ft.Column([head, ft.Row([corner], alignment=ft.MainAxisAlignment.END)], spacing=6, tight=True)
            else:
                head.expand = True
                head = ft.Row([head, corner], spacing=8)
        if sheet:
            ok = None
            if ok_label:
                color = contrast_text_for_bg(self.p["primary"])
                ok = ft.FilledButton(content=self.text(ok_label, 14, color, True), bgcolor=self.p["primary"], on_click=on_ok)
            lesser = tuple(self.button(label, action) for label, action in other)
            self.page.show_dialog(form_sheet(self.p, head, controls, ok, lesser, self.narrow_form()))
            return
        actions: List[ft.Control] = [ft.TextButton(content=self.text(self.t("cal_cancel")), on_click=lambda e: self.page.pop_dialog())]
        actions += [ft.TextButton(content=self.text(label, color=self.p["primary_text"]), on_click=action) for label, action in other]
        if ok_label:
            actions.append(self.button(ok_label, on_ok, filled=True))
        self.page.show_dialog(
            ft.AlertDialog(
                modal=True,
                scrollable=True,  # as tall as its content; a scrolling Column would take the whole screen
                bgcolor=self.p["surface"],
                shape=ft.RoundedRectangleBorder(radius=14),
                inset_padding=ft.Padding(16, 24, 16, 24) if self.mobile else None,  # phone: labels need the width
                title=head,
                content=ft.Container(
                    width=400,
                    content=ft.Column(
                        controls, spacing=10, tight=True,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    ),
                ),
                actions=actions,
            )
        )

    def log_day(self) -> str:
        """The day on screen, but never a future one: food is logged when it is eaten."""
        return min(self.store.day, date.today().isoformat())

    def close(self, count: int = 1) -> None:
        for _ in range(count):
            self.page.pop_dialog()
        self.on_changed()

    # --- picking and logging food ---

    def shortcuts(self, tab: str, meal: str, on_pick: Callable[[Dict[str, Any]], None]) -> List[ft.Control]:
        """The Pinned, Meals or Recent list; + opens the window where the entry is checked and logged."""
        lang = self.data_mgr.language

        def line(name: str, note: str, add) -> ft.Control:
            return ft.Container(
                padding=ft.Padding(8, 2, 0, 2),
                content=ft.Row(
                    [
                        ft.Column([self.text(name, 13), self.muted(note, 10.5)], spacing=0, expand=True, tight=True),
                        self.add_button(add),
                    ],
                    spacing=6,
                ),
            )

        def food_line(food) -> ft.Control:
            grams = self.store.usual_grams(food)
            return line(food["name"], f"{_num(grams)} {self.unit('g')} \u00b7 {_num(round(scaled(food, grams)['kcal']))} {self.unit('kcal')}",
                        lambda e: on_pick(food))

        def meal_line(saved: Dict[str, Any]) -> ft.Control:
            kcal = sum(float(i.get("kcal", 0) or 0) for i in saved["items"])
            return line(saved["name"], f"{_num(round(kcal))} {self.unit('kcal')} \u00b7 {', '.join(i['name'] for i in saved['items'])}",
                        lambda e: self.saved_meal(saved))

        if tab == "pinned":
            rows, none = [food_line(f) for f in self.store.pinned_foods(lang)], self.t("food_no_pinned")
        elif tab == "meals":
            rows, none = [meal_line(m) for m in self.store.data["meals"]], self.t("food_no_meals")
        else:
            rows = [food_line(f) for f in self.store.recent_foods(meal, lang, limit=20)]
            none = self.t("food_no_recent", meal=self.t(f"food_meal_{meal}"))
        return rows or [self.muted(none)]

    def add_button(self, on_click) -> ft.IconButton:
        return self.icon_button(ft.Icons.ADD_CIRCLE_OUTLINE, on_click, self.t("food_log"), self.p["primary"], 22)

    def saved_meal(self, saved: Dict[str, Any]) -> None:
        """Check a saved meal, and which meal of the day it goes to, before logging it."""
        meal_dd = self.meal_dropdown(saved["meal"])
        kcal = sum(float(i.get("kcal", 0) or 0) for i in saved["items"])
        contents = [self.muted(f"{i['name']} \u00b7 {_num(i['grams'])} {self.unit('g')}" if i.get("grams") else i["name"], 11.5)
                    for i in saved["items"]]

        def save(e) -> None:
            self.store.log_meal(self.log_day(), saved["id"], meal_dd.value or "")
            self.close(2)

        self.dialog(ft.Icons.RESTAURANT, saved["name"],
                    [*contents, self.text(f"{_num(round(kcal))} {self.unit('kcal')}", 14, bold=True), meal_dd], self.t("food_log"), save)

    def pick_food(self, on_pick: Callable[[Dict[str, Any]], None], meal: str = "") -> None:
        """Search dialog over own foods, recipes and the basic list; ``meal`` adds tabs for one-tap logging."""
        results = ft.Column([], spacing=2, scroll=ft.ScrollMode.AUTO)
        tabs = ft.Row([], spacing=4, visible=bool(meal))
        tab = ("pinned" if self.store.pinned_foods(self.data_mgr.language) else "all") if meal else "all"

        def tab_button(name: str) -> ft.Control:
            def choose(e):
                nonlocal tab
                tab = name
                fill()
                tabs.update()
                results.update()

            on = name == tab
            return ft.Container(
                content=self.text(self.t(f"food_tab_{name}"), 11.5, self.p["primary"] if on else self.p["muted"], on),
                expand=True, ink=True, on_click=choose, border_radius=8, padding=ft.Padding(2, 8, 2, 8),
                alignment=ft.Alignment(0, 0), bgcolor=with_alpha(self.p["primary"], 0.14) if on else None,
                border=ft.Border.all(1, self.p["primary"] if on else self.p["border"]),
            )

        def row(food) -> ft.Control:
            pinned = food["key"] in self.store.data["pinned"]

            def pin(e, key=food["key"]):
                self.store.toggle_pin(key)
                fill()
                results.update()

            return ft.Container(
                padding=ft.Padding(8, 2, 0, 2),
                content=ft.Row(
                    [
                        ft.Column(
                            [self.text(food["name"], 13), self.muted(f"{self.macro_line(food)} / 100 {self.unit('g')}", 10.5)],
                            spacing=0, expand=True, tight=True,
                        ),
                        self.icon_button(
                            ft.Icons.PUSH_PIN if pinned else ft.Icons.PUSH_PIN_OUTLINED, pin,
                            self.t("food_pin"), self.p["primary"] if pinned else "", 16,
                        ),
                        self.add_button(lambda e, f=food: on_pick(f)),
                    ],
                    spacing=6,
                ),
            )

        def fill() -> None:
            query = (search.value or "").strip()
            tabs.visible = bool(meal) and not query  # a search looks through everything
            tabs.controls = [tab_button(n) for n in ("pinned", "meals", "recent", "all")] if meal else []
            if tab != "all" and not query:
                results.controls = self.shortcuts(tab, meal, on_pick)
                return
            found = self.store.search(query, self.data_mgr.language)
            results.controls = [row(f) for f in found] or [self.muted(self.t("food_nothing_found"))]

        def typed(e) -> None:
            fill()
            if meal:  # without one the tabs are not in the dialog, and updating them crashes
                tabs.update()
            results.update()

        search = ft.TextField(hint_text=self.t("food_search"), prefix_icon=ft.Icons.SEARCH, color=self.p["text"], on_change=typed, autofocus=not self.mobile)
        fill()
        new_food = self.button(
            self.t("food_new_food"), lambda e: (self.page.pop_dialog(), self.edit_food()), filled=True, icon=ft.Icons.ADD)
        self.dialog(ft.Icons.ADD, self.t("food_add"), [new_food, search, *([tabs] if meal else []), ft.Container(results, height=(360 if self.mobile else 440) if meal else 300)])

    def portion(self, food: Dict[str, Any], meal: str, depth: int = 1) -> None:
        """How much of the picked food; ``depth`` = dialogs to close after logging."""
        grams = self.field(self.t("food_grams"), round(self.store.usual_grams(food), 1), number=True)
        meal_dd = self.meal_dropdown(meal)
        preview = self.text("", 14, bold=True)

        def refresh(e=None) -> None:
            try:
                amount = max(0.0, float((grams.value or "0").replace(",", ".")))
            except ValueError:
                amount = 0.0
            preview.value = self.macro_line(scaled(food, amount))
            if e is not None:
                preview.update()

        def use(amount: float):
            def handler(e):
                grams.value = f"{amount:g}"
                refresh()
                self.page.update()
            return handler

        grams.on_change = refresh
        chips: List[ft.Control] = []
        for label, size in food.get("portions", []):
            name = self.portion_label(label)
            chips += [ft.OutlinedButton(content=self.text(f"{n} × {name}", 11.5), on_click=use(n * size)) for n in (1, 2)]
        chips += [ft.OutlinedButton(content=self.text(f"{g} {self.unit('g')}", 11.5), on_click=use(g)) for g in (50, 100, 200)]

        def save(e) -> None:
            amount = self.read(grams, required=True)
            if amount is None:
                return
            self.store.log_food(self.log_day(), meal_dd.value or meal, food, amount)
            self.close(depth)

        refresh()
        controls = [grams, ft.Row(chips, wrap=True, spacing=6, run_spacing=6), meal_dd, preview]
        self.dialog(ft.Icons.RESTAURANT, food["name"], controls, self.t("food_log"), save)

    def add_expense(self, name: str, cost: float) -> None:
        if cost > 0 and not self.data_mgr.view_mode:
            self.data_mgr.add_entry({
                "description": name or self.t("food_section"), "price": cost, "category": "Food",
                "type": "Everyday Expense", "necessity": "Essential", "date": date.today().isoformat(),
            })

    def add_food(self, meal: str = "") -> None:
        meal = meal or meal_for_hour(datetime.now().hour)
        self.pick_food(lambda food: self.portion(food, meal, depth=2), meal)

    def quick_add(self, meal: str = "") -> None:
        meal = meal or meal_for_hour(datetime.now().hour)
        name = self.field(self.t("food_name_optional"))
        kcal = self.field(self.unit("kcal"), "", number=True, autofocus=True)
        protein = self.field(self.t("food_protein_g"), "", number=True)
        carbs = self.field(self.t("food_carbs_g"), "", number=True)
        fat = self.field(self.t("food_fat_g"), "", number=True)
        meal_dd = self.meal_dropdown(meal)
        price = self.field(f"{self.t('ph_price_plain')} ({self.data_mgr.currency})", "", number=True)  # half a row: short
        show_price = self.log_day() == date.today().isoformat() and not self.data_mgr.view_mode
        shown = self.store.shown_macros()
        macros = {"protein": protein, "carbs": carbs, "fat": fat}
        presets = eating_out(self.data_mgr.language)
        kcal100 = self.field(f"{self.unit('kcal')} / 100 {self.unit('g')}", "", number=True, expand=True)
        weight = self.field(self.t("food_grams"), "", number=True, expand=True)
        macros100 = {k: self.field(f"{self.t(f'food_{k}_g')} / 100 {self.unit('g')}", "", number=True) for k in macros}
        total = self.text("", 13.5, self.p["text"], True)
        total_pill = ft.Container(  # the running total in its own tinted box, clear of the fields around it
            content=total, bgcolor=with_alpha(self.p["primary"], 0.10), border_radius=10,
            padding=ft.Padding(12, 9, 12, 9), alignment=ft.Alignment(0, 0),
            margin=ft.Margin(0, 2, 0, 6),
        )
        per100 = bool(self.store.data["quick_per100"])

        def stack(controls) -> ft.Column:
            return ft.Column(controls, spacing=10, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        # On the phone the macro boxes and the price wait behind chips, so the popup opens short
        chips_on = {"macros": bool(self.store.data["quick_macros"]) and bool(shown), "price": False}
        preset_used = False
        if self.mobile:
            total_macros = stack([macros[k] for k in shown])
            weight_macros = stack([macros100[k] for k in shown])
            by_total = stack([kcal])
            by_weight = stack([ft.Row([kcal100, weight], spacing=8), total_pill])
        else:
            by_total = stack([kcal, *(macros[k] for k in shown)])
            by_weight = stack([ft.Row([kcal100, weight], spacing=8), *(macros100[k] for k in shown), total_pill])
        modes = ft.Row([], spacing=4)

        def number(box: ft.TextField) -> float:
            try:
                return max(0.0, float((box.value or "0").replace(",", ".")))
            except ValueError:
                return 0.0

        def weighed() -> Dict[str, float]:
            food = {"kcal": number(kcal100), **{k: number(box) for k, box in macros100.items()}}
            return scaled(food, number(weight))

        def total_line(values: Dict[str, float]) -> str:
            parts = [f"{_num(values.get('kcal', 0))} {self.unit('kcal')}"]
            if not self.mobile or chips_on["macros"]:
                parts += [f"{_num(values.get(k, 0))} {self.unit('g')} {self.t(f'food_{k}').lower()}" for k in shown]
            return " · ".join(parts)

        def refresh(e=None) -> None:
            total.value = total_line(weighed())
            if e is not None:
                total.update()

        def choose(by_100: bool) -> None:
            nonlocal per100
            per100 = by_100
            by_total.visible, by_weight.visible = not per100, per100
            if self.mobile:
                total_macros.visible = chips_on["macros"] and not per100
                weight_macros.visible = chips_on["macros"] and per100
            modes.controls = [mode_button("food_by_total", False), mode_button("food_by_100", True)]

        def mode_button(label: str, value: bool) -> ft.Control:
            def pick(e) -> None:
                choose(value)
                self.page.update()

            return self.pill(label, value == per100, pick)

        for box in (kcal100, weight, *macros100.values()):
            box.on_change = refresh
        refresh()
        choose(per100)

        def fill(index: int) -> None:
            nonlocal preset_used
            preset_used = True
            item = presets[index]
            choose(False)  # a preset is a whole portion
            name.value, kcal.value, kcal.error = item["name"], str(item["kcal"]), None
            for key, box in macros.items():  # the hidden ones too, so the entry is complete
                box.value = str(item[key])
            preset_help.visible = True  # the note on how rough these are, only once one is used
            self.page.update()

        preset_help = self.muted(self.t("food_presets_help"), 10.5)
        options = [(i, f"{item['emoji']} {item['name']}") for i, item in enumerate(presets)]
        corner = None
        if self.mobile:
            corner = menu_pill(
                self.p, ft.Icons.RESTAURANT_ROUNDED, self.t("food_ready"), self.size(13), tooltip=self.t("food_presets"),
                items=[ft.PopupMenuItem(content=ft.Text(label), on_click=lambda _e, i=i: fill(i)) for i, label in options])
        else:
            preset = ft.Dropdown(
                label=self.t("food_presets"), expand=True, menu_height=320, on_select=lambda e: fill(int(preset.value)),
                options=[ft.DropdownOption(key=str(i), text=label) for i, label in options],
            )

        def save(e) -> None:
            grams = 0.0
            if per100:
                typed = [self.read(kcal100, required=True), self.read(weight, required=True)]
                typed += [self.read(box) for box in macros100.values()]
                values = None if None in typed else list(weighed().values())
                grams = 0.0 if values is None else typed[1]
            else:
                values = [self.read(kcal, required=True)]
                values += [self.read(box) for box in macros.values()]  # an untracked one is empty unless a preset filled it
            # Switched off means left out, but what a ready-made food brought stays with it
            if self.mobile and values and not chips_on["macros"] and not preset_used:
                values = [values[0], *(0.0 for _ in values[1:])]
            cost = self.read(price) if show_price and (not self.mobile or chips_on["price"]) else 0.0
            if values is None or None in values or cost is None:
                return
            label = (name.value or "").strip() or self.t("food_quick_add")
            self.store.data["quick_per100"] = per100
            if self.mobile and shown:
                self.store.data["quick_macros"] = chips_on["macros"]
            self.store.quick_add(self.log_day(), meal_dd.value or meal, label, *values, grams=grams)
            self.add_expense(label, cost)
            self.close()

        preset_help.visible = False
        controls = [preset_help, name, modes, by_total, by_weight]
        if not self.mobile:
            controls.insert(0, ft.Row([preset]))
        if show_price:
            # Meal and price share a row; the note on what a price does shows once one is typed.
            price_help = self.muted(self.t("food_price_help"), 10.5, visible=False)

            def priced(e) -> None:
                if price_help.visible != bool((price.value or "").strip()):
                    price_help.visible = not price_help.visible
                    price_help.update()

            price.on_change = priced
            if not self.mobile:
                meal_dd.expand = price.expand = True
                controls += [ft.Row([meal_dd, price], spacing=8, vertical_alignment=ft.CrossAxisAlignment.START), price_help]
        if self.mobile:
            meal_dd.expand = True
            controls.append(ft.Row([meal_dd]))  # a row of its own, so that it spans it
        elif not show_price:
            controls.append(meal_dd)

        if self.mobile:
            price_box = stack([price, price_help] if show_price else [])
            parts = []  # chip key, icon, label
            if shown:
                label = "food_protein" if list(shown) == ["protein"] else "food_macros"
                parts.append(("macros", ft.Icons.PIE_CHART_OUTLINE_ROUNDED, self.t(label)))
            if show_price:
                parts.append(("price", ft.Icons.PAYMENTS_OUTLINED, f"{self.t('ph_price_plain')} ({self.data_mgr.currency})"))
            chip_row = ft.Row(spacing=8, run_spacing=8, wrap=True)

            def paint_chips() -> None:
                price_box.visible = chips_on["price"]
                chip_row.controls = [option_chip(self.p, icon, text, chips_on[key], lambda _e, k=key: flip(k), self.size(13))
                                     for key, icon, text in parts]

            def flip(key: str) -> None:
                chips_on[key] = not chips_on[key]
                paint_chips()
                choose(per100)
                refresh()
                self.page.update()

            paint_chips()
            controls += [chip_row, total_macros, weight_macros, price_box]
        self.dialog(ft.Icons.BOLT, self.t("food_quick_add"), controls, self.t("food_log"), save, corner=corner)

    def edit_entry(self, entry: Dict[str, Any]) -> None:
        """Change what was logged. A new weight rescales the numbers below it."""
        name = self.field(self.t("food_name"), entry["name"])
        grams = self.field(self.t("food_grams"), entry["grams"], number=True) if entry["grams"] else None
        labels = {"kcal": self.unit("kcal"), **{k: self.t(f"food_{k}_g") for k in self.store.shown_macros()}}
        boxes = {k: self.field(label, entry.get(k, 0), number=True) for k, label in labels.items()}
        meal_dd = self.meal_dropdown(entry["meal"])
        keys = ("kcal", "protein", "carbs", "fat")
        per_gram = {k: float(entry.get(k, 0) or 0) / entry["grams"] for k in keys} if grams else {}

        def number(box: ft.TextField) -> float:
            try:
                return max(0.0, float((box.value or "0").replace(",", ".")))
            except ValueError:
                return 0.0

        def reweighed(e) -> None:
            amount = number(grams)
            if amount > 0:  # an emptied field keeps the numbers until a new weight is typed
                for k, box in boxes.items():
                    box.value = f"{round(per_gram[k] * amount, 1):g}"
                self.page.update()

        if grams:
            grams.on_change = reweighed
            for key, box in boxes.items():
                def typed(e, k=key, b=box):  # a corrected number is what a later weight scales from
                    if number(grams) > 0:
                        per_gram[k] = number(b) / number(grams)
                box.on_change = typed

        def save(e) -> None:
            amount = self.read(grams, required=True) if grams else 0.0
            values = {k: self.read(box, required=k == "kcal") for k, box in boxes.items()}
            if amount is None or None in values.values():
                return
            for k in keys:  # the untracked ones follow the weight too
                if k not in values:
                    values[k] = per_gram[k] * amount if grams else float(entry.get(k, 0) or 0)
            self.store.update_entry(self.store.day, entry["id"], name.value or "", meal_dd.value or entry["meal"], amount, **values)
            self.close()

        controls = [name, *([grams] if grams else []), *boxes.values(), meal_dd]
        self.dialog(ft.Icons.EDIT_OUTLINED, entry["name"], controls, self.t("food_save"), save)

    def confirm_delete_food(self, entry: Dict[str, Any]) -> None:
        def confirm(e) -> None:
            day = self.store.day
            place = next((i for i, x in enumerate(self.store.entries(day)) if x["id"] == entry["id"]), 0)
            self.store.delete_entry(day, entry["id"])
            self.close()

            def undo(_e=None) -> None:
                self.store.restore_entry(day, entry, place)
                self.on_changed()

            self.page.show_dialog(ft.SnackBar(
                content=ft.Text(f"{self.t('toast_removed')}: {entry['name']}"), duration=6000, persist=False,
                action=ft.SnackBarAction(label=self.t("btn_undo"), on_click=undo)))

        self.dialog(ft.Icons.DELETE_OUTLINE_ROUNDED, entry["name"],
                    [self.text(self.t("food_entry_delete_confirm"))], self.t("food_delete"), confirm)

    # --- foods and recipes ---

    def edit_food(self, food: Optional[Dict[str, Any]] = None) -> None:
        food = food or {}
        name = self.field(self.t("food_name"), food.get("name", ""), autofocus=not food)
        macros = {
            "kcal": self.field(f"{self.unit('kcal')} / 100 {self.unit('g')}", food.get("kcal", 0), number=True),
            "protein": self.field(f"{self.t('food_protein_g')} / 100 {self.unit('g')}", food.get("protein", 0), number=True),
            "carbs": self.field(f"{self.t('food_carbs_g')} / 100 {self.unit('g')}", food.get("carbs", 0), number=True),
            "fat": self.field(f"{self.t('food_fat_g')} / 100 {self.unit('g')}", food.get("fat", 0), number=True),
        }
        portions = list(food.get("portions", [])) + [["", 0], ["", 0]]
        rows = [
            (self.field(self.t("food_portion_name"), str(n), expand=True), self.field("g", g, number=True, width=90))
            for n, g in portions[:2]
        ]

        def save(e) -> None:
            if not (name.value or "").strip():
                name.error = self.t("food_need_name")
                self.page.update()
                return
            values = {k: self.read(f, required=k == "kcal" and not food) for k, f in macros.items()}
            sizes = [self.read(g) for _n, g in rows]
            if None in values.values() or None in sizes:
                return
            values["name"] = name.value
            values["portions"] = [[n.value or "", size] for (n, _g), size in zip(rows, sizes)]
            ident = int(food["key"].split(":")[1]) if food else None
            self.store.save_food(values, ident)
            self.close()

        controls = [name, *macros.values(), self.muted(self.t("food_portions_help"), 10.5)]
        controls += [ft.Row([n, g], spacing=8) for n, g in rows]
        self.dialog(ft.Icons.RESTAURANT, self.t("food_edit_food" if food else "food_new_food"), controls, self.t("food_save"), save)

    def edit_recipe(self, recipe: Optional[Dict[str, Any]] = None) -> None:
        recipe = recipe or {}
        parts: List[Dict[str, Any]] = [dict(i) for i in recipe.get("ingredients", [])]
        name = self.field(self.t("food_recipe_name"), recipe.get("name", ""))
        cooked = self.field(self.t("food_cooked_weight"), recipe.get("cooked_g", 0), number=True)
        listing = ft.Column([], spacing=0, tight=True)
        summary = self.muted("")

        def fill() -> None:
            rows = []
            for index, part in enumerate(parts):
                def remove(e, i=index):
                    parts.pop(i)
                    fill()
                    self.page.update()

                rows.append(ft.Row(
                    [self.text(f"{part['name']} · {_num(part['grams'])} {self.unit('g')}", 12.5, expand=True),
                     self.icon_button(ft.Icons.CLOSE, remove, points=15)],
                    spacing=4,
                ))
            listing.controls = rows
            try:
                weight = float((cooked.value or "0").replace(",", "."))
            except ValueError:
                weight = 0
            now = {"ingredients": parts, "cooked_g": weight}
            summary.value = (
                f"{self.t('food_whole_dish')}: {self.macro_line(recipe_totals(now))}\n"
                f"100 g: {self.macro_line(recipe_per100(now))}"
            ) if parts else ""

        def add_ingredient(e) -> None:
            def picked(food):
                grams = self.field(self.t("food_raw_grams"), round(self.store.usual_grams(food), 1), number=True, autofocus=True)

                def keep(ev):
                    amount = self.read(grams, required=True)
                    if amount is None:
                        return
                    parts.append({"key": food["key"], "name": food["name"], "grams": amount, **{k: food[k] for k in ("kcal", "protein", "carbs", "fat")}})
                    self.page.pop_dialog()
                    self.page.pop_dialog()
                    fill()
                    self.page.update()

                self.dialog(ft.Icons.SCALE, food["name"], [grams], self.t("food_add_short"), keep)

            self.pick_food(picked)

        def changed(e) -> None:
            fill()
            summary.update()

        def save(e) -> None:
            weight = self.read(cooked)
            if weight is None:
                return
            if not (name.value or "").strip() or not parts:
                name.error = self.t("food_need_recipe")
                self.page.update()
                return
            ident = int(recipe["key"].split(":")[1]) if recipe.get("key") else None
            self.store.save_recipe(name.value, parts, weight, ident)
            self.close()

        cooked.on_change = changed
        fill()
        controls = [name, listing, self.button(self.t("food_add_ingredient"), add_ingredient, icon=ft.Icons.ADD),
                    cooked, self.muted(self.t("food_cooked_help"), 10.5), summary]
        self.dialog(
            ft.Icons.MENU_BOOK_OUTLINED, self.t("food_edit_recipe" if recipe else "food_new_recipe"),
            controls, self.t("food_save"), save,
        )

    def listed(self, recipe_id: str) -> List[Dict[str, Any]]:
        """The open shopping tasks made from this recipe."""
        ids = set(self.store.data["shopped"].get(recipe_id, []))
        return [
            task for task in self.data_mgr.todo_tasks
            if task.get("id") in ids and not task.get("done") and task.get("subtasks")
        ]

    def add_to_list(self, recipe: Dict[str, Any], parts: List[Dict[str, Any]]) -> None:
        """One to-do task named after the recipe, with the ingredients to buy as its child tasks."""
        recipe_id = str(recipe["id"])
        subtasks = [
            {"title": f"{part['name']} ({_num(part['grams'])} {self.unit('g')})", "name": part["name"], "grams": part["grams"]}
            for part in parts
        ]
        task = self.data_mgr.add_todo({
            "title": recipe["name"], "folder": self.t("food_groceries"), "category": "Food", "subtasks": subtasks,
        })
        self.store.data["shopped"][recipe_id] = [*(x["id"] for x in self.listed(recipe_id)), task["id"]]
        self.store.save()

    def shop(self, recipe: Dict[str, Any]) -> None:
        """Send a recipe to To-Do; if it is there already, ask what to do."""
        if self.data_mgr.view_mode:
            return
        already = self.listed(str(recipe["id"]))
        if not already:
            self.pick_ingredients(recipe)
            return
        folder = self.t("food_groceries")

        def again(e) -> None:
            self.page.pop_dialog()
            self.pick_ingredients(recipe)

        def double(e) -> None:
            self.page.pop_dialog()
            for task in already:
                self.double_task(task)
            self.page.show_dialog(ft.SnackBar(content=ft.Text(self.t("food_shop_doubled", folder=folder))))
            self.on_changed()

        self.dialog(
            ft.Icons.ADD_SHOPPING_CART, self.t("food_shop_again_title"),
            [self.text(self.t("food_shop_again_text", folder=folder))],
            self.t("food_shop_double"), double, other=((self.t("food_shop_add_again"), again),),
        )

    def double_task(self, task: Dict[str, Any]) -> None:
        """Twice as much of everything not bought yet."""
        subtasks = []
        for sub in task["subtasks"]:
            if not sub["done"] and sub.get("grams"):
                sub = {**sub, "grams": sub["grams"] * 2, "title": f"{sub['name']} ({_num(sub['grams'] * 2)} {self.unit('g')})"}
            subtasks.append(sub)
        self.data_mgr.update_todo(task["id"], {**task, "subtasks": subtasks})

    def pick_ingredients(self, recipe: Dict[str, Any]) -> None:
        """Which ingredients need buying: tick them, or take them all at once."""
        parts = recipe["ingredients"]
        picked: set = set()
        rows = ft.Column([], spacing=4, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        note = self.muted(self.t("food_shop_pick_one"), 10.5)
        note.visible = False

        def row(index: int) -> ft.Control:
            part, on = parts[index], index in picked

            def toggle(e):
                picked.symmetric_difference_update({index})
                note.visible = False
                fill()
                self.page.update()

            return self.tick_row(f"{part['name']} ({_num(part['grams'])} {self.unit('g')})", "", on, toggle)

        def fill() -> None:
            rows.controls = [row(i) for i in range(len(parts))]

        def choose_all(e) -> None:
            picked.update(range(len(parts))) if len(picked) < len(parts) else picked.clear()
            note.visible = False
            fill()
            self.page.update()

        def add(e) -> None:
            if not picked:
                note.visible = True
                self.page.update()
                return
            self.page.pop_dialog()
            order = sorted(picked)
            self.add_to_list(recipe, [parts[i] for i in order])
            folder = self.t("food_groceries")
            self.page.show_dialog(ft.SnackBar(content=ft.Text(self.t("food_sent_to_todo", folder=folder))))
            self.on_changed()

        fill()
        self.dialog(
            ft.Icons.ADD_SHOPPING_CART, self.t("food_shop_pick_title"),
            [
                self.muted(self.t("food_shop_pick_text", name=recipe["name"])),
                ft.Row([self.button(self.t("food_shop_all"), choose_all, icon=ft.Icons.DONE_ALL_ROUNDED)]),
                rows, note,
            ],
            self.t("food_shop_add"), add,
        )

    def settings(self) -> None:
        targets = self.store.data["targets"]
        tracked = ["kcal", *self.store.shown_macros(), *(["water"] if self.store.data["water_on"] else [])]
        fields = {k: self.field(self.t(f"food_target_{k}"), targets[k], number=True) for k in tracked}

        def save(e) -> None:
            values = {k: self.read(f) for k, f in fields.items()}
            if None in values.values():
                return
            self.store.set_settings({**targets, **values}, self.store.data["protein_first"])
            self.close()

        self.dialog(ft.Icons.TRACK_CHANGES, self.t("food_targets"), list(fields.values()), self.t("food_save"), save)

    # --- view: today ---

    def stepper(self, title: str, note: str, back, forward, *extra: ft.Control, slim: bool = False) -> ft.Container:
        """Framed "‹ title ›" switcher; ``forward`` is None when there is nothing later. ``slim`` for one
        inside a card."""
        def arrow(icon, handler) -> ft.IconButton:
            return ft.IconButton(
                icon=icon, icon_size=self.size(18 if slim else 24), on_click=handler, disabled=handler is None,
                **({"width": self.size(28), "height": self.size(28), "padding": 0} if slim else {}),
                icon_color=self.p["primary"] if handler else with_alpha(self.p["muted"], 0.4),
                bgcolor=with_alpha(self.p["primary"], 0.14) if handler else None,
            )

        middle = [self.text(title, 13 if slim else 16, self.p["primary"], True, text_align=ft.TextAlign.CENTER)]
        if note:
            middle.append(self.muted(note, 11, text_align=ft.TextAlign.CENTER))
        return ft.Container(
            content=ft.Row(
                [
                    arrow(ft.Icons.CHEVRON_LEFT_ROUNDED, back),
                    ft.Column(middle, spacing=0, tight=True, expand=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                    arrow(ft.Icons.CHEVRON_RIGHT_ROUNDED, forward),
                    *extra,
                ],
                spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=self.p["surface"], border=ft.Border.all(1.5, with_alpha(self.p["primary"], 0.6)),
            border_radius=10 if slim else 12, padding=ft.Padding(6, 2, 6, 2) if slim else ft.Padding(8, 6, 8, 6),
        )

    def day_bar(self) -> ft.Control:
        today = date.today()
        day = date.fromisoformat(self.store.day)
        furthest = max(today, date.fromisoformat(self.store.last_planned_day() or today.isoformat()))
        names = {0: self.t("food_today"), -1: self.t("food_yesterday"), 1: self.t("food_tomorrow")}
        label = names.get((day - today).days) or format_short_date(
            self.data_mgr.language, day, include_year=day.year != today.year)

        def go(step: int):
            def handler(e):
                self.store.day = min(furthest, day + timedelta(days=step)).isoformat()
                self.on_changed()
            return handler

        weekday = SHORT_WEEKDAYS.get(self.data_mgr.language, SHORT_WEEKDAYS["en"])[day.weekday()]
        return self.stepper(
            label, f"{weekday}, {format_short_date(self.data_mgr.language, day)}",
            go(-1), go(1) if day < furthest else None,
            self.icon_button(ft.Icons.NOTIFICATIONS_NONE_ROUNDED, lambda e: self.reminder_settings(), self.t("food_reminders")),
            self.icon_button(ft.Icons.TRACK_CHANGES, lambda e: self.settings(), self.t("food_targets")),
        )

    def bar(self, label: str, value: float, target: float, hue: str, unit: str = "g", thick: bool = False) -> ft.Control:
        amount = f"{_num(value)} / {_num(target)} {unit}" if target else f"{_num(value)} {unit}"
        return ft.Column(
            [
                ft.Row([self.muted(label, expand=True), self.text(amount, 11.5)]),
                ft.ProgressBar(value=min(1.0, value / target) if target else 0, color=tone(hue), bgcolor=with_alpha(hue, 0.18),
                               bar_height=14 if thick else 7, border_radius=8 if thick else 4),
            ],
            spacing=5 if thick else 3, tight=True,
        )

    def macro_bars(self, eaten: Dict[str, float], targets: Dict[str, float]) -> List[ft.Control]:
        """Protein, carbs and fat against their targets."""
        return [self.bar(self.t(f"food_{k}"), eaten[k], targets[k], tone(_HUES[k]))
                for k in ("protein", "carbs", "fat")]

    def ring(self, share: float, hue: str, big: str, caption: str, below: str, points: float) -> ft.Control:
        """A large round gauge, for when there are only one or two numbers to follow."""
        side = self.size(points)
        middle = ft.Column(
            [self.text(big, points * 0.17, bold=True), self.muted(caption, 12)],
            spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )
        return ft.Column(
            [
                ft.Stack(
                    [
                        ft.ProgressRing(value=min(1.0, share), width=side, height=side, stroke_width=side * 0.09,
                                        color=tone(hue), bgcolor=with_alpha(hue, 0.18)),
                        ft.Container(middle, width=side, height=side, alignment=ft.Alignment(0, 0)),
                    ],
                    width=side, height=side,
                ),
                self.muted(below, 11.5),
            ],
            spacing=8, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def rings(self, eaten: Dict[str, float]) -> ft.Control:
        targets = self.store.targets_on(self.store.day)
        protein = "protein" in self.store.shown_macros()
        points = 150 if protein else 190
        target = targets["kcal"]
        left = target - eaten["kcal"]
        gauges = [self.ring(
            eaten["kcal"] / target if target else 0, self.p["danger"] if target and left < 0 else self.p["primary"],
            _num(abs(left)) if target else _num(eaten["kcal"]),
            self.t("food_kcal_left" if left >= 0 else "food_kcal_over") if target else self.unit("kcal"),
            f"{_num(eaten['kcal'])} / {_num(target)} {self.unit('kcal')}" if target else "", points,
        )]
        if protein:
            goal = targets["protein"]
            gauges.append(self.ring(
                eaten["protein"] / goal if goal else 0, tone(_HUES["protein"]), f"{_num(eaten['protein'])} {self.unit('g')}",
                self.t("food_protein"), f"{_num(eaten['protein'])} / {_num(goal)} {self.unit('g')}" if goal else "", points,
            ))
        return ft.Row(gauges, alignment=ft.MainAxisAlignment.SPACE_EVENLY, vertical_alignment=ft.CrossAxisAlignment.START)

    def summary(self) -> ft.Control:
        targets = self.store.targets_on(self.store.day)
        eaten = self.store.totals(self.store.day)
        target = targets["kcal"]
        controls: List[ft.Control] = []
        simple = self.store.simple()
        if simple:
            controls.append(self.rings(eaten))
        elif target:
            left = target - eaten["kcal"]
            controls += [
                ft.Row(
                    [
                        self.text(_num(abs(left)), 30, self.p["danger"] if left < 0 and not self.store.building() else "", True),
                        self.muted(self.left_word(left), 12.5),
                    ],
                    spacing=8, vertical_alignment=ft.CrossAxisAlignment.END,
                ),
                self.bar(self.t("food_eaten"), eaten["kcal"], target, self.left_hue(left), self.unit("kcal")),
            ]
        else:
            controls.append(self.text(f"{_num(eaten['kcal'])} {self.unit('kcal')}", 28, bold=True))
        if not target:
            controls += [
                self.muted(self.t("food_no_target")),
                self.button(self.t("food_set_target"), lambda e: self.settings(), filled=True, icon=ft.Icons.TRACK_CHANGES),
            ]
        if not simple:
            controls += self.macro_bars(eaten, targets)
        bank = self.store.week_bank(self.store.day)
        if bank is not None:
            controls.append(self.bank_note(bank))
        return self.card(controls)

    def water_card(self) -> ft.Control:
        ml, goal = self.store.water(self.store.day), self.store.data["targets"]["water"]

        def add(amount: int):
            def handler(e):
                self.store.add_water(self.store.day, amount)
                self.on_changed()
            return handler

        return self.card([
            self.bar(self.t("food_water"), ml, goal, tone(WATER_HUE), self.unit("ml"), thick=self.store.simple()),
            ft.Row(
                [self.button(f"+250 {self.unit('ml')}", add(250)), self.button(f"+500 {self.unit('ml')}", add(500)),
                 *([self.icon_button(ft.Icons.UNDO, add(-250), f"-250 {self.unit('ml')}")] if ml else [])],
                spacing=8,
            ),
        ])

    def confirm_copy(self, meal: Optional[str] = None) -> None:
        """What the day before had: tick the ones to add to this day, or take them all."""
        items = self.store.previous_entries(self.store.day, meal)
        if not items:
            self.page.show_dialog(ft.SnackBar(content=ft.Text(self.t("food_nothing_to_copy"))))
            return
        items = sorted(items, key=lambda x: MEALS.index(x["meal"]) if x["meal"] in MEALS else len(MEALS))
        picked: set = set()
        rows = ft.Column([], spacing=4, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        total = self.text("", 14, bold=True)
        note = self.muted(self.t("food_copy_pick_one"), 10.5)
        note.visible = False

        def row(item: Dict[str, Any]) -> ft.Control:
            def toggle(e):
                picked.symmetric_difference_update({item["id"]})
                note.visible = False
                fill()
                self.page.update()

            weight = f" · {_num(item['grams'])} {self.unit('g')}" if item.get("grams") else ""  # a quick entry has none
            return self.tick_row(
                item["name"] + weight, f"{_num(round(float(item.get('kcal', 0) or 0)))} {self.unit('kcal')}", item["id"] in picked, toggle)

        def fill() -> None:
            rows.controls = []
            for index, item in enumerate(items):
                if meal is None and (not index or items[index - 1]["meal"] != item["meal"]):
                    rows.controls.append(self.muted(self.t(f"food_meal_{item['meal']}"), 11))
                rows.controls.append(row(item))
            kcal = sum(float(x.get("kcal", 0) or 0) for x in items if x["id"] in picked)
            total.value = self.t("food_copy_total", n=len(picked), kcal=_num(round(kcal)))

        def choose_all(e) -> None:
            picked.update(x["id"] for x in items) if len(picked) < len(items) else picked.clear()
            note.visible = False
            fill()
            self.page.update()

        def copy(e) -> None:
            if not picked:
                note.visible = True
                self.page.update()
                return
            self.store.copy_previous(self.store.day, meal, picked)
            self.close()

        fill()
        self.dialog(
            ft.Icons.CONTENT_COPY, self.t("food_copy_title"),
            [
                self.muted(self.t("food_copy_pick")),
                ft.Row([self.button(self.t("food_shop_all"), choose_all, icon=ft.Icons.DONE_ALL_ROUNDED)]),
                rows, total, note,
            ],
            self.t("food_copy_ok"), copy,
        )

    def tick_row(self, label: str, trailing: str, on: bool, on_click) -> ft.Control:
        """A row with a tick box whose text wraps, unlike a checkbox label."""
        return ft.Container(
            ink=True, on_click=on_click, border_radius=8, padding=ft.Padding(8, 7, 10, 7),
            bgcolor=with_alpha(self.p["primary"], 0.14) if on else None,
            border=ft.Border.all(1, self.p["primary"] if on else self.p["border"]),
            content=ft.Row(
                [
                    ft.Icon(
                        ft.Icons.CHECK_BOX_ROUNDED if on else ft.Icons.CHECK_BOX_OUTLINE_BLANK_ROUNDED,
                        size=self.size(20), color=self.p["primary_text"] if on else self.p["muted"],
                    ),
                    self.text(label, 12.5, expand=True),
                    self.muted(trailing, 11),
                ],
                spacing=8,
            ),
        )

    def actions(self) -> ft.Control:
        browse = self.button(self.t("food_add"), lambda e: self.add_food(), filled=True, icon=ft.Icons.ADD)
        copy = self.button(self.t("food_copy_yesterday"), lambda e: self.confirm_copy(), icon=ft.Icons.CONTENT_COPY)
        browse.expand = copy.expand = True
        if self.mobile:  # the + button is quick add here, so the two share the width
            if self.narrow_form():
                return ft.Column([ft.Row([browse]), ft.Row([copy])], spacing=8, tight=True)
            for button, key in ((browse, "food_add"), (copy, "food_copy_yesterday")):
                button.expand = len(self.t(key)) + 6  # the longer label gets the wider button
                button.style.padding = ft.Padding.symmetric(horizontal=8)
            return ft.Row([browse, copy], spacing=8)
        quick = self.button(self.t("food_quick_add"), lambda e: self.quick_add(), icon=ft.Icons.BOLT)
        quick.expand = True
        return ft.Column([ft.Row([browse]), ft.Row([quick, copy], spacing=8)], spacing=8, tight=True)

    def save_meal(self, meal: str) -> None:
        name = self.field(self.t("food_meal_name"), self.t("food_usual", meal=self.t(f"food_meal_{meal}")), autofocus=True)

        def save(e) -> None:
            if not (name.value or "").strip():
                name.error = self.t("food_need_name")
                self.page.update()
                return
            self.store.save_meal(name.value, self.store.day, meal)
            self.close()

        self.dialog(ft.Icons.BOOKMARK_ADD_OUTLINED, self.t("food_save_meal"), [name], self.t("food_save"), save)

    def reminder_settings(self) -> None:
        settings = self.store.data["reminders"]

        def clock(kind: str) -> TimeField:
            return TimeField(
                self.page, self.p, label=self.t("food_time"), value=settings[f"{kind}_at"], lang=self.data_mgr.language,
                cancel=self.t("cal_cancel"), confirm=self.t("cal_confirm"),
            )

        dinner_on = ft.Checkbox(label=self.t("food_rem_dinner"), value=settings["dinner_on"])
        weigh_on = ft.Checkbox(label=self.t("food_rem_weigh"), value=settings["weigh_on"])
        mood_on = ft.Checkbox(label=self.t("food_mood_reminder"), value=settings["mood_on"])
        dinner_at, weigh_at, mood_at = clock("dinner"), clock("weigh"), clock("mood")
        names = SHORT_WEEKDAYS.get(self.data_mgr.language, SHORT_WEEKDAYS["en"])
        weigh_day = ft.Dropdown(
            label=self.t("food_day"), value=settings["weigh_day"],
            options=[ft.DropdownOption(key="daily", text=self.t("food_every_day")),
                     *[ft.DropdownOption(key=str(i), text=name) for i, name in enumerate(names)]],
        )

        def save(e) -> None:
            self.store.set_reminders(
                dinner_on=bool(dinner_on.value), dinner_at=dinner_at.value,
                weigh_on=bool(weigh_on.value), weigh_at=weigh_at.value, weigh_day=weigh_day.value or "0",
                mood_on=bool(mood_on.value), mood_at=mood_at.value,
            )
            self.close()

        self.dialog(
            ft.Icons.NOTIFICATIONS_NONE_ROUNDED, self.t("food_reminders"),
            [dinner_on, dinner_at.control, ft.Divider(height=8), weigh_on, weigh_day, weigh_at.control,
             ft.Divider(height=8), mood_on, mood_at.control,
             self.muted(self.t("food_rem_note_phone" if self.mobile else "food_rem_note_pc"), 10.5)],
            self.t("food_save"), save,
        )

    def meal_card(self, meal: str) -> ft.Control:
        items = [e for e in self.store.entries(self.store.day) if e["meal"] == meal]
        total = self.store.totals(self.store.day, meal)


        keep = [self.icon_button(ft.Icons.BOOKMARK_ADD_OUTLINED, lambda e: self.save_meal(meal), self.t("food_save_meal"), points=16)] if items else []
        name = self.text(self.t(f"food_meal_{meal}"), 14, self.p["primary"], True)
        kcal = self.text(f"{_num(total['kcal'])} {self.unit('kcal')}" if items else "", 11.5)
        if self.narrow_form():  # the calories go under the name, not in the sliver beside it
            title = [ft.Column([name, kcal] if items else [name], spacing=0, tight=True, expand=True)]
        else:
            kcal.expand = True
            title = [name, kcal]
        header = ft.Row(
            [
                *title,
                *keep,
                self.icon_button(ft.Icons.CONTENT_COPY, lambda e: self.confirm_copy(meal), self.t("food_copy_meal"), points=15),
                self.icon_button(ft.Icons.ADD, lambda e: self.add_food(meal), self.t("food_add"), self.p["primary"]),
            ],
            spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        rows: List[ft.Control] = []
        for entry in items:
            name = f"{entry['name']} · {_num(entry['grams'])} {self.unit('g')}" if entry["grams"] else entry["name"]
            rows.append(ft.Row(
                [
                    ft.Container(
                        content=ft.Column([self.text(name, 12.5), self.muted(self.macro_line(entry), 10.5)], spacing=0, tight=True),
                        expand=True, ink=True, border_radius=6, on_click=lambda e, en=entry: self.edit_entry(en),
                    ),
                    self.icon_button(ft.Icons.EDIT_OUTLINED, lambda e, en=entry: self.edit_entry(en),
                                     self.t("food_edit"), points=16),
                    self.icon_button(ft.Icons.DELETE_OUTLINE_ROUNDED, lambda e, en=entry: self.confirm_delete_food(en),
                                     self.t("food_delete"), self.p["danger_text"], 16),
                ],
                spacing=4,
            ))
        return self.panel(header, rows, ft.Padding(14, 4, 6, 4))

    def panel(self, header: ft.Control, rows: List[ft.Control], pad, divided: bool = False) -> ft.Container:
        """A section: ``header`` on a tinted band, ``rows`` plain under it, ``divided`` by lines."""
        parts: List[ft.Control] = [ft.Container(header, bgcolor=with_alpha(self.p["primary"], 0.2), padding=pad)]
        if rows:
            if divided:
                rows = [x for row in rows for x in (ft.Divider(height=1, color=self.p["border"]), row)][1:]
            body = ft.Column(rows, spacing=4 if divided else 8, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
            parts.append(ft.Container(body, padding=ft.Padding(14, 4, 6, 4) if divided else ft.Padding(14, 8, 8, 10)))
        return ft.Container(
            content=ft.Column(parts, spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
            bgcolor=self.p["surface"], border=ft.Border.all(1, with_alpha(self.p["primary"], 0.45)), border_radius=12,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        )

    def section(self, title: str, rows: List[ft.Control], empty: str = "", count: int = 0) -> ft.Control:
        """A Foods tab section; ``empty`` is said when it has no rows, ``count`` if rows are not what is counted."""
        header = ft.Row(
            [self.text(title, 14, self.p["primary"], True, expand=True), self.text(str(count or len(rows)) if rows else "", 11.5)],
            spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        return self.panel(header, rows or [self.muted(empty)], ft.Padding(14, 8, 14, 8), divided=True)

    def planned_card(self) -> Optional[ft.Control]:
        """The meal-prep portions waiting on the day on screen."""
        items = self.store.planned(self.store.day)
        if not items:
            return None
        arrived = self.store.day <= date.today().isoformat()
        controls: List[ft.Control] = [self.text(self.t("food_planned"), 13.5, bold=True)]
        for item in items:
            def eat(e, ident=item["id"]):
                self.store.eat_planned(ident)
                self.on_changed()

            def skip(e, ident=item["id"]):
                self.store.skip_planned(ident)
                self.on_changed()

            words = ft.Column(
                [self.text(f"{item['name']} · {_num(item['grams'])} {self.unit('g')}", 12.5),
                 self.muted(f"{self.t('food_meal_' + item['meal'])} · {self.macro_line(item)}", 10.5)],
                spacing=0, tight=True, expand=True,
            )
            buttons = [
                *([self.button(self.t("food_eaten"), eat, filled=True, icon=ft.Icons.CHECK)] if arrived else []),
                self.icon_button(ft.Icons.SKIP_NEXT_ROUNDED, skip, self.t("food_skip"), points=18),
            ]
            if self.mobile and (self.data_mgr.ui_scale > 1.15 or (self.page.width or 400) < 350):
                words.expand = None
                controls.append(ft.Column([words, ft.Row(buttons, spacing=6)], spacing=4, tight=True))
            else:
                controls.append(ft.Row([words, *buttons], spacing=6))
        if not arrived:
            controls.append(self.muted(self.t("food_prep_future"), 10.5))
        return self.card(controls)

    def can_skip(self) -> bool:
        day = self.store.day
        return day <= date.today().isoformat() and not self.store.entries(day) and not self.store.is_skipped(day)

    def skip_button(self) -> ft.Control:
        def skip(e) -> None:
            self.store.skip_day(self.store.day)
            self.on_changed()

        return self.button(self.t("food_skip_day"), skip, icon=ft.Icons.EVENT_BUSY_OUTLINED)

    def skipped_card(self) -> ft.Control:
        def back(e) -> None:
            self.store.skip_day(self.store.day, False)
            self.on_changed()

        return self.card([
            ft.Row(
                [ft.Icon(ft.Icons.EVENT_BUSY_OUTLINED, size=self.size(26), color=self.p["muted"]),
                 ft.Column([self.text(self.t("food_day_skipped"), 15, bold=True), self.muted(self.t("food_day_skipped_note"), 11.5)],
                           spacing=2, tight=True, expand=True)],
                spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            ft.Row([self.button(self.t("food_track_day"), back, icon=ft.Icons.UNDO)]),
        ])

    def toolbar(self) -> ft.Control:
        """PC: what to do with the day, in one row beside the day switcher."""
        buttons = [
            self.button(self.t("food_add"), lambda e: self.add_food(), filled=True, icon=ft.Icons.ADD),
            self.button(self.t("food_quick_add"), lambda e: self.quick_add(), icon=ft.Icons.BOLT),
            self.button(self.t("food_copy_yesterday"), lambda e: self.confirm_copy(), icon=ft.Icons.CONTENT_COPY),
        ]
        if self.can_skip():
            buttons.append(self.skip_button())
        return ft.Row(buttons, spacing=8, wrap=True, run_spacing=8, alignment=ft.MainAxisAlignment.END, expand=True)

    def summary_wide(self) -> ft.Control:
        """PC: calories on the left, the macros beside them, instead of one tall stack."""
        if not self.store.data["targets"]["kcal"]:
            return self.summary()
        if self.store.simple():  # a few big gauges: kept together, the box only as wide as they are
            gauges = self.rings(self.store.totals(self.store.day))
            gauges.alignment, gauges.spacing, gauges.tight = ft.MainAxisAlignment.START, 56, True
            bank = self.store.week_bank(self.store.day)
            note = [self.bank_note(bank)] if bank is not None else []
            card = self.card([gauges, *note])
            card.padding = ft.Padding(28, 16, 28, 16)
            count, points = (2, 150) if "protein" in self.store.shown_macros() else (1, 190)
            card.width = self.size(count * points) + (count - 1) * 56 + 56
            return card
        targets, eaten = self.store.targets_on(self.store.day), self.store.totals(self.store.day)
        target = targets["kcal"]
        left = target - eaten["kcal"]
        hue = self.left_hue(left)
        first: List[ft.Control] = [
            ft.Row(
                [self.text(_num(abs(left)), 38, self.p["danger"] if left < 0 and not self.store.building() else "", True),
                 self.muted(self.left_word(left), 13)],
                spacing=8, vertical_alignment=ft.CrossAxisAlignment.END,
            ),
            self.bar(self.t("food_eaten"), eaten["kcal"], target, hue, self.unit("kcal"), thick=True),
        ]
        bank = self.store.week_bank(self.store.day)
        if bank is not None:
            first.append(self.bank_note(bank))
        macros = self.macro_bars(eaten, targets)
        column = lambda items: ft.Column(items, spacing=10, tight=True, expand=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        return self.card([ft.Row(
            [column(first), ft.VerticalDivider(width=24, color=self.p["border"]), column(macros)],
            spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER, intrinsic_height=True,
        )])

    def week_so_far(self) -> ft.Control:
        """This week's calories, day by day: the same figures as the Progress tab's week chart."""
        lang, today = self.data_mgr.language, date.today()
        monday = today - timedelta(days=today.weekday())
        target = self.store.data["targets"]["kcal"]
        bars = []
        for i, name in enumerate(SHORT_WEEKDAYS.get(lang, SHORT_WEEKDAYS["en"])):
            day = monday + timedelta(days=i)
            kcal = self.store.totals(day.isoformat())["kcal"]
            limit = self.store.targets_on(day.isoformat())["kcal"]
            bars.append((f"{name} {day.day}", kcal, self.day_hue(day.isoformat(), kcal, limit)))
        return self.card([
            self.text(self.t("food_this_week"), 14, bold=True),
            build_vertical_bar_chart(
                bars, self.p, scale=min(self.data_mgr.ui_scale, 1.0 if (self.page.width or 400) < 350 else 1.1) if self.mobile else self.data_mgr.ui_scale, cur="",
                ref_line=(target, self.t("food_target_line", kcal=_num(target)), tone(CARBS_HUE)) if target else None,
                height=170, blank_zero=True,
            ),
        ])

    def mood_card(self, stacked: bool = False) -> ft.Control:
        """How today felt: five faces, then what was behind it. ``stacked`` for a narrow column."""
        stacked = stacked or self.mobile
        day = date.today().isoformat()
        mood = self.store.mood(day)
        score = mood.get("score", 0)

        def rate(value: int):
            def handler(e):
                self.store.set_mood(day, value)
                self.on_changed()
            return handler

        def tag(name: str):
            def handler(e):
                self.store.toggle_mood_tag(day, name)
                self.on_changed()
            return handler

        faces = []
        for value, (icon, hue) in enumerate(MOODS, start=1):
            on = value == score
            faces.append(ft.Container(
                content=ft.Icon(icon, size=self.size(30), color=ink(hue) if on or not score else self.p["muted"]),
                bgcolor=with_alpha(hue, 0.18) if on else None,
                border=ft.Border.all(1.5, tone(hue) if on else "transparent"),
                border_radius=10, padding=6, ink=True, on_click=rate(value), tooltip=self.t(f"mood_{value}"),
            ))
        if self.mobile and (self.data_mgr.ui_scale > 1.15 or (self.page.width or 400) < 350):
            for face in faces:
                face.padding, face.content.size = (2, 26) if (self.page.width or 400) < 350 else (4, 32)
        row = ft.Row(faces, alignment=ft.MainAxisAlignment.SPACE_BETWEEN if self.mobile else ft.MainAxisAlignment.START, spacing=10,
                     tight=not stacked)
        if self.mobile and (self.page.width or 400) < 350:
            row.spacing = 2
        title = self.text(self.t("mood_today"), 14, bold=True)
        parts: List[ft.Control] = [row]
        if score:
            chips = []
            for name in MOOD_TAGS:
                on = name in mood.get("tags", [])
                chips.append(ft.Container(
                    content=self.text(self.t(f"mood_tag_{name}"), 12, bold=on),
                    bgcolor=with_alpha(self.p["primary"], 0.18) if on else None,
                    border=ft.Border.all(1, self.p["primary"] if on else self.p["border"]),
                    border_radius=14, padding=ft.Padding(12, 5, 12, 5), ink=True, on_click=tag(name),
                ))
            parts.append(ft.Row(chips, wrap=stacked, tight=not stacked, spacing=8, run_spacing=8))
        if stacked:
            return self.card([title, *parts])
        return self.card([ft.Row([title, *parts], spacing=20, wrap=True, run_spacing=8,
                                 vertical_alignment=ft.CrossAxisAlignment.CENTER)])

    def advice_card(self) -> Optional[ft.Control]:
        """The suggestion from the last week's ratings, shown on today only; it can always be skipped."""
        if self.store.day != date.today().isoformat():
            return None
        advice = self.store.mood_advice()
        if not advice:
            return None
        kind, kcal = advice["kind"], advice.get("kcal")

        def use(e) -> None:
            self.store.use_mood_advice(kcal)
            self.page.show_dialog(ft.SnackBar(content=ft.Text(self.t("food_targets_set", kcal=_num(kcal)))))
            self.on_changed()

        def skip(e) -> None:
            self.store.hide_mood_advice()
            self.on_changed()

        if kind == "break":
            buttons = self.break_buttons()
        else:
            buttons = [self.button(self.t("mood_use"), use, filled=True, icon=ft.Icons.CHECK)] if kcal else []
        buttons.append(self.button(self.t("mood_skip" if kcal else "mood_ok"), skip))
        card = self.card([
            ft.Row([ft.Icon(ft.Icons.FAVORITE_OUTLINE_ROUNDED, size=self.size(20), color=self.p["primary_text"]),
                    self.text(self.t("mood_advice_title"), 14, bold=True, expand=True)], spacing=8),
            self.text(self.t(f"mood_advice_{kind}", kcal=_num(kcal or 0)), 12.5),
            self.muted(self.t("mood_advice_note"), 10.5),
            ft.Row(buttons, spacing=8, wrap=True, run_spacing=8),
        ])
        card.border = ft.Border.all(1.5, self.p["primary"])
        return card

    def weight_advice_card(self) -> Optional[ft.Control]:
        """Building muscle and the weigh-ins stray from the plan; shown on today only, can be skipped."""
        if self.store.day != date.today().isoformat():
            return None
        advice = self.store.weight_advice()
        if not advice:
            return None
        kind, kcal = advice["kind"], advice["kcal"]

        def use(e) -> None:
            self.store.use_weight_advice(kcal)
            self.page.show_dialog(ft.SnackBar(content=ft.Text(self.t("food_targets_set", kcal=_num(kcal)))))
            self.on_changed()

        def skip(e) -> None:
            self.store.hide_weight_advice()
            self.on_changed()

        buttons = [] if kind == "eat" else [self.button(self.t("mood_use"), use, filled=True, icon=ft.Icons.CHECK)]
        buttons.append(self.button(self.t("mood_ok" if kind == "eat" else "mood_skip"), skip))
        card = self.card([
            ft.Row([ft.Icon(ft.Icons.FITNESS_CENTER_ROUNDED, size=self.size(20), color=self.p["primary_text"]),
                    self.text(self.t(f"weight_advice_{kind}_title"), 14, bold=True, expand=True)], spacing=8),
            self.text(self.t(f"weight_advice_{kind}", kcal=_num(kcal)), 12.5),
            self.muted(self.t("weight_advice_note"), 10.5),
            ft.Row(buttons, spacing=8, wrap=True, run_spacing=8),
        ])
        card.border = ft.Border.all(1.5, self.p["primary"])
        return card

    def target_advice_card(self) -> Optional[ft.Control]:
        """The weight has changed since the target was chosen; shown on today only, can be skipped."""
        if self.store.day != date.today().isoformat():
            return None
        advice = self.store.target_advice()
        if not advice:
            return None

        def use(e) -> None:
            self.store.use_target_advice(advice)
            self.page.show_dialog(ft.SnackBar(content=ft.Text(self.t("food_targets_set", kcal=_num(advice["kcal"])))))
            self.on_changed()

        def skip(e) -> None:
            self.store.hide_target_advice()
            self.on_changed()

        had = self.store.data["targets"]["protein"]
        protein = [self.text(self.t("target_advice_protein", old=_num(had), g=_num(advice["protein"])), 12.5)]
        card = self.card([
            ft.Row([ft.Icon(ft.Icons.MONITOR_WEIGHT_OUTLINED, size=self.size(20), color=self.p["primary_text"]),
                    self.text(self.t("target_advice_title"), 14, bold=True, expand=True)], spacing=8),
            self.text(self.t("target_advice", kg=f"{advice['kg']:g}", old=_num(advice["old"]), kcal=_num(advice["kcal"])), 12.5),
            *(protein if had and had != advice["protein"] else []),
            ft.Row([self.button(self.t("mood_use"), use, filled=True, icon=ft.Icons.CHECK),
                    self.button(self.t("mood_skip"), skip)], spacing=8, wrap=True, run_spacing=8),
        ])
        card.border = ft.Border.all(1.5, self.p["primary"])
        return card

    def break_buttons(self) -> List[ft.Control]:
        """One button for each length of diet break."""
        def start(weeks: int):
            def handler(e):
                self.store.start_break(weeks)
                self.page.show_dialog(ft.SnackBar(content=ft.Text(
                    self.t("food_targets_set", kcal=_num(self.store.data["targets"]["kcal"])))))
                self.on_changed()
            return handler

        return [self.button(self.t(f"break_weeks_{n}"), start(n), filled=True, icon=ft.Icons.PAUSE) for n in BREAK_WEEKS]

    def break_status(self) -> Optional[ft.Control]:
        """The break that is on: how long it lasts, what comes after, and a way out."""
        left = self.store.break_days_left()
        if not left:
            return None
        state = self.store.data["diet_break"]
        until = format_short_date(self.data_mgr.language, date.fromisoformat(state["until"]))

        def end(e) -> None:
            self.store.end_break()
            self.page.show_dialog(ft.SnackBar(content=ft.Text(
                self.t("food_targets_set", kcal=_num(self.store.data["targets"]["kcal"])))))
            self.on_changed()

        card = self.card([
            ft.Row([ft.Icon(ft.Icons.PAUSE_CIRCLE_OUTLINE_ROUNDED, size=self.size(20), color=self.p["primary_text"]),
                    self.text(self.t("break_on", days=left), 14, bold=True, expand=True)], spacing=8),
            self.text(self.t("break_until", date=until, kcal=_num(state["before"]["kcal"])), 12.5),
            ft.Row([self.button(self.t("break_end"), end, icon=ft.Icons.PLAY_ARROW_ROUNDED)]),
        ])
        card.border = ft.Border.all(1.5, self.p["primary"])
        return card

    def break_card(self) -> Optional[ft.Control]:
        """Body tab: the running break, or the offer of one while dieting."""
        running = self.break_status()
        if running:
            return running
        kcal = self.store.break_kcal()
        if kcal is None:
            return None
        return self.card([
            self.text(self.t("break_title"), 14, bold=True),
            self.text(self.t("break_offer", kcal=_num(kcal)), 12.5),
            self.muted(self.t("break_note"), 10.5),
            ft.Row(self.break_buttons(), spacing=8, wrap=True, run_spacing=8),
        ])

    def mood_history(self) -> ft.Control:
        """Progress: average rating over a week (days), a month (weeks) or a year (months)."""
        span = self.store.mood_span

        def pick(name: str):
            def handler(e):
                self.store.mood_span, self.store.mood_back = name, 0
                self.on_changed()
            return handler

        picker = ft.Row(
            [self.button(self.t(f"mood_span_{n}"), pick(n), filled=n == span) for n in ("week", "month", "year")],
            spacing=8, wrap=True, run_spacing=8,
        )
        series = self.store.mood_series(span, back=self.store.mood_back)
        controls: List[ft.Control] = [
            self.text(self.t("mood_history"), 14, bold=True), picker,
            self.period_stepper("mood_back", span, series[0][0], series[-1][1], self.store.data["mood"]),
        ]
        if all(value is None for _, _, value in series):
            return self.card([*controls, self.muted(self.t("mood_empty"))])
        tall = self.size(90)
        bars = []
        for first, last, value in series:
            label, below = self.span_label(span, first, last)
            icon, hue = MOODS[int(value + 0.5) - 1] if value is not None else (None, self.p["border"])
            height = tall * value / 5 if value is not None else 3
            bars.append(ft.Column(
                [
                    ft.Container(
                        height=tall + self.size(22), alignment=ft.Alignment.BOTTOM_CENTER,
                        content=ft.Column(
                            [*([ft.Icon(icon, size=self.size(16), color=ink(hue))] if icon else []),
                             ft.Container(height=height, width=self.size(14), bgcolor=tone(hue), border_radius=4)],
                            spacing=3, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    ),
                    self.muted(label, 10, max_lines=1),
                    *below,
                ],
                spacing=4, tight=True, expand=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ))
        controls.append(ft.Row(bars, spacing=2, vertical_alignment=ft.CrossAxisAlignment.START))
        low, good = self.store.mood_calories(series[0][0], series[-1][1])
        if low is not None and good is not None:
            controls.append(self.muted(self.t("mood_calories", low=_num(round(low)), good=_num(round(good)))))
        return self.card(controls)

    def activity_card(self, day: str = "", stacked: bool = False) -> List[ft.Control]:
        """Tap what was done that day; tapping again takes it back. ``stacked`` for a narrow column."""
        if not self.store.data["workouts_on"]:
            return []
        day = day or date.today().isoformat()
        stacked = stacked or self.mobile
        done = self.store.workouts(day)

        def chip(kind: str) -> ft.Control:
            def tap(e):
                self.store.toggle_workout(day, kind)
                self.on_changed()

            on = kind in done
            return ft.Container(
                content=ft.Row(
                    [ft.Icon(WORKOUT_ICONS[kind], size=self.size(16), color=self.p["primary_text"] if on else self.p["muted"]),
                     self.text(self.t(f"workout_{kind}"), 12, bold=on)],
                    spacing=5, tight=True,
                ),
                bgcolor=with_alpha(self.p["primary"], 0.18) if on else None,
                border=ft.Border.all(1, self.p["primary"] if on else self.p["border"]),
                border_radius=14, padding=ft.Padding(11, 6, 12, 6), ink=True, on_click=tap,
            )

        def rest_chip() -> ft.Control:
            def tap(e):
                self.store.toggle_rest(day)
                self.on_changed()

            on = self.store.is_rest(day)
            return ft.Container(
                content=ft.Row(
                    [ft.Icon(ft.Icons.BEDTIME_OUTLINED, size=self.size(16), color=self.p["primary_text"] if on else self.p["muted"]),
                     self.text(self.t("workout_rest"), 12, bold=on)],
                    spacing=5, tight=True,
                ),
                bgcolor=with_alpha(self.p["primary"], 0.18) if on else None,
                border=ft.Border.all(1, self.p["primary"] if on else self.p["border"]),
                border_radius=14, padding=ft.Padding(11, 6, 12, 6), ink=True, on_click=tap, tooltip=self.t("workout_rest_help"),
            )

        title = self.text(self.t("workout_title"), 14, bold=True)
        chips = ft.Row([*[chip(k) for k in WORKOUTS], rest_chip()], wrap=True, spacing=8, run_spacing=8)
        parts: List[ft.Control] = [chips]
        if stacked:
            return [self.card([title, *parts])]
        chips.expand = True
        return [self.card([ft.Row([title, *parts], spacing=20, vertical_alignment=ft.CrossAxisAlignment.CENTER)])]

    def past_activity(self) -> List[ft.Control]:
        """An earlier day keeps its activity card on the Today tab, to fill in what was missed. Today's lives on the
        Body tab; the evening reminder points there."""
        return self.activity_card(self.store.day) if self.store.day != date.today().isoformat() else []

    def activity_history(self) -> List[ft.Control]:
        """Body tab: how often there was activity over a week (days), a month (weeks) or a year (months)."""
        if not self.store.data["workouts_on"]:
            return []
        span = self.store.activity_span

        def pick(name: str):
            def handler(e):
                self.store.activity_span, self.store.activity_back = name, 0
                self.on_changed()
            return handler

        picker = ft.Row(
            [self.button(self.t(f"mood_span_{n}"), pick(n), filled=n == span) for n in ("week", "month", "year")],
            spacing=8, wrap=True, run_spacing=8,
        )
        series = self.store.workout_series(span, back=self.store.activity_back)
        controls: List[ft.Control] = [
            self.text(self.t("workout_history"), 14, bold=True), picker,
            self.period_stepper("activity_back", span, series[0][0], series[-1][1], self.store.data["workouts"]),
        ]
        total = sum(value for _, _, value in series)
        if not total:
            return [self.card([*controls, self.muted(self.t("workout_empty"))])]
        tall = self.size(90)
        most = max(value for _, _, value in series)
        bars = []
        for first, last, value in series:
            label, below = self.span_label(span, first, last)
            if span == "week":  # what was done, not just that something was
                done = self.store.workouts(first.isoformat())
                inside: List[ft.Control] = [
                    ft.Icon(WORKOUT_ICONS[k], size=self.size(16), color=self.p["primary_text"]) for k in done[:4]
                ] or [ft.Container(height=3, width=self.size(14), bgcolor=self.p["border"], border_radius=4)]
            else:
                inside = [
                    *([self.text(str(value), 10.5, bold=True)] if value else []),
                    ft.Container(height=max(3, tall * value / most), width=self.size(14),
                                 bgcolor=self.p["primary"] if value else self.p["border"], border_radius=4),
                ]
            bars.append(ft.Column(
                [
                    ft.Container(
                        height=tall + self.size(22), alignment=ft.Alignment.BOTTOM_CENTER,
                        content=ft.Column(inside, spacing=3, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                    ),
                    self.muted(label, 10, max_lines=1),
                    *below,
                ],
                spacing=4, tight=True, expand=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ))
        controls.append(ft.Row(bars, spacing=2, vertical_alignment=ft.CrossAxisAlignment.START))
        days = (min(date.today(), series[-1][1]) - series[0][0]).days + 1  # days still to come do not count
        controls.append(self.text(self.t("workout_active", n=total, m=days), 12.5, bold=True))
        for kind, count in self.store.workout_counts(series[0][0], series[-1][1]).items():
            controls.append(ft.Row(
                [ft.Icon(WORKOUT_ICONS[kind], size=self.size(16), color=self.p["muted"]),
                 self.text(self.t(f"workout_{kind}"), 12.5, expand=True), self.muted(f"{count}×")],
                spacing=8,
            ))
        return [self.card(controls)]

    def period_stepper(self, back: str, span: str, first: date, last: date, marked: Dict[str, Any]) -> ft.Control:
        """‹ › through the weeks, months or years of a history chart; ``back`` names the store's counter,
        ``marked`` holds the days with something on them: there is no going back past the oldest."""
        lang, ago = self.data_mgr.language, getattr(self.store, back)

        def go(step: int):
            def handler(e):
                setattr(self.store, back, ago + step)
                self.on_changed()
            return handler

        if span == "year":
            title = str(first.year)
        elif span == "month":
            title = f"{SHORT_MONTHS.get(lang, SHORT_MONTHS['en'])[first.month - 1]} {first.year}"
        elif ago < 2:
            title = self.t("food_prev_week" if ago else "food_this_week")
        else:
            title = f"{format_short_date(lang, first)} – {format_short_date(lang, last)}"
        earlier = any(day < first.isoformat() for day in marked)
        return self.stepper(title, "", go(1) if earlier else None, go(-1) if ago else None, slim=True)

    def span_label(self, span: str, first: date, last: date) -> Tuple[str, List[ft.Control]]:
        """The name under a history bar, and a second line for the month view."""
        lang = self.data_mgr.language
        months = SHORT_MONTHS.get(lang, SHORT_MONTHS["en"])
        if span == "week":
            return SHORT_WEEKDAYS.get(lang, SHORT_WEEKDAYS["en"])[first.weekday()], []
        if span == "year":
            return months[first.month - 1][:3], []
        days = f"{first.day}–{last.day}" if last > first else f"{first.day}"  # with the month under it
        return days, [self.muted(months[first.month - 1][:3], 9, max_lines=1)]

    def today_wide(self, planned: Optional[ft.Control]) -> ft.Control:
        header = ft.Row(
            [ft.Container(self.day_bar(), width=self.size(440)), self.toolbar()],
            spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        if self.store.is_skipped(self.store.day) and not self.store.entries(self.store.day):
            body = [header, *self.past_activity(), self.skipped_card(), *([planned] if planned else [])]
            return self.scroller(body)
        simple = self.store.simple() and self.store.data["targets"]["kcal"]
        dash: List[ft.Control] = [ft.Container(self.summary_wide(), expand=not simple)]
        if self.store.data["water_on"]:
            dash.append(ft.Container(self.water_card(), width=min(self.size(330), (self.page.width or 1380) * 0.24)))
        if simple:  # the gauges are narrow: the week so far fills the rest of the row
            dash.append(ft.Container(self.week_so_far(), expand=True))
        first, second = ([self.meal_card(m) for m in group] for group in (("breakfast", "dinner"), ("lunch", "snack")))
        advice, running = self.weight_advice_card() or self.target_advice_card() or self.advice_card(), self.break_status()
        meals = ft.Row(
            [ft.Column(first, spacing=10, expand=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
             ft.Column(second, spacing=10, expand=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)],
            spacing=12, vertical_alignment=ft.CrossAxisAlignment.START,
        )
        return self.scroller([
            header,
            *self.past_activity(),
            *([running] if running else []),
            *([advice] if advice else []),
            ft.Row(dash, spacing=12, vertical_alignment=ft.CrossAxisAlignment.STRETCH, intrinsic_height=True),
            *([planned] if planned else []),
            meals,
        ])

    def today(self) -> ft.Control:
        planned = self.planned_card()
        if self.store.day > date.today().isoformat():  # nothing can be logged ahead, only looked at
            ahead = [self.day_bar(), *([planned] if planned else [])]
            if self.mobile:
                return self.scroller(ahead)
            return ft.Column([ft.Container(c, width=self.size(420)) for c in ahead], spacing=10, expand=True)
        if not self.mobile:
            return self.today_wide(planned)
        if self.store.is_skipped(self.store.day) and not self.store.entries(self.store.day):
            return self.scroller([self.day_bar(), *self.past_activity(), self.skipped_card(),
                                  *([planned] if planned else []), ft.Container(height=80)])
        top = [self.summary(), *([planned] if planned else []), self.actions(), *([self.skip_button()] if self.can_skip() else [])]
        meals = [self.meal_card(m) for m in MEALS]
        water = [self.water_card()] if self.store.data["water_on"] else []
        advice, running = self.weight_advice_card() or self.target_advice_card() or self.advice_card(), self.break_status()
        return self.scroller([self.day_bar(), *self.past_activity(), *([running] if running else []),
                              *([advice] if advice else []), *top, *meals, *water,
                              ft.Container(height=80)])

    def scroller(self, controls: List[ft.Control]) -> ft.Column:
        return ft.Column(controls, spacing=10, scroll=ft.ScrollMode.AUTO, expand=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    # --- view: library ---

    def food_row(self, food: Dict[str, Any], recipe: Optional[Dict[str, Any]] = None) -> ft.Control:
        key = food["key"]
        pinned = key in self.store.data["pinned"]

        def pin(e):
            self.store.toggle_pin(key)
            self.on_changed()

        def delete(e):
            def confirm(ev):
                self.store.delete_food(key)
                self.close()

            self.dialog(ft.Icons.DELETE_OUTLINE_ROUNDED, food["name"], [self.text(self.t("food_delete_confirm"))], self.t("food_delete"), confirm)

        def log(e):
            self.portion(food, meal_for_hour(datetime.now().hour))

        def edit(e):
            self.edit_recipe({**recipe, "key": key}) if recipe else self.edit_food(food)

        label = ft.Column([self.text(food["name"], 13, bold=True), self.muted(f"{self.macro_line(food)} / 100 {self.unit('g')}", 10.5)],
                          spacing=0, tight=True, expand=True)
        planning = []  # what can be done with a recipe besides eating it
        if recipe and not self.data_mgr.view_mode:
            planning = [(ft.Icons.EVENT_REPEAT, "food_prep", lambda e: self.prep_dialog(recipe, food)),
                        (ft.Icons.ADD_SHOPPING_CART, "food_shop", lambda e: self.shop(recipe))]
        pin_icon = ft.Icons.PUSH_PIN if pinned else ft.Icons.PUSH_PIN_OUTLINED
        if self.mobile or getattr(self, "compact", False):  # one line each: the rest is in a menu, with its names
            if pinned:
                label.controls[0] = ft.Row(
                    [ft.Icon(ft.Icons.PUSH_PIN, size=self.size(13), color=self.p["primary_text"]),
                     self.text(food["name"], 13, bold=True, expand=True)],
                    spacing=4,
                )
            choices = [*planning, (pin_icon, "food_unpin" if pinned else "food_pin", pin),
                       (ft.Icons.EDIT_OUTLINED, "food_edit", edit), (ft.Icons.DELETE_OUTLINE_ROUNDED, "food_delete", delete)]
            menu = ft.PopupMenuButton(
                icon=ft.Icons.MORE_VERT, icon_size=self.size(20), icon_color=self.p["muted"], bgcolor=self.p["surface"],
                items=[
                    ft.PopupMenuItem(
                        content=ft.Row(
                            [ft.Icon(icon, size=self.size(18),
                                     color=self.p["danger_text"] if word == "food_delete" else self.p["primary_text"]),
                             self.text(self.t(word), 13)],
                            spacing=10,
                        ),
                        on_click=action,
                    )
                    for icon, word, action in choices
                ],
            )
            return ft.Row([label, self.add_button(log), menu], spacing=0)
        wide = []
        for icon, word, action in planning:
            wide.append(self.button(self.t(word), action, icon=icon))
            if word == "food_shop":
                wide[-1].tooltip = self.t("food_to_todo")
        return ft.Row(
            [
                label, *wide, self.add_button(log),
                self.icon_button(pin_icon, pin, self.t("food_pin"), self.p["primary"] if pinned else ""),
                self.icon_button(ft.Icons.EDIT_OUTLINED, edit, self.t("food_edit")),
                self.icon_button(ft.Icons.DELETE_OUTLINE_ROUNDED, delete, self.t("food_delete"), self.p["danger"]),
            ],
            spacing=2,
        )

    def short_day(self, iso: str) -> str:
        return format_short_date(self.data_mgr.language, date.fromisoformat(iso))

    def prep_dialog(self, recipe: Dict[str, Any], food: Dict[str, Any]) -> None:
        """Split a cooked batch of ``recipe`` into portions for the coming days."""
        cooked = float(recipe.get("cooked_g", 0) or 0) or sum(float(i.get("grams", 0) or 0) for i in recipe["ingredients"])
        count = self.field(self.t("food_prep_portions"), 4, number=True)
        meal_dd = self.meal_dropdown("lunch")
        today = date.today()
        start = ft.Dropdown(
            label=self.t("food_prep_start"), value="1",
            options=[ft.DropdownOption(key="0", text=self.t("food_today")),
                     ft.DropdownOption(key="1", text=self.t("food_tomorrow"))],
        )
        preview = self.text("", 12.5, bold=True)

        def portions() -> int:
            try:
                number = int((count.value or "").strip())
            except ValueError:
                return 0
            return number if 1 <= number <= MAX_PORTIONS else 0

        def first_day() -> date:
            return today + timedelta(days=int(start.value or "1"))

        def refresh(e=None) -> None:
            number = portions()
            grams = cooked / number if number else 0
            preview.value = self.t(
                "food_prep_each", n=number, grams=_num(grams), kcal=_num(scaled(food, grams)["kcal"]),
                date=self.short_day((first_day() + timedelta(days=number - 1)).isoformat()),
            ) if number else self.t("food_prep_bad", max=MAX_PORTIONS)
            if e is not None:
                preview.update()

        count.on_change = refresh
        start.on_select = refresh

        def save(e) -> None:
            number = portions()
            if not number:
                refresh()
                self.page.update()
                return
            self.store.plan_batch(food, cooked, number, meal_dd.value or "lunch", first_day().isoformat())
            self.page.pop_dialog()
            self.page.show_dialog(ft.SnackBar(content=ft.Text(self.t("food_prep_done", n=number))))
            self.on_changed()

        refresh()
        self.dialog(ft.Icons.EVENT_REPEAT, recipe["name"], [count, meal_dd, start, preview], self.t("food_prep_save"), save)

    def batch_list(self) -> List[ft.Control]:
        batches = self.store.batches()
        if not batches:
            return []
        rows: List[ft.Control] = []
        for batch in batches:
            def delete(e, ident=batch["batch"], name=batch["name"], left=batch["left"]):
                def confirm(ev):
                    self.store.delete_batch(ident)
                    self.close()

                self.dialog(ft.Icons.DELETE_OUTLINE_ROUNDED, name, [self.text(self.t("food_prep_delete", n=left))],
                            self.t("food_delete"), confirm)

            first = batch["items"][0]
            rows.append(ft.Column(
                [
                    ft.Row(
                        [
                            ft.Column(
                                [self.text(batch["name"], 13, bold=True),
                                 self.muted(f"{_num(batch['grams'])} {self.unit('g')} \u00b7 {_num(round(first.get('kcal', 0)))} {self.unit('kcal')} \u00b7 "
                                            f"{self.t('food_meal_' + first['meal'])}", 10.5)],
                                spacing=0, tight=True, expand=True,
                            ),
                            self.icon_button(ft.Icons.DELETE_OUTLINE_ROUNDED, delete, self.t("food_delete"), self.p["danger"]),
                        ],
                        spacing=4,
                    ),
                    ft.Row([self.portion_day(item) for item in batch["items"]], wrap=True, spacing=6, run_spacing=6),
                ],
                spacing=4, tight=True,
            ))
        rows.append(self.muted(self.t("food_prep_tap"), 10.5))
        return [self.section(self.t("food_prep_card"), rows, count=sum(b["left"] for b in batches))]

    def portion_day(self, item: Dict[str, Any]) -> ft.Control:
        """One planned portion as its day: today's is filled, a missed one is outlined in red."""
        day, today = date.fromisoformat(item["day"]), date.today()
        now = day == today
        color = contrast_text_for_bg(self.p["primary"]) if now else self.p["text"]
        names = SHORT_WEEKDAYS.get(self.data_mgr.language, SHORT_WEEKDAYS["en"])
        return ft.Container(
            content=ft.Column(
                [self.text(names[day.weekday()], 10, color), self.text(str(day.day), 14, color, True)],
                spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            width=self.size(46), padding=ft.Padding(0, 5, 0, 5), border_radius=10, ink=True,
            bgcolor=self.p["primary"] if now else with_alpha(self.p["primary"], 0.12),
            border=ft.Border.all(1, self.p["danger"] if day < today else with_alpha(self.p["primary"], 0.5)),
            on_click=lambda e: self.planned_portion(item),
        )

    def planned_portion(self, item: Dict[str, Any]) -> None:
        """Mark one planned portion eaten, once its day has come, or move it on."""
        arrived = item["day"] <= date.today().isoformat()

        def eat(e) -> None:
            self.store.eat_planned(item["id"])
            self.close()

        def skip(e) -> None:
            self.store.skip_planned(item["id"])
            self.close()

        controls = [
            self.text(f"{self.short_day(item['day'])} \u00b7 {self.t('food_meal_' + item['meal'])}", 13, bold=True),
            self.muted(f"{_num(item['grams'])} {self.unit('g')} \u00b7 {self.macro_line(item)}", 11.5),
            *([] if arrived else [self.muted(self.t("food_prep_future"), 10.5)]),
        ]
        self.dialog(ft.Icons.EVENT_REPEAT, item["name"], controls, self.t("food_eaten") if arrived else "",
                    eat, other=((self.t("food_skip"), skip),))

    def new_bar(self) -> ft.Control:
        """The phone's New food and New recipe: one full-width bar solid like the other main buttons."""
        color = contrast_text_for_bg(self.p["primary"])
        stacked = self.data_mgr.ui_scale > 1.15 or (self.page.width or 400) < 350

        def half(word: str, icon: str, action) -> ft.Control:
            return ft.Container(
                content=ft.Row(
                    [ft.Icon(icon, size=self.size(18), color=color),
                     self.text(self.t(word), 13.5, color, True)],
                    spacing=8, alignment=ft.MainAxisAlignment.CENTER,
                ),
                expand=not stacked, ink=True, padding=ft.Padding(6, 10, 6, 10), on_click=lambda e: action(),
            )

        return ft.Container(
            content=(ft.Column if stacked else ft.Row)(
                [half("food_new_food", ft.Icons.ADD_CIRCLE_OUTLINE, self.edit_food),
                 ft.Container(width=None if stacked else 1, height=1 if stacked else self.size(22), bgcolor=with_alpha(color, 0.55)),
                 half("food_new_recipe", ft.Icons.MENU_BOOK_OUTLINED, self.edit_recipe)],
                spacing=0,
            ),
            bgcolor=self.p["primary"],
            border_radius=12, clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        )

    def library(self) -> ft.Control:
        recipes = {f"r:{r['id']}": r for r in self.store.data["recipes"]}
        if not self.mobile:
            return self.library_wide(recipes)
        controls: List[ft.Control] = [
            self.new_bar() if self.mobile else ft.Row(
                [self.button(self.t("food_new_food"), lambda e: self.edit_food(), filled=True, icon=ft.Icons.ADD),
                 self.button(self.t("food_new_recipe"), lambda e: self.edit_recipe(), icon=ft.Icons.MENU_BOOK_OUTLINED)],
                wrap=True, spacing=8, run_spacing=8,
            ),
            *self.batch_list(),
        ]
        controls += [
            self.section(self.t("food_my_recipes"), [self.food_row(f, recipes[f["key"]]) for f in self.store.recipe_foods()],
                         self.t("food_no_recipes")),
            self.section(self.t("food_my_foods"), [self.food_row(f) for f in self.store.own_foods()], self.t("food_no_foods")),
            *self.meal_list(),
        ]
        return self.scroller(controls)

    def library_wide(self, recipes: Dict[str, Dict[str, Any]]) -> ft.Control:
        """PC: the buttons on top, recipes and meal prep on one side, foods and meals on the other."""
        bar = ft.Row(
            [self.button(self.t("food_new_food"), lambda e: self.edit_food(), filled=True, icon=ft.Icons.ADD),
             self.button(self.t("food_new_recipe"), lambda e: self.edit_recipe(), icon=ft.Icons.MENU_BOOK_OUTLINED)],
            wrap=True, spacing=8, run_spacing=8,
        )
        left = [
            *self.batch_list(),
            self.section(self.t("food_my_recipes"), [self.food_row(f, recipes[f["key"]]) for f in self.store.recipe_foods()],
                         self.t("food_no_recipes")),
        ]
        right = [
            self.section(self.t("food_my_foods"), [self.food_row(f) for f in self.store.own_foods()], self.t("food_no_foods")),
            *self.meal_list(),
        ]
        column = lambda items, share: ft.Column(
            items, spacing=10, expand=share, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        return self.scroller([
            bar, ft.Row([column(left, 3), column(right, 2)], spacing=12, vertical_alignment=ft.CrossAxisAlignment.START)])

    def meal_list(self) -> List[ft.Control]:
        rows: List[ft.Control] = []
        for meal in self.store.data["meals"]:
            def delete(e, meal_id=meal["id"], name=meal["name"]):
                def confirm(ev):
                    self.store.delete_meal(meal_id)
                    self.close()

                self.dialog(ft.Icons.DELETE_OUTLINE_ROUNDED, name, [self.text(self.t("food_delete_confirm"))], self.t("food_delete"), confirm)

            kcal = sum(float(i.get("kcal", 0) or 0) for i in meal["items"])
            contents = ", ".join(i["name"] for i in meal["items"])
            rows.append(ft.Row(
                [
                    ft.Column([self.text(meal["name"], 13, bold=True), self.muted(f"{_num(kcal)} {self.unit('kcal')} · {contents}", 10.5)],
                              spacing=0, tight=True, expand=True),
                    self.icon_button(ft.Icons.DELETE_OUTLINE_ROUNDED, delete, self.t("food_delete"), self.p["danger"]),
                ],
                spacing=4,
            ))
        return [self.section(self.t("food_my_meals"), rows, self.t("food_no_meals"))]

    # --- PC pages that hold two views at once ---

    def meals_wide(self) -> ft.Control:
        """PC: the day's meals, with the saved foods, recipes and meals beside them (under them when narrow)."""
        if (self.page.width or 1380) < self.size(1150):
            day, saved = self.today(), self.side_list()
            return self.scroller([*day.controls, *saved.controls])
        return ft.Row(
            [ft.Container(self.today(), expand=True), ft.Container(self.side_list(), width=self.size(320))],
            spacing=12, expand=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH)

    def side_list(self) -> ft.Control:
        recipes = {f"r:{r['id']}": r for r in self.store.data["recipes"]}
        holder = ft.Column(spacing=10, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        def fill(query: str = "") -> None:
            wanted = query.strip().casefold()
            match = lambda items: [f for f in items if wanted in f["name"].casefold()]
            self.compact = True  # a narrow column: each row's actions go into its menu
            holder.controls = [
                self.section(self.t("food_my_foods"), [self.food_row(f) for f in match(self.store.own_foods())], self.t("food_no_foods")),
                self.section(self.t("food_my_recipes"), [self.food_row(f, recipes[f["key"]]) for f in match(self.store.recipe_foods())],
                             self.t("food_no_recipes")),
                *([] if wanted else self.meal_list()),
            ]
            self.compact = False

        def search(e) -> None:
            fill(e.control.value or "")
            holder.update()

        fill()
        bar = ft.Row(
            [self.button(self.t("food_new_food"), lambda e: self.edit_food(), filled=True, icon=ft.Icons.ADD),
             self.button(self.t("food_new_recipe"), lambda e: self.edit_recipe(), icon=ft.Icons.MENU_BOOK_OUTLINED)],
            wrap=True, spacing=8, run_spacing=8,
        )
        box = self.field(self.t("food_search_mine"), dense=True, on_change=search)
        return self.scroller([bar, box, *self.batch_list(), holder])

    def health_wide(self) -> ft.Control:
        """PC: eating statistics and the body side by side, under one choice of period."""
        stats = self.store.stats(self.store.period)
        if stats["logged"]:
            eating = [*self.overview(stats), self.muted(self.t("food_st_note"), 10.5)]
            breakdowns = self.breakdowns(stats)
        else:
            eating, breakdowns = [self.muted(self.t("food_st_empty"))], []
        tracked = bool(self.store.data["mood_track"])
        pause = [card for card in [self.break_card()] if card]
        first = [self.calories_card(), *eating, *breakdowns]
        second = [self.weight_card(), *self.activity_card(stacked=True), *self.activity_history()]
        third = [*([self.mood_card(stacked=True), self.mood_history()] if tracked else []), self.bmi_card(), *pause, self.plan_card()]
        columns = ft.Row(
            [ft.Container(self.scroller(c), expand=True) for c in (first, second, third)],
            spacing=12, expand=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH)
        return ft.Column([self.period_picker(), columns], spacing=10, expand=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def glance(self) -> ft.Control:
        """For the PC's Today page: today's figures, water and what was planned."""
        self.store.day = date.today().isoformat()
        planned = self.planned_card()
        return ft.Column([
            self.summary(),
            *([self.water_card()] if self.store.data["water_on"] else []),
            *([planned] if planned else []),
            self.button(self.t("food_add"), lambda e: self.add_food(), icon=ft.Icons.ADD),
        ])

    # --- view: progress ---

    def period_picker(self) -> ft.Control:
        def pick(days: int):
            def handler(e):
                self.store.period = days
                self.on_changed()
            return handler

        return ft.Row(
            [self.button(self.t("food_period_days", n=n), pick(n), filled=n == self.store.period) for n in (7, 30, 90)],
            wrap=True, spacing=8, run_spacing=8,
        )

    def tile(self, label: str, value: str, note: str = "") -> ft.Control:
        controls = [self.muted(label), self.text(value, 19, bold=True), *([self.muted(note, 10.5)] if note else [])]
        card = self.card(controls, expand=True)
        card.content.spacing = 2
        return card

    def shares_card(self, title: str, rows: List[tuple]) -> ft.Control:
        controls: List[ft.Control] = [self.text(self.t(title), 14, bold=True)]
        for label, share, hue in rows:
            controls.append(ft.Column(
                [
                    ft.Row([self.muted(label, expand=True), self.text(f"{share * 100:.0f} %", 11.5)]),
                    ft.ProgressBar(value=share, color=tone(hue), bgcolor=with_alpha(hue, 0.18), bar_height=7, border_radius=4),
                ],
                spacing=3, tight=True,
            ))
        return self.card(controls)

    def overview(self, stats: Dict[str, Any], per_row: int = 2) -> List[ft.Control]:
        t, targets, days = self.t, self.store.data["targets"], self.store.period
        average, logged = stats["average"], stats["logged"]
        of = lambda n: t("food_st_of", n=n, m=logged)
        tiles = [
            self.tile(t("food_st_kcal"), f"{_num(round(average['kcal']))} {self.unit('kcal')}",
                      t("food_target_line", kcal=_num(targets["kcal"])) if targets["kcal"] else ""),
        ]
        if "protein" in self.store.shown_macros():
            tiles.append(self.tile(t("food_st_protein"), f"{_num(round(average['protein']))} {self.unit('g')}",
                                   t("food_st_protein_hit", n=stats["protein_hits"], m=logged) if stats["protein_hits"] is not None else ""))
        if stats["on_target"] is not None:
            tiles.append(self.tile(t("food_st_on_target"), of(stats["on_target"]), t("food_st_within_build" if self.store.building() else "food_st_within")))
        tiles.append(self.tile(t("food_st_days"), t("food_st_of", n=logged, m=days),
                               t("food_st_skipped", n=stats["skipped"]) if stats["skipped"] else ""))
        if stats["water"] is not None and self.store.data["water_on"]:
            tiles.append(self.tile(t("food_water"), f"{_num(round(stats['water']))} {self.unit('ml')}",
                                   t("food_st_water_hit", n=stats["water_hits"]) if stats["water_hits"] is not None else ""))
        if stats["weekend"] is not None and stats["weekdays"] is not None:
            tiles.append(self.tile(t("food_st_weekend"), f"{_num(round(stats['weekend']))} {self.unit('kcal')}",
                                   t("food_st_weekdays", kcal=_num(round(stats["weekdays"])))))
        rows = []
        for i in range(0, len(tiles), per_row):
            pair = tiles[i:i + per_row]
            pair += [ft.Container(expand=True) for _ in range(per_row - len(pair))]
            rows.append(ft.Row(pair, spacing=8, intrinsic_height=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH))
        return rows

    def breakdowns(self, stats: Dict[str, Any]) -> List[ft.Control]:
        cards: List[ft.Control] = []
        if stats["split"] and not self.store.simple():
            cards.append(self.shares_card("food_st_split", [(self.t(f"food_{k}"), v, tone(_HUES[k])) for k, v in stats["split"].items()]))
        if stats["meals"]:
            cards.append(self.shares_card("food_st_meals", [(self.t(f"food_meal_{k}"), stats["meals"][k], self.p["primary"]) for k in MEALS]))
        if stats["top"]:
            rows = [
                ft.Row([self.text(name, 12.5, expand=True), self.muted(f"{count}× · {_num(round(kcal))} {self.unit('kcal')}")], spacing=8)
                for name, count, kcal in stats["top"]
            ]
            cards.append(self.card([self.text(self.t("food_st_top"), 14, bold=True), *rows]))
        return cards

    def calories_card(self) -> ft.Control:
        lang, today = self.data_mgr.language, date.today()
        offset = self.store.week  # 0 = this week, -1 = the one before
        monday = today - timedelta(days=today.weekday()) + timedelta(weeks=offset)
        days = [monday + timedelta(days=i) for i in range(7)]
        span = f"{format_short_date(lang, days[0])} – {format_short_date(lang, days[-1])}"
        title = self.t("food_this_week") if offset == 0 else self.t("food_prev_week") if offset == -1 else span

        def go(step: int):
            def handler(e):
                self.store.week = min(0, offset + step)
                self.on_changed()
            return handler

        names = SHORT_WEEKDAYS.get(lang, SHORT_WEEKDAYS["en"])
        target = self.store.data["targets"]["kcal"]
        bars = []
        for day, name in zip(days, names):
            kcal = self.store.totals(day.isoformat())["kcal"]
            limit = self.store.targets_on(day.isoformat())["kcal"]
            bars.append((f"{name} {day.day}", kcal, self.day_hue(day.isoformat(), kcal, limit)))
        return self.card([
            self.text(self.t("food_calories_week"), 14, bold=True),
            self.stepper(title, span if title != span else "", go(-1), go(1) if offset < 0 else None),
            build_vertical_bar_chart(
                bars, self.p, scale=min(self.data_mgr.ui_scale, 1.0 if (self.page.width or 400) < 350 else 1.1) if self.mobile else self.data_mgr.ui_scale, cur="",
                ref_line=(target, self.t("food_target_line", kcal=_num(target)), tone(CARBS_HUE)) if target else None,
                height=210, blank_zero=True,
            ),
        ])

    def weight_chart(self) -> Optional[ft.Control]:
        series = self.store.weight_series(max(30, self.store.period))
        return self.line_chart(series, goal=self.store.data["goal"]["weight"]) if series else None

    def line_chart(self, series: List[tuple], healthy: Optional[tuple] = None, goal: float = 0) -> ft.Control:
        """Dots for each (date, value, average) and a line through the averages; ``healthy`` shades a band,
        ``goal`` draws a dashed line."""
        p, size, lang = self.p, self.size, self.data_mgr.language
        first = date.fromisoformat(series[0][0])
        span = max(1, (date.fromisoformat(series[-1][0]) - first).days)
        values = [v for _d, value, avg in series for v in (value, avg)]
        low, high = min(values) - 0.5, max(values) + 0.5
        if healthy and low > healthy[1]:
            low = healthy[1] - 0.5  # keep the edge of the healthy band in sight
        if healthy and high < healthy[0]:
            high = healthy[0] + 0.5
        if goal:
            low, high = min(low, goal - 0.5), max(high, goal + 0.5)

        def draw(w: float, h: float) -> List[cv.Shape]:
            left, right, top, bottom = 44.0, 12.0, 10.0, 24.0
            cw, ch = max(80.0, w - left - right), max(60.0, h - top - bottom)
            style = ft.TextStyle(size=round(size(9.5), 1), color=p["muted"])

            def x(day: str) -> float:
                return left + (cw * (date.fromisoformat(day) - first).days / span if len(series) > 1 else cw / 2)

            def y(value: float) -> float:
                return top + ch * (1 - (value - low) / (high - low))

            shapes: List[cv.Shape] = []
            if healthy:
                bottom_edge, top_edge = max(low, healthy[0]), min(high, healthy[1])
                if top_edge > bottom_edge:
                    band = paint(color=with_alpha(tone(BMI_HUES["normal"]), 0.16), style=ft.PaintingStyle.FILL)
                    shapes.append(cv.Rect(x=left, y=y(top_edge), width=cw, height=y(bottom_edge) - y(top_edge), paint=band))
            grid = paint(color=with_alpha(p["muted"], 0.25), stroke_width=1, style=ft.PaintingStyle.STROKE)
            for step in range(4):
                value = low + (high - low) * step / 3
                shapes.append(cv.Line(left, y(value), left + cw, y(value), paint=grid))
                shapes.append(cv.Text(x=left - 6, y=y(value), value=f"{value:.1f}", alignment=ft.Alignment.CENTER_RIGHT, style=style))
            if goal:
                mark = paint(color=tone(BMI_HUES["normal"]), stroke_width=1.6, style=ft.PaintingStyle.STROKE, stroke_dash_pattern=[6, 4])
                shapes.append(cv.Line(left, y(goal), left + cw, y(goal), paint=mark))
                shapes.append(cv.Text(x=left + cw, y=y(goal) - 8, value=self.t("food_goal_line", kg=f"{goal:g}"),
                                      alignment=ft.Alignment.CENTER_RIGHT, style=ft.TextStyle(size=round(size(9.5), 1), color=tone(BMI_HUES["normal"]))))
            line = paint(color=p["primary_text"], stroke_width=2.4, style=ft.PaintingStyle.STROKE)
            for (day_a, _v, avg_a), (day_b, _v2, avg_b) in zip(series, series[1:]):
                shapes.append(cv.Line(x(day_a), y(avg_a), x(day_b), y(avg_b), paint=line))
            dot = paint(color=with_alpha(p["muted"], 0.9), style=ft.PaintingStyle.FILL)
            shapes += [cv.Circle(x(day), y(value), 3, paint=dot) for day, value, _avg in series]
            for day, align in ((series[0][0], ft.Alignment.CENTER_LEFT), (series[-1][0], ft.Alignment.CENTER_RIGHT)):
                at = left if align == ft.Alignment.CENTER_LEFT else left + cw
                shapes.append(cv.Text(x=at, y=top + ch + 13, value=format_short_date(lang, date.fromisoformat(day)), alignment=align, style=style))
            return shapes

        return make_responsive_canvas(draw, default_w=340.0 if self.mobile else 560.0, height=200)

    # --- BMI ---

    def bmi_scale(self, value: float) -> ft.Control:
        """The four ranges side by side, with a pointer at ``value``."""
        p, size = self.p, self.size
        limits = self.store.bmi_limits()
        edges = (15.0, *limits, 40.0)

        def draw(w: float, h: float) -> List[cv.Shape]:
            def x(v: float) -> float:
                return 8 + (w - 16) * (min(edges[-1], max(edges[0], v)) - edges[0]) / (edges[-1] - edges[0])

            shapes: List[cv.Shape] = []
            for name, start, end in zip(BMI_HUES, edges, edges[1:]):
                fill = paint(color=tone(BMI_HUES[name]), style=ft.PaintingStyle.FILL)
                shapes.append(cv.Rect(x=x(start) + 1, y=14, width=max(0.0, x(end) - x(start) - 2), height=12, border_radius=3, paint=fill))
            ink = paint(color=p["text"], style=ft.PaintingStyle.FILL)
            at = x(value)
            shapes.append(cv.Path([cv.Path.MoveTo(at - 7, 2), cv.Path.LineTo(at + 7, 2), cv.Path.LineTo(at, 13), cv.Path.Close()], paint=ink))
            shapes.append(cv.Rect(x=at - 1.5, y=12, width=3, height=16, paint=ink))
            style = ft.TextStyle(size=round(size(9.5), 1), color=p["muted"])
            shapes += [cv.Text(x=x(v), y=38, value=f"{v:g}", alignment=ft.Alignment.CENTER, style=style) for v in limits]
            return shapes

        return make_responsive_canvas(draw, default_w=340.0 if self.mobile else 560.0, height=48)

    def bmi_card(self) -> ft.Control:
        t, store, cm, kg = self.t, self.store, self.store.data["height_cm"], self.store.latest_weight()
        body, age, limits = store.data["body"], store.age(), store.bmi_limits()
        header = ft.Row(
            [self.text(t("food_bmi"), 14, bold=True, expand=True),
             self.button(t("food_measurements"), lambda e: self.measurements(), icon=ft.Icons.STRAIGHTEN)],
        )
        if not cm or kg is None:
            return self.card([header, self.muted(t("food_height_help" if not cm else "food_bmi_need_weight"))])

        value = bmi(kg, cm)
        adult = not age or age >= ADULT_AGE
        controls: List[ft.Control] = [header]
        number = self.text(f"{value:.1f}", 30, bold=True)
        if not adult:
            controls += [number, self.muted(t("food_bmi_young", age=ADULT_AGE))]
        else:
            category = bmi_category(value, limits)
            low, high = healthy_weights(cm, limits)
            if category == "under":
                gap = t("food_bmi_below", kg=f"{low - kg:.1f}")
            elif category == "normal":
                gap = t("food_bmi_inside")
            else:
                gap = t("food_bmi_above", kg=f"{max(0.1, kg - high):.1f}")
            controls += [
                ft.Row([number, self.text(t(f"food_bmi_{category}"), 14, tone(BMI_HUES[category]), True)],
                       spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                self.bmi_scale(value),
                self.text(t("food_bmi_range", cm=cm, low=f"{low:.1f}", high=f"{high:.1f}"), 12.5),
                self.muted(gap),
            ]

        def measure(label: str, amount: str, note: str, hue: str = "") -> ft.Control:
            return ft.Column(
                [ft.Row([self.text(label, 12.5, expand=True), self.text(amount, 15, bold=True)]),
                 self.text(note, 10.5, hue or self.p["muted"])],
                spacing=0, tight=True,
            )

        missing = []
        if body["waist"]:
            ratio = body["waist"] / cm
            kind = waist_category(ratio)
            controls.append(measure(t("food_waist_ratio"), f"{ratio:.2f}", t(f"food_waist_{kind}"), tone(WAIST_HUES[kind])))
        else:
            missing.append(t("food_need_waist"))
        fat = tape_body_fat(body["sex"], cm, body["waist"], body["neck"], body["hip"]) if adult else None
        source = "food_fat_by_tape"
        if fat is None:
            fat, source = bmi_body_fat(value, age, body["sex"]), "food_fat_by_bmi"
        if fat is not None:
            controls.append(measure(t("food_body_fat"), f"{fat:.0f} %", f"{t(source)} · {t('food_fat_mass', kg=f'{kg * fat / 100:.1f}')}"))
        # part of the tape set is filled in: say what else it takes
        needed = ["waist", "neck"] + (["hip"] if body["sex"] == "female" else [])
        absent = [k for k in needed if not body[k]] + ([] if body["sex"] else ["sex"])
        partly = adult and any(body[k] for k in needed) and bool(absent)
        if partly:
            missing.append(t("food_need_tape", what=", ".join(t(f"food_tape_{k}") for k in absent)))
        elif fat is None and adult:
            missing.append(t("food_need_fat"))
        controls += [self.muted(text) for text in missing]

        days = max(30, store.period)
        series = [(day, bmi(w, cm), bmi(trend, cm)) for day, w, trend in store.weight_series(days)]
        if len(series) > 1:
            since = format_short_date(self.data_mgr.language, date.fromisoformat(series[0][0]))
            controls += [
                self.muted(t("food_bmi_change", date=since, change=f"{series[-1][2] - series[0][2]:+.1f}")),
                self.line_chart(series, healthy=(limits[0], limits[1]) if adult else None),
            ]
        controls.append(self.muted(t("food_bmi_note"), 10.5))
        return self.card(controls)

    def progress(self) -> ft.Control:
        stats = self.store.stats(self.store.period)
        if stats["logged"]:
            overview = [*self.overview(stats), self.muted(self.t("food_st_note"), 10.5)]
            breakdowns = self.breakdowns(stats)
        else:
            overview, breakdowns = [self.muted(self.t("food_st_empty"))], []
        calories = self.calories_card()
        if self.mobile:  # the week chart first; the period buttons sit above what they change
            return self.scroller([calories, self.period_picker(), *overview, *breakdowns, ft.Container(height=80)])
        if stats["logged"]:  # PC: the figures and the week chart in the wider column, the breakdowns beside them
            overview = [*self.overview(stats, 3), self.muted(self.t("food_st_note"), 10.5)]
        return self.two_columns([*overview, calories], breakdowns, ratio=(3, 2))

    def two_columns(self, left: List[ft.Control], right: List[ft.Control], ratio: tuple = (1, 1)) -> ft.Control:
        """PC layout: the period buttons stay above both columns, so the boxes under them start level."""
        columns = ft.Row(
            [ft.Container(self.scroller(left), expand=ratio[0]), ft.Container(self.scroller(right), expand=ratio[1])],
            spacing=12, expand=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        return ft.Column([self.period_picker(), columns], spacing=10, expand=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def body(self) -> ft.Control:
        weights, plan, bmi_box = self.weight_card(), self.plan_card(), self.bmi_card()
        pause = [card for card in [self.break_card()] if card]
        tracked = bool(self.store.data["mood_track"])
        feel = [self.mood_card(stacked=not self.mobile)] if tracked else []
        feel_history = [self.mood_history()] if tracked else []
        if self.mobile:
            return self.scroller([*feel, *self.activity_card(), *feel_history, *self.activity_history(), self.period_picker(), weights, plan, *pause,
                                  bmi_box, ft.Container(height=80)])
        # PC: weight, the body figures and the plan side by side, so nothing is further down than it needs to be
        columns = ft.Row(
            [ft.Container(self.scroller(c), expand=True)
             for c in ([*feel, *self.activity_card(stacked=True), weights], [*feel_history, bmi_box], [*self.activity_history(), *pause, plan])],
            spacing=12, expand=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        return ft.Column([self.period_picker(), columns], spacing=10, expand=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def weight_progress(self) -> List[ft.Control]:
        """Change over the period and, with a goal, when the recent pace would reach it."""
        change = self.store.weight_change(max(30, self.store.period))
        if not change:
            return []
        lang, kg = self.data_mgr.language, self.store.latest_weight()
        since = format_short_date(lang, date.fromisoformat(change["since"]))
        text = f"{change['change']:+.1f} {self.unit('kg')} {self.t('food_st_since', date=since)}"
        pace = change["pace"]
        if pace is not None:
            text += f" · {self.t('food_st_per_' + change['unit'], kg=format(pace, '+.2f'))}"
        out: List[ft.Control] = [self.text(text, 12.5, bold=True)]
        goal = self.store.data["goal"]["weight"]
        if pace is None:
            return out
        per_day = pace / (7 if change["unit"] == "week" else 30.4)
        # a break bends the recent pace, so no arrival date is guessed during one
        if goal and abs(goal - kg) >= 0.5 and (goal - kg) * per_day > 0 and not self.store.break_days_left():
            days = (goal - kg) / per_day
            if days < 365 * 3:
                when = format_short_date(lang, date.today() + timedelta(days=days), include_year=True)
                out.append(self.muted(self.t("food_goal_eta", kg=f"{goal:g}", date=when)))
        if per_day * 7 < -0.01 * kg:
            out.append(self.text(self.t("food_too_fast"), 11.5, tone(BMI_HUES["over"])))
        return out

    def weight_card(self) -> ft.Control:
        today = date.today()
        saved = self.store.data["weights"].get(today.isoformat(), 0)
        weight = self.field(self.t("food_weight_today"), saved, number=True, expand=True)

        def save(e) -> None:
            kg = self.read(weight)
            if kg is None:
                return
            self.store.set_weight(today.isoformat(), kg)
            self.on_changed()

        series = self.store.weight_series(max(30, self.store.period))
        weight_card: List[ft.Control] = [
            self.text(self.t("food_weight"), 14, bold=True),
            ft.Row([weight, self.button(self.t("food_save"), save, filled=True)], spacing=8),
        ]
        chart = self.weight_chart()
        if chart:
            day, latest, average = series[-1]
            smoothing, gap = self.store.weight_smoothing(), self.store.weigh_in_gap()
            facts = [self.t("food_weight_latest", latest=f"{latest:.1f}",
                            date=format_short_date(self.data_mgr.language, date.fromisoformat(day)))]
            if smoothing:
                facts.append(self.t(f"food_weight_avg_{smoothing}", average=f"{average:.1f}"))
            weight_card += [self.muted(" · ".join(facts)), chart,
                            self.muted(self.t(f"food_weight_legend_{smoothing or 'plain'}"), 10.5)]
            if gap and gap >= 2:
                weight_card.append(self.muted(self.t("food_weight_every", n=f"{gap:.0f}"), 10.5))
        else:
            weight_card.append(self.muted(self.t("food_no_weight")))
        weight_card += self.weight_progress()
        return self.card(weight_card)

    # --- goal and daily calories ---

    def choice(self, title: str, note: str, selected: bool, on_click, value: str = "", disabled: bool = False) -> ft.Control:
        """A row to pick; its text wraps, unlike a checkbox label."""
        head = [self.text(title, 12.5, bold=True, expand=True)]
        if value:
            head.append(self.text(value, 14, bold=True))
        return ft.Container(
            content=ft.Column([ft.Row(head, spacing=8), *([self.muted(note, 10.5)] if note else [])], spacing=1, tight=True),
            ink=not disabled, on_click=None if disabled else on_click, opacity=0.45 if disabled else 1.0,
            border_radius=8, padding=ft.Padding(10, 8, 10, 8),
            bgcolor=with_alpha(self.p["primary"], 0.14) if selected else None,
            border=ft.Border.all(1.5 if selected else 1, self.p["primary"] if selected else self.p["border"]),
        )

    def goal_dialog(self) -> None:
        goal = self.store.data["goal"]
        weight = self.field(self.t("food_goal_weight"), goal["weight"], number=True)
        picked = {"activity": self.store.data["body"]["activity"], "kind": self.store.goal_kind() or "lose"}
        kinds = ft.Row([], spacing=4)
        note = self.muted("", 10.5)
        rows = ft.Column([], spacing=6, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        def fill() -> None:
            def pick(key):
                def handler(e):
                    picked["activity"] = key
                    fill()
                    self.page.update()
                return handler

            def aim(key):
                def handler(e):
                    picked["kind"], weight.error = key, None
                    fill()
                    self.page.update()
                return handler

            kind = picked["kind"]
            kinds.controls = [self.pill(f"food_kind_{k}", kind == k, aim(k)) for k in KINDS]
            weight.visible, note.visible = kind != "maintain", kind == "build"
            note.value = self.t("food_build_note")
            weight.label = self.t("food_goal_weight_optional" if kind == "build" else "food_goal_weight")
            rows.controls = [
                self.choice(self.t(f"food_act_{k}"), self.t(f"food_act_{k}_note"), picked["activity"] == k, pick(k))
                for k in ACTIVITY
            ]

        def save(e) -> None:
            kind, kg = picked["kind"], 0.0
            if kind != "maintain":
                kg = self.read(weight, required=kind == "lose")
                if kg is None:
                    return
            cm, now = self.store.data["height_cm"], self.store.latest_weight()
            lowest = healthy_weights(cm)[0] if cm else 30.0
            error = ""
            if kg and not lowest - 0.05 <= kg <= 300:
                error = self.t("food_goal_low", kg=f"{lowest:.1f}")
            elif kg and now and kind == "lose" and kg > now + 0.5:
                error = self.t("food_goal_not_below", kg=f"{now:g}")
            elif kg and now and kind == "build" and kg < now - 0.5:
                error = self.t("food_goal_not_above", kg=f"{now:g}")
            if error:
                weight.error = error
                self.page.update()
                return
            if not picked["activity"]:
                note.value, note.visible = self.t("food_pick_activity"), True  # the weight box may be hidden
                self.page.update()
                return
            self.store.set_body(activity=picked["activity"])
            self.store.set_goal(weight=round(kg, 1), kind=kind)
            self.close()

        fill()
        self.dialog(ft.Icons.FLAG_OUTLINED, self.t("food_goal"), [kinds, weight, self.muted(self.t("food_activity")), rows, note],
                    self.t("food_save"), save)

    def use_plan(self, option: Dict[str, Any]) -> None:
        self.store.set_settings({k: option[k] for k in ("kcal", "protein", "carbs", "fat")}, self.store.data["protein_first"])
        self.page.show_dialog(ft.SnackBar(content=ft.Text(self.t("food_targets_set", kcal=_num(option["kcal"])))))
        self.on_changed()

    def plan_card(self) -> ft.Control:
        t, store = self.t, self.store
        goal, body = store.data["goal"], store.data["body"]
        header = ft.Row(
            [self.text(t("food_plan"), 14, bold=True, expand=True),
             self.button(t("food_goal"), lambda e: self.goal_dialog(), icon=ft.Icons.FLAG_OUTLINED)],
        )
        plan = store.plan()
        if plan["status"] == "missing":
            absent = [name for name, have in (
                ("weight", store.latest_weight()), ("height", store.data["height_cm"]), ("born", body["birth_year"]),
                ("sex", body["sex"]),
                ("goal", body["activity"] and (goal["weight"] or goal["kind"] in ("build", "maintain"))),
            ) if not have]
            controls = [header, self.muted(t("food_plan_needs", what=", ".join(t(f"food_need_{k}") for k in absent)))]
            if {"height", "born", "sex"} & set(absent):
                controls.append(self.button(t("food_measurements"), lambda e: self.measurements(), icon=ft.Icons.STRAIGHTEN))
            return self.card(controls)
        if plan["status"] == "young":
            return self.card([header, self.muted(t("food_plan_young", age=ADULT_AGE))])
        if plan["status"] == "goal_low":
            return self.card([header, self.muted(t("food_goal_low", kg=f"{plan['lowest']:.1f}"))])

        lang, direction = self.data_mgr.language, plan["direction"]
        chosen, kind = store.chosen_option(plan), store.goal_kind()
        aim = [t(f"food_kind_{kind}")] if kind else []
        if goal["weight"] and kind != "maintain":
            aim.append(t("food_goal_line", kg=f"{goal['weight']:g}"))
        aim.append(t(f"food_act_{body['activity']}"))

        def pick(pace: str):
            def handler(e):
                store.set_goal(pace=pace)
                self.on_changed()
            return handler

        controls = [
            header,
            self.muted(" · ".join(aim)),
            self.text(t("food_plan_keep", kcal=_num(plan["maintain"])), 12.5),
        ]
        if direction == "keep":
            controls.append(self.muted(t("food_plan_keeping" if kind == "maintain" else "food_plan_reached")))
        else:
            for option in plan["options"]:
                if option["blocked"] == "floor":
                    note = t("food_plan_no_floor", kcal=_num(FLOOR[body["sex"]]))
                elif option["blocked"] == "rate":
                    note = t("food_plan_no_rate")
                else:
                    note = t("food_plan_rate", kg=f"{option['rate']:.2f}")
                    if option["date"]:
                        note += " · " + t("food_plan_by", date=format_short_date(lang, option["date"], include_year=True))
                    if option["floored"]:
                        note += " · " + t("food_plan_floor")
                controls.append(self.choice(
                    t(f"food_pace_{option['pace']}"), note, option is chosen, pick(option["pace"]),
                    "" if option["blocked"] else f"{_num(option['kcal'])} {self.unit('kcal')}", disabled=bool(option["blocked"])))
        controls += [
            self.muted(t("food_plan_macros", protein=chosen["protein"], carbs=chosen["carbs"], fat=chosen["fat"])),
            self.button(t("food_plan_use"), lambda e: self.use_plan(chosen), filled=True, icon=ft.Icons.CHECK),
            self.muted(t("food_plan_note"), 10.5),
            *([self.muted(t("food_build_note"), 10.5)] if kind == "build" else []),
        ]
        return self.card(controls)


def build_food_view(
    page: ft.Page, data_mgr, store: Nutrition, view: str, *, p: Dict[str, str], t: Callable[..., str],
    on_changed: Callable[[], None], mobile: bool, size: Callable[[float], float] = lambda x: x,
) -> ft.Control:
    if store.finish_break():
        page.show_dialog(ft.SnackBar(content=ft.Text(t("break_over", kcal=_num(store.data["targets"]["kcal"])))))
    screen = _Screen(page, data_mgr, store, p, t, mobile, size, on_changed)
    return {"today": screen.today, "library": screen.library, "progress": screen.progress, "body": screen.body,
            "meals": screen.meals_wide, "health": screen.health_wide, "glance": screen.glance}[view]()


def tell_set_aside(page: ft.Page, store: Nutrition, t: Callable[..., str]) -> None:
    """Say so when the food file could not be read and was put aside: Food then starts empty."""
    if not store.set_aside:
        return
    name, store.set_aside = os.path.basename(store.set_aside), ""
    page.show_dialog(ft.AlertDialog(
        title=heading(ft.Icons.WARNING_AMBER_ROUNDED, ft.Text(t("food_aside_title"))),
        content=ft.Text(t("food_aside_body", name=name)),
        actions=[ft.TextButton(content=ft.Text(t("cal_confirm")), on_click=lambda _e: page.pop_dialog())],
    ))


def open_add_food(page, data_mgr, store: Nutrition, *, p, t, on_changed) -> None:
    """For the phone's + button: quick add."""
    _Screen(page, data_mgr, store, p, t, True, lambda x: x, on_changed).quick_add()


def build_food_settings(
    store: Nutrition, t: Callable[..., str], on_change: Callable[[], None], p: Dict[str, str],
    size: Callable[[float], float] = lambda x: x, *, page: Optional[ft.Page] = None, lang: str = "en",
    on_time: Callable[[], None] = lambda: None,
) -> ft.Control:
    """The Food page of Settings: the section's switch, then its choices, greyed out while it is off."""
    def switch(title: str, note: str, value: bool, save, usable: bool = True, indent: int = 0) -> ft.Control:
        def changed(e) -> None:
            save(bool(e.control.value))
            on_change()

        words: List[ft.Control] = [ft.Text(title, size=size(13), weight=ft.FontWeight.BOLD, color=p["text"])]
        if note:
            words.append(ft.Text(note, size=size(11.5), color=p["muted"]))
        return ft.Container(
            padding=ft.Padding(indent, 0, 0, 0), opacity=1.0 if usable else 0.4,
            content=ft.Row(
                [ft.Column(words, spacing=2, tight=True, expand=True),
                 ft.Switch(value=value, disabled=not usable, on_change=changed)],
                spacing=10,
            ),
        )

    def option(key: str):
        return lambda on: store.set_option(key, on)

    on, data = store.enabled, store.data
    asked = on and bool(data["mood_track"] or data["workouts_on"])  # the check-in needs something to ask about

    def reminder_time() -> List[ft.Control]:
        """When the daily check-in comes; greyed out while there is none."""
        if page is None:
            return []
        usable = asked and data["reminders"]["mood_on"]

        def chosen(value: str) -> None:  # the settings screen stays as it is, only the reminder is planned anew
            store.set_reminders(mood_at=value)
            on_time()

        picker = TimeField(
            page, p, label=t("food_time"), value=data["reminders"]["mood_at"], lang=lang,
            cancel=t("cal_cancel"), confirm=t("cal_confirm"), disabled=not usable, on_change=chosen,
        )
        picker.control.width = size(160)
        return [ft.Row([picker.control], opacity=1.0 if usable else 0.4)]

    return ft.Column(
        [
            switch(t("food_enable"), t("food_enable_help"), on, store.set_enabled),
            ft.Divider(height=1, color=p["border"]),
            switch(t("food_simple"), t("food_simple_building" if store.building() else "food_simple_help"), data["protein_first"], option("protein_first"), on),
            switch(t("food_show_protein"), "", data["show_protein"], option("show_protein"), on and data["protein_first"], 18),
            ft.Divider(height=1, color=p["border"]),
            switch(t("food_water_track"), t("food_water_track_help"), data["water_on"], option("water_on"), on),
            ft.Divider(height=1, color=p["border"]),
            switch(t("workout_track"), t("workout_track_help"), data["workouts_on"], option("workouts_on"), on),
            ft.Divider(height=1, color=p["border"]),
            switch(t("mood_track"), t("mood_track_help"), data["mood_track"], option("mood_track"), on),
            ft.Divider(height=1, color=p["border"]),
            switch(t("food_mood_reminder"), t("food_mood_reminder_help"),
                   data["reminders"]["mood_on"], lambda value: store.set_reminders(mood_on=value), asked),
            *reminder_time(),
        ],
        spacing=12, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
