"""The riding app in use: MyWhoosh, Incyclist or TrainingPeaks Virtual (TPV), one at a time.

The choice is saved with the window preferences (link/app, and link/service for the network). This module keeps it for the code
that finds, opens and records the app's own window, which never reads the preferences itself.
"""
import sys
from pathlib import PureWindowsPath

MYWHOOSH, INCYCLIST, TPV = "mywhoosh", "incyclist", "tpv"
APPS = (MYWHOOSH, INCYCLIST, TPV)
NAMES = {MYWHOOSH: "MyWhoosh", INCYCLIST: "Incyclist", TPV: "TPV"}
FULL_NAMES = {MYWHOOSH: "MyWhoosh", INCYCLIST: "Incyclist", TPV: "TrainingPeaks Virtual"}
LOGOS = {MYWHOOSH: "mywhoosh.png", INCYCLIST: "incyclist.png", TPV: "tpv.png"}
# Program names of each app's own window. TPV's launcher only updates and starts the game.
PROGRAMS = {MYWHOOSH: ("mywhoosh",), INCYCLIST: ("incyclist",), TPV: ("tpvirtual",)}
# Names in the Windows Start menu (Get-StartApps) and in the macOS Applications folder.
START_MENU = {MYWHOOSH: r"^MyWhoosh(?: HD)?$", INCYCLIST: r"^Incyclist$",
              TPV: r"^(?:TPVirtual|TrainingPeaks Virtual)$"}
MAC_NAMES = {MYWHOOSH: "MyWhoosh", INCYCLIST: "Incyclist", TPV: "TPVirtual"}
# Moving through MyWhoosh's menus is not tried on a Mac yet: no menu actions, Navigation
# configuration or frame there. Remove this switch once it is.
MENUS = sys.platform != "darwin"
# Actions only one app understands: MyWhoosh junction buttons, ERG intensity, Free ride and menus.
ONLY = {MYWHOOSH: ("junction_left", "junction_straight", "junction_right", "junction_next",
                   "intensity_down", "intensity_up", "free_ride",
                   "menu_up", "menu_down", "menu_left", "menu_right", "menu_select", "menu_back",
                   "profile_navigation")}
# Actions an app ignores although no other app owns them: Incyclist has no steering.
IGNORED = {INCYCLIST: ("whoosh_left", "whoosh_right")}
# Same button, the app's own word: in Incyclist "difficulty" sets the workout intensity
# (or the power outside a workout). MyWhoosh's Pause button resumes the workout too.
LABELS = {MYWHOOSH: {"obc_pause": "Pause / resume"},
          INCYCLIST: {"obc_difficulty_up": "Intensity +", "obc_difficulty_down": "Intensity −"}}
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
    if action in IGNORED.get(app, ()):
        return False
    return not any(action in actions for other, actions in ONLY.items() if other != app)


def label(action, default, app=None):
    """An action's name as the app calls it, else its usual name."""
    return LABELS.get(app or _current, {}).get(action, default)


def is_app_path(path, app=None):
    """Whether a program path is the riding app's own window (the current app by default)."""
    stem = PureWindowsPath(str(path or "")).stem.casefold()
    return "launcher" not in stem and any(program in stem for program in PROGRAMS[app or _current])


def any_app_path(path):
    """Whether a program is one of the riding apps, chosen or not: routines never close either."""
    return any(is_app_path(path, app) for app in APPS)
