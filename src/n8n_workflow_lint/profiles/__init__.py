"""Profiles: the configurable half of the rule set.

Some things the linter checks are policy, not fact. Which node types are
allowed depends on whether you permit community nodes. Which typeVersion is
"safe" depends on the n8n version you deploy against. Whether a Code node
needs a credential depends on the node.

A profile holds that policy as data, so the rules stay generic and you can
tighten or relax them per project without touching code.

The shipped ``base`` profile covers n8n's built-in nodes only, which is the
safe default: community nodes are third-party code that has to be installed
on every n8n instance that runs the workflow.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any

__all__ = ["Profile", "load_profile", "default_profile", "PROFILE_DIR"]

PROFILE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)))

#: Keys a profile file may set. Anything else is preserved verbatim under
#: :attr:`Profile.extra` so custom rules can read their own settings.
KNOWN_KEYS = frozenset(
    {
        "name",
        "allowed_types",
        "triggers",
        "credentialed_types",
        "min_code_bytes",
        "allow_unknown_types",
    }
)


@dataclass
class Profile:
    """Policy the rules consult."""

    name: str = "base"
    #: node type -> (min_typeVersion, max_typeVersion)
    allowed_types: dict[str, tuple[int, int]] = field(default_factory=dict)
    #: node types that can start a workflow
    triggers: set[str] = field(default_factory=set)
    #: node types that must carry a credential reference
    credentialed_types: set[str] = field(default_factory=set)
    #: a Code node shorter than this is flagged as suspiciously truncated
    min_code_bytes: int = 40
    #: when False, a node type outside ``allowed_types`` is an error
    allow_unknown_types: bool = False
    #: extra keys preserved verbatim for custom rules
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any], name: str = "custom") -> "Profile":
        allowed: dict[str, tuple[int, int]] = {}
        for node_type, bounds in (data.get("allowed_types") or {}).items():
            if isinstance(bounds, (list, tuple)) and len(bounds) == 2:
                allowed[node_type] = (int(bounds[0]), int(bounds[1]))
        return cls(
            name=data.get("name") or name,
            allowed_types=allowed,
            triggers=set(data.get("triggers") or []),
            credentialed_types=set(data.get("credentialed_types") or []),
            min_code_bytes=int(data.get("min_code_bytes", 40)),
            allow_unknown_types=bool(data.get("allow_unknown_types", False)),
            extra={k: v for k, v in data.items() if k not in KNOWN_KEYS},
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "allowed_types": {k: list(v) for k, v in self.allowed_types.items()},
            "triggers": sorted(self.triggers),
            "credentialed_types": sorted(self.credentialed_types),
            "min_code_bytes": self.min_code_bytes,
            "allow_unknown_types": self.allow_unknown_types,
            **self.extra,
        }

    def merged_with(self, override: dict[str, Any]) -> "Profile":
        """Overlay a user-supplied mapping on top of this profile.

        ``allowed_types`` and the two sets are merged rather than replaced, so
        a user profile only has to name the types it cares about. The scalar
        settings are replaced outright when present.

        Keys the linter does not know about are merged into ``extra`` so a
        custom rule can read its own settings from the same file.
        """
        allowed = dict(self.allowed_types)
        for node_type, bounds in (override.get("allowed_types") or {}).items():
            if isinstance(bounds, (list, tuple)) and len(bounds) == 2:
                allowed[node_type] = (int(bounds[0]), int(bounds[1]))
        triggers = set(self.triggers) | set(override.get("triggers") or [])
        creds = set(self.credentialed_types) | set(override.get("credentialed_types") or [])
        override_extra = {k: v for k, v in override.items() if k not in KNOWN_KEYS}
        return Profile(
            name=override.get("name") or self.name,
            allowed_types=allowed,
            triggers=triggers,
            credentialed_types=creds,
            min_code_bytes=int(override.get("min_code_bytes", self.min_code_bytes)),
            allow_unknown_types=bool(
                override.get("allow_unknown_types", self.allow_unknown_types)
            ),
            extra={**self.extra, **override_extra},
        )


def _read_json(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def default_profile() -> Profile:
    """The shipped ``base`` profile."""
    return Profile.from_dict(_read_json(os.path.join(PROFILE_DIR, "base.json")), "base")


def load_profile(path: str | None) -> Profile:
    """Load ``path`` on top of the default profile.

    Passing ``None`` returns the default profile unchanged.
    """
    base = default_profile()
    if not path:
        return base
    if not os.path.isfile(path):
        raise FileNotFoundError(f"profile not found: {path}")
    return base.merged_with(_read_json(path))
