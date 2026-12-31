# GitHub comments, reviews and threads

## Contents

- [Feedback resources](#feedback-resources)
- [Collect context](#collect-context)
- [General comments](#general-comments)
- [Inline comments](#inline-comments)
- [Replies and resolution](#replies-and-resolution)
- [Draft reviews](#draft-reviews)
- [Commit comments](#commit-comments)

- Load for publication, replies, resolution, pending reviews or inline comments. Review method: ../shared/review.md.

## Feedback resources

| Resource | Address | Semantics |
| --- | --- | --- |
| Conversation comment | repository + issue comment ID | Not resolvable; lives under `issues/` endpoints |
| Review | pull request + review ID | A verdict: COMMENT, APPROVE or REQUEST_CHANGES, with a body and inline comments |
| Review comment | repository + review comment ID | Anchored to a diff line; replies form a thread |
| Review thread | GraphQL node ID | Holds resolved state; only GraphQL exposes and changes it |
| Commit comment | repository + commit comment ID | Not part of a pull request thread |

- Never confuse comment, review and thread IDs.
- Prepare the exact body and publication scope. Send UTF-8 JSON through a private file with `gh api --method METHOD --input FILE` and an explicit host.
- A REQUEST_CHANGES review blocks merging under many rulesets. Use COMMENT unless a blocking verdict is authorized.

## Collect context

- Follow ../shared/review.md for scope and method. `change-state` omits descriptions, comment bodies and patch content, so collect them separately.

```bash
gh api --hostname "$H" --method GET "repos/$R/pulls/$I" > "$RUN/review-pr.json"
gh api --hostname "$H" --method GET "repos/$R/pulls/$I/files" --field per_page=100 --field page=1 > "$RUN/files-page-1.json"
gh api --hostname "$H" --method GET "repos/$R/pulls/$I/comments" --field per_page=100 --field page=1 > "$RUN/review-comments-page-1.json"
gh api --hostname "$H" --method GET "repos/$R/issues/$I/comments" --field per_page=100 --field page=1 > "$RUN/comments-page-1.json"
jq -n --rawfile query "$SKILL/assets/graphql/github/review-threads.graphql" --arg owner "${R%/*}" --arg name "${R#*/}" --argjson number "$I" '{query:$query,variables:{owner:$owner,name:$name,number:$number}}' > "$RUN/threads-request.json"
gh api --hostname "$H" --method POST graphql --input "$RUN/threads-request.json" > "$RUN/threads.json"
jq -e '(.errors // [] | length) == 0 and .data.repository.pullRequest != null' "$RUN/threads.json"
```

- Collect remaining pages within declared bounds; follow `endCursor` through `variables.after` for threads.
- The files list stops at 3,000 files, and GitHub omits `patch` for binary or very large files. Read those from Git and report anything unreviewed.
- Confirm the head SHA is the same across the pull request, files and threads.

## General comments

- Use POST `repos/R/issues/I/comments` with `{body: ...}`. For repeat status updates include a stable, task-specific marker. Enumerate all comment pages and validate the marker **and actor ID** before update.
- Zero matches after a timed-out POST is inconclusive; bounded requery and human reconciliation are safer than duplicate publication. Multiple matches are a conflict. Never overwrite a person's comment even if it contains a copied marker.
- `note-reconcile` with `forge: github` returns `already_present`, `update_candidate` or `absent_not_proof_of_failed_write`; it never publishes. Delete only with explicit deletion scope.
- Set `N` from the exact comment ID. Construct `body.json` as shown in ../shared/command-conventions.md.

```bash
gh api --hostname "$H" --method GET "repos/$R/issues/$I/comments" --field per_page=100 --field page=1
gh api --hostname "$H" --method GET "repos/$R/issues/comments/$N"
gh api --hostname "$H" --method POST "repos/$R/issues/$I/comments" --input "$RUN/body.json"
gh api --hostname "$H" --method PATCH "repos/$R/issues/comments/$N" --input "$RUN/body.json"
gh api --hostname "$H" --method DELETE "repos/$R/issues/comments/$N"
gh pr comment "$I" --repo "$H/$R" --body-file "$RUN/body.md"
```

## Inline comments

- A comment needs `commit_id`, `path`, `line` and `side`: `RIGHT` for added or context lines, `LEFT` for deleted lines. The line must be inside a diff hunk.
- Use `inline-position` with the file's entry from `pulls/I/files` and the head SHA it was read at (../shared/helper-contracts.md). Reject a blocked result; check the head again before publishing.
- Multi-line comments add `start_line` and `start_side`; the helper checks single lines only, so verify both ends.
- Each standalone comment sends a notification. For several findings submit one review.

```bash
jq -e '.status == "success" and .result.side != null' "$RUN/position-result.json"
jq -n --rawfile body "$RUN/body.md" --slurpfile position "$RUN/position-result.json" '$position[0].result + {body:$body}' > "$RUN/inline.json"
gh api --hostname "$H" --method POST "repos/$R/pulls/$I/comments" --input "$RUN/inline.json"
gh api --hostname "$H" --method GET "repos/$R/pulls/comments/$N"
gh api --hostname "$H" --method PATCH "repos/$R/pulls/comments/$N" --input "$RUN/body.json"
gh api --hostname "$H" --method DELETE "repos/$R/pulls/comments/$N"
```

- A comment on a superseded line is shown as outdated. Report that; it is not a current review.

## Replies and resolution

- Reply to the thread's first comment (`N`). `THREAD_ID` is the GraphQL node ID from the thread query or `change-state`.
- Resolve or reopen only with delegated authority. Fixing code does not authorize resolving a person's substantive thread; report the fix and leave resolution to the reviewer.

```bash
gh api --hostname "$H" --method POST "repos/$R/pulls/$I/comments/$N/replies" --input "$RUN/body.json"
jq -n --rawfile query "$SKILL/assets/graphql/github/thread-resolve.graphql" --arg id "$THREAD_ID" '{query:$query,variables:{threadId:$id}}' > "$RUN/resolve.json"
gh api --hostname "$H" --method POST graphql --input "$RUN/resolve.json" > "$RUN/resolve-result.json"
jq -e '(.errors // [] | length) == 0 and .data.resolveReviewThread.thread.isResolved == true' "$RUN/resolve-result.json"
jq -n --rawfile query "$SKILL/assets/graphql/github/thread-unresolve.graphql" --arg id "$THREAD_ID" '{query:$query,variables:{threadId:$id}}' > "$RUN/unresolve.json"
gh api --hostname "$H" --method POST graphql --input "$RUN/unresolve.json" > "$RUN/unresolve-result.json"
jq -e '(.errors // [] | length) == 0 and .data.unresolveReviewThread.thread.isResolved == false' "$RUN/unresolve-result.json"
```

## Draft reviews

- A review created without `event` is PENDING and visible only to its author. Each user has at most one pending review per pull request: list first, and never submit or delete findings you did not create.
- Submitting publishes every comment in that pending review and needs that full scope.

```bash
gh api --hostname "$H" --method GET "repos/$R/pulls/$I/reviews" --field per_page=100 --field page=1
jq -n --arg sha "$HEAD_OID" --rawfile body "$RUN/body.md" --slurpfile position "$RUN/position-result.json" '{commit_id:$sha,comments:[($position[0].result|{path,line,side}) + {body:$body}]}' > "$RUN/pending-review.json"
gh api --hostname "$H" --method POST "repos/$R/pulls/$I/reviews" --input "$RUN/pending-review.json" > "$RUN/pending-result.json"
gh api --hostname "$H" --method GET "repos/$R/pulls/$I/reviews/$REVIEW_ID/comments" --field per_page=100 --field page=1
jq -n --rawfile body "$RUN/body.md" '{body:$body,event:"COMMENT"}' > "$RUN/submit-review.json"
gh api --hostname "$H" --method POST "repos/$R/pulls/$I/reviews/$REVIEW_ID/events" --input "$RUN/submit-review.json"
gh api --hostname "$H" --method DELETE "repos/$R/pulls/$I/reviews/$REVIEW_ID"
```

- The delete call discards a pending review only. A submitted review cannot be deleted.

## Commit comments

- Commit comments are separate from pull request threads and do not resolve them. `path` plus `position` (the offset within that commit's diff, not a file line) anchor one to a change; omit both for a whole-commit comment.

```bash
gh api --hostname "$H" --method GET "repos/$R/commits/$HEAD_OID/comments" --field per_page=100 --field page=1
gh api --hostname "$H" --method POST "repos/$R/commits/$HEAD_OID/comments" --input "$RUN/body.json"
```
