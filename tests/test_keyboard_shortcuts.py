"""Keyboard shortcut bindings: validation, labels, SendInput order, recording."""
import copy
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from swift_click.system.keyboard_shortcuts import (
    KEYEVENTF_KEYUP,
    shortcut_events,
    shortcut_label,
    validate_shortcut,
)
from swift_click.core.settings import DEFAULT, validate


def shortcut(modifiers, key):
    return {"action": "key_shortcut", "modifiers": modifiers, "key": key}


class ShortcutTests(unittest.TestCase):
    def test_validation(self):
        validate_shortcut(shortcut(["ctrl", "shift"], 0x53))
        validate_shortcut(shortcut(["win"], None))
        validate_shortcut(shortcut([], 0x70))
        for bad in (shortcut([], None), shortcut(["ctrl", "ctrl"], 0x53), shortcut(["hyper"], 0x53),
                    shortcut(["ctrl"], 0xA2), shortcut(["ctrl"], 300), {"action": "key_shortcut", "key": 0x53}):
            with self.assertRaises(ValueError):
                validate_shortcut(bad)

    def test_config_accepts_shortcut_but_not_on_hold(self):
        config = copy.deepcopy(DEFAULT)
        config["buttons"]["a"]["short"] = shortcut(["ctrl"], 0x43)
        self.assertEqual(validate(config)["buttons"]["a"]["short"]["key"], 0x43)
        config["buttons"]["a"]["hold"] = shortcut(["ctrl"], 0x43)
        with self.assertRaises(ValueError):
            validate(config)

    def test_label_orders_modifiers(self):
        with mock.patch("swift_click.system.keyboard_shortcuts.sys.platform", "linux"):
            self.assertEqual(shortcut_label(shortcut(["shift", "ctrl"], 0x53)), "Ctrl + Shift + S")
            self.assertEqual(shortcut_label(shortcut(["win"], None)), "Win")

    def test_events_press_then_release_in_reverse(self):
        events = shortcut_events(shortcut(["shift", "ctrl"], 0x53))
        order = [(e.ki.wVk, bool(e.ki.dwFlags & KEYEVENTF_KEYUP)) for e in events]
        self.assertEqual(order, [(0xA2, False), (0xA0, False), (0x53, False),
                                 (0x53, True), (0xA0, True), (0xA2, True)])


class EmitTests(unittest.IsolatedAsyncioTestCase):
    async def test_button_press_sends_shortcut(self):
        import tempfile
        import threading
        from pathlib import Path

        from swift_click.ble import controller as module
        from swift_click.mywhoosh.server import Shifter
        with tempfile.TemporaryDirectory() as folder,                 mock.patch.object(module, "CONFIG", Path(folder) / "controller.json"),                 mock.patch("swift_click.system.keyboard_shortcuts.send_shortcut") as send:
            ctrl = module.Controller(Shifter())
            binding = shortcut(["ctrl"], 0x43)
            self.assertTrue(await ctrl.emit("a", "short", binding, threading.Event()))
            send.assert_called_once_with(binding)
            self.assertFalse(ctrl.last_command_error)


class RecordingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.qt = QApplication.instance() or QApplication([])

    @mock.patch("swift_click.system.keyboard_shortcuts.sys.platform", "win32")
    def test_dialog_records_modifiers_and_key(self):
        from PySide6.QtCore import Qt

        from swift_click.ui.shortcut_dialog import ShortcutDialog
        dialog = ShortcutDialog()
        self.assertFalse(dialog.save_button.isEnabled())
        dialog.record(0xA2, Qt.KeyboardModifier.ControlModifier)
        dialog.record(0x53, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(dialog.binding(), shortcut(["ctrl", "shift"], 0x53))
        self.assertTrue(dialog.save_button.isEnabled())
        # Win added by its button survives a key press Windows reports without it.
        dialog.chips["win"].click()
        dialog.record(0x44, Qt.KeyboardModifier.NoModifier)
        self.assertEqual(dialog.binding(), shortcut(["win"], 0x44))
        dialog.clear()
        self.assertFalse(dialog.save_button.isEnabled())
        dialog.deleteLater()


if __name__ == "__main__":
    unittest.main()
