"""The bell at the top of both apps: what has come due and is not dealt with yet.

Notifications (to-do tasks, the evening check-in, food reminders, bills and payday) land here once their time
has come. A task stays until it is done or its date moves, the check-in until what it asks about is filled in,
the rest until cleared by hand or the day is over. The phone also gets the system notification; the PC app
also shows a popup, closing it leaves the entry here.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

import flet as ft

import reminders
from translations import nice_date
from ui_kit import heading

Translate = Callable[..., str]


def bell(
    page: ft.Page, data_mgr: Any, t: Translate, p: Dict[str, str], actions: Optional[reminders.Actions],
    *, color: str, size: float = 22,
) -> ft.Control:
    """The bell button with the number of entries on it. It keeps itself up to date (``reminders.watch``)."""
    count = ft.Text("", size=10, weight=ft.FontWeight.BOLD, color="#FFFFFF")
    badge = ft.Container(
        content=count, bgcolor=p.get("danger", "#DC2626"), border_radius=8, height=16, visible=False,
        padding=ft.Padding(4, 0, 4, 0), alignment=ft.Alignment.CENTER, right=1, top=1,
    )

    def refresh() -> None:
        try:
            number = len(reminders.inbox(data_mgr, t, datetime.now()))
        except Exception:  # the bell must never take the app down
            return
        shown = str(number) if number < 10 else "9+"
        if (badge.visible, count.value) == (bool(number), shown):
            return
        badge.visible, count.value = bool(number), shown
        try:
            badge.update()
        except Exception:  # not on screen (yet)
            pass

    button = ft.IconButton(
        icon=ft.Icons.NOTIFICATIONS_OUTLINED, icon_color=color, icon_size=size, tooltip=t("inbox_title"),
        on_click=lambda _e: open_inbox(page, data_mgr, t, p, actions, refresh),
    )
    refresh()
    page._budget_bell_refresh = refresh
    return ft.Stack([button, badge], width=size + 20, height=size + 20)


def open_inbox(
    page: ft.Page, data_mgr: Any, t: Translate, p: Dict[str, str], actions: Optional[reminders.Actions],
    refresh: Callable[[], None] = lambda: None,
) -> None:
    body = ft.Column([], tight=True, spacing=14, width=330, scroll=ft.ScrollMode.AUTO)

    def close(_e=None) -> None:
        page.pop_dialog()

    def fill() -> None:
        items = reminders.inbox(data_mgr, t, datetime.now())
        body.controls = [_row(item) for item in items] or [ft.Text(t("inbox_empty"), size=13, color=p["muted"])]

    def rebuild() -> None:
        fill()
        refresh()
        page.update()

    def then(action: Callable[[], None]) -> Callable[[Any], None]:
        def handler(_e) -> None:
            action()
            rebuild()
        return handler

    def leave(action: Callable[[], None]) -> Callable[[Any], None]:
        def handler(_e) -> None:
            close()
            action()
        return handler

    def _row(item: reminders.Item) -> ft.Control:
        when = nice_date(data_mgr.language, item.when.date()) + item.when.strftime(" %H:%M")
        lines: List[ft.Control] = [ft.Text(item.title, size=14, weight=ft.FontWeight.BOLD, color=p["text"])]
        if item.body:
            lines.append(ft.Text(item.body, size=12.5, color=p["text"]))
        lines.append(ft.Text(when, size=11, color=p["muted"]))
        buttons: List[ft.Control] = []
        if item.kind == "task" and actions is not None:
            task = next((x for x in data_mgr.todo_tasks if x.get("id") == item.task_id), None)
            if task is not None and not data_mgr.view_mode:  # an old period on screen changes nothing
                buttons += [
                    ft.FilledTonalButton(content=ft.Text(t("rem_done")), on_click=then(lambda i=item.task_id: actions.done(i))),
                    ft.TextButton(content=ft.Text(t("rem_tomorrow")), on_click=then(
                        lambda x=task: (reminders.snooze_tomorrow(data_mgr, x), actions.changed()))),
                ]
            buttons.append(ft.TextButton(content=ft.Text(t("rem_open")), on_click=leave(lambda i=item.task_id: actions.open(i))))
            buttons.append(ft.TextButton(content=ft.Text(t("inbox_clear")), on_click=then(lambda k=item.key: reminders.dismiss(data_mgr, k))))
        else:
            if item.kind == "food" and actions is not None:
                view = "today" if item.food == "dinner" else "body"
                buttons.append(ft.FilledTonalButton(content=ft.Text(t("rem_open")), on_click=leave(lambda v=view: actions.open_food(v))))
            buttons.append(ft.TextButton(content=ft.Text(t("inbox_clear")), on_click=then(lambda k=item.key: reminders.dismiss(data_mgr, k))))
        return ft.Column([*lines, ft.Row(buttons, spacing=4, wrap=True)], spacing=2, tight=True)

    fill()
    page.show_dialog(
        ft.AlertDialog(
            bgcolor=p.get("surface"),
            title=heading(ft.Icons.NOTIFICATIONS_ACTIVE_OUTLINED, ft.Text(t("inbox_title"), size=16, color=p["text"])),
            content=body,
            actions=[ft.TextButton(content=ft.Text(t("sync_tip_close")), on_click=close)],
        )
    )
