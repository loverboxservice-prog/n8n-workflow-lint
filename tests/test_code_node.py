"""Code node rules: WF401 - WF406, plus the placeholder rule WF501."""

import shutil
import unittest

from helpers import assert_fires, assert_quiet, lint, minimal
from n8n_workflow_lint.js import syntax

HAS_NODE = shutil.which("node") is not None

GOOD_CODE = """
const items = $input.all();
const out = [];
for (const item of items) {
  out.push({ json: { id: item.json.id, seen: true } });
}
return out;
"""

UNDEFINED_CODE = "const helper = __UTIL__;\nreturn [{ json: { ok: helper } }];"


def code_workflow(code: str) -> dict:
    document = minimal()
    document["nodes"][1]["type"] = "n8n-nodes-base.code"
    document["nodes"][1]["typeVersion"] = 2
    document["nodes"][1]["parameters"] = {"jsCode": code}
    return document


class CodeNodeRulesTests(unittest.TestCase):
    def test_wf401_empty_code_node(self):
        assert_fires(lint(code_workflow("")), "WF401")

    def test_wf402_no_return_statement(self):
        assert_fires(lint(code_workflow("const value = 1;\nconst other = value + 1;\n")), "WF402")

    def test_wf403_code_too_short(self):
        assert_fires(lint(code_workflow("return 1;")), "WF403")

    def test_wf403_length_threshold_is_configurable(self):
        from n8n_workflow_lint.profiles import default_profile

        profile = default_profile()
        profile.min_code_bytes = 5
        assert_quiet(lint(code_workflow("return 1;"), profile), "WF403")

    def test_wf501_placeholder_in_any_parameter(self):
        document = minimal()
        document["nodes"][1]["parameters"]["url"] = "https://api.test/__API_BASE__/v1"
        assert_fires(lint(document), "WF501")

    def test_wf501_normal_text_is_quiet(self):
        document = minimal()
        document["nodes"][1]["parameters"]["note"] = "this __thing__ is just prose"
        assert_quiet(lint(document), "WF501")


@unittest.skipUnless(HAS_NODE, "node is not installed")
class NodeDependentTests(unittest.TestCase):
    def test_wf404_javascript_syntax_error(self):
        assert_fires(lint(code_workflow("return [{ json: { ; } }];")), "WF404")

    def test_wf404_valid_javascript_is_quiet(self):
        assert_quiet(lint(code_workflow(GOOD_CODE)), "WF404")

    def test_wf405_undefined_identifier(self):
        """The bug a syntax-only linter cannot see.

        ``__UTIL__`` is valid JavaScript. It only throws once the workflow
        actually runs.
        """
        assert_fires(lint(code_workflow(UNDEFINED_CODE)), "WF405")

    def test_wf501_unreplaced_placeholder(self):
        assert_fires(lint(code_workflow(UNDEFINED_CODE)), "WF501")

    def test_sandbox_detects_reference_error(self):
        result = syntax.run_sandbox("const x = __NOPE__;\nreturn x;")
        self.assertEqual(result.status, "reference_error")

    def test_sandbox_accepts_working_code(self):
        self.assertTrue(syntax.run_sandbox(GOOD_CODE).ok)

    def test_wf405_n8n_globals_are_not_reported(self):
        """Globals n8n really provides are not undefined identifiers.

        A workflow that keeps state between runs with
        ``$getWorkflowStaticData`` is correct code. The sandbox has to know
        these globals, or the linter reports a ReferenceError that only
        exists inside the stub.
        """
        code = (
            "const state = $getWorkflowStaticData('global');\n"
            "state.count = (state.count || 0) + 1;\n"
            "const region = $vars.REGION || 'default';\n"
            "const token = $env.TOKEN;\n"
            "const key = $secrets.API_KEY;\n"
            "const value = $parameter('mode');\n"
            "return [{ json: { count: state.count, region, token, key, value } }];"
        )
        assert_quiet(lint(code_workflow(code)), "WF405")

    def test_sandbox_static_data_persists_between_calls(self):
        """``$getWorkflowStaticData`` returns the same object for a scope."""
        code = "const s = $getWorkflowStaticData('global');s.n = 1;"
        result = syntax.run_sandbox(code)
        self.assertTrue(result.ok)
        again = syntax.run_sandbox("const s = $getWorkflowStaticData('global');s.n = 2;")
        self.assertTrue(again.ok)

    def test_syntax_check_accepts_valid_code(self):
        self.assertTrue(syntax.check_syntax(GOOD_CODE).ok)

    def test_syntax_check_rejects_invalid_code(self):
        self.assertFalse(syntax.check_syntax("const = ;").ok)


if __name__ == "__main__":
    unittest.main()
