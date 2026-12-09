"""Line drawing of a pair of Di2 levers, painted so it stays sharp in light and dark themes.

No Shimano artwork is used: generic road levers seen from the saddle, on a bar,
with a marker on each switch the Buttons page can assign. Paddles sit on the
inner side of each lever, as on a real bike.
"""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from swift_click.core.i18n import tr
from swift_click.ui.theme import color

# Short badges shared by the drawing and the assignment cards (translated).
DI2_BADGES = {"di2_left_outer": "L1", "di2_left_inner": "L2", "di2_left_hood": "LH", "di2_left_sat": "LS",
              "di2_right_outer": "R1", "di2_right_inner": "R2", "di2_right_hood": "RH", "di2_right_sat": "RS",
              "di2_ch1": "Ch1", "di2_ch2": "Ch2", "di2_ch3": "Ch3", "di2_ch4": "Ch4"}
DI2_INK = "#253246"
WIDTH, HEIGHT = 260, 170
# Lever centres; local x grows outwards for the right lever and is mirrored for the left one.
CENTRES = {"left": 72, "right": 188}
# Marker of each switch, in a right lever's local space (negative x points to the bike's centre).
MARKERS = {"hood": QPointF(-19, 9), "outer": QPointF(-13, 150), "inner": QPointF(-38, 133),
           "sat": QPointF(-46, 32)}
BAR_TOP, BAR_BOTTOM = 26, 38


def hood_path():
    path = QPainterPath(QPointF(-12, 60))
    path.cubicTo(-18, 42, -17, 24, -9, 17)
    path.cubicTo(-3, 12, 8, 12, 14, 17)
    path.cubicTo(22, 24, 22, 42, 15, 60)
    path.closeSubpath()
    return path


def blade_path():
    path = QPainterPath(QPointF(-10, 60))
    path.cubicTo(-9, 94, -5, 124, 4, 154)
    path.quadTo(10, 161, 15, 154)
    path.cubicTo(17, 124, 15, 94, 13, 60)
    return path


def paddle_paths():
    outer = QPainterPath(QPointF(-9, 72))
    outer.cubicTo(-20, 82, -24, 106, -20, 128)
    outer.quadTo(-17, 133, -13, 129)
    outer.cubicTo(-14, 110, -12, 92, -8, 84)
    inner = QPainterPath(QPointF(-14, 90))
    inner.cubicTo(-30, 96, -37, 110, -35, 122)
    inner.quadTo(-33, 126, -29, 123)
    inner.cubicTo(-29, 112, -24, 102, -16, 100)
    return outer, inner


class Di2Image(QWidget):
    def __init__(self):
        super().__init__()
        self.input = "buttons"
        self.satellites = False
        self.pressed = set()
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self.setAccessibleName(tr("Shimano Di2 levers"))

    def sizeHint(self):
        return QSize(WIDTH, HEIGHT)

    def set_view(self, di2_input, satellites=False):
        if (di2_input, satellites) != (self.input, self.satellites):
            self.input, self.satellites = di2_input, satellites
            self.update()

    def set_pressed(self, pressed):
        pressed = {key for key in pressed if key.startswith("di2_")}
        if pressed != self.pressed:
            self.pressed = pressed
            self.update()

    def markers(self):
        if self.input != "buttons":
            return ()
        switches = ("hood", "outer", "inner") + (("sat",) if self.satellites else ())
        return tuple((side, switch) for side in ("left", "right") for switch in switches)

    @staticmethod
    def place(side, point):
        mirror = -1 if side == "left" else 1
        return QPointF(CENTRES[side] + mirror * point.x(), point.y())

    def paintEvent(self, event):
        scale = min(self.width() / WIDTH, self.height() / HEIGHT)
        if scale <= 0:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate((self.width() - WIDTH * scale) / 2, (self.height() - HEIGHT * scale) / 2)
        painter.scale(scale, scale)
        ink, surface = QColor(color("muted")), QColor(color("surface"))
        stroke = QPen(ink, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        # The bar first, so the hoods sit on top of it.
        painter.setPen(stroke)
        painter.setBrush(surface)
        painter.drawRoundedRect(QRectF(CENTRES["left"] - 40, BAR_TOP, CENTRES["right"] - CENTRES["left"] + 80,
                                       BAR_BOTTOM - BAR_TOP), 6, 6)
        for side in ("left", "right"):
            painter.save()
            painter.translate(CENTRES[side], 0)
            painter.scale(-1 if side == "left" else 1, 1)
            painter.setPen(stroke)
            painter.setBrush(surface)
            for path in paddle_paths()[::-1]:
                painter.drawPath(path)
            painter.drawPath(blade_path())
            painter.drawPath(hood_path())
            painter.restore()
        font = QFont(self.font())
        font.setPixelSize(10)
        font.setBold(True)
        painter.setFont(font)
        for side, switch in self.markers():
            key = f"di2_{side}_{switch}"
            point = self.place(side, MARKERS[switch])
            box = QRectF(point.x() - 12, point.y() - 8, 24, 16)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(color("accent") if key in self.pressed else DI2_INK))
            painter.drawRoundedRect(box, 6, 6)
            painter.setPen(QColor("#ffffff"))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, tr(DI2_BADGES[key]))
