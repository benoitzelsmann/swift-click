"""Isolated, cancellable browser tab control; no extension or debugging port.

Windows: UI Automation in a helper process. macOS: Apple Events (mac_browser).
"""
import json
import subprocess
import sys
import time
from pathlib import Path, PureWindowsPath

# The helper's message when the browser exposes no tab strip, as in a fullscreen video.
TABS_HIDDEN = 'Browser tabs are unavailable'


class TabsHidden(RuntimeError):
    """The browser shows no tabs or address bar, so the site cannot be read."""


def supported(path):
    if sys.platform == 'darwin':
        from swift_click.system import mac_browser
        return mac_browser.supported(path)
    from swift_click.core.destinations import WINDOWS_BROWSERS
    return Path(path).name.casefold() in WINDOWS_BROWSERS


def supported_elsewhere(path):
    """A browser of the other system, in settings brought from a Mac to Windows or back: kept as
    saved, it only has to be selected again to be used here."""
    if sys.platform == 'darwin':
        from swift_click.core.destinations import WINDOWS_BROWSERS
        return PureWindowsPath(path).name.casefold() in WINDOWS_BROWSERS
    from swift_click.system import mac_browser
    return path.endswith('.app') and mac_browser.supported(path)


def unsupported_message():
    return 'Select a Safari, Chrome or Edge window' if sys.platform == 'darwin' else 'Select an Edge, Chrome, Brave, Vivaldi or Opera window'


def request(operation,handle,match='',stop=None,*,other='',token=None):
    if sys.platform == 'darwin':
        from swift_click.system import mac_browser
        return mac_browser.request(operation, handle, match, stop, other=other, token=token,
                                   duration=12 if operation == 'site' else 4)
    if sys.platform!='win32': raise RuntimeError('Browser tabs require Windows or macOS')
    if stop and stop.is_set(): raise RuntimeError('Cancelled')
    # Installed: the frozen helper next to SwiftClick.exe. From source: the same module, run from the repository root.
    command=[str(Path(sys.executable).with_name('SwiftClickAccess.exe'))] if getattr(sys,'frozen',False) else [sys.executable,'-m','swift_click.system.browser_worker']
    duration = 12 if operation == 'site' else 4
    payload={'operation':operation,'handle':int(handle),'match':match,'other':other,'token':token,'expires':time.time()+duration}
    try:
        child=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                               text=True,encoding='utf8',creationflags=0x08000000,
                               cwd=None if getattr(sys,'frozen',False) else str(Path(__file__).resolve().parents[2]))
    except OSError as exc:  # Helper missing or blocked by an antivirus.
        raise RuntimeError('Browser accessibility helper failed') from exc
    deadline=time.monotonic()+duration
    control=None
    try:
        child.stdin.write(json.dumps(payload)+'\n')
        child.stdin.flush()
        # Kept open past the request: a "cancel" line lets the helper put back the
        # tab it selected while reading addresses, instead of being killed mid-scan.
        control,child.stdin=child.stdin,None
        while True:
            if stop and stop.is_set():
                cancel_helper(child,control)
                raise RuntimeError('Cancelled')
            if time.monotonic()>deadline: raise RuntimeError('Browser did not respond in time')
            try:
                output,_=child.communicate(timeout=.05)
                break
            except subprocess.TimeoutExpired:
                continue
        if child.returncode: raise RuntimeError('Browser accessibility helper failed')
        data=json.loads(output)
        if not data.get('ok'):
            error = data.get('error','Browser command failed')
            raise (TabsHidden if error == TABS_HIDDEN else RuntimeError)(error)
        return data['result']
    except (ValueError,OSError) as exc:
        raise RuntimeError('Browser accessibility helper failed') from exc
    finally:
        if control is not None:
            try: control.close()
            except OSError: pass
        if child.poll() is None:
            child.kill()
            child.communicate()


def cancel_helper(child, control, grace=.6):
    """Ask the helper to stop and restore the previous tab; it is killed after grace."""
    try:
        control.write('cancel\n')
        control.flush()
    except (OSError, ValueError):
        return
    try:
        child.communicate(timeout=grace)
    except subprocess.TimeoutExpired:
        pass


def list_tabs(handle,stop=None): return request('list',handle,stop=stop)['tabs']
def select_tab(handle,match,stop=None): return request('select',handle,match,stop)['tabs']
def switch_tabs(handle,first,second,stop=None):
    return request('switch',handle,first,stop,other=second)['selected_second']


def matching_tabs(tabs,match):
    return [tab for tab in tabs if match.strip().casefold() in tab['title'].casefold()]


def resolve_site(handle, url, stop=None, token=None):
    return request('site', handle, url, stop, token=token)['matches']


def current_site(handle, url, stop=None):
    return request('current-site', handle, url, stop)['matches']
