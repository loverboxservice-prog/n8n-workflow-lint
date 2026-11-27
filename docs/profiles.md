# Profiles

Some of what the linter checks is **policy**, not fact.

- Which node types are allowed depends on whether you permit community nodes.
- Which `typeVersion` is "safe" depends on the n8n version you deploy against.
- Whether a Code node needs to be longer than 40 bytes is a house style, not a
  law of nature.
- Whether a node needs a credential depends on the node — and on your setup.

A **profile** holds that policy as data. The rules stay generic, and you can
tighten or relax them per project without touching code.

```bash
n8n-wf-lint workflows/ --profile my-project.json
```

## Schema

```json
{
  "name": "my-project",
  "min_code_bytes": 20,
  "allow_unknown_types": false,
  "allowed_types": {
    "n8n-nodes-base.slack": [2, 2],
    "n8n-nodes-community.my-node": [1, 3]
  },
  "triggers": [
    "n8n-nodes-base.executionTrigger"
  ],
  "credentialed_types": [
    "n8n-nodes-base.slack"
  ]
}
```

| Key | Type | Default | Meaning |
|---|---|---|---|
| `name` | string | `"base"` | Label for the profile. Shown in reports |
| `min_code_bytes` | int | `40` | A Code node shorter than this is flagged as suspiciously truncated (`WF403`) |
| `allow_unknown_types` | bool | `false` | When `true`, node types outside `allowed_types` are not reported (`WF006`) |
| `allowed_types` | object | see below | Node type → `[min_typeVersion, max_typeVersion]` |
| `triggers` | array | see below | Node types that can start a workflow (`WF103`, `WF104`) |
| `credentialed_types` | array | see below | Node types that must carry a credential reference (`WF304`) |
| anything else | any | — | Preserved verbatim and available to custom rules |

## How a profile is merged

A user profile is **layered on top of** the built-in `base` profile, never
instead of it. That way a profile only has to name the things it cares about.

| Key | Merge behaviour |
|---|---|
| `allowed_types` | **Merged.** The base entries stay; yours are added or override the same node type |
| `triggers` | **Union.** Yours are added to the base set |
| `credentialed_types` | **Union.** Yours are added to the base set |
| `min_code_bytes` | **Replaced** when you set it, otherwise the base value stands |
| `allow_unknown_types` | **Replaced** when you set it, otherwise the base value stands |
| unknown keys | **Merged** into the profile's extra settings |

So this file:

```json
{
  "allowed_types": { "n8n-nodes-base.webhook": [2, 2] },
  "min_code_bytes": 60
}
```

gives you the built-in node list *with* the webhook pinned to version 2, and a
60-byte floor for Code nodes. It does **not** throw away the other 40-odd
built-in node types.

## The built-in `base` profile

`base` allows n8n's built-in nodes only, and that is the safe default.

**Community nodes are third-party code that has to be installed on every n8n
instance that runs the workflow.** A workflow that uses one does not import
anywhere else. Allowing them is an explicit decision, so the default is no.

Two ways to allow one:

```json
{
  "allowed_types": {
    "n8n-nodes-evolution-api": [1, 1]
  }
}
```

This pins the node *and* its version range. Preferred: you have decided which
version you support.

```json
{
  "allow_unknown_types": true
}
```

This disables `WF006` entirely. Use it when you genuinely do not know the node
list — a throwaway prototype, say — and not as a way to make the warning go
away. It also stops the linter from telling you about node types your n8n
version does not ship.

## The shipped example

[`examples/profiles/example.json`](../examples/profiles/example.json) is a
working profile. It pins one community node, raises the Code-node floor to 60
bytes, and marks the HTTP Request node as needing a credential.

```bash
n8n-wf-lint examples/workflows/broken-demo.json \
  --profile examples/profiles/example.json
```

Measured effect on the broken demo:

| Rule | Without the profile | With the profile |
|---|---|---|
| `WF006` (community node not allowlisted) | 1 | 0 |
| `WF403` (Code node too short) | 2 | 3 |

`WF006` disappears because the community node is now pinned. `WF403` goes up
because the floor moved from 40 to 60 bytes, so a third Code node now trips
it. Both are the profile doing exactly what it says.

## A profile for a real production workflow

[`examples/profiles/ai-content-pipeline.json`](../examples/profiles/ai-content-pipeline.json)
is the profile that ships with
[`ai-content-rag-pipeline.json`](../examples/workflows/ai-content-rag-pipeline.json),
a multi-stage AI content pipeline: a scheduled XML feed, a vector search
against Postgres, a LangChain agent on a local model, and a polling loop that
waits for a GPU service to come up.

```bash
n8n-wf-lint examples/workflows/ai-content-rag-pipeline.json \
  --profile examples/profiles/ai-content-pipeline.json
```

It exists because the `base` profile is not enough for that workflow, and the
failures are worth naming:

- `WF006` — the agent and the model are LangChain nodes, not n8n built-ins,
  so they have to be allowlisted explicitly.
- `WF007` — the workflow uses `scheduleTrigger` 1.3, `httpRequest` 4.4,
  `if` 2.3 and `postgres` 2.5. The version ranges in the profile have to
  cover them, or a perfectly loadable workflow is reported as broken.

The two rules read the profile; the other 32 do not care what it says.

## Which rules read which key

| Rule | Reads |
|---|---|
| `WF006` | `allowed_types`, `allow_unknown_types` |
| `WF007` | `allowed_types` (the version range) |
| `WF103`, `WF104` | `triggers` |
| `WF304` | `credentialed_types` |
| `WF403` | `min_code_bytes` |

Everything else is independent of the profile — those rules compare a workflow
against itself.

## Writing one for your project

1. Run the linter with no profile first and look at what `WF006` says.
2. For each node type you genuinely use and trust, add it to `allowed_types`
   with the version range you deploy against.
3. If your workflows are generated rather than hand-written, lower
   `min_code_bytes` — the default of 40 assumes a human wrote the Code node.
4. Add any node type that genuinely needs a credential in your setup to
   `credentialed_types`, so `WF304` does not cry wolf on nodes you configure
   outside the workflow file.

Keep the profile in the repository next to the workflows. It is policy, and
policy that lives in somebody's home directory is policy that will drift.
