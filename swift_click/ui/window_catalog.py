"""Reusable named windows, default targets and read-only automatic discovery."""
import asyncio
import copy
import re
import sys
import time
import uuid
from collections import Counter

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from swift_click.system.browser_tabs import list_tabs, matching_tabs, supported
from swift_click.ui.desktop import card, label, make_page, push
from swift_click.core.destinations import SITES, site_host, website_url
from swift_click.core.i18n import apply_widgets, language, tr
from swift_click.core.settings import role_ref, routine_references
from swift_click.ui.controls import CatalogList, ChoiceGroup, ChoiceScroll, confirm_dialog
from swift_click.ui.icons import application_icon, application_name, icon, paired_icon, site_icon


def tab_site(title):
    return next((site for site in ("YouTube", "Netflix", "Deezer", "Spotify", "Twitch")
                 if site.casefold() in title.casefold()), "")


def address_site(url):
    """Known service behind a website address, e.g. youtube.com → YouTube."""
    try:
        host = site_host(url)
    except (ValueError, UnicodeError):
        return ""
    # The most specific known site first: music.youtube.com is YouTube Music, not YouTube.
    known = sorted(((site_host(address), name) for name, address in SITES.items()), key=lambda entry: -len(entry[0]))
    return next((name for known_host, name in known if host == known_host or host.endswith("." + known_host)), "")


class WindowsPage(QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.rendered_language = None
        self.available = []
        self.ident = None
        self.editing = None
        self.opening = False
        self.role = None
        self.tab_cache = {}
        self.tab_requests = set()
        self.tab_slots = asyncio.Semaphore(3)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        toolbar = QWidget()
        tools = QHBoxLayout(toolbar)
        tools.setContentsMargins(0,0,0,0)
        tools.addWidget(push("Add destination",self.new,True))
        page,body = make_page("Applications and media",action=toolbar)
        layout.addWidget(page)
        surface,box = card()
        box.setContentsMargins(16,12,16,12)
        self.stack = QStackedWidget()
        box.addWidget(self.stack,1)
        body.addWidget(surface,1)
        catalogue = QWidget()
        content = QVBoxLayout(catalogue)
        content.setContentsMargins(0,0,0,0)
        self.saved = CatalogList()
        # Browser tabs show the browser and the site side by side; other entries line up with them.
        self.saved.setIconSize(QSize(66, 30))
        self.saved.setAccessibleName("Saved windows")
        self.saved.currentItemChanged.connect(self.selection)
        self.saved.itemDoubleClicked.connect(self.edit_item)
        from swift_click.ui.controls import CatalogSearch
        self.search = CatalogSearch(self.saved, "Search applications and media")
        content.addWidget(self.search)
        content.addWidget(self.game_card())
        content.addWidget(self.saved,1)
        self.empty = label("Add an app or a website for your routines and media.","muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setMinimumHeight(60)
        content.addWidget(self.empty,1)
        controls = QHBoxLayout()
        self.edit_button = push("Edit",self.edit)
        self.open_button = push("Show",lambda:owner.launch(self.open_selected()))
        self.test_button = push("Test",lambda:owner.launch(self.open_selected(test=True)))
        self.delete_button = push("Delete",self.remove)
        for button in (self.open_button,self.test_button,self.edit_button,self.delete_button):
            controls.addWidget(button)
        controls.addStretch()
        content.addLayout(controls)
        self.stack.addWidget(catalogue)
        editor = QWidget()
        edit = QVBoxLayout(editor)
        edit.setContentsMargins(0,0,0,0)
        edit.setSpacing(10)
        # Two ways to add a destination: pick a window that is open now, or set up a website.
        self.source = ChoiceGroup(translate=True)
        self.source.addItem("Choose an open window", "open")
        self.source.addItem("Set up a website", "website")
        self.source.setAccessibleName("How to add the destination")
        self.source.buttons[0].setIcon(icon("window"))
        self.source.buttons[1].setIcon(icon("globe"))
        self.source.currentIndexChanged.connect(self.update_source)
        edit.addWidget(self.source)
        self.source_hint = label("", "muted")
        edit.addWidget(self.source_hint)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Window name")
        self.name.setAccessibleName("Window name")
        self.name.setMaxLength(60)
        self.name.textChanged.connect(self.update_save)
        edit.addWidget(self.name)
        self.kind = ChoiceGroup(translate=True)
        self.kind.addItem("Application", "application")
        self.kind.addItem("Browser tab", "website")
        self.kind.setAccessibleName("Destination type")
        self.kind.currentIndexChanged.connect(self.update_kind)
        # Worked out from the choices: a window, or a website found by its address.
        self.kind.hide()
        edit.addWidget(self.kind)
        self.site_fields = QWidget()
        site_row = QVBoxLayout(self.site_fields)
        site_row.setContentsMargins(0, 0, 0, 0)
        self.preset = ChoiceGroup()
        self.preset.addItem("Custom website", "")
        # The one chip that is not a site's name follows the interface language.
        self.preset.buttons[0].setProperty("i18nUserText", False)
        for name, url in SITES.items():
            self.preset.addItem(name, url)
            self.preset.buttons[-1].setIcon(site_icon(name))
            self.preset.buttons[-1].setIconSize(QSize(18, 18))
        self.url = QLineEdit()
        self.url.setPlaceholderText("https://www.youtube.com/")
        self.url.setAccessibleName("Website address")
        self.url.setMaxLength(2048)
        self.preset.currentIndexChanged.connect(self.choose_preset)
        self.url.textChanged.connect(self.update_save)
        site_row.addWidget(ChoiceScroll(self.preset))
        site_row.addWidget(self.url)
        edit.addWidget(self.site_fields)
        self.site_fields.hide()
        columns = QHBoxLayout()
        columns.setSpacing(14)
        open_windows = QVBoxLayout()
        heading = QHBoxLayout()
        self.list_heading = label("Open windows",size=16)
        heading.addWidget(self.list_heading,1)
        heading.addWidget(push("Refresh",self.refresh_choices))
        open_windows.addLayout(heading)
        self.list = CatalogList()
        self.list.setAccessibleName("Open windows")
        self.list.currentRowChanged.connect(self.chosen)
        self.list.itemClicked.connect(lambda _: self.show_tabs())
        open_windows.addWidget(self.list,1)
        columns.addLayout(open_windows,1)
        self.tab_panel = QWidget()
        tabs = QVBoxLayout(self.tab_panel)
        tabs.setContentsMargins(0,0,0,0)
        tab_heading = label("Which tab?",size=16)
        tab_heading.setMinimumHeight(36)
        tabs.addWidget(tab_heading)
        self.tab_choices = CatalogList()
        self.tab_choices.setAccessibleName("Browser tabs")
        self.tab_choices.itemClicked.connect(self.chosen_tab)
        self.tab_choices.itemActivated.connect(self.chosen_tab)
        tabs.addWidget(self.tab_choices,1)
        self.tab_status = label("","muted")
        self.tab_status.setProperty("i18nUserText",True)
        tabs.addWidget(self.tab_status)
        self.tab_match = QLineEdit()
        self.tab_match.setPlaceholderText("Tab title contains")
        self.tab_match.setAccessibleName("Tab title contains")
        self.tab_match.setMaxLength(300)
        self.tab_match.textChanged.connect(self.sync_tab_selection)
        self.tab_match.hide()
        tabs.addWidget(self.tab_match)
        columns.addWidget(self.tab_panel,1)
        edit.addLayout(columns,1)
        self.tab_panel.hide()
        buttons = QHBoxLayout()
        buttons.addWidget(push("Cancel",self.finish))
        buttons.addStretch()
        self.select_button = push("Save window",self.select,True)
        buttons.addWidget(self.select_button)
        edit.addLayout(buttons)
        self.stack.addWidget(editor)
        self.status = label("","muted")
        self.status.setProperty("i18nUserText",True)
        self.status.hide()
        box.addWidget(self.status)
        self.result = label("","muted")
        self.result.hide()
        box.addWidget(self.result)

    def set_result(self, message):
        self.result.setText(tr(message))
        self.result.setVisible(bool(message))

    def update_kind(self, *_):
        if hasattr(self, 'select_button'):
            self.update_save()

    def update_source(self, *_):
        """Open window: every open window, a browser shows its tabs. Website: an address and a browser."""
        if not hasattr(self, 'select_button'):
            return
        website = self.source.currentData() == 'website'
        self.site_fields.setVisible(website)
        self.list_heading.setText("Browser" if website else "Open windows")
        self.source_hint.setText(
            "Pick a service or type its address, then the browser that opens it. Swift Click finds "
            "the tab by its address, even after the browser restarts." if website else
            "Click the window to use. For a browser, then pick the tab.")
        apply_widgets(self.list_heading)
        apply_widgets(self.source_hint)
        self.kind.setCurrentIndex(self.kind.findData('website' if website else 'application'))
        self.show_browsers_only()
        self.show_tabs()
        self.update_save()

    def show_browsers_only(self):
        """A browser tab lives in a browser: the other open windows step aside while one is chosen."""
        if not hasattr(self, 'list'):
            return
        website = hasattr(self, 'source') and self.source.currentData() == 'website'
        for row, window in enumerate(getattr(self, 'available', [])[:self.list.count()]):
            self.list.item(row).setHidden(website and not supported(window.path))
            if row == self.list.currentRow() and self.list.item(row).isHidden():
                # Out of sight, it must not stay the one that is saved.
                self.list.setCurrentRow(-1)

    def choose_preset(self, *_):
        if self.preset.currentData():
            self.url.setText(self.preset.currentData())
            if not self.name.isModified():
                self.name.setText(self.preset.currentText())

    def reload(self, selected=None):
        self.rendered_language = language()
        selected = selected or self.ident
        cfg = self.owner.controller.config
        self.saved.blockSignals(True)
        self.saved.clear()
        try:
            live = self.owner.controller.windows.native.list()
        except (RuntimeError,OSError):
            live = []
        self.live = live
        self.refresh_game(live)
        from swift_click.core import riding_app
        for ident,target in cfg["windows"].items():
            if riding_app.any_app_path(target.get("path", "")):
                continue  # shown on its own card above the list
            try:
                self.owner.controller.windows.target(ident,cfg,live)
                state = tr("Available")
            except RuntimeError:
                state = tr("Not open")
            if target.get('kind') == 'website' and state == tr("Available"):
                state = tr(self.site_state(target, live))
            detail = state
            match = target.get("tab_match")
            site = None
            if target.get('kind') == 'website' or match:
                # A browser tab: the browser's logo, then the site's.
                site = address_site(target['url']) if target.get('kind') == 'website' else tab_site(match)
                where = site_host(target['url']) if target.get('kind') == 'website' else (site or match[:48])
                detail = (state + " · " + tr("{browser} tab").format(browser=tr(application_name(target["path"])))
                          + " · " + where)
            if target.get('needs_review'):
                detail = tr("Needs review: choose a website or application")
            name = target["name"]
            if len(name) > 32 and name == target["title"][:60].strip() and not match:
                name = tr(application_name(target["path"]))
            self.saved.addItem(name+"\n"+detail)
            item = self.saved.item(self.saved.count()-1)
            browser = application_icon(target["path"])
            item.setIcon(paired_icon(browser, site_icon(site)) if site is not None else paired_icon(browser))
            item.setData(Qt.ItemDataRole.UserRole,ident)
            if ident == selected:
                self.saved.setCurrentItem(item)
        self.saved.blockSignals(False)
        self.search.apply_filter()
        self.empty.setVisible(not self.saved.count())
        self.saved.setVisible(bool(self.saved.count()))
        self.selection(self.saved.currentItem())

    def game_card(self):
        """The riding app heads the page, apart from the list: it is always found by itself."""
        from PySide6.QtWidgets import QFrame
        frame = QFrame()
        frame.setObjectName("gameCard")
        row = QHBoxLayout(frame)
        row.setContentsMargins(14, 10, 14, 10)
        row.setSpacing(12)
        self.game_logo = QLabel()
        self.game_logo.setFixedSize(36, 36)
        row.addWidget(self.game_logo)
        text = QVBoxLayout()
        text.setSpacing(2)
        self.game_name = label("", size=15)
        self.game_state = label("", "muted")
        text.addWidget(self.game_name)
        text.addWidget(self.game_state)
        row.addLayout(text, 1)
        self.game_open = push("Open", lambda: self.owner.launch(self.owner.open_riding_app()))
        row.addWidget(self.game_open, 0, Qt.AlignmentFlag.AlignVCenter)
        return frame

    def refresh_game(self, live):
        from swift_click.core import riding_app
        from swift_click.ui.icons import app_logo
        name = riding_app.name()
        self.game_logo.setPixmap(app_logo().pixmap(QSize(36, 36)))
        self.game_name.setText(name)
        running = any(riding_app.is_app_path(win.path) for win in live)
        self.game_state.setText(tr("Riding app") + " · " + tr("Available" if running else "Not open")
                                + " · " + tr("Always found by itself"))
        self.game_open.setText(tr("Open {app}").format(app=name))
        self.game_open.setVisible(not running)

    def site_state(self, target, live):
        """Open only when a tab of the browser shows the site; the tabs are read in the background."""
        from swift_click.system.destination_check import shows_site, site_words
        browsers = [win for win in live if win.path.casefold() == target["path"].casefold() and win.handle]
        words = site_words(target["url"])
        unread = False
        for win in browsers:
            entry = self.tab_cache.get((win.handle, win.path))
            if entry is None:
                unread = True
                continue
            if any(shows_site(tab["title"], words) for tab in entry[1]):
                return "Open in a tab"
        return "Checking…" if unread else "Not open"

    def selection(self, item, _previous=None):
        self.ident = item.data(Qt.ItemDataRole.UserRole) if item else None
        for button in (self.edit_button,self.open_button,self.test_button,self.delete_button):
            button.setEnabled(bool(self.ident) and not self.opening)
            button.setVisible(bool(self.saved.count()))

    def showEvent(self, event):
        super().showEvent(event)
        self.tab_cache.clear()
        self.reload()
        self.preload_tabs(getattr(self, "live", []))

    def edit_item(self, item):
        self.selection(item)
        self.edit()

    def new(self):
        self.editing = None
        self.name.clear()
        self.set_result("")
        self.role = None
        self.tab_match.clear()
        self.kind.setCurrentIndex(0)
        self.url.clear()
        self.preset.setCurrentIndex(0)
        self.populate()
        self.source.setCurrentIndex(0)
        self.update_source()
        self.stack.setCurrentIndex(1)

    def edit(self):
        if not self.ident or self.opening:
            return
        self.editing = self.ident
        self.set_result("")
        target = self.owner.controller.config["windows"][self.ident]
        self.kind.setCurrentIndex(1 if target.get('kind') in ('website', 'legacy') else 0)
        self.source.setCurrentIndex(1 if target.get('kind') in ('website', 'legacy') else 0)
        self.update_source()
        self.kind.setCurrentIndex(1 if target.get('kind') in ('website', 'legacy') else 0)
        self.url.setText(target.get('url', ''))
        # Show the service this address belongs to, without renaming the destination.
        blocked = self.preset.blockSignals(True)
        self.preset.setCurrentIndex(max(0, self.preset.findData(target.get('url', ''))))
        self.preset.blockSignals(blocked)
        self.name.setText(target["name"])
        self.role = next((r for r in ("mywhoosh","video") if role_ref(self.owner.controller.config,r) == self.ident),None)
        self.populate()
        try:
            window = self.owner.controller.windows.target(self.editing, self.owner.controller.config, self.available)
            self.list.setCurrentRow(self.available.index(window))
        except RuntimeError:
            pass
        self.tab_match.setText(target.get('tab_match',''))
        self.stack.setCurrentIndex(1)
        self.show_tabs()
        self.update_save()

    def choose_role(self, role):
        """Also used when jumping here to prepare a default target."""
        ident = role_ref(self.owner.controller.config,role)
        if ident in self.owner.controller.config["windows"]:
            self.ident = ident
            self.edit()
        else:
            self.new()
            self.role = role
            from swift_click.core import riding_app
            self.name.setText(riding_app.name() if role == "mywhoosh" else tr("Media"))

    def populate(self):
        self.available = self.owner.controller.windows.native.list()
        # Browser applications can be configured even when no window is open.
        import os
        from pathlib import Path

        from swift_click.system.window_actions import Window
        if sys.platform == 'darwin':
            from swift_click.system.mac_browser import DEFAULT_BROWSERS
            installed = [Path(p) for p in DEFAULT_BROWSERS]
        else:
            installed = [Path(base) / relative for base, relative in (
                (os.environ.get('ProgramFiles(x86)', ''), 'Microsoft/Edge/Application/msedge.exe'),
                (os.environ.get('ProgramFiles', ''), 'Google/Chrome/Application/chrome.exe'),
                (os.environ.get('LOCALAPPDATA', ''), 'Google/Chrome/Application/chrome.exe'),
                (os.environ.get('ProgramFiles', ''), 'BraveSoftware/Brave-Browser/Application/brave.exe'),
                (os.environ.get('LOCALAPPDATA', ''), 'Vivaldi/Application/vivaldi.exe'),
                (os.environ.get('LOCALAPPDATA', ''), 'Programs/Opera/opera.exe'))]
        for path in installed:
            if path.exists() and not any(w.path.casefold() == str(path).casefold() for w in self.available):
                self.available.append(Window(0, str(path), application_name(str(path))))
        self.list.clear()
        names = [tr(application_name(window.path)) for window in self.available]
        totals = Counter(names)
        sequence = Counter()
        for window, name in zip(self.available, names):
            sequence[name] += 1
            self.list.addItem(f"{name} {sequence[name]}" if totals[name] > 1 else name)
            item = self.list.item(self.list.count()-1)
            item.setIcon(application_icon(window.path))
            item.setData(Qt.ItemDataRole.AccessibleDescriptionRole, window.title)
            if totals[name] > 1:
                item.setToolTip(window.title)
        self.show_browsers_only()
        self.preload_tabs(self.available)
        self.update_save()

    def refresh_choices(self):
        index = self.list.currentRow()
        window = self.available[index] if index >= 0 else None
        match = self.tab_match.text()
        self.tab_cache.clear()
        self.populate()
        if window is None:
            self.tab_match.setText(match)
        else:
            for index, candidate in enumerate(self.available):
                if candidate.handle == window.handle and candidate.path == window.path:
                    self.list.setCurrentRow(index)
                    self.tab_match.setText(match)
                    break
        self.show_tabs()

    def chosen(self, index):
        if index >= 0:
            self.tab_match.clear()
            if self.source.currentData() == 'open':
                # A new window starts as itself; picking one of its tabs may make it a website.
                self.kind.setCurrentIndex(self.kind.findData('application'))
                self.url.clear()
                self.set_result("")
            if not self.name.text().strip() or (not self.editing and not self.name.isModified() and not self.role):
                self.name.setText(self.list.item(index).text())
        self.show_tabs()
        self.update_save()

    def preload_tabs(self, windows):
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return
        now = time.monotonic()
        for key, entry in list(self.tab_cache.items()):
            if entry[0] <= now:
                del self.tab_cache[key]
        for window in windows:
            key = (window.handle, window.path)
            if window.handle and supported(window.path) and key not in self.tab_cache and key not in self.tab_requests:
                self.tab_requests.add(key)
                self.owner.launch(self.read_tabs(key))

    async def read_tabs(self, key):
        tabs, error = [], ""
        try:
            async with self.tab_slots:
                tabs = await asyncio.to_thread(list_tabs, key[0])
        except (RuntimeError, OSError) as exc:
            error = str(exc)
        finally:
            self.tab_requests.discard(key)
        self.tab_cache[key] = (time.monotonic() + 20, tabs, error)
        if self.stack.currentIndex() == 0 and any(target.get('kind') == 'website'
                                                  for target in self.owner.controller.config["windows"].values()):
            self.reload()
        index = self.list.currentRow()
        if self.stack.currentIndex() == 1 and index >= 0:
            window = self.available[index]
            if key == (window.handle, window.path):
                self.show_tabs()

    def show_tabs(self):
        index = self.list.currentRow()
        window = self.available[index] if index >= 0 else None
        saved = self.owner.controller.config["windows"].get(self.editing, {})
        path = window.path if window else saved.get("path", "")
        self.tab_panel.hide()
        self.tab_choices.clear()
        # In "open window" mode a browser shows its tabs at once; a website is set by its address.
        if not supported(path) or self.source.currentData() != 'open' or not (window and window.handle):
            return
        self.tab_panel.show()
        self.tab_choices.addItem(tr("Entire window"))
        self.tab_choices.item(0).setIcon(icon("window"))
        self.tab_choices.item(0).setData(Qt.ItemDataRole.UserRole, "")
        if window:
            self.preload_tabs([window])
            _, tabs, error = self.tab_cache.get((window.handle, window.path), (0, [], "Reading browser tabs…"))
        else:
            tabs, error = [], "Window is not open"
        for tab in tabs:
            title = tab["title"]
            site = tab_site(title)
            text = re.sub(r"^\(\d+\)\s*", "", title)
            if site and len(matching_tabs(tabs, site)) == 1:
                text = site
            self.tab_choices.addItem(text if len(text) <= 48 else text[:47].rstrip() + "…")
            item = self.tab_choices.item(self.tab_choices.count() - 1)
            item.setData(Qt.ItemDataRole.UserRole, title)
            item.setData(Qt.ItemDataRole.AccessibleDescriptionRole, title)
        self.tab_status.setText(tr(error))
        self.tab_status.setVisible(bool(error))
        self.tab_match.hide()  # internal: the chosen tab is shown selected in the list
        self.sync_tab_selection()

    def sync_tab_selection(self, *_):
        match = self.tab_match.text().strip()
        choices = [self.tab_choices.item(i) for i in range(self.tab_choices.count())]
        if not choices:
            return
        matching = [item for item in choices[1:]
                    if match.casefold() in item.data(Qt.ItemDataRole.UserRole).casefold()] if match else choices[:1]
        self.tab_choices.setCurrentItem(matching[0] if len(matching) == 1 else None)

    def chosen_tab(self,item,_previous=None):
        title = item.data(Qt.ItemDataRole.UserRole)
        if not title:
            self.tab_match.clear()
            self.tab_match.hide()
            self.kind.setCurrentIndex(self.kind.findData('application'))
            self.url.clear()
            self.set_result("")
            index = self.list.currentRow()
            if index >= 0 and not self.editing and not self.name.isModified() and not self.role:
                self.name.setText(self.list.item(index).text())
            return
        needle = tab_site(title) or title
        choices = [{"title": self.tab_choices.item(i).data(Qt.ItemDataRole.UserRole)}
                   for i in range(1, self.tab_choices.count())]
        if len(matching_tabs(choices, needle)) != 1:
            needle = title
        self.tab_match.setText(needle)
        if not self.editing and not self.name.isModified():
            self.name.setText(item.text()[:60])
        # A tab of a known service becomes a website destination: found by address later,
        # so a new video title or a restarted browser does not break it.
        url = SITES.get(tab_site(title))
        if url:
            self.kind.setCurrentIndex(self.kind.findData('website'))
            self.preset.setCurrentIndex(max(0, self.preset.findData(url)))
            self.url.setText(url)
            self.set_result("")
        else:
            # An unknown site: its address is needed to find the tab again later.
            self.kind.setCurrentIndex(self.kind.findData('website'))
            self.url.clear()
            self.site_fields.show()
            self.url.setFocus()
            self.set_result("Type this site's address so Swift Click can find its tab again")
        self.update_save()

    def update_save(self, *_):
        self.select_button.setEnabled(bool(self.name.text().strip()) and (self.list.currentRow() >= 0 or self.editing is not None)
                                      and (self.kind.currentData() != 'website' or bool(self.url.text().strip())))

    def inferred_role(self, cfg, window):
        """MyWhoosh is the game target; the first media destination becomes the media target."""
        if self.role:
            return self.role
        from swift_click.core import riding_app
        path = window.path if window else cfg["windows"].get(self.editing, {}).get("path", "")
        if riding_app.is_app_path(path):
            return "mywhoosh"
        return None  # the media window is found when an action needs it

    def select(self):
        cfg = copy.deepcopy(self.owner.controller.config)
        index = self.list.currentRow()
        self.role = self.inferred_role(cfg, self.available[index] if index >= 0 else None)
        ident = self.editing or (self.role if self.role and self.role not in cfg["windows"] else str(uuid.uuid4()))
        index = self.list.currentRow()
        target = copy.deepcopy(cfg["windows"].get(ident,{}))
        window = self.available[index] if index >= 0 else None
        if window:
            other_role = "video" if self.role == "mywhoosh" else "mywhoosh"
            other = cfg["windows"].get(role_ref(cfg,other_role)) if self.role else None
            if other and other["path"].casefold() == window.path.casefold() and other["title"] == window.title:
                self.set_result("Choose two different windows")
                return
            target = dict(window.identity(),name=self.name.text().strip())
            if window.app_id:
                target["app_id"] = window.app_id
        else:
            target["name"] = self.name.text().strip()
        target.pop('tab_match',None)
        target.pop('needs_review', None)
        target.pop('url', None)
        target['kind'] = self.kind.currentData()
        if target['kind'] == 'website':
            try:
                target['url'] = website_url(self.url.text())
            except ValueError as exc:
                self.set_result(str(exc))
                return
        cfg["windows"][ident] = target
        for role,ref in list(cfg["window_roles"].items()):
            if ref == ident:
                cfg["window_roles"][role] = None
        if self.role:
            cfg["window_roles"][self.role] = ident
        try:
            self.owner.controller.save(cfg)
            if window and window.handle:
                self.owner.controller.windows.select(ident,window)
            self.ident = ident
            self.finish()
        except (RuntimeError,ValueError,OSError) as exc:
            self.set_result(str(exc))

    def finish(self):
        self.stack.setCurrentIndex(0)
        self.reload(self.ident)

    async def open_selected(self, *, test=False):
        if self.opening or not self.ident:
            return
        cfg = copy.deepcopy(self.owner.controller.config)
        cfg["routines"]["preview"] = {"name":"Show","return":test,"steps":[{"action":"activate" if test else "open","window_id":self.ident}]}
        self.opening = True
        self.selection(self.saved.currentItem())
        self.open_button.setText("Opening…")
        try:
            completed = await self.owner.controller.windows.run({"action":"routine","routine_id":"preview"},cfg)
            self.set_result("Action completed" if completed else "Cancelled")
        except (RuntimeError,OSError) as exc:
            self.set_result(str(exc))
        finally:
            self.opening = False
            self.open_button.setText("Show")
            self.reload(self.ident)

    def remove(self):
        if not self.ident:
            return
        cfg = copy.deepcopy(self.owner.controller.config)
        affected = [r["name"] for r in cfg["routines"].values() if routine_references(r,cfg,window_id=self.ident)]
        text = tr("Delete this window?")
        if affected:
            text += "\n"+tr("These routines will need a new target:")+"\n"+"\n".join(affected)
        if not confirm_dialog(self,"Delete window",text,accept="Delete"):
            return
        for routine in cfg["routines"].values():
            for step in routine["steps"]:
                for field in ("window_id","other_window_id"):
                    if step.get(field) == self.ident:
                        step[field] = None
        del cfg["windows"][self.ident]
        for point in cfg["positions"].values():
            if point.get("window_id") == self.ident:
                point.pop("window_id")
        cfg["window_roles"] = {r:ref if ref != self.ident else None for r,ref in cfg["window_roles"].items()}
        self.owner.controller.windows.session.pop(self.ident,None)
        try:
            self.owner.controller.save(cfg)
            self.ident = None
            self.reload()
        except (ValueError,OSError) as exc:
            self.set_result(str(exc))
