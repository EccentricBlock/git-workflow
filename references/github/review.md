# GitHub review comments and threads

## Contents

- [Feedback resources](#feedback-resources)
- [Collect context](#collect-context)
- [General comments](#general-comments)
- [Inline comments](#inline-comments)
- [Replies and resolution](#replies-and-resolution)
- [Draft reviews](#draft-reviews)
- [Commit comments](#commit-comments)

Review method and reporting: ../shared/review.md. Post only when the request includes posting.

## Feedback resources

| Resource | Notes |
| --- | --- |
| Conversation comment (`issues/` endpoints) | Cannot be resolved |
| Review | A verdict: COMMENT, APPROVE or REQUEST_CHANGES, with inline comments |
| Review comment | Attached to a diff line; replies form a thread |
| Review thread | Has the resolved flag; only GraphQL reads or changes it |
| Commit comment | Separate from pull request threads |

- REQUEST_CHANGES blocks merging under many rules: use COMMENT unless a blocking verdict was asked for.

## Collect context

```bash
gh api --hostname "$H" --method GET "repos/$R/pulls/$I" --jq '{title, body, state, draft, head: .head.sha, base: .base.ref}' > "$RUN/review-pr.json"
gh api --hostname "$H" --method GET "repos/$R/pulls/$I/files" --field per_page=100 --field page=1 > "$RUN/files-page-1.json"
gh api --hostname "$H" --method GET "repos/$R/pulls/$I/comments" --field per_page=100 --field page=1 --jq 'map({id, path, line, user: .user.login, body, in_reply_to_id})'
gh api --hostname "$H" --method GET "repos/$R/issues/$I/comments" --field per_page=100 --field page=1 --jq 'map({id, user: .user.login, body})'
jq -n --rawfile query "$SKILL/assets/graphql/github/review-threads.graphql" --arg owner "${R%/*}" --arg name "${R#*/}" --argjson number "$I" '{query:$query,variables:{owner:$owner,name:$name,number:$number}}' > "$RUN/threads-request.json"
gh api --hostname "$H" --method POST graphql --input "$RUN/threads-request.json" > "$RUN/threads.json"
jq -e '(.errors // [] | length) == 0 and .data.repository.pullRequest != null' "$RUN/threads.json"
```

- Follow `endCursor` through `variables.after` for more threads. The files list stops at 3,000 files and omits `patch` for binary or very large ones: read those with Git.
- The files response has no SHA: re-read the pull request afterwards and require the same head.

### Run the change locally

- Fetch the head into its own ref and check it out in a detached worktree; your branch is untouched and forks work too. Read the code before running its tests, hooks or build scripts.

```bash
git -C "$REPO" fetch --no-tags origin "+refs/pull/$I/head:refs/remotes/review/$I"
git -C "$REPO" rev-parse refs/remotes/review/$I
git -C "$ROOT" worktree add --detach "$ROOT/.worktrees/review-$I" "refs/remotes/review/$I"
```

- The SHA must equal the head under review. `ROOT` and the ignore rule are set up as in SKILL.md, Worktrees. Afterwards: `git -C "$ROOT" worktree remove "$ROOT/.worktrees/review-$I"`.

## General comments

- For a status you will update, include a marker such as `<!-- review:task-123 -->`, and before updating check marker **and author**. Never overwrite a person's comment.

```bash
gh pr comment "$I" --repo "$H/$R" --body-file "$RUN/body.md"
gh api --hostname "$H" --method POST "repos/$R/issues/$I/comments" --input "$RUN/body.json" --jq '{id, html_url}'
gh api --hostname "$H" --method GET "repos/$R/issues/$I/comments" --field per_page=100 --field page=1 > "$RUN/notes-page-1.json"
gh api --hostname "$H" --method GET "repos/$R/issues/comments/$N" --jq '{id, user: .user.login, body}'
gh api --hostname "$H" --method PATCH "repos/$R/issues/comments/$N" --input "$RUN/body.json" --jq '{id}'
```

```bash
gh api --hostname "$H" --method DELETE "repos/$R/issues/comments/$N"
```

## Inline comments

- For a line you can see in the diff, post it directly. `side` is `RIGHT` for added or unchanged lines, `LEFT` for removed ones; the line must be inside a hunk.

```bash
jq -n --arg sha "$HEAD_OID" --arg path "$FILE_PATH" --argjson line 42 --rawfile body "$RUN/body.md" '{commit_id:$sha,path:$path,line:$line,side:"RIGHT",body:$body}' > "$RUN/inline.json"
gh api --hostname "$H" --method POST "repos/$R/pulls/$I/comments" --input "$RUN/inline.json" --jq '{id, path, line}'
```

- When unsure (renames, removed or unchanged lines), check the position with `inline-position` (../shared/helper-contracts.md) first:

```bash
jq -e '.status == "success" and .result.side != null' "$RUN/position-result.json"
jq -n --rawfile body "$RUN/body.md" --slurpfile position "$RUN/position-result.json" '$position[0].result + {body:$body}' > "$RUN/inline.json"
```

- `start_line` and `start_side` make a multi-line comment. For several findings submit one review instead of separate comments.

```bash
gh api --hostname "$H" --method GET "repos/$R/pulls/comments/$N" --jq '{id, path, line, body}'
gh api --hostname "$H" --method PATCH "repos/$R/pulls/comments/$N" --input "$RUN/body.json" --jq '{id}'
```

```bash
gh api --hostname "$H" --method DELETE "repos/$R/pulls/comments/$N"
```

## Replies and resolution

- Reply to the thread's first comment (`N`). `THREAD_ID` comes from the thread query or `change-state`.
- After fixing something, reply with the commit that fixes it. Resolve only threads you opened, or when the user says to.

```bash
gh api --hostname "$H" --method POST "repos/$R/pulls/$I/comments/$N/replies" --input "$RUN/body.json" --jq '{id}'
jq -n --rawfile query "$SKILL/assets/graphql/github/thread-resolve.graphql" --arg id "$THREAD_ID" '{query:$query,variables:{threadId:$id}}' > "$RUN/resolve.json"
gh api --hostname "$H" --method POST graphql --input "$RUN/resolve.json" > "$RUN/resolve-result.json"
jq -e '(.errors // [] | length) == 0 and .data.resolveReviewThread.thread.isResolved == true' "$RUN/resolve-result.json"
```

```bash
jq -n --rawfile query "$SKILL/assets/graphql/github/thread-unresolve.graphql" --arg id "$THREAD_ID" '{query:$query,variables:{threadId:$id}}' > "$RUN/unresolve.json"
gh api --hostname "$H" --method POST graphql --input "$RUN/unresolve.json" > "$RUN/unresolve-result.json"
jq -e '(.errors // [] | length) == 0 and .data.unresolveReviewThread.thread.isResolved == false' "$RUN/unresolve-result.json"
```

## Draft reviews

- A review created without `event` is pending and visible only to you. One pending review per user: list first, and do not submit or delete comments you did not write.
- Submitting publishes all of its comments.

```bash
gh api --hostname "$H" --method GET "repos/$R/pulls/$I/reviews" --field per_page=100 --field page=1 --jq 'map({id, state, user: .user.login})'
jq -n --arg sha "$HEAD_OID" --arg path "$FILE_PATH" --rawfile body "$RUN/body.md" '{commit_id:$sha,comments:[{path:$path,line:42,side:"RIGHT",body:$body}]}' > "$RUN/pending-review.json"
gh api --hostname "$H" --method POST "repos/$R/pulls/$I/reviews" --input "$RUN/pending-review.json" > "$RUN/pending-result.json"
gh api --hostname "$H" --method GET "repos/$R/pulls/$I/reviews/$REVIEW_ID/comments" --field per_page=100 --field page=1 --jq 'map({id, path, body})'
jq -n --rawfile body "$RUN/body.md" '{body:$body,event:"COMMENT"}' > "$RUN/submit-review.json"
gh api --hostname "$H" --method POST "repos/$R/pulls/$I/reviews/$REVIEW_ID/events" --input "$RUN/submit-review.json" --jq '{id, state}'
```

```bash
# Discards a pending review only:
gh api --hostname "$H" --method DELETE "repos/$R/pulls/$I/reviews/$REVIEW_ID" --jq '{id, state}'
```

## Commit comments

- `path` plus `position` (the offset in that commit's diff, not a file line) attach to a change; omit both to comment on the commit.

```bash
gh api --hostname "$H" --method GET "repos/$R/commits/$HEAD_OID/comments" --field per_page=100 --field page=1 --jq 'map({id, path, body})'
gh api --hostname "$H" --method POST "repos/$R/commits/$HEAD_OID/comments" --input "$RUN/body.json" --jq '{id}'
```
