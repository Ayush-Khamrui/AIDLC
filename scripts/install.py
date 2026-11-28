#!/usr/bin/env python3
"""Install the AIDLC skills into another repository without overwriting files."""

import argparse
import shutil
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
DESTINATIONS = {"codex": Path(".agents/skills"), "copilot": Path(".github/skills"), "claude": Path(".claude/skills")}
INSTRUCTIONS = {
    "codex": (ROOT / "templates/AGENTS.md", Path("AGENTS.md")),
    "copilot": (ROOT / "templates/copilot-instructions.md", Path(".github/copilot-instructions.md")),
    "claude": (ROOT / "templates/CLAUDE.md", Path("CLAUDE.md")),
}


def install(target: Path, agents: list[str], include_instructions: bool) -> int:
    if not target.is_dir():
        print(f"Target is not a directory: {target}", file=sys.stderr)
        return 2
    actions = []
    conflicts = []
    for agent in agents:
        for skill in sorted(SKILLS.iterdir()):
            if skill.is_dir():
                destination = target / DESTINATIONS[agent] / skill.name
                (conflicts if destination.exists() else actions).append((skill, destination))
        if include_instructions:
            source, relative = INSTRUCTIONS[agent]
            destination = target / relative
            (conflicts if destination.exists() else actions).append((source, destination))
    if conflicts:
        print("Existing destinations; nothing installed:", file=sys.stderr)
        for _, destination in conflicts:
            print(f"  {destination}", file=sys.stderr)
        print("Merge those files manually or omit --instructions.", file=sys.stderr)
        return 1
    for source, destination in actions:
        destination.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, destination)
        else:
            shutil.copy2(source, destination)
        print(destination)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=Path, required=True, help="Existing destination repository")
    parser.add_argument("--agent", choices=[*DESTINATIONS, "all"], default="all")
    parser.add_argument("--instructions", action="store_true", help="Also copy repository instruction file(s); refuses to overwrite")
    args = parser.parse_args()
    agents = list(DESTINATIONS) if args.agent == "all" else [args.agent]
    return install(args.target.resolve(), agents, args.instructions)


if __name__ == "__main__":
    raise SystemExit(main())
