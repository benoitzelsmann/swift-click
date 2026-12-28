# Swift Click for Android

Swift Click for Android reads your controller over Bluetooth and sends gear changes, steering and the other
buttons to MyWhoosh, TrainingPeaks Virtual (TPV) or Incyclist. It is free, with no account or telemetry, and
uses the same settings file as the Windows and Mac app.

## What you need

- A phone or tablet with **Android 12 or newer** and Bluetooth.
- A right-hand Zwift Click V2, a Zwift Click V1 or a [Shimano Di2](DI2.md). The left-hand Click V2 is not
  supported: it needs a daily unlock from Zwift's servers.
- MyWhoosh on the same phone, or MyWhoosh, TPV or Incyclist on a computer, tablet or TV connected to the
  **same Wi-Fi** as the phone.

## Install

Swift Click is not on the Google Play Store.

1. On the phone, open the [latest release](https://github.com/benoitzelsmann/swift-click/releases/latest)
   and download **SwiftClick-&lt;version&gt;-Android.apk**.
2. Open the downloaded file. Android asks to allow your browser (or the Files app) to install
   unknown apps: allow it, go back and choose **Install**.
3. If Google Play Protect warns that the app is unknown, choose **More details → Install anyway**,
   or let it scan the app when it offers to. On a Samsung phone, **Auto Blocker** may stop the installation:
   turn it off in **Settings → Security and privacy → Auto Blocker**, install Swift Click, then turn it on
   again.
4. Open Swift Click and choose your language and the app you ride with. The first time you tap
   **Find**, allow **Nearby devices** (to find the controller) and **Notifications** (for the ride
   session).

The APK is signed by the project; to check it, compare its SHA-256 with
`SwiftClick-<version>-Android-SHA256SUMS.txt` in the same release.

**Updates.** **Help → Check for updates** tells you when a new version is out. Install the new APK over the old
one: your settings are kept. Auto Blocker may stop an update too.

## Two ways to ride

On the **Riding app** page, *Where does the app run?*

### On another device

MyWhoosh, TPV or Incyclist runs on a computer, a tablet or a TV on the same Wi-Fi. The phone takes the place of
Swift Click there, so there is nothing to install on that device. This is the way to use a Zwift Click with
MyWhoosh on an Apple TV or an iPad.

Checked with MyWhoosh on a PC. TPV and Incyclist driven from the phone, and MyWhoosh on an Apple TV or iPad,
have not been tried on a ride yet.

Use your home Wi-Fi: guest networks and phone hotspots often keep the two devices from seeing each other. Pair
Swift Click in the riding app [as with the computer version](INSTALLATION.md#connect-your-riding-app); on a
Windows PC, MyWhoosh may ask to install its connection service.

### On this phone

MyWhoosh runs on the phone or tablet with Swift Click, which can then also take captures. TPV and Incyclist
are not checked this way.

## Actions

| Category | Actions |
| --- | --- |
| Riding app | Gear up / down, move left / right, and the buttons the app accepts (brake, pause, next interval, difficulty, camera and more in TPV; intensity and intervals in Incyclist) |
| Media | Volume up / down, mute, play / pause, previous / next track, for what plays on the phone |
| Captures | Screenshot, start / stop recording and **Save last 30 seconds**, without sound, with the riding app on the phone |

For captures, start the session, then tap **Allow screen video** on the **Riding app** page, or on **Buttons**
once a capture is assigned, and choose the entire screen, not a single app. Android asks again at each
session. Screenshots go to *Pictures/Swift Click* and videos, always in landscape, to *Movies/Swift Click*. A
short message confirms each capture; it can appear at the start of a video. If the storage fills up, the
recording stops and the ride goes on.

Junctions, ERG intensity, saved positions, video seek, keyboard shortcuts, routines, mouse clicks, window and
browser-tab actions, MyWhoosh's menus and the buttons of its ☰ bar (U-turn, pause, next interval, free ride)
and changing configuration from the controller need a computer. A backup restored from a computer keeps them,
shown as *computer only*.

## Long rides with the screen off

The ride runs as a session with a notification (**Stop the session** ends it). In **Settings → Battery**, tap
**Allow** to turn battery optimisation off for Swift Click, so Android does not stop a ride with the screen
off. On Samsung phones, also leave Swift Click out of *Sleeping apps*. On Xiaomi, Redmi and similar phones,
also let it start by itself (*Autostart* or *Background autostart* in the phone's settings). If Android closes
Swift Click anyway, a **Session ended** notification says so: open it and start riding again.

When you stop, the session shows *Disconnecting…* until the controllers are let go: a few seconds, up to half a
minute if one is out of range. The Di2 then shifts normally again and **Start riding** comes back.

**Settings → Keep the Click V2 awake.** The right Click V2 sleeps after a minute without a press, so Swift Click
restarts its Bluetooth link before that, after 45 seconds by default. The separate **Keep awake** switch, for
firmware 1.2.0 only, avoids these restarts. It is experimental, uses the firmware-update mechanism, can erase
the secondary firmware slot, and asks for your consent first.

## Settings backup

**Settings → Backup** exports and restores the same file as Swift Click on Windows and Mac. Stop the session
before you restore. After a backup from a Mac, tap **Find** again: a Mac names controllers differently.

## Good to know

- Swift Click needs Wi-Fi for the riding app link, even when the app runs on the phone. If the link
  cannot start, or the phone moves to another Wi-Fi, Swift Click tries again by itself.
- After a Wi-Fi cut, or once you stop and start the session again, MyWhoosh may not come back on its own:
  click its **OpenBikeControl** icon again and accept with **YES**.
- If MyWhoosh on a computer finds Swift Click but **YES** does not connect, turn off the computer's VPN: it
  can take the traffic meant for the phone.
- Settings, logs and captures are not uploaded: see [Privacy](PRIVACY.md#android).

Report problems on [GitHub Issues](https://github.com/benoitzelsmann/swift-click/issues) (choose
*Android APK* under *Installed from*) or in the
[Facebook community](https://www.facebook.com/groups/1113287361465366/).
