# Swift Click 1.2.2 draft qualification

1.2.2 enlarges the routine name field, removes the redundant Add action link and
end-of-sequence rectangle, and gives reorder/remove controls visible borders.
Actions can be dragged from the palette to a chosen insertion point; confirmation
adds the configured node there. Existing nodes remain draggable. The regression
test covers insertion order, model reordering and persistence of the resulting
sequence. These changes do not alter the window-control engine.

1.2.1: 143 automated tests passed. The routine editor returns to action choices
after confirmation; numbered nodes have larger type and a separate connecting
rail. Final Switch steps cannot immediately return and undo themselves. This
normalization also covers existing routines without resetting button assignments.

The native adapter retries activation with a temporary input-queue attachment,
always detached in finally, without synthetic Alt keys/clicks or global Windows
policy changes. It skips attachment when a physical key/button is held or a
window is hung. Mock tests cover cleanup after rejection and exceptions.
A GUI-triggered source test completed six actual MyWhoosh/media switches and a
routine return, without sending keys/clicks to either target. An unattended shell
context still refused activation; this is not yet a complete BLE/ride qualification.

The 1.2.0 installer is a draft release candidate. Its product version is 1.2.0; it does
not imply that unperformed hardware or clean-PC tests have passed.

## Acceptance gates

### 1.2 results

- 138 automated tests passed, including schema-3 migration with a byte-for-byte
  backup, stable window/routine references, diagram edits, ordering, cancellation,
  invalid targets, normal-close refusal and media-session ambiguity.
- English/French layouts rendered at 100%, 125%, 150% and 200%, including the
  visual editor and window catalogue. The supplied service prompt is included
  unmodified, with full-image enlargement and an explicit MyWhoosh restart step.
- Native mouse tests passed on both attached displays (120/96 DPI): one click per
  action and cursor restoration. Native minimize and normal close passed on
  disposable fixture windows, preserving the other fixture window.
- Read-only automatic discovery found one MyWhoosh and one media candidate on
  this PC. A live focus check completed one switch; Windows refused a later
  activation and the original focus could not be restored. No keys or clicks
  were sent. Successful repeated physical switching still needs qualification.
- The isolated 1.2 installer passed startup, schema-2 migration, running-app
  upgrade, runtime cleanup and uninstall, preserving user data and shortcuts.
- The real installed 1.2.0 executable matches the frozen build and responds.
  Its existing schema-4 configuration and button assignments remained unchanged.
  Schema-3 to schema-4 backup/conversion was separately tested in isolation.
- Frozen archive inspection confirmed all new UI, detection and Windows Media
  Control modules are bundled. Dependency versions and notices match the lock.

The following sections retain earlier hardware evidence and outstanding gates.

- Full Python test suite, covering gesture boundaries, exclusive holds, cancellation,
  duplicate BLE notifications, OAD cleanup, configuration migration, named positions,
  live language changes, pending edits and public-export isolation.
- UI rendering at 100%, 125%, 150% and 200% simulated scale, in English and French,
  at 760 × 620 and 940 × 740 logical pixels. Includes all pages and action groups.
- Frozen x64 payload, required resources and explicit Per-Monitor V2/asInvoker
  executable manifest verification.
- Isolated installation, installed-app launch, live window DPI-awareness check,
  running-app upgrade, user-data preservation, stale-runtime cleanup and uninstall.
- Public repository export uses an explicit UI-only file list and a new public
  history. Build history stays local.

Run release/windows/build.ps1 -Installer for tests and the installer. Compile the isolated test
with ISCC /DAppVer=1.2.0 /DTestInstall release/windows/SwiftClick.iss, then run
release/windows/test-install.ps1 with the resulting InstallerTest.exe. This test package
must not be distributed. Evidence stays under artifacts and is not public source.

## Physical checks on 4 November 2026

- Right Click V2, firmware 1.2.0, connected and transmitted Y/B/A/Z/+ in a 31.8-second
  observation. The test closed normally. It performed no OAD operations and sent
  no game or PC commands. It does not qualify endurance or keep-awake behaviour.
- A local native test button received exactly one named click on each of two real
  displays, at 120 DPI (125%) and 96 DPI (100%). The pointer returned to its original
  physical position after each successful operation. Cursor movement was monitored
  so an actual user movement takes priority.
- Absolute pointer coordinates were adjusted to address pixel centres in the
  16-bit virtual-desktop coordinate range. The automated contract checks include
  negative origins, boundaries and multiple desktop extents.

## 3.1 release gates (pending — not yet run on hardware)

Automated tests cover the network route buttons, per-button locking, stale commands,
website destinations and migration. They do not prove in-game behaviour. Record each
result with the date, MyWhoosh version and the capability list logged as
`Application mywhoosh (…), commandes : […]` in swift-click.log.

- [ ] Junctions: at a real MyWhoosh intersection, choose left and right with the
      controller in Network mode, then in Keyboard mode, with a short press and with
      a held press. Note whether MyWhoosh announces 0x12/0x13 (the MyWhoosh page shows
      “Directions sent through the network link”).
- [ ] Endurance: a two-hour ride including 30 minutes without input, then gears and
      directions. Separately: network cut and return, Windows sleep and resume,
      MyWhoosh restart, and Restore MyWhoosh link. Gears must not need Bluetooth action.
- [ ] Several screens: switch 20 times between MyWhoosh and a medium; MyWhoosh is never
      closed, minimized or moved. Clicks land and Return to MyWhoosh works.
- [ ] Browsers: change the YouTube video, close and reopen Edge, move tabs, open two
      YouTube tabs (a choice is requested and kept for the session). Same in Chrome.
- [ ] Migration and installation: start 3.1 on the 3.0 settings (controller.pre-v5.json
      is written once), then install, upgrade and uninstall on Windows 10 22H2 x64 and
      Windows 11 x64. Check both languages and both themes.

The installer and new screenshots are published only after these gates pass.

## Remaining hardware qualification

- Installation by an independent tester on clean Windows 10 22H2 x64 and Windows 11 x64 PCs,
  including Bluetooth pairing, media sessions, browser destinations and both themes.
- Two physical 90-minute sessions, each including 30 minutes without input, then
  button checks and confirmation of keep-awake exit.
- Real YouTube and Netflix targets, paused and playing, with game focus changes.
- Physical negative-coordinate display layout, resolution/scaling changes and
  monitor disconnection. Simulated invalid-configuration tests do not replace them.
- macOS and Windows ARM are not qualified.

## 1.1 foreground and gesture qualification

The migration backs up the schema-2 configuration and preserves the existing
actions and settings. Double is disabled initially. Gesture tests cover thresholds,
incomplete/late doubles, prolonged second presses, repeated BLE notifications,
disabled gestures, snapshots, cancellation and no input replay after errors.

The Windows adapter is checked through real Win32 API integration as available
and a deterministic fake for denied activation, closed/ambiguous targets, covered
positions, return to previous window, session-only handles, cancellation and held
key release. These tests do not establish in-game steering or junction semantics.
MyWhoosh could not be launched for the physical switch trial because the user
reported a server error. That trial remains pending, alongside the long rides.

For 1.1, the real Windows fixture refused foreground activation in the automated
context. The native guard passed: zero key/click events were sent after refusal.
Successful physical switching, minimized-window restoration and arrow delivery
still need an allowed foreground context; their deterministic tests passed.
The native mouse test passed again on both 120/96-DPI displays with exactly one
click and cursor restoration. The isolated installer passed launch, migration
from schema 2 (backup and retained bindings), running-app upgrade and uninstall.

Rollback requires the retained 1.0 installer and restoration of the pre-v3
configuration before launching it. The previous installer and draft are preserved.

The optional keep-awake mechanism remains experimental and restricted to the
explicitly acknowledged firmware 1.2.0 right controller. No firmware image blocks
are transferred, but opening the OAD session can erase the secondary firmware slot.
Long-term wear is unknown. Preserve the explanation and consent prompt.

## Signing and publication

The 1.1.1 interface groups Mouse positions, Windows and Routines under Actions.
Routine creation/editing is separate from the catalogue. The Dashboard has no
routine shortcuts or result footer, and has an Open MyWhoosh command. Start-menu
discovery found the installed MyWhoosh identity. Mock tests cover discovery
failure, existing-game activation and preservation of user window settings.
App icons are read from Windows at runtime; vector badges redraw at the display DPI.
No configuration schema change or action reset is introduced by this patch.
All 123 tests passed. The 1.1.1 installed executable matched the frozen build;
the real-user configuration hash remained identical across upgrade. The isolated
installer passed migration, running-app upgrade and uninstall. Native Edge icon
extraction was checked on Windows, with no app launch. French/English layout
checks cover the three Actions pages, the window chooser and the routine editor
at 100%, 125%, 150% and 200% simulated DPI.

No public signing certificate is configured. The candidate remains unsigned.
The signed build mode requires a validated certificate, timestamp service and
support URL. A self-signed certificate is not a public-trust substitute.

Keep the GitHub version as a draft until review. Publish validated versions as
normal releases. Upload only the Setup
installer, checksum and release manifest as release assets. The complete source is public
under GPL-3.0 in the same repository. A support email can be configured later in
product.json; until then the app links to GitHub and disables its email button.
