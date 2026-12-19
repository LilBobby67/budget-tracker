import io
from datetime import date, timedelta

import flet as ft
from PIL import Image

import budget_data_manager as bdm
import flet_app
import test_ui_wiring as _wiring
from test_ui_wiring import fake_page, texts, walk

storage_dir = _wiring.storage_dir  # fixture re-export


def _jpeg():
    out = io.BytesIO()
    Image.new("RGB", (800, 600), (10, 120, 200)).save(out, "JPEG")
    return out.getvalue()


def _todo_page(storage_dir, monkeypatch, platform=None):
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    page = fake_page()
    if platform:
        page.platform = platform
    flet_app.main(page)
    roots = [page.controls, page.appbar, page.drawer, page.navigation_bar]
    switch = next(c.on_click for c in walk(roots) if getattr(getattr(c, "on_click", None), "__code__", None)
                  and "switch_section" in c.on_click.__code__.co_freevars + c.on_click.__code__.co_names
                  and "todo" in repr(getattr(c.on_click, "__defaults__", None)) + " ".join(
                      str(x.value) for x in walk(c) if isinstance(x, ft.Text)).lower())
    switch(None)
    return page


def _tap_card(page, title):
    card = next(c for c in walk([page.controls]) if isinstance(c, ft.Container) and callable(c.on_click) and title in texts(c)
                and any(isinstance(x, ft.IconButton) for x in walk(c)))
    card.on_click(None)
    return page.dialogs[-1]


def test_tapping_a_task_shows_what_it_holds_and_edit_leads_to_the_form(storage_dir, monkeypatch):
    m = bdm.BudgetDataManager(base_dir=str(storage_dir))
    name = m.save_task_photo(_jpeg())
    due = (date.today() + timedelta(days=3)).isoformat()
    m.add_todo({"title": "Paint fence", "note": "Two coats, green", "due_date": due, "amount": 25, "photos": [name],
                "subtasks": [{"title": "Buy paint"}]})
    page = _todo_page(storage_dir, monkeypatch)
    view = _tap_card(page, "Paint fence")
    shown = " | ".join(texts(view))
    assert "Two coats, green" in shown and "Buy paint" in shown and "Photos" in shown and "Edit" in shown
    assert not any(isinstance(c, ft.TextField) for c in walk(view))  # read only: no form yet
    edit = next(c for c in walk(view) if isinstance(c, ft.FilledButton) and "Edit" in texts(c))
    edit.on_click(None)
    form = page.dialogs[-1]
    assert any(isinstance(c, ft.TextField) and c.value == "Paint fence" for c in walk(form))


def test_the_phone_offers_the_camera_next_to_the_gallery(storage_dir, monkeypatch):
    page = _todo_page(storage_dir, monkeypatch, ft.PagePlatform.ANDROID)
    page.floating_action_button.on_click(None)
    sheet = page.dialogs[-1]
    chip = next(c for c in walk(sheet) if isinstance(c, ft.Container) and callable(c.on_click) and "Photos" in texts(c))
    chip.on_click(None)
    labels = texts(page.dialogs[-1])
    assert "Camera" in labels and "Gallery" in labels


def test_the_pc_offers_only_the_file_picker(storage_dir, monkeypatch):
    page = _todo_page(storage_dir, monkeypatch)
    page.floating_action_button.on_click(None)
    sheet = page.dialogs[-1]
    next(c for c in walk(sheet) if isinstance(c, ft.Container) and callable(c.on_click) and "Photos" in texts(c)).on_click(None)
    labels = texts(page.dialogs[-1])
    assert "Add photo" in labels and "Camera" not in labels
