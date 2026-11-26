---
name: Bug report
about: Something the linter got wrong, or a rule that misfires
title: ""
labels: bug
assignees: ""

body:
  - type: markdown
    attributes:
      value: |
        Thanks for the report. The most useful bug reports include the
        workflow JSON and the exact output you got.

  - type: textarea
    id: workflow
    attributes:
      label: Workflow JSON
      description: The smallest workflow that reproduces the problem.
      render: json
    validations:
      required: true

  - type: textarea
    id: expected
    attributes:
      label: What you expected
      description: What the linter should have said.
    validations:
      required: true

  - type: textarea
    id: actual
    attributes:
      label: What happened
      description: Paste the full output.
      render: shell
    validations:
      required: true

  - type: input
    id: version
    attributes:
      label: n8n-workflow-lint version
      placeholder: "n8n-wf-lint 0.1.0"
    validations:
      required: true

  - type: input
    id: n8n-version
    attributes:
      label: n8n version
      description: If it matters for the rule that fired.

  - type: checkboxes
    id: checks
    attributes:
      label: Checks
      options:
        - label: Node is installed on this machine
