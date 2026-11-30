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
    def test_changed_repository_cannot_skip_review(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory) / "service"
            make_repo(repo)
            record_path = WORKSPACE.create_record(repo, "change", "Update service", profile="focused")
            repo_id = json.loads(record_path.read_text())["repositories"][0]["id"]
            WORKSPACE.update_repository(record_path, repo_id, change_ref="pull/123")
            record = json.loads(record_path.read_text())
            record["repositories"][0]["stages"]["review"] = {
                "status": "not_applicable", "evidence": [], "reason": "We decided to skip review for this change"}
            record["stages"]["review"] = {
                "status": "done", "evidence": ["pull/123 review result"], "reason": ""}
            self.assertTrue(any("Review is required for changed repository" in error
                                for error in WORKSPACE.validate_record(record)))

    def test_failed_record_replace_can_be_recovered(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory) / "service"
            make_repo(repo)
            record_path = WORKSPACE.create_record(repo, "change", "Update service")
            original_replace = WORKSPACE.os.replace

            def fail_status_replace(source, destination):
                if Path(destination) == record_path:
                    raise OSError("simulated replacement failure")
                return original_replace(source, destination)

            with mock.patch.object(WORKSPACE.os, "replace", side_effect=fail_status_replace):
                with self.assertRaisesRegex(OSError, "simulated replacement failure"):
                    WORKSPACE.transition_stage(record_path, "plan", "in_progress")
            self.assertEqual(json.loads(record_path.read_text())["stages"]["plan"]["status"], "pending")
            self.assertTrue(WORKSPACE.pending_path(record_path).exists())
            self.assertTrue(any("recover" in error for error in WORKSPACE.check_record(record_path)))
            subprocess.run(["python3", str(ROOT / "skills/aidlc-run/scripts/workspace.py"),
                            "recover", str(record_path)], capture_output=True, text=True, check=True)
            self.assertFalse(WORKSPACE.pending_path(record_path).exists())
            self.assertEqual(json.loads(record_path.read_text())["stages"]["plan"]["status"], "in_progress")
            self.assertEqual(len(WORKSPACE.read_audit(record_path)), 2)
            self.assertEqual(WORKSPACE.check_record(record_path), [])

    def test_failed_audit_append_can_be_recovered(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory) / "service"
            make_repo(repo)
            record_path = WORKSPACE.create_record(repo, "change", "Update service")
            with mock.patch.object(WORKSPACE, "append_prepared_event", side_effect=OSError("audit unavailable")):
                with self.assertRaisesRegex(OSError, "audit unavailable"):
                    WORKSPACE.transition_stage(record_path, "plan", "in_progress")
            self.assertEqual(len(WORKSPACE.read_audit(record_path)), 1)
            WORKSPACE.recover_transition(record_path)
            self.assertEqual(len(WORKSPACE.read_audit(record_path)), 2)
            self.assertEqual(WORKSPACE.check_record(record_path), [])

    def test_explicit_binding_wins_and_wrong_repository_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory) / "coordination"
            workspace.mkdir()
            original = workspace / "service"
            replacement = Path(directory) / "replacement"
            wrong = Path(directory) / "wrong"
            make_repo(original)
            shutil.copytree(original, replacement)
            make_repo(wrong, "other.py")
            WORKSPACE.onboard(workspace, [f"service={original}"], [], "none")
            record_path = WORKSPACE.create_record(workspace, "task", "Update service")
            WORKSPACE.bind(workspace, [f"service={replacement}"], [])
            manifest = json.loads((workspace / ".aidlc/workspace.json").read_text())
            local = json.loads((workspace / ".aidlc/local.json").read_text())
            self.assertEqual(WORKSPACE.resolve_path(workspace, manifest["repositories"][0],
                                                    local, "repositories"), replacement.resolve())
            self.assertEqual(WORKSPACE.check_record(record_path), [])
            with self.assertRaisesRegex(ValueError, "wrong identity"):
                WORKSPACE.bind(workspace, [f"service={wrong}"], [])
            local["repositories"]["service"] = str(wrong)
            (workspace / ".aidlc/local.json").write_text(json.dumps(local))
            self.assertTrue(any("wrong identity" in error for error in WORKSPACE.check_record(record_path)))

    def test_missing_policy_fails_record_check(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory) / "service"
            make_repo(repo)
            policy = Path(directory) / "policy.md"
            policy.write_text("Team policy")
            WORKSPACE.onboard(repo, [f"service={repo}"], [f"team={policy}"], "none")
            record_path = WORKSPACE.create_record(repo, "task", "Update service")
            self.assertEqual(WORKSPACE.check_record(record_path), [])
            policy.unlink()
            self.assertTrue(any("Policy not bound" in error for error in WORKSPACE.check_record(record_path)))

    def test_manager_repository_id_is_reserved(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory) / "coordination"
            workspace.mkdir()
            repo = Path(directory) / "repo"
            make_repo(repo)
            with self.assertRaisesRegex(ValueError, "manager"):
                WORKSPACE.onboard(workspace, [f"manager={repo}"], [], "all")
            self.assertFalse((workspace / ".aidlc/workspace.json").exists())
            self.assertFalse((workspace / ".codex/agents/aidlc_manager.toml").exists())

    def test_cli_next_and_audited_transition(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory) / "service"
            make_repo(repo)
            script = str(ROOT / "skills/aidlc-run/scripts/workspace.py")
            init = subprocess.run(["python3", script, "init", "--workspace", str(repo),
                                   "--task", "fix", "--profile", "focused", "--request", "Fix output"],
                                  capture_output=True, text=True, check=True)
            record_path = Path(init.stdout.strip())
            next_result = subprocess.run(["python3", script, "next", str(record_path)],
                                         capture_output=True, text=True, check=True)
            self.assertEqual(next_result.stdout.strip(), "plan: pending")
            subprocess.run(["python3", script, "stage", str(record_path), "plan", "in_progress"],
                           capture_output=True, text=True, check=True)
            subprocess.run(["python3", script, "check", str(record_path)],
                           capture_output=True, text=True, check=True)
            self.assertEqual(len(WORKSPACE.read_audit(record_path)), 2)

    def test_profile_route_transitions_and_audit(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory) / "service"
            make_repo(repo)
            record_path = WORKSPACE.create_record(repo, "fix-output", "Fix output", profile="focused")
            record = json.loads(record_path.read_text())
            repo_id = record["repositories"][0]["id"]
            self.assertEqual(record["included_stages"], ["plan", "build", "test", "review"])
            self.assertEqual(record["stages"]["design"]["status"], "not_applicable")
            with self.assertRaisesRegex(ValueError, "Complete plan"):
                WORKSPACE.transition_stage(record_path, "build", "in_progress")
            WORKSPACE.transition_stage(record_path, "plan", "in_progress")
            WORKSPACE.transition_stage(record_path, "plan", "in_progress", repo_id)
            WORKSPACE.transition_stage(record_path, "plan", "done", repo_id, "issue/123 acceptance criteria")
            with self.assertRaisesRegex(ValueError, "Decide whether scope"):
                WORKSPACE.transition_stage(record_path, "plan", "done", evidence="issue/123 acceptance criteria")
            WORKSPACE.record_approval(record_path, "scope", False, reason="Solo maintenance fix needs no scope signoff")
            WORKSPACE.transition_stage(record_path, "plan", "done", evidence="issue/123 acceptance criteria")
            self.assertEqual(WORKSPACE.next_stage(json.loads(record_path.read_text())), "build")
            for stage in ("build", "test", "review"):
                WORKSPACE.transition_stage(record_path, stage, "in_progress")
                WORKSPACE.transition_stage(record_path, stage, "in_progress", repo_id)
                if stage == "review":
                    WORKSPACE.update_repository(record_path, repo_id, change_ref="pull/123")
                    with self.assertRaisesRegex(ValueError, "Review is required for changed repository"):
                        WORKSPACE.transition_stage(record_path, stage, "not_applicable", repo_id,
                                                   reason="We decided to skip review for this change")
                WORKSPACE.transition_stage(record_path, stage, "done", repo_id,
                                           f"checks/{stage}-result")
                if stage == "review":
                    WORKSPACE.record_approval(record_path, "pull_request", False,
                                              reason="Local fix has no independent PR requirement")
                WORKSPACE.transition_stage(record_path, stage, "done", evidence=f"checks/{stage}-result")
            self.assertIsNone(WORKSPACE.next_stage(json.loads(record_path.read_text())))
            with self.assertRaisesRegex(ValueError, "reopen review"):
                WORKSPACE.update_repository(record_path, repo_id, change_ref="pull/456")
            WORKSPACE.reopen_stage(record_path, "review", "New code change needs another review")
            WORKSPACE.update_repository(record_path, repo_id, change_ref="pull/456")
            self.assertEqual(WORKSPACE.next_stage(json.loads(record_path.read_text())), "review")
            self.assertEqual(WORKSPACE.check_record(record_path), [])
            events = WORKSPACE.read_audit(record_path)
            self.assertEqual(events[0]["action"], "task_created")
            self.assertEqual(events[-1]["action"], "repository_updated")
            original = record_path.read_text()
            record = json.loads(original)
            record["next_action"] = "Unrecorded edit"
            record_path.write_text(json.dumps(record))
            self.assertTrue(any("differs from the last audited state" in error
                                for error in WORKSPACE.check_record(record_path)))
            record_path.write_text(original)
            audit_path = WORKSPACE.audit_path(record_path)
            audit_path.write_text(audit_path.read_text().replace('"task_created"', '"task_changed"', 1))
            self.assertTrue(any("Audit event 1 was modified" in error
                                for error in WORKSPACE.check_record(record_path)))

    def test_custom_profile_activation_and_cross_repo_guard(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            workspace = root / "coordination"
            workspace.mkdir()
            web, api = root / "web", root / "api"
            make_repo(web)
            make_repo(api)
            WORKSPACE.onboard(workspace, [f"web={web}", f"api={api}"], [], "none")
            (workspace / ".aidlc/profiles.json").write_text(
                json.dumps({"contract-change": ["plan", "design", "build", "test", "review"]}))
            with self.assertRaisesRegex(ValueError, "design impact"):
                WORKSPACE.create_record(workspace, "bad", "Cross repo", profile="focused")
            record_path = WORKSPACE.create_record(workspace, "task", "Cross repo",
                                                  profile="contract-change")
            WORKSPACE.update_repository(record_path, "api", role="API contract owner",
                                        change_ref="pull/123")
            WORKSPACE.add_dependency(record_path, "web", "api", "Checkout request schema",
                                     "api/openapi.yaml checkout request")
            self.assertEqual(WORKSPACE.check_record(record_path), [])
            with self.assertRaisesRegex(ValueError, "cannot be activated: review"):
                WORKSPACE.activate_stage(record_path, "review")
            WORKSPACE.activate_stage(record_path, "deploy")
            self.assertIn("deploy", json.loads(record_path.read_text())["included_stages"])
            self.assertEqual(WORKSPACE.check_record(record_path), [])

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
