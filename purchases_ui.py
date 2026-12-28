"""'Planned purchases' card and its dialogs, shared by the PC and Android savings screens."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Callable, Dict, List

import flet as ft

from budget_data_manager import contrast_text_for_bg, parse_amount, parse_iso_date
from charts import build_donut_chart, with_alpha
from translations import nice_date
from ui_kit import form_sheet, has_inputs, ink, PRESET_EMOJIS, emoji_picker, heading, icon_color, strip_emoji, tag, titled, toggle_mark


PURCHASE_COLORS = ("#6366F1", "#10B981", "#F59E0B", "#EC4899", "#0EA5E9", "#8B5CF6", "#EF4444", "#14B8A6")


def split_emoji(item: Dict[str, Any]):
    """(emoji, name) of a purchase; also reads an emoji typed at the start of the name."""
    name = str(item.get("name", ""))
    emoji = str(item.get("emoji", ""))
    first, _, rest = name.partition(" ")
    if rest and (first in PRESET_EMOJIS or not strip_emoji(first)):
        return emoji or first, rest.strip()
    return emoji, name


def full_name(item: Dict[str, Any]) -> str:
    return " ".join(part for part in split_emoji(item) if part)


def build_purchases_card(
    page: ft.Page,
    data_mgr,
    p: Dict[str, str],
    t: Callable[..., str],
    money: Callable[[float], str],
    make_date_field: Callable[..., Any],
    on_changed: Callable[[], None],
    size: Callable[[float], float] = lambda x: x,
    card_width: float = 0,
    sheets: bool = False,
) -> ft.Control:
    """`card_width` places the purchases side by side at that width (wide PC screens)."""
    editable = not data_mgr.view_mode

    def text(value: str, points: float = 12, color: str = "", bold: bool = False, **kw) -> ft.Text:
        weight = ft.FontWeight.BOLD if bold else None
        return ft.Text(value, size=size(points), color=ink(color or p["text"]), weight=weight, **kw)

    def button(label: str, on_click, filled: bool = False) -> ft.Control:
        if filled:
            return ft.FilledButton(
                content=text(label, 12, contrast_text_for_bg(p["primary"]), True),
                bgcolor=p["primary"],
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8)),
                on_click=on_click,
            )
        return ft.TextButton(content=text(label, 12, p["primary"], True), on_click=on_click)

    def done() -> None:
        page.pop_dialog()
        on_changed()

    def dialog(title, controls: List[ft.Control], ok_label: str, on_ok, other: tuple = (), choices: tuple = ()) -> None:
        """`choices` are equal-width buttons under the content; they replace the OK button."""
        if choices:
            buttons = [button(label, action, filled=True) for label, action in choices]
            for item_button in buttons:
                item_button.expand, item_button.height = True, size(42)
            controls = controls + [ft.Row(buttons, spacing=8)]
        if sheets and has_inputs(controls):  # the phone: a form slides up
            color = contrast_text_for_bg(p["primary"])
            ok = None if choices else ft.FilledButton(
                content=text(ok_label, 14, color, True), bgcolor=p["primary"], on_click=on_ok)
            head = heading(ft.Icons.FLAG_OUTLINED, text(title, 18, bold=True)) if isinstance(title, str) else title
            lesser = tuple(ft.OutlinedButton(content=text(label, 12, p["text"], True), on_click=action)
                           for label, action in other)
            page.show_dialog(form_sheet(p, head, controls, ok, lesser))
            return
        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                bgcolor=p["surface"],
                title=heading(ft.Icons.FLAG_OUTLINED, text(title, 15, bold=True)) if isinstance(title, str) else title,
                shape=ft.RoundedRectangleBorder(radius=14),
                content=ft.Container(
                    width=360,
                    content=ft.Column(
                        controls,
                        spacing=10,
                        tight=True,
                        scroll=ft.ScrollMode.AUTO,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    ),
                ),
                actions=[
                    button(t("cal_cancel"), lambda e: page.pop_dialog()),
                    *(button(label, action) for label, action in other),
                    *([] if choices else [button(ok_label, on_ok, filled=True)]),
                ],
            )
        )

    def amount_field(label: str, value: float = 0.0) -> ft.TextField:
        return ft.TextField(
            label=label,
            value=f"{value:.2f}" if value else "",
            keyboard_type=ft.KeyboardType.NUMBER,
            color=p["text"],
        )

    def read_amount(field: ft.TextField, allow_empty: bool = False):
        raw = (field.value or "").strip().replace(",", ".")
        if not raw and allow_empty:
            return 0.0
        try:
            value = round(parse_amount(raw), 2)
        except (ValueError, TypeError):
            value = -1.0
        if value > 0 or (allow_empty and value == 0):
            field.error = None
            return value
        field.error = t("dlg_invalid_amount_msg")
        field.update()
        return None

    def edit(item=None) -> None:
        emoji, title_now = split_emoji(item or {})
        chosen = {"emoji": emoji}
        name = ft.TextField(label=t("buy_name"), hint_text=t("buy_name_hint"), value=title_now, color=p["text"], expand=True)
        price = amount_field(t("buy_price"), float((item or {}).get("price", 0.0)))
        due = make_date_field(label=t("buy_due"), value=(item or {}).get("due_date", (date.today() + timedelta(days=180)).isoformat()))
        aside = amount_field(t("buy_aside"))
        error = text("", 11, p["danger"], visible=False)

        def save(e) -> None:
            title = (name.value or "").strip()
            cost = read_amount(price)
            have = 0.0 if item else read_amount(aside, allow_empty=True)
            problem = t("buy_need_name") if not title else (t("buy_need_date") if parse_iso_date(due.value) is None else "")
            error.value, error.visible = problem, bool(problem)
            if problem or cost is None or have is None:
                page.update()
                return
            if item:
                data_mgr.update_purchase(item["id"], title, cost, due.value, chosen["emoji"])
            else:
                data_mgr.add_purchase(title, cost, due.value, have, chosen["emoji"])
            done()

        def emoji_mark() -> ft.Control:
            if chosen["emoji"]:
                return ft.Text(chosen["emoji"], size=size(22))
            return ft.Icon(ft.Icons.ADD_REACTION_OUTLINED, size=size(22), color=p["muted"])

        def toggle_picker(e) -> None:
            picker.visible = not picker.visible
            page.update()

        def pick_emoji(value: str) -> None:
            chosen["emoji"] = value
            emoji_box.content = emoji_mark()
            picker.visible = False
            page.update()

        emoji_box = ft.Container(
            content=emoji_mark(),
            width=size(48),
            height=size(48),
            border=ft.Border.all(1, p["border"]),
            border_radius=8,
            bgcolor=p["surface_alt"],
            alignment=ft.Alignment.CENTER,
            ink=True,
            tooltip=t("buy_emoji"),
            on_click=toggle_picker,
        )
        picker = emoji_picker(pick_emoji, p, size(16))
        picker.visible = False
        controls: List[ft.Control] = [ft.Row([emoji_box, name], spacing=8), picker, price, due.control]
        if item is None:
            controls += [aside, text(t("buy_aside_help"), 11, p["muted"])]
        dialog(t("buy_edit") if item else t("buy_add"), controls + [error], t("buy_save"), save)

    def add_money(item, amount: float = 0.0) -> None:
        plan = data_mgr.purchase_plan(item)
        field = amount_field(t("buy_amount"), amount or plan["due_now"] or plan["per_month"])

        def save(e) -> None:
            value = read_amount(field)
            if value is None:
                return
            if value < data_mgr.purchase_plan(item)["due_now"] - 0.005:
                page.pop_dialog()
                warn_smaller(item, value)
                return
            data_mgr.fund_purchase(item["id"], value)
            done()

        dialog(full_name(item), [field, text(t("buy_money_help"), 11, p["muted"])], t("buy_add_money"), save)

    def warn_smaller(item, value: float) -> None:
        preview = data_mgr.preview_deposit(item, value)
        later = (
            t("buy_less_later", amount=money(preview["later_per_month"]), months=preview["later_months"])
            if preview["later_months"] > 0
            else t("buy_less_last", amount=money(preview["later_per_month"]))
        )

        def change(e) -> None:
            page.pop_dialog()
            add_money(item, value)

        def proceed(e) -> None:
            data_mgr.fund_purchase(item["id"], value)
            done()

        dialog(
            t("buy_less_title"),
            [text(t("buy_less_now", amount=money(value), short=money(preview["short"])), 13), text(later, 13, p["warning"], True)],
            t("buy_less_proceed"),
            proceed,
            other=((t("buy_less_change"), change),),
        )

    def buy(item) -> None:
        pay = data_mgr.purchase_payment(item)
        price, missing, least = pay["price"], pay["missing"], pay["min_from_budget"]

        def finish(from_budget: float) -> None:
            data_mgr.complete_purchase(item["id"], from_budget)
            done()

        if missing <= 0 and least <= 0:
            dialog(full_name(item), [text(t("buy_bought_confirm", amount=money(price)), 13)], t("buy_bought"), lambda e: finish(0.0))
            return
        most = max(missing, least)
        field = amount_field(t("buy_from_budget"), least)

        def split(e) -> None:
            value = read_amount(field, allow_empty=True)
            if value is None:
                return
            if not least - 0.005 <= value <= most + 0.005:
                field.error = t("buy_split_range", low=money(least), high=money(most))
                field.update()
                return
            finish(value)

        def notice(message: str, hue: str) -> ft.Control:
            return ft.Container(
                content=ft.Row(
                    [ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, size=size(18), color=hue), text(message, 12, expand=True)],
                    spacing=8,
                ),
                bgcolor=with_alpha(hue, 0.12),
                border=ft.Border.all(1, with_alpha(hue, 0.5)),
                border_radius=8,
                padding=ft.Padding(10, 8, 10, 8),
            )

        heading = ft.Row(
            [
                badge(item),
                ft.Column(
                    [text(split_emoji(item)[1], 15, bold=True), text(t("buy_split_title"), 11, p["muted"])],
                    spacing=1,
                    tight=True,
                    expand=True,
                ),
            ],
            spacing=10,
        )
        left = float(data_mgr.compute_summary()["remaining_salary"])
        lines: List[ft.Control] = [
            ft.Row(
                [
                    stat(t("buy_price"), money(price)),
                    stat(t("buy_stat_missing"), money(missing), p["warning"] if missing else ""),
                ],
                spacing=8,
            ),
            ft.Row(
                [
                    stat(t("buy_stat_savings"), money(pay["savings"])),
                    stat(t("kpi_balance_title"), money(left), p["success"] if left > 0 else p["danger"]),
                ],
                spacing=8,
            ),
        ]
        if least > 0:
            lines.append(notice(t("buy_split_least", amount=money(least)), p["danger"]))
        if pay["savings"] - price < pay["others"] - 0.005 and pay["others"] > 0:
            lines.append(notice(t("buy_split_others"), p["warning"]))
        dialog(
            heading,
            lines + [field, text(t("buy_split_help"), 11, p["muted"])],
            "",
            None,
            # "All from savings" is only offered when savings can cover the whole price
            choices=(((t("buy_split_all"), lambda e: finish(0.0)),) if least <= 0 else ())
            + ((t("buy_split_ok"), split),),
        )

    def confirm(title: str, body: str, ok_label: str, action) -> None:
        def go(e) -> None:
            action()
            done()

        dialog(title, [text(body, 13)], ok_label, go)

    def dot(color: str) -> ft.Control:
        return ft.Container(width=size(9), height=size(9), border_radius=size(5), bgcolor=color)

    def badge(item) -> ft.Control:
        """Rounded square like the entry rows: the name's own emoji, or a flag in the purchase colour."""
        emoji = split_emoji(item)[0]
        mark = ft.Text(emoji, size=size(19)) if emoji else ft.Icon(ft.Icons.FLAG_OUTLINED, size=size(22), color=colors[item["id"]])
        return ft.Container(
            content=mark,
            width=size(40),
            height=size(40),
            border_radius=10,
            bgcolor=p["surface"],
            alignment=ft.Alignment.CENTER,
        )

    def stat(label: str, value: str, color: str = "") -> ft.Control:
        return ft.Container(
            expand=True,
            bgcolor=p["surface_alt"],
            border_radius=8,
            padding=ft.Padding(10, 7, 10, 7),
            content=ft.Column(
                [text(label.upper(), 10, p["muted"]), text(value, 15, color, True)],
                spacing=2,
                tight=True,
            ),
        )

    def reserved_overview(items) -> ft.Control:
        """Pie of all savings: a coloured slice per purchase and the free rest."""
        balance = data_mgr.get_savings_balance()
        parts = [(full_name(x), float(x.get("saved", 0.0)), colors[x["id"]]) for x in items]
        reserved = sum(amount for _, amount, _ in parts)
        parts.append((t("buy_free"), max(0.0, balance - reserved), p["progress_track"]))
        total = max(balance, reserved)

        def share(amount: float) -> str:
            return f"{amount / total * 100:.0f}%" if total > 0 else "0%"

        legend = ft.Column(
            [
                ft.Row(
                    [
                        dot(color),
                        text(name, 12, expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                        text(money(amount), 12, p["muted"]),
                        text(share(amount), 12, bold=True),
                    ],
                    spacing=7,
                )
                for name, amount, color in parts
            ],
            spacing=6,
            tight=True,
        )
        chart = build_donut_chart(parts, money(balance), t("buy_stat_savings"), p, size=150.0)
        out: List[ft.Control] = [text(t("buy_reserved", reserved=money(reserved), total=money(balance)), 11, p["muted"])]
        if not card_width and data_mgr.ui_scale > 1.15:  # large phone text: chart above its legend
            out += [ft.Row([chart], alignment=ft.MainAxisAlignment.CENTER), legend]
        else:
            legend.expand = True
            out.append(ft.Row([chart, legend], spacing=14, vertical_alignment=ft.CrossAxisAlignment.CENTER))
        return ft.Column(out, spacing=6, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def small_icon(icon, tip: str, on_click) -> ft.Control:
        return ft.IconButton(
            icon=icon,
            icon_size=size(19),
            icon_color=icon_color(icon, p["muted"]),
            tooltip=tip,
            width=size(34),
            height=size(34),
            padding=0,
            on_click=on_click,
        )

    def card(item) -> ft.Control:
        plan = data_mgr.purchase_plan(item)
        price, saved = float(item["price"]), float(item.get("saved", 0.0))
        due = parse_iso_date(item.get("due_date", ""))
        when = nice_date(data_mgr.language, due) if due else ""
        hue = colors[item["id"]]
        if plan["remaining"] <= 0:
            status = tag(t("buy_funded"), p["success"], p, size(11))
        elif plan["overdue"]:
            status = tag(t("buy_overdue", amount=money(plan["remaining"])), p["danger"], p, size(11))
        elif plan["month_done"]:
            status = tag(t("buy_month_done"), p["success"], p, size(11))
        else:  # every card has a status line, so cards in a row stay the same height
            status = tag(t("buy_month_left", amount=money(plan["due_now"])), p["warning"], p, size(11))

        head = ft.Row(
            [
                badge(item),
                ft.Column(
                    [
                        text(split_emoji(item)[1], 14, bold=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                        text(t("buy_when", date=when, months=plan["months"]), 11, p["muted"]),
                    ],
                    spacing=1,
                    tight=True,
                    expand=True,
                ),
                ft.Column(
                    [text(money(plan["per_month"]), 15, bold=True), text(t("buy_a_month"), 10, p["muted"])],
                    spacing=0,
                    tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.END,
                ),
            ],
            spacing=10,
        )
        percent = min(100.0, saved / price * 100.0) if price else 0.0
        rows: List[ft.Control] = [
            head,
            ft.ProgressBar(value=percent / 100.0, color=hue, bgcolor=p["progress_track"], height=7, border_radius=4),
            ft.Row(
                [
                    text(t("buy_progress", saved=money(saved), price=money(price)), 11, p["muted"], expand=True),
                    text(f"{percent:.0f}%", 11, p["muted"], True),
                ]
            ),
        ]
        rows.append(ft.Row([status], tight=True))
        if editable:
            rows.append(
                ft.Row(
                    [
                        button(t("buy_add_money"), lambda e: add_money(item), filled=True),
                        ft.OutlinedButton(
                            content=titled(ft.Icons.CHECK_ROUNDED, text(t("buy_bought"), 12, bold=True), size(16))
                            if card_width
                            else text(t("buy_bought"), 12, bold=True),
                            on_click=lambda e: buy(item),
                        ),
                        ft.Container(expand=True),
                        small_icon(ft.Icons.EDIT_OUTLINED, t("buy_edit"), lambda e: edit(item)),
                        small_icon(
                            ft.Icons.DELETE_OUTLINE_ROUNDED,
                            t("buy_delete"),
                            lambda e: confirm(
                                full_name(item), t("buy_delete_confirm"), t("buy_delete"), lambda: data_mgr.delete_purchase(item["id"])
                            ),
                        ),
                    ],
                    spacing=6 if card_width else 3,
                )
            )
        return ft.Container(
            width=card_width or None,
            bgcolor=p["surface_alt"],
            border=ft.Border.all(1, p["border"]),
            border_radius=10,
            padding=ft.Padding(12, 11, 12, 9),
            content=ft.Column(rows, spacing=7, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
        )

    colors = {x["id"]: PURCHASE_COLORS[(x["id"] - 1) % len(PURCHASE_COLORS)] for x in data_mgr.purchases}
    active = sorted((x for x in data_mgr.purchases if not x.get("done")), key=lambda x: x.get("due_date", ""))
    finished = [x for x in data_mgr.purchases if x.get("done")]
    collapsed = "purchases" in data_mgr.hidden_panels

    def toggle(e) -> None:
        data_mgr.toggle_panel("purchases")
        on_changed()

    # A plain card with an icon title, like the other boxes on the savings screen
    label = (text(f"{t('buy_title')} ({len(active)})", 14, bold=True, expand=True) if not card_width and data_mgr.ui_scale > 1.15
             else titled(ft.Icons.FLAG_OUTLINED, text(f"{t('buy_title')} ({len(active)})", 14, bold=True, expand=True), size(18)))
    label.expand = True
    right: List[ft.Control] = []
    if editable and not card_width:  # phones: an icon keeps the title on one line
        right.append(small_icon(ft.Icons.ADD_CIRCLE_OUTLINE_ROUNDED, t("buy_add"), lambda e: edit()))
    elif editable:
        right.append(
            ft.OutlinedButton(
                content=titled(ft.Icons.ADD_ROUNDED, text(t("buy_add"), 12, bold=True), size(16)),
                on_click=lambda e: edit(),
            )
        )
    right.append(ft.Container(content=toggle_mark(collapsed, p), ink=True, on_click=toggle))
    header = ft.Row([label, ft.Row(right, spacing=8, tight=True)], spacing=8)
    body: List[ft.Control] = [header]
    if collapsed:
        pass
    elif active:
        plans = [data_mgr.purchase_plan(x) for x in active]
        total = sum(x["per_month"] for x in plans)
        due_now = sum(x["due_now"] for x in plans)
        stats = ft.Row(
            [
                stat(t("buy_stat_month"), money(total)),
                stat(t("buy_stat_left"), money(due_now), "" if due_now > 0 else p["success"]),
            ],
            spacing=8,
        )
        # On wide screens the summary keeps the width of two purchase cards
        def narrow(control: ft.Control) -> ft.Control:
            return ft.Row([ft.Container(content=control, width=card_width * 2 + 8)]) if card_width else control

        body.append(narrow(stats))
        if editable:
            def hold(e) -> None:
                data_mgr.set_hold_planned(bool(e.control.value))
                on_changed()

            body.append(
                narrow(
                    ft.Row(
                        [
                            ft.Column(
                                [
                                    text(t("buy_hold"), 12, bold=True),
                                    text(
                                        t("buy_hold_on" if data_mgr.hold_planned else "buy_hold_off", amount=money(due_now))
                                        if due_now > 0
                                        else t("buy_hold_none"),
                                        11,
                                        p["muted"],
                                    ),
                                ],
                                spacing=2,
                                expand=True,
                            ),
                            ft.Switch(value=data_mgr.hold_planned, active_color=p["primary"], on_change=hold),
                        ],
                        spacing=8,
                    )
                )
            )
        if sum(float(x.get("saved", 0.0)) for x in active) > data_mgr.get_savings_balance() + 0.005:
            body.append(text(t("buy_short"), 11, p["danger"]))
        body.append(narrow(reserved_overview(active)))
        cards = [card(x) for x in active]
        body += [ft.Row(cards, spacing=8, run_spacing=8, wrap=True)] if card_width else cards
    else:
        body.append(text(t("buy_empty"), 12, p["muted"]))
    if finished and not collapsed:
        body.append(text(t("buy_finished").upper(), 10, p["muted"], True))
        for item in finished:
            line: List[ft.Control] = [
                ft.Icon(ft.Icons.CHECK_CIRCLE_OUTLINE_ROUNDED, size=size(18), color=p["success_text"]),
                text(f"{full_name(item)} · {money(float(item['price']))}", 12, p["muted"], expand=True),
            ]
            if editable:
                line.append(
                    small_icon(
                        ft.Icons.CLOSE_ROUNDED, t("buy_delete"), lambda e, i=item["id"]: (data_mgr.delete_purchase(i), on_changed())
                    )
                )
            body.append(ft.Row(line, spacing=6))
    return ft.Container(
        bgcolor=p["surface"],
        border=ft.Border.all(1, p["border"]),
        border_radius=12,
        padding=13,
        content=ft.Column(body, spacing=9, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
    )
