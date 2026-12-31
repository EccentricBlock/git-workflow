# Everyday Git

## Contents

- [Look before changing](#look-before-changing)
- [History and blame](#history-and-blame)
- [Branches and updating](#branches-and-updating)
- [Stage and commit](#stage-and-commit)
- [Push](#push)
- [Stash, worktrees and cleanup](#stash-worktrees-and-cleanup)
- [Clone, remotes and ignored files](#clone-remotes-and-ignored-files)

## Look before changing

```bash
git -C "$REPO" status --porcelain=v1 --branch
git -C "$REPO" diff --no-ext-diff --no-textconv
git -C "$REPO" diff --cached --no-ext-diff --no-textconv
git -C "$REPO" ls-files --others --exclude-standard
git -C "$REPO" ls-files -v | grep -v '^H'
```

- `status` also names a merge, rebase, cherry-pick or revert in progress. `git ls-files -u` lists unresolved files even when it names none.
- The last command lists files whose changes `status` hides (lower-case tag: assume-unchanged; `S`: skip-worktree). No output is normal.

## History and blame

```bash
git -C "$REPO" log --oneline --decorate -20
git -C "$REPO" log --oneline "refs/remotes/origin/$BASE..HEAD"
git -C "$REPO" diff --no-ext-diff --stat --merge-base "refs/remotes/origin/$BASE"
git -C "$REPO" show --stat "$COMMIT_OID"
git -C "$REPO" log -p --follow -- src/example.py
git -C "$REPO" blame -L 10,40 -- src/example.py
git -C "$REPO" log -S'function_name' --oneline
git -C "$REPO" grep -n -e 'pattern'
```

- `BASE` is the target or default branch. `--merge-base` shows only this branch's work.

## Branches and updating

- Follow the repository's branch naming; include the ticket ID when there is one (`feat/SECT-123-token-refresh`).
- Start a branch from a freshly fetched base, not from whatever is checked out.
- Switching carries uncommitted changes along or refuses. If it refuses, commit on the right branch or use a worktree; do not discard or stash someone's work to get past it.

```bash
git -C "$REPO" fetch --no-tags origin main
git -C "$REPO" switch -c feat/SECT-123-token-refresh origin/main --no-track
git -C "$REPO" switch main
git -C "$REPO" fetch origin
git -C "$REPO" merge --ff-only '@{u}'
```

- “Pull” or “update main” means the last two commands on that branch. If `--ff-only` fails, both sides have commits: rebase (rebase.md) or merge (conflict-resolution.md) as the project prefers. Avoid a bare `git pull`, whose behavior depends on configuration.
- To bring the latest base into a feature branch, rebase it if only you write to it, otherwise merge the base into it.
- A feature request made while on the default branch: create the branch first; uncommitted changes come with you.

## Stage and commit

- A request to commit covers the changes in the tree that belong to the task, whoever typed them. Leave unrelated or unexplained changes uncommitted and name them in your report.
- Stage exact paths. `--literal-pathspecs` stops Git reading `*` or `:` in a path as a pattern. Avoid `add -A` and `commit -a` where unrelated changes exist.
- If unrelated files are already staged, leave them staged and commit by path: `commit --file F -- <paths>`. This takes each named file's whole working-tree content, so add new files first and do not use it on a file that also has changes to leave out. Git refuses it during a merge.
- To stage only some hunks without a terminal, save the diff, delete the unwanted hunks from the copy and apply it to the index.

```bash
git -C "$REPO" --literal-pathspecs add -- src/example.py tests/test_example.py
git -C "$REPO" diff --cached --check
git -C "$REPO" commit --file "$RUN/commit.txt"
git -C "$REPO" --literal-pathspecs commit --file "$RUN/commit.txt" -- src/example.py tests/test_example.py
git -C "$REPO" show --stat HEAD
```

```bash
git -C "$REPO" diff -- src/example.py > "$RUN/hunks.patch"
# Edit hunks.patch so it holds only the wanted hunks, then:
git -C "$REPO" apply --cached --recount "$RUN/hunks.patch"
git -C "$REPO" diff --cached -- src/example.py
```

- Message format: commit-messages.md. Do not change Git configuration to make a commit succeed.

## Push

- Push when the request includes it (“push”, “open a PR”). A push can run hooks and start CI.
- Name source and destination so configuration cannot redirect them, and set the upstream for later commands.

```bash
BRANCH=$(git -C "$REPO" branch --show-current)
git -C "$REPO" push --no-follow-tags --set-upstream origin "refs/heads/$BRANCH:refs/heads/$BRANCH"
git -C "$REPO" ls-remote --heads origin "refs/heads/$BRANCH"
```

| Push fails with | Do |
| --- | --- |
| `non-fast-forward`, `fetch first` | The remote has commits you lack. Fetch, inspect them, rebase or merge, push again. Do not force |
| `stale info` | A lease value is wrong, empty or outdated. Check the value you passed before anything else |
| `protected branch`, `pre-receive hook declined` | Push a feature branch and open a change request; do not bypass |
| `403`, `Permission denied`, host key error | Report it. Check the remote URL and login; never disable verification |
| Timeout | It may have succeeded: `ls-remote` before retrying |

- Forcing is only for a rewrite you were asked to publish. Pin the SHA you saw, never use plain `--force`:

```bash
git -C "$REPO" push --no-follow-tags --force-with-lease="refs/heads/$BRANCH:$PUBLISHED_OID" origin "refs/heads/$BRANCH:refs/heads/$BRANCH"
```

- Delete a remote branch only when asked:

```bash
git -C "$REPO" push --force-with-lease="refs/heads/$BRANCH:$PUBLISHED_OID" origin ":refs/heads/$BRANCH"
```

## Stash, worktrees and cleanup

- Stash only your own or the user's named changes, with a message. The stash list is shared by all worktrees.

```bash
git -C "$REPO" stash push --include-untracked --message 'SECT-123 parked'
STASH_OID=$(git -C "$REPO" rev-parse --verify refs/stash)
git -C "$REPO" stash apply --index "$STASH_OID"
git -C "$REPO" stash list --format='%gd %H %s'
```

- Check that `stash push` created a new entry: with nothing to stash it succeeds and `refs/stash` is an older one. Drop an entry only after restoring it, by the selector that lists the same SHA.
- Worktrees live in `.worktrees/` in the main checkout (SKILL.md, Worktrees). To check out an existing branch there:

```bash
git -C "$ROOT" worktree add "$ROOT/.worktrees/existing" feat/existing
git -C "$ROOT" worktree list
```

- Cleaning up merged branches is deletion: do it when asked. Update the target branch first (`fetch`, then `merge --ff-only`), or `branch -d` reports the branch as unmerged. After a squash or rebase merge `-d` still refuses: use `-D` only when the forge shows the request merged and the branch tip equals the merged head.

```bash
git -C "$REPO" branch --merged "refs/remotes/origin/$BASE"
git -C "$REPO" fetch --prune origin
git -C "$REPO" branch -d -- "$BRANCH"
```

## Clone, remotes and ignored files

```bash
git clone "$URL" "$REPO"
git -C "$REPO" remote -v
git -C "$REPO" remote add upstream "$UPSTREAM_URL"
git -C "$REPO" fetch upstream
git -C "$REPO" check-ignore -v -- config/local.env
git -C "$REPO" rm --cached -- config/local.env
```

- In a fork, `origin` is usually yours and `upstream` the project: branch from `upstream`, push to `origin`, open the change request against `upstream`.
- Ignoring a file does nothing while it is tracked: add the pattern to `.gitignore`, `git rm --cached` it and commit both. Its history remains; for a secret see history.md.
- Remote URLs can contain credentials; do not print those.
- Tags and releases are outside this skill: say so and follow the repository's release instructions.
