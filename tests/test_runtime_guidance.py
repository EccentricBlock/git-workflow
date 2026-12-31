"""Offline runtime-guide contracts; no live API or write-command execution."""

import argparse
import contextlib
import io
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import core  # noqa: E402
import forge  # noqa: E402
import worktrees  # noqa: E402

REFERENCES = sorted((ROOT / "references").rglob("*.md"))
RUNTIME = [ROOT / "SKILL.md", *REFERENCES]
GITHUB = ROOT / "references/github"
GITLAB = ROOT / "references/gitlab"


def lines(path, prefix):
    return [x for block in fences(path) for x in block.splitlines() if x.startswith(prefix)]


def fences(path):
    return re.findall(r"^```bash\n(.*?)^```\s*$", path.read_text(), re.M | re.S)


class GuidanceTests(unittest.TestCase):
    def test_runtime_has_no_docs_dependency(self):
        for path in RUNTIME:
            self.assertNotRegex(path.read_text(), r"(?:\.\./)?docs/", str(path))

    def test_all_runtime_references_routed(self):
        text = (ROOT / "SKILL.md").read_text()
        for path in REFERENCES:
            self.assertIn(path.relative_to(ROOT).as_posix(), text, path)

    def test_forge_references_cover_the_same_operations(self):
        github = sorted(p.name for p in GITHUB.glob("*.md"))
        self.assertEqual(github, sorted(p.name for p in GITLAB.glob("*.md")))
        for name in github:
            sections = [
                re.findall(r"^## (.+)$", (folder / name).read_text(), re.M)
                for folder in (GITHUB, GITLAB)
            ]
            # GitLab names its sections identically, so an agent can switch forge by folder.
            self.assertEqual(sections[0], sections[1], name)

    def test_forge_references_do_not_mix_clis(self):
        for folder, other in ((GITHUB, "glab "), (GITLAB, "gh ")):
            for path in folder.glob("*.md"):
                self.assertEqual(lines(path, other), [], path)

    def test_every_graphql_asset_is_used(self):
        text = "\n".join(p.read_text() for p in RUNTIME) + "".join(
            p.read_text() for p in (ROOT / "scripts").glob("*.py")
        )
        for asset in (ROOT / "assets/graphql").rglob("*.graphql"):
            self.assertIn(asset.relative_to(ROOT).as_posix(), text, asset)

    def test_relative_links_and_long_reference_navigation(self):
        for path in RUNTIME:
            text = path.read_text()
            for target in re.findall(r"\[[^\]]*\]\(([^\s)]+)\)", text):
                if "://" in target:
                    continue
                name, _, anchor = target.partition("#")
                destination = (path.parent / name).resolve() if name else path
                self.assertTrue(
                    destination.is_relative_to(ROOT) and destination.exists(), (path, target)
                )
                if anchor:
                    headings = re.findall(r"^#{1,6} (.+)$", destination.read_text(), re.M)
                    self.assertIn(
                        anchor,
                        [re.sub(r"[^a-z0-9 -]", "", h.lower()).replace(" ", "-") for h in headings],
                    )
            if ROOT / "references" in path.parents and len(text.splitlines()) > 100:
                self.assertIn("## Contents", text, path.name)

    def test_bash_examples_parse_without_execution(self):
        count = 0
        for path in RUNTIME:
            for block in fences(path):
                result = subprocess.run(["bash", "-n"], input=block, text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, (path, result.stderr))
                count += 1
        self.assertGreater(count, 35)

    def test_all_helper_examples_match_real_parsers(self):
        class Captured(BaseException):
            pass

        for module in (forge, worktrees):
            captured = []

            def stop(parser, *args, _sink=captured, **kwargs):
                _sink.append(parser)
                raise Captured()

            with patch.object(argparse.ArgumentParser, "parse_args", stop):
                with self.assertRaises(Captured):
                    module.cli()
            parser = captured[0]
            choices = next(
                a.choices for a in parser._actions if isinstance(a, argparse._SubParsersAction)
            )
            seen = set()
            for path in RUNTIME:
                for block in fences(path):
                    for line in block.splitlines():
                        if module.__name__ + '.py"' not in line:
                            continue
                        tokens = shlex.split(line)
                        index = next(
                            i
                            for i, t in enumerate(tokens)
                            if t.endswith("/" + module.__name__ + ".py")
                        )
                        argv = tokens[index + 1 :]
                        for op in (">", "<", "|", ">>"):
                            if op in argv:
                                argv = argv[: argv.index(op)]
                        argv = ["7" if x in ("$P", "$I", "$GENERATION") else x for x in argv]
                        with contextlib.redirect_stderr(io.StringIO()):
                            args = parser.parse_args(argv)
                        seen.add(args.command)
            self.assertEqual(seen, set(choices), module.__name__)

    def test_remote_commands_pin_host_or_repo_and_method(self):
        counts = {"gh": 0, "glab": 0}
        for path in RUNTIME:
            for block in fences(path):
                for line in block.splitlines():
                    for cli in counts:
                        match = re.search(rf"(?:^|\$\(){cli} (\S+)", line)
                        if not match:
                            continue
                        command = match.group(1)
                        if command == "api":
                            self.assertIn("--hostname", line, (path, line))
                            if "--jq .id)" not in line:
                                self.assertIn("--method", line, (path, line))
                            counts[cli] += 1
                        elif command in (
                            "pr",
                            "ci",
                            "mr",
                            "work-items",
                            "issue",
                            "run",
                            "workflow",
                        ):
                            self.assertIn("--repo", line, (path, line))
        self.assertGreater(counts["glab"], 75)
        self.assertGreater(counts["gh"], 75)

    def test_no_invented_train_delete_or_glql_write(self):
        runtime = "\n".join(p.read_text() for p in RUNTIME)
        self.assertNotRegex(runtime, r'--method DELETE "projects/\$P/merge_trains')
        self.assertNotRegex(runtime, r"glab glql (create|update)")
        self.assertIn("cancel_merge_when_pipeline_succeeds", runtime)
        self.assertIn("work-item-create.graphql", runtime)
        self.assertIn("work-item-update.graphql", runtime)

    def test_template_required_optional_and_no_old_copy(self):
        text = (ROOT / "template/CHANGE_REQUEST.md").read_text()
        for heading in ("## Why", "## Changes", "## Validation"):
            self.assertIn(heading, text)
        self.assertIn("Optional:", text)
        self.assertFalse((ROOT / "assets/mr-description.md").exists())

    def test_issue_templates_are_routed_and_placeholders_detectable(self):
        runtime = (ROOT / "SKILL.md").read_text() + (
            ROOT / "references/shared/messages.md"
        ).read_text()
        templates = sorted((ROOT / "template").rglob("*.md"))
        self.assertEqual(len(templates), 5)
        for path in templates:
            self.assertIn(path.relative_to(ROOT).as_posix(), runtime, path)
            self.assertIn("{{", path.read_text(), path)
        check = next(x for x in lines(ROOT / "references/shared/messages.md", "grep -nE"))
        with tempfile.TemporaryDirectory() as d:
            body = Path(d) / "body.md"
            for text, clean in (
                ("- {{value}}\n", False),
                ("<!-- note -->\n", False),
                ("- [ ] done, see [docs](u) [SECT-1]\n", True),
            ):
                body.write_text(text)
                r = subprocess.run(
                    ["bash", "-c", check], env={**os.environ, "RUN": d}, capture_output=True
                )
                self.assertEqual(r.returncode, 1 if clean else 0, text)

    def test_every_example_variable_is_assigned_or_has_a_stated_source(self):
        assigned, used = set(), set()
        for path in RUNTIME:
            for block in fences(path):
                assigned |= set(re.findall(r"(?:^|[\s;(])([A-Z_][A-Z0-9_]*)=", block, re.M))
                used |= set(re.findall(r"\$\{?([A-Z_][A-Z0-9_]*)", block))
        conventions = (ROOT / "references/shared/command-conventions.md").read_text()
        table = conventions.split("## Variable sources", 1)[1].split("\n## ", 1)[0]
        documented = set(re.findall(r"`([A-Z_][A-Z0-9_]*)`", table))
        environment = {"HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME"}  # Set by the system.
        self.assertEqual(sorted(used - assigned - documented - environment), [])

    def test_project_reads_never_print_the_whole_response(self):
        """Project, group and repository objects can carry tokens."""
        whole = re.compile(r'GET "(?:(?:projects|groups|repos)/(?:\$[A-Z_]+|\$\(.*?\)))"')
        for path in RUNTIME:
            for block in fences(path):
                for line in block.splitlines():
                    match = whole.search(line)
                    if match:
                        rest = line[match.end() :]
                        self.assertTrue("--jq" in rest or "| jq '{" in rest, (path, line))

    def test_comment_json_preserves_untrusted_literal_text(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "body.md"
            literal = '@here `code` $(touch SHOULD_NOT_EXIST)\\n\n"quoted"\n'
            path.write_text(literal)
            command = next(
                line
                for block in fences(ROOT / "references/shared/command-conventions.md")
                for line in block.splitlines()
                if line.startswith("jq -n --rawfile body")
            )
            env = {**os.environ, "RUN": d}
            result = subprocess.run(
                ["bash", "-eu", "-c", command], env=env, cwd=d, capture_output=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads((Path(d) / "body.json").read_text()), {"body": literal})
            self.assertFalse((Path(d) / "SHOULD_NOT_EXIST").exists())

    def test_graphql_payloads_use_variables_and_preserve_content(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            body = '"} mutation { delete } #\n$(false) `literal` @body\n'
            (path / "body.md").write_text(body)
            env = {
                **os.environ,
                "RUN": d,
                "SKILL": str(ROOT),
                "NS": "group/sub group",
                "TYPE_ID": "gid://gitlab/WorkItems::Type/7",
                "ITEM_GID": "gid://gitlab/WorkItem/100",
                "ITEM_IID": "17",
                "INPUT_TYPE": "WorkItemUpdateInput",
            }
            commands = [
                line
                for block in fences(GITLAB / "work-items.md")
                for line in block.splitlines()
                if line.startswith("jq -n --rawfile query") and "--slurpfile" not in line
            ]
            for command in commands:
                result = subprocess.run(
                    ["bash", "-eu", "-c", command], env=env, capture_output=True
                )
                self.assertEqual(result.returncode, 0, (command, result.stderr))
            created = json.loads((path / "create-item.json").read_text())
            updated = json.loads((path / "update-item.json").read_text())
            for payload in (created, updated):
                self.assertNotIn(body, payload["query"])
                self.assertEqual(
                    payload["variables"]["input"]["descriptionWidget"]["description"], body
                )
            self.assertEqual(created["variables"]["input"]["namespacePath"], "group/sub group")
            self.assertEqual(updated["variables"]["input"]["id"], env["ITEM_GID"])
            self.assertEqual(
                json.loads((path / "close-item.json").read_text())["variables"]["input"][
                    "stateEvent"
                ],
                "CLOSE",
            )

    def test_response_checks_reject_errors_null_and_missing_results(self):
        doc = GITLAB / "work-items.md"
        lines = [
            line
            for block in fences(doc)
            for line in block.splitlines()
            if line.startswith("jq -e ") and "workItem" in line and "errors" in line
        ]
        operations = {"workItemCreate", "workItemUpdate", "workItemDelete"}
        checked = set()
        for line in lines:
            argv = shlex.split(line)
            expr = argv[2]
            operation = next((op for op in operations if "." + op in expr), None)
            if operation is None:
                continue
            checked.add(operation)
            good = {
                "data": {operation: {"errors": [], "workItem": {"id": "gid://gitlab/WorkItem/1"}}}
            }
            samples = [
                (good, True),
                ({}, False),
                ({"errors": [{"message": "denied"}], **good}, False),
                ({"data": {operation: None}}, False),
                ({"data": {operation: {"errors": ["denied"], "workItem": None}}}, False),
                ({"data": {operation: {"workItem": {"id": "x"}}}}, False),
            ]
            if operation != "workItemDelete":
                samples.append(({"data": {operation: {"errors": [], "workItem": None}}}, False))
            for payload, ok in samples:
                result = subprocess.run(
                    ["jq", "-e", expr], input=json.dumps(payload), text=True, capture_output=True
                )
                self.assertEqual(result.returncode == 0, ok, (operation, payload))
        self.assertEqual(checked, operations)

    def test_work_item_identity_check_rejects_wrong_namespace_or_type(self):
        line = next(
            line
            for block in fences(GITLAB / "work-items.md")
            for line in block.splitlines()
            if line.startswith("jq -e --arg path")
        )
        expr = shlex.split(line)[8]
        good = {
            "data": {
                "namespace": {
                    "fullPath": "group/sub",
                    "workItem": {"workItemType": {"id": "gid://gitlab/WorkItems::Type/7"}},
                }
            }
        }
        cases = [
            (good, True),
            ({}, False),
            (
                {
                    "data": {
                        "namespace": {
                            "fullPath": "other",
                            "workItem": good["data"]["namespace"]["workItem"],
                        }
                    }
                },
                False,
            ),
            (
                {
                    "data": {
                        "namespace": {
                            "fullPath": "group/sub",
                            "workItem": {"workItemType": {"id": "wrong"}},
                        }
                    }
                },
                False,
            ),
            ({**good, "errors": [{"message": "denied"}]}, False),
        ]
        for payload, ok in cases:
            result = subprocess.run(
                [
                    "jq",
                    "-e",
                    "--arg",
                    "path",
                    "group/sub",
                    "--arg",
                    "type",
                    "gid://gitlab/WorkItems::Type/7",
                    expr,
                ],
                input=json.dumps(payload),
                text=True,
                capture_output=True,
            )
            self.assertEqual(result.returncode == 0, ok, (payload, result.stderr))

    def test_type_selection_rejects_missing_and_ambiguous_types(self):
        line = next(
            line
            for block in fences(GITLAB / "work-items.md")
            for line in block.splitlines()
            if line.startswith("TYPE_ID=")
        )
        expr = shlex.split(line.split("$(jq -er ", 1)[1])[0]
        for nodes, ok in (
            ([{"name": "Epic", "id": "x"}], True),
            ([], False),
            ([{"name": "Epic", "id": "x"}, {"name": "Epic", "id": "y"}], False),
        ):
            result = subprocess.run(
                ["jq", "-er", expr], input=json.dumps(nodes), text=True, capture_output=True
            )
            self.assertEqual(result.returncode == 0, ok)

    def test_glql_success_is_not_inferred_from_http_success(self):
        line = next(
            line
            for block in fences(GITLAB / "search.md")
            for line in block.splitlines()
            if line.startswith("jq -e ")
        )
        expr = shlex.split(line)[2]
        good = {
            "success": True,
            "error": None,
            "data": {"nodes": [], "pageInfo": {"hasNextPage": False}},
        }
        for payload, ok in (
            (good, True),
            ({"success": False, "error": "timeout"}, False),
            ({}, False),
            ({**good, "error": "partial"}, False),
            ({**good, "data": {"nodes": None}}, False),
        ):
            r = subprocess.run(
                ["jq", "-e", expr], input=json.dumps(payload), text=True, capture_output=True
            )
            self.assertEqual(r.returncode == 0, ok)

    def test_ci_filters_reject_null_and_return_failed(self):
        for field in ("pipeline.status", "status"):
            line = next(
                line
                for block in fences(GITLAB / "ci.md")
                for line in block.splitlines()
                if line.startswith("jq -er ") and "'." + field + " " in line
            )
            expr = shlex.split(line)[2]
            for payload, ok in (
                ({}, False),
                (
                    {"status": "failed"}
                    if field == "status"
                    else {"pipeline": {"status": "failed"}},
                    True,
                ),
            ):
                r = subprocess.run(
                    ["jq", "-er", expr], input=json.dumps(payload), text=True, capture_output=True
                )
                self.assertEqual(r.returncode == 0, ok)
                if ok:
                    self.assertEqual(r.stdout.strip(), "failed")


class RebaseGuidance(unittest.TestCase):
    """Run the documented rebase procedure against a real published branch."""

    def test_documented_rebase_with_a_conflict(self):
        blocks = fences(ROOT / "references/git/rebase.md")
        inspect, record, published, rebase, _, conflicts, verify, publish = blocks
        with tempfile.TemporaryDirectory() as d:
            env = {
                k: v
                for k, v in os.environ.items()
                if not k.startswith("GIT_") and k not in ("EDITOR", "VISUAL")
            }
            env.update(
                GIT_CONFIG_GLOBAL="/dev/null",
                GIT_CONFIG_NOSYSTEM="1",
                GIT_AUTHOR_NAME="a",
                GIT_AUTHOR_EMAIL="a@example.invalid",
                GIT_COMMITTER_NAME="a",
                GIT_COMMITTER_EMAIL="a@example.invalid",
                TERM="dumb",
                REPO=d + "/work",
            )
            setup = """
              git init -q --bare -b trunk remote.git
              git clone -q remote.git work 2>/dev/null
              cd work
              mkdir src
              echo base > src/example.py && git add . && git commit -qm 'chore: base'
              git push -q origin HEAD:trunk
              git switch -qc feat/SECT-1-topic
              echo topic > src/example.py && git commit -qam 'feat: topic [SECT-1]'
              git push -q origin HEAD
              git switch -q trunk 2>/dev/null || git switch -qc trunk origin/trunk
              echo moved > src/example.py && git commit -qam 'fix: moved'
              git push -q origin trunk
              git switch -q feat/SECT-1-topic
              git config rebase.autoStash true
              git config rebase.updateRefs true
            """
            script = "\n".join(
                [
                    "set -euo pipefail",
                    setup,
                    'cd "$REPO"',
                    inspect.replace("BASE=main", "BASE=trunk"),
                    record,
                    published,
                    "if " + rebase.strip() + '; then echo "expected a conflict"; exit 9; fi',
                    'echo resolved > "$REPO/src/example.py"',
                    conflicts,
                    verify,
                    publish,
                    'test "$(git -C "$REPO" ls-remote origin refs/heads/feat/SECT-1-topic'
                    ' | cut -f1)" = "$(git -C "$REPO" rev-parse HEAD)"',
                    'git -C "$REPO" log -1 --format=%s',
                    'git -C "$REPO" rev-parse "refs/git-workflows/recovery/rebase/$OLD_HEAD"',
                ]
            )
            result = subprocess.run(
                ["bash", "-c", script], cwd=d, env=env, capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("feat: topic [SECT-1]", result.stdout)


class HistoryGuidance(unittest.TestCase):
    """Run the documented history edits without a terminal or editor."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = self.temp.name + "/repo"
        self.env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith("GIT_") and k not in ("EDITOR", "VISUAL")
        }
        self.env.update(
            GIT_CONFIG_GLOBAL="/dev/null",
            GIT_CONFIG_NOSYSTEM="1",
            GIT_AUTHOR_NAME="a",
            GIT_AUTHOR_EMAIL="a@example.invalid",
            GIT_COMMITTER_NAME="a",
            GIT_COMMITTER_EMAIL="a@example.invalid",
            TERM="dumb",
            REPO=self.repo,
            RUN=self.temp.name,
        )
        self.sh(
            'git init -q -b main "$REPO"; cd "$REPO"; '
            "for f in base one two; do echo $f > $f; git add $f; "
            'git commit -qm "feat: $f [S-1]"; done',
            cwd=self.temp.name,
        )
        self.env.update(
            BASE_OID=self.sh("git rev-parse HEAD~2"), COMMIT_OID=self.sh("git rev-parse HEAD~1")
        )

    def tearDown(self):
        self.temp.cleanup()

    def sh(self, script, cwd=None):
        result = subprocess.run(
            ["bash", "-euo", "pipefail", "-c", script],
            cwd=cwd or self.repo,
            env=self.env,
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
        )
        self.assertEqual(result.returncode, 0, script + result.stderr)
        return result.stdout.strip()

    def documented(self, *needles):
        found = [
            line
            for block in fences(ROOT / "references/git/history.md")
            for line in block.splitlines()
            if all(n in line for n in needles) and not line.startswith("#")
        ]
        self.assertTrue(found, needles)
        return found[0]

    def subjects(self):
        return self.sh('git log --format=%s "$BASE_OID..HEAD"').splitlines()

    def test_fixup_an_older_commit(self):
        self.sh("echo fixed > one; git add one")
        self.sh(self.documented("commit --fixup"))
        self.sh(self.documented("rebase -i --autosquash"))
        self.assertEqual(self.subjects(), ["feat: two [S-1]", "feat: one [S-1]"])
        self.assertEqual(self.sh("git show HEAD~1:one"), "fixed")

    def test_reword_an_older_commit(self):
        Path(self.temp.name, "amend.txt").write_text(
            "amend! feat: one [S-1]\n\nfeat: first [S-1]\n\n- A bullet.\n"
        )
        self.sh(self.documented("commit --allow-empty --only"))
        self.sh(self.documented("rebase -i --autosquash"))
        self.assertEqual(self.subjects(), ["feat: two [S-1]", "feat: first [S-1]"])

    def test_drop_and_squash(self):
        self.sh(self.documented("rebase --onto"))
        self.assertEqual(self.subjects(), ["feat: two [S-1]"])
        Path(self.temp.name, "commit.txt").write_text("feat: all [S-1]\n")
        self.sh(self.documented('reset --soft "$BASE_OID"'))
        self.sh(self.documented("commit --file"))
        self.assertEqual(self.subjects(), ["feat: all [S-1]"])

    def test_move_commits_off_the_wrong_branch(self):
        self.env["WRONG_BASE"] = self.env["BASE_OID"]
        tip = self.sh("git rev-parse HEAD")
        for needle in ("branch feat/SECT-123-moved", "reset --keep", "switch feat/SECT-123-moved"):
            self.sh(self.documented(needle))
        self.assertEqual(self.sh("git rev-parse HEAD"), tip)
        self.assertEqual(self.sh("git rev-parse main"), self.env["BASE_OID"])


class GitHubGuidance(unittest.TestCase):
    def jq(self, expression, payload, mode="-e"):
        return subprocess.run(
            ["jq", mode, expression], input=json.dumps(payload), text=True, capture_output=True
        )

    def expression(self, name, start, needle):
        line = next(x for x in lines(GITHUB / name, start) if needle in x)
        return shlex.split(line)[2]

    def test_graphql_payloads_carry_values_as_variables(self):
        literal = '"} mutation { delete } $(touch SHOULD_NOT_EXIST)'
        with tempfile.TemporaryDirectory() as d:
            env = {
                **os.environ,
                "RUN": d,
                "SKILL": str(ROOT),
                "R": "owner/repo",
                "I": "7",
                "THREAD_ID": literal,
                "PR_NODE_ID": literal,
                "HEAD_OID": "a" * 40,
            }
            commands = [
                x
                for name in ("review.md", "change-requests.md")
                for x in lines(GITHUB / name, "jq -n --rawfile query")
            ]
            for command in commands:
                r = subprocess.run(
                    ["bash", "-eu", "-c", command], env=env, cwd=d, capture_output=True
                )
                self.assertEqual(r.returncode, 0, (command, r.stderr))
            payloads = [json.loads(p.read_text()) for p in Path(d).glob("*.json")]
            self.assertEqual(len(payloads), len(commands))
            for payload in payloads:
                self.assertNotIn("SHOULD_NOT_EXIST", payload["query"])
            resolve = json.loads((Path(d) / "resolve.json").read_text())
            self.assertEqual(resolve["variables"], {"threadId": literal})
            threads = json.loads((Path(d) / "threads-request.json").read_text())
            self.assertEqual(threads["variables"], {"owner": "owner", "name": "repo", "number": 7})
            self.assertFalse((Path(d) / "SHOULD_NOT_EXIST").exists())

    def test_mutation_checks_reject_errors_and_unchanged_state(self):
        for field, resolved in (("resolveReviewThread", True), ("unresolveReviewThread", False)):
            expr = self.expression("review.md", "jq -e '(.errors", "." + field + ".")
            good = {"data": {field: {"thread": {"isResolved": resolved}}}}
            for payload, ok in (
                (good, True),
                ({**good, "errors": [{"message": "denied"}]}, False),
                ({"data": {field: None}}, False),
                ({"data": {field: {"thread": {"isResolved": not resolved}}}}, False),
            ):
                self.assertEqual(self.jq(expr, payload).returncode == 0, ok, (field, payload))

    def test_empty_checks_and_incomplete_search_are_not_success(self):
        expr = self.expression("ci.md", "jq -er", "check_runs")
        self.assertNotEqual(self.jq(expr, {"check_runs": []}, "-er").returncode, 0)
        self.assertEqual(self.jq(expr, {"check_runs": [{"name": "t"}]}, "-er").returncode, 0)
        expr = self.expression("search.md", "jq -e", "incomplete_results")
        self.assertEqual(self.jq(expr, {"incomplete_results": False, "items": []}).returncode, 0)
        self.assertNotEqual(self.jq(expr, {"incomplete_results": True, "items": []}).returncode, 0)

    def test_issue_check_rejects_a_pull_request(self):
        expr = self.expression("work-items.md", "jq -e", "pull_request")
        self.assertEqual(self.jq(expr, {"number": 1}).returncode, 0)
        self.assertNotEqual(self.jq(expr, {"number": 1, "pull_request": {}}).returncode, 0)


class RuntimeChanges(unittest.TestCase):
    def test_noninteractive_glab_overrides_host_and_explicit_environment(self):
        with patch.dict(os.environ, {"GLAB_NO_PROMPT": "0"}):
            self.assertEqual(core.process_environment()["GLAB_NO_PROMPT"], "1")
        base = {"GLAB_NO_PROMPT": "0", "APP_MODE": "test"}
        self.assertEqual(core.process_environment(base)["GLAB_NO_PROMPT"], "1")
        self.assertEqual(base, {"GLAB_NO_PROMPT": "0", "APP_MODE": "test"})
        raw = core.run(
            [sys.executable, "-c", 'import os;print(os.environ["GLAB_NO_PROMPT"])'],
            str(ROOT),
            environment=base,
        )
        self.assertEqual(raw.strip(), b"1")

    def test_installer_requires_the_selected_cli_and_jq_only_for_remote(self):
        def install(directory, *arguments):
            return subprocess.run(
                ["/bin/bash", str(ROOT / "scripts/install.sh"), *arguments],
                env={"PATH": directory},
                capture_output=True,
            )

        def stub(directory, name):
            p = Path(directory) / name
            p.write_text("#!/bin/sh\nexit 0\n")
            p.chmod(0o700)

        for forge_name, cli in (("github", "gh"), ("gitlab", "glab")):
            with tempfile.TemporaryDirectory() as d:
                stub(d, "python3")
                stub(d, "git")
                self.assertEqual(install(d, "--check-local").returncode, 0)
                stub(d, cli)
                r = install(d, "--check", forge_name)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn(b"Missing dependency: jq", r.stderr)
                stub(d, "jq")
                r = install(d, "--check", forge_name)
                self.assertEqual(r.returncode, 0, r.stderr)
                for bad in (["--check"], ["--check", "bitbucket"], ["--check-local", "github"]):
                    self.assertEqual(install(d, *bad).returncode, 2, bad)

    def test_offline_help_points_to_runtime_reference(self):
        r = subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts/forge.py"), "--help"],
            capture_output=True,
        )
        self.assertEqual(r.returncode, 0)
        self.assertIn(b"references/shared/helper-contracts.md", r.stdout)
        self.assertNotIn(b"docs/", r.stdout)


if __name__ == "__main__":
    unittest.main()
