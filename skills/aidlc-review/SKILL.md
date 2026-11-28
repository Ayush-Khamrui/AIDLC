---
name: aidlc-review
description: Review a software diff for correctness, security, compatibility, and acceptance criteria before human approval.
---

# Review

Read the actual diff, tests, and intended behavior. Look for bugs, missing validation, unsafe data handling, migration hazards, regressions, and untested critical paths. Give actionable findings with file and line references; distinguish findings from optional suggestions. Fix findings when asked to carry the task through implementation. A first-pass AI review is not a human PR approval. Record the human review state as pending until an authorized reviewer actually approves.
