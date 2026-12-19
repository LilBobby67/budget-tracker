"""The one-time "What's new" note after the app was updated.

The version last seen is kept in a small file in the app's data root (one per device, not per user). The popup
shows once for the new version and never again until the version changes. A fresh install does not show it.
Add the notes of each release to NOTES, newest last; the app's own version picks what to show."""
from __future__ import annotations

import os
from typing import Any, Callable, Dict, List, Optional, Tuple

import flet as ft

from app_version import APP_VERSION
from storage import write_atomic
from ui_kit import heading

SEEN_FILE = "whats_new_seen.txt"

# version -> language -> short lines, what a person would notice
NOTES: Dict[str, Dict[str, List[str]]] = {
    "2.21.0": {
        "en": [
            "To-Do: folders are tiles at the top (no sideways scrolling), with an Open / Done switch.",
            "A task's reminder in the bell can be cleared without touching the task.",
            "Outline icons for the categories, and tinted Deposit / Withdraw buttons on Savings.",
            "Upcoming dues remember being minimized.",
        ],
        "et": [
            "Ülesanded: kaustad on ülal plaatidena (külgsuunas kerimata), lisaks lüliti Pooleli / Tehtud.",
            "Ülesande meeldetuletuse saab kellalt eemaldada, ülesannet ennast muutmata.",
            "Kategooriatel on kontuurikoonid ja säästude all värvitud nupud Sissemakse / Väljavõtmine.",
            "Tulevased tähtajad jätavad meelde, et need on peidetud.",
        ],
        "ru": [
            "Задачи: папки теперь плитками сверху (без прокрутки вбок) и переключатель Открытые / Выполненные.",
            "Напоминание о задаче можно убрать из колокольчика, не меняя саму задачу.",
            "Контурные значки категорий и окрашенные кнопки «Пополнить» / «Снять» в накоплениях.",
            "Ближайшие платежи запоминают, что их свернули.",
        ],
    },
    "2.22.0": {
        "en": [
            "Weekly spendable: pick Daily or Weekly in Settings. The big card shows the one you chose, with the other beside it.",
            "To-Do: tap a task to see everything in it, then Edit. Add photos to a task, from the camera or the gallery.",
            "The big card on Finance takes the colour of your theme, and section headers match each theme better.",
            "A fresher search and filter panel, clearer outlines on transactions.",
            "Recurring bills with an end date also show how much is left to pay.",
            "Folders in To-Do can be added, edited and moved right on the tiles.",
        ],
        "et": [
            "Nädala eelarve: vali Seadetes Päevane või Nädalane. Suur kaart näitab valitut, teine on selle kõrval.",
            "Ülesanded: puuduta ülesannet, et näha kõike selles, ja seejärel Muuda. Lisa ülesandele fotosid kaamerast või galeriist.",
            "Rahanduse suur kaart võtab teema värvi ning jaotiste pealkirjad sobivad teemadega paremini.",
            "Värskem otsingu- ja filtripaneel ning selgemad ääred tehingutel.",
            "Lõppkuupäevaga püsimaksed näitavad ka, kui palju on veel maksta.",
            "Ülesannete kaustu saab lisada, muuta ja liigutada otse plaatidel.",
        ],
        "ru": [
            "Недельный лимит: выберите в настройках «По дням» или «По неделям». Большая карточка показывает выбранный, второй рядом.",
            "Задачи: нажмите на задачу, чтобы увидеть всё о ней, затем «Изменить». К задаче можно добавить фото с камеры или из галереи.",
            "Большая карточка на экране финансов принимает цвет темы, а заголовки разделов лучше подходят к каждой теме.",
            "Обновлённая панель поиска и фильтров, более чёткие контуры у транзакций.",
            "У регулярных платежей с датой окончания показана и оставшаяся к оплате сумма.",
            "Папки в задачах можно добавлять, менять и переставлять прямо на плитках.",
        ],
    },
}


def _key(version: str) -> Tuple[int, ...]:
    parts = []
    for piece in str(version).strip().lstrip("v").split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def _seen(root: str) -> Optional[str]:
    try:
        with open(os.path.join(root, SEEN_FILE), "r", encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None


def _mark(root: str, version: str) -> None:
    try:
        write_atomic(os.path.join(root, SEEN_FILE), version)
    except OSError:
        pass  # it would only be shown again


def due(root: str, has_data: bool, version: str = APP_VERSION, notes: Optional[Dict[str, Dict[str, List[str]]]] = None) -> List[Tuple[str, str]]:
    """The versions to tell about as (version, language-free key) newest first, once; [] when nothing is due.
    Marks the version as seen, so asking again gives []."""
    notes = NOTES if notes is None else notes
    seen = _seen(root)
    if seen == version:
        return []
    _mark(root, version)
    if seen is None and not has_data:  # a fresh install has nothing to be told about
        return []
    if seen is not None and _key(seen) >= _key(version):  # moved back to an older version
        return []
    wanted = [v for v in notes if _key(v) <= _key(version) and (seen is None or _key(v) > _key(seen))]
    return [(v, v) for v in sorted(wanted, key=_key, reverse=True)]


def show_once(page: ft.Page, root: str, data_mgr: Any, t: Callable[..., str], p: Optional[Dict[str, str]] = None,
              version: str = APP_VERSION, notes: Optional[Dict[str, Dict[str, List[str]]]] = None) -> bool:
    """Open the note when this run is the first after an update. True when it was shown."""
    notes = NOTES if notes is None else notes
    if not root or getattr(data_mgr, "damaged", False):
        return False
    versions = [v for v, _ in due(root, bool(getattr(data_mgr, "onboarding_completed", True)), version, notes)]
    if not versions:
        return False
    lang = getattr(data_mgr, "language", "en")
    p = p or {}
    color = p.get("text")
    body: List[ft.Control] = []
    for v in versions:
        lines = notes[v].get(lang) or notes[v]["en"]
        if len(versions) > 1:
            body.append(ft.Text(f"v{v}", size=13, weight=ft.FontWeight.BOLD, color=p.get("primary_text") or color))
        for line in lines:
            body.append(ft.Row([ft.Text("•", size=14, color=color), ft.Text(line, size=13, color=color, expand=True)],
                               spacing=8, vertical_alignment=ft.CrossAxisAlignment.START))
    page.show_dialog(ft.AlertDialog(
        bgcolor=p.get("surface"),
        title=heading(ft.Icons.NEW_RELEASES_OUTLINED, ft.Text(t("whatsnew_title", version=version), size=17, color=color)),
        scrollable=True,
        content=ft.Column(body, spacing=8, tight=True, width=340),
        actions=[ft.FilledButton(content=ft.Text(t("whatsnew_ok")), on_click=lambda _e: page.pop_dialog())],
    ))
    return True
