"""Settings and Help pages: preferences, guides, credits and feedback links, independent of the engine."""
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from swift_click.core.i18n import apply_widgets, language
from swift_click.core.paths import install_root, resource
from swift_click.core.paths import version as app_version
from swift_click.ui.controls import FlowLayout, LineLabel, WrapRow
from swift_click.ui.language_picker import LanguagePicker


def metadata():
    return json.loads(resource("product.json").read_text(encoding="utf8"))


def contact_email():
    value = metadata().get("contact_email", "").strip()
    return value if re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", value) else ""


def donate_link():
    value = metadata().get("donate", "").strip()
    return value if value.startswith("https://") else ""


def notices_dir(platform=None, executable=None, frozen=None):
    """Third-party license folder: next to SwiftClick.exe, or in the .app Resources."""
    platform = platform or sys.platform
    executable = Path(executable or sys.executable)
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    if not frozen:
        return install_root() / "dist/notices"
    if platform == "darwin":
        return executable.parent.parent / "Resources" / "notices"
    return executable.parent / "notices"


def open_link(url):
    return QDesktopServices.openUrl(QUrl(url))


ACTIVITY_HEIGHTS = {False: 96, True: 320}


def expand_activity(w):
    expanded = w.activity_more.isChecked()
    w.activity.setFixedHeight(ACTIVITY_HEIGHTS[expanded])
    w.activity_more.setText("Show less" if expanded else "Show all")
    apply_widgets(w.activity_more)
    bar = w.activity.verticalScrollBar()
    bar.setValue(bar.maximum())


def copy_activity(w):
    from PySide6.QtWidgets import QApplication
    QApplication.clipboard().setText(w.activity.toPlainText())
    from PySide6.QtCore import QTimer

    def say(text):
        w.activity_copy.setText(text)
        apply_widgets(w.activity_copy)

    say("Copied")
    QTimer.singleShot(1600, w.activity_copy, lambda: say("Copy"))


def build_settings_page(w):
    from PySide6.QtWidgets import QButtonGroup, QHBoxLayout
    from swift_click.ui.desktop import card, label, make_page, push, scroll_page
    page, box = make_page("Settings")
    surface, content = card()
    box.addWidget(surface)
    appearance_row = QHBoxLayout()
    appearance_row.addWidget(label("Appearance", size=16), 1)
    w.appearance_group = QButtonGroup(w)
    w.appearance_buttons = {}
    for mode, title in (("system", "System"), ("light", "Light"), ("dark", "Dark")):
        button = push(title, lambda checked=False, value=mode: w.change_appearance(value))
        button.setMinimumWidth(96)
        button.setCheckable(True)
        button.setChecked(w.appearance == mode)
        button.setAccessibleName(title)
        w.appearance_group.addButton(button)
        w.appearance_buttons[mode] = button
        appearance_row.addWidget(button)
    content.addLayout(appearance_row)
    language_row = QHBoxLayout()
    language_row.addWidget(label("Language", size=16), 1)
    w.language_select = LanguagePicker()
    w.language_select.setAccessibleName("Language")
    w.language_select.setCurrentIndex(w.language_select.findData(language()))
    w.language_select.currentIndexChanged.connect(lambda _: w.change_language(w.language_select.currentData()))
    language_row.addWidget(w.language_select, 2)
    content.addLayout(language_row)
    from swift_click.ui.desktop import build_riding_settings
    build_riding_settings(w, box)
    from swift_click.ui.capture_settings import CaptureSettings
    w.capture_settings = CaptureSettings(w)
    box.addWidget(w.capture_settings)
    backup_surface, backup_content = card()
    backup_content.addWidget(label("Settings backup", size=18))
    backup_content.addWidget(label("Everything, in one local file.", "muted"))
    from swift_click.ui.configuration_backup import choose_export, choose_import
    backup_row = QHBoxLayout()
    backup_row.addWidget(push("Export settings", lambda: choose_export(w)))
    backup_row.addWidget(push("Restore settings", lambda: choose_import(w)))
    backup_row.addStretch()
    backup_content.addLayout(backup_row)
    box.addWidget(backup_surface)
    build_updates_card(w, box)
    box.addStretch(1)
    w.pages.addWidget(scroll_page(page))


def build_updates_card(w, box):
    from swift_click.ui.desktop import card, label, push
    from swift_click.ui.app_support import check_for_updates
    from swift_click.ui.controls import ToggleSwitch
    from swift_click.ui.updates import HINTS, automatic_choice, set_automatic, show_release_notes
    w.update_check_running = False
    w.update_url = ""
    w.update_release = None
    update_surface, update_content = card()
    update_content.setContentsMargins(26, 18, 26, 18)
    update_content.setSpacing(8)
    # One line: the title and its hint, then the switch and the buttons.
    update_line = QHBoxLayout()
    update_line.setSpacing(16)
    titles = QVBoxLayout()
    titles.setSpacing(2)
    updates_title = label("Updates", size=18)
    updates_title.setWordWrap(False)
    titles.addWidget(updates_title)
    automatic = automatic_choice(w) is True
    w.update_hint = LineLabel(HINTS[automatic])
    w.update_hint.setObjectName("muted")
    titles.addWidget(w.update_hint)
    update_line.addLayout(titles, 1)
    w.automatic_updates = ToggleSwitch("Check automatically")
    w.automatic_updates.setChecked(automatic)
    w.automatic_updates.toggled.connect(lambda checked: set_automatic(w, checked))
    w.update_button = push("Check for updates", lambda: w.launch(check_for_updates(w)))
    w.update_notes_button = push("What's new", lambda: show_release_notes(w, w.update_release))
    w.update_notes_button.hide()
    w.update_link = push("View release", lambda: open_link(w.update_url))
    w.update_link.hide()
    # The switch and the buttons wrap under one another rather than past the window's edge.
    update_line.addWidget(WrapRow(w.automatic_updates, w.update_button, w.update_notes_button, w.update_link,
                                  spacing=16))
    update_content.addLayout(update_line)
    # The result line only takes room once there is a result to show.
    w.update_status = StatusLabel()
    update_content.addWidget(w.update_status)
    box.addWidget(update_surface)
    # The Microsoft Store updates its copies itself: GitHub downloads would add a second installation.
    from swift_click.core.paths import store_package
    update_surface.setVisible(not store_package())


class StatusLabel(QLabel):
    """A muted line that hides itself while it has nothing to say."""

    def __init__(self):
        super().__init__()
        self.setObjectName("muted")
        self.setWordWrap(True)
        self.hide()

    def setText(self, text):
        super().setText(text)
        self.setVisible(bool(text))


class ButtonRow(QWidget):
    """Buttons side by side, wrapping onto a second line in a narrow window."""

    def __init__(self):
        super().__init__()
        self.flow = FlowLayout(self, spacing=10)
        self.flow.setContentsMargins(0, 0, 0, 0)

    def addWidget(self, widget):
        self.flow.addWidget(widget)

    def setSpacing(self, spacing):
        self.flow.setSpacing(spacing)

    def addStretch(self):
        """Nothing to push: a wrapping row starts at the left."""


def open_guide(w, page, drawer, key):
    """Go to the page that holds a guide and open it in the panel beside the page."""
    from swift_click.ui.desktop import show_page
    show_page(w, page)
    drawer.open_guide(key)


# What to check when the link does not come up, one line per symptom.
TROUBLE = (
    ("Grey LAN", "Check Direct Connect under Connectivity and allow Bonjour if MyWhoosh asks."),
    ("No prompt", "Start the Swift Click connection, then click the OpenBikeControl handlebar in MyWhoosh."),
    ("Two devices", "Use the same local network. If discovery fails, check the selected network and network permissions."),
    ("Connected but not shifting", "Check the controller, assignments on the Buttons page and Virtual Shifting in MyWhoosh."),
    ("TPV", "Choose TrainingPeaks Virtual on the Riding app page, then pair Swift Click in TPV's pairing screen."),
    ("Incyclist", "Choose Incyclist on the Riding app page, then turn on Swift Click under Controller in Incyclist's pairing screen."),
)


def build_help_page(w):
    from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QTextEdit
    from swift_click.ui.desktop import PAGE_CONTROLLER, PAGE_RIDING_APP, card, label, make_page, push, scroll_page
    info = metadata()
    page, box = make_page("Help")
    guides, guides_box = card()
    guides_box.addWidget(label("Guides", size=18))
    row = ButtonRow()
    row.setSpacing(18)
    w.guide_links = {}
    for key, title, target, drawer in (("controller", "Controller", PAGE_CONTROLLER, lambda: w.controller_guides),
                                       ("di2", "Shimano Di2", PAGE_CONTROLLER, lambda: w.controller_guides),
                                       ("mywhoosh", "MyWhoosh", PAGE_RIDING_APP, lambda: w.app_guides),
                                       ("incyclist", "Incyclist", PAGE_RIDING_APP, lambda: w.app_guides),
                                       ("tpv", "TPV", PAGE_RIDING_APP, lambda: w.app_guides)):
        link = push(title, lambda _=False, page=target, find=drawer, guide=key: open_guide(w, page, find(), guide))
        link.setObjectName("link")
        w.guide_links[key] = link
        row.addWidget(link)
    row.addStretch()
    guides_box.addWidget(row)
    box.addWidget(guides)

    # Always shown: a short line per symptom reads faster than a folded paragraph.
    trouble, trouble_box = card()
    trouble_box.addWidget(label("Connection trouble?", size=18))
    grid = QGridLayout()
    grid.setHorizontalSpacing(18)
    grid.setVerticalSpacing(10)
    for line, (symptom, remedy) in enumerate(TROUBLE):
        title = label(symptom)
        title.setStyleSheet("font-weight:600")
        grid.addWidget(title, line, 0, Qt.AlignmentFlag.AlignTop)
        grid.addWidget(label(remedy, "muted"), line, 1)
    grid.setColumnStretch(1, 1)
    trouble_box.addLayout(grid)
    box.addWidget(trouble)

    # The log shows its last lines; Show all makes room for the rest, Copy takes it for a report.
    log_surface, log_box = card()
    w.activity_panel = log_surface
    log_head = QHBoxLayout()
    log_head.setSpacing(8)
    log_head.addWidget(label("Activity log", size=18), 1)
    w.activity_copy = push("Copy", lambda: copy_activity(w))
    w.activity_more = push("Show all", lambda: expand_activity(w))
    w.activity_more.setCheckable(True)
    log_head.addWidget(w.activity_copy)
    log_head.addWidget(w.activity_more)
    log_box.addLayout(log_head)
    w.activity = QTextEdit()
    w.activity.setReadOnly(True)
    w.activity.setFixedHeight(ACTIVITY_HEIGHTS[False])
    w.activity.setAccessibleName("Connection diagnostics")
    w.activity.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    log_box.addWidget(w.activity)
    box.addWidget(log_surface)

    from swift_click.ui.desktop import card, label, push
    surface, content = card()
    box.addWidget(surface)
    version = app_version()
    content.addWidget(label("About Swift Click", size=18))
    content.addWidget(label(f"Version {version}", "muted"))
    content.addWidget(label(f"Created by {info['author']}"))
    content.addWidget(label("Free and open-source software under the GNU General Public License v3.0."))
    content.addWidget(label("Talks to riding apps through the OpenBikeControl protocol (MIT licence)."))
    content.addWidget(label("Independent of Zwift, MyWhoosh, TrainingPeaks, Incyclist and Shimano. Names and logos belong to their owners.", "muted"))
    links = ButtonRow()
    links.setSpacing(10)
    links.addWidget(push("Visit website", lambda: open_link(info["website"])))
    links.addWidget(push("Source code", lambda: open_link(info["repository"])))
    links.addStretch()
    content.addWidget(links)
    from swift_click.ui.app_support import copy_support_report
    notices = notices_dir()
    licenses = push("Third-party licenses", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(notices))))
    # Only the installed app carries the licence folder: from source the button is left out.
    licenses.setVisible(notices.is_dir())
    links.addWidget(licenses)

    surface, content = card()
    box.addWidget(surface)
    content.addWidget(label("Feedback and support", size=18))
    content.addWidget(label("Describe the problem and your app version.", "muted"))
    w.report_button = push("Report a problem", lambda: open_link(info["repository"] + "/issues/new/choose"))
    suggestion = push("Suggest an improvement", lambda: open_link(info["repository"] + "/issues/new?title=Feature%20request"))
    support_row = ButtonRow()
    support_row.setSpacing(10)
    for widget in (w.report_button, suggestion, push("Copy technical details", lambda: copy_support_report(w))):
        support_row.addWidget(widget)
    support_row.addStretch()
    content.addWidget(support_row)
    content.addWidget(label("Versions, connection states, item counts.", "muted"))
    community_surface, community_content = card()
    community_content.addWidget(label("Community", size=18))
    community_content.addWidget(label("Help, ideas and early versions, shared with other riders.", "muted"))
    community_row = ButtonRow()
    community_row.setSpacing(10)
    community_row.addWidget(push("Join the community", lambda: open_link(info["community"])))
    community_row.addWidget(push("Visit website", lambda: open_link(info["website"])))
    community_row.addStretch()
    community_content.addWidget(community_row)
    box.addWidget(community_surface)
    donate = donate_link()
    if donate:
        from PySide6.QtWidgets import QLabel, QVBoxLayout
        from swift_click.ui.icons import coffee_icon, coffee_pixmap
        donate_surface, donate_content = card()
        donate_head = QHBoxLayout()
        donate_head.setSpacing(16)
        w.donate_cup = QLabel()
        w.donate_cup.setPixmap(coffee_pixmap(48))
        w.donate_cup.setFixedSize(48, 48)
        donate_head.addWidget(w.donate_cup, 0, Qt.AlignmentFlag.AlignTop)
        donate_text = QVBoxLayout()
        donate_text.setSpacing(6)
        donate_text.addWidget(label("Support Swift Click", size=18))
        donate_text.addWidget(label("Swift Click is free. If it makes your rides better, you can buy me a coffee.", "muted"))
        donate_head.addLayout(donate_text, 1)
        donate_content.addLayout(donate_head)
        donate_row = QHBoxLayout()
        donate_row.setContentsMargins(64, 0, 0, 0)
        donate_row.setSpacing(10)
        w.donate_button = push("Buy me a coffee", lambda: open_link(donate))
        w.donate_button.setIcon(coffee_icon())
        w.donate_button.setIconSize(QSize(20, 20))
        donate_row.addWidget(w.donate_button)
        donate_row.addStretch()
        donate_content.addLayout(donate_row)
        box.addWidget(donate_surface)
    w.support_status = label("", "muted")
    content.addWidget(w.support_status)
    email = contact_email()
    w.contact_email_label = label(email or "Email contact is not available yet.", "muted")
    if email:
        w.contact_email_label.setProperty("i18nUserText", True)
    content.addWidget(w.contact_email_label)
    w.contact_email_label.setVisible(bool(email))
    w.email_button = push("Send an email", lambda: open_link("mailto:" + quote(email, safe="@.+") + "?subject=Swift%20Click"))
    w.email_button.setEnabled(bool(email))
    w.email_button.setVisible(bool(email))
    w.email_button.setMaximumWidth(300)
    content.addWidget(w.email_button)

    box.addStretch(1)
    w.pages.addWidget(scroll_page(page))
