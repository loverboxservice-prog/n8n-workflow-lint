"""Shared helpers for the test suite.

The suite runs on the standard library's ``unittest`` on purpose: a
contributor needs nothing installed beyond Python itself to verify a change.
``python -m unittest discover -s tests`` is the whole setup.

Fixtures are built in Python rather than checked in as JSON files, so a test
reads like a specification instead of opening a blob.
"""

from __future__ import annotations

import copy
import os
import sys
from collections.abc import Iterable
from typing import Any

# The package lives in ``src/`` so that a wheel can be built from it. That
# layout means a fresh clone cannot import it until something puts ``src`` on
# the path -- so this module does that, once, before it imports the package.
# Installing the project (``pip install -e .``) works too; this just means
# nobody has to.
_SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from n8n_workflow_lint import run_workflow
from n8n_workflow_lint.loader import Workflow
from n8n_workflow_lint.model import Finding
from n8n_workflow_lint.profiles import Profile, default_profile


def node(
    name: str,
    node_type: str = "n8n-nodes-base.set",
    type_version: int = 2,
    node_id: str | None = None,
    position: list | None = None,
    **parameters: Any,
) -> dict:
    """Build one node object."""
    return {
        "id": node_id or name.replace(" ", "-"),
        "name": name,
        "type": node_type,
        "typeVersion": type_version,
        "position": position or [0, 0],
        "parameters": parameters,
    }


def workflow(
    nodes: Iterable[dict],
    connections: dict | None = None,
    name: str = "Test workflow",
    settings: dict | None = None,
) -> dict:
    """Build a workflow document."""
    return {
        "name": name,
        "nodes": list(nodes),
        "connections": connections if connections is not None else {},
        "settings": settings if settings is not None else {},
    }


def minimal() -> dict:
    """A workflow that passes every rule."""
    return workflow(
        nodes=[
            node("Start", "n8n-nodes-base.webhook", type_version=1, path="hook"),
            node("Build", "n8n-nodes-base.set", type_version=2, assignments={}),
        ],
        connections={"Start": {"main": [[link("Build")]]}},
    )


def link(target: str, index: int = 0) -> dict:
    """Build one connection link.

    ``index`` is the field n8n writes on the link. For a Merge node it is
    the input slot the edge lands in.
    """
    return {"node": target, "type": "main", "index": index}


def lint(document: dict, profile: Profile | None = None) -> list[Finding]:
    """Lint an in-memory workflow document."""
    wf = Workflow(
        path="test.json",
        raw=document,
        name=document.get("name", ""),
        nodes=document.get("nodes", []),
        connections=document.get("connections", {}),
    )
    return run_workflow(wf, profile or default_profile())


def rule_ids(findings: Iterable[Finding]) -> set:
    return {finding.rule_id for finding in findings}


def find(findings: Iterable[Finding], rule_id: str) -> list[Finding]:
    return [finding for finding in findings if finding.rule_id == rule_id]


def assert_fires(findings: Iterable[Finding], rule_id: str) -> None:
    matched = find(findings, rule_id)
    assert matched, f"expected {rule_id} to fire, got {sorted(rule_ids(findings))}"


def assert_quiet(findings: Iterable[Finding], rule_id: str) -> None:
    matched = find(findings, rule_id)
    assert not matched, f"expected {rule_id} not to fire, got {[f.message for f in matched]}"


def copy_minimal() -> dict:
    return copy.deepcopy(minimal())
