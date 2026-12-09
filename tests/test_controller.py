import asyncio
import copy
import unittest

from swift_click.ble.controller import DEFAULT, PressRouter, decode_buttons, validate
from swift_click.mywhoosh.server import Shifter


class DecoderTests(unittest.TestCase):
    def test_left_pod_masks_are_not_right_buttons(self):
        # Real left Click V2 packets (up, right, down, left, minus) press nothing
        # on the right pod: the left pod is not supported.
        for payload in ("23 08 fd ff ff ff 0f", "23 08 fb ff ff ff 0f", "23 08 f7 ff ff ff 0f",
                        "23 08 fe ff ff ff 0f", "23 08 ff fd ff ff 0f", "23 08 ff ff ff ff 0f"):
            self.assertEqual(decode_buttons(bytes.fromhex(payload)), set())

    def test_truncated_packet_is_rejected(self):
        with self.assertRaises(ValueError):
            decode_buttons(bytes.fromhex("23 08 ff"))
        self.assertIsNone(decode_buttons(bytes.fromhex("19 10 64")))

    def test_right_controller_varint_masks(self):
        for bit, key in [(4, "a"), (5, "b"), (6, "y"), (7, "z"), (12, "plus")]:
            value = 0xffffffff ^ (1 << bit)
            packet = bytearray([0x23, 0x08])
            while value > 127:
                packet.append((value & 127) | 128)
                value >>= 7
            packet.append(value)
            self.assertEqual(decode_buttons(packet, "click_v2_right"), {key})

    def test_config_rejects_unknown_action(self):
        config = copy.deepcopy(DEFAULT)
        config["buttons"]["y"]["short"] = "invalid"
        with self.assertRaises(ValueError):
            validate(config)

    def test_all_actions_start_empty(self):
        # Five Click V2 buttons plus the Click V1 minus, then the Di2 switches and D-Fly channels.
        from swift_click.core.settings import DI2_KEYS
        self.assertEqual(set(DEFAULT["buttons"]),{"a","b","y","z","plus","minus",*DI2_KEYS})
        self.assertEqual(len(DI2_KEYS),12)
        self.assertTrue(all(value == "none" for mapping in DEFAULT["buttons"].values() for value in mapping.values()))


class ClickV1Tests(unittest.TestCase):
    # ClickKeyPadStatus: field 1 plus, field 2 minus, ON = 0 pressed, OFF = 1.
    def test_explicit_button_states(self):
        for payload, expected in [("37 08 01 10 01", set()),
                                  ("37 08 00 10 01", {"plus"}),
                                  ("37 08 01 10 00", {"minus"}),
                                  ("37 08 00 10 00", {"plus", "minus"})]:
            self.assertEqual(decode_buttons(bytes.fromhex(payload), "click_v1"), expected)

    def test_omitted_field_keeps_protobuf_default_on(self):
        # Proto3 omits default values: only the released button is written.
        self.assertEqual(decode_buttons(bytes.fromhex("37 10 01"), "click_v1"), {"plus"})
        self.assertEqual(decode_buttons(bytes.fromhex("37 08 01"), "click_v1"), {"minus"})

    def test_v1_packets_ignored_for_click_v2(self):
        self.assertIsNone(decode_buttons(bytes.fromhex("37 08 01 10 01"), "click_v2_right"))
        self.assertIsNone(decode_buttons(bytes.fromhex("19 10 64"), "click_v1"))
        with self.assertRaises(ValueError):
            decode_buttons(bytes.fromhex("37 08"), "click_v1")

    def test_schema_5_gains_minus_and_keeps_assignments(self):
        old = copy.deepcopy(DEFAULT)
        old["schema"] = 5
        old.pop("model")
        del old["buttons"]["minus"], old["enabled"]["minus"]
        old["buttons"]["plus"]["short"] = "shift_up"
        config = validate(old)
        self.assertEqual(config["model"], "click_v2_right")
        self.assertEqual(config["buttons"]["plus"]["short"], "shift_up")
        self.assertEqual(config["buttons"]["minus"], DEFAULT["buttons"]["minus"])
        self.assertEqual(config["enabled"]["minus"], DEFAULT["enabled"]["minus"])

    def test_unknown_model_rejected(self):
        with self.assertRaises(ValueError):
            validate(dict(copy.deepcopy(DEFAULT), model="click_v2_left"))

    def test_scan_lists_click_v1_and_right_v2_only(self):
        import types
        from unittest import mock

        from swift_click.ble import controller as module
        def entry(address, kind):
            return (types.SimpleNamespace(address=address, name="Zwift Click"),
                    types.SimpleNamespace(local_name=None, manufacturer_data={2378: bytes([kind, 1])}))
        found = {a: entry(a, k) for a, k in (("V1", 0x09), ("R", 0x0A), ("L", 0x0B), ("RIDE", 0x07))}
        async def discover(**_):
            return found
        ctrl = module.Controller.__new__(module.Controller)
        ctrl.config = copy.deepcopy(DEFAULT)
        with mock.patch.object(module.BleakScanner, "discover", discover):
            results = asyncio.run(ctrl.scan())
            self.assertEqual({r["address"]: r["model"] for r in results}, {"V1": "click_v1", "R": "click_v2_right"})
            self.assertTrue(ctrl.left_pod_seen)
            for preferred, expected in (("click_v1", {"V1"}), ("click_v2_right", {"R"})):
                ctrl.config["preferred_model"] = preferred
                self.assertEqual({r["address"] for r in asyncio.run(ctrl.scan())}, expected)

    def test_preferred_model_defaults_and_validation(self):
        old = copy.deepcopy(DEFAULT)
        old.pop("preferred_model")
        self.assertEqual(validate(old)["preferred_model"], "auto")
        with self.assertRaises(ValueError):
            validate(dict(copy.deepcopy(DEFAULT), preferred_model="click_v2_left"))


class PressTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.events = []
        async def emit(key,kind,binding,stop):
            if not stop.is_set():
                self.events.append((key,kind,binding))
            return True
        self.config = copy.deepcopy(DEFAULT)
        self.config["buttons"]["y"] = {"short":"shift_up","double":"media_next","long":"mouse_click","hold":"volume_up"}
        self.config["enabled"]["y"].update(long=True,hold=True)
        self.now = 0.
        self.router = PressRouter(emit,self.config,clock=lambda:self.now)

    async def asyncTearDown(self):
        self.router.reset()
        await asyncio.sleep(0)

    async def release_at(self, duration):
        await self.router.update({"y"})
        await self.router.update({"y"})
        self.now += duration
        await self.router.update(set())
        await asyncio.sleep(0)

    async def test_short_and_exact_long_threshold(self):
        await self.release_at(.649)
        await self.release_at(.650)
        self.assertEqual(self.events,[("y","short","shift_up"),("y","long","mouse_click")])

    async def test_hold_threshold_never_triggers_mouse_or_short(self):
        await self.release_at(1.5)
        self.assertEqual(self.events,[("y","hold","volume_up")])

    async def test_long_without_hold_is_delivered_only_on_release(self):
        self.config["buttons"]["y"]["hold"] = "none"
        self.config["enabled"]["y"]["hold"] = False
        await self.router.update({"y"})
        self.now = 8
        await asyncio.sleep(0)
        self.assertEqual(self.events,[])
        await self.router.update(set())
        await asyncio.sleep(0)
        self.assertEqual(self.events,[("y","long","mouse_click")])

    async def test_press_keeps_a_copy_of_mapping(self):
        await self.router.update({"y"})
        self.config["buttons"]["y"]["short"] = "mouse_click"
        self.now = .1
        await self.router.update(set())
        await asyncio.sleep(0)
        self.assertEqual(self.events,[("y","short","shift_up")])

    async def test_disconnect_discards_queued_click(self):
        await self.router.update({"y"})
        self.now = .1
        await self.router.update(set())
        self.router.reset()
        await asyncio.sleep(0)
        self.assertEqual(self.events,[])

    async def test_twenty_short_inputs_are_preserved(self):
        for _ in range(20):
            await self.release_at(.01)
        self.assertEqual(len(self.events),20)

    async def test_repeat_stops_on_release_and_error(self):
        self.router.hold_s = .01
        await self.router.update({"y"})
        async with asyncio.timeout(1):
            while len(self.events) < 2:
                await asyncio.sleep(.01)
        self.assertEqual(self.events,[("y","hold","volume_up")]*2)
        await self.router.update(set())
        await asyncio.sleep(.18)
        self.assertEqual(len(self.events),2)
        self.events.clear()
        async def fail(*args):
            self.events.append("error")
            return False
        self.router.emit = fail
        await self.router.update({"y"})
        await asyncio.sleep(.18)
        self.assertEqual(self.events,["error"])


class AppInformationTests(unittest.IsolatedAsyncioTestCase):
    async def test_fragmented_mywhoosh_capabilities_and_disconnect(self):
        shifter = Shifter()
        server = await asyncio.start_server(shifter.client, "127.0.0.1", 0)
        async with server:
            port = server.sockets[0].getsockname()[1]
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            self.assertEqual(await reader.readexactly(3), b"\x02\xff\x01")
            packet = b"\x04\x01\x08mywhoosh\x055.7.0\x04\x01\x14\x15\x16"
            for part in (packet[:4], packet[4:11], packet[11:]):
                writer.write(part)
                await writer.drain()
                await asyncio.sleep(.01)
            self.assertTrue(shifter.supports(0x16))
            self.assertFalse(shifter.supports(0x33))
            self.assertFalse(shifter.supports(0x35))
            self.assertTrue(await shifter.shift(1))
            self.assertEqual(await reader.readexactly(6), bytes.fromhex("01 01 01 01 01 00"))
            # Buttons MyWhoosh did not announce are never sent.
            self.assertFalse(await shifter.shift(3, state=13, duration=.05))
            self.assertTrue(await shifter.shift(0x15, state=13, duration=.05))
            self.assertEqual(await reader.readexactly(6), bytes.fromhex("01 15 0d 01 15 00"))
            self.assertTrue(await shifter.shift(0x16, duration=0))
            self.assertEqual(await reader.readexactly(6), bytes.fromhex("01 16 01 01 16 00"))
            held = asyncio.create_task(shifter.shift(0x14, duration=2))
            self.assertEqual(await reader.readexactly(3), bytes.fromhex("01 14 01"))
            held.cancel()
            await asyncio.gather(held, return_exceptions=True)
            self.assertEqual(await reader.readexactly(3), bytes.fromhex("01 14 00"))
            writer.close()
            await writer.wait_closed()
            for _ in range(20):
                if not shifter.clients:
                    break
                await asyncio.sleep(.01)
            self.assertEqual(shifter.app_info, {})
            self.assertIsNone(shifter.supports(0x16))

    async def test_failed_transmission_is_not_reported_as_success(self):
        class FailedWriter:
            def write(self, data):
                raise OSError("disconnected")
            def close(self):
                pass
        writer = FailedWriter()
        shifter = Shifter()
        shifter.clients.add(writer)
        shifter.app_info[writer] = {"id": "mywhoosh", "version": "test", "buttons": []}
        self.assertFalse(await shifter.shift(1))
        self.assertEqual(shifter.clients, set())
        self.assertEqual(shifter.app_info, {})


if __name__ == "__main__":
    unittest.main()
