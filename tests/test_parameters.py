"""Parameter rules: WF301 - WF306."""

import unittest

from helpers import assert_fires, assert_quiet, lint, minimal


class ParameterRulesTests(unittest.TestCase):
    def test_wf301_send_body_without_specify_body(self):
        document = minimal()
        document["nodes"][1]["type"] = "n8n-nodes-base.httpRequest"
        document["nodes"][1]["typeVersion"] = 4
        document["nodes"][1]["parameters"] = {"sendBody": True}
        assert_fires(lint(document), "WF301")

    def test_wf302_json_body_missing(self):
        document = minimal()
        document["nodes"][1]["type"] = "n8n-nodes-base.httpRequest"
        document["nodes"][1]["typeVersion"] = 4
        document["nodes"][1]["parameters"] = {"sendBody": True, "specifyBody": "json"}
        assert_fires(lint(document), "WF302")

    def test_wf302_json_body_present_is_quiet(self):
        document = minimal()
        document["nodes"][1]["type"] = "n8n-nodes-base.httpRequest"
        document["nodes"][1]["typeVersion"] = 4
        document["nodes"][1]["parameters"] = {
            "sendBody": True,
            "specifyBody": "json",
            "jsonBody": '{"a": 1}',
        }
        assert_quiet(lint(document), "WF302")

    def test_wf303_post_without_body(self):
        document = minimal()
        document["nodes"][1]["type"] = "n8n-nodes-base.httpRequest"
        document["nodes"][1]["typeVersion"] = 4
        document["nodes"][1]["parameters"] = {"method": "POST", "url": "https://example.test"}
        assert_fires(lint(document), "WF303")

    def test_wf304_missing_credential(self):
        document = minimal()
        document["nodes"][1]["type"] = "n8n-nodes-base.postgres"
        document["nodes"][1]["typeVersion"] = 2
        document["nodes"][1]["parameters"] = {"operation": "executeQuery", "query": "select 1"}
        assert_fires(lint(document), "WF304")

    def test_wf304_credential_present_is_quiet(self):
        document = minimal()
        document["nodes"][1]["type"] = "n8n-nodes-base.postgres"
        document["nodes"][1]["typeVersion"] = 2
        document["nodes"][1]["parameters"] = {"operation": "executeQuery", "query": "select 1"}
        document["nodes"][1]["credentials"] = {"postgres": {"id": "17", "name": "local db"}}
        assert_quiet(lint(document), "WF304")

    def test_wf305_placeholder_credential(self):
        document = minimal()
        document["nodes"][1]["type"] = "n8n-nodes-base.postgres"
        document["nodes"][1]["typeVersion"] = 2
        document["nodes"][1]["parameters"] = {"operation": "executeQuery", "query": "select 1"}
        document["nodes"][1]["credentials"] = {
            "postgres": {"id": "REPLACE_ME", "name": "REPLACE_ME"}
        }
        assert_fires(lint(document), "WF305")

    def test_wf305_real_credential_is_quiet(self):
        document = minimal()
        document["nodes"][1]["type"] = "n8n-nodes-base.postgres"
        document["nodes"][1]["typeVersion"] = 2
        document["nodes"][1]["parameters"] = {"operation": "executeQuery", "query": "select 1"}
        document["nodes"][1]["credentials"] = {"postgres": {"id": "42", "name": "local db"}}
        assert_quiet(lint(document), "WF305")

    def test_wf306_execute_command_contains_expression(self):
        document = minimal()
        document["nodes"][1]["type"] = "n8n-nodes-base.executeCommand"
        document["nodes"][1]["typeVersion"] = 1
        document["nodes"][1]["parameters"] = {"command": "echo {{ $json.name }}"}
        assert_fires(lint(document), "WF306")

    def test_wf306_plain_command_is_quiet(self):
        document = minimal()
        document["nodes"][1]["type"] = "n8n-nodes-base.executeCommand"
        document["nodes"][1]["typeVersion"] = 1
        document["nodes"][1]["parameters"] = {"command": "ls -la /tmp"}
        assert_quiet(lint(document), "WF306")


if __name__ == "__main__":
    unittest.main()
