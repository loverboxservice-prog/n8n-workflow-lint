# Security Policy

## Scope

This tool reads workflow JSON files and, for Code nodes, executes their
JavaScript inside a sandbox to look for undefined identifiers.

**It never connects to a network, never contacts an n8n instance, and never
touches your database.** Workflows are analysed offline.

## The sandbox

The JavaScript in a Code node is executed inside a Node `vm` context with
n8n's built-in globals stubbed out. The sandbox is designed to answer one
question: *does this code reference something that does not exist?*

Its limitations are worth stating plainly:

- The stubbed globals are incomplete. A Code node that reads a field the stub
  does not provide may throw a `TypeError`. That is reported as a warning,
  not an error, and it is usually the sandbox's fault rather than the
  workflow's.
- The sandbox has no network access, no filesystem and no clock beyond
  `Date`. Code that depends on those will not behave as it does in n8n.
- The sandbox is **not** a security boundary for untrusted code. It runs the
  workflow's own JavaScript with the same privileges as the linter process.
  Do not point this tool at a workflow from an untrusted source on a machine
  you care about.

## Reporting a vulnerability

If you find a case where running the linter causes harm — for example, a
workflow that escapes the sandbox, or a path traversal in file handling —
please open an issue with the workflow and the expected behaviour. Include a
minimal reproduction.

For anything that needs to stay private, use GitHub's private vulnerability
reporting on the Security tab of the repository.

## What this tool is not

It is a linter and a test harness. It does not claim a workflow is correct.
A workflow that passes every rule can still be wrong at runtime.
