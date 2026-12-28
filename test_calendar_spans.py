"""Tasks that last several days: validation, calendar layout, reminders."""
from datetime import date, datetime, timedelta

import pytest

import reminders
from budget_data_manager import BudgetDataManager
from calendar_spans import days_of, is_weekend, span_of, week_lanes

MONDAY = date(2030, 5, 6)
WEEK = [MONDAY + timedelta(days=n) for n in range(7)]


def task(title, start, end, **extra):
    return {"id": sum(ord(c) * 31 ** i for i, c in enumerate(title)), "title": title, "start_date": start, "due_date": end, **extra}


def manager(tmp_path):
    mgr = BudgetDataManager(base_dir=str(tmp_path))
    mgr.complete_onboarding(500)
    return mgr


def test_only_a_range_with_two_different_days_is_multi_day():
    assert span_of(task("a", "2030-05-07", "2030-05-09")) == (date(2030, 5, 7), date(2030, 5, 9))
    assert span_of(task("a", "2030-05-07", "2030-05-07")) is None
    assert span_of(task("a", "", "2030-05-07")) is None
    assert span_of(task("a", "2030-05-09", "2030-05-07")) is None
    assert [d.day for d in days_of(task("a", "2030-05-07", "2030-05-09"))] == [7, 8, 9]
    assert [d.day for d in days_of(task("a", "", "2030-05-07"))] == [7]
    assert days_of({"title": "none"}) == []


def test_bars_continue_across_weeks_and_never_overlap():
    trip = task("trip", "2030-05-08", "2030-05-14")  # Wed to the Tuesday after
    short = task("short", "2030-05-09", "2030-05-10")
    lanes, hidden = week_lanes([short, trip], WEEK, 3)
    assert hidden == []
    assert [[(s.task["title"], s.first, s.last, s.from_before, s.goes_on) for s in row] for row in lanes] == [
        [("trip", 2, 6, False, True)], [("short", 3, 4, False, False)]]
    next_week = [WEEK[0] + timedelta(days=7 + n) for n in range(7)]
    lanes, _ = week_lanes([short, trip], next_week, 3)
    assert [(s.first, s.last, s.from_before, s.goes_on) for row in lanes for s in row] == [(0, 1, True, False)]
    assert week_lanes([trip], [WEEK[0] + timedelta(days=21 + n) for n in range(7)], 3) == ([], [])


def test_tasks_that_do_not_overlap_share_a_row_and_extras_are_counted():
    a, b = task("a", "2030-05-06", "2030-05-07"), task("b", "2030-05-09", "2030-05-10")
    lanes, hidden = week_lanes([b, a], WEEK, 1)
    assert [s.task["title"] for s in lanes[0]] == ["a", "b"] and hidden == []
    stacked = [task(name, "2030-05-06", "2030-05-08") for name in "abcd"]
    lanes, hidden = week_lanes(stacked, WEEK, 2)
    assert len(lanes) == 2 and hidden == [2, 2, 2, 0, 0, 0, 0]


def test_weekend_is_saturday_and_sunday():
    assert [is_weekend(d) for d in WEEK] == [False] * 5 + [True, True]


def test_start_date_is_validated_and_kept(tmp_path):
    mgr = manager(tmp_path)
    trip = mgr.add_todo({"title": "Trip", "start_date": "2030-05-07", "due_date": "2030-05-12"})
    assert trip["start_date"] == "2030-05-07"
    assert mgr.add_todo({"title": "Same day", "start_date": "2030-05-07", "due_date": "2030-05-07"})["start_date"] == ""
    for start, due in (("2030-05-07", ""), ("2030-05-09", "2030-05-07"), ("soon", "2030-05-07"),
                       ("2029-01-01", "2030-05-07")):
        with pytest.raises(ValueError):
            mgr.add_todo({"title": "bad", "start_date": start, "due_date": due})
    stored = lambda: next(x for x in mgr.todo_tasks if x["id"] == trip["id"])
    mgr.update_todo(trip["id"], {"title": "Trip", "due_date": "2030-05-14"})  # start not mentioned: kept
    assert stored()["start_date"] == "2030-05-07"
    mgr.update_todo(trip["id"], {"title": "Trip", "due_date": ""})  # no end any more, so no range
    assert stored()["start_date"] == ""

def test_calendar_lists_a_multi_day_task_on_each_of_its_days(tmp_path):
    mgr = manager(tmp_path)
    mgr.add_todo({"title": "Trip", "start_date": "2030-05-07", "due_date": "2030-05-09"})
    mgr.add_todo({"title": "Dentist", "due_date": "2030-05-08"})
    by_day = mgr.todo_tasks_by_date()
    assert sorted(by_day) == ["2030-05-07", "2030-05-08", "2030-05-09"]
    assert [t["title"] for t in by_day["2030-05-08"]] == ["Dentist", "Trip"]


def test_multi_day_task_reminds_on_its_first_day_unless_given_a_time(tmp_path):
    mgr = manager(tmp_path)
    mgr.add_todo({"title": "Trip", "start_date": "2030-05-07", "due_date": "2030-05-09"})
    mgr.add_todo({"title": "Fair", "start_date": "2030-05-07", "due_date": "2030-05-09",
                  "notify_date": "2030-05-06", "notify_time": "18:30"})
    found = reminders.scheduled(mgr, lambda key, **kw: key, datetime(2030, 5, 1))
    assert [(w, title) for w, title, _, _ in found] == [
        (datetime(2030, 5, 6, 18, 30), "Fair"), (datetime(2030, 5, 7, 10, 0), "Trip")]


def test_money_for_a_multi_day_task_is_due_when_it_starts(tmp_path):
    mgr = manager(tmp_path)
    mgr.add_todo({"title": "Hotel", "amount": 300, "start_date": "2030-05-07", "due_date": "2030-05-09"})
    bill = mgr.recurring_bills[0]
    assert bill["start_date"] == bill["end_date"] == "2030-05-07"


def test_overlapping_tasks_get_different_colours_and_free_ones_are_reused():
    from calendar_spans import color_indexes
    a, b = task("a", "2030-05-06", "2030-05-10"), task("b", "2030-05-08", "2030-05-12")
    c = task("c", "2030-05-11", "2030-05-14")  # overlaps b only, so it can reuse a's colour
    found = color_indexes([c, b, a], 6)
    assert found[a["id"]] != found[b["id"]] and found[b["id"]] != found[c["id"]]
    assert found[c["id"]] == found[a["id"]]
    crowd = [task(name, "2030-05-06", "2030-05-08") for name in "abcdefg"]
    assert len(set(color_indexes(crowd, 6).values())) == 6  # more than six at once must repeat


def test_an_overdue_task_can_be_moved_to_today(tmp_path):
    mgr = manager(tmp_path)
    today = date(2030, 5, 10)
    single = mgr.add_todo({"title": "Call", "due_date": "2030-05-02", "notify_date": "2030-05-02", "notify_time": "09:00"})
    trip = mgr.add_todo({"title": "Trip", "start_date": "2030-05-01", "due_date": "2030-05-04", "amount": 200})
    future = mgr.add_todo({"title": "Later", "due_date": "2030-05-20"})
    plain = mgr.add_todo({"title": "No date"})
    stored = lambda task: next(x for x in mgr.todo_tasks if x["id"] == task["id"])

    assert mgr.move_todo_to_today(single["id"], today) is not None
    assert (stored(single)["due_date"], stored(single)["notify_date"]) == ("2030-05-10", "2030-05-10")
    assert mgr.move_todo_to_today(trip["id"], today) is not None  # starts today, still 3 days long
    assert (stored(trip)["start_date"], stored(trip)["due_date"]) == ("2030-05-10", "2030-05-13")
    bill = next(b for b in mgr.recurring_bills if b.get("todo_id") == trip["id"])
    assert bill["start_date"] == "2030-05-10"  # its payment moved with it
    assert mgr.move_todo_to_today(future["id"], today) is None and mgr.move_todo_to_today(plain["id"], today) is None
    mgr.toggle_todo(single["id"])
    assert mgr.move_todo_to_today(single["id"], date(2030, 6, 1)) is None  # done tasks stay where they were
