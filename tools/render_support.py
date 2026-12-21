"""Exercise supplementary 3.0 states with temporary settings and no device input."""
import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from swift_click.ui.app_support import (
    REPOSITORY,
    Release,
    check_for_updates,
    copy_support_report,
    latest_release,
)
from swift_click.ui.desktop import (
    PAGE_HELP,
    PAGE_ROUTINES,
    PAGE_SETTINGS,
    show_page,
)
from tests.test_desktop import DesktopTests
from swift_click.ui.controls import message_box

output = Path("artifacts/v3-support")
output.mkdir(parents=True, exist_ok=True)
DesktopTests.setUpClass()
fixture = DesktopTests()
fixture.setUp()
try:
    w, qt = fixture.window, fixture.qt
    w.timer.stop()
    w.app_version = "3.0.0"  # older than the 3.1.0 release the lookup is patched to return
    w.resize(760, 620)
    for language in ("en", "fr"):
        w.change_language(language)
        for theme in ("light", "dark"):
            w.change_appearance(theme)
            def capture(name, widget=w):
                qt.processEvents()
                assert widget.grab().save(str(output / f"{language}-{theme}-{name}.png"))

            show_page(w, PAGE_SETTINGS)
            qt.processEvents()
            scroll = w.pages.currentWidget().verticalScrollBar()
            scroll.setValue(scroll.maximum())
            capture("backup")
            show_page(w, PAGE_HELP)
            with patch("swift_click.ui.app_support.latest_release", return_value=Release("3.1.0", REPOSITORY + "/releases/tag/v3.1.0", "Notes")):
                asyncio.run(check_for_updates(w))
            qt.processEvents()
            scroll = w.pages.currentWidget().verticalScrollBar()
            scroll.setValue(scroll.maximum())
            assert w.update_link.isVisible() and w.update_button.isEnabled()
            if language == "fr":
                assert w.update_status.text() == "La version 3.1.0 est disponible."
            capture("update-available")
            with patch("swift_click.ui.app_support.latest_release", side_effect=OSError("offline")):
                asyncio.run(check_for_updates(w))
            assert not w.update_link.isVisible() and w.update_button.isEnabled()
            capture("update-offline")
            show_page(w, PAGE_HELP)
            copy_support_report(w)
            report = json.loads(qt.clipboard().text())
            assert report["version"] == "3.0.0" and "address" not in report
            capture("support-copied")
            show_page(w, PAGE_ROUTINES)
            w.routines_page.search.field.setText("unmatched search")
            assert w.routines_page.search.empty.isVisible()
            capture("no-results")
            w.routines_page.search.field.clear()
            w.controller.config_error = "invalid configuration"
            w.refresh()
            assert w.recovery_notice.isVisible()
            capture("recovery-notice")
            w.controller.config_error = None
            w.refresh()
            dialog = message_box(w, "Restore settings", "Replace assignments, windows, positions and routines with this backup? A copy of your current settings will be saved first.", question=True, accept="Restore")
            dialog.show()
            capture("restore-confirm", dialog)
            dialog.close()
    print("Verified support, updates, backup, recovery, empty results and confirmation in both languages and themes.")
    live = latest_release()
    print("Live stable release lookup:", live and live.version)
finally:
    fixture.tearDown()
