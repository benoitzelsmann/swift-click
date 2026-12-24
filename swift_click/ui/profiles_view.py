"""The configuration bar of the Buttons page: saved sets of assignments, each for one riding app."""
from PySide6.QtCore import QEvent, QSize, Qt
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
        row.setSpacing(8)
        title = label("Configuration", size=15)
        title.setStyleSheet("font-weight:600")
        row.addWidget(title, 0, Qt.AlignmentFlag.AlignVCenter)
        self.choice = ChoiceGroup()
        self.choice.installEventFilter(self)
        self.choice.setAccessibleName("Configuration")
        self.choice.currentIndexChanged.connect(self.chosen)
        row.addWidget(self.choice, 1)
        # A single configuration reads as its name: there is nothing to choose between.
        self.single = label("")
        self.single.setWordWrap(False)
        row.addWidget(self.single, 1, Qt.AlignmentFlag.AlignVCenter)
        self.actions = {}
        for name, text, callback in (("plus", "New", self.new), ("edit", "Rename", self.rename),
                                     ("trash", "Delete", self.delete)):
            button = KeyboardButton("")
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
        """Rebuild the chips when the chosen app's configurations or their names change.

        Only the riding app in use has its configurations shown; the others stay saved."""
        from swift_click.ui.icons import app_logo
        config = self.w.controller.config
        app = riding_app.current()
        shown = tuple((ident, profiles.label(profile), profiles.is_default(profile))
                      for ident, profile in profiles.ordered(config, app))
        if shown != self.shown:
            self.shown = shown
            blocked = self.choice.blockSignals(True)
            self.choice.clear()
            for ident, name, default in shown:
                self.choice.addItem(name, ident)
                chip = self.choice.buttons[-1]
                chip.setIcon(app_logo(app))
                chip.setIconSize(QSize(18, 18))
                show_name(chip, name, default, app)
            self.choice.blockSignals(blocked)
            self.fit_names()
            if len(shown) == 1:
                show_name(self.single, *shown[0][1:], app)
        blocked = self.choice.blockSignals(True)
        self.choice.setCurrentIndex(self.choice.findData(config["profile"]))
        self.choice.blockSignals(blocked)
        self.choice.setVisible(len(shown) > 1)
        self.single.setVisible(len(shown) == 1)
        self.actions["trash"].setEnabled(len(shown) > 1)
        self.actions["trash"].setVisible(len(shown) > 1)
        self.setVisible(bool(shown))

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Resize:
            self.fit_names()
        return super().eventFilter(watched, event)

    def fit_names(self):
        """A long name ends with "…" when a line is too short for it; its tooltip has it whole."""
        for chip, (_, name, default) in zip(self.choice.buttons, self.shown or ()):
            if default:
                continue
            # The chip's padding, border, logo and gap, and a pixel to spare.
            room = max(60, self.choice.width() - 34 - chip.iconSize().width() - 5)
            chip.setText(chip.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, room))
            chip.setAccessibleName(name)
            chip.setProperty("i18nUserAccessible", True)

    def shown_name(self):
        """The active configuration's name as shown, in the interface language."""
        current = profiles.active(self.w.controller.config)
        return tr(profiles.DEFAULT_LABEL) if profiles.is_default(current) else current["name"]

    def chosen(self, index):
        if index >= 0:
            choose_profile(self.w, self.choice.itemData(index))

    def new(self):
        """A new configuration for the riding app in use."""
        app = riding_app.current()
        config = self.w.controller.config
        mine = profiles.ordered(config, app)
        names = {profile["name"] for _, profile in mine} | {tr(profiles.DEFAULT_LABEL)}
        suggestion = next(name for number in range(len(mine) + 1, len(mine) + 200)
                          for name in [tr("Configuration {number}").format(number=number)] if name not in names)
        name = ask_name(self.w, "New configuration", suggestion)
        if name:
            config, _ = profiles.create(config, name, app)
            apply(self.w, config)

    def rename(self):
        config = self.w.controller.config
        if profiles.active(config) is None:
            return
        shown = self.shown_name()
        name = ask_name(self.w, "Rename configuration", shown)
        if name and name != shown:
            apply(self.w, profiles.rename(config, config["profile"], name), reload_bindings=False)

    def delete(self):
        from swift_click.ui.controls import confirm_dialog
        config = self.w.controller.config
        current = profiles.active(config)
        if current is None or len(profiles.ordered(config, current["app"])) < 2:
            return
        if confirm_dialog(self.w, "Delete configuration",
                          tr("Delete “{name}” and its button assignments?").format(name=self.shown_name()),
                          accept="Delete"):
            apply(self.w, profiles.delete(config, config["profile"]))


def show_name(widget, name, default, app):
    """A configuration's name on a chip or label: "Default" follows the interface language, a name
    the rider chose stays as typed."""
    from swift_click.core.i18n import apply_widgets
    widget.setText(name)
    widget.setProperty("i18nUserText", not default)
    # English sources, translated by apply_widgets now and again when the language changes.
    app_name = riding_app.name(app)
    widget.setToolTip(f"Default configuration for {app_name}" if default else f"{name} · for {app_name}")
    apply_widgets(widget)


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
    from swift_click.ui.app_link import set_app
    w.editor.end_edit()
    try:
        w.controller.save(config)
    except (OSError, ValueError) as error:
        w.show_error(str(error))
        w.profile_bar.reload()
        return False
    active = profiles.active(w.controller.config)
    if active is not None and active["app"] != riding_app.current():
        set_app(w, active["app"])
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
    offer_navigation(w)


# Set once Swift Click has made the Navigation configuration: one the rider deletes stays deleted.
NAVIGATION_OFFERED = "profiles/navigation_offered"


def offer_navigation(w):
    """Give MyWhoosh riders a Navigation configuration for its menus, once."""
    if w.preferences.value(NAVIGATION_OFFERED, False, type=bool) or riding_app.current() != riding_app.MYWHOOSH:
        return
    config = w.controller.config
    changed = profiles.add_navigation(config)
    if changed is config and profiles.navigation(config, riding_app.MYWHOOSH) is None:
        return
    try:
        if changed is not config:
            w.controller.save(changed)
    except (OSError, ValueError):
        return
    w.preferences.setValue(NAVIGATION_OFFERED, True)
    w.profile_bar.reload()


def follow_profile(w):
    """After a restore, ride with the app of the configuration that came back."""
    from swift_click.ui.app_link import set_app
    active = profiles.active(w.controller.config)
    if active is None:
        ensure_profiles(w)
        return
    if active["app"] != riding_app.current():
        set_app(w, active["app"])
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
    elif profiles.latest(config, riding_app.current()) != config["profile"] and profiles.active(config).get("navigation"):
        # Closed while in the menus: a new start rides, with its gears.
        try:
            w.controller.save(profiles.activate(config, profiles.latest(config, riding_app.current())))
        except (OSError, ValueError):
            return
    config = w.controller.config
    # A Click V1 connected with 4.3 kept a + that does not shift up.
    if config["address"] and (repaired := profiles.for_model(config, config["model"])) != config:
        try:
            w.controller.save(repaired)
        except (OSError, ValueError):
            return
    offer_navigation(w)
    w.profile_bar.reload()
