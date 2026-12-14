"""Reminders for to-do tasks, bills, payday and planned purchases.

Android gets scheduled notifications. Both apps show a popup for a task while they are open. The PC
app has no notification plugin, so for bills it shows what is due today or tomorrow when it starts.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from datetime import date, datetime, time, timedelta
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Set, Tuple

import flet as ft

from budget_data_manager import (
    bill_months,
    billing_date_for_month,
    is_recurring_bill_active,
    parse_iso_date,
    period_bounds_for_date,
)
from nutrition_data import Nutrition
from storage import write_atomic
from translations import nice_date
from ui_kit import TimeField

LIMIT = 40
CHECK_EVERY = 20  # seconds between looks for a task that has become due
SEEN_FILE = "reminders_seen.json"  # popups already closed on this device


class Reminder(NamedTuple):
    day: date
    title: str
    body: str


def upcoming(data_mgr: Any, t: Callable[..., str], today: date) -> List[Reminder]:
    """Reminders from `today` through the next pay period, soonest first."""
    cur = data_mgr.currency
    found: List[Reminder] = []

    end = data_mgr.period_end
    next_start, next_end, _ = period_bounds_for_date(end + timedelta(days=1), data_mgr.salary_day)
    periods = [(data_mgr.current_month, data_mgr.period_start, end), (next_start.strftime("%Y-%m"), next_start, next_end)]
    seen = set()
    for index, (key, start, stop) in enumerate(periods):
        for bill in data_mgr.recurring_bills:
            if bill.get("todo_id") is not None:  # the task has its own notification
                continue
            if index == 0 and bill.get("id") in data_mgr.dismissed_recurring_ids:
                continue
            if not is_recurring_bill_active(bill, key, start, stop):
                continue
            day = parse_iso_date(billing_date_for_month(bill.get("start_date", ""), key, start, stop, bill_months(bill)))
            if day is None or day < today or (bill.get("id"), day) in seen:
                continue
            seen.add((bill.get("id"), day))
            body = f"{bill.get('description', '')} · {cur}{float(bill.get('price', 0.0)):,.2f}"
            found.append(Reminder(day, t("rem_bill"), body))

    payday = parse_iso_date(data_mgr.planned_next_payday) or end + timedelta(days=1)
    if payday >= today:
        found.append(Reminder(payday, t("rem_payday"), t("rem_payday_body")))

    # A few days before the period ends, what planned purchases still need
    nudge = max(today + timedelta(days=1), end - timedelta(days=3))
    for item in data_mgr.purchases:
        if item.get("done"):
            continue
        due_now = data_mgr.purchase_plan(item, today)["due_now"]
        if due_now > 0 and nudge <= end:
            body = t("rem_purchase_body", cur=cur, amount=f"{due_now:,.2f}", name=item.get("name", ""))
            found.append(Reminder(nudge, t("rem_purchase"), body))

    return sorted(found)[:LIMIT]


def task_moment(task: Dict[str, Any]) -> Optional[Tuple[date, Optional[time]]]:
    """When to remind about an open task: its own notification time, otherwise its due date."""
    if task.get("done"):
        return None
    day = parse_iso_date(str(task.get("notify_date") or ""))
    if day is not None:
        try:
            return day, time.fromisoformat(str(task.get("notify_time") or ""))
        except ValueError:
            return day, None
    first = parse_iso_date(str(task.get("start_date") or "")) or parse_iso_date(str(task.get("due_date") or ""))
    return None if first is None else (first, None)


def task_body(data_mgr: Any, task: Dict[str, Any]) -> str:
    parts = [str(task.get("note") or "").strip()]
    amount = float(task.get("amount", 0.0) or 0.0)
    if amount > 0:
        parts.append(f"{data_mgr.currency}{amount:,.2f}")
    return " · ".join(p for p in parts if p)


def scheduled(data_mgr: Any, t: Callable[..., str], now: datetime) -> List[Tuple[datetime, str, str]]:
    """Everything the phone should notify about later. Tasks do not depend on the Reminders switch."""
    default = time.fromisoformat(data_mgr.reminder_time)
    found = []
    for task in data_mgr.todo_tasks:
        moment = task_moment(task)
        if moment is not None:
            when = datetime.combine(moment[0], moment[1] or default)
            found.append((when, str(task.get("title", "")), task_body(data_mgr, task)))
    if data_mgr.reminders_on:
        found += [(datetime.combine(r.day, default), r.title, r.body) for r in upcoming(data_mgr, t, now.date())]
    found += [(when, t(f"food_rem_{kind}"), t(Nutrition(data_mgr.base_dir).reminder_body(kind)))
              for when, kind in Nutrition(data_mgr.base_dir).reminder_times(now)]
    return sorted(item for item in found if item[0] > now)[:LIMIT]


def _seen(data_mgr: Any) -> Set[str]:
    try:
        with open(os.path.join(data_mgr.base_dir, SEEN_FILE), "r", encoding="utf-8") as f:
            return set(json.load(f))
    except (OSError, ValueError, TypeError):
        return set()


def _key(task: Dict[str, Any]) -> str:
    day, at = task_moment(task)
    return f"{task.get('id')}|{day.isoformat()}|{at or ''}"  # a changed time reminds again


def due_now(data_mgr: Any, now: datetime) -> List[Dict[str, Any]]:
    """Tasks whose popup has not been closed yet. A due date alone counts from the start of that day."""
    seen = _seen(data_mgr)
    found = []
    for task in data_mgr.todo_tasks:
        moment = task_moment(task)
        if moment and datetime.combine(moment[0], moment[1] or time.min) <= now and _key(task) not in seen:
            found.append(task)
    return found


def food_due(data_mgr: Any, now: datetime) -> List[Tuple[str, str, datetime]]:
    """Today's food reminders whose time has passed and whose popup was not closed, as (key, kind, when)."""
    seen = _seen(data_mgr)
    today = Nutrition(data_mgr.base_dir).reminder_times(now, days=1)
    found = [(f"food-{kind}|{when.isoformat()}", kind, when) for when, kind in today if when <= now]
    return [item for item in found if item[0] not in seen]


def mark_seen(data_mgr: Any, tasks: List[Dict[str, Any]], food: Tuple[str, ...] = ()) -> None:
    current = {_key(task) for task in data_mgr.todo_tasks if task_moment(task)}
    today = date.today().isoformat()
    current |= {k for k in _seen(data_mgr) if k.startswith("food-") and k.split("|")[1] >= today}
    keys = (_seen(data_mgr) & current) | {_key(task) for task in tasks if task_moment(task)} | set(food)
    write_atomic(os.path.join(data_mgr.base_dir, SEEN_FILE), json.dumps(sorted(keys)))


class Actions(NamedTuple):
    """What the app does for the popup's buttons: each takes the task's id."""

    done: Callable[[int], None]
    open: Callable[[int], None]
    changed: Callable[[], None]  # redraw after a reminder was moved


def show_due(page: ft.Page, data_mgr: Any, t: Callable[..., str], actions: Optional[Actions] = None) -> None:
    """The closable popup. Never on top of something the user is filling in."""
    stack = getattr(page, "_dialogs", None)
    if data_mgr.damaged or any(getattr(d, "open", False) for d in getattr(stack, "controls", [])):
        return
    now = datetime.now()
    tasks, food = due_now(data_mgr, now), food_due(data_mgr, now)
    if not tasks and not food:
        return
    rows: List[ft.Control] = []
    handled: Set[int] = set()  # done or moved: not to be marked seen with its old time

    def close(_e=None) -> None:
        mark_seen(data_mgr, [x for x in tasks if x.get("id") not in handled], tuple(item[0] for item in food))
        page.pop_dialog()

    def buttons(task_id: int, row: ft.Column) -> ft.Control:
        def finish() -> None:
            handled.add(task_id)
            rows.remove(row)
            if rows:
                page.update()
            else:
                close()

        def done(_e) -> None:
            finish()
            actions.done(task_id)

        def tomorrow(_e) -> None:
            task = next(x for x in tasks if x.get("id") == task_id)
            clock = str(task.get("notify_time") or "") or data_mgr.reminder_time
            data_mgr.snooze_todo(task_id, (date.today() + timedelta(days=1)).isoformat(), clock)
            finish()
            actions.changed()

        def open_task(_e) -> None:
            close()
            actions.open(task_id)

        found = [ft.TextButton(content=ft.Text(t("rem_open")), on_click=open_task)]
        if not data_mgr.view_mode:  # an old period on screen changes nothing
            found = [ft.FilledTonalButton(content=ft.Text(t("rem_done")), on_click=done),
                     ft.TextButton(content=ft.Text(t("rem_tomorrow")), on_click=tomorrow), *found]
        return ft.Row(found, spacing=4, wrap=True)

    for task in tasks:
        day, at = task_moment(task)
        lines = [ft.Text(str(task.get("title", "")), size=14, weight=ft.FontWeight.BOLD)]
        body = task_body(data_mgr, task)
        if body:
            lines.append(ft.Text(body, size=12.5))
        lines.append(ft.Text(nice_date(data_mgr.language, day) + (at.strftime(" %H:%M") if at else ""), size=11))
        row = ft.Column(lines, spacing=2, tight=True)
        if actions is not None:
            row.controls.append(buttons(task.get("id"), row))
        rows.append(row)
    for _key_, kind, _when in food:
        rows.append(ft.Column(
            [ft.Text(t(f"food_rem_{kind}"), size=14, weight=ft.FontWeight.BOLD), ft.Text(t(Nutrition(data_mgr.base_dir).reminder_body(kind)), size=12.5)],
            spacing=2, tight=True,
        ))

    page.show_dialog(
        ft.AlertDialog(
            modal=True,
            title=ft.Row(
                [ft.Icon(ft.Icons.NOTIFICATIONS_ACTIVE_OUTLINED), ft.Text(t("rem_task_title"), size=16)],
                spacing=8,
            ),
            content=ft.Column(rows, tight=True, spacing=12, width=320),
            scrollable=True,
            actions=[ft.FilledButton(content=ft.Text(t("sync_tip_close")), on_click=close)],
        )
    )


async def watch(page: ft.Page, data_mgr: Any, t: Callable[..., str], actions: Optional[Actions] = None) -> None:
    mine = page._budget_watch = object()  # replaced when the app is rebuilt for another user
    await asyncio.sleep(1.5)
    while page._budget_watch is mine:
        try:
            show_due(page, data_mgr, t, actions)
        except Exception:  # a reminder must never take the app down
            pass
        await asyncio.sleep(CHECK_EVERY)


def _can_notify(page: ft.Page) -> bool:
    return page.platform == ft.PagePlatform.ANDROID and sys.platform != "win32" and not getattr(page, "web", False)


def _service(page: ft.Page):
    existing = getattr(page, "_budget_notifications", None)
    if existing is None:
        import flet_notifications

        existing = flet_notifications.Notifications()
        page.services.append(existing)
        page._budget_notifications = existing
    return existing


def sync(page: ft.Page, data_mgr: Any, t: Callable[..., str]) -> None:
    """Make the phone's scheduled notifications match the data. Cheap when nothing changed."""
    if not _can_notify(page):
        return
    now = datetime.now()
    wanted = [] if data_mgr.damaged else scheduled(data_mgr, t, now)
    if getattr(page, "_budget_reminder_state", None) == wanted:
        return
    page._budget_reminder_state = wanted

    async def replace() -> None:
        try:
            import flet_notifications as fn

            service = _service(page)
            await service.cancel_all_pending()  # leave what is already in the notification shade
            if not wanted:
                return
            if not getattr(page, "_budget_asked_notify", False):
                page._budget_asked_notify = True
                await service.request_permissions()
            exact = await service.can_schedule_exact_alarms()
            mode = (fn.AndroidScheduleMode.EXACT_ALLOW_WHILE_IDLE if exact
                    else fn.AndroidScheduleMode.INEXACT_ALLOW_WHILE_IDLE)
            for number, (when, title, body) in enumerate(wanted, start=1):
                # Big text, so a long note can be read by pulling the notification open.
                # The phone refuses that style without text, so a bare task goes without it.
                options = fn.NotificationOptions(
                    android=fn.AndroidOptions(style=fn.AndroidBigTextStyle(text=body))) if body else None
                try:
                    await service.schedule(
                        number, when=when, title=title, body=body or None, options=options, schedule_mode=mode)
                except Exception:  # one refused reminder must not cost the others
                    page._budget_reminder_state = None  # try again at the next change
        except Exception:
            page._budget_reminder_state = None  # try again at the next change

    page.run_task(replace)


def startup(page: ft.Page, data_mgr: Any, t: Callable[..., str], toast: Callable,
            actions: Optional[Actions] = None) -> None:
    sync(page, data_mgr, t)
    page.run_task(watch, page, data_mgr, t, actions)
    if _can_notify(page) or not data_mgr.reminders_on or data_mgr.damaged:
        return
    today = date.today()
    soon = [r for r in upcoming(data_mgr, t, today) if r.day <= today + timedelta(days=1)]
    if soon:
        toast("\n".join(f"{r.title}: {r.body}" for r in soon[:4]), kind="info")


def build_reminder_section(
    page: ft.Page,
    data_mgr: Any,
    t: Callable[..., str],
    *,
    mobile: bool,
    p: Optional[dict] = None,
    fs: Callable[[float], float] = lambda x: x,
) -> ft.Control:
    status = ft.Text(t("rem_note_phone" if mobile else "rem_note_pc"), size=fs(11.5))

    async def changed(e) -> None:
        on = bool(e.control.value)
        if on and _can_notify(page):
            try:
                allowed = await _service(page).request_permissions()
            except Exception:
                allowed = False
            if not allowed:
                e.control.value = on = False
                status.value = t("rem_denied")
        data_mgr.set_reminders(on)
        page._budget_reminder_state = None
        sync(page, data_mgr, t)
        page.update()

    def time_changed(value: str) -> None:
        data_mgr.set_reminder_time(value)
        sync(page, data_mgr, t)

    # The PC app only shows reminders when it starts, so it has no time to choose
    extra: List[ft.Control] = []
    if mobile:
        picker = TimeField(
            page, p, label=t("rem_time"), value=data_mgr.reminder_time, lang=data_mgr.language,
            cancel=t("cal_cancel"), confirm=t("cal_confirm"), on_change=time_changed,
        )
        picker.control.width = fs(160)
        extra.append(picker.control)

    return ft.Column(
        [
            ft.Row(
                [
                    ft.Text(t("rem_title"), size=fs(13), weight=ft.FontWeight.BOLD, expand=True),
                    ft.Switch(value=data_mgr.reminders_on, on_change=changed),
                ]
            ),
            status,
            *extra,
        ],
        spacing=6,
    )
