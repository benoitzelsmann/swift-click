"""New-version notices: asked once, never installed, skippable, same on Windows and macOS."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication

from swift_click.app import MainWindow
from swift_click.ui import updates
from swift_click.ui.app_support import REPOSITORY, Release
from swift_click.ui.desktop import PAGE_SETTINGS, show_page

NEXT = Release("99.0.0", REPOSITORY + "/releases/tag/v99.0.0",
               "# Swift Click 99.0.0\n\n![Ride](https://example.com/ride.jpg)\n\n**New**: <b>bold</b> [notes](https://swiftclick.org/)")


class UpdateNoticeTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"SWIFT_CLICK_DATA_DIR": self.directory.name})
        self.env.start()
        self.config = patch("swift_click.ble.controller.CONFIG", Path(self.directory.name) / "controller.json")
        self.config.start()
        self.windows = []
        self.window = self.create_window()

    def create_window(self):
        window = MainWindow(auto_start=False)
        self.windows.append(window)
        window.show()
        self.qt.processEvents()
        return window

    def tearDown(self):
        for window in self.windows:
            window.timer.stop()
            window.update_first_check.stop()
            window.update_daily_check.stop()
            window.closing = True
            if window.tray:
                window.tray.hide()
            window.hide()
            window.deleteLater()
        self.qt.processEvents()
        self.config.stop()
        self.env.stop()
        self.directory.cleanup()

    def test_question_is_asked_once_and_nothing_is_checked_before_an_answer(self):
        w = self.window
        self.assertTrue(w.update_consent.isVisible())
        self.assertFalse(w.update_notice.isVisible())
        with patch.object(w, "launch") as launch:
            self.assertFalse(updates.check_if_due(w, now=True))
            launch.assert_not_called()
            updates.set_automatic(w, False)
            self.assertFalse(updates.check_if_due(w, now=True))
            launch.assert_not_called()
        self.assertFalse(w.update_consent.isVisible())
        self.assertFalse(self.create_window().update_consent.isVisible())

    def test_microsoft_store_copies_leave_updates_to_the_store(self):
        with patch("swift_click.ui.updates.store_package", return_value=True), \
                patch("swift_click.core.paths.store_package", return_value=True):
            w = self.create_window()
            self.assertFalse(w.update_consent.isVisible())
            w.preferences.setValue(updates.AUTOMATIC, True)
            with patch.object(w, "launch") as launch:
                self.assertFalse(updates.check_if_due(w, now=True))
            launch.assert_not_called()
            show_page(w, PAGE_SETTINGS)
            self.assertFalse(w.automatic_updates.isVisible())

    def test_accepting_checks_now_then_once_a_day(self):
        w = self.window
        with patch.object(w, "launch") as launch:
            updates.set_automatic(w, True)
            launch.assert_called_once()
            launch.call_args.args[0].close()
        self.assertTrue(w.automatic_updates.isChecked())
        self.assertEqual(w.update_hint.text(), updates.HINTS[True])
        w.preferences.setValue(updates.LAST_CHECK, time.time() - 3600)
        with patch.object(w, "launch") as launch:
            self.assertFalse(updates.check_if_due(w))
            w.preferences.setValue(updates.LAST_CHECK, time.time() - updates.CHECK_EVERY - 1)
            self.assertTrue(updates.check_if_due(w))
            launch.call_args.args[0].close()
        # Turning it off in Credits stops the checks.
        w.automatic_updates.setChecked(False)
        self.assertIs(updates.automatic_choice(w), False)
        self.assertEqual(w.update_hint.text(), updates.HINTS[False])

    def test_banner_offers_newer_versions_and_remembers_a_skipped_one(self):
        w = self.window
        self.assertFalse(updates.offer(w, Release(w.app_version, NEXT.url)))
        self.assertFalse(updates.offer(w, None))
        self.assertTrue(updates.offer(w, NEXT))
        self.assertTrue(w.update_notice.isVisible())
        self.assertEqual(w.update_notice_text.text(), "Swift Click 99.0.0 is available.")
        w.change_language("fr")
        self.assertEqual(w.update_notice_text.text(), "Swift Click 99.0.0 est disponible.")
        self.assertEqual(w.update_notice_skip.text(), "Ignorer cette version")
        w.change_language("en")
        with patch("swift_click.ui.about_view.open_link") as opened:
            w.update_notice_download.click()
        opened.assert_called_once_with(NEXT.url)
        w.update_notice_skip.click()
        self.assertFalse(w.update_notice.isVisible())
        self.assertFalse(updates.offer(w, NEXT))
        self.assertFalse(updates.offer(self.create_window(), NEXT))
        self.assertTrue(updates.offer(w, Release("99.1.0", NEXT.url)))

    def test_later_hides_the_banner_until_the_next_start(self):
        w = self.window
        updates.offer(w, NEXT)
        w.update_notice_later.click()
        self.assertFalse(w.update_notice.isVisible())
        self.assertFalse(updates.offer(w, NEXT))
        self.assertTrue(updates.offer(self.create_window(), NEXT))

    async def test_failed_background_check_stays_silent(self):
        w = self.window
        w.preferences.setValue(updates.AUTOMATIC, True)
        with patch("swift_click.ui.updates.latest_release", side_effect=OSError("offline")), \
                patch.object(w, "show_error") as error:
            await updates.automatic_check(w)
        error.assert_not_called()
        self.assertFalse(w.update_notice.isVisible())
        self.assertFalse(w.automatic_check_running)
        with patch("swift_click.ui.updates.latest_release", return_value=NEXT):
            await updates.automatic_check(w)
        self.assertTrue(w.update_notice.isVisible())
        self.assertGreater(float(w.preferences.value(updates.LAST_CHECK)), 0)

    def test_release_notes_show_text_without_pictures_or_html(self):
        dialog = updates.show_release_notes(self.window, NEXT)
        try:
            text = dialog.notes.toPlainText()
            self.assertIn("New", text)
            self.assertNotIn("Ride", text)
            self.assertNotIn("example.com", dialog.notes.toMarkdown())
            self.assertIn("<b>bold</b>", text)  # shown as typed, not rendered
        finally:
            dialog.close()
        empty = updates.show_release_notes(self.window, Release("99.0.0", NEXT.url, ""))
        self.assertFalse(empty.notes.isVisibleTo(empty))
        empty.close()
        self.assertIsNone(updates.show_release_notes(self.window, None))

    def test_only_https_links_open_from_the_notes(self):
        with patch("swift_click.ui.about_view.open_link") as opened:
            updates.open_https(QUrl("file:///C:/Windows/notepad.exe"))
            updates.open_https(QUrl("javascript:alert(1)"))
            opened.assert_not_called()
            updates.open_https(QUrl("https://swiftclick.org/"))
        opened.assert_called_once_with("https://swiftclick.org/")

    def test_credits_shows_whats_new_after_a_manual_check(self):
        w = self.window
        show_page(w, PAGE_SETTINGS)
        self.assertTrue(w.automatic_updates.isVisible())
        self.assertFalse(w.automatic_updates.isChecked())
        self.assertFalse(w.update_notes_button.isVisible())
        w.change_language("fr")
        self.assertEqual(w.update_hint.text(), "Vérifié uniquement à votre demande.")
        self.assertEqual(w.automatic_updates.text(), "Rechercher automatiquement")
        w.change_language("en")


if __name__ == "__main__":
    unittest.main()
