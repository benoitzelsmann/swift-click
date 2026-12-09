"""General preferences, credits and feedback links, independent of the engine."""
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices

from swift_click.core.i18n import language
from swift_click.core.paths import install_root, resource
from swift_click.core.paths import version as app_version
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


def build_about_pages(w):
    from swift_click.ui.desktop import card, label, make_page, push, scroll_page
    info = metadata()
    page, box = make_page("General")
    surface, content = card()
    box.addWidget(surface)
    from PySide6.QtWidgets import QButtonGroup, QHBoxLayout
    appearance_row = QHBoxLayout()
    appearance_row.addWidget(label("Appearance", size=16), 1)
    w.appearance_group = QButtonGroup(w)
    w.appearance_buttons = {}
    for mode, title in (("light", "Light"), ("dark", "Dark"), ("system", "System")):
        button = push(title, lambda checked=False, value=mode: w.change_appearance(value))
        button.setMinimumWidth(110)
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
    from swift_click.ui.timing_view import TimingSettings
    w.timing_settings=TimingSettings(w)
    box.addWidget(w.timing_settings)
    from swift_click.ui.capture_settings import CaptureSettings
    w.capture_settings = CaptureSettings(w)
    box.addWidget(w.capture_settings)
    from swift_click.ui.connection_help import Disclosure
    from swift_click.ui.navigation_settings import save_navigation
    from swift_click.ui.controls import NumericSpin, number_stepper
    advanced = Disclosure("Advanced controls")
    advanced.body.addWidget(label("MyWhoosh directions", size=16))
    advanced.body.addWidget(label("Network works in the background. Keyboard needs MyWhoosh in front.", "muted"))
    from swift_click.ui.controls import ChoiceGroup
    w.route_via = ChoiceGroup()
    w.route_via.setAccessibleName("MyWhoosh directions")
    from swift_click.core.i18n import tr
    w.route_via.addItem(tr("Network (OpenBikeControl)"), "network")
    w.route_via.addItem(tr("Keyboard (A / D)"), "keyboard")
    w.route_via.setCurrentIndex(max(0, w.route_via.findData(w.controller.config.get("navigation", {}).get("route_via", "network"))))
    advanced.body.addWidget(w.route_via)
    advanced.body.addWidget(label("Route key duration", size=16))
    advanced.body.addWidget(label("How long a direction stays pressed.", "muted"))
    w.route_duration = NumericSpin()
    w.route_duration.setRange(100, 2000)
    w.route_duration.setSingleStep(50)
    w.route_duration.setSuffix(" ms")
    w.route_duration.setValue(w.controller.config.get("navigation", {}).get("press_ms", 500))
    controls, _, _ = number_stepper(w.route_duration, "Route key duration")
    advanced.body.addWidget(controls)
    advanced.body.addWidget(label("ERG intensity step", size=16))
    advanced.body.addWidget(label("Change per press of ERG intensity − or +. Each click in MyWhoosh is 1 %.", "muted"))
    from swift_click.core.settings import INTENSITY_CLICKS_MAX
    w.intensity_clicks = NumericSpin()
    w.intensity_clicks.setRange(1, INTENSITY_CLICKS_MAX)
    w.intensity_clicks.setSuffix(" %")
    w.intensity_clicks.setValue(w.controller.config.get("navigation", {}).get("intensity_clicks", 1))
    intensity_controls, _, _ = number_stepper(w.intensity_clicks, "ERG intensity step")
    advanced.body.addWidget(intensity_controls)
    advanced.body.addWidget(push("Save", lambda: save_navigation(w)))
    box.addWidget(advanced)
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
    box.addStretch()
    w.pages.addWidget(scroll_page(page))

    page, box = make_page("Credits")
    surface, content = card()
    box.addWidget(surface)
    version = app_version()
    content.addWidget(label("Swift Click", size=20))
    content.addWidget(label(f"Version {version}", "muted"))
    content.addWidget(label(f"Created by {info['author']}"))
    content.addWidget(label("Free and open-source software under the GNU General Public License v3.0."))
    content.addWidget(label("Talks to riding apps through the OpenBikeControl protocol (MIT licence)."))
    content.addWidget(label("Independent of Zwift and MyWhoosh. Names and logos belong to their owners.", "muted"))
    links = QHBoxLayout()
    links.setSpacing(10)
    links.addWidget(push("Visit website", lambda: open_link(info["website"])))
    links.addWidget(push("Source code", lambda: open_link(info["repository"])))
    links.addStretch()
    content.addLayout(links)
    from swift_click.ui.app_support import check_for_updates, copy_support_report
    from swift_click.ui.controls import ToggleSwitch
    from swift_click.ui.updates import HINTS, automatic_choice, set_automatic, show_release_notes
    w.update_check_running = False
    w.update_url = ""
    w.update_release = None
    update_surface, update_content = card()
    update_content.addWidget(label("Updates", size=18))
    automatic = automatic_choice(w) is True
    w.update_hint = label(HINTS[automatic], "muted")
    update_content.addWidget(w.update_hint)
    w.automatic_updates = ToggleSwitch("Check automatically")
    w.automatic_updates.setChecked(automatic)
    w.automatic_updates.toggled.connect(lambda checked: set_automatic(w, checked))
    update_content.addWidget(w.automatic_updates)
    update_actions = QHBoxLayout()
    w.update_button = push("Check for updates", lambda: w.launch(check_for_updates(w)))
    w.update_notes_button = push("What's new", lambda: show_release_notes(w, w.update_release))
    w.update_notes_button.hide()
    w.update_link = push("View release", lambda: open_link(w.update_url))
    w.update_link.hide()
    update_actions.addWidget(w.update_button)
    update_actions.addWidget(w.update_notes_button)
    update_actions.addWidget(w.update_link)
    update_actions.addStretch()
    update_content.addLayout(update_actions)
    w.update_status = label("", "muted")
    update_content.addWidget(w.update_status)
    box.addWidget(update_surface)
    # The Microsoft Store updates its copies itself: GitHub downloads would add a second installation.
    from swift_click.core.paths import store_package
    update_surface.setVisible(not store_package())
    notices = notices_dir()
    licenses = push("Third-party licenses", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(notices))))
    licenses.setEnabled(notices.is_dir())
    links.insertWidget(2, licenses)
    box.addStretch()
    w.pages.addWidget(scroll_page(page))

    page, box = make_page("Contact")
    surface, content = card()
    box.addWidget(surface)
    content.addWidget(label("Feedback and support", size=18))
    content.addWidget(label("Describe the problem and your app version.", "muted"))
    w.report_button = push("Report a problem", lambda: open_link(info["repository"] + "/issues/new/choose"))
    suggestion = push("Suggest an improvement", lambda: open_link(info["repository"] + "/issues/new?title=Feature%20request"))
    support_row = QHBoxLayout()
    support_row.setSpacing(10)
    for widget in (w.report_button, suggestion, push("Copy technical details", lambda: copy_support_report(w))):
        support_row.addWidget(widget)
    support_row.addStretch()
    content.addLayout(support_row)
    content.addWidget(label("Versions, connection states, item counts.", "muted"))
    community_surface, community_content = card()
    community_content.addWidget(label("Community", size=18))
    community_content.addWidget(label("Help, ideas and early versions, shared with other riders.", "muted"))
    community_row = QHBoxLayout()
    community_row.setSpacing(10)
    community_row.addWidget(push("Join the community", lambda: open_link(info["community"])))
    community_row.addWidget(push("Visit website", lambda: open_link(info["website"])))
    community_row.addStretch()
    community_content.addLayout(community_row)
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
    box.addStretch()
    w.pages.addWidget(scroll_page(page))
