"""Shimano Di2 link: finds the rear derailleur, opens button mode or D-Fly, routes presses.

Button mode logs in to the E-TUBE service and opens the same session as E-TUBE
PROJECT: while it lasts the derailleur does not shift and its levers report
every switch. Swift Click leaves the way E-TUBE does (its last command, then
the link closes) and the derailleur shifts normally again. Nothing is stored
on the Di2. D-Fly reads the four channels a rider assigned in E-TUBE, without
stopping shifting; a wired 11-speed system relays presses only that way.
Protocol details and sources: swift_click/ble/etube.py.

Discovery: a 12-speed rear derailleur advertises as RDR + model (RDR8150) with
Shimano's company ID 0x044A and service 0x18EF; the wired system's wireless
unit as EWWU111. Shimano power meters (FCR...) also carry 0x18FF and are
skipped. Wired-unit firmware is 4.7.x, wireless derailleurs 4.0.x to 4.4.x
(public notes from OpenBikeControl contributors, facts only).
"""
import asyncio
import logging
import time
from collections import deque

from bleak import BleakClient, BleakScanner

from swift_click.ble import etube, radio
from swift_click.ble.pairing import PairingError, is_auth_error, pair, system_pairing_hint
from swift_click.core.settings import enabled_gestures

LOG = logging.getLogger("swift_click.ble.di2")
NAME_PREFIXES = ("RDR", "EWWU")
EXCLUDED_PREFIXES = ("FCR",)
REPLY_TIMEOUT_S = 3
CLOSE_TIMEOUT_S = 2
OPENER_TIMEOUT_S = 12  # its pauses add up to about 6 s
HEALTH_INTERVAL_S = 15
# Time a login verdict may still arrive after the link dropped.
DROP_GRACE_S = .2
# Raw notifications written to the log per connection, to check frame formats on a real bike.
FRAME_LOG_LIMIT = 400
# Login writes rejected this many times in a row: stop and say so instead of searching forever.
MAX_LOGIN_REFUSALS = 3
LOGIN_REFUSED = ("The Di2 refused the login · press the button on the rear derailleur, "
                 "check the passkey set in E-TUBE PROJECT, then click Connect")
# Only the rider can remove a pairing Windows already has: asking again changes nothing.
OLD_PAIRING = ("Windows kept an old pairing · remove the Di2 in Windows Settings › Bluetooth & devices, "
               "then click Connect")
STILL_REFUSED = "The Di2 still refuses access after pairing · trying again"
SIDE_LABELS = {"left": "Left", "right": "Right"}
SWITCH_LABELS = {"outer": "outer paddle", "inner": "inner paddle", "hood": "hood button"}


def key_label(key):
    """Short English label of a Di2 key, translated by the interface."""
    if key.startswith("di2_ch"):
        return "Channel " + key[-1]
    _, side, switch = key.split("_", 2)
    return f"{SIDE_LABELS[side]} {SWITCH_LABELS[switch]}"


def is_di2(device, advertisement):
    name = (advertisement.local_name or device.name or "").strip().upper()
    if name.startswith(EXCLUDED_PREFIXES):
        return False
    if name.startswith(NAME_PREFIXES):
        return True
    services = {uuid.lower() for uuid in (advertisement.service_uuids or ())}
    return etube.DFLY_SERVICE in services


def wired_unit(firmware, name=""):
    return (firmware or "").startswith("4.7.") or (name or "").upper().startswith("EWWU")


class Reconnect(Exception):
    """Pairing succeeded: open a fresh link right away."""


class Di2Link:
    def __init__(self, owner, router):
        self.owner = owner
        self.router = router
        self.task = None
        self.queue = asyncio.Queue(maxsize=256)
        self.buttons = etube.ButtonState()
        self.dfly = etube.DflyDecoder()
        self.dfly_held = set()
        self.frames = deque(maxlen=60)
        self.shutdown_lock = asyncio.Lock()
        self.reset_state()
        self.state = "Ready · click Connect"

    def reset_state(self):
        self.connected = False
        self.mode = None
        self.firmware = None
        self.battery = None
        self.problem = None
        self.trouble = None  # Why no link is possible for now, while it keeps trying.
        self.last_input = None
        self.last_pressed = ()
        self.connected_at = None
        self.paired_this_run = False
        self.old_pairing = False  # Windows already had the pairing when this run asked for it.
        self.frames_logged = 0

    @property
    def config(self):
        return self.owner.config

    @property
    def settings(self):
        return self.config["di2"]

    def event(self, text):
        self.owner.event("Di2 · " + text)

    async def scan(self, timeout=5):
        with radio.in_words():
            found = await BleakScanner.discover(timeout=timeout, return_adv=True)
        return [{"address": device.address,
                 "name": (advertisement.local_name or device.name or "Di2").strip()}
                for device, advertisement in found.values() if is_di2(device, advertisement)]

    def start(self):
        if not self.settings["address"]:
            raise ValueError("Find the Di2 before connecting")
        if self.shutdown_lock.locked():
            raise ValueError("Still disconnecting the Di2; try again in a moment")
        if not self.task or self.task.done():
            self.reset_state()
            self.task = asyncio.create_task(self.run())

    @property
    def running(self):
        return bool(self.task and not self.task.done())

    async def stop(self):
        self.router.reset()
        async with self.shutdown_lock:
            if self.task:
                if not self.task.cancelling():
                    self.task.cancel()
                await asyncio.shield(asyncio.gather(self.task, return_exceptions=True))
            self.task = None
            self.connected = False
            self.state = "Disconnected"

    async def run(self):
        refusals = 0
        try:
            while True:
                delay = 1
                try:
                    await self.connect_once()
                    refusals = 0
                    self.event(f"disconnected after {int(time.time() - (self.connected_at or time.time()))} s · "
                               "reconnecting")
                except asyncio.CancelledError:
                    raise
                except Reconnect:
                    delay = .2
                except etube.LoginError as exc:
                    self.state = str(exc)
                    self.event(str(exc))
                    refusals = refusals + 1 if exc.refused else 0
                    if refusals >= MAX_LOGIN_REFUSALS:
                        self.problem = "refused"
                        self.state = LOGIN_REFUSED
                        self.event(LOGIN_REFUSED)
                        return
                    if exc.wrong_passkey:
                        self.problem = "passkey"
                        return  # Retrying the same passkey would only be refused again.
                except PairingError as exc:
                    self.problem = "pairing"
                    self.state = str(exc)
                    self.event(str(exc))
                    return
                except Exception as exc:
                    trouble = radio.problem(exc) or (STILL_REFUSED if self.paired_this_run and is_auth_error(exc)
                                                     else None)
                    if trouble is None or trouble != self.trouble:  # Said once, not at every try.
                        self.event(trouble or ("The Di2 did not respond in time" if isinstance(exc, TimeoutError)
                                               else str(exc) or type(exc).__name__))
                    self.trouble = trouble
                    if trouble:
                        delay = radio.RETRY_S
                finally:
                    self.connected = False
                    self.release_all()
                if self.problem is None:
                    self.state = self.trouble or "Searching for the Di2 · press a shifter to wake it"
                await asyncio.sleep(delay)
        finally:
            self.connected = False
            self.trouble = None
            self.release_all()

    def release_all(self):
        self.router.reset()
        self.buttons.reset()
        self.dfly.reset()
        self.dfly_held.clear()

    async def connect_once(self):
        self.state = self.trouble or "Connecting to the Di2…"
        address = self.settings["address"].upper()

        def selected(device, _advertisement):
            if self.trouble != STILL_REFUSED:
                self.trouble = None  # A device was heard: Bluetooth is on.
            return device.address.upper() == address
        device = await BleakScanner.find_device_by_filter(selected, timeout=8)
        if device is None:
            raise RuntimeError("Di2 not found · press a shifter to wake it")
        disconnected = asyncio.Event()
        while not self.queue.empty():
            self.queue.get_nowait()
        async with BleakClient(device, timeout=15, disconnected_callback=lambda _: disconnected.set()) as client:
            self.firmware = await self.read_text(client, etube.FIRMWARE_CHAR)
            self.battery = await self.read_battery(client)
            LOG.info("Di2 %s firmware %s, mode %s", self.settings["name"] or "?", self.firmware or "unknown",
                     self.settings["input"])
            mode = self.settings["input"]
            if mode == "buttons" and wired_unit(self.firmware, self.settings["name"]):
                mode = "dfly"
                self.event("wired system: its presses come through D-Fly channels only")
            self.mode = mode
            try:
                if mode == "buttons":
                    await self.open_button_mode(client, disconnected)
                else:
                    await client.start_notify(etube.DFLY_SWITCH, self.notification(etube.DFLY_SWITCH))
            except (etube.LoginError, asyncio.CancelledError):
                raise
            except Exception as exc:
                if is_auth_error(exc) and self.old_pairing:
                    raise PairingError(OLD_PAIRING) from exc
                if is_auth_error(exc) and not self.paired_this_run:
                    await self.pair(device.address)
                    raise Reconnect() from exc
                raise
            if self.old_pairing:
                # That pairing works after all: a refusal later on starts again from here.
                self.paired_this_run = self.old_pairing = False
            self.connected = True
            self.trouble = None
            self.connected_at = time.time()
            self.state = "Di2 connected · waiting for button input"
            if mode == "buttons":
                self.event(f"button mode on, firmware {self.firmware or 'unknown'} · shifting resumes when "
                           "Swift Click disconnects")
            else:
                self.event(f"D-Fly channels, firmware {self.firmware or 'unknown'}")
            try:
                await self.session(client, disconnected)
            finally:
                # Also on stop() and on quitting: the task is cancelled once, so this await still runs.
                if mode == "buttons" and not disconnected.is_set():
                    await self.close_button_mode(client)

    async def pair(self, address):
        self.paired_this_run = True
        self.state = "Pairing with the Di2…"
        result = await pair(address, self.settings["passkey"])
        if result == "system":
            raise PairingError(system_pairing_hint())
        self.old_pairing = result == "already"
        self.event("paired" if result == "paired" else "already paired")

    async def read_text(self, client, characteristic):
        try:
            return bytes(await client.read_gatt_char(characteristic)).decode(errors="replace").rstrip("\0") or None
        except Exception:
            return None

    async def read_battery(self, client):
        try:
            value = await asyncio.wait_for(client.read_gatt_char(etube.BATTERY_CHAR), 5)
        except Exception:
            return self.battery
        return value[0] if value and value[0] <= 100 else self.battery

    async def write(self, client, characteristic, data):
        await client.write_gatt_char(characteristic, etube.guard_write(characteristic, data), response=True)

    async def open_button_mode(self, client, disconnected):
        replies = asyncio.Queue()
        # E-TUBE PROJECT's order: read the challenge, subscribe to the verdicts, then write.
        nonce = bytes(await client.read_gatt_char(etube.AUTH_NONCE))
        await client.start_notify(etube.AUTH_CONTROL, lambda _, data: replies.put_nowait(bytes(data)))
        first, second = etube.login_frames(nonce, self.settings["passkey"])
        self.state = "Logging in to the Di2…"
        for step, frame in ((1, first), (2, second)):
            nak = None
            try:
                await self.write(client, etube.AUTH_CONTROL, frame)
            except Exception as exc:
                if is_auth_error(exc):
                    raise
                # An RD-R8150 (firmware 4.1.0.0) answers every login write with ATT error 0x80, E-TUBE
                # PROJECT's writes too, yet checks it and sends the verdict by indication: wait for it.
                LOG.info("Di2 login step %d write answered with %s; waiting for the verdict", step, exc)
                nak = exc
            await self.login_reply(replies, step, disconnected, nak)
        opener = asyncio.ensure_future(self.send_opener(client))
        try:
            await asyncio.shield(opener)
        except BaseException:
            # A derailleur left halfway through the opener may keep refusing to shift. On stop() the
            # opener is finished first; a refused write ends it there. Then the closing command.
            if not opener.done():
                await asyncio.wait({opener}, timeout=OPENER_TIMEOUT_S)
                opener.cancel()
                await asyncio.gather(opener, return_exceptions=True)
            if not disconnected.is_set():
                await self.close_button_mode(client)
            raise
        # Paddle presses made meanwhile would all arrive now, late and at once.
        while not self.queue.empty():
            self.queue.get_nowait()

    async def send_opener(self, client):
        await self.write(client, *etube.COMMAND_MODE)
        for characteristic in etube.RESPONSES:
            await client.start_notify(characteristic, self.notification(characteristic))
        for characteristic, data in etube.SESSION_OPENER:
            await self.write(client, characteristic, data)
            # E-TUBE leaves each command time to answer before the next one.
            await asyncio.sleep(etube.pause_after(data))

    async def close_button_mode(self, client):
        """Send E-TUBE PROJECT's last command before the link closes, so the derailleur shifts again."""
        try:
            for characteristic, data in etube.SESSION_CLOSER:
                await asyncio.wait_for(self.write(client, characteristic, data), CLOSE_TIMEOUT_S)
            LOG.info("Di2 button mode closed")
        except Exception as exc:
            LOG.info("Di2 button mode not closed cleanly: %s", exc)

    async def login_reply(self, replies, step, disconnected, nak=None):
        """Wait for the 10 0s 0r verdict of login step `step`. `nak` is the error the write itself got."""
        deadline = time.monotonic() + REPLY_TIMEOUT_S
        while True:
            remaining = deadline - time.monotonic()
            if disconnected.is_set():
                # After a wrong passkey the Di2 sends 10 01 02 and closes the link a few tens of
                # milliseconds later: a verdict already on its way still counts.
                remaining = min(remaining, DROP_GRACE_S)
            elif remaining <= 0:
                remaining = 0
            try:
                frame = await asyncio.wait_for(replies.get(), max(min(remaining, .25), 0))
            except TimeoutError:
                frame = None
            if frame is None:
                if nak is not None and (disconnected.is_set() or time.monotonic() >= deadline):
                    raise etube.LoginError(f"The Di2 refused login step {step}", refused=True) from nak
                if disconnected.is_set():
                    # Only an explicit refusal (below) proves a wrong passkey: a link that drops before any
                    # reply can be a weak signal or a sleeping Di2, so it is retried.
                    raise etube.LoginError("The Di2 disconnected during the login · retrying")
                if time.monotonic() >= deadline:
                    raise etube.LoginError("The Di2 did not answer the login · press a shifter and try again")
                continue
            reply = etube.login_reply(frame)
            if reply is None or reply[0] != step:
                continue
            if not reply[1]:
                raise etube.LoginError("Wrong Di2 passkey · change it on the Controller page", wrong_passkey=True)
            return

    def notification(self, source):
        def received(_, data):
            data = bytes(data)
            self.frames.append(f"{time.strftime('%H:%M:%S')} {source[4:8]} {data.hex(' ')}")
            if self.frames_logged < FRAME_LOG_LIMIT:
                self.frames_logged += 1
                LOG.info("Di2 frame %s: %s", source[4:8], data.hex(" "))
            try:
                self.queue.put_nowait((source, data))
            except asyncio.QueueFull:
                self.release_all()
                self.event("too many notifications: button states reset")
        return received

    async def session(self, client, disconnected):
        tasks = [asyncio.create_task(self.receive()),
                 asyncio.create_task(self.check_connection(client)),
                 asyncio.create_task(disconnected.wait())]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        finally:
            self.release_all()
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def check_connection(self, client, interval=HEALTH_INTERVAL_S):
        while True:
            await asyncio.sleep(interval)
            value = await asyncio.wait_for(client.read_gatt_char(etube.BATTERY_CHAR), 5)
            if value and value[0] <= 100:
                self.battery = value[0]

    async def receive(self):
        while True:
            source, data = await self.queue.get()
            if self.mode == "buttons":
                if source == etube.PCE_RESPONSE:
                    pressed = self.buttons.feed(data)
                    if pressed is not None:
                        await self.deliver(pressed)
            elif source == etube.DFLY_SWITCH:
                for key, kind in self.dfly.feed(data):
                    await self.dfly_event(key, kind)

    async def deliver(self, pressed, started=None):
        self.last_input = time.time()
        if pressed:
            self.last_pressed = tuple(sorted(pressed))
        self.state = "Button input"
        await self.router.update(set(pressed), started)

    async def tap(self, key):
        await self.deliver(self.dfly_held | {key})
        await self.deliver(set(self.dfly_held))

    async def dfly_event(self, key, kind):
        """Turn D-Fly events, already classified by the Di2, into presses for the router."""
        if kind == "short":
            await self.tap(key)
        elif kind == "double":
            # Some systems report the first press, then the double; others only the double.
            if enabled_gestures(self.config, key)["double"] and key not in self.router.pending:
                await self.tap(key)
            await self.tap(key)
        elif kind == "long":
            if key not in self.dfly_held:
                self.dfly_held.add(key)
                long_s = self.router.press_timings()["long_ms"] / 1000
                # The Di2 reports a long press once it has lasted; date it back.
                await self.deliver(set(self.dfly_held), {key: self.router.clock() - long_s})
        elif kind == "release" and key in self.dfly_held:
            self.dfly_held.discard(key)
            await self.deliver(set(self.dfly_held))

    def forget(self):
        di2 = dict(self.settings, address="", name="")
        self.owner.save(dict(self.config, di2=di2))
        self.event("forgotten")

    def status(self):
        return {"connected": self.connected, "state": self.state, "running": self.running,
                "mode": self.mode, "input": self.settings["input"], "firmware": self.firmware,
                "battery": self.battery, "problem": self.problem, "trouble": self.trouble, "name": self.settings["name"],
                "address": self.settings["address"], "last_input": self.last_input,
                "pressed": list(self.router.held), "last_pressed": list(self.last_pressed),
                "seen": sorted(self.buttons.seen)}
