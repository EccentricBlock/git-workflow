# GitHub Actions, checks and statuses

For “is CI passing?” start with SKILL.md. Here: why it failed, reruns and configuration.

## Identify what ran

- Results attach to the head SHA from two sources: check runs (Actions and apps) and commit statuses (other services). Read both.
- A `pull_request` run tests a temporary merge of head and base; a merge queue tests a queue commit.
- A required check that never started appears in no list: compare with the branch rules.
- A `continue-on-error` job can fail while its run succeeds. A skipped job can satisfy a rule without running. The same name can appear twice on one commit.

## Diagnose and operate

- To explain a failure: find the failed job, read the end of its log, say what failed and why.
- Rerun only when asked, or for a clear infrastructure fault you report. A rerun keeps the original commit and workflow file.
- A dispatch can deploy: check what the workflow does first.

## Logs and artifacts

- Save to a file and read the failing part. Newer `gh` needs `--allow-escape-sequences` for logs with terminal codes; omit it on versions without the flag.
- For Actions, a check run's `id` is the job ID `J`.

```bash
gh run view "$Q" --repo "$H/$R" --log-failed > "$RUN/failed.txt"
tail -n 100 "$RUN/failed.txt"
gh api --hostname "$H" --method GET "repos/$R/actions/jobs/$J/logs" --allow-escape-sequences > "$RUN/job-log.txt"
gh api --hostname "$H" --method GET "repos/$R/actions/runs/$Q/artifacts" --field per_page=100 --field page=1 --jq '.artifacts | map({id, name, size_in_bytes, expired})'
```

- Download artifacts only when needed. List the entries before extracting, into a new empty directory, and never run them.

```bash
gh api --hostname "$H" --method GET "repos/$R/actions/artifacts/$ARTIFACT_ID/zip" --allow-escape-sequences > "$RUN/artifacts.zip"
python3 -m zipfile --list "$RUN/artifacts.zip"
```

## Select and inspect

- `gh pr checks` exits 1 on failure and 8 while pending, but with `--json` it exits 0 regardless: judge the `bucket` values. Do not use `--watch`.

```bash
gh pr checks "$I" --repo "$H/$R" --json name,state,bucket,workflow,event
gh run list --repo "$H/$R" --commit "$HEAD_OID" --json databaseId,name,event,status,conclusion,attempt
gh api --hostname "$H" --method GET "repos/$R/commits/$HEAD_OID/check-runs" --field per_page=100 --field page=1 > "$RUN/check-runs.json"
jq -er '.check_runs | if length == 0 then error("no check runs") else map({id,name,status,conclusion}) end' "$RUN/check-runs.json"
gh api --hostname "$H" --method GET "repos/$R/commits/$HEAD_OID/status" --field per_page=100 --field page=1 --jq '.statuses | map({context, state})'
gh api --hostname "$H" --method GET "repos/$R/actions/runs" --raw-field head_sha="$HEAD_OID" --field per_page=100 --field page=1 --jq '.workflow_runs | map({id, name, event, status, conclusion})'
gh api --hostname "$H" --method GET "repos/$R/actions/runs/$Q" > "$RUN/run.json"
jq -er '.status | select(type == "string" and length > 0)' "$RUN/run.json"
gh api --hostname "$H" --method GET "repos/$R/actions/runs/$Q/jobs" --raw-field filter=all --field per_page=100 --field page=1 --jq '.jobs | map({id, name, conclusion})'
gh api --hostname "$H" --method GET "repos/$R/actions/jobs/$J" --jq '{id, name, conclusion, steps: [.steps[] | select(.conclusion == "failure") | .name]}'
# Required checks on the target branch:
gh api --hostname "$H" --method GET "repos/$R/rules/branches/$TARGET_BRANCH" --jq 'map(select(.type == "required_status_checks"))'
gh api --hostname "$H" --method GET "repos/$R/branches/$TARGET_BRANCH" --jq '.protection.required_status_checks'
```

## Author and check configuration

- Read `.github/workflows/`, reusable actions, triggers, permissions, environments and caches before editing.
- Grant the narrowest `permissions`; pin third-party actions to a commit SHA if the project does.
- `pull_request_target` and `workflow_run` run with the base repository's secrets: never check out and run a fork's code there.
- There is no server lint: review the YAML, use a checker only if the project has one, and confirm with a run. `workflow_dispatch` works once the workflow is on the default branch.

```bash
gh api --hostname "$H" --method GET "repos/$R/actions/workflows" --field per_page=100 --field page=1 --jq '.workflows | map({id, name, path})'
gh workflow view "$WORKFLOW" --repo "$H/$R" --ref "$BRANCH" --yaml
git -C "$REPO" diff --no-ext-diff --no-textconv -- .github/workflows
```

## Run, retry, cancel and approve

```bash
jq -n --arg ref "$BRANCH" '{ref:$ref}' > "$RUN/dispatch.json"
gh api --hostname "$H" --method POST "repos/$R/actions/workflows/$WORKFLOW/dispatches" --input "$RUN/dispatch.json"
gh api --hostname "$H" --method POST "repos/$R/actions/runs/$Q/rerun"
gh api --hostname "$H" --method POST "repos/$R/actions/runs/$Q/rerun-failed-jobs"
gh api --hostname "$H" --method POST "repos/$R/actions/jobs/$J/rerun"
gh api --hostname "$H" --method POST "repos/$R/actions/runs/$Q/cancel"
```

- A dispatch may return nothing: find your run by workflow, branch, account and time.
- Approving a fork's run or a deployment lets code execute with access; do it only when asked, after reading that head. Fork-run approval is absent from Enterprise Server's API.

```bash
gh api --hostname "$H" --method POST "repos/$R/actions/runs/$Q/approve"
gh api --hostname "$H" --method GET "repos/$R/actions/runs/$Q/pending_deployments" --jq 'map({environment: .environment.name, id: .environment.id})'
jq -n --argjson environment "$ENVIRONMENT_ID" --rawfile comment "$RUN/body.md" '{environment_ids:[$environment],state:"approved",comment:$comment}' > "$RUN/deployment.json"
gh api --hostname "$H" --method POST "repos/$R/actions/runs/$Q/pending_deployments" --input "$RUN/deployment.json"
```
