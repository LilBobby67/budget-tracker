"""An optional PIN in front of the app. It stops someone holding the phone from looking; it does not encrypt
the data. The PIN and the recovery code are kept only as salted hashes, on this device (never synced)."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any, Callable, Dict, List, Optional

import flet as ft

from budget_data_manager import contrast_text_for_bg
from storage import write_atomic
from sync_cloud import CloudError

LOCK_FILE = "lock.json"
ROUNDS = 100_000
RELOCK_AFTER = 60  # seconds away; shorter would lock while a photo is being picked
TRIES, WAIT = 5, 30  # after this many wrong ones, this many seconds' pause
_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _path(folder: str) -> str:
    return os.path.join(folder, LOCK_FILE)


def _load(folder: str) -> Optional[Dict[str, str]]:
    try:
        with open(_path(folder), encoding="utf-8") as f:
            saved = json.load(f)
        return saved if {"salt", "pin", "recovery"} <= set(saved) else None
    except (OSError, ValueError, TypeError):
        return None


def _hash(salt: str, text: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", text.encode("utf-8"), bytes.fromhex(salt), ROUNDS).hex()


def _plain(code: str) -> str:
    return "".join(c for c in str(code).upper() if c.isalnum())


def is_on(folder: str) -> bool:
    return _load(folder) is not None


def valid_pin(pin: str) -> bool:
    return pin.isdigit() and 4 <= len(pin) <= 8


def set_pin(folder: str, pin: str) -> str:
    """Turn the lock on. Returns the recovery code, which is shown once."""
    if not valid_pin(pin):
        raise ValueError("pin")
    salt = secrets.token_hex(16)
    code = "".join(secrets.choice(_LETTERS) for _ in range(12))
    write_atomic(_path(folder), json.dumps({"salt": salt, "pin": _hash(salt, pin), "recovery": _hash(salt, code)}))
    return "-".join(code[i:i + 4] for i in range(0, 12, 4))


def check_pin(folder: str, pin: str) -> bool:
    saved = _load(folder)
    return saved is not None and hmac.compare_digest(saved["pin"], _hash(saved["salt"], pin))


def check_recovery(folder: str, code: str) -> bool:
    saved = _load(folder)
    return saved is not None and hmac.compare_digest(saved["recovery"], _hash(saved["salt"], _plain(code)))


def turn_off(folder: str) -> None:
    try:
        os.remove(_path(folder))
    except FileNotFoundError:
        pass


# --- screens ---

def locked(page: Any) -> bool:
    return getattr(page, "_budget_locked", False) is True


def _number_field(t, p, label: str, **kw) -> ft.TextField:
    return ft.TextField(label=t(label), password=True, keyboard_type=ft.KeyboardType.NUMBER, max_length=8,
                        color=p["text"], text_align=ft.TextAlign.CENTER, **kw)


def _button(p, label: str, on_click) -> ft.FilledButton:
    return ft.FilledButton(content=ft.Text(label, weight=ft.FontWeight.W_600), bgcolor=p["primary"],
                           color=contrast_text_for_bg(p["primary"]), height=44, on_click=on_click)


def show_lock(page: ft.Page, folder: str, t: Callable[..., str], p: Dict[str, str],
              extra: Optional[List[ft.Control]] = None,
              password_is_right: Optional[Callable[[str], bool]] = None) -> None:
    """Cover the app until the PIN is typed. ``page._budget_after_unlock`` runs once it is.
    ``password_is_right`` (given when signed in to sync) is a second way past a forgotten PIN."""
    if locked(page) or not is_on(folder):
        return
    page._budget_locked = True
    wrong: List[float] = [0, 0.0]  # tries so far, when another is allowed
    pin = _number_field(t, p, "lock_pin", autofocus=True)
    code = ft.TextField(label=t("lock_recovery"), color=p["text"], visible=False, autocorrect=False)

    password = ft.TextField(label=t("lock_password"), color=p["text"], password=True, can_reveal_password=True,
                            visible=False)

    def open_up() -> None:
        page._budget_locked = False
        page.pop_dialog()
        then, page._budget_after_unlock = getattr(page, "_budget_after_unlock", None), None
        if callable(then):
            then()

    def refuse(field: ft.TextField, text: str) -> None:
        field.error = text
        pin.value = ""
        page.update()

    def count_wrong(field: ft.TextField) -> None:
        wrong[0] += 1
        if wrong[0] % TRIES == 0:
            wrong[1] = time.monotonic() + WAIT
        refuse(field, t("lock_wrong"))

    async def try_it(_e=None) -> None:
        field = pin if not code.visible else password if password.value else code
        if time.monotonic() < wrong[1]:
            return refuse(field, t("lock_wait", n=int(wrong[1] - time.monotonic()) + 1))
        if field is pin:
            right = check_pin(folder, pin.value or "")
        elif field is code:
            right = check_recovery(folder, code.value or "")
        else:
            try:
                right = await asyncio.to_thread(password_is_right, password.value)
            except CloudError as err:
                return refuse(password, t("lock_offline" if err.code == "offline" else "lock_server"))
        if not right:
            return count_wrong(field)
        if locked(page):
            if field is not pin:
                turn_off(folder)  # the PIN is forgotten: a new one is set in Settings
            open_up()

    def forgot(_e=None) -> None:
        code.visible, pin.visible = True, False
        password.visible = password_is_right is not None
        page.update()

    def back_pressed(_e=None) -> None:
        if locked(page):  # Android's back button may close a dialog: put the lock straight back
            page._budget_locked = False
            show_lock(page, folder, t, p, extra, password_is_right)

    pin.on_submit = code.on_submit = password.on_submit = try_it
    body = ft.Column(
        [ft.Icon(ft.Icons.LOCK_OUTLINE_ROUNDED, size=48, color=p["primary_text"]),
         ft.Text("Quillo", size=20, weight=ft.FontWeight.BOLD, color=p["text"]), pin, code, password,
         _button(p, t("lock_open"), try_it),
         ft.TextButton(content=ft.Text(t("lock_forgot")), on_click=forgot), *(extra or [])],
        spacing=12, tight=True, width=260, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        alignment=ft.MainAxisAlignment.CENTER, scroll=ft.ScrollMode.ADAPTIVE,
    )
    page.show_dialog(ft.AlertDialog(
        modal=True, bgcolor=p["bg"], barrier_color=p["bg"],  # nothing shows round it when a window grows inset_padding=ft.Padding(0, 0, 0, 0), content_padding=ft.Padding(0, 0, 0, 0),
        shape=ft.RoundedRectangleBorder(radius=0), on_dismiss=back_pressed,
        content=ft.Container(content=body, alignment=ft.Alignment.CENTER, width=page.width or 400,
                             height=page.height or 800),
    ))


def build_lock_section(page: ft.Page, folder: str, t: Callable[..., str], p: Dict[str, str],
                       redraw: Callable[[], None]) -> ft.Control:
    """The Settings box: turn the PIN on or off."""
    note = ft.Text(t("lock_help"), size=12, color=p["muted"])
    box = ft.Column([note], spacing=10, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    if is_on(folder):
        current = _number_field(t, p, "lock_pin", dense=True)

        def off(_e=None):
            if not check_pin(folder, current.value or ""):
                current.error = t("lock_wrong")
                page.update()
                return
            turn_off(folder)
            redraw()

        box.controls += [ft.Text(t("lock_is_on"), size=13, color=p["text"]), current, _button(p, t("lock_turn_off"), off)]
        return box

    first, again = _number_field(t, p, "lock_new", dense=True), _number_field(t, p, "lock_again", dense=True)

    def on(_e=None):
        first.error = again.error = None
        if not valid_pin(first.value or ""):
            first.error = t("lock_digits")
        elif first.value != again.value:
            again.error = t("lock_differ")
        else:
            code = set_pin(folder, first.value)
            box.controls = [ft.Text(t("lock_write_down"), size=13, color=p["text"]),
                            ft.Text(code, size=22, weight=ft.FontWeight.BOLD, color=p["text"], selectable=True,
                                    text_align=ft.TextAlign.CENTER),
                            _button(p, t("lock_written"), lambda _e: redraw())]
        page.update()

    box.controls += [first, again, _button(p, t("lock_turn_on"), on)]
    return box
