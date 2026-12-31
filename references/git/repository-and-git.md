# Stage, commit and push

## Scoped local commit

- Bind worktree owner, branch/HEAD, exact task paths/hunks and existing operations. Inspect interfaces/callers/tests before editing. Ordinary commits must not continue an unrelated merge/rebase; use the operation-specific flow instead.

1. Read git diff --cached --name-only --no-renames -z. Reject unrelated index entries;
   inspect actual hunks even within owned paths. Check untracked/ignored files and
   hidden assume-unchanged/skip-worktree flags separately.
2. Stage exact argv paths using git --literal-pathspecs add -- PATH. `--` alone
   does not disable pathspec magic. Avoid broad add/commit -am in shared trees.
3. Test the intended change and review the final index. Serialize index access;
   Git's index lock does not cover the interval between review and commit.
4. Commit under message/signing/hook policy; use a private message file for multiline
   text. Verify SHA/parents/diff and preservation of unrelated changes afterward.
   A failed hook can change files/index; inspect before retry, never bypass it.

- staged_paths validates UTF-8 path membership only; hunk ownership stays external. Use a dedicated owned worktree when needed; it does not transfer dirty files.

## Explicit push

- Bind exact host/project/ref and intent; a push may execute hooks/start CI. Review push URLs, URL rewrites, push options, followTags and transport trust without exposing secrets. Reject accidental protected/default targets.

- Read git ls-remote --heads REMOTE refs/heads/BRANCH. Distinguish an absent branch from denied/failed transport. Fetch required objects with a scoped verified refspec, without pruning. For existing refs verify merge-base --is-ancestor REMOTE_SHA LOCAL_SHA. Missing objects or concurrent advancement require reconciliation.

- For authorized ordinary fast-forward publication use: `git -c push.followTags=false push --no-follow-tags REMOTE LOCAL_SHA:refs/heads/BRANCH`. Use argv and probe flags. Never rely on implicit upstream/configured refspecs. Normal push blocks non-fast-forward updates; it is not an exact old-SHA lease.
- For required compare-and-swap, use an explicitly authorized lease after reviewing ancestry/ownership. Creation uses an empty expected ref; rewrite pins the exact observed SHA with --force-with-lease=refs/heads/BRANCH:EXPECTED_SHA. Never use unconditional force or a guessed tracking-ref lease vulnerable to background fetch.

- Re-read remote SHA after push. A timeout may follow server success: reconcile, never blindly retry or overwrite another result. Branch deletion is separate.

## Synchronization boundary

- Use lifecycle/conflict/recovery references for owned merges and deliberate manual rebase/cherry-pick/stash. Preserve uncommitted data before synchronization; never stash a peer's work. A server-side rebase (GitLab MR rebase, GitHub update-branch) rewrites the remote without updating local worktrees: poll finitely, fetch/reconcile, then refresh review and CI evidence.
- Local validated candidates pass to the change-request flow; no helper promotes a target ref.

## Inspect, stage, commit and publish commands

```bash
git -C "$REPO" status --porcelain=v1 -z
git -C "$REPO" diff --no-ext-diff --no-textconv
git -C "$REPO" diff --cached --no-ext-diff --no-textconv
git -C "$REPO" diff --cached --name-only --no-renames -z
git -C "$REPO" ls-files -v -z
git -C "$REPO" ls-files --others --ignored --exclude-standard -z
git -C "$REPO" --literal-pathspecs add -- src/example.py tests/test_example.py
git -C "$REPO" diff --cached --check
git -C "$REPO" commit --file "$RUN/commit.txt"
git -C "$REPO" show --format=fuller --stat HEAD
```

- Use commit-messages.md to prepare `commit.txt`. Interactively stage selected hunks with `git -C "$REPO" --literal-pathspecs add -p -- src/example.py` only when the harness supports controlled interaction; inspect the resulting index.
- `ls-files -v` lowercase tags indicate assume-unchanged; `S` indicates skip-worktree. Diagnose hidden changes before certification.
- Choose the remote after environment checks; the example `origin` is not an identity guarantee.

```bash
REMOTE=origin
BRANCH=agent/change
LOCAL_OID=$(git -C "$REPO" rev-parse --verify HEAD)
git -C "$REPO" ls-remote --heads "$REMOTE" "refs/heads/$BRANCH"
# Fetch into a new task-owned tracking ref, not a checked-out branch:
git -C "$REPO" fetch --no-tags "$REMOTE" "refs/heads/$BRANCH:refs/remotes/review/change"
REMOTE_OID=$(git -C "$REPO" rev-parse --verify refs/remotes/review/change)
git -C "$REPO" merge-base --is-ancestor "$REMOTE_OID" "$LOCAL_OID"
git -C "$REPO" -c push.followTags=false push --no-follow-tags "$REMOTE" "$LOCAL_OID:refs/heads/$BRANCH"
git -C "$REPO" ls-remote --heads "$REMOTE" "refs/heads/$BRANCH"
```

- For a new remote branch, a successful `ls-remote` with no matching ref establishes observed absence. Skip fetching that absent branch. Check transport errors separately.
- For an authorized exact-ref update, replace the ordinary push with the lease form below. Verify expected remote OID and ancestry/rewriting scope first.

```bash
git -C "$REPO" -c push.followTags=false push --no-follow-tags --force-with-lease="refs/heads/$BRANCH:$REMOTE_OID" "$REMOTE" "$LOCAL_OID:refs/heads/$BRANCH"
# Creation with an expected-absent branch, under explicit creation scope:
git -C "$REPO" -c push.followTags=false push --no-follow-tags --force-with-lease="refs/heads/$BRANCH:" "$REMOTE" "$LOCAL_OID:refs/heads/$BRANCH"
# Separately authorized deletion, pinned to the observed remote OID:
git -C "$REPO" push --force-with-lease="refs/heads/$BRANCH:$REMOTE_OID" "$REMOTE" ":refs/heads/$BRANCH"
```

- These are alternatives, not successive steps. Re-read the remote after each chosen mutation; on ambiguity reconcile first.
