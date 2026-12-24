# Installing Swift Click

Swift Click 5.0 runs on Windows, on Macs with Apple Silicon and on Android phones and
tablets. You need Bluetooth for the controller, and a riding app (MyWhoosh, TrainingPeaks
Virtual or Incyclist) on the same device or on the same local network.
Supported controllers are the right-hand Zwift Click V2 (Y/A/B/Z/+), the Zwift
Click V1 (+ and −, firmware 1.1.0 or later) and Shimano Di2 levers (see [Shimano Di2](DI2.md)).

## Windows

**SwiftClick-&lt;version&gt;-Setup.exe** includes the app, Python and its libraries, Qt
Multimedia included for screenshots and recordings: nothing else is needed. It
installs offline on Windows 10 22H2 or Windows 11 x64 with an Intel or AMD processor.
Windows ARM is not supported.

Open Setup.exe and follow the English-language installer. The desktop shortcut is
optional. Swift Click appears in the Start menu and in Windows Settings → Apps →
Installed apps. The installer is not code-signed: if Windows SmartScreen warns,
choose **More info → Run anyway**. Compare the installer's SHA-256 with the
SHA256SUMS.txt file of the same release if you want to check it.

If Windows Firewall asks about Swift Click, allow it on **private networks**: a riding app
on another device connects to it. If you refused, allow it in Windows Security → Firewall
& network protection → **Allow an app through firewall**. Your home network must also be
set to *Private* in Windows Settings → Network & internet.

The installation is per user and does not require administrator rights. Its default
folder is `%LOCALAPPDATA%\Programs\Swift Click`. Settings, backups and logs are
stored separately in `%LOCALAPPDATA%\SwiftClick`. Each Windows account has its own
settings.

Swift Click is also in the [Microsoft Store](https://apps.microsoft.com/detail/9P98HKQ8D164),
listed as **Swift Click Controller**. The Store copy shows no unsigned-installer warning
and the Store keeps it up to date. It is a separate installation with its own settings,
removed when you uninstall it: move your settings with **Export settings** / **Restore
settings** (**Settings → Settings backup**).

## Android

**SwiftClick-&lt;version&gt;-Android.apk** runs on phones and tablets with Android 12 or newer.
Download it on the phone, open it and allow your browser to install unknown apps when Android
asks; if Google Play Protect warns about an unknown app, choose **More details → Install
anyway** when it is offered. In some countries, Play Protect refuses apps downloaded with a
browser that ask for accessibility access, as Swift Click does for its screen actions. On a
Samsung phone, Auto Blocker may stop the installation: turn it off in **Settings → Security and
privacy → Auto Blocker**, install Swift Click, then turn it on again. Swift Click is not on the
Play Store. New versions install over the old one and keep your settings. The
[Android guide](ANDROID.md) covers the two ways to ride (riding app on the phone or on another
device), screen actions and long rides with the screen off.

## Mac (Apple Silicon)

**SwiftClick-&lt;version&gt;-macOS-arm64.dmg** runs on Macs with M1 or later and macOS 13
or newer. Intel Macs are not supported.

1. Open the .dmg and drag Swift Click to Applications.
2. Open Swift Click. The app is not notarized by Apple, so macOS refuses the first
   launch: go to System Settings → Privacy & Security and click **Open Anyway**.
3. Allow what Swift Click asks for: Bluetooth (controller), Local Network (riding app),
   Accessibility (keys, clicks, windows) and Automation for your browser (tabs).
4. For junction and ERG intensity detection, screenshots and recordings, and window
   titles, Swift Click asks for
   **Screen Recording** the first time it needs it: turn it on in System Settings →
   Privacy & Security → Screen Recording (add Swift Click with **+** if it is not
   listed), then quit and reopen Swift Click. If the macOS firewall asks
   whether Swift Click may accept incoming connections, choose **Allow**: your riding
   app connects to it.

After each update, macOS may ask for Accessibility and Screen Recording again: remove
the old Swift Click entry from the list, then allow the new one. Settings are stored
in `~/Library/Application Support/SwiftClick` and logs in `~/Library/Logs/SwiftClick`.
To uninstall, quit Swift Click and move it from Applications to the Trash.

## First steps

1. A new installation asks for English or French, then which app you ride with,
   MyWhoosh, Incyclist or TrainingPeaks Virtual. Change the language later under **Settings**
   and the app on the **Riding app** page.
2. On **Controller**, choose your controller (*Zwift Click*, *Shimano Di2* or *Both*; the
   **⚙** button of the Click's card offers *Auto-detect*, *Zwift Click V1* or *Zwift Click V2 · right side*), wake it and
   choose **Connect**.
3. On **Riding app**, choose your app and **Connect**. In MyWhoosh, click the **OpenBikeControl**
   handlebar icon and accept with **YES**. If MyWhoosh reports *Dircon Service
   Unavailable*, accept the service installation, restart MyWhoosh and connect again.
   In TrainingPeaks Virtual, open the pairing screen and choose **Swift Click**.
   With the app on another device, use your home Wi-Fi: guest networks and phone hotspots
   often keep devices from seeing each other.
4. Assign your buttons on **Buttons**.

The left-hand Click V2 is not supported: it stays locked until the Zwift app has it
unlocked by Zwift's servers, about once a day. Zwift Play and Zwift Ride are not
supported either.

## Upgrading from 3.5 or a beta

Close Swift Click, then run the new Windows installer. It reuses the existing folder
and asks a running Swift Click to disconnect and close normally; if it does not close,
the installation stops rather than forcing it. On a Mac, replace the app in
Applications with the new one.

Everything is kept: button assignments, gestures, mouse positions, applications and
websites, routines, timings, language and appearance. The first start of 4.0 converts
3.5 settings to the new format and saves the previous file as
`controller.pre-v6.json` in the settings folder. The controller choice starts on
*Auto-detect*, which finds your Click as before. Upgrading from an earlier beta
(3.5.1 to 4.0.0 beta) changes nothing in your settings.

Upgrading from 4.0 to 4.1 keeps everything too. The new capture settings start with
their defaults; the first time you assign a Capture action, Swift Click asks where to
save screenshots and recordings.

Upgrading from 4.1 or 4.0 to 4.3 keeps everything as well. Swift Click asks once which
riding app you use; your buttons become that app's configuration, shown as **Default**,
and the other apps start from their own layout.

Upgrading from 4.3 to 5.0 keeps everything too. On Windows, MyWhoosh riders with a Zwift Click get one more
configuration, **Navigation**, for MyWhoosh's menus; the one you ride with stays selected. If you use the new
actions, read the end of the next section before going back to 4.3.

Before upgrading, you can also export your settings under **Settings →
Settings backup**.

## Going back to an earlier version

Keep the previous installer. Version 3.5.0 cannot read 4.0 settings: opened as they
are, it starts with empty assignments. To go back:

1. Close Swift Click and copy the whole settings folder somewhere safe.
2. In the settings folder, copy `controller.pre-v6.json` over `controller.json`.
3. Install 3.5.0 again and start it.

Changes made after the upgrade are not in `controller.pre-v6.json`. Keep the copy
from step 1 if you plan to return to 4.0 later.

Going back from 4.1 to 4.0 keeps your settings, except that 4.0 does not know the
Capture actions: if a gesture uses one, 4.0 reports that the settings could not be read
and starts with the defaults. Set those gestures to another action (or **None**) in 4.1
first, then install 4.0 again.

Swift Click 4.3 saves settings in a new format (schema 8) for saved button
configurations and the Shimano Di2. 4.1 and 4.0 cannot read it: opened as they are,
they report that the settings could not be read and start with the defaults. The first
start of 4.3 saves the 4.0 or 4.1 file as `controller.pre-v7.json` in the
settings folder. To go back to 4.1:

1. Close Swift Click and copy the whole settings folder somewhere safe.
2. In the settings folder, copy `controller.pre-v7.json` over `controller.json`.
3. Install 4.1 again and start it.

Changes made after the upgrade, such as configurations and the Di2, are not in
`controller.pre-v7.json`.

Swift Click 4.3 and earlier do not know the menu, Navigation, Free ride and configuration-switching actions. If a
button in use has one, 4.3 cannot read the settings and starts with empty assignments; the ones kept in
another configuration are cleared. Before going back, set those presses to **None** in the configuration
you ride with and select it, or restore a backup exported before the upgrade.

## Removal

Uninstalling on Windows removes the installed files and shortcuts. Settings, backups
and logs remain in `%LOCALAPPDATA%\SwiftClick` for a later reinstallation; delete
that folder with Swift Click closed to remove them. Screenshots and recordings stay in
the folder you chose for them. If an old unpacked Swift Click
browser extension is still present, remove it from the browser's Extensions page:
Swift Click no longer uses one.

## Silent deployment on Windows

Run as the intended Windows user, without elevation.

```powershell
.\SwiftClick-<version>-Setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG="installation.log"
```

Add `/TASKS="desktopicon"` for a desktop shortcut, or `/TASKS=""` to omit it. Silent
installation does not launch the app. Exit code 0 indicates success. Treat a
nonzero code as a failure and inspect the log. No automatic restart is requested.
See [DEPLOYMENT.md](DEPLOYMENT.md) for managed rollouts.
