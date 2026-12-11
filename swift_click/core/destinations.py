"""Stable application/site identities, independent of video titles and HWNDs."""
from pathlib import PureWindowsPath
from urllib.parse import urlsplit, urlunsplit

# Windows browsers whose tabs are read through UI Automation: Edge, Chrome and the browsers built
# on Chrome, which expose the same tab strip and address field.
WINDOWS_BROWSERS = ("msedge.exe", "chrome.exe", "brave.exe", "vivaldi.exe", "opera.exe")
SITES = {"YouTube": "https://www.youtube.com/", "Netflix": "https://www.netflix.com/",
         "Spotify": "https://open.spotify.com/", "Deezer": "https://www.deezer.com/",
         "Twitch": "https://www.twitch.tv/",
         # Video
         "Prime Video": "https://www.primevideo.com/", "Disney+": "https://www.disneyplus.com/",
         "Max": "https://www.max.com/", "Apple TV+": "https://tv.apple.com/",
         "Canal+": "https://www.canalplus.com/", "Paramount+": "https://www.paramountplus.com/",
         "Crunchyroll": "https://www.crunchyroll.com/", "france.tv": "https://www.france.tv/",
         "ARTE": "https://www.arte.tv/", "Dailymotion": "https://www.dailymotion.com/",
         "Vimeo": "https://vimeo.com/", "Kick": "https://kick.com/",
         # Music
         "YouTube Music": "https://music.youtube.com/", "Apple Music": "https://music.apple.com/",
         "Amazon Music": "https://music.amazon.com/", "SoundCloud": "https://soundcloud.com/",
         "Tidal": "https://listen.tidal.com/", "Qobuz": "https://play.qobuz.com/"}


def website_url(value):
    value = value.strip()
    if not value or any(c.isspace() for c in value):
        raise ValueError("Enter a valid website address")
    if "://" not in value:
        value = "https://" + value
    parts = urlsplit(value)
    if (parts.scheme not in ("https", "http") or not parts.hostname or parts.username
            or parts.password or len(value) > 2048 or parts.port not in (None, 80, 443)):
        raise ValueError("Enter a valid website address")
    host = parts.hostname.encode("idna").decode("ascii").lower()
    if "." not in host or any(not part or not all(c.isalnum() or c == "-" for c in part) for part in host.split(".")):
        raise ValueError("Enter a valid website address")
    return urlunsplit((parts.scheme, host, parts.path or "/", parts.query, ""))


def site_host(value):
    return urlsplit(website_url(value)).hostname.removeprefix("www.")


def same_site(address, expected):
    try:
        host = site_host(address)
        wanted = site_host(expected)
    except (ValueError, UnicodeError):
        return False
    if host != wanted and not host.endswith("." + wanted):
        return False
    # A known service of its own under the site (music.youtube.com under youtube.com) is not the site.
    return not any(host == other or host.endswith("." + other) for other in KNOWN_HOSTS
                   if other != wanted and other.endswith("." + wanted))


KNOWN_HOSTS = tuple(site_host(url) for url in SITES.values())


def site_named(title, url):
    """True when a browser caption names the known service behind url (" - YouTube").

    Used only when the browser hides its tabs and address bar (fullscreen video)."""
    try:
        host = site_host(url)
    except (ValueError, UnicodeError):
        return False
    names = [name for name, known in SITES.items() if site_host(known) == host]
    return any(name.casefold() in title.casefold() for name in names)


def protected_game(target, config=None, ident=None):
    """MyWhoosh or TPV (either app, chosen or not), or the window saved as the riding app."""
    from swift_click.core import riding_app
    return (riding_app.any_app_path(PureWindowsPath(target.get("path", "")).name)
            or any(program in target.get("app_id", "").casefold()
                   for programs in riding_app.PROGRAMS.values() for program in programs)
            or bool(config and config.get("window_roles", {}).get("mywhoosh") == ident))


def migrate_target(target):
    """Only recognizable service suffixes become sites; preserve uncertain data."""
    if "kind" in target:
        return
    match = target.get("tab_match", "").strip()
    if not match:
        target["kind"] = "application"
        return
    known = [url for name, url in SITES.items()
             if match.casefold() == name.casefold() or match.casefold().endswith(" - " + name.casefold())]
    if len(known) == 1:
        target.update(kind="website", url=known[0])
        target.pop("tab_match", None)
    else:
        target.update(kind="legacy", needs_review=True)
