import json
import unittest
from unittest.mock import Mock, patch

from swift_click.system import app_launcher


@patch("swift_click.system.app_launcher.sys.platform", "win32")
class LauncherTests(unittest.TestCase):
    """Windows Start-menu launcher; the macOS .app path is covered by mac_native."""
    def test_registered_app_id_is_discovered_and_passed_as_one_argument(self):
        identity = "MyWhoosh.TestFamily!MYWHOOSH"
        result = Mock(returncode=0,stdout=json.dumps([dict(Name="MyWhoosh",AppID=identity)]))
        with patch("swift_click.system.app_launcher.subprocess.run",return_value=result) as find, patch("swift_click.system.app_launcher.subprocess.Popen") as launch:
            app_launcher.launch()
        self.assertEqual(launch.call_args.args[0][1],"shell:AppsFolder\\"+identity)
        self.assertEqual(find.call_args.kwargs["creationflags"],0x08000000)
        self.assertFalse(find.call_args.kwargs.get("shell",False))

    def test_missing_ambiguous_or_malformed_identity_does_not_launch(self):
        for stdout in ("", "null", "bad json",'[{"Name":"MyWhoosh"}]',
                       '[{"Name":"MyWhoosh","AppID":"a"},{"Name":"MyWhoosh","AppID":"b"}]'):
            with self.subTest(stdout=stdout),patch("swift_click.system.app_launcher.subprocess.run",return_value=Mock(returncode=0,stdout=stdout)),patch("swift_click.system.app_launcher.subprocess.Popen") as launch:
                with self.assertRaisesRegex(RuntimeError,"Start menu"):
                    app_launcher.launch()
                launch.assert_not_called()
