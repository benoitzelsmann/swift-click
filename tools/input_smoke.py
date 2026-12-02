"""Interactive Windows acceptance test on this process's own button."""
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import asyncio
import ctypes
import json
import tempfile
from ctypes import wintypes
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication, QPushButton, QVBoxLayout, QWidget
from qasync import QEventLoop

from swift_click.system import mouse_controls as mouse
from swift_click.ble.controller import Controller

mouse.configure_dpi()
qt = QApplication([])
window = QWidget()
window.setWindowTitle("Swift Click · Vérification du clic")
box = QVBoxLayout(window)
button = QPushButton("Cible de vérification")
button.setMinimumSize(240,90)
box.addWidget(button)
window.resize(400,220)
received = []
button.clicked.connect(lambda:received.append("click"))
window.show()
window.raise_()
window.activateWindow()
loop = QEventLoop(qt)
asyncio.set_event_loop(loop)


async def check():
    await asyncio.sleep(.5)
    reports = []
    try:
        if mouse._PHYSICAL is None:
            mouse._PHYSICAL = mouse.PhysicalMouse()
        for index, qscreen in enumerate(qt.screens()):
            window.windowHandle().setScreen(qscreen)
            window.move(qscreen.availableGeometry().center() - window.rect().center())
            window.raise_()
            window.activateWindow()
            await asyncio.sleep(.5)
            api = mouse.user_api()
            api.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
            api.MonitorFromWindow.restype = wintypes.HMONITOR
            monitor = api.MonitorFromWindow(int(window.winId()), 2)
            info = mouse.MonitorInfo(size=ctypes.sizeof(mouse.MonitorInfo))
            if not api.GetMonitorInfoW(monitor, ctypes.byref(info)):
                raise RuntimeError("Could not identify the window's physical monitor")
            screen = next(s for s in mouse.screens() if s["device"] == info.device)
            corner = window.screen().geometry().topLeft()
            center = button.mapToGlobal(button.rect().center())
            if qt.widgetAt(center) is not button:
                raise RuntimeError("The local test button is not visible; no click was sent")
            ratio = window.devicePixelRatioF()
            target = (screen["left"]+round((center.x()-corner.x())*ratio),
                      screen["top"]+round((center.y()-corner.y())*ratio))
            original = mouse.position()
            before = len(received)
            mouse.move_to(target)
            point = mouse.capture("Local test target")
            mouse.move_to(original)
            before_action = mouse.position()
            for _ in range(15):
                idle_moves = mouse._PHYSICAL.moves
                await asyncio.sleep(.2)
                if mouse._PHYSICAL.moves == idle_moves:
                    break
            original = mouse.position()
            physical_before = mouse._PHYSICAL.moves
            with tempfile.TemporaryDirectory() as directory, patch("swift_click.ble.controller.CONFIG",Path(directory)/"controller.json"):
                controller = Controller(Mock())
                controller.config["positions"]["local"] = point
                await controller.emit("a","short",{"action":"mouse_position","position_id":"local"})
                await asyncio.sleep(.15)
            report = {"display":index+1,"dpi":screen["dpi_x"],"clicks":len(received)-before,
                      "cursor_restored":mouse.position() == original,"screen_count":len(mouse.screens()),
                      "original":original,"before_action":before_action,"returned":mouse.position(),
                      "target":(point["x"]+screen["left"],point["y"]+screen["top"]),
                      "physical_moves":mouse._PHYSICAL.moves-physical_before}
            print(json.dumps(report),flush=True)
            if report["clicks"] != 1 or not report["cursor_restored"]:
                raise AssertionError(report)
            reports.append(report)
        print(json.dumps({"all_displays_passed":True,"displays":reports}),flush=True)
    finally:
        qt.quit()


with loop:
    loop.run_until_complete(check())
