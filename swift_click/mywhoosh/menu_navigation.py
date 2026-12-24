"""Moving through MyWhoosh's menus with the controller: a frame shows the element chosen, the
arrows move it, Select presses it and Back presses the page's way back.

Every press looks at the page first and presses only what it found, then looks again. Nothing is
remembered between presses but where the frame is: the page may have moved, scrolled or changed
by itself in the meantime.

Lists and rows of cards go on out of view: at their end the arrows turn the mouse wheel over the
frame, see how far the list moved, and frame the next card once it is in view.
"""
import logging
import math
import time

from swift_click.mywhoosh import menu_vision

log = logging.getLogger(__name__)

MOVES = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
ACTIONS = ("menu_up", "menu_down", "menu_left", "menu_right", "menu_select", "menu_back")
# Without a press for this long, the frame goes away.
FRAME_SECONDS = 20
# A new page slides in: first wait this long, then until two pictures in a row are alike.
PAGE_CHANGE = .6
PAGE_LOOK = .12
PAGE_LOOKS = 5
# What changes by itself on a page within a second (an animated figure); leaving it changes more.
PAGE_IDLE = .08
STILL = .03
# A list scrolled by the wheel glides: look this often until it stands still twice in a row,
# that is less than this share of the list changed between two looks.
SCROLL_LOOK = .08
SCROLL_LOOKS = 25
SCROLL_STILL = .01
# The most notches one press turns.
SCROLL_NOTCHES = 40
# A Select this soon after a new page is framed was pressed before the rider could see it.
NEW_PAGE = .5
# A row of cards scrolled sideways moves at least this many cards' widths, so that every press
# shows something new.
SIDEWAYS_LEAST = 1.


# On a menu page the ride's own buttons step through it, without a Navigation configuration:
# the junction buttons always (they find no junction there), the gears once the frame shows.
STAND_INS = {"junction_left": "menu_left", "junction_right": "menu_right", "junction_straight": "menu_select",
             "junction_next": "menu_right", "shift_up": "menu_up", "shift_down": "menu_down"}


class NoMenu(RuntimeError):
    """No menu page on screen: a ride, most likely."""


class MenuNavigator:
    def __init__(self, highlight=None, clock=time.monotonic):
        # highlight(rect) shows the frame around a screen rectangle; highlight(None) hides it.
        self.highlight = highlight or (lambda rect: None)
        self.clock = clock
        self.current = None  # Element the frame is on
        self.page = None
        self.since = 0.
        self.arrived = -math.inf  # when the frame was put on a new page
        self.stand_in = False  # whether a ride button makes this press
        self.notch = {}  # how far one notch of the wheel moves a list, sideways (0) or down (1)

    @property
    def active(self):
        return self.current is not None and self.clock() - self.since < FRAME_SECONDS

    def hide(self):
        if self.current is not None:
            self.current = None
            self.highlight(None)

    def show(self, element):
        self.current, self.since = element, self.clock()
        self.highlight(element[:4])

    def press(self, action, look, tap, wait, scroll=None, stand_in=False):
        """Carry out menu_up … menu_back. look() gives the window's Page now, tap(x, y) presses a
        screen point, wait(seconds) pauses and scroll(x, y, notches) turns the wheel over a point,
        notches > 0 towards the end of a list (all stop when the press is cancelled). stand_in: a
        ride button makes this press, which only a page that can be no ride may take."""
        name = action[len("menu_"):]
        self.stand_in = stand_in
        if not self.active:
            self.hide()
        try:
            if name == "back":
                return self.back(look, tap, wait)
            if name == "select" and self.active:
                return self.select(look, tap, wait)
            return self.move(MOVES.get(name), look, scroll, wait)
        except Exception:
            self.hide()
            raise

    def read(self, look):
        page = look()
        if not page.is_menu or self.stand_in and not menu_vision.pale(page):
            raise NoMenu("No MyWhoosh menu on screen")
        self.page = page
        return page

    def move(self, direction, look, scroll=None, wait=None):
        before = self.current
        page = self.read(look)
        if not page.elements:
            raise RuntimeError("Nothing to select on this page")
        here = menu_vision.closest(page.elements, before[:4]) if before is not None else None
        if here is None or direction is None:
            # The first press only shows the frame, so the rider sees where it starts.
            self.show(here or menu_vision.start_element(page))
            return
        target = menu_vision.next_element(page.elements, here, *direction)
        # Where the list may go on: nothing in line ahead, or the next card cut by the window.
        if scroll is not None and (target is None or not menu_vision.lined_up(here, target, *direction)
                                   or menu_vision.cut(page, here, target, *direction)):
            scrolled = self.scroll(direction, page, here, target, look, scroll, wait)
            if scrolled is not None:
                target = scrolled
        self.show(target or here)

    def scroll(self, direction, page, here, target, look, scroll, wait):
        """Turn the wheel over the frame until the next card of its list is whole in view, and
        give that card; None when nothing moved (the list ends, or the page does not scroll).

        How far a notch goes is learnt on the first scroll of each direction, a notch at a time;
        from then on one turn of all the notches needed moves the list in one smooth glide."""
        axis = 0 if direction[0] else 1
        sign = direction[axis]
        size = here[2 + axis]
        least = size * SIDEWAYS_LEAST if axis == 0 else 0
        if target is not None and not menu_vision.lined_up(here, target, *direction):
            target = None

        def lacking(now, pick, moved):
            # How far the list still has to go: the cut card whole with a margin, or most of a
            # card on when none is in sight; a row sideways at least a whole card.
            start, extent = now.origin[axis], (now.width, now.height)[axis]
            if pick is None:
                far = size * .6
            elif sign > 0:
                far = pick[axis] + size - (start + extent) + size * .1
            else:
                far = start - (pick[axis] + pick[2 + axis] - size) + size * .1
            return max(far, least - moved)

        x, y = (round(v) for v in here.centre)
        per = self.notch.get(axis)
        notches = 1 if per is None else min(SCROLL_NOTCHES, max(1, math.ceil(lacking(page, target, 0) / per)))
        sent, moved, pick, now = 0, 0, None, page
        while sent < SCROLL_NOTCHES:
            scroll(x, y, sign * notches)
            sent += notches
            if per is not None and target is not None and moved == 0:
                # The frame goes at once where the card will stop, while the list glides there.
                self.show(menu_vision.Element(*self.moved(target, -sign * sent * per, axis)))
            now = self.glide(look, wait, here[:4])
            change = menu_vision.shift(page, now, here[:4], axis)
            if change is None:
                return None  # another page by now
            if -change * sign <= moved:
                break  # nothing more came: the end of the list
            if moved == 0:
                self.notch[axis] = -change * sign / sent
            moved = -change * sign
            if not now.is_menu or not now.elements:
                return None
            moved_here, pick = self.follow(now, here, target, moved * -sign, axis, direction)
            if pick is not None and not menu_vision.cut(now, moved_here, pick, *direction) and moved >= least:
                break
            notches = min(SCROLL_NOTCHES - sent, max(1, math.ceil(lacking(now, pick, moved) / (moved / sent))))
        log.info("Menu scroll %s: %d notches, %d px", "sideways" if axis == 0 else "up or down", sent * sign, moved)
        if moved <= 0:
            return None
        self.page = now
        return pick or menu_vision.closest(now.elements, self.moved(here, moved * -sign, axis))

    @staticmethod
    def moved(rect, by, axis):
        left, top = rect[0] + (by if axis == 0 else 0), rect[1] + (by if axis else 0)
        return (left, top, rect[2], rect[3])

    def follow(self, now, here, target, by, axis, direction):
        """Where the framed card and the card after it are once the list moved by."""
        moved_here = menu_vision.closest(now.elements, self.moved(here, by, axis))
        if target is not None:
            # The card that was cut off, where the scroll took it.
            return moved_here, menu_vision.closest(now.elements, self.moved(target, by, axis))
        after = menu_vision.next_element(now.elements, moved_here, *direction)
        if after is None or not menu_vision.lined_up(moved_here, after, *direction):
            return moved_here, None
        return moved_here, after

    def glide(self, look, wait, rect):
        """The page once a scrolled list stands still: twice in a row, the list in rect hardly
        changed, since a list slowing down at the end of its glide moves little between two looks.
        Pictures are only compared here, never read: reading waits for the list to stop."""
        wait(SCROLL_LOOK)
        page = look()
        still = 0
        for _ in range(SCROLL_LOOKS):
            wait(SCROLL_LOOK)
            now = look()
            still = still + 1 if menu_vision.changed_share(page, now, rect) < SCROLL_STILL else 0
            page = now
            if still >= 2:
                break
        return page

    def select(self, look, tap, wait):
        if self.clock() - self.arrived < NEW_PAGE:
            return
        page, current = self.page, self.current
        now = self.read(look)
        if menu_vision.changed_share(page, now, current[:4]) > .3:
            # Something else is there by now: show it first rather than press it.
            self.hide()
            if now.elements:
                self.show(menu_vision.closest(now.elements, current[:4]))
            return
        self.hide()
        tap(*(round(v) for v in current.centre))
        self.settle(look, wait)

    def back(self, look, tap, wait):
        page = self.read(look)
        target = menu_vision.back_element(page)
        if target is None:
            if page.elements and not self.active:
                self.show(menu_vision.start_element(page))
            raise RuntimeError("No way back found on this page")
        self.hide()
        tap(*(round(v) for v in target.centre))
        if menu_vision.changed_share(page, self.settle(look, wait)) < PAGE_IDLE:
            raise RuntimeError("MyWhoosh did not react")

    def settle(self, look, wait):
        """Wait for the next page to stand still, then show where the frame starts on it."""
        wait(PAGE_CHANGE)
        page = look()
        for _ in range(PAGE_LOOKS):
            wait(PAGE_LOOK)
            now = look()
            still = menu_vision.changed_share(page, now) < STILL
            page = now
            if still:
                break
        if page.is_menu and page.elements:
            self.page = page
            self.show(menu_vision.start_element(page))
            self.arrived = self.clock()
        return page
