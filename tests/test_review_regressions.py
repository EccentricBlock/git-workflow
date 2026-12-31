"""Regression evidence for the v1.2 flow/contract review."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import forge
import reader as reading
import test_gitlab as tg
from test_gitlab import POLICY, ROOT, A, B, collect, position
from test_worktrees import Repositories, g, w


class WorktreeReview(Repositories):
    def test_repeated_conflicted_candidate_reports_conflict(self):
        self.topic_commit("base.txt", "source\n")
        self.target_commit("base.txt", "target\n")
        self.assertEqual(self.candidate()["status"], "conflict")
        self.assertEqual(self.candidate()["status"], "conflict")
        self.assertEqual(self.store.resume("candidate", "owner")["status"], "conflict")

    def test_ready_candidate_without_merge_reports_required_step(self):
        self.topic_commit()
        target = self.head()
        source = self.head(self.trees / "worker")
        inputs = {
            "source_ref": "refs/heads/topic",
            "source_oid": source,
            "target_ref": "refs/heads/main",
            "target_oid": target,
            "strategy": "ort-merge-commit",
        }
        self.store.create(
            "candidate",
            "owner",
            "task",
            "integration/candidate",
            str(self.trees / "candidate"),
            target,
            "refs/heads/main",
            "candidate",
            inputs,
        )
        result = self.candidate()
        self.assertEqual(result["status"], "needs_merge")
        self.assertEqual(self.head(self.trees / "candidate"), target)

    def test_hidden_index_changes_block_handover(self):
        self.topic_commit()
        self.candidate()
        self.finish()
        self.store.validate("candidate", "owner", str(self.checks()))
        tree = self.trees / "candidate"
        for flag in ("assume-unchanged", "skip-worktree"):
            with self.subTest(flag=flag):
                self.git("update-index", "--" + flag, "base.txt", repo=tree)
                (tree / "base.txt").write_text("hidden changed data\n")
                with self.assertRaises(g.GuardError):
                    self.store.handover("candidate", "owner")
                self.git("update-index", "--no-" + flag, "base.txt", repo=tree)
                (tree / "base.txt").write_text("base\n")

    def test_unsupported_resolution_refused_before_commit(self):
        self.topic_commit()
        self.candidate()
        tree = self.trees / "candidate"
        before = self.head(tree)
        (tree / ".gitattributes").write_text("*.bin filter=lfs\n")
        self.git("add", "--", ".gitattributes", repo=tree)
        with self.assertRaises(g.GuardError):
            self.finish()
        self.assertEqual(self.head(tree), before)
        self.assertTrue((tree / ".git").exists())

    def test_symlinked_manifest_not_read(self):
        self.create()
        path = self.store.path("worker")
        moved = self.base / "saved.json"
        path.rename(moved)
        path.symlink_to(moved)
        with self.assertRaises((g.GuardError, OSError)):
            self.store.load("worker", "owner")

    def explicit_plan(self):
        path = self.checks(
            [
                sys.executable,
                "-c",
                "import os;assert os.environ.get('APP_MODE')=='test';"
                "assert 'UNSELECTED_SECRET' not in os.environ",
            ]
        )
        checks = json.loads(path.read_text())
        path.write_text(json.dumps({"checks": checks, "environment": {"APP_MODE": "test"}}))
        return path

    def test_explicit_environment_is_executed_and_survives_host_drift(self):
        self.topic_commit()
        self.candidate()
        self.finish()
        plan = self.explicit_plan()
        with patch.dict(os.environ, {"UNSELECTED_SECRET": "private", "CODEX_TOOL_CALL_ID": "one"}):
            self.assertEqual(self.store.validate("candidate", "owner", str(plan))["status"], "ok")
        with patch.dict(os.environ, {"CODEX_TOOL_CALL_ID": "two"}):
            r = self.store.handover("candidate", "owner")
            self.assertEqual(r["evidence"]["environment_mode"], "explicit")
        data = json.loads(plan.read_text())
        data["environment"]["APP_MODE"] = "different"
        plan.write_text(json.dumps(data))
        with self.assertRaisesRegex(g.GuardError, "validation_stale"):
            self.store.handover("candidate", "owner")

    def test_explicit_environment_invalid_shapes_and_redirects(self):
        self.topic_commit()
        self.candidate()
        self.finish()
        plan = self.explicit_plan()
        data = json.loads(plan.read_text())
        for environment in (
            [],
            {"x": None},
            {"BAD=KEY": "value"},
            {"GIT_INDEX_FILE": "/foreign"},
            {"X": "nul\0"},
        ):
            plan.write_text(json.dumps({**data, "environment": environment}))
            with self.subTest(environment=repr(environment)), self.assertRaises(g.GuardError):
                self.store.validate("candidate", "owner", str(plan))
        data["checks"][0]["argv"][0] = "python3"
        plan.write_text(json.dumps(data))
        with self.assertRaisesRegex(g.GuardError, "absolute_executable"):
            self.store.validate("candidate", "owner", str(plan))

    def test_normalized_child_environment_is_fingerprinted(self):
        self.topic_commit()
        self.candidate()
        self.finish()
        plan = self.checks([sys.executable, "-c", "import os;assert os.environ['LC_ALL']=='C'"])
        with patch.dict(os.environ, {"LC_ALL": "one", "GIT_TRACE": "1"}):
            self.store.validate("candidate", "owner", str(plan))
        with patch.dict(os.environ, {"LC_ALL": "two", "GIT_TRACE": "2"}):
            self.assertEqual(self.store.handover("candidate", "owner")["status"], "ok")

    def test_manifest_invalid_lifecycle_preserved(self):
        self.create()
        path = self.store.path("worker")
        original = path.read_bytes()
        for section, key, value in (
            (None, "state", "cleaned"),
            ("operation", "kind", "delete"),
            ("publication", "status", "integrated"),
        ):
            m = json.loads(original)
            if section:
                m[section][key] = value
            else:
                m[key] = value
            path.write_text(json.dumps(m))
            before = path.read_bytes()
            with self.assertRaises(g.GuardError):
                self.store.checkpoint("worker", "owner")
            self.assertEqual(path.read_bytes(), before)
            self.assertTrue((self.trees / "worker").exists())
        path.write_bytes(original)

    def test_reuse_dirty_worker_reports_dirty_without_effect(self):
        self.create()
        (self.trees / "worker/new").write_text("valuable")
        result = self.create()
        self.assertEqual(result["status"], "dirty")
        self.assertTrue(result["reused"])

    def test_reuse_pending_clean_merge_reports_needs_commit(self):
        self.topic_commit()
        self.candidate()
        result = self.candidate()
        self.assertEqual(result["status"], "needs_commit")

    def test_completed_candidate_noop_when_source_already_contained(self):
        self.topic_commit()
        self.git("merge", "--ff-only", "topic")
        self.candidate()
        self.assertEqual(self.candidate()["status"], "ok")
        self.assertEqual(
            self.store.validate("candidate", "owner", str(self.checks()))["status"], "ok"
        )

    def test_plan_change_during_check_is_failure(self):
        self.topic_commit()
        self.candidate()
        self.finish()
        plan = self.checks()
        data = json.loads(plan.read_text())
        data[0]["argv"] = [
            sys.executable,
            "-c",
            "from pathlib import Path;p=Path("
            + repr(str(plan))
            + ");p.write_text(p.read_text()+' ')",
        ]
        plan.write_text(json.dumps(data))
        r = self.store.validate("candidate", "owner", str(plan))
        self.assertEqual(r["status"], "validation_failed")

    def test_failed_checks_remain_retained_on_resume(self):
        self.topic_commit()
        self.candidate()
        self.finish()
        self.store.validate(
            "candidate", "owner", str(self.checks([sys.executable, "-c", "raise SystemExit(1)"]))
        )
        result = self.store.resume("candidate", "owner")
        self.assertEqual(result["status"], "retained")
        self.assertEqual(result["state"], "retained")

    def test_external_abort_requires_review(self):
        self.topic_commit()
        self.candidate()
        self.git("merge", "--abort", repo=self.trees / "candidate")
        r = self.store.resume("candidate", "owner")
        self.assertIn(r["status"], ("needs_merge", "retained"))
        self.assertNotEqual(r["state"], "validated")

    def test_reconcile_conflict_has_conflict_status(self):
        self.topic_commit("base.txt", "source\n")
        self.target_commit("base.txt", "target\n")
        original = self.store.finish

        def interrupt(m, *args, **kwargs):
            if m["operation"]["kind"] == "merge":
                raise OSError("interrupted outcome")
            return original(m, *args, **kwargs)

        with patch.object(self.store, "finish", interrupt), self.assertRaises(OSError):
            self.candidate()
        m = self.store.load("candidate", "owner")
        self.assertEqual(
            self.store.reconcile("candidate", "owner", m["generation"])["status"], "conflict"
        )

    def test_local_installer_does_not_run_glab(self):
        directory = self.base / "bin"
        directory.mkdir()
        marker = self.base / "called"
        stub = directory / "glab"
        stub.write_text("#!/bin/sh\ntouch " + str(marker) + "\nexit 99\n")
        stub.chmod(0o700)
        result = subprocess.run(
            ["bash", str(ROOT / "scripts/install.sh"), "--check-local"],
            env={**os.environ, "PATH": str(directory) + os.pathsep + os.environ["PATH"]},
            capture_output=True,
        )
        self.assertEqual(result.returncode, 0)
        self.assertFalse(marker.exists())
        self.assertIn(b"Local Git runtime", result.stdout)

    def test_installer_rejects_unsupported_python_runtime(self):
        directory = self.base / "bin"
        directory.mkdir()
        stub = directory / "python3"
        stub.write_text("#!/bin/sh\nexit 2\n")
        stub.chmod(0o700)
        result = subprocess.run(
            ["bash", str(ROOT / "scripts/install.sh"), "--check-local"],
            env={**os.environ, "PATH": str(directory) + os.pathsep + os.environ["PATH"]},
            capture_output=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"Linux and Python 3.12+", result.stderr)

    def test_old_validation_requires_new_checks(self):
        self.topic_commit()
        self.candidate()
        self.finish()
        plan = self.checks()
        self.store.validate("candidate", "owner", str(plan))
        path = self.store.path("candidate")
        m = json.loads(path.read_text())
        m["version"] = "1.1.0"
        m["validation"]["evidence"].pop("validation_contract")
        m["validation"]["evidence"].pop("environment_mode")
        m["validation"]["input_digest"] = w.digest(m["validation"]["evidence"])
        path.write_text(json.dumps(m))
        with self.assertRaisesRegex(g.GuardError, "validation_stale"):
            self.store.handover("candidate", "owner")
        self.assertEqual(self.store.validate("candidate", "owner", str(plan))["status"], "ok")
        self.assertEqual(self.store.load("candidate", "owner")["version"], w.VERSION)

    def test_inherited_environment_drift_invalidates(self):
        self.topic_commit()
        self.candidate()
        self.finish()
        plan = self.checks()
        with patch.dict(os.environ, {"APP_MODE": "first"}):
            self.store.validate("candidate", "owner", str(plan))
        with (
            patch.dict(os.environ, {"APP_MODE": "second"}),
            self.assertRaisesRegex(g.GuardError, "validation_stale"),
        ):
            self.store.handover("candidate", "owner")


class ForgeReview(unittest.TestCase):
    def test_preflight_rejects_redirect_before_any_command(self):
        with (
            patch.dict(os.environ, {"GIT_INDEX_FILE": "/foreign"}),
            patch.object(forge, "run") as runner,
        ):
            with self.assertRaisesRegex(g.GuardError, "git_environment_override"):
                forge.preflight(POLICY, "gitlab.example.org", 123, str(ROOT))
            runner.assert_not_called()

    def test_zero_remote_ports_rejected(self):
        for scheme in ("https", "ssh"):
            with self.assertRaisesRegex(g.GuardError, "invalid_remote_port"):
                g.parse_remote(scheme + "://host:0/g/p")

    def test_no_newline_marker_must_be_exact(self):
        refs = {"base_sha": B, "start_sha": B, "head_sha": A}
        diff = {
            "old_path": "a",
            "new_path": "a",
            "diff": "@@ -1 +1 @@\n-old\n+new\n\\ No newline at end of file malformed\n",
        }
        with self.assertRaisesRegex(g.GuardError, "invalid_diff_line"):
            position(refs, A, diff, "new", 1)

    def test_mr_lifecycle_change_during_read_blocks(self):
        table, calls, original = tg.MRTests().responses()

        def changed(reader, endpoint, query=None):
            result = original(reader, endpoint, query)
            if endpoint == "projects/123/merge_requests/42" and calls.count(endpoint) > 1:
                result["state"] = "closed"
            return result

        with (
            patch.object(reading.Reader, "get", changed),
            self.assertRaisesRegex(g.GuardError, "change_changed_during_read"),
        ):
            collect()

    def test_diff_refs_are_normalized_not_arbitrary_data(self):
        table, _, get = tg.MRTests().responses()
        table["projects/123/merge_requests/42"]["diff_refs"]["private_token"] = "SECRET_FIXTURE"
        with patch.object(reading.Reader, "get", get):
            r = collect()
        self.assertEqual(set(r["native"]["diff_refs"]), {"base_sha", "start_sha", "head_sha"})
        self.assertNotIn("SECRET_FIXTURE", json.dumps(r))

    def test_inline_payload_line_separators_are_not_diff_newlines(self):
        refs = {"base_sha": B, "start_sha": B, "head_sha": A}
        for char in ("\v", "\f", "\r", "\x85", "\u2028", "\u2029"):
            diff = {
                "old_path": "a",
                "new_path": "a",
                "diff": "@@ -1 +1 @@\n-old\n+new" + char + "embedded\n",
            }
            with self.subTest(char=repr(char)):
                self.assertEqual(position(refs, A, diff, "new", 1)["new_line"], 1)

    def test_missing_job_status_is_not_complete_evidence(self):
        table, _, get = tg.MRTests().responses()
        del table["projects/456/pipelines/90/jobs"][0]["status"]
        with patch.object(reading.Reader, "get", get), self.assertRaises(g.GuardError):
            collect()


if __name__ == "__main__":
    unittest.main()
