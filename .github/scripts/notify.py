"""Phone notifications for the maintainer, sent through ntfy (https://ntfy.sh).

Run by .github/workflows/notify.yml:

    python3 .github/scripts/notify.py event      one GitHub event (issue, comment, star...)
    python3 .github/scripts/notify.py downloads  new installer downloads since the last run

Environment: NTFY_TOPIC (required, kept in a repository secret), NTFY_TOKEN and
NTFY_SERVER (optional, for a protected or self-hosted server), GITHUB_TOKEN,
GITHUB_REPOSITORY, GITHUB_EVENT_NAME, GITHUB_EVENT_PATH, DOWNLOAD_STATE (where the
last counts are kept). NOTIFY_DRY_RUN=1 prints the notification instead of sending it.

Event text comes from strangers: it is only read from the event file and sent as JSON,
never placed in a shell command.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from pathlib import Path

USER_AGENT = "swift-click-notify"
INSTALLER = re.compile(r"^SwiftClick-.+-(Setup\.exe|macOS-[^-]+\.dmg)$")


def excerpt(text: str | None, limit: int = 240) -> str:
    """Comment text without quoted lines or HTML comments, on one line."""
    text = re.sub(r"<!--.*?-->", " ", text or "", flags=re.S)
    lines = [line for line in text.splitlines() if not line.lstrip().startswith(">")]
    flat = " ".join(" ".join(lines).split())
    return flat if len(flat) <= limit else flat[: limit - 1].rstrip() + "…"


def shorten(text: str, limit: int = 90) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def number(value: int) -> str:
    return f"{value:,}".replace(",", " ")


def plural(count: int, word: str) -> str:
    return f"{number(count)} {word}{'s' if count > 1 else ''}"


def note(title: str, message: str, click: str, tag: str, priority: int = 3) -> dict:
    return {"title": title, "message": message, "click": click, "tags": [tag], "priority": priority}


def describe_event(name: str, event: dict) -> dict | None:
    """The notification for one GitHub event, or None when it is not worth one."""
    sender = (event.get("sender") or {}).get("login", "quelqu'un")
    repo = event.get("repository") or {}

    if name == "issues" and event.get("action") == "opened":
        issue = event["issue"]
        return note(f"Nouveau ticket #{issue['number']}", f"{shorten(issue['title'], 200)}\npar {sender}",
                    issue["html_url"], "bug", priority=4)

    if name == "pull_request_target" and event.get("action") == "opened":
        pull = event["pull_request"]
        return note(f"Nouvelle pull request #{pull['number']}", f"{shorten(pull['title'], 200)}\npar {sender}",
                    pull["html_url"], "twisted_rightwards_arrows", priority=4)

    if name == "issue_comment" and event.get("action") == "created":
        issue, comment = event["issue"], event["comment"]
        kind = "PR" if issue.get("pull_request") else "ticket"
        return note(f"Commentaire, {kind} #{issue['number']} : {shorten(issue['title'], 60)}",
                    f"{sender} : {excerpt(comment['body'])}", comment["html_url"], "speech_balloon")

    if name == "discussion" and event.get("action") == "created":
        discussion = event["discussion"]
        return note("Nouvelle discussion", f"{shorten(discussion['title'], 200)}\npar {sender}",
                    discussion["html_url"], "speech_balloon")

    if name == "discussion_comment" and event.get("action") == "created":
        discussion, comment = event["discussion"], event["comment"]
        return note(f"Réponse : {shorten(discussion['title'], 70)}", f"{sender} : {excerpt(comment['body'])}",
                    comment["html_url"], "speech_balloon")

    if name == "watch" and event.get("action") == "started":
        stars = repo.get("stargazers_count", 0)
        return note("Nouvelle étoile", f"{sender} · {plural(stars, 'étoile')} au total",
                    f"{repo.get('html_url', '')}/stargazers", "star")

    if name == "fork":
        forks = repo.get("forks_count", 0)
        return note("Nouveau fork", f"{sender} · {plural(forks, 'fork')} au total",
                    (event.get("forkee") or {}).get("html_url", repo.get("html_url", "")), "fork_and_knife")

    return None


def github_get(path: str) -> list | dict:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    request = urllib.request.Request(f"https://api.github.com{path}", headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def installers(releases: list[dict]) -> dict[str, dict]:
    """Every Windows installer and Mac disk image, with its platform, version and count."""
    found = {}
    for release in releases:
        if release.get("draft"):
            continue
        version = release["tag_name"].removeprefix("v") + (" bêta" if release.get("prerelease") else "")
        for asset in release.get("assets", []):
            if INSTALLER.match(asset["name"]):
                found[asset["name"]] = {
                    "platform": "Windows" if asset["name"].endswith(".exe") else "Mac",
                    "version": version,
                    "count": asset["download_count"],
                }
    return found


def describe_downloads(current: dict[str, dict], previous: dict[str, int] | None, url: str,
                       always: bool = False) -> dict | None:
    """The notification for the downloads since `previous`, or None when there are none."""
    totals: dict[str, int] = {}
    for item in current.values():
        totals[item["platform"]] = totals.get(item["platform"], 0) + item["count"]
    grand_total = sum(totals.values())
    total_line = f"Total : {number(grand_total)}" + "".join(
        f" · {platform} {number(count)}" for platform, count in sorted(totals.items(), reverse=True))

    if previous is None:
        return note("Suivi des téléchargements activé", total_line, url, "arrow_down")

    by_platform: dict[str, int] = {}
    by_version: dict[str, int] = {}
    for name, item in current.items():
        # A release that was deleted and published again starts from zero: count from there.
        new = max(0, item["count"] - previous.get(name, 0))
        if new:
            by_platform[item["platform"]] = by_platform.get(item["platform"], 0) + new
            by_version[item["version"]] = by_version.get(item["version"], 0) + new
    new_total = sum(by_platform.values())

    if not new_total:
        return note("Aucun nouveau téléchargement", total_line, url, "arrow_down") if always else None

    lines = [" · ".join(f"{platform} +{number(count)}" for platform, count in sorted(by_platform.items(), reverse=True))]
    if len(by_version) == 1:
        lines[0] += f" (version {next(iter(by_version))})"
    else:
        lines.append(" · ".join(f"{version} +{number(count)}" for version, count in by_version.items()))
    lines.append(total_line)
    return note(f"+{plural(new_total, 'téléchargement')}", "\n".join(lines), url, "arrow_down")


def send(message: dict) -> None:
    payload = {"topic": os.environ.get("NTFY_TOPIC", "").strip(), **message}
    if os.environ.get("NOTIFY_DRY_RUN"):
        payload["topic"] = "(dry run)"
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    headers = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
    if os.environ.get("NTFY_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['NTFY_TOKEN']}"
    server = (os.environ.get("NTFY_SERVER") or "https://ntfy.sh").rstrip("/")
    request = urllib.request.Request(server, data=json.dumps(payload).encode(), headers=headers)
    with urllib.request.urlopen(request, timeout=30):
        pass
    print(f"Sent: {message['title']}")


def run_event() -> None:
    name = os.environ["GITHUB_EVENT_NAME"]
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    message = describe_event(name, event)
    if message:
        send(message)
    else:
        print(f"No notification for {name}.")


def run_downloads() -> None:
    repo = os.environ["GITHUB_REPOSITORY"]
    state = Path(os.environ.get("DOWNLOAD_STATE", ".notify/download-counts.json"))
    previous = json.loads(state.read_text(encoding="utf-8")) if state.is_file() else None

    releases: list[dict] = []
    page = 1
    while True:
        batch = github_get(f"/repos/{repo}/releases?per_page=100&page={page}")
        releases += batch
        if len(batch) < 100:
            break
        page += 1

    current = installers(releases)
    always = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
    message = describe_downloads(current, previous, f"https://github.com/{repo}/releases", always)
    if message:
        send(message)
    else:
        print("No new downloads.")
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text(json.dumps({name: item["count"] for name, item in current.items()}, indent=1), encoding="utf-8")


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode not in ("event", "downloads"):
        print(__doc__)
        return 2
    if not os.environ.get("NTFY_TOPIC", "").strip() and not os.environ.get("NOTIFY_DRY_RUN"):
        # Forks of the repository have no topic: do nothing rather than fail.
        print("::notice::NTFY_TOPIC secret not set, no notification sent.")
        return 0
    if mode == "event":
        run_event()
    else:
        run_downloads()
    return 0


if __name__ == "__main__":
    sys.exit(main())
