"""Named button configurations ("Free ride", "ERG", "TPV", "Incyclist"), each tied to one riding app.

The active configuration's assignments are the live "buttons" and "enabled": they are what the
controller uses and what the Buttons page edits. Its stored copy is brought up to date whenever
another configuration becomes active, so editing never has to touch two places.
"""
import copy
import uuid

from swift_click.core import riding_app
from swift_click.core.settings import action_id


# Ready-to-ride assignments, single presses only: a double press would delay every single one.
# Click V2: + and B shift; Z, Y, A sit left, top, right. Click V1: + and −. Di2 levers keep
# Shimano's sense: on the right, R1 goes to a larger sprocket (easier), on the left L1 to the big ring.
# The hood buttons and the D-Fly channels 1 and 2 (left and right hood tops) turn left and right.
# The layout shown on swiftclick.org for each riding app (key: gesture: action).
# Y and B shift on a single press; double and long presses add the app's extras.
SHARED_DEFAULTS = {
    "y": {"short": "shift_up"},
    "b": {"short": "shift_down"},
    "z": {"long": "media_previous"},
    "a": {"long": "media_next"},
    "plus": {"short": "media_play_pause", "double": "capture_screenshot", "long": "capture_replay"},
    "minus": {"short": "shift_down"},
    "di2_right_outer": {"short": "shift_down"}, "di2_right_inner": {"short": "shift_up"},
    "di2_left_outer": {"short": "shift_up"}, "di2_left_inner": {"short": "shift_down"},
}
APP_DEFAULTS = {
    riding_app.MYWHOOSH: {
        "y": {"double": "junction_straight", "long": "intensity_up"},
        "z": {"short": "junction_left", "hold": "whoosh_left"},
        "b": {"long": "intensity_down"},
        "a": {"short": "junction_right", "hold": "whoosh_right"},
        "di2_left_hood": {"short": "junction_left"}, "di2_right_hood": {"short": "junction_right"},
        "di2_ch1": {"short": "junction_left"}, "di2_ch2": {"short": "junction_right"},
    },
    # Incyclist: long Y / B set the workout intensity (power outside a workout), Z and A step
    # through the workout's intervals.
    riding_app.INCYCLIST: {
        "y": {"long": "obc_difficulty_up"},
        "z": {"short": "obc_previous_interval"},
        "b": {"long": "obc_difficulty_down"},
        "a": {"short": "obc_skip_interval"},
        "di2_left_hood": {"short": "obc_previous_interval"}, "di2_right_hood": {"short": "obc_skip_interval"},
        "di2_ch1": {"short": "obc_difficulty_down"}, "di2_ch2": {"short": "obc_difficulty_up"},
    },
    riding_app.TPV: {
        "y": {"double": "obc_skip_interval", "long": "obc_difficulty_up"},
        "z": {"short": "obc_camera", "hold": "obc_brake"},
        "b": {"long": "obc_difficulty_down"},
        "a": {"short": "obc_hud"},
        "di2_left_hood": {"short": "whoosh_left"}, "di2_right_hood": {"short": "whoosh_right"},
        "di2_ch1": {"short": "obc_camera"}, "di2_ch2": {"short": "obc_hud"},
    },
}


def defaults(app, model="click_v2_right"):
    """The assignments a new rider starts with for app."""
    from swift_click.core.settings import DEFAULT
    result = {"buttons": copy.deepcopy(DEFAULT["buttons"]), "enabled": copy.deepcopy(DEFAULT["enabled"])}
    for layer in (SHARED_DEFAULTS, APP_DEFAULTS.get(app, {})):
        for key, gestures in layer.items():
            for gesture, action in gestures.items():
                result["buttons"][key][gesture] = action
                result["enabled"][key][gesture] = True
    if model == "click_v1":
        # The Click V1 only has + and −: both shift, on a single press.
        result["buttons"]["plus"] = copy.deepcopy(DEFAULT["buttons"]["plus"]) | {"short": "shift_up"}
        result["enabled"]["plus"] = copy.deepcopy(DEFAULT["enabled"]["plus"])
    return result


def unassigned(config):
    """True while no button does anything: a fresh setup."""
    return all(action_id(binding) == "none" for gestures in config["buttons"].values() for binding in gestures.values())


def assignments(config):
    return {"buttons": copy.deepcopy(config["buttons"]), "enabled": copy.deepcopy(config["enabled"])}


def adapted(saved, app):
    """Assignments usable with app: actions only another app understands are cleared."""
    result = copy.deepcopy(saved)
    for gestures in result["buttons"].values():
        for kind, binding in gestures.items():
            if not riding_app.supports(app, action_id(binding)):
                gestures[kind] = "none"
    return result


def _next_use(config):
    return 1 + max((profile["used"] for profile in config["profiles"].values()), default=0)


def _store_active(config):
    active = config["profiles"].get(config["profile"])
    if active is not None:
        active.update(assignments(config))


def ordered(config):
    """Configurations in creation order, as (id, configuration)."""
    return list(config["profiles"].items())


def active(config):
    return config["profiles"].get(config["profile"])


def latest(config, app):
    """The configuration last used with app, or None."""
    candidates = [(profile["used"], ident) for ident, profile in config["profiles"].items() if profile["app"] == app]
    return max(candidates)[1] if candidates else None


def create(config, name, app, start=None):
    """A new configuration made active, starting from start, or the current assignments usable with app.

    A setup where no button does anything yet starts from the app's defaults."""
    result = copy.deepcopy(config)
    _store_active(result)
    ident = str(uuid.uuid4())
    if start is None:
        start = defaults(app, result.get("model")) if unassigned(result) else adapted(assignments(result), app)
    result["profiles"][ident] = {"name": name.strip(), "app": app, "used": _next_use(result), **copy.deepcopy(start)}
    result.update(start)
    result["profile"] = ident
    return result, ident


def ensure(config, app, name):
    """A configuration with an active one: the first is made from the assignments already in use."""
    if config["profile"] in config["profiles"]:
        return config
    return create(config, name, app)[0]


def activate(config, ident):
    result = copy.deepcopy(config)
    if ident not in result["profiles"]:
        raise ValueError("This configuration no longer exists.")
    _store_active(result)
    target = result["profiles"][ident]
    result.update(copy.deepcopy({"buttons": target["buttons"], "enabled": target["enabled"]}))
    target["used"] = _next_use(result)
    result["profile"] = ident
    return result


def for_app(config, app, name):
    """The configuration to ride app with: the last one used with it, or a new one named name."""
    ident = latest(config, app)
    if ident is None:
        # A first configuration for this app starts ready to ride with it.
        return create(config, name, app, defaults(app, config.get("model")))[0]
    return config if ident == config["profile"] else activate(config, ident)


def rename(config, ident, name):
    result = copy.deepcopy(config)
    result["profiles"][ident]["name"] = name.strip()
    return result


def delete(config, ident):
    """Remove a configuration; deleting the active one switches to the last one used with its app."""
    if len(config["profiles"]) < 2:
        raise ValueError("Keep at least one configuration.")
    result = copy.deepcopy(config)
    if ident == result["profile"]:
        app = result["profiles"][ident]["app"]
        others = {key: value for key, value in result["profiles"].items() if key != ident}
        same = [(p["used"], key) for key, p in others.items() if p["app"] == app]
        choice = max(same or [(p["used"], key) for key, p in others.items()])[1]
        result = activate(result, choice)
    del result["profiles"][ident]
    return result
