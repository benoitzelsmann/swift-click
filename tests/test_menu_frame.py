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


if __name__ == "__main__":
    unittest.main()
