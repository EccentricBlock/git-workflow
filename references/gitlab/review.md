# GitLab notes, discussions and drafts

## Contents

- [Feedback resources](#feedback-resources)
- [Collect context](#collect-context)
- [General comments](#general-comments)
- [Inline comments](#inline-comments)
- [Replies and resolution](#replies-and-resolution)
- [Draft reviews](#draft-reviews)
- [Commit comments](#commit-comments)

Review method and reporting: ../shared/review.md. Post only when the request includes posting. A line starting with `/` in any note runs as a command: put it in a code block.

## Feedback resources

| Resource | Notes |
| --- | --- |
| Note | A comment; may or may not be resolvable |
| Discussion | A thread of notes with a string ID; replies go to it |
| Inline discussion | A discussion with a position in the diff |
| Draft note | Visible only to you until published |
| Commit comment | Separate from merge request threads |

- Note IDs and discussion IDs are different.

## Collect context

```bash
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I" | jq '{title, description, state, draft, sha, diff_refs}' > "$RUN/review-mr.json"
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/versions" --field per_page=100 --field page=1 > "$RUN/versions.json"
VERSION_ID=$(jq -er --arg head "$HEAD_OID" '[.[] | select(.head_commit_sha == $head)][0].id' "$RUN/versions.json")
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/versions/$VERSION_ID" > "$RUN/review-version.json"
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/diffs" --field per_page=100 --field page=1 > "$RUN/diffs-page-1.json"
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/discussions" --field per_page=100 --field page=1 | jq 'map({id, notes: [.notes[] | {id, body, resolvable, resolved, author: .author.username}]})'
```

- Check `overflow`, `collapsed`, `too_large` and binary files, and collect further pages.

### Run the change locally

- Fetch the head into its own ref and check it out in a detached worktree; your branch is untouched and forks work too. Read the code before running its tests, hooks or build scripts.

```bash
git -C "$REPO" fetch --no-tags origin "+refs/merge-requests/$I/head:refs/remotes/review/$I"
git -C "$REPO" rev-parse refs/remotes/review/$I
git -C "$ROOT" worktree add --detach "$ROOT/.worktrees/review-$I" "refs/remotes/review/$I"
```

- The SHA must equal the head under review. `ROOT` and the ignore rule are set up as in SKILL.md, Worktrees. Afterwards: `git -C "$ROOT" worktree remove "$ROOT/.worktrees/review-$I"`.

## General comments

- For a status you will update, include a marker such as `<!-- review:task-123 -->`, and before updating check marker **and author**. Never overwrite a person's note.
- A plain status should not block merging: use the notes endpoint or `--resolvable=false`.

```bash
glab mr note create "$I" --repo "https://$H/$PROJECT" --resolvable=false < "$RUN/body.md"
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/notes" --input "$RUN/body.json" | jq '{id}'
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/notes" --field per_page=100 --field page=1 > "$RUN/notes-page-1.json"
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/notes/$N" | jq '{id, body, author: .author.username}'
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I/notes/$N" --input "$RUN/body.json" | jq '{id}'
```

```bash
glab api --hostname "$H" --method DELETE "projects/$P/merge_requests/$I/notes/$N"
```

## Inline comments

- For an added line you can see in the diff, the CLI is enough. It targets the latest diff, so check the head first and the returned position after.

```bash
glab mr note create "$I" --repo "https://$H/$PROJECT" --file src/example.py --line 42 < "$RUN/body.md"
glab mr note create "$I" --repo "https://$H/$PROJECT" --file src/example.py --old-line 42 < "$RUN/body.md"
```

- To pin the exact version, or for unchanged lines and renames, build the position with `inline-position` (../shared/helper-contracts.md):

```bash
jq -e '.status == "success" and .result.position_type == "text"' "$RUN/position-result.json"
jq -n --rawfile body "$RUN/body.md" --slurpfile position "$RUN/position-result.json" '{body:$body,position:$position[0].result}' > "$RUN/inline.json"
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/discussions" --input "$RUN/inline.json" | jq '{id, note: .notes[0].id}'
```

- If the position is rejected, ask before posting a general comment instead.

## Replies and resolution

- After fixing something, reply with the commit that fixes it. Resolve only threads you opened, or when the user says to. `D` is the discussion ID.

```bash
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/discussions/$D" | jq '{id, notes: [.notes[] | {id, body, resolved}]}'
glab mr note create "$I" --repo "https://$H/$PROJECT" --reply "$D" < "$RUN/body.md"
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/discussions/$D/notes" --input "$RUN/body.json" | jq '{id}'
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/discussions" --input "$RUN/body.json" | jq '{id}'
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I/discussions/$D" --field resolved=true | jq '{id}'
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I/discussions/$D" --field resolved=false | jq '{id}'
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I/discussions/$D/notes/$N" --input "$RUN/body.json" | jq '{id}'
```

```bash
glab api --hostname "$H" --method DELETE "projects/$P/merge_requests/$I/discussions/$D/notes/$N"
```

## Draft reviews

- List your drafts before adding or publishing. Bulk publish sends **all** of them, including ones you did not create now: ask first if any exist.

```bash
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/draft_notes" --field per_page=100 --field page=1
jq -n --rawfile note "$RUN/body.md" '{note:$note}' > "$RUN/draft.json"
jq -e '.status == "success"' "$RUN/position-result.json" && jq --slurpfile position "$RUN/position-result.json" '. + {position:$position[0].result}' "$RUN/draft.json" > "$RUN/inline-draft.json"
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/draft_notes" --input "$RUN/inline-draft.json" | jq '{id}'
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/draft_notes/$DRAFT_ID" | jq '{id, note}'
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I/draft_notes/$DRAFT_ID" --input "$RUN/draft.json" | jq '{id}'
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I/draft_notes/$DRAFT_ID/publish"
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/draft_notes/bulk_publish"
```

```bash
glab api --hostname "$H" --method DELETE "projects/$P/merge_requests/$I/draft_notes/$DRAFT_ID"
```

## Commit comments

- Use the source project and full SHA; these do not resolve merge request threads.

```bash
glab api --hostname "$H" --method GET "projects/$SOURCE_P/repository/commits/$HEAD_OID/comments" --field per_page=100 --field page=1
jq -n --rawfile note "$RUN/body.md" '{note:$note,path:"src/example.py",line:42,line_type:"new"}' > "$RUN/commit-note.json"
glab api --hostname "$H" --method POST "projects/$SOURCE_P/repository/commits/$HEAD_OID/comments" --input "$RUN/commit-note.json" | jq '{line, path}'
```
