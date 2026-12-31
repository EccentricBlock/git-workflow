# Recovery and retained cleanup

## Contents

- [Reconcile an interruption](#reconcile-an-interruption)
- [Preserve the right data](#preserve-the-right-data)
- [Cleanup](#cleanup)
- [Resume, reconcile and assess cleanup](#resume-reconcile-and-assess-cleanup)
- [Stash and owner-led removal commands](#stash-and-owner-led-removal-commands)

- Use the original external state root and run/owner delegation. resume observes Git plus the journal; it never replays mutations. Pending intent is not permission to retry. Repository/path/inode/branch/registration mismatches block.

## Reconcile an interruption

- Inspect actual state, then reconcile with the current expected generation. It records provable create/checkpoint/merge/commit/remove outcomes only; it does not rerun Git.

| Evidence | Action |
| --- | --- |
| Created tree matches repository/registration/branch/base and is clean | Reconcile creation; candidate may still need explicit sync |
| Recovery ref equals recorded pre-OID | Reconcile checkpoint; retain ref |
| Exact owned MERGE_HEAD and pre-OID | Reconcile, resolve/review, then finish-merge |
| Clean exact two-parent merge already committed | Reconcile commit, then validate |
| Interrupted tests | Record not_run; deliberately rerun required checks |
| Changed inputs or outside edits/abort | Retain and review; rebuild/revalidate as appropriate |
| Pending remove; directory and registration both absent | resume reports state removed; reconcile records removal; branch/refs stay |
| Pending remove; tree intact, clean and at recorded pre-OID | reconcile records `reconciled_no_removal` (retained); a later explicit remove may run |
| Pending or recorded remove with only directory or only registration left | Retain (`removal_partial`/`workspace_reappeared`); owner-led diagnosis, no prune |
| Partial creation, missing/unmounted tree or unprovable outcome | Retain; owner-led diagnosis, no automatic repair/prune |
| Timed-out remote write | Use the forge action reconciliation in ../shared/reliability-and-security.md; never infer failure from one absent read |

- Git worktree lock protects registration, not editing. Never unlink Git lock files based on guessed age/PID. Helper flock covers cooperating calls on one host only. Manual rebase/cherry-pick and stash recovery remain separate procedures.
- Do not edit journal states/timestamps to manufacture a pass or adopt someone else's tree.

## Preserve the right data

- Recovery refs/reflogs retain commits, not untracked/ignored files. Preserve owned files deliberately; never commit secrets to create a checkpoint.
- If explicitly using stash, coordinate its shared list, record exact OID and purpose, apply that OID rather than pop, and retain it until restoration/validation succeeds. --index and untracked inclusion require deliberate scope.
- Never guess stash@{0}, clear the list or drop by an old position. Restoration conflicts may lack operation markers; inspect the unmerged index. There is no general stash --abort.

## Cleanup

- The cleanup command always returns retained and deletes nothing. It cannot prove external-resource ownership or retention requirements, even with a clean Git status. For separately authorized owner-led removal of a helper-owned tree, use `remove`:

1. Verify exact tree/branch/revision and owner; respect harness lifecycle contracts.
   `remove` checks run/owner, recorded path/inode, branch, registration and `--expected-head`.
2. Inventory staged/unstaged/untracked **and ignored** files, nested repositories,
   databases and exports. Preserve unique data externally. `remove` refuses while
   any of these, a lock, an operation or a submodule exists; it never moves data.
3. Stop only verified run-owned processes/resources; a PID alone can be reused.
4. Prove integration and retention eligibility. Ancestry works for ordinary merges;
   squash/rebase requires source-bound forge evidence, otherwise retain. `remove` does not prove this.
5. Leave the directory and run `remove` from another worktree. It journals intent, then
   runs normal `git worktree remove` without force. On refusal retain; never add force.
   Branch/ref deletion and prune need separate scope. Never reset --hard/clean -fdx.
6. `remove` reports `removed` only after directory and registration are absent. Retain
   audit evidence outside the removed tree. After an interruption, resume/reconcile; do not rerun blindly.

## Resume, reconcile and assess cleanup

```bash
python3 "$SKILL/scripts/worktrees.py" resume --repo "$REPO" --state-dir "$STATE" --run-id candidate --owner "$OWNER" > "$RUN/resume.json"
# Read the current manifest generation and inspect actual Git state first:
GENERATION=$(jq -er '.manifest.generation' "$RUN/resume.json")
python3 "$SKILL/scripts/worktrees.py" reconcile --repo "$REPO" --state-dir "$STATE" --run-id candidate --owner "$OWNER" --expected-generation "$GENERATION"
python3 "$SKILL/scripts/worktrees.py" cleanup --repo "$REPO" --state-dir "$STATE" --run-id candidate --owner "$OWNER"
# Owner-led removal only after the cleanup checks above; freeze the reviewed HEAD first:
EXPECTED_HEAD=$(git -C "$TREE" rev-parse --verify HEAD)
python3 "$SKILL/scripts/worktrees.py" remove --repo "$REPO" --state-dir "$STATE" --run-id candidate --owner "$OWNER" --expected-head "$EXPECTED_HEAD"
```

- `resume` can exit 2 while returning useful conflict/stale/retained evidence. Parse that result under controlled exit-code handling; do not treat it as permission to replay.
- `reconcile` requires a valid observed generation. If resume is blocked before returning a manifest, diagnose identity/state access; do not guess a generation.
- `remove` exits 2 with `status=retained` and `reasons` when it refuses. With `effect=none` the refusal came before the intent write: nothing is removed and there is no journal write before Git runs. With `effect=unknown` (or `local_worktree_removed`) Git ran: `git_refused_removal` is journalled as `retained`; `removal_not_proven`, `removal_partial` and `removal_not_journalled` keep the intent, so run resume and reconcile; `git_exit_<n>` names Git's exit code. Never rerun the removal or add force. Exit 0 with `effect=none` means the removal was already recorded.
- After `removal_partial` the directory or its registration remains without the other (for example Git deleted the registration and could not empty a read-only directory): reconcile refuses `removal_not_proven` and `cleanup` names `removal_partial`. Preserve what remains, remove the remains by hand without force or prune, then resume shows the removal proven and reconcile records it.

## Stash and owner-led removal commands

```bash
# Coordinate the shared stash list; use a unique task marker and owned paths:
git -C "$TREE" --literal-pathspecs stash push --include-untracked --message 'task-123 recovery' -- src/example.py tests/test_example.py
STASH_OID=$(git -C "$TREE" rev-parse --verify refs/stash)
git -C "$TREE" stash show --stat "$STASH_OID"
# Restore exact preserved OID; --index also attempts staged-state restoration:
git -C "$TREE" stash apply --index "$STASH_OID"
git -C "$TREE" ls-files --unmerged -z
git -C "$TREE" status --porcelain=v1 -z
# After successful restoration/validation, locate its CURRENT selector by exact OID:
git -C "$TREE" stash list --format='%H %gd'
# Only after matching STASH_SELECTOR to STASH_OID under shared-list coordination:
git -C "$TREE" stash drop "$STASH_SELECTOR"
```

- Stash creation can be a no-op. Compare the previous stash OID/list and verify that a new entry exists with the expected paths/content before recording it. Do not label an older stash as newly created.
- `--include-untracked` excludes ignored data. Preserve owned ignored files separately; never add them to Git just to checkpoint.
- For helper-owned trees, remove with the `remove` command above. Use these commands for retention locks, separately scoped branch/ref deletion and prune, from the canonical parent repository:

```bash
git -C "$REPO" worktree list --porcelain -z
git -C "$REPO" worktree lock --reason 'Preserve task evidence' "$TREE"
# Unlock only after the retention/ownership reason is resolved:
git -C "$REPO" worktree unlock "$TREE"
# Optional separately scoped branch/recovery-ref removal:
git -C "$REPO" branch -d -- "$BRANCH"
git -C "$REPO" update-ref -d "$RECOVERY_REF" "$RECOVERY_OID"
git -C "$REPO" worktree prune --dry-run --verbose
# Run only after inspecting ALL registrations the dry run would prune:
git -C "$REPO" worktree prune --verbose
git -C "$REPO" worktree list --porcelain -z
```

- Normal removal may delete ignored files; `remove` therefore refuses while any ignored file exists. Never add `--force` to defeat refusal. A tree outside the helper journal needs the same checks and a separately reviewed `git worktree remove` without force.
- Prune affects repository-wide stale registrations, not just this task. Keep unreachable or unmounted worktrees unless the owner establishes retirement.
