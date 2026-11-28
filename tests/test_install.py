import contextlib
import importlib.util
import io
import shutil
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
                self.assertEqual(len(list((target / skills_dir).glob("*/SKILL.md"))), 12)
                self.assertTrue((target / skills_dir / "aidlc-run/scripts/workspace.py").is_file())
            for file in ("AGENTS.md", "CLAUDE.md", ".github/copilot-instructions.md"):
                self.assertTrue((target / file).is_file())

    def test_preserves_existing_instructions_and_upgrades_managed_skills(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            existing = target / "AGENTS.md"
            existing.write_text("keep this\n")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(INSTALLER.install(target, ["codex"], True), 0)
            self.assertIn("keep this", existing.read_text())
            self.assertIn(INSTALLER.START, existing.read_text())
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(INSTALLER.install(target, ["codex"], True, upgrade=True), 0)
            self.assertEqual(existing.read_text().count(INSTALLER.START), 1)
            self.assertTrue(existing.read_text().startswith("keep this\n"))

    def test_conflict_prevents_partial_install_or_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            existing = target / ".agents/skills/aidlc-build/SKILL.md"
            existing.parent.mkdir(parents=True)
            existing.write_text("custom skill\n")
            with contextlib.redirect_stderr(io.StringIO()):
                result = INSTALLER.install(target, ["codex"], True, upgrade=True)
            self.assertEqual(result, 1)
            self.assertEqual(existing.read_text(), "custom skill\n")
            self.assertFalse((target / "AGENTS.md").exists())
            self.assertFalse((target / ".agents/skills/aidlc-run").exists())

    def test_dry_run_and_edited_skill_protection(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(INSTALLER.install(target, ["claude"], True, dry_run=True), 0)
            self.assertFalse((target / ".claude").exists())
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(INSTALLER.install(target, ["claude"], True), 0)
            skill = target / ".claude/skills/aidlc-build/SKILL.md"
            skill.write_text(skill.read_text() + "\nlocal edit\n")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(INSTALLER.install(target, ["claude"], True, upgrade=True), 1)
            self.assertIn("local edit", skill.read_text())

    def test_uninstall_removes_only_managed_content(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            instructions = target / "AGENTS.md"
            instructions.write_text("Company policy stays.\n")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(INSTALLER.install(target, ["codex"], True), 0)
                self.assertEqual(INSTALLER.install(target, ["codex"], True,
                                                   dry_run=True, uninstall=True), 0)
            self.assertTrue((target / ".agents/skills/aidlc-run").exists())
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(INSTALLER.install(target, ["codex"], True, uninstall=True), 0)
            self.assertFalse((target / ".agents/skills/aidlc-run").exists())
            self.assertIn("Company policy stays.", instructions.read_text())
            self.assertNotIn(INSTALLER.START, instructions.read_text())

    def test_upgrade_removes_obsolete_managed_skill(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(INSTALLER.install(target, ["codex"], False), 0)
            skills_home = target / ".agents/skills"
            obsolete = skills_home / "aidlc-obsolete"
            shutil.copytree(skills_home / "aidlc-build", obsolete)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(INSTALLER.install(target, ["codex"], False, upgrade=True), 0)
            self.assertFalse(obsolete.exists())


if __name__ == "__main__":
    unittest.main()
