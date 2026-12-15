"""Settings: where screenshots and recordings go, and what they show."""
import copy

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QMessageBox, QVBoxLayout

from swift_click.core import riding_app
from swift_click.core.i18n import tr
from swift_click.system.screen_capture import capture_folder, ready_folder


def save_capture(owner, **changes):
    config = copy.deepcopy(owner.controller.config)
    config["capture"] = dict(config.get("capture", {}), **changes)
    owner.controller.save(config)
    card = getattr(owner, "capture_settings", None)
    if card is not None:
        card.load()


def pick_folder(parent, config):
    return QFileDialog.getExistingDirectory(parent, tr("Choose where to save screenshots and recordings"),
                                            str(capture_folder(config)))


def confirm_capture_folder(owner):
    """The first time a Capture action is assigned: ask where files go, then say where
    to change it, with a button to choose another folder at once."""
    config = owner.controller.config
    if config.get("capture", {}).get("folder_confirmed"):
        return
    chosen = pick_folder(owner, config)
    while True:
        changes = {"folder_confirmed": True}
        if chosen:
            changes["folder"] = chosen
        try:
            save_capture(owner, **changes)
        except (OSError, ValueError) as exc:
            owner.show_error(str(exc))
            return
        from swift_click.ui.controls import message_box
        folder = str(capture_folder(owner.controller.config))
        box = message_box(owner, "Screenshots and recordings",
                          tr("They will be saved in:") + "\n" + folder + "\n\n"
                          + tr("You can change this folder at any time in Settings → "
                               "Screenshots and recordings."))
        again = box.addButton(tr("Choose another folder"), QMessageBox.ButtonRole.ActionRole)
        box.exec()
        if box.clickedButton() is not again:
            return
        chosen = pick_folder(owner, owner.controller.config)
        if not chosen:
            return


class CaptureSettings(QFrame):
    def __init__(self, owner):
        from swift_click.ui.controls import ChoiceGroup, LineLabel, WrapRow
        from swift_click.ui.desktop import label, push
        super().__init__()
        self.owner = owner
        self.setObjectName("card")
        box = QVBoxLayout(self)
        box.setContentsMargins(26, 20, 26, 20)
        box.setSpacing(10)
        box.setSpacing(12)
        box.addWidget(label("Screenshots and recordings", size=18))
        # Where: the folder on the left, its buttons on the right.
        row = QHBoxLayout()
        row.setSpacing(10)
        save_to = label("Save to", size=15)
        save_to.setWordWrap(False)
        row.addWidget(save_to)
        self.folder = LineLabel()
        self.folder.setObjectName("muted")
        self.folder.setProperty("i18nUserText", True)
        self.folder.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        row.addWidget(self.folder, 1)
        self.reset = push("Default folder", self.default_folder)
        # The buttons move under the folder rather than past the window's edge.
        row.addWidget(WrapRow(push("Change folder", self.choose_folder), push("Open folder", self.open_folder),
                              self.reset))
        box.addLayout(row)
        # What: the riding app's window or the whole screen.
        choice = QHBoxLayout()
        choice.setSpacing(10)
        choice.addWidget(label("What to capture", size=15))
        choice.addStretch(1)
        self.source = ChoiceGroup(translate=True)
        self.source.setAccessibleName("What to capture")
        # The riding app's window: its name follows the app chosen on the Riding app page.
        self.source.addItem("{app} window".format(app=riding_app.name()), "mywhoosh")
        self.source.addItem("Entire screen", "screen")
        self.source.currentIndexChanged.connect(self.choose_source)
        choice.addWidget(self.source)
        box.addLayout(choice)
        self.load()

    def settings(self):
        return self.owner.controller.config.get("capture", {})

    def load(self):
        config = self.owner.controller.config
        self.folder.setText(str(capture_folder(config)))
        self.reset.setVisible(bool(self.settings().get("folder")))
        blocked = self.source.blockSignals(True)
        self.source.setCurrentIndex(max(0, self.source.findData(self.settings().get("source", "mywhoosh"))))
        self.source.blockSignals(blocked)
        self.refresh()

    def refresh(self):
        app = riding_app.name()
        if getattr(self, "source_app", None) != app:
            # English source: the window translates it right after this refresh.
            self.source_app = app
            self.source.setItemText(0, "{app} window".format(app=app))

    def save(self, **changes):
        try:
            save_capture(self.owner, **changes)
        except (OSError, ValueError) as exc:
            self.owner.show_error(str(exc))
        self.load()

    def choose_folder(self):
        chosen = pick_folder(self.window(), self.owner.controller.config)
        if chosen:
            self.save(folder=chosen, folder_confirmed=True)

    def default_folder(self):
        self.save(folder="")

    def open_folder(self):
        try:
            folder = ready_folder(self.owner.controller.config)
        except RuntimeError as exc:
            self.owner.show_error(str(exc))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def choose_source(self, index):
        value = self.source.itemData(index) if index >= 0 else None
        if value and value != self.settings().get("source"):
            self.save(source=value)
