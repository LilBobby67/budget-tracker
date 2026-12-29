from unittest.mock import MagicMock

import flet as ft

import types
import whats_new

NOTES = {"1.0.0": {"en": ["old"]}, "2.0.0": {"en": ["two"], "et": ["kaks"]}, "3.0.0": {"en": ["three"]}}


def test_a_fresh_install_is_told_nothing_and_not_again(tmp_path):
    assert whats_new.due(str(tmp_path), has_data=False, version="3.0.0", notes=NOTES) == []
    assert whats_new.due(str(tmp_path), has_data=True, version="3.0.0", notes=NOTES) == []  # marked as seen already


def test_an_update_is_told_once(tmp_path):
    (tmp_path / whats_new.SEEN_FILE).write_text("1.0.0")
    assert [v for v, _ in whats_new.due(str(tmp_path), True, "3.0.0", NOTES)] == ["3.0.0", "2.0.0"]  # what came since, newest first
    assert whats_new.due(str(tmp_path), True, "3.0.0", NOTES) == []  # never again for this version
    assert [v for v, _ in whats_new.due(str(tmp_path), True, "3.0.1", {**NOTES, "3.0.1": {"en": ["x"]}})] == ["3.0.1"]  # until the next update


def test_an_existing_install_without_a_marker_gets_the_notes_once(tmp_path):
    assert [v for v, _ in whats_new.due(str(tmp_path), True, "2.0.0", NOTES)] == ["2.0.0", "1.0.0"]
    assert whats_new.due(str(tmp_path), True, "2.0.0", NOTES) == []


def test_going_back_to_an_older_version_shows_nothing(tmp_path):
    (tmp_path / whats_new.SEEN_FILE).write_text("3.0.0")
    assert whats_new.due(str(tmp_path), True, "2.0.0", NOTES) == []


def test_the_popup_uses_the_users_language_and_opens_only_once(tmp_path):
    (tmp_path / whats_new.SEEN_FILE).write_text("1.0.0")
    page = MagicMock()
    shown = []
    page.show_dialog = shown.append
    data = MagicMock(language="et", damaged=False, onboarding_completed=True)
    t = lambda key, **kw: key
    assert whats_new.show_once(page, str(tmp_path), data, t, version="2.0.0", notes=NOTES)
    texts = [c.value for c in _walk(shown[0].content) if isinstance(c, ft.Text)]
    assert "kaks" in texts and "two" not in texts
    assert not whats_new.show_once(page, str(tmp_path), data, t, version="2.0.0", notes=NOTES)
    assert len(shown) == 1


def test_this_release_has_notes_in_every_language():
    for version, by_lang in whats_new.NOTES.items():
        assert {"en", "et", "ru"} <= set(by_lang), version
        assert len({len(lines) for lines in by_lang.values()}) == 1, version


def _walk(node):
    yield node
    for attr in ("content", "controls"):
        child = getattr(node, attr, None)
        if isinstance(child, list):
            for c in child:
                yield from _walk(c)
        elif child is not None and not isinstance(child, str):
            yield from _walk(child)


def test_show_again_repeats_the_latest_note():
    page = MagicMock()
    whats_new.show_again(page, types.SimpleNamespace(language="en"), lambda k, **kw: f"{k} {kw}", version="2.0.5",
                         notes={"1.0.0": {"en": ["a"]}, "2.0.0": {"en": ["b"]}, "3.0.0": {"en": ["c"]}})
    assert "2.0.0" in page.show_dialog.call_args[0][0].title.controls[-1].value
