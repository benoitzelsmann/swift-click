"""Exercise the source focus adapter from an actual GUI click, without key/click injection."""
import asyncio
import copy
import json
import sys
import threading
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget
from qasync import QEventLoop

from swift_click.core.settings import DEFAULT
from swift_click.system.window_actions import NativeWindows, WindowActions
from swift_click.system.window_discovery import discover

qt=QApplication([])
loop=QEventLoop(qt)
asyncio.set_event_loop(loop)
window=QWidget()
window.setWindowTitle('Swift Click · Focus check')
box=QVBoxLayout(window)
message=QLabel('Six window switches and a return. No keys or clicks sent to the targets.')
box.addWidget(message)
button=QPushButton('Test switching and return')
box.addWidget(button)
window.resize(580,160)
window.show()

async def run():
    button.setEnabled(False)
    native=NativeWindows()
    service=WindowActions(native)
    original=native.describe(native.foreground())
    result={'switches':0,'return':False,'input_sent':False}
    try:
        found=await discover(native)
        cfg=copy.deepcopy(DEFAULT)
        for role,key in [('mywhoosh','mywhoosh'),('video','media')]:
            if len(found[key])!=1:
                raise RuntimeError('Targets missing or ambiguous')
            target=next(w for w in found['windows'] if w.handle==found[key][0])
            cfg['windows'][role]=target.identity()
            service.select(role,target)
        for _ in range(6):
            await service.run('switch_windows',cfg)
            result['switches']+=1
            await asyncio.sleep(.3)
        previous=native.foreground()
        cfg['routines']['test']={'name':'Return','steps':[{'action':'activate','window_id':'mywhoosh'},{'action':'wait','seconds':.2}],'return':True}
        await service.run({'action':'routine','routine_id':'test'},cfg)
        result['return']=native.foreground()==previous
    except Exception as exc:
        result['error']=str(exc)
    finally:
        if original:
            try:
                await asyncio.to_thread(service.focus,original,threading.Event())
            except RuntimeError:
                pass
        await service.close()
        (ROOT/'artifacts/focus-interactive-121.json').write_text(json.dumps(result,indent=2))
        message.setText(json.dumps(result))
        button.setEnabled(True)
button.clicked.connect(lambda:asyncio.create_task(run()))
with loop:
    loop.run_forever()
