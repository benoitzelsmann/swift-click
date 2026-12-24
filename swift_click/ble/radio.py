"""Bluetooth switched off, missing or not allowed: said in words the rider can act on."""
import contextlib

from bleak.exc import BleakBluetoothNotAvailableError, BleakBluetoothNotAvailableReason as Reason

RETRY_S = 2


def problem(exc):
    """What to tell the rider when Bluetooth itself is not available, None for any other error."""
    if not isinstance(exc, BleakBluetoothNotAvailableError):
        return None
    if exc.reason == Reason.POWERED_OFF:
        return "Bluetooth is off · turn it on"
    if exc.reason in (Reason.NO_BLUETOOTH, Reason.NO_BLE_CENTRAL_ROLE):
        return "No Bluetooth found on this computer"
    if exc.reason in (Reason.DENIED_BY_USER, Reason.DENIED_BY_SYSTEM, Reason.DENIED_BY_UNKNOWN):
        return "Bluetooth is not allowed for Swift Click · allow it in the system's privacy settings"
    return "Bluetooth is not available"


@contextlib.contextmanager
def in_words():
    try:
        yield
    except BleakBluetoothNotAvailableError as exc:
        raise RuntimeError(problem(exc)) from exc
