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
- A third example, `ai-content-rag-pipeline.json`: a sanitised production-shaped
  AI content pipeline with a matching `ai-content-pipeline` profile, for
  workflows that use community nodes and node versions the `base` profile does
  not allow.
- 110 tests, running on the standard library's `unittest` with no dependencies.

### Fixed

Three false positives found by running the linter against the new example:

- `WF104` no longer reports a node attached to another node by a non-data-flow
  edge (`ai_languageModel`, `ai_tool`, `ai_memory`) as unreachable. Those nodes
  have no upstream of their own, but they do execute.
- `WF105` now counts only data-flow edges as branches, excludes the edge that
  closes a retry loop, and does not report branches that leave different
  outputs of one IF node. In all three cases n8n runs the node once. A Switch
  node still counts as parallel unless it is set to `firstMatch`, because by
  default it runs every rule that matches.
- The JavaScript sandbox now provides `$getWorkflowStaticData`, `$vars`,
  `$env`, `$secrets`, `$node` and `$parameter`, which n8n really exposes to
  Code nodes. Using them no longer looks like an undefined identifier.
