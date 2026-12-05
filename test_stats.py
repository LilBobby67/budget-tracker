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
