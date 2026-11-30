#!/usr/bin/env python3
"""Onboard repositories and maintain portable AIDLC task records."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


STAGES = ("plan", "design", "build", "test", "review", "deploy", "operate")
PROFILES = {
    "focused": ("plan", "build", "test", "review"),
    "standard": ("plan", "design", "build", "test", "review"),
    "release": ("plan", "review", "deploy", "operate"),
    "full": STAGES,
}
APPROVAL_STAGES = {"plan": "scope", "design": "design", "review": "pull_request", "deploy": "production"}
STAGE_STATUSES = {"pending", "in_progress", "done", "blocked", "pending_approval", "not_applicable"}
APPROVAL_STATUSES = {"pending", "approved", "rejected", "not_required"}
IDENTIFIER = re.compile(r"^[a-z][a-z0-9-]*$")
GITHUB_REPO = re.compile(
    r"^(?:https://github\.com/|git@github\.com:)?([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)
PLACEHOLDERS = {"tbd", "todo", "n/a", "na", "none", "placeholder", "approved", "yes", "pending"}
LANGUAGES = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript",
    ".tsx": "TypeScript", ".go": "Go", ".java": "Java", ".kt": "Kotlin",
    ".rs": "Rust", ".rb": "Ruby", ".cs": "C#", ".cpp": "C++", ".c": "C",
    ".swift": "Swift", ".php": "PHP", ".scala": "Scala", ".sql": "SQL",
}
MANIFESTS = ("package.json", "pyproject.toml", "requirements.txt", "go.mod", "pom.xml",
             "build.gradle", "Cargo.toml", "Gemfile", "composer.json", "Dockerfile")
INSTRUCTIONS = ("AGENTS.md", "CLAUDE.md", ".github/copilot-instructions.md")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def fresh_stages(profile: str | None = None, included: tuple[str, ...] | None = None) -> dict:
    return {
        stage: {"status": "pending" if included is None or stage in included else "not_applicable",
                "evidence": [], "reason": "" if included is None or stage in included
                else f"Excluded by the {profile} task profile"}
        for stage in STAGES
    }


def profile_stages(workspace: Path, profile: str) -> tuple[str, ...]:
    profiles = dict(PROFILES)
    custom = workspace / ".aidlc/profiles.json"
    if custom.exists():
        value = json.loads(custom.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise ValueError(".aidlc/profiles.json must be an object of profile names to stage lists")
        for name, stages in value.items():
            if not isinstance(name, str) or not IDENTIFIER.fullmatch(name) or name in PROFILES:
                raise ValueError(f"Invalid or reserved profile name: {name}")
            if not isinstance(stages, list) or not stages or len(stages) != len(set(stages)) or any(
                stage not in STAGES for stage in stages
            ) or stages != [stage for stage in STAGES if stage in stages] or "plan" not in stages:
                raise ValueError(f"Invalid stage route for profile: {name}")
            profiles[name] = tuple(stages)
    if profile not in profiles:
        raise ValueError(f"Unknown profile: {profile}; choose {', '.join(profiles)}")
    return profiles[profile]


def git_output(path: Path, *arguments: str) -> str:
    result = subprocess.run(["git", "-C", str(path), *arguments], capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f"Not an accessible Git repository: {path}")
    return result.stdout.strip()


def checked_repo(path_text: str) -> Path:
    path = Path(path_text).expanduser().resolve()
    if not path.is_dir():
        raise ValueError(f"Repository path does not exist: {path}")
    root = Path(git_output(path, "rev-parse", "--show-toplevel")).resolve()
    if root != path:
        raise ValueError(f"Use the Git repository root: {root}")
    return path


def named_paths(items: list[str], kind: str) -> dict[str, Path]:
    result = {}
    for item in items:
        name, separator, raw_path = item.partition("=")
        if not separator or not IDENTIFIER.fullmatch(name) or name in result:
            raise ValueError(f"Use unique {kind} id=path: {item}")
        path = checked_repo(raw_path) if kind == "repository" else Path(raw_path).expanduser().resolve()
        if kind == "policy" and not path.is_file():
            raise ValueError(f"Policy file does not exist: {path}")
        result[name] = path
    return result


def github_slug(value: str) -> str | None:
    match = GITHUB_REPO.fullmatch(value)
    return f"{match.group(1)}/{match.group(2)}".lower() if match else None


def origin_slug(path: Path) -> str | None:
    try:
        return github_slug(git_output(path, "remote", "get-url", "origin"))
    except ValueError:
        return None


def repository_identity_error(path: Path, descriptor: dict) -> str | None:
    expected = descriptor.get("github_repo")
    if expected:
        return None if origin_slug(path) == expected else f"GitHub origin does not match {expected}"
    head = descriptor.get("head")
    try:
        git_output(path, "cat-file", "-e", f"{head}^{{commit}}")
    except ValueError:
        return "onboarding commit is absent from this checkout"
    return None


def named_repositories(items: list[str], workspace: Path) -> tuple[dict[str, Path], dict[str, str]]:
    paths, sources = {}, {}
    for item in items:
        repo_id, separator, raw_source = item.partition("=")
        if repo_id == "manager":
            raise ValueError("Repository ID 'manager' is reserved for the generated manager agent")
        if not separator or not IDENTIFIER.fullmatch(repo_id) or repo_id in paths:
            raise ValueError(f"Use unique repository id=path-or-GitHub-repo: {item}")
        local = Path(raw_source).expanduser()
        if local.is_dir():
            paths[repo_id] = checked_repo(str(local))
            continue
        slug = github_slug(raw_source)
        if not slug:
            raise ValueError(f"Repository is not a local checkout or GitHub owner/repo: {raw_source}")
        destination = workspace / "repos" / repo_id
        if destination.exists():
            existing = checked_repo(str(destination))
            remote = github_slug(git_output(existing, "remote", "get-url", "origin"))
            if remote != slug:
                raise ValueError(f"Clone destination belongs to another repository: {destination}")
        paths[repo_id] = destination
        sources[repo_id] = slug
    for repo_id, slug in sources.items():
        destination = paths[repo_id]
        if destination.exists():
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        clone_github(slug, destination)
        checked_repo(str(destination))
    return paths, sources


def clone_github(slug: str, destination: Path) -> None:
    try:
        result = subprocess.run(["gh", "repo", "clone", slug, str(destination)],
                                capture_output=True, text=True)
    except FileNotFoundError as error:
        raise ValueError("GitHub CLI (gh) is required to clone repository URLs") from error
    if result.returncode:
        raise ValueError(f"Could not clone {slug}; check GitHub access and {destination}")


def relative_or_none(workspace: Path, path: Path) -> str | None:
    try:
        return str(path.relative_to(workspace)) or "."
    except ValueError:
        return None


def scan_repo(path: Path) -> dict:
    names = git_output(path, "ls-files", "-z").split("\0")
    counts = Counter(LANGUAGES[Path(name).suffix.lower()] for name in names
                     if Path(name).suffix.lower() in LANGUAGES)
    return {
        "languages": [name for name, _ in counts.most_common(5)],
        "manifests": [name for name in MANIFESTS if (path / name).is_file()],
        "instructions": [name for name in INSTRUCTIONS if (path / name).is_file()],
        "head": git_output(path, "rev-parse", "HEAD"),
    }


def manager_prompt(repo_ids: list[str]) -> str:
    return (
        f"Act as the AIDLC manager for repositories {', '.join(repo_ids)}. Read .aidlc/workspace.json "
        "and the current .aidlc/tasks/<task-id>/status.json. Resolve local checkouts through "
        ".aidlc/local.json when needed. Use aidlc-run and aidlc-map. Delegate bounded, independent "
        "repository work to the matching aidlc repo agent when this host supports delegation; "
        "otherwise work sequentially. Never send two agents to edit the same checkout concurrently. "
        "Verify cross-repository contracts and integration checks, update the task record after "
        "handoffs, and retain all human approval gates. Do not treat generated profiles as access grants."
    )


def repo_prompt(repo_id: str, languages: list[str], manifests: list[str]) -> str:
    return (
        f"You are the AIDLC specialist for repository {repo_id}. The onboarding scan found "
        f"languages {', '.join(languages) or 'unknown'} and manifests {', '.join(manifests) or 'none'}; "
        "recheck these before relying on them. Read .aidlc/workspace.json, "
        f"the current task record, and the local binding for {repo_id}. Inspect that repository's "
        "own instructions, skills, build manifests, and relevant code before acting. Change only "
        "your assigned repository unless the manager explicitly expands scope. Return concise "
        "findings, contract impacts, changed paths, test commands and observed results. Keep code "
        "minimal. Never claim another repository's checks or a human approval."
    )


def agent_files(workspace: Path, platform: str, repositories: list[dict]) -> dict[Path, str]:
    files = {}
    names = set()
    repo_ids = [repo["id"] for repo in repositories]
    roles = [("manager", "Coordinate the AIDLC task across repositories", manager_prompt(repo_ids))]
    roles += [
        (repo["id"], f"Work on AIDLC repository {repo['id']}",
         repo_prompt(repo["id"], repo["languages"], repo["manifests"]))
        for repo in repositories
    ]
    for role, description, prompt in roles:
        name = "aidlc_" + role.replace("-", "_")
        if name in names:
            raise ValueError(f"Agent profile name collides: {name}")
        names.add(name)
        if platform in {"codex", "all"}:
            files[workspace / ".codex/agents" / f"{name}.toml"] = (
                f"name = {json.dumps(name)}\n"
                f"description = {json.dumps(description)}\n"
                f"developer_instructions = {json.dumps(prompt)}\n"
            )
        if platform in {"claude", "all"}:
            files[workspace / ".claude/agents" / f"{name}.md"] = (
                f"---\nname: {name}\ndescription: {description}\n---\n\n{prompt}\n"
            )
        if platform in {"copilot", "all"}:
            files[workspace / ".github/agents" / f"{name}.agent.md"] = (
                f"---\nname: {name}\ndescription: {description}\n---\n\n{prompt}\n"
            )
    return files


def save_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as output:
        json.dump(value, output, indent=2)
        output.write("\n")


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def digest(value: dict) -> str:
    return sha256_text(json.dumps(value, sort_keys=True, separators=(",", ":")))


def audit_path(record_path: Path) -> Path:
    return record_path.parent / "audit.jsonl"


def pending_path(record_path: Path) -> Path:
    return record_path.parent / "pending-transition.json"


def read_audit(record_path: Path) -> list[dict]:
    path = audit_path(record_path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def make_audit_event(record_path: Path, action: str, details: dict, record: dict) -> dict:
    events = read_audit(record_path)
    event = {"seq": len(events) + 1, "at": now(), "action": action,
             "details": details, "state_hash": digest(record),
             "previous_hash": events[-1]["hash"] if events else ""}
    event["hash"] = digest(event)
    return event


def append_prepared_event(record_path: Path, event: dict) -> None:
    events = read_audit(record_path)
    if event["seq"] != len(events) + 1 or event["previous_hash"] != (events[-1]["hash"] if events else ""):
        raise ValueError("Audit history changed before this transition could be saved")
    with audit_path(record_path).open("a", encoding="utf-8") as output:
        output.write(json.dumps(event, sort_keys=True) + "\n")
        output.flush()
        os.fsync(output.fileno())


def append_audit(record_path: Path, action: str, details: dict, record: dict) -> None:
    append_prepared_event(record_path, make_audit_event(record_path, action, details, record))


def validate_audit(record_path: Path, record: dict) -> list[str]:
    if record.get("schema_version") != 3:
        return ["Audited task record cannot be downgraded"] if audit_path(record_path).exists() else []
    try:
        events = read_audit(record_path)
        if not events:
            return ["Audit log is missing or empty"]
        previous = ""
        for index, event in enumerate(events, 1):
            if event.get("seq") != index or event.get("previous_hash") != previous:
                return [f"Audit sequence or chain is broken at event {index}"]
            actual_hash = event.get("hash")
            if actual_hash != digest({key: value for key, value in event.items() if key != "hash"}):
                return [f"Audit event {index} was modified"]
            previous = actual_hash
        if events[-1].get("state_hash") != digest(record):
            return ["Task record differs from the last audited state; use workflow commands"]
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        return [f"Audit log is unreadable: {error}"]
    return []


def save_transition(record_path: Path, record: dict, action: str, details: dict) -> None:
    errors = validate_record(record)
    if errors:
        raise ValueError("; ".join(errors))
    pending = pending_path(record_path)
    if pending.exists():
        raise ValueError("A transition needs recovery; run workspace.py recover <record>")
    before_hash = digest(json.loads(record_path.read_text(encoding="utf-8")))
    event = make_audit_event(record_path, action, details, record)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=record_path.parent,
                                     prefix=".status-", delete=False) as output:
        temporary = Path(output.name)
        json.dump(record, output, indent=2)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())
    try:
        with pending.open("x", encoding="utf-8") as journal:
            json.dump({"before_hash": before_hash, "after_record": record, "event": event}, journal)
            journal.flush()
            os.fsync(journal.fileno())
        append_prepared_event(record_path, event)
        os.replace(temporary, record_path)
        pending.unlink()
    finally:
        temporary.unlink(missing_ok=True)


def recover_transition(record_path: Path) -> None:
    pending = pending_path(record_path)
    if not pending.is_file():
        raise ValueError("No pending transition to recover")
    transaction = json.loads(pending.read_text(encoding="utf-8"))
    event, target = transaction["event"], transaction["after_record"]
    if event.get("hash") != digest({key: value for key, value in event.items() if key != "hash"}) or (
        event.get("state_hash") != digest(target)
    ):
        raise ValueError("Pending transition is invalid; no files were changed")
    current_record = json.loads(record_path.read_text(encoding="utf-8"))
    current_hash = digest(current_record)
    if current_hash not in {transaction["before_hash"], event["state_hash"]}:
        raise ValueError("Task record changed since the pending transition; no files were changed")
    events = read_audit(record_path)
    if events and events[-1].get("hash") == event["hash"]:
        if events[-1] != event:
            raise ValueError("Pending audit event differs from the stored event")
        audit_errors = validate_audit(record_path, target)
    else:
        audit_errors = validate_audit(record_path, current_record)
    if audit_errors:
        raise ValueError("Existing audit history is invalid: " + "; ".join(audit_errors))
    if not events or events[-1].get("hash") != event["hash"]:
        append_prepared_event(record_path, event)
    if current_hash != event["state_hash"]:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=record_path.parent,
                                         prefix=".status-", delete=False) as output:
            temporary = Path(output.name)
            json.dump(target, output, indent=2)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        try:
            os.replace(temporary, record_path)
        finally:
            temporary.unlink(missing_ok=True)
    pending.unlink()
    errors = check_record(record_path)
    if errors:
        raise ValueError("Recovery completed, but validation failed: " + "; ".join(errors))


def onboard(workspace: Path, repos: list[str], policies: list[str], platform: str = "codex") -> Path:
    workspace = workspace.resolve()
    if not workspace.is_dir():
        raise ValueError(f"Workspace does not exist: {workspace}")
    manifest_path = workspace / ".aidlc/workspace.json"
    local_path = workspace / ".aidlc/local.json"
    if manifest_path.exists() or local_path.exists():
        raise ValueError("Workspace already onboarded; use bind for another machine")
    policy_paths = named_paths(policies, "policy")
    repo_paths, repo_sources = named_repositories(repos, workspace)
    if not repo_paths:
        raise ValueError("At least one --repo id=path-or-GitHub-repo is required")
    manifest = {
        "schema_version": 1,
        "repositories": [
            {"id": repo_id, "relative_path": relative_or_none(workspace, path),
             "github_repo": repo_sources.get(repo_id) or origin_slug(path), **scan_repo(path)}
            for repo_id, path in repo_paths.items()
        ],
        "policies": [
            {"id": policy_id, "relative_path": relative_or_none(workspace, path)}
            for policy_id, path in policy_paths.items()
        ],
    }
    local = {"repositories": {key: str(path) for key, path in repo_paths.items()},
             "policies": {key: str(path) for key, path in policy_paths.items()}}
    profiles = agent_files(workspace, platform, manifest["repositories"])
    manifest["generated_agents"] = [
        {"path": str(path.relative_to(workspace)), "sha256": sha256_text(content)}
        for path, content in profiles.items()
        if not path.exists()
    ]
    conflicts = [path for path, content in profiles.items() if path.exists() and path.read_text() != content]
    if conflicts:
        raise ValueError(f"Existing agent profile differs: {conflicts[0]}")
    ignore = workspace / ".gitignore"
    if ignore.exists() and not ignore.is_file():
        raise ValueError(f"Cannot update .gitignore: {ignore}")
    for path, content in profiles.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(content, encoding="utf-8")
    save_json(manifest_path, manifest)
    save_json(local_path, local)
    local_path.chmod(0o600)
    old_ignore = ignore.read_text(encoding="utf-8") if ignore.exists() else ""
    additions = [line for line in ([".aidlc/local.json"] + (["/repos/"] if repo_sources else []))
                 if line not in old_ignore.splitlines()]
    if additions:
        ignore.write_text(old_ignore.rstrip("\n") + "\n" + "\n".join(additions) + "\n",
                          encoding="utf-8")
    return manifest_path


def cleanup(workspace: Path) -> list[Path]:
    workspace = workspace.resolve()
    manifest_path = workspace / ".aidlc/workspace.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if list((workspace / ".aidlc/tasks").glob("*/status.json")):
        raise ValueError("Task records exist; archive them before removing the workspace manifest")
    profiles = []
    for item in manifest.get("generated_agents", []):
        path = (workspace / item["path"]).resolve()
        if not path.is_relative_to(workspace) or not path.is_file():
            raise ValueError(f"Generated agent profile is missing or outside workspace: {path}")
        if sha256_text(path.read_text(encoding="utf-8")) != item["sha256"]:
            raise ValueError(f"Generated agent profile was edited; merge manually: {path}")
        profiles.append(path)
    for path in profiles:
        path.unlink()
    local_path = workspace / ".aidlc/local.json"
    if local_path.exists():
        local_path.unlink()
    manifest_path.unlink()
    return profiles


def bind(workspace: Path, repos: list[str], policies: list[str]) -> Path:
    manifest = json.loads((workspace / ".aidlc/workspace.json").read_text(encoding="utf-8"))
    repo_paths = named_paths(repos, "repository")
    policy_paths = named_paths(policies, "policy")
    known_repos = {repo["id"] for repo in manifest["repositories"]}
    known_policies = {policy["id"] for policy in manifest["policies"]}
    if not set(repo_paths) <= known_repos or not set(policy_paths) <= known_policies:
        raise ValueError("Binding contains an ID not present in workspace.json")
    catalog = {repo["id"]: repo for repo in manifest["repositories"]}
    for repo_id, path in repo_paths.items():
        mismatch = repository_identity_error(path, catalog[repo_id])
        if mismatch:
            raise ValueError(f"Repository binding has wrong identity: {repo_id}: {mismatch}")
    local_path = workspace / ".aidlc/local.json"
    local = json.loads(local_path.read_text()) if local_path.exists() else {"repositories": {}, "policies": {}}
    local["repositories"].update({key: str(path) for key, path in repo_paths.items()})
    local["policies"].update({key: str(path) for key, path in policy_paths.items()})
    local_path.parent.mkdir(parents=True, exist_ok=True)
    local_path.write_text(json.dumps(local, indent=2) + "\n", encoding="utf-8")
    local_path.chmod(0o600)
    return local_path


def create_record(workspace: Path, task_id: str, request: str, repos: list[str] | None = None,
                  policies: list[str] | None = None, repo_ids: list[str] | None = None,
                  profile: str = "standard") -> Path:
    workspace = workspace.resolve()
    included = profile_stages(workspace, profile)
    if not IDENTIFIER.fullmatch(task_id):
        raise ValueError("Task ID must start with a lowercase letter and contain only letters, digits, and hyphens")
    manifest_path = workspace / ".aidlc/workspace.json"
    if not manifest_path.exists():
        supplied = repos or []
        if not supplied:
            repo = checked_repo(str(workspace))
            repo_id = re.sub(r"[^a-z0-9-]+", "-", repo.name.lower()).strip("-")
            if not repo_id or not repo_id[0].isalpha():
                repo_id = "repo-" + repo_id
            supplied = [f"{repo_id}={repo}"]
        named_policies = [f"policy-{index}={path}" for index, path in enumerate(policies or [], 1)]
        onboard(workspace, supplied, named_policies, platform="none")
    elif repos or policies:
        raise ValueError("Workspace already onboarded; select --repo-id rather than passing paths")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    local_path = workspace / ".aidlc/local.json"
    local = json.loads(local_path.read_text(encoding="utf-8")) if local_path.exists() else {}
    selected = repo_ids or [repo["id"] for repo in manifest["repositories"]]
    catalog = {repo["id"]: repo for repo in manifest["repositories"]}
    if not selected or len(set(selected)) != len(selected) or not set(selected) <= set(catalog):
        raise ValueError("Select unique repository IDs from workspace.json")
    if len(selected) > 1 and "design" not in included:
        raise ValueError("Multi-repository tasks need a profile with design impact analysis")
    current_heads = {}
    for repo_id in selected:
        path = resolve_path(workspace, catalog[repo_id], local, "repositories")
        if not path:
            raise ValueError(f"Repository not bound on this machine: {repo_id}; run workspace.py bind")
        current_heads[repo_id] = git_output(checked_repo(str(path)), "rev-parse", "HEAD")
    record_path = workspace / ".aidlc/tasks" / task_id / "status.json"
    if record_path.exists():
        raise ValueError(f"Task record already exists: {record_path}")
    record = {
        "schema_version": 3, "task_id": task_id, "request": request, "created_at": now(),
        "profile": profile, "included_stages": list(included),
        "repositories": [
            {"id": repo_id, "head": current_heads[repo_id], "role": "", "change_ref": "",
             "checks": [], "stages": fresh_stages(profile, included)} for repo_id in selected
        ],
        "dependency_edges": [],
        "policies": [policy["id"] for policy in manifest["policies"]],
        "stages": fresh_stages(profile, included),
        "approvals": {
            name: {"required": None, "status": "pending", "actor": "", "evidence": "",
                   "recorded_at": "", "reason": ""} for name in APPROVAL_STAGES.values()
        },
        "next_action": "Complete the plan stage and record its evidence.",
    }
    save_json(record_path, record)
    append_audit(record_path, "task_created", {"profile": profile, "repositories": selected}, record)
    return record_path


def meaningful(value: object, minimum: int = 7) -> bool:
    return isinstance(value, str) and len(value.strip()) >= minimum and value.strip().lower() not in PLACEHOLDERS


def machine_specific_reference(value: object) -> bool:
    return isinstance(value, str) and (
        value.startswith(("/", "~")) or bool(re.match(r"^[A-Za-z]:[\\/]", value))
    )


def validate_stages(stages: dict, label: str) -> list[str]:
    errors = []
    for name in STAGES:
        stage = stages.get(name, {})
        status = stage.get("status")
        if status not in STAGE_STATUSES:
            errors.append(f"Invalid {label} {name} status: {status}")
        if status == "done" and not any(meaningful(item) for item in stage.get("evidence", [])):
            errors.append(f"Done stage lacks concrete evidence: {label} {name}")
        if any(machine_specific_reference(item) for item in stage.get("evidence", [])):
            errors.append(f"Stage evidence uses a machine-specific path: {label} {name}")
        if status == "not_applicable" and not meaningful(stage.get("reason"), 12):
            errors.append(f"Skipped stage lacks a concrete reason: {label} {name}")
    return errors


def validate_record(record: dict) -> list[str]:
    errors = []
    if record.get("schema_version") not in {2, 3}:
        errors.append("Unsupported schema_version; expected version 2 or 3")
    if record.get("schema_version") == 3:
        included = record.get("included_stages")
        if not isinstance(included, list) or not included or included != [
            stage for stage in STAGES if stage in included
        ] or len(included) != len(set(included)) or "plan" not in included:
            errors.append("Task profile has an invalid stage route")
        else:
            for stage in STAGES:
                if stage not in included and record.get("stages", {}).get(stage, {}).get("status") != "not_applicable":
                    errors.append(f"Stage outside the task profile is active: {stage}")
    repos = record.get("repositories", [])
    ids = [repo.get("id") for repo in repos]
    if not ids or len(ids) != len(set(ids)) or any(
        not isinstance(value, str) or not IDENTIFIER.fullmatch(value) for value in ids
    ):
        errors.append("repositories must have unique IDs")
    for repo in repos:
        if "path" in repo:
            errors.append(f"Absolute path embedded in task record: {repo.get('id')}")
        if machine_specific_reference(repo.get("change_ref")):
            errors.append(f"Change reference uses a machine-specific path: {repo.get('id')}")
        errors.extend(validate_stages(repo.get("stages", {}), f"repository {repo.get('id')}"))
        if repo.get("change_ref") and repo.get("stages", {}).get("review", {}).get("status") == "not_applicable":
            errors.append(f"Review is required for changed repository: {repo.get('id')}")
    for edge in record.get("dependency_edges", []):
        if edge.get("from") not in ids or edge.get("to") not in ids:
            errors.append(f"Unknown repository in dependency edge: {edge}")
        if not meaningful(edge.get("evidence")):
            errors.append(f"Dependency edge lacks concrete evidence: {edge}")
        if machine_specific_reference(edge.get("evidence")):
            errors.append(f"Dependency edge uses a machine-specific path: {edge}")
    if any(not isinstance(policy, str) or not IDENTIFIER.fullmatch(policy)
           for policy in record.get("policies", [])):
        errors.append("Policies must use portable IDs")
    stages = record.get("stages", {})
    errors.extend(validate_stages(stages, "overall"))
    if len(ids) > 1 and stages.get("design", {}).get("status") == "not_applicable":
        errors.append("Design impact analysis is required for a multi-repository task")
    if any(repo.get("change_ref") for repo in repos) and stages.get("review", {}).get("status") == "not_applicable":
        errors.append("Review is required when code changed")
    for name in STAGES:
        if stages.get(name, {}).get("status") == "done":
            incomplete = [repo.get("id") for repo in repos
                          if repo.get("stages", {}).get(name, {}).get("status") not in {"done", "not_applicable"}]
            if incomplete:
                errors.append(f"Overall {name} is done but repositories are incomplete: {', '.join(incomplete)}")
        if stages.get(name, {}).get("status") == "not_applicable":
            incomplete = [repo.get("id") for repo in repos
                          if repo.get("stages", {}).get(name, {}).get("status") != "not_applicable"]
            if incomplete:
                errors.append(f"Overall {name} is skipped but repositories are active: {', '.join(incomplete)}")
    approvals = record.get("approvals", {})
    for name in APPROVAL_STAGES.values():
        approval = approvals.get(name, {})
        status = approval.get("status")
        if status not in APPROVAL_STATUSES:
            errors.append(f"Invalid {name} approval status: {status}")
        if approval.get("required") not in {True, False, None}:
            errors.append(f"Invalid {name} required value")
        if status == "approved":
            actor = approval.get("actor", "")
            if not meaningful(actor, 3) or actor.strip().lower() in {"ai", "agent", "codex", "claude", "copilot"}:
                errors.append(f"Approved checkpoint lacks a named human actor: {name}")
            if not meaningful(approval.get("evidence"), 10):
                errors.append(f"Approved checkpoint lacks an evidence reference: {name}")
            if machine_specific_reference(approval.get("evidence")):
                errors.append(f"Approval evidence uses a machine-specific path: {name}")
            try:
                stamped = datetime.fromisoformat(approval.get("recorded_at", ""))
                if stamped.tzinfo is None:
                    raise ValueError("timestamp must include a timezone")
            except (TypeError, ValueError):
                errors.append(f"Approved checkpoint lacks recorded_at ISO timestamp: {name}")
        if status == "not_required" and not meaningful(approval.get("reason"), 12):
            errors.append(f"Not-required checkpoint lacks a concrete reason: {name}")
    for stage_name, approval_name in APPROVAL_STAGES.items():
        if stages.get(stage_name, {}).get("status") == "done":
            approval = approvals.get(approval_name, {})
            if approval.get("required") is None:
                errors.append(f"Decide whether {approval_name} approval is required before completing {stage_name}")
            elif approval.get("required") is True and approval.get("status") != "approved":
                errors.append(f"Required {approval_name} approval is missing before completing {stage_name}")
            elif approval.get("required") is False and approval.get("status") != "not_required":
                errors.append(f"Record why {approval_name} approval is not required before completing {stage_name}")
    return errors


def resolve_path(workspace: Path, descriptor: dict, local: dict, kind: str) -> Path | None:
    bound = local.get(kind, {}).get(descriptor["id"])
    if bound:
        return Path(bound).resolve()
    relative = descriptor.get("relative_path")
    if relative is not None:
        candidate = (workspace / relative).resolve()
        if candidate.exists():
            return candidate
    return None


def check_record(record_path: Path) -> list[str]:
    record = json.loads(record_path.read_text(encoding="utf-8"))
    errors = validate_record(record) + validate_audit(record_path, record)
    if pending_path(record_path).exists():
        errors.append("Pending transition needs recovery; run workspace.py recover <record>")
    workspace = record_path.resolve().parents[3]
    manifest = json.loads((workspace / ".aidlc/workspace.json").read_text(encoding="utf-8"))
    local_path = workspace / ".aidlc/local.json"
    local = json.loads(local_path.read_text(encoding="utf-8")) if local_path.exists() else {}
    catalog = {repo["id"]: repo for repo in manifest["repositories"]}
    for repo in record.get("repositories", []):
        descriptor = catalog.get(repo.get("id"))
        if not descriptor:
            errors.append(f"Repository missing from workspace manifest: {repo.get('id')}")
        elif not resolve_path(workspace, descriptor, local, "repositories"):
            errors.append(f"Repository not bound on this machine: {repo['id']}; run workspace.py bind")
        else:
            try:
                path = checked_repo(str(resolve_path(workspace, descriptor, local, "repositories")))
                mismatch = repository_identity_error(path, descriptor)
                if mismatch:
                    errors.append(f"Repository binding has wrong identity: {repo['id']}: {mismatch}")
            except ValueError:
                errors.append(f"Repository binding is not a Git root: {repo['id']}")
    policy_catalog = {policy["id"]: policy for policy in manifest.get("policies", [])}
    for policy_id in record.get("policies", []):
        descriptor = policy_catalog.get(policy_id)
        path = resolve_path(workspace, descriptor, local, "policies") if descriptor else None
        if not path or not path.is_file():
            errors.append(f"Policy not bound on this machine: {policy_id}; run workspace.py bind")
        else:
            try:
                with path.open("rb") as policy_file:
                    policy_file.read(1)
            except OSError:
                errors.append(f"Policy is not readable on this machine: {policy_id}")
    return errors


def load_checked_record(record_path: Path) -> dict:
    errors = check_record(record_path)
    if errors:
        raise ValueError("; ".join(errors))
    record = json.loads(record_path.read_text(encoding="utf-8"))
    if record["schema_version"] != 3:
        raise ValueError("Legacy task records are read-only; start a new task for engine-managed transitions")
    return record


def next_stage(record: dict) -> str | None:
    return next((stage for stage in record["included_stages"]
                 if record["stages"][stage]["status"] not in {"done", "not_applicable"}), None)


def transition_stage(record_path: Path, stage: str, status: str, repo_id: str | None = None,
                     evidence: str = "", reason: str = "") -> dict:
    record = load_checked_record(record_path)
    if stage not in record["included_stages"]:
        raise ValueError(f"Stage {stage} is outside the profile; activate it first")
    if status not in STAGE_STATUSES - {"pending"}:
        raise ValueError(f"Invalid transition target: {status}")
    repository = next((repo for repo in record["repositories"] if repo["id"] == repo_id), None)
    if repo_id and repository is None:
        raise ValueError(f"Unknown repository ID: {repo_id}")
    stages = repository["stages"] if repository else record["stages"]
    current = stages[stage]["status"]
    allowed = {
        "pending": {"in_progress", "not_applicable"},
        "in_progress": {"done", "blocked", "pending_approval", "not_applicable"},
        "pending_approval": {"done", "in_progress", "blocked"},
        "blocked": {"in_progress", "not_applicable"},
    }
    if status not in allowed.get(current, set()):
        raise ValueError(f"Invalid {stage} transition: {current} -> {status}")
    for earlier in record["included_stages"]:
        if earlier == stage:
            break
        if record["stages"][earlier]["status"] not in {"done", "not_applicable"}:
            raise ValueError(f"Complete {earlier} before starting {stage}")
    if status in {"done", "pending_approval"}:
        if evidence:
            stages[stage]["evidence"].append(evidence)
        if not any(meaningful(item) for item in stages[stage]["evidence"]):
            raise ValueError(f"{stage} needs a concrete evidence reference")
    if status == "not_applicable":
        if not meaningful(reason, 12):
            raise ValueError("Skipping a stage needs a concrete reason")
        stages[stage]["reason"] = reason
    if status == "blocked" and not meaningful(reason, 12):
        raise ValueError("Blocking a stage needs a concrete reason")
    stages[stage]["status"] = status
    if not repository:
        record["next_action"] = (f"Continue {stage}: {reason}" if status == "blocked" else
                                 f"Complete {next_stage(record)} and record its evidence."
                                 if next_stage(record) else "Task stages complete; report the outcome.")
    save_transition(record_path, record, "stage_transition",
                    {"stage": stage, "repository": repo_id, "from": current,
                     "to": status, "evidence": evidence, "reason": reason})
    return record


def record_approval(record_path: Path, name: str, required: bool, actor: str = "",
                    evidence: str = "", reason: str = "") -> dict:
    record = load_checked_record(record_path)
    if name not in APPROVAL_STAGES.values():
        raise ValueError(f"Unknown approval checkpoint: {name}")
    if record["approvals"][name]["required"] is not None:
        raise ValueError(f"Approval decision already recorded: {name}")
    record["approvals"][name] = {
        "required": required, "status": "approved" if required else "not_required",
        "actor": actor if required else "", "evidence": evidence if required else "",
        "recorded_at": now() if required else "", "reason": reason if not required else "",
    }
    save_transition(record_path, record, "approval_recorded",
                    {"checkpoint": name, **record["approvals"][name]})
    return record


def activate_stage(record_path: Path, stage: str) -> dict:
    record = load_checked_record(record_path)
    if stage not in STAGES or stage in record["included_stages"]:
        raise ValueError(f"Stage cannot be activated: {stage}")
    if any(record["stages"][later]["status"] not in {"pending", "not_applicable"}
           for later in STAGES[STAGES.index(stage) + 1:]):
        raise ValueError("Cannot activate a stage after later work has started")
    record["included_stages"] = [item for item in STAGES
                                 if item == stage or item in record["included_stages"]]
    for stages in [record["stages"], *(repo["stages"] for repo in record["repositories"])]:
        stages[stage] = {"status": "pending", "evidence": [], "reason": ""}
    record["next_action"] = f"Complete {next_stage(record)} and record its evidence."
    save_transition(record_path, record, "stage_activated", {"stage": stage})
    return record


def reopen_stage(record_path: Path, stage: str, reason: str) -> dict:
    record = load_checked_record(record_path)
    if stage not in record["included_stages"] or not meaningful(reason, 12):
        raise ValueError("Reopening needs an included stage and a concrete reason")
    reopened = [item for item in record["included_stages"] if STAGES.index(item) >= STAGES.index(stage)]
    for stages in [record["stages"], *(repo["stages"] for repo in record["repositories"])]:
        for item in reopened:
            stages[item] = {"status": "pending", "evidence": [], "reason": ""}
    for item in reopened:
        checkpoint = APPROVAL_STAGES.get(item)
        if checkpoint:
            record["approvals"][checkpoint] = {
                "required": None, "status": "pending", "actor": "", "evidence": "",
                "recorded_at": "", "reason": ""}
    record["next_action"] = f"Recheck {stage}: {reason}"
    save_transition(record_path, record, "stage_reopened", {"stage": stage, "reason": reason})
    return record


def update_repository(record_path: Path, repo_id: str, role: str = "", change_ref: str = "",
                      check: str = "") -> dict:
    record = load_checked_record(record_path)
    repository = next((repo for repo in record["repositories"] if repo["id"] == repo_id), None)
    if repository is None:
        raise ValueError(f"Unknown repository ID: {repo_id}")
    if not any((role, change_ref, check)):
        raise ValueError("Supply --role, --change-ref, or --check")
    if role:
        if not meaningful(role, 3):
            raise ValueError("Repository role is too vague")
        repository["role"] = role
    if change_ref:
        if not meaningful(change_ref) or machine_specific_reference(change_ref):
            raise ValueError("Change reference must be a portable PR, commit, or artifact reference")
        if change_ref != repository["change_ref"] and record["stages"]["review"]["status"] == "done":
            raise ValueError("Review is complete; reopen review before recording a new change reference")
        repository["change_ref"] = change_ref
    if check:
        if not meaningful(check) or machine_specific_reference(check):
            raise ValueError("Check must name a portable command or result reference")
        repository["checks"].append(check)
    save_transition(record_path, record, "repository_updated",
                    {"repository": repo_id, "role": role, "change_ref": change_ref, "check": check})
    return record


def add_dependency(record_path: Path, source: str, target: str, contract: str,
                   evidence: str) -> dict:
    record = load_checked_record(record_path)
    ids = {repo["id"] for repo in record["repositories"]}
    if source not in ids or target not in ids or source == target:
        raise ValueError("Dependency must connect two different task repositories")
    if not meaningful(contract) or not meaningful(evidence) or machine_specific_reference(evidence):
        raise ValueError("Dependency needs a contract and portable evidence reference")
    edge = {"from": source, "to": target, "contract": contract, "evidence": evidence}
    record["dependency_edges"].append(edge)
    save_transition(record_path, record, "dependency_added", edge)
    return record


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    onboarding = commands.add_parser("onboard", help="Inspect listed repositories and generate scoped agent profiles")
    onboarding.add_argument("--workspace", type=Path, required=True)
    onboarding.add_argument("--repo", action="append", default=[], help="Repeat id=checkout-path or id=GitHub-owner/repo")
    onboarding.add_argument("--policy", action="append", default=[], help="Repeat id=policy-path")
    onboarding.add_argument("--platform", choices=("codex", "claude", "copilot", "all", "none"), default="codex")
    rebinding = commands.add_parser("bind", help="Bind portable repository IDs to this machine's checkouts")
    rebinding.add_argument("--workspace", type=Path, required=True)
    rebinding.add_argument("--repo", action="append", default=[], help="Repeat id=checkout-path")
    rebinding.add_argument("--policy", action="append", default=[], help="Repeat id=policy-path")
    removing = commands.add_parser("cleanup", help="Remove unedited agent profiles and onboarding files when no task records exist")
    removing.add_argument("--workspace", type=Path, required=True)
    init = commands.add_parser("init", help="Create a task record; auto-onboard the current repo if needed")
    init.add_argument("--workspace", type=Path, default=Path.cwd())
    init.add_argument("--task", required=True)
    init.add_argument("--request", default="")
    init.add_argument("--repo-id", action="append", default=[], help="Select IDs from an onboarded workspace")
    init.add_argument("--repo", action="append", default=[], help="Legacy first-use id=checkout-path")
    init.add_argument("--policy", action="append", default=[], help="Legacy first-use policy path")
    init.add_argument("--profile", default="standard", help="Built-in or workspace-defined task profile")
    check = commands.add_parser("check", help="Validate a task record and local bindings")
    check.add_argument("record", type=Path)
    recover = commands.add_parser("recover", help="Finish an interrupted task record and audit update")
    recover.add_argument("record", type=Path)
    profiles = commands.add_parser("profiles", help="List task profiles and their stage routes")
    profiles.add_argument("--workspace", type=Path, default=Path.cwd())
    next_command = commands.add_parser("next", help="Show the next active stage")
    next_command.add_argument("record", type=Path)
    stage_command = commands.add_parser("stage", help="Make a validated, audited stage transition")
    stage_command.add_argument("record", type=Path)
    stage_command.add_argument("stage", choices=STAGES)
    stage_command.add_argument("status", choices=sorted(STAGE_STATUSES - {"pending"}))
    stage_command.add_argument("--repo-id", help="Update one repository before the overall stage")
    stage_command.add_argument("--evidence", default="", help="Portable artifact or check reference")
    stage_command.add_argument("--reason", default="", help="Reason when blocked or not applicable")
    approval_command = commands.add_parser("approval", help="Record an observed human decision or a not-required reason")
    approval_command.add_argument("record", type=Path)
    approval_command.add_argument("checkpoint", choices=sorted(APPROVAL_STAGES.values()))
    approval_command.add_argument("--required", choices=("yes", "no"), required=True)
    approval_command.add_argument("--actor", default="", help="Named human who approved")
    approval_command.add_argument("--evidence", default="", help="Decision or review reference")
    approval_command.add_argument("--reason", default="", help="Why approval is not required")
    activate = commands.add_parser("activate", help="Add a skipped profile stage before later work starts")
    activate.add_argument("record", type=Path)
    activate.add_argument("stage", choices=STAGES)
    reopen = commands.add_parser("reopen", help="Reset a stage and later work after a material change")
    reopen.add_argument("record", type=Path)
    reopen.add_argument("stage", choices=STAGES)
    reopen.add_argument("--reason", required=True)
    repository_command = commands.add_parser("repo", help="Record a repository role, change, or check")
    repository_command.add_argument("record", type=Path)
    repository_command.add_argument("repo_id")
    repository_command.add_argument("--role", default="")
    repository_command.add_argument("--change-ref", default="")
    repository_command.add_argument("--check", default="")
    edge_command = commands.add_parser("edge", help="Record a cross-repository dependency")
    edge_command.add_argument("record", type=Path)
    edge_command.add_argument("source")
    edge_command.add_argument("target")
    edge_command.add_argument("--contract", required=True)
    edge_command.add_argument("--evidence", required=True)
    args = parser.parse_args()
    try:
        if args.command == "onboard":
            print(onboard(args.workspace, args.repo, args.policy, args.platform))
        elif args.command == "bind":
            print(bind(args.workspace.resolve(), args.repo, args.policy))
        elif args.command == "cleanup":
            for path in cleanup(args.workspace):
                print(f"Removed: {path}")
        elif args.command == "init":
            print(create_record(args.workspace, args.task, args.request, args.repo, args.policy, args.repo_id, args.profile))
        elif args.command == "profiles":
            names = list(PROFILES)
            custom_path = args.workspace / ".aidlc/profiles.json"
            if custom_path.exists():
                names.extend(json.loads(custom_path.read_text(encoding="utf-8")))
            for name in names:
                print(f"{name}: {', '.join(profile_stages(args.workspace, name))}")
        elif args.command == "next":
            record = load_checked_record(args.record)
            stage = next_stage(record)
            print(f"{stage}: {record['stages'][stage]['status']}" if stage else "Task stages complete")
        elif args.command == "recover":
            recover_transition(args.record)
            print(f"Recovered: {args.record}")
        elif args.command == "stage":
            record = transition_stage(args.record, args.stage, args.status, args.repo_id,
                                      args.evidence, args.reason)
            print(record["next_action"])
        elif args.command == "approval":
            record_approval(args.record, args.checkpoint, args.required == "yes",
                            args.actor, args.evidence, args.reason)
            print(f"Recorded {args.checkpoint} decision")
        elif args.command == "activate":
            record = activate_stage(args.record, args.stage)
            print(record["next_action"])
        elif args.command == "reopen":
            record = reopen_stage(args.record, args.stage, args.reason)
            print(record["next_action"])
        elif args.command == "repo":
            update_repository(args.record, args.repo_id, args.role, args.change_ref, args.check)
            print(f"Recorded repository {args.repo_id}")
        elif args.command == "edge":
            add_dependency(args.record, args.source, args.target, args.contract, args.evidence)
            print(f"Recorded dependency {args.source} -> {args.target}")
        else:
            errors = check_record(args.record)
            for error in errors:
                print(f"ERROR: {error}", file=sys.stderr)
            if errors:
                return 1
            record = json.loads(args.record.read_text(encoding="utf-8"))
            print(f"Task: {record['task_id']}")
            print("Repositories: " + ", ".join(repo["id"] for repo in record["repositories"]))
            print("Next: " + record.get("next_action", ""))
    except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
