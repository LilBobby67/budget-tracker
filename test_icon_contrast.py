from budget_data_manager import COLOR_THEMES, resolve_theme_palette
import ui_kit


def test_icons_stay_visible_in_every_theme():
    for theme in COLOR_THEMES:
        for dark in (False, True):
            p = ui_kit.refine_palette(resolve_theme_palette(theme, dark))
            grounds = [p["surface"], p["bg"], p["surface_alt"]]
            for hue in set(ui_kit._ICON_FAMILIES.values()) | {p["muted"], p["primary"]}:
                shown = ui_kit.readable(hue)
                assert min(ui_kit.contrast_ratio(shown, g) for g in grounds) >= 3.0, (theme, dark, hue, shown)
