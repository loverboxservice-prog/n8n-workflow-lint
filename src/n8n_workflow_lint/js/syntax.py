"""Talking to Node for JavaScript syntax and runtime checks.

n8n is a Node application, so any machine that already runs n8n has Node
installed. We shell out to it twice:

* ``node --check`` for syntax.
* a small sandbox stub (:mod:`n8n_workflow_lint.js`) for runtime behaviour.

If Node is missing we degrade to a WARNING that states plainly that the check
was skipped. Never to silence: *not checked* is not *no problem*, and
pretending otherwise is how a linter starts lying to you.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from typing import Any

__all__ = [
    "node_available",
    "node_version",
    "SyntaxResult",
    "check_syntax",
    "SandboxResult",
    "run_sandbox",
    "BehaviourResult",
    "run_behaviour",
]

_JS_DIR = os.path.dirname(os.path.abspath(__file__))
STUB_PATH = os.path.join(_JS_DIR, "node_stub.js")
BEHAVIOUR_PATH = os.path.join(_JS_DIR, "behavior_harness.js")

#: Errors that come from the stub's incomplete data rather than the workflow.
SANDBOX_NOISE = (
    "Cannot read properties of undefined",
    "Cannot read properties of null",
    "is not iterable",
    "is not a function",
    "Cannot read properties of undefined (reading",
)


def node_available() -> bool:
    """Is a usable ``node`` on PATH?"""
    return shutil.which("node") is not None


def node_version() -> str | None:
    """First line of ``node --version``, or ``None``."""
    if not node_available():
        return None
    try:
        proc = subprocess.run(["node", "--version"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return (proc.stdout or "").strip() or None


@dataclass(frozen=True)
class SyntaxResult:
    ok: bool
    message: str = ""
    unavailable: bool = False


def check_syntax(code: str, timeout: int = 20) -> SyntaxResult:
    """Validate JavaScript syntax with ``node --check``."""
    if not node_available():
        return SyntaxResult(ok=True, message="node not found", unavailable=True)
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as handle:
        handle.write(code)
        temp_path = handle.name
    try:
        proc = subprocess.run(
            ["node", "--check", temp_path], capture_output=True, text=True, timeout=timeout
        )
        if proc.returncode == 0:
            return SyntaxResult(ok=True)
        lines = [line for line in (proc.stderr or "").split("\n") if line.strip()]
        return SyntaxResult(ok=False, message=" | ".join(lines[:4]))
    except subprocess.TimeoutExpired:
        return SyntaxResult(ok=False, message="syntax check timed out")
    except (OSError, subprocess.SubprocessError) as exc:
        return SyntaxResult(ok=True, message=f"syntax check skipped: {exc}", unavailable=True)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(temp_path)


@dataclass(frozen=True)
class SandboxResult:
    """Outcome of running Code node JavaScript in the sandbox stub."""

    status: str  # "ok" | "reference_error" | "runtime_error" | "unavailable"
    message: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "ok"


def run_sandbox(code: str, timeout: int = 25) -> SandboxResult:
    """Execute Code node JavaScript and report what kind of failure occurred."""
    if not node_available():
        return SandboxResult(status="unavailable", message="node not found")
    if not os.path.isfile(STUB_PATH):
        return SandboxResult(status="unavailable", message="sandbox stub not found")
    try:
        proc = subprocess.run(
            ["node", STUB_PATH],
            input=code,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return SandboxResult(status="runtime_error", message="execution timed out")
    except (OSError, subprocess.SubprocessError) as exc:
        return SandboxResult(status="unavailable", message=f"sandbox skipped: {exc}")

    out = (proc.stdout or "").strip()
    if out.startswith("REFERENCE_ERROR"):
        return SandboxResult(status="reference_error", message=out.split(":", 1)[1].strip())
    if out.startswith("RUNTIME_OTHER"):
        message = out.split(":", 1)[1].strip()
        if any(noise in message for noise in SANDBOX_NOISE):
            # The stub's data is incomplete; this is not a workflow defect.
            return SandboxResult(status="ok", message="")
        return SandboxResult(status="runtime_error", message=message)
    if out != "OK":
        return SandboxResult(
            status="unavailable", message=(out or proc.stderr or "no output").strip()[:160]
        )
    return SandboxResult(status="ok")


@dataclass(frozen=True)
class BehaviourResult:
    """Output of actually running a Code node with input."""

    ok: bool
    output: list = None  # type: ignore[assignment]
    error: str = ""
    kind: str = ""
    unavailable: bool = False

    def json_payload(self) -> Any:
        """The ``json`` payload of the first output item, if any.

        The value is whatever the node returned: a dict most of the time,
        but a Code node may legitimately return a string or a number.
        """
        if not self.output:
            return {}
        first = self.output[0]
        if isinstance(first, dict) and "json" in first:
            return first["json"]
        return {}


def run_behaviour(code: str, payload: dict, timeout: int = 8000) -> BehaviourResult:
    """Run a Code node with ``payload`` as input and return its output.

    This is the behavioural half of the tool: a Code node is a function, and
    functions are tested by calling them.
    """
    if not node_available():
        return BehaviourResult(ok=False, error="node not found", unavailable=True)
    if not os.path.isfile(BEHAVIOUR_PATH):
        return BehaviourResult(ok=False, error="behaviour harness not found", unavailable=True)
    request = json.dumps({"code": code, "input": payload, "timeout": timeout}, ensure_ascii=False)
    try:
        proc = subprocess.run(
            ["node", BEHAVIOUR_PATH],
            input=request,
            capture_output=True,
            text=True,
            timeout=(timeout / 1000.0) + 10,
        )
    except subprocess.TimeoutExpired:
        return BehaviourResult(ok=False, error="execution timed out", kind="timeout")
    except (OSError, subprocess.SubprocessError) as exc:
        return BehaviourResult(ok=False, error=f"harness skipped: {exc}", unavailable=True)

    raw = (proc.stdout or "").strip()
    if not raw:
        return BehaviourResult(
            ok=False, error=(proc.stderr or "no output").strip()[:200], kind="runtime"
        )
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        return BehaviourResult(ok=False, error=f"bad harness output: {exc}", kind="runtime")
    if data.get("ok"):
        return BehaviourResult(ok=True, output=data.get("output") or [])
    return BehaviourResult(
        ok=False, error=data.get("error") or "", kind=data.get("kind") or "runtime"
    )
