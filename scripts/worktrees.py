#!/usr/bin/env python3
"""Owned local Git worktrees, merge candidates and evidence. Linux/Python 3.12+."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
from contextlib import ExitStack, contextmanager
from pathlib import Path

from core import (
    REDIRECT_ENV,
    TOKEN_ENV,
    GuardError,
    branch,
    json_load,
    process_environment,
    reject_git_overrides,
    require,
    run,
    sha,
    utcnow,
)

VERSION = "2.0.0"
MARKERS = (
    "MERGE_HEAD",
    "CHERRY_PICK_HEAD",
    "REVERT_HEAD",
    "rebase-merge",
    "rebase-apply",
    "sequencer",
    "BISECT_START",
)
INVENTORY_LIMIT = 200000
# Every managed worktree lives directly in this directory of the main checkout.
WORKTREES_DIR = ".worktrees"


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()
    ).hexdigest()


def token(value):
    require(
        type(value) is str and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", value),
        "invalid_run_or_owner_id",
    )
    return value


def canonical(value, exists=True):
    require(type(value) is str and value and "\0" not in value, "invalid_path")
    p = Path(value)
    require(p.is_absolute() and ".." not in p.parts, "absolute_nontraversing_path_required")
    require(p.resolve(strict=exists) == p, "symlink_or_noncanonical_path")
    return p


def private_dir(path):
    require(not path.is_symlink(), "state_symlink")
    path.mkdir(mode=0o700, parents=False, exist_ok=True)
    info = path.stat()
    require(
        stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and info.st_mode & 0o077 == 0,
        "state_directory_not_private",
    )
    return path


def regular_bytes(path, limit=2 * 1024 * 1024):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), "regular_file_required")
        data = stream.read(limit + 1)
    require(len(data) <= limit, "input_limit")
    return data


def atomic_json(path, value, previous_generation=None):
    """Caller holds repository/run lock. Trusted parent; fsync file and directory."""
    if previous_generation is not None:
        old = json_load(regular_bytes(path))
        require(
            type(old) is dict and old.get("generation") == previous_generation,
            "manifest_generation_changed",
        )
    data = (json.dumps(value, ensure_ascii=True, sort_keys=True, indent=2) + "\n").encode()
    require(len(data) <= 2 * 1024 * 1024, "manifest_limit")
    fd, temp = tempfile.mkstemp(prefix=".write-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if previous_generation is None:
            os.link(temp, path)  # Exclusive publication; never replace a prior run.
            os.unlink(temp)
        else:
            require(not path.is_symlink(), "manifest_symlink")
            os.replace(temp, path)
        dfd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


@contextmanager
def lock(common, key):
    directory = private_dir(common / "git-workflows-locks")
    path = directory / (hashlib.sha256(key.encode()).hexdigest() + ".lock")
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        require(
            stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_mode & 0o077 == 0,
            "invalid_lock_file",
        )
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise GuardError("lock_busy") from None
        yield
    finally:
        os.close(fd)  # Never unlink locks: that would create two independent locks.


def git(repo, *args, codes=(0,), timeout=30):
    reject_git_overrides()
    argv = ["git", "--no-replace-objects", "-c", "core.fsmonitor=false", *args]
    return run(
        argv,
        str(repo),
        timeout=timeout,
        limit=2 * 1024 * 1024,
        allowed_codes=codes,
        return_status=True,
    )


def text_git(repo, *args, codes=(0,)):
    raw, _ = git(repo, *args, codes=codes)
    try:
        return raw.decode("utf-8").removesuffix("\n")
    except UnicodeError:
        raise GuardError("non_utf8_git_metadata") from None


def full_ref(value):
    require(type(value) is str and value.startswith("refs/heads/"), "local_branch_ref_required")
    branch(value[len("refs/heads/") :])
    return value


def oid(repo, value, kind="commit"):
    sha(value)
    require(text_git(repo, "cat-file", "-t", value) == kind, "wrong_object_type")
    return value


def resolve_ref(repo, ref):
    full_ref(ref)
    return oid(repo, text_git(repo, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}"))


def parse_worktrees(raw):
    require(raw.endswith(b"\0\0"), "malformed_worktree_list")
    rows = []
    for group in raw[:-2].split(b"\0\0"):
        row = {}
        for field in group.split(b"\0"):
            key, sep, value = field.partition(b" ")
            require(
                key
                in (b"worktree", b"HEAD", b"branch", b"detached", b"bare", b"locked", b"prunable")
                and key.decode() not in row,
                "malformed_worktree_list",
            )
            row[key.decode()] = os.fsdecode(value) if sep else True
        require(type(row.get("worktree")) is str, "malformed_worktree_list")
        rows.append(row)
    return rows


def worktree_list(repo):
    return parse_worktrees(git(repo, "worktree", "list", "--porcelain", "-z")[0])


def conflict_stages(raw):
    require(not raw or raw.endswith(b"\0"), "malformed_index")
    rows = []
    for item in raw.split(b"\0"):
        if not item:
            continue
        header, sep, path = item.partition(b"\t")
        parts = header.split()
        require(
            sep
            and path
            and len(parts) == 3
            and parts[0] in (b"100644", b"100755", b"120000", b"160000")
            and parts[2] in (b"1", b"2", b"3"),
            "malformed_index",
        )
        rows.append(
            {
                "path": os.fsdecode(path),
                "mode": parts[0].decode(),
                "oid": sha(parts[1].decode()),
                "stage": int(parts[2]),
            }
        )
    return rows


def uses_lfs(repo, paths, *, cached=False, source=None):
    """Detect effective filter attributes, not merely an installed LFS driver."""
    options = ["--cached"] if cached else ["--source=" + source]
    for start in range(0, len(paths), 64):
        raw = git(repo, "check-attr", *options, "-z", "filter", "--", *paths[start : start + 64])[0]
        fields = raw.split(b"\0")
        require(fields[-1] == b"" and (len(fields) - 1) % 3 == 0, "malformed_attributes")
        if any(fields[i] == b"lfs" for i in range(2, len(fields) - 1, 3)):
            return True
    return False


def inventory(repo, *args):
    """A listing bounded like every Git read; a listing over the bound is `inventory_limit`."""
    try:
        return git(repo, *args)[0]
    except GuardError as exc:
        if exc.code == "output_limit":
            raise GuardError("inventory_limit") from None
        raise


def repository_identity(repo):
    """Path, common dir, repository ID and registrations; no index or file inventory."""
    path = canonical(str(repo))
    require(text_git(path, "rev-parse", "--is-bare-repository") != "true", "unsupported_repository")
    common = canonical(text_git(path, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    root = canonical(text_git(path, "rev-parse", "--show-toplevel"))
    require(root == path, "require_worktree_root")
    info = common.stat()
    return {
        "path": str(root),
        "common_dir": str(common),
        "repository_id": digest([str(common), info.st_dev, info.st_ino]),
        "worktrees": worktree_list(root),
    }


def inspect(repo):
    path = canonical(str(repo))
    bare = text_git(path, "rev-parse", "--is-bare-repository") == "true"
    common = canonical(text_git(path, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    if bare:
        return {
            "supported": False,
            "unsupported": ["bare_repository"],
            "common_dir": str(common),
            "path": str(path),
        }
    root = canonical(text_git(path, "rev-parse", "--show-toplevel"))
    require(root == path, "require_worktree_root")
    raw, code = git(root, "rev-parse", "--verify", "HEAD", codes=(0, 128))
    head = sha(raw.decode().strip()) if code == 0 else None
    ref = text_git(root, "symbolic-ref", "--quiet", "HEAD", codes=(0, 1)) or None
    if ref:
        full_ref(ref)
    unsupported = []
    if head is None:
        unsupported.append("unborn_head")
    if text_git(root, "rev-parse", "--show-superproject-working-tree"):
        unsupported.append("submodule_worktree")
    index = inventory(root, "ls-files", "--stage", "-z")
    if any(x.startswith(b"160000 ") for x in index.split(b"\0")):
        unsupported.append("submodules")
    if text_git(root, "rev-parse", "--is-shallow-repository") == "true":
        unsupported.append("shallow_clone")
    if text_git(root, "config", "--bool", "--get", "core.sparseCheckout", codes=(0, 1)) == "true":
        unsupported.append("sparse_checkout")
    if git(
        root,
        "config",
        "--get-regexp",
        r"^(extensions\.partialclone|remote\..*\.promisor)$",
        codes=(0, 1),
    )[0]:
        unsupported.append("partial_clone")
    flags = inventory(root, "ls-files", "-v", "-z")
    if any(x and (x[:1].islower() or x[:1] == b"S") for x in flags.split(b"\0")):
        unsupported.append("hidden_index_flags")
    paths = [os.fsdecode(x.partition(b"\t")[2]) for x in index.split(b"\0") if x]
    if uses_lfs(root, paths, cached=True):
        unsupported.append("lfs")
    if (
        head
        and git(
            root,
            "grep",
            "-l",
            "-e",
            "filter=lfs",
            head,
            "--",
            ".gitattributes",
            ":(glob)**/.gitattributes",
            codes=(0, 1),
        )[0]
        and "lfs" not in unsupported
    ):
        unsupported.append("lfs")
    stages = conflict_stages(git(root, "ls-files", "-u", "-z")[0])
    operations = []
    for name in MARKERS:
        loc = Path(text_git(root, "rev-parse", "--path-format=absolute", "--git-path", name))
        if loc.exists():
            operations.append(name)
    # Untracked and ignored directories collapse to one entry each (an installed node_modules
    # is one ignored path); `dirty` and `ignored_paths` only need presence, not every file.
    raw_status = inventory(root, "status", "--porcelain=v1", "-z", "--untracked-files=normal")
    ignored = inventory(
        root,
        "ls-files",
        "--others",
        "--ignored",
        "--exclude-standard",
        "--directory",
        "--no-empty-directory",
        "-z",
    )
    info = common.stat()
    return {
        "supported": not unsupported,
        "unsupported": unsupported,
        "path": str(root),
        "common_dir": str(common),
        "repository_id": digest([str(common), info.st_dev, info.st_ino]),
        "head_oid": head,
        "branch_ref": ref,
        "dirty": bool(raw_status),
        "ignored_paths": [os.fsdecode(p) for p in ignored.split(b"\0") if p],
        "operations": operations,
        "conflicts": stages,
        "worktrees": worktree_list(root),
        "git_version": text_git(root, "--version"),
        "read_at": utcnow().isoformat(),
    }


def clean(observation):
    require(observation["supported"], "unsupported_repository")
    require(not observation["operations"] and not observation["conflicts"], "operation_in_progress")
    require(not observation["dirty"], "dirty_worktree")
    require(not observation["ignored_paths"], "ignored_data_present")


def status_classes(raw):
    """Classify NUL porcelain v1 status records, including --ignored=matching output."""
    require(not raw or raw.endswith(b"\0"), "malformed_status")
    fields = raw[:-1].split(b"\0") if raw else []
    classes = set()
    index = 0
    while index < len(fields):
        record = fields[index]
        require(len(record) > 3 and record[2:3] == b" ", "malformed_status")
        code = record[:2]
        if code == b"??":
            classes.add("untracked_files_present")
        elif code == b"!!":
            classes.add("ignored_data_present")
        else:
            classes.add("uncommitted_changes")
        # Renames and copies carry the original path as an extra field.
        index += 2 if code[:1] in (b"R", b"C") or code[1:] in (b"R", b"C") else 1
    return classes


def nested_repositories(root):
    """True when any directory below the tree root contains a .git entry."""
    seen = 0
    for directory, dirnames, filenames in os.walk(root, followlinks=False):
        seen += len(dirnames) + len(filenames)
        require(seen <= INVENTORY_LIMIT, "inventory_limit")
        if directory == str(root):
            dirnames[:] = [d for d in dirnames if d != ".git"]
            continue
        if ".git" in dirnames or ".git" in filenames:
            return True
    return False


def require_supported_tree(repo, commit, kind="commit"):
    """Reject unsupported layouts in the incoming commit before checkout/merge."""
    oid(repo, commit, kind)
    tree = git(repo, "ls-tree", "-r", "-z", commit)[0]
    require(not any(x.startswith(b"160000 ") for x in tree.split(b"\0")), "incoming_submodules")
    paths = [os.fsdecode(x.partition(b"\t")[2]) for x in tree.split(b"\0") if x]
    require(not uses_lfs(repo, paths, source=commit), "incoming_lfs")
    require(
        not git(
            repo,
            "grep",
            "-l",
            "-e",
            "filter=lfs",
            commit,
            "--",
            ".gitattributes",
            ":(glob)**/.gitattributes",
            codes=(0, 1),
        )[0],
        "incoming_lfs",
    )


def preflight(repo, source, target):
    state = inspect(repo)
    require(state["supported"], "unsupported_repository")
    require_supported_tree(repo, source)
    require_supported_tree(repo, target)
    raw, code = git(repo, "merge-tree", "--write-tree", "-z", target, source, codes=(0, 1, 128))
    require(code in (0, 1) and b"\0" in raw, "merge_tree_operational_error")
    try:
        tree = sha(raw.split(b"\0", 1)[0].decode("ascii"))
    except (UnicodeError, GuardError):
        raise GuardError("merge_tree_operational_error") from None
    oid(repo, tree, "tree")
    require(code == 0 or bool(raw.split(b"\0", 1)[1].strip(b"\0")), "merge_tree_operational_error")
    return {
        "status": "ok" if code == 0 else "conflict",
        "tree_oid": tree,
        "source_oid": source,
        "target_oid": target,
        "effect": "local_git_objects",
        "semantic_validation": "not_run",
    }


def add_ignore_rule(path):
    """Append the `.worktrees` rule to an ignore file unless it is already listed."""
    require(not path.is_symlink(), "ignore_file_symlink")
    text = path.read_bytes() if path.exists() else b""
    listed = {f"{p}{WORKTREES_DIR}{q}".encode() for p in ("", "/") for q in ("", "/")}
    if listed & {line.strip() for line in text.splitlines()}:
        return False
    with open(path, "ab") as stream:
        if text and not text.endswith(b"\n"):
            stream.write(b"\n")
        stream.write(f"/{WORKTREES_DIR}/\n".encode())
    return True


def prepare_worktrees_dir(root, common):
    """Create `.worktrees` and ignore it; True when the tracked `.gitignore` was changed.

    The local exclude rule covers branches that do not carry the `.gitignore` line yet.
    """
    require(not git(root, "ls-files", "-z", "--", WORKTREES_DIR)[0], "worktrees_dir_tracked")
    home = root / WORKTREES_DIR
    require(not home.is_symlink(), "symlink_or_noncanonical_path")
    home.mkdir(exist_ok=True)
    info = common / "info"
    info.mkdir(exist_ok=True)
    add_ignore_rule(info / "exclude")
    return add_ignore_rule(root / ".gitignore")


def validate_inputs(inputs, target_ref, base):
    require(
        type(inputs) is dict
        and set(inputs) == {"source_ref", "source_oid", "target_ref", "target_oid", "strategy"},
        "invalid_candidate_inputs",
    )
    full_ref(inputs["source_ref"])
    full_ref(inputs["target_ref"])
    sha(inputs["source_oid"])
    sha(inputs["target_oid"])
    require(
        inputs["source_ref"] != inputs["target_ref"]
        and inputs["target_ref"] == target_ref
        and inputs["target_oid"] == base
        and inputs["strategy"] == "ort-merge-commit",
        "invalid_candidate_inputs",
    )


def read_plan(path):
    raw = regular_bytes(path)
    data = json_load(raw)
    environment = None
    if type(data) is dict:
        require(set(data) == {"checks", "environment"}, "invalid_check_plan")
        environment = data["environment"]
        data = data["checks"]
        require(
            type(environment) is dict
            and all(
                re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k) and type(v) is str and "\0" not in v
                for k, v in environment.items()
            ),
            "invalid_check_environment",
        )
        require(
            not any(
                k in REDIRECT_ENV or k.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))
                for k in environment
            ),
            "git_environment_override",
        )
    require(type(data) is list and 1 <= len(data) <= 32, "required_checks_missing")
    ids = set()
    budget = 0
    for check in data:
        require(
            type(check) is dict and set(check) == {"id", "argv", "timeout_seconds"}, "invalid_check"
        )
        token(check["id"])
        require(check["id"] not in ids, "duplicate_check")
        ids.add(check["id"])
        require(
            type(check["argv"]) is list
            and check["argv"]
            and all(type(a) is str and a and "\0" not in a for a in check["argv"]),
            "invalid_check_argv",
        )
        require(
            environment is None or os.path.isabs(check["argv"][0]),
            "explicit_environment_requires_absolute_executable",
        )
        require(
            type(check["timeout_seconds"]) is int and 1 <= check["timeout_seconds"] <= 120,
            "invalid_check_timeout",
        )
        budget += check["timeout_seconds"]
    require(budget <= 600, "check_budget_exceeded")
    return raw, data, environment


class Store:
    def __init__(self, repo, state_dir):
        self.repo = canonical(str(repo))
        # Identity only: each command inspects the trees it acts on, so a large source inventory
        # never blocks resume, cleanup or remove (create re-inspects the source under its lock).
        self.observed = repository_identity(self.repo)
        self.common = Path(self.observed["common_dir"])
        self.repoid = self.observed["repository_id"]
        state = canonical(str(state_dir))
        require(state.is_dir(), "state_directory_required")
        require(
            all(not state.is_relative_to(Path(w["worktree"])) for w in self.observed["worktrees"]),
            "state_inside_worktree",
        )
        private_dir(state)
        self.directory = private_dir(state / self.repoid)

    def path(self, run_id):
        return self.directory / (token(run_id) + ".json")

    def load(self, run_id, owner):
        m = json_load(regular_bytes(self.path(run_id)))
        required = {
            "schema_version",
            "generation",
            "version",
            "run_id",
            "task_id",
            "owner",
            "repository",
            "workspace",
            "base_oid",
            "target_ref",
            "role",
            "state",
            "operation",
            "recovery_refs",
            "inputs",
            "validation",
            "publication",
            "updated_at",
        }
        require(
            type(m) is dict
            and set(m) == required
            and type(m["schema_version"]) is int
            and m["schema_version"] == 1,
            "invalid_manifest",
        )
        require(type(m["generation"]) is int and m["generation"] > 0, "invalid_generation")
        require(
            m["run_id"] == token(run_id) and m["owner"] == token(owner), "owner_or_run_mismatch"
        )
        require(
            m["repository"] == {"id": self.repoid, "common_dir": str(self.common)},
            "repository_changed",
        )
        require(
            type(m["workspace"]) is dict
            and set(m["workspace"]) == {"path", "branch_ref", "created_by", "identity"},
            "invalid_workspace",
        )
        canonical(m["workspace"]["path"], exists=False)
        full_ref(m["workspace"]["branch_ref"])
        require(m["workspace"]["created_by"] == "skill", "foreign_workspace")
        require(m["role"] in ("worker", "candidate"), "invalid_role")
        full_ref(m["target_ref"])
        sha(m["base_oid"])
        require(
            type(m["recovery_refs"]) is list
            and type(m["operation"]) is dict
            and type(m["validation"]) is dict
            and type(m["publication"]) is dict,
            "invalid_manifest",
        )
        require(
            m["state"]
            in (
                "discovered",
                "ready",
                "working",
                "conflicted",
                "candidate",
                "validated",
                "retained",
                "removed",
            ),
            "invalid_state",
        )
        require(
            m["operation"].get("kind")
            in ("create", "checkpoint", "merge", "commit_merge", "validate", "remove"),
            "invalid_operation",
        )
        require(
            m["operation"].get("status")
            in (
                "intent",
                "observed",
                "reconciled",
                "reconciled_no_commit",
                "conflict",
                "needs_commit",
                "operation_error",
                "reconciled_no_removal",
            ),
            "invalid_operation",
        )
        identity = m["workspace"]["identity"]
        require(
            identity is None
            or (
                type(identity) is list
                and len(identity) == 2
                and all(type(n) is int and n >= 0 for n in identity)
            ),
            "invalid_workspace_identity",
        )
        require(
            identity is not None
            or (m["operation"]["kind"] == "create" and m["operation"]["status"] == "intent"),
            "missing_workspace_identity",
        )
        if m["role"] == "candidate":
            validate_inputs(m["inputs"], m["target_ref"], m["base_oid"])
        else:
            require(m["inputs"] is None, "invalid_worker_inputs")
        require(
            m["validation"].get("status") in ("not_run", "passed", "failed"), "invalid_validation"
        )
        require(m["publication"] == {"status": "not_requested"}, "invalid_local_publication")
        return m

    def save(self, m):
        old = m["generation"]
        m["generation"] += 1
        m["version"] = VERSION
        m["updated_at"] = utcnow().isoformat()
        atomic_json(self.path(m["run_id"]), m, old)

    @contextmanager
    def locked(self, run_id, owner):
        # Run locks share the common dir, so alternate state roots cannot split locks.
        with lock(self.common, "run:" + token(run_id)):
            m = self.load(run_id, owner)
            with lock(self.common, "workspace:" + m["workspace"]["path"]):
                yield m

    def observe_owned(self, m):
        require(m["state"] != "removed", "workspace_removed")
        path = canonical(m["workspace"]["path"])
        info = path.stat()
        require(m["workspace"]["identity"] == [info.st_dev, info.st_ino], "workspace_replaced")
        s = inspect(path)
        require(
            s["repository_id"] == self.repoid and s["branch_ref"] == m["workspace"]["branch_ref"],
            "workspace_identity_changed",
        )
        require(
            any(
                w.get("worktree") == str(path) and w.get("branch") == m["workspace"]["branch_ref"]
                for w in s["worktrees"]
            ),
            "registration_changed",
        )
        return s

    def begin(self, m, kind, **details):
        m["operation"] = {
            "kind": kind,
            "status": "intent",
            "started_at": utcnow().isoformat(),
            **details,
        }
        m["validation"] = {"status": "not_run"}
        self.save(m)

    def finish(self, m, state, status="observed", **details):
        m["state"] = state
        m["operation"].update(status=status, **details)
        self.save(m)

    def create(
        self,
        run_id,
        owner,
        task_id,
        branch_name,
        path,
        base,
        target_ref,
        role="worker",
        inputs=None,
    ):
        token(run_id)
        token(owner)
        token(task_id)
        branch(branch_name)
        full_ref(target_ref)
        require(role in ("worker", "candidate"), "invalid_role")
        if role == "candidate":
            validate_inputs(inputs, target_ref, base)
            require_supported_tree(self.repo, inputs["source_oid"])
        else:
            require(inputs is None, "invalid_worker_inputs")
        root = canonical(self.observed["worktrees"][0]["worktree"])
        home = root / WORKTREES_DIR
        target = canonical(str(home / run_id if path is None else path), exists=False)
        require(target.parent == home, "workspace_outside_worktrees_dir")
        require(
            not target.is_relative_to(self.directory.parent)
            and not self.directory.parent.is_relative_to(target),
            "workspace_state_overlap",
        )
        require(
            all(
                not target.is_relative_to(Path(w["worktree"]))
                and not Path(w["worktree"]).is_relative_to(target)
                for w in self.observed["worktrees"]
                if w["worktree"] not in (str(target), str(root))
            ),
            "nested_workspace",
        )
        require_supported_tree(self.repo, base)
        resolve_ref(self.repo, target_ref)
        git(self.repo, "check-ref-format", "--branch", branch_name)
        with (
            lock(self.common, "registration"),
            lock(self.common, "run:" + run_id),
            lock(self.common, "workspace:" + str(target)),
        ):
            current = inspect(self.repo)
            require(
                current["supported"] and current["repository_id"] == self.repoid,
                "repository_changed",
            )
            require(
                all(
                    not target.is_relative_to(Path(w["worktree"]))
                    and not Path(w["worktree"]).is_relative_to(target)
                    for w in current["worktrees"]
                    if w["worktree"] not in (str(target), str(root))
                ),
                "nested_workspace",
            )
            gitignore_updated = prepare_worktrees_dir(root, self.common)
            canonical(str(target.parent))
            canonical(str(target), exists=False)
            if self.path(run_id).exists():
                m = self.load(run_id, owner)
                require(
                    m["workspace"]["path"] == str(target)
                    and m["workspace"]["branch_ref"] == "refs/heads/" + branch_name
                    and m["task_id"] == task_id
                    and m["base_oid"] == base
                    and m["target_ref"] == target_ref
                    and m["role"] == role
                    and m["inputs"] == inputs,
                    "run_collision",
                )
                require(
                    m["operation"].get("status") != "intent",
                    "pending_operation_requires_reconciliation",
                )
                observed = self.observe_owned(m)
                return {**self.observation(m, observed), "reused": True}
            require(not target.exists() and not target.is_symlink(), "workspace_collision")
            _, rc = git(
                self.repo,
                "show-ref",
                "--verify",
                "--quiet",
                "refs/heads/" + branch_name,
                codes=(0, 1),
            )
            require(rc == 1, "branch_collision")
            m = {
                "schema_version": 1,
                "generation": 1,
                "version": VERSION,
                "run_id": run_id,
                "task_id": task_id,
                "owner": owner,
                "repository": {"id": self.repoid, "common_dir": str(self.common)},
                "workspace": {
                    "path": str(target),
                    "branch_ref": "refs/heads/" + branch_name,
                    "created_by": "skill",
                    "identity": None,
                },
                "base_oid": base,
                "target_ref": target_ref,
                "role": role,
                "state": "discovered",
                "operation": {
                    "kind": "create",
                    "status": "intent",
                    "started_at": utcnow().isoformat(),
                },
                "recovery_refs": [],
                "inputs": inputs,
                "validation": {"status": "not_run"},
                "publication": {"status": "not_requested"},
                "updated_at": utcnow().isoformat(),
            }
            atomic_json(self.path(run_id), m)
            # Any failure leaves intent. Neither branch nor partial directory is deleted.
            git(self.repo, "worktree", "add", "-b", branch_name, str(target), base)
            info = target.stat()
            m["workspace"]["identity"] = [info.st_dev, info.st_ino]
            observed = self.observe_owned(m)
            require(observed["head_oid"] == base, "unexpected_created_head")
            clean(observed)
            self.finish(m, "ready")
            return {
                "status": "ok",
                "effect": "local_worktree_and_branch",
                "manifest": m,
                "observed": observed,
                "reused": False,
                # True: the main checkout's .gitignore now has an uncommitted line to commit.
                "gitignore_updated": gitignore_updated,
            }

    def checkpoint_locked(self, m):
        s = self.observe_owned(m)
        clean(s)
        ref = f"refs/git-workflows/recovery/{m['run_id']}/{m['generation'] + 1}"
        self.begin(m, "checkpoint", pre_oid=s["head_oid"], recovery_ref=ref)
        git(self.repo, "update-ref", ref, s["head_oid"], "0" * len(s["head_oid"]))
        require(
            text_git(self.repo, "rev-parse", "--verify", ref) == s["head_oid"],
            "recovery_ref_mismatch",
        )
        m["recovery_refs"].append({"ref": ref, "oid": s["head_oid"]})
        self.finish(m, "ready")
        return ref

    def checkpoint(self, run_id, owner):
        with self.locked(run_id, owner) as m:
            require(
                m["operation"].get("status") != "intent",
                "pending_operation_requires_reconciliation",
            )
            ref = self.checkpoint_locked(m)
            return {
                "status": "ok",
                "effect": "local_recovery_ref",
                "recovery_ref": ref,
                "manifest": m,
            }

    def sync(self, run_id, owner, target_oid, expected_head):
        with self.locked(run_id, owner) as m:
            require(
                m["operation"].get("status") != "intent",
                "pending_operation_requires_reconciliation",
            )
            s = self.observe_owned(m)
            clean(s)
            require(s["head_oid"] == sha(expected_head), "head_changed")
            require_supported_tree(self.repo, target_oid)
            self.checkpoint_locked(m)
            self.begin(m, "merge", pre_oid=s["head_oid"], incoming_oid=target_oid)
            name = m["workspace"]["branch_ref"][len("refs/heads/") :]
            _, code = git(
                m["workspace"]["path"],
                "-c",
                "merge.autoStash=false",
                "-c",
                "rerere.enabled=false",
                "-c",
                "rerere.autoupdate=false",
                "-c",
                f"branch.{name}.mergeOptions=",
                "merge",
                "--strategy=ort",
                "--no-squash",
                "--no-ff",
                "--no-commit",
                "--no-autostash",
                "--no-overwrite-ignore",
                target_oid,
                codes=(0, 1, 128),
            )
            after = self.observe_owned(m)
            if after["conflicts"]:
                self.finish(m, "conflicted", "conflict")
                outcome = "conflict"
            elif code == 0 and "MERGE_HEAD" in after["operations"]:
                self.finish(
                    m, "candidate" if m["role"] == "candidate" else "working", "needs_commit"
                )
                outcome = "needs_commit"
            elif code == 0 and not after["operations"]:
                clean(after)
                self.finish(m, "candidate" if m["role"] == "candidate" else "ready")
                outcome = "ok"
            else:
                self.finish(m, "retained", "operation_error")
                outcome = "operation_error"
            return {"status": outcome, "effect": "local_merge", "observed": after, "manifest": m}

    def finish_merge(self, run_id, owner, message):
        require(
            type(message) is str and 0 < len(message.encode()) <= 4096 and "\0" not in message,
            "invalid_commit_message",
        )
        with self.locked(run_id, owner) as m:
            s = self.observe_owned(m)
            require(s["supported"], "unsupported_repository")
            require(
                m["operation"].get("kind") == "merge"
                and m["operation"].get("status") in ("conflict", "needs_commit"),
                "no_owned_merge",
            )
            require(
                s["operations"] == ["MERGE_HEAD"] and not s["conflicts"] and not s["ignored_paths"],
                "merge_not_ready",
            )
            require(s["head_oid"] == m["operation"]["pre_oid"], "head_changed")
            require(
                text_git(s["path"], "rev-parse", "--verify", "MERGE_HEAD")
                == m["operation"]["incoming_oid"],
                "merge_head_changed",
            )
            # Require all remaining changes staged; the agent must review the full index.
            require(
                not git(s["path"], "diff", "--name-only", "-z")[0]
                and not git(s["path"], "ls-files", "--others", "--exclude-standard", "-z")[0],
                "unstaged_or_untracked_changes",
            )
            staged_tree = text_git(s["path"], "write-tree")
            require_supported_tree(s["path"], staged_tree, kind="tree")
            incoming = m["operation"]["incoming_oid"]
            previous = m["operation"]["pre_oid"]
            self.begin(m, "commit_merge", pre_oid=previous, incoming_oid=incoming)
            git(s["path"], "commit", "-m", message)
            after = self.observe_owned(m)
            clean(after)
            parents = text_git(s["path"], "show", "-s", "--format=%P", after["head_oid"]).split()
            require(parents == [previous, incoming], "unexpected_merge_parents")
            self.finish(
                m,
                "candidate" if m["role"] == "candidate" else "ready",
                candidate_oid=after["head_oid"],
            )
            return {"status": "ok", "effect": "local_commit", "observed": after, "manifest": m}

    def candidate(self, run_id, owner, task_id, branch_name, path, source_ref, target_ref):
        source = resolve_ref(self.repo, source_ref)
        target = resolve_ref(self.repo, target_ref)
        require(source_ref != target_ref, "identical_source_target")
        inputs = {
            "source_ref": source_ref,
            "source_oid": source,
            "target_ref": target_ref,
            "target_oid": target,
            "strategy": "ort-merge-commit",
        }
        created = self.create(
            run_id, owner, task_id, branch_name, path, target, target_ref, "candidate", inputs
        )
        if created["reused"]:
            return created
        require(
            resolve_ref(self.repo, source_ref) == source
            and resolve_ref(self.repo, target_ref) == target,
            "inputs_changed",
        )
        return self.sync(run_id, owner, source, target)

    def fingerprint(self, m, plan):
        s = self.observe_owned(m)
        clean(s)
        require(m["role"] == "candidate" and type(m["inputs"]) is dict, "candidate_required")
        inputs = m["inputs"]
        require(
            resolve_ref(self.repo, inputs["source_ref"]) == inputs["source_oid"]
            and resolve_ref(self.repo, inputs["target_ref"]) == inputs["target_oid"],
            "inputs_changed",
        )
        for ancestor in (inputs["source_oid"], inputs["target_oid"]):
            _, rc = git(
                self.repo, "merge-base", "--is-ancestor", ancestor, s["head_oid"], codes=(0, 1)
            )
            require(rc == 0, "candidate_missing_input")
        tree = text_git(s["path"], "rev-parse", "HEAD^{tree}")
        config = hashlib.sha256(
            git(s["path"], "config", "--null", "--list", "--show-origin")[0]
        ).hexdigest()
        _, _, base_environment = read_plan(plan)
        effective = process_environment(base_environment)
        # `run` withholds forge tokens from check processes, so the digest does too.
        for key in TOKEN_ENV:
            effective.pop(key, None)
        environment = digest(effective)
        evidence = {
            "validation_contract": 2,
            "environment_mode": "inherited" if base_environment is None else "explicit",
            "inputs": inputs,
            "candidate_oid": s["head_oid"],
            "candidate_tree_oid": sha(tree),
            "config_digest": config,
            "plan_digest": hashlib.sha256(regular_bytes(plan)).hexdigest(),
            "environment_digest": environment,
            "git_version": s["git_version"],
            "python_version": sys.version.split()[0],
            "python_executable": sys.executable,
        }
        return evidence

    def validate(self, run_id, owner, plan_path):
        plan = canonical(str(plan_path))
        plan_bytes, checks, check_environment = read_plan(plan)
        with self.locked(run_id, owner) as m:
            require(
                m["operation"].get("status") != "intent",
                "pending_operation_requires_reconciliation",
            )
            before = self.fingerprint(m, plan)
            require(
                before["plan_digest"] == hashlib.sha256(plan_bytes).hexdigest(),
                "check_plan_changed",
            )
            self.begin(
                m, "validate", candidate_oid=before["candidate_oid"], input_digest=digest(before)
            )
            results = [{"id": c["id"], "status": "not_run"} for c in checks]
            status = "passed"
            for i, check in enumerate(checks):
                try:
                    require(self.fingerprint(m, plan) == before, "validation_inputs_changed")
                    raw, rc = run(
                        check["argv"],
                        m["workspace"]["path"],
                        timeout=check["timeout_seconds"],
                        limit=65536,
                        allowed_codes=tuple(range(256)),
                        return_status=True,
                        environment=check_environment,
                    )
                    results[i] = {
                        "id": check["id"],
                        "status": "passed" if rc == 0 else "failed",
                        "exit_code": rc,
                        "stdout_sha256": hashlib.sha256(raw).hexdigest(),
                    }
                    require(self.fingerprint(m, plan) == before, "validation_inputs_changed")
                    if rc != 0:
                        status = "failed"
                        break
                except (GuardError, OSError) as exc:
                    results[i] = {
                        "id": check["id"],
                        "status": "failed",
                        "reason": exc.code
                        if isinstance(exc, GuardError)
                        else "check_environment_error",
                    }
                    status = "failed"
                    break
            m["validation"] = {
                "status": status,
                "input_digest": digest(before),
                "evidence": before,
                "plan_path": str(plan),
                "checks": results,
                "completed_at": utcnow().isoformat(),
            }
            self.finish(m, "validated" if status == "passed" else "retained", status="observed")
            return {
                "status": "ok" if status == "passed" else "validation_failed",
                "effect": "checks_and_manifest",
                "manifest": m,
            }

    def handover(self, run_id, owner):
        with (
            self.locked(run_id, owner) as m,
            lock(self.common, "target:" + self.load(run_id, owner)["target_ref"]),
        ):
            require(
                m["validation"].get("status") == "passed"
                and m["operation"].get("status") != "intent",
                "validation_required",
            )
            evidence = self.fingerprint(m, Path(m["validation"]["plan_path"]))
            require(digest(evidence) == m["validation"]["input_digest"], "validation_stale")
            return {
                "status": "ok",
                "effect": "none",
                "state": "validated",
                "publication_status": m["publication"]["status"],
                "run_id": run_id,
                "candidate_branch_ref": m["workspace"]["branch_ref"],
                "evidence": evidence,
                "next_action": (
                    "Use the change-request workflow with current remote/source/target checks; "
                    "no publication performed."
                ),
            }

    def observation(self, m, observed):
        pending = m["operation"]["status"] == "intent"
        stale = False
        if m["validation"]["status"] == "passed":
            try:
                stale = (
                    digest(self.fingerprint(m, Path(m["validation"]["plan_path"])))
                    != m["validation"]["input_digest"]
                )
            except (GuardError, OSError, KeyError):
                stale = True
        if pending:
            status, state, action = (
                "blocked",
                "retained",
                "Inspect pending intent and reconcile; do not replay.",
            )
        elif not observed["supported"]:
            status, state, action = (
                "blocked",
                "retained",
                "Unsupported layout; preserve work and inspect.",
            )
        elif observed["conflicts"]:
            status, state, action = (
                "conflict",
                "conflicted",
                "Resolve the recorded operation; preserve index stages.",
            )
        elif observed["operations"]:
            owned_merge = (
                observed["operations"] == ["MERGE_HEAD"]
                and m["operation"]["kind"] == "merge"
                and m["operation"]["status"] in ("conflict", "needs_commit")
                and observed["head_oid"] == m["operation"].get("pre_oid")
                and text_git(observed["path"], "rev-parse", "--verify", "MERGE_HEAD")
                == m["operation"].get("incoming_oid")
            )
            status, state, action = (
                ("needs_commit", "working", "Review staged changes and use finish-merge.")
                if owned_merge
                else ("blocked", "retained", "Unexpected operation; inspect before acting.")
            )
        elif stale:
            status, state, action = (
                "stale",
                "retained",
                "Inputs changed; rebuild or revalidate the intended candidate.",
            )
        elif observed["dirty"] or observed["ignored_paths"]:
            status, state, action = (
                "dirty",
                "working",
                "Preserve and review local changes before the next mutation.",
            )
        elif (
            m["role"] == "candidate"
            and git(
                self.repo,
                "merge-base",
                "--is-ancestor",
                m["inputs"]["source_oid"],
                observed["head_oid"],
                codes=(0, 1),
            )[1]
        ):
            status, state, action = (
                "needs_merge",
                "ready",
                "Use sync with the recorded source OID and expected current HEAD after review.",
            )
        elif m["state"] == "retained" or (
            m["operation"]["kind"] == "merge"
            and m["operation"]["status"] in ("conflict", "needs_commit", "operation_error")
        ):
            status, state, action = (
                "retained",
                "retained",
                "Review the failed or externally changed operation before proceeding.",
            )
        else:
            status = "ok"
            state = (
                "validated"
                if m["validation"]["status"] == "passed"
                else ("candidate" if m["role"] == "candidate" else "ready")
            )
            action = "Run candidate checks or continue the owned task."
        return {
            "status": status,
            "effect": "none",
            "state": state,
            "pending_intent": pending,
            "validation_stale": stale,
            "manifest": m,
            "observed": observed,
            "next_action": action,
        }

    def resume(self, run_id, owner):
        with self.locked(run_id, owner) as m:
            if m["operation"]["kind"] == "remove":
                classified = self.removal_observation(m)
                if classified is not None:
                    return classified
            try:
                observed = self.observe_owned(m)
            except (GuardError, OSError) as exc:
                return {
                    "status": "blocked",
                    "effect": "none",
                    "state": "retained",
                    "reason": exc.code if isinstance(exc, GuardError) else "workspace_missing",
                    "manifest": m,
                }
            return self.observation(m, observed)

    def reconcile(self, run_id, owner, expected_generation):
        """Record a provable pending outcome; never replay the Git command."""
        with self.locked(run_id, owner) as m:
            require(
                type(expected_generation) is int and m["generation"] == expected_generation,
                "manifest_generation_changed",
            )
            require(m["operation"].get("status") == "intent", "no_pending_intent")
            op = m["operation"]
            kind = op.get("kind")
            if kind == "remove":
                return self.reconcile_removal(m)
            if kind == "create":
                path = canonical(m["workspace"]["path"])
                observed = inspect(path)
                require(
                    observed["repository_id"] == self.repoid
                    and observed["branch_ref"] == m["workspace"]["branch_ref"]
                    and observed["head_oid"] == m["base_oid"],
                    "creation_not_proven",
                )
                require(
                    any(
                        x.get("worktree") == str(path)
                        and x.get("branch") == m["workspace"]["branch_ref"]
                        for x in observed["worktrees"]
                    ),
                    "creation_not_proven",
                )
                clean(observed)
                info = path.stat()
                m["workspace"]["identity"] = [info.st_dev, info.st_ino]
                self.finish(m, "ready", "reconciled")
            else:
                observed = self.observe_owned(m)
                if kind == "checkpoint":
                    clean(observed)
                    require(
                        observed["head_oid"] == op["pre_oid"]
                        and text_git(self.repo, "rev-parse", "--verify", op["recovery_ref"])
                        == op["pre_oid"],
                        "checkpoint_not_proven",
                    )
                    entry = {"ref": op["recovery_ref"], "oid": op["pre_oid"]}
                    if entry not in m["recovery_refs"]:
                        m["recovery_refs"].append(entry)
                    self.finish(m, "ready", "reconciled")
                elif kind in ("merge", "commit_merge"):
                    if observed["operations"] == ["MERGE_HEAD"]:
                        require(
                            observed["head_oid"] == op["pre_oid"]
                            and text_git(observed["path"], "rev-parse", "--verify", "MERGE_HEAD")
                            == op["incoming_oid"],
                            "merge_not_proven",
                        )
                        m["operation"]["kind"] = "merge"
                        self.finish(
                            m,
                            "conflicted"
                            if observed["conflicts"]
                            else ("candidate" if m["role"] == "candidate" else "working"),
                            "conflict" if observed["conflicts"] else "needs_commit",
                        )
                    else:
                        clean(observed)
                        if observed["head_oid"] == op["pre_oid"]:
                            self.finish(m, "retained", "reconciled_no_commit")
                        else:
                            parents = text_git(
                                observed["path"], "show", "-s", "--format=%P", observed["head_oid"]
                            ).split()
                            require(
                                parents == [op["pre_oid"], op["incoming_oid"]], "commit_not_proven"
                            )
                            self.finish(
                                m,
                                "candidate" if m["role"] == "candidate" else "ready",
                                "reconciled",
                                candidate_oid=observed["head_oid"],
                            )
                elif kind == "validate":
                    m["validation"] = {
                        "status": "not_run",
                        "reason": "interrupted_checks_not_certified",
                    }
                    self.finish(m, "retained", "reconciled")
                else:
                    raise GuardError("unsupported_pending_operation")
            return {**self.observation(m, observed), "effect": "manifest_reconciliation_only"}

    def cleanup(self, run_id, owner):
        result = self.resume(run_id, owner)
        reasons = [
            "external_resources_and_retention_require_owner_review",
            "automatic_removal_not_supported",
        ]
        s = result.get("observed")
        if s:
            if s["dirty"]:
                reasons.append("dirty_worktree")
            if s["ignored_paths"]:
                reasons.append("ignored_data_present")
            if s["operations"] or s["conflicts"]:
                reasons.append("operation_in_progress")
            m = result["manifest"]
            _, rc = git(
                self.repo,
                "merge-base",
                "--is-ancestor",
                s["head_oid"],
                resolve_ref(self.repo, m["target_ref"]),
                codes=(0, 1),
            )
            if rc:
                reasons.append("target_ancestry_not_proven")
        elif result.get("state") == "removed":
            reasons.append("workspace_removed")
        else:
            reasons.append("workspace_identity_unverified")
        # The observation's own named cause (removal_partial, workspace_missing, ...).
        for item in [*result.get("reasons", []), result.get("reason")]:
            if item and item not in reasons:
                reasons.append(item)
        return {
            "status": "retained",
            "state": "retained",
            "effect": "none",
            "reasons": reasons,
            "observation": result,
        }

    def registration(self, path):
        return [w for w in worktree_list(self.repo) if w.get("worktree") == str(path)]

    def removal_absent(self, m):
        """Directory and registration are both gone; None when only one is gone."""
        path = Path(m["workspace"]["path"])
        directory = path.exists() or path.is_symlink()
        registered = bool(self.registration(path))
        if not directory and not registered:
            return True
        return False if directory and registered else None

    def removal_observation(self, m):
        """Classify a recorded removal from Git state and journal; never replay it."""
        pending = m["operation"]["status"] == "intent"
        if not pending and m["state"] != "removed":
            return None
        absent = self.removal_absent(m)
        if absent:
            return {
                "status": "blocked" if pending else "ok",
                "effect": "none",
                "state": "removed",
                "pending_intent": pending,
                "manifest": m,
                "next_action": (
                    "Removal is proven; run reconcile to record it. Do not rerun Git."
                    if pending
                    else "Tree removed; branch and recovery refs need separate scope."
                ),
            }
        if absent is None or m["state"] == "removed":
            return {
                "status": "retained",
                "effect": "none",
                "state": "retained",
                "pending_intent": pending,
                "reasons": ["removal_partial" if absent is None else "workspace_reappeared"],
                "manifest": m,
                "next_action": "Removal not proven; preserve remaining data and diagnose manually.",
            }
        return None

    def removal_blockers(self, m, expected_head):
        path = Path(m["workspace"]["path"])
        try:
            s = self.observe_owned(m)
        except FileNotFoundError:
            return ["workspace_missing"], None
        except (GuardError, OSError) as exc:
            return [exc.code if isinstance(exc, GuardError) else "workspace_unreadable"], None
        reasons = []
        try:
            rows = s["worktrees"]
            main = Path(rows[0]["worktree"])
            git_dir = Path(text_git(path, "rev-parse", "--path-format=absolute", "--git-dir"))
            if main == path or git_dir == self.common:
                reasons.append("main_worktree")
            if self.repo == path:
                reasons.append("repo_is_removal_target")
            row = [w for w in rows if w.get("worktree") == str(path)]
            if len(row) != 1:
                reasons.append("registration_changed")
            elif "locked" in row[0]:
                reasons.append("worktree_locked")
            elif "prunable" in row[0]:
                reasons.append("registration_prunable")
            if not s["supported"]:
                reasons.append("unsupported_repository")
                if {"submodules", "submodule_worktree"} & set(s["unsupported"]):
                    reasons.append("nested_repository_or_submodule")
            if s["head_oid"] != expected_head:
                reasons.append("head_changed")
            if s["operations"] or s["conflicts"]:
                reasons.append("operation_in_progress")
            raw = git(
                path,
                "status",
                "--porcelain=v1",
                "-z",
                "--untracked-files=all",
                "--ignored=matching",
                "--ignore-submodules=none",
            )[0]
            reasons.extend(sorted(status_classes(raw)))
            # Git deletes per-worktree refs with the tree's admin directory; commits only they
            # reach would become unreachable.
            if git(
                path,
                "for-each-ref",
                "--count=1",
                "--format=%(refname)",
                "refs/worktree/",
                "refs/bisect/",
                "refs/rewritten/",
            )[0].strip():
                reasons.append("per_worktree_refs_present")
            if nested_repositories(path) and "nested_repository_or_submodule" not in reasons:
                reasons.append("nested_repository_or_submodule")
        except (GuardError, OSError, IndexError, KeyError) as exc:
            reasons.extend(
                ["state_unprovable", exc.code if isinstance(exc, GuardError) else "inspect_failed"]
            )
        return reasons, s

    def removal_refused(self, reasons, m=None, observed=None):
        return {
            "status": "retained",
            "effect": "none",
            "state": "retained",
            "reasons": reasons,
            "manifest": m,
            "observed": observed,
            "next_action": "Nothing removed. Preserve the tree and resolve each reason first.",
        }

    def removal_uncertain(self, reasons, m, effect="unknown", action=None):
        """A refusal after `begin()`: the journal moved and Git may have changed the tree."""
        return {
            "status": "retained",
            "effect": effect,
            "state": "retained",
            "reasons": reasons,
            "manifest": m,
            "observed": None,
            "next_action": action
            or (
                "Removal not proven and part of the tree may be gone. Do not rerun Git: run "
                "resume, then reconcile when the journal holds intent; preserve what remains "
                "and diagnose manually."
            ),
        }

    def remove(self, run_id, owner, expected_head):
        """Owner-led normal worktree removal; never forces, prunes or deletes refs."""
        token(run_id)
        token(owner)
        sha(expected_head)
        with ExitStack() as stack:
            try:
                stack.enter_context(lock(self.common, "registration"))
                m = stack.enter_context(self.locked(run_id, owner))
            except FileNotFoundError:
                return self.removal_refused(["manifest_missing"])
            except (GuardError, OSError) as exc:
                code = exc.code if isinstance(exc, GuardError) else "manifest_unreadable"
                return self.removal_refused([code])
            if m["operation"]["kind"] == "remove" and (
                m["state"] == "removed" or m["operation"]["status"] == "intent"
            ):
                classified = self.removal_observation(m)
                if classified is not None and classified["status"] == "ok":
                    return {**classified, "reused": True}
                reasons = [] if classified is None else classified.get("reasons", [])
                if m["operation"]["status"] == "intent":
                    reasons.append("pending_operation_requires_reconciliation")
                return self.removal_refused(reasons, m)
            if m["operation"]["status"] == "intent":
                return self.removal_refused(["pending_operation_requires_reconciliation"], m)
            reasons, observed = self.removal_blockers(m, expected_head)
            if reasons:
                return self.removal_refused(reasons, m, observed)
            path = m["workspace"]["path"]
            main = observed["worktrees"][0]["worktree"]
            try:
                self.begin(m, "remove", pre_oid=expected_head, path=path)
            except (GuardError, OSError) as exc:
                # Git has not run; the journal may or may not hold the intent.
                failure = exc.code if isinstance(exc, GuardError) else "manifest_write_failed"
                return self.removal_refused(["removal_not_started", failure], m, observed)
            return self.removal_after_begin(m, main, path)

    def removal_after_begin(self, m, main, path):
        """Run Git once and classify by what is left; every failure is a structured refusal."""
        failure = None
        try:
            # Any exit code is classified from the result, never from the code alone.
            _, code = git(main, "worktree", "remove", path, codes=tuple(range(256)))
        except (GuardError, OSError) as exc:
            code, failure = None, exc.code if isinstance(exc, GuardError) else "git_unavailable"
        try:
            absent = self.removal_absent(m)
        except (GuardError, OSError) as exc:
            absent = "unknown"
            failure = failure or (exc.code if isinstance(exc, GuardError) else "inspect_failed")
        detail = ([] if code in (0, None) else [f"git_exit_{code}"]) + (
            [failure] if failure else []
        )
        if absent is True:
            try:
                self.finish(m, "removed", outcome="removed")
            except (GuardError, OSError) as exc:
                reason = exc.code if isinstance(exc, GuardError) else "manifest_write_failed"
                return self.removal_uncertain(
                    ["removal_not_journalled", reason, *detail],
                    m,
                    effect="local_worktree_removed",
                    action=(
                        "Tree removed and unregistered, but the journal still holds intent. Do "
                        "not rerun Git: run resume, then reconcile to record the removal."
                    ),
                )
            try:
                branch_oid = text_git(
                    self.repo, "rev-parse", "--verify", m["workspace"]["branch_ref"]
                )
            except (GuardError, OSError):
                branch_oid = None
            return {
                "status": "ok",
                "effect": "local_worktree_removed",
                "state": "removed",
                "reused": False,
                "branch_ref": m["workspace"]["branch_ref"],
                "branch_oid": branch_oid,
                "recovery_refs": m["recovery_refs"],
                "manifest": m,
                "next_action": "Tree removed; branch and recovery refs need separate scope.",
            }
        if absent is False and code == 128 and failure is None:
            # Git refused while the tree is still present and registered: record it.
            try:
                self.finish(m, "retained", "operation_error", outcome="retained")
            except (GuardError, OSError) as exc:
                detail.append(exc.code if isinstance(exc, GuardError) else "manifest_write_failed")
            return self.removal_uncertain(
                ["git_refused_removal", *detail],
                m,
                action=(
                    "Git refused the removal after the journal recorded it; the tree and its "
                    "registration remain. Resolve the cause; preserve the tree; never force."
                ),
            )
        # Partial, unknown or failed: leave the intent for resume/reconcile to classify.
        reasons = ["removal_partial" if absent is None else "removal_not_proven", *detail]
        return self.removal_uncertain(reasons, m)

    def reconcile_removal(self, m):
        """Record a provable removal, or an untouched tree; partial state stays pending."""
        op = m["operation"]
        absent = self.removal_absent(m)
        if absent:
            self.finish(m, "removed", "reconciled", outcome="removed")
            return {**self.removal_observation(m), "effect": "manifest_reconciliation_only"}
        require(absent is False, "removal_not_proven")
        observed = self.observe_owned(m)
        clean(observed)
        require(observed["head_oid"] == op.get("pre_oid"), "removal_not_proven")
        self.finish(m, "retained", "reconciled_no_removal", outcome="retained")
        return {**self.observation(m, observed), "effect": "manifest_reconciliation_only"}


def cli():
    require(
        sys.version_info >= (3, 12) and sys.platform.startswith("linux"), "linux_python312_required"
    )
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    for name in (
        "inspect",
        "preflight",
        "create",
        "checkpoint",
        "sync",
        "finish-merge",
        "prepare-candidate",
        "validate",
        "handover",
        "resume",
        "reconcile",
        "cleanup",
        "remove",
    ):
        q = sub.add_parser(name)
        q.add_argument("--repo", required=True)
        if name in ("inspect", "preflight"):
            if name == "preflight":
                q.add_argument("--source-oid", required=True)
                q.add_argument("--target-oid", required=True)
            continue
        q.add_argument("--state-dir", required=True)
        q.add_argument("--run-id", required=True)
        q.add_argument("--owner", required=True)
        if name in ("create", "prepare-candidate"):
            q.add_argument("--task-id", required=True)
            q.add_argument("--branch", required=True)
            q.add_argument("--target-ref", required=True)
            q.add_argument("--base-oid" if name == "create" else "--source-ref", required=True)
        if name == "sync":
            q.add_argument("--target-oid", required=True)
        if name in ("sync", "remove"):
            q.add_argument("--expected-head", required=True)
        if name == "finish-merge":
            q.add_argument("--message", required=True)
        if name == "validate":
            q.add_argument("--checks", required=True)
        if name == "reconcile":
            q.add_argument("--expected-generation", type=int, required=True)
    a = p.parse_args()
    if a.command == "inspect":
        return {"status": "ok", "effect": "none", "observed": inspect(a.repo)}
    if a.command == "preflight":
        return preflight(a.repo, a.source_oid, a.target_oid)
    store = Store(a.repo, a.state_dir)
    if a.command == "create":
        return store.create(a.run_id, a.owner, a.task_id, a.branch, None, a.base_oid, a.target_ref)
    if a.command == "prepare-candidate":
        return store.candidate(
            a.run_id, a.owner, a.task_id, a.branch, None, a.source_ref, a.target_ref
        )
    if a.command == "sync":
        return store.sync(a.run_id, a.owner, a.target_oid, a.expected_head)
    if a.command == "finish-merge":
        return store.finish_merge(a.run_id, a.owner, a.message)
    if a.command == "validate":
        return store.validate(a.run_id, a.owner, a.checks)
    if a.command == "reconcile":
        return store.reconcile(a.run_id, a.owner, a.expected_generation)
    if a.command == "remove":
        return store.remove(a.run_id, a.owner, a.expected_head)
    return getattr(store, a.command)(a.run_id, a.owner)


if __name__ == "__main__":
    try:
        result = cli()
        print(json.dumps(result, ensure_ascii=True))
        sys.exit(0 if result["status"] in ("ok", "needs_commit") else 2)
    except (GuardError, OSError, KeyError, TypeError, ValueError, RecursionError) as exc:
        print(
            json.dumps(
                {
                    "status": "blocked",
                    "reason": exc.code
                    if isinstance(exc, GuardError)
                    else "invalid_input_or_environment",
                    "effect": "inspect_manifest_and_git_before_retry",
                    "recovery": "Preserve files and any pending intent; no automatic rollback.",
                }
            )
        )
        sys.exit(2)
