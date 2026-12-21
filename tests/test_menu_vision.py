"""Menu pages read from the picture alone, on drawn pages: no MyWhoosh capture needed."""
import time
import unittest

from swift_click.mywhoosh import menu_vision
from swift_click.mywhoosh.menu_vision import Element, Page


class Canvas:
    """A BGRA picture to draw a page on, 1920 × 1080 unless told otherwise."""

    def __init__(self, width=1920, height=1080, colour=(236, 238, 242), shade=0):
        self.width, self.height = width, height
        self.pixels = bytearray(width * height * 4)
        for y in range(height):
            # A soft top-to-bottom shade, as on MyWhoosh's light pages.
            r, g, b = (max(0, c - shade * y // height) for c in colour)
            self.pixels[y * width * 4:(y + 1) * width * 4] = bytes((b, g, r, 255)) * width

    def box(self, left, top, width, height, colour):
        r, g, b = colour
        row = bytes((b, g, r, 255)) * width
        for y in range(top, top + height):
            start = (y * self.width + left) * 4
            self.pixels[start:start + width * 4] = row
        return self

    def text(self, left, top, width, height, colour=(20, 24, 30)):
        """A line of 'letters': thin bars with gaps, as text looks on the coarse grid."""
        for x in range(left, left + width, 14):
            self.box(x, top, 6, height, colour)
        return self

    def cross(self, cx, cy, size, colour=(30, 30, 30)):
        r, g, b = colour
        for d in range(-size // 2, size // 2 + 1):
            for t in (-1, 0, 1):
                for x, y in ((cx + d + t, cy + d), (cx + d + t, cy - d)):
                    i = (y * self.width + x) * 4
                    self.pixels[i:i + 4] = bytes((b, g, r, 255))
        return self

    def page(self, origin=(0, 0)):
        return Page(self.pixels, self.width, self.height, self.width * 4, origin)


WHITE, YELLOW, GREY, DARK = (255, 255, 255), (250, 200, 40), (200, 204, 210), (40, 44, 52)


def route_page():
    """A list of three route cards with a title, a yellow Start button and a back arrow."""
    canvas = Canvas(shade=12)
    canvas.text(120, 60, 400, 40)
    canvas.box(20, 20, 70, 70, GREY).cross(55, 55, 0)  # back arrow button (no cross)
    for i in range(3):
        canvas.box(200, 200 + i * 220, 900, 180, WHITE).text(240, 240 + i * 220, 300, 24)
    canvas.box(1500, 900, 340, 90, YELLOW).text(1560, 930, 200, 30)
    return canvas


class MenuVisionTests(unittest.TestCase):
    def test_cards_buttons_and_back_arrow_are_found(self):
        page = route_page().page()
        self.assertTrue(page.is_menu)
        boxes = [e[:4] for e in page.elements]
        self.assertEqual(len(boxes), 5, boxes)
        for expected in [(200, 200, 900, 180), (200, 420, 900, 180), (200, 640, 900, 180),
                         (1500, 900, 340, 90), (20, 20, 70, 70)]:
            self.assertTrue(any(all(abs(a - b) <= 8 for a, b in zip(box, expected)) for box in boxes), expected)

    def test_text_on_the_page_is_not_a_button(self):
        page = Canvas().text(200, 300, 800, 50).page()
        self.assertTrue(page.is_menu)
        self.assertEqual(page.elements, [])

    def test_big_letters_of_a_title_are_no_buttons_but_icons_in_a_row_are(self):
        canvas = Canvas()
        for k, width in enumerate((40, 36, 40, 40, 44)):  # "1h 200W" in heavy figures
            canvas.box(700 + k * 52, 130, width, 44, DARK)
        for k in range(4):  # round icon buttons, further apart
            canvas.box(1300 + k * 120, 130, 80, 80, WHITE)
        boxes = [e[:4] for e in canvas.page().elements]
        self.assertFalse([b for b in boxes if b[0] < 1000], boxes)
        self.assertEqual(len([b for b in boxes if b[0] >= 1300]), 4, boxes)

    def test_a_ride_is_no_menu_page(self):
        canvas = Canvas(colour=(90, 140, 200))
        # A 3D scene: no surface covers a fifth of the window.
        for y in range(0, 1080, 30):
            for x in range(0, 1920, 40):
                canvas.box(x, y, 40, 30, ((x * 7 + y * 3) % 200 + 30, (x * 3 + y * 11) % 200 + 30, (x + y * 5) % 200 + 30))
        page = canvas.page()
        self.assertFalse(page.is_menu)
        self.assertEqual(page.elements, [])

    def test_a_panel_gives_its_buttons_and_a_button_keeps_its_icon(self):
        canvas = Canvas()
        canvas.box(400, 200, 1100, 600, WHITE)  # panel
        canvas.box(460, 640, 300, 90, GREY).text(500, 670, 200, 26)
        canvas.box(1140, 640, 300, 90, YELLOW)
        canvas.box(1180, 655, 60, 60, DARK)  # icon in the yellow button
        boxes = sorted(e[:4] for e in canvas.page().elements)
        self.assertEqual(len(boxes), 2, boxes)
        for box, expected in zip(boxes, [(460, 640, 300, 90), (1140, 640, 300, 90)]):
            self.assertTrue(all(abs(a - b) <= 4 for a, b in zip(box, expected)), box)

    def test_main_button_is_where_the_frame_starts(self):
        page = route_page().page()
        start = menu_vision.start_element(page)
        self.assertEqual(start[:2], (1500, 900))
        self.assertTrue(menu_vision.is_main_button(page, start))

    def test_without_a_main_button_the_frame_starts_on_the_big_central_card(self):
        canvas = Canvas()
        canvas.box(20, 20, 70, 70, GREY)
        canvas.box(560, 300, 800, 400, WHITE)
        canvas.box(1700, 950, 180, 80, GREY)
        self.assertEqual(menu_vision.start_element(canvas.page())[:2], (560, 300))

    def test_reading_follows_the_window_on_screen(self):
        page = route_page().page(origin=(2000, 100))
        self.assertTrue(any(e[:2] == (3500, 1000) for e in page.elements))

    def test_a_full_page_reads_quickly(self):
        canvas = route_page()
        started = time.perf_counter()
        canvas.page()
        self.assertLess(time.perf_counter() - started, 1.5)


class MovingTests(unittest.TestCase):
    grid = [Element(100 + col * 300, 100 + row * 200, 250, 150) for row in range(3) for col in range(3)]

    def at(self, col, row):
        return self.grid[row * 3 + col]

    def test_arrows_move_along_rows_and_columns(self):
        middle = self.at(1, 1)
        self.assertEqual(menu_vision.next_element(self.grid, middle, dx=1), self.at(2, 1))
        self.assertEqual(menu_vision.next_element(self.grid, middle, dx=-1), self.at(0, 1))
        self.assertEqual(menu_vision.next_element(self.grid, middle, dy=1), self.at(1, 2))
        self.assertEqual(menu_vision.next_element(self.grid, middle, dy=-1), self.at(1, 0))

    def test_edge_leads_nowhere(self):
        self.assertIsNone(menu_vision.next_element(self.grid, self.at(2, 0), dx=1))
        self.assertIsNone(menu_vision.next_element(self.grid, self.at(0, 2), dy=1))

    def test_down_from_a_wide_row_goes_to_what_is_below_not_beside(self):
        tabs = [Element(100, 100, 400, 60), Element(600, 100, 400, 60)]
        cards = [Element(120, 300, 300, 300), Element(1400, 200, 300, 60)]
        self.assertEqual(menu_vision.next_element(tabs + cards, tabs[0], dy=1), cards[0])

    def test_closest_finds_the_element_that_moved_a_little(self):
        moved = [Element(e.left + 6, e.top - 4, e.width, e.height) for e in self.grid]
        self.assertEqual(menu_vision.closest(moved, self.at(1, 2)[:4]), moved[7])


class BackTests(unittest.TestCase):
    def test_cross_of_a_dialog_leads_back(self):
        canvas = Canvas()
        canvas.box(500, 200, 900, 600, WHITE)
        canvas.box(1320, 220, 60, 60, GREY).cross(1350, 250, 28)
        canvas.box(560, 680, 300, 90, YELLOW)
        canvas.box(1000, 680, 300, 90, GREY)
        page = canvas.page()
        self.assertEqual(menu_vision.back_element(page)[:2], (1320, 220))

    def test_square_without_a_cross_is_not_a_close_button(self):
        canvas = Canvas()
        canvas.box(1700, 40, 60, 60, GREY)
        canvas.box(560, 400, 300, 90, YELLOW)
        self.assertIsNone(menu_vision.back_element(canvas.page()))

    def test_corner_arrow_leads_back(self):
        self.assertEqual(menu_vision.back_element(route_page().page())[:2], (20, 20))


class CompareTests(unittest.TestCase):
    def test_same_picture_is_unchanged_and_a_new_page_is_not(self):
        first, again = route_page().page(), route_page().page()
        self.assertEqual(menu_vision.changed_share(first, again), 0)
        other = Canvas(colour=(30, 34, 40)).page()
        self.assertGreater(menu_vision.changed_share(first, other), .5)

    def test_change_inside_a_rectangle_only(self):
        first = route_page()
        second = route_page().box(200, 200, 900, 180, YELLOW)
        a, b = first.page(), second.page()
        self.assertGreater(menu_vision.changed_share(a, b, (200, 200, 900, 180)), .9)
        self.assertEqual(menu_vision.changed_share(a, b, (200, 640, 900, 180)), 0)


if __name__ == "__main__":
    unittest.main()
