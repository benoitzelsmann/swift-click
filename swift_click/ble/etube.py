"""Shimano Di2 Bluetooth LE protocol: E-TUBE login, button mode and D-Fly channels.

Everything here is pure (no Bleak) so it can be tested without a bike.

Shimano UUIDs share the base 0000xxxx-5348-494d-414e-4f5f424c4500, whose last
bytes spell "SHIMANO_BLE". Sources, protocol facts only, no code reused:
- BrickyStudios/freehub PROTOCOL.md (GPL-3.0), checked on RD-R7150 firmware
  4.1.0.0: characteristic map of service 0x18FF, the two-step AES-128-ECB login
  on 0x2AF3/0x2AF4 and its replies 10 01 01 / 10 01 02 / 10 02 01, the session
  E-TUBE PROJECT opens after login, and the D-Fly frame on 0x2AC2.
- Bike test on an Ultegra RD-R8150, firmware 4.1.0.0 (2026-12-10): D-Fly frames
  on 0x2AC2 decode as below, with no login. The login writes to
  0x2AF3 get ATT error 0x80, E-TUBE PROJECT's as well (Android log), but the
  derailleur still checks them and sends 10 01 01 / 10 01 02 by indication;
  after 10 01 02 it closes the link.
- Public captures shared by OpenBikeControl contributors (Nov 2025): E-TUBE's
  write order after login, ending with 00 03 00 and 00 04 on 0x2AFA.
- Shimano dealer's manual DM-RARD010: the rear derailleur does not shift while a
  Bluetooth LE E-TUBE connection is open, and shifts again once it ends.
- Button frames on 0x2AF9 (33 41 18, side, four switch bytes, 01 ff; the top
  three bits of each switch byte are its state: 0 pressed, 2 released, 4 held,
  7 idle) confirmed on the RD-R8150 (2026-12-16) from an E-TUBE PROJECT HCI log
  and a replay: they only come after E-TUBE's 00 0c 01 on 0x2AFA. Side 01 is
  the right lever; switch bytes are big paddle, small paddle, a third one
  left unused (satellite switches, not supported), hood-top button.

Nothing in this module ever writes a setting: every write goes through
guard_write(), which accepts only the login and E-TUBE's own session opener.
"""

from swift_click.core.settings import DI2_CHANNEL_KEYS, DI2_SIDES, DI2_SWITCHES

SHIMANO_COMPANY = 0x044A
UUID_BASE = "-5348-494d-414e-4f5f424c4500"


def shimano_uuid(short):
    return f"0000{short:04x}{UUID_BASE}"


DFLY_SERVICE = shimano_uuid(0x18EF)
DFLY_SWITCH = shimano_uuid(0x2AC2)
ETUBE_SERVICE = shimano_uuid(0x18FF)
AUTH_CONTROL = shimano_uuid(0x2AF3)
AUTH_NONCE = shimano_uuid(0x2AF4)
SESSION_SWITCH = shimano_uuid(0x2AF5)
PCE_RESPONSE = shimano_uuid(0x2AF9)
PCE_COMMAND = shimano_uuid(0x2AFA)
BOOT_RESPONSE = shimano_uuid(0x2AFB)
SETTINGS_READ = shimano_uuid(0x2AFE)
FREE_RESPONSE = shimano_uuid(0x2AFD)
FEATURE = shimano_uuid(0x2AFF)
RESPONSES = (PCE_RESPONSE, BOOT_RESPONSE, FREE_RESPONSE)
FIRMWARE_CHAR = "00002a26-0000-1000-8000-00805f9b34fb"
BATTERY_CHAR = "00002a19-0000-1000-8000-00805f9b34fb"
DEFAULT_PASSKEY = "000000"

# Login keys of the E-TUBE service: the first is completed by the six passkey digits.
PASSKEY_KEY_PREFIX = bytes.fromhex("00011147a53fa2795248")
APP_KEY = bytes.fromhex("0002d39ca426c694e30bc922e87bb58d")

# E-TUBE's own session opener, in order, after the login. FEATURE ff 00 enters
# command mode; the response characteristics are subscribed right after it.
# This is everything E-TUBE PROJECT sends by itself on connecting, before the rider opens any
# screen, as two HCI logs of an RD-R8150 (firmware 4.1.0.0, 2026-12-16) show. Do not trim it:
# with only the first part (up to 00 0c 01) the derailleur kept refusing to shift after Swift
# Click disconnected, and a connection with E-TUBE PROJECT was needed to get shifting back.
COMMAND_MODE = (FEATURE, bytes.fromhex("ff00"))
SESSION_OPENER = (
    (PCE_COMMAND, bytes.fromhex("0005")),
    (PCE_COMMAND, bytes.fromhex("0013011c00")),  # unit id
    (SESSION_SWITCH, bytes.fromhex("01")),
    (SESSION_SWITCH, bytes.fromhex("00")),
    (PCE_COMMAND, bytes.fromhex("0013012c00")),  # firmware version
    (PCE_COMMAND, bytes.fromhex("000300")),      # protocol mode
    (PCE_COMMAND, bytes.fromhex("0004")),
    (PCE_COMMAND, bytes.fromhex("000d00")),
    (PCE_COMMAND, bytes.fromhex("000600")),
    (SETTINGS_READ, bytes.fromhex("00011c00")),
    (SETTINGS_READ, bytes.fromhex("00011400")),
    (PCE_COMMAND, bytes.fromhex("000525")),
    (SETTINGS_READ, bytes.fromhex("0002140d")),
    (SETTINGS_READ, bytes.fromhex("00021413")),
    (SETTINGS_READ, bytes.fromhex("0002240d")),
    (SETTINGS_READ, bytes.fromhex("00012c00")),
    (SETTINGS_READ, bytes.fromhex("0032b400")),
    # Switch reports on: without it the Di2 sends no 33 41 18 frame at all.
    (PCE_COMMAND, bytes.fromhex("000c01")),
    (PCE_COMMAND, bytes.fromhex("000353")),
    (PCE_COMMAND, bytes.fromhex("0004")),
    (PCE_COMMAND, bytes.fromhex("00061f")),
    *((PCE_COMMAND, bytes.fromhex("008801314159")),) * 4,
    (PCE_COMMAND, bytes.fromhex("000300")),
    (PCE_COMMAND, bytes.fromhex("0004")),
    (PCE_COMMAND, bytes.fromhex("0013265c00")),
    (PCE_COMMAND, bytes.fromhex("000600")),
)
# E-TUBE PROJECT's last command before it leaves, in both logs.
SESSION_CLOSER = ((PCE_COMMAND, bytes.fromhex("000600")),)
ALLOWED_WRITES = frozenset((COMMAND_MODE,) + SESSION_OPENER + SESSION_CLOSER)
# A lever's switch assignment is written with this prefix: never sent, whatever happens.
SWITCH_SETTING_PREFIX = bytes.fromhex("00134120")

# Switch bytes in a button frame, in frame order. Checked one press at a time on Dura-Ace
# levers with an RD-R8150 (2026-12-16): big paddle, small paddle, then the hood-top button
# in the fourth byte. The third byte (None) is not used: Swift Click leaves satellite switches out.
SIDES = DI2_SIDES
SWITCHES = ("outer", "inner", None, "hood")
assert set(SWITCHES) - {None} == set(DI2_SWITCHES)
# The functions of a lever's two paddles in those captures (low five bits of their switch bytes).
PADDLE_FUNCTIONS = {frozenset((2, 3)): "left", frozenset((4, 5)): "right"}
CHANNEL_KEYS = DI2_CHANNEL_KEYS
BUTTON_FRAME = bytes.fromhex("334118")
SWITCH_IDLE, SWITCH_RELEASED, SWITCH_ABSENT = 0xE0, 0x20, 0xFF
DFLY_EVENTS = {0x1: "short", 0x2: "long", 0x4: "double", 0x0: "release"}


class WriteRefused(ValueError):
    """A write outside the login and E-TUBE's session opener."""


class LoginError(RuntimeError):
    def __init__(self, message, wrong_passkey=False, refused=False):
        super().__init__(message)
        self.wrong_passkey = wrong_passkey
        # The login write got an ATT error and no verdict followed.
        self.refused = refused


# --- AES-128 encryption of one block (FIPS-197), enough for the login. ---

def _xtime(value):
    value <<= 1
    return value ^ 0x11B if value & 0x100 else value


def _multiply(a, b):
    result = 0
    while b:
        if b & 1:
            result ^= a
        a, b = _xtime(a), b >> 1
    return result


def _sbox():
    box = []
    for value in range(256):
        inverse = 0
        if value:
            inverse = next(x for x in range(1, 256) if _multiply(value, x) == 1)
        out = inverse
        for shift in range(1, 5):
            out ^= ((inverse << shift) | (inverse >> (8 - shift))) & 0xFF
        box.append(out ^ 0x63)
    return bytes(box)


_SBOX = _sbox()


def _expand(key):
    words = [list(key[i:i + 4]) for i in range(0, 16, 4)]
    rcon = 1
    for i in range(4, 44):
        word = list(words[i - 1])
        if i % 4 == 0:
            word = [_SBOX[b] for b in word[1:] + word[:1]]
            word[0] ^= rcon
            rcon = _xtime(rcon)
        words.append([a ^ b for a, b in zip(words[i - 4], word)])
    return [sum(words[r * 4:r * 4 + 4], []) for r in range(11)]


def aes128_encrypt_block(key, block):
    if len(key) != 16 or len(block) != 16:
        raise ValueError("AES-128 needs a 16-byte key and block")
    keys = _expand(bytes(key))
    state = [b ^ k for b, k in zip(block, keys[0])]
    for round_number in range(1, 11):
        state = [_SBOX[b] for b in state]
        # Column-major state: byte (row r, column c) sits at 4 * c + r.
        state = [state[(4 * (c + r) + r) % 16] for c in range(4) for r in range(4)]
        if round_number < 10:
            mixed = []
            for c in range(4):
                a = state[4 * c:4 * c + 4]
                mixed += [_multiply(a[0], 2) ^ _multiply(a[1], 3) ^ a[2] ^ a[3],
                          a[0] ^ _multiply(a[1], 2) ^ _multiply(a[2], 3) ^ a[3],
                          a[0] ^ a[1] ^ _multiply(a[2], 2) ^ _multiply(a[3], 3),
                          _multiply(a[0], 3) ^ a[1] ^ a[2] ^ _multiply(a[3], 2)]
            state = mixed
        state = [b ^ k for b, k in zip(state, keys[round_number])]
    return bytes(state)


# --- Login ---

def valid_passkey(passkey):
    return isinstance(passkey, str) and len(passkey) == 6 and passkey.isascii() and passkey.isdigit()


def login_frames(nonce, passkey):
    """The two writes to AUTH_CONTROL for this session's nonce."""
    if len(nonce) != 16:
        raise LoginError("The Di2 sent an unexpected login challenge")
    if not valid_passkey(passkey):
        raise LoginError("The Di2 passkey has six digits", wrong_passkey=True)
    first = b"\x01" + aes128_encrypt_block(PASSKEY_KEY_PREFIX + passkey.encode("ascii"), nonce)
    second = b"\x02" + aes128_encrypt_block(APP_KEY, nonce)
    return first, second


def login_reply(frame):
    """(step, accepted) for a 10 0s 0r indication, or None for anything else."""
    frame = bytes(frame)
    if len(frame) < 3 or frame[0] != 0x10 or frame[1] not in (1, 2):
        return None
    return frame[1], frame[2] == 1


def pause_after(data):
    """Seconds E-TUBE PROJECT leaves after an opener command before the next one: about one
    second after a protocol mode (00 03 xx), a quarter after each 00 88 frame, else a tenth."""
    data = bytes(data)
    if data[:2] == bytes.fromhex("0003"):
        return 1.0
    if data[:2] == bytes.fromhex("0088"):
        return .25
    return .1


def guard_write(characteristic, data):
    """Raise WriteRefused unless this exact write is part of the login or E-TUBE's opener."""
    data = bytes(data)
    if data.startswith(SWITCH_SETTING_PREFIX):
        raise WriteRefused("Switch settings are never written to the Di2")
    if characteristic == AUTH_CONTROL and len(data) == 17 and data[0] in (1, 2):
        return data
    if (characteristic, data) not in ALLOWED_WRITES:
        raise WriteRefused(f"Write refused on {characteristic[4:8]}: {data.hex(' ')}")
    return data


# --- Button mode ---

def lever_side(frame):
    """The lever of a button frame, else None. The derailleur can number a lever 2 or more:
    its paddles then tell the side, as long as they keep Shimano's usual functions."""
    if frame[3] < len(SIDES):
        return SIDES[frame[3]]
    return PADDLE_FUNCTIONS.get(frozenset(value & 0x1F for value in frame[4:6]))


def decode_button_frame(frame):
    """(side, {switch: pressed}) for a 33 41 18 frame on PCE_RESPONSE, else None.

    Switch bytes keep their assigned function in the low five bits; the top three
    bits are the state. E0 is idle and 20 a release; FF marks an absent switch.
    Any other state counts as pressed, so a held paddle stays down until released.
    """
    frame = bytes(frame)
    if len(frame) < 4 + len(SWITCHES) or not frame.startswith(BUTTON_FRAME):
        return None
    side = lever_side(frame)
    if side is None:
        return None
    states = {}
    for switch, value in zip(SWITCHES, frame[4:4 + len(SWITCHES)]):
        if switch is None or value == SWITCH_ABSENT:
            continue
        state = value & 0xE0
        states[switch] = state not in (SWITCH_IDLE, SWITCH_RELEASED)
    return side, states


class ButtonState:
    """Pressed Di2 keys across both levers, updated one button frame at a time."""

    def __init__(self):
        self.pressed = set()
        self.seen = set()

    def feed(self, frame):
        decoded = decode_button_frame(frame)
        if decoded is None:
            return None
        side, states = decoded
        for switch, down in states.items():
            key = f"di2_{side}_{switch}"
            self.seen.add(key)
            if down:
                self.pressed.add(key)
            else:
                self.pressed.discard(key)
        return set(self.pressed)

    def reset(self):
        self.pressed.clear()


# --- D-Fly channels ---

class DflyDecoder:
    """Channel events from 0x2AC2 indications.

    Byte 0: type in the high nibble (2 = switch), sequence in the low nibble.
    Bytes 1-4: channels 1-4, event in the high nibble (F nothing, 1 short,
    2 long and repeated while held, 4 double, 0 released) and a press count in
    the low nibble. A channel byte that did not change is not a new event, and a
    repeated sequence number is a repeated frame.
    """

    def __init__(self):
        self.previous = None
        self.sequence = None

    def reset(self):
        self.previous = None
        self.sequence = None

    def feed(self, frame):
        frame = bytes(frame)
        if len(frame) < 5 or frame[0] >> 4 != 2:
            return []
        sequence = frame[0] & 0x0F
        if sequence == self.sequence:
            return []
        channels = frame[1:5]
        previous = self.previous
        if previous is None:
            # The first frame of a link is a baseline unless it is the very first
            # event (sequence 0), which follows an all-unassigned state.
            previous = bytes([0xF0] * 4) if sequence == 0 else channels
        self.previous, self.sequence = channels, sequence
        events = []
        for index, (old, new) in enumerate(zip(previous, channels)):
            event = DFLY_EVENTS.get(new >> 4)
            if new != old and event is not None:
                events.append((CHANNEL_KEYS[index], event))
        return events
