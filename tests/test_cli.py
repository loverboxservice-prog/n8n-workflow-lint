"""The CLI contract: arguments, output formats, exit codes."""

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from n8n_workflow_lint.cli import main

HAS_NODE = shutil.which("node") is not None

CLEAN = {
    "name": "Clean",
    "nodes": [
        {
            "id": "1",
            "name": "Start",
            "type": "n8n-nodes-base.webhook",
            "typeVersion": 1,
            "position": [0, 0],
            "parameters": {"path": "hook"},
        },
        {
            "id": "2",
            "name": "Build",
            "type": "n8n-nodes-base.set",
            "typeVersion": 2,
            "position": [0, 0],
            "parameters": {"assignments": {}},
        },
    ],
    "connections": {"Start": {"main": [[{"node": "Build", "type": "main", "index": 0}]]}},
    "settings": {},
}

BROKEN = {
    "name": "Broken",
    "nodes": [
        {
            "id": "1",
            "name": "Start",
            "type": "n8n-nodes-base.webhook",
            "typeVersion": 1,
            "position": [0, 0],
            "parameters": {"path": "hook"},
        },
        {
            "id": "2",
            "name": "Ghost",
            "type": "n8n-nodes-base.set",
            "typeVersion": 2,
            "position": [0, 0],
            "parameters": {"note": "{{ $('Missing Node').json.x }}"},
        },
    ],
    "connections": {"Start": {"main": [[{"node": "Nowhere", "type": "main", "index": 0}]]}},
    "settings": {},
}


def run_cli(argv):
    """Run the CLI and capture stdout. Returns ``(exit_code, stdout)``."""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = main(argv)
    return code, buffer.getvalue()


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.clean = root / "clean.json"
        self.clean.write_text(json.dumps(CLEAN), encoding="utf-8")
        self.broken = root / "broken.json"
        self.broken.write_text(json.dumps(BROKEN), encoding="utf-8")
        self.root = root

    def tearDown(self):
        self.tmp.cleanup()

    def test_clean_workflow_exits_zero(self):
        code, out = run_cli([str(self.clean)])
        self.assertEqual(code, 0)
        self.assertIn("no findings", out)

    def test_broken_workflow_exits_one(self):
        code, _ = run_cli([str(self.broken)])
        self.assertEqual(code, 1)

    def test_missing_path_exits_two(self):
        code, _ = run_cli([str(self.root / "nope.json")])
        self.assertEqual(code, 2)

    def test_fail_on_none_always_exits_zero(self):
        code, _ = run_cli([str(self.broken), "--fail-on", "none"])
        self.assertEqual(code, 0)

    def test_json_output_is_valid_json(self):
        _code, out = run_cli([str(self.broken), "--format", "json"])
        payload = json.loads(out)
        self.assertGreaterEqual(payload["summary"]["errors"], 1)
        self.assertTrue(payload["findings"])

    def test_sarif_output_is_valid(self):
        _code, out = run_cli([str(self.broken), "--format", "sarif"])
        payload = json.loads(out)
        self.assertEqual(payload["version"], "2.1.0")
        driver = payload["runs"][0]["tool"]["driver"]
        self.assertEqual(driver["name"], "n8n-workflow-lint")
        self.assertTrue(payload["runs"][0]["results"])
        self.assertTrue(driver["rules"])

    def test_list_rules(self):
        code, out = run_cli(["--list-rules"])
        self.assertEqual(code, 0)
        self.assertIn("WF001", out)
        self.assertIn("WF501", out)

    def test_only_runs_the_named_rule(self):
        _code, out = run_cli([str(self.broken), "--only", "WF202", "--format", "json"])
        payload = json.loads(out)
        self.assertLessEqual({f["rule_id"] for f in payload["findings"]}, {"WF202"})

    def test_disable_skips_the_named_rule(self):
        _code, out = run_cli([str(self.broken), "--disable", "WF202", "--format", "json"])
        payload = json.loads(out)
        self.assertNotIn("WF202", {f["rule_id"] for f in payload["findings"]})

    def test_unknown_rule_id_exits_two(self):
        code, _ = run_cli([str(self.clean), "--only", "WF999"])
        self.assertEqual(code, 2)

    def test_min_severity_filters_output(self):
        _code, out = run_cli([str(self.broken), "--min-severity", "error", "--format", "json"])
        payload = json.loads(out)
        self.assertTrue(all(f["severity"] == "error" for f in payload["findings"]))

    def test_directory_target_is_scanned(self):
        code, _ = run_cli([str(self.root)])
        self.assertEqual(code, 1)

    def test_directory_target_is_searched_recursively(self):
        nested = self.root / "workflows" / "team"
        nested.mkdir(parents=True)
        (nested / "deep.json").write_text(json.dumps(BROKEN), encoding="utf-8")
        _code, out = run_cli([str(self.root)])
        self.assertIn("deep.json", out)

    def test_vendor_directories_are_skipped(self):
        vendor = self.root / "node_modules" / "some-package"
        vendor.mkdir(parents=True)
        (vendor / "bad.json").write_text(json.dumps(BROKEN), encoding="utf-8")
        _code, out = run_cli([str(self.root), "--format", "json"])
        payload = json.loads(out)
        found = {f["workflow"] for f in payload["findings"]}
        self.assertNotIn("bad.json", found)

    def test_json_that_is_not_a_workflow_is_reported_as_info(self):
        lonely = self.root / "only-a-profile"
        lonely.mkdir()
        (lonely / "profile.json").write_text(
            json.dumps({"name": "p", "min_code_bytes": 40}), encoding="utf-8"
        )
        code, out = run_cli([str(lonely), "--format", "json"])
        payload = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(payload["summary"]["errors"], 0)
        self.assertEqual(payload["summary"]["infos"], 1)
        self.assertEqual(payload["findings"][0]["rule_id"], "WF008")

    @unittest.skipUnless(HAS_NODE, "node is not installed")
    def test_skip_node_removes_node_dependent_rules(self):
        _code, out = run_cli([str(self.broken), "--skip-node", "--format", "json"])
        payload = json.loads(out)
        self.assertNotIn("WF205", {f["rule_id"] for f in payload["findings"]})


if __name__ == "__main__":
    unittest.main()
