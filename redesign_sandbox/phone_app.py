"""Redesign sandbox: the phone app of the "calm ledger" concept on invented data.

Fully separate from the real app: it imports nothing from it and never reads or writes your data.
Everything is in memory and is gone when the window closes.

    python redesign_sandbox/phone_app.py [start]       start = money, money:Stats, tasks:Calendar, food:Body, add,
                                                          notifications, settings, appearance, dark
    python tools/demo_here.py sandbox                  opens it on the screen that holds VS Code
"""
import os
import sys

import flet as ft

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pages  # noqa: E402
import screens_food  # noqa: E402
import screens_money  # noqa: E402
import screens_tasks  # noqa: E402
import screens_today  # noqa: E402
import sheets  # noqa: E402
import sheets2  # noqa: E402
import state  # noqa: E402
import theme  # noqa: E402
from theme import C, W, txt  # noqa: E402


class Ctx:
    """What the screens and sheets share: the data, and ways to redraw, navigate, and open sheets."""

    def __init__(self, page: ft.Page):
        self.page, self.s = page, state.make()
        self.stack: list[str] = []
        self.body = ft.Container(expand=True, padding=ft.Padding(16, 10, 16, 0))
        self.nav = ft.Container(border=ft.Border(top=ft.BorderSide(1, C["line"])), padding=ft.Padding(8, 8, 8, 10))
        for mod in (sheets, sheets2):
            for name in dir(mod):
                fn = getattr(mod, name)
                if callable(fn) and getattr(fn, "__module__", "") == mod.__name__ and not name.startswith("_") \
                        and name not in ("mounted", "num", "title", "link", "two", "confirm", "need_lock"):
                    setattr(self, name + "_sheet", (lambda f: lambda *a, **k: f(self, *a, **k))(fn))
        self.open_add = self.add_sheet
        self.list_box = ft.Column()

    def snack(self, msg):
        self.page.show_dialog(ft.SnackBar(ft.Text(msg), duration=1800))

    def sheet(self, controls, pad_top=4):
        self.page.show_dialog(ft.BottomSheet(
            content=ft.Container(padding=ft.Padding(18, pad_top, 18, 22), bgcolor=C["ground"], content=ft.Column(tight=True, spacing=14, controls=controls)),
            bgcolor=C["ground"], show_drag_handle=True, scrollable=True, use_safe_area=True, maintain_bottom_view_insets_padding=True))

    def close(self):
        self.page.pop_dialog()

    def go(self, tab):
        self.s["tab"], self.stack = tab, []
        self.refresh()

    def go_page(self, name):
        self.stack.append(name)
        self.refresh()

    def back(self):
        if self.stack:
            self.stack.pop()
        self.refresh()

    def restyle(self):
        theme.apply(self.s["dark"], self.s["accent"])
        self.page.bgcolor = C["ground"]
        self.page.theme_mode = ft.ThemeMode.DARK if self.s["dark"] else ft.ThemeMode.LIGHT
        self.refresh()

    def refresh_list(self):
        """Redraw only the entries list, so that typing in the search box keeps its focus."""
        self.list_box.controls = screens_money.entries(self)
        self.list_box.update()

    def start_onboarding(self):
        self.s["ob_step"] = 0
        self.stack = ["onboarding"]
        self.refresh()

    def refresh(self):
        s = self.s
        if s["tab"] == 3 and not s["food_on"]:
            s["tab"] = 0
        if self.stack:
            self.body.content = pages.PAGES[self.stack[-1]](self)
            self.nav.visible = False
        else:
            self.body.content = [screens_today.view, screens_money.view, screens_tasks.view, screens_food.view][s["tab"]](self)
            self.nav.visible = True
            self.nav.border = ft.Border(top=ft.BorderSide(1, C["line"]))
            self.nav.content = self.nav_row()
        self.page.update()

    def nav_row(self):
        names = ["Today", "Money", "Tasks", "Food"]
        icons = [ft.Icons.HOME_OUTLINED, ft.Icons.CREDIT_CARD, ft.Icons.CHECKLIST, ft.Icons.RESTAURANT]

        def item(i):
            if i == 3 and not self.s["food_on"]:
                return ft.Container(width=0)
            on = self.s["tab"] == i
            col = C["green"] if on else C["muted"]
            return ft.Container(on_click=lambda e: self.go(i), padding=ft.Padding(8, 4, 8, 4), content=ft.Column(
                spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[ft.Icon(icons[i], size=26, color=col), txt(names[i], 12, col, W.W_700 if on else W.W_500)]))

        plus = ft.Container(width=56, height=56, border_radius=20, bgcolor=C["green"], alignment=ft.Alignment.CENTER,
                            shadow=ft.BoxShadow(blur_radius=14, color="#442F5D50", offset=ft.Offset(0, 5)),
                            on_click=lambda e: self.open_add(), content=ft.Icon(ft.Icons.ADD, size=32, color=C["onaccent"]))
        return ft.Row(alignment=ft.MainAxisAlignment.SPACE_AROUND, vertical_alignment=ft.CrossAxisAlignment.CENTER,
                      controls=[item(0), item(1), plus, item(2), item(3)])


def main(page: ft.Page) -> None:
    page.title = "Daylo redesign sandbox"
    page.padding = 0
    page.window.width, page.window.height = 412, 800
    x = Ctx(page)
    theme.apply(False, "Forest")
    page.bgcolor = C["ground"]
    page.theme_mode = ft.ThemeMode.LIGHT
    page.add(ft.SafeArea(expand=True, content=ft.Column(expand=True, spacing=0, controls=[
        x.body, x.nav])))
    start = (sys.argv[1] if len(sys.argv) > 1 else "").split(":")
    s = x.s
    if start[0] == "dark":
        s["dark"] = True
        x.restyle()
    if start[0] in ("money", "tasks", "food"):
        s["tab"] = ["today", "money", "tasks", "food"].index(start[0])
        if len(start) > 1:
            s[start[0] + "_tab"] = start[1]
    x.refresh()
    if start[0] == "onboarding":
        x.start_onboarding()
    elif start[0] in pages.PAGES:
        x.stack = ["settings", start[0]] if start[0] not in ("notifications", "settings") else [start[0]]
        x.refresh()
    elif start[0] == "payday":
        x.payday_sheet()
    if start[0] == "add":
        x.open_add(int(start[1]) if len(start) > 1 else 0)


if __name__ == "__main__":
    ft.run(main, assets_dir=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets"))
