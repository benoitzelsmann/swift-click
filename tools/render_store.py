"""Render the Microsoft Store listing images, in English and French.

    py tools/render_store.py --output <folder> [--language en|fr]

Each language gets 8 screenshots (3840 x 2160 PNG, a headline on the left and the app on the
right) in the website's warm theme. The app pages are rendered at 3x from isolated example data by
tools/render_public.py and tools/render_di2.py (with the project's .venv), then laid out in Google
Chrome through Playwright (py -m pip install --user playwright), with the site's font.
<folder>/logos gets the 300 x 300 app tile icon, a 2160 x 2160 box art and the 3840 x 2160 hero
art (no text, as the Store asks).
"""
import argparse
import base64
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
ASSETS = ROOT / "swift_click" / "resources" / "assets"
# The project .venv, or the main checkout's when this runs from a worktree (.claude/worktrees/<name>).
VENVS = [ROOT / ".venv" / "Scripts" / "python.exe", ROOT.parents[2] / ".venv" / "Scripts" / "python.exe"]
WIDTH, HEIGHT = 1920, 1080  # CSS pixels, captured at 2x
APPS = (("mywhoosh.png", "MyWhoosh"), ("tpv.png", "TrainingPeaks Virtual"), ("incyclist.png", "Incyclist"))
WORKS = {"en": "Works with", "fr": "Fonctionne avec"}

# (rendered page, headline, subline, show the riding app logos) per language. {lang} is the
# language, for the Di2 pages. Keep in step with the listing texts.
SHOTS = {
    "en": [
        ("controller-buttons.png", 'Your <span class="hl">Zwift Click</span> in MyWhoosh, TPV and Incyclist',
         "Up to 20 actions on one small controller: gears, junctions, ERG, music and more.", True),
        ("riding-app.png", "Pick the app you ride",
         "MyWhoosh, TrainingPeaks Virtual or Incyclist, on this PC or another device on your network.", True),
        ("buttons-both-di2-{lang}.png", 'Your <span class="hl">Shimano Di2</span> levers as buttons',
         "On the trainer, each lever switch shifts gears, moves you over or runs any other action.", False),
        ("mywhoosh-actions.png", "Junctions, U-turn and camera from the bars",
         "Choose your way, turn round, change the view or set the ERG intensity in MyWhoosh.", False),
        ("capture-actions.png", "Record your ride",
         "Screenshot, video, or save the last 30 seconds with one press.", False),
        ("media-actions.png", "Music and videos, hands on the bars",
         "Play, pause, skip and set the volume of your playlist or training video.", False),
        ("routine-editor.png", "One press, a whole routine",
         "Chain windows, clicks and keys: skip an ad and get back to your ride in one go.", False),
        ("dark-appearance.png", "Free, open source, no account",
         "No subscription, no telemetry. Light or dark, English or French.", False),
    ],
    "fr": [
        ("controller-buttons.png", 'Votre <span class="hl">Zwift Click</span> dans MyWhoosh, TPV et Incyclist',
         "Jusqu’à 20 actions sur une petite commande : vitesses, intersections, ERG, musique et plus encore.", True),
        ("riding-app.png", "Choisissez votre appli vélo",
         "MyWhoosh, TrainingPeaks Virtual ou Incyclist, sur ce PC ou un autre appareil de votre réseau.", True),
        ("buttons-both-di2-{lang}.png", 'Vos leviers <span class="hl">Shimano Di2</span> deviennent des boutons',
         "Sur home-trainer, chaque bouton de levier change de vitesse, vous décale ou lance une autre action.", False),
        ("mywhoosh-actions.png", "Intersections, demi-tour et caméra au guidon",
         "Choisissez votre direction, faites demi-tour, changez de vue ou réglez l’intensité ERG dans MyWhoosh.", False),
        ("capture-actions.png", "Filmez votre sortie",
         "Capture d’écran, vidéo, ou les 30 dernières secondes d’une seule pression.", False),
        ("media-actions.png", "Musique et vidéos sans lâcher le guidon",
         "Lecture, pause, morceau suivant et volume de votre playlist ou vidéo d’entraînement.", False),
        ("routine-editor.png", "Une pression, toute une routine",
         "Enchaînez fenêtres, clics et touches : passez une pub et revenez à votre sortie d’un coup.", False),
        ("dark-appearance.png", "Gratuit, open source, sans compte",
         "Sans abonnement ni télémétrie. Clair ou sombre, en français ou en anglais.", False),
    ],
}

CSS = """
@font-face{font-family:'Plus Jakarta Sans';font-weight:400 800;src:url(%(font)s) format('woff2')}
*{box-sizing:border-box;margin:0}
html,body{width:%(w)dpx;height:%(h)dpx;overflow:hidden}
body{background:#fbf7f1;color:#2a2420;font-family:'Plus Jakarta Sans',sans-serif;-webkit-font-smoothing:antialiased;position:relative}
.text{position:absolute;left:96px;top:0;bottom:0;width:600px;display:flex;flex-direction:column;justify-content:center;align-items:flex-start}
.text>img{width:84px;height:84px}
h1{margin-top:40px;font-weight:800;font-size:58px;line-height:1.06;letter-spacing:-.04em;text-wrap:balance}
h1 .hl{color:#c94820}
.sub{margin-top:24px;font-size:25px;line-height:1.45;font-weight:500;color:#6b6259;text-wrap:pretty}
.works{margin-top:36px;display:flex;flex-wrap:wrap;align-items:center;gap:10px}
.works b{flex-basis:100%%;font-size:18px;font-weight:700;color:#6b6259}
.app{display:inline-flex;align-items:center;gap:12px;padding:5px 16px 5px 5px;border-radius:999px;background:#fff;border:1.5px solid #e3d8c9;font-weight:700;font-size:18px;white-space:nowrap}
.app img{width:32px;height:32px;border-radius:9px;box-shadow:0 0 0 1px rgba(42,36,32,.08)}
.shot{position:absolute;right:80px;top:50%%;transform:translateY(-50%%);max-width:1100px;max-height:900px;border-radius:16px;
  border:1px solid #e3d8c9;box-shadow:0 2px 4px rgba(60,40,20,.06),0 40px 80px -30px rgba(60,40,20,.38)}
.mark{position:absolute;inset:0;display:grid;place-items:center}
.mark img{display:block}
"""


def data_uri(path):
    kind = {".png": "image/png", ".svg": "image/svg+xml", ".woff2": "font/woff2"}[path.suffix]
    return f"data:{kind};base64,{base64.b64encode(path.read_bytes()).decode()}"


def html(body, width=WIDTH, height=HEIGHT, background="#fbf7f1"):
    css = CSS % {"font": data_uri(SITE / "fonts" / "plus-jakarta-sans.woff2"), "w": width, "h": height}
    return (f"<!doctype html><html><head><meta charset='utf-8'><style>{css}"
            f"body{{background:{background}}}</style></head><body>{body}</body></html>")


def screenshot_page(page, headline, subline, logos, lang):
    works = ""
    if logos:
        apps = "".join(f'<span class="app"><img src="{data_uri(ASSETS / logo)}" alt="">{name}</span>' for logo, name in APPS)
        works = f'<div class="works"><b>{WORKS[lang]}</b>{apps}</div>'
    if lang == "fr":  # French typography: a no-break space keeps the colon on its line
        headline, subline = (text.replace(" :", "\u00a0:") for text in (headline, subline))
    return html(f'<div class="text"><img src="{data_uri(SITE / "images" / "icon.svg")}" alt="">'
                f'<h1>{headline}</h1><p class="sub">{subline}</p>{works}</div>'
                f'<img class="shot" src="{data_uri(page)}" alt="">')


def mark_page(width, height, side, background, left=None):
    style = f"width:{side}px;height:{side}px" + (f";position:absolute;left:{left}px;top:{(height - side) / 2}px" if left is not None else "")
    return html(f'<div class="mark"><img style="{style}" src="{data_uri(SITE / "images" / "icon.svg")}" alt=""></div>',
                width, height, background)


def render_pages(language, folder):
    python = str(next((venv for venv in VENVS if venv.exists()), Path(sys.executable)))
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR="3", PYTHONPATH=str(ROOT))
    for tool in ("render_public.py", "render_di2.py"):
        subprocess.run([python, str(ROOT / "tools" / tool), "--output", str(folder), "--language", language],
                       cwd=ROOT, env=env, check=True)


def capture(tab, content, target, width=WIDTH, height=HEIGHT, check=True):
    tab.set_viewport_size({"width": width, "height": height})
    tab.set_content(content, wait_until="load")
    tab.evaluate("document.fonts.ready")
    if check and tab.evaluate("""() => {
            const text = document.querySelector('.text').getBoundingClientRect();
            const kids = [...document.querySelector('.text').children].map(e => e.getBoundingClientRect());
            const shot = document.querySelector('.shot').getBoundingClientRect();
            return kids[0].top < 40 || kids.at(-1).bottom > innerHeight - 40 || kids.some(r => r.right > shot.left - 40);
        }"""):
        raise SystemExit(f"{target.name}: the text does not fit beside the app")
    tab.screenshot(path=str(target), omit_background=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--language", choices=("en", "fr"), action="append",
                        help="Only this language (repeatable); both by default")
    args = parser.parse_args()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        tab = browser.new_page(device_scale_factor=2)
        for language in args.language or ("en", "fr"):
            folder = args.output / language
            folder.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory() as pages:
                render_pages(language, Path(pages))
                for number, (page, headline, subline, logos) in enumerate(SHOTS[language], 1):
                    source = Path(pages) / page.format(lang=language)
                    name = f"{number:02d}-{source.stem.removesuffix('-' + language)}.png"
                    capture(tab, screenshot_page(source, headline, subline, logos, language), folder / name)
        logos = args.output / "logos"
        logos.mkdir(parents=True, exist_ok=True)
        tile = browser.new_page(device_scale_factor=1)
        capture(tile, mark_page(300, 300, 300, "transparent"), logos / "app-tile-icon-300.png", 300, 300, check=False)
        capture(tile, mark_page(2160, 2160, 1300, "#fbf7f1"), logos / "box-art-2160.png", 2160, 2160, check=False)
        # The Store lays the title over the left side: keep the icon on the right.
        capture(tile, mark_page(3840, 2160, 1150, "#fbf7f1", left=round(3840 * 0.78 - 575)),
                logos / "hero-art-3840x2160.png", 3840, 2160, check=False)
        browser.close()
    print(f"Store images written to {args.output}")


if __name__ == "__main__":
    main()
