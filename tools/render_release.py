"""Render and check the desktop with isolated data, without Bluetooth or system input."""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
parser = argparse.ArgumentParser()
parser.add_argument("--output", required=True)
parser.add_argument("--theme", choices=("light", "dark"), default="light")
args = parser.parse_args()
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

with tempfile.TemporaryDirectory() as data:
    os.environ["SWIFT_CLICK_DATA_DIR"] = data
    from unittest.mock import patch

    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication

    from swift_click.app import MainWindow
    from swift_click.ui.desktop import (
        PAGE_BUTTONS,
        PAGE_MOUSE,
        PAGE_RIDING_APP,
        PAGE_ROUTINES,
        PAGE_WINDOWS,
        STYLE,
        show_page,
    )
    from swift_click.core.settings import GESTURES
    from tests.test_positions import point
    from swift_click.system.window_actions import Window
    sample_point = "27f56454-3704-405d-9b8e-7a39f8d09aad"
    qt = QApplication([])
    qt.setStyle("Fusion")
    qt.setStyleSheet(STYLE)
    # The offscreen Qt platform has no Windows font discovery of its own.
    for font in ("segoeui.ttf", "segoeuib.ttf"):
        path = Path("C:/Windows/Fonts") / font
        if path.is_file():
            QFontDatabase.addApplicationFont(str(path))
    w = MainWindow(auto_start=False)
    w.timer.stop()
    w.change_appearance(args.theme)
    w.controller.config['windows'] = {'mywhoosh':{'name':'MyWhoosh','path':'C:/Games/MyWhoosh.exe','title':'MyWhoosh'},'video':{'name':'YouTube · Edge','path':'C:/Browser/msedge.exe','title':'YouTube'}}
    w.controller.config['positions'][sample_point] = dict(point(),name='Ignorer YouTube')
    w.mouse_page.reload(sample_point)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    reports = []
    for code in ("en", "fr"):
        w.change_language(code)
        for size in ((760,620), (940,740)):
            w.resize(*size)
            w.show()
            for page in range(w.pages.count()):
                show_page(w,page)
                qt.processEvents()
                for control in w.nav.values():
                    if control.isVisible() and not w.rect().contains(control.mapTo(w,control.rect().bottomRight())):
                        raise RuntimeError(f"Navigation clipped: {code}, {size}, {page}")
                capture = w.grab()
                capture.save(str(output/f"{code}-{size[0]}-page{page}.png"))
                if abs(capture.width()/w.width()-w.devicePixelRatioF()) > .01:
                    raise RuntimeError("Capture was not rendered at native DPI")
                if page == PAGE_ROUTINES:
                    for template in ("activate","click","wait"):
                        w.routines_page.new()
                        w.routines_page.name.setText('Pause vidéo' if code == 'fr' else 'Video break')
                        w.routines_page.flow.set_steps([{'action':'activate','window_id':'video'},{'action':'click','window_id':'video','position_id':sample_point},{'action':'activate','window_id':'mywhoosh'}])
                        w.routines_page.add_action(template)
                        w.refresh()
                        qt.processEvents()
                        for control in (w.routines_page.name,w.routines_page.save,w.routines_page.return_previous):
                            if not w.rect().contains(control.mapTo(w,control.rect().bottomRight())):
                                raise RuntimeError("Routine editor clipped")
                        w.grab().save(str(output/f"{code}-{size[0]}-routine-{template}.png"))
                    w.routines_page.flow.setCurrentRow(1)
                    w.routines_page.choose_action()
                    w.refresh()
                    qt.processEvents()
                    w.grab().save(str(output/f"{code}-{size[0]}-routine-actions.png"))
                    w.routines_page.finish()
                if page == PAGE_MOUSE:
                    w.mouse_page.new()
                    qt.processEvents()
                    for control in (w.mouse_page.name,w.mouse_page.capture,w.mouse_page.cancel_button):
                        if not w.rect().contains(control.mapTo(w,control.rect().bottomRight())):
                            raise RuntimeError("Mouse editor clipped")
                    w.grab().save(str(output/f"{code}-{size[0]}-position-editor.png"))
                    w.mouse_page.cancel()
                if page == PAGE_RIDING_APP:
                    w.game_guide.toggle.setChecked(True)
                    w.game_guide.go(2)
                    qt.processEvents()
                    w.grab().save(str(output/f"{code}-{size[0]}-service-guide.png"))
                    w.game_guide.toggle.setChecked(False)
                if page == PAGE_WINDOWS:
                    with patch.object(w.controller.windows.native,"list",return_value=[Window(1,"C:/Windows/explorer.exe","MyWhoosh"),Window(2,"C:/Windows/explorer.exe","YouTube · Video")]):
                        w.windows_page.choose_role("video")
                        w.refresh()
                        qt.processEvents()
                        if not w.rect().contains(w.windows_page.select_button.mapTo(w,w.windows_page.select_button.rect().bottomRight())):
                            raise RuntimeError("Window chooser clipped")
                        w.grab().save(str(output/f"{code}-{size[0]}-window-chooser.png"))
                        w.windows_page.finish()
            show_page(w, PAGE_BUTTONS)
            qt.processEvents()
            for key in w.controller.config["enabled"]:
                w.controller.config["enabled"][key] = dict.fromkeys(GESTURES,True)
            w.editor.refresh_enabled()
            qt.processEvents()
            w.grab().save(str(output/f"{code}-{size[0]}-all-gestures.png"))
            w.editor.manage.click()
            qt.processEvents()
            for (key, _), toggle in w.editor.enable_switches.items():
                if not w.editor.cards[key].isVisibleTo(w.editor):
                    continue
                if not toggle.isVisible() or not w.editor.rect().contains(toggle.mapTo(w.editor,toggle.rect().bottomRight())):
                    raise RuntimeError("Gesture check clipped")
            w.grab().save(str(output/f"{code}-{size[0]}-manage-presses.png"))
            w.editor.manage.click()
            for kind in GESTURES:
                w.bindings["y",kind].click()
                w.refresh()
                qt.processEvents()
                if w.editor.settings.currentIndex() != 1:
                    raise RuntimeError("Action picker did not open")
                enabled = 0
                for group, category in w.editor.category_buttons.items():
                    if category.isEnabled():
                        enabled += 1
                        if group == "Keyboard":
                            continue  # opens a modal shortcut recorder
                        category.click()
                        w.refresh()
                        qt.processEvents()
                        if not w.grab().save(str(output/f"{code}-{size[0]}-{kind}-{group}.png")):
                            raise RuntimeError("Could not save action screenshot")
                        w.editor.show_actions()
                if not enabled:
                    raise RuntimeError("No action categories available")
                w.editor.end_edit()
            reports.append({"language":code,"size":size,"dpr":w.devicePixelRatioF(),"pages":w.pages.count()})
    (output/"report.json").write_text(json.dumps(reports,indent=2),encoding="utf8")
    if w.tray:
        w.tray.hide()
    w.hide()
