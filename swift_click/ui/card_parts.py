"""Pieces shared by the device and app cards: square symbol buttons, the settings tray a card
opens in place, the button-input line at its foot, and the guide panel beside a page.

Nothing folds under a card any more: its rare settings open inside it, its guide beside it.
"""
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from swift_click.core.i18n import apply_widgets
from swift_click.ui.controls import KeyboardButton
from swift_click.ui.icons import icon

# Card padding; the tray and the foot line run edge to edge under it.
CARD_MARGINS = (20, 18, 20, 16)
# The guide panel's width, within these bounds, about two fifths of the page.
GUIDE_WIDTH = (300, 380)


def icon_button(symbol, name, checkable=False):
    """A square button that shows only its symbol; its name is the tooltip and the accessible name."""
    button = KeyboardButton()
    button.setObjectName("iconButton")
    button.setIcon(icon(symbol, on_role="accent"))
    button.setIconSize(QSize(18, 18))
    button.setFixedSize(38, 38)
    button.setToolTip(name)
    button.setAccessibleName(name)
    button.setCheckable(checkable)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


def card_label(text):
    widget = QLabel(text)
    widget.setObjectName("trayLabel")
    return widget


class CardTray(QFrame):
    """The settings a card opens in place, under a line; its symbol button stays checked while open."""

    def __init__(self, button):
        super().__init__()
        self.setObjectName("cardTray")
        self.button = button
        layout = QVBoxLayout(self)
        left, _, right, _ = CARD_MARGINS
        layout.setContentsMargins(left, 14, right, 16)
        layout.setSpacing(10)
        self.body = layout
        self.hide()
        button.setCheckable(True)
        button.toggled.connect(self.set_open)

    def set_open(self, opened):
        focused = QApplication.focusWidget()
        if not opened and focused is not None and self.isAncestorOf(focused):
            self.button.setFocus(Qt.FocusReason.OtherFocusReason)
        self.setVisible(opened)
        if self.button.isChecked() != opened:
            self.button.setChecked(opened)


class Symbol(QWidget):
    """A small symbol drawn in the current appearance's ink."""

    def __init__(self, name, size=16):
        super().__init__()
        self.symbol = icon(name)
        self.setFixedSize(size, size)

    def paintEvent(self, event):
        painter = QPainter(self)
        self.symbol.paint(painter, self.rect())
        painter.end()


class CardFooter(QFrame):
    """The line at the foot of a controller card: what the controller sends, under a rule."""

    def __init__(self, text_label):
        super().__init__()
        self.setObjectName("cardFooter")
        layout = QHBoxLayout(self)
        left, _, right, _ = CARD_MARGINS
        layout.setContentsMargins(left, 10, right, 12)
        layout.setSpacing(8)
        symbol = Symbol("click")
        layout.addWidget(symbol, 0, Qt.AlignmentFlag.AlignVCenter)
        text_label.setObjectName("footnote")
        layout.addWidget(text_label, 1)


def sectioned_card(card):
    """A card whose top part has the usual padding, with room for a tray and a foot line under it.

    card is desktop.card; returns (surface, top layout, outer layout)."""
    surface, outer = card()
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(0)
    top = QWidget()
    top_box = QVBoxLayout(top)
    top_box.setContentsMargins(*CARD_MARGINS)
    top_box.setSpacing(12)
    outer.addWidget(top)
    return surface, top_box, outer


class TextGuide(QWidget):
    """A guide made of short numbered paragraphs."""

    def __init__(self, paragraphs):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        for text in paragraphs:
            paragraph = QLabel(text)
            paragraph.setWordWrap(True)
            paragraph.setTextFormat(Qt.TextFormat.RichText)
            layout.addWidget(paragraph)
        layout.addStretch(1)


class GuideDrawer(QFrame):
    """The guide panel at the right of a page. One guide at a time; the cards' guide buttons stay
    checked while their guide is shown, and the page stays usable beside it."""

    changed = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("guideDrawer")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(22, 20, 14, 8)
        head.setSpacing(8)
        self.title = QLabel()
        self.title.setObjectName("drawerTitle")
        self.title.setWordWrap(True)
        head.addWidget(self.title, 1)
        self.close_button = icon_button("close", "Close guide")
        self.close_button.clicked.connect(self.close_guide)
        head.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(head)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("drawerScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.stack = QStackedWidget()
        holder = QWidget()
        holder.setObjectName("drawerBody")
        inner = QVBoxLayout(holder)
        inner.setContentsMargins(22, 4, 22, 22)
        inner.addWidget(self.stack)
        inner.addStretch(1)
        self.scroll.setWidget(holder)
        layout.addWidget(self.scroll, 1)
        self.guides = {}
        self.titles = {}
        self.buttons = []
        self.current = None
        self.hide()

    def add(self, key, title, widget):
        self.guides[key] = widget
        self.titles[key] = title
        self.stack.addWidget(widget)
        finished = getattr(widget, "finished", None)
        if finished is not None:
            finished.connect(self.close_guide)
        return widget

    def attach(self, button, keys, choose):
        """A card's guide button: it opens choose()'s guide, or closes the panel showing one of keys."""
        button.setCheckable(True)
        self.buttons.append((button, frozenset(keys)))
        button.clicked.connect(lambda: self.toggle(keys, choose()))
        self.sync()

    def toggle(self, keys, key):
        if self.current in keys:
            self.close_guide()
        else:
            self.open_guide(key)

    def open_guide(self, key):
        widget = self.guides[key]
        if hasattr(widget, "go") and self.current != key:
            widget.go(0)
        self.current = key
        self.stack.setCurrentWidget(widget)
        self.title.setText(self.titles[key])
        self.show()
        apply_widgets(self)
        self.scroll.verticalScrollBar().setValue(0)
        self.sync()
        self.changed.emit()

    def close_guide(self):
        if self.current is None:
            return
        focused = QApplication.focusWidget()
        inside = focused is not None and self.isAncestorOf(focused)
        key = self.current
        self.current = None
        self.hide()
        self.sync()
        if inside:
            for button, keys in self.buttons:
                if key in keys and button.isVisible():
                    button.setFocus(Qt.FocusReason.OtherFocusReason)
                    break
        self.changed.emit()

    def follow(self, key):
        """Show key's guide instead, if the panel is open on another guide of the same group."""
        if self.current is not None and self.current != key:
            self.open_guide(key)

    def sync(self):
        for button, keys in self.buttons:
            shown = self.current in keys
            if button.isChecked() != shown:
                blocked = button.blockSignals(True)
                button.setChecked(shown)
                button.blockSignals(blocked)


class GuideHost(QWidget):
    """A scrolling page with its guide panel at its right edge: beside the page when both fit,
    over the page's right side in a narrow window, so the cards are never squeezed."""

    def __init__(self, scroll, drawer):
        super().__init__()
        self.scroll = scroll
        self.drawer = drawer
        scroll.setParent(self)
        drawer.setParent(self)
        drawer.hide()
        drawer.changed.connect(self.arrange)

    def drawer_width(self):
        low, high = GUIDE_WIDTH
        return min(self.width(), max(low, min(high, int(self.width() * 0.4))))

    def beside(self):
        """Whether the page still fits at its narrowest beside the open panel."""
        page = self.scroll.widget()
        room = self.width() - self.drawer_width()
        return page is None or room >= page.minimumSizeHint().width() + self.scroll.verticalScrollBar().sizeHint().width()

    def arrange(self):
        width, height = self.width(), self.height()
        if self.drawer.isVisibleTo(self):
            panel = self.drawer_width()
            self.drawer.setGeometry(width - panel, 0, panel, height)
            self.scroll.setGeometry(0, 0, width - panel if self.beside() else width, height)
            self.drawer.raise_()
        else:
            self.scroll.setGeometry(0, 0, width, height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def sizeHint(self):
        return self.scroll.sizeHint()

    def minimumSizeHint(self):
        return self.scroll.minimumSizeHint()

    def ensureWidgetVisible(self, widget):
        self.scroll.ensureWidgetVisible(widget)
