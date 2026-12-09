"""Trainer apps that speak OpenBikeControl: their announcement and display names."""

SERVICE_UUID = "d273f680-d548-419d-b9d1-fa0472345229"
BUTTON_STATE_UUID = "d273f681-d548-419d-b9d1-fa0472345229"
HAPTIC_UUID = "d273f682-d548-419d-b9d1-fa0472345229"
APP_INFO_UUID = "d273f683-d548-419d-b9d1-fa0472345229"

# Application identifiers sent in the 0x04 message. Unknown ones are shown as sent.
# Only "mywhoosh" is confirmed; the others are to be checked against a live log.
KNOWN_APPS = {"mywhoosh": "MyWhoosh", "incyclist": "Incyclist",
              "trainingpeaks": "TrainingPeaks Virtual", "trainingpeaks-virtual": "TrainingPeaks Virtual",
              "tpv": "TrainingPeaks Virtual"}
MAX_TEXT = 32
# Direct Connect apps may enable notifications without ever naming themselves.
UNNAMED = ""


def app_info(app_id, version, buttons):
    """Validated application information; an empty button list means every button."""
    if len(app_id) > MAX_TEXT or len(version) > MAX_TEXT:
        raise ValueError("Invalid application information")
    return {"id": app_id.decode("utf-8", errors="strict").lower(),
            "version": version.decode("utf-8", errors="strict"), "buttons": list(buttons)}


def parse_app_info(data):
    """Decode a complete 0x04 message, as written to the App Information characteristic."""
    data = bytes(data)
    try:
        if data[0] != 0x04 or data[1] != 1:
            raise ValueError("Invalid application information")
        end = 3 + data[2]
        app_id = data[3:end]
        size = data[end]
        version = data[end + 1:end + 1 + size]
        end += 1 + size
        count = data[end]
        buttons = data[end + 1:end + 1 + count]
    except IndexError:
        raise ValueError("Truncated application information") from None
    if len(app_id) != data[2] or len(version) != size or len(buttons) != count:
        raise ValueError("Truncated application information")
    return app_info(app_id, version, buttons)


def display_name(app_id):
    if not app_id:
        return "Direct Connect app"
    if app_id in KNOWN_APPS:
        return KNOWN_APPS[app_id]
    return " ".join(part.capitalize() for part in app_id.replace("_", "-").split("-") if part) or app_id


def accepts(info, button):
    return not info["buttons"] or button in info["buttons"]
