import copy
import sys
import unittest
from unittest import mock

from swift_click.system import mac_native
from swift_click.ble.controller import address_usable
from swift_click.system.keyboard_shortcuts import MODIFIER_VK, native_key, shortcut_label


class KeyMapTest(unittest.TestCase):
    def test_letters_digits_and_arrows_map_to_mac_positions(self):
        self.assertEqual(mac_native.mac_keycode(0x41), 0x00)  # A
        self.assertEqual(mac_native.mac_keycode(0x44), 0x02)  # D
        self.assertEqual(mac_native.mac_keycode(0x30), 0x1D)  # 0
        self.assertEqual(mac_native.mac_keycode(0x25), 0x7B)  # Left
        self.assertEqual(mac_native.mac_keycode(0x70), 0x7A)  # F1

    def test_mapping_is_one_to_one(self):
        self.assertEqual(len(mac_native.VK_TO_MAC), len(mac_native.MAC_TO_VK))

    def test_unmapped_key_is_refused(self):
        with self.assertRaises(RuntimeError):
            mac_native.mac_keycode(0xFF)

    def test_held_keys_match_windows_steering(self):
        self.assertEqual(mac_native.HELD_KEYS["steer_left"], mac_native.mac_keycode(0x41))
        self.assertEqual(mac_native.HELD_KEYS["steer_right"], mac_native.mac_keycode(0x44))

    def test_recorded_mac_keys_become_windows_codes(self):
        with mock.patch("swift_click.system.keyboard_shortcuts.sys.platform", "darwin"):
            self.assertEqual(native_key(0x00), 0x41)
            self.assertEqual(native_key(0x37), MODIFIER_VK["win"])  # Command
            self.assertEqual(native_key(0x3B), MODIFIER_VK["ctrl"])
            self.assertEqual(native_key(0xF0), 0)

    def test_mac_labels_name_command_and_option(self):
        binding = {"action": "key_shortcut", "modifiers": ["win", "alt"], "key": 0x41}
        with mock.patch("swift_click.system.keyboard_shortcuts.sys.platform", "darwin"):
            self.assertEqual(shortcut_label(binding), "Option + Command + A")


class HitTest(unittest.TestCase):
    def window(self, number, x, y, width, height, **extra):
        return dict({"kCGWindowNumber": number, "kCGWindowLayer": 0, "kCGWindowAlpha": 1,
                     "kCGWindowOwnerName": "App",
                     "kCGWindowBounds": {"X": x, "Y": y, "Width": width, "Height": height}}, **extra)

    def test_overlay_in_front_of_the_game_blocks_the_click(self):
        game = self.window(10, 0, 0, 1000, 800)
        banner = self.window(99, 600, 20, 380, 30, kCGWindowLayer=23)  # Notification, above layer 0
        self.assertEqual(mac_native.front_window_number([banner, game], (700, 30)), 99)
        self.assertEqual(mac_native.front_window_number([banner, game], (100, 400)), 10)

    def test_invisible_and_window_server_entries_are_ignored(self):
        game = self.window(10, 0, 0, 1000, 800)
        ghost = self.window(5, 0, 0, 1000, 800, kCGWindowAlpha=0)
        cursor = self.window(6, 0, 0, 1000, 800, kCGWindowOwnerName="Window Server")
        self.assertEqual(mac_native.front_window_number([ghost, cursor, game], (10, 10)), 10)
        self.assertEqual(mac_native.front_window_number([game], (2000, 10)), 0)


class MediaKeyTest(unittest.TestCase):
    def test_system_defined_event_data(self):
        self.assertEqual(mac_native.media_event_data(16, True), 0x100A00)
        self.assertEqual(mac_native.media_event_data(16, False), 0x100B00)

    def test_every_windows_media_action_exists_on_mac(self):
        from swift_click.system.media_controls import MEDIA_KEYS
        self.assertEqual(set(MEDIA_KEYS), set(mac_native.MEDIA_KEYS))


class AddressTest(unittest.TestCase):
    MAC = "D1:2C:3B:4A:59:68"
    UUID = "6A3E1F2B-9C4D-4E5F-8A7B-0C1D2E3F4A5B"

    def test_mac_address_is_foreign_on_macos(self):
        self.assertFalse(address_usable(self.MAC, "darwin"))
        self.assertTrue(address_usable(self.UUID, "darwin"))

    def test_uuid_is_foreign_on_windows(self):
        self.assertTrue(address_usable(self.MAC, "win32"))
        self.assertFalse(address_usable(self.UUID, "win32"))

    def test_a_browser_saved_on_the_other_system_does_not_refuse_the_settings(self):
        from swift_click.core.settings import DEFAULT, validate
        for platform, path in (("darwin", r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
                               ("win32", "/Applications/Safari.app")):
            config = copy.deepcopy(DEFAULT)
            config["windows"]["video"] = {"path": path, "title": "YouTube", "kind": "website",
                                          "url": "https://www.youtube.com/"}
            with mock.patch.object(sys, "platform", platform):
                self.assertEqual(validate(config)["windows"]["video"]["path"], path)
                config["windows"]["video"]["path"] = "notepad.exe"
                with self.assertRaises(ValueError):
                    validate(config)

    def test_empty_address_is_kept(self):
        self.assertTrue(address_usable("", "darwin"))


if __name__ == "__main__":
    unittest.main()


class ScreenCaptureTest(unittest.TestCase):
    def test_capture_without_permission_asks_macos_once_and_explains(self):
        quartz = mock.Mock()
        quartz.CGPreflightScreenCaptureAccess.return_value = False
        quartz.CGRequestScreenCaptureAccess.return_value = False
        with mock.patch("swift_click.system.mac_native._quartz", return_value=quartz):
            with self.assertRaisesRegex(RuntimeError, "Screen Recording"):
                mac_native.grab(0, 0, 10, 10)
        quartz.CGRequestScreenCaptureAccess.assert_called_once_with()
        quartz.CGWindowListCreateImage.assert_not_called()

