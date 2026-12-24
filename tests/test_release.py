"""Release gates independent of the interface and Bluetooth hardware."""
import html
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from release import artifacts
from release.artifacts import verify_payload
from release.prepare import version_tuple

ROOT = Path(__file__).resolve().parents[1]


class ReleaseTests(unittest.TestCase):
    def test_windows_version_is_bounded_and_unambiguous(self):
        self.assertEqual(version_tuple("0.15.0"), (0, 15, 0, 0))
        for version in ("0.15", "0.15.0-beta", "65536.0.0", "0.1.2\nmalformed"):
            with self.assertRaises(ValueError):
                version_tuple(version)

    def test_payload_check_covers_every_bundled_file(self):
        import re
        from glob import glob

        from release import artifacts
        spec = (artifacts.ROOT / "release/SwiftClick.spec").read_text(encoding="utf8")
        datas = re.search(r"DATAS = \[(.*?)\n\]", spec, re.DOTALL).group(1)
        bundled = []
        for source, folder in re.findall(r"\('([^']+)',\s*'([^']+)'\)", datas):
            for path in glob(str(artifacts.ROOT / source)):
                name = Path(path).name
                bundled.append(f"_internal/{name}" if folder == "." else f"_internal/{folder}/{name}")
        captured = []
        with tempfile.TemporaryDirectory() as temporary, \
             patch.object(Path, "is_file", lambda self: captured.append(self) or False):
            with self.assertRaises(ValueError):
                verify_payload(Path(temporary), "0.15.0")
        checked = {path.relative_to(temporary).as_posix() for path in captured}
        self.assertGreater(len(bundled), 8)
        self.assertEqual(sorted(set(bundled) - checked), [])

    def test_lock_files_skip_comments_and_share_versions(self):
        from release.notices import ROOT, locked
        windows = dict(locked(ROOT / "requirements/windows.lock.txt"))
        mac = dict(locked(ROOT / "requirements/macos.lock.txt"))
        self.assertIn("bleak", mac)
        normal = lambda name: name.lower().replace("_", "-")
        windows = {normal(k): v for k, v in windows.items()}
        for name, version in mac.items():
            # PySide6 stays on 6.11 on macOS: 6.12 publishes macOS 14+ wheels only.
            if normal(name) in windows and normal(name) not in ("pyside6-addons", "pyside6-essentials", "shiboken6"):
                self.assertEqual(windows[normal(name)], version, name)

    def test_licenses_are_found_beside_the_exe_and_in_the_mac_bundle(self):
        from swift_click.ui.about_view import notices_dir
        self.assertEqual(notices_dir("win32", "C:/App/SwiftClick.exe", True), Path("C:/App/notices"))
        self.assertEqual(notices_dir("darwin", "/Applications/Swift Click.app/Contents/MacOS/SwiftClick", True),
                         Path("/Applications/Swift Click.app/Contents/Resources/notices"))

    def test_checksum_file_has_unix_line_endings(self):
        # With a carriage return, sha256sum -c looks for a file whose name ends with it.
        version = (ROOT / "VERSION").read_text().strip()
        with tempfile.TemporaryDirectory() as temporary, \
             patch.object(artifacts, "ROOT", Path(temporary)), patch.object(artifacts, "verify_payload"), \
             patch("builtins.print"):
            (Path(temporary) / "VERSION").write_text(version)
            dist = Path(temporary) / "dist"
            dist.mkdir()
            (dist / f"SwiftClick-{version}-Setup.exe").write_bytes(b"installer")
            artifacts.record()
            sums = (dist / f"SwiftClick-{version}-SHA256SUMS.txt").read_bytes()
        self.assertTrue(sums.endswith(f"  SwiftClick-{version}-Setup.exe\n".encode()), sums)

    def test_installer_closes_the_main_window_and_not_the_badge(self):
        # Windows without a title of their own, such as the capture badge, are named "Swift Click".
        script = (ROOT / "release/windows/SwiftClick.iss").read_text(encoding="utf8")
        prefix = re.search(r"Pos\('([^']+)', WindowTitle\)", script).group(1)
        self.assertIn('self.setWindowTitle(f"Swift Click {VERSION}")',
                      (ROOT / "swift_click/app.py").read_text(encoding="utf8"))
        self.assertTrue("Swift Click 5.0.0".startswith(prefix))
        self.assertFalse("Swift Click".startswith(prefix))

    def test_the_apk_names_every_library_it_ships(self):
        notices = (ROOT / "android/app/src/main/assets/notices.txt").read_text(encoding="utf8")
        catalog = (ROOT / "android/gradle/libs.versions.toml").read_text(encoding="utf8")
        modules = dict(re.findall(r'^([\w-]+) = \{ module = "([^"]+)"', catalog, re.MULTILINE))
        shipped = [alias.replace(".", "-") for module in ("app", "core") for alias in re.findall(
            r"^\s*(?:implementation|api)\(libs\.([\w.]+)\)",
            (ROOT / f"android/{module}/build.gradle.kts").read_text(encoding="utf8"), re.MULTILINE)]
        self.assertGreater(len(shipped), 8)
        self.assertEqual([modules[alias] for alias in shipped if modules[alias] not in notices], [])
        # JmDNS brings slf4j, whose MIT licence asks for its notice.
        for text in ("org.slf4j:slf4j-api", "QOS.ch", "Apache License", "END OF TERMS AND CONDITIONS",
                     "https://github.com/benoitzelsmann/swift-click"):
            self.assertIn(text, notices)

    def test_incomplete_payload_cannot_be_published(self):
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaisesRegex(ValueError, "Paquet incomplet"):
                verify_payload(Path(temporary), "0.15.0")


class PublicConsistencyTests(unittest.TestCase):
    """The website, the app and the two Windows packages must tell the same story."""

    def test_website_downloads_match_the_version(self):
        version = (ROOT / "VERSION").read_text().strip()
        pages = sorted((ROOT / "site").glob("**/*.html"))
        self.assertGreater(len(pages), 2)
        for page in pages:
            text = page.read_text(encoding="utf8")
            for tag, name in re.findall(r"releases/download/v([^/\"]+)/SwiftClick-([0-9.]+)-", text):
                self.assertEqual((tag, name), (version, version), page)
            for found in re.findall(r'"softwareVersion": "([^"]+)"', text):
                self.assertEqual(found, version, page)

    def test_release_notes_link_what_is_online_with_the_tag(self):
        # The website is deployed last: during the beta its new pages answer 404.
        version = (ROOT / "VERSION").read_text().strip()
        blob = "https://github.com/benoitzelsmann/swift-click/blob/main/"
        for name in (f"{version}.md", f"{version}-beta.md"):
            text = (ROOT / "docs/release-notes" / name).read_text(encoding="utf8")
            links = re.findall(r"\]\((https?://[^)]+)\)", text)
            self.assertEqual([link for link in links if "swiftclick.org/" in link], [], name)
            for link in links:
                if link.startswith(blob):
                    path, _, anchor = link.removeprefix(blob).partition("#")
                    headings = re.findall(r"^#+ (.+)$", (ROOT / path).read_text(encoding="utf8"), re.MULTILINE)
                    slugs = {re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-") for title in headings}
                    self.assertTrue(not anchor or anchor in slugs, link)
            self.assertRegex(text, r"Before going back to 4\.3 [^\n]*#going-back-to-an-earlier-version\)", name)

    def test_guides_keep_placeholders_visible(self):
        # GitHub drops a bare <version> as an unknown HTML tag: "SwiftClick--Setup.exe".
        for page in sorted((ROOT / "docs").glob("*.md")):
            text = re.sub(r"^```.*?^```|`[^`\n]*`", "", page.read_text(encoding="utf8"), flags=re.DOTALL | re.MULTILINE)
            self.assertNotIn("<version>", text, page.name)

    def test_site_names_the_timings_button_and_the_checksum_file(self):
        for page in sorted((ROOT / "site").glob("**/*.html")):
            text = page.read_text(encoding="utf8")
            for old in ("Gesture timings", "Durées des gestes", "checksum is listed in the release notes",
                        "SHA-256 figure dans les notes de version"):
                self.assertNotIn(old, text, page)

    def test_faq_markup_only_asks_visible_questions(self):
        for page in sorted((ROOT / "site").glob("**/*.html")):
            text = page.read_text(encoding="utf8")
            visible = {html.unescape(re.sub(r"<[^>]+>", "", summary)).strip()
                       for summary in re.findall(r"<summary>(.*?)</summary>", text, re.DOTALL)}
            for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', text, re.DOTALL):
                data = json.loads(block)
                if data.get("@type") == "FAQPage":
                    asked = {question["name"] for question in data["mainEntity"]}
                    self.assertEqual(sorted(asked - visible), [], page)

    def test_app_website_is_the_site_domain(self):
        product = json.loads((ROOT / "swift_click/resources/product.json").read_text(encoding="utf8"))
        domain = (ROOT / "site/CNAME").read_text().strip()
        self.assertEqual(product["website"], f"https://{domain}/")

    def test_store_package_and_installer_share_the_windows_floor(self):
        installer = (ROOT / "release/windows/SwiftClick.iss").read_text(encoding="utf8")
        store = (ROOT / "release/windows/msix/AppxManifest.xml").read_text(encoding="utf8")
        build = re.search(r"^MinVersion=10\.0\.(\d+)\s*$", installer, re.MULTILINE).group(1)
        self.assertEqual(re.search(r'MinVersion="10\.0\.(\d+)\.0"', store).group(1), build)


if __name__ == "__main__":
    unittest.main()
