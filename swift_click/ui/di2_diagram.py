"""Vector drawing of a pair of Di2 dual-control levers, rendered from resources/assets/di2-levers.svg.

The artwork is our own flat drawing, modelled on the general shape of road dual-control levers; it
contains no manufacturer artwork. Each switch is an element whose id is "<side>-<switch>" (for
example "right-outer"), so the widget can highlight it and anchor its badge. The master file is
painted in the light palette; other palettes are applied by swapping colours when it is rendered.
"""
import re
from functools import lru_cache

from PySide6.QtCore import QByteArray, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QSizePolicy, QWidget

from swift_click.core.i18n import tr
from swift_click.core.paths import resource
from swift_click.core.settings import DI2_SIDES, DI2_SWITCHES
from swift_click.ui.theme import color, current_mode

# Short badges shared by the drawing and the assignment cards (translated).
DI2_BADGES = {"di2_left_outer": "L1", "di2_left_inner": "L2", "di2_left_hood": "LH", "di2_left_sat": "LS",
              "di2_right_outer": "R1", "di2_right_inner": "R2", "di2_right_hood": "RH", "di2_right_sat": "RS",
              "di2_ch1": "Ch1", "di2_ch2": "Ch2", "di2_ch3": "Ch3", "di2_ch4": "Ch4"}
DI2_INK = "#253246"
BADGE_DARK = "#60708f"  # lighter badge so it reads on the dark canvas
SVG_NAME = "di2-levers.svg"
VIEW_X = 60  # left edge of the SVG viewBox; the levers are mirrored around x = 260
WIDTH, HEIGHT = 400, 420  # size of the SVG viewBox
# Colours used by the master file, by role (this is the light palette).
MASTER = {"line": "#15181c", "rubber": "#2e3238", "body": "#3a3f47", "cap": "#33383f", "button": "#6b727d",
          "blade": "#4a5059", "sheen": "#7b828d", "paddle": "#262a2f", "paddle_back": "#1f2226",
          "grip": "#555c68", "satellite": "#6a727e", "pin": "#8a919c", "texture": "#4d545e"}
DARK = {"line": "#8f98a6", "rubber": "#454b55", "body": "#4f5661", "cap": "#4a505b", "button": "#98a0ad",
        "blade": "#6a717d", "sheen": "#b3bac5", "paddle": "#3a3f48", "paddle_back": "#30353c",
        "grip": "#7a8290", "satellite": "#8d95a2", "pin": "#b3bac5", "texture": "#6e7683"}
PALETTES = {"light": MASTER, "dark": DARK}
# Badge position of each switch, in a right lever's local space (the lever group starts at 312, 12).
MIDDLE = 260
LEVER_ORIGIN = QPointF(312, 12)
BADGES = {"hood": QPointF(-26, 26), "outer": QPointF(116, 300), "inner": QPointF(-16, 330), "sat": QPointF(-22, 100)}
_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


def svg_text():
    return (resource("assets", SVG_NAME)).read_text(encoding="utf-8")


def themed_svg(palette=MASTER, pressed=(), highlight="#2563eb", satellites=False, source=None):
    """The drawing with its colours swapped to palette, the pressed switches highlighted
    and the satellite switches left out unless wanted. pressed holds ids such as "right-outer"."""
    text = source if source is not None else svg_text()
    if not satellites:
        text = re.sub(r'\s*<g id="(?:left|right)-satgroup".*?</g>', "", text, flags=re.S)
    swap = {MASTER[role].lower(): palette[role] for role in MASTER}
    text = _COLOR.sub(lambda match: swap.get(match.group(0).lower(), match.group(0)), text)
    for zone in pressed:
        text = re.sub(r'(<[^>]*\bid="%s"[^>]*?\bfill=")#[0-9a-fA-F]{6}' % re.escape(zone),
                      lambda match: match.group(1) + highlight, text)
    return text


@lru_cache(maxsize=32)
def renderer(mode, pressed, satellites, highlight):
    return QSvgRenderer(QByteArray(themed_svg(PALETTES[mode], pressed, highlight, satellites).encode("utf-8")))


def zone_id(side, switch):
    return f"{side}-{switch}"


def zone_center(svg, side, switch):
    """Centre of a switch in the drawing's coordinates. Qt reports element bounds without the lever
    group's own transform, so it is applied here (right: shifted; left: mirrored around the middle)."""
    middle = svg.boundsOnElement(zone_id(side, switch)).center()
    x = LEVER_ORIGIN.x() + middle.x()
    return QPointF(2 * MIDDLE - x if side == "left" else x, LEVER_ORIGIN.y() + middle.y())


class Di2Image(QWidget):
    def __init__(self):
        super().__init__()
        self.input = "buttons"
        self.satellites = False
        self.pressed = set()
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self.setAccessibleName(tr("Shimano Di2 levers"))

    def sizeHint(self):
        return QSize(WIDTH * 2 // 3, HEIGHT * 2 // 3)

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

    @staticmethod
    def badge_point(side, switch):
        """Where a switch's badge sits in the drawing's own coordinates."""
        local = BADGES[switch]
        x = LEVER_ORIGIN.x() + local.x()
        return QPointF(2 * MIDDLE - x if side == "left" else x, LEVER_ORIGIN.y() + local.y())

    def paintEvent(self, event):
        scale = min(self.width() / WIDTH, self.height() / HEIGHT)
        if scale <= 0:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        origin = QPointF((self.width() - WIDTH * scale) / 2, (self.height() - HEIGHT * scale) / 2)
        target = QRectF(origin.x(), origin.y(), WIDTH * scale, HEIGHT * scale)
        pressed = tuple(sorted(key[4:].replace("_", "-", 1) for key in self.pressed
                               if key.startswith("di2_") and key[4:].split("_")[0] in DI2_SIDES))
        svg = renderer(current_mode(), pressed, self.satellites, color("accent"))
        svg.render(painter, target)
        font = QFont(self.font())
        font.setPixelSize(11)
        font.setBold(True)
        painter.setFont(font)
        view = QPointF(VIEW_X, 0)
        for side, switch in self.markers():
            key = f"di2_{side}_{switch}"
            anchor = origin + (zone_center(svg, side, switch) - view) * scale
            point = origin + (self.badge_point(side, switch) - view) * scale
            active = key in self.pressed
            fill = QColor(color("accent") if active else BADGE_DARK if current_mode() == "dark" else DI2_INK)
            painter.setPen(QPen(fill, 1.4))
            painter.drawLine(anchor, point)
            painter.setBrush(fill)
            painter.setPen(QPen(QColor("#ffffff"), 1.2))
            painter.drawEllipse(anchor, 3, 3)
            box = QRectF(point.x() - 14, point.y() - 9, 28, 18)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(box, 7, 7)
            painter.setPen(QColor("#ffffff") if active or current_mode() == "light" else QColor("#ffffff"))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, tr(DI2_BADGES[key]))
