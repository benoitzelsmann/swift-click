"""Warnings before a routine runs: a destination missing, or shown more than once."""
import unittest

from swift_click.system.destination_check import presence, routine_warnings
from swift_click.system.window_actions import Window

YOUTUBE = {"name": "YouTube", "kind": "website", "url": "https://www.youtube.com/", "path": "C:/Edge/msedge.exe"}
PLAYER = {"name": "Player", "kind": "application", "path": "C:/Player.exe", "title": "Player"}


class DestinationCheckTests(unittest.TestCase):
    def test_tabs_showing_the_site_are_counted_across_browser_windows(self):
        live = [Window(1, "C:/Edge/msedge.exe", "a"), Window(2, "C:/Edge/msedge.exe", "b"), Window(3, "C:/Player.exe", "p")]
        tabs = {1: ["Ride - YouTube", "Mail"], 2: ["Music - YouTube"]}
        self.assertEqual(presence(YOUTUBE, live, lambda win: tabs[win.handle]), 2)
        self.assertEqual(presence(YOUTUBE, live, lambda win: ["Mail"]), 0)
        self.assertEqual(presence(PLAYER, live, None), 1)

    def test_unreadable_tabs_give_no_warning(self):
        def fail(_):
            raise RuntimeError("hidden")
        self.assertIsNone(presence(YOUTUBE, [Window(1, "C:/Edge/msedge.exe", "a")], fail))

    def test_warnings_name_the_step_and_skip_what_an_open_step_opens(self):
        windows = {"yt": YOUTUBE, "p": PLAYER}
        steps = [{"action": "activate", "window_id": "yt"}, {"action": "open", "window_id": "p"},
                 {"action": "close", "window_id": "p"}]
        warnings = routine_warnings(steps, windows, {"yt": 2, "p": 0})
        self.assertEqual(len(warnings), 1)
        self.assertTrue(warnings[0].startswith("#1 · YouTube — Shown in 2 tabs"))
        warnings = routine_warnings([{"action": "close", "window_id": "p"}], windows, {"p": 0})
        self.assertTrue(warnings[0].startswith("#1 · Player — Not open"))


if __name__ == "__main__":
    unittest.main()
