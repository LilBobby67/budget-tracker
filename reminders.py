"""Reminders for bills, payday and planned purchases.

Android gets scheduled notifications. The PC app has no notification plugin, so it shows what is due
today or tomorrow when it starts.
"""

from __future__ import annotations

import sys
from datetime import date, datetime, time, timedelta
from typing import Any, Callable, List, NamedTuple

import flet as ft

from budget_data_manager import (
    bill_months,
    billing_date_for_month,
    is_recurring_bill_active,
    parse_iso_date,
    period_bounds_for_date,
)

LIMIT = 40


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
    wanted = []
    if data_mgr.reminders_on and not data_mgr.damaged:
        at = time.fromisoformat(data_mgr.reminder_time)
        wanted = [(datetime.combine(r.day, at), r.title, r.body) for r in upcoming(data_mgr, t, now.date())]
        wanted = [item for item in wanted if item[0] > now]
    if getattr(page, "_budget_reminder_state", None) == wanted:
        return
    page._budget_reminder_state = wanted

    async def replace() -> None:
        try:
            service = _service(page)
            await service.cancel_all()
            for number, (when, title, body) in enumerate(wanted, start=1):
                await service.schedule(number, when=when, title=title, body=body)
        except Exception:
            page._budget_reminder_state = None  # try again at the next change

    page.run_task(replace)


def startup(page: ft.Page, data_mgr: Any, t: Callable[..., str], toast: Callable) -> None:
    sync(page, data_mgr, t)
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

    def time_changed(e) -> None:
        data_mgr.set_reminder_time(e.control.value)
        sync(page, data_mgr, t)

    # The PC app only shows reminders when it starts, so it has no time to choose
    extra: List[ft.Control] = []
    if mobile:
        times = [f"{hour:02d}:{minute:02d}" for hour in range(24) for minute in (0, 30)]
        extra.append(
            ft.Dropdown(
                label=t("rem_time"),
                value=data_mgr.reminder_time,
                options=[ft.DropdownOption(key=x, text=x) for x in sorted({*times, data_mgr.reminder_time})],
                menu_height=300,
                width=fs(160),
                on_select=time_changed,
            )
        )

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
