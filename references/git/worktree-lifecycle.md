# Owned worktrees

## Contents

- [Discover and create](#discover-and-create)
- [Checkpoint and sync](#checkpoint-and-sync)
- [Command contract](#command-contract)
- [Commands and effects](#commands-and-effects)
- [Status contract](#status-contract)
- [State and coordination](#state-and-coordination)
- [Checks and freshness](#checks-and-freshness)
- [Exclusions](#exclusions)
- [Command examples](#command-examples)

- Use `worktrees.py`. The complete arguments, statuses and limits follow below.

## Discover and create

1. Inspect the canonical worktree root and common Git directory. Resolve actual
   target policy and full committed base; refresh a verified remote only within
   task scope. Local refs are not a server-freshness guarantee.
2. Bind task/run/owner and one writer. Use an existing approved external workspace
   parent and private external state root. Helpers adopt no foreign/harness trees.
   Match repository, branch, task, owner and base for reuse; never overwrite collisions.
3. Review trusted hooks/filters/drivers before create. Layout support is explicit;
   unsupported or hidden-index states block. Failed checkout hooks may leave both
   branch and tree: retain intent and inspect before reconciliation.
4. Treat ready as created layout only. Run authorized setup and baseline; record
   existing failures. Namespace ports, databases, containers and output paths.
   Do not upgrade dependencies, rewrite lockfiles or copy secrets incidentally.

- Original staged/unstaged/untracked/ignored files stay in the original tree. A new worktree starts at a commit; it does not transfer dirty work. Coordinate ownership before moving existing changes.
- Partition work by interfaces as well as paths; assign one writer to shared manifests, migrations and generated outputs.

## Checkpoint and sync

- Make scoped commits through the Git reference. checkpoint protects a clean commit under a new recovery ref; it does not preserve uncommitted files. sync requires clean owned state, expected HEAD and explicit incoming OID.
- It creates a recovery ref, journals intent and merges with ort/no-ff/no-commit/no-autostash. Automatic rerere and inherited branch mergeOptions are disabled; ignored data blocks.

| Result | Next action |
| --- | --- |
| conflict | Inspect index stages and use the conflict protocol |
| needs_commit | Review full staged result, then finish-merge |
| needs_merge on reused candidate | Review frozen inputs; sync recorded source OID into expected target HEAD |
| dirty / stale / retained / blocked | Preserve state; follow reported cause and recovery contract |
| ok | Inspect state: created/reused does not mean validated or integrated |

- finish-merge verifies its owned operation, pre/incoming OIDs, resolved index and supported staged tree before committing. Hooks/signing stay enabled. Verify post-state too: hooks may change files. Do not use merge --continue instead for helper-owned operations. A failed commit needs resume/reconcile before retry.
- Manual rebase/cherry-pick/stash use their own operation and recovery procedure.

## Command contract

- Linux, Python 3.12+, native Git; no gh/glab/network requirement. All commands need --repo ABSOLUTE_WORKTREE_ROOT. Managed commands additionally need --state-dir EXISTING_PRIVATE_DIR --run-id ID --owner ID. IDs: 1–64 ASCII letters/digits/_/-, starting alphanumeric. Run/owner labels coordinate trusted users; they are not authentication.

## Commands and effects

| Command | Extra arguments | Effect |
| --- | --- | --- |
| inspect | None | Observe layout/identity/index/operations; untracked and ignored directories count as one entry each |
| create | --task-id ID --branch NAME --path ABS_NEW_PATH --base-oid OID --target-ref refs/heads/NAME | Journal intent, create branch/tree; exact matching reuse observes only |
| checkpoint | None | Exclusive recovery ref for clean current commit |
| sync | --target-oid OID --expected-head OID | Checkpoint and ort no-ff/no-commit merge |
| finish-merge | --message TEXT | Commit reviewed owned merge after staged-tree checks |
| preflight | --source-oid OID --target-oid OID | merge-tree compatibility check; writes Git objects |
| prepare-candidate | --task-id ID --branch NAME --path ABS_NEW_PATH --source-ref refs/heads/NAME --target-ref refs/heads/NAME | Freeze inputs, create target-based tree, merge source; reuse never replays |
| validate | --checks ABS_JSON_FILE | Execute reviewed checks and record evidence |
| handover | None | Verify passing evidence/freshness; no publication |
| resume | None | Classify actual state and journal; no replay |
| reconcile | --expected-generation INT | Record provable pending outcome only |
| cleanup | None | Retention assessment; never delete |
| remove | --expected-head OID | Journal intent, then normal `git worktree remove` of a clean owned tree; keeps branch/refs |

## Status contract

- Operational output is one JSON object. Read top-level status/state/next_action; manifest is historical evidence, not a substitute for observed state. inspect returns observation success even for supported=false; mutation constructors reject it.

| Status | Exit | Meaning/action |
| --- | --- | --- |
| ok | 0 | Named command succeeded; state still determines layout/candidate/validated/removed |
| needs_commit | 0 | Exact owned merge active; review and finish-merge |
| conflict | 2 | Unmerged index; resolve with evidenced intent |
| needs_merge | 2 | Reused candidate lacks source ancestry; reviewed explicit sync needed |
| dirty | 2 | Owned files changed or ignored data present; preserve/review |
| stale | 2 | Passing evidence no longer matches; rebuild/revalidate |
| retained | 2 | Failed/uncertain work, cleanup assessment or refused remove; read `effect`: `none` means nothing removed, `unknown` or `local_worktree_removed` means Git ran |
| blocked / operation_error / validation_failed | 2 | Inspect reason, actual Git state and journal before proceeding |

- Before Git runs, remove refuses with `reasons`, `effect=none` and no journal write for: foreign or unreadable run/owner (`owner_or_run_mismatch`, `manifest_missing`, `manifest_unreadable`, `invalid_manifest`), `lock_busy`, identity/registration/branch changes (`workspace_missing`, `workspace_unreadable`, `workspace_replaced`, `workspace_identity_changed`, `registration_changed`, `registration_prunable`), `head_changed`, `uncommitted_changes`, `untracked_files_present`, `ignored_data_present`, `operation_in_progress`, `worktree_locked`, `unsupported_repository`, `nested_repository_or_submodule`, `per_worktree_refs_present` (the tree has a `refs/worktree/*`, `refs/bisect/*` or `refs/rewritten/*` ref, which normal removal deletes with its admin directory), `main_worktree`, `repo_is_removal_target`, `state_unprovable` (with its cause, such as `inventory_limit`), a recorded earlier removal (`removal_partial`, `workspace_reappeared`) or pending intent (`pending_operation_requires_reconciliation`). `removal_not_started` with its cause means the intent write failed and Git did not run (the journal may still hold the intent). Run it from `--repo` of another worktree of the same repository.
- After the intent is journalled, every result is a structured `retained` envelope with `reasons`, never the generic `blocked` one. `effect=unknown` with `git_refused_removal` (Git exit 128, tree still present and registered; journalled as `retained`/`operation_error`), `removal_not_proven` or `removal_partial` (any other exit, a Git or helper failure, or only one of directory and registration gone; the intent is kept for resume/reconcile), plus `git_exit_<n>` and the failure code. `effect=local_worktree_removed` with `removal_not_journalled` means the tree is gone but the outcome write failed: run resume, then reconcile. Never rerun Git or add force after any of these.
- Success returns `effect=local_worktree_removed`, `state=removed`, the retained branch OID (null when it cannot be read after the removal) and recovery refs. It never forces, prunes or deletes branches/refs. A repeated call after a recorded removal returns `ok` with `effect=none` and `reused=true`; other commands refuse a removed tree with `workspace_removed`.
- Resumption, reuse and reconciliation share this classification. A successful journal reconciliation can therefore return conflict/retained. Error envelopes report possible effects conservatively. Help/argparse use conventional text.
- Managed reads can create private bookkeeping/lock directories. effect=none means no requested Git mutation, not absence of all OS/cache/process effects.
- Managed commands read only the source repository's identity (path, common dir, repository ID, registrations) at setup; each command inspects the trees it acts on, and create re-inspects the source under its lock. An index, status or ignored listing over the 2 MiB per-call bound fails that inspection with `inventory_limit` (never `output_limit`) before any journal write.

## State and coordination

- State root must be canonical, owned, mode 0700 and outside registered worktrees. New workspace parents must exist; nested/noncanonical/symlink/overlapping paths are refused. NUL-delimited filenames support spaces/newlines; invalid UTF-8 Git metadata is unsupported.
- State uses schema v1, generation, run/task/owner, common-dir path/device/inode identity, workspace inode/branch, base/target/role, operation intent/outcome, recovery refs, frozen inputs, validation and publication. Malformed lifecycle/input fields block writes. Private state is trusted, not signed.

- Locks under the common Git directory cover run/workspace/registration/target keys with nonblocking flock. Lock files are never unlinked; contention returns lock_busy. They cover helper calls only. Coordinate manual/IDE edits separately.
- All mutations journal intent before Git; writes use exclusive creation, generation checks, atomic replacement and fsync. Unknown/partial outcomes retain evidence.

## Checks and freshness

- Two accepted plan forms:

- Legacy array: [{id, argv, timeout_seconds}, ...], inheriting the host environment.
- Explicit object: {checks: [...], environment: {NAME: STRING, ...}}, replacing
  inherited variables for test commands. Each argv[0] must be an absolute executable.

- Only those object/check keys are allowed. Require 1–32 unique IDs, nonempty argv, 1–120 seconds each and <=600 declared check seconds. No shell strings, interpolation or env-file loading. The explicit environment is trusted executable configuration; keep secrets elsewhere. Git directory/index/object/config-injection overrides block.

- Shared runner removes Git trace and glab debug variables and sets noninteractive Git, gh and glab, no optional locks, no update check, no color, cat pagers and LC_ALL=C. Both execution and fingerprint use this effective environment. Git inspection still uses trusted host Git config, separately hashed.
- Explicit plans do not change host configuration.

- Contract 2 hashes frozen inputs, candidate commit/tree, exact plan bytes, effective check environment, Git config and Git/Python versions/interpreter. Verify before/ after checks and handover.
- All effective environment variables participate except the forge tokens (`GH_TOKEN`, `GITHUB_TOKEN`, `GH_ENTERPRISE_TOKEN`, `GITHUB_ENTERPRISE_TOKEN`, `GITLAB_TOKEN`, `GITLAB_ACCESS_TOKEN`, `OAUTH_TOKEN`, `CI_JOB_TOKEN`, `JOB_TOKEN`), which the runner withholds from every child other than the matching CLI and the digest therefore excludes. File outputs/hidden-index flags block passing cleanliness. External service state, tool binary content and test adequacy remain caller responsibilities.

- Check output cap: 64 KiB stdout+stderr; store stdout hash, exit/reason and explicit not_run for skipped later checks. Git calls: 30 seconds/2 MiB each. Bounds are per command; fingerprint overhead is additional to the declared check-time sum. No automatic retries.
- Hooks/filters/tests are trusted executable code, not sandboxed.

## Exclusions

- No automatic adoption, setup, rebase/squash/cherry-pick/stash, target promotion or publication. Deletion happens only through an explicit owner-led `remove`; no branch/ref deletion or prune. No bare/unborn/submodule/sparse/shallow/partial/LFS or hidden-index mutation; check incoming/staged trees too. Installed LFS driver alone is allowed. No Windows/macOS, distributed locking or hostile local writers.

## Command examples

- Use a verified existing repository root and workspace parent. Create a private external state directory once, then reuse it across sessions.
- `STATE` must be canonical, owned and mode 0700. The example base and incoming OIDs must resolve to committed objects.

```bash
STATE=/absolute/private/worktree-state
TREE=/absolute/worktrees/change
OWNER=session-a
mkdir -m 700 "$STATE"
BASE_OID=$(git -C "$REPO" rev-parse --verify --end-of-options 'refs/heads/main^{commit}')
python3 "$SKILL/scripts/worktrees.py" inspect --repo "$REPO"
python3 "$SKILL/scripts/worktrees.py" create --repo "$REPO" --state-dir "$STATE" --run-id worker --owner "$OWNER" --task-id change --branch agent/change --path "$TREE" --base-oid "$BASE_OID" --target-ref refs/heads/main
python3 "$SKILL/scripts/worktrees.py" checkpoint --repo "$REPO" --state-dir "$STATE" --run-id worker --owner "$OWNER"
```

- After authorized work and scoped commits, synchronize only a clean owned tree. Freeze the expected worker HEAD and the intended incoming commit. `--target-oid` means the incoming commit for `sync`, including a recorded source commit when completing an interrupted candidate.

```bash
EXPECTED_HEAD=$(git -C "$TREE" rev-parse --verify HEAD)
INCOMING_OID=$(git -C "$REPO" rev-parse --verify --end-of-options 'refs/heads/main^{commit}')
python3 "$SKILL/scripts/worktrees.py" sync --repo "$REPO" --state-dir "$STATE" --run-id worker --owner "$OWNER" --target-oid "$INCOMING_OID" --expected-head "$EXPECTED_HEAD"
# Only after conflict resolution, staged review and required checks:
python3 "$SKILL/scripts/worktrees.py" finish-merge --repo "$REPO" --state-dir "$STATE" --run-id worker --owner "$OWNER" --message 'Merge reviewed target changes'
```

- Run `finish-merge` only for an active owned merge. An already-contained incoming commit may return `ok` without creating a merge.
- Candidate/preflight/validate/handover commands are in integration.md; resume/reconcile/cleanup/remove commands are in recovery.md. Those references are part of the runtime workflow, not maintenance dependencies.
