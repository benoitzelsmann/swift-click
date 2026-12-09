import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from swift_click.core.settings import DI2_BUTTON_KEYS, DI2_SIDES, DI2_SWITCHES  # noqa: E402
from swift_click.ui.di2_diagram import BADGES, HEIGHT, IMAGES, WIDTH, ZONES, Di2Image, picture, zone_center  # noqa: E402


class Di2DiagramTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def test_both_pictures_load_with_the_same_proportions(self):
        for mode in IMAGES:
            image = picture(mode)
            self.assertFalse(image.isNull(), mode)
            self.assertAlmostEqual(image.width() / image.height(), WIDTH / HEIGHT, delta=.01)

    def test_every_switch_has_a_zone_and_a_badge_inside_the_picture(self):
        for side in DI2_SIDES:
            for switch in DI2_SWITCHES:
                left, top, right, bottom = ZONES[side, switch]
                self.assertTrue(0 <= left < right <= WIDTH and 0 <= top < bottom <= HEIGHT, (side, switch))
                x, y = BADGES[side, switch]
                self.assertTrue(0 <= x <= WIDTH and 0 <= y <= HEIGHT, (side, switch))

    def test_levers_are_about_mirrored(self):
        for switch in DI2_SWITCHES:
            left, right = zone_center("left", switch), zone_center("right", switch)
            self.assertAlmostEqual(left.x() + right.x(), WIDTH, delta=12)
            self.assertAlmostEqual(left.y(), right.y(), delta=4)
            self.assertLess(left.x(), WIDTH / 2)
            self.assertAlmostEqual(BADGES["left", switch][0] + BADGES["right", switch][0], WIDTH, delta=1)

    def test_widget_markers_follow_satellites(self):
        image = Di2Image()
        self.assertEqual(len(image.markers()), 6)
        image.set_view("buttons", True)
        self.assertEqual(len(image.markers()), 8)
        image.set_view("dfly", True)
        self.assertEqual(image.markers(), ())
        image.set_pressed({"di2_right_outer", "y"})
        self.assertEqual(image.pressed, {"di2_right_outer"})
        image.set_view("buttons", True)
        image.resize(340, 276)
        self.assertFalse(image.grab().isNull())
        self.assertEqual(len(DI2_BUTTON_KEYS), 8)


if __name__ == "__main__":
    unittest.main()
