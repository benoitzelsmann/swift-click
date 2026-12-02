"""Wall-clock endurance check of the production controller with a simulated BLE peer."""
import argparse
import asyncio
import copy
import json
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from swift_click.ble.controller import BATTERY_CHAR, DEFAULT, WRITE_CHAR, Controller
from swift_click.ble.oad import CONTROL, FIRMWARE, HEADER, IDENTIFY

INPUT = '00000002-19ca-4651-86e5-fa29dcdd09d1'


class Peer:
    def __init__(self):
        self.notifications = {}
        self.writes = []
        self.battery_times = []
        self.connections = 0
        self.is_connected = False

    async def __aenter__(self):
        self.connections += 1
        self.is_connected = True
        return self

    async def __aexit__(self, *args):
        self.is_connected = False
        self.notifications.clear()

    async def start_notify(self, uuid, callback):
        self.notifications[uuid] = callback

    async def stop_notify(self, uuid):
        del self.notifications[uuid]

    async def read_gatt_char(self, uuid):
        if uuid == FIRMWARE:
            return b'1.2.0'
        assert uuid == BATTERY_CHAR
        self.battery_times.append(time.monotonic())
        return bytes([90])

    async def write_gatt_char(self, uuid, payload, response):
        self.writes.append((uuid, payload))
        if (uuid, payload) == (WRITE_CHAR, b'RideOn'):
            return
        replies = {(CONTROL, bytes([8])): bytes([8,6]),
                   (CONTROL, b'\x01'): bytes.fromhex('01 f0 00'),
                   (IDENTIFY, HEADER): b'\x00',
                   (CONTROL, b'\x03'): bytes.fromhex('12 00 00 00 00 00'),
                   (CONTROL, b'\x05'): bytes.fromhex('05 00')}
        self.notifications[uuid](None, replies[uuid, payload])

    def button(self, mask=0):
        value = 0xffffffff ^ mask
        frame = bytearray([0x23, 8])
        while value >= 128:
            frame.append(128 | (value & 127))
            value >>= 7
        frame.append(value)
        self.notifications[INPUT](None, frame)


async def exercise(seconds):
    device = SimpleNamespace(address='SIMULATED-RIGHT')
    peer = Peer()
    async def scan(predicate, timeout):
        assert predicate(device, SimpleNamespace(manufacturer_data={2378: bytes([10])}))
        return device

    with tempfile.TemporaryDirectory() as temp, patch('swift_click.ble.controller.CONFIG', Path(temp) / 'controller.json'), \
            patch('swift_click.ble.controller.BleakScanner.find_device_by_filter', scan), \
            patch('swift_click.ble.controller.BleakClient', return_value=peer):
        bridge = Controller(AsyncMock())
        bridge.maintenance_allowed = True
        config = copy.deepcopy(DEFAULT)
        config["address"] = device.address
        for key,short,long in (("y","shift_up","none"),("b","shift_down","none"),
                               ("a","volume_up","media_next"),("z","volume_down","media_previous"),
                               ("plus","media_play_pause","none")):
            config["buttons"][key] = {"short":short,"double":"none","long":long,"hold":"none"}
            config["enabled"][key] = {"short":True,"double":False,"long":long != "none","hold":False}
        bridge.save(config)
        bridge.router.emit = AsyncMock()
        bridge.start()
        try:
            async with asyncio.timeout(5):
                while bridge.oad_status != 'Keep awake active':
                    await asyncio.sleep(.01)
            started = time.monotonic()
            await asyncio.sleep(seconds)
            idle_seconds = time.monotonic() - started
            assert bridge.connected and peer.connections == 1
            checks = peer.battery_times
            gaps = [b-a for a,b in zip([started]+checks, checks+[time.monotonic()])]
            assert max(gaps) < 25, 'Surveillance interrompue'
            for mask in (64, 32, 16, 128, 4096):
                peer.button(mask)
                peer.button()
            for mask in (16, 128):
                peer.button(mask)
                await asyncio.sleep(.85)
                peer.button()
                await asyncio.sleep(.03)
            actions = [c.args[2] for c in bridge.router.emit.await_args_list]
            assert actions == ['shift_up','shift_down','volume_up','volume_down',
                               'media_play_pause','media_next','media_previous'], actions
        finally:
            await bridge.stop()
        assert [w for w in peer.writes if w != (CONTROL, bytes([8]))] == [(WRITE_CHAR,b'RideOn'), (CONTROL,b'\x01'), (IDENTIFY,HEADER),
                               (CONTROL,b'\x03'), (CONTROL,b'\x05')]
        assert not bridge.oad_pending and not bridge.oad_marker().exists()
        return dict(peer='simulated', idle_seconds=round(idle_seconds,2), connections=peer.connections,
                    battery_reads=len(checks), longest_check_gap_seconds=round(max(gaps),2),
                    actions_after_idle=actions, oad_openings=1, cancel_acknowledged=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=int, default=3600)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.seconds <= 0:
        parser.error('--seconds must be positive')
    result = json.dumps(asyncio.run(exercise(args.seconds)), indent=2)
    print(result)
    if args.output:
        args.output.write_text(result + '\n', encoding='utf8')
