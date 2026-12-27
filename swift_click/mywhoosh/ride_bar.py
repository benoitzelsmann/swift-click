"""MyWhoosh's ride screen: its buttons along the bottom.

Every ride has a blue Menu button in the bottom left corner, then three grey squares: chat,
emotes and a ☰ that opens a bar of more buttons along the bottom: Camera, U-turn, Interface
in a free ride; Camera, U-turn, Skip, Pause (Resume once paused), Free Ride, Interface in a
workout. Open, the ☰ square turns black with a ✕. Each button of the bar has an icon over a
word, both white. MyWhoosh takes none of them by keyboard or OpenBikeControl, so Swift Click
opens the bar, presses the button, and closes the bar again. Camera opens a panel of ten views,
the one in use in blue; OpenBikeControl's camera command opens it too and chooses nothing. Sizes are counted in heights of
the Menu button: MyWhoosh scales its interface with the window and the display.
"""
from swift_click.mywhoosh import junction_vision

# The Menu button's blue (#3C5AD6 on MyWhoosh 5.7).
BLUE = (0x3C, 0x5A, 0xD6)
# From the Menu button's right edge to the middle of the ☰ square, in Menu heights.
MORE = 3.05
# The bar's buttons from left to right, by how many there are: a free ride, a workout.
LAYOUTS = {3: ("camera", "u_turn", "interface"),
           6: ("camera", "u_turn", "skip_interval", "pause", "free_ride", "interface")}
# Where they stand between the first (0) and the last (1), at every window size. White scenery
# taken for a button, or one missed, puts the others out of place: nothing is pressed then.
PLACES = {3: (0, .5, 1), 6: (0, .172, .368, .587, .804, 1)}
OUT_OF_PLACE = .03
SPANS = {3: 11.2, 6: 14.4}  # from the first to the last, in Menu heights
NAMES = {"camera": "Camera", "u_turn": "U-turn", "interface": "Interface",
         "skip_interval": "Next interval", "pause": "Pause", "free_ride": "Free ride"}

# The ten views, five to a line, from the middle of the window and of the Menu button's row up, in
# Menu widths: a pixel more or less changes a width less than a height, and these reach far. CORNER
# goes from a tile's middle to its corners, clear of the picture inside.
VIEWS = tuple((column * .683, line) for line in (-1.376, -.728) for column in range(-2, 3))
CORNER = .195
TILE = (57, 66, 81)

# The actions pressed on the bar: those other apps take by OpenBikeControl, and MyWhoosh's own.
ACTIONS = {"obc_camera": "camera", "obc_u_turn": "u_turn", "obc_skip_interval": "skip_interval", "obc_pause": "pause",
           "free_ride": "free_ride"}
# Those whose place in the bar is known, offered although MyWhoosh does not announce them.
ON_SCREEN = tuple(action for action, name in ACTIONS.items() if any(name in names for names in LAYOUTS.values()))

SETTLE = .12  # between looks while MyWhoosh opens or closes the bar
LOOKS = 6
SLIDE = .25  # the buttons slide in once the bar is open
READS = 3  # the scene moves behind the see-through bar: a look that misreads it is followed by another


def blue(r, g, b):
    return abs(r - BLUE[0]) < 32 and abs(g - BLUE[1]) < 32 and abs(b - BLUE[2]) < 40 and b > r + 90 and b > g + 60


def white(pixels, i):
    return pixels[i] >= 200 and pixels[i + 1] >= 200 and pixels[i + 2] >= 200


def groups(values, gap):
    """Runs of sorted numbers, split where two follow each other further than gap."""
    runs = []
    for value in values:
        if runs and value - runs[-1][-1] <= gap:
            runs[-1].append(value)
        else:
            runs.append([value])
    return runs


def in_place(middles, unit):
    """Whether buttons stand where a bar of that many has them."""
    first, last = middles[0], middles[-1]
    span = SPANS[len(middles)] * unit
    return abs(last - first - span) <= span * .1 and all(abs((x - first) / (last - first) - place) <= OUT_OF_PLACE
                                                         for x, place in zip(middles, PLACES[len(middles)]))


class Screen:
    """One look at the MyWhoosh window: pixels BGRA, origin its top left corner on screen."""

    def __init__(self, pixels, width, height, stride, origin=(0, 0)):
        self.pixels, self.width, self.height, self.stride = pixels, width, height, stride
        self.origin = origin
        self.menu = self.find_menu()

    def colour(self, x, y):
        i = y * self.stride + x * 4
        return self.pixels[i + 2], self.pixels[i + 1], self.pixels[i]

    def find_menu(self):
        """(x0, y0, x1, y1) of the blue Menu button, or None when no ride is on screen."""
        step = max(1, self.width // 640)
        top, right = int(self.height * .82), int(self.width * .2)
        rows = {}
        for y in range(top, self.height, step):
            xs = [x for x in range(0, right, step) if blue(*self.colour(x, y))]
            # The word Menu parts the blue of its rows: on a 32:9 screen, count from the height.
            if len(xs) * step >= min(self.width * .025, self.height * .06):
                rows[y] = (xs[0], xs[-1] + step)
        if not rows:
            return None
        # The tallest band of blue rows; a stray blue row elsewhere does not stretch it.
        band = max(groups(sorted(rows), 2 * step), key=len)
        lefts = sorted(rows[y][0] for y in band)
        rights = sorted(rows[y][1] for y in band)
        box = (lefts[len(lefts) // 2], band[0], rights[len(rights) // 2], band[-1] + step)
        w, h = box[2] - box[0], box[3] - box[1]
        if not (self.height * .02 <= h <= self.height * .1 and 2 <= w / h <= 4.5):
            return None
        return self.edges(box)

    def edges(self, box):
        """box to the pixel: the ☰ is found three heights further on, where a few pixels lost
        between the rows looked at would miss it."""
        x0, y0, x1, y1 = box
        inside = (x1 - x0) // 10  # clear of the round corners, and of the word in the middle

        def reach(x, y, dx, dy):
            while 0 <= x + dx < self.width and 0 <= y + dy < self.height and blue(*self.colour(x + dx, y + dy)):
                x, y = x + dx, y + dy
            return x, y

        middle = (y0 + y1) // 2
        return (x0, reach(x0 + inside, middle, 0, -1)[1],
                reach(x1 - inside, middle, 1, 0)[0] + 1, reach(x0 + inside, middle, 0, 1)[1] + 1)

    @property
    def unit(self):
        return self.menu[3] - self.menu[1]

    @property
    def more(self):
        """Middle of the ☰ square, in the window."""
        x0, y0, x1, y1 = self.menu
        return round(x1 + MORE * self.unit), (y0 + y1) // 2

    def more_state(self):
        """'open' (black square), 'closed' (grey square) or None when neither is there."""
        if self.menu is None:
            return None
        cx, cy = self.more
        reach = round(self.unit * .36)
        # Straight out from the middle: clear of the ✕, which runs corner to corner, and of the ☰.
        points = [(cx - reach, cy), (cx + reach, cy), (cx, cy - reach), (cx, cy + reach)]
        if any(not (0 <= x < self.width and 0 <= y < self.height) for x, y in points):
            return None
        colours = [self.colour(x, y) for x, y in points]
        if all(max(c) <= 24 for c in colours):
            return "open"
        if all(35 <= c[1] <= 95 and c[2] > c[0] + 6 for c in colours):
            return "closed"
        return None

    def buttons(self):
        """Middles of the bar's buttons from left to right, in the window: each an icon over a word,
        in white, on the Menu button's row."""
        x0, y0, x1, y1 = self.menu
        unit = self.unit
        # Only the rows of the buttons' dark plates: the scene, white at times, shows whole around them.
        top, bottom = max(0, round(y0 - unit * .08)), y1 - max(1, round(unit * .04))
        left, right = round(x1 + unit * 4), round(self.width * .78)
        lit = {}
        for y in range(top, bottom):
            for x in range(left, right):
                if white(self.pixels, y * self.stride + x * 4):
                    lit.setdefault(x, []).append(y)
        # A column white from top to bottom is the scene between two plates, not a letter or an icon.
        lit = {x: ys for x, ys in lit.items() if len(ys) < (bottom - top) * .7}
        found = []
        for columns in groups(sorted(lit), unit * .8):
            span = columns[-1] - columns[0] + 1
            if not unit * .5 <= span <= unit * 4:
                continue
            rows = groups(sorted({y for x in columns for y in lit[x]}), max(1, unit * .08))
            # A word under an icon, apart from it (an outlined icon is lit in a few rows only);
            # a line of figures is one row of writing.
            if len(rows) < 2:
                continue
            word, icon = rows[-1], [y for run in rows[:-1] for y in run]
            if word[0] - icon[-1] < unit * .15 or icon[-1] - icon[0] < unit * .2 or word[-1] - word[0] < unit * .12:
                continue
            found.append(((columns[0] + columns[-1]) // 2, (y0 + y1) // 2))
        return found

    def button(self, name):
        found = self.buttons()
        layout = LAYOUTS.get(len(found))
        if layout is None or name not in layout or not in_place([x for x, _ in found], self.unit):
            raise RuntimeError("No {name} button in MyWhoosh's bar".format(name=NAMES.get(name, name)))
        return found[layout.index(name)]

    def views(self):
        """(middles, index of the view in use) of the camera panel, in the window; None when it is not open."""
        unit = self.menu[2] - self.menu[0]
        corner = round(unit * CORNER)
        middle = (self.menu[1] + self.menu[3]) / 2
        middles, chosen = [], []
        for index, (across, up) in enumerate(VIEWS):
            cx, cy = round(self.width / 2 + across * unit), round(middle + up * unit)
            points = [(cx + dx, cy + dy) for dx in (-corner, corner) for dy in (-corner, corner)]
            if any(not (0 <= x < self.width and 0 <= y < self.height) for x, y in points):
                return None
            colours = [self.colour(x, y) for x, y in points]
            if all(blue(*c) for c in colours):
                chosen.append(index)
            elif not all(abs(a - b) <= 14 for c in colours for a, b in zip(c, TILE)):
                return None
            middles.append((cx, cy))
        return (middles, chosen[0]) if len(chosen) == 1 else None

    def on_screen(self, point):
        return self.origin[0] + point[0], self.origin[1] + point[1]


def look_at(client):
    left, top, width, height = client
    if width < 200 or height < 150:
        raise RuntimeError("MyWhoosh window unavailable")
    return Screen(junction_vision.grab(left, top, width, height), width, height, width * 4, (left, top))


def next_view(camera, look, tap, wait):
    """Choose the view after the one in use, once Camera has opened its panel, and put the panel away."""
    for _ in range(LOOKS):
        wait(SETTLE)
        screen = look()
        views = screen.views() if screen.menu is not None else None
        if views:
            break
    else:
        raise RuntimeError("MyWhoosh did not open its cameras")
    middles, chosen = views
    tap(*screen.on_screen(middles[(chosen + 1) % len(middles)]))
    wait(SLIDE)
    screen = look()
    if screen.menu is not None and screen.views():
        tap(*screen.on_screen(camera))


def press(name, look, tap, wait, last=None):
    """Press a button of the bar: open the bar when it is closed, and close it again after.
    look() gives a Screen now, tap(x, y) presses a screen point, wait(seconds) pauses. last holds the
    same three for closing the bar, which a cancelled press still does."""
    screen = look()
    if screen.menu is None:
        raise RuntimeError("No MyWhoosh ride on screen")
    state = screen.more_state()
    if state is None:
        raise RuntimeError("MyWhoosh's ☰ button not found")
    opened = state == "closed"
    try:
        if opened:
            for _ in range(2):
                tap(*screen.on_screen(screen.more))
                for _ in range(LOOKS):
                    wait(SETTLE)
                    screen = look()
                    if screen.menu is not None and screen.more_state() == "open":
                        break
                if screen.menu is not None and screen.more_state() == "open":
                    break
            else:
                raise RuntimeError("MyWhoosh did not open its buttons")
            wait(SLIDE)
            screen = look()
        for left in reversed(range(READS)):
            try:
                point = screen.button(name)
                break
            except RuntimeError:
                if not left:
                    raise
            wait(SETTLE)
            screen = look()
            if screen.menu is None or screen.more_state() != "open":
                raise RuntimeError("MyWhoosh did not open its buttons")
        if name != "camera" or not screen.views():  # the panel may be open already
            tap(*screen.on_screen(point))
        if name == "camera":
            next_view(point, look, tap, wait)
    finally:
        if opened:
            # Back as it was, unless the press closed the bar or left the ride.
            look, tap, wait = last or (look, tap, wait)
            wait(SLIDE)
            screen = look()
            if screen.menu is not None and screen.more_state() == "open":
                tap(*screen.on_screen(screen.more))
