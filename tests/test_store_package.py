"""Microsoft Store (MSIX) detection."""
import sys
import unittest
from unittest.mock import patch

from swift_click.core import paths


class StorePackageTests(unittest.TestCase):
    def tearDown(self):
        paths.store_package.cache_clear()

    def test_source_and_installer_copies_are_not_store_packages(self):
        paths.store_package.cache_clear()
        self.assertFalse(paths.store_package())

    @unittest.skipUnless(sys.platform == "win32", "package identity exists only on Windows")
    def test_package_identity_is_detected(self):
        import ctypes
        for result, expected in ((122, True), (15700, False)):
            paths.store_package.cache_clear()
            with patch.object(ctypes.windll.kernel32, "GetCurrentPackageFullName", return_value=result):
                self.assertIs(paths.store_package(), expected)

    def test_other_systems_are_never_store_packages(self):
        paths.store_package.cache_clear()
        with patch.object(paths.sys, "platform", "darwin"):
            self.assertFalse(paths.store_package())


if __name__ == "__main__":
    unittest.main()
