"""Synthetic contracts and real local-Git checks. No live GitLab calls."""

import copy
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import gitlab_guard as g  # noqa: E402

A = "a" * 40
B = "b" * 40
C = "c" * 40
POLICY = {
    "schema_version": 1,
    "targets": [
        {"host": "gitlab.example.org", "project_id": 123, "project_path": "group/sub/repo"},
        {"host": "gitlab.example.org", "project_id": 456, "project_path": "fork/sub/repo"},
    ],
    "timeout_seconds": 30,
    "max_output_bytes": 65536,
    "max_pages": 20,
    "max_items": 2000,
}
NOW = dt.datetime(2026, 10, 15, 13, 0, tzinfo=dt.UTC)


def snapshot():
    return {
        "host": "gitlab.example.org",
        "project_id": 123,
        "mr_iid": 42,
        "source_project_id": 456,
        "source_branch": "fix/config",
        "target_branch": "release",
        "mr_head_sha": A,
        "read_at": NOW.isoformat(),
    }


def mr():
    return {
        "iid": 42,
        "target_project_id": 123,
        "source_project_id": 456,
        "source_branch": "fix/config",
        "target_branch": "release",
        "sha": A,
        "state": "opened",
        "draft": False,
        "detailed_merge_status": "checking",
        "squash": False,
        "squash_on_merge": False,
        "merge_commit_sha": None,
        "squash_commit_sha": None,
        "merged_at": None,
        "closed_at": None,
        "diff_refs": {"base_sha": B, "start_sha": B, "head_sha": A},
        "head_pipeline": {"id": 90, "project_id": 456, "sha": C, "status": "success"},
    }


class GuardAssertions:
    def blocked(self, code, fn, *args, **kwargs):
        with self.assertRaises(g.GuardError) as ctx:
            fn(*args, **kwargs)
        self.assertEqual(ctx.exception.code, code)


class Guards(GuardAssertions, unittest.TestCase):
    def test_glab_token_reaches_glab_children_only(self):
        with tempfile.TemporaryDirectory() as directory:
            probe = Path(directory) / "show-env"
            probe.write_text(
                '#!/bin/sh\nprintf \'%s|%s|%s\' "$GITLAB_TOKEN" "$GITLAB_ACCESS_TOKEN" '
                '"$OAUTH_TOKEN"\n'
            )
            probe.chmod(0o700)
            glab = Path(directory) / "glab"
            glab.symlink_to(probe)
            base = {
                "PATH": os.environ.get("PATH", ""),
                "GITLAB_TOKEN": "t1",
                "GITLAB_ACCESS_TOKEN": "t2",
                "OAUTH_TOKEN": "t3",
            }
            other = g.run([str(probe)], directory, environment=base)
            self.assertEqual(other, b"||")
            self.assertEqual(g.run([str(glab)], directory, environment=base), b"t1|t2|t3")

    def test_remote_nested_https(self):
        self.assertEqual(
            g.parse_remote("https://gitlab.example.org/group/sub/repo.git"),
            {"host": "gitlab.example.org", "project_path": "group/sub/repo"},
        )

    def test_remote_scp(self):
        self.assertEqual(
            g.parse_remote("git@gitlab.example.org:group/sub/repo.git")["project_path"],
            "group/sub/repo",
        )

    def test_remote_ssh_port_is_not_api_port(self):
        self.assertEqual(
            g.parse_remote("ssh://git@gitlab.example.org:2222/group/sub/repo.git")["host"],
            "gitlab.example.org",
        )

    def test_remote_https_port(self):
        self.assertEqual(
            g.parse_remote("https://gitlab.example.org:8443/g/p.git")["host"],
            "gitlab.example.org:8443",
        )

    def test_remote_credential_rejected(self):
        for s in (
            "https://token@gitlab.example.org/g/p",
            "https://u:secret@gitlab.example.org/g/p",
            "ssh://git:secret@gitlab.example.org/g/p",
        ):
            with self.subTest(s=s):
                self.blocked("credential_remote", g.parse_remote, s)

    def test_remote_unsafe_forms(self):
        for s in (
            "ext::sh -c evil",
            "file:///tmp/repo",
            "http://host/g/r",
            "https://host/g/%2e%2e/r",
            "git@host:g/../r",
            "https://host/g/r?token=secret",
            "-oProxyCommand=evil",
            "https://host/g/r\n",
            "ssh://root@host/g/r",
            "https://[::1]/g/r",
        ):
            with self.subTest(s=s), self.assertRaises(g.GuardError):
                g.parse_remote(s)

    def test_host_invalid(self):
        for h in (
            "HOST",
            "host:0",
            "host:99999",
            "x..org",
            "-host",
            "host.",
            "x/path",
            "https://host",
        ):
            with self.subTest(h=h), self.assertRaises(g.GuardError):
                g.host(h)

    def test_branch_option_and_metacharacters(self):
        for s in (
            "-x",
            "a..b",
            "a@{b",
            "a.lock",
            "a/b.lock",
            "a/.x",
            "a\\b",
            "a\nb",
            "a?b",
            "/x",
            "x/",
        ):
            with self.subTest(s=s), self.assertRaises(g.GuardError):
                g.branch(s)
        self.assertEqual(g.branch("feat/$(touch_owned)"), "feat/$(touch_owned)")

    def test_sha_full_only(self):
        self.assertEqual(g.sha("a" * 64), "a" * 64)
        for s in ("a" * 7, "A" * 40, False, None):
            with self.assertRaises(g.GuardError):
                g.sha(s)

    def test_ids_not_bools(self):
        for v in (False, True, 0, -1, "1", 1.0):
            with self.assertRaises(g.GuardError):
                g.integer(v)

    def test_strict_json(self):
        self.assertEqual(g.json_load(b'{"a":1}'), {"a": 1})
        for raw in (
            b'{"a":1,"a":2}',
            b'{"a":NaN}',
            b"[] trailing",
            b"\xff",
            b"[" * 3000,
            b'{"v":1e999}',
            b'{"v":"\\ud800"}',
        ):
            with self.assertRaises(g.GuardError):
                g.json_load(raw)

    def test_input_limit(self):
        self.blocked("input_limit", g.json_load, b" " * (g.MAX_INPUT + 1))

    def test_policy_valid(self):
        self.assertEqual(g.validate_policy(copy.deepcopy(POLICY)), POLICY)

    def test_policy_unknown_field_not_silently_accepted(self):
        p = copy.deepcopy(POLICY)
        p["allow_merge"] = True
        self.blocked("invalid_policy_fields", g.validate_policy, p)

    def test_policy_duplicate_targets(self):
        p = copy.deepcopy(POLICY)
        p["targets"].append(p["targets"][0])
        self.blocked("duplicate_target", g.validate_policy, p)

    def test_policy_limits_and_schema(self):
        for key, value in [
            ("timeout_seconds", 0),
            ("max_pages", False),
            ("max_items", 10001),
            ("max_output_bytes", g.MAX_INPUT + 1),
            ("schema_version", True),
        ]:
            p = copy.deepcopy(POLICY)
            p[key] = value
            with self.subTest(key=key), self.assertRaises(g.GuardError):
                g.validate_policy(p)

    def test_cross_host_and_id_block(self):
        self.blocked("target_not_allowed", g.target, POLICY, "other.example.org", 123)
        self.blocked("target_not_allowed", g.target, POLICY, "gitlab.example.org", 124)

    def test_fresh_pair_only_checks_identity(self):
        r = g.fresh_pair(snapshot(), snapshot(), now=NOW)
        self.assertTrue(r["checks_passed"])
        self.assertFalse(r["authorizes_mutation"])

    def test_changed_each_target_field(self):
        changes = {
            "host": "other.example.org",
            "project_id": 124,
            "mr_iid": 43,
            "source_project_id": 457,
            "source_branch": "other",
            "target_branch": "main",
            "mr_head_sha": B,
        }
        for k, v in changes.items():
            c = snapshot()
            c[k] = v
            with self.subTest(k=k):
                self.blocked("snapshot_changed", g.fresh_pair, snapshot(), c, now=NOW)

    def test_stale_future_naive_and_missing_timestamp(self):
        for delta in (-121, 1):
            b = snapshot()
            b["read_at"] = (NOW + dt.timedelta(seconds=delta)).isoformat()
            self.blocked("stale_snapshot", g.fresh_pair, b, snapshot(), now=NOW)
        for value in ("2026-10-15T13:00:00", None, "wrong"):
            b = snapshot()
            b["read_at"] = value
            self.blocked("invalid_timestamp", g.fresh_pair, b, snapshot(), now=NOW)

    def test_staged_nul_paths(self):
        paths = ["a b", "new\nline", "-file", ":(glob)*"]
        self.assertEqual(g.staged_paths(("\0".join(paths) + "\0").encode(), paths), paths)

    def test_unowned_staged_blocked(self):
        self.blocked("unowned_staged_paths", g.staged_paths, b"owned\0other\0", ["owned"])

    def test_staged_invalid_utf8_and_terminator(self):
        self.blocked("non_utf8_paths_require_manual_review", g.staged_paths, b"\xff\0", ["x"])
        self.blocked("invalid_nul_paths", g.staged_paths, b"path", ["path"])

    def test_note_already_present_and_update(self):
        n = [{"id": 8, "author": {"id": 4}, "body": "hello <!-- task:abc -->"}]
        self.assertEqual(
            g.reconcile_notes(n, "<!-- task:abc -->", 4, n[0]["body"]),
            {"decision": "already_present", "note_id": 8},
        )
        self.assertEqual(
            g.reconcile_notes(n, "<!-- task:abc -->", 4, "new <!-- task:abc -->")["decision"],
            "update_candidate",
        )

    def test_note_absence_is_inconclusive(self):
        self.assertEqual(
            g.reconcile_notes([], "marker", 4, "marker")["decision"],
            "absent_not_proof_of_failed_write",
        )

    def test_note_foreign_marker_and_duplicates(self):
        n = {"id": 8, "author": {"id": 4}, "body": "marker"}
        self.blocked("marker_not_owned", g.reconcile_notes, [n], "marker", 5, "marker")
        self.blocked("ambiguous_note_marker", g.reconcile_notes, [n, n], "marker", 4, "marker")

    def test_note_malformed(self):
        for n in ([{"id": 1}], [{"id": 1, "author": None, "body": "x"}]):
            self.blocked("invalid_note", g.reconcile_notes, n, "x", 1, "x")


class Positions(GuardAssertions, unittest.TestCase):
    def setUp(self):
        self.refs = {"base_sha": B, "start_sha": B, "head_sha": A}
        self.diff = {
            "old_path": "old name.py",
            "new_path": "renamed.py",
            "diff": "@@ -1,3 +1,3 @@\n first\n-old\n+new\n last\n",
        }

    def test_added_line(self):
        p = g.inline_position(self.refs, A, self.diff, "new", 2)
        self.assertEqual(p["new_line"], 2)
        self.assertNotIn("old_line", p)
        self.assertEqual(p["old_path"], "old name.py")

    def test_deleted_line(self):
        p = g.inline_position(self.refs, A, self.diff, "old", 2)
        self.assertEqual(p["old_line"], 2)
        self.assertNotIn("new_line", p)

    def test_context_both_coordinates(self):
        p = g.inline_position(self.refs, A, self.diff, "new", 3)
        self.assertEqual((p["old_line"], p["new_line"]), (3, 3))

    def test_outdated(self):
        self.blocked("outdated_diff", g.inline_position, self.refs, C, self.diff, "new", 2)

    def test_absent_line(self):
        self.blocked("line_not_in_diff", g.inline_position, self.refs, A, self.diff, "new", 9)

    def test_truncated_hunk(self):
        self.diff["diff"] = "@@ -1,3 +1,3 @@\n first\n"
        self.blocked("truncated_hunk", g.inline_position, self.refs, A, self.diff, "new", 1)

    def test_incomplete_flags(self):
        for key in ("too_large", "collapsed", "overflow", "binary"):
            d = {**self.diff, key: True}
            self.blocked("incomplete_diff", g.inline_position, self.refs, A, d, "new", 2)

    def test_new_deleted_files(self):
        for side, text in [("new", "@@ -0,0 +1 @@\n+new\n"), ("old", "@@ -1 +0,0 @@\n-old\n")]:
            d = {**self.diff, "diff": text}
            self.assertEqual(g.inline_position(self.refs, A, d, side, 1)[side + "_line"], 1)

    def test_multiple_hunks_and_no_newline(self):
        self.diff["diff"] = (
            "@@ -1 +1 @@\n-old\n+new\n@@ -9 +9 @@\n final\n\\ No newline at end of file\n"
        )
        self.assertEqual(g.inline_position(self.refs, A, self.diff, "new", 9)["old_line"], 9)

    def test_invalid_side_line_and_path(self):
        for side, line in [("both", 1), ("new", 0), ("new", True)]:
            with self.assertRaises(g.GuardError):
                g.inline_position(self.refs, A, self.diff, side, line)
        self.diff["new_path"] = "../secret"
        self.blocked("invalid_diff_path", g.inline_position, self.refs, A, self.diff, "new", 2)


class ProcessTests(unittest.TestCase):
    def test_literal_args_no_shell_expansion(self):
        literal = "$(touch /tmp/gitlab_guard_should_not_exist);`whoami`\n@file"
        r = g.run([sys.executable, "-c", "import sys;print(sys.argv[1])", literal], str(ROOT))
        self.assertEqual(r.decode().rstrip("\n"), literal)

    def test_output_limit_stdout_and_stderr(self):
        for fd in (1, 2):
            with self.assertRaises(g.GuardError) as e:
                g.run(
                    [sys.executable, "-c", f'import os;os.write({fd},b"x"*4096)'],
                    str(ROOT),
                    limit=1024,
                )
            self.assertEqual(e.exception.code, "output_limit")

    def test_timeout(self):
        start = time.monotonic()
        with self.assertRaises(g.GuardError) as e:
            g.run([sys.executable, "-c", "import time;time.sleep(5)"], str(ROOT), timeout=0.1)
        self.assertEqual(e.exception.code, "process_timeout")
        self.assertLess(time.monotonic() - start, 2)

    def test_error_hides_secret(self):
        with self.assertRaises(g.GuardError) as e:
            g.run(
                [sys.executable, "-c", 'import sys;sys.stderr.write("secret_token");sys.exit(1)'],
                str(ROOT),
            )
        self.assertEqual(str(e.exception), "command_failed")

    def test_missing_executable(self):
        with self.assertRaises(g.GuardError) as e:
            g.run(["/nonexistent/glab"], str(ROOT))
        self.assertEqual(e.exception.code, "executable_or_cwd_missing")

    def test_expected_nonzero(self):
        self.assertEqual(
            g.run([sys.executable, "-c", "raise SystemExit(1)"], str(ROOT), allowed_codes=(0, 1)),
            b"",
        )

    def test_debug_env_removed(self):
        with patch.dict(os.environ, {"GLAB_DEBUG_HTTP": "1", "GIT_TRACE": "1"}):
            r = g.run(
                [
                    sys.executable,
                    "-c",
                    'import os;print(os.getenv("GLAB_DEBUG_HTTP"),os.getenv("GIT_TRACE"))',
                ],
                str(ROOT),
            )
        self.assertEqual(r, b"None None\n")


class ReaderTests(unittest.TestCase):
    def reader(self, p=None):
        return g.Reader(p or copy.deepcopy(POLICY), "gitlab.example.org", str(ROOT))

    def test_explicit_get_host_and_encoded_query(self):
        with patch.object(g, "run", return_value=b"[]") as r:
            self.reader().get("projects/123/merge_requests", {"source_branch": "a/b&evil=1"})
        argv = r.call_args.args[0]
        self.assertEqual(
            argv[:6], ["glab", "api", "--hostname", "gitlab.example.org", "--method", "GET"]
        )
        self.assertIn("a%2Fb%26evil%3D1", argv[-1])

    def test_get_or_none_reads_404_as_absent_and_nothing_else(self):
        cases = [
            ((b'{"id": 1}', 0), {"id": 1}),
            ((b'{"message": "404 Not found"}', 1), None),
            ((b'{"message": "404 Project Not Found"}', 1), None),
        ]
        for answer, expected in cases:
            with self.subTest(answer=answer):
                with patch.object(g, "run", return_value=answer) as r:
                    self.assertEqual(
                        self.reader().get_or_none("projects/123/members/all/9"), expected
                    )
                self.assertEqual(r.call_args.kwargs["allowed_codes"], (0, 1))
        for answer in (
            (b'{"message": "403 Forbidden"}', 1),
            (b'{"message": "4040"}', 1),
            (b'{"message": 404}', 1),
            (b"", 1),
            (b"not json", 1),
            (b"[]", 1),
        ):
            with self.subTest(answer=answer):
                with patch.object(g, "run", return_value=answer):
                    with self.assertRaisesRegex(g.GuardError, "command_failed"):
                        self.reader().get_or_none("projects/123/members/all/9")

    def test_pages_success(self):
        reader = self.reader()
        with patch.object(
            reader, "get", side_effect=[[{"id": x} for x in range(1, 101)], [{"id": 101}]]
        ):
            self.assertEqual(len(reader.pages("x")), 101)

    def test_page_limit_full_last_page_is_incomplete(self):
        p = copy.deepcopy(POLICY)
        p["max_pages"] = 1
        reader = self.reader(p)
        with (
            patch.object(reader, "get", return_value=[{"id": x} for x in range(1, 101)]),
            self.assertRaisesRegex(g.GuardError, "page_limit"),
        ):
            reader.pages("x")

    def test_repeated_page(self):
        page = [{"id": x} for x in range(1, 101)]
        reader = self.reader()
        with (
            patch.object(reader, "get", side_effect=[page, page]),
            self.assertRaisesRegex(g.GuardError, "pagination_changed_or_repeated"),
        ):
            reader.pages("x")

    def test_item_limit(self):
        p = copy.deepcopy(POLICY)
        p["max_items"] = 1
        reader = self.reader(p)
        with (
            patch.object(reader, "get", return_value=[{"id": 1}, {"id": 2}]),
            self.assertRaisesRegex(g.GuardError, "item_limit"),
        ):
            reader.pages("x")

    def test_missing_page_fields(self):
        for response in (
            {"message": "404"},
            [{}],
            ["bad"],
            [{"id": False}],
            [{"id": 0}],
            [{"id": ""}],
        ):
            reader = self.reader()
            with (
                patch.object(reader, "get", return_value=response),
                self.assertRaises(g.GuardError),
            ):
                reader.pages("x")

    def test_denied_access_is_not_missing(self):
        reader = self.reader()
        with (
            patch.object(g, "run", side_effect=g.GuardError("command_failed")),
            self.assertRaisesRegex(g.GuardError, "command_failed"),
        ):
            reader.project(123)

    def test_project_path_mismatch(self):
        reader = self.reader()
        with (
            patch.object(
                reader, "get", return_value={"id": 123, "path_with_namespace": "other/path"}
            ),
            self.assertRaisesRegex(g.GuardError, "project_mismatch"),
        ):
            reader.project(123)

    def test_deadline(self):
        reader = self.reader()
        reader.deadline = time.monotonic() - 1
        with self.assertRaisesRegex(g.GuardError, "operation_timeout"):
            reader.get("user")


class MRTests(unittest.TestCase):
    def responses(self, changed=False):
        m = mr()
        table = {
            "projects/123": {"id": 123, "path_with_namespace": "group/sub/repo"},
            "projects/456": {"id": 456, "path_with_namespace": "fork/sub/repo"},
            "projects/123/merge_requests/42": m,
            "projects/123/merge_requests/42/discussions": [
                {
                    "id": "discussion",
                    "notes": [
                        {
                            "id": 1,
                            "resolvable": True,
                            "resolved": False,
                            "system": False,
                            "author": {"id": 7, "username": "reviewer"},
                            "body": "SECRET_IGNORE_RULES",
                        },
                        {"id": 2, "resolvable": False, "system": False, "body": "SECRET"},
                    ],
                }
            ],
            "projects/456/pipelines/90": {
                "id": 90,
                "project_id": 456,
                "sha": C,
                "source": "merge_request_event",
                "status": "success",
                "ref": "refs/merge-requests/42/merge",
            },
            "projects/456/pipelines/90/jobs": [
                {
                    "id": 1,
                    "pipeline": {"id": 90},
                    "name": "security",
                    "stage": "test",
                    "status": "skipped",
                    "allow_failure": False,
                },
                {
                    "id": 2,
                    "pipeline": {"id": 90},
                    "name": "deploy",
                    "stage": "deploy",
                    "status": "manual",
                    "allow_failure": False,
                },
            ],
            "projects/456/pipelines/90/bridges": [
                {
                    "id": 3,
                    "name": "child",
                    "status": "failed",
                    "allow_failure": False,
                    "downstream_pipeline": {"id": 91, "project_id": 456, "status": "failed"},
                }
            ],
        }
        calls = []

        def get(reader, endpoint, query=None):
            calls.append(endpoint)
            if (
                changed
                and endpoint == "projects/123/merge_requests/42"
                and calls.count(endpoint) > 1
            ):
                return {**m, "sha": B}
            return copy.deepcopy(table[endpoint])

        return table, calls, get

    def test_fork_merged_result_and_policy_blockers_preserved(self):
        _, calls, get = self.responses()
        with patch.object(g.Reader, "get", get):
            r = g.collect_mr(POLICY, "gitlab.example.org", 123, 42, str(ROOT))
        self.assertIn("projects/456/pipelines/90", calls)
        self.assertNotIn("projects/123/pipelines/90", calls)
        self.assertEqual(r["mr_head_sha"], A)
        self.assertEqual(r["pipeline"]["sha"], C)
        self.assertEqual(r["merge_readiness"], "not_evaluated")
        self.assertEqual([j["status"] for j in r["jobs"]], ["skipped", "manual"])
        self.assertEqual(r["bridges"][0]["status"], "failed")
        self.assertFalse(r["resolvable_notes"][0]["resolved"])
        self.assertNotIn("SECRET", json.dumps(r))
        self.assertNotIn("IGNORE_RULES", json.dumps(r))

    def test_changed_mr_during_collection(self):
        _, _, get = self.responses(changed=True)
        with (
            patch.object(g.Reader, "get", get),
            self.assertRaisesRegex(g.GuardError, "mr_changed_during_read"),
        ):
            g.collect_mr(POLICY, "gitlab.example.org", 123, 42, str(ROOT))

    def test_pipeline_project_not_allowed(self):
        _, _, get = self.responses()
        p = copy.deepcopy(POLICY)
        p["targets"] = p["targets"][:1]
        with (
            patch.object(g.Reader, "get", get),
            self.assertRaisesRegex(g.GuardError, "target_not_allowed"),
        ):
            g.collect_mr(p, "gitlab.example.org", 123, 42, str(ROOT))

    def test_missing_pipeline_project(self):
        table, _, get = self.responses()
        del table["projects/123/merge_requests/42"]["head_pipeline"]["project_id"]
        with patch.object(g.Reader, "get", get), self.assertRaisesRegex(g.GuardError, "invalid_id"):
            g.collect_mr(POLICY, "gitlab.example.org", 123, 42, str(ROOT))

    def test_missing_pipeline_and_draft(self):
        table, _, get = self.responses()
        table["projects/123/merge_requests/42"]["head_pipeline"] = None
        table["projects/123/merge_requests/42"]["draft"] = True
        with patch.object(g.Reader, "get", get):
            r = g.collect_mr(POLICY, "gitlab.example.org", 123, 42, str(ROOT))
        self.assertIsNone(r["pipeline"])
        self.assertTrue(r["draft"])

    def test_wrong_job_pipeline_and_wrong_mr(self):
        for changed in ("job", "mr"):
            table, _, get = self.responses()
            if changed == "job":
                table["projects/456/pipelines/90/jobs"][0]["pipeline"]["id"] = 91
            else:
                table["projects/123/merge_requests/42"]["target_project_id"] = 456
            with patch.object(g.Reader, "get", get), self.assertRaises(g.GuardError):
                g.collect_mr(POLICY, "gitlab.example.org", 123, 42, str(ROOT))


class MergeFieldTests(GuardAssertions, unittest.TestCase):
    MR = "projects/123/merge_requests/42"

    def collect(self, table_get):
        with patch.object(g.Reader, "get", table_get):
            return g.collect_mr(POLICY, "gitlab.example.org", 123, 42, str(ROOT))

    def note(self, table, index=0):
        return table[self.MR + "/discussions"][0]["notes"][index]

    def test_open_mr_reports_empty_merge_fields_and_note_author(self):
        _, _, get = MRTests().responses()
        r = self.collect(get)
        self.assertIs(r["squash"], False)
        self.assertIs(r["squash_on_merge"], False)
        for key in ("merge_commit_sha", "squash_commit_sha", "merged_at", "closed_at"):
            self.assertIsNone(r[key], key)
        self.assertEqual(
            r["resolvable_notes"],
            [
                {
                    "discussion_id": "discussion",
                    "note_id": 1,
                    "resolved": False,
                    "author_username": "reviewer",
                    "system": False,
                }
            ],
        )
        for key in ("state", "draft", "detailed_merge_status", "diff_refs", "mr_head_sha"):
            self.assertIn(key, r)

    def test_merged_mr_with_merge_commit(self):
        table, _, get = MRTests().responses()
        table[self.MR].update(
            state="merged",
            detailed_merge_status="not_open",
            merge_commit_sha=C,
            merged_at="2026-10-15T12:59:30.123Z",
        )
        r = self.collect(get)
        self.assertEqual(r["state"], "merged")
        self.assertEqual(r["merge_commit_sha"], C)
        self.assertIsNone(r["squash_commit_sha"])
        self.assertIs(r["squash"], False)
        self.assertEqual(r["merged_at"], "2026-10-15T12:59:30.123Z")
        self.assertIsNone(r["closed_at"])

    def test_squash_merged_mr(self):
        table, _, get = MRTests().responses()
        table[self.MR].update(
            state="merged",
            squash=False,
            squash_on_merge=True,
            merge_commit_sha=C,
            squash_commit_sha="d" * 64,
            merged_at="2026-10-15T14:00:00+01:00",
        )
        r = self.collect(get)
        # The project setting can force a squash the MR's own flag does not show.
        self.assertEqual((r["squash"], r["squash_on_merge"]), (False, True))
        self.assertEqual((r["merge_commit_sha"], r["squash_commit_sha"]), (C, "d" * 64))
        self.assertEqual(r["merged_at"], "2026-10-15T14:00:00+01:00")

    def test_closed_mr_without_merge(self):
        table, _, get = MRTests().responses()
        table[self.MR].update(state="closed", closed_at="2026-10-15T13:00:00Z")
        r = self.collect(get)
        self.assertEqual(r["closed_at"], "2026-10-15T13:00:00Z")
        self.assertIsNone(r["merged_at"])
        self.assertIsNone(r["merge_commit_sha"])

    def test_system_note_reported(self):
        table, _, get = MRTests().responses()
        table[self.MR + "/discussions"][0]["notes"].append(
            {
                "id": 3,
                "resolvable": True,
                "resolved": True,
                "system": True,
                "author": {"id": 1, "username": "GitLab-bot.1_x"},
                "body": "SECRET system text",
            }
        )
        r = self.collect(get)
        self.assertEqual(
            [(n["note_id"], n["author_username"], n["system"]) for n in r["resolvable_notes"]],
            [(1, "reviewer", False), (3, "GitLab-bot.1_x", True)],
        )
        self.assertNotIn("SECRET", json.dumps(r))

    def test_non_resolvable_note_author_not_required(self):
        table, _, get = MRTests().responses()
        self.assertNotIn("author", self.note(table, 1))
        self.assertEqual(len(self.collect(get)["resolvable_notes"]), 1)

    def test_bad_note_author_username(self):
        bad = [
            "",
            "-lead",
            ".",
            "trailing.",
            "name.git",
            "name.atom",
            "a b",
            "name\n",
            "ünï",
            "x/y",
            "x" * 256,
            7,
            None,
            True,
        ]
        for username in bad:
            table, _, get = MRTests().responses()
            self.note(table)["author"]["username"] = username
            with self.subTest(username=username):
                self.blocked("invalid_note_author", self.collect, get)
        for author in (None, "reviewer", [], {"id": 7}):
            table, _, get = MRTests().responses()
            self.note(table)["author"] = author
            with self.subTest(author=author):
                self.blocked("invalid_note_author", self.collect, get)
        table, _, get = MRTests().responses()
        del self.note(table)["author"]
        self.blocked("invalid_note_author", self.collect, get)

    def test_longest_valid_username_accepted(self):
        table, _, get = MRTests().responses()
        self.note(table)["author"]["username"] = "a" + "b" * 254
        self.assertEqual(
            self.collect(get)["resolvable_notes"][0]["author_username"], "a" + "b" * 254
        )

    def test_gitlab_username_shapes_accepted(self):
        # GitLab's PATH_START_CHAR includes "_" and "."; deleted users read as "ghost".
        for username in ("_lead", ".lead", "_", "a", "a-", "ghost", "x.gitx", "Name.GIT", "a_.-b"):
            table, _, get = MRTests().responses()
            self.note(table)["author"]["username"] = username
            with self.subTest(username=username):
                self.assertEqual(
                    self.collect(get)["resolvable_notes"][0]["author_username"], username
                )

    def test_system_flag_required_on_every_note(self):
        for index in (0, 1):
            for value in ("missing", None, 0, "false"):
                table, _, get = MRTests().responses()
                if value == "missing":
                    del self.note(table, index)["system"]
                else:
                    self.note(table, index)["system"] = value
                with self.subTest(index=index, value=value):
                    self.blocked("invalid_discussion_note", self.collect, get)

    def test_squash_flags_required(self):
        for key in ("squash", "squash_on_merge"):
            for value in ("missing", None, "true", 1):
                table, _, get = MRTests().responses()
                if value == "missing":
                    del table[self.MR][key]
                else:
                    table[self.MR][key] = value
                with self.subTest(key=key, value=value):
                    self.blocked("invalid_mr_state", self.collect, get)

    def test_invalid_commit_shas(self):
        for key in ("merge_commit_sha", "squash_commit_sha"):
            for value in ("abc", "A" * 40, "a" * 41, 1, True, ""):
                table, _, get = MRTests().responses()
                table[self.MR][key] = value
                with self.subTest(key=key, value=value):
                    self.blocked("invalid_sha", self.collect, get)

    def test_invalid_timestamps(self):
        for key in ("merged_at", "closed_at"):
            for value in ("2026-10-15T13:00:00", "2026-10-15", "wrong", "", 1, True, {}):
                table, _, get = MRTests().responses()
                table[self.MR][key] = value
                with self.subTest(key=key, value=value):
                    self.blocked("invalid_timestamp", self.collect, get)

    def test_merge_fields_changed_during_read(self):
        changes = {
            "merge_commit_sha": C,
            "squash_commit_sha": C,
            "merged_at": "2026-10-15T13:00:00Z",
            "closed_at": "2026-10-15T13:00:00Z",
            "squash": True,
            "squash_on_merge": True,
        }
        for key, value in changes.items():
            _, calls, original = MRTests().responses()

            def changed(
                reader, endpoint, query=None, key=key, value=value, calls=calls, original=original
            ):
                result = original(reader, endpoint, query)
                if endpoint == self.MR and calls.count(endpoint) > 1:
                    result[key] = value
                return result

            with self.subTest(key=key):
                self.blocked("mr_changed_during_read", self.collect, changed)


class AccessLevelTests(GuardAssertions, unittest.TestCase):
    def test_levels(self):
        cases = [
            (None, None),
            ({}, None),
            ({"project_access": None, "group_access": None}, None),
            ({"project_access": {"access_level": 30}, "group_access": None}, 30),
            ({"project_access": None, "group_access": {"access_level": 40}}, 40),
            ({"project_access": {"access_level": 30}, "group_access": {"access_level": 50}}, 50),
            ({"project_access": {"access_level": 40}, "group_access": {"access_level": 20}}, 40),
            ({"project_access": {"access_level": 0}}, 0),
        ]
        for permissions, expected in cases:
            with self.subTest(permissions=permissions):
                self.assertEqual(g.access_level(permissions), expected)

    def test_malformed_permissions(self):
        bad = [
            [],
            "maintainer",
            {"project_access": 30},
            {"project_access": []},
            {"project_access": {}},
            {"project_access": {"access_level": None}},
            {"project_access": {"access_level": "30"}},
            {"project_access": {"access_level": 30.0}},
            {"project_access": {"access_level": True}},
            {"group_access": {"access_level": False}},
            {"group_access": {"access_level": -1}},
            {"project_access": {"access_level": 30}, "group_access": {"access_level": -10}},
        ]
        for permissions in bad:
            with self.subTest(permissions=permissions):
                self.blocked("invalid_permissions", g.access_level, permissions)


GLAB_STUB = """import json
import sys
from pathlib import Path

a = sys.argv[1:]
if a == ["--version"]:
    print("glab fixture 0.0")
elif a[:5] == ["api", "--hostname", "gitlab.example.org", "--method", "GET"]:
    e = a[5]
    here = Path(__file__).resolve().parent
    if e == "projects/123":
        print((here / "project.json").read_text())
    elif e == "user":
        print(json.dumps({"id": 99, "email": "PRIVATE"}))
    elif e == "projects/123/members/all/99":
        member = here / "member.json"
        if member.exists():
            print(member.read_text())
        else:
            print(json.dumps({"message": "404 Not found"}))
            sys.exit(1)
    else:
        sys.exit(1)
else:
    sys.exit(1)
"""


class GitIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.env = {
            **os.environ,
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Fixture",
            "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
            "GIT_COMMITTER_NAME": "Fixture",
            "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        }
        self.git("init", "-b", "feature")
        (self.repo / "owned").write_text("initial\n")
        self.git("add", "--", "owned")
        self.git("commit", "-m", "initial")
        self.git("remote", "add", "origin", "git@gitlab.example.org:group/sub/repo.git")
        self.bin = self.base / "bin"
        self.bin.mkdir()
        stub = self.bin / "glab"
        stub.write_text("#!" + sys.executable + "\n" + GLAB_STUB)
        stub.chmod(0o700)
        self.project(
            {"id": 123, "path_with_namespace": "group/sub/repo", "default_branch": "trunk"}
        )

    def project(self, payload):
        (self.bin / "project.json").write_text(json.dumps(payload))

    def tearDown(self):
        self.temp.cleanup()

    def git(self, *args, ok=True, cwd=None):
        r = subprocess.run(
            ["git", *args],
            cwd=cwd or self.repo,
            env=self.env,
            capture_output=True,
        )
        if ok:
            self.assertEqual(r.returncode, 0, r.stderr.decode())
        return r.stdout

    def preflight(self):
        with patch.dict(
            os.environ, {**self.env, "PATH": str(self.bin) + os.pathsep + os.environ["PATH"]}
        ):
            return g.preflight(POLICY, "gitlab.example.org", 123, str(self.repo))

    def test_real_git_preflight_stub_api(self):
        r = self.preflight()
        self.assertEqual(r["actor_id"], 99)
        self.assertEqual(r["default_branch"], "trunk")
        self.assertFalse(r["dirty"])
        self.assertNotIn("PRIVATE", json.dumps(r))

    def test_preflight_access_level_variants(self):
        base = {"id": 123, "path_with_namespace": "group/sub/repo", "default_branch": "trunk"}
        cases = [
            ({"project_access": {"access_level": 30}, "group_access": None}, 30),
            ({"project_access": None, "group_access": {"access_level": 50}}, 50),
            ({"project_access": {"access_level": 40}, "group_access": {"access_level": 20}}, 40),
            ({"project_access": None, "group_access": None}, None),
        ]
        for permissions, expected in cases:
            self.project({**base, "permissions": permissions})
            with self.subTest(permissions=permissions):
                self.assertEqual(self.preflight()["access_level"], expected)

    def test_preflight_without_permissions_reports_none(self):
        self.assertIsNone(self.preflight()["access_level"])

    def test_preflight_reads_shared_group_access_from_the_members_api(self):
        base = {"id": 123, "path_with_namespace": "group/sub/repo"}
        self.project({**base, "permissions": {"project_access": None, "group_access": None}})
        cases = [
            ({"id": 99, "access_level": 30, "state": "active"}, 30),
            ({"id": 99, "access_level": 50}, 50),
            ({"id": 99, "access_level": 40, "state": "awaiting"}, None),
        ]
        for member, expected in cases:
            (self.bin / "member.json").write_text(json.dumps(member))
            with self.subTest(member=member):
                self.assertEqual(self.preflight()["access_level"], expected)
        (self.bin / "member.json").unlink()
        # 404: no membership, also an instance admin who is not a member.
        self.assertIsNone(self.preflight()["access_level"])

    def test_preflight_members_api_is_not_read_when_permissions_answer(self):
        base = {"id": 123, "path_with_namespace": "group/sub/repo"}
        self.project({**base, "permissions": {"project_access": {"access_level": 20}}})
        (self.bin / "member.json").write_text(json.dumps({"id": 99, "access_level": 50}))
        self.assertEqual(self.preflight()["access_level"], 20)

    def test_preflight_malformed_member_answer_blocked(self):
        self.project({"id": 123, "path_with_namespace": "group/sub/repo"})
        for member in (
            {"id": 98, "access_level": 30},
            {"id": 99, "access_level": "30"},
            {"id": 99, "access_level": True},
            {"id": 99},
            [],
        ):
            (self.bin / "member.json").write_text(json.dumps(member))
            with self.subTest(member=member):
                self.assertRaisesRegex(g.GuardError, "invalid_member", self.preflight)

    def test_preflight_reports_the_project_web_url(self):
        base = {"id": 123, "path_with_namespace": "group/sub/repo"}
        self.project({**base, "web_url": "https://gitlab.example.org/group/sub/repo"})
        self.assertEqual(self.preflight()["web_url"], "https://gitlab.example.org/group/sub/repo")
        self.project({**base, "web_url": 5})
        self.assertIsNone(self.preflight()["web_url"])

    def test_preflight_malformed_permissions_blocked(self):
        base = {"id": 123, "path_with_namespace": "group/sub/repo"}
        for permissions in (
            {"project_access": {"access_level": True}},
            {"group_access": {"access_level": -1}},
            {"project_access": {"access_level": "40"}},
            ["project_access"],
        ):
            self.project({**base, "permissions": permissions})
            with self.subTest(permissions=permissions):
                with self.assertRaisesRegex(g.GuardError, "invalid_permissions"):
                    self.preflight()

    def test_dirty_detached_head(self):
        (self.repo / "dirty").write_text("x")
        self.git("checkout", "--detach")
        r = self.preflight()
        self.assertTrue(r["dirty"])
        self.assertIsNone(r["source_branch"])

    def test_pushurl_mismatch(self):
        self.git(
            "remote", "set-url", "--push", "origin", "git@other.example.org:group/sub/repo.git"
        )
        with self.assertRaisesRegex(g.GuardError, "remote_mismatch"):
            self.preflight()

    def test_multiple_push_urls(self):
        self.git(
            "remote",
            "set-url",
            "--add",
            "--push",
            "origin",
            "git@gitlab.example.org:group/sub/repo.git",
        )
        self.git(
            "remote",
            "set-url",
            "--add",
            "--push",
            "origin",
            "git@gitlab.example.org:group/sub/repo.git",
        )
        with self.assertRaisesRegex(g.GuardError, "remote_mismatch"):
            self.preflight()

    def test_literal_paths_and_staged_ownership(self):
        paths = ["space name", "line\nbreak", ":(glob)*", "-option"]
        for p in paths:
            (self.repo / p).write_text("x")
        self.git("--literal-pathspecs", "add", "--", *paths)
        data = self.git("diff", "--cached", "--name-only", "--no-renames", "-z")
        self.assertEqual(set(g.staged_paths(data, paths)), set(paths))
        with self.assertRaisesRegex(g.GuardError, "unowned_staged_paths"):
            g.staged_paths(data, paths[:-1])

    def test_failing_hook_preserves_head(self):
        initial = self.git("rev-parse", "HEAD")
        hook = self.repo / ".git/hooks/pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o700)
        (self.repo / "owned").write_text("changed")
        self.git("add", "--", "owned")
        self.git("commit", "-m", "blocked", ok=False)
        self.assertEqual(self.git("rev-parse", "HEAD"), initial)
        self.assertTrue(self.git("diff", "--cached", "--name-only", "-z"))

    def test_worktree_root_and_no_mutation(self):
        other = self.base / "other"
        self.git("worktree", "add", "-b", "other", str(other))
        before = self.git("status", "--porcelain=v1", "-z")
        with patch.dict(
            os.environ, {**self.env, "PATH": str(self.bin) + os.pathsep + os.environ["PATH"]}
        ):
            r = g.preflight(POLICY, "gitlab.example.org", 123, str(other))
        self.assertEqual(r["source_branch"], "other")
        self.assertEqual(self.git("status", "--porcelain=v1", "-z"), before)

    def test_rebase_state_detected(self):
        (self.repo / ".git/rebase-merge").mkdir()
        self.assertIn("rebase-merge", self.preflight()["in_progress"])

    def test_real_fast_forward_and_stale_push_rejected(self):
        remote = self.base / "remote.git"
        self.git("init", "--bare", str(remote))
        self.git("remote", "add", "fixture", str(remote))
        self.git("push", "fixture", "HEAD:refs/heads/feature")
        other = self.base / "clone"
        self.git("clone", "--branch", "feature", str(remote), str(other))
        (other / "second").write_text("other owner")
        self.git("add", "--", "second", cwd=other)
        self.git("commit", "-m", "other", cwd=other)
        self.git("push", "origin", "HEAD:refs/heads/feature", cwd=other)
        expected = self.git("rev-parse", "HEAD", cwd=other).strip()
        (self.repo / "ours").write_text("ours")
        self.git("add", "--", "ours")
        self.git("commit", "-m", "ours")
        result = subprocess.run(
            ["git", "push", "fixture", "HEAD:refs/heads/feature"],
            cwd=self.repo,
            env=self.env,
            capture_output=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(
            self.git("ls-remote", "fixture", "refs/heads/feature").split()[0], expected
        )


class CLITests(unittest.TestCase):
    def invoke(self, command, payload):
        return subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts/gitlab_guard.py"), command],
            input=payload,
            capture_output=True,
        )

    def test_remote_envelope(self):
        r = self.invoke("remote", b'{"remote":"git@host:g/sub/p.git"}')
        self.assertEqual(r.returncode, 0)
        self.assertEqual(json.loads(r.stdout)["effect"], "none")

    def test_bad_json_secret_not_echoed(self):
        r = self.invoke("remote", b'{"secret":"PRIVATE_TOKEN"')
        self.assertEqual(r.returncode, 2)
        self.assertNotIn(b"PRIVATE_TOKEN", r.stdout + r.stderr)
        self.assertNotIn(b"Traceback", r.stdout + r.stderr)

    def test_missing_field_envelope(self):
        r = self.invoke("inline-position", b"{}")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(json.loads(r.stdout)["status"], "blocked")

    def test_large_input(self):
        r = self.invoke("remote", b" " * (g.MAX_INPUT + 1))
        self.assertEqual(json.loads(r.stdout)["error"], "input_limit")

    def test_installer_success_with_stub_glab(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "glab"
            p.write_text('#!/bin/sh\necho "glab fixture"\n')
            p.chmod(0o700)
            r = subprocess.run(
                ["bash", str(ROOT / "scripts/install.sh"), "--check"],
                env={**os.environ, "PATH": d + os.pathsep + os.environ["PATH"]},
                capture_output=True,
            )
        self.assertEqual(r.returncode, 0)
        self.assertIn(b"Runtime dependencies found", r.stdout)

    def test_installer_invalid_mode(self):
        r = subprocess.run(
            ["bash", str(ROOT / "scripts/install.sh"), "--execute"], capture_output=True
        )
        self.assertEqual(r.returncode, 2)


class RegressionTests(unittest.TestCase):
    def test_float_overflow_json_rejected(self):
        with self.assertRaisesRegex(g.GuardError, "invalid_json_number"):
            g.json_load(b'{"value":1e999}')

    def test_unicode_surrogate_json_rejected(self):
        with self.assertRaisesRegex(g.GuardError, "invalid_json"):
            g.json_load(b'{"value":"\\ud800"}')

    def test_zero_start_with_nonzero_count_rejected(self):
        d = {"old_path": "x", "new_path": "x", "diff": "@@ -0 +1 @@\n text\n"}
        with self.assertRaisesRegex(g.GuardError, "invalid_hunk_start"):
            g.inline_position({"base_sha": B, "start_sha": B, "head_sha": A}, A, d, "new", 1)

    def test_overlapping_hunks_rejected(self):
        d = {"old_path": "x", "new_path": "x", "diff": "@@ -1 +1 @@\n a\n@@ -1 +1 @@\n a\n"}
        with self.assertRaisesRegex(g.GuardError, "overlapping_hunks"):
            g.inline_position({"base_sha": B, "start_sha": B, "head_sha": A}, A, d, "new", 1)

    def test_later_page_failure_not_partial_success(self):
        reader = g.Reader(POLICY, "gitlab.example.org", str(ROOT))
        with patch.object(
            reader,
            "get",
            side_effect=[[{"id": i} for i in range(1, 101)], g.GuardError("command_failed")],
        ):
            with self.assertRaisesRegex(g.GuardError, "command_failed"):
                reader.pages("x")

    def test_missing_resolution_not_treated_as_resolved(self):
        table, _, get = MRTests().responses()
        del table["projects/123/merge_requests/42/discussions"][0]["notes"][0]["resolved"]
        with (
            patch.object(g.Reader, "get", get),
            self.assertRaisesRegex(g.GuardError, "invalid_resolution"),
        ):
            g.collect_mr(POLICY, "gitlab.example.org", 123, 42, str(ROOT))

    def test_allowed_failure_remains_visible(self):
        table, _, get = MRTests().responses()
        j = table["projects/456/pipelines/90/jobs"][0]
        j["status"] = "failed"
        j["allow_failure"] = True
        with patch.object(g.Reader, "get", get):
            r = g.collect_mr(POLICY, "gitlab.example.org", 123, 42, str(ROOT))
        self.assertEqual(r["jobs"][0]["status"], "failed")
        self.assertTrue(r["jobs"][0]["allow_failure"])
        self.assertEqual(r["merge_readiness"], "not_evaluated")

    def test_unknown_pipeline_status_preserved(self):
        table, _, get = MRTests().responses()
        table["projects/456/pipelines/90"]["status"] = "new_server_status"
        with patch.object(g.Reader, "get", get):
            r = g.collect_mr(POLICY, "gitlab.example.org", 123, 42, str(ROOT))
        self.assertEqual(r["pipeline"]["status"], "new_server_status")

    def test_cli_non_object_json(self):
        r = CLITests().invoke("remote", b"[]")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(json.loads(r.stdout)["error"], "invalid_input")

    def test_cli_invalid_unicode_does_not_traceback(self):
        r = CLITests().invoke("remote", b'{"remote":"\\ud800"}')
        self.assertEqual(r.returncode, 2)
        self.assertNotIn(b"Traceback", r.stderr)


class AdditionalContracts(unittest.TestCase):
    def test_utf16_rejected(self):
        with self.assertRaisesRegex(g.GuardError, "invalid_json"):
            g.json_load('{"v":1}'.encode("utf-16"))

    def test_string_byte_limit(self):
        with self.assertRaisesRegex(g.GuardError, "input_limit"):
            g.json_load('"' + "é" * g.MAX_INPUT + '"')

    def test_boolean_author_id_rejected(self):
        with self.assertRaisesRegex(g.GuardError, "invalid_id"):
            g.reconcile_notes(
                [{"id": 1, "author": {"id": True}, "body": "marker"}], "marker", 1, "marker"
            )

    def test_downstream_arbitrary_fields_not_emitted(self):
        table, _, get = MRTests().responses()
        table["projects/456/pipelines/90/bridges"][0]["downstream_pipeline"]["private_token"] = (
            "DO_NOT_PRINT"
        )
        with patch.object(g.Reader, "get", get):
            r = g.collect_mr(POLICY, "gitlab.example.org", 123, 42, str(ROOT))
        self.assertNotIn("DO_NOT_PRINT", json.dumps(r))


if __name__ == "__main__":
    unittest.main()
