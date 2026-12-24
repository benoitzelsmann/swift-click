"""Live language changes preserve connections, edits and user-provided text."""
import copy
import os
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from swift_click.ui.about_view import contact_email, donate_link
from swift_click.app import MainWindow
from swift_click.ui.desktop import PAGE_CONTROLLER, PAGE_HELP, PAGE_SETTINGS, show_page
from swift_click.core.i18n import tr
from tests.test_positions import point


class LanguageTests(unittest.TestCase):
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
            window.closing = True
            if window.tray:
                window.tray.hide()
            window.hide()
            window.deleteLater()
        self.qt.processEvents()
        self.config.stop()
        self.env.stop()
        self.directory.cleanup()

    def test_live_switch_preserves_engine_settings_and_unsaved_user_text(self):
        w = self.window
        engine = w.controller
        before = copy.deepcopy(engine.config)
        engine.connected = True
        show_page(w, PAGE_SETTINGS)
        w.mouse_page.new()
        w.mouse_page.name.setText("My custom target")
        w.language_select.setCurrentIndex(w.language_select.findData("fr"))
        self.assertEqual(w.nav[PAGE_SETTINGS].text(), "Paramètres")
        self.assertEqual(w.connect_button.text(), "Déconnecter")
        self.assertEqual(w.mouse_page.name.text(), "My custom target")
        self.assertIs(w.controller, engine)
        self.assertTrue(engine.connected)
        self.assertEqual(engine.config, before)
        self.assertEqual(tr("Battery 90%"), "Batterie 90 %")
        w.language_select.setCurrentIndex(w.language_select.findData("en"))
        self.assertEqual(w.nav[PAGE_SETTINGS].text(), "Settings")
        self.assertEqual(w.connect_button.text(), "Disconnect")
        self.assertEqual(w.mouse_page.name.text(), "My custom target")

    def test_language_persists_and_named_targets_are_never_translated(self):
        w = self.window
        config = copy.deepcopy(w.controller.config)
        ident = str(uuid.uuid4())
        config["positions"][ident] = point()
        config["positions"][ident]["name"] = "Gear up"
        config["buttons"]["a"]["short"] = {"action":"mouse_position", "position_id":ident}
        w.controller.save(config)
        w.change_language("fr")
        self.assertEqual(w.language_select.currentData(), "fr")
        field = w.bindings["a", "short"]
        self.assertEqual(field.full_text, "Gear up")
        self.assertEqual(field.toolTip(), "")
        self.assertIn("Gear up",field.accessibleName())
        w.mouse_page.reload()
        w.refresh()
        self.assertEqual(w.mouse_page.list.item(0).text().splitlines()[0], "Gear up")
        self.assertIn("Position à reconfigurer",w.mouse_page.list.item(0).text())
        w.change_language("en")
        self.assertIn("Position needs updating",w.mouse_page.list.item(0).text())
        w.change_language("fr")
        reopened = self.create_window()
        self.assertEqual(reopened.language_select.currentData(), "fr")
        self.assertEqual(reopened.nav[PAGE_CONTROLLER].text(), "Manette")
        reopened.change_language("en")

    def test_credits_and_contact_work_without_a_made_up_email(self):
        w = self.window
        show_page(w, PAGE_HELP)
        self.assertEqual(w.pages.currentIndex(), PAGE_HELP)
        show_page(w, PAGE_HELP)
        self.assertFalse(w.email_button.isEnabled())
        self.assertTrue(w.report_button.isEnabled())
        self.assertEqual(contact_email(), "")
        w.change_language("fr")
        self.assertIn("prochainement", w.contact_email_label.text())

    def test_email_must_be_a_single_address(self):
        for value in ("", "not-an-address", "test@example.com\nBcc: x@example.com"):
            with patch("swift_click.ui.about_view.metadata", return_value={"contact_email":value}):
                self.assertEqual(contact_email(), "")
        with patch("swift_click.ui.about_view.metadata", return_value={"contact_email":"contact@example.com"}):
            self.assertEqual(contact_email(), "contact@example.com")

    def test_donate_link_accepts_only_https(self):
        for value in ("", "   ", "http://ko-fi.com/x", "javascript:alert(1)", "ko-fi.com/x"):
            with patch("swift_click.ui.about_view.metadata", return_value={"donate":value}):
                self.assertEqual(donate_link(), "")
        with patch("swift_click.ui.about_view.metadata", return_value={"donate":" https://ko-fi.com/E0R52AQP7G "}):
            self.assertEqual(donate_link(), "https://ko-fi.com/E0R52AQP7G")

    def test_contact_page_offers_the_ko_fi_link_in_both_languages(self):
        w = self.window
        show_page(w, PAGE_HELP)
        self.assertTrue(donate_link().startswith("https://ko-fi.com/"))
        self.assertTrue(w.donate_button.isVisible())
        self.assertEqual(w.donate_button.text(), "Buy me a coffee")
        with patch("swift_click.ui.about_view.open_link") as opened:
            QTest.mouseClick(w.donate_button, Qt.MouseButton.LeftButton)
        opened.assert_called_once_with(donate_link())
        w.change_language("fr")
        self.assertEqual(w.donate_button.text(), "Offrir un café")
        w.change_language("en")

    def test_support_button_sits_at_the_top_right_of_every_page_and_opens_ko_fi(self):
        from PySide6.QtWidgets import QToolButton
        w = self.window
        self.assertIsNotNone(w.support_button)
        for index in range(w.pages.count()):
            self.assertIsNotNone(w.pages.widget(index).findChild(QToolButton, "support"), index)
        self.assertFalse(w.rail.isAncestorOf(w.support_button))
        self.assertEqual(w.support_button.text(), "Support")
        self.assertFalse(w.support_button.icon().isNull())
        with patch("swift_click.ui.about_view.open_link") as opened:
            QTest.mouseClick(w.support_button, Qt.MouseButton.LeftButton)
        opened.assert_called_once_with(donate_link())
        w.change_language("fr")
        self.assertEqual(w.support_button.text(), "Soutenir")
        self.assertEqual(w.support_button.toolTip(), "Soutenir Swift Click sur Ko-fi")
        w.change_language("en")

    def test_rail_folds_to_icons_when_narrow(self):
        w = self.window
        w.resize(760, 620)
        self.qt.processEvents()
        self.assertFalse(w.version_label.isVisibleTo(w))
        self.assertEqual(w.nav[PAGE_SETTINGS].text(), "")
        self.assertEqual(w.nav[PAGE_SETTINGS].toolTip(), "Settings")
        # Fonts differ without the app stylesheet, so "wide" is chosen with room to spare.
        w.resize(1800, 700)
        self.qt.processEvents()
        self.assertTrue(w.version_label.isVisibleTo(w))
        w.resize(940, 740)
        self.qt.processEvents()

    def test_rail_settles_once_it_fits(self):
        # A layout that fits again on every LayoutRequest it posts to itself keeps one CPU core
        # busy (GitHub issue #3): the rail must stay quiet once it fits.
        from PySide6.QtCore import QEvent, QObject

        class LayoutRequests(QObject):
            def __init__(self):
                super().__init__()
                self.count = 0

            def eventFilter(self, watched, event):
                if event.type() == QEvent.Type.LayoutRequest:
                    self.count += 1
                return False

        w = self.window
        w.timer.stop()
        header = w.rail
        requests = LayoutRequests()
        header.installEventFilter(requests)
        try:
            for width in (760, 1800, 940):
                w.resize(width, 700)
                # A busy computer may lay it out once more a little later; a loop never goes quiet.
                for _ in range(8):
                    requests.count = 0
                    QTest.qWait(250)
                    if not requests.count:
                        break
                self.assertEqual(requests.count, 0, f"rail still re-laid out at {width} px")
        finally:
            header.removeEventFilter(requests)

    def test_update_message_translates_before_generic_version_pattern(self):
        w = self.window
        w.change_language("fr")
        w.update_status.setText("Version 3.1.0 is available.")
        w.refresh()
        self.assertEqual(w.update_status.text(), "La version 3.1.0 est disponible.")
        w.change_language("en")
        self.assertEqual(w.update_status.text(), "Version 3.1.0 is available.")
        self.assertEqual(tr("Version 3.0.0"), "Version 3.0.0")

    def test_flag_buttons_work_with_pointer_and_keyboard(self):
        w = self.window
        show_page(w, PAGE_SETTINGS)
        picker = w.language_select
        QTest.mouseClick(picker.buttons["fr"], Qt.MouseButton.LeftButton)
        self.assertEqual(picker.currentData(), "fr")
        self.assertTrue(picker.buttons["fr"].isChecked())
        self.assertFalse(picker.buttons["en"].isChecked())
        self.assertEqual(w.nav[PAGE_SETTINGS].text(), "Paramètres")
        picker.buttons["en"].setFocus()
        QTest.keyClick(picker.buttons["en"], Qt.Key.Key_Space)
        self.assertEqual(picker.currentData(), "en")
        self.assertTrue(picker.buttons["en"].isChecked())
        self.assertEqual(picker.buttons["fr"].accessibleName(), "Français")

    def test_language_switch_keeps_the_pending_action_and_translates_its_heading(self):
        from swift_click.ui.desktop import PAGE_BUTTONS
        w = self.window
        show_page(w, PAGE_BUTTONS)
        w.bindings["y", "short"].click()
        editor = w.editor
        editor.pending = "volume_up"
        w.change_language("fr")
        self.assertEqual(editor.choice_title.text(), "Y · Simple")
        self.assertEqual(editor.pending, "volume_up")
        self.assertEqual(w.controller.config["buttons"]["y"]["short"], "shift_up")  # still the default
        w.change_language("en")
        self.assertEqual(editor.choice_title.text(), "Y · Simple")
        self.assertEqual(editor.pending, "volume_up")

    def test_the_connected_click_details_are_translated(self):
        w = self.window
        w.controller.connected, w.controller.battery, w.controller.oad_status = True, 80, "Keep awake active"
        w.change_language("fr")
        self.assertEqual(w.ble_details.text(), "Maintien actif   ·   Batterie 80 %")
        w.change_language("en")
        self.assertEqual(w.ble_details.text(), "Keep awake active   ·   Battery 80%")

    def test_capture_category_keeps_its_name_in_french(self):
        from swift_click.ui.desktop import PAGE_BUTTONS
        w = self.window
        show_page(w, PAGE_BUTTONS)
        w.bindings["y", "short"].click()
        w.change_language("fr")
        self.assertEqual(w.editor.category_buttons["Capture"].text(), "Capture")
        w.editor.show_group("Capture")
        self.assertEqual(w.editor.group_title.text(), "Capture")
        w.change_language("en")
        self.assertEqual(w.editor.category_buttons["Capture"].text(), "Capture")
