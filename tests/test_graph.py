"""Graph rules: WF101 - WF107."""

import unittest

from helpers import assert_fires, assert_quiet, link, lint, minimal, node, workflow


class GraphTests(unittest.TestCase):
    def test_wf101_connection_from_unknown_node(self):
        document = minimal()
        document["connections"]["Ghost"] = {"main": [[link("Build")]]}
        assert_fires(lint(document), "WF101")

    def test_wf102_connection_to_unknown_node(self):
        document = minimal()
        document["connections"]["Start"] = {"main": [[link("Ghost")]]}
        assert_fires(lint(document), "WF102")

    def test_wf103_no_trigger(self):
        document = minimal()
        document["nodes"][0]["type"] = "n8n-nodes-base.set"
        document["nodes"][0]["typeVersion"] = 2
        document["nodes"][0]["parameters"] = {"assignments": {}}
        assert_fires(lint(document), "WF103")

    def test_wf104_unreachable_node(self):
        document = minimal()
        document["nodes"].append(node("Orphan", "n8n-nodes-base.set", assignments={}))
        assert_fires(lint(document), "WF104")

    def test_wf104_sticky_note_may_be_unreachable(self):
        document = minimal()
        document["nodes"].append(
            node("Note", "n8n-nodes-base.stickyNote", type_version=1, content="just a note")
        )
        assert_quiet(lint(document), "WF104")

    def test_wf105_two_branches_without_merge(self):
        document = workflow(
            nodes=[
                node("Start", "n8n-nodes-base.webhook", type_version=1, path="hook"),
                node("A", assignments={}),
                node("B", assignments={}),
                node("Join", assignments={}),
            ],
            connections={
                "Start": {"main": [[link("A")]]},
                "A": {"main": [[link("Join")]]},
                "B": {"main": [[link("Join")]]},
            },
        )
        assert_fires(lint(document), "WF105")

    def test_wf105_merge_node_is_exempt(self):
        document = workflow(
            nodes=[
                node("Start", "n8n-nodes-base.webhook", type_version=1, path="hook"),
                node("A", assignments={}),
                node("B", assignments={}),
                node("Join", "n8n-nodes-base.merge", type_version=3, numberInputs=2),
            ],
            connections={
                "Start": {"main": [[link("A")]]},
                "A": {"main": [[link("Join", 0)]]},
                "B": {"main": [[link("Join", 1)]]},
            },
        )
        assert_quiet(lint(document), "WF105")
        assert_quiet(lint(document), "WF106")

    def test_wf105_branches_from_one_if_are_mutually_exclusive(self):
        """Two branches leaving different outputs of one IF never both fire.

        n8n runs the branch it took, so the node they join executes once and
        sees one branch's data. That is not a missing Merge.
        """
        document = workflow(
            nodes=[
                node("Start", "n8n-nodes-base.webhook", type_version=1, path="hook"),
                node("Choice", "n8n-nodes-base.if", type_version=2),
                node("A", assignments={}),
                node("B", assignments={}),
                node("Join", assignments={}),
            ],
            connections={
                "Start": {"main": [[link("Choice")]]},
                "Choice": {"main": [[link("A")], [link("B")]]},
                "A": {"main": [[link("Join")]]},
                "B": {"main": [[link("Join")]]},
            },
        )
        assert_quiet(lint(document), "WF105")

    def test_wf105_retry_loop_is_not_a_second_branch(self):
        """A node polled until it is ready is meant to run again.

        The edge that closes the loop is not a second branch arriving at the
        node; it is the same branch coming back around.
        """
        document = workflow(
            nodes=[
                node("Start", "n8n-nodes-base.webhook", type_version=1, path="hook"),
                node("Poll", assignments={}),
                node("Check", assignments={}),
                node("Wait", assignments={}),
            ],
            connections={
                "Start": {"main": [[link("Poll")]]},
                "Poll": {"main": [[link("Check")]]},
                "Check": {"main": [[link("Wait")]]},
                "Wait": {"main": [[link("Poll")]]},
            },
        )
        assert_quiet(lint(document), "WF105")

    def test_wf105_switch_in_all_matching_mode_is_not_exclusive(self):
        """A Switch runs every rule that matches, by default.

        Its outputs can fire in the same execution, so branches leaving them
        really are parallel and the node they join runs once per branch.
        """
        document = workflow(
            nodes=[
                node("Start", "n8n-nodes-base.webhook", type_version=1, path="hook"),
                node("Route", "n8n-nodes-base.switch", type_version=3, rules={}),
                node("A", assignments={}),
                node("B", assignments={}),
                node("Join", assignments={}),
            ],
            connections={
                "Start": {"main": [[link("Route")]]},
                "Route": {"main": [[link("A")], [link("B")]]},
                "A": {"main": [[link("Join")]]},
                "B": {"main": [[link("Join")]]},
            },
        )
        assert_fires(lint(document), "WF105")

    def test_wf105_switch_in_first_match_mode_is_exclusive(self):
        """``firstMatch`` picks exactly one output, so the branches are not
        parallel."""
        document = workflow(
            nodes=[
                node("Start", "n8n-nodes-base.webhook", type_version=1, path="hook"),
                node(
                    "Route",
                    "n8n-nodes-base.switch",
                    type_version=3,
                    rules={},
                    mode="firstMatch",
                ),
                node("A", assignments={}),
                node("B", assignments={}),
                node("Join", assignments={}),
            ],
            connections={
                "Start": {"main": [[link("Route")]]},
                "Route": {"main": [[link("A")], [link("B")]]},
                "A": {"main": [[link("Join")]]},
                "B": {"main": [[link("Join")]]},
            },
        )
        assert_quiet(lint(document), "WF105")

    def test_wf104_attached_model_node_is_reachable(self):
        """A language model wired into an agent does execute.

        The connection is not a data-flow edge, so the model node has no
        upstream of its own -- but it runs whenever the agent runs. Reporting
        it as unreachable would be wrong.
        """
        document = workflow(
            nodes=[
                node("Start", "n8n-nodes-base.webhook", type_version=1, path="hook"),
                node("Agent", "@n8n/n8n-nodes-langchain.agent", type_version=3),
                node("Model", "@n8n/n8n-nodes-langchain.lmChatOpenAi", type_version=1),
            ],
            connections={
                "Start": {"main": [[link("Agent")]]},
                "Model": {
                    "ai_languageModel": [
                        [{"node": "Agent", "type": "ai_languageModel", "index": 0}]
                    ]
                },
            },
        )
        assert_quiet(lint(document), "WF104")

    def test_wf106_merge_indices_must_be_sequential(self):
        """Regression: the merge input index lives on the link, not the branch.

        n8n writes two different indices. The one that matters for a Merge
        node is the ``index`` field of the link itself. Reading the branch
        position instead reports every input as slot 0.
        """
        document = workflow(
            nodes=[
                node("Start", "n8n-nodes-base.webhook", type_version=1, path="hook"),
                node("A", assignments={}),
                node("B", assignments={}),
                node("Join", "n8n-nodes-base.merge", type_version=3, numberInputs=2),
            ],
            connections={
                "Start": {"main": [[link("A")]]},
                "A": {"main": [[link("Join", 0)]]},
                "B": {"main": [[link("Join", 0)]]},
            },
        )
        assert_fires(lint(document), "WF106")

    def test_wf106_merge_indices_with_a_gap(self):
        document = workflow(
            nodes=[
                node("Start", "n8n-nodes-base.webhook", type_version=1, path="hook"),
                node("A", assignments={}),
                node("B", assignments={}),
                node("Join", "n8n-nodes-base.merge", type_version=3, numberInputs=2),
            ],
            connections={
                "Start": {"main": [[link("A")]]},
                "A": {"main": [[link("Join", 0)]]},
                "B": {"main": [[link("Join", 2)]]},
            },
        )
        assert_fires(lint(document), "WF106")

    def test_wf107_duplicate_webhook_path(self):
        document = workflow(
            nodes=[
                node("Start", "n8n-nodes-base.webhook", type_version=1, path="hook"),
                node("Also", "n8n-nodes-base.webhook", type_version=1, path="hook"),
            ]
        )
        assert_fires(lint(document), "WF107")

    def test_wf107_distinct_webhook_paths_are_quiet(self):
        document = workflow(
            nodes=[
                node("Start", "n8n-nodes-base.webhook", type_version=1, path="one"),
                node("Also", "n8n-nodes-base.webhook", type_version=1, path="two"),
            ]
        )
        assert_quiet(lint(document), "WF107")


if __name__ == "__main__":
    unittest.main()
