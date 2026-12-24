"""Display defects found before 5.0: stretched pages, cut names, and state left over after a switch."""
import asyncio
import copy
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QCoreApplication, QEvent, QRect, QSize
from PySide6.QtGui import QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QScrollArea

from swift_click.app import STYLE, MainWindow
from swift_click.core import profiles
from swift_click.core.i18n import set_language, tr
from swift_click.system.window_actions import Window
from swift_click.ui.desktop import PAGE_BUTTONS, PAGE_CONTROLLER, PAGE_WINDOWS, show_page
from swift_click.ui.theme import color


class DisplayTests(unittest.TestCase):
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
        w = self.window
        w.change_language("en")
        set_language("en")
        w.closing = True
        if w.tray:
            w.tray.hide()
        w.hide()
        w.deleteLater()
        # Really gone: a theme change restyles every window still alive.
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.qt.processEvents()
        self.config.stop()
        self.env.stop()
        self.temp.cleanup()

    def settle(self):
        self.window.refresh()
        for _ in range(12):
            self.qt.processEvents()

    def use(self, devices, language="en", width=1040, height=740, di2_input="buttons"):
        w = self.window
        config = copy.deepcopy(w.controller.config)
        config["devices"] = devices
        config["di2"]["input"] = di2_input
        w.controller.save(config)
        w.change_language(language)
        w.resize(width, height)
        show_page(w, PAGE_BUTTONS)
        self.settle()

    def test_the_cards_keep_their_height_after_the_picker(self):
        w = self.window
        for devices, key in (("di2", "di2_left_outer"), ("click", "y")):
            with self.subTest(devices=devices):
                self.use(devices)
                before = w.editor.height()
                w.editor.edit_action(w.bindings[key, "short"])
                w.editor.show_group("Riding app")
                self.settle()
                w.editor.end_edit()
                self.settle()
                self.assertEqual(w.editor.height(), before)

    def test_a_card_leaves_no_empty_rows_and_the_current_action_keeps_its_padding(self):
        self.use("click")
        self.settle()
        editor = self.window.editor
        for key in ("y", "z"):
            grid = editor.cards[key].layout()
            shown = [field for (k, _), (_, field) in editor.gesture_rows.items() if k == key and field.isVisible()]
            bottom = max(field.geometry().bottom() for field in shown)
            self.assertLessEqual(editor.cards[key].height() - 1 - bottom - grid.contentsMargins().bottom(), 5, key)
        editor.edit_action(editor.gesture_rows["y", "short"][1])
        self.settle()
        pill = editor.current_assignment
        self.assertEqual(pill.text(), pill.full_text)
        self.assertGreaterEqual(pill.width() - pill.fontMetrics().horizontalAdvance(pill.text()), 16)
        editor.end_edit()

    def test_names_stay_whole_while_managing_presses_in_the_narrowest_window(self):
        w = self.window
        for language in ("en", "fr"):
            for devices, di2_input in (("click", "buttons"), ("di2", "buttons"), ("di2", "dfly")):
                for width in (760, 900):
                    with self.subTest(language=language, devices=devices, di2_input=di2_input, width=width):
                        self.use(devices, language, width, 620, di2_input)
                        w.editor.toggle_presses(True)
                        self.settle()
                        for key in w.editor.keys:
                            for kind in ("short", "double", "long", "hold"):
                                field = w.bindings[key, kind]
                                if field.isVisibleTo(w.editor):
                                    self.assertNotIn("…", field.text(), (key, kind))
                                    self.assertEqual("".join(field.text().split()), "".join(field.full_text.split()))
                                    # Never over the check of the next press.
                                    for other in ("double", "long", "hold"):
                                        check = w.editor.enable_switches[key, other]
                                        self.assertFalse(field.geometry().intersects(check.geometry()), (key, kind, other))
                            switch = w.editor.switch_names.get(key)
                            if switch is not None:
                                longest = max(switch.text().split(), key=switch.fontMetrics().horizontalAdvance)
                                self.assertLessEqual(switch.fontMetrics().horizontalAdvance(longest), switch.width(), key)
                        w.editor.toggle_presses(False)

    def test_every_website_choice_can_be_reached(self):
        w = self.window
        native = SimpleNamespace(list=lambda: [Window(2, "C:/Demo/msedge.exe", "Music")], window_at=lambda point: None)
        w.controller.windows._native = native
        for size in ((760, 620), (1040, 740)):
            with self.subTest(size=size):
                w.resize(*size)
                show_page(w, PAGE_WINDOWS)
                page = w.windows_page
                page.new()
                page.source.setCurrentIndex(page.source.findData("website"))
                self.settle()
                area = page.preset.parentWidget()
                while not isinstance(area, QScrollArea):
                    area = area.parentWidget()
                last = page.preset.buttons[-1]
                # Every line is laid out inside the scrolled area, and scrolling shows the last one whole.
                self.assertGreaterEqual(page.preset.height(), last.geometry().bottom())
                area.ensureWidgetVisible(last)
                self.settle()
                top = last.mapTo(area.viewport(), last.rect().topLeft()).y()
                self.assertGreaterEqual(top, 0)
                self.assertLessEqual(top + last.height(), area.viewport().height())
                page.finish()

    def test_a_hidden_window_does_not_stay_chosen_for_a_website(self):
        w = self.window
        native = SimpleNamespace(list=lambda: [Window(3, "C:/Demo/notepad.exe", "Notes")], window_at=lambda point: None)
        w.controller.windows._native = native
        page = w.windows_page
        page.new()
        page.list.setCurrentRow(next(i for i, found in enumerate(page.available) if "notepad" in found.path))
        page.source.setCurrentIndex(page.source.findData("website"))
        page.preset.setCurrentIndex(1)
        self.assertEqual(page.list.currentRow(), -1)
        self.assertFalse(page.select_button.isEnabled())

    def test_the_controller_tabs_keep_product_names_and_follow_the_theme(self):
        w = self.window
        self.use("both", "fr")
        self.assertEqual([button.text() for button in w.buttons_device.buttons], ["Click", "Di2"])
        picture = lambda: w.buttons_device.buttons[1].icon().pixmap(QSize(22, 22)).toImage()
        light = picture()
        w.change_appearance("dark")
        self.assertNotEqual(picture(), light)
        w.change_appearance("light")
        self.assertEqual(picture(), light)

    def test_a_restored_backup_shows_its_di2_input_and_capture_settings(self):
        from swift_click.ui import configuration_backup
        w = self.window
        restored = copy.deepcopy(w.controller.config)
        restored["di2"]["input"] = "dfly"
        restored["capture"]["source"] = "screen"
        path = Path(self.temp.name) / "backup.json"
        configuration_backup.export_backup(str(path), restored)
        with patch("PySide6.QtWidgets.QFileDialog.getOpenFileName", return_value=(str(path), "")), \
             patch("swift_click.ui.controls.confirm_dialog", return_value=True), \
             patch("swift_click.ui.controls.show_message"):
            configuration_backup.choose_import(w)
        self.assertEqual(w.controller.config["di2"]["input"], "dfly")
        self.assertEqual(w.di2_input.currentData(), "dfly")
        self.assertEqual(w.capture_settings.source.currentData(), "screen")

    def test_a_click_put_aside_during_the_search_is_not_connected(self):
        w = self.window
        self.use("both")
        found = [{"address": "E0:11:22:33:44:55", "model": "click_v2_right"}]

        async def scan():
            w.refresh()
            self.assertFalse(w.devices_choice.isEnabled())
            w.controller.save(dict(w.controller.config, devices="di2"))
            return found

        with patch.object(w.controller, "scan", scan), patch.object(w.controller, "start") as start:
            asyncio.run(w.connect_ble())
            start.assert_not_called()
            self.assertTrue(w.devices_choice.isEnabled())
            w.controller.save(dict(w.controller.config, devices="both", address=""))
            with patch.object(w.controller, "scan", AsyncMock(return_value=found)):
                asyncio.run(w.connect_ble())
            start.assert_called_once()

    def test_guides_that_ask_for_connect_say_how_to_reach_it(self):
        # In a window of the usual size, the open guide covers the right side of the card.
        from swift_click.ui.app_link import INCYCLIST_GUIDE, TPV_GUIDE
        from swift_click.ui.connection_help import CONTROLLER_STEPS, MYWHOOSH_STEPS
        from swift_click.ui.devices_view import DFLY_GUIDE, DI2_GUIDE
        texts = [step.body for step in MYWHOOSH_STEPS + CONTROLLER_STEPS]
        texts += TPV_GUIDE + INCYCLIST_GUIDE + DI2_GUIDE + DFLY_GUIDE
        asking = [text for text in texts if "lick <b>Connect</b>" in text or "Click Connect</b>" in text]
        self.assertEqual(len(asking), 6)
        set_language("fr")
        for text in asking:
            self.assertIn("Close this guide if it hides the button.", text)
            self.assertIn("Fermez ce guide s’il cache le bouton.", tr(text))

    def test_a_live_language_switch_leaves_no_text_behind(self):
        w = self.window
        self.use("both", "fr")
        w.editor.toggle_presses(True)
        w.editor.toggle_presses(False)
        w.windows_page.new()
        self.assertEqual(w.editor.manage.text(), tr("Manage presses"))
        self.assertEqual(w.windows_page.preset.buttons[0].text(), "Site personnalisé")
        w.change_language("en")
        self.settle()
        self.assertEqual(w.editor.manage.text(), "Manage presses")
        self.assertEqual(w.windows_page.preset.buttons[0].text(), "Custom website")
        self.assertEqual(w.windows_page.list_heading.text(), "Open windows")
        self.assertTrue(w.windows_page.source_hint.text().startswith("Click the window"))
        w.editor.edit_action(w.bindings["di2_left_outer", "short"])
        self.assertEqual(w.editor.choice_title.text(), "L1 · Simple")
        self.assertEqual(w.editor.cards["di2_left_outer"].accessibleName(), "Left outer paddle")

    def test_a_long_configuration_name_ends_with_an_ellipsis(self):
        w = self.window
        name = "Entraînement structuré du mardi soir 202"
        config, _ = profiles.create(w.controller.config, name, "mywhoosh")
        w.controller.save(config)
        for width in (760, 1040):
            with self.subTest(width=width):
                self.use("both", "fr", width)
                w.profile_bar.reload()
                self.settle()
                chip = next(b for b in w.profile_bar.choice.buttons if b.accessibleName() == name)
                self.assertLessEqual(chip.geometry().right(), w.profile_bar.choice.width())
                self.assertTrue(chip.text() == name or chip.text().endswith("…"))
                self.assertIn(name, chip.toolTip())

    def test_the_light_theme_brings_its_own_palette_at_startup(self):
        # As run() does: the style sheet first, over the palette of a dark Windows.
        from swift_click.ui.theme import apply_theme
        dark = QPalette()
        dark.setColor(QPalette.ColorRole.Link, "#9cebff")
        self.qt.setProperty("swiftClickTheme", None)
        self.qt.setPalette(dark)
        self.qt.setStyleSheet(STYLE)
        apply_theme("light")
        self.assertEqual(self.qt.palette().color(QPalette.ColorRole.Link).name(), color("focus"))

    def test_a_binding_of_the_controller_put_aside_does_not_stop_the_start(self):
        w = self.window
        ident = "c056ae84-8c21-4ec4-9d43-7b08bb185572"
        screen = {"device": "D", "identity": "d", "width": 1920, "height": 1080, "dpi_x": 96, "dpi_y": 96}
        for binding, name in (({"action": "mouse_position", "position_id": ident}, "Skip ad"),
                              ({"action": "routine", "routine_id": ident}, "Seek"),
                              ({"action": "profile_go", "profile_id": w.controller.config["profile"]}, "Go to Default")):
            with self.subTest(binding=binding["action"]):
                config = copy.deepcopy(w.controller.config)
                config["devices"] = "click"
                config["positions"][ident] = {"name": "Skip ad", "x": 1, "y": 2, "screen": screen}
                config["routines"][ident] = {"name": "Seek", "steps": [{"action": "wait", "seconds": 1}], "return": False}
                for place in (config, config["profiles"][config["profile"]]):
                    place["buttons"]["di2_left_outer"]["short"] = binding
                w.controller.save(config)
                again = MainWindow(auto_start=False)
                again.timer.stop()
                again.closing = True
                try:
                    self.assertEqual(again.bindings["di2_left_outer", "short"].full_text, name)
                finally:
                    if again.tray:
                        again.tray.hide()
                    again.deleteLater()

    def test_configuration_names_follow_the_language_unless_typed(self):
        w = self.window
        self.use("click", "fr")
        config, ident = profiles.create(w.controller.config, "Mouse", "mywhoosh")
        w.controller.save(config)
        field = w.bindings["y", "short"]
        field.set_action({"action": "profile_go", "profile_id": ident})
        self.assertEqual(field.full_text, "Aller à Mouse")
        w.editor.edit_action(field)
        w.editor.show_profiles()
        listed = lambda: [w.editor.profile_choices.item(row).text() for row in range(w.editor.profile_choices.count())]
        self.assertIn("Mouse", listed())
        self.assertIn("Par défaut", listed())
        w.change_language("en")
        self.assertIn("Default", listed())
        self.assertNotIn("Par défaut", listed())
        self.assertEqual(w.editor.profile_choices.currentItem().text(), "Mouse")

    def test_a_long_configuration_name_stays_over_a_small_riding_window(self):
        from swift_click.ui.capture_badge import CaptureBadge
        badge = CaptureBadge()
        area = QRect(100, 50, 480, 320)
        badge.flash("Configuration · " + "W" * 40, area)
        self.assertTrue(area.contains(badge.geometry()))
        self.assertTrue(badge.shown.endswith("…"))
        badge.flash("Configuration · Navigation", area)
        self.assertEqual(badge.shown, "Configuration · Navigation")
        badge.timer.stop()
        badge.hide()
        badge.deleteLater()

    def test_the_menu_frame_keeps_its_white_edge_outside(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtGui import QImage
        from PySide6.QtWidgets import QWidget
        from swift_click.ui.menu_frame import MenuFrame
        frame = MenuFrame()
        frame.resize(120, 80)
        image = QImage(120, 80, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        frame.render(image, QPoint(0, 0), renderFlags=QWidget.RenderFlag(0))
        line = [image.pixelColor(x, 40) for x in range(12)]
        blue = next(i for i, c in enumerate(line) if c.blue() > 200 and c.red() < 90)
        self.assertTrue(any(min(c.red(), c.green(), c.blue()) > 240 for c in line[:blue]), [c.name() for c in line])
        frame.deleteLater()

    def test_the_recording_button_fits_the_rail_in_french(self):
        import time
        w = self.window
        self.use("click", "fr")
        w.capture.recording_since = time.monotonic() - 3700
        try:
            w.refresh()
            button = w.recording_button
            self.assertLess(button.fontMetrics().horizontalAdvance(button.text()), button.width() - 24)
            self.assertIn(tr("Stop recording"), button.accessibleName())
        finally:
            w.capture.recording_since = None

    def test_the_picker_counts_only_the_buttons_in_use(self):
        w = self.window
        self.use("click")
        self.assertTrue(w.editor.uses("shift_up", detailed=True))
        self.assertTrue(all(key in w.editor.keys for key, _ in w.editor.uses("shift_up", detailed=True)))
        self.use("both")
        self.assertIn("di2_right_inner", [key for key, _ in w.editor.uses("shift_up", detailed=True)])

    def test_qt_speaks_french_too(self):
        w = self.window

        def cancel():
            box = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
            return box.buttons()[0].text().replace("&", "")

        self.assertEqual(cancel(), "Cancel")
        w.change_language("fr")
        self.assertEqual(cancel(), "Annuler")
        w.change_language("en")
        self.assertEqual(cancel(), "Cancel")

    def test_names_made_of_several_phrases_are_translated_whole(self):
        w = self.window
        self.use("click", "fr")
        show_page(w, PAGE_CONTROLLER)
        self.settle()
        names = [button.accessibleName() for button in w.findChildren(type(w.editor.restore))]
        self.assertFalse([name for name in names if "Decrease" in name or "Increase" in name])


if __name__ == "__main__":
    unittest.main()
