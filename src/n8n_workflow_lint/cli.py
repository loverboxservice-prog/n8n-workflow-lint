"""Command line interface.

Exit codes are part of the contract:

* ``0`` -- nothing at or above the ``--fail-on`` threshold
* ``1`` -- findings at or above the threshold
* ``2`` -- the command itself was wrong (bad arguments, missing path)

CI systems depend on this split: ``1`` means "the linter found something",
``2`` means "the linter could not run".
"""

from __future__ import annotations

import argparse
import contextlib
import sys
from collections.abc import Sequence

from . import __version__
from .engine import lint_paths
from .model import Severity
from .profiles import load_profile
from .report import FORMATS, render
from .rules.base import rule_specs

__all__ = ["main", "build_parser"]

_SEVERITY_CHOICES = {
    "error": Severity.ERROR,
    "warning": Severity.WARNING,
    "info": Severity.INFO,
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="n8n-wf-lint",
        description=(
            "Static analysis and behavioural verification for n8n workflow JSON. "
            "Catches the mistakes that only show up when a workflow runs."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n"
            "  n8n-wf-lint workflow.json\n"
            "  n8n-wf-lint workflows/ --format sarif > results.sarif\n"
            "  n8n-wf-lint workflows/ --fail-on warning\n"
            "  n8n-wf-lint --list-rules\n"
        ),
    )
    parser.add_argument(
        "targets",
        nargs="*",
        help="workflow JSON files or directories (default: current directory)",
    )
    parser.add_argument(
        "--profile",
        metavar="FILE",
        help="JSON profile layered on top of the built-in one",
    )
    parser.add_argument(
        "--format",
        choices=FORMATS,
        default="text",
        help="output format (default: text)",
    )
    parser.add_argument(
        "--fail-on",
        choices=("error", "warning", "info", "none"),
        default="error",
        help="lowest severity that makes the exit code non-zero (default: error)",
    )
    parser.add_argument(
        "--min-severity",
        choices=("error", "warning", "info"),
        default="info",
        help="hide findings below this severity (default: info, show everything)",
    )
    parser.add_argument(
        "--disable",
        action="append",
        default=[],
        metavar="RULE_ID",
        help="skip a rule by id; repeatable",
    )
    parser.add_argument(
        "--only",
        action="append",
        default=[],
        metavar="RULE_ID",
        help="run only these rules; repeatable",
    )
    parser.add_argument(
        "--skip-node",
        action="store_true",
        help="skip every check that needs Node installed",
    )
    parser.add_argument(
        "--list-rules",
        action="store_true",
        help="print the rule catalogue and exit",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="print only the summary line",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def _print_rule_catalogue() -> None:
    print(f"{'ID':<8}{'SEVERITY':<10}TITLE")
    print("-" * 78)
    for spec in rule_specs():
        print(f"{spec.rule_id:<8}{spec.severity.value:<10}{spec.title}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_rules:
        with contextlib.suppress(BrokenPipeError):
            # `n8n-wf-lint --list-rules | head` closes the pipe early.
            _print_rule_catalogue()
        return 0

    try:
        profile = load_profile(args.profile)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"error: could not load profile: {exc}", file=sys.stderr)
        return 2

    specs = rule_specs()
    if args.only:
        wanted = set(args.only)
        unknown = wanted - {spec.rule_id for spec in specs}
        if unknown:
            print(f"error: unknown rule id(s): {', '.join(sorted(unknown))}", file=sys.stderr)
            return 2
        specs = [spec for spec in specs if spec.rule_id in wanted]
    if args.disable:
        disabled = set(args.disable)
        specs = [spec for spec in specs if spec.rule_id not in disabled]

    if args.skip_node:
        from .rules import code_node, expressions

        def _needs_node(spec) -> bool:
            return spec in (
                code_node.check_code_syntax,
                code_node.check_code_runtime,
                code_node.check_code_runtime_other,
                expressions.check_expression_syntax,
            )

        specs = [spec for spec in specs if not _needs_node(spec)]

    targets = args.targets or ["."]
    result = lint_paths(targets, profile, specs)

    if result.missing_paths and not result.workflows:
        for path in result.missing_paths:
            print(f"error: path not found: {path}", file=sys.stderr)
        return 2

    threshold = _SEVERITY_CHOICES.get(args.min_severity, Severity.INFO)
    visible = [f for f in result.findings if f.severity.rank >= threshold.rank]
    result.findings = visible

    if not args.quiet:
        print(render(result, args.format))
    else:
        errors = len(result.errors)
        warnings = len(result.warnings)
        print(f"{errors} error(s), {warnings} warning(s)")

    if args.fail_on == "none":
        return 0
    threshold = _SEVERITY_CHOICES[args.fail_on]
    return 1 if result.count_at_least(threshold) else 0


if __name__ == "__main__":
    sys.exit(main())
