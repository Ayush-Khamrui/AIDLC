# AIDLC: end-to-end software delivery skills

This toolkit translates the supplied AI-driven SDLC diagram into reusable agent skills. It covers **Plan → Design → Build → Test → Review → Deploy → Operate**. One orchestration skill (`aidlc-run`) keeps the task moving; seven focused skills support individual stages. Human checkpoints remain actual human decisions. The tools can carry out work only where they have repository, CI, deployment, and telemetry access.

## Install

Clone this repository, then copy the skills into a target repository:

```bash
git clone https://github.com/Ayush-Khamrui/AIDLC.git
python3 AIDLC/scripts/install.py --target /path/to/repository --agent codex --instructions
python3 AIDLC/scripts/install.py --target /path/to/repository --agent copilot --instructions
python3 AIDLC/scripts/install.py --target /path/to/repository --agent claude --instructions
```

`--agent all` installs all three. The installer refuses to overwrite existing skills or instruction files, so merge existing project instructions manually. Restart the agent session after installing. Ask: **“Use aidlc-run to implement [task] end to end.”**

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

The build and test loop is bounded: after two unsuccessful repair cycles for the same failure, diagnose and surface the blocker. A stage can be `not applicable` for a small task. An AI self-review never counts as a human approval. Production promotion and ongoing monitoring require real access, authorization, and evidence.

## Package contents

- `skills/aidlc-run/SKILL.md`: full workflow and handoffs.
- `skills/aidlc-{plan,design,build,test,review,release,operate}/SKILL.md`: focused stage guidance.
- `templates/`: repository instruction adapters.
- `scripts/install.py`: copy skills into agent-specific discovery paths.
- `chatgpt/INSTRUCTIONS.md`: instructions for ChatGPT projects or eligible GPTs.

The diagram is a workflow reference, not a source of authorization. This package does not provision model accounts, CI credentials, deployment access, issue trackers, or a continuously running SRE agent.
