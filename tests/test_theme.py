"""Contrast checks for the semantic palette used by both appearances."""
import unittest

from swift_click.ui.theme import PALETTES, stylesheet


def luminance(value):
    channels = [int(value[i:i+2], 16) / 255 for i in (1, 3, 5)]
    linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in channels]
    return sum(v * w for v, w in zip(linear, (.2126, .7152, .0722)))


class ThemeTests(unittest.TestCase):
    def test_readable_text_in_both_appearances(self):
        for mode, colors in PALETTES.items():
            pairs = [(fg, bg) for fg in ('text', 'muted') for bg in ('canvas', 'surface', 'subtle', 'selection')]
            pairs += [('on_accent', 'accent'), ('on_accent', 'accent_hover'), ('success', 'surface'), ('danger', 'surface')]
            for fg, bg in pairs:
                with self.subTest(mode=mode, foreground=fg, background=bg):
                    a, b = sorted((luminance(colors[fg]), luminance(colors[bg])))
                    self.assertGreaterEqual((b + .05) / (a + .05), 4.5)

    def test_stylesheet_has_no_unresolved_colors(self):
        for mode in PALETTES:
            self.assertNotIn('@', stylesheet(mode))
