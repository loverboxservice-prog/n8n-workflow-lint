"""Placeholder rules: did every template slot get filled in?

Workflows are often generated from a template: a node has ``__API_URL__`` or
``__UTIL__`` where a value should be. If the substitution step is skipped,
the JSON is still valid and the workflow still imports. It only fails later,
at runtime, with a message that points at the symptom rather than the cause.

The pattern ``__UPPER_SNAKE__`` is distinctive enough to scan for without
false positives on ordinary prose.
"""

from __future__ import annotations

import re
from typing import Iterator

from ..model import Finding, Severity
from .base import RuleContext, rule

__all__ = ["check"]

#: ``__SOMETHING__`` -- two or more underscores, then caps/digits/underscores.
PLACEHOLDER = re.compile(r"__[A-Z][A-Z0-9_]*__")


@rule("WF501", Severity.ERROR, "Unreplaced template placeholder")
def check_placeholders(ctx: RuleContext) -> Iterator[Finding]:
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        for path, value in ctx.workflow.iter_params(node):
            for token in PLACEHOLDER.findall(value):
                yield ctx.finding(
                    f"placeholder {token} was never substituted",
                    node=name,
                    path=path,
                    hint=(
                        "At runtime this is an undefined identifier, so the node throws "
                        "ReferenceError instead of doing its job."
                    ),
                )
