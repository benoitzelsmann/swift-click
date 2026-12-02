import asyncio
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from swift_click.ble.controller import Controller, PressRouter
from swift_click.core.settings import DEFAULT, TIMING_DEFAULTS, validate


class TimingValidation(unittest.TestCase):
    def test_old_settings_get_defaults_without_changing_assignments(self):
        cfg=copy.deepcopy(DEFAULT)
        cfg.pop('timings')
        cfg['buttons']['y']['short']='shift_up'
        result=validate(cfg)
        self.assertEqual(result['timings'],TIMING_DEFAULTS)
        self.assertEqual(result['buttons'],cfg['buttons'])

    def test_ranges_types_and_threshold_order(self):
        for key,value in [('double_ms',True),('long_ms',20),('hold_ms',650),('volume_repeat_ms',0),('video_repeat_ms',5000)]:
            cfg=copy.deepcopy(DEFAULT)
            cfg['timings'][key]=value
            with self.assertRaises(ValueError): validate(cfg)

    def test_saved_timings_survive_reopening(self):
        with tempfile.TemporaryDirectory() as folder,patch('swift_click.ble.controller.CONFIG',Path(folder)/'controller.json'):
            controller=Controller(Mock())
            cfg=copy.deepcopy(controller.config)
            cfg['timings'].update(long_ms=900,hold_ms=2000,double_ms=450)
            controller.save(cfg)
            self.assertEqual(Controller(Mock()).config['timings'],cfg['timings'])


class TimingRecognition(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.cfg=copy.deepcopy(DEFAULT)
        self.cfg['buttons']['y'].update(short='shift_up',long='media_next',double='media_previous',hold='volume_up')
        self.cfg['enabled']['y'].update(long=True,double=False,hold=True)
        self.now=0
        self.actions=[]
        async def emit(key,kind,binding,stop): self.actions.append(kind); return True
        self.router=PressRouter(emit,self.cfg,clock=lambda:self.now)
    async def asyncTearDown(self):
        self.router.reset()
        await asyncio.sleep(0)
    async def press(self,seconds):
        await self.router.update({'y'})
        self.now+=seconds
        await self.router.update(set())
        await asyncio.sleep(0)
    async def test_custom_thresholds_are_used_and_exclusive(self):
        self.cfg['timings'].update(long_ms=900,hold_ms=2000)
        for duration in (.899,.9,1.999,2.0): await self.press(duration)
        self.assertEqual(self.actions,['short','long','long','hold'])
    async def test_in_progress_press_keeps_its_timing_snapshot(self):
        await self.router.update({'y'})
        self.cfg['timings'].update(long_ms=1200,hold_ms=3000)
        self.now=.8
        await self.router.update(set())
        await asyncio.sleep(0)
        self.assertEqual(self.actions,['long'])
        await self.press(.8)
        self.assertEqual(self.actions,['long','short'])
    async def test_custom_double_window_is_used(self):
        self.cfg['enabled']['y']['double']=True
        self.cfg['timings']['double_ms']=500
        await self.press(.1)
        self.now+=.45
        await self.press(.1)
        self.assertEqual(self.actions,['double'])
    async def test_repeat_interval_comes_from_the_press_snapshot(self):
        self.cfg['timings'].update(long_ms=200,hold_ms=500,volume_repeat_ms=80)
        original=asyncio.sleep
        sleeps=[]
        async def record(delay):
            sleeps.append(delay)
            await original(delay)
        with patch('swift_click.ble.controller.asyncio.sleep',side_effect=record):
            await self.router.update({'y'})
            await original(.62)
            self.cfg['timings']['volume_repeat_ms']=300
            await original(.1)
            await self.router.update(set())
        self.assertGreaterEqual(len(self.actions),2)
        self.assertIn(.08,sleeps)
        self.assertNotIn(.3,sleeps)
