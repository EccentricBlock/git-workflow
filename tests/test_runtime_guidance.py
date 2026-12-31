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
import gitlab_guard as guard  # noqa: E402
import worktrees  # noqa: E402

RUNTIME = [ROOT / "SKILL.md", *sorted((ROOT / "references").glob("*.md"))]


def fences(path):
    return re.findall(r"^```bash\n(.*?)^```\s*$", path.read_text(), re.M | re.S)


class GuidanceTests(unittest.TestCase):
    def test_runtime_has_no_docs_dependency(self):
        for path in RUNTIME:
            self.assertNotRegex(path.read_text(), r"(?:\.\./)?docs/", str(path))

    def test_all_runtime_references_routed(self):
        text = (ROOT / "SKILL.md").read_text()
        for path in (ROOT / "references").glob("*.md"):
            self.assertIn("references/" + path.name, text, path.name)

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
            if path.parent.name == "references" and len(text.splitlines()) > 100:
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

        for module in (guard, worktrees):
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
        count = 0
        for path in RUNTIME:
            for block in fences(path):
                for line in block.splitlines():
                    if not line.startswith("glab "):
                        continue
                    argv = shlex.split(line)
                    if argv[1] == "api":
                        self.assertIn("--hostname", argv, (path, line))
                        self.assertIn("--method", argv, (path, line))
                        count += 1
                    elif argv[1] in ("mr", "ci", "work-items", "issue"):
                        self.assertIn("--repo", argv, (path, line))
        self.assertGreater(count, 75)

    def test_no_invented_train_delete_or_glql_write(self):
        runtime = "\n".join(p.read_text() for p in RUNTIME)
        self.assertNotRegex(runtime, r'--method DELETE "projects/\$P/merge_trains')
        self.assertNotRegex(runtime, r"glab glql (create|update)")
        self.assertIn("cancel_merge_when_pipeline_succeeds", runtime)
        self.assertIn("work-item-create.graphql", runtime)
        self.assertIn("work-item-update.graphql", runtime)

    def test_template_required_optional_and_no_old_copy(self):
        text = (ROOT / "template/MERGE_REQUEST.md").read_text()
        for heading in ("## Why", "## Changes", "## Validation"):
            self.assertIn(heading, text)
        self.assertIn("Optional:", text)
        self.assertFalse((ROOT / "assets/mr-description.md").exists())

    def test_comment_json_preserves_untrusted_literal_text(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "body.md"
            literal = '@here `code` $(touch SHOULD_NOT_EXIST)\\n\n"quoted"\n'
            path.write_text(literal)
            command = next(
                line
                for block in fences(ROOT / "references/command-reference.md")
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
                for block in fences(ROOT / "references/work-items.md")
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
        doc = ROOT / "references/work-items.md"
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
            for block in fences(ROOT / "references/work-items.md")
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
            for block in fences(ROOT / "references/work-items.md")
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
            for block in fences(ROOT / "references/glql.md")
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
                for block in fences(ROOT / "references/pipelines.md")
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


class RuntimeChanges(unittest.TestCase):
    def test_noninteractive_glab_overrides_host_and_explicit_environment(self):
        with patch.dict(os.environ, {"GLAB_NO_PROMPT": "0"}):
            self.assertEqual(guard.process_environment()["GLAB_NO_PROMPT"], "1")
        base = {"GLAB_NO_PROMPT": "0", "APP_MODE": "test"}
        self.assertEqual(guard.process_environment(base)["GLAB_NO_PROMPT"], "1")
        self.assertEqual(base, {"GLAB_NO_PROMPT": "0", "APP_MODE": "test"})
        raw = guard.run(
            [sys.executable, "-c", 'import os;print(os.environ["GLAB_NO_PROMPT"])'],
            str(ROOT),
            environment=base,
        )
        self.assertEqual(raw.strip(), b"1")

    def test_installer_requires_jq_for_remote_but_not_local(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("python3", "git", "glab"):
                p = Path(d) / name
                p.write_text("#!/bin/sh\nexit 0\n")
                p.chmod(0o700)
            for mode, expected in (("--check", 2), ("--check-local", 0)):
                r = subprocess.run(
                    ["/bin/bash", str(ROOT / "scripts/install.sh"), mode],
                    env={"PATH": d},
                    capture_output=True,
                )
                self.assertEqual(r.returncode, expected, r.stderr)
                if mode == "--check":
                    self.assertIn(b"Missing dependency: jq", r.stderr)
            p = Path(d) / "jq"
            p.write_text("#!/bin/sh\nexit 0\n")
            p.chmod(0o700)
            r = subprocess.run(
                ["/bin/bash", str(ROOT / "scripts/install.sh"), "--check"],
                env={"PATH": d},
                capture_output=True,
            )
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_offline_help_points_to_runtime_reference(self):
        r = subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts/gitlab_guard.py"), "--help"],
            capture_output=True,
        )
        self.assertEqual(r.returncode, 0)
        self.assertIn(b"references/helper-contracts.md", r.stdout)
        self.assertNotIn(b"docs/", r.stdout)


if __name__ == "__main__":
    unittest.main()
