# Swift Click on macOS (Apple Silicon)

Status: stable since 4.0.0, current release 5.0.0 (Apple Silicon, macOS 13 or newer).
The disk image is built and tested automatically by the `Release` workflow. The maintainer
confirmed on 2026-12-08 that everything works on a real Mac with Apple Silicon; the table below
records that check. Re-run the checklist on a real Mac for each release.

## Build

On a Mac with Apple Silicon and Python 3.12:

```bash
python3.12 -m venv .venv
./release/macos/build.sh
```

The script installs the pinned versions of `requirements/macos.lock.txt`, collects
the third-party licenses into `Contents/Resources/notices` (Help → About Swift Click →
Third-party licenses), runs the tests, builds `dist/Swift Click.app` for arm64, signs it
ad hoc (no Apple Developer account), and writes
`dist/SwiftClick-<version>-macOS-arm64.dmg` with its SHA-256 sum. The
`Release` GitHub workflow (`.github/workflows/release.yml`) does the same on a `macos-latest` (Apple Silicon) runner.

## First launch without notarization

The app is signed ad hoc, so Gatekeeper blocks the first launch:

1. Open the .dmg and drag Swift Click to Applications.
2. Open Swift Click. macOS refuses to open it.
3. System Settings → Privacy & Security → "Swift Click was blocked" → Open Anyway.

Equivalent, for people comfortable with Terminal:

```bash
xattr -dr com.apple.quarantine "/Applications/Swift Click.app"
```

PySide6 stays on 6.11 on macOS: the 6.12 wheels need macOS 14, and Swift Click supports
macOS 13. Builds made before this lock installed the newest PySide6 and may need macOS 14.

## Permissions

| Permission | Needed for | When it is asked |
|---|---|---|
| Bluetooth | Zwift Click connection | First connection (Info.plist text) |
| Local Network | MyWhoosh link (OpenBikeControl over Bonjour) | First announcement |
| Accessibility | Keys, media keys, clicks, switching windows | System prompt at launch |
| Screen Recording | Window titles, junction and ERG intensity detection, screenshots and recordings | First detection or capture |
| Automation (per browser) | Browser tabs and websites in Safari, Chrome, Edge, Brave | First tab request |

An ad hoc signature changes with every build, so macOS treats each update as a
new app: Accessibility and Screen Recording must be granted again after an
update (remove the old Swift Click entry, then allow the new one).

## What differs from Windows

- Bluetooth: macOS hides MAC addresses; the controller is saved by a per-Mac UUID.
  Settings restored from Windows ask to find the controller again.
- Keyboard shortcuts keep Windows key codes in the settings file and are
  translated to Mac keycodes. "Win" is Command, "Alt" is Option.
- Mouse positions are saved in display points, not pixels. Positions recorded
  on Windows must be captured again.
- Browser tabs and websites use Apple Events (Safari, Chrome, Edge, Brave) instead of
  UI Automation. Tab addresses are read directly, without cycling through tabs.
- macOS has no public list of playing media: the Applications and media page suggests
  media players (Spotify, Music, VLC, IINA...) and browser windows with a tab on
  YouTube, Netflix, Spotify, Deezer or Twitch.

## Known points

- Screen Recording: Swift Click asks macOS at the first junction or ERG detection
  (`mac_native.grab`), which adds it to the Screen Recording list. The first 4.0.0
  disk image (SHA-256 d8bfcb66…, published 2026-12-02 13:15 UTC) never asked; it was
  replaced on the v4.0.0 release by a rebuild of main 7c97d49 (14e188a1…) the same
  day. Quit and reopen Swift Click after allowing it: macOS applies Screen Recording
  to new launches only.
- macOS 15 shows its own reminder for apps that capture the screen with the legacy
  Quartz API (`CGWindowListCreateImage`), at most once a month: allow it.
- The application firewall, when on, asks whether Swift Click may accept incoming
  connections (the MyWhoosh link on TCP 8080). An ad hoc signature can make it ask
  again after each update.
- The local network permission (macOS 15) covers the Bonjour announcement; if it was
  refused, MyWhoosh never sees Swift Click. Turn it on under Privacy & Security →
  Local Network.
- Accessibility is requested by macOS's own prompt about one second after launch.

## Test session checklist

Use the published `SwiftClick-<version>-macOS-arm64.dmg`, not a local build, and note
the Mac model and macOS version.

1. Check the download: `shasum -a 256` matches the release's macOS SHA256SUMS file.
2. Drag to Applications, open, Open Anyway, then allow Accessibility.
3. Start with keep-awake off. Connect the controller (Bluetooth prompt), press each
   button and watch *Button input* on the Controller page.
4. Connect MyWhoosh on the same Mac (Local Network prompt), accept OpenBikeControl in
   MyWhoosh, shift up and down, steer left and right.
5. Media: play/pause, next, volume with Music or Spotify, then a YouTube video in Safari
   or Chrome (Automation prompt) with seek.
6. Keyboard shortcut and a saved mouse click on the Retina display.
7. Screen Recording as above, reopen, then junction and ERG intensity in a ride.
8. Quit with Command-Q and with the window's close button: Swift Click must close
   within 30 seconds and the controller must be free for the next launch.
9. Copy the log folder `~/Library/Logs/SwiftClick` after the session.

## Qualification on a Mac

| Check | Result |
|---|---|
| Build and launch the .dmg on macOS 13, 14, 15 | works on the maintainer's Mac (2026-12-08) |
| Click V2 right: connect, gestures, reconnection after sleep | works on the maintainer's Mac (2026-12-08) |
| Keep-awake (OAD) sequence on Click V2 | works on the maintainer's Mac (2026-12-08) |
| Click V1 + and − | works on the maintainer's Mac (2026-12-08) |
| MyWhoosh link: gears, directions | works on the maintainer's Mac (2026-12-08) |
| Media keys: play/pause, next, previous, volume | works on the maintainer's Mac (2026-12-08) |
| Keyboard shortcut recorded and replayed (AZERTY and QWERTY) | works on the maintainer's Mac (2026-12-08) |
| Steering keys held (A/D) and video arrows | works on the maintainer's Mac (2026-12-08) |
| Mouse position capture and click on a Retina display and an external display | works on the maintainer's Mac (2026-12-08) |
| Switch between MyWhoosh and a video window, minimized window restored | works on the maintainer's Mac (2026-12-08) |
| Junction and ERG intensity detection | works on the maintainer's Mac (2026-12-08) |
| Screenshot, recording and last 30 seconds (Capture actions) | works on the maintainer's Mac (2026-12-08) |
| Browser tab destination and website destination in Safari and Chrome | works on the maintainer's Mac (2026-12-08) |
| Media suggestions on Applications and media | works on the maintainer's Mac (2026-12-08) |
