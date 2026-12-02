"""Read-only release check: real BLE button input, no OAD or PC/game actions."""
import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bleak import BleakClient, BleakScanner

from swift_click.ble.controller import WRITE_CHAR, decode_buttons

OUTPUT = Path("artifacts/release-100-bluetooth.jsonl")


def record(event, **fields):
    line = json.dumps({"event":event, **fields})
    with OUTPUT.open("a", encoding="utf8") as file:
        file.write(line + "\n")
    print(line, flush=True)


async def main():
    device = await BleakScanner.find_device_by_filter(
        lambda d,a: a.manufacturer_data.get(2378,b"")[:1] == b"\x0a", timeout=40)
    if device is None:
        record("controller_not_found")
        return
    seen = set()
    disconnected = asyncio.Event()
    async with BleakClient(device, timeout=12, disconnected_callback=lambda _:disconnected.set()) as client:
        firmware = (await client.read_gatt_char("00002a26-0000-1000-8000-00805f9b34fb")).decode().strip("\0")
        def notification(_, data):
            pressed = decode_buttons(data, "click_v2_right")
            if pressed:
                seen.update(pressed)
                record("buttons", pressed=sorted(pressed))
        for suffix in (2,4):
            await client.start_notify(f"0000000{suffix}-19ca-4651-86e5-fa29dcdd09d1",notification)
        await client.write_gatt_char(WRITE_CHAR,b"RideOn",response=False)
        record("connected",firmware=firmware,oad_operations=0,system_actions=0)
        started=time.monotonic()
        while len(seen)<5 and not disconnected.is_set() and time.monotonic()-started<70:
            await asyncio.sleep(.2)
        record("finished",buttons_seen=sorted(seen),all_five_received=len(seen)==5,
               seconds=round(time.monotonic()-started,1),connected=client.is_connected)
    record("closed",disconnected=True)


asyncio.run(main())
