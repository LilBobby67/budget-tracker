"""Shared by every test."""
import pytest

import charts


@pytest.fixture(autouse=True)
def no_calm_theme_left_over():
    """Showing a calm theme mutes colours for the whole process (charts.set_calm): start each test without."""
    charts.set_calm(None)
    yield
    charts.set_calm(None)
