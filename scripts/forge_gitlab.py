#!/usr/bin/env python3
"""GitLab adapter for the bounded read helper."""

from __future__ import annotations

import re

from core import (
    branch,
    clean_string,
    integer,
    optional_sha,
    optional_timestamp,
    require,
    sha,
)
from reader import diff_line, diff_path, target

# GitLab's username shape (Gitlab::PathRegex): first character [A-Za-z0-9_.], then
# [A-Za-z0-9_.-], at most 255 characters, no trailing "." and no ".git"/".atom" ending.
USERNAME = re.compile(r"[A-Za-z0-9_]|[A-Za-z0-9_.][A-Za-z0-9_.-]{0,253}[A-Za-z0-9_-]")
STATUS = {
    **dict.fromkeys(
        (
            "created",
            "waiting_for_resource",
            "waiting_for_callback",
            "preparing",
            "pending",
            "running",
            "scheduled",
            "canceling",
        ),
        "pending",
    ),
    "success": "passed",
    "failed": "failed",
    "canceled": "cancelled",
    "skipped": "skipped",
    "manual": "manual",
}
STATE = {"opened": "open", "locked": "open", "closed": "closed", "merged": "merged"}
ROLES = ((50, "owner"), (40, "maintainer"), (30, "write"), (20, "triage"), (5, "read"))


def read_project(api, pid):
    expected = target(api.policy, api.host, pid)
    p = api.get(f"projects/{pid}")
    require(
        type(p) is dict
        and integer(p.get("id")) == pid
        and p.get("path_with_namespace") == expected["project_path"],
        "project_mismatch",
    )
    return p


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


def access(api, project, uid):
    """(role, native fields); reported evidence, not authorization."""
    level = access_level(project.get("permissions"))
    if level is None:
        # `permissions` omits access through a project shared with a group; the members API
        # includes inherited and invited members. A 404 is no membership (an instance admin who
        # is not a member also reads null).
        member = api.get_or_none(f"projects/{project['id']}/members/all/{uid}")
        level = member_access_level(member, uid)
    if level is None:
        role = "unknown"
    else:
        role = next((name for floor, name in ROLES if level >= floor), "none")
    return role, {"access_level": level}


def web_url(project):
    value = project.get("web_url")
    return value if type(value) is str else None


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


def threads(api, pid, iid):
    """One entry per resolvable discussion."""
    result = []
    for d in api.pages(f"projects/{pid}/merge_requests/{iid}/discussions"):
        require(type(d.get("notes")) is list, "invalid_discussion")
        resolvable = []
        for n in d["notes"]:
            require(
                type(n) is dict
                and type(n.get("resolvable")) is bool
                and type(n.get("system")) is bool,
                "invalid_discussion_note",
            )
            if n["resolvable"]:
                require(type(n.get("resolved")) is bool, "invalid_resolution")
                resolvable.append((integer(n.get("id")), n["resolved"], note_author(n)))
        if resolvable:
            result.append(
                {
                    "thread_id": d["id"],
                    "comment_id": resolvable[0][0],
                    "resolved": all(resolved for _, resolved, _ in resolvable),
                    "author": resolvable[0][2],
                }
            )
    return result


def check(item, kind, sha_value):
    require(type(item.get("allow_failure")) is bool, f"invalid_{kind}")
    for key in ("name", "status"):
        clean_string(item.get(key))
    return {
        "id": item["id"],
        "name": item["name"],
        "kind": kind,
        "status": STATUS.get(item["status"], "unknown"),
        "raw_status": item["status"],
        "required": None,
        "allow_failure": item["allow_failure"],
        "sha": sha_value,
    }


def pipeline_evidence(api, head_pipeline):
    """(pipeline, checks, downstreams) of the merge request's head pipeline."""
    if head_pipeline is None:
        return None, [], []
    require(type(head_pipeline) is dict, "invalid_pipeline")
    ppid = integer(head_pipeline.get("project_id"))
    piid = integer(head_pipeline.get("id"))
    read_project(api, ppid)  # A fork pipeline belongs to its own project.
    raw = api.get(f"projects/{ppid}/pipelines/{piid}")
    require(
        type(raw) is dict
        and integer(raw.get("id")) == piid
        and integer(raw.get("project_id")) == ppid,
        "pipeline_mismatch",
    )
    head = sha(raw.get("sha"))
    for key in ("ref", "source", "status"):
        clean_string(raw.get(key))
    pipeline = {
        k: raw.get(k)
        for k in ("id", "project_id", "sha", "ref", "source", "status", "created_at", "updated_at")
    }
    checks = []
    downstreams = []
    for j in api.pages(f"projects/{ppid}/pipelines/{piid}/jobs"):
        require(
            type(j.get("pipeline")) is dict and integer(j["pipeline"].get("id")) == piid,
            "job_mismatch",
        )
        clean_string(j.get("stage"))
        checks.append(check(j, "job", head))
    for b in api.pages(f"projects/{ppid}/pipelines/{piid}/bridges"):
        checks.append(check(b, "bridge", head))
        downstream = b.get("downstream_pipeline")
        if downstream is not None:
            require(type(downstream) is dict, "invalid_downstream")
            integer(downstream.get("id"))
            integer(downstream.get("project_id"))
            downstreams.append(
                {
                    "bridge_id": b["id"],
                    **{k: downstream.get(k) for k in ("id", "project_id", "sha", "ref", "status")},
                }
            )
    return pipeline, checks, downstreams


def change_state(api, pid, iid):
    # GitLab answers anonymous reads of public projects with members-only data left out.
    user = api.get("user")
    require(type(user) is dict, "invalid_identity")
    integer(user.get("id"))
    project = read_project(api, pid)
    m = api.get(f"projects/{pid}/merge_requests/{iid}")
    require(
        type(m) is dict
        and integer(m.get("iid")) == iid
        and integer(m.get("target_project_id")) == pid,
        "change_mismatch",
    )
    source = m.get("source_project_id")
    if source is not None:
        integer(source)
    sha(m.get("sha"))
    branch(m.get("source_branch"))
    branch(m.get("target_branch"))
    source_allowed = any(
        t["host"] == api.host and t["project_id"] == source for t in api.policy["targets"]
    )
    if source_allowed and source != pid:
        read_project(api, source)
    require(
        m.get("state") in STATE
        and type(m.get("draft")) is bool
        and type(m.get("detailed_merge_status")) is str
        and type(m.get("squash")) is bool
        and type(m.get("squash_on_merge")) is bool,
        "invalid_change_state",
    )
    refs = m.get("diff_refs")
    require(refs is None or type(refs) is dict, "invalid_diff_refs")
    if refs is not None:
        refs = {k: sha(refs.get(k)) for k in ("base_sha", "start_sha", "head_sha")}
    result = {
        "project_path": project["path_with_namespace"],
        "source_project_id": source,
        "source_project_verified": source_allowed,
        "source_branch": m["source_branch"],
        "target_branch": m["target_branch"],
        "head_sha": m["sha"],
        "target_sha": None if refs is None else refs["start_sha"],
        "state": STATE[m["state"]],
        "draft": m["draft"],
        "merge_commit_sha": optional_sha(m.get("merge_commit_sha")),
        "squash_commit_sha": optional_sha(m.get("squash_commit_sha")),
        "merged_at": optional_timestamp(m.get("merged_at")),
        "closed_at": optional_timestamp(m.get("closed_at")),
    }
    result["threads"] = threads(api, pid, iid)
    pipeline, checks, downstreams = pipeline_evidence(api, m.get("head_pipeline"))
    latest = api.get(f"projects/{pid}/merge_requests/{iid}")
    require(type(latest) is dict, "invalid_change")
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
        "should_remove_source_branch",
        "force_remove_source_branch",
        "squash",
        "squash_on_merge",
        "merge_commit_sha",
        "squash_commit_sha",
        "merged_at",
        "closed_at",
    ):
        require(latest.get(k) == m.get(k), "change_changed_during_read")
    # GitLab computes mergeability lazily, so the read itself can move it: report the latest.
    require(type(latest.get("detailed_merge_status")) is str, "invalid_change_state")
    result.update(
        checks=checks,
        required_missing=None,
        warnings=[
            "Approval rules, branch protection, pipeline provenance and required-job policy "
            "need separate verification.",
            "No checks, or only skipped or manual checks, is not a passing result.",
        ],
        native={
            "detailed_merge_status": latest["detailed_merge_status"],
            "squash": m["squash"],
            "squash_on_merge": m["squash_on_merge"],
            "diff_refs": refs,
            "pipeline": pipeline,
            "downstream_pipelines": downstreams,
        },
    )
    return result


def inline_position(data):
    """Single-line text comment position from a complete GitLab diff record and exact refs."""
    refs, diff, side = data["refs"], data["diff"], data["side"]
    require(type(refs) is dict and type(diff) is dict, "invalid_diff")
    for k in ("base_sha", "start_sha", "head_sha"):
        sha(refs.get(k))
    require(refs["head_sha"] == sha(data["expected_head"]), "outdated_diff")
    require(
        not any(diff.get(k) for k in ("collapsed", "too_large", "binary", "overflow")),
        "incomplete_diff",
    )
    for k in ("old_path", "new_path"):
        diff_path(diff.get(k))
    found, _, _ = diff_line(diff.get("diff"), side, data["line"])
    return {
        "position_type": "text",
        **{k: refs[k] for k in ("base_sha", "start_sha", "head_sha")},
        "old_path": diff["old_path"],
        "new_path": diff["new_path"],
        **found,
    }
