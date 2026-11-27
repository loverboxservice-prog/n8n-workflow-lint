# n8n-workflow-lint

[![CI](https://github.com/loverboxservice-prog/n8n-workflow-lint/actions/workflows/ci.yml/badge.svg)](https://github.com/loverboxservice-prog/n8n-workflow-lint/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/n8n-workflow-lint.svg)](https://pypi.org/project/n8n-workflow-lint/)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](./LICENSE)

**Static analysis and behavioural verification for n8n workflow JSON.**

n8n workflows are JSON files. You can hand them to a colleague, commit them,
or let an AI coding agent write them. n8n will happily import a workflow that
is structurally broken, and you find out about it in production.

This tool checks a workflow before you import it — and, for Code nodes, runs it
before you trust it.

```bash
n8n-wf-lint workflows/
```

```
── ip-03-platform-rewrite.json ──────────────────────────────
   ✖ [WF202] ERROR   Rewrite body :: expression references unknown node $('Draft')
         → The referenced node was renamed or deleted. This expression evaluates to undefined at runtime.
   ⚠ [WF206] WARNING Rewrite body  note :: bare $json.body downstream of HTTP node (Fetch)
         → Here $json is the HTTP response body. If 'body' is not a key of that body the value is undefined.

2 workflow(s), 31 node(s) — 1 error(s), 1 warning(s)
```

No dependencies. Python 3.9+ and (optionally) Node.

---

## Why this exists

A workflow JSON file has no schema, no type checking, and no validation step.
n8n validates it when it imports, and only the parts n8n happens to care
about. Everything else — a renamed node, a duplicated Merge input, a template
placeholder nobody substituted — imports cleanly and fails later, at the worst
possible moment.

Meanwhile, the fastest way to write a workflow today is to have an AI coding
agent write it. That works well. It also means a workflow file can be
*structurally valid and semantically broken* in ways that are tedious to
review by eye.

This tool is a second pair of eyes that reads the file the way a compiler
reads source: it does not care how the workflow came to be.

## What it has actually caught

These are real findings from a real pipeline of eight workflows. The
descriptions are generic on purpose — the point is the failure mode, not
whose workflow it was.

| What was wrong | Why it matters | Rule |
|---|---|---|
| A node was renamed, but an expression still referenced the old name | The expression silently evaluates to `undefined` — no error, just missing data downstream | `WF202` |
| An HTTP node fed the next node, which still read `$json.field` from the *previous* item | `$json` is now the response body, so the field is `undefined`. The failure looks like "the API returned nothing" | `WF206` |
| Two branches joined a node without a Merge | n8n runs the node once per incoming edge, so it executes N times, each time seeing one branch | `WF105` |
| Merge inputs were numbered `0, 0` instead of `0, 1` | The second branch is never consumed | `WF106` |
| `onError` was set to `"continue"` | Not a valid n8n 2.x value. The workflow fails fast instead of continuing, which is the opposite of what the author meant | `WF003`* |
| A template placeholder (`__UTIL__`) was never substituted | Valid JavaScript, so every syntax check passes. It throws `ReferenceError` the first time the workflow runs | `WF405`, `WF501` |
| An `Execute Command` node contained `{{ $json.x }}` | n8n expands the expression before the shell sees it, and the quoting breaks in ways that are hard to read | `WF306` |
| A Code node's logic had been pruned down to a few lines | The node still looks valid in the editor. It now does almost nothing | `WF402`, `WF403` |

\* `onError` is checked as part of `WF003`'s family; see the rule catalogue.

## Install

```bash
pip install n8n-workflow-lint
n8n-wf-lint workflows/
```

From source:

```bash
git clone https://github.com/loverboxservice-prog/n8n-workflow-lint
cd n8n-workflow-lint
pip install -e .
```

Or run it without installing anything:

```bash
PYTHONPATH=src python3 -m n8n_workflow_lint workflows/
```

The last two work whether or not the package is on PyPI. The first one needs
a release to have been published.

### Node is optional but recommended

Some rules parse and execute JavaScript, because n8n is a Node application and
your n8n instance already has Node installed. Without Node those rules are
reported as **skipped**, never as "passed" — see [What it does not do](#what-it-does-not-do).

## Usage

```bash
n8n-wf-lint workflow.json              # one file
n8n-wf-lint workflows/                  # a directory, searched recursively
n8n-wf-lint workflows/ --format sarif > results.sarif
n8n-wf-lint --list-rules                # the rule catalogue
```

Directories are walked recursively for `*.json`. Hidden directories and the
usual vendor ones (`node_modules`, `__pycache__`, `.venv`, …) are skipped. A
JSON file that is not a workflow — a profile, a manifest — is reported at
info level as not checked, rather than silently ignored or mistaken for a
broken workflow.

| Flag | Meaning |
|---|---|
| `--profile FILE` | Layer a JSON profile on top of the built-in one |
| `--format text\|json\|sarif` | Output format. Default `text` |
| `--fail-on error\|warning\|info\|none` | Lowest severity that fails the build. Default `error` |
| `--min-severity error\|warning\|info` | Hide anything below this |
| `--only RULE_ID` | Run only these rules (repeatable) |
| `--disable RULE_ID` | Skip these rules (repeatable) |
| `--skip-node` | Skip every check that needs Node |
| `--list-rules` | Print the catalogue and exit |

### Exit codes

| Code | Meaning |
|---|---|
| `0` | Nothing at or above `--fail-on` |
| `1` | Findings at or above `--fail-on` |
| `2` | The command itself was wrong (bad argument, missing path) |

`1` means "the linter found something". `2` means "the linter could not run".
CI needs to tell those apart.

## Behavioural verification

Static analysis tells you the *shape* of a Code node. Behavioural verification
tells you what it *returns*.

A Code node is a function, so it can be called:

```python
from n8n_workflow_lint.behavior import run_code_node

result = run_code_node(
    "const items = $input.all();return items.map((i) => ({ json: { n: i.json.n * 2 } }));",
    {"n": 21},
)
assert result.ok
assert result.json_payload() == {"n": 42}
```

You can also pull a Code node straight out of a workflow file:

```python
from n8n_workflow_lint.behavior import extract_code_node

code = extract_code_node("workflows/ip-02-draft-factory.json", "Audit")
```

This is the part most linters do not do. A workflow that parses, has valid
expressions and no dangling references can still be *wrong* — and the only way
to know is to run it.

## CI integration

Findings can be uploaded to GitHub Code Scanning, which annotates the exact
workflow file in the pull request:

```yaml
name: lint workflows
on: [push, pull_request]

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - uses: actions/setup-node@v4
        with:
          node-version: "20"

      - run: pip install n8n-workflow-lint

      - run: n8n-wf-lint workflows/ --format sarif > results.sarif

      - uses: github/codeql-action/upload-sarif@v3
        with:
          sarif_file: results.sarif
```

## Profiles

Some of what the linter checks is policy rather than fact. A **profile** holds
that policy as data:

```json
{
  "name": "my-project",
  "min_code_bytes": 20,
  "allow_unknown_types": true,
  "allowed_types": {
    "n8n-nodes-base.slack": [2, 2]
  },
  "credentialed_types": [
    "n8n-nodes-base.slack"
  ]
}
```

```bash
n8n-wf-lint workflows/ --profile my-project.json
```

The shipped `base` profile allows only n8n's built-in nodes. Community nodes
are third-party code that must be installed on every n8n instance that runs
the workflow, so allowing them is an explicit decision rather than a default.

See [`docs/profiles.md`](docs/profiles.md) for the full schema.

## The rule catalogue

34 rules. Full detail, including why each one exists, is in
[`docs/rules.md`](docs/rules.md).

| ID | Severity | What it checks |
|---|---|---|
| `WF001` | error | Top-level field missing |
| `WF002` | error | `nodes` must be a non-empty array |
| `WF003` | error | Node missing a required field |
| `WF004` | error | Duplicate node id |
| `WF005` | error | Duplicate node name |
| `WF006` | error | Node type not in the allowlist |
| `WF007` | error | `typeVersion` outside the supported range |
| `WF008` | info | File is not an n8n workflow, so nothing was checked |
| `WF101` | error | Connection source node does not exist |
| `WF102` | error | Connection target node does not exist |
| `WF103` | error | Workflow has no trigger |
| `WF104` | error | Node unreachable from any trigger |
| `WF105` | warning | Several branches merge without a Merge node |
| `WF106` | error | Merge node input indices are wrong |
| `WF107` | error | Duplicate webhook path |
| `WF201` | error | Expression braces are unbalanced |
| `WF202` | error | Expression references a node that does not exist |
| `WF203` | error | Expression braces are never closed |
| `WF204` | error | Expression is empty |
| `WF205` | error | Expression is not valid JavaScript |
| `WF206` | warning | Bare `$json` downstream of an HTTP node |
| `WF301` | error | `sendBody` is set but `specifyBody` is not |
| `WF302` | error | `specifyBody` is `json` but `jsonBody` is missing |
| `WF303` | warning | POST request without a body |
| `WF304` | error | Node that needs credentials has none |
| `WF305` | warning | Credential reference is still a placeholder |
| `WF306` | error | Execute Command contains an expression |
| `WF401` | error | Code node has no source |
| `WF402` | error | Code node never returns |
| `WF403` | error | Code node source is suspiciously short |
| `WF404` | error | Code node JavaScript has a syntax error |
| `WF405` | error | Code node references something that does not exist |
| `WF406` | warning | Code node threw while running |
| `WF501` | error | Unreplaced template placeholder |

Rule ids are stable. Message wording may change; ids will not. That is what
makes `--only`, `--disable` and CI baselines safe to rely on.

## Try it on the examples

Three workflows ship with the repository:

```bash
# A workflow that passes every rule
n8n-wf-lint examples/workflows/clean-webhook-pipeline.json

# A workflow with known defects — 27 errors and 6 warnings
n8n-wf-lint examples/workflows/broken-demo.json

# A production-shaped AI pipeline, checked against its own profile
n8n-wf-lint examples/workflows/ai-content-rag-pipeline.json \
  --profile examples/profiles/ai-content-pipeline.json
```

The broken one is the interesting one. It exercises 31 of the 34 rules, so
you can see what each finding actually looks like before pointing the tool at
your own workflows.

The third one is the realistic one. It is a sanitised copy of a working
pipeline — a scheduled XML feed, a vector search against Postgres, a
LangChain agent on a local model, and a polling loop that waits for a GPU
service to come up. It needs its own profile, because the `base` profile
allows n8n's built-in nodes only, and this workflow uses the LangChain
community nodes:

```bash
n8n-wf-lint examples/workflows/ai-content-rag-pipeline.json \
  --profile examples/profiles/ai-content-pipeline.json
```

It reports **0 errors and 2 warnings**. The warnings are `WF303` on the two
control calls that start and stop the GPU service: those are POSTs with no
body, which is correct for a control endpoint and wrong for an API call. The
rule says "verify", and the answer here is "verified".

Two of the findings that appeared while this example was being prepared were
real defects in the linter, not in the workflow, and are fixed:

- `WF104` reported a language model wired into an agent as unreachable. The
  `ai_languageModel` edge is not a data-flow edge, but the model does execute.
- `WF105` reported three false merges: a model attachment counted as a
  branch, a retry loop counted as a branch, and two branches leaving
  different outputs of one IF node counted as parallel.

The JavaScript sandbox was missing `$getWorkflowStaticData` and a few other
globals n8n really provides, so code that used them looked like it referenced
something undefined. The sandbox now has them.

## What it does not do

Honesty about the edges matters more than a long feature list.

- **It does not prove your workflow works.** It proves the file is
  structurally sound and, for Code nodes, that the JavaScript resolves. A
  workflow can pass every rule and still be wrong.
- **It does not check n8n's own runtime.** No instance is contacted. A node
  type that exists in n8n 1.x but not in 2.x will not be flagged.
- **It does not validate your database.** SQL is checked for consistency with
  its node, never against a schema.
- **It does not execute side effects.** The sandbox runs Code nodes with
  stubbed globals. Network calls, filesystem writes and database queries are
  not attempted — the code either resolves or it does not.
- **When Node is missing, JavaScript is not checked.** Those rules report
  *skipped*, not *passed*. A skipped check is never counted as a success.
- **Reachability is computed by node name.** If two nodes share a name, the
  second inherits the first one's reachability and is not reported as
  unreachable. `WF005` still reports the collision itself.

## Development

No dependencies to install — the test suite runs on the standard library.

```bash
python3 -m unittest discover -s tests -v
```

```
Ran 110 tests in 2.4s

OK
```

## License

MIT. See [LICENSE](LICENSE).
