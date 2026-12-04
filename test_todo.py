import tempfile
from datetime import date, timedelta

import pytest

from budget_data_manager import (
    TODO_CATEGORY,
    TODO_PAY_NONE,
    TODO_PAY_ON_COMPLETE,
    TODO_PAY_SCHEDULED,
    BudgetDataManager,
)


@pytest.fixture
def dm():
    with tempfile.TemporaryDirectory() as d:
        m = BudgetDataManager(base_dir=d)
        m.entries = []
        yield m, d


def spent(m):
    return round(sum(e["price"] for e in m.entries), 2)


def test_plain_task_has_no_money_effect(dm):
    m, _ = dm
    t = m.add_todo({"title": "Call bank", "amount": 0, "pay_mode": TODO_PAY_ON_COMPLETE})
    assert t["pay_mode"] == TODO_PAY_NONE and t["amount"] == 0
    r = m.toggle_todo(t["id"])
    assert r["done"] and r["charged"] == 0 and spent(m) == 0
    assert m.toggle_todo(t["id"])["done"] is False


def test_spend_on_completion_charges_once_and_refunds(dm):
    m, _ = dm
    t = m.add_todo({"title": "Fix bike", "amount": 40, "pay_mode": TODO_PAY_ON_COMPLETE})
    assert spent(m) == 0  # nothing charged yet
    r = m.toggle_todo(t["id"])
    assert r["charged"] == 40 and spent(m) == 40
    assert m.entries[0]["category"] == TODO_CATEGORY
    r = m.toggle_todo(t["id"])  # re-open -> refund
    assert r["refunded"] == 40 and spent(m) == 0
    m.toggle_todo(t["id"])
    assert spent(m) == 40  # charged again, still only once


def test_scheduled_payment_becomes_one_time_bill_in_own_category(dm):
    m, _ = dm
    due = date.today().isoformat()
    t = m.add_todo({"title": "Pay Anna back", "amount": 120, "pay_mode": TODO_PAY_SCHEDULED, "due_date": due})
    assert t["bill_id"] is not None
    bill = m.recurring_bills[0]
    assert bill["todo_id"] == t["id"] and bill["start_date"] == bill["end_date"] == due
    assert m.visible_recurring_bills == []  # hidden from the Recurring tab
    e = [e for e in m.entries if e.get("recurring_id") == bill["id"]]
    assert len(e) == 1 and e[0]["category"] == TODO_CATEGORY and e[0]["price"] == 120 and e[0]["paid"] is False
    # completing marks it paid; entry is paid too
    m.toggle_todo(t["id"])
    assert m.entries[0]["paid"] is True and bill["paid"] is True
    # toggling paid from the transactions side keeps the task in step
    m.toggle_recurring_entry_paid(e[0]["id"])
    assert m.todo_tasks[0]["done"] is False


def test_future_scheduled_payment_not_in_this_month_until_due(dm):
    m, _ = dm
    far = (date.today() + timedelta(days=400)).isoformat()
    m.add_todo({"title": "Tax", "amount": 300, "pay_mode": TODO_PAY_SCHEDULED, "due_date": far})
    assert spent(m) == 0
    assert m.todo_pending_total() == 300


def test_scheduled_requires_valid_date(dm):
    m, _ = dm
    with pytest.raises(ValueError):
        m.add_todo({"title": "x", "amount": 5, "pay_mode": TODO_PAY_SCHEDULED, "due_date": "nope"})
    with pytest.raises(ValueError):
        m.add_todo({"title": "  ", "amount": 0})


def test_edit_switch_mode_and_delete(dm):
    m, _ = dm
    t = m.add_todo({"title": "Debt", "amount": 50, "pay_mode": TODO_PAY_SCHEDULED, "due_date": date.today().isoformat()})
    assert spent(m) == 50
    m.update_todo(t["id"], {"title": "Debt 2", "amount": 70, "pay_mode": TODO_PAY_SCHEDULED, "due_date": date.today().isoformat()})
    assert spent(m) == 70 and len(m.recurring_bills) == 1
    m.update_todo(t["id"], {"title": "Debt 2", "amount": 70, "pay_mode": TODO_PAY_ON_COMPLETE})
    assert spent(m) == 0 and m.recurring_bills == [] and m.todo_tasks[0]["bill_id"] is None
    m.update_todo(t["id"], {"title": "Debt 2", "amount": 70, "pay_mode": TODO_PAY_SCHEDULED, "due_date": date.today().isoformat()})
    m.delete_todo(t["id"])
    assert m.todo_tasks == [] and m.recurring_bills == [] and spent(m) == 0


def test_persistence_and_sections(dm):
    m, d = dm
    a = m.add_todo({"title": "a"})
    b = m.add_todo({"title": "b", "amount": 10, "pay_mode": TODO_PAY_SCHEDULED, "due_date": date.today().isoformat()})
    m.toggle_todo(a["id"])
    m2 = BudgetDataManager(base_dir=d)
    assert [t["title"] for t in m2.todo_tasks] == ["b", "a"]
    open_t, done_t = m2.todo_sections()
    assert [t["title"] for t in open_t] == ["b"] and [t["title"] for t in done_t] == ["a"]
    assert m2.visible_recurring_bills == []
