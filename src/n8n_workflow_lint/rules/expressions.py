"""Expression rules: do the ``{{ }}`` expressions actually work?

n8n expressions are JavaScript fragments embedded in strings. They fail in
ways that are invisible until runtime: unbalanced braces, a reference to a
node that was renamed, a bare ``$json`` that quietly resolves to undefined.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

from ..js import syntax
from ..model import Finding, Severity
from .base import RuleContext, rule

__all__ = ["extract_expressions"]

#: ``$('Node name')`` -- the n8n way of referencing another node's output.
NODE_REFERENCE = re.compile(r"\$\('([^']+)'\)")

#: A bare ``$json.field`` that is *not* preceded by a quote or a ``$(``.
BARE_JSON = re.compile(r"(?<![\w$'])\$json\.([A-Za-z_][A-Za-z0-9_]*)")


def extract_expressions(text: str) -> list[tuple[str, bool]]:
    """Pull every ``{{ ... }}`` expression out of ``text``.

    Returns ``(expression_body, closed)`` pairs. The second element is False
    when the braces never balanced.

    A regex cannot do this correctly: an expression body may contain nested
    braces, as in ``{{ $json.map(i => ({ id: i.id })) }}``. The scanner below
    tracks brace depth instead.
    """
    found: list[tuple[str, bool]] = []
    index = 0
    length = len(text)
    while index < length - 1:
        start = text.find("{{", index)
        if start < 0:
            break
        depth = 1
        cursor = start + 2
        while cursor < length - 1 and depth > 0:
            char = text[cursor]
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    break
            cursor += 1
        if depth != 0:
            found.append((text[start + 2 :], False))
            break
        found.append((text[start + 2 : cursor], True))
        index = cursor + 1
    return found


def _expression_candidates(ctx: RuleContext, node: dict) -> list[tuple[str, str]]:
    """Strings worth parsing as expressions, skipping source code and notes."""
    node_type = node.get("type")
    for path, value in ctx.workflow.iter_params(node):
        if node_type == "n8n-nodes-base.code" and path == "jsCode":
            continue  # JavaScript source, not an expression
        if node_type == "n8n-nodes-base.stickyNote":
            continue  # human-facing markdown
        yield path, value


@rule("WF201", Severity.ERROR, "Expression braces are unbalanced")
def check_brace_balance(ctx: RuleContext) -> Iterator[Finding]:
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        for path, value in ctx.workflow.iter_params(node):
            opens = value.count("{{")
            closes = value.count("}}")
            if opens != closes:
                yield ctx.finding(
                    f"unbalanced expression braces ({{ {opens}, }} {closes})",
                    node=name,
                    path=path,
                    hint="n8n leaves the text as-is when it cannot parse the expression, and the field arrives downstream as a literal string.",
                )


@rule("WF202", Severity.ERROR, "Expression references a node that does not exist")
def check_node_references(ctx: RuleContext) -> Iterator[Finding]:
    names = ctx.workflow.node_names()
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        for path, value in ctx.workflow.iter_params(node):
            for reference in NODE_REFERENCE.findall(value):
                if reference not in names:
                    yield ctx.finding(
                        f"expression references unknown node $('{reference}')",
                        node=name,
                        path=path,
                        hint="The referenced node was renamed or deleted. This expression evaluates to undefined at runtime.",
                    )


@rule("WF203", Severity.ERROR, "Expression braces are never closed")
def check_expression_closed(ctx: RuleContext) -> Iterator[Finding]:
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        for path, value in _expression_candidates(ctx, node):
            for _expression, closed in extract_expressions(value):
                if not closed:
                    yield ctx.finding(
                        "expression braces are never closed",
                        node=name,
                        path=path,
                        hint="The rest of the field is swallowed as expression text.",
                    )


@rule("WF204", Severity.ERROR, "Expression is empty")
def check_expression_not_empty(ctx: RuleContext) -> Iterator[Finding]:
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        for path, value in _expression_candidates(ctx, node):
            for expression, closed in extract_expressions(value):
                if closed and not expression.strip():
                    yield ctx.finding(
                        "expression is empty",
                        node=name,
                        path=path,
                        hint="'{{ }}' evaluates to an empty string and is almost always a leftover.",
                    )


@rule("WF205", Severity.ERROR, "Expression is not valid JavaScript")
def check_expression_syntax(ctx: RuleContext) -> Iterator[Finding]:
    if not syntax.node_available():
        yield ctx.finding(
            "expression syntax not checked: node is not installed",
            severity=Severity.WARNING,
            hint="n8n runs on Node, so installing Node lets this tool validate expressions for real. Not checked is not the same as correct.",
        )
        return
    for node in ctx.workflow.nodes:
        if not isinstance(node, dict):
            continue
        name = node.get("name") if isinstance(node.get("name"), str) else "?"
        for path, value in _expression_candidates(ctx, node):
            for expression, closed in extract_expressions(value):
                if not closed or not expression.strip():
                    continue
                result = syntax.check_syntax(f"({expression});")
                if result.unavailable:
                    continue
                if not result.ok:
                    yield ctx.finding(
                        f"expression is not valid JavaScript: {result.message}",
                        node=name,
                        path=path,
                        hint=f"expression: {expression[:160]}",
                    )


@rule("WF206", Severity.WARNING, "Bare $json downstream of an HTTP node")
def check_bare_json_after_http(ctx: RuleContext) -> Iterator[Finding]:
    """After an HTTP node, ``$json`` is the response body, not the old item.

    Reading a field that is not in the response body yields undefined with
    no error at all. This is the quietest failure mode in n8n, which is why
    it is worth a rule of its own.
    """
    names = ctx.workflow.node_names()
    http_downstream: dict[str, list[str]] = {}
    for connection in ctx.workflow.iter_connections():
        source, target = connection.source, connection.target
        if source not in names:
            continue
        if names[source].get("type") != "n8n-nodes-base.httpRequest":
            continue
        if target:
            http_downstream.setdefault(target, []).append(source)

    for target, sources in http_downstream.items():
        node = names.get(target)
        if node is None:
            continue
        for path, value in ctx.workflow.iter_params(node):
            if path == "jsCode":
                continue
            for match in BARE_JSON.finditer(value):
                field = match.group(1)
                yield ctx.finding(
                    f"bare $json.{field} downstream of HTTP node ({', '.join(sources)})",
                    node=target,
                    path=path,
                    hint=(
                        f"Here $json is the HTTP response body. If '{field}' is not a key of that "
                        f"body the value is undefined. Reference the upstream node by name instead: "
                        f"$('{'node name'}' )."
                    ),
                )
