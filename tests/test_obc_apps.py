"""Every OpenBikeControl app over the network: announcements, several apps at once, Direct Connect."""
import asyncio
import struct
import unittest
from unittest.mock import patch

from swift_click.obc import direct_connect as dc
from swift_click.obc.apps import display_name, parse_app_info
from swift_click.obc.server import Shifter


def announcement(app_id, *buttons, version=b"1.0"):
    return bytes([4, 1, len(app_id)]) + app_id + bytes([len(version)]) + version + bytes([len(buttons), *buttons])


class AppInfoTests(unittest.TestCase):
    def test_complete_announcement(self):
        self.assertEqual(parse_app_info(announcement(b"MyWhoosh", 1, 2, 0x18, version=b"5.7.0")),
                         {"id": "mywhoosh", "version": "5.7.0", "buttons": [1, 2, 0x18]})

    def test_empty_button_list_means_every_button(self):
        self.assertEqual(parse_app_info(announcement(b"incyclist"))["buttons"], [])

    def test_invalid_announcements_are_refused(self):
        for data in (b"", b"\x04", announcement(b"a" * 33), announcement(b"app", 1, 2)[:-1],
                     b"\x05" + announcement(b"app")[1:], b"\x04\x02" + announcement(b"app")[2:],
                     announcement(b"\xff\xfe")):
            with self.subTest(data=data), self.assertRaises(ValueError):
                parse_app_info(data)

    def test_display_names(self):
        self.assertEqual(display_name("mywhoosh"), "MyWhoosh")
        self.assertEqual(display_name("some_trainer-app"), "Some Trainer App")
        self.assertEqual(display_name(""), "Direct Connect app")


class SeveralAppsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.shifter = Shifter()
        self.server = await asyncio.start_server(self.shifter.client, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]
        self.peers = []

    async def asyncTearDown(self):
        for _, writer in self.peers:
            writer.close()
        self.server.close()

    async def join(self, data):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        self.peers.append((reader, writer))
        self.assertEqual(await asyncio.wait_for(reader.readexactly(3), 2), b"\x02\xff\x01")
        writer.write(data)
        await writer.drain()
        count = len(self.peers)
        for _ in range(100):
            if len(self.shifter.app_clients()) >= count:
                break
            await asyncio.sleep(.01)
        return reader

    async def test_each_app_receives_only_the_buttons_it_accepts(self):
        # Two local sockets: tell them apart by port, as two devices would be by address.
        with patch.object(Shifter, "peer_host", staticmethod(lambda w: w.get_extra_info("peername")[1])):
            whoosh = await self.join(announcement(b"mywhoosh", 1, 2))
            other = await self.join(announcement(b"incyclist", 1, 0x33))
        self.assertEqual([a["name"] for a in self.shifter.connected_apps()], ["MyWhoosh", "Incyclist"])
        self.assertTrue(await self.shifter.shift(1, duration=0))
        self.assertEqual(await asyncio.wait_for(whoosh.readexactly(6), 2), bytes.fromhex("01 01 01 01 01 00"))
        self.assertEqual(await asyncio.wait_for(other.readexactly(6), 2), bytes.fromhex("01 01 01 01 01 00"))
        self.assertEqual(self.shifter.app_name(0x33), "Incyclist")
        self.assertTrue(await self.shifter.shift(0x33, duration=0))
        self.assertEqual(await asyncio.wait_for(other.readexactly(6), 2), bytes.fromhex("01 33 01 01 33 00"))
        with self.assertRaises(TimeoutError):
            await asyncio.wait_for(whoosh.readexactly(1), .2)
        self.assertIs(self.shifter.supports(0x40), False)
        self.assertEqual(self.shifter.capabilities(), [1, 2, 0x33])

    async def test_any_app_restarting_on_the_same_device_replaces_its_old_link(self):
        first = await self.join(announcement(b"incyclist", 1))
        await self.join(announcement(b"incyclist", 1))
        self.assertEqual(await asyncio.wait_for(first.read(), 2), b"")
        self.assertEqual(len(self.shifter.app_clients()), 1)

    async def test_two_different_apps_on_one_device_both_stay(self):
        await self.join(announcement(b"mywhoosh", 1))
        await self.join(announcement(b"incyclist", 1))
        self.assertEqual(len(self.shifter.app_clients()), 2)

    async def test_a_full_service_closes_unknown_apps_but_keeps_known_ones(self):
        await self.join(announcement(b"incyclist", 1))
        tool = await self.join(announcement(b"tools"))
        with patch("swift_click.obc.server.MAX_CLIENTS", 2):
            await self.join(announcement(b"mywhoosh", 1))
            self.assertEqual(await asyncio.wait_for(tool.read(), 2), b"")
        self.assertEqual(sorted(a["id"] for a in self.shifter.connected_apps()), ["incyclist", "mywhoosh"])

    def test_no_app_means_no_answer(self):
        shifter = Shifter()
        self.assertIsNone(shifter.supports(1))
        self.assertEqual(shifter.app_name(), "")


class DirectConnectTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.shifter = Shifter()
        self.server = await asyncio.start_server(lambda r, w: dc.serve(self.shifter, r, w), "127.0.0.1", 0)
        port = self.server.sockets[0].getsockname()[1]
        self.reader, self.writer = await asyncio.open_connection("127.0.0.1", port)
        self.sequence = 0

    async def asyncTearDown(self):
        self.writer.close()
        self.server.close()

    async def request(self, message, payload=b""):
        self.sequence += 1
        self.writer.write(dc.frame(message, self.sequence, payload))
        await self.writer.drain()
        return await self.response()

    async def response(self):
        header = await asyncio.wait_for(self.reader.readexactly(6), 2)
        version, message, sequence, code, length = struct.unpack(">BBBBH", header)
        self.assertEqual(version, 1)
        return message, sequence, code, await asyncio.wait_for(self.reader.readexactly(length), 2)

    async def enable(self):
        self.assertEqual(await self.request(dc.ENABLE_NOTIFICATIONS, dc.BUTTON_STATE + b"\x01"),
                         (dc.ENABLE_NOTIFICATIONS, self.sequence, 0, dc.BUTTON_STATE))
        # The first notification names no button: it only tells the app the controller is there.
        self.assertEqual(await self.response(), (dc.NOTIFICATION, 0, 0, dc.BUTTON_STATE + b"\x01"))

    async def test_discovery_lists_the_openbikecontrol_service(self):
        self.assertEqual(await self.request(dc.DISCOVER_SERVICES), (1, 1, 0, dc.SERVICE))
        message, sequence, code, body = await self.request(dc.DISCOVER_CHARACTERISTICS, dc.SERVICE)
        self.assertEqual((message, sequence, code, body[:16], len(body)), (2, 2, 0, dc.SERVICE, 16 + 3 * 17))
        properties = {body[i:i + 16]: body[i + 16] for i in range(16, len(body), 17)}
        self.assertEqual(properties, {dc.BUTTON_STATE: 5, dc.HAPTIC: 2, dc.APP_INFO: 2})
        self.assertEqual(await self.request(dc.DISCOVER_CHARACTERISTICS, bytes(16)), (2, 3, dc.SERVICE_NOT_FOUND, b""))
        self.assertEqual(await self.request(dc.READ, dc.BUTTON_STATE), (3, 4, 0, dc.BUTTON_STATE + b"\x01"))

    async def test_app_info_then_notifications_make_the_app_a_target(self):
        info = announcement(b"trainingpeaks", 1, 2, 0x18, version=b"0.4.41")
        self.assertEqual(await self.request(dc.WRITE, dc.APP_INFO + info), (4, 1, 0, dc.APP_INFO))
        self.assertIsNone(self.shifter.supports(1))  # Not a target until notifications are on.
        await self.enable()
        self.assertEqual(self.shifter.connected_apps()[0]["version"], "0.4.41")
        self.assertTrue(await self.shifter.shift(0x18, duration=0))
        notification = await self.response()
        self.assertEqual(notification, (dc.NOTIFICATION, 0, 0, dc.BUTTON_STATE + bytes.fromhex("01 18 01 01 18 00")))
        self.assertIs(self.shifter.supports(0x33), False)

    async def test_app_info_after_notifications_updates_the_buttons(self):
        await self.enable()
        self.assertEqual(self.shifter.connected_apps()[0]["name"], "Direct Connect app")
        self.assertTrue(self.shifter.supports(0x40))  # Unnamed: every button, as the protocol says.
        await self.request(dc.WRITE, dc.APP_INFO + announcement(b"tpv", 1, 2))
        self.assertEqual(await self.response(), (dc.NOTIFICATION, 0, 0, dc.BUTTON_STATE + b"\x01"))
        self.assertIs(self.shifter.supports(0x40), False)
        self.assertEqual(len(self.shifter.app_clients()), 1)

    async def test_notifications_without_a_value_byte_mean_on(self):
        self.assertEqual(await self.request(dc.ENABLE_NOTIFICATIONS, dc.BUTTON_STATE),
                         (dc.ENABLE_NOTIFICATIONS, 1, 0, dc.BUTTON_STATE))
        self.assertEqual(await self.response(), (dc.NOTIFICATION, 0, 0, dc.BUTTON_STATE + b"\x01"))
        self.assertEqual(len(self.shifter.app_clients()), 1)

    async def test_notifications_on_another_characteristic_are_accepted(self):
        # Refused, an app may never go on to subscribe to the buttons.
        self.assertEqual(await self.request(dc.ENABLE_NOTIFICATIONS, dc.HAPTIC + b"\x01"),
                         (dc.ENABLE_NOTIFICATIONS, 1, 0, dc.HAPTIC))
        self.assertEqual(await self.response(), (dc.NOTIFICATION, 0, 0, dc.BUTTON_STATE + b"\x01"))
        self.assertTrue(await self.shifter.shift(0x01, duration=0))

    async def test_split_and_grouped_requests(self):
        data = dc.frame(dc.DISCOVER_SERVICES, 7) + dc.frame(0x07, 8)
        self.writer.write(data[:3])
        await self.writer.drain()
        await asyncio.sleep(.05)
        self.writer.write(data[3:])
        await self.writer.drain()
        self.assertEqual(await self.response(), (1, 7, 0, dc.SERVICE))
        self.assertEqual(await self.response(), (7, 8, 0, b""))

    async def test_errors_keep_the_session(self):
        self.assertEqual(await self.request(0x42), (0x42, 1, dc.UNKNOWN_MESSAGE, b""))
        self.assertEqual(await self.request(dc.READ, bytes(16)), (3, 2, dc.CHARACTERISTIC_NOT_FOUND, b""))
        self.assertEqual(await self.request(dc.WRITE, dc.APP_INFO + b"\x04\x01"), (4, 3, dc.WRITE_FAILED, b""))
        self.assertEqual(await self.request(dc.WRITE, dc.HAPTIC + b"\x01\x00\x00"), (4, 4, 0, dc.HAPTIC))
        self.assertEqual(await self.request(dc.READ, dc.APP_INFO), (3, 5, dc.NOT_SUPPORTED, b""))

    async def test_heartbeat_status_stays_off_the_tunnel(self):
        await self.enable()
        link = self.shifter.app_clients()[0]
        self.assertTrue(link.tunnelled)
        link.write(b"\x02\xff\x01")
        with self.assertRaises(TimeoutError):
            await asyncio.wait_for(self.reader.readexactly(1), .2)

    async def test_disconnect_forgets_the_app(self):
        await self.enable()
        self.writer.close()
        for _ in range(100):
            if not self.shifter.clients:
                break
            await asyncio.sleep(.01)
        self.assertEqual(self.shifter.connected_apps(), [])

    def test_announcement_identifies_this_computer(self):
        info = dc.service_info("192.168.1.2", 36866, "pc.local.")
        self.assertEqual(info.type, dc.SERVICE_TYPE)
        self.assertTrue(info.name.startswith("Swift Click "))
        self.assertEqual(info.properties[b"ble-service-uuids"], b"d273f680-d548-419d-b9d1-fa0472345229")
        self.assertEqual(len(info.properties[b"mac-address"]), 17)


if __name__ == "__main__":
    unittest.main()
