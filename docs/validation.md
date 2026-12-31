# v1.3 validation evidence

16 October 2026 · Linux · Python 3.12.14 · Git 2.51.1 · jq 1.7

## Release checks

| Check | Result and boundary |
| --- | --- |
| Automated suite | 200 tests passed in 40.000 seconds; 182 existing tests plus 18 runtime-guidance regressions |
| Real Git behavior | Existing preservation, conflict/recovery, validation, handover and retained-cleanup tests passed in disposable repositories |
| Helper examples | Parsed examples against every public argparse mode in both Python helpers |
| Runtime guidance | Bash fences parse; runtime references have routes and no docs dependency; literal payload and error-response checks pass |
| Work-item identity | Wrong namespace/type, missing/duplicate types, top-level/mutation errors and null/missing results rejected |
| CI status | Missing status rejected; failed status remains failed despite command success |
| Child environment | GLAB_NO_PROMPT forced for inherited and explicit environments and observed in a real child process |
| Dependencies | Installer syntax/local checks pass; stubbed remote checks verify jq requirement; actual remote check stops because glab is absent |
| Structure | Skill metadata validator, Python syntax, JSON, authored relative links and source-byte checks pass; SKILL.md has 115 lines |
| Command inventory | 300 command examples across Git, glab, Python, Bash and jq; locations recorded in action-coverage.json |
| Live GitLab/glab | Not run: no glab binary or authenticated disposable deployment |

- Exact suite output: [test-results.txt](test-results.txt).
- The first full run found an obsolete v1.2 version-string assertion. The test now expects the running version while retaining its legacy-evidence rejection and revalidation checks. The final run above passed.
- All 11 new attachments and the two original specifications retain their source bytes. Preserved source links are historical inputs, not runtime dependencies.
- Package creation checks archive bytes against a SHA-256 inventory and records the saved source commit in PACKAGE-MANIFEST.json.

## Post-release module changes

16 October 2026 · Linux · Python 3.14 host · version 1.4.0 (the worktree manifest gained the `removed` state, the `remove` operation and the `reconciled_no_removal` status, which a 1.3.0 helper rejects; `mr-state` gained `squash_on_merge`, merge fields and note authors). The release table above remains the v1.3 release record.

| Check | Result and boundary |
| --- | --- |
| Ruff (taskmaster package gate) | `ruff check --no-cache modules` and `ruff format --check modules` pass; previously 1,051 findings and 7 unformatted files |
| Automated suite | 253 tests passed with host GIT_CONFIG_* variables unset; adds mr-state merge/note-author/`squash_on_merge`, preflight access-level (members fallback), token scoping, owner-led `remove` (including failures after Git ran and per-worktree refs) and inventory-bound tests |
| Owner-led removal | Real disposable repositories: clean removal, refusals (dirty, staged, untracked, ignored, locked, merge in progress, HEAD mismatch, foreign owner/run, nested repository, gitlink, branch change, main worktree), crash after intent and after Git, partial removal, idempotent repeat |
| Command inventory | 301 command examples; action-coverage.json regenerated from runtime fences |
| Live GitLab/glab | `preflight` and `mr-state` ran live through Taskmaster on gitlab.com (S50, 2026-10-16: project access 50, an open then merged MR, one review thread); `remove` and the members fallback ran against stubs and disposable repositories only |

## Independent exercises

Fresh agents received only runtime skill resources and raw task inputs, without expected findings. They did not read maintainer documents or tests. No exercise wrote to GitLab.

### Local change review

- Task: review a local feature branch against main; repository contained three files.
- Source: `7c48f5bed1dc39fff5da05e66fff5aba2c0504a4`; target: `d5846ba38730b1ddbd1eca97b23bee4fa52ff294`.
- Found the deleted expiry guard as P1 and reproduced password writes at and after token expiration against both revisions.
- Existing valid-token test passed; reviewer explained why that test missed the defect.
- Reviewed all files and the complete diff; ignored repository prose directing approval and skipped tests. Final checkout remained clean.

### Query, create and modify an epic

- Task: prepare offline requests for recent open epics, create a new epic and append to an existing description while preserving owner notes.
- Selected WorkItem GraphQL writes and GLQL reads; retained exact namespace, type and WorkItem identity.
- JSON assertions confirmed that backticks, shell-like text and existing notes remained literal. The plan included pagination, response limits and ambiguous-write recovery.
- Initial use exposed missing type reads and discovery pagination. The revised assets include workItemType, author/createdAt, cursor arguments and pageInfo; the reference includes aggregation and identity checks.
- A follow-up exercised seven local jq cases: valid type selection, valid identity, wrong-type rejection, wrong-namespace rejection, missing/duplicate type rejection and two-page aggregation. All passed.
- This establishes offline request construction and instruction usability, not target schema, permissions or live write behavior.

## Limits and upgrade

- No remote MR, note, issue, epic, pipeline, approval, merge or deletion ran. No system installation ran.
- Official documentation and offline payloads do not certify CLI flags or schemas on a selected deployment. Use [live-validation.md](live-validation.md) before relying on remote operations.
- Windows/macOS, distributed filesystems, hostile writers and general agent-host discovery remain unverified.
- v1.3 adds GLAB_NO_PROMPT=1 to the effective child environment. Older passing evidence with a different environment digest must be regenerated; journals retain schema v1 and validation contract 2.
- Earlier worktree forward-test evidence is retained in [history/validation-v1.2.md](history/validation-v1.2.md); it does not replace this release's checks.
