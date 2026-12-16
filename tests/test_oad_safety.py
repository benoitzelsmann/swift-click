import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from swift_click.ble.controller import Controller
from tools.oad_session import open_session
from swift_click.ble.oad import CONTROL, HEADER, IDENTIFY
from swift_click.ble.oad import cancel_session


class OadSafetyTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.enterContext(patch("swift_click.ble.controller.CONFIG", Path(directory.name) / "controller.json"))

    async def test_restart_remembers_possible_oad_until_confirmed_cancel(self):
        original = Controller(AsyncMock())
        config = dict(original.config, address="01:02")
        original.save(config)
        original.mark_oad_pending()
        reopened = Controller(AsyncMock())
        self.assertTrue(reopened.oad_pending)
        with patch("swift_click.ble.controller.BleakScanner.find_device_by_filter", new=AsyncMock(return_value=None)):
            await reopened.stop()
        self.assertTrue(reopened.oad_marker().exists())
        self.assertIn("not confirmed", reopened.events[0])
        reopened.clear_oad_pending()
        self.assertFalse(Controller(AsyncMock()).oad_pending)

    async def test_desktop_default_does_not_start_maintenance(self):
        controller = Controller(AsyncMock())
        controller.firmware = "1.2.0"
        peer = AsyncMock()
        await controller.prepare_maintenance(peer)
        self.assertEqual(peer.mock_calls, [])

    async def test_default_performs_no_bluetooth_operation(self):
        client = AsyncMock()
        with self.assertRaises(PermissionError):
            await open_session(client)
        self.assertEqual(client.mock_calls, [])

    async def test_other_firmware_is_rejected_before_subscribing_or_writing(self):
        client = AsyncMock()
        client.read_gatt_char.return_value = b'1.3.0'
        with self.assertRaises(ValueError):
            await open_session(client, allow_secondary_slot_erase=True)
        client.start_notify.assert_not_awaited()
        client.write_gatt_char.assert_not_awaited()

    async def test_rejected_identity_does_not_start_oad(self):
        client, writes = self.client(identify_status=b'\x0c')
        with self.assertRaises(ValueError):
            await open_session(client, allow_secondary_slot_erase=True)
        self.assertEqual(writes, [(CONTROL, b'\x01'), (IDENTIFY, HEADER)])

    async def test_success_is_one_session_without_firmware_blocks_or_retry(self):
        client, writes = self.client()
        await open_session(client, allow_secondary_slot_erase=True)
        self.assertEqual(writes, [(CONTROL, b'\x01'), (IDENTIFY, HEADER), (CONTROL, b'\x03')])
        self.assertEqual(client.stop_notify.await_count, 2)

    async def test_truncated_block_request_is_not_accepted_as_success(self):
        client, writes = self.client(start_reply=b'\x12\x00')
        with self.assertRaises(ValueError):
            await open_session(client, allow_secondary_slot_erase=True)
        self.assertEqual(len(writes), 3)

    async def test_failed_start_status_does_not_retry(self):
        client, writes = self.client(start_reply=b'\x12\x02\x00\x00\x00\x00')
        with self.assertRaises(ValueError):
            await open_session(client, allow_secondary_slot_erase=True)
        self.assertEqual(len(writes), 3)

    async def test_cancel_checks_acknowledgement_and_releases_subscription(self):
        for reply in (bytes([5, 5]), bytes([5, 0]), bytes([5, 2]), bytes([255]), b""):
            client, writes = self.client(identify_status=reply)
            if reply in (bytes([5, 0]), bytes([5, 5])):
                await cancel_session(client)
            else:
                with self.assertRaises((ValueError, TimeoutError)):
                    await cancel_session(client, timeout=.05)
            self.assertEqual(writes, [(CONTROL, bytes([5]))])
            client.stop_notify.assert_awaited_once_with(CONTROL)

    async def test_controller_stop_cancels_open_session_before_ble_disconnect(self):
        link = MagicMock()
        exit_writes = []
        async def disconnected(*args):
            exit_writes.extend(writes)
        link.__aexit__ = AsyncMock(side_effect=disconnected)
        controller = Controller(AsyncMock())
        controller.set_maintenance(True)
        controller.config["address"] = "01:02"
        ready = asyncio.Event()
        async def session(*_):
            ready.set()
            await asyncio.Future()
        controller.session = session
        async def scan(predicate, timeout):
            device = MagicMock(address="01:02")
            self.assertTrue(predicate(device, MagicMock(manufacturer_data={2378: bytes([10])})))
            return device
        with patch("swift_click.ble.controller.BleakScanner.find_device_by_filter", side_effect=scan), patch("swift_click.ble.controller.BleakClient", return_value=link):
            client, writes = self.client(identify_status=bytes([0]))
            original_write = client.write_gatt_char.side_effect
            async def write_control(uuid, data, **kwargs):
                if data == b"RideOn":
                    return
                if data == bytes([5]):
                    writes.append((uuid, data))
                    client.start_notify.await_args.args[1](None, bytes([5, 0]))
                    return
                await original_write(uuid, data, **kwargs)
            client.write_gatt_char.side_effect = write_control
            link.__aenter__.return_value = client
            controller.start()
            await asyncio.wait_for(ready.wait(), 2)
            await controller.stop()
        self.assertEqual(exit_writes, [(CONTROL, bytes([1])), (IDENTIFY, HEADER),
                                       (CONTROL, bytes([3])), (CONTROL, bytes([5]))])
        self.assertFalse(controller.oad_pending)

    async def test_reconnect_closes_the_session_then_opens_a_new_one(self):
        from tools.simulated_endurance import Peer
        client = Peer()
        controller = Controller(AsyncMock())
        controller.set_maintenance(True)
        controller.config["address"] = "simulated"
        controller.firmware = "1.2.0"
        await controller.prepare_maintenance(client)
        self.assertTrue(controller.monitor_oad)
        # A reconnection cancels the session it may have left, then opens a new one.
        await controller.prepare_maintenance(client)
        self.assertEqual([data for _, data in client.writes],
                         [bytes([1]), HEADER, bytes([3]), bytes([5]), bytes([1]), HEADER, bytes([3])])
        self.assertTrue(controller.monitor_oad)
        controller.last_button_at -= 100
        self.assertFalse(controller.idle_recovery_due(controller.last_button_at + 100))

    async def test_a_new_connect_may_open_one_new_session(self):
        from tools.simulated_endurance import Peer
        client = Peer()
        controller = Controller(AsyncMock())
        controller.set_maintenance(True)
        controller.config["address"] = "simulated"
        controller.firmware = "1.2.0"
        await controller.prepare_maintenance(client)
        controller.clear_oad_pending()
        async def idle():
            return None
        controller.run = idle
        controller.start()
        await controller.task
        await controller.prepare_maintenance(client)
        self.assertEqual([data for _, data in client.writes].count(HEADER), 2)

    async def test_failed_opening_leaves_preventive_reconnection_on(self):
        controller = Controller(AsyncMock())
        controller.set_maintenance(True)
        controller.firmware = "1.2.0"
        with patch("swift_click.ble.controller.open_session", new=AsyncMock(side_effect=TimeoutError)):
            await controller.prepare_maintenance(AsyncMock())
        self.assertFalse(controller.monitor_oad)
        self.assertEqual(controller.oad_status, "Keep awake not confirmed")
        controller.last_button_at -= 100
        self.assertTrue(controller.idle_recovery_due(controller.last_button_at + 100))
        # The next link tries again.
        with patch("swift_click.ble.controller.open_session", new=AsyncMock()) as again:
            await controller.prepare_maintenance(AsyncMock())
        again.assert_awaited_once()

    async def test_ended_session_is_renewed_every_three_minutes(self):
        import time

        from swift_click.ble.controller import KEEP_AWAKE_ENDED
        from tools.simulated_endurance import Peer
        client = Peer()
        controller = Controller(AsyncMock())
        controller.set_maintenance(True)
        controller.firmware = "1.2.0"
        await controller.prepare_maintenance(client)
        controller.last_button_at = time.monotonic() - 100
        # While the session is active it replaces the preventive reboot.
        self.assertFalse(controller.idle_recovery_due(time.monotonic()))
        for result in (0, 6, 2, 255):
            with patch("swift_click.ble.controller.image_status", new=AsyncMock(return_value=result)):
                await controller.inspect_maintenance(client)
        with patch("swift_click.ble.controller.image_status", new=AsyncMock(side_effect=TimeoutError)):
            await controller.inspect_maintenance(client)
        self.assertTrue(controller.monitor_oad)
        with patch("swift_click.ble.controller.image_status", new=AsyncMock(return_value=5)):
            # Ended soon after opening: keep checking, no new session yet.
            await controller.inspect_maintenance(client)
            self.assertEqual(len(client.writes), 3)
            self.assertTrue(controller.monitor_oad)
            self.assertEqual(controller.oad_status, "Keep awake active")
            # Three minutes on, a new session is opened.
            controller.oad_started_at = time.monotonic() - 1000
            await controller.inspect_maintenance(client)
            self.assertEqual([data for _, data in client.writes].count(HEADER), 2)
            self.assertTrue(controller.monitor_oad)
            self.assertFalse(controller.idle_recovery_due(time.monotonic()))
            # A renewal that fails hands over to preventive reconnection.
            controller.oad_started_at = time.monotonic() - 1000
            with patch("swift_click.ble.controller.open_session", new=AsyncMock(side_effect=TimeoutError)):
                await controller.inspect_maintenance(client)
        self.assertFalse(controller.monitor_oad)
        self.assertEqual(controller.oad_status, KEEP_AWAKE_ENDED)
        self.assertTrue(controller.idle_recovery_due(time.monotonic()))

    async def test_switch_applies_on_the_live_link(self):
        from tools.simulated_endurance import Peer
        client = Peer()
        controller = Controller(AsyncMock())
        controller.config["address"] = "simulated"
        controller.firmware = "1.2.0"
        controller.maintenance_change = asyncio.Event()
        worker = asyncio.create_task(controller.apply_maintenance_changes(client))
        async def settled(condition):
            for _ in range(200):
                if condition():
                    return
                await asyncio.sleep(.01)
            self.fail("change not applied")
        try:
            controller.set_maintenance(True)
            await settled(lambda: controller.monitor_oad)
            self.assertEqual(controller.oad_status, "Keep awake active")
            controller.set_maintenance(False)
            await settled(lambda: not controller.oad_pending)
            self.assertFalse(controller.monitor_oad)
            # Switching on again opens a new session on the same link.
            controller.set_maintenance(True)
            await settled(lambda: controller.monitor_oad)
            self.assertEqual([data for _, data in client.writes],
                             [bytes([1]), HEADER, bytes([3]), bytes([5]), bytes([1]), HEADER, bytes([3])])
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)

    async def test_start_is_refused_while_stop_finishes_the_keep_awake_exit(self):
        controller = Controller(AsyncMock())
        controller.config["address"] = "01:02"
        async with controller.shutdown_lock:
            with self.assertRaisesRegex(ValueError, "Still disconnecting"):
                controller.start()
        self.assertIsNone(controller.task)

    @staticmethod
    def client(identify_status=b'\x00', start_reply=b'\x12\x00\x00\x00\x00\x00'):
        client = AsyncMock()
        client.read_gatt_char.return_value = b'1.2.0'
        callbacks, writes = {}, []
        async def subscribe(uuid, callback):
            callbacks[uuid] = callback
        async def write(uuid, payload, **kwargs):
            writes.append((uuid, payload))
            reply = (b'\x01\xf0\x00' if payload == b'\x01' else start_reply if payload == b'\x03' else identify_status)
            callbacks[uuid](None, reply)
        client.start_notify.side_effect = subscribe
        client.write_gatt_char.side_effect = write
        return client, writes
