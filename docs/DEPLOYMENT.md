# Swift Click deployment on Windows

## Supported target

Windows 10 22H2 (build 19045) or Windows 11, x64, Intel or AMD, with a right-hand Zwift Click
V2, a Zwift Click V1 or Shimano Di2 levers. The installer bundles its runtime. Installation is per Windows user
and requires no administrator privileges. Bluetooth and the local network connection to
the riding app (MyWhoosh, TrainingPeaks Virtual or Incyclist) must be available to that user.

## Verify and install

Download the Setup.exe, SHA256SUMS.txt and release.json from the same release.
Compare the installer's SHA-256 with both accompanying files. A managed deployment
can pin this digest in its software catalogue. The release manifest also records
version, architecture, minimum OS, size and whether the package is signed.

Run in the target user's interactive or user deployment context:

```powershell
$installer = 'C:\Packages\SwiftClick-5.0.0-Setup.exe'  # the version you deploy
$setup = Start-Process -FilePath $installer -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/LOG="C:\Packages\SwiftClick-install.log"' -WindowStyle Hidden -Wait -PassThru
if ($setup.ExitCode -ne 0) { throw "Swift Click installation failed ($($setup.ExitCode)). See the installer log." }
```

The default location is `%LOCALAPPDATA%\Programs\Swift Click`. The installer
reuses an existing installation path and asks the running app to disconnect and
close normally. If shutdown fails, installation stops. The application's version
is registered under `HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\SwiftClick.Desktop_is1`
in DisplayVersion. Validate that it equals the intended release before declaring
the deployment successful. Running the installer in a SYSTEM context installs for
that context, so use a deployment tool's user installation mode.

The package can be distributed from an internal software catalogue or installed
manually from GitHub. It is also published in the Microsoft Store as **Swift Click Controller**
(https://apps.microsoft.com/detail/9P98HKQ8D164), updated by the Store; that is a separate
installation with its own settings. This procedure covers the GitHub installer only. A direct public download supports individual users without
an application account or central runtime service.

## Data and recovery

Settings and local backups are in `%LOCALAPPDATA%\SwiftClick`. Export settings
before a managed rollout. A configuration backup contains controller references,
window paths and small captured images, so protect it as user data. The installer
preserves it during upgrades. Uninstalling removes program files and preserves
user settings. To remove user data, close the app and remove that user's SwiftClick
data directory according to your retention policy.

Upgrading from 3.5.0 converts the settings once and keeps the previous file as
`controller.pre-v6.json` in the same folder. Version 3.5.0 cannot read the converted
settings: to roll back, copy `controller.pre-v6.json` over `controller.json` before
starting 3.5.0. Later betas (3.5.1 to 4.0.0 beta) already use the same format.
4.3 converts 4.0 and 4.1 settings once more (schema 8) and keeps the previous
file as `controller.pre-v7.json`; 4.1 cannot read the converted settings, so copy
`controller.pre-v7.json` over `controller.json` before starting 4.1 again.
Before going back from 5.0 to 4.3, set every press that uses a menu, Navigation, Next direction, Free ride or
configuration action to **None**, or restore a backup exported before the upgrade (see
[INSTALLATION.md](INSTALLATION.md#going-back-to-an-earlier-version)).

Roll out to a small group first, verify Bluetooth/network access and the user's
saved assignments, then expand deployment. Keep the previous installer and exported
configuration available for rollback. A previous application may not understand
future configuration formats, so restore its matching backup when reverting.

## Publisher trust

The current build is unsigned unless release.json says signed=true. Windows or an
organization's application-control policy may block unsigned executables. For such
environments, request a package signed with an approved identity from the maintainer
before rollout. Checksums provide integrity, not publisher identity.
No signing certificate is distributed with this repository.

The macOS disk image is described in INSTALLATION.md; it is signed ad hoc, not
notarized, and is not covered by this Windows deployment procedure.
