import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "aidlc_workspace", ROOT / "skills/aidlc-run/scripts/workspace.py"
)
WORKSPACE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(WORKSPACE)


class WorkspaceTests(unittest.TestCase):
    def test_multi_repo_record_and_evidence_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repositories = []
            for name in ("web", "api"):
                path = root / name
                path.mkdir()
                subprocess.run(["git", "init", "-q", str(path)], check=True)
                subprocess.run(["git", "-C", str(path), "-c", "user.name=Test", "-c",
                                "user.email=test@example.com", "commit", "-q", "--allow-empty",
                                "-m", "initial"], check=True)
                repositories.append(f"{name}={path}")
            record_path = WORKSPACE.create_record(root, "new-checkout", "Add checkout", repositories, [])
            record = json.loads(record_path.read_text())
            self.assertEqual([repo["name"] for repo in record["repositories"]], ["web", "api"])
            self.assertEqual(WORKSPACE.validate_record(record), [])
            record["dependency_edges"].append({"from": "web", "to": "api", "contract": "HTTP",
                                               "evidence": "api/openapi.yaml"})
            record["stages"]["plan"] = {"status": "done", "evidence": ["issue-123"], "reason": ""}
            for repo in record["repositories"]:
                repo["stages"]["plan"] = {"status": "done", "evidence": ["issue-123"], "reason": ""}
            self.assertEqual(WORKSPACE.validate_record(record), [])
            record["stages"]["design"] = {"status": "not_applicable", "evidence": [], "reason": ""}
            record["approvals"]["scope"] = {"status": "approved", "actor": "", "evidence": ""}
            errors = WORKSPACE.validate_record(record)
            self.assertTrue(any("Skipped stage lacks a reason" in error for error in errors))
            self.assertTrue(any("Approved checkpoint lacks actor or evidence" in error for error in errors))
            record["repositories"][0]["stages"]["plan"] = {"status": "pending", "evidence": [], "reason": ""}
            self.assertTrue(any("Overall plan is done" in error for error in WORKSPACE.validate_record(record)))

    def test_rejects_missing_or_duplicate_repositories(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaises(ValueError):
                WORKSPACE.create_record(root, "task", "", [], [])
            with self.assertRaises(ValueError):
                WORKSPACE.create_record(root, "task", "", [f"api={root}/missing"], [])


if __name__ == "__main__":
    unittest.main()
