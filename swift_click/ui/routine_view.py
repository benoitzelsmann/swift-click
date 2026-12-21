"""Linear visual routine editor using previously saved windows and positions."""
import asyncio
import copy
import threading
import uuid

from PySide6.QtCore import QPoint, QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from swift_click.ui.desktop import card, label, make_page, push
from swift_click.ui.flow_widgets import SYMBOLS, ActionChoice, FlowList, step_text
from swift_click.core.i18n import apply_widgets, language, tr
from swift_click.core.settings import STEP_ACTIONS, routine_steps, step_problem
from swift_click.ui.controls import (
    CatalogList,
    NumericDoubleSpin,
    SelectionList,
    ToggleSwitch,
    confirm_dialog,
    number_stepper,
)
from swift_click.ui.icons import application_icon, badge, icon


class RoutinesPage(QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.ident = None
        self.rendered_language = None
        self.editing_row = None
        self.pending_step = None
        self.insert_row = None
        self.testing = False
        self.test_stop = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        toolbar = QWidget()
        tools = QHBoxLayout(toolbar)
        tools.setContentsMargins(0,0,0,0)
        # In a narrow window, Advanced routines keeps only its symbol so the header still fits.
        self.advanced = push("Advanced routines", self.new, folding=True)
        tools.addWidget(self.advanced)
        tools.addWidget(push("New action", self.new_simple, True))
        page,body = make_page("Routines",action=toolbar)
        self.heading = body.itemAt(0).layout()
        self.page_margins = body.contentsMargins()
        outer.addWidget(page)
        surface,content = card()
        content.setContentsMargins(16,12,16,12)
        content.setSpacing(8)
        body.addWidget(surface,1)
        self.stack = QStackedWidget()
        content.addWidget(self.stack,1)
        catalogue = QWidget()
        box = QVBoxLayout(catalogue)
        box.setContentsMargins(0,0,0,0)
        self.list = CatalogList()
        self.list.setAccessibleName("Saved routines")
        self.list.currentItemChanged.connect(self.selection)
        self.list.itemDoubleClicked.connect(self.edit_item)
        from swift_click.ui.controls import CatalogSearch
        self.search = CatalogSearch(self.list, "Search routines")
        box.addWidget(self.search)
        box.addWidget(self.list,1)
        self.empty = QWidget()
        empty = QVBoxLayout(self.empty)
        empty.addStretch()
        empty.addWidget(badge("routine",56),alignment=Qt.AlignmentFlag.AlignCenter)
        nothing = label("No saved routines","muted")
        nothing.setWordWrap(False)
        empty.addWidget(nothing,alignment=Qt.AlignmentFlag.AlignCenter)
        empty.addStretch()
        box.addWidget(self.empty,1)
        controls = QHBoxLayout()
        self.edit_button = push("Edit",self.edit)
        self.test = push("Test",lambda:owner.launch(self.run()))
        self.duplicate_button = push("Duplicate",self.duplicate)
        self.delete = push("Delete",self.remove)
        self.stop_button = push("Stop",self.stop_test)
        self.stop_button.hide()
        for widget in (self.edit_button,self.duplicate_button,self.test,self.stop_button,self.delete):
            controls.addWidget(widget)
        controls.addStretch()
        box.addLayout(controls)
        self.stack.addWidget(catalogue)
        editor = QWidget()
        edit = QVBoxLayout(editor)
        edit.setContentsMargins(0,0,0,0)
        edit.setSpacing(8)
        self.name = QLineEdit()
        self.name.setMaxLength(60)
        self.name.setAccessibleName("Routine name")
        self.name.setPlaceholderText("Routine name")
        self.name.setMinimumHeight(46)
        self.name.setObjectName("routineName")
        self.name.textChanged.connect(self.update_controls)
        edit.addWidget(self.name)
        columns = QHBoxLayout()
        columns.setSpacing(14)
        diagram = QVBoxLayout()
        head = QHBoxLayout()
        head.addWidget(label("Sequence",size=16),1)
        diagram.addLayout(head)
        self.flow = FlowList(lambda:owner.controller.config)
        self.flow.currentRowChanged.connect(self.show_step)
        self.flow.itemClicked.connect(lambda item:self.show_step(self.flow.row(item)))
        self.flow.itemActivated.connect(lambda item:self.show_step(self.flow.row(item)))
        self.flow.model().rowsMoved.connect(self.reordered)
        self.flow.actionDropped.connect(self.add_action)
        diagram.addWidget(self.flow,1)
        order = QHBoxLayout()
        self.up_button = push("",lambda:self.move(-1))
        self.up_button.setAccessibleName("Move step up")
        self.up_button.setIcon(icon("arrow_up"))
        self.down_button = push("",lambda:self.move(1))
        self.down_button.setAccessibleName("Move step down")
        self.down_button.setIcon(icon("arrow_down"))
        self.remove_step_button = push("Remove",self.remove_step)
        for widget in (self.up_button,self.down_button,self.remove_step_button):
            widget.setMinimumHeight(36)
            order.addWidget(widget)
        self.up_button.setMinimumWidth(46)
        self.down_button.setMinimumWidth(46)
        order.addStretch()
        diagram.addLayout(order)
        columns.addLayout(diagram,3)
        self.panels = QStackedWidget()
        self.panels.setMinimumWidth(230)
        self.panels.setMaximumWidth(340)
        columns.addWidget(self.panels,2)
        chooser = QWidget()
        choices = QVBoxLayout(chooser)
        choices.setContentsMargins(0,0,0,0)
        choices.addWidget(label("Actions",size=16))
        grid = QGridLayout()
        grid.setSpacing(7)
        short = {"open":"Open","activate":"Activate","minimize":"Minimize","close":"Close",
                 "switch":"Switch","click":"Click","seek_back":"Back","seek_forward":"Forward","wait":"Wait"}
        self.action_buttons = []
        for index,action in enumerate(STEP_ACTIONS):
            button = ActionChoice(short[action],action)
            button.clicked.connect(lambda _=False,a=action:self.add_action(a))
            self.action_buttons.append(button)
            button.setObjectName("choice")
            button.setIcon(icon(SYMBOLS[action]))
            button.setAccessibleName(STEP_ACTIONS[action])
            grid.addWidget(button,index//2,index%2)
        choices.addLayout(grid)
        choices.addStretch()
        self.panels.addWidget(chooser)
        props = QWidget()
        prop = QVBoxLayout(props)
        prop.setContentsMargins(0,0,0,0)
        prop.setSpacing(10)
        self.step_title = label("",size=16)
        prop.addWidget(self.step_title)
        self.window_button = push("Choose a window",lambda:self.pick("window_id"))
        self.other_button = push("Choose a window",lambda:self.pick("other_window_id"))
        self.position_button = push("Choose a position",lambda:self.pick("position_id"))
        for widget in (self.window_button,self.other_button,self.position_button):
            widget.setProperty("i18nUserText",True)
            widget.setProperty("i18nUserAccessible",True)
            prop.addWidget(widget)
        self.seconds = NumericDoubleSpin()
        self.seconds.setRange(.1,10.)
        self.seconds.setSingleStep(.1)
        self.seconds.setDecimals(1)
        self.seconds.setSuffix(' s')
        self.seconds.setAccessibleName("Wait in seconds")
        self.seconds.valueChanged.connect(self.set_seconds)
        self.wait_control,self.wait_down,self.wait_up=number_stepper(self.seconds,'Wait in seconds')
        prop.addWidget(self.wait_control)
        self.step_note = label("")
        self.step_note.setStyleSheet("font-size:13px")
        prop.addWidget(self.step_note)
        prop.addStretch()
        prop.addWidget(push("Cancel action",self.choose_action))
        self.apply_step_button = push("Confirm action",self.apply_step,True)
        prop.addWidget(self.apply_step_button)
        self.panels.addWidget(props)
        picks = QWidget()
        pick = QVBoxLayout(picks)
        pick.setContentsMargins(0,0,0,0)
        self.pick_title = label("",size=16)
        pick.addWidget(self.pick_title)
        self.target_choices = SelectionList()
        self.target_choices.setIconSize(QSize(26,26))
        self.target_choices.itemClicked.connect(self.picked)
        self.target_choices.itemActivated.connect(self.picked)
        pick.addWidget(self.target_choices,1)
        pick.addWidget(push("Back",lambda:self.panels.setCurrentIndex(1)))
        self.panels.addWidget(picks)
        edit.addLayout(columns,1)
        # Destinations missing or open more than once right now: the routine would stop or ask.
        self.readiness = label("","warning")
        self.readiness.setWordWrap(True)
        self.readiness.setAccessibleName("Routine warnings")
        self.readiness.hide()
        self.readiness_key = None
        edit.addWidget(self.readiness)
        footer = QHBoxLayout()
        self.return_previous = ToggleSwitch("Return to starting window")
        self.return_previous.toggled.connect(self.update_controls)
        footer.addWidget(self.return_previous)
        footer.addStretch()
        footer.addWidget(push("Cancel",self.finish))
        self.save = push("Save",self.persist,True)
        footer.addWidget(self.save)
        edit.addLayout(footer)
        self.stack.addWidget(editor)
        from swift_click.ui.simple_routines import SimpleRoutine
        self.simple = SimpleRoutine(self)
        self.stack.addWidget(self.simple)
        self.result = label("","muted")
        self.result.hide()
        content.addWidget(self.result)
        self.new()
        self.stack.setCurrentIndex(0)

    def fit_header(self):
        """Fold Advanced routines to its symbol when the header would not fit at full length."""
        button = self.advanced
        full = self.heading.sizeHint().width() + (button.sizeHint().width() - button.width() if button.folded() else 0)
        # Measured against the window: a header too wide would otherwise widen the page itself.
        visible = min(self.width(), self.window().width() - self.mapTo(self.window(), QPoint(0, 0)).x())
        room = visible - self.page_margins.left() - self.page_margins.right()
        button.fold(full > room)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_header()

    def config(self):
        return self.owner.controller.config

    def reload(self, selected=None):
        self.rendered_language = language()
        selected = selected or self.ident
        self.list.blockSignals(True)
        self.list.clear()
        for ident,routine in self.config()["routines"].items():
            steps = routine_steps(routine,self.config())
            invalid = any(step_problem(step,self.config()) for step in steps)
            summary = tr("Needs configuration") if invalid else (
                tr("1 action") if len(steps) == 1 else tr("{count} actions").format(count=len(steps)))
            if steps:
                summary += " · " + step_text(steps[0],self.config())[0]
                if len(steps) > 1:
                    summary += " → " + step_text(steps[-1],self.config())[0]
            self.list.addItem(routine["name"]+"\n"+summary)
            item = self.list.item(self.list.count()-1)
            item.setIcon(icon("routine"))
            item.setData(Qt.ItemDataRole.UserRole,ident)
            if ident == selected:
                self.list.setCurrentItem(item)
        self.list.blockSignals(False)
        self.search.apply_filter()
        self.list.setVisible(bool(self.list.count()))
        self.empty.setVisible(not self.list.count())
        if self.stack.currentIndex() == 0:
            self.selection(self.list.currentItem())
        else:
            self.flow.viewport().update()
            self.refresh_step()
        self.update_controls()

    def selection(self, item, _previous=None):
        if self.stack.currentIndex() != 0:
            return
        self.ident = item.data(Qt.ItemDataRole.UserRole) if item else None
        self.update_controls()

    def new(self):
        if self.testing:
            return
        self.ident = None
        if hasattr(self,"result"):
            self.result.hide()
        self.name.clear()
        self.flow.set_steps([])
        self.return_previous.setChecked(False)
        self.choose_action()
        self.stack.setCurrentIndex(1)
        self.update_controls()

    def new_simple(self):
        if self.testing:
            return
        self.simple.load()
        self.stack.setCurrentIndex(2)
        self.owner.refresh()

    def edit(self):
        if not self.ident or self.testing:
            return
        routine = self.config()["routines"][self.ident]
        self.result.hide()
        self.name.setText(routine["name"])
        self.flow.set_steps(routine_steps(routine,self.config()))
        self.return_previous.setChecked(routine["return"])
        self.choose_action()
        self.stack.setCurrentIndex(1)
        self.update_controls()

    def duplicate(self):
        if self.testing or self.ident not in self.config()["routines"]:
            return
        source = copy.deepcopy(self.config()["routines"][self.ident])
        self.new()
        suffix = tr(" (copy)")
        self.name.setText(source["name"][:60-len(suffix)] + suffix)
        self.flow.set_steps(routine_steps(source, self.config()))
        self.return_previous.setChecked(source["return"])
        self.update_controls()
        self.name.setFocus()
        self.name.selectAll()

    def edit_item(self, item):
        self.selection(item)
        self.edit()

    def choose_action(self):
        self.pending_step = None
        self.insert_row = None
        self.editing_row = None
        self.panels.setCurrentIndex(0)
        self.update_controls()

    def add_action(self, action, row=None):
        if self.flow.count() >= 32:
            return
        self.flow.setCurrentRow(-1)
        self.editing_row = None
        self.insert_row = row
        self.pending_step = {"action":action,"seconds":.5} if action == "wait" else {"action":action,"window_id":None}
        if action == "switch": self.pending_step["other_window_id"] = None
        if action == "click": self.pending_step["position_id"] = None
        self.refresh_step()
        self.panels.setCurrentIndex(1)

    def show_step(self, row):
        if row < 0 or not hasattr(self,"panels"):
            return
        self.editing_row = row
        self.pending_step = copy.deepcopy(self.flow.item(row).data(Qt.ItemDataRole.UserRole))
        self.refresh_step()
        self.panels.setCurrentIndex(1)

    def refresh_step(self):
        if not self.pending_step:
            return
        step = self.pending_step
        action = step["action"]
        self.step_title.setText(tr(STEP_ACTIONS[action]))
        for field,button in (("position_id",self.position_button),("window_id",self.window_button),("other_window_id",self.other_button)):
            button.setVisible(field in step)
            source = self.config()["positions" if field == "position_id" else "windows"]
            target = source.get(step.get(field))
            text = target["name"] if target else tr("Choose a position" if field == "position_id" else "Choose a window")
            button.setAccessibleName(text)
            button.setIcon(icon("position") if field == "position_id" else application_icon(target["path"]) if target else icon("window"))
        self.fit_targets()
        # A panel just opened gives its buttons their width at the next turn.
        QTimer.singleShot(0, self, self.fit_targets)
        self.wait_control.setVisible(action == "wait")
        if action == "wait":
            self.seconds.blockSignals(True)
            self.seconds.setValue(step["seconds"])
            self.seconds.blockSignals(False)
            self.update_wait_buttons()
        notes = {"close":"Normal close: the application's confirmation dialogs remain active.",
                 "seek_back":"Keep the video player focused in the browser.",
                 "seek_forward":"Keep the video player focused in the browser."}
        self.step_note.setText(notes.get(action,""))
        apply_widgets(self.step_note)
        self.step_note.setVisible(bool(self.step_note.text()))
        self.apply_step_button.setEnabled(not step_problem(step,self.config()))
        self.update_controls()

    def fit_targets(self):
        """End a long name with "…" inside its button: symbol, padding and border take 54 px."""
        for button in (self.position_button,self.window_button,self.other_button):
            button.setText(button.fontMetrics().elidedText(button.accessibleName(),Qt.TextElideMode.ElideRight,max(120,button.width()-54)))

    def set_seconds(self, value):
        if self.pending_step and self.pending_step["action"] == "wait":
            self.pending_step["seconds"] = value
            self.update_wait_buttons()
            self.update_controls()

    def update_wait_buttons(self):
        self.wait_down.setEnabled(self.seconds.value() > self.seconds.minimum())
        self.wait_up.setEnabled(self.seconds.value() < self.seconds.maximum())

    def pick(self, field):
        self.pick_field = field
        positions = field == "position_id"
        self.pick_title.setText("Mouse positions" if positions else "Windows")
        self.target_choices.clear()
        for ident,target in self.config()["positions" if positions else "windows"].items():
            if self.pending_step["action"] in ("minimize", "close") and target.get("tab_match"):
                continue
            self.target_choices.addItem(target["name"])
            item = self.target_choices.item(self.target_choices.count()-1)
            item.setData(Qt.ItemDataRole.UserRole,ident)
            item.setIcon(icon("position") if positions else application_icon(target["path"]))
        self.panels.setCurrentIndex(2)
        if not self.target_choices.count():
            self.pick_title.setText("Create a mouse position first under Mouse positions." if positions else "Add an application first under Applications and media.")
        apply_widgets(self.pick_title)
        self.target_choices.setFocus()

    def picked(self, item):
        ident = item.data(Qt.ItemDataRole.UserRole)
        self.pending_step[self.pick_field] = ident
        if self.pick_field == "position_id" and not self.pending_step["window_id"]:
            window_id = self.config()["positions"][ident].get("window_id")
            if window_id in self.config()["windows"]:
                self.pending_step["window_id"] = window_id
        self.refresh_step()
        self.panels.setCurrentIndex(1)

    def apply_step(self):
        if not self.pending_step or step_problem(self.pending_step,self.config()):
            return
        row = self.editing_row
        if row is None:
            row = self.flow.count() if self.insert_row is None else min(self.insert_row,self.flow.count())
            self.flow.insert_step(row,self.pending_step)
        else:
            self.flow.set_step(row,self.pending_step)
        self.flow.blockSignals(True)
        self.flow.setCurrentRow(row)
        self.flow.blockSignals(False)
        self.flow.scrollToItem(self.flow.item(row))
        self.choose_action()

    def move(self, delta):
        row = self.flow.currentRow()
        if row < 0 or not 0 <= row+delta < self.flow.count():
            return
        item = self.flow.takeItem(row)
        self.flow.insertItem(row+delta,item)
        self.flow.setCurrentRow(row+delta)
        self.update_controls()

    def reordered(self, *_):
        self.show_step(self.flow.currentRow())
        self.flow.viewport().update()
        self.update_controls()

    def remove_step(self):
        row = self.flow.currentRow()
        if row >= 0:
            self.flow.takeItem(row)
            self.choose_action()

    def showEvent(self, event):
        super().showEvent(event)
        self.readiness_key = None  # tabs may have been opened or closed meanwhile
        self.update_controls()
        # The language may have changed while the page was hidden: measure once it is laid out.
        QTimer.singleShot(0, self.fit_header)

    def schedule_readiness(self):
        key = repr((self.flow.steps(), self.config()["windows"]))
        if key == self.readiness_key or not hasattr(self, "readiness"):
            return
        self.readiness_key = key
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return
        self.owner.launch(self.check_readiness(key))

    async def check_readiness(self, key):
        """Warn about steps whose tab or window is missing or shown several times."""
        from swift_click.system.browser_tabs import list_tabs
        from swift_click.system.destination_check import presence, routine_warnings
        steps = self.flow.steps()
        windows = copy.deepcopy(self.config()["windows"])
        refs = {ref for step in steps for ref in (step.get("window_id"), step.get("other_window_id")) if ref in windows}
        native = self.owner.controller.windows.native

        def measure():
            live = native.list()
            cache = {}

            def read(window):
                if window.handle not in cache:
                    cache[window.handle] = [tab["title"] for tab in list_tabs(window.handle)]
                return cache[window.handle]
            return {ref: presence(windows[ref], live, read) for ref in refs}
        try:
            counts = await asyncio.to_thread(measure) if refs else {}
        except (RuntimeError, OSError):
            counts = {}
        if key != self.readiness_key:
            return
        self.show_warnings(routine_warnings(steps, windows, counts))

    def show_warnings(self, warnings):
        self.readiness.setText("\n".join("⚠ " + tr(text) for text in warnings))
        self.readiness.setVisible(bool(warnings))

    def update_controls(self, *_):
        if not hasattr(self,"save"):
            return
        self.schedule_readiness()
        steps = self.flow.steps()
        dirty = self.pending_step is not None and (self.editing_row is None or self.editing_row >= len(steps) or self.pending_step != steps[self.editing_row])
        valid = bool(self.name.text().strip()) and bool(steps) and not any(step_problem(step,self.config()) for step in steps)
        self.save.setEnabled(valid and not dirty and not self.testing)
        selected = self.ident in self.config()["routines"]
        self.edit_button.setEnabled(selected and not self.testing)
        self.duplicate_button.setEnabled(selected and not self.testing)
        self.delete.setEnabled(selected and not self.testing)
        for button in (self.edit_button,self.duplicate_button,self.test,self.delete):
            button.setVisible(bool(self.config()["routines"]))
        routine = self.config()["routines"].get(self.ident)
        self.test.setEnabled(selected and not self.testing and not any(step_problem(s,self.config()) for s in routine_steps(routine,self.config())) if routine else False)
        self.stop_button.setVisible(self.testing)
        self.test.setText("Running…" if self.testing else "Test")
        for button in self.action_buttons:
            button.setEnabled(len(steps) < 32)
        row = self.flow.currentRow()
        self.up_button.setEnabled(row > 0)
        self.down_button.setEnabled(0 <= row < len(steps)-1)
        self.remove_step_button.setEnabled(row >= 0)
        switches = bool(steps) and steps[-1]["action"] == "switch"
        if switches and self.return_previous.isChecked():
            self.return_previous.blockSignals(True)
            self.return_previous.setChecked(False)
            self.return_previous.blockSignals(False)
        self.return_previous.setVisible(not switches)

    def draft(self):
        return {"name":self.name.text().strip(),"steps":self.flow.steps(),"return":self.return_previous.isChecked()}

    def persist(self):
        if not self.save.isEnabled():
            return
        cfg = copy.deepcopy(self.config())
        ident = self.ident or str(uuid.uuid4())
        cfg["routines"][ident] = self.draft()
        try:
            self.owner.controller.save(cfg)
            self.ident = ident
            self.stack.setCurrentIndex(0)
            self.reload(ident)
            self.owner.load_bindings()
            self.result.setText("Saved")
        except (ValueError,OSError) as exc:
            self.result.setText(str(exc))
            self.result.show()

    def finish(self):
        self.pending_step = None
        self.stack.setCurrentIndex(0)
        self.reload(self.ident)

    async def run(self):
        if self.testing or not self.ident:
            return
        self.testing = True
        self.result.show()
        self.test_stop = threading.Event()
        self.update_controls()
        try:
            service = self.owner.controller.windows
            completed = await service.run({"action":"routine","routine_id":self.ident},copy.deepcopy(self.config()),
                                          self.test_stop,resume_switch=True)
            self.result.setText(service.result if completed else "Cancelled")
        except (RuntimeError,OSError) as exc:
            self.result.setText(str(exc))
        finally:
            self.testing = False
            self.test_stop = None
            self.update_controls()

    def stop_test(self):
        if self.test_stop:
            self.test_stop.set()

    def remove(self):
        if not self.ident or not confirm_dialog(self,"Delete routine","Delete this routine? Its assignments will become None.",accept="Delete"):
            return
        cfg = copy.deepcopy(self.config())
        del cfg["routines"][self.ident]
        for mapping in cfg["buttons"].values():
            for gesture,binding in mapping.items():
                if isinstance(binding,dict) and binding.get("routine_id") == self.ident:
                    mapping[gesture] = "none"
        try:
            self.owner.controller.save(cfg)
        except (ValueError, OSError) as exc:
            self.owner.show_error(str(exc))
            return
        self.ident = None
        self.reload()
        self.owner.load_bindings()
