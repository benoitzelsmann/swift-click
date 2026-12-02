import asyncio
import copy
import time
import unittest
from unittest.mock import AsyncMock

from swift_click.ble.controller import BATTERY_CHAR, DEFAULT, WRITE_CHAR, Controller, validate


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
