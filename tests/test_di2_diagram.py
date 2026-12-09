import os
import re
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from swift_click.core.settings import DI2_BUTTON_KEYS, DI2_SIDES, DI2_SWITCHES  # noqa: E402
from swift_click.ui.di2_diagram import PALETTES, MASTER, Di2Image, renderer, svg_text, themed_svg, zone_center, zone_id  # noqa: E402


class Di2DiagramTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def test_every_switch_has_an_element(self):
        text = svg_text()
        for side in DI2_SIDES:
            for switch in DI2_SWITCHES:
                self.assertEqual(len(re.findall(r'\bid="%s"' % zone_id(side, switch), text)), 1, (side, switch))
        svg = renderer("light", (), True, "#2563eb")
        self.assertTrue(svg.isValid())
        for side in DI2_SIDES:
            for switch in DI2_SWITCHES:
                self.assertTrue(svg.elementExists(zone_id(side, switch)))
                self.assertFalse(svg.boundsOnElement(zone_id(side, switch)).isEmpty())

    def test_levers_are_mirrored(self):
        svg = renderer("light", (), True, "#2563eb")
        for switch in DI2_SWITCHES:
            left, right = zone_center(svg, "left", switch), zone_center(svg, "right", switch)
            self.assertAlmostEqual(left.x() + right.x(), 520, delta=1)
            self.assertAlmostEqual(left.y(), right.y(), delta=1)
            self.assertLess(left.x(), 260)
            self.assertGreater(right.x(), 260)

    def test_theming_and_highlight(self):
        for palette in PALETTES.values():
            text = themed_svg(palette, ("right-outer",), "#123456", satellites=False)
            self.assertIn('id="right-outer"', text)
            self.assertRegex(text, r'id="right-outer"[^>]*fill="#123456"')
            self.assertNotIn("satgroup", text)
        self.assertIn("satgroup", themed_svg(MASTER, satellites=True))

    def test_widget_markers_follow_satellites(self):
        image = Di2Image()
        self.assertEqual(len(image.markers()), 6)
        image.set_view("buttons", True)
        self.assertEqual(len(image.markers()), 8)
        image.set_view("dfly", True)
        self.assertEqual(image.markers(), ())
        image.set_pressed({"di2_right_outer", "y"})
        self.assertEqual(image.pressed, {"di2_right_outer"})
        image.resize(340, 276)
        self.assertFalse(image.grab().isNull())
        self.assertEqual(len(DI2_BUTTON_KEYS), 8)


if __name__ == "__main__":
    unittest.main()
