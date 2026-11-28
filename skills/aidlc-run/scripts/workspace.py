#!/usr/bin/env python3
"""Create and inspect a durable AIDLC task record for one or more repositories."""

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


STAGES = ("plan", "design", "build", "test", "review", "deploy", "operate")
APPROVALS = ("scope", "design", "pull_request", "production")
STAGE_STATUSES = {"pending", "in_progress", "done", "blocked", "pending_approval", "not_applicable"}
APPROVAL_STATUSES = {"pending", "approved", "rejected", "not_required"}
IDENTIFIER = re.compile(r"^[a-z][a-z0-9-]*$")


def fresh_stages() -> dict:
    return {stage: {"status": "pending", "evidence": [], "reason": ""} for stage in STAGES}


def git_value(path: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(path), *arguments],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        raise ValueError(f"Not an accessible Git repository: {path}")
    return result.stdout.strip()


def parse_repositories(items: list[str]) -> list[dict]:
    repositories = []
    names = set()
    for item in items:
        name, separator, raw_path = item.partition("=")
        if not separator or not IDENTIFIER.fullmatch(name) or name in names:
            raise ValueError(f"Use a unique repository name=path: {item}")
        path = Path(raw_path).expanduser().resolve()
        if not path.is_dir():
            raise ValueError(f"Repository path does not exist: {path}")
        root = Path(git_value(path, "rev-parse", "--show-toplevel")).resolve()
        if root != path:
            raise ValueError(f"Use the Git repository root, not a subdirectory: {path} (root: {root})")
        names.add(name)
        repositories.append(
            {
                "name": name,
                "path": str(path),
                "head": git_value(path, "rev-parse", "HEAD"),
                "branch": git_value(path, "branch", "--show-current"),
                "role": "",
                "languages": [],
                "change_ref": "",
                "checks": [],
                "stages": fresh_stages(),
            }
        )
    if not repositories:
        raise ValueError("At least one --repo name=path is required")
    return repositories


def create_record(workspace: Path, task_id: str, request: str, repos: list[str], policies: list[str]) -> Path:
    if not IDENTIFIER.fullmatch(task_id):
        raise ValueError("Task ID must be lowercase letters, digits, and hyphens, starting with a letter")
    if not workspace.is_dir():
        raise ValueError(f"Workspace does not exist: {workspace}")
    repositories = parse_repositories(repos)
    policy_paths = []
    for raw_path in policies:
        path = Path(raw_path).expanduser().resolve()
        if not path.is_file():
            raise ValueError(f"Policy file does not exist: {path}")
        policy_paths.append(str(path))
    destination = workspace / ".aidlc" / "tasks" / task_id / "status.json"
    if destination.exists():
        raise ValueError(f"Task record already exists: {destination}")
    record = {
        "schema_version": 1,
        "task_id": task_id,
        "request": request,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "repositories": repositories,
        "dependency_edges": [],
        "policies": policy_paths,
        "stages": fresh_stages(),
        "approvals": {
            name: {"status": "pending", "actor": "", "evidence": ""} for name in APPROVALS
        },
        "next_action": "Map the affected repositories and define acceptance criteria.",
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("x", encoding="utf-8") as output:
        json.dump(record, output, indent=2)
        output.write("\n")
    return destination


def validate_stages(stages: dict, label: str) -> list[str]:
    errors = []
    for name in STAGES:
        stage = stages.get(name, {})
        status = stage.get("status")
        if status not in STAGE_STATUSES:
            errors.append(f"Invalid {label} {name} status: {status}")
        if status == "done" and not stage.get("evidence"):
            errors.append(f"Done stage lacks evidence: {label} {name}")
        if status == "not_applicable" and not stage.get("reason"):
            errors.append(f"Skipped stage lacks a reason: {label} {name}")
    return errors


def validate_record(record: dict) -> list[str]:
    errors = []
    if record.get("schema_version") != 1:
        errors.append("Unsupported schema_version")
    names = {repo.get("name") for repo in record.get("repositories", [])}
    if not names or None in names or len(names) != len(record.get("repositories", [])):
        errors.append("repositories must have unique names")
    for repo in record.get("repositories", []):
        errors.extend(validate_stages(repo.get("stages", {}), f"repository {repo.get('name')}"))
    for edge in record.get("dependency_edges", []):
        if edge.get("from") not in names or edge.get("to") not in names:
            errors.append(f"Unknown repository in dependency edge: {edge}")
        if not edge.get("evidence"):
            errors.append(f"Dependency edge lacks evidence: {edge}")
    errors.extend(validate_stages(record.get("stages", {}), "overall"))
    for name in STAGES:
        if record.get("stages", {}).get(name, {}).get("status") == "done":
            incomplete = [
                repo.get("name") for repo in record.get("repositories", [])
                if repo.get("stages", {}).get(name, {}).get("status") not in {"done", "not_applicable"}
            ]
            if incomplete:
                errors.append(f"Overall {name} is done but repositories are incomplete: {', '.join(incomplete)}")
    approvals = record.get("approvals", {})
    for name in APPROVALS:
        approval = approvals.get(name, {})
        status = approval.get("status")
        if status not in APPROVAL_STATUSES:
            errors.append(f"Invalid {name} approval status: {status}")
        if status == "approved" and (not approval.get("actor") or not approval.get("evidence")):
            errors.append(f"Approved checkpoint lacks actor or evidence: {name}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="Create a task record without changing repositories")
    init.add_argument("--workspace", type=Path, required=True)
    init.add_argument("--task", required=True)
    init.add_argument("--request", default="")
    init.add_argument("--repo", action="append", default=[], help="Repeat name=/absolute/repo/path")
    init.add_argument("--policy", action="append", default=[], help="Optional explicit company/project policy file")
    check = commands.add_parser("check", help="Validate and summarize a task record")
    check.add_argument("record", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "init":
            path = create_record(args.workspace.resolve(), args.task, args.request, args.repo, args.policy)
            print(path)
        else:
            record = json.loads(args.record.read_text(encoding="utf-8"))
            errors = validate_record(record)
            for error in errors:
                print(f"ERROR: {error}", file=sys.stderr)
            if errors:
                return 1
            print(f"Task: {record['task_id']}")
            print("Repositories: " + ", ".join(repo["name"] for repo in record["repositories"]))
            for name in STAGES:
                print(f"{name}: {record['stages'][name]['status']}")
            for repo in record["repositories"]:
                active = ", ".join(
                    f"{name}={repo['stages'][name]['status']}" for name in STAGES
                    if repo["stages"][name]["status"] != "pending"
                )
                print(f"{repo['name']}: {active or 'all stages pending'}")
            print(f"Next: {record.get('next_action', '')}")
    except (ValueError, OSError, json.JSONDecodeError, KeyError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
