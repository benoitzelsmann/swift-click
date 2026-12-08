"""Release-check boundaries and support-report privacy."""
import asyncio
import json
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from swift_click.ui.app_support import (
    RELEASE_API,
    REPOSITORY,
    Release,
    check_for_updates,
    latest_release,
    support_report,
    version_numbers,
)


class SupportTests(unittest.TestCase):
    def response(self, **overrides):
        value = {"tag_name": "v3.1.0", "draft": False, "prerelease": False,
                 "html_url": REPOSITORY + "/releases/tag/v3.1.0"}
        value.update(overrides)
        response = Mock()
        response.geturl.return_value = RELEASE_API
        response.read.return_value = json.dumps(value).encode()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        return response

    def test_stable_release_uses_expected_version_and_destination(self):
        with patch("swift_click.ui.app_support.urlopen", return_value=self.response()):
            self.assertEqual(latest_release(), Release("3.1.0", REPOSITORY + "/releases/tag/v3.1.0", ""))
        with patch("swift_click.ui.app_support.urlopen", return_value=self.response(body="**New** in 3.1")):
            self.assertEqual(latest_release().notes, "**New** in 3.1")
        with patch("swift_click.ui.app_support.urlopen", return_value=self.response(body=["not", "text"])):
            self.assertEqual(latest_release().notes, "")
        self.assertGreater(version_numbers("3.10.0"), version_numbers("3.9.9"))

    def test_untrusted_or_preview_release_is_rejected(self):
        for overrides in ({"html_url": "https://example.com/installer"}, {"prerelease": True},
                          {"tag_name": "v3.1.0-rc1"}, {"draft": True}, {"tag_name": None}):
            with self.subTest(overrides=overrides), patch("swift_click.ui.app_support.urlopen", return_value=self.response(**overrides)):
                with self.assertRaises(ValueError):
                    latest_release()

    def test_missing_stable_release_is_not_a_network_failure(self):
        with patch("swift_click.ui.app_support.urlopen", side_effect=HTTPError(RELEASE_API, 404, "Not Found", {}, None)):
            self.assertIsNone(latest_release())

    def test_report_uses_only_allowlisted_facts(self):
        window = Mock(app_version="3.0.0", appearance="dark", is_ready=False)
        window.controller.config = {"address": "PRIVATE_BT", "windows": {"id": {"path": "PRIVATE_PATH"}},
                                    "positions": {}, "routines": {}, "private": "PRIVATE_DATA"}
        window.controller.connected = False
        window.controller.config_error = "PRIVATE_ERROR"
        report = support_report(window)
        self.assertNotIn("PRIVATE", report)
        data = json.loads(report)
        self.assertEqual(data["saved_windows"], 1)
        self.assertFalse(data["settings_loaded"])


class UpdateTests(unittest.IsolatedAsyncioTestCase):
    def window(self):
        return Mock(update_check_running=False, closing=False, app_version="3.0.0")

    async def test_new_release_enables_link_and_restores_controls(self):
        window = self.window()
        with patch("swift_click.ui.app_support.latest_release", return_value=Release("3.1.0", REPOSITORY + "/releases/tag/v3.1.0", "Notes")):
            await check_for_updates(window)
        window.update_link.show.assert_called_once()
        window.update_notes_button.show.assert_called_once()
        self.assertEqual(window.update_release.notes, "Notes")
        window.update_button.setEnabled.assert_called_with(True)
        self.assertFalse(window.update_check_running)

    async def test_failed_request_is_retryable(self):
        window = self.window()
        with patch("swift_click.ui.app_support.latest_release", side_effect=OSError("offline")):
            await check_for_updates(window)
        self.assertIn("try again", window.update_status.setText.call_args.args[0])
        window.update_button.setEnabled.assert_called_with(True)
        self.assertFalse(window.update_check_running)

    async def test_cancellation_during_shutdown_leaves_no_stale_busy_flag(self):
        window = self.window()
        async def cancelled(*_):
            window.closing = True
            raise asyncio.CancelledError
        with patch("swift_click.ui.app_support.asyncio.to_thread", side_effect=cancelled):
            with self.assertRaises(asyncio.CancelledError):
                await check_for_updates(window)
        self.assertFalse(window.update_check_running)
        window.update_button.setEnabled.assert_called_once_with(False)

    async def test_check_after_shutdown_does_not_touch_widgets(self):
        window = self.window()
        window.closing = True
        await check_for_updates(window)
        window.update_button.setEnabled.assert_not_called()
