"""For testing menus on a real MyWhoosh: with SWIFT_CLICK_MENU_RECORD set to a folder, each menu
press keeps the page it read, every element found on it in green and the frame in blue."""
import os
import time

KEEP = 80


def folder():
    return os.environ.get("SWIFT_CLICK_MENU_RECORD")


def record(action, page, chosen, error=None):
    where = folder()
    if not where or page is None:
        return
    from PySide6.QtGui import QColor, QImage, QPainter, QPen
    os.makedirs(os.path.join(where, "raw"), exist_ok=True)
    image = QImage(page.pixels, page.width, page.height, page.stride, QImage.Format.Format_ARGB32).copy()
    left, top = page.origin
    painter = QPainter(image)
    painter.setPen(QPen(QColor(0, 220, 0), 3))
    for e in page.elements if page.is_menu else []:
        painter.drawRect(int(e.left - left), int(e.top - top), int(e.width), int(e.height))
    if chosen is not None:
        painter.setPen(QPen(QColor(0, 90, 255), 7))
        painter.drawRect(int(chosen[0] - left), int(chosen[1] - top), int(chosen[2]), int(chosen[3]))
    painter.end()
    stamp = time.strftime("%H-%M-%S") + f"-{int(time.time() * 1000) % 1000:03d}"
    name = f"{stamp} {action}{' ERROR' if error else ''}.png"
    # The page as it was, full size, to read again.
    QImage(page.pixels, page.width, page.height, page.stride, QImage.Format.Format_ARGB32).save(
        os.path.join(where, "raw", name))
    image.scaled(image.width() // 2, image.height() // 2).save(os.path.join(where, name))
    with open(os.path.join(where, "presses.txt"), "a", encoding="utf-8") as notes:
        found = [tuple(int(v) for v in e[:4]) for e in page.elements] if page.is_menu else "not a menu"
        notes.write(f"{name}\tframe {tuple(int(v) for v in chosen[:4]) if chosen else None}\t{error or ''}\t{found}\n")
    for kept in (where, os.path.join(where, "raw")):
        pictures = sorted(f for f in os.listdir(kept) if f.endswith(".png"))
        for old in pictures[:-KEEP]:
            os.remove(os.path.join(kept, old))
