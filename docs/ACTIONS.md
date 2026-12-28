# Buttons and actions

What each press can do in the Windows and Mac app. On a phone, a part of these actions is available: see the
[Android guide](ANDROID.md#actions).

## Gestures

Each button has four gestures, each with its own action:

| Gesture | When it fires (default timings) |
| --- | --- |
| **Simple** | On release of a short press. If Double is enabled on the same button, up to 300 ms later |
| **Double** | Two presses within 300 ms |
| **Long** | On release of a press held for 650 ms or more |
| **Continuous hold** | While the button is held, from 1.5 seconds; it excludes the other gestures |

To choose the gestures in use, open **Buttons**, choose **Manage presses**, tick them beside each button,
then choose **Done**. A gesture you switch off keeps its action. Without Long, a press released before
Continuous hold counts as Simple; without either, any long press does.

Continuous hold accepts only volume, video seeking, Move left / right and Brake. Volume and video seeking
repeat; steering and Brake stay down until you release.

**Timings**, beside **Manage presses**, changes the durations. **Save** closes the window; **Reset
timings** fills in the defaults, then save.

| Setting | Default | Range |
| --- | --- | --- |
| Double-press window | 300 ms | 100–600 ms |
| Long press starts after | 650 ms | 200–2,000 ms |
| Continuous hold starts after | 1,500 ms | 500–5,000 ms, at least 100 ms after Long |
| Volume repeat interval | 150 ms | 80–500 ms |
| Video repeat interval | 400 ms | 150–2,000 ms |

## Default layouts

A new installation starts with the layout of your riding app, ready to ride.

**Zwift Click V2 with MyWhoosh**

| Button | Simple | Double | Long | Continuous hold |
| --- | --- | --- | --- | --- |
| **Y** | Gear up | Junction straight | ERG intensity + | – |
| **B** | Gear down | – | ERG intensity − | – |
| **Z** | Junction left | – | Previous track | Move left |
| **A** | Junction right | – | Next track | Move right |
| **+** | Play / pause | Screenshot | Save last 30 seconds | – |

**Zwift Click V2 with Incyclist or TrainingPeaks Virtual (TPV)**: gears, tracks and **+** are the same. The
rest changes:

| Button | Incyclist | TPV |
| --- | --- | --- |
| **Y** | Long: Intensity + | Double: Next interval · Long: Difficulty + |
| **B** | Long: Intensity − | Long: Difficulty − |
| **Z** | Simple: Previous interval | Simple: Camera view · Hold: Brake |
| **A** | Simple: Next interval | Simple: HUD |

**Zwift Click V1**, with every app: **+** Gear up, **−** Gear down.

**Shimano Di2**: see [its default layouts](DI2.md#default-layouts).

## Assign an action

1. On **Buttons**, click a gesture beside its button. With two controllers, the **Click** and **Di2** chips
   at the top choose which one you edit.
2. Pick a category: your riding app (**MyWhoosh**, **Incyclist** or **TPV**), **Media**, **Mouse**,
   **Routines**, **Keyboard**, **Capture** or **Configuration**.
3. Pick the action and choose **Save**.

Switching between a Click V1 and a V2 keeps every assignment; they share **+**. **Reset** brings the default
layout of the controller shown back, after asking.

## Riding app actions

![MyWhoosh's actions behind four tabs, open on Directions: left turn, straight on, right turn, Next direction and U-turn](images/mywhoosh-actions.png)

Gears, steering and the app's own buttons (Brake, Pause, Next interval, Difficulty, Camera view, HUD, Map,
Power-ups and others) go over the network, so the app does not need to be in front. Swift Click offers only
the buttons the connected app accepts; with no app connected, those of the last one. A long list is split
into tabs.

Incyclist takes gears, **Intensity + / −** (the workout's intensity, or the power outside a workout, 5 W per
press) and Next / Previous interval. It has no steering.

The actions below exist only with MyWhoosh on this computer, Windows or Mac. When you press, Swift Click brings
MyWhoosh to the front, reads its window, clicks for you and puts the pointer back.

| Action | What it does |
| --- | --- |
| **Junction left / straight / right** | Finds the tile whose arrow points that way, clicks it and checks that MyWhoosh took it. If that direction is not offered, nothing is clicked |
| **Next direction** | Chooses the way after the one MyWhoosh shows as chosen, round again from the left: one button handles every junction |
| **ERG intensity − / +** | Clicks − or + in MyWhoosh's *Intensity* bar. Quick presses add up. If the bar is not shown, nothing is clicked |
| **U-turn** | Opens the ☰ bar at the bottom of the ride, presses U-turn and closes the bar |
| **Pause / resume**, **Next interval**, **Free ride** | Press *Pause* or *Resume*, *Skip* and *Free Ride* in the same bar, during a workout only. MyWhoosh has no button to turn ERG off |
| **Camera view** | Goes to the next of MyWhoosh's ten views. With MyWhoosh on another device, it only opens the panel of views there |

The **MyWhoosh** card in **Settings** has three options:

- *Directions sent by*: the network (default), or the A / D keys, which need MyWhoosh in front.
- *Direction key duration*: 500 ms by default, from 100 to 2,000 ms.
- *ERG intensity step*: 1 % per press by default, up to 10 %.

## MyWhoosh menus

*Windows only for now.* **Menu up**, **down**, **left** and **right**, **Menu select** and **Menu back**
move through MyWhoosh's pages from the bike. Swift Click reads the page and draws a blue frame around the
chosen element:

- The first press only shows the frame, on the page's main button or card. The arrows then move it; at the
  end of a list or a row of cards they scroll it. Presses in a row each count.
- **Menu select** clicks the framed element, then frames the next page. **Menu back** clicks the page's
  cross or back arrow.
- The frame goes away after 20 seconds without a press, or when MyWhoosh is covered, minimised or closed.
  It is not in your screenshots and videos.

Your riding buttons work there too: on a menu page, junction left, right and straight move left, right and
select. While the frame shows, gear up and gear down move up and down; otherwise they change gear as always.
On a ride there is no frame, and the menu actions say that there is no menu.

## Configurations

The **Configuration** bar at the top of **Buttons** keeps several named sets of assignments. It shows those of
the app you ride with; each app keeps at least one. **New** starts one from the current assignments,
**Rename** and **Delete** change the selected one. Choosing another app on the **Riding app** page brings back
its last configuration, or starts one. Junction and ERG intensity actions are cleared in a TPV or Incyclist
configuration.

The **Configuration** category changes configuration from the controller, on Simple, Double and Long. The new
name shows for a moment over the ride:

- **Next configuration** goes round those of the app you ride with.
- **Go to configuration** goes to the one you choose.
- **Switch to Navigation** goes to the one made for MyWhoosh's menus.

If the new configuration has no enabled press that changes configuration, the button you pressed is given one
there, so you can always come back.

**Navigation** is added once for MyWhoosh riders with a Zwift Click on Windows. Y, B, Z and A move up, down,
left and right, **+** selects, a long **Z** goes back and a long **+** returns to your ride's configuration.
Assign **Switch to Navigation** to a press to get there; if you deleted it, that action makes it again. Swift
Click always starts with a configuration to ride with.

## Media

- **Volume up / down** and **Mute / unmute** act on the system's sound.
- **Play / pause**, **Previous track** and **Next track** work with Spotify, Deezer, YouTube, Netflix and any
  player that answers the system's media keys.
- **Seek backward / forward** brings the window that is playing to the front, found by itself, and sends a left
  or right arrow. The video player needs the keyboard focus inside the browser.

## Keyboard shortcuts

Choose **Keyboard** and press the keys together, for example *Ctrl + Shift + S*, then **Save**. The Ctrl, Alt,
Shift and Win buttons add or remove a modifier; add **Win** with its button when Windows keeps a Win shortcut
for itself. The shortcut goes to the window in front. It is stored as physical keys, so AZERTY and QWERTY
behave the same. On a Mac, Win is Command and Alt is Option.

## Screenshots and recordings

![Capture actions in the action picker: Screenshot, Start / stop recording and Save last 30 seconds](images/capture-actions.png)

Captures need no other program. They work on Simple, Double and Long.

- **Screenshot** saves a PNG.
- **Start / stop recording** saves an H.264 MP4 at the native resolution, up to 30 frames per second, without
  sound. A red REC badge with the duration shows in the corner of the ride, but not in the video. Swift
  Click's side rail shows a red **Stop recording** button and the tray icon a red dot. Closing Swift Click
  finishes the file first.
- **Save last 30 seconds** saves what just happened, at 720p. While this action is on an enabled press and the
  session runs, the last 30 seconds are kept in memory (about 120 MB). Nothing is written to disk until you
  press, and they are dropped when the session stops.

![MyWhoosh ride being recorded by Swift Click, with the red REC badge in the corner](images/recording.jpg)

On a new installation with a Click V2, a double press of **+** already takes a screenshot and a long press
saves the last 30 seconds, in the default folder. Set the long press to **None** if you do not want them kept
in memory.

Files go to *Videos\Swift Click* (*Movies/Swift Click* on a Mac), named *Swift Click Screenshot*,
*Recording* or *Replay* with the date and time; they never replace an earlier file. The first time you assign
a Capture action yourself, Swift Click asks for the folder. **Settings → Screenshots and recordings** has:

- **Change folder**, **Open folder** and, once you chose another folder, **Default folder**.
- **What to capture**: the riding app's window, recorded even when another window covers it, or the entire
  screen that shows it. A window that is minimized or on another virtual desktop cannot be captured. A
  screenshot taken while the last 30 seconds are not being kept shows the screen as it is, with any window in
  front.

On a Mac, captures need the Screen Recording permission: see [Installation](INSTALLATION.md#mac-apple-silicon).

## Applications and media

![Applications and media: MyWhoosh, always found by itself, and a YouTube tab in Edge](images/windows.png)

Save the applications and websites your routines use. Under **My actions → Applications and media**, choose
**Add destination**, then:

- *Choose an open window*. For a browser, pick **Entire window** or one of its tabs.
- *Set up a website*: a known service or your own address.

Browsers: Edge, Chrome, Brave, Vivaldi and Opera on Windows; Safari, Chrome, Edge and Brave on a Mac. Tabs are
matched by their address, not the video title; if several match, Swift Click asks which one. Your riding app
is always found by itself, and Swift Click never minimizes or moves it.

## Mouse clicks

To save a point, open **My actions → Mouse positions**, choose **Add a position**, name it and choose
**Capture in 3 seconds**. Swift Click hides while you place the pointer, then keeps a small preview and the
window under it. Choose **Save**. Double-click a saved point to edit it, or to capture it again after a window
or display change.

| Choice | Behaviour |
| --- | --- |
| **Left click** | One click where the pointer is |
| **Click saved position** | Moves to the point, clicks once and puts the pointer back. The window under the point is not checked |
| **Click position**, in a routine | Activates the window, checks that the point is inside it and uncovered, then clicks once |

The pointer is not put back if you move the mouse meanwhile. A point on a missing or changed display is not
clicked. Clicks do not detect a YouTube ad: save the point with the **Skip** button visible, and test it.

## Routines

A routine runs several steps from one press. Under **My actions → Routines**:

- **New action** makes one from a template: *Show a medium*, *Return to MyWhoosh*, *Switch game and medium* or
  *Click then return to MyWhoosh* (with the name of your riding app).
- **Advanced routines** builds your own, up to 32 steps. Pick a step, choose its target and **Confirm
  action**, or drag it into the sequence. Drag the cards or use the arrows to reorder them, click a card to
  edit it, then **Save**.

![Visual sequence with numbered, reorderable actions](images/routine-editor.png)

| Step | What it does |
| --- | --- |
| **Open** | Starts the application or website, or shows it if it is already open |
| **Activate** | Shows a window or tab that is already open |
| **Switch** | Alternates between two windows, or two tabs of one browser |
| **Click position** | Clicks a saved point inside its window |
| **Seek backward / forward** | Activates the window and sends a left or right arrow |
| **Minimize / Close window** | Never the riding app. Close is a normal close: the application can still ask to save |
| **Wait** | Pauses 0.1 to 10 seconds |

**Return to starting window** goes back to the window that was active before the routine. Example: *Activate
YouTube*, *Click position Skip ad*, with **Return to starting window** on.

![Routine catalogue with Edit, Duplicate, Test and Delete](images/routines.png)

Try it with **Test**, then assign it on **Buttons**, under **Routines**, to Simple, Double or Long. A new
window action cancels the routine under way, and so does disconnecting. If you switch windows yourself, the
routine stops instead of pulling focus back.
