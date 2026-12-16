"""Colours and small building blocks of the sandbox. Colours live in one dict so that the dark switch works."""
import flet as ft

W = ft.FontWeight
LIGHT = dict(ground="#F6F5F1", card="#FFFFFF", ink="#1C1B19", muted="#6B6860", green="#2F5D50", hero="#1F3B34",
             mint="#C9E4D9", soft="#E3ECE8", orange="#B4541A", blue="#3C6E9E", amber="#D08A4B", line="#DDD9D0",
             track="#ECEAE4", herotext="#F6F5F1", herosub="#D5E6DF", warnbg="#F6E4D8", onaccent="#FFFFFF")
DARK = dict(ground="#141815", card="#1F2521", ink="#EEF0EC", muted="#9AA39C", green="#6FB89D", hero="#24473E",
            mint="#2E5A4D", soft="#263A33", orange="#E58B55", blue="#6FA3D4", amber="#E0A56A", line="#303832",
            track="#2B332E", herotext="#F6F5F1", herosub="#BFD6CC", warnbg="#3A2A20", onaccent="#10201A")
C = dict(LIGHT)
ACCENTS = {"Forest": ("#2F5D50", "#6FB89D"), "Ocean": ("#2F5F8A", "#7FB0DD"), "Plum": ("#6C3E8E", "#B58BD6"),
           "Clay": ("#9A4B2E", "#E09A78"), "Slate": ("#3B4A57", "#9DB0C0")}
CURRENCY = dict(symbol="€", code="EUR")


def apply(dark: bool, accent: str) -> None:
    C.clear()
    C.update(DARK if dark else LIGHT)
    light, dk = ACCENTS[accent]
    C["green"] = dk if dark else light
    if not dark:
        C["hero"] = _mix(light, "#000000", 0.35)
        C["soft"] = _mix(light, "#FFFFFF", 0.88)
        C["mint"] = _mix(light, "#FFFFFF", 0.7)


def classic_palette(dark: bool) -> dict:
    """The colour names the main app's shared screens (Food, backups, reminders, the bell) ask for, filled from the
    new look, so those screens sit in Daylo New without a second colour scheme."""
    from budget_data_manager import resolve_theme_palette
    from ui_kit import refine_palette
    p = dict(refine_palette(resolve_theme_palette("default", dark)))
    p.update(bg=C["ground"], surface=C["card"], surface_alt=C["ground"], surface_hover=C["soft"], text=C["ink"], muted=C["muted"],
             border=C["line"], border_strong=C["line"], primary=C["green"], primary_hover=C["hero"], primary_text=C["green"],
             progress_track=C["track"], seg_bg=C["track"], seg_unselected=C["track"], entry_bg=C["card"], entry_border=C["line"],
             option_bg=C["track"], secondary=C["card"], secondary_text=C["ink"], rec_bg=C["card"], rec_border=C["line"],
             rec_paid_bg=C["card"], rec_paid_border=C["line"], warning=C["amber"], warning_text=C["orange"])
    return p


def _mix(a: str, b: str, t: float) -> str:
    x = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    y = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(p + (q - p) * t):02X}" for p, q in zip(x, y))


def money(x: float, sign: bool = False) -> str:
    s = CURRENCY["symbol"]
    body = f"{abs(x):,.2f}" if abs(x - round(x)) > 0.004 else f"{abs(round(x)):,}"
    pre = "-" if x < 0 else ("+" if sign and x > 0 else "")
    return f"{pre}{s}{body}"


def money0(x: float) -> str:
    """Whole units, for tight places."""
    return f"{'-' if x < 0 else ''}{CURRENCY['symbol']}{abs(round(x)):,}"


def txt(s, size=14, color=None, weight=None, **kw):
    return ft.Text(s, size=size, color=color or C["ink"], weight=weight, **kw)


def muted(s, size=13, **kw):
    return txt(s, size, C["muted"], **kw)


def card(content, pad=16, radius=22, bg=None, **kw):
    return ft.Container(content=content, padding=pad, border_radius=radius, bgcolor=bg or C["card"], **kw)


def field(hint, value="", **kw):
    return ft.TextField(value=value, hint_text=hint, label=ft.Text(hint, size=12) if value else None, border_radius=16, bgcolor=C["card"], border_color=C["line"],
                        focused_border_color=C["green"], content_padding=ft.Padding(16, 14, 16, 14), color=C["ink"],
                        hint_style=ft.TextStyle(color=C["muted"]), **kw)


def chip(label, on=False, tap=None, dashed=False, color=None):
    return ft.Container(on_click=tap, padding=ft.Padding(15, 8, 15, 8), border_radius=22,
                        bgcolor=C["soft"] if on else C["card"], border=ft.Border.all(1.3, C["green"] if on else C["line"]),
                        content=txt(label, 14, color or C["ink"], W.W_500))


def pills(options, selected, on_pick):
    return ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, controls=[
        ft.Container(on_click=lambda e, o=o: on_pick(o), padding=ft.Padding(16, 9, 16, 9), border_radius=22,
                     bgcolor=C["green"] if o == selected else C["card"],
                     border=None if o == selected else ft.Border.all(1, C["line"]),
                     content=txt(o, 14, C["onaccent"] if o == selected else C["ink"], W.W_600 if o == selected else W.W_500))
        for o in options])


def segmented(options, selected, on_pick):
    def one(o):
        on = o == selected
        return ft.Container(expand=True, on_click=lambda e: on_pick(o), padding=ft.Padding(0, 11, 0, 11), border_radius=16,
                            bgcolor=C["card"] if on else None, alignment=ft.Alignment.CENTER,
                            shadow=ft.BoxShadow(blur_radius=6, color="#14000000", offset=ft.Offset(0, 1)) if on else None,
                            content=txt(o, 15, C["ink"] if on else C["muted"], W.W_700 if on else W.W_500))
    return ft.Container(padding=4, bgcolor=C["track"], border_radius=20, content=ft.Row(spacing=4, controls=[one(o) for o in options]))


def bar(frac, color=None, h=8):
    return ft.ProgressBar(value=max(0.0, min(1.0, frac)), color=color or C["green"], bgcolor=C["track"], bar_height=h, border_radius=h)


def label(s, right=None, on_right=None):
    return ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
        txt(s, 13, C["muted"], W.W_600),
        (ft.GestureDetector(on_tap=on_right, content=txt(right, 13, C["green"], W.W_600)) if on_right
         else txt(right, 13, C["muted"], W.W_600)) if right else ft.Container()])


def icon_tile(icon, tone="green", size=40):
    fg = {"green": C["green"], "blue": C["blue"], "amber": C["amber"], "orange": C["orange"], "grey": C["muted"]}[tone]
    return ft.Container(width=size, height=size, border_radius=size // 3, alignment=ft.Alignment.CENTER,
                        bgcolor=ft.Colors.with_opacity(0.14, fg), content=ft.Icon(icon, size=size * 0.5, color=fg))


def row_item(icon, tone, title, sub, right, right_sub="", on_tap=None, sub_color=None, right_color=None):
    return ft.Container(on_click=on_tap, padding=ft.Padding(0, 9, 0, 9), content=ft.Row(spacing=12, controls=[
        icon_tile(icon, tone),
        ft.Column(expand=True, spacing=1, controls=[txt(title, 15, weight=W.W_600),
                                                    txt(sub, 12, sub_color or C["muted"]) if sub else ft.Container()]),
        ft.Column(spacing=1, horizontal_alignment=ft.CrossAxisAlignment.END, controls=[
            txt(right, 15, right_color or C["ink"], W.W_600), txt(right_sub, 12, C["muted"]) if right_sub else ft.Container()])]))


def list_card(rows):
    out = []
    for i, r in enumerate(rows):
        if i:
            out.append(ft.Divider(height=1, thickness=1, color=C["line"]))
        out.append(r)
    return card(ft.Column(spacing=0, controls=out), pad=ft.Padding(16, 4, 16, 4))


def hero(title, value, tag, frac, left, right, tag_warn=False):
    tagbg, tagfg = (C["warnbg"], C["orange"]) if tag_warn else (C["mint"], C["hero"] if C is LIGHT else C["ink"])
    return card(ft.Column(spacing=8, controls=[
        ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
            txt(title, 14, C["herosub"]),
            ft.Container(content=txt(tag, 12, tagfg, W.W_600), bgcolor=tagbg, padding=ft.Padding(11, 4, 11, 4), border_radius=20)]),
        txt(value, 40, C["herotext"], W.W_800),
        ft.ProgressBar(value=max(0.0, min(1.0, frac)), color=C["mint"], bgcolor="#33FFFFFF", bar_height=8, border_radius=8),
        ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[txt(left, 13, C["herosub"]), txt(right, 13, C["herosub"])])]),
        pad=20, radius=28, bg=C["hero"])


def screen_header(title, sub=None, right=None):
    return ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, controls=[
        ft.Column(spacing=0, controls=[muted(sub, 14) if sub else ft.Container(), txt(title, 30, weight=W.W_800)]),
        right or ft.Container()])


def primary(label_, on_click, enabled=True):
    return ft.Container(height=54, border_radius=18, bgcolor=C["green"], alignment=ft.Alignment.CENTER,
                        opacity=1 if enabled else 0.45, on_click=on_click, content=txt(label_, 17, C["onaccent"], W.W_700))


def outline_btn(label_, on_click, icon=None):
    return ft.Container(height=50, border_radius=16, border=ft.Border.all(1.5, C["green"]), alignment=ft.Alignment.CENTER,
                        bgcolor=C["soft"], on_click=on_click, content=ft.Row(
                            alignment=ft.MainAxisAlignment.CENTER, spacing=8,
                            controls=[ft.Icon(icon, size=18, color=C["green"]) if icon else ft.Container(),
                                      txt(label_, 15, C["green"], W.W_700)]))


def check(done, on_tap):
    return ft.Container(width=28, height=28, border_radius=14, on_click=on_tap, bgcolor=C["green"] if done else None,
                        border=None if done else ft.Border.all(2, C["line"]), alignment=ft.Alignment.CENTER,
                        content=ft.Icon(ft.Icons.CHECK, size=17, color=C["onaccent"]) if done else None)
