---
name: aidlc-onboard
description: Onboard a list of Git repositories into one AIDLC coordination workspace and generate a manager plus one scoped agent profile per repository. Use when a team sets up AIDLC for multiple codebases.
---

# Onboard repositories

Use `aidlc-run/scripts/workspace.py onboard` with a coordination directory and repeated `--repo id=/path/to/checkout` or `--repo id=GitHub-owner/repo`. The latter clones the explicitly listed repository under the coordination workspace using the authenticated GitHub CLI. Read the generated `.aidlc/workspace.json` and agent profiles, then report what was discovered and any missing bindings. The script scans tracked file names, manifests, and instruction file names; it does not infer full architecture or edit the listed repositories. Use `aidlc-map` when the first actual business task needs cross-repository dependencies.

Reserve repository ID `manager` for the generated coordination profile. When binding a checkout on another machine, `bind` checks its GitHub origin or the onboarding commit. Explicit local bindings take precedence over a manifest-relative path.

Choose `--platform codex`, `claude`, or `copilot` for the host the user will run from. `all` generates all three profile formats only when needed. The manager profile coordinates the task; repository profiles keep investigation and implementation scoped. They are instructions for host-native agents, not running processes. Dispatch only bounded independent work when the host supports it and the task benefits; avoid simultaneous edits to one checkout. A single session can also work sequentially.

The portable `.aidlc/workspace.json` contains IDs and relative paths where possible. `.aidlc/local.json` contains machine-specific absolute bindings and is gitignored. A teammate who moves the workspace or uses different checkout paths runs `workspace.py bind` with the same IDs. Never commit `local.json`, credentials, or sensitive policy contents. Keep project and company skills in their normal discovery paths; read them before changing the corresponding repository. Do not replace existing agent profiles or treat generated instructions as permission to access a repository.
