# Windows switching and named browser tabs — 1.5.0 local validation

MyWhoosh was confirmed to cover its monitor during the switch investigation.
Leaving a fullscreen MyWhoosh window now uses a normal minimize transition before
activating the destination; returning restores it. No foreground policy or topmost
setting is changed. Owned game surfaces count as the same game for switching.
The usual activation, cancellation and no-input-on-failure guards remain.

In Actions → Windows, add an open Edge or Chrome window, choose Read browser tabs,
select a tab, and save the target. The match uses text in the tab title. Multiple
matching tabs or a missing tab block the action. The target can be reused by
routine steps and as the Media default. A routine can switch between two tabs
in the same window.

The helper walks browser chrome and excludes Document subtrees. It reads tab names
and selection state; it does not inspect page content, browsing history or URLs.
It verifies the window still belongs to Edge/Chrome and that the browser has focus
before selecting. Requests expire, run in a separate bounded process, and are not
queued for reconnection. JSON transport escapes Unicode independently of the PC's
console code page. The helper is bundled; no extension or debugging port is used.

The source regression suite passes 161 tests, including owned-game switching,
fullscreen minimize eligibility, tab validation, missing/ambiguous tab rejection,
selection before keys, same-window tab switching and target persistence without
temporary handles. Real Edge checks selected YouTube, restored the original tab
and original window without injecting keys or clicks. Three game/browser switches
and restoration also succeeded. In isolated profiles, the packaged helper listed
two local test tabs in Edge and Chrome, selected a tab with an accented title,
and restored the initial selection. The 1.4.0 upgrade preserved the controller
configuration byte for byte.

Netflix playback and use during a ride remain to be tested. A video player must
have keyboard focus for seek commands. Open selects a matching existing tab.
Minimize and Close apply to whole windows and cannot target a saved tab.
The helper has the same per-user privileges as the app. Elevated or unresponsive
browsers can deny accessibility/activation; requests stop instead of sending input
to a different target. This version still needs a controller-driven ride check.
