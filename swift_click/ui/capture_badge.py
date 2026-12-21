"""Red recording dot and short confirmations, shown over MyWhoosh but kept out of captures."""
import sys
import time

from PySide6.QtCore import QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget

from swift_click.core.i18n import tr

MARGIN = 18
MESSAGE_SECONDS = 2.5


def exclude_from_capture(widget):
    """Hide a window from screenshots and recordings (Windows 10 2004+, macOS)."""
    # Only native windows have a real handle: under the offscreen platform (tests) the
    # id is not an HWND or NSView, and handing it to AppKit crashes the process.
    if QGuiApplication.platformName() not in ("windows", "cocoa"):
        return False
    try:
        if sys.platform == "win32":
            import ctypes
            user = ctypes.WinDLL("user32")
            user.SetWindowDisplayAffinity.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            user.SetWindowDisplayAffinity.restype = ctypes.c_int
            return bool(user.SetWindowDisplayAffinity(int(widget.winId()), 0x11))  # WDA_EXCLUDEFROMCAPTURE
        if sys.platform == "darwin":
            import objc
            view = objc.objc_object(c_void_p=int(widget.winId()))
            view.window().setSharingType_(0)  # NSWindowSharingNone
            return True
    except Exception:
        pass
    return False


def elapsed_text(seconds):
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    return (f"{hours}:" if hours else "") + f"{rest // 60:02d}:{rest % 60:02d}"


class CaptureBadge(QWidget):
    """A small pill in the top-right corner of what is captured: REC and its duration, or a
    confirmation such as Screenshot saved. It never takes focus or mouse input."""

    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAccessibleName("Capture status")
        self.recording_since = None
        self.recording_area = None
        self.message = self.shown = ""
        self.message_area = None
        self.message_until = 0.
        self.excluded = False
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.refresh)

    def show_recording(self, area, since):
        self.recording_since, self.recording_area = since, area
        self.refresh()

    def hide_recording(self):
        self.recording_since = None
        self.refresh()

    def flash(self, text, area=None):
        self.message = tr(text)
        self.message_area = area
        self.message_until = time.monotonic() + MESSAGE_SECONDS
        self.refresh()

    def text(self):
        if time.monotonic() < self.message_until:
            return self.message
        if self.recording_since is not None:
            return "REC  " + elapsed_text(time.monotonic() - self.recording_since)
        return ""

    def badge_font(self):
        font = QFont(self.font())
        font.setPixelSize(15)
        font.setBold(True)
        return font

    def refresh(self):
        text = self.text()
        if not text:
            self.timer.stop()
            self.hide()
            return
        messaging = time.monotonic() < self.message_until
        area = (self.message_area if messaging and self.message_area is not None else None) or self.recording_area
        if area is None or area.isEmpty():
            area = QGuiApplication.primaryScreen().availableGeometry()
        metrics = QFontMetrics(self.badge_font())
        # A long configuration name never leaves a small riding window.
        self.shown = metrics.elidedText(text, Qt.TextElideMode.ElideRight, max(60, area.width() - 2 * MARGIN - 52))
        width, height = metrics.horizontalAdvance(self.shown) + 52, 36
        self.setGeometry(QRect(area.right() + 1 - MARGIN - width, area.top() + MARGIN, width, height))
        if not self.isVisible():
            self.show()
            self.raise_()
        if not self.excluded:
            self.excluded = exclude_from_capture(self)
        if not self.timer.isActive():
            self.timer.start()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        painter.setPen(QColor(255, 255, 255, 60))
        painter.setBrush(QColor(14, 18, 26, 215))
        painter.drawRoundedRect(bounds, bounds.height() / 2, bounds.height() / 2)
        recording = self.recording_since is not None
        if recording:
            # A slow pulse: visible at a glance without flashing.
            phase = (time.monotonic() - self.recording_since) % 1.6 / 1.6
            alpha = 255 - int(110 * (1 - abs(2 * phase - 1)))
            dot = QColor(235, 38, 38, alpha)
        else:
            dot = QColor(95, 200, 120)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(dot)
        painter.drawEllipse(QRectF(14, self.height() / 2 - 7, 14, 14))
        painter.setPen(QColor("white"))
        painter.setFont(self.badge_font())
        painter.drawText(QRectF(36, 0, self.width() - 46, self.height()),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.shown)
        painter.end()
