"""Render the website's press animations (site/scene.js) to MP4 and GIF, in English and French.

    py tools/render_animations.py --output <folder> [--only click|di2] [--lang en|fr] [--fps 30]

Needs Playwright (it drives the installed Google Chrome, no browser download) and
imageio-ffmpeg (it brings its own ffmpeg):  py -m pip install --user playwright imageio-ffmpeg

The site is served from a local port, the scene is moved alone onto a plain page with its
heading, and every frame is drawn with the scene's own clock (SwiftScenes[0].seek), so the
video is smooth whatever the machine's speed. For each scene and language:
  <scene>-<lang>-square.mp4  1080 x 1080, social posts
  <scene>-<lang>-wide.mp4    1920 x 1080, video sites and the Store
  <scene>-<lang>.gif         600 x 600, README and forums
"""
import argparse
import functools
import http.server
import socketserver
import subprocess
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"

# page, heading and footer line for each scene and language
SCENES = {
    "click": {"en": ("index.html", "One press on the bars, one action on screen"),
              "fr": ("fr/index.html", "Un appui sur le guidon, une action à l’écran")},
    "di2": {"en": ("compatibility/index.html", "Your Di2 levers, as buttons on the trainer"),
            "fr": ("fr/compatibilite/index.html", "Vos leviers Di2 deviennent des boutons sur home-trainer")},
}
FORMATS = {"square": (1080, 1080, 960), "wide": (1920, 1080, 1500)}  # width, height, scene width

STAGE_CSS = """
html,body{margin:0;height:100%;background:var(--bg);scroll-behavior:auto}
body>*:not(#stage){display:none!important}
#stage{position:fixed;inset:0;display:grid;place-content:center;justify-items:center;gap:36px;padding:40px;box-sizing:border-box}
#stage h1{margin:0;font-size:56px;line-height:1.08;letter-spacing:-.03em;text-align:center;max-width:90%;text-wrap:balance}
#stage .scene{width:var(--sw);box-sizing:border-box}
#stage .sc-ui{display:none}
#stage .foot{display:flex;align-items:center;gap:12px;font-weight:800;font-size:26px;color:var(--ink)}
#stage .foot img{width:40px;height:40px}
#stage .foot span{font-weight:600;color:var(--muted)}
"""


def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    handler = functools.partial(Quiet, directory=str(SITE))
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def render(page, url, heading, width, height, scene_width, fps, out_mp4, ffmpeg):
    page.set_viewport_size({"width": width, "height": height})
    page.goto(url, wait_until="networkidle")
    page.add_style_tag(content=STAGE_CSS)
    root = "../" * url.split("/", 3)[3].count("/")
    page.evaluate("""([heading, sw, root]) => {
        const stage = document.createElement('div'); stage.id = 'stage';
        stage.style.setProperty('--sw', sw + 'px');
        const h = document.createElement('h1'); h.textContent = heading;
        const scene = document.querySelector('.scene');
        const foot = document.createElement('div'); foot.className = 'foot';
        foot.innerHTML = `<img src="${root}images/icon.svg" alt="">Swift Click <span>swiftclick.org</span>`;
        stage.append(h, scene, foot); document.body.append(stage);
    }""", [heading, scene_width, root])
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(400)
    total = page.evaluate("SwiftScenes[0].total")
    frames = int(total / 1000 * fps)
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(fps), "-i", "-",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "slow", "-movflags", "+faststart", str(out_mp4)]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(frames):
        page.evaluate("t => SwiftScenes[0].seek(t)", i * 1000 / fps)
        for attempt in range(3):  # Chrome now and then stalls on one capture
            try:
                shot = page.screenshot(type="png", timeout=60000)
                break
            except Exception:
                if attempt == 2:
                    enc.kill()
                    raise
        enc.stdin.write(shot)
    enc.stdin.close()
    if enc.wait():
        raise SystemExit(f"ffmpeg failed on {out_mp4}")
    return frames


def gif(ffmpeg, src, out, size=600, fps=15):
    flt = f"fps={fps},scale={size}:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4"
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(src), "-vf", flt, "-loop", "0", str(out)], check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--output", required=True, type=Path)
    ap.add_argument("--only", choices=sorted(SCENES))
    ap.add_argument("--lang", choices=["en", "fr"])
    ap.add_argument("--fps", type=int, default=30)
    args = ap.parse_args()

    import imageio_ffmpeg
    from playwright.sync_api import sync_playwright
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    args.output.mkdir(parents=True, exist_ok=True)
    server = serve()
    base = f"http://127.0.0.1:{server.server_address[1]}/"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome")
            page = browser.new_page(device_scale_factor=1)
            for name, langs in SCENES.items():
                if args.only and name != args.only:
                    continue
                for lang, (path, heading) in langs.items():
                    if args.lang and lang != args.lang:
                        continue
                    for fmt, (w, h, sw) in FORMATS.items():
                        out = args.output / f"{name}-{lang}-{fmt}.mp4"
                        n = render(page, base + path, heading, w, h, sw, args.fps, out, ffmpeg)
                        print(f"{out.name}: {n} frames")
                    gif(ffmpeg, args.output / f"{name}-{lang}-square.mp4", args.output / f"{name}-{lang}.gif")
                    print(f"{name}-{lang}.gif")
            browser.close()
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
