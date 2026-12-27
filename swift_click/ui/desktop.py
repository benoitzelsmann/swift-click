"""Qt views: the controller, riding app and button pages, and the shell around them."""

import copy
import re

from PySide6.QtCore import (
    QRectF,
    QTimer,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QFontInfo, QFontMetrics, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from swift_click.core.i18n import apply_widgets, language, tr
from swift_click.core.paths import resource
from swift_click.core.settings import ACTIONS, ASSIGNABLE, GESTURE_NAMES, GESTURES, OBC_ACTIONS, REPEATABLE, action_id, active_keys
from swift_click.ui.controls import FoldingButton, GestureCheck, KeyboardButton, SelectionList, ToggleSwitch
from swift_click.ui.icons import action_icon, icon

# Actions that only exist in MyWhoosh: screen reading and clicks in its own window.
from swift_click.core.riding_app import MYWHOOSH, ONLY  # noqa: E402

# MyWhoosh's own buttons; Switch to Navigation sits with the configurations.
MYWHOOSH_ONLY = tuple(a for a in ONLY[MYWHOOSH] if not a.startswith("profile_"))
ACTION_GROUPS = {
    # Everything the bike app does, named after the app in use (MyWhoosh or TPV): its
    # OpenBikeControl buttons, and MyWhoosh's junctions and ERG intensity when it is the app.
    "Riding app": ("shift_up", "shift_down", "whoosh_left", "whoosh_right", *MYWHOOSH_ONLY, *OBC_ACTIONS),
    "Media": ("volume_down", "volume_up", "volume_mute", "media_previous", "media_play_pause", "media_next", "seek_back", "seek_forward"),
    "Mouse": ("mouse_click", "mouse_position"),
    "Routines": ("routine",),
    "Keyboard": ("key_shortcut",),
    "Capture": ("capture_screenshot", "capture_record", "capture_replay"),
    "Configuration": ("profile_next", "profile_navigation", "profile_go"),
}
# The riding app's actions behind tabs, in the order the tiles are placed.
RIDING_THEMES = {
    "Riding": ("shift_up", "shift_down", "whoosh_left", "whoosh_right", "obc_brake", "obc_cruise",
               "obc_power_up_1", "obc_power_up_2", "obc_power_up_3"),
    "Directions": ("junction_left", "junction_straight", "junction_right", "junction_next", "obc_u_turn"),
    "Workout": ("intensity_down", "intensity_up", "obc_difficulty_down", "obc_difficulty_up",
                "obc_previous_interval", "obc_skip_interval", "obc_pause", "obc_resume", "free_ride"),
    "Navigation": ("menu_up", "menu_down", "menu_left", "menu_right", "menu_select", "menu_back"),
    "Display": ("obc_camera", "obc_hud", "obc_map"),
}
SHORT_LIST = 6

COLORS = {
    "y": "#00a8df",
    "z": "#ff7048",
    "a": "#8cc454",
    "b": "#f64098",
    "plus": "#253246",
    "minus": "#253246",
}
from swift_click.core.settings import DI2_BUTTON_KEYS, DI2_CHANNEL_KEYS, DI2_KEYS  # noqa: E402
from swift_click.ui.di2_diagram import DI2_BADGES, DI2_INK, Di2Image  # noqa: E402

COLORS.update({key: DI2_INK for key in DI2_KEYS})
CONTROLLER_PHOTOS = {"click_v2_right": ("click-right.png", "Right-hand Zwift Click V2 controller"),
                     "click_v1": ("click-v1.png", "Zwift Click V1 controller")}
# Around the picture: (row, first column, last column) of each card in the 6-column grid under the
# header row, and the column weights that leave the picture a narrow middle.
AROUND_PLACES = {
    "click_v2_right": {"y": (1, 1, 4), "z": (2, 0, 1), "a": (2, 4, 5), "b": (3, 0, 2), "plus": (3, 3, 5)},
    "click_v1": {"plus": (1, 1, 4), "minus": (3, 1, 4)},
    "di2": {"di2_left_hood": (1, 0, 1), "di2_left_outer": (2, 0, 1), "di2_left_inner": (3, 0, 1),
            "di2_right_hood": (1, 4, 5), "di2_right_outer": (2, 4, 5), "di2_right_inner": (3, 4, 5),
            "di2_ch1": (1, 0, 1), "di2_ch2": (2, 0, 1), "di2_ch3": (1, 4, 5), "di2_ch4": (2, 4, 5)}}
AROUND_STRETCH = {"click_v2_right": (4, 3, 3, 3, 3, 4), "click_v1": (4, 3, 3, 3, 3, 4), "di2": (5, 5, 6, 6, 5, 5)}
# Every card has the same width, within these bounds, and leans towards the picture.
CARD_WIDTH = (200, 340)
# Narrower than this, a card being managed has no room for a name beside its check and caption.
MANAGE_BESIDE = 290
# The narrowest the Di2 levers are drawn beside their cards.
DI2_PICTURE_MIN = 180
MODEL_TITLES = {"click_v2_right": "Zwift Click V2 · Right", "click_v1": "Zwift Click V1"}


def key_name(key):
    if key in DI2_BADGES:
        return tr(DI2_BADGES[key])
    return {"plus": "+", "minus": "−"}.get(key, key.upper())
from swift_click.ui.theme import color, stylesheet

STYLE = stylesheet("light")

# Inside a group the context is already given, so tiles keep short names and clear symbols.
PICKER_TEXT = {"whoosh_left": "Move left", "whoosh_right": "Move right", "obc_hud": "HUD", "obc_map": "Map",
               "junction_left": "Left turn", "junction_straight": "Straight on", "junction_right": "Right turn",
               "junction_next": "Next direction",
               "intensity_down": "Intensity −", "intensity_up": "Intensity +"}
PICKER_SYMBOLS = {"shift_up": "chevron_up", "shift_down": "chevron_down",
                  "whoosh_left": "arrow_left", "whoosh_right": "arrow_right",
                  "junction_left": "turn_left", "junction_straight": "arrow_up", "junction_right": "turn_right",
                  "junction_next": "refresh",
                  "menu_up": "arrow_up", "menu_down": "arrow_down", "menu_left": "arrow_left", "menu_right": "arrow_right",
                  "menu_select": "check", "menu_back": "close",
                  "intensity_down": "minus", "intensity_up": "plus",
                  "obc_brake": "stop", "obc_pause": "media_play_pause", "obc_resume": "play",
                  "obc_skip_interval": "media_next", "obc_previous_interval": "media_previous",
                  "obc_difficulty_up": "plus", "obc_difficulty_down": "minus",
                  "obc_u_turn": "replay", "obc_camera": "eye", "obc_hud": "sliders", "obc_map": "target",
                  "obc_power_up_1": "sparkle", "obc_power_up_2": "sparkle", "obc_power_up_3": "sparkle",
                  "obc_cruise": "clock", "free_ride": "bike"}


def action_text(ident, picker=False):
    """An action's English name, as the riding app in use calls it (translated at display)."""
    from swift_click.core import riding_app
    return riding_app.label(ident, PICKER_TEXT.get(ident, ACTIONS[ident][1]) if picker else ACTIONS[ident][1])


GESTURE_MARKS = {"short": "", "double": "×2", "long": "Long", "hold": "Hold"}


def profile_go_text(config, binding):
    """Go to configuration, named after the configuration it goes to."""
    from swift_click.core import profiles
    target = config["profiles"].get(binding["profile_id"])
    if target is None:
        return tr("Choose a configuration")
    return tr("Go to {name}").format(name=profiles.shown_name(target))


def picker_icon(action):
    return icon(PICKER_SYMBOLS[action], role="accent") if action in PICKER_SYMBOLS else action_icon(action)


def badge_text(key, gesture):
    return key_name(key) + (" " + tr(GESTURE_MARKS[gesture]) if GESTURE_MARKS[gesture] else "")


class UsageBadges(QWidget):
    """Coloured key badges on the right of an action tile: which presses already use it."""
    def __init__(self, button):
        super().__init__(button)
        self.button = button
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.summary = ""
        self.badges = []
        self.hide()
        button.installEventFilter(self)

    def text(self):
        return self.summary

    def set_uses(self, uses, summary):
        self.summary = summary if uses else ""
        # Every use gets a badge; place() keeps as many as leave the label readable.
        self.all_badges = [({"a": "#5f9a2e"}.get(key, COLORS[key]), badge_text(key, gesture)) for key, gesture in uses]
        self.key_badge = [(fill, key_name(uses[0][0])) for fill, _ in self.all_badges[:1]]
        self.button.setToolTip(self.summary)
        self.button.setProperty("i18nUserTooltip", True)
        self.button.setAccessibleDescription(self.summary)
        self.setVisible(bool(uses))
        self.padding = None
        self.place()
        self.update()

    def badge_font(self):
        font = QFont(self.font())
        font.setPixelSize(11)
        font.setBold(True)
        return font

    def fitted(self, room):
        """The badges that fit in room pixels: the first uses, then +N for the others."""
        metrics = QFontMetrics(self.badge_font())
        def width(badges):
            return sum(metrics.horizontalAdvance(text) + 16 for _, text in badges) + 4 * max(0, len(badges) - 1)
        total = len(self.all_badges)
        for shown in range(min(3, total), -1, -1):
            badges = self.all_badges[:shown] + ([(None, f"+{total - shown}")] if total > shown else [])
            if shown == 0 and total == 1:
                badges = self.key_badge  # "+1" alone says nothing: a single use keeps its key.
            if width(badges) <= room or shown == 0:
                return badges, width(badges)
        return [], 0

    def place(self):
        if not getattr(self, "all_badges", None):
            self.badges = []
            self.resize(1, 20)
            padding = ""
        else:
            # Room left once the icon and the label are drawn: padding 12, icon 18, gaps 8 and 18, margin 10, and 12 to spare.
            bold = QFont(self.button.font())
            bold.setWeight(QFont.Weight.DemiBold)
            text = QFontMetrics(bold).horizontalAdvance(self.button.text())
            room = self.button.width() - 12 - self.button.iconSize().width() - 8 - text - 18 - 10 - 12
            self.badges, width = self.fitted(room)
            self.resize(max(1, width), 20)
            # Keep the label clear of the badges.
            padding = f"padding-right:{width + 18}px"
        self.move(self.button.width() - self.width() - 10, (self.button.height() - self.height()) // 2)
        if padding != getattr(self, "padding", None):
            self.padding = padding
            self.button.setStyleSheet(padding)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(self.badge_font())
        metrics = painter.fontMetrics()
        x = 0
        for fill, text in self.badges:
            width = metrics.horizontalAdvance(text) + 16
            rect = QRectF(x, 0, width, 20)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(fill or color("subtle")))
            painter.drawRoundedRect(rect, 10, 10)
            painter.setPen(QColor("white") if fill else QColor(color("muted")))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
            x += width + 4
        painter.end()

    def eventFilter(self, watched, event):
        if event.type() == event.Type.Resize:
            self.place()
        return False


def label(text, name=None, size=None):
    widget = QLabel(text)
    if name:
        widget.setObjectName(name)
    if size:
        widget.setStyleSheet(f"font-size:{size}px;font-weight:600")
    widget.setWordWrap(True)
    return widget


BUTTON_ICONS = {
    "Connect": "link", "Disconnect": "unlink", "Edit": "edit", "Delete": "trash", "Remove": "trash",
    "Test": "play", "Show": "eye", "Save": "check", "Save window": "check", "Save directions": "check",
    "Save action": "check", "Done": "check", "Confirm action": "check", "Refresh": "refresh",
    "Refresh networks": "refresh", "Reset": "reset", "Reset timings": "reset", "Restore MyWhoosh link": "reset",
    "Start session": "play", "Stop session": "stop", "Stop": "stop", "Open MyWhoosh": "open", "Source code": "code", "Visit website": "globe", "Join the community": "community", "Buy me a coffee": "coffee",
    "View release": "open", "Download": "open", "What's new": "document", "Third-party licenses": "document", "Check for updates": "update",
    "Send an email": "mail", "Report a problem": "bug", "Suggest an improvement": "idea",
    "Copy technical details": "copy", "Export settings": "export", "Restore settings": "import",
    "Add destination": "plus", "Add a position": "plus", "Create a position": "plus", "New action": "plus",
    "Duplicate": "copy", "Detect": "detect", "Choose a window": "window", "Choose a position": "position",
    "Capture position": "target", "Manage presses": "sliders", "Manage routines": "routine",
    "Advanced routines": "routine", "Open settings": "settings", "Choose destination": "window",
    "Back": "back", "Action types": "back", "Change folder": "folder", "Open folder": "open",
    "Take a screenshot": "camera", "Start recording": "record", "Copy": "copy",
}
DANGER_BUTTONS = {"Delete", "Remove"}


def decorate(widget, text, primary=False):
    """Give a button its symbol; primary buttons draw it in the accent ink."""
    from swift_click.ui.icons import icon as symbol
    name = BUTTON_ICONS.get(text)
    if name:
        widget.setIcon(symbol(name, role="on_accent" if primary else "muted"))
        widget.setIconSize(QSize(16, 16))
    return widget


def push(text, callback, primary=False, folding=False):
    """A button with its symbol; a folding one keeps only the symbol when the window is narrow."""
    widget = (FoldingButton if folding else KeyboardButton)(text)
    if primary:
        widget.setObjectName("primary")
    elif text in DANGER_BUTTONS:
        widget.setObjectName("danger")
    decorate(widget, text, primary)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.clicked.connect(callback)
    return widget


def card():
    widget = QFrame()
    widget.setObjectName("card")
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(26, 24, 26, 24)
    layout.setSpacing(14)
    return widget, layout


class AssignmentButton(KeyboardButton):
    changed = Signal()

    def __init__(self, caption):
        super().__init__()
        self.setObjectName("assignment")
        self.setProperty("i18nUserText", True)
        self.setProperty("i18nUserAccessible", True)
        self.caption = caption
        self.full_text = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(caption)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_action(self, action):
        self.action = action
        ident = action_id(action)
        # Not self.window(): the card of a controller not in use is in no window yet.
        config = self.editor.window_owner.controller.config
        self.setProperty("i18nUserTooltip", True)
        self.full_text = tr(action_text(ident))
        self.symbol = action_icon(ident)
        self.setIcon(self.symbol)
        self.setIconSize(QSize(16,16))
        if ident == "mouse_position":
            points = config["positions"]
            point = points.get(action["position_id"])
            self.full_text = point["name"] if point else tr("Choose a position")
        if ident == "routine":
            routine = config["routines"].get(action["routine_id"])
            self.full_text = routine["name"] if routine else tr("Choose a routine")
        if ident == "key_shortcut":
            from swift_click.system.keyboard_shortcuts import shortcut_label
            self.full_text = shortcut_label(action)
        if ident == "profile_go":
            self.full_text = profile_go_text(config, action)
        self.setToolTip("")
        self.setAccessibleName(tr(self.caption) + " · " + self.full_text)
        self.render_text()
        editor = getattr(self, "editor", None)
        if editor is not None:
            editor.queue_arrange()

    def wrap(self, room, metrics=None):
        """The words on lines no wider than room, three at most; True when nothing had to be cut."""
        metrics, lines = metrics or self.fontMetrics(), []
        # Widths are rounded down to whole pixels while elidedText counts fractions: a word exactly
        # as wide as the room would be cut, so keep a pixel to spare.
        fits = lambda text: metrics.horizontalAdvance(text) < room
        # "Afficher/masquer" may also break after its slash.
        pieces = [("" if part else " ", text) for word in self.full_text.split(" ")
                  for part, text in enumerate(re.split(r"(?<=\w/)(?=\w)", word))]
        for gap, word in pieces:
            if lines and fits(lines[-1] + gap + word):
                lines[-1] += gap + word
            else:
                lines.append(word)
        if len(lines) > 3:
            lines = lines[:2] + [" ".join(lines[2:])]
        whole = all(fits(line) for line in lines)
        return [metrics.elidedText(line, Qt.TextElideMode.ElideRight, room) for line in lines], whole

    def render_text(self):
        """Words wrapped on up to three lines; a narrow field drops its symbol before cutting a word."""
        symbol = getattr(self, "symbol", None)
        if self.styleSheet():
            self.setStyleSheet("")
        lines, whole = self.wrap(max(0, self.width() - 36))
        # Padding and border take 20 px, the symbol 16 more.
        if not whole and symbol is not None and not symbol.isNull():
            lines, whole = self.wrap(max(0, self.width() - 20))
            symbol = None
        if not whole:
            # A long word, or a wider font than Segoe UI (macOS): a slightly smaller text before a cut one.
            font = QFont(self.font())
            # A size given in pixels may come back in points (macOS): ask what the font really is.
            sizes = range(QFontInfo(font).pixelSize() - 1, 10, -1)
            # Still too long: the same sizes again, closer to the edges (4 px and the border on each side).
            for edges, size, padding in [(20, s, "") for s in sizes] + [(10, s, "padding:3px 4px;") for s in sizes]:
                font.setPixelSize(size)
                lines, whole = self.wrap(max(0, self.width() - edges), QFontMetrics(font))
                if whole:
                    self.setStyleSheet(f"font-size:{size}px;{padding}")
                    break
            else:
                lines, whole = self.wrap(max(0, self.width() - 20))
        if symbol is not None and self.icon().isNull() != symbol.isNull():
            self.setIcon(symbol)
        elif symbol is None and not self.icon().isNull():
            self.setIcon(QIcon())
        text = self.full_text
        self.setText("\n".join(lines))
        # Cut text keeps its whole name in the tooltip.
        self.setToolTip("" if whole else text)
        height = (28, 48, 66)[len(lines) - 1]
        if self.height() != height or self.minimumHeight() != height:
            self.setFixedHeight(height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.render_text()


class PageStack(QStackedWidget):
    """A stack as tall as the page shown. Qt's own one keeps the height a hidden page wants for its
    width, so a picker opened once left the cards stretched apart."""

    def hasHeightForWidth(self):
        return False

    def sizeHint(self):
        page = self.currentWidget()
        hint = page.sizeHint()
        return QSize(hint.width(), max(hint.height(), page.heightForWidth(self.width())))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.updateGeometry()


class ControllerImage(QWidget):
    def __init__(self, source="click-right.png", accessible_name="Right-hand Zwift Click V2 controller"):
        super().__init__()
        self.dim = False
        self.set_source(source, accessible_name)

    def set_source(self, source, accessible_name):
        self.image = QPixmap(str(resource("assets", source)))
        self.setAccessibleName(accessible_name)
        self.update()

    def sizeHint(self):
        return QSize(170, 170)

    def paintEvent(self, event):
        if self.image.isNull():
            return
        size = self.image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        target = QRectF(0, 0, size.width(), size.height())
        target.moveCenter(QRectF(self.rect()).center())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setOpacity(.55 if self.dim else 1.)
        painter.drawPixmap(target, self.image, QRectF(self.image.rect()))


class LeversImage(QWidget):
    """The Di2 levers drawing, for the picture tile and the rail; faded while not connected."""

    def __init__(self):
        super().__init__()
        self.dim = True
        self.setAccessibleName("Shimano Di2 levers")

    def paintEvent(self, event):
        from swift_click.ui.rail import paint_levers
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_levers(painter, QRectF(self.rect()), not self.dim)


def gesture_row(key, kind, rows=1):
    """The grid row of a press in its card, each taking that many; a Di2 card starts with its switch's name."""
    return rows * GESTURES.index(kind) + (1 if key in DI2_KEYS else 0)


class BindingCard(QFrame):
    """A button's card. Pressing it with the mouse acts as pressing that button, to try
    the assigned actions without the controller; its own fields keep their clicks."""
    def __init__(self, key, editor):
        super().__init__()
        self.key, self.editor, self.down = key, editor, False
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.down = True
            self.editor.simulate(self.key, True)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.down:
            self.down = False
            self.editor.simulate(self.key, False)
            event.accept()
        else:
            super().mouseReleaseEvent(event)


class ControllerEditor(QWidget):
    def __init__(self, bindings, window):
        super().__init__()
        self.window_owner = window
        self.pressed = set()
        self.cards = {}
        self.gesture_rows = {}
        self.switch_names = {}
        self.badges = {}
        self.enable_switches = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.settings = PageStack()
        layout.addWidget(self.settings)

        diagram = QWidget()
        self.settings.addWidget(diagram)
        grid = QGridLayout(diagram)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        for column in range(6):
            grid.setColumnStretch(column, 1)
        grid.setRowStretch(1, 1)

        self.photo = ControllerImage()
        self.photo.setMinimumSize(100, 100)
        self.photo.setMaximumSize(190, 190)
        self.photo.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        grid.addWidget(self.photo, 1, 2, 1, 2, Qt.AlignmentFlag.AlignCenter)
        self.di2_image = Di2Image()
        self.di2_image.setMinimumSize(DI2_PICTURE_MIN, 151)
        self.di2_image.setMaximumSize(400, 323)
        self.di2_image.hide()
        grid.addWidget(self.di2_image, 1, 2, 3, 2, Qt.AlignmentFlag.AlignCenter)
        self.grid = grid
        for key in ("y", "z", "a", "b", "minus", "plus") + DI2_KEYS:
            self.binding_card(key, bindings)
        config = window.controller.config
        # Gesture checks appear only while managing presses, to keep the diagram compact.
        self.manage = push("Manage presses", self.toggle_presses)
        self.manage.setCheckable(True)
        grid.addWidget(self.manage, 0, 0, 1, 3, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.restore = KeyboardButton("Reset")
        self.restore.setAccessibleName("Reset button assignments")
        grid.addWidget(self.restore, 0, 3, 1, 3,
                       Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
        self.mode = None
        self.bindings = bindings
        self.apply_view("di2" if config.get("devices") == "di2" else "click",
                        config.get("model", "click_v2_right"), config["di2"]["input"])

        choices, choice_box = card()
        self.choices_frame = choices
        choice_box.setContentsMargins(18, 16, 18, 16)
        choice_box.setSpacing(10)
        # Title and current action on one line; no explanatory grey notes.
        header = QHBoxLayout()
        header.setSpacing(10)
        self.choice_title = label("", size=18)
        self.choice_title.setProperty("i18nUserText", True)
        self.choice_title.setWordWrap(False)
        header.addWidget(self.choice_title)
        header.addStretch()
        from swift_click.ui.controls import ElidedLabel
        self.current_assignment = ElidedLabel()
        self.current_assignment.setObjectName("pill")
        self.current_assignment.setProperty("i18nUserText",True)
        header.addWidget(self.current_assignment, alignment=Qt.AlignmentFlag.AlignVCenter)
        choice_box.addLayout(header)
        self.timing = label("","muted")
        self.timing.hide()
        self.back_to_actions = push("Action types",self.show_actions)
        self.back_to_actions.setObjectName("quiet")
        self.back_to_actions.hide()
        self.pick_pages = QStackedWidget()
        choice_box.addWidget(self.pick_pages)
        categories = QWidget()
        category_grid = QGridLayout(categories)
        category_grid.setContentsMargins(0,0,0,0)
        category_grid.setSpacing(10)
        self.category_buttons = {}
        for index, group in enumerate(ACTION_GROUPS):
            button = push(group,lambda _=False,g=group:self.show_group(g))
            button.setObjectName("category")
            button.setMinimumHeight(62)
            button.setIcon(action_icon({"Riding app": "shift_up", "Media": "media_play_pause",
                                        "Routines": "routine", "Keyboard": "key_shortcut",
                                        "Capture": "capture_screenshot",
                                        "Configuration": "profile_next"}.get(group, "mouse_click")))
            self.category_buttons[group] = button
        self.category_grid = category_grid
        self.pick_pages.addWidget(categories)
        action_page = QWidget()
        actions_box = QVBoxLayout(action_page)
        actions_box.setContentsMargins(0,0,0,0)
        actions_box.setSpacing(14)
        self.group_title = label("",size=16)
        actions_box.addWidget(self.group_title)
        theme_row = QHBoxLayout()
        theme_row.setSpacing(8)
        self.themes = []
        self.theme_buttons = {}
        self.theme_choice = QButtonGroup(self)
        for theme in RIDING_THEMES:
            button = KeyboardButton(theme)
            button.setObjectName("chip")
            button.setProperty("i18nUserText", True)
            button.setCheckable(True)
            button.clicked.connect(lambda _=False, t=theme: self.show_theme(t))
            button.hide()
            self.theme_choice.addButton(button)
            self.theme_buttons[theme] = button
            theme_row.addWidget(button, 1)
        actions_box.addLayout(theme_row)
        self.action_grid = QGridLayout()
        self.action_grid.setHorizontalSpacing(10)
        self.action_grid.setVerticalSpacing(8)
        actions_box.addLayout(self.action_grid)
        self.pick_pages.addWidget(action_page)
        self.options = QButtonGroup(self)
        self.option_cells = {}
        self.usage_labels = {}
        self.rendered_language = None
        self.active_group = None
        for index, action in enumerate(ASSIGNABLE):
            option = KeyboardButton(action_text(action, True))
            option.setObjectName("choice")
            option.setProperty("action", action)
            option.setIcon(picker_icon(action))
            option.setIconSize(QSize(18,18))
            option.setCheckable(True)
            option.setMinimumHeight(34)
            self.options.addButton(option)
            if action == "switch_windows":
                option.hide()
                continue
            if action == "none":
                option.setMinimumHeight(34)
                self.none_option = option
            else:
                # One clean tile per action; tiles already in use carry coloured key badges.
                option.setObjectName("option")
                option.setMinimumHeight(38)
                option.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
                self.usage_labels[action] = UsageBadges(option)
                self.option_cells[action] = option
                option.hide()
        self.options.buttonClicked.connect(self.apply_choice)
        positions_page = QWidget()
        positions_box = QVBoxLayout(positions_page)
        positions_box.setContentsMargins(0,0,0,0)
        positions_box.setSpacing(10)
        self.pick_pages.addWidget(positions_page)
        self.position_hint = label("Choose a saved screen point for this gesture.","muted")
        positions_box.addWidget(self.position_hint)
        self.position_choices = SelectionList()
        self.position_choices.setStyleSheet("QListWidget::item { padding:5px 8px; margin-bottom:2px; font-size:12px; }")
        self.position_choices.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.position_choices.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.position_choices.setMaximumHeight(104)
        self.position_choices.currentItemChanged.connect(self.apply_position)
        positions_box.addWidget(self.position_choices)
        self.add_position = push("Create a position", self.create_position)
        self.add_position.setObjectName("quiet")
        positions_box.addWidget(self.add_position,alignment=Qt.AlignmentFlag.AlignLeft)
        routines_page = QWidget()
        routines_box = QVBoxLayout(routines_page)
        routines_box.setContentsMargins(0,0,0,0)
        self.routine_choices = SelectionList()
        self.routine_choices.setMaximumHeight(125)
        self.routine_choices.currentItemChanged.connect(self.apply_routine)
        routines_box.addWidget(self.routine_choices)
        routines_box.addWidget(push("Manage routines",lambda:show_page(self.window_owner,PAGE_ROUTINES)))
        self.pick_pages.addWidget(routines_page)
        profiles_page = QWidget()
        profiles_box = QVBoxLayout(profiles_page)
        profiles_box.setContentsMargins(0,0,0,0)
        profiles_box.addWidget(label("Choose the configuration this press goes to.","muted"))
        self.profile_choices = SelectionList()
        self.profile_choices.setMaximumHeight(125)
        self.profile_choices.currentItemChanged.connect(self.apply_profile)
        profiles_box.addWidget(self.profile_choices)
        self.pick_pages.addWidget(profiles_page)
        controls = QHBoxLayout()
        controls.addWidget(self.back_to_actions)
        controls.addWidget(push("Cancel",self.end_edit))
        controls.addStretch()
        self.save_button = push("Save",self.save_action,True)
        self.save_button.setProperty("i18nUserTooltip",True)
        self.save_button.setProperty("i18nUserAccessible",True)
        controls.addWidget(self.save_button)
        choice_box.addLayout(controls)
        choice_box.addStretch()
        picker = QWidget()
        picker_layout = QVBoxLayout(picker)
        self.picker_layout = picker_layout
        choices.setMaximumWidth(640)
        # The card takes the width up to its maximum and is centred; it never outgrows the page.
        picker_row = QHBoxLayout()
        picker_row.addStretch(1)
        picker_row.addWidget(choices, 1000, Qt.AlignmentFlag.AlignTop)
        picker_row.addStretch(1)
        picker_layout.addLayout(picker_row)
        picker_layout.addStretch(1)
        self.settings.addWidget(picker)
        self.settings.currentChanged.connect(self.fit_current_page)
        self.fit_current_page(0)

    def enable_gesture(self, key, kind, checked):
        config = copy.deepcopy(self.window_owner.controller.config)
        config["enabled"][key][kind] = checked
        try:
            self.window_owner.controller.save(config)
        except (ValueError,OSError) as exc:
            self.enable_switches[key,kind].setChecked(not checked)
            self.window_owner.show_error(str(exc))
        self.refresh_enabled()

    def toggle_presses(self, checked=None):
        self.managing = self.manage.isChecked() if checked is None else bool(checked)
        self.manage.setChecked(self.managing)
        self.manage.setText("Done" if self.managing else "Manage presses")
        apply_widgets(self.manage)
        self.manage.setIcon(icon("check" if self.managing else "sliders"))
        self.refresh_enabled()

    def refresh_enabled(self):
        managing = getattr(self, "managing", False)
        for (key,kind), (caption, field) in self.gesture_rows.items():
            enabled = self.window_owner.controller.config["enabled"][key][kind]
            toggle = self.enable_switches[key,kind]
            toggle.setChecked(enabled)
            toggle.setVisible(managing)
            # Outside management, disabled presses disappear; while managing, their row stays to re-enable it.
            # A single press needs no caption: its field gets the room.
            several = sum(self.window_owner.controller.config["enabled"][key].values()) > 1
            caption.setVisible(managing or (enabled and several))
            caption.setEnabled(enabled)
            field.setVisible(enabled)
        self.place_fields()

    def place_fields(self):
        """While managing, checks and captions take the room of the names: in a card too narrow for
        all three, each name goes on its own line below, and a Di2 switch's name starts at the left."""
        managing = getattr(self, "managing", False)
        below = managing and getattr(self, "card_width", CARD_WIDTH[0]) < MANAGE_BESIDE
        if getattr(self, "fields_placed", (False, False)) == (managing, below):
            return
        self.fields_placed = (managing, below)
        # A second row for each press only when a name goes there: empty ones still leave their spacing.
        rows = 2 if below else 1
        for (key, kind), (caption, field) in self.gesture_rows.items():
            grid = self.cards[key].layout()
            row = gesture_row(key, kind, rows)
            toggle = self.enable_switches[key, kind]
            for widget in (toggle, caption, field):
                grid.removeWidget(widget)
            grid.addWidget(toggle, row, 1)
            grid.addWidget(caption, row, 2)
            grid.addWidget(field, *((row + 1, 1, 1, 3) if below else (row, 3)))
        for key, badge in self.badges.items():
            grid = self.cards[key].layout()
            grid.removeWidget(badge)
            grid.addWidget(badge, 0, 0, gesture_row(key, GESTURES[-1], rows) + rows, 1, Qt.AlignmentFlag.AlignVCenter)
        for key, switch in self.switch_names.items():
            grid = self.cards[key].layout()
            grid.removeWidget(switch)
            grid.addWidget(switch, *((0, 1, 1, 3) if managing else (0, 3)))

    def edit_action(self, field):
        self.field = field
        self.pending = copy.deepcopy(field.action)
        self.choice_title.setText(tr(field.caption))
        rules = {"short":"On release. With Double enabled, waits up to 300 ms.",
                 "double":"Two presses shorter than 650 ms; second starts within 300 ms.",
                 "long":"On release after 650 ms, before continuous hold starts.",
                 "hold":"Starts at 1.5 s. Volume repeats every 150 ms; video every 400 ms; steering and brake stay down."}
        self.timing.setText(rules[field.gesture])
        self.refresh_usage()
        self.show_actions()
        self.save_button.setEnabled(True)
        self.settings.setCurrentIndex(1)
        # While an action is chosen, only the picker shows: configurations and tabs step aside.
        self.window_owner.profile_bar.hide()
        self.window_owner.buttons_device.hide()

    def picker_width(self, wanted):
        """The picker's minimum width, never more than the page can show."""
        self.picker_wanted = wanted
        return min(wanted, self.picker_room())

    def picker_room(self):
        """What the picker card can take: the page's width, less the picker's own margins."""
        margins = self.picker_layout.contentsMargins()
        return max(360, self.available_width() - margins.left() - margins.right())

    def picker_inside(self):
        """The width left for the tiles inside the picker card."""
        margins = self.choices_frame.layout().contentsMargins()
        return min(640, self.picker_room()) - margins.left() - margins.right()

    def show_actions(self):
        self.choices_frame.setMinimumWidth(self.picker_width(540))
        self.choices_frame.setMaximumWidth(640)
        for option in self.options.buttons():
            option.setChecked(self.pending is not None and option.property("action") == action_id(self.pending))
        for group, button in self.category_buttons.items():
            button.setEnabled(bool(self.group_actions(group)))
        self.place_categories()
        self.pick_pages.setCurrentIndex(0)
        self.back_to_actions.hide()
        self.update_pending()
        self.fit_stage()

    def visible_groups(self):
        return list(ACTION_GROUPS)

    @staticmethod
    def group_name(group):
        """The riding app category carries the app's own name: MyWhoosh or TPV."""
        from swift_click.core import riding_app
        return riding_app.name() if group == "Riding app" else group

    def place_categories(self):
        """Two columns of categories; None fills the last free cell, or a row of its own."""
        groups = self.visible_groups()
        from swift_click.ui.icons import app_logo
        for group, button in self.category_buttons.items():
            self.category_grid.removeWidget(button)
            button.setVisible(group in groups)
            if group == "Riding app":
                # Named and drawn after the app chosen, which may have changed since.
                button.setText(tr(self.group_name(group)))
                button.setIcon(app_logo())
        self.category_grid.removeWidget(self.none_option)
        for index, group in enumerate(groups):
            self.category_grid.addWidget(self.category_buttons[group], index // 2, index % 2)
        if len(groups) % 2:
            self.category_grid.addWidget(self.none_option, len(groups) // 2, 1)
        else:
            self.category_grid.addWidget(self.none_option, len(groups) // 2, 0, 1, 2)

    def group_actions(self, group):
        from swift_click.core import riding_app
        from swift_click.ui.app_link import offered
        hold = self.field.gesture == "hold"
        current = action_id(self.pending) if self.pending is not None else None
        app = riding_app.current()
        # An action already chosen stays visible even when the app no longer takes it.
        return [a for a in ACTION_GROUPS[group] if (not hold or a in REPEATABLE)
                and (riding_app.supports(app, a) or a == current)
                and (a == current or self.menus_usable(a))
                and (offered(self.window_owner, a) or a == current or self.uses(a))]

    def menus_usable(self, action):
        """Menu actions need a system where MyWhoosh's menus are read; Navigation also needs a Click."""
        from swift_click.core import riding_app
        from swift_click.core.settings import uses_click
        if action == "profile_navigation":
            return riding_app.MENUS and uses_click(self.window_owner.controller.config)
        return riding_app.MENUS or not action.startswith("menu_")

    def show_group(self, group):
        self.active_group = group
        if group == "Routines":
            # Routines has a single action: go straight to choosing the routine.
            self.show_routines()
            return
        if group == "Keyboard":
            self.record_shortcut()
            return
        self.choices_frame.setMinimumWidth(self.picker_width(620 if group in ("Media", "Riding app") else 540))
        self.choices_frame.setMaximumWidth(640)
        self.refresh_usage()
        self.group_title.setText(tr(self.group_name(group)))
        for cell in self.option_cells.values():
            self.action_grid.removeWidget(cell)
            cell.hide()
        allowed = self.group_actions(group)
        self.themes = self.group_themes(allowed) if group == "Riding app" else []
        for column in range(6):
            self.action_grid.setColumnStretch(column, 1 if self.themes else 0)
        from swift_click.core.i18n import apply_widgets
        for action in allowed:
            cell = self.option_cells[action]
            # Incyclist calls difficulty "intensity": the tile follows the app chosen.
            if cell.property("i18nSource_text") != action_text(action, True):
                cell.setText(action_text(action, True))
                apply_widgets(cell)
        for button in self.theme_buttons.values():
            button.hide()
        if self.themes:
            for name, _ in self.themes:
                self.theme_buttons[name].setText(tr(self.theme_name(name)))
                self.theme_buttons[name].setVisible(len(self.themes) > 1)
            # Open where the current action is.
            current = action_id(self.pending) if self.pending is not None else None
            self.show_theme(next((name for name, actions in self.themes if current in actions), self.themes[0][0]))
        else:
            # Two tiles to a line, or one when a name would not fit in half the picker.
            half = (self.picker_inside() - self.action_grid.horizontalSpacing()) / 2
            columns = 2 if all(self.option_cells[a].sizeHint().width() <= half for a in allowed) else 1
            for index, action in enumerate(allowed):
                self.action_grid.addWidget(self.option_cells[action], index // columns, index % columns)
                self.option_cells[action].show()
        self.pick_pages.setCurrentIndex(1)
        self.back_to_actions.show()
        self.fit_stage()

    @staticmethod
    def group_themes(allowed):
        """The riding app's actions as [(theme, actions)]. A short list stays whole, and a theme
        with a single action joins the first."""
        themes = [(name, [a for a in actions if a in allowed]) for name, actions in RIDING_THEMES.items()]
        first, others = themes[0], themes[1:]
        if len(allowed) <= SHORT_LIST:
            return [(first[0], [a for _, actions in themes for a in actions])]
        kept = [theme for theme in others if len(theme[1]) > 1]
        return [(first[0], first[1] + [a for _, actions in others if len(actions) == 1 for a in actions]), *kept]

    @staticmethod
    def theme_name(theme):
        """In MyWhoosh every action of a workout is one of its ERG workouts."""
        from swift_click.core import riding_app
        return "ERG" if theme == "Workout" and riding_app.current() == riding_app.MYWHOOSH else theme

    def show_theme(self, theme):
        for cell in self.option_cells.values():
            self.action_grid.removeWidget(cell)
            cell.hide()
        self.theme_buttons[theme].setChecked(True)
        actions = dict(self.themes)[theme]
        # Two to a line on a 6-column grid, so pairs stay together; the three junction ways share one.
        ways = [a for a in actions if a in ("junction_left", "junction_straight", "junction_right")]
        rest = [a for a in actions if a not in ways]
        lines = [(ways, 2)] * bool(ways) + [(rest[i:i + 2], 3) for i in range(0, len(rest), 2)]
        for row, (line, span) in enumerate(lines):
            for column, action in enumerate(line):
                self.action_grid.addWidget(self.option_cells[action], row, column * span, 1, span)
                self.option_cells[action].show()
        self.fit_stage()

    def fit_stage(self):
        page = self.pick_pages.currentWidget()
        if page.layout():
            page.layout().invalidate()
            page.layout().activate()
        self.pick_pages.setFixedHeight(page.sizeHint().height())
        self.choices_frame.updateGeometry()

    def binding_text(self, binding):
        if binding is None:
            return tr("Choose a position")
        if action_id(binding) == "mouse_position":
            point = self.window_owner.controller.config["positions"].get(binding["position_id"])
            return point["name"] if point else tr("Choose a position")
        if action_id(binding) == "routine":
            routine = self.window_owner.controller.config["routines"].get(binding["routine_id"])
            return routine["name"] if routine else tr("Choose a routine")
        if action_id(binding) == "key_shortcut":
            from swift_click.system.keyboard_shortcuts import shortcut_label
            return shortcut_label(binding)
        if action_id(binding) == "profile_go":
            return profile_go_text(self.window_owner.controller.config, binding)
        return tr(action_text(action_id(binding)))

    def uses(self, action, position_id=None, detailed=False):
        found = []
        config = self.window_owner.controller.config
        # Only the buttons the rider has: the others keep their assignments unseen.
        for key in active_keys(config):
            for gesture, binding in config["buttons"][key].items():
                if action_id(binding) != action:
                    continue
                if position_id is not None and binding.get("position_id") != position_id:
                    continue
                found.append((key, gesture) if detailed else
                             key_name(key) + " · " + tr(GESTURE_NAMES[gesture]))
        return found

    def usage_text(self, action, position_id=None):
        uses = self.uses(action,position_id)
        if not uses:
            return tr("Not assigned")
        summary = ", ".join(uses[:2])
        if len(uses) > 2:
            summary += f" (+{len(uses)-2})"
        return tr("Used by {gestures}").format(gestures=summary)

    def refresh_usage(self):
        self.rendered_language = language()
        self.choice_title.setText(tr(self.field.caption))
        self.current_assignment.setFullText(tr("Current action: {action}").format(action=self.binding_text(self.field.action)))
        if self.active_group:
            self.group_title.setText(tr(self.group_name(self.active_group)))
            for theme, button in self.theme_buttons.items():
                button.setText(tr(self.theme_name(theme)))
        for action, used in self.usage_labels.items():
            used.set_uses(self.uses(action, detailed=True), self.usage_text(action))
        from swift_click.ui.icons import app_logo
        for group, button in self.category_buttons.items():
            button.setText(tr(self.group_name(group)))
            if group == "Riding app":
                button.setIcon(app_logo())
        self.update_pending()

    def update_pending(self):
        self.save_button.setEnabled(self.pending is not None)
        self.save_button.setAccessibleName(tr("Save") + " · " + self.binding_text(self.pending))

    def apply_choice(self, option):
        action = option.property("action")
        if action == "mouse_position":
            self.pending = copy.deepcopy(self.field.action) if action_id(self.field.action) == "mouse_position" else None
            self.show_positions()
            return
        if action == "routine":
            self.show_routines()
            return
        if action == "key_shortcut":
            self.record_shortcut()
            return
        if action == "profile_go":
            self.show_profiles()
            return
        self.pending = action
        self.update_pending()

    def show_positions(self):
        self.picker_wanted = None
        self.choices_frame.setMinimumWidth(360)
        self.choices_frame.setMaximumWidth(480)
        signals_blocked = self.position_choices.blockSignals(True)
        self.position_choices.clear()
        for ident, point in self.window_owner.controller.config["positions"].items():
            self.position_choices.addItem(point["name"])
            item = self.position_choices.item(self.position_choices.count()-1)
            item.setText(point["name"] + "\n" + self.usage_text("mouse_position",ident))
            item.setData(Qt.ItemDataRole.UserRole,ident)
            if isinstance(self.pending,dict) and self.pending.get("position_id") == ident:
                self.position_choices.setCurrentItem(item)
        self.position_choices.blockSignals(signals_blocked)
        count = self.position_choices.count()
        self.position_choices.ensurePolished()
        rows = sum(self.position_choices.sizeHintForRow(i) for i in range(min(2,count)))
        self.position_choices.setFixedHeight(max(1,rows+2*self.position_choices.frameWidth()))
        self.position_choices.setVisible(count > 0)
        self.position_hint.setText("Select a saved position." if count else "No saved positions. Create one below.")
        self.position_hint.show()
        self.pick_pages.setCurrentIndex(2)
        self.back_to_actions.show()
        self.add_position.show()
        self.update_pending()
        self.fit_stage()

    def show_routines(self):
        self.routine_choices.blockSignals(True)
        self.routine_choices.clear()
        self.pending = None
        for ident,routine in self.window_owner.controller.config["routines"].items():
            self.routine_choices.addItem(routine["name"])
            item = self.routine_choices.item(self.routine_choices.count()-1)
            item.setData(Qt.ItemDataRole.UserRole,ident)
            if action_id(self.field.action) == "routine" and self.field.action["routine_id"] == ident:
                self.routine_choices.setCurrentItem(item)
                self.pending = copy.deepcopy(self.field.action)
        self.routine_choices.blockSignals(False)
        self.pick_pages.setCurrentIndex(3)
        self.back_to_actions.show()
        self.update_pending()
        self.fit_stage()

    def show_profiles(self):
        """The riding app's configurations, to choose the one this press goes to."""
        from swift_click.core import profiles, riding_app
        self.profile_choices.blockSignals(True)
        self.profile_choices.clear()
        self.pending = None
        config = self.window_owner.controller.config
        for ident, profile in profiles.ordered(config, riding_app.current()):
            self.profile_choices.addItem(profiles.shown_name(profile))
            item = self.profile_choices.item(self.profile_choices.count() - 1)
            item.setData(Qt.ItemDataRole.UserRole, ident)
            if action_id(self.field.action) == "profile_go" and self.field.action["profile_id"] == ident:
                self.profile_choices.setCurrentItem(item)
                self.pending = copy.deepcopy(self.field.action)
        self.profile_choices.blockSignals(False)
        self.pick_pages.setCurrentIndex(4)
        self.back_to_actions.show()
        self.update_pending()
        self.fit_stage()

    def refresh_language(self):
        """The built-in configuration's name in the open list, whose choice is kept."""
        from swift_click.core import profiles
        config = self.window_owner.controller.config
        for row in range(self.profile_choices.count()):
            item = self.profile_choices.item(row)
            profile = config["profiles"].get(item.data(Qt.ItemDataRole.UserRole))
            if profile is not None:
                item.setText(profiles.shown_name(profile))

    def apply_profile(self, item, _previous=None):
        if item:
            self.pending = {"action": "profile_go", "profile_id": item.data(Qt.ItemDataRole.UserRole)}
            self.update_pending()

    def apply_routine(self, item, _previous=None):
        if item:
            self.pending = {"action":"routine","routine_id":item.data(Qt.ItemDataRole.UserRole)}
            self.update_pending()

    def apply_position(self, item, _previous=None):
        if item is not None:
            self.pending = {"action":"mouse_position","position_id":item.data(Qt.ItemDataRole.UserRole)}
            self.update_pending()

    def select_position(self, ident):
        self.pending = {"action":"mouse_position","position_id":ident}
        self.show_positions()

    def record_shortcut(self):
        from swift_click.ui.shortcut_dialog import ask_shortcut
        binding = ask_shortcut(self.window(), self.field.action)
        if binding is not None:
            self.commit(binding)

    def save_action(self):
        if self.pending is not None:
            self.commit(copy.deepcopy(self.pending))

    def create_position(self):
        field = self.field
        self.end_edit()
        show_page(self.window_owner, PAGE_MOUSE)
        self.window_owner.mouse_page.new(binding_field=field)

    def commit(self, binding):
        if action_id(binding).startswith("capture_"):
            from swift_click.ui.capture_settings import confirm_capture_folder
            confirm_capture_folder(self.window_owner)
        previous = copy.deepcopy(self.field.action)
        self.field.set_action(binding)
        if self.window_owner.save_bindings():
            self.end_edit()
        else:
            self.field.set_action(previous)

    def end_edit(self):
        self.pending = None
        self.settings.setCurrentIndex(0)
        owner = self.window_owner
        if hasattr(owner, "profile_bar"):
            owner.profile_bar.reload()
            from swift_click.core.settings import uses_click, uses_di2
            owner.buttons_device.setVisible(uses_click(owner.controller.config) and uses_di2(owner.controller.config))
        field = getattr(self, "field", None)
        if field is not None:
            field.setFocus()


    def binding_card(self, key, bindings):
        frame = BindingCard(key, self)
        frame.setObjectName("binding")
        grid = QGridLayout(frame)
        grid.setContentsMargins(10, 9, 10, 9)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(4)
        # Built from the English badge so a language change translates it (L1 → G1).
        name = DI2_BADGES.get(key) or key_name(key)
        badge = label(name)
        badge.setFixedSize(34 if key in DI2_KEYS else 25, 25)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        from swift_click.ble.di2 import key_label
        if key in DI2_KEYS:
            # The Buttons page has no hover tooltips: the full name goes to assistive tools.
            badge.setAccessibleName(key_label(key))
            frame.setAccessibleName(key_label(key))
        ink = "white" if key in ("plus", "minus") or key in DI2_KEYS else "#101822"
        badge.setStyleSheet(f"background:{COLORS[key]};color:{ink};border-radius:8px;font-weight:700")
        # The badge sits on the left of the card, beside the actions it starts.
        # A Di2 card has a first row for its switch's name; a Click card starts with its actions.
        first = 1 if key in DI2_KEYS else 0
        grid.addWidget(badge, 0, 0, len(GESTURES) + first, 1, Qt.AlignmentFlag.AlignVCenter)
        self.badges[key] = badge
        grid.setColumnMinimumWidth(0, badge.width())
        grid.setHorizontalSpacing(8)
        if key in DI2_KEYS:
            # The Di2 switch's name heads its actions, aligned with them.
            switch = label(key_label(key), "muted")
            switch.setStyleSheet("font-size:12px")
            switch.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            grid.addWidget(switch, 0, 3)
            self.switch_names[key] = switch
        for kind in GESTURES:
            row = gesture_row(key, kind)
            title = GESTURE_NAMES[kind]
            toggle = GestureCheck(f"{name} · {title}")
            toggle.clicked.connect(lambda checked, k=key, g=kind: self.enable_gesture(k, g, checked))
            self.enable_switches[key, kind] = toggle
            grid.addWidget(toggle, row, 1)
            caption = label("Hold" if kind == "hold" else title, "muted")
            caption.setStyleSheet("font-size:12px")
            grid.addWidget(caption, row, 2)
            field = AssignmentButton(f"{name} · {title}")
            field.gesture = kind
            field.editor = self
            field.clicked.connect(lambda checked=False, select=field: self.edit_action(select))
            bindings[key, kind] = field
            field.setMinimumHeight(26)
            grid.addWidget(field, row, 3)
            self.gesture_rows[key,kind] = (caption,field)
        grid.setColumnStretch(3, 1)
        self.cards[key] = frame
        return frame

    def apply_model(self, model):
        self.apply_view(getattr(self, "device", "click"), model, getattr(self, "di2_input", "buttons"))

    def apply_view(self, device, model, di2_input="buttons"):
        """Show the cards of one controller: a Click model, or the Di2 levers or channels."""
        view = (device, model, di2_input)
        if getattr(self, "view", None) == view:
            return
        self.view = view
        self.device, self.model, self.di2_input = view
        from swift_click.core.settings import model_keys
        if device == "di2":
            keys = DI2_CHANNEL_KEYS if di2_input == "dfly" else DI2_BUTTON_KEYS
        else:
            keys = model_keys({"model": model})
        self.keys = keys
        self.arrange(force=True)
        self.di2_image.set_view(di2_input)
        if device != "di2":
            self.photo.set_source(*CONTROLLER_PHOTOS.get(model, CONTROLLER_PHOTOS["click_v2_right"]))

    def fit_current_page(self, index):
        """The stack is as tall and as wide as the page shown, not as the largest one:
        a picker opened once must not keep the diagram wider than the window."""
        for position in range(self.settings.count()):
            page = self.settings.widget(position)
            policy = QSizePolicy.Policy.Preferred if position == index else QSizePolicy.Policy.Ignored
            page.setSizePolicy(policy, policy)
        self.settings.updateGeometry()

    def queue_arrange(self):
        """Lay the cards out again once the assignments in play have settled."""
        if not getattr(self, "arrange_queued", False):
            self.arrange_queued = True
            QTimer.singleShot(0, self.arrange_now)

    def arrange_now(self):
        self.arrange_queued = False
        self.arrange()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()
        self.size_cards()
        # An open picker follows the window: never wider than what the page can show.
        wanted = getattr(self, "picker_wanted", None)
        if wanted and self.settings.currentIndex() == 1:
            self.choices_frame.setMinimumWidth(min(wanted, self.picker_room()))

    def available_width(self):
        """The width the page can really give: a page wider than its scroll area is cut on the right."""
        scroll = self.parentWidget()
        while scroll is not None and not isinstance(scroll, QScrollArea):
            scroll = scroll.parentWidget()
        if scroll is None or scroll.widget() is None:
            return self.width()
        return self.width() - max(0, scroll.widget().width() - scroll.viewport().width())

    def size_cards(self):
        """One width for every card: what is left beside the picture, split between both sides."""
        di2 = getattr(self, "device", "click") == "di2"
        # The room kept for the picture in a narrow window: the cards need it for their badge on the left.
        picture = 190 if di2 else 150
        spacing = self.grid.horizontalSpacing() * 4
        available = self.available_width()
        low, high = CARD_WIDTH
        if di2:
            # A narrow window narrows the cards rather than push the levers out of sight.
            low = max(150, min(low, (available - DI2_PICTURE_MIN - spacing) // 2))
        width = max(low, min(high, (available - picture - spacing) // 2))
        if getattr(self, "card_width", None) != width:
            self.card_width = width
            for frame in self.cards.values():
                frame.setFixedWidth(width)
            self.place_fields()
            # Narrower cards make a narrower page: let it follow, even if they changed while it was hidden.
            refit_page(self)
        # The fields learn their final width once the cards' layouts settle: lay the names out then.
        if not getattr(self, "relabel_queued", False):
            self.relabel_queued = True
            QTimer.singleShot(0, self, self.relabel)

    def relabel(self):
        self.relabel_queued = False
        for frame in self.cards.values():
            if frame.layout() is not None:
                frame.layout().activate()
        for caption, field in self.gesture_rows.values():
            if field.full_text:
                field.render_text()

    def arrange(self, force=False):
        """Place the cards around the picture, always: their labels wrap rather than move away."""
        if self.mode == "around" and not force:
            return
        self.mode = "around"
        grid, di2 = self.grid, self.device == "di2"
        for frame in list(self.cards.values()) + [self.photo, self.di2_image]:
            grid.removeWidget(frame)
        for row in range(14):
            grid.setRowStretch(row, 0)
        picture = self.di2_image if di2 else self.photo
        align = Qt.AlignmentFlag.AlignCenter
        # Row 0 holds Manage presses and Reset; the picture and cards start on row 1.
        kind = "di2" if di2 else self.model
        for column, weight in enumerate(AROUND_STRETCH[kind]):
            grid.setColumnStretch(column, weight)
        # The levers span the rows that hold cards: an empty row would squeeze the others.
        rows = max([AROUND_PLACES[kind][key][0] for key in self.keys if key in AROUND_PLACES[kind]] or [1])
        if di2:
            picture.setMinimumWidth(DI2_PICTURE_MIN)
            picture.setMaximumSize(560, 400)
            grid.addWidget(picture, 1, 2, rows, 2)
        else:
            picture.setMinimumSize(100, 100)
            picture.setMaximumSize(300, 300)
            grid.addWidget(picture, 2, 2, 1, 2, align)
        for key, frame in self.cards.items():
            # Only the cards shown: a hidden one would still bend the grid's row spacing.
            if key in AROUND_PLACES[kind] and key in self.keys:
                row, first, last = AROUND_PLACES[kind][key]
                # Cards lean towards the picture: left ones to the right of their cell, and so on.
                side = (Qt.AlignmentFlag.AlignRight if last <= 2 else Qt.AlignmentFlag.AlignLeft if first >= 3
                        else Qt.AlignmentFlag.AlignHCenter)
                # Re-add before showing: a parentless card would open as its own window.
                grid.addWidget(frame, row, first, 1, last - first + 1, side | Qt.AlignmentFlag.AlignVCenter)
        # The Click photo takes the free height; Di2 cards spread along the levers' height.
        for row in (range(1, rows + 1) if di2 else (2,)):
            grid.setRowStretch(row, 1)
        # Show after placing: re-adding a visible widget to the grid hides it.
        for key, frame in self.cards.items():
            frame.setVisible(key in self.keys)
        picture.setVisible(True)
        (self.photo if di2 else self.di2_image).setVisible(False)
        self.size_cards()

    def device_keys(self):
        """Keys of the controller shown, for Reset."""
        from swift_click.core.settings import CLICK_KEYS
        if getattr(self, "device", "click") != "di2":
            return CLICK_KEYS
        # Only the keys of the view shown: resetting the lever switches keeps the D-Fly channels.
        return DI2_CHANNEL_KEYS if self.di2_input == "dfly" else DI2_BUTTON_KEYS

    def simulate(self, key, down):
        """Press or release a button from its card, through the same path as the controller."""
        controller = self.window_owner.controller
        router = controller.di2_router if key in DI2_KEYS else controller.router
        held = set(router.held)
        held = held | {key} if down else held - {key}
        self.window_owner.launch(router.update(held))

    def set_pressed(self, pressed):
        """Tint the cards of the buttons pressed, in the button's own colour."""
        pressed = set(pressed)
        for key in pressed ^ self.pressed:
            frame = self.cards.get(key)
            if frame is None:
                continue
            frame.setProperty("selected", key in pressed)
            if key in pressed:
                tint = QColor(COLORS[key])
                if tint.lightness() < 110:  # The dark badges (+, −, Di2) light up in the accent blue.
                    tint = QColor(color("accent"))
                frame.setStyleSheet(
                    f"QFrame#binding {{ background: rgba({tint.red()},{tint.green()},{tint.blue()},60);"
                    f" border: 1px solid {tint.name()}; }}")
            else:
                frame.setStyleSheet("")
        self.pressed = pressed
        self.di2_image.set_pressed(pressed)


def make_page(title, subtitle="", action=None):
    page = QWidget()
    page.setObjectName("page")
    layout = QVBoxLayout(page)
    layout.setContentsMargins(32, 28, 32, 28)
    layout.setSpacing(24)
    heading = QHBoxLayout()
    heading.setSpacing(14)
    from swift_click.ui.icons import badge
    symbol = {"Mouse positions":"position","Windows":"windows","Routines":"routine"}.get(title)
    if symbol:
        heading.addWidget(badge(symbol))
    heading.addWidget(label(title, "title"), 1)
    if action is not None:
        heading.addWidget(action)
    from swift_click.ui.about_view import donate_link
    if donate_link():
        from swift_click.ui.rail import support_button
        heading.addWidget(support_button(donate_link()), 0, Qt.AlignmentFlag.AlignVCenter)
    layout.addLayout(heading)
    if subtitle:
        layout.addWidget(label(subtitle, "muted"))
    return page, layout


(PAGE_CONTROLLER, PAGE_RIDING_APP, PAGE_BUTTONS, PAGE_MOUSE, PAGE_WINDOWS, PAGE_ROUTINES,
 PAGE_SETTINGS, PAGE_HELP) = range(8)
# Pages in the order a rider configures them; the rail groups them as shown.
RAIL_GROUPS = (
    (None, ((PAGE_CONTROLLER, "controller", "Controller"), (PAGE_RIDING_APP, "bike", "Riding app"),
            (PAGE_BUTTONS, "click", "Buttons"))),
    ("My actions", ((PAGE_MOUSE, "position", "Mouse positions"), (PAGE_WINDOWS, "window", "Applications and media"),
                    (PAGE_ROUTINES, "routine", "Routines"))),
    (None, ((PAGE_SETTINGS, "settings", "Settings"), (PAGE_HELP, "info", "Help"))),
)


class PageScroll(QScrollArea):
    """A page that scrolls; its content keeps the same right edge with or without the scroll bar,
    so the header buttons do not shift from one page to the next."""

    def __init__(self, page):
        super().__init__()
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWidget(page)
        layout = page.layout()
        self.right = layout.contentsMargins().right() if layout is not None else 0
        self.verticalScrollBar().rangeChanged.connect(lambda *_: self.balance())

    def showEvent(self, event):
        """A page resized while hidden kept its old width: once its content has settled,
        measure it again and fit it to the window."""
        super().showEvent(event)
        QTimer.singleShot(0, self, self.fit_page)

    def fit_page(self):
        page = self.widget()
        layout = page.layout()
        if layout is None:
            return
        for child in [page, *page.findChildren(QWidget)]:
            if child.layout() is not None:
                child.layout().invalidate()
        layout.activate()
        width = max(self.viewport().width(), page.minimumSizeHint().width())
        if page.width() != width:
            page.resize(width, page.height())

    def balance(self):
        layout = self.widget().layout()
        if layout is None:
            return
        bar = self.verticalScrollBar()
        right = max(0, self.right - bar.sizeHint().width()) if bar.maximum() > 0 else self.right
        margins = layout.contentsMargins()
        if margins.right() != right:
            margins.setRight(right)
            layout.setContentsMargins(margins)


def refit_page(widget):
    """Fit the page holding this widget to the window again, once the current changes have settled."""
    while widget is not None and not isinstance(widget, PageScroll):
        widget = widget.parentWidget()
    if widget is not None:
        QTimer.singleShot(0, widget, widget.fit_page)


def scroll_page(page):
    return PageScroll(page)


class PhotoTile(QLabel):
    """The controller's photo on a soft tile, dimmed until it is connected."""

    def __init__(self, size=104, levers=False):
        super().__init__()
        self.setObjectName("photoTile")
        self.setFixedSize(size, size)
        self.image = LeversImage() if levers else ControllerImage()
        self.image.setFixedSize(size - 12, size - 12)
        holder = QVBoxLayout(self)
        holder.setContentsMargins(0, 0, 0, 0)
        holder.addWidget(self.image, 0, Qt.AlignmentFlag.AlignCenter)

    def show_model(self, model, live):
        if model is not None:
            self.image.set_source(*CONTROLLER_PHOTOS.get(model, CONTROLLER_PHOTOS["click_v2_right"]))
        self.image.dim = not live
        self.image.update()
        from swift_click.ui.rail import set_live
        set_live(self, live)


def question(text):
    widget = label(text, "question")
    widget.setWordWrap(True)
    return widget


def action_button(button, text, primary, enabled=True):
    """One button that says what it does now: Connect, then Disconnect."""
    name = "primary" if primary else ""
    if button.objectName() != name:
        button.setObjectName(name)
        button.style().unpolish(button)
        button.style().polish(button)
    button.setText(text)
    decorate(button, text, primary)
    button.setEnabled(enabled)


def build_controller_page(w):
    from swift_click.ui.card_parts import (CardFooter, CardTray, GuideDrawer, GuideHost, card_label, icon_button,
                                           sectioned_card)
    from swift_click.ui.connection_help import CONTROLLER_STEPS, StepGuide
    from swift_click.ui.controls import ChoiceGroup
    from swift_click.ui.devices_view import build_devices, build_di2_card, build_di2_guides
    page, box = make_page("Controller")
    box.setSpacing(14)
    # The landing page carries the new-version notices: the question asked once, then the offer.
    from swift_click.ui.updates import build_update_notices
    build_update_notices(w, box)
    box.addWidget(question("Which controller do you use?"))
    box.addWidget(build_devices(w))
    # Every controller card: name and state with its Guide, Settings and Connect buttons, the
    # everyday option, the rare settings opened in place, and what the controller sends at its foot.
    w.controller_guides = GuideDrawer()
    surface, content, outer = sectioned_card(card)
    w.click_card = surface
    line = QHBoxLayout()
    line.setSpacing(16)
    w.click_photo = PhotoTile()
    line.addWidget(w.click_photo, 0, Qt.AlignmentFlag.AlignTop)
    info = QVBoxLayout()
    info.setSpacing(3)
    w.model_title = label(MODEL_TITLES["click_v2_right"], size=16)
    info.addWidget(w.model_title)
    w.ble_status = label("Not connected", "muted")
    w.ble_status.setWordWrap(False)
    info.addWidget(w.ble_status)
    w.ble_details = label("", "muted")
    info.addWidget(w.ble_details)
    info.addStretch()
    line.addLayout(info, 1)
    w.click_guide_button = icon_button("help", "Zwift Click guide")
    w.click_settings_button = icon_button("settings", "Zwift Click settings")
    w.connect_button = push("Connect", lambda: toggle_click(w), True)
    w.connect_button.setToolTip("Press a button to wake the controller.")
    line.addLayout(card_buttons(w.click_guide_button, w.click_settings_button, w.connect_button))
    content.addLayout(line)
    w.maintenance = ToggleSwitch("Keep awake")
    w.maintenance.setChecked(w.controller.maintenance_allowed)
    w.maintenance.clicked.connect(w.choose_maintenance)
    content.addWidget(w.maintenance)

    # Click V2 left pods need Zwift's daily server-signed unlock, so only the
    # right pod and the Click V1 are offered.
    w.click_settings = CardTray(w.click_settings_button)
    w.model_choice = ChoiceGroup(translate=True)
    w.model_choice.setAccessibleName("Controller")
    for text, value in (("Auto-detect", "auto"), ("Zwift Click V1", "click_v1"),
                        ("Zwift Click V2 · right side", "click_v2_right")):
        w.model_choice.addItem(text, value)
    w.model_choice.setCurrentIndex(max(0, w.model_choice.findData(w.controller.config.get("preferred_model", "auto"))))
    w.model_choice.currentIndexChanged.connect(lambda _: w.choose_preferred_model(w.model_choice.currentData()))
    w.click_settings.body.addWidget(card_label("Model"))
    w.click_settings.body.addWidget(w.model_choice)
    w.forget_button = push("Forget this controller", w.forget_controller)
    danger_button(w.forget_button)
    w.forget_button.setToolTip("Clear the saved controller so the next Connect searches again.")
    w.click_settings.body.addWidget(w.forget_button, alignment=Qt.AlignmentFlag.AlignLeft)
    w.click_settings_hint = label("Disconnect to change these settings.", "muted")
    w.click_settings.body.addWidget(w.click_settings_hint)
    outer.addWidget(w.click_settings)
    w.received_buttons = label("Button input · waiting for a connection", "muted")
    outer.addWidget(CardFooter(w.received_buttons))
    box.addWidget(surface)
    box.addWidget(build_di2_card(w))
    box.addStretch(1)

    drawer = w.controller_guides
    drawer.add("controller", "Zwift Click guide", StepGuide(CONTROLLER_STEPS))
    w.controller_guide = drawer.guides["controller"]
    build_di2_guides(w, drawer)
    drawer.attach(w.click_guide_button, ("controller",), lambda: "controller")
    return GuideHost(scroll_page(page), drawer)


def danger_button(button):
    """A button that erases something: red ink and a bin."""
    button.setObjectName("danger")
    button.setIcon(icon("trash", role="danger"))
    button.setIconSize(QSize(16, 16))
    return button


def card_buttons(*buttons):
    """The buttons at the top right of a card, side by side."""
    row = QHBoxLayout()
    row.setSpacing(8)
    for button in buttons:
        row.addWidget(button, 0, Qt.AlignmentFlag.AlignTop)
    row.setAlignment(Qt.AlignmentFlag.AlignTop)
    return row


def build_riding_app_page(w):
    from swift_click.core import riding_app
    from swift_click.ui.app_link import APP_CHOICES, INCYCLIST_GUIDE, TPV_GUIDE, choose_app, current_app
    from swift_click.ui.card_parts import GuideDrawer, GuideHost, TextGuide, icon_button
    from swift_click.ui.connection_help import MYWHOOSH_STEPS, StepGuide
    from swift_click.ui.controls import ChoiceGroup
    from swift_click.ui.icons import app_logo, badge
    riding_app.set_current(current_app(w.preferences))
    page, box = make_page("Riding app")
    box.setSpacing(14)
    box.addWidget(question("Which app do you ride with?"))
    # One app at a time: Direct Connect would also show Swift Click among MyWhoosh's trainers.
    w.service_choice = ChoiceGroup(translate=True)
    w.service_choice.setAccessibleName("Riding app")
    for text, value in APP_CHOICES:
        w.service_choice.addItem(text, value)
        chip = w.service_choice.buttons[-1]
        chip.setIcon(app_logo(value))
        chip.setIconSize(QSize(22, 22))
    w.service_choice.setCurrentIndex(max(0, w.service_choice.findData(current_app(w.preferences))))
    w.service_choice.currentIndexChanged.connect(lambda _: choose_app(w, w.service_choice.currentData()))
    box.addWidget(w.service_choice)
    w.service_note = label("Also for the other OpenBikeControl apps.", "muted")
    box.addWidget(w.service_note)

    frame, items = card()
    w.app_card = frame
    items.setContentsMargins(20, 18, 20, 18)
    items.setSpacing(12)
    line = QHBoxLayout()
    line.setSpacing(14)
    w.app_badge = badge("bike", 48)
    line.addWidget(w.app_badge, 0, Qt.AlignmentFlag.AlignTop)
    info = QVBoxLayout()
    info.setSpacing(2)
    w.app_title = label("Riding app", size=16)
    w.app_title.setProperty("i18nUserText", True)
    info.addWidget(w.app_title)
    w.game_status = label("Not connected", "muted")
    info.addWidget(w.game_status)
    w.app_details = label("", "muted")
    w.app_details.hide()
    info.addWidget(w.app_details)
    w.route_status = label("", "muted")
    w.route_status.hide()
    info.addWidget(w.route_status)
    w.game_hint = label("", "muted")
    w.game_hint.hide()
    info.addWidget(w.game_hint)
    line.addLayout(info, 1)
    # Opens the app chosen above.
    w.app_guide_button = icon_button("help", "Riding app guide")
    w.open_game_button = push("Open MyWhoosh", lambda: w.launch(w.open_riding_app()))
    w.open_game_button.setIconSize(QSize(18, 18))
    w.start_button = push("Connect", lambda: toggle_link(w), True)
    line.addLayout(card_buttons(w.app_guide_button, w.open_game_button, w.start_button))
    items.addLayout(line)
    # Only when the link is in error: it normally mends itself.
    w.recover_button = push("Restore the app link", lambda: w.launch(w.recover_link()))
    w.recover_button.setObjectName("quiet")
    w.recover_button.setToolTip("Restore the app link")
    items.addWidget(w.recover_button, alignment=Qt.AlignmentFlag.AlignLeft)
    box.addWidget(frame)

    box.addStretch(1)
    # The guide of the app chosen above, beside the page; its options and the network adapter are in Settings.
    w.app_guides = GuideDrawer()
    w.game_guide = w.app_guides.add("mywhoosh", "MyWhoosh guide", StepGuide(MYWHOOSH_STEPS))
    w.tpv_guide = w.app_guides.add("tpv", "TPV guide", TextGuide(TPV_GUIDE))
    w.incyclist_guide = w.app_guides.add("incyclist", "Incyclist guide", TextGuide(INCYCLIST_GUIDE))
    w.app_guides.attach(w.app_guide_button, tuple(w.app_guides.guides), lambda: current_app(w.preferences))
    return GuideHost(scroll_page(page), w.app_guides)


def build_riding_settings(w, box):
    """Settings card of the riding app: MyWhoosh's options and the network adapter."""
    from swift_click.core.settings import INTENSITY_CLICKS_MAX
    from swift_click.ui.controls import ChoiceGroup, NumericSpin, number_stepper
    from swift_click.ui.icons import badge
    from swift_click.ui.navigation_settings import save_navigation
    surface, content = card()
    w.riding_settings = surface
    head = QHBoxLayout()
    head.setSpacing(12)
    w.riding_settings_badge = badge("bike", 36)
    head.addWidget(w.riding_settings_badge)
    w.riding_settings_title = label("Riding app", size=18)
    w.riding_settings_title.setProperty("i18nUserText", True)
    head.addWidget(w.riding_settings_title, 1)
    content.addLayout(head)

    # The three settings that only exist for MyWhoosh.
    w.mywhoosh_options = QWidget()
    options = QVBoxLayout(w.mywhoosh_options)
    options.setContentsMargins(0, 0, 0, 0)
    options.setSpacing(12)
    grid = QGridLayout()
    grid.setHorizontalSpacing(18)
    grid.setVerticalSpacing(12)
    grid.setColumnStretch(0, 1)
    w.route_via = ChoiceGroup()
    w.route_via.setAccessibleName("Directions sent by")
    w.route_via.addItem(tr("Network (OpenBikeControl)"), "network")
    w.route_via.addItem(tr("Keyboard (A / D)"), "keyboard")
    navigation = w.controller.config.get("navigation", {})
    w.route_via.setCurrentIndex(max(0, w.route_via.findData(navigation.get("route_via", "network"))))
    grid.addWidget(label("Directions sent by"), 0, 0)
    grid.addWidget(w.route_via, 0, 1, alignment=Qt.AlignmentFlag.AlignRight)
    w.route_duration = NumericSpin()
    w.route_duration.setRange(100, 2000)
    w.route_duration.setSingleStep(50)
    w.route_duration.setSuffix(" ms")
    w.route_duration.setValue(navigation.get("press_ms", 500))
    controls, _, _ = number_stepper(w.route_duration, "Direction key duration")
    grid.addWidget(label("Direction key duration"), 1, 0)
    grid.addWidget(controls, 1, 1, alignment=Qt.AlignmentFlag.AlignRight)
    w.intensity_clicks = NumericSpin()
    w.intensity_clicks.setRange(1, INTENSITY_CLICKS_MAX)
    w.intensity_clicks.setSuffix(" %")
    w.intensity_clicks.setValue(navigation.get("intensity_clicks", 1))
    intensity_controls, _, _ = number_stepper(w.intensity_clicks, "ERG intensity step")
    grid.addWidget(label("ERG intensity step"), 2, 0)
    grid.addWidget(intensity_controls, 2, 1, alignment=Qt.AlignmentFlag.AlignRight)
    options.addLayout(grid)
    options.addWidget(label("Network works in the background. Keyboard needs MyWhoosh in front. "
                            "One click of the ERG step is 1 % in MyWhoosh.", "muted"))
    options.addWidget(push("Save", lambda: save_navigation(w)), alignment=Qt.AlignmentFlag.AlignLeft)
    content.addWidget(w.mywhoosh_options)

    # The adapter the riding app link listens on, for both apps.
    content.addWidget(label("Local network", size=16))
    w.network = ChoiceGroup()
    w.network.setAccessibleName("Local network used for the riding app")
    content.addWidget(w.network)
    w.network_refresh = push("Refresh networks", w.load_networks)
    content.addWidget(w.network_refresh, alignment=Qt.AlignmentFlag.AlignLeft)
    box.addWidget(surface)


def build_buttons_page(w):
    from swift_click.ui.controls import ChoiceGroup
    from swift_click.ui.timing_view import TimingSettings, timing_dialog
    from swift_click.ui.profiles_view import ProfileBar
    page, box = make_page("Controller buttons", "")
    # Saved sets of assignments, each for one riding app.
    w.profile_bar = ProfileBar(w)
    box.addWidget(w.profile_bar)
    surface, content = card()
    content.setContentsMargins(20, 20, 20, 20)
    content.setSpacing(16)
    box.addWidget(surface)
    # With both controllers, these tabs head the editor: which controller's buttons are shown.
    # Product names: "Click" must not become the verb "Cliquer".
    w.buttons_device = ChoiceGroup()
    w.buttons_device.setAccessibleName("Controller shown")
    # Short names: the pictures say which device; the configurations need the room.
    for text, value in (("Click", "click"), ("Di2", "di2")):
        w.buttons_device.addItem(text, value)
        tab = w.buttons_device.buttons[-1]
        tab.setAccessibleName("Zwift Click" if value == "click" else "Shimano Di2")
        tab.setObjectName("deviceTab")
        tab.setIconSize(QSize(22, 22))
    # The tabs show the devices themselves: the Click's photo and the Di2 lever drawing.
    # Their pictures are set by refresh_devices, which follows the Click model and the theme.
    w.buttons_device.currentIndexChanged.connect(lambda _: w.refresh())
    # Configurations and controller tabs share one line.
    w.profile_bar.add_trailing(w.buttons_device)
    w.buttons_note = label("", "muted")
    w.buttons_note.setWordWrap(True)
    w.buttons_note.hide()
    content.addWidget(w.buttons_note)
    w.bindings = {}
    w.editor = ControllerEditor(w.bindings, w)
    w.editor.restore.clicked.connect(w.ask_restore_assignments)
    content.addWidget(w.editor, 1)
    # The timings that tell a double press or a long press from a simple one: a button beside
    # Manage presses opens them in a window of their own.
    w.timing_settings = TimingSettings(w)
    timing_dialog(w)
    w.timing_button = push("Timings", lambda: open_timings(w))
    w.timing_button.setAccessibleName("Gesture timings")
    w.timing_button.setIcon(icon("clock"))
    w.timing_button.setIconSize(QSize(16, 16))
    grid = w.editor.grid
    grid.removeWidget(w.editor.manage)
    presses = QWidget()
    presses_row = QHBoxLayout(presses)
    presses_row.setContentsMargins(0, 0, 0, 0)
    presses_row.setSpacing(8)
    presses_row.addWidget(w.editor.manage)
    presses_row.addWidget(w.timing_button)
    grid.addWidget(presses, 0, 0, 1, 3, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
    # The editor hugs its cards; a tall window leaves the free space below, not inside the card.
    box.addStretch(1)
    return scroll_page(page)


def open_timings(w):
    """The gesture timings in their own window, starting from the saved values."""
    from swift_click.core.settings import TIMING_DEFAULTS
    from swift_click.ui.timing_view import timing_dialog
    w.timing_settings.load(w.controller.config.get("timings", TIMING_DEFAULTS))
    timing_dialog(w).open()


def toggle_click(w):
    status = w.controller.status()
    w.launch(w.controller.stop_click() if status["running"] or status["connected"] else w.connect_ble())


def toggle_link(w):
    running = bool(w.service_task and not w.service_task.done())
    w.launch(w.stop_link() if running else w.start_link())


def build_ui(w):
    from swift_click.ui import about_view
    from swift_click.ui.rail import SideRail
    shell = QWidget()
    shell.setObjectName("shell")
    w.setCentralWidget(shell)
    outer = QHBoxLayout(shell)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(0)
    w.rail = SideRail(w, tuple((None if caption is None else caption, items) for caption, items in RAIL_GROUPS))
    w.nav = w.rail.buttons
    outer.addWidget(w.rail)

    main = QWidget()
    column = QVBoxLayout(main)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(0)
    outer.addWidget(main, 1)
    w.recovery_notice = QFrame()
    w.recovery_notice.setObjectName("recoveryNotice")
    recovery_row = QHBoxLayout(w.recovery_notice)
    recovery_row.setContentsMargins(24, 12, 24, 12)
    recovery_row.addWidget(label("Some settings could not be loaded."), 1)
    recovery_row.addWidget(push("Open settings", lambda: show_page(w, PAGE_SETTINGS)))
    w.rail.announce(w.controller.last_command, w.controller.last_command_error)
    w.recovery_notice.setVisible(bool(w.controller.config_error))
    column.addWidget(w.recovery_notice)
    w.destination_choice = push("Choose destination", w.choose_destination)
    w.destination_choice.hide()
    column.addWidget(w.destination_choice)
    w.pages = QStackedWidget()
    column.addWidget(w.pages, 1)

    w.pages.addWidget(build_controller_page(w))
    w.pages.addWidget(build_riding_app_page(w))
    w.pages.addWidget(build_buttons_page(w))
    from swift_click.ui.mouse_view import MousePage
    from swift_click.ui.routine_view import RoutinesPage
    from swift_click.ui.window_catalog import WindowsPage
    w.mouse_page = MousePage(w)
    w.windows_page = WindowsPage(w)
    w.routines_page = RoutinesPage(w)
    w.pages.addWidget(w.mouse_page)
    w.pages.addWidget(w.windows_page)
    w.pages.addWidget(w.routines_page)
    about_view.build_settings_page(w)
    about_view.build_help_page(w)
    from PySide6.QtWidgets import QToolButton
    w.support_button = w.pages.widget(PAGE_CONTROLLER).findChild(QToolButton, "support")
    w.rail.fit(w.width())
    show_page(w, PAGE_CONTROLLER)


def show_page(w, index):
    if index == PAGE_WINDOWS:
        w.windows_page.reload()
    elif index == PAGE_ROUTINES:
        w.routines_page.reload()
    w.pages.setCurrentIndex(index)
    w.rail.mark(index)


def refresh_capture(w):
    capture = getattr(w, "capture", None)
    if capture is None:
        return
    recording = capture.recording_since is not None
    if recording:
        from swift_click.ui.capture_badge import elapsed_text
        text = "● " + tr("Stop recording") + " · " + elapsed_text(capture.recording_seconds())
        # Folded rail: only the red dot, the rest in the tooltip. A long translation shortens to "Stop".
        shown = "●" if w.rail.compact else text
        if not w.rail.compact and not w.rail.fits_recording(text):
            shown = "● " + tr("Stop") + " · " + elapsed_text(capture.recording_seconds())
        if w.recording_button.text() != shown:
            w.recording_button.setText(shown)
            w.recording_button.setAccessibleName(text)
        w.recording_button.setToolTip(text if shown != text else "")
    w.recording_button.setVisible(recording)
    if hasattr(w, "capture_settings"):
        w.capture_settings.refresh()


def refresh_ui(w):
    from swift_click.ui.rail import set_live
    refresh_capture(w)
    config = w.controller.config
    model = config.get("model", "click_v2_right")
    w.editor.apply_model(model)
    w.model_title.setText(MODEL_TITLES.get(model, MODEL_TITLES["click_v2_right"]))
    # Keep-awake was qualified on the right Click V2 only.
    w.maintenance.setVisible(model == "click_v2_right")
    w.destination_choice.setVisible(w.controller.windows.pending_choice is not None)
    failed = bool(w.controller.last_command and w.controller.last_command_error)
    w.rail.command_error = failed
    w.command_status.setVisible(failed and not w.rail.compact)
    w.command_status.setText(w.controller.last_command or "")
    w.command_status.setToolTip(w.controller.last_command or "")
    w.command_status.setStyleSheet("font-size:12px;color:" + color("danger" if w.controller.last_command_error else "muted"))
    w.rail.announce(w.controller.last_command, w.controller.last_command_error)
    w.recovery_notice.setVisible(bool(w.controller.config_error))
    if w.routines_page.rendered_language != language():
        w.routines_page.reload()
    if w.windows_page.rendered_language != language():
        w.windows_page.reload()
    if w.windows_page.opening:
        w.windows_page.set_result(w.controller.windows.result)
    if w.routines_page.testing:
        w.routines_page.result.setText(w.controller.windows.result)
    from swift_click.core import riding_app
    w.open_game_button.setEnabled(not w.opening_game and not w.closing)
    w.open_game_button.setText("Opening…" if w.opening_game else "Open {app}".format(app=riding_app.name()))
    w.service_choice.setEnabled(not w.stopping and not w.recovering_link)
    running = bool(w.service_task and not w.service_task.done())
    action_button(w.start_button, "Disconnect" if running else "Connect", not running, not w.stopping)
    w.recover_button.setVisible(bool(w.link_failures) or (w.link_requested and not running and not w.recovering_link))
    w.recover_button.setEnabled(not w.recovering_link and not w.stopping and not w.closing)
    w.network.setEnabled(not running)
    w.network_refresh.setEnabled(not running)
    from swift_click.ui.app_link import refresh_app_card
    connected = refresh_app_card(w, running)
    status = w.controller.status()
    ble = (
        "Connected"
        if status["connected"]
        else "Searching…"
        if w.connecting_ble or w.controller.task and not w.controller.task.done()
        else "Not connected"
    )
    w.ble_status.setText(ble)
    w.ble_status.setToolTip(status["state"])
    battery = f"Battery {status['battery']}%" if status["battery"] is not None else ""
    w.ble_details.setText(
        "   ·   ".join(tr(text) for text in (w.controller.oad_status, battery) if text)
        if status["connected"]
        else w.controller.trouble or ("Press a button on the Click to wake it." if w.connecting_ble else "")
    )
    w.ble_details.setVisible(bool(w.ble_details.text()))
    busy = status["running"] or status["connected"]
    stopping = w.controller.shutdown_lock.locked()
    from swift_click.ui.devices_view import controllers_busy, refresh_devices
    any_busy, all_connected = controllers_busy(w, status)
    # Changes apply on the live link too; only the exit at Disconnect must not race.
    w.maintenance.setEnabled(not stopping)
    action_button(w.connect_button, "Searching…" if w.connecting_ble else "Disconnect" if busy else "Connect",
                  not busy and not w.connecting_ble, not (w.connecting_ble or stopping))
    idle = not (busy or w.connecting_ble or stopping or w.controller.oad_pending)
    w.model_choice.setEnabled(idle)
    w.click_settings_hint.setVisible(busy or w.connecting_ble)
    w.forget_button.setEnabled(idle and bool(w.controller.config["address"]))
    set_live(w.click_card, status["connected"])
    w.click_photo.show_model(model, status["connected"])
    click_row = w.rail.rows["click"]
    if getattr(click_row, "model", None) != status["model"]:
        # The row shows the photo of the Click model in use, like the Buttons page.
        click_row.model = status["model"]
        photo = CONTROLLER_PHOTOS.get(status["model"], CONTROLLER_PHOTOS["click_v2_right"])[0]
        click_row.set_logo(QIcon(str(resource("assets", photo))))
    w.rail.rows["click"].set_row("Zwift Click", ble, status["connected"])
    for field, active in ((w.game_status, connected), (w.ble_status, status["connected"])):
        status_color = color("success" if active else "muted")
        if field.property("statusColor") != status_color:
            field.setStyleSheet(f"color:{status_color};font-weight:500")
            field.setProperty("statusColor", status_color)
    refresh_devices(w, status)
    # Never shorter than the rail: its pages and session must show without a scroll bar.
    tallest = max(620, w.rail.minimumSizeHint().height())
    if w.minimumHeight() != tallest:
        w.setMinimumHeight(tallest)
    # The session: one button for every link in use, and a dot beside the pages that set them up.
    active = running or any_busy
    session_up = active and connected and all_connected
    w.rail.refresh_session(
        session_up, "Session running" if session_up else "Connecting…" if active else "Ready to ride",
        "Stop session" if active else "Start session", active,
        not (w.stopping or stopping) if active else
        not (w.stopping or stopping or w.connecting_ble or getattr(w, "connecting_di2", False)))
    w.editor.set_pressed(w.controller.router.lit() | w.controller.di2_router.lit())
    if w.editor.settings.currentIndex() == 1 and w.editor.rendered_language != language():
        w.editor.refresh_usage()
        w.editor.update_pending()
        if w.editor.pick_pages.currentIndex() == 2:
            w.editor.show_positions()
    if status["connected"]:
        if status["pressed"]:
            names = " · ".join(key_name(key) for key in sorted(status["pressed"]))
            w.received_buttons.setText("Button input · " + names)
        else:
            names = " · ".join(key_name(key) for key in status["last_pressed"])
            w.received_buttons.setText("Last button received · " + names if names else "Button input · press a button to test")
    else:
        w.received_buttons.setText("Button input · waiting for a connection")
    lines = list(reversed(status["events"])) + w.messages
    snapshot = "\n".join(lines[-35:])
    if snapshot != w.log_snapshot:
        w.activity.setPlainText(tr(snapshot))
        w.log_snapshot = snapshot
