"""Structural rules: is this a well-formed n8n workflow document?

These are the checks that catch the boring failures -- a missing key, a
duplicated id, a node type nobody has heard of. They run before anything
else and are cheap.
"""

from __future__ import annotations

from typing import Iterator

from ..loader import REQUIRED_NODE_FIELDS, REQUIRED_TOP_LEVEL, looks_like_workflow
from ..model import Finding, Severity
from .base import RuleContext, rule

__all__ = ["check"]


@rule("WF008", Severity.INFO, "File does not look like an n8n workflow")
def check_looks_like_workflow(ctx: RuleContext) -> Iterator[Finding]:
    """Say out loud that a JSON file was not a workflow.

    A directory of JSON usually holds more than workflows. Rather than
    staying silent about a file it did not check, the linter says so at
    info level: not checked is not the same as no problem.
    """
    if looks_like_workflow(ctx.workflow.raw):
        return
    yield ctx.finding(
        "file does not look like an n8n workflow",
        hint=(
            "It has no 'nodes' or 'connections' key, so there is nothing to check. "
            "If you expected a workflow here, the file is not one."
        ),
    )


@rule("WF001", Severity.ERROR, "Top-level field missing")
def check_top_level_fields(ctx: RuleContext) -> Iterator[Finding]:
    for key in REQUIRED_TOP_LEVEL:
        if key not in ctx.workflow.raw:
            yield ctx.finding(
                f"missing top-level key '{key}'",
                hint="n8n exports all four keys on every workflow. A missing one usually means the file was hand-edited or truncated.",
            )


@rule("WF002", Severity.ERROR, "nodes must be a non-empty array")
def check_nodes_array(ctx: RuleContext) -> Iterator[Finding]:
    nodes = ctx.workflow.raw.get("nodes")
    if not isinstance(nodes, list):
        yield ctx.finding(
            f"'nodes' must be an array, got {type(nodes).__name__}",
            hint="An empty workflow is valid JSON but n8n will not import it.",
        )
    elif not nodes:
        yield ctx.finding(
            "'nodes' is empty",
            hint="A workflow with no nodes does nothing. Did the export happen before you built anything?",
        )


@rule("WF003", Severity.ERROR, "Node missing a required field")
def check_node_fields(ctx: RuleContext) -> Iterator[Finding]:
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            yield ctx.finding(
                f"node entry is {type(node).__name__}, expected an object",
            )
            continue
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        for key in REQUIRED_NODE_FIELDS:
            if key not in node:
                yield ctx.finding(
                    f"node is missing field '{key}'",
                    node=name,
                    hint="n8n's import rejects nodes without these fields.",
                )


@rule("WF004", Severity.ERROR, "Duplicate node id")
def check_duplicate_ids(ctx: RuleContext) -> Iterator[Finding]:
    seen: dict[str, str] = {}
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        node_id = node.get("id")
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        if node_id in seen:
            yield ctx.finding(
                f"duplicate node id '{node_id}' (already used by '{seen[node_id]}')",
                node=name,
                hint="Node ids must be unique inside a workflow. n8n will silently drop one of them on import.",
            )
        else:
            seen[node_id] = name


@rule("WF005", Severity.ERROR, "Duplicate node name")
def check_duplicate_names(ctx: RuleContext) -> Iterator[Finding]:
    seen: dict[str, int] = {}
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        name = node.get("name")
        if not isinstance(name, str):
            continue
        seen[name] = seen.get(name, 0) + 1
    for name, count in seen.items():
        if count > 1:
            yield ctx.finding(
                f"node name '{name}' is used {count} times",
                node=name,
                hint="Expressions reference nodes by name ($('Node name')). Duplicates make the reference ambiguous.",
            )


@rule("WF006", Severity.ERROR, "Node type not in the profile allowlist")
def check_node_types(ctx: RuleContext) -> Iterator[Finding]:
    allowed = ctx.profile.allowed_types
    if ctx.profile.allow_unknown_types:
        return
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        node_type = node.get("type")
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        if not isinstance(node_type, str):
            continue
        if node_type in allowed:
            continue
        is_community = not node_type.startswith("n8n-nodes-base.")
        hint = (
            "Community nodes are third-party code that must be installed on every n8n instance "
            "that runs this workflow. Pin the node in your profile if that is intended."
            if is_community
            else "This n8n version does not ship that node. Check the node list in your n8n instance."
        )
        yield ctx.finding(
            f"node type '{node_type}' is not in the allowlist",
            node=name,
            hint=hint,
        )


@rule("WF007", Severity.ERROR, "typeVersion outside the supported range")
def check_type_version(ctx: RuleContext) -> Iterator[Finding]:
    allowed = ctx.profile.allowed_types
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        node_type = node.get("type")
        bounds = allowed.get(node_type) if isinstance(node_type, str) else None
        if not bounds:
            continue
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        version = node.get("typeVersion", 0)
        low, high = bounds
        if not isinstance(version, (int, float)) or isinstance(version, bool):
            yield ctx.finding(
                f"typeVersion must be a number, got {version!r}",
                node=name,
            )
            continue
        if not (low <= version <= high):
            yield ctx.finding(
                f"typeVersion {version} is outside the supported range [{low}, {high}]",
                node=name,
                hint="A node written for a newer n8n fails to load on an older instance, and vice versa.",
            )
