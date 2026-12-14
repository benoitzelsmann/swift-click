# Swift Click 4.1.0 compatibility

4.1.0 is the stable release for Windows, with an unsigned installer, and for macOS on Apple
Silicon, with a disk image that is not notarized. It follows 4.0.0 and adds screenshots and
recordings. The
following separates implemented features, completed checks and hardware qualification still in
progress.

| Component | Scope |
| --- | --- |
| Operating system | Windows 10 22H2 or Windows 11, x64, Intel or AMD; macOS 13 or newer on Apple Silicon |
| Controller | Zwift Click V2 right, Y/A/B/Z/+, tested firmware 1.2.0 |
| Click V1 | + and −, firmware 1.1.0 or later; keep-awake and idle reconnection not used |
| Controller choice | Auto-detect, Click V1 or Click V2 right; Forget clears the saved controller |
| Shimano Di2 (experimental) | 12-speed wireless derailleurs (RDR…, Ultegra R8100 and others) in button mode or D-Fly, and the 11-speed wired system through its EW-WU111 unit in D-Fly. Pairing with the passkey, the derailleur does not shift while connected in button mode. Checked on an Ultegra RD-R8150 (firmware 4.1.0.0): the D-Fly channels work and button mode's login reaches the passkey check. The button messages of button mode are inferred and await confirmation on a bike with `tools/di2_probe.py`. See [Shimano Di2](DI2.md) |
| Other controllers | Left Click V2 (needs Zwift's daily server-signed unlock), Play and Ride are not supported |
| Keyboard shortcuts | Ctrl / Alt / Shift / Win plus one key, sent to the window in front (SendInput on Windows; Win is Command and Alt is Option on a Mac) |
| Riding app gears and buttons | OpenBikeControl over the local network, to every connected app that accepts the button; independent of foreground focus. See [Riding apps](#riding-apps) |
| Media | System volume, mute/unmute, play/pause and previous/next track, on Windows and macOS |
| Video | Complete left/right key presses to the selected Media window; player needs keyboard focus |
| Applications and media | Named applications and websites (YouTube, Netflix, Spotify or custom); MyWhoosh is never minimized or moved |
| Websites | Existing Edge, Chrome, Brave, Vivaldi and Opera tabs (Safari, Chrome, Edge and Brave on a Mac) identified by their address, not the video title; several matches ask for a choice |
| Routines | Simple actions plus ordered open, activate, minimize, normal close, switch, click, seek and wait steps; routines cannot close or minimize MyWhoosh |
| Steering | OpenBikeControl Steer Left/Right when the app announces them; with MyWhoosh only, A / D keys with MyWhoosh in front otherwise |
| MyWhoosh junctions | Reads the on-screen direction tiles at press time and clicks the matching arrow inside MyWhoosh; tested with MyWhoosh 5.7.0; found at any Windows display scale |
| MyWhoosh ERG intensity | Finds the Intensity bar at press time and clicks − or + inside MyWhoosh, 1 to 10 clicks per press; checked in live MyWhoosh 5.7.0 ERG workouts |
| Screenshots and recordings | Qt Multimedia, bundled; no Xbox Game Bar needed. PNG screenshots, H.264 MP4 up to 30 fps at native resolution without sound (hardware encoding through Windows Media Foundation when available), last 30 seconds kept in memory at 720p. MyWhoosh window (also when covered) or the entire screen; a minimized MyWhoosh or one on another virtual desktop cannot be captured. Simple, Double and Long only. The REC badge is excluded from captures (Windows 10 2004 or later, covered by the 22H2 requirement). On macOS it needs the Screen Recording permission |
| Mouse | Named physical coordinates, local previews and associated windows; targeted routine clicks verify the window |
| Riding app link port | OpenBikeControl service on TCP 8080, Direct Connect on TCP 36866, or a free port announced over mDNS when it is taken |
| macOS | Apple Silicon (M1 and later, macOS 13 or newer); built and tested automatically on every change. Mouse positions are saved in display points, browser tabs use Apple Events |
| Windows ARM | Not available or qualified |
| Browser extension | Not used |

Five editable timing controls were added in 1.4.0. Existing configurations receive the previous defaults without resetting assignments; active presses retain their snapshots.

## Riding apps

Swift Click announces one network service at a time, chosen at first launch and on the
**Riding app** page, *Which app do you ride with?*: **MyWhoosh** or **Incyclist** (both
OpenBikeControl's own mDNS service; *MyWhoosh* also serves the other OpenBikeControl apps) or
**TrainingPeaks Virtual** (new, being tested: Wahoo Direct Connect, which carries the
OpenBikeControl Bluetooth service over TCP). Incyclist and MyWhoosh share the service, so switching
between them keeps a running link. The riding app's action category is named after the chosen app, and
its actions appear only when the connected app, or the last one seen, accepts them. Junctions
and ERG intensity read MyWhoosh's window and stay MyWhoosh only.

| App | Swift Click service | Status |
| --- | --- | --- |
| MyWhoosh | MyWhoosh | Tested with MyWhoosh 5.7.0 |
| TrainingPeaks Virtual | TrainingPeaks Virtual | New, being tested: implemented, not yet confirmed on a real installation; OpenBikeControl since TPV 0.4.36 |
| Incyclist | Incyclist | Tested on 2026-12-14: discovery, connection and the buttons in a workout (Incyclist announces 1, 2, 0x30, 0x31, 0x32, 0x36). Gear changes not checked: that setup had no virtual shifting. OpenBikeControl since Incyclist 1.3.6 |
| VoxVelo, Vieta, Sueur, Velotoss, Strappo | MyWhoosh | Should work, not tested |
| icTrainer, Biketerra, Ride Cave, Grimpa, Auuki | Bluetooth only | Not supported: Swift Click would have to act as a Bluetooth device |
| Kardiacs, TrainerKit, Pedal Mania, SaddleOut | Unknown | Not checked |

Analog values (brake strength, a chosen gear, a cruise-control target in watts) are not sent:
each action is a press and a release.

## Completed checks

- More than 480 automated tests, run on Windows and macOS for every change, cover gesture boundaries/exclusivity, mute assignment,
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
the D-Fly channels work and button mode's login reaches the passkey check. The button frames of
button mode still come from public observations of other groupsets and have not been confirmed
on a bike yet.

The optional keep-awake method is experimental. It is restricted to the tested
right controller firmware 1.2.0 and explicit consent. It uses the firmware-update
mechanism and can erase the secondary firmware slot. Long-term effects are not
qualified. Normal shutdown attempts to exit that mode before closing.

Report the app/Windows versions and steps to reproduce. Remove personal details,
Bluetooth addresses and private paths from public screenshots and logs.
