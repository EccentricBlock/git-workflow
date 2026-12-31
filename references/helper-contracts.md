# GitLab read-helper contracts

## Runtime and CLI

- Python 3.12+, Linux; standard library only. Invoke script by absolute path from any working directory. `--help` and argparse usage use ordinary text; operations emit one JSON envelope to stdout. Exit 0 means completed read/check; exit 2 means blocked/invalid/environment failure.
- No traceback, raw subprocess stderr, secret input or supplied body is printed on expected errors. This file describes gitlab_guard.py, which has no write modes. The separate worktrees.py local mutation contract is in worktree-lifecycle.md. Both reject inherited Git directory/index/object/config injection overrides. Every child except `glab` runs without `GITLAB_TOKEN`, `GITLAB_ACCESS_TOKEN` and `OAUTH_TOKEN`, so Git, its hooks, fsmonitor and helpers never see a GitLab token.
- MR collection validates lifecycle/job fields, normalizes diff_refs and rechecks MR identity/lifecycle after gathering resources; no cross-resource snapshot is claimed.
- preflight adds `access_level`: the higher of `permissions.project_access.access_level` and `permissions.group_access.access_level`. When both are null (`permissions` omits access through a project shared with a group), it reads `GET projects/:id/members/all/:user_id` through the same bounded reader and uses that `access_level`; a 404 there (glab exit 1 with a `404 ...` JSON message) is no membership and reports null, as does a member whose `state` is not `active`. An instance administrator who is not a member therefore reads null. A non-integer, boolean or negative level fails with invalid_permissions (from `permissions`) or invalid_member (from the members API, which also refuses an answer for another user ID); any other members-API failure is command_failed. It is reported evidence, not authorization; protected-branch and approval rules still apply. preflight also reports the project `web_url` (string, or null when GitLab sends none).
- mr-state adds `squash` (the MR's own flag) and `squash_on_merge` (whether GitLab squashes on merge, which the project setting can force; use this one to classify a merge), both required booleans (invalid_mr_state), `merge_commit_sha` and `squash_commit_sha` (full SHA or null), `merged_at` and `closed_at` (null or the original timezone-aware ISO-8601 string). Each `resolvable_notes` entry has `discussion_id`, `note_id`, `resolved`, `author_username` and `system`. A squash commit equal to the MR head (GitLab's one-commit squash with an unchanged message) and a merge commit equal to the MR head (a fast-forward) are reported as GitLab sends them; consumers decide what they mean.
- Every collected note needs a boolean `system` (invalid_discussion_note). Resolvable notes need `author.username` in GitLab's username shape: a first character in `[A-Za-z0-9_.]`, then `[A-Za-z0-9_.-]`, at most 255 characters, no trailing `.` and no `.git` or `.atom` ending (invalid_note_author). `_alice`, `.bob` and the deleted-user `ghost` pass. The final MR re-read also compares the four merge fields, `squash` and `squash_on_merge`; a change fails with mr_changed_during_read.

| Command | Input | Result / effects |
| --- | --- | --- |
| preflight | --policy FILE --host HOST --project-id INT --repo ABS_ROOT [--remote NAME] | Native Git local reads, glab version and project/user GETs; normalized local state |
| mr-state | --policy FILE --host HOST --project-id INT --repo EXISTING_DIR --mr-iid INT | Project/MR/discussions/pipeline/jobs/bridges GETs; bounded collection, never an atomic server snapshot |
| remote | stdin {remote: STRING} | Parsed restricted host/path; no process/network |
| fresh-pair | stdin {before: OBJECT, current: OBJECT} | Identity/head freshness check only; does not authorize mutation |
| note-reconcile | stdin {notes: ARRAY, marker: STRING, actor_id: INT, desired_body: STRING} | Owned exact-marker candidate; no writes |
| inline-position | stdin {refs: OBJECT, expected_head: SHA, diff: OBJECT, side: old|new, line: INT} | Single text-line position or rejection; no writes |

- All stdin/file JSON is UTF-8, <=2 MiB, no duplicate keys or NaN/Infinity. The JSON shapes below describe a narrow internal contract, not the whole GitLab API. Malformed input errors never echo values.
- Inputs/files are trusted private local files; FIFO/symlink/adversarial filesystem races are outside the CLI contract.

## Policy v1

- See ../assets/policy.example.json. Only schema_version, targets, timeout_seconds, max_output_bytes, max_pages, max_items are accepted. Each target has exactly host, project_id, project_path. IDs are positive integers (bool rejected); host is a lowercase DNS/IPv4-style label with optional HTTPS port; project path preserves case and complete nested namespace.
- No wildcard or default allow. Limits: 1–120 seconds; 1024–2097152 bytes; 1–100 pages; 1–10000 items. Default examples: 30 seconds, 65536 bytes, 20 pages, 2000 items. These are read controls, not a grant for any remote mutation.

## Freshness and positions

- fresh-pair requires both snapshots to contain host, project_id, mr_iid, source_project_id, source_branch, target_branch, mr_head_sha, read_at. Timestamps must be timezone-aware and between now and 120 seconds old; future timestamps fail. Both snapshots must agree on all identity fields and full source SHA.
- No comparison of permission/pipeline/description/protection is implied. If the review takes longer, capture a fresh before-state and compare it with the actual reviewed SHA separately; never change a timestamp on stale data.

- inline-position refs are base_sha/start_sha/head_sha; expected_head must match. A diff record contains old_path, new_path and diff (unified hunks without file headers expected), optional binary/overflow/collapsed/too_large flags. Feed it from the same verified MR diff version as the refs. The helper cannot prove that provenance.
- It checks hunk counts, addition/deletion/context positions and rejects missing/incomplete/ambiguous matches. Multi-line ranges and binary comments are outside helper scope. Newline-containing diff paths are rejected by this helper; use a separately reviewed encoding-aware workflow, never silently rename them.

## Python callable boundaries

| Symbol | Contract |
| --- | --- |
| parse_remote | Restricted HTTPS/SSH/scp string to host/project_path; no credentials/helper URLs |
| validate_policy / target | Strict v1 bounds and exact tuple lookup |
| json_load / load_file | Bounded strict decoding; duplicate/nonfinite rejection |
| run | argv/cwd, seconds/bytes, allowed return codes -> stdout bytes; optional return_status=True returns (bytes, code), environment= supplies a complete child base; bounded pipes/process group |
| Reader.get | Fixed internal GET endpoint; overall deadline; no retry |
| Reader.pages | Bounded list of identified objects; repeat/limit failure |
| preflight | Local repo and allowlisted project/actor/access-level evidence; no network Git |
| collect_mr | Current MR metadata, merge/squash fields plus bounded discussions/jobs/bridges; no readiness assertion |
| access_level / note_author | Strict permission level and note author username normalization |
| fresh_pair | Pure target/head/time comparison; permission remains external |
| staged_paths | NUL bytes from git diff --cached --name-only --no-renames -z + exact UTF-8 owned path list |
| reconcile_notes | All relevant pages + exact marker/body/actor; duplicate/foreign marker blocks |
| inline_position | Exact current refs + complete API diff -> single-line position |

- staged_paths validates paths only, not hunk ownership, secret content or index serialization. It deliberately has no CLI command that stages files.

## Error behavior

- Errors include invalid_* (shape/type/format, including invalid_permissions, invalid_note_author, invalid_timestamp and invalid_sha), target_not_allowed, project_mismatch, remote_mismatch, command_failed, process_timeout, operation_timeout, output_limit, page_limit, item_limit, pagination_changed_or_repeated, mr_changed_during_read, snapshot_changed, stale_snapshot, marker_not_owned, ambiguous_note_marker, outdated_diff, truncated_hunk and line_not_in_diff. Consult troubleshooting for next evidence. Output limits and failed pages produce no complete-looking partial result.

## Every helper command

- Prepare the policy by copying `assets/policy.example.json` into the private run directory and replacing targets with verified host/ID/path tuples. The policy does not grant write permission.

```bash
cp "$SKILL/assets/policy.example.json" "$RUN/policy.json"
python3 "$SKILL/scripts/gitlab_guard.py" preflight --policy "$RUN/policy.json" --host "$H" --project-id "$P" --repo "$REPO" --remote origin
python3 "$SKILL/scripts/gitlab_guard.py" mr-state --policy "$RUN/policy.json" --host "$H" --project-id "$P" --repo "$REPO" --mr-iid "$I" > "$RUN/mr-state.json"
printf '%s\n' '{"remote":"git@gitlab.example.org:group/project.git"}' | python3 "$SKILL/scripts/gitlab_guard.py" remote
python3 "$SKILL/scripts/gitlab_guard.py" fresh-pair < "$RUN/fresh-pair.json"
python3 "$SKILL/scripts/gitlab_guard.py" note-reconcile < "$RUN/note-reconcile.json"
python3 "$SKILL/scripts/gitlab_guard.py" inline-position < "$RUN/inline-position.json" > "$RUN/position-result.json"
```

- Build `fresh-pair.json` from two fresh `mr-state` result objects, not their outer envelopes. Compare the reviewed SHA separately before writing.
- Build `note-reconcile.json` from all collected note pages and the verified current actor.
- Build `inline-position.json` from one current diff version; map its commit SHA fields to the helper's `refs` keys. Keep all hunks in the selected file.

```bash
jq -n --slurpfile before "$RUN/before.json" --slurpfile current "$RUN/current.json" '{before:$before[0].result,current:$current[0].result}' > "$RUN/fresh-pair.json"
jq -n --slurpfile notes "$RUN/all-notes.json" --arg marker '<!-- review:task-123 -->' --argjson actor_id 7 --rawfile desired_body "$RUN/body.md" '{notes:$notes[0],marker:$marker,actor_id:$actor_id,desired_body:$desired_body}' > "$RUN/note-reconcile.json"
jq -n --slurpfile refs "$RUN/refs.json" --slurpfile diff "$RUN/file-diff.json" --arg head "$HEAD_OID" '{refs:$refs[0],expected_head:$head,diff:$diff[0],side:"new",line:42}' > "$RUN/inline-position.json"
```

- `refs.json`: `{"base_sha":"FULL_BASE_SHA","start_sha":"FULL_START_SHA","head_sha":"FULL_HEAD_SHA"}`; substitute full 40/64-character lowercase SHAs.
- For deleted lines select `side:"old"`. A position error blocks inline posting; do not fabricate a position.
- The scripts' `--help` is available for diagnosis; the examples above cover their complete public CLI.
