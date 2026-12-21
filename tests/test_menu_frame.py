"""The frame over MyWhoosh's menu goes away when MyWhoosh is out of sight."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from swift_click.ui.menu_frame import MenuFrame


class MenuFrameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def test_the_frame_hides_once_mywhoosh_is_covered(self):
        seen = [True]
        frame = MenuFrame(lambda: seen[0])
        self.addCleanup(frame.deleteLater)
        frame.place((100, 100, 300, 200))
        self.assertTrue(frame.isVisible())
        self.assertTrue(frame.watch.isActive())
        frame.check()
        self.assertTrue(frame.isVisible())
        seen[0] = False
        frame.check()
        self.assertFalse(frame.isVisible())
        self.assertFalse(frame.watch.isActive())
        # The next press shows it again.
        seen[0] = True
        frame.place((120, 100, 300, 200))
        self.assertTrue(frame.isVisible())

    def test_without_a_check_the_frame_only_times_out(self):
        frame = MenuFrame()
        self.addCleanup(frame.deleteLater)
        frame.place((100, 100, 300, 200))
        self.assertFalse(frame.watch.isActive())
        frame.place(None)
        self.assertFalse(frame.isVisible())


class RecordTests(unittest.TestCase):
    def test_each_press_keeps_the_page_and_what_was_found(self):
        import tempfile
        from unittest import mock
        from swift_click.mywhoosh import menu_record
        from tests.test_menu_vision import route_page
        page = route_page().page()
        with tempfile.TemporaryDirectory() as where, mock.patch.dict(os.environ, {"SWIFT_CLICK_MENU_RECORD": where}):
            menu_record.record("menu_down", page, page.elements[0])
            menu_record.record("menu_back", page, None, RuntimeError("No way back"))
            pictures = sorted(f for f in os.listdir(where) if f.endswith(".png"))
            self.assertEqual(len(pictures), 2)
            self.assertEqual(sorted(os.listdir(os.path.join(where, "raw"))), pictures)
            with open(os.path.join(where, "presses.txt"), encoding="utf-8") as notes:
                lines = notes.read().splitlines()
            self.assertIn("No way back", lines[1])

    def test_nothing_is_kept_without_the_setting(self):
        from unittest import mock
        from swift_click.mywhoosh import menu_record
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SWIFT_CLICK_MENU_RECORD", None)
            self.assertIsNone(menu_record.record("menu_down", object(), None))


if __name__ == "__main__":
    unittest.main()
