# Swift Click 5.0.0 compatibility

5.0.0 is released for Windows, with an unsigned installer, for macOS on Apple Silicon, with a
disk image that is not notarized, and for Android, with a signed APK outside the Play Store. It
follows 4.3.0, adds the Android app and improves MyWhoosh junction and ERG intensity detection,
and moves through MyWhoosh's menus on Windows.
The following separates implemented features, completed checks and hardware qualification still
in progress. Android has [its own section](#android).

| Component | Scope |
| --- | --- |
| Operating system | Windows 10 22H2 or Windows 11, x64, Intel or AMD; macOS 13 or newer on Apple Silicon; Android 12 or newer (see [Android](#android)) |
| Controller | Zwift Click V2 right, Y/A/B/Z/+, tested firmware 1.2.0 |
| Click V1 | + and −, firmware 1.1.0 or later; keep-awake and idle reconnection not used |
| Controller choice | Auto-detect, Click V1 or Click V2 right; Forget clears the saved controller |
| Shimano Di2 (experimental) | 12-speed wireless derailleurs (RDR…, Ultegra R8100 and others) in button mode or D-Fly, and the 11-speed wired system through its EW-WU111 unit in D-Fly. Pairing with the passkey, the derailleur does not shift while connected in button mode. Checked on an RD-R8150 (firmware 4.1.0.0) with Dura-Ace levers: the D-Fly channels work, and button mode delivers both paddles and the hood button of each lever. Satellite switches are not used. See [Shimano Di2](DI2.md) |
| Other controllers | Left Click V2 (needs Zwift's daily server-signed unlock), Play and Ride are not supported |
| Keyboard shortcuts | Ctrl / Alt / Shift / Win plus one key, sent to the window in front (SendInput on Windows; Win is Command and Alt is Option on a Mac) |
| Riding app gears and buttons | OpenBikeControl over the local network, to every connected app that accepts the button; independent of foreground focus. See [Riding apps](#riding-apps) |
| Media | System volume, mute/unmute, play/pause and previous/next track, on Windows and macOS |
| Video | Complete left/right key presses to the selected Media window; player needs keyboard focus |
| Applications and media | Named applications and websites (YouTube, Netflix, Spotify or custom); MyWhoosh is never minimized or moved |
| Websites | Existing Edge, Chrome, Brave, Vivaldi and Opera tabs (Safari, Chrome, Edge and Brave on a Mac) identified by their address, not the video title; several matches ask for a choice |
| Routines | Simple actions plus ordered open, activate, minimize, normal close, switch, click, seek and wait steps; routines cannot close or minimize MyWhoosh |
| Steering | OpenBikeControl Steer Left/Right when the app announces them; with MyWhoosh only, A / D keys with MyWhoosh in front otherwise |
| MyWhoosh menus (Windows) | Reads the page on screen, draws a frame around the chosen element and clicks it on **Menu select**. Checked on captures of MyWhoosh's pages at 1280×720 to 3840×2160; not offered on a Mac yet |
| MyWhoosh U-turn, Pause / resume, Next interval, Free ride | Opens the ☰ bar, clicks the button, closes the bar; all but U-turn need a workout. Checked on captures of MyWhoosh's free ride and workout bars at 1280×720 to 3840×2160 |
| MyWhoosh Camera view | Opens the ☰ bar and its Camera panel, clicks the view after the blue one, closes the bar. With MyWhoosh on another device, its command only opens the panel there. Checked on a capture of MyWhoosh 5.7.0 |
| MyWhoosh junctions | Reads the on-screen direction tiles at press time and clicks the matching arrow inside MyWhoosh, then checks that MyWhoosh took the choice and clicks once more if not; *Next direction* picks the way after the chosen one. Tested with MyWhoosh 5.7.0; found at any Windows display scale and with the elevation profile open |
| MyWhoosh ERG intensity | Finds the Intensity bar at press time and clicks − or + inside MyWhoosh, 1 to 10 clicks per press; checked in live MyWhoosh 5.7.0 ERG workouts |
| Screenshots and recordings | Qt Multimedia, bundled; no Xbox Game Bar needed. PNG screenshots, H.264 MP4 up to 30 fps at native resolution without sound (hardware encoding through Windows Media Foundation when available), last 30 seconds kept in memory at 720p. MyWhoosh window (also when covered) or the entire screen; a minimized MyWhoosh or one on another virtual desktop cannot be captured. Simple, Double and Long only. The REC badge is excluded from captures (Windows 10 2004 or later, covered by the 22H2 requirement). On macOS it needs the Screen Recording permission |
| Mouse | Named physical coordinates, local previews and associated windows; targeted routine clicks verify the window |
| Riding app link port | OpenBikeControl service on TCP 8080, Direct Connect on TCP 36866, or a free port announced over mDNS when it is taken |
| macOS | Apple Silicon (M1 and later, macOS 13 or newer); built and tested automatically on every change. Mouse positions are saved in display points, browser tabs use Apple Events |
| Windows ARM | Not available or qualified |
| Browser extension | Not used |

Five editable timing controls were added in 1.4.0. Existing configurations receive the previous defaults without resetting assignments; active presses retain their snapshots.

## Android

| Component | Scope |
| --- | --- |
| System | Android 12 (API 31) or newer, phone or tablet with Bluetooth Low Energy. Signed APK from GitHub Releases; not on the Play Store |
| Controllers | Zwift Click V2 right, Zwift Click V1 and Shimano Di2 (button mode with the passkey, or D-Fly), alone or together; keep-awake for the right Click V2 1.2.0 |
| Riding app on another device | MyWhoosh and Incyclist through OpenBikeControl (mDNS over Wi-Fi), TPV through Wahoo Direct Connect; the computer, tablet or TV needs no Swift Click |
| Riding app on the phone | Same link on the phone: gears, steering and the buttons the app accepts, plus captures. No accessibility service, which Google Play Protect refuses in some countries in an APK downloaded with a browser |
| Media | Volume, mute, play / pause, previous / next track |
| Captures | Screenshots, screen recording and last 30 seconds through MediaProjection, H.264 without sound, allowed at each session on the Riding app or Buttons page; files in Pictures/Swift Click and Movies/Swift Click |
| Settings | Same `controller.json` as the desktop: backups move between phone and computer; desktop-only actions are kept and marked *computer only* |
| Not available | Junctions, ERG intensity, saved positions, video seek, keyboard shortcuts, routines, window and browser-tab actions, MyWhoosh's menus and the buttons of its ☰ bar (U-turn, Pause / resume, Next interval, Free ride), changing configuration from the controller, the developer panel |
| Checked | Samsung Galaxy S25 (Android 17) with a Zwift Click V2 right (firmware 1.2.0), a Di2 RD-R8150 in button mode and MyWhoosh on a PC. Keep-awake with the Click V2 checked on 2026-12-21. On 2026-12-27, with the Click V2 and MyWhoosh 5.7.0 on a PC, then on the phone: gears, steering held during other presses, stop and restart, media, screenshots and recordings |
| Not checked yet | Zwift Click V1 and D-Fly channels on Android; a whole ride with MyWhoosh on the phone; TPV and Incyclist on the phone, or on another device driven from it; MyWhoosh on an Apple TV or iPad; other phones and tablets |

More in the [Android guide](ANDROID.md).

## Riding apps

Swift Click announces one network service at a time, chosen at first launch and on the
**Riding app** page, *Which app do you ride with?*: **MyWhoosh** or **Incyclist** (both
OpenBikeControl's own mDNS service; *MyWhoosh* also serves the other OpenBikeControl apps) or
**TrainingPeaks Virtual** (Wahoo Direct Connect, which carries the
OpenBikeControl Bluetooth service over TCP). Incyclist and MyWhoosh share the service, so switching
between them keeps a running link. The riding app's action category is named after the chosen app, and
its actions appear only when the connected app, or the last one seen, accepts them. Junctions
and ERG intensity read MyWhoosh's window and stay MyWhoosh only.

| App | Swift Click service | Status |
| --- | --- | --- |
| MyWhoosh | MyWhoosh | Tested with MyWhoosh 5.7.0 |
| TrainingPeaks Virtual | TrainingPeaks Virtual | Checked on 2026-12-16: TPV's pairing screen finds Swift Click and pairs it. OpenBikeControl since TPV 0.4.36 |
| Incyclist | Incyclist | Tested on 2026-12-14: discovery, connection and the buttons in a workout (Incyclist announces 1, 2, 0x30, 0x31, 0x32, 0x36). Gear changes not checked: that setup had no virtual shifting. OpenBikeControl since Incyclist 1.3.6 |
| VoxVelo, Vieta, Sueur, Velotoss, Strappo | MyWhoosh | Should work, not tested |
| icTrainer, Biketerra, Ride Cave, Grimpa, Auuki | Bluetooth only | Not supported: Swift Click would have to act as a Bluetooth device |
| Kardiacs, TrainerKit, Pedal Mania, SaddleOut | Unknown | Not checked |

Analog values (brake strength, a chosen gear, a cruise-control target in watts) are not sent:
each action is a press and a release.

## Completed checks

- About 700 automated tests, run on Windows and macOS for every change, and more than 100 for the Android core, cover gesture boundaries/exclusivity, mute assignment,
  multimedia key pairs, migration, saved references, routine editing/reordering,
  cancellation, activation denial, covered clicks and held-key release. Version 3.0
  also covers backup/recovery, catalogue filtering, routine duplication, system
  appearance, translated update notices, local HTTP origins and service cleanup.
- English/French layouts checked at minimum and default sizes, including 100%,
  125%, 150% and 200% simulated scaling across every page and the action, window,
  position and routine editors in Light and Dark. Supplementary checks cover
  scrolled backup/update controls, offline status, recovery and confirmation dialogs.
- The right controller transmitted all five buttons in a read-only physical check.
  Earlier real media commands and MyWhoosh shifting worked on the development PC.
- A named click reached a local test button exactly once on each of two displays
  at 120/96 DPI, with pointer restoration. Simulated tests cover negative origins,
  changed displays and physical movement taking priority over cursor restoration.
- The Routine Test button completed six alternating selections in Edge tabs and
  six between Edge and MyWhoosh. The same twelve checks passed with Chrome using
  local test pages. Swift Click was brought forward again before each click.
  These checks exercised switching, not media playback or physical controller input.
- Installer checks include x64 payload, resources, Per-Monitor V2/asInvoker
  manifest, isolated startup/migration/running-app upgrade/uninstall, and user-data
  preservation. The 2.0.0 → 3.0.0 upgrade was checked on the development PC;
  configuration and interface-preference hashes remained unchanged.
- Capture: automated tests cover the settings and their validation, dated file names that
  never replace a file, the first-time folder question, actions limited to Simple, Double
  and Long, the 30-second memory buffer running only for an enabled assigned press during
  a session, and the recording badge, header stop button and red tray dot.
- The 3.5.0 → 4.0.0 settings conversion was checked on a real 3.5.0 configuration
  and on a fresh 3.5.0 default: every assignment, position, window and routine was
  kept and `controller.pre-v6.json` was saved. Version 3.5.0 cannot read the
  converted file; restoring `controller.pre-v6.json` is the documented way back.

## Remaining qualification

Swift Click has been checked by the maintainer on real Macs with Apple Silicon (controller, MyWhoosh
link, permissions, junctions, ERG intensity, screenshots and recordings) and in live ERG workouts.
Long recordings during a ride, an independent clean-PC installation, two 90-minute rides including 30 minutes
without input, controller-driven foreground routines during a ride, real
YouTube/Netflix mouse targets, MyWhoosh lane/junction semantics, and physical
negative-coordinate/disconnected-monitor scenarios remain to be qualified.
Simulated checks do not establish compatibility with every Windows PC.

Shimano Di2 is experimental. Automated tests cover the login, the frame decoders, the write
whitelist and the press routing. On an Ultegra Di2 rear derailleur (RD-R8150, firmware 4.1.0.0)
the D-Fly channels work, and in button mode every paddle and hood button arrives (checked with
Dura-Ace levers on 2026-12-16). Other groupsets are not checked yet.

The optional keep-awake method is experimental. It is restricted to the tested
right controller firmware 1.2.0 and explicit consent. It uses the firmware-update
mechanism and can erase the secondary firmware slot. Long-term effects are not
qualified. Normal shutdown attempts to exit that mode before closing.

Report the app/Windows versions and steps to reproduce. Remove personal details,
Bluetooth addresses and private paths from public screenshots and logs.
