# Contributing

Thanks for taking a look.

## Setup

There is nothing to install. The test suite runs on the standard library:

```bash
git clone https://github.com/loverboxservice-prog/n8n-workflow-lint
cd n8n-workflow-lint
python3 -m unittest discover -s tests -v
```

Python 3.9 or newer. Node is optional; without it, the JavaScript rules
report themselves as skipped.

If you want the `ruff` linter and formatter:

```bash
pip install ruff
ruff check .
ruff format .
```

## Adding a rule

1. Pick an id in the right series. The series are `WF0xx` structure, `WF1xx`
   graph, `WF2xx` expressions, `WF3xx` parameters, `WF4xx` Code nodes, `WF5xx`
   placeholders. Never reuse an id.
2. Put the rule in the module that matches its series.
3. Decorate it:

   ```python
   @rule("WF401", Severity.ERROR, "Code node has no source")
   def check_code_not_empty(ctx: RuleContext) -> Iterator[Finding]:
       for node in ctx.workflow.nodes:
           ...
           yield ctx.finding("Code node has no source", node=name)
   ```

4. Add tests that show the rule **fires** on a bad workflow and stays
   **quiet** on a good one. A rule that only has the first test is not
   finished — most false positives come from a rule that never proved it
   stays quiet.
5. Add the rule to the catalogue table in `README.md` and to `docs/rules.md`.
6. Bump the version in `pyproject.toml` and `src/n8n_workflow_lint/__init__.py`.

## Adding an output format

Reporters live in `n8n_workflow_lint/report/`. A reporter takes a `LintResult`
and returns a string. Register it in `FORMATS` in `report/__init__.py`.

## Guidelines

- **A rule must never crash the run.** `engine.run_workflow` catches
  exceptions and reports them as warnings. If your rule raises, it will be
  reported, not hidden — but it should not raise.
- **Say what to do, not just what is wrong.** A finding without a `hint` is
  half a finding.
- **Be honest about uncertainty.** If a check could not run, say so. "Not
  checked" is not "no problem", and a linter that blurs the two is lying.
- **Keep the rule id stable.** Users silence rules by id.

## Reporting a bug

Open an issue with:

- the workflow JSON (or the smallest part of it that reproduces it),
- what you expected,
- what happened,
- the output of `n8n-wf-lint --version` and your n8n version if relevant.
