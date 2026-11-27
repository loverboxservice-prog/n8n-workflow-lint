"""Expression rules: WF201 - WF206."""

import unittest

from helpers import assert_fires, assert_quiet, link, lint, minimal, node, workflow
from n8n_workflow_lint.rules.expressions import extract_expressions


class ExtractExpressionsTests(unittest.TestCase):
    def test_handles_nested_braces(self):
        found = extract_expressions("prefix {{ $json.map(i => ({ id: i.id })) }} suffix")
        self.assertEqual(len(found), 1)
        expression, closed = found[0]
        self.assertTrue(closed)
        self.assertEqual(expression.strip(), "$json.map(i => ({ id: i.id }))")

    def test_detects_unclosed(self):
        found = extract_expressions("{{ $json.name ")
        self.assertEqual(len(found), 1)
        self.assertFalse(found[0][1])

    def test_finds_several(self):
        self.assertEqual(len(extract_expressions("{{ $a }} and {{ $b }}")), 2)


class ExpressionRulesTests(unittest.TestCase):
    def test_wf201_unbalanced_braces(self):
        document = minimal()
        document["nodes"][1]["parameters"]["note"] = "{{ $json.name "
        assert_fires(lint(document), "WF201")

    def test_wf202_reference_to_unknown_node(self):
        document = minimal()
        document["nodes"][1]["parameters"]["note"] = "{{ $('Ghost Node').json.value }}"
        assert_fires(lint(document), "WF202")

    def test_wf202_reference_to_known_node_is_quiet(self):
        document = minimal()
        document["nodes"][1]["parameters"]["note"] = "{{ $('Start').json.body }}"
        assert_quiet(lint(document), "WF202")

    def test_wf203_expression_never_closed(self):
        document = minimal()
        document["nodes"][1]["parameters"]["note"] = "value {{ $json.name"
        assert_fires(lint(document), "WF203")

    def test_wf204_empty_expression(self):
        document = minimal()
        document["nodes"][1]["parameters"]["note"] = "value {{  }}"
        assert_fires(lint(document), "WF204")

    def test_wf205_invalid_javascript_expression(self):
        document = minimal()
        document["nodes"][1]["parameters"]["note"] = "{{ 1 +  }}"
        assert_fires(lint(document), "WF205")

    def test_wf205_valid_expression_is_quiet(self):
        document = minimal()
        document["nodes"][1]["parameters"]["note"] = "{{ $json.items.length > 0 }}"
        assert_quiet(lint(document), "WF205")

    def test_wf205_skips_code_node_source(self):
        """A Code node's jsCode is source code, not an expression."""
        document = minimal()
        document["nodes"][1]["type"] = "n8n-nodes-base.code"
        document["nodes"][1]["typeVersion"] = 2
        document["nodes"][1]["parameters"] = {
            "jsCode": "// not an expression: {{ deliberately unbalanced\nreturn [{ json: {} }];"
        }
        assert_quiet(lint(document), "WF205")

    def test_wf206_bare_json_after_http(self):
        document = workflow(
            nodes=[
                node("Start", "n8n-nodes-base.webhook", type_version=1, path="hook"),
                node(
                    "Fetch",
                    "n8n-nodes-base.httpRequest",
                    type_version=4,
                    url="https://example.test",
                ),
                node("Use", assignments={}),
            ],
            connections={
                "Start": {"main": [[link("Fetch")]]},
                "Fetch": {"main": [[link("Use")]]},
            },
        )
        document["nodes"][2]["parameters"]["note"] = "{{ $json.result }}"
        assert_fires(lint(document), "WF206")

    def test_wf206_named_reference_after_http_is_quiet(self):
        document = workflow(
            nodes=[
                node("Start", "n8n-nodes-base.webhook", type_version=1, path="hook"),
                node(
                    "Fetch",
                    "n8n-nodes-base.httpRequest",
                    type_version=4,
                    url="https://example.test",
                ),
                node("Use", assignments={}),
            ],
            connections={
                "Start": {"main": [[link("Fetch")]]},
                "Fetch": {"main": [[link("Use")]]},
            },
        )
        document["nodes"][2]["parameters"]["note"] = "{{ $('Start').json.result }}"
        assert_quiet(lint(document), "WF206")


if __name__ == "__main__":
    unittest.main()
