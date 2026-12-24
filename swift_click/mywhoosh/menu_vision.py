"""MyWhoosh menu pages read from the screen: what can be pressed, and where a controller goes next.

MyWhoosh has no keys for its menus and ignores the network controller's menu buttons, so Swift
Click looks at the page itself. It knows nothing about particular pages: a menu page has a plain
or softly shaded background, and whatever stands out from it as a filled box (a button, a card, a
tab, a row) can be pressed. A ride, a 3D scene with no such background, is no menu page.

Pictures are BGRA bytes, top-down, as junction_vision.grab returns them. They are read on a
coarse grid (about 480 cells wide) so that a whole page takes a fraction of a second in Python.
"""
import re
from typing import NamedTuple

from swift_click.mywhoosh import ride_bar

# Width of the grid a page is read on, in cells.
GRID_WIDTH = 480
# Colour step between neighbouring cells that still counts as the same surface: enough for a
# soft gradient, too little for a card a shade lighter than the page.
SAME_SURFACE = 7
# The page's own background covers at least this share of a menu page. A ride has none.
PAGE_BACKGROUND = .2
# A region reaching the window's edge and covering this share of it is ground the page is built
# on (a side panel), like the background.
GROUND = .03
# Every channel of the background of MyWhoosh's own pages is above this (229 and more on captures).
PALE = 215
# Sizes in interface units: pixels of a 1920-wide MyWhoosh window.
SMALLEST = (40, 34)
# Letters of a title read as boxes are no taller than this (interface pixels).
LETTER = 56
ROW_HEIGHT = 130


class Element(NamedTuple):
    """Something that can be pressed, in screen pixels, and its main colour (r, g, b)."""
    left: int
    top: int
    width: int
    height: int
    colour: tuple = (0, 0, 0)

    @property
    def centre(self):
        return self.left + self.width / 2, self.top + self.height / 2

    @property
    def right(self):
        return self.left + self.width

    @property
    def bottom(self):
        return self.top + self.height


class Page:
    """One picture of the MyWhoosh window and what was read on it."""

    def __init__(self, pixels, width, height, stride, origin=(0, 0)):
        self.pixels, self.width, self.height, self.stride = pixels, width, height, stride
        self.origin = origin
        self.step = max(1, width // GRID_WIDTH)
        self.grid_width = (width + self.step - 1) // self.step
        self.grid_height = (height + self.step - 1) // self.step
        self.r, self.g, self.b = sample(pixels, width, height, stride, self.step)

    def __getattr__(self, name):
        # The page is read the first time what is on it is asked for: comparing two pictures
        # (has the list stopped?) needs only the pixels, and reading takes far longer.
        if name in ("is_menu", "elements", "ride", "background") and "is_menu" not in self.__dict__:
            self.is_menu, self.elements, self.ride, self.background = False, [], False, (0, 0, 0)
            read_page(self)
            return getattr(self, name)
        raise AttributeError(name)

    @property
    def unit(self):
        """Screen pixels per interface unit."""
        return self.width / 1920

    def to_screen(self, left, top, width, height):
        """A rectangle of grid cells in screen pixels."""
        step, (x0, y0) = self.step, self.origin
        return x0 + left * step, y0 + top * step, width * step, height * step


def sample(pixels, width, height, stride, step):
    """Red, green and blue of every step-th pixel of every step-th row, row after row."""
    reds, greens, blues = [], [], []
    columns = (width + step - 1) // step
    for y in range(0, height, step):
        row = bytes(pixels[y * stride:y * stride + width * 4])
        blues.extend(row[0::4 * step][:columns])
        greens.extend(row[1::4 * step][:columns])
        reds.extend(row[2::4 * step][:columns])
    return reds, greens, blues


def similar(page, i, j):
    return (abs(page.r[i] - page.r[j]) <= SAME_SURFACE and abs(page.g[i] - page.g[j]) <= SAME_SURFACE
            and abs(page.b[i] - page.b[j]) <= SAME_SURFACE)


class Regions:
    """The grid cut into surfaces of one colour each (soft gradients included), found row by row:
    runs of alike cells, then runs joined to the alike runs touching them in the row above."""

    def __init__(self, page):
        self.page = page
        gw, gh = page.grid_width, page.grid_height
        self.parent = []
        self.runs = []  # (y, x0, x1, run id), x1 exclusive
        above = []
        for y in range(gh):
            row, start = [], 0
            base = y * gw
            for x in range(1, gw + 1):
                if x == gw or not similar(page, base + x - 1, base + x):
                    row.append((y, start, x, self.new()))
                    start = x
            # Join with the runs above wherever two touching cells are alike.
            k = 0
            for _, x0, x1, run in row:
                while k < len(above) and above[k][2] <= x0:
                    k += 1
                m = k
                while m < len(above) and above[m][1] < x1:
                    _, a0, a1, other = above[m]
                    lo, hi = max(x0, a0), min(x1, a1)
                    if any(similar(page, base + x, base - gw + x) for x in {lo, (lo + hi - 1) // 2, hi - 1}):
                        self.union(run, other)
                    m += 1
            self.runs.extend(row)
            above = row
        self.label = [self.find(run) for _, _, _, run in self.runs]

    def new(self):
        self.parent.append(len(self.parent))
        return len(self.parent) - 1

    def find(self, a):
        while self.parent[a] != a:
            self.parent[a] = self.parent[self.parent[a]]
            a = self.parent[a]
        return a

    def union(self, a, b):
        a, b = self.find(a), self.find(b)
        if a != b:
            self.parent[max(a, b)] = min(a, b)

    def shapes(self, keep):
        """Each region whose label keep() accepts, as a Shape."""
        found = {}
        for (y, x0, x1, _), label in zip(self.runs, self.label):
            if keep(label):
                found.setdefault(label, Shape()).add(y, x0, x1)
        return found


class Shape:
    """Cells of one region or component: its area, box and the span it covers on each row."""

    def __init__(self):
        self.area, self.rows = 0, {}

    def add(self, y, x0, x1):
        self.area += x1 - x0
        lo, hi = self.rows.get(y, (x0, x1))
        self.rows[y] = (min(lo, x0), max(hi, x1))

    def box(self):
        left = min(lo for lo, _ in self.rows.values())
        right = max(hi for _, hi in self.rows.values())
        return left, min(self.rows), right - left, max(self.rows) - min(self.rows) + 1

    def solid(self):
        """Share of the box covered once holes (the text on a button) are filled."""
        left, top, width, height = self.box()
        return sum(hi - lo for lo, hi in self.rows.values()) / (width * height)


def read_page(page):
    """Decide whether the picture is a menu page, and find what can be pressed on it."""
    regions = Regions(page)
    gw, gh = page.grid_width, page.grid_height
    sizes = {}
    for (_, x0, x1, _), label in zip(regions.runs, regions.label):
        sizes[label] = sizes.get(label, 0) + x1 - x0
    background = max(sizes, key=sizes.get)
    page.ride = in_ride(page)
    page.is_menu = not page.ride and sizes[background] >= PAGE_BACKGROUND * gw * gh
    if not page.is_menu:
        return
    unit = gw / 1920
    smallest_w, smallest_h = SMALLEST[0] * unit, SMALLEST[1] * unit
    # What the page is built on: its background, and side panels as big as a card row that reach
    # the window's edge. Cards and buttons stand out from them.
    # A line of a pixel or two along the window's edge does not part a panel from it.
    edge = {label for (y, x0, x1, _), label in zip(regions.runs, regions.label)
            if y <= 1 or y >= gh - 2 or x0 <= 1 or x1 >= gw - 1}
    behind = row_colours(page, regions, background)
    colours = region_colours(page, regions, edge)
    base = [sum(c[k] for c in behind.values()) / max(1, len(behind)) for k in range(3)]
    page.background = tuple(base)
    # Pale shapes drawn on the background from the window's edge are background too.
    grounds = {label for label in sizes if label == background or label in edge and (
        sizes[label] >= GROUND * gw * gh or min(colours[label]) >= 170 and all(abs(colours[label][k] - base[k]) <= 50 for k in range(3)))}
    boxes, pictures = [], []

    def consider(shape, kind):
        left, top, width, height = shape.box()
        if width < smallest_w or height < smallest_h or height > gh * .8:
            return
        # Bands across the whole window (the blurred ride above and below a dialog) and pictures
        # with ragged edges (the rider on the home page) are no buttons.
        if left == 0 and left + width == gw:
            return
        if shape.solid() < .72:
            pictures.append((left, top, width, height))
            return
        # The back button is a quarter of a disc in the corner: what the window cuts is spared.
        if straight(shape) < .5 and left > 0 and top > 0 and left + width < gw and top + height < gh:
            return
        if kind == "surface":
            if shape.area < .3 * width * height:
                kind = "frame"  # the outline around a card: the card is what is pressed
            elif same_colour(mean_colour(page, (left, top, width, height)), behind, top, height):
                return  # a hole of background inside something (a ring, a wheel)
        boxes.append([left, top, width, height, kind])

    # Flat surfaces: buttons, rows and tabs of one colour, text and icons aside.
    for label, shape in regions.shapes(lambda label: label not in grounds and sizes[label] >= smallest_w * smallest_h * .3).items():
        consider(shape, "surface")
    # Whatever stands out from the ground as a block: cards and pictures of several colours.
    for block in standing_out(page, regions, grounds):
        for shape in split(page, block, behind):
            left, top, width, height = shape.box()
            if shape.area >= .55 * width * height:
                consider(shape, "block")
    # Buttons drawn as a thin outline, too thin for the grid.
    step = page.step
    for left, top, width, height in outlines(page):
        boxes.append([left // step, top // step, -(-width // step), -(-height // step), "outline"])

    # The back arrow's quarter of a disc in the corner is kept whatever is drawn beside it: the
    # panel under it is sometimes read as one picture or card with it.
    corner = [box for box in boxes if box[4] == "surface" and box[0] <= 1 and box[1] <= 1
              and box[2] < gw * .12 and abs(box[2] - box[3]) < box[2] * .25]
    # A patch of one colour on a picture (the rider's shorts on the home page) is no button.
    boxes = [box for box in boxes if not any(within(box, picture) for picture in pictures)]
    # The same box found twice: a flat surface decides, since panels are flat.
    boxes.sort(key=lambda b: b[2] * b[3], reverse=True)
    unique = []
    for box in boxes:
        same = next((other for other in unique if overlap(other, box) > .8), None)
        if same is None:
            unique.append(box)
        elif box[4] == "surface":
            same[4] = "surface"
    # A big flat box, or one holding several buttons, is a panel: its buttons are pressed, not
    # it. Any other box is a card or a button: it is pressed, not the icons and pictures it holds.
    kept = list(unique)
    page_area = gw * gh
    for box in unique:
        if box not in kept:
            continue
        inside = [other for other in kept if other is not box and within(other, box)]
        if not inside:
            continue
        parts = [other for other in inside if not any(o is not other and within(other, o) for o in inside)]
        buttons = [p for p in parts if p[2] >= p[3] * 1.8 and p[3] <= 110 * unit]
        area = box[2] * box[3]
        if box[4] == "surface" and (area > .2 * page_area or len(buttons) >= 2) or area > .3 * page_area:
            kept.remove(box)
            continue
        for other in inside:
            kept.remove(other)
        # Two tabs side by side: the chosen one is drawn on the bar, the other is the rest of it.
        if len(buttons) == 1 and buttons[0][3] >= box[3] * .8 and box[2] >= box[3] * 2.5:
            tab = buttons[0]
            rest = ([tab[0] + tab[2], box[1], box[0] + box[2] - tab[0] - tab[2], box[3]] if tab[0] - box[0] < box[3]
                    else [box[0], box[1], tab[0] - box[0], box[3]] if box[0] + box[2] - tab[0] - tab[2] < box[3] else None)
            if rest and rest[2] >= smallest_w:
                kept.remove(box)
                kept.extend([tab, rest + ["surface"]])
    kept = parted(page, kept)
    kept = [box for box in kept if not lettering(box, kept, unit)]
    kept += [box for box in corner if not any(overlap(other, box) > .8 for other in kept)]
    page.elements = sorted((Element(*page.to_screen(*box[:4]), colour=mean_colour(page, box[:4])) for box in kept),
                           key=lambda e: (e.top, e.left))


def pale(page):
    """Whether the page has the pale background of MyWhoosh's menus. A clear sky is as plain as a
    page: without the Menu button to tell a ride, its gears and junctions would go to a menu."""
    return page.is_menu and min(page.background) >= PALE


def lettering(box, boxes, unit):
    """Whether box is a letter of a title: small, with two more of its size side by side and
    close together (the big figures of a workout's name, the thinnest left out already). Icon
    buttons are bigger or stand further apart."""
    tall = box[3]
    if tall > LETTER * unit or box[2] > tall * 2:
        return False
    row = [b for b in boxes if abs(b[1] - box[1]) <= tall * .3 and abs(b[3] - tall) <= tall * .3 and b[2] <= b[3] * 2]
    row.sort(key=lambda b: b[0])
    i = next(k for k, b in enumerate(row) if b is box)
    left = i
    while left > 0 and row[left][0] - (row[left - 1][0] + row[left - 1][2]) <= tall * 1.5:
        left -= 1
    right = i
    while right + 1 < len(row) and row[right + 1][0] - (row[right][0] + row[right][2]) <= tall * 1.5:
        right += 1
    return right - left >= 2


def parted(page, boxes):
    """Cards of a row joined into one box: the chosen one is drawn bigger and touches the next.
    A box about twice as wide as the cards beside it is cut at the straight edge between them."""
    out = []
    for box in boxes:
        left, top, width, height = box[:4]
        others = [b[2] for b in boxes if b is not box and abs(b[1] - top) <= height * .1
                  and abs(b[3] - height) <= height * .15 and b[2] <= width * .65]
        if not others:
            out.append(box)
            continue
        card = sorted(others)[len(others) // 2]
        pieces = [box]
        while pieces[-1][2] >= card * 1.7:
            last = pieces.pop()
            cut = edge_column(page, last, last[0] + int(card * .75), last[0] + int(card * 1.3))
            if cut is None:
                pieces.append(last)
                break
            pieces += [[last[0], last[1], cut - last[0], last[3], last[4]],
                       [cut, last[1], last[0] + last[2] - cut, last[3], last[4]]]
        out.extend(pieces)
    return out


def edge_column(page, box, lo, hi):
    """The grid column between lo and hi where the colour jumps on the most rows of box: the
    straight side of a card. None when no column jumps on half the rows."""
    gw = page.grid_width
    best, where = 0, None
    rows = range(box[1], box[1] + box[3])
    for x in range(max(lo, box[0] + 1), min(hi, box[0] + box[2] - 1)):
        jumps = 0
        for y in rows:
            i = y * gw + x
            if max(abs(page.r[i] - page.r[i - 1]), abs(page.g[i] - page.g[i - 1]), abs(page.b[i] - page.b[i - 1])) > 40:
                jumps += 1
        if jumps > best:
            best, where = jumps, x
    return where if best >= len(rows) * .5 else None


def split(page, shape, behind, axis=0):
    """A block cut where a whole column (then a whole row) is near the background's colour: the
    soft shadows between two cards side by side join them, but are no card."""
    left, top, width, height = shape.box()
    gw = page.grid_width
    if axis == 0:
        lines, across = range(left, left + width), range(top, top + height, max(1, height // 24))
    else:
        lines, across = range(top, top + height), range(left, left + width, max(1, width // 24))

    def plain(line):
        near = looked = 0
        for other in across:
            x, y = (line, other) if axis == 0 else (other, line)
            ground = behind.get(y)
            if ground is None:
                continue
            i = y * gw + x
            looked += 1
            r, g, b = page.r[i], page.g[i], page.b[i]
            # The background itself, or a grey shadow on it; a white card is no shadow.
            if all(-10 <= ground[k] - c <= 45 for k, c in enumerate((r, g, b))) and max(r, g, b) - min(r, g, b) <= 16:
                near += 1
        return looked and near >= looked * .9

    flags = [plain(line) for line in lines]
    pieces, start = [], None
    for k, flag in enumerate(flags + [True]):
        if not flag and start is None:
            start = k
        elif flag and start is not None:
            pieces.append((lines[0] + start, lines[0] + k))
            start = None
    if len(pieces) <= 1:
        return [shape] if axis else [part for part in split(page, shape, behind, 1)]
    found = []
    for lo, hi in pieces:
        part = Shape()
        for y, (x0, x1) in shape.rows.items():
            if axis == 0:
                if max(x0, lo) < min(x1, hi):
                    part.add(y, max(x0, lo), min(x1, hi))
            elif lo <= y < hi:
                part.add(y, x0, x1)
        if part.rows:
            found.extend(split(page, part, behind, 1) if axis == 0 else [part])
    return found


def straight(shape):
    """Share of rows that reach both sides of the box: near 1 for cards and buttons, about .6 for
    a round button, low for the ragged outline of a picture."""
    left, top, width, height = shape.box()
    slack = max(1, width * .1)
    return sum(1 for lo, hi in shape.rows.values() if lo <= left + slack and hi >= left + width - slack) / height


def row_colours(page, regions, background):
    """The background's colour on each grid row (it may shade from top to bottom), or None."""
    sums = {}
    gw = page.grid_width
    for (y, x0, x1, _), label in zip(regions.runs, regions.label):
        if label == background:
            i = y * gw + (x0 + x1) // 2
            total = sums.setdefault(y, [0, 0, 0, 0])
            total[0] += page.r[i]
            total[1] += page.g[i]
            total[2] += page.b[i]
            total[3] += 1
    return {y: (r / n, g / n, b / n) for y, (r, g, b, n) in sums.items()}


def region_colours(page, regions, labels):
    """Mean colour of each region in labels, from the middle cell of each of its runs."""
    sums = {}
    gw = page.grid_width
    for (y, x0, x1, _), label in zip(regions.runs, regions.label):
        if label in labels:
            i = y * gw + (x0 + x1) // 2
            total = sums.setdefault(label, [0, 0, 0, 0])
            total[0] += page.r[i]
            total[1] += page.g[i]
            total[2] += page.b[i]
            total[3] += 1
    return {label: (r / n, g / n, b / n) for label, (r, g, b, n) in sums.items()}


def same_colour(colour, behind, top, height):
    rows = [behind[y] for y in range(top, top + height) if y in behind]
    if not rows:
        return False
    mean = [sum(c[k] for c in rows) / len(rows) for k in range(3)]
    return all(abs(colour[k] + 4 - mean[k]) <= 12 for k in range(3))


def in_ride(page):
    """Whether MyWhoosh shows a ride: its blue Menu button sits in the bottom left corner, with
    the scene around it."""
    # Found whatever its size: MyWhoosh enlarges its interface with the Windows display scale.
    if ride_bar.Screen(page.pixels, page.width, page.height, page.stride).menu is not None:
        return True
    scale = min(page.width / 1920, page.height / 1080)
    step, gw = page.step, page.grid_width

    def share(x0, x1, y0, y1, test):
        cells = [(y // step) * gw + x // step for y in range(int(y0), int(y1), step) for x in range(int(x0), int(x1), step)
                 if 0 <= x < page.width and 0 <= y < page.height]
        return sum(1 for i in cells if test(page.r[i], page.g[i], page.b[i])) / len(cells) if cells else 0

    def blue(r, g, b):
        return b >= 150 and b - r >= 100 and b - g >= 70

    def white(r, g, b):
        return min(r, g, b) >= 200

    bottom = page.height
    button = (30 * scale, 150 * scale, bottom - 68 * scale, bottom - 26 * scale)
    above = (30 * scale, 150 * scale, bottom - 100 * scale, bottom - 84 * scale)
    return share(*button, blue) >= .5 and share(*button, white) >= .03 and share(*above, blue) < .3


def outlines(page):
    """Buttons drawn as a thin dark line on a light page (End Ride, Download All), in screen
    pixels from the window's corner: matching top and bottom edges found at full resolution."""
    width, height, stride, pixels = page.width, page.height, page.stride, page.pixels
    unit = width / 1920
    middle = (height // 2) * stride + (width // 2) * 4 + 1
    if pixels[middle] < 150 and pixels[(height // 6) * stride + 1] < 150:
        return []  # a dark page
    dark = bytes(49 if v < 170 else 48 for v in range(256))  # b"1" for ink, b"0" for paper
    rows = [bytes(pixels[y * stride + 1:y * stride + width * 4:4]).translate(dark) for y in range(height)]
    long = re.compile(rb"1{%d,}" % max(8, int(80 * unit)))
    thin, previous = [], []
    for y in range(3, height - 3):
        current = []
        for match in long.finditer(rows[y]):
            a, b = match.span()
            mid = (a + b) // 2
            # A line, not the edge of a dark area: paper just above or just below it.
            if rows[y - 3][mid] == 48 or rows[y + 3][mid] == 48:
                current.append((a, b))
                # A line two pixels thick is one line.
                if not any(abs(a - pa) <= 3 and abs(b - pb) <= 3 for pa, pb in previous):
                    thin.append((y, a, b))
        previous = current
    found = []
    for i, (y1, a1, b1) in enumerate(thin):
        for y2, a2, b2 in thin[i + 1:]:
            if y2 - y1 > 120 * unit:
                break
            if y2 - y1 < 30 * unit or abs(a1 - a2) > 4 or abs(b1 - b2) > 4:
                continue
            ym = (y1 + y2) // 2
            row = rows[ym]
            if row[a1 + 5] == 49 or row[b1 - 6] == 49:
                continue  # not open paper inside: a filled box
            reach = y2 - y1
            left = row.rfind(b"1", max(0, a1 - reach), a1 + 3)
            right = row.find(b"1", b1 - 3, min(width, b1 + reach))
            if left < 0 or right < 0:
                continue
            found.append((left, y1, right - left + 1, y2 - y1 + 1))
            break
    return found


def standing_out(page, regions, grounds):
    """Blocks of cells off the ground. Lines up to four cells thick are left out while blocks are
    joined, so that a scroll bar or a frame touching several cards does not make them one."""
    spans = {}
    for (y, x0, x1, _), label in zip(regions.runs, regions.label):
        if label in grounds:
            continue
        row = spans.setdefault(y, [])
        if row and row[-1][1] == x0:
            row[-1] = (row[-1][0], x1)
        else:
            row.append((x0, x1))

    def meet(a, b):
        out, i, j = [], 0, 0
        while i < len(a) and j < len(b):
            lo, hi = max(a[i][0], b[j][0]), min(a[i][1], b[j][1])
            if lo < hi:
                out.append((lo, hi))
            if a[i][1] < b[j][1]:
                i += 1
            else:
                j += 1
        return out

    # Cells with block two cells above, below, left and right of them.
    cores = {}
    for y, row in spans.items():
        core = row
        for d in (-2, -1, 1, 2):
            core = meet(core, spans.get(y + d, []))
        core = [(x0 + 2, x1 - 2) for x0, x1 in core if x1 - x0 > 4]
        if core:
            cores[y] = core
    parent = {}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    runs, above = [], []
    for y in sorted(cores):
        row = []
        for x0, x1 in cores[y]:
            run = len(runs)
            parent[run] = run
            runs.append((y, x0, x1, run))
            row.append(runs[-1])
            for _, a0, a1, other in above:
                if a0 < x1 and x0 < a1:
                    a, b = find(run), find(other)
                    if a != b:
                        parent[max(a, b)] = min(a, b)
        above = row if cores.get(y + 1) else []
    # Each block grown back by the cells taken off all round.
    shapes = {}
    for y, x0, x1, run in runs:
        shape = shapes.setdefault(find(run), Shape())
        for row in range(y - 2, y + 3):
            shape.add(row, x0 - 2, x1 + 2)
    for shape in shapes.values():
        shape.area = sum(hi - lo for lo, hi in shape.rows.values())
    return list(shapes.values())


def overlap(a, b):
    """Shared area over the larger box: near 1 only for two views of the same box."""
    width = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    height = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    if width <= 0 or height <= 0:
        return 0
    return width * height / max(a[2] * a[3], b[2] * b[3])


def within(inner, outer, slack=2):
    """Inner lies in outer, give or take the cells of a frame drawn around outer."""
    return (inner[0] >= outer[0] - slack and inner[1] >= outer[1] - slack
            and inner[0] + inner[2] <= outer[0] + outer[2] + slack and inner[1] + inner[3] <= outer[1] + outer[3] + slack
            and inner[2] * inner[3] < outer[2] * outer[3])


def mean_colour(page, box):
    """The most common colour of a box: its surface rather than its text."""
    left, top, width, height = box
    counts = {}
    for y in range(top, top + height, max(1, height // 8)):
        for x in range(left, left + width, max(1, width // 16)):
            i = y * page.grid_width + x
            colour = (page.r[i] >> 3 << 3, page.g[i] >> 3 << 3, page.b[i] >> 3 << 3)
            counts[colour] = counts.get(colour, 0) + 1
    return max(counts, key=counts.get)


# Moving between elements ------------------------------------------------------------------------

def next_element(elements, current, dx=0, dy=0):
    """The element a press in direction (dx, dy) leads to from current, or None at the edge.

    What lines up with current (shares part of its row, or of its column) comes first, the
    nearest of it: along a row of cards the frame stays in the row. When nothing lines up, the
    nearest element ahead, a step aside counting twice a step ahead."""
    best, best_key = None, None
    cx, cy = current.centre
    for element in elements:
        if element[:4] == current[:4]:
            continue
        ex, ey = element.centre
        if dx:
            ahead, aside = (ex - cx) * dx, abs(ey - cy)
            gap = element.left - current.right if dx > 0 else current.left - element.right
            size = min(element.height, current.height)
        else:
            ahead, aside = (ey - cy) * dy, abs(ex - cx)
            gap = element.top - current.bottom if dy > 0 else current.top - element.bottom
            size = min(element.width, current.width)
        # Behind, or lying over current rather than beyond it.
        if ahead <= 2 or gap < -size / 2:
            continue
        key = (0, max(0, gap), aside) if lined_up(current, element, dx, dy) else (1, (ahead ** 2 + (2 * aside) ** 2) ** .5, 0)
        if best_key is None or key < best_key:
            best, best_key = element, key
    return best


def lined_up(current, element, dx=0, dy=0):
    """Whether element shares part of current's row (moving sideways) or column (up and down)."""
    if dx:
        shared = min(element.bottom, current.bottom) - max(element.top, current.top)
        return shared > min(element.height, current.height) * .2
    shared = min(element.right, current.right) - max(element.left, current.left)
    return shared > min(element.width, current.width) * .2


def cut(page, current, element, dx=0, dy=0):
    """Whether the window cuts element off on the side current moves to, as it does the next card
    of a list that goes on out of view."""
    left, top = page.origin
    if dx:
        edge = element.right >= left + page.width - 3 if dx > 0 else element.left <= left + 2
        shared = min(element.bottom, current.bottom) - max(element.top, current.top)
        return edge and shared >= min(element.height, current.height) * .5
    edge = element.bottom >= top + page.height - 3 if dy > 0 else element.top <= top + 2
    shared = min(element.right, current.right) - max(element.left, current.left)
    return edge and shared >= min(element.width, current.width) * .5


def closest(elements, rect):
    """The element nearest to where rect (left, top, width, height) was."""
    x, y = rect[0] + rect[2] / 2, rect[1] + rect[3] / 2
    return min(elements, key=lambda e: (e.centre[0] - x) ** 2 + (e.centre[1] - y) ** 2, default=None)


def is_main_button(page, element):
    """A wide button in a strong colour: the one that leads on (Start, Ride, Resume Ride)."""
    r, g, b = element.colour
    unit = page.unit
    return (element.width >= element.height * 1.8 and 50 * unit <= element.height <= 110 * unit
            and max(r, g, b) - min(r, g, b) >= 100 and element.top - page.origin[1] > page.height * .55)


def start_element(page):
    """Where the frame starts on a page: on the main button, the lowest then rightmost one, else
    in what the page is about, which is big and near the middle; small buttons sit along the
    edges."""
    unit = page.unit
    centre_x, centre_y = page.origin[0] + page.width / 2, page.origin[1] + page.height / 2

    def weight(element):
        size = min(element.width * element.height / unit ** 2, 60000)
        off = ((element.centre[0] - centre_x) ** 2 + (element.centre[1] - centre_y) ** 2) ** .5 / unit
        main = 1e7 + element.bottom / unit * 1000 + element.right / unit if is_main_button(page, element) else 0
        return size - off * 25 + main

    return max(page.elements, key=weight, default=None)


# The way back ------------------------------------------------------------------------------------

def light(page, x, y):
    """Brightness of a screen pixel at full resolution."""
    x, y = x - page.origin[0], y - page.origin[1]
    i = y * page.stride + x * 4
    return (page.pixels[i + 2] * 3 + page.pixels[i + 1] * 6 + page.pixels[i]) // 10


def cross(page, element):
    """How clearly the middle of a square element shows a cross (the close button of a panel):
    its contrast, or 0 when there is none. Read at full resolution."""
    if abs(element.width - element.height) > max(element.width, element.height) * .25:
        return 0
    reach = int(min(element.width, element.height) * .3)
    if reach < 4:
        return 0
    cx, cy = (int(v) for v in element.centre)
    cells = [(x, y, light(page, x, y)) for y in range(cy - reach, cy + reach + 1)
             for x in range(cx - reach, cx + reach + 1)
             if page.origin[0] <= x < page.origin[0] + page.width and page.origin[1] <= y < page.origin[1] + page.height]
    if not cells:
        return 0
    values = sorted(v for _, _, v in cells)
    ground = values[len(values) // 2]
    strongest = max(ground - values[0], values[-1] - ground)
    if strongest < 25:
        return 0
    ink = [(x, y) for x, y, v in cells if abs(v - ground) > strongest / 2]
    xs, ys = [x for x, _ in ink], [y for _, y in ink]
    width, height = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
    if width < 5 or abs(width - height) > max(1, width * .2) or len(ink) >= width * height * .65:
        return 0
    mx, my = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    # On both diagonals, out to all four corners, and hardly anywhere else.
    off = sum(1 for x, y in ink if abs(abs(x - mx) - abs(y - my)) > max(1.5, width * .16))
    corners = {(x > mx, y > my) for x, y in ink if abs(x - mx) > width * .3 and abs(y - my) > height * .3}
    return strongest if len(corners) == 4 and off <= len(ink) * .12 else 0


def back_element(page):
    """What leads back: the cross at the top right of a panel, the arrow button in the top left
    corner, or the round arrow button at the bottom left."""
    left, top = page.origin
    width, height = page.width, page.height
    clearest, found = 0, None
    for element in page.elements:
        x, y = element.centre
        if x - left < width * .6 or y - top > height * .35:
            continue
        contrast = cross(page, element)
        if contrast > clearest:
            clearest, found = contrast, element
    if found is not None:
        return found

    def square(element):
        return abs(element.width - element.height) < max(element.width, element.height) * .25

    corner = [e for e in page.elements
              if e.left - left < width * .03 and e.top - top < height * .08 and e.width < width * .12]
    bottom = [e for e in page.elements if e.left - left < width * .05 and e.top - top > height * .88
              and square(e) and e.width < width * .06]
    return (corner or bottom or [None])[0]


# Comparing pictures ------------------------------------------------------------------------------

def changed_share(a, b, rect=None):
    """Share of grid cells that changed between two pictures of the same window, in rect (screen
    pixels) or everywhere."""
    if (a.grid_width, a.grid_height, a.step) != (b.grid_width, b.grid_height, b.step):
        return 1.
    gw, step = a.grid_width, a.step
    if rect is None:
        cells = range(0, gw * a.grid_height, 7)
    else:
        x0 = max(0, int((rect[0] - a.origin[0]) / step))
        y0 = max(0, int((rect[1] - a.origin[1]) / step))
        x1 = min(gw, int((rect[0] + rect[2] - a.origin[0]) / step) + 1)
        y1 = min(a.grid_height, int((rect[1] + rect[3] - a.origin[1]) / step) + 1)
        cells = [y * gw + x for y in range(y0, y1) for x in range(x0, x1)]
    looked = changed = 0
    for i in cells:
        looked += 1
        if (abs(a.r[i] - b.r[i]) > 24 or abs(a.g[i] - b.g[i]) > 24 or abs(a.b[i] - b.b[i]) > 24):
            changed += 1
    return changed / looked if looked else 1.


def shift(a, b, rect, axis):
    """How far the page moved between pictures a and b around rect (screen pixels), sideways
    (axis 0) or up and down (axis 1): what was at x is now at x + shift. 0 when it did not move,
    None when the two pictures match at no shift (another page)."""
    if (a.grid_width, a.grid_height, a.step) != (b.grid_width, b.grid_height, b.step):
        return None
    gw, gh, step = a.grid_width, a.grid_height, a.step
    x0, y0 = int((rect[0] - a.origin[0]) / step), int((rect[1] - a.origin[1]) / step)
    x1, y1 = int((rect[0] + rect[2] - a.origin[0]) / step), int((rect[1] + rect[3] - a.origin[1]) / step)

    def light(page, i):
        return (page.r[i] * 3 + page.g[i] * 6 + page.b[i]) // 10

    # Rows across the band of rect (or columns down it), seen in both pictures.
    if axis == 0:
        places = [max(0, min(gh - 1, y0 + (y1 - y0) * k // 7)) for k in range(1, 7)]
        lines = [([light(a, y * gw + x) for x in range(gw)], [light(b, y * gw + x) for x in range(gw)]) for y in places]
    else:
        places = [max(0, min(gw - 1, x0 + (x1 - x0) * k // 7)) for k in range(1, 7)]
        lines = [([light(a, y * gw + x) for y in range(gh)], [light(b, y * gw + x) for y in range(gh)]) for x in places]
    n = len(lines[0][0])

    def alike(moved, every):
        # Share of the line that matches the other picture once moved: the parts of the page
        # that do not scroll (a title, a side panel) match at 0, the list at its shift.
        same = 0
        for before, after in lines:
            for i in range(max(0, -moved), min(n, n - moved), every):
                same += abs(before[i] - after[i + moved]) <= 10
        return same * every / (n * len(lines))

    limit = int(n * .6)
    rough = sorted(range(-limit, limit + 1, 2), key=lambda moved: -alike(moved, 2))[:3]
    best = max((m for r in rough for m in range(r - 2, r + 3)), key=lambda moved: (alike(moved, 1), -abs(moved)))
    top, still = alike(best, 1), alike(0, 1)
    if max(top, still) < .35:
        return None
    return 0 if best == 0 or top < still + .1 else best * step
