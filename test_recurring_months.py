from datetime import date

from budget_data_manager import billing_date_for_month, is_recurring_bill_active

BILL = {"start_date": "2026-01-28", "end_date": "", "months": [12, 6]}


def active(start, end, bill=BILL):
    return is_recurring_bill_active(bill, "2026-12", start, end)


def test_only_periods_holding_a_due_date_in_a_picked_month():
    assert not active(date(2026, 12, 7), date(2026, 12, 24))  # the 28th is in the next period
    assert active(date(2026, 12, 25), date(2027, 1, 24))
    assert not active(date(2027, 1, 25), date(2027, 2, 24))
    assert billing_date_for_month(BILL["start_date"], "2026-12", date(2026, 12, 25), date(2027, 1, 24), [6, 12]) == "2026-12-28"


def test_no_months_means_every_period_and_end_date_still_applies():
    assert active(date(2027, 2, 1), date(2027, 2, 28), {**BILL, "months": []})
    assert not active(date(2027, 6, 1), date(2027, 6, 30), {**BILL, "end_date": "2027-01-01"})
