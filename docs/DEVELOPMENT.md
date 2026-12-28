# Developing Swift Click

Swift Click is free software under the [GNU General Public License v3.0](../LICENSE). This page is
for people who run it from source, change it or build the installers. The [code map](#code-map) shows
where everything lives; the [design notes](maintainers/design-notes.md) explain past behaviour decisions.

Python 3.12 with PySide6 for the interface, [Bleak](https://github.com/hbldh/bleak) for Bluetooth and
python-zeroconf for the riding app link. Qt and Bluetooth share one asyncio loop through qasync.
The Android app is native Kotlin with Jetpack Compose, in `android/`; the Python code is its
specification, and its pure logic is tested against the same vectors.

## Run from source

Windows, with Python 3.12, from the repository root:

    py -3.12 -m venv .venv
    .venv\Scripts\python -m pip install -r requirements\windows.lock.txt
    .venv\Scripts\python -m swift_click

macOS (Apple Silicon): create `.venv` with Python 3.12, install `requirements/macos.lock.txt`, then run
`.venv/bin/python -m swift_click`.

Options: `--connect` connects the controller and MyWhoosh at start, `--mouse` opens the mouse
positions page, `--panel` serves a status page on http://127.0.0.1:8765. The riding app link can also
run alone: `python -m swift_click.obc.server --service direct_connect` (see `--help`).

Settings and logs go to the per-user folder (`%LOCALAPPDATA%\SwiftClick` on Windows). Set
`SWIFT_CLICK_DATA_DIR` to use a scratch folder instead of your own settings.

## Tests

    python -m unittest discover -s tests -t . -v

Set `QT_QPA_PLATFORM=offscreen` on a machine without a display. The tests need no controller, no
MyWhoosh and send no real input. GitHub Actions runs them on Windows and macOS on every push
(`.github/workflows/verify.yml`), together with a frozen build of each platform.

Android, with JDK 17, from `android/`:

    ./gradlew :core:test :app:testDebugUnitTest :app:assembleDebug

## Conventions

- **Imports** are absolute from the package: `from swift_click.core.settings import ...`. Tests patch
  full module paths, for example `patch("swift_click.ble.controller.CONFIG", ...)`.
- **Bundled files** live in `swift_click/resources` and are read with
  `swift_click.core.paths.resource(...)`; `version()` reads `VERSION`. The frozen app keeps the same
  layout, so no code depends on `__file__`. A new resource must also be listed in `DATAS` in
  `release/SwiftClick.spec` (a test checks that the payload check covers it).
- **User data** is written only under `config_dir()` / `log_dir()`, never next to the code.
- **Text** is written in English in the code; `swift_click/resources/locales/fr.json` holds the
  French strings, applied at run time by `swift_click.core.i18n`.
- **Platform code** stays in `swift_click/system`: Windows through ctypes and UI Automation,
  macOS in `mac_native.py` and `mac_browser.py`.

## Manual tools

`tools/` holds scripts that need real hardware, real windows or a screen: Bluetooth probes
(`ble_probe.py`, `release_ble.py`, `oad_session.py`), focus and window checks, and the screenshot
renderers: `render_public.py` writes the app pictures of the README and guides in `docs/images` (and, with
`--language fr --output <folder>`, the French ones; commit only those a page shows), `render_di2.py` the Di2 screens,
`render_store.py` the Microsoft Store screenshots and logos, `render_banners.py` the website's
link previews (`site/images/og.png`, `site/images/fr/og.png`) and the Facebook group cover, and
`render_animations.py` the press animations as videos. The last three lay pages out in Google
Chrome through Playwright. Run them from the repository root, for example
`python tools/render_public.py`.

## Build the installers

- **Windows:** `release\windows\build.ps1 -Installer` runs the tests, freezes the app with
  PyInstaller (`release/SwiftClick.spec`), compiles the Inno Setup installer
  (`release/windows/SwiftClick.iss`) and verifies the payload and checksums in `dist/`.
  `release\windows\install-local.cmd` builds and installs it on this PC.
- **macOS:** `./release/macos/build.sh` on a Mac with Apple Silicon builds, signs ad hoc and
  packages the `.dmg`. See [maintainers/MACOS.md](maintainers/MACOS.md).

Local builds are unsigned. Releases are built by GitHub Actions: see
[maintainers/RELEASING.md](maintainers/RELEASING.md).

## Code map

A press travels like this: `ble/controller.py` decodes the Bluetooth notification and recognises the
gesture, then looks up its action in the settings. Gears, steering and other riding app buttons go to
the connected app through `obc/server.py`; media keys, shortcuts, clicks and routines go through
`system/`.

```text
swift_click/                    the application · run it with  python -m swift_click
├── __main__.py                 entry point (also of the installed app)
├── app.py                      main window, startup and shutdown, the shared Qt/asyncio loop
├── core/                       shared logic, no interface
│   ├── settings.py             configuration (schema 8): defaults, validation, migrations, actions
│   ├── profiles.py             saved button configurations, each tied to one riding app
│   ├── riding_app.py           the riding app in use (MyWhoosh, Incyclist or TPV), its window and its own actions
│   ├── destinations.py         saved applications and websites, matched by identity or address
│   ├── i18n.py                 English source text, French applied at run time
│   └── paths.py                bundled resources, VERSION, per-user settings and log folders
├── ble/                        the Bluetooth engine
│   ├── controller.py           Zwift Click V1 / right V2: scan, connect, decode buttons,
│   │                           gestures (simple, double, long, hold), reconnection
│   ├── di2.py                  Shimano Di2 link: finds the derailleur, button mode or D-Fly, routes presses
│   ├── etube.py                Di2 protocol: E-TUBE login, button and D-Fly frames, write guard (no Bleak)
│   ├── pairing.py              Bluetooth pairing with the Di2 passkey (Windows)
│   ├── radio.py                Bluetooth off, missing or not allowed, said in words
│   └── oad.py                  optional keep-awake session for the right Click V2 1.2.0
├── obc/                        the riding app link (OpenBikeControl)
│   ├── server.py               network service announced by mDNS; sends each app the buttons it takes
│   ├── direct_connect.py       the same service over Wahoo Direct Connect (TrainingPeaks Virtual)
│   ├── apps.py                 app announcements, display names, protocol UUIDs
│   └── local_http.py           optional status page for developers (--panel)
├── mywhoosh/                   MyWhoosh screen reading
│   ├── junction_vision.py      reads the junction arrows on screen
│   ├── intensity_vision.py     finds the ERG intensity − / + buttons on screen
│   ├── ride_bar.py             opens the ☰ bar and presses U-turn, camera, pause, skip, free ride
│   ├── menu_vision.py          finds what can be pressed on a menu page
│   ├── menu_navigation.py      moves the frame through the menus, selects and goes back
│   └── menu_record.py          keeps the menu pages read, for testing
├── system/                     actions on Windows and macOS
│   ├── window_actions.py       runs actions and routines on windows, tabs and saved clicks
│   ├── window_discovery.py     finds MyWhoosh and media windows
│   ├── destination_check.py    counts the windows and tabs that show a saved destination
│   ├── browser_tabs.py         browser tab control (helper process on Windows, Apple Events on macOS)
│   ├── browser_worker.py       the Windows UI Automation helper, frozen as SwiftClickAccess.exe
│   ├── media_controls.py       media keys
│   ├── keyboard_shortcuts.py   recorded keyboard shortcuts
│   ├── screen_capture.py       screenshots, recordings and the 30-second replay (Qt Multimedia)
│   ├── mouse_controls.py       pointer moves and clicks
│   ├── app_launcher.py         opens installed applications
│   └── mac_native.py, mac_browser.py   macOS backends (Quartz, AppKit, Accessibility)
├── ui/                         the interface
│   ├── desktop.py              pages, button editor, and the Controller, Riding app and Buttons pages
│   ├── rail.py                 side rail: navigation, connection state, session button
│   ├── devices_view.py         controller choice and the Di2 card on the Controller page
│   ├── di2_diagram.py          picture of the Di2 levers with a badge on each switch
│   ├── profiles_view.py        Configuration bar of the Buttons page
│   ├── controls.py · theme.py · icons.py   shared widgets, light/dark colours, painted icons
│   ├── about_view.py · app_support.py      Settings and Help pages, update check
│   ├── updates.py              opt-in daily update check and the new-version notice
│   ├── mouse_view.py · routine_view.py · window_catalog.py · timing_view.py   My actions pages and the gesture timings
│   ├── capture_settings.py · capture_badge.py   capture settings card, on-screen REC badge
│   ├── menu_frame.py           blue frame around the chosen MyWhoosh menu element
│   ├── app_link.py             riding app card, service choice, actions the app accepts
│   └── connection_help.py · language_picker.py · shortcut_dialog.py · …     guides and dialogs
└── resources/                  icons, help screenshots, locales/fr.json, product.json, panel.html

tests/                          unit tests and image fixtures (no hardware needed)
tools/                          manual checks with real hardware or windows, screenshot renderers
release/                        packaging
├── SwiftClick.spec             PyInstaller build, shared by Windows and macOS
├── windows/                    build.ps1, Inno Setup script, installer test,
│                               build-msix.ps1 and msix/ for the Microsoft Store package
├── macos/                      build.sh (app bundle, ad hoc signature, .dmg)
└── *.py                        version resource, payload check, licence notices
requirements/                   base.txt, build.txt and the pinned Windows and macOS locks
docs/                           user guides and images, DEVELOPMENT.md, release-notes/, maintainers/
android/                        Swift Click for Android (Kotlin, Jetpack Compose) · build with  android/gradlew
├── core/                       pure logic, JVM tests: Click and E-TUBE decoding, gestures, OpenBikeControl
│                               and Direct Connect frames, settings
└── app/                        Bluetooth links, network service, ride session (foreground service),
                                screenshots and screen video, the Compose interface
site/                           the website, published on the gh-pages branch
.github/workflows/              verify (every push), release (on a version tag), promote,
                                notify (activity and download alerts to the maintainer)
```
