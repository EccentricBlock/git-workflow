# Combined candidate and forge handover

## Construct the intended result

- Freeze verified local source/target refs and full OIDs. The helper supports ort merge-commit policy only. If actual integration uses squash/rebase/fast-forward, use a reviewed strategy-specific workflow and validate that result; do not certify it using an unrelated merge-commit candidate.

- Optional preflight runs single-merge merge-tree --write-tree -z. It writes Git objects. Invalid objects/output or unsupported options are operational failures; exit 1 alone is not enough to classify a conflict. Batch mode is unsupported.

- prepare-candidate creates a dedicated target-based branch/tree and merges the frozen source using no-ff/no-commit. It leaves worker/target branches untouched. Resolve conflicts, review the staged result and finish-merge. Reissuing preparation observes the existing run; it does not replay a merge. Follow status/next_action.
- Different inputs require a new run. An already-contained source needs no new merge.

## Validate

- Provide a trusted, reviewed check plan. Prefer the explicit environment form in the example below: absolute executables and an approved complete environment allow fresh host calls without inheriting unrelated variables. Legacy arrays inherit the host environment; changed settings invalidate evidence.
- Do not put secrets in the plan. Required credential-dependent checks may use the inherited form with approved secret handling and stable inputs.

- Choose checks from affected behavior and repository policy: build/type/unit, integration/contract, security and migrations as relevant. Both branches passing alone does not establish combined correctness. Missing/skipped requirements cannot be replaced by a trivial passing command. Setup and baseline are separate steps.

- validate binds frozen refs/OIDs, candidate commit/tree, plan bytes, effective child environment (without the forge tokens the runner withholds from checks), Git config and runtime versions. It checks before/after every command; tracked/untracked/ignored output or changed inputs fails and preserves files. Keep outputs outside the candidate.
- Mutable tool binaries, services and coverage adequacy need project-specific evidence; these hashes do not attest an execution image.

- handover rechecks passing evidence under a cooperative target lock, then returns exact identities and publication not_requested. Old evidence must match the current effective environment; rerun validation after upgrading. Neither handover nor lock release promotes/publishes a ref.

## Cross the remote boundary

- Use the detected forge's environment, change-request and CI references with the Git push reference. Choose the worker or candidate as the change-request source deliberately; they have different history/identities. Bind local evidence to the actual server source/target and merge strategy.
- Source-branch CI alone is insufficient; establish merged-result, train or merge-queue provenance and every required check. Unknown deployment features remain unknown.

- Use the configured integration authority, merge queue or merge train where applicable. Otherwise, coordinate publication, refresh source/target and rebuild/retest on movement. Source-SHA pinning does not freeze a target; local flock cannot serialize other hosts/API calls. Record submitted separately from verified integrated, with actual merge/squash commit.
- Never update-ref a checked-out target behind its index/files.

## Preflight, candidate and validation commands

- Set `STATE` and `OWNER` as in worktree-lifecycle.md; keep the state directory outside all registered trees.
- Preflight writes Git objects but neither a branch nor a checkout. Candidate preparation performs a local merge; no source/target branch promotion occurs.

```bash
SOURCE_OID=$(git -C "$REPO" rev-parse --verify --end-of-options 'refs/heads/agent/change^{commit}')
TARGET_OID=$(git -C "$REPO" rev-parse --verify --end-of-options 'refs/heads/main^{commit}')
python3 "$SKILL/scripts/worktrees.py" preflight --repo "$REPO" --source-oid "$SOURCE_OID" --target-oid "$TARGET_OID"
python3 "$SKILL/scripts/worktrees.py" prepare-candidate --repo "$REPO" --state-dir "$STATE" --run-id candidate --owner "$OWNER" --task-id change --branch integration/change --path /absolute/worktrees/candidate --source-ref refs/heads/agent/change --target-ref refs/heads/main
# After resolving and reviewing an active merge:
python3 "$SKILL/scripts/worktrees.py" finish-merge --repo "$REPO" --state-dir "$STATE" --run-id candidate --owner "$OWNER" --message 'Integrate reviewed change'
```

- If reuse returns `needs_merge`, inspect recorded inputs and current HEAD; use the lifecycle `sync` example with `--run-id candidate`, the recorded source OID as incoming, and the observed candidate HEAD as expected. Do not substitute a newly moved source ref.
- Supply a complete approved environment and project-specific checks. Replace the Python executable with its verified absolute path. Use the legacy array form only when inherited variables are intended.

```bash
cat > "$STATE/checks.json" <<'CHECK_PLAN_END'
{"environment":{"PATH":"/usr/local/bin:/usr/bin:/bin","PYTHONDONTWRITEBYTECODE":"1"},"checks":[{"id":"combined-suite","argv":["/usr/local/bin/python3","-B","-m","unittest","discover","-s","tests","-v"],"timeout_seconds":120}]}
CHECK_PLAN_END
python3 "$SKILL/scripts/worktrees.py" validate --repo "$REPO" --state-dir "$STATE" --run-id candidate --owner "$OWNER" --checks "$STATE/checks.json"
python3 "$SKILL/scripts/worktrees.py" handover --repo "$REPO" --state-dir "$STATE" --run-id candidate --owner "$OWNER"
```

- Adapt the test command to the repository. This sample does not establish coverage.
- The runner forces noninteractive `gh` and `glab` variables. Evidence from a different effective environment is stale and must be regenerated, never edited.
- Report the exact candidate SHA/tree, checks and `publication_status:not_requested`; continue with the authorized change-request flow if publication is requested.
