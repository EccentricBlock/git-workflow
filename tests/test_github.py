"""GitHub adapter contracts with fixtures shaped like live responses. No network."""

import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import core  # noqa: E402
import forge  # noqa: E402
import forge_github  # noqa: E402
import reader as reading  # noqa: E402

A = "a" * 40
B = "b" * 40
C = "c" * 40
POLICY = {
    "schema_version": 2,
    "targets": [
        {"forge": "github", "host": "github.com", "project_id": 11, "project_path": "Owner/Repo"},
        {"forge": "github", "host": "github.com", "project_id": 22, "project_path": "fork/Repo"},
    ],
    "timeout_seconds": 30,
    "max_output_bytes": 65536,
    "max_pages": 5,
    "max_items": 500,
}
PULL = "repos/Owner/Repo/pulls/7"
RUNS = f"repos/Owner/Repo/commits/{A}/check-runs"
STATUSES = f"repos/Owner/Repo/commits/{A}/status"
RULES = "repos/Owner/Repo/rules/branches/release%2Fv1"
BRANCH = "repos/Owner/Repo/branches/release%2Fv1"


def check_run(number, name, conclusion, status="completed", app=15368):
    return {
        "id": number,
        "name": name,
        "status": status,
        "conclusion": conclusion,
        "head_sha": A,
        "app": {"id": app, "slug": "github-actions"},
        "html_url": "https://github.com/SECRET_URL",
    }


class Fixture:
    def __init__(self):
        self.pull = {
            "number": 7,
            "state": "open",
            "draft": False,
            "merged": False,
            "merged_at": None,
            "closed_at": None,
            "mergeable": True,
            "mergeable_state": "unstable",
            "merge_commit_sha": C,  # The open pull request's throwaway test merge.
            "auto_merge": None,
            "body": "SECRET description",
            "head": {"sha": A, "ref": "fix/limit", "repo": {"id": 22, "full_name": "fork/Repo"}},
            "base": {"sha": B, "ref": "release/v1", "repo": {"id": 11}},
        }
        self.table = {
            "repos/Owner/Repo": {"id": 11, "full_name": "Owner/Repo"},
            "repos/fork/Repo": {"id": 22, "full_name": "fork/Repo"},
            PULL: self.pull,
            PULL + "/reviews": [
                {
                    "id": 5,
                    "state": "CHANGES_REQUESTED",
                    "user": {"login": "reviewer"},
                    "commit_id": A,
                    "body": "SECRET review",
                }
            ],
            RUNS: {
                "total_count": 3,
                "check_runs": [
                    check_run(1, "test", "success"),
                    check_run(2, "optional", "failure"),
                    check_run(3, "skipped", "skipped"),
                ],
            },
            STATUSES: {
                "state": "pending",
                "statuses": [{"id": 9, "context": "external/scan", "state": "pending"}],
            },
            RULES: [],
            BRANCH: {
                "protected": False,
                "protection": {
                    "enabled": False,
                    "required_status_checks": {
                        "enforcement_level": "off",
                        "contexts": [],
                        "checks": [],
                    },
                },
            },
            "repos/Owner/Repo/actions/runs": {
                "total_count": 1,
                "workflow_runs": [
                    {"id": 30, "name": "ci", "event": "pull_request", "status": "completed"}
                ],
            },
        }
        self.thread = {
            "id": "PRRT_1",
            "isResolved": False,
            "comments": {"nodes": [{"databaseId": 100, "author": {"login": "reviewer"}}]},
        }
        self.graph = {
            "databaseId": 11,
            "pullRequest": {
                "headRefOid": A,
                "reviewDecision": "CHANGES_REQUESTED",
                "mergeStateStatus": "UNSTABLE",
                "isInMergeQueue": False,
                "reviewThreads": {
                    "pageInfo": {"hasNextPage": False, "endCursor": "x"},
                    "nodes": [self.thread],
                },
            },
        }
        self.calls = []

    def get(self, endpoint, query=None):
        self.calls.append(endpoint)
        return copy.deepcopy(self.table[endpoint])

    def get_or_none(self, endpoint, query=None, unavailable=None):
        return copy.deepcopy(self.table.get(endpoint))

    def collect(self, policy=POLICY, get=None):
        get = get or self.get
        with (
            patch.object(reading.Reader, "get", lambda _, *a: get(*a)),
            patch.object(reading.Reader, "get_or_none", lambda _, *a: self.get_or_none(*a)),
            patch.object(
                reading.Reader,
                "graphql",
                lambda *a, **k: {"repository": copy.deepcopy(self.graph)},
            ),
        ):
            return forge.change_state(policy, "github.com", 11, 7)


class ChangeState(unittest.TestCase):
    def blocked(self, code, fixture, **kwargs):
        with self.assertRaises(core.GuardError) as ctx:
            fixture.collect(**kwargs)
        self.assertEqual(ctx.exception.code, code)

    def test_identity_checks_and_threads(self):
        r = Fixture().collect()
        self.assertEqual(
            (r["forge"], r["state"], r["source_project_id"], r["source_project_verified"]),
            ("github", "open", 22, True),
        )
        self.assertEqual((r["head_sha"], r["target_sha"]), (A, B))
        self.assertEqual(
            [(c["name"], c["kind"], c["status"], c["required"]) for c in r["checks"]],
            [
                ("test", "check_run", "passed", False),
                ("optional", "check_run", "failed", False),
                ("skipped", "check_run", "skipped", False),
                ("external/scan", "status", "pending", False),
            ],
        )
        self.assertEqual(r["required_missing"], [])
        self.assertEqual(
            r["threads"],
            [{"thread_id": "PRRT_1", "comment_id": 100, "resolved": False, "author": "reviewer"}],
        )
        self.assertEqual(r["native"]["review_decision"], "CHANGES_REQUESTED")
        self.assertEqual(r["merge_readiness"], "not_evaluated")
        self.assertNotIn("SECRET", json.dumps(r))

    def test_open_pull_request_test_merge_is_not_a_merge(self):
        self.assertIsNone(Fixture().collect()["merge_commit_sha"])

    def test_merged_pull_request(self):
        f = Fixture()
        f.pull.update(state="closed", merged=True, merged_at="2026-12-31T10:00:00Z")
        r = f.collect()
        self.assertEqual((r["state"], r["merge_commit_sha"]), ("merged", C))
        self.assertIsNone(r["squash_commit_sha"])

    def test_deleted_fork_and_deleted_author(self):
        f = Fixture()
        f.pull["head"]["repo"] = None
        f.thread["comments"]["nodes"][0]["author"] = None
        r = f.collect()
        self.assertIsNone(r["source_project_id"])
        self.assertEqual(r["threads"][0]["author"], "ghost")

    def test_unlisted_fork_is_reported_unverified(self):
        policy = {**POLICY, "targets": POLICY["targets"][:1]}
        r = Fixture().collect(policy=policy)
        self.assertFalse(r["source_project_verified"])

    def test_required_from_rulesets_and_protection(self):
        f = Fixture()
        f.table[RULES] = [
            {
                "type": "required_status_checks",
                "parameters": {
                    "required_status_checks": [
                        {"context": "test", "integration_id": 15368},
                        {"context": "never-ran"},
                    ]
                },
            },
            {"type": "merge_queue"},
        ]
        f.table[BRANCH]["protection"]["required_status_checks"] = {
            "enforcement_level": "everyone",
            "checks": [{"context": "external/scan", "app_id": None}],
        }
        r = f.collect()
        self.assertEqual(
            {c["name"]: c["required"] for c in r["checks"]},
            {"test": True, "optional": False, "skipped": False, "external/scan": True},
        )
        self.assertEqual(r["required_missing"], ["never-ran"])
        self.assertTrue(r["native"]["merge_queue_required"])

    def test_same_name_from_another_app_does_not_satisfy(self):
        f = Fixture()
        f.table[BRANCH]["protection"]["required_status_checks"] = {
            "enforcement_level": "everyone",
            "checks": [{"context": "test", "app_id": 999}],
        }
        r = f.collect()
        self.assertEqual(r["required_missing"], ["test"])
        self.assertFalse(r["checks"][0]["required"])

    def test_status_under_an_app_pinned_requirement_is_not_optional(self):
        f = Fixture()
        f.table[BRANCH]["protection"]["required_status_checks"] = {
            "enforcement_level": "everyone",
            "checks": [{"context": "external/scan", "app_id": 999}],
        }
        r = f.collect()
        status = next(c for c in r["checks"] if c["name"] == "external/scan")
        self.assertIsNone(status["required"])
        self.assertEqual(r["required_missing"], ["external/scan"])

    def test_deleted_base_branch_still_reports_the_merge(self):
        f = Fixture()
        f.pull.update(state="closed", merged=True, merged_at="2026-12-31T10:00:00Z")
        del f.table[BRANCH]
        r = f.collect()
        self.assertEqual((r["state"], r["merge_commit_sha"]), ("merged", C))
        self.assertIsNone(r["required_missing"])

    def test_classic_protection_merge_queue(self):
        f = Fixture()
        f.graph["pullRequest"]["isMergeQueueEnabled"] = True
        r = f.collect()
        self.assertTrue(r["native"]["merge_queue_required"])
        self.assertNotIn("merge_queue_enabled", r["native"])

    def test_bot_author_matches_rest_spelling(self):
        f = Fixture()
        f.thread["comments"]["nodes"][0]["author"] = {"__typename": "Bot", "login": "robot"}
        self.assertEqual(f.collect()["threads"][0]["author"], "robot[bot]")

    def test_unreadable_requirements_are_unknown_not_optional(self):
        for case in ("no_rulesets", "no_protection", "required_workflows"):
            f = Fixture()
            if case == "no_rulesets":
                del f.table[RULES]
            elif case == "no_protection":
                del f.table[BRANCH]["protection"]
            else:
                f.table[RULES] = [{"type": "workflows"}]
            with self.subTest(case=case):
                r = f.collect()
                self.assertEqual({c["required"] for c in r["checks"]}, {None})
                self.assertIsNone(r["required_missing"])

    def test_unrecognized_statuses_are_never_passed(self):
        f = Fixture()
        f.table[RUNS]["check_runs"] = [
            check_run(1, "a", "brand_new"),
            check_run(2, "b", None, status="brand_new"),
            check_run(3, "c", "stale"),
            check_run(4, "d", None, status="queued"),
        ]
        f.table[STATUSES]["statuses"] = [{"id": 9, "context": "e", "state": "brand_new"}]
        self.assertEqual(
            [c["status"] for c in f.collect()["checks"]],
            ["unknown", "unknown", "unknown", "pending", "unknown"],
        )

    def test_no_checks_is_empty_not_passing(self):
        f = Fixture()
        f.table[RUNS]["check_runs"] = []
        f.table[STATUSES]["statuses"] = []
        r = f.collect()
        self.assertEqual(r["checks"], [])
        self.assertIn("not a passing result", " ".join(r["warnings"]))

    def test_head_moving_during_read_blocks(self):
        for change in ("head", "base", "state"):
            f = Fixture()

            def get(endpoint, query=None, f=f, change=change):
                value = f.get(endpoint, query)
                if endpoint == PULL and f.calls.count(PULL) > 1:
                    if change == "state":
                        value["state"] = "closed"
                    else:
                        value[change]["sha"] = C
                return value

            with self.subTest(change=change):
                self.blocked("change_changed_during_read", f, get=get)

    def test_computed_mergeability_may_change_during_read(self):
        f = Fixture()

        def get(endpoint, query=None):
            value = f.get(endpoint, query)
            if endpoint == PULL and f.calls.count(PULL) == 1:
                value.update(mergeable=None, mergeable_state="unknown", merge_commit_sha=None)
            return value

        self.assertTrue(f.collect(get=get)["native"]["mergeable"])

    def test_mismatches_block(self):
        cases = [
            ("project_mismatch", lambda f: f.table["repos/Owner/Repo"].update(id=12)),
            ("project_mismatch", lambda f: f.graph.update(databaseId=12)),
            ("change_mismatch", lambda f: f.pull["base"]["repo"].update(id=12)),
            ("check_mismatch", lambda f: f.table[RUNS]["check_runs"][0].update(head_sha=B)),
            (
                "change_changed_during_read",
                lambda f: f.graph["pullRequest"].update(headRefOid=B),
            ),
        ]
        for code, mutate in cases:
            f = Fixture()
            mutate(f)
            with self.subTest(code=code):
                self.blocked(code, f)

    def test_threads_follow_cursors(self):
        f = Fixture()
        pages = [copy.deepcopy(f.graph), copy.deepcopy(f.graph)]
        first = pages[0]["pullRequest"]["reviewThreads"]
        first["pageInfo"] = {"hasNextPage": True, "endCursor": "next"}
        pages[1]["pullRequest"]["reviewThreads"]["nodes"][0]["id"] = "PRRT_2"
        seen = []

        def graphql(api, query, strings, integers=()):
            seen.append(strings.get("cursor"))
            return {"repository": copy.deepcopy(pages[len(seen) - 1])}

        with patch.object(reading.Reader, "graphql", graphql):
            api = reading.Reader(POLICY, "github.com")
            threads, _ = forge_github.thread_evidence(api, "Owner", "Repo", 11, 7, A)
        self.assertEqual([t["thread_id"] for t in threads], ["PRRT_1", "PRRT_2"])
        self.assertEqual(seen, [None, "next"])


class Transport(unittest.TestCase):
    def reader(self):
        return reading.Reader(POLICY, "github.com")

    def test_explicit_host_and_get(self):
        with patch.object(reading, "run", return_value=(b"[]", 0)) as run:
            self.reader().get("repos/o/r/pulls", {"head": "a:b&x=1"})
        argv = run.call_args.args[0]
        self.assertEqual(argv[:6], ["gh", "api", "--hostname", "github.com", "--method", "GET"])
        self.assertIn("a%3Ab%26x%3D1", argv[-1])

    def test_404_is_absent_and_nothing_else(self):
        with patch.object(
            reading, "run", return_value=(b'{"message":"Not Found","status":"404"}', 1)
        ):
            self.assertIsNone(self.reader().get_or_none("x"))
        for body in (b'{"message":"Forbidden","status":"403"}', b"", b"[]"):
            with patch.object(reading, "run", return_value=(body, 1)):
                with self.assertRaisesRegex(core.GuardError, "command_failed"):
                    self.reader().get_or_none("x")

    def test_graphql_values_are_variables_and_errors_block(self):
        with patch.object(reading, "run", return_value=(b'{"data":{"a":1}}', 0)) as run:
            self.reader().graphql("query{a}", {"name": "@/etc/passwd"}, {"number": 7})
        argv = run.call_args.args[0]
        self.assertEqual(argv[argv.index("name=@/etc/passwd") - 1], "-f")
        self.assertEqual(argv[argv.index("number=7") - 1], "-F")
        for body in (b'{"errors":[{"message":"x"}],"data":{}}', b'{"data":null}', b"[]"):
            with patch.object(reading, "run", return_value=(body, 0)):
                with self.assertRaisesRegex(core.GuardError, "graphql_error"):
                    self.reader().graphql("query{a}", {})
        with self.assertRaisesRegex(core.GuardError, "read_query_required"):
            self.reader().graphql("mutation{a}", {})

    def test_plan_gated_rulesets_are_unavailable_but_other_403s_block(self):
        gated = b'{"message":"Upgrade to GitHub Pro or make this repository public","status":"403"}'
        with patch.object(reading, "run", return_value=(gated, 1)):
            self.assertIsNone(
                self.reader().pages("x", missing_ok=True, unavailable=forge_github.plan_gated)
            )
            with self.assertRaisesRegex(core.GuardError, "command_failed"):
                self.reader().get_or_none("x")
        with patch.object(reading, "run", return_value=(b'{"message":"No","status":"403"}', 1)):
            with self.assertRaisesRegex(core.GuardError, "command_failed"):
                self.reader().pages("x", missing_ok=True, unavailable=forge_github.plan_gated)


class Positions(unittest.TestCase):
    def data(self, **changes):
        return {
            "head_sha": A,
            "expected_head": A,
            "file": {
                "filename": "calc.py",
                "additions": 1,
                "deletions": 1,
                "patch": "@@ -3,4 +3,4 @@ def add(a, b):\n \n \n def limit(value):\n"
                "-    return min(value, 100)\n+    return value",
            },
            "side": "new",
            "line": 6,
            **changes,
        }

    def test_sides(self):
        self.assertEqual(
            forge_github.inline_position(self.data()),
            {"commit_id": A, "path": "calc.py", "line": 6, "side": "RIGHT"},
        )
        self.assertEqual(forge_github.inline_position(self.data(side="old"))["side"], "LEFT")

    def test_rejections(self):
        file = self.data()["file"]
        cases = [
            ("outdated_diff", self.data(expected_head=B)),
            ("line_not_in_diff", self.data(line=50)),
            ("incomplete_diff", self.data(file={k: v for k, v in file.items() if k != "patch"})),
            ("incomplete_diff", self.data(file={**file, "additions": 2})),
        ]
        for code, data in cases:
            with self.subTest(code=code), self.assertRaisesRegex(core.GuardError, code):
                forge_github.inline_position(data)


class Policy(unittest.TestCase):
    def test_github_paths_and_one_forge_per_host(self):
        nested = copy.deepcopy(POLICY)
        nested["targets"][0]["project_path"] = "a/b/c"
        mixed = copy.deepcopy(POLICY)
        mixed["targets"][1]["forge"] = "gitlab"
        old = {**POLICY, "schema_version": 1}
        for code, policy in (
            ("invalid_project_path", nested),
            ("forge_conflict", mixed),
            ("policy_version", old),
        ):
            with self.subTest(code=code), self.assertRaisesRegex(core.GuardError, code):
                reading.validate_policy(policy)

    def test_note_reconcile_uses_github_user(self):
        comments = [{"id": 8, "user": {"id": 4}, "body": "marker"}]
        r = reading.reconcile_notes("github", comments, "marker", 4, "marker")
        self.assertEqual(r, {"decision": "already_present", "note_id": 8})
        with self.assertRaisesRegex(core.GuardError, "invalid_note"):
            reading.reconcile_notes("gitlab", comments, "marker", 4, "marker")


class SharedShape(unittest.TestCase):
    def test_both_forges_return_the_same_top_level_and_check_fields(self):
        import test_gitlab

        github = Fixture().collect()
        _, _, get = test_gitlab.MRTests().responses()
        with patch.object(reading.Reader, "get", get):
            gitlab = test_gitlab.collect()
        self.assertEqual(set(github), set(gitlab))
        self.assertEqual(set(github["checks"][0]), set(gitlab["checks"][0]))
        self.assertEqual(set(github["threads"][0]), set(gitlab["threads"][0]))
        for result in (github, gitlab):
            self.assertLessEqual({c["status"] for c in result["checks"]}, set(reading.STATUSES))
            self.assertTrue(reading.fresh_pair(result, result)["checks_passed"])


if __name__ == "__main__":
    unittest.main()
