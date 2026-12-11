"""Bounded UI Automation requests against browser chrome only, never page documents."""
import ctypes
import json
import os
import re
import sys
import threading
import time
from ctypes import wintypes as w
from pathlib import PureWindowsPath

from swift_click.core.destinations import WINDOWS_BROWSERS, same_site


def watch_cancel(cancelled, read=lambda: os.read(0, 256)):
    """Set cancelled when the parent writes "cancel"; stops at end of input.

    Reads the raw descriptor, not sys.stdin, so a thread still waiting at exit
    holds no interpreter lock."""
    received = b''
    while True:
        try:
            chunk = read()
        except OSError:
            return
        if not chunk:
            return
        received = (received + chunk)[-64:]
        if b'cancel' in received:
            cancelled.set()
            return


def site_tabs(tabs, addresses, user, handle, request, U, cancelled=None):
    """Select only existing tabs, inspect browser chrome, never navigate a page."""
    def check():
        if cancelled is not None and cancelled.is_set():
            raise RuntimeError('Cancelled')
        if time.time() > request['expires']:
            raise RuntimeError('Browser request expired')
        if int(user.GetForegroundWindow() or 0) != handle:
            raise RuntimeError('Browser lost focus; no tab selected')
    def address():
        for element in addresses:
            try:
                value = element.GetCurrentPattern(10002).QueryInterface(U.IUIAutomationValuePattern).CurrentValue
                if value:
                    return value
            except Exception:
                continue
        raise RuntimeError('Browser address is unavailable')
    previous = next((entry for entry in tabs if entry[1].CurrentIsSelected), None)
    if request['operation'] == 'current-site':
        check()
        return {'matches': same_site(address(), request['match'])}
    token = request.get('token')
    if previous is not None and token in (None, list(previous[0].GetRuntimeId())):
        # The tab in front is already on the site: take it without flicking through the others.
        check()
        try:
            current = address()
        except RuntimeError:
            current = ''  # Read again tab by tab below.
        if same_site(current, request['match']):
            return {'matches': [{'title': previous[2], 'token': list(previous[0].GetRuntimeId())}]}
    matches = []
    chosen = None
    ordered = sorted(tabs, key=lambda entry: list(entry[0].GetRuntimeId()) != token) if token else tabs
    try:
        for element, pattern, name in ordered:
            check()
            pattern.Select()
            deadline = min(request['expires'], time.time() + .5)
            while not pattern.CurrentIsSelected and time.time() < deadline:
                check()
                time.sleep(.02)
            if not pattern.CurrentIsSelected:
                raise RuntimeError('Browser refused tab selection')
            # Chrome's omnibox value updates asynchronously after tab selection.
            time.sleep(.12)
            check()
            url = address()
            if same_site(url, request['match']):
                ident = list(element.GetRuntimeId())
                matches.append({'title': name, 'token': ident})
                if token == ident:
                    chosen = pattern
                    break
        if len(matches) == 1:
            chosen = next(entry[1] for entry in tabs if list(entry[0].GetRuntimeId()) == matches[0]['token'])
            check()
            chosen.Select()
        return {'matches': matches}
    finally:
        if chosen is None and previous and int(user.GetForegroundWindow() or 0) == handle:
            previous[1].Select()

sys.coinit_flags=0


def clean_title(name):
    return re.split(r'\s+-\s+(?:Memory usage|Utilisation de la mémoire)\s+-',name,maxsplit=1,flags=re.IGNORECASE)[0].strip()[:300]


def main():
    try:
        request=json.loads(sys.stdin.readline(16384))
        if time.time()>request['expires']:
            raise RuntimeError('Browser request expired')
        cancelled=threading.Event()
        threading.Thread(target=watch_cancel,args=(cancelled,),daemon=True).start()
        import comtypes.client
        try:
            from comtypes.gen import UIAutomationClient as U
        except ImportError:
            comtypes.client.GetModule('UIAutomationCore.dll')
            from comtypes.gen import UIAutomationClient as U
        automation=comtypes.client.CreateObject(U.CUIAutomation,interface=U.IUIAutomation)
        try:
            version=automation.QueryInterface(U.IUIAutomation2)
            version.ConnectionTimeout=1000
            version.TransactionTimeout=1500
        except (AttributeError,comtypes.COMError):
            pass
        handle=request['handle']
        user=ctypes.WinDLL('user32')
        user.GetWindowThreadProcessId.argtypes=[w.HWND,ctypes.POINTER(w.DWORD)]
        user.GetWindowThreadProcessId.restype=w.DWORD
        user.GetForegroundWindow.restype=ctypes.c_void_p
        kernel=ctypes.WinDLL('kernel32')
        kernel.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD]
        kernel.OpenProcess.restype=w.HANDLE
        kernel.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,ctypes.POINTER(w.DWORD)]
        kernel.QueryFullProcessImageNameW.restype=w.BOOL
        kernel.CloseHandle.argtypes=[w.HANDLE]
        pid=w.DWORD()
        user.GetWindowThreadProcessId(handle,ctypes.byref(pid))
        process=kernel.OpenProcess(0x1000,False,pid.value)
        if not process: raise RuntimeError('Browser window is closed')
        try:
            size=w.DWORD(32768)
            path=ctypes.create_unicode_buffer(size.value)
            if not kernel.QueryFullProcessImageNameW(process,0,path,ctypes.byref(size)) or PureWindowsPath(path.value).name.casefold() not in WINDOWS_BROWSERS:
                raise RuntimeError('Select an Edge, Chrome, Brave, Vivaldi or Opera window')
        finally: kernel.CloseHandle(process)
        root=automation.ElementFromHandle(handle)
        if request['operation']=='focus':
            root.SetFocus()
            result={'focused':int(user.GetForegroundWindow() or 0)==handle}
        else:
            walker=automation.ControlViewWalker
            queue=[(root,0)]
            tabs=[]
            addresses=[]
            visited=0
            while queue and visited<600:
                if time.time()>request['expires']: raise RuntimeError('Browser request expired')
                if cancelled.is_set(): raise RuntimeError('Cancelled')
                element,depth=queue.pop(0)
                visited+=1
                kind=element.CurrentControlType
                if kind == 50004:
                    identity = (element.CurrentAutomationId + ' ' + element.CurrentName).casefold()
                    if any(word in identity for word in ('omnibox','address','adresse','urlbar')):
                        addresses.append(element)
                if kind==50019:
                    pattern=element.GetCurrentPattern(10010).QueryInterface(U.IUIAutomationSelectionItemPattern)
                    tabs.append((element,pattern,clean_title(element.CurrentName)))
                    continue
                if kind==50030 or depth>=14:
                    continue
                child=walker.GetFirstChildElement(element)
                while child:
                    queue.append((child,depth+1))
                    if len(queue)>600: raise RuntimeError('Browser tab list is too complex')
                    child=walker.GetNextSiblingElement(child)
            if queue: raise RuntimeError('Browser tab list is too complex')
            # Keep this text equal to browser_tabs.TABS_HIDDEN (fullscreen hides the tab strip).
            if not tabs: raise RuntimeError('Browser tabs are unavailable')
            if request['operation'] in ('site', 'current-site'):
                result = site_tabs(tabs, addresses, user, handle, request, U, cancelled)
                print(json.dumps({'ok':True,'result':result}))
                return
            if request['operation'] in ('select', 'switch'):
                if time.time()>request['expires']: raise RuntimeError('Browser request expired')
                if int(user.GetForegroundWindow() or 0)!=handle:
                    raise RuntimeError('Browser lost focus; no tab selected')
                def find(match):
                    needle = match.strip().casefold()
                    matches = [index for index, entry in enumerate(tabs) if needle in entry[2].casefold()]
                    if not needle or len(matches) != 1:
                        raise RuntimeError('Tab missing or ambiguous: select it again under Applications and media')
                    return matches[0]

                index = find(request['match'])
                selected_second = False
                if request['operation'] == 'switch':
                    other = find(request['other'])
                    if other == index:
                        raise RuntimeError('Choose two different browser tabs')
                    if tabs[index][1].CurrentIsSelected:
                        index = other
                        selected_second = True
                _,pattern,_ = tabs[index]
                if int(user.GetForegroundWindow() or 0) != handle:
                    raise RuntimeError('Browser lost focus; no tab selected')
                if not pattern.CurrentIsSelected:
                    pattern.Select()
                deadline = min(request['expires'], time.time() + .3)
                while not pattern.CurrentIsSelected and time.time() < deadline:
                    time.sleep(.02)
                if not pattern.CurrentIsSelected: raise RuntimeError('Browser refused tab selection')
            result={'tabs':[{'title':name,'selected':bool(pattern.CurrentIsSelected)} for _,pattern,name in tabs]}
            if request['operation'] == 'switch':
                result['selected_second'] = selected_second
        print(json.dumps({'ok':True,'result':result}))
    except Exception as exc:
        print(json.dumps({'ok':False,'error':str(exc) or type(exc).__name__}))


if __name__=='__main__': main()
