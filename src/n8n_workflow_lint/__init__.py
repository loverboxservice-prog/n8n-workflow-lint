"""n8n-workflow-lint -- static analysis and behavioural verification for n8n.

Two halves, one tool:

*Static analysis* reads a workflow JSON and reports what will go wrong:
broken structure, unreachable nodes, expressions that reference nodes which
no longer exist, template placeholders nobody substituted.

*Behavioural verification* goes further. A Code node is a function, so it
can be run: give it input, assert on the output. That catches the class of
bug that no amount of static analysis will ever find, because the code is
perfectly valid -- it just does the wrong thing.

    >>> from n8n_workflow_lint import lint_paths
    >>> result = lint_paths(["workflows/"])
    >>> result.ok
    True
"""

from __future__ import annotations

__version__ = "0.1.0"

from .behavior import run_code_node
from .engine import LintResult, lint_paths, run_workflow
from .loader import Workflow, load_workflow
from .model import Finding, Severity
from .profiles import Profile, load_profile

__all__ = [
    "__version__",
    "Finding",
    "Severity",
    "Workflow",
    "Profile",
    "LintResult",
    "lint_paths",
    "run_workflow",
    "load_workflow",
    "load_profile",
    "run_code_node",
]
