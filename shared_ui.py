"""The phone screens of shared projects: share, join with a code, and everyone's purchases with filters."""
from __future__ import annotations

import asyncio
from typing import Any, Callable, Dict, List, Optional

import flet as ft

import shared_projects as sp
from budget_data_manager import contrast_text_for_bg, parse_amount
from sync_cloud import CloudError
from translations import nice_date, tr_category


def _error(t: Callable[..., str], err: Exception) -> str:
    if isinstance(err, sp.BadCode):
        return t("trip_err_code")
    if isinstance(err, sp.Removed):
        return t("trip_err_removed")
    code = getattr(err, "code", "")
    if "PGRST205" in str(err):
        return t("trip_err_server_setup")
    return t("trip_err_offline" if code == "offline" else "trip_err_signed_out" if code == "signed_out" else "trip_err_server")


def _signed_in(page: ft.Page) -> Optional[Any]:
    controller = getattr(page, "_budget_sync", None)
    return controller if controller and controller.engine.account else None


async def _locked(controller, work: Callable[..., Any], *args: Any) -> Any:
    """Server work off the screen's thread, never at the same time as a sync."""
    async with controller.lock:
        return await asyncio.to_thread(work, *args)


def _primary(p, label: str, on_click) -> ft.FilledButton:
    return ft.FilledButton(content=ft.Text(label, weight=ft.FontWeight.W_600), bgcolor=p["primary"],
                           color=contrast_text_for_bg(p["primary"]), on_click=on_click)


def build_join(page: ft.Page, data_mgr, t, p, on_joined: Callable[[int], None]) -> ft.Control:
    """Under the project list: a code and the name the others will see."""
    controller = _signed_in(page)
    if controller is None:
        return ft.Text(t("trip_need_account"), size=12, color=p["muted"])
    code = ft.TextField(label=t("trip_code"), color=p["text"], dense=True, autocorrect=False, enable_suggestions=False)
    name = ft.TextField(label=t("trip_your_name"), color=p["text"], dense=True, max_length=30)
    note = ft.Text("", size=12, color=p["danger_text"], visible=False)
    form = ft.Column([code, name, note], spacing=8, tight=True, visible=False,
                     horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    async def join(_e=None):
        if not (name.value or "").strip():
            name.error = t("trip_need_name")
            page.update()
            return
        name.error, note.visible, button.disabled = None, False, True
        page.update()
        try:
            project_id = await _locked(controller, sp.Trips(controller.engine).join, data_mgr, code.value or "", name.value.strip())
        except (sp.BadCode, sp.Removed, CloudError) as err:
            note.value, note.visible, button.disabled = _error(t, err), True, False
            page.update()
            return
        on_joined(project_id)

    button = _primary(p, t("trip_join"), join)
    form.controls.append(button)

    def show(_e=None):
        form.visible = not form.visible
        page.update()

    return ft.Column([ft.OutlinedButton(content=ft.Text(t("trip_join_code")), icon=ft.Icons.GROUP_ADD_OUTLINED, on_click=show), form],
                     spacing=8, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)


def build_shared(page: ft.Page, data_mgr, t, p, project_id: int, toast: Callable[..., Any],
                 on_changed: Callable[[], None], scale: Callable[[Any], Any] = lambda c: c) -> ft.Control:
    """Above a project's own purchases: share it, or what everyone has added."""
    box = ft.Column([], spacing=8, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    state: Dict[str, Any] = {"who": None, "category": None, "view": None, "busy": False, "note": "", "leaving": False,
                             "sharing": False, "removing": None, "open": None, "paying": None}
    lang = data_mgr.language

    def repaint() -> None:
        box.controls = [scale(c) for c in body()]  # new controls: the sheet's own scaling has passed
        try:
            box.update()
        except Exception:
            pass  # not on the page yet, or closed meanwhile

    def share_form(controller) -> List[ft.Control]:
        if not state["sharing"]:  # one button until it is wanted
            return [ft.OutlinedButton(content=ft.Text(t("trip_share")), icon=ft.Icons.GROUP_ADD_OUTLINED,
                                      on_click=lambda _e: (state.__setitem__("sharing", True), repaint())),
                    *([ft.Text(state["note"], size=12, color=p["danger_text"])] if state["note"] else [])]
        if controller is None:
            return [ft.Text(t("trip_need_account"), size=12, color=p["muted"])]
        name = ft.TextField(label=t("trip_your_name"), color=p["text"], dense=True, max_length=30)

        async def start(_e=None):
            if not (name.value or "").strip():
                name.error = t("trip_need_name")
                page.update()
                return
            button.disabled = True
            page.update()
            try:
                await _locked(controller, sp.Trips(controller.engine).start, data_mgr, project_id, name.value.strip())
            except CloudError as err:
                state["note"] = _error(t, err)
                repaint()
                return
            on_changed()
            repaint()
            await refresh()

        button = _primary(p, t("trip_share"), start)
        return [ft.Text(t("trip_share_help"), size=12, color=p["muted"]), name, button,
                *([ft.Text(state["note"], size=12, color=p["danger_text"])] if state["note"] else [])]

    async def refresh(_e=None) -> None:
        controller, project = _signed_in(page), data_mgr.get_project(project_id)
        if controller is None or project is None or not project.get("share") or state["busy"]:
            return
        state["busy"], state["note"] = True, ""
        repaint()
        share = dict(project["share"])
        try:
            synced = await controller.run()  # first this account's own devices, then the others
            mine = sp.my_items(data_mgr, project_id) if synced and not data_mgr.view_mode else None
            state["view"] = await _locked(controller, sp.Trips(controller.engine).refresh, share, mine)
            settled = len(data_mgr.settled_debts)
            for line in sp.settle(data_mgr, share, state["view"], t):
                toast(line, kind="info")
            if len(data_mgr.settled_debts) != settled:
                on_changed()
        except sp.Removed:
            if not data_mgr.view_mode:
                data_mgr.set_project_share(project_id, None)  # the purchases stay in the budget here
            state["note"], state["view"] = t("trip_removed"), None
            on_changed()
        except CloudError as err:
            state["note"] = _error(t, err)
        state["busy"] = False
        repaint()

    async def remove(who: str) -> None:
        if state["removing"] != who:  # ask once more
            state["removing"] = who
            repaint()
            return
        controller, project = _signed_in(page), data_mgr.get_project(project_id)
        state["removing"] = None
        if controller is None or project is None or not project.get("share"):
            return
        try:
            await _locked(controller, sp.Trips(controller.engine).remove, dict(project["share"]), who)
        except CloudError as err:
            state["note"] = _error(t, err)
            repaint()
            return
        state["who"] = None
        await refresh()

    async def send(work: str, *args: Any) -> None:
        """One change to the shared debts, then load what is there now."""
        controller, project = _signed_in(page), data_mgr.get_project(project_id)
        if controller is None or project is None or not project.get("share"):
            return
        try:
            await _locked(controller, getattr(sp.Trips(controller.engine), work), dict(project["share"]), *args)
        except CloudError as err:
            state["note"] = _error(t, err)
            repaint()
            return
        state["open"] = state["paying"] = None
        await refresh()

    async def pay(debt: Dict[str, Any]) -> None:
        key = (debt["creditor"], debt["uid"])
        if state["paying"] != key:  # it goes into the budget: ask once more
            state["paying"] = key
            repaint()
            return
        await send("pay", debt["creditor"], debt["uid"])

    def split_panel(item: Dict[str, Any], members: Dict[str, str], debts: List[Dict[str, Any]], me: str) -> List[ft.Control]:
        """Under one of this account's purchases: who owes what, and asking for it."""
        asked = {d["debtor"]: d for d in debts if d["creditor"] == me and d["uid"] == item["uid"]}
        others = [who for who in members if who != me]
        out: List[ft.Control] = []
        fields: Dict[str, ft.TextField] = {}
        note = ft.Text("", size=12, color=p["danger_text"], visible=False)

        def even(_e=None):
            page.run_task(send, "split", item, sp.split_evenly(item["price"], list(members), me))

        def save(_e=None):
            amounts = {who: round(parse_amount(f.value), 2) for who, f in fields.items()}
            paid = sum(d["amount"] for d in asked.values() if d["paid"])
            if paid + sum(amounts.values()) > item["price"] + 0.001:
                note.value, note.visible = t("trip_split_over"), True
                page.update()
                return
            page.run_task(send, "split", item, amounts)

        out.append(_primary(p, t("trip_split_even"), even))
        out.append(ft.Text(t("trip_split_amounts"), size=11.5, color=p["muted"]))
        for who in others:
            debt = asked.get(who)
            name = ft.Text(members[who], size=13, color=p["text"], expand=True)
            if debt and debt["paid"]:
                out.append(ft.Row([name, ft.Text(f"{debt['currency']}{debt['amount']:,.2f} · {t('trip_paid_done')}",
                                                 size=13, color=p["muted"])]))
                continue
            fields[who] = ft.TextField(value=f"{debt['amount']:.2f}" if debt else "", hint_text="0.00", dense=True,
                                       width=110, color=p["text"], keyboard_type=ft.KeyboardType.NUMBER,
                                       prefix=ft.Text(item["currency"], color=p["muted"]))
            cancel = ft.IconButton(icon=ft.Icons.CLOSE_ROUNDED, icon_size=18, width=40, icon_color=p["muted"],
                                   tooltip=t("trip_cancel_share"),
                                   on_click=lambda _e, w=who: page.run_task(send, "cancel", item["uid"], w)) \
                if debt else ft.Container(width=40)
            out.append(ft.Row([name, fields[who], cancel], vertical_alignment=ft.CrossAxisAlignment.CENTER))
        out += [note, ft.OutlinedButton(content=ft.Text(t("trip_split_save")), on_click=save)]
        return out

    def chips(key: str, choices: List[tuple]) -> ft.Control:
        def chip(value, label: str) -> ft.Control:
            on = state[key] == value
            return ft.Container(
                content=ft.Text(label, size=12, weight=ft.FontWeight.W_600, color=contrast_text_for_bg(p["primary"]) if on else p["text"]),
                bgcolor=p["primary"] if on else p["surface_alt"], border=ft.Border.all(1, p["primary"] if on else p["border"]),
                border_radius=16, padding=ft.Padding(11, 6, 11, 6), ink=True,
                on_click=lambda _e, v=value: (state.__setitem__(key, v), repaint()),
            )
        return ft.Row([chip(None, t("trip_all")), *[chip(v, label) for v, label in choices]], spacing=6, run_spacing=6, wrap=True)

    def money(sums: Dict[str, float]) -> str:
        return " + ".join(f"{symbol}{value:,.2f}" for symbol, value in sums.items()) or f"{data_mgr.currency}0.00"

    def body() -> List[ft.Control]:
        project = data_mgr.get_project(project_id)
        if project is None:
            return []
        controller = _signed_in(page)
        share = project.get("share")
        if not share:
            return [] if project.get("closed") else share_form(controller)
        view = state["view"] or {"me": "", "members": {}, "items": []}
        members, items, me = view["members"], view["items"], view["me"]
        debts = view.get("debts", [])  # a view saved by an older build has none
        picked = [i for i in items if state["who"] in (None, i["owner"]) and state["category"] in (None, i["category"])]
        out: List[ft.Control] = [
            ft.Row([ft.Text(t("trip_everyone"), size=15, weight=ft.FontWeight.BOLD, color=p["text"], expand=True),
                    ft.ProgressRing(width=18, height=18, stroke_width=2) if state["busy"] else
                    ft.IconButton(icon=ft.Icons.REFRESH_ROUNDED, icon_color=p["muted"], tooltip=t("trip_refresh"), on_click=refresh)]),
            ft.Text(money(sp.totals(picked)), size=22, weight=ft.FontWeight.BOLD, color=p["text"]),
        ]
        if state["note"]:
            out.append(ft.Text(state["note"], size=12, color=p["danger_text"]))
        for debt in debts:  # what this account still has to pay, above everything else
            if debt["debtor"] != me or debt["paid"] or debt["creditor"] not in members:
                continue
            sure = state["paying"] == (debt["creditor"], debt["uid"])
            out.insert(-1 if state["note"] else len(out), ft.Container(
                content=ft.Row([
                    ft.Column([
                        ft.Text(t("trip_you_owe", name=members[debt["creditor"]],
                                  amount=f"{debt['currency']}{debt['amount']:,.2f}"),
                                size=13.5, weight=ft.FontWeight.W_700, color=p["text"]),
                        ft.Text(debt["description"], size=11.5, color=p["muted"]),
                    ], spacing=2, expand=True),
                    _primary(p, t("trip_mark_sure" if sure else "trip_mark_paid"),
                             lambda _e, d=debt: page.run_task(pay, d)),
                ], spacing=10),
                padding=ft.Padding(10, 8, 10, 8), border_radius=10, border=ft.Border.all(1, p["primary"]),
            ))
        if len(members) > 1:
            creator = controller is not None and view["me"] and view.get("owner") == view["me"]
            for who, name in members.items():
                spent = money(sp.totals([i for i in items if i["owner"] == who]))
                row = [ft.Text(name, size=13, color=p["text"], expand=True),
                       ft.Text(spent, size=13, weight=ft.FontWeight.W_600, color=p["text"])]
                if creator:  # the same width on the creator's own row keeps the amounts in line
                    row.append(ft.Container(width=40) if who == view["me"] else ft.IconButton(
                        icon=ft.Icons.PERSON_REMOVE_OUTLINED, icon_size=18, width=40, icon_color=p["muted"],
                        tooltip=t("trip_remove"), on_click=lambda _e, w=who: page.run_task(remove, w)))
                out.append(ft.Row(row))
                if state["removing"] == who:
                    out.append(ft.TextButton(content=ft.Text(t("trip_remove_sure", name=name), color=p["danger_text"]),
                                             on_click=lambda _e, w=who: page.run_task(remove, w)))
            out.append(chips("who", list(members.items())))
        categories = sorted({i["category"] for i in items})
        if len(categories) > 1:
            out.append(chips("category", [(c, tr_category(lang, c)) for c in categories]))
        splitting = controller is not None and len(members) > 1 and not data_mgr.view_mode
        if splitting and any(i["owner"] == me for i in picked):
            out.append(ft.Text(t("trip_split_hint"), size=11.5, color=p["muted"]))
        for item in picked:
            mine = splitting and item["owner"] == me
            key = (item["owner"], item["uid"]) if "uid" in item else None
            shares = [d for d in debts if d["creditor"] == item["owner"] and d["uid"] == item.get("uid")]
            waiting = sum(1 for d in shares if not d["paid"])
            status = [ft.Text(" · ".join(x for x in (
                waiting and t("trip_waiting", n=waiting),
                len(shares) - waiting and t("trip_paid_count", n=len(shares) - waiting)) if x),
                size=11.5, weight=ft.FontWeight.W_600, color=p["muted"])] if mine and shares else []
            card = ft.Container(
                content=ft.Row([
                    ft.Column([
                        ft.Text(item["description"], size=13.5, weight=ft.FontWeight.W_600, color=p["text"], max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS),
                        ft.Text(f"{members.get(item['owner'], '?')} · {nice_date(lang, item['date'])} · {tr_category(lang, item['category'])}",
                                size=11.5, color=p["muted"]),
                        *status,
                    ], spacing=2, expand=True),
                    ft.Text(f"{item['currency']}{item['price']:,.2f}", size=13.5, weight=ft.FontWeight.W_600, color=p["text"]),
                ], spacing=10),
                padding=ft.Padding(10, 8, 10, 8), border_radius=10, border=ft.Border.all(1, p["border"]),
                ink=mine,
                on_click=(lambda _e, k=key: (state.__setitem__("open", None if state["open"] == k else k), repaint()))
                if mine and key else None,
            )
            out.append(card)
            if mine and key and state["open"] == key:
                out += split_panel(item, members, debts, me)
                out.append(ft.Divider(height=1, color=p["border"]))
        if not items and not state["busy"]:
            out.append(ft.Text(t("trip_empty"), size=12, color=p["muted"]))

        async def copy(_e=None):
            await ft.Clipboard().set(sp.invite_code(share))
            toast(t("trip_copied"), kind="ok")

        async def leave(_e=None):
            if not state["leaving"]:  # ask once more
                state["leaving"] = True
                repaint()
                return
            try:
                await _locked(controller, sp.Trips(controller.engine).leave, data_mgr, project_id)
            except CloudError as err:
                state["note"] = _error(t, err)
            state["leaving"] = False
            on_changed()
            repaint()

        out.append(ft.OutlinedButton(content=ft.Text(t("trip_copy_code")), icon=ft.Icons.CONTENT_COPY_ROUNDED, on_click=copy))
        out.append(ft.Text(t("trip_code_help"), size=11, color=p["muted"]))
        if controller is not None:
            out.append(ft.TextButton(content=ft.Text(t("trip_leave_sure" if state["leaving"] else "trip_leave"), color=p["danger_text"]),
                                     on_click=leave))
        out.append(ft.Divider(height=1, color=p["border"]))
        out.append(ft.Text(t("trip_yours"), size=13, weight=ft.FontWeight.BOLD, color=p["muted"]))
        return out

    project = data_mgr.get_project(project_id)
    if project is not None and project.get("share"):
        state["view"] = sp.cached(data_mgr.base_dir, project["share"]["trip"])
        page.run_task(refresh)
    box.controls = body()
    return box
