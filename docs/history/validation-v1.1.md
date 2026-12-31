# Validation evidence

Historical release evidence. Use ../validation.md and current contracts for v1.2.

Release 1.1.0 • 15 October 2026 • Linux • Python 3.12.14 • Git 2.51.1

## Observed results

| Check | Observation | Scope |
| --- | --- | --- |
| Full automated suite | 155 tests passed | 88 existing GitLab/read/Git contracts plus 67 local worktree, evidence and recovery tests; actual disposable repositories and targeted failure injection |
| Local lifecycle | Creation, matching reuse, checkpoint, merge, separate candidate, explicit commit, validation, handover and resume | PASS; SHA-1 core flow and SHA-256 creation/checkpoint; no network |
| Preservation | Original staged index and staged/unstaged/untracked/ignored file bytes unchanged | PASS; independent checks on file content and index, not only status |
| Recovery/concurrency | Concurrent create processes, cooperative locks, intent/outcome gaps, generation checks, interrupted checks | PASS; one host/local filesystem, not hostile/distributed writers |
| Combined behavior | Both branches pass alone; combined candidate violates invariant | PASS: candidate validation fails, handover blocked and state retained |
| Conflict structures | Text, add/add, modify/delete, rename/rename, rename/delete, binary, file/directory, mode | PASS for observed index/result semantics; no automatic semantic resolution |
| Manual recovery examples | Rebase stage identities/abort; exact stash OID across shared-list changes and restoration conflict | PASS for these fixtures; rebase/stash are not automated helper modes |
| Freshness | Source/target/candidate/config/check plan changes; plan read race; test edits/ignored output | PASS: stale or dirty evidence cannot certify handover |
| LFS guard | Installed driver alone allowed; actual effective attributes/committed policy block | PASS regression tests; incoming gitlink rejected before checkout |
| Installer | bash -n and --check-local | PASS, Python/Git present; full --check correctly blocks absent glab |
| Metadata and structure | quick_validate; authored relative links, Python syntax, JSON, source preservation, entry-point size | PASS; scope is this package's authored syntax, not a general Markdown validator |
| Full portable-creator checker | Optional authoring packages jsonschema/markdown_it unavailable | NOT RUN; no third-party packages required at runtime |
| Fresh-agent workflow | Create, independently changed target, candidate, meaningful checks, fresh-process handover/resume, later target movement, ignored database | PASS after explicit stable-environment revalidation; findings below |
| ZIP | Source inventory, hashes, byte comparison and archive integrity | PASS after packaging; no authenticity/signature claim |
| Live GitLab operations | glab unavailable, no authenticated disposable server | NOT RUN; live-validation.md remains the adoption checklist |
| Automatic cleanup/promotion | Intentionally no such helper mutations | EXCLUDED; owner-led cleanup and GitLab publication have separate contracts |
| Other OS/distributed filesystem/harness discovery | No full deployments exercised | NOT RUN; no support claim |

Exact automated output is in [test-results.txt](test-results-v1.1.txt). Historical
v1.0 evidence, including earlier fresh-agent GitLab scenarios, remains in
[validation-v1.0.md](validation-v1.0.md). No GitLab MR, note, approval, pipeline,
merge or remote credential was created by this release validation. Saving the
skill's source repository is separate from GitLab runtime behavior.

## Fresh-context workflow evidence

A fresh agent was given the skill path and a local task, without the expected
answers or a diagnosis. It used a fresh disposable repository. The scenario kept
an unrelated file with staged and unstaged edits in the original checkout, added
a worker discount calculation, independently changed target price, and built a
separate merge candidate. Its combined check exercised normal/zero/full discount,
negative quantity/discount and excessive discount inputs.

Observed frozen source: 9e961198ab2fc838f766fab20c6cd3d00178d668.
Frozen target: 8e7431b2e46e118dafa102dac99e7bfda0e4d372.
Candidate: bb8da1b0dea2345bac838b5f36c6ce25434d4615, independently verified
with exact target/source parents. Original contents and staged/unstaged diffs
were preserved. Successful handover reported publication not_requested; no target
promotion or remote action occurred.

After target advanced to 266b7da335a5c32d184c2cd372912b16146bff25,
handover returned exit 2 / inputs_changed. An ignored SQLite database was then
added to the candidate. Cleanup returned retained and left its bytes intact
(SHA-256 6670f3cb3f85cb6242c4d2c239ae487d240dcd2ffdb33a92bd6f342760857d64).
It reported ignored data, unproven target ancestry and unresolved external
resource/retention ownership. This validates the retained-report contract, not
an unimplemented removal algorithm.

The exercise loaded only the router, relevant environment/Git/lifecycle/
integration/recovery/troubleshooting references and worktree contracts, then
inspected selected helper functions to diagnose the following issues.

## Findings and fixes

1. Initial LFS detection rejected a non-LFS repository because system Git config
   installed a filter driver. The exercise continued in explicit isolated fixture
   config. The release now inspects effective tracked-file attributes and committed
   LFS policy instead. Regression tests cover installed-only and info attributes.
2. An initial fresh call found only environment_digest changed, so validation was
   correctly stale. Follow-up inspection found invocation-ID and proxy-setting
   names changing between host calls; no values were recorded. The agent selected
   a stable declared environment, reran the checks, then completed a fresh-process
   handover. That environment selected Git 2.43.0, accurately reflected in evidence.
   Full release tests remain Git 2.51.1. Documentation now explains the requirement.
3. Stale resume initially returned exit 0 alongside retained/stale JSON. It now
   returns a distinct stale status and exit 2. The actual state remains preserved.
4. Reviewing reconciliation found an unnecessary second journal write when a
   failed merge commit left MERGE_HEAD active. Recording the operation kind and
   outcome is now one atomic update. A failing-hook/reconcile/finish regression
   verifies the single generation increment and successful recovery.
5. The check plan is hashed again after parsing and before execution. A regression
   changes it in that gap and verifies no check is certified or executed from a
   different plan than the fingerprint.

6. Final interface review found that a newly constructed Store treated an existing
   matching owned tree as a nested-path collision before checking its run identity.
   Exact-path reuse now reaches the existing owner/run/branch/base guards; genuine
   nesting still fails. The duplicate-create regression now reconstructs Store
   before checking idempotent reuse.

All code refinements above passed the full 155-test release suite. The independent
forward exercise preceded the final LFS/status refinements; do not relabel it as
a second complete post-refinement agent run. Its findings are covered by focused
regression tests and the full suite.

## Adoption boundary

The integrated helper is ready for use within its documented local capability
profile. Its owned workspace/merge-candidate behavior is exercised; automatic
rebase/squash/stash, cleanup, target promotion and distributed locking are excluded.
Repository-specific setup/baseline/test adequacy and trusted executable code remain
caller responsibilities. Validate actual GitLab/glab/edition capabilities and
remote mutation recovery in a disposable project before relying on production
publication. Never relabel fixture, documentation or skipped checks as live proof.
