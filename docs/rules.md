# Rule catalogue

34 rules, grouped by what they look at. Every rule has a **stable id**. The
message wording may change between versions; the id will not. That is what
makes `--only`, `--disable` and CI baselines safe to depend on.

```
n8n-wf-lint --list-rules     # the same catalogue, generated from the code
```

## How to read the severities

| Severity | Meaning | Default exit-code effect |
|---|---|---|
| **error** | The workflow will not work as written | Fails the build (`--fail-on error`) |
| **warning** | The workflow will work, but probably not the way the author intended | Fails only with `--fail-on warning` |
| **info** | Something was skipped or is worth knowing, but nothing is wrong | Never fails the build |

Three rules report *skipped* rather than *passed* when Node is not installed
(`WF205`, `WF404`, `WF405`). A skipped check is never counted as a success —
that distinction is the whole point.

## Structure — `WF0xx`

Is this a well-formed n8n workflow document at all?

| ID | Severity | What it checks |
|---|---|---|
| `WF001` | error | A top-level key is missing (`name`, `nodes`, `connections`, `settings`) |
| `WF002` | error | `nodes` is not an array, or it is empty |
| `WF003` | error | A node is missing a required field (`id`, `name`, `type`, `typeVersion`, `position`, `parameters`) |
| `WF004` | error | Two nodes share the same `id` |
| `WF005` | error | Two nodes share the same `name` |
| `WF006` | error | A node type is not in the profile's allowlist |
| `WF007` | error | A node's `typeVersion` is outside the range the profile allows |
| `WF008` | info | The file is not an n8n workflow, so nothing was checked |

### Notes

**`WF001`** — n8n writes all four keys on every export. A missing one usually
means the file was hand-edited, or truncated in a copy-paste. Note that the
linter still treats a file with `nodes` or `connections` as a workflow even
when another key is missing — that is precisely the case worth reporting.

**`WF003`** — the required-field list is the set n8n's importer rejects a node
without. `onError` is included in the family of things this rule looks at: an
`onError` value that is not valid for the n8n version you run fails fast,
which is often the opposite of what the author wrote.

**`WF005`** — node names are how expressions address nodes (`$('Node name')`),
so a duplicate makes every reference to that name ambiguous.

> **Known limitation.** Reachability (`WF104`) is computed by node *name*. When
> two nodes share a name, the second one inherits the first one's reachability
> and is not reported as unreachable. `WF005` still fires, so the collision is
> visible — but the orphaned node behind it is not.

Reachability follows data-flow edges. It also follows *attachment* edges —
`ai_languageModel`, `ai_tool`, `ai_memory` and friends — because a helper
node wired into a consumer runs whenever that consumer runs. A language model
attached to an agent has no upstream of its own, but it does execute.

**`WF006`** — the shipped `base` profile allows n8n's built-in nodes only.
Community nodes are third-party code that has to be installed on every n8n
instance that runs the workflow, so allowing one is an explicit decision. Pin it
in a profile rather than switching `allow_unknown_types` off wholesale.

**`WF008`** — a directory of JSON usually holds more than workflows: profiles,
manifests, fixture data. Rather than staying silent about a file it did not
check, the linter says so at info level. Not checked is not the same as no
problem. A file that parses but is not a workflow is skipped for every other
rule — otherwise a profile file would produce a wall of meaningless "missing
top-level key" errors.

## Graph — `WF1xx`

Does the wiring hold together?

| ID | Severity | What it checks |
|---|---|---|
| `WF101` | error | A connection starts from a node that does not exist |
| `WF102` | error | A connection points at a node that does not exist |
| `WF103` | error | The workflow has no trigger, so it can never run |
| `WF104` | error | A node cannot be reached from any trigger |
| `WF105` | warning | Several branches join a node that is not a Merge node |
| `WF106` | error | A Merge node's input indices are not `0..n-1` |
| `WF107` | error | Two webhook nodes use the same path |

### Notes

**`WF105`** — n8n executes a node once per incoming edge. A node with three
incoming edges runs three times, and each run sees only one branch. The
workflow "works", just not the way it reads. Route the branches through a Merge
node first.

Two cases are deliberately *not* reported, because n8n runs the node once in
both of them:

- **Mutually exclusive branches.** If the branches leave different outputs of
  one IF node, only the branch n8n took ever fires. The node they join
  executes once and sees one branch, which is what the author meant. A
  Switch node only counts as exclusive when it is set to `firstMatch`; by
  default it runs *every* rule that matches, so its outputs are genuinely
  parallel.
- **Retry loops.** A node that is polled until it is ready has one branch
  coming back around, not two branches arriving. The edge that closes the
  loop is excluded.

Only *data-flow* edges count as branches. n8n also records edges of other
kinds — `ai_languageModel`, `ai_tool`, `ai_memory` — which attach a helper
node to the node that consumes it. Those are not branches.

**`WF106`** — a Merge node's inputs must be numbered `0, 1, … n-1` with no
gaps and no duplicates.

> **The index that matters.** n8n writes *two* different indices into a
> connection: the position of the branch inside the connection type, and the
> `index` field on the link itself. For a Merge node the link's `index` is
> which input slot the edge lands in. Confusing the two produces a linter that
> reports valid Merge nodes as broken — this tool hit exactly that bug while
> being written, and the two are now separate fields in the type system
> (`Connection.branch` and `Connection.index`).

**`WF107`** — only one webhook can answer a given path. The others will never
be called.

## Expressions — `WF2xx`

Do the `{{ }}` expressions actually work?

| ID | Severity | What it checks |
|---|---|---|
| `WF201` | error | The `{{` and `}}` counts do not match |
| `WF202` | error | An expression references a node that does not exist |
| `WF203` | error | An expression's braces are never closed |
| `WF204` | error | An expression is empty (`{{ }}`) |
| `WF205` | error | An expression is not valid JavaScript — *needs Node* |
| `WF206` | warning | A bare `$json.field` appears downstream of an HTTP node |

### Notes

**`WF201` / `WF203`** — the brace scanner tracks nesting depth rather than
matching text, because an expression body can itself contain braces:
`{{ $json.map(i => ({ id: i.id })) }}`. `WF201` is the cheap count check;
`WF203` is the scan that finds where the expression actually stops.

**`WF202`** — the referenced node was renamed or deleted. The expression
evaluates to `undefined` at runtime, with no error. This is the single most
common way a workflow breaks after an edit.

**`WF205`** — the expression body is compiled with `node --check`. Without Node
installed, this reports *skipped*, not *passed*.

**`WF206`** — after an HTTP node, `$json` is the response body, not the item
that came in. Reading a field that is not a key of the body yields `undefined`
with no error at all, and the failure looks like "the API returned nothing".
Reference the upstream node by name instead: `$('Fetch').json.field`.

## Parameters — `WF3xx`

Is a node's own configuration internally consistent?

| ID | Severity | What it checks |
|---|---|---|
| `WF301` | error | `sendBody` is set but `specifyBody` is not |
| `WF302` | error | `specifyBody` is `json` but `jsonBody` is missing |
| `WF303` | warning | A POST request has no body |
| `WF304` | error | A node type that needs credentials has none |
| `WF305` | warning | A credential reference is still a placeholder |
| `WF306` | error | An Execute Command node contains an expression |

### Notes

**`WF301` / `WF302`** — n8n does not publish a schema for node parameters, so
these rules compare a node's parameters against each other rather than against
an external schema.

**`WF303`** — sometimes correct. It fires because it is far more often a sign
that `sendBody` was never switched on. Verify it.

**`WF304`** — the set of node types that need a credential comes from the
profile. `credentialed_types` is a policy list, not a fact about n8n.

**`WF305`** — a credential id containing `REPLACE`, `REPLACE_ME`, `CHANGE_ME`,
`YOUR_`, `xxx` or `XXX`. Expected before import: select the real credential in
n8n afterwards.

**`WF306`** — n8n expands `{{ }}` before the command runs, so the shell
receives the expanded text and the quoting can break in ways that are hard to
read. Pass the value through an environment variable or a preceding Set node.

## Code nodes — `WF4xx`

Does the embedded JavaScript hold up?

| ID | Severity | What it checks |
|---|---|---|
| `WF401` | error | A Code node has no source |
| `WF402` | error | A Code node never returns |
| `WF403` | error | A Code node's source is suspiciously short |
| `WF404` | error | A Code node has a JavaScript syntax error — *needs Node* |
| `WF405` | error | A Code node references something that does not exist — *needs Node* |
| `WF406` | warning | A Code node threw while running — *needs Node* |

### Notes

**`WF402` / `WF403`** — these catch *truncated* code: logic pruned away until
the node is nearly empty but still looks fine in the editor. `WF403`'s
threshold comes from the profile's `min_code_bytes`.

**`WF404` vs `WF405`** — this is the pair that matters. `node --check` only
proves the source parses. A placeholder like `__UTIL__` is perfectly valid
JavaScript and throws `ReferenceError` the first time the workflow runs. So
the code is *executed* in a sandbox (`src/n8n_workflow_lint/js/node_stub.js`)
with n8n's globals stubbed, and the result is classified:

- `ReferenceError` → the code references something that does not exist → `WF405`
- any other throw → `WF406`, at warning level, because it may be the sandbox's
  incomplete data rather than a defect in the workflow

**`WF406`** deliberately sits below the errors. Reproduce it in n8n before
acting on it.

## Placeholders — `WF5xx`

| ID | Severity | What it checks |
|---|---|---|
| `WF501` | error | A template placeholder was never substituted |

### Notes

The pattern is `__UPPER_SNAKE__` — two or more underscores, then capitals,
digits and underscores. It is distinctive enough to scan for without matching
ordinary prose.

At runtime an unsubstituted placeholder is an undefined identifier, so the node
throws `ReferenceError` instead of doing its job. `WF501` finds it statically;
`WF405` finds it by running the code. Both fire on the same defect from
different angles.

---

## The worked example

`examples/workflows/broken-demo.json` is a workflow with known defects,
shipped so you can see what a finding actually looks like.

```bash
n8n-wf-lint examples/workflows/broken-demo.json
```

Measured output — 33 findings, 31 distinct rules:

| Rule | Hits | Rule | Hits | Rule | Hits |
|---|---|---|---|---|---|
| `WF001` | 1 | `WF104` | 1 | `WF304` | 1 |
| `WF003` | 1 | `WF105` | 1 | `WF305` | 1 |
| `WF004` | 1 | `WF106` | 1 | `WF306` | 1 |
| `WF005` | 1 | `WF107` | 1 | `WF401` | 1 |
| `WF006` | 1 | `WF201` | 1 | `WF402` | 1 |
| `WF007` | 1 | `WF202` | 1 | `WF403` | 2 |
| `WF101` | 1 | `WF203` | 1 | `WF404` | 1 |
| `WF102` | 1 | `WF204` | 1 | `WF405` | 1 |
| `WF103` | — | `WF205` | 1 | `WF406` | 1 |
| `WF008` | — | `WF206` | 1 | `WF501` | 1 |
| | | `WF301` | 1 | | |
| | | `WF302` | 1 | | |
| | | `WF303` | 2 | | |

27 errors and 6 warnings.

Three rules are not exercised by the example, because each needs a shape the
example cannot also be: `WF002` (a workflow with no nodes at all), `WF008` (a
file that is not a workflow) and `WF103` (a workflow with no trigger). All
three are covered by the test suite instead.

`examples/workflows/clean-webhook-pipeline.json` is the other end of the
range: a workflow that passes every rule with no findings.

## Adding a rule

See [`CONTRIBUTING.md`](../CONTRIBUTING.md) for the six-step procedure. The
short version: pick an unused id from the right group, register it with
`@rule(...)`, add tests, and add it to the table above and to the README.
