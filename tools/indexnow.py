"""Tell IndexNow search engines (Bing, Yandex, Seznam, Naver...) that pages of swiftclick.org changed.

Run it after publishing the website. With no argument it sends every address of site/sitemap.xml;
otherwise only the addresses given. The key is the file site/<key>.txt, which must already be live.
"""
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

SITE = Path(__file__).resolve().parents[1] / "site"
HOST = "swiftclick.org"


def key():
    for path in SITE.glob("*.txt"):
        if re.fullmatch(r"[0-9a-f]{32}", path.stem) and path.read_text().strip() == path.stem:
            return path.stem
    sys.exit("No IndexNow key file (site/<32 hex>.txt containing its own name).")


def sitemap_urls():
    return re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", (SITE / "sitemap.xml").read_text(encoding="utf-8"))


def main():
    urls = sys.argv[1:] or sitemap_urls()
    token = key()
    body = json.dumps({
        "host": HOST,
        "key": token,
        "keyLocation": f"https://{HOST}/{token}.txt",
        "urlList": urls,
    }).encode()
    request = urllib.request.Request(
        "https://api.indexnow.org/indexnow",
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            print(f"{response.status} {response.reason}: {len(urls)} addresses sent")
    except urllib.error.HTTPError as error:
        sys.exit(f"{error.code} {error.reason}: {error.read().decode(errors='replace')}")


if __name__ == "__main__":
    main()
