"""Switching between the people who use this device, shared by the PC and Android apps."""
from __future__ import annotations

from typing import Callable, Dict, List, Optional

import flet as ft

import profiles
from charts import hue as tone
from ui_kit import heading

Translate = Callable[..., str]


def _name(t: Translate, user: Dict[str, str]) -> str:
    return user["name"] or t("users_first")


async def _restart(page: ft.Page, change: Callable[[], None]) -> None:
    """Apply `change` to the user list, then rebuild the whole app for the active user."""
    controller = getattr(page, "_budget_sync", None)
    if controller is not None:
        async with controller.lock:  # never switch in the middle of a sync
            controller.stop()
    change()
    while page.pop_dialog() is not None:
        pass
    page.controls.clear()
    page.overlay.clear()
    page.appbar = page.navigation_bar = page.floating_action_button = None
    page._budget_reminder_state = None
    page._budget_switched = True  # no second update check
    page._budget_restart()


def _swatches(chosen: List[str], on_pick: Callable[[], None]) -> ft.Control:
    """A row of colours to pick from; ``chosen[0]`` is the one picked."""
    dots: List[ft.Container] = []

    def paint() -> None:
        for dot, color in zip(dots, profiles.COLORS):
            on = color == chosen[0]
            dot.border = ft.Border.all(3, "#FFFFFF" if on else "transparent")
            dot.shadow = ft.BoxShadow(blur_radius=4, color=tone(color)) if on else None

    def pick(color: str):
        def handler(_e) -> None:
            chosen[0] = color
            paint()
            on_pick()
        return handler

    for color in profiles.COLORS:
        dots.append(ft.Container(width=30, height=30, border_radius=15, bgcolor=tone(color), ink=True, on_click=pick(color)))
    paint()
    return ft.Row(dots, wrap=True, spacing=8, run_spacing=8)


def _ask_name(page: ft.Page, p: Dict[str, str], t: Translate, title: str, value: str, done, color: str = "") -> None:
    field = ft.TextField(label=t("users_name"), value=value, autofocus=True, max_length=profiles.NAME_LIMIT)
    chosen = [color or profiles.COLORS[0]]
    swatches = _swatches(chosen, lambda: page.update())

    async def save(_e=None):
        if not (field.value or "").strip():
            return
        page.pop_dialog()
        await done(field.value, chosen[0])

    field.on_submit = save
    page.show_dialog(
        ft.AlertDialog(
            modal=True,
            bgcolor=p.get("surface"),
            title=heading(ft.Icons.PERSON_ADD_ALT_OUTLINED, ft.Text(title, size=16, color=p["text"])),
            content=ft.Column([field, ft.Text(t("users_color"), size=12, color=p["muted"]), swatches], tight=True, spacing=10, width=300),
            actions=[
                ft.TextButton(content=ft.Text(t("cal_cancel")), on_click=lambda _e: page.pop_dialog()),
                ft.FilledButton(content=ft.Text(t("users_save")), on_click=save),
            ],
        )
    )


def open_switcher(page: ft.Page, p: Dict[str, str], t: Translate) -> None:
    root = page._budget_root
    data = profiles.load(root)

    def switch_to(user_id: str):
        async def handler(_e=None):
            await _restart(page, lambda: profiles.switch(root, user_id))

        return handler

    def ask_remove(user: Dict[str, str]):
        def handler(_e=None):
            def confirm(_ev):
                page.pop_dialog()
                page.pop_dialog()
                profiles.remove(root, user["id"])
                open_switcher(page, p, t)

            page.show_dialog(
                ft.AlertDialog(
                    modal=True,
                    bgcolor=p.get("surface"),
                    title=ft.Text(t("users_remove_title", name=_name(t, user)), size=16, color=p["text"]),
                    content=ft.Text(t("users_remove_body"), size=12.5, color=p["text"]),
                    actions=[
                        ft.TextButton(content=ft.Text(t("cal_cancel")), on_click=lambda _ev: page.pop_dialog()),
                        ft.FilledButton(content=ft.Text(t("users_remove")), on_click=confirm),
                    ],
                )
            )

        return handler

    async def add_user(name: str, color: str):
        language = page._budget_language()
        await _restart(page, lambda: profiles.add(root, name, language, color))

    async def rename_active(name: str, color: str):
        profiles.rename(root, data["active"], name, color)
        page.pop_dialog()
        open_switcher(page, p, t)

    rows = []
    for user in data["users"]:
        active = user["id"] == data["active"]
        items = [
            ft.OutlinedButton(
                content=ft.Row(
                    [
                        ft.Icon(ft.Icons.CHECK_CIRCLE if active else ft.Icons.PERSON, size=18, color=tone(user["color"])),
                        ft.Text(_name(t, user), size=13, color=p["text"], expand=True,
                                max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                    ],
                    spacing=10,
                ),
                expand=True,
                on_click=None if active else switch_to(user["id"]),
            )
        ]
        if active:
            items.append(ft.IconButton(
                icon=ft.Icons.EDIT_OUTLINED, icon_size=18, tooltip=t("users_rename"),
                on_click=lambda _e, u=user: _ask_name(page, p, t, t("users_rename"), u["name"], rename_active, u["color"])))
        elif user["id"] != profiles.MAIN:
            items.append(ft.IconButton(
                icon=ft.Icons.DELETE_OUTLINE, icon_size=18, tooltip=t("users_remove"), on_click=ask_remove(user)))
        rows.append(ft.Row(items, spacing=4))

    page.show_dialog(
        ft.AlertDialog(
            bgcolor=p.get("surface"),
            title=heading(ft.Icons.PEOPLE_OUTLINE, ft.Text(t("users_section"), size=16, color=p["text"])),
            content=ft.Column(
                [ft.Text(t("users_note"), size=12, color=p["muted"]), *rows], tight=True, spacing=8, width=320),
            scrollable=True,
            actions=[
                ft.TextButton(content=ft.Text(t("cal_cancel")), on_click=lambda _e: page.pop_dialog()),
                ft.FilledButton(
                    content=ft.Text(t("users_add")),
                    on_click=lambda _e: _ask_name(page, p, t, t("users_add"), "", add_user, profiles.next_color(data["users"]))),
            ],
        )
    )


def several(page: ft.Page) -> bool:
    root = getattr(page, "_budget_root", None)
    return root is not None and len(profiles.users(root)) > 1


def bar_button(
    page: ft.Page, p: Dict[str, str], t: Translate, *, color: str, size: float = 20, font: float = 12.5,
    name_width: float = 160, show_name: bool = True,
) -> Optional[ft.Control]:
    """Top-bar shortcut, only once there is someone to switch to: the icon, in the person's own colour, and
    (on PC) whose data is open. A long name is cut short at ``name_width`` pixels. Without the name, as on the
    phone, the colour is what tells people apart."""
    if not several(page):
        return None
    data = profiles.load(page._budget_root)
    current = next(u for u in data["users"] if u["id"] == data["active"])
    name = _name(t, current)
    return ft.Container(
        content=ft.Row(
            [
                ft.Icon(ft.Icons.ACCOUNT_CIRCLE if not show_name else ft.Icons.PERSON, color=tone(current["color"]), size=size),
                *([ft.Text(
                    name, size=font, weight=ft.FontWeight.W_600, color=color, no_wrap=True, max_lines=1,
                    overflow=ft.TextOverflow.ELLIPSIS,
                    # about the name's own width, so a short name leaves no gap; never wider than name_width
                    width=min(name_width, len(name) * font * 0.56 + 4),
                )] if show_name else []),
            ],
            spacing=5,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=ft.Padding(6, 4, 8, 4),
        border_radius=6,
        ink=True,
        tooltip=f"{t('users_section')}\n{name}",
        on_click=lambda _e: open_switcher(page, p, t),
    )


def build_users_section(
    page: ft.Page, p: Dict[str, str], t: Translate, *, mobile: bool, fs: Callable[[float], float] = lambda x: x
) -> ft.Control:
    data = profiles.load(page._budget_root)
    current = next(u for u in data["users"] if u["id"] == data["active"])
    return ft.Column(
        [
            ft.Text(t("users_section"), size=fs(13), weight=ft.FontWeight.BOLD,
                    color=p["primary_text"] if mobile else p["text"]),
            ft.Text(t("users_current", name=_name(t, current)), size=fs(12), color=p["text"]),
            ft.Row(
                [ft.OutlinedButton(content=ft.Text(t("users_manage"), size=fs(11.5)),
                                   on_click=lambda _e: open_switcher(page, p, t))],
            ),
        ],
        spacing=6,
    )
