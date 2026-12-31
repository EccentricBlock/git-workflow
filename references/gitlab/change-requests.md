# GitLab merge requests

## Contents

- [Inspect](#inspect)
- [Create or update](#create-or-update)
- [Approval and merge](#approval-and-merge)
- [Read and create commands](#read-and-create-commands)
- [Modify and state commands](#modify-and-state-commands)
- [Review and merge commands](#review-and-merge-commands)
- [Merge queue commands](#merge-queue-commands)

Creating a simple merge request is in SKILL.md. Writing rules: ../shared/command-conventions.md. Title, body and quick actions: ../shared/messages.md.

## Inspect

- `change-state` (../shared/helper-contracts.md) collects state, pipeline jobs and threads in one read.
- `detailed_merge_status` of `checking`, `unchecked` or `preparing` means ask again shortly.
- Use the IID (the number shown as `!42`), not the global ID, and the target project.

- To list, read or check out a merge request:

```bash
glab mr list --repo "https://$H/$PROJECT"
glab mr view "$I" --repo "https://$H/$PROJECT"
glab mr checkout "$I" --repo "https://$H/$PROJECT"
```

- `checkout` switches the current tree; to leave it alone use the detached worktree in review.md.

## Create or update

- A description or comment line starting with `/` (`/merge`, `/close`, `/label`) runs as a command when posted. Put it in a code block unless that action was asked for.
- Open it ready for review. Use a draft (`Draft:` title) only when the user or project asks.
- Look for an open merge request with the same source and target first, and update it.
- Fork: create through the source project with `target_project_id` set, or `glab mr create --head`. Never use `--fill`; it can push.
- Change only the fields asked for and keep what people wrote. Closing is not deleting.

## Approval and merge

- Before merging, read the request again: it is open, not a draft, targets the expected branch, has the required approvals, no unresolved blocking threads, and CI passes on its current head (SKILL.md).
- Marking a draft ready can request reviews and start checks. Re-read afterwards, and do not merge while a requested review or check is still pending unless the user says to.
- Where no approval is required, your own tests on the current head are enough for a requested merge; say which commits nobody else reviewed.
- Merge with the head SHA you checked. If something is unmet or unreadable, report it; never bypass it without being told to.
- For a squash, set the commit title (commit format) and a bulleted message yourself, or the forge composes them and the ticket is not last.
- Auto-merge, merge queue and merge train are queued, not merged. Read the result later.
- Afterwards confirm the merged state and result commit. Branch cleanup: everyday.md; after a squash, `git branch -d` refuses.

- Approve only when the user asks. Never approve changes you wrote, even from another account. Pass the reviewed `sha`.
- Set `auto_merge` to false for an immediate merge and `should_remove_source_branch` to false unless deletion was asked for. The merge request's `force_remove_source_branch` can still delete it: check first.
- A project that requires merge trains must use the train.
- `squash_on_merge` (not `squash`) says whether a merge squashes. A `merge_commit_sha` equal to the head is a fast-forward.

## Read and create commands

```bash
glab api --hostname "$H" --method GET "projects/$P/merge_requests" --raw-field state=opened --raw-field source_branch="$SOURCE_BRANCH" | jq 'map({iid, title, draft, target_branch})'
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I" | jq '{iid, state, draft, sha, detailed_merge_status, source_branch, target_branch, squash_on_merge, force_remove_source_branch, pipeline: .head_pipeline.status}' > "$RUN/mr-before.json"
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/versions" --field per_page=100 --field page=1 | jq 'map({id, head_commit_sha})'
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/versions/$VERSION_ID" | jq '.diffs | map({old_path, new_path})'
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/diffs" --field per_page=100 --field page=1 | jq 'map({old_path, new_path, too_large})'
cp "$SKILL/template/CHANGE_REQUEST.md" "$RUN/mr-description.md"
# Fill it in, then build the request (the API route, for forks or exact fields):
jq -n --arg source "$SOURCE_BRANCH" --arg target "$TARGET_BRANCH" --argjson target_id "$P" --arg title 'fix(auth): reject expired tokens [SECT-123]' --rawfile description "$RUN/mr-description.md" '{source_branch:$source,target_branch:$target,target_project_id:$target_id,title:$title,description:$description}' > "$RUN/create-mr.json"
glab api --hostname "$H" --method POST "projects/$SOURCE_P/merge_requests" --input "$RUN/create-mr.json" | jq '{iid, web_url, draft}'
glab mr create --repo "https://$H/$PROJECT" --head "https://$H/$SOURCE_PROJECT" --source-branch "$SOURCE_BRANCH" --target-branch "$TARGET_BRANCH" --title 'fix(auth): reject expired tokens [SECT-123]' --description-file "$RUN/mr-description.md" --push=false --yes
```

## Modify and state commands

```bash
jq -n --rawfile description "$RUN/mr-description.md" '{description:$description}' > "$RUN/update-mr.json"
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I" --input "$RUN/update-mr.json" | jq '{iid}'
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I" --raw-field state_event=close | jq '{iid, state}'
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I" --raw-field state_event=reopen | jq '{iid, state}'
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I" --raw-field target_branch="$TARGET_BRANCH" | jq '{iid, target_branch}'
# Draft or ready is set by the title prefix; keep the rest of the title:
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I" --raw-field title='Draft: fix(auth): reject expired tokens [SECT-123]' | jq '{iid, draft}'
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I" --raw-field title='fix(auth): reject expired tokens [SECT-123]' | jq '{iid, draft}'
# reviewer_ids and assignee_ids replace the whole list, so include existing people:
printf '%s\n' '{"reviewer_ids":[7],"assignee_ids":[8],"add_labels":"security","remove_labels":"needs-triage"}' > "$RUN/mr-metadata.json"
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I" --input "$RUN/mr-metadata.json" | jq '{iid, labels}'
```

- Deleting a merge request is irreversible; only when asked:

```bash
glab api --hostname "$H" --method DELETE "projects/$P/merge_requests/$I"
```

## Review and merge commands

```bash
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/approval_rules" | jq 'map({name, approvals_required})'
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/approval_state" | jq '.rules | map({name, approved})'
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/approvals" | jq '{approved, approvals_left}'
```

```bash
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/approve" --raw-field sha="$HEAD_OID"
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/unapprove"
```

```bash
# Rebases the published source branch and can reset approvals; needs permission to rewrite.
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I/rebase"
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I" --field include_rebase_in_progress=true | jq '{rebase_in_progress, merge_error, sha}'
```

```bash
# SQUASH is true or false; add squash_commit_message when squashing:
jq -n --arg sha "$HEAD_OID" --argjson squash "$SQUASH" --rawfile message "$RUN/body.md" '{sha:$sha,auto_merge:false,squash:$squash,squash_commit_message:$message,should_remove_source_branch:false}' > "$RUN/merge.json"
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I/merge" --input "$RUN/merge.json" | jq '{state, merge_commit_sha, squash_commit_sha}'
```

```bash
# Auto-merge MERGES AT ONCE if no pipeline or check is pending. Use it only with permission
# to merge and after every check above:
jq '.auto_merge=true' "$RUN/merge.json" > "$RUN/auto-merge.json"
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I/merge" --input "$RUN/auto-merge.json" | jq '{state}'
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/cancel_merge_when_pipeline_succeeds"
```

## Merge queue commands

- GitLab's queue is the merge train; it tests each request on top of those ahead. It takes no source-branch option, so `force_remove_source_branch` applies: if true and deletion was not asked for, set `remove_source_branch` to false first.

```bash
glab api --hostname "$H" --method GET "projects/$P/merge_trains" --field per_page=100 --field page=1 | jq 'map({id, status, iid: .merge_request.iid})'
glab api --hostname "$H" --method POST "projects/$P/merge_trains/merge_requests/$I" --raw-field sha="$HEAD_OID" --field auto_merge=false --field squash="$SQUASH"
glab api --hostname "$H" --method GET "projects/$P/merge_trains/merge_requests/$I" | jq '{status}'
```

```bash
# Remove from the train:
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/cancel_merge_when_pipeline_succeeds"
```
