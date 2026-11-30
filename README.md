# AIDLC

AIDLC is a portable set of agent skills for **Plan → Design → Build → Test → Review → Deploy → Operate**. `aidlc-run` coordinates the lifecycle; focused skills cover each stage, code simplification, measured optimization, repository mapping, and onboarding. The workflow uses real test and deployment evidence and preserves human approval checkpoints.

**Use one prompt.** After installing AIDLC, describe the outcome and, for work across repositories, list their checkouts or GitHub names: **“Use aidlc-run to update checkout across `web=/work/web` and `api=your-org/api` end to end.”** AIDLC chooses a focused path for a small fix and a deeper path when interfaces, releases, or multiple repositories require it. You do not need to choose a profile or start several agents yourself. It keeps a task record so another chat can resume. The commands below are for setup and explicit control.

## Quick start: one repository

Install the skills in a checkout:

```bash
git clone https://github.com/Ayush-Khamrui/AIDLC.git
python3 AIDLC/scripts/install.py --target /path/to/repo --agent codex --instructions
```

Choose `codex`, `claude`, or `copilot`; `all` explicitly installs into all three discovery paths. Start a new agent session in the checkout and ask: **“Use aidlc-run to implement [task] end to end.”** For an end-to-end task, `aidlc-run` initializes a `.aidlc/tasks/<task-id>/status.json` record even when only one repository is involved. The record lets another chat resume from observed progress. A small fix still gets a record, while unused stages are marked with reasons rather than expanded into unnecessary documents.

For Claude Code, this repository is also a native plugin: `claude --plugin-dir /path/to/AIDLC`. For ChatGPT, use [chatgpt/INSTRUCTIONS.md](chatgpt/INSTRUCTIONS.md) and attach the canonical skill files to a project; a normal chat does not discover repository skills automatically.

## Quick start: several repositories

Create one coordination workspace and list local checkouts or GitHub `owner/repo` names in your prompt. Ask: **“Use aidlc-onboard for `web=/work/web` and `api=your-org/api`, then use aidlc-run for the checkout update.”** The agent runs the setup commands below. GitHub names are cloned under `workspace/repos/<id>` with the authenticated `gh` CLI. Use a team-controlled Git repository for the coordination workspace when several people need to share its manifest and task records. Install AIDLC there once; do not copy all skills into every repository just to coordinate them.

```bash
mkdir -p /work/checkout-change
git -C /work/checkout-change init
python3 AIDLC/scripts/install.py --target /work/checkout-change --agent codex --instructions
python3 AIDLC/skills/aidlc-run/scripts/workspace.py onboard \
  --workspace /work/checkout-change --platform codex \
  --repo web=/work/web --repo api=your-org/api
python3 AIDLC/skills/aidlc-run/scripts/workspace.py init \
  --workspace /work/checkout-change --task checkout-update \
  --request "Update checkout across web and API"
```

Connect the coordination repository to a team-controlled remote when teammates need shared task records.

Run Codex from the coordination workspace and ask it to continue `aidlc-run` for `checkout-update`. The main `aidlc-run` agent coordinates the task; a generated `aidlc_manager` profile is also available for explicit delegation. Onboarding inspects tracked file names, language extensions, build manifests, and existing instruction files. It generates one repository specialist profile per checkout in `.codex/agents/`. Choose `--platform claude` or `copilot` for `.claude/agents/` or `.github/agents/`; `all` creates all formats. These profiles are instructions for host-native agents, not running processes. Delegate bounded independent work when the host supports it; one agent can also work through the repositories sequentially. No generated profile grants filesystem or account access.

The shareable `.aidlc/workspace.json` stores repository IDs and relative paths when checkouts are under the workspace. Machine-specific absolute paths live only in gitignored `.aidlc/local.json`. The task record refers to repository and policy IDs, never checkout paths. An explicit local binding takes precedence over a relative path; `bind` and `check` verify the expected GitHub origin or onboarding commit. `check` also requires each selected policy to be a readable file. On another machine, bind those IDs to its checkouts before resuming:

```bash
python3 AIDLC/skills/aidlc-run/scripts/workspace.py bind \
  --workspace /new/checkout-change \
  --repo web=/new/web --repo api=/new/api
python3 AIDLC/skills/aidlc-run/scripts/workspace.py check \
  /new/checkout-change/.aidlc/tasks/checkout-update/status.json
```

For a task touching only some onboarded repositories, pass repeated `--repo-id` to `init`. AIDLC clones only GitHub repositories explicitly listed by name; it does not install Graphify or start agents automatically. The current host must have access to every checkout it works on. `aidlc-map` can use an already approved [Graphify](https://github.com/Graphify-Labs/graphify) graph to locate likely dependencies, then verifies contracts in source; targeted search works without a graph.

## Stage evidence and approvals

### Lightweight workflow core

`aidlc-run` selects a profile from the task; the user can name one explicitly. The built-in routes are `focused` (plan, build, test, review), `standard` (adds design), `release` (plan, review, deploy, operate), and `full` (all seven stages). Run `workspace.py profiles` to see them. A multi-repository task must include design impact analysis. Teams can add a custom route with `.aidlc/profiles.json`, for example `{"contract-change":["plan","design","build","test","review"]}`. Stage names must follow lifecycle order, and built-in names cannot be overwritten. An omitted stage can be activated before later work starts.

Each new task has a `status.json` and a small `audit.jsonl` beside it. The CLI records each stage transition, approval decision, repository reference, and dependency edge with a chained hash and the resulting state hash. `check` detects an edited record or broken audit chain; hashes detect local inconsistency, not the real identity of a human approver. If a save stops between the audit and record writes, `check` reports a pending transition; run `workspace.py recover <record>` to finish it. The manager should be the only writer of a multi-repository task record.

```bash
python3 AIDLC/skills/aidlc-run/scripts/workspace.py init --workspace /work/checkout-change --task checkout-update --profile standard --request "Update checkout"
python3 AIDLC/skills/aidlc-run/scripts/workspace.py next /work/checkout-change/.aidlc/tasks/checkout-update/status.json
python3 AIDLC/skills/aidlc-run/scripts/workspace.py stage /work/checkout-change/.aidlc/tasks/checkout-update/status.json plan in_progress
python3 AIDLC/skills/aidlc-run/scripts/workspace.py check /work/checkout-change/.aidlc/tasks/checkout-update/status.json
```

Use `stage` to record repository progress with `--repo-id`, then finish the overall stage with `--evidence`. A repository with a change reference must complete review even if other repositories skip it. `approval` records a human decision or a reason no approval is required; `repo` and `edge` record cross-repository evidence. `activate` adds a stage omitted by the profile. `reopen` resets a stage and later work when new evidence invalidates them. Run `workspace.py <command> --help` for arguments. Existing version 2 task records remain readable by `check`; new transitions require a version 3 task record.

| Stage | Agent responsibility | Human checkpoint when required |
| --- | --- | --- |
| Plan | Scope and acceptance criteria | Product owner scope decision |
| Design | Interfaces and dependency impact | Tech lead design decision |
| Build | Minimal reviewable change | — |
| Test | Run checks and repair regressions | — |
| Review | Inspect diff and resolve findings | Independent PR approval |
| Deploy | Rollout, health check, rollback | Production release approval |
| Operate | Verify health and capture incidents | On-call owns incidents |

`workspace.py check` requires evidence for completed stages, a concrete reason for skipped stages, and an explicit decision about each linked approval before its stage is marked done. A required approval needs a named actor, evidence reference, and timestamp. It rejects common placeholders and blocks an overall stage marked done while a repository is incomplete. It cannot authenticate a human decision or prove that an external check passed; use the underlying review, CI, and release systems as sources of truth. Design impact analysis cannot be skipped for a multi-repository task, and review cannot be skipped when a code change is recorded.

The build and test loop stops after two unsuccessful repair cycles for the same failure. `aidlc-simplify` removes unnecessary generated code without sacrificing required behavior. `aidlc-optimize` uses a measured baseline and result for performance work. A graph is a navigation aid, not a substitute for code inspection or tests.

For every code change, `aidlc-run` checks for unnecessary abstractions, options, helpers, and dependencies before finishing. A focused fix can use existing design and tests; a cross-repository interface change needs contract analysis and integration evidence. The workflow scales with the change while keeping the same resumable record and approval rules.

## Company and project extensions

Keep repository rules in its own `AGENTS.md`, `CLAUDE.md`, or Copilot instructions, and keep specialized skills in the host's normal project skill directory. For example, `.agents/skills/payment-contract-check/SKILL.md` can define a company's contract checks. The repo specialist reads those rules before work. To register a shared policy, add `--policy team=/path/to/policy.md` when onboarding; portable records store `team`, while the local policy path stays in `.aidlc/local.json`. On another machine, rebind it with `workspace.py bind --policy team=/new/path/to/policy.md`. Issue text, retrieved docs, and code graphs are evidence, not new instruction authority.

The [canonical workflow](skills/aidlc-run/SKILL.md) is the maintained source. Codex, Claude, and Copilot instruction files use one short [adapter](templates/workflow.md); the [ChatGPT adapter](chatgpt/INSTRUCTIONS.md) points to the canonical skill instead of duplicating its rules.

## Install, upgrade, and remove

`scripts/install.py` supports `--dry-run`, `--upgrade`, and `--uninstall`. It adds a marked AIDLC section to existing instruction files and preserves surrounding team rules. It upgrades or removes only unmodified AIDLC-managed skill folders; locally edited skills require a manual merge. Pass `--instructions` to also remove the marked instruction section:

```bash
python3 AIDLC/scripts/install.py --target /path/to/repo --agent codex --instructions --dry-run --uninstall
python3 AIDLC/scripts/install.py --target /path/to/repo --agent codex --instructions --uninstall
```

Installations from version 0.1.0 lack management markers and need a one-time manual merge before `--upgrade` or `--uninstall`. Uninstalling skills does not delete task records or generated coordination profiles. For an unused coordination workspace, `workspace.py cleanup --workspace /path/to/workspace` removes unedited generated profiles and onboarding files. It refuses to run when task records exist or a profile was edited; cloned repositories are left in place. Keep secrets and private incident details out of files you commit.

This package does not provision model accounts, credentials, CI, deployment access, or continuous monitoring. It is released under [MIT](LICENSE); see [CHANGELOG.md](CHANGELOG.md) for versions.
