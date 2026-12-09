"""Qt views for connections, controller bindings and dashboard status."""

import copy

from PySide6.QtCore import (
    QEvent,
    QObject,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from swift_click.core.i18n import language, tr
from swift_click.core.paths import resource
from swift_click.core.settings import ACTIONS, ASSIGNABLE, GESTURE_NAMES, GESTURES, OBC_ACTIONS, REPEATABLE, action_id
from swift_click.ui.controls import GestureCheck, KeyboardButton, SelectionList, ToggleSwitch
from swift_click.ui.icons import action_icon, icon

ACTION_GROUPS = {
    # Buttons of the OpenBikeControl protocol, sent to whichever riding app is connected.
    "Riding app": ("shift_up", "shift_down", "whoosh_left", "whoosh_right", *OBC_ACTIONS),
    # Screen reading and clicks in MyWhoosh's own window.
    "MyWhoosh": ("junction_left", "junction_straight", "junction_right", "intensity_down", "intensity_up"),
    "Media": ("volume_down", "volume_up", "volume_mute", "media_previous", "media_play_pause", "media_next", "seek_back", "seek_forward"),
    "Mouse": ("mouse_click", "mouse_position"),
    "Routines": ("routine",),
    "Keyboard": ("key_shortcut",),
    "Capture": ("capture_screenshot", "capture_record", "capture_replay"),
}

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
# Di2 cards beside the levers: left lever on the left, right lever on the right.
DI2_PLACES = {"buttons": {"di2_left_hood": (1, 0), "di2_left_outer": (2, 0), "di2_left_inner": (3, 0),
                          "di2_left_sat": (4, 0), "di2_right_hood": (1, 4), "di2_right_outer": (2, 4),
                          "di2_right_inner": (3, 4), "di2_right_sat": (4, 4)},
              "dfly": {"di2_ch1": (1, 0), "di2_ch2": (2, 0), "di2_ch3": (1, 4), "di2_ch4": (2, 4)}}
CONTROLLER_PHOTOS = {"click_v2_right": ("click-right.png", "Right-hand Zwift Click V2 controller"),
                     "click_v1": ("click-v1.png", "Zwift Click V1 controller")}
# (row, column) of each two-column card in the 3 x 6 diagram grid.
CARD_PLACES = {"click_v2_right": {"y": (0, 2), "z": (1, 0), "a": (1, 4), "b": (2, 1), "plus": (2, 3)},
               "click_v1": {"plus": (0, 2), "minus": (2, 2)}}
MODEL_TITLES = {"click_v2_right": "Zwift Click V2 · Right", "click_v1": "Zwift Click V1"}


def key_name(key):
    if key in DI2_BADGES:
        return tr(DI2_BADGES[key])
    return {"plus": "+", "minus": "−"}.get(key, key.upper())
from swift_click.ui.theme import color, stylesheet

STYLE = stylesheet("light")

# Inside a group the context is already given, so tiles keep short names and clear symbols.
PICKER_TEXT = {"whoosh_left": "Left", "whoosh_right": "Right", "obc_hud": "HUD", "obc_map": "Map",
               "junction_left": "Left turn", "junction_straight": "Straight on", "junction_right": "Right turn",
               "intensity_down": "Intensity −", "intensity_up": "Intensity +"}
PICKER_SYMBOLS = {"shift_up": "chevron_up", "shift_down": "chevron_down",
                  "whoosh_left": "arrow_left", "whoosh_right": "arrow_right",
                  "junction_left": "turn_left", "junction_straight": "arrow_up", "junction_right": "turn_right",
                  "intensity_down": "minus", "intensity_up": "plus",
                  "obc_brake": "stop", "obc_pause": "media_play_pause", "obc_resume": "play",
                  "obc_skip_interval": "media_next", "obc_difficulty_up": "plus", "obc_difficulty_down": "minus",
                  "obc_u_turn": "replay", "obc_camera": "eye", "obc_hud": "sliders", "obc_map": "target",
                  "obc_power_up_1": "sparkle", "obc_power_up_2": "sparkle", "obc_power_up_3": "sparkle",
                  "obc_cruise": "clock"}
GESTURE_MARKS = {"short": "", "double": "×2", "long": "Long", "hold": "Hold"}


def picker_icon(action):
    return icon(PICKER_SYMBOLS[action], role="accent") if action in PICKER_SYMBOLS else action_icon(action)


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
        self.badges = [({"a": "#5f9a2e"}.get(key, COLORS[key]), key_name(key) +
                        (" " + tr(GESTURE_MARKS[gesture]) if GESTURE_MARKS[gesture] else ""))
                       for key, gesture in uses[:3]]
        if len(uses) > 3:
            self.badges.append((None, f"+{len(uses) - 3}"))
        self.button.setToolTip(self.summary)
        self.button.setProperty("i18nUserTooltip", True)
        self.button.setAccessibleDescription(self.summary)
        self.setVisible(bool(uses))
        self.place()
        # Keep the label clear of the badges.
        self.button.setStyleSheet(f"padding-right:{self.width() + 18}px" if uses else "")
        self.update()

    def badge_font(self):
        font = QFont(self.font())
        font.setPixelSize(11)
        font.setBold(True)
        return font

    def place(self):
        metrics = QFontMetrics(self.badge_font())
        width = sum(metrics.horizontalAdvance(text) + 16 for _, text in self.badges) + 4 * max(0, len(self.badges) - 1)
        self.resize(max(1, width), 20)
        self.move(self.button.width() - self.width() - 10, (self.button.height() - self.height()) // 2)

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
    "Start session": "play", "Stop": "stop", "Open MyWhoosh": "open", "Source code": "code", "Visit website": "globe", "Join the community": "community", "Buy me a coffee": "coffee",
    "View release": "open", "Download": "open", "What's new": "document", "Third-party licenses": "document", "Check for updates": "update",
    "Send an email": "mail", "Report a problem": "bug", "Suggest an improvement": "idea",
    "Copy technical details": "copy", "Export settings": "export", "Restore settings": "import",
    "Add destination": "plus", "Add a position": "plus", "Create a position": "plus", "New action": "plus",
    "Duplicate": "copy", "Detect": "detect", "Choose a window": "window", "Choose a position": "position",
    "Capture position": "target", "Manage presses": "sliders", "Manage routines": "routine",
    "Advanced routines": "routine", "Open settings": "settings", "Choose destination": "window",
    "Back": "back", "Action types": "back", "Change folder": "folder", "Open folder": "open",
    "Take a screenshot": "camera", "Start recording": "record",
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


def push(text, callback, primary=False):
    widget = KeyboardButton(text)
    if primary:
        widget.setObjectName("primary")
    elif text in DANGER_BUTTONS:
        widget.setObjectName("danger")
    decorate(widget, text, primary)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.clicked.connect(callback)
    return widget


class CompactSupport(QObject):
    """Keep the header on one line in every language: when the bar is too narrow the Support
    button shows only its mug, then the version badge steps aside (Credits still shows it).

    Each trial re-runs the header layout, which posts a LayoutRequest back to the header.
    fit() therefore starts over only when the bar's width or content changed; refitting on
    those requests kept one CPU core busy for as long as the window was open."""

    def __init__(self, button, version, parent):
        super().__init__(parent)
        self.button = button
        self.version = version
        self.fitting = False
        self.settled = None

    def inputs(self, header):
        """The bar's width and what each of its widgets asks for, in the current state."""
        layout = header.layout()
        widgets = [layout.itemAt(i).widget() for i in range(layout.count())]
        return (header.width(), self.button.toolButtonStyle(),
                tuple((widget.isVisibleTo(header), widget.sizeHint().width())
                      for widget in widgets if widget is not None))

    def fits(self, header):
        # The button sits in its own frame: refresh that frame's size first.
        container = self.button.parentWidget()
        if container is not header and container.layout() is not None:
            container.layout().invalidate()
            container.layout().activate()
        layout = header.layout()
        layout.invalidate()
        layout.activate()
        widgets = [layout.itemAt(i).widget() for i in range(layout.count())]
        # A fixed-size widget (the app mark) may hint wider than it is allowed to be.
        return all(widget.width() >= min(widget.sizeHint().width(), widget.maximumWidth())
                   for widget in widgets if widget is not None and widget.isVisibleTo(header))

    def fit(self, header):
        if self.fitting or self.inputs(header) == self.settled:
            return
        self.fitting = True
        try:
            # Widest first: label and version, then mug only, then mug without the version badge.
            for style, version in ((Qt.ToolButtonStyle.ToolButtonTextBesideIcon, True),
                                   (Qt.ToolButtonStyle.ToolButtonIconOnly, True),
                                   (Qt.ToolButtonStyle.ToolButtonIconOnly, False)):
                if self.button.toolButtonStyle() != style:
                    self.button.setToolButtonStyle(style)
                if self.version.isVisibleTo(header) != version:
                    self.version.setVisible(version)
                if self.fits(header):
                    break
            self.settled = self.inputs(header)
        finally:
            self.fitting = False

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.LayoutRequest):
            self.fit(watched)
        return False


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
        self.setProperty("i18nUserTooltip", ident == "mouse_position")
        self.full_text = tr(ACTIONS[ident][1])
        self.setIcon(action_icon(ident))
        self.setIconSize(QSize(16,16))
        if ident == "mouse_position":
            points = self.window().controller.config["positions"]
            point = points.get(action["position_id"])
            self.full_text = point["name"] if point else "Choose a position"
        if ident == "routine":
            routine = self.window().controller.config["routines"].get(action["routine_id"])
            self.full_text = routine["name"] if routine else tr("Choose a routine")
        if ident == "key_shortcut":
            from swift_click.system.keyboard_shortcuts import shortcut_label
            self.full_text = shortcut_label(action)
        self.setToolTip("")
        self.setAccessibleName(tr(self.caption) + " · " + self.full_text)
        self.render_text()

    def render_text(self):
        self.setText(self.fontMetrics().elidedText(self.full_text, Qt.TextElideMode.ElideRight, max(0,self.width()-(36 if not self.icon().isNull() else 14))))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.render_text()


class ControllerImage(QWidget):
    def __init__(self, source="click-right.png", accessible_name="Right-hand Zwift Click V2 controller"):
        super().__init__()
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
        painter.drawPixmap(target, self.image, QRectF(self.image.rect()))


class ControllerEditor(QWidget):
    def __init__(self, bindings, window):
        super().__init__()
        self.window_owner = window
        self.pressed = set()
        self.cards = {}
        self.gesture_rows = {}
        self.enable_switches = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.settings = QStackedWidget()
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
        self.photo.setMinimumSize(110, 110)
        self.photo.setMaximumSize(190, 190)
        self.photo.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        grid.addWidget(self.photo, 1, 2, 1, 2, Qt.AlignmentFlag.AlignCenter)
        self.di2_image = Di2Image()
        self.di2_image.setMinimumSize(300, 196)
        self.di2_image.setMaximumSize(380, 250)
        self.di2_image.hide()
        grid.addWidget(self.di2_image, 1, 2, 3, 2, Qt.AlignmentFlag.AlignCenter)
        self.grid = grid
        for key in ("y", "z", "a", "b", "minus", "plus") + DI2_KEYS:
            self.binding_card(key, bindings)
        config = window.controller.config
        self.apply_view("di2" if config.get("devices") == "di2" else "click",
                        config.get("model", "click_v2_right"), config["di2"]["input"])

        # Gesture checks appear only while managing presses, to keep the diagram compact.
        self.manage = push("Manage presses", self.toggle_presses)
        self.manage.setCheckable(True)
        grid.addWidget(self.manage, 0, 0, 1, 2, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.restore = KeyboardButton("Reset")
        self.restore.setAccessibleName("Reset button assignments")
        grid.addWidget(self.restore, 0, 4, 1, 2,
                       Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)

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
        self.current_assignment = label("","pill")
        self.current_assignment.setProperty("i18nUserText",True)
        self.current_assignment.setWordWrap(False)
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
            button.setIcon(action_icon({"Riding app": "shift_up", "MyWhoosh": "junction_left",
                                        "Routines": "routine", "Keyboard": "key_shortcut",
                                        "Capture": "capture_screenshot"}.get(group, "mouse_click")))
            self.category_buttons[group] = button
        self.category_grid = category_grid
        self.pick_pages.addWidget(categories)
        action_page = QWidget()
        actions_box = QVBoxLayout(action_page)
        actions_box.setContentsMargins(0,0,0,0)
        actions_box.setSpacing(14)
        self.group_title = label("",size=16)
        actions_box.addWidget(self.group_title)
        self.action_grid = QGridLayout()
        self.action_grid.setHorizontalSpacing(10)
        self.action_grid.setVerticalSpacing(10)
        actions_box.addLayout(self.action_grid)
        self.pick_pages.addWidget(action_page)
        self.options = QButtonGroup(self)
        self.option_cells = {}
        self.usage_labels = {}
        self.rendered_language = None
        self.active_group = None
        for index, action in enumerate(ASSIGNABLE):
            option = KeyboardButton(PICKER_TEXT.get(action, ACTIONS[action][1]))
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
                option.setMinimumHeight(42)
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
        choices.setMinimumWidth(540)
        choices.setMaximumWidth(640)
        picker_layout.addWidget(choices, alignment=Qt.AlignmentFlag.AlignCenter)
        self.settings.addWidget(picker)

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
        self.manage.setText(tr("Done" if self.managing else "Manage presses"))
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
            caption.setVisible(enabled or managing)
            caption.setEnabled(enabled)
            field.setVisible(enabled)

    def edit_action(self, field):
        self.field = field
        self.pending = copy.deepcopy(field.action)
        self.choice_title.setText(tr(field.caption))
        rules = {"short":"On release. With Double enabled, waits up to 300 ms.",
                 "double":"Two presses shorter than 650 ms; second starts within 300 ms.",
                 "long":"On release after 650 ms, before continuous hold starts.",
                 "hold":"Starts at 1.5 s. Volume repeats every 150 ms; video every 400 ms; steering and brake stay down."}
        self.timing.setText(rules[field.gesture])
        self.current_assignment.setText(tr("Current action: {action}").format(action=self.binding_text(field.action)))
        self.refresh_usage()
        self.show_actions()
        self.save_button.setEnabled(True)
        self.settings.setCurrentIndex(1)

    def show_actions(self):
        self.choices_frame.setMinimumWidth(540)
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
        from swift_click.ui.app_link import current_service
        from swift_click.obc.server import OPENBIKECONTROL
        # Junctions and ERG intensity read MyWhoosh's window: offered only with its service.
        whoosh = current_service(self.window_owner.preferences) == OPENBIKECONTROL
        return [g for g in ACTION_GROUPS if g != "MyWhoosh" or whoosh]

    def place_categories(self):
        """Two columns of categories; None fills the last free cell, or a row of its own."""
        groups = self.visible_groups()
        for group, button in self.category_buttons.items():
            self.category_grid.removeWidget(button)
            button.setVisible(group in groups)
        self.category_grid.removeWidget(self.none_option)
        for index, group in enumerate(groups):
            self.category_grid.addWidget(self.category_buttons[group], index // 2, index % 2)
        if len(groups) % 2:
            self.category_grid.addWidget(self.none_option, len(groups) // 2, 1)
        else:
            self.category_grid.addWidget(self.none_option, len(groups) // 2, 0, 1, 2)

    def group_actions(self, group):
        from swift_click.ui.app_link import offered
        hold = self.field.gesture == "hold"
        current = action_id(self.pending) if self.pending is not None else None
        # An action already chosen stays visible even when the app no longer takes it.
        return [a for a in ACTION_GROUPS[group] if (not hold or a in REPEATABLE)
                and (offered(self.window_owner, a) or a == current or self.uses(a))]

    def show_group(self, group):
        self.active_group = group
        if group == "Routines":
            # Routines has a single action: go straight to choosing the routine.
            self.show_routines()
            return
        if group == "Keyboard":
            self.record_shortcut()
            return
        self.choices_frame.setMinimumWidth(620 if group in ("Media", "Riding app", "MyWhoosh") else 540)
        self.choices_frame.setMaximumWidth(640)
        self.refresh_usage()
        self.group_title.setText(tr(group))
        for cell in self.option_cells.values():
            self.action_grid.removeWidget(cell)
            cell.hide()
        allowed = self.group_actions(group)
        basics = [a for a in allowed if a not in OBC_ACTIONS]
        for index, action in enumerate(allowed):
            cell = self.option_cells[action]
            if group == "Riding app":
                # Gears and steering on the first line, then the app's own buttons three to a line.
                if action in OBC_ACTIONS:
                    place = index - len(basics)
                    row, column, span = 1 + place // 3, place % 3 * 4, 4
                else:
                    row, column, span = 0, index * 3, 3
                self.action_grid.addWidget(cell, row, column, 1, span)
            elif group == "MyWhoosh":
                # The three junction buttons on one line, then ERG intensity − / +.
                if action.startswith("junction_"):
                    row, column, span = 0, ("junction_left", "junction_straight", "junction_right").index(action) * 2, 2
                else:
                    row, column, span = 1, (0 if action == "intensity_down" else 3), 3
                self.action_grid.addWidget(cell, row, column, 1, span)
            else:
                columns = 2
                self.action_grid.addWidget(cell,index//columns,index%columns)
            cell.show()
        self.pick_pages.setCurrentIndex(1)
        self.back_to_actions.show()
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
        return tr(ACTIONS[action_id(binding)][1])

    def uses(self, action, position_id=None, detailed=False):
        found = []
        for key, gestures in self.window_owner.controller.config["buttons"].items():
            for gesture, binding in gestures.items():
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
        self.current_assignment.setText(tr("Current action: {action}").format(action=self.binding_text(self.field.action)))
        if self.active_group:
            self.group_title.setText(tr(self.active_group))
        for action, used in self.usage_labels.items():
            used.set_uses(self.uses(action, detailed=True), self.usage_text(action))
        for group, button in self.category_buttons.items():
            button.setText(tr(group))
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
        self.pending = action
        self.update_pending()

    def show_positions(self):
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
        field = getattr(self, "field", None)
        if field is not None:
            field.setFocus()


    def binding_card(self, key, bindings):
        frame = QFrame()
        frame.setObjectName("binding")
        grid = QGridLayout(frame)
        grid.setContentsMargins(10, 9, 10, 9)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(4)
        name = key_name(key)
        # Built from the English badge so a language change translates it (L1 → G1).
        badge = label(DI2_BADGES.get(key, name))
        badge.setFixedSize(34 if key in DI2_KEYS else 25, 25)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if key in DI2_KEYS:
            from swift_click.ble.di2 import key_label
            # The Buttons page has no hover tooltips: the full name goes to assistive tools.
            badge.setAccessibleName(tr(key_label(key)))
            frame.setAccessibleName(tr(key_label(key)))
        ink = "white" if key in ("plus", "minus") or key in DI2_KEYS else "#101822"
        badge.setStyleSheet(f"background:{COLORS[key]};color:{ink};border-radius:8px;font-weight:700")
        grid.addWidget(badge, 0, 0, 4, 1)
        for row,kind in enumerate(GESTURES):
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
            field.clicked.connect(lambda checked=False, select=field: self.edit_action(select))
            bindings[key, kind] = field
            field.setMinimumHeight(26)
            grid.addWidget(field, row, 3)
            self.gesture_rows[key,kind] = (caption,field)
        grid.setColumnStretch(3, 1)
        self.cards[key] = frame
        return frame

    def apply_model(self, model):
        self.apply_view(getattr(self, "device", "click"), model, getattr(self, "di2_input", "buttons"),
                        getattr(self, "satellites", False))

    def apply_view(self, device, model, di2_input="buttons", satellites=False):
        """Show the cards of one controller: a Click model, or the Di2 levers or channels."""
        view = (device, model, di2_input, satellites)
        if getattr(self, "view", None) == view:
            return
        self.view = view
        self.device, self.model, self.di2_input, self.satellites = view
        from swift_click.core.settings import model_keys
        if device == "di2":
            places = DI2_PLACES[di2_input]
            keys = DI2_CHANNEL_KEYS if di2_input == "dfly" else tuple(
                key for key in DI2_BUTTON_KEYS if satellites or not key.endswith("_sat"))
        else:
            places = CARD_PLACES[model]
            keys = model_keys({"model": model})
        # Cards sit around the picture where the buttons are on the controller.
        for key, frame in self.cards.items():
            self.grid.removeWidget(frame)
            # Re-add before showing: a parentless card would open as its own window.
            row, column = places.get(key, (2, 0))
            self.grid.addWidget(frame, row, column, 1, 2, Qt.AlignmentFlag.AlignVCenter)
            frame.setVisible(key in keys)
        # The Click photo takes the free height; Di2 cards stack evenly beside the levers.
        self.grid.setRowStretch(1, 0 if device == "di2" else 1)
        self.grid.setRowStretch(5, 1 if device == "di2" else 0)
        self.photo.setVisible(device != "di2")
        self.di2_image.setVisible(device == "di2")
        self.di2_image.set_view(di2_input, satellites)
        if device != "di2":
            self.photo.set_source(*CONTROLLER_PHOTOS.get(model, CONTROLLER_PHOTOS["click_v2_right"]))

    def device_keys(self):
        """Keys of the controller shown, for Reset."""
        from swift_click.core.settings import CLICK_KEYS
        return DI2_KEYS if getattr(self, "device", "click") == "di2" else CLICK_KEYS

    def set_pressed(self, pressed):
        pressed = set(pressed)
        for key in pressed ^ self.pressed:
            frame = self.cards.get(key)
            if frame is not None:
                frame.setProperty("selected", key in pressed)
                frame.style().unpolish(frame)
                frame.style().polish(frame)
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
    layout.addLayout(heading)
    if subtitle:
        layout.addWidget(label(subtitle, "muted"))
    return page, layout


PAGE_DASHBOARD, PAGE_CONNECTIONS, _PAGE_RESERVED, PAGE_MOUSE, PAGE_BUTTONS, PAGE_GENERAL, PAGE_CREDITS, PAGE_CONTACT = range(8)
# Controller and MyWhoosh share one Connections page.
PAGE_MYWHOOSH = PAGE_CONTROLLER = PAGE_CONNECTIONS
PAGE_WINDOWS, PAGE_ROUTINES = 8,9
PAGE_SECTIONS = (0, 1, 1, 3, 2, 2, 2, 2, 3, 3)


def scroll_page(page):
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroll.setWidget(page)
    return scroll


def build_ui(w):
    from swift_click.ui.connection_help import CONTROLLER_STEPS, MYWHOOSH_STEPS, Disclosure, GuidePanel

    shell = QWidget()
    shell.setObjectName("shell")
    w.setCentralWidget(shell)
    outer = QVBoxLayout(shell)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(0)
    header = QFrame()
    header.setObjectName("header")
    header.setFixedHeight(64)
    nav = QHBoxLayout(header)
    nav.setContentsMargins(28, 0, 28, 0)
    nav.setSpacing(10)
    mark = ControllerImage("app-mark.png", "Swift Click")
    mark.setFixedSize(30, 30)
    nav.addWidget(mark)
    brand = label("Swift Click", "brand")
    brand.setWordWrap(False)
    nav.addWidget(brand)
    w.version_label = label(f"v{w.app_version}","version")
    w.version_label.setWordWrap(False)
    nav.addWidget(w.version_label, 0, Qt.AlignmentFlag.AlignVCenter)
    nav.addStretch()
    # Visible only while recording: the red dot and a one-click stop.
    w.recording_button = push("Stop recording", lambda: w.launch(w.toggle_recording()))
    w.recording_button.setObjectName("recording")
    w.recording_button.setProperty("i18nUserText", True)
    w.recording_button.setStyleSheet("QPushButton#recording{color:#ffffff;background:#d92b2b;border:none;"
                                     "border-radius:8px;padding:6px 12px;font-weight:600}"
                                     "QPushButton#recording:hover{background:#b82222}")
    w.recording_button.hide()
    nav.addWidget(w.recording_button, 0, Qt.AlignmentFlag.AlignVCenter)
    nav.addSpacing(6)
    w.pages = QStackedWidget()
    w.nav = [None]*4
    w.last_section_pages = {0: PAGE_DASHBOARD, 1: PAGE_CONTROLLER, 2: PAGE_BUTTONS, 3:PAGE_MOUSE}
    group = QFrame()
    group.setObjectName("navGroup")
    group_row = QHBoxLayout(group)
    group_row.setContentsMargins(4, 4, 4, 4)
    group_row.setSpacing(2)
    nav_icons = {0: "system", 1: "link", 3: "sparkle", 2: "settings"}
    for index, name in ((0,"Dashboard"),(1,"Connections"),(3,"Actions"),(2,"Settings")):
        item = push(name, lambda _=False, i=index: show_section(w, i))
        item.setObjectName("settingsNav" if index == 2 else "nav")
        item.setCheckable(True)
        item.setIcon(icon(nav_icons[index]))
        item.setIconSize(QSize(16,16))
        group_row.addWidget(item)
        w.nav[index] = item
    nav.addWidget(group, 0, Qt.AlignmentFlag.AlignVCenter)
    from swift_click.ui import about_view
    from swift_click.ui.icons import coffee_icon
    donate = about_view.donate_link()
    w.support_button = None
    if donate:
        # Ko-fi stays one click away but quiet: same frame and height as the navigation group.
        # Below 940 px only the mug shows, with the label as tooltip.
        support_group = QFrame()
        support_group.setObjectName("supportGroup")
        support_row = QHBoxLayout(support_group)
        support_row.setContentsMargins(4, 4, 4, 4)
        w.support_button = QToolButton()
        w.support_button.setObjectName("support")
        w.support_button.setText("Support")
        w.support_button.setToolTip("Support Swift Click on Ko-fi")
        w.support_button.setAccessibleName("Support Swift Click on Ko-fi")
        w.support_button.setIcon(coffee_icon())
        w.support_button.setIconSize(QSize(16, 16))
        w.support_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        w.support_button.setCursor(Qt.CursorShape.PointingHandCursor)
        w.support_button.clicked.connect(lambda: about_view.open_link(donate))
        nav.addSpacing(6)
        support_row.addWidget(w.support_button)
        nav.addWidget(support_group, 0, Qt.AlignmentFlag.AlignVCenter)
        w.support_compact = CompactSupport(w.support_button, w.version_label, header)
        header.installEventFilter(w.support_compact)
    outer.addWidget(header)
    w.subnav_frame = QFrame()
    w.subnav_frame.setObjectName("subnav")
    subnav = QHBoxLayout(w.subnav_frame)
    subnav.setContentsMargins(32, 6, 32, 6)
    w.subnav = {}
    for target, name in ((PAGE_BUTTONS, "Buttons"),
                         (PAGE_GENERAL, "General"), (PAGE_CREDITS, "Credits"), (PAGE_CONTACT, "Contact"),
                         (PAGE_MOUSE, "Mouse positions"),
                         (PAGE_WINDOWS,"Applications and media"),(PAGE_ROUTINES,"Routines")):
        item = push(name, lambda _=False, i=target: show_page(w, i))
        item.setObjectName("subnavButton")
        item.setCheckable(True)
        subnav.addWidget(item)
        w.subnav[target] = item
    subnav.addStretch()
    outer.addWidget(w.subnav_frame)
    w.recovery_notice = QFrame()
    w.recovery_notice.setObjectName("recoveryNotice")
    recovery_row = QHBoxLayout(w.recovery_notice)
    recovery_row.setContentsMargins(24, 12, 24, 12)
    recovery_row.addWidget(label("Some settings could not be loaded."), 1)
    recovery_row.addWidget(push("Open settings", lambda: show_page(w, PAGE_GENERAL)))
    w.recovery_notice.setVisible(bool(w.controller.config_error))
    outer.addWidget(w.recovery_notice)
    w.destination_choice = push("Choose destination", w.choose_destination)
    w.destination_choice.hide()
    outer.addWidget(w.destination_choice)
    outer.addWidget(w.pages, 1)

    w.session_button = push("Start session", w.start_session, True)
    page, box = make_page("Dashboard", action=w.session_button)
    from swift_click.ui.updates import build_update_notices
    build_update_notices(w, box)
    summary, summary_box = card()
    summary_box.setContentsMargins(28, 12, 28, 12)
    summary_box.setSpacing(0)
    w.dashboard_states = []
    w.dashboard_rows = []
    w.dashboard_dividers = []
    for index, name in enumerate(("Riding app", "Zwift Click", "Shimano Di2")):
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 20, 0, 20)
        from swift_click.ui.icons import badge
        picture = badge(("bike", "controller", "bike")[index])
        row.addWidget(picture)
        row.addSpacing(10)
        title = label(name, size=16)
        row.addWidget(title, 1)
        if index == 0:
            w.dashboard_app_badge, w.dashboard_app_name = picture, title
        state = label("Not connected")
        state.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(state)
        if index == 0:
            w.open_game_button = push("Open MyWhoosh",lambda:w.launch(w.open_mywhoosh()))
            w.open_game_button.setIcon(icon("open"))
            w.open_game_button.setIconSize(QSize(18,18))
            row.addSpacing(12)
            row.addWidget(w.open_game_button)
        w.dashboard_states.append(state)
        w.dashboard_rows.append(holder)
        summary_box.addWidget(holder)
        if index < 2:
            divider = QFrame()
            divider.setObjectName("separator")
            divider.setFixedHeight(1)
            summary_box.addWidget(divider)
            w.dashboard_dividers.append(divider)
    box.addWidget(summary)
    w.command_status = label("No command sent yet", "muted")
    box.addWidget(w.command_status)
    box.addStretch()
    w.pages.addWidget(page)

    page, box = make_page("Connections")
    from swift_click.ui.devices_view import build_devices, build_di2_card, build_di2_guide
    # Which controllers come first: the choice stays available at any time.
    box.addWidget(build_devices(w))
    # Controllers next: they are what the rider holds.
    surface, content = card()
    w.click_card = surface
    content.setContentsMargins(24, 22, 24, 22)
    content.setSpacing(14)
    line = QHBoxLayout()
    line.setSpacing(12)
    from swift_click.ui.icons import badge
    line.addWidget(badge("controller", 40))
    line.addSpacing(2)
    info = QVBoxLayout()
    info.setSpacing(2)
    w.model_title = label(MODEL_TITLES["click_v2_right"], size=16)
    info.addWidget(w.model_title)
    w.ble_status = label("Not connected", "muted")
    w.ble_status.setWordWrap(False)
    w.ble_details = label("", "muted")
    info.addWidget(w.ble_status)
    info.addWidget(w.ble_details)
    line.addLayout(info, 1)
    w.connect_button = push("Connect", lambda: w.launch(w.connect_ble()), True)
    w.connect_button.setToolTip("Press a button to wake the controller.")
    w.disconnect_button = push("Disconnect", lambda: w.launch(w.controller.stop_click()))
    w.maintenance = ToggleSwitch("Keep awake")
    w.maintenance.setChecked(w.controller.maintenance_allowed)
    w.maintenance.clicked.connect(w.choose_maintenance)
    line.addWidget(w.connect_button)
    line.addWidget(w.disconnect_button)
    content.addLayout(line)
    # Click V2 left pods need Zwift's daily server-signed unlock, so only the
    # right pod and the Click V1 are offered.
    from swift_click.ui.controls import ChoiceGroup
    choice = QHBoxLayout()
    choice.setSpacing(12)
    w.model_choice = ChoiceGroup(translate=True)
    w.model_choice.setAccessibleName("Controller")
    for text, value in (("Auto-detect", "auto"), ("Zwift Click V1", "click_v1"),
                        ("Zwift Click V2 · right side", "click_v2_right")):
        w.model_choice.addItem(text, value)
    w.model_choice.setCurrentIndex(max(0, w.model_choice.findData(w.controller.config.get("preferred_model", "auto"))))
    w.model_choice.currentIndexChanged.connect(lambda _: w.choose_preferred_model(w.model_choice.currentData()))
    choice.addWidget(w.model_choice, 1)
    w.forget_button = push("Forget this controller", w.forget_controller)
    w.forget_button.setToolTip("Clear the saved controller so the next Connect searches again.")
    choice.addWidget(w.forget_button)
    content.addLayout(choice)
    footer = QHBoxLayout()
    w.received_buttons = label("Button input · waiting for a connection", "muted")
    footer.addWidget(w.received_buttons, 1)
    footer.addWidget(w.maintenance)
    content.addLayout(footer)
    box.addWidget(surface)
    box.addWidget(build_di2_card(w))

    frame, items = card()
    items.setContentsMargins(24, 22, 24, 22)
    items.setSpacing(14)
    line = QHBoxLayout()
    line.setSpacing(12)
    w.app_badge = badge("bike", 40)
    line.addWidget(w.app_badge)
    line.addSpacing(2)
    info = QVBoxLayout()
    info.setSpacing(2)
    w.app_title = label("Riding app", size=16)
    info.addWidget(w.app_title)
    w.game_status = label("Not connected", "muted")
    info.addWidget(w.game_status)
    w.app_details = label("", "muted")
    w.app_details.hide()
    info.addWidget(w.app_details)
    w.route_status = label("", "muted")
    w.route_status.hide()
    info.addWidget(w.route_status)
    line.addLayout(info, 1)
    w.recover_button = push("Restore the app link", lambda: w.launch(w.recover_link()))
    w.recover_button.setObjectName("quiet")
    w.recover_button.setToolTip("Restore the app link")
    w.start_button = push("Connect", lambda: w.launch(w.start_link()), True)
    w.stop_button = push("Disconnect", lambda: w.launch(w.stop_link()))
    line.addWidget(w.start_button)
    line.addWidget(w.stop_button)
    items.addLayout(line)
    # One service at a time: Direct Connect would also show Swift Click among MyWhoosh's trainers.
    from swift_click.ui.app_link import SERVICE_CHOICES, choose_service, current_service
    from swift_click.ui.controls import ChoiceGroup
    w.service_choice = ChoiceGroup(translate=True)
    w.service_choice.setAccessibleName("Riding app")
    for text, value in SERVICE_CHOICES:
        w.service_choice.addItem(text, value)
    w.service_choice.setCurrentIndex(max(0, w.service_choice.findData(current_service(w.preferences))))
    w.service_choice.currentIndexChanged.connect(lambda _: choose_service(w, w.service_choice.currentData()))
    items.addWidget(label("App used", "muted"))
    items.addWidget(w.service_choice)
    w.game_hint = label("", "muted")
    w.game_hint.hide()
    items.addWidget(w.game_hint)
    items.addWidget(w.recover_button, alignment=Qt.AlignmentFlag.AlignLeft)
    box.addWidget(frame)

    box.addWidget(label("Guides", "eyebrow"))
    w.controller_guide = GuidePanel("controller", CONTROLLER_STEPS, title="Controller guide")
    box.addWidget(w.controller_guide)
    box.addWidget(build_di2_guide(w))
    w.game_guide = GuidePanel("mywhoosh", MYWHOOSH_STEPS, title="MyWhoosh guide")
    box.addWidget(w.game_guide)
    trouble = Disclosure("Connection trouble?")
    trouble.body.addWidget(label(
        "<b>Grey LAN:</b> check Direct Connect under Connectivity and allow Bonjour if MyWhoosh asks.<br>"
        "<b>No prompt:</b> start the Swift Click connection, then click the OpenBikeControl handlebar in MyWhoosh.<br>"
        "<b>Two devices:</b> use the same local network. If discovery fails, check the selected network and network permissions.<br>"
        "<b>Connected but not shifting:</b> check the controller, assignments under Settings → Buttons and Virtual Shifting in MyWhoosh.<br>"
        "<b>TrainingPeaks Virtual:</b> choose TrainingPeaks Virtual above, then pair Swift Click in the app's pairing screen."
    ))
    from swift_click.ui.controls import ChoiceGroup
    w.network = ChoiceGroup()
    w.network.setAccessibleName("Local network used for the riding app")
    w.network_panel = Disclosure("Network and diagnostics")
    w.network_panel.body.addWidget(label("Local network", "muted"))
    w.network_panel.body.addWidget(w.network)
    w.network_refresh = push("Refresh networks", w.load_networks)
    w.network_panel.body.addWidget(w.network_refresh, alignment=Qt.AlignmentFlag.AlignLeft)
    w.activity = QTextEdit()
    w.activity.setReadOnly(True)
    w.activity.setMaximumHeight(130)
    w.activity.setAccessibleName("Connection diagnostics")
    w.activity.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    w.network_panel.body.addWidget(w.activity)
    w.network_panel.body.addWidget(trouble)
    box.addWidget(w.network_panel)
    box.addStretch()
    w.pages.addWidget(scroll_page(page))
    # The former controller page slot stays reserved so other page indices keep their meaning.
    w.pages.addWidget(QWidget())

    from swift_click.ui.mouse_view import MousePage
    w.mouse_page = MousePage(w)
    w.pages.addWidget(w.mouse_page)

    from swift_click.ui.controls import ChoiceGroup
    w.buttons_device = ChoiceGroup(translate=True)
    w.buttons_device.setAccessibleName("Controller shown")
    for text, value in (("Zwift Click", "click"), ("Shimano Di2", "di2")):
        w.buttons_device.addItem(text, value)
    w.buttons_device.currentIndexChanged.connect(lambda _: w.refresh())
    page, box = make_page("Controller buttons", "", action=w.buttons_device)
    surface, content = card()
    content.setContentsMargins(20, 20, 20, 20)
    content.setSpacing(16)
    box.addWidget(surface, 1)
    w.bindings = {}
    w.editor = ControllerEditor(w.bindings, w)
    w.editor.restore.clicked.connect(w.restore_assignments)
    content.addWidget(w.editor, 1)
    w.pages.addWidget(page)

    from swift_click.ui.about_view import build_about_pages
    build_about_pages(w)
    from swift_click.ui.routine_view import RoutinesPage
    from swift_click.ui.window_catalog import WindowsPage
    w.windows_page = WindowsPage(w)
    w.routines_page = RoutinesPage(w)
    w.pages.addWidget(w.windows_page)
    w.pages.addWidget(w.routines_page)
    show_page(w, PAGE_DASHBOARD)


def show_section(w, section):
    show_page(w, w.last_section_pages[section])


def show_page(w, index):
    if index == PAGE_WINDOWS:
        w.windows_page.reload()
    elif index == PAGE_ROUTINES:
        w.routines_page.reload()
    section = PAGE_SECTIONS[index]
    w.last_section_pages[section] = index
    w.pages.setCurrentIndex(index)
    for i, item in enumerate(w.nav):
        item.setChecked(i == section)
    w.subnav_frame.setVisible(any(PAGE_SECTIONS[t] == section for t in w.subnav))
    for target, item in w.subnav.items():
        item.setVisible(PAGE_SECTIONS[target] == section)
        item.setChecked(target == index)


def refresh_capture(w):
    capture = getattr(w, "capture", None)
    if capture is None:
        return
    recording = capture.recording_since is not None
    if recording:
        from swift_click.ui.capture_badge import elapsed_text
        text = "● " + tr("Stop recording") + " · " + elapsed_text(capture.recording_seconds())
        if w.recording_button.text() != text:
            w.recording_button.setText(text)
            w.recording_button.setAccessibleName(text)
    w.recording_button.setVisible(recording)
    if hasattr(w, "capture_settings"):
        w.capture_settings.refresh()


def refresh_ui(w):
    refresh_capture(w)
    model = w.controller.config.get("model", "click_v2_right")
    w.editor.apply_model(model)
    w.model_title.setText(MODEL_TITLES.get(model, MODEL_TITLES["click_v2_right"]))
    # Keep-awake was qualified on the right Click V2 only.
    w.maintenance.setVisible(model == "click_v2_right")
    w.destination_choice.setVisible(w.controller.windows.pending_choice is not None)
    w.recover_button.setEnabled(not w.recovering_link and not w.stopping and not w.closing)
    w.command_status.setText(w.controller.last_command or "No command sent yet")
    w.command_status.setStyleSheet("color:" + color("danger" if w.controller.last_command_error else "muted"))
    w.recovery_notice.setVisible(bool(w.controller.config_error))
    if w.routines_page.rendered_language != language():
        w.routines_page.reload()
    if w.windows_page.rendered_language != language():
        w.windows_page.reload()
    if w.windows_page.opening:
        w.windows_page.set_result(w.controller.windows.result)
    if w.routines_page.testing:
        w.routines_page.result.setText(w.controller.windows.result)
    w.open_game_button.setEnabled(not w.opening_game and not w.closing)
    w.open_game_button.setText("Opening…" if w.opening_game else "Open MyWhoosh")
    w.service_choice.setEnabled(not w.stopping and not w.recovering_link)
    running = bool(w.service_task and not w.service_task.done())
    w.start_button.setEnabled(not running and not w.stopping)
    w.start_button.setText(
        "Connection started" if w.is_ready else "Connecting…" if running else "Connect"
    )
    w.stop_button.setEnabled(running and not w.stopping)
    w.network.setEnabled(not running)
    w.network_refresh.setEnabled(not running)
    from swift_click.ui.app_link import refresh_app_card
    connected = refresh_app_card(w, running)
    status = w.controller.status()
    ble = (
        "Connected"
        if status["connected"]
        else "Searching…"
        if w.controller.task and not w.controller.task.done()
        else "Not connected"
    )
    w.ble_status.setText(ble)
    w.dashboard_states[1].setText(ble)
    w.ble_status.setToolTip(status["state"])
    battery = f"Battery {status['battery']}%" if status["battery"] is not None else ""
    w.ble_details.setText(
        "   ·   ".join(filter(None, (w.controller.oad_status, battery)))
        if status["connected"]
        else ""
    )
    w.ble_details.setVisible(bool(w.ble_details.text()))
    busy = status["running"] or status["connected"]
    stopping = w.controller.shutdown_lock.locked()
    from swift_click.ui.devices_view import controllers_busy, refresh_devices
    any_busy, all_connected = controllers_busy(w, status)
    w.session_button.setEnabled(
        not (w.stopping or stopping or w.connecting_ble or getattr(w, "connecting_di2", False)
             or (running and any_busy))
    )
    w.session_button.setText(
        "Session connected"
        if connected and all_connected
        else "Connecting…"
        if running and any_busy
        else "Start session"
    )
    # Changes apply on the live link too; only the exit at Disconnect must not race.
    w.maintenance.setEnabled(not stopping)
    w.connect_button.setEnabled(not (busy or w.connecting_ble or stopping))
    w.connect_button.setText("Searching…" if w.connecting_ble else "Connect")
    w.disconnect_button.setEnabled(busy and not stopping)
    idle = not (busy or w.connecting_ble or stopping or w.controller.oad_pending)
    w.model_choice.setEnabled(idle)
    w.forget_button.setEnabled(idle and bool(w.controller.config["address"]))
    for field, active in (
        (w.game_status, connected),
        (w.dashboard_states[0], connected),
        (w.ble_status, status["connected"]),
        (w.dashboard_states[1], status["connected"]),
    ):
        status_color = color("success" if active else "muted")
        if field.property("statusColor") != status_color:
            field.setStyleSheet(f"color:{status_color};font-weight:500")
            field.setProperty("statusColor", status_color)
    refresh_devices(w, status)
    w.editor.set_pressed(set(status["pressed"]) | set(status["di2"]["pressed"]))
    if w.editor.settings.currentIndex() == 1 and w.editor.rendered_language != language():
        w.editor.refresh_usage()
        w.editor.update_pending()
        if w.editor.pick_pages.currentIndex() == 2:
            w.editor.show_positions()
    w.received_buttons.setVisible(status["connected"] and bool(status["pressed"] or status["last_pressed"]))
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
