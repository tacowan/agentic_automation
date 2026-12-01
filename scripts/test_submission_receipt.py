import copy
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from submission_receipt import (
    acknowledge, file_metadata, inventory, main, summary, verify, write_json,
)


class SubmissionReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.git("init", "--quiet")
        self.git("config", "user.name", "Receipt Test")
        self.git("config", "user.email", "receipt@example.invalid")
        self.git("config", "core.autocrlf", "false")
        self.put("README.md", "test repository")
        self.before = self.commit()
        self.context = {
            "repository": "example/demo", "run_id": "123", "run_attempt": "1",
        }
        self.output = self.root / "receipt"

    def git(self, *args):
        return subprocess.run(
            ["git", *args], cwd=self.root, check=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        ).stdout.decode().strip()

    def put(self, name, content="synthetic fixture; not a valid Charles session"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def commit(self):
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", "fixture")
        return self.git("rev-parse", "HEAD")

    def manifest(self, before=None):
        return inventory(self.root, {
            "before": self.before if before is None else before,
            "after": self.git("rev-parse", "HEAD"),
        }, self.context)

    def test_entire_multi_commit_push_and_mixed_case_extensions(self):
        self.put("submissions/first.chlz")
        self.commit()
        self.put("submissions/nested/space name.CHLS")
        self.put("submissions/not-a-session.txt")
        self.put("outside.chlz")
        self.commit()
        self.assertEqual(
            [item["path"] for item in self.manifest()["files"]],
            ["submissions/first.chlz", "submissions/nested/space name.CHLS"],
        )

    def test_modifications_rename_destinations_and_deletions(self):
        self.put("submissions/deleted.chlz")
        self.put("submissions/changed.chls", "old")
        self.put("submissions/old.chlz")
        self.put("outside.chls")
        self.before = self.commit()
        (self.root / "submissions" / "deleted.chlz").unlink()
        (self.root / "submissions" / "old.chlz").rename(
            self.root / "submissions" / "renamed.chlz"
        )
        (self.root / "outside.chls").rename(
            self.root / "submissions" / "moved-in.chls"
        )
        self.put("submissions/changed.chls", "updated")
        self.commit()
        self.assertEqual(
            [item["path"] for item in self.manifest()["files"]],
            ["submissions/changed.chls", "submissions/moved-in.chls",
             "submissions/renamed.chlz"],
        )

    def test_initial_push_includes_files_from_all_commits(self):
        self.put("submissions/early.chlz")
        self.commit()
        self.put("submissions/later.chls")
        self.commit()
        self.assertEqual(len(self.manifest("0" * 40)["files"]), 2)

    def test_deletion_only_and_unrelated_changes_have_empty_inventory(self):
        self.put("submissions/removed.chlz")
        self.before = self.commit()
        (self.root / "submissions" / "removed.chlz").unlink()
        self.put("submissions/readme.txt")
        self.commit()
        self.assertEqual(self.manifest()["files"], [])

    def test_missing_base_and_wrong_checkout_fail(self):
        self.put("submissions/demo.chlz")
        after = self.commit()
        with self.assertRaises(subprocess.CalledProcessError):
            self.manifest("f" * 40)
        with self.assertRaisesRegex(ValueError, "Checkout"):
            inventory(self.root, {
                "before": self.before, "after": self.before,
            }, self.context)
        self.assertNotEqual(after, self.before)

    def test_traversal_is_rejected(self):
        for name in ["../outside.chlz", "submissions/../outside.chlz",
                     "/submissions/absolute.chlz"]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                file_metadata(self.root, [name])
    def test_symlinks_are_rejected(self):
        self.put("target.chlz")
        try:
            (self.root / "submissions").mkdir()
            (self.root / "submissions" / "link.chlz").symlink_to(
                self.root / "target.chlz"
            )
        except OSError as error:
            self.skipTest(f"Symlink creation unavailable: {error}")
        with self.assertRaisesRegex(ValueError, "Symlinks"):
            file_metadata(self.root, ["submissions/link.chlz"])

    def test_symlink_parent_is_rejected(self):
        self.put("submissions/demo.chlz")
        with patch.object(
            Path, "is_symlink", autospec=True,
            side_effect=lambda path: path.name == "submissions",
        ), self.assertRaisesRegex(ValueError, "Symlinks"):
            file_metadata(self.root, ["submissions/demo.chlz"])

    def test_shell_metacharacters_in_names_are_data(self):
        name = "submissions/$(echo injected).chlz"
        self.put(name)
        self.commit()
        self.assertEqual(self.manifest()["files"][0]["path"], name)
        self.assertFalse((self.root / "injected").exists())

    def test_receipt_requires_agent_tool_and_exact_manifest(self):
        self.put("submissions/demo.chlz")
        self.commit()
        manifest = self.manifest()
        write_json(self.output / "inventory.json", manifest)
        with self.assertRaises(FileNotFoundError):
            verify(self.root, self.output)
        receipt = acknowledge(self.root, self.output)
        self.assertEqual(verify(self.root, self.output)["status"], "invoked")
        self.assertEqual(receipt["files"], manifest["files"])
        for field in ["sha", "run_id", "run_attempt", "files"]:
            changed = copy.deepcopy(receipt)
            changed[field] = [] if field == "files" else "wrong"
            write_json(self.output / "acknowledgment.json", changed)
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify(self.root, self.output)

    def test_missing_changed_or_empty_submissions_fail_acknowledgment(self):
        self.put("submissions/demo.chlz")
        self.commit()
        write_json(self.output / "inventory.json", self.manifest())
        self.put("submissions/demo.chlz", "different size")
        with self.assertRaisesRegex(ValueError, "inventory"):
            acknowledge(self.root, self.output)
        (self.root / "submissions" / "demo.chlz").unlink()
        with self.assertRaises(FileNotFoundError):
            acknowledge(self.root, self.output)
        empty = {**self.context, "files": []}
        write_json(self.output / "inventory.json", empty)
        with self.assertRaisesRegex(ValueError, "No files"):
            acknowledge(self.root, self.output)

    def test_summary_escapes_untrusted_names(self):
        text = summary({
            "sha": "a" * 40,
            "files": [{"path": "submissions/<img>@someone.chlz", "size_bytes": 4}],
        })
        self.assertNotIn("<img>", text)
        self.assertIn("&lt;img&gt;", text)
        self.assertIn("no capture content", text)

    def test_cli_pipeline_and_empty_intake_gate(self):
        for has_files in [False, True]:
            with self.subTest(has_files=has_files):
                if has_files:
                    self.put("submissions/demo.chlz")
                    self.commit()
                event_path = self.root / "event.json"
                write_json(event_path, {
                    "before": self.before, "after": self.git("rev-parse", "HEAD"),
                })
                outputs = self.root / "outputs.txt"
                step_summary = self.root / "summary.md"
                environment = {
                    "GITHUB_EVENT_NAME": "push",
                    "GITHUB_EVENT_PATH": str(event_path),
                    "GITHUB_REPOSITORY": self.context["repository"],
                    "GITHUB_RUN_ID": self.context["run_id"],
                    "GITHUB_RUN_ATTEMPT": self.context["run_attempt"],
                    "GITHUB_OUTPUT": str(outputs),
                    "GITHUB_STEP_SUMMARY": str(step_summary),
                }
                with patch.dict(os.environ, environment), patch(
                    "submission_receipt.OUTPUT", self.output,
                ), patch("submission_receipt.Path.cwd", return_value=self.root):
                    with patch("sys.argv", ["receipt", "prepare"]), contextlib.redirect_stdout(io.StringIO()):
                        main()
                    self.assertIn(
                        f"has_submissions={str(has_files).lower()}",
                        outputs.read_text(encoding="utf-8"),
                    )
                    if has_files:
                        with patch("sys.argv", ["receipt", "acknowledge"]), contextlib.redirect_stdout(io.StringIO()):
                            main()
                        with patch("sys.argv", ["receipt", "verify"]):
                            main()
                        receipt = json.loads(
                            (self.output / "acknowledgment.json").read_text(encoding="utf-8")
                        )
                        self.assertEqual(receipt["files"][0]["path"], "submissions/demo.chlz")
                    else:
                        self.assertIn("No agent inference", step_summary.read_text(encoding="utf-8"))
                        self.assertFalse((self.output / "acknowledgment.json").exists())
                outputs.unlink()
                step_summary.unlink()


if __name__ == "__main__":
    unittest.main()
