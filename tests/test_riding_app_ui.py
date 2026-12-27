"""Connections and the action picker follow the connected riding app and the announced service."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import threading
import unittest
import uuid
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from PySide6.QtWidgets import QApplication

from swift_click.app import STYLE, MainWindow
from swift_click.ble.controller import Controller
from swift_click.obc.server import DIRECT_CONNECT, OPENBIKECONTROL
from swift_click.ui.app_link import APP_KEY, SERVICE_KEY, ask_first_app, current_app, current_service
from swift_click.ui.desktop import ACTION_GROUPS, PAGE_BUTTONS, RIDING_THEMES, action_text, badge_text, key_name, show_page


class RidingAppWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])
        cls.qt.setStyleSheet(STYLE)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.data_patch = patch.dict(os.environ, {"SWIFT_CLICK_DATA_DIR": self.temp.name})
        self.data_patch.start()
        self.config_patch = patch("swift_click.ble.controller.CONFIG", Path(self.temp.name) / "controller.json")
        self.config_patch.start()
        menus = patch("swift_click.core.riding_app.MENUS", True)
        menus.start()
        self.addCleanup(menus.stop)
        # These tests start with a single configuration: the Navigation one was offered already.
        (Path(self.temp.name) / "interface.ini").write_text("[profiles]\nnavigation_offered=true\n", encoding="utf-8")
        self.window = MainWindow(auto_start=False)
        self.window.show()
        self.qt.processEvents()

    def tearDown(self):
        self.window.closing = True
        self.window.timer.stop()
        if self.window.tray:
            self.window.tray.hide()
        self.window.hide()
        self.window.deleteLater()
        self.qt.processEvents()
        self.config_patch.stop()
        self.data_patch.stop()
        self.temp.cleanup()

    def connect_app(self, app_id, version, buttons):
        writer = Mock()
        writer.get_extra_info.return_value = ("192.168.1.20", 5000)
        self.window.shifter.clients.add(writer)
        self.window.shifter.joined[writer] = 0
        self.window.shifter.app_info[writer] = {"id": app_id, "version": version, "buttons": list(buttons)}
        self.window.is_ready = True
        self.window.refresh()
        return writer

    def test_existing_installations_keep_the_openbikecontrol_service(self):
        self.assertEqual(current_service(self.window.preferences), OPENBIKECONTROL)
        self.assertEqual(self.window.service_choice.currentData(), "mywhoosh")
        # Before any connection, the card names the app chosen: MyWhoosh by default.
        self.assertEqual(self.window.app_title.text(), "MyWhoosh")

    def test_card_names_the_connected_app_and_keeps_mywhoosh_details(self):
        self.connect_app("mywhoosh", "5.7.0", (1, 2, 0x18, 0x19))
        w = self.window
        self.assertEqual(w.app_title.text(), "MyWhoosh")
        self.assertEqual(w.rail.rows["app"].name, "MyWhoosh")
        self.assertEqual(w.game_status.text(), "Connected")
        self.assertEqual(w.app_details.text(), "Version 5.7.0")
        self.assertFalse(w.route_status.isHidden())
        self.assertFalse(w.open_game_button.isHidden())
        # Closed again, the card remembers which app this service is used with.
        w.shifter.clients.clear()
        w.shifter.app_info.clear()
        w.refresh()
        self.assertEqual(w.app_title.text(), "MyWhoosh")
        self.assertEqual(w.game_status.text(), "Waiting for an app")

    def test_choosing_trainingpeaks_switches_service_and_names_everything_after_tpv(self):
        w = self.window
        w.service_choice.choose(w.service_choice.findData("tpv"))
        self.assertEqual(w.preferences.value(SERVICE_KEY), DIRECT_CONNECT)
        w.refresh()
        self.assertFalse(w.open_game_button.isHidden())
        self.assertEqual(w.open_game_button.text(), "Open TPV")
        self.assertEqual(w.app_guide_button.toolTip(), "TPV guide")
        self.assertTrue(w.mywhoosh_options.isHidden())
        w.is_ready = True
        w.refresh()
        self.assertIn("TPV", w.game_hint.text())
        # TPV does not name itself over Direct Connect: the card still says TPV.
        self.connect_app("", "", ())
        self.assertEqual(w.app_title.text(), "TPV")
        self.assertEqual(w.rail.rows["app"].name, "TPV")
        self.assertTrue(w.route_status.isHidden())

    def test_changing_service_while_running_restarts_the_link(self):
        w = self.window
        w.service_task = Mock(done=Mock(return_value=False))
        with patch.object(w, "recover_link", new=Mock(return_value="recover")), patch.object(w, "launch") as launch:
            w.service_choice.choose(w.service_choice.findData("tpv"))
        launch.assert_called_once_with("recover")
        w.service_task = None

    def open_picker(self):
        show_page(self.window, PAGE_BUTTONS)
        self.window.bindings["a", "double"].click()
        self.qt.processEvents()
        return self.window.editor

    def visible(self, editor, group):
        """The actions of a category, behind all its tabs."""
        editor.show_group(group)
        shown = {a for a, cell in editor.option_cells.items() if not cell.isHidden()}
        for theme, _ in editor.themes:
            editor.show_theme(theme)
            shown |= {a for a, cell in editor.option_cells.items() if not cell.isHidden()}
        return shown

    def test_riding_app_actions_follow_the_buttons_the_app_accepts(self):
        self.window.service_choice.choose(self.window.service_choice.findData("tpv"))
        self.connect_app("trainingpeaks", "0.4.41", (1, 2, 0x18, 0x19, 0x33, 0x40))
        editor = self.open_picker()
        shown = self.visible(editor, "Riding app")
        # What the app accepts, plus the actions already assigned (the TPV defaults).
        assigned = {action for gestures in self.window.controller.config["buttons"].values() for action in gestures.values()}
        accepted = {"shift_up", "shift_down", "whoosh_left", "whoosh_right", "obc_pause", "obc_camera"}
        self.assertEqual(shown, accepted | (assigned & shown))
        self.assertTrue(accepted <= shown)
        # Once the app is closed, the last list it sent still applies.
        self.window.shifter.app_info.clear()
        self.window.refresh()
        self.assertEqual(self.visible(editor, "Riding app"), shown)

    def test_an_app_taking_every_button_shows_every_action(self):
        self.connect_app("incyclist", "1.3.7", ())
        editor = self.open_picker()
        self.assertIn("obc_brake", self.visible(editor, "Riding app"))
        self.assertIn("obc_cruise", self.visible(editor, "Riding app"))

    def test_one_riding_app_category_named_after_the_app_with_mywhoosh_actions_only_for_it(self):
        editor = self.open_picker()
        self.assertNotIn("MyWhoosh", editor.category_buttons)
        self.assertEqual(editor.category_buttons["Riding app"].text(), "MyWhoosh")
        self.assertIn("junction_left", self.visible(editor, "Riding app"))
        self.assertIn("intensity_up", self.visible(editor, "Riding app"))
        self.window.service_choice.choose(self.window.service_choice.findData("tpv"))
        editor.show_actions()
        self.assertEqual(editor.category_buttons["Riding app"].text(), "TPV")
        shown = self.visible(editor, "Riding app")
        self.assertNotIn("junction_left", shown)
        self.assertNotIn("intensity_up", shown)
        self.assertIn("shift_up", shown)

    def test_each_app_rides_with_its_own_configuration(self):
        w = self.window
        config = w.controller.config
        self.assertEqual([p["name"] for p in config["profiles"].values()], ["MyWhoosh"])
        w.bindings["a", "short"].set_action("junction_left")
        w.bindings["y", "short"].set_action("shift_up")
        w.save_bindings()
        w.service_choice.choose(w.service_choice.findData("tpv"))
        config = w.controller.config
        self.assertEqual(sorted(p["name"] for p in config["profiles"].values()), ["MyWhoosh", "TPV"])
        # TPV starts from its own defaults; the junction button stays with the MyWhoosh configuration.
        self.assertEqual(w.bindings["a", "short"].action, "obc_hud")
        self.assertEqual(w.bindings["z", "short"].action, "obc_camera")
        # Only TPV's configuration is offered, under the name "Default".
        self.assertEqual(w.profile_bar.choice.count(), 1)
        self.assertEqual(w.profile_bar.single.text(), "Default")
        self.assertIn("TPV", w.profile_bar.single.toolTip())
        w.service_choice.choose(w.service_choice.findData("mywhoosh"))
        self.assertEqual(w.bindings["a", "short"].action, "junction_left")
        self.assertEqual(w.profile_bar.choice.count(), 1)
        self.assertEqual(w.profile_bar.choice.currentText(), "Default")

    def test_a_configuration_of_the_other_app_coming_back_switches_the_app(self):
        from swift_click.core import profiles
        from swift_click.ui.profiles_view import choose_profile
        w = self.window
        config = profiles.for_app(w.controller.config, "tpv", "TPV")
        config = profiles.for_app(config, "mywhoosh", "MyWhoosh")
        w.controller.save(config)
        w.profile_bar.reload()
        tpv = next(ident for ident, p in config["profiles"].items() if p["app"] == "tpv")
        # Hidden while MyWhoosh rides.
        self.assertEqual(w.profile_bar.choice.findData(tpv), -1)
        choose_profile(w, tpv)
        self.assertEqual(w.controller.config["profile"], tpv)
        self.assertEqual(current_service(w.preferences), DIRECT_CONNECT)
        self.assertEqual(w.service_choice.currentData(), "tpv")
        self.assertEqual(w.open_game_button.text(), "Open TPV")
        self.assertEqual(w.profile_bar.choice.findData(tpv), 0)
        self.assertEqual(w.profile_bar.choice.count(), 1)

    def test_the_controller_switches_configuration_and_says_which(self):
        import asyncio
        from swift_click.core import profiles
        w = self.window
        w.bindings["plus", "short"].set_action("profile_next")
        w.save_bindings()
        default = w.controller.config["profile"]
        start = profiles.assignments(w.controller.config)
        start["buttons"]["y"]["short"] = "menu_up"
        w.controller.save(profiles.create(w.controller.config, "Navigation", "mywhoosh", start)[0])
        w.controller.save(profiles.activate(w.controller.config, default))
        w.load_bindings()
        w.capture.flash = Mock()
        w.capture.find_game = Mock(return_value=None)
        text = asyncio.run(w.switch_profile("plus", "short"))
        self.assertEqual(text, "Configuration · Navigation")
        self.assertEqual(w.bindings["y", "short"].action, "menu_up")
        self.assertEqual(w.profile_bar.choice.currentText(), "Navigation")
        w.capture.flash.assert_called_once_with("Configuration · Navigation")
        asyncio.run(w.switch_profile("plus", "short"))
        self.assertEqual(w.controller.config["profile"], default)
        self.assertEqual(w.bindings["y", "short"].action, "shift_up")

    def test_mywhoosh_riders_get_a_navigation_configuration_once(self):
        from swift_click.core import profiles
        from swift_click.ui.profiles_view import NAVIGATION_OFFERED, offer_navigation
        w = self.window
        w.preferences.setValue(NAVIGATION_OFFERED, False)
        offer_navigation(w)
        config = w.controller.config
        navigation = profiles.navigation(config, "mywhoosh")
        self.assertIsNotNone(navigation)
        self.assertNotEqual(config["profile"], navigation)  # MyWhoosh still rides with Default
        buttons = config["profiles"][navigation]["buttons"]
        self.assertEqual((buttons["y"]["short"], buttons["b"]["short"], buttons["z"]["short"], buttons["a"]["short"]),
                         ("menu_up", "menu_down", "menu_left", "menu_right"))
        self.assertEqual((buttons["plus"]["short"], buttons["z"]["long"]), ("menu_select", "menu_back"))
        self.assertEqual(buttons["plus"]["long"], {"action": "profile_go", "profile_id": config["profile"]})
        self.assertEqual(w.profile_bar.choice.count(), 2)
        # Deleted, it does not come back.
        w.controller.save(profiles.delete(config, navigation))
        offer_navigation(w)
        self.assertIsNone(profiles.navigation(w.controller.config, "mywhoosh"))

    def test_switch_to_navigation_and_go_back(self):
        import asyncio
        from swift_click.ui.profiles_view import NAVIGATION_OFFERED, offer_navigation
        w = self.window
        default = w.controller.config["profile"]
        w.preferences.setValue(NAVIGATION_OFFERED, False)
        offer_navigation(w)
        w.capture.flash = Mock()
        w.capture.find_game = Mock(return_value=None)
        self.assertEqual(asyncio.run(w.switch_profile("a", "double", "profile_navigation")), "Configuration · Navigation")
        self.assertEqual(w.bindings["y", "short"].action, "menu_up")
        back = w.controller.config["buttons"]["plus"]["long"]
        self.assertEqual(asyncio.run(w.switch_profile("plus", "long", back)), "Configuration · Default")
        self.assertEqual(w.controller.config["profile"], default)
        self.assertEqual(w.bindings["y", "short"].action, "shift_up")

    def test_a_deleted_navigation_is_made_again_when_asked_for(self):
        import asyncio
        from swift_click.core import profiles
        w = self.window
        w.capture.flash = Mock()
        w.capture.find_game = Mock(return_value=None)
        self.assertIsNone(profiles.navigation(w.controller.config, "mywhoosh"))
        asyncio.run(w.switch_profile("a", "double", "profile_navigation"))
        self.assertEqual(w.bindings["y", "short"].action, "menu_up")
        self.assertEqual(w.controller.config["profile"], profiles.navigation(w.controller.config, "mywhoosh"))

    def test_a_new_start_rides_rather_than_staying_in_navigation(self):
        from swift_click.core import profiles
        from swift_click.ui.profiles_view import ensure_profiles
        w = self.window
        config = profiles.add_navigation(w.controller.config)
        default = config["profile"]
        w.controller.save(profiles.go(config, profiles.navigation(config, "mywhoosh"))[0])
        ensure_profiles(w)
        self.assertEqual(w.controller.config["profile"], default)
        self.assertEqual(w.controller.config["buttons"]["y"]["short"], "shift_up")

    def test_the_picker_offers_what_can_be_done(self):
        w = self.window
        self.connect_app("mywhoosh", "5.7.0", (1, 2, 0x18, 0x19))
        w.editor.edit_action(w.bindings["y", "short"])
        riding = w.editor.group_actions("Riding app")
        # MyWhoosh announces none of these: Swift Click presses them on screen. Resume is its Pause button.
        self.assertEqual([a for a in riding if a.startswith("obc_") or a == "free_ride"],
                         ["free_ride", "obc_pause", "obc_skip_interval", "obc_u_turn", "obc_camera"])
        self.assertEqual(action_text("obc_pause", True), "Pause / resume")
        self.assertIn("menu_up", riding)
        self.assertIn("profile_navigation", w.editor.group_actions("Configuration"))
        w.controller.config["devices"] = "di2"
        self.assertNotIn("profile_navigation", w.editor.group_actions("Configuration"))
        w.controller.config["devices"] = "click"
        with patch("swift_click.core.riding_app.MENUS", False):
            self.assertFalse([a for a in w.editor.group_actions("Riding app") if a.startswith("menu_")])
            self.assertEqual(w.editor.group_actions("Configuration"), ["profile_next", "profile_go"])
        w.editor.end_edit()

    def test_mywhoosh_actions_are_behind_tabs(self):
        w = self.window
        self.connect_app("mywhoosh", "5.7.0", (1, 2, 0x18, 0x19, 0x40))
        editor = self.open_picker()
        editor.show_group("Riding app")
        self.assertEqual([(name, b.text()) for name, b in editor.theme_buttons.items() if not b.isHidden()],
                         [("Riding", "Riding"), ("Directions", "Directions"), ("Workout", "ERG"), ("Navigation", "Navigation")])
        # Every action is behind one tab, and one only.
        behind = [a for _, actions in editor.themes for a in actions]
        self.assertEqual(sorted(behind), sorted(editor.group_actions("Riding app")))
        editor.theme_buttons["Workout"].click()
        self.assertTrue(editor.option_cells["intensity_up"].isVisible())
        self.assertFalse(editor.option_cells["shift_up"].isVisible())
        editor.end_edit()
        # The picker opens on the tab of the current action.
        w.controller.config["buttons"]["a"]["short"] = "junction_right"
        w.bindings["a", "short"].set_action("junction_right")
        w.bindings["a", "short"].click()
        editor.show_group("Riding app")
        self.assertTrue(editor.theme_buttons["Directions"].isChecked())
        self.assertTrue(editor.option_cells["junction_right"].isVisible())
        # The other categories have no tabs.
        editor.show_group("Media")
        self.assertTrue(all(b.isHidden() for b in editor.theme_buttons.values()))

    def test_every_riding_app_action_has_a_tab(self):
        behind = [a for actions in RIDING_THEMES.values() for a in actions]
        self.assertEqual(sorted(behind), sorted(ACTION_GROUPS["Riding app"]))

    def test_a_single_use_shows_its_button(self):
        from swift_click.core.i18n import apply_widgets, set_language
        w = self.window
        editor = w.editor
        self.connect_app("mywhoosh", "5.7.0", (1, 2, 0x18, 0x19, 0x40))
        uses = {("b", "short"): "obc_camera", ("plus", "short"): "obc_pause", ("plus", "double"): "obc_skip_interval",
                ("z", "long"): "obc_u_turn", ("y", "double"): "free_ride"}
        for (key, gesture), action in uses.items():
            w.controller.config["buttons"][key][gesture] = action
        self.addCleanup(set_language, "en")
        for code in ("en", "fr"):
            set_language(code)
            apply_widgets(w)
            show_page(w, PAGE_BUTTONS)
            w.editor.edit_action(w.bindings["y", "short"])
            w.editor.show_group("Riding app")
            QApplication.processEvents()
            for (key, gesture), action in uses.items():
                editor.show_theme(next(name for name, actions in editor.themes if action in actions))
                QApplication.processEvents()
                with self.subTest(language=code, action=action):
                    badges = [text for _, text in w.editor.usage_labels[action].badges]
                    # In a narrow tile the key alone, never "+1".
                    self.assertIn(badges, ([badge_text(key, gesture)], [key_name(key)]))
            w.editor.end_edit()

    def test_go_to_a_deleted_configuration_says_so(self):
        import asyncio
        w = self.window
        with self.assertRaises(RuntimeError):
            asyncio.run(w.switch_profile("a", "double", {"action": "profile_go", "profile_id": str(uuid.uuid4())}))

    def test_new_rename_and_delete_a_configuration(self):
        w = self.window
        bar = w.profile_bar
        # A single configuration reads as its name, with nothing to delete.
        self.assertTrue(bar.choice.isHidden())
        self.assertFalse(bar.single.isHidden())
        self.assertEqual(bar.single.text(), "Default")
        self.assertTrue(bar.actions["trash"].isHidden())
        with patch("swift_click.ui.profiles_view.ask_name", return_value="ERG") as ask:
            bar.actions["plus"].click()
        self.assertEqual(ask.call_args.args[2], "Configuration 2")
        self.assertEqual(bar.choice.currentText(), "ERG")
        self.assertEqual([button.text() for button in bar.choice.buttons], ["Default", "ERG"])
        self.assertFalse(bar.choice.isHidden())
        self.assertTrue(bar.single.isHidden())
        self.assertTrue(bar.actions["trash"].isEnabled())
        self.assertFalse(bar.actions["trash"].isHidden())
        self.assertEqual(w.controller.config["profiles"][w.controller.config["profile"]]["app"], "mywhoosh")
        with patch("swift_click.ui.profiles_view.ask_name", return_value="Free ride"):
            bar.actions["edit"].click()
        self.assertEqual(bar.choice.currentText(), "Free ride")
        with patch("swift_click.ui.controls.confirm_dialog", return_value=True):
            bar.actions["trash"].click()
        self.assertEqual(bar.single.text(), "Default")
        self.assertFalse(bar.actions["trash"].isEnabled())
        self.assertTrue(bar.actions["trash"].isHidden())

    def test_renaming_the_default_configuration_keeps_the_new_name(self):
        w = self.window
        with patch("swift_click.ui.profiles_view.ask_name", return_value="Default") as ask:
            w.profile_bar.actions["edit"].click()
        # Unchanged: still the built-in configuration.
        self.assertEqual(ask.call_args.args[2], "Default")
        self.assertTrue(w.controller.config["profiles"][w.controller.config["profile"]].get("default"))
        with patch("swift_click.ui.profiles_view.ask_name", return_value="Hills"):
            w.profile_bar.actions["edit"].click()
        self.assertEqual(w.profile_bar.single.text(), "Hills")
        self.assertNotIn("default", w.controller.config["profiles"][w.controller.config["profile"]])

    def test_the_default_configuration_follows_the_language(self):
        w = self.window
        w.change_language("fr")
        try:
            self.assertEqual(w.profile_bar.single.text(), "Par défaut")
            self.assertIn("par défaut", w.profile_bar.single.toolTip())
        finally:
            w.change_language("en")
        self.assertEqual(w.profile_bar.single.text(), "Default")

    def test_first_launch_question_defaults_to_mywhoosh(self):
        with patch("swift_click.ui.app_link.QDialog.exec", return_value=1):
            self.assertEqual(ask_first_app(), "mywhoosh")
        with patch("swift_click.ui.app_link.QDialog.exec", return_value=0):
            self.assertIsNone(ask_first_app())

    def test_a_service_saved_before_incyclist_still_picks_its_app(self):
        prefs = self.window.preferences
        prefs.remove(APP_KEY)
        prefs.setValue(SERVICE_KEY, DIRECT_CONNECT)
        self.assertEqual(current_app(prefs), "tpv")
        prefs.setValue(SERVICE_KEY, OPENBIKECONTROL)
        self.assertEqual(current_app(prefs), "mywhoosh")

    def test_choosing_incyclist_keeps_the_openbikecontrol_service_and_names_everything_after_it(self):
        w = self.window
        w.service_task = Mock(done=Mock(return_value=False))
        with patch.object(w, "recover_link", new=Mock(return_value="recover")), patch.object(w, "launch") as launch:
            w.service_choice.choose(w.service_choice.findData("incyclist"))
        # Same network service as MyWhoosh: a running link stays up.
        launch.assert_not_called()
        w.service_task = None
        self.assertEqual(w.preferences.value(APP_KEY), "incyclist")
        self.assertEqual(current_service(w.preferences), OPENBIKECONTROL)
        w.refresh()
        self.assertEqual(w.open_game_button.text(), "Open Incyclist")
        self.assertEqual(w.app_title.text(), "Incyclist")
        self.assertEqual(w.app_guide_button.toolTip(), "Incyclist guide")
        w.app_guide_button.click()
        self.assertIs(w.app_guides.stack.currentWidget(), w.incyclist_guide)
        w.app_guides.close_guide()
        self.assertTrue(w.mywhoosh_options.isHidden())
        w.is_ready = True
        w.refresh()
        self.assertIn("Incyclist", w.game_hint.text())

    def test_incyclist_offers_its_six_buttons_with_its_own_words(self):
        w = self.window
        w.service_choice.choose(w.service_choice.findData("incyclist"))
        # Incyclist 1.x announces gears, difficulty and both interval buttons.
        self.connect_app("incyclist", "", (1, 2, 0x30, 0x31, 0x32, 0x36))
        editor = self.open_picker()
        self.assertEqual(editor.category_buttons["Riding app"].text(), "Incyclist")
        shown = self.visible(editor, "Riding app")
        self.assertEqual(shown, {"shift_up", "shift_down", "obc_difficulty_up", "obc_difficulty_down",
                                 "obc_skip_interval", "obc_previous_interval"})
        self.assertEqual(editor.option_cells["obc_difficulty_up"].text(), "Intensity +")
        # Its defaults: intensity on long Y / B, intervals on Z and A.
        self.assertEqual(w.bindings["y", "long"].action, "obc_difficulty_up")
        self.assertEqual(w.bindings["z", "short"].action, "obc_previous_interval")
        self.assertEqual(w.bindings["a", "short"].action, "obc_skip_interval")
        # Back to TPV, the same button is called difficulty again.
        w.service_choice.choose(w.service_choice.findData("tpv"))
        self.visible(editor, "Riding app")
        self.assertEqual(editor.option_cells["obc_difficulty_up"].text(), "Difficulty +")


class RidingAppCommandTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.patch = patch("swift_click.ble.controller.CONFIG", Path(self.folder.name) / "controller.json")
        self.patch.start()
        self.shifter = Mock()
        self.shifter.shift = AsyncMock(return_value=True)
        self.shifter.hold = AsyncMock(return_value=True)
        self.shifter.last_error = ""
        self.shifter.app_name.return_value = "TrainingPeaks Virtual"
        self.controller = Controller(self.shifter)
        # Never this computer's own MyWhoosh.
        self.controller.windows.run = AsyncMock(side_effect=AssertionError("window action"))

    async def asyncTearDown(self):
        self.patch.stop()
        self.folder.cleanup()

    async def test_app_button_is_a_short_press(self):
        self.shifter.supports.return_value = True
        self.assertTrue(await self.controller.emit("a", "short", "obc_pause"))
        self.shifter.shift.assert_awaited_once_with(0x33, state=1, duration=.1)
        self.assertEqual(self.controller.last_command, "Sent to TrainingPeaks Virtual")

    async def test_brake_stays_down_while_held(self):
        self.shifter.supports.return_value = True
        stop = threading.Event()
        self.assertTrue(await self.controller.emit("a", "hold", "obc_brake", stop))
        self.shifter.hold.assert_awaited_once_with(0x1A, stop)

    async def test_refused_button_names_the_app(self):
        self.shifter.supports.return_value = False
        self.assertFalse(await self.controller.emit("a", "short", "obc_cruise"))
        self.assertEqual(self.controller.last_command, "Not available in TrainingPeaks Virtual")
        self.shifter.shift.assert_not_awaited()

    async def test_no_app_is_reported(self):
        self.shifter.supports.return_value = None
        self.shifter.shift.return_value = False
        self.assertFalse(await self.controller.emit("a", "short", "obc_cruise"))
        self.assertEqual(self.controller.last_command, "No riding app connected")


if __name__ == "__main__":
    unittest.main()
