# Conflict resolution

## Establish the operation and intent

- Stop further mutations. Record operation, pre/incoming OIDs and recovery location. Inspect markers and ls-files -u -z independently of command exit status. Missing index stages are normal; absent markers do not rule out stash conflicts.

| Conflict | Required evidence |
| --- | --- |
| Text/semantic | Both requirements, callers, invariants and combined tests |
| Rename/delete/add or directory/file | All affected paths, modes and retained functionality |
| Binary/generated/dependency | Authoritative inputs, pinned regeneration tools and reviewed manifest changes |
| Migration | Deployed state; forward corrections for already-applied migrations |
| Operational/restoration | Actual Git state, failure cause, preserved files and exact stash/recovery OID |

- For ordinary merge, stages 1/2/3 mean base/current/incoming. In merge-backend rebase, stage 2 is upstream/rebased result and stage 3 is the replayed topic commit. Read explicit blob OIDs; never choose a side from an ambiguous ours/theirs label. Inspect affected interfaces and cross-file flows.
- A clean textual merge can still violate a combined invariant.

## Resolve and continue

- Resolve only evidenced requirements within scope. For incompatible business or security decisions, present concrete alternatives to the owner. Apply designated review requirements for authentication, authorization, cryptography and financial logic. LLM confidence is not evidence.

- Reconcile manifests before regenerating lockfiles; inspect dependency changes and determinism. Do not blanket-accept ours/theirs, union, -Xours/-Xtheirs or reused rerere results. Manual rerere needs reviewed output with autoUpdate false; the helper disables it. Do not import untrusted resolutions.

- Stage exact literal paths with git --literal-pathspecs add -- PATH. Review the entire staged diff, empty unmerged index and meaningful positive/negative tests. Marker scans are supplemental. For helper-owned merges use finish-merge; for manual operations use only the matching merge/rebase/cherry-pick continuation.
- Repeat inspection at every rebase conflict. Never skip a commit merely to proceed. Disable autostash/rebase.updateRefs for authorized manual rewrites; preserve merge history as policy requires and review range-diff without treating it as proof.

- Verify resulting HEAD/parents, branch, files/index and markers. Then run combined validation. Preserve a failing candidate rather than discarding one branch's intent. Record affected paths, chosen/superseded requirements, input OIDs and check evidence.
- A matching abort is permitted only for an owned operation with known discard scope; never reset/clean to hide a failure. See recovery for stash and interrupted writes.

## Inspect and resolve commands

```bash
git -C "$TREE" status --porcelain=v1 -z
git -C "$TREE" ls-files --unmerged -z
git -C "$TREE" rev-parse --verify HEAD
git -C "$TREE" rev-parse --verify MERGE_HEAD
# Set BLOB_OID from an observed index stage, not from a guessed ours/theirs label:
git -C "$TREE" cat-file blob "$BLOB_OID"
git -C "$TREE" --literal-pathspecs add -- src/example.py
git -C "$TREE" diff --cached --no-ext-diff --no-textconv
git -C "$TREE" diff --cached --check
git -C "$TREE" ls-files --unmerged -z
```

- Missing `MERGE_HEAD` is normal for other operations. Inspect the operation before choosing a continuation.
- Use helper `finish-merge` for helper-owned merges. The following commands apply only to a deliberate manual operation on an owned clean branch, after preserving data and recording recovery OIDs.

```bash
# Choose one synchronization strategy, matching the repository's policy:
git -C "$TREE" -c rerere.enabled=false merge --no-ff --no-commit --no-autostash "$INCOMING_OID"
git -C "$TREE" -c rebase.autoStash=false -c rebase.updateRefs=false rebase --onto "$NEW_BASE_OID" "$OLD_BASE_OID" "$BRANCH"
git -C "$TREE" cherry-pick --no-commit "$COMMIT_OID"
# Matching continuations after resolution/review/tests:
git -C "$TREE" merge --continue
git -C "$TREE" -c rebase.autoStash=false -c rebase.updateRefs=false rebase --continue
git -C "$TREE" cherry-pick --continue
# Abort only the owned operation after reviewing what its rollback discards:
git -C "$TREE" merge --abort
git -C "$TREE" rebase --abort
git -C "$TREE" cherry-pick --abort
# Review an authorized rewrite against the preserved old range:
git -C "$TREE" range-diff "$OLD_BASE_OID..$OLD_HEAD_OID" "$NEW_BASE_OID..HEAD"
```

- For `cherry-pick --no-commit` that finishes without an active sequencer, review and use a scoped `git commit --file`; do not call `--continue` without an active operation.
- Use `--rebase-merges` only when policy requires retaining merge topology; validate the resulting history and behavior. Do not use rebase skip as conflict resolution.
- For policy-required squash, `git -C "$TREE" merge --squash "$SOURCE_OID"` prepares the index on a separate target-based tree; review/test and commit with `--file`. This is a manual flow, outside helper candidate certification.
