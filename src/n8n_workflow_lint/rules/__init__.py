"""Rule registry.

Importing this package registers every built-in rule. Rule modules are kept
apart by topic so a new rule lands in the file that matches it.
"""

from __future__ import annotations

from . import code_node, expressions, graph, parameters, placeholders, structure
from .base import REGISTRY, RuleContext, RuleSpec, rule, rule_specs

__all__ = [
    "REGISTRY",
    "RuleContext",
    "RuleSpec",
    "rule",
    "rule_specs",
    "structure",
    "graph",
    "expressions",
    "parameters",
    "code_node",
    "placeholders",
]
