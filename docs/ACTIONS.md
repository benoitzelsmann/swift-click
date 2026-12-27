# Applications, mouse clicks and routines

## Prepare your targets

1. In **My actions → Mouse positions**, give a point a name and choose Capture position.
   Swift Click hides for three seconds. Place the pointer on the target; capture
   saves a small preview and identifies the window under the pointer. Double-click
   a saved point to edit it or capture it again after a move or display change.
2. In **My actions → Applications and media**, add and name any open application window.
   **Detect** looks for MyWhoosh and media sessions reported by the system. It fills
   unconfigured defaults only when a single target is found. Otherwise select the window
   yourself. Selecting a browser (Edge, Chrome, Brave, Vivaldi or Opera; Safari, Chrome, Edge or Brave on a Mac)
   also shows its open tabs. Choose **Entire window** or select a tab. Tabs are matched by
   their address, not the video title; if several open tabs match, Swift Click asks which one.
3. Assign the MyWhoosh and Media defaults for direct arrow commands. Other saved windows can be
   used by routines. If several windows of the same app cannot be distinguished
   after a restart, select the intended one again.

## Choose a click

| Choice | Behaviour |
| --- | --- |
| Left click | One click at the current pointer, without selecting a window |
| Click saved position | Move to the point, click once and restore the pointer |
| Routine: Click position | Activate the selected window, verify the point is inside it and uncovered, then click once |

The pointer is not restored if you move the mouse yourself during the operation.
Restoring it does not restore keyboard focus. A routine's **Return to starting
window** option handles focus separately. Missing/changed displays block saved clicks.
Clicks do not detect a YouTube ad: the saved point must still correspond to the
visible **Skip / Ignorer** button. Test the position with the video visible first.

## Build a routine

Under **My actions → Routines**, choose **Advanced routines**, name the routine and add actions. Each action becomes a card in a
top-to-bottom diagram. Choose its saved target, then **Confirm action**. Reorder cards
by dragging or using the arrows. **Confirm action** returns directly to the action
choices. Click a numbered card to edit it again. **Save** commits the whole routine; **Cancel**
leaves the saved version unchanged. A routine supports up to 32 actions.

You can also drag an action from the choices into the sequence. A line shows the
insertion point; configure the action and confirm to insert it there. Drag existing
cards to reorder them, or use the bordered Up, Down and Remove controls below.

![Visual sequence with numbered, reorderable actions](images/routine-editor.png)

- **Open** starts the saved application if needed, or displays its existing window.
  For a named browser target, it selects the matching open tab.
- **Activate** displays an already open window.
- **Minimize / Close window** affect that window. Close is a normal close request;
  unsaved-document confirmations remain in control of the application.
- **Switch** alternates between two saved windows or between two tabs in one
  browser. A controller press from a third app displays the first target. **Test**
  uses the last target Swift Click successfully activated when the app is in
  front, so repeated tests alternate too. A final Switch leaves the target in front.
- **Click position** activates its window and checks the saved point before clicking.
  Selecting the point fills the associated window when the window field is empty.
- **Seek backward / forward** activates its window and sends a complete left/right
  key press. The video player needs keyboard focus inside the browser.
- **Wait** pauses between actions for 0.1–10 seconds.

Example: **Click position · Edge / Ignorer YouTube → Activate · MyWhoosh**.
Alternatively, a single click step with **Return to starting window** returns to
whichever app was active before the routine.
When testing from Swift Click, the starting window is Swift Click itself. With a
controller button during a ride, it is the window active at that moment.

After saving, use **Test** and **Stop**, then assign **Run routine** under
the **Buttons** page. Routines run once on Simple, Double or Long; they cannot
be repeated with Continuous hold. A new window action cancels the preceding
sequence. Disconnecting or closing Swift Click discards pending actions. If you
switch windows manually, the routine stops instead of pulling focus back.

![Selected routine in the catalogue](images/routines.png)

![Named mouse positions in the My actions catalogue](images/mouse-positions.png)

## Keep the controller simple

Choose **Manage presses** on the Buttons page: a check box appears beside each gesture.
Enable only the gestures you need, then choose **Done**. Simple reacts on release.
The following durations are defaults; edit them under **Timings**, beside **Manage presses** on the Buttons page.
Double adds up to 300 ms of waiting to Simple. Long reacts on release after 650 ms.
Continuous hold begins at 1.5 seconds and excludes the other gestures. Without
Long, an earlier release remains Simple; without Long or Hold, a prolonged press
also remains Simple. Disabled gestures retain their assignments.

Continuous hold allows only volume, video seeking and MyWhoosh moves. Volume and
video repeat; MyWhoosh moves stay held until release. Gears use OpenBikeControl
and do not depend on the foreground window.

Media also includes **Mute / unmute**, which toggles the system output mute once.
Assign it to Simple, Double or Long; it is excluded from Continuous hold. Gesture
timing details are displayed under **Timings** on the Buttons page. The old direct Switch
windows shortcut is no longer offered; add a Switch step to a named routine instead.

## Keyboard shortcuts

Choose **Keyboard** in the action picker: a dialog records the keys you press together,
for example *Ctrl + Shift + S*. Ctrl, Alt, Shift and Win buttons add or remove a
modifier; add **Win** with its button when Windows keeps a Win shortcut for itself.
**Save** assigns it. The shortcut goes to the window in front, as if typed on the
keyboard, and is stored as physical keys so AZERTY and QWERTY behave the same.
Shortcuts are available for Simple, Double and Long, not for Continuous hold.

## Screenshots and recordings

![MyWhoosh ride being recorded by Swift Click, with the red REC badge in the corner](images/recording.jpg)

Choose **Capture** in the action picker: **Screenshot**, **Start / stop recording** and
**Save last 30 seconds**. They are available for Simple, Double and Long, not for
Continuous hold. Files are named *Swift Click Screenshot / Recording / Replay* with the date
and time, and never replace an earlier file.

The first time you assign a Capture action, Swift Click asks where to save the files, then
says they go to that folder and that it can be changed at any time in **Settings →
Screenshots and recordings**; **Choose another folder** picks a new one at once. That card
also has **Change folder**, **Open folder**, **Default folder** to return to *Videos\Swift Click*
(*Movies/Swift Click* on a Mac),
and **Take a screenshot** and **Start recording** to try the settings without a controller.

- **What to capture** (Settings): the MyWhoosh window, recorded even when another
  window covers it, or the entire screen that shows MyWhoosh (the main screen otherwise).
  A minimized MyWhoosh, or one on another virtual desktop, cannot be captured. A screenshot
  taken while the last 30 seconds are not being kept shows the screen as it is, with any window
  in front of MyWhoosh.
- **Recording**: H.264 MP4 at the native resolution, up to 30 frames per second, without
  sound, hardware-encoded when the PC allows it. A red REC badge in the top-right corner of
  MyWhoosh shows the duration; it is excluded from screenshots and videos. Swift Click's
  header shows a red **Stop recording** button (click it to stop) and the tray icon a red
  dot. Closing Swift Click finishes the file first.
- **Last 30 seconds**: frames are kept in memory (720p, about 120 MB) only while the action
  is assigned to an enabled press and the controller session runs, and dropped when the
  session stops. Nothing is written to disk until you press the button.
- **Mac**: captures need the Screen Recording permission (System Settings → Privacy &
  Security → Screen Recording), like junction and ERG intensity detection.

## Adjustable durations

Use **Timings** on the Buttons page to change the following values and
choose **Save**, which closes the window. **Reset timings** fills in the defaults; save to confirm the reset.

| Setting | Default | Range |
| --- | --- | --- |
| Double-press window | 300 ms | 100–600 ms |
| Long press starts after | 650 ms | 200–2,000 ms |
| Continuous hold starts after | 1,500 ms | 500–5,000 ms |
| Volume repeat interval | 150 ms | 80–500 ms |
| Video repeat interval | 400 ms | 150–2,000 ms |

Hold must begin at least 100 ms after Long. The editor maintains this ordering.
An in-progress press or double retains its timing snapshot; new presses use the
saved settings. Timings do not change which actions support Continuous hold.

## Riding app actions

The first category of the action picker is named after the app you ride with, **MyWhoosh**,
**Incyclist** or **TPV**. It holds gears, steering and the app's own buttons: Brake, Pause, Resume,
Next interval, Previous interval, Difficulty + and −, U-turn, Camera view, HUD, Map, Power-ups 1 to 3 and Cruise
control. Swift Click offers only the buttons the connected app announces; with no app connected
it uses the list the last app sent. A long list is behind tabs, **Riding**, **Directions**, **ERG** (**Workout**
in TPV), **Navigation** and **Display**, and opens on the current action's. Brake and steering can stay down on a continuous hold.
Junctions and ERG intensity read MyWhoosh's window: they are offered only with MyWhoosh.
Besides left, straight and right, **Next direction** chooses the way after the one MyWhoosh shows as
chosen, round again from the left, so one button handles every junction. Quick ERG intensity
presses add up.
Incyclist takes gears, Difficulty + and − (named **Intensity + / −** there: the workout's
intensity, or the power outside a workout, 5 W per press) and Next / Previous interval; it has no
steering, so Move left / right is not offered with it.

MyWhoosh has no controller command for its **U-turn**: Swift Click opens the ☰ bar at the
bottom of the ride, presses U-turn and closes the bar again. MyWhoosh must be visible on this computer.
In a workout, **Pause / resume**, **Next interval** (MyWhoosh's *Skip*) and **Free ride** press the
other buttons of the same bar. A free ride's bar does not have them: Swift Click then says so and
clicks nothing. MyWhoosh has no button to turn ERG off.

**Camera view** opens the same bar, reads which of MyWhoosh's ten views is in use (the blue one),
presses the next one and closes everything again. With MyWhoosh on another device, Swift Click can only
send MyWhoosh's camera command, which opens the panel of views there: choose one on that screen.

Choose the app on the **Riding app** page, under *Which app do you ride with?*:

- **MyWhoosh**: the OpenBikeControl network service, also for the other OpenBikeControl apps.
- **Incyclist**: the same service. Start the connection, then turn on **Swift Click** under
  *Controller* in Incyclist's pairing screen.
- **TrainingPeaks Virtual**: start the connection, then pair **Swift Click** in TrainingPeaks
  Virtual's pairing screen.

## MyWhoosh menus

*Windows only for now.* **Menu up**, **down**, **left** and **right**, **Menu select** and **Menu back**
move through MyWhoosh's pages from the bike. Swift Click reads the page on screen and draws a blue
frame around the element chosen:

- The first press only shows the frame, on the page's main button or card. The arrows then move it;
  at the end of a list or a row of cards they scroll it. Presses in a row each count.
- **Menu select** clicks the framed element, then frames the next page. **Menu back** clicks the page's
  cross or back arrow.
- The frame goes away after 20 seconds without a press, or when MyWhoosh is covered, minimised or
  closed. It is not in your screenshots and videos.

The buttons you ride with work there too, without these actions: on a menu page, the junction left,
right and straight buttons move left, right and select. While the frame shows, gear up and
gear down move up and down; otherwise they change gear as always. On a ride there is no
frame: the menu actions say that there is no menu.

## Configurations

The **Configuration** bar at the top of the **Buttons** page keeps several named sets of button
assignments, each tied to MyWhoosh, Incyclist or TrainingPeaks Virtual. **New** starts one for the app you
ride with, from the current assignments; **Rename** and **Delete** change the selected one (the
last one cannot be deleted). Choosing a configuration of the other app switches the riding app
too, and choosing another app on the **Riding app** page brings back the last configuration used
with it, or starts one. Junction and ERG intensity actions are cleared in a TPV or Incyclist configuration.

The **Configuration** category of the action picker changes configuration from the controller, on
Simple, Double and Long. Its name shows for a moment over the ride:

- **Next configuration** goes round the configurations of the app you ride with.
- **Go to configuration** goes to the one you choose.
- **Switch to Navigation** goes to the one made for MyWhoosh's menus.

If the new configuration has no enabled press that changes configuration, the button you pressed is given one there,
so you can always come back.

**Navigation** is added once for MyWhoosh riders with a Zwift Click on Windows, beside the configuration
they ride with. Y, B, Z and A move up, down, left and right, **+** selects, a long **Z** goes back and a long
**+** returns to your ride's configuration. Assign **Switch to Navigation** to a press to get there. If
you delete it, that action makes it again. Swift Click always starts with a configuration to ride with, and
keeps the last 30 seconds while you are in Navigation if your ride's configuration saves them.

## Di2 buttons

*Checked on a bike with an Ultegra RD-R8150 and Dura-Ace levers: every switch arrives in button
mode and the D-Fly channels work. Other groupsets are not checked yet.* A connected Shimano Di2 appears beside the Click on the
**Buttons** page, with chips to switch between the two. Every Di2 key takes the same gestures and actions as a Click button. In
button mode there are six keys (left and right: outer paddle, inner paddle, hood button); in
D-Fly mode four (Channel 1 to 4), where the Di2 itself reports simple, double and long presses. Keep real shifting in mind: in button mode the
derailleur does not shift while Swift Click is connected. See [Shimano Di2](DI2.md).

## MyWhoosh service setup

On the pairing screen, select the OpenBikeControl handlebar icon. If **Dircon
Service Unavailable** appears, choose **YES** and finish installing the service.
Allow Bonjour installation if requested. **Close and restart MyWhoosh afterwards**,
then connect Swift Click and accept **OpenBikeControl Instance Found** with YES.

![MyWhoosh connection-service installation prompt](../swift_click/resources/assets/help/mywhoosh-service.png)

The app contains the same illustrated guide on the **Riding app** page (**MyWhoosh guide**), and in **Help → Guides**.
