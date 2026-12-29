"""Drive both UIs headlessly (stand-in page) to check start-up, saving and shared validation."""
import asyncio
import dataclasses
import inspect
from datetime import date
from unittest.mock import MagicMock

import flet as ft
import pytest

import budget_data_manager as bdm
import budget_desktop_ui
import flet_app
import update_ui


def walk(node, seen=None):
    seen = set() if seen is None else seen
    if isinstance(node, (list, tuple)):
        for item in node:
            yield from walk(item, seen)
    elif isinstance(node, ft.BaseControl) and id(node) not in seen:
        seen.add(id(node))
        yield node
        for field in dataclasses.fields(node):
            if field.name not in ("parent", "page"):
                yield from walk(getattr(node, field.name, None), seen)


def fake_page():
    page = MagicMock()
    page.controls, page.services, page.overlay, page.dialogs = [], [], [], []
    page.platform = ft.PagePlatform.WINDOWS
    page.width, page.height = 1380, 840
    page.add = lambda *c: page.controls.extend(c)
    page.show_dialog = page.dialogs.append
    page.pop_dialog = lambda: page.dialogs.pop() if page.dialogs else None
    page._budget_fx_busy = False
    return page


def texts(root):
    return [c.value for c in walk(root) if isinstance(c, ft.Text) and c.value]


@pytest.fixture
def storage_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(bdm, "resolve_storage_dir", lambda is_mobile=False: str(tmp_path))
    m = bdm.BudgetDataManager(base_dir=str(tmp_path))
    m.skip_onboarding()
    return tmp_path


@pytest.mark.parametrize("app", [budget_desktop_ui, flet_app])
def test_app_starts_and_offers_recovery_for_damaged_data(app, storage_dir):
    page = fake_page()
    app.main(page)
    assert not page.dialogs

    (storage_dir / "budget_config.json").write_text("{broken", encoding="utf-8")
    page = fake_page()
    app.main(page)
    assert any("budget_config.json" in t for d in page.dialogs for t in texts(d))
    assert (storage_dir / "budget_config.json").read_text(encoding="utf-8") == "{broken"


@pytest.mark.parametrize("price, saved", [("nan", 0), ("1e999", 0), ("12,50", 1)])
def test_desktop_entry_form_uses_shared_validation(storage_dir, price, saved):
    page = fake_page()
    budget_desktop_ui.main(page)

    def submit_button():
        for control in walk(page.controls):
            handler = getattr(control, "on_click", None)
            if handler is not None and getattr(handler, "__name__", "") == "on_submit_tx":
                return control
        raise AssertionError("entry form not found")

    open_entry_form(page)
    fields = [c for c in walk(page.controls) if isinstance(c, ft.TextField)]
    handler = submit_button().on_click
    state = inspect.getclosurevars(handler).nonlocals["state"]
    state.update(tx_desc="Coffee", tx_price=price, tx_cur="EUR", tx_nec="Essential")
    assert fields
    asyncio.run(handler(None))
    for dialog in list(page.dialogs):  # daily-budget warning: confirm it
        for control in walk(dialog):
            if isinstance(control, ft.FilledButton) and saved:
                control.on_click(None)
    entries = bdm.BudgetDataManager(base_dir=str(storage_dir)).entries
    assert len(entries) == saved


@pytest.mark.parametrize("app, opener", [(budget_desktop_ui, "open_settings_dialog"), (flet_app, "open_settings_sheet")])
def test_settings_screen_opens(app, opener, storage_dir):
    page = fake_page()
    app.main(page)
    found = None
    for control in walk([page.controls, page.appbar]):
        handler = getattr(control, "on_click", None)
        if handler is None:
            continue
        names = getattr(getattr(handler, "__code__", None), "co_names", ()) + getattr(
            getattr(handler, "__code__", None), "co_freevars", ())
        if handler.__name__ == opener or opener in names:
            found = handler
            break
    assert found is not None, "settings button not found"
    found(None) if inspect.signature(found).parameters else found()
    shown = page.dialogs + page.overlay
    assert any("Backup & restore" in t for d in shown for t in texts(d))


def test_desktop_language_can_be_changed_in_settings(storage_dir):
    page = fake_page()
    budget_desktop_ui.main(page)
    for control in walk(page.controls):
        handler = getattr(control, "on_click", None)
        code = getattr(handler, "__code__", None)
        if code and "open_settings_dialog" in code.co_names + code.co_freevars:
            handler(None) if inspect.signature(handler).parameters else handler()
            break
    for language in ("et", "ru", "en"):
        dropdown = next(c for d in page.dialogs for c in walk(d)
                        if isinstance(c, ft.Dropdown) and any(o.key == "et" for o in c.options))
        dropdown.value = language
        dropdown.on_select(MagicMock(control=dropdown))
        assert bdm.BudgetDataManager(base_dir=str(storage_dir)).language == language


@pytest.mark.parametrize("version, popups", [("999.0.0", 1), ("0.0.1", 0), (None, 0)])
def test_startup_update_popup_only_for_a_newer_release(monkeypatch, version, popups):
    def check_latest():
        if version is None:
            raise update_ui.updater.UpdateError("offline")
        return {"version": version, "page": "", "exe_url": "", "apk_url": "", "sums_url": "", "sig_url": ""}

    monkeypatch.setattr(update_ui.updater, "check_latest", check_latest)
    page = fake_page()
    palette = dict.fromkeys(("text", "muted", "primary", "success", "surface"), "#000000")
    asyncio.run(update_ui.notify_if_update(page, palette, lambda key, **kw: key, mobile=False))
    assert len(page.dialogs) == popups
    if popups:
        close = next(c for c in walk(page.dialogs[0].title) if isinstance(c, ft.IconButton))
        close.on_click(None)
        assert not page.dialogs


def desktop_tab_buttons(page):
    found = {}
    for control in walk([page.controls]):
        handler = getattr(control, "on_click", None)
        code = getattr(handler, "__code__", None)
        if code and "switch_tab" in code.co_freevars and handler.__defaults__ and isinstance(handler.__defaults__[0], int):
            found[handler.__defaults__[0]] = handler
    return found


def desktop_button(page, name):
    """The first control whose click handler is the function called ``name``."""
    return next(c for c in walk(page.controls) if getattr(getattr(c, "on_click", None), "__name__", "") == name)


def show_all_bills(page):
    """Money's list of recurring bills, in place of the transactions."""
    for control in walk(page.controls):
        code = getattr(getattr(control, "on_click", None), "__code__", None)
        if code and "show_bills" in code.co_freevars:
            control.on_click(None)
            return
    raise AssertionError("no All bills button")


def open_entry_form(page):
    """The desktop entry form is closed until "New entry" is pressed."""
    button = next(c for c in walk(page.controls) if getattr(getattr(c, "on_click", None), "__name__", "") == "open_new_entry")
    button.on_click(None)


def desktop_section(page, key):
    """Go to a section: the menu lists every screen, so this opens the section's first one."""
    desktop_tab_buttons(page)[{"finance": 0, "todo": 5, "food": 7}[key]](None)


def test_every_desktop_tab_builds_and_the_todo_form_shows_notification_fields(storage_dir):
    page = fake_page()
    budget_desktop_ui.main(page)
    finance = desktop_tab_buttons(page)
    assert sorted(finance) == [0, 3, 4, 5, 11]  # the menu holds every screen
    for index in sorted(finance):
        finance[index](None)
        assert list(walk([page.controls]))
    desktop_section(page, "todo")
    buttons = desktop_tab_buttons(page)
    buttons[5](None)
    assert list(walk([page.controls]))
    desktop_section(page, "finance")
    desktop_section(page, "todo")
    buttons = desktop_tab_buttons(page)
    buttons[5](None)  # Planner: a new task, with the notification option on, shows its date and time
    desktop_button(page, "new_task").on_click(None)
    box = next(c for c in walk([page.controls]) if isinstance(c, ft.Checkbox) and c.on_change is not None)
    box.value = True
    box.on_change(MagicMock(control=box))
    assert any(isinstance(c, ft.Row) and len(c.controls) == 2 and not c.visible is False for c in walk([page.controls]))


def test_desktop_recurring_edit_keeps_its_list(storage_dir, monkeypatch):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)  # no real page behind the controls
    m = bdm.BudgetDataManager(base_dir=str(storage_dir))
    for n in range(3):
        m.add_recurring_bill({"description": f"Bill {n}", "price": 10 + n, "start_date": "2026-01-01"})
    page = fake_page()
    budget_desktop_ui.main(page)
    desktop_tab_buttons(page)[0](None)
    show_all_bills(page)

    def bills_list():
        return next(c for c in walk([page.controls]) if isinstance(c, ft.Column) and c.scroll and len(c.controls) == 3)

    before = bills_list()
    edit = next(c for c in walk(before) if isinstance(c, ft.IconButton) and c.icon == ft.Icons.EDIT_OUTLINED)
    edit.on_click(None)
    assert bills_list() is before  # refilled in place: the list on screen keeps its scroll position
    assert any(isinstance(c, ft.FilledButton) for c in walk([page.controls]))


def test_phone_recurring_list_survives_a_refresh_in_place(storage_dir, monkeypatch):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)  # no real page behind the controls
    m = bdm.BudgetDataManager(base_dir=str(storage_dir))
    for n in range(3):
        m.add_recurring_bill({"description": f"Bill {n}", "price": 10 + n, "start_date": "2026-01-01"})
    page = fake_page()
    flet_app.main(page)
    bar = page.navigation_bar
    bar.selected_index = 1
    bar.on_change(MagicMock(control=bar))

    def bills():
        return next(c for c in walk([page.controls]) if isinstance(c, ft.Column) and c.scroll and len(c.controls) == 5)

    before = bills()
    sync_button = next(c for c in walk(before) if isinstance(c, ft.FilledTonalButton))
    sync_button.on_click(None)
    assert bills() is before


def open_phone_settings(page):
    gear = next(c for c in walk([page.controls, page.appbar])
                if "open_settings_sheet" in getattr(getattr(getattr(c, "on_click", None), "__code__", None), "co_names", ())
                + getattr(getattr(getattr(c, "on_click", None), "__code__", None), "co_freevars", ()))
    gear.on_click(None)
    return page.overlay[-1]  # our own panel over the page, not a system sheet


def test_phone_income_and_period_open_inside_the_settings_panel(storage_dir):
    page = fake_page()
    flet_app.main(page)
    panel = open_phone_settings(page)

    def press(title):
        # the innermost clickable thing carrying this text
        hits = [c for c in walk(panel) if getattr(c, "on_click", None) and title in texts(c)]
        hits[-1].on_click(None)

    for title in ("Budget Period (Payday)", "Income & Work Hours"):
        press(title)
        assert page.dialogs == [] and page.overlay[-1] is panel  # nothing new slid up
        if title == "Income & Work Hours":
            press("Save Income & Hours")
        else:
            next(c for c in walk(panel) if isinstance(c, ft.IconButton) and c.icon == ft.Icons.ARROW_BACK_ROUNDED).on_click(None)
        assert "Language & currency" in texts(panel)  # back on the list


def test_desktop_settings_keep_their_captions_when_revisited(storage_dir, monkeypatch):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)  # no real page behind the controls
    page = fake_page()
    budget_desktop_ui.main(page)
    gear = next(c for c in walk([page.controls, page.appbar])
                if "open_settings_dialog" in getattr(getattr(getattr(c, "on_click", None), "__code__", None), "co_names", ())
                + getattr(getattr(getattr(c, "on_click", None), "__code__", None), "co_freevars", ()))
    gear.on_click(None)
    dialog = page.dialogs[-1]

    def visit(title):
        next(c for c in walk(dialog) if getattr(c, "on_click", None) and title in texts(c)).on_click(None)
        return texts(dialog)

    for _ in range(3):
        assert {"Main currency", "Language"} <= set(visit("General"))
        assert {"Net salary (€)", "Payday (day of month)"} <= set(visit("Budget"))


def test_phone_spending_calendar_filters_the_list_to_a_day_and_back(storage_dir, monkeypatch):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    m = bdm.BudgetDataManager(base_dir=str(storage_dir))
    today = date.today().isoformat()
    other = m.period_start.isoformat() if m.period_start < date.today() else m.period_end.isoformat()
    m.add_entry({"description": "Coffee today", "price": 3.0, "category": "Food", "date": today})
    m.add_entry({"description": "Another day", "price": 7.0, "category": "Food", "date": other})
    page = fake_page()
    flet_app.main(page)

    def shown():
        return texts([page.controls])

    opener = next(c for c in walk([page.controls]) if isinstance(c, ft.Container) and c.on_click
                  and isinstance(c.content, ft.Icon) and c.content.icon == ft.Icons.CALENDAR_MONTH_OUTLINED)
    opener.on_click(None)
    cell = next(c for c in walk(page.dialogs[-1]) if isinstance(c, ft.Container) and c.on_click and str(date.today().day) in texts(c)[:1])
    cell.on_click(None)
    assert not page.dialogs  # the sheet closed by itself
    assert "Coffee today" in shown() and "Another day" not in shown()
    chip = next(c for c in walk([page.controls]) if isinstance(c, ft.Container) and c.on_click and c.border_radius == 16)
    chip.on_click(None)
    assert "Coffee today" in shown() and "Another day" in shown()


def test_phone_settings_back_steps_to_the_list_and_closes_from_it(storage_dir, monkeypatch):
    from unittest.mock import AsyncMock
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)  # no real page behind the controls
    page = fake_page()
    flet_app.main(page)
    panel = open_phone_settings(page)
    view = page.views[0]
    assert view.can_pop is False  # the back button comes to the app while Settings is open

    def back():  # what the phone's back button or gesture does
        asyncio.run(view.on_confirm_pop(MagicMock(control=MagicMock(confirm_pop=AsyncMock()))))

    def open_sub():
        hits = [c for c in walk(panel) if getattr(c, "on_click", None) and "Budget Period (Payday)" in texts(c)]
        hits[-1].on_click(None)
        assert "Language & currency" not in texts(panel)

    open_sub()
    back()  # one step back, the panel stays
    assert page._budget_settings_open and "Language & currency" in texts(panel)
    back()  # on the list: the panel slides down
    assert not page._budget_settings_open and view.can_pop is True and view.on_confirm_pop is None
    box = panel.controls[1]
    assert box.offset.y == 1

    panel = open_phone_settings(page)
    box = panel.controls[1]
    grip = next(c for c in walk(panel) if isinstance(c, ft.GestureDetector) and c.on_vertical_drag_update)
    grip.on_vertical_drag_update(MagicMock(local_delta=MagicMock(y=30)))
    assert 0 < box.offset.y < 0.1  # follows the finger
    grip.on_vertical_drag_end(MagicMock(primary_velocity=0))
    assert box.offset.y == 0 and page._budget_settings_open  # a short pull springs back
    grip.on_vertical_drag_update(MagicMock(local_delta=MagicMock(y=400)))
    grip.on_vertical_drag_end(MagicMock(primary_velocity=0))
    assert box.offset.y == 1 and not page._budget_settings_open  # dragged down far enough: closed


def test_phone_settings_button_closes_settings_again_and_the_panel_leaves_the_bar_free(storage_dir, monkeypatch):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    page = fake_page()
    flet_app.main(page)
    # Settings' own slide tasks run to the end before the call returns (not the app's endless background loops)
    page.run_task = lambda fn, *args: asyncio.run(fn(*args))
    panel = open_phone_settings(page)
    scrim, box = panel.controls
    assert box.top is not None and box.bottom == 0 and box.height is None  # fits the space under the app bar
    assert page.floating_action_button is None  # no + button floating over Settings
    page.overlay.append(None)  # open_phone_settings returns the top overlay; closing removes the panel
    open_phone_settings(page)  # the same button again
    assert not page._budget_settings_open and box.offset.y == 1 and panel not in page.overlay
    assert page.floating_action_button is not None  # and back once Settings is closed


def test_popup_fields_use_the_current_users_colours_after_a_user_switch():
    """Restarting the app for another user must not leave the previous user's field colours behind."""
    from ui_kit import style_popups

    class Page:
        def __init__(self):
            self.shown = []

        def show_dialog(self, dialog):
            self.shown.append(dialog)

    page = Page()
    style_popups(page, lambda: {"surface_alt": "#E1EBE6", "border": "#000000", "primary": "#111111"})
    style_popups(page, lambda: {"surface_alt": "#162032", "border": "#000000", "primary": "#111111"})
    field = ft.TextField()
    page.show_dialog(ft.AlertDialog(content=ft.Column([field])))
    assert field.fill_color == "#162032"
    assert len(page.shown) == 1


def test_phone_popups_do_not_open_the_keyboard_but_pc_popups_keep_the_cursor(storage_dir):
    def popup_field(page):
        field = ft.TextField(autofocus=True)
        page.show_dialog(ft.BottomSheet(content=ft.Container(content=ft.Column([ft.Row([field])]))))
        return field

    phone = fake_page()
    flet_app.main(phone)
    assert popup_field(phone).autofocus is False
    pc = fake_page()
    budget_desktop_ui.main(pc)
    assert popup_field(pc).autofocus is True


def test_phone_task_popup_keeps_extras_behind_chips(storage_dir, monkeypatch):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)  # no real page behind the controls
    page = fake_page()
    flet_app.main(page)
    roots = [page.controls, page.appbar, page.drawer, page.navigation_bar]
    switch = next(c.on_click for c in walk(roots) if getattr(getattr(c, "on_click", None), "__code__", None)
                  and "switch_section" in c.on_click.__code__.co_freevars + c.on_click.__code__.co_names
                  and "todo" in repr(getattr(c.on_click, "__defaults__", None)) + " ".join(
                      str(x.value) for x in walk(c) if isinstance(x, ft.Text)).lower())
    switch(None)
    page.floating_action_button.on_click(None)
    sheet = page.dialogs[-1]
    title = next(c for c in walk(sheet) if isinstance(c, ft.TextField) and c.autofocus)
    assert title.autofocus is True  # a new task opens with the keyboard on its title
    chips = {x.value: c for c in walk(sheet) if isinstance(c, ft.Container) and callable(c.on_click)
             for x in walk(c) if isinstance(x, ft.Text)}
    assert {"Due date", "Remind", "Folder", "Price (€)", "Subtasks"} <= set(chips)
    shown = [c for c in walk(sheet) if c.visible is not False]
    hidden_inside = {id(x) for c in walk(sheet) if c.visible is False for x in walk(c)}
    visible_fields = [c for c in shown if isinstance(c, ft.TextField) and id(c) not in hidden_inside]
    assert len(visible_fields) == 2  # title and note
    chips["Price (€)"].on_click(None)
    chips["Folder"].on_click(None)
    sheet = page.dialogs[-1]
    price = next(c for c in walk(sheet) if isinstance(c, ft.TextField) and c.label == "Price (€)")
    folder = next(c for c in walk(sheet) if isinstance(c, ft.Dropdown))
    assert "+" in [o.key for o in folder.options]
    folder.value = "+"
    folder.on_select(None)
    name = next(c for c in walk(sheet) if isinstance(c, ft.TextField) and c.label == "New folder name")
    assert name.visible
    title.value, price.value, name.value = "Buy paint", "12", "Home"
    save = next(c for c in walk(sheet) if isinstance(c, ft.FilledButton))
    save.on_click(None)
    saved = bdm.BudgetDataManager(base_dir=str(storage_dir)).todo_tasks[-1]
    assert (saved["title"], saved["amount"], saved["folder"]) == ("Buy paint", 12.0, "Home")



def test_today_page_shows_bills_and_tasks_and_marks_a_bill_paid(storage_dir, monkeypatch):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)  # no real page behind the controls
    m = bdm.BudgetDataManager(base_dir=str(storage_dir))
    m.add_recurring_bill({"description": "Rent", "price": 100, "start_date": "2026-01-01"})
    m.sync_recurring_bills_for_current_month()
    m.add_todo({"title": "Water the plants", "due_date": date.today().isoformat()})
    page = fake_page()
    budget_desktop_ui.main(page)
    desktop_tab_buttons(page)[11](None)
    shown = texts(page.controls[0])
    assert "Rent" in shown and "Water the plants" in shown
    paid = next(c for c in walk(page.controls) if isinstance(c, ft.OutlinedButton) and "Mark paid" in texts(c))
    paid.on_click(None)
    assert all(e.get("paid") for e in bdm.BudgetDataManager(base_dir=str(storage_dir)).entries if e.get("recurring_id"))
    assert "All bills are paid." in texts(page.controls[0])


def test_a_task_dropped_on_a_day_moves_there_and_keeps_its_length(storage_dir):
    m = bdm.BudgetDataManager(base_dir=str(storage_dir))
    loose = m.add_todo({"title": "Loose"})
    span = m.add_todo({"title": "Trip", "start_date": "2026-03-02", "due_date": "2026-03-04"})
    assert m.move_todo_to_day(loose["id"], date(2026, 3, 10))["due_date"] == "2026-03-10"
    moved = m.move_todo_to_day(span["id"], date(2026, 3, 30))
    assert (moved["start_date"], moved["due_date"]) == ("2026-03-30", "2026-04-01")
    assert m.move_todo_to_day(span["id"], date(2026, 3, 30)) is None  # already there
