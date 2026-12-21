"""The frame around the MyWhoosh menu element the controller has chosen, kept out of captures so
that Swift Click's own look at the page does not see it."""
from PySide6.QtCore import QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

from swift_click.ui.capture_badge import exclude_from_capture

# Space between the element and the frame, the frame's width and its white and dark edges on each
# side, in logical pixels.
GAP = 4
WIDTH = 5
EDGE = 2
# The frame never stays longer than the navigator keeps it.
SECONDS = 21
# How often the frame checks that its MyWhoosh element can still be seen, in milliseconds.
CHECK_MS = 300


class MenuFrame(QWidget):
    requested = Signal(object)

    def __init__(self, in_sight=None):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAccessibleName("Menu choice")
        self.excluded = False
        self.expiry = QTimer(self)
        self.expiry.setSingleShot(True)
        self.expiry.timeout.connect(self.hide)
        # in_sight() says whether MyWhoosh still shows the element: another window in front of
        # it, or MyWhoosh minimised, and the frame goes until the next press brings it back.
        self.in_sight = in_sight
        self.watch = QTimer(self)
        self.watch.setInterval(CHECK_MS)
        self.watch.timeout.connect(self.check)
        # Called from the worker that reads the page: Qt carries it over to the interface thread.
        self.requested.connect(self.place)

    def show_rect(self, rect):
        """Frame a screen rectangle (left, top, width, height), or hide with None. Any thread."""
        self.requested.emit(rect)

    def place(self, rect):
        if rect is None:
            self.expiry.stop()
            self.watch.stop()
            self.hide()
            return
        from swift_click.system import mouse_controls
        from swift_click.system.screen_capture import logical_rect
        try:
            area = logical_rect(tuple(int(v) for v in rect), mouse_controls.screens(), QGuiApplication.screens())
        except Exception:
            area = QRect(*(int(v) for v in rect))
        margin = GAP + WIDTH + EDGE
        self.setGeometry(area.adjusted(-margin, -margin, margin, margin))
        if not self.isVisible():
            self.show()
            self.raise_()
        if not self.excluded:
            self.excluded = exclude_from_capture(self)
        self.expiry.start(SECONDS * 1000)
        if self.in_sight is not None:
            self.watch.start()
        self.update()

    def check(self):
        if not self.isVisible():
            self.watch.stop()
        elif not self.in_sight():
            self.watch.stop()
            self.hide()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        # The widest line stays inside the window, or its outer edge would be cut.
        inset = WIDTH / 2 + EDGE
        bounds = QRectF(self.rect()).adjusted(inset, inset, -inset, -inset)
        # Blue on a white edge over a dark one: visible on light and dark pages, and on MyWhoosh's
        # yellow buttons.
        painter.setPen(QPen(QColor(10, 14, 22, 160), WIDTH + 2 * EDGE))
        painter.drawRoundedRect(bounds, 10, 10)
        painter.setPen(QPen(QColor("white"), WIDTH + 2))
        painter.drawRoundedRect(bounds, 10, 10)
        painter.setPen(QPen(QColor(37, 99, 235), WIDTH - 1))
        painter.drawRoundedRect(bounds, 10, 10)
        painter.end()
