"""Parameter rules: are a node's own settings internally consistent?

A node can be perfectly well-formed JSON and still be misconfigured. These
checks compare a node's parameters against each other rather than against a
schema, because n8n does not publish a schema for the parameters.
"""

from __future__ import annotations

from typing import Iterator

from ..model import Finding, Severity
from .base import RuleContext, rule

__all__ = ["check"]

#: A credential id that still looks like a template placeholder.
PLACEHOLDER_MARKERS = ("REPLACE", "REPLACE_ME", "CHANGE_ME", "YOUR_", "xxx", "XXX")


@rule("WF301", Severity.ERROR, "sendBody is set but specifyBody is not")
def check_send_body(ctx: RuleContext) -> Iterator[Finding]:
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        if node.get("type") != "n8n-nodes-base.httpRequest":
            continue
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        params = node.get("parameters") or {}
        if params.get("sendBody") and not params.get("specifyBody"):
            yield ctx.finding(
                "sendBody is set but specifyBody is missing",
                node=name,
                hint="n8n will not know what shape the body is and the request goes out empty.",
            )


@rule("WF302", Severity.ERROR, "specifyBody is json but jsonBody is missing")
def check_json_body(ctx: RuleContext) -> Iterator[Finding]:
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        if node.get("type") != "n8n-nodes-base.httpRequest":
            continue
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        params = node.get("parameters") or {}
        if params.get("specifyBody") == "json" and "jsonBody" not in params:
            yield ctx.finding(
                "specifyBody is 'json' but jsonBody is missing",
                node=name,
                hint="The request will be sent without a body.",
            )


@rule("WF303", Severity.WARNING, "POST request without a body")
def check_post_without_body(ctx: RuleContext) -> Iterator[Finding]:
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        if node.get("type") != "n8n-nodes-base.httpRequest":
            continue
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        params = node.get("parameters") or {}
        if params.get("method") == "POST" and not params.get("sendBody"):
            yield ctx.finding(
                "POST request with no body",
                node=name,
                hint="Sometimes correct, often a sign that sendBody was never switched on. Verify.",
            )


@rule("WF304", Severity.ERROR, "Node that needs credentials has none")
def check_missing_credentials(ctx: RuleContext) -> Iterator[Finding]:
    required = ctx.profile.credentialed_types
    if not required:
        return
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        if node.get("type") not in required:
            continue
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        credentials = node.get("credentials") or {}
        if not isinstance(credentials, dict) or not credentials:
            yield ctx.finding(
                f"node type '{node.get('type')}' carries no credential reference",
                node=name,
                hint="The node will fail the moment it runs. Pick the credential in n8n after import.",
            )


@rule("WF305", Severity.WARNING, "Credential reference is still a placeholder")
def check_placeholder_credentials(ctx: RuleContext) -> Iterator[Finding]:
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        credentials = node.get("credentials") or {}
        if not isinstance(credentials, dict):
            continue
        for kind, ref in credentials.items():
            if not isinstance(ref, dict):
                continue
            identifier = str(ref.get("id", ""))
            if not identifier:
                continue
            if any(marker in identifier for marker in PLACEHOLDER_MARKERS):
                yield ctx.finding(
                    f"credential '{kind}' is still a placeholder ('{identifier}')",
                    node=name,
                    hint="Expected before import. Select the real credential in n8n after importing.",
                )


@rule("WF306", Severity.ERROR, "Execute Command contains an expression")
def check_execute_command_expressions(ctx: RuleContext) -> Iterator[Finding]:
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        if node.get("type") != "n8n-nodes-base.executeCommand":
            continue
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        params = node.get("parameters") or {}
        command = params.get("command", "")
        if not isinstance(command, str):
            continue
        if "{{" in command or "}}" in command:
            yield ctx.finding(
                "Execute Command contains an expression",
                node=name,
                path="command",
                hint=(
                    "n8n parses {{ }} before the command runs, so the shell receives the expanded "
                    "text and your quoting can break. Pass the value through an environment "
                    "variable or a preceding Set node instead."
                ),
            )
