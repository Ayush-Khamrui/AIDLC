---
name: aidlc-release
description: Prepare and execute a software rollout with release approval, health checks, and rollback planning where applicable.
---

# Release

Confirm the reviewed artifact, target environment, rollout path, required approvals, health signals, and rollback mechanism. Prepare concise release notes and a concrete promotion command or runbook. Deploy only within existing authorization and access. Treat a required production approval as pending until a named authorized person gives it; a generated checklist is not approval. After deployment, verify version and health using observed evidence. If deployment is unavailable, leave a release-ready handoff rather than claiming success.
