# Worktree helper: tracked worktrees and validated merges

## Contents

- [When to use it](#when-to-use-it)
- [Set up](#set-up)
- [Work in an owned worktree](#work-in-an-owned-worktree)
- [Trial-merge and validate](#trial-merge-and-validate)
- [Integrate into the target](#integrate-into-the-target)
- [Interrupted runs](#interrupted-runs)
- [Remove the worktrees](#remove-the-worktrees)
- [Results and limits](#results-and-limits)

## When to use it

`worktrees.py` creates worktrees, records what it did, and tests a merge of two branches before anything is changed. Use it when the user wants that record or a validated candidate. For an ordinary worktree use `git worktree add` (SKILL.md, Worktrees). It needs no network or forge.

It **cannot** be used when setup or tests must write inside the tree. `checkpoint`, `sync`, `finish-merge`, `validate` and `remove` refuse while the tree holds any untracked or ignored file, including `node_modules`, virtualenvs, build output and `__pycache__`. In that case work with plain `git worktree` and say that no helper evidence exists.

## Set up

- Choose a task ID, a run ID per worktree and an owner name (letters, digits, `_`, `-`), and reuse them on every command.
- Each worktree is created at `.worktrees/<run-id>` in the main checkout; there is no path option. Use run IDs that name the task.
- The helper adds `/.worktrees/` to the root `.gitignore` when it is missing and reports `gitignore_updated: true`. Commit that line (`chore: ignore .worktrees`) before preparing a candidate, so the target does not move afterwards.
- Keep helper state in one private directory outside the repository. Report the state path, run IDs and owner: they are needed to resume.

```bash
STATE="${XDG_STATE_HOME:-$HOME/.local/state}/git-workflows/$(basename "$REPO")"
mkdir -p -m 700 "$STATE"
ROOT=$(git -C "$REPO" worktree list --porcelain | sed -n '1s/^worktree //p')
TREE="$ROOT/.worktrees/SECT-123"
CANDIDATE="$ROOT/.worktrees/SECT-123-candidate"
OWNER=session-a
python3 "$SKILL/scripts/worktrees.py" inspect --repo "$REPO"
```

## Work in an owned worktree

```bash
BASE_OID=$(git -C "$REPO" rev-parse --verify --end-of-options 'refs/heads/main^{commit}')
python3 "$SKILL/scripts/worktrees.py" create --repo "$REPO" --state-dir "$STATE" --run-id SECT-123 --owner "$OWNER" --task-id SECT-123 --branch feat/SECT-123-change --base-oid "$BASE_OID" --target-ref refs/heads/main
python3 "$SKILL/scripts/worktrees.py" checkpoint --repo "$REPO" --state-dir "$STATE" --run-id SECT-123 --owner "$OWNER"
```

- `ready` means the tree exists. Nothing is installed or tested. The original tree's uncommitted files are not copied.
- Commit in the tree as usual (commit-messages.md). `checkpoint` keeps a recovery ref to the current clean commit.
- To bring newer target commits into a clean tree, `sync` merges a given commit without committing:

```bash
EXPECTED_HEAD=$(git -C "$TREE" rev-parse --verify HEAD)
INCOMING_OID=$(git -C "$REPO" rev-parse --verify --end-of-options 'refs/heads/main^{commit}')
python3 "$SKILL/scripts/worktrees.py" sync --repo "$REPO" --state-dir "$STATE" --run-id SECT-123 --owner "$OWNER" --target-oid "$INCOMING_OID" --expected-head "$EXPECTED_HEAD"
```

```bash
# After resolving and reviewing a merge that sync started:
python3 "$SKILL/scripts/worktrees.py" finish-merge --repo "$REPO" --state-dir "$STATE" --run-id SECT-123 --owner "$OWNER" --message "Merge branch 'main' into feat/SECT-123-change"
```

## Trial-merge and validate

- A candidate is a separate tree holding the target plus your branch. It tests the merge result and changes neither branch. The helper supports merge commits only: if the project squashes or rebases, test that result by hand.
- `preflight` only reports whether the two commits would conflict.

```bash
SOURCE_OID=$(git -C "$REPO" rev-parse --verify --end-of-options 'refs/heads/feat/SECT-123-change^{commit}')
TARGET_OID=$(git -C "$REPO" rev-parse --verify --end-of-options 'refs/heads/main^{commit}')
python3 "$SKILL/scripts/worktrees.py" preflight --repo "$REPO" --source-oid "$SOURCE_OID" --target-oid "$TARGET_OID"
python3 "$SKILL/scripts/worktrees.py" prepare-candidate --repo "$REPO" --state-dir "$STATE" --run-id SECT-123-candidate --owner "$OWNER" --task-id SECT-123 --branch integration/SECT-123 --source-ref refs/heads/feat/SECT-123-change --target-ref refs/heads/main
python3 "$SKILL/scripts/worktrees.py" finish-merge --repo "$REPO" --state-dir "$STATE" --run-id SECT-123-candidate --owner "$OWNER" --message "Merge branch 'feat/SECT-123-change'"
```

- Resolve any conflict and review the staged result before `finish-merge`. A source already contained in the target needs no merge.
- Write the checks: absolute program paths (`command -v python3`), every environment variable they need, no secrets. Turn off output written into the tree. assets/worktree-checks.example.json is the same shape.

```bash
cat > "$STATE/checks.json" <<'CHECK_PLAN_END'
{"environment":{"PATH":"/usr/local/bin:/usr/bin:/bin","PYTHONDONTWRITEBYTECODE":"1"},"checks":[{"id":"suite","argv":["/usr/bin/python3","-B","-m","unittest","discover","-s","tests"],"timeout_seconds":120}]}
CHECK_PLAN_END
python3 "$SKILL/scripts/worktrees.py" validate --repo "$REPO" --state-dir "$STATE" --run-id SECT-123-candidate --owner "$OWNER" --checks "$STATE/checks.json"
python3 "$SKILL/scripts/worktrees.py" handover --repo "$REPO" --state-dir "$STATE" --run-id SECT-123-candidate --owner "$OWNER"
```

- The helper keeps **exit codes only**, not test output, and stops a check whose output passes 64 KiB (avoid verbose flags). To show results or diagnose a failure, run the same command in the candidate yourself, without writing files into it, before `handover`.
- `validate` fails if the tree, inputs, plan, environment or Git configuration change, or a check writes into the tree. `handover` confirms the pass is still current and prints the tested commit. It pushes nothing.

## Integrate into the target

- Opening a pull or merge request: push your feature branch, not the candidate branch.
- Merging locally, only when asked: after `handover`, check that the target checkout is clean and still at the tested target commit, then fast-forward to the candidate commit from `evidence.candidate_oid`.

```bash
git -C "$REPO" switch main
test "$(git -C "$REPO" rev-parse HEAD)" = "$TARGET_OID"
git -C "$REPO" merge --ff-only integration/SECT-123
```

- If the target has moved, start a new run. After the merge, `handover` and `resume` report `stale` or `inputs_changed`: that is expected, do not rebuild.

## Interrupted runs

- Use the same `--state-dir`, `--run-id` and `--owner`. If you do not know them, list `git worktree list` and look in the state directory for a manifest naming the tree; if there is none, leave the tree and ask.
- `resume` only reads and reports. Run `reconcile` **only** if it shows `pending_intent: true`; it records what already happened and never repeats a Git command.
- With a conflicted merge and nothing pending, resolve it and run `finish-merge`.

```bash
python3 "$SKILL/scripts/worktrees.py" resume --repo "$REPO" --state-dir "$STATE" --run-id SECT-123-candidate --owner "$OWNER" > "$RUN/resume.json"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d.get("status"), d.get("pending_intent"), d.get("manifest",{}).get("generation"))' "$RUN/resume.json"
```

```bash
# Only when pending_intent is true; GENERATION is the number printed above.
python3 "$SKILL/scripts/worktrees.py" reconcile --repo "$REPO" --state-dir "$STATE" --run-id SECT-123-candidate --owner "$OWNER" --expected-generation "$GENERATION"
```

- If `create` failed before making the directory and `reconcile` cannot clear it, use a new run ID.
- A merge or rebase you started by hand: `git status` names it; use conflict-resolution.md.

## Remove the worktrees

- Remove only when asked or when you created the tree for this task and it has served its purpose. `remove` deletes the directory and keeps branches and refs.
- `cleanup` only reports what stands in the way; it deletes nothing.

```bash
python3 "$SKILL/scripts/worktrees.py" cleanup --repo "$REPO" --state-dir "$STATE" --run-id SECT-123-candidate --owner "$OWNER"
```

```bash
# Once per run you created: the candidate run, then the worker run.
python3 "$SKILL/scripts/worktrees.py" remove --repo "$REPO" --state-dir "$STATE" --run-id SECT-123-candidate --owner "$OWNER" --expected-head "$(git -C "$CANDIDATE" rev-parse --verify HEAD)"
python3 "$SKILL/scripts/worktrees.py" remove --repo "$REPO" --state-dir "$STATE" --run-id SECT-123 --owner "$OWNER" --expected-head "$(git -C "$TREE" rev-parse --verify HEAD)"
```

- A refusal with `effect=none` means this call removed nothing: read `reasons`. `removal_partial` means an earlier call already removed part of the tree. Never add `--force`.
- If only the registration remains, `git worktree remove "$TREE"` without `--force` clears it. If only the directory remains, keep what matters and ask before deleting it.

## Results and limits

Each command prints one JSON object. Act on `status`, `state`, `next_action` and `reasons`; troubleshooting.md explains the codes.

| status | Exit | Meaning |
| --- | --- | --- |
| `ok` | 0 | The command succeeded; `state` says what exists |
| `needs_commit` | 0 | A merge is staged: review, then `finish-merge` |
| `conflict` | 2 | Unmerged files: resolve |
| `needs_merge` | 2 | A reused candidate lacks the source commit: `sync` it |
| `dirty` | 2 | Files changed or ignored data present |
| `stale` | 2 | Inputs moved since the pass: validate again or start a new run |
| `retained`, `blocked`, `operation_error`, `validation_failed` | 2 | Nothing further happens until you read `reasons` |

- Needs Linux, Python 3.12+ and a repository that is not bare, unborn, sparse, shallow, partial, LFS or using submodules.
- Listings over 2 MiB fail (`inventory_limit` or `output_limit`), roughly above 20,000 tracked files: use plain `git worktree`.
- One writer per worktree. Locks cover helper calls on one machine only, not editors or other tools. Checks, hooks and filters run real code.
