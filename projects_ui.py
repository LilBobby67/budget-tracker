"""Projects: a label that gathers purchases made in different periods (a trip, a renovation).

Shared by the PC and Android apps. Nothing here moves a purchase: the main list stays as it is and a
project is one more tag. The project view lists every purchase with the tag, from all periods.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

import flet as ft

from budget_data_manager import contrast_text_for_bg, entry_amount
from translations import nice_date, tr_category
from charts import hue as tone
from ui_kit import CATEGORY_COLORS, ink, tag

PROJECT_HUE = "#0EA5E9"


def project_tag(data_mgr, entry: Dict[str, Any], p: Dict[str, str], size: float,
                on_click: Optional[Callable[[int], None]] = None) -> Optional[ft.Control]:
    """The small label on a purchase that belongs to a project (None when it has none)."""
    project = data_mgr.get_project(entry.get("project"))
    if project is None:
        return None
    chip = tag("◆ " + project["name"], tone(PROJECT_HUE), p, size)
    if on_click is not None:
        chip.on_click = lambda _e, pid=project["id"]: on_click(pid)
        chip.ink = True
    return chip


def build_project_chips(
    page: ft.Page,
    data_mgr,
    t: Callable[..., str],
    p: Dict[str, str],
    selected: Optional[int],
    on_change: Callable[[Optional[int]], None],
    *,
    fs: Callable[[float], float] = lambda x: x,
    disabled: bool = False,
) -> ft.Control:
    """One row of chips for the entry form. Tap a chip to choose it, tap it again to clear.

    With no project yet the row is just a small "+ Project" link, so the form stays short."""
    state = {"sel": selected if data_mgr.get_project(selected) is not None else None, "adding": False}
    wrap = ft.Column([], spacing=6, tight=True)
    size = fs(12)

    def choose(pid: int) -> None:
        if disabled:
            return
        state["sel"] = None if state["sel"] == pid else pid
        on_change(state["sel"])
        render()

    def toggle_adding(_e=None) -> None:
        if disabled:
            return
        state["adding"] = not state["adding"]
        render()

    name_tf = ft.TextField(
        hint_text=t("proj_name"), dense=True, expand=True,
        text_size=fs(13), autofocus=True,
    )

    def create(_e=None) -> None:
        project = data_mgr.add_project(name_tf.value or "")
        if project is not None:
            state["sel"] = project["id"]
            on_change(project["id"])
        state["adding"] = False
        name_tf.value = ""
        render()

    name_tf.on_submit = create

    def chip(project: Dict[str, Any]) -> ft.Control:
        on = state["sel"] == project["id"]
        is_default = data_mgr.project_is_default(project)
        label = project["name"] + (f"  ·  {t('proj_default_mark')}" if is_default else "")
        bg = tone(PROJECT_HUE) if on else p["surface_alt"]
        fg = contrast_text_for_bg(tone(PROJECT_HUE)) if on else p["text"]
        return ft.Container(
            content=ft.Text(label, size=size, weight=ft.FontWeight.W_600 if on else ft.FontWeight.W_500, color=fg),
            bgcolor=bg,
            border=ft.Border.all(1, tone(PROJECT_HUE) if (on or is_default) else p["border"]),
            border_radius=16,
            padding=ft.Padding(11, 6, 11, 6),
            on_click=None if disabled else (lambda _e, pid=project["id"]: choose(pid)),
            ink=not disabled,
        )

    def render() -> None:
        chips: List[ft.Control] = [
            chip(pr) for pr in data_mgr.projects if not pr.get("closed") or pr["id"] == state["sel"]
        ]
        plus = ft.Container(
            content=ft.Row(
                [ft.Icon(ft.Icons.ADD_ROUNDED, size=size + 3, color=ink(PROJECT_HUE)),
                 ft.Text(t("proj_add") if not chips else "", size=size, color=ink(PROJECT_HUE), weight=ft.FontWeight.W_600)],
                spacing=3, tight=True,
            ),
            padding=ft.Padding(8, 6, 8, 6),
            border_radius=16,
            on_click=toggle_adding,
            ink=True,
            tooltip=t("proj_add"),
        )
        rows: List[ft.Control] = [
            ft.Row(
                [ft.Text(t("proj_label"), size=size, color=p["muted"]), *chips, plus],
                spacing=6, run_spacing=6, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
        ]
        if state["adding"]:
            rows.append(ft.Row(
                [name_tf, ft.FilledTonalButton(t("proj_add_btn"), on_click=create)],
                spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ))
        wrap.controls = rows
        try:
            wrap.update()
        except Exception:
            pass  # not on the page yet: the first build needs no update

    render()
    return wrap


def build_project_view(
    page: ft.Page,
    data_mgr,
    t: Callable[..., str],
    p: Dict[str, str],
    project_id: int,
    fmt_money: Callable[[float], str],
    *,
    on_edit: Callable[[Dict[str, Any]], None],
    on_changed: Callable[[], None],
    on_close: Callable[[], None],
    date_field: Callable[[str, str], Any],
    lang: str = "en",
    fs: Callable[[float], float] = lambda x: x,
    below_title: Optional[ft.Control] = None,
) -> ft.Control:
    """Everything in one project: totals, its switch and dates, then every purchase from all periods.

    Purchases from other periods are shown but cannot be edited."""
    project = data_mgr.get_project(project_id)
    if project is None:
        return ft.Text(t("proj_no_entries"), color=p["muted"])
    lang = getattr(data_mgr, "language", lang)
    col = ft.Column([], spacing=10, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def rebuild() -> None:
        col.controls = build_body()
        try:
            col.update()
        except Exception:
            pass

    def save_settings(**fields: Any) -> None:
        data_mgr.update_project(project_id, **fields)
        on_changed()

    def build_body() -> List[ft.Control]:
        rows = data_mgr.project_entries(project_id)
        summary = data_mgr.project_summary(project_id)
        size = fs(12)
        out: List[ft.Control] = []

        # Title and totals
        closed = bool(project.get("closed"))
        out.append(ft.Row(
            [ft.Text("◆ " + project["name"], size=fs(18), weight=ft.FontWeight.BOLD, color=p["text"], expand=True,
                     max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
             *([tag(t("proj_archived"), tone("#64748B"), p, fs(11))] if closed else []),
             ft.IconButton(icon=ft.Icons.CLOSE_ROUNDED, icon_color=p["muted"], on_click=lambda _e: on_close())],
            vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=4,
        ))
        if below_title is not None:
            out.append(below_title)
        out.append(ft.Text(
            t("proj_summary", count=summary["count"], total=fmt_money(summary["total"])),
            size=fs(15), weight=ft.FontWeight.W_600, color=p["text"],
        ))
        if summary["first"]:
            span = t("proj_range", first=nice_date(lang, summary["first"]), last=nice_date(lang, summary["last"]))
            out.append(ft.Text(span, size=size, color=p["muted"]))
        if summary["by_category"]:
            out.append(ft.Row(
                [tag(f"{tr_category(lang, c)}  {fmt_money(v)}", CATEGORY_COLORS.get(c, tone("#64748B")), p, fs(11))
                 for c, v in summary["by_category"]],
                spacing=5, run_spacing=5, wrap=True,
            ))

        if closed:
            # Archived: look inside, or bring it back
            out.append(ft.OutlinedButton(
                content=ft.Text(t("proj_reopen"), size=fs(13)),
                icon=ft.Icons.REPLAY_ROUNDED,
                on_click=lambda _e: (save_settings(closed=False), rebuild()),
            ))
        else:
            # Settings: the switch decides whether new purchases start with this project
            switch = ft.Switch(
                label=t("proj_default_sw"), value=bool(project.get("active")),
                on_change=lambda e: (save_settings(active=bool(e.control.value)), rebuild()),
            )
            name_tf = ft.TextField(label=t("proj_name"), value=project["name"], dense=True)
            start_h = date_field(t("proj_start"), project.get("start", ""))
            end_h = date_field(t("proj_end"), project.get("end", ""))

            def save_all(_e=None):
                save_settings(name=name_tf.value or "", start=start_h.value, end=end_h.value)
                rebuild()

            def delete(_e=None):
                if data_mgr.delete_project(project_id):
                    on_changed()
                    on_close()
                else:
                    rebuild()

            # only when it would work: no purchases, and not shared (that one is left first)
            delete_btn = ft.TextButton(t("proj_delete"), icon=ft.Icons.DELETE_OUTLINE_ROUNDED, on_click=delete,
                                       style=ft.ButtonStyle(color=p["danger_text"]))
            settings = ft.Column(
                [
                    name_tf,
                    switch,
                    ft.Text(t("proj_default_help"), size=fs(11), color=p["muted"]),
                    ft.Row([ft.Container(start_h.control, expand=True), ft.Container(end_h.control, expand=True)], spacing=8),
                    ft.Text(t("proj_dates_help"), size=fs(11), color=p["muted"]),
                    ft.FilledTonalButton(t("btn_save_changes"), on_click=save_all),
                    ft.Divider(height=1, color=p["border"]),
                    ft.Text(t("proj_close_help"), size=fs(11), color=p["muted"]),
                    ft.OutlinedButton(
                        content=ft.Text(t("proj_close"), size=fs(13)),
                        icon=ft.Icons.ARCHIVE_OUTLINED,
                        on_click=lambda _e: (save_settings(closed=True), rebuild()),
                    ),
                    delete_btn,
                ],
                spacing=6, tight=True, visible=False,
            )
            toggle_txt = ft.Text(t("proj_manage"), size=size, color=ink(PROJECT_HUE), weight=ft.FontWeight.W_600)

            def toggle_settings(_e=None):
                settings.visible = not settings.visible
                delete_btn.visible = not rows and not project.get("share")  # sharing may have changed since
                try:
                    settings.update()
                except Exception:
                    pass

            out.append(ft.Container(content=toggle_txt, on_click=toggle_settings, ink=True,
                                    padding=ft.Padding(0, 4, 0, 4), border_radius=6))
            out.append(settings)
        out.append(ft.Divider(height=1, color=p["border"]))

        if not rows:
            out.append(ft.Text(t("proj_no_entries"), size=fs(13), color=p["muted"]))
            return out
        if any(not r["editable"] for r in rows):
            out.append(ft.Row(
                [ft.Icon(ft.Icons.LOCK_OUTLINE_ROUNDED, size=size + 2, color=p["muted"]),
                 ft.Text(t("proj_locked"), size=fs(11), color=p["muted"], expand=True)],
                spacing=5,
            ))

        # The purchases, grouped by period
        current_month = None
        for r in rows:
            if r["month"] != current_month:
                current_month = r["month"]
                out.append(ft.Text(data_mgr.format_period(current_month, compact=True), size=fs(11.5),
                                   weight=ft.FontWeight.W_700, color=p["muted"]))
            out.append(_project_row(r, p, t, lang, fmt_money, fs, on_edit))
        return out

    col.controls = build_body()
    return col


def _project_row(r: Dict[str, Any], p, t, lang, fmt_money, fs, on_edit) -> ft.Control:
    item, editable = r["entry"], r["editable"]
    cat = item.get("category", "Other")
    meta = ft.Row(
        [ft.Text(nice_date(lang, item.get("date", "")), size=fs(11.5), color=p["muted"]),
         tag(tr_category(lang, cat), CATEGORY_COLORS.get(cat, tone("#64748B")), p, fs(10.5))],
        spacing=6, wrap=True, run_spacing=3,
    )
    right: List[ft.Control] = [ft.Text(fmt_money(entry_amount(item)), size=fs(14), weight=ft.FontWeight.W_600, color=p["text"])]
    if not editable:
        right.append(ft.Icon(ft.Icons.LOCK_OUTLINE_ROUNDED, size=fs(13), color=p["muted"]))
    return ft.Container(
        content=ft.Row(
            [
                ft.Column(
                    [ft.Text(str(item.get("description", "")), size=fs(14), weight=ft.FontWeight.W_600, color=p["text"],
                             max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), meta],
                    spacing=2, expand=True,
                ),
                ft.Row(right, spacing=6, tight=True),
            ],
            spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=ft.Padding(10, 8, 10, 8),
        border_radius=10,
        bgcolor=p["surface_alt"] if editable else None,
        border=ft.Border.all(1, p["border"]),
        on_click=(lambda _e, it=item: on_edit(it)) if editable else None,
        ink=editable,
        opacity=1.0 if editable else 0.85,
    )


def build_project_list(
    data_mgr,
    t: Callable[..., str],
    p: Dict[str, str],
    fmt_money: Callable[[float], str],
    on_open: Callable[[int], None],
    on_close: Callable[[], None],
    *,
    fs: Callable[[float], float] = lambda x: x,
    note_for: Callable[[dict], str] = lambda _project: "",
) -> ft.Control:
    """All projects with their totals; tapping one opens its view."""
    name_tf = ft.TextField(hint_text=t("proj_name"), dense=True, expand=True, text_size=fs(13), color=p["text"])
    adding = ft.Row(spacing=6, visible=False, vertical_alignment=ft.CrossAxisAlignment.CENTER)

    def create(_e=None) -> None:
        project = data_mgr.add_project(name_tf.value or "")
        if project is not None:
            on_open(project["id"])

    def toggle(_e=None) -> None:
        adding.visible = not adding.visible
        try:
            adding.update()
        except Exception:
            pass

    name_tf.on_submit = create
    adding.controls = [name_tf, ft.FilledTonalButton(t("proj_add_btn"), on_click=create)]
    plus = [] if data_mgr.view_mode else [
        ft.IconButton(icon=ft.Icons.ADD_ROUNDED, icon_color=p["primary_text"], tooltip=t("proj_add"), on_click=toggle)]
    out: List[ft.Control] = [ft.Row(
        [ft.Text(t("proj_title"), size=fs(18), weight=ft.FontWeight.BOLD, color=p["text"], expand=True), *plus,
         ft.IconButton(icon=ft.Icons.CLOSE_ROUNDED, icon_color=p["muted"], on_click=lambda _e: on_close())],
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    ), adding]
    if not data_mgr.projects:
        out.append(ft.Text(t("proj_empty"), size=fs(13), color=p["muted"]))
    ordered = [pr for pr in data_mgr.projects if not pr.get("closed")] + [pr for pr in data_mgr.projects if pr.get("closed")]
    shown_archive = False
    for project in ordered:
        if project.get("closed") and not shown_archive:
            shown_archive = True
            out.append(ft.Text(t("proj_archived"), size=fs(11.5), weight=ft.FontWeight.W_700, color=p["muted"]))
        summary = data_mgr.project_summary(project["id"])
        default = data_mgr.project_is_default(project)
        note = note_for(project)
        out.append(ft.Container(
            content=ft.Row(
                [
                    ft.Column(
                        [ft.Text("◆ " + project["name"] + (f"  ·  {t('proj_default_mark')}" if default else ""),
                                 size=fs(14), weight=ft.FontWeight.W_600, color=p["text"], max_lines=1,
                                 overflow=ft.TextOverflow.ELLIPSIS),
                         ft.Text(t("proj_summary", count=summary["count"], total=fmt_money(summary["total"])),
                                 size=fs(11.5), color=p["muted"]),
                         *([ft.Text(note, size=fs(11.5), weight=ft.FontWeight.W_700, color=p["danger_text"])]
                           if note else [])],
                        spacing=2, expand=True,
                    ),
                    ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, color=p["muted"]),
                ],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.Padding(12, 10, 12, 10),
            border_radius=10,
            border=ft.Border.all(1, tone(PROJECT_HUE) if default else p["border"]),
            bgcolor=p["surface_alt"],
            opacity=0.75 if project.get("closed") else 1.0,
            on_click=lambda _e, pid=project["id"]: on_open(pid),
            ink=True,
        ))
    return ft.Column(out, spacing=8, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                     scroll=ft.ScrollMode.ADAPTIVE)
