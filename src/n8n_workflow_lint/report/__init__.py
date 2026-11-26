"""Turning findings into output a human, a script, or a CI system can read."""

from __future__ import annotations

import json
from typing import Any

from ..engine import LintResult
from ..model import Severity

__all__ = ["render_text", "render_json", "render", "FORMATS"]

_SEVERITY_MARK = {
    Severity.ERROR: "✖",
    Severity.WARNING: "⚠",
    Severity.INFO: "·",
}


def render_text(result: LintResult, show_all: bool = True) -> str:
    """Human-readable report."""
    lines: list[str] = []
    if result.missing_paths:
        for path in result.missing_paths:
            lines.append(f"✖ path not found: {path}")
        lines.append("")

    if not result.findings:
        lines.append(
            f"✔ {len(result.workflows)} workflow(s), {result.node_count} node(s) — no findings."
        )
        return "\n".join(lines)

    by_workflow: dict[str, list] = {}
    for finding in result.findings:
        by_workflow.setdefault(finding.workflow or "?", []).append(finding)

    for workflow in result.workflows:
        findings = by_workflow.get(workflow, [])
        if not findings and not show_all:
            continue
        lines.append(f"── {workflow} " + "─" * max(0, 58 - len(workflow)))
        if not findings:
            lines.append("   ✔ no findings")
            lines.append("")
            continue
        for finding in findings:
            mark = _SEVERITY_MARK[finding.severity]
            lines.append(f"   {mark} {finding.format()}")
        lines.append("")

    errors = len(result.errors)
    warnings = len(result.warnings)
    infos = len(result.infos)
    lines.append(
        f"{len(result.workflows)} workflow(s), {result.node_count} node(s) — "
        f"{errors} error(s), {warnings} warning(s), {infos} info"
    )
    return "\n".join(lines)


def render_json(result: LintResult) -> str:
    """Machine-readable report."""
    payload: dict[str, Any] = {
        "version": 1,
        "summary": {
            "workflows": len(result.workflows),
            "nodes": result.node_count,
            "errors": len(result.errors),
            "warnings": len(result.warnings),
            "infos": len(result.infos),
            "missing_paths": result.missing_paths,
        },
        "findings": [finding.to_dict() for finding in result.findings],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render(result: LintResult, output_format: str) -> str:
    """Dispatch to the requested formatter."""
    if output_format == "json":
        return render_json(result)
    if output_format == "sarif":
        from .sarif import render_sarif

        return render_sarif(result)
    return render_text(result)


FORMATS = ("text", "json", "sarif")
