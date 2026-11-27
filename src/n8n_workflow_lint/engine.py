"""Running the rule set over workflows.

The engine is deliberately forgiving: a rule that raises is reported as a
warning against that rule, and the remaining rules still run. A linter that
crashes on one bad workflow is worse than useless in CI.
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from .loader import Workflow, discover_workflows, load_workflow, looks_like_workflow
from .model import Finding, Severity
from .profiles import Profile, default_profile
from .rules.base import RuleSpec, rule_specs

__all__ = ["LintResult", "run_workflow", "lint_paths"]

#: The one rule that runs against a file that is not a workflow.
NOT_A_WORKFLOW_RULE = "WF008"


@dataclass
class LintResult:
    """Everything one lint run produced."""

    findings: list[Finding] = field(default_factory=list)
    workflows: list[str] = field(default_factory=list)
    node_count: int = 0
    missing_paths: list[str] = field(default_factory=list)

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity is Severity.ERROR]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.severity is Severity.WARNING]

    @property
    def infos(self) -> list[Finding]:
        return [f for f in self.findings if f.severity is Severity.INFO]

    def count_at_least(self, severity: Severity) -> int:
        return sum(1 for f in self.findings if f.severity.rank >= severity.rank)

    @property
    def ok(self) -> bool:
        return not self.errors


def run_workflow(
    workflow: Workflow,
    profile: Profile | None = None,
    specs: Sequence[RuleSpec] | None = None,
) -> list[Finding]:
    """Run every rule against one workflow."""
    profile = profile or default_profile()
    active = list(specs if specs is not None else rule_specs())
    findings: list[Finding] = []
    is_workflow = looks_like_workflow(workflow.raw)
    for spec in active:
        from .rules.base import RuleContext

        if not is_workflow and spec.rule_id != NOT_A_WORKFLOW_RULE:
            # Nothing to check on a file that is not a workflow. The one rule
            # that still runs is the one saying so.
            continue
        ctx = RuleContext(workflow=workflow, profile=profile, spec=spec)
        try:
            for finding in spec.func(ctx):
                findings.append(finding)
        except Exception as exc:  # a broken rule must not hide the others
            findings.append(
                Finding(
                    rule_id=spec.rule_id,
                    severity=Severity.WARNING,
                    message=f"rule crashed: {type(exc).__name__}: {exc}",
                    workflow=workflow.filename,
                    hint="This is a bug in the linter, not in your workflow.",
                )
            )
    return findings


def lint_paths(
    targets: Iterable[str],
    profile: Profile | None = None,
    specs: Sequence[RuleSpec] | None = None,
) -> LintResult:
    """Lint every workflow file under ``targets``."""
    result = LintResult()
    for path in discover_workflows(list(targets)):
        if not os.path.isfile(path):
            result.missing_paths.append(path)
            continue
        workflow, findings = load_workflow(path)
        if workflow is None:
            result.findings.extend(findings)
            result.workflows.append(os.path.basename(path))
            continue
        result.workflows.append(workflow.filename)
        result.node_count += len(workflow.nodes)
        result.findings.extend(run_workflow(workflow, profile, specs))
    return result
