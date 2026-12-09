"""The side rail: navigation in configuration order, connection state and the session.

It replaces the top tabs: pages are listed in the order a rider sets them up, and what is
connected stays visible at the bottom, next to the Ko-fi card. Under COMPACT_BELOW pixels it
folds to icons, with each name in a tooltip.
"""
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from swift_click.core.i18n import tr
from swift_click.ui.controls import KeyboardButton
from swift_click.ui.icons import icon
from swift_click.ui.theme import color

def paint_levers(painter, rect, live):
    """The Di2 levers drawing fitted into rect, faded until the Di2 is connected."""
    from swift_click.ui.di2_diagram import HEIGHT, WIDTH, renderer
    from swift_click.ui.theme import current_mode
    scale = min(rect.width() / WIDTH, rect.height() / HEIGHT)
    target = QRectF(0, 0, WIDTH * scale, HEIGHT * scale)
    target.moveCenter(rect.center())
    painter.setOpacity(1. if live else .5)
    renderer(current_mode(), (), False, color("accent")).render(painter, target)


def levers_pixmap(width, height, live, ratio=2):
    pixmap = QPixmap(width * ratio, height * ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    paint_levers(painter, QRectF(0, 0, width * ratio, height * ratio), live)
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


RAIL_WIDTH = 232
COMPACT_WIDTH = 76
COMPACT_BELOW = 900


def repolish(widget):
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def set_live(widget, live):
    """Light green while connected: the same rule on cards, rail rows and state lines."""
    live = bool(live)
    if widget.property("live") != live:
        widget.setProperty("live", live)
        repolish(widget)


class RailButton(KeyboardButton):
    """One page of the rail: symbol and name, and an optional state dot."""

    def __init__(self, name, symbol, callback):
        super().__init__()
        self.name = name
        self.compact = False
        self.dot = None
        self.setObjectName("railItem")
        self.setCheckable(True)
        self.setAutoExclusive(False)
        self.setIcon(icon(symbol, role="muted", on_role="accent"))
        self.setIconSize(QSize(18, 18))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(name)
        self.setToolTip(name)
        self.clicked.connect(lambda _=False: callback())
        self.show_name()

    def show_name(self):
        self.setText("" if self.compact else self.name)
        # The tooltip only names the page when the label is hidden.
        self.setToolTip(self.name if self.compact else "")

    def set_compact(self, compact):
        if compact != self.compact:
            self.compact = compact
            self.show_name()
            self.updateGeometry()

    def set_dot(self, state):
        """None: no dot. False: grey, waiting. True: green, connected."""
        if state != self.dot:
            self.dot = state
            self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.dot is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        if self.compact:
            spot = QRectF(self.width() / 2 + 6, self.height() / 2 - 14, 8, 8)
            painter.setBrush(QColor(color("surface")))
            painter.drawEllipse(spot.adjusted(-2, -2, 2, 2))
        else:
            spot = QRectF(self.width() - 20, (self.height() - 8) / 2, 8, 8)
        painter.setBrush(QColor(color("success" if self.dot else "strong_border")))
        painter.drawEllipse(spot)
        painter.end()


class StatusRow(QFrame):
    """A compact card for one controller or the riding app; light green while connected."""

    def __init__(self, symbol, levers=False):
        super().__init__()
        self.setObjectName("railStatus")
        self.levers = levers
        self.name = ""
        self.state = ""
        self.compact = False
        self.symbol = symbol
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(9, 6, 9, 6)
        self.grid.setHorizontalSpacing(8)
        self.grid.setVerticalSpacing(0)
        self.picture = QLabel()
        self.picture.setFixedSize(20, 20)
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.show_picture(False)
        self.grid.addWidget(self.picture, 0, 0, 2, 1, Qt.AlignmentFlag.AlignVCenter)
        self.title = QLabel()
        self.title.setStyleSheet("font-size:13px;font-weight:600")
        self.title.setMinimumWidth(10)
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.grid.addWidget(self.title, 0, 1)
        self.status = QLabel()
        self.status.setObjectName("railState")
        self.status.setStyleSheet("font-size:12px")
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.grid.addWidget(self.status, 1, 1)
        self.grid.setColumnStretch(1, 1)

    def elide(self):
        metrics = self.title.fontMetrics()
        width = max(20, self.title.width())
        self.title.setText(metrics.elidedText(tr(self.name), Qt.TextElideMode.ElideRight, width))
        self.status.setText(self.status.fontMetrics().elidedText(tr(self.state), Qt.TextElideMode.ElideRight, width))

    def set_row(self, name, state, live):
        self.name, self.state = name, state
        self.elide()
        set_live(self, live)
        set_live(self.status, live)
        self.show_picture(live)
        self.setToolTip(f"{tr(name)} · {tr(state)}")
        self.setAccessibleName(f"{tr(name)} · {tr(state)}")

    def show_picture(self, live):
        if self.levers:
            self.picture.setPixmap(levers_pixmap(20, 20, live))
        else:
            self.picture.setPixmap(icon(self.symbol, role="success" if live else "muted").pixmap(18, 18))

    def set_compact(self, compact):
        self.compact = compact
        self.title.setVisible(not compact)
        self.status.setVisible(not compact)
        self.grid.setContentsMargins(*((0, 7, 0, 7) if compact else (9, 6, 9, 6)))
        self.grid.setHorizontalSpacing(0 if compact else 8)
        self.grid.setColumnStretch(1, 0 if compact else 1)
        self.grid.setAlignment(self.picture, Qt.AlignmentFlag.AlignCenter if compact else Qt.AlignmentFlag.AlignVCenter)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.name and not self.compact:
            self.elide()


class SideRail(QFrame):
    def __init__(self, window, groups, donate=None):
        """groups: ((caption or None, ((page, symbol, name), ...)), ...)."""
        super().__init__()
        from swift_click.ui.desktop import ControllerImage, label, push
        self.setObjectName("rail")
        self.compact = False
        self.setFixedWidth(RAIL_WIDTH)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 16, 14, 14)
        outer.setSpacing(10)

        brand = QHBoxLayout()
        brand.setContentsMargins(4, 0, 4, 4)
        brand.setSpacing(9)
        mark = ControllerImage("app-mark.png", "Swift Click")
        mark.setFixedSize(28, 28)
        brand.addWidget(mark)
        self.brand = label("Swift Click", "brand")
        self.brand.setWordWrap(False)
        brand.addWidget(self.brand)
        window.version_label = label(f"v{window.app_version}", "version")
        window.version_label.setWordWrap(False)
        self.version = window.version_label
        brand.addWidget(window.version_label, 0, Qt.AlignmentFlag.AlignVCenter)
        brand.addStretch()
        self.brand_row = brand
        outer.addLayout(brand)

        # The pages scroll when the window is short; the session below never does.
        scroll = QScrollArea()
        scroll.setObjectName("railScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        holder.setObjectName("railNav")
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(10)
        self.buttons = {}
        self.captions = []
        for caption, items in groups:
            if caption:
                title = QLabel(caption)
                title.setObjectName("railCaption")
                self.captions.append(title)
                column.addWidget(title)
            group = QFrame()
            group.setObjectName("railGroup")
            rows = QVBoxLayout(group)
            rows.setContentsMargins(4, 4, 4, 4)
            rows.setSpacing(2)
            for page, symbol, name in items:
                button = RailButton(name, symbol, lambda p=page: window.show_page(p))
                self.buttons[page] = button
                rows.addWidget(button)
            column.addWidget(group)
        column.addStretch()
        scroll.setWidget(holder)
        outer.addWidget(scroll, 1)

        self.recording = push("Stop recording", lambda: window.launch(window.toggle_recording()))
        self.recording.setObjectName("recording")
        self.recording.setProperty("i18nUserText", True)
        self.recording.setStyleSheet("QPushButton#recording{color:#ffffff;background:#d92b2b;border:none;"
                                     "border-radius:8px;padding:6px 12px;font-weight:600}"
                                     "QPushButton#recording:hover{background:#b82222}")
        self.recording.hide()
        outer.addWidget(self.recording)

        session = QFrame()
        session.setObjectName("railSession")
        inside = QVBoxLayout(session)
        inside.setContentsMargins(10, 10, 10, 10)
        inside.setSpacing(6)
        self.state = label("Ready to ride")
        self.state.setObjectName("railState")
        self.state.setStyleSheet("font-size:13px")
        inside.addWidget(self.state)
        self.rows = {"click": StatusRow("controller"), "di2": StatusRow("controller", levers=True), "app": StatusRow("bike")}
        for row in self.rows.values():
            inside.addWidget(row)
        self.session_button = push("Start session", window.toggle_session, True)
        self.session_button.setIconSize(QSize(16, 16))
        inside.addWidget(self.session_button)
        self.command = label("No command sent yet", "muted")
        self.command.setStyleSheet("font-size:12px")
        inside.addWidget(self.command)
        self.session = session
        outer.addWidget(session)

        self.support = None
        if donate:
            from swift_click.ui import about_view
            from swift_click.ui.icons import coffee_icon
            frame = QFrame()
            frame.setObjectName("supportGroup")
            inner = QHBoxLayout(frame)
            inner.setContentsMargins(4, 4, 4, 4)
            self.support = QToolButton()
            self.support.setObjectName("support")
            self.support.setText("Support")
            self.support.setToolTip("Support Swift Click on Ko-fi")
            self.support.setAccessibleName("Support Swift Click on Ko-fi")
            self.support.setIcon(coffee_icon())
            self.support.setIconSize(QSize(18, 18))
            self.support.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.support.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self.support.setCursor(Qt.CursorShape.PointingHandCursor)
            self.support.clicked.connect(lambda: about_view.open_link(donate))
            inner.addWidget(self.support)
            outer.addWidget(frame)
        window.support_button = self.support
        window.session_button = self.session_button
        window.command_status = self.command
        window.recording_button = self.recording

    def mark(self, page):
        for target, button in self.buttons.items():
            button.setChecked(target == page)

    def fit(self, width):
        """Fold to icons when the window is narrow; True when that changed."""
        before = self.compact
        self.set_compact(width < COMPACT_BELOW)
        return before != self.compact

    def refresh_session(self, live, state, button_text, active, enabled):
        from swift_click.ui.desktop import action_button
        self.state.setText(state)
        set_live(self.state, live)
        action_button(self.session_button, button_text, not active, enabled)
        # Folded, the button keeps only its symbol; its name moves to the tooltip.
        if self.compact:
            self.session_button.setText("")
        tip = button_text + ("\n" + self.command_tip if getattr(self, "command_tip", "") else "")
        self.session_button.setToolTip(tip if self.compact else "")
        self.session_button.setAccessibleName(button_text)

    def announce(self, text, error):
        """Folded, the command line is hidden: keep it in the tooltip and flash errors once."""
        from PySide6.QtCore import QRect
        from PySide6.QtWidgets import QToolTip
        shown = tr(text) if text else tr("No command sent yet")
        self.command_tip = shown
        self.session.setToolTip(shown if self.compact else "")
        if self.compact:
            self.session_button.setToolTip(self.session_button.accessibleName() + "\n" + shown)
        if not (self.compact and error and text):
            if not error:
                self.last_toast = None
            return
        if text != getattr(self, "last_toast", None):
            self.last_toast = text
            QToolTip.showText(self.session.mapToGlobal(self.session.rect().topRight()), shown, self.session,
                              QRect(), 6000)

    def set_compact(self, compact):
        if compact == self.compact:
            return
        self.compact = compact
        self.setFixedWidth(COMPACT_WIDTH if compact else RAIL_WIDTH)
        margin = 10 if compact else 14
        self.layout().setContentsMargins(margin, 16, margin, 14)
        self.brand_row.setContentsMargins(13 if compact else 4, 0, 4, 4)
        self.session.layout().setContentsMargins(*((5, 8, 5, 8) if compact else (10, 10, 10, 10)))
        self.brand.setVisible(not compact)
        self.version.setVisible(not compact)
        for caption in self.captions:
            caption.setVisible(not compact)
        for button in self.buttons.values():
            button.set_compact(compact)
        for row in self.rows.values():
            row.set_compact(compact)
        self.state.setVisible(not compact)
        self.command.setVisible(not compact)
        if self.support is not None:
            self.support.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly if compact
                                            else Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.session_button.setStyleSheet("padding:8px 0" if compact else "")
        self.updateGeometry()
