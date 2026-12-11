"""Named button configurations ("Free ride", "ERG", "TPV"), each tied to one riding app.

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
COMMON_DEFAULTS = {"plus": "shift_up", "b": "shift_down", "minus": "shift_down",
                   "di2_right_outer": "shift_down", "di2_right_inner": "shift_up",
                   "di2_left_outer": "shift_up", "di2_left_inner": "shift_down"}
APP_DEFAULTS = {
    riding_app.MYWHOOSH: {"z": "junction_left", "y": "junction_straight", "a": "junction_right",
                          "di2_left_hood": "junction_left", "di2_right_hood": "junction_right",
                          "di2_ch1": "junction_left", "di2_ch2": "junction_right"},
    riding_app.TPV: {"z": "whoosh_left", "y": "obc_camera", "a": "whoosh_right",
                     "di2_left_hood": "whoosh_left", "di2_right_hood": "whoosh_right",
                     "di2_ch1": "whoosh_left", "di2_ch2": "whoosh_right"},
}


def defaults(app):
    """The assignments a new rider starts with for app."""
    from swift_click.core.settings import DEFAULT
    result = {"buttons": copy.deepcopy(DEFAULT["buttons"]), "enabled": copy.deepcopy(DEFAULT["enabled"])}
    for key, action in {**COMMON_DEFAULTS, **APP_DEFAULTS.get(app, {})}.items():
        result["buttons"][key]["short"] = action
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
        start = defaults(app) if unassigned(result) else adapted(assignments(result), app)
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
        return create(config, name, app, defaults(app))[0]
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
