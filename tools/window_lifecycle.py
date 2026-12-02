"""Exercise native minimize and normal close on disposable test windows only."""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from swift_click.system.window_actions import NativeWindows

with tempfile.TemporaryDirectory() as directory:
    folder=Path(directory)
    env=dict(os.environ)
    env.pop('QT_QPA_PLATFORM',None)
    child=subprocess.Popen([sys.executable,str(ROOT/'tools/window_smoke.py'),'--fixture',directory],env=env)
    try:
        deadline=time.monotonic()+10
        while not (folder/'handles.json').exists():
            if child.poll() is not None or time.monotonic()>deadline:
                raise RuntimeError('Fixture unavailable')
            time.sleep(.05)
        handles=json.loads((folder/'handles.json').read_text())
        native=NativeWindows()
        handle=handles['video']
        assert native.describe(handle).title == 'Swift Click fixture · video'
        native.minimize(handle)
        deadline=time.monotonic()+2
        while not native.minimized(handle) and time.monotonic()<deadline:
            time.sleep(.02)
        assert native.minimized(handle)
        native.close_window(handle)
        deadline=time.monotonic()+2
        while native.exists(handle) and time.monotonic()<deadline:
            time.sleep(.02)
        assert not native.exists(handle)
        assert native.exists(handles['mywhoosh'])
        report={'minimize':True,'normal_close':True,'other_fixture_window_preserved':True}
        (ROOT/'artifacts/window-lifecycle-120.json').write_text(json.dumps(report,indent=2))
        print(json.dumps(report))
    finally:
        (folder/'stop').touch()
        child.wait(timeout=10)
