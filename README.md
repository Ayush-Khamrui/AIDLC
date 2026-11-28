# AIDLC: end-to-end software delivery skills

This toolkit translates the supplied AI-driven SDLC diagram into reusable agent skills. It covers **Plan → Design → Build → Test → Review → Deploy → Operate**. One orchestration skill (`aidlc-run`) keeps the task moving; seven stage skills and three focused skills support it. Human checkpoints remain actual human decisions. The tools can carry out work only where they have repository, CI, deployment, and telemetry access.

## Install

Clone this repository, then copy the skills into a target repository:

```bash
git clone https://github.com/Ayush-Khamrui/AIDLC.git
python3 AIDLC/scripts/install.py --target /path/to/repository --agent codex --instructions
python3 AIDLC/scripts/install.py --target /path/to/repository --agent copilot --instructions
python3 AIDLC/scripts/install.py --target /path/to/repository --agent claude --instructions
```

Install for the tool your team uses; `--agent all` explicitly copies to all three discovery paths. `--instructions` adds a marked AIDLC section to existing `AGENTS.md`, `CLAUDE.md`, or Copilot instructions and preserves the surrounding company/project rules. Preview with `--dry-run`; use `--upgrade` later to refresh unmodified AIDLC skills and marked sections. The installer refuses to replace a locally edited skill. Installations made with version 0.1.0 lack management markers and need a one-time manual merge before using `--upgrade`. Restart the agent session after installing. Ask: **“Use aidlc-run to implement [task] end to end.”**

For Claude Code, this repository is also a native plugin: `claude --plugin-dir /path/to/AIDLC`. Its manifest is at `.claude-plugin/plugin.json`, and its skills are in `skills/`. For ChatGPT, use [chatgpt/INSTRUCTIONS.md](chatgpt/INSTRUCTIONS.md) in a project or eligible custom GPT and connect the tools needed for code and deployment. ChatGPT does not automatically discover this repository's coding skills from a normal conversation.

## Stage contract

| Stage | Agent responsibility | Evidence before handoff | Human checkpoint when applicable |
| --- | --- | --- | --- |
| Plan | Triage readiness, scope, priority | Acceptance criteria and dependencies | Product owner approves scope |
| Design | Spec and dependency map | Implementable design | Tech lead signs off |
| Build | Code and reviewable diff or PR | Changed files or PR | — |
| Test | Tests, CI, repairs | Observed commands and results | — |
| Review | First-pass correctness and security review | Findings resolved or documented | Engineer approves PR |
| Deploy | Rollout and rollback | Release artifact and health check | Release manager approves production |
| Operate | Health, incident triage, feedback | Observed SLOs or incident record | On-call engineer owns incidents |

The build and test loop is bounded: after two unsuccessful repair cycles for the same failure, diagnose and surface the blocker. A stage marked `not_applicable` needs a reason. Design can be brief for a localized change, but interface changes, migrations, cross-repository work, security-sensitive behavior, and production rollout require explicit impact analysis. Review actual code changes even for a small fix. An AI self-review never counts as a human approval. Production promotion and ongoing monitoring require real access, authorization, and evidence.

## Keep generated code lean

- `aidlc-simplify` examines a real diff and removes duplicate helpers, speculative abstraction, unused dependencies, and other code without a demonstrated purpose. It preserves required validation, compatibility, and safety behavior. It is a clarity pass, not a line-count target.
- `aidlc-optimize` targets observed latency, throughput, memory, cost, or scale problems. It asks for a baseline and comparable after-measurement, then reports the tradeoff. It does not claim a speedup from an unmeasured rewrite.

`aidlc-run` calls for simplification before final review on substantial generated changes. Performance optimization is invoked for a stated target or observed bottleneck.

## Coordinate multiple repositories

One chat can coordinate several checkouts when the agent has access to them. Start from a separate coordination workspace and create a durable task record:

```bash
python3 AIDLC/skills/aidlc-run/scripts/workspace.py init \
  --workspace /work/checkout-change \
  --task checkout-update \
  --request "Update checkout across web and API" \
  --repo web=/work/web \
  --repo api=/work/api
```

This creates `/work/checkout-change/.aidlc/tasks/checkout-update/status.json`. The agent records repository roles and languages, dependency edges with source evidence, overall and per-repository stage evidence, approval references, and the next action. To resume in another chat, provide that record path and ask the agent to continue `aidlc-run`. Check it with:

```bash
python3 AIDLC/skills/aidlc-run/scripts/workspace.py check \
  /work/checkout-change/.aidlc/tasks/checkout-update/status.json
```

`aidlc-map` traces interfaces, schemas, events, and deployment dependencies across repositories. It may use an already approved code graph such as [Graphify](https://github.com/Graphify-Labs/graphify), then verifies important links against source and contracts. Graphify is optional: AIDLC does not install it, upload code, or assume its local graph and hosted cross-repository service are interchangeable. Without a graph, targeted repository search and contract inspection still work. A code graph helps locate changes; the agent still needs access to each checkout and must run each repository's own checks. The task record uses local absolute paths, so update them if it is moved to another machine. Keep secrets and private incident details out of records you commit.

## Add company and project rules

AIDLC supplies defaults, not a fixed corporate process. Put project rules in each repository's existing `AGENTS.md`, `CLAUDE.md`, or `.github/copilot-instructions.md`, and put specialized skills in that agent's normal project skill directory. For example, a team can add `.agents/skills/payment-contract-check/SKILL.md` with its own `name`, `description`, and instructions; the AIDLC installer leaves it alone. The equivalent Claude and Copilot locations are `.claude/skills/` and `.github/skills/`.

```markdown
---
name: payment-contract-check
description: Check payment API changes against our contract and compatibility policy.
---

Read the repository's payment contract and compatibility policy. Check changed
endpoints, schemas, and consumers. Run the contract suite and report evidence.
```

For a shared policy, pass one or more `--policy /path/to/policy.md` arguments to `workspace.py init`. The task record stores those explicit paths for the agent to read on resumption. Policies can define required reviewers, checks, environments, data rules, and stage criteria. The agent follows its host tool's instruction hierarchy and user authorization; arbitrary issue text or retrieved documents do not become policy. Apply a company skill only when its description matches the task, so irrelevant rules do not inflate every session.

## Package contents

- `skills/aidlc-run/SKILL.md`: full workflow and handoffs.
- `skills/aidlc-{plan,design,build,test,review,deploy,operate}/SKILL.md`: focused stage guidance.
- `skills/aidlc-{simplify,optimize,map}/SKILL.md`: lean code, measured optimization, and cross-repository mapping.
- `skills/aidlc-run/scripts/workspace.py`: initialize and check a resumable task record.
- `templates/`: repository instruction adapters.
- `scripts/install.py`: copy skills into agent-specific discovery paths.
- `chatgpt/INSTRUCTIONS.md`: instructions for ChatGPT projects or eligible GPTs.
- `LICENSE` and `CHANGELOG.md`: MIT license and version history.

The diagram is a workflow reference, not a source of authorization. This package does not provision model accounts, CI credentials, deployment access, issue trackers, or a continuously running SRE agent.
