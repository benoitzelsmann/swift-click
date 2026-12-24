"""Controllers in use (Zwift Click, Shimano Di2 or both) and the Di2 card on the Controller page.

Kept apart from desktop.py: desktop.py only calls build_devices(), build_di2_card(),
build_di2_guides() and refresh_devices().
"""
import copy

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QHBoxLayout, QInputDialog, QLabel, QLineEdit, QVBoxLayout

from swift_click.core.i18n import tr
from swift_click.core.paths import resource
from swift_click.core.settings import uses_click, uses_di2
from swift_click.ui.rail import set_live
from swift_click.ui.theme import color, current_mode

DEVICE_CHOICES = (("Zwift Click", "click"), ("Shimano Di2", "di2"), ("Both", "both"))
DI2_INPUT_CHOICES = (("Buttons", "buttons"), ("D-Fly channels", "dfly"))
DI2_GUIDE = (
    "<b>1. Close E-TUBE PROJECT</b> on your phone: the Di2 accepts one app at a time.",
    "<b>2. Press a shifter</b> to wake the Di2, then click <b>Connect</b> on the Di2 card. "
    "Close this guide if it hides the button.",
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
    "the hood buttons are the usual choice.",
    "<b>3. Set it to D-FLY Ch.1</b> (then the next switch to Ch.2, and so on up to Ch.4), and tap <b>Apply</b>.",
    "<b>4. Close E-TUBE PROJECT</b>, choose <b>D-Fly channels</b> on the Di2 card, and click <b>Connect</b>. "
    "Close this guide if it hides the button.",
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
    """The Di2 card, built like the Click card: Guide, Settings and Connect at the top right."""
    from swift_click.ui.card_parts import CardFooter, CardTray, card_label, icon_button, sectioned_card
    from swift_click.ui.controls import ChoiceGroup
    from swift_click.ui.desktop import PhotoTile, card_buttons, danger_button
    card, label, push = _widgets()
    surface, content, outer = sectioned_card(card)
    line = QHBoxLayout()
    line.setSpacing(16)
    w.di2_photo = PhotoTile(levers=True)
    line.addWidget(w.di2_photo, 0, Qt.AlignmentFlag.AlignTop)
    info = QVBoxLayout()
    info.setSpacing(3)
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
    w.di2_guide_button = icon_button("help", "Shimano Di2 guide")
    w.di2_settings_button = icon_button("settings", "Shimano Di2 settings")
    w.di2_connect = push("Connect", lambda: toggle_di2(w), True)
    w.di2_connect.setToolTip("Press a shifter to wake the Di2.")
    w.di2_connect.setAccessibleName("Connect the Di2")
    line.addLayout(card_buttons(w.di2_guide_button, w.di2_settings_button, w.di2_connect))
    content.addLayout(line)
    # The everyday choice stays on the card, as Keep awake does on the Click card.
    w.di2_input = ChoiceGroup(translate=True)
    w.di2_input.setAccessibleName("How the Di2 sends its buttons")
    for text, value in DI2_INPUT_CHOICES:
        w.di2_input.addItem(text, value)
    w.di2_input.setCurrentIndex(w.di2_input.findData(w.controller.config["di2"]["input"]))
    w.di2_input.currentIndexChanged.connect(lambda _: choose_di2_input(w, w.di2_input.currentData()))
    content.addWidget(w.di2_input, 0, Qt.AlignmentFlag.AlignLeft)
    w.di2_note = label("", "muted")
    content.addWidget(w.di2_note)
    w.di2_settings = CardTray(w.di2_settings_button)
    w.di2_settings.body.addWidget(card_label("Passkey"))
    w.di2_passkey = push("Passkey", lambda: change_passkey(w))
    from swift_click.ui.icons import icon
    w.di2_passkey.setIcon(icon("edit"))
    w.di2_passkey.setProperty("i18nUserText", True)
    w.di2_settings.body.addWidget(w.di2_passkey, alignment=Qt.AlignmentFlag.AlignLeft)
    w.di2_forget = danger_button(push("Forget this Di2", lambda: forget_di2(w)))
    w.di2_forget.setToolTip("Clear the saved Di2 so the next Connect searches again.")
    w.di2_settings.body.addWidget(w.di2_forget, alignment=Qt.AlignmentFlag.AlignLeft)
    w.di2_settings_hint = label("Disconnect to change these settings.", "muted")
    w.di2_settings.body.addWidget(w.di2_settings_hint)
    outer.addWidget(w.di2_settings)
    w.di2_received = label("Button input · waiting for a connection", "muted")
    w.di2_received.setProperty("i18nUserText", True)
    outer.addWidget(CardFooter(w.di2_received))
    w.di2_card = surface
    return surface


def build_di2_guides(w, drawer):
    """The Di2 guide and, for D-Fly channels, how to set them up in E-TUBE; the card's guide
    button opens the one that matches the input chosen."""
    from swift_click.ui.card_parts import TextGuide
    w.di2_guide = drawer.add("di2", "Shimano Di2 guide", TextGuide(DI2_GUIDE))
    w.dfly_guide = drawer.add("dfly", "Set up the D-Fly channels", TextGuide(DFLY_GUIDE))
    drawer.attach(w.di2_guide_button, ("di2", "dfly"), lambda: di2_guide_key(w))


def di2_guide_key(w):
    return "dfly" if w.controller.config["di2"]["input"] == "dfly" else "di2"


def _di2_name(config):
    name = config["di2"]["name"]
    return "Shimano Di2" + (f" · {name}" if name else "")


def received_text(names, pressed, connected):
    if not connected:
        return tr("Button input · waiting for a connection")
    if pressed:
        return tr("Button input") + " · " + names
    return tr("Last button received") + " · " + names if names else tr("Button input · press a button to test")


def refresh_devices(w, status):
    """Show the cards of the controllers in use and the Di2 state."""
    from swift_click.ui.desktop import action_button, key_name
    config = w.controller.config
    click, di2 = uses_click(config), uses_di2(config)
    if w.devices_choice.currentData() != config.get("devices", "click"):
        blocked = w.devices_choice.blockSignals(True)
        w.devices_choice.setCurrentIndex(w.devices_choice.findData(config.get("devices", "click")))
        w.devices_choice.blockSignals(blocked)
    for widget in (w.click_card, w.rail.rows["click"]):
        widget.setVisible(click)
    for widget in (w.di2_card, w.rail.rows["di2"]):
        widget.setVisible(di2)
    # The guide of a controller no longer in use closes with its card.
    drawer = w.controller_guides
    if (drawer.current == "controller" and not click) or (drawer.current in ("di2", "dfly") and not di2):
        drawer.close_guide()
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
    elif link["trouble"]:
        details.append(link["trouble"])
    w.di2_details.setText("   ·   ".join(tr(text) for text in details))
    w.di2_details.setVisible(bool(details))
    buttons_mode = (link["mode"] or config["di2"]["input"]) == "buttons"
    w.di2_note.setText("While connected, the paddles act as buttons and the derailleur does not shift."
                       if buttons_mode else "Real shifting stays on; only switches set to D-Fly channels reach Swift Click.")
    busy = link["running"] or link["connected"]
    action_button(w.di2_connect, "Searching…" if connecting else "Disconnect" if busy else "Connect",
                  not busy and not connecting, not (connecting or stopping))
    idle = not (busy or connecting or stopping)
    w.di2_input.setEnabled(idle)
    w.di2_forget.setEnabled(idle and bool(config["di2"]["address"]))
    w.di2_passkey.setEnabled(idle)
    w.di2_settings_hint.setVisible(busy or connecting)
    # The tray names the setting; the button shows its value and changes it.
    w.di2_passkey.setText(config["di2"]["passkey"])
    w.di2_passkey.setAccessibleName(tr("Change the Di2 passkey"))
    # Also locked while the Click is searched: it would connect after being put aside.
    w.devices_choice.setEnabled(not (connecting or stopping or w.connecting_ble))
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
    drawing = [current_mode(), w.devicePixelRatioF()]
    if w.buttons_device.property("drawing") != drawing:
        # The Di2 tab shows the lever drawing, made for the current theme and screen.
        from swift_click.ui.rail import lever_pixmap
        w.buttons_device.setProperty("drawing", drawing)
        w.buttons_device.buttons[1].setIcon(QIcon(lever_pixmap(22, w.devicePixelRatioF())))
    shown = w.buttons_device.currentData() if click and di2 else ("di2" if di2 else "click")
    # The editor follows what the Di2 really sends: a wired unit answers on D-Fly channels even
    # when the setting says buttons.
    effective = link["mode"] or config["di2"]["input"]
    w.editor.apply_view(shown, config.get("model", "click_v2_right"), effective)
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
        w.controller_guides.open_guide("dfly")  # the channels need setting up once in E-TUBE
    elif w.controller_guides.current == "dfly":
        w.controller_guides.open_guide("di2")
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
