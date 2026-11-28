# Multi-repository handoff

Use one task record in a coordination workspace for the business change. Each repository retains its own checkout, instructions, tests, branch, PR, and deployment process. The record is a handoff index, not an approval system or a substitute for the source of truth.

1. Initialize the record with `python3 scripts/workspace.py init --workspace <coordination-directory> --task <id> --repo name=/absolute/path` from the `aidlc-run` skill directory. Repeat `--repo` and optional `--policy` as needed. The script records each checkout's initial commit.
2. For each repository, fill `role`, `languages`, `change_ref`, and observed `checks`. Add a `dependency_edges` item with `from`, `to`, `contract`, and `evidence` for each material cross-repository link. `evidence` should point to code, schema, API definition, event contract, or a verified graph query. Keep inferred links explicitly provisional in the evidence text until confirmed.
3. Update both the overall and per-repository stage statuses after work, using `pending`, `in_progress`, `done`, `blocked`, `pending_approval`, or `not_applicable`. An overall stage is `done` only after all affected repositories have completed it. A `done` stage needs an evidence link or path. A `not_applicable` stage needs a reason. Record approval `actor` and `evidence` only after a real authorized decision; if none is required, use `not_required` with the reason in the stage or task notes.
4. Keep `next_action` concrete enough for a fresh chat to resume. Before changing code after a pause, compare recorded `head` commits and `change_ref` values with the current checkouts; re-evaluate any changed contracts or checks.
5. Verify backward and forward compatibility at repository boundaries. Record integration test results and promote changes in dependency order. Do not mark the business change complete from one repository's green CI alone.

Run `python3 scripts/workspace.py check <status.json>` after editing. This checks record structure and evidence fields; it cannot verify that a human approval is authentic or that a referenced check passed.
