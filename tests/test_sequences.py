"""Sequence execution, cancellation, target identity and schema-4 migration."""
import asyncio
import copy
import json
import tempfile
import threading
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock, patch

from swift_click.ble.controller import Controller
from swift_click.core.settings import CURRENT_SCHEMA, DEFAULT, step_problem, validate
from tests.test_positions import point
from tests.test_window_actions import FakeWindows
from swift_click.system.window_actions import Window, WindowActions
from swift_click.system.window_discovery import match_media


class Native(FakeWindows):
    def __init__(self):
        super().__init__()
        self.minimized_handles = set()
        self.refuse_close = False
    def minimize(self, handle):
        self.minimized_handles.add(handle)
        if self.active == handle:
            self.active = 30
    def minimized(self, handle):
        return handle in self.minimized_handles
    def close_window(self, handle):
        if not self.refuse_close:
            self.windows = [w for w in self.windows if w.handle != handle]
            if self.active == handle:
                self.active = 30
    def exists(self, handle):
        return self.describe(handle) is not None


class Sequences(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.native = Native()
        self.send = Mock()
        self.mouse = Mock()
        self.engine = WindowActions(self.native,send=self.send,mouse=self.mouse,point=lambda p:(80,60),timeout=.03)
        self.config = copy.deepcopy(DEFAULT)
        self.config['windows'] = {'mywhoosh':dict(self.native.windows[0].identity(),name='Ride'),
                                  'video':dict(self.native.windows[1].identity(),name='Video')}
    async def asyncTearDown(self):
        await self.engine.close()
    def binding(self, steps, back=False):
        ident = str(uuid.uuid4())
        self.config['routines'][ident] = {'name':'Sequence','steps':steps,'return':back}
        self.config = validate(self.config)
        return {'action':'routine','routine_id':ident}
    async def test_final_switch_is_not_undone_by_legacy_return_flag(self):
        binding = self.binding([{'action':'activate','window_id':'video'},
                                {'action':'seek_forward','window_id':'video'},
                                {'action':'switch','window_id':'video','other_window_id':'mywhoosh'}],True)
        await self.engine.run(binding,self.config)
        self.assertEqual(self.native.activations,[20,10])
        self.assertFalse(self.config['routines'][binding['routine_id']]['return'])
        self.send.assert_called_once()
    async def test_open_existing_does_not_launch_duplicate(self):
        with patch('swift_click.system.app_launcher.launch_target') as launch:
            await self.engine.run(self.binding([{'action':'open','window_id':'video'}]),self.config)
        launch.assert_not_called()
        self.assertEqual(self.native.active,20)
    async def test_open_missing_waits_for_new_target(self):
        video = self.native.windows.pop(1)
        with patch('swift_click.system.app_launcher.launch_target',side_effect=lambda _:self.native.windows.append(video)) as launch:
            await self.engine.run(self.binding([{'action':'open','window_id':'video'}]),self.config)
        launch.assert_called_once()
        self.assertEqual(self.native.active,20)
    async def test_minimize_and_close_only_named_target(self):
        await self.engine.run(self.binding([{'action':'minimize','window_id':'video'},
                                            {'action':'close','window_id':'video'}]),self.config)
        self.assertEqual(self.native.minimized_handles,{20})
        self.assertFalse(self.native.exists(20))
        self.assertTrue(self.native.exists(10))
        self.send.assert_not_called()
    async def test_refused_close_stops_sequence(self):
        self.native.refuse_close = True
        binding = self.binding([{'action':'close','window_id':'video'}, {'action':'seek_forward','window_id':'mywhoosh'}])
        with self.assertRaisesRegex(RuntimeError,'confirmation dialog'):
            await self.engine.run(binding,self.config)
        self.send.assert_not_called()
    async def test_invalid_reference_prevents_all_side_effects(self):
        binding = self.binding([{'action':'close','window_id':'video'}, {'action':'activate','window_id':None}])
        with self.assertRaisesRegex(RuntimeError,'Choose a window'):
            await self.engine.run(binding,self.config)
        self.assertTrue(self.native.exists(20))
    async def test_cancel_wait_discards_remaining_steps(self):
        stop = threading.Event()
        binding = self.binding([{'action':'wait','seconds':1}, {'action':'close','window_id':'video'}])
        task = asyncio.create_task(self.engine.run(binding,self.config,stop))
        await asyncio.sleep(.04)
        stop.set()
        self.assertFalse(await task)
        self.assertTrue(self.native.exists(20))
    async def test_manual_switch_during_wait_is_respected(self):
        binding = self.binding([{'action':'activate','window_id':'video'}, {'action':'wait','seconds':.2},
                                {'action':'seek_forward','window_id':'video'}],True)
        task = asyncio.create_task(self.engine.run(binding,self.config))
        await asyncio.sleep(.05)
        self.native.active = 10
        with self.assertRaisesRegex(RuntimeError,'lost focus'):
            await task
        self.send.assert_not_called()
        self.assertEqual(self.native.active,10)
    async def test_click_guard_and_single_click(self):
        ident = str(uuid.uuid4())
        self.config['positions'][ident] = point()
        binding = self.binding([{'action':'click','window_id':'video','position_id':ident}],True)
        await self.engine.run(binding,self.config)
        self.mouse.assert_called_once()
        self.assertEqual(self.native.active,30)


class MigrationAndDetection(unittest.TestCase):
    def test_schema_three_backup_preserves_bindings_and_converts_routine(self):
        cfg = copy.deepcopy(DEFAULT)
        cfg.update(schema=3,address='remember',language='fr')
        cfg.pop('window_roles')
        cfg['windows']['video'] = {'path':'edge.exe','title':'Movie'}
        ident = str(uuid.uuid4())
        cfg['routines'][ident] = {'name':'Back','target':'video','action':'seek_back','position_id':None,'return':True}
        cfg['buttons']['a']['short'] = {'action':'routine','routine_id':ident}
        with tempfile.TemporaryDirectory() as folder, patch('swift_click.ble.controller.CONFIG',Path(folder)/'controller.json'):
            path = Path(folder)/'controller.json'
            raw = json.dumps(cfg).encode()
            path.write_bytes(raw)
            controller = Controller(Mock())
            self.assertEqual(controller.config['schema'],CURRENT_SCHEMA)
            self.assertEqual(controller.config['buttons'],cfg['buttons'])
            self.assertEqual(controller.config['language'],'fr')
            self.assertEqual(controller.config['routines'][ident]['steps'][-1],{'action':'seek_back','window_id':'video'})
            self.assertEqual(path.with_name('controller.pre-v4.json').read_bytes(),raw)
            Controller(Mock())
            self.assertEqual(path.with_name('controller.pre-v4.json').read_bytes(),raw)
    def test_arbitrary_named_window_and_missing_reference(self):
        cfg = copy.deepcopy(DEFAULT)
        ident,routine = str(uuid.uuid4()),str(uuid.uuid4())
        cfg['windows'][ident] = {'name':'Browser','path':'edge.exe','title':'Movie'}
        cfg['window_roles']['video'] = ident
        cfg['routines'][routine] = {'name':'Show','steps':[{'action':'activate','window_id':ident}],'return':False}
        self.assertEqual(validate(cfg)['windows'][ident]['name'],'Browser')
        cfg['routines'][routine]['steps'][0]['window_id'] = None
        self.assertTrue(step_problem(validate(cfg)['routines'][routine]['steps'][0],cfg))
    def test_media_match_keeps_ambiguity_and_uses_title(self):
        windows = [Window(1,'C:/msedge.exe','Movie one', 'msedge'),Window(2,'C:/msedge.exe','Movie two','msedge')]
        self.assertEqual(match_media(windows,[{'app_id':'msedge','title':''}]),[1,2])
        self.assertEqual(match_media(windows,[{'app_id':'msedge','title':'Movie two'}]),[2])
        self.assertEqual(match_media(windows,[{'app_id':'unknown','title':'Movie one'}]),[])
