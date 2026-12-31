# GitLab pipelines and jobs

For “is CI passing?” start with SKILL.md. Here: why it failed, reruns and configuration.

## Identify what ran

- Use the merge request's head pipeline, not the latest branch pipeline. A fork's pipeline may live in the fork.
- A merge request pipeline may test the source commit or a temporary merged commit: check which SHA it ran on.
- Trigger jobs (bridges) start downstream pipelines; check those too.
- `manual`, `skipped`, `canceled` and allowed-to-fail are not passes. `glab ci` commands exit 0 for failed pipelines: read the status.

## Diagnose and operate

- To explain a failure: find the failed job, read the end of its log, say what failed and why.
- Retry only when asked, or for a clear infrastructure fault you report.
- Playing a manual job or running a pipeline can deploy: check first.

## Logs and artifacts

```bash
glab api --hostname "$H" --method GET "projects/$P/jobs/$J/trace" > "$RUN/job-trace.txt"
tail -n 100 "$RUN/job-trace.txt"
```

- Download artifacts only when needed. List the entries before extracting, into a new empty directory, and never run them.

```bash
glab api --hostname "$H" --method GET "projects/$P/jobs/$J/artifacts" > "$RUN/artifacts.zip"
python3 -m zipfile --list "$RUN/artifacts.zip"
```

## Select and inspect

- `ci status` wraps the pipeline in `.pipeline`; `ci get` does not. Do not use `ci view`, `--live` or `--wait`.

```bash
glab ci status --repo "https://$H/$PROJECT" --branch "$BRANCH" --output json > "$RUN/branch-ci.json"
jq -er '.pipeline.status | select(type == "string" and length > 0)' "$RUN/branch-ci.json"
glab ci get --repo "https://$H/$PROJECT" --merge-request "$I" --output json > "$RUN/mr-ci.json"
glab ci get --repo "https://$H/$PROJECT" --pipeline-id "$Q" --output json > "$RUN/pipeline.json"
jq -er '.status | select(type == "string" and length > 0)' "$RUN/pipeline.json"
glab api --hostname "$H" --method GET "projects/$P/merge_requests/$I/pipelines" --field per_page=100 --field page=1 | jq 'map({id, status, sha, source})'
glab api --hostname "$H" --method GET "projects/$P/pipelines" --raw-field status=failed --raw-field ref="$BRANCH" --field per_page=100 --field page=1 | jq 'map({id, sha, status})'
glab api --hostname "$H" --method GET "projects/$P/pipelines/$Q" | jq '{id, status, sha, ref, source}'
glab api --hostname "$H" --method GET "projects/$P/pipelines/$Q/jobs" --field include_retried=true --field per_page=100 --field page=1 | jq 'map({id, name, stage, status, allow_failure})'
glab api --hostname "$H" --method GET "projects/$P/pipelines/$Q/bridges" --field per_page=100 --field page=1 | jq 'map({name, status, downstream: .downstream_pipeline.id})'
glab api --hostname "$H" --method GET "projects/$P/jobs/$J" | jq '{id, name, status, failure_reason}'
```

## Author and check configuration

- Read `.gitlab-ci.yml`, includes, `workflow:rules`, job rules, `needs` and environments before editing. Keep secrets in CI variables, not YAML.
- With `dry_run`, lint simulates a push to that ref, so rules for merge requests only report that the pipeline did not run. Lint runs no jobs; a valid file is not a passing pipeline.

```bash
jq -n --rawfile content "$REPO/.gitlab-ci.yml" --arg ref "$BRANCH" '{content:$content,ref:$ref,dry_run:true,include_jobs:true}' > "$RUN/lint.json"
glab api --hostname "$H" --method POST "projects/$P/ci/lint" --input "$RUN/lint.json" > "$RUN/lint-result.json"
jq -e '.valid == true and (.errors | length) == 0' "$RUN/lint-result.json"
```

## Run, retry, cancel and approve

```bash
jq -n --arg ref "$BRANCH" '{ref:$ref}' > "$RUN/run-pipeline.json"
glab api --hostname "$H" --method POST "projects/$P/pipeline" --input "$RUN/run-pipeline.json" | jq '{id, sha, status}'
glab api --hostname "$H" --method POST "projects/$P/pipelines/$Q/retry" | jq '{id, status}'
glab api --hostname "$H" --method POST "projects/$P/pipelines/$Q/cancel" | jq '{id, status}'
glab api --hostname "$H" --method POST "projects/$P/jobs/$J/retry" | jq '{id, status}'
glab api --hostname "$H" --method POST "projects/$P/jobs/$J/cancel" | jq '{id, status}'
```

- A retry creates new job IDs.
- A manual job, and a pipeline started here for a fork's merge request, can expose variables and runners: the latter runs the fork's configuration with this project's secrets. Only when asked, after reading that head.

```bash
glab api --hostname "$H" --method POST "projects/$P/jobs/$J/play" | jq '{id, status}'
glab api --hostname "$H" --method POST "projects/$P/merge_requests/$I/pipelines" | jq '{id, status}'
```
