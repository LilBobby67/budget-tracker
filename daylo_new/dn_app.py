"""The controller of Daylo New: shell, navigation, sheets, and the way into the classic app."""
import json
import os
from datetime import date, datetime

import flet as ft

import data_ui
import dn_money
import dn_more
import dn_screens
import dn_sheets
import nutrition_ui
import profiles
import reminders
import dn_theme as theme
from budget_data_manager import BudgetDataManager
from dn_theme import C, W, txt
from nutrition_data import Nutrition
from translations import tr

PREFS_FILE = "daylo_new_prefs.json"
SHEETS = dict(entry=dn_sheets.entry, add=dn_sheets.add, task=dn_sheets.task, food=dn_sheets.food,
              savings=dn_sheets.savings, wish_add=dn_sheets.wish_add, wish=dn_sheets.wish)
SHEETS.update(dn_more.SHEETS)
SHEETS.update(dn_money.SHEETS)
dn_screens.PAGES.update(dn_more.PAGES)
dn_screens.PAGES.update(dn_money.PAGES)


class X:
    """What the screens and sheets share: the real data (m: budget, n: food), the look, and ways to redraw and navigate."""

    def __init__(self, page: ft.Page, root: str, m=None, n=None):
        self.page, self.root = page, root
        self.folder = profiles.data_dir(root)  # the active user's folder
        self.m = m or BudgetDataManager(base_dir=self.folder)
        self.n = n or Nutrition(self.folder)
        self.prefs = dict(dark=False, accent="Forest", money_tab="Spending", tasks_tab="List", food_tab="Today", filter="All", query="", task_filter="Open",
                          cal_month=date.today().replace(day=1), cal_day=date.today())
        self.prefs.update(self.load_saved())
        self.ob: dict = {}
        self.stack: list[str] = []
        self.tab = 0
        self.body = ft.Container(expand=True, padding=ft.Padding(16, 10, 16, 0))
        self.nav = ft.Container(padding=ft.Padding(8, 8, 8, 10))
        self.list_box = ft.Column()
        self.pill = None
        for name, fn in SHEETS.items():
            setattr(self, name + "_sheet", (lambda f: lambda *a, **k: f(self, *a, **k))(fn))
        self.open_add = self.add_sheet
        theme.CURRENCY.update(symbol=self.m.currency)
        page._budget_root = root  # the shared users screens look for it
        self.actions = reminders.Actions(done=self.reminder_done, open=self.reminder_open, changed=lambda: self.refresh(),
                                         open_food=self.reminder_food)

    # ---- what the main app's shared screens need: words in the chosen language, its colour names, reminder buttons
    def t(self, key, **kw) -> str:
        return tr(self.m.language, key, **kw)

    def cp(self) -> dict:
        return theme.classic_palette(self.prefs["dark"])

    def toast(self, msg, kind="info"):
        self.snack(msg)

    def toggle_task(self, task_id):
        """Done or open again; a task with a payment says what it did to the money."""
        try:
            res = self.m.toggle_todo(task_id)
        except Exception as err:  # noqa: BLE001 - a locked period, for one
            self.snack(str(err))
            return
        if res:
            name = res["task"].get("title", "")
            if res["charged"] > 0:
                self.snack(f"{name}: {theme.money(res['charged'])} spent")
            elif res["refunded"] > 0:
                self.snack(f"{name}: {theme.money(res['refunded'])} back in the budget")
            elif res["entry_kept"]:
                self.snack("The payment was in an earlier period, so it stays there.")
        self.refresh()

    def reminder_done(self, task_id):
        self.toggle_task(task_id)

    def reminder_open(self, task_id):
        task = next((t for t in self.m.todo_tasks if t.get("id") == task_id), None)
        self.go(2)
        if task is not None:
            self.task_sheet(task)

    def reminder_food(self, view):
        if self.n.enabled:
            self.prefs["food_tab"] = {"today": "Today", "body": "Body"}.get(view, "Today")
            self.go(3)

    # ---- saved look
    def load_saved(self) -> dict:
        try:
            with open(os.path.join(self.folder, PREFS_FILE), encoding="utf-8") as f:
                raw = json.load(f)
            return {k: raw[k] for k in ("dark", "accent") if k in raw and (k != "accent" or raw[k] in theme.ACCENTS)}
        except (OSError, ValueError):
            return {}

    def save_prefs(self) -> None:
        try:
            with open(os.path.join(self.folder, PREFS_FILE), "w", encoding="utf-8") as f:
                json.dump({k: self.prefs[k] for k in ("dark", "accent")}, f)
        except OSError:
            pass

    # ---- small helpers the sheets use
    def snack(self, msg):
        self.page.show_dialog(ft.SnackBar(ft.Text(msg), duration=1800))

    def scaled(self, control):
        """Text, icons and room around them at the size chosen in Appearance (the main app's own setting and code)."""
        if abs(self.m.ui_scale - 1.0) > 1e-3 and control is not None:
            from flet_app import _scale_control_tree
            _scale_control_tree(control, self.m.ui_scale)
        return control

    def sheet(self, controls, pad_top=4):
        self.page.show_dialog(ft.BottomSheet(
            content=self.scaled(ft.Container(padding=ft.Padding(18, pad_top, 18, 22), bgcolor=C["ground"], content=ft.Column(tight=True, spacing=14, controls=controls))),
            bgcolor=C["ground"], show_drag_handle=True, scrollable=True, use_safe_area=True, maintain_bottom_view_insets_padding=True))

    def close(self):
        self.page.pop_dialog()

    def wish_hours_left(self, w) -> int:
        try:
            made = datetime.fromisoformat(w["created_at"])
        except (KeyError, ValueError):
            return 0
        return max(0, round(w.get("cooldown_hours", 48) - (datetime.now() - made).total_seconds() / 3600))

    # ---- navigation
    def go(self, tab):
        self.tab, self.stack = tab, []
        self.refresh()

    def go_money(self, tab_name):
        self.prefs["money_tab"] = tab_name
        self.go(1)

    def go_page(self, name):
        self.stack.append(name)
        self.refresh()

    def back(self):
        if self.stack:
            self.stack.pop()
        self.refresh()

    def can_leave(self) -> bool:
        """The phone's back button closes the app only from the Today screen; elsewhere it steps back."""
        return not self.stack and self.tab == 0

    def hold_back(self):
        view = self.page.views[0] if self.page.views else None
        if view is not None:
            view.can_pop = self.can_leave() or self.stack == ["onboarding"]
            view.on_confirm_pop = None if view.can_pop else self.back_pressed

    async def back_pressed(self, e):
        await e.control.confirm_pop(False)
        if self.stack:
            self.back()
        else:
            self.go(0)

    def key(self, e):
        """Escape stands in for the phone's back button on PC."""
        if e.key == "Escape" and not self.can_leave():
            if self.stack:
                self.back()
            else:
                self.go(0)

    def restyle(self):
        theme.apply(self.prefs["dark"], self.prefs["accent"])
        self.save_prefs()
        self.paint_page()
        self.refresh()

    def reloaded(self):
        """After a restore or anything else that rewrote the files: read the food file again, then redraw."""
        self.n.reload()
        nutrition_ui.tell_set_aside(self.page, self.n, self.t)
        theme.CURRENCY.update(symbol=self.m.currency)
        self.refresh()

    def paint_page(self):
        """Ground colour, light or dark, and the accent for Flet's own parts (buttons, date and time pickers)."""
        self.page.bgcolor = C["ground"]
        self.page.theme_mode = ft.ThemeMode.DARK if self.prefs["dark"] else ft.ThemeMode.LIGHT
        self.page.theme = ft.Theme(color_scheme_seed=theme.ACCENTS[self.prefs["accent"]][0])
        self.page.dark_theme = ft.Theme(color_scheme_seed=theme.ACCENTS[self.prefs["accent"]][1])

    def refresh_list(self):
        """Redraw only the entries list, so typing in the search box keeps its focus."""
        self.list_box.controls = dn_screens.entries(self)
        self.list_box.update()

    def refresh(self):
        if not self.m.onboarding_completed and "onboarding" not in self.stack:
            self.stack = ["onboarding"]
        if self.stack:
            self.body.content = self.scaled(dn_screens.PAGES[self.stack[-1]](self))
            self.nav.visible = False
        else:
            if self.tab == 3 and not self.n.enabled:
                self.tab = 0
            self.body.content = self.scaled([dn_screens.today, dn_screens.money_view, dn_screens.tasks_view, dn_screens.food_view][self.tab](self))
            self.nav.visible = True
            self.nav.border = ft.Border(top=ft.BorderSide(1, C["line"]))
            self.nav.content = self.scaled(self.nav_row())
        self.hold_back()
        reminders.sync(self.page, self.m, self.t)
        self.page.update()

    def nav_row(self):
        names = ["Today", "Money", "Tasks", "Food"]
        icons = [ft.Icons.HOME_OUTLINED, ft.Icons.CREDIT_CARD, ft.Icons.CHECKLIST, ft.Icons.RESTAURANT]

        def item(i):
            if i == 3 and not self.n.enabled:
                return ft.Container(width=0)
            on = self.tab == i
            col = C["green"] if on else C["muted"]
            return ft.Container(on_click=lambda e: self.go(i), padding=ft.Padding(8, 4, 8, 4), content=ft.Column(
                spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER, controls=[ft.Icon(icons[i], size=26, color=col), txt(names[i], 12, col, W.W_700 if on else W.W_500)]))

        plus = ft.Container(width=56, height=56, border_radius=20, bgcolor=C["green"], alignment=ft.Alignment.CENTER,
                            shadow=ft.BoxShadow(blur_radius=14, color="#442F5D50", offset=ft.Offset(0, 5)),
                            on_click=lambda e: self.add_sheet(), content=ft.Icon(ft.Icons.ADD, size=32, color=C["onaccent"]))
        return ft.Row(alignment=ft.MainAxisAlignment.SPACE_AROUND, vertical_alignment=ft.CrossAxisAlignment.CENTER,
                      controls=[item(0), item(1), plus, item(2), item(3)])

    # ---- users, export
    def reload_user(self):
        """The active user changed: open their data, with their own look, from the start."""
        self.folder = profiles.data_dir(self.root)
        self.m = BudgetDataManager(base_dir=self.folder)
        self.n = Nutrition(self.folder)
        self.prefs.update(self.load_saved())
        theme.CURRENCY.update(symbol=self.m.currency)
        theme.apply(self.prefs["dark"], self.prefs["accent"])
        self.paint_page()
        self.ob, self.stack, self.tab = {}, [], 0
        self.refresh()

    def switch_user(self, user_id):
        profiles.switch(self.root, user_id)
        self.reload_user()

    def export_csv(self):
        dn_more.export_csv(self)

    # ---- the full classic app
    def is_mobile(self) -> bool:
        return self.page.platform in (ft.PagePlatform.ANDROID, ft.PagePlatform.IOS)

    def open_classic(self):
        """Hand the page to the main app's own screens (same data folder), with a small way back."""
        page = self.page
        page.clean()
        page.padding = 0
        if self.is_mobile():
            from flet_app import main as classic
        else:
            from budget_desktop_ui import main as classic
        classic(page)
        self.pill = ft.Container(left=8, top=8, padding=ft.Padding(12, 6, 12, 6), border_radius=16, bgcolor="#CC1F3B34", on_click=lambda e: self.leave_classic(),
                                 content=ft.Row(spacing=4, tight=True, controls=[ft.Icon(ft.Icons.ARROW_BACK_IOS_NEW, size=12, color="white"), ft.Text("New", size=12, color="white", weight=W.W_700)]))
        page.overlay.append(self.pill)
        page.update()

    def leave_classic(self):
        page = self.page
        if self.pill in page.overlay:
            page.overlay.remove(self.pill)
        page.clean()
        for attr in ("appbar", "navigation_bar", "floating_action_button", "drawer", "end_drawer", "on_resize", "on_keyboard_event"):
            try:
                setattr(page, attr, None)
            except Exception:  # noqa: BLE001 - not every Flet version has each attribute
                pass
        page.scroll = None
        page.padding = 0
        if not self.is_mobile():
            page.window.width, page.window.height = 412, 800
        self.folder = profiles.data_dir(self.root)  # the classic app may have switched user
        self.m = BudgetDataManager(base_dir=self.folder)  # ... or changed anything else
        self.n = Nutrition(self.folder)
        theme.CURRENCY.update(symbol=self.m.currency)
        self.start()

    def start(self):
        theme.apply(self.prefs["dark"], self.prefs["accent"])
        self.paint_page()
        self.page.add(ft.SafeArea(expand=True, content=ft.Column(expand=True, spacing=0, controls=[self.body, self.nav])))
        self.page.on_keyboard_event = self.key
        rolled = self.m.check_month_rollover() or self.m.rollover_notice
        self.m.rollover_notice = None
        start = os.environ.get("DAYLO_NEW_START", "").split(":")  # for trying a screen straight away: money:Stats, tasks:Calendar, food, settings
        if start[0] in ("money", "tasks", "food"):
            self.tab = ["today", "money", "tasks", "food"].index(start[0])
            if len(start) > 1:
                self.prefs[start[0] + "_tab"] = start[1]
        elif start[0] in dn_screens.PAGES and start[0] != "onboarding":
            self.stack = [start[0]]
        self.refresh()
        # the daily backup, a damaged file's rescue, reminders that came due while closed: as in the main app
        data_ui.attach(self.page, self.m, self.t, self.toast, self.reloaded, self.actions, popup=False)
        nutrition_ui.tell_set_aside(self.page, self.n, self.t)
        if start[0] == "add":
            self.add_sheet()
        if rolled:
            dn_money.after_rollover(self, rolled)


def run(page: ft.Page, folder: str) -> None:
    page.title = "Daylo New"
    page.padding = 0
    if page.platform not in (ft.PagePlatform.ANDROID, ft.PagePlatform.IOS):
        page.window.width, page.window.height = 412, 800
    X(page, folder).start()
