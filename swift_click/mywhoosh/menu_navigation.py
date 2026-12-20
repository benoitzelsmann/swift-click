"""Moving through MyWhoosh's menus with the controller: a frame shows the element chosen, the
arrows move it, Select presses it and Back presses the page's way back.

Every press looks at the page first and presses only what it found, then looks again. Nothing is
remembered between presses but where the frame is: the page may have moved, scrolled or changed
by itself in the meantime.
"""
import time

from swift_click.mywhoosh import menu_vision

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


class MenuNavigator:
    def __init__(self, highlight=None, clock=time.monotonic):
        # highlight(rect) shows the frame around a screen rectangle; highlight(None) hides it.
        self.highlight = highlight or (lambda rect: None)
        self.clock = clock
        self.current = None  # Element the frame is on
        self.page = None
        self.since = 0.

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

    def press(self, action, look, tap, wait):
        """Carry out menu_up … menu_back. look() gives the window's Page now, tap(x, y) presses a
        screen point and wait(seconds) pauses (both stop when the press is cancelled)."""
        name = action[len("menu_"):]
        if not self.active:
            self.hide()
        try:
            if name == "back":
                return self.back(look, tap, wait)
            if name == "select" and self.active:
                return self.select(look, tap, wait)
            return self.move(MOVES.get(name), look)
        except Exception:
            self.hide()
            raise

    def read(self, look):
        page = look()
        if not page.is_menu:
            raise RuntimeError("No MyWhoosh menu on screen")
        self.page = page
        return page

    def move(self, direction, look):
        before = self.current
        page = self.read(look)
        if not page.elements:
            raise RuntimeError("Nothing to select on this page")
        here = menu_vision.closest(page.elements, before[:4]) if before is not None else None
        if here is None or direction is None:
            # The first press only shows the frame, so the rider sees where it starts.
            target = here or menu_vision.start_element(page)
        else:
            target = menu_vision.next_element(page.elements, here, *direction) or here
        self.show(target)

    def select(self, look, tap, wait):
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
        return page
