"""MyWhoosh ERG intensity: find the − / + bar at press time, then click inside MyWhoosh."""
import asyncio
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtGui import QImage, QPainter

from swift_click.mywhoosh import intensity_vision
from swift_click.core.settings import ACTIONS
from swift_click.system.window_actions import Window
from tests.test_window_actions import WindowTests

FIXTURE = Path(__file__).with_name("fixtures")
BAR = FIXTURE / "intensity-bar.png"          # Real MyWhoosh “Intensity 100%” bar.
SCENE = FIXTURE / "junction-two.png"


def buttons(image, view_height=1080):
    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    raw = bytes(image.constBits())[: image.bytesPerLine() * image.height()]
    return intensity_vision.find_buttons(raw, image.width(), image.height(), image.bytesPerLine(), view_height)


def view_with_bar(x, y, scale=1.):
    from PySide6.QtCore import Qt
    bar = QImage(str(BAR))
    if scale != 1.:
        # Windows display scaling: MyWhoosh draws the same bar larger in the same view.
        bar = bar.scaled(round(bar.width() * scale), round(bar.height() * scale),
                         Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    view = QImage(1920, 1080, QImage.Format.Format_ARGB32)
    view.fill(0xFF5A6470)
    painter = QPainter(view)
    painter.drawImage(200, 300, QImage(str(SCENE)))
    painter.drawImage(x, y, bar)
    painter.end()
    return view


class IntensityVisionTests(unittest.TestCase):
    def test_reads_minus_on_the_left_and_plus_on_the_right(self):
        found = buttons(QImage(str(BAR)))
        self.assertEqual(set(found), {"down", "up"})
        self.assertLess(found["down"][0], 60)
        self.assertGreater(found["up"][0], 380)
        self.assertAlmostEqual(found["down"][1], found["up"][1], delta=2)

    def test_finds_the_bar_wherever_it_sits_in_the_view(self):
        for x, y in ((1450, 880), (60, 120), (740, 1000)):
            found = buttons(view_with_bar(x, y))
            self.assertAlmostEqual(found["down"][0], x + 37, delta=4)
            self.assertAlmostEqual(found["up"][0], x + 399, delta=4)
            self.assertAlmostEqual(found["up"][1], y + 33, delta=4)

    def test_finds_the_bar_at_any_windows_display_scale(self):
        for scale in (1.25, 1.5, 2., 2.5, 3.):
            found = buttons(view_with_bar(100, 700, scale))
            self.assertEqual(set(found), {"down", "up"}, scale)
            self.assertAlmostEqual(found["down"][0], 100 + 37 * scale, delta=4 * scale)
            self.assertAlmostEqual(found["up"][0], 100 + 399 * scale, delta=4 * scale)

    def test_finds_the_bar_in_a_small_window(self):
        # The thin strokes of the signs lose their full white there.
        from PySide6.QtCore import Qt
        for width, height in ((1280, 720), (1366, 768)):
            for x, y in ((1400, 500), (1407, 505), (1413, 561), (1450, 560)):
                view = view_with_bar(x, y).scaled(width, height, Qt.AspectRatioMode.IgnoreAspectRatio,
                                                  Qt.TransformationMode.SmoothTransformation)
                with self.subTest(size=(width, height), at=(x, y)):
                    found = buttons(view, height)
                    self.assertEqual(set(found), {"down", "up"})
                    self.assertAlmostEqual(found["down"][0], (x + 37) * width / 1920, delta=4)
                    self.assertAlmostEqual(found["up"][0], (x + 399) * width / 1920, delta=4)

    def test_plus_joined_to_the_bar_over_a_bright_sky_is_found(self):
        # Cut from a rider's 1920 × 1080 capture: the see-through bar takes the buttons'
        # purple over the sky, joins the + into one wide shape, and the sky touches its edge.
        found = buttons(QImage(str(FIXTURE / "intensity-bright-sky.png")))
        self.assertAlmostEqual(found["down"][0], 43, delta=4)
        self.assertAlmostEqual(found["up"][0], 403, delta=4)
        self.assertAlmostEqual(found["up"][1], 149, delta=4)

    def test_no_bar_no_buttons(self):
        self.assertEqual(buttons(QImage(str(SCENE))), {})
        blank = QImage(1920, 1080, QImage.Format.Format_ARGB32)
        blank.fill(0xFF443862)  # A purple screen is not a pair of buttons.
        self.assertEqual(buttons(blank), {})

    def test_mirrored_bar_is_rejected(self):
        # “+” on the left and “−” on the right is not MyWhoosh's control.
        from PySide6.QtCore import Qt
        self.assertEqual(buttons(QImage(str(BAR)).flipped(Qt.Orientation.Horizontal)), {})

    def test_intensity_actions_are_assignable(self):
        self.assertIn("intensity_down", ACTIONS)
        self.assertIn("intensity_up", ACTIONS)


class IntensityClickTests(WindowTests):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.native.client_rect = lambda handle: (0, 0, 1920, 1080)
        self.located = []

        def locate(direction, client):
            self.located.append((direction, client))
            return {"name": "Intensity " + direction}, (80, 60)
        self.service.intensity = locate

    async def test_intensity_reads_the_screen_and_clicks_inside_mywhoosh(self):
        await self.service.run("intensity_up", self.config)
        self.assertEqual(self.native.active, 10)
        self.assertEqual(self.located, [("up", (0, 0, 1920, 1080))])
        self.mouse.assert_called_once()
        self.assertEqual(self.mouse.call_args.args[0]["name"], "Intensity up")

    async def test_step_repeats_the_click_inside_mywhoosh(self):
        self.config["navigation"]["intensity_clicks"] = 5
        await self.service.run("intensity_down", self.config)
        self.assertEqual(self.mouse.call_count, 5)
        self.assertEqual(self.located, [("down", (0, 0, 1920, 1080))])  # The bar is read once.

    async def test_mywhoosh_is_found_without_choosing_its_window(self):
        # Nothing saved in Applications and media: the game is found by its program name.
        self.native.windows[0] = Window(10, r"C:\Games\MyWhoosh\MyWhoosh.exe", "MyWhoosh")
        del self.config["windows"]["mywhoosh"]
        await self.service.run("intensity_up", self.config)
        self.assertEqual(self.native.active, 10)
        self.mouse.assert_called_once()

    async def test_mywhoosh_not_open_says_so_and_sends_no_click(self):
        del self.config["windows"]["mywhoosh"]
        with self.assertRaisesRegex(RuntimeError, "MyWhoosh is not open"):
            await self.service.run("intensity_up", self.config)
        self.mouse.assert_not_called()

    async def test_two_mywhoosh_windows_ask_once_then_remember_the_choice(self):
        self.native.windows[0] = Window(10, r"C:\Games\MyWhoosh\MyWhoosh.exe", "MyWhoosh")
        self.native.windows.append(Window(11, r"C:\Games\MyWhoosh\MyWhoosh.exe", "MyWhoosh"))
        del self.config["windows"]["mywhoosh"]
        with self.assertRaisesRegex(RuntimeError, "Several destinations match"):
            await self.service.run("intensity_up", self.config)
        self.mouse.assert_not_called()
        self.service.choose_pending(1, self.config)
        await self.service.run("intensity_up", self.config)
        self.assertEqual(self.native.active, 11)

    async def test_cancelled_step_stops_clicking(self):
        self.config["navigation"]["intensity_clicks"] = 10
        stop = threading.Event()
        self.mouse.side_effect = lambda *args, **kwargs: stop.set()
        await self.service.run("intensity_up", self.config, stop)
        self.assertEqual(self.mouse.call_count, 1)

    async def test_missing_bar_sends_no_click(self):
        def missing(direction, client):
            raise RuntimeError("No intensity control on screen")
        self.service.intensity = missing
        with self.assertRaisesRegex(RuntimeError, "No intensity control"):
            await self.service.run("intensity_down", self.config)
        self.mouse.assert_not_called()

    async def test_covered_button_sends_no_click(self):
        self.native.visible = False
        with self.assertRaises(RuntimeError):
            await self.service.run("intensity_down", self.config)
        self.mouse.assert_not_called()

    async def test_quick_presses_add_up_and_another_action_cancels_them_all(self):
        self.config["navigation"]["intensity_clicks"] = 3
        with patch("swift_click.system.window_actions.INTENSITY_CLICK_GAP", .02):
            self.assertEqual(await asyncio.gather(*(self.service.run("intensity_up", self.config) for _ in range(4))),
                             [True] * 4)
            self.assertEqual(self.mouse.call_count, 12)
            self.assertIsNone(self.service.current)
            self.mouse.reset_mock()
            self.config["navigation"]["intensity_clicks"] = 10
            presses = [asyncio.create_task(self.service.run("intensity_up", self.config)) for _ in range(2)]
            await asyncio.sleep(.05)
            self.assertTrue(await self.service.run("switch_windows", self.config))
            self.assertEqual(await asyncio.gather(*presses), [False, False])
            self.assertLess(self.mouse.call_count, 10)


# Only the intensity cases run from this module; the inherited suite runs from its own file.
for name in [n for n in dir(WindowTests) if n.startswith("test_")]:
    setattr(IntensityClickTests, name, None)
del WindowTests


if __name__ == "__main__":
    unittest.main()
