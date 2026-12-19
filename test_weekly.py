from datetime import date, timedelta

import budget_data_manager as bdm


def _manager(tmp_path, start, end, salary=2100.0):
    m = bdm.BudgetDataManager(base_dir=str(tmp_path))
    m.salary = salary
    m.period_start, m.period_end = start, end
    m.entries = []
    return m


def _monday(day):
    return day - timedelta(days=day.weekday())


def test_a_full_week_gets_its_share_of_what_was_left_at_its_start(tmp_path):
    monday = _monday(date.today())
    m = _manager(tmp_path, monday - timedelta(days=7), monday + timedelta(days=13))  # three weeks
    m.add_entry({"description": "Shoes", "price": 50.0, "category": "Shopping", "necessity": "Unnecessary", "date": date.today().isoformat()})
    week = m.calculate_daily_budget()["week"]
    assert (week["start"], week["end"], week["days"]) == (monday, monday + timedelta(days=6), 7)
    assert round(week["budget"], 2) == 1050.0  # 2100 over the 14 days left on Monday, for 7 of them
    assert round(week["spent"], 2) == 50.0 and round(week["left"], 2) == 1000.0


def test_a_period_that_starts_mid_week_has_a_short_first_week(tmp_path):
    today = date.today()
    sunday = _monday(today) + timedelta(days=6)
    m = _manager(tmp_path, today, today + timedelta(days=20), salary=2100.0)
    week = m.calculate_daily_budget()["week"]
    days = (sunday - today).days + 1
    assert week["start"] == today and week["end"] == sunday and week["days"] == days
    assert round(week["budget"], 2) == round(2100.0 / 21 * days, 2)  # exactly its days at the daily rate


def test_weeks_over_counts_weeks_that_went_past_their_share(tmp_path):
    monday = _monday(date.today())
    m = _manager(tmp_path, monday - timedelta(days=7), monday + timedelta(days=13))
    m.add_entry({"description": "TV", "price": 1500.0, "category": "Shopping", "necessity": "Unnecessary",
                 "date": (monday - timedelta(days=5)).isoformat()})  # last week's share was 700
    assert m.calculate_daily_budget()["weeks_over"] == 1


def test_the_spend_mode_is_kept(tmp_path):
    m = _manager(tmp_path, date.today(), date.today() + timedelta(days=5))
    assert m.spend_mode == "daily"
    m.set_spend_mode("weekly")
    assert bdm.BudgetDataManager(base_dir=str(tmp_path)).spend_mode == "weekly"
    m.set_spend_mode("nonsense")
    assert m.spend_mode == "daily"
