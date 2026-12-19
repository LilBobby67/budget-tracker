"""Shared by every test."""
import types

import pytest

import charts
import data_ui


@pytest.fixture(autouse=True)
def no_calm_theme_left_over():
    """Showing a calm theme mutes colours for the whole process (charts.set_calm): start each test without."""
    charts.set_calm(None)
    yield
    charts.set_calm(None)



@pytest.fixture(autouse=True)
def no_whats_new_popup(monkeypatch):
    """Releases stamp a real version, which would open the What's new popup over every UI test (test_whats_new.py calls the module directly)."""
    monkeypatch.setattr(data_ui, "whats_new", types.SimpleNamespace(show_once=lambda *a, **k: False))
