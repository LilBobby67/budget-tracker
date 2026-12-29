"""The bell: what has come due and is not dealt with yet."""
import json
from datetime import date, datetime, timedelta

import flet as ft

import inbox_ui
import reminders
from budget_data_manager import BudgetDataManager
from nutrition_data import Nutrition


class _Palette(dict):
    def __missing__(self, key):
        return "#808080"


def _t(key, **kw):
    return key


class _Page:
    def __init__(self):
        self.dialogs = []

    def show_dialog(self, dlg):
        self.dialogs.append(dlg)

    def pop_dialog(self):
        return self.dialogs.pop() if self.dialogs else None

    def update(self):
        pass


def _walk(c):
    yield c
    for k in getattr(c, "controls", None) or []:
        yield from _walk(k)
    inner = getattr(c, "content", None)
    if inner is not None and not isinstance(inner, str):
        yield from _walk(inner)


def _manager(tmp_path):
    m = BudgetDataManager(base_dir=str(tmp_path))
    Nutrition(str(tmp_path)).set_enabled(True)
    return m


def _kinds(m, now=None):
    return [(i.kind, i.food) for i in reminders.inbox(m, _t, now or datetime.now())]


def test_a_due_task_stays_in_the_bell_until_done_or_moved(tmp_path):
    m = _manager(tmp_path)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    task = m.add_todo({"title": "Pay rent", "notify_date": yesterday, "notify_time": "09:00"})
    assert ("task", "") in _kinds(m)
    reminders.mark_seen(m, [task])  # the popup was closed: the entry stays
    assert ("task", "") in _kinds(m)
    reminders.snooze_tomorrow(m, m.todo_tasks[0])  # new date: out of the bell until then
    assert ("task", "") not in _kinds(m)
    m.snooze_todo(task["id"], yesterday, "09:00")
    assert ("task", "") in _kinds(m)
    m.toggle_todo(task["id"])
    assert ("task", "") not in _kinds(m)


def test_the_evening_check_in_waits_until_its_time_and_goes_when_filled_in(tmp_path):
    m = _manager(tmp_path)
    food = Nutrition(str(tmp_path))
    today = date.today()
    day = datetime.combine(today, datetime.min.time())
    assert ("food", "both") not in _kinds(m, day.replace(hour=19))  # before 20:00
    assert ("food", "both") in _kinds(m, day.replace(hour=21))
    food.set_mood(today.isoformat(), 4)
    assert ("food", "workout") in _kinds(m, day.replace(hour=21))
    food.toggle_workout(today.isoformat(), "walk")
    assert not [k for k in _kinds(m, day.replace(hour=21)) if k[0] == "food"]


def test_a_cleared_entry_stays_cleared_today(tmp_path):
    m = _manager(tmp_path)
    late = datetime.combine(date.today(), datetime.min.time()).replace(hour=21)
    (item,) = [i for i in reminders.inbox(m, _t, late) if i.kind == "food"]
    reminders.dismiss(m, item.key)
    assert not [i for i in reminders.inbox(m, _t, late) if i.kind == "food"]


def test_the_bell_counts_entries_and_the_panel_acts_on_them(tmp_path, monkeypatch):
    class Noon(datetime):  # the bell reads the clock; after 20:00 the evening check-in would add a second entry
        @classmethod
        def now(cls, tz=None):
            return datetime.combine(date.today(), datetime.min.time()).replace(hour=12)

    monkeypatch.setattr(inbox_ui, "datetime", Noon)
    m = _manager(tmp_path)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    task = m.add_todo({"title": "Call", "notify_date": yesterday, "notify_time": "09:00"})
    done, opened, food = [], [], []
    actions = reminders.Actions(
        done=lambda i: (done.append(i), m.toggle_todo(i)), open=opened.append, changed=lambda: None, open_food=food.append)
    page = _Page()
    stack = inbox_ui.bell(page, m, _t, _Palette(), actions, color="#000000")
    button, badge = stack.controls
    assert badge.visible and badge.content.value == "1"
    button.on_click(None)
    dialog = page.dialogs[-1]
    labels = [c.content.value for c in _walk(dialog.content) if isinstance(c, (ft.FilledTonalButton, ft.TextButton))]
    assert labels == ["rem_done", "rem_tomorrow", "rem_open", "inbox_clear"]
    next(c for c in _walk(dialog.content) if isinstance(c, ft.FilledTonalButton)).on_click(None)  # Done
    assert done == [task["id"]]
    assert [c.value for c in _walk(dialog.content) if isinstance(c, ft.Text)] == ["inbox_empty"]
    page._budget_bell_refresh()
    assert not badge.visible

def test_notification_numbers_follow_what_they_say_so_a_shown_one_is_not_replaced():
    when = datetime(2026, 12, 20, 9, 0)
    taken = set()
    first = reminders.notification_id(when, "Pay rent", "", taken)
    # later the list is planned again without the first one: the second keeps its own number
    again = reminders.notification_id(datetime(2026, 12, 20, 9, 30), "Call", "", set())
    assert again != first
    assert reminders.notification_id(when, "Pay rent", "", set()) == first  # the same one keeps its number
    twin = reminders.notification_id(when, "Pay rent", "", taken)  # two identical in one batch
    assert twin != first and 0 < twin < 2**31


def test_phone_notifications_go_to_a_channel_with_sound_and_vibration(tmp_path, monkeypatch):
    import asyncio
    import flet_notifications as fn
    m = _manager(tmp_path)
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    m.add_todo({"title": "Bare task", "notify_date": tomorrow, "notify_time": "09:00"})
    m.add_todo({"title": "With a note", "note": "Bring the papers", "notify_date": tomorrow, "notify_time": "09:00"})
    planned = []

    class Service:
        async def cancel_all_pending(self):
            pass

        async def request_permissions(self):
            return True

        async def can_schedule_exact_alarms(self):
            return True

        async def schedule(self, number, **kw):
            planned.append((number, kw))

    page = _Page()
    page.run_task = lambda fn_: asyncio.run(fn_())
    monkeypatch.setattr(reminders, "_can_notify", lambda p: True)
    monkeypatch.setattr(reminders, "_service", lambda p: Service())
    reminders.sync(page, m, _t)
    tasks = [kw for _, kw in planned if kw["title"] in ("Bare task", "With a note")]
    assert len(tasks) == 2 and len({n for n, _ in planned}) == len(planned)
    for kw in tasks:
        channel = kw["options"].android.channel
        assert channel.id == reminders.CHANNEL_ID and channel.importance == fn.AndroidImportance.HIGH
        assert channel.play_sound and channel.enable_vibration
    styles = {kw["title"]: kw["options"].android.style for kw in tasks}
    assert styles["Bare task"] is None and styles["With a note"] is not None


def test_a_task_reminder_can_be_cleared_without_touching_the_task(tmp_path):
    m = _manager(tmp_path)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    task = m.add_todo({"title": "Call", "notify_date": yesterday, "notify_time": "09:00"})
    assert ("task", "") in _kinds(m)
    (item,) = [i for i in reminders.inbox(m, _t, datetime.now()) if i.kind == "task"]
    reminders.dismiss(m, item.key)
    assert ("task", "") not in _kinds(m)
    assert not m.todo_tasks[0].get("done") and m.todo_tasks[0]["notify_date"] == yesterday  # left as it was
    m.snooze_todo(task["id"], yesterday, "10:00")  # its time moved: it reminds again
    assert ("task", "") in _kinds(m)


def test_a_tapped_notification_leads_to_what_it_is_about(tmp_path):
    m = _manager(tmp_path)
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    task = m.add_todo({"title": "Call", "notify_date": tomorrow, "notify_time": "09:00"})
    (planned,) = [p for p in reminders.scheduled(m, _t, datetime.now()) if p.title == "Call"]
    seen = []
    actions = reminders.Actions(
        done=lambda i: (seen.append(("done", i)), m.toggle_todo(i)), open=lambda i: seen.append(("open", i)),
        changed=lambda: seen.append("changed"), open_food=lambda v: seen.append(("food", v)),
        open_money=lambda tab: seen.append(("money", tab)), open_todo=lambda: seen.append("todo"),
        moved=lambda: seen.append("moved"))

    def tap(payload, action=""):
        seen.clear()
        reminders.respond(m, payload, action, actions)
        return seen

    assert tap(planned.payload) == [("open", task["id"])]
    assert tap(planned.payload, "open") == [("open", task["id"])]
    assert tap(planned.payload, "tomorrow") == ["changed", "moved"]  # nothing on screen is moved
    day_after = (date.today() + timedelta(days=2)).isoformat()  # it was shown tomorrow
    assert m.todo_tasks[0]["notify_date"] == day_after
    assert tap(planned.payload, "done") == [("done", task["id"])] and m.todo_tasks[0]["done"]
    assert tap(planned.payload, "done") == [] and m.todo_tasks[0]["done"]  # a second tap does not reopen it

    other = dict(json.loads(planned.payload), who="someone")
    assert tap(json.dumps(other)) == [] and tap("") == []
    who = json.loads(planned.payload)["who"]
    for about, expected in (({"kind": "food", "food": "dinner"}, ("food", "today")),
                            ({"kind": "food", "food": "mood"}, ("food", "body")),
                            ({"kind": "bill"}, ("money", 1)), ({"kind": "payday"}, ("money", 0)),
                            ({"kind": "purchase"}, ("money", 3))):
        assert tap(json.dumps(dict(about, who=who))) == [expected]


def test_a_tomorrow_press_that_arrives_a_day_later_still_means_that_day(tmp_path):
    m = _manager(tmp_path)
    today = date.today()
    task = m.add_todo({"title": "Call", "notify_date": today.isoformat(), "notify_time": "09:00"})
    reminders.snooze_tomorrow(m, task, (today - timedelta(days=1)).isoformat())  # pressed yesterday, app closed
    assert m.todo_tasks[0]["notify_date"] == today.isoformat()
    reminders.snooze_tomorrow(m, m.todo_tasks[0], (today - timedelta(days=5)).isoformat())  # an old one, pressed now
    assert m.todo_tasks[0]["notify_date"] == (today + timedelta(days=1)).isoformat()
