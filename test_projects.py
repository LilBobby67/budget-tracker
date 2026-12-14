"""Projects: a label on purchases that gathers them from every period."""
import json
import os
from datetime import date, timedelta

import flet as ft

import sync_merge
from budget_data_manager import BudgetDataManager
from projects_ui import build_project_chips, build_project_list, build_project_view, project_tag


class _Palette(dict):
    def __missing__(self, key):
        return "#808080"


class _Handle:
    def __init__(self, label, value):
        self.control, self.value = ft.Text(label), value


_date_field = _Handle


def _t(key, **kw):
    return key + (str(sorted(kw.items())) if kw else "")


def _past_period(m, entries):
    """A saved earlier period holding ``entries`` (copied from the open one)."""
    src = m.get_month_file_path(m.current_month)
    with open(src, "r", encoding="utf-8") as fh:
        raw = fh.read()
    data = json.loads(raw)
    doc = data.get("data", data) if isinstance(data, dict) and "data" in data else data
    doc["month"] = "2020-01"
    doc["period_start"], doc["period_end"] = "2020-01-01", "2020-01-31"
    doc["entries"] = entries
    path = m.get_month_file_path("2020-01")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(data if doc is data else {**data, "data": doc}))
    return path


def test_project_is_added_once_and_starts_switched_off(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    trip = m.add_project("  Trip   to Rome ")
    assert trip["name"] == "Trip to Rome" and trip["active"] is False
    assert m.add_project("trip to rome")["id"] == trip["id"]  # same name: same project
    assert m.add_project("   ") is None
    assert BudgetDataManager(base_dir=str(tmp_path)).projects == m.projects


def test_only_a_switched_on_project_inside_its_dates_is_the_default(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    trip = m.add_project("Trip")
    assert m.default_project_id() is None  # booking early must not catch every purchase
    m.update_project(trip["id"], active=True)
    assert m.default_project_id() == trip["id"]
    today = date.today()
    m.update_project(trip["id"], start=(today + timedelta(days=30)).isoformat())
    assert m.default_project_id() is None  # not started yet
    m.update_project(trip["id"], start=(today - timedelta(days=3)).isoformat(), end=(today - timedelta(days=1)).isoformat())
    assert m.default_project_id() is None  # over
    m.update_project(trip["id"], end="")
    assert m.default_project_id() == trip["id"]
    m.update_project(trip["id"], start="2030-02-01", end="2030-01-01")  # reversed dates are put right
    assert m.get_project(trip["id"])["start"] == "2030-01-01"


def test_one_default_project_at_a_time(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    a, b = m.add_project("A"), m.add_project("B")
    m.update_project(a["id"], active=True)
    m.update_project(b["id"], active=True)
    assert [p["active"] for p in m.projects] == [False, True]


def test_entries_keep_their_project_and_unknown_ones_are_ignored(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    trip = m.add_project("Trip")
    e = m.add_entry({"description": "Hotel", "price": 80.0, "project": trip["id"]})
    other = m.add_entry({"description": "Bread", "price": 2.0, "project": 99})
    assert e["project"] == trip["id"] and "project" not in other
    m.update_entry(e["id"], {"price": 90.0})  # an edit without the field keeps it
    assert next(i for i in m.entries if i["id"] == e["id"])["project"] == trip["id"]
    m.update_entry(e["id"], {"project": None})
    assert "project" not in next(i for i in m.entries if i["id"] == e["id"])


def test_project_view_collects_every_period_and_only_the_open_one_is_editable(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    trip = m.add_project("Trip")
    m.add_entry({"description": "Flight", "price": 100.0, "project": trip["id"]})
    m.add_entry({"description": "Milk", "price": 1.0})
    _past_period(m, [
        {"id": 1, "date": "2020-01-05", "description": "Hotel deposit", "category": "Other", "price": 50.0, "project": trip["id"]},
        {"id": 2, "date": "2020-01-06", "description": "Bread", "category": "Food", "price": 2.0},
    ])
    rows = m.project_entries(trip["id"])
    assert [r["entry"]["description"] for r in rows] == ["Flight", "Hotel deposit"]
    assert [r["editable"] for r in rows] == [True, False]
    summary = m.project_summary(trip["id"])
    assert summary["count"] == 2 and summary["total"] == 150.0 and summary["first"] == "2020-01-05"
    assert m.delete_project(trip["id"]) is False  # it still has purchases
    assert m.get_project(trip["id"]) is not None
    empty = m.add_project("Empty")
    assert m.delete_project(empty["id"]) is True


def test_nothing_is_editable_while_an_old_period_is_open(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    trip = m.add_project("Trip")
    m.add_entry({"description": "Flight", "price": 100.0, "project": trip["id"]})
    _past_period(m, [])
    m.load_month("2020-01")
    assert [r["editable"] for r in m.project_entries(trip["id"])] == [False]


def test_projects_merge_between_devices_and_entries_follow_them():
    def snap(projects, entries):
        return {"config": {"projects": projects}, "periods": {"2026-01": {"entries": entries}}}

    base = snap([], [])
    local = snap([{"id": 1, "name": "Trip", "active": False, "start": "", "end": ""}],
                 [{"id": 1, "uid": "a", "description": "Hotel", "price": 5.0, "project": 1}])
    remote = snap([{"id": 1, "name": "Roof", "active": False, "start": "", "end": ""}], [])
    merged = sync_merge.merge(base, local, remote)
    names = {p["id"]: p["name"] for p in merged["config"]["projects"]}
    assert sorted(names.values()) == ["Roof", "Trip"]  # both new projects survive, with their own numbers
    hotel = merged["periods"]["2026-01"]["entries"][0]
    assert names[hotel["project"]] == "Trip"  # and the purchase still points at its own


def test_chips_pick_clear_and_create(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    picked = []
    row = build_project_chips(ft.Page.__new__(ft.Page), m, _t, _Palette(), None, picked.append)
    texts = lambda: [c.content.value for c in row.controls[0].controls[1:-1]]  # noqa: E731
    assert texts() == []  # no project yet: only the "+ Project" link
    trip = m.add_project("Trip")
    m.update_project(trip["id"], active=True)
    row = build_project_chips(ft.Page.__new__(ft.Page), m, _t, _Palette(), m.default_project_id(), picked.append)
    chip = row.controls[0].controls[1]
    assert "Trip" in chip.content.value and "proj_default_mark" in chip.content.value
    chip.on_click(None)  # tapping the chosen one clears it
    assert picked == [None]
    chip.on_click(None)
    assert picked == [None, trip["id"]]


def test_project_screens_build(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    trip = m.add_project("Trip")
    entry = m.add_entry({"description": "Flight", "price": 100.0, "project": trip["id"]})
    palette = _Palette()
    assert project_tag(m, entry, palette, 11) is not None and project_tag(m, {"project": None}, palette, 11) is None
    shown = []
    view = build_project_view(
        ft.Page.__new__(ft.Page), m, _t, palette, trip["id"], lambda v: f"{v:.2f}",
        on_edit=shown.append, on_changed=lambda: None, on_close=lambda: None, date_field=_date_field,
    )
    assert isinstance(view, ft.Column) and view.controls
    listing = build_project_list(m, _t, palette, lambda v: f"{v:.2f}", lambda pid: None, lambda: None)
    assert isinstance(listing, ft.Column)
    assert os.path.exists(m.config_path)


def test_closed_project_is_archived_and_can_be_reactivated(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    trip = m.add_project("Trip")
    m.update_project(trip["id"], active=True)
    entry = m.add_entry({"description": "Flight", "price": 100.0, "project": trip["id"]})
    m.update_project(trip["id"], closed=True)
    closed = m.get_project(trip["id"])
    assert closed["closed"] and not closed["active"] and m.default_project_id() is None
    m.update_project(trip["id"], name="Other", active=True)  # an archived project stays as it was
    assert m.get_project(trip["id"])["name"] == "Trip" and not m.get_project(trip["id"])["active"]
    assert len(m.project_entries(trip["id"])) == 1  # its purchases can still be looked at

    shown = []
    row = build_project_chips(ft.Page.__new__(ft.Page), m, _t, _Palette(), None, shown.append)
    assert row.controls[0].controls[1:-1] == []  # not offered for a new purchase
    row = build_project_chips(ft.Page.__new__(ft.Page), m, _t, _Palette(), trip["id"], shown.append)
    assert len(row.controls[0].controls[1:-1]) == 1  # but an entry that has it keeps showing it

    view = build_project_view(
        ft.Page.__new__(ft.Page), m, _t, _Palette(), trip["id"], lambda v: f"{v:.2f}",
        on_edit=shown.append, on_changed=lambda: None, on_close=lambda: None, date_field=_date_field,
    )
    labels = [getattr(getattr(c, "content", None), "value", None) for c in view.controls]
    assert "proj_reopen" in labels and "proj_manage" not in labels  # only look inside, or reactivate
    next(c for c in view.controls if getattr(getattr(c, "content", None), "value", None) == "proj_reopen").on_click(None)
    assert m.get_project(trip["id"])["closed"] is False
    assert entry["project"] == trip["id"]


# --- editing a past period -------------------------------------------------

def _make_period(m, key, start, end, salary, carryover, spent, extra=0.0):
    doc = m.store.read(m.get_month_file_path(m.current_month)) or {"currency": m.currency, "want_limit": 0.0, "work_hours_per_month": 168.0, "dismissed_recurring_ids": []}
    doc.update({
        "month": key, "period_start": start, "period_end": end, "closed": True,
        "salary": salary, "base_salary": salary, "salary_excludes_carryover": True, "carryover": carryover,
        "entries": [{"id": 1, "uid": "u" + key, "date": start, "description": "Rent", "category": "Other",
                     "type": "Everyday Expense", "necessity": "Essential", "comment": "", "price": spent}],
        "extra_incomes": [{"id": 1, "date": start, "amount": extra, "tag": "Side Income", "comment": ""}] if extra else [],
        "resisted": [],
    })
    m._write_json(m.get_month_file_path(key), doc)


def _three_periods(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    _make_period(m, "2020-01", "2020-01-01", "2020-01-31", 1000.0, 0.0, 300.0)    # passes on 700
    _make_period(m, "2020-02", "2020-02-01", "2020-02-29", 1000.0, 700.0, 500.0)  # passes on 1200
    _make_period(m, "2020-03", "2020-03-01", "2020-03-31", 1000.0, 1200.0, 2500.0)  # overspent: 0
    _make_period(m, m.current_month, m.period_start.isoformat(), m.period_end.isoformat(), 1000.0, 0.0, 0.0)
    doc = m.store.read(m.get_month_file_path(m.current_month))
    doc.update({"closed": False, "entries": []})
    m._write_json(m.get_month_file_path(m.current_month), doc)
    return BudgetDataManager(base_dir=str(tmp_path))


def _carry(m, key):
    return m.store.read(m.get_month_file_path(key))["carryover"]


def test_an_old_period_is_locked_until_unlocked_and_locks_again(tmp_path, monkeypatch):
    import time as _time
    from storage import BudgetError
    m = _three_periods(tmp_path)
    m.load_month("2020-01")
    assert m.entries_locked and m.can_unlock_past()
    try:
        m.add_entry({"description": "x", "price": 1.0})
        raise AssertionError("an old period took a purchase while locked")
    except BudgetError:
        pass
    assert m.unlock_past() and not m.entries_locked
    clock = [_time.monotonic()]
    monkeypatch.setattr("budget_data_manager.time.monotonic", lambda: clock[0])
    m._past_touched = clock[0]
    clock[0] += 299
    assert not m.entries_locked
    clock[0] += 5  # five minutes without a change
    assert m.entries_locked and not m.past_unlocked
    m.unlock_past()
    m.load_month("2020-02")  # another period locks again
    assert m.entries_locked
    m.load_month(m.current_month)
    assert not m.entries_locked and not m.can_unlock_past()  # the open period needs no unlock


def test_a_fix_is_only_a_draft_until_saved_and_then_carries_forward(tmp_path):
    m = _three_periods(tmp_path)
    m.load_month("2020-01")
    m.unlock_past()
    m.add_entry({"description": "Forgotten", "price": 100.0, "date": "2020-01-10"})
    assert len(m.entries) == 2 and m.past_has_changes
    assert len(m.store.read(m.get_month_file_path("2020-01"))["entries"]) == 1  # nothing written yet
    assert _carry(m, "2020-02") == 700.0
    assert [c["op"] for c in m.past_changes()] == ["added"]
    impact = m.past_impact()  # what saving would do, asked without saving
    assert [c["period"] for c in impact] == ["2020-02", "2020-03"] and _carry(m, "2020-02") == 700.0
    assert impact[0]["old"] == 700.0 and impact[0]["new"] == 600.0
    m.commit_past()
    assert _carry(m, "2020-02") == 600.0 and _carry(m, "2020-03") == 1100.0
    assert _carry(m, m.current_month) == 0.0  # 2020-03 is overspent: still passes on nothing
    doc = m.store.read(m.get_month_file_path("2020-01"))
    assert doc["closed"] is True and doc["salary"] == 1000.0 and len(doc["entries"]) == 2
    assert m.entries_locked and not m.past_has_changes  # saving locks again


def test_unsaved_changes_are_discarded_when_it_locks_for_any_reason(tmp_path):
    m = _three_periods(tmp_path)
    for leave in (m.lock_past, lambda: m.load_month("2020-02")):
        m.load_month("2020-01")
        m.unlock_past()
        m.add_entry({"description": "Oops", "price": 5.0, "date": "2020-01-10"})
        m.delete_entry(1)
        leave()
        assert m.last_discarded
        m.load_month("2020-01")
        assert [e["id"] for e in m.entries] == [1] and _carry(m, "2020-02") == 700.0


def test_deleting_and_income_in_a_saved_old_period_also_carry_forward(tmp_path):
    m = _three_periods(tmp_path)
    m.load_month("2020-01")
    m.unlock_past()
    m.delete_entry(1)
    income = m.add_extra_income(50.0, entry_date="2020-01-05")
    assert income is not None
    assert {c["op"] for c in m.past_changes()} == {"removed", "added"}
    m.commit_past()
    assert _carry(m, "2020-02") == 1050.0


def test_a_fix_that_leaves_the_leftover_alone_changes_nothing_later(tmp_path):
    m = _three_periods(tmp_path)
    m.load_month("2020-03")  # overspent, passes on 0 either way
    m.unlock_past()
    m.update_entry(1, {"price": 2600.0})
    assert m.past_impact() == []
    assert [c["op"] for c in m.past_changes()] == ["changed"]
    assert m.commit_past() == [] and _carry(m, m.current_month) == 0.0


def test_unlocking_does_not_open_other_parts_of_an_old_period(tmp_path):
    m = _three_periods(tmp_path)
    m.load_month("2020-01")
    m.unlock_past()
    assert m.view_mode  # bills, savings, settings and the like stay read-only
    m.lock_past()
    assert m.entries_locked


class _FakePage:
    def __init__(self):
        self.dialogs = []

    def show_dialog(self, dlg):
        self.dialogs.append(dlg)

    def pop_dialog(self):
        self.dialogs.pop()


def test_padlock_asks_first_then_save_confirms_and_cancel_discards(tmp_path):
    import past_edit_ui
    m = _three_periods(tmp_path)
    page, calls = _FakePage(), []
    build = lambda: past_edit_ui.edit_buttons(  # noqa: E731
        page, m, _t, _Palette(), lambda v: f"{v:.2f}", on_changed=lambda: calls.append("changed"),
        on_locked=lambda: calls.append("locked"), on_saved=lambda: calls.append("saved"))
    assert build() == []  # the open period has nothing to unlock
    m.load_month("2020-01")
    (button,) = build()
    assert button.content.value == "past_unlock_btn" and past_edit_ui.banner_text(m, _t) is None
    button.on_click(None)  # a question first: nothing is unlocked yet
    assert len(page.dialogs) == 1 and m.entries_locked
    page.dialogs[0].actions[1].on_click(None)  # confirm
    assert not m.entries_locked and calls == ["changed"] and not page.dialogs
    assert "past_banner" in past_edit_ui.banner_text(m, _t)
    save, cancel = build()  # Save and Cancel take the place of the other buttons
    assert save.content.value == "past_save_btn" and cancel.content.value == "past_cancel_btn"
    m.add_entry({"description": "Forgotten", "price": 100.0, "date": "2020-01-10"})
    save.on_click(None)  # shows the changes and the effect on later periods
    assert len(page.dialogs) == 1
    page.dialogs[0].actions[0].on_click(None)  # cancel the popup: still editing, draft kept
    page.dialogs.clear()
    assert not m.entries_locked and len(m.entries) == 2 and _carry(m, "2020-02") == 700.0
    save.on_click(None)
    page.dialogs[0].actions[1].on_click(None)  # confirm
    assert m.entries_locked and calls[-1] == "saved" and _carry(m, "2020-02") == 600.0
    m.unlock_past()
    m.add_entry({"description": "Oops", "price": 1.0, "date": "2020-01-11"})
    build()[1].on_click(None)  # Cancel throws the draft away
    assert m.entries_locked and calls[-1] == "locked" and len(m.store.read(m.get_month_file_path("2020-01"))["entries"]) == 2
    past_edit_ui.stop_watching()


def test_unlock_runs_out_by_itself_and_leaving_the_app_locks(tmp_path, monkeypatch):
    import threading
    import past_edit_ui
    monkeypatch.setattr("budget_data_manager.PAST_EDIT_IDLE_SEC", 0.2)
    m = _three_periods(tmp_path)
    m.load_month("2020-01")
    m.unlock_past()
    done = threading.Event()
    past_edit_ui.watch(m, done.set)
    assert done.wait(3) and m.entries_locked
    m.unlock_past()
    left = []
    past_edit_ui.lock_when_leaving(m, lambda: left.append(1))
    assert m.entries_locked and left == [1]
    past_edit_ui.lock_when_leaving(m, lambda: left.append(2))  # already locked: nothing to say
    assert left == [1]


def test_a_new_entry_in_an_old_period_starts_inside_it(tmp_path):
    m = _three_periods(tmp_path)
    m.load_month("2020-02")
    m.unlock_past()
    assert m.default_entry_date() == "2020-02-29"  # today is long after this period


def test_reloading_the_same_period_discards_the_draft(tmp_path):
    m = _three_periods(tmp_path)
    m.load_month("2020-01")
    m.unlock_past()
    m.add_entry({"description": "Draft", "price": 5.0, "date": "2020-01-10"})
    m.load_month("2020-01")  # e.g. after a sync: the draft no longer matches what is on screen
    assert m.entries_locked and m.last_discarded and len(m.entries) == 1
