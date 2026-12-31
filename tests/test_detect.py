"""Forge detection against real local repositories and stub CLIs. No network."""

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
import core  # noqa: E402
import forge  # noqa: E402

# Logs its arguments and which tokens reached it; exits 0 only for hosts in `<name>.hosts`.
STUB_SOURCE = """import json, os, sys
from pathlib import Path
here = Path(__file__).resolve()
tokens = sorted(k for k in os.environ if k in %r)
with open(str(here) + ".log", "a") as log:
    log.write(json.dumps([sys.argv[1:], tokens]) + "\\n")
if "--help" in sys.argv:
    print("--no-refresh")
    sys.exit(0)
hosts = Path(str(here) + ".hosts")
host = sys.argv[sys.argv.index("--hostname") + 1]
sys.exit(0 if hosts.exists() and host in hosts.read_text().split() else 1)
"""
STUB = STUB_SOURCE.replace("%r", repr(core.TOKEN_ENV))


class Detection(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.repo = self.base / "repo"
        self.bin = self.base / "bin"
        self.bin.mkdir()
        for name in ("gh", "glab"):
            stub = self.bin / name
            stub.write_text("#!" + sys.executable + "\n" + STUB)
            stub.chmod(0o700)
        self.env = patch.dict(
            os.environ,
            {
                "GIT_CONFIG_GLOBAL": "/dev/null",
                "GIT_CONFIG_NOSYSTEM": "1",
                "PATH": str(self.bin) + os.pathsep + os.environ["PATH"],
                "GH_TOKEN": "env-token",
                "GH_ENTERPRISE_TOKEN": "env-token",
                "GITLAB_TOKEN": "env-token",
            },
        )
        self.env.start()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def remote(self, url, name="origin"):
        subprocess.run(["git", "-C", str(self.repo), "remote", "add", name, url], check=True)

    def login(self, cli, host):
        (self.bin / (cli + ".hosts")).write_text(host)

    def calls(self, cli):
        log = self.bin / (cli + ".log")
        return [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []

    def detect(self, **kwargs):
        return forge.detect(str(self.repo), **kwargs)

    def blocked(self, code, **kwargs):
        with self.assertRaisesRegex(core.GuardError, code):
            self.detect(**kwargs)

    def policy(self, name, host):
        return {
            "schema_version": 2,
            "targets": [{"forge": name, "host": host, "project_id": 1, "project_path": "o/r"}],
            "timeout_seconds": 30,
            "max_output_bytes": 65536,
            "max_pages": 1,
            "max_items": 1,
        }

    def test_known_hosts_need_no_cli(self):
        self.remote("git@github.com:o/r.git")
        self.remote("https://gitlab.com/group/sub/r.git", "lab")
        self.remote("ssh://git@ssh.github.com:443/o/r.git", "alt")
        self.remote("git@octo.ghe.com:o/r.git", "tenant")
        self.assertEqual(
            self.detect(),
            {
                "forge": "github",
                "host": "github.com",
                "project_path": "o/r",
                "remote_name": "origin",
                "basis": "known_host",
            },
        )
        self.assertEqual(self.detect(remote="lab")["forge"], "gitlab")
        self.assertEqual(self.detect(remote="alt")["host"], "github.com")
        self.assertEqual(self.detect(remote="tenant")["forge"], "github")
        self.assertEqual(self.calls("gh") + self.calls("glab"), [])

    def test_stored_login_decides_self_managed_hosts(self):
        self.remote("git@code.example.org:o/r.git")
        for cli, expected in (("glab", "gitlab"), ("gh", "github")):
            for stale in self.bin.glob("*.hosts"):
                stale.unlink()
            self.login(cli, "code.example.org")
            with self.subTest(cli=cli):
                found = self.detect()
                self.assertEqual((found["forge"], found["basis"]), (expected, "cli_login"))

    def test_environment_tokens_never_reach_an_unverified_host(self):
        self.remote("git@attacker.example.org:o/r.git")
        self.blocked("forge_ambiguous")
        calls = self.calls("gh") + self.calls("glab")
        self.assertTrue(calls)
        self.assertEqual([tokens for _, tokens in calls], [[]] * len(calls))
        status = [argv for argv, _ in self.calls("gh") if "--help" not in argv]
        self.assertIn("--no-refresh", status[0])

    def test_neither_or_both_logins_is_ambiguous(self):
        self.remote("git@code.example.org:o/r.git")
        self.blocked("forge_ambiguous")
        self.login("gh", "code.example.org")
        self.login("glab", "code.example.org")
        self.blocked("forge_ambiguous")

    def test_missing_cli_is_no_login(self):
        self.remote("git@code.example.org:o/r.git")
        self.login("glab", "code.example.org")
        (self.bin / "gh").unlink()
        with patch.object(forge, "run", wraps=forge.run) as run:

            def only_stubs(argv, *args, **kwargs):
                if argv[0] == "gh":
                    raise core.GuardError("executable_or_cwd_missing")
                return core.run(argv, *args, **kwargs)

            run.side_effect = only_stubs
            self.assertEqual(self.detect()["forge"], "gitlab")

    def test_declared_policy_target_and_conflict(self):
        self.remote("git@code.example.org:o/r.git")
        found = self.detect(policy=self.policy("gitlab", "code.example.org"))
        self.assertEqual((found["forge"], found["basis"]), ("gitlab", "declared"))
        self.assertEqual(self.calls("gh") + self.calls("glab"), [])
        self.remote("git@github.com:o/r.git", "hub")
        self.blocked("forge_conflict", remote="hub", policy=self.policy("gitlab", "github.com"))

    def test_repository_files_do_not_decide(self):
        (self.repo / ".gitlab-ci.yml").write_text("x: {}\n")
        (self.repo / ".github").mkdir()
        self.remote("git@code.example.org:o/r.git")
        self.blocked("forge_ambiguous")

    def test_split_remote_and_nested_github_path_block(self):
        self.remote("git@github.com:o/r.git")
        subprocess.run(
            [
                "git",
                "-C",
                str(self.repo),
                "remote",
                "set-url",
                "--push",
                "origin",
                "git@gitlab.com:o/r.git",
            ],
            check=True,
        )
        self.blocked("remote_mismatch")
        self.remote("https://github.com/a/b/c.git", "deep")
        self.blocked("invalid_project_path", remote="deep")

    def test_cli_envelope(self):
        self.remote("git@github.com:o/r.git")
        r = subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts/forge.py"), "detect", "--repo", self.repo],
            capture_output=True,
        )
        self.assertEqual(json.loads(r.stdout)["result"]["forge"], "github")


if __name__ == "__main__":
    unittest.main()
