import tempfile
from datetime import date, timedelta

from budget_data_manager import BudgetDataManager, compute_balance_curve


def test_balance_curve_matches_kpi_and_marks_today():
    start, end = date(2026, 12, 1), date(2026, 12, 10)
    entries = [
        {"date": "2026-12-01", "price": 100.0},
        {"date": "2026-12-05", "price": 30.5},
        {"date": "2026-12-09", "price": 50.0},   # planned (after "today")
        {"date": "2025-01-01", "price": 10.0},   # before the period -> clamped to day 1
        {"date": "bad", "price": 5.0},           # unparsable -> day 1
    ]
    extra = [{"date": "2026-12-03", "amount": 20.0}]
    c = compute_balance_curve(start, end, 1000.0, entries, extra, today=date(2026, 12, 6))
    assert len(c["balances"]) == 10 and c["today_index"] == 5 and c["solid_until"] == 5
    assert c["balances"][0] == 885.0            # 1000 - 100 - 10 - 5
    assert c["balances"][2] == 905.0            # + extra income on day 3
    assert c["end"] == 1000 + 20 - (100 + 30.5 + 50 + 10 + 5) == 824.5
    assert c["low"] == 824.5 and c["low_date"] == "2026-12-09"  # first day the minimum is reached


def test_balance_curve_past_and_future_periods():
    past = compute_balance_curve(date(2026, 1, 1), date(2026, 1, 5), 10.0, [], None, today=date(2026, 3, 1))
    assert past["today_index"] is None and past["solid_until"] == 4
    future = compute_balance_curve(date(2026, 5, 1), date(2026, 5, 5), 10.0, [], None, today=date(2026, 3, 1))
    assert future["today_index"] is None and future["solid_until"] == 0


def test_manager_curve_end_equals_remaining_salary():
    with tempfile.TemporaryDirectory() as d:
        m = BudgetDataManager(base_dir=d)
        m.salary, m.carryover, m.entries = 2000.0, 100.0, []
        m.add_entry({"date": date.today().isoformat(), "description": "x", "price": 75.0})
        m.add_entry({"date": (date.today() + timedelta(days=2)).isoformat(), "description": "y", "price": 25.0})
        curve = m.balance_curve()
        assert curve["end"] == round(m.compute_summary()["remaining_salary"], 2)


def _daily_manager(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    m.skip_onboarding()
    m.set_salary(3000)
    return m


def test_todays_share_drops_with_purchases_but_the_starting_share_does_not(tmp_path):
    m = _daily_manager(tmp_path)
    before = m.calculate_daily_budget()
    assert before["spent_today"] == 0 and abs(before["daily_start"] - before["daily_budget"]) < 0.01
    m.add_entry({"description": "Lunch", "price": 12.0, "category": "Food", "necessity": "Essential"})
    m.add_entry({"description": "Bus", "price": 3.5, "category": "Transport", "necessity": "Essential"})
    after = m.calculate_daily_budget()
    assert after["spent_today"] == 15.5
    assert after["daily_budget"] < before["daily_budget"]
    assert abs(after["daily_start"] - before["daily_start"]) < 0.01  # today's share as it was this morning


def test_bills_and_other_days_do_not_count_as_spent_today(tmp_path):
    m = _daily_manager(tmp_path)
    m.add_entry({"description": "Rent", "price": 600.0, "category": "Home", "type": "Monthly Bill"})
    m.add_entry({"description": "Old", "price": 40.0, "category": "Food", "date": (date.today() - timedelta(days=1)).isoformat()})
    assert m.calculate_daily_budget()["spent_today"] == 0


def test_daily_card_leads_with_what_is_left_today_once_something_was_bought():
    from ui_kit import daily_today_view

    def t(key, **kw):
        return key + str(kw)

    assert daily_today_view({"spent_today": 0, "daily_start": 30.0, "daily_budget": 30.0}, "€", t) is None
    assert daily_today_view({"spent_today": 5, "daily_start": None, "daily_budget": 0}, "€", t) is None
    assert daily_today_view({"spent_today": 5, "daily_start": 0, "daily_budget": 0}, "€", t) is None
    view = daily_today_view({"spent_today": 12, "daily_start": 30.0, "daily_budget": 28.8}, "€", t)
    assert view["left"] == 18.0 and not view["over"] and view["note"] == ""
    assert view["title"].startswith("kpi_left_today_title") and "28.80" in view["small"]
    view = daily_today_view({"spent_today": 34, "daily_start": 30.0, "daily_budget": 26.0}, "€", t)
    assert view["left"] == 0.0 and view["over"] and "4.00" in view["note"]


def test_day_cue_only_between_days_of_a_list_sorted_by_date():
    from ui_kit import day_changes

    assert not day_changes(None, "2026-12-11", "Newest Date")
    assert not day_changes("2026-12-11", "2026-12-11", "Newest Date")
    assert day_changes("2026-12-11", "2026-12-10", "Newest Date")
    assert day_changes("2026-12-10T09:00", "2026-12-11", "Oldest Date")
    assert not day_changes("2026-12-11", "2026-12-10", "Highest Price")



def test_days_over_are_counted_from_the_purchases_of_the_period(tmp_path):
    m = _daily_manager(tmp_path)
    assert m.calculate_daily_budget()["days_over"] == 0
    today = date.today().isoformat()
    m.add_entry({"description": "Small", "price": 1.0, "category": "Food", "date": today})
    assert m.calculate_daily_budget()["days_over"] == 0
    start = m.calculate_daily_budget()["daily_start"]
    m.add_entry({"description": "Big", "price": start + 5, "category": "Food", "date": today})
    assert m.calculate_daily_budget()["days_over"] == 1
    assert m.calculate_daily_budget()["over_days"] == {today}
    m.add_entry({"description": "Bill", "price": 10.0, "category": "Home", "type": "Monthly Bill", "date": today})
    assert m.calculate_daily_budget()["days_over"] == 1
    if date.today() > m.period_start:  # an earlier day counts on its own
        big = m.calculate_daily_budget()["remaining"] / 2
        m.add_entry({"description": "Early", "price": big, "category": "Food",
                     "date": (date.today() - timedelta(days=1)).isoformat()})
        assert m.calculate_daily_budget()["days_over"] >= 1
