"""Check available MyWhoosh/media focus transitions without sending any input."""
import asyncio
import copy
import json
import sys
import threading
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from swift_click.core.settings import DEFAULT
from swift_click.system.window_actions import NativeWindows, WindowActions
from swift_click.system.window_discovery import discover


async def main():
    native=NativeWindows()
    found=await discover(native)
    if len(found['mywhoosh']) != 1 or len(found['media']) != 1:
        print(json.dumps({'skipped':'Targets missing or ambiguous'}))
        return
    config=copy.deepcopy(DEFAULT)
    service=WindowActions(native)
    for role,key in [('mywhoosh','mywhoosh'),('video','media')]:
        window=next(w for w in found['windows'] if w.handle==found[key][0])
        config['windows'][role]=window.identity()
        service.select(role,window)
    original=native.describe(native.foreground())
    last=None
    report={'input_sent':False,'switches':0}
    try:
        for _ in range(3):
            await service.run('switch_windows',config)
            last=native.foreground()
            report['switches']+=1
            await asyncio.sleep(.2)
    except RuntimeError as exc:
        report['result']=str(exc)
    finally:
        if original and last and native.foreground()==last:
            try:
                await asyncio.to_thread(service.focus,original,threading.Event())
                report['original_focus_restored']=True
            except RuntimeError:
                report['original_focus_restored']=False
        await service.close()
    (ROOT/'artifacts/focus-check-120.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report))

asyncio.run(main())
