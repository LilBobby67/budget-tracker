from budget_data_manager import BudgetDataManager
from ui_kit import PRESET_EMOJIS, strip_emoji, with_emoji


def test_todo_folders_roundtrip(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    a = m.add_todo({"title": "a", "folder": "Home"})
    m.add_todo({"title": "b", "folder": "home"})  # same folder, any case
    m.add_todo({"title": "c"})
    assert m.todo_folders == ["Home"]
    assert m.rename_todo_folder("Home", "House")
    m.toggle_todo_folder_collapsed("House")
    m2 = BudgetDataManager(base_dir=str(tmp_path))
    assert m2.todo_folders == ["House"] and m2.collapsed_todo_folders == ["House"]
    assert [(n, len(i)) for n, i in m2.todo_folder_buckets(m2.todo_sections()[0])] == [("House", 2), ("", 1)]
    assert m2.delete_todo_folder("House")
    assert len(m2.todo_tasks) == 3 and next(t for t in m2.todo_tasks if t["id"] == a["id"])["folder"] == ""


def test_hidden_panels_persist(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    assert m.toggle_panel("search") is False
    assert BudgetDataManager(base_dir=str(tmp_path)).hidden_panels == ["search"]


def test_every_preset_emoji_is_recognised():
    # a pick must be removable again, or renaming a label would pile emojis up
    assert len(set(PRESET_EMOJIS)) == len(PRESET_EMOJIS)
    assert [e for e in PRESET_EMOJIS if strip_emoji(f"{e} Name") != "Name"] == []


def test_with_emoji():
    assert with_emoji("Coffee", "☕") == "☕ Coffee"
    assert with_emoji("🎮 Steam", "☕") == "☕ Steam"
    assert with_emoji("🎮 Steam", "") == "Steam"


def test_spend_totals_and_side_view(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    for price, day, cat in [(5, "2026-12-01", "Food"), (7, "2026-12-01", "Food"), (20, "2026-12-02", "Gaming")]:
        m.add_entry({"description": "x", "price": price, "date": day, "category": cat})
    assert m.spend_by_day() == {"2026-12-01": 12, "2026-12-02": 20}
    assert m.spend_by_category() == [("Gaming", 20), ("Food", 12)]
    m.set_tx_side_view("categories")
    assert BudgetDataManager(base_dir=str(tmp_path)).tx_side_view == "categories"


def test_folder_colors_follow_rename_and_delete(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    m.add_todo_folder("Home")
    m.add_recurring_group("Home")
    m.set_folder_color("todo", "Home", "#10B981")
    m.set_folder_color("rec", "Home", "#E5484D")
    m.rename_todo_folder("Home", "House")
    m2 = BudgetDataManager(base_dir=str(tmp_path))
    assert m2.folder_color("todo", "House") == "#10B981" and m2.folder_color("rec", "Home") == "#E5484D"
    m2.delete_recurring_group("Home")
    m2.set_folder_color("todo", "House", "")
    assert BudgetDataManager(base_dir=str(tmp_path)).folder_colors == {}


def test_folder_emoji_follows_rename_and_delete(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    m.add_todo_folder("Home")
    m.set_folder_emoji("todo", "Home", "🏠")
    m.rename_todo_folder("Home", "House")
    m2 = BudgetDataManager(base_dir=str(tmp_path))
    assert m2.folder_emoji("todo", "House") == "🏠" and m2.folder_emoji("todo", "Home") == ""
    m2.set_folder_emoji("todo", "House", "")
    assert BudgetDataManager(base_dir=str(tmp_path)).folder_emojis == {}
    m2.set_folder_emoji("todo", "House", "🎁")
    m2.delete_todo_folder("House")
    assert BudgetDataManager(base_dir=str(tmp_path)).folder_emojis == {}


def test_move_task_to_folder_by_drag(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    a = m.add_todo({"title": "a"})  # no folder before
    m.add_todo({"title": "b", "folder": "Work"})
    assert m.move_todo_to_folder(a["id"], "Work")
    assert next(t for t in m.todo_tasks if t["id"] == a["id"])["folder"] == "Work"
    assert m.move_todo_to_folder(a["id"], "New one") and "New one" in m.todo_folders
    assert m.move_todo_to_folder(a["id"], "")
    assert next(t for t in m.todo_tasks if t["id"] == a["id"])["folder"] == ""
    assert m.move_todo_to_folder(9999, "Work") is None
    assert next(t for t in BudgetDataManager(base_dir=str(tmp_path)).todo_tasks if t["id"] == a["id"])["folder"] == ""


def _titles(m):
    return [t["title"] for t in m._todo_display_order()]


def test_rearrange_tasks_without_folders(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    ids = {n: m.add_todo({"title": n})["id"] for n in ("a", "b", "c", "d")}
    start = _titles(m)  # newest first: d c b a
    assert start == ["d", "c", "b", "a"]
    assert m.place_todo(ids["d"], ids["b"])  # moving down: lands after the target
    assert _titles(m) == ["c", "b", "d", "a"]
    assert m.place_todo(ids["a"], ids["c"])  # moving up: lands before the target
    assert _titles(m) == ["a", "c", "b", "d"]
    m.add_todo({"title": "new"})  # tasks added later stay on top
    assert _titles(m) == ["new", "a", "c", "b", "d"]
    assert _titles(BudgetDataManager(base_dir=str(tmp_path))) == ["new", "a", "c", "b", "d"]
    assert m.place_todo(ids["a"], ids["a"]) is None and m.place_todo(ids["a"], 9999) is None


def test_rearrange_tasks_between_and_inside_folders(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    ids = {}
    for n, f in (("h1", "Home"), ("h2", "Home"), ("w1", "Work"), ("loose", "")):
        ids[n] = m.add_todo({"title": n, "folder": f})["id"]
    assert m.place_todo(ids["h2"], ids["h1"])  # inside a folder
    home = dict(m.todo_folder_buckets(m.todo_sections()[0]))["Home"]
    assert [t["title"] for t in home] == ["h1", "h2"]
    assert m.place_todo(ids["loose"], ids["h2"])  # onto a task in another folder: joins it, takes its place
    home = dict(m.todo_folder_buckets(m.todo_sections()[0]))["Home"]
    assert [t["title"] for t in home] == ["h1", "loose", "h2"]
    assert m.move_todo_to_folder(ids["h1"], "Work")  # onto a header: end of that folder
    work = dict(m.todo_folder_buckets(m.todo_sections()[0]))["Work"]
    assert [t["title"] for t in work] == ["w1", "h1"]


def test_drop_side_matches_where_task_lands(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    ids = {n: m.add_todo({"title": n, "folder": f})["id"] for n, f in (("a", "Home"), ("b", "Home"), ("w", "Work"))}
    order = _titles(m)  # Home: b a, then Work: w
    assert order == ["b", "a", "w"]
    assert m.todo_drop_side(ids["b"], ids["a"]) == "after"  # down, same folder
    assert m.todo_drop_side(ids["a"], ids["b"]) == "before"  # up
    assert m.todo_drop_side(ids["b"], ids["w"]) == "before"  # into another folder
    assert m.todo_drop_side(ids["a"], ids["a"]) is None
    m.place_todo(ids["b"], ids["w"])
    assert _titles(m) == ["a", "b", "w"] and next(t for t in m.todo_tasks if t["id"] == ids["b"])["folder"] == "Work"


def test_auto_scroll_glides_to_the_end_and_stops_there():
    from ui_kit import glide_plan
    assert glide_plan(500, [100, 0, 1100]) == (1100, 2000)  # 1000 px at 500 px/s
    assert glide_plan(-250, [100, 0, 1100]) == (0, 400)
    assert glide_plan(500, [1100, 0, 1100]) is None and glide_plan(-500, [0, 0, 1100]) is None
    assert glide_plan(500)[0] == -1 and glide_plan(-500)[0] == 0  # range not known yet
    assert glide_plan(0, [0, 0, 10]) is None


def test_dragging_across_calendar_days_picks_them_in_order():
    import flet as ft
    from ui_kit import DayRange

    class Page:
        def update(self, *controls):
            pass

    picked = []
    p = {"primary": "#4F46E5"}
    rng = DayRange(Page(), p, lambda a, b: picked.append((a, b)))
    days = ["2026-12-%02d" % d for d in range(1, 8)]
    cells = {d: ft.Container(bgcolor="#FFFFFF") for d in days}
    for d in days:
        rng.wrap(d, cells[d])
    rng._start("2026-12-06")
    rng._over("2026-12-03")  # dragged backwards
    assert rng.lit == set(days[2:6])
    assert cells["2026-12-04"].bgcolor != "#FFFFFF" and cells["2026-12-02"].bgcolor == "#FFFFFF"
    rng._drop("2026-12-03")
    assert picked == [("2026-12-03", "2026-12-06")]
    assert not rng.lit and all(c.bgcolor == "#FFFFFF" for c in cells.values())

def test_salary_for_one_period_only_or_from_now_on(tmp_path):
    from budget_data_manager import BudgetDataManager

    m = BudgetDataManager(base_dir=str(tmp_path))
    m.skip_onboarding()
    m.set_salary(2400)
    m.is_initial_period = False
    m.set_salary(2650, remember=False)  # a bonus month
    assert (m.salary, m.default_salary) == (2650, 2400)
    m.set_salary(2650)  # the same amount, now kept for the periods to come
    assert m.default_salary == 2650

def test_default_salary_leaves_a_corrected_period_alone(tmp_path):
    from budget_data_manager import BudgetDataManager

    m = BudgetDataManager(base_dir=str(tmp_path))
    m.skip_onboarding()
    m.is_initial_period = False
    m.set_salary(2400)
    m.set_default_salary(2500)  # the period still had the old default: it follows
    assert (m.salary, m.default_salary) == (2500, 2500)
    m.set_salary(2700, remember=False)  # corrected for this period alone
    m.set_default_salary(2600)
    assert (m.salary, m.default_salary) == (2700, 2600)
    m.is_initial_period = True  # the first period's money is a starting balance, not a salary
    m.salary = 650
    m.set_default_salary(2800)
    assert (m.salary, m.default_salary) == (650, 2800)

def test_bars_stop_at_the_month_edge():
    from datetime import date, timedelta
    from calendar_spans import week_lanes

    week = [date(2026, 12, 28) + timedelta(days=n) for n in range(7)]  # Mon 28 Dec .. Sun 3 Jan
    trip = {"id": 1, "title": "Trip", "start_date": "2026-12-30", "due_date": "2027-01-02"}
    (seg,), _ = (lambda r: (r[0][0], r[1]))(week_lanes([trip], week, 3, month=12))
    assert (seg.first, seg.last, seg.from_before, seg.goes_on) == (2, 3, False, True)  # Wed-Thu only
    (seg,), _ = (lambda r: (r[0][0], r[1]))(week_lanes([trip], week, 3, month=1))
    assert (seg.first, seg.last, seg.from_before, seg.goes_on) == (4, 5, True, False)  # Fri-Sat only