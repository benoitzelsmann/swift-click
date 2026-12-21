"""Bounded right-Click experiments; no actions are sent to Windows or MyWhoosh.

The controller profile runs the production OAD maintenance and cleanup.
Every result is timestamped; a connected link alone does not prove button input.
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

OAD_CONTROL = '00000102-19ca-4651-86e5-fa29dcdd09d1'


class Probe:
    def __init__(self, args):
        self.args = args
        self.started = time.monotonic()
        self.output = Path(args.output)
        self.output.parent.mkdir(parents=True, exist_ok=True)

    def log(self, event, **fields):
        item = dict(at=time.strftime('%Y-%m-%dT%H:%M:%S'),
                    elapsed=round(time.monotonic()-self.started, 3),
                    profile=self.args.profile, event=event, **fields)
        line = json.dumps(item, ensure_ascii=False)
        with self.output.open('a', encoding='utf-8') as stream:
            stream.write(line+'\n')
        print(line, flush=True)

    async def run(self):
        if self.args.profile == 'controller':
            return await self.run_controller()
        deadline = self.started + self.args.seconds
        connected_seconds = 0
        cycles = 0
        # Discovery time must not shorten the actual inactivity experiment.
        experiment_started = False
        while time.monotonic() < deadline:
            self.log('scan')
            def selected(d, a):
                return (d.address.upper() == self.args.address.upper() and
                        a.manufacturer_data.get(2378, b'')[:1] == b'\x0a')
            device = await BleakScanner.find_device_by_filter(selected, timeout=min(15, max(1, deadline-time.monotonic())))
            if not device:
                self.log('absent')
                continue
            disconnected = asyncio.Event()
            linked = time.monotonic()
            try:
                async with BleakClient(device, timeout=8, disconnected_callback=lambda _: disconnected.set()) as client:
                    linked = time.monotonic()
                    if not experiment_started:
                        deadline = linked + self.args.seconds
                        experiment_started = True
                    cycles += 1
                    self.log('connected', cycle=cycles,
                             properties=client.services.get_characteristic(WRITE_CHAR).properties)
                    def notify(c, data):
                        fields = dict(characteristic=c.uuid, hex=bytes(data).hex())
                        try:
                            buttons = decode_buttons(data, 'click_v2_right')
                            if buttons is not None:
                                fields['buttons'] = sorted(buttons)
                        except ValueError:
                            pass
                        self.log('rx', **fields)
                    for suffix in (2, 4):
                        await client.start_notify(f'0000000{suffix}-19ca-4651-86e5-fa29dcdd09d1', notify)
                    if self.args.profile == 'oad-query':
                        control = client.services.get_characteristic(OAD_CONTROL)
                        if control is None:
                            self.log('unsupported', reason='OAD control characteristic absent')
                            break
                        self.log('oad_control', uuid=control.uuid, properties=control.properties)
                        await client.start_notify(control, notify)
                    response = self.args.profile == 'response'
                    await asyncio.wait_for(client.write_gatt_char(WRITE_CHAR, b'RideOn', response=response), 5)
                    self.log('activation', response=response)
                    session_start = time.monotonic()
                    while time.monotonic() < deadline and not disconnected.is_set():
                        age = time.monotonic()-session_start
                        if self.args.profile == 'reboot' and age >= self.args.refresh:
                            self.log('reboot', age=round(age, 3))
                            await asyncio.wait_for(client.write_gatt_char(WRITE_CHAR, b'\x18', response=False), 5)
                            try:
                                await asyncio.wait_for(disconnected.wait(), 3)
                            except TimeoutError:
                                self.log('reboot_no_disconnect_callback')
                            break
                        if self.args.profile == 'reconnect' and age >= self.args.refresh:
                            self.log('planned_disconnect', age=round(age, 3))
                            break
                        if self.args.profile == 'response':
                            await asyncio.wait_for(client.write_gatt_char(WRITE_CHAR, b'RideOn', response=True), 5)
                            self.log('write_ack', age=round(age, 3))
                        if self.args.profile == 'oad-query':
                            # TI OAD 0x01 only requests the negotiated block size.
                            # Do not send ImageIdentify or StartOad: those can
                            # prepare/erase the secondary firmware image slot.
                            await asyncio.wait_for(client.write_gatt_char(OAD_CONTROL, b'\x01', response=False), 5)
                            self.log('oad_block_size_query', age=round(age, 3))
                        try:
                            await asyncio.wait_for(disconnected.wait(), 3 if response or self.args.profile == 'oad-query' else 1)
                        except TimeoutError:
                            pass
                    self.log('session_end', connected=client.is_connected,
                             age=round(time.monotonic()-session_start, 3))
            except Exception as exc:
                self.log('error', message=str(exc), error_type=type(exc).__name__)
                if self.args.profile in ('response', 'oad-query'):
                    break
            finally:
                connected_seconds += time.monotonic()-linked
            if self.args.profile == 'baseline':
                break
            await asyncio.sleep(.3)
        self.log('finished', cycles=cycles, session_seconds=round(connected_seconds, 3))

    async def run_controller(self):
        from swift_click.ble.controller import Controller
        from swift_click.obc.server import Shifter
        controller = Controller(Shifter())
        controller.config['address'] = self.args.address
        original_event = controller.event
        def event(message):
            original_event(message)
            self.log('controller', message=message)
        controller.event = event
        post_recovery_buttons = set()
        async def action(key, kind, name, stop=None):
            self.log('button_action', button=key, kind=kind, action=name, cycle=cycles)
            if cycles >= 2:
                post_recovery_buttons.add(key)
        controller.router.emit = action
        deadline = time.monotonic() + 60
        experiment_started = False
        previous = False
        cycles = 0
        controller.start()
        try:
            while time.monotonic() < deadline:
                await asyncio.sleep(.1)
                if controller.connected and not experiment_started:
                    deadline = time.monotonic() + self.args.seconds
                    experiment_started = True
                if controller.connected != previous:
                    previous = controller.connected
                    cycles += int(previous)
                    self.log('state', connected=previous, cycle=cycles)
                if {'y', 'b'} <= post_recovery_buttons:
                    self.log('post_recovery_input_verified', buttons=sorted(post_recovery_buttons))
                    break
        finally:
            await controller.stop()
            self.log('finished', cycles=cycles, firmware=controller.firmware,
                     battery=controller.battery)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--address', required=True, help='Bluetooth address of the Click')
    parser.add_argument('--profile', choices=['baseline','response','reconnect','reboot','controller','oad-query'], required=True)
    parser.add_argument('--seconds', type=float, default=150)
    parser.add_argument('--refresh', type=float, default=45)
    parser.add_argument('--output', default='artifacts/ble-experiments.jsonl')
    asyncio.run(Probe(parser.parse_args()).run())
