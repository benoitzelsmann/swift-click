"""Named button configurations, each for one riding app."""
import copy
import unittest
import uuid

from swift_click.core import profiles
from swift_click.core.settings import DEFAULT, validate


def fresh():
    return profiles.ensure(validate(copy.deepcopy(DEFAULT)), "mywhoosh", "MyWhoosh")


class ProfileTests(unittest.TestCase):
    def test_the_first_configuration_keeps_the_assignments_in_use(self):
        config = copy.deepcopy(DEFAULT)
        config["buttons"]["a"]["short"] = "shift_up"
        config = profiles.ensure(validate(config), "mywhoosh", "MyWhoosh")
        self.assertEqual(profiles.active(config)["name"], "MyWhoosh")
        self.assertEqual(profiles.active(config)["buttons"]["a"]["short"], "shift_up")
        self.assertEqual(config["buttons"]["a"]["short"], "shift_up")
        self.assertIs(profiles.ensure(config, "tpv", "TPV"), config)

    def test_a_fresh_setup_starts_with_the_app_defaults(self):
        config = fresh()
        self.assertEqual(config["buttons"]["plus"]["short"], "shift_up")
        self.assertEqual(config["buttons"]["b"]["short"], "shift_down")
        self.assertEqual(config["buttons"]["z"]["short"], "junction_left")
        self.assertEqual(config["buttons"]["di2_right_outer"]["short"], "shift_down")
        # Single presses only: a double press would delay every single one.
        self.assertFalse(any(flags[kind] for flags in config["enabled"].values() for kind in ("double", "long", "hold")))
        self.assertEqual(validate(config)["buttons"], config["buttons"])
        for app in ("mywhoosh", "tpv"):
            validate(dict(copy.deepcopy(config), **profiles.defaults(app)))

    def test_another_app_starts_from_its_own_defaults(self):
        config = fresh()
        config["buttons"]["a"]["short"] = "junction_left"
        config["buttons"]["y"]["short"] = "intensity_up"
        config["buttons"]["z"]["short"] = "shift_down"
        config = profiles.for_app(validate(config), "tpv", "TPV")
        self.assertEqual(profiles.active(config)["app"], "tpv")
        self.assertEqual((config["buttons"]["a"]["short"], config["buttons"]["y"]["short"]),
                         ("whoosh_right", "obc_camera"))
        self.assertEqual(config["buttons"]["z"]["short"], "whoosh_left")
        # Back to MyWhoosh: its own configuration returns whole.
        config = profiles.for_app(validate(config), "mywhoosh", "MyWhoosh")
        self.assertEqual(config["buttons"]["a"]["short"], "junction_left")
        self.assertEqual(config["buttons"]["y"]["short"], "intensity_up")

    def test_the_last_configuration_used_with_an_app_comes_back(self):
        config = fresh()
        config, erg = profiles.create(config, "ERG", "mywhoosh")
        config["buttons"]["a"]["short"] = "intensity_up"
        config = profiles.for_app(validate(config), "tpv", "TPV")
        config = profiles.for_app(validate(config), "mywhoosh", "MyWhoosh")
        self.assertEqual(config["profile"], erg)
        self.assertEqual(config["buttons"]["a"]["short"], "intensity_up")

    def test_deleting_the_active_configuration_switches_to_another(self):
        config = fresh()
        with self.assertRaises(ValueError):
            profiles.delete(config, config["profile"])
        first = config["profile"]
        config, erg = profiles.create(config, "ERG", "mywhoosh")
        config["buttons"]["b"]["short"] = "volume_up"
        config = profiles.delete(validate(config), erg)
        self.assertEqual(config["profile"], first)
        self.assertEqual(config["buttons"]["b"]["short"], "shift_down")
        self.assertEqual(list(config["profiles"]), [first])

    def test_saved_configurations_are_repaired_rather_than_refused(self):
        config = fresh()
        stored = config["profiles"][config["profile"]]
        stored["buttons"]["a"]["short"] = {"action": "routine", "routine_id": str(uuid.uuid4())}
        stored["buttons"].pop("b")
        stored["enabled"]["y"]["double"] = "yes"
        stored["extra"] = 1
        repaired = validate(config)["profiles"][config["profile"]]
        self.assertEqual(repaired["buttons"]["a"]["short"], "none")
        self.assertEqual(repaired["buttons"]["b"], DEFAULT["buttons"]["b"])
        self.assertIs(repaired["enabled"]["y"]["double"], False)
        self.assertNotIn("extra", repaired)

    def test_invalid_configurations_are_refused(self):
        for change in (lambda p: p.update(name=""), lambda p: p.update(name="x" * 41), lambda p: p.update(app="zwift"),
                       lambda p: p.update(used=-1)):
            config = fresh()
            change(config["profiles"][config["profile"]])
            with self.assertRaises(ValueError):
                validate(config)
        config = fresh()
        config["profile"] = str(uuid.uuid4())
        self.assertEqual(validate(config)["profile"], "")

    def test_older_settings_load_without_configurations(self):
        config = copy.deepcopy(DEFAULT)
        del config["profiles"], config["profile"]
        loaded = validate(config)
        self.assertEqual((loaded["profiles"], loaded["profile"]), ({}, ""))


if __name__ == "__main__":
    unittest.main()
