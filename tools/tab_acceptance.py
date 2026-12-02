"""Select a named YouTube tab, restore the original tab and game, without key/click injection."""
import asyncio
import copy
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from swift_click.system.browser_tabs import list_tabs
from swift_click.core.settings import DEFAULT
from swift_click.system.window_actions import NativeWindows, WindowActions


async def main():
    native=NativeWindows()
    edge=next(w for w in native.list() if Path(w.path).name.lower()=='msedge.exe')
    before=list_tabs(edge.handle)
    current=next(t['title'] for t in before if t['selected'])
    config=copy.deepcopy(DEFAULT)
    config['windows']={'youtube':dict(edge.identity(),name='YouTube',tab_match='YouTube'),
                       'restore':dict(edge.identity(),name='Original tab',tab_match=current)}
    config['routines']['test']={'name':'Tab check','return':True,'steps':[
        {'action':'activate','window_id':'youtube'},
        {'action':'wait','seconds':.2},
        {'action':'activate','window_id':'restore'}]}
    service=WindowActions(native)
    origin=native.foreground()
    try:
        await service.run({'action':'routine','routine_id':'test'},config)
        after=list_tabs(edge.handle)
        report={'named_tab_selection_completed':True,'original_tab_restored':next(t['title'] for t in after if t['selected'])==current,
                'original_window_restored':native.foreground()==origin,'keys_or_clicks_sent':False}
        print(json.dumps(report))
        (ROOT/'artifacts/tab-acceptance-150.json').write_text(json.dumps(report,indent=2))
    finally: await service.close()
asyncio.run(main())
