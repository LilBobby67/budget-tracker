import asyncio
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import charts


class ResponsiveCanvasResizeTests(unittest.IsolatedAsyncioTestCase):
    async def test_resize_events_are_coalesced_until_resizing_pauses(self):
        redraw_sizes = []

        class FakeCanvas:
            def __init__(self, shapes, **_kwargs):
                self.shapes = shapes
                self.update_calls = 0
                self.resize_interval = _kwargs.get("resize_interval")

            def update(self):
                self.update_calls += 1

        with (
            patch.object(charts.cv, "Canvas", FakeCanvas),
            patch.object(
                charts.ft,
                "Container",
                side_effect=lambda content, **_kwargs: SimpleNamespace(content=content),
            ),
        ):
            container = charts.make_responsive_canvas(
                lambda width, height: redraw_sizes.append((width, height)) or [],
                default_w=520.0,
                height=210.0,
            )

        canvas = container.content
        self.assertEqual(canvas.resize_interval, charts.CANVAS_RESIZE_INTERVAL_MS)
        resize = canvas.on_resize
        first_resize = asyncio.create_task(resize(SimpleNamespace(width=700, height=210)))
        await asyncio.sleep(0.1)
        latest_resize = asyncio.create_task(resize(SimpleNamespace(width=800, height=210)))
        await asyncio.gather(first_resize, latest_resize)

        self.assertEqual(redraw_sizes, [(520.0, 210.0), (800.0, 210.0)])
        self.assertEqual(canvas.update_calls, 1)


if __name__ == "__main__":
    unittest.main()

class ProjectLayoutTests(unittest.TestCase):
    def test_no_local_module_shadows_flets_runtime_package(self):
        import os

        here = os.path.dirname(os.path.abspath(__file__))
        self.assertFalse(os.path.exists(os.path.join(here, "flet_desktop.py")))
