# Design notes and version history

Behaviour decisions recorded release by release, kept for maintainers. For the code layout see
the [code map](../DEVELOPMENT.md#code-map); for day-to-day development see [DEVELOPMENT.md](../DEVELOPMENT.md).

## Product overview

Windows and macOS (Apple Silicon) app connecting the **right-hand Zwift Click V2** or a **Zwift Click V1**
to MyWhoosh, media controls and named mouse targets. The interface supports English and French: the language is
asked at first launch and can be changed under Settings. The installer is in English.
Choose the controller on the Controller page (Zwift Click, Shimano Di2 or Both; the card's settings button opens Auto-detect, Click V1 or Click V2 right side); **Forget this
controller** clears the saved one. Every controller card is built alike (card_parts.py): Guide, Settings and Connect
at the top right, the everyday option, a settings tray opened in place and the Button input line at its foot. Guides open
in a panel at the page's right edge, over the page when the window is too narrow for both. Click V1 support (+ and −) uses manufacturer
byte 0x09 and the 0x37 ClickKeyPadStatus message; it was checked on a Mac on 2026-12-08, and
keep-awake/idle reconnection stay Click V2 only.

The left-hand Click V2 (0x0B) is not supported: it stays locked until the Zwift app has its
challenge signed by Zwift's server with a Zwift account, renewed about every 24 hours. The
signature is asymmetric, so it cannot be produced offline; Swift Click explains this when only a
left pod is found. Play and Ride controls are not supported either.

Swift Click started with a simple problem: smart trainers are often bundled with
Zwift controls, but using the hardware should not require a Zwift subscription.
MyWhoosh provides a free riding option; this app bridges the right controller to
its OpenBikeControl connection. The [README](../../README.md) explains the motivation.

## Threads, cancellation and keep-awake

- The interface, Bluetooth and the riding app link share one qasync loop. Actions on windows, the
  mouse and the keyboard run in a thread, so the loop stays responsive. Each press carries a
  cancellation signal: a lost Bluetooth link or quitting cancels held repeats and pending actions.
- The Windows mouse hook lives for one click only (`PhysicalMouse` in
  `swift_click/system/mouse_controls.py`). It tells real mouse movement from injected movement.
- Keep-awake is limited to the right Click V2 with firmware 1.2.0, once the rider has agreed. Each
  session opened can erase the firmware's secondary slot; no image block or activation command is
  sent. The controller ends a session about 15 s after it opens (reply `08 05`) but stays awake while
  its status is read every 15 s. Version 4.0 below says why a new session opens every three minutes.
- If a session cannot be opened, preventive reconnection (`idle_recovery_s`) takes over. When Swift
  Click disconnects, it cancels the session and waits for the confirmation; if the link had dropped,
  it reconnects for that, for 12 s at most.
- The sequence was first measured for ten minutes on a real controller. Long-term wear of the
  secondary slot has not been measured.

## Version 4.3: every OpenBikeControl app on the network

Commands no longer go to MyWhoosh only: every connected app that names itself (message 0x04)
receives the buttons it announces (`swift_click/obc/`, moved from `swift_click/mywhoosh/`, which now
holds only the junction and ERG screen reading). TrainingPeaks Virtual does not use the
OpenBikeControl mDNS service but Wahoo Direct Connect (`_wahoo-fitness-tnp._tcp`), which tunnels
the OpenBikeControl GATT service over TCP (`swift_click/obc/direct_connect.py`). MyWhoosh also lists
Direct Connect trainers, so only one service is announced at a time: asked at first launch,
changed on the Riding app page, stored in `interface.ini` as `link/service`. Existing installations
keep the OpenBikeControl service; `controller.json` is unchanged (no new schema), and 14 riding
app actions (`OBC_ACTIONS`) were added to `ACTIONS`. The action picker shows them only when the
connected app, or the last one seen (`apps/<service>/buttons`), accepts them. Known apps keep their
slot when the service is full; an app restarting on the same device replaces its old link.

## Version 4.3: Shimano Di2 (experimental)

A second controller beside the Click (`swift_click/ble/di2.py`, `etube.py`, `pairing.py`). Settings
schema 7 adds `devices` (click, di2 or both), a `di2` block (address, name, input, passkey) and the keys
`di2_<side>_<switch>` (outer, inner, hood; the satellite keys `_sat` of the first 4.3 builds are dropped on load) and `di2_ch1` to `di2_ch4`. The Di2 has its own router
(`Controller.di2_router`) so its held keys never mix with the Click's, and both feed the same `emit`,
hence the one riding app in use.

- Button mode logs in to Shimano's E-TUBE service (two-step AES-128 challenge on 0x2AF3/0x2AF4, the
  passkey completes the first key) and opens E-TUBE's own session. The rear derailleur does not shift
  while that session is open (Shimano dealer manual); this is by design and is stated in the interface.
- Every write goes through `etube.guard_write()`: only the login and the session opener, and a switch
  assignment prefix (`00 13 41 20`) is refused outright. Do not add writes.
- D-Fly reads 0x2AC2 (channel events classified by the Di2) and keeps shifting. A wired 11-speed system
  (EWWU, firmware 4.7.x) is forced to D-Fly.
- Windows needs an encrypted link: `pairing.py` pairs with the passkey through WinRT when an access fails
  with an authentication error; macOS prompts on its own.
- **Checked on a bike** (Ultegra RD-R8150, firmware 4.1.0.0, 2026-12-10): D-Fly frames on 0x2AC2 decode
  as expected, with no login. Button mode's login writes to 0x2AF3 get ATT error 0x80 (E-TUBE PROJECT's
  too), yet the derailleur still checks them and answers `10 01 01` / `10 01 02` by indication, so
  `di2.py` reads that verdict instead of stopping at the write error: the login reaches the passkey check.
- **Checked on a bike** (RD-R8150 with Dura-Ace levers, 2026-12-16, from an E-TUBE PROJECT HCI log and a
  replay): the button frame on 0x2AF9 is `33 41 18`, side (01 right), four switch bytes, `01 ff`. The
  derailleur only sends it after E-TUBE's `00 0c 01` on 0x2AFA. Stopping the opener there left the
  derailleur unable to shift after Swift Click disconnected (E-TUBE PROJECT had to connect to bring
  shifting back), so the opener is now everything E-TUBE sends by itself on connecting (two HCI logs
  agree), with its pauses, and Disconnect or quitting first sends its last command, `00 06 00`. Checked
  on the bike: shifting comes back after Disconnect. Byte order: big paddle, small paddle, an unused third byte (satellites, left out on purpose),
  hood-top button. Top three bits: 0 pressed, 2 released, 4 held (repeated about every 0.1 s), 7 idle. The Di2 protocol facts come from public
  documentation only; no code was reused.

## Version 4.1

A **Capture** action category: Screenshot, Start / stop recording and Save last 30 seconds, on
Simple, Double and Long presses. Qt Multimedia does the capture (`swift_click/system/screen_capture.py`),
so no Game Bar or other program is needed: the MyWhoosh window, even when covered, or the screen
showing it; MP4 without sound; the last 30 seconds are kept in memory at 720p only while that
action is assigned to an enabled press and the controller session runs. A REC badge
(`swift_click/ui/capture_badge.py`) is excluded from the captures. The folder is asked the first
time a Capture action is assigned (Settings → Screenshots and recordings).

Released as 4.1.0 on 2026-12-06 (beta, then promoted). After the tag, `main` gained junction and
ERG detection at any Windows display scale, the Microsoft Store package
(docs/maintainers/MICROSOFT_STORE.md; `store_package()` hides every GitHub update prompt) and an
opt-in daily update check with a new-version notice (`swift_click/ui/updates.py`).

## Version 4.0

Help (formerly Settings → Contact) shows a **Support Swift Click** card (colour coffee mug drawn by
`swift_click/ui/icons.py` (`coffee_pixmap`), same drawing as `site/images/coffee.svg`) with a *Buy me a coffee* button when
`product.json` holds an `https://` `donate` link (Ko-fi today); without one the card is
hidden. The README, the website and `.github/FUNDING.yml` carry the same Ko-fi link. The 3.7.0 beta binaries do
not include the button.

Continuous hold on a website video (YouTube in Edge or Chrome) checks the site once per
press, then only that the video still has focus: re-reading the browser tabs at every
repeat was slow and failed in fullscreen, where the tab strip is hidden. A fullscreen
browser is accepted when this session already verified the site in that window or its
caption names the service. Error messages no longer freeze Bluetooth input and the
MyWhoosh link. Keep-awake opened one session per Connect, never reopening it every three
minutes; preventive reconnection took over when it ended. 4.3 reopens it every three minutes
again (`OAD_RENEW_S`): on the bike, preventive reconnection alone dropped the Click for about
6 s every 52 s. A client that does not
identify within 10 s is closed, and a full server makes room by closing a client that is
not MyWhoosh. macOS builds use `requirements/macos.lock.txt` and ship the license notices.

Published on 2026-12-02 as a GitHub prerelease for Windows and macOS (Apple Silicon)
(docs/release-notes/4.0.0-beta.md), then promoted without a rebuild to the stable release
that replaces 3.5.0 with the Promote release workflow (RELEASING.md). The stable
notes, docs/release-notes/4.0.0.md, address 3.5.0 users: upgrade over 3.5, `controller.pre-v6.json`
and the way back. Record the Mac checks in docs/maintainers/MACOS.md.

## Version 3.7 — beta

Published as the final beta before a stable 3.7, which never came: its changes went into 4.0.
For Windows and macOS (Apple Silicon). No new feature:
the MyWhoosh link falls back to a free port when 8080 is taken, reports the real cause of a
failed start and retries with a growing delay; another device can no longer disconnect the
game; closing always finishes within 30 seconds; unhandled errors reach the log; the
interface refreshes on change instead of ten times a second; the local status page needs
`--panel`. Not yet checked with a real controller, MyWhoosh or a Mac: see
docs/release-notes/3.7.0-beta.md and docs/maintainers/MACOS.md.

## Version 3.6 — beta

Published as a GitHub prerelease, like 3.5.1 and 3.7.0: 3.5.0 is still the latest stable
release offered by Check for updates. Controller choice and Forget under
Connections; Click V1 photo in the button editor (+ above, − below); Keyboard action
category recording a Windows shortcut (modifiers plus one virtual-key code, replayed with
SendInput by `swift_click/system/keyboard_shortcuts.py`, recorded in `swift_click/ui/shortcut_dialog.py`); language asked at
first launch. Assignments for all six buttons are kept when switching controllers; + is
shared. The public Connections screenshot is rendered by `tools/render_public.py`.

## Version 3.1

MyWhoosh directions use the OpenBikeControl Left/Right buttons when MyWhoosh announces
them, so they no longer depend on keyboard focus; the A / D keys remain a fallback under
Settings → General → Advanced controls. Gear changes are not delayed behind a held direction.
The link recovers after sleep or a network change, and Restore MyWhoosh link reconnects
without touching Bluetooth. Switching to a medium never minimizes MyWhoosh.
Actions → Applications and media saves applications and websites; websites are found by
address, not by video title. Windows 10 22H2 x64 is supported. Configuration schema 5 keeps
a controller.pre-v5.json backup.

## Version 3.0

Light, Dark and System appearances share semantic colors, adaptive Qt icons and
a consistent layout inspired by Apple Human Interface Guidelines. No additional
runtime library is required. Saved windows, positions and routines can be searched;
routines can be duplicated. Settings can be exported and restored with recovery
copies. Updates are checked on demand, and Contact can copy a minimal technical
report without saved target names, paths or Bluetooth addresses.

See [deployment](../DEPLOYMENT.md) and [releasing](RELEASING.md) for the
per-user Windows installer, integrity checks and release workflow.

## Use

Install the Windows Setup.exe or the Mac disk image, then open Swift Click. Start a session from the
bottom of the side rail, which also shows what is connected. The Controller and Riding app pages
provide status and illustrated guides, Help the troubleshooting. Buttons configures assignments
and gesture timings. My actions groups
Mouse positions, Applications and media and Routines in that order, so targets are prepared before use.
The rail (`swift_click/ui/rail.py`) folds to icons under 900 px; the minimum window is 760 px wide.
Button-action choices remain pending until Save; Cancel keeps the previous assignment.
The picker separates MyWhoosh, volume, playback, video and mouse actions. Each action
shows the gestures already using it; reuse remains allowed. The window title and
header display the product version. Native-resolution images, painted flag buttons
and a Per-Monitor V2 manifest support sharp rendering on high-DPI displays.

Each button — five on the right Click V2, two on the Click V1 — supports independently
enabled Simple, Double, Long and Continuous hold gestures. Simple triggers on release; enabling Double adds a
300-ms recognition window for two brief presses. Long triggers on release from
650 ms. Continuous hold starts at 1.5 seconds. All gestures are exclusive; disabled
gestures keep their assignments. Manage these switches inline on the Buttons page.

My actions → Applications and media selects MyWhoosh and media targets. Focus is restored and
verified before targeted input, with no input on denied activation. Video sends
complete arrow presses; MyWhoosh directions sent by keyboard hold A / D. All held keys are
released on cancellation or focus loss. Gears still use OpenBikeControl regardless
of focus. My actions → Routines provides guided show, video-seek and saved-click
templates with optional return to the previous window. Give the video player focus
inside the selected browser window for arrow commands.
Seek amounts depend on the player, usually five seconds on YouTube and ten on Netflix.

Save named click targets under Mouse positions. Capture hides the app and displays
a 3-2-1 countdown before recording the pointer without clicking. Review the captured
point, then select Save; the editor closes after saving. Creating a position from a
button returns to its action picker, where Save confirms the assignment. Named clicks restore the pointer
unless the physical mouse moves. A click can change the active window. Recapture
a target after moving its window or changing display resolution or scaling.

The Riding app card shows the connection state and an Open MyWhoosh button. That button
uses the registered Start-menu application identity or activates the running game;
it does not start the Swift Click network connection. Routine results stay on the
My actions pages. Routines use a catalogue and a separate create/edit view, with
existing windows and positions selected by name. Native app icons identify windows.

MyWhoosh reaches Swift Click on TCP port 8080, announced on the local network by mDNS.
If another program already uses that port, Swift Click listens on a free one, announces
it and says so in the activity log. A failed start is retried at growing intervals, up to
one minute. A second Swift Click on the same network is announced as "Swift Click-2".
The local status page (127.0.0.1:8765) is a development aid: it is off unless the app
is started with `--panel`. Closing waits at most 30 seconds for the controller and the
network link, then quits in every case; unhandled errors are written to the log.

## Configuration compatibility

The pre-0.15 configuration is backed up once as controller.pre-v2.json. The fifteen
assignments reset to None at that migration, while Bluetooth settings are retained.
The English 0.16 update preserves schema-2 mappings and custom position names.
The 1.1 migration preserves these mappings and saves controller.pre-v3.json before
adding enabled flags, Double (initially disabled), window identities and routines.
Restore that backup before launching 1.0 after a downgrade. See the installation guide.
The 3.6 migration (schema 6) adds the Click V1 − button and the controller model, keeps
every assignment and saves controller.pre-v6.json. 3.5.0 rejects schema 6 and starts on
defaults without overwriting the file, so a return to 3.5.0 restores controller.pre-v6.json
first (docs/INSTALLATION.md).

If an old unpacked Swift Click browser extension remains, remove it from the
browser's Extensions page. This app uses direct system commands instead.
