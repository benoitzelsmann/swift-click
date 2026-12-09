"""Everyday actions compiled into the existing, inspectable routine format."""
import copy
import uuid

from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from swift_click.ui.desktop import label, push
from swift_click.core.destinations import protected_game
from swift_click.core.i18n import tr
from swift_click.core.settings import role_ref, step_problem
from swift_click.ui.controls import ChoiceGroup

TEMPLATES = (("show", "Show a medium"), ("game", "Return to {app}"),
             ("switch", "Switch game and medium"), ("click", "Click then return to {app}"))


def template_title(title):
    """A template's English title, naming the riding app in use (MyWhoosh or TPV)."""
    from swift_click.core import riding_app
    return title.format(app=riding_app.name())


def template_steps(kind, medium, point, config):
    game = role_ref(config, 'mywhoosh')
    if kind == 'show':
        return [{'action':'open', 'window_id':medium}]
    if kind == 'game':
        return [{'action':'activate', 'window_id':game}]
    if kind == 'switch':
        return [{'action':'switch', 'window_id':game, 'other_window_id':medium}]
    if kind == 'click':
        return [{'action':'open', 'window_id':medium}, {'action':'click', 'window_id':medium, 'position_id':point},
                {'action':'activate', 'window_id':game}]
    raise ValueError('Unknown action template')


class SimpleRoutine(QWidget):
    def __init__(self, page):
        super().__init__()
        self.page = page
        box = QVBoxLayout(self)
        box.addWidget(label('Simple actions', size=20))
        box.addWidget(label('Pick an action, then assign it to a button.', 'muted'))
        self.kind = ChoiceGroup()
        self.kind.setAccessibleName('Action template')
        for ident, title in TEMPLATES:
            self.kind.addItem(template_title(title), ident)
        box.addWidget(self.kind)
        self.medium = ChoiceGroup()
        self.medium.setAccessibleName('Media destination')
        box.addWidget(self.medium)
        self.point = ChoiceGroup()
        self.point.setAccessibleName('Saved click position')
        box.addWidget(self.point)
        self.name = QLineEdit()
        self.name.setMaxLength(60)
        self.name.setAccessibleName('Action name')
        self.name.setPlaceholderText('Action name')
        box.addWidget(self.name)
        self.summary = label('', 'muted')
        box.addWidget(self.summary)
        box.addStretch()
        row = QHBoxLayout()
        row.addWidget(push('Cancel', page.finish))
        row.addStretch()
        self.save = push('Save action', self.persist, True)
        row.addWidget(self.save)
        box.addLayout(row)
        self.kind.currentIndexChanged.connect(self.changed)
        self.medium.currentIndexChanged.connect(self.changed)
        self.point.currentIndexChanged.connect(self.changed)
        self.name.textChanged.connect(self.changed)

    def load(self):
        cfg = self.page.config()
        for index, (_, title) in enumerate(TEMPLATES):
            self.kind.setItemText(index, tr(template_title(title)))
        self.medium.clear()
        for ref, target in cfg['windows'].items():
            if not protected_game(target, cfg, ref):
                self.medium.addItem(target['name'], ref)
        self.point.clear()
        for ref, point in cfg['positions'].items():
            self.point.addItem(point['name'], ref)
        self.name.clear()
        self.name.setModified(False)
        self.changed()

    def steps(self):
        return template_steps(self.kind.currentData(), self.medium.currentData(), self.point.currentData(), self.page.config())

    def changed(self, *_):
        kind = self.kind.currentData()
        self.medium.setVisible(kind != 'game')
        self.point.setVisible(kind == 'click')
        problem = next((p for s in self.steps() if (p := step_problem(s, self.page.config()))), '')
        from swift_click.core import riding_app
        self.summary.setText(tr(problem or '{app} stays open.'.format(app=riding_app.name())))
        self.save.setEnabled(not problem)

    def persist(self):
        cfg = copy.deepcopy(self.page.config())
        steps = self.steps()
        if any(step_problem(s, cfg) for s in steps):
            self.changed()
            return
        ident = str(uuid.uuid4())
        name = self.name.text().strip() or self.kind.currentText()
        if not self.name.text().strip() and self.kind.currentData() != 'game':
            name += ' · ' + self.medium.currentText()
        cfg['routines'][ident] = {'name':name[:60], 'steps':steps, 'return':False}
        try:
            self.page.owner.controller.save(cfg)
            self.page.ident = ident
            self.page.finish()
        except (ValueError, OSError) as exc:
            self.summary.setText(str(exc))
