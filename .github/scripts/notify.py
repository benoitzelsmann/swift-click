"""Phone notifications for the maintainer, sent through ntfy (https://ntfy.sh).

Run by .github/workflows/notify.yml:

    python3 .github/scripts/notify.py event      one GitHub event (issue, comment, star...)
    python3 .github/scripts/notify.py downloads  new installer downloads since the last run

Environment: NTFY_TOPIC (required, kept in a repository secret), NTFY_TOKEN and
NTFY_SERVER (optional, for a protected or self-hosted server), GITHUB_TOKEN,
GITHUB_REPOSITORY, GITHUB_EVENT_NAME, GITHUB_EVENT_PATH, DOWNLOAD_STATE (where the
last counts and the downloads per day are kept), NOTIFY_TIMEZONE (for "today", default
Europe/Paris). NOTIFY_DRY_RUN=1 prints the notification instead of sending it.

Event text comes from strangers: it is only read from the event file and sent as JSON,
never placed in a shell command.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo

USER_AGENT = "swift-click-notify"
INSTALLER = re.compile(r"^SwiftClick-.+-(Setup\.exe|macOS-[^-]+\.dmg|Android\.apk)$")
MONTHS = ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")
KEEP_DAYS = 400  # downloads per day kept for the 7 and 30 day totals and the daily record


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
    """Every Windows installer, Mac disk image and Android APK: platform, version, release date and count."""
    found = {}
    for release in releases:
        if release.get("draft"):
            continue
        version = release["tag_name"].removeprefix("v") + (" bêta" if release.get("prerelease") else "")
        published = datetime.fromisoformat(release.get("published_at") or release["created_at"])
        for asset in release.get("assets", []):
            if INSTALLER.match(asset["name"]):
                found[asset["name"]] = {
                    "platform": {"exe": "Windows", "dmg": "Mac"}.get(asset["name"].rsplit(".", 1)[-1], "Android"),
                    "version": version,
                    "published": published,
                    "count": asset["download_count"],
                }
    return found


def local_zone() -> tzinfo:
    try:
        return ZoneInfo(os.environ.get("NOTIFY_TIMEZONE") or "Europe/Paris")
    except Exception:  # no time zone database (Windows without tzdata)
        return timezone.utc


def add(totals: dict[str, int], key: str, count: int) -> None:
    if count:
        totals[key] = totals.get(key, 0) + count


def split(by_platform: dict[str, int], sign: str = "") -> str:
    """'Windows 9 · Mac 3', Windows first."""
    return " · ".join(f"{platform} {sign}{number(count)}"
                      for platform, count in sorted(by_platform.items(), reverse=True) if count)


def with_split(total: int, by_platform: dict[str, int]) -> str:
    """'12 (Windows 9 · Mac 3)', or just '12' when one platform has them all."""
    shown = {platform: count for platform, count in by_platform.items() if count}
    return number(total) + (f" ({split(shown)})" if len(shown) > 1 else
                            f" ({next(iter(shown))})" if shown else "")


def day_name(day: date) -> str:
    return f"{day.day} {MONTHS[day.month - 1]}"


def moment(when: datetime, today: date) -> str:
    """'14 h 23', 'hier 23 h 23' or 'le 3 déc. à 9 h 23', in local time."""
    hour = f"{when.hour} h {when.minute:02d}"
    if when.date() == today:
        return hour
    if when.date() == today - timedelta(days=1):
        return f"hier {hour}"
    return f"le {day_name(when.date())} à {hour}"


def ago(day: date, today: date) -> str:
    days = (today - day).days
    return "aujourd'hui" if days <= 0 else "hier" if days == 1 else f"il y a {days} jours"


def milestone(before: int, after: int) -> int | None:
    """The highest round total reached between two counts: 100, 250, 500, 750, 1 000, 1 500..."""
    reached, mark = None, 100
    while mark <= after:
        if mark > before:
            reached = mark
        mark = {100: 250, 250: 500, 500: 750, 750: 1000}.get(mark, mark + (500 if mark < 5000 else 1000))
    return reached


def describe_downloads(current: dict[str, dict], state: dict | None, now: datetime, zone: tzinfo,
                       url: str, always: bool = False) -> tuple[dict | None, dict]:
    """The notification for the downloads since the last run (None when there are none),
    and the state to keep for the next run: counts per file and new downloads per day."""
    local_now = now.astimezone(zone)
    today = local_now.date()
    counts = {name: item["count"] for name, item in current.items()}

    totals: dict[str, int] = {}
    for item in current.values():
        add(totals, item["platform"], item["count"])
    grand_total = sum(totals.values())

    lines_end = []
    if current:
        newest = max(item["published"] for item in current.values())
        latest = {}
        version = ""
        for item in current.values():
            if item["published"] == newest:
                version = item["version"]
                add(latest, item["platform"], item["count"])
        lines_end.append(f"{version}, sortie {ago(newest.astimezone(zone).date(), today)} : "
                         f"{with_split(sum(latest.values()), latest)}")
    lines_end.append(f"Total : {with_split(grand_total, totals)}")

    if state is None:
        fresh = {"counts": counts, "checked_at": now.isoformat(), "tracked_since": now.isoformat(), "days": {}}
        return note("Suivi des téléchargements activé", "\n".join(lines_end), url, "arrow_down"), fresh
    if "counts" not in state:  # first format: the counts alone
        state = {"counts": state, "checked_at": None, "tracked_since": now.isoformat(), "days": {}}

    previous = state["counts"]
    new_by_version: dict[str, dict[str, int]] = {}
    new_by_platform: dict[str, int] = {}
    for name, item in current.items():
        # A release that was deleted and published again starts from zero: count from there.
        new = max(0, item["count"] - previous.get(name, 0))
        add(new_by_version.setdefault(item["version"], {}), item["platform"], new)
        add(new_by_platform, item["platform"], new)
    new_by_version = {version: by for version, by in new_by_version.items() if by}
    new_total = sum(new_by_platform.values())

    days = {day: dict(by) for day, by in state.get("days", {}).items()
            if date.fromisoformat(day) > today - timedelta(days=KEEP_DAYS)}
    today_key = today.isoformat()
    today_before = sum(days.get(today_key, {}).values())
    for platform, count in new_by_platform.items():
        add(days.setdefault(today_key, {}), platform, count)
    kept = {"counts": counts, "checked_at": now.isoformat(), "tracked_since": state["tracked_since"], "days": days}

    if not new_total and not always:
        return None, kept

    lines = []
    if new_total:
        last = state.get("checked_at")
        since = f"Depuis {moment(datetime.fromisoformat(last).astimezone(zone), today)}" if last else "Nouveaux"
        if len(new_by_version) == 1:
            version, by = next(iter(new_by_version.items()))
            lines.append(f"{since} : {split(by, '+')} ({version})")
        else:
            lines.append(f"{since} :")
            lines += [f"• {version} : {split(by, '+')}" for version, by in new_by_version.items()]

    tracked = datetime.fromisoformat(state["tracked_since"]).astimezone(zone)
    today_by = days.get(today_key, {})
    today_total = sum(today_by.values())
    label = "Aujourd'hui" if tracked.date() < today else f"Aujourd'hui (suivi depuis {moment(tracked, today)})"
    lines.append(f"{label} : {with_split(today_total, today_by)}")

    def since_day(first: date) -> int:
        return sum(sum(by.values()) for day, by in days.items() if date.fromisoformat(day) >= first)

    if tracked.date() < today:
        if tracked.date() > today - timedelta(days=6):
            lines.append(f"Depuis le {day_name(tracked.date())} : {number(since_day(tracked.date()))}")
        else:
            week = since_day(today - timedelta(days=6))
            average = week / 7
            per_day = number(round(average)) if average >= 10 else f"{average:.1f}".replace(".", ",")
            lines.append(f"7 jours : {number(week)}, soit {per_day} par jour")
            if tracked.date() > today - timedelta(days=29):
                lines.append(f"Depuis le {day_name(tracked.date())} : {number(since_day(tracked.date()))}")
            else:
                lines.append(f"30 jours : {number(since_day(today - timedelta(days=29)))}")
        if tracked.date() <= today - timedelta(days=7):
            other_days = {day: sum(by.values()) for day, by in days.items() if day != today_key}
            best_day = max(other_days, key=other_days.get, default=None)
            if best_day and today_before <= other_days[best_day] < today_total:
                lines.append(f"🏆 Record sur une journée (avant : {number(other_days[best_day])}, "
                             f"le {day_name(date.fromisoformat(best_day))})")

    lines += lines_end
    reached = milestone(sum(previous.values()), grand_total)
    if reached:
        lines.append(f"🎉 Cap des {number(reached)} téléchargements franchi !")

    if new_total:
        title = f"+{plural(new_total, 'téléchargement')} (" + ", ".join(
            f"{number(count)} {platform}" if len(new_by_platform) > 1 else platform
            for platform, count in sorted(new_by_platform.items(), reverse=True)) + ")"
    else:
        title = "Aucun nouveau téléchargement"
    return note(title, "\n".join(lines), url, "tada" if reached else "arrow_down", 4 if reached else 3), kept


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
    state_file = Path(os.environ.get("DOWNLOAD_STATE", ".notify/download-counts.json"))
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.is_file() else None

    releases: list[dict] = []
    page = 1
    while True:
        batch = github_get(f"/repos/{repo}/releases?per_page=100&page={page}")
        releases += batch
        if len(batch) < 100:
            break
        page += 1

    always = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
    message, kept = describe_downloads(installers(releases), state, datetime.now(timezone.utc), local_zone(),
                                       f"https://github.com/{repo}/releases", always)
    if message:
        send(message)
    else:
        print("No new downloads.")
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(kept, indent=1), encoding="utf-8")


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
