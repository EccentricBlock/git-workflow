# GitLab merge request lifecycle

## Contents

- [Inspect](#inspect)
- [Create or update](#create-or-update)
- [Approval and merge](#approval-and-merge)
- [Read and create commands](#read-and-create-commands)
- [Modify and state commands](#modify-and-state-commands)
- [Review and merge commands](#review-and-merge-commands)
- [Merge queue commands](#merge-queue-commands)

- Read ../shared/reliability-and-security.md before writes. Bind target project + MR IID, source project/branch/SHA and target branch/revision; do not use the global MR ID as IID.

## Inspect

- Read state/draft, diff refs, author/reviewers, merge status, approval rules/state, blocking discussions and exact pipeline. `change-state` provides bounded metadata with merge_readiness not_evaluated; it is not an atomic cross-resource snapshot.
- Deleted/inaccessible sources, incomplete diffs or unavailable policy block complete assessment. checking/unchecked/preparing or unknown merge states need bounded requery. Never infer readiness from stale has_conflicts=false.

## Create or update

- For creation, verify source publication and exact target. Search complete open-MR pages for exact source project/branch and target project/branch. Multiple matches are ambiguous. Reconcile a prior unknown create outcome before another POST.

- Prefer POST projects/SOURCE_ID/merge_requests with explicit source_branch, target_branch, target_project_id, Draft: title and reviewed description. Returned IID belongs to the target; validate fork behavior on the deployment. No atomic source-SHA/idempotency guarantee is implied.
- The CLI alternative needs probed source/target/fork flags, description-file and draft; --fill can push.

- Verify actual projects/branches/SHA/draft/content after creation. For update/close/ reopen, PUT only requested fields and preserve human content. Re-read before and after; description updates lack generic compare-and-swap. Retargeting, undrafting, reviewer/label changes and deletion need their own scope. Closure is not deletion.
- A timed-out create/update requires exact actor/content/branch/time reconciliation; one absent read does not prove failure.

## Approval and merge

- Approve only with explicit independent reviewer authority for the current diff. Different actor/author IDs alone do not prove independence; never approve work this agent produced. Pin full SHA with approve/API sha; re-review after changes. Read reset/rule behavior.
- Unapprove is separately scoped and verified afterward.

- Before merging require authorized action, reviewed source SHA, intended target, open/non-draft state, approvals, resolved blocking threads, correct pipeline mode, all mandatory jobs/downstreams and protection/strategy policy. Missing evidence blocks. Local validation alone cannot satisfy these gates.

- For immediate merge, prefer explicit API fields: sha, auto_merge=false, squash set to the verified policy, and should_remove_source_branch=false unless deletion is authorized. Inspect existing should_remove_source_branch/force_remove_source_branch and project settings first.
- Omitting a CLI flag does not establish retention; verify the deployment honors the selected behavior or stop. Probe API/CLI support. CLI --auto-merge=false and --sha address timing/source identity, not every default. Never silently change the merge strategy or bypass a configured train.

- For requested auto-merge/trains, record queued state and bounded follow-up; success means actual integration only after verification. New commits need fresh approval/ CI evidence.
- Source SHA does not pin a moving target; use the integration authority and validated server queue semantics when that guarantee is required.

- Verify merged state, actual merge/squash commit and branch retention. Read `squash_on_merge`, not the MR's `squash` flag, to know whether the merge squashed (the project setting can override the flag); a `squash_commit_sha` equal to the MR head is a one-commit squash that kept the reviewed commit, and a `merge_commit_sha` equal to the MR head is a fast-forward. On timeout, inspect MR/history; report unknown if unresolved. Revert/cancel is a new authorized action, not automatic rollback. Use the integration reference to bind local candidate evidence to the actual server source/target and merge method.

## Read and create commands

- Use ../shared/command-conventions.md for private files, bounds and verified variables.
- Prefer the repository's required `.gitlab/merge_request_templates/` template. Otherwise copy the bundled template, fill required sections, include applicable optional sections and remove instructions.
- Keep source project `SOURCE_P` distinct from target `P`. `I` is the IID returned in the target project.

```bash
glab api --hostname "$H" --method GET "projects/$P/merge_requests" --raw-field state=opened --raw-field source_branch="$SOURCE_BRANCH" --raw-field target_branch="$TARGET_BRANCH" --field per_page=100 --field page=1
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I" > "$RUN/mr-before.json"
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/versions" --field per_page=100 --field page=1
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/versions/$VERSION_ID"
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/diffs" --field per_page=100 --field page=1
cp "$SKILL/template/CHANGE_REQUEST.md" "$RUN/mr-description.md"
# Edit/review the copied file before constructing the request:
jq -n --arg source "$SOURCE_BRANCH" --arg target "$TARGET_BRANCH" --argjson target_id "$P" --arg title 'Draft: Reject expired tokens' --rawfile description "$RUN/mr-description.md" '{source_branch:$source,target_branch:$target,target_project_id:$target_id,title:$title,description:$description}' > "$RUN/create-mr.json"
glab api --hostname "$H" --method POST "projects/$SOURCE_P/merge_requests" --input "$RUN/create-mr.json" > "$RUN/created-mr.json"
```

- Enumerate matching MR pages before creating; compare source project ID as well as branch names. Duplicate candidates require resolution.
- CLI alternative for a published source branch, after verifying installed support and exact repositories:

```bash
glab mr create --repo "https://$H/$PROJECT" --head "https://$H/$SOURCE_PROJECT" --source-branch "$SOURCE_BRANCH" --target-branch "$TARGET_BRANCH" --title 'Reject expired tokens' --description-file "$RUN/mr-description.md" --draft --push=false --yes
```

- Do not add `--push` or `--fill` as a convenience: publication has its own identity/ref checks.

## Modify and state commands

- Build each body from the requested delta. These are alternatives; do not run every example.
- For description changes, compare the latest human content with the captured before-state before replacing it.

```bash
jq -n --rawfile description "$RUN/mr-description.md" '{description:$description}' > "$RUN/update-mr.json"
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I" --input "$RUN/update-mr.json"
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I" --raw-field state_event=close
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I" --raw-field state_event=reopen
# Retarget only after source/target policy and review consequences are checked:
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I" --raw-field target_branch="$TARGET_BRANCH"
# Draft/ready by reviewed title; do not discard the existing title text:
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I" --raw-field title='Draft: Reject expired tokens'
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I" --raw-field title='Reject expired tokens'
# Exact reviewer/assignee arrays replace their lists; preserve other people:
printf '%s\n' '{"reviewer_ids":[7],"assignee_ids":[8],"add_labels":"security","remove_labels":"needs-triage"}' > "$RUN/mr-metadata.json"
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I" --input "$RUN/mr-metadata.json"
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I"
# MR deletion is a separate irreversible action, not closure:
glab api --hostname "$H" --method DELETE "projects/$P/merge_requests/$I"
```

## Review and merge commands

```bash
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/approval_rules"
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/approval_state"
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/approvals"
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/approve" --raw-field sha="$HEAD_OID"
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/unapprove"
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I/rebase"
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I" --field include_rebase_in_progress=true
```

- Rebase submission is not completion. Poll with a deadline until `rebase_in_progress` is false, inspect `merge_error` and new SHA, then fetch/review/test the rewritten source.
- Set `SQUASH` to literal `true` or `false` from the verified project policy. The examples retain the source branch; change that only under deletion scope.

```bash
jq -n --arg sha "$HEAD_OID" --argjson squash "$SQUASH" '{sha:$sha,auto_merge:false,squash:$squash,should_remove_source_branch:false}' > "$RUN/merge.json"
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I/merge" --input "$RUN/merge.json"
# Authorized auto-merge alternative; queued is not merged:
jq '.auto_merge=true' "$RUN/merge.json" > "$RUN/auto-merge.json"
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I/merge" --input "$RUN/auto-merge.json"
# Cancel a pending auto-merge under matching scope:
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/cancel_merge_when_pipeline_succeeds"
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I"
```

## Merge queue commands

- For projects requiring merge trains, use the train workflow below instead of bypassing it. Verify deployment support and project train policy first.

```bash
glab api --hostname "$H" --method GET "projects/$P/merge_trains" --field per_page=100 --field page=1
glab api --hostname "$H" --method POST "projects/$P/merge_trains/merge_requests/$I" --raw-field sha="$HEAD_OID" --field auto_merge=false --field squash="$SQUASH"
glab api --hostname "$H" --method GET "projects/$P/merge_trains/merge_requests/$I"
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/cancel_merge_when_pipeline_succeeds"
```

- Verify queue membership, tested revisions and eventual integration. Removing a train entry is a separate cancellation action.
- After merge, read the MR, actual merge/squash commit and source branch state. A 404 alone can mean permission loss; do not infer deletion or success without the surrounding evidence.
