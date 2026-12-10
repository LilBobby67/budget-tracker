import tempfile
from datetime import date

import pytest

from budget_data_manager import BudgetDataManager, recurring_bill_status

BILL = {"start_date": "2026-12-01", "end_date": "2027-12-31", "months": []}


def test_months_left_counts_only_unpaid_months():
    p = (date(2026, 12, 1), date(2026, 12, 31))
    assert "13 months" in recurring_bill_status(BILL, "2026-12", "en", *p)[0]
    assert "12 months" in recurring_bill_status(BILL, "2026-12", "en", *p, paid_now=True)[0]


def test_last_month_paid_reads_all_paid():
    last = {**BILL, "end_date": "2026-12-31"}
    p = (date(2026, 12, 1), date(2026, 12, 31))
    assert "1 month left" in recurring_bill_status(last, "2026-12", "en", *p)[0]
    assert "All paid" in recurring_bill_status(last, "2026-12", "en", *p, paid_now=True)[0]


@pytest.fixture
def dm():
    with tempfile.TemporaryDirectory() as d:
        m = BudgetDataManager(base_dir=d)
        m.entries = []
        yield m


def test_paid_bill_counts_on_the_day_it_was_paid(dm):
    today = date.today()
    dm.add_recurring_bill({"description": "Rent", "price": 500, "start_date": today.replace(day=1).isoformat()})
    entry = next(e for e in dm.entries if e.get("recurring_id") is not None)
    due = entry["date"]
    assert dm.spend_by_day() == {due: 500.0} and not dm.bill_entry_paid(entry["recurring_id"])
    dm.toggle_recurring_entry_paid(entry["id"])
    assert entry["paid_date"] == today.isoformat() and dm.bill_entry_paid(entry["recurring_id"])
    assert dm.spend_by_day() == {today.isoformat(): 500.0}
    dm.toggle_recurring_entry_paid(entry["id"])  # unpaid: back on its due date
    assert "paid_date" not in entry and dm.spend_by_day() == {due: 500.0}
