# Swift Click for Android

Swift Click for Android turns a phone or tablet into the link between your controller and
your riding app: it reads the right-hand Zwift Click V2, the Zwift Click V1 or Shimano Di2
levers over Bluetooth, and sends gear changes, steering and the other buttons to MyWhoosh,
TrainingPeaks Virtual or Incyclist. It is the same app as on Windows and Mac, with the same
settings file, built for a phone.

It is free and open source (GPL-3.0), with no account, subscription or telemetry. It is not on
the Google Play Store: download the APK from the
[GitHub releases](https://github.com/benoitzelsmann/swift-click/releases/latest).

## What you need

- A phone or tablet with **Android 12 or newer** and Bluetooth.
- A right-hand Zwift Click V2, a Zwift Click V1 or a Bluetooth Shimano Di2 (see [Shimano Di2](DI2.md)).
- MyWhoosh on the same phone, or MyWhoosh, TrainingPeaks Virtual or Incyclist on a computer,
  tablet or TV connected to the **same Wi-Fi** as the phone.

## Install

1. On the phone, open the [latest release](https://github.com/benoitzelsmann/swift-click/releases/latest)
   and download **SwiftClick-&lt;version&gt;-Android.apk**.
2. Open the downloaded file. Android asks to allow your browser (or the Files app) to install
   unknown apps: allow it, go back and choose **Install**.
3. If Google Play Protect warns that the app is unknown, choose **More details → Install anyway**
   when it is offered. In some countries, Play Protect refuses apps downloaded with a browser that
   ask for accessibility access, which Swift Click uses for its screen actions: the installation
   then stops there.
   On a Samsung phone, **Auto Blocker** may stop the installation: turn it off in **Settings →
   Security and privacy → Auto Blocker**, install Swift Click, then turn it on again.
   The APK is signed by the project; you can compare its SHA-256 with the
   `SwiftClick-<version>-Android-SHA256SUMS.txt` file of the same release.
4. Open Swift Click and choose your language and the app you ride with. The first time you tap
   **Find**, allow **Nearby devices** (to find the controller) and **Notifications** (for the ride
   session).

**Updates.** **Help → Check for updates** tells you when a new version is out. Download the new
APK and install it over the old one: your settings are kept. On a Samsung phone, Auto Blocker may
stop an update too: turn it off for the time of the installation.

## Two ways to ride

On the **Riding app** page, *Where does the app run?*

### On another device

MyWhoosh, TPV or Incyclist runs on a computer, a tablet or a TV on the same Wi-Fi as the phone.
The phone takes the place of Swift Click on the computer: there is no Swift Click to install on the
other device. This is the way to use a Zwift Click with MyWhoosh on an Apple TV or an iPad.

On a Windows PC, MyWhoosh itself may ask to install its connection service or Bonjour: accept, then
close and restart MyWhoosh. Use your home Wi-Fi: guest networks and phone hotspots often keep the two
devices from seeing each other.

Gears, steering and the riding app's other buttons go over the network; music and video
actions work on the phone. Taps, junctions, ERG intensity and captures need the riding app on
the phone itself, so they are hidden in this mode.

### On this phone

MyWhoosh runs on the phone (or tablet) with Swift Click; TPV and Incyclist are not checked yet
this way. Everything above works, and
with **Screen actions** turned on Swift Click can also:

- choose MyWhoosh **junctions** (left, straight, right or the next direction),
- press MyWhoosh's **ERG intensity − / +**,
- touch a **position** you saved on the screen (a *Skip* button, for example),
- take a **screenshot**, saved in the gallery like Android's own.

Screen actions use an Android accessibility service. Swift Click uses it only when you press a
button assigned to one of these actions: it touches the screen, and for junctions and ERG it
reads one picture of the screen at that moment, on the phone. Nothing is kept or sent, and it
does not read what you type or what other apps show.

To turn it on: **Settings → Screen actions → Turn on**, then switch on Swift Click in Android's
accessibility settings. If Android says the setting is restricted (it does this for apps
installed outside the Play Store), open **App info** for Swift Click, tap **⋮ → Allow restricted
settings**, and try again.

## Connect

1. **Controller.** Choose *Zwift Click*, *Shimano Di2* or both. Wake the controller (press a
   button or a shifter) and tap **Find**. Close Zwift, and E-TUBE PROJECT for a Di2: a controller
   accepts one app at a time.
2. **Riding app.** Choose MyWhoosh, Incyclist or TrainingPeaks Virtual and where it runs.
3. **Start riding.** Swift Click then appears in the riding app: in MyWhoosh, tap or click the
   **OpenBikeControl** icon and accept with **YES**; in TPV, pair **Swift Click** on the pairing
   screen; in Incyclist, turn it on under *Controller* on the pairing screen.
4. **Buttons.** Tap a button on the controller photo (or press it on the controller) and pick an
   action for each press: Simple, Double, Long and Hold, as on the computer.

With a Di2 in **button mode**, Android may ask to pair it: the passkey is **000000** unless you
changed it in E-TUBE PROJECT. In button mode the derailleur does not shift while the session
runs, and shifts normally again as soon as it stops. **D-Fly** keeps real shifting and reads only
the switches you set to D-Fly Ch.1 to Ch.4.

## Actions

| Category | Actions |
| --- | --- |
| Riding app | Gear up / down, move left / right, and the buttons the app accepts (brake, pause, next interval, difficulty, camera and more in TPV; intensity and intervals in Incyclist) |
| Media | Volume up / down, mute, play / pause, previous / next track, for what plays on the phone |
| Video | Seek backward / forward in the video playing on the phone (turn on **Settings → Video seek** once) |
| On this phone's screen | Junctions, ERG intensity − / +, touch a saved position (with **Screen actions** on) |
| Captures | Screenshot (with **Screen actions** on), start / stop recording and **Save last 30 seconds**, filming the phone's screen without sound |

Recordings and the last 30 seconds need the riding app on the phone. Once the session runs, tap
**Allow screen video** on the **Riding app** page: Android asks again at each session. Videos go
to *Movies/Swift Click*, always in landscape: a riding app on its side fills the picture, whichever
way the phone was held when you allowed it. If the storage fills up, the recording stops and the ride
goes on.

Quick presses on ERG intensity add up; any other new action on the screen replaces the one under way.

Keyboard shortcuts, routines, mouse clicks at a pointer, window or browser-tab actions, MyWhoosh's
menus and the buttons of its ☰ bar (U-turn, pause, next interval, free ride) and changing
configuration from the controller are computer actions. A backup restored from a computer keeps them, shown as *computer only*.

## Long rides with the screen off

The ride runs as a session with a notification (**Stop the session** ends it). In
**Settings → Battery**, tap **Allow** to turn battery optimisation off for Swift Click, so Android
doesn't stop a ride with the screen off; on Samsung phones, also leave Swift Click out of
*Sleeping apps*. On Xiaomi, Redmi and similar phones, also let it start by itself (*Autostart* or
*Background autostart* in the phone's settings). If Android closes Swift Click anyway, a **Session ended** notification says so: open it
and start riding again.

When you stop, the session shows *Disconnecting…* until the controllers are let go (a few seconds, up
to half a minute if one is out of range), so the Di2 shifts normally again. **Start riding** comes back
after that.

**Keep the Click V2 awake** (Settings) applies to the right Click V2 with firmware 1.2.0, as on the
computer: the Click otherwise sleeps after a minute without a press, and Swift Click reconnects it.

## Settings backup

**Settings → Backup** exports and restores the same file as Swift Click on Windows and Mac: restore
a computer's backup on the phone to get your buttons, or the phone's on a computer.

## Good to know

- The left-hand Click V2 is not supported, on Android as on the computer: it needs a daily unlock
  from Zwift's servers.
- Swift Click needs Wi-Fi for the riding app link, even when the app runs on the phone. If the link
  cannot start, or the phone moves to another Wi-Fi, Swift Click tries again by itself.
- Everything stays on the phone: settings, logs and captures are not uploaded.

Report problems on [GitHub Issues](https://github.com/benoitzelsmann/swift-click/issues) (choose
*Android APK* under *Installed from*) or in the
[Facebook community](https://www.facebook.com/groups/1113287361465366/).
