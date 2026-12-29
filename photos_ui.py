"""Pictures on a task, for the PC app: add them from files, look, remove."""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

import flet as ft

from budget_data_manager import MAX_TASK_PHOTOS


async def pick_images(page: ft.Page, many: bool = True) -> List[bytes]:
    """The pictures chosen in a file window; empty when it was closed."""
    picker = getattr(page, "_budget_photo_picker", None)
    if picker is None:
        picker = ft.FilePicker()
        page.services.append(picker)
        page._budget_photo_picker = picker
    files = await picker.pick_files(file_type=ft.FilePickerFileType.IMAGE, allow_multiple=many, with_data=True)
    out = []
    for item in files or []:
        raw = item.bytes
        if raw is None and item.path:
            try:
                with open(item.path, "rb") as f:
                    raw = f.read()
            except OSError:
                continue
        if raw:
            out.append(raw)
    return out


def build_photo_box(page: ft.Page, data_mgr, t: Callable[..., str], p: Dict[str, str], photos: List[str],
                    added: List[str], toast: Callable[..., Any], read_only: bool = False) -> ft.Control:
    """``photos`` is the task's list and is changed in place; ``added`` collects the ones not saved yet."""
    box = ft.Row([], spacing=8, run_spacing=8, wrap=True)

    def read(name: str) -> Optional[bytes]:
        try:
            with open(data_mgr.photo_path(name), "rb") as f:
                return f.read()
        except OSError:
            return None

    def show(raw: bytes) -> None:
        page.show_dialog(ft.AlertDialog(
            bgcolor=p["surface"], content_padding=8,
            content=ft.Image(src=raw, fit=ft.BoxFit.CONTAIN, width=min(page.width or 900, 900) - 120,
                             height=(page.height or 700) - 160),
        ))

    def drop(name: str) -> None:
        photos.remove(name)
        if name in added:  # never saved on a task: nothing else uses it
            added.remove(name)
            data_mgr.delete_photo_files([name])
        paint()
        box.update()

    async def pick(_e=None) -> None:
        refused = False
        for raw in await pick_images(page):
            if len(photos) >= MAX_TASK_PHOTOS:
                break
            name = data_mgr.save_task_photo(raw)
            if name is None:
                refused = True
                continue
            photos.append(name)
            added.append(name)
        if refused:
            toast(t("todo_photo_bad"), kind="warn")
        paint()
        box.update()

    def paint() -> None:
        tiles: List[ft.Control] = []
        for name in photos:
            raw = read(name)
            face: ft.Control = (
                ft.Image(src=raw, fit=ft.BoxFit.COVER, width=72, height=72, border_radius=8, cache_width=200)
                if raw is not None else
                ft.Container(width=72, height=72, border_radius=8, bgcolor=p["surface_alt"], alignment=ft.Alignment.CENTER,
                             tooltip=t("todo_photo_missing"),
                             content=ft.Icon(ft.Icons.IMAGE_NOT_SUPPORTED_OUTLINED, color=p["muted"], size=26))
            )
            stack: List[ft.Control] = [ft.Container(face, ink=raw is not None, padding=ft.Padding(0, 8, 8, 0),
                                                    on_click=(lambda _e, r=raw: show(r)) if raw is not None else None)]
            if not read_only:
                stack.append(ft.Container(
                    content=ft.Icon(ft.Icons.CLOSE_ROUNDED, size=13, color=p["surface"]), width=20, height=20,
                    border_radius=10, bgcolor=p["muted"], alignment=ft.Alignment.CENTER, right=0, top=0, ink=True,
                    tooltip=t("btn_delete"), on_click=lambda _e, n=name: drop(n),
                ))
            tiles.append(ft.Stack(stack, width=80, height=80))
        if not read_only and len(photos) < MAX_TASK_PHOTOS:
            tiles.append(ft.OutlinedButton(content=ft.Text(t("todo_photo_add"), size=11.5),
                                           icon=ft.Icons.ADD_A_PHOTO_OUTLINED, on_click=pick))
        box.controls = tiles

    paint()
    return box
