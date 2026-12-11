"""How many open windows or browser tabs show a saved destination, to warn before a routine runs."""
from swift_click.core import riding_app
from swift_click.core.destinations import SITES, site_host


def site_words(url):
    """Words a tab title shows for a website: the known service's name, else the host's main word."""
    host = site_host(url)
    known = sorted(((site_host(address), name) for name, address in SITES.items()), key=lambda entry: -len(entry[0]))
    name = next((name for known_host, name in known if host == known_host or host.endswith("." + known_host)), "")
    parts = host.split(".")
    word = parts[-2] if len(parts) > 1 else host
    return tuple(text.casefold() for text in (name, word) if text)


def shows_site(title, words):
    title = title.casefold()
    return any(word in title for word in words)


def presence(target, live, read_tabs):
    """Number of open tabs (websites) or windows (applications) showing target; None when unknown.

    read_tabs(window) returns the tab titles of a browser window and may raise."""
    path = target.get("path", "").casefold()
    if target.get("kind") == "website":
        words = site_words(target["url"])
        browsers = [win for win in live if win.path.casefold() == path and win.handle]
        count = 0
        for window in browsers:
            try:
                titles = read_tabs(window)
            except (RuntimeError, OSError):
                return None
            count += sum(shows_site(title, words) for title in titles)
        return count
    if target.get("tab_match") or target.get("needs_review"):
        return None
    game = riding_app.any_app_path(path)
    return sum(1 for win in live if win.path.casefold() == path or (game and riding_app.any_app_path(win.path)))


def routine_warnings(steps, windows, counts):
    """Warnings for steps whose destination is missing or shown more than once.

    counts maps a window id to presence(); an Open step earlier in the routine opens what is missing."""
    warnings = []
    opened = set()
    for number, step in enumerate(steps, 1):
        for ref in (step.get("window_id"), step.get("other_window_id")):
            if ref is None or ref not in windows:
                continue
            count = counts.get(ref)
            name = windows[ref].get("name", "")
            website = windows[ref].get("kind") == "website"
            if count == 0 and step["action"] != "open" and ref not in opened:
                warnings.append(f"#{number} · {name} — "
                                + ("No tab shows this website, open it first or add an Open step"
                                   if website else "Not open, open it first or add an Open step"))
            elif count is not None and count > 1:
                warnings.append(f"#{number} · {name} — "
                                + (f"Shown in {count} tabs, Swift Click will ask which one"
                                   if website else f"Open in {count} windows, Swift Click will ask which one"))
        if step["action"] == "open":
            opened.add(step.get("window_id"))
    return warnings
