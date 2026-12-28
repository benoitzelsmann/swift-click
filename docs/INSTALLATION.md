# Installing Swift Click

Swift Click runs on Windows, on Macs with Apple Silicon and on Android. You need Bluetooth, a supported
controller and a riding app (MyWhoosh, TrainingPeaks Virtual or Incyclist) on the same device or the same
local network. [Compatibility](COMPATIBILITY.md) lists what is supported and tested.

Download it from the [latest release](https://github.com/benoitzelsmann/swift-click/releases/latest).

## Windows

**SwiftClick-&lt;version&gt;-Setup.exe** runs on Windows 10 22H2 or Windows 11, x64, Intel or AMD. It needs
nothing else, no internet connection and no administrator rights.

1. Open it. It is not code-signed: if Windows SmartScreen warns, choose **More info → Run anyway**. To check
   the file, compare its SHA-256 with `SwiftClick-<version>-SHA256SUMS.txt` in the same release.
2. Follow the installer, in English. The desktop shortcut is optional.
3. If Windows Firewall asks, allow Swift Click on **private networks**: a riding app on another device
   connects to it. If you refused, allow it in Windows Security → Firewall & network protection → **Allow an
   app through firewall**. Your home network must also be *Private* in Windows Settings → Network & internet.

The program goes to `%LOCALAPPDATA%\Programs\Swift Click`; settings, backups and logs to
`%LOCALAPPDATA%\SwiftClick`, one set per Windows account.

**Microsoft Store.** Swift Click is also [in the Store](https://apps.microsoft.com/detail/9P98HKQ8D164) as
**Swift Click Controller**, without the unsigned-installer warning and updated by the Store. It is a separate
installation with its own settings, removed when you uninstall it. Move your settings with **Export settings**
and **Restore settings**, under **Settings → Settings backup**.

## Mac (Apple Silicon)

**SwiftClick-&lt;version&gt;-macOS-arm64.dmg** runs on M1 or later with macOS 13 or newer, not on Intel Macs.

1. Open the .dmg and drag Swift Click to Applications.
2. Open Swift Click. It is not notarized by Apple, so macOS refuses the first launch: go to System Settings →
   Privacy & Security and click **Open Anyway**.
3. Allow what it asks for: Bluetooth (controller), Local Network (riding app), Accessibility (keys, clicks,
   windows) and Automation for your browser (tabs). If the macOS firewall asks about incoming connections,
   choose **Allow**.
4. Junctions, ERG intensity, captures and window titles need **Screen Recording**: turn it on in System
   Settings → Privacy & Security → Screen Recording (add Swift Click with **+** if it is not listed), then
   quit and reopen Swift Click.

After an update, macOS may ask for Accessibility and Screen Recording again: remove the old Swift Click entry
from the list, then allow the new one. Settings are in `~/Library/Application Support/SwiftClick`, logs in
`~/Library/Logs/SwiftClick`.

## Android

Phones and tablets with Android 12 or newer: follow the [Android guide](ANDROID.md#install).

## First steps

![Controller page: choose Zwift Click, Shimano Di2 or both, then connect; a connected controller's card turns green](images/connections.png)

1. At first launch, choose English or French, then the app you ride with.
2. On **Controller**, choose *Zwift Click*, *Shimano Di2* or *Both*, wake the controller with a press and
   choose **Connect**. The **?** button of a card opens its guide. The **⚙** button opens its settings: the
   Click's model (*Auto-detect* by default) and **Forget this controller**, or the Di2's passkey and **Forget
   this Di2**.
3. On **Riding app**, choose your app and **Connect**, then pair Swift Click [in the app](#connect-your-riding-app).
4. On **Buttons**, keep the ready-made layout or change any press: see [Buttons and actions](ACTIONS.md).

Next time, **Start session** at the bottom of the side rail connects everything in use, and **Stop session**
ends it. The rail shows each connection, green when it is up, and why the last command failed if it did. In a
narrow window it folds to icons.

**Keep awake.** The right Click V2 sleeps after a minute without a press, so Swift Click restarts its
Bluetooth link before that. The **Keep awake** switch on the Click's card avoids these restarts, for firmware
1.2.0 only. It is experimental: it uses the firmware-update mechanism, can erase the secondary firmware slot,
and its long-term wear is unknown. Swift Click asks for your consent first.

## Connect your riding app

With the app on another device, use your home Wi-Fi: guest networks and phone hotspots often keep devices
from seeing each other. If your computer has several networks, choose the right one under **Local network** in
**Settings**.

- **MyWhoosh**, and other OpenBikeControl apps: on the pairing screen, click the **OpenBikeControl** handlebar
  icon and accept **OpenBikeControl Instance Found** with **YES**.
- **TrainingPeaks Virtual**: open the pairing screen and choose **Swift Click**.
- **Incyclist**: open the pairing screen and turn on **Swift Click** under *Controller*.

If MyWhoosh says **Dircon Service Unavailable**, choose **YES** and finish installing its service, with Bonjour
if it asks. Close and restart MyWhoosh, then connect again.

![MyWhoosh connection-service installation prompt](../swift_click/resources/assets/help/mywhoosh-service.png)

After sleep or a Wi-Fi cut, Swift Click comes back on the network by itself. If MyWhoosh does not, click its
OpenBikeControl icon again and accept with **YES**. Presses that could not be sent meanwhile are dropped, not
replayed late.

## Settings and help

**Settings** holds the appearance (light, dark or the system's), the language, the options of your riding app,
the local network, [captures](ACTIONS.md#screenshots-and-recordings), backups and updates. **Restore settings**
keeps a copy of your current settings first.

Swift Click checks for updates when you ask, or once a day if you accept. It shows the release notes and opens
the download page; it installs nothing by itself.

**Help** holds the guides, **Connection trouble?** with one line per symptom, the **Activity log** and
**Copy technical details**, which adds versions and connection states to a report without personal data.

## Upgrading

Export your settings first if you want a backup (**Settings → Settings backup**). On Windows, run the new
installer over the old version: it asks a running Swift Click to disconnect and close, and stops if it does
not. On a Mac, replace the app in Applications.

Assignments, positions, applications, routines, timings and preferences are kept.

### Upgrading from 3.5 or a beta

The first start converts the settings and keeps the old file in the settings folder. Each row also gets
what the rows below it say:

| Coming from | File kept | What is new in your settings |
| --- | --- | --- |
| 3.5 | `controller.pre-v6.json` | The controller choice starts on *Auto-detect* |
| 4.0 or 4.1 | `controller.pre-v7.json` | Swift Click asks which app you ride with; your buttons become its **Default** configuration |
| 4.3 | None | On Windows, MyWhoosh riders with a Zwift Click get a **Navigation** configuration beside theirs |

## Going back to an earlier version

An earlier version cannot read newer settings: it starts without your assignments.

**To 4.3.** It does not know the menu, **Next direction**, **Free ride** and configuration-switching actions.
Before leaving 5.0, set the presses that use them to **None** in the configuration you ride with, and select
it. In your other configurations, 4.3 clears them. Or restore a backup exported before the upgrade. Then
install 4.3.

**To 4.1, 4.0 or 3.5:**

1. Close Swift Click and copy the whole settings folder somewhere safe.
2. In the settings folder, copy `controller.pre-v7.json` (4.1 or 4.0) or `controller.pre-v6.json` (3.5) over
   `controller.json`.
3. Install the earlier version and start it.

Changes made since the upgrade are not in that file. 4.0 does not know the Capture actions of 4.1: set them to
**None** in 4.1 before you install 4.0.

## Removal

On Windows, uninstall Swift Click from Settings → Apps. On a Mac, quit it and move it to the Trash. Settings,
backups and logs stay for a later installation: delete the folders named above, with Swift Click closed, to
remove them. Screenshots and recordings stay in their folder. If an old Swift Click browser extension is
still there, remove it: it is no longer used.

## Silent deployment on Windows

Run as the intended Windows user, without elevation:

```powershell
.\SwiftClick-<version>-Setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG="installation.log"
```

Add `/TASKS="desktopicon"` for a desktop shortcut, or `/TASKS=""` to omit it. The app is not launched. Exit code
0 means success; otherwise read the log. See [DEPLOYMENT.md](DEPLOYMENT.md) for managed rollouts.
