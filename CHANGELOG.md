# Changelog

## 0.4.1

- Required review for each repository with a recorded change, even when overall review is complete.
- Added recovery for interrupted audit and task-record writes.
- Made explicit repository bindings authoritative and checked repository identity and policy readability.
- Reserved the manager profile name during onboarding.

## 0.4.0

- Added lightweight task profiles, including project-defined routes, with stage activation when scope grows.
- Added validated workflow transitions and a hash-linked audit trail for new task records.
- Added CLI commands for approvals, repository evidence, and cross-repository dependencies.

## 0.3.0

- Added repository onboarding from local checkouts or GitHub names, portable workspace manifests, local rebinding, and host-native manager and repository agent profiles.
- Unified single- and multi-repository task records and strengthened stage and approval validation.
- Added guarded uninstall for managed skills and instruction blocks.
- Replaced duplicated agent instruction templates with one shared adapter and made ChatGPT refer to the canonical skill.

## 0.2.0

- Added `aidlc-simplify`, `aidlc-optimize`, and `aidlc-map` skills.
- Added a resumable multi-repository task record and validation script.
- Added explicit company and project policy extension guidance.
- Renamed the release skill to `aidlc-deploy` to match the lifecycle stage.
- Added guarded skill upgrades, marked instruction blocks, and installer dry runs.
- Added the MIT license.

## 0.1.0

- Initial Claude Code plugin, seven stage skills, orchestration skill, ChatGPT instructions, and cross-agent installer.
