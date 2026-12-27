"""3.1 MyWhoosh link: route buttons over OpenBikeControl, per-button locking and stale commands."""
import asyncio
import copy
import json
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from swift_click.ble.controller import ROUTE_BUTTONS, Controller
from swift_click.obc.server import Shifter
from swift_click.core.settings import DEFAULT, validate

APP_INFO = b"\x04\x01\x08mywhoosh\x055.7.0"


def app_info(*buttons):
    return APP_INFO + bytes([len(buttons), *buttons])


class LinkTests(unittest.IsolatedAsyncioTestCase):
    async def connect(self, *buttons):
        self.shifter = Shifter()
        self.server = await asyncio.start_server(self.shifter.client, "127.0.0.1", 0)
        port = self.server.sockets[0].getsockname()[1]
        self.reader, self.writer = await asyncio.open_connection("127.0.0.1", port)
        self.assertEqual(await self.reader.readexactly(3), b"\x02\xff\x01")
        self.writer.write(app_info(*buttons))
        await self.writer.drain()
        for _ in range(50):
            if self.shifter.game_clients():
                break
            await asyncio.sleep(.01)

    async def asyncTearDown(self):
        if hasattr(self, "writer"):
            self.writer.close()
            self.server.close()

    async def read(self, size):
        return await asyncio.wait_for(self.reader.readexactly(size), 2)

    async def test_route_hold_sends_press_then_release_when_stopped(self):
        await self.connect(1, 2, 0x18, 0x19)
        stop = threading.Event()
        held = asyncio.create_task(self.shifter.hold(0x18, stop))
        self.assertEqual(await self.read(3), bytes.fromhex("01 18 01"))
        # A gear change is not blocked behind the held direction.
        self.assertTrue(await asyncio.wait_for(self.shifter.shift(1, duration=0), .5))
        self.assertEqual(await self.read(6), bytes.fromhex("01 01 01 01 01 00"))
        stop.set()
        self.assertTrue(await asyncio.wait_for(held, 1))
        self.assertEqual(await self.read(3), bytes.fromhex("01 18 00"))

    async def test_a_press_does_not_wait_for_the_previous_one_to_be_acknowledged(self):
        await self.connect(1, 2)
        sock = self.shifter.game_clients()[0].get_extra_info("socket")
        self.assertTrue(sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY))

    async def test_rapid_gear_presses_are_not_dropped(self):
        await self.connect(1, 2)
        results = await asyncio.gather(*(self.shifter.shift(1) for _ in range(12)))
        self.assertTrue(all(results))
        self.assertEqual(await self.read(36), bytes.fromhex("01 01 01 01 01 00") * 6)

    async def test_unknown_message_byte_keeps_the_session(self):
        await self.connect(1, 2)
        self.writer.write(b"\x7f")
        await self.writer.drain()
        await asyncio.sleep(.05)
        self.assertTrue(self.shifter.game_clients())
        self.assertTrue(await self.shifter.shift(2, duration=0))
        self.assertEqual(await self.read(6), bytes.fromhex("01 02 01 01 02 00"))

    async def test_command_queued_before_reconnection_is_discarded(self):
        await self.connect(1, 2)
        first = asyncio.create_task(self.shifter.shift(1, duration=.2))
        await asyncio.sleep(.05)
        queued = asyncio.create_task(self.shifter.shift(1, duration=0))
        await asyncio.sleep(.01)
        self.shifter.generation += 1  # As when MyWhoosh announces itself again.
        await first
        self.assertFalse(await queued)
        self.assertIn("expired", self.shifter.last_error)

    async def second_game(self):
        port = self.server.sockets[0].getsockname()[1]
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        self.addAsyncCleanup(self.close_writer, writer)
        self.assertEqual(await reader.readexactly(3), bytes.fromhex("02 ff 01"))
        writer.write(app_info(1, 2))
        await writer.drain()
        await asyncio.sleep(.1)

    async def close_writer(self, writer):
        writer.close()

    async def test_game_restarting_on_the_same_device_replaces_its_old_connection(self):
        await self.connect(1, 2)
        await self.second_game()
        self.assertEqual(len(self.shifter.game_clients()), 1)
        self.assertEqual(await asyncio.wait_for(self.reader.read(), 2), b"")  # The first socket was closed.

    async def test_another_device_naming_itself_mywhoosh_cannot_disconnect_the_game(self):
        # Both test sockets are local: tell them apart by port, as two devices would be by address.
        with patch.object(Shifter, "peer_host", staticmethod(lambda writer: writer.get_extra_info("peername")[1])):
            await self.connect(1, 2)
            await self.second_game()
            self.assertEqual(len(self.shifter.game_clients()), 2)
            self.assertTrue(await self.shifter.shift(1, duration=0))
            self.assertEqual(await self.read(6), bytes.fromhex("01 01 01 01 01 00"))

    async def test_connections_beyond_the_limit_are_refused(self):
        await self.connect(1, 2)
        with patch("swift_click.obc.server.MAX_CLIENTS", 1):
            port = self.server.sockets[0].getsockname()[1]
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            self.addAsyncCleanup(self.close_writer, writer)
            self.assertEqual(await asyncio.wait_for(reader.read(), 2), b"")
        self.assertEqual(len(self.shifter.clients), 1)

    async def test_silent_connection_is_closed_when_it_never_identifies(self):
        self.shifter = Shifter(identify_timeout=.1)
        self.server = await asyncio.start_server(self.shifter.client, "127.0.0.1", 0)
        self.addAsyncCleanup(self.stop_server)
        port = self.server.sockets[0].getsockname()[1]
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        self.addAsyncCleanup(self.close_writer, writer)
        self.assertEqual(await reader.readexactly(3), b"\x02\xff\x01")
        writer.write(b"\x00")  # Keepalives alone do not count as identification.
        await writer.drain()
        self.assertEqual(await asyncio.wait_for(reader.read(), 2), b"")
        self.assertEqual(self.shifter.clients, set())

    async def stop_server(self):
        self.server.close()

    async def test_full_server_makes_room_by_closing_a_client_that_is_not_the_game(self):
        await self.connect(1, 2)
        port = self.server.sockets[0].getsockname()[1]
        other_reader, other = await asyncio.open_connection("127.0.0.1", port)
        self.addAsyncCleanup(self.close_writer, other)
        await other_reader.readexactly(3)
        other.write(b"\x04\x01\x05tools\x011\x00")
        await other.drain()
        await asyncio.sleep(.05)
        with patch("swift_click.obc.server.MAX_CLIENTS", 2):
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            self.addAsyncCleanup(self.close_writer, writer)
            self.assertEqual(await asyncio.wait_for(reader.readexactly(3), 2), b"\x02\xff\x01")
            self.assertEqual(await asyncio.wait_for(other_reader.read(), 2), b"")
        self.assertEqual(len(self.shifter.game_clients()), 1)
        self.assertEqual(len(self.shifter.clients), 2)

    async def test_busy_port_falls_back_to_a_free_one(self):
        from swift_click.obc.server import listen
        busy = await asyncio.start_server(lambda reader, writer: writer.close(), "127.0.0.1", 0)
        port = busy.sockets[0].getsockname()[1]
        try:
            server, used = await listen(lambda reader, writer: writer.close(), "127.0.0.1", port)
            self.assertNotEqual(used, port)
            self.assertEqual(server.sockets[0].getsockname()[1], used)
            server.close()
            await server.wait_closed()
        finally:
            busy.close()
            await busy.wait_closed()

    async def test_reserved_windows_port_falls_back_to_a_free_one(self):
        from swift_click.obc import server as link
        real = asyncio.start_server
        async def start(handler, host, port):
            if port == 8080:
                raise OSError(10013, "An attempt was made to access a socket in a way forbidden")
            return await real(handler, host, port)
        with patch.object(link.asyncio, "start_server", side_effect=start):
            server, used = await link.listen(lambda reader, writer: writer.close(), "127.0.0.1", 8080)
        self.assertNotEqual(used, 8080)
        server.close()
        await server.wait_closed()

    def test_capabilities_list_advertised_buttons(self):
        shifter = Shifter()
        writer = Mock()
        shifter.clients.add(writer)
        shifter.app_info[writer] = {"id": "mywhoosh", "version": "5.7.0", "buttons": [0x19, 1, 0x18]}
        self.assertEqual(shifter.capabilities(), [1, 0x18, 0x19])


class RouteTransportTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.patch = patch("swift_click.ble.controller.CONFIG", Path(self.folder.name) / "controller.json")
        self.patch.start()
        self.shifter = Mock()
        self.shifter.shift = AsyncMock(return_value=True)
        self.shifter.hold = AsyncMock(return_value=True)
        self.shifter.last_error = ""
        self.shifter.app_name.return_value = "MyWhoosh"
        self.controller = Controller(self.shifter)
        self.controller.windows = Mock()
        self.controller.windows.run = AsyncMock(return_value=True)

    async def asyncTearDown(self):
        self.patch.stop()
        self.folder.cleanup()

    async def test_announced_route_buttons_use_the_network_without_focus(self):
        self.shifter.supports.return_value = True
        self.assertTrue(await self.controller.emit("a", "short", "whoosh_left"))
        self.shifter.shift.assert_awaited_once_with(ROUTE_BUTTONS["whoosh_left"], state=1, duration=.5)
        self.controller.windows.run.assert_not_awaited()
        stop = threading.Event()
        self.assertTrue(await self.controller.emit("b", "hold", "whoosh_right", stop))
        self.shifter.hold.assert_awaited_once_with(ROUTE_BUTTONS["whoosh_right"], stop)

    async def test_junction_is_an_on_screen_click_not_a_network_command(self):
        self.shifter.supports.return_value = True
        self.assertTrue(await self.controller.emit("z", "double", "junction_left"))
        self.controller.windows.run.assert_awaited_once()
        self.shifter.shift.assert_not_awaited()

    async def test_keyboard_fallback_when_not_announced_or_chosen(self):
        self.shifter.supports.return_value = None  # MyWhoosh not connected.
        await self.controller.emit("a", "short", "whoosh_left")
        self.assertEqual(self.controller.windows.run.await_count, 1)
        self.shifter.supports.return_value = True
        self.controller.config["navigation"]["route_via"] = "keyboard"
        await self.controller.emit("a", "short", "whoosh_left")
        self.assertEqual(self.controller.windows.run.await_count, 2)
        self.shifter.shift.assert_not_awaited()
        self.assertEqual(self.controller.last_command, "Sent as a keyboard arrow")

    async def test_buttons_mywhoosh_only_shows_are_pressed_on_its_screen(self):
        self.shifter.supports.return_value = False  # MyWhoosh does not announce U-turn.
        self.assertTrue(await self.controller.emit("a", "short", "obc_u_turn"))
        self.assertEqual(self.controller.windows.run.await_args.args[0], "obc_u_turn")
        self.shifter.shift.assert_not_awaited()
        self.assertEqual(self.controller.last_command, "Action completed")
        # Free ride is MyWhoosh's own: no network command carries it.
        self.assertTrue(await self.controller.emit("a", "short", "free_ride"))
        self.assertEqual(self.controller.windows.run.await_args.args[0], "free_ride")
        self.controller.windows.run.reset_mock()
        self.shifter.shift.assert_not_awaited()
        # An app that takes it by the network gets it there.
        self.shifter.supports.return_value = True
        self.assertTrue(await self.controller.emit("a", "short", "obc_u_turn"))
        self.shifter.shift.assert_awaited_once()
        self.controller.windows.run.assert_not_awaited()

    async def test_the_camera_is_changed_on_screen_or_by_the_network_elsewhere(self):
        from swift_click.system.window_actions import AppNotOpen
        self.shifter.supports.return_value = True  # Announced, but MyWhoosh only opens its panel.
        self.assertTrue(await self.controller.emit("a", "short", "obc_camera"))
        self.assertEqual(self.controller.windows.run.await_args.args[0], "obc_camera")
        self.shifter.shift.assert_not_awaited()
        # MyWhoosh on another device: the command goes there.
        self.controller.windows.run.side_effect = AppNotOpen("MyWhoosh is not open: start it, then try again")
        self.assertTrue(await self.controller.emit("a", "short", "obc_camera"))
        self.shifter.shift.assert_awaited_once()
        # Nor there: said as it is.
        self.shifter.supports.return_value = None
        self.assertFalse(await self.controller.emit("a", "short", "obc_camera"))
        self.assertIn("not open", self.controller.last_command)

    async def test_gears_step_through_a_menu_while_its_frame_is_up(self):
        from swift_click.mywhoosh.menu_navigation import NoMenu
        self.shifter.supports.return_value = True
        self.controller.windows.menu_showing = lambda: True
        self.assertTrue(await self.controller.emit("y", "short", "shift_up"))
        self.assertEqual(self.controller.windows.run.await_args.args[0], "menu_up")
        self.shifter.shift.assert_not_awaited()
        self.assertIn("Menu up", self.controller.events[0])
        # The ride is back under a frame left up: the frame goes and the gear changes.
        self.controller.windows.run.side_effect = NoMenu("No MyWhoosh menu on screen")
        self.assertTrue(await self.controller.emit("b", "short", "shift_down"))
        self.controller.windows.menu.hide.assert_called_once()
        self.shifter.shift.assert_awaited_once()

    async def test_a_gear_shifts_when_the_menu_step_fails(self):
        self.shifter.supports.return_value = True
        self.controller.windows.menu_showing = lambda: True
        self.controller.windows.run.side_effect = RuntimeError("MyWhoosh is not open: start it, then try again")
        self.assertTrue(await self.controller.emit("y", "short", "shift_up"))
        self.shifter.shift.assert_awaited_once()
        self.assertFalse(self.controller.last_command_error)

    async def test_quick_menu_presses_wait_for_each_other(self):
        self.controller.windows.menu_showing = lambda: True
        running, order = [], []

        async def run(binding, *_, **__):
            running.append(binding)
            self.assertEqual(len(running), 1)
            await asyncio.sleep(.01)
            running.pop()
            order.append(binding)
            return True

        self.controller.windows.run = run
        await asyncio.gather(*(self.controller.emit(key, "short", action) for key, action in (
            ("a", "menu_right"), ("y", "shift_up"), ("a", "junction_right"), ("plus", "menu_select"))))
        self.assertEqual(order, ["menu_right", "menu_up", "junction_right", "menu_select"])

    async def test_a_held_gear_still_shifts_under_the_menu_frame(self):
        self.shifter.supports.return_value = True
        self.controller.windows.menu_showing = lambda: True
        stop = threading.Event()
        self.assertTrue(await self.controller.emit("y", "hold", "shift_up", stop))
        self.shifter.hold.assert_awaited_once()
        self.controller.windows.run.assert_not_awaited()

    async def test_gears_shift_when_no_menu_frame_is_up(self):
        self.shifter.supports.return_value = True
        self.controller.windows.menu_showing = lambda: False
        self.assertTrue(await self.controller.emit("y", "short", "shift_up"))
        self.shifter.shift.assert_awaited_once()
        self.controller.windows.run.assert_not_awaited()

    async def test_failed_network_direction_is_reported(self):
        self.shifter.supports.return_value = True
        self.shifter.shift.return_value = False
        self.shifter.last_error = "MyWhoosh transmission failed"
        self.assertFalse(await self.controller.emit("a", "short", "whoosh_right"))
        self.assertTrue(self.controller.last_command_error)
        self.assertEqual(self.controller.last_command, "MyWhoosh transmission failed")


class NavigationSettingsTests(unittest.TestCase):
    def test_defaults_and_limits(self):
        cfg = copy.deepcopy(DEFAULT)
        del cfg["navigation"]
        self.assertEqual(validate(cfg)["navigation"], {"press_ms": 500, "route_via": "network", "intensity_clicks": 1})
        cfg["navigation"] = {"press_ms": 500}
        self.assertEqual(validate(cfg)["navigation"]["route_via"], "network")
        for bad in ({"press_ms": 50}, {"press_ms": 500, "route_via": "mouse"}, {"press_ms": 500, "other": 1},
                    {"press_ms": 500, "intensity_clicks": 0}, {"press_ms": 500, "intensity_clicks": 11},
                    {"press_ms": 500, "intensity_clicks": 2.5}):
            cfg["navigation"] = bad
            with self.assertRaises(ValueError):
                validate(cfg)
        self.assertEqual(json.loads(json.dumps(validate(copy.deepcopy(DEFAULT))))["navigation"]["route_via"], "network")


if __name__ == "__main__":
    unittest.main()
