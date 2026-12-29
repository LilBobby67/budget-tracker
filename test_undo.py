from datetime import date

from budget_data_manager import BudgetDataManager
from nutrition_data import Nutrition


def manager(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    m.skip_onboarding()
    return m


def test_a_deleted_purchase_comes_back_and_later_changes_stay(tmp_path):
    m = manager(tmp_path)
    first = m.add_entry({"description": "Coffee", "price": 3, "category": "Food", "necessity": "Unnecessary"})
    before = m.undo_point()
    m.delete_entry(first["id"])
    after = m.undo_point()
    later = m.add_entry({"description": "Bus", "price": 2, "date": date.today().isoformat()})
    assert m.undo(before, after)
    assert {e["description"] for e in m.entries} == {"Coffee", "Bus"} and later["description"] == "Bus"
    assert {e["description"] for e in manager(tmp_path).entries} == {"Coffee", "Bus"}


def test_a_deleted_task_and_wish_come_back(tmp_path):
    m = manager(tmp_path)
    task = m.add_todo({"title": "Call"})
    m.add_wishlist_item({"description": "Bike", "price": 200})
    for delete, rows in ((lambda: m.delete_todo(task["id"]), lambda: m.todo_tasks),
                         (lambda: m.delete_wishlist_item(m.wishlist[0]["id"]), lambda: m.wishlist)):
        before = m.undo_point()
        delete()
        assert not rows()
        m.undo(before, m.undo_point())
        assert len(rows()) == 1


def test_history_remembers_the_newest_choice_for_a_name(tmp_path):
    m = manager(tmp_path)
    m.add_entry({"description": "Rimi", "price": 3, "category": "Other", "date": "2020-01-01"})
    m.add_entry({"description": "rimi ", "price": 4, "category": "Food", "necessity": "Essential"})
    assert m.history_hints()["rimi"] == ("Food", "Essential")


def test_a_deleted_food_entry_goes_back_to_its_place(tmp_path):
    food = Nutrition(str(tmp_path))
    basic = food.basic_foods("en")[0]
    for grams in (10, 20, 30):
        food.log_food("2026-01-05", "lunch", basic, grams)
    gone = dict(food.entries("2026-01-05")[1])
    food.delete_entry("2026-01-05", gone["id"])
    for _twice in range(2):
        food.restore_entry("2026-01-05", gone, 1)
    assert [e["grams"] for e in food.entries("2026-01-05")] == [10, 20, 30]
