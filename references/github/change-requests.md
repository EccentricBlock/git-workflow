# GitHub pull request lifecycle

## Contents

- [Inspect](#inspect)
- [Create or update](#create-or-update)
- [Approval and merge](#approval-and-merge)
- [Read and create commands](#read-and-create-commands)
- [Modify and state commands](#modify-and-state-commands)
- [Review and merge commands](#review-and-merge-commands)
- [Merge queue commands](#merge-queue-commands)

- Read ../shared/reliability-and-security.md before writes. Bind the base repository and pull request number, plus head repository, branch and SHA and base branch.

## Inspect

- Read state, draft, head and base, reviews, review decision, unresolved threads, checks, required checks and rulesets. `change-state` collects bounded evidence with merge_readiness not_evaluated; it is not an atomic snapshot.
- `mergeable` is computed asynchronously: null or `unknown` needs a bounded requery, never an assumption.
- On an open pull request `merge_commit_sha` is a temporary test merge, not an integration.
- A deleted head repository, omitted patches or unreadable protection settings block a complete assessment.

## Create or update

- Verify the head branch is published and the base is correct. Search open pull requests for the exact head (`owner:branch`) and base before creating; GitHub refuses a second open pull request for the same pair, but a prior unknown create outcome still needs reconciliation.
- For a fork, create in the base repository with `head` as `fork-owner:branch`.
- Verify actual repositories, branches, SHA, draft state and content after creation.
- For update, close and reopen, change only the requested fields and preserve human content. Description updates have no compare-and-swap. Retargeting, undrafting, reviewer and label changes need their own scope. A pull request cannot be deleted; closure is the end state.

## Approval and merge

- Approve only with explicit independent reviewer authority for the current head. Authors cannot approve their own pull request; never approve work this agent produced under another identity. Set `commit_id` to the reviewed SHA.
- Before merging require authorized action, reviewed head SHA, intended base, open and non-draft state, required approvals, resolved blocking threads, every required check reported and passing on that head, and ruleset and protection policy. Missing evidence blocks.
- For an immediate merge use the merge endpoint with `sha` set to the reviewed head and an explicit `merge_method` allowed by the repository. A 409 means the head moved: re-review.
- Read `delete_branch_on_merge` first: the repository may delete the head branch automatically. Do not use `--delete-branch` without deletion scope.
- Never use `--admin` or another bypass to get past failing requirements without that explicit authority.
- Auto-merge and merge queue entries are queued, not merged. Poll finitely; new commits need fresh approval and CI evidence.
- Verify merged state, actual result commit and branch retention. After a squash or rebase merge the head commits are not ancestors of the base; `merge_commit_sha` then names the squash or last rebased commit. On timeout inspect the pull request and history; report unknown if unresolved.

## Read and create commands

- Use ../shared/command-conventions.md for private files, bounds and variables.
- Prefer the repository's pull request template (`.github/pull_request_template.md` or `.github/PULL_REQUEST_TEMPLATE/`). Otherwise copy the bundled template, fill required sections, keep applicable optional ones and remove instructions.

```bash
gh api --hostname "$H" --method GET "repos/$R/pulls" --raw-field state=open --raw-field head="$HEAD_OWNER:$SOURCE_BRANCH" --raw-field base="$TARGET_BRANCH" --field per_page=100 --field page=1
gh api --hostname "$H" --method GET "repos/$R/pulls/$I" > "$RUN/pr-before.json"
gh api --hostname "$H" --method GET "repos/$R/pulls/$I/commits" --field per_page=100 --field page=1
gh api --hostname "$H" --method GET "repos/$R/pulls/$I/files" --field per_page=100 --field page=1
cp "$SKILL/template/CHANGE_REQUEST.md" "$RUN/pr-description.md"
# Edit and review the copied file before constructing the request:
jq -n --arg head "$HEAD_OWNER:$SOURCE_BRANCH" --arg base "$TARGET_BRANCH" --arg title 'Reject expired tokens' --rawfile body "$RUN/pr-description.md" '{head:$head,base:$base,title:$title,body:$body,draft:true}' > "$RUN/create-pr.json"
gh api --hostname "$H" --method POST "repos/$R/pulls" --input "$RUN/create-pr.json" > "$RUN/created-pr.json"
```

- CLI alternative for an already published branch. Always pass `--head`, so `gh` does not offer to push or fork:

```bash
gh pr create --repo "$H/$R" --head "$HEAD_OWNER:$SOURCE_BRANCH" --base "$TARGET_BRANCH" --title 'Reject expired tokens' --body-file "$RUN/pr-description.md" --draft
```

- Draft pull requests are unavailable for some plans and private repositories; report that instead of opening a ready one.

## Modify and state commands

- Build each body from the requested delta. These are alternatives; do not run every example.
- Compare the latest human content with the captured before-state before replacing a description.

```bash
jq -n --rawfile body "$RUN/pr-description.md" '{body:$body}' > "$RUN/update-pr.json"
gh api --hostname "$H" --method PATCH "repos/$R/pulls/$I" --input "$RUN/update-pr.json"
gh api --hostname "$H" --method PATCH "repos/$R/pulls/$I" --raw-field state=closed
gh api --hostname "$H" --method PATCH "repos/$R/pulls/$I" --raw-field state=open
# Retarget only after policy and review consequences are checked:
gh api --hostname "$H" --method PATCH "repos/$R/pulls/$I" --raw-field base="$TARGET_BRANCH"
# Draft and ready have no REST field:
gh pr ready "$I" --repo "$H/$R"
gh pr ready "$I" --repo "$H/$R" --undo
# Reviewers, labels and assignees are additive; remove only what was requested:
printf '%s\n' '{"reviewers":["octocat"],"team_reviewers":[]}' > "$RUN/reviewers.json"
gh api --hostname "$H" --method POST "repos/$R/pulls/$I/requested_reviewers" --input "$RUN/reviewers.json"
gh api --hostname "$H" --method DELETE "repos/$R/pulls/$I/requested_reviewers" --input "$RUN/reviewers.json"
printf '%s\n' '{"labels":["security"]}' > "$RUN/labels.json"
gh api --hostname "$H" --method POST "repos/$R/issues/$I/labels" --input "$RUN/labels.json"
gh api --hostname "$H" --method DELETE "repos/$R/issues/$I/labels/needs-triage"
printf '%s\n' '{"assignees":["octocat"]}' > "$RUN/assignees.json"
gh api --hostname "$H" --method POST "repos/$R/issues/$I/assignees" --input "$RUN/assignees.json"
```

## Review and merge commands

```bash
gh api --hostname "$H" --method GET "repos/$R/pulls/$I/reviews" --field per_page=100 --field page=1
gh api --hostname "$H" --method GET "repos/$R/rules/branches/$TARGET_BRANCH"
gh api --hostname "$H" --method GET "repos/$R/branches/$TARGET_BRANCH"
jq -n --arg sha "$HEAD_OID" '{commit_id:$sha,event:"APPROVE"}' > "$RUN/approve.json"
gh api --hostname "$H" --method POST "repos/$R/pulls/$I/reviews" --input "$RUN/approve.json"
# Dismissing another person's review needs explicit scope; REVIEW_ID is exact:
jq -n --rawfile message "$RUN/body.md" '{message:$message}' > "$RUN/dismiss.json"
gh api --hostname "$H" --method PUT "repos/$R/pulls/$I/reviews/$REVIEW_ID/dismissals" --input "$RUN/dismiss.json"
# Update the head branch from the base; this writes to the remote branch:
gh api --hostname "$H" --method PUT "repos/$R/pulls/$I/update-branch" --raw-field expected_head_sha="$HEAD_OID"
```

- Branch names containing `/` must be percent-encoded in the two branch endpoints.
- `update-branch` is asynchronous and rewrites nothing by default (it merges the base in). Fetch, review and test the new head afterwards.
- Set `METHOD` to `merge`, `squash` or `rebase` from verified project policy.

```bash
jq -n --arg sha "$HEAD_OID" --arg method "$METHOD" '{sha:$sha,merge_method:$method}' > "$RUN/merge.json"
gh api --hostname "$H" --method PUT "repos/$R/pulls/$I/merge" --input "$RUN/merge.json"
# Authorized auto-merge alternative; queued is not merged. Use the flag matching METHOD:
gh pr merge "$I" --repo "$H/$R" --auto --squash --match-head-commit "$HEAD_OID"
gh pr merge "$I" --repo "$H/$R" --disable-auto
gh api --hostname "$H" --method GET "repos/$R/pulls/$I"
```

## Merge queue commands

- When the base branch requires a merge queue, add the pull request to it; do not bypass it. The queue tests the change on top of the changes ahead of it (`merge_group` runs), so head checks alone are not the final evidence.
- `PR_NODE_ID` is the pull request's `node_id`.

```bash
jq -n --rawfile query "$SKILL/assets/graphql/github/queue-add.graphql" --arg id "$PR_NODE_ID" --arg sha "$HEAD_OID" '{query:$query,variables:{pullRequestId:$id,expectedHeadOid:$sha}}' > "$RUN/queue-add.json"
gh api --hostname "$H" --method POST graphql --input "$RUN/queue-add.json" > "$RUN/queue-add-result.json"
jq -e '(.errors // [] | length) == 0 and .data.enqueuePullRequest.mergeQueueEntry != null' "$RUN/queue-add-result.json"
# Removal is a separate cancellation action:
jq -n --rawfile query "$SKILL/assets/graphql/github/queue-remove.graphql" --arg id "$PR_NODE_ID" '{query:$query,variables:{id:$id}}' > "$RUN/queue-remove.json"
gh api --hostname "$H" --method POST graphql --input "$RUN/queue-remove.json"
```

- Verify queue membership, tested revisions and eventual integration.
