"""Recovery, interprocess coordination and structural/semantic Git contracts."""

import json
import os
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

from test_worktrees import ROOT, Repositories, g, w


class Recovery(Repositories):
    def test_create_completed_before_outcome_write_is_reconciled(self):
        with (
            patch.object(self.store, "finish", side_effect=OSError("crash after worktree add")),
            self.assertRaises(OSError),
        ):
            self.create()
        m = self.store.load("worker", "owner")
        self.assertEqual(m["operation"]["status"], "intent")
        result = self.store.reconcile("worker", "owner", m["generation"])
        self.assertEqual(result["manifest"]["state"], "ready")
        self.assertTrue(self.create()["reused"])

    def test_checkpoint_completed_before_outcome_write_is_reconciled(self):
        self.create()
        with (
            patch.object(self.store, "finish", side_effect=OSError("crash")),
            self.assertRaises(OSError),
        ):
            self.store.checkpoint("worker", "owner")
        m = self.store.load("worker", "owner")
        result = self.store.reconcile("worker", "owner", m["generation"])
        self.assertEqual(len(result["manifest"]["recovery_refs"]), 1)

    def test_commit_completed_before_outcome_write_is_reconciled(self):
        self.topic_commit()
        self.candidate()
        with (
            patch.object(self.store, "finish", side_effect=OSError("crash")),
            self.assertRaises(OSError),
        ):
            self.finish()
        m = self.store.load("candidate", "owner")
        self.assertEqual(m["operation"]["kind"], "commit_merge")
        self.assertEqual(self.store.resume("candidate", "owner")["state"], "retained")
        result = self.store.reconcile("candidate", "owner", m["generation"])
        self.assertEqual(result["manifest"]["state"], "candidate")
        self.assertEqual(result["manifest"]["validation"]["status"], "not_run")

    def test_conflict_after_missing_outcome_is_reconciled(self):
        self.topic_commit("base.txt", "source\n")
        self.target_commit("base.txt", "target\n")
        self.store.create(
            "candidate",
            "owner",
            "task",
            "integration/candidate",
            str(self.base / "candidate"),
            self.head(),
            "refs/heads/main",
            "candidate",
            {
                "source_ref": "refs/heads/topic",
                "source_oid": self.head(self.base / "worker"),
                "target_ref": "refs/heads/main",
                "target_oid": self.head(),
                "strategy": "ort-merge-commit",
            },
        )
        original = self.store.finish

        def crash(m, *args, **kwargs):
            if m["operation"]["kind"] == "merge":
                raise OSError("crash")
            return original(m, *args, **kwargs)

        with patch.object(self.store, "finish", crash), self.assertRaises(OSError):
            self.store.sync("candidate", "owner", self.head(self.base / "worker"), self.head())
        m = self.store.load("candidate", "owner")
        result = self.store.reconcile("candidate", "owner", m["generation"])
        self.assertEqual(result["manifest"]["state"], "conflicted")

    def test_stale_generation_and_foreign_owner_refuse_reconciliation(self):
        with (
            patch.object(self.store, "finish", side_effect=OSError("crash")),
            self.assertRaises(OSError),
        ):
            self.create()
        m = self.store.load("worker", "owner")
        with self.assertRaisesRegex(g.GuardError, "manifest_generation_changed"):
            self.store.reconcile("worker", "owner", m["generation"] - 1)
        with self.assertRaisesRegex(g.GuardError, "owner_or_run_mismatch"):
            self.store.reconcile("worker", "foreign", m["generation"])

    def test_resume_does_not_repeat_stale_validation_claim(self):
        self.topic_commit()
        self.candidate()
        self.finish()
        self.store.validate("candidate", "owner", str(self.checks()))
        self.target_commit()
        r = self.store.resume("candidate", "owner")
        self.assertTrue(r["validation_stale"])
        self.assertEqual(r["state"], "retained")
        self.assertEqual(r["status"], "stale")
        argv = [
            sys.executable,
            "-B",
            str(ROOT / "scripts/worktrees.py"),
            "resume",
            "--repo",
            str(self.repo),
            "--state-dir",
            str(self.state),
            "--run-id",
            "candidate",
            "--owner",
            "owner",
        ]
        result = subprocess.run(argv, capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["status"], "stale")

    def test_interrupt_validation_cannot_be_certified(self):
        self.topic_commit()
        self.candidate()
        self.finish()
        plan = self.checks()
        original = w.run

        def interrupt(argv, *args, **kwargs):
            if argv[0] == sys.executable:
                raise KeyboardInterrupt
            return original(argv, *args, **kwargs)

        with patch.object(w, "run", interrupt), self.assertRaises(KeyboardInterrupt):
            self.store.validate("candidate", "owner", str(plan))
        m = self.store.load("candidate", "owner")
        self.assertEqual(m["operation"]["status"], "intent")
        r = self.store.reconcile("candidate", "owner", m["generation"])
        self.assertEqual(r["manifest"]["validation"]["status"], "not_run")

    def test_full_handover_resumption_across_cli_processes(self):
        self.topic_commit()
        self.candidate()
        self.finish()
        self.store.validate("candidate", "owner", str(self.checks()))
        argv = [
            sys.executable,
            "-B",
            str(ROOT / "scripts/worktrees.py"),
            "handover",
            "--repo",
            str(self.repo),
            "--state-dir",
            str(self.state),
            "--run-id",
            "candidate",
            "--owner",
            "owner",
        ]
        r = subprocess.run(argv, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(json.loads(r.stdout)["state"], "validated")

    def test_concurrent_creates_have_single_effect(self):
        argv = [
            sys.executable,
            "-B",
            str(ROOT / "scripts/worktrees.py"),
            "create",
            "--repo",
            str(self.repo),
            "--state-dir",
            str(self.state),
            "--run-id",
            "worker",
            "--owner",
            "owner",
            "--task-id",
            "task",
            "--branch",
            "topic",
            "--path",
            str(self.base / "worker"),
            "--base-oid",
            self.base_oid,
            "--target-ref",
            "refs/heads/main",
        ]
        processes = [
            subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)
        ]
        results = [json.loads(p.communicate(timeout=15)[0]) for p in processes]
        self.assertEqual(sum(r.get("effect") == "local_worktree_and_branch" for r in results), 1)
        self.assertEqual(
            sum(x.get("branch") == "refs/heads/topic" for x in w.worktree_list(self.repo)), 1
        )
        self.assertEqual(self.head(), self.base_oid)

    def test_target_handover_lock_contention(self):
        self.topic_commit()
        self.candidate()
        self.finish()
        self.store.validate("candidate", "owner", str(self.checks()))
        with (
            w.lock(self.store.common, "target:refs/heads/main"),
            self.assertRaisesRegex(g.GuardError, "lock_busy"),
        ):
            self.store.handover("candidate", "owner")
        self.assertEqual(self.store.handover("candidate", "owner")["status"], "ok")

    def test_sha256_repository_creation_and_candidate(self):
        repo = self.base / "sha256"
        repo.mkdir()
        result = subprocess.run(
            ["git", "init", "--object-format=sha256", "-b", "main"], cwd=repo, capture_output=True
        )
        self.assertEqual(result.returncode, 0)
        (repo / "a").write_text("x")
        self.git("add", "--", "a", repo=repo)
        self.git("commit", "-m", "sha256", repo=repo)
        head = self.head(repo)
        self.assertEqual(len(head), 64)
        store = w.Store(str(repo), str(self.state))
        r = store.create(
            "longhash",
            "owner",
            "task",
            "topic",
            str(self.base / "longhash"),
            head,
            "refs/heads/main",
        )
        self.assertEqual(r["observed"]["head_oid"], head)
        ref = store.checkpoint("longhash", "owner")["recovery_ref"]
        self.assertEqual(len(self.git("rev-parse", ref, repo=repo).decode().strip()), 64)

    def test_failed_commit_reconciles_active_merge_then_finishes(self):
        self.topic_commit()
        self.candidate()
        hook = self.repo / ".git/hooks/pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o700)
        with self.assertRaises(g.GuardError):
            self.finish()
        m = self.store.load("candidate", "owner")
        r = self.store.reconcile("candidate", "owner", m["generation"])
        self.assertEqual(r["manifest"]["operation"]["kind"], "merge")
        self.assertEqual(r["manifest"]["generation"], m["generation"] + 1)
        hook.unlink()
        self.assertEqual(self.finish()["status"], "ok")

    def test_lfs_installation_without_attributes_is_supported(self):
        self.git("config", "filter.lfs.process", "git-lfs filter-process")
        self.assertTrue(w.inspect(str(self.repo))["supported"])
        self.assertEqual(self.create()["status"], "ok")

    def test_lfs_info_attributes_detected(self):
        (self.repo / ".git/info/attributes").write_text("base.txt filter=lfs\n")
        self.assertIn("lfs", w.inspect(str(self.repo))["unsupported"])

    def test_incoming_gitlink_refused_before_checkout(self):
        self.git("checkout", "-b", "future")
        self.git("update-index", "--add", "--cacheinfo", "160000," + self.base_oid + ",vendor")
        self.git("commit", "-m", "submodule tree")
        incoming = self.head()
        self.git("checkout", "main")
        with self.assertRaisesRegex(g.GuardError, "incoming_submodules"):
            self.create(base=incoming)
        self.assertFalse((self.base / "worker").exists())

    def test_source_advance_invalidates_validation(self):
        tree, _ = self.topic_commit()
        self.candidate()
        self.finish()
        self.store.validate("candidate", "owner", str(self.checks()))
        (tree / "source.txt").write_text("new source")
        self.git("add", "source.txt", repo=tree)
        self.git("commit", "-m", "advance", repo=tree)
        with self.assertRaisesRegex(g.GuardError, "inputs_changed"):
            self.store.handover("candidate", "owner")

    def test_candidate_amend_invalidates_validation(self):
        self.topic_commit()
        self.candidate()
        self.finish()
        self.store.validate("candidate", "owner", str(self.checks()))
        self.git(
            "commit", "--amend", "-m", "different reviewed message", repo=self.base / "candidate"
        )
        with self.assertRaisesRegex(g.GuardError, "validation_stale"):
            self.store.handover("candidate", "owner")

    def test_plan_race_cannot_run_different_plan_from_fingerprint(self):
        self.topic_commit()
        self.candidate()
        self.finish()
        plan = self.checks()
        original = self.store.fingerprint

        def change(m, p):
            plan.write_text(plan.read_text() + "\n")
            return original(m, p)

        with (
            patch.object(self.store, "fingerprint", change),
            self.assertRaisesRegex(g.GuardError, "check_plan_changed"),
        ):
            self.store.validate("candidate", "owner", str(plan))
        self.assertEqual(self.store.load("candidate", "owner")["validation"]["status"], "not_run")


class ConflictContracts(Repositories):
    def test_add_add(self):
        self.topic_commit("same.txt", "source\n")
        self.target_commit("same.txt", "target\n")
        r = self.candidate()
        self.assertEqual(r["status"], "conflict")
        self.assertEqual({x["stage"] for x in r["observed"]["conflicts"]}, {2, 3})

    def test_modify_delete(self):
        self.topic_commit("base.txt", "source\n")
        self.git("rm", "--", "base.txt")
        self.git("commit", "-m", "delete")
        r = self.candidate()
        self.assertEqual(r["status"], "conflict")
        self.assertEqual({x["stage"] for x in r["observed"]["conflicts"]}, {1, 3})

    def test_rename_rename(self):
        self.create()
        tree = self.base / "worker"
        self.git("mv", "base.txt", "source-name", repo=tree)
        self.git("commit", "-m", "source rename", repo=tree)
        self.git("mv", "base.txt", "target-name")
        self.git("commit", "-m", "target rename")
        r = self.candidate()
        self.assertEqual(r["status"], "conflict")
        self.assertGreater(len({x["path"] for x in r["observed"]["conflicts"]}), 1)

    def test_rename_delete(self):
        self.create()
        tree = self.base / "worker"
        self.git("mv", "base.txt", "renamed", repo=tree)
        self.git("commit", "-m", "rename", repo=tree)
        self.git("rm", "base.txt")
        self.git("commit", "-m", "delete")
        r = self.candidate()
        self.assertEqual(r["status"], "conflict")

    def test_binary_conflict(self):
        (self.repo / "binary").write_bytes(b"\x00base")
        self.git("add", "binary")
        self.git("commit", "-m", "binary")
        self.base_oid = self.head()
        self.create()
        tree = self.base / "worker"
        (tree / "binary").write_bytes(b"\x00source")
        self.git("add", "binary", repo=tree)
        self.git("commit", "-m", "source", repo=tree)
        (self.repo / "binary").write_bytes(b"\x00target")
        self.git("add", "binary")
        self.git("commit", "-m", "target")
        self.assertEqual(self.candidate()["status"], "conflict")

    def test_file_directory_conflict(self):
        self.topic_commit("collision", "file\n")
        (self.repo / "collision").mkdir()
        (self.repo / "collision/child").write_text("nested\n")
        self.git("add", "collision")
        self.git("commit", "-m", "directory")
        r = self.candidate()
        self.assertEqual(r["status"], "conflict")
        self.assertTrue(r["observed"]["conflicts"])

    def test_mode_change_preserved_in_clean_merge(self):
        self.create()
        tree = self.base / "worker"
        (tree / "base.txt").chmod(0o755)
        self.git("add", "base.txt", repo=tree)
        self.git("commit", "-m", "mode", repo=tree)
        self.target_commit("base.txt", "target content\n")
        r = self.candidate()
        self.assertEqual(r["status"], "needs_commit")
        self.finish()
        self.assertTrue((self.base / "candidate/base.txt").stat().st_mode & 0o111)

    def test_manual_rebase_sides_and_abort_restore(self):
        tree, source = self.topic_commit("base.txt", "source\n")
        self.target_commit("base.txt", "target\n")
        result = subprocess.run(
            ["git", "rebase", "--no-autostash", "--no-update-refs", "main"],
            cwd=tree,
            capture_output=True,
        )
        self.assertNotEqual(result.returncode, 0)
        obs = w.inspect(str(tree))
        stages = {x["stage"]: x["oid"] for x in obs["conflicts"]}
        self.assertEqual(self.git("cat-file", "-p", stages[2]), b"target\n")
        self.assertEqual(self.git("cat-file", "-p", stages[3]), b"source\n")
        self.git("rebase", "--abort", repo=tree)
        self.assertEqual(self.head(tree), source)
        self.assertFalse(w.inspect(str(tree))["dirty"])

    def test_stash_oid_survives_shared_top_changes_and_restore_conflict(self):
        self.create()
        tree = self.base / "worker"
        (tree / "base.txt").write_text("stashed\n")
        self.git("stash", "push", "-m", "first", repo=tree)
        stash = self.git("rev-parse", "refs/stash").decode().strip()
        (self.repo / "base.txt").write_text("second stash")
        self.git("stash", "push", "-m", "second")
        (tree / "base.txt").write_text("committed\n")
        self.git("add", "base.txt", repo=tree)
        self.git("commit", "-m", "new base", repo=tree)
        r = subprocess.run(["git", "stash", "apply", stash], cwd=tree, capture_output=True)
        self.assertNotEqual(r.returncode, 0)
        obs = w.inspect(str(tree))
        self.assertTrue(obs["conflicts"])
        self.assertFalse(obs["operations"])
        self.assertIn(stash.encode(), self.git("stash", "list", "--format=%H"))
        self.assertTrue((tree / "base.txt").exists())


class Removal(Repositories):
    def tree(self, run="worker"):
        return self.base / run

    def registered(self, run="worker"):
        return any(x["worktree"] == str(self.tree(run)) for x in w.worktree_list(self.repo))

    def remove(self, run="worker", owner="owner", head=None):
        return self.store.remove(run, owner, head or self.head(self.tree(run)))

    def refused(self, *reasons, run="worker", owner="owner", head=None):
        manifest = self.store.path(run)
        before = manifest.read_bytes() if manifest.exists() else None
        result = self.remove(run, owner, head or self.head(self.tree(run)))
        self.assertEqual(result["status"], "retained", result.get("reasons"))
        self.assertEqual((result["effect"], result["state"]), ("none", "retained"))
        for reason in reasons:
            self.assertIn(reason, result["reasons"])
        self.assertTrue(self.tree(run).exists())
        self.assertTrue(self.registered(run))
        if before is not None:
            self.assertEqual(manifest.read_bytes(), before)
        return result

    def cli(self, *args):
        argv = [sys.executable, "-B", str(ROOT / "scripts/worktrees.py"), "remove"]
        argv += ["--repo", str(self.repo), "--state-dir", str(self.state), *args]
        result = subprocess.run(argv, capture_output=True)
        return result.returncode, json.loads(result.stdout)

    def test_clean_removal_keeps_branch_and_recovery_refs(self):
        self.create()
        ref = self.store.checkpoint("worker", "owner")["recovery_ref"]
        head = self.head(self.tree())
        result = self.remove()
        self.assertEqual(result["status"], "ok")
        self.assertEqual((result["effect"], result["state"]), ("local_worktree_removed", "removed"))
        self.assertFalse(self.tree().exists())
        self.assertFalse(self.registered())
        self.assertEqual(self.git("rev-parse", "refs/heads/topic").decode().strip(), head)
        self.assertEqual(self.git("rev-parse", ref).decode().strip(), self.base_oid)
        self.assertEqual(result["branch_oid"], head)
        m = self.store.load("worker", "owner")
        self.assertEqual(m["state"], "removed")
        self.assertEqual(
            (m["operation"]["kind"], m["operation"]["status"], m["operation"]["outcome"]),
            ("remove", "observed", "removed"),
        )
        resumed = self.store.resume("worker", "owner")
        self.assertEqual((resumed["status"], resumed["state"]), ("ok", "removed"))
        cleanup = self.store.cleanup("worker", "owner")
        self.assertEqual(cleanup["status"], "retained")
        self.assertIn("workspace_removed", cleanup["reasons"])
        with self.assertRaisesRegex(g.GuardError, "workspace_removed"):
            self.store.checkpoint("worker", "owner")

    def test_second_call_is_idempotent(self):
        self.create()
        self.remove()
        generation = self.store.load("worker", "owner")["generation"]
        again = self.store.remove("worker", "owner", self.base_oid)
        self.assertEqual(
            (again["status"], again["effect"], again["state"]), ("ok", "none", "removed")
        )
        self.assertTrue(again["reused"])
        self.assertEqual(self.store.load("worker", "owner")["generation"], generation)

    def test_cli_refusal_then_removal_exit_codes(self):
        self.create()
        stray = self.tree() / "notes.txt"
        stray.write_text("unique")
        args = ["--run-id", "worker", "--owner", "owner", "--expected-head", self.base_oid]
        code, result = self.cli(*args)
        self.assertEqual((code, result["status"]), (2, "retained"))
        self.assertIn("untracked_files_present", result["reasons"])
        self.assertEqual(stray.read_text(), "unique")
        stray.unlink()
        code, result = self.cli(*args)
        self.assertEqual(
            (code, result["status"], result["effect"]), (0, "ok", "local_worktree_removed")
        )
        code, result = self.cli(*args)
        self.assertEqual((code, result["status"], result["effect"]), (0, "ok", "none"))

    def test_refuses_each_file_class(self):
        cases = {
            "unstaged": "uncommitted_changes",
            "staged": "uncommitted_changes",
            "untracked": "untracked_files_present",
            "ignored": "ignored_data_present",
        }
        for run, reason in cases.items():
            self.create(run, "branch-" + run)
            tree = self.tree(run)
            if run == "unstaged":
                (tree / "base.txt").write_text("changed\n")
            elif run == "staged":
                (tree / "staged.txt").write_text("staged\n")
                self.git("add", "--", "staged.txt", repo=tree)
            elif run == "untracked":
                (tree / "new file").write_text("untracked\n")
            else:
                (tree / "local.private").write_text("ignored only\n")
            with self.subTest(run=run):
                self.refused(reason, run=run)
        self.assertEqual((self.tree("ignored") / "local.private").read_text(), "ignored only\n")

    def test_refuses_locked_worktree(self):
        self.create()
        self.git("worktree", "lock", "--reason", "evidence", str(self.tree()))
        self.refused("worktree_locked")

    def test_refuses_in_progress_merge(self):
        tree, _ = self.topic_commit("base.txt", "source\n")
        self.target_commit("base.txt", "target\n")
        head = self.head(tree)
        self.git("merge", "main", repo=tree, ok=False)
        self.assertTrue((self.repo / ".git/worktrees/worker/MERGE_HEAD").exists())
        self.refused("operation_in_progress", head=head)

    def test_refuses_head_mismatch(self):
        self.topic_commit()
        self.refused("head_changed", head=self.base_oid)

    def test_refuses_foreign_owner_and_unknown_run(self):
        self.create()
        self.refused("owner_or_run_mismatch", owner="stranger")
        result = self.store.remove("other", "owner", self.base_oid)
        self.assertEqual((result["status"], result["reasons"]), ("retained", ["manifest_missing"]))
        self.assertTrue(self.registered())

    def test_refuses_nested_repositories(self):
        self.create("plain", "plain")
        subprocess.run(["git", "init", "-q", str(self.tree("plain") / "nested")], check=True)
        self.refused("nested_repository_or_submodule", "untracked_files_present", run="plain")
        self.create("hidden", "hidden")
        subprocess.run(
            ["git", "init", "-q", str(self.tree("hidden") / "cache.private")], check=True
        )
        self.refused("nested_repository_or_submodule", "ignored_data_present", run="hidden")

    def test_refuses_submodule_gitlink(self):
        self.create()
        self.git(
            "update-index",
            "--add",
            "--cacheinfo",
            "160000," + self.base_oid + ",vendor",
            repo=self.tree(),
        )
        self.refused("nested_repository_or_submodule", "unsupported_repository")

    def test_refuses_branch_identity_mismatch(self):
        self.create()
        self.git("checkout", "-b", "elsewhere", repo=self.tree())
        self.refused("workspace_identity_changed")

    def test_refuses_main_worktree(self):
        self.create()
        path = self.store.path("worker")
        m = json.loads(path.read_text())
        info = self.repo.stat()
        m["workspace"].update(
            path=str(self.repo), branch_ref="refs/heads/main", identity=[info.st_dev, info.st_ino]
        )
        path.write_text(json.dumps(m))
        result = self.store.remove("worker", "owner", self.head())
        self.assertEqual(result["status"], "retained")
        self.assertIn("main_worktree", result["reasons"])
        self.assertTrue((self.repo / "base.txt").exists())
        self.assertEqual(json.loads(path.read_text()), m)

    def test_crash_after_intent_before_git_is_retained_then_reconciled(self):
        self.create()
        original = w.git

        def crash(repo, *args, **kwargs):
            if args[:2] == ("worktree", "remove"):
                raise g.GuardError("injected_crash")
            return original(repo, *args, **kwargs)

        with patch.object(w, "git", crash):
            result = self.remove()
        # A failure after begin() is a structured refusal with an unknown effect, never a crash.
        self.assertEqual((result["status"], result["effect"]), ("retained", "unknown"))
        self.assertEqual(result["reasons"], ["removal_not_proven", "injected_crash"])
        self.assertIn("Do not rerun Git", result["next_action"])
        m = self.store.load("worker", "owner")
        self.assertEqual((m["operation"]["kind"], m["operation"]["status"]), ("remove", "intent"))
        resumed = self.store.resume("worker", "owner")
        self.assertEqual((resumed["status"], resumed["state"]), ("blocked", "retained"))
        self.refused("pending_operation_requires_reconciliation")
        result = self.store.reconcile("worker", "owner", m["generation"])
        self.assertEqual((result["status"], result["state"]), ("retained", "retained"))
        self.assertEqual(result["manifest"]["operation"]["status"], "reconciled_no_removal")
        self.assertTrue(self.tree().exists())
        self.assertEqual(self.remove()["state"], "removed")

    def test_crash_after_git_is_reconciled_as_removed(self):
        self.create()
        original = self.store.finish

        def crash(m, *args, **kwargs):
            if m["operation"]["kind"] == "remove":
                raise OSError("crash after git")
            return original(m, *args, **kwargs)

        with patch.object(self.store, "finish", crash):
            result = self.remove()
        self.assertEqual(
            (result["status"], result["effect"], result["reasons"]),
            (
                "retained",
                "local_worktree_removed",
                ["removal_not_journalled", "manifest_write_failed"],
            ),
        )
        self.assertFalse(self.tree().exists())
        m = self.store.load("worker", "owner")
        self.assertEqual(m["operation"]["status"], "intent")
        resumed = self.store.resume("worker", "owner")
        self.assertEqual((resumed["status"], resumed["state"]), ("blocked", "removed"))
        again = self.store.remove("worker", "owner", self.base_oid)
        self.assertEqual(again["status"], "retained")
        self.assertIn("pending_operation_requires_reconciliation", again["reasons"])
        self.assertEqual(self.store.load("worker", "owner")["generation"], m["generation"])
        result = self.store.reconcile("worker", "owner", m["generation"])
        self.assertEqual((result["status"], result["state"]), ("ok", "removed"))
        self.assertEqual(result["manifest"]["operation"]["status"], "reconciled")
        self.assertTrue(self.store.remove("worker", "owner", self.base_oid)["reused"])
        self.assertEqual(self.git("rev-parse", "refs/heads/topic").decode().strip(), self.base_oid)

    def test_partial_removal_is_retained_and_not_reconciled(self):
        self.create()
        original = w.git

        def crash(repo, *args, **kwargs):
            if args[:2] == ("worktree", "remove"):
                raise g.GuardError("injected_crash")
            return original(repo, *args, **kwargs)

        with patch.object(w, "git", crash):
            self.assertEqual(self.remove()["effect"], "unknown")
        shutil.rmtree(self.tree())
        m = self.store.load("worker", "owner")
        resumed = self.store.resume("worker", "owner")
        self.assertEqual((resumed["status"], resumed["reasons"]), ("retained", ["removal_partial"]))
        with self.assertRaisesRegex(g.GuardError, "removal_not_proven"):
            self.store.reconcile("worker", "owner", m["generation"])
        self.assertEqual(self.store.load("worker", "owner")["operation"]["status"], "intent")
        self.assertTrue(self.registered())

    def test_git_refusal_is_recorded_and_later_manual_removal_not_adopted(self):
        self.create()
        original = w.git

        def refuse(repo, *args, **kwargs):
            if args[:2] == ("worktree", "remove"):
                return b"", 128
            return original(repo, *args, **kwargs)

        with patch.object(w, "git", refuse):
            result = self.remove()
        self.assertEqual(
            (result["status"], result["reasons"]),
            ("retained", ["git_refused_removal", "git_exit_128"]),
        )
        # Git ran after the journal moved: the effect is unknown, not "none".
        self.assertEqual(result["effect"], "unknown")
        self.assertNotIn("Nothing removed", result["next_action"])
        m = self.store.load("worker", "owner")
        self.assertEqual((m["state"], m["operation"]["status"]), ("retained", "operation_error"))
        self.assertTrue(self.tree().exists())
        self.git("worktree", "remove", str(self.tree()))
        resumed = self.store.resume("worker", "owner")
        self.assertEqual((resumed["status"], resumed["state"]), ("blocked", "retained"))
        self.assertEqual(resumed["reason"], "workspace_missing")
        again = self.store.remove("worker", "owner", self.base_oid)
        self.assertEqual((again["status"], again["reasons"]), ("retained", ["workspace_missing"]))

    def test_reappeared_directory_after_removal_is_retained(self):
        self.create()
        self.remove()
        os.mkdir(self.tree())
        resumed = self.store.resume("worker", "owner")
        self.assertEqual((resumed["status"], resumed["reasons"]), ("retained", ["removal_partial"]))
        again = self.store.remove("worker", "owner", self.base_oid)
        self.assertEqual((again["status"], again["reasons"]), ("retained", ["removal_partial"]))
        self.assertTrue(self.tree().exists())

    def test_partial_git_removal_is_a_structured_refusal_not_a_blocked_envelope(self):
        # M1: Git deletes the registration and admin directory, cannot delete the entries of a
        # read-only tree and exits 255. The helper names the partial state; intent stays.
        self.create()
        os.chmod(self.tree(), 0o555)
        try:
            args = ["--run-id", "worker", "--owner", "owner", "--expected-head", self.base_oid]
            code, result = self.cli(*args)
        finally:
            os.chmod(self.tree(), 0o755)
        self.assertEqual((code, result["status"], result["effect"]), (2, "retained", "unknown"))
        self.assertEqual(result["reasons"], ["removal_partial", "git_exit_255"])
        self.assertNotIn("reason", result)
        self.assertFalse(self.registered())
        self.assertTrue(self.tree().is_dir())
        m = self.store.load("worker", "owner")
        self.assertEqual((m["operation"]["kind"], m["operation"]["status"]), ("remove", "intent"))
        cleanup = self.store.cleanup("worker", "owner")
        self.assertIn("removal_partial", cleanup["reasons"])
        again = self.store.remove("worker", "owner", self.base_oid)
        self.assertEqual(again["effect"], "none")
        self.assertEqual(
            again["reasons"], ["removal_partial", "pending_operation_requires_reconciliation"]
        )

    def test_any_git_exit_code_is_classified_from_the_result(self):
        self.create()
        original = w.git

        def odd(repo, *args, **kwargs):
            if args[:2] == ("worktree", "remove"):
                return b"", 3
            return original(repo, *args, **kwargs)

        with patch.object(w, "git", odd):
            result = self.remove()
        self.assertEqual(result["reasons"], ["removal_not_proven", "git_exit_3"])
        self.assertEqual(result["effect"], "unknown")
        self.assertEqual(self.store.load("worker", "owner")["operation"]["status"], "intent")
        self.assertTrue(self.registered())

    def test_intent_write_failure_refuses_before_git_runs(self):
        self.create()
        with patch.object(self.store, "save", side_effect=OSError("no space")):
            result = self.remove()
        self.assertEqual(result["effect"], "none")
        self.assertEqual(result["reasons"], ["removal_not_started", "manifest_write_failed"])
        self.assertTrue(self.tree().exists())
        self.assertTrue(self.registered())

    def test_removal_after_git_with_unreadable_branch_still_reports_removed(self):
        self.create()
        original = w.text_git

        def broken(repo, *args, **kwargs):
            if args[:2] == ("rev-parse", "--verify") and str(args[-1]).startswith("refs/heads/"):
                raise g.GuardError("command_failed")
            return original(repo, *args, **kwargs)

        with patch.object(w, "text_git", broken):
            result = self.remove()
        self.assertEqual((result["status"], result["state"]), ("ok", "removed"))
        self.assertIsNone(result["branch_oid"])
        self.assertEqual(self.store.load("worker", "owner")["state"], "removed")

    def test_refuses_per_worktree_refs(self):
        # m1: refs/worktree, refs/bisect and refs/rewritten live in the tree's admin directory,
        # which normal removal deletes with them.
        for run, ref in (
            ("keep", "refs/worktree/keep"),
            ("bisect", "refs/bisect/bad"),
            ("rewritten", "refs/rewritten/onto"),
        ):
            self.create(run, "branch-" + run)
            tree = self.tree(run)
            lone = (
                self.git("commit-tree", "HEAD^{tree}", "-p", self.base_oid, "-m", "lone", repo=tree)
                .decode()
                .strip()
            )
            self.git("update-ref", ref, lone, repo=tree)
            with self.subTest(ref=ref):
                self.refused("per_worktree_refs_present", run=run)
                self.git("update-ref", "-d", ref, repo=tree)
                self.assertEqual(self.remove(run)["state"], "removed")

    def test_main_worktree_per_worktree_refs_do_not_block_a_linked_tree(self):
        self.create()
        self.git("update-ref", "refs/worktree/main-only", self.base_oid)
        self.assertEqual(self.remove()["state"], "removed")


class Inventory(Repositories):
    def test_large_ignored_directory_collapses_and_create_succeeds(self):
        # W7: an installed node_modules is one ignored entry, not one per file.
        modules = self.repo / "node_modules"
        modules.mkdir()
        (self.repo / ".git/info/exclude").write_text("node_modules/\n")
        for index in range(12000):
            (modules / f"{'m' * 180}{index:05d}.js").touch()
        observed = w.inspect(str(self.repo))
        self.assertEqual(observed["ignored_paths"], ["node_modules/"])
        created = self.create()
        self.assertEqual(created["status"], "ok")
        self.assertEqual(self.store.resume("worker", "owner")["status"], "ok")

    def test_untracked_directory_collapses_and_still_reads_dirty(self):
        (self.repo / "scratch").mkdir()
        for index in range(3):
            (self.repo / "scratch" / f"{index}.txt").write_text("x")
        self.assertTrue(w.inspect(str(self.repo))["dirty"])
        empty = self.repo / "empty.private"
        empty.mkdir()
        self.assertEqual(w.inspect(str(self.repo))["ignored_paths"], [])

    def test_oversized_listing_is_a_named_inventory_limit_and_store_setup_is_independent(self):
        original = w.git

        def huge(repo, *args, **kwargs):
            if args[:2] == ("ls-files", "--stage"):
                raise g.GuardError("output_limit")
            return original(repo, *args, **kwargs)

        self.create()
        with patch.object(w, "git", huge):
            with self.assertRaisesRegex(g.GuardError, "inventory_limit"):
                w.inspect(str(self.repo))
            store = w.Store(str(self.repo), str(self.state))
            with self.assertRaisesRegex(g.GuardError, "inventory_limit"):
                store.create(
                    "other", "owner", "task", "other", str(self.base / "other"), self.base_oid,
                    "refs/heads/main",
                )  # fmt: skip
        self.assertFalse(store.path("other").exists())
        self.assertFalse((self.base / "other").exists())

    def test_store_refuses_a_bare_repository_by_name(self):
        bare = self.base / "bare.git"
        self.git("init", "--bare", str(bare))
        with self.assertRaisesRegex(g.GuardError, "unsupported_repository"):
            w.Store(str(bare), str(self.state))


class EnvironmentDigest(Repositories):
    def test_validation_digest_excludes_tokens_the_checks_never_receive(self):
        # O1: `run` strips forge tokens from check processes; the digest must match.
        self.topic_commit()
        self.candidate()
        self.finish()
        plan = self.checks()
        m = self.store.load("candidate", "owner")
        without = self.store.fingerprint(m, plan)["environment_digest"]
        tokens = {
            "GITLAB_TOKEN": "a",
            "GITLAB_ACCESS_TOKEN": "b",
            "OAUTH_TOKEN": "c",
            "GH_TOKEN": "d",
            "GH_ENTERPRISE_TOKEN": "e",
        }
        with patch.dict(os.environ, tokens):
            within = self.store.fingerprint(m, plan)["environment_digest"]
        self.assertEqual(within, without)
        with patch.dict(os.environ, {"UNRELATED_SETTING": "1"}):
            changed = self.store.fingerprint(m, plan)["environment_digest"]
        self.assertNotEqual(changed, without)


if __name__ == "__main__":
    unittest.main()
