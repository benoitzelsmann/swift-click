"""Browser tabs on macOS through Apple Events (JavaScript for Automation).

Same operations and results as browser_worker.py on Windows: list, select,
switch, site, current-site and focus. Safari, Google Chrome, Microsoft Edge and
Brave expose their windows and tabs to automation, so tab addresses are read
directly; no tab is selected just to read its address. The first request asks
the person to allow Swift Click to control that browser (Privacy & Security →
Automation).
"""
import json
import subprocess
import time
from pathlib import Path

from swift_click.core.destinations import same_site

BROWSERS = {"safari.app": "safari", "google chrome.app": "chromium", "microsoft edge.app": "chromium",
            "brave browser.app": "chromium", "chromium.app": "chromium"}
DEFAULT_BROWSERS = ("/Applications/Safari.app", "/Applications/Google Chrome.app",
                    "/Applications/Microsoft Edge.app", "/Applications/Brave Browser.app")

# One script, three primitive operations; the decisions stay in Python.
SCRIPT = r"""
function run(argv) {
  var req = JSON.parse(argv[0]);
  var app = Application(req.app);
  var safari = req.family === "safari";
  if (req.op === "read") {
    var out = [];
    var wins = app.windows();
    for (var i = 0; i < wins.length; i++) {
      var w = wins[i];
      try {
        var titles = safari ? w.tabs.name() : w.tabs.title();
        var urls = w.tabs.url();
        var ids = safari ? null : w.tabs.id();
        var active = safari ? w.currentTab().index() : w.activeTabIndex();
        var tabs = [];
        for (var j = 0; j < titles.length; j++) {
          tabs.push({title: titles[j] || "", url: urls[j] || "", id: safari ? j + 1 : ids[j]});
        }
        out.push({id: w.id(), name: w.name() || "", bounds: w.bounds(), active: active, tabs: tabs});
      } catch (e) {}
    }
    return JSON.stringify(out);
  }
  var win = app.windows.byId(req.window);
  if (req.op === "select") {
    if (safari) { win.currentTab = win.tabs[req.tab - 1]; } else { win.activeTabIndex = req.tab; }
    return "{}";
  }
  if (req.op === "front") {
    win.index = 1;
    app.activate();
    return "{}";
  }
  throw new Error("Unknown operation");
}
"""


def family(path):
    return BROWSERS.get(Path(path).name.casefold())


def supported(path):
    return family(path) is not None


def _run(command, deadline, stop=None, popen=subprocess.Popen):
    """Run osascript until it ends, stop is set (release, newer press, quit) or the
    deadline passes; the WindowActions lock is held meanwhile, so never block on it."""
    try:
        child = popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    except OSError as exc:
        raise RuntimeError("Browser automation unavailable") from exc
    try:
        while True:
            if stop and stop.is_set():
                raise RuntimeError("Cancelled")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError("Browser did not respond in time")
            try:
                stdout, stderr = child.communicate(timeout=min(.05, remaining))
                return subprocess.CompletedProcess(command, child.returncode, stdout, stderr)
            except subprocess.TimeoutExpired:
                continue
    finally:
        if child.poll() is None:
            child.kill()
            child.communicate()


def _script(app_path, operation, deadline, stop=None, **fields):
    if stop and stop.is_set():
        raise RuntimeError("Cancelled")
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise RuntimeError("Browser did not respond in time")
    payload = json.dumps(dict(fields, app=app_path, family=family(app_path), op=operation))
    result = _run(["/usr/bin/osascript", "-l", "JavaScript", "-e", SCRIPT, payload], deadline, stop)
    if result.returncode:
        error = result.stderr or ""
        if "-1743" in error or "not allowed" in error.casefold():
            raise RuntimeError("Allow Swift Click to control this browser in System Settings → "
                               "Privacy & Security → Automation")
        if "-600" in error or "-1728" in error:
            raise RuntimeError("Browser window is closed")
        raise RuntimeError("Browser command failed")
    try:
        return json.loads(result.stdout or "{}")
    except ValueError as exc:
        raise RuntimeError("Browser command failed") from exc


def read_windows(app_path, deadline, stop=None):
    return _script(app_path, "read", deadline, stop)


def match_window(windows, title, bounds):
    """Automation window for a Quartz window: nearest bounds, same title as tie-break."""
    if not windows:
        raise RuntimeError("Browser tabs are unavailable")
    def distance(win):
        frame = win.get("bounds") or {}
        found = (frame.get("x", 0), frame.get("y", 0), frame.get("width", 0), frame.get("height", 0))
        return (sum(abs(a - b) for a, b in zip(found, bounds)), win.get("name") != title)
    return min(windows, key=distance)


def tab_list(win):
    return [{"title": tab["title"][:300], "selected": index + 1 == win["active"]}
            for index, tab in enumerate(win["tabs"])]


def find_tab(tabs, match):
    needle = match.strip().casefold()
    found = [index for index, tab in enumerate(tabs) if needle in tab["title"].casefold()]
    if not needle or len(found) != 1:
        raise RuntimeError("Tab missing or ambiguous: select it again under Applications and media")
    return found[0]


def site_matches(win, url, token=None):
    """Tabs on the site; a remembered token narrows to its own tab when it still matches."""
    matches = [{"title": tab["title"][:300], "token": [tab["id"]], "index": index + 1}
               for index, tab in enumerate(win["tabs"]) if same_site(tab["url"], url)]
    if token is not None:
        remembered = [m for m in matches if m["token"] == list(token)]
        if remembered:
            return remembered
    return matches


def request(operation, handle, match="", stop=None, *, other="", token=None, duration=4):
    from swift_click.system import mac_native
    deadline = time.monotonic() + duration
    info = mac_native.window_info(handle)
    if info is None:
        raise RuntimeError("Browser window is closed")
    if not supported(info.path):
        raise RuntimeError("Select a Safari, Chrome or Edge window")
    win = match_window(read_windows(info.path, deadline, stop), info.title, info.bounds)
    if operation == "focus":
        _script(info.path, "front", deadline, stop, window=win["id"])
        return {"focused": mac_native.frontmost_pid() == info.pid}
    if operation == "list":
        return {"tabs": tab_list(win)}
    if mac_native.frontmost_pid() != info.pid:
        raise RuntimeError("Browser lost focus; no tab selected")
    if operation == "current-site":
        active = win["tabs"][win["active"] - 1] if 0 < win["active"] <= len(win["tabs"]) else {"url": ""}
        return {"matches": same_site(active["url"], match)}
    if operation == "site":
        matches = site_matches(win, match, token)
        if len(matches) == 1:
            _script(info.path, "select", deadline, stop, window=win["id"], tab=matches[0]["index"])
        return {"matches": [{"title": m["title"], "token": m["token"]} for m in matches]}
    if operation in ("select", "switch"):
        tabs = win["tabs"]
        index = find_tab(tabs, match)
        selected_second = False
        if operation == "switch":
            second = find_tab(tabs, other)
            if second == index:
                raise RuntimeError("Choose two different browser tabs")
            if index + 1 == win["active"]:
                index, selected_second = second, True
        if index + 1 != win["active"]:
            _script(info.path, "select", deadline, stop, window=win["id"], tab=index + 1)
            win = dict(win, active=index + 1)
        result = {"tabs": tab_list(win)}
        if operation == "switch":
            result["selected_second"] = selected_second
        return result
    raise RuntimeError("Unknown browser operation")


def media_windows(windows, sites, deadline):
    """Handles of browser windows with a tab on one of the sites; errors leave a warning."""
    from swift_click.system import mac_native
    found, warning = [], ""
    by_app = {}
    for window in windows:
        if supported(window.path):
            by_app.setdefault(window.path, []).append(window)
    for app_path, owned in by_app.items():
        try:
            automation = read_windows(app_path, deadline)
        except RuntimeError:
            warning = "Media detection unavailable"
            continue
        for window in owned:
            info = mac_native.window_info(window.handle)
            if info is None:
                continue
            win = match_window(automation, info.title, info.bounds)
            if any(same_site(tab["url"], site) for tab in win["tabs"] for site in sites):
                found.append(window.handle)
    return found, warning
