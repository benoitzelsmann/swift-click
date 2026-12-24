"""A failed link, a failed shutdown or a crash must leave a usable, closable application."""
import asyncio
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from swift_click import app
from swift_click.app import MainWindow


class ResilienceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.data_patch = patch.dict(os.environ, {"SWIFT_CLICK_DATA_DIR": self.temp.name})
        self.data_patch.start()
        self.config_patch = patch("swift_click.ble.controller.CONFIG", Path(self.temp.name) / "controller.json")
        self.config_patch.start()
        self.window = MainWindow(auto_start=False)
        self.window.timer.stop()
        self.window.link_timer.stop()
        self.window.show()
        self.qt.processEvents()

    def tearDown(self):
        self.window.closing = True
        if self.window.tray:
            self.window.tray.hide()
        self.window.hide()
        self.window.deleteLater()
        self.qt.processEvents()
        self.config_patch.stop()
        self.data_patch.stop()
        self.temp.cleanup()

    def failed_service(self, error):
        task = Mock()
        task.cancelled.return_value = False
        task.exception.return_value = error
        return task

    def test_failed_start_reports_the_cause_and_is_retried_less_and_less_often(self):
        window = self.window

        async def scenario():
            window.link_requested = True
            with patch.object(window, "launch") as launch:
                window.service_finished(self.failed_service(OSError("network unreachable")))
                self.assertIn("network unreachable", window.messages[-1])
                self.assertNotIn("other running instance", window.messages[-1])
                first_wait = window.link_retry_at - time.monotonic()
                window.poll_link()
                launch.assert_not_called()  # Still inside the waiting period.
                window.service_finished(self.failed_service(OSError("network unreachable")))
                self.assertGreater(window.link_retry_at - time.monotonic(), first_wait)
                for _ in range(10):
                    window.service_finished(self.failed_service(OSError("network unreachable")))
                # (t + 60) - t can exceed 60 by a rounding step when the coarse Windows clock has not moved.
                self.assertLessEqual(round(window.link_retry_at - time.monotonic(), 6), 60)
                window.link_retry_at = 0
                window.poll_link()
                launch.assert_called_once()
                launch.call_args.args[0].close()

        asyncio.run(scenario())

    def test_status_panel_is_off_unless_requested(self):
        window = self.window
        window.network.clear()
        window.network.addItem("test", "127.0.0.1")

        async def start(arguments):
            with patch("swift_click.app.run_server", new=AsyncMock()) as server, patch.object(sys, "argv", arguments):
                window.service_task = None
                await window.start_link()
                await window.service_task
                return server.call_args.args[0]

        self.assertIsNone(asyncio.run(start(["SwiftClick"])).web_port)
        self.assertEqual(asyncio.run(start(["SwiftClick", "--panel"])).web_port, 8765)

    def close_with(self, stop):
        window = self.window

        async def close():
            stopping = patch.object(window.controller, "stop", new=stop)
            with stopping, patch("swift_click.app.QApplication") as qt, self.assertLogs("swift_click.ui", "ERROR"):
                window.close()
                await asyncio.gather(*window.jobs)
                qt.instance.return_value.quit.assert_called_once()

        asyncio.run(close())
        self.assertTrue(window.shutdown_complete)

    def test_shutdown_quits_even_when_disconnecting_fails(self):
        self.close_with(AsyncMock(side_effect=RuntimeError("radio gone")))

    def test_shutdown_quits_even_when_disconnecting_never_finishes(self):
        async def hang():
            await asyncio.sleep(60)

        with patch("swift_click.app.SHUTDOWN_TIMEOUT", .05):
            self.close_with(AsyncMock(side_effect=hang))

    def test_timer_refreshes_at_once_on_change_and_once_a_second_otherwise(self):
        window = self.window
        window.tick()  # the first tick settles the capture state (the defaults assign "last 30 seconds")
        window.refresh()
        with patch("swift_click.app.refresh_ui") as refresh, patch("swift_click.app.apply_widgets"):
            window.tick()
            refresh.assert_not_called()
            window.controller.state = "Button input"
            window.tick()
            refresh.assert_called_once()
            refresh.reset_mock()
            window.tick()
            refresh.assert_not_called()
            window.refreshed_at -= 2
            window.tick()
            refresh.assert_called_once()

    def test_the_cards_say_that_bluetooth_is_off(self):
        window = self.window
        config = dict(window.controller.config, devices="both")
        window.controller.save(config)
        for link, details in ((window.controller, window.ble_details), (window.controller.di2, window.di2_details)):
            link.trouble = "Bluetooth is off · turn it on"
            window.refresh()
            self.assertEqual(details.text(), "Bluetooth is off · turn it on")
            self.assertTrue(details.isVisibleTo(window))
            window.change_language("fr")
            self.assertEqual(details.text(), "Bluetooth désactivé · activez-le")
            window.change_language("en")
            link.trouble = None
            window.refresh()
            self.assertEqual(details.text(), "")

    def test_the_chosen_adapter_survives_a_refresh(self):
        from types import SimpleNamespace as Adapter
        window = self.window
        wifi, vpn = (Adapter(nice_name=name, ips=[Adapter(ip=ip)])
                     for name, ip in (("Wi-Fi", "192.168.1.20"), ("VPN", "10.8.0.2")))
        with patch("swift_click.app.local_ip", return_value="10.8.0.2"), \
                patch("swift_click.app.ifaddr.get_adapters", return_value=[wifi, vpn]) as adapters:
            window.network.clear()
            window.load_networks()
            self.assertEqual(window.network.currentData(), "10.8.0.2")
            window.network.setCurrentIndex(window.network.findData("192.168.1.20"))
            window.load_networks()
            self.assertEqual(window.network.currentData(), "192.168.1.20")
            adapters.return_value = [vpn]
            window.load_networks()
            self.assertEqual(window.network.currentData(), "10.8.0.2")

    def test_a_new_click_v1_shifts_up_and_down_at_once(self):
        window = self.window
        found = AsyncMock(return_value=[{"address": "E0:11:22:33:44:55", "model": "click_v1"}])
        with patch.object(window.controller, "scan", found), patch.object(window.controller, "start"):
            asyncio.run(window.connect_ble())
        self.assertEqual((window.bindings["plus", "short"].action, window.bindings["minus", "short"].action),
                         ("shift_up", "shift_down"))
        # The page shows what is saved: the next change on it does not bring the old + back.
        self.assertTrue(window.save_bindings())
        self.assertEqual(window.controller.config["buttons"]["plus"]["short"], "shift_up")

    def test_a_click_v1_saved_without_a_gear_up_is_repaired_at_the_next_start(self):
        from swift_click.ui.profiles_view import ensure_profiles
        window = self.window
        window.controller.save(dict(window.controller.config, model="click_v1"))
        ensure_profiles(window)
        # Chosen by hand, never connected: nothing to repair yet.
        self.assertEqual(window.controller.config["buttons"]["plus"]["short"], "media_play_pause")
        window.controller.save(dict(window.controller.config, address="E0:11:22:33:44:55"))
        ensure_profiles(window)
        self.assertEqual(window.controller.config["buttons"]["plus"]["short"], "shift_up")

    def test_the_link_waits_for_its_network_rather_than_take_a_virtual_adapter(self):
        from types import SimpleNamespace as Adapter
        window = self.window
        wsl, wifi, moved = (Adapter(nice_name=name, ips=[Adapter(ip=ip)]) for name, ip in (
            ("WSL", "172.28.160.1"), ("Wi-Fi", "192.168.1.20"), ("Wi-Fi", "10.0.0.7")))
        served = []

        async def server(args, ready, **_):
            served.append(args.ip)
            ready(window.shifter, window.controller)
            await asyncio.Event().wait()

        async def scenario():
            window.load_networks()
            await window.start_link()
            # The Wi-Fi drops, comes back, drops again, then comes back with another address.
            for adapters.return_value, route.return_value in (
                    ([wsl], "127.0.0.1"), ([wsl], "127.0.0.1"), ([wsl, wifi], "192.168.1.20"),
                    ([wsl], "127.0.0.1"), ([wsl, moved], "10.0.0.7"), ([wsl, moved], "10.0.0.7")):
                await asyncio.sleep(0)
                window.load_networks()  # Refresh networks, pressed meanwhile.
                window.poll_link()
                await asyncio.gather(*window.jobs)
            await asyncio.sleep(0)
            await window.stop_link()

        with patch("swift_click.app.local_ip", return_value="192.168.1.20") as route, \
                patch("swift_click.app.ifaddr.get_adapters", return_value=[wsl, wifi]) as adapters, \
                patch("swift_click.app.run_server", new=server):
            asyncio.run(scenario())
        self.assertEqual(served, ["192.168.1.20", "192.168.1.20", "10.0.0.7"])

    def test_stop_while_the_link_is_being_restored_is_kept(self):
        window = self.window

        async def scenario():
            async def stopping(**_):
                window.link_requested = False  # The rider pressed Stop meanwhile.
            window.link_requested = True
            with patch.object(window, "stop_link", new=stopping), \
                    patch.object(window, "start_link", new=AsyncMock()) as start:
                await window.recover_link()
                start.assert_not_called()
        asyncio.run(scenario())

    def test_a_second_start_speaks_the_language_chosen(self):
        self.window.preferences.setValue("ui/language", "fr")
        self.window.preferences.sync()
        self.addCleanup(app.set_language, "en")
        said = []
        with patch("swift_click.system.mouse_controls.configure_dpi"), patch("swift_click.app.sys.platform", "linux"), \
                patch("swift_click.app.RotatingFileHandler"), patch("swift_click.app.logging.basicConfig"), \
                patch("swift_click.app.install_crash_logging"), patch("swift_click.app.QGuiApplication"), \
                patch("swift_click.app.QApplication"), patch("swift_click.app.QLockFile") as lock, \
                patch("swift_click.app.show_message", side_effect=lambda *texts: said.append(app.tr(texts[2]))):
            lock.return_value.tryLock.return_value = False
            app.run()
        self.assertEqual(said, ["Swift Click est déjà ouvert. Retrouvez sa fenêtre ou son icône près de l’horloge."])

    def test_the_tray_icon_brings_the_window_forward(self):
        from PySide6.QtWidgets import QSystemTrayIcon
        with patch.object(QSystemTrayIcon, "isSystemTrayAvailable", return_value=True):
            window = MainWindow(auto_start=False)
        try:
            window.timer.stop()
            window.link_timer.stop()
            for show in (window.tray.contextMenu().actions()[0].trigger,
                         lambda: window.tray.activated.emit(QSystemTrayIcon.ActivationReason.DoubleClick)):
                for hide in (window.showMaximized, window.showMinimized):
                    window.showMaximized()
                    hide()
                    with patch.object(window, "raise_") as raised, patch.object(window, "activateWindow") as activated:
                        show()
                    self.assertTrue(window.isMaximized())
                    self.assertFalse(window.isMinimized())
                    raised.assert_called_once()
                    activated.assert_called_once()
        finally:
            window.closing = True
            window.tray.hide()
            window.hide()
            window.deleteLater()

    def test_unhandled_errors_reach_the_log(self):
        hooks = sys.excepthook, threading.excepthook
        try:
            app.install_crash_logging()
            with self.assertLogs("swift_click", "CRITICAL") as logs:
                sys.excepthook(ValueError, ValueError("main thread"), None)
                worker = threading.Thread(target=lambda: 1 / 0)
                worker.start()
                worker.join()
            self.assertEqual(len(logs.records), 2)
            self.assertIs(logs.records[1].exc_info[0], ZeroDivisionError)
        finally:
            sys.excepthook, threading.excepthook = hooks


if __name__ == "__main__":
    unittest.main()
