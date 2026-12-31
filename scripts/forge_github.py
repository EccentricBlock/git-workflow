#!/usr/bin/env python3
"""GitHub adapter (github.com and GitHub Enterprise Server) for the bounded read helper."""

from __future__ import annotations

import re
from urllib.parse import quote

from core import (
    GuardError,
    branch,
    clean_string,
    integer,
    optional_sha,
    optional_timestamp,
    require,
    sha,
)
from reader import diff_line, diff_path, target

# Users, managed users (with "_") and apps ("name[bot]").
USERNAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}(\[bot\])?")
CONCLUSION = {
    "success": "passed",
    "failure": "failed",
    "timed_out": "failed",
    "startup_failure": "failed",
    "cancelled": "cancelled",
    "skipped": "skipped",
    "neutral": "neutral",
    "action_required": "manual",
}
RUN_PENDING = ("queued", "in_progress", "waiting", "requested", "pending")
STATUS = {"success": "passed", "failure": "failed", "error": "failed", "pending": "pending"}
ROLES = (
    ("admin", "owner"),
    ("maintain", "maintainer"),
    ("push", "write"),
    ("triage", "triage"),
    ("pull", "read"),
)
THREADS = """query($owner:String!,$name:String!,$number:Int!,$cursor:String){
  repository(owner:$owner,name:$name){
    databaseId
    pullRequest(number:$number){
      headRefOid reviewDecision mergeStateStatus isInMergeQueue isMergeQueueEnabled
      reviewThreads(first:100,after:$cursor){
        pageInfo{hasNextPage endCursor}
        nodes{id isResolved comments(first:1){nodes{databaseId author{__typename login}}}}
      }
    }
  }
}"""


def read_project(api, pid):
    expected = target(api.policy, api.host, pid)
    p = api.get(f"repos/{expected['project_path']}")
    require(
        type(p) is dict
        and integer(p.get("id")) == pid
        and p.get("full_name") == expected["project_path"],
        "project_mismatch",
    )
    return p


def access(api, project, uid):
    """(role, native fields); reported evidence, not authorization."""
    permissions = project.get("permissions")
    require(permissions is None or type(permissions) is dict, "invalid_permissions")
    if permissions is None:
        return "unknown", {"permissions": None}
    require(all(type(v) is bool for v in permissions.values()), "invalid_permissions")
    role = next((name for key, name in ROLES if permissions.get(key)), "none")
    return role, {"permissions": {key: permissions.get(key, False) for key, _ in ROLES}}


def web_url(project):
    value = project.get("html_url")
    return value if type(value) is str else None


def username(value):
    """`value` is a user object; GitHub reports null for a deleted account."""
    if value is None:
        return "ghost"
    login = value.get("login") if type(value) is dict else None
    # GraphQL names an app without the "[bot]" suffix that REST uses.
    if value.get("__typename") == "Bot" and type(login) is str and not login.endswith("[bot]"):
        login += "[bot]"
    require(type(login) is str and USERNAME.fullmatch(login), "invalid_note_author")
    return login


def thread_evidence(api, owner, name, pid, number, head):
    """Review threads plus the GraphQL-only merge fields. Resolution is not in REST."""
    threads, seen, cursor = [], set(), None
    for _ in range(api.policy["max_pages"]):
        strings = {"owner": owner, "name": name}
        if cursor is not None:
            strings["cursor"] = cursor
        repository = api.graphql(THREADS, strings, {"number": number}).get("repository")
        require(
            type(repository) is dict and repository.get("databaseId") == pid,
            "project_mismatch",
        )
        pull = repository.get("pullRequest")
        require(type(pull) is dict, "change_mismatch")
        require(pull.get("headRefOid") == head, "change_changed_during_read")
        connection = pull.get("reviewThreads")
        require(
            type(connection) is dict
            and type(connection.get("nodes")) is list
            and type(connection.get("pageInfo")) is dict,
            "invalid_page",
        )
        for node in connection["nodes"]:
            require(type(node) is dict and type(node.get("isResolved")) is bool, "invalid_thread")
            thread_id = clean_string(node.get("id"))
            require(thread_id not in seen, "pagination_changed_or_repeated")
            seen.add(thread_id)
            comments = (node.get("comments") or {}).get("nodes")
            require(type(comments) is list and comments, "invalid_thread")
            threads.append(
                {
                    "thread_id": thread_id,
                    "comment_id": integer(comments[0].get("databaseId")),
                    "resolved": node["isResolved"],
                    "author": username(comments[0].get("author")),
                }
            )
        require(len(threads) <= api.policy["max_items"], "item_limit")
        if connection["pageInfo"].get("hasNextPage") is False:
            return threads, {
                "review_decision": pull.get("reviewDecision"),
                "merge_state_status": pull.get("mergeStateStatus"),
                "in_merge_queue": pull.get("isInMergeQueue"),
                "merge_queue_enabled": pull.get("isMergeQueueEnabled"),
            }
        following = clean_string(connection["pageInfo"].get("endCursor"))
        require(following != cursor, "pagination_changed_or_repeated")
        cursor = following
    raise GuardError("page_limit")


def check_runs(api, repo, head):
    result = []
    for r in api.pages(f"repos/{repo}/commits/{head}/check-runs", key="check_runs"):
        require(sha(r.get("head_sha")) == head, "check_mismatch")
        clean_string(r.get("name"))
        state = clean_string(r.get("status"))
        if state == "completed":
            raw = clean_string(r.get("conclusion"))
            normalized = CONCLUSION.get(raw, "unknown")
        else:
            raw = state
            normalized = "pending" if state in RUN_PENDING else "unknown"
        app = r.get("app")
        result.append(
            {
                "id": r["id"],
                "name": r["name"],
                "kind": "check_run",
                "status": normalized,
                "raw_status": raw,
                "required": None,
                "allow_failure": None,
                "sha": head,
                "app_id": app.get("id") if type(app) is dict else None,
            }
        )
    return result


def commit_statuses(api, repo, head):
    # The aggregate `state` is "pending" when there are no statuses, so it is not reported.
    result = []
    for s in api.pages(f"repos/{repo}/commits/{head}/status", key="statuses"):
        clean_string(s.get("context"))
        raw = clean_string(s.get("state"))
        result.append(
            {
                "id": s["id"],
                "name": s["context"],
                "kind": "status",
                "status": STATUS.get(raw, "unknown"),
                "raw_status": raw,
                "required": None,
                "allow_failure": None,
                "sha": head,
                "app_id": None,
            }
        )
    return result


def plan_gated(answer):
    """GitHub's 403 for a feature the repository's plan does not include."""
    return str(answer.get("status")) == "403" and answer["message"].startswith("Upgrade to GitHub")


def required_checks(api, repo, ref):
    """({(context, app_id)}, complete, merge_queue) from rulesets and branch protection."""
    quoted = quote(ref, safe="")
    required, complete, queue = set(), True, None
    rules = api.pages(
        f"repos/{repo}/rules/branches/{quoted}",
        identity=None,
        missing_ok=True,
        unavailable=plan_gated,
    )
    if rules is None:  # Server without rulesets.
        complete = False
    else:
        queue = False
        for rule in rules:
            kind = clean_string(rule.get("type"))
            if kind == "merge_queue":
                queue = True
            elif kind == "workflows":
                complete = False  # Required workflows do not name their check runs.
            elif kind == "required_status_checks":
                parameters = rule.get("parameters")
                require(type(parameters) is dict, "invalid_rule")
                entries = parameters.get("required_status_checks")
                require(type(entries) is list, "invalid_rule")
                for entry in entries:
                    require(type(entry) is dict, "invalid_rule")
                    required.add((clean_string(entry.get("context")), entry.get("integration_id")))
    info = api.get_or_none(f"repos/{repo}/branches/{quoted}")
    if info is None:  # A finished pull request can outlive its base branch.
        return required, False, queue
    require(type(info) is dict, "invalid_branch_response")
    protection = info.get("protection")
    if type(protection) is not dict:
        return required, False, queue
    status_checks = protection.get("required_status_checks")
    if status_checks is not None:
        require(type(status_checks) is dict, "invalid_protection")
        if status_checks.get("enforcement_level") != "off":
            entries = status_checks.get("checks") or [
                {"context": context} for context in status_checks.get("contexts") or []
            ]
            for entry in entries:
                require(type(entry) is dict, "invalid_protection")
                required.add((clean_string(entry.get("context")), entry.get("app_id")))
    return required, complete, queue


def apply_required(checks, required, complete):
    """Mark each check required/not/unknown; return the required contexts with no check."""
    for c in checks:
        c["required"] = False if complete else None
    missing = set()
    for context, app_id in required:
        matched = False
        for c in checks:
            if c["name"] != context:
                continue
            # A requirement pinned to an app is satisfied only by that app's check run.
            if app_id in (None, -1) or c["app_id"] == app_id:
                c["required"] = matched = True
            elif c["kind"] == "status" and not c["required"]:
                c["required"] = None  # Possibly the required one; never call it optional.
        if not matched:
            missing.add(context)
    for c in checks:
        del c["app_id"]
    return sorted(missing) if complete or missing else None


def pull_fields(value):
    """Identity and lifecycle fields that must not move while evidence is collected."""
    head, base = value.get("head"), value.get("base")
    require(type(head) is dict and type(base) is dict, "invalid_change")
    source = head.get("repo")
    require(source is None or type(source) is dict, "invalid_change")
    require(
        value.get("state") in ("open", "closed")
        and type(value.get("draft")) is bool
        and type(value.get("merged")) is bool,
        "invalid_change_state",
    )
    return {
        "head_sha": sha(head.get("sha")),
        "head_ref": branch(head.get("ref")),
        "target_sha": sha(base.get("sha")),
        "target_ref": branch(base.get("ref")),
        "source_id": None if source is None else integer(source.get("id")),
        "state": "merged" if value["merged"] else value["state"],
        "draft": value["draft"],
        "merged_at": optional_timestamp(value.get("merged_at")),
        "closed_at": optional_timestamp(value.get("closed_at")),
        # Before the merge GitHub reports a throwaway test-merge commit here.
        "merge_commit_sha": optional_sha(value.get("merge_commit_sha"))
        if value["merged"]
        else None,
    }


def change_state(api, pid, number):
    project = read_project(api, pid)
    repo = project["full_name"]
    owner, name = repo.split("/")
    pull = api.get(f"repos/{repo}/pulls/{number}")
    require(
        type(pull) is dict
        and integer(pull.get("number")) == number
        and type(pull.get("base")) is dict
        and type(pull["base"].get("repo")) is dict
        and pull["base"]["repo"].get("id") == pid,
        "change_mismatch",
    )
    before = pull_fields(pull)
    head = before["head_sha"]
    source = before["source_id"]
    source_allowed = any(
        t["host"] == api.host and t["project_id"] == source for t in api.policy["targets"]
    )
    if source_allowed and source != pid:
        read_project(api, source)
    threads, graph = thread_evidence(api, owner, name, pid, number, head)
    reviews = []
    for r in api.pages(f"repos/{repo}/pulls/{number}/reviews"):
        reviews.append(
            {
                "id": r["id"],
                "state": clean_string(r.get("state")),
                "author": username(r.get("user")),
                "sha": optional_sha(r.get("commit_id")),
            }
        )
    checks = check_runs(api, repo, head) + commit_statuses(api, repo, head)
    required, complete, queue = required_checks(api, repo, before["target_ref"])
    queue = True if graph.pop("merge_queue_enabled") else queue
    missing = apply_required(checks, required, complete)
    runs = [
        {
            k: r.get(k)
            for k in ("id", "name", "event", "status", "conclusion", "head_sha", "run_attempt")
        }
        for r in api.pages(
            f"repos/{repo}/actions/runs", key="workflow_runs", query={"head_sha": head}
        )
    ]
    latest = api.get(f"repos/{repo}/pulls/{number}")
    require(type(latest) is dict, "invalid_change")
    require(pull_fields(latest) == before, "change_changed_during_read")
    mergeable = latest.get("mergeable")
    require(mergeable is None or type(mergeable) is bool, "invalid_change_state")
    return {
        "project_path": repo,
        "source_project_id": source,
        "source_project_verified": source_allowed,
        "source_branch": before["head_ref"],
        "target_branch": before["target_ref"],
        "head_sha": head,
        "target_sha": before["target_sha"],
        "state": before["state"],
        "draft": before["draft"],
        "merge_commit_sha": before["merge_commit_sha"],
        "squash_commit_sha": None,
        "merged_at": before["merged_at"],
        "closed_at": before["closed_at"],
        "threads": threads,
        "checks": checks,
        "required_missing": missing,
        "warnings": [
            "Approval rules, bypass actors, check provenance and merge-queue results need "
            "separate verification.",
            "No checks, or only skipped or neutral checks, is not a passing result.",
        ],
        "native": {
            "mergeable": mergeable,
            "mergeable_state": latest.get("mergeable_state"),
            "auto_merge": latest.get("auto_merge") is not None,
            "merge_queue_required": queue,
            "reviews": reviews,
            "workflow_runs": runs,
            **graph,
        },
    }


def inline_position(data):
    """Single-line review comment position from one complete `pulls/N/files` entry."""
    file, side = data["file"], data["side"]
    require(type(file) is dict, "invalid_diff")
    head = sha(data["head_sha"])
    require(head == sha(data["expected_head"]), "outdated_diff")
    path = diff_path(file.get("filename"))
    patch = file.get("patch")
    require(type(patch) is str, "incomplete_diff")  # Binary or too large for GitHub to send.
    _, added, removed = diff_line(patch, side, data["line"])
    require(added == file.get("additions") and removed == file.get("deletions"), "incomplete_diff")
    return {
        "commit_id": head,
        "path": path,
        "line": data["line"],
        "side": "LEFT" if side == "old" else "RIGHT",
    }
