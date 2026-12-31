#!/usr/bin/env python3
"""Bounded read-only GitHub/GitLab helpers and offline checks. Python 3.12+, Linux."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

import forge_github
import forge_gitlab
from core import (
    MAX_INPUT,
    NEUTRAL_CWD,
    TOKEN_ENV,
    GuardError,
    as_text,
    branch,
    integer,
    json_load,
    load_file,
    parse_remote,
    reject_git_overrides,
    require,
    run,
    sha,
    utcnow,
)
from reader import (
    CLI,
    Reader,
    forge_name,
    forge_path,
    fresh_pair,
    reconcile_notes,
    target,
    validate_policy,
)

ADAPTERS = {"github": forge_github, "gitlab": forge_gitlab}
KNOWN_HOSTS = {"github.com": "github", "gitlab.com": "gitlab"}


def repository(repo, remote):
    """The resolved worktree root and a read-only Git runner for it."""
    reject_git_overrides()
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", remote), "invalid_remote_name")
    repo = str(Path(repo).resolve(strict=True))

    def git(*args, codes=(0,)):
        return run(["git", *args], repo, 30, 65536, codes)

    root = as_text(git("rev-parse", "--show-toplevel"))
    require(Path(root).resolve() == Path(repo), "require_worktree_root")
    require(as_text(git("rev-parse", "--is-inside-work-tree")) == "true", "not_worktree")
    return repo, git


def remote_target(git, remote):
    """One parsed (host, path) that both the fetch and the push URL name."""
    found = []
    # Git network commands can invoke arbitrary helpers/config. Never invoke them here.
    for direction in ((), ("--push",)):
        urls = as_text(git("remote", "get-url", *direction, "--all", remote)).splitlines()
        require(len(urls) == 1, "remote_mismatch")
        found.append(parse_remote(urls[0]))
    require(
        found[0]["host"] == found[1]["host"]
        and found[0]["project_path"].casefold() == found[1]["project_path"].casefold(),
        "remote_mismatch",
    )
    return found[0]


def has_login(cli, hostname):
    """Whether `cli` holds a stored login for exactly this host.

    Tokens from the environment are withheld: the host comes from repository configuration,
    and a CLI would otherwise send an environment token to whatever host it names.
    """
    environment = {k: v for k, v in os.environ.items() if k not in TOKEN_ENV}
    argv = [cli, "auth", "status", "--hostname", hostname]
    try:
        if cli == "gh":
            # A refresh rotates the stored credential; being killed mid-refresh could lose it.
            usage = run(
                ["gh", "auth", "status", "--help"], NEUTRAL_CWD, 30, environment=environment
            )
            if b"--no-refresh" in usage:
                argv.append("--no-refresh")
        _, code = run(
            argv,
            NEUTRAL_CWD,
            timeout=60,
            allowed_codes=(0, 1),
            return_status=True,
            environment=environment,
        )
    except GuardError as exc:
        require(exc.code in ("executable_or_cwd_missing", "command_failed"), exc.code)
        return False
    return code == 0


def detect(repo, remote="origin", policy=None):
    """Which forge serves this remote. Repository files are never consulted."""
    repo, git = repository(repo, remote)
    found = remote_target(git, remote)
    hostname = found["host"]
    require(":" not in hostname, "unsupported_host_port")
    declared = None
    if policy is not None:
        targets = validate_policy(policy)["targets"]
        declared = next((t["forge"] for t in targets if t["host"] == hostname), None)
    known = KNOWN_HOSTS.get(hostname) or ("github" if hostname.endswith(".ghe.com") else None)
    require(known is None or declared in (None, known), "forge_conflict")
    if known:
        forge, basis = known, "known_host"
    elif declared:
        forge, basis = declared, "declared"
    else:
        logins = [name for name, cli in CLI.items() if has_login(cli, hostname)]
        require(len(logins) == 1, "forge_ambiguous")
        forge, basis = logins[0], "cli_login"
    return {
        "forge": forge,
        "host": hostname,
        "project_path": forge_path(forge, found["project_path"]),
        "remote_name": remote,
        "basis": basis,
    }


def preflight(policy, hostname, pid, repo, remote="origin"):
    reject_git_overrides()
    validate_policy(policy)
    expected = target(policy, hostname, pid)
    forge = expected["forge"]
    repo, git = repository(repo, remote)
    found = remote_target(git, remote)
    require(
        found["host"] == hostname
        and found["project_path"].casefold() == expected["project_path"].casefold(),
        "remote_mismatch",
    )
    current = as_text(git("symbolic-ref", "--quiet", "HEAD", codes=(0, 1)))
    if current:
        require(current.startswith("refs/heads/"), "invalid_branch")
        current = branch(current.removeprefix("refs/heads/"))
    head = sha(as_text(git("rev-parse", "--verify", "HEAD")))
    status = git(
        "status", "--porcelain=v1", "-z", "--ignore-submodules=none", "--untracked-files=normal"
    )
    operations = []
    for name in (
        "MERGE_HEAD",
        "CHERRY_PICK_HEAD",
        "REVERT_HEAD",
        "rebase-merge",
        "rebase-apply",
        "sequencer",
        "BISECT_START",
    ):
        loc = as_text(git("rev-parse", "--git-path", name))
        if (Path(repo) / loc).exists():
            operations.append(name)
    version = as_text(run([CLI[forge], "--version"], NEUTRAL_CWD, policy["timeout_seconds"], 4096))
    api = Reader(policy, hostname)
    adapter = ADAPTERS[forge]
    project = adapter.read_project(api, pid)
    user = api.get("user")
    require(type(user) is dict, "invalid_identity")
    uid = integer(user.get("id"))
    role, native = adapter.access(api, project, uid)
    # Only normalized fields leave the helper: no raw URL credentials/status filenames.
    return {
        "schema_version": 2,
        "forge": forge,
        "host": hostname,
        "project_id": pid,
        "project_path": expected["project_path"],
        "remote_name": remote,
        "worktree_root": repo,
        "source_branch": current or None,
        "local_head_sha": head,
        "dirty": bool(status),
        "in_progress": operations,
        "default_branch": project.get("default_branch"),
        "web_url": adapter.web_url(project),
        "actor_id": uid,
        "access_role": role,
        "cli_version": version.splitlines()[0] if version else "",
        "read_at": utcnow().isoformat(),
        "native": native,
        "warnings": [
            "Transport aliases, helpers and credentials require separate trusted inspection; "
            "no Git network call performed."
        ],
    }


def change_state(policy, hostname, pid, number):
    """One pull request or merge request, with its checks and review threads."""
    integer(number)
    api = Reader(policy, hostname)
    target(policy, hostname, pid)
    result = ADAPTERS[api.forge].change_state(api, pid, number)
    return {
        "schema_version": 2,
        "forge": api.forge,
        "host": hostname,
        "project_id": pid,
        "change_number": number,
        **result,
        "read_at": utcnow().isoformat(),
        "merge_readiness": "not_evaluated",
    }


def cli():
    require(sys.version_info >= (3, 12), "python_312_required")
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("detect")
    p.add_argument("--repo", required=True)
    p.add_argument("--remote", default="origin")
    p.add_argument("--policy")
    for name in ("preflight", "change-state"):
        p = sub.add_parser(name)
        p.add_argument("--policy", required=True)
        p.add_argument("--host", required=True)
        p.add_argument("--project-id", required=True, type=int)
        if name == "preflight":
            p.add_argument("--repo", required=True)
            p.add_argument("--remote", default="origin")
        else:
            p.add_argument("--number", required=True, type=int)
    for name in ("fresh-pair", "note-reconcile", "inline-position", "remote"):
        sub.add_parser(
            name,
            help="Read one bounded JSON object from stdin; "
            "see references/shared/helper-contracts.md",
        )
    args = parser.parse_args()
    if args.command == "detect":
        policy = load_file(args.policy) if args.policy else None
        return detect(args.repo, args.remote, policy)
    if args.command in ("preflight", "change-state"):
        policy = validate_policy(load_file(args.policy))
        if args.command == "preflight":
            return preflight(policy, args.host, args.project_id, args.repo, args.remote)
        return change_state(policy, args.host, args.project_id, args.number)
    data = json_load(sys.stdin.buffer.read(MAX_INPUT + 1))
    require(type(data) is dict, "invalid_input")
    if args.command == "remote":
        return parse_remote(data["remote"])
    if args.command == "fresh-pair":
        return fresh_pair(data["before"], data["current"])
    if args.command == "note-reconcile":
        return reconcile_notes(
            data["forge"], data["notes"], data["marker"], data["actor_id"], data["desired_body"]
        )
    return ADAPTERS[forge_name(data["forge"])].inline_position(data)


if __name__ == "__main__":
    try:
        result = cli()
        print(
            json.dumps({"status": "success", "effect": "none", "result": result}, ensure_ascii=True)
        )
    except (GuardError, OSError, KeyError, TypeError, ValueError, RecursionError) as exc:
        code = exc.code if isinstance(exc, GuardError) else "invalid_input_or_environment"
        print(json.dumps({"status": "blocked", "effect": "none", "error": code}))
        sys.exit(2)
