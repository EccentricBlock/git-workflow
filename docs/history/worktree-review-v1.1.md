# Worktree specification: review and integration decisions

Historical release evidence. Use ../validation.md and current contracts for v1.2.

Version 1.1.0 • 15 October 2026. The unmodified input is
[worktree-source-spec.md](../worktree-source-spec.md). This review distinguishes
implemented behavior from agent procedures, exclusions and unverified claims.

## Contents

- [Assessment](#assessment)
- [Decisions and improvements](#decisions-and-improvements)
- [Integration architecture](#integration-architecture)
- [Acceptance coverage](#acceptance-coverage)
- [Maintenance priorities](#maintenance-priorities)

## Assessment

The specification correctly treats worktrees as separate working directories and
indexes over a shared repository, not isolated clones or process sandboxes. Its
strongest requirements are preserving the original workspace, recognizing shared
refs/config/stash, recording mutation intent, separating textual mergeability
from behavioral correctness, and validating the actual combined candidate. The
emphasis on exact object IDs and cleanup as a separate decision is retained.

It is a design and acceptance specification, not an implementation. Its research
experiments do not certify its proposed helper, a GitLab deployment, distributed
coordination or another operating system. The large proposed interface should not
be copied into a CLI whose guards, recovery and evidence have not been implemented.
This release implements a narrow executable contract and supplies explicit
procedures for the remaining workflows. It does not claim the entire acceptance
matrix as automated support.

Worktrees are a Git capability. Keeping a separate competing worktree skill would
split ownership, recovery, history policy and publication authority across two
entry points. The integrated router now permits local Git worktree work without
glab/authentication while retaining GitLab-specific host/project/API checks at
the remote boundary. It does not become a GitHub or generic forge API skill.

## Decisions and improvements

| Specification concern | Critique or missing concrete choice | Implemented decision |
| --- | --- | --- |
| Ownership | A label or directory name does not authenticate an owner | Explicit run/owner/task IDs plus common-dir identity, registration, branch and workspace inode checks; trusted cooperative local users only |
| Locking | Git worktree lock is registration protection; a journal mutex is not session-long editing ownership | Nonblocking flock keys for run/workspace/registration/target; one writer between commands; no stale-lock unlinking or distributed guarantee |
| Durable state | Writing JSON alone does not prevent clobbering, torn writes or a lost mutation outcome | Private external state, exclusive first write, generation checks, atomic replacement, file/directory fsync, intent before effect and observed outcome after |
| Retry | Repeating a command after timeout can duplicate or obscure its effect | No automatic mutation retry; reconcile exact observed state with expected journal generation without replay |
| Recovery checkpoint | Ref protection preserves commits, not staged, untracked, ignored or database data | Unique compare-and-create refs; checkpoint requires clean owned tree; separate file-preservation procedure |
| Creation | Creating a branch/tree is not project setup or proof that tests passed | ready means layout created; baseline/setup remain explicit required agent steps; no automatic setup script execution |
| Dirty original | Moving someone else's staged changes cannot be inferred safely | New tree uses explicit committed base; original index/files stay intact; existing mixed work needs owner coordination |
| Merge policy | no-commit alone does not prevent fast-forward movement; inherited settings can expand effects | Fixed ort/no-ff/no-commit, no autostash, disabled automatic rerere, overridden branch mergeOptions, ignored-file preservation gate |
| LFS | Installed filter configuration is common even in repositories that do not use LFS | Detect effective tracked-file attributes and committed policy markers; reject actual/incoming LFS use, not driver installation alone |
| Conflict resolution | A preferred side or confidence label is not semantic evidence | Inspect stages and operation-specific commit identities; resolve only from requirements and meaningful checks; no universal ours/theirs choice |
| Candidate | Testing worker and target separately misses their interaction | Dedicated target-based candidate merging frozen source; workers/target remain unchanged; meaningful combined-failure regression test |
| Freshness | Passing tests can become stale with unchanged branch names | Bind source/target/candidate OIDs and tree, merge policy, exact check plan, Git config, environment and runtime versions; recheck before/after checks and handover |
| Environment | Host invocation/proxy variables may vary between commands | Conservative hash invalidation; document stable declared execution environment and require revalidation on legitimate changes; no stored environment values |
| Promotion | A local target lock ends before a later API call and cannot serialize other hosts | Handover emits evidence only; existing GitLab workflow owns publication, policy, merge strategy, server freshness and final integration evidence |
| Cleanup | Clean Git status and normal worktree removal do not protect ignored databases or prove process ownership | Helper always retains; owner-led deletion requires separate inventory, resource ownership, integration and retention proof |
| Portability | A broad platform claim exceeds tested fcntl/process/filesystem behavior | Linux/Python 3.12 and tested Git capabilities; single host/local filesystem; fail explicitly for unsupported layouts |
| External examples | Moving upstream packages are neither audited dependencies nor pinned implementations | No Worktrunk/superpowers install or copied runtime; use native Git and Python standard library |

## Integration architecture

The existing GitLab read helper remains read-only. Its bounded process runner now
optionally returns an exit status; its default bytes-returning contract is
unchanged. The new worktree helper owns local worktree/branch/recovery-ref/merge
mutations and check evidence. Remote writes remain in existing GitLab runbooks.
There is no second authority that silently merges or publishes a target.

Progressive disclosure is operation-based:

1. Metadata triggers GitLab operations and local worktree lifecycle requests.
2. SKILL.md supplies core invariants and one-hop task routing.
3. Four focused references cover lifecycle, conflicts, integration and recovery.
4. scripts/worktrees.py executes bounded deterministic mechanics. Detailed CLI,
   state and support contracts plus a runnable example live in docs/.
5. README.md and docs/ preserve design context, source specs, limitations, testing
   evidence and maintenance guidance as explicitly requested by the user.

The source's broad lifecycle is preserved conceptually, with precise code labels:
created layout becomes ready; edits are observed as working; unmerged index means
conflicted; candidate is not validated until checks pass; uncertain/failed/stale
work is retained. Local publication stays not_requested. The GitLab action record
separately owns submitted/integrated. cleaned is never emitted by this helper.

## Acceptance coverage

Automated rows refer to actual disposable Git repositories and failure injection
in test_worktrees.py/test_worktree_recovery.py, plus existing test_guard.py.
Procedural rows are deliberately not claims of executable helper support.
See [validation](validation-v1.1.md) for exact observed results and remaining gates.

| Source acceptance area | Release coverage and limits |
| --- | --- |
| Discovery | Automated ordinary/linked/detached identity; bare/unborn/sparse/partial/submodule/LFS rejection. Shallow rejection implemented but not separately exercised. SHA-1 and SHA-256 creation/checkpoints exercised. |
| Identity | Automated owner/run/generation/path/branch/common-dir checks; symlink, traversal and moved/replaced paths refused. Trusted state is not an adversarial authentication protocol. |
| Paths/refs | Existing guard tests option/pathspec/shell injection and malformed refs; worktree fixtures preserve newline names and support spaces/Unicode. NUL parsing and argv execution; invalid UTF-8 metadata rejected. |
| Creation | Exact base, collisions, matching-only reuse, branch registration and interrupted creation tested. No force branch reset or foreign-tree adoption. |
| Original workspace | Automated byte-for-byte staged index, staged/unstaged/untracked/ignored data preservation; fresh workflow separately preserves staged/unstaged contents and diffs. |
| Concurrency | Actual concurrent create processes, cooperative run/workspace locks and target handover contention tested; later source/target/candidate mutation invalidates evidence. Target promotion and hostile concurrent writers excluded. |
| Shared state | Common-dir identity, shared stash OID despite new stash top, and worktree-lock non-exclusion tested. Never infer process isolation. |
| Setup | Procedural baseline/setup/resource checks only. No helper setup automation or port/database allocation. Timeout/hook/check changes tested; resource collisions must be resolved by owner. |
| Baseline | Agent records existing failures separately. Candidate runner requires a nonempty reviewed plan; failed/skipped/unrun checks cannot produce passing evidence. No automated baseline-comparison engine. |
| Merge/rebase | Clean/conflicted/no-fast-forward merge and commit parents tested. Manual rebase-side and abort fixture exercised; repeated/empty/already-applied/preserve-merges rebase automation excluded. |
| Inherited configuration | Autostash/mergeOptions override, hook failure and ignored collision preservation tested. Rebase runbook requires no-autostash/no-update-refs; no rebase helper mode. |
| Conflict sides | Ordinary merge and manual rebase object-stage identities verified; missing stages tested. No automatic semantic resolver. |
| Structural conflicts | Add/add, modify/delete, rename/rename, rename/delete, file/directory, binary and mode behavior tested. Directory-rename policy and arbitrary semantic resolutions remain reviewed procedures. |
| Preservation | Recovery ref collision cannot overwrite; dirty checkpoint refused. Original file preservation tested independently from committed recovery. |
| Stash restoration | Explicit OID retained across shared-list changes and restoration conflict tested. Autostash disabled; rebase-autostash completion scenario excluded from helper automation. |
| Rerere | Automatic reuse disabled in helper. Opt-in reuse requires unstaged review and tests in runbook; no claim of automatic stale-resolution recognition. |
| Generated/dependency data | Runbook covers manifest-first regeneration, exact tools, migrations and nondeterminism. No generic generator/database resolver; test side effects invalidate clean evidence. |
| Preflight | Clean/conflicted/missing/invalid objects and malformed conflict output tested; failure is retained, not success. Single merge only; unsupported Git options are operational failures; no batch parser. |
| Combined behavior | Two independently passing branches produce a failing combined invariant; validation and handover blocked, files retained. Fresh pricing scenario also tests successful combined behavior. |
| Validation freshness | Target/source/candidate/config/plan changes, plan read race, tracked/ignored check outputs tested. Environment hash change independently observed. External service state/tool binary content not attested. |
| Publication | Existing stale-push/local bare-remote tests and GitLab guarded mutation/reconciliation procedures retained. Worktree helper never publishes; timeout/permission/force-update live server matrix not run. |
| Forge adapter | Existing pipeline provenance, required jobs, forks and changed source fixture contracts retained. Merged results/trains remain deployment-specific; live GitLab not run. |
| Crash recovery | Intent/creation/checkpoint/conflict/merge commit/failed commit/interrupted validation recovery tested. Successful publication/partial deletion crashes outside helper scope because those mutations are absent. |
| Cleanup | Always retained, including dirty/untracked/ignored/unmerged and ownership uncertainty. Fresh ignored SQLite database retained byte-for-byte. No automatic cleanup, resource teardown or prune to certify. |
| Squash/rebase integration | Explicitly outside automated candidate policy; use actual forge evidence and reviewed strategy-specific validation, otherwise retain. Ancestry failure never authorizes deletion. |
| Failure injection | Disk/write errors, malformed manifest, lock contention, broken hooks, timeout/interruption and bounds tested. OS/filesystem behavior outside Linux local host remains unverified. |
| Audit/reporting | Structured intent/outcome/check status; raw check stderr withheld, stdout digests only; statuses distinguish local validated from publication. No claim that hashes make arbitrary output secret-free. |

The exclusions are operational boundaries, not tests silently relabeled as passes.
This release completes the integrated local merge-candidate contract. It does not
claim universal worktree automation or production GitLab certification.

## Maintenance priorities

Add capabilities only with an explicit owner and failure contract. The next useful
extensions are a declared toolchain/environment profile, repository-specific
baseline/setup adapters, and strategy-specific candidate builders. Before adding
cleanup, implement a resource inventory and retention authority. Before adding
promotion, implement a single authority spanning freshness, policy, actual update
and reconciliation; a target flock alone is insufficient.

Keep the supplied sources as historical evidence. Change runtime instructions,
code, contracts and meaningful regression tests together. Do not restore a broad
claim merely because it appears in the proposed interface or research checklist.
