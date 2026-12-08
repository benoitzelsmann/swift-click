# Releasing Swift Click

Everything lives in one public repository, **benoitzelsmann/swift-click**: source (GPL-3.0),
issues, releases and the website (`gh-pages` branch, served at swiftclick.org). Releases are built and published by GitHub
Actions; no token or local build is needed.

| Workflow | Trigger | Does |
|---|---|---|
| `verify.yml` | every push and pull request | tests on Windows and macOS, frozen build of each |
| `release.yml` | a `v<VERSION>` tag (or manually, build only) | Windows installer + install test, macOS disk image, then a GitHub **prerelease** |
| `promote.yml` | manually, with a version | turns that prerelease into the stable, latest release |
| `notify.yml` | issues, pull requests, comments, stars, forks; hourly | phone notifications through ntfy, including new installer downloads |

Commit with the GitHub no-reply address (`<id>+<login>@users.noreply.github.com`): every commit
of a public repository shows its author email.

## Publish a beta

1. Set `VERSION` (three integers) and write `docs/release-notes/<VERSION>-beta.md`; its text must
   contain "Swift Click <VERSION>".
2. Update the documentation and screenshots (`tools/render_public.py` writes `docs/images`).
3. Commit, push `main` and wait for **Verify Swift Click** to pass.
4. Tag and push: `git tag v<VERSION> && git push origin v<VERSION>`.

The **Release** workflow checks that the tag matches `VERSION`, builds both platforms, installs,
upgrades and uninstalls an isolated Windows copy, verifies every checksum and publishes
"Swift Click <VERSION> beta" with five files: `Setup.exe`, its `SHA256SUMS.txt` and `release.json`,
the macOS `.dmg` and its `macOS-SHA256SUMS.txt`. An unsigned build gets a line saying so in the notes.

A prerelease is never marked latest, so the app's **Check for updates** (which reads
`releases/latest`) does not offer it.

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

A published version is not rebuilt in place. If a release must be redone, delete it and its tag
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

## Signing

`release\windows\build.ps1 -Installer -Public -CertificateThumbprint <thumbprint> -TimestampUrl <https-url>`
signs both executables, the installer and the uninstaller with an existing code-signing
certificate, on a machine that holds it. The CI build is unsigned, and `release.json` says so.

See [DEPLOYMENT.md](../DEPLOYMENT.md) for managed installation, verification and upgrades.
