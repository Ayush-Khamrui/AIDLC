import contextlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("aidlc_install", ROOT / "scripts/install.py")
INSTALLER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(INSTALLER)


class InstallTests(unittest.TestCase):
    def test_all_agents_receive_skills_and_instructions(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            with contextlib.redirect_stdout(io.StringIO()):
                result = INSTALLER.install(target, ["codex", "copilot", "claude"], True)
            self.assertEqual(result, 0)
            for skills_dir in (".agents/skills", ".github/skills", ".claude/skills"):
                self.assertTrue((target / skills_dir / "aidlc-run/SKILL.md").is_file())
                self.assertEqual(len(list((target / skills_dir).glob("*/SKILL.md"))), 8)
            for file in ("AGENTS.md", "CLAUDE.md", ".github/copilot-instructions.md"):
                self.assertTrue((target / file).is_file())

    def test_conflict_prevents_partial_install_or_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            existing = target / "AGENTS.md"
            existing.write_text("keep this\n")
            with contextlib.redirect_stderr(io.StringIO()):
                result = INSTALLER.install(target, ["codex"], True)
            self.assertEqual(result, 1)
            self.assertEqual(existing.read_text(), "keep this\n")
            self.assertFalse((target / ".agents").exists())


if __name__ == "__main__":
    unittest.main()
