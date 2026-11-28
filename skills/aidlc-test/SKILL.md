---
name: aidlc-test
description: Verify a software change with meaningful tests and checks, repair regressions, and report observed results.
---

# Test and QA

Derive checks from acceptance criteria and changed behavior. Run focused tests, then broader repository checks if the affected surface warrants them. Add tests where they cover a meaningful failure mode. Record commands and observed outcomes; do not present unrun checks as passing. Fix failures introduced by the change and rerun the affected checks. After two unsuccessful repair cycles on one failure, stop retrying, isolate the cause, and report the exact blocker and next action.
