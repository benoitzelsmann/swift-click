# Shimano Di2

Swift Click can use a Shimano Di2 as a controller, alone or beside a Zwift Click: the paddles and hood buttons
of your levers become buttons, with the same actions as the Click's.

> **Experimental.** Checked on a rear derailleur RD-R8150 (Ultegra, firmware 4.1.0.0) with Dura-Ace levers: the
> D-Fly channels work, and in button mode every paddle and hood button arrives, with simple, held and long
> presses. Other groupsets are not checked yet.

## What is supported

| System | Bluetooth | Input modes |
| --- | --- | --- |
| 12-speed with a wireless rear derailleur (Ultegra Di2 R8100, Dura-Ace Di2 R9200, 105 Di2 R7100) | Built into the derailleur (shows up as RDR followed by the model) | Buttons, or D-Fly channels |
| 11-speed wired (Ultegra R8050, Dura-Ace R9150 and similar) with the EW-WU111 wireless unit | The wireless unit (shows up as EWWU111) | D-Fly channels only |

Only one app can talk to the Di2 at a time, so close E-TUBE PROJECT on your phone first. Swift Click never
writes a setting to the Di2.

## Button mode or D-Fly

| | Buttons | D-Fly channels |
| --- | --- | --- |
| What you get | Six keys: outer paddle, inner paddle and hood button, left and right. Satellite switches are not used | Four keys, **Channel 1 to 4** |
| Setup in E-TUBE | None | Assign the switches you want to D-Fly Ch1 to Ch4 first |
| Real shifting | **Stops while Swift Click is connected**; comes back when it disconnects | Stays on |
| Passkey | Needed | Not needed |
| Pairing | Only if the system asks for it | Only if the system asks for it |
| Gestures | Simple, double, long and hold | Simple, double and long, reported by the Di2 itself |

Button mode opens the same session as E-TUBE PROJECT, and Shimano designed that session so that the derailleur
does not shift. Use it on a trainer, never on the road. Choose D-Fly to keep shifting.

## Default layouts

| Button | MyWhoosh | Incyclist | TPV |
| --- | --- | --- | --- |
| Right outer paddle (R1) | Gear down | Gear down | Gear down |
| Right inner paddle (R2) | Gear up | Gear up | Gear up |
| Left outer paddle (L1) | ERG intensity − | Intensity − | Difficulty − |
| Left inner paddle (L2) | ERG intensity + | Intensity + | Difficulty + |
| Left hood button (LH) | Junction left | Previous interval | Move left |
| Right hood button (RH) | Junction right | Next interval | Move right |
| D-Fly channel 1 | Junction left | Intensity − | Camera view |
| D-Fly channel 2 | Junction right | Intensity + | HUD |

All on a simple press; channels 3 and 4 are free. The long presses in this picture are examples, not defaults:

![Di2 buttons: the six lever switches with gears on the right paddles, ERG intensity on the left ones and junctions on the hood buttons](images/di2-buttons.png)

## Set up the D-Fly channels

Do this once, in Shimano's app.

1. Open **E-TUBE PROJECT Cyclist** on your phone and connect to the bike.
2. Go to **Customize**, then **Switch function**, and pick a switch that does not shift. The hood
   buttons are the usual choice; the paddles keep shifting.
3. Set it to **D-FLY Ch.1**, the next switch to **Ch.2**, and so on up to **Ch.4**, then tap **Apply**.
4. Close E-TUBE PROJECT, choose **D-Fly channels** on the Di2 card, and click **Connect**.
5. Press each switch: **Button input** shows **Ch1** to **Ch4**. Assign them on **Buttons**.

On the RD-R8150 we tested, the two hood buttons came already set to Ch1 and Ch2.

## Connect

1. Close E-TUBE PROJECT on your phone.
2. On **Controller**, under *Which controller do you use?*, choose **Shimano Di2**, or **Both** to use it beside a Click.
3. Press a shifter to wake the Di2, then click **Connect** on the Di2 card. Swift Click finds the Di2 and
   saves it; the card turns green once connected.
4. On Windows, Swift Click pairs with the passkey by itself; if it cannot, pair in Windows Settings,
   Bluetooth & devices, Add device. On a Mac, accept the pairing request and enter the passkey.
5. Press each paddle: **Button input** on the card shows what Swift Click receives.
6. Assign actions on **Buttons**. With **Both**, the **Click** and **Di2** chips at the top switch the editor.

The passkey is **000000** unless you changed it in E-TUBE PROJECT. The card's **⚙** button changes the one Swift
Click uses, not the Di2's. It is saved in plain text in `controller.json` and in the backups you export: keep
those files private.

## Forget the Di2

**Forget this Di2**, under the card's **⚙** button, clears the saved device so the next **Connect** searches
again. Your assignments stay. To remove the system's pairing too, open Windows Settings, Bluetooth & devices,
choose the Di2 and **Remove device** (on a Mac, forget it in System Settings, Bluetooth).

## Troubleshooting

- **Di2 not found**: press a shifter to wake it, close E-TUBE PROJECT, and stay within a few metres.
  If several Di2 systems are nearby, move the other bikes away.
- **Wrong Di2 passkey / Check the passkey**: enter the one set in E-TUBE PROJECT, six digits. Swift Click
  stops trying so the Di2 does not lock you out.
- **Login refused**: the Di2 rejected the login three times without saying whether the passkey is right. Press
  the button on the rear derailleur to wake it, check the passkey in E-TUBE PROJECT, then click **Connect**. If
  it keeps happening, use D-Fly, which needs no login.
- **Pairing needed**: pair the Di2 in the system's Bluetooth settings with its passkey, then connect again.
- **Connected but no button input**: you are probably on a wired 11-speed system, or on a 12-speed one
  whose levers are connected by cable, or your firmware sends a different message. Try D-Fly, and run
  the diagnostic below.
- **Left and right are swapped** in button mode: some bikes number their levers the other way round.
  Assign the actions the other way round on **Buttons**.
- **The derailleur does not shift**: expected in button mode while connected. Click **Disconnect**, close
  Swift Click or switch to D-Fly. If Swift Click could not end the session (a crash, the PC switched off or
  asleep, Bluetooth lost), connect to the bike once with E-TUBE PROJECT and leave it: the derailleur shifts
  again.

## Help check the buttons: the diagnostic tool

If you have another groupset, you can check its button messages for everyone. From a copy of the
[source code](DEVELOPMENT.md), with the Di2 awake and E-TUBE PROJECT closed:

```text
py tools/di2_probe.py              # button mode, asks you to press each paddle in turn
py tools/di2_probe.py --dfly       # D-Fly channels
py tools/di2_probe.py --scan-only  # only list the Shimano devices around
```

It prints each raw message next to how Swift Click reads it, and saves `di2-probe.json`. Send that file with
your groupset model and derailleur firmware; it holds the Di2's Bluetooth address. The tool never writes a
setting, and the derailleur shifts again when it ends.
