#!/usr/bin/env python3
"""Forge-neutral read policy, bounded GET reader and offline checks. No remote writes."""

from __future__ import annotations

import re
import time
from urllib.parse import urlencode

from core import (
    MAX_INPUT,
    NEUTRAL_CWD,
    GuardError,
    branch,
    clean_string,
    host,
    integer,
    json_load,
    project_path,
    require,
    run,
    sha,
    timestamp,
    utcnow,
)

CLI = {"github": "gh", "gitlab": "glab"}
# Normalized check statuses; an unrecognized forge status is always "unknown", never "passed".
STATUSES = (
    "pending",
    "passed",
    "failed",
    "skipped",
    "cancelled",
    "neutral",
    "manual",
    "unknown",
)


def forge_name(value):
    require(type(value) is str and value in CLI, "invalid_forge")
    return value


def forge_path(forge, value):
    project_path(value)
    require(forge != "github" or value.count("/") == 1, "invalid_project_path")
    return value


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
    require(p["schema_version"] == 2 and type(p["schema_version"]) is int, "policy_version")
    require(type(p["targets"]) is list and p["targets"], "invalid_targets")
    forges = {}
    for t in p["targets"]:
        require(
            type(t) is dict and set(t) == {"forge", "host", "project_id", "project_path"},
            "invalid_target",
        )
        forge_name(t["forge"])
        require(":" not in host(t["host"]), "unsupported_host_port")
        integer(t["project_id"])
        forge_path(t["forge"], t["project_path"])
        require(forges.setdefault(t["host"], t["forge"]) == t["forge"], "forge_conflict")
    require(
        len({(t["host"], t["project_id"]) for t in p["targets"]}) == len(p["targets"]),
        "duplicate_target",
    )
    require(
        len({(t["host"], t["project_path"].casefold()) for t in p["targets"]}) == len(p["targets"]),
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


def not_found(forge, answer):
    """Whether a failed CLI response body is the forge's 404 answer."""
    if type(answer) is not dict or type(answer.get("message")) is not str:
        return False
    if forge == "github":
        return str(answer.get("status")) == "404"
    return re.match(r"404\b", answer["message"]) is not None


class Reader:
    """Explicit host plus fixed endpoints; never exposes a user-selected HTTP method."""

    def __init__(self, policy, hostname):
        self.policy = validate_policy(policy)
        self.host = host(hostname)
        forges = {t["forge"] for t in policy["targets"] if t["host"] == self.host}
        require(forges, "host_not_allowed")
        self.forge = forges.pop()
        self.cli = CLI[self.forge]
        self.deadline = time.monotonic() + policy["timeout_seconds"]

    def _api(self, arguments, allowed_codes=(0,)):
        remaining = self.deadline - time.monotonic()
        require(remaining > 0, "operation_timeout")
        return run(
            [self.cli, "api", "--hostname", self.host, *arguments],
            NEUTRAL_CWD,
            timeout=remaining,
            limit=self.policy["max_output_bytes"],
            allowed_codes=allowed_codes,
            return_status=True,
            forge_host=self.host,
        )

    def get(self, endpoint, query=None):
        if query:
            endpoint += "?" + urlencode(query)
        raw, _ = self._api(["--method", "GET", endpoint])
        return json_load(raw)

    def get_or_none(self, endpoint, query=None, unavailable=None):
        """GET one resource; None when the forge answers 404, or `unavailable` accepts it."""
        if query:
            endpoint += "?" + urlencode(query)
        raw, code = self._api(["--method", "GET", endpoint], allowed_codes=(0, 1))
        if code == 0:
            return json_load(raw)
        try:
            answer = json_load(raw)
        except GuardError:
            raise GuardError("command_failed") from None
        require(
            not_found(self.forge, answer) or (unavailable is not None and unavailable(answer)),
            "command_failed",
        )
        return None

    def graphql(self, query, strings, integers=()):
        """A fixed read-only query; values travel as GraphQL variables."""
        require(query.lstrip().startswith("query"), "read_query_required")
        arguments = ["graphql", "--method", "POST", "-f", "query=" + query]
        for key, value in strings.items():
            arguments += ["-f", f"{key}={value}"]
        for key, value in dict(integers).items():
            arguments += ["-F", f"{key}={integer(value)}"]
        raw, _ = self._api(arguments)
        answer = json_load(raw)
        require(
            type(answer) is dict and not answer.get("errors") and type(answer.get("data")) is dict,
            "graphql_error",
        )
        return answer["data"]

    def pages(
        self, endpoint, *, key=None, identity="id", query=None, missing_ok=False, unavailable=None
    ):
        """Every item of a paged list; `key` names the array inside an object response."""
        result = []
        seen = set()
        for page in range(1, self.policy["max_pages"] + 1):
            parameters = {**(query or {}), "per_page": 100, "page": page}
            if missing_ok and page == 1:
                items = self.get_or_none(endpoint, parameters, unavailable)
                if items is None:
                    return None
            else:
                items = self.get(endpoint, parameters)
            if key is not None:
                require(type(items) is dict, "invalid_page")
                items = items.get(key)
            require(type(items) is list and len(items) <= 100, "invalid_page")
            for item in items:
                require(type(item) is dict, "invalid_item")
                if identity is not None:
                    value = item.get(identity)
                    require(
                        (type(value) is int and value > 0) or (type(value) is str and bool(value)),
                        "invalid_item",
                    )
                    require(value not in seen, "pagination_changed_or_repeated")
                    seen.add(value)
                result.append(item)
            require(len(result) <= self.policy["max_items"], "item_limit")
            if len(items) < 100:
                return result
        raise GuardError("page_limit")


def fresh_pair(before, current, now=None, max_age=120):
    """Compare exact normalized identities, not permission or merge readiness."""
    require(type(before) is dict and type(current) is dict, "invalid_snapshot")
    for obj in (before, current):
        forge_name(obj.get("forge"))
        host(obj.get("host"))
        integer(obj.get("project_id"))
        integer(obj.get("change_number"))
        require("source_project_id" in obj, "invalid_snapshot")
        if obj["source_project_id"] is not None:  # A deleted source repository has none.
            integer(obj["source_project_id"])
        branch(obj.get("source_branch"))
        branch(obj.get("target_branch"))
        sha(obj.get("head_sha"))
        age = ((now or utcnow()) - timestamp(obj.get("read_at"))).total_seconds()
        require(0 <= age <= max_age, "stale_snapshot")
    for k in (
        "forge",
        "host",
        "project_id",
        "change_number",
        "source_project_id",
        "source_branch",
        "target_branch",
        "head_sha",
    ):
        require(before.get(k) == current.get(k), "snapshot_changed")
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


def reconcile_notes(forge, notes, marker, actor_id, desired_body):
    """Find the one owned comment carrying `marker`. GitLab notes and GitHub comments."""
    author_key = {"github": "user", "gitlab": "author"}[forge_name(forge)]
    integer(actor_id)
    clean_string(marker)
    require(
        type(notes) is list and type(desired_body) is str and marker in desired_body,
        "invalid_note_input",
    )
    matches = []
    for n in notes:
        require(
            type(n) is dict and type(n.get("body")) is str and type(n.get(author_key)) is dict,
            "invalid_note",
        )
        if marker in n["body"]:
            require(integer(n[author_key].get("id")) == actor_id, "marker_not_owned")
            matches.append(n)
    require(len(matches) <= 1, "ambiguous_note_marker")
    if not matches:
        return {"decision": "absent_not_proof_of_failed_write"}
    n = matches[0]
    return {
        "decision": "already_present" if n["body"] == desired_body else "update_candidate",
        "note_id": integer(n.get("id")),
    }


def diff_line(text, side, line):
    """Locate one line in complete unified hunks; returns its old/new numbers and totals."""
    require(type(text) is str and len(text.encode()) <= MAX_INPUT, "invalid_diff_text")
    require(side in ("old", "new"), "invalid_side")
    integer(line)
    old = new = None
    old_left = new_left = 0
    found = None
    old_end = new_end = -1
    added = removed = 0
    # Unified diffs use LF; CR/Unicode separators inside a payload are file data.
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    for row in lines:
        if row.startswith("@@ "):
            require(old_left == new_left == 0, "truncated_hunk")
            m = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", row)
            require(m, "invalid_hunk")
            old, new = int(m[1]), int(m[3])
            old_left = int(m[2] or 1)
            new_left = int(m[4] or 1)
            require((old > 0 or old_left == 0) and (new > 0 or new_left == 0), "invalid_hunk_start")
            require(old >= old_end and new >= new_end, "overlapping_hunks")
            old_end = old + old_left
            new_end = new + new_left
            continue
        if old is None or row == "\\ No newline at end of file":
            continue
        require(row and row[0] in " +-", "invalid_diff_line")
        positions = {}
        removed += row[0] == "-"
        added += row[0] == "+"
        if row[0] in " -":
            positions["old_line"] = old
            old += 1
            old_left -= 1
        if row[0] in " +":
            positions["new_line"] = new
            new += 1
            new_left -= 1
        require(old_left >= 0 and new_left >= 0, "invalid_hunk_counts")
        if positions.get(side + "_line") == line:
            require(found is None, "ambiguous_diff_line")
            found = positions
    require(old_left == new_left == 0, "truncated_hunk")
    require(found is not None, "line_not_in_diff")
    return found, added, removed


def diff_path(value):
    p = clean_string(value)
    require(not p.startswith("/") and ".." not in p.split("/"), "invalid_diff_path")
    return p
