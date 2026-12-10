"""Food section screens and dialogs, shared by the PC and Android apps.

Views: "today" (log a day), "library" (own foods, recipes, meals and prices), "progress" (eating statistics),
"body" (weight, goal and BMI).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

import flet as ft
import flet.canvas as cv

from budget_data_manager import contrast_text_for_bg, parse_amount
from charts import build_vertical_bar_chart, make_responsive_canvas, with_alpha
from nutrition_data import (
    ACTIVITY, ADULT_AGE, FLOOR, MAX_PORTIONS, MEALS, PACES, Nutrition, bmi, bmi_body_fat, bmi_category, healthy_weights, meal_for_hour, recipe_per100,
    recipe_totals, scaled, tape_body_fat, waist_category,
)
from translations import SHORT_WEEKDAYS, format_short_date
from ui_kit import TimeField, heading, titled

VIEWS = ("today", "library", "progress", "body")
PROTEIN_HUE, CARBS_HUE, FAT_HUE, WATER_HUE = "#10B981", "#F59E0B", "#EC4899", "#0EA5E9"
_HUES = {"protein": PROTEIN_HUE, "carbs": CARBS_HUE, "fat": FAT_HUE}


BMI_HUES = {"under": "#0EA5E9", "normal": "#10B981", "over": "#F59E0B", "obese": "#EF4444"}
WAIST_HUES = {"low": "#0EA5E9", "healthy": "#10B981", "raised": "#F59E0B", "high": "#EF4444"}


def _num(value: float) -> str:
    return f"{value:,.0f}" if abs(value) >= 10 or value == int(value) else f"{value:.1f}"


class _Screen:
    def __init__(self, page, data_mgr, store: Nutrition, p, t, mobile: bool, size, on_changed):
        self.page, self.data_mgr, self.store = page, data_mgr, store
        self.p, self.t, self.mobile, self.size, self.on_changed = p, t, mobile, size, on_changed

    # --- small parts ---

    def text(self, value: str, points: float = 12.5, color: str = "", bold: bool = False, **kw) -> ft.Text:
        weight = ft.FontWeight.BOLD if bold else None
        return ft.Text(value, size=self.size(points), color=color or self.p["text"], weight=weight, **kw)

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
        parts = [f"{_num(values.get('kcal', 0))} kcal", f"{self.t('food_p_short')} {_num(values.get('protein', 0))}"]
        if not self.store.data["protein_first"]:
            parts += [f"{self.t('food_c_short')} {_num(values.get('carbs', 0))}", f"{self.t('food_f_short')} {_num(values.get('fat', 0))}"]
        return " · ".join(parts)

    def portion_label(self, label: str) -> str:
        return self.t(label) if label.startswith("food_unit_") else label

    # --- dialogs ---

    def dialog(self, icon, title: str, controls: List[ft.Control], ok_label: str = "", on_ok=None, other: tuple = ()) -> None:
        actions: List[ft.Control] = [ft.TextButton(content=self.text(self.t("cal_cancel")), on_click=lambda e: self.page.pop_dialog())]
        actions += [ft.TextButton(content=self.text(label, color=self.p["primary"]), on_click=action) for label, action in other]
        if ok_label:
            actions.append(self.button(ok_label, on_ok, filled=True))
        self.page.show_dialog(
            ft.AlertDialog(
                modal=True,
                scrollable=True,  # as tall as its content; a scrolling Column would take the whole screen
                bgcolor=self.p["surface"],
                shape=ft.RoundedRectangleBorder(radius=14),
                title=heading(icon, self.text(title, 15, bold=True), 32),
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

    def pick_food(self, on_pick: Callable[[Dict[str, Any]], None]) -> None:
        """Search dialog over own foods, recipes and the basic list."""
        results = ft.Column([], spacing=2, scroll=ft.ScrollMode.AUTO)

        def row(food) -> ft.Control:
            pinned = food["key"] in self.store.data["pinned"]

            def pin(e, key=food["key"]):
                self.store.toggle_pin(key)
                fill()
                results.update()

            return ft.Container(
                ink=True, border_radius=8, padding=ft.Padding(8, 2, 0, 2),
                on_click=lambda e, f=food: on_pick(f),
                content=ft.Row(
                    [
                        ft.Column(
                            [self.text(food["name"], 13), self.muted(f"{self.macro_line(food)} / 100 g", 10.5)],
                            spacing=0, expand=True, tight=True,
                        ),
                        self.icon_button(
                            ft.Icons.PUSH_PIN if pinned else ft.Icons.PUSH_PIN_OUTLINED, pin,
                            self.t("food_pin"), self.p["primary"] if pinned else "", 16,
                        ),
                    ],
                    spacing=6,
                ),
            )

        def fill() -> None:
            found = self.store.search(search.value or "", self.data_mgr.language)
            results.controls = [row(f) for f in found] or [self.muted(self.t("food_nothing_found"))]

        def typed(e) -> None:
            fill()
            results.update()

        search = ft.TextField(hint_text=self.t("food_search"), prefix_icon=ft.Icons.SEARCH, color=self.p["text"], on_change=typed, autofocus=not self.mobile)
        fill()
        new_food = self.button(
            self.t("food_new_food"), lambda e: (self.page.pop_dialog(), self.edit_food()), filled=True, icon=ft.Icons.ADD)
        self.dialog(ft.Icons.SEARCH, self.t("food_add"), [new_food, search, ft.Container(results, height=300)])

    def portion(self, food: Dict[str, Any], meal: str, depth: int = 1) -> None:
        """How much of the picked food; ``depth`` = dialogs to close after logging."""
        grams = self.field(self.t("food_grams"), round(self.store.usual_grams(food), 1), number=True)
        meal_dd = self.meal_dropdown(meal)
        preview = self.text("", 14, bold=True)
        price = self.field(f"{self.t('food_price')} ({self.data_mgr.currency})", "", number=True)
        show_price = self.log_day() == date.today().isoformat() and not self.data_mgr.view_mode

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
        chips += [ft.OutlinedButton(content=self.text(f"{g} g", 11.5), on_click=use(g)) for g in (50, 100, 200)]

        def save(e) -> None:
            amount = self.read(grams, required=True)
            cost = self.read(price) if show_price else 0.0
            if amount is None or cost is None:
                return
            self.store.log_food(self.log_day(), meal_dd.value or meal, food, amount)
            self.add_expense(food["name"], cost)
            self.close(depth)

        refresh()
        controls = [grams, ft.Row(chips, wrap=True, spacing=6, run_spacing=6), meal_dd, preview]
        if show_price:
            controls += [price, self.muted(self.t("food_price_help"), 10.5)]
        self.dialog(ft.Icons.RESTAURANT, food["name"], controls, self.t("food_log"), save)

    def add_expense(self, name: str, cost: float) -> None:
        if cost > 0 and not self.data_mgr.view_mode:
            self.data_mgr.add_entry({
                "description": name or self.t("food_section"), "price": cost, "category": "Food",
                "type": "Everyday Expense", "necessity": "Essential", "date": date.today().isoformat(),
            })

    def add_food(self, meal: str = "") -> None:
        meal = meal or meal_for_hour(datetime.now().hour)
        self.pick_food(lambda food: self.portion(food, meal, depth=2))

    def quick_add(self, meal: str = "") -> None:
        meal = meal or meal_for_hour(datetime.now().hour)
        name = self.field(self.t("food_name_optional"))
        kcal = self.field("kcal", "", number=True, autofocus=True)
        protein = self.field(self.t("food_protein_g"), "", number=True)
        carbs = self.field(self.t("food_carbs_g"), "", number=True)
        fat = self.field(self.t("food_fat_g"), "", number=True)
        meal_dd = self.meal_dropdown(meal)
        price = self.field(f"{self.t('food_price')} ({self.data_mgr.currency})", "", number=True)
        show_price = self.log_day() == date.today().isoformat() and not self.data_mgr.view_mode
        full = not self.store.data["protein_first"]

        def save(e) -> None:
            values = [self.read(kcal, required=True), self.read(protein)]
            values += [self.read(carbs), self.read(fat)] if full else [0.0, 0.0]
            cost = self.read(price) if show_price else 0.0
            if None in values or cost is None:
                return
            label = (name.value or "").strip() or self.t("food_quick_add")
            self.store.quick_add(self.store.day, meal_dd.value or meal, label, *values)
            self.add_expense(label, cost)
            self.close()

        controls = [name, kcal, protein] + ([carbs, fat] if full else []) + [meal_dd]
        if show_price:
            controls += [price, self.muted(self.t("food_price_help"), 10.5)]
        self.dialog(ft.Icons.BOLT, self.t("food_quick_add"), controls, self.t("food_log"), save)

    def edit_entry(self, entry: Dict[str, Any]) -> None:
        grams = self.field(self.t("food_grams"), entry["grams"], number=True, autofocus=True)

        def save(e) -> None:
            amount = self.read(grams, required=True)
            if amount is None:
                return
            self.store.change_grams(self.store.day, entry["id"], amount)
            self.close()

        self.dialog(ft.Icons.EDIT_OUTLINED, entry["name"], [grams], self.t("food_save"), save)

    # --- foods and recipes ---

    def edit_food(self, food: Optional[Dict[str, Any]] = None) -> None:
        food = food or {}
        name = self.field(self.t("food_name"), food.get("name", ""), autofocus=not food)
        macros = {
            "kcal": self.field("kcal / 100 g", food.get("kcal", 0), number=True),
            "protein": self.field(f"{self.t('food_protein_g')} / 100 g", food.get("protein", 0), number=True),
            "carbs": self.field(f"{self.t('food_carbs_g')} / 100 g", food.get("carbs", 0), number=True),
            "fat": self.field(f"{self.t('food_fat_g')} / 100 g", food.get("fat", 0), number=True),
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
                    [self.text(f"{part['name']} · {_num(part['grams'])} g", 12.5, expand=True),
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

    def add_to_list(self, recipe: Dict[str, Any], parts: List[Dict[str, Any]], costs: List[Optional[float]]) -> None:
        """One to-do task named after the recipe, with the ingredients to buy as its child tasks."""
        recipe_id = str(recipe["id"])
        subtasks = [
            {"title": f"{part['name']} ({_num(part['grams'])} g)", "name": part["name"], "grams": part["grams"], "price": cost}
            for part, cost in zip(parts, costs)
        ]
        task = self.data_mgr.add_todo({
            "title": recipe["name"], "folder": self.t("food_groceries"), "category": "Food",
            "amount": round(sum(c for c in costs if c is not None), 2), "subtasks": subtasks,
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
        """Twice as much of everything not bought yet, and the total to match."""
        subtasks, extra = [], 0.0
        for sub in task["subtasks"]:
            if not sub["done"] and sub.get("grams"):
                price = sub.get("price")
                extra += float(price or 0)
                sub = {**sub, "grams": sub["grams"] * 2, "title": f"{sub['name']} ({_num(sub['grams'] * 2)} g)"}
                if price is not None:
                    sub["price"] = round(price * 2, 2)
            subtasks.append(sub)
        amount = round(float(task.get("amount", 0) or 0) + extra, 2)
        self.data_mgr.update_todo(task["id"], {**task, "subtasks": subtasks, "amount": amount})

    def pick_ingredients(self, recipe: Dict[str, Any]) -> None:
        """Which ingredients need buying: tick them, or take them all at once."""
        parts = recipe["ingredients"]
        costs = self.store.ingredient_costs(recipe, self.data_mgr.language)
        picked: set = set()
        rows = ft.Column([], spacing=4, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        total = self.text("", 14, bold=True)
        note = self.muted("", 10.5)

        def row(index: int) -> ft.Control:
            part, cost, on = parts[index], costs[index], index in picked

            def toggle(e):
                picked.symmetric_difference_update({index})
                fill()
                self.page.update()

            return self.tick_row(
                f"{part['name']} ({_num(part['grams'])} g)",
                self.money(cost) if cost is not None else self.t("food_no_price"), on, toggle)

        def fill() -> None:
            rows.controls = [row(i) for i in range(len(parts))]
            total.value = self.t("food_shop_total", cost=self.money(sum(costs[i] or 0 for i in picked)))
            unpriced = sum(costs[i] is None for i in picked)
            note.value = self.t("food_shop_unpriced", n=unpriced) if unpriced else ""
            note.visible = bool(unpriced)

        def choose_all(e) -> None:
            picked.update(range(len(parts))) if len(picked) < len(parts) else picked.clear()
            fill()
            self.page.update()

        def add(e) -> None:
            if not picked:
                note.value, note.visible = self.t("food_shop_pick_one"), True
                self.page.update()
                return
            self.page.pop_dialog()
            order = sorted(picked)
            self.add_to_list(recipe, [parts[i] for i in order], [costs[i] for i in order])
            folder = self.t("food_groceries")
            self.page.show_dialog(ft.SnackBar(content=ft.Text(self.t("food_sent_to_todo", folder=folder))))
            self.on_changed()

        fill()
        self.dialog(
            ft.Icons.ADD_SHOPPING_CART, self.t("food_shop_pick_title"),
            [
                self.muted(self.t("food_shop_pick_text", name=recipe["name"])),
                ft.Row([self.button(self.t("food_shop_all"), choose_all, icon=ft.Icons.DONE_ALL_ROUNDED)]),
                rows, total, note,
            ],
            self.t("food_shop_add"), add,
        )

    def settings(self) -> None:
        targets = self.store.data["targets"]
        fields = {
            "kcal": self.field(self.t("food_target_kcal"), targets["kcal"], number=True),
            "protein": self.field(self.t("food_target_protein"), targets["protein"], number=True),
            "carbs": self.field(self.t("food_target_carbs"), targets["carbs"], number=True),
            "fat": self.field(self.t("food_target_fat"), targets["fat"], number=True),
            "water": self.field(self.t("food_target_water"), targets["water"], number=True),
        }
        simple = ft.Checkbox(label=self.t("food_protein_first"), value=self.store.data["protein_first"])

        def save(e) -> None:
            values = {k: self.read(f) for k, f in fields.items()}
            if None in values.values():
                return
            self.store.set_settings(values, bool(simple.value))
            self.close()

        self.dialog(ft.Icons.TRACK_CHANGES, self.t("food_targets"), [*fields.values(), simple], self.t("food_save"), save)

    # --- view: today ---

    def stepper(self, title: str, note: str, back, forward, *extra: ft.Control) -> ft.Container:
        """Framed "‹ title ›" switcher; ``forward`` is None when there is nothing later."""
        def arrow(icon, handler) -> ft.IconButton:
            return ft.IconButton(
                icon=icon, icon_size=self.size(24), on_click=handler, disabled=handler is None,
                icon_color=self.p["primary"] if handler else with_alpha(self.p["muted"], 0.4),
                bgcolor=with_alpha(self.p["primary"], 0.14) if handler else None,
            )

        middle = [self.text(title, 16, self.p["primary"], True, text_align=ft.TextAlign.CENTER)]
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
            border_radius=12, padding=ft.Padding(8, 6, 8, 6),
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

    def bar(self, label: str, value: float, target: float, hue: str, unit: str = "g") -> ft.Control:
        amount = f"{_num(value)} / {_num(target)} {unit}" if target else f"{_num(value)} {unit}"
        return ft.Column(
            [
                ft.Row([self.muted(label, expand=True), self.text(amount, 11.5)]),
                ft.ProgressBar(value=min(1.0, value / target) if target else 0, color=hue, bgcolor=with_alpha(hue, 0.18), bar_height=7, border_radius=4),
            ],
            spacing=3, tight=True,
        )

    def summary(self) -> ft.Control:
        targets = self.store.data["targets"]
        eaten = self.store.totals(self.store.day)
        target = targets["kcal"]
        controls: List[ft.Control] = []
        if target:
            left = target - eaten["kcal"]
            controls += [
                ft.Row(
                    [
                        self.text(_num(abs(left)), 30, self.p["danger"] if left < 0 else "", True),
                        self.muted(self.t("food_kcal_left" if left >= 0 else "food_kcal_over"), 12.5),
                    ],
                    spacing=8, vertical_alignment=ft.CrossAxisAlignment.END,
                ),
                self.bar(self.t("food_eaten"), eaten["kcal"], target, self.p["danger"] if left < 0 else self.p["primary"], "kcal"),
            ]
        else:
            controls += [
                self.text(f"{_num(eaten['kcal'])} kcal", 28, bold=True),
                self.muted(self.t("food_no_target")),
                self.button(self.t("food_set_target"), lambda e: self.settings(), filled=True, icon=ft.Icons.TRACK_CHANGES),
            ]
        shown = ("protein",) if self.store.data["protein_first"] else ("protein", "carbs", "fat")
        controls += [self.bar(self.t(f"food_{k}"), eaten[k], targets[k], _HUES[k]) for k in shown]
        bank = self.store.week_bank(self.store.day)
        if bank is not None:
            controls.append(self.muted(self.t("food_bank_saved" if bank >= 0 else "food_bank_spent", kcal=_num(abs(bank)))))
        return self.card(controls)

    def water_card(self) -> ft.Control:
        ml, goal = self.store.water(self.store.day), self.store.data["targets"]["water"]

        def add(amount: int):
            def handler(e):
                self.store.add_water(self.store.day, amount)
                self.on_changed()
            return handler

        return self.card([
            self.bar(self.t("food_water"), ml, goal, WATER_HUE, "ml"),
            ft.Row(
                [self.button("+250 ml", add(250)), self.button("+500 ml", add(500)),
                 *([self.icon_button(ft.Icons.UNDO, add(-250), "-250 ml")] if ml else [])],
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

            weight = f" · {_num(item['grams'])} g" if item.get("grams") else ""  # a quick entry has none
            return self.tick_row(
                item["name"] + weight, f"{_num(round(float(item.get('kcal', 0) or 0)))} kcal", item["id"] in picked, toggle)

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
                        size=self.size(20), color=self.p["primary"] if on else self.p["muted"],
                    ),
                    self.text(label, 12.5, expand=True),
                    self.muted(trailing, 11),
                ],
                spacing=8,
            ),
        )

    def actions(self) -> ft.Control:

        buttons = [
            self.button(self.t("food_add"), lambda e: self.add_food(), filled=True, icon=ft.Icons.ADD),
            self.button(self.t("food_quick_add"), lambda e: self.quick_add(), icon=ft.Icons.BOLT),
            self.button(self.t("food_copy_yesterday"), lambda e: self.confirm_copy(), icon=ft.Icons.CONTENT_COPY),
        ]
        return ft.Row(buttons, wrap=True, spacing=8, run_spacing=8)

    def quick_log(self) -> Optional[ft.Control]:
        """One-tap chips: pinned foods, saved meals, and what is usually eaten at this time of day."""
        lang, now_meal = self.data_mgr.language, meal_for_hour(datetime.now().hour)

        def log(food):
            def handler(e):
                self.store.log_food(self.store.day, now_meal, food, self.store.usual_grams(food))
                self.on_changed()
            return handler

        def log_saved(meal_id: int):
            def handler(e):
                self.store.log_meal(self.store.day, meal_id)
                self.on_changed()
            return handler

        def chip(label: str, action) -> ft.Control:
            return ft.Container(
                content=self.text(label, 12), ink=True, on_click=action, border_radius=16, padding=ft.Padding(12, 7, 12, 7),
                bgcolor=with_alpha(self.p["primary"], 0.14), border=ft.Border.all(1, with_alpha(self.p["primary"], 0.5)),
            )

        def food_chip(food) -> ft.Control:
            return chip(f"+ {food['name']} · {_num(self.store.usual_grams(food))} g", log(food))

        groups = [
            (self.t("food_pinned"), [food_chip(f) for f in self.store.pinned_foods(lang)]),
            (self.t("food_my_meals"), [chip(f"+ {m['name']}", log_saved(m["id"])) for m in self.store.data["meals"]]),
            (self.t("food_recent", meal=self.t(f"food_meal_{now_meal}")),
             [food_chip(f) for f in self.store.recent_foods(now_meal, lang)]),
        ]
        controls: List[ft.Control] = []
        for title, chips in groups:
            if chips:
                controls += [self.muted(title), ft.Row(chips, wrap=True, spacing=8, run_spacing=8)]
        return self.card(controls) if controls else None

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
        dinner_at, weigh_at = clock("dinner"), clock("weigh")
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
            )
            self.close()

        self.dialog(
            ft.Icons.NOTIFICATIONS_NONE_ROUNDED, self.t("food_reminders"),
            [dinner_on, dinner_at.control, ft.Divider(height=8), weigh_on, weigh_day, weigh_at.control,
             self.muted(self.t("food_rem_note_phone" if self.mobile else "food_rem_note_pc"), 10.5)],
            self.t("food_save"), save,
        )

    def meal_card(self, meal: str) -> ft.Control:
        items = [e for e in self.store.entries(self.store.day) if e["meal"] == meal]
        total = self.store.totals(self.store.day, meal)


        def delete(entry_id: int):
            def handler(e):
                self.store.delete_entry(self.store.day, entry_id)
                self.on_changed()
            return handler

        keep = [self.icon_button(ft.Icons.BOOKMARK_ADD_OUTLINED, lambda e: self.save_meal(meal), self.t("food_save_meal"), points=16)] if items else []
        header = ft.Row(
            [
                self.text(self.t(f"food_meal_{meal}"), 13.5, bold=True),
                self.muted(f"{_num(total['kcal'])} kcal" if items else "", expand=True),
                *keep,
                self.icon_button(ft.Icons.CONTENT_COPY, lambda e: self.confirm_copy(meal), self.t("food_copy_meal"), points=15),
                self.icon_button(ft.Icons.ADD, lambda e: self.add_food(meal), self.t("food_add"), self.p["primary"]),
            ],
            spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        rows: List[ft.Control] = []
        for entry in items:
            name = f"{entry['name']} · {_num(entry['grams'])} g" if entry["grams"] else entry["name"]
            rows.append(ft.Row(
                [
                    ft.Container(
                        content=ft.Column([self.text(name, 12.5), self.muted(self.macro_line(entry), 10.5)], spacing=0, tight=True),
                        expand=True, ink=entry["grams"] > 0, border_radius=6,
                        on_click=(lambda e, en=entry: self.edit_entry(en)) if entry["grams"] else None,
                    ),
                    self.icon_button(ft.Icons.DELETE_OUTLINE_ROUNDED, delete(entry["id"]), color=self.p["danger"], points=16),
                ],
                spacing=4,
            ))
        return self.card([header, *rows])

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

            controls.append(ft.Row(
                [
                    ft.Column(
                        [self.text(f"{item['name']} · {_num(item['grams'])} g", 12.5),
                         self.muted(f"{self.t('food_meal_' + item['meal'])} · {self.macro_line(item)}", 10.5)],
                        spacing=0, tight=True, expand=True,
                    ),
                    *([self.button(self.t("food_eaten"), eat, filled=True, icon=ft.Icons.CHECK)] if arrived else []),
                    self.icon_button(ft.Icons.CLOSE, skip, self.t("food_skip"), points=16),
                ],
                spacing=6,
            ))
        if not arrived:
            controls.append(self.muted(self.t("food_prep_future"), 10.5))
        return self.card(controls)

    def today(self) -> ft.Control:
        planned = self.planned_card()
        if self.store.day > date.today().isoformat():  # nothing can be logged ahead, only looked at
            ahead = [self.day_bar(), *([planned] if planned else [])]
            if self.mobile:
                return self.scroller(ahead)
            return ft.Column([ft.Container(c, width=self.size(420)) for c in ahead], spacing=10, expand=True)
        quick = self.quick_log()
        top = [self.summary(), *([planned] if planned else []), self.actions(), *([quick] if quick else [])]
        meals = [self.meal_card(m) for m in MEALS]
        if self.mobile:
            return self.scroller([self.day_bar(), *top, *meals, self.water_card(), ft.Container(height=80)])
        columns = ft.Row(
            [
                ft.Container(self.scroller(top + [self.water_card()]), width=self.size(420)),
                ft.Container(self.scroller(meals), expand=True),
            ],
            spacing=12, expand=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        return ft.Column([ft.Container(self.day_bar(), width=self.size(420)), columns], spacing=6, expand=True)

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

        buttons = [
            self.icon_button(ft.Icons.ADD_CIRCLE_OUTLINE, log, self.t("food_log"), self.p["primary"]),
            self.icon_button(ft.Icons.PUSH_PIN if pinned else ft.Icons.PUSH_PIN_OUTLINED, pin, self.t("food_pin"), self.p["primary"] if pinned else ""),
            self.icon_button(ft.Icons.EDIT_OUTLINED, lambda e: self.edit_recipe({**recipe, "key": key}) if recipe else self.edit_food(food), self.t("food_edit")),
            self.icon_button(ft.Icons.DELETE_OUTLINE_ROUNDED, delete, self.t("food_delete"), self.p["danger"]),
        ]
        label = ft.Column([self.text(food["name"], 13, bold=True), self.muted(f"{self.macro_line(food)} / 100 g", 10.5)], spacing=0, tight=True)
        money = self.recipe_money(recipe, food) if recipe else self.food_money(food)
        if money:
            label.controls.append(self.text(money, 10.5, self.p["primary"]))
        shop = None
        if recipe and not self.data_mgr.view_mode:
            shop = self.button(self.t("food_shop"), lambda e: self.shop(recipe), icon=ft.Icons.ADD_SHOPPING_CART)
            shop.tooltip = self.t("food_to_todo")
        prep = None
        if recipe and not self.data_mgr.view_mode:
            prep = self.button(self.t("food_prep"), lambda e: self.prep_dialog(recipe, food), icon=ft.Icons.EVENT_REPEAT)
        wide = [b for b in (prep, shop) if b]
        # on a phone the buttons get their own line, so a long name stays readable
        if self.mobile:
            icons = ft.Row(buttons, spacing=0, tight=True)
            actions = ft.Row(
                [*wide, icons], wrap=True, spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.END,
            )
            content: ft.Control = ft.Column([label, actions], spacing=4, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        else:
            label.expand = True
            content = ft.Row([label, *wide, *buttons], spacing=2)
        return self.card([content])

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
        controls: List[ft.Control] = [self.text(self.t("food_prep_card"), 14, bold=True)]
        for batch in batches:
            def delete(e, ident=batch["batch"], name=batch["name"], left=batch["left"]):
                def confirm(ev):
                    self.store.delete_batch(ident)
                    self.close()

                self.dialog(ft.Icons.DELETE_OUTLINE_ROUNDED, name, [self.text(self.t("food_prep_delete", n=left))],
                            self.t("food_delete"), confirm)

            controls.append(self.card([ft.Row(
                [
                    ft.Column(
                        [self.text(batch["name"], 13, bold=True),
                         self.muted(self.t("food_prep_left", n=batch["left"], grams=_num(batch["grams"]),
                                           date=self.short_day(batch["last"])), 10.5)],
                        spacing=0, tight=True, expand=True,
                    ),
                    self.icon_button(ft.Icons.DELETE_OUTLINE_ROUNDED, delete, self.t("food_delete"), self.p["danger"]),
                ],
                spacing=4,
            )]))
        return controls

    def library(self) -> ft.Control:
        recipes = {f"r:{r['id']}": r for r in self.store.data["recipes"]}
        controls: List[ft.Control] = [
            ft.Row(
                [self.button(self.t("food_new_food"), lambda e: self.edit_food(), filled=True, icon=ft.Icons.ADD),
                 self.button(self.t("food_new_recipe"), lambda e: self.edit_recipe(), icon=ft.Icons.MENU_BOOK_OUTLINED)],
                wrap=True, spacing=8, run_spacing=8,
            ),
            *self.batch_list(),
            self.text(self.t("food_my_recipes"), 14, bold=True),
        ]
        controls += [self.food_row(f, recipes[f["key"]]) for f in self.store.recipe_foods()] or [self.muted(self.t("food_no_recipes"))]
        controls.append(self.text(self.t("food_my_foods"), 14, bold=True))
        controls += [self.food_row(f) for f in self.store.own_foods()] or [self.muted(self.t("food_no_foods"))]
        controls += self.meal_list()
        controls += self.price_list()
        controls.append(ft.Container(height=80))
        return self.scroller(controls)

    def money(self, value: float) -> str:
        return f"{value:,.2f} {self.data_mgr.currency}"

    def food_money(self, food: Dict[str, Any]) -> str:
        cost = self.store.price_per100(food["key"])
        if cost is None:
            return ""
        return f"{self.money(cost)} / 100 g"

    def recipe_money(self, recipe: Dict[str, Any], food: Dict[str, Any]) -> str:
        cost, missing = self.store.recipe_cost(recipe, self.data_mgr.language)
        if missing == len(recipe["ingredients"]):
            return ""
        if missing:
            return self.t("food_cost_partial", cost=self.money(cost), n=missing)
        return self.t("food_cost_dish", cost=self.money(cost))

    def meal_list(self) -> List[ft.Control]:
        controls: List[ft.Control] = [self.text(self.t("food_my_meals"), 14, bold=True)]
        if not self.store.data["meals"]:
            return controls + [self.muted(self.t("food_no_meals"))]
        for meal in self.store.data["meals"]:
            def delete(e, meal_id=meal["id"], name=meal["name"]):
                def confirm(ev):
                    self.store.delete_meal(meal_id)
                    self.close()

                self.dialog(ft.Icons.DELETE_OUTLINE_ROUNDED, name, [self.text(self.t("food_delete_confirm"))], self.t("food_delete"), confirm)

            kcal = sum(float(i.get("kcal", 0) or 0) for i in meal["items"])
            contents = ", ".join(i["name"] for i in meal["items"])
            controls.append(self.card([ft.Row(
                [
                    ft.Column([self.text(meal["name"], 13, bold=True), self.muted(f"{_num(kcal)} kcal · {contents}", 10.5)],
                              spacing=0, tight=True, expand=True),
                    self.icon_button(ft.Icons.DELETE_OUTLINE_ROUNDED, delete, self.t("food_delete"), self.p["danger"]),
                ],
                spacing=4,
            )]))
        return controls

    def edit_price(self, food: Dict[str, Any], depth: int = 1) -> None:
        known = self.store.data["prices"].get(food["key"], {})
        price = self.field(f"{self.t('food_pack_price')} ({self.data_mgr.currency})", known.get("price", 0), number=True, autofocus=True)
        grams = self.field(self.t("food_pack_grams"), known.get("grams", 0), number=True)

        def save(e) -> None:
            cost, weight = self.read(price), self.read(grams, required=bool((price.value or "").strip()))
            if cost is None or weight is None:
                return
            self.store.set_price(food["key"], cost, weight)
            self.close(depth)

        self.dialog(ft.Icons.SELL_OUTLINED, food["name"], [price, grams, self.muted(self.t("food_price_clear"), 10.5)],
                    self.t("food_save"), save)

    def price_list(self) -> List[ft.Control]:
        """Priced foods by name."""
        by_key = {f["key"]: f for f in self.store.all_foods(self.data_mgr.language)}
        priced = sorted((by_key[k] for k in self.store.data["prices"] if k in by_key),
                        key=lambda f: f["name"].lower())
        controls: List[ft.Control] = [
            self.text(self.t("food_prices"), 14, bold=True),
            self.muted(self.t("food_prices_help")),
            ft.Row([self.button(self.t("food_add_price"), lambda e: self.pick_food(lambda f: self.edit_price(f, depth=2)),
                                icon=ft.Icons.SELL_OUTLINED)]),
        ]
        rows = [
            ft.Container(
                ink=True, border_radius=6, on_click=lambda e, f=food: self.edit_price(f),
                content=ft.Column([self.text(food["name"], 12.5), self.muted(self.food_money(food), 10.5)], spacing=0, tight=True),
            )
            for food in priced
        ]
        if rows:
            controls.append(self.card(rows))
        return controls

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
                    ft.ProgressBar(value=share, color=hue, bgcolor=with_alpha(hue, 0.18), bar_height=7, border_radius=4),
                ],
                spacing=3, tight=True,
            ))
        return self.card(controls)

    def overview(self, stats: Dict[str, Any]) -> List[ft.Control]:
        t, targets, days = self.t, self.store.data["targets"], self.store.period
        average, logged = stats["average"], stats["logged"]
        of = lambda n: t("food_st_of", n=n, m=logged)
        tiles = [
            self.tile(t("food_st_kcal"), f"{_num(round(average['kcal']))} kcal",
                      t("food_target_line", kcal=_num(targets["kcal"])) if targets["kcal"] else ""),
            self.tile(t("food_st_protein"), f"{_num(round(average['protein']))} g",
                      t("food_st_protein_hit", n=stats["protein_hits"], m=logged) if stats["protein_hits"] is not None else ""),
        ]
        if stats["on_target"] is not None:
            tiles.append(self.tile(t("food_st_on_target"), of(stats["on_target"]), t("food_st_within")))
        tiles.append(self.tile(t("food_st_streak"), str(stats["streak"]), t("food_st_streak_note", n=logged, m=days)))
        if stats["water"] is not None:
            tiles.append(self.tile(t("food_water"), f"{_num(round(stats['water']))} ml",
                                   t("food_st_water_hit", n=stats["water_hits"]) if stats["water_hits"] is not None else ""))
        if stats["weekend"] is not None and stats["weekdays"] is not None:
            tiles.append(self.tile(t("food_st_weekend"), f"{_num(round(stats['weekend']))} kcal",
                                   t("food_st_weekdays", kcal=_num(round(stats["weekdays"])))))
        spent = self.data_mgr.category_spent("Food", date.today() - timedelta(days=days - 1), date.today())
        if spent:
            cur = self.data_mgr.currency
            tiles.append(self.tile(t("food_st_spend"), f"{spent:,.2f} {cur}", t("food_st_per_day", amount=f"{spent / days:,.2f} {cur}")))
        rows = []
        for i in range(0, len(tiles), 2):
            pair = tiles[i:i + 2]
            if len(pair) == 1:
                pair.append(ft.Container(expand=True))
            rows.append(ft.Row(pair, spacing=8, intrinsic_height=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH))
        return rows

    def breakdowns(self, stats: Dict[str, Any]) -> List[ft.Control]:
        cards: List[ft.Control] = []
        if stats["split"] and not self.store.data["protein_first"]:
            cards.append(self.shares_card("food_st_split", [(self.t(f"food_{k}"), v, _HUES[k]) for k, v in stats["split"].items()]))
        if stats["meals"]:
            cards.append(self.shares_card("food_st_meals", [(self.t(f"food_meal_{k}"), stats["meals"][k], self.p["primary"]) for k in MEALS]))
        if stats["top"]:
            rows = [
                ft.Row([self.text(name, 12.5, expand=True), self.muted(f"{count}× · {_num(round(kcal))} kcal")], spacing=8)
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
            bars.append((f"{name} {day.day}", kcal, self.p["danger"] if target and kcal > target else self.p["primary"]))
        return self.card([
            self.text(self.t("food_calories_week"), 14, bold=True),
            self.stepper(title, span if title != span else "", go(-1), go(1) if offset < 0 else None),
            build_vertical_bar_chart(
                bars, self.p, scale=self.data_mgr.ui_scale, cur="",
                ref_line=(target, self.t("food_target_line", kcal=_num(target)), CARBS_HUE) if target else None,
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
                    band = ft.Paint(color=with_alpha(BMI_HUES["normal"], 0.16), style=ft.PaintingStyle.FILL)
                    shapes.append(cv.Rect(x=left, y=y(top_edge), width=cw, height=y(bottom_edge) - y(top_edge), paint=band))
            grid = ft.Paint(color=with_alpha(p["muted"], 0.25), stroke_width=1, style=ft.PaintingStyle.STROKE)
            for step in range(4):
                value = low + (high - low) * step / 3
                shapes.append(cv.Line(left, y(value), left + cw, y(value), paint=grid))
                shapes.append(cv.Text(x=left - 6, y=y(value), value=f"{value:.1f}", alignment=ft.Alignment.CENTER_RIGHT, style=style))
            if goal:
                mark = ft.Paint(color=BMI_HUES["normal"], stroke_width=1.6, style=ft.PaintingStyle.STROKE, stroke_dash_pattern=[6, 4])
                shapes.append(cv.Line(left, y(goal), left + cw, y(goal), paint=mark))
                shapes.append(cv.Text(x=left + cw, y=y(goal) - 8, value=self.t("food_goal_line", kg=f"{goal:g}"),
                                      alignment=ft.Alignment.CENTER_RIGHT, style=ft.TextStyle(size=round(size(9.5), 1), color=BMI_HUES["normal"])))
            line = ft.Paint(color=p["primary"], stroke_width=2.4, style=ft.PaintingStyle.STROKE)
            for (day_a, _v, avg_a), (day_b, _v2, avg_b) in zip(series, series[1:]):
                shapes.append(cv.Line(x(day_a), y(avg_a), x(day_b), y(avg_b), paint=line))
            dot = ft.Paint(color=with_alpha(p["muted"], 0.9), style=ft.PaintingStyle.FILL)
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
                fill = ft.Paint(color=BMI_HUES[name], style=ft.PaintingStyle.FILL)
                shapes.append(cv.Rect(x=x(start) + 1, y=14, width=max(0.0, x(end) - x(start) - 2), height=12, border_radius=3, paint=fill))
            ink = ft.Paint(color=p["text"], style=ft.PaintingStyle.FILL)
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
                ft.Row([number, self.text(t(f"food_bmi_{category}"), 14, BMI_HUES[category], True)],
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
            controls.append(measure(t("food_waist_ratio"), f"{ratio:.2f}", t(f"food_waist_{kind}"), WAIST_HUES[kind]))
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
        return self.two_columns([*overview, *breakdowns], [calories])

    def two_columns(self, left: List[ft.Control], right: List[ft.Control]) -> ft.Control:
        """PC layout: the period buttons stay above both columns, so the boxes under them start level."""
        columns = ft.Row(
            [ft.Container(self.scroller(left), expand=True), ft.Container(self.scroller(right), expand=True)],
            spacing=12, expand=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        return ft.Column([self.period_picker(), columns], spacing=10, expand=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def body(self) -> ft.Control:
        weights, plan, bmi_box = self.weight_card(), self.plan_card(), self.bmi_card()
        if self.mobile:
            return self.scroller([self.period_picker(), weights, plan, bmi_box, ft.Container(height=80)])
        return self.two_columns([weights, plan], [bmi_box])

    def weight_progress(self) -> List[ft.Control]:
        """Change over the period and, with a goal, when the recent pace would reach it."""
        change = self.store.weight_change(max(30, self.store.period))
        if not change:
            return []
        lang, kg = self.data_mgr.language, self.store.latest_weight()
        since = format_short_date(lang, date.fromisoformat(change["since"]))
        text = f"{change['change']:+.1f} kg {self.t('food_st_since', date=since)}"
        pace = change["pace"]
        if pace is not None:
            text += f" · {self.t('food_st_per_' + change['unit'], kg=format(pace, '+.2f'))}"
        out: List[ft.Control] = [self.text(text, 12.5, bold=True)]
        goal = self.store.data["goal"]["weight"]
        if pace is None:
            return out
        per_day = pace / (7 if change["unit"] == "week" else 30.4)
        if goal and abs(goal - kg) >= 0.5 and (goal - kg) * per_day > 0:
            days = (goal - kg) / per_day
            if days < 365 * 3:
                when = format_short_date(lang, date.today() + timedelta(days=days), include_year=True)
                out.append(self.muted(self.t("food_goal_eta", kg=f"{goal:g}", date=when)))
        if per_day * 7 < -0.01 * kg:
            out.append(self.text(self.t("food_too_fast"), 11.5, BMI_HUES["over"]))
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
        picked = {"activity": self.store.data["body"]["activity"]}
        rows = ft.Column([], spacing=6, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        def fill() -> None:
            def pick(key):
                def handler(e):
                    picked["activity"] = key
                    fill()
                    self.page.update()
                return handler

            rows.controls = [
                self.choice(self.t(f"food_act_{k}"), self.t(f"food_act_{k}_note"), picked["activity"] == k, pick(k))
                for k in ACTIVITY
            ]

        def save(e) -> None:
            kg = self.read(weight, required=True)
            if kg is None:
                return
            cm = self.store.data["height_cm"]
            lowest = healthy_weights(cm)[0] if cm else 30.0
            if not lowest - 0.05 <= kg <= 300:
                weight.error = self.t("food_goal_low", kg=f"{lowest:.1f}")
                self.page.update()
                return
            if not picked["activity"]:
                weight.error = self.t("food_pick_activity")
                self.page.update()
                return
            self.store.set_body(activity=picked["activity"])
            self.store.set_goal(weight=round(kg, 1))
            self.close()

        fill()
        self.dialog(ft.Icons.FLAG_OUTLINED, self.t("food_goal"), [weight, self.muted(self.t("food_activity")), rows],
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
                ("sex", body["sex"]), ("goal", goal["weight"] and body["activity"]),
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
        # The saved pace, or the quickest one still allowed below it.
        usable = [o for o in plan["options"] if not o["blocked"]]
        wanted = PACES.index(goal["pace"]) if goal["pace"] in PACES else 0
        chosen = next((o for o in reversed(usable) if PACES.index(o["pace"]) <= wanted), usable[0])

        def pick(pace: str):
            def handler(e):
                store.set_goal(pace=pace)
                self.on_changed()
            return handler

        controls = [
            header,
            self.muted(t("food_plan_goal", kg=f"{goal['weight']:g}", activity=t(f"food_act_{body['activity']}"))),
            self.text(t("food_plan_keep", kcal=_num(plan["maintain"])), 12.5),
        ]
        if direction == "keep":
            controls.append(self.muted(t("food_plan_reached")))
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
                    "" if option["blocked"] else f"{_num(option['kcal'])} kcal", disabled=bool(option["blocked"])))
        controls += [
            self.muted(t("food_plan_macros", protein=chosen["protein"], carbs=chosen["carbs"], fat=chosen["fat"])),
            self.button(t("food_plan_use"), lambda e: self.use_plan(chosen), filled=True, icon=ft.Icons.CHECK),
            self.muted(t("food_plan_note"), 10.5),
        ]
        return self.card(controls)


def build_food_view(
    page: ft.Page, data_mgr, store: Nutrition, view: str, *, p: Dict[str, str], t: Callable[..., str],
    on_changed: Callable[[], None], mobile: bool, size: Callable[[float], float] = lambda x: x,
) -> ft.Control:
    screen = _Screen(page, data_mgr, store, p, t, mobile, size, on_changed)
    return {"today": screen.today, "library": screen.library, "progress": screen.progress, "body": screen.body}[view]()


def open_add_food(page, data_mgr, store: Nutrition, *, p, t, on_changed, new_food: bool = False) -> None:
    """For the phone's + button."""
    screen = _Screen(page, data_mgr, store, p, t, True, lambda x: x, on_changed)
    screen.edit_food() if new_food else screen.add_food()


def build_food_toggle(
    store: Nutrition, t: Callable[..., str], on_toggle: Callable[[], None], size: Callable[[float], float] = lambda x: x,
) -> ft.Control:
    """The settings switch that shows or hides the whole section."""
    def changed(e) -> None:
        store.set_enabled(bool(e.control.value))
        on_toggle()

    return ft.Column(
        [
            ft.Row([ft.Text(t("food_enable"), size=size(13), weight=ft.FontWeight.BOLD, expand=True),
                    ft.Switch(value=store.enabled, on_change=changed)]),
            ft.Text(t("food_enable_help"), size=size(11.5)),
        ],
        spacing=6, tight=True,
    )
