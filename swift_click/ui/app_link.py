"""The Riding app page: the app ridden, the service Swift Click announces for it, the apps connected."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QLabel, QPushButton, QVBoxLayout

from swift_click.core import riding_app
from swift_click.core.i18n import tr
from swift_click.core.settings import ACTIONS, OBC_ACTIONS
from swift_click.mywhoosh.ride_bar import ON_SCREEN
from swift_click.obc.server import DIRECT_CONNECT, OPENBIKECONTROL

SERVICE_KEY, APP_KEY = "link/service", "link/app"
# The rider picks an app; the app decides how Swift Click announces itself on the network.
# MyWhoosh and Incyclist both find OpenBikeControl's own service; TPV finds Direct Connect.
APP_CHOICES = (("MyWhoosh", riding_app.MYWHOOSH), ("Incyclist", riding_app.INCYCLIST),
               ("TrainingPeaks Virtual", riding_app.TPV))
APP_SERVICES = {riding_app.MYWHOOSH: OPENBIKECONTROL, riding_app.INCYCLIST: OPENBIKECONTROL,
                riding_app.TPV: DIRECT_CONNECT}
# Before Incyclist had its own choice, only the service was saved.
SERVICE_APPS = {OPENBIKECONTROL: riding_app.MYWHOOSH, DIRECT_CONNECT: riding_app.TPV}
HINTS = {riding_app.MYWHOOSH: "In MyWhoosh, click the OpenBikeControl handlebar, then accept with YES.",
         riding_app.INCYCLIST: "In Incyclist, open the pairing screen and turn on Swift Click under Controller.",
         riding_app.TPV: "In TPV, open the pairing screen and choose Swift Click."}
TPV_GUIDE = (
    "<b>1. Click Connect</b> on the card to start the Swift Click connection. Close this guide if it hides the button.",
    "<b>2. In TPV,</b> open the pairing screen and choose <b>Swift Click</b>.",
    "<b>3. Check</b> that Swift Click shows <b>Connected</b>, then assign gears under <b>Buttons</b>.",
)
INCYCLIST_GUIDE = (
    "<b>1. Click Connect</b> on the card to start the Swift Click connection. Close this guide if it hides the button.",
    ("<b>2. In Incyclist,</b> open the pairing screen: <b>Swift Click</b> appears under <b>Controller</b>. "
     "Turn it on."),
    "<b>3. Check</b> that Swift Click shows <b>Connected</b>, then assign buttons under <b>Buttons</b>.",
    "Incyclist takes gears, intensity (power outside a workout) and the next or previous interval.",
)
READY_MESSAGES = {OPENBIKECONTROL: "Accept the connection in the app to finish.",
                  DIRECT_CONNECT: "Pair Swift Click in TPV to finish."}


def current_app(preferences):
    """The app chosen; a choice saved before Incyclist existed comes from the service."""
    value = preferences.value(APP_KEY)
    if value in riding_app.APPS:
        return value
    return SERVICE_APPS.get(preferences.value(SERVICE_KEY, OPENBIKECONTROL), riding_app.MYWHOOSH)


def current_service(preferences):
    return APP_SERVICES[current_app(preferences)]


def save_app(preferences, app):
    preferences.setValue(APP_KEY, app)
    preferences.setValue(SERVICE_KEY, APP_SERVICES[app])


def connected_apps(w):
    return w.shifter.connected_apps() if w.is_ready else []


def seen_key(preferences, field):
    """Where the last apps seen for the app chosen are kept; MyWhoosh keeps its pre-Incyclist key."""
    app = current_app(preferences)
    key = f"apps/{app}/{field}"
    old = f"apps/{OPENBIKECONTROL if app == riding_app.MYWHOOSH else DIRECT_CONNECT}/{field}"
    if app != riding_app.INCYCLIST and preferences.value(key) is None and preferences.value(old) is not None:
        return old
    return key


def remember_apps(w):
    """Keep the last apps seen per riding app, so the picker and titles work while they are closed."""
    apps = connected_apps(w)
    if not apps:
        return
    app = current_app(w.preferences)
    buttons = "all" if any(not app["buttons"] for app in apps) else ",".join(
        str(b) for b in sorted({b for app in apps for b in app["buttons"]}))
    names = " · ".join(dict.fromkeys(app["name"] for app in apps))
    if (w.preferences.value(f"apps/{app}/buttons") != buttons
            or w.preferences.value(f"apps/{app}/name") != names):
        w.preferences.setValue(f"apps/{app}/buttons", buttons)
        w.preferences.setValue(f"apps/{app}/name", names)


def accepted_buttons(w):
    """Buttons the riding app takes, from the connected apps or the last ones seen; None means every button."""
    apps = connected_apps(w)
    if apps:
        if any(not app["buttons"] for app in apps):
            return None
        return {b for app in apps for b in app["buttons"]}
    saved = w.preferences.value(seen_key(w.preferences, "buttons"))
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
    if current_app(w.preferences) == riding_app.MYWHOOSH and action in ON_SCREEN:
        return True  # MyWhoosh does not announce it: Swift Click presses it in the ride's bar.
    accepted = accepted_buttons(w)
    return accepted is None or ACTIONS[action][0] in accepted


def app_title(w):
    """The connected apps' names, else the app chosen."""
    apps = connected_apps(w)
    if apps:
        # An app that never names itself (TPV over Direct Connect) is the app chosen.
        return " · ".join(dict.fromkeys(app["name"] if app["id"] else riding_app.name() for app in apps))
    return riding_app.name()


def set_app(w, app):
    """Ride with another app: save the choice and restart a running link if its service changes."""
    if app not in riding_app.APPS or app == current_app(w.preferences):
        return False
    service = current_service(w.preferences)
    save_app(w.preferences, app)
    w.preferences.sync()
    riding_app.set_current(app)
    if APP_SERVICES[app] != service and w.service_task and not w.service_task.done():
        w.launch(w.recover_link())
    return True


def choose_app(w, app):
    """The app chosen on the Riding app page: its configuration's buttons come with it."""
    if set_app(w, app):
        from swift_click.ui.profiles_view import ride_with
        ride_with(w, app)
        w.refresh()


def refresh_app_card(w, running):
    """Update the riding app card and its rail row; returns whether an app is connected."""
    from swift_click.ui.rail import set_live
    app = current_app(w.preferences)
    riding_app.set_current(app)
    apps = connected_apps(w)
    connected = bool(apps)
    title = app_title(w)
    w.app_title.setText(title)
    if w.app_badge.property("riddenApp") != app:
        from swift_click.ui.icons import app_logo
        for widget in (w.app_badge, w.riding_settings_badge):
            widget.set_icon(app_logo(app))
        w.app_badge.setProperty("riddenApp", app)
        w.riding_settings_title.setText(riding_app.FULL_NAMES[app])
        w.open_game_button.setIcon(app_logo(app))
        w.rail.rows["app"].set_logo(app_logo(app))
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
    w.game_hint.setText(HINTS[app])
    w.game_hint.setVisible(w.is_ready and not connected)
    if w.service_choice.currentData() != app:
        w.service_choice.blockSignals(True)
        w.service_choice.setCurrentIndex(max(0, w.service_choice.findData(app)))
        w.service_choice.blockSignals(False)
    # The same card for every app; only MyWhoosh has a picture guide and options of its own.
    whoosh = app == riding_app.MYWHOOSH
    w.service_note.setVisible(whoosh)
    w.mywhoosh_options.setVisible(whoosh)
    # An open guide follows the app chosen.
    w.app_guides.follow(app)
    guide_name = "{app} guide".format(app=riding_app.name())
    w.app_guide_button.setToolTip(guide_name)
    w.app_guide_button.setAccessibleName(guide_name)
    links = getattr(w, "guide_links", {})
    if links:
        for key, link in links.items():
            if key in riding_app.APPS:
                link.setVisible(key == app)
    remember_apps(w)
    return connected


def ask_first_app(parent=None):
    """First-launch choice of the riding app; None when the dialog is closed."""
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
    from PySide6.QtCore import QSize
    from swift_click.ui.icons import app_logo
    for text, value in APP_CHOICES:
        picker.addItem(tr(text), value)
        picker.buttons[-1].setIcon(app_logo(value))
        picker.buttons[-1].setIconSize(QSize(22, 22))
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
