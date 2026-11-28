---
name: aidlc-map
description: Map one business change across multiple repositories, languages, services, and contracts. Use when an issue spans more than one codebase or requires cross-service impact analysis.
---

# Map a multi-repository change

Read the orchestration workspace's `.aidlc/tasks/<task-id>/status.json` if present. Confirm which repositories are in scope and accessible. Map each repository's role, language, relevant entry points, API or event contracts, owners, tests, and deployment order. Trace dependencies from evidence such as imports, schemas, service calls, manifests, and docs; label inferred links as hypotheses until verified. Inspect only the relevant paths, not entire repositories by default.

If Graphify is already available and approved for these repositories, use a scoped graph query to find candidate paths and cross-repo edges, then confirm important edges in source or contracts. Its local graph and hosted cross-repo service have different setup and data access; do not install, upload, or index private code merely because this skill mentions Graphify. If no graph tool is available, use repository search and contract files to create a small task-specific dependency map.

Hand the orchestrator a per-repository change plan, contract compatibility sequence, integration checks, and rollout order. Update the central task record with the evidence and repository status. A graph is a navigation aid; it does not replace source inspection, tests, or authorization.
