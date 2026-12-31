#!/usr/bin/env python3
"""Bounded read-only GitLab helpers and offline checks. Python 3.12+, Linux."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import re
import selectors
import signal
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit

VERSION = "1.4.0"
MAX_INPUT = 2 * 1024 * 1024
SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
# GitLab's username shape (Gitlab::PathRegex): first character [A-Za-z0-9_.], then
# [A-Za-z0-9_.-], at most 255 characters, no trailing "." and no ".git"/".atom" ending.
USERNAME = re.compile(r"[A-Za-z0-9_]|[A-Za-z0-9_.][A-Za-z0-9_.-]{0,253}[A-Za-z0-9_-]")


class GuardError(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def require(test, code):
    if not test:
        raise GuardError(code)


def integer(value):
    require(type(value) is int and value > 0, "invalid_id")
    return value


def sha(value):
    require(isinstance(value, str) and SHA.fullmatch(value), "invalid_sha")
    return value


def clean_string(value):
    require(
        isinstance(value, str) and value and not any(ord(c) < 32 or ord(c) == 127 for c in value),
        "invalid_string",
    )
    return value


def host(value):
    clean_string(value)
    require(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?(?::[0-9]{1,5})?", value) is not None,
        "invalid_host",
    )
    hostname, _, port = value.partition(":")
    require(
        all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", x) for x in hostname.split(".")),
        "invalid_host",
    )
    require(not port or 1 <= int(port) <= 65535, "invalid_host")
    return value


def project_path(value):
    clean_string(value)
    parts = value.split("/")
    require(
        len(parts) >= 2
        and all(
            re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", x)
            and x not in (".", "..")
            and not x.endswith(".git")
            for x in parts
        ),
        "invalid_project_path",
    )
    return value


def branch(value):
    clean_string(value)
    require(
        not value.startswith(("-", "/")) and not value.endswith(("/", ".")) and value != "@",
        "invalid_branch",
    )
    require(
        not any(x in value for x in ("..", "@{", "//")) and not re.search(r"[ ~^:?*\[\\]", value),
        "invalid_branch",
    )
    require(
        all(not x.startswith(".") and not x.endswith(".lock") for x in value.split("/")),
        "invalid_branch",
    )
    return value


def parse_remote(value):
    """Restricted non-secret HTTPS, ssh:// or scp syntax; no helper/local/alias inference."""
    clean_string(value)
    if "://" in value:
        try:
            p = urlsplit(value)
            require(
                p.scheme in ("https", "ssh") and not p.query and not p.fragment and p.hostname,
                "unsupported_remote",
            )
            require(
                p.password is None and (p.scheme == "ssh" or p.username is None),
                "credential_remote",
            )
            require(p.scheme != "ssh" or p.username in (None, "git"), "unsupported_ssh_user")
            require(p.port is None or 1 <= p.port <= 65535, "invalid_remote_port")
            h = p.hostname.lower()
            if p.port and (p.scheme == "https" and p.port != 443):
                h += ":" + str(p.port)
            path = p.path.removeprefix("/")
            # SSH port is transport metadata, not the GitLab API port.
        except ValueError:
            raise GuardError("invalid_remote") from None
    else:
        m = re.fullmatch(r"(?:git@)?([A-Za-z0-9.-]+):([^:]+)", value)
        require(m, "unsupported_remote")
        h, path = m.group(1).lower(), m.group(2)
    if path.endswith(".git"):
        path = path[:-4]
    return {"host": host(h), "project_path": project_path(path)}


def _pairs(pairs):
    out = {}
    for key, value in pairs:
        require(key not in out, "duplicate_json_key")
        out[key] = value
    return out


def _json_float(raw):
    value = float(raw)
    require(math.isfinite(value), "invalid_json_number")
    return value


def _json_text(value):
    if isinstance(value, str):
        value.encode("utf-8", errors="strict")
    elif isinstance(value, dict):
        for key, item in value.items():
            _json_text(key)
            _json_text(item)
    elif isinstance(value, list):
        for item in value:
            _json_text(item)


def json_load(raw):
    require(isinstance(raw, (bytes, str)), "invalid_json")
    try:
        require(
            len(raw if isinstance(raw, bytes) else raw.encode("utf-8")) <= MAX_INPUT, "input_limit"
        )
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        value = json.loads(
            raw,
            object_pairs_hook=_pairs,
            parse_float=_json_float,
            parse_constant=lambda _: (_ for _ in ()).throw(GuardError("invalid_json_number")),
        )
        _json_text(value)
        return value
    except (ValueError, UnicodeError, RecursionError):
        raise GuardError("invalid_json") from None


def load_file(path):
    with open(path, "rb") as f:
        return json_load(f.read(MAX_INPUT + 1))


def utcnow():
    return dt.datetime.now(dt.UTC)


def timestamp(value):
    try:
        stamp = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        require(stamp.tzinfo is not None, "invalid_timestamp")
        return stamp
    except (TypeError, AttributeError, ValueError):
        raise GuardError("invalid_timestamp") from None


def optional_sha(value):
    return None if value is None else sha(value)


def optional_timestamp(value):
    """None or the original timezone-aware ISO-8601 string."""
    if value is None:
        return None
    timestamp(value)
    return value


def access_level(permissions):
    """Highest project/group access level; None when GitLab reports neither."""
    require(permissions is None or type(permissions) is dict, "invalid_permissions")
    levels = []
    for key in ("project_access", "group_access"):
        access = None if permissions is None else permissions.get(key)
        if access is None:
            continue
        require(type(access) is dict, "invalid_permissions")
        level = access.get("access_level")
        require(type(level) is int and level >= 0, "invalid_permissions")
        levels.append(level)
    return max(levels) if levels else None


def note_author(note):
    author = note.get("author")
    username = author.get("username") if type(author) is dict else None
    require(
        type(username) is str
        and USERNAME.fullmatch(username)
        and not username.endswith((".git", ".atom")),
        "invalid_note_author",
    )
    return username


def member_access_level(member, uid):
    """The access level of one `members/all/:user_id` answer; None for no active membership."""
    if member is None:
        return None
    identity = member.get("id") if type(member) is dict else None
    require(type(identity) is int and identity == uid, "invalid_member")
    if member.get("state", "active") != "active":
        return None
    level = member.get("access_level")
    require(type(level) is int and level >= 0, "invalid_member")
    return level


def validate_policy(p):
    require(
        type(p) is dict
        and set(p)
        == {
            "schema_version",
            "targets",
            "timeout_seconds",
            "max_output_bytes",
            "max_pages",
            "max_items",
        },
        "invalid_policy_fields",
    )
    require(p["schema_version"] == 1 and type(p["schema_version"]) is int, "policy_version")
    require(type(p["targets"]) is list and p["targets"], "invalid_targets")
    for t in p["targets"]:
        require(
            type(t) is dict and set(t) == {"host", "project_id", "project_path"}, "invalid_target"
        )
        host(t["host"])
        integer(t["project_id"])
        project_path(t["project_path"])
    require(
        len({(t["host"], t["project_id"]) for t in p["targets"]}) == len(p["targets"]),
        "duplicate_target",
    )
    require(
        len({(t["host"], t["project_path"]) for t in p["targets"]}) == len(p["targets"]),
        "duplicate_target_path",
    )
    for k, low, high in [
        ("timeout_seconds", 1, 120),
        ("max_output_bytes", 1024, MAX_INPUT),
        ("max_pages", 1, 100),
        ("max_items", 1, 10000),
    ]:
        require(type(p[k]) is int and low <= p[k] <= high, "invalid_limit")
    return p


def target(policy, hostname, pid):
    host(hostname)
    integer(pid)
    found = [x for x in policy["targets"] if x["host"] == hostname and x["project_id"] == pid]
    require(len(found) == 1, "target_not_allowed")
    return found[0]


REDIRECT_ENV = {
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_COMMON_DIR",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_NAMESPACE",
    "GIT_REPLACE_REF_BASE",
    "GIT_CONFIG",
    "GIT_CONFIG_COUNT",
    "GIT_CONFIG_PARAMETERS",
}


def reject_git_overrides():
    require(
        not any(k in os.environ for k in REDIRECT_ENV)
        and not any(k.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")) for k in os.environ),
        "git_environment_override",
    )


GLAB_TOKEN_ENV = ("GITLAB_TOKEN", "GITLAB_ACCESS_TOKEN", "OAUTH_TOKEN")


def process_environment(base=None):
    """The effective child environment; explicit bases never inherit host values."""
    env = dict(os.environ if base is None else base)
    for key in list(env):
        if key.startswith(("GIT_TRACE", "GLAB_DEBUG")):
            del env[key]
    env.update(
        {
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_OPTIONAL_LOCKS": "0",
            "GLAB_CHECK_UPDATE": "false",
            "GLAB_NO_PROMPT": "1",
            "NO_COLOR": "1",
            "GIT_PAGER": "cat",
            "PAGER": "cat",
            "LC_ALL": "C",
        }
    )
    return env


def run(
    argv, cwd, timeout=30, limit=65536, allowed_codes=(0,), *, return_status=False, environment=None
):
    """Drain both pipes with a shared byte budget; suppress raw failures and kill process group."""
    require(
        type(timeout) in (int, float)
        and 0 < timeout <= 120
        and type(limit) is int
        and 0 < limit <= MAX_INPUT,
        "invalid_process_limits",
    )
    env = process_environment(environment)
    if argv and Path(str(argv[0])).name != "glab":
        # Only glab needs a GitLab token; Git, its hooks, fsmonitor and helpers never see one.
        for key in GLAB_TOKEN_ENV:
            env.pop(key, None)
    try:
        proc = subprocess.Popen(
            argv,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
    except FileNotFoundError:
        raise GuardError("executable_or_cwd_missing") from None
    out = bytearray()
    total = 0
    start = time.monotonic()
    try:
        with selectors.DefaultSelector() as sel:
            sel.register(proc.stdout, selectors.EVENT_READ, True)
            sel.register(proc.stderr, selectors.EVENT_READ, False)
            while sel.get_map():
                remaining = timeout - (time.monotonic() - start)
                require(remaining > 0, "process_timeout")
                for key, _ in sel.select(min(remaining, 0.1)):
                    data = os.read(key.fileobj.fileno(), min(65536, limit - total + 1))
                    if not data:
                        sel.unregister(key.fileobj)
                        continue
                    total += len(data)
                    require(total <= limit, "output_limit")
                    if key.data:
                        out.extend(data)
            # Wait for exit without reaping: the unreaped child keeps its PID and process group
            # reserved, so the kill below can never reach a recycled PID.
            while not _exited(proc.pid):
                require(time.monotonic() - start < timeout, "process_timeout")
                time.sleep(0.01)
    finally:
        # Stop descendants left holding resources, then reap the child.
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()
        proc.stdout.close()
        proc.stderr.close()
    require(proc.returncode in allowed_codes, "command_failed")
    return (bytes(out), proc.returncode) if return_status else bytes(out)


def _exited(pid):
    """True once the child has exited; it stays unreaped (a zombie) until `wait`."""
    info = os.waitid(os.P_PID, pid, os.WEXITED | os.WNOWAIT | os.WNOHANG)
    return info is not None and info.si_pid == pid


def as_text(data):
    try:
        return data.decode("utf-8").rstrip("\n")
    except UnicodeError:
        raise GuardError("invalid_utf8") from None


class Reader:
    """Explicit host plus fixed endpoints; never exposes a user-selected HTTP method."""

    def __init__(self, policy, hostname, cwd):
        self.policy = validate_policy(policy)
        self.host = host(hostname)
        require(any(t["host"] == self.host for t in policy["targets"]), "host_not_allowed")
        self.cwd = str(Path(cwd).resolve(strict=True))
        self.deadline = time.monotonic() + policy["timeout_seconds"]

    def get(self, endpoint, query=None):
        remaining = self.deadline - time.monotonic()
        require(remaining > 0, "operation_timeout")
        if query:
            endpoint += "?" + urlencode(query)
        raw = run(
            ["glab", "api", "--hostname", self.host, "--method", "GET", endpoint],
            self.cwd,
            timeout=remaining,
            limit=self.policy["max_output_bytes"],
        )
        return json_load(raw)

    def get_or_none(self, endpoint):
        """GET one object; None when GitLab answers 404 (glab exits 1 with the JSON message)."""
        remaining = self.deadline - time.monotonic()
        require(remaining > 0, "operation_timeout")
        raw, code = run(
            ["glab", "api", "--hostname", self.host, "--method", "GET", endpoint],
            self.cwd,
            timeout=remaining,
            limit=self.policy["max_output_bytes"],
            allowed_codes=(0, 1),
            return_status=True,
        )
        if code == 0:
            return json_load(raw)
        try:
            answer = json_load(raw)
        except GuardError:
            raise GuardError("command_failed") from None
        message = answer.get("message") if type(answer) is dict else None
        require(type(message) is str and re.match(r"404\b", message), "command_failed")
        return None

    def project(self, pid):
        t = target(self.policy, self.host, pid)
        p = self.get(f"projects/{pid}")
        require(
            type(p) is dict
            and integer(p.get("id")) == pid
            and p.get("path_with_namespace") == t["project_path"],
            "project_mismatch",
        )
        return p

    def pages(self, endpoint):
        result = []
        seen = set()
        for page in range(1, self.policy["max_pages"] + 1):
            items = self.get(endpoint, {"per_page": 100, "page": page})
            require(type(items) is list and len(items) <= 100, "invalid_page")
            for item in items:
                require(
                    type(item) is dict
                    and (
                        (type(item.get("id")) is int and item["id"] > 0)
                        or (type(item.get("id")) is str and bool(item["id"]))
                    ),
                    "invalid_item",
                )
                key = item["id"]
                require(key not in seen, "pagination_changed_or_repeated")
                seen.add(key)
                result.append(item)
            require(len(result) <= self.policy["max_items"], "item_limit")
            if len(items) < 100:
                return result
        raise GuardError("page_limit")


def preflight(policy, hostname, pid, repo, remote="origin"):
    reject_git_overrides()
    validate_policy(policy)
    expected = target(policy, hostname, pid)
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", remote), "invalid_remote_name")
    repo = str(Path(repo).resolve(strict=True))

    def git(*args, codes=(0,)):
        return run(
            ["git", *args], repo, policy["timeout_seconds"], policy["max_output_bytes"], codes
        )

    root = as_text(git("rev-parse", "--show-toplevel"))
    require(Path(root).resolve() == Path(repo), "require_worktree_root")
    require(as_text(git("rev-parse", "--is-inside-work-tree")) == "true", "not_worktree")
    # Git network commands can invoke arbitrary helpers/config. Never invoke them here.
    for direction in ((), ("--push",)):
        urls = as_text(git("remote", "get-url", *direction, "--all", remote)).splitlines()
        require(
            len(urls) == 1
            and parse_remote(urls[0])
            == {"host": hostname, "project_path": expected["project_path"]},
            "remote_mismatch",
        )
    current = as_text(git("symbolic-ref", "--quiet", "--short", "HEAD", codes=(0, 1)))
    if current:
        branch(current)
    head = sha(as_text(git("rev-parse", "--verify", "HEAD")))
    status = git("status", "--porcelain=v1", "-z")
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
    version = as_text(run(["glab", "--version"], repo, policy["timeout_seconds"], 4096))
    api = Reader(policy, hostname, repo)
    project = api.project(pid)
    level = access_level(project.get("permissions"))
    user = api.get("user")
    require(type(user) is dict, "invalid_identity")
    uid = integer(user.get("id"))
    if level is None:
        # `permissions` omits access through a project shared with a group; the members API
        # includes inherited and invited members. A 404 is no membership (an instance admin who
        # is not a member also reads null).
        level = member_access_level(api.get_or_none(f"projects/{pid}/members/all/{uid}"), uid)
    web_url = project.get("web_url")
    # Only normalized fields leave the helper: no raw URL credentials/status filenames.
    return {
        "schema_version": 1,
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
        "web_url": web_url if type(web_url) is str else None,
        "actor_id": uid,
        "access_level": level,
        "glab_version": version,
        "read_at": utcnow().isoformat(),
        "warnings": [
            "Transport aliases, helpers and credentials require separate trusted inspection; "
            "no Git network call performed."
        ],
    }


def collect_mr(policy, hostname, pid, iid, repo):
    integer(iid)
    api = Reader(policy, hostname, repo)
    api.project(pid)
    m = api.get(f"projects/{pid}/merge_requests/{iid}")
    require(
        type(m) is dict
        and integer(m.get("iid")) == iid
        and integer(m.get("target_project_id")) == pid,
        "mr_mismatch",
    )
    source = integer(m.get("source_project_id"))
    sha(m.get("sha"))
    branch(m.get("source_branch"))
    branch(m.get("target_branch"))
    source_allowed = any(
        t["host"] == hostname and t["project_id"] == source for t in policy["targets"]
    )
    if source_allowed and source != pid:
        api.project(source)
    require(
        type(m.get("state")) is str
        and type(m.get("draft")) is bool
        and type(m.get("detailed_merge_status")) is str
        and type(m.get("squash")) is bool
        and type(m.get("squash_on_merge")) is bool,
        "invalid_mr_state",
    )
    merge_commit = optional_sha(m.get("merge_commit_sha"))
    squash_commit = optional_sha(m.get("squash_commit_sha"))
    merged_at = optional_timestamp(m.get("merged_at"))
    closed_at = optional_timestamp(m.get("closed_at"))
    refs = m.get("diff_refs")
    require(refs is None or type(refs) is dict, "invalid_diff_refs")
    if refs is not None:
        refs = {k: sha(refs.get(k)) for k in ("base_sha", "start_sha", "head_sha")}
    raw_discussions = api.pages(f"projects/{pid}/merge_requests/{iid}/discussions")
    discussions = []
    for d in raw_discussions:
        require(type(d.get("notes")) is list, "invalid_discussion")
        for n in d["notes"]:
            require(
                type(n) is dict
                and type(n.get("resolvable")) is bool
                and type(n.get("system")) is bool,
                "invalid_discussion_note",
            )
            if n["resolvable"]:
                require(type(n.get("resolved")) is bool, "invalid_resolution")
                discussions.append(
                    {
                        "discussion_id": d["id"],
                        "note_id": integer(n.get("id")),
                        "resolved": n["resolved"],
                        "author_username": note_author(n),
                        "system": n["system"],
                    }
                )
    pipe = m.get("head_pipeline")
    pipeline = None
    jobs = []
    bridges = []
    if pipe is not None:
        require(type(pipe) is dict, "invalid_pipeline")
        ppid = integer(pipe.get("project_id"))
        piid = integer(pipe.get("id"))
        api.project(ppid)  # A fork pipeline belongs to its own project.
        pipeline_raw = api.get(f"projects/{ppid}/pipelines/{piid}")
        require(
            type(pipeline_raw) is dict
            and integer(pipeline_raw.get("id")) == piid
            and integer(pipeline_raw.get("project_id")) == ppid,
            "pipeline_mismatch",
        )
        sha(pipeline_raw.get("sha"))
        for key in ("ref", "source", "status"):
            clean_string(pipeline_raw.get(key))
        pipeline = {
            k: pipeline_raw.get(k)
            for k in (
                "id",
                "project_id",
                "sha",
                "ref",
                "source",
                "status",
                "created_at",
                "updated_at",
            )
        }
        for j in api.pages(f"projects/{ppid}/pipelines/{piid}/jobs"):
            require(
                type(j.get("allow_failure")) is bool
                and type(j.get("pipeline")) is dict
                and integer(j["pipeline"].get("id")) == piid,
                "job_mismatch",
            )
            for key in ("name", "stage", "status"):
                clean_string(j.get(key))
            jobs.append({k: j.get(k) for k in ("id", "name", "stage", "status", "allow_failure")})
        for b in api.pages(f"projects/{ppid}/pipelines/{piid}/bridges"):
            require(type(b.get("allow_failure")) is bool, "invalid_bridge")
            for key in ("name", "status"):
                clean_string(b.get(key))
            downstream = b.get("downstream_pipeline")
            if downstream is not None:
                require(type(downstream) is dict, "invalid_downstream")
                integer(downstream.get("id"))
                integer(downstream.get("project_id"))
                downstream = {
                    k: downstream.get(k) for k in ("id", "project_id", "sha", "ref", "status")
                }
            bridges.append(
                {
                    **{k: b.get(k) for k in ("id", "name", "status", "allow_failure")},
                    "downstream_pipeline": downstream,
                }
            )
    latest = api.get(f"projects/{pid}/merge_requests/{iid}")
    require(type(latest) is dict, "invalid_mr")
    for k in (
        "sha",
        "source_project_id",
        "target_project_id",
        "source_branch",
        "target_branch",
        "head_pipeline",
        "diff_refs",
        "state",
        "draft",
        "detailed_merge_status",
        "should_remove_source_branch",
        "force_remove_source_branch",
        "squash",
        "squash_on_merge",
        "merge_commit_sha",
        "squash_commit_sha",
        "merged_at",
        "closed_at",
    ):
        require(latest.get(k) == m.get(k), "mr_changed_during_read")
    return {
        "schema_version": 1,
        "host": hostname,
        "project_id": pid,
        "mr_iid": iid,
        "source_project_id": source,
        "source_project_allowed": source_allowed,
        "source_project_verified": source_allowed,
        "source_branch": m["source_branch"],
        "target_branch": m["target_branch"],
        "mr_head_sha": m["sha"],
        "state": m.get("state"),
        "draft": m.get("draft"),
        "detailed_merge_status": m.get("detailed_merge_status"),
        "squash": m["squash"],
        "squash_on_merge": m["squash_on_merge"],
        "merge_commit_sha": merge_commit,
        "squash_commit_sha": squash_commit,
        "merged_at": merged_at,
        "closed_at": closed_at,
        "diff_refs": refs,
        "pipeline": pipeline,
        "jobs": jobs,
        "bridges": bridges,
        "resolvable_notes": discussions,
        "read_at": utcnow().isoformat(),
        "merge_readiness": "not_evaluated",
        "warnings": [
            "Approval rules, branch protection, pipeline provenance and required-job policy "
            "need separate verification."
        ],
    }


def fresh_pair(before, current, now=None, max_age=120):
    """Compare exact normalized identities, not permission or merge readiness."""
    require(type(before) is dict and type(current) is dict, "invalid_snapshot")
    for obj in (before, current):
        host(obj.get("host"))
        integer(obj.get("project_id"))
        integer(obj.get("mr_iid"))
        integer(obj.get("source_project_id"))
        branch(obj.get("source_branch"))
        branch(obj.get("target_branch"))
        sha(obj.get("mr_head_sha"))
        age = ((now or utcnow()) - timestamp(obj.get("read_at"))).total_seconds()
        require(0 <= age <= max_age, "stale_snapshot")
    for k in (
        "host",
        "project_id",
        "mr_iid",
        "source_project_id",
        "source_branch",
        "target_branch",
        "mr_head_sha",
    ):
        require(before[k] == current[k], "snapshot_changed")
    return {"checks_passed": True, "scope": "identity_and_head_only", "authorizes_mutation": False}


def staged_paths(raw, owned):
    """Check git diff --cached --name-only --no-renames -z bytes; deletion/rename paths explicit."""
    require(
        type(owned) is list
        and owned
        and all(
            type(x) is str and x and not x.startswith("/") and ".." not in x.split("/")
            for x in owned
        ),
        "invalid_owned_paths",
    )
    require(raw == b"" or raw.endswith(b"\0"), "invalid_nul_paths")
    try:
        paths = raw[:-1].decode("utf-8").split("\0") if raw else []
    except UnicodeError:
        raise GuardError("non_utf8_paths_require_manual_review") from None
    require(all(p and p in owned for p in paths), "unowned_staged_paths")
    return paths


def reconcile_notes(notes, marker, actor_id, desired_body):
    integer(actor_id)
    clean_string(marker)
    require(
        type(notes) is list and type(desired_body) is str and marker in desired_body,
        "invalid_note_input",
    )
    matches = []
    for n in notes:
        require(
            type(n) is dict and type(n.get("body")) is str and type(n.get("author")) is dict,
            "invalid_note",
        )
        if marker in n["body"]:
            require(integer(n["author"].get("id")) == actor_id, "marker_not_owned")
            matches.append(n)
    require(len(matches) <= 1, "ambiguous_note_marker")
    if not matches:
        return {"decision": "absent_not_proof_of_failed_write"}
    n = matches[0]
    return {
        "decision": "already_present" if n["body"] == desired_body else "update_candidate",
        "note_id": integer(n.get("id")),
    }


def inline_position(refs, expected_head, diff, side, line):
    """Single-line text comments using a complete GitLab diff record and exact refs."""
    require(type(refs) is dict and type(diff) is dict, "invalid_diff")
    for k in ("base_sha", "start_sha", "head_sha"):
        sha(refs.get(k))
    require(refs["head_sha"] == sha(expected_head), "outdated_diff")
    require(side in ("old", "new"), "invalid_side")
    integer(line)
    require(
        not any(diff.get(k) for k in ("collapsed", "too_large", "binary", "overflow")),
        "incomplete_diff",
    )
    for k in ("old_path", "new_path"):
        p = clean_string(diff.get(k))
        require(not p.startswith("/") and ".." not in p.split("/"), "invalid_diff_path")
    require(
        type(diff.get("diff")) is str and len(diff["diff"].encode()) <= MAX_INPUT,
        "invalid_diff_text",
    )
    old = new = None
    old_left = new_left = 0
    found = None
    old_end = new_end = -1
    # Unified diffs use LF; CR/Unicode separators inside a payload are file data.
    lines = diff["diff"].split("\n")
    if lines[-1] == "":
        lines.pop()
    for text in lines:
        if text.startswith("@@ "):
            require(old_left == new_left == 0, "truncated_hunk")
            m = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", text)
            require(m, "invalid_hunk")
            old, new = int(m[1]), int(m[3])
            old_left = int(m[2] or 1)
            new_left = int(m[4] or 1)
            require((old > 0 or old_left == 0) and (new > 0 or new_left == 0), "invalid_hunk_start")
            require(old >= old_end and new >= new_end, "overlapping_hunks")
            old_end = old + old_left
            new_end = new + new_left
            continue
        if old is None or text == "\\ No newline at end of file":
            continue
        require(text and text[0] in " +-", "invalid_diff_line")
        positions = {}
        if text[0] in " -":
            positions["old_line"] = old
            old += 1
            old_left -= 1
        if text[0] in " +":
            positions["new_line"] = new
            new += 1
            new_left -= 1
        require(old_left >= 0 and new_left >= 0, "invalid_hunk_counts")
        if positions.get(side + "_line") == line:
            require(found is None, "ambiguous_diff_line")
            found = positions
    require(old_left == new_left == 0, "truncated_hunk")
    require(found is not None, "line_not_in_diff")
    return {
        "position_type": "text",
        **{k: refs[k] for k in ("base_sha", "start_sha", "head_sha")},
        "old_path": diff["old_path"],
        "new_path": diff["new_path"],
        **found,
    }


def cli():
    require(sys.version_info >= (3, 12), "python_312_required")
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("preflight", "mr-state"):
        p = sub.add_parser(name)
        p.add_argument("--policy", required=True)
        p.add_argument("--host", required=True)
        p.add_argument("--project-id", required=True, type=int)
        p.add_argument("--repo", required=True)
        if name == "preflight":
            p.add_argument("--remote", default="origin")
        else:
            p.add_argument("--mr-iid", required=True, type=int)
    for name in ("fresh-pair", "note-reconcile", "inline-position", "remote"):
        sub.add_parser(
            name, help="Read one bounded JSON object from stdin; see references/helper-contracts.md"
        )
    args = parser.parse_args()
    if args.command in ("preflight", "mr-state"):
        policy = validate_policy(load_file(args.policy))
        if args.command == "preflight":
            return preflight(policy, args.host, args.project_id, args.repo, args.remote)
        return collect_mr(policy, args.host, args.project_id, args.mr_iid, args.repo)
    data = json_load(sys.stdin.buffer.read(MAX_INPUT + 1))
    require(type(data) is dict, "invalid_input")
    if args.command == "remote":
        return parse_remote(data["remote"])
    if args.command == "fresh-pair":
        return fresh_pair(data["before"], data["current"])
    if args.command == "note-reconcile":
        return reconcile_notes(
            data["notes"], data["marker"], data["actor_id"], data["desired_body"]
        )
    return inline_position(
        data["refs"], data["expected_head"], data["diff"], data["side"], data["line"]
    )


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
