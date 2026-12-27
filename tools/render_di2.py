"""Render the controller screens for Click only, Di2 only and both, with sample data and no device.

    .venv/Scripts/python.exe tools/render_di2.py --language fr --output <folder>
"""
import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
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
    from swift_click.ui.desktop import PAGE_BUTTONS, PAGE_CONTROLLER, STYLE, show_page
    from swift_click.ui.theme import apply_theme

    qt = QApplication([])
    qt.setStyle("Fusion")
    qt.setStyleSheet(STYLE)
    for name in ("segoeui.ttf", "segoeuib.ttf"):
        QFontDatabase.addApplicationFont(str(Path("C:/Windows/Fonts") / name))
    w = MainWindow(auto_start=False)
    w.timer.stop()
    w.change_language(args.language)
    # The first-run question about update checks is not part of the documentation pictures.
    w.preferences.setValue("updates/automatic", False)
    w.update_consent.hide()
    if args.theme == "dark":
        apply_theme("dark")
    controller, link = w.controller, w.controller.di2
    config = controller.config
    config.update(address="E0:11:22:33:44:55")
    config["di2"].update(address="F1:22:33:44:55:66", name="RDR8150 4821")
    # The MyWhoosh layout Swift Click starts with (core/profiles.py), plus a few extras: small
    # paddles harder, big ones easier, hood buttons for junctions.
    for key, mapping in {"y": {"short": "shift_up"}, "b": {"short": "shift_down"},
                         "di2_right_inner": {"short": "shift_up"},
                         "di2_right_outer": {"short": "shift_down"},
                         "di2_left_inner": {"short": "intensity_up"},
                         "di2_left_outer": {"short": "intensity_down"},
                         "di2_left_hood": {"short": "junction_left", "long": "capture_screenshot"},
                         "di2_right_hood": {"short": "junction_right", "long": "media_play_pause"},
                         "di2_ch1": {"short": "junction_left"}, "di2_ch2": {"short": "junction_right"},
                         "di2_ch3": {"short": "intensity_down"}, "di2_ch4": {"short": "intensity_up"}}.items():
        config["buttons"][key].update(mapping)
        config["enabled"][key].update({kind: True for kind in mapping})
    controller.config = validate(config)
    controller.router.config = controller.di2_router.config = controller.config
    controller.connected, controller.battery, controller.state = True, 76, "Button input"
    controller.last_pressed = ("y",)
    link.connected, link.mode, link.battery, link.firmware = True, "buttons", 82, "4.1.0.0"
    link.last_pressed, link.state = ("di2_right_outer",), "Button input"
    from demo_session import connect_app, disconnect_app
    connect_app(w)
    w.load_bindings()
    args.output.mkdir(parents=True, exist_ok=True)
    w.show()

    def capture(name, page, devices, size=(940, 760), di2_input="buttons", shown=None, opened=None):
        controller.config["devices"] = devices
        controller.config["di2"]["input"] = di2_input
        link.mode = di2_input
        if shown:
            w.buttons_device.setCurrentIndex(w.buttons_device.findData(shown))
        w.devices_choice.setCurrentIndex(w.devices_choice.findData(devices))
        w.di2_input.setCurrentIndex(w.di2_input.findData(di2_input))
        show_page(w, page)
        # A card's settings or guide, open as the rider would see them; closed again below.
        w.di2_settings.set_open(opened == "settings")
        if opened == "guide":
            w.controller_guides.open_guide("dfly" if di2_input == "dfly" else "di2")
        else:
            w.controller_guides.close_guide()
        w.resize(*size)
        w.refresh()
        qt.processEvents()
        w.refresh()
        qt.processEvents()
        path = args.output / f"{name}-{args.language}{'-dark' if args.theme == 'dark' else ''}.png"
        if not w.grab().save(str(path)):
            raise RuntimeError("Could not save " + path.name)

    capture("controller-click", PAGE_CONTROLLER, "click", (940, 700))
    capture("controller-di2", PAGE_CONTROLLER, "di2", (940, 700))
    capture("controller-both", PAGE_CONTROLLER, "both", (940, 900))
    # Setting the Di2 up: its settings (passkey, Forget) open before connecting, then the
    # D-Fly channel guide beside the card.
    link.connected = False
    disconnect_app(w)
    capture("controller-di2-settings", PAGE_CONTROLLER, "di2", (940, 760), opened="settings")
    capture("controller-di2-dfly-guide", PAGE_CONTROLLER, "di2", (1240, 700), di2_input="dfly", opened="guide")
    link.connected = True
    connect_app(w)
    capture("buttons-di2", PAGE_BUTTONS, "di2", (1060, 800))
    capture("buttons-di2-dfly", PAGE_BUTTONS, "di2", (1060, 640), di2_input="dfly")
    capture("buttons-both-di2", PAGE_BUTTONS, "both", (1060, 800), shown="di2")
    capture("buttons-both-click", PAGE_BUTTONS, "both", (1060, 800), shown="click")
    w.timer.stop()
