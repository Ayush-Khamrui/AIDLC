#!/usr/bin/env python3
"""Install or safely upgrade AIDLC skills in a repository."""

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
DESTINATIONS = {"codex": Path(".agents/skills"), "copilot": Path(".github/skills"), "claude": Path(".claude/skills")}
INSTRUCTIONS = {
    "codex": (ROOT / "templates/workflow.md", Path("AGENTS.md")),
    "copilot": (ROOT / "templates/workflow.md", Path(".github/copilot-instructions.md")),
    "claude": (ROOT / "templates/workflow.md", Path("CLAUDE.md")),
}
MARKER = ".aidlc-managed.json"
START = "<!-- AIDLC:START -->"
END = "<!-- AIDLC:END -->"


def hashes(folder: Path) -> dict[str, str]:
    return {
        str(path.relative_to(folder)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(folder.rglob("*"))
        if path.is_file() and path.name != MARKER
        and "__pycache__" not in path.parts and path.suffix != ".pyc"
    }


def is_unmodified_managed_skill(folder: Path) -> bool:
    marker = folder / MARKER
    try:
        return json.loads(marker.read_text(encoding="utf-8"))["files"] == hashes(folder)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def write_skill(source: Path, destination: Path, upgrade: bool) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".aidlc-stage-") as stage_dir:
        staged = Path(stage_dir) / source.name
        shutil.copytree(source, staged, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        (staged / MARKER).write_text(json.dumps({"files": hashes(staged)}, indent=2) + "\n")
        if upgrade:
            backup = Path(stage_dir) / "previous"
            destination.rename(backup)
            try:
                staged.rename(destination)
            except OSError:
                backup.rename(destination)
                raise
        else:
            staged.rename(destination)


def instruction_text(source: Path, destination: Path, upgrade: bool) -> str:
    block = f"{START}\n{source.read_text(encoding='utf-8').strip()}\n{END}\n"
    if not destination.exists():
        return block
    current = destination.read_text(encoding="utf-8")
    starts, ends = current.count(START), current.count(END)
    if starts == ends == 0:
        return current.rstrip("\n") + "\n\n" + block
    if starts != 1 or ends != 1 or current.index(END) < current.index(START):
        raise ValueError(f"Malformed AIDLC markers in {destination}")
    if not upgrade:
        raise ValueError(f"AIDLC instructions already installed: {destination}; use --upgrade")
    before, remainder = current.split(START, 1)
    _, after = remainder.split(END, 1)
    return before + block.rstrip("\n") + after


def without_instruction_block(destination: Path) -> str | None:
    if not destination.exists():
        return None
    current = destination.read_text(encoding="utf-8")
    starts, ends = current.count(START), current.count(END)
    if starts == ends == 0:
        return None
    if starts != 1 or ends != 1 or current.index(END) < current.index(START):
        raise ValueError(f"Malformed AIDLC markers in {destination}")
    before, remainder = current.split(START, 1)
    _, after = remainder.split(END, 1)
    return before + after


def install(
    target: Path, agents: list[str], include_instructions: bool,
    upgrade: bool = False, dry_run: bool = False, uninstall: bool = False,
) -> int:
    if not target.is_dir():
        print(f"Target is not a directory: {target}", file=sys.stderr)
        return 2
    actions = []
    conflicts = []
    for agent in agents:
        source_names = {skill.name for skill in SKILLS.iterdir() if skill.is_dir()}
        skills_home = target / DESTINATIONS[agent]
        for skill in sorted(SKILLS.iterdir()):
            if not skill.is_dir():
                continue
            destination = target / DESTINATIONS[agent] / skill.name
            if uninstall:
                if destination.exists():
                    if is_unmodified_managed_skill(destination):
                        actions.append(("remove_skill", skill, destination, None))
                    else:
                        conflicts.append(destination)
            elif destination.exists() and not (upgrade and is_unmodified_managed_skill(destination)):
                conflicts.append(destination)
            else:
                actions.append(("skill", skill, destination, None))
        if upgrade or uninstall:
            for destination in sorted(skills_home.iterdir()) if skills_home.is_dir() else []:
                if not destination.is_dir() or destination.name in source_names or not (destination / MARKER).exists():
                    continue
                if is_unmodified_managed_skill(destination):
                    actions.append(("remove_skill", destination, destination, None))
                else:
                    conflicts.append(destination)
        if include_instructions:
            source, relative = INSTRUCTIONS[agent]
            destination = target / relative
            try:
                if uninstall:
                    content = without_instruction_block(destination)
                    if content is not None:
                        actions.append(("remove_instructions", source, destination, content))
                else:
                    content = instruction_text(source, destination, upgrade)
                    actions.append(("instructions", source, destination, content))
            except (OSError, ValueError) as error:
                conflicts.append(str(error))
    if conflicts:
        print("Conflicts; nothing installed:", file=sys.stderr)
        for conflict in conflicts:
            print(f"  {conflict}", file=sys.stderr)
        print("Locally edited skills require manual merge; --upgrade only replaces unmodified AIDLC skills.", file=sys.stderr)
        return 1
    for kind, source, destination, content in actions:
        verb = "Remove" if kind.startswith("remove_") else ("Update" if destination.exists() else "Add")
        print(f"{verb}: {destination}")
        if dry_run:
            continue
        if kind == "skill":
            write_skill(source, destination, destination.exists())
        elif kind == "remove_skill":
            shutil.rmtree(destination)
        elif kind == "remove_instructions":
            if content.strip():
                destination.write_text(content, encoding="utf-8")
            else:
                destination.unlink()
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(content, encoding="utf-8")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=Path, required=True, help="Existing destination repository")
    parser.add_argument("--agent", choices=[*DESTINATIONS, "all"], required=True)
    parser.add_argument("--instructions", action="store_true", help="Add/update a marked block in repository instructions")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--upgrade", action="store_true", help="Replace unmodified AIDLC skills and marked instructions")
    mode.add_argument("--uninstall", action="store_true", help="Remove unmodified AIDLC skills and marked instructions")
    parser.add_argument("--dry-run", action="store_true", help="Show changes without writing")
    args = parser.parse_args()
    agents = list(DESTINATIONS) if args.agent == "all" else [args.agent]
    return install(args.target.resolve(), agents, args.instructions, args.upgrade, args.dry_run, args.uninstall)


if __name__ == "__main__":
    raise SystemExit(main())
