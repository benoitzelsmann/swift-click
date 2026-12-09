"""Render the controller screens for Click only, Di2 only and both, with sample data and no device.

    .venv/Scripts/python.exe tools/render_di2.py --language fr --output <folder>
"""
import argparse
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--output", type=Path, default=ROOT / "docs/images/di2")
parser.add_argument("--language", choices=("en", "fr"), default="en")
parser.add_argument("--theme", choices=("light", "dark"), default="light")
args = parser.parse_args()
os.environ["QT_QPA_PLATFORM"] = "offscreen"

with tempfile.TemporaryDirectory() as data:
    os.environ["SWIFT_CLICK_DATA_DIR"] = data
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication

    from swift_click.app import MainWindow
    from swift_click.core.settings import validate
    from swift_click.ui.desktop import PAGE_BUTTONS, PAGE_CONNECTIONS, PAGE_DASHBOARD, STYLE, show_page
    from swift_click.ui.theme import apply_theme

    qt = QApplication([])
    qt.setStyle("Fusion")
    qt.setStyleSheet(STYLE)
    for name in ("segoeui.ttf", "segoeuib.ttf"):
        QFontDatabase.addApplicationFont(str(Path("C:/Windows/Fonts") / name))
    w = MainWindow(auto_start=False)
    w.timer.stop()
    w.change_language(args.language)
    if args.theme == "dark":
        apply_theme("dark")
    controller, link = w.controller, w.controller.di2
    config = controller.config
    config.update(address="E0:11:22:33:44:55")
    config["di2"].update(address="F1:22:33:44:55:66", name="RDR8150 4821")
    for key, mapping in {"y": {"short": "shift_up"}, "b": {"short": "shift_down"},
                         "di2_right_outer": {"short": "shift_up", "long": "intensity_up"},
                         "di2_right_inner": {"short": "shift_down", "long": "intensity_down"},
                         "di2_left_outer": {"short": "whoosh_left", "hold": "whoosh_left"},
                         "di2_left_inner": {"short": "whoosh_right", "hold": "whoosh_right"},
                         "di2_right_hood": {"short": "media_play_pause", "double": "media_next"},
                         "di2_left_hood": {"short": "capture_screenshot"},
                         "di2_ch1": {"short": "shift_down"}, "di2_ch3": {"short": "shift_up"}}.items():
        config["buttons"][key].update(mapping)
        config["enabled"][key].update({kind: True for kind in mapping})
    controller.config = validate(config)
    controller.router.config = controller.di2_router.config = controller.config
    controller.connected, controller.battery, controller.state = True, 76, "Button input"
    controller.last_pressed = ("y",)
    link.connected, link.mode, link.battery, link.firmware = True, "buttons", 82, "4.1.0.0"
    link.last_pressed, link.state = ("di2_right_outer",), "Button input"
    w.load_bindings()
    args.output.mkdir(parents=True, exist_ok=True)
    w.show()

    def capture(name, page, devices, size=(940, 760), di2_input="buttons", shown=None):
        controller.config["devices"] = devices
        controller.config["di2"]["input"] = di2_input
        link.mode = di2_input
        if shown:
            w.buttons_device.setCurrentIndex(w.buttons_device.findData(shown))
        w.devices_choice.setCurrentIndex(w.devices_choice.findData(devices))
        w.di2_input.setCurrentIndex(w.di2_input.findData(di2_input))
        show_page(w, page)
        w.resize(*size)
        w.refresh()
        qt.processEvents()
        w.refresh()
        qt.processEvents()
        path = args.output / f"{name}-{args.language}{'-dark' if args.theme == 'dark' else ''}.png"
        if not w.grab().save(str(path)):
            raise RuntimeError("Could not save " + path.name)

    capture("connections-click", PAGE_CONNECTIONS, "click", (940, 620))
    capture("connections-di2", PAGE_CONNECTIONS, "di2", (940, 660))
    capture("connections-both", PAGE_CONNECTIONS, "both", (940, 900))
    capture("dashboard-both", PAGE_DASHBOARD, "both", (940, 520))
    capture("buttons-di2", PAGE_BUTTONS, "di2", (1060, 800))
    capture("buttons-di2-dfly", PAGE_BUTTONS, "di2", (1060, 640), di2_input="dfly")
    capture("buttons-both-di2", PAGE_BUTTONS, "both", (1060, 800), shown="di2")
    capture("buttons-both-click", PAGE_BUTTONS, "both", (1060, 800), shown="click")
    w.timer.stop()
