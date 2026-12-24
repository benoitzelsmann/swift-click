"""Find MyWhoosh's ERG intensity control on screen and its − and + buttons.

In an ERG workout MyWhoosh shows a bar reading “Intensity 100%” between two solid
purple square buttons: “−” on the left, “+” on the right. MyWhoosh offers no keyboard
or OpenBikeControl command for it, and the bar can sit anywhere in the view, so
Swift Click looks for that shape at press time, exactly as it does for junction tiles.
"""
from swift_click.mywhoosh.junction_vision import components, grab, screen_point

# Solid fill of the two buttons (measured on MyWhoosh 5.7: #443862).
BUTTON = (0x44, 0x38, 0x62)
TOLERANCE = 22


def purple_mask(pixels, width, height, stride, step):
    """BGRA pixels → downsampled grid of the buttons' purple fill."""
    r0, g0, b0 = BUTTON
    grid = []
    for y in range(0, height, step):
        row = []
        base = y * stride
        for x in range(0, width, step):
            i = base + x * 4
            b, g, r = pixels[i], pixels[i + 1], pixels[i + 2]
            row.append(abs(r - r0) <= TOLERANCE and abs(g - g0) <= TOLERANCE and abs(b - b0) <= TOLERANCE
                       and b > r > g)
        grid.append(row)
    return grid


def glyph(pixels, width, height, stride, box):
    """'minus', 'plus' or None from the white sign drawn inside a button."""
    x0, y0, x1, y1 = box
    # Skip the button's edge: a bright scene behind the see-through bar can touch it.
    mx, my = (x1 - x0) // 8, (y1 - y0) // 8
    xs, ys = [], []
    for y in range(max(0, y0 + my), min(height, y1 - my)):
        base = y * stride
        for x in range(max(0, x0 + mx), min(width, x1 - mx)):
            i = base + x * 4
            # Softer than white: in a small window the thin strokes blend with the button.
            if pixels[i] >= 160 and pixels[i + 1] >= 160 and pixels[i + 2] >= 160:
                xs.append(x)
                ys.append(y)
    if len(xs) < 3:
        return None
    w, h = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
    # The sign sits in the middle of the button and is much smaller than it.
    if w > .8 * (x1 - x0) or h > .8 * (y1 - y0):
        return None
    if h <= .45 * w:
        return "minus"
    if .6 <= h / w <= 1.6:
        return "plus"
    return None


def dark_between(pixels, width, stride, y, x0, x1):
    """The bar between both buttons is dark (sampled below its white label)."""
    if x1 - x0 < 4:
        return False
    samples = range(x0, x1, max(1, (x1 - x0) // 40))
    dark = 0
    for x in samples:
        i = y * stride + x * 4
        luma = .114 * pixels[i] + .587 * pixels[i + 1] + .299 * pixels[i + 2]
        dark += luma < 80
    return dark >= .6 * len(samples)


def find_buttons(pixels, width, height, stride, view_height):
    """Return {'down': (x, y), 'up': (x, y)} in image coordinates, or {} when absent."""
    step = max(1, view_height // 360)
    grid = purple_mask(pixels, width, height, stride, step)
    # About 4 % of the view at 100 %: MyWhoosh enlarges its interface with the Windows
    # display scale, so allow up to 300 % (the signs, the pairing and the bar still decide).
    smallest, largest = view_height * .02 / step, view_height * .16 / step
    squares = []
    for cells in components(grid):
        xs = [x for x, _ in cells]
        ys = [y for _, y in cells]
        w, h = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
        if not (smallest <= w <= largest and smallest <= h <= largest and .6 <= w / h <= 4):
            continue
        if len(cells) / (w * h) < .6:
            continue
        x0, y0, x1, y1 = min(xs) * step, min(ys) * step, (max(xs) + 1) * step, (max(ys) + 1) * step
        if w / h <= 1.6:
            squares.append(((x0, y0, x1, y1), glyph(pixels, width, height, stride, (x0, y0, x1, y1))))
            continue
        # The bar is see-through: over some scenes its end takes the buttons' purple and
        # joins a button into one wide shape. Try the square at each end of it.
        side = y1 - y0
        for box in ((x0, y0, x0 + side, y1), (x1 - side, y0, x1, y1)):
            squares.append((box, glyph(pixels, width, height, stride, box)))
    best = None
    for left, sign in squares:
        if sign != "minus":
            continue
        lx0, ly0, lx1, ly1 = left
        size = lx1 - lx0
        for right, other in squares:
            if other != "plus":
                continue
            rx0, ry0, rx1, ry1 = right
            if abs((ly0 + ly1) - (ry0 + ry1)) / 2 > .3 * size or abs((rx1 - rx0) - size) > .4 * size:
                continue
            if not 3 * size <= rx0 - lx1 <= 16 * size:
                continue
            if not dark_between(pixels, width, stride, ly0 + (ly1 - ly0) * 17 // 20, lx1 + size // 4, rx0 - size // 4):
                continue
            pair = {"down": ((lx0 + lx1) // 2, (ly0 + ly1) // 2), "up": ((rx0 + rx1) // 2, (ry0 + ry1) // 2)}
            # Prefer the widest valid pair: the real bar spans its whole label.
            if best is None or rx0 - lx1 > best[0]:
                best = (rx0 - lx1, pair)
    return best[1] if best else {}


def target_point(direction, client):
    """Clickable point (with its display) and physical pixel for 'down' or 'up'."""
    x, y = locate(direction, client)
    return screen_point("Intensity " + {"down": "−", "up": "+"}[direction], x, y)


def locate(direction, client):
    """Screen point of the − or + button, or a clear error."""
    left, top, width, height = client
    buttons = find_buttons(grab(left, top, width, height), width, height, width * 4, height)
    if not buttons:
        raise RuntimeError("No intensity control on screen")
    x, y = buttons[direction]
    return left + x, top + y
