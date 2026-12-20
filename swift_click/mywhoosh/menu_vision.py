"""MyWhoosh menu pages read from the screen: what can be pressed, and where a controller goes next.

MyWhoosh has no keys for its menus and ignores the network controller's menu buttons, so Swift
Click looks at the page itself. It knows nothing about particular pages: a menu page has a plain
or softly shaded background, and whatever stands out from it as a filled box (a button, a card, a
tab, a row) can be pressed. A ride, a 3D scene with no such background, is no menu page.

Pictures are BGRA bytes, top-down, as junction_vision.grab returns them. They are read on a
coarse grid (about 480 cells wide) so that a whole page takes a fraction of a second in Python.
"""
from typing import NamedTuple

# Width of the grid a page is read on, in cells.
GRID_WIDTH = 480
# Colour step between neighbouring cells that still counts as the same surface: enough for a
# soft gradient, too little for a card a shade lighter than the page.
SAME_SURFACE = 7
# The page's own background covers at least this share of a menu page. A ride has none.
PAGE_BACKGROUND = .2
# Sizes in interface units: pixels of a 1920-wide MyWhoosh window.
SMALLEST = (40, 34)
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
        self.is_menu = False
        self.elements = []
        read_page(self)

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
    sizes = {}
    for (_, x0, x1, _), label in zip(regions.runs, regions.label):
        sizes[label] = sizes.get(label, 0) + x1 - x0
    background = max(sizes, key=sizes.get)
    page.is_menu = sizes[background] >= PAGE_BACKGROUND * page.grid_width * page.grid_height
    if not page.is_menu:
        return
    unit = page.grid_width / 1920
    smallest_w, smallest_h = SMALLEST[0] * unit, SMALLEST[1] * unit
    boxes = []

    def consider(shape, covered):
        left, top, width, height = shape.box()
        if width < smallest_w or height < smallest_h:
            return
        if width > page.grid_width * .9 and height > 110 * unit or height > page.grid_height * .8:
            return
        if covered < .72:
            return
        boxes.append((left, top, width, height))

    # Flat surfaces: buttons, rows and tabs of one colour, text and icons aside.
    for label, shape in regions.shapes(lambda label: label != background and sizes[label] >= smallest_w * smallest_h * .3).items():
        consider(shape, shape.solid())
    # Whatever stands out from the background as a block: cards and pictures of several colours.
    for shape in standing_out(page, regions, background):
        left, top, width, height = shape.box()
        if shape.area >= .55 * width * height:
            consider(shape, shape.solid())

    # The same box found twice, as a surface and as a block.
    boxes.sort(key=lambda b: b[2] * b[3], reverse=True)
    unique = []
    for box in boxes:
        if not any(overlap(other, box) > .8 for other in unique):
            unique.append(box)
    # A box holding several boxes is a panel: its buttons are pressed, not it. A box holding one
    # is a button with an icon or a label: it is pressed, not what it holds.
    kept = list(unique)
    for box in unique:
        if box not in kept:
            continue
        inside = [other for other in kept if other is not box and within(other, box)]
        if not inside:
            continue
        parts = [other for other in inside if not any(o is not other and within(other, o) for o in inside)]
        covered = sum(w * h for _, _, w, h in parts) / (box[2] * box[3])
        if len(parts) >= 2 and (box[3] > ROW_HEIGHT * unit or covered > .5):
            kept.remove(box)
        else:
            for other in inside:
                kept.remove(other)
    page.elements = sorted((Element(*page.to_screen(*box), colour=mean_colour(page, box)) for box in kept),
                           key=lambda e: (e.top, e.left))


def standing_out(page, regions, background):
    """Blocks of cells that are not the background, joined across rows (touching corners too)."""
    parent = {}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    runs, above, row, current = [], [], [], None
    for (y, x0, x1, _), label in zip(regions.runs, regions.label):
        if y != current:
            above, row, current = row if current == y - 1 else [], [], y
        if label == background:
            continue
        # Consecutive non-background runs of one row form one block.
        if row and row[-1][2] == x0:
            run = row[-1][3]
            row[-1] = (y, row[-1][1], x1, run)
            runs[-1] = row[-1]
        else:
            run = len(runs)
            parent[run] = run
            row.append((y, x0, x1, run))
            runs.append(row[-1])
        for _, a0, a1, other in above:
            if a0 <= x1 and x0 <= a1:
                a, b = find(run), find(other)
                if a != b:
                    parent[max(a, b)] = min(a, b)
    shapes = {}
    for y, x0, x1, run in runs:
        shapes.setdefault(find(run), Shape()).add(y, x0, x1)
    return list(shapes.values())


def overlap(a, b):
    """Shared area over the larger box: near 1 only for two views of the same box."""
    width = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    height = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    if width <= 0 or height <= 0:
        return 0
    return width * height / max(a[2] * a[3], b[2] * b[3])


def within(inner, outer):
    return (inner[0] >= outer[0] and inner[1] >= outer[1] and inner[0] + inner[2] <= outer[0] + outer[2]
            and inner[1] + inner[3] <= outer[1] + outer[3] and inner[2] * inner[3] < outer[2] * outer[3])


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

    Nearest ahead, edge to edge, with a strong preference for what lines up with current: down a
    column of cards stays in the column, along a row of tabs stays in the row."""
    best, best_cost = None, float("inf")
    cx, cy = current.centre
    for element in elements:
        if element[:4] == current[:4]:
            continue
        ex, ey = element.centre
        if dx:
            ahead = element.left - current.right if dx > 0 else current.left - element.right
            centre_ahead = (ex - cx) * dx
            gap = max(0, element.top - current.bottom, current.top - element.bottom)
            aside = gap * 3 + abs(ey - cy) * .3
        else:
            ahead = element.top - current.bottom if dy > 0 else current.top - element.bottom
            centre_ahead = (ey - cy) * dy
            gap = max(0, element.left - current.right, current.left - element.right)
            aside = gap * 2 + abs(ex - cx) * .3
        # Behind, or overlapping current too much to be the next one.
        if centre_ahead <= 2 or ahead < -.5 * min(current.width, current.height, element.width, element.height):
            continue
        cost = max(0, ahead) + aside
        if cost < best_cost:
            best, best_cost = element, cost
    return best


def closest(elements, rect):
    """The element nearest to where rect (left, top, width, height) was."""
    x, y = rect[0] + rect[2] / 2, rect[1] + rect[3] / 2
    return min(elements, key=lambda e: (e.centre[0] - x) ** 2 + (e.centre[1] - y) ** 2, default=None)


def is_main_button(page, element):
    """A wide button in a strong colour: the one that leads on (Start, Ride, Next)."""
    r, g, b = element.colour
    unit = page.unit
    return element.width >= element.height * 1.8 and element.height <= 110 * unit and max(r, g, b) - min(r, g, b) >= 100


def start_element(page):
    """Where the frame starts on a page: on the rightmost main button, else in what the page is
    about, which is big and near the middle; the small buttons sit along the edges."""
    unit = page.unit
    centre_x, centre_y = page.origin[0] + page.width / 2, page.origin[1] + page.height / 2

    def weight(element):
        size = min(element.width * element.height / unit ** 2, 60000)
        off = ((element.centre[0] - centre_x) ** 2 + (element.centre[1] - centre_y) ** 2) ** .5 / unit
        main = 1e6 + element.right / unit * 1000 if is_main_button(page, element) else 0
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
