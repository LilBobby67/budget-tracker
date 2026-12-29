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
            "Ülesande meeldetuletuse saab teadete alt eemaldada, ülesannet ennast muutmata.",
            "Kategooriatel on kontuurikoonid ja säästude all värvitud nupud Sissemakse / Väljavõtmine.",
            "Tulevased tähtajad jätavad meelde, et need on peidetud.",
        ],
        "ru": [
            "Задачи: папки теперь плитками сверху (без прокрутки вбок) и переключатель Открытые / Выполненные.",
            "Напоминание о задаче можно убрать из уведомлений, не меняя саму задачу.",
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
            "Nädalaeelarve: vali Seadetes Päevane või Nädalane. Suur kaart näitab valitut, teine on selle kõrval.",
            "Ülesanded: puuduta ülesannet, et näha kõike selles, ja seejärel Muuda. Lisa ülesandele fotosid kaamerast või galeriist.",
            "Rahanduse suur kaart võtab teema värvi ning jaotiste pealkirjad sobivad teemadega paremini.",
            "Värskem otsingu- ja filtripaneel ning selgemad ääred tehingutel.",
            "Lõppkuupäevaga korduvad arved näitavad ka, kui palju on veel maksta.",
            "Ülesannete kaustu saab lisada, muuta ja liigutada otse plaatidel.",
        ],
        "ru": [
            "Недельный лимит: выберите в настройках «По дням» или «По неделям». Большая карточка показывает выбранный, второй рядом.",
            "Задачи: нажмите на задачу, чтобы увидеть всё о ней, затем «Изменить». К задаче можно добавить фото с камеры или из галереи.",
            "Большая карточка на экране финансов принимает цвет темы, а заголовки разделов лучше подходят к каждой теме.",
            "Обновлённая панель поиска и фильтров, более чёткие контуры у операций.",
            "У регулярных счетов с датой окончания показана и оставшаяся к оплате сумма.",
            "Папки в задачах можно добавлять, менять и переставлять прямо на плитках.",
        ],
    },
    "2.23.0": {
        "en": [
            "The app is now called Quillo, with new lettering. Your data stays where it was.",
            "Phone: everything you fill in slides up as a sheet, and adding an entry or a food is less crowded.",
            "Phone: Enter in a subtask moves to the next one and keeps the keyboard open.",
            "Phone: tapping a notification opens the right place. Task notifications have Done, Tomorrow and Open.",
            "Phone: less text cut off with large text or a narrow screen.",
            "More natural Estonian and Russian wording.",
        ],
        "et": [
            "Rakenduse uus nimi on Quillo, koos uue kirjaga. Sinu andmed jäävad alles.",
            "Telefonis: kõik täidetavad vormid libisevad alt üles ning kande ja toidu lisamine on selgem.",
            "Telefonis: Enter alamülesandes viib järgmisele ja klaviatuur jääb lahti.",
            "Telefonis: teate puudutamine avab õige koha. Ülesande teatel on nupud Tehtud, Homme ja Ava.",
            "Telefonis: suure teksti või kitsa ekraaniga lõigatakse teksti vähem ära.",
            "Loomulikum eestikeelne ja venekeelne sõnastus.",
        ],
        "ru": [
            "Приложение теперь называется Quillo, с новым начертанием. Ваши данные остаются на месте.",
            "На телефоне все формы выезжают снизу, а добавлять запись или еду стало удобнее.",
            "На телефоне: Enter в подзадаче переходит к следующей, клавиатура не закрывается.",
            "На телефоне: нажатие на уведомление открывает нужное место. У задач есть «Готово», «Завтра» и «Открыть».",
            "На телефоне: крупный текст и узкий экран реже обрезают надписи.",
            "Более естественные тексты на эстонском и русском.",
        ],
    },
    "2.24.0": {
        "en": [
            "Phone: share a project with other people, split a purchase between you and mark shares as paid.",
            "Phone: scan a receipt to fill in a purchase (needs your own Gemini key, set in Settings).",
            "Phone: an optional PIN for opening the app, under Settings.",
            "Phone: Undo after deleting. A purchase you have made before fills in its category.",
            "Phone: swipe between tabs, and the + button steps aside while you scroll.",
            "Phone: choosing a date takes one tap.",
        ],
        "et": [
            "Telefonis: jaga projekti teistega, jaga ostu summa omavahel ja märgi osad makstuks.",
            "Telefonis: skanni tšekk, et ost täituks ise (vajab sinu enda Gemini võtit, mille lisad seadetes).",
            "Telefonis: soovi korral küsib rakendus avamisel PIN-koodi (seadetes).",
            "Telefonis: kustutamise saab tagasi võtta. Varem tehtud ostu kategooria täitub ise.",
            "Telefonis: vaheta vahelehti pühkides; + nupp läheb kerimise ajaks eest ära.",
            "Telefonis: kuupäeva valimiseks piisab ühest puudutusest.",
        ],
        "ru": [
            "На телефоне: делитесь проектом с другими, делите покупку между участниками и отмечайте доли оплаченными.",
            "На телефоне: отсканируйте чек, чтобы покупка заполнилась сама (нужен ваш ключ Gemini, в настройках).",
            "На телефоне: по желанию PIN-код при открытии приложения (в настройках).",
            "На телефоне: удаление можно отменить. Категория знакомой покупки заполняется сама.",
            "На телефоне: вкладки переключаются свайпом, а кнопка + уходит при прокрутке.",
            "На телефоне: дата выбирается одним нажатием.",
        ],
    },
    "2.25.0": {
        "en": [
            'PC: a new layout, with a menu on the left, a Today page, and Money, Savings & wishlist, Planner, Meals and Body & progress.',
            'PC: the money figures are one slim bar; the arrow opens all of them.',
            'PC: drag a task from the list onto a calendar day to give it that date.',
            'PC: now also has shared projects, receipt scanning, task photos and a PIN lock.',
            'Phone: Done and Tomorrow on a task notification no longer open the app.',
            'Phone: a notification stays after you tap it, until you swipe it away or use a button.',
            'Phone: Settings has a button that shows this note again.',
        ],
        "et": [
            'Arvutis: uus kujundus: menüü vasakul, leht Täna ning Raha, Säästud ja soovid, Planeerija, Toidukorrad ja Keha ja areng.',
            'Arvutis: rahanäitajad on ühel kitsal ribal; nool avab need kõik.',
            'Arvutis: lohista ülesanne loendist kalendripäevale, et anda sellele kuupäev.',
            'Arvutis on nüüd ka jagatud projektid, tšeki skannimine, ülesannete fotod ja PIN-lukk.',
            'Telefonis: ülesande teate nupud Tehtud ja Homme ei ava enam rakendust.',
            'Telefonis: teade jääb pärast puudutamist alles, kuni pühid selle ära või kasutad nuppu.',
            'Telefonis: Seadetes on nupp, mis näitab seda teadet uuesti.',
        ],
        "ru": [
            'ПК: новый дизайн: меню слева, страница «Сегодня», а также «Деньги», «Накопления и желания», «Планировщик», «Питание» и «Тело и прогресс».',
            'ПК: денежные показатели собраны в одну узкую строку; стрелка открывает все.',
            'ПК: перетащите задачу из списка на день календаря, чтобы назначить дату.',
            'ПК: теперь тоже есть общие проекты, сканирование чеков, фото задач и PIN-код.',
            'Телефон: кнопки «Готово» и «Завтра» в уведомлении о задаче больше не открывают приложение.',
            'Телефон: уведомление остаётся после нажатия, пока вы не смахнёте его или не нажмёте кнопку.',
            'Телефон: в настройках есть кнопка, чтобы снова показать это сообщение.',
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
    _open(page, data_mgr, t, p, version, versions, notes)
    return True


def show_again(page: ft.Page, data_mgr: Any, t: Callable[..., str], p: Optional[Dict[str, str]] = None,
               version: str = APP_VERSION, notes: Optional[Dict[str, Dict[str, List[str]]]] = None) -> None:
    """Settings: the latest note once more. A build without its own note shows the newest one there is."""
    notes = NOTES if notes is None else notes
    latest = max([v for v in notes if _key(v) <= _key(version)] or notes, key=_key)
    _open(page, data_mgr, t, p, latest, [latest], notes)


def _open(page: ft.Page, data_mgr: Any, t: Callable[..., str], p: Optional[Dict[str, str]], version: str,
          versions: List[str], notes: Dict[str, Dict[str, List[str]]]) -> None:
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
