"""Menu pages read on real MyWhoosh captures (1917 × 1078; the rides at half size).

Names and riders were painted over before the pictures were saved."""
import unittest
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter

from swift_click.mywhoosh import menu_vision
from swift_click.mywhoosh.menu_navigation import MenuNavigator

FIXTURES = Path(__file__).with_name("fixtures") / "menus"
PAGES = {}


def page(name):
    if name not in PAGES:
        image = QImage(str(FIXTURES / f"{name}.png")).convertToFormat(QImage.Format.Format_ARGB32)
        raw = bytes(image.constBits())[: image.bytesPerLine() * image.height()]
        PAGES[name] = menu_vision.Page(raw, image.width(), image.height(), image.bytesPerLine())
    return PAGES[name]


def near(element, box, slack=15):
    return element is not None and all(abs(a - b) <= slack for a, b in zip(element[:4], box))


def find(name, box, slack=15):
    return next((e for e in page(name).elements if near(e, box, slack)), None)


class CaptureTests(unittest.TestCase):
    def assertFound(self, name, *boxes):
        for box in boxes:
            self.assertIsNotNone(find(name, box), f"{name}: {box} in {[tuple(e[:4]) for e in page(name).elements]}")

    def test_the_chosen_world_drawn_bigger_does_not_swallow_the_next(self):
        # Hudayriyat grown till it touches Switzerland: two cards, cut at their common side.
        self.assertFound("worlds-touching", (906, 183, 411, 651), (1317, 183, 402, 651))

    def test_nothing_is_framed_on_the_rider_of_the_home_page(self):
        rider = (1380, 250, 480, 800)
        self.assertEqual([tuple(e[:4]) for e in page("home").elements if menu_vision.within(e[:4], rider)], [])

    def test_menu_pages_are_menus_and_rides_are_not(self):
        for name in ("home", "workout", "worlds", "routes", "paused"):
            self.assertTrue(page(name).is_menu, name)
        for name in ("ride", "ride-bar", "ride-bar-full", "workout-ride", "workout-bar", "workout-bar-paused"):
            self.assertFalse(page(name).is_menu, name)
            self.assertTrue(page(name).ride, name)
            self.assertEqual(page(name).elements, [])

    def test_a_daytime_ride_is_no_menu_at_any_display_scale(self):
        # A clear sky over the ride, and MyWhoosh's buttons as Windows scaling enlarges them.
        ride = QImage(str(FIXTURES / "ride.png")).scaled(1920, 1080)
        for scale in (1, 1.25, 1.5):
            image = ride.convertToFormat(QImage.Format.Format_ARGB32)
            painter = QPainter(image)
            painter.fillRect(0, 150, 1480, 440, QColor(120, 170, 220))
            buttons = ride.copy(0, 970, 380, 110).scaled(int(380 * scale), int(110 * scale))
            painter.drawImage(0, 1080 - buttons.height(), buttons)
            painter.end()
            read = menu_vision.Page(bytes(image.constBits()), 1920, 1080, image.bytesPerLine())
            self.assertFalse(read.is_menu, scale)
            self.assertTrue(read.ride, scale)

    def test_the_back_arrow_is_found_at_every_window_size(self):
        for size in ((1366, 768), (1600, 900), (3840, 2160)):
            image = QImage(str(FIXTURES / "routes.png")).scaled(
                *size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
            image = image.convertToFormat(QImage.Format.Format_ARGB32)
            back = menu_vision.back_element(menu_vision.Page(bytes(image.constBits()), *size, image.bytesPerLine()))
            self.assertIsNotNone(back, size)
            self.assertLess(abs(back.width / size[0] - 141 / 1917), .006, size)

    def test_home_cards_are_whole_and_the_rider_is_left_out(self):
        self.assertFound("home", (75, 285, 610, 310), (705, 285, 297, 312), (1023, 285, 294, 312),
                         (75, 615, 297, 312), (390, 615, 297, 312), (705, 615, 297, 147), (705, 780, 297, 147),
                         (1020, 615, 297, 312), (66, 957, 258, 69), (1785, 36, 72, 72))
        # Nothing inside a card: its picture and icons are part of it.
        cards = [e for e in page("home").elements if e.width > 250 and e.height > 250]
        for card in cards:
            inside = [e for e in page("home").elements if e is not card and menu_vision.within(e[:4], card[:4], 0)]
            self.assertEqual(inside, [], card)
        self.assertFalse(any(e.left > 1450 and e.top > 300 and e.width > 100 for e in page("home").elements))

    def test_workout_cards(self):
        self.assertFound("workout", (108, 198, 414, 381), (540, 198, 414, 774), (969, 198, 414, 381),
                         (1398, 198, 414, 774), (108, 594, 414, 378), (969, 594, 414, 378))
        self.assertEqual(len(page("workout").elements), 9)

    def test_world_cards_side_by_side_and_outline_buttons(self):
        self.assertFound("worlds", (93, 186, 414, 645), (510, 201, 393, 609), (909, 186, 411, 645),
                         (1326, 201, 390, 606), (582, 858, 360, 78), (978, 858, 360, 81))
        # The card the window cuts is found too: it is where the list goes on.
        self.assertTrue(any(e.right >= 1910 and e.left > 1700 for e in page("worlds").elements))

    def test_route_cards_on_the_side_panel(self):
        self.assertFound("routes", (51, 219, 648, 282), (78, 516, 594, 255), (78, 798, 594, 255),
                         (81, 144, 591, 66), (1041, 990, 318, 75), (1530, 990, 363, 72))

    def test_paused_buttons(self):
        self.assertFound("paused", (921, 849, 423, 81), (1395, 852, 426, 78), (1497, 489, 330, 78),
                         (1404, 141, 78, 81), (1791, 141, 81, 81))
        # The blurred ride above and below the panel is no button.
        self.assertFalse(any(e.width > 1800 for e in page("paused").elements))

    def test_the_frame_starts_on_the_main_button_or_the_big_central_card(self):
        expected = {"routes": (1530, 990, 363, 72), "paused": (1395, 852, 426, 78),
                    "workout": (540, 198, 414, 774), "worlds": (909, 186, 411, 645), "home": (705, 285, 297, 312)}
        for name, box in expected.items():
            self.assertTrue(near(menu_vision.start_element(page(name)), box), name)

    def test_back_is_the_corner_arrow(self):
        for name in ("workout", "worlds", "routes"):
            self.assertTrue(near(menu_vision.back_element(page(name)), (0, 0, 141, 141)), name)
        for name in ("home", "paused"):
            self.assertIsNone(menu_vision.back_element(page(name)), name)


class CaptureMovingTests(unittest.TestCase):
    def walk(self, name, start, *moves):
        current = find(name, start)
        self.assertIsNotNone(current)
        steps = []
        for dx, dy in moves:
            current = menu_vision.next_element(page(name).elements, current, dx, dy)
            steps.append(None if current is None else tuple(current[:4]))
        return steps

    def test_along_the_worlds(self):
        steps = self.walk("worlds", (93, 186, 414, 645), (1, 0), (1, 0), (1, 0), (1, 0))
        for step, box in zip(steps, [(510, 201, 393, 609), (909, 186, 411, 645), (1326, 201, 390, 606)]):
            self.assertTrue(near(step, box), steps)
        self.assertGreater(steps[3][0], 1700)
        self.assertTrue(near(self.walk("worlds", (909, 186, 411, 645), (0, 1))[0], (978, 858, 360, 81)))

    def test_down_the_routes_and_over_to_ride(self):
        steps = self.walk("routes", (51, 219, 648, 282), (0, 1), (0, 1), (1, 0), (1, 0))
        self.assertTrue(near(steps[0], (78, 516, 594, 255)), steps)
        self.assertTrue(near(steps[1], (78, 798, 594, 255)), steps)
        self.assertTrue(near(steps[2], (1041, 990, 318, 75)), steps)
        self.assertTrue(near(steps[3], (1530, 990, 363, 72)), steps)

    def test_round_the_home_cards(self):
        steps = self.walk("home", (75, 285, 610, 310), (1, 0), (0, 1), (0, 1), (-1, 0))
        for step, box in zip(steps, [(705, 285, 297, 312), (705, 615, 297, 147), (705, 780, 297, 147),
                                     (390, 615, 297, 312)]):
            self.assertTrue(near(step, box), steps)

    def test_paused_end_and_resume(self):
        self.assertTrue(near(self.walk("paused", (1395, 852, 426, 78), (-1, 0))[0], (921, 849, 423, 81)))


class Scrolling:
    """A MyWhoosh page whose list scrolls under the wheel: a strip of cards twice as long as the
    view, drawn into the capture at the scroll offset. With cards, only those rectangles move,
    over a plain fill, as on a panel whose pattern stays put."""

    def __init__(self, name, area, axis, notch=120, cards=None, ease=None):
        self.base = QImage(str(FIXTURES / f"{name}.png")).convertToFormat(QImage.Format.Format_ARGB32)
        self.area, self.axis, self.notch = area, axis, notch
        x, y, w, h = area
        piece = self.base.copy(x, y, w, h)
        if cards:
            fill = self.base.pixelColor(x + 4, y + 4)
            piece.fill(fill)
            painter = QPainter(piece)
            for left, top, width, height in cards:
                painter.drawImage(left - x, top - y, self.base.copy(left, top, width, height))
            painter.end()
        self.strip = QImage(w * (2 if axis == 0 else 1), h * (2 if axis else 1), QImage.Format.Format_ARGB32)
        painter = QPainter(self.strip)
        painter.drawImage(0, 0, piece)
        painter.drawImage(w if axis == 0 else 0, h if axis else 0, piece)
        painter.end()
        self.fill = self.base.pixelColor(x + 4, y + 4) if cards else self.base.pixelColor(x + w // 2, y + h - 2)
        # With ease, the list glides: each look covers that share of the way left.
        self.offset, self.turns, self.ease, self.goal = 0, [], ease, 0
        self.limit = (self.strip.width() - w) if axis == 0 else (self.strip.height() - h)

    def look(self):
        if self.ease and self.goal != self.offset:
            left = self.goal - self.offset
            self.offset += round(left * self.ease) or (1 if left > 0 else -1)
        image = self.base.copy()
        x, y, w, h = self.area
        painter = QPainter(image)
        painter.setClipRect(x, y, w, h)
        painter.fillRect(x, y, w, h, self.fill)
        painter.drawImage(x - (self.offset if self.axis == 0 else 0), y - (self.offset if self.axis else 0), self.strip)
        painter.end()
        raw = bytes(image.constBits())[: image.bytesPerLine() * image.height()]
        return menu_vision.Page(raw, image.width(), image.height(), image.bytesPerLine())

    def scroll(self, x, y, notches):
        self.turns.append(notches)
        self.goal = max(0, min(self.limit, (self.goal if self.ease else self.offset) + notches * self.notch))
        if not self.ease:
            self.offset = self.goal

    def tap(self, x, y):
        raise AssertionError("no tap while moving")

    def wait(self, seconds):
        pass


class ScrollTests(unittest.TestCase):
    def setUp(self):
        self.frames = []
        self.navigator = MenuNavigator(self.frames.append)

    def press(self, screen, action):
        self.navigator.press("menu_" + action, screen.look, screen.tap, screen.wait, screen.scroll)

    def frame_on(self, screen, box):
        page = screen.look()
        self.navigator.show(find_in(page, box))

    def test_right_past_the_last_world_in_view_scrolls_the_row(self):
        screen = Scrolling("worlds", (0, 180, 1917, 660), 0)
        self.frame_on(screen, (1326, 201, 390, 606))  # Hudayriyat; Japan is cut by the window
        self.press(screen, "right")
        self.assertTrue(screen.turns and all(n > 0 for n in screen.turns), screen.turns)
        framed = self.frames[-1]
        # Japan, now whole in the window.
        self.assertLessEqual(framed[0] + framed[2], 1917 - 3, framed)
        self.assertGreater(framed[2], 150)
        self.assertGreater(screen.offset, 0)
        # And back to Hudayriyat.
        self.press(screen, "left")
        self.assertTrue(near(self.frames[-1], (1326 - screen.offset, 201, 390, 606), 20) or self.frames[-1][0] < framed[0])

    def test_a_gliding_row_with_small_notches_moves_a_whole_card(self):
        screen = Scrolling("worlds", (0, 180, 1917, 660), 0, notch=40, ease=.35)
        self.frame_on(screen, (1326, 201, 390, 606))
        self.press(screen, "right")
        framed = self.frames[-1]
        self.assertGreaterEqual(screen.offset, 390, screen.turns)
        self.assertLessEqual(framed[0] + framed[2], 1917 - 3, framed)
        # Japan (drawn cut in the capture the fake row repeats), not one world further on.
        self.assertLess(abs(framed[0] - (1716 - screen.offset)), 25, (framed, screen.offset))
        self.assertGreater(framed[2], 150, framed)
        # A notch at a time only once: then the notches needed go in one turn.
        self.assertEqual(screen.turns[0], 1)
        self.assertLessEqual(len(screen.turns), 3, screen.turns)
        # The next time, the notch size is known: one turn straight away, and the frame goes
        # at once where the next card will stop.
        screen.turns.clear()
        before = len(self.frames)
        self.press(screen, "right")
        self.assertGreaterEqual(screen.turns[0], 4, screen.turns)
        self.assertGreaterEqual(len(self.frames) - before, 2)
        self.assertLess(abs(self.frames[before][0] - self.frames[-1][0]), 40, self.frames[before:])

    def test_the_end_of_a_list_stays_put(self):
        screen = Scrolling("worlds", (0, 180, 1917, 660), 0)
        screen.offset = screen.limit
        page = screen.look()
        last = max((e for e in page.elements if 180 < e.top < 300), key=lambda e: e.left)
        self.navigator.show(last)
        self.press(screen, "right")
        self.assertEqual(self.frames[-1][:4], last[:4])
        self.assertEqual(len(screen.turns), 1)  # one notch shows nothing moves

    def test_the_chosen_route_card_stays_below_the_sort_menu(self):
        # The panel's lighter disc starts a pixel below the window's top here: still background.
        card = find("routes-live", (51, 219, 648, 282))
        self.assertGreater(card.top, 200)

    def test_down_the_route_cards_scrolls_the_list(self):
        screen = Scrolling("routes", (0, 213, 747, 865), 1,
                           cards=[(51, 219, 648, 282), (78, 516, 594, 255), (78, 798, 594, 255)])
        self.frame_on(screen, (78, 798, 594, 255))  # the last one, cut by the window
        self.press(screen, "down")
        self.assertTrue(screen.turns and all(n > 0 for n in screen.turns), screen.turns)
        framed = self.frames[-1]
        self.assertLessEqual(framed[1] + framed[3], 1078 - 3, framed)
        self.assertGreater(framed[3], 200)

    def test_without_a_wheel_the_frame_stays_in_view(self):
        screen = Scrolling("worlds", (0, 180, 1917, 660), 0)
        self.frame_on(screen, (1326, 201, 390, 606))
        self.navigator.press("menu_right", screen.look, screen.tap, screen.wait)
        self.assertGreater(self.frames[-1][0], 1700)


def find_in(page, box, slack=15):
    found = next((e for e in page.elements if near(e, box, slack)), None)
    assert found is not None, (box, [tuple(e[:4]) for e in page.elements])
    return found
