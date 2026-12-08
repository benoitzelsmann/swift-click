"""New-version notices. Swift Click only tells: the person reads, downloads and installs.

Automatic checks are asked once on the Dashboard, can be changed under Settings → Credits,
and send at most once a day the same request to GitHub as the Check for updates button.
Nothing is downloaded. The same on Windows and macOS; Microsoft Store copies never check,
the Store updates them.
"""
import asyncio
import logging
import re
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QTextBrowser, QVBoxLayout

from swift_click.core.i18n import apply_widgets, language
from swift_click.core.paths import store_package
from swift_click.ui.app_support import CHECK_ERRORS, is_newer, latest_release

AUTOMATIC = "updates/automatic"
SKIPPED = "updates/skipped"
LAST_CHECK = "updates/last_check"
CHECK_EVERY = 24 * 3600
FIRST_CHECK_MS = 10_000
HOURLY_MS = 3600_000
HINTS = {True: "Checked once a day.", False: "Checked only when you ask."}
log = logging.getLogger("swift_click.updates")


def automatic_choice(w):
    """True or False once the person has chosen, None while they have not been asked."""
    value = w.preferences.value(AUTOMATIC)
    return None if value is None else str(value).lower() == "true"


def skipped_version(w):
    return str(w.preferences.value(SKIPPED, ""))


def build_update_notices(w, box):
    """On the Dashboard: the question asked once, then the new-version notice."""
    from swift_click.ui.desktop import label, push
    w.update_offer = None
    w.update_later = ""
    w.automatic_check_running = False
    w.update_consent, content = notice_frame()
    content.addWidget(label("Be told when a new version is out?", size=16))
    content.addWidget(label("Once a day, Swift Click asks GitHub for the latest version number. "
                            "Nothing else is sent, and nothing is downloaded.", "muted"))
    content.addLayout(button_row(push("Yes", lambda: set_automatic(w, True), True),
                                 push("No thanks", lambda: set_automatic(w, False))))
    # Microsoft Store copies are updated by the Store: no GitHub notice there.
    w.update_consent.setVisible(automatic_choice(w) is None and not store_package())
    box.addWidget(w.update_consent)

    w.update_notice, content = notice_frame()
    w.update_notice_text = label("", size=16)
    content.addWidget(w.update_notice_text)
    w.update_notice_download = push("Download", lambda: download(w, w.update_offer), True)
    w.update_notice_notes = push("What's new", lambda: show_release_notes(w, w.update_offer))
    w.update_notice_skip = push("Skip this version", lambda: skip_offer(w))
    w.update_notice_later = push("Later", lambda: postpone_offer(w))
    content.addLayout(button_row(w.update_notice_download, w.update_notice_notes, w.update_notice_skip,
                                 w.update_notice_later))
    w.update_notice.hide()
    box.addWidget(w.update_notice)


def notice_frame():
    frame = QFrame()
    frame.setObjectName("updateNotice")
    content = QVBoxLayout(frame)
    content.setContentsMargins(24, 16, 24, 16)
    content.setSpacing(8)
    return frame, content


def button_row(*buttons):
    row = QHBoxLayout()
    row.setSpacing(10)
    for button in buttons:
        row.addWidget(button)
    row.addStretch()
    return row


def set_automatic(w, enabled):
    enabled = bool(enabled)
    w.preferences.setValue(AUTOMATIC, enabled)
    w.preferences.sync()
    w.update_consent.hide()
    if hasattr(w, "automatic_updates"):
        blocked = w.automatic_updates.blockSignals(True)
        w.automatic_updates.setChecked(enabled)
        w.automatic_updates.blockSignals(blocked)
        w.update_hint.setText(HINTS[enabled])
    if enabled:
        check_if_due(w, now=True)
    w.refresh()


def offer(w, release):
    """Show the banner for a newer stable version the person has neither skipped nor postponed."""
    if (w.closing or not is_newer(release, w.app_version)
            or release.version in (skipped_version(w), w.update_later)):
        return False
    w.update_offer = release
    w.update_notice_text.setText(f"Swift Click {release.version} is available.")
    w.update_notice.show()
    w.refresh()
    return True


def skip_offer(w):
    """No more notice for this version; a later one is offered again."""
    if w.update_offer:
        w.preferences.setValue(SKIPPED, w.update_offer.version)
        w.preferences.sync()
    w.update_notice.hide()
    w.refresh()


def postpone_offer(w):
    """Hidden until Swift Click starts again."""
    if w.update_offer:
        w.update_later = w.update_offer.version
    w.update_notice.hide()
    w.refresh()


def download(w, release):
    """The release page lists the Windows installer and the Mac disk image, with instructions."""
    if release:
        from swift_click.ui.about_view import open_link
        open_link(release.url)


def check_if_due(w, now=False):
    if w.closing or w.automatic_check_running or automatic_choice(w) is not True or store_package():
        return False
    try:
        last = float(w.preferences.value(LAST_CHECK, 0) or 0)
    except (TypeError, ValueError):
        last = 0.
    if not now and 0 <= time.time() - last < CHECK_EVERY:
        return False
    w.launch(automatic_check(w))
    return True


async def automatic_check(w):
    """Background check: a failure is only logged, never shown in the middle of a ride."""
    if w.automatic_check_running:
        return
    w.automatic_check_running = True
    try:
        release = await asyncio.to_thread(latest_release)
    except CHECK_ERRORS as error:
        log.info("Automatic update check failed: %s", type(error).__name__)
        return
    finally:
        w.automatic_check_running = False
    if w.closing:
        return
    w.preferences.setValue(LAST_CHECK, time.time())
    w.preferences.sync()
    try:
        offer(w, release)
    except ValueError:
        log.info("Automatic update check: unreadable version")


def start_update_checks(w):
    """Checked shortly after start if the last check is a day old, then hourly for a window left open."""
    w.update_first_check = QTimer(w)
    w.update_first_check.setSingleShot(True)
    w.update_first_check.timeout.connect(lambda: check_if_due(w))
    w.update_first_check.start(FIRST_CHECK_MS)
    w.update_daily_check = QTimer(w)
    w.update_daily_check.timeout.connect(lambda: check_if_due(w))
    w.update_daily_check.start(HOURLY_MS)


def readable_notes(notes):
    """Release notes as text: pictures point to the web, and HTML is not rendered."""
    notes = re.sub(r"<!--.*?-->", "", notes, flags=re.DOTALL)
    notes = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", notes)
    return re.sub(r"\n{3,}", "\n\n", notes).strip()


def open_https(url):
    if url.scheme() == "https":
        from swift_click.ui.about_view import open_link
        open_link(url.toString())


def show_release_notes(w, release):
    if not release:
        return None
    from swift_click.ui.desktop import label, push
    dialog = QDialog(w)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.setWindowTitle(f"What's new in Swift Click {release.version}")
    dialog.resize(720, 620)
    dialog.setMinimumSize(480, 360)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(24, 20, 24, 20)
    layout.setSpacing(12)
    layout.addWidget(label(f"What's new in Swift Click {release.version}", size=18))
    notes = readable_notes(release.notes)
    if notes and language() != "en":
        layout.addWidget(label("Release notes are published in English.", "muted"))
    dialog.notes = QTextBrowser()
    dialog.notes.setOpenLinks(False)
    dialog.notes.anchorClicked.connect(open_https)
    features = QTextDocument.MarkdownFeature.MarkdownDialectGitHub | QTextDocument.MarkdownFeature.MarkdownNoHTML
    if notes:
        dialog.notes.document().setMarkdown(notes, features)
    else:
        layout.addWidget(label("No release notes were published for this version.", "muted"))
    dialog.notes.setVisible(bool(notes))
    dialog.notes.verticalScrollBar().setValue(0)
    layout.addWidget(dialog.notes, 1)
    buttons = QHBoxLayout()
    buttons.addStretch()
    buttons.addWidget(push("Download", lambda: download(w, release), True))
    close = push("Close", dialog.accept)
    buttons.addWidget(close)
    layout.addLayout(buttons)
    apply_widgets(dialog)
    # open(), not exec(): under qasync a nested loop would hold the controller's tasks.
    dialog.open()
    return dialog
