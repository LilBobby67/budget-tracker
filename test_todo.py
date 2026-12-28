import tempfile
from datetime import date, datetime, timedelta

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
    t = m.add_todo({"title": "Call bank", "amount": 0, "pay_mode": "ignored"})
    assert t["pay_mode"] == TODO_PAY_NONE and t["amount"] == 0
    r = m.toggle_todo(t["id"])
    assert r["done"] and r["charged"] == 0 and spent(m) == 0
    assert m.toggle_todo(t["id"])["done"] is False


def test_spend_on_completion_charges_once_and_refunds(dm):
    m, _ = dm
    t = m.add_todo({"title": "Fix bike", "amount": 40, "pay_mode": "ignored"})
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
    t = m.add_todo({"title": "Pay Anna back", "amount": 120, "due_date": due})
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
    m.add_todo({"title": "Tax", "amount": 300, "due_date": far})
    assert spent(m) == 0
    assert m.todo_pending_total() == 300


def test_scheduled_requires_valid_date(dm):
    m, _ = dm
    with pytest.raises(ValueError):
        m.add_todo({"title": "x", "amount": 5, "due_date": "nope"})
    with pytest.raises(ValueError):
        m.add_todo({"title": "  ", "amount": 0})


def test_edit_switch_mode_and_delete(dm):
    m, _ = dm
    t = m.add_todo({"title": "Debt", "amount": 50, "due_date": date.today().isoformat()})
    assert spent(m) == 50
    m.update_todo(t["id"], {"title": "Debt 2", "amount": 70, "due_date": date.today().isoformat()})
    assert spent(m) == 70 and len(m.recurring_bills) == 1
    m.update_todo(t["id"], {"title": "Debt 2", "amount": 70})  # clearing the due date -> spend on completion
    assert spent(m) == 0 and m.recurring_bills == [] and m.todo_tasks[0]["bill_id"] is None
    m.update_todo(t["id"], {"title": "Debt 2", "amount": 70, "due_date": date.today().isoformat()})
    m.delete_todo(t["id"])
    assert m.todo_tasks == [] and m.recurring_bills == [] and spent(m) == 0


def test_persistence_and_sections(dm):
    m, d = dm
    a = m.add_todo({"title": "a"})
    m.add_todo({"title": "b", "amount": 10, "due_date": date.today().isoformat()})
    m.toggle_todo(a["id"])
    m2 = BudgetDataManager(base_dir=d)
    assert [t["title"] for t in m2.todo_tasks] == ["b", "a"]
    open_t, done_t = m2.todo_sections()
    assert [t["title"] for t in open_t] == ["b"] and [t["title"] for t in done_t] == ["a"]
    assert m2.visible_recurring_bills == []


def test_due_date_on_plain_and_spend_tasks_and_calendar_lookup(dm):
    m, _ = dm
    d1 = date.today().isoformat()
    d2 = (date.today() + timedelta(days=40)).isoformat()
    a = m.add_todo({"title": "Renew passport", "due_date": d1})
    b = m.add_todo({"title": "Buy gift", "amount": 25, "due_date": d2})
    m.add_todo({"title": "no date"})
    assert a["due_date"] == d1 and a["pay_mode"] == TODO_PAY_NONE and a["bill_id"] is None
    assert b["due_date"] == d2 and b["pay_mode"] == TODO_PAY_SCHEDULED and b["bill_id"] is not None  # amount + date = dated payment
    by = m.todo_tasks_by_date()
    assert sorted(by) == sorted([d1, d2]) and by[d1][0]["title"] == "Renew passport"
    with pytest.raises(ValueError):
        m.add_todo({"title": "bad", "due_date": "31/12"})
    # overdue + editing the date on a completed plain task
    old = (date.today() - timedelta(days=2)).isoformat()
    c = m.add_todo({"title": "old", "due_date": old})
    assert m.is_todo_overdue(c)
    m.toggle_todo(c["id"])
    assert not m.is_todo_overdue(c)
    m.update_todo(c["id"], {"title": "old", "due_date": d2})
    assert m.todo_tasks_by_date()[d2][-1]["title"] == "old" or c in m.todo_tasks_by_date()[d2]


def test_scheduled_entries_are_tagged_for_upcoming_dues(dm):
    m, _ = dm
    t = m.add_todo({"title": "Loan", "amount": 90, "due_date": date.today().isoformat()})
    e = [e for e in m.entries if e.get("recurring_id") == t["bill_id"]][0]
    assert e["todo_id"] == t["id"]
    m.toggle_todo(t["id"])
    assert m.entries[0]["paid"] is True and m.entries[0]["todo_id"] == t["id"]


def test_mode_is_derived_from_due_date_and_old_tasks_migrate(dm):
    m, d = dm
    t = m.add_todo({"title": "x", "amount": 10})
    assert t["pay_mode"] == TODO_PAY_ON_COMPLETE
    m.update_todo(t["id"], {"title": "x", "amount": 10, "due_date": date.today().isoformat()})
    assert t["pay_mode"] == TODO_PAY_SCHEDULED and t["bill_id"] is not None
    m.update_todo(t["id"], {"title": "x", "amount": 10, "due_date": ""})
    assert t["pay_mode"] == TODO_PAY_ON_COMPLETE and t["bill_id"] is None and m.recurring_bills == []
    # a v1.2-style open task (amount + deadline but 'on_complete') is migrated when loaded
    t["due_date"] = date.today().isoformat()
    m.save_config()
    m2 = BudgetDataManager(base_dir=d)
    t2 = m2.todo_tasks[0]
    assert t2["pay_mode"] == TODO_PAY_SCHEDULED and t2["bill_id"] is not None


def test_subtasks_are_ticked_on_their_own_and_travel_with_the_task(dm):
    m, d = dm
    task = m.add_todo({"title": "Soup", "amount": 5, "subtasks": [
        {"title": "Beans", "price": 3}, {"title": "  "}, {"title": "Salt", "price": 2}]})
    beans, salt = task["subtasks"]
    assert (beans["title"], beans["done"], salt["id"] != beans["id"]) == ("Beans", False, True)

    m.toggle_subtask(task["id"], beans["id"])
    m.toggle_subtask(task["id"], salt["id"])
    assert not m.todo_tasks[0]["done"] and spent(m) == 0  # all ticked is still not the task done
    m.toggle_subtask(task["id"], salt["id"])
    m.toggle_todo(task["id"])  # the task can be done with a child still open
    assert m.todo_tasks[0]["done"] and spent(m) == 5
    assert [x["done"] for x in BudgetDataManager(base_dir=d).todo_tasks[0]["subtasks"]] == [True, False]


def test_removing_a_priced_subtask_lowers_the_total(dm):
    m, _ = dm
    task = m.add_todo({"title": "Soup", "amount": 5, "category": "Food",
                       "subtasks": [{"title": "Beans", "price": 3}, {"title": "Salt", "price": 2}]})
    m.update_todo(task["id"], {**task, "subtasks": task["subtasks"][:1]})
    assert m.todo_tasks[0]["amount"] == 3
    m.toggle_todo(task["id"])
    assert (spent(m), m.entries[0]["category"]) == (3, "Food")


def test_a_purchase_counted_inside_a_bigger_one_is_not_subtracted_twice(dm):
    m, d = dm
    shop = m.add_entry({"description": "Grocery", "price": 50})
    soup = m.add_entry({"description": "Soup", "price": 8, "category": "Food"})
    huge = m.add_entry({"description": "Fridge", "price": 400})
    assert [e["id"] for e in m.link_candidates(soup["id"])[1]] == [huge["id"], shop["id"]]
    assert not m.link_entry(huge["id"], shop["id"])  # does not fit inside
    assert m.link_entry(soup["id"], shop["id"]) and spent(m) == 450
    assert not m.link_entry(shop["id"], soup["id"])

    m.update_entry(soup["id"], {"price": 9})  # editing keeps it linked
    assert spent(m) == 450 and m.linked_children(shop)[0]["linked_price"] == 9
    again = BudgetDataManager(base_dir=d)
    assert [e["description"] for e in again.linked_children(next(e for e in again.entries if e["id"] == shop["id"]))] == ["Soup"]

    m.delete_entry(shop["id"])  # the bigger one is gone: the small one counts again
    assert spent(m) == 409
    m.add_entry({"description": "Grocery", "price": 50})
    big = m.entries[0]
    soup_now = next(e for e in m.entries if e["id"] == soup["id"])
    assert m.link_entry(soup_now["id"], big["id"]) and m.unlink_entry(soup_now["id"]) and spent(m) == 459


def test_subtask_editor_keeps_what_is_typed(monkeypatch):
    import flet as ft

    from ui_kit import SubtaskEditor

    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    draft = {"items": [{"id": 1, "title": "Beans", "done": True}], "new": ""}
    editor = SubtaskEditor({"muted": "#000000", "primary": "#000000"}, draft, add_label="Add", field=ft.TextField)
    new = editor.control.controls[-1].controls[0]
    new.value = "Salt"
    new.on_change(ft.ControlEvent(name="change", control=new, data="Salt"))
    assert [x["title"] for x in editor.values()] == ["Beans", "Salt"]  # saved even without pressing +
    new.on_submit(None)
    assert [x["title"] for x in draft["items"]] == ["Beans", "Salt"] and draft["new"] == ""
    editor.control.controls[0].controls[1].on_click(None)
    assert [x["title"] for x in editor.values()] == ["Salt"]


def test_link_popup_shows_five_newest_and_can_be_searched(dm, monkeypatch):
    import flet as ft

    from ui_kit import link_dialog

    m, _ = dm
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    small = m.add_entry({"description": "Soup", "price": 1, "date": "2026-01-01"})
    for day in range(1, 9):
        m.add_entry({"description": f"Shop {day}", "price": 50, "date": f"2026-01-{day:02d}"})
    shown: list = []

    class Page:
        show_dialog = staticmethod(shown.append)

        def pop_dialog(self):
            shown.pop()

    colours = dict.fromkeys(("primary_text", "danger_text", "primary", "text", "muted", "surface", "border", "danger"), "#000000")
    link_dialog(Page(), m, small["id"], p=colours, t=lambda key, **kw: f"{key} {kw.get('n', '')}".strip(),
                money=str, when=str, amount=lambda e: e["price"], on_changed=lambda: None)
    _top, search, body = shown[0].content.content.controls

    def names():
        return [c.content.controls[0].controls[0].value for c in body.controls
                if isinstance(c, ft.Container) and isinstance(c.content, ft.Row)]

    assert names() == [f"Shop {day}" for day in (8, 7, 6, 5, 4)]
    more = next(c for c in body.controls if isinstance(c, ft.TextButton))
    assert more.content.value == "link_more 3"
    more.on_click(None)
    assert len(names()) == 8
    search.value = "shop 2"
    search.on_change(ft.ControlEvent(name="change", control=search, data="shop 2"))
    assert names() == ["Shop 2"]


def test_snoozing_a_reminder_leaves_the_task_and_its_money_alone(dm):
    import reminders

    m, _ = dm
    due = date.today().isoformat()
    task = m.add_todo({"title": "Pay rent", "amount": 40, "due_date": due})
    before = (task["amount"], task["pay_mode"], task["due_date"])
    assert [x["title"] for x in reminders.due_now(m, datetime.now())] == ["Pay rent"]
    assert m.snooze_todo(task["id"], (date.today() + timedelta(days=1)).isoformat(), "09:00")
    task = m.todo_tasks[0]
    assert (task["amount"], task["pay_mode"], task["due_date"]) == before and not task["done"]
    assert reminders.due_now(m, datetime.now()) == []


@pytest.mark.parametrize("label", ["rem_done", "rem_tomorrow", "rem_open"])
def test_reminder_popup_buttons(dm, label):
    import flet as ft

    import reminders

    m, _ = dm
    task = m.add_todo({"title": "Call", "due_date": date.today().isoformat()})
    shown, closed, called = [], [], []
    page = type("Page", (), {
        "show_dialog": lambda self, d: shown.append(d),
        "pop_dialog": lambda self: closed.append(True),
        "update": lambda self: None,
    })()
    actions = reminders.Actions(done=lambda i: called.append(("done", i)), open=lambda i: called.append(("open", i)),
                                changed=lambda: called.append(("changed", None)))
    reminders.show_due(page, m, lambda key, **kw: key, actions)
    row = shown[0].content.controls[0]
    button = next(b for b in row.controls[-1].controls if isinstance(b.content, ft.Text) and b.content.value == label)
    button.on_click(None)
    assert closed == [True]  # it was the only one, so the popup is gone
    expected = {"rem_done": "done", "rem_tomorrow": "changed", "rem_open": "open"}[label]
    assert [name for name, _ in called] == [expected]
    if label == "rem_tomorrow":
        assert m.todo_tasks[0]["notify_date"] == (date.today() + timedelta(days=1)).isoformat()
    assert task["id"] == m.todo_tasks[0]["id"]


def test_on_the_phone_enter_goes_to_the_next_empty_subtask_box(monkeypatch):
    import asyncio

    import flet as ft

    from ui_kit import SubtaskEditor

    focused = []

    async def focus(self):
        focused.append(self)

    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    monkeypatch.setattr(ft.TextField, "focus", focus)
    added = []

    async def scroll():
        added.append(True)

    draft = {"items": [{"title": "Beans", "done": False}, {"title": "", "done": False}], "new": ""}
    editor = SubtaskEditor({"muted": "#000000", "primary": "#000000"}, draft, add_label="Add", field=ft.TextField,
                           keep_keyboard=True, added=scroll)
    fields = lambda: [row.controls[0] for row in editor.control.controls]
    first, empty, new = fields()
    assert all(f.text_input_action == ft.TextInputAction.UNSPECIFIED for f in fields())  # "done" closes the keyboard
    asyncio.run(first.on_submit(None))
    assert focused == [empty]
    asyncio.run(empty.on_submit(None))
    assert focused[-1] is new
    new.value = draft["new"] = "Salt"
    asyncio.run(new.on_submit(None))
    assert fields()[-1] is new and new.value == "" and added == [True]  # the same box, so the keyboard stays
    assert [f.value for f in fields()] == ["Beans", "", "Salt", ""]
