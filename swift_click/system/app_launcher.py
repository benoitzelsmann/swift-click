"""Find and open the riding app (MyWhoosh or TPV) and saved applications: Start menu identity on Windows, .app bundle on macOS."""
import json
import os
import subprocess
import sys
from pathlib import Path


def discover(app=None):
    """The Start menu identity (or .app bundle) of the riding app, the chosen one by default."""
    from swift_click.core import riding_app
    app = app or riding_app.current()
    title = riding_app.name(app)
    if sys.platform == "darwin":
        from swift_click.system import mac_native
        return mac_native.find_application(riding_app.MAC_NAMES[app])
    if sys.platform != "win32":
        raise RuntimeError("Opening {app} is available on Windows in this version.".format(app=title))
    missing = "{app} could not be found in the Start menu.".format(app=title)
    script = ("[Console]::OutputEncoding=[Text.UTF8Encoding]::new(); "
              "@(Get-StartApps | Where-Object {$_.Name -match '" + riding_app.START_MENU[app] + "'} | "
              "Select-Object Name,AppID) | ConvertTo-Json -Compress")
    powershell = Path(os.environ.get("SystemRoot",r"C:\Windows"))/"System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run([str(powershell),"-NoProfile","-NonInteractive","-Command",script],
                            capture_output=True,encoding="utf-8",timeout=12,creationflags=0x08000000)
    if result.returncode:
        raise RuntimeError(missing)
    try:
        apps = json.loads(result.stdout.strip() or "[]")
    except ValueError as exc:
        raise RuntimeError(missing) from exc
    if isinstance(apps,dict):
        apps = [apps]
    if not isinstance(apps,list) or any(not isinstance(item,dict) for item in apps):
        raise RuntimeError(missing)
    exact = [item for item in apps if item.get("Name","").casefold() == riding_app.MAC_NAMES[app].casefold()]
    candidates = exact or apps
    if len(candidates) != 1 or not isinstance(candidates[0].get("AppID"),str) or not candidates[0]["AppID"]:
        raise RuntimeError(missing)
    return candidates[0]["AppID"]


def launch(app=None):
    identity = discover(app)
    if sys.platform == "darwin":
        from swift_click.system import mac_native
        return mac_native.open_application(identity)
    # A desktop program (TPV's launcher) is listed by its path, a Store app by its identity.
    program = Path(identity)
    if program.is_absolute() and program.suffix.casefold() == ".exe":
        if not program.is_file():
            raise RuntimeError("Application cannot be opened. Select its window again.")
        subprocess.Popen([str(program)],cwd=str(program.parent))
        return
    explorer = Path(os.environ.get("SystemRoot",r"C:\Windows"))/"explorer.exe"
    subprocess.Popen([str(explorer),"shell:AppsFolder\\"+identity],creationflags=0x08000000)


def launch_target(target):
    if sys.platform == "darwin":
        return _launch_mac(target)
    app_id = target.get("app_id","")
    if "!" in app_id:
        explorer = Path(os.environ.get("SystemRoot",r"C:\Windows"))/"explorer.exe"
        subprocess.Popen([str(explorer),"shell:AppsFolder\\"+app_id],creationflags=0x08000000)
        return
    path = Path(target["path"])
    from swift_click.core import riding_app
    for app in riding_app.APPS:
        if riding_app.is_app_path(path, app):
            launch(app)
            return
    if not path.is_absolute() or not path.is_file() or path.suffix.casefold() != ".exe" or path.name.casefold() in ("applicationframehost.exe","runtimebroker.exe"):
        raise RuntimeError("Application cannot be opened. Select its window again.")
    if target.get('kind') == 'website':
        from swift_click.system.browser_tabs import supported
        from swift_click.core.destinations import website_url
        if not supported(str(path)):
            from swift_click.system.browser_tabs import unsupported_message
            raise RuntimeError(unsupported_message())
        subprocess.Popen([str(path), '--new-tab', website_url(target['url'])], cwd=str(path.parent))
    else:
        subprocess.Popen([str(path)],cwd=str(path.parent))


def _launch_mac(target):
    from swift_click.system import mac_native
    path = Path(target["path"])
    from swift_click.core import riding_app
    for app in riding_app.APPS:
        if riding_app.is_app_path(path, app):
            launch(app)
            return
    if not path.is_absolute() or path.suffix != ".app" or not path.is_dir():
        raise RuntimeError("Application cannot be opened. Select its window again.")
    if target.get("kind") == "website":
        from swift_click.system.browser_tabs import supported, unsupported_message
        from swift_click.core.destinations import website_url
        if not supported(str(path)):
            raise RuntimeError(unsupported_message())
        mac_native.open_application(str(path), website_url(target["url"]))
        return
    mac_native.open_application(str(path))
