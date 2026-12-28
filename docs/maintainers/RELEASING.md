# Releasing Swift Click

Everything lives in one public repository, **benoitzelsmann/swift-click**: source (GPL-3.0),
issues, releases and the website (`gh-pages` branch, served at swiftclick.org). Releases are built and published by GitHub
Actions; no token or local build is needed.

| Workflow | Trigger | Does |
|---|---|---|
| `verify.yml` | every push and pull request | tests on Windows and macOS, frozen build of each, Android core tests and debug APK |
| `release.yml` | a `v<VERSION>` tag (or manually, build only) | Windows installer + install test, macOS disk image, signed Android APK, then a GitHub **prerelease** |
| `promote.yml` | manually, with a version | turns that prerelease into the stable, latest release |
| `notify.yml` | issues, pull requests, comments, stars, forks; hourly | phone notifications through ntfy, including new installer downloads |

Commit with the GitHub no-reply address (`<id>+<login>@users.noreply.github.com`): every commit
of a public repository shows its author email.

## Publish a beta

1. Set `VERSION` (three integers) and write `docs/release-notes/<VERSION>-beta.md`; its text must
   contain "Swift Click <VERSION>" and say that the Windows installer is not code-signed and the Mac
   app not notarized: the workflows add nothing to it.
2. Update the documentation and screenshots (`tools/render_public.py` writes `docs/images`).
3. Commit, then push the release branch, not `main` yet: `main` carries the README that announces the
   version. Run **Actions → Release → Run workflow** on that branch: it builds and tests everything
   without publishing. In its **SwiftClick-Android** artifact, the APK must not be named
   `-unsigned.apk`: that means the signing secrets are missing. The build fails if the APK asks for
   accessibility, notification or SMS access: Google Play Protect blocks such an APK when it is
   downloaded with a browser.
4. Push `main`, wait for **Verify Swift Click** to pass, and check that every link in the notes opens.
   The website is deployed last, so link the pages of `docs/` on GitHub instead of new website pages.
5. Tag and push: `git tag v<VERSION> && git push origin v<VERSION>`.

The **Release** workflow checks that the tag matches `VERSION`, builds the three platforms, installs,
upgrades and uninstalls an isolated Windows copy, verifies every checksum and publishes
"Swift Click <VERSION> beta" with seven files: `Setup.exe`, its `SHA256SUMS.txt` and `release.json`,
the macOS `.dmg` and its `macOS-SHA256SUMS.txt`, the `Android.apk` and its `Android-SHA256SUMS.txt`.
A tag push fails if the Android signing secrets are missing (see [Android signing key](#android-signing-key)).

A prerelease is never marked latest, so the app's **Check for updates** (which reads
`releases/latest`) does not offer it. The README and the Android guide link to the latest release
too: until the promotion they lead to the previous version, which for 5.0.0 has no APK. Try the
files, then promote the same day.

## Make it stable

Write `docs/release-notes/<VERSION>.md`, push it, then run **Actions → Promote release → Run
workflow** with the version. The same tag and files become "Swift Click <VERSION>", marked latest,
and the workflow checks that `releases/latest` now names it. Announce it in the Facebook community.
Copies that opted in to the daily update check (and anyone choosing **Check for updates**) see the
new version within a day; Microsoft Store copies never check GitHub.

Then update the website (see [Website](#website)): the download buttons, the upgrade block and
`softwareVersion` name the version in `site/index.html` and `site/fr/index.html`, and the guides'
"Updated" stamps and `dateModified` follow any guide you change. `tests/test_release.py` fails
while a page still names another version, so run the tests before publishing the site.

## Microsoft Store

After promoting a release, download the **SwiftClick-Store-msix** artifact of its Release run
(workflow artifacts expire after 90 days) or build it locally with `build-msix.ps1`, and submit it
in Partner Center (see [MICROSOFT_STORE.md](MICROSOFT_STORE.md)). Each submission needs a new
`VERSION`: build the package from the tagged commit so the Store and GitHub ship the same code.

## Replace a release that nobody should keep

A published version is not rebuilt in place. As soon as someone may have downloaded it, publish the
next patch version instead (5.0.1 after 5.0.0): the update check compares version numbers only, so a
second 5.0.0 would never be offered to them. If nobody has downloaded it, delete the release and its tag
on GitHub (Releases → the release → Delete, then `git push origin :refs/tags/v<VERSION>`), then tag
the corrected commit again.

## Website

`site/` on `main` is published at the root of the `gh-pages` branch and served at
https://swiftclick.org/. `site/CNAME` holds that custom domain: keep it, or the next publish
drops the domain and the site falls back to benoitzelsmann.github.io/swift-click/. After a change:

    git fetch origin gh-pages
    git push origin $(git commit-tree HEAD:site -p origin/gh-pages -m "Website for Swift Click <VERSION>"):refs/heads/gh-pages

Then, once the change is live, tell IndexNow engines (Bing and the engines it feeds, Yandex,
Seznam, Naver) which pages changed: `py tools/indexnow.py` sends every sitemap address, or
`py tools/indexnow.py <url> ...` only those. The key is the `site/<32 hex>.txt` file: keep it.
Google does not use IndexNow; request indexing in Search Console instead.

## Android signing key

Every APK published on GitHub must be signed with the same key: Android installs an update only
over an app signed with the key it was first installed with. Losing the key means every rider has
to uninstall Swift Click (and restore a settings backup) to move to a new one, so keep the
keystore and its passwords in two safe places, outside the repository.

Create it once, with the JDK that comes with Android Studio:

    & "$env:ProgramFiles\Android\Android Studio\jbr\bin\keytool.exe" -genkeypair -v -keystore swift-click-release.jks -alias swift-click -keyalg RSA -keysize 4096 -validity 10000 -dname "CN=Swift Click"

Then add four repository secrets (**Settings → Secrets and variables → Actions → New repository
secret**):

| Secret | Value |
|---|---|
| `ANDROID_KEYSTORE_BASE64` | `[Convert]::ToBase64String([IO.File]::ReadAllBytes((Resolve-Path swift-click-release.jks))) \| Set-Clipboard`, then paste |
| `ANDROID_KEYSTORE_PASSWORD` | the keystore password |
| `ANDROID_KEY_ALIAS` | `swift-click` |
| `ANDROID_KEY_PASSWORD` | the key password (the keystore password unless you chose another) |

To sign a release APK on your own computer, write `android/keystore.properties` (ignored by git)
with `storeFile` (path to the `.jks`, absolute or relative to `android/`), `storePassword`,
`keyAlias` and `keyPassword`, then run `android\gradlew.bat -p android :app:assembleRelease`.
A phone that has a debug build (from Android Studio) must uninstall it once before installing a
signed APK: the keys differ.

## Signing

`release\windows\build.ps1 -Installer -Public -CertificateThumbprint <thumbprint> -TimestampUrl <https-url>`
signs both executables, the installer and the uninstaller with an existing code-signing
certificate, on a machine that holds it. The CI build is unsigned, and `release.json` says so.

See [DEPLOYMENT.md](../DEPLOYMENT.md) for managed installation, verification and upgrades.
