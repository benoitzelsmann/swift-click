"""Find and open MyWhoosh and saved applications: Start menu identity on Windows, .app bundle on macOS."""
import json
import os
import subprocess
import sys
from pathlib import Path


def discover():
    if sys.platform == "darwin":
        from swift_click.system import mac_native
        return mac_native.find_application("MyWhoosh")
    if sys.platform != "win32":
        raise RuntimeError("Opening MyWhoosh is available on Windows in this version.")
    script = ("[Console]::OutputEncoding=[Text.UTF8Encoding]::new(); "
              "@(Get-StartApps | Where-Object {$_.Name -match '^MyWhoosh(?: HD)?$'} | "
              "Select-Object Name,AppID) | ConvertTo-Json -Compress")
    powershell = Path(os.environ.get("SystemRoot",r"C:\Windows"))/"System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run([str(powershell),"-NoProfile","-NonInteractive","-Command",script],
                            capture_output=True,encoding="utf-8",timeout=12,creationflags=0x08000000)
    if result.returncode:
        raise RuntimeError("MyWhoosh could not be found in the Start menu.")
    try:
        apps = json.loads(result.stdout.strip() or "[]")
    except ValueError as exc:
        raise RuntimeError("MyWhoosh could not be found in the Start menu.") from exc
    if isinstance(apps,dict):
        apps = [apps]
    if not isinstance(apps,list) or any(not isinstance(app,dict) for app in apps):
        raise RuntimeError("MyWhoosh could not be found in the Start menu.")
    exact = [app for app in apps if app.get("Name","").casefold() == "mywhoosh"]
    candidates = exact or apps
    if len(candidates) != 1 or not isinstance(candidates[0].get("AppID"),str) or not candidates[0]["AppID"]:
        raise RuntimeError("MyWhoosh could not be found in the Start menu.")
    return candidates[0]["AppID"]


def launch():
    identity = discover()
    if sys.platform == "darwin":
        from swift_click.system import mac_native
        return mac_native.open_application(identity)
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
    if "mywhoosh" in path.name.casefold():
        launch()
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
    if "mywhoosh" in path.name.casefold():
        launch()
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
