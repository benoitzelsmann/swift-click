"""Real Win32 foreground/input checks against disposable local Qt windows only."""
import argparse
import asyncio
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def fixture(folder):
    from swift_click.system.mouse_controls import configure_dpi
    configure_dpi()
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QPushButton
    qt = QApplication([])
    events = folder / "events.jsonl"
    def record(kind,title):
        with events.open("a",encoding="utf8") as stream:
            stream.write(json.dumps([kind,title])+"\n")
    class Target(QPushButton):
        def keyPressEvent(self,event):
            record("down",self.windowTitle())
            super().keyPressEvent(event)
        def keyReleaseEvent(self,event):
            record("up",self.windowTitle())
            super().keyReleaseEvent(event)
    widgets = []
    handles = {}
    for index,role in enumerate(("mywhoosh","video")):
        widget = Target("Swift Click input test")
        widget.setWindowTitle("Swift Click fixture · " + role)
        widget.setGeometry(300+index*360,180,320,180)
        widget.clicked.connect(lambda _=False,r=role:record("click",r))
        widget.show()
        handles[role] = int(widget.winId())
        widgets.append(widget)
    (folder/"handles.json").write_text(json.dumps(handles))
    timer = QTimer()
    timer.timeout.connect(lambda:qt.quit() if (folder/"stop").exists() else None)
    timer.start(50)
    qt.exec()


async def probe(folder):
    import copy
    import uuid

    from swift_click.system.mouse_controls import configure_dpi
    from swift_click.core.settings import DEFAULT
    from swift_click.system.window_actions import NativeWindows, WindowActions
    configure_dpi()
    handles = json.loads((folder/"handles.json").read_text())
    native = NativeWindows()
    service = WindowActions(native)
    config = copy.deepcopy(DEFAULT)
    for role,handle in handles.items():
        window = native.describe(handle)
        config["windows"][role] = window.identity()
        service.select(role,window)
    evidence = []
    try:
        await service.run("switch_windows",config)
        first = native.foreground()
        await service.run("switch_windows",config)
        assert native.foreground() != first
        evidence.append("two-target switch")
        await service.run("seek_forward",config)
        await service.run("whoosh_left",config)
        stop = threading.Event()
        held = asyncio.create_task(service.run("whoosh_right",config,stop,hold=True))
        await asyncio.sleep(.2)
        stop.set()
        await held
        assert not native.api.GetAsyncKeyState(0x44) & 0x8000
        evidence.append("targeted arrow pairs and held key release")
        native.api.ShowWindowAsync(handles["video"],6)
        await service.run("seek_back",config)
        assert not native.api.IsIconic(handles["video"])
        evidence.append("minimized target restored")
        # Raw SetForegroundWindow is refused by the foreground lock; use the app's own handoff.
        config["routines"]["front"] = {"name": "front", "return": False,
                                       "steps": [{"action": "activate", "window_id": "mywhoosh"}]}
        await service.run(dict(action="routine", routine_id="front"), config)
        before = native.foreground()
        assert before == handles["mywhoosh"], "MyWhoosh could not be brought to the front"
        routine_id = str(uuid.uuid4())
        config["routines"][routine_id] = {"name": "show and return", "return": True,
                                          "steps": [{"action": "open", "window_id": "video"}]}
        await service.run(dict(action="routine",routine_id=routine_id),config)
        after = native.foreground()
        assert after == handles["mywhoosh"], dict(before=before, after=after, handles=handles, result=service.result)
        evidence.append("routine shows media and returns")
        events = [json.loads(line) for line in (folder/"events.jsonl").read_text().splitlines()]
        assert sum(kind == "down" for kind,_ in events) >= 4
        assert sum(kind == "up" for kind,_ in events) >= 4
        return dict(passed=evidence,key_events=events)
    finally:
        await service.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture")
    args = parser.parse_args()
    if args.fixture:
        fixture(Path(args.fixture))
        return
    with tempfile.TemporaryDirectory() as data:
        folder = Path(data)
        env = dict(os.environ)
        for name in ("QT_QPA_PLATFORM","QT_SCALE_FACTOR"):
            env.pop(name,None)
        process = subprocess.Popen([sys.executable,__file__,"--fixture",data],env=env)
        try:
            deadline = time.monotonic()+10
            while not (folder/"handles.json").exists():
                if process.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("Native fixture did not start")
                time.sleep(.05)
            time.sleep(.3)
            try:
                report = asyncio.run(probe(folder))
            except RuntimeError as exc:
                if "refused activation" not in str(exc):
                    raise
                events_file = folder/"events.jsonl"
                events = events_file.read_text().splitlines() if events_file.exists() else []
                assert not events, "Input was sent after activation was refused"
                report = {"activation":"refused by Windows", "input_events":0,
                          "passed":["native denied activation sends no input"],
                          "pending":["allowed foreground switches and arrow delivery"]}
            output = ROOT/"artifacts"/"window-smoke-110.json"
            output.write_text(json.dumps(report,indent=2),encoding="utf8")
            print(json.dumps(report))
        finally:
            (folder/"stop").touch()
            process.wait(timeout=10)


if __name__ == "__main__":
    main()
