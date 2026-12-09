"""Picture of a pair of Di2 dual-control levers, with a badge on each switch.

The picture is a line drawing (resources/assets/di2-levers.png, and a dark-theme copy); the blue
parts are the switches. Each switch has a zone and a badge position, given as fractions of the
picture's width and height, so the widget can highlight a pressed switch and anchor its badge.
"""
from functools import lru_cache

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget

from swift_click.core.i18n import tr
from swift_click.core.paths import resource
from swift_click.core.settings import DI2_SIDES, DI2_SWITCHES
from swift_click.ui.theme import color, current_mode

# Short badges shared by the picture and the assignment cards (translated).
DI2_BADGES = {"di2_left_outer": "L1", "di2_left_inner": "L2", "di2_left_hood": "LH", "di2_left_sat": "LS",
              "di2_right_outer": "R1", "di2_right_inner": "R2", "di2_right_hood": "RH", "di2_right_sat": "RS",
              "di2_ch1": "Ch1", "di2_ch2": "Ch2", "di2_ch3": "Ch3", "di2_ch4": "Ch4"}
DI2_INK = "#253246"
BADGE_DARK = "#60708f"  # lighter badge so it reads on the dark canvas
IMAGES = {"light": "di2-levers.png", "dark": "di2-levers-dark.png"}
# The picture's proportions (the files are 820 x 463 pixels).
WIDTH, HEIGHT = 1081, 610
# Zone of each switch, then where its badge sits, in a 1081 x 610 grid laid on the picture.
ZONES = {("left", "hood"): (305, 12, 399, 69), ("right", "hood"): (686, 12, 779, 70),
         ("left", "outer"): (241, 297, 296, 415), ("right", "outer"): (787, 298, 840, 415),
         ("left", "inner"): (241, 413, 285, 510), ("right", "inner"): (796, 416, 840, 510),
         # Satellite switches are not drawn: their badge points at the top of the bar.
         ("left", "sat"): (82, 152, 108, 178), ("right", "sat"): (973, 152, 999, 178)}
BADGES = {("left", "hood"): (240, 30), ("right", "hood"): (841, 30),
          ("left", "outer"): (190, 330), ("right", "outer"): (891, 330),
          ("left", "inner"): (190, 470), ("right", "inner"): (891, 470),
          ("left", "sat"): (40, 100), ("right", "sat"): (1041, 100)}
# Room around the picture so the outer badges are never cut.
PADDING = QPointF(16, 10)
# The empty middle between the two levers, left out so the levers are drawn larger.
GAP = (452, 629)
SHOWN = WIDTH - (GAP[1] - GAP[0])


@lru_cache(maxsize=4)
def picture(mode):
    return QPixmap(str(resource("assets", IMAGES.get(mode, IMAGES["light"]))))


def fitted(rect):
    """The levers' rectangle (middle gap left out) centred in rect, and its scale."""
    inner = QRectF(rect).adjusted(PADDING.x(), PADDING.y(), -PADDING.x(), -PADDING.y())
    scale = max(0., min(inner.width() / SHOWN, inner.height() / HEIGHT))
    target = QRectF(0, 0, SHOWN * scale, HEIGHT * scale)
    target.moveCenter(inner.center())
    return target, scale


def shown_x(x):
    """Where a point of the full picture lands once the middle gap is left out."""
    return x if x <= GAP[0] else x - (GAP[1] - GAP[0])


@lru_cache(maxsize=48)
def reduced(mode, left, right, width, height):
    """Part of the drawing (x from left to right, in grid units) reduced to width x height pixels.

    Painting the full picture straight into a small rectangle samples it coarsely and the thin
    lines break up; an area-averaged reduction keeps them smooth at any size."""
    image = picture(mode).toImage().convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    ratio = image.width() / WIDTH
    part = image.copy(QRect(round(left * ratio), 0, round((right - left) * ratio), image.height()))
    return QPixmap.fromImage(part.scaled(width, height, Qt.AspectRatioMode.IgnoreAspectRatio,
                                         Qt.TransformationMode.SmoothTransformation))


def draw_part(painter, target, left, right):
    """Draw part of the drawing into target at the screen's real pixel density."""
    density = painter.device().devicePixelRatioF() if painter.device() is not None else 1.
    width, height = max(1, round(target.width() * density)), max(1, round(target.height() * density))
    pixmap = reduced(current_mode(), left, right, width, height)
    painter.drawPixmap(target, pixmap, QRectF(pixmap.rect()))


def paint_picture(painter, rect, opacity=1.):
    """Both levers fitted into rect, without the empty middle."""
    target, scale = fitted(rect)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setOpacity(opacity)
    for start, end in ((0, GAP[0]), (GAP[1], WIDTH)):
        draw_part(painter, QRectF(target.left() + shown_x(start) * scale, target.top(),
                                  (end - start) * scale, HEIGHT * scale), start, end)
    painter.restore()


def zone_rect(side, switch):
    left, top, right, bottom = ZONES[side, switch]
    return QRectF(left, top, right - left, bottom - top)


def zone_center(side, switch):
    return zone_rect(side, switch).center()


class Di2Image(QWidget):
    def __init__(self):
        super().__init__()
        self.input = "buttons"
        self.satellites = False
        self.pressed = set()
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self.setAccessibleName(tr("Shimano Di2 levers"))

    def sizeHint(self):
        return QSize(380, 230)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return round((width - 2 * PADDING.x()) * HEIGHT / SHOWN + 2 * PADDING.y())

    def resizeEvent(self, event):
        # A grid ignores height-for-width: ask for the height the width allows.
        super().resizeEvent(event)
        wanted = min(self.heightForWidth(self.width()), self.maximumHeight())
        if self.minimumHeight() != wanted:
            self.setMinimumHeight(wanted)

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
        switches = tuple(s for s in DI2_SWITCHES if s != "sat" or self.satellites)
        return tuple((side, switch) for side in DI2_SIDES for switch in switches)

    def paintEvent(self, event):
        target, scale = fitted(self.rect())
        if scale <= 0:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_picture(painter, QRectF(self.rect()))

        def place(point):
            return QPointF(target.left() + shown_x(point[0]) * scale, target.top() + point[1] * scale)

        font = QFont(self.font())
        font.setPixelSize(11)
        font.setBold(True)
        painter.setFont(font)
        accent = QColor(color("accent"))
        for side, switch in self.markers():
            key = f"di2_{side}_{switch}"
            active = key in self.pressed
            zone = zone_rect(side, switch)
            if active:
                halo = QRectF(place((zone.left(), zone.top())), place((zone.right(), zone.bottom())))
                glow = QColor(accent)
                glow.setAlpha(90)
                painter.setPen(QPen(accent, 2))
                painter.setBrush(glow)
                painter.drawRoundedRect(halo.adjusted(-4, -4, 4, 4), 8, 8)
            anchor = place((zone.center().x(), zone.center().y()))
            point = place(BADGES[side, switch])
            fill = accent if active else QColor(BADGE_DARK if current_mode() == "dark" else DI2_INK)
            painter.setPen(QPen(fill, 1.4))
            painter.drawLine(anchor, point)
            painter.setBrush(fill)
            painter.setPen(QPen(QColor("#ffffff"), 1.2))
            painter.drawEllipse(anchor, 3, 3)
            box = QRectF(point.x() - 14, point.y() - 9, 28, 18)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(box, 7, 7)
            painter.setPen(QColor("#ffffff"))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, tr(DI2_BADGES[key]))
        painter.end()
