# GitLab notes, discussions and review feedback

## Contents

- [Feedback resources](#feedback-resources)
- [Collect context](#collect-context)
- [General comments](#general-comments)
- [Inline comments](#inline-comments)
- [Replies and resolution](#replies-and-resolution)
- [Draft reviews](#draft-reviews)
- [Commit comments](#commit-comments)

- Load for publication, replies, resolution, draft review or inline comments. Review method: ../shared/review.md.

## Feedback resources

| Resource | Address | Semantics |
| --- | --- | --- |
| General MR note | target project + MR IID + numeric note ID | Overall/status feedback; use Notes API |
| Discussion | target project + MR IID + string discussion ID | Thread with notes; replies use discussion ID |
| Inline discussion | discussion plus exact diff position | Review changed text using current diff refs |
| Commit comment | source project + full commit SHA | Not interchangeable with an MR thread |
| Draft review note | target project + MR IID + draft ID | Unpublished until an explicit publish operation |

- Use the command examples below. New note subcommands may be experimental; `note create` can default to a resolvable discussion. For status messages prefer Notes API, or probe `--resolvable=false`. Do not silently turn status noise into blocking review threads.
- Never confuse note and discussion IDs.

- Prepare exact body and publication scope. Send UTF-8 JSON through a private 0600 file and `glab api --method METHOD --input FILE` with explicit host. Avoid shell interpolation and `-f body=@...` assumptions. Bodies beginning `@`, containing backticks, `$()` or newlines must remain literal.
- API body shape belongs to the endpoint, not the CLI's guessed nested-field syntax.

## Collect context

- Follow ../shared/review.md for scope and method. `change-state` omits descriptions and patch content, so collect them separately.

```bash
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I" > "$RUN/review-mr.json"
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/versions" --field per_page=100 --field page=1 > "$RUN/versions.json"
# Set VERSION_ID from the current version and confirm its head matches the MR:
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/versions/$VERSION_ID" > "$RUN/review-version.json"
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/diffs" --field per_page=100 --field page=1 > "$RUN/diffs-page-1.json"
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/discussions" --field per_page=100 --field page=1 > "$RUN/discussions-page-1.json"
```

- Collect remaining pages within declared bounds. Check `overflow`, `collapsed`, `too_large`, binary files and truncation.

## General comments

- Use POST `projects/P/merge_requests/I/notes` with `{body: ...}`. For repeat status updates include a stable, task-specific marker. Enumerate all note pages and validate the marker **and actor ID** before update.
- Zero matches after a timed-out POST is inconclusive; bounded requery and human reconciliation are safer than blind duplicate publication. Multiple matches are a conflict. Never overwrite a human's note even if it contains a copied marker. A marker is not authentication.

- `note-reconcile` returns `already_present`, `update_candidate` or `absent_not_proof_of_failed_write`; it never publishes or grants authority. PUT a known owned note only after comparing its current body to the before-state. DELETE only with explicit deletion scope; preservation/audit rules may disallow it. Verify result by ID/body/author.
- Deleting a note is not guaranteed recoverable.

- Set `N` from the exact numeric note ID. Check ownership, current content and publication authority before writes. Construct `body.json` as shown in ../shared/command-conventions.md.

```bash
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/notes" --field per_page=100 --field page=1
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/notes/$N"
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/notes" --input "$RUN/body.json"
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I/notes/$N" --input "$RUN/body.json"
glab api --hostname "$H" --method DELETE "projects/$P/merge_requests/$I/notes/$N"
glab mr note create "$I" --repo "https://$H/$PROJECT" --resolvable=false < "$RUN/body.md"
```

## Inline comments

- Fetch latest MR diff version (versions API) and its complete diffs. Bind `base_commit_sha`, `start_commit_sha`, `head_commit_sha` to current MR `diff_refs` and source SHA. Do not combine a diff from one version with refs from another. Check no truncated/collapsed/too-large file.
- Use full old/new paths, including renames; local line number alone is not a position.

- For a text comment send `position_type: text`, `base_sha`, `start_sha`, `head_sha`, `old_path`, `new_path` plus `new_line` for additions, `old_line` for deletions, or both for unchanged context. `inline-position` verifies a single line against a complete API unified-diff record and exact refs.
- It rejects missing lines and incomplete hunks. Multiline ranges, image/binary diffs and legacy formats require a separately verified API payload; never invent a line_code.

- POST to discussions with `{body: ..., position: {...}}`. Refresh MR SHA/refs immediately before posting and inspect the returned position afterward. The API may accept a position that becomes outdated in a race: report it as outdated, not as a current review.
- No atomic source-SHA guard is claimed. A general comment fallback changes the placement/content; get any missing scope before publishing.

- Use ../shared/helper-contracts.md to prepare and run `inline-position`. Reject its blocked result; check the current diff SHA again before publishing.

```bash
jq -e '.status == "success" and .result.position_type == "text"' "$RUN/position-result.json"
jq -n --rawfile body "$RUN/body.md" --slurpfile position "$RUN/position-result.json" '{body:$body,position:$position[0].result}' > "$RUN/inline.json"
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/discussions" --input "$RUN/inline.json"
```

- The helper supports single text lines. A requested multiline/file/image comment requires the current deployment's supported placement contract; do not silently replace its placement. For a verified current text range, the CLI alternative is:

```bash
glab mr note create "$I" --repo "https://$H/$PROJECT" --file src/example.py --line 42:48 < "$RUN/body.md"
glab mr note create "$I" --repo "https://$H/$PROJECT" --file src/example.py --old-line 42 < "$RUN/body.md"
```

- These CLI calls target the latest diff and lack an expected-SHA condition. Refresh before, inspect the returned position afterward, and report races/outdated placement.

## Replies and resolution

- POST `.../discussions/D/notes` with body for replies. PUT `.../discussions/D` with boolean `resolved` for resolution/reopening. Verify D exists, is resolvable, and the actor has delegated authority. Fixing code does not authorize resolving a human's substantive review.
- Report the fix and leave resolution to the reviewer unless explicitly delegated. Re-read notes and resolution after the write.

- Set `D` from the complete discussion ID. Verify it exists, is resolvable and that resolution is delegated.

```bash
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/discussions" --field per_page=100 --field page=1
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/discussions/$D"
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/discussions" --input "$RUN/body.json"
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/discussions/$D/notes" --input "$RUN/body.json"
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I/discussions/$D/notes/$N" --input "$RUN/body.json"
glab api --hostname "$H" --method DELETE "projects/$P/merge_requests/$I/discussions/$D/notes/$N"
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I/discussions/$D" --field resolved=true
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I/discussions/$D" --field resolved=false
glab mr note create "$I" --repo "https://$H/$PROJECT" --reply "$D" < "$RUN/body.md"
```

- CLI duplicate suppression is not an idempotency guarantee. After an uncertain write reconcile exact actor, content, position and time; never retry from one absent read.

## Draft reviews

- Draft reviews: use the deployment's Draft Notes API or verified CLI, list existing drafts, preserve author ownership and distinguish save from publish. Publishing one draft uses its ID; bulk publish publishes **all** the actor's drafts in the MR and needs that full scope.
- Do not publish unrelated pending findings. Verify published note IDs and bodies; a timeout is an unknown write outcome.

```bash
# Read/list existing drafts before creating or publishing:
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/draft_notes" --field per_page=100 --field page=1
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/draft_notes/$N"
jq -n --rawfile note "$RUN/body.md" '{note:$note}' > "$RUN/draft.json"
# For an inline draft, add the same verified position as a position object:
jq --slurpfile position "$RUN/position-result.json" '. + {position:$position[0].result}' "$RUN/draft.json" > "$RUN/inline-draft.json"
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/draft_notes" --input "$RUN/inline-draft.json"
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I/draft_notes/$N" --input "$RUN/draft.json"
glab api --hostname "$H" --method DELETE "projects/$P/merge_requests/$I/draft_notes/$N"
glab api --hostname "$H" --method PUT "projects/$P/merge_requests/$I/draft_notes/$N/publish"
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/draft_notes/bulk_publish"
```

- Use `draft.json` for a general draft create. Bulk publish affects all current actor drafts in that MR; list and obtain that scope first.

## Commit comments

- For commit comments, choose the exact source project and full SHA; they are not MR threads and do not resolve them. Validate SHA, path and line_type from the commit diff and verify the result independently.

```bash
glab api --hostname "$H" --method GET "projects/$SOURCE_P/repository/commits/$HEAD_OID/comments" --field per_page=100 --field page=1
jq -n --rawfile note "$RUN/body.md" '{note:$note,path:"src/example.py",line:42,line_type:"new"}' > "$RUN/commit-note.json"
glab api --hostname "$H" --method POST "projects/$SOURCE_P/repository/commits/$HEAD_OID/comments" --input "$RUN/commit-note.json"
```
