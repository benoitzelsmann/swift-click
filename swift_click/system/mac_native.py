"""macOS backend: keyboard, media keys, mouse, windows and screen capture.

Everything goes through PyObjC (Quartz, AppKit, ApplicationServices). The
imports are lazy so this module can be imported, and its pure helpers tested,
on any platform. Coordinates are global display points (top-left origin of the
main display), the unit macOS uses for events and window bounds.

Posting events and reading other windows need the Accessibility permission;
window titles and screen capture need Screen Recording. See permissions().
"""
import subprocess
import sys
import time
from dataclasses import dataclass

# Windows virtual-key code -> macOS virtual keycode (ANSI layout positions).
# Saved shortcuts keep Windows codes so a configuration moves between systems.
VK_TO_MAC = {
    0x41: 0x00, 0x53: 0x01, 0x44: 0x02, 0x46: 0x03, 0x48: 0x04, 0x47: 0x05, 0x5A: 0x06, 0x58: 0x07,
    0x43: 0x08, 0x56: 0x09, 0x42: 0x0B, 0x51: 0x0C, 0x57: 0x0D, 0x45: 0x0E, 0x52: 0x0F, 0x59: 0x10,
    0x54: 0x11, 0x31: 0x12, 0x32: 0x13, 0x33: 0x14, 0x34: 0x15, 0x36: 0x16, 0x35: 0x17, 0x39: 0x19,
    0x37: 0x1A, 0x38: 0x1C, 0x30: 0x1D, 0x4F: 0x1F, 0x55: 0x20, 0x49: 0x22, 0x50: 0x23, 0x4C: 0x25,
    0x4A: 0x26, 0x4B: 0x28, 0x4E: 0x2D, 0x4D: 0x2E,
    0xBB: 0x18, 0xBD: 0x1B, 0xDD: 0x1E, 0xDB: 0x21, 0xDE: 0x27, 0xBA: 0x29, 0xDC: 0x2A, 0xBC: 0x2B,
    0xBF: 0x2C, 0xBE: 0x2F, 0xC0: 0x32,
    0x0D: 0x24, 0x09: 0x30, 0x20: 0x31, 0x08: 0x33, 0x1B: 0x35, 0x2E: 0x75,
    0x24: 0x73, 0x23: 0x77, 0x21: 0x74, 0x22: 0x79,
    0x25: 0x7B, 0x27: 0x7C, 0x28: 0x7D, 0x26: 0x7E,
    0x70: 0x7A, 0x71: 0x78, 0x72: 0x63, 0x73: 0x76, 0x74: 0x60, 0x75: 0x61, 0x76: 0x62, 0x77: 0x64,
    0x78: 0x65, 0x79: 0x6D, 0x7A: 0x67, 0x7B: 0x6F, 0x7C: 0x69, 0x7D: 0x6B, 0x7E: 0x71, 0x7F: 0x6A,
    0x80: 0x40, 0x81: 0x4F, 0x82: 0x50, 0x83: 0x5A,
    0x60: 0x52, 0x61: 0x53, 0x62: 0x54, 0x63: 0x55, 0x64: 0x56, 0x65: 0x57, 0x66: 0x58, 0x67: 0x59,
    0x68: 0x5B, 0x69: 0x5C, 0x6A: 0x43, 0x6B: 0x45, 0x6D: 0x4E, 0x6E: 0x41, 0x6F: 0x4B,
}
MAC_TO_VK = {mac: vk for vk, mac in VK_TO_MAC.items()}
# macOS modifier keycodes (left and right) -> saved modifier name.
MAC_MODIFIER_CODES = {0x38: "shift", 0x3C: "shift", 0x3B: "ctrl", 0x3E: "ctrl",
                      0x3A: "alt", 0x3D: "alt", 0x37: "win", 0x36: "win"}
MAC_MODIFIER_KEY = {"shift": 0x38, "ctrl": 0x3B, "alt": 0x3A, "win": 0x37}
FLAG_MASKS = {"shift": 0x20000, "ctrl": 0x40000, "alt": 0x80000, "win": 0x100000}
MODIFIER_LABELS = {"ctrl": "Control", "alt": "Option", "shift": "Shift", "win": "Command"}

# NX_KEYTYPE_* from IOKit's ev_keymap.h.
MEDIA_KEYS = {"volume_up": 0, "volume_down": 1, "volume_mute": 7,
              "media_play_pause": 16, "media_next": 17, "media_previous": 18}
HELD_KEYS = {"seek_back": 0x7B, "seek_forward": 0x7C, "steer_left": 0x00, "steer_right": 0x02}

SETTINGS_URLS = {
    "accessibility": "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
    "screen": "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture",
    "bluetooth": "x-apple.systempreferences:com.apple.preference.security?Privacy_Bluetooth",
}


def is_mac():
    return sys.platform == "darwin"


def media_event_data(key, down):
    """data1 of an NSSystemDefined (subtype 8) event for an NX_KEYTYPE key."""
    return (key << 16) | ((0x0A if down else 0x0B) << 8)


def mac_keycode(vk):
    try:
        return VK_TO_MAC[vk]
    except KeyError:
        raise RuntimeError("This key cannot be sent on macOS") from None


def _quartz():
    import Quartz
    return Quartz


def _require_access():
    if not accessibility_trusted():
        raise RuntimeError("Allow Swift Click in System Settings → Privacy & Security → Accessibility")


# Permissions ------------------------------------------------------------------

def accessibility_trusted(prompt=False):
    try:
        import ApplicationServices as AS
    except ImportError:
        return False
    if prompt:
        return bool(AS.AXIsProcessTrustedWithOptions({AS.kAXTrustedCheckOptionPrompt: True}))
    return bool(AS.AXIsProcessTrusted())


def screen_capture_allowed(prompt=False):
    try:
        Q = _quartz()
    except ImportError:
        return False
    if prompt:
        return bool(Q.CGRequestScreenCaptureAccess())
    return bool(Q.CGPreflightScreenCaptureAccess())


def permissions():
    return {"accessibility": accessibility_trusted(), "screen": screen_capture_allowed()}


def open_settings(pane):
    subprocess.Popen(["/usr/bin/open", SETTINGS_URLS[pane]])


# Keyboard ---------------------------------------------------------------------

def _post(event):
    Q = _quartz()
    Q.CGEventPost(Q.kCGHIDEventTap, event)


def modifiers_down():
    Q = _quartz()
    flags = Q.CGEventSourceFlagsState(Q.kCGEventSourceStateHIDSystemState)
    return [name for name, mask in FLAG_MASKS.items() if flags & mask]


def key_down(keycode):
    Q = _quartz()
    return bool(Q.CGEventSourceKeyState(Q.kCGEventSourceStateHIDSystemState, keycode))


def post_key(keycode, down, modifiers=()):
    Q = _quartz()
    event = Q.CGEventCreateKeyboardEvent(None, keycode, down)
    if event is None:
        raise RuntimeError("macOS did not accept the key")
    flags = 0
    for name in modifiers:
        flags |= FLAG_MASKS[name]
    Q.CGEventSetFlags(event, flags)
    _post(event)


def send_media_key(action):
    _require_access()
    import AppKit
    key = MEDIA_KEYS[action]
    for down in (True, False):
        event = AppKit.NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
            14, (0, 0), 0xA00 if down else 0xB00, 0, 0, None, 8, media_event_data(key, down), -1)
        if event is None:
            raise RuntimeError("macOS did not accept the media command.")
        _post(event.CGEvent())


def tap_key(keycode, stop=None):
    _require_access()
    if modifiers_down() or key_down(keycode):
        raise RuntimeError("Release the keyboard keys")
    if stop and stop.is_set():
        return
    post_key(keycode, True)
    post_key(keycode, False)


def hold_key(action, down):
    _require_access()
    keycode = HELD_KEYS[action]
    if down and (modifiers_down() or key_down(keycode)):
        raise RuntimeError("Release the keyboard keys")
    post_key(keycode, down)


def send_shortcut(modifiers, vk):
    """Press modifiers in order, then the key; always release everything."""
    _require_access()
    pressed = []
    try:
        for name in modifiers:
            pressed.append(name)
            post_key(MAC_MODIFIER_KEY[name], True, pressed)
        if vk is not None:
            code = mac_keycode(vk)
            post_key(code, True, pressed)
            post_key(code, False, pressed)
    finally:
        while pressed:
            name = pressed.pop()
            post_key(MAC_MODIFIER_KEY[name], False, pressed)


# Mouse --------------------------------------------------------------------------

def position():
    Q = _quartz()
    point = Q.CGEventGetLocation(Q.CGEventCreate(None))
    return round(point.x), round(point.y)


def left_button_down():
    Q = _quartz()
    return bool(Q.CGEventSourceButtonState(Q.kCGEventSourceStateHIDSystemState, Q.kCGMouseButtonLeft))


def screens():
    """Displays in points; identity survives reboots and display re-ordering."""
    Q = _quartz()
    error, ids, count = Q.CGGetActiveDisplayList(16, None, None)
    if error:
        raise RuntimeError("Display configuration unavailable")
    found = []
    for display in ids[:count]:
        bounds = Q.CGDisplayBounds(display)
        width, height = round(bounds.size.width), round(bounds.size.height)
        scale = Q.CGDisplayPixelsWide(display) / width if width else 1
        identity = f"{Q.CGDisplayVendorNumber(display):x}-{Q.CGDisplayModelNumber(display):x}-{Q.CGDisplaySerialNumber(display):x}"
        found.append({"device": identity, "identity": identity, "width": width, "height": height,
                      "dpi_x": round(72 * scale), "dpi_y": round(72 * scale),
                      "left": round(bounds.origin.x), "top": round(bounds.origin.y)})
    return found


def _mouse(kind, point):
    Q = _quartz()
    event = Q.CGEventCreateMouseEvent(None, kind, point, Q.kCGMouseButtonLeft)
    if event is None:
        raise RuntimeError("macOS did not accept the click")
    _post(event)


def move_to(point):
    _mouse(_quartz().kCGEventMouseMoved, point)


def click(target, stop=None, guard=None):
    """Click at target (or where the pointer is); put the pointer back if untouched."""
    Q = _quartz()
    _require_access()
    if left_button_down():
        raise RuntimeError("Release the mouse button")
    original = position()
    at = target or original
    if target is not None:
        if stop and stop.is_set():
            return
        move_to(target)
    try:
        if stop and stop.is_set():
            return
        if guard:
            guard()
        _mouse(Q.kCGEventLeftMouseDown, at)
        try:
            time.sleep(.03)
        finally:
            _mouse(Q.kCGEventLeftMouseUp, at)
    finally:
        if target is not None:
            time.sleep(.06)
            # A pointer that moved away was moved by the person: leave it there.
            if position() == tuple(target):
                move_to(original)


def scroll(target, notches, stop=None, guard=None):
    """Turn the wheel over target, notches > 0 towards the end of a list; put the pointer back."""
    Q = _quartz()
    _require_access()
    original = position()
    if stop and stop.is_set():
        return
    move_to(target)
    try:
        if stop and stop.is_set():
            return
        if guard:
            guard()
        for _ in range(abs(notches)):
            event = Q.CGEventCreateScrollWheelEvent(None, Q.kCGScrollEventUnitLine, 1, -1 if notches > 0 else 1)
            if event is None:
                raise RuntimeError("macOS did not accept the scroll")
            _post(event)
            time.sleep(.01)
    finally:
        time.sleep(.06)
        if position() == tuple(target):
            move_to(original)


# Windows ------------------------------------------------------------------------

@dataclass(frozen=True)
class MacWindow:
    handle: int
    pid: int
    path: str
    title: str
    bounds: tuple
    onscreen: bool


def _app(pid):
    import AppKit
    return AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)


def _app_path(app):
    url = app.bundleURL() or app.executableURL()
    return str(url.path()) if url else ""


def _windows(option=None, handle=0):
    Q = _quartz()
    if option is None:
        option = Q.kCGWindowListOptionAll | Q.kCGWindowListExcludeDesktopElements
    import os
    own = os.getpid()
    names = {}
    found = []
    for info in Q.CGWindowListCopyWindowInfo(option, handle) or []:
        if info.get(Q.kCGWindowLayer, 1) != 0 or info.get(Q.kCGWindowAlpha, 1) <= 0:
            continue
        pid = int(info.get(Q.kCGWindowOwnerPID, 0))
        rect = info.get(Q.kCGWindowBounds) or {}
        bounds = tuple(round(rect.get(k, 0)) for k in ("X", "Y", "Width", "Height"))
        if pid == own or bounds[2] < 40 or bounds[3] < 40:
            continue
        onscreen = bool(info.get(Q.kCGWindowIsOnscreen, False))
        title = info.get(Q.kCGWindowName) or ""
        # Off-screen windows without a readable title are mostly helpers; skip them.
        if not onscreen and not title:
            continue
        if pid not in names:
            app = _app(pid)
            names[pid] = (_app_path(app), str(app.localizedName() or "")) if app else ("", "")
        path, app_name = names[pid]
        if not path:
            continue
        found.append(MacWindow(int(info[Q.kCGWindowNumber]), pid, path, str(title or app_name), bounds, onscreen))
    return found


def window_info(handle):
    Q = _quartz()
    found = _windows(Q.kCGWindowListOptionIncludingWindow, handle)
    return found[0] if found else None


def list_windows():
    return _windows()


def frontmost_pid():
    import AppKit
    app = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
    return int(app.processIdentifier()) if app else 0


def foreground():
    Q = _quartz()
    pid = frontmost_pid()
    for window in _windows(Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements):
        if window.pid == pid:
            return window.handle
    return 0


def front_window_number(infos, point):
    """Number of the front-most visible window containing point, from a front-to-back
    CGWindowList. Unlike _windows(), overlays count: notification banners, Picture in
    Picture, floating toolbars, small windows and Swift Click's own windows."""
    x, y = point
    for info in infos:
        if info.get("kCGWindowAlpha", 1) <= 0 or info.get("kCGWindowLayer", 0) < 0:
            continue
        if info.get("kCGWindowOwnerName") == "Window Server":
            continue  # Cursor and menu bar backdrop: never the target of a click.
        rect = info.get("kCGWindowBounds") or {}
        left, top = rect.get("X", 0), rect.get("Y", 0)
        if left <= x < left + rect.get("Width", 0) and top <= y < top + rect.get("Height", 0):
            return int(info.get("kCGWindowNumber", 0))
    return 0


def window_number_at(point):
    Q = _quartz()
    infos = Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements,
                                         Q.kCGNullWindowID) or []
    return front_window_number(infos, point)


def window_at(point):
    Q = _quartz()
    x, y = point
    for window in _windows(Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements):
        left, top, width, height = window.bounds
        if left <= x < left + width and top <= y < top + height:
            return window
    return None


def _ax_value(element, attribute):
    import ApplicationServices as AS
    error, value = AS.AXUIElementCopyAttributeValue(element, attribute, None)
    return None if error else value


def _ax_bounds(element):
    import ApplicationServices as AS
    position, size = _ax_value(element, AS.kAXPositionAttribute), _ax_value(element, AS.kAXSizeAttribute)
    if position is None or size is None:
        return None
    _, point = AS.AXValueGetValue(position, AS.kAXValueCGPointType, None)
    _, extent = AS.AXValueGetValue(size, AS.kAXValueCGSizeType, None)
    return round(point.x), round(point.y), round(extent.width), round(extent.height)


def _ax_window(window):
    """Accessibility element for a window: same title first, then nearest bounds."""
    import ApplicationServices as AS
    _require_access()
    app = AS.AXUIElementCreateApplication(window.pid)
    candidates = list(_ax_value(app, AS.kAXWindowsAttribute) or [])
    if not candidates:
        raise RuntimeError("The window is no longer available")
    def distance(element):
        bounds = _ax_bounds(element) or (1e6,) * 4
        titled = (_ax_value(element, AS.kAXTitleAttribute) or "") == window.title
        return (not titled, sum(abs(a - b) for a, b in zip(bounds, window.bounds)))
    return app, min(candidates, key=distance)


def activate(handle):
    import ApplicationServices as AS
    window = window_info(handle)
    if window is None:
        raise RuntimeError("The window is no longer available")
    app, element = _ax_window(window)
    if _ax_value(element, AS.kAXMinimizedAttribute):
        AS.AXUIElementSetAttributeValue(element, AS.kAXMinimizedAttribute, False)
    AS.AXUIElementPerformAction(element, AS.kAXRaiseAction)
    AS.AXUIElementSetAttributeValue(app, AS.kAXFrontmostAttribute, True)
    running = _app(window.pid)
    if running is not None and frontmost_pid() != window.pid:
        running.activateWithOptions_(1 << 1)  # NSApplicationActivateIgnoringOtherApps


def minimize(handle):
    import ApplicationServices as AS
    window = window_info(handle)
    if window is not None:
        _, element = _ax_window(window)
        AS.AXUIElementSetAttributeValue(element, AS.kAXMinimizedAttribute, True)


def minimized(handle):
    window = window_info(handle)
    return window is not None and not window.onscreen


def close_window(handle):
    import ApplicationServices as AS
    window = window_info(handle)
    if window is None:
        return
    _, element = _ax_window(window)
    button = _ax_value(element, AS.kAXCloseButtonAttribute)
    if button is None or AS.AXUIElementPerformAction(button, AS.kAXPressAction):
        raise RuntimeError("macOS refused to close the window")


def exists(handle):
    return window_info(handle) is not None


# Screen capture ---------------------------------------------------------------

def grab(left, top, width, height):
    """Screen rectangle in points as top-down BGRA bytes, one pixel per point."""
    Q = _quartz()
    if not screen_capture_allowed():
        # The request adds Swift Click to the Screen Recording list and shows macOS's
        # prompt the first time; without it the person has to add the app by hand.
        screen_capture_allowed(prompt=True)
        raise RuntimeError("Allow Swift Click in System Settings → Privacy & Security → Screen Recording, "
                           "then quit and reopen Swift Click")
    create = getattr(Q, "CGWindowListCreateImage", None)
    if create is None:
        raise RuntimeError("Screen capture unavailable on this macOS version")
    image = create(Q.CGRectMake(left, top, width, height), Q.kCGWindowListOptionOnScreenOnly,
                   Q.kCGNullWindowID, Q.kCGWindowImageNominalResolution)
    if image is None:
        raise RuntimeError("Screen capture unavailable")
    buffer = bytearray(width * height * 4)
    space = Q.CGColorSpaceCreateDeviceRGB()
    context = Q.CGBitmapContextCreate(buffer, width, height, 8, width * 4, space,
                                      Q.kCGImageAlphaPremultipliedFirst | Q.kCGBitmapByteOrder32Little)
    if context is None:
        raise RuntimeError("Screen capture unavailable")
    Q.CGContextDrawImage(context, Q.CGRectMake(0, 0, width, height), image)
    return bytes(buffer)


# Applications -------------------------------------------------------------------

def find_application(prefix):
    """Path of the single installed .app whose name starts with prefix."""
    from pathlib import Path
    found = set()
    try:
        query = f"kMDItemContentType == 'com.apple.application-bundle' && kMDItemFSName == '{prefix}*.app'c"
        output = subprocess.run(["/usr/bin/mdfind", query], capture_output=True, text=True, timeout=8).stdout
        found.update(line for line in output.splitlines() if line.endswith(".app"))
    except (OSError, subprocess.SubprocessError):
        pass
    for folder in (Path("/Applications"), Path.home() / "Applications"):
        found.update(str(p) for p in folder.glob(prefix + "*.app"))
    found = sorted(found)
    if not found:
        from swift_click.core import riding_app
        app = next((app for app, name in riding_app.MAC_NAMES.items() if name == prefix), riding_app.current())
        raise RuntimeError("{app} could not be found in Applications.".format(app=riding_app.name(app)))
    exact = [p for p in found if Path(p).stem.casefold() == prefix.casefold()]
    return (exact or found)[0]


def open_application(path, url=None):
    command = ["/usr/bin/open", "-a", path, url] if url else ["/usr/bin/open", path]
    subprocess.Popen(command)
