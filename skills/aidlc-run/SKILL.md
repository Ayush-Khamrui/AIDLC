---
name: aidlc-run
description: Carry a software task through planning, design, build, test, review, deployment, and operations with appropriate human checkpoints. Use for end-to-end feature work, fixes, and releases; scale stages to the task.
---

# AIDLC run

Own the user's requested outcome through the last stage that is possible in the current environment. The seven stages are a coverage map, not seven mandatory documents. A small fix may need a short plan and existing design; a new service needs more detail. Do not invent a product owner, tech lead, or release manager when none exists.

1. **Plan / triage:** Read the request, repository rules, existing code, tests, and relevant issue context. State the outcome, scope, acceptance criteria, dependencies, and open decisions. Ask only for decisions that change the outcome and cannot be inferred. Obtain scope approval when the organization requires it or scope is materially uncertain.
2. **Design / architecture:** Choose the smallest viable change, map affected components and dependencies, note migration or rollback needs, and record meaningful tradeoffs. Seek design signoff when required by the team or the change is architectural. Do not claim signoff from silence.
3. **Build / coding:** Implement the approved scope. Keep changes reviewable. Open a PR only when requested, established by the repository workflow, or already authorized; otherwise present the local diff.
4. **Test / QA:** Run focused tests and relevant existing checks. Add tests for changed behavior where they give real confidence. Repair failures caused by the change and rerun affected checks. Bound retries: after two unsuccessful repair cycles on the same failure, diagnose and report the blocker instead of looping indefinitely.
5. **Review:** Inspect the diff for correctness, security, data handling, compatibility, and acceptance criteria. Address actionable findings. A self-review is evidence, never a substitute for an independent human approval when the workflow requires one.
6. **Deploy / release:** Prepare release notes, rollout, health signals, and rollback. Promote to production only with the applicable authorization and environment access. If a release approval is required, stop at a concrete release candidate and request it.
7. **Operate / SRE:** Verify the deployed behavior and health indicators, monitor within the available session, document incidents and follow-up work. Feed observed defects back into triage. Do not claim ongoing monitoring after the session ends unless a real monitor or automation was configured.

At each handoff, record what changed, where the artifact is, what evidence was observed, and what remains blocked. Distinguish `done`, `pending approval`, `blocked`, and `not applicable`. Never mark a stage done merely because it was described. Continue through later stages when the required inputs and authorization already exist.

Use the stage skills when the task benefits from a focused pass: `aidlc-plan`, `aidlc-design`, `aidlc-build`, `aidlc-test`, `aidlc-review`, `aidlc-release`, and `aidlc-operate`. Their names denote responsibilities, not a requirement to spawn agents. If the tool lacks code, deployment, telemetry, or connector access, produce the concrete artifact possible and state the precise limit.
