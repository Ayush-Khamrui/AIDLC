# AIDLC workflow

For a software task that spans implementation, use the `aidlc-run` skill. Cover planning, design, build, test, review, release, and operations to the extent applicable to the request. Scale the artifacts to the change. Keep working until the requested outcome is complete or a concrete approval, access, or external dependency blocks it.

Do not infer human scope, architecture, PR, or production approval from a generated artifact or lack of objection. Record observed test and deployment evidence. Avoid unbounded repair loops. If deployment or monitoring is outside the current environment, report the exact handoff needed.

For changes spanning repositories, use `aidlc-map` and keep a central `.aidlc/tasks/<task-id>/status.json` record. Read applicable project instructions and explicitly configured company policies. Before final review of a substantial generated diff, use `aidlc-simplify`; use `aidlc-optimize` when there is a performance target or observed bottleneck.
