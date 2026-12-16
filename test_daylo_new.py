"""Daylo New (branch daylo-new): every screen, page and form opens on real data, and the phone's back button steps back."""
import asyncio
import os
from datetime import date, timedelta
import sys
from unittest.mock import AsyncMock, MagicMock

import flet as ft
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "daylo_new"))

import dn_main  # noqa: E402
from test_ui_wiring import fake_page, texts, walk  # noqa: E402


def make_app(root, monkeypatch, started_days_ago=0):
    """Daylo New on a fresh folder; ``started_days_ago`` backdates the first period, so an early payday leaves an earlier one."""
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)  # no real page behind the controls
    import budget_data_manager
    monkeypatch.setattr(budget_data_manager.BudgetDataManager, "prefetch_rates", lambda self: None)  # no network in tests
    for module, name in ((budget_data_manager, "resolve_storage_dir"), (dn_main.updater, "check_latest"), (dn_main.sync_cloud, "_request")):
        monkeypatch.setattr(module, name, getattr(module, name))  # isolate() replaces these: put them back after the test
    dn_main.isolate(str(root))
    import dn_app
    real = date.today()

    class Ago(date):
        @classmethod
        def today(cls):
            return real - timedelta(days=started_days_ago)
    page = fake_page()
    page.views = [ft.View(route="/")]
    with monkeypatch.context() as patch:
        patch.setattr(budget_data_manager, "date", Ago)
        app = dn_app.X(page, str(root))
        app.m.complete_onboarding(500, 100, 2000, 10)
    app.n.set_enabled(True)
    app.start()
    return app


@pytest.fixture
def x(tmp_path, monkeypatch):
    return make_app(tmp_path, monkeypatch)


def shown(x):
    return texts(x.body)


def test_every_tab_page_and_form_opens(x):
    import dn_app
    import dn_screens
    for tab in range(4):
        x.go(tab)
    for name in dn_screens.TABS:
        x.go_money(name)
    for name in ("List", "Calendar"):
        x.prefs["tasks_tab"] = name
        x.go(2)
    for name in dn_screens.FOOD_TABS:
        x.prefs["food_tab"] = name
        x.go(3)
        assert x.body.content is not None
    for name in dn_screens.PAGES:
        if name != "onboarding":
            x.stack = []
            x.go_page(name)
    x.m.add_entry(dict(description="Bread", price=2.5, category="Food", necessity="Essential"))
    x.m.add_wishlist_item(dict(description="Lamp", price=40))
    args = {"entry": (x.m.entries[0],), "wish": (x.m.wishlist[0],), "savings": ("deposit",), "saving": (x.m.savings_entries[0],)}
    for name in dn_app.SHEETS:
        before = len(x.page.dialogs)
        getattr(x, name + "_sheet")(*args.get(name, ()))
        assert len(x.page.dialogs) == before + 1, name


def test_food_shows_the_full_food_section(x):
    x.prefs["food_tab"] = "Body"
    x.go(3)
    x.prefs["food_tab"] = "Library"
    x.go(3)
    assert any(isinstance(c, ft.Container) for c in walk(x.body))


def back(x):
    view = x.page.views[0]
    assert view.can_pop is False and view.on_confirm_pop
    asyncio.run(view.on_confirm_pop(MagicMock(control=MagicMock(confirm_pop=AsyncMock()))))


def test_phone_back_steps_back_and_leaves_only_from_today(x):
    view = x.page.views[0]
    assert view.can_pop is True  # Today: back closes the app as usual
    x.go(2)
    back(x)
    assert x.tab == 0 and view.can_pop is True
    x.go_page("settings")
    x.go_page("appearance")
    back(x)
    assert x.stack == ["settings"]
    back(x)
    assert x.stack == [] and view.can_pop is True


def test_settings_reaches_backups_reminders_and_food_settings(x):
    x.go_page("settings")
    words = " ".join(shown(x))
    for name in ("Backups and restore", "Reminders", "Food settings"):
        assert name in words
    for page in ("backup", "reminders", "food_settings"):
        x.stack = []
        x.go_page(page)
        assert len(shown(x)) > 2


def tap(root, words):
    """Click the innermost clickable control showing these words."""
    hits = [c for c in walk(root) if getattr(c, "on_click", None) and words in " ".join(texts(c))]
    assert hits, words
    result = hits[-1].on_click(None)
    if asyncio.iscoroutine(result):
        asyncio.run(result)


def fill(root, hint, value):
    box = next(c for c in walk(root) if isinstance(c, ft.TextField) and hint in (c.hint_text or ""))
    box.value = value
    if box.on_change:
        box.on_change(None)


def test_a_want_with_the_mindful_pause_can_wait_on_the_wishlist(x):
    x.m.set_mindful_check(True)
    x.add_sheet()
    sheet = x.page.dialogs[-1]
    fill(sheet, "0.00", "30")
    tap(sheet, "Want")
    tap(x.page.dialogs[-1], "Add ")
    assert "Wait 48 hours first" in " ".join(texts(x.page.dialogs[-1]))
    tap(x.page.dialogs[-1], "Wait 48 hours first")
    assert [w["description"] for w in x.m.wishlist] == ["Food"] and not x.m.entries


def test_more_than_today_asks_first(x):
    x.add_sheet()
    sheet = x.page.dialogs[-1]
    fill(sheet, "0.00", "400")
    tap(sheet, "Add ")
    assert "More than today's budget" in " ".join(texts(x.page.dialogs[-1]))
    assert not x.m.entries
    tap(x.page.dialogs[-1], "Buy it")
    assert x.m.entries[0]["price"] == 400


def test_resisting_and_extra_income_and_links(x):
    x.resist_sheet()
    fill(x.page.dialogs[-1], "What did you not buy?", "Shoes")
    fill(x.page.dialogs[-1], "Price", "80")
    tap(x.page.dialogs[-1], "Count it")
    assert x.m.resisted[0]["price"] == 80

    x.income_sheet()
    fill(x.page.dialogs[-1], "Amount", "50")
    tap(x.page.dialogs[-1], "Add")
    item = x.m.extra_incomes[0]
    x.income_sheet(item)
    fill(x.page.dialogs[-1], "Amount", "60")
    tap(x.page.dialogs[-1], "Save")
    assert x.m.extra_incomes[0]["amount"] == 60

    trip = x.m.add_entry(dict(description="Trip", price=300, category="Entertainment", necessity="Unnecessary"))
    coffee = x.m.add_entry(dict(description="Coffee", price=4, category="Food", necessity="Unnecessary"))
    x.entry_sheet(coffee)
    tap(x.page.dialogs[-1], "Part of a bigger purchase")
    tap(x.page.dialogs[-1], "Trip")
    assert x.m.linked_parent(next(e for e in x.m.entries if e["id"] == coffee["id"]))["id"] == trip["id"]


def test_a_paid_task_says_what_it_spent(x):
    task = x.m.add_todo(dict(title="Haircut", amount=25))
    x.toggle_task(task["id"])
    assert "spent" in " ".join(texts(x.page.dialogs[-1]))


def test_an_earlier_period_opens_read_only_and_goes_back(tmp_path, monkeypatch):
    x = make_app(tmp_path, monkeypatch, started_days_ago=10)
    ok, _ = x.m.trigger_early_payday(date.today().isoformat())
    assert ok and len(x.m.list_available_months()) >= 2
    x.period_sheet()
    sheet = x.page.dialogs[-1]
    tap(sheet, "Earlier period")
    assert x.m.view_mode
    x.go_money("Spending")
    words = " ".join(shown(x))
    assert "Back to the current period" in words
    tap(x.body, "Back to the current period")
    assert not x.m.view_mode


def test_the_size_setting_scales_the_screens(x):
    x.go(0)
    before = max(c.size or 0 for c in walk(x.body) if isinstance(c, ft.Text))
    x.m.set_ui_scale(1.5)
    x.go(0)
    after = max(c.size or 0 for c in walk(x.body) if isinstance(c, ft.Text))
    assert after > before
