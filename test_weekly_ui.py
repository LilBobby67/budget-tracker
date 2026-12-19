import re
from datetime import date, timedelta

import flet as ft

import budget_data_manager as bdm
import flet_app
import test_ui_wiring as _wiring
from test_ui_wiring import fake_page, open_phone_settings, texts, walk

storage_dir = _wiring.storage_dir  # fixture re-export


def _start(storage_dir, mode):
    m = bdm.BudgetDataManager(base_dir=str(storage_dir))
    today = date.today()
    m.set_salary(2100.0)
    m.period_start, m.period_end = today - timedelta(days=3), today + timedelta(days=17)
    m.set_spend_mode(mode)
    m.save_config()
    page = fake_page()
    page.width = 400
    flet_app.main(page)
    return page


def test_the_big_card_follows_the_chosen_mode(storage_dir, monkeypatch):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    weekly = " ".join(texts(_start(storage_dir, "weekly").controls))
    assert "LEFT THIS WEEK" in weekly and "Daily spendable:" in weekly and "Weekly spendable" not in weekly
    assert re.search(r"Daily spendable: €[\d,.]+ / €[\d,.]+", weekly)  # what is left of today / today's share
    daily = " ".join(texts(_start(storage_dir, "daily").controls))
    assert re.search(r"Weekly spendable: €[\d,.]+ / €[\d,.]+", daily) and "LEFT THIS WEEK" not in daily


def test_the_mode_can_be_picked_in_settings(storage_dir, monkeypatch):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    page = _start(storage_dir, "daily")
    panel = open_phone_settings(page)
    weekly = next(c for c in walk(panel) if getattr(c, "on_click", None) and "Weekly" in texts(c) and not texts(c).count("Daily"))
    weekly.on_click(None)
    assert bdm.BudgetDataManager(base_dir=str(storage_dir)).spend_mode == "weekly"
