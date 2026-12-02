"""Accessible language buttons with flags painted at the display's native DPI."""
from PySide6.QtCore import QLineF, QLocale, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from swift_click.core.i18n import LANGUAGES
from swift_click.ui.controls import KeyboardButton


class FlagButton(KeyboardButton):
    def __init__(self, code, name):
        super().__init__(name)
        self.code = code
        self.setCheckable(True)
        self.setObjectName("languageChoice")
        self.setAccessibleName(name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(54)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(18, (self.height() - 28) / 2, 42, 28)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 3, 3)
        painter.save()
        painter.setClipPath(clip)
        if self.code == "fr":
            for index, color in enumerate(("#0055a4", "#ffffff", "#ef4135")):
                painter.fillRect(QRectF(rect.x() + index*14, rect.y(), 14, rect.height()), QColor(color))
        else:
            painter.fillRect(rect, QColor("#012169"))
            for color, width in (("#ffffff", 7), ("#c8102e", 3)):
                painter.setPen(QPen(QColor(color), width))
                painter.drawLine(rect.topLeft(), rect.bottomRight())
                painter.drawLine(rect.bottomLeft(), rect.topRight())
            for color, width in (("#ffffff", 10), ("#c8102e", 6)):
                painter.setPen(QPen(QColor(color), width))
                painter.drawLine(QLineF(rect.center().x(), rect.top(), rect.center().x(), rect.bottom()))
                painter.drawLine(QLineF(rect.left(), rect.center().y(), rect.right(), rect.center().y()))
        painter.restore()
        painter.setPen(QPen(QColor("#cbd4df"), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, 3, 3)


class LanguagePicker(QWidget):
    currentIndexChanged = Signal(int)

    def __init__(self):
        super().__init__()
        self.codes = tuple(LANGUAGES)
        self._index = -1
        self.buttons = {}
        self.group = QButtonGroup(self)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        for index, (code, name) in enumerate(LANGUAGES.items()):
            button = FlagButton(code, name)
            self.buttons[code] = button
            self.group.addButton(button, index)
            layout.addWidget(button, 1)
        self.group.idClicked.connect(self.setCurrentIndex)
        self.setCurrentIndex(0)

    def findData(self, code):
        return self.codes.index(code) if code in self.codes else -1

    def currentData(self):
        return self.codes[self._index]

    def currentIndex(self):
        return self._index

    def setCurrentIndex(self, index):
        if not 0 <= index < len(self.codes) or index == self._index:
            return
        self._index = index
        self.group.button(index).setChecked(True)
        self.currentIndexChanged.emit(index)


def system_language():
    """Supported language closest to the system locale, English otherwise."""
    code = QLocale.system().name().split("_")[0]
    return code if code in LANGUAGES else "en"


def ask_first_language(parent=None):
    """First-launch choice, written in both languages since none is chosen yet.

    Returns the chosen code, or None when the dialog is closed without choosing."""
    dialog = QDialog(parent)
    dialog.setWindowTitle("Swift Click")
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(28, 24, 28, 24)
    layout.setSpacing(16)
    title = QLabel("Choose your language · Choisissez votre langue")
    title.setStyleSheet("font-size:16px;font-weight:600")
    layout.addWidget(title)
    picker = LanguagePicker()
    picker.setAccessibleName("Language · Langue")
    picker.setCurrentIndex(picker.findData(system_language()))
    layout.addWidget(picker)
    button = QPushButton("Continue · Continuer")
    button.setDefault(True)
    button.clicked.connect(dialog.accept)
    layout.addWidget(button, 0, Qt.AlignmentFlag.AlignRight)
    dialog.setMinimumWidth(460)
    return picker.currentData() if dialog.exec() == QDialog.DialogCode.Accepted else None
