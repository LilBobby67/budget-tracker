"""Drive both UIs headlessly (stand-in page) to check start-up, saving and shared validation."""
import asyncio
import dataclasses
import inspect
from unittest.mock import MagicMock

import flet as ft
import pytest

import budget_data_manager as bdm
import budget_desktop_ui
import flet_app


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
