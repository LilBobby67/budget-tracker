import asyncio
import io
import os
from unittest.mock import MagicMock

import flet as ft
from PIL import Image

import budget_data_manager as bdm
import flet_app
import test_ui_wiring as _wiring
from test_ui_wiring import fake_page, texts, walk

storage_dir = _wiring.storage_dir  # fixture re-export


def _jpeg():
    out = io.BytesIO()
    Image.new("RGB", (2400, 1800), (10, 120, 200)).save(out, "JPEG")
    return out.getvalue()


def _new_task_sheet(monkeypatch):
    """The phone's new-task sheet, with a picker that hands back one picture."""
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)

    class Picker:
        async def pick_files(self, **kw):
            return [MagicMock(bytes=_jpeg(), path=None)]

    page = fake_page()
    page._budget_photo_picker = Picker()
    flet_app.main(page)
    roots = [page.controls, page.appbar, page.drawer, page.navigation_bar]
    switch = next(c.on_click for c in walk(roots) if getattr(getattr(c, "on_click", None), "__code__", None)
                  and "switch_section" in c.on_click.__code__.co_freevars + c.on_click.__code__.co_names
                  and "todo" in repr(getattr(c.on_click, "__defaults__", None)) + " ".join(
                      str(x.value) for x in walk(c) if isinstance(x, ft.Text)).lower())
    switch(None)
    page.floating_action_button.on_click(None)
    return page, page.dialogs[-1]


def _press(sheet, label):
    hits = [c for c in walk(sheet) if isinstance(c, ft.Container) and callable(c.on_click) and label in texts(c)]
    return hits[-1]


def test_a_picture_added_in_the_sheet_is_kept_on_save_and_removed_with_its_task(storage_dir, monkeypatch):
    page, sheet = _new_task_sheet(monkeypatch)
    _press(sheet, "Photos").on_click(None)
    sheet = page.dialogs[-1]
    asyncio.run(_press(sheet, "Add photo").on_click(None))
    m = bdm.BudgetDataManager(base_dir=str(storage_dir))
    files = os.listdir(m.photo_dir)
    assert len(files) == 1
    next(c for c in walk(sheet) if isinstance(c, ft.TextField) and c.autofocus).value = "Fix tap"
    next(c for c in walk(sheet) if isinstance(c, ft.FilledButton)).on_click(None)
    m = bdm.BudgetDataManager(base_dir=str(storage_dir))
    assert m.todo_tasks[0]["photos"] == files
    m.delete_todo(m.todo_tasks[0]["id"])
    assert os.listdir(m.photo_dir) == []


def test_a_sheet_closed_without_saving_drops_what_it_picked(storage_dir, monkeypatch):
    page, sheet = _new_task_sheet(monkeypatch)
    _press(sheet, "Photos").on_click(None)
    sheet = page.dialogs[-1]
    asyncio.run(_press(sheet, "Add photo").on_click(None))
    photo_dir = bdm.BudgetDataManager(base_dir=str(storage_dir)).photo_dir
    assert len(os.listdir(photo_dir)) == 1
    sheet.on_dismiss(None)  # swiped away
    assert os.listdir(photo_dir) == []


def test_taking_a_picture_off_a_new_task_deletes_its_file_at_once(storage_dir, monkeypatch):
    page, sheet = _new_task_sheet(monkeypatch)
    _press(sheet, "Photos").on_click(None)
    sheet = page.dialogs[-1]
    asyncio.run(_press(sheet, "Add photo").on_click(None))
    photo_dir = bdm.BudgetDataManager(base_dir=str(storage_dir)).photo_dir
    cross = next(c for c in walk(sheet) if isinstance(c, ft.Container) and c.tooltip == "Delete")
    cross.on_click(None)
    assert os.listdir(photo_dir) == []
