# GitHub pull requests

## Contents

- [Inspect](#inspect)
- [Create or update](#create-or-update)
- [Approval and merge](#approval-and-merge)
- [Read and create commands](#read-and-create-commands)
- [Modify and state commands](#modify-and-state-commands)
- [Review and merge commands](#review-and-merge-commands)
- [Merge queue commands](#merge-queue-commands)

Creating a simple pull request is in SKILL.md. Writing rules: ../shared/command-conventions.md. Title and body: ../shared/messages.md.

## Inspect

- `change-state` (../shared/helper-contracts.md) collects state, checks and threads in one read.
- `mergeable` is computed in the background: null or `unknown` means ask again shortly.
- On an open pull request `merge_commit_sha` is GitHub's temporary test merge, not a merge.

- To list, read or check out a pull request:

```bash
gh pr list --repo "$H/$R"
gh pr view "$I" --repo "$H/$R"
gh pr checkout "$I" --repo "$H/$R"
```

- `checkout` switches the current tree; to leave it alone use the detached worktree in review.md.

## Create or update

- Open it ready for review. Use a draft only when the user or repository asks; if drafts are unavailable, say so and ask.
- One open pull request per head and base: look first, and update the existing one.
- Fork: create in the upstream repository with `head` as `owner:branch`. Within one organization the API also needs `head_repo`, and `gh pr create --head` cannot name an organization-owned fork.
- Change only the fields asked for and keep what people wrote. A pull request cannot be deleted; closing is the end.

## Approval and merge

- Before merging, read the request again: it is open, not a draft, targets the expected branch, has the required approvals, no unresolved blocking threads, and CI passes on its current head (SKILL.md).
- Marking a draft ready can request reviews and start checks. Re-read afterwards, and do not merge while a requested review or check is still pending unless the user says to.
- Where no approval is required, your own tests on the current head are enough for a requested merge; say which commits nobody else reviewed.
- Merge with the head SHA you checked. If something is unmet or unreadable, report it; never bypass it without being told to.
- For a squash, set the commit title (commit format) and a bulleted message yourself, or the forge composes them and the ticket is not last.
- Auto-merge, merge queue and merge train are queued, not merged. Read the result later.
- Afterwards confirm the merged state and result commit. Branch cleanup: everyday.md; after a squash, `git branch -d` refuses.

- Approve only when the user asks. Never approve changes you wrote, even from another account. Set `commit_id` to the reviewed SHA.
- A 409 means the head moved: review again. A 405 means a rule is unmet.
- Administrators and bypass actors can merge despite unmet rules, so a successful call proves nothing: check first. `--admin` needs explicit permission.
- The repository may delete the head branch itself (`delete_branch_on_merge`).

## Read and create commands

```bash
gh api --hostname "$H" --method GET "repos/$R/pulls" --raw-field state=open --raw-field head="$HEAD_OWNER:$SOURCE_BRANCH" --jq 'map({number, title, draft, base: .base.ref})'
gh api --hostname "$H" --method GET "repos/$R/pulls/$I" --jq '{number, state, draft, merged, mergeable, mergeable_state, head: {ref: .head.ref, sha: .head.sha}, base: .base.ref, node_id}' > "$RUN/pr-before.json"
gh api --hostname "$H" --method GET "repos/$R/pulls/$I/commits" --field per_page=100 --field page=1 --jq 'map({sha, title: (.commit.message | split("\n")[0])})'
gh api --hostname "$H" --method GET "repos/$R/pulls/$I/files" --field per_page=100 --field page=1 --jq 'map({filename, status, additions, deletions})'
cp "$SKILL/template/CHANGE_REQUEST.md" "$RUN/pr-description.md"
# Fill it in, then build the request (the API route, for forks or exact fields):
jq -n --arg head "$HEAD_OWNER:$SOURCE_BRANCH" --arg base "$TARGET_BRANCH" --arg title 'fix(auth): reject expired tokens [SECT-123]' --rawfile body "$RUN/pr-description.md" '{head:$head,base:$base,title:$title,body:$body}' > "$RUN/create-pr.json"
gh api --hostname "$H" --method POST "repos/$R/pulls" --input "$RUN/create-pr.json" --jq '{number, html_url, draft}'
gh pr create --repo "$H/$R" --head "$HEAD_OWNER:$SOURCE_BRANCH" --base "$TARGET_BRANCH" --title 'fix(auth): reject expired tokens [SECT-123]' --body-file "$RUN/pr-description.md"
```

## Modify and state commands

```bash
jq -n --rawfile body "$RUN/pr-description.md" '{body:$body}' > "$RUN/update-pr.json"
gh api --hostname "$H" --method PATCH "repos/$R/pulls/$I" --input "$RUN/update-pr.json" --jq '{number, state}'
gh api --hostname "$H" --method PATCH "repos/$R/pulls/$I" --raw-field state=closed --jq '{number, state}'
gh api --hostname "$H" --method PATCH "repos/$R/pulls/$I" --raw-field state=open --jq '{number, state}'
gh api --hostname "$H" --method PATCH "repos/$R/pulls/$I" --raw-field base="$TARGET_BRANCH" --jq '{number, base: .base.ref}'
gh pr ready "$I" --repo "$H/$R"
gh pr ready "$I" --repo "$H/$R" --undo
printf '%s\n' '{"reviewers":["octocat"],"team_reviewers":[]}' > "$RUN/reviewers.json"
gh api --hostname "$H" --method POST "repos/$R/pulls/$I/requested_reviewers" --input "$RUN/reviewers.json" --jq '.requested_reviewers | map(.login)'
printf '%s\n' '{"labels":["security"]}' > "$RUN/labels.json"
gh api --hostname "$H" --method POST "repos/$R/issues/$I/labels" --input "$RUN/labels.json" --jq 'map(.name)'
printf '%s\n' '{"assignees":["octocat"]}' > "$RUN/assignees.json"
gh api --hostname "$H" --method POST "repos/$R/issues/$I/assignees" --input "$RUN/assignees.json" --jq '.assignees | map(.login)'
```

- Removing reviewers or labels only when asked:

```bash
gh api --hostname "$H" --method DELETE "repos/$R/pulls/$I/requested_reviewers" --input "$RUN/reviewers.json" --jq '.number'
gh api --hostname "$H" --method DELETE "repos/$R/issues/$I/labels/needs-triage" --jq 'map(.name)'
```

## Review and merge commands

```bash
gh api --hostname "$H" --method GET "repos/$R/pulls/$I/reviews" --field per_page=100 --field page=1 --jq 'map({id, state, user: .user.login, commit_id})'
gh api --hostname "$H" --method GET "repos/$R/pulls/$I/requested_reviewers" --jq '{users: (.users | map(.login)), teams: (.teams | map(.slug))}'
gh api --hostname "$H" --method GET "repos/$R/rules/branches/$TARGET_BRANCH"
gh api --hostname "$H" --method GET "repos/$R/branches/$TARGET_BRANCH" --jq '.protection'
```

- Percent-encode a branch name in a path if it contains characters such as `#`, `?` or `%`.

```bash
jq -n --arg sha "$HEAD_OID" '{commit_id:$sha,event:"APPROVE"}' > "$RUN/approve.json"
gh api --hostname "$H" --method POST "repos/$R/pulls/$I/reviews" --input "$RUN/approve.json" --jq '{id, state}'
```

```bash
# Merge the base into the head branch on the server; fetch and test the new head afterwards:
gh api --hostname "$H" --method PUT "repos/$R/pulls/$I/update-branch" --raw-field expected_head_sha="$HEAD_OID"
```

```bash
# TITLE and MESSAGE_FILE matter for squash and merge commits:
jq -n --arg sha "$HEAD_OID" --arg method "$METHOD" --arg title 'fix(auth): reject expired tokens [SECT-123]' --rawfile message "$RUN/body.md" '{sha:$sha,merge_method:$method,commit_title:$title,commit_message:$message}' > "$RUN/merge.json"
gh api --hostname "$H" --method PUT "repos/$R/pulls/$I/merge" --input "$RUN/merge.json" --jq '{merged, sha}'
```

```bash
# Auto-merge MERGES AT ONCE if nothing required is outstanding, even with optional checks
# failing. Use it only with permission to merge and after every check above:
gh pr merge "$I" --repo "$H/$R" --auto --"$METHOD" --match-head-commit "$HEAD_OID"
gh pr merge "$I" --repo "$H/$R" --disable-auto
```

- Dismissing someone's review needs explicit permission:

```bash
jq -n --rawfile message "$RUN/body.md" '{message:$message}' > "$RUN/dismiss.json"
gh api --hostname "$H" --method PUT "repos/$R/pulls/$I/reviews/$REVIEW_ID/dismissals" --input "$RUN/dismiss.json" --jq '{id, state}'
```

## Merge queue commands

- If the base branch requires a queue, add the pull request to it rather than bypassing. The queue tests it on top of those ahead, so head checks are not the final result. `PR_NODE_ID` is `node_id`.

```bash
jq -n --rawfile query "$SKILL/assets/graphql/github/queue-add.graphql" --arg id "$PR_NODE_ID" --arg sha "$HEAD_OID" '{query:$query,variables:{pullRequestId:$id,expectedHeadOid:$sha}}' > "$RUN/queue-add.json"
gh api --hostname "$H" --method POST graphql --input "$RUN/queue-add.json" > "$RUN/queue-add-result.json"
jq -e '(.errors // [] | length) == 0 and .data.enqueuePullRequest.mergeQueueEntry != null' "$RUN/queue-add-result.json"
```

```bash
# Remove from the queue:
jq -n --rawfile query "$SKILL/assets/graphql/github/queue-remove.graphql" --arg id "$PR_NODE_ID" '{query:$query,variables:{id:$id}}' > "$RUN/queue-remove.json"
gh api --hostname "$H" --method POST graphql --input "$RUN/queue-remove.json"
```
