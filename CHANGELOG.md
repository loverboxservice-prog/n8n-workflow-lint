# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Rule ids are stable: a rule's id will not change meaning between releases.
Message wording may change.

## [0.1.0] — 2026-11-26

First release.

### Added

- 34 rules across six categories: structure, graph, expressions, parameters,
  Code nodes, and placeholders.
- CLI (`n8n-wf-lint`) with `text`, `json` and `sarif` output formats.
- Exit code contract: `0` clean, `1` findings, `2` usage error.
- SARIF output for GitHub Code Scanning.
- Profiles: node allowlist, typeVersion ranges, triggers, credentialed node
  types and the minimum Code node length are configurable as data.
- Behavioural verification: run a Code node with real input and assert on its
  output (`n8n_workflow_lint.behavior.run_code_node`).
- JavaScript sandbox with n8n's built-in globals injected, which detects
  undefined identifiers that no syntax check can find.
- 105 tests, running on the standard library's `unittest` with no dependencies.
