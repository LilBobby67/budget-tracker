"""Calm themes mute every colour on screen, the fixed ones too; the other themes keep theirs exactly."""
import colorsys

import pytest

import charts
from budget_data_manager import CALM_THEMES, COLOR_THEME_ORDER, COLOR_THEMES, resolve_theme_palette
import flet as ft

from ui_kit import CATEGORY_COLORS, FOLDER_COLORS, folder_look, readable, refine_palette, section_hue


def saturation(color: str) -> float:
    s = color.lstrip("#")[-6:]
    r, g, b = (int(s[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return colorsys.rgb_to_hls(r, g, b)[2]


def test_calm_themes_are_listed_and_named():
    for key in CALM_THEMES:
        assert key in COLOR_THEME_ORDER and key in COLOR_THEMES


def test_as_many_calm_themes_as_standard_ones():
    standard = [k for k in COLOR_THEME_ORDER if k not in CALM_THEMES]
    assert len(standard) == len(CALM_THEMES) == len(set(CALM_THEMES))


@pytest.mark.parametrize("key", CALM_THEMES)
@pytest.mark.parametrize("dark", [False, True])
def test_calm_theme_mutes_fixed_colours(key, dark):
    p = refine_palette(resolve_theme_palette(key, dark))
    assert "calm" not in p
    cap = float(COLOR_THEMES[key]["palette"]["calm"][1 if dark else 0])
    for color in [*FOLDER_COLORS, *CATEGORY_COLORS.values(), "#F43F5E", "#10B981"]:
        assert saturation(charts.hue(color)) <= cap + 0.01
        assert saturation(readable(color)) <= cap + 0.01
    assert saturation(charts.with_alpha("#EC4899", 0.5)) <= cap + 0.01


def test_other_themes_keep_their_colours():
    refine_palette(resolve_theme_palette("calm_forest", False))
    refine_palette(resolve_theme_palette("classic", False))
    assert charts.hue("#F43F5E") == "#F43F5E"
    assert charts.with_alpha("#10B981", 1.0) == "#FF10B981"


def test_calm_theme_has_its_own_section_colours():
    p = refine_palette(resolve_theme_palette("calm_slate", False))
    hues = {section_hue(icon, p) for icon in (ft.Icons.PAYMENTS_OUTLINED, ft.Icons.AUTORENEW_ROUNDED,
                                              ft.Icons.CALENDAR_MONTH_OUTLINED, ft.Icons.RECEIPT_LONG_OUTLINED)}
    assert hues == {p["sec_income"], p["sec_bills"], p["sec_dues"], p["sec_other"]}
    classic = refine_palette(resolve_theme_palette("classic", False))
    assert section_hue(ft.Icons.AUTORENEW_ROUNDED, classic) not in hues


def test_colours_the_user_picked_are_muted_too():
    p = refine_palette(resolve_theme_palette("calm_forest", False))
    look = folder_look("#E5484D", p)
    assert look["border"].left.color.endswith(charts.hue("#E5484D").lstrip("#"))
    assert charts.hue("#E5484D") != "#E5484D"
    assert look["border_radius"]  # rounded: the border is even on every side


def test_no_icon_wrapped_around_a_heading():
    """titled() takes a Text; a heading() (a Row) inside it crashed the phone's Wishlist form."""
    import pathlib
    import re
    for name in ("flet_app.py", "budget_desktop_ui.py", "nutrition_ui.py"):
        source = pathlib.Path(__file__).with_name(name).read_text(encoding="utf-8")
        assert not re.search(r"titled\([^()]*,\s*heading\(", source), name


def test_people_starting_fresh_get_a_calm_theme(tmp_path):
    from budget_data_manager import BudgetDataManager, DEFAULT_COLOR_THEME
    assert DEFAULT_COLOR_THEME in CALM_THEMES
    assert BudgetDataManager(base_dir=str(tmp_path)).color_theme == DEFAULT_COLOR_THEME


def test_other_themes_get_four_different_section_colours_of_their_own():
    icons = (ft.Icons.PAYMENTS_OUTLINED, ft.Icons.AUTORENEW_ROUNDED, ft.Icons.CALENDAR_MONTH_OUTLINED, ft.Icons.RECEIPT_LONG_OUTLINED)
    for theme in ("classic", "mint_light", "peach_light", "sky_light", "lavender_light", "rose_dark", "gold_dark"):
        for dark in (False, True):
            p = refine_palette(resolve_theme_palette(theme, dark))
            hues = [section_hue(icon, p) for icon in icons]
            assert len(set(hues)) == 4, (theme, dark, hues)
