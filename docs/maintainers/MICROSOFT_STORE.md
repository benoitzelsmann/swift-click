# Microsoft Store package

Swift Click is published in the Microsoft Store as an **MSIX** package, under the name
**Swift Click Controller** (Store ID `9P98HKQ8D164`, https://apps.microsoft.com/detail/9P98HKQ8D164).
Version 4.1.0.0 was submitted for certification on 2026-12-08 and published on 2026-12-09.
4.3.0.0 followed; 5.0.0.0 was submitted on 2026-12-28. The listing's privacy policy URL is
https://github.com/benoitzelsmann/swift-click/blob/main/docs/PRIVACY.md. The Store
re-signs MSIX packages with Microsoft's certificate, so no code-signing certificate is
needed, Store installs show no SmartScreen warning, and the Store installs updates.

| File | Role |
|---|---|
| `release/windows/msix/AppxManifest.xml` | Package manifest template (full-trust desktop app, Bluetooth, firewall rules for the riding apps) |
| `release/windows/msix/identity.json` | Partner Center identity (Name, Publisher, PublisherDisplayName) and DisplayName, the reserved Store name; see `identity.example.json` |
| `release/windows/msix/assets.py` | Renders the Start, taskbar and Store logos from `swift-click.svg` |
| `release/windows/build-msix.ps1` | Lays out `dist\SwiftClick`, builds `resources.pri` and packs `dist\SwiftClick-<VERSION>-Store.msix` |
| `tools/render_store.py` | Store listing screenshots (EN/FR, 8 each, 3840 × 2160, the website's warm theme) and logos |

## Store name

"Swift Click" and "SwiftClick" are already reserved by other Microsoft Store apps. The listing
uses the name reserved in Partner Center, **Swift Click Controller** (`DisplayName` in
`identity.json`), which must match the manifest's `DisplayName` exactly. The app, its
executable, the website and the tile label (`ShortName`) stay "Swift Click".
Avoid third-party trademarks (Zwift, MyWhoosh) in the reserved name.

## Build

```powershell
.\release\windows\build-msix.ps1 -Build     # tests + PyInstaller, then the .msix
.\release\windows\build-msix.ps1            # reuse an existing dist\SwiftClick
```

It needs the Windows SDK (MakeAppx, MakePri), installed on GitHub's `windows-latest` runners.
Since `identity.json` is committed, `release.yml` also builds the package on every tag and
uploads it as the **SwiftClick-Store-msix** workflow artifact (not attached to the GitHub
release: an unsigned MSIX cannot be installed outside the Store).

The package version is `<VERSION>.0`: the Store reserves the fourth number. Each Store
submission needs a higher version than the last one, so a new Store package means a new `VERSION`.

**4.1.0.0 is not the GitHub 4.1.0 code.** It was built locally from `main` after the `v4.1.0`
tag (commits up to `92a3d85`: display-scale fix for junctions and ERG, Store detection, update
notices). Since 4.3.0 GitHub and the Store share the same code:
build the Store package from the tagged commit.

## Test locally

With Windows **Developer Mode** on (Settings → System → For developers):

```powershell
.\release\windows\build-msix.ps1 -Register            # or -LocalTest -Register before identity.json exists
Get-AppxPackage *SwiftClick* | Remove-AppxPackage       # remove it afterwards
```

The registered copy runs from `build\msix\layout` with a package identity, like a Store
install. Check the controller (Bluetooth), the MyWhoosh link from another device (firewall),
junctions, ERG intensity, media detection, screenshots and recordings.

## Differences from the installer

- `swift_click.core.paths.store_package()` is true: Store copies must not send people to the
  GitHub installer (it would add a second installation); updates come from the Store.
- Settings written under `%LOCALAPPDATA%\SwiftClick` are redirected by Windows to the package's
  private data, removed on uninstall. Riders moving from the installer use **Export settings** /
  **Restore settings**.
- Inbound firewall rules (TCP, UDP 5353) come from the manifest, so Windows does not ask again
  after each update, when the install folder changes.
