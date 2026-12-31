# Rebase the current branch

## Contents

- [When to rebase](#when-to-rebase)
- [Inspect](#inspect)
- [Fetch the base and record recovery points](#fetch-the-base-and-record-recovery-points)
- [Rebase](#rebase)
- [Conflicts](#conflicts)
- [Verify](#verify)
- [Publish the rebased branch](#publish-the-rebased-branch)

Replays the current feature branch on the latest default branch, or on another base the user or change request names.

## When to rebase

- Rebase a branch only you write to, when the project keeps linear history or the user asks. A rebase replaces every replayed commit.
- If others commit to the branch, do not rebase it without their agreement; merge the base instead.
- Never rebase the default branch itself.
- If a rebase is already in progress (`git status` says so), do not start another: inspect it and ask whether to continue or abort.

## Inspect

- There must be no modified or staged tracked files. If there are, stop and ask whether to commit, stash or handle them otherwise. Do not stash automatically. Untracked files do not block unless the base adds the same path.
- `REMOTE` holds the base branch: the repository the change request targets. In a fork this is often `upstream`, not the remote you push to (`PUSH_REMOTE`).
- `BASE` is the change request's target branch, else the remote's default branch from `ls-remote --symref`. Never assume `main` or `master`. Ask if it is ambiguous.
- Shell variables may not survive between calls, and during a rebase HEAD is detached. The next section saves them in the repository's private Git directory; later blocks load that file.

```bash
git -C "$REPO" status --porcelain=v1 --branch --untracked-files=all
BRANCH=$(git -C "$REPO" branch --show-current)
git -C "$REPO" remote -v
REMOTE=origin
PUSH_REMOTE=origin
git -C "$REPO" ls-remote --symref "$REMOTE" HEAD
BASE=main
```

## Fetch the base and record recovery points

- Rebase onto the fetched remote-tracking ref. A local `main` or `master` may be stale.

```bash
git -C "$REPO" fetch --no-tags "$REMOTE" "+refs/heads/$BASE:refs/remotes/$REMOTE/$BASE"
OLD_HEAD=$(git -C "$REPO" rev-parse --verify HEAD)
OLD_BASE=$(git -C "$REPO" merge-base "refs/remotes/$REMOTE/$BASE" HEAD)
git -C "$REPO" update-ref "refs/git-workflows/recovery/rebase/$OLD_HEAD" "$OLD_HEAD"
git -C "$REPO" log --oneline --merges "$OLD_BASE..HEAD"
git -C "$REPO" ls-remote --heads "$PUSH_REMOTE" "refs/heads/$BRANCH"
PUBLISHED_OID=
VARS="$(git -C "$REPO" rev-parse --absolute-git-dir)/rebase-vars"
declare -p REMOTE PUSH_REMOTE BASE BRANCH OLD_HEAD OLD_BASE PUBLISHED_OID > "$VARS"
```

- The recovery ref keeps the old commits reachable. Report `OLD_HEAD`.
- Merge commits listed above would be flattened. Ask first; to keep them add `--rebase-merges`.
- If `ls-remote` lists the branch, it is published: check nobody has added commits you lack, or publishing the rebase would discard them.

```bash
. "$(git -C "$REPO" rev-parse --absolute-git-dir)/rebase-vars"
git -C "$REPO" fetch --no-tags "$PUSH_REMOTE" "refs/heads/$BRANCH"
PUBLISHED_OID=$(git -C "$REPO" rev-parse --verify FETCH_HEAD)
git -C "$REPO" merge-base --is-ancestor "$PUBLISHED_OID" HEAD
declare -p REMOTE PUSH_REMOTE BASE BRANCH OLD_HEAD OLD_BASE PUBLISHED_OID > "$(git -C "$REPO" rev-parse --absolute-git-dir)/rebase-vars"
```

- A failing ancestry check means the remote branch has other work. Stop and reconcile before rebasing.

## Rebase

- Say which branch is being rebased onto what, then run it. The options stop local configuration from stashing automatically or moving other branches.

```bash
. "$(git -C "$REPO" rev-parse --absolute-git-dir)/rebase-vars"
git -C "$REPO" -c rebase.autoStash=false -c rebase.updateRefs=false rebase "refs/remotes/$REMOTE/$BASE"
```

- A branch stacked on another branch whose commits have since been squashed or rewritten needs `--onto`, so only your commits replay. `OLD_PARENT` is the last commit of the parent branch that yours was built on.

```bash
git -C "$REPO" -c rebase.autoStash=false -c rebase.updateRefs=false rebase --onto "refs/remotes/$REMOTE/$BASE" "$OLD_PARENT"
```

## Conflicts

- A stopped rebase exits non-zero and is only paused. Report the conflicting files and which commit is being replayed.
- In a rebase, “ours” is the new base and “theirs” is your commit being replayed. Read conflict-resolution.md.
- Resolve only when the intended result is clear; otherwise ask. Stage the resolved files, then continue. A later commit can conflict again: repeat.
- Do not use `rebase --skip`, `reset --hard` or blanket ours/theirs to force completion.

```bash
git -C "$REPO" status
git -C "$REPO" diff --name-only --diff-filter=U
git -C "$REPO" --literal-pathspecs add -- src/example.py
GIT_EDITOR=true git -C "$REPO" -c rebase.updateRefs=false rebase --continue
```

- `GIT_EDITOR=true` keeps each commit's message; without it the command fails or waits for an editor.
- To squash or reword during review preparation, use history.md.
- To give up, `git -C "$REPO" rebase --abort` restores the branch to `OLD_HEAD`. It discards the resolutions made so far, so say so first.

## Verify

- After success, offer to run the project's documented checks and hooks (lint, tests, pre-commit) and ask before running them, unless the user already asked. Never disable hooks to pass.

```bash
. "$(git -C "$REPO" rev-parse --absolute-git-dir)/rebase-vars"
git -C "$REPO" status --porcelain=v1 --branch --untracked-files=all
git -C "$REPO" merge-base --is-ancestor "refs/remotes/$REMOTE/$BASE" HEAD
git -C "$REPO" range-diff "$OLD_BASE..$OLD_HEAD" "refs/remotes/$REMOTE/$BASE..HEAD"
git -C "$REPO" log --oneline "refs/remotes/$REMOTE/$BASE..HEAD"
```

- After `--onto`, compare `$OLD_PARENT..$OLD_HEAD` instead, or the parent branch's commits show as dropped.
- Read the range-diff: explain dropped or changed commits. A commit already on the base disappears by design; anything else missing is a problem.
- Report the branch, base and its SHA, old and new HEAD, conflicts resolved, checks run or skipped and remaining changes.

## Publish the rebased branch

- A rebase request does not permit pushing. When asked, push with a lease pinned to the SHA recorded before the rebase; never plain `--force`.

```bash
. "$(git -C "$REPO" rev-parse --absolute-git-dir)/rebase-vars"
git -C "$REPO" push --no-follow-tags --force-with-lease="refs/heads/$BRANCH:$PUBLISHED_OID" "$PUSH_REMOTE" "refs/heads/$BRANCH:refs/heads/$BRANCH"
```

- `stale info` means the pinned SHA is empty, wrong or outdated. Check the saved value first; if the remote really moved, fetch and reconcile. Never just pin the new SHA.
- An empty `PUBLISHED_OID` means the branch was never published: push normally (everyday.md).
- Rewriting a reviewed branch can reset approvals and restarts CI. Say so.
