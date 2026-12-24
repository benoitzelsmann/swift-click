"""Shimano Di2 link, pairing errors, devices setting and migration. A fake GATT client stands in for the bike."""
import asyncio
import copy
import json
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from swift_click.ble import di2 as di2_module
from swift_click.ble import etube
from swift_click.ble.controller import DEFAULT, Controller, PressRouter, key_label
from swift_click.ble.di2 import Di2Link, is_di2, wired_unit
from swift_click.ble.pairing import PairingError, is_auth_error, pair
from swift_click.core.settings import (
    CURRENT_SCHEMA,
    DI2_BUTTON_KEYS,
    DI2_CHANNEL_KEYS,
    DI2_KEYS,
    active_keys,
    uses_click,
    uses_di2,
    validate,
)

NONCE = bytes(range(16))


class FakeDi2:
    """GATT client answering the E-TUBE login like a derailleur would."""

    def __init__(self, passkey="000000", firmware=b"4.1.0.0"):
        self.passkey, self.firmware = passkey, firmware
        self.writes, self.subscribed, self.callbacks = [], [], {}

    async def read_gatt_char(self, characteristic):
        return {etube.AUTH_NONCE: NONCE, etube.FIRMWARE_CHAR: self.firmware,
                etube.BATTERY_CHAR: bytes([82])}[characteristic]

    async def start_notify(self, characteristic, callback):
        self.subscribed.append(characteristic)
        self.callbacks[characteristic] = callback

    async def write_gatt_char(self, characteristic, data, response=True):
        self.writes.append((characteristic, bytes(data)))
        if characteristic == etube.AUTH_CONTROL:
            first, second = etube.login_frames(NONCE, self.passkey)
            reply = {first[0]: bytes([0x10, 1, 1 if data == first else 2]),
                     second[0]: bytes([0x10, 2, 1 if data == second else 2])}[data[0]]
            asyncio.get_running_loop().call_soon(self.callbacks[etube.AUTH_CONTROL], None, bytearray(reply))


class NakDi2(FakeDi2):
    """A derailleur that answers each login write with ATT error 0x80, then its verdict by indication,
    and drops the link right after a wrong passkey, as an RD-R8150 on firmware 4.1.0.0 does."""

    def __init__(self, *args, disconnected=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.disconnected = disconnected

    async def write_gatt_char(self, characteristic, data, response=True):
        await super().write_gatt_char(characteristic, data, response)
        if characteristic == etube.AUTH_CONTROL:
            if self.disconnected is not None and data != etube.login_frames(NONCE, self.passkey)[0]:
                self.disconnected.set()  # the drop is seen before the verdict is read
            raise OSError("Could not write value to characteristic handle 22: Protocol Error 0x80: Unknown")


def owner(config=None):
    config = validate(config or copy.deepcopy(DEFAULT))
    events = []
    emitted = []

    async def emit(key, kind, binding, stop):
        emitted.append((key, kind))
        return True
    return types.SimpleNamespace(config=config, event=events.append, save=Mock(), emit=emit), events, emitted


class DiscoveryTests(unittest.TestCase):
    def entry(self, name, services=(), local=None):
        return (types.SimpleNamespace(address="AA", name=name),
                types.SimpleNamespace(local_name=local, service_uuids=list(services)))

    def test_rear_derailleurs_and_wireless_units_only(self):
        self.assertTrue(is_di2(*self.entry("RDR8150 4821")))
        self.assertTrue(is_di2(*self.entry(None, local="EWWU111 77")))
        self.assertTrue(is_di2(*self.entry("", services=[etube.DFLY_SERVICE])))
        # Shimano power meters carry the E-TUBE service too.
        self.assertFalse(is_di2(*self.entry("FCR8100P 12", services=[etube.DFLY_SERVICE, etube.ETUBE_SERVICE])))
        self.assertFalse(is_di2(*self.entry("Zwift Click")))
        self.assertFalse(is_di2(*self.entry(None, services=[etube.ETUBE_SERVICE])))

    def test_wired_units(self):
        self.assertTrue(wired_unit("4.7.2.0"))
        self.assertTrue(wired_unit(None, "EWWU111 12"))
        self.assertFalse(wired_unit("4.1.0.0", "RDR8150 1"))

    def test_scan(self):
        found = {"A": self.entry("RDR8150 1"), "B": self.entry("Zwift Click"), "C": self.entry("FCR9200P")}
        link = Di2Link(owner()[0], Mock())

        async def discover(**_):
            return found
        with patch.object(di2_module.BleakScanner, "discover", discover):
            self.assertEqual(asyncio.run(link.scan()), [{"address": "AA", "name": "RDR8150 1"}])

    def test_labels(self):
        self.assertEqual(di2_module.key_label("di2_left_hood"), "Left hood button")
        self.assertEqual(di2_module.key_label("di2_ch3"), "Channel 3")
        self.assertEqual(key_label("y"), "Y")
        self.assertEqual(key_label("di2_right_outer"), "Di2 · Right outer paddle")


class ButtonModeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        # E-TUBE's pauses add up to several seconds per opener: not needed against a fake bike.
        pauses = patch.object(etube, "pause_after", return_value=0)
        pauses.start()
        self.addCleanup(pauses.stop)

    async def connect_in_button_mode(self, session, cancel=False):
        """connect_once against a FakeDi2 whose session is `session(disconnect)`."""
        config = copy.deepcopy(DEFAULT)
        config["di2"].update(address="AA:BB:CC:DD:EE:FF", name="RDR8150 1", input="buttons")
        link = Di2Link(owner(config)[0], PressRouter(AsyncMock(), validate(config)))
        client = FakeDi2()
        callbacks = []

        class Session:
            def __init__(self, *_args, disconnected_callback=None, **_kwargs):
                callbacks.append(disconnected_callback)

            async def __aenter__(self):
                return client

            async def __aexit__(self, *exc):
                return False

        async def run_session(*_args):
            await session(lambda: callbacks[0](client))
        link.session = run_session
        with patch.object(di2_module.BleakScanner, "find_device_by_filter",
                          AsyncMock(return_value=types.SimpleNamespace(address="AA:BB:CC:DD:EE:FF"))), \
             patch.object(di2_module, "BleakClient", Session):
            task = asyncio.create_task(link.connect_once())
            if cancel:
                while not link.connected:
                    await asyncio.sleep(0)
                task.cancel()  # what Di2Link.stop() does
            await asyncio.gather(task, return_exceptions=True)
        return client

    async def test_stopping_sends_e_tube_closing_command(self):
        async def riding(_disconnect):
            await asyncio.Event().wait()
        client = await self.connect_in_button_mode(riding, cancel=True)
        self.assertEqual(client.writes[-len(etube.SESSION_OPENER) - 1:],
                         [*etube.SESSION_OPENER, *etube.SESSION_CLOSER])

    async def test_stopping_during_the_opener_finishes_it_then_closes(self):
        link = Di2Link(owner()[0], Mock())
        client = FakeDi2()
        half = asyncio.Event()
        send = client.write_gatt_char

        async def write(characteristic, data, response=True):
            await send(characteristic, data, response)
            if client.writes[-1] == etube.SESSION_OPENER[17]:
                half.set()
                await asyncio.sleep(.02)
        client.write_gatt_char = write
        opening = asyncio.create_task(link.open_button_mode(client, asyncio.Event()))
        await half.wait()
        opening.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await opening
        self.assertEqual(client.writes[-len(etube.SESSION_OPENER) - 1:],
                         [*etube.SESSION_OPENER, *etube.SESSION_CLOSER])

    async def test_stopping_right_after_the_login_still_closes(self):
        link = Di2Link(owner()[0], Mock())
        client = FakeDi2()
        subscribe = client.start_notify
        entered = asyncio.Event()

        async def start_notify(characteristic, callback):
            await subscribe(characteristic, callback)
            if etube.COMMAND_MODE in client.writes:
                entered.set()
                await asyncio.sleep(.02)
        client.start_notify = start_notify
        opening = asyncio.create_task(link.open_button_mode(client, asyncio.Event()))
        await entered.wait()
        opening.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await opening
        self.assertEqual(client.writes[-1:], [*etube.SESSION_CLOSER])
        self.assertGreater(client.writes.index(etube.SESSION_CLOSER[0]), client.writes.index(etube.COMMAND_MODE))

    async def test_presses_made_while_the_buttons_open_are_dropped(self):
        press, release = (bytes.fromhex(f"33411801{state}e4e4f501ff") for state in ("05", "25"))
        config = copy.deepcopy(DEFAULT)
        config["buttons"]["di2_right_outer"]["short"] = "shift_down"
        shared, _events, emitted = owner(config)
        link = Di2Link(shared, PressRouter(shared.emit, shared.config))
        client = FakeDi2()
        send = client.write_gatt_char

        def paddle():
            for frame in (press, release):
                client.callbacks[etube.PCE_RESPONSE](None, bytearray(frame))

        async def write(characteristic, data, response=True):
            await send(characteristic, data, response)
            if client.writes[-1] == etube.SESSION_OPENER[18]:  # just after switch reports are on
                paddle()
        client.write_gatt_char = write
        await link.open_button_mode(client, asyncio.Event())
        link.mode = "buttons"
        receiving = asyncio.create_task(link.receive())
        await asyncio.sleep(.01)
        self.assertEqual(emitted, [])
        paddle()
        await asyncio.sleep(.01)
        self.assertEqual(emitted, [("di2_right_outer", "short")])
        receiving.cancel()
        await asyncio.gather(receiving, return_exceptions=True)

    async def test_refused_opener_write_still_closes(self):
        link = Di2Link(owner()[0], Mock())
        client = FakeDi2()
        send = client.write_gatt_char

        async def write(characteristic, data, response=True):
            if (characteristic, data) == etube.SESSION_OPENER[18]:
                raise RuntimeError("write refused")
            await send(characteristic, data, response)
        client.write_gatt_char = write
        with self.assertRaisesRegex(RuntimeError, "write refused"):
            await link.open_button_mode(client, asyncio.Event())
        self.assertEqual(client.writes[-2:], [etube.SESSION_OPENER[17], *etube.SESSION_CLOSER])

    async def test_no_closing_command_once_the_link_dropped(self):
        async def dropped(disconnect):
            disconnect()
        client = await self.connect_in_button_mode(dropped)
        self.assertEqual(client.writes[-len(etube.SESSION_OPENER):], list(etube.SESSION_OPENER))

    async def test_login_then_exactly_the_session_opener(self):
        link = Di2Link(owner()[0], Mock())
        client = FakeDi2()
        await link.open_button_mode(client, asyncio.Event())
        first, second = etube.login_frames(NONCE, "000000")
        self.assertEqual(client.writes, [(etube.AUTH_CONTROL, first), (etube.AUTH_CONTROL, second),
                                         etube.COMMAND_MODE, *etube.SESSION_OPENER])
        self.assertEqual(client.subscribed, [etube.AUTH_CONTROL, *etube.RESPONSES])

    async def test_wrong_passkey_stops_with_a_clear_problem(self):
        config = copy.deepcopy(DEFAULT)
        config["di2"]["passkey"] = "123456"
        link = Di2Link(owner(config)[0], Mock())
        with self.assertRaises(etube.LoginError) as raised:
            await link.open_button_mode(FakeDi2(passkey="000000"), asyncio.Event())
        self.assertTrue(raised.exception.wrong_passkey)

    async def test_dropped_link_during_login_is_retryable_not_a_wrong_passkey(self):
        link = Di2Link(owner()[0], Mock())
        client = FakeDi2()
        client.write_gatt_char = AsyncMock()
        disconnected = asyncio.Event()
        disconnected.set()
        with self.assertRaises(etube.LoginError) as raised:
            await link.open_button_mode(client, disconnected)
        self.assertFalse(raised.exception.wrong_passkey)

    async def test_run_keeps_reconnecting_after_a_login_drop(self):
        link = Di2Link(owner()[0], Mock())
        link.connect_once = AsyncMock(side_effect=[etube.LoginError("The Di2 disconnected during the login"),
                                                   asyncio.CancelledError()])
        with patch.object(di2_module.asyncio, "sleep", AsyncMock()):
            with self.assertRaises(asyncio.CancelledError):
                await link.run()
        self.assertEqual(link.connect_once.await_count, 2)
        self.assertIsNone(link.problem)

    async def test_login_write_nak_still_waits_for_the_verdict(self):
        # RD-R8150 firmware 4.1.0.0: every login write gets ATT error 0x80, the verdict comes by indication.
        link = Di2Link(owner()[0], Mock())
        client = NakDi2()
        await link.open_button_mode(client, asyncio.Event())
        first, second = etube.login_frames(NONCE, "000000")
        self.assertEqual(client.writes[:3], [(etube.AUTH_CONTROL, first), (etube.AUTH_CONTROL, second),
                                             etube.COMMAND_MODE])

    async def test_wrong_passkey_verdict_wins_over_the_drop_that_follows(self):
        config = copy.deepcopy(DEFAULT)
        config["di2"]["passkey"] = "123456"
        link = Di2Link(owner(config)[0], Mock())
        disconnected = asyncio.Event()
        client = NakDi2(passkey="000000", disconnected=disconnected)
        with self.assertRaises(etube.LoginError) as raised:
            await link.open_button_mode(client, disconnected)
        self.assertTrue(raised.exception.wrong_passkey)

    async def test_rejected_login_write_without_verdict_is_a_refusal(self):
        link = Di2Link(owner()[0], Mock())
        client = FakeDi2()
        client.write_gatt_char = AsyncMock(side_effect=OSError("Protocol Error 0x80: Unknown"))
        with patch.object(di2_module, "REPLY_TIMEOUT_S", .05):
            with self.assertRaises(etube.LoginError) as raised:
                await link.open_button_mode(client, asyncio.Event())
        self.assertTrue(raised.exception.refused)
        self.assertFalse(raised.exception.wrong_passkey)

    async def test_run_stops_after_repeated_login_refusals(self):
        link = Di2Link(owner()[0], Mock())
        link.connect_once = AsyncMock(side_effect=etube.LoginError("The Di2 refused login step 1", refused=True))
        with patch.object(di2_module.asyncio, "sleep", AsyncMock()):
            await asyncio.wait_for(link.run(), 1)
        self.assertEqual(link.problem, "refused")
        self.assertEqual(link.connect_once.await_count, di2_module.MAX_LOGIN_REFUSALS)

    async def test_run_stops_retrying_on_wrong_passkey(self):
        link = Di2Link(owner()[0], Mock())
        link.connect_once = AsyncMock(side_effect=etube.LoginError("Wrong Di2 passkey", wrong_passkey=True))
        await asyncio.wait_for(link.run(), 1)
        self.assertEqual(link.problem, "passkey")
        link.connect_once.assert_awaited_once()

    async def test_unpaired_link_pairs_once_then_reconnects(self):
        config = copy.deepcopy(DEFAULT)
        config["di2"].update(address="AA:BB:CC:DD:EE:FF", name="RDR8150 1")
        link = Di2Link(owner(config)[0], PressRouter(AsyncMock(), validate(config)))
        client = FakeDi2()

        async def refused(*_args):
            raise RuntimeError("Protocol Error 0x05: Insufficient Authentication")
        client.start_notify = refused

        class Session:
            async def __aenter__(self):
                return client

            async def __aexit__(self, *exc):
                return False
        device = types.SimpleNamespace(address="AA:BB:CC:DD:EE:FF")
        with patch.object(di2_module.BleakScanner, "find_device_by_filter", AsyncMock(return_value=device)), \
             patch.object(di2_module, "BleakClient", lambda *a, **k: Session()), \
             patch.object(di2_module, "pair", AsyncMock(return_value="paired")) as paired:
            with self.assertRaises(di2_module.Reconnect):
                await link.connect_once()
            paired.assert_awaited_once_with("AA:BB:CC:DD:EE:FF", "000000")
            # A second refusal in the same run is reported instead of pairing again.
            with self.assertRaises(RuntimeError):
                await link.connect_once()
            paired.assert_awaited_once()

    async def refused_run(self, pairing, tries):
        """run() against a Di2 that always refuses access, until it stops or has tried `tries` times."""
        config = copy.deepcopy(DEFAULT)
        config["di2"].update(address="AA:BB:CC:DD:EE:FF", name="RDR8150 1")
        shared, events, _emitted = owner(config)
        link = Di2Link(shared, PressRouter(AsyncMock(), shared.config))
        client = FakeDi2()
        client.start_notify = AsyncMock(side_effect=OSError("Protocol Error 0x05: Insufficient Authentication"))
        links = []

        async def search(selected, **_kwargs):
            device = types.SimpleNamespace(address="AA:BB:CC:DD:EE:FF")
            return device if selected(device, None) else None

        class Session:
            def __init__(self, *_args, **_kwargs):
                links.append(self)

            async def __aenter__(self):
                return client

            async def __aexit__(self, *exc):
                return False
        pause = asyncio.sleep
        with patch.object(di2_module.BleakScanner, "find_device_by_filter", search), \
             patch.object(di2_module, "BleakClient", Session), \
             patch.object(di2_module, "pair", AsyncMock(return_value=pairing)) as paired, \
             patch.object(di2_module.asyncio, "sleep", lambda _delay: pause(0)):
            task = asyncio.create_task(link.run())
            while not task.done() and len(links) <= tries:
                await pause(0)
            trouble, stopped = link.trouble, task.done()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        paired.assert_awaited_once()
        return link, events, links, trouble, stopped

    async def test_an_old_windows_pairing_stops_the_search_and_says_what_to_do(self):
        link, events, links, _trouble, stopped = await self.refused_run("already", 5)
        self.assertTrue(stopped)
        self.assertEqual((len(links), link.problem), (2, "pairing"))
        self.assertEqual(link.state, di2_module.OLD_PAIRING)
        self.assertEqual(events[-1], "Di2 · " + di2_module.OLD_PAIRING)

    async def test_access_refused_after_a_new_pairing_is_said_once_while_it_tries_again(self):
        link, events, links, trouble, stopped = await self.refused_run("paired", 5)
        self.assertFalse(stopped)
        self.assertGreater(len(links), 5)
        self.assertIsNone(link.problem)
        self.assertEqual(trouble, di2_module.STILL_REFUSED)
        self.assertEqual(events, ["Di2 · paired", "Di2 · " + di2_module.STILL_REFUSED])

    async def test_wired_unit_falls_back_to_dfly(self):
        config = copy.deepcopy(DEFAULT)
        config["di2"].update(address="AA:BB:CC:DD:EE:FF", name="EWWU111 1")
        link = Di2Link(owner(config)[0], PressRouter(AsyncMock(), validate(config)))
        client = FakeDi2(firmware=b"4.7.1.0")
        link.session = AsyncMock()

        class Session:
            async def __aenter__(self):
                return client

            async def __aexit__(self, *exc):
                return False
        with patch.object(di2_module.BleakScanner, "find_device_by_filter",
                          AsyncMock(return_value=types.SimpleNamespace(address="AA"))), \
             patch.object(di2_module, "BleakClient", lambda *a, **k: Session()):
            await link.connect_once()
        self.assertEqual(link.mode, "dfly")
        self.assertEqual(client.subscribed, [etube.DFLY_SWITCH])
        self.assertEqual(client.writes, [])
        self.assertEqual(link.battery, 82)


class PressTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        config = copy.deepcopy(DEFAULT)
        config["devices"] = "di2"
        for key in ("di2_right_outer", "di2_ch1"):
            config["buttons"][key].update(short="shift_up", double="media_next", long="mouse_click")
            config["enabled"][key].update(long=True)
        self.owner, _, self.emitted = owner(config)
        self.now = 0.
        self.router = PressRouter(self.owner.emit, self.owner.config, clock=lambda: self.now)
        self.link = Di2Link(self.owner, self.router)

    async def asyncTearDown(self):
        self.router.reset()
        await asyncio.sleep(0)

    async def feed(self, source, data):
        self.link.queue.put_nowait((source, data))
        task = asyncio.create_task(self.link.receive())
        await asyncio.sleep(0.01)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    async def test_button_mode_press_and_release(self):
        self.link.mode = "buttons"
        await self.feed(etube.PCE_RESPONSE, bytes.fromhex("33411801" "05e4e0e0" "01ff"))
        self.assertEqual(set(self.router.held), {"di2_right_outer"})
        self.assertEqual(self.link.status()["pressed"], ["di2_right_outer"])
        self.now += .1
        await self.feed(etube.PCE_RESPONSE, bytes.fromhex("33411801" "25e4e0e0" "01ff"))
        await asyncio.sleep(0.01)
        self.assertEqual(self.emitted, [("di2_right_outer", "short")])
        self.assertEqual(self.link.last_pressed, ("di2_right_outer",))

    async def test_button_mode_long_press(self):
        self.link.mode = "buttons"
        await self.feed(etube.PCE_RESPONSE, bytes.fromhex("33411801" "05e4e0e0" "01ff"))
        self.now += .8
        await self.feed(etube.PCE_RESPONSE, bytes.fromhex("33411801" "25e4e0e0" "01ff"))
        await asyncio.sleep(0.01)
        self.assertEqual(self.emitted, [("di2_right_outer", "long")])

    async def test_frames_on_other_characteristics_ignored(self):
        self.link.mode = "buttons"
        await self.feed(etube.FREE_RESPONSE, bytes.fromhex("33411801" "05e4e0e0" "01ff"))
        self.assertEqual(self.router.held, {})

    async def test_dfly_short_and_long(self):
        self.link.mode = "dfly"
        await self.link.dfly_event("di2_ch1", "short")
        await asyncio.sleep(0.01)
        self.assertEqual(self.emitted, [("di2_ch1", "short")])
        await self.link.dfly_event("di2_ch1", "long")
        # The Di2 reports a long press late; it is dated back so release gives Long.
        await self.link.dfly_event("di2_ch1", "release")
        await asyncio.sleep(0.01)
        self.assertEqual(self.emitted[-1], ("di2_ch1", "long"))

    async def test_dfly_double(self):
        self.owner.config["enabled"]["di2_ch1"]["double"] = True
        self.link.mode = "dfly"
        await self.link.dfly_event("di2_ch1", "double")
        await asyncio.sleep(0.01)
        self.assertEqual(self.emitted, [("di2_ch1", "double")])
        # Short then double, as some systems send it: one Double, no Simple.
        self.emitted.clear()
        self.now += 5
        await self.link.dfly_event("di2_ch1", "short")
        await self.link.dfly_event("di2_ch1", "double")
        await asyncio.sleep(0.01)
        self.assertEqual(self.emitted, [("di2_ch1", "double")])

    async def test_dfly_double_without_double_enabled_is_a_simple(self):
        self.link.mode = "dfly"
        await self.link.dfly_event("di2_ch1", "double")
        await asyncio.sleep(0.01)
        self.assertEqual(self.emitted, [("di2_ch1", "short")])

    async def test_dfly_frames_reach_the_router(self):
        self.link.mode = "dfly"
        await self.feed(etube.DFLY_SWITCH, bytes.fromhex("20" "11f0f0f0"))
        await asyncio.sleep(0.01)
        self.assertEqual(self.emitted, [("di2_ch1", "short")])


class PairingTests(unittest.IsolatedAsyncioTestCase):
    def test_auth_errors_recognised(self):
        for text in ("Protocol Error 0x05: Insufficient Authentication",
                     "Could not write: 0x80650005", "insufficient encryption", "Protocol Error 0x0F"):
            self.assertTrue(is_auth_error(RuntimeError(text)), text)
        for text in ("Device not found", "Protocol Error 0x0E: Unlikely error", "timeout"):
            self.assertFalse(is_auth_error(RuntimeError(text)), text)

    async def test_macos_pairs_through_the_system_prompt(self):
        self.assertEqual(await pair("4C9A-UUID", "000000", platform="darwin"), "system")

    async def test_windows_address_checked(self):
        with self.assertRaises(PairingError):
            from swift_click.ble.pairing import _address_value
            _address_value("not-an-address")
        from swift_click.ble.pairing import _address_value
        self.assertEqual(_address_value("AA:BB:CC:DD:EE:FF"), 0xAABBCCDDEEFF)


class DevicesSettingTests(unittest.TestCase):
    def test_default_listens_to_the_click_only(self):
        config = validate(copy.deepcopy(DEFAULT))
        self.assertEqual(config["devices"], "click")
        self.assertTrue(uses_click(config))
        self.assertFalse(uses_di2(config))
        self.assertEqual(active_keys(config), ("a", "b", "y", "z", "plus"))

    def test_three_modes(self):
        config = validate(copy.deepcopy(DEFAULT))
        config["devices"] = "di2"
        self.assertEqual(active_keys(config), DI2_BUTTON_KEYS)
        config["di2"]["input"] = "dfly"
        self.assertEqual(active_keys(config), DI2_CHANNEL_KEYS)
        config.update(devices="both", model="click_v1")
        self.assertEqual(active_keys(config), ("plus", "minus") + DI2_CHANNEL_KEYS)

    def test_invalid_values_rejected(self):
        for change in (lambda c: c.update(devices="left_click"),
                       lambda c: c["di2"].update(input="wired"),
                       lambda c: c["di2"].update(passkey="12345"),
                       lambda c: c["di2"].update(passkey="12345a"),
                       lambda c: c["di2"].update(extra=True),
                       lambda c: c.update(di2="RDR8150")):
            config = copy.deepcopy(DEFAULT)
            change(config)
            with self.assertRaises(ValueError):
                validate(config)

    def test_hold_on_di2_keeps_the_repeatable_rule(self):
        config = copy.deepcopy(DEFAULT)
        config["buttons"]["di2_left_outer"]["hold"] = "shift_up"
        with self.assertRaises(ValueError):
            validate(config)
        config["buttons"]["di2_left_outer"]["hold"] = "whoosh_left"
        self.assertEqual(validate(config)["buttons"]["di2_left_outer"]["hold"], "whoosh_left")

    def test_saved_satellite_keys_are_dropped(self):
        config = copy.deepcopy(DEFAULT)
        for section, value in (("buttons", {"short": "shift_up", "double": "none", "long": "none", "hold": "none"}),
                               ("enabled", {"short": True, "double": False, "long": False, "hold": False})):
            config[section]["di2_left_sat"] = copy.deepcopy(value)
            config[section]["di2_right_sat"] = copy.deepcopy(value)
        result = validate(config)
        for section in ("buttons", "enabled"):
            self.assertFalse(any(key.endswith("_sat") for key in result[section]))
        self.assertEqual(result["buttons"]["di2_left_outer"], DEFAULT["buttons"]["di2_left_outer"])

    def test_schema_six_migrates_with_a_backup(self):
        old = copy.deepcopy(DEFAULT)
        old["schema"] = 6
        for name in ("devices", "di2"):
            del old[name]
        for section in ("buttons", "enabled"):
            for key in DI2_KEYS:
                del old[section][key]
        old.update(address="kept-click")
        old["buttons"]["y"]["short"] = "shift_up"
        with tempfile.TemporaryDirectory() as folder, patch("swift_click.ble.controller.CONFIG",
                                                            Path(folder) / "controller.json"):
            path = Path(folder) / "controller.json"
            raw = json.dumps(old).encode()
            path.write_bytes(raw)
            controller = Controller(Mock())
            self.assertEqual(controller.config["schema"], CURRENT_SCHEMA)
            self.assertEqual(controller.config["address"], "kept-click")
            self.assertEqual(controller.config["devices"], "click")
            self.assertEqual(controller.config["buttons"]["y"]["short"], "shift_up")
            self.assertEqual(set(controller.config["buttons"]) & set(DI2_KEYS), set(DI2_KEYS))
            self.assertEqual(controller.config["di2"]["passkey"], "000000")
            self.assertEqual(path.with_name("controller.pre-v7.json").read_bytes(), raw)
            self.assertEqual(json.loads(path.read_text(encoding="utf8"))["schema"], CURRENT_SCHEMA)


class ControllerTests(unittest.IsolatedAsyncioTestCase):
    async def test_di2_settings_locked_while_connected(self):
        with tempfile.TemporaryDirectory() as folder, patch("swift_click.ble.controller.CONFIG",
                                                            Path(folder) / "controller.json"):
            controller = Controller(Mock())
            controller.di2.task = asyncio.create_task(asyncio.sleep(10))
            config = copy.deepcopy(controller.config)
            config["di2"]["passkey"] = "111111"
            with self.assertRaises(ValueError):
                controller.save(config)
            # Assignments still save while the Di2 is connected.
            config = copy.deepcopy(controller.config)
            config["buttons"]["di2_right_outer"]["short"] = "shift_up"
            controller.save(config)
            self.assertIs(controller.di2_router.config, controller.config)
            await controller.stop()
            self.assertFalse(controller.di2.running)
            self.assertEqual(controller.status()["di2"]["state"], "Disconnected")

    async def test_stop_click_leaves_the_di2_running(self):
        with tempfile.TemporaryDirectory() as folder, patch("swift_click.ble.controller.CONFIG",
                                                            Path(folder) / "controller.json"):
            controller = Controller(Mock())
            controller.di2.task = asyncio.create_task(asyncio.sleep(10))
            await controller.stop_click()
            self.assertTrue(controller.di2.running)
            await controller.stop()


if __name__ == "__main__":
    unittest.main()
