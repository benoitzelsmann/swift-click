"""MyWhoosh junctions: read the on-screen arrows at press time, then click inside MyWhoosh."""
import copy
import unittest
from unittest import mock
from pathlib import Path

from PySide6.QtGui import QImage

from swift_click.mywhoosh import junction_vision
from swift_click.core.settings import ACTIONS, DEFAULT, validate
from tests.test_window_actions import WindowTests

# Band cut from a real MyWhoosh junction (1917 × 1077 view): a left turn and straight on.
FIXTURE = Path(__file__).with_name("fixtures") / "junction-two.png"
VIEW_HEIGHT = 1077


def arrows(image):
    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    raw = bytes(image.constBits())[: image.bytesPerLine() * image.height()]
    return junction_vision.find_arrows(raw, image.width(), image.height(), image.bytesPerLine(), VIEW_HEIGHT)


class JunctionVisionTests(unittest.TestCase):
    def setUp(self):
        self.image = QImage(str(FIXTURE))
        self.assertFalse(self.image.isNull())

    def test_reads_two_buttons_and_their_directions(self):
        found = arrows(self.image)
        self.assertEqual([direction for _, _, direction in found], ["left", "straight"])
        # Centred tiles: the left turn sits left of the straight-on button.
        self.assertLess(found[0][0], found[1][0])

    def test_mirrored_junction_reads_as_straight_then_right(self):
        found = arrows(self.image.flipped(Qt_horizontal()))
        self.assertEqual([direction for _, _, direction in found], ["straight", "right"])

    def test_larger_arrows_from_windows_display_scaling_are_read(self):
        from PySide6.QtCore import Qt
        width, height = self.image.width(), self.image.height()
        for scale in (1.5, 2., 2.5):
            # Same junction drawn larger, centred on the arrows, cut back to the band.
            big = self.image.scaled(round(width * scale), round(height * scale),
                                    Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
            band = big.copy(round(520 * scale) - width // 2, round(139 * scale) - height // 2, width, height)
            self.assertEqual([direction for _, _, direction in arrows(band)], ["left", "straight"], scale)

    def test_tiles_raised_by_the_elevation_profile_are_read(self):
        # Band cut from a rider's 1920 × 1080 capture: elevation profile open, right turn chosen.
        raised = QImage(str(FIXTURE.with_name("junction-raised.png")))
        image = raised.convertToFormat(QImage.Format.Format_ARGB32)
        raw = bytes(image.constBits())[: image.bytesPerLine() * image.height()]
        found = junction_vision.find_arrows(raw, image.width(), image.height(), image.bytesPerLine(), 1080)
        self.assertEqual([direction for _, _, direction in found], ["left", "right"])

    def test_band_covers_raised_and_usual_tiles(self):
        _, top, _, height = junction_vision.band_rect(0, 0, 1920, 1080)
        # Arrow tops with the elevation profile open (669) and arrow bottoms on an open road (830).
        self.assertLessEqual(top, 669 - 40)
        self.assertGreaterEqual(top + height, 830 + 40)

    def test_reads_which_tile_is_chosen(self):
        image = self.image.convertToFormat(QImage.Format.Format_ARGB32)
        raw = bytes(image.constBits())[: image.bytesPerLine() * image.height()]
        tiles = junction_vision.find_tiles(raw, image.width(), image.height(), image.bytesPerLine(), VIEW_HEIGHT)
        self.assertEqual([(d, chosen) for _, _, d, chosen in tiles], [("left", True), ("straight", False)])
        raised = QImage(str(FIXTURE.with_name("junction-raised.png"))).convertToFormat(QImage.Format.Format_ARGB32)
        raw = bytes(raised.constBits())[: raised.bytesPerLine() * raised.height()]
        tiles = junction_vision.find_tiles(raw, raised.width(), raised.height(), raised.bytesPerLine(), 1080)
        self.assertEqual([(d, chosen) for _, _, d, chosen in tiles], [("left", False), ("right", True)])

    def test_next_goes_round_from_the_chosen_tile(self):
        tiles = [(1, 0, "left", False), (2, 0, "straight", True), (3, 0, "right", False)]
        self.assertEqual(junction_vision.pick("next", tiles)[2], "right")
        tiles = [(1, 0, "left", False), (3, 0, "right", True)]
        self.assertEqual(junction_vision.pick("next", tiles)[2], "left")
        # Nothing seen as chosen: start from the left.
        self.assertEqual(junction_vision.pick("next", [(1, 0, "left", False), (3, 0, "right", False)])[2], "left")
        with self.assertRaisesRegex(RuntimeError, "No junction buttons"):
            junction_vision.pick("next", [(1, 0, "left", True)])

    def test_empty_road_has_no_buttons(self):
        blank = QImage(self.image.size(), QImage.Format.Format_ARGB32)
        blank.fill(0xFF5A6470)
        self.assertEqual(arrows(blank), [])


def Qt_horizontal():
    from PySide6.QtCore import Qt
    return Qt.Orientation.Horizontal


class JunctionSettingsTests(unittest.TestCase):
    def test_junction_actions_are_assignable(self):
        for side in ("left", "straight", "right", "next"):
            self.assertIn("junction_" + side, ACTIONS)

    def test_settings_from_the_capture_preview_still_load(self):
        cfg = copy.deepcopy(DEFAULT)
        cfg["navigation"]["junctions"] = {"left": "c0ffee00-0000-4000-8000-000000000000"}
        self.assertEqual(validate(cfg)["navigation"]["junctions"], {})


class JunctionClickTests(WindowTests):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.native.client_rect = lambda handle: (0, 0, 1920, 1080)
        # What MyWhoosh shows at each look: the last one stays.
        self.screens = [[(800, 690, "left", False), (1080, 690, "right", True)]]
        self.reads = []

        def read(client):
            self.reads.append(client)
            return self.screens[0] if len(self.screens) == 1 else self.screens.pop(0)
        self.service.junction = read
        patcher = mock.patch.object(junction_vision, "screen_point",
                                    lambda name, x, y: ({"name": name, "x": x, "y": y}, (x, y)))
        patcher.start()
        self.addCleanup(patcher.stop)
        settle = mock.patch("swift_click.system.window_actions.JUNCTION_SETTLE", .1)
        settle.start()
        self.addCleanup(settle.stop)

    def clicked(self):
        return [(call.args[0]["name"], call.args[0]["x"]) for call in self.mouse.call_args_list]

    async def test_junction_reads_the_screen_and_clicks_inside_mywhoosh(self):
        self.screens = [self.screens[0], [(800, 690, "left", True), (1080, 690, "right", False)]]
        await self.service.run("junction_left", self.config)
        self.assertEqual(self.native.active, 10)
        self.assertEqual(self.reads[0], (0, 0, 1920, 1080))
        self.assertEqual(self.clicked(), [("Junction left", 800)])

    async def test_tile_already_chosen_needs_no_click(self):
        await self.service.run("junction_right", self.config)
        self.mouse.assert_not_called()

    async def test_click_mywhoosh_missed_is_sent_once_more(self):
        unchanged, chosen = self.screens[0], [(800, 690, "left", True), (1080, 690, "right", False)]
        # MyWhoosh ignores the first click and takes the second.
        self.service.junction = lambda client: chosen if self.mouse.call_count >= 2 else unchanged
        await self.service.run("junction_left", self.config)
        self.assertEqual(self.clicked(), [("Junction left", 800), ("Junction left", 800)])

    async def test_choice_never_taken_says_so_after_two_clicks(self):
        with self.assertRaisesRegex(RuntimeError, "did not take the junction choice"):
            await self.service.run("junction_left", self.config)
        self.assertEqual(len(self.clicked()), 2)

    async def test_junction_passed_meanwhile_is_fine(self):
        self.screens = [self.screens[0], []]
        await self.service.run("junction_left", self.config)
        self.assertEqual(len(self.clicked()), 1)

    async def test_next_direction_goes_round_from_the_chosen_tile(self):
        three = [(700, 690, "left", False), (960, 690, "straight", False), (1220, 690, "right", True)]
        self.screens = [three, [(700, 690, "left", True), (960, 690, "straight", False), (1220, 690, "right", False)]]
        await self.service.run("junction_next", self.config)
        self.assertEqual(self.clicked(), [("Junction left", 700)])

    async def test_missing_option_sends_no_click(self):
        with self.assertRaisesRegex(RuntimeError, "No straight option"):
            await self.service.run("junction_straight", self.config)
        self.mouse.assert_not_called()

    async def test_covered_button_sends_no_click(self):
        self.native.visible = False
        with self.assertRaises(RuntimeError):
            await self.service.run("junction_left", self.config)
        self.mouse.assert_not_called()


# Only the junction cases run from this module; the inherited suite runs from its own file.
for name in [n for n in dir(WindowTests) if n.startswith("test_")]:
    setattr(JunctionClickTests, name, None)
del WindowTests


if __name__ == "__main__":
    unittest.main()
