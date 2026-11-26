"""SARIF output.

SARIF is the format GitHub Code Scanning understands. Emitting it means
this linter's findings show up as annotations on the exact lines of the
workflow file in a pull request -- the same way a compiler's warnings do.

That is worth more than a green tick: it puts the finding where the person
changing the workflow will actually see it.
"""

from __future__ import annotations

import json
from typing import Any

from ..engine import LintResult
from ..model import Severity
from ..rules.base import rule_specs

__all__ = ["render_sarif"]

SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"

#: Where the tool lives. Change this if the repository moves.
INFORMATION_URI = "https://github.com/loverboxservice-prog/n8n-workflow-lint"

_LEVEL = {
    Severity.ERROR: "error",
    Severity.WARNING: "warning",
    Severity.INFO: "note",
}


def _rule_descriptors() -> list[dict[str, Any]]:
    descriptors = []
    for spec in rule_specs():
        descriptors.append(
            {
                "id": spec.rule_id,
                "name": spec.title,
                "shortDescription": {"text": spec.title},
                "defaultConfiguration": {"level": _LEVEL[spec.severity]},
                "properties": {"tags": ["n8n", "workflow"]},
            }
        )
    return descriptors


def render_sarif(result: LintResult, tool_name: str = "n8n-workflow-lint") -> str:
    """Render the findings as a SARIF 2.1.0 document."""
    from .. import __version__

    results = []
    for finding in result.findings:
        uri = finding.workflow or "workflow.json"
        results.append(
            {
                "ruleId": finding.rule_id,
                "level": _LEVEL[finding.severity],
                "message": {"text": finding.message},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": uri},
                            "region": {"startLine": 1},
                        },
                        "logicalLocations": [
                            {
                                "name": finding.node or "",
                                "kind": "node",
                                "fullyQualifiedName": finding.node or uri,
                            }
                        ],
                    }
                ],
                "properties": {
                    "path": finding.path or "",
                    "hint": finding.hint or "",
                },
            }
        )

    document = {
        "$schema": SCHEMA,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": tool_name,
                        "version": __version__,
                        "semanticVersion": __version__,
                        "informationUri": INFORMATION_URI,
                        "rules": _rule_descriptors(),
                    }
                },
                "results": results,
            }
        ],
    }
    return json.dumps(document, ensure_ascii=False, indent=2)
