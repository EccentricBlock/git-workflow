"""Real disposable-repository lifecycle tests; no network or credentials."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import core as g  # noqa: E402
import worktrees as w  # noqa: E402


class Repositories(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.repo = self.base / "repository"
        self.repo.mkdir()
        self.trees = self.repo / ".worktrees"
        self.state = self.base / "state"
        self.state.mkdir(mode=0o700)
        self.env = patch.dict(
            os.environ,
            {
                "GIT_CONFIG_GLOBAL": "/dev/null",
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_AUTHOR_NAME": "Fixture",
                "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
                "GIT_COMMITTER_NAME": "Fixture",
                "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
                "GIT_CONFIG_SYSTEM": "/dev/null",
                "PYTHONDONTWRITEBYTECODE": "1",
            },
        )
        self.env.start()
        self.git("init", "-b", "main")
        (self.repo / "base.txt").write_text("base\n")
        (self.repo / ".gitignore").write_text("*.private\n__pycache__/\n/.worktrees/\n")
        self.git("add", "--", "base.txt", ".gitignore")
        self.git("commit", "-m", "base")
        self.base_oid = self.head()
        self.store = w.Store(str(self.repo), str(self.state))

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def git(self, *args, repo=None, ok=True):
        r = subprocess.run(["git", *args], cwd=repo or self.repo, capture_output=True)
        if ok:
            self.assertEqual(r.returncode, 0, r.stderr.decode(errors="replace"))
        return r.stdout

    def head(self, repo=None):
        return self.git("rev-parse", "HEAD", repo=repo).decode().strip()

    def create(self, run="worker", name="topic", base=None):
        return self.store.create(
            run,
            "owner",
            "task",
            name,
            str(self.trees / run),
            base or self.base_oid,
            "refs/heads/main",
        )

    def topic_commit(self, path="source.txt", content="source\n"):
        result = self.create()
        tree = Path(result["manifest"]["workspace"]["path"])
        (tree / path).write_text(content)
        self.git("add", "--", path, repo=tree)
        self.git("commit", "-m", "source", repo=tree)
        return tree, self.head(tree)

    def target_commit(self, path="target.txt", content="target\n"):
        (self.repo / path).write_text(content)
        self.git("add", "--", path)
        self.git("commit", "-m", "target")
        return self.head()

    def candidate(self, run="candidate"):
        return self.store.candidate(
            run,
            "owner",
            "task",
            f"integration/{run}",
            str(self.trees / run),
            "refs/heads/topic",
            "refs/heads/main",
        )

    def finish(self, run="candidate"):
        return self.store.finish_merge(run, "owner", "Combine reviewed source and target")

    def checks(self, argv=None):
        path = self.base / "checks.json"
        path.write_text(
            json.dumps(
                [
                    {
                        "id": "behavior",
                        "argv": argv or [sys.executable, "-c", "assert True"],
                        "timeout_seconds": 5,
                    }
                ]
            )
        )
        return path


class Lifecycle(Repositories):
    def test_discovery_ordinary_linked_detached(self):
        original = w.inspect(str(self.repo))
        self.assertTrue(original["supported"])
        self.create()
        linked = w.inspect(str(self.trees / "worker"))
        self.assertEqual(original["common_dir"], linked["common_dir"])
        self.assertEqual(original["repository_id"], linked["repository_id"])
        self.git("checkout", "--detach", repo=self.trees / "worker")
        self.assertIsNone(w.inspect(str(self.trees / "worker"))["branch_ref"])
        with self.assertRaisesRegex(g.GuardError, "workspace_identity_changed"):
            self.store.checkpoint("worker", "owner")

    def test_creation_preserves_original_all_file_classes(self):
        (self.repo / "base.txt").write_text("staged\n")
        self.git("add", "--", "base.txt")
        (self.repo / "base.txt").write_text("unstaged\n")
        (self.repo / "new\nfile").write_bytes(b"untracked")
        (self.repo / "token.private").write_bytes(b"ignored fixture")
        index = (self.repo / ".git/index").read_bytes()
        files = {
            str(p.relative_to(self.repo)): p.read_bytes()
            for p in self.repo.iterdir()
            if p.is_file()
        }
        result = self.create()
        self.assertEqual((self.repo / ".git/index").read_bytes(), index)
        self.assertEqual(
            files,
            {
                str(p.relative_to(self.repo)): p.read_bytes()
                for p in self.repo.iterdir()
                if p.is_file()
            },
        )
        self.assertEqual((self.trees / "worker/base.txt").read_text(), "base\n")
        self.assertEqual(result["manifest"]["base_oid"], self.base_oid)

    def test_duplicate_creation_matching_only(self):
        self.create()
        self.assertTrue(self.create()["reused"])
        fresh = w.Store(str(self.repo), str(self.state))
        self.assertTrue(
            fresh.create(
                "worker",
                "owner",
                "task",
                "topic",
                str(self.trees / "worker"),
                self.base_oid,
                "refs/heads/main",
            )["reused"]
        )
        with self.assertRaisesRegex(g.GuardError, "owner_or_run_mismatch"):
            self.store.create(
                "worker",
                "other",
                "task",
                "topic",
                str(self.trees / "worker"),
                self.base_oid,
                "refs/heads/main",
            )
        with self.assertRaisesRegex(g.GuardError, "run_collision"):
            self.store.create(
                "worker",
                "owner",
                "task",
                "different",
                str(self.trees / "worker"),
                self.base_oid,
                "refs/heads/main",
            )

    def test_branch_and_directory_collision(self):
        self.git("branch", "topic")
        with self.assertRaisesRegex(g.GuardError, "branch_collision"):
            self.create()
        self.git("branch", "-d", "topic")
        (self.trees / "worker").mkdir()
        with self.assertRaisesRegex(g.GuardError, "workspace_collision"):
            self.create()

    def test_pending_create_preserved_and_not_replayed(self):
        original = w.git

        def fail(repo, *args, **kw):
            if args[:2] == ("worktree", "add"):
                raise g.GuardError("injected_disk_full")
            return original(repo, *args, **kw)

        with (
            patch.object(w, "git", fail),
            self.assertRaisesRegex(g.GuardError, "injected_disk_full"),
        ):
            self.create()
        manifest = self.store.load("worker", "owner")
        self.assertEqual(manifest["operation"]["status"], "intent")
        with self.assertRaisesRegex(g.GuardError, "pending_operation"):
            self.create()
        self.assertEqual(self.store.resume("worker", "owner")["state"], "retained")

    def test_hook_failure_after_creation_keeps_intent(self):
        hook = self.repo / ".git/hooks/post-checkout"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o700)
        with self.assertRaises(g.GuardError):
            self.create()
        self.assertEqual(self.store.load("worker", "owner")["operation"]["status"], "intent")
        self.assertTrue((self.trees / "worker").exists())

    def test_checkpoint_unique_refs_and_dirty_refusal(self):
        self.create()
        a = self.store.checkpoint("worker", "owner")
        b = self.store.checkpoint("worker", "owner")
        self.assertNotEqual(a["recovery_ref"], b["recovery_ref"])
        self.assertEqual(self.git("rev-parse", a["recovery_ref"]).decode().strip(), self.base_oid)
        (self.trees / "worker/new").write_text("unique")
        with self.assertRaisesRegex(g.GuardError, "dirty_worktree"):
            self.store.checkpoint("worker", "owner")

    def test_recovery_ref_collision_never_overwritten(self):
        self.create()
        m = self.store.load("worker", "owner")
        ref = f"refs/git-workflows/recovery/worker/{m['generation'] + 1}"
        self.git("update-ref", ref, self.base_oid)
        with self.assertRaises(g.GuardError):
            self.store.checkpoint("worker", "owner")
        self.assertEqual(self.git("rev-parse", ref).decode().strip(), self.base_oid)
        self.assertEqual(self.store.load("worker", "owner")["operation"]["status"], "intent")

    def test_clean_merge_candidate_full_flow(self):
        tree, source = self.topic_commit()
        target = self.target_commit()
        result = self.candidate()
        self.assertEqual(result["status"], "needs_commit")
        self.assertEqual(self.head(), target)
        self.assertEqual(self.head(tree), source)
        self.finish()
        plan = self.checks(
            [
                sys.executable,
                "-c",
                "from pathlib import Path;"
                "assert Path('source.txt').exists() and Path('target.txt').exists()",
            ]
        )
        result = self.store.validate("candidate", "owner", str(plan))
        self.assertEqual(result["status"], "ok")
        handed = self.store.handover("candidate", "owner")
        self.assertEqual(handed["state"], "validated")
        self.assertEqual(handed["publication_status"], "not_requested")
        self.assertEqual(self.head(), target)
        self.assertEqual(self.head(tree), source)
        resumed = w.Store(str(self.repo), str(self.state)).resume("candidate", "owner")
        self.assertEqual(resumed["state"], "validated")
        cleanup = self.store.cleanup("candidate", "owner")
        self.assertEqual(cleanup["status"], "retained")
        self.assertTrue((self.trees / "candidate").exists())

    def test_no_commit_does_not_fast_forward_candidate(self):
        _, source = self.topic_commit()
        r = self.candidate()
        self.assertEqual(r["status"], "needs_commit")
        self.assertEqual(self.head(self.trees / "candidate"), self.base_oid)
        self.finish()
        parents = (
            self.git("show", "-s", "--format=%P", "HEAD", repo=self.trees / "candidate")
            .decode()
            .split()
        )
        self.assertEqual(parents, [self.base_oid, source])

    def test_original_and_worker_unmodified_after_conflict(self):
        tree, source = self.topic_commit("base.txt", "source\n")
        target = self.target_commit("base.txt", "target\n")
        r = self.candidate()
        self.assertEqual(r["status"], "conflict")
        stages = {x["stage"]: x["oid"] for x in r["observed"]["conflicts"]}
        self.assertEqual(self.git("cat-file", "-p", stages[2]), b"target\n")
        self.assertEqual(self.git("cat-file", "-p", stages[3]), b"source\n")
        self.assertEqual(self.head(tree), source)
        self.assertEqual(self.head(), target)
        with self.assertRaisesRegex(g.GuardError, "merge_not_ready"):
            self.finish()
        candidate = self.trees / "candidate"
        (candidate / "base.txt").write_text("both intents\n")
        self.git("--literal-pathspecs", "add", "--", "base.txt", repo=candidate)
        self.finish()
        self.assertEqual(
            self.store.validate("candidate", "owner", str(self.checks()))["status"], "ok"
        )

    def test_sync_ignored_collision_preserved(self):
        self.create()
        ignored = self.trees / "worker/local.private"
        ignored.write_text("unique")
        with self.assertRaisesRegex(g.GuardError, "ignored_data_present"):
            self.store.sync("worker", "owner", self.base_oid, self.base_oid)
        self.assertEqual(ignored.read_text(), "unique")

    def test_sync_stale_head(self):
        self.topic_commit()
        with self.assertRaisesRegex(g.GuardError, "head_changed"):
            self.store.sync("worker", "owner", self.base_oid, self.base_oid)

    def test_inherited_merge_options_do_not_choose_ours(self):
        self.topic_commit("base.txt", "source\n")
        self.target_commit("base.txt", "target\n")
        self.git("config", "merge.autoStash", "true")
        self.git("config", "branch.integration/candidate.mergeOptions", "-Xours")
        r = self.candidate()
        self.assertEqual(r["status"], "conflict")

    def test_merge_failure_persists_intent(self):
        self.create()
        original = w.git

        def fail(repo, *args, **kw):
            if "merge" in args:
                raise g.GuardError("process_timeout")
            return original(repo, *args, **kw)

        with patch.object(w, "git", fail), self.assertRaisesRegex(g.GuardError, "process_timeout"):
            self.store.sync("worker", "owner", self.base_oid, self.base_oid)
        self.assertEqual(self.store.load("worker", "owner")["operation"]["status"], "intent")
        self.assertTrue((self.trees / "worker").exists())

    def test_commit_hook_failure_preserves_merge(self):
        self.topic_commit()
        self.candidate()
        hook = self.repo / ".git/hooks/pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o700)
        with self.assertRaises(g.GuardError):
            self.finish()
        r = self.store.resume("candidate", "owner")
        self.assertTrue(r["pending_intent"])
        self.assertIn("MERGE_HEAD", r["observed"]["operations"])


class Evidence(Repositories):
    def build(self):
        self.topic_commit()
        self.candidate()
        self.finish()
        return self.checks()

    def test_semantic_interaction_both_pass_alone_combination_fails(self):
        (self.repo / "factor").write_text("1")
        (self.repo / "quantity").write_text("10")
        self.git("add", "--", "factor", "quantity")
        self.git("commit", "-m", "invariant baseline")
        self.base_oid = self.head()
        tree, _ = self.topic_commit("factor", "10")
        self.target_commit("quantity", "20")
        command = [
            sys.executable,
            "-c",
            "from pathlib import Path;"
            "assert int(Path('factor').read_text())*int(Path('quantity').read_text())<=100",
        ]
        for repo in (self.repo, tree):
            self.assertEqual(subprocess.run(command, cwd=repo, capture_output=True).returncode, 0)
        self.candidate()
        self.finish()
        r = self.store.validate("candidate", "owner", str(self.checks(command)))
        self.assertEqual(r["status"], "validation_failed")
        with self.assertRaisesRegex(g.GuardError, "validation_required"):
            self.store.handover("candidate", "owner")
        self.assertTrue((self.trees / "candidate").exists())

    def test_target_changes_invalidate(self):
        plan = self.build()
        self.store.validate("candidate", "owner", str(plan))
        self.target_commit()
        with self.assertRaisesRegex(g.GuardError, "inputs_changed"):
            self.store.handover("candidate", "owner")

    def test_plan_and_config_changes_invalidate(self):
        plan = self.build()
        self.store.validate("candidate", "owner", str(plan))
        self.git("config", "test.setting", "changed")
        with self.assertRaisesRegex(g.GuardError, "validation_stale"):
            self.store.handover("candidate", "owner")
        self.store.validate("candidate", "owner", str(plan))
        plan.write_text(plan.read_text() + "\n")
        with self.assertRaisesRegex(g.GuardError, "validation_stale"):
            self.store.handover("candidate", "owner")

    def test_required_checks_empty_or_duplicate_refused(self):
        self.build()
        plan = self.base / "checks.json"
        for data in ([], [{"id": "x", "argv": ["true"], "timeout_seconds": 1}] * 2):
            plan.write_text(json.dumps(data))
            with self.assertRaises(g.GuardError):
                self.store.validate("candidate", "owner", str(plan))

    def test_test_modifies_tracked_file(self):
        self.build()
        plan = self.checks(
            [
                sys.executable,
                "-c",
                "from pathlib import Path;Path('base.txt').write_text('changed')",
            ]
        )
        result = self.store.validate("candidate", "owner", str(plan))
        self.assertEqual(result["status"], "validation_failed")
        self.assertEqual(result["manifest"]["validation"]["checks"][0]["reason"], "dirty_worktree")

    def test_test_leaves_ignored_file(self):
        self.build()
        plan = self.checks(
            [
                sys.executable,
                "-c",
                "from pathlib import Path;Path('cache.private').write_text('value')",
            ]
        )
        self.assertEqual(
            self.store.validate("candidate", "owner", str(plan))["status"], "validation_failed"
        )
        self.assertTrue((self.trees / "candidate/cache.private").exists())

    def test_failing_check_skips_rest_explicitly(self):
        plan = self.build()
        plan.write_text(
            json.dumps(
                [
                    {
                        "id": "fails",
                        "argv": [sys.executable, "-c", "raise SystemExit(1)"],
                        "timeout_seconds": 3,
                    },
                    {"id": "later", "argv": ["false"], "timeout_seconds": 3},
                ]
            )
        )
        r = self.store.validate("candidate", "owner", str(plan))
        self.assertEqual(
            [x["status"] for x in r["manifest"]["validation"]["checks"]], ["failed", "not_run"]
        )

    def test_timeout_and_secret_not_emitted(self):
        self.build()
        plan = self.checks(
            [sys.executable, "-c", "import sys,time;sys.stderr.write('SECRET');time.sleep(5)"]
        )
        data = json.loads(plan.read_text())
        data[0]["timeout_seconds"] = 1
        plan.write_text(json.dumps(data))
        r = self.store.validate("candidate", "owner", str(plan))
        self.assertEqual(r["status"], "validation_failed")
        self.assertNotIn("SECRET", json.dumps(r))

    def test_preflight_clean_conflict_invalid_objects(self):
        _, source = self.topic_commit()
        target = self.target_commit()
        r = w.preflight(str(self.repo), source, target)
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["effect"], "local_git_objects")
        with self.assertRaises(g.GuardError):
            w.preflight(str(self.repo), "f" * 40, target)

    def test_preflight_invalid_status_output_not_conflict(self):
        _, source = self.topic_commit()
        original = w.git

        def fake(repo, *args, **kw):
            return (b"", 1) if args[:1] == ("merge-tree",) else original(repo, *args, **kw)

        with (
            patch.object(w, "git", fake),
            self.assertRaisesRegex(g.GuardError, "merge_tree_operational_error"),
        ):
            w.preflight(str(self.repo), source, self.base_oid)

    def test_preflight_conflict_with_tree(self):
        _, source = self.topic_commit("base.txt", "source\n")
        target = self.target_commit("base.txt", "target\n")
        self.assertEqual(w.preflight(str(self.repo), source, target)["status"], "conflict")


class Safety(Repositories):
    def test_git_environment_redirect_refused(self):
        with (
            patch.dict(os.environ, {"GIT_INDEX_FILE": "/tmp/foreign-index"}),
            self.assertRaisesRegex(g.GuardError, "git_environment_override"),
        ):
            w.inspect(str(self.repo))

    def test_symlink_path_and_traversal_refused(self):
        link = self.base / "linked"
        link.symlink_to(self.repo, target_is_directory=True)
        for p in (str(link), str(self.repo / ".." / "repository")):
            with self.assertRaises(g.GuardError):
                w.canonical(p)
        outside = self.base / "elsewhere"
        outside.mkdir()
        (self.base / "alias").symlink_to(outside, target_is_directory=True)
        with self.assertRaises(g.GuardError):
            self.store.create(
                "worker",
                "owner",
                "task",
                "topic",
                str(self.base / "alias/new"),
                self.base_oid,
                "refs/heads/main",
            )

    def test_newline_unicode_and_metacharacter_filenames(self):
        self.create()
        tree = self.trees / "worker"
        paths = ["space name", "new\nline", "é", "-flag", ":(glob)*", "$(echo bad)"]
        for p in paths:
            (tree / p).write_text("value")
        self.git("--literal-pathspecs", "add", "--", *paths, repo=tree)
        self.git("commit", "-m", "literal names", repo=tree)
        self.assertFalse(w.inspect(str(tree))["dirty"])

    def test_state_symlink_world_readable_and_inside_repo(self):
        weak = self.base / "weak"
        weak.mkdir(mode=0o755)
        with self.assertRaisesRegex(g.GuardError, "state_directory_not_private"):
            w.Store(str(self.repo), str(weak))
        nested = self.repo / "state"
        nested.mkdir(mode=0o700)
        with self.assertRaisesRegex(g.GuardError, "state_inside_worktree"):
            w.Store(str(self.repo), str(nested))

    def test_manifest_generation_and_corruption(self):
        self.create()
        path = self.store.path("worker")
        m = self.store.load("worker", "owner")
        with self.assertRaisesRegex(g.GuardError, "manifest_generation_changed"):
            w.atomic_json(path, m, 999)
        original = path.read_bytes()
        path.write_text("{bad")
        with self.assertRaisesRegex(g.GuardError, "invalid_json"):
            self.store.resume("worker", "owner")
        self.assertTrue((self.trees / "worker").exists())
        path.write_bytes(original)

    def test_atomic_write_disk_failure_preserves_old(self):
        self.create()
        path = self.store.path("worker")
        original = path.read_bytes()
        m = self.store.load("worker", "owner")
        with (
            patch.object(w.os, "replace", side_effect=OSError("disk full")),
            self.assertRaises(OSError),
        ):
            self.store.save(m)
        self.assertEqual(path.read_bytes(), original)

    def test_moved_or_replaced_workspace_refused(self):
        self.create()
        path = self.trees / "worker"
        path.rename(self.base / "moved")
        path.mkdir()
        self.assertEqual(self.store.resume("worker", "owner")["state"], "retained")
        self.assertTrue((self.base / "moved/base.txt").exists())

    def test_run_and_workspace_locks_are_cooperative(self):
        self.create()
        with (
            w.lock(self.store.common, "run:worker"),
            self.assertRaisesRegex(g.GuardError, "lock_busy"),
        ):
            self.store.checkpoint("worker", "owner")
        with (
            w.lock(self.store.common, "workspace:" + str(self.trees / "worker")),
            self.assertRaisesRegex(g.GuardError, "lock_busy"),
        ):
            self.store.checkpoint("worker", "owner")

    def test_lock_file_not_unlinked(self):
        with w.lock(self.store.common, "example"):
            pass
        directory = self.store.common / "git-workflows-locks"
        before = {p.name: p.stat().st_ino for p in directory.iterdir()}
        with w.lock(self.store.common, "example"):
            pass
        self.assertEqual(before, {p.name: p.stat().st_ino for p in directory.iterdir()})

    def test_cleanup_retains_ignored_database_and_foreign_owner(self):
        self.create()
        file = self.trees / "worker/data.private"
        file.write_bytes(b"valuable local DB")
        r = self.store.cleanup("worker", "owner")
        self.assertIn("ignored_data_present", r["reasons"])
        self.assertEqual(file.read_bytes(), b"valuable local DB")
        with self.assertRaisesRegex(g.GuardError, "owner_or_run_mismatch"):
            self.store.cleanup("worker", "stranger")

    def test_bare_unborn_sparse_and_partial_explicit(self):
        bare = self.base / "bare"
        self.git("init", "--bare", str(bare))
        self.assertIn("bare_repository", w.inspect(str(bare))["unsupported"])
        unborn = self.base / "unborn"
        unborn.mkdir()
        self.git("init", repo=unborn)
        self.assertIn("unborn_head", w.inspect(str(unborn))["unsupported"])
        self.git("config", "core.sparseCheckout", "true")
        self.assertIn("sparse_checkout", w.inspect(str(self.repo))["unsupported"])
        self.git("config", "--unset", "core.sparseCheckout")
        self.git("config", "remote.origin.promisor", "true")
        self.assertIn("partial_clone", w.inspect(str(self.repo))["unsupported"])

    def test_lfs_and_submodule_detection(self):
        self.git("update-index", "--add", "--cacheinfo", "160000," + self.base_oid + ",module")
        self.assertIn("submodules", w.inspect(str(self.repo))["unsupported"])
        self.git("reset", "--", "module")
        (self.repo / ".gitattributes").write_text("*.bin filter=lfs\n")
        self.git("add", "--", ".gitattributes")
        self.git("commit", "-m", "lfs marker")
        self.assertIn("lfs", w.inspect(str(self.repo))["unsupported"])

    def test_stash_and_git_config_shared_worktree_lock_not_mutex(self):
        self.create()
        tree = self.trees / "worker"
        self.git("config", "shared.example", "yes", repo=tree)
        self.assertEqual(self.git("config", "shared.example"), b"yes\n")
        (tree / "base.txt").write_text("stash content")
        self.git("stash", "push", "-m", "fixture", repo=tree)
        self.assertIn(b"fixture", self.git("stash", "list"))
        self.git("worktree", "lock", str(tree))
        (tree / "edit").write_text("allowed by git lock")
        self.git("add", "--", "edit", repo=tree)
        self.git("commit", "-m", "not a writer mutex", repo=tree)
        self.assertTrue((tree / "edit").exists())


class WorktreesDirectory(Repositories):
    """Managed worktrees live in `<main checkout>/.worktrees/`, which is ignored."""

    def make(self, run="worker", path=None, name="topic"):
        return self.store.create(run, "owner", "task", name, path, self.base_oid, "refs/heads/main")

    def status(self):
        return self.git("status", "--porcelain").decode()

    def test_default_path_and_no_change_when_already_ignored(self):
        result = self.make()
        self.assertEqual(result["manifest"]["workspace"]["path"], str(self.trees / "worker"))
        self.assertFalse(result["gitignore_updated"])
        self.assertEqual(self.status(), "")

    def test_missing_rule_is_added_to_gitignore_and_exclude_once(self):
        (self.repo / ".gitignore").write_text("*.private")  # No trailing newline.
        self.git("commit", "-qam", "drop rule")
        self.base_oid = self.head()
        first = self.make()
        self.assertTrue(first["gitignore_updated"])
        self.assertEqual((self.repo / ".gitignore").read_text(), "*.private\n/.worktrees/\n")
        self.assertEqual(self.status().strip(), "M .gitignore")
        self.assertFalse(self.make("second", name="other")["gitignore_updated"])
        self.assertEqual((self.repo / ".git/info/exclude").read_text().count("/.worktrees/"), 1)
        # A branch without the .gitignore line still ignores the directory.
        self.git("checkout", "-q", "--", ".gitignore")
        self.assertEqual(self.status(), "")

    def test_paths_outside_or_deeper_than_the_directory_are_refused(self):
        for path in (self.base / "outside", self.repo / "inside", self.trees / "a/b"):
            with (
                self.subTest(path=path),
                self.assertRaisesRegex(g.GuardError, "workspace_outside_worktrees_dir"),
            ):
                self.make(path=str(path))
            self.assertFalse(path.exists())

    def test_tracked_or_symlinked_directory_is_refused(self):
        self.trees.mkdir()
        (self.trees / "tracked").write_text("x")
        self.git("add", "-f", "--", ".worktrees/tracked")
        with self.assertRaisesRegex(g.GuardError, "worktrees_dir_tracked"):
            self.make()
        self.git("rm", "-qrf", "--", ".worktrees")
        (self.base / "elsewhere").mkdir()
        self.trees.symlink_to(self.base / "elsewhere")
        with self.assertRaisesRegex(g.GuardError, "symlink_or_noncanonical_path"):
            self.make()
        self.assertEqual(list((self.base / "elsewhere").iterdir()), [])

    def test_creating_from_a_linked_worktree_uses_the_main_checkout(self):
        self.make()
        linked = w.Store(str(self.trees / "worker"), str(self.state))
        result = linked.create(
            "second", "owner", "task", "other", None, self.base_oid, "refs/heads/main"
        )
        self.assertEqual(result["manifest"]["workspace"]["path"], str(self.trees / "second"))


if __name__ == "__main__":
    unittest.main()
