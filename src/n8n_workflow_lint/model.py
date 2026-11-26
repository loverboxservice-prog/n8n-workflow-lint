"""Core data model.

Everything the linter reports is a :class:`Finding`: a stable rule id, a
severity, a human-readable message, and enough location information to point
at the exact parameter that broke.

Rule ids are stable on purpose. They are the contract between this tool and
CI systems -- you can silence a rule by id, or track it in a baseline file,
without the message wording ever changing under you.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

__all__ = ["Severity", "Finding"]


class Severity(str, Enum):
    """How bad a finding is. Ordered by :attr:`rank`."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"

    @property
    def rank(self) -> int:
        return _RANK[self.value]


_RANK = {"error": 3, "warning": 2, "info": 1}


@dataclass(frozen=True)
class Finding:
    """One problem found in one workflow."""

    rule_id: str
    severity: Severity
    message: str
    node: str | None = None
    path: str | None = None
    hint: str | None = None
    workflow: str | None = None

    @property
    def location(self) -> str:
        where = self.node or "-"
        if self.path:
            where = f"{where}  {self.path}"
        return where

    def format(self) -> str:
        out = f"[{self.rule_id}] {self.severity.value.upper():<7} {self.location} :: {self.message}"
        if self.hint:
            out += f"\n         → {self.hint}"
        return out

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "severity": self.severity.value,
            "message": self.message,
            "node": self.node,
            "path": self.path,
            "hint": self.hint,
            "workflow": self.workflow,
        }
