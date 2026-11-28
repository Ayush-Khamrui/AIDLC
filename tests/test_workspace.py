import importlib.util
import json
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("aidlc_workspace", ROOT / "skills/aidlc-run/scripts/workspace.py")
WORKSPACE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(WORKSPACE)


def make_repo(path: Path, filename: str = "app.py") -> None:
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    (path / filename).write_text("print('ready')\n")
    subprocess.run(["git", "-C", str(path), "add", "."], check=True)
    subprocess.run(["git", "-C", str(path), "-c", "user.name=Test", "-c",
                    "user.email=test@example.com", "commit", "-q", "-m", "initial"], check=True)


class WorkspaceTests(unittest.TestCase):
    def test_onboard_generates_portable_manifest_and_scoped_agents(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            workspace = root / "coordination"
            workspace.mkdir()
            web, api = root / "web", root / "api"
            make_repo(web, "app.ts")
            make_repo(api)
            manifest_path = WORKSPACE.onboard(workspace, [f"web={web}", f"api={api}"], [], "all")
            manifest = json.loads(manifest_path.read_text())
            self.assertEqual([repo["id"] for repo in manifest["repositories"]], ["web", "api"])
            self.assertEqual(manifest["repositories"][0]["languages"], ["TypeScript"])
            self.assertNotIn(str(root), manifest_path.read_text())
            self.assertIn(".aidlc/local.json", (workspace / ".gitignore").read_text())
            manager = workspace / ".codex/agents/aidlc_manager.toml"
            specialist = workspace / ".codex/agents/aidlc_web.toml"
            self.assertIn("web", tomllib.loads(manager.read_text())["developer_instructions"])
            self.assertIn("TypeScript", tomllib.loads(specialist.read_text())["developer_instructions"])
            self.assertNotIn(str(root), specialist.read_text())
            self.assertTrue((workspace / ".claude/agents/aidlc_web.md").read_text().startswith("---\nname:"))
            self.assertTrue((workspace / ".github/agents/aidlc_web.agent.md").read_text().startswith("---\nname:"))

            record_path = WORKSPACE.create_record(workspace, "new-checkout", "Add checkout", repo_ids=["web", "api"])
            record = json.loads(record_path.read_text())
            self.assertEqual([repo["id"] for repo in record["repositories"]], ["web", "api"])
            self.assertNotIn(str(root), record_path.read_text())
            self.assertEqual(WORKSPACE.check_record(record_path), [])

    def test_rebind_after_moving_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = root / "first"
            second = root / "second"
            first.mkdir()
            second.mkdir()
            old_repo = root / "old-api"
            new_repo = root / "new-api"
            make_repo(old_repo)
            shutil.copytree(old_repo, new_repo)
            WORKSPACE.onboard(first, [f"api={old_repo}"], [], "none")
            record_path = WORKSPACE.create_record(first, "task", "Update API")
            shutil.copytree(first / ".aidlc", second / ".aidlc", ignore=shutil.ignore_patterns("local.json"))
            moved_record = second / ".aidlc/tasks/task/status.json"
            self.assertTrue(any("not bound" in error for error in WORKSPACE.check_record(moved_record)))
            WORKSPACE.bind(second, [f"api={new_repo}"], [])
            self.assertEqual(WORKSPACE.check_record(moved_record), [])
            self.assertTrue(record_path.is_file())

    def test_single_repo_auto_onboard_and_approval_gates(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory) / "service"
            make_repo(repo)
            record_path = WORKSPACE.create_record(repo, "small-fix", "Fix output")
            record = json.loads(record_path.read_text())
            self.assertEqual(len(record["repositories"]), 1)
            record["stages"]["plan"] = {"status": "done", "evidence": ["issue-123"], "reason": ""}
            record["repositories"][0]["stages"]["plan"] = {
                "status": "done", "evidence": ["issue-123"], "reason": ""}
            self.assertTrue(any("Decide whether scope" in error for error in WORKSPACE.validate_record(record)))
            record["approvals"]["scope"].update(required=False, status="not_required", reason="Solo maintenance fix")
            self.assertEqual(WORKSPACE.validate_record(record), [])
            record["approvals"]["scope"].update(required=True, status="approved", actor="AI",
                                                  evidence="placeholder", recorded_at="2026-11-28")
            errors = WORKSPACE.validate_record(record)
            self.assertTrue(any("named human" in error for error in errors))
            self.assertTrue(any("evidence reference" in error for error in errors))
            self.assertTrue(any("timestamp" in error for error in errors))
            record["repositories"][0]["change_ref"] = "/machine/only/diff.patch"
            self.assertTrue(any("machine-specific path" in error for error in WORKSPACE.validate_record(record)))

    def test_multi_repo_cannot_skip_design_or_overstate_completion(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            root.mkdir(exist_ok=True)
            for name in ("web", "api"):
                make_repo(root / name)
            WORKSPACE.onboard(root, [f"web={root / 'web'}", f"api={root / 'api'}"], [], "none")
            record = json.loads(WORKSPACE.create_record(root, "task", "Cross service change").read_text())
            record["stages"]["design"] = {"status": "not_applicable", "evidence": [],
                                          "reason": "We consider this change very small"}
            self.assertTrue(any("Design impact analysis" in error for error in WORKSPACE.validate_record(record)))
            record["stages"]["design"] = {"status": "pending", "evidence": [], "reason": ""}
            record["stages"]["build"] = {"status": "done", "evidence": ["pull/123"], "reason": ""}
            self.assertTrue(any("repositories are incomplete" in error for error in WORKSPACE.validate_record(record)))

    def test_rejects_missing_or_duplicate_repositories(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaises(ValueError):
                WORKSPACE.onboard(root, [], [], "none")
            with self.assertRaises(ValueError):
                WORKSPACE.onboard(root, [f"api={root / 'missing'}"], [], "none")
            self.assertEqual(WORKSPACE.GITHUB_REPO.fullmatch("owner/service").groups(),
                             ("owner", "service"))
            self.assertEqual(WORKSPACE.GITHUB_REPO.fullmatch("https://github.com/owner/service.git").groups(),
                             ("owner", "service"))

    def test_cleanup_preserves_edits_and_task_history(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / "repo"
            workspace = root / "coordination"
            make_repo(repo)
            workspace.mkdir()
            WORKSPACE.onboard(workspace, [f"repo={repo}"], [], "codex")
            specialist = workspace / ".codex/agents/aidlc_repo.toml"
            specialist.write_text(specialist.read_text() + "\n# local edit\n")
            with self.assertRaises(ValueError):
                WORKSPACE.cleanup(workspace)
            self.assertTrue((workspace / ".aidlc/workspace.json").exists())
            specialist.write_text(specialist.read_text().replace("\n# local edit\n", ""))
            task = WORKSPACE.create_record(workspace, "task", "Keep history")
            with self.assertRaises(ValueError):
                WORKSPACE.cleanup(workspace)
            self.assertTrue(task.exists())
            task.unlink()
            WORKSPACE.cleanup(workspace)
            self.assertFalse(specialist.exists())
            self.assertFalse((workspace / ".aidlc/workspace.json").exists())

    def test_github_name_clones_into_portable_workspace_path(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            workspace = root / "coordination"
            make_repo(source)
            workspace.mkdir()

            def local_clone(slug, destination):
                self.assertEqual(slug, "team/service")
                subprocess.run(["git", "clone", "-q", str(source), str(destination)], check=True)
                subprocess.run(["git", "-C", str(destination), "remote", "set-url", "origin",
                                "https://github.com/team/service.git"], check=True)

            with mock.patch.object(WORKSPACE, "clone_github", side_effect=local_clone):
                manifest_path = WORKSPACE.onboard(workspace, ["service=team/service"], [], "none")
            manifest = json.loads(manifest_path.read_text())
            self.assertEqual(manifest["repositories"][0]["relative_path"], "repos/service")
            self.assertEqual(manifest["repositories"][0]["github_repo"], "team/service")
            self.assertIn("/repos/", (workspace / ".gitignore").read_text())
            self.assertEqual(WORKSPACE.check_record(
                WORKSPACE.create_record(workspace, "task", "Use service")), [])


if __name__ == "__main__":
    unittest.main()
