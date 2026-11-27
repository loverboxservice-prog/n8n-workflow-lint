# n8n-workflow-lint v0.1.0

Static analysis and behavioural verification for n8n workflow JSON.

## What it does

n8n imports a structurally broken workflow without complaining, and tells you
about it later, in production. This tool checks the file *before* you import
it — and for Code nodes, it runs the code before you trust it.

- **34 rules with stable ids** (`WF001` … `WF501`) across six categories:
  structure, graph, expressions, parameters, Code nodes, and placeholders.
  The id is the contract, so you can silence a specific rule, use `--only`,
  or pin a CI baseline. An id will not change meaning between releases.
- **Behavioural verification.** For Code nodes the tool does not stop at
  parsing. It executes the JavaScript in a sandbox with n8n's built-in
  globals injected, feeds it real input, and asserts on the output. This is
  the only way to catch an undefined identifier that no syntax check sees.
- **Three output formats**: `text` for humans, `json` for scripts, `sarif`
  for GitHub Code Scanning.
- **Exit code contract**: `0` clean, `1` findings, `2` usage error.
- **Profiles** are data, not code: allowlist node types, pin community nodes
  with a version range, declare triggers and credentialed node types, and
  set the minimum length of a Code node.

## Install

```bash
pip install n8n-workflow-lint
n8n-wf-lint workflows/
```

No runtime dependencies. Python 3.9 or newer, Node optional (only needed for
the JavaScript rules).

## Notes

- The full rule reference is in [`docs/rules.md`](https://github.com/loverboxservice-prog/n8n-workflow-lint/blob/main/docs/rules.md).
- 110 tests run on the standard library's `unittest`, with no dependencies.
  `python -m unittest discover -s tests`
- MIT licensed.
