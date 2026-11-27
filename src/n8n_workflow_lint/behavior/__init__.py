"""Behavioural testing for Code nodes.

A Code node is a function. Static analysis tells you the shape of the
function; behavioural testing tells you what it returns.

This module runs a Code node's JavaScript in a sandbox with n8n's globals
injected, feeds it an input, and hands back the normalised output. Use it to
assert that a node transforms input the way you think it does -- the same
way you would test any other function.

    >>> from n8n_workflow_lint.behavior import run_code_node
    >>> result = run_code_node("return [{ json: { n: $json.n * 2 } }];", {"n": 21})
    >>> result.ok
    True
    >>> result.json_payload()
    {'n': 42}
"""

from __future__ import annotations

import json
import os

from ..js.syntax import BehaviourResult, run_behaviour

__all__ = [
    "BehaviourResult",
    "run_code_node",
    "extract_code_node",
    "code_nodes",
]


def run_code_node(code: str, payload: dict | None = None, timeout: int = 8000) -> BehaviourResult:
    """Execute ``code`` with ``payload`` as the incoming item.

    Returns a :class:`BehaviourResult`. ``result.json_payload()`` gives the
    ``json`` body of the first output item, which is what the next node in
    the workflow would receive.
    """
    return run_behaviour(code, payload if payload is not None else {}, timeout)


def code_nodes(workflow_path: str) -> dict[str, str]:
    """Map node name -> JavaScript source for every Code node in a workflow."""
    with open(workflow_path, encoding="utf-8") as handle:
        raw = json.load(handle)
    out: dict[str, str] = {}
    for node in raw.get("nodes", []):
        if not isinstance(node, dict):
            continue
        if node.get("type") != "n8n-nodes-base.code":
            continue
        name = node.get("name")
        code = (node.get("parameters") or {}).get("jsCode")
        if isinstance(name, str) and isinstance(code, str):
            out[name] = code
    return out


def extract_code_node(workflow_path: str, node_name: str) -> str:
    """Return the JavaScript of one named Code node.

    Raises ``KeyError`` when the workflow has no such Code node.
    """
    nodes = code_nodes(workflow_path)
    if node_name not in nodes:
        available = ", ".join(sorted(nodes)) or "(none)"
        raise KeyError(
            f"no Code node named {node_name!r} in {os.path.basename(workflow_path)}; found: {available}"
        )
    return nodes[node_name]
