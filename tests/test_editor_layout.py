"""The button editor shows every action name whole, at the minimum width and wider, in both languages."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication

from swift_click.app import STYLE, MainWindow
from swift_click.core.i18n import set_language, tr
from swift_click.core.settings import ACTIONS, ASSIGNABLE
from swift_click.ui.desktop import PAGE_BUTTONS, show_page

VIEWS = (("click", "click_v2_right", "buttons", False), ("click", "click_v1", "buttons", False),
         ("di2", "click_v2_right", "buttons", False), ("di2", "click_v2_right", "buttons", True),
         ("di2", "click_v2_right", "dfly", False))
FIXED = [action for action in ASSIGNABLE if action not in ("mouse_position", "routine", "key_shortcut", "switch_windows")]


class EditorLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])
        cls.qt.setStyleSheet(STYLE)
        for filename in ("segoeui.ttf", "segoeuib.ttf"):
            path = Path("C:/Windows/Fonts") / filename
            if path.exists():
                QFontDatabase.addApplicationFont(str(path))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"SWIFT_CLICK_DATA_DIR": self.temp.name})
        self.env.start()
        self.config = patch("swift_click.ble.controller.CONFIG", Path(self.temp.name) / "controller.json")
        self.config.start()
        self.window = MainWindow(auto_start=False)
        self.window.timer.stop()
        self.window.preferences.setValue("updates/automatic", False)
        self.window.update_consent.hide()
        self.window.show()

    def tearDown(self):
        set_language("en")
        self.window.closing = True
        if self.window.tray:
            self.window.tray.hide()
        self.window.hide()
        self.window.deleteLater()
        self.qt.processEvents()
        self.config.stop()
        self.env.stop()
        self.temp.cleanup()

    def clipped(self, view, language, width, height=700):
        w = self.window
        w.change_language(language)
        w.resize(width, height)
        show_page(w, PAGE_BUTTONS)
        w.editor.apply_view(*view)
        for _ in range(3):
            self.qt.processEvents()
        editor, problems = w.editor, []
        for key in editor.keys:
            card = editor.cards[key]
            self.assertTrue(card.isVisibleTo(editor), key)
            self.assertGreaterEqual(card.geometry().left(), 0, key)
            self.assertLessEqual(card.geometry().right(), editor.width(), (key, view, width))
            for kind in ("short", "double", "long", "hold"):
                field = w.bindings[key, kind]
                if not field.isVisibleTo(editor):
                    continue
                room = field.width() - 36
                need = max(field.fontMetrics().horizontalAdvance(tr(ACTIONS[a][1])) for a in FIXED)
                if need > room:
                    problems.append((key, kind, need, room))
        return problems

    def test_no_action_name_is_elided(self):
        for language in ("en", "fr"):
            for width in (760, 800, 940, 1100, 1400):
                for view in VIEWS:
                    with self.subTest(language=language, width=width, view=view):
                        self.assertEqual(self.clipped(view, language, width), [])

    def test_layout_follows_the_width(self):
        w = self.window
        show_page(w, PAGE_BUTTONS)
        w.resize(760, 700)
        self.qt.processEvents()
        self.assertIn(w.editor.mode, ("two", "one"))
        w.resize(1500, 800)
        self.qt.processEvents()
        self.assertEqual(w.editor.mode, "around")
        w.resize(760, 700)
        self.qt.processEvents()
        self.assertNotEqual(w.editor.mode, "around")


if __name__ == "__main__":
    unittest.main()
