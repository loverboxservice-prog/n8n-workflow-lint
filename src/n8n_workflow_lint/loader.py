"""Reading n8n workflow JSON off disk and exposing it as a queryable object.

n8n exports a workflow as a single JSON document::

    {"name": "...", "nodes": [...], "connections": {...}, "settings": {...}}

This module turns that document into a :class:`Workflow` with the accessors
the rules need, and keeps the raw payload around so rules can inspect
anything they want.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Iterator, NamedTuple

from .model import Finding, Severity

__all__ = [
    "Workflow",
    "Connection",
    "iter_strings",
    "load_workflow",
    "discover_workflows",
    "looks_like_workflow",
    "REQUIRED_TOP_LEVEL",
    "REQUIRED_NODE_FIELDS",
    "SKIP_DIRS",
]

#: Top-level keys n8n writes on every workflow export.
REQUIRED_TOP_LEVEL = ("name", "nodes", "connections", "settings")

#: Keys every node object carries.
REQUIRED_NODE_FIELDS = ("id", "name", "type", "typeVersion", "position", "parameters")

#: Directories that are never worth walking when discovering workflow files.
SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".tox",
    ".venv",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "__pycache__",
    "node_modules",
    "venv",
}


class Connection(NamedTuple):
    """One edge in the workflow graph.

    n8n writes two different indices and confusing them is a real bug:

    * ``branch`` -- position of the branch inside a connection type. A Switch
      node has several, one per output.
    * ``index``  -- the ``index`` field on the link itself. For a Merge node
      this is *which input slot* the edge lands in, and Merge requires the
      set to be exactly ``0..n-1``.
    """

    source: str
    target: str | None
    branch: int
    index: int
    ctype: str


@dataclass
class Workflow:
    """One workflow document plus the indexes the rules query."""

    path: str
    raw: dict[str, Any]
    name: str = ""
    nodes: list[dict[str, Any]] = field(default_factory=list)
    connections: dict[str, Any] = field(default_factory=dict)

    @property
    def filename(self) -> str:
        return os.path.basename(self.path)

    def node_names(self) -> dict[str, dict[str, Any]]:
        """Map node name -> node. First occurrence wins."""
        out: dict[str, dict[str, Any]] = {}
        for node in self.nodes:
            nm = node.get("name")
            if isinstance(nm, str):
                out.setdefault(nm, node)
        return out

    def iter_connections(self) -> Iterator[Connection]:
        """Yield every edge in the workflow graph.

        n8n nests connections three deep: source -> connection type -> list of
        branches -> list of links.
        """
        for src, types in (self.connections or {}).items():
            if not isinstance(types, dict):
                continue
            for ctype, branches in types.items():
                if not isinstance(branches, list):
                    continue
                for branch_index, branch in enumerate(branches):
                    if not isinstance(branch, list):
                        continue
                    for link in branch:
                        if not isinstance(link, dict):
                            continue
                        raw_index = link.get("index", 0)
                        link_index = raw_index if isinstance(raw_index, int) else 0
                        yield Connection(
                            source=src,
                            target=link.get("node"),
                            branch=branch_index,
                            index=link_index,
                            ctype=ctype,
                        )

    def incoming(self) -> dict[str, list[Connection]]:
        """Target node name -> the edges that land on it."""
        incoming: dict[str, list[Connection]] = {}
        for connection in self.iter_connections():
            incoming.setdefault(connection.target, []).append(connection)
        return incoming

    def outgoing(self) -> dict[str, list[str]]:
        """Source node name -> list of target node names."""
        out: dict[str, list[str]] = {}
        for connection in self.iter_connections():
            out.setdefault(connection.source, []).append(connection.target)
        return out

    def iter_params(self, node: dict[str, Any]) -> Iterator[tuple[str, str]]:
        """Yield ``(dotted_path, value)`` for every string inside ``parameters``."""
        yield from iter_strings(node.get("parameters") or {})

    def triggers(self) -> list[str]:
        return [n.get("name") for n in self.nodes if n.get("type") in _TRIGGER_TYPES]


# Node types that can start a workflow. Kept as a module-level fallback so
# ``Workflow`` stays usable even when no profile is loaded.
_TRIGGER_TYPES = {
    "n8n-nodes-base.scheduleTrigger",
    "n8n-nodes-base.webhook",
    "n8n-nodes-base.manualTrigger",
    "n8n-nodes-base.executionTrigger",
    "n8n-nodes-base.cron",
    "n8n-nodes-base.formTrigger",
    "n8n-nodes-base.emailReadImap",
}


def iter_strings(obj: Any, path: str = "") -> Iterator[tuple[str, str]]:
    """Walk a nested structure and yield every string with its dotted path.

    Path convention: ``url`` for a top-level dict key, ``items[0]`` for a
    list index. The path never has a leading dot.
    """
    if isinstance(obj, dict):
        for key, value in obj.items():
            child = f"{path}.{key}" if path else str(key)
            yield from iter_strings(value, child)
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            yield from iter_strings(value, f"{path}[{i}]")
    elif isinstance(obj, str):
        yield path, obj


def load_workflow(path: str) -> tuple[Workflow | None, list[Finding]]:
    """Load one workflow file.

    Returns ``(workflow, findings)``. A workflow that cannot even be parsed
    comes back as ``None`` with a single ``WF000`` finding -- the linter
    reports parse failures instead of crashing.
    """
    filename = os.path.basename(path)
    try:
        with open(path, encoding="utf-8") as handle:
            raw = json.load(handle)
    except json.JSONDecodeError as exc:
        return None, [
            Finding(
                rule_id="WF000",
                severity=Severity.ERROR,
                message=f"JSON parse failed: {exc}",
                workflow=filename,
                hint="This file is not valid JSON, so n8n cannot import it either.",
            )
        ]
    except OSError as exc:
        return None, [
            Finding(
                rule_id="WF000",
                severity=Severity.ERROR,
                message=f"Cannot read file: {exc}",
                workflow=filename,
            )
        ]

    if not isinstance(raw, dict):
        return None, [
            Finding(
                rule_id="WF000",
                severity=Severity.ERROR,
                message=f"Top level must be a JSON object, got {type(raw).__name__}",
                workflow=filename,
            )
        ]

    nodes = raw.get("nodes")
    connections = raw.get("connections")
    workflow = Workflow(
        path=path,
        raw=raw,
        name=raw.get("name") if isinstance(raw.get("name"), str) else "",
        nodes=nodes if isinstance(nodes, list) else [],
        connections=connections if isinstance(connections, dict) else {},
    )
    return workflow, []


def looks_like_workflow(raw: Any) -> bool:
    """Does this parsed JSON document look like an n8n workflow export?

    A directory of JSON files usually holds more than workflows: profiles,
    package manifests, fixture data. Linting those as workflows produces
    noise, so the linter needs a cheap way to tell them apart.

    The test is deliberately loose: a document counts as a workflow if it
    carries a ``nodes`` or a ``connections`` key. It does not require all
    four top-level keys, because a workflow that is *missing* ``settings``
    is exactly the kind of broken file worth reporting.
    """
    if not isinstance(raw, dict):
        return False
    return "nodes" in raw or "connections" in raw


def discover_workflows(targets: list[str]) -> list[str]:
    """Expand CLI targets into a sorted list of workflow JSON files.

    A target may be a file or a directory. Directories are walked
    recursively for ``*.json``; hidden directories and the usual vendor
    directories in :data:`SKIP_DIRS` are skipped, because ``node_modules``
    and ``.git`` are never where somebody keeps their workflows.
    """
    found: list[str] = []
    for target in targets:
        if os.path.isdir(target):
            for dirpath, dirnames, filenames in os.walk(target):
                dirnames[:] = sorted(
                    name
                    for name in dirnames
                    if name not in SKIP_DIRS and not name.startswith(".")
                )
                for entry in sorted(filenames):
                    if entry.endswith(".json"):
                        found.append(os.path.join(dirpath, entry))
        else:
            found.append(target)
    seen: set[str] = set()
    unique: list[str] = []
    for item in found:
        key = os.path.abspath(item)
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique
