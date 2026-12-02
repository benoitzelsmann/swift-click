"""Render the download page next to its installer; deployment is a publisher step."""
import argparse
import hashlib
import json
from html import escape
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]


def render(support_url=None):
    version = (ROOT/"VERSION").read_text().strip()
    directory = ROOT/"dist"
    installer = directory/f"SwiftClick-{version}-Setup.exe"
    manifest = json.loads((directory/f"SwiftClick-{version}-release.json").read_text(encoding="utf8"))
    public = manifest["signed"]
    if support_url and urlparse(support_url).scheme != "https":
        raise ValueError("An HTTPS support page is required")
    if public and not support_url:
        raise ValueError("A support page is required for a signed release")
    status = "Windows 10/11 x64" if public else "Windows 10/11 x64 · unsigned installer"
    compatibility = "Mouse clicks, named positions and video controls from your controller."
    links = [f'<a href="{escape(support_url,quote=True)}">Support</a>'] if support_url else []
    privacy = (ROOT/"docs"/"PRIVACY.md").read_text(encoding="utf8").split("\n\n")[1:]
    with installer.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    if manifest["sha256"] != digest or manifest["version"] != version:
        raise ValueError("The manifest does not match the download")
    page = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Swift Click · Download</title>
<style>body{{font:16px/1.55 system-ui;color:#172832;background:#f3f6f5;margin:0}}main{{max-width:42rem;margin:7vh auto;background:white;padding:2.5rem;border-radius:18px}}a{{color:#16684f}}code{{overflow-wrap:anywhere}}h1{{margin:0}}nav a{{margin-right:1rem}}</style>
<main><h1>Swift Click</h1><p>{status}</p><p>Right-hand Zwift Click V2 or Zwift Click V1, MyWhoosh and Windows media controls.</p>
<p><a href="{installer.name}" download>Download Swift Click {version}</a></p>
<p>{compatibility}</p><nav>{' '.join(links)}</nav><p>The macOS (Apple Silicon) disk image is attached to the same GitHub release.</p>
<details><summary>SHA-256 checksum</summary><code>{digest}</code></details>
<details><summary>Privacy</summary>{''.join('<p>'+escape(p)+'</p>' for p in privacy)}</details></main></html>"""
    (directory/"index.html").write_text(page,encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--support-url")
    render(parser.parse_args().support_url)
