"""The bar of buttons MyWhoosh opens along the bottom of a ride, on real captures."""
import itertools
import unittest
import threading
from pathlib import Path
from unittest import mock

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter

from swift_click.mywhoosh import junction_vision, ride_bar
from tests.test_window_actions import WindowTests

FIXTURES = Path(__file__).with_name("fixtures") / "menus"
SIZES = ((1280, 720), (1366, 768), (1600, 900), (1920, 1080), (2560, 1440), (3840, 2160))
SCREENS = {}


def screen(name, size=None):
    if (name, size) not in SCREENS:
        image = QImage(str(FIXTURES / f"{name}.png"))
        if size:
            image = image.scaled(*size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        image = image.convertToFormat(QImage.Format.Format_ARGB32)
        raw = bytes(image.constBits())[: image.bytesPerLine() * image.height()]
        SCREENS[name, size] = ride_bar.Screen(raw, image.width(), image.height(), image.bytesPerLine())
    return SCREENS[name, size]


# Left and right of the bar's dark plates on the 1917 pixel wide captures.
PLATES = {"ride-bar-full": ((511, 802), (813, 1106), (1117, 1409)),
          "workout-bar": ((511, 633), (644, 768), (779, 937), (948, 1106), (1117, 1275), (1286, 1409))}


def capture(name):
    return QImage(str(FIXTURES / f"{name}.png")).convertToFormat(QImage.Format.Format_ARGB32)


def read(image, size=None):
    if size:
        image = image.scaled(*size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return ride_bar.Screen(bytes(image.constBits()), image.width(), image.height(), image.bytesPerLine())


def daylight(name, left, right):
    """The bar with a white scene behind it from left to right: it shows whole around the plates."""
    image = capture(name)
    painter = QPainter(image)
    white = QColor("white")
    painter.fillRect(left, 991, right - left, 6, white)
    painter.fillRect(left, 1058, right - left, 20, white)
    for x in range(left, right):
        if not any(start <= x < end for start, end in PLATES[name]):
            painter.fillRect(x, 997, 1, 61, white)
    painter.end()
    return image


def ultrawide(name, width, height):
    """The bar on a wider screen: squares on the left, buttons in the middle, sizes by the height."""
    scale, source = height / 1078, capture(name)
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(QColor(60, 70, 90))
    painter = QPainter(image)
    for start, end, left in ((0, 370, 0), (500, 1420, round(width / 2 - 458.5 * scale))):
        part = source.copy(start, 870, end - start, 208).scaled(
            round((end - start) * scale), round(208 * scale),
            Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        painter.drawImage(left, height - part.height(), part)
    painter.end()
    return image


class RideScreenTests(unittest.TestCase):
    def test_the_menu_button_and_the_closed_bar(self):
        ride = screen("ride")
        self.assertEqual(ride.menu, (11, 502, 82, 529))
        self.assertLessEqual(abs(ride.more[0] - 164), 2)
        self.assertEqual(ride.more_state(), "closed")
        self.assertEqual(ride.buttons(), [])  # the figures along the bottom are no buttons

    def test_the_open_bar_and_its_buttons(self):
        bar = screen("ride-bar")
        self.assertEqual(bar.more_state(), "open")
        found = bar.buttons()
        self.assertEqual(len(found), 3)
        for (x, y), middle in zip(found, (327, 479, 630)):
            self.assertLessEqual(abs(x - middle), 6)
            self.assertEqual(y, 515)
        self.assertEqual(bar.button("u_turn"), found[1])

    def test_the_bars_state_is_read_at_common_window_sizes(self):
        for size in SIZES:
            with self.subTest(size=size):
                self.assertEqual(screen("ride", size).more_state(), "closed")
                self.assertEqual(screen("ride-bar", size).more_state(), "open")
                self.assertEqual(screen("workout-ride", size).more_state(), "closed")
                self.assertEqual(screen("workout-ride", size).buttons(), [])

    def test_each_button_is_found_at_common_window_sizes(self):
        # Middles on the 1917 pixel wide captures.
        free = {"camera": 655, "u_turn": 959, "interface": 1262}
        workout = {"camera": 571, "u_turn": 705, "skip_interval": 857, "pause": 1026, "free_ride": 1195, "interface": 1347}
        for name, middles in (("ride-bar-full", free), ("workout-bar", workout), ("workout-bar-paused", workout)):
            for size in SIZES:
                with self.subTest(name=name, size=size):
                    bar = screen(name, size)
                    self.assertEqual(bar.more_state(), "open")
                    for button, middle in middles.items():
                        x, y = bar.button(button)
                        self.assertLessEqual(abs(x - middle * size[0] / 1917), 5)
                        self.assertLessEqual(abs(y - 1031 * size[1] / 1078), 3)

    def test_a_white_scene_around_the_buttons_changes_nothing(self):
        # A snowy or cloudy day, a road's centre line, a line between two buttons.
        for name in PLATES:
            for left, right in ((360, 1494), (948, 972), (768, 779)):
                image = daylight(name, left, right)
                for size in (None, *SIZES):
                    with self.subTest(name=name, scene=(left, right), size=size):
                        self.assertEqual(read(image, size).buttons(), read(capture(name), size).buttons())

    def test_the_bar_is_found_on_the_widest_screens(self):
        for width, height in ((3440, 1440), (3840, 1080), (5120, 1440)):
            with self.subTest(size=(width, height)):
                bar = read(ultrawide("workout-bar", width, height))
                self.assertIsNotNone(bar.menu)
                self.assertEqual(bar.more_state(), "open")
                for button, middle in {"u_turn": 705, "pause": 1026}.items():
                    self.assertLessEqual(abs(bar.button(button)[0] - width / 2 - (middle - 958.5) * height / 1078), 5)

    def test_buttons_out_of_place_are_not_pressed(self):
        """White scenery between the buttons, or a button missed, changes how many are seen."""
        free, workout = [655, 959, 1262], [571, 705, 857, 1026, 1195, 1347]
        self.assertTrue(ride_bar.in_place(free, 54))
        self.assertTrue(ride_bar.in_place(workout, 54))
        bar = screen("workout-bar")
        # Three of the six missed: not a free ride's bar, but for every other one from U-turn.
        alike = [seen for seen in itertools.combinations(workout, 3) if ride_bar.in_place(list(seen), 54)]
        self.assertEqual(alike, [(705, 1026, 1347)])
        for extra in itertools.combinations((560, 760, 808, 1060, 1111, 1160, 1390), 3):
            with mock.patch.object(bar, "buttons", lambda: [(x, 1031) for x in sorted(free + list(extra))]):
                for name in ("u_turn", "pause", "free_ride"):
                    with self.assertRaisesRegex(RuntimeError, "button in MyWhoosh's bar"):
                        bar.button(name)

    def test_the_actions_with_a_known_place_are_offered(self):
        self.assertEqual(set(ride_bar.ON_SCREEN), {"obc_camera", "obc_u_turn", "obc_skip_interval", "obc_pause", "free_ride"})

    def test_unknown_bar_buttons_are_said(self):
        with self.assertRaisesRegex(RuntimeError, "No Pause button"):
            screen("ride-bar").button("pause")

    def test_menu_pages_are_no_ride(self):
        for name in ("home", "paused"):
            self.assertIsNone(screen(name).menu, name)


def cameras(name, chosen=0, size=None):
    """The bar with MyWhoosh's camera panel over it, drawn from a capture's measures (1917 pixels wide)."""
    image = capture(name)
    painter = QPainter(image)
    painter.fillRect(699, 770, 520, 230, QColor(0, 0, 0))
    for index in range(10):
        x, y = 763 + index % 5 * 98, (834, 927)[index // 5]
        painter.fillRect(x - 38, y - 38, 77, 77, QColor(60, 90, 214) if index == chosen else QColor(57, 66, 81))
        painter.fillRect(x - 20, y - 12, 40, 24, QColor("white"))
    painter.end()
    return read(image, size)


class CameraTests(unittest.TestCase):
    def test_the_view_in_use_is_read_at_common_window_sizes(self):
        for name in ("ride-bar-full", "workout-bar", "workout-bar-paused"):
            for size in SIZES:
                for chosen in (0, 4, 9):
                    with self.subTest(name=name, size=size, chosen=chosen):
                        middles, found = cameras(name, chosen, size).views()
                        self.assertEqual(found, chosen)
                        self.assertLessEqual(abs(middles[9][0] - 1155 * size[0] / 1917), 4 * max(1, size[0] / 1917))
                        self.assertLessEqual(abs(middles[9][1] - 927 * size[1] / 1078), 4 * max(1, size[1] / 1078))

    def test_no_panel_no_view(self):
        for name in ("ride", "ride-bar-full", "workout-bar", "workout-ride"):
            self.assertIsNone(screen(name).views(), name)

    def press(self, chosen, opened=False, stays=True):
        """Taps made on a ride where Camera opens and closes the panel; choosing a view keeps it, or not."""
        ride, bar = screen("workout-ride"), screen("workout-bar")
        state = {"shown": cameras("workout-bar", chosen) if opened else ride, "view": chosen, "taps": []}
        camera = bar.button("camera")

        def tap(x, y):
            shown = state["shown"]
            if abs(x - shown.more[0]) <= 3 and abs(y - shown.more[1]) <= 3:
                state["taps"].append("more")
                state["shown"] = bar if shown is ride else ride
            elif abs(x - camera[0]) <= 5 and abs(y - camera[1]) <= 5:
                state["taps"].append("camera")
                state["shown"] = cameras("workout-bar", state["view"]) if shown is bar else bar
            else:
                state["view"] = shown.views()[0].index((x, y))
                state["taps"].append(state["view"] + 1)
                state["shown"] = cameras("workout-bar", state["view"]) if stays else bar
        ride_bar.press("camera", lambda: state["shown"], tap, lambda seconds: None)
        return state["taps"]

    def test_the_next_view_is_chosen_and_everything_closed(self):
        self.assertEqual(self.press(0), ["more", "camera", 2, "camera", "more"])
        self.assertEqual(self.press(0, stays=False), ["more", "camera", 2, "more"])

    def test_the_first_view_follows_the_last(self):
        self.assertEqual(self.press(9, stays=False), ["more", "camera", 1, "more"])

    def test_a_panel_already_open_is_used(self):
        self.assertEqual(self.press(3, opened=True, stays=False), [5])

    def test_a_panel_that_does_not_open_is_said(self):
        window = Window(ride="workout-ride", bar="workout-bar")
        with self.assertRaisesRegex(RuntimeError, "did not open its cameras"):
            ride_bar.press("camera", window.look, window.tap, window.wait)
        self.assertIs(window.shown, screen("workout-ride"))


class Window:
    """MyWhoosh's ride: the ☰ opens and closes the bar."""

    def __init__(self, opened=False, closes=False, ride="ride", bar="ride-bar"):
        self.ride, self.bar = screen(ride), screen(bar)
        self.shown = self.bar if opened else self.ride
        self.closes = closes
        self.taps = []

    def look(self):
        return self.shown

    def tap(self, x, y):
        self.taps.append((x, y))
        if abs(x - self.shown.more[0]) <= 3 and abs(y - self.shown.more[1]) <= 3:
            self.shown = self.ride if self.shown is self.bar else self.bar
        elif self.closes:
            self.shown = self.ride

    def wait(self, seconds):
        pass


class PressTests(unittest.TestCase):
    def test_opens_the_bar_presses_and_closes_it_again(self):
        window = Window()
        ride_bar.press("u_turn", window.look, window.tap, window.wait)
        more = screen("ride").more
        self.assertEqual(len(window.taps), 3)
        self.assertEqual(window.taps[0], more)
        self.assertEqual(window.taps[1], screen("ride-bar").button("u_turn"))
        self.assertLessEqual(abs(window.taps[2][0] - more[0]), 3)
        self.assertIs(window.shown, screen("ride"))

    def test_an_open_bar_stays_open(self):
        window = Window(opened=True)
        ride_bar.press("u_turn", window.look, window.tap, window.wait)
        self.assertEqual(window.taps, [screen("ride-bar").button("u_turn")])

    def test_a_bar_the_press_closed_is_not_opened_again(self):
        window = Window(closes=True)
        ride_bar.press("u_turn", window.look, window.tap, window.wait)
        self.assertEqual(len(window.taps), 2)

    def test_a_workouts_buttons_are_pressed(self):
        for bar in ("workout-bar", "workout-bar-paused"):
            for name in ("u_turn", "skip_interval", "pause", "free_ride"):
                with self.subTest(bar=bar, name=name):
                    window = Window(ride="workout-ride", bar=bar)
                    ride_bar.press(name, window.look, window.tap, window.wait)
                    self.assertEqual(window.taps[1], screen(bar).button(name))
                    self.assertEqual(len(window.taps), 3)
                    self.assertIs(window.shown, screen("workout-ride"))

    def test_a_free_ride_has_no_workout_button(self):
        window = Window()
        with self.assertRaisesRegex(RuntimeError, "No Free ride button"):
            ride_bar.press("free_ride", window.look, window.tap, window.wait)
        self.assertEqual(len(window.taps), 2)  # opened, then closed again
        self.assertIs(window.shown, screen("ride"))

    def test_a_misread_bar_is_looked_at_again(self):
        window = Window(ride="workout-ride", bar="workout-bar")
        bar, seen = screen("workout-bar"), []
        buttons = bar.buttons()

        def read():
            seen.append(1)
            return buttons[1:] if len(seen) == 1 else buttons
        with mock.patch.object(bar, "buttons", read):
            ride_bar.press("pause", window.look, window.tap, window.wait)
        self.assertEqual(window.taps[1], buttons[3])
        self.assertIs(window.shown, screen("workout-ride"))

    def test_no_ride_no_press(self):
        page = screen("home")
        taps = []
        with self.assertRaisesRegex(RuntimeError, "No MyWhoosh ride"):
            ride_bar.press("u_turn", lambda: page, lambda x, y: taps.append((x, y)), lambda s: None)
        self.assertEqual(taps, [])

    def test_unknown_button_closes_the_bar_it_opened(self):
        window = Window()
        with self.assertRaisesRegex(RuntimeError, "No Pause button"):
            ride_bar.press("pause", window.look, window.tap, window.wait)
        self.assertIs(window.shown, screen("ride"))


class RideActionTests(WindowTests):
    """U-turn through the window actions: verified MyWhoosh window, clicks inside it."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.native.client_rect = lambda handle: (0, 0, 958, 539)
        self.window = Window()
        self.service.ride_look = lambda client: self.window.look()
        self.mouse.side_effect = lambda point, stop, guard=None: self.window.tap(point["x"], point["y"])
        patcher = mock.patch.object(junction_vision, "screen_point",
                                    lambda name, x, y: ({"name": name, "x": x, "y": y}, (x, y)))
        patcher.start()
        self.addCleanup(patcher.stop)
        patch = mock.patch.object(ride_bar, "SLIDE", 0)
        patch.start()
        self.addCleanup(patch.stop)

    async def test_u_turn_is_pressed_in_mywhoosh(self):
        await self.service.run("obc_u_turn", self.config)
        self.assertEqual(self.native.active, 10)
        names = [call.args[0]["name"] for call in self.mouse.call_args_list]
        self.assertEqual(names, ["MyWhoosh U-turn"] * 3)
        self.assertEqual(self.window.taps[1], screen("ride-bar").button("u_turn"))

    async def test_free_ride_is_pressed_in_a_workout(self):
        self.native.client_rect = lambda handle: (0, 0, 1917, 1078)
        self.window = Window(ride="workout-ride", bar="workout-bar")
        await self.service.run("free_ride", self.config)
        names = [call.args[0]["name"] for call in self.mouse.call_args_list]
        self.assertEqual(names, ["MyWhoosh Free ride"] * 3)
        self.assertEqual(self.window.taps[1], screen("workout-bar").button("free_ride"))

    async def test_a_cancelled_u_turn_closes_the_bar(self):
        stop = threading.Event()
        press = self.mouse.side_effect

        def cancelled(point, _stop, guard=None):
            press(point, _stop, guard)
            stop.set()

        self.mouse.side_effect = cancelled
        self.assertFalse(await self.service.run("obc_u_turn", self.config, stop))
        self.assertEqual(len(self.window.taps), 2)  # opened, then closed again
        self.assertIs(self.window.shown, screen("ride"))

    async def test_covered_mywhoosh_gets_no_click(self):
        self.native.visible = False
        with self.assertRaises(RuntimeError):
            await self.service.run("obc_u_turn", self.config)
        self.mouse.assert_not_called()
