import copy
import unittest
import unittest.mock
from unittest.mock import patch

from swift_click.system.browser_tabs import matching_tabs
from swift_click.system.browser_worker import clean_title
from swift_click.core.settings import DEFAULT, validate
from tests.test_window_actions import FakeWindows
from swift_click.system.window_actions import Window, WindowActions


class TabTargets(unittest.TestCase):
    def test_title_matching_is_literal_and_case_insensitive(self):
        tabs=[{'title':'Ride - YouTube','selected':True},{'title':'Movie - Netflix','selected':False}]
        self.assertEqual(matching_tabs(tabs,'youtube'),tabs[:1])
        self.assertEqual(matching_tabs(tabs,'net.*'),[])
        self.assertEqual(clean_title('Ride - YouTube - Memory usage - 300 Mo'),'Ride - YouTube')
    @patch("swift_click.system.browser_tabs.sys.platform", "win32")
    def test_tabs_allowed_only_on_supported_browsers(self):
        cfg=copy.deepcopy(DEFAULT)
        cfg['windows']['video']={'name':'YouTube','path':'C:/Browser/msedge.exe','title':'Video','tab_match':'YouTube'}
        # A recognised service title becomes a website destination, independent of the video title.
        target=validate(cfg)['windows']['video']
        self.assertEqual((target['kind'],target['url']),('website','https://www.youtube.com/'))
        self.assertNotIn('tab_match',target)
        cfg['windows']['video']['path']='C:/game.exe'
        with self.assertRaises(ValueError): validate(cfg)
        cfg['windows']['video']={'name':'Show','path':'C:/Browser/msedge.exe','title':'Video','tab_match':'Episode 4'}
        target=validate(cfg)['windows']['video']
        self.assertEqual((target['kind'],target['needs_review']),('legacy',True))


class HelperCancellation(unittest.TestCase):
    def test_helper_watches_for_a_cancel_line_and_stops_at_end_of_input(self):
        import threading

        from swift_click.system.browser_worker import watch_cancel
        cancelled = threading.Event()
        chunks = iter([b'can', b'cel\n'])
        watch_cancel(cancelled, lambda: next(chunks))
        self.assertTrue(cancelled.is_set())
        cancelled = threading.Event()
        watch_cancel(cancelled, lambda: b'')
        self.assertFalse(cancelled.is_set())

    def test_cancelled_scan_restores_the_previous_tab(self):
        import threading
        from types import SimpleNamespace

        from swift_click.system.browser_worker import site_tabs
        class Pattern:
            def __init__(self, selected): self.CurrentIsSelected = selected
            def Select(self):
                for tab in tabs: tab[1].CurrentIsSelected = False
                self.CurrentIsSelected = True
                cancelled.set()  # The parent cancels while the helper reads this tab.
        class Element:
            def __init__(self, ident): self.ident = ident
            def GetRuntimeId(self): return [self.ident]
        tabs = [(Element(1), Pattern(True), 'Mail'), (Element(2), Pattern(False), 'Video')]
        cancelled = threading.Event()
        user = SimpleNamespace(GetForegroundWindow=lambda: 5)
        request = {'operation': 'site', 'match': 'https://www.youtube.com/', 'expires': 1e12}
        with self.assertRaisesRegex(RuntimeError, 'Cancelled'):
            site_tabs(list(reversed(tabs)), [], user, 5, request, None, cancelled)
        self.assertTrue(tabs[0][1].CurrentIsSelected)

    def test_the_tab_in_front_on_the_site_is_taken_without_selecting_others(self):
        from types import SimpleNamespace

        from swift_click.system.browser_worker import site_tabs
        selections = []
        class Pattern:
            def __init__(self, selected): self.CurrentIsSelected = selected
            def Select(self): selections.append(self)
        class Element:
            def __init__(self, ident): self.ident = ident
            def GetRuntimeId(self): return [self.ident]
        class Address:
            def GetCurrentPattern(self, _):
                return SimpleNamespace(QueryInterface=lambda _: SimpleNamespace(
                    CurrentValue='https://www.youtube.com/watch?v=1'))
        tabs = [(Element(1), Pattern(False), 'Mail'), (Element(2), Pattern(True), 'Video')]
        user = SimpleNamespace(GetForegroundWindow=lambda: 5)
        request = {'operation': 'site', 'match': 'https://www.youtube.com/', 'expires': 1e12}
        result = site_tabs(tabs, [Address()], user, 5, request, SimpleNamespace(IUIAutomationValuePattern=None))
        self.assertEqual(result, {'matches': [{'title': 'Video', 'token': [2]}]})
        self.assertEqual(selections, [])

    def test_a_known_service_under_a_site_is_told_apart(self):
        from swift_click.core.destinations import SITES, same_site
        from swift_click.ui.window_catalog import address_site
        self.assertTrue(same_site('https://www.youtube.com/watch?v=1', SITES['YouTube']))
        self.assertFalse(same_site('https://music.youtube.com/', SITES['YouTube']))
        self.assertTrue(same_site('https://music.youtube.com/watch?v=1', SITES['YouTube Music']))
        self.assertTrue(same_site('https://m.youtube.com/', SITES['YouTube']))
        self.assertEqual(address_site('https://music.youtube.com/'), 'YouTube Music')
        self.assertEqual(address_site('https://play.max.com/'), 'Max')

    def test_chromium_browsers_are_supported_on_windows(self):
        from unittest.mock import patch

        from swift_click.system import browser_tabs
        with patch.object(browser_tabs.sys, 'platform', 'win32'):
            for name in ('msedge.exe', 'chrome.exe', 'brave.exe', 'vivaldi.exe', 'opera.exe'):
                self.assertTrue(browser_tabs.supported('C:/Programs/' + name), name)
            self.assertFalse(browser_tabs.supported('C:/Programs/firefox.exe'))

    def test_parent_asks_the_helper_to_cancel_before_killing_it(self):
        from swift_click.system.browser_tabs import cancel_helper
        written = []
        control = SimpleNamespaceIO(written)
        child = unittest.mock.Mock()
        cancel_helper(child, control, grace=.01)
        self.assertEqual(written, ['cancel\n'])
        child.communicate.assert_called_once_with(timeout=.01)


class SimpleNamespaceIO:
    def __init__(self, written): self.written = written
    def write(self, text): self.written.append(text)
    def flush(self): pass


class TabExecution(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.native=FakeWindows()
        self.service=WindowActions(self.native,send=lambda *_:None,timeout=.02)
        self.cfg=copy.deepcopy(DEFAULT)
        self.cfg['windows']={'mywhoosh':dict(self.native.windows[0].identity(),name='MyWhoosh'),
                             'video':dict(self.native.windows[1].identity(),name='YouTube',tab_match='YouTube')}
    async def asyncTearDown(self): await self.service.close()
    async def test_selects_tab_before_sending_video_key(self):
        order=[]
        def select(handle,match,stop):
            self.assertEqual(self.native.active,handle)
            order.append('tab')
        self.service.send=lambda *_:order.append('key')
        with patch('swift_click.system.browser_tabs.select_tab',side_effect=select):
            await self.service.run('seek_forward',self.cfg)
        self.assertEqual(order,['tab','key'])
    async def test_ambiguous_tab_sends_no_key(self):
        from unittest.mock import Mock
        self.service.send=Mock()
        with patch('swift_click.system.browser_tabs.select_tab',side_effect=RuntimeError('Tab missing or ambiguous')):
            with self.assertRaisesRegex(RuntimeError,'ambiguous'):
                await self.service.run('seek_forward',self.cfg)
        self.service.send.assert_not_called()
    async def test_switch_between_tabs_in_same_window(self):
        self.cfg['windows']['second']=dict(self.cfg['windows']['video'],name='Netflix',tab_match='Netflix')
        self.cfg['routines']['test']={'name':'Switch tabs','return':False,'steps':[{'action':'switch','window_id':'video','other_window_id':'second'}]}
        self.native.active=20
        selected=['YouTube']
        def switch(handle, first, second, stop):
            self.assertEqual(handle,self.native.active)
            selected[0] = second if selected[0] == first else first
            return selected[0] == second
        with patch('swift_click.system.browser_tabs.switch_tabs',side_effect=switch) as run:
            await self.service.run({'action':'routine','routine_id':'test'},self.cfg)
            self.assertEqual(selected[0],'Netflix')
            await self.service.run({'action':'routine','routine_id':'test'},self.cfg)
            self.assertEqual(selected[0],'YouTube')
            self.assertEqual(run.call_count,2)

    async def test_switch_from_browser_window_even_when_another_tab_is_active(self):
        self.cfg['routines']['test'] = {'name':'Switch', 'return':False, 'steps':[
            {'action':'switch', 'window_id':'video', 'other_window_id':'mywhoosh'}]}
        self.native.active = 20
        with patch('swift_click.system.browser_tabs.list_tabs', side_effect=AssertionError('Different windows need no tab lookup')), \
             patch('swift_click.system.browser_tabs.select_tab') as select:
            await self.service.run({'action':'routine', 'routine_id':'test'},self.cfg)
            self.assertEqual(self.native.active,10)
            select.assert_not_called()
            await self.service.run({'action':'routine', 'routine_id':'test'},self.cfg)
            self.assertEqual(self.native.active,20)
            self.assertEqual(select.call_args.args[:2],(20,'YouTube'))

    async def test_switch_keeps_the_verified_browser_after_tab_changes_its_caption(self):
        path = "C:/Browser/msedge.exe"
        self.native.windows[1] = Window(20,path,"YouTube - Edge")
        self.native.windows.append(Window(21,path,"Other - Edge"))
        self.native.active = 20
        self.cfg["windows"]["video"] = {"path":path,"title":"Old video - Edge","tab_match":"YouTube"}
        self.cfg["windows"]["second"] = {"path":path,"title":"YouTube - Edge","tab_match":"Netflix"}
        self.cfg["routines"]["test"] = {"name":"Switch", "return":False, "steps":[
            {"action":"switch", "window_id":"video", "other_window_id":"second"}]}
        def listed(handle, stop):
            return [{"title":"YouTube","selected":True}] if handle == 20 else [{"title":"Other","selected":True}]
        with patch("swift_click.system.browser_tabs.list_tabs",side_effect=listed) as list_tabs, patch("swift_click.system.browser_tabs.switch_tabs") as switch:
            await self.service.run({"action":"routine","routine_id":"test"},self.cfg)
            self.native.windows[1] = Window(20,path,"Netflix - Edge")
            await self.service.run({"action":"routine","routine_id":"test"},self.cfg)
            self.assertEqual(list_tabs.call_count,2)
            self.assertEqual([call.args[0] for call in switch.call_args_list],[20,20])
    def website(self, title='Ride - YouTube - Edge'):
        self.native.windows[1] = Window(20, 'C:/Browser/msedge.exe', title)
        self.cfg['windows']['video'] = {'path':'C:/Browser/msedge.exe', 'title':'Old video', 'name':'YouTube',
                                        'kind':'website', 'url':'https://www.youtube.com/'}

    async def test_continuous_hold_reads_the_website_once_per_press(self):
        import threading
        self.website()
        sent = []
        self.service.send = lambda action, stop: sent.append(action)
        press = threading.Event()
        with patch('swift_click.system.browser_tabs.resolve_site', return_value=[{'title':'Ride', 'token':[7]}]) as site, \
             patch('swift_click.system.browser_tabs.current_site', return_value=True) as current:
            for _ in range(3):
                await self.service.run('seek_forward', self.cfg, press, hold=True)
            # The first step scans, then selects the found tab: two site requests, once.
            self.assertEqual((site.call_count, current.call_count, len(sent)), (2, 1, 3))
            # A new press verifies the website again (one request: the tab is known).
            await self.service.run('seek_forward', self.cfg, threading.Event(), hold=True)
            self.assertEqual((site.call_count, current.call_count, len(sent)), (3, 2, 4))

    async def test_continuous_hold_stops_when_the_video_loses_focus(self):
        import threading
        self.website()
        sent = []
        self.service.send = lambda action, stop: sent.append(action)
        press = threading.Event()
        with patch('swift_click.system.browser_tabs.resolve_site', return_value=[{'title':'Ride', 'token':[7]}]), \
             patch('swift_click.system.browser_tabs.current_site', return_value=True):
            await self.service.run('seek_forward', self.cfg, press, hold=True)
            self.native.active = 30
            with self.assertRaisesRegex(RuntimeError, 'lost focus'):
                await self.service.run('seek_forward', self.cfg, press, hold=True)
        self.assertEqual(len(sent), 1)

    async def test_fullscreen_video_is_accepted_only_when_its_caption_names_the_site(self):
        from swift_click.system.browser_tabs import TABS_HIDDEN, TabsHidden
        self.website()
        sent = []
        self.service.send = lambda action, stop: sent.append(action)
        with patch('swift_click.system.browser_tabs.resolve_site', side_effect=TabsHidden(TABS_HIDDEN)), \
             patch('swift_click.system.browser_tabs.current_site', side_effect=TabsHidden(TABS_HIDDEN)):
            await self.service.run('seek_forward', self.cfg)
            self.assertEqual(sent, ['seek_forward'])
            self.native.windows[1] = Window(20, 'C:/Browser/msedge.exe', 'Search results - Edge')
            with self.assertRaisesRegex(RuntimeError, 'unavailable'):
                await self.service.run('seek_forward', self.cfg)
        self.assertEqual(sent, ['seek_forward'])

    async def test_fullscreen_keeps_a_site_verified_earlier_in_this_window(self):
        from swift_click.system.browser_tabs import TABS_HIDDEN, TabsHidden
        self.website()
        sent = []
        self.service.send = lambda action, stop: sent.append(action)
        with patch('swift_click.system.browser_tabs.resolve_site', return_value=[{'title':'Ride', 'token':[7]}]), \
             patch('swift_click.system.browser_tabs.current_site', return_value=True):
            await self.service.run('seek_forward', self.cfg)
        # Fullscreen now hides the tabs and the caption no longer names the service.
        self.native.windows[1] = Window(20, 'C:/Browser/msedge.exe', 'Ride - Edge')
        with patch('swift_click.system.browser_tabs.resolve_site', side_effect=TabsHidden(TABS_HIDDEN)), \
             patch('swift_click.system.browser_tabs.current_site', side_effect=TabsHidden(TABS_HIDDEN)):
            await self.service.run('seek_forward', self.cfg)
        self.assertEqual(sent, ['seek_forward'] * 2)

    async def test_cancelled_browser_request_is_a_cancellation_not_an_error(self):
        import threading
        self.website()
        stop = threading.Event()
        def cancelled(*_args, **_kw):
            stop.set()  # A newer press or the button release.
            raise RuntimeError('Cancelled')
        with patch('swift_click.system.browser_tabs.resolve_site', side_effect=cancelled):
            self.assertFalse(await self.service.run('seek_forward', self.cfg, stop))
        self.assertEqual(self.service.result, 'Cancelled')

    async def test_refused_steering_release_is_retried_before_the_next_action(self):
        import threading
        released = []
        def up(arrow):
            if not released:
                released.append(None)
                raise RuntimeError("Windows did not release the arrow key")
            released.append(arrow)
        self.service.up = up
        self.service.down = lambda arrow: None
        self.cfg['navigation']['press_ms'] = 100
        self.native.active = 10
        with self.assertRaisesRegex(RuntimeError, 'release'):
            await self.service.run('whoosh_left', self.cfg, threading.Event())
        self.assertEqual(self.service.unreleased, {'steer_left'})
        with patch('swift_click.system.browser_tabs.select_tab'):
            await self.service.run('seek_forward', self.cfg)
        self.assertEqual(released[1:], ['steer_left'])
        self.assertEqual(self.service.unreleased, set())

    async def test_owned_game_window_switches_to_browser(self):
        self.cfg['windows']['video'].pop('tab_match')
        self.native.windows[0]=Window(10,'C:/MyWhoosh.exe','Game')
        self.native.windows.append(Window(11,'C:/MyWhoosh.exe','Game surface'))
        self.cfg['windows']['mywhoosh']=dict(self.native.windows[0].identity(),name='MyWhoosh')
        self.native.active=11
        await self.service.run('switch_windows',self.cfg)
        self.assertEqual(self.native.active,20)
