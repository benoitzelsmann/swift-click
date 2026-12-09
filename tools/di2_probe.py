"""Di2 diagnostic: confirm the button frames of a real Shimano Di2, nothing is written but the login.

Run it next to the bike, with the Di2 awake (press a shifter first):

    py tools/di2_probe.py                 button mode, guided presses
    py tools/di2_probe.py --dfly          D-Fly channels (0x2AC2), no login
    py tools/di2_probe.py --scan-only     list the Shimano devices around

Button mode logs in with the passkey (000000 unless changed in E-TUBE) and opens
E-TUBE's session through the production code in swift_click/ble/di2.py. Every write
goes through etube.guard_write(), so only the login and E-TUBE's own session opener
can ever be sent: no setting, no switch assignment. While the session is open the
derailleur does not shift; it shifts again when this tool ends.

Every raw notification is printed with its characteristic and time next to what
Swift Click makes of it. --output saves the same as JSON: send that file back.
"""
import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bleak import BleakClient, BleakScanner

from swift_click.ble import etube
from swift_click.ble.di2 import Di2Link, is_di2
from swift_click.ble.pairing import PairingError, is_auth_error
from swift_click.core.settings import DI2_DEFAULTS

# What to press, in order, with the paddle names used by Swift Click.
BUTTON_STEPS = ("left outer paddle", "left inner paddle", "left hood button", "left satellite button",
                "right outer paddle", "right inner paddle", "right hood button", "right satellite button")
DFLY_STEPS = tuple(f"the button assigned to D-Fly channel {n}" for n in range(1, 5))


class IdleRouter:
    """Stands in for the press router: the probe sends nothing to any app."""
    held = ()
    pending = {}

    def reset(self):
        pass

    async def update(self, pressed, started=None):
        pass

    def press_timings(self):
        return {"long_ms": 500}

    def clock(self):
        return time.monotonic()


class Owner:
    """The little of the controller that Di2Link needs."""

    def __init__(self, probe, config):
        self.probe, self.config = probe, config

    def event(self, text):
        self.probe.log("event", message=text)

    def save(self, config):
        self.config = config


class ProbeLink(Di2Link):
    """The production link, with every notification logged as it arrives."""

    def __init__(self, probe, owner):
        super().__init__(owner, IdleRouter())
        self.probe = probe

    def notification(self, source):
        def received(_, data):
            self.probe.rx(source, bytes(data))
        return received


class Probe:
    def __init__(self, args):
        self.args = args
        self.started = time.monotonic()
        self.records = []
        self.step = None
        self.buttons = etube.ButtonState()
        self.dfly = etube.DflyDecoder()

    def log(self, event, **fields):
        record = dict(at=time.strftime("%Y-%m-%dT%H:%M:%S"), elapsed=round(time.monotonic() - self.started, 3),
                      step=self.step, event=event, **fields)
        self.records.append(record)
        print(f"[{record['elapsed']:8.3f}s] {event:<9} " + " ".join(f"{k}={v}" for k, v in fields.items()),
              flush=True)

    def interpret(self, source, data):
        """What Swift Click makes of this frame: a dict of readings, empty if nothing."""
        if source == etube.PCE_RESPONSE:
            decoded = etube.decode_button_frame(data)
            if decoded is None:
                return {}
            side, states = decoded
            return {"side": side, "switches": {k: ("down" if v else "up") for k, v in states.items()},
                    "pressed": sorted(self.buttons.feed(data) or ())}
        if source == etube.DFLY_SWITCH:
            return {"events": [f"{key}:{kind}" for key, kind in self.dfly.feed(data)]}
        return {}

    def rx(self, source, data):
        self.log("rx", characteristic=source[4:8], hex=data.hex(" "), parsed=self.interpret(source, data) or "-")

    async def choose(self):
        if self.args.address:
            return self.args.address, self.args.address
        print(f"Scanning {self.args.scan_seconds:g} s for Shimano devices... press a shifter to wake the Di2.")
        found = await BleakScanner.discover(timeout=self.args.scan_seconds, return_adv=True)
        devices = [(d.address, (a.local_name or d.name or "?").strip(), a.rssi, sorted(a.manufacturer_data),
                    sorted(a.service_uuids)) for d, a in found.values()
                   if is_di2(d, a) or etube.SHIMANO_COMPANY in a.manufacturer_data]
        for number, (address, name, rssi, companies, services) in enumerate(devices, 1):
            print(f"  {number}. {name}  {address}  rssi {rssi}  companies {[hex(c) for c in companies]}")
            self.log("device", address=address, name=name, rssi=rssi, services=services)
        if not devices or self.args.scan_only:
            if not devices:
                print("No Shimano device found.")
            return None
        index = 1
        if len(devices) > 1:
            index = int(await asyncio.to_thread(input, "Which one? number: ") or 1)
        return devices[index - 1][0], devices[index - 1][1]

    async def guided(self, steps):
        print("\nFor each step press and release the named button a few times, then press Enter."
              "\nPress Enter on its own to go to the next one, type q + Enter to finish.")
        for name in steps:
            self.step = name
            self.log("prompt", message=f"press {name} now")
            print(f"\n>>> Press {name} now, then Enter (or q)")
            if (await asyncio.to_thread(input)).strip().lower() == "q":
                break
        self.step = None

    async def run(self):
        chosen = await self.choose()
        if chosen is None:
            return
        address, name = chosen
        mode = "dfly" if self.args.dfly else "buttons"
        config = {"di2": dict(DI2_DEFAULTS, address=address, name=name, input=mode, passkey=self.args.passkey)}
        link = ProbeLink(self, Owner(self, config))
        paired = False
        while True:
            device = await BleakScanner.find_device_by_filter(lambda d, _a: d.address.upper() == address.upper(),
                                                              timeout=10)
            if device is None:
                print("Di2 not found. Press a shifter and run again.")
                return
            disconnected = asyncio.Event()
            async with BleakClient(device, timeout=15, disconnected_callback=lambda _: disconnected.set()) as client:
                link.firmware = await link.read_text(client, etube.FIRMWARE_CHAR)
                link.battery = await link.read_battery(client)
                self.log("connected", firmware=link.firmware, battery=link.battery, mode=mode)
                services = {s.uuid: sorted(c.uuid[4:8] for c in s.characteristics) for s in client.services}
                self.log("services", **{k[4:8]: v for k, v in services.items()})
                link.mode = mode
                try:
                    if mode == "buttons":
                        await link.open_button_mode(client, disconnected)
                    else:
                        await client.start_notify(etube.DFLY_SWITCH, link.notification(etube.DFLY_SWITCH))
                except etube.LoginError as exc:
                    self.log("error", message=str(exc), wrong_passkey=exc.wrong_passkey)
                    return
                except Exception as exc:
                    if is_auth_error(exc) and not paired:
                        paired = True
                        self.log("pairing", message="encrypted link needed, pairing with the passkey")
                        try:
                            await link.pair(device.address)
                        except PairingError as error:
                            self.log("error", message=str(error))
                            return
                        continue  # reconnect, now paired
                    self.log("error", message=str(exc), error_type=type(exc).__name__)
                    return
                self.log("ready", message="session open; the derailleur will not shift until this tool ends")
                steps = DFLY_STEPS if mode == "dfly" else BUTTON_STEPS
                try:
                    if self.args.free:
                        print(f"Listening for {self.args.seconds:g} s: press anything.")
                        await asyncio.wait([asyncio.ensure_future(disconnected.wait())], timeout=self.args.seconds)
                    else:
                        await self.guided(steps)
                finally:
                    self.log("end", connected=client.is_connected)
            return

    def save(self):
        if self.args.output and self.records:
            path = Path(self.args.output)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(self.records, indent=1, ensure_ascii=False), encoding="utf-8")
            print(f"\nLog saved to {path.resolve()}  (it holds the device address; send it to the maintainer)")


async def main(args):
    probe = Probe(args)
    try:
        await probe.run()
    except KeyboardInterrupt:
        pass
    finally:
        probe.save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--address", help="Bluetooth address of the Di2; scanned when omitted")
    parser.add_argument("--dfly", action="store_true", help="listen to D-Fly 0x2AC2 instead of button mode")
    parser.add_argument("--passkey", default=DI2_DEFAULTS["passkey"], help="six digits, 000000 by default")
    parser.add_argument("--scan-only", action="store_true", help="list the Shimano devices and stop")
    parser.add_argument("--scan-seconds", type=float, default=8)
    parser.add_argument("--free", action="store_true", help="no prompts: just listen for --seconds")
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--output", default="di2-probe.json", help="JSON log to send back ('' for none)")
    try:
        asyncio.run(main(parser.parse_args()))
    except KeyboardInterrupt:
        pass
