# Undo, edit history, backport

## Contents

- [Before you change anything](#before-you-change-anything)
- [Undo uncommitted changes](#undo-uncommitted-changes)
- [Undo or edit unpublished commits](#undo-or-edit-unpublished-commits)
- [Undo published commits](#undo-published-commits)
- [Commit on the wrong branch](#commit-on-the-wrong-branch)
- [Recover lost commits or branches](#recover-lost-commits-or-branches)
- [Backport or copy a commit](#backport-or-copy-a-commit)
- [A secret was committed](#a-secret-was-committed)

## Before you change anything

- A commit is **published** if it is on any remote-tracking branch: `git branch -r --contains <commit>` prints something after a fetch.
- Rewriting unpublished commits of your own task is covered by a request to edit them. Rewriting published commits needs explicit authority and a lease push (everyday.md).
- Note the current HEAD first and report it; it is how you get back.

```bash
git -C "$REPO" status --porcelain=v1 --branch
OLD_HEAD=$(git -C "$REPO" rev-parse --verify HEAD)
git -C "$REPO" branch -r --contains "$COMMIT_OID"
```

## Undo uncommitted changes

- Discarding working changes cannot be undone. Do it only for the exact files the user named, after showing what will be lost. Deleting untracked files with `git clean` needs the same.

```bash
# Unstage, keeping the edit:
git -C "$REPO" --literal-pathspecs restore --staged -- src/example.py
# See everything that would be lost, then discard one file back to the last commit,
# staged and unstaged changes together:
git -C "$REPO" diff HEAD -- src/example.py
git -C "$REPO" --literal-pathspecs restore --source=HEAD --staged --worktree -- src/example.py
# List untracked files that a clean would delete, then delete only the named one:
git -C "$REPO" clean -n
git -C "$REPO" --literal-pathspecs clean -f -- build/output.log
```

## Undo or edit unpublished commits

| You want to | Use |
| --- | --- |
| Undo the last commit, keep changes staged | `reset --soft HEAD~1` |
| Undo the last commit, keep changes unstaged | `reset HEAD~1` |
| Change the last commit or its message | `commit --amend` |
| Change an older commit | `commit --fixup`, then autosquash |
| Reword an older commit | an `amend!` commit, then autosquash |
| Squash the whole branch into one | `reset --soft <base>`, then commit |
| Split the last commit | `reset HEAD~1`, then stage and commit each part |
| Drop one commit | `rebase --onto <commit>~1 <commit>` |

- `BASE_OID` is a commit below everything you are editing, usually the merge base with the target branch.
- Autosquash needs no editor with both variables below. It can stop on a conflict: resolve and continue as in rebase.md.

```bash
git -C "$REPO" reset --soft HEAD~1
git -C "$REPO" commit --amend --file "$RUN/commit.txt"
# Fix an older commit: stage the fix, then fold it in.
git -C "$REPO" commit --fixup="$COMMIT_OID"
GIT_SEQUENCE_EDITOR=true GIT_EDITOR=true git -C "$REPO" -c rebase.autoStash=false -c rebase.updateRefs=false rebase -i --autosquash "$BASE_OID"
```

- To reword, write `$RUN/amend.txt` as: a first line `amend! <exact old subject>`, a blank line, then the complete new message. Then:

```bash
git -C "$REPO" commit --allow-empty --only --file "$RUN/amend.txt"
GIT_SEQUENCE_EDITOR=true GIT_EDITOR=true git -C "$REPO" -c rebase.autoStash=false -c rebase.updateRefs=false rebase -i --autosquash "$BASE_OID"
git -C "$REPO" log --format=%B "$BASE_OID..HEAD"
```

- Squash a branch or drop a commit:

```bash
git -C "$REPO" reset --soft "$BASE_OID"
git -C "$REPO" commit --file "$RUN/commit.txt"
git -C "$REPO" -c rebase.autoStash=false -c rebase.updateRefs=false rebase --onto "$COMMIT_OID~1" "$COMMIT_OID"
```

- After any rewrite, compare with the old tip: `git range-diff "$BASE_OID..$OLD_HEAD" "$BASE_OID..HEAD"`, or `git diff "$OLD_HEAD" HEAD` when the content should be unchanged.

## Undo published commits

- Add a new commit that reverses the change; do not rewrite. Name it with the `revert` type (commit-messages.md).
- Reverting a merge commit needs `-m 1` (keep the first parent). Merging that branch again later will not bring the reverted changes back without reverting the revert: say so.

```bash
git -C "$REPO" revert --no-commit "$COMMIT_OID"
git -C "$REPO" revert --no-commit -m 1 "$MERGE_OID"
git -C "$REPO" commit --file "$RUN/commit.txt"
```

## Commit on the wrong branch

- Unpublished commits, nothing committed yet on the right branch: keep them on a new branch, then move the wrong branch back. `--keep` refuses rather than lose uncommitted edits.
- `WRONG_BASE` is where the wrong branch should point, usually its remote-tracking ref such as `origin/main`. Check that it drops only your commits first.

```bash
git -C "$REPO" log --oneline "$WRONG_BASE..HEAD"
git -C "$REPO" branch feat/SECT-123-moved
git -C "$REPO" reset --keep "$WRONG_BASE"
git -C "$REPO" switch feat/SECT-123-moved
```

- To move onto a branch that already exists, switch to it and cherry-pick the commits, then reset the wrong branch.

## Recover lost commits or branches

- Commits stay reachable through the reflog for weeks. Uncommitted work that was discarded does not.

```bash
git -C "$REPO" reflog --date=iso -n 30
git -C "$REPO" log -1 --stat "$COMMIT_OID"
git -C "$REPO" branch recovered/SECT-123 "$COMMIT_OID"
```

- Create a branch at the found commit instead of resetting the current one.
- If the reflog shows nothing, `git fsck --lost-found` lists unreferenced commits.

## Backport or copy a commit

- Branch from the release branch, find the whole fix including follow-ups, cherry-pick those commits oldest first, and run the release branch's tests. `-x` records the source commit; keep the original message and ticket.
- A merge commit needs `-m 1`. If the change depends on commits the release lacks, say so instead of guessing.

```bash
git -C "$REPO" fetch --no-tags origin release/1.x
git -C "$REPO" switch -c backport/SECT-123 origin/release/1.x --no-track
git -C "$REPO" cherry-pick -x "$COMMIT_OID"
```

- Resolve conflicts, then `GIT_EDITOR=true git cherry-pick --continue`. Publish it as a change request against the release branch.

## A secret was committed

- Tell the user at once, without repeating the value. The secret is exposed until it is rotated; removing it from history is not enough.
- **Pushed to any remote:** rotate first. Rewriting shared history needs explicit permission and does not remove copies in forks, clones or forge caches. Stop here unless asked.
- **Never pushed:** rewrite as below. Do **not** create a recovery ref, backup branch, tag or stash first: each keeps the secret, and a mirror push publishes it.

```bash
# Confirm no remote branch contains it (no output):
git -C "$REPO" fetch --all
git -C "$REPO" branch -r --contains "$COMMIT_OID"
# Remove it from the commit that added it, and replay the later commits:
git -C "$REPO" rm --cached -- config/secrets.env
git -C "$REPO" commit --fixup="$COMMIT_OID"
GIT_SEQUENCE_EDITOR=true GIT_EDITOR=true git -C "$REPO" -c rebase.autoStash=false -c rebase.updateRefs=false rebase -i --autosquash "$COMMIT_OID~1"
```

- A file that exists only for the secret: move it aside first if the rebase says an untracked file would be overwritten, then add it to `.gitignore`. To remove a value from a file that stays, edit the file and `git add` it instead of `rm --cached`. If the secret is in the first commit, use `--root`.
- Check that nothing still holds it: `git log --all -S'<a harmless fragment of it>'`, plus tags, stashes and other worktrees.
- The old commit remains in this clone's reflogs. With the user's agreement, expire only the entries for HEAD and this branch, then prune. Never use `--all`: it deletes stashes.

```bash
git -C "$REPO" reflog expire --expire-unreachable=now HEAD "refs/heads/$BRANCH"
git -C "$REPO" gc --prune=now
```
