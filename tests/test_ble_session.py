import asyncio
import copy
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from bleak.exc import BleakBluetoothNotAvailableError, BleakBluetoothNotAvailableReason

from swift_click.ble.controller import BATTERY_CHAR, DEFAULT, WRITE_CHAR, Controller, validate


def setUpModule():
    # Never read this computer's own settings: keep-awake may be on there.
    folder = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(folder.cleanup)
    config = patch("swift_click.ble.controller.CONFIG", Path(folder.name) / "controller.json")
    config.start()
    unittest.addModuleCleanup(config.stop)


def bluetooth_off(*_args, **_kwargs):
    raise BleakBluetoothNotAvailableError("Bluetooth radio is not powered on. Turn on Bluetooth and try again.",
                                          BleakBluetoothNotAvailableReason.POWERED_OFF)


class BluetoothOffTests(unittest.IsolatedAsyncioTestCase):
    async def test_the_search_says_so_in_words(self):
        controller = Controller(AsyncMock())
        with patch("swift_click.ble.controller.BleakScanner.discover", bluetooth_off):
            for scan in (controller.scan, controller.di2.scan):
                with self.assertRaises(RuntimeError) as raised:
                    await scan()
                self.assertEqual(str(raised.exception), "Bluetooth is off · turn it on")

    async def test_both_links_say_it_once_and_search_again_once_it_is_on(self):
        controller = Controller(AsyncMock())
        controller.config["address"] = controller.config["di2"]["address"] = "AA:BB:CC:DD:EE:FF"
        for link in (controller, controller.di2):
            tries = []

            async def search(selected, **_kwargs):
                tries.append(selected)
                if len(tries) < 4:
                    bluetooth_off()
                # On again, and some other device is heard.
                selected(types.SimpleNamespace(address="11:22:33:44:55:66"), types.SimpleNamespace(manufacturer_data={}))
                await asyncio.Event().wait()
            controller.events.clear()
            with patch("swift_click.ble.controller.BleakScanner.find_device_by_filter", search), \
                    patch("swift_click.ble.radio.RETRY_S", .001):
                link.start()
                while len(tries) < 3:
                    await asyncio.sleep(0)
                self.assertEqual((link.state, link.trouble), ("Bluetooth is off · turn it on",) * 2)
                while len(tries) < 4:
                    await asyncio.sleep(0)
                self.assertIsNone(link.trouble)
                await controller.stop()
            self.assertEqual([text.endswith("Bluetooth is off · turn it on") for text in controller.events], [True])


class SearchTests(unittest.IsolatedAsyncioTestCase):
    async def test_an_advertisement_without_the_zwift_data_is_not_an_unsupported_controller(self):
        controller = Controller(AsyncMock())
        controller.config.update(address="AA:BB:CC:DD:EE:FF", model="click_v2_right")
        device = types.SimpleNamespace(address="AA:BB:CC:DD:EE:FF")
        linked = asyncio.Event()

        async def search(selected, **_kwargs):
            # Windows can hand over the first half of an advertisement on its own.
            for data in ({}, {2378: b""}, {2378: bytes([10])}):
                if selected(device, types.SimpleNamespace(manufacturer_data=data)):
                    return device

        class Link:
            def __init__(self, *_args, **_kwargs):
                linked.set()

            async def __aenter__(self):
                await asyncio.Event().wait()

            async def __aexit__(self, *_exc):
                return False
        with patch("swift_click.ble.controller.BleakScanner.find_device_by_filter", search), \
                patch("swift_click.ble.controller.BleakClient", Link):
            controller.start()
            try:
                await asyncio.wait_for(linked.wait(), .3)
            except TimeoutError:
                pass
            await controller.stop()
        self.assertEqual([text for text in controller.events if "Unsupported" in text], [])
        self.assertTrue(linked.is_set())


class BleSessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_input_received_while_waiting_for_gatt_cancels_reboot(self):
        controller = Controller(AsyncMock())
        controller.last_button_at = time.monotonic() - 46
        client = AsyncMock()
        await controller.gatt_lock.acquire()
        task = asyncio.create_task(controller.recover_before_sleep(client, .001))
        await asyncio.sleep(.01)
        controller.last_button_at = time.monotonic()
        controller.gatt_lock.release()
        await asyncio.sleep(.01)
        client.write_gatt_char.assert_not_awaited()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    async def test_idle_recovery_reboots_and_finishes_for_fresh_subscription(self):
        controller = Controller(AsyncMock())
        controller.last_button_at = time.monotonic() - 46
        client = AsyncMock()
        await asyncio.wait_for(controller.recover_before_sleep(client, .001), .6)
        client.write_gatt_char.assert_awaited_once_with(WRITE_CHAR, b'\x18', response=False)
        self.assertTrue(controller.refreshing)
        self.assertFalse(controller.connected)

    async def test_held_button_and_recent_input_defer_reboot(self):
        controller = Controller(AsyncMock())
        controller.last_button_at = time.monotonic() - 100
        controller.router.held['a'] = {}
        client = AsyncMock()
        task = asyncio.create_task(controller.recover_before_sleep(client, .001))
        await asyncio.sleep(.015)
        client.write_gatt_char.assert_not_awaited()
        controller.router.held.clear()
        controller.last_button_at = time.monotonic()
        await asyncio.sleep(.015)
        client.write_gatt_char.assert_not_awaited()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    async def test_idle_recovery_waits_for_a_running_action(self):
        import threading
        controller = Controller(AsyncMock())
        controller.last_button_at = time.monotonic() - 100
        running = threading.Event()
        controller.router.stops.add(running)  # e.g. a routine still waiting between steps
        self.assertFalse(controller.idle_recovery_due(time.monotonic()))
        controller.router.stops.discard(running)
        self.assertTrue(controller.idle_recovery_due(time.monotonic()))

    async def test_idle_recovery_can_be_disabled_in_saved_config(self):
        controller = Controller(AsyncMock())
        controller.config['idle_recovery_s'] = 0
        controller.last_button_at = time.monotonic() - 1000
        self.assertFalse(controller.idle_recovery_due(time.monotonic()))

    async def test_old_profile_gets_idle_recovery_and_invalid_delays_are_rejected(self):
        config = copy.deepcopy(DEFAULT)
        del config['idle_recovery_s']
        self.assertEqual(validate(config)['idle_recovery_s'], 45)
        for value in (1, 60, -1, True, '45'):
            config['idle_recovery_s'] = value
            with self.assertRaises(ValueError):
                validate(config)

    async def test_health_check_works_while_action_delivery_is_blocked(self):
        controller = Controller(AsyncMock())
        blocked = asyncio.Event()
        controller.receive = blocked.wait
        original = controller.check_connection
        controller.check_connection = lambda client: original(client, interval=.01)
        client = AsyncMock()
        client.read_gatt_char.return_value = b"\x50"
        disconnected = asyncio.Event()
        session = asyncio.create_task(controller.session(client, disconnected))
        for _ in range(30):
            if client.read_gatt_char.await_count >= 2:
                break
            await asyncio.sleep(.01)
        self.assertGreaterEqual(client.read_gatt_char.await_count, 2)
        client.read_gatt_char.assert_awaited_with(BATTERY_CHAR)
        disconnected.set()
        await asyncio.wait_for(session, .2)
        count = client.read_gatt_char.await_count
        await asyncio.sleep(.03)
        self.assertEqual(client.read_gatt_char.await_count, count)

    async def test_failed_health_check_ends_session_for_reconnection(self):
        controller = Controller(AsyncMock())
        original = controller.check_connection
        controller.check_connection = lambda client: original(client, interval=.001)
        client = AsyncMock()
        client.read_gatt_char.return_value = b"\x50"
        client.read_gatt_char.side_effect = ConnectionError("lost")
        with self.assertRaises(ConnectionError):
            await asyncio.wait_for(controller.session(client, asyncio.Event()), .2)

    async def test_cancelling_session_stops_writes(self):
        controller = Controller(AsyncMock())
        client = AsyncMock()
        client.read_gatt_char.return_value = b"\x50"
        session = asyncio.create_task(controller.session(client, asyncio.Event()))
        await asyncio.sleep(.01)
        session.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await session
        client.read_gatt_char.assert_not_awaited()
