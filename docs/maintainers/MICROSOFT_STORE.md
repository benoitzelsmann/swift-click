# Microsoft Store package

Swift Click is also published in the Microsoft Store as an **MSIX** package. The Store
re-signs MSIX packages with Microsoft's certificate, so no code-signing certificate is
needed, Store installs show no SmartScreen warning, and the Store installs updates.

| File | Role |
|---|---|
| `release/windows/msix/AppxManifest.xml` | Package manifest template (full-trust desktop app, Bluetooth, firewall rules for MyWhoosh) |
| `release/windows/msix/identity.json` | Partner Center identity (Name, Publisher, PublisherDisplayName) and DisplayName, the reserved Store name; see `identity.example.json` |
| `release/windows/msix/assets.py` | Renders the Start, taskbar and Store logos from `swift-click.svg` |
| `release/windows/build-msix.ps1` | Lays out `dist\SwiftClick`, builds `resources.pri` and packs `dist\SwiftClick-<VERSION>-Store.msix` |
| `tools/render_store.py` | Store listing screenshots (EN/FR, 3840 × 2160) and logos |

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
Once `identity.json` is committed, `release.yml` also builds the package on every tag and
uploads it as the **SwiftClick-Store-msix** workflow artifact (not attached to the GitHub
release: an unsigned MSIX cannot be installed outside the Store).

The package version is `<VERSION>.0`: the Store reserves the fourth number. Each Store
submission needs a higher version than the last one.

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
