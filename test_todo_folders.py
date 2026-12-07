from budget_data_manager import BudgetDataManager
from ui_kit import with_emoji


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
