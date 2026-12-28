"""Render the sharing banners in the website's warm theme, in English and French.

    py tools/render_banners.py [--community <folder>]

Writes the link previews of the website (1640 x 856, og:image): site/images/og.png for the
English pages and site/images/fr/og.png for the French ones. With --community, also writes into
that folder the Facebook group cover (1640 x 856, facebook-banner.png) and the Ko-fi page cover
(1200 x 400, drawn at 2x: kofi-banner.png).

Needs Playwright, which drives the installed Google Chrome:  py -m pip install --user playwright
The banners are plain HTML laid out with the site's font, colours, controller picture, Di2
drawing and riding app logos, then captured at 1x.
"""
import argparse
import base64
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
ASSETS = ROOT / "swift_click" / "resources" / "assets"
WIDTH, HEIGHT = 1640, 856

APPS = (("mywhoosh.png", "MyWhoosh"), ("tpv.png", "TrainingPeaks Virtual"), ("incyclist.png", "Incyclist"))
NOTICE = {
    "en": "Independent project, not affiliated with Zwift, MyWhoosh, TrainingPeaks, Incyclist or Shimano.",
    "fr": "Projet indépendant, sans lien avec Zwift, MyWhoosh, TrainingPeaks, Incyclist ou Shimano.",
}
CHIPS = {"en": ("Free", "Windows, Mac &amp; Android", "No account"), "fr": ("Gratuit", "Windows, Mac et Android", "Sans compte")}
WORKS = {"en": "Works with", "fr": "Fonctionne avec"}
TEXT = {
    # (kicker, headline, subline); the headline may hold <span class="hl">.
    "og": {
        "en": ("", 'Ride with your <span class="hl">Zwift Click</span> or <span class="hl">Di2</span>.', ""),
        "fr": ("", 'Roulez avec votre <span class="hl">Zwift Click</span> ou vos <span class="hl">Di2</span>.', ""),
    },
    "facebook": {
        "en": ("Community", 'Ride with your <span class="hl">Zwift Click</span> or <span class="hl">Di2</span>.',
               "Help · Feedback · Ideas · Beta testing"),
    },
}

CSS = """
@font-face{font-family:'Plus Jakarta Sans';font-weight:400 800;src:url(data:font/woff2;base64,%(font)s) format('woff2')}
*{box-sizing:border-box;margin:0}
html,body{width:%(w)dpx;height:%(h)dpx;overflow:hidden}
body{background:#fbf7f1;color:#2a2420;font-family:'Plus Jakarta Sans',sans-serif;-webkit-font-smoothing:antialiased;position:relative}
.text{position:absolute;left:112px;top:0;bottom:0;width:800px;display:flex;flex-direction:column;justify-content:center;align-items:flex-start}
.brand{display:flex;align-items:center;gap:22px;font-weight:800;font-size:54px;letter-spacing:-.03em}
.brand img{width:88px;height:88px}
.kicker{margin-top:30px;font-weight:800;font-size:24px;letter-spacing:.32em;text-transform:uppercase;color:#c94820}
h1{margin-top:28px;font-weight:800;font-size:%(h1)dpx;line-height:1.02;letter-spacing:-.045em;text-wrap:balance}
h1 .hl{color:#c94820}
.sub{margin-top:18px;font-size:30px;font-weight:600;color:#6b6259}
.works{margin-top:34px;display:flex;align-items:center;gap:12px;flex-wrap:wrap;max-width:780px}
.works b{flex-basis:100%%;font-size:21px;font-weight:700;color:#6b6259;margin-bottom:2px}
.app{display:inline-flex;align-items:center;gap:12px;padding:7px 20px 7px 7px;border-radius:999px;background:#fff;border:1.5px solid #e3d8c9;font-weight:700;font-size:22px;letter-spacing:-.01em;white-space:nowrap}
.app img{width:42px;height:42px;border-radius:11px;box-shadow:0 0 0 1px rgba(42,36,32,.08)}
.chips{margin-top:26px;display:flex;gap:12px}
.chip{padding:9px 22px;border-radius:999px;border:1.5px solid #e3d8c9;background:#f6efe6;font-weight:700;font-size:22px}
.notice{position:absolute;left:112px;bottom:46px;font-size:19px;color:#8a7f74}
.art{position:absolute;right:86px;top:50%%;width:620px;height:620px;transform:translateY(-50%%)}
.disc{position:absolute;inset:0;border-radius:50%%;background:#f3e9dc}
.click{position:absolute;left:58px;top:24px;width:504px;height:504px;filter:drop-shadow(0 26px 36px rgba(60,40,20,.28))}
.di2{position:absolute;right:-8px;bottom:-18px;width:290px;padding:18px 20px;border-radius:30px;background:#fff;box-shadow:0 1px 2px rgba(60,40,20,.06),0 22px 44px -18px rgba(60,40,20,.35)}
.di2 img{width:100%%;display:block}
"""

PAGE = """<!doctype html><html lang="%(lang)s"><head><meta charset="utf-8"><style>%(css)s</style></head><body>
<div class="text">
  <div class="brand"><img src="%(icon)s" alt="">Swift Click</div>
  %(kicker)s
  <h1>%(headline)s</h1>
  %(sub)s
  <div class="works"><b>%(works)s</b>%(apps)s</div>
  <div class="chips">%(chips)s</div>
</div>
<div class="art"><div class="disc"></div><img class="click" src="%(click)s" alt=""><div class="di2"><img src="%(di2)s" alt=""></div></div>
<p class="notice">%(notice)s</p>
</body></html>"""


KOFI_WIDTH, KOFI_HEIGHT = 1200, 400
# Ko-fi shows its cover at about 3:1 and crops the sides on narrower screens: margins kept wide.
KOFI_SIDE, KOFI_ART = 72, 64
KOFI_CHIPS = ("Free", "Open source", "Windows, Mac &amp; Android")

KOFI_CSS = """
@font-face{font-family:'Plus Jakarta Sans';font-weight:400 800;src:url(data:font/woff2;base64,%(font)s) format('woff2')}
*{box-sizing:border-box;margin:0}
html,body{width:%(w)dpx;height:%(h)dpx;overflow:hidden}
body{background:#fbf7f1;color:#2a2420;font-family:'Plus Jakarta Sans',sans-serif;-webkit-font-smoothing:antialiased;position:relative}
.text{position:absolute;left:%(side)dpx;top:0;bottom:26px;width:780px;display:flex;flex-direction:column;justify-content:center;align-items:flex-start}
.brand{display:flex;align-items:center;gap:12px;font-weight:800;font-size:28px;letter-spacing:-.03em}
.brand img{width:44px;height:44px}
h1{margin-top:12px;font-weight:800;font-size:42px;line-height:1.04;letter-spacing:-.045em;white-space:nowrap}
h1 .hl{color:#c94820}
.row{margin-top:18px;display:flex;align-items:center;gap:8px;white-space:nowrap}
.row b{font-size:15px;font-weight:700;color:#6b6259;margin-right:4px}
.app{display:inline-flex;align-items:center;gap:8px;padding:4px 13px 4px 4px;border-radius:999px;background:#fff;border:1.5px solid #e3d8c9;font-weight:700;font-size:16px;letter-spacing:-.01em}
.app img{width:28px;height:28px;border-radius:7px;box-shadow:0 0 0 1px rgba(42,36,32,.08)}
.chips{display:flex;gap:7px;margin-left:14px;letter-spacing:0}
.chip{padding:4px 12px;border-radius:999px;border:1.5px solid #e3d8c9;background:#f6efe6;font-weight:700;font-size:14px}
.notice{position:absolute;left:%(side)dpx;bottom:18px;font-size:12px;color:#8a7f74}
.art{position:absolute;right:%(art)dpx;top:50%%;width:290px;height:290px;transform:translateY(-46%%)}
.disc{position:absolute;inset:0;border-radius:50%%;background:#f3e9dc}
.click{position:absolute;left:26px;top:10px;width:238px;height:238px;filter:drop-shadow(0 14px 20px rgba(60,40,20,.28))}
.di2{position:absolute;right:-18px;bottom:-4px;width:136px;padding:9px 10px;border-radius:16px;background:#fff;box-shadow:0 1px 2px rgba(60,40,20,.06),0 12px 24px -10px rgba(60,40,20,.35)}
.di2 img{width:100%%;display:block}
"""

KOFI_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><style>%(css)s</style></head><body>
<div class="text">
  <div class="brand"><img src="%(icon)s" alt="">Swift Click<span class="chips">%(chips)s</span></div>
  <h1>Ride with your <span class="hl">Zwift Click</span> or <span class="hl">Di2</span>.</h1>
  <div class="row"><b>%(works)s</b>%(apps)s</div>
</div>
<div class="art"><div class="disc"></div><img class="click" src="%(click)s" alt=""><div class="di2"><img src="%(di2)s" alt=""></div></div>
<p class="notice">%(notice)s</p>
</body></html>"""


def data_uri(path):
    kind = {".png": "image/png", ".svg": "image/svg+xml", ".webp": "image/webp"}[path.suffix]
    return f"data:{kind};base64,{base64.b64encode(path.read_bytes()).decode()}"


def page(kind, lang):
    kicker, headline, sub = TEXT[kind][lang]
    font = base64.b64encode((SITE / "fonts" / "plus-jakarta-sans.woff2").read_bytes()).decode()
    css = CSS % {"font": font, "w": WIDTH, "h": HEIGHT, "h1": 76 if kind == "og" else 66}
    apps = "".join(f'<span class="app"><img src="{data_uri(ASSETS / logo)}" alt="">{name}</span>' for logo, name in APPS)
    return PAGE % {
        "lang": lang, "css": css, "icon": data_uri(SITE / "images" / "icon.svg"),
        "kicker": f'<p class="kicker">{kicker}</p>' if kicker else "",
        "headline": headline, "sub": f'<p class="sub">{sub}</p>' if sub else "",
        "works": WORKS[lang], "apps": apps,
        "chips": "".join(f'<span class="chip">{chip}</span>' for chip in CHIPS[lang]),
        "click": data_uri(SITE / "images" / "controller.webp"), "di2": data_uri(ASSETS / "di2-levers.png"),
        "notice": NOTICE[lang],
    }


def kofi_page():
    """The Ko-fi cover: the same banner in three lines, for a page header three times wider than tall."""
    font = base64.b64encode((SITE / "fonts" / "plus-jakarta-sans.woff2").read_bytes()).decode()
    apps = "".join(f'<span class="app"><img src="{data_uri(ASSETS / logo)}" alt="">{name}</span>' for logo, name in APPS)
    return KOFI_PAGE % {
        "css": KOFI_CSS % {"font": font, "w": KOFI_WIDTH, "h": KOFI_HEIGHT, "side": KOFI_SIDE, "art": KOFI_ART},
        "icon": data_uri(SITE / "images" / "icon.svg"), "works": WORKS["en"], "apps": apps,
        "chips": "".join(f'<span class="chip">{chip}</span>' for chip in KOFI_CHIPS),
        "click": data_uri(SITE / "images" / "controller.webp"), "di2": data_uri(ASSETS / "di2-levers.png"),
        "notice": NOTICE["en"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--community", type=Path, help="Also write the Facebook group cover into this folder")
    args = parser.parse_args()
    from playwright.sync_api import sync_playwright
    targets = [("og", "en", SITE / "images" / "og.png"), ("og", "fr", SITE / "images" / "fr" / "og.png")]
    if args.community:
        targets.append(("facebook", "en", args.community / "facebook-banner.png"))
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        tab = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
        for kind, lang, target in targets:
            tab.set_content(page(kind, lang), wait_until="load")
            tab.evaluate("document.fonts.ready")
            overflow = tab.evaluate("""() => {
                const kids = [...document.querySelector('.text').children].map(e => e.getBoundingClientRect());
                const art = document.querySelector('.art').getBoundingClientRect();
                return kids[0].top < 24 || kids.at(-1).bottom > document.querySelector('.notice').getBoundingClientRect().top - 24
                    || kids.some(r => r.right > art.left - 16);
            }""")
            if overflow:
                raise SystemExit(f"{kind} {lang}: the text does not fit")
            target.parent.mkdir(parents=True, exist_ok=True)
            tab.screenshot(path=str(target))
            print(f"{target}")
        if args.community:
            tab = browser.new_page(viewport={"width": KOFI_WIDTH, "height": KOFI_HEIGHT}, device_scale_factor=2)
            tab.set_content(kofi_page(), wait_until="load")
            tab.evaluate("document.fonts.ready")
            overflow = tab.evaluate("""() => {
                const rects = [...document.querySelectorAll('.text > *')].map(e => e.getBoundingClientRect());
                const art = document.querySelector('.art').getBoundingClientRect();
                const notice = document.querySelector('.notice').getBoundingClientRect();
                return rects[0].top < 16 || rects.at(-1).bottom > notice.top - 12
                    || rects.some(r => r.right > art.left - 24);
            }""")
            if overflow:
                raise SystemExit("kofi: the text does not fit")
            target = args.community / "kofi-banner.png"
            tab.screenshot(path=str(target))
            print(f"{target}")
        browser.close()


if __name__ == "__main__":
    main()
