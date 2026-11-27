"""Rule protocol and registry.

A rule is a generator function that receives a :class:`RuleContext` and yields
:class:`~n8n_workflow_lint.model.Finding` objects. Registering it with
:func:`rule` captures the stable id, the default severity and a title.

Stable ids matter: they are what CI baselines and ``--disable`` flags
reference. Message wording can change; ids do not.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Callable

from ..loader import Workflow
from ..model import Finding, Severity
from ..profiles import Profile

__all__ = ["RuleContext", "RuleSpec", "REGISTRY", "rule", "rule_specs"]


@dataclass(frozen=True)
class RuleSpec:
    """Metadata for one registered rule."""

    rule_id: str
    severity: Severity
    title: str
    func: Callable[[RuleContext], Iterator[Finding]]


#: Every registered rule, in registration order.
REGISTRY: list[RuleSpec] = []


@dataclass
class RuleContext:
    """What a rule gets to look at."""

    workflow: Workflow
    profile: Profile
    spec: RuleSpec

    def finding(
        self,
        message: str,
        node: str | None = None,
        path: str | None = None,
        hint: str | None = None,
        severity: Severity | None = None,
    ) -> Finding:
        """Build a finding tagged with this rule's id and workflow."""
        return Finding(
            rule_id=self.spec.rule_id,
            severity=severity or self.spec.severity,
            message=message,
            node=node,
            path=path,
            hint=hint,
            workflow=self.workflow.filename,
        )


def rule(rule_id: str, severity: Severity, title: str):
    """Decorator registering a rule function.

    Usage::

        @rule("WF001", Severity.ERROR, "Top-level field missing")
        def check_top_level(ctx):
            ...
    """

    def decorator(func):
        REGISTRY.append(RuleSpec(rule_id, severity, title, func))
        return func

    return decorator


def rule_specs() -> list[RuleSpec]:
    """Registered rules, sorted by id."""
    return sorted(REGISTRY, key=lambda spec: spec.rule_id)
