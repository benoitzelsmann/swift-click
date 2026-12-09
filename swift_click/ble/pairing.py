"""Bluetooth pairing with a passkey, for the Shimano Di2.

The Di2's E-TUBE service needs an encrypted link. Android and iOS pair on
their own; Windows refuses the access ("insufficient authentication") until the
device is paired, and Bleak only offers "just works" pairing. Windows pairing
here uses DeviceInformationCustomPairing with a PIN, the same passkey the rider
set in E-TUBE (000000 unless changed). macOS shows its own pairing prompt the
first time an encrypted characteristic is used, so there is nothing to call.
"""
import asyncio
import re
import sys

PAIRING_TIMEOUT_S = 30
# ATT "insufficient authentication" (0x05) and "insufficient encryption" (0x0F),
# as Bleak reports them, or as the raw Windows HRESULTs.
_AUTH_ERROR = re.compile(r"insufficient (authentication|encryption)|0x8065000[5f]|protocol error 0x0[5f]\b",
                         re.IGNORECASE)


class PairingError(RuntimeError):
    pass


def is_auth_error(exc):
    """True when an access failed because the link is not paired or encrypted."""
    return bool(_AUTH_ERROR.search(f"{type(exc).__name__} {exc}"))


def system_pairing_hint(platform=None):
    platform = platform or sys.platform
    if platform == "win32":
        return ("Pair the Di2 in Windows Settings › Bluetooth & devices › Add device, "
                "with its passkey (000000 unless you changed it in E-TUBE)")
    if platform == "darwin":
        return "Accept the macOS pairing request and enter the Di2 passkey (000000 unless you changed it)"
    return "Pair the Di2 in your system's Bluetooth settings with its passkey"


def _address_value(address):
    digits = address.replace(":", "").replace("-", "")
    if not re.fullmatch(r"[0-9A-Fa-f]{12}", digits):
        raise PairingError("This Bluetooth address cannot be paired from Swift Click")
    return int(digits, 16)


async def pair(address, passkey, *, platform=None, timeout=PAIRING_TIMEOUT_S):
    """Pair with the device at this address. Returns "paired", "already" or "system".

    "system" means the operating system pairs on its own when asked (macOS).
    Raises PairingError with a readable message otherwise."""
    platform = platform or sys.platform
    if platform != "win32":
        return "system"
    return await _pair_windows(address, passkey, timeout)


async def _pair_windows(address, passkey, timeout):
    from winrt.windows.devices.bluetooth import BluetoothLEDevice
    from winrt.windows.devices.enumeration import (
        DevicePairingKinds,
        DevicePairingProtectionLevel,
        DevicePairingResultStatus,
    )

    device = await BluetoothLEDevice.from_bluetooth_address_async(_address_value(address))
    if device is None:
        raise PairingError("Di2 not found · press a shifter to wake it, then try again")
    try:
        pairing = device.device_information.pairing
        if pairing.is_paired:
            return "already"
        if not pairing.can_pair:
            raise PairingError(system_pairing_hint("win32"))
        custom = pairing.custom
        asked = []

        def requested(_sender, args):
            asked.append(args.pairing_kind)
            if args.pairing_kind == DevicePairingKinds.PROVIDE_PIN:
                args.accept(passkey)
            else:
                args.accept()

        token = custom.add_pairing_requested(requested)
        try:
            kinds = (DevicePairingKinds.CONFIRM_ONLY | DevicePairingKinds.PROVIDE_PIN
                     | DevicePairingKinds.CONFIRM_PIN_MATCH)
            result = await asyncio.wait_for(
                custom.pair_async(kinds, DevicePairingProtectionLevel.ENCRYPTION), timeout)
        except TimeoutError:
            raise PairingError("Pairing took too long · press a shifter, then try again") from None
        finally:
            custom.remove_pairing_requested(token)
        status = result.status
        if status in (DevicePairingResultStatus.PAIRED, DevicePairingResultStatus.ALREADY_PAIRED):
            return "paired" if status == DevicePairingResultStatus.PAIRED else "already"
        if status == DevicePairingResultStatus.AUTHENTICATION_FAILURE:
            raise PairingError("Wrong Di2 passkey · check it in E-TUBE PROJECT")
        if status == DevicePairingResultStatus.AUTHENTICATION_TIMEOUT:
            raise PairingError("Pairing took too long · press a shifter, then try again")
        raise PairingError(f"Pairing refused ({status.name.lower().replace('_', ' ')}) · "
                           + system_pairing_hint("win32"))
    finally:
        device.close()
