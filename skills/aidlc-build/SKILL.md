---
name: aidlc-build
description: Implement a scoped software change and prepare a reviewable diff or pull request.
---

# Build

Inspect the relevant code and instructions, then implement the accepted behavior with minimal coherent edits. Reuse existing functions and conventions before adding abstractions, dependencies, configuration, or files. Preserve existing style and public contracts unless the task calls for change. Keep secrets out of code and logs. Run the fastest useful check during implementation. For a substantial generated diff, apply `aidlc-simplify` before review. Use `aidlc-optimize` for measured performance work. Report changed paths and any deviation from the plan. Create a branch or PR only when requested or authorized by the established workflow. Do not mark build complete if the code is only proposed in prose.
