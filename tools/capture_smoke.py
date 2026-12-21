"""Capture smoke test on a real display: screenshot, a short recording and a replay.

    python tools/capture_smoke.py [folder] [--mywhoosh]

Uses the entire screen unless --mywhoosh is given (MyWhoosh must then be open).
Prints the files written with their size and duration, and checks that the red REC
badge is visible on screen but absent from a screenshot taken while recording.
"""
import asyncio
import copy
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication
from qasync import QEventLoop

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from swift_click.core.settings import DEFAULT
from swift_click.system.screen_capture import CaptureService
from swift_click.system.window_actions import WindowActions
from swift_click.ui.capture_badge import CaptureBadge


async def duration(path):
    from PySide6.QtMultimedia import QMediaPlayer
    player = QMediaPlayer()
    loaded = asyncio.get_running_loop().create_future()
    player.mediaStatusChanged.connect(lambda status: loaded.done() or (
        status in (QMediaPlayer.MediaStatus.LoadedMedia, QMediaPlayer.MediaStatus.InvalidMedia) and loaded.set_result(status)))
    player.setSource(QUrl.fromLocalFile(str(path)))
    await asyncio.wait_for(loaded, 10)
    return player.duration() / 1000


def red_pixels(image):
    found = 0
    for y in range(0, image.height(), 2):
        for x in range(0, image.width(), 2):
            colour = image.pixelColor(x, y)
            found += colour.red() > 200 and colour.green() < 80 and colour.blue() < 80
    return found


async def main(folder, game):
    from PySide6.QtGui import QImage
    from swift_click.mywhoosh.junction_vision import grab
    config = copy.deepcopy(DEFAULT)
    config["capture"] = {"folder": str(folder), "source": "mywhoosh" if game else "screen"}
    badge = CaptureBadge()
    service = CaptureService(WindowActions(), badge)
    print(await service.run("capture_screenshot", config))
    print(await service.run("capture_record", config))
    await asyncio.sleep(1.5)
    area = badge.geometry()
    print("badge on screen:", badge.isVisible(), area, "red pixels drawn:", red_pixels(badge.grab().toImage()))
    # The badge must be on screen but excluded from captures: grab its corner.
    ratio = QApplication.primaryScreen().devicePixelRatio()
    left, top = int(area.left() * ratio), int(area.top() * ratio)
    width, height = int(area.width() * ratio), int(area.height() * ratio)
    corner = QImage(grab(left, top, width, height), width, height, width * 4, QImage.Format.Format_RGB32)
    print("red pixels in a capture of the badge corner (expect 0):", red_pixels(corner))
    await asyncio.sleep(2.5)
    print(await service.run("capture_record", config))
    config["buttons"]["a"]["short"] = "capture_replay"
    service.maintain(config, True)
    await asyncio.sleep(6)
    print("replay status:", service.replay_status, "kept frames:", len(service.replay.frames))
    print(await service.run("capture_replay", config))
    await service.shutdown()
    for path in sorted(folder.iterdir()):
        extra = f", {await duration(path):.1f} s" if path.suffix == ".mp4" else ""
        print(f"{path.name}: {path.stat().st_size:,} bytes{extra}")


if __name__ == "__main__":
    arguments = [a for a in sys.argv[1:] if not a.startswith("--")]
    target = Path(arguments[0]) if arguments else Path(tempfile.mkdtemp(prefix="swift-click-capture-"))
    target.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv)
    loop = QEventLoop(app)
    asyncio.set_event_loop(loop)
    with loop:
        loop.run_until_complete(main(target, "--mywhoosh" in sys.argv))
