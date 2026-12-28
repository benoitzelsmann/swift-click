# Swift Click 5.0.0 compatibility

What works, what was checked and what was not. Android has [its own section](#android).

| Component | Scope |
| --- | --- |
| Windows | Windows 10 22H2 or Windows 11, x64, Intel or AMD. Not Windows ARM. The installer is not code-signed |
| Mac | Apple Silicon (M1 and later), macOS 13 or newer. The app is not notarized |
| Zwift Click V2, right side | Y, A, B, Z and +; tested with firmware 1.2.0. *Keep awake* is experimental and for this firmware only: see [Installation](INSTALLATION.md#first-steps) |
| Zwift Click V1 | + and −, firmware 1.1.0 or later |
| Shimano Di2 (experimental) | 12-speed wireless derailleurs, in button mode or D-Fly; 11-speed wired systems through the EW-WU111 unit, in D-Fly. What was checked is in [Shimano Di2](DI2.md) |
| Not supported | Left Click V2 (Zwift's servers must unlock it about once a day), Zwift Play, Zwift Ride |
| Gears and riding app buttons | Over the local network, to every connected app that accepts the button; the app does not need to be in front |
| Steering | Over the network when the app announces it; with MyWhoosh, the A / D keys otherwise, with MyWhoosh in front |
| Media | Volume, mute, play / pause, previous / next track; video seek needs the keyboard focus in the player |
| Keyboard shortcuts | Ctrl / Alt / Shift / Win plus one key, sent to the window in front |
| Browser tabs | Edge, Chrome, Brave, Vivaldi and Opera on Windows; Safari, Chrome, Edge and Brave on a Mac. No browser extension |
| Captures | PNG screenshots, H.264 MP4 without sound, last 30 seconds at 720p: see [Buttons and actions](ACTIONS.md#screenshots-and-recordings) |
| Network ports | OpenBikeControl on TCP 8080, Direct Connect on TCP 36866, or a free port announced over mDNS when it is taken |

## MyWhoosh on screen

These actions read MyWhoosh's window on the computer. They were checked with MyWhoosh 5.7.0.

| Action | Checked |
| --- | --- |
| Junctions, Next direction | In MyWhoosh, at any Windows display scale and with the elevation profile open |
| ERG intensity | In live ERG workouts |
| U-turn, Pause / resume, Next interval, Free ride | On captures of the free ride and workout bars, from 1280×720 to 3840×2160 |
| Camera view | On one capture |
| Menus (Windows only) | On captures of MyWhoosh's pages, from 1280×720 to 3840×2160 |

## Riding apps

Swift Click announces one network service at a time, for the app chosen on the **Riding app** page:
OpenBikeControl for MyWhoosh and Incyclist, Wahoo Direct Connect for TrainingPeaks Virtual.

| App | Choose | Status |
| --- | --- | --- |
| MyWhoosh | MyWhoosh | Tested with MyWhoosh 5.7.0 |
| TrainingPeaks Virtual | TrainingPeaks Virtual | Checked: its pairing screen finds Swift Click and pairs it. Needs TPV 0.4.36 or later |
| Incyclist | Incyclist | Checked: discovery, connection and the buttons in a workout. Gear changes not checked. Needs Incyclist 1.3.6 or later |
| VoxVelo, Vieta, Sueur, Velotoss, Strappo | MyWhoosh | Should work, not tested |
| icTrainer, Biketerra, Ride Cave, Grimpa, Auuki | – | Not supported: they take controllers over Bluetooth only |
| Kardiacs, TrainerKit, Pedal Mania, SaddleOut | – | Not checked |

Each action is a press and a release: brake strength, a chosen gear or a target in watts are not sent.

## Android

| Component | Scope |
| --- | --- |
| System | Android 12 or newer, phone or tablet with Bluetooth Low Energy. Signed APK from GitHub Releases, not on the Play Store |
| Controllers | The same as on a computer, alone or together |
| Riding app on another device | MyWhoosh, Incyclist or TPV on a computer, tablet or TV on the same Wi-Fi, without Swift Click there |
| Riding app on the phone | MyWhoosh: gears, steering and the buttons it accepts, plus captures |
| Not available | The computer actions listed in the [Android guide](ANDROID.md#actions) |
| Checked | Samsung Galaxy S25 (Android 17) with a right Click V2 (firmware 1.2.0, *Keep awake* included), a Di2 RD-R8150 in button mode, and MyWhoosh 5.7.0 on a PC, then on the phone: gears, steering, stop and restart, media, screenshots and recordings |
| Not checked yet | Click V1 and D-Fly channels; a whole ride with MyWhoosh on the phone; TPV and Incyclist, on the phone or driven from it; MyWhoosh on an Apple TV or iPad; other phones and tablets |

## How it is tested

About 700 automated tests run on Windows and macOS for every change, and more than 100 for the Android core.
The maintainer also checked Swift Click on Windows and on Macs with Apple Silicon, with real controllers and
MyWhoosh.

Not checked yet on a computer: an installation on a clean PC, long recordings during a ride, a 90-minute ride with 30 minutes without a
press, routines started from the controller during a ride, clicks in real YouTube and Netflix pages, and
displays unplugged during use or placed left of or above the main one.

If something does not work, [report it](https://github.com/benoitzelsmann/swift-click/issues) with the
versions and the steps. Remove personal details, Bluetooth addresses and private paths from logs and pictures.
