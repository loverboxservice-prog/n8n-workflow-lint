"""Code node rules: does the embedded JavaScript hold up?

Two different kinds of check live here.

*Shape* checks look at the source: is it empty, does it return, is it
suspiciously short. These catch truncated code -- the failure mode where a
node's logic was pruned down to nothing but the node still looks fine in
the editor.

*Behaviour* checks actually run it. ``node --check`` only proves the syntax
parses. A placeholder identifier is valid JavaScript and throws
ReferenceError the moment the workflow executes, so the code is executed in
a sandbox and the result is inspected.
"""

from __future__ import annotations

from typing import Iterator

from ..js import syntax
from ..model import Finding, Severity
from .base import RuleContext, rule

__all__ = ["check"]

#: Identifiers that look like an unreplaced template slot.
_PLACEHOLDER = r"__[A-Z][A-Z0-9_]*__"


@rule("WF401", Severity.ERROR, "Code node has no source")
def check_code_not_empty(ctx: RuleContext) -> Iterator[Finding]:
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        if node.get("type") != "n8n-nodes-base.code":
            continue
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        code = (node.get("parameters") or {}).get("jsCode", "")
        if not isinstance(code, str) or not code.strip():
            yield ctx.finding(
                "Code node has no source",
                node=name,
                path="jsCode",
                hint="The node will pass an empty item downstream.",
            )


@rule("WF402", Severity.ERROR, "Code node never returns")
def check_code_returns(ctx: RuleContext) -> Iterator[Finding]:
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        if node.get("type") != "n8n-nodes-base.code":
            continue
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        code = (node.get("parameters") or {}).get("jsCode", "")
        if not isinstance(code, str) or not code.strip():
            continue
        if "return" not in code:
            yield ctx.finding(
                "Code node contains no return statement",
                node=name,
                path="jsCode",
                hint="n8n expects the node to hand an item to the next node. Without a return the branch dies here.",
            )


@rule("WF403", Severity.ERROR, "Code node source is suspiciously short")
def check_code_length(ctx: RuleContext) -> Iterator[Finding]:
    minimum = ctx.profile.min_code_bytes
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        if node.get("type") != "n8n-nodes-base.code":
            continue
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        code = (node.get("parameters") or {}).get("jsCode", "")
        if not isinstance(code, str):
            continue
        stripped = code.strip()
        if stripped and len(stripped) < minimum:
            yield ctx.finding(
                f"Code node source is only {len(stripped)} bytes (profile minimum is {minimum})",
                node=name,
                path="jsCode",
                hint=(
                    "Very short Code nodes are usually the result of logic being pruned away. "
                    "Lower 'min_code_bytes' in your profile if short nodes are intentional."
                ),
            )


@rule("WF404", Severity.ERROR, "Code node JavaScript has a syntax error")
def check_code_syntax(ctx: RuleContext) -> Iterator[Finding]:
    if not syntax.node_available():
        yield ctx.finding(
            "Code node JavaScript was not checked: node is not installed",
            severity=Severity.WARNING,
            hint="n8n runs on Node. Installing Node lets this tool parse and execute the code for real.",
        )
        return
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        if node.get("type") != "n8n-nodes-base.code":
            continue
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        code = (node.get("parameters") or {}).get("jsCode", "")
        if not isinstance(code, str) or not code.strip():
            continue
        result = syntax.check_syntax(code)
        if result.unavailable:
            continue
        if not result.ok:
            yield ctx.finding(
                f"JavaScript syntax error: {result.message}",
                node=name,
                path="jsCode",
            )


@rule("WF405", Severity.ERROR, "Code node references something that does not exist")
def check_code_runtime(ctx: RuleContext) -> Iterator[Finding]:
    """Execute the Code node in a sandbox and report ReferenceError.

    This is the check that a syntax-only linter cannot do. ``__UTIL__`` is
    valid JavaScript; it only fails once the workflow runs.
    """
    if not syntax.node_available():
        yield ctx.finding(
            "Code node runtime was not checked: node is not installed",
            severity=Severity.WARNING,
            hint="Not checked is not the same as correct. Install Node to enable the runtime check.",
        )
        return

    checked: set[str] = set()
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        if node.get("type") != "n8n-nodes-base.code":
            continue
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        code = (node.get("parameters") or {}).get("jsCode", "")
        if not isinstance(code, str) or not code.strip():
            continue
        if code in checked:
            continue
        checked.add(code)
        result = syntax.run_sandbox(code)
        if result.status == "reference_error":
            yield ctx.finding(
                f"undefined identifier at runtime: {result.message}",
                node=name,
                path="jsCode",
                hint=(
                    "The code parses but references something that does not exist. A template "
                    "placeholder that was never substituted is the usual cause."
                ),
            )


@rule("WF406", Severity.WARNING, "Code node threw while running")
def check_code_runtime_other(ctx: RuleContext) -> Iterator[Finding]:
    if not syntax.node_available():
        return
    checked: set[str] = set()
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        if node.get("type") != "n8n-nodes-base.code":
            continue
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        code = (node.get("parameters") or {}).get("jsCode", "")
        if not isinstance(code, str) or not code.strip():
            continue
        if code in checked:
            continue
        checked.add(code)
        result = syntax.run_sandbox(code)
        if result.status == "runtime_error":
            yield ctx.finding(
                f"Code node threw while running: {result.message}",
                node=name,
                path="jsCode",
                hint="This may be the sandbox's incomplete data rather than a real defect. Reproduce it in n8n before acting on it.",
            )
