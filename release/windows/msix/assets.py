"""Render the Microsoft Store package logos from the app icon (swift-click.svg).

Usage: python release/windows/msix/assets.py <Assets folder>
Windows picks the right file by its scale-NNN or targetsize-NN qualifier through
resources.pri, which build-msix.ps1 generates with MakePri.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
ICON = ROOT / "swift_click" / "resources" / "assets" / "swift-click.svg"

# name: (width, height, share of the height taken by the icon) at scale 100.
TILES = {
    "Square44x44Logo": (44, 44, 1.0),
    "Square150x150Logo": (150, 150, 0.62),
    "Wide310x150Logo": (310, 150, 0.62),
    "SmallTile": (71, 71, 0.72),
    "LargeTile": (310, 310, 0.5),
    "StoreLogo": (50, 50, 1.0),
}
SCALES = (100, 125, 150, 200, 400)
TARGET_SIZES = (16, 20, 24, 30, 32, 36, 40, 48, 60, 64, 72, 80, 96, 256)


def render(renderer, width, height, share):
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    side = round(height * share)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    renderer.render(painter, QRectF((width - side) / 2, (height - side) / 2, side, side))
    painter.end()
    return image


def main(folder):
    QGuiApplication([])
    renderer = QSvgRenderer(str(ICON))
    if not renderer.isValid():
        raise SystemExit(f"Cannot read {ICON}")
    folder.mkdir(parents=True, exist_ok=True)
    written = 0

    def save(image, name):
        nonlocal written
        if not image.save(str(folder / name)):
            raise SystemExit(f"Cannot write {name}")
        written += 1

    for name, (width, height, share) in TILES.items():
        for scale in SCALES:
            save(render(renderer, round(width * scale / 100), round(height * scale / 100), share),
                 f"{name}.scale-{scale}.png")
    # Taskbar, Start and Alt+Tab use these: the icon has its own background, so the
    # unplated variants (no accent-colour plate behind) are the same image.
    for size in TARGET_SIZES:
        image = render(renderer, size, size, 1.0)
        for suffix in ("", "_altform-unplated", "_altform-lightunplated"):
            save(image, f"Square44x44Logo.targetsize-{size}{suffix}.png")
    print(f"{written} logos written to {folder}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]))
