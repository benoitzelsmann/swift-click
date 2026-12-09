"""The Riding app page: which service Swift Click announces and which apps are connected."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QDialog, QLabel, QPushButton, QVBoxLayout

from swift_click.core.i18n import tr
from swift_click.core.paths import resource
from swift_click.core.settings import ACTIONS, OBC_ACTIONS
from swift_click.obc.apps import display_name
from swift_click.obc.server import DIRECT_CONNECT, OPENBIKECONTROL, SERVICES

SERVICE_KEY = "link/service"
SERVICE_CHOICES = (("MyWhoosh, Incyclist and others", OPENBIKECONTROL), ("TrainingPeaks Virtual", DIRECT_CONNECT))
HINTS = {OPENBIKECONTROL: "In MyWhoosh, click the OpenBikeControl handlebar, then accept with YES.",
         DIRECT_CONNECT: "In TrainingPeaks Virtual, open the pairing screen and choose Swift Click."}
TPV_GUIDE = (
    "<b>1. Click Connect</b> above to start the Swift Click connection.",
    "<b>2. In TrainingPeaks Virtual,</b> open the pairing screen and choose <b>Swift Click</b>.",
    "<b>3. Check</b> that Swift Click shows <b>Connected</b>, then assign gears under <b>Buttons</b>.",
)
READY_MESSAGES = {OPENBIKECONTROL: "Accept the connection in the app to finish.",
                  DIRECT_CONNECT: "Pair Swift Click in TrainingPeaks Virtual to finish."}


def current_service(preferences):
    value = preferences.value(SERVICE_KEY, OPENBIKECONTROL)
    return value if value in SERVICES else OPENBIKECONTROL


def connected_apps(w):
    return w.shifter.connected_apps() if w.is_ready else []


def remember_apps(w):
    """Keep the last apps seen per service, so the picker and titles work while they are closed."""
    apps = connected_apps(w)
    if not apps:
        return
    service = current_service(w.preferences)
    buttons = "all" if any(not app["buttons"] for app in apps) else ",".join(
        str(b) for b in sorted({b for app in apps for b in app["buttons"]}))
    names = " · ".join(dict.fromkeys(app["name"] for app in apps))
    if (w.preferences.value(f"apps/{service}/buttons") != buttons
            or w.preferences.value(f"apps/{service}/name") != names):
        w.preferences.setValue(f"apps/{service}/buttons", buttons)
        w.preferences.setValue(f"apps/{service}/name", names)


def accepted_buttons(w):
    """Buttons the riding app takes, from the connected apps or the last ones seen; None means every button."""
    apps = connected_apps(w)
    if apps:
        if any(not app["buttons"] for app in apps):
            return None
        return {b for app in apps for b in app["buttons"]}
    saved = w.preferences.value(f"apps/{current_service(w.preferences)}/buttons")
    if not isinstance(saved, str) or not saved or saved == "all":
        return None
    try:
        return {int(b) for b in saved.split(",")}
    except ValueError:
        return None


def offered(w, action):
    """Riding app actions other than gears and steering appear only when the app takes them."""
    if action not in OBC_ACTIONS:
        return True
    accepted = accepted_buttons(w)
    return accepted is None or ACTIONS[action][0] in accepted


def app_title(w):
    apps = connected_apps(w)
    if apps:
        return " · ".join(dict.fromkeys(app["name"] for app in apps))
    saved = w.preferences.value(f"apps/{current_service(w.preferences)}/name")
    return saved if isinstance(saved, str) and saved else "Riding app"


def app_icon(title):
    if title.split(" · ")[0] == display_name("mywhoosh"):
        return QIcon(str(resource("assets", "mywhoosh.png")))
    return None


def choose_service(w, value):
    if value not in SERVICES or value == current_service(w.preferences):
        return
    w.preferences.setValue(SERVICE_KEY, value)
    w.preferences.sync()
    if w.service_task and not w.service_task.done():
        w.launch(w.recover_link())
    w.refresh()


def refresh_app_card(w, running):
    """Update the riding app card and its rail row; returns whether an app is connected."""
    from swift_click.ui.rail import set_live
    from swift_click.ui.icons import icon
    service = current_service(w.preferences)
    apps = connected_apps(w)
    connected = bool(apps)
    title = app_title(w)
    w.app_title.setText(title)
    picture = app_icon(title) or icon("bike", role="accent")
    if w.app_badge.property("appTitle") != title:
        w.app_badge.set_icon(picture)
        w.app_badge.setProperty("appTitle", title)
    state = ("Connected" if connected else "Waiting for an app" if w.is_ready
             else "Connecting…" if running else "Not connected")
    w.game_status.setText(state)
    set_live(w.app_card, connected)
    w.rail.rows["app"].set_row(title, state, connected)
    if len(apps) == 1:
        versions = tr("Version {version}").format(version=apps[0]["version"]) if apps[0]["version"] else ""
    else:
        versions = " · ".join(f"{app['name']} {app['version']}".strip() for app in apps)
    w.app_details.setText(versions)
    w.app_details.setVisible(bool(versions))
    whoosh = any(app["id"] == "mywhoosh" for app in apps)
    if whoosh:
        from swift_click.ble.controller import ROUTE_BUTTONS
        keyboard = w.controller.config.get("navigation", {}).get("route_via", "network") == "keyboard"
        network = not keyboard and all(w.shifter.supports(b) for b in ROUTE_BUTTONS.values())
        w.route_status.setText("Directions sent through the network link" if network else
                               "Directions sent as A / D keys: keep MyWhoosh in front")
    w.route_status.setVisible(whoosh)
    w.game_hint.setText(HINTS[service])
    w.game_hint.setVisible(w.is_ready and not connected)
    if w.service_choice.currentData() != service:
        w.service_choice.blockSignals(True)
        w.service_choice.setCurrentIndex(max(0, w.service_choice.findData(service)))
        w.service_choice.blockSignals(False)
    # MyWhoosh's own helpers only make sense when the OpenBikeControl service is announced.
    w.open_game_button.setVisible(service == OPENBIKECONTROL)
    w.game_guide.setVisible(service == OPENBIKECONTROL)
    w.mywhoosh_options.setVisible(service == OPENBIKECONTROL)
    w.tpv_guide.setVisible(service == DIRECT_CONNECT)
    remember_apps(w)
    return connected


def ask_first_service(parent=None):
    """First-launch choice of the announced service; None when the dialog is closed."""
    dialog = QDialog(parent)
    dialog.setWindowTitle("Swift Click")
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(28, 24, 28, 24)
    layout.setSpacing(14)
    title = QLabel(tr("Which app do you ride with?"))
    title.setStyleSheet("font-size:16px;font-weight:600")
    layout.addWidget(title)
    from swift_click.ui.controls import ChoiceGroup
    picker = ChoiceGroup()
    picker.setAccessibleName(tr("Riding app"))
    for text, value in SERVICE_CHOICES:
        picker.addItem(tr(text), value)
    picker.setCurrentIndex(0)
    layout.addWidget(picker)
    note = QLabel(tr("You can change this at any time on the Riding app page."))
    note.setObjectName("muted")
    note.setWordWrap(True)
    layout.addWidget(note)
    button = QPushButton(tr("Continue"))
    button.setDefault(True)
    button.clicked.connect(dialog.accept)
    layout.addWidget(button, 0, Qt.AlignmentFlag.AlignRight)
    dialog.setMinimumWidth(460)
    return picker.currentData() if dialog.exec() == QDialog.DialogCode.Accepted else None
