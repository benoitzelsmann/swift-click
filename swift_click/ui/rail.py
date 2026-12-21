"""The side rail: navigation in configuration order, connection state and the session.

It replaces the top tabs: pages are listed in the order a rider sets them up, and what is
connected stays visible at the bottom. It never scrolls: the window is never shorter than the rail. Under COMPACT_BELOW pixels it
folds to icons, with each name in a tooltip.
"""
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from swift_click.core.i18n import tr
from swift_click.ui.controls import KeyboardButton
from swift_click.ui.icons import icon

def paint_levers(painter, rect, live):
    """One Di2 lever fitted into a small square tile, faded until the Di2 is connected."""
    from swift_click.ui.di2_diagram import HEIGHT, WIDTH, draw_part
    # The right-hand lever: a pair would be too small to read in a square tile.
    left = WIDTH / 2
    scale = min(rect.width() / (WIDTH - left), rect.height() / HEIGHT)
    target = QRectF(0, 0, (WIDTH - left) * scale, HEIGHT * scale)
    target.moveCenter(QRectF(rect).center())
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setOpacity(1. if live else .75)
    draw_part(painter, target, left, WIDTH)
    painter.restore()


# The height of every push button under the theme (min-height 20, padding 8 + 8, border 1 + 1).
BUTTON_HEIGHT = 38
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


def lever_pixmap(height, density=1.):
    """The right lever of the Di2 drawing, reduced to height pixels (for the current theme)."""
    from swift_click.ui.di2_diagram import HEIGHT, WIDTH, reduced
    from swift_click.ui.theme import current_mode
    start = 660  # Where the right lever's drawing begins, in the picture's grid.
    width = round(height * (WIDTH - start) / HEIGHT)
    pixmap = QPixmap(reduced(current_mode(), start, WIDTH, round(width * density), round(height * density)))
    pixmap.setDevicePixelRatio(density)
    return pixmap


class RailButton(KeyboardButton):
    """One page of the rail: symbol and name."""

    def __init__(self, name, symbol, callback):
        super().__init__()
        self.name = name
        self.compact = False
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

class StatusRow(QFrame):
    """A compact card for one controller or the riding app; light green while connected."""

    def __init__(self, symbol):
        super().__init__()
        self.setObjectName("railStatus")
        self.name = ""
        self.state = ""
        self.compact = False
        self.symbol = symbol
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(9, 4, 9, 4)
        self.grid.setHorizontalSpacing(8)
        self.grid.setVerticalSpacing(0)
        self.picture = QLabel()
        # The controller rows show the device itself: a little larger than a symbol to stay readable.
        self.picture.setFixedSize(*{"levers": (24, 30), "controller": (28, 28)}.get(symbol, (20, 20)))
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

    def set_logo(self, logo):
        """The riding app's own logo instead of a symbol: it stays in colour, faded until connected."""
        self.logo = logo
        self.show_picture(self.property("live") is True)

    def lever_picture(self):
        return lever_pixmap(self.picture.height(), self.picture.devicePixelRatioF())

    def show_picture(self, live):
        logo = getattr(self, "logo", None)
        if logo is not None or self.symbol == "levers":
            side = min(self.picture.width(), self.picture.height()) - 2
            pixmap = logo.pixmap(side, side) if logo is not None else self.lever_picture()
            if not live:
                from PySide6.QtGui import QPainter as Painter
                faded = QPixmap(pixmap.size())
                faded.setDevicePixelRatio(pixmap.devicePixelRatio())
                faded.fill(Qt.GlobalColor.transparent)
                painter = Painter(faded)
                painter.setOpacity(.55)
                painter.drawPixmap(0, 0, pixmap)
                painter.end()
                pixmap = faded
            self.picture.setPixmap(pixmap)
        else:
            self.picture.setPixmap(icon(self.symbol, role="success" if live else "muted").pixmap(18, 18))

    def set_compact(self, compact):
        self.compact = compact
        self.title.setVisible(not compact)
        self.status.setVisible(not compact)
        self.grid.setContentsMargins(*((0, 6, 0, 6) if compact else (9, 4, 9, 4)))
        self.grid.setHorizontalSpacing(0 if compact else 8)
        self.grid.setColumnStretch(1, 0 if compact else 1)
        self.grid.setAlignment(self.picture, Qt.AlignmentFlag.AlignCenter if compact else Qt.AlignmentFlag.AlignVCenter)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.name and not self.compact:
            self.elide()


class SideRail(QFrame):
    def __init__(self, window, groups):
        """groups: ((caption or None, ((page, symbol, name), ...)), ...)."""
        super().__init__()
        from swift_click.ui.desktop import ControllerImage, label, push
        self.setObjectName("rail")
        self.compact = False
        self.setFixedWidth(RAIL_WIDTH)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 12)
        outer.setSpacing(8)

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

        # Never a scroll bar: the window's minimum height leaves room for every page and the session.
        holder = QWidget()
        holder.setObjectName("railNav")
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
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
        outer.addWidget(holder)
        outer.addStretch(1)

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
        inside.setContentsMargins(10, 8, 10, 8)
        inside.setSpacing(5)
        self.state = label("Ready to ride")
        self.state.setObjectName("railState")
        self.state.setStyleSheet("font-size:13px")
        inside.addWidget(self.state)
        self.rows = {"click": StatusRow("controller"), "di2": StatusRow("levers"), "app": StatusRow("bike")}
        for row in self.rows.values():
            inside.addWidget(row)
        self.session_button = push("Start session", window.toggle_session, True)
        self.session_button.setIconSize(QSize(16, 16))
        inside.addWidget(self.session_button)
        # Shown only when the last command failed: a routine stopped, a tab is missing.
        self.command = label("", "muted")
        self.command.setStyleSheet("font-size:12px")
        self.command.hide()
        self.command_error = False
        inside.addWidget(self.command)
        self.session = session
        outer.addWidget(session)

        window.session_button = self.session_button
        window.command_status = self.command
        window.recording_button = self.recording

    def mark(self, page):
        for target, button in self.buttons.items():
            button.setChecked(target == page)

    def fits_recording(self, text):
        """Whether the recording button can show this text whole in the open rail."""
        margins = self.layout().contentsMargins()
        self.recording.ensurePolished()
        # Its padding on both sides, and a pixel to spare.
        room = self.width() - margins.left() - margins.right() - 25
        return self.recording.fontMetrics().horizontalAdvance(text) <= room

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
        self.command.setVisible(not compact and self.command_error)
        self.session_button.setStyleSheet("padding:8px 0" if compact else "")
        self.updateGeometry()


def support_button(link):
    """Ko-fi, at the top right of every page."""
    from swift_click.ui import about_view
    from swift_click.ui.icons import coffee_icon
    button = QToolButton()
    button.setObjectName("support")
    button.setText("Support")
    button.setToolTip("Support Swift Click on Ko-fi")
    button.setAccessibleName("Support Swift Click on Ko-fi")
    button.setIcon(coffee_icon())
    button.setIconSize(QSize(16, 16))
    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    # As tall as every other button: 20 px of content, 8 px of padding above and below, the border.
    button.setFixedHeight(BUTTON_HEIGHT)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(lambda: about_view.open_link(link))
    return button
