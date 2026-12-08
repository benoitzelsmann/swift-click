"""Render the Microsoft Store listing images, in English and French.

    python tools/render_store.py --output <folder>

Each language gets 7 screenshots (3840 x 2160 PNG, a headline on the left and the app
on the right), rendered at 3x with tools/render_public.py from isolated example data.
<folder>/logos gets the 300 x 300 app tile icon, a 2160 x 2160 box art and the
3840 x 2160 hero art (no text, as the Store asks).
"""
import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ICON = ROOT / "swift_click" / "resources" / "assets" / "swift-click.svg"
WIDTH, HEIGHT = 3840, 2160
BACKGROUND, GLOW, TEXT, MUTED = "#111214", "#1d4ed8", "#ffffff", "#c7d2e0"

# (rendered page, headline, subline) per language. Keep in step with the listing texts.
SHOTS = {
    "en": [
        ("controller-buttons.png", "Your Zwift Click, now with MyWhoosh",
         "Up to 20 actions on one small controller: gears, steering, junctions, ERG, music."),
        ("mywhoosh-actions.png", "Shift, steer and choose your road",
         "Virtual gears and steering over the network, junctions and ERG intensity from the bars."),
        ("connections.png", "Connected in a minute",
         "Pick the Click V2 (right) or Click V1, then link MyWhoosh on this PC or another device."),
        ("media-actions.png", "Music and videos, hands on the bars",
         "Play, pause, skip and set the volume of your playlist or training video."),
        ("capture-actions.png", "Record your ride",
         "Screenshot, video, or save the last 30 seconds with one press."),
        ("routine-editor.png", "One press, a whole routine",
         "Chain windows, clicks and keys: skip an ad and get back to MyWhoosh in one go."),
        ("dark-appearance.png", "Free, open source, no account",
         "No subscription, no telemetry. Light or dark, English or French."),
    ],
    "fr": [
        ("controller-buttons.png", "Votre Zwift Click, enfin avec MyWhoosh",
         "Jusqu’à 20 actions sur une petite commande : vitesses, direction, bifurcations, ERG, musique."),
        ("mywhoosh-actions.png", "Changez de vitesse, de ligne et de route",
         "Vitesses virtuelles et direction par le réseau, bifurcations et intensité ERG depuis le guidon."),
        ("connections.png", "Connecté en une minute",
         "Choisissez la Click V2 droite ou la Click V1, puis reliez MyWhoosh sur ce PC ou un autre appareil."),
        ("media-actions.png", "Musique et vidéos sans lâcher le guidon",
         "Lecture, pause, morceau suivant et volume de votre playlist ou vidéo d’entraînement."),
        ("capture-actions.png", "Filmez votre sortie",
         "Capture d’écran, vidéo, ou les 30 dernières secondes d’une seule pression."),
        ("routine-editor.png", "Une pression, toute une routine",
         "Enchaînez fenêtres, clics et touches : passez une pub et revenez sur MyWhoosh d’un coup."),
        ("dark-appearance.png", "Gratuit, open source, sans compte",
         "Sans abonnement ni télémétrie. Clair ou sombre, en français ou en anglais."),
    ],
}


def render_pages(language, folder):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR="3", PYTHONPATH=str(ROOT))
    subprocess.run([sys.executable, str(ROOT / "tools" / "render_public.py"), "--output", str(folder),
                    "--language", language], cwd=ROOT, env=env, check=True)


def backdrop(painter, width, height):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QRadialGradient
    painter.fillRect(0, 0, width, height, QColor(BACKGROUND))
    glow = QRadialGradient(QPointF(width * 0.78, height * 0.5), width * 0.62)
    accent = QColor(GLOW)
    accent.setAlpha(120)
    glow.setColorAt(0, accent)
    glow.setColorAt(1, QColor(0, 0, 0, 0))
    painter.fillRect(0, 0, width, height, glow)


def draw_icon(painter, renderer, x, y, side):
    from PySide6.QtCore import QRectF
    renderer.render(painter, QRectF(x, y, side, side))


def screenshot(page, headline, subline, renderer, target):
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath
    canvas = QImage(WIDTH, HEIGHT, QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    backdrop(painter, WIDTH, HEIGHT)
    margin, column = 150, 1180
    # The app, right-aligned and centred vertically, with rounded corners and a shadow.
    shot = QImage(str(page))
    box_w, box_h = WIDTH - column - 3 * margin // 2 - margin, HEIGHT - 2 * 170
    scale = min(box_w / shot.width(), box_h / shot.height(), 1.0)
    w, h = round(shot.width() * scale), round(shot.height() * scale)
    shot = shot.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    x, y = WIDTH - margin - w, (HEIGHT - h) // 2
    for spread in range(36, 0, -4):
        shadow = QPainterPath()
        shadow.addRoundedRect(QRectF(x - spread, y - spread + 24, w + 2 * spread, h + 2 * spread), 40 + spread, 40 + spread)
        painter.fillPath(shadow, QColor(0, 0, 0, 10))
    frame = QPainterPath()
    frame.addRoundedRect(QRectF(x, y, w, h), 28, 28)
    painter.setClipPath(frame)
    painter.drawImage(x, y, shot)
    painter.setClipping(False)
    # Icon, headline and subline, centred as one block in the left column.
    title_font = QFont("Segoe UI", 1)
    title_font.setPixelSize(118)
    title_font.setWeight(QFont.Weight.DemiBold)
    body_font = QFont("Segoe UI", 1)
    body_font.setPixelSize(58)
    flags = int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignLeft)
    painter.setFont(title_font)
    title_rect = painter.boundingRect(QRectF(0, 0, column, HEIGHT), flags, headline)
    painter.setFont(body_font)
    body_rect = painter.boundingRect(QRectF(0, 0, column, HEIGHT), flags, subline)
    icon, gap = 170, 70
    top = (HEIGHT - (icon + gap + title_rect.height() + 56 + body_rect.height())) / 2
    draw_icon(painter, renderer, margin, top, icon)
    top += icon + gap
    painter.setPen(QColor(TEXT))
    painter.setFont(title_font)
    painter.drawText(QRectF(margin, top, column, title_rect.height()), flags, headline)
    top += title_rect.height() + 56
    painter.setPen(QColor(MUTED))
    painter.setFont(body_font)
    painter.drawText(QRectF(margin, top, column, body_rect.height()), flags, subline)
    painter.end()
    if not canvas.save(str(target)):
        raise SystemExit(f"Cannot write {target}")


def logos(renderer, folder):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter
    folder.mkdir(parents=True, exist_ok=True)

    def image(width, height, side, x=None, y=None, dark=True):
        canvas = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
        canvas.fill(Qt.GlobalColor.transparent)
        painter = QPainter(canvas)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if dark:
            backdrop(painter, width, height)
        draw_icon(painter, renderer, (width - side) / 2 if x is None else x, (height - side) / 2 if y is None else y, side)
        painter.end()
        return canvas

    outputs = {
        "app-tile-icon-300.png": image(300, 300, 300, dark=False),
        "box-art-2160.png": image(2160, 2160, 1300),
        # The Store lays the title over the left side: keep the icon on the right.
        "hero-art-3840x2160.png": image(WIDTH, HEIGHT, 1150, x=WIDTH * 0.78 - 575),
    }
    for name, canvas in outputs.items():
        if not canvas.save(str(folder / name)):
            raise SystemExit(f"Cannot write {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--language", choices=("en", "fr"), action="append",
                        help="Only this language (repeatable); both by default")
    args = parser.parse_args()
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QFontDatabase, QGuiApplication
    from PySide6.QtSvg import QSvgRenderer
    QGuiApplication([])
    for font in ("segoeui.ttf", "seguisb.ttf"):
        QFontDatabase.addApplicationFont(str(Path("C:/Windows/Fonts") / font))
    renderer = QSvgRenderer(str(ICON))
    for language in args.language or ("en", "fr"):
        folder = args.output / language
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as pages:
            render_pages(language, Path(pages))
            for number, (page, headline, subline) in enumerate(SHOTS[language], 1):
                screenshot(Path(pages) / page, headline, subline, renderer,
                           folder / f"{number:02d}-{Path(page).stem}.png")
    logos(renderer, args.output / "logos")
    print(f"Store images written to {args.output}")


if __name__ == "__main__":
    main()
