"""Sync screens and background syncing, shared by the PC and Android apps."""
from __future__ import annotations

import asyncio
import inspect
from datetime import datetime
from typing import Any, Callable, Dict, Optional

import flet as ft

import sync_crypto
import shared_projects
import sync_engine
from budget_data_manager import contrast_text_for_bg
from sync_cloud import CloudError
from ui_kit import heading

Translate = Callable[..., str]

CHECK_EVERY = 15  # seconds between looks for local changes
PULL_EVERY = 120  # seconds between looks for changes made elsewhere
MIN_PASSWORD = 8


class SyncController:
    """One per window. Runs at most one sync at a time."""

    def __init__(
        self, page: ft.Page, data_mgr: Any, t: Translate, refresh: Callable[[], None],
        palette: Optional[Callable[[], Dict[str, str]]] = None,
    ):
        self.page, self.data, self.t, self.refresh = page, data_mgr, t, refresh
        self.palette = palette
        self.told_signed_out = False
        self.engine = sync_engine.SyncEngine(data_mgr)
        self.lock = asyncio.Lock()
        self.state = ("idle", "")  # (translation suffix, time)
        self.listener: Optional[Callable[[], None]] = None  # the Settings block
        self.bar_listener: Optional[Callable[[], None]] = None  # the top bar button
        self.signed_in = self.engine.account is not None
        self.synced: Optional[bytes] = None  # local data as of the last successful sync
        self.last_pull = 0.0
        self.stopped = False
        self.drop_told: Optional[list] = None  # the data loss last shown, so the loop does not show it again
        self.on_shared: Optional[Callable[[list], None]] = None  # news from shared projects

    def stop(self) -> None:
        """The app is being rebuilt for another user."""
        self.stopped = True
        self.listener = self.bar_listener = None

    def _set(self, state: str, when: str = "") -> None:
        self.state = (state, when)
        if state in ("idle", "done"):
            self.told_signed_out = False
        signed_in = self.engine.account is not None
        if signed_in != self.signed_in:
            self.signed_in = signed_in
            self.refresh()  # the top bar gains or loses its button
        for name in ("listener", "bar_listener"):
            callback = getattr(self, name)
            if callback is not None:
                try:
                    callback()
                except Exception:  # the screen it belonged to is gone
                    setattr(self, name, None)

    def status_text(self) -> str:
        state, when = self.state
        return "" if state == "idle" else self.t("sync_state_" + state, time=when)

    def _dialog_open(self) -> bool:
        stack = getattr(self.page, "_dialogs", None)
        return any(getattr(d, "open", False) for d in getattr(stack, "controls", []))

    def tell_signed_out(self) -> None:
        """Say it once, and not on top of something the user is filling in."""
        if self.state[0] != "signed_out" or self.told_signed_out or self.palette is None or self._dialog_open():
            return
        self.told_signed_out = True
        page, t, p = self.page, self.t, self.palette()

        def sign_in(_e=None):
            page.pop_dialog()
            open_account_dialog(self, p, create=False)

        _dialog(
            page, p, t("sync_out_title"), ft.Icons.SYNC_PROBLEM_OUTLINED, [_text(p, t("sync_out_body"))],
            [ft.TextButton(content=ft.Text(t("sync_tip_close")), on_click=lambda _e: page.pop_dialog()),
             ft.FilledButton(content=ft.Text(t("sync_btn_sign_in")), on_click=sign_in)],
        )

    def tell_drop(self, drops: list) -> None:
        """Sync stopped because data would be lost: show what, once, and let the user decide."""
        if drops == self.drop_told or self.palette is None or self._dialog_open():
            return
        self.drop_told = drops
        page, t, p = self.page, self.t, self.palette()

        async def anyway(_e=None):
            page.pop_dialog()
            await self.run(manual=True, allow_drop=True)

        lines = [_text(p, t("sync_drop_body"))]
        lines += [_text(p, f"\u2022 {t('sync_kind_' + kind)}: {was} \u2192 {now}") for kind, was, now in drops]
        lines.append(_text(p, t("sync_drop_help")))
        _dialog(
            page, p, t("sync_drop_title"), ft.Icons.SHIELD_OUTLINED, lines,
            [ft.TextButton(content=ft.Text(t("sync_tip_close")), on_click=lambda _e: page.pop_dialog()),
             ft.TextButton(content=ft.Text(t("sync_drop_anyway"), color=p["danger"]), on_click=anyway)],
        )

    async def run(self, first: str = sync_engine.COMBINE, manual: bool = False, allow_drop: bool = False) -> bool:
        async with self.lock:
            if self.stopped or self.engine.account is None or self.data.damaged:
                return False
            self._set("busy")
            try:
                for _attempt in range(3):
                    before = self.engine.snapshot()
                    merged = await asyncio.to_thread(self.engine.exchange, before, first, True, allow_drop)
                    changed = _differs(before, merged)
                    # Do not redraw the screen under an open form: try again later.
                    if changed and not manual and self._dialog_open():
                        self._set("waiting")
                        return False
                    viewed = self.data.active_display_month if self.data.view_mode else None
                    if self.engine.apply(before, merged):
                        break
                else:
                    self._set("failed")
                    return False
                if changed:
                    if viewed and viewed in self.data.list_available_months():
                        self.data.load_month(viewed)
                    self.refresh()
                self.synced = self.engine.snapshot()
                await self._publish_shared()
                self.last_pull = asyncio.get_running_loop().time()
                self.drop_told = None
                self._set("done", datetime.now().strftime("%H:%M"))
                return True
            except sync_engine.DataDrop as err:
                self._set("paused")
                if manual:
                    self.drop_told = None  # "Sync now" shows it again
                self.tell_drop(err.drops)
            except CloudError as err:
                self._set(err.code if err.code in ("offline", "signed_out") else "failed")
            except sync_crypto.WrongKey:
                self._set("signed_out")
            except Exception:  # never let a background task take the app down
                self._set("failed")
            return False

    async def _publish_shared(self) -> None:
        """Send this account's purchases to the projects it shares. A failure waits for the next sync."""
        try:
            mine = [] if self.data.view_mode else shared_projects.to_publish(self.data)
            trips = shared_projects.Trips(self.engine)
            await asyncio.to_thread(trips.publish_all, mine)
            news: list = []
            settled = len(self.data.settled_debts)
            for share, _items in mine:
                try:
                    view = await asyncio.to_thread(trips.refresh, share, None)
                except shared_projects.Removed:
                    continue  # its screen says so and tidies up
                news += shared_projects.settle(self.data, share, view, self.t)
            if len(self.data.settled_debts) != settled and not self._dialog_open():
                self.refresh()
            if news and self.on_shared is not None:
                self.on_shared(news)
        except CloudError:
            pass

    async def loop(self) -> None:
        while not self.stopped:
            try:
                if self.engine.account is not None and not self.data.damaged:
                    if self.engine.needs_first_choice:
                        self._set("choose")
                    else:
                        due = asyncio.get_running_loop().time() - self.last_pull >= PULL_EVERY
                        if due or self.engine.snapshot() != self.synced:
                            await self.run()
                        self.tell_signed_out()
            except Exception:
                self._set("failed")
            await asyncio.sleep(CHECK_EVERY)


def _differs(before: bytes, after: bytes) -> bool:
    return sync_engine.content_of(before) != sync_engine.content_of(after)


def start(
    page: ft.Page, data_mgr: Any, t: Translate, refresh: Callable[[], None],
    palette: Optional[Callable[[], Dict[str, str]]] = None,
) -> SyncController:
    """Call once at start-up. Does nothing visible until someone signs in."""
    controller = SyncController(page, data_mgr, t, refresh, palette)
    page._budget_sync = controller

    before = getattr(page, "on_app_lifecycle_state_change", None)  # the app's own handler keeps working

    async def on_lifecycle(e) -> None:
        if inspect.iscoroutinefunction(before):
            await before(e)
        if "resume" in str(getattr(e, "state", "")).lower():
            await controller.run()
            controller.tell_signed_out()

    page.on_app_lifecycle_state_change = on_lifecycle
    page.run_task(controller.loop)
    return controller


# --- dialogs ---

def _dialog(page: ft.Page, p: Dict[str, str], title: str, icon: str, body: list, actions: list) -> None:
    page.show_dialog(
        ft.AlertDialog(
            modal=True,
            bgcolor=p.get("surface"),
            title=heading(icon, ft.Text(title, size=16, weight=ft.FontWeight.BOLD, color=p["text"])),
            content=ft.Column(body, tight=True, spacing=10, width=320),
            scrollable=True,
            actions=actions,
        )
    )


def _text(p: Dict[str, str], value: str, **kwargs) -> ft.Text:
    kwargs.setdefault("color", p["text"])
    return ft.Text(value, size=12.5, **kwargs)


def open_account_dialog(
    controller: SyncController, p: Dict[str, str], *, create: bool, first: Optional[str] = None
) -> None:
    """`first` skips the question about existing data (used from the first-start screen)."""
    page, t = controller.page, controller.t
    email = ft.TextField(label=t("sync_email"), autofocus=True, keyboard_type=ft.KeyboardType.EMAIL)
    password = ft.TextField(label=t("sync_password"), password=True, can_reveal_password=True)
    if not create and controller.engine.account:
        email.value, email.autofocus, password.autofocus = controller.engine.account["email"], False, True
    again = ft.TextField(label=t("sync_password_again"), password=True, can_reveal_password=True)
    error = _text(p, "", color=p["danger_text"])
    submit = ft.FilledButton(content=ft.Text(t("sync_btn_create" if create else "sync_btn_sign_in")))

    def say(message: str, color: str = "") -> None:
        error.value, error.color = message, color or p["danger"]
        error.update()

    async def go(_e=None):
        address, secret = (email.value or "").strip(), password.value or ""
        if "@" not in address or not secret:
            say(t("sync_err_fill"))
            return
        if create and len(secret) < MIN_PASSWORD:
            say(t("sync_err_short", n=MIN_PASSWORD))
            return
        if create and secret != (again.value or ""):
            say(t("sync_err_match"))
            return
        submit.disabled = True
        submit.update()
        say(t("sync_state_busy"), p["muted"])
        try:
            async with controller.lock:
                method = controller.engine.sign_up if create else controller.engine.sign_in
                recovery = await asyncio.to_thread(method, address, secret)
        except sync_crypto.WrongKey:
            failure = t("sync_err_bad_login")
        except CloudError as err:
            known = ("offline", "bad_login", "not_invited", "exists")
            failure = t("sync_err_" + (err.code if err.code in known else "server"))
        except Exception as err:
            failure = f"{t('sync_err_server')} ({type(err).__name__})"
        else:
            page.pop_dialog()
            await _signed_in(controller, p, recovery, first)
            return
        submit.disabled = False
        submit.update()
        say(failure)

    submit.on_click = go
    password.on_submit = go
    again.on_submit = go
    body = [_text(p, t("sync_create_note" if create else "sync_sign_in_note"), color=p["muted"]), email, password]
    if create:
        body.append(again)
    body.append(error)
    if not create:
        def forgot(_e=None):
            page.pop_dialog()
            open_forgot_dialog(controller, p, (email.value or "").strip(), first=first)

        body.append(ft.TextButton(content=ft.Text(t("sync_btn_forgot"), size=12.5), on_click=forgot))
    _dialog(
        page, p, t("sync_btn_create" if create else "sync_btn_sign_in"), ft.Icons.CLOUD_SYNC_OUTLINED, body,
        [ft.TextButton(content=ft.Text(t("cal_cancel")), on_click=lambda _e: page.pop_dialog()), submit],
    )


async def _signed_in(
    controller: SyncController, p: Dict[str, str], recovery: Optional[str], first: Optional[str]
) -> None:
    page, t = controller.page, controller.t
    controller._set("idle")
    if recovery:
        show_recovery_key(controller, p, recovery)
    elif not controller.engine.needs_first_choice:
        await controller.run(manual=True)  # the same account as before
    elif first:
        if not await controller.run(first, manual=True):
            controller.engine.sign_out()
            _dialog(page, p, t("sync_btn_sign_in"), ft.Icons.CLOUD_OFF_OUTLINED,
                    [_text(p, t("sync_err_offline"))],
                    [ft.TextButton(content=ft.Text(t("cal_cancel")), on_click=lambda _e: page.pop_dialog())])
    else:
        open_first_choice(controller, p)


def _reset_failure(t: Translate, err: Exception) -> str:
    if isinstance(err, sync_crypto.WrongKey):
        return t("sync_err_recovery")
    if isinstance(err, CloudError):
        known = ("offline", "bad_code", "too_soon")
        return t("sync_err_" + (err.code if err.code in known else "server"))
    return f"{t('sync_err_server')} ({type(err).__name__})"


def open_forgot_dialog(
    controller: SyncController, p: Dict[str, str], address: str = "", *, first: Optional[str] = None
) -> None:
    """Step 1: send a code to the email address."""
    page, t = controller.page, controller.t
    email = ft.TextField(label=t("sync_email"), value=address, autofocus=True,
                         keyboard_type=ft.KeyboardType.EMAIL)
    error = _text(p, "", color=p["danger_text"])
    submit = ft.FilledButton(content=ft.Text(t("sync_btn_send_code")))

    def say(message: str, color: str = "") -> None:
        error.value, error.color = message, color or p["danger"]
        error.update()

    async def go(_e=None):
        target = (email.value or "").strip()
        if "@" not in target:
            say(t("sync_err_email"))
            return
        submit.disabled = True
        submit.update()
        say(t("sync_state_busy"), p["muted"])
        try:
            await asyncio.to_thread(controller.engine.send_reset_code, target)
        except Exception as err:
            submit.disabled = False
            submit.update()
            say(_reset_failure(t, err))
            return
        page.pop_dialog()
        _open_reset_dialog(controller, p, target, first)

    submit.on_click = go
    email.on_submit = go
    _dialog(
        page, p, t("sync_forgot_title"), ft.Icons.LOCK_RESET_OUTLINED,
        [_text(p, t("sync_forgot_note"), color=p["muted"]), _text(p, t("sync_forgot_sender")), email, error],
        [ft.TextButton(content=ft.Text(t("cal_cancel")), on_click=lambda _e: page.pop_dialog()), submit],
    )


def _open_reset_dialog(controller: SyncController, p: Dict[str, str], email: str, first: Optional[str]) -> None:
    """Step 2: the code, the recovery key and the new password."""
    page, t = controller.page, controller.t
    code = ft.TextField(label=t("sync_code"), autofocus=True, keyboard_type=ft.KeyboardType.NUMBER)
    recovery = ft.TextField(label=t("sync_recovery_label"))
    password = ft.TextField(label=t("sync_password_new"), password=True, can_reveal_password=True)
    again = ft.TextField(label=t("sync_password_again"), password=True, can_reveal_password=True)
    error = _text(p, "", color=p["danger_text"])
    submit = ft.FilledButton(content=ft.Text(t("sync_btn_password")))
    session: Dict[str, Dict[str, str]] = {}

    def toggle(_e=None):
        recovery.disabled = lost.value
        warning.visible = lost.value
        recovery.update()
        warning.update()

    lost = ft.Checkbox(label=t("sync_lost_key"), value=False, on_change=toggle)
    warning = _text(p, t("sync_lost_key_note"), color=p["warning_text"], visible=False)

    def say(message: str, color: str = "") -> None:
        error.value, error.color = message, color or p["danger"]
        error.update()

    async def go(_e=None):
        secret = password.value or ""
        key = None if lost.value else (recovery.value or "").strip()
        if not (code.value or "").strip() or key == "":
            say(t("sync_err_reset_fill"))
            return
        if len(secret) < MIN_PASSWORD:
            say(t("sync_err_short", n=MIN_PASSWORD))
            return
        if secret != (again.value or ""):
            say(t("sync_err_match"))
            return
        submit.disabled = True
        submit.update()
        say(t("sync_state_busy"), p["muted"])
        try:
            async with controller.lock:
                if "now" not in session:
                    session["now"] = await asyncio.to_thread(controller.engine.check_reset_code, email, code.value)
                    code.disabled = True
                    code.update()
                made = await asyncio.to_thread(
                    controller.engine.reset_password, email, session["now"], secret, key)
        except Exception as err:
            submit.disabled = False
            submit.update()
            say(_reset_failure(t, err))
            return
        page.pop_dialog()
        await _signed_in(controller, p, made, first)

    submit.on_click = go
    again.on_submit = go
    body = [_text(p, t("sync_code_sent"), color=p["muted"]), _text(p, t("sync_forgot_sender")), code, recovery]
    if first is None:  # on the first-start screen this device has no data to start over from
        body += [lost, warning]
    body += [password, again, error]
    _dialog(
        page, p, t("sync_forgot_title"), ft.Icons.LOCK_RESET_OUTLINED, body,
        [ft.TextButton(content=ft.Text(t("cal_cancel")), on_click=lambda _e: page.pop_dialog()), submit],
    )


def show_recovery_key(controller: SyncController, p: Dict[str, str], key: str) -> None:
    page, t = controller.page, controller.t
    copied = _text(p, "", color=p["success_text"])

    async def copy(_e=None):
        clipboard = getattr(page, "_budget_clipboard", None)
        if clipboard is None:
            clipboard = page._budget_clipboard = ft.Clipboard()
            page.services.append(clipboard)
        await clipboard.set(key)
        copied.value = t("sync_copied")
        copied.update()

    async def done(_e=None):
        page.pop_dialog()
        await controller.run(manual=True)

    _dialog(
        page, p, t("sync_recovery_title"), ft.Icons.KEY_OUTLINED,
        [
            _text(p, t("sync_recovery_body")),
            ft.Text(key, size=15, weight=ft.FontWeight.BOLD, selectable=True, color=p["text"]),
            copied,
        ],
        [
            ft.TextButton(content=ft.Text(t("sync_btn_copy")), on_click=copy),
            ft.FilledButton(content=ft.Text(t("sync_btn_saved")), on_click=done),
        ],
    )


def open_password_dialog(controller: SyncController, p: Dict[str, str]) -> None:
    page, t = controller.page, controller.t
    password = ft.TextField(label=t("sync_password_new"), password=True, can_reveal_password=True, autofocus=True)
    again = ft.TextField(label=t("sync_password_again"), password=True, can_reveal_password=True)
    error = _text(p, "", color=p["danger_text"])
    submit = ft.FilledButton(content=ft.Text(t("sync_btn_password")))

    def say(message: str, color: str = "") -> None:
        error.value, error.color = message, color or p["danger"]
        error.update()

    async def go(_e=None):
        secret = password.value or ""
        if len(secret) < MIN_PASSWORD:
            say(t("sync_err_short", n=MIN_PASSWORD))
            return
        if secret != (again.value or ""):
            say(t("sync_err_match"))
            return
        submit.disabled = True
        submit.update()
        say(t("sync_state_busy"), p["muted"])
        try:
            async with controller.lock:
                await asyncio.to_thread(controller.engine.change_password, secret)
        except CloudError as err:
            failure = t("sync_state_signed_out" if err.code == "signed_out" else
                        "sync_err_offline" if err.code == "offline" else "sync_err_server")
        except Exception as err:
            failure = f"{t('sync_err_server')} ({type(err).__name__})"
        else:
            page.pop_dialog()
            _dialog(page, p, t("sync_btn_password"), ft.Icons.CHECK_CIRCLE_OUTLINE,
                    [_text(p, t("sync_password_done"))],
                    [ft.FilledButton(content=ft.Text(t("sync_tip_close")), on_click=lambda _e: page.pop_dialog())])
            return
        submit.disabled = False
        submit.update()
        say(failure)

    submit.on_click = go
    again.on_submit = go
    _dialog(
        page, p, t("sync_btn_password"), ft.Icons.LOCK_RESET_OUTLINED,
        [_text(p, t("sync_password_note"), color=p["muted"]), password, again, error],
        [ft.TextButton(content=ft.Text(t("cal_cancel")), on_click=lambda _e: page.pop_dialog()), submit],
    )


def open_first_choice(controller: SyncController, p: Dict[str, str]) -> None:
    page, t = controller.page, controller.t

    def pick(first: str):
        async def handler(_e=None):
            page.pop_dialog()
            await controller.run(first, manual=True)

        return handler

    options = []
    for first, name in (
        (sync_engine.USE_CLOUD, "cloud"), (sync_engine.USE_DEVICE, "device"), (sync_engine.COMBINE, "combine"),
    ):
        options.append(
            ft.OutlinedButton(content=ft.Text(t(f"sync_use_{name}"), size=12.5), on_click=pick(first), width=300)
        )
        options.append(_text(p, t(f"sync_use_{name}_note"), color=p["muted"]))
    _dialog(
        page, p, t("sync_choice_title"), ft.Icons.MERGE_ROUNDED,
        [_text(p, t("sync_choice_body")), *options],
        [ft.TextButton(content=ft.Text(t("cal_cancel")), on_click=lambda _e: page.pop_dialog())],
    )


def show_account_tip(page: ft.Page, p: Dict[str, str], t: Translate) -> None:
    """After the first-start screen: say once that an account is available."""
    controller = getattr(page, "_budget_sync", None)
    if controller is None or controller.engine.account is not None:
        return
    _dialog(
        page, p, t("sync_tip_title"), ft.Icons.CLOUD_SYNC_OUTLINED, [_text(p, t("sync_tip_body"))],
        [ft.FilledButton(content=ft.Text(t("sync_tip_close")), on_click=lambda _e: page.pop_dialog())],
    )


# --- top bar button ---

def bar_button(
    page: ft.Page, p: Dict[str, str], t: Translate, *, color: str, size: Optional[float] = None,
    style: Optional[ft.ButtonStyle] = None,
) -> Optional[ft.IconButton]:
    """Icon-only "Sync now" for the top bar. None until someone has signed in."""
    controller: Optional[SyncController] = getattr(page, "_budget_sync", None)
    if controller is None or not controller.signed_in:
        return None
    button = ft.IconButton(icon_size=size, style=style)
    flash = {"done": False}

    def paint() -> None:
        state = controller.state[0]
        if state in ("offline", "failed", "signed_out", "choose"):
            button.icon, button.icon_color = ft.Icons.SYNC_PROBLEM_OUTLINED, p["warning"]
        elif state == "busy":
            button.icon, button.icon_color = ft.Icons.SYNC_ROUNDED, p["primary"]
        elif flash["done"]:
            button.icon, button.icon_color = ft.Icons.CLOUD_DONE_OUTLINED, p["success"]
        else:
            button.icon, button.icon_color = ft.Icons.SYNC_ROUNDED, color
        status = controller.status_text()
        button.tooltip = t("sync_btn_now") + (f"\n{status}" if status else "")

    def redraw() -> None:
        paint()
        button.update()

    async def press(_e=None) -> None:
        if controller.engine.needs_first_choice:
            open_first_choice(controller, p)
        elif controller.state[0] == "signed_out":
            open_account_dialog(controller, p, create=False)
        elif not controller.lock.locked() and await controller.run(manual=True):
            flash["done"] = True
            _try(redraw)
            await asyncio.sleep(1.5)
            flash["done"] = False
            _try(redraw)

    button.on_click = press
    paint()
    controller.bar_listener = redraw
    return button


def _try(action: Callable[[], None]) -> None:
    try:
        action()
    except Exception:  # the bar was rebuilt in the meantime
        pass


# --- settings block ---

def build_sync_section(
    page: ft.Page, p: Dict[str, str], t: Translate, *, mobile: bool, fs: Callable[[float], float] = lambda x: x
) -> ft.Control:
    controller: Optional[SyncController] = getattr(page, "_budget_sync", None)
    box = ft.Column([], spacing=6)
    if controller is None:
        return box

    def button(key: str, handler, filled: bool = False) -> ft.Control:
        label = ft.Text(t(key), size=fs(11.5))
        if filled:
            return ft.FilledButton(content=label, bgcolor=p["primary"], color=contrast_text_for_bg(p["primary"]), on_click=handler)
        return ft.OutlinedButton(content=label, on_click=handler)

    async def sync_now(_e=None):
        await controller.run(manual=True)

    async def sign_out(_e=None):
        async with controller.lock:
            controller.engine.sign_out()
            controller.synced = None
            controller._set("idle")

    def fill() -> None:
        title = ft.Text(t("sync_section"), size=fs(13), weight=ft.FontWeight.BOLD,
                        color=p["primary_text"] if mobile else p["text"])
        account = controller.engine.account
        if account is None:
            rows = [
                ft.Text(t("sync_intro"), size=fs(11.5), color=p["muted"]),
                ft.Row(
                    [
                        button("sync_btn_sign_in", lambda _e: open_account_dialog(controller, p, create=False), True),
                        button("sync_btn_create", lambda _e: open_account_dialog(controller, p, create=True)),
                    ],
                    spacing=8, wrap=True,
                ),
            ]
        else:
            if controller.engine.needs_first_choice:
                main = button("sync_btn_finish", lambda _e: open_first_choice(controller, p), True)
            else:
                main = button("sync_btn_now", sync_now, True)
            actions = [main, button("sync_btn_sign_out", sign_out)]
            if controller.state[0] != "signed_out":
                actions.insert(1, button("sync_btn_password", lambda _e: open_password_dialog(controller, p)))
            if controller.state[0] == "signed_out":
                actions.insert(0, button(
                    "sync_btn_sign_in", lambda _e: open_account_dialog(controller, p, create=False), True))
            rows = [
                ft.Text(t("sync_signed_in", email=account["email"]), size=fs(12), color=p["text"]),
                ft.Row(actions, spacing=8, wrap=True),
                ft.Text(controller.status_text(), size=fs(11.5), color=p["muted"]),
            ]
        box.controls = [title, *rows]

    def redraw() -> None:
        fill()
        box.update()

    fill()
    controller.listener = redraw
    return box
