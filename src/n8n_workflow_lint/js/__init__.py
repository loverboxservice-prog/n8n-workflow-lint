"""Talking to Node.

n8n is a Node application, so checking JavaScript means using the Node
runtime that n8n itself already depends on.
"""

from __future__ import annotations

from .syntax import (
    BehaviourResult,
    SandboxResult,
    SyntaxResult,
    check_syntax,
    node_available,
    node_version,
    run_behaviour,
    run_sandbox,
)

__all__ = [
    "BehaviourResult",
    "SandboxResult",
    "SyntaxResult",
    "check_syntax",
    "node_available",
    "node_version",
    "run_behaviour",
    "run_sandbox",
]
