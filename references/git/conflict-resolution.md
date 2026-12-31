# Merges and conflicts

## Merge a branch

- Start from a clean tree. Merging the base into a feature branch is the choice when others also write to it.

```bash
git -C "$TREE" status --porcelain=v1 --branch
git -C "$TREE" fetch --no-tags origin "$BASE"
git -C "$TREE" -c merge.autoStash=false merge --no-edit "refs/remotes/origin/$BASE"
```

## Resolve conflicts

- First note which operation stopped (`git status`), the current and incoming commit SHAs, and report them.
- Read both sides and what each intended. Keep both intents. If they require incompatible behavior, show the options and ask.
- Flag conflicts in authentication, permissions, cryptography or payments for human review.
- In a merge, “ours” is your branch and “theirs” the incoming one. In a rebase it is reversed: “ours” is the new base, “theirs” your commit. Index stage 1 is the common base, 2 “ours”, 3 “theirs”; a stage can be missing.
- Delete/modify and rename conflicts have no markers: decide what should exist, then `git rm` or `git add`.
- Regenerate lockfiles and generated files with their tools after merging the inputs. Never take a whole file with ours/theirs without reading both.
- A clean textual merge can still break behavior: run the tests.

```bash
git -C "$TREE" status
git -C "$TREE" ls-files --unmerged
git -C "$TREE" rev-parse --verify HEAD
git -C "$TREE" rev-parse -q --verify MERGE_HEAD
git -C "$TREE" show :2:src/example.py
git -C "$TREE" show :3:src/example.py
git -C "$TREE" --literal-pathspecs add -- src/example.py
git -C "$TREE" diff --cached --check
git -C "$TREE" diff --cached --no-ext-diff
```

- Continue with the matching command (commit-messages.md, “Merges, reverts and operations in progress”). For helper-owned trees use `finish-merge` (worktree-helper.md).

## Abort or squash

- Abort only an operation you started, after saying which resolutions will be lost.

```bash
git -C "$TREE" merge --abort
```

```bash
git -C "$TREE" rebase --abort
```

```bash
git -C "$TREE" cherry-pick --abort
```

- `cherry-pick --no-commit`, `revert --no-commit` and `merge --squash` may leave no operation for `--continue` or `--abort`. After resolving, commit with `--file`; to give up on a tree that was clean before, use `git reset --merge`.
- A squash, when the project requires it, stages the combined change on a branch from the target:

```bash
git -C "$TREE" merge --squash "$SOURCE_OID"
```
