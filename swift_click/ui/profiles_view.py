"""The configuration bar of the Buttons page: saved sets of assignments, each for one riding app."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit

from swift_click.core import profiles, riding_app
from swift_click.core.i18n import tr
from swift_click.core.settings import PROFILE_NAME_MAX


class ProfileBar(QFrame):
    """Configuration chips with each app's logo, and New, Rename and Delete."""

    def __init__(self, w):
        super().__init__()
        from swift_click.ui.controls import ChoiceGroup, KeyboardButton
        from swift_click.ui.desktop import label
        from swift_click.ui.icons import icon
        self.w = w
        self.setObjectName("profileBar")
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 10, 12, 10)
        row.setSpacing(10)
        title = label("Configuration", size=15)
        title.setStyleSheet("font-weight:600")
        row.addWidget(title, 0, Qt.AlignmentFlag.AlignVCenter)
        self.choice = ChoiceGroup()
        self.choice.setAccessibleName("Configuration")
        self.choice.currentIndexChanged.connect(self.chosen)
        row.addWidget(self.choice, 1)
        self.actions = {}
        for name, text, callback in (("plus", "New", self.new), ("edit", "Rename", self.rename),
                                     ("trash", "Delete", self.delete)):
            button = KeyboardButton("" if name != "plus" else text)
            button.setObjectName("quiet")
            button.setIcon(icon(name, role="muted"))
            button.setIconSize(QSize(16, 16))
            button.setToolTip(text)
            button.setAccessibleName(text)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(callback)
            row.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)
            self.actions[name] = button
        self.shown = None
        self.row = row

    def add_trailing(self, widget):
        """A widget at the end of the bar, after a thin separator (the controller tabs)."""
        from PySide6.QtWidgets import QFrame as Frame
        line = Frame()
        line.setObjectName("separator")
        line.setFixedSize(1, 26)
        self.row.addWidget(line, 0, Qt.AlignmentFlag.AlignVCenter)
        self.row.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
        # The separator goes with the widget it introduces.
        self.trailing = (line, widget)

    def reload(self):
        """Rebuild the chips when the configurations or their names change."""
        from swift_click.ui.icons import app_logo
        config = self.w.controller.config
        shown = tuple((ident, profile["name"], profile["app"]) for ident, profile in profiles.ordered(config))
        if shown != self.shown:
            self.shown = shown
            blocked = self.choice.blockSignals(True)
            self.choice.clear()
            for ident, name, app in shown:
                self.choice.addItem(name, ident)
                chip = self.choice.buttons[-1]
                chip.setIcon(app_logo(app))
                chip.setIconSize(QSize(18, 18))
                chip.setToolTip(tr("{name} · for {app}").format(name=name, app=riding_app.name(app)))
            self.choice.blockSignals(blocked)
        blocked = self.choice.blockSignals(True)
        self.choice.setCurrentIndex(self.choice.findData(config["profile"]))
        self.choice.blockSignals(blocked)
        self.actions["trash"].setEnabled(len(shown) > 1)
        self.setVisible(bool(shown))

    def chosen(self, index):
        if index >= 0:
            choose_profile(self.w, self.choice.itemData(index))

    def new(self):
        app = riding_app.current()
        names = {profile["name"] for profile in self.w.controller.config["profiles"].values()}
        suggestion = next(name for number in range(1, 100)
                          for name in [riding_app.name(app) if number == 1 else f"{riding_app.name(app)} {number}"]
                          if name not in names)
        name = ask_name(self.w, "New configuration", suggestion)
        if name:
            config, _ = profiles.create(self.w.controller.config, name, app)
            apply(self.w, config)

    def rename(self):
        config = self.w.controller.config
        current = profiles.active(config)
        if current is None:
            return
        name = ask_name(self.w, "Rename configuration", current["name"])
        if name and name != current["name"]:
            apply(self.w, profiles.rename(config, config["profile"], name), reload_bindings=False)

    def delete(self):
        from swift_click.ui.controls import confirm_dialog
        config = self.w.controller.config
        current = profiles.active(config)
        if current is None or len(config["profiles"]) < 2:
            return
        if confirm_dialog(self.w, "Delete configuration",
                          tr("Delete “{name}” and its button assignments?").format(name=current["name"]),
                          accept="Delete"):
            apply(self.w, profiles.delete(config, config["profile"]))


def ask_name(w, title, current):
    dialog = QInputDialog(w)
    dialog.setWindowTitle("Swift Click")
    dialog.setLabelText(tr(title))
    dialog.setTextValue(current)
    dialog.setOkButtonText(tr("Save"))
    dialog.setCancelButtonText(tr("Cancel"))
    field = dialog.findChild(QLineEdit)
    if field is not None:
        field.setMaxLength(PROFILE_NAME_MAX)
        field.setProperty("i18nUserText", True)
    for text in dialog.findChildren(QLabel):
        text.setProperty("i18nUserText", True)
    if not dialog.exec():
        return None
    return dialog.textValue().strip()[:PROFILE_NAME_MAX] or None


def apply(w, config, reload_bindings=True):
    """Save a configuration change, ride with its app and show its assignments."""
    from swift_click.ui.app_link import SERVICE_APPS, set_service
    w.editor.end_edit()
    try:
        w.controller.save(config)
    except (OSError, ValueError) as error:
        w.show_error(str(error))
        w.profile_bar.reload()
        return False
    active = profiles.active(w.controller.config)
    if active is not None and active["app"] != riding_app.current():
        set_service(w, next(service for service, app in SERVICE_APPS.items() if app == active["app"]))
    if reload_bindings:
        w.load_bindings()
    w.profile_bar.reload()
    w.refresh()
    return True


def choose_profile(w, ident):
    if ident != w.controller.config["profile"]:
        apply(w, profiles.activate(w.controller.config, ident))


def ride_with(w, app):
    """The riding app changed: use the configuration last used with it, or start one for it."""
    config = w.controller.config
    if config["profile"] in config["profiles"] and config["profiles"][config["profile"]]["app"] == app:
        return
    apply(w, profiles.for_app(config, app, riding_app.name(app)))


def follow_profile(w):
    """After a restore, ride with the app of the configuration that came back."""
    from swift_click.ui.app_link import SERVICE_APPS, set_service
    active = profiles.active(w.controller.config)
    if active is None:
        ensure_profiles(w)
        return
    if active["app"] != riding_app.current():
        set_service(w, next(service for service, app in SERVICE_APPS.items() if app == active["app"]))
    w.profile_bar.reload()


def ensure_profiles(w):
    """Give an existing setup its first configuration, then ride with the app chosen."""
    if w.controller.config_error:
        return
    config = w.controller.config
    if config["profile"] not in config["profiles"]:
        try:
            w.controller.save(profiles.ensure(config, riding_app.current(), riding_app.name()))
        except (OSError, ValueError):
            return
    elif profiles.active(config)["app"] != riding_app.current():
        try:
            w.controller.save(profiles.for_app(config, riding_app.current(), riding_app.name()))
        except (OSError, ValueError):
            return
    w.profile_bar.reload()
