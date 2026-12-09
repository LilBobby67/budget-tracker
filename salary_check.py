"""'Did your salary stay the same?' when a new period starts, shared by the PC and Android apps.

Asked when the Payday button (or an early payday) starts a period, and after a period started by
itself because payday passed. "Yes" keeps the salary set in the app; "No" shows a field for what was
actually paid, used for the new period only unless "use from now on" is ticked.
"""
from __future__ import annotations

from typing import Callable, Optional, Tuple

import flet as ft

from storage import parse_amount
from ui_kit import heading

Translate = Callable[..., str]
Answer = Optional[Tuple[float, bool]]  # None: the same salary; else (amount, use it from now on)


def wanted(data_mgr) -> bool:
    """Only for people who set a salary: with none there is nothing to confirm."""
    return not data_mgr.view_mode and float(data_mgr.default_salary or 0) > 0


def question(p, t: Translate, cur: str, amount: float, *, fs: Callable[[float], float] = lambda x: x,
             on_change: Optional[Callable[[], None]] = None) -> Tuple[ft.Control, Callable[[], Answer]]:
    """The question and a reader for its answer. The reader raises ValueError (and marks the field)
    when "No" is chosen without a valid amount."""
    field = ft.TextField(
        label=t("salary_check_actual", cur=cur), keyboard_type=ft.KeyboardType.NUMBER, autofocus=True,
        text_size=fs(13),
    )
    keep = ft.Checkbox(label=t("salary_check_remember"), value=False, label_style=ft.TextStyle(size=fs(12), color=p["text"]))
    extra = ft.Column([field, keep], spacing=4, tight=True, visible=False)

    def picked(e):
        extra.visible = e.control.value == "no"
        field.error = None
        if on_change:
            on_change()
        e.control.page.update()

    choice = ft.RadioGroup(
        value="yes",
        on_change=picked,
        content=ft.Column(
            [
                ft.Radio(value="yes", label=t("salary_check_yes"), label_style=ft.TextStyle(size=fs(13), color=p["text"])),
                ft.Radio(value="no", label=t("salary_check_no"), label_style=ft.TextStyle(size=fs(13), color=p["text"])),
            ],
            spacing=0,
            tight=True,
        ),
    )

    def read() -> Answer:
        if choice.value != "no":
            return None
        try:
            value = parse_amount((field.value or "").replace(",", "."))
            if value < 0:
                raise ValueError
        except (ValueError, TypeError):
            field.error = t("salary_check_bad")
            try:
                field.update()
            except Exception:
                pass
            raise ValueError("salary") from None
        return round(value, 2), bool(keep.value)

    control = ft.Column(
        [
            ft.Text(t("salary_check_q", cur=cur, amount=f"{amount:,.2f}"), size=fs(13), weight=ft.FontWeight.W_600, color=p["text"]),
            choice,
            extra,
        ],
        spacing=4,
        tight=True,
    )
    return control, read


def apply(data_mgr, answer: Answer) -> None:
    if answer is not None:
        amount, remember = answer
        data_mgr.set_salary(amount, remember=remember)


def period_button(page, p, t: Translate, data_mgr, done: Callable[[], None], *,
                  fs: Callable[[float], float] = lambda x: x) -> Optional[ft.Control]:
    """Settings: a button that opens a popup to correct the running period's salary alone. In the first
    period it is the money left until the first payday instead. None when looking at an old period."""
    if data_mgr.view_mode:
        return None
    return ft.TextButton(
        content=ft.Text(t("btn_money_period" if data_mgr.is_initial_period else "btn_salary_period"), size=fs(12)),
        icon=ft.Icons.EDIT_CALENDAR_OUTLINED,
        on_click=lambda _e: open_period_salary(page, p, t, data_mgr, done, fs=fs),
    )


def open_period_salary(page, p, t: Translate, data_mgr, done: Callable[[], None], *,
                       fs: Callable[[float], float] = lambda x: x) -> None:
    cur = data_mgr.currency
    first = data_mgr.is_initial_period  # the first period runs on money left, not on a salary
    field = ft.TextField(
        label=t("lbl_money_period" if first else "lbl_salary_period", cur=cur), value=f"{data_mgr.salary:.2f}", autofocus=True,
        keyboard_type=ft.KeyboardType.NUMBER, text_size=fs(13),
    )

    def save(_e=None):
        try:
            value = parse_amount((field.value or "").strip())
            if value < 0:
                raise ValueError
        except (ValueError, TypeError):
            field.error = t("salary_check_bad")
            field.update()
            return
        page.pop_dialog()
        data_mgr.set_salary(round(value, 2), remember=False)
        done()

    field.on_submit = save
    page.show_dialog(
        ft.AlertDialog(
            modal=True,
            scrollable=True,
            bgcolor=p["surface"],
            title=heading(ft.Icons.EDIT_CALENDAR_OUTLINED, ft.Text(t("btn_money_period" if first else "btn_salary_period"), size=fs(15), weight=ft.FontWeight.BOLD, color=p["text"])),
            content=ft.Container(
                width=380,
                content=ft.Column(
                    [
                        ft.Text(t("hint_money_period") if first else t("hint_salary_period", cur=cur, amount=f"{data_mgr.default_salary:,.2f}"), size=fs(12.5), color=p["text"]),
                        field,
                    ],
                    spacing=12,
                    tight=True,
                ),
            ),
            actions=[
                ft.TextButton(content=ft.Text(t("cal_cancel"), size=fs(12)), on_click=lambda _e: page.pop_dialog()),
                ft.FilledButton(content=ft.Text(t("users_save"), size=fs(12), weight=ft.FontWeight.BOLD), on_click=save),
            ],
        )
    )


def ask_after_rollover(page, p, t: Translate, data_mgr, old: str, new: str, done: Callable[[], None], *,
                       fs: Callable[[float], float] = lambda x: x) -> None:
    """A period started by itself: say so and ask about the salary. ``done`` refreshes the screen."""
    control, read = question(p, t, data_mgr.currency, data_mgr.default_salary, fs=fs)

    def ok(_e=None):
        try:
            answer = read()
        except ValueError:
            return
        page.pop_dialog()
        apply(data_mgr, answer)
        done()

    page.show_dialog(
        ft.AlertDialog(
            modal=True,
            scrollable=True,  # room for the phone keyboard
            bgcolor=p["surface"],
            title=heading(ft.Icons.PAYMENTS_OUTLINED, ft.Text(t("dlg_new_month_title"), size=fs(15), weight=ft.FontWeight.BOLD, color=p["text"])),
            content=ft.Container(
                width=420,
                content=ft.Column(
                    [ft.Text(t("dlg_new_month_msg", old=old, new=new), size=fs(13), color=p["text"]), control],
                    spacing=12,
                    tight=True,
                ),
            ),
            actions=[ft.FilledButton(content=ft.Text(t("salary_check_ok"), size=fs(12), weight=ft.FontWeight.BOLD), on_click=ok)],
        )
    )
