import json
import os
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
    assert sorted(buttons) == [0, 3, 4, 5, 7, 10, 11]
    for index in (7, 10):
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

    desktop_tab_buttons(page)[10](None)
    back = next(c for c in walk([page.controls]) if isinstance(c, ft.IconButton) and c.icon == ft.Icons.CHEVRON_LEFT_ROUNDED
                and "go" in getattr(c.on_click, "__qualname__", "") and "calories" in c.on_click.__qualname__)
    back.on_click(None)
    assert titles()[0] == "Last week"  # the first is the calorie chart's; the activity history has its own

    desktop_tab_buttons(page)[7](None)
    desktop_tab_buttons(page)[10](None)
    assert titles()[0] == "This week"


def test_statistics_cover_finished_days(tmp_path):
    store = Nutrition(str(tmp_path))
    store.set_settings({"kcal": 2000, "protein": 100, "carbs": 0, "fat": 0, "water": 2000}, False)
    today = date(2026, 3, 11)
    for ago, kcal, protein in ((0, 300, 10), (1, 2000, 120), (2, 1000, 60), (40, 5000, 0)):
        store.quick_add((today - timedelta(days=ago)).isoformat(), "lunch", "Meal", kcal, protein)

    stats = store.stats(30, today)

    assert stats["logged"] == 2  # today is not over, 40 days ago is outside the period
    assert stats["average"]["kcal"] == 1500
    assert (stats["on_target"], stats["protein_hits"]) == (1, 1)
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
    page = fake_page()
    screen = nutrition_ui._Screen(page, manager, food, {"primary_text": "#000000", "primary": "#000000", "text": "#000000", "muted": "#000000",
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
    assert (task["title"], task["amount"], task["category"]) == ("Pot", 0, "Food")
    assert [x["title"] for x in task["subtasks"]] == ["Rice (600 g)", "Egg (200 g)", "Salt (5 g)"]

    manager.toggle_subtask(task["id"], task["subtasks"][1]["id"])  # the eggs are bought already
    page.dialogs.clear()
    screen.shop(food.data["recipes"][0])  # already listed: a question, nothing added yet
    assert len(manager.todo_tasks) == 1
    button("food_shop_double").on_click(None)
    task = manager.todo_tasks[0]
    assert [x["title"] for x in task["subtasks"]] == ["Rice (1,200 g)", "Egg (200 g)", "Salt (10 g)"]
    assert task["amount"] == 0
    manager.toggle_todo(task["id"])  # buying it records no spending: the list has no price
    assert manager.todo_tasks[0]["entry_id"] is None


def test_bmi_card_says_which_tape_measurement_is_missing(tmp_path):
    manager, food = BudgetDataManager(base_dir=str(tmp_path)), Nutrition(str(tmp_path))
    food.set_height(170)
    food.set_weight(TODAY, 75)
    colours = dict.fromkeys(("primary_text", "danger_text", "primary", "text", "muted", "surface", "border", "danger"), "#000000")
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
    assert plan["maintain"] == 2250  # (900 + 1125 - 150 + 5) x 1.2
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


def test_saved_meals_and_recent_foods(tmp_path):
    food = Nutrition(str(tmp_path))
    food.log_food(YESTERDAY, "breakfast", egg(food), 110)
    food.save_meal("Usual", YESTERDAY, "breakfast")
    assert [f["key"] for f in food.recent_foods("breakfast", "en")] == ["b:egg"]
    assert food.recent_foods("dinner", "en") == []

    food.log_meal(TODAY, food.data["meals"][0]["id"])
    assert [(e["meal"], e["grams"]) for e in food.entries(TODAY)] == [("breakfast", 110)]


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
    colours = dict.fromkeys(("primary_text", "danger_text", "primary", "text", "muted", "surface", "border"), "#000000")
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


def test_browse_foods_has_tabs_for_one_tap_logging(tmp_path, monkeypatch):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    manager, food = BudgetDataManager(base_dir=str(tmp_path)), Nutrition(str(tmp_path))
    food.toggle_pin("b:egg")
    food.day = TODAY
    page = fake_page()
    page.pop_dialog = lambda: page.dialogs.pop()
    colours = dict.fromkeys(("primary_text", "danger_text", "primary", "text", "muted", "surface", "border"), "#000000")
    screen = nutrition_ui._Screen(page, manager, food, colours, lambda key, **kw: key, True, lambda x: x, lambda: None)
    shown = lambda: list(walk([page.dialogs[-1].content]))
    texts = lambda: [str(getattr(c, "value", "")) for c in shown()]
    tab = lambda name: next(c for c in shown() if isinstance(c, ft.Container) and c.on_click
                            and getattr(c.content, "value", "") == f"food_tab_{name}").on_click(None)

    screen.pick_food(lambda f: None)  # picking a recipe ingredient: just the list
    assert "food_tab_pinned" not in texts()
    page.dialogs.clear()

    screen.add_food("dinner")  # opens on Pinned
    plus = lambda: [c for c in shown() if isinstance(c, ft.IconButton) and c.icon == ft.Icons.ADD_CIRCLE_OUTLINE]
    assert len(plus()) == 1
    tab("meals")
    assert "food_no_meals" in texts() and plus() == []
    tab("recent")
    assert "food_no_recent" in texts()
    tab("all")
    assert len(shown()) > 30
    tab("pinned")
    search = next(c for c in shown() if isinstance(c, ft.TextField))
    search.value = "rice"
    search.on_change(None)
    assert plus() and any("Rice" in x for x in texts())  # a search looks through everything
    search.value = ""
    search.on_change(None)
    assert not [c for c in shown() if isinstance(c, ft.Container) and c.on_click and c.padding == ft.Padding(8, 2, 0, 2)]
    log = lambda: [c for c in shown() if isinstance(c, ft.FilledButton)][-1].on_click(None)  # a sheet on the phone
    plus()[0].on_click(None)  # + asks for the amount and the meal first
    assert food.entries(TODAY) == [] and len(page.dialogs) == 2
    log()
    assert [(e["key"], e["meal"]) for e in food.entries(TODAY)] == [("b:egg", "dinner")] and page.dialogs == []

    food.save_meal("Usual", TODAY, "dinner")
    screen.add_food("lunch")
    tab("meals")
    plus()[0].on_click(None)
    next(c for c in shown() if isinstance(c, ft.Dropdown)).value = "snack"
    log()
    assert [e["meal"] for e in food.entries(TODAY)] == ["dinner", "snack"] and page.dialogs == []


def test_food_settings_choose_what_today_shows(tmp_path):
    manager, food = BudgetDataManager(base_dir=str(tmp_path)), Nutrition(str(tmp_path))
    colours = dict.fromkeys(("primary_text", "danger_text", "primary", "text", "muted", "surface", "border", "danger"), "#000000")
    screen = nutrition_ui._Screen(fake_page(), manager, food, colours, lambda key, **kw: key, True, lambda x: x, lambda: None)
    switches = lambda: [c for c in walk([nutrition_ui.build_food_settings(food, lambda k, **kw: k, lambda: None, colours)])
                        if isinstance(c, ft.Switch)]
    turn = lambda index, on: switches()[index].on_change(type("E", (), {"control": type("C", (), {"value": on})()})())
    seen = lambda kind: [c for c in walk([screen.today()]) if isinstance(c, kind)]
    has = lambda key: any(getattr(c, "value", "") == key for c in seen(ft.Text))

    assert [s.disabled for s in switches()] == [False, True, True, True, True, True, True]  # the section is off
    turn(0, True)
    assert [s.disabled for s in switches()] == [False, False, True, False, False, False, False]  # protein is a part of the simple view
    assert seen(ft.ProgressRing) == [] and has("food_water")

    turn(1, True)
    assert food.shown_macros() == () and len(seen(ft.ProgressRing)) == 1 and not has("food_protein")
    turn(2, True)
    assert food.shown_macros() == ("protein",) and len(seen(ft.ProgressRing)) == 2 and has("food_protein")
    turn(3, False)
    assert not has("food_water")
    again = Nutrition(str(tmp_path))
    assert (again.data["protein_first"], again.data["show_protein"], again.data["water_on"]) == (True, True, False)


def test_eating_out_preset_fills_quick_add_with_a_margin(tmp_path):
    manager, food = BudgetDataManager(base_dir=str(tmp_path)), Nutrition(str(tmp_path))
    food.set_option("protein_first", True)  # the simple view still keeps the preset's macros
    food.day = TODAY
    page = fake_page()
    page.pop_dialog = lambda: page.dialogs.pop()
    colours = dict.fromkeys(("primary_text", "danger_text", "primary", "text", "muted", "surface", "surface_alt", "border"), "#000000")
    screen = nutrition_ui._Screen(page, manager, food, colours, lambda key, **kw: key, True, lambda x: x, lambda: None)
    screen.quick_add("lunch")
    sheet = list(walk([page.dialogs[-1].content]))
    assert isinstance(page.dialogs[-1], ft.BottomSheet)  # on the phone a form slides up
    menu = next(c for c in sheet if isinstance(c, ft.PopupMenuButton))
    assert len(menu.items) == len(nd.EATING_OUT) and all(len(nd.eating_out(x)) == len(nd.EATING_OUT) for x in ("et", "ru"))
    menu.items[0].on_click(None)
    [c for c in sheet if isinstance(c, ft.FilledButton)][-1].on_click(None)
    entry = food.entries(TODAY)[0]
    assert (entry["name"], entry["kcal"], entry["protein"], entry["fat"]) == ("Fast food burger meal with drink", 1210, 30, 50)


def test_meal_prep_days_can_be_eaten_or_removed_from_the_foods_tab(tmp_path):
    manager, food = BudgetDataManager(base_dir=str(tmp_path)), Nutrition(str(tmp_path))
    food.plan_batch({"name": "Pot", "key": "r:1", "kcal": 100, "protein": 5, "carbs": 5, "fat": 5}, 1000, 3, "dinner", TODAY)
    page = fake_page()
    page.pop_dialog = lambda: page.dialogs.pop()
    colours = dict.fromkeys(("primary_text", "danger_text", "primary", "text", "muted", "surface", "border", "danger"), "#000000")
    screen = nutrition_ui._Screen(page, manager, food, colours, lambda key, **kw: key, True, lambda x: x, lambda: None)
    days = lambda: [c for c in walk(screen.batch_list()) if isinstance(c, ft.Container) and c.on_click]
    names = lambda: [getattr(c, "content", None) for c in page.dialogs[-1].actions]

    assert len(days()) == 3
    days()[0].on_click(None)  # today's can be eaten
    next(c for c in page.dialogs[-1].actions if isinstance(c, ft.FilledButton)).on_click(None)
    assert [e["name"] for e in food.entries(TODAY)] == ["Pot"] and len(days()) == 2

    days()[0].on_click(None)  # a coming one can only be skipped
    assert len(names()) == 2 and not any(isinstance(c, ft.FilledButton) for c in page.dialogs[-1].actions)
    page.dialogs[-1].actions[1].on_click(None)
    assert len(days()) == 2 and page.dialogs == []


def test_both_apps_open_where_they_were_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    monkeypatch.setattr(budget_data_manager, "resolve_storage_dir", lambda is_mobile=False: str(tmp_path))
    BudgetDataManager(base_dir=str(tmp_path)).skip_onboarding()
    Nutrition(str(tmp_path)).set_enabled(True)

    page = fake_page()
    budget_desktop_ui.main(page)
    desktop_section(page, "food")
    desktop_tab_buttons(page)[10](None)  # Body & progress

    again = fake_page()
    budget_desktop_ui.main(again)
    assert sorted(desktop_tab_buttons(again)) == [0, 3, 4, 5, 7, 10, 11]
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
    days = lambda store: [(date.fromisoformat(i["day"]) - date.today()).days for i in store.batches()[0]["items"]]
    food.skip_planned(food.planned(tomorrow)[0]["id"])  # that day and the rest move on, none is lost
    again = Nutrition(str(tmp_path))
    assert days(again) == [2, 3, 4] and not again.entries(tomorrow)
    again.skip_planned(again.batches()[0]["items"][1]["id"])  # the ones before it stay
    assert days(again) == [2, 4, 5]
    later = date.today() + timedelta(days=6)  # a missed portion comes to the day it is skipped on
    again.skip_planned(again.batches()[0]["items"][0]["id"], today=later)
    assert days(again) == [6, 8, 9]
    again.delete_batch(again.batches()[0]["batch"])
    assert not again.batches() and again.last_planned_day() == ""


def test_future_days_show_planned_portions_and_log_nothing_ahead(tmp_path, monkeypatch):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    data_mgr = BudgetDataManager(base_dir=str(tmp_path))
    food = Nutrition(str(tmp_path))
    batch(food, portions=2)
    palette = dict.fromkeys(("primary_text", "danger_text", "surface", "border", "primary", "muted", "text", "danger"), "#000000")
    food.day = food.last_planned_day()
    screen = nutrition_ui._Screen(
        fake_page(), data_mgr, food, palette, lambda key, **kw: key, True, lambda x: x, lambda: None)
    assert screen.log_day() == TODAY
    words = [getattr(c, "value", None) for c in walk(screen.today())]
    assert "food_planned" in words and "food_prep_future" in words


def test_a_skipped_day_is_left_out_without_breaking_anything(tmp_path):
    food = Nutrition(str(tmp_path))
    food.set_enabled(True)
    food.set_settings({"kcal": 2000}, False)
    day = lambda n: (date.today() - timedelta(days=n)).isoformat()
    food.quick_add(day(1), "lunch", "x", 1800)
    food.skip_day(day(2))
    food.quick_add(day(3), "lunch", "x", 2200)
    stats = food.stats(30)
    assert stats["logged"] == 2 and stats["skipped"] == 1
    assert round(stats["average"]["kcal"]) == 2000  # the skipped day is not a zero
    assert food.week_bank(TODAY) == 0  # 200 saved, 200 over; the skipped day counts for nothing
    food.skip_day(day(1), True)  # a day with food that is also marked: the food still counts
    assert food.stats(30)["logged"] == 2 and food.stats(30)["skipped"] == 1


def test_skipping_today_stops_the_dinner_reminder(tmp_path):
    food = Nutrition(str(tmp_path))
    food.set_enabled(True)
    food.set_reminders(dinner_on=True)
    food.quick_add(YESTERDAY, "lunch", "x", 1800)
    food.skip_day(TODAY)
    assert food.stats(30)["logged"] == 1
    now = datetime.combine(date.today(), datetime.min.time())
    assert [w.date() for w, k in food.reminder_times(now) if k == "dinner"].count(date.today()) == 0
    food.quick_add(TODAY, "lunch", "y", 500)  # logging food takes the mark off
    assert not food.is_skipped(TODAY)
    food.skip_day(TODAY)
    food.skip_day(TODAY, False)
    assert food.data["skipped"] == []


def test_skipped_days_merge_between_devices():
    import sync_merge
    base = nd.default_data()
    mine, other = nd.default_data(), nd.default_data()
    mine["skipped"], other["skipped"] = ["2026-03-01"], ["2026-03-02"]
    merged = sync_merge.merge_food(base, mine, other, True)
    assert sorted(merged["skipped"]) == ["2026-03-01", "2026-03-02"]


def day_back(n):
    return (date.today() - timedelta(days=n)).isoformat()


def dieting(tmp_path):
    food = Nutrition(str(tmp_path))
    food.set_height(180)
    food.set_body(sex="male", birth_year=date.today().year - 32, activity="light")
    food.set_weight(TODAY, 82)
    food.set_goal(weight=76)
    food.set_settings({"kcal": 2000, "protein": 130, "carbs": 200, "fat": 70}, False)
    return food


def test_a_low_week_suggests_a_little_more_food_and_can_be_skipped(tmp_path):
    food = dieting(tmp_path)
    for n in range(3):
        food.set_mood(day_back(n), 2)
    assert food.mood_advice() is None  # too few days to say anything
    food.set_mood(day_back(3), 1)
    assert food.mood_advice() == {"kind": "raise", "kcal": 2150}
    food.use_mood_advice(2150)
    assert food.data["targets"]["kcal"] == 2150 and food.data["targets"]["carbs"] == 238
    assert food.mood_advice() is None
    later = date.today() + timedelta(days=15)
    assert food.data["mood_hide_until"] < later.isoformat()


def test_wellbeing_advice_follows_the_cause_and_never_cuts(tmp_path):
    food = dieting(tmp_path)
    for n in range(4):
        food.set_mood(day_back(n), 2)
        food.toggle_mood_tag(day_back(n), "sleep")
    assert food.mood_advice() == {"kind": "rest"}
    for n in range(4, 21):
        food.set_mood(day_back(n), 1)
    assert food.mood_advice() == {"kind": "doctor"}
    food.set_settings({"kcal": 2600}, False)  # not dieting
    assert food.mood_advice() is None


def test_wellbeing_ratings_are_averaged_cleared_and_merged(tmp_path):
    import sync_merge
    food = Nutrition(str(tmp_path))
    food.set_mood(TODAY, 4)
    food.set_mood(day_back(1), 2)
    food.quick_add(TODAY, "lunch", "x", 2000)
    food.quick_add(day_back(1), "lunch", "y", 1500)
    assert [len(food.mood_series(s)) for s in ("week", "year")] == [7, 12]
    now = next(value for first, last, value in food.mood_series("month") if first <= date.today() <= last)
    together = date.today().weekday() > 0 and date.today().day > 1  # yesterday is in the same bar
    assert now == (3 if together else 4)
    assert food.mood_calories(date.today() - timedelta(days=6), date.today()) == (1500, 2000)
    food.toggle_mood_tag(TODAY, "tired")
    food.set_mood(TODAY, 5)
    assert food.mood(TODAY) == {"score": 5, "tags": ["tired"]}
    food.set_mood(TODAY, 4)
    food.set_mood(TODAY, 4)  # the same face again takes the rating away
    assert food.mood(TODAY) == {}
    mine, other = nd.default_data(), nd.default_data()
    mine["mood"], other["mood"] = {"2026-03-01": {"score": 2, "tags": []}}, {"2026-03-02": {"score": 5, "tags": []}}
    assert sorted(sync_merge.merge_food(nd.default_data(), mine, other, True)["mood"]) == ["2026-03-01", "2026-03-02"]


def test_a_diet_break_eats_at_maintenance_and_then_puts_the_diet_back(tmp_path):
    food = dieting(tmp_path)
    maintain = food.break_kcal()
    assert maintain > 2000
    food.start_break(2)
    assert food.data["targets"]["kcal"] == maintain and food.data["targets"]["protein"] == 130
    assert food.break_days_left() == 14 and food.break_kcal() is None
    assert not food.finish_break(date.today() + timedelta(days=13))
    assert Nutrition(str(tmp_path)).break_days_left() == 14  # kept across restarts
    assert food.finish_break(date.today() + timedelta(days=14))
    assert food.data["targets"] == {**food.data["targets"], "kcal": 2000, "carbs": 200}
    assert food.data["diet_break"] == {} and food.data["diet_break_ended"]


def test_ending_a_break_early_or_choosing_new_targets(tmp_path):
    food = dieting(tmp_path)
    food.start_break(1)
    food.set_settings(food.data["targets"], True)  # only the view choice changed: the break goes on
    assert food.break_days_left() == 7
    food.end_break()
    assert food.data["targets"]["kcal"] == 2000 and food.break_days_left() == 0
    food.start_break(1)
    food.set_settings({"kcal": 1900}, False)  # a new target ends the break and stays
    assert food.break_days_left() == 0 and food.data["targets"]["kcal"] == 1900


def test_the_daily_check_in_asks_only_about_what_is_tracked_and_still_open(tmp_path):
    food = Nutrition(str(tmp_path))
    food.set_enabled(True)
    now = datetime.combine(date.today(), datetime.min.time())

    def kinds():
        return [k for _, k in food.reminder_times(now, days=1) if k in ("mood", "workout", "both")]

    assert kinds() == ["both"] and [(w.hour, w.minute) for w, k in food.reminder_times(now, days=1) if k == "both"] == [(20, 0)]
    food.set_mood(TODAY, 4)  # felt rated: only the activity is left
    assert kinds() == ["workout"]
    food.toggle_workout(TODAY, "walk")
    assert kinds() == []
    food.toggle_workout(TODAY, "walk")
    food.set_option("workouts_on", False)  # activity not tracked at all
    assert kinds() == []
    food.set_mood(TODAY, 4)  # the same face again takes the rating away
    assert kinds() == ["mood"]
    food.set_option("mood_track", False)  # nothing tracked: nothing to ask
    assert kinds() == [] and food.checkin_kind(TODAY) == ""
    food.set_option("mood_track", True)
    food.set_reminders(mood_on=False)  # the one switch turns the check-in off
    assert kinds() == []


def test_turning_wellbeing_off_stops_the_advice_built_on_it(tmp_path):
    food = Nutrition(str(tmp_path))
    assert food.data["mood_track"] is True
    food.set_option("mood_track", False)
    assert food.mood_advice() is None


def test_days_of_a_break_are_judged_by_the_breaks_target(tmp_path):
    food = dieting(tmp_path)
    start = date.today() - timedelta(days=10)
    food.start_break(1, start)
    kcal = food.data["targets"]["kcal"]
    during, after = day_back(8), day_back(1)
    food.quick_add(during, "lunch", "x", kcal)
    food.quick_add(after, "lunch", "y", 2000)
    assert food.stats(30)["on_target"] == 2  # already while the break is being closed
    assert food.finish_break()
    assert food.targets_on(during)["kcal"] == kcal and food.targets_on(after)["kcal"] == 2000
    assert food.stats(30)["on_target"] == 2
    assert food.week_bank(day_back(4)) == 0


def test_the_wellbeing_reminder_time_is_chosen_in_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(ft.Text, "update", lambda self: None)  # there is no real page
    food = Nutrition(str(tmp_path))
    food.set_enabled(True)
    page, planned = fake_page(), []
    colours = dict.fromkeys(("primary_text", "text", "muted", "surface_alt", "border", "primary"), "#000000")
    view = nutrition_ui.build_food_settings(
        food, lambda k, **kw: k, lambda: None, colours, page=page, on_time=lambda: planned.append(True))
    next(c for c in walk([view]) if isinstance(c, ft.Container) and c.on_click).on_click(None)
    picker = page.dialogs[-1]
    picker.on_change(type("E", (), {"control": type("C", (), {"value": datetime(2026, 1, 1, 21, 30).time()})()})())
    assert Nutrition(str(tmp_path)).data["reminders"]["mood_at"] == "21:30" and planned


def test_quick_add_keeps_a_weight(tmp_path):
    food = Nutrition(str(tmp_path))
    food.quick_add(TODAY, "lunch", "Soup", 120, 6, 10, 4, grams=200)
    assert (food.entries(TODAY)[0]["grams"], food.totals(TODAY)["kcal"]) == (200, 120)

def test_a_logged_food_can_be_edited(tmp_path):
    food = Nutrition(str(tmp_path))
    food.quick_add(TODAY, "lunch", "Soup", 120)
    ident = food.entries(TODAY)[0]["id"]
    food.update_entry(TODAY, ident, "Stew", "dinner", 0, kcal=200, protein=9)
    entry = food.entries(TODAY)[0]
    assert (entry["name"], entry["meal"], entry["kcal"], entry["protein"]) == ("Stew", "dinner", 200, 9)


def test_the_plan_follows_what_the_person_is_after():
    build = nd.calorie_plan("male", 70, 180, 30, "light", 0, kind="build")
    keep = nd.calorie_plan("male", 70, 180, 30, "light", 0, kind="maintain")
    lose = nd.calorie_plan("male", 90, 180, 30, "light", 80, kind="lose")
    assert (build["direction"], keep["direction"], lose["direction"]) == ("gain", "keep", "lose")
    first = build["options"][0]
    assert first["kcal"] > build["maintain"] and first["protein"] == 126 and first["date"] is None
    assert first["fat"] == round(0.25 * first["kcal"] / 9)
    assert keep["options"][0]["protein"] == 105 and lose["options"][0]["protein"] == 144
    assert nd.calorie_plan("male", 70, 180, 30, "light", 0, kind="lose")["status"] == "missing"


def _builder(tmp_path):
    food = Nutrition(str(tmp_path))
    food.set_height(180)
    food.set_body(sex="male", birth_year=date.today().year - 30, activity="light")
    food.set_weight(TODAY, 70)
    food.set_goal(kind="build")
    food.data["protein_first"] = True
    food.set_settings({"kcal": 2700, "protein": 126, "carbs": 350, "fat": 75}, True)
    return food


def test_building_shows_every_macro_and_counts_going_over_as_fine(tmp_path):
    food = _builder(tmp_path)
    assert not food.simple() and food.shown_macros() == ("protein", "carbs", "fat")
    food.quick_add((date.today() - timedelta(days=1)).isoformat(), "lunch", "Feast", 3400)
    assert food.stats(7)["on_target"] == 1
    assert food.reminder_body("dinner") == "food_rem_dinner_build_body"
    food.set_goal(kind="lose", weight=65)
    assert food.simple() and food.stats(7)["on_target"] == 0


def test_weigh_ins_that_do_not_move_suggest_more_food(tmp_path):
    food = _builder(tmp_path)
    later = date.today() + timedelta(days=25)
    for ago in (23, 16, 9, 2):
        food.set_weight((later - timedelta(days=ago)).isoformat(), 70)
    assert food.weight_advice() is None  # the new targets get two weeks first
    assert food.weight_advice(later) == {"kind": "more", "kcal": 2850}
    for ago in range(1, 9):
        food.quick_add((later - timedelta(days=ago)).isoformat(), "lunch", "Small", 1800)
    assert food.weight_advice(later) == {"kind": "eat", "kcal": 2700}
    food.use_weight_advice(2850, later)
    assert food.data["targets"]["kcal"] == 2850 and food.weight_advice(later) is None


def test_a_saved_goal_without_a_kind_is_read_from_the_weight(tmp_path):
    food = Nutrition(str(tmp_path))
    assert food.goal_kind() == ""
    food.set_weight(TODAY, 70)
    for kg, kind in ((80, "build"), (60, "lose"), (70, "maintain")):
        food.set_goal(weight=kg)
        assert food.goal_kind() == kind


def test_activity_is_marked_and_counted_without_touching_calories(tmp_path):
    food = Nutrition(str(tmp_path))
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    for day, kind in ((TODAY, "walk"), (TODAY, "gym"), (yesterday, "walk")):
        food.toggle_workout(day, kind)
    assert food.workouts(TODAY) == ["gym", "walk"]
    monday = date.today() - timedelta(days=date.today().weekday())
    in_week = sum(monday.isoformat() <= d for d in (TODAY, yesterday))
    assert sum(n for _, _, n in food.workout_series("week")) == in_week
    assert food.workout_counts(date.today() - timedelta(days=6), date.today()) == {"walk": 2, "gym": 1}
    food.toggle_workout(yesterday, "walk")
    assert yesterday not in Nutrition(str(tmp_path)).data["workouts"]
    assert food.data["targets"]["kcal"] == 0


def test_today_no_longer_asks_about_today_but_an_earlier_day_keeps_its_activity_card(tmp_path):
    manager, food = BudgetDataManager(base_dir=str(tmp_path)), Nutrition(str(tmp_path))
    colours = dict.fromkeys(("primary_text", "danger_text", "primary", "text", "muted", "surface", "border"), "#000000")
    screen = nutrition_ui._Screen(fake_page(), manager, food, colours, lambda key, **kw: key, True, lambda x: x, lambda: None)
    assert screen.past_activity() == [] and screen.activity_card()  # today's card lives on the Body tab
    food.day = (date.today() - timedelta(days=1)).isoformat()
    assert screen.past_activity()  # an earlier day can still be filled in


def test_history_charts_cover_the_current_week_month_and_year():
    day = date(2026, 12, 16)  # a Wednesday
    week, month, year = (nd.span_parts(s, day) for s in ("week", "month", "year"))
    assert (week[0][0], week[-1][1], len(week)) == (date(2026, 12, 14), date(2026, 12, 20), 7)
    assert [(a.day, b.day) for a, b in month] == [(1, 6), (7, 13), (14, 20), (21, 27), (28, 31)]
    assert (year[0][0], year[-1][1], len(year)) == (date(2026, 1, 1), date(2026, 12, 31), 12)
    february = nd.span_parts("month", date(2027, 2, 10))
    assert (february[0][0].day, february[-1][1].day) == (1, 28)


def test_history_charts_step_back_through_periods():
    day = date(2026, 1, 15)
    assert nd.span_parts("week", day, 1)[0][0] == date(2026, 1, 5)
    assert (nd.span_parts("month", day, 1)[0][0], nd.span_parts("month", day, 1)[-1][1]) == (date(2025, 12, 1), date(2025, 12, 31))
    assert nd.span_parts("year", day, 2)[0][0] == date(2024, 1, 1)


def test_a_target_is_offered_anew_once_the_weight_has_moved(tmp_path):
    food = Nutrition(str(tmp_path))
    food.set_height(180)
    food.set_body(sex="male", birth_year=date.today().year - 30, activity="light")
    food.set_weight(day_back(30), 100)
    food.set_goal(kind="lose", weight=75)
    first = food.chosen_option(food.plan())
    food.set_settings({k: first[k] for k in ("kcal", "protein", "carbs", "fat")}, False)
    assert food.target_advice() is None
    food.set_weight(day_back(1), 97)
    assert food.target_advice() is None  # too small a change to bother with
    food.set_weight(TODAY, 90)
    advice = food.target_advice()
    assert advice["kcal"] == food.chosen_option(food.plan())["kcal"] < first["kcal"] and advice["macros"]
    food.data["targets"]["kcal"] = first["kcal"] + 200  # their own adjustment stays
    mine = food.target_advice()
    assert mine["kcal"] == advice["kcal"] + 200 and mine["macros"] is None
    before = dict(food.data["targets"])
    food.use_target_advice(mine)
    now = food.data["targets"]
    assert now["protein"] == mine["protein"] and now["fat"] == before["fat"]
    carbs = round(before["carbs"] + (mine["kcal"] - before["kcal"]) / 4)
    assert now["carbs"] == carbs - (now["protein"] - before["protein"])
    assert food.data["targets"]["kcal"] == mine["kcal"] and food.target_advice() is None


def test_only_a_diet_aims_below_the_estimated_burn():
    lose, keep, build = (nd.calorie_plan("male", 80, 180, 30, "light", goal, kind=kind)
                         for goal, kind in ((70, "lose"), (0, "maintain"), (0, "build")))
    burn = nd.resting_kcal("male", 80, 180, 30) * nd.ACTIVITY["light"]
    assert lose["maintain"] == keep["maintain"] == build["maintain"] == int(burn // 10 * 10)
    assert keep["options"][0]["kcal"] == int(burn // 10 * 10)
    first = lose["options"][0]
    assert first["kcal"] == int((burn * nd.SAFETY - first["rate"] * nd.KCAL_PER_KG / 7) // 10 * 10)


def test_searching_for_an_ingredient_updates_only_what_is_on_screen(tmp_path, monkeypatch):
    manager, food = BudgetDataManager(base_dir=str(tmp_path)), Nutrition(str(tmp_path))
    page = fake_page()
    colours = dict.fromkeys(("primary_text", "danger_text", "primary", "text", "muted", "surface", "border"), "#000000")
    screen = nutrition_ui._Screen(page, manager, food, colours, lambda key, **kw: key, True, lambda x: x, lambda: None)
    for meal in ("", "lunch"):
        screen.pick_food(lambda f: None, meal)
        shown = list(walk([page.dialogs[-1]]))
        updated = []
        for kind in (ft.Row, ft.Column):
            monkeypatch.setattr(kind, "update", lambda self: updated.append(self))
        search = next(c for c in shown if isinstance(c, ft.TextField))
        search.value = "egg"
        search.on_change(None)
        assert updated and all(any(c is seen for seen in shown) for c in updated)


def test_a_rest_day_answers_the_activity_question_without_counting_as_active(tmp_path):
    food = Nutrition(str(tmp_path))
    food.set_enabled(True)
    food.set_option("mood_track", False)
    assert food.checkin_kind(TODAY) == "workout"
    food.toggle_rest(TODAY)
    assert food.checkin_kind(TODAY) == "" and food.is_rest(TODAY) and not food.workouts(TODAY)
    assert food.workout_series("week")[-1][2] == 0  # not an active day
    food.toggle_workout(TODAY, "walk")  # an activity replaces the rest day
    assert not food.is_rest(TODAY) and food.workouts(TODAY) == ["walk"]
    food.toggle_rest(TODAY)  # and a rest day replaces the activity
    assert food.is_rest(TODAY) and not food.workouts(TODAY)
    food.toggle_rest(TODAY)
    assert not food.is_rest(TODAY) and food.checkin_kind(TODAY) == "workout"
    assert Nutrition(str(tmp_path)).data["rest_days"] == []


def test_a_lookup_copy_never_puts_the_file_aside(tmp_path):
    (tmp_path / nd.FILE).write_text("not json", encoding="utf-8")
    assert not Nutrition(str(tmp_path), rescue=False).enabled
    assert (tmp_path / nd.FILE).exists() and not list(tmp_path.glob(nd.FILE + ".damaged-*"))
    own = Nutrition(str(tmp_path))
    assert own.set_aside and os.path.exists(own.set_aside)


def test_a_read_that_fails_once_is_tried_again(tmp_path, monkeypatch):
    food = Nutrition(str(tmp_path))
    food.set_enabled(True)
    real_open, failed = open, []

    def flaky(path, *args, **kwargs):
        if str(path).endswith(nd.FILE) and not failed:
            failed.append(path)
            raise PermissionError("busy")
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr("builtins.open", flaky)
    monkeypatch.setattr(nd, "READ_PAUSE", 0)
    again = Nutrition(str(tmp_path))
    assert failed and again.enabled and not again.set_aside
