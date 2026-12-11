"""Controllers in use (Zwift Click, Shimano Di2 or both) and the Di2 card on the Controller page.

Kept apart from desktop.py: desktop.py only calls build_devices(), build_di2_card(),
build_di2_guide() and refresh_devices().
"""
import copy

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QHBoxLayout, QInputDialog, QLabel, QLineEdit, QVBoxLayout

from swift_click.core.i18n import tr
from swift_click.core.paths import resource
from swift_click.core.settings import uses_click, uses_di2
from swift_click.ui.rail import set_live
from swift_click.ui.theme import color

DEVICE_CHOICES = (("Zwift Click", "click"), ("Shimano Di2", "di2"), ("Both", "both"))
DI2_INPUT_CHOICES = (("Buttons", "buttons"), ("D-Fly channels", "dfly"))
DI2_GUIDE = (
    "<b>1. Close E-TUBE PROJECT</b> on your phone: the Di2 accepts one app at a time.",
    "<b>2. Press a shifter</b> to wake the Di2, then click <b>Connect</b> on the Di2 card.",
    "<b>3. Pair</b> when Windows asks, with the Di2 passkey: <b>000000</b> unless you changed it in E-TUBE.",
    "<b>4. Press each paddle:</b> Button input shows what Swift Click receives. "
    "In <b>Buttons</b> mode the derailleur stops shifting while Swift Click is connected, "
    "and shifts normally again as soon as it disconnects. Nothing is changed on the Di2.",
    "<b>D-Fly channels</b> keep real shifting and read only the switches you set to D-Fly Ch1 to Ch4 "
    "in E-TUBE. A wired 11-speed system always uses this mode.",
)


# Assigning D-Fly channels happens once, in Shimano's own app; Swift Click never writes a Di2 setting.
DFLY_GUIDE = (
    "D-Fly channels keep real shifting: the paddles still shift, and only the switches you set to a "
    "channel reach Swift Click. Up to four channels, each with a simple, double and long press.",
    "<b>1. Open E-TUBE PROJECT Cyclist</b> on your phone and connect to the bike.",
    "<b>2. Go to Customize, then Switch function</b>, and pick a switch that does not shift: "
    "the hood buttons or the satellite buttons are the usual choice.",
    "<b>3. Set it to D-FLY Ch.1</b> (then the next switch to Ch.2, and so on up to Ch.4), and tap <b>Apply</b>.",
    "<b>4. Close E-TUBE PROJECT</b>, choose <b>D-Fly channels</b> above, and click <b>Connect</b>.",
    "<b>5. Press each switch:</b> Button input shows Ch1 to Ch4. Assign them on the Buttons page.",
    "A wired 11-speed system with the EW-WU111 unit is set up the same way in E-TUBE PROJECT.",
)


def _widgets():
    from swift_click.ui.desktop import card, label, push
    return card, label, push


def toggle_di2(w):
    link = w.controller.di2
    w.launch(link.stop() if link.running or link.connected else connect_di2(w))


def build_devices(w):
    """The always-available choice of controllers, at the top of the Controller page."""
    from swift_click.ui.controls import ChoiceGroup
    w.devices_choice = ChoiceGroup(translate=True)
    w.devices_choice.setAccessibleName("Controllers used by Swift Click")
    for text, value in DEVICE_CHOICES:
        w.devices_choice.addItem(text, value)
    w.devices_choice.setCurrentIndex(w.devices_choice.findData(w.controller.config.get("devices", "click")))
    w.devices_choice.currentIndexChanged.connect(lambda _: choose_devices(w, w.devices_choice.currentData()))
    return w.devices_choice


def build_di2_card(w):
    from swift_click.ui.controls import ChoiceGroup
    card, label, push = _widgets()
    surface, content = card()
    content.setContentsMargins(20, 18, 20, 18)
    content.setSpacing(14)
    line = QHBoxLayout()
    line.setSpacing(16)
    from swift_click.ui.desktop import PhotoTile
    w.di2_photo = PhotoTile(levers=True)
    line.addWidget(w.di2_photo, 0, Qt.AlignmentFlag.AlignTop)
    info = QVBoxLayout()
    info.setSpacing(2)
    w.di2_title = label("Shimano Di2", size=16)
    w.di2_title.setProperty("i18nUserText", True)
    info.addWidget(w.di2_title)
    w.di2_status = label("Not connected", "muted")
    w.di2_status.setWordWrap(False)
    info.addWidget(w.di2_status)
    w.di2_details = label("", "muted")
    info.addWidget(w.di2_details)
    # Name and state at the top, as on the Click card, not spread down the picture's height.
    info.addStretch()
    line.addLayout(info, 1)
    w.di2_connect = push("Connect", lambda: toggle_di2(w), True)
    w.di2_connect.setToolTip("Press a shifter to wake the Di2.")
    w.di2_connect.setAccessibleName("Connect the Di2")
    line.addWidget(w.di2_connect, 0, Qt.AlignmentFlag.AlignTop)
    content.addLayout(line)
    w.di2_note = label("", "muted")
    content.addWidget(w.di2_note)
    choice = QHBoxLayout()
    choice.setSpacing(12)
    w.di2_input = ChoiceGroup(translate=True)
    w.di2_input.setAccessibleName("How the Di2 sends its buttons")
    for text, value in DI2_INPUT_CHOICES:
        w.di2_input.addItem(text, value)
    w.di2_input.setCurrentIndex(w.di2_input.findData(w.controller.config["di2"]["input"]))
    w.di2_input.currentIndexChanged.connect(lambda _: choose_di2_input(w, w.di2_input.currentData()))
    choice.addWidget(w.di2_input, 1)
    w.di2_passkey = push("Passkey", lambda: change_passkey(w))
    w.di2_passkey.setObjectName("quiet")
    from swift_click.ui.icons import icon
    w.di2_passkey.setIcon(icon("edit"))
    w.di2_passkey.setProperty("i18nUserText", True)
    choice.addWidget(w.di2_passkey)
    w.di2_forget = push("Forget this Di2", lambda: forget_di2(w))
    w.di2_forget.setToolTip("Clear the saved Di2 so the next Connect searches again.")
    choice.addWidget(w.di2_forget)
    content.addLayout(choice)
    w.di2_received = label("Button input · waiting for a connection", "muted")
    w.di2_received.setProperty("i18nUserText", True)
    content.addWidget(w.di2_received)
    w.di2_card = surface
    return surface


def build_di2_guide(w):
    from swift_click.ui.connection_help import Disclosure
    _, label, _ = _widgets()
    w.di2_guide = Disclosure("Di2 guide")
    for step in DI2_GUIDE:
        text = label(step)
        text.setTextFormat(Qt.TextFormat.RichText)
        w.di2_guide.body.addWidget(text)
    return w.di2_guide


def build_dfly_guide(w):
    from swift_click.ui.connection_help import Disclosure
    _, label, _ = _widgets()
    w.dfly_guide = Disclosure("Set up the D-Fly channels")
    for step in DFLY_GUIDE:
        text = label(step)
        text.setTextFormat(Qt.TextFormat.RichText)
        w.dfly_guide.body.addWidget(text)
    return w.dfly_guide


def _di2_name(config):
    name = config["di2"]["name"]
    return "Shimano Di2" + (f" · {name}" if name else "")


def received_text(names, pressed, connected):
    if not connected:
        return tr("Button input · waiting for a connection")
    if pressed:
        return tr("Button input") + " · " + names
    return tr("Last button received") + " · " + names if names else tr("Button input · press a button to test")


def satellites_assigned(config):
    """Whether a satellite switch already has an assignment, so its card stays reachable."""
    from swift_click.core.settings import DEFAULT, DI2_BUTTON_KEYS
    return any(config["buttons"][key] != DEFAULT["buttons"][key] or config["enabled"][key] != DEFAULT["enabled"][key]
               for key in DI2_BUTTON_KEYS if key.endswith("_sat"))


def refresh_devices(w, status):
    """Show the cards of the controllers in use and the Di2 state."""
    from swift_click.ui.desktop import action_button, key_name
    config = w.controller.config
    click, di2 = uses_click(config), uses_di2(config)
    if w.devices_choice.currentData() != config.get("devices", "click"):
        blocked = w.devices_choice.blockSignals(True)
        w.devices_choice.setCurrentIndex(w.devices_choice.findData(config.get("devices", "click")))
        w.devices_choice.blockSignals(blocked)
    for widget in (w.click_card, w.click_advanced, w.controller_guide, w.rail.rows["click"]):
        widget.setVisible(click)
    for widget in (w.di2_card, w.di2_guide, w.dfly_guide, w.rail.rows["di2"]):
        widget.setVisible(di2)
    links = getattr(w, "guide_links", {})
    if links:
        links["controller"].setVisible(click)
        links["di2"].setVisible(di2)
    link = status["di2"]
    connecting = getattr(w, "connecting_di2", False)
    stopping = w.controller.di2.shutdown_lock.locked()
    state = ("Connected" if link["connected"] else "Searching…" if link["running"] or connecting
             else "Check the passkey" if link["problem"] == "passkey"
             else "Pairing needed" if link["problem"] == "pairing"
             else "Login refused" if link["problem"] == "refused" else "Not connected")
    w.di2_status.setText(state)
    w.di2_status.setToolTip(link["state"])
    set_live(w.di2_card, link["connected"])
    w.rail.rows["di2"].set_row("Shimano Di2", state, link["connected"])
    w.di2_photo.show_model(None, link["connected"])
    w.di2_title.setText(_di2_name(config))
    details = []
    if link["connected"]:
        details.append("Button mode" if link["mode"] == "buttons" else "D-Fly channels")
        if link["battery"] is not None:
            details.append(tr("Battery {percent}%").format(percent=link["battery"]))
        if link["firmware"]:
            details.append(tr("firmware {version}").format(version=link["firmware"]))
    elif link["problem"]:
        details.append(link["state"])
    w.di2_details.setText("   ·   ".join(tr(text) for text in details))
    w.di2_details.setVisible(bool(details))
    buttons_mode = (link["mode"] or config["di2"]["input"]) == "buttons"
    w.di2_note.setText("While connected, the paddles act as buttons and the derailleur does not shift."
                       if buttons_mode else "Real shifting stays on; only switches set to D-Fly channels reach Swift Click. "
                       "See Set up the D-Fly channels below.")
    busy = link["running"] or link["connected"]
    action_button(w.di2_connect, "Searching…" if connecting else "Disconnect" if busy else "Connect",
                  not busy and not connecting, not (connecting or stopping))
    idle = not (busy or connecting or stopping)
    w.di2_input.setEnabled(idle)
    w.di2_forget.setEnabled(idle and bool(config["di2"]["address"]))
    w.di2_passkey.setEnabled(idle)
    w.di2_passkey.setText(tr("Passkey {passkey}").format(passkey=config["di2"]["passkey"]))
    w.di2_passkey.setAccessibleName(tr("Change the Di2 passkey"))
    w.devices_choice.setEnabled(not (connecting or stopping))
    names = " · ".join(key_name(key) for key in sorted(link["pressed"] or link["last_pressed"]))
    w.di2_received.setText(received_text(names, bool(link["pressed"]), link["connected"]))
    status_color = color("success" if link["connected"] else "danger" if link["problem"] else "muted")
    if w.di2_status.property("statusColor") != status_color:
        w.di2_status.setStyleSheet(f"color:{status_color};font-weight:500")
        w.di2_status.setProperty("statusColor", status_color)
    tabs = click and di2 and w.editor.settings.currentIndex() == 0
    w.buttons_device.setVisible(tabs)
    w.profile_bar.trailing[0].setVisible(tabs)
    model = config.get("model", "click_v2_right")
    if w.buttons_device.property("model") != model:
        # The Click tab shows the photo of the model in use.
        from swift_click.ui.desktop import CONTROLLER_PHOTOS
        w.buttons_device.setProperty("model", model)
        photo = CONTROLLER_PHOTOS.get(model, CONTROLLER_PHOTOS["click_v2_right"])[0]
        w.buttons_device.buttons[0].setIcon(QIcon(str(resource("assets", photo))))
    shown = w.buttons_device.currentData() if click and di2 else ("di2" if di2 else "click")
    # The editor follows what the Di2 really sends: a wired unit answers on D-Fly channels even
    # when the setting says buttons.
    effective = link["mode"] or config["di2"]["input"]
    w.editor.apply_view(shown, config.get("model", "click_v2_right"), effective,
                        any(key.endswith("_sat") for key in link["seen"]) or satellites_assigned(config))
    wired = shown == "di2" and effective != config["di2"]["input"]
    w.buttons_note.setText("This Di2 is a wired system: its presses come through the four D-Fly channels, "
                           "so those are the buttons shown here." if wired else "")
    w.buttons_note.setVisible(wired)


def controllers_busy(w, status):
    """(busy, connected) over the controllers in use, for the session button."""
    config = w.controller.config
    states = []
    if uses_click(config):
        states.append((status["running"] or status["connected"], status["connected"]))
    if uses_di2(config):
        link = status["di2"]
        states.append((link["running"] or link["connected"], link["connected"]))
    return any(busy for busy, _ in states), bool(states) and all(connected for _, connected in states)


def _save(w, change):
    config = copy.deepcopy(w.controller.config)
    change(config)
    try:
        w.controller.save(config)
        return True
    except (ValueError, OSError) as exc:
        w.show_error(str(exc))
        return False


def choose_devices(w, devices):
    if devices is None or devices == w.controller.config.get("devices", "click"):
        return
    if not _save(w, lambda config: config.update(devices=devices)):
        blocked = w.devices_choice.blockSignals(True)
        w.devices_choice.setCurrentIndex(w.devices_choice.findData(w.controller.config.get("devices", "click")))
        w.devices_choice.blockSignals(blocked)
        return
    # A controller no longer in use is disconnected, so its presses stop.
    if not uses_di2(w.controller.config) and w.controller.di2.running:
        w.launch(w.controller.di2.stop())
    if not uses_click(w.controller.config) and w.controller.task and not w.controller.task.done():
        w.launch(w.controller.stop_click())
    w.refresh()


def choose_di2_input(w, value):
    if value is None or value == w.controller.config["di2"]["input"]:
        return
    if not w.controller.di2.running:
        w.controller.di2.mode = None  # forget the mode a previous session settled on
    if not _save(w, lambda config: config["di2"].update(input=value)):
        blocked = w.di2_input.blockSignals(True)
        w.di2_input.setCurrentIndex(w.di2_input.findData(w.controller.config["di2"]["input"]))
        w.di2_input.blockSignals(blocked)
    elif value == "dfly":
        w.dfly_guide.toggle.setChecked(True)  # the channels need setting up once in E-TUBE
    w.refresh()


def ask_passkey(w, current):
    dialog = QInputDialog(w)
    dialog.setOption(QInputDialog.InputDialogOption.UsePlainTextEditForTextInput, False)
    dialog.setWindowTitle("Swift Click")
    dialog.setLabelText(tr("Di2 passkey (six digits, 000000 unless changed in E-TUBE)"))
    dialog.setTextValue(current)
    dialog.setOkButtonText(tr("Save"))
    dialog.setCancelButtonText(tr("Cancel"))
    field = dialog.findChild(QLineEdit)
    if field is not None:
        field.setInputMask("999999")
        field.setProperty("i18nUserText", True)
    for text in dialog.findChildren(QLabel):
        text.setProperty("i18nUserText", True)
    if not dialog.exec():
        return None
    return dialog.textValue().strip()


def change_passkey(w):
    passkey = ask_passkey(w, w.controller.config["di2"]["passkey"])
    if passkey is None:
        return
    if _save(w, lambda config: config["di2"].update(passkey=passkey)):
        w.controller.di2.problem = None
    w.refresh()


def forget_di2(w):
    try:
        w.controller.di2.forget()
    except (ValueError, OSError) as exc:
        w.show_error(str(exc))
    w.refresh()


async def connect_di2(w):
    if getattr(w, "connecting_di2", False):
        return
    w.connecting_di2 = True
    w.refresh()
    try:
        controller = w.controller
        if controller.config_error is None and not w.save_bindings():
            return
        if not controller.config["di2"]["address"]:
            results = await controller.di2.scan()
            if not results:
                raise ValueError("Di2 not found. Press a shifter to wake it, close E-TUBE PROJECT, then try again.")
            if len(results) > 1:
                raise ValueError("Several Di2 systems found. Move the other bikes away and try again.")
            found = results[0]
            _save(w, lambda config: config["di2"].update(address=found["address"], name=found["name"][:60]))
        controller.di2.start()
    finally:
        w.connecting_di2 = False
        w.refresh()
