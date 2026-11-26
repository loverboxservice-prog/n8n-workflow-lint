"""Profile merging: what a user profile can and cannot override."""

import json
import os
import tempfile
import unittest

from helpers import assert_fires, assert_quiet, lint, minimal, node

from n8n_workflow_lint.profiles import Profile, default_profile, load_profile

EXAMPLES = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples", "profiles"
)


class ProfileTests(unittest.TestCase):
    def test_default_profile_has_the_builtin_nodes(self):
        profile = default_profile()
        self.assertIn("n8n-nodes-base.webhook", profile.allowed_types)
        self.assertIn("n8n-nodes-base.webhook", profile.triggers)

    def test_allowed_types_are_merged_not_replaced(self):
        base = default_profile()
        merged = base.merged_with({"allowed_types": {"my.node": [1, 1]}})
        self.assertIn("my.node", merged.allowed_types)
        # The built-in list must survive the overlay.
        self.assertIn("n8n-nodes-base.webhook", merged.allowed_types)

    def test_allowed_types_can_be_tightened(self):
        base = default_profile()
        merged = base.merged_with({"allowed_types": {"n8n-nodes-base.webhook": [2, 2]}})
        self.assertEqual(merged.allowed_types["n8n-nodes-base.webhook"], (2, 2))

    def test_triggers_are_unioned(self):
        base = default_profile()
        merged = base.merged_with({"triggers": ["my.trigger"]})
        self.assertIn("my.trigger", merged.triggers)
        self.assertIn("n8n-nodes-base.webhook", merged.triggers)

    def test_credentialed_types_are_unioned(self):
        base = default_profile()
        merged = base.merged_with({"credentialed_types": ["my.node"]})
        self.assertIn("my.node", merged.credentialed_types)
        self.assertIn("n8n-nodes-base.postgres", merged.credentialed_types)

    def test_scalars_are_replaced_when_present(self):
        base = default_profile()
        merged = base.merged_with({"min_code_bytes": 99, "allow_unknown_types": True})
        self.assertEqual(merged.min_code_bytes, 99)
        self.assertTrue(merged.allow_unknown_types)

    def test_scalars_keep_the_base_value_when_absent(self):
        base = default_profile()
        merged = base.merged_with({"name": "x"})
        self.assertEqual(merged.min_code_bytes, base.min_code_bytes)
        self.assertEqual(merged.allow_unknown_types, base.allow_unknown_types)

    def test_unknown_keys_are_preserved(self):
        base = default_profile()
        merged = base.merged_with({"my_rule_setting": {"strict": True}})
        self.assertEqual(merged.extra["my_rule_setting"], {"strict": True})

    def test_unknown_keys_survive_a_round_trip(self):
        profile = Profile.from_dict({"name": "x", "custom": 7})
        self.assertEqual(profile.extra["custom"], 7)
        self.assertEqual(profile.to_dict()["custom"], 7)

    def test_min_code_bytes_comes_from_the_profile(self):
        document = minimal()
        document["nodes"][1] = node(
            "Compute", "n8n-nodes-base.code", type_version=2, jsCode="return 1;"
        )
        # The default floor is 40 bytes, so this short snippet is flagged.
        assert_fires(lint(document), "WF403")
        # Lower the floor and the same workflow is fine.
        relaxed = default_profile()
        relaxed.min_code_bytes = 5
        assert_quiet(lint(document, relaxed), "WF403")


class LoadProfileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, data):
        path = os.path.join(self.tmp.name, "profile.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        return path

    def test_load_profile_layers_on_the_default(self):
        path = self.write({"allowed_types": {"my.node": [1, 1]}})
        profile = load_profile(path)
        self.assertIn("my.node", profile.allowed_types)
        self.assertIn("n8n-nodes-base.webhook", profile.allowed_types)

    def test_load_profile_without_a_path_returns_the_default(self):
        profile = load_profile(None)
        self.assertEqual(profile.name, "base")

    def test_load_profile_raises_for_a_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            load_profile(os.path.join(self.tmp.name, "nope.json"))

    def test_the_shipped_example_profile_loads(self):
        path = os.path.join(EXAMPLES, "example.json")
        self.assertTrue(os.path.isfile(path), f"missing example profile: {path}")
        profile = load_profile(path)
        self.assertEqual(profile.name, "example-team")
        self.assertEqual(profile.min_code_bytes, 60)
        self.assertIn("n8n-nodes-evolution-api", profile.allowed_types)


if __name__ == "__main__":
    unittest.main()
