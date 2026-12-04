import os
import sys
import types
import unittest
from unittest.mock import patch

from flet.utils import pip

import main


class FletDesktopRuntimePreloadTests(unittest.TestCase):
    def test_local_ui_module_does_not_shadow_runtime_during_preload(self):
        app_dir = os.path.normcase(os.path.dirname(os.path.abspath(main.__file__)))
        local_module = types.ModuleType("flet_desktop")
        local_module.__file__ = os.path.join(app_dir, "flet_desktop.py")
        previous_module = sys.modules.get("flet_desktop")
        sys.modules["flet_desktop"] = local_module

        def assert_app_dir_is_excluded():
            search_paths = {
                os.path.normcase(os.path.abspath(path or "."))
                for path in sys.path
            }
            self.assertNotIn(app_dir, search_paths)

        try:
            with patch.object(
                pip,
                "ensure_flet_desktop_package_installed",
                side_effect=assert_app_dir_is_excluded,
            ) as ensure_runtime:
                main._preload_real_flet_desktop_runtime()

            ensure_runtime.assert_called_once_with()
            import flet_desktop

            self.assertIsNot(flet_desktop, local_module)
            self.assertTrue(hasattr(flet_desktop, "close_flet_view"))
        finally:
            if previous_module is None:
                sys.modules.pop("flet_desktop", None)
            else:
                sys.modules["flet_desktop"] = previous_module


if __name__ == "__main__":
    unittest.main()