---
name: aidlc-simplify
description: Reduce unnecessary code in a proposed or existing change while preserving behavior. Use when AI-generated code is verbose, duplicated, over-abstracted, or larger than the task needs.
---

# Simplify code

Read the request, actual diff, existing patterns, and relevant tests. Identify code that has no demonstrated role in meeting the acceptance criteria: duplicate helpers, speculative options, unused abstractions, redundant dependencies, repeated guards, dead branches, excessive wrappers, or tests that only mirror implementation. Prefer an existing function or direct code when it is clearer. Remove only what you can show is unnecessary; keep validation, error handling, accessibility, security, observability, and compatibility behavior that the task or repository requires.

Make the smallest coherent change. Do not chase line count at the expense of clarity or future maintenance. Run the relevant checks after removal and compare behavior with the baseline. Report what was removed and why, plus any code retained for a specific requirement. Apply this pass before final review on a substantial generated diff, or on request for a code cleanup.
