import unittest
from types import SimpleNamespace
from unittest import mock

from swift_click.system import mac_browser, mac_native  # noqa: F401  (mac_native is replaced below)

CHROME = "/Applications/Google Chrome.app"
WINDOWS = [
    {"id": 7, "name": "Other", "bounds": {"x": 900, "y": 0, "width": 800, "height": 600}, "active": 1,
     "tabs": [{"title": "Docs", "url": "https://docs.example.com/", "id": 70}]},
    {"id": 3, "name": "Training playlist - YouTube", "bounds": {"x": 0, "y": 25, "width": 1200, "height": 800},
     "active": 2, "tabs": [{"title": "Now playing - Deezer", "url": "https://www.deezer.com/fr/", "id": 31},
                           {"title": "Training playlist - YouTube", "url": "https://www.youtube.com/watch?v=1", "id": 32},
                           {"title": "Mail", "url": "https://mail.example.com/", "id": 33}]},
]


class MacBrowserTest(unittest.TestCase):
    def setUp(self):
        self.info = SimpleNamespace(path=CHROME, title="Training playlist - YouTube", bounds=(0, 25, 1200, 800), pid=42)
        native = SimpleNamespace(window_info=lambda handle: self.info, frontmost_pid=lambda: 42)
        self.calls = []
        def script(app, operation, deadline, stop=None, **fields):
            self.calls.append((operation, fields))
            return WINDOWS if operation == "read" else {}
        patches = [mock.patch("swift_click.system.mac_native", native),
                   mock.patch("swift_click.system.mac_browser._script", side_effect=script)]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def selected(self):
        return [fields for operation, fields in self.calls if operation == "select"]

    def test_script_is_cancelled_while_osascript_runs(self):
        import subprocess
        import threading
        import time
        stop = threading.Event()
        class Slow:
            killed = False
            def communicate(self, timeout=None):
                if self.killed:
                    return "", ""
                stop.set()  # Released button, newer press or quit.
                raise subprocess.TimeoutExpired("osascript", timeout)
            def poll(self): return None if not self.killed else -9
            def kill(self): self.killed = True
        child = Slow()
        with self.assertRaisesRegex(RuntimeError, "Cancelled"):
            mac_browser._run(["osascript"], time.monotonic() + 10, stop, popen=lambda *a, **k: child)
        self.assertTrue(child.killed)

    def test_supported_browsers(self):
        self.assertTrue(mac_browser.supported("/Applications/Safari.app"))
        self.assertTrue(mac_browser.supported(CHROME))
        self.assertFalse(mac_browser.supported("/Applications/Spotify.app"))

    def test_window_is_matched_by_bounds(self):
        self.assertEqual(mac_browser.match_window(WINDOWS, "", (0, 25, 1200, 800))["id"], 3)

    def test_list_marks_active_tab(self):
        tabs = mac_browser.request("list", 1)["tabs"]
        self.assertEqual([t["selected"] for t in tabs], [False, True, False])
        self.assertEqual(self.selected(), [])

    def test_select_unique_tab(self):
        mac_browser.request("select", 1, "Deezer")
        self.assertEqual(self.selected(), [{"window": 3, "tab": 1}])

    def test_ambiguous_tab_is_refused(self):
        with self.assertRaises(RuntimeError):
            mac_browser.request("select", 1, "-")

    def test_switch_goes_to_the_other_tab_when_first_is_active(self):
        result = mac_browser.request("switch", 1, "YouTube", other="Deezer")
        self.assertTrue(result["selected_second"])
        self.assertEqual(self.selected(), [{"window": 3, "tab": 1}])

    def test_site_selects_single_match_without_cycling(self):
        result = mac_browser.request("site", 1, "https://www.deezer.com/")
        self.assertEqual(result["matches"], [{"title": "Now playing - Deezer", "token": [31]}])
        self.assertEqual(self.selected(), [{"window": 3, "tab": 1}])

    def test_site_token_narrows_to_remembered_tab(self):
        WINDOWS[1]["tabs"].append({"title": "Another video - YouTube", "url": "https://youtube.com/watch?v=2", "id": 34})
        try:
            self.assertEqual(len(mac_browser.request("site", 1, "youtube.com")["matches"]), 2)
            self.assertEqual(self.selected(), [])
            result = mac_browser.request("site", 1, "youtube.com", token=[34])
            self.assertEqual(result["matches"], [{"title": "Another video - YouTube", "token": [34]}])
            self.assertEqual(self.selected(), [{"window": 3, "tab": 4}])
        finally:
            WINDOWS[1]["tabs"].pop()

    def test_current_site_reads_active_tab(self):
        self.assertTrue(mac_browser.request("current-site", 1, "youtube.com")["matches"])
        self.assertFalse(mac_browser.request("current-site", 1, "deezer.com")["matches"])

    def test_tab_operations_need_the_browser_in_front(self):
        with mock.patch("swift_click.system.mac_native", SimpleNamespace(
                window_info=lambda handle: self.info, frontmost_pid=lambda: 1)):
            with self.assertRaises(RuntimeError):
                mac_browser.request("select", 1, "Deezer")

    def test_media_windows_finds_streaming_tabs(self):
        window = SimpleNamespace(handle=5, path=CHROME)
        found, warning = mac_browser.media_windows([window], ["https://www.netflix.com/", "https://www.youtube.com/"], 0)
        self.assertEqual((found, warning), ([5], ""))


if __name__ == "__main__":
    unittest.main()
