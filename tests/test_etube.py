"""Shimano E-TUBE protocol: AES, login, write guard, button and D-Fly decoding. No Bluetooth."""
import unittest

from swift_click.ble import etube
from swift_click.ble.etube import (
    AUTH_CONTROL,
    FEATURE,
    PCE_COMMAND,
    SESSION_SWITCH,
    ButtonState,
    DflyDecoder,
    LoginError,
    WriteRefused,
    aes128_encrypt_block,
    decode_button_frame,
    guard_write,
    login_frames,
    login_reply,
)
from swift_click.core.settings import DI2_BUTTON_KEYS


class AesTests(unittest.TestCase):
    def test_published_vectors(self):
        # FIPS-197 appendix C.1 and NIST SP 800-38A F.1.1 (ECB, first block).
        self.assertEqual(aes128_encrypt_block(bytes(range(16)), bytes.fromhex("00112233445566778899aabbccddeeff")).hex(),
                         "69c4e0d86a7b0430d8cdb78070b4c55a")
        self.assertEqual(aes128_encrypt_block(bytes.fromhex("2b7e151628aed2a6abf7158809cf4f3c"),
                                              bytes.fromhex("6bc1bee22e409f96e93d7e117393172a")).hex(),
                         "3ad77bb40d7a3660a89ecaf32466ef97")

    def test_sizes_checked(self):
        with self.assertRaises(ValueError):
            aes128_encrypt_block(bytes(15), bytes(16))


class LoginTests(unittest.TestCase):
    nonce = bytes.fromhex("0f1e2d3c4b5a69788796a5b4c3d2e1f0")

    def test_frames_use_the_passkey_then_the_app_key(self):
        first, second = login_frames(self.nonce, "000000")
        self.assertEqual(first[0], 1)
        self.assertEqual(second[0], 2)
        self.assertEqual(first[1:], aes128_encrypt_block(etube.PASSKEY_KEY_PREFIX + b"000000", self.nonce))
        self.assertEqual(second[1:], aes128_encrypt_block(etube.APP_KEY, self.nonce))
        # Another passkey changes only the first frame.
        other_first, other_second = login_frames(self.nonce, "123456")
        self.assertNotEqual(first, other_first)
        self.assertEqual(second, other_second)

    def test_frames_are_stable(self):
        first, second = login_frames(bytes(16), "000000")
        self.assertEqual(len(first), 17)
        self.assertEqual(first, login_frames(bytes(16), "000000")[0])
        self.assertEqual(second, login_frames(bytes(16), "999999")[1])

    def test_invalid_input(self):
        for passkey in ("00000", "0000000", "abcdef", "", None, "１２３４５６"):
            with self.assertRaises(LoginError) as raised:
                login_frames(self.nonce, passkey)
            self.assertTrue(raised.exception.wrong_passkey)
        with self.assertRaises(LoginError):
            login_frames(bytes(8), "000000")

    def test_replies(self):
        self.assertEqual(login_reply(bytes.fromhex("100101")), (1, True))
        self.assertEqual(login_reply(bytes.fromhex("100102")), (1, False))
        self.assertEqual(login_reply(bytes.fromhex("100201")), (2, True))
        for other in (b"", bytes.fromhex("1001"), bytes.fromhex("330101"), bytes.fromhex("100301")):
            self.assertIsNone(login_reply(other))


class GuardTests(unittest.TestCase):
    def test_login_and_session_opener_allowed(self):
        first, second = login_frames(bytes(16), "000000")
        self.assertEqual(guard_write(AUTH_CONTROL, first), first)
        self.assertEqual(guard_write(AUTH_CONTROL, second), second)
        self.assertEqual(guard_write(FEATURE, bytes.fromhex("ff00")), bytes.fromhex("ff00"))
        for characteristic, data in etube.SESSION_OPENER + etube.SESSION_CLOSER:
            self.assertEqual(guard_write(characteristic, data), data)

    def test_opener_is_e_tube_s_whole_connect_sequence(self):
        # Cut after 00 0c 01, the derailleur stayed unable to shift once Swift Click left (2026-12-16).
        commands = [data.hex() for characteristic, data in etube.SESSION_OPENER
                    if characteristic == PCE_COMMAND]
        self.assertEqual(commands[commands.index("000c01"):],
                         ["000c01", "000353", "0004", "00061f"] + ["008801314159"] * 4
                         + ["000300", "0004", "0013265c00", "000600"])
        self.assertEqual(etube.SESSION_CLOSER, ((PCE_COMMAND, bytes.fromhex("000600")),))
        self.assertEqual(etube.pause_after(bytes.fromhex("000353")), 1.0)
        self.assertEqual(etube.pause_after(bytes.fromhex("008801314159")), .25)
        self.assertEqual(etube.pause_after(bytes.fromhex("0004")), .1)

    def test_everything_else_refused(self):
        refused = [
            (PCE_COMMAND, bytes.fromhex("0013412000011105040000")),  # a lever switch setting
            (PCE_COMMAND, bytes.fromhex("00130bf80000")),            # a shift mode write
            (PCE_COMMAND, bytes.fromhex("0013")),
            (SESSION_SWITCH, bytes.fromhex("02")),
            (FEATURE, bytes.fromhex("0000")),
            (AUTH_CONTROL, bytes.fromhex("03") + bytes(16)),
            (AUTH_CONTROL, bytes.fromhex("01") + bytes(15)),
            (etube.shimano_uuid(0x2AF8), b"123456"),              # the passkey itself
            (etube.shimano_uuid(0x2AFE), bytes.fromhex("0005")),
        ]
        for characteristic, data in refused:
            with self.assertRaises(WriteRefused, msg=data.hex()):
                guard_write(characteristic, data)

    def test_switch_settings_refused_on_any_characteristic(self):
        for characteristic in (PCE_COMMAND, AUTH_CONTROL, FEATURE):
            with self.assertRaises(WriteRefused):
                guard_write(characteristic, bytes.fromhex("00134120") + bytes(13))


def frame(side, *switches):
    return bytes.fromhex("334118") + bytes([side, *switches]) + bytes.fromhex("01ff")


class ButtonFrameTests(unittest.TestCase):
    def test_decodes_each_switch_state(self):
        self.assertEqual(decode_button_frame(frame(1, 0xE5, 0xE4, 0xE0, 0xE0)),
                         ("right", {"outer": False, "inner": False, "hood": False}))
        self.assertEqual(decode_button_frame(frame(1, 0x05, 0xE4, 0xE0, 0xE0))[1]["outer"], True)
        self.assertEqual(decode_button_frame(frame(0, 0xE2, 0x03, 0xE0, 0xE0)),
                         ("left", {"outer": False, "inner": True, "hood": False}))
        self.assertEqual(decode_button_frame(frame(0, 0xE2, 0x23, 0xE0, 0xE0))[1]["inner"], False)
        # A held paddle keeps a non-idle state; an absent switch is left out, and the third byte
        # (satellite switches) is never read, pressed or not.
        self.assertTrue(decode_button_frame(frame(1, 0x45, 0xE4, 0x00, 0x00))[1]["hood"])
        self.assertEqual(set(decode_button_frame(frame(1, 0x45, 0xE4, 0x00, 0x00))[1]), {"outer", "inner", "hood"})
        self.assertNotIn("hood", decode_button_frame(frame(1, 0x45, 0xE4, 0x00, 0xFF))[1])

    def test_frames_from_a_dura_ace_lever(self):
        # Captured on an RD-R8150 (2026-12-16), one press each: the hood-top button is the 4th byte.
        presses = {"33411801" "05e4e4f5" "01ff": ("right", "outer"), "33411801" "e504e4f5" "01ff": ("right", "inner"),
                   "33411801" "e5e4e415" "01ff": ("right", "hood"), "33411800" "02e3e5f4" "01ff": ("left", "outer"),
                   "33411800" "e203e5f4" "01ff": ("left", "inner"), "33411800" "e2e3e514" "01ff": ("left", "hood")}
        for raw, (side, switch) in presses.items():
            decoded_side, states = decode_button_frame(bytes.fromhex(raw))
            self.assertEqual((decoded_side, [k for k, down in states.items() if down]), (side, [switch]), raw)
        # Held (4x) still counts as pressed; released (2x) does not.
        self.assertTrue(decode_button_frame(bytes.fromhex("33411801e5e4e45501ff"))[1]["hood"])
        self.assertFalse(decode_button_frame(bytes.fromhex("33411801e5e4e43501ff"))[1]["hood"])

    def test_levers_on_higher_numbers(self):
        # The presses captured above, from levers the derailleur numbers 2 or more.
        for number in (2, 3, 7):
            self.assertEqual(decode_button_frame(frame(number, 0x05, 0xE4, 0xE4, 0xF5)),
                             ("right", {"outer": True, "inner": False, "hood": False}))
            self.assertEqual(decode_button_frame(frame(number, 0xE2, 0xE3, 0xE5, 0x14)),
                             ("left", {"outer": False, "inner": False, "hood": True}))
            # Functions that tell nothing: no guess between left and right.
            self.assertIsNone(decode_button_frame(frame(number, 0x01, 0xE1, 0xE0, 0xE0)))
        # 0 and 1 stay left and right whatever the functions.
        self.assertEqual(decode_button_frame(frame(0, 0x05, 0xE4, 0xE4, 0xF5))[0], "left")
        self.assertEqual(decode_button_frame(frame(1, 0x02, 0xE3, 0xE5, 0xF4))[0], "right")
        state = ButtonState()
        self.assertEqual(state.feed(frame(2, 0x05, 0xE4, 0xE4, 0xF5)), {"di2_right_outer"})
        self.assertEqual(state.feed(frame(3, 0xE2, 0x03, 0xE5, 0xF4)), {"di2_right_outer", "di2_left_inner"})
        self.assertEqual(state.feed(frame(2, 0x25, 0xE4, 0xE4, 0xF5)), {"di2_left_inner"})

    def test_other_frames_ignored(self):
        for other in (b"", bytes.fromhex("3341"), bytes.fromhex("33412201031100"),
                      bytes.fromhex("250005"), frame(2, 0xE0, 0xE0, 0xE0, 0xE0)[:-2], frame(2, 0, 0, 0, 0)):
            self.assertIsNone(decode_button_frame(other))

    def test_state_follows_both_levers(self):
        state = ButtonState()
        self.assertEqual(state.feed(frame(1, 0x05, 0xE4, 0xE0, 0xE0)), {"di2_right_outer"})
        self.assertEqual(state.feed(frame(0, 0xE2, 0x03, 0xE0, 0xE0)), {"di2_right_outer", "di2_left_inner"})
        self.assertEqual(state.feed(frame(1, 0x25, 0xE4, 0xE0, 0xE0)), {"di2_left_inner"})
        self.assertIsNone(state.feed(bytes.fromhex("250005")))
        self.assertEqual(state.feed(frame(0, 0xE2, 0x23, 0xE0, 0xE0)), set())
        self.assertTrue(state.seen <= set(DI2_BUTTON_KEYS))
        self.assertIn("di2_left_hood", state.seen)
        self.assertEqual(len(DI2_BUTTON_KEYS), 6)
        state.feed(frame(1, 0x05, 0xE4, 0xE0, 0xE0))
        state.reset()
        self.assertEqual(state.pressed, set())


class DflyTests(unittest.TestCase):
    def test_first_frame_of_a_link_is_a_baseline(self):
        decoder = DflyDecoder()
        self.assertEqual(decoder.feed(bytes.fromhex("2511f0f0f0")), [])
        self.assertEqual(decoder.feed(bytes.fromhex("2612f0f0f0")), [("di2_ch1", "short")])

    def test_very_first_event_counts(self):
        # Sequence 0 follows an all-unassigned state, so its press is real.
        self.assertEqual(DflyDecoder().feed(bytes.fromhex("20f0f011f0")), [("di2_ch3", "short")])

    def test_events_and_repeats(self):
        decoder = DflyDecoder()
        decoder.feed(bytes.fromhex("21f0f0f0f0"))
        self.assertEqual(decoder.feed(bytes.fromhex("22f021f0f0")), [("di2_ch2", "long")])
        self.assertEqual(decoder.feed(bytes.fromhex("22f022f0f0")), [])  # same sequence: repeated frame
        self.assertEqual(decoder.feed(bytes.fromhex("23f022f0f0")), [("di2_ch2", "long")])
        self.assertEqual(decoder.feed(bytes.fromhex("24f000f0f0")), [("di2_ch2", "release")])
        self.assertEqual(decoder.feed(bytes.fromhex("25f000f041")), [("di2_ch4", "double")])
        self.assertEqual(decoder.feed(bytes.fromhex("26f000f041")), [])  # unchanged channel

    def test_other_types_and_short_frames_ignored(self):
        decoder = DflyDecoder()
        self.assertEqual(decoder.feed(bytes.fromhex("1103")), [])
        self.assertEqual(decoder.feed(bytes.fromhex("2011f0f0")), [])
        self.assertEqual(decoder.feed(bytes.fromhex("1011f0f0f0")), [])


if __name__ == "__main__":
    unittest.main()
