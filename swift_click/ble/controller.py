"""Zwift Click V2 / Click V1 BLE input and exclusive configurable gesture routing.

The Shimano Di2 has its own link (swift_click/ble/di2.py) and its own PressRouter;
both routers deliver through Controller.emit, so actions behave the same.

Wire format references: the Zwift protobuf definitions (zwift.pb.dart and
zwift.pbenum.dart) published by OpenBikeControl contributors (active-low buttonMap, field 1).
The left Click V2 minus mask is 0x100, verified against the actual 1.2.0
controller's packet 23 08 ff fd ff ff 0f; Ride enum names differ.
Only the right Click V2 pod (0x0A) is supported: the left pod (0x0B) stays
locked until Zwift's server signs its daily challenge, so it is reported, not used.
Click V1 (manufacturer byte 0x09) uses the same GATT service and RideOn handshake
but reports 0x37 + ClickKeyPadStatus: field 1 plus, field 2 minus, ON (0) pressed,
an absent field keeping the protobuf default ON. Same public sources: their Click V1
device handler (zwift_click.dart) and zwift.pb.dart.
"""
import asyncio
import contextlib
import copy
import hashlib
import json
import logging
import re
import sys
import threading
import time
from collections import deque

from bleak import BleakClient, BleakScanner

from swift_click.core import riding_app
from swift_click.core.paths import config_dir, install_root
from swift_click.mywhoosh.ride_bar import ACTIONS as RIDE_BUTTONS
from swift_click.system.media_controls import MEDIA_KEYS, send_media_key
from swift_click.ble import radio
from swift_click.ble.oad import cancel_session, image_status, open_session
from swift_click.core.settings import (
    ACTIONS,
    ASSIGNABLE,
    CURRENT_SCHEMA,
    DEFAULT,
    RIGHT_KEYS,
    TIMING_DEFAULTS,
    action_id,
    enabled_gestures,
    model_keys,
    validate,
    write_config,
)

LOG = logging.getLogger("swift_click.ble")
WRITE_CHAR = "00000003-19ca-4651-86e5-fa29dcdd09d1"
BATTERY_CHAR = "00002a19-0000-1000-8000-00805f9b34fb"
# Right Click V2 active-low masks; the Click V1 minus has no mask (0x37 message).
BUTTONS = {"minus": (0, "−"), "a": (16, "A"), "b": (32, "B"), "y": (64, "Y"),
           "z": (128, "Z"), "plus": (4096, "+")}
# Manufacturer-data byte after Zwift's company ID 0x094A (2378).
ZWIFT_COMPANY = 2378
CLICK_V1, CLICK_V2_RIGHT, CLICK_V2_LEFT = 0x09, 0x0A, 0x0B
SUPPORTED_KINDS = {CLICK_V2_RIGHT: "click_v2_right", CLICK_V1: "click_v1"}
LEFT_POD_MESSAGE = ("Click V2 left side found: it needs Zwift's daily unlock. "
                    "Press a button on the right side instead.")
BUTTON_MESSAGES = (b"\x23", b"\x37")
KEEP_AWAKE_ENDED = "Keep awake ended · preventive reconnection"
# The controller ends an OAD session about 15 s after it opens (08 05) but stays awake while its
# status is read every 15 s, and a new session is opened every three minutes. With one session per
# Connect (29/11 to 16/12/2026), preventive reconnection dropped the link for about 6 s every 52 s.
OAD_RENEW_S = 180
# OpenBikeControl navigation Left/Right. Used when MyWhoosh advertises them, so
# junction choices no longer depend on keyboard focus. Keyboard A / D remain the fallback.
# OpenBikeControl Steer Left/Right; 0x12/0x13 only navigate menus or look around.
ROUTE_BUTTONS = {"whoosh_left": 0x18, "whoosh_right": 0x19}
CONFIG = config_dir() / "controller.json"


def varint(data, pos):
    value = 0
    for shift in range(0, 70, 7):
        if pos >= len(data):
            raise ValueError("Truncated varint")
        byte = data[pos]
        pos += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, pos
    raise ValueError("Varint too long")


def decode_click_v1(packet):
    """Pressed + / - from a Click V1 0x37 ClickKeyPadStatus notification."""
    states = {1: 0, 2: 0}  # Protobuf default ON (0): an omitted button is pressed.
    pos = 1
    while pos < len(packet):
        tag, pos = varint(packet, pos)
        field, wire = tag >> 3, tag & 7
        if wire == 0:
            value, pos = varint(packet, pos)
            if field in states:
                states[field] = value
        elif wire == 2:
            size, pos = varint(packet, pos)
            pos += size
        elif wire in (1, 5):
            pos += 8 if wire == 1 else 4
        else:
            raise ValueError("Unknown protobuf field")
        if pos > len(packet):
            raise ValueError("Truncated field")
    return {name for field, name in ((1, "plus"), (2, "minus")) if states[field] == 0}


def decode_buttons(packet, model="click_v2_right"):
    if model == "click_v1":
        return decode_click_v1(packet) if packet and packet[0] == 0x37 else None
    if not packet or packet[0] != 0x23:
        return None
    pos = 1
    while pos < len(packet):
        tag, pos = varint(packet, pos)
        field, wire = tag >> 3, tag & 7
        if wire == 0:
            value, pos = varint(packet, pos)
            if field == 1:
                return {name for name in RIGHT_KEYS if value & BUTTONS[name][0] == 0}
        elif wire == 2:
            size, pos = varint(packet, pos)
            pos += size
        elif wire in (1, 5):
            pos += 8 if wire == 1 else 4
        else:
            raise ValueError("Unknown protobuf field")
        if pos > len(packet):
            raise ValueError("Truncated field")
    return None


class PressRouter:
    def __init__(self, emit, config, *, clock=time.monotonic, long_s=.650, hold_s=1.5, double_s=.300):
        self.emit, self.config = emit, config
        self.clock, self.long_s, self.hold_s = clock, long_s, hold_s
        self.double_s = double_s
        self.held = {}
        self.pending = {}
        self.blocked = set()
        self.jobs = set()
        self.stops = set()
        # When each key was last pressed, so the interface can light its card even for a quick tap.
        self.pressed_at = {}

    def launch(self, coroutine):
        task = asyncio.create_task(coroutine)
        self.jobs.add(task)
        task.add_done_callback(self.jobs.discard)
        return task

    def press_timings(self):
        timing = copy.deepcopy(self.config.get('timings',TIMING_DEFAULTS))
        for key,value,default in (('long_ms',self.long_s,.650),('hold_ms',self.hold_s,1.5),('double_ms',self.double_s,.300)):
            if value != default:
                timing[key]=round(value*1000)
        return timing

    async def update(self, pressed, started=None):
        """Feed the complete set of pressed keys.

        started may give a press time for a key just pressed, when the device
        reports a press late (a Di2 D-Fly long press, for instance)."""
        self.blocked.intersection_update(pressed)
        for key in list(self.held):
            if key not in pressed:
                state = self.held.pop(key)
                state["stop"].set()
                state["task"].cancel()
                released = self.clock()
                if state["repeating"]:
                    continue
                flags = state["enabled"]
                kind = "hold" if flags["hold"] and released >= state["start"] + state['timing']['hold_ms']/1000 else "long" if flags["long"] and released >= state["start"] + state['timing']['long_ms']/1000 else "short"
                if released < state["start"] + state['timing']['long_ms']/1000 and (flags["double"] or state["first"]):
                    if state["second"]:
                        self.send(key,"double",state["first"])
                    else:
                        state["released"] = released
                        self.pending[key] = state
                        state["timer"] = self.launch(self.finish_simple(key,state))
                elif flags[kind]:
                    self.send(key,kind,state)
        for key in pressed - self.blocked:
            if key not in self.held:
                self.pressed_at[key] = self.clock()
                if key not in self.config["buttons"]:
                    continue
                first = self.pending.pop(key,None)
                flags = enabled_gestures(self.config,key)
                second = first is not None and self.clock() <= first["released"] + first['timing']['double_ms']/1000
                if first:
                    first["timer"].cancel()
                    if not second:
                        self.send(key,"short",first)
                state = {"start":(started or {}).get(key,self.clock()), "mapping":copy.deepcopy(self.config["buttons"][key]),
                         "timing":copy.deepcopy(first['timing'] if second else self.press_timings()),
                         "enabled":flags, "second":second, "first":first if second else None,
                         "repeating":False, "stop":threading.Event()}
                self.held[key] = state
                state["task"] = self.launch(self.repeat(key,state))

    def send(self, key, kind, state):
        if state["enabled"][kind]:
            stop = threading.Event()
            stop.released = True
            self.launch(self.deliver(key,kind,state["mapping"].get(kind,"none"),stop))

    async def finish_simple(self, key, state):
        await asyncio.sleep(max(0,state["released"] + state['timing']['double_ms']/1000 - self.clock()))
        if self.pending.get(key) is state:
            del self.pending[key]
            self.send(key,"short",state)

    async def deliver(self, key, kind, binding, stop):
        if action_id(binding) == "none" or stop.is_set():
            return True
        self.stops.add(stop)
        try:
            result = await self.emit(key,kind,binding,stop)
            if result is False:
                self.reset(suppress=True)
            return result
        finally:
            self.stops.discard(stop)

    async def repeat(self, key, state):
        action = state["mapping"].get("hold","none")
        if not state["enabled"]["hold"]:
            return
        await asyncio.sleep(state['timing']['hold_ms']/1000)
        if self.held.get(key) is not state:
            return
        state["repeating"] = True
        if action == "none":
            return
        interval = state['timing']['volume_repeat_ms' if action in ("volume_down","volume_up") else 'video_repeat_ms']/1000
        while self.held.get(key) is state and not state["stop"].is_set():
            if await self.deliver(key,"hold",action,state["stop"]) is False:
                return
            if action in ("whoosh_left","whoosh_right"):
                return  # The focus service owns key-down until this press is released.
            await asyncio.sleep(interval)

    def lit(self, now=None, linger=.45):
        """Keys held, or pressed a moment ago: a tap stays visible long enough to see."""
        now = self.clock() if now is None else now
        return set(self.held) | {key for key, at in self.pressed_at.items() if now - at < linger}

    def reset(self, *, suppress=False):
        self.blocked = set(self.held) if suppress else set()
        for stop in self.stops:
            stop.set()
        for state in self.held.values():
            state["stop"].set()
        for task in list(self.jobs):
            task.cancel()
        self.held.clear()
        self.pending.clear()


def key_label(key):
    """Label of a pressed key in the activity log: a Click letter or a Di2 switch."""
    if key in BUTTONS:
        return BUTTONS[key][1]
    from swift_click.ble.di2 import key_label as di2_label
    return "Di2 · " + di2_label(key)


def address_usable(address, platform=None):
    """Windows names a controller by its MAC address, macOS by a per-Mac UUID."""
    platform = platform or sys.platform
    if platform == "darwin":
        return not re.fullmatch(r"[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}", address)
    if platform == "win32":
        return not re.fullmatch(r"[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}", address)
    return True


class Controller:
    def __init__(self, shifter):
        self.shifter = shifter
        self.input_suspended = False
        self.config = copy.deepcopy(DEFAULT)
        legacy = install_root() / "controller.json"
        source = CONFIG if CONFIG.exists() else legacy
        self.config_error = None
        self.unreadable_source = None
        if source.exists():
            try:
                original = json.loads(source.read_text(encoding="utf-8"))
                self.config = validate(original)
                if original.get("schema",1) < CURRENT_SCHEMA:
                    suffix = f".pre-v{max(2, original.get('schema',1) + 1)}.json"
                    backup = source.with_name(source.stem + suffix)
                    if not backup.exists():
                        with backup.open("xb") as file:
                            file.write(source.read_bytes())
                    write_config(CONFIG,self.config)
            except (ValueError, TypeError, KeyError, OSError, RecursionError) as exc:
                self.unreadable_source = source
                self.config_error = f"Settings could not be read: defaults loaded. {exc or type(exc).__name__}"
        self.events = deque(maxlen=30)
        if not address_usable(self.config["address"]):
            # Settings restored from another system name the controller differently.
            self.config["address"] = ""
            self.event("Controller saved on another system: find it again")
        if not address_usable(self.config["di2"]["address"]):
            self.config["di2"]["address"] = ""
            self.event("Di2 saved on another system: find it again")
        self.state = "Ready · click Connect"
        self.trouble = None  # Why no link is possible for now, shown on the card.
        self.connected = False
        self.model = self.config.get("model", "click_v2_right")
        self.left_pod_seen = False
        self.firmware = None
        self.battery = None
        self.last_input = None
        self.last_command = ""
        self.last_command_error = False
        self.last_pressed = ()
        self.connected_at = None
        self.last_button_at = time.monotonic()
        self.refreshing = False
        self.shutdown_lock = asyncio.Lock()
        self.maintenance_allowed = CONFIG.with_name("maintenance-v1.enabled").exists()
        self.oad_pending = self.oad_marker().exists()
        self.monitor_oad = False
        self.oad_attempted = False
        self.oad_status = ""
        # Set while a link is up, so the switch can be changed without reconnecting.
        self.maintenance_change = None
        self.last_exit_result = ""
        self.gatt_lock = asyncio.Lock()
        self.task = None
        self.queue = asyncio.Queue(maxsize=256)
        self.router = PressRouter(self.emit, self.config)
        from swift_click.ble.di2 import Di2Link
        self.di2_router = PressRouter(self.emit, self.config)
        self.di2 = Di2Link(self, self.di2_router)
        from swift_click.system.window_actions import WindowActions
        self.windows = WindowActions()
        # Set by the desktop window: screenshots and recordings use Qt Multimedia.
        self.capture = None
        # Menu presses in a row each count: one waits for the page read or scroll before it.
        self.menu_turn = asyncio.Lock()
        # Set by the desktop window: switch_profile(key, kind, binding) makes the configuration
        # the binding names active (the next one, a chosen one or Navigation).
        self.switch_profile = None
        if self.config_error:
            self.event(self.config_error)

    def event(self, text):
        LOG.info(text)
        self.events.appendleft(time.strftime("%H:%M:%S") + " · " + text)

    def menu_showing(self):
        showing = getattr(self.windows, "menu_showing", None)
        return showing is not None and showing() is True

    async def menu_stand_in(self, action, kind, stop):
        """A gear press while the menu frame is up steps through the menu instead: the menu action
        done, False when cancelled, None to shift as usual (no frame, or no menu page any more)."""
        from swift_click.mywhoosh.menu_navigation import STAND_INS
        if not action.startswith("shift_") or kind == "hold" or not self.menu_showing():
            return None
        try:
            async with self.menu_turn:
                done = await self.windows.run(STAND_INS[action], copy.deepcopy(self.config), stop)
        except Exception:
            # No menu any more, MyWhoosh closed or out of reach: the gear must still change.
            self.windows.menu.hide()
            return None
        return STAND_INS[action] if done else False

    async def emit(self, key, kind, binding, stop=None):
        stop = stop if stop is not None else threading.Event()
        action = action_id(binding)
        ident, label = ACTIONS[action]
        try:
            if stop.is_set() or self.input_suspended:
                return False
            stand_in = await self.menu_stand_in(action, kind, stop)
            if stand_in:
                ident, label = ACTIONS[stand_in]
            elif stand_in is False:
                return True
            elif action in MEDIA_KEYS:
                def send():
                    if not stop.is_set():
                        send_media_key(action)
                await asyncio.to_thread(send)
            elif action == "key_shortcut":
                from swift_click.system.keyboard_shortcuts import send_shortcut, shortcut_label
                def press():
                    if not stop.is_set():
                        send_shortcut(binding)
                await asyncio.to_thread(press)
                label = shortcut_label(binding)
            elif action in ("profile_next", "profile_go", "profile_navigation"):
                if self.switch_profile is None:
                    raise RuntimeError("Configurations need the Swift Click window")
                label = await self.switch_profile(key, kind, binding)
            elif action.startswith("capture_"):
                if self.capture is None:
                    raise RuntimeError("Captures need the Swift Click window")
                label = await self.capture.run(action, self.config)
            elif (action in ROUTE_BUTTONS and self.config.get("navigation",{}).get("route_via","network") == "network"
                  and self.shifter.supports(ROUTE_BUTTONS[action])):
                ident = ROUTE_BUTTONS[action]
                if kind == "hold" and not getattr(stop,"released",False):
                    sent = await self.shifter.hold(ident, stop)
                else:
                    press_ms = self.config.get("navigation",{}).get("press_ms",500)
                    sent = await self.shifter.shift(ident, state=1, duration=min(press_ms,2000)/1000)
                if not sent:
                    raise RuntimeError(self.shifter.last_error or "No riding app connected")
            elif action in ("seek_forward","seek_back","whoosh_left","whoosh_right","switch_windows","routine","mouse_click","mouse_position",
                            "junction_left","junction_straight","junction_right","junction_next","intensity_down","intensity_up","free_ride",
                            "menu_up","menu_down","menu_left","menu_right","menu_select","menu_back"):
                in_menu = action.startswith("menu_") or action.startswith("junction_") and self.menu_showing()
                async with self.menu_turn if in_menu else contextlib.nullcontext():
                    completed = await self.windows.run(binding,copy.deepcopy(self.config),stop,hold=kind == "hold" and not getattr(stop,"released",False))
                if not completed:
                    return True
            elif (action in RIDE_BUTTONS and riding_app.current() == riding_app.MYWHOOSH
                  and (action == "obc_camera" or self.shifter.supports(ident) is not True)):
                # MyWhoosh takes these on its screen only: press them in the bar of its ride. It does
                # announce the camera, but its command only opens the panel of views.
                from swift_click.system.window_actions import AppNotOpen
                try:
                    completed = await self.windows.run(binding, copy.deepcopy(self.config), stop)
                except AppNotOpen:
                    if ident is None or self.shifter.supports(ident) is not True:
                        raise
                    # MyWhoosh on another device: the command at least opens the panel there.
                    if not await self.shifter.shift(ident, state=1, duration=.1):
                        raise RuntimeError(self.shifter.last_error or "No riding app connected")
                else:
                    ident = None
                    if not completed:
                        return True
            elif ident is not None:
                if self.shifter.supports(ident) is False:
                    raise RuntimeError(f"Not available in {self.shifter.app_name()}")
                if kind == "hold" and not getattr(stop,"released",False):
                    sent = await self.shifter.hold(ident, stop)
                else:
                    sent = await self.shifter.shift(ident,state=1,duration=.1)
                if not sent:
                    raise RuntimeError(self.shifter.last_error or "No riding app connected")
            app = self.shifter.app_name(ident) if ident is not None else ""
            self.last_command = ((f"Sent to {app}" if app else "Sent to the app")
                                 if ident is not None else
                                 "Sent as a keyboard arrow" if action in ROUTE_BUTTONS else "Action completed")
            self.last_command_error = False
            self.event(f"{key_label(key)} · {label}")
            return True
        except Exception as exc:
            self.last_command = str(exc)
            self.last_command_error = True
            self.event(str(exc))
            return False

    def save(self, data):
        config = validate(data)
        if config["address"] != self.config["address"] and (self.oad_pending or (self.task and not self.task.done())):
            raise ValueError("Disconnect before changing controllers")
        di2 = getattr(self, "di2", None)
        if di2 is not None and di2.running and config["di2"] != self.config["di2"]:
            raise ValueError("Disconnect the Di2 before changing its settings")
        if self.unreadable_source is not None:
            # Preserve the original before the first successful replacement.
            import uuid
            backup = self.unreadable_source.with_name("controller.recovery-" + uuid.uuid4().hex + ".json")
            with backup.open("xb") as file:
                file.write(self.unreadable_source.read_bytes())
            self.unreadable_source = None
            self.event(f"Unreadable settings kept as {backup.name}")
        write_config(CONFIG,config)
        self.config_error = None
        self.config = config
        self.router.config = config
        if getattr(self, "di2_router", None) is not None:
            self.di2_router.config = config

    async def scan(self):
        """Supported controllers matching the preferred model.

        self.left_pod_seen records a locked Click V2 left pod so the caller can
        explain why it was not offered."""
        with radio.in_words():
            found = await BleakScanner.discover(timeout=5, return_adv=True)
        preferred = self.config.get("preferred_model", "auto")
        results = []
        self.left_pod_seen = False
        for device, adv in found.values():
            kind = adv.manufacturer_data.get(ZWIFT_COMPANY, b"")[:1]
            if kind == bytes([CLICK_V2_LEFT]):
                self.left_pod_seen = True
            model = SUPPORTED_KINDS.get(kind[0]) if kind else None
            if model and preferred in ("auto", model):
                results.append({"address": device.address, "name": device.name or adv.local_name or "Zwift",
                                "model": model})
        return results

    def forget(self):
        """Clear the saved controller so the next Connect scans again."""
        self.save(dict(self.config, address=""))
        self.event("Controller forgotten")

    def start(self):
        if not self.config["address"]:
            raise ValueError("Find and select the right controller before connecting")
        if self.shutdown_lock.locked():
            raise ValueError("Still disconnecting the controller; try again in a moment")
        if not self.task or self.task.done():
            self.oad_pending = self.oad_marker().exists()
            self.oad_attempted = self.oad_pending
            self.oad_status = "Keep awake needs checking" if self.oad_pending else ""
            self.task = asyncio.create_task(self.run())

    async def stop(self):
        """Disconnect every controller (quit, server shutdown)."""
        di2 = getattr(self, "di2", None)
        if di2 is not None:
            await di2.stop()
        await self.stop_click()

    async def stop_click(self):
        self.router.reset()
        await self.windows.close()
        async with self.shutdown_lock:
            if self.task:
                if not self.task.cancelling():
                    self.task.cancel()
                await asyncio.shield(asyncio.gather(self.task, return_exceptions=True))
            if self.oad_pending:
                # The radio may have dropped just before Quit. Reconnect only
                # to cancel the existing session, never to start another one.
                try:
                    async with asyncio.timeout(12):
                        device = await BleakScanner.find_device_by_filter(
                            lambda d, a: d.address.upper() == self.config["address"].upper()
                            and a.manufacturer_data.get(ZWIFT_COMPANY, b"")[:1] == bytes([CLICK_V2_RIGHT]), timeout=4)
                        if device is None:
                            raise RuntimeError("controller out of range")
                        async with BleakClient(device, timeout=4) as client:
                            await self.finish_oad(client)
                except Exception as exc:
                    self.event(f"OAD exit not confirmed · {exc or type(exc).__name__}")
            self.router.reset()
            self.connected = False
            self.state = "Disconnected"
            # Cleared last: start() is refused until the keep-awake exit is done.
            self.task = None

    async def run(self):
        try:
            while True:
                try:
                    self.state = self.trouble or "Connecting Bluetooth…"
                    # A fresh scan avoids stale Windows GATT device handles.
                    found = {}
                    def selected(device, advertisement):
                        self.trouble = None  # A device was heard: Bluetooth is on.
                        if device.address.upper() != self.config["address"].upper():
                            return False
                        kind = advertisement.manufacturer_data.get(ZWIFT_COMPANY, b"")[:1]
                        if not kind:
                            return False  # Windows can report the name first: the kind comes a moment later.
                        found["kind"] = kind[0]
                        return True
                    device = await BleakScanner.find_device_by_filter(selected, timeout=8)
                    if device is None:
                        raise RuntimeError("Controller not found · press a button to wake it")
                    if found.get("kind") == CLICK_V2_LEFT:
                        raise RuntimeError(LEFT_POD_MESSAGE)
                    model = SUPPORTED_KINDS.get(found.get("kind"))
                    if model is None:
                        raise RuntimeError("Unsupported controller: use a right Click V2 or a Click V1")
                    preferred = self.config.get("preferred_model", "auto")
                    if preferred not in ("auto", model):
                        raise RuntimeError("This controller does not match the chosen model: "
                                           "forget it or choose Auto-detect")
                    if model != self.config.get("model", "click_v2_right"):
                        # Same address, so the saved model was simply unknown or stale.
                        self.save(dict(self.config, model=model))
                    self.model = model
                    disconnected = asyncio.Event()
                    self.refreshing = False
                    async with BleakClient(device, timeout=10, disconnected_callback=lambda _: disconnected.set()) as client:
                        self.firmware = (await client.read_gatt_char("00002a26-0000-1000-8000-00805f9b34fb")).decode(errors="replace")
                        def notification(_, data):
                            # Record arrival before action delivery, so a busy
                            # action queue cannot cause an idle reboot mid-use.
                            if data[:1] in BUTTON_MESSAGES:
                                self.last_button_at = time.monotonic()
                            try:
                                self.queue.put_nowait(bytes(data))
                            except asyncio.QueueFull:
                                self.router.reset()
                                self.event("Too many notifications: button states reset")
                        while not self.queue.empty():
                            self.queue.get_nowait()
                        for suffix in (2, 4):
                            await client.start_notify(f"0000000{suffix}-19ca-4651-86e5-fa29dcdd09d1", notification)
                        await client.write_gatt_char(WRITE_CHAR, b"RideOn", response=False)
                        self.last_button_at = time.monotonic()
                        self.connected = True
                        self.last_pressed = ()
                        self.connected_at = time.time()
                        self.state = "Bluetooth connected · waiting for button input"
                        if self.model == "click_v1":
                            self.event(f"Click V1 connected, firmware {self.firmware}")
                        else:
                            self.event(f"Right controller connected, firmware {self.firmware}")
                        try:
                            await self.prepare_maintenance(client)
                            await self.session(client, disconnected)
                        except asyncio.CancelledError:
                            if self.oad_pending and client.is_connected and not disconnected.is_set():
                                try:
                                    await self.finish_oad(client)
                                except Exception as exc:
                                    self.event(f"OAD exit not confirmed · {exc or type(exc).__name__}")
                            raise
                        if not self.refreshing:
                            self.event(f"Bluetooth disconnected after {int(time.time() - self.connected_at)} s · reconnecting")
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    trouble = radio.problem(exc)
                    if trouble is None or trouble != self.trouble:  # Said once, not at every try.
                        self.event(trouble or ("Bluetooth did not respond in time" if isinstance(exc, TimeoutError)
                                               else str(exc) or type(exc).__name__))
                    self.trouble = trouble
                finally:
                    self.connected = False
                    self.oad_status = ""
                    self.router.reset()
                self.state = self.trouble or "Searching for the controller · press a button if it is asleep"
                await asyncio.sleep(radio.RETRY_S if self.trouble else .5)
        finally:
            self.connected = False
            self.trouble = None
            self.router.reset()

    def set_maintenance(self, enabled):
        marker = CONFIG.with_name("maintenance-v1.enabled")
        if enabled:
            marker.touch()
        else:
            marker.unlink(missing_ok=True)
        self.maintenance_allowed = enabled
        if self.maintenance_change is not None:
            self.maintenance_change.set()

    async def apply_maintenance_changes(self, client):
        """Apply the switch on the live link, without reconnecting."""
        while True:
            await self.maintenance_change.wait()
            self.maintenance_change.clear()
            async with self.gatt_lock:
                if self.maintenance_allowed:
                    if not self.monitor_oad:
                        await self.prepare_maintenance(client)
                elif self.oad_pending:
                    self.monitor_oad = False
                    try:
                        await self.finish_oad(client)
                    except Exception as exc:
                        self.oad_status = "Keep awake not confirmed"
                        self.event(f"OAD exit not confirmed · {exc or type(exc).__name__}")
                else:
                    self.monitor_oad = False
                    self.oad_status = ""

    async def prepare_maintenance(self, client):
        # Keep-awake was qualified on the right Click V2 1.2.0 only.
        supported = self.model == "click_v2_right" and self.firmware.rstrip("\0") == "1.2.0"
        self.oad_attempted = supported and (self.maintenance_allowed or self.oad_pending)
        self.monitor_oad = False
        if not self.oad_attempted:
            return
        self.oad_status = "Checking keep-awake mode…"
        try:
            if self.oad_pending:
                # A marker records a possible start, never proof of a live session.
                # Establish a known idle state before identifying another image.
                await self.finish_oad(client)
            if self.maintenance_allowed:
                await self.activate_maintenance(client)
        except Exception as exc:
            self.oad_status = "Keep awake not confirmed"
            self.event(f"{self.oad_status} · {exc or type(exc).__name__}")

    async def activate_maintenance(self, client):
        await open_session(client, allow_secondary_slot_erase=True,
                           before_identify=self.mark_oad_pending)
        self.oad_started_at = time.monotonic()
        self.last_oad_code = None
        self.monitor_oad = True
        self.oad_status = "Keep awake active"
        self.event("Controller keep-awake enabled")

    async def inspect_maintenance(self, client):
        # TI Get Image Status is read-only with respect to flash. Only an explicit
        # NOT_STARTED warrants a new session; never re-identify on an unknown reply.
        try:
            code = await image_status(client)
            if self.last_oad_code != code:
                self.event(f"Keep-awake check · response 08 {code:02x}")
            self.last_oad_code = code
            if code == 5:
                # The session ended on the controller's side: keep checking, and open a new one
                # every OAD_RENEW_S. A failed opening hands over to preventive reconnection.
                self.oad_status = "Keep awake active"
                if time.monotonic() - self.oad_started_at >= OAD_RENEW_S:
                    try:
                        await self.activate_maintenance(client)
                    except Exception as exc:
                        self.monitor_oad = False
                        self.oad_status = KEEP_AWAKE_ENDED
                        self.event(f"Keep-awake renewal failed · preventive reconnection instead · "
                                   f"{exc or type(exc).__name__}")
            elif code in (0, 6):
                self.oad_status = "Keep awake active" if code == 6 else "Keep awake requested"
            else:
                self.oad_status = "Keep awake not confirmed"
        except Exception as exc:
            self.oad_status = "Keep awake not confirmed"
            self.event(f"OAD check unavailable · {exc or type(exc).__name__}")

    def oad_marker(self):
        identifier = self.config["address"].upper().encode()
        return CONFIG.with_name("oad-" + hashlib.sha256(identifier).hexdigest()[:16] + ".pending")

    async def finish_oad(self, client):
        self.last_exit_result = await cancel_session(client)
        self.clear_oad_pending()
        self.event(self.last_exit_result)

    def mark_oad_pending(self):
        # Record the device before identification, including an interrupted write.
        self.oad_marker().touch()
        self.oad_pending = True

    def clear_oad_pending(self):
        self.oad_marker().unlink(missing_ok=True)
        self.oad_pending = False
        self.oad_status = ""

    async def check_connection(self, client, interval=15):
        # A health check detects a lost link even without a disconnect callback.
        # Neither this read nor periodic RideOn prevented the observed 60s sleep.
        while True:
            await asyncio.sleep(interval)
            async with self.gatt_lock:
                value = await asyncio.wait_for(client.read_gatt_char(BATTERY_CHAR), 5)
                if self.monitor_oad:
                    await self.inspect_maintenance(client)
            if value and value[0] <= 100:
                self.battery = value[0]

    def idle_recovery_due(self, now):
        delay = self.config.get("idle_recovery_s", 45)
        # Never reboot the pod while an action (a long routine, say) is still running:
        # ending the session resets the router, which cancels it midway.
        # An active keep-awake session replaces the preventive reboot.
        return bool(delay and not self.monitor_oad and not self.router.held and not self.router.stops
                    and now - self.last_button_at >= delay)

    async def recover_before_sleep(self, client, interval=1):
        # Documented volatile pod reboot, not a factory reset or firmware write:
        # thomaschampagne/zwiftboard internal/ble/ble.go, resetPod / IdleReset.
        # This avoids deep sleep; it does not provide an uninterrupted BLE link.
        while True:
            await asyncio.sleep(interval)
            if self.idle_recovery_due(time.monotonic()):
                async with self.gatt_lock:
                    # Input may have arrived while a battery read was pending.
                    if not self.idle_recovery_due(time.monotonic()):
                        continue
                    self.refreshing = True
                    self.connected = False
                    self.state = "Preventive reconnection…"
                    self.event("Idle: preventive Bluetooth reconnection")
                    await asyncio.wait_for(client.write_gatt_char(WRITE_CHAR, b"\x18", response=False), 5)
                # Leave time for the reboot to start, then renew subscriptions
                # through a fresh discovery even if Windows misses its callback.
                await asyncio.sleep(.3)
                return

    async def receive(self):
        while True:
            packet = await self.queue.get()
            try:
                pressed = decode_buttons(packet, self.model)
                if pressed is not None:
                    self.last_input = time.time()
                    if pressed:
                        self.last_pressed = tuple(sorted(pressed))
                    self.state = "Button input"
                    await self.router.update(pressed)
                elif packet[:2] == b"\x19\x10" and len(packet) >= 3:
                    self.battery = packet[2]
            except ValueError as exc:
                self.event("Notification ignored: " + str(exc))

    async def session(self, client, disconnected):
        # Keep link monitoring independent of action delivery; react immediately to
        # disconnects or failed writes and clean up every task before reconnect.
        self.maintenance_change = asyncio.Event()
        # The switch may have changed while the link was being set up.
        if (self.maintenance_allowed and not self.oad_attempted) or (self.monitor_oad and not self.maintenance_allowed):
            self.maintenance_change.set()
        tasks = [asyncio.create_task(self.check_connection(client)),
                 asyncio.create_task(self.receive()),
                 asyncio.create_task(disconnected.wait()),
                 asyncio.create_task(self.apply_maintenance_changes(client))]
        # The 0x18 reboot was observed on the Click V2 only; a Click V1 is left to
        # sleep and is found again by the reconnection loop on the next press.
        # It also runs with keep-awake: it waits while a session is active and
        # takes over when the session ends or could not be opened.
        if self.model == "click_v2_right":
            tasks.append(asyncio.create_task(self.recover_before_sleep(client)))
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        finally:
            self.maintenance_change = None
            self.router.reset()
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    def status(self):
        return {"connected": self.connected, "state": self.state, "firmware": self.firmware,
                "battery": self.battery, "last_input": self.last_input, "connected_at": self.connected_at,
                "pressed": list(self.router.held), "last_pressed": list(self.last_pressed),
                "events": list(self.events), "config": self.config,
                "model": self.config.get("model", "click_v2_right"),
                "preferred_model": self.config.get("preferred_model", "auto"),
                "buttons": {k: BUTTONS[k][1] for k in model_keys(self.config)},
                "running": bool(self.task and not self.task.done()),
                "devices": self.config.get("devices", "click"),
                "di2": self.di2.status() if getattr(self, "di2", None) is not None else None,
                "actions": {k: ACTIONS[k][1] for k in ASSIGNABLE}}
