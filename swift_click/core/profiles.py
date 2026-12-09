"""Named button configurations ("Free ride", "ERG", "TPV"), each tied to one riding app.

The active configuration's assignments are the live "buttons" and "enabled": they are what the
controller uses and what the Buttons page edits. Its stored copy is brought up to date whenever
another configuration becomes active, so editing never has to touch two places.
"""
import copy
import uuid

from swift_click.core import riding_app
from swift_click.core.settings import action_id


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


def create(config, name, app):
    """A new configuration made active, starting from the current assignments usable with app."""
    result = copy.deepcopy(config)
    _store_active(result)
    ident = str(uuid.uuid4())
    start = adapted(assignments(result), app)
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
        return create(config, name, app)[0]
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
