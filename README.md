# Swift Click

Use a **Zwift Click or Shimano Di2 levers with MyWhoosh, TrainingPeaks Virtual or Incyclist**, from Windows, Mac or an Android phone. Free and open source, with no account, subscription or telemetry.

**[Download](https://github.com/benoitzelsmann/swift-click/releases/latest)** · [Microsoft Store](https://apps.microsoft.com/detail/9P98HKQ8D164) · [Website and guides](https://swiftclick.org/) · [Community](https://www.facebook.com/groups/1113287361465366/) · [Report an issue](https://github.com/benoitzelsmann/swift-click/issues)

![Buttons page: every press of the Zwift Click has its own action](docs/images/controller-buttons.png)

## What it does

Many trainers come with a Zwift Cog and Click, but the Click does not pair with MyWhoosh for shifting. Swift Click reads the controller over Bluetooth and passes each press to your riding app over the local network, through the open [OpenBikeControl](https://github.com/OpenBikeControl/openbikecontrol-protocol) protocol. Each button can have a simple, double, long and held press, each with its own action.

| | Windows | Mac | Android |
|---|:---:|:---:|:---:|
| Gears, steering and the riding app's other buttons | ✓ | ✓ | ✓ |
| Volume, play / pause, previous and next track | ✓ | ✓ | ✓ |
| Screenshots, recording, *Save last 30 seconds* | ✓ | ✓ | riding app on the phone |
| MyWhoosh junctions, U-turn, camera view, ERG intensity and workout buttons | ✓ | ✓ | – |
| Video seek, keyboard shortcuts, saved mouse clicks, routines | ✓ | ✓ | – |
| MyWhoosh menus from the bike | ✓ | – | – |

On Android, the riding app can run on the phone itself (MyWhoosh) or on a computer, tablet or TV on the same Wi-Fi.

## Supported controllers

- **Zwift Click V2, right-hand side** (Y, A, B, Z, +) and **Zwift Click V1** (+ and −).
- **Shimano Di2** with Bluetooth: paddles and hood buttons act as buttons. Checked with an Ultegra RD-R8150 and Dura-Ace levers. The derailleur does not shift while its buttons are in use, so keep it for the trainer: see [Shimano Di2](docs/DI2.md).

The left-hand Click V2 is not supported: Zwift's servers must unlock it about once a day. Zwift Play and Zwift Ride are not supported either.

## Install

| System | File in the [latest release](https://github.com/benoitzelsmann/swift-click/releases/latest) | First launch |
|---|---|---|
| Windows 10 22H2 or 11, x64 | **Setup.exe**, or the [Microsoft Store](https://apps.microsoft.com/detail/9P98HKQ8D164) | The installer is unsigned: **More info → Run anyway** |
| Mac with Apple Silicon, macOS 13 or later | **macOS-arm64.dmg** | Not notarized: System Settings → Privacy & Security → **Open Anyway** |
| Android 12 or later | **Android.apk** | Allow your browser to install apps |

Then:

1. **Controller**: choose yours, wake it and **Connect**.
2. **Riding app**: choose your app and **Connect**. In MyWhoosh, click the **OpenBikeControl** handlebar icon and accept with **YES**. In TrainingPeaks Virtual or Incyclist, turn on **Swift Click** on the pairing screen.
3. **Buttons**: keep the ready-made layout or change any press.

To update, install the new version over the old one: your settings are kept. The [installation guide](docs/INSTALLATION.md) covers permissions, updates and going back.

## Documentation

- [Installation](docs/INSTALLATION.md) and [Android](docs/ANDROID.md)
- [Buttons and actions](docs/ACTIONS.md): gestures, captures, routines, configurations, MyWhoosh menus
- [Shimano Di2](docs/DI2.md)
- [Compatibility](docs/COMPATIBILITY.md) and [privacy](docs/PRIVACY.md)
- [Development](docs/DEVELOPMENT.md): run from source, code map, tests and builds

## Contribute and support

Bug reports, ideas and pull requests are welcome in [GitHub Issues](https://github.com/benoitzelsmann/swift-click/issues); the [Facebook group](https://www.facebook.com/groups/1113287361465366/) is the place for setup help and sharing layouts. If Swift Click makes your rides better, you can [buy me a coffee](https://ko-fi.com/E0R52AQP7G).

Swift Click is released under the [GNU GPL v3.0](LICENSE). It is an independent project, not affiliated with Zwift, MyWhoosh, TrainingPeaks, Incyclist or Shimano; product names and logos belong to their owners.
