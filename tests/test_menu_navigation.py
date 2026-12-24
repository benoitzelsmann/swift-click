"""The frame, arrows, Select and Back on drawn menu pages."""
import unittest
from pathlib import Path

from PySide6.QtGui import QColor, QImage, QPainter

from swift_click.core import riding_app
from swift_click.mywhoosh import menu_navigation
from swift_click.mywhoosh.menu_navigation import MenuNavigator
from swift_click.mywhoosh.menu_vision import Page
from tests.test_menu_vision import GREY, WHITE, YELLOW, Canvas, route_page


def detail_page():
    """What a route card leads to: a big picture and a yellow Ride button, a cross to close."""
    canvas = Canvas(colour=(40, 44, 52))
    canvas.box(300, 150, 1300, 600, (120, 160, 90))
    canvas.box(1500, 60, 70, 70, GREY).cross(1535, 95, 30)
    canvas.box(1300, 880, 360, 90, YELLOW)
    return canvas.page()


class Screen:
    """MyWhoosh's window as the navigator sees it: a page now, and what each press does to it."""

    def __init__(self, page, on_tap=None):
        self.page, self.on_tap = page, on_tap or (lambda x, y: None)
        self.taps, self.frames, self.waited = [], [], 0.

    def look(self):
        return self.page

    def tap(self, x, y):
        self.taps.append((x, y))
        changed = self.on_tap(x, y)
        if changed is not None:
            self.page = changed

    def wait(self, seconds):
        self.waited += seconds


class Clock:
    def __init__(self):
        self.now = 100.

    def __call__(self):
        return self.now


class NavigatorTests(unittest.TestCase):
    def setUp(self):
        self.route = route_page().page()
        self.clock = Clock()
        self.frames = []
        self.navigator = MenuNavigator(self.frames.append, clock=self.clock)

    def press(self, screen, action):
        self.navigator.press("menu_" + action, screen.look, screen.tap, screen.wait)

    def framed(self):
        return self.frames[-1]

    def test_first_press_only_shows_the_frame_on_the_main_button(self):
        screen = Screen(self.route)
        self.press(screen, "up")
        self.assertEqual(self.framed()[:2], (1500, 900))
        self.assertEqual(screen.taps, [])

    def test_arrows_move_the_frame(self):
        screen = Screen(self.route)
        self.press(screen, "down")  # shows it on Start
        self.press(screen, "left")
        self.assertEqual(self.framed()[:2], (200, 640))
        self.press(screen, "up")
        self.assertEqual(self.framed()[:2], (200, 420))
        self.press(screen, "up")
        self.press(screen, "up")
        self.assertEqual(self.framed()[:2], (20, 20))
        self.press(screen, "up")  # the edge: stays
        self.assertEqual(self.framed()[:2], (20, 20))

    def test_select_presses_the_framed_element_and_frames_the_next_page(self):
        detail = detail_page()
        screen = Screen(self.route, on_tap=lambda x, y: detail if abs(x - 650) <= 4 and abs(y - 290) <= 4 else None)
        self.press(screen, "select")  # first press: frame on Start
        self.press(screen, "left")
        self.press(screen, "up")
        self.press(screen, "up")
        self.assertEqual(self.framed()[:2], (200, 200))
        self.press(screen, "select")
        self.assertEqual(len(screen.taps), 1)
        self.assertIsNone(self.frames[-2])  # hidden while pressing
        self.assertEqual(self.framed()[:2], (1300, 880))  # Ride on the new page
        self.assertGreaterEqual(screen.waited, menu_navigation.PAGE_CHANGE)

    def test_a_second_quick_select_does_not_press_a_page_not_seen_yet(self):
        detail = detail_page()
        screen = Screen(self.route, on_tap=lambda x, y: detail)
        self.press(screen, "down")
        self.press(screen, "select")
        self.assertEqual(self.framed()[:2], (1300, 880))  # Ride on the new page
        self.press(screen, "select")  # pressed while the page was still changing
        self.assertEqual(len(screen.taps), 1)
        self.assertEqual(self.framed()[:2], (1300, 880))
        self.clock.now += 1
        self.press(screen, "select")
        self.assertEqual(len(screen.taps), 2)

    def test_select_does_not_press_what_moved_under_the_frame(self):
        screen = Screen(self.route)
        self.press(screen, "down")
        screen.page = route_page().box(1500, 900, 340, 90, (60, 60, 200)).text(1520, 920, 100, 20, WHITE).page()
        self.press(screen, "select")
        self.assertEqual(screen.taps, [])
        self.assertEqual(self.framed()[:2], (1500, 900))

    def test_back_presses_the_cross_and_checks_the_page_changed(self):
        screen = Screen(detail_page(), on_tap=lambda x, y: self.route)
        self.press(screen, "back")
        (x, y), = screen.taps
        self.assertLessEqual(abs(x - 1535) + abs(y - 95), 4)
        self.assertEqual(self.framed()[:2], (1500, 900))

    def test_back_that_changes_nothing_says_so(self):
        screen = Screen(detail_page())
        with self.assertRaisesRegex(RuntimeError, "did not react"):
            self.press(screen, "back")
        self.assertIsNone(self.framed())

    def test_no_way_back_shows_the_frame_and_says_so(self):
        page = Canvas().box(560, 400, 300, 90, YELLOW).page()
        screen = Screen(page)
        with self.assertRaisesRegex(RuntimeError, "No way back"):
            self.press(screen, "back")
        self.assertEqual(screen.taps, [])

    def test_a_ride_is_not_navigated(self):
        ride = Canvas()
        for y in range(0, 1080, 30):
            for x in range(0, 1920, 40):
                ride.box(x, y, 40, 30, ((x * 7 + y * 3) % 200 + 30, (x * 3 + y * 11) % 200 + 30, (x + y * 5) % 200 + 30))
        screen = Screen(ride.page())
        with self.assertRaisesRegex(RuntimeError, "No MyWhoosh menu"):
            self.press(screen, "select")
        self.assertEqual(screen.taps, [])

    def test_frame_goes_away_after_a_while_and_starts_again(self):
        screen = Screen(self.route)
        self.press(screen, "down")
        self.press(screen, "left")
        self.clock.now += menu_navigation.FRAME_SECONDS + 1
        self.press(screen, "select")  # shows the frame again rather than press an old choice
        self.assertEqual(screen.taps, [])
        self.assertEqual(self.framed()[:2], (1500, 900))


if __name__ == "__main__":
    unittest.main()


from unittest import mock  # noqa: E402

from swift_click.mywhoosh import junction_vision  # noqa: E402
from tests.test_window_actions import WindowTests  # noqa: E402


class MenuActionTests(WindowTests):
    """Through the window actions: verified MyWhoosh window, its page read, a click inside it."""

    @classmethod
    def setUpClass(cls):
        # Drawn once: reading a page inside the event loop would slow every test's setup.
        cls.route, cls.detail = route_page().page(), detail_page()

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.native.client_rect = lambda handle: (0, 0, 1920, 1080)
        menus = mock.patch.object(riding_app, "MENUS", True)
        menus.start()
        self.addCleanup(menus.stop)
        self.pages = [self.route]
        self.service.menu_look = lambda client: self.pages[-1]
        self.frames = []
        self.service.menu.highlight = self.frames.append
        patcher = mock.patch.object(junction_vision, "screen_point",
                                    lambda name, x, y: ({"name": name, "x": x, "y": y}, (x, y)))
        patcher.start()
        self.addCleanup(patcher.stop)
        for name, value in (("PAGE_CHANGE", .01), ("PAGE_LOOK", .01)):
            patch = mock.patch.object(menu_navigation, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    async def test_arrows_move_the_frame_and_select_clicks_inside_mywhoosh(self):
        await self.service.run("menu_down", self.config)
        self.assertEqual(self.native.active, 10)
        self.assertEqual(self.frames[-1][:2], (1500, 900))
        self.mouse.assert_not_called()
        self.mouse.side_effect = lambda point, stop, guard=None: self.pages.append(self.detail)
        await self.service.run("menu_select", self.config)
        (point, _), _ = self.mouse.call_args
        self.assertEqual(point["name"], "MyWhoosh menu")
        self.assertLessEqual(abs(point["x"] - 1670) + abs(point["y"] - 945), 2)
        self.assertEqual(self.frames[-1][:2], (1300, 880))

    async def test_the_wheel_turns_inside_mywhoosh_where_a_list_may_go_on(self):
        await self.service.run("menu_down", self.config)  # on Start, bottom right
        await self.service.run("menu_right", self.config)  # nothing further right
        (point, notches, _), kwargs = self.wheel.call_args
        self.assertEqual(point["name"], "MyWhoosh menu")
        self.assertEqual(notches, 1)
        self.assertIn("guard", kwargs)
        self.assertEqual(self.frames[-1][:2], (1500, 900))  # nothing moved: stays

    async def test_no_wheel_when_mywhoosh_is_covered(self):
        await self.service.run("menu_down", self.config)
        self.native.visible = False
        with self.assertRaises(RuntimeError):
            await self.service.run("menu_right", self.config)
        self.wheel.assert_not_called()

    async def test_the_frame_knows_when_mywhoosh_goes_out_of_sight(self):
        self.assertFalse(self.service.menu_in_sight())
        await self.service.run("menu_down", self.config)
        self.assertTrue(self.service.menu_in_sight())
        self.native.active = 30  # another window in front
        self.assertFalse(self.service.menu_in_sight())

    async def test_junction_buttons_step_through_a_menu_page(self):
        looked = []
        self.service.junction = lambda client: looked.append(client) or []
        await self.service.run("junction_right", self.config)  # no junction: the menu's frame shows
        self.assertEqual(len(looked), 1)
        self.assertEqual(self.frames[-1][:2], (1500, 900))
        # Once the frame is up, they go straight to the menu.
        self.mouse.side_effect = lambda point, stop, guard=None: self.pages.append(self.detail)
        await self.service.run("junction_straight", self.config)
        self.assertEqual(len(looked), 1)
        (point, _), _ = self.mouse.call_args
        self.assertEqual(point["name"], "MyWhoosh menu")

    @staticmethod
    def ride_page():
        from tests.test_menu_vision import Canvas
        canvas = Canvas(colour=(90, 140, 200))
        for y in range(0, 1080, 30):
            for x in range(0, 1920, 40):
                canvas.box(x, y, 40, 30, ((x * 7 + y * 3) % 200 + 30, (x * 3 + y * 11) % 200 + 30, (x + y * 5) % 200 + 30))
        return canvas.page()

    async def test_a_frame_left_over_a_ride_goes_and_the_junction_is_read(self):
        await self.service.run("menu_down", self.config)
        self.assertTrue(self.service.menu_showing())
        self.pages.append(self.ride_page())
        looked = []
        self.service.junction = lambda client: looked.append(client) or []
        with self.assertRaisesRegex(RuntimeError, "No junction buttons on screen"):
            await self.service.run("junction_left", self.config)
        self.assertEqual(len(looked), 1)
        self.assertFalse(self.service.menu_showing())
        self.assertIsNone(self.frames[-1])
        self.mouse.assert_not_called()

    @staticmethod
    def ride_without_menu_button():
        """A real ride under a clear sky, MyWhoosh's Menu button hidden: it reads as a page."""
        ride = QImage(str(Path(__file__).with_name("fixtures") / "menus" / "ride.png"))
        image = ride.convertToFormat(QImage.Format.Format_ARGB32)
        painter = QPainter(image)
        painter.fillRect(0, 75, 738, 221, QColor(120, 170, 220))
        painter.drawImage(0, 486, ride.copy(192, 486, 192, 53))
        painter.end()
        return Page(bytes(image.constBits()), image.width(), image.height(), image.bytesPerLine())

    async def test_a_ride_under_a_clear_sky_keeps_its_gears_and_junctions(self):
        page = self.ride_without_menu_button()
        self.assertTrue(page.is_menu)  # what makes the ride buttons need more than that
        self.pages.append(page)
        self.service.junction = lambda client: []
        for press in ("junction_right", "junction_straight"):
            with self.assertRaisesRegex(RuntimeError, "No junction buttons on screen"):
                await self.service.run(press, self.config)
        self.assertEqual([frame for frame in self.frames if frame], [])
        self.mouse.assert_not_called()
        # Even with a frame a Menu button brought up there, the gears still shift.
        await self.service.run("menu_down", self.config)
        self.assertTrue(self.service.menu.active)
        self.assertFalse(self.service.menu_showing())

    async def test_a_frame_that_ran_out_or_is_out_of_sight_leaves_the_gears_alone(self):
        await self.service.run("menu_down", self.config)
        self.assertTrue(self.service.menu_showing())
        self.native.active = 30  # a video in front
        self.assertFalse(self.service.menu_showing())
        self.native.active = 10
        closed, self.native.windows = self.native.windows, self.native.windows[1:]
        self.assertFalse(self.service.menu_showing())
        self.native.windows = closed
        self.assertTrue(self.service.menu_showing())
        self.service.menu.since -= menu_navigation.FRAME_SECONDS
        self.assertFalse(self.service.menu_showing())

    async def test_menus_can_be_turned_off(self):
        self.service.junction = lambda client: []
        with mock.patch.object(riding_app, "MENUS", False):
            with self.assertRaisesRegex(RuntimeError, "not available on a Mac"):
                await self.service.run("menu_down", self.config)
            with self.assertRaisesRegex(RuntimeError, "No junction buttons"):
                await self.service.run("junction_left", self.config)
        self.assertEqual(self.frames, [])

    async def test_no_junction_on_a_ride_is_still_said(self):
        self.pages = [self.ride_page()]
        self.service.junction = lambda client: []
        with self.assertRaisesRegex(RuntimeError, "No junction buttons on screen"):
            await self.service.run("junction_left", self.config)
        self.mouse.assert_not_called()
        self.assertFalse(self.service.menu_showing())

    async def test_covered_menu_sends_no_click(self):
        await self.service.run("menu_down", self.config)
        self.native.visible = False
        with self.assertRaises(RuntimeError):
            await self.service.run("menu_select", self.config)
        self.mouse.assert_not_called()
        self.assertIsNone(self.frames[-1])
