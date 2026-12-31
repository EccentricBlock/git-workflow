# Command conventions

## Setup for examples

- Use Bash for the fenced command examples. They illustrate separate actions, not one script to run from top to bottom.
- Bind values from verified context. `P` is a numeric project ID; `I` is an MR/issue IID only in its named domain. `G` is a numeric group ID; `Q` a pipeline ID; `J` a job ID.
- Use a private directory outside the repository for request bodies and responses. Keep its path for recovery; remove only known disposable files after verification.
- Install/check dependencies with environment.md. `jq` prepares literal JSON; Python helpers use the standard library.

```bash
SKILL=/absolute/path/to/gitlab-workflows
REPO=/absolute/path/to/repository
H=gitlab.example.org
P=123
I=42
G=456
Q=900
J=901
umask 077
RUN=$(mktemp -d /tmp/gitlab-workflow.XXXXXXXX)
export GLAB_NO_PROMPT=1 GLAB_CHECK_UPDATE=false GIT_TERMINAL_PROMPT=0
```

## Literal content

- Write prose with a quoted heredoc or a file API. Select a delimiter absent from the content.
- Do not interpolate repository text into shell source or GraphQL source. Pass it as a JSON value.
- Use `--hostname`, `--method` and JSON `--input` for REST/GraphQL calls. `--field` can change the default HTTP method; never rely on that default.
- Use `--raw-field` for literal GET query values; glab encodes them. Use numeric IDs or percent-encode a full path component, including `/` in nested namespaces.
- `--raw-field 'body=@file'` sends literal text. Use `jq --rawfile` and `--input` to send file contents without type/file inference.

```bash
cat > "$RUN/body.md" <<'GITLAB_BODY_END'
Check `client_name` and literal $(command) text.
GITLAB_BODY_END
jq -n --rawfile body "$RUN/body.md" '{body:$body}' > "$RUN/body.json"
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/notes" --input "$RUN/body.json" > "$RUN/posted.json"
# After validating the returned numeric note ID, read it back:
N=$(jq -er '.id | select(type == "number" and . > 0)' "$RUN/posted.json")
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/notes/$N" > "$RUN/verified.json"
jq -e --rawfile body "$RUN/body.md" '.body == $body' "$RUN/verified.json"
```

- The write above needs posting authority, the correct MR and a checked body. Also verify returned author/identity; body equality alone is insufficient.
- For CLI subcommands use the full `--repo "https://$H/group/project"`. Do not change shared remote_alias/config to steer one operation.

## Bounds and completeness

- Use runner deadlines and stdout/stderr byte limits: 30 seconds and 2 MiB per metadata call by default; at most 20 pages/2,000 items per collection. Stop and report partial coverage at a bound.
- These shell examples do not impose byte limits themselves. Execute through the host's bounded process runner. For an ad-hoc shell lacking that facility, narrow queries or use a reviewed bounded runner before fetching logs/large diffs.
- Request `per_page=100&page=1`, then advance one page at a time within the budget. Stop on an empty/short page or a verified terminal pagination header. A full final page needs another request; do not assume completeness.
- Detect repeated IDs/pages. Moving collections need recollection or a partial-result report. Advanced-search server caps can end pagination before all matches; narrow the query.
- Avoid unbounded `--paginate`, `--live` and `--wait` in agent runs. GLQL/GraphQL use explicit cursors, not REST page numbers.
- Check process failure before parsing a file. A successful HTTP response still needs resource/field checks. GraphQL requires both top-level and mutation `errors` checks; GLQL requires `success=true` and no error.
- Keep raw error/log content private. Do not enable HTTP debug to diagnose authentication.

## Compatibility

- Use the documented examples as the first choice. Probe `--help` only if the installed version rejects a flag or a feature is version-sensitive.
- Prefer the explicit REST/GraphQL alternative in the domain reference when a convenience command is unavailable.
- An absent API/field, denied access or unsupported edition blocks that action. Never substitute a different host, item type, diff revision or pipeline.
- A successful help/schema query establishes interface availability, not live correctness or authority.

## Action locations

| Action family | Complete commands |
| --- | --- |
| Setup/auth/identity | environment.md |
| Read and offline helper actions | helper-contracts.md |
| Local worktree actions | worktree-lifecycle.md, integration.md, recovery.md |
| Stage/commit/push/manual Git | repository-and-git.md, commit-messages.md, conflict-resolution.md, recovery.md |
| MR lifecycle/review/comments | merge-requests.md, merge-request-review.md, discussions.md |
| CI configuration/pipeline/jobs | pipelines.md |
| REST search/GLQL | search.md, glql.md |
| Issue/work-item/epic writes | work-items.md |
