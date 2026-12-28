# Swift Click privacy

Swift Click needs no account and has no telemetry or analytics. It reads the controller over Bluetooth and sends
button presses to your riding app on the local network, or to Windows or macOS. This page describes the Windows
and Mac app first; [Android](#android) has its own section.

## What is stored on your computer

Settings and logs stay in your user account: button assignments, saved applications, websites and routines,
mouse positions, display characteristics, the controller's Bluetooth reference, activity logs, the interface
language, appearance and choices.

- **Mouse positions**: capturing one saves a small still image around the point and the identity of the window
  under it. The image is replaced when you capture the point again.
- **Shimano Di2**: its Bluetooth address and name, the input mode and the passkey, in plain text. On Windows, the
  pairing with the Di2 is kept by Windows until you remove the device.
- **Backups**: **Export settings** writes all of this to one local file, and **Restore settings** first keeps a
  copy of the current settings. Keep these files private, and remove personal screen content before sharing one.

## The riding app link

The link stays on the local network. Swift Click announces itself with mDNS (Bonjour) on the adapter chosen
under **Local network** in Settings, and the app connects to it directly; no server is involved. The link has
no password, so use it on a network you trust. The app can send its name, version and the buttons it accepts,
which Swift Click remembers locally.

## What is read on your screen

- **MyWhoosh**: junctions, ERG intensity, menus and the buttons of the ☰ bar read MyWhoosh's window when you press
  the assigned gesture, to find what to click. The pixels are analysed in memory and discarded; nothing is
  saved or sent.
- **Windows and tabs**: selecting a window reads the titles and application paths of open windows; only those you
  save are stored. When a routine or a test uses a saved website, Swift Click reads the addresses of the
  browser's tabs or its address bar to find the right one. They are compared in memory, not stored or logged.
  Page contents and history are never read.
- **Media**: to find the window that is playing, for video seek, Swift Click reads the media sessions exposed by
  Windows, with application identifiers and current media titles. On a Mac, it looks for known media
  applications and for browser tabs on known streaming sites. This is used in memory only.
- **Opening the riding app** looks up its Start-menu registration, or the Applications folder on a Mac.

On a Mac, reading window titles and pixels needs your permission (Screen Recording), and so does asking a
browser for its tab addresses (Automation). You can withdraw them in System Settings → Privacy & Security.

## Screenshots and recordings

Captures save images and videos, without sound, of the riding app's window or of the entire screen, only when
you press the assigned button. They go to the folder shown in Settings and nowhere else, and are never
uploaded. Anything on screen at that moment can appear in them: check them before sharing.

While **Save last 30 seconds** is on an enabled press and the session runs, the last 30 seconds of images are
kept in memory. They are written to disk only when you press, and dropped when the session stops. On a new
installation with a Click V2, a long press of **+** already has this action, and a double press takes a
screenshot. Set the long press to **None** if you do not want the last 30 seconds kept.

## Updates and support

Swift Click contacts GitHub when you choose **Check for updates**, and at most once a day if you accepted the
automatic check, which you can turn off in Settings → Updates. GitHub receives a normal network request, with
your IP address, but no settings or logs. The answer holds the latest version number and its release notes;
nothing is downloaded or installed. Microsoft Store copies are updated by the Store and never check GitHub.

**Copy technical details** puts app and system versions, language, appearance, connection states and counts of
saved items on the clipboard, without names, paths, Bluetooth references or logs. Links open your browser or
email application only when you choose them.

A local status page for developers is off by default. Starting Swift Click with `--panel` enables it, for this
computer only.

## Removing your data

Uninstalling keeps your settings, backups and logs for a later installation. To remove them, close Swift Click
and delete `%LOCALAPPDATA%\SwiftClick` on Windows, or `~/Library/Application Support/SwiftClick` and
`~/Library/Logs/SwiftClick` on a Mac. The Microsoft Store copy removes its settings when you uninstall it.
Screenshots and recordings stay in their folder.

## Android

Settings, including the controllers' Bluetooth references and the Di2 passkey in plain
text, stay in the app's private storage on the phone. They leave it only in a backup you
export, and uninstalling Swift Click deletes them. The riding app link works as above.

- **Nearby devices** finds and connects the controllers; Swift Click does not use it to
  work out your location.
- **Notifications** shows the ride session. Turning battery optimisation off, if you choose to, keeps a ride
  going with the screen off.
- **Allow screen video** lets Swift Click take screenshots and film the screen. It starts only
  after you allow it, and Android asks again at each session. While it is allowed, the last 30
  seconds are kept in the phone's memory until the session stops. Screenshots go to
  *Pictures/Swift Click* and videos to *Movies/Swift Click*, without sound; they stay there after
  uninstalling. Anything on screen can appear in them.
- Swift Click for Android asks for neither accessibility nor notification access: it does not
  touch the screen or read your notifications.
- **Check for updates** contacts GitHub, as on a computer. Nothing is installed by itself.

These permissions can be withdrawn at any time in Android's settings.

## Reports and website

If you submit an issue on GitHub, it is public. Remove Bluetooth addresses, personal
screen content and account names or private paths from any logs you attach.

The website swiftclick.org has no cookies and no analytics. Its **Ask a question** form
sends your question, and your email if you give one, to the maintainer by email through
Web3Forms; the site itself stores nothing. Questions added to the FAQ are published
without your name or email, and the email is only used to reply.
