"""Wahoo Direct Connect: OpenBikeControl's Bluetooth service carried over TCP.

TrainingPeaks Virtual finds network controllers this way rather than through the
OpenBikeControl mDNS service. The app discovers one GATT service, enables
notifications on the Button State characteristic and receives the same button
state messages, each wrapped in a characteristic notification."""
import logging
import socket
import struct
import time
import uuid

from zeroconf import ServiceInfo

from swift_click.obc.apps import (APP_INFO_UUID, BUTTON_STATE_UUID, HAPTIC_UUID, SERVICE_UUID, UNNAMED,
                                  parse_app_info)

LOG = logging.getLogger("swift_click")
SERVICE_TYPE = "_wahoo-fitness-tnp._tcp.local."
VERSION = 1
HEADER = struct.Struct(">BBBBH")  # version, message, sequence, response code, payload length
MAX_PAYLOAD = 512
(DISCOVER_SERVICES, DISCOVER_CHARACTERISTICS, READ, WRITE, ENABLE_NOTIFICATIONS,
 NOTIFICATION) = range(1, 7)
# Sent by some apps after discovery; answered with an empty success.
UNNAMED_REQUEST = 0x07
SUCCESS, UNKNOWN_MESSAGE, UNEXPECTED_ERROR, SERVICE_NOT_FOUND, CHARACTERISTIC_NOT_FOUND, NOT_SUPPORTED, WRITE_FAILED = range(7)
PROP_READ, PROP_WRITE, PROP_NOTIFY = 0x01, 0x02, 0x04


def uuid_bytes(text):
    """UUIDs travel as 16 bytes in their written order, not Bluetooth's reversed one."""
    return uuid.UUID(text).bytes


SERVICE = uuid_bytes(SERVICE_UUID)
BUTTON_STATE, HAPTIC, APP_INFO = (uuid_bytes(u) for u in (BUTTON_STATE_UUID, HAPTIC_UUID, APP_INFO_UUID))
CHARACTERISTICS = {BUTTON_STATE: PROP_READ | PROP_NOTIFY, HAPTIC: PROP_WRITE, APP_INFO: PROP_WRITE}
EMPTY_BUTTON_STATE = b"\x01"


def frame(message, sequence, payload=b"", code=SUCCESS):
    return HEADER.pack(VERSION, message, sequence, code, len(payload)) + payload


def identity():
    """Install-stable address, serial and name, so two computers on one network stay apart."""
    node = uuid.getnode()
    mac = "-".join(f"{(node >> shift) & 0xff:02X}" for shift in range(40, -8, -8))
    return mac, f"{node:012X}", f"Swift Click {node & 0xffff:04X}"


def service_info(ip, port, server):
    mac, serial, name = identity()
    return ServiceInfo(SERVICE_TYPE, f"{name}.{SERVICE_TYPE}", addresses=[socket.inet_aton(ip)], port=port,
                       server=server, properties={"ble-service-uuids": SERVICE_UUID, "mac-address": mac,
                                                  "serial-number": serial})


class Link:
    """One Direct Connect app, seen by the Shifter like an OpenBikeControl connection."""

    tunnelled = True  # No status messages: they exist only on the OpenBikeControl TCP link.

    def __init__(self, writer):
        self.writer = writer
        self.notifying = False
        self.info = None

    def write(self, data):
        # Only button states travel inside Direct Connect, as notifications.
        if data[:1] == b"\x01":
            self.writer.write(frame(NOTIFICATION, 0, BUTTON_STATE + bytes(data)))

    async def drain(self):
        await self.writer.drain()

    def close(self):
        self.writer.close()

    def get_extra_info(self, name, default=None):
        return self.writer.get_extra_info(name, default)


def announce(shifter, link):
    """Once notifications are on, the app is a target; an app that never names itself takes every button."""
    shifter.identify(link, link.info or {"id": UNNAMED, "version": "", "buttons": []})
    # An app may wait for a first notification before showing the controller as connected;
    # a button state naming no button changes nothing.
    link.write(EMPTY_BUTTON_STATE)


def answer(shifter, link, message, payload):
    """Response code and payload for one request, and whether the app has just become a target."""
    if message == DISCOVER_SERVICES:
        return SUCCESS, SERVICE, False
    if message == UNNAMED_REQUEST:
        return SUCCESS, b"", False
    if message not in (DISCOVER_CHARACTERISTICS, READ, WRITE, ENABLE_NOTIFICATIONS):
        return UNKNOWN_MESSAGE, b"", False
    if len(payload) < 16:
        return UNEXPECTED_ERROR, b"", False
    target, value = payload[:16], payload[16:]
    if message == DISCOVER_CHARACTERISTICS:
        if target != SERVICE:
            return SERVICE_NOT_FOUND, b"", False
        return SUCCESS, SERVICE + b"".join(c + bytes([p]) for c, p in CHARACTERISTICS.items()), False
    if target not in CHARACTERISTICS:
        return CHARACTERISTIC_NOT_FOUND, b"", False
    if message == READ:
        if target != BUTTON_STATE:
            return NOT_SUPPORTED, b"", False
        return SUCCESS, target + EMPTY_BUTTON_STATE, False
    if message == WRITE:
        if target == APP_INFO:
            try:
                link.info = parse_app_info(value)
            except (ValueError, UnicodeDecodeError) as exc:
                LOG.info("Direct Connect application information refused: %s", exc)
                return WRITE_FAILED, b"", False
            return SUCCESS, target, link.notifying
        if target == HAPTIC:
            return SUCCESS, target, False  # Haptic feedback, not implemented.
        return NOT_SUPPORTED, b"", False
    # A request without its on/off byte means on. Notifications asked on another characteristic
    # are accepted too: refusing them can stop an app before it subscribes to the buttons, and
    # button states only ever travel on Button State.
    enable = not value or value[0] != 0
    if target != BUTTON_STATE:
        LOG.info("Direct Connect notifications %s on %s", "on" if enable else "off", uuid.UUID(bytes=target))
    became = enable and not link.notifying
    link.notifying = enable
    if not enable:
        shifter.app_info.pop(link, None)
    return SUCCESS, target, became


async def serve(shifter, reader, writer):
    sock = writer.get_extra_info("socket")
    if sock is not None:
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        except (OSError, AttributeError):
            LOG.warning("TCP options unavailable for Direct Connect")
    link = Link(writer)
    if not shifter.admit(link):
        return
    LOG.info("Direct Connect client connected: %s", writer.get_extra_info("peername"))
    buffer = bytearray()
    try:
        while True:
            data = await reader.read(4096)
            if not data:
                break
            shifter.last_received = time.monotonic()
            buffer += data
            # Several requests may arrive in one read, and one request may be split across reads.
            while len(buffer) >= HEADER.size:
                version, message, sequence, _, length = HEADER.unpack_from(buffer)
                if version != VERSION or length > MAX_PAYLOAD:
                    raise ValueError("Invalid Direct Connect message")
                if len(buffer) < HEADER.size + length:
                    break
                payload = bytes(buffer[HEADER.size:HEADER.size + length])
                del buffer[:HEADER.size + length]
                code, body, became_target = answer(shifter, link, message, payload)
                if code != SUCCESS:
                    LOG.info("Direct Connect request 0x%02x answered with code %s · payload %s", message, code,
                             payload[:40].hex())
                writer.write(frame(message, sequence, body if code == SUCCESS else b"", code))
                await writer.drain()
                if became_target:
                    announce(shifter, link)
                    await writer.drain()
    except (TimeoutError, OSError, ValueError) as exc:
        LOG.info("Direct Connect connection interrupted: %s", exc)
    finally:
        shifter.drop(link)
        LOG.info("Direct Connect client disconnected")
