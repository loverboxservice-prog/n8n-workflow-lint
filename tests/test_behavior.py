"""Behavioural verification of Code nodes."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from n8n_workflow_lint.behavior import code_nodes, extract_code_node, run_code_node

HAS_NODE = shutil.which("node") is not None

DOUBLER = """
const items = $input.all();
return items.map((item) => ({ json: { n: item.json.n * 2 } }));
"""

FILTER = """
const items = $input.all();
return items
  .filter((item) => item.json.keep)
  .map((item) => ({ json: { id: item.json.id } }));
"""


@unittest.skipUnless(HAS_NODE, "node is not installed")
class RunCodeNodeTests(unittest.TestCase):
    def test_doubles_the_input(self):
        result = run_code_node(DOUBLER, {"n": 21})
        self.assertTrue(result.ok)
        self.assertEqual(result.json_payload(), {"n": 42})

    def test_filters_a_list(self):
        result = run_code_node(
            FILTER,
            [
                {"id": "a", "keep": True},
                {"id": "b", "keep": False},
                {"id": "c", "keep": True},
            ],
        )
        self.assertTrue(result.ok)
        self.assertEqual([item["json"]["id"] for item in result.output], ["a", "c"])

    def test_reports_reference_error(self):
        result = run_code_node("const x = __MISSING__;\nreturn x;", {})
        self.assertFalse(result.ok)
        self.assertEqual(result.kind, "reference")

    def test_reports_runtime_error(self):
        result = run_code_node("throw new Error('boom');", {})
        self.assertFalse(result.ok)
        self.assertEqual(result.kind, "runtime")
        self.assertIn("boom", result.error)

    def test_normalises_a_bare_object(self):
        result = run_code_node("return { json: { ok: true } };", {})
        self.assertTrue(result.ok)
        self.assertEqual(result.json_payload(), {"ok": True})

    def test_normalises_a_plain_value(self):
        result = run_code_node("return 42;", {})
        self.assertTrue(result.ok)
        self.assertEqual(result.json_payload(), 42)


class CodeNodeExtractionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "demo.json"
        self.path.write_text(
            json.dumps(
                {
                    "name": "demo",
                    "nodes": [
                        {
                            "id": "1",
                            "name": "Double",
                            "type": "n8n-nodes-base.code",
                            "typeVersion": 2,
                            "position": [0, 0],
                            "parameters": {"jsCode": DOUBLER},
                        },
                        {
                            "id": "2",
                            "name": "Plain",
                            "type": "n8n-nodes-base.set",
                            "typeVersion": 2,
                            "position": [0, 0],
                            "parameters": {},
                        },
                    ],
                    "connections": {},
                    "settings": {},
                }
            ),
            encoding="utf-8",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_code_nodes_reads_a_workflow(self):
        nodes = code_nodes(str(self.path))
        self.assertEqual(list(nodes), ["Double"])
        self.assertEqual(nodes["Double"], DOUBLER)

    def test_extract_code_node(self):
        self.assertEqual(extract_code_node(str(self.path), "Double"), DOUBLER)

    def test_extract_code_node_reports_what_it_found(self):
        with self.assertRaises(KeyError) as caught:
            extract_code_node(str(self.path), "Missing")
        self.assertIn("no Code node named", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
