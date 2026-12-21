import asyncio
import copy
import threading
import unittest
import uuid
from unittest.mock import Mock

from swift_click.core.settings import DEFAULT, validate
from tests.test_positions import point
from swift_click.system.window_actions import Window, WindowActions


class FakeWindows:
    def __init__(self):
        self.windows = [Window(10,"whoosh.exe","Ride"),Window(20,"edge.exe","YouTube"),Window(30,"other.exe","Other")]
        self.active = 30
        self.denied = False
        self.visible = True
        self.activations = []
    def list(self):
        return list(self.windows)
    def describe(self, handle):
        return next((win for win in self.windows if win.handle == handle),None)
    def foreground(self):
        return self.active
    def activate(self, handle):
        self.activations.append(handle)
        if not self.denied:
            self.active = handle
    def point_visible(self, handle, physical):
        return self.visible and self.active == handle
    def exists(self, handle):
        return any(win.handle == handle for win in self.windows)
    def minimized(self, handle):
        return False


class WindowTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.native = FakeWindows()
        self.send = Mock()
        self.down = Mock()
        self.up = Mock()
        self.mouse = Mock()
        self.wheel = Mock()
        self.service = WindowActions(self.native,send=self.send,down=self.down,up=self.up,mouse=self.mouse,point=lambda _: (80,60),timeout=.03,wheel=self.wheel)
        self.config = copy.deepcopy(DEFAULT)
        self.config["windows"] = {"mywhoosh":self.native.windows[0].identity(),"video":self.native.windows[1].identity()}

    async def asyncTearDown(self):
        await self.service.close()

    def routine(self, action, *, target="video", returns=True):
        ident = str(uuid.uuid4())
        pos_id = str(uuid.uuid4())
        self.config["positions"][pos_id] = point()
        self.config["routines"][ident] = dict(name="Test",target=target,action=action,
            position_id=pos_id if action == "mouse_position" else None,**{"return":returns})
        return {"action":"routine","routine_id":ident}

    async def test_toggle_uses_two_targets_and_other_window_goes_to_whoosh(self):
        for expected in (10,20,10):
            await self.service.run("switch_windows",self.config)
            self.assertEqual(self.native.active,expected)
        self.send.assert_not_called()

    async def test_denied_activation_sends_nothing(self):
        self.native.denied = True
        with self.assertRaisesRegex(RuntimeError,"refused activation"):
            await self.service.run("seek_forward",self.config)
        self.send.assert_not_called()
        self.assertEqual(self.native.active,30)

    async def test_closed_or_ambiguous_target_sends_nothing(self):
        self.native.windows[1] = Window(21,"edge.exe","New video")
        self.native.windows.append(Window(22,"edge.exe","Another video"))
        # Several live matches now ask the user to choose instead of guessing.
        with self.assertRaisesRegex(RuntimeError,"Several destinations match"):
            await self.service.run("seek_forward",self.config)
        self.assertEqual([w.handle for w,_,_ in self.service.pending_choice[2]],[21,22])
        self.native.windows = [win for win in self.native.windows if win.path != "edge.exe"]
        with self.assertRaisesRegex(RuntimeError,"missing"):
            await self.service.run("seek_forward",self.config)
        self.send.assert_not_called()

    async def test_session_selection_resolves_duplicate_titles_but_handle_reuse_does_not(self):
        self.native.windows.append(Window(21,"edge.exe","YouTube"))
        self.service.select("video",self.native.windows[1])
        await self.service.run("seek_forward",self.config)
        self.assertEqual(self.native.active,20)
        self.native.windows[1] = Window(20,"unexpected.exe","YouTube")
        await self.service.run("seek_forward",self.config)
        self.assertEqual(self.native.active,21)

    async def test_routine_returns_to_previous_but_does_not_switch_if_already_active(self):
        binding = self.routine("seek_back")
        validate(self.config)
        await self.service.run(binding,self.config)
        self.assertEqual(self.native.activations,[20,30])
        self.send.assert_called_once()
        self.native.active = 20
        self.native.activations.clear()
        await self.service.run(binding,self.config)
        self.assertEqual(self.native.activations,[])

    async def test_click_rejects_covered_or_invalid_position(self):
        binding = self.routine("mouse_position")
        self.native.visible = False
        with self.assertRaisesRegex(RuntimeError,"covered"):
            await self.service.run(binding,self.config)
        self.mouse.assert_not_called()
        self.service.point = Mock(side_effect=RuntimeError("Position needs updating"))
        with self.assertRaisesRegex(RuntimeError,"needs updating"):
            await self.service.run(binding,self.config)
        self.mouse.assert_not_called()

    async def test_click_checks_again_immediately_before_input(self):
        binding = self.routine("mouse_position")
        def click(_point,_stop,*,guard):
            self.native.active = 30
            guard()
        self.service.mouse = click
        with self.assertRaisesRegex(RuntimeError,"lost focus"):
            await self.service.run(binding,self.config)
        self.assertEqual(self.native.active,30)

    async def hold_started(self, stop):
        task = asyncio.create_task(self.service.run("whoosh_left",self.config,stop,hold=True))
        async with asyncio.timeout(1):
            while not self.down.called:
                await asyncio.sleep(.005)
        return task

    async def test_hold_releases_on_disconnect_and_close(self):
        for close in (False,True):
            self.down.reset_mock()
            self.up.reset_mock()
            stop = threading.Event()
            task = await self.hold_started(stop)
            if close:
                await self.service.close()
            else:
                stop.set()
            await task
            self.up.assert_called_once_with("steer_left")

    async def test_manual_foreground_switch_releases_key_without_stealing_focus_back(self):
        task = await self.hold_started(threading.Event())
        self.native.active = 20
        with self.assertRaisesRegex(RuntimeError,"lost focus"):
            await task
        self.up.assert_called_once()
        self.assertEqual(self.native.active,20)

    async def test_new_routine_replaces_hold_after_key_up(self):
        task = await self.hold_started(threading.Event())
        def activate(handle):
            self.up.assert_called_once()
            self.native.active = handle
        self.native.activate = activate
        await self.service.run(self.routine("show"),self.config)
        await task
        self.assertEqual(self.native.active,10)  # return to foreground preceding routine

    async def test_cancelled_waiter_waits_for_key_release(self):
        task = await self.hold_started(threading.Event())
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.up.assert_called_once()
