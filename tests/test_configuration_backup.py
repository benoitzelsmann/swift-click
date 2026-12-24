"""Recovery, compatibility and failure invariants for configuration backups."""
import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from swift_click.ui.configuration_backup import export_backup, read_backup, restore_backup
from swift_click.ble.controller import Controller
from swift_click.core.settings import DEFAULT, write_config


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.path = self.root / "controller.json"
        write_config(self.path, DEFAULT)
        self.config_patch = patch("swift_click.ble.controller.CONFIG", self.path)
        self.config_patch.start()
        self.addCleanup(self.config_patch.stop)
        self.env_patch = patch.dict(os.environ, {"SWIFT_CLICK_DATA_DIR": str(self.root)})
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        self.controller = Controller(Mock())

    def test_export_and_restore_retains_references_and_backs_up_old_settings(self):
        config = copy.deepcopy(DEFAULT)
        config["buttons"]["a"]["short"] = "volume_up"
        target = self.root / "export.json"
        export_backup(target, config)
        restored = read_backup(target)
        previous = copy.deepcopy(self.controller.config)
        recovery = restore_backup(self.controller, restored)
        self.assertEqual(read_backup(recovery), previous)
        self.assertEqual(self.controller.config, config)
        self.assertEqual(Controller(Mock()).config, config)

    def test_controller_saved_on_the_other_system_is_cleared_on_restore(self):
        config = copy.deepcopy(DEFAULT)
        foreign = "6A3E1F2B-9C4D-4E5F-8A7B-0C1D2E3F4A5B" if os.name == "nt" else "D1:2C:3B:4A:59:68"
        config["address"] = foreign
        with patch("swift_click.ble.controller.sys.platform", "win32" if os.name == "nt" else "darwin"):
            restore_backup(self.controller, config)
        self.assertEqual(self.controller.config["address"], "")

    def test_original_raw_configuration_and_bom_are_supported(self):
        self.path.write_text(json.dumps(DEFAULT), encoding="utf-8-sig")
        self.assertEqual(read_backup(self.path), DEFAULT)

    def test_invalid_backup_does_not_modify_configuration(self):
        before = self.path.read_bytes()
        for value in (None, [], {"schema": 4, "address": "", "buttons": []}, dict(DEFAULT, routines={"broken": []})):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    restore_backup(self.controller, value)
                self.assertEqual(self.path.read_bytes(), before)

    def test_failed_replace_keeps_original_and_removes_temporary_file(self):
        before = self.path.read_bytes()
        with patch("swift_click.core.settings.os.replace", side_effect=OSError("disk error")):
            with self.assertRaises(OSError):
                write_config(self.path, dict(DEFAULT, address="other"))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.root.glob("*.tmp")), [])

    def test_broken_startup_file_is_preserved_before_next_save(self):
        broken = b'{bad json'
        self.path.write_bytes(broken)
        controller = Controller(Mock())
        self.assertTrue(controller.config_error)
        controller.save(DEFAULT)
        self.assertEqual(next(self.root.glob("controller.recovery-*.json")).read_bytes(), broken)
        self.assertEqual(read_backup(self.path), DEFAULT)

    def test_any_other_file_is_refused_in_plain_words(self):
        for content in (b"", b"hello", b'{"format": "swift-click-backup", "ver', b"\xff\xfe\x00"):
            with self.subTest(content=content):
                self.path.write_bytes(content)
                with self.assertRaisesRegex(ValueError, "not a valid Swift Click backup"):
                    read_backup(self.path)

    def test_connected_controller_refuses_restore(self):
        self.controller.connected = True
        before = self.path.read_bytes()
        with self.assertRaises(ValueError):
            restore_backup(self.controller, DEFAULT)
        self.assertEqual(self.path.read_bytes(), before)

    def test_failed_save_keeps_active_configuration_and_recovery_copy(self):
        before = copy.deepcopy(self.controller.config)
        with patch("swift_click.ble.controller.write_config", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                restore_backup(self.controller, dict(DEFAULT, address="new"))
        self.assertEqual(self.controller.config, before)
        self.assertEqual(read_backup(next((self.root / "backups").glob("*.json"))), before)
