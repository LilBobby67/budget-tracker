import json
from datetime import date, datetime, timedelta

import flet as ft

import budget_data_manager
import budget_desktop_ui
import flet_app
import nutrition_data as nd
import nutrition_ui
from budget_data_manager import BudgetDataManager
from nutrition_data import Nutrition
from ui_kit import save_place
from nutrition_foods import BASIC_FOODS
from test_ui_wiring import desktop_section, desktop_tab_buttons, fake_page, walk
from ui_kit import keep_scroll

TODAY = date.today().isoformat()
YESTERDAY = (date.today() - timedelta(days=1)).isoformat()


def egg(food):
    return food.find("b:egg", "en")


def test_section_is_off_by_default_and_switching_off_keeps_the_log(tmp_path):
    food = Nutrition(str(tmp_path))
    assert not food.enabled
    food.set_enabled(True)
    food.log_food(TODAY, "breakfast", egg(food), 110)
    food.set_enabled(False)
    again = Nutrition(str(tmp_path))
    assert not again.enabled and again.totals(TODAY)["kcal"] == 157.3


def test_basic_foods_have_unique_ids_and_search_in_each_language(tmp_path):
    assert len({row[0] for row in BASIC_FOODS}) == len(BASIC_FOODS)
    food = Nutrition(str(tmp_path))
    assert food.search("muna", "et")[0]["key"] == "b:egg"
    assert food.search("яйцо", "ru")[0]["key"] == "b:egg"
    assert food.search("chicken", "et")  # the English name is found too


def test_last_amount_is_remembered_and_copy_yesterday(tmp_path):
    food = Nutrition(str(tmp_path))
    assert food.usual_grams(egg(food)) == 55  # one portion
    food.log_food(YESTERDAY, "breakfast", egg(food), 110)
    food.quick_add(YESTERDAY, "lunch", "Cafe", 700, 30)
    assert food.usual_grams(egg(food)) == 110
    assert food.copy_previous(TODAY, "lunch") == 1 and food.totals(TODAY)["kcal"] == 700
    assert food.copy_previous(TODAY) == 2 and food.totals(TODAY, "breakfast")["kcal"] == 157.3


def test_recipe_uses_the_cooked_weight_and_history_survives_deleting_it(tmp_path):
    food = Nutrition(str(tmp_path))
    rice = food.find("b:rice_dry", "en")
    food.save_recipe("Rice", [{"name": rice["name"], "grams": 100, **{k: rice[k] for k in nd.MACROS}}], 300)
    key = f"r:{food.data['recipes'][0]['id']}"
    dish = food.find(key, "en")
    assert dish["kcal"] == 120  # 360 kcal spread over 300 g of cooked rice
    food.log_food(TODAY, "dinner", dish, 200)
    food.delete_food(key)
    assert food.totals(TODAY)["kcal"] == 240 and not food.data["recipes"]


def test_week_bank_counts_only_logged_days(tmp_path):
    food = Nutrition(str(tmp_path))
    food.set_settings({"kcal": 2000}, False)
    assert food.week_bank(TODAY) is None
    food.quick_add(YESTERDAY, "lunch", "x", 1700)
    assert food.week_bank(TODAY) == 300


def test_weight_average_looks_back_seven_days(tmp_path):
    food = Nutrition(str(tmp_path))
    for days_ago, kg in ((10, 90), (2, 82), (0, 80)):
        food.set_weight((date.today() - timedelta(days=days_ago)).isoformat(), kg)
    assert [avg for _d, _kg, avg in food.weight_series()] == [90, 82, 81]


def test_unreadable_file_is_kept_aside(tmp_path):
    (tmp_path / nd.FILE).write_text("not json", encoding="utf-8")
    assert not Nutrition(str(tmp_path)).enabled
    assert list(tmp_path.glob(nd.FILE + ".damaged-*"))


def test_own_backup_carries_food_but_the_synced_one_does_not(tmp_path):
    mgr = BudgetDataManager(base_dir=str(tmp_path / "a"))
    mgr.save_config()
    food = Nutrition(mgr.base_dir)
    food.set_enabled(True)
    assert "food" not in json.loads(mgr.export_backup())  # the plain export has none
    full = mgr.export_backup(include_food=True)
    other = BudgetDataManager(base_dir=str(tmp_path / "b"))
    other.restore_backup(full)
    assert Nutrition(other.base_dir).enabled
    other.restore_backup(mgr.export_backup())  # a document without food leaves it alone
    assert Nutrition(other.base_dir).enabled


def test_desktop_food_tabs_build_with_data(tmp_path, monkeypatch):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    monkeypatch.setattr(budget_data_manager, "resolve_storage_dir", lambda is_mobile=False: str(tmp_path))
    BudgetDataManager(base_dir=str(tmp_path)).skip_onboarding()
    food = Nutrition(str(tmp_path))
    food.set_enabled(True)
    food.log_food(TODAY, "breakfast", egg(food), 55)
    food.toggle_pin("b:egg")
    food.set_weight(TODAY, 80)
    page = fake_page()
    budget_desktop_ui.main(page)
    desktop_section(page, "food")
    buttons = desktop_tab_buttons(page)
    assert sorted(buttons) == [7, 8, 9, 10]
    for index in sorted(buttons):
        buttons[index](None)
        assert list(walk([page.controls]))


def test_calorie_chart_returns_to_this_week_after_a_tab_switch(tmp_path, monkeypatch):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    monkeypatch.setattr(budget_data_manager, "resolve_storage_dir", lambda is_mobile=False: str(tmp_path))
    BudgetDataManager(base_dir=str(tmp_path)).skip_onboarding()
    Nutrition(str(tmp_path)).set_enabled(True)
    page = fake_page()
    budget_desktop_ui.main(page)
    desktop_section(page, "food")

    def titles():
        return [c.value for c in walk([page.controls]) if isinstance(c, ft.Text) and c.value in ("This week", "Last week")]

    desktop_tab_buttons(page)[9](None)
    back = next(c for c in walk([page.controls]) if isinstance(c, ft.IconButton) and c.icon == ft.Icons.CHEVRON_LEFT_ROUNDED
                and "go" in getattr(c.on_click, "__qualname__", "") and "calories" in c.on_click.__qualname__)
    back.on_click(None)
    assert titles() == ["Last week"]

    desktop_tab_buttons(page)[7](None)
    desktop_tab_buttons(page)[9](None)
    assert titles() == ["This week"]


def test_statistics_cover_finished_days(tmp_path):
    store = Nutrition(str(tmp_path))
    store.set_settings({"kcal": 2000, "protein": 100, "carbs": 0, "fat": 0, "water": 2000}, False)
    today = date(2026, 3, 11)
    for ago, kcal, protein in ((0, 300, 10), (1, 2000, 120), (2, 1000, 60), (40, 5000, 0)):
        store.quick_add((today - timedelta(days=ago)).isoformat(), "lunch", "Meal", kcal, protein)

    stats = store.stats(30, today)

    assert stats["logged"] == 2  # today is not over, 40 days ago is outside the period
    assert stats["average"]["kcal"] == 1500
    assert (stats["on_target"], stats["protein_hits"], stats["streak"]) == (1, 1, 3)
    assert stats["meals"]["lunch"] == 1.0
    assert stats["top"] == [("Meal", 2, 3000.0)]


def test_redraw_keeps_the_scrolling_column():
    def screen(label):
        rows = ft.Column([ft.Text(label)], scroll=ft.ScrollMode.AUTO)
        return ft.Column([ft.Text(label), ft.Row([ft.Container(rows)])]), rows

    shown, rows = screen("old")
    fresh, _ = screen("new")

    assert keep_scroll(shown, fresh)
    assert shown.controls[1].controls[0].content is rows
    assert rows.controls[0].value == "new" and shown.controls[0].value == "new"


def test_bmi_figures():
    assert round(nd.bmi(81, 180), 1) == 25.0
    assert [nd.bmi_category(v) for v in (18.4, 18.5, 24.9, 25, 30)] == ["under", "normal", "normal", "over", "obese"]
    assert [round(v, 1) for v in nd.healthy_weights(180)] == [59.9, 80.7]
    assert nd.bmi_category(24, nd.BMI_LIMITS_LOWER) == "over"


def test_body_fat_and_waist_estimates():
    # checked against the inch-based form of the same Navy equations
    assert round(nd.tape_body_fat("male", 180, 90, 38)) == 20
    assert round(nd.tape_body_fat("female", 165, 75, 32, 98)) == 29
    assert nd.tape_body_fat("female", 165, 75, 32) is None and nd.tape_body_fat("", 180, 90, 38) is None
    assert round(nd.bmi_body_fat(25, 30, "male"), 1) == 20.7
    assert round(nd.bmi_body_fat(25, 30, "female"), 1) == 31.5
    assert [nd.waist_category(r) for r in (0.39, 0.45, 0.5, 0.6)] == ["low", "healthy", "raised", "high"]


def test_weight_trend_follows_how_often_someone_weighs(tmp_path):
    today = date(2026, 6, 30)

    def store_with(name, every, count):
        (tmp_path / name).mkdir()
        store = Nutrition(str(tmp_path / name))
        for i in range(count):
            store.set_weight((today - timedelta(days=every * (count - 1 - i))).isoformat(), 90 - i)
        return store

    daily, weekly, rare = store_with("d", 1, 20), store_with("w", 7, 10), store_with("r", 35, 8)

    assert [s.weight_smoothing() for s in (daily, weekly, rare)] == ["days", "count", ""]
    assert daily.weight_series(30, today)[-1][2] == 74.0  # average of the last seven days
    assert weekly.weight_series(30, today)[-1][2] == 82.0  # average of the last three
    assert len(weekly.weight_series(7, today)) == 6  # a short period still shows a line
    assert len(rare.weight_series(30, today)) == 6
    change = rare.weight_change(30, today)
    assert change["unit"] == "month" and change["change"] == -5 and round(change["pace"], 2) == -0.87


def test_shopping_makes_one_task_with_the_ticked_ingredients_and_can_double(tmp_path, monkeypatch):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    manager = BudgetDataManager(base_dir=str(tmp_path))
    food = Nutrition(str(tmp_path))
    macros = {"kcal": 1, "protein": 0, "carbs": 0, "fat": 0}
    parts = [{"name": name, "grams": grams, "key": key, **macros}
             for name, grams, key in (("Rice", 600, "b:rice"), ("Egg", 200, "b:egg"), ("Salt", 5, ""))]
    food.save_recipe("Pot", parts, 0)
    food.set_price("b:rice", 2.0, 1000)
    food.set_price("b:egg", 3.0, 600)
    page = fake_page()
    screen = nutrition_ui._Screen(page, manager, food, {"primary": "#000000", "text": "#000000", "muted": "#000000",
                                  "surface": "#000000", "border": "#000000"}, lambda key, **kw: key, True, lambda x: x, lambda: None)
    button = lambda label: next(
        c for c in walk([page.dialogs[-1].content, *page.dialogs[-1].actions])
        if isinstance(c, (ft.FilledButton, ft.OutlinedButton))
        and any(getattr(x, "value", None) == label for x in walk([c.content])))

    screen.shop(food.data["recipes"][0])
    button("food_shop_add").on_click(None)  # nothing ticked: nothing added
    assert manager.todo_tasks == []
    button("food_shop_all").on_click(None)
    button("food_shop_add").on_click(None)
    task = manager.todo_tasks[0]
    assert (task["title"], task["amount"], task["category"]) == ("Pot", 2.2, "Food")
    assert [x["title"] for x in task["subtasks"]] == ["Rice (600 g)", "Egg (200 g)", "Salt (5 g)"]

    manager.toggle_subtask(task["id"], task["subtasks"][1]["id"])  # the eggs are bought already
    page.dialogs.clear()
    screen.shop(food.data["recipes"][0])  # already listed: a question, nothing added yet
    assert len(manager.todo_tasks) == 1
    button("food_shop_double").on_click(None)
    task = manager.todo_tasks[0]
    assert [x["title"] for x in task["subtasks"]] == ["Rice (1,200 g)", "Egg (200 g)", "Salt (10 g)"]
    assert task["amount"] == 3.4


def test_bmi_card_says_which_tape_measurement_is_missing(tmp_path):
    manager, food = BudgetDataManager(base_dir=str(tmp_path)), Nutrition(str(tmp_path))
    food.set_height(170)
    food.set_weight(TODAY, 75)
    colours = dict.fromkeys(("primary", "text", "muted", "surface", "border", "danger"), "#000000")
    screen = nutrition_ui._Screen(fake_page(), manager, food, colours,
                                  lambda key, **kw: f"{key} {kw.get('what', '')}", True, lambda x: x, lambda: None)

    def hint(**body):
        food.set_body(**{"sex": "female", "waist": 0, "neck": 0, "hip": 0, **body})
        texts = [c.value for c in walk([screen.bmi_card()]) if isinstance(c, ft.Text) and c.value]
        return next((x for x in texts if x.startswith("food_need_tape")), None)

    assert hint() is None  # nothing measured: no talk of the tape
    assert hint(waist=80) == "food_need_tape food_tape_neck , food_tape_hip "
    assert hint(waist=80, neck=33, hip=100) is None  # complete
    assert hint(sex="male", waist=80, neck=38) is None  # hips are not needed


def test_calorie_plan_has_three_paces_and_stays_above_the_floor():
    today = date(2026, 1, 1)
    plan = nd.calorie_plan("male", 90, 180, 30, "sedentary", 80, today)
    gentle, steady, fast, extreme = plan["options"]
    assert extreme["blocked"] == "rate" and extreme["date"] is None  # 1 kg is over 1% of 90 kg
    assert not gentle["blocked"] and not steady["blocked"]
    assert fast["blocked"] == "floor"  # 0.75 kg a week would mean under 1500 kcal
    assert plan["maintain"] == 2140  # (900 + 1125 - 150 + 5) x 1.2, less the 5% margin
    assert gentle["kcal"] > steady["kcal"] >= fast["kcal"] >= 1500
    assert gentle["date"] > steady["date"] and fast["date"] is None

    small = nd.calorie_plan("female", 55, 155, 60, "sedentary", 50, today)
    # Every pace would go under 1200 kcal: only the lowest safe amount is left to choose.
    safe, *rest = small["options"]
    assert safe["kcal"] == 1200 and safe["floored"] and not safe["blocked"]
    assert all(o["blocked"] for o in rest)

    heavy = nd.calorie_plan("male", 130, 190, 30, "light", 100, today)["options"][-1]
    assert heavy["pace"] == "extreme" and not heavy["blocked"] and round(heavy["rate"], 2) == 1.0


def test_calorie_plan_refuses_unsafe_or_incomplete_requests():
    assert nd.calorie_plan("male", 70, 180, 30, "light", 55)["status"] == "goal_low"
    assert nd.calorie_plan("male", 55, 180, 30, "light", 50)["status"] == "goal_low"
    assert nd.calorie_plan("male", 70, 180, 17, "light", 68)["status"] == "young"
    assert nd.calorie_plan("", 70, 180, 30, "light", 68)["status"] == "missing"
    gain = nd.calorie_plan("male", 55, 180, 30, "light", 62)
    assert gain["direction"] == "gain" and all(o["kcal"] > gain["maintain"] for o in gain["options"])


def test_saved_meals_recent_foods_and_prices(tmp_path):
    food = Nutrition(str(tmp_path))
    food.log_food(YESTERDAY, "breakfast", egg(food), 110)
    food.save_meal("Usual", YESTERDAY, "breakfast")
    assert [f["key"] for f in food.recent_foods("breakfast", "en")] == ["b:egg"]
    assert food.recent_foods("dinner", "en") == []

    food.log_meal(TODAY, food.data["meals"][0]["id"])
    assert [(e["meal"], e["grams"]) for e in food.entries(TODAY)] == [("breakfast", 110)]

    food.set_price("b:egg", 3.0, 600)
    assert food.price_per100("b:egg") == 0.5
    recipe = {"ingredients": [{"key": "b:egg", "name": "Egg", "grams": 200}, {"name": "Salt", "grams": 5}]}
    assert food.recipe_cost(recipe, "en") == (1.0, 1)


def test_food_reminders_skip_what_is_already_done(tmp_path):
    food = Nutrition(str(tmp_path))
    now = datetime(2026, 3, 9, 12, 0)  # a Monday
    food.set_reminders(dinner_on=True, weigh_on=True, weigh_day="0")
    assert food.reminder_times(now) == []  # the Food section is off
    food.set_enabled(True)
    food.quick_add("2026-03-09", "dinner", "Soup", 300)
    times = food.reminder_times(now)
    assert [k for _w, k in times].count("dinner") == 6
    assert [w for w, k in times if k == "weigh"] == [datetime(2026, 3, 9, 8, 0)]


def test_copying_yesterday_asks_first(tmp_path, monkeypatch):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    manager, food = BudgetDataManager(base_dir=str(tmp_path)), Nutrition(str(tmp_path))
    food.log_food(YESTERDAY, "breakfast", egg(food), 110)
    food.day = TODAY
    page = fake_page()
    page.pop_dialog = lambda: page.dialogs.pop()
    colours = dict.fromkeys(("primary", "text", "muted", "surface", "border"), "#000000")
    screen = nutrition_ui._Screen(page, manager, food, colours, lambda key, **kw: key, True, lambda x: x, lambda: None)

    press = lambda label: next(
        c for c in walk([page.dialogs[-1].content, *page.dialogs[-1].actions])
        if isinstance(c, (ft.FilledButton, ft.OutlinedButton))
        and any(getattr(x, "value", None) == label for x in walk([c.content]))).on_click(None)

    screen.confirm_copy()
    press("food_copy_ok")  # nothing ticked: nothing copied, still open
    assert food.entries(TODAY) == [] and len(page.dialogs) == 1
    press("food_shop_all")
    press("food_copy_ok")
    assert len(food.entries(TODAY)) == 1 and page.dialogs == []

    food.log_food(YESTERDAY, "lunch", egg(food), 55)
    screen.confirm_copy()
    next(c for c in walk([page.dialogs[-1].content]) if isinstance(c, ft.Container) and c.on_click
         and any("55 g" in str(getattr(x, "value", "")) for x in walk([c.content]))).on_click(None)
    press("food_copy_ok")  # only the ticked one
    assert [e["grams"] for e in food.entries(TODAY)] == [110, 55]


def test_both_apps_open_where_they_were_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    monkeypatch.setattr(budget_data_manager, "resolve_storage_dir", lambda is_mobile=False: str(tmp_path))
    BudgetDataManager(base_dir=str(tmp_path)).skip_onboarding()
    Nutrition(str(tmp_path)).set_enabled(True)

    page = fake_page()
    budget_desktop_ui.main(page)
    desktop_section(page, "food")
    desktop_tab_buttons(page)[9](None)  # Food > Eating

    again = fake_page()
    budget_desktop_ui.main(again)
    assert sorted(desktop_tab_buttons(again)) == [7, 8, 9, 10]
    assert any(c.value == "This week" for c in walk([again.controls]) if isinstance(c, ft.Text))

    save_place(str(tmp_path), {"section": "food", "tab": 3, "todo": "calendar", "food": "library"})
    phone = fake_page()
    flet_app.main(phone)
    assert phone.navigation_bar.selected_index == 1  # Foods

    Nutrition(str(tmp_path)).set_enabled(False)  # switched off meanwhile: back to Finance
    phone = fake_page()
    flet_app.main(phone)
    assert len(phone.navigation_bar.destinations) == 5 and phone.navigation_bar.selected_index == 3


def batch(food, portions=4, first=TODAY):
    rice = food.find("b:rice_dry", "en")
    food.save_recipe("Rice", [{"name": rice["name"], "grams": 100, **{k: rice[k] for k in nd.MACROS}}], 300)
    dish = food.find(f"r:{food.data['recipes'][-1]['id']}", "en")
    food.plan_batch(dish, 300, portions, "lunch", first)


def test_a_batch_is_planned_one_portion_a_day_and_counts_only_when_eaten(tmp_path):
    food = Nutrition(str(tmp_path))
    batch(food)
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    assert food.batches()[0]["left"] == 4 and food.batches()[0]["grams"] == 75
    assert food.last_planned_day() == (date.today() + timedelta(days=3)).isoformat()
    assert food.totals(TODAY)["kcal"] == 0
    food.eat_planned(food.planned(TODAY)[0]["id"])
    assert food.totals(TODAY, "lunch")["kcal"] == 90 and not food.planned(TODAY)
    assert set(food.entries(TODAY)[0]) == {"id", "meal", "name", "key", "grams", *nd.MACROS}
    food.skip_planned(food.planned(tomorrow)[0]["id"])
    again = Nutrition(str(tmp_path))
    assert again.batches()[0]["left"] == 2 and not again.entries(tomorrow)
    again.delete_batch(again.batches()[0]["batch"])
    assert not again.batches() and again.last_planned_day() == ""


def test_future_days_show_planned_portions_and_log_nothing_ahead(tmp_path, monkeypatch):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    data_mgr = BudgetDataManager(base_dir=str(tmp_path))
    food = Nutrition(str(tmp_path))
    batch(food, portions=2)
    palette = dict.fromkeys(("surface", "border", "primary", "muted", "text", "danger"), "#000000")
    food.day = food.last_planned_day()
    screen = nutrition_ui._Screen(
        fake_page(), data_mgr, food, palette, lambda key, **kw: key, True, lambda x: x, lambda: None)
    assert screen.log_day() == TODAY
    words = [getattr(c, "value", None) for c in walk(screen.today())]
    assert "food_planned" in words and "food_prep_future" in words
