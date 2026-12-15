"""Several users on one device, and a salary that arrived before its payday."""
from datetime import date

import profiles
from budget_data_manager import BudgetDataManager, early_salary_date, first_next_payday, format_period_label


def test_early_salary_moves_the_first_period_to_the_following_payday():
    today = date(2026, 12, 8)
    assert early_salary_date(today, 10) == date(2026, 12, 10)
    assert first_next_payday(today, 10, False) == date(2026, 12, 10)
    assert first_next_payday(today, 10, True) == date(2027, 1, 10)
    assert first_next_payday(date(2026, 12, 28), 1, True) == date(2027, 2, 1)


def test_far_off_payday_cannot_have_arrived():
    assert early_salary_date(date(2026, 12, 12), 10) is None
    assert first_next_payday(date(2026, 12, 12), 10, True) == date(2027, 1, 10)


def test_onboarding_with_early_salary_survives_a_restart(tmp_path):
    day = (date.today().day + 2 - 1) % 28 + 1
    mgr = BudgetDataManager(base_dir=str(tmp_path))
    _, end, nxt = mgr.complete_onboarding(1500, monthly_salary=2000, salary_day=day, salary_received=True)
    assert (nxt - date.today()).days > 20
    again = BudgetDataManager(base_dir=str(tmp_path))
    assert again.planned_next_payday == nxt.isoformat() and again.salary == 1500


def test_each_user_has_their_own_data_and_the_first_stays_in_place(tmp_path):
    root = str(tmp_path)
    first = BudgetDataManager(base_dir=profiles.data_dir(root))
    first.complete_onboarding(500)
    assert profiles.data_dir(root) == root

    other = profiles.add(root, "  Mari   Maasikas ", "et")
    folder = profiles.data_dir(root)
    assert folder != root
    second = BudgetDataManager(base_dir=folder)
    assert not second.onboarding_completed and second.language == "et" and second.salary == 0
    assert [u["name"] for u in profiles.users(root)] == ["", "Mari Maasikas"]

    assert not profiles.remove(root, other)  # active
    profiles.switch(root, profiles.MAIN)
    assert BudgetDataManager(base_dir=profiles.data_dir(root)).salary == 500
    assert not profiles.remove(root, profiles.MAIN)
    assert profiles.remove(root, other)
    assert (tmp_path / "profiles" / ("removed-" + other) / "budget_config.json").exists()
    assert len(profiles.users(root)) == 1


def test_damaged_user_list_falls_back_to_the_first_user(tmp_path):
    (tmp_path / "profiles.json").write_text("{nonsense", encoding="utf-8")
    assert profiles.data_dir(str(tmp_path)) == str(tmp_path)


def test_periods_are_always_shown_as_dates():
    year = date.today().year
    assert format_period_label(date(year, 12, 1), date(year, 12, 31), compact=True) == "Dec 1 \u2013 Dec 31"
    old = format_period_label(date(year - 2, 12, 1), date(year - 2, 12, 31), compact=True)
    assert old == f"Dec 1 \u2013 Dec 31 {year - 2}"


def test_each_user_gets_a_colour_of_their_own_that_can_be_changed(tmp_path):
    root = str(tmp_path)
    assert profiles.load(root)["users"][0]["color"] == profiles.COLORS[0]  # the first user, before anyone is added
    second = profiles.add(root, "Anna")
    third = profiles.add(root, "Ben", color="#DB2777")
    colors = {u["id"]: u["color"] for u in profiles.load(root)["users"]}
    assert len(set(colors.values())) == 3 and colors[third] == "#DB2777" and colors[second] in profiles.COLORS
    profiles.rename(root, second, "Anna K", "#16A34A")
    assert {u["id"]: u["color"] for u in profiles.load(root)["users"]}[second] == "#16A34A"
    profiles.rename(root, second, "Anna", "not a colour")  # only the listed colours are taken
    assert {u["id"]: u["color"] for u in profiles.load(root)["users"]}[second] == "#16A34A"


def test_the_user_button_shows_the_name_on_pc_and_only_the_colour_on_the_phone(tmp_path):
    import flet as ft
    import users_ui
    root = str(tmp_path)
    profiles.add(root, "Anna", color="#9333EA")
    page = type("P", (), {"_budget_root": root})()
    palette = {"text": "#000000", "muted": "#777777", "primary_text": "#000000"}
    walk = lambda c: [c, *[x for k in getattr(c, "controls", []) or [] for x in walk(k)], *(walk(c.content) if getattr(c, "content", None) is not None and not isinstance(c.content, str) else [])]
    pc = users_ui.bar_button(page, palette, lambda k, **kw: k, color="#777777")
    phone = users_ui.bar_button(page, palette, lambda k, **kw: k, color="#000000", show_name=False)
    assert [c.value for c in walk(pc) if isinstance(c, ft.Text)] == ["Anna"]
    assert [c for c in walk(phone) if isinstance(c, ft.Text)] == []
    assert [c.color for c in walk(phone) if isinstance(c, ft.Icon)] == ["#9333EA"]
