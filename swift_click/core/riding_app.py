"""The riding app in use: MyWhoosh or TrainingPeaks Virtual (TPV), never both at once.

The choice is saved with the window preferences (link/service). This module keeps it for the code
that finds, opens and records the app's own window, which never reads the preferences itself.
"""
from pathlib import PureWindowsPath

MYWHOOSH, TPV = "mywhoosh", "tpv"
APPS = (MYWHOOSH, TPV)
NAMES = {MYWHOOSH: "MyWhoosh", TPV: "TPV"}
FULL_NAMES = {MYWHOOSH: "MyWhoosh", TPV: "TrainingPeaks Virtual"}
LOGOS = {MYWHOOSH: "mywhoosh.png", TPV: "tpv.png"}
# Program names of each app's own window. TPV's launcher only updates and starts the game.
PROGRAMS = {MYWHOOSH: ("mywhoosh",), TPV: ("tpvirtual",)}
# Names in the Windows Start menu (Get-StartApps) and in the macOS Applications folder.
START_MENU = {MYWHOOSH: r"^MyWhoosh(?: HD)?$", TPV: r"^(?:TPVirtual|TrainingPeaks Virtual)$"}
MAC_NAMES = {MYWHOOSH: "MyWhoosh", TPV: "TPVirtual"}
# Actions only one app understands: MyWhoosh junction buttons and ERG intensity.
ONLY = {MYWHOOSH: ("junction_left", "junction_straight", "junction_right", "intensity_down", "intensity_up")}
_current = MYWHOOSH


def current():
    return _current


def set_current(app):
    global _current
    if app not in APPS:
        raise ValueError("Unknown riding app")
    _current = app


def name(app=None):
    return NAMES[app or _current]


def supports(app, action):
    """Whether an action means something to the app: another app's own actions do not."""
    return not any(action in actions for other, actions in ONLY.items() if other != app)


def is_app_path(path, app=None):
    """Whether a program path is the riding app's own window (the current app by default)."""
    stem = PureWindowsPath(str(path or "")).stem.casefold()
    return "launcher" not in stem and any(program in stem for program in PROGRAMS[app or _current])


def any_app_path(path):
    """Whether a program is one of the riding apps, chosen or not: routines never close either."""
    return any(is_app_path(path, app) for app in APPS)
