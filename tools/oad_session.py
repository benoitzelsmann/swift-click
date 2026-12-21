"""One-shot OAD investigation, disabled without explicit erase acknowledgement.

Recovered from a public third-party controller app. Opening the session may erase the secondary
firmware slot. It is NOT a normal BLE keepalive. No firmware blocks, enable,
reboot, or repeated OAD sessions are sent. This module is not used by the app.
"""
import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bleak import BleakClient, BleakScanner

from swift_click.ble.controller import WRITE_CHAR, decode_buttons
from swift_click.ble.oad import FIRMWARE, open_session


async def run(args):
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    def log(event, **fields):
        row = dict(at=time.strftime('%Y-%m-%dT%H:%M:%S'), event=event, **fields)
        line = json.dumps(row, ensure_ascii=False)
        with path.open('a', encoding='utf-8') as stream:
            stream.write(line+'\n')
        print(line, flush=True)
    device = await BleakScanner.find_device_by_filter(
        lambda d, a: d.address.upper() == args.address.upper() and
        a.manufacturer_data.get(2378, b'')[:1] == b'\x0a', timeout=45)
    if device is None:
        raise RuntimeError('Right controller not found')
    lost = asyncio.Event()
    async with BleakClient(device, disconnected_callback=lambda _: lost.set()) as client:
        def buttons(_, data):
            pressed = decode_buttons(data, 'click_v2_right')
            if pressed is not None:
                log('buttons', pressed=sorted(pressed))
        for suffix in (2, 4):
            await client.start_notify(f'0000000{suffix}-19ca-4651-86e5-fa29dcdd09d1', buttons)
        await client.write_gatt_char(WRITE_CHAR, b'RideOn', response=False)
        if args.observe_existing_session:
            firmware = (await client.read_gatt_char(FIRMWARE)).decode(errors='replace').strip('\0')
            log('observe_existing_session', firmware=firmware, oad_writes=0)
        else:
            await open_session(client, allow_secondary_slot_erase=args.allow_secondary_slot_erase, log=log)
        started = time.monotonic()
        # No additional OAD writes. Observe one session; never retry an erase.
        while not lost.is_set() and time.monotonic()-started < args.seconds:
            try:
                await asyncio.wait_for(lost.wait(), 15)
            except TimeoutError:
                log('observing', seconds=round(time.monotonic()-started, 2), connected=client.is_connected)
        log('finished', seconds=round(time.monotonic()-started, 2), connected=client.is_connected)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--allow-secondary-slot-erase', action='store_true')
    parser.add_argument('--observe-existing-session', action='store_true',
                        help='Observe after reconnection without any OAD write')
    parser.add_argument('--address', required=True, help='Bluetooth address of the Click')
    parser.add_argument('--seconds', type=int, default=180)
    parser.add_argument('--output', default='artifacts/oad-full-session.jsonl')
    args = parser.parse_args()
    if not args.allow_secondary_slot_erase and not args.observe_existing_session:
        parser.error('No Bluetooth action performed: the secondary firmware slot erase must be explicitly acknowledged')
    asyncio.run(run(args))
