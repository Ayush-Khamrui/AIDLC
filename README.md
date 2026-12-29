# AIDLC

AIDLC helps your AI coding agent take a software change from plan to delivery. It keeps small fixes focused, records progress so you can resume in another chat, and pauses for required approvals.

## What happens when a task is interrupted?

```mermaid
flowchart LR
    A[Task] --> B[Select workflow] --> C[Record progress and evidence] --> D[Review]
    C --> E[Check saved state] --> F[Recover interrupted write] --> C
```

For a multi-repository change, check each changed repository before closing the task. [Workspace tests](tests/test_workspace.py) exercise skipped reviews, incorrect repository bindings and recovery after failed writes. The saved evidence lets a second engineer inspect which checks ran before resuming work.

Run `python3 -m unittest discover -s tests` from the repository root. The suite covers 22 cases. Before rolling out a shared workflow, try it in a disposable checkout and rehearse recovery after a failed save.

## Get started

Install AIDLC into your project with Git and Python 3.10+:

```bash
git clone https://github.com/Ayush-Khamrui/AIDLC.git
python3 AIDLC/scripts/install.py --target /path/to/your/project --agent codex --instructions
```

Use `claude` for Claude Code or `copilot` for GitHub Copilot. For ChatGPT, follow the [project setup instructions](chatgpt/INSTRUCTIONS.md).

Open a new chat in your project and ask:

> Use aidlc-run to fix the checkout timeout end to end.

## Work across repositories

Install AIDLC once in a coordination folder and open your agent there. Give it local checkout paths or GitHub repository names:

> Use aidlc-onboard for `web=/work/web` and `api=your-org/api`, then use aidlc-run to update checkout across both.

Onboarding creates a shared repository list and agent profiles for the manager and each repository. Cloning by GitHub name requires a signed-in `gh` CLI. To resume on a different machine, run `workspace.py bind` with the same repository IDs and your local paths.

## How it works

AIDLC picks a workflow based on the task. A small fix goes through planning, coding, testing, and review. Larger changes can include design, deployment, and operational checks. Each task saves its progress, evidence, and approval decisions under `.aidlc/tasks/`.

- **Team rules** — Keep them in your usual agent instructions and project skills. Register a shared policy with `aidlc-onboard` or define a custom workflow in `.aidlc/profiles.json`.
- **Verify or recover a task** — Run `workspace.py check <status.json>`. If it reports an interrupted save, run `workspace.py recover <status.json>`. The script is in [skills/aidlc-run/scripts](skills/aidlc-run/scripts/).
- **Upgrade or remove** — Rerun the install command with `--upgrade` or `--uninstall`. Add `--dry-run` to preview changes.

Claude Code also supports loading AIDLC directly with `claude --plugin-dir /path/to/AIDLC`.

[Workflow skill](skills/aidlc-run/SKILL.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE)
