"""Graph rules: does the wiring hold together?

A workflow is a directed graph. Most of the runtime surprises in n8n come
from the graph rather than from any single node: a branch that never
converges, a Merge node whose input indices are wrong, a node that nothing
can reach.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator

from ..model import Finding, Severity
from .base import RuleContext, rule

#: Upper bound on graph walks, so a pathological workflow cannot make the
#: linter spin.
_WALK_LIMIT = 20000


def _is_exclusive_branching(node: dict | None) -> bool:
    """Does this node fire at most one of its outputs?

    An IF node always takes exactly one of its two outputs, so branches that
    leave different outputs of one IF never both run.

    A Switch node is different. By default it runs *every* rule that matches
    (``mode: allMatching``), so several of its outputs can fire in the same
    execution -- and branches leaving them are genuinely parallel. Only a
    Switch set to ``firstMatch`` picks exactly one.
    """
    if not isinstance(node, dict):
        return False
    node_type = node.get("type")
    if node_type == "n8n-nodes-base.if":
        return True
    if node_type == "n8n-nodes-base.switch":
        return (node.get("parameters") or {}).get("mode") == "firstMatch"
    return False


def _main_edges(ctx: RuleContext) -> list:
    """Only the data-flow edges.

    n8n also records edges of other kinds -- ``ai_languageModel``,
    ``ai_tool``, ``ai_memory`` and friends. Those attach a helper node to
    the node that consumes it; they are not branches of the data flow and
    counting them as branches produces false positives.
    """
    return [c for c in ctx.workflow.iter_connections() if c.ctype == "main"]


def _reachable(start: str, outgoing: dict) -> set[str]:
    """Every node reachable from ``start`` by following data-flow edges."""
    seen = {start}
    stack = [start]
    steps = 0
    while stack and steps < _WALK_LIMIT:
        steps += 1
        current = stack.pop()
        for connection in outgoing.get(current, ()):
            target = connection.target
            if target not in seen:
                seen.add(target)
                stack.append(target)
    return seen


def _ancestor_outputs(start: str, incoming: dict) -> dict[str, set[int]]:
    """Map each upstream node to the output indices used to leave it.

    Walking backwards from ``start``: every edge ``P -> current`` tells us
    that ``P`` is an ancestor and that the path leaves ``P`` through output
    ``connection.branch``.
    """
    result: dict[str, set[int]] = defaultdict(set)
    visited = {start}
    stack = [start]
    steps = 0
    while stack and steps < _WALK_LIMIT:
        steps += 1
        current = stack.pop()
        for connection in incoming.get(current, ()):
            source = connection.source
            if source == current or source in visited:
                continue
            visited.add(source)
            result[source].add(connection.branch)
            stack.append(source)
    return result


def _mutually_exclusive(branches: list, incoming: dict, names: dict) -> bool:
    """Do these branches leave different outputs of one IF/Switch?

    Two branches that diverge at a branching node never both fire, so the
    node they join runs once, not twice. That is not a missing Merge.
    """
    for i in range(len(branches)):
        for j in range(i + 1, len(branches)):
            first, second = branches[i], branches[j]
            ancestors_first = _ancestor_outputs(first.source, incoming)
            ancestors_second = _ancestor_outputs(second.source, incoming)

            # A branch's own source can be the branching node, in which case
            # the edge into the target carries the output index.
            if _is_exclusive_branching(names.get(first.source)):
                ancestors_first.setdefault(first.source, set()).add(first.branch)
            if _is_exclusive_branching(names.get(second.source)):
                ancestors_second.setdefault(second.source, set()).add(second.branch)

            for ancestor in set(ancestors_first) & set(ancestors_second):
                if not _is_exclusive_branching(names.get(ancestor)):
                    continue
                outputs_first = ancestors_first[ancestor]
                outputs_second = ancestors_second[ancestor]
                if outputs_first and outputs_second and not (outputs_first & outputs_second):
                    return True
    return False


@rule("WF101", Severity.ERROR, "Connection source node does not exist")
def check_connection_sources(ctx: RuleContext) -> Iterator[Finding]:
    names = ctx.workflow.node_names()
    for source in ctx.workflow.connections or {}:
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
    triggers = ctx.profile.triggers
    starts = [
        node.get("name")
        for node in ctx.workflow.nodes
        if isinstance(node, dict) and node.get("type") in triggers
    ]
    if not starts:
        return  # WF103 already reports the missing trigger

    # Data flow is what carries a node's execution. Attachment edges are not
    # data flow, but they do mean both nodes run together: a language model
    # wired into an agent with an ``ai_languageModel`` edge executes when the
    # agent executes, even though no data reaches it.
    data_out: dict[str, list[str]] = defaultdict(list)
    attached: dict[str, set[str]] = defaultdict(set)
    for connection in ctx.workflow.iter_connections():
        target = connection.target
        if target is None:
            continue
        if connection.ctype == "main":
            data_out[connection.source].append(target)
        else:
            attached[connection.source].add(target)
            attached[connection.target].add(connection.source)

    seen: set[str] = set()
    stack = [name for name in starts if isinstance(name, str)]
    while stack:
        current = stack.pop()
        if current in seen:
            continue
        seen.add(current)
        stack.extend(data_out.get(current, ()))
        stack.extend(attached.get(current, ()))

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
    edges = _main_edges(ctx)
    incoming: dict[str, list] = defaultdict(list)
    outgoing: dict[str, list] = defaultdict(list)
    for connection in edges:
        incoming[connection.target].append(connection)
        outgoing[connection.source].append(connection)

    for target, sources in incoming.items():
        node = names.get(target)
        if node is None:
            continue
        if node.get("type") == "n8n-nodes-base.merge":
            continue

        # A source that sits downstream of the target closes a retry loop
        # rather than adding a branch: the target is polled until it is
        # ready, and it is meant to run again on each pass.
        downstream = _reachable(target, outgoing)
        branches = [c for c in sources if c.source not in downstream]
        if len(branches) < 2:
            continue

        # Branches that leave different outputs of one IF/Switch are
        # mutually exclusive. n8n runs the branch it took, so the node they
        # join executes once and sees one branch -- which is fine.
        if _mutually_exclusive(branches, incoming, names):
            continue

        yield ctx.finding(
            f"{len(branches)} incoming edges but no Merge node upstream",
            node=target,
            hint=(
                "n8n executes a node once per incoming edge, so this runs "
                f"{len(branches)} times and each run sees only one branch. "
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
