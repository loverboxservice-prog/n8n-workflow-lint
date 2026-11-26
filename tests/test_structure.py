"""Structure rules: WF001 - WF007."""

import unittest

from helpers import assert_fires, assert_quiet, lint, minimal, workflow

from n8n_workflow_lint.rules.base import rule_specs


class StructureTests(unittest.TestCase):
    def test_clean_workflow_has_no_findings(self):
        self.assertEqual(lint(minimal()), [])

    def test_rule_ids_are_unique(self):
        ids = [spec.rule_id for spec in rule_specs()]
        self.assertEqual(len(ids), len(set(ids)))

    def test_wf001_missing_top_level_key(self):
        document = minimal()
        del document["settings"]
        assert_fires(lint(document), "WF001")

    def test_wf002_nodes_not_an_array(self):
        document = minimal()
        document["nodes"] = {"nope": True}
        assert_fires(lint(document), "WF002")

    def test_wf002_nodes_empty(self):
        assert_fires(lint(workflow(nodes=[])), "WF002")

    def test_wf003_node_missing_field(self):
        document = minimal()
        del document["nodes"][1]["position"]
        assert_fires(lint(document), "WF003")

    def test_wf004_duplicate_node_id(self):
        document = minimal()
        document["nodes"][1]["id"] = document["nodes"][0]["id"]
        assert_fires(lint(document), "WF004")

    def test_wf005_duplicate_node_name(self):
        document = minimal()
        document["nodes"][1]["name"] = document["nodes"][0]["name"]
        assert_fires(lint(document), "WF005")

    def test_wf006_community_node_type(self):
        document = minimal()
        document["nodes"][1]["type"] = "n8n-nodes-base-communityThing"
        assert_fires(lint(document), "WF006")

    def test_wf006_unknown_builtin(self):
        document = minimal()
        document["nodes"][1]["type"] = "n8n-nodes-base.notARealNode"
        assert_fires(lint(document), "WF006")

    def test_wf006_allow_unknown_types_profile(self):
        from n8n_workflow_lint.profiles import default_profile

        document = minimal()
        document["nodes"][1]["type"] = "n8n-nodes-base-communityThing"
        profile = default_profile()
        profile.allow_unknown_types = True
        assert_quiet(lint(document, profile), "WF006")

    def test_wf007_type_version_too_new(self):
        document = minimal()
        document["nodes"][1]["typeVersion"] = 99
        assert_fires(lint(document), "WF007")

    def test_wf007_type_version_too_old(self):
        document = minimal()
        document["nodes"][1]["typeVersion"] = 0
        assert_fires(lint(document), "WF007")

    def test_wf007_type_version_in_range_is_quiet(self):
        document = minimal()
        document["nodes"][1]["typeVersion"] = 3
        assert_quiet(lint(document), "WF007")

    def test_wf008_file_that_is_not_a_workflow(self):
        document = {"name": "a profile, not a workflow", "min_code_bytes": 40}
        assert_fires(lint(document), "WF008")

    def test_wf008_quiet_for_a_real_workflow(self):
        assert_quiet(lint(minimal()), "WF008")

    def test_a_non_workflow_file_triggers_no_other_rule(self):
        # A profile file has no nodes, so every structural rule would fire on
        # it for no reason. Only the rule that says "this is not a workflow"
        # should run.
        document = {"name": "a profile, not a workflow"}
        findings = lint(document)
        self.assertEqual([f.rule_id for f in findings], ["WF008"])

    def test_a_workflow_missing_settings_is_still_a_workflow(self):
        # The gate must not swallow WF001: a workflow that lost a key is
        # exactly the file worth complaining about.
        document = minimal()
        del document["settings"]
        assert_fires(lint(document), "WF001")
        assert_quiet(lint(document), "WF008")


if __name__ == "__main__":
    unittest.main()
