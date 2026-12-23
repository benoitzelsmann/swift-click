# Swift Click privacy

Swift Click reads the controller over Bluetooth and sends gear changes to your riding
app (MyWhoosh, Incyclist or TrainingPeaks Virtual) on the local network. Computer commands are
sent directly to Windows or macOS. This page describes the Windows and Mac app first;
[Android](#android) has its own section.

Named mouse positions, display characteristics, button assignments, the controller's
Bluetooth reference and activity logs are stored locally in your Windows or macOS
user account. A local mouse-motion detector preserves physical pointer movements when
restoring the pointer after a click. When you capture a mouse position, Swift Click
saves a small still image around that point and the window's identity with the
position. The image stays in your local settings and is replaced on recapture.
Remove personal screen content before sharing settings or backups.

With a Shimano Di2, its Bluetooth address and name, the input mode and the passkey
Swift Click uses for button mode are stored in `controller.json`. The passkey is saved
in plain text there and in every settings backup you export. On Windows the pairing
with the Di2 is kept by Windows until you remove the device. Swift Click never writes a
setting to the Di2.

The riding app link stays on the local network. Swift Click announces itself with mDNS
(Bonjour) on the adapter chosen under **Local network** in Settings: the OpenBikeControl
service (TCP 8080) for MyWhoosh and Incyclist, or Wahoo Direct Connect (TCP 36866) for TrainingPeaks
Virtual, another free port if that one is taken. The app connects to it directly; no
server or account is involved, and the link has no password, so use it on a network you
trust. Button presses go to the app; the app can send its name, version and the buttons it
accepts, which Swift Click remembers in its local interface preferences.

Junction actions read a small band of the MyWhoosh window only when you press the
assigned gesture, to find the direction tiles and their arrows. ERG intensity actions
read the MyWhoosh window the same way, to find the − and + buttons of the Intensity bar.
Menu actions, U-turn, Pause / resume, Next interval and Free ride read it too, to find the
buttons and cards of the page. The pixels are
analysed in memory on your PC and discarded immediately; nothing is saved or sent.

Capture actions (Screenshot, Start / stop recording, Save last 30 seconds) save PNG
images and MP4 videos of the MyWhoosh window or of the entire screen, only when you
press the assigned gesture or a button in Settings. They are written to the folder you
chose (Videos\Swift Click by default, Movies/Swift Click on a Mac) and nowhere else; the chosen folder and capture
choice are kept in your local settings. Anything on screen at that moment can appear in
them, so check them before sharing. While Save last 30 seconds is assigned to an
enabled press and the controller session runs, the last 30 seconds of images are kept
in memory only, never written to disk until you press, and dropped when the session
stops. Recordings have no sound. Captures are never uploaded or sent anywhere.

Selecting a window reads the titles and application paths of open windows. Only
the saved application identities and titles are stored locally, along with
named routine settings. Temporary window handles stay in memory for the session.
They are not uploaded. No browser page contents are read. When a routine or a test
selects a saved website, Swift Click reads the address shown in the browser's address bar
(through Windows UI Automation, or Apple Events on a Mac) to find the matching tab; the
address is compared in memory and not stored or logged.
Automatic detection reads media sessions exposed by Windows, including application
identifiers and current media titles, to match an open player window. Media titles
are used in memory only and are not logged or uploaded. Detection does not inspect
browser history or page contents. Ambiguous matches require a manual selection.
The **Open** button of the riding app (Open MyWhoosh, Open Incyclist or Open TPV) looks up the app's
local Start-menu registration, or the Applications folder on a Mac. It does not send
an installation inventory to a server.

The interface language, appearance and expanded-guide choices are also saved locally.
Export settings writes a local backup containing assignments, targets, previews and
controller information. Restore settings preserves a recovery copy before replacing
configuration. Treat these backup files as private.

Check for updates contacts GitHub only when selected. At the top of the Controller page, Swift Click
also asks once whether it may check for new versions automatically; if you accept, it
sends the same request at most once a day, and you can turn it off at any time in
Settings → Updates. GitHub receives the normal network request, including the
connection's IP address. No settings or logs are included, and nothing is downloaded
or installed: GitHub's answer contains the latest version number and its release notes.
When a new version is out, Swift Click shows those notes and
Download opens GitHub in your browser. Skip this version is remembered locally.
Copies installed from the Microsoft Store are updated by the Store and never check
GitHub. Copy technical details places
app/system versions, language/appearance, connection states and saved-item counts
on the clipboard. This report excludes saved names, paths, Bluetooth references
and activity logs. Contact
links open the user's browser or email application only when selected.

The app requires no Swift Click account and includes no telemetry or remote
analytics. The local status page is off by default. Starting Swift Click with
`--panel` enables it, only through the local loopback interface.

On a Mac, macOS asks your permission before Swift Click can read window titles and
screen pixels (Screen Recording, used for window titles, junction and ERG
intensity detection, and screenshots and recordings) or ask a browser for its tab addresses (Automation). These
permissions can be withdrawn at any time in System Settings → Privacy & Security.

The Windows uninstaller removes the program and keeps preferences and configuration
backups for reinstallation. To remove them, close Swift Click and delete its
SwiftClick folder in the Windows account's local application data. On a Mac, delete
`~/Library/Application Support/SwiftClick` and `~/Library/Logs/SwiftClick`.
Screenshots and recordings stay in their folder after uninstalling; delete them there.

## Android

Settings, including the controllers' Bluetooth references and the Di2 passkey in plain
text, stay in the app's private storage on the phone. They leave it only in a backup you
export, and uninstalling Swift Click deletes them. The riding app link works as above.

- **Nearby devices** finds and connects the controllers; Swift Click does not use it to
  work out your location.
- **Screen actions** use an Android accessibility service, off until you turn it on. Only
  when you press an assigned button, it touches the screen; for junctions and ERG
  intensity it also reads one picture of the screen, in memory, and discards it. The
  Screenshot action saves that picture. Swift Click does not read what you type.
- **Video seek** needs Android's notification access to reach the video being played.
  Swift Click does not read your notifications.
- **Screen recording** starts only after you allow it, and Android asks again at each
  session. While Save last 30 seconds is assigned, the last 30 seconds are kept on the
  phone until the session stops. Videos go to *Movies/Swift Click*, without sound, and stay
  there after uninstalling. Anything on screen can appear in them.
- **Check for updates** contacts GitHub, as on a computer. Nothing is installed by itself.

These permissions can be withdrawn at any time in Android's settings.

## Reports and website

If you submit an issue on GitHub, it is public. Remove Bluetooth addresses, personal
screen content and account names or private paths from any logs you attach.

The website swiftclick.org has no cookies and no analytics. Its **Ask a question** form
sends your question, and your email if you give one, to the maintainer by email through
Web3Forms; the site itself stores nothing. Questions added to the FAQ are published
without your name or email, and the email is only used to reply.
