# Read-helper contracts

## Contents

- [Runtime and CLI](#runtime-and-cli)
- [Forge detection](#forge-detection)
- [Commands](#commands)
- [Read policy](#read-policy)
- [Change state and preflight](#change-state-and-preflight)
- [Freshness and positions](#freshness-and-positions)
- [Errors](#errors)
- [Command examples](#command-examples)

## Runtime and CLI

- Python 3.12+, Linux; standard library only. Invoke `scripts/forge.py` by absolute path from any working directory. `--help` and argparse usage use ordinary text; operations emit one JSON envelope to stdout. Exit 0 means completed read or check; exit 2 means blocked, invalid or environment failure.
- No traceback, raw subprocess stderr, secret input or supplied body is printed on expected errors. `forge.py` has no write modes. The separate `worktrees.py` local mutation contract is in ../git/worktree-helper.md. Both reject inherited Git directory, index, object and config injection overrides.
- `gh` children receive only GitHub token variables and `glab` children only GitLab ones (including `CI_JOB_TOKEN` and `JOB_TOKEN`). Git, its hooks, fsmonitor and helpers receive none. Variables that redirect requests, disable TLS verification or log them (`GH_HOST`, `GH_REPO`, `GITLAB_HOST`, `GITLAB_API_HOST`, debug variables and similar) are removed from CLI children; the host is always explicit. The helper runs `gh` and `glab` from `/`, so per-repository CLI configuration is ignored. `GITLAB_HOST` is passed on only when it names the target host: `glab` needs it to send an environment token to a host it has no stored configuration for.

## Forge detection

- `detect` reads the fetch and push URLs of one remote. Both must name the same host and path, else `remote_mismatch`.
- `github.com` and `*.ghe.com` are GitHub; `gitlab.com` is GitLab (`basis: known_host`). `ssh.github.com` and `altssh.gitlab.com` map to their API hosts.
- Otherwise a matching `--policy` target decides (`basis: declared`). Without one, exactly one of `gh` or `glab` must hold a stored login for that host (`basis: cli_login`), else `forge_ambiguous`: ask the user and record the answer in the policy.
- The login probe runs without token variables, because the host comes from repository configuration. A login that exists only as an environment token therefore needs a declared policy target.
- Repository files such as `.github/` or `.gitlab-ci.yml` are never consulted. The result describes one remote; another remote may use another forge.

## Commands

| Command | Input | Result / effects |
| --- | --- | --- |
| detect | `--repo ROOT [--remote NAME] [--policy FILE]` | forge, host, project_path, basis; local Git reads, plus `auth status` for unknown hosts |
| preflight | `--policy FILE --host HOST --project-id INT --repo ROOT [--remote NAME]` | Local Git reads, CLI version and project/user GETs; normalized local state |
| change-state | `--policy FILE --host HOST --project-id INT --number INT` | One pull request or merge request with checks and threads; never an atomic server snapshot |
| remote | stdin `{remote}` | Parsed restricted host and path; no process or network |
| fresh-pair | stdin `{before, current}` | Identity and head freshness only; does not authorize mutation |
| note-reconcile | stdin `{forge, notes, marker, actor_id, desired_body}` | Owned exact-marker candidate; no writes |
| inline-position | stdin `{forge, ...}` (below) | Single-line comment position or rejection; no writes |

- All stdin and file JSON is UTF-8, at most 2 MiB, with no duplicate keys or NaN/Infinity. Malformed input errors never echo values.
- Inputs are trusted private local files; FIFO, symlink and adversarial filesystem races are outside the CLI contract.

## Read policy

- See ../../assets/policy.example.json. Version 2 accepts only schema_version, targets, timeout_seconds, max_output_bytes, max_pages and max_items.
- Each target has exactly forge (`github` or `gitlab`), host, project_id and project_path. One host has one forge. Hosts with a port are rejected (`unsupported_host_port`) because neither CLI accepts them. GitHub paths are `owner/repo`; GitLab paths keep the complete nested namespace. Paths are the exact ones the API returns.
- No wildcard or default allow. Limits: 1–120 seconds; 1024–2097152 bytes per response; 1–100 pages; 1–10000 items. GitHub responses are verbose, so the example allows 1 MiB. The policy grants no write permission.

## Change state and preflight

- `preflight` reports `access_role` (owner, maintainer, write, triage, read, none or unknown) with the raw permission data in `native`. It is evidence, not authorization. It makes no Git network call.
- GitLab `change-state` first requires an authenticated `GET user`, because anonymous reads of public projects silently omit members-only data.
- `change-state` returns the same top-level fields for both forges:

| Field | Meaning |
| --- | --- |
| project_path, change_number | Target repository identity |
| source_project_id, source_project_verified | null ID means the source repository was deleted; verified only when the policy lists it. A GitLab head pipeline in an unlisted fork blocks the read with target_not_allowed |
| source_branch, target_branch, head_sha, target_sha | Revision identity; target_sha is what the forge recorded for this change (GitHub `base.sha`), which can be older than the current target tip |
| state, draft | `open`, `closed` or `merged` |
| merge_commit_sha, squash_commit_sha, merged_at, closed_at | Merge evidence. GitHub reports the merge or squash result in merge_commit_sha only after merging, and never sets squash_commit_sha |
| checks | id, name, kind, status, raw_status, required, allow_failure, sha |
| required_missing | Required check names that never reported; `[]` none; null unknown or not evaluated |
| threads | thread_id, comment_id, resolved, author |
| native | Forge-specific values |
| merge_readiness | Always `not_evaluated` |

- Check `status` is pending, passed, failed, skipped, cancelled, neutral, manual or unknown. An unrecognized forge value is `unknown`, never `passed`.
- GitHub: `kind` is `check_run` or `status`. `required` comes from rulesets and branch protection and is null when those cannot be read completely. `native` has mergeable, mergeable_state, merge_state_status, review_decision, reviews, merge_queue_required, in_merge_queue, auto_merge and workflow_runs. `mergeable` null means GitHub is still computing it.
- GitLab: `kind` is `job` or `bridge`; `required` is null and `required_missing` is null because GitLab has no per-job requirement list. `native` has detailed_merge_status, squash, squash_on_merge, diff_refs, pipeline and downstream_pipelines. Use `squash_on_merge`, not `squash`, to know whether a merge squashed.
- Identity and lifecycle fields are re-read after collection; a change fails with `change_changed_during_read`. Lazily computed mergeability (`mergeable`, `detailed_merge_status`) may change and is reported from the last read. Failed pages or limits produce no partial result.

## Freshness and positions

- `fresh-pair` requires both snapshots to carry forge, host, project_id, change_number, source_project_id, source_branch, target_branch, head_sha and a timezone-aware read_at no older than 120 seconds.
- It compares no permission, check or protection state. For a longer review, capture a fresh before-state and compare the reviewed SHA separately; never edit a timestamp.
- GitLab `inline-position` input: `{forge:"gitlab", refs:{base_sha,start_sha,head_sha}, expected_head, diff:{old_path,new_path,diff}, side, line}`. Feed the diff from the same MR version as the refs.
- GitHub `inline-position` input: `{forge:"github", head_sha, expected_head, file, side, line}`, where `file` is one complete entry of `pulls/N/files` read at `head_sha`. A missing or truncated `patch` is `incomplete_diff`.
- `side` is `old` or `new`. Multi-line ranges and binary files are outside helper scope.

## Errors

- Errors include `invalid_*` (shape or format), target_not_allowed, forge_ambiguous, forge_conflict, project_mismatch, change_mismatch, remote_mismatch, command_failed, graphql_error, process_timeout, operation_timeout, output_limit, page_limit, item_limit, pagination_changed_or_repeated, change_changed_during_read, snapshot_changed, stale_snapshot, marker_not_owned, ambiguous_note_marker, outdated_diff, incomplete_diff, truncated_hunk and line_not_in_diff. See troubleshooting.md for the next evidence to gather.

## Command examples

- Keep the policy in a persistent private file outside repositories, such as `${XDG_CONFIG_HOME:-$HOME/.config}/git-workflows/policy.json`: copy `assets/policy.example.json` and replace the targets with verified forge, host, ID and path values. The examples use a copy in `RUN`.

```bash
cp "$SKILL/assets/policy.example.json" "$RUN/policy.json"
python3 "$SKILL/scripts/forge.py" detect --repo "$REPO" --remote origin
python3 "$SKILL/scripts/forge.py" preflight --policy "$RUN/policy.json" --host "$H" --project-id "$P" --repo "$REPO" --remote origin
python3 "$SKILL/scripts/forge.py" change-state --policy "$RUN/policy.json" --host "$H" --project-id "$P" --number "$I" > "$RUN/change-state.json"
printf '%s\n' '{"remote":"git@forge.example.org:group/project.git"}' | python3 "$SKILL/scripts/forge.py" remote
python3 "$SKILL/scripts/forge.py" fresh-pair < "$RUN/fresh-pair.json"
python3 "$SKILL/scripts/forge.py" note-reconcile < "$RUN/note-reconcile.json"
python3 "$SKILL/scripts/forge.py" inline-position < "$RUN/inline-position.json" > "$RUN/position-result.json"
```

- Write the input files first, as below. `before.json` and `current.json` must both be read within 120 seconds of `fresh-pair`.
- `note-reconcile` needs `body.md` to contain the exact marker.
- Build `fresh-pair.json` from two fresh `change-state` result objects, not their outer envelopes.
- Build `note-reconcile.json` from all collected comment pages and the verified current actor. Set `FORGE` to the detected forge.

```bash
# Fresh-pair: before the review, and again just before the write.
python3 "$SKILL/scripts/forge.py" change-state --policy "$RUN/policy.json" --host "$H" --project-id "$P" --number "$I" > "$RUN/before.json"
python3 "$SKILL/scripts/forge.py" change-state --policy "$RUN/policy.json" --host "$H" --project-id "$P" --number "$I" > "$RUN/current.json"
# Note-reconcile: all comment pages saved by the forge's review.md as notes-page-N.json.
jq -s add "$RUN"/notes-page-*.json > "$RUN/all-notes.json"
# GitLab position, from the files saved by gitlab/review.md:
jq -e '.diff_refs' "$RUN/review-mr.json" > "$RUN/refs.json"
jq -e --arg p "$FILE_PATH" '[.diffs[] | select(.new_path == $p)] | if length == 1 then .[0] else error("file not found") end' "$RUN/review-version.json" > "$RUN/file-diff.json"
# GitHub position, from the files page saved by github/review.md:
jq -e --arg p "$FILE_PATH" '[.[] | select(.filename == $p)] | if length == 1 then .[0] else error("file not found") end' "$RUN/files-page-1.json" > "$RUN/file.json"
jq -n --slurpfile before "$RUN/before.json" --slurpfile current "$RUN/current.json" '{before:$before[0].result,current:$current[0].result}' > "$RUN/fresh-pair.json"
jq -n --arg forge "$FORGE" --slurpfile notes "$RUN/all-notes.json" --arg marker '<!-- review:task-123 -->' --argjson actor_id 7 --rawfile desired_body "$RUN/body.md" '{forge:$forge,notes:$notes[0],marker:$marker,actor_id:$actor_id,desired_body:$desired_body}' > "$RUN/note-reconcile.json"
# GitLab position input:
jq -n --slurpfile refs "$RUN/refs.json" --slurpfile diff "$RUN/file-diff.json" --arg head "$HEAD_OID" '{forge:"gitlab",refs:$refs[0],expected_head:$head,diff:$diff[0],side:"new",line:42}' > "$RUN/inline-position.json"
# GitHub position input:
jq -n --slurpfile file "$RUN/file.json" --arg head "$HEAD_OID" '{forge:"github",head_sha:$head,expected_head:$head,file:$file[0],side:"new",line:42}' > "$RUN/inline-position.json"
```

- For deleted lines select `side:"old"`. A position error blocks inline posting; do not fabricate a position.
