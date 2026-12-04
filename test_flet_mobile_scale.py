import unittest

import flet as ft

import flet_app
from translations import LANGUAGES, TRANSLATIONS


class MobileScaleTests(unittest.TestCase):
    def test_mobile_salary_action_is_compact_and_desktop_keeps_its_label(self):
        mobile_content = flet_app._salary_today_content("💰 Зарплата!", True)
        desktop_content = flet_app._salary_today_content("💰 Salary!", False)

        self.assertIsInstance(mobile_content, ft.Icon)
        self.assertIsInstance(desktop_content, ft.Text)
        self.assertEqual(desktop_content.value, "💰 Salary!")

    def test_mobile_empty_state_uses_add_button_guidance_in_every_language(self):
        self.assertEqual(flet_app._empty_transactions_message_key(True), "empty_trans_none_mobile")
        self.assertEqual(flet_app._empty_transactions_message_key(False), "empty_trans_none")
        for language in LANGUAGES:
            self.assertIn("empty_trans_none_mobile", TRANSLATIONS[language])
            self.assertIn("chart_cf_remaining", TRANSLATIONS[language])

    def test_mobile_scale_resizes_layout_wraps_and_restores_originals(self):
        text = ft.Text("Translated label", size=12)
        row = ft.Row([text], spacing=6)
        base_run_spacing = row.run_spacing
        root = ft.Container(
            content=row,
            width=120,
            height=44,
            padding=ft.Padding(8, 4, 8, 4),
            margin=ft.Margin(1, 2, 3, 4),
        )

        flet_app._scale_control_tree(root, 1.5)
        self.assertEqual(root.width, 180)
        self.assertEqual(root.height, 66)
        self.assertEqual(root.padding, ft.Padding(12, 6, 12, 6))
        self.assertEqual(root.margin, ft.Margin(1.5, 3, 4.5, 6))
        self.assertEqual(text.size, 18)
        self.assertTrue(row.wrap)
        self.assertEqual(row.spacing, 9)
        self.assertEqual(row.run_spacing, base_run_spacing * 1.5)

        flet_app._scale_control_tree(root, 1.5)
        self.assertEqual(root.width, 180)
        self.assertEqual(text.size, 18)

        flet_app._scale_control_tree(root, 1.0)
        self.assertEqual(root.width, 120)
        self.assertEqual(root.height, 44)
        self.assertEqual(root.padding, ft.Padding(8, 4, 8, 4))
        self.assertEqual(root.margin, ft.Margin(1, 2, 3, 4))
        self.assertEqual(text.size, 12)
        self.assertFalse(row.wrap)
        self.assertEqual(row.spacing, 6)
        self.assertEqual(row.run_spacing, base_run_spacing)

    def test_horizontal_scroll_rows_do_not_switch_to_wrapping(self):
        row = ft.Row([], scroll=ft.ScrollMode.AUTO)

        flet_app._scale_control_tree(row, 1.5)

        self.assertFalse(row.wrap)

    def test_scale_does_not_wrap_rows_with_expanding_children(self):
        row = ft.Row([ft.Container(expand=True)])

        flet_app._scale_control_tree(row, 1.5)

        self.assertFalse(row.wrap)

    def test_mobile_navigation_bars_scale_with_content(self):
        app_bar = ft.AppBar(toolbar_height=64)
        navigation_bar = ft.NavigationBar(height=80)

        flet_app._scale_control_tree(app_bar, 1.5)
        flet_app._scale_control_tree(navigation_bar, 1.5)

        self.assertEqual(app_bar.toolbar_height, 96)
        self.assertEqual(navigation_bar.height, 120)

    def test_non_responsive_layout_keeps_geometry_unchanged(self):
        text = ft.Text("Desktop label", size=12)
        row = ft.Row([text], spacing=6)
        root = ft.Container(content=row, width=120, height=44, padding=8)

        flet_app._scale_control_tree(root, 1.5, responsive=False)

        self.assertEqual(root.width, 120)
        self.assertEqual(root.height, 44)
        self.assertEqual(root.padding, 8)
        self.assertEqual(text.size, 18)
        self.assertFalse(row.wrap)
        self.assertEqual(row.spacing, 6)


if __name__ == "__main__":
    unittest.main()