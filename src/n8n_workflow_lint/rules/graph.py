"""Graph rules: does the wiring hold together?

A workflow is a directed graph. Most of the runtime surprises in n8n come
from the graph rather than from any single node: a branch that never
converges, a Merge node whose input indices are wrong, a node that nothing
can reach.
"""

from __future__ import annotations

from typing import Iterator

from ..model import Finding, Severity
from .base import RuleContext, rule

__all__ = ["check"]


@rule("WF101", Severity.ERROR, "Connection source node does not exist")
def check_connection_sources(ctx: RuleContext) -> Iterator[Finding]:
    names = ctx.workflow.node_names()
    for source in (ctx.workflow.connections or {}):
        if source not in names:
            yield ctx.finding(
                f"connection originates from unknown node '{source}'",
                node=str(source),
                hint="A leftover connection entry points at a node that was deleted or renamed.",
            )


@rule("WF102", Severity.ERROR, "Connection target node does not exist")
def check_connection_targets(ctx: RuleContext) -> Iterator[Finding]:
    names = ctx.workflow.node_names()
    for connection in ctx.workflow.iter_connections():
        source, target = connection.source, connection.target
        if target is None:
            yield ctx.finding(
                f"connection from '{source}' has no target node",
                node=str(source),
            )
            continue
        if target not in names:
            yield ctx.finding(
                f"connection from '{source}' points at unknown node '{target}'",
                node=str(source),
                hint="The upstream node was renamed or deleted. n8n drops the edge on import and the branch silently stops.",
            )


@rule("WF103", Severity.ERROR, "Workflow has no trigger")
def check_has_trigger(ctx: RuleContext) -> Iterator[Finding]:
    triggers = ctx.profile.triggers
    found = [
        node.get("name")
        for node in ctx.workflow.nodes
        if isinstance(node, dict) and node.get("type") in triggers
    ]
    if not found:
        yield ctx.finding(
            "workflow has no trigger node",
            hint=(
                "Add one of: " + ", ".join(sorted(triggers)[:6]) + " ... "
                "A workflow without a trigger never runs."
            ),
        )


@rule("WF104", Severity.ERROR, "Node unreachable from any trigger")
def check_reachability(ctx: RuleContext) -> Iterator[Finding]:
    names = ctx.workflow.node_names()
    outgoing = ctx.workflow.outgoing()
    triggers = ctx.profile.triggers
    starts = [
        node.get("name")
        for node in ctx.workflow.nodes
        if isinstance(node, dict) and node.get("type") in triggers
    ]
    if not starts:
        return  # WF103 already reports the missing trigger

    seen: set[str] = set()
    stack = [name for name in starts if isinstance(name, str)]
    while stack:
        current = stack.pop()
        if current in seen:
            continue
        seen.add(current)
        for nxt in outgoing.get(current, []):
            if nxt not in seen:
                stack.append(nxt)

    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        name = node.get("name")
        node_type = node.get("type")
        if not isinstance(name, str) or node_type in triggers:
            continue
        if node_type == "n8n-nodes-base.stickyNote":
            continue  # notes are documentation, not execution
        if name not in names:
            continue
        if name not in seen:
            yield ctx.finding(
                "node is not reachable from any trigger",
                node=name,
                hint="It will never execute. Either wire it up or delete it.",
            )


@rule("WF105", Severity.WARNING, "Several branches merge without a Merge node")
def check_merge_required(ctx: RuleContext) -> Iterator[Finding]:
    names = ctx.workflow.node_names()
    for target, sources in ctx.workflow.incoming().items():
        node = names.get(target)
        if node is None:
            continue
        if node.get("type") == "n8n-nodes-base.merge":
            continue
        if len(sources) >= 2:
            yield ctx.finding(
                f"{len(sources)} incoming edges but no Merge node upstream",
                node=target,
                hint=(
                    "n8n executes a node once per incoming edge, so this runs "
                    f"{len(sources)} times and each run sees only one branch. "
                    "Route the branches through a Merge node first."
                ),
            )


@rule("WF106", Severity.ERROR, "Merge node input indices are wrong")
def check_merge_indices(ctx: RuleContext) -> Iterator[Finding]:
    names = ctx.workflow.node_names()
    merge_inputs: dict[str, list[int]] = {}
    for connection in ctx.workflow.iter_connections():
        target = connection.target
        if target in names and names[target].get("type") == "n8n-nodes-base.merge":
            merge_inputs.setdefault(target, []).append(connection.index)

    for target, indices in merge_inputs.items():
        node = names[target]
        params = node.get("parameters") or {}
        wanted = params.get("numberInputs")
        expected_count = wanted if isinstance(wanted, int) else len(indices)
        expected = list(range(expected_count))
        if sorted(indices) != expected:
            yield ctx.finding(
                f"Merge input indices are {sorted(indices)}, expected {expected}",
                node=target,
                hint="Merge inputs must be numbered 0..n-1 with no gaps and no duplicates.",
            )


@rule("WF107", Severity.ERROR, "Duplicate webhook path")
def check_webhook_paths(ctx: RuleContext) -> Iterator[Finding]:
    paths: dict[str, list[str]] = {}
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        if node.get("type") != "n8n-nodes-base.webhook":
            continue
        path = (node.get("parameters") or {}).get("path")
        if isinstance(path, str) and path:
            paths.setdefault(path, []).append(
                node.get("name") if isinstance(node.get("name"), str) else "?"
            )
    for path, owners in paths.items():
        if len(owners) > 1:
            yield ctx.finding(
                f"webhook path '{path}' is used by {len(owners)} nodes: {', '.join(owners)}",
                hint="Only one webhook can answer a given path. The others will never be called.",
            )
