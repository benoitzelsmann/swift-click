"""Verified, cancellable foreground actions. Native handles never enter configuration."""
import asyncio
import logging
import ctypes as c
import os
import sys
import threading
import time
from ctypes import wintypes as w
from dataclasses import dataclass

from swift_click.system.media_controls import arrow_down, arrow_up, send_video_key
from swift_click.system.mouse_controls import click, resolve, scroll
from swift_click.core import riding_app
from swift_click.core.settings import action_id, role_ref, routine_steps, step_problem
from swift_click.mywhoosh.ride_bar import ACTIONS as RIDE_BUTTONS

log = logging.getLogger(__name__)

# Pause between repeated ERG intensity clicks so MyWhoosh registers each one.
INTENSITY_CLICK_GAP = .08
# A junction tile clicked turns blue-violet within this time, or it is clicked once more.
JUNCTION_SETTLE = .6
JUNCTION_CLICKS = 2


@dataclass(frozen=True)
class Window:
    handle: int
    path: str
    title: str
    app_id: str = ""

    def identity(self):
        return {"path": self.path, "title": self.title}


class NativeWindows:
    def __init__(self):
        if sys.platform != "win32":
            raise RuntimeError("Window controls require Windows in this version.")
        self.api = c.WinDLL("user32",use_last_error=True)
        self.kernel = c.WinDLL("kernel32",use_last_error=True)
        self.callback = c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
        signatures = {
            "EnumWindows":([self.callback,w.LPARAM],w.BOOL),
            "IsWindowVisible":([w.HWND],w.BOOL), "IsIconic":([w.HWND],w.BOOL),
            "GetWindowTextLengthW":([w.HWND],c.c_int),
            "GetWindowTextW":([w.HWND,w.LPWSTR,c.c_int],c.c_int),
            "GetWindowThreadProcessId":([w.HWND,c.POINTER(w.DWORD)],w.DWORD),
            "GetForegroundWindow":([],w.HWND),
            "SetForegroundWindow":([w.HWND],w.BOOL),
            "ShowWindowAsync":([w.HWND,c.c_int],w.BOOL),
            "SetWindowPos":([w.HWND,w.HWND,c.c_int,c.c_int,c.c_int,c.c_int,w.UINT],w.BOOL),
            "GetAncestor":([w.HWND,w.UINT],w.HWND),
            "WindowFromPoint":([w.POINT],w.HWND),
            "GetWindowRect":([w.HWND,c.POINTER(w.RECT)],w.BOOL),
            "GetClientRect":([w.HWND,c.POINTER(w.RECT)],w.BOOL),
            "ClientToScreen":([w.HWND,c.POINTER(w.POINT)],w.BOOL),
            "PostMessageW":([w.HWND,w.UINT,w.WPARAM,w.LPARAM],w.BOOL),
            "IsWindow":([w.HWND],w.BOOL),
            "AttachThreadInput":([w.DWORD,w.DWORD,w.BOOL],w.BOOL),
            "PeekMessageW":([c.POINTER(w.MSG),w.HWND,w.UINT,w.UINT,w.UINT],w.BOOL),
            "GetAsyncKeyState":([c.c_int],c.c_short),
            "IsHungAppWindow":([w.HWND],w.BOOL),
            "MonitorFromWindow":([w.HWND,w.DWORD],w.HMONITOR),
        }
        for name,(args,result) in signatures.items():
            func = getattr(self.api,name)
            func.argtypes,func.restype = args,result
        self.kernel.OpenProcess.argtypes = [w.DWORD,w.BOOL,w.DWORD]
        self.kernel.OpenProcess.restype = w.HANDLE
        self.kernel.QueryFullProcessImageNameW.argtypes = [w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD)]
        self.kernel.QueryFullProcessImageNameW.restype = w.BOOL
        self.kernel.CloseHandle.argtypes = [w.HANDLE]
        self.kernel.GetCurrentThreadId.restype = w.DWORD

    def describe(self, handle):
        pid = w.DWORD()
        self.api.GetWindowThreadProcessId(handle,c.byref(pid))
        process = self.kernel.OpenProcess(0x1000,False,pid.value)
        if not process:
            return None
        try:
            size = w.DWORD(32768)
            path = c.create_unicode_buffer(size.value)
            if not self.kernel.QueryFullProcessImageNameW(process,0,path,c.byref(size)):
                return None
            title = c.create_unicode_buffer(self.api.GetWindowTextLengthW(handle)+1)
            self.api.GetWindowTextW(handle,title,len(title))
            return Window(int(handle),path.value,title.value) if title.value else None
        finally:
            self.kernel.CloseHandle(process)

    def list(self):
        found = []
        def visit(handle,_):
            if self.api.IsWindowVisible(handle):
                pid = w.DWORD()
                self.api.GetWindowThreadProcessId(handle,c.byref(pid))
                window = self.describe(handle) if pid.value != os.getpid() else None
                if window:
                    found.append(window)
            return True
        callback = self.callback(visit)
        if not self.api.EnumWindows(callback,0):
            raise OSError("Open windows could not be read")
        return found

    def foreground(self):
        return int(self.api.GetForegroundWindow() or 0)

    def activate(self, handle):
        if self.api.IsIconic(handle):
            self.api.ShowWindowAsync(handle,9)
            deadline = time.monotonic() + .4
            while self.api.IsIconic(handle) and time.monotonic() < deadline:
                time.sleep(.01)
        if self.api.SetForegroundWindow(handle):
            return
        # A BLE callback runs on a worker, outside the foreground input queue.
        # Join that queue only for the activation request, then always detach.
        # Do not inject Alt/clicks or alter the system foreground-lock policy.
        foreground = self.foreground()
        if not foreground or self.api.IsHungAppWindow(foreground) or self.api.IsHungAppWindow(handle):
            if not foreground: self.browser_focus(handle)
            return
        if any(self.api.GetAsyncKeyState(key) & 0x8000 for key in range(1,256)):
            return
        message = w.MSG()
        self.api.PeekMessageW(c.byref(message),None,0,0,0)
        caller = self.kernel.GetCurrentThreadId()
        threads = {self.api.GetWindowThreadProcessId(foreground,None),
                   self.api.GetWindowThreadProcessId(handle,None)} - {0,caller}
        attached = []
        try:
            for thread in sorted(threads):
                if self.api.AttachThreadInput(caller,thread,True):
                    attached.append(thread)
                else:
                    break
            else:
                if self.foreground() == foreground:
                    self.api.SetForegroundWindow(handle)
        finally:
            for thread in reversed(attached):
                self.api.AttachThreadInput(caller,thread,False)
        if self.foreground()!=handle:
            self.browser_focus(handle)

    def browser_focus(self, handle):
        from swift_click.system.browser_tabs import request, supported
        target=self.describe(handle)
        if target and supported(target.path):
            try: request('focus',handle)
            except RuntimeError: pass

    def root_owner(self, handle):
        return int(self.api.GetAncestor(handle,3) or handle)

    def window_at(self, point):
        handle = self.api.WindowFromPoint(w.POINT(*point))
        root = self.api.GetAncestor(handle, 2)
        return self.describe(root) if root else None

    def client_rect(self, handle):
        rect, origin = w.RECT(), w.POINT(0, 0)
        if not self.api.GetClientRect(handle, c.byref(rect)) or not self.api.ClientToScreen(handle, c.byref(origin)):
            raise RuntimeError("MyWhoosh window unavailable")
        return origin.x, origin.y, rect.right - rect.left, rect.bottom - rect.top

    def point_visible(self, handle, point):
        rect = w.RECT()
        if not self.api.GetWindowRect(handle,c.byref(rect)):
            return False
        x,y = point
        under = self.api.WindowFromPoint(w.POINT(x,y))
        return (rect.left <= x < rect.right and rect.top <= y < rect.bottom
                and int(self.api.GetAncestor(under,2) or 0) == handle)

    def minimize(self, handle):
        self.api.ShowWindowAsync(handle,6)

    def minimized(self, handle):
        return bool(self.api.IsIconic(handle))

    def close_window(self, handle):
        if not self.api.PostMessageW(handle,0x10,0,0):
            raise RuntimeError("Windows refused to close the window")

    def exists(self, handle):
        return bool(self.api.IsWindow(handle))


class MacNativeWindows:
    """The NativeWindows interface on macOS; handles are Quartz window numbers."""
    def __init__(self):
        from swift_click.system import mac_native
        self.mac = mac_native

    @staticmethod
    def _window(found):
        return Window(found.handle, found.path, found.title) if found else None

    def describe(self, handle):
        return self._window(self.mac.window_info(handle))

    def list(self):
        return [self._window(found) for found in self.mac.list_windows()]

    def foreground(self):
        return self.mac.foreground()

    def activate(self, handle):
        self.mac.activate(handle)

    def browser_focus(self, handle):
        pass

    def root_owner(self, handle):
        return handle

    def window_at(self, point):
        return self._window(self.mac.window_at(point))

    def client_rect(self, handle):
        found = self.mac.window_info(handle)
        if found is None:
            raise RuntimeError("MyWhoosh window unavailable")
        return found.bounds

    def point_visible(self, handle, point):
        # Any window in front (banner, Picture in Picture, toolbar) blocks the click.
        return self.mac.window_number_at(point) == handle

    def minimize(self, handle):
        self.mac.minimize(handle)

    def minimized(self, handle):
        return self.mac.minimized(handle)

    def close_window(self, handle):
        self.mac.close_window(handle)

    def exists(self, handle):
        return self.mac.exists(handle)


class CancelledAction(Exception):
    pass


class DestinationChoiceRequired(RuntimeError):
    pass


class SiteMissing(RuntimeError):
    pass


class AppNotOpen(RuntimeError):
    """The riding app is not on this computer, or not started."""


class Cancellation:
    def __init__(self, *events):
        self.events = events
    def is_set(self):
        return any(event.is_set() for event in self.events)


class WindowActions:
    def __init__(self, native=None, *, send=send_video_key, down=arrow_down, up=arrow_up,
                 mouse=click, point=resolve, timeout=1., junction=None, intensity=None, menu_look=None,
                 wheel=scroll, ride_look=None):
        self._native = native
        self.junction = junction
        self.intensity = intensity
        # menu_look(client) gives the MyWhoosh window's menu Page now (tests replace it).
        from swift_click.mywhoosh.menu_navigation import MenuNavigator
        self.menu = MenuNavigator()
        self.menu_look = menu_look
        self.menu_window = None  # the MyWhoosh window the menu frame is over
        # ride_look(client) gives the MyWhoosh window's ride Screen now (tests replace it).
        self.ride_look = ride_look
        self.wheel = wheel
        self.send, self.down, self.up = send, down, up
        self.mouse, self.point, self.timeout = mouse, point, timeout
        self.session = {}
        self.site_sessions = {}
        self.pending_choice = None
        self.lock = threading.Lock()
        self.current = None
        # The cancellation shared by ERG intensity presses in a row, and how many of them remain.
        self.intensity_run = None
        self.intensity_waiting = 0
        self.workers = set()
        self.result = ""
        self.last_target = None
        # (press, ref, window) verified at the first step of a continuous hold.
        self.held_target = None
        # Held keys whose release Windows refused (secure desktop): retried later.
        self.unreleased = set()
        if point is resolve:
            # Positions captured on a window follow that window when it moves or resizes.
            from swift_click.system import mouse_controls
            mouse_controls.window_locator = self.window_rect

    def window_rect(self, identity):
        """Client rectangle of the one open window matching identity, or None."""
        path = identity["path"].casefold()
        live = [window for window in self.native.list() if window.path.casefold() == path]
        titled = [window for window in live if window.title == identity["title"]]
        chosen = titled if len(titled) == 1 else live if len(live) == 1 else []
        if len(chosen) != 1 or self.native.minimized(chosen[0].handle):
            return None
        return self.native.client_rect(chosen[0].handle)

    @property
    def native(self):
        if self._native is None:
            self._native = MacNativeWindows() if sys.platform == "darwin" else NativeWindows()
        return self._native

    def select(self, role, window):
        self.session[role] = window
        self.site_sessions.pop(role, None)

    def require_choice(self, ref, identity, choices):
        self.pending_choice = (ref, dict(identity) if identity is not None else None, choices)
        raise DestinationChoiceRequired("Several destinations match. Choose one in Swift Click.")

    def choose_pending(self, index, config):
        ref, identity, choices = self.pending_choice
        if config['windows'].get(ref) != identity:
            self.pending_choice = None
            raise RuntimeError("Destination changed; try the action again")
        window, token, _ = choices[index]
        current = self.native.describe(window.handle)
        if not current or current.path.casefold() != window.path.casefold():
            raise RuntimeError("Target window is closed")
        if identity is None:  # MyWhoosh detected automatically: remember the window chosen.
            self.session[ref] = window
            self.pending_choice = None
            return
        self.session[ref] = Window(window.handle, identity['path'], identity['title'], window.app_id)
        if token is not None:
            self.site_sessions[ref] = (identity['url'], window, token)
        self.pending_choice = None

    def hidden_site_ok(self, ref, identity, window):
        """Accept a browser whose tabs are hidden (fullscreen) only when this session
        already verified the site in that window, or its caption names the service."""
        from swift_click.core.destinations import site_named
        cached = self.site_sessions.get(ref)
        if cached and cached[0] == identity['url'] and cached[1].handle == window.handle:
            return True
        current = self.native.describe(window.handle)
        return bool(current and site_named(current.title, identity['url']))

    def current_site_ok(self, ref, identity, handle, stop):
        from swift_click.system.browser_tabs import TabsHidden, current_site
        try:
            return current_site(handle, identity['url'], stop)
        except TabsHidden:
            window = self.native.describe(handle)
            return bool(window and self.hidden_site_ok(ref, identity, window))

    def site_target(self, ref, identity, candidates, stop):
        from swift_click.system.browser_tabs import TabsHidden, resolve_site
        cached = self.site_sessions.get(ref)
        previous = self.native.describe(self.native.foreground())
        found = []
        try:
            if cached and cached[0] == identity['url']:
                window = next((w for w in candidates if w.handle == cached[1].handle and w.path.casefold() == cached[1].path.casefold()), None)
                if window:
                    self.focus(window, stop)
                    try:
                        matches = resolve_site(window.handle, identity['url'], stop, cached[2])
                    except TabsHidden:
                        return window  # Verified earlier in this window; now fullscreen.
                    if len(matches) == 1:
                        self.site_sessions[ref] = (identity['url'], window, matches[0]['token'])
                        return window
            for window in candidates:
                self.focus(window, stop)
                try:
                    tabs = resolve_site(window.handle, identity['url'], stop)
                except TabsHidden:
                    if not self.hidden_site_ok(ref, identity, window):
                        raise
                    found.append((window, None, window.title))
                    continue
                for tab in tabs:
                    found.append((window, tab['token'], tab['title']))
            if len(found) > 1:
                self.require_choice(ref, identity, found)
            if not found:
                raise SiteMissing("Website is not open")
            window, token, _ = found[0]
            self.focus(window, stop)
            if token is None:
                return window  # Fullscreen browser named by its caption; no tab to select.
            matches = resolve_site(window.handle, identity['url'], stop, token)
            if len(matches) != 1:
                raise RuntimeError("Website changed; try the action again")
            self.site_sessions[ref] = (identity['url'], window, token)
            return window
        except Exception:
            # Restore only while we still own one of the candidate windows.
            if previous and self.native.foreground() in {w.handle for w in candidates} and not stop.is_set():
                try:
                    self.focus(previous, stop)
                except Exception:  # noqa: BLE001, S110 - report the original error, not the failed restore
                    pass
            raise

    def active(self, window):
        foreground=self.native.foreground()
        same=foreground==window.handle
        if not same and hasattr(self.native,'root_owner'):
            same=self.native.root_owner(foreground)==self.native.root_owner(window.handle)
        if not same:
            current=self.native.describe(foreground)
            same=bool(current and riding_app.any_app_path(os.path.basename(window.path)) and current.path.casefold()==window.path.casefold())
        return same

    def switch(self, first, second, config, stop, *, resume=False):
        live = self.native.list()
        # Resolving a website may temporarily select tabs. Decide from the original foreground.
        original = self.native.foreground()
        if any(config['windows'].get(r, {}).get('kind') == 'website' for r in (first, second)):
            first_identity = config['windows'].get(first)
            active = self.native.describe(original)
            if first_identity:
                first_active = bool(active and active.path.casefold() == first_identity['path'].casefold())
            else:  # MyWhoosh detected automatically.
                from swift_click.core.destinations import protected_game
                first_active = bool(active and protected_game({'path': active.path}))
            if first_active and first_identity and first_identity.get('kind') == 'website':
                first_active = self.current_site_ok(first, first_identity, original, stop)
            ref = second if first_active or (resume and self.last_target and self.last_target[0] == first) else first
            target = self.open_target(ref, config, stop)
            self.focus_target(ref, target, config, stop)
            return target
        start = self.target(first,config,live,stop=stop)
        end = self.target(second,config,live,stop=stop)
        start_active = self.active(start)
        end_active = start_active if start.handle == end.handle else self.active(end)
        # Clicking Test gives Swift Click focus before the worker can see the
        # previous target. Only the test entry point can resume that context.
        resume_first = (resume and not (start_active or end_active)
                        and self.last_target == (first, config["windows"].get(first, {}), start.handle))
        if start.handle == end.handle:
            first_tab = config["windows"].get(first, {}).get("tab_match")
            second_tab = config["windows"].get(second, {}).get("tab_match")
            if not first_tab or not second_tab or first_tab.casefold() == second_tab.casefold():
                raise RuntimeError("Choose two different browser tabs")
            if not start_active:
                self.focus_target(second if resume_first else first,start,config,stop)
                return start
            from swift_click.system.browser_tabs import switch_tabs
            self.focus(start,stop)
            selected = switch_tabs(start.handle,first_tab,second_tab,stop)
            self.verify(start,stop)
            self.remember_target(second if selected else first,start,config)
            return start
        ref, target = (second,end) if start_active or resume_first else (first,start)
        self.focus_target(ref,target,config,stop)
        return target

    def remember_target(self, ref, window, config):
        self.last_target = (ref, dict(config["windows"].get(ref, {})), window.handle)

    def focus_target(self, ref, window, config, stop):
        self.focus(window,stop)
        identity = config['windows'].get(ref, {})
        if (identity.get('kind') == 'website'
                and not self.current_site_ok(ref, identity, window.handle, stop)):
            raise RuntimeError("Website changed; input stopped")
        match=identity.get('tab_match')
        if match:
            from swift_click.system.browser_tabs import select_tab
            select_tab(window.handle,match,stop)
        self.verify(window,stop)
        self.remember_target(ref,window,config)

    def media_target(self, role, windows=None):
        """The window playing video or music, found by itself when none was saved for it."""
        live = windows if windows is not None else self.native.list()
        cached = self.session.get(role)
        if cached:
            for win in live:
                if win.handle == cached.handle and win.path.casefold() == cached.path.casefold():
                    return win
        from swift_click.system.window_discovery import playing_windows
        handles = playing_windows(live)
        found = next((win for handle in handles for win in live if win.handle == handle), None)
        if found is None:
            raise RuntimeError("No video or music found: start one in its app or browser")
        self.session[role] = found
        return found

    def game_target(self, role, windows=None, stop=None):
        """The riding app (MyWhoosh or TPV) found by its program name when no window was saved for it."""
        live = windows if windows is not None else self.native.list()
        games = [win for win in live if riding_app.is_app_path(win.path)]
        cached = self.session.get(role)
        if cached:
            for win in games:
                if win.handle == cached.handle and win.path.casefold() == cached.path.casefold():
                    return win
        if not games:
            raise AppNotOpen("{app} is not open: start it, then try again".format(app=riding_app.name()))
        if len(games) > 1:
            if stop is not None:
                self.require_choice(role, None, [(win, None, win.title) for win in games])
            raise RuntimeError("Several {app} windows are open. Select the target on the Windows page.".format(
                app=riding_app.name()))
        if stop is not None:
            self.select(role, games[0])
        return games[0]

    @staticmethod
    def saved_identity(ref, config):
        """The window saved for ref; a riding app window saved for the other app does not count."""
        identity = config.get("windows",{}).get(ref)
        if (identity and (ref == "mywhoosh" or (ref is not None and ref == role_ref(config, "mywhoosh")))
                and riding_app.any_app_path(identity.get("path", "")) and not riding_app.is_app_path(identity.get("path", ""))):
            return None
        return identity

    def target(self, role, config, windows=None, *, stop=None):
        identity = self.saved_identity(role, config)
        if not identity:
            if role == "mywhoosh" or (role is not None and role == role_ref(config, "mywhoosh")):
                return self.game_target(role, windows, stop)
            if role == "video":
                return self.media_target(role, windows)
            raise RuntimeError("Select the {target} window under Applications and media".format(target=riding_app.name() if role == "mywhoosh" else "Video"))
        if identity.get('needs_review'):
            raise RuntimeError("Review this destination in Applications and media")
        live = windows if windows is not None else self.native.list()
        # The riding app moves folder at each update: any window of the same app matches.
        candidates = [win for win in live if win.path.casefold() == identity["path"].casefold()
                      or (riding_app.is_app_path(identity["path"]) and riding_app.is_app_path(win.path))]
        if identity.get("app_id") and sys.platform == "win32":
            from swift_click.system.window_discovery import window_app_id
            candidates = [win for win in live if (win.app_id or window_app_id(win.handle)).casefold() == identity["app_id"].casefold()]
        if identity.get('kind') == 'website':
            if stop is not None:
                return self.site_target(role, identity, candidates, stop)
            if len(candidates) == 1:
                return candidates[0]  # Read-only availability; no claim that the site's tab was verified.
            raise RuntimeError("Show this destination to check its website")
        cached = self.session.get(role)
        if cached and all(cached.identity()[k] == identity[k] for k in ("path","title")):
            for win in candidates:
                if win.handle == cached.handle:
                    return win
        exact = [win for win in candidates if win.title == identity["title"]]
        matches = exact if exact else candidates
        if len(matches) > 1 and identity.get("tab_match") and stop is not None:
            from swift_click.system.browser_tabs import list_tabs, matching_tabs
            resolved = []
            for candidate in matches:
                self.check(stop)
                tabs = matching_tabs(list_tabs(candidate.handle,stop),identity["tab_match"])
                if len(tabs) > 1:
                    raise RuntimeError("Tab missing or ambiguous: select it again under Applications and media")
                if tabs:
                    resolved.append(candidate)
            matches = resolved
        if len(matches) != 1:
            if len(matches) > 1 and stop is not None:
                self.require_choice(role, identity, [(win, None, win.title) for win in matches])
            raise RuntimeError("Window missing or ambiguous: select it again under Applications and media")
        window = matches[0]
        if stop is not None:
            # Browser captions follow the active tab. Remember the verified handle
            # for this session while retaining the original persisted identity.
            self.select(role, Window(window.handle, identity["path"], identity["title"], window.app_id))
        return window

    def check(self, stop):
        if stop.is_set():
            raise CancelledAction()

    def focus(self, window, stop):
        self.check(stop)
        current = self.native.describe(window.handle)
        if not current or current.path.casefold() != window.path.casefold():
            raise RuntimeError("Target window is closed")
        original=self.native.describe(self.native.foreground())
        if self.native.foreground() != window.handle:
            self.native.activate(window.handle)
        deadline = time.monotonic() + self.timeout
        while self.native.foreground() != window.handle:
            self.check(stop)
            if time.monotonic() >= deadline:
                if original and self.native.foreground()==0 and hasattr(self.native,'minimized') and self.native.minimized(original.handle):
                    self.native.activate(original.handle)
                raise RuntimeError("Windows refused activation; no input sent")
            time.sleep(.01)
        self.check(stop)

    def verify(self, window, stop):
        self.check(stop)
        if self.native.foreground() != window.handle:
            raise RuntimeError("Target lost focus; input stopped")

    def release_pending(self):
        for arrow in list(self.unreleased):
            try:
                self.up(arrow)
            except Exception:  # noqa: BLE001, S112 - still refused: try again next time
                continue
            self.unreleased.discard(arrow)

    def perform(self, binding, config, stop, hold, resume_switch=False, press=None):
        with self.lock:
            self.release_pending()
            self.check(stop)
            action = action_id(binding)
            if action in ("mouse_click","mouse_position"):
                self.mouse(config["positions"][binding["position_id"]] if action == "mouse_position" else None,stop)
                return
            previous = self.native.describe(self.native.foreground())
            routine = config["routines"][binding["routine_id"]] if action == "routine" else None
            if routine:
                return self.sequence(routine,config,stop,previous,resume_switch=resume_switch)
            if action == "switch_windows":
                self.switch(role_ref(config,"mywhoosh") or "mywhoosh",role_ref(config,"video") or "video",config,stop)
                return
            role = "video" if action.startswith("seek_") else "mywhoosh"
            ref = role_ref(config,role) or role
            held = self.held_target
            if press is not None and held and held[0] is press and held[1] == ref:
                # Later repeats of one continuous hold keep the destination verified at
                # its first step and only check it still has focus. Re-reading browser
                # tabs every repeat was slow and failed when a fullscreen video hid them.
                target = held[2]
                self.verify(target,stop)
            else:
                target = self.target(ref,config,stop=stop)
                self.focus_target(ref,target,config,stop)
                self.held_target = (press, ref, target) if press is not None else None
            self.operate(action,target,None,config,stop,hold)
            self.check(stop)

    def sequence(self, routine, config, stop, previous, *, resume_switch=False):
        steps = routine_steps(routine,config)
        if not steps or len(steps) > 32:
            raise RuntimeError("A routine needs 1 to 32 steps")
        for step in steps:
            problem = step_problem(step,config)
            if problem:
                raise RuntimeError(problem)
            if step["action"] == "click":
                self.point(config["positions"][step["position_id"]])
        owned = None
        try:
            for index,step in enumerate(steps):
                self.check(stop)
                if owned is not None and self.native.foreground() != owned:
                    raise RuntimeError("Target lost focus; input stopped")
                self.result = f"Step {index+1} of {len(steps)}"
                action = step["action"]
                if action == "wait":
                    self.pause(step["seconds"],stop,owned)
                    continue
                ref = step["window_id"]
                if action == "switch":
                    owned = self.switch(ref,step["other_window_id"],config,stop,
                                        resume=resume_switch and index == 0).handle
                    continue
                try:
                    target = self.open_target(ref,config,stop) if action == "open" else self.target(ref,config,stop=stop)
                except DestinationChoiceRequired:
                    raise
                except RuntimeError as exc:
                    # Say which step and destination stopped the routine.
                    name = config["windows"].get(ref, {}).get("name") or ref
                    kind = SiteMissing if isinstance(exc, SiteMissing) else RuntimeError
                    raise kind(f"#{index+1} · {name} — {exc}") from exc
                if action in ("minimize","close"):
                    current = self.native.describe(target.handle)
                    if not current or current.path.casefold() != target.path.casefold():
                        raise RuntimeError("Target window is closed")
                    if action == "minimize":
                        self.native.minimize(target.handle)
                        self.wait_until(lambda:self.native.minimized(target.handle),1.,stop,"Window could not be minimized")
                    else:
                        self.native.close_window(target.handle)
                        self.wait_until(lambda:not self.native.exists(target.handle),1.5,stop,"Window did not close. Check its confirmation dialog.")
                    owned = self.native.foreground() if owned is not None else None
                    continue
                self.focus_target(ref,target,config,stop)
                owned = target.handle
                if action in ("seek_back","seek_forward"):
                    self.operate(action,target,None,config,stop,False)
                elif action == "click":
                    self.operate("mouse_position",target,{"position_id":step["position_id"]},config,stop,False)
        finally:
            if (routine.get("return",False) and steps[-1]["action"] != "switch" and previous and owned is not None and not stop.is_set()
                    and self.native.foreground() == owned and owned != previous.handle):
                # Never reopen a window the sequence just closed.
                current = self.native.describe(previous.handle)
                if current and current.path.casefold() == previous.path.casefold():
                    self.focus(previous,stop)
        if steps[-1]["action"] == "switch" and self.last_target:
            ref, target, _ = self.last_target
            return target.get("name") or ref

    def pause(self, seconds, stop, owned=None):
        deadline = time.monotonic()+seconds
        while time.monotonic() < deadline:
            self.check(stop)
            if owned is not None and self.native.foreground() != owned:
                raise RuntimeError("Target lost focus; input stopped")
            time.sleep(min(.015,max(0,deadline-time.monotonic())))

    def wait_until(self, condition, seconds, stop, error):
        deadline = time.monotonic()+seconds
        while not condition():
            self.check(stop)
            if time.monotonic() >= deadline:
                raise RuntimeError(error)
            time.sleep(.015)
        self.check(stop)

    def open_target(self, ref, config, stop):
        identity = self.saved_identity(ref, config)
        if not identity:  # MyWhoosh detected automatically, or the usual error.
            return self.target(ref, config, stop=stop)
        if identity.get('kind') == 'website':
            try:
                return self.target(ref, config, stop=stop)
            except SiteMissing:
                from swift_click.system.app_launcher import launch_target
                self.check(stop)
                launch_target(identity)
                deadline = time.monotonic() + 10
                while True:
                    self.check(stop)
                    try:
                        return self.target(ref, config, stop=stop)
                    except SiteMissing:
                        if time.monotonic() >= deadline:
                            raise RuntimeError("Website opened; wait for the browser and try again")
                        time.sleep(.2)
        # The riding app moves folder at each update: any window of the same app is already open.
        candidates = [win for win in self.native.list() if win.path.casefold() == identity["path"].casefold()
                      or (riding_app.is_app_path(identity["path"]) and riding_app.is_app_path(win.path))]
        if candidates:
            return self.target(ref,config,candidates,stop=stop)
        from swift_click.system.app_launcher import launch_target
        self.check(stop)
        launch_target(identity)
        found = []
        def available():
            try:
                found[:] = [self.target(ref,config,stop=stop)]
                return True
            except RuntimeError:
                return False
        self.wait_until(available,10.,stop,"Application opened; select its window again")
        return found[0]

    def operate(self, operation, target, routine, config, stop, hold):
        if operation in ("seek_back","seek_forward"):
            self.verify(target,stop)
            self.send(operation,stop)
        elif operation in ("whoosh_left","whoosh_right"):
            arrow = "steer_left" if operation == "whoosh_left" else "steer_right"
            self.verify(target,stop)
            self.down(arrow)
            try:
                deadline = time.monotonic() + config.get("navigation", {}).get("press_ms", 500) / 1000
                while hold or time.monotonic() < deadline:
                    if stop.is_set():
                        break
                    self.verify(target, stop)
                    time.sleep(.01)
            finally:
                try:
                    self.up(arrow)
                except Exception:
                    self.unreleased.add(arrow)  # Retried before the next action and on close.
                    raise
        elif operation.startswith("junction_"):
            # Read the buttons now: their number and centring change at every junction.
            self.verify(target, stop)
            from swift_click.mywhoosh.junction_vision import NoJunction
            if self.menu_showing() and self.menu_instead(operation, target, stop):
                return
            try:
                self.choose_junction(operation[len("junction_"):], target, stop)
            except NoJunction:
                if not self.menu_instead(operation, target, stop):
                    raise
        elif operation.startswith("intensity_"):
            # Same as junctions: find the ERG intensity bar where it is now, then click − or +.
            self.verify(target, stop)
            from swift_click.mywhoosh.intensity_vision import target_point
            locate = self.intensity or target_point
            point, physical = locate(operation[len("intensity_"):], self.native.client_rect(target.handle))
            # MyWhoosh moves 1 % per click: repeat to reach the chosen step.
            for index in range(config.get("navigation", {}).get("intensity_clicks", 1)):
                if index:
                    self.pause(INTENSITY_CLICK_GAP, stop, target.handle)
                self.verify_click(target, physical, stop)
                self.mouse(point, stop, guard=lambda: self.verify_click(target, physical, stop))
        elif operation in RIDE_BUTTONS:
            # Buttons of the bar MyWhoosh opens along the bottom of a ride, which nothing else reaches.
            self.verify(target, stop)
            self.press_ride_button(RIDE_BUTTONS[operation], target, stop)
        elif operation.startswith("menu_"):
            # MyWhoosh's menus have no keys: read the page, then move the frame or press.
            if not riding_app.MENUS:
                raise RuntimeError("MyWhoosh menus are not available on a Mac yet")
            self.verify(target, stop)
            self.navigate_menu(operation, target, stop)
        elif operation == "mouse_position":
            point = config["positions"][routine["position_id"]]
            physical = self.point(point)
            self.verify_click(target,physical,stop)
            self.mouse(point,stop,guard=lambda:self.verify_click(target,physical,stop))

    def choose_junction(self, choice, target, stop):
        """Click the tile for a direction, or the next one, then look again until MyWhoosh shows it
        chosen. One more click if it did not: choosing a tile twice changes nothing."""
        from swift_click.mywhoosh import junction_vision
        read = self.junction or junction_vision.read
        client = self.native.client_rect(target.handle)
        tile = junction_vision.pick(choice, read(client))
        direction = tile[2]
        for _ in range(JUNCTION_CLICKS):
            if tile[3]:
                return
            point, physical = junction_vision.screen_point("Junction " + direction, tile[0], tile[1])
            self.verify_click(target, physical, stop)
            self.mouse(point, stop, guard=lambda: self.verify_click(target, physical, stop))
            deadline = time.monotonic() + JUNCTION_SETTLE
            while True:
                self.pause(.05, stop, target.handle)
                tiles = read(client)
                same = [t for t in tiles if t[2] == direction]
                # No tiles left: the rider rode through the junction meanwhile.
                if len(tiles) < 2 or not same:
                    return
                tile = same[0]
                if tile[3] or time.monotonic() >= deadline:
                    break
        if not tile[3]:
            raise RuntimeError("MyWhoosh did not take the junction choice")

    def menu_instead(self, operation, target, stop):
        """Step through the menu page in front with a ride button instead: False on a ride."""
        if not riding_app.MENUS:
            return False
        from swift_click.mywhoosh.menu_navigation import STAND_INS, NoMenu
        try:
            self.navigate_menu(STAND_INS[operation], target, stop, stand_in=True)
        except NoMenu:
            return False
        return True

    def menu_showing(self):
        """Whether the menu frame is up, so the gear buttons step through the menu too: a frame that
        ran out, or whose MyWhoosh is closed or covered, never takes a gear. Nor does one on a page
        without the pale background of a menu, which may be a ride under a clear sky."""
        from swift_click.mywhoosh import menu_vision
        return self.menu.active and menu_vision.pale(self.menu.page) and self.menu_in_sight()

    def press_ride_button(self, name, target, stop):
        from swift_click.mywhoosh import junction_vision, ride_bar
        client = self.native.client_rect(target.handle)

        def steps(stop):
            def look():
                self.check(stop)
                return (self.ride_look or ride_bar.look_at)(client)

            def tap(x, y):
                point, physical = junction_vision.screen_point("MyWhoosh " + ride_bar.NAMES[name], x, y)
                self.verify_click(target, physical, stop)
                self.mouse(point, stop, guard=lambda: self.verify_click(target, physical, stop))

            return look, tap, lambda seconds: self.pause(seconds, stop, target.handle)

        # The bar is closed again even when another press cancels this one.
        ride_bar.press(name, *steps(stop), last=steps(threading.Event()))

    def navigate_menu(self, operation, target, stop, stand_in=False):
        from swift_click.mywhoosh import junction_vision, menu_vision
        client = self.native.client_rect(target.handle)
        self.menu_window = target.handle

        def look():
            self.check(stop)
            if self.menu_look:
                return self.menu_look(client)
            left, top, width, height = client
            if width < 200 or height < 150:
                raise RuntimeError("MyWhoosh window unavailable")
            return menu_vision.Page(junction_vision.grab(left, top, width, height), width, height, width * 4, (left, top))

        def tap(x, y):
            point, physical = junction_vision.screen_point("MyWhoosh menu", x, y)
            self.verify_click(target, physical, stop)
            self.mouse(point, stop, guard=lambda: self.verify_click(target, physical, stop))

        def turn(x, y, notches):
            point, physical = junction_vision.screen_point("MyWhoosh menu", x, y)
            self.verify_click(target, physical, stop)
            self.wheel(point, notches, stop, guard=lambda: self.verify_click(target, physical, stop))

        from swift_click.mywhoosh import menu_record
        error = None
        try:
            self.menu.press(operation, look, tap, lambda seconds: self.pause(seconds, stop, target.handle), turn,
                            stand_in=stand_in)
        except Exception as problem:
            error = problem
            raise
        finally:
            if menu_record.folder():
                try:
                    menu_record.record(operation, self.menu.page, self.menu.current, error)
                except Exception:
                    log.exception("Menu record failed")

    def menu_in_sight(self):
        """Whether the element the menu frame is on can still be seen: MyWhoosh neither closed,
        minimised nor covered by another window there."""
        shown, handle = self.menu.current, self.menu_window
        if shown is None or handle is None:
            return False
        try:
            point = tuple(round(v) for v in shown.centre)
            return (self.native.exists(handle) and not self.native.minimized(handle)
                    and self.native.point_visible(handle, point))
        except Exception:
            return False

    def verify_click(self, target, point, stop):
        self.verify(target,stop)
        if not self.native.point_visible(target.handle,point):
            raise RuntimeError("Position outside the target window or covered; no click sent")

    async def run(self, binding, config, stop=None, *, hold=False, resume_switch=False):
        intensity = action_id(binding).startswith("intensity_")
        if self.current and intensity and self.current is self.intensity_run and not self.current.is_set():
            # Quick ERG presses add up: this one waits for the previous clicks instead of cutting them.
            own = self.current
        else:
            if self.current:
                self.current.set()
            own = threading.Event()
            self.current = own
            self.intensity_run = own if intensity else None
            self.intensity_waiting = 0
        if intensity:
            self.intensity_waiting += 1
        combined = Cancellation(own,stop or threading.Event())
        # A continuous hold passes the same stop event for every repeat of one press.
        press = stop if hold and action_id(binding) in ("seek_back","seek_forward") else None
        worker = asyncio.create_task(asyncio.to_thread(self.perform,binding,config,combined,hold,resume_switch,press))
        self.workers.add(worker)
        try:
            target = await asyncio.shield(worker)
            self.result = f"Activated · {target}" if target else "Action completed"
            return True
        except CancelledAction:
            if self.current is own:
                self.result = "Cancelled"
            return False
        except asyncio.CancelledError:
            own.set()
            await asyncio.gather(worker,return_exceptions=True)
            raise
        except Exception as exc:
            if combined.is_set():
                # A helper (browser tabs) reports its own cancellation as an error.
                # It is still a cancellation: never let it reset the newer press.
                if self.current is own:
                    self.result = "Cancelled"
                return False
            own.set()
            self.result = str(exc)
            raise
        finally:
            self.workers.discard(worker)
            if self.current is own:
                if intensity:
                    self.intensity_waiting -= 1
                if not intensity or not self.intensity_waiting:
                    self.current = None

    async def close(self):
        self.held_target = None
        if self.current:
            self.current.set()
        await asyncio.gather(*self.workers,return_exceptions=True)
        self.release_pending()
