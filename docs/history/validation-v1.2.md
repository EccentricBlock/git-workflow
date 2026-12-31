# v1.2 validation evidence

15 October 2026 · Linux · Python 3.12.14 · Git 2.51.1

## Release checks

| Check | Result and boundary |
| --- | --- |
| Automated suite | 182 tests passed: all 155 prior tests plus 27 regression tests; real disposable Git repositories and synthetic GitLab responses |
| State/recovery | Repeated conflicts, incomplete preparation, dirty reuse, needs-commit reuse, external abort, interrupted reconciliation, failed tests and legacy evidence exercised |
| Preservation | Hidden-index flags block; unsupported staged LFS policy cannot advance HEAD; unrelated index/files and ignored database preserved |
| Validation environment | Explicit complete environment executes without unselected inherited variables; normalized variables, host drift, plan mutation and old-contract invalidation exercised |
| GitLab read boundaries | MR lifecycle races, normalized diff refs, missing job status, URL port zero, Git overrides and diff payload separators exercised |
| Independent revised workflow | Completed conflict resolution, combined tests, validation and fresh-process handover; cleanup retained an ignored SQLite database |
| Installer | Shell syntax and local dependency checks passed; local check does not invoke glab; unsupported runtime blocks |
| Package structure | Skill metadata, relative links, Python syntax, JSON assets, original-spec byte preservation and archive inventory checked |
| Live GitLab/glab | Not run: glab and an authenticated disposable deployment unavailable |
| Other systems | Windows/macOS, distributed filesystems, hostile writers and general harness discovery not certified |

Exact suite output is in [test-results.txt](test-results-v1.2.txt). The optional portable
creator checker was not run because its authoring dependencies jsonschema and
markdown_it were unavailable; runtime helpers use the standard library. Historical
evidence is in history/ and does not substitute for this release's checks.

## Independent flow

A fresh agent received the revised skill and a local task without expected
results or diagnoses. It created a new disposable repository while retaining
unrelated staged, unstaged and untracked work in the original checkout.

The source branch added name trimming; the target added an empty-name fallback.
Preparation produced a text conflict. Repeating it from a fresh process returned
conflict/reused=true/effect=none with unchanged manifest generation, without
replaying the merge. The agent inspected all three stages and combined both
behaviors as `name.strip() or "Guest"`. Six checks included whitespace-only,
Unicode whitespace, nonblank names and internal spacing.

The candidate's exact parents matched target and source. Validation used the
documented explicit environment. Handover in a separate process with changed
incidental host variables returned ok/validated/publication_status=not_requested.
Adding an ignored SQLite database then made evidence stale. Cleanup reported
retained, ignored data and unproven target ancestry, and preserved the database
bytes and row. Original status and staged/unstaged binary diffs matched before
and after; untracked content survived.

| Evidence | Observed value |
| --- | --- |
| Source | 57dcd4bda8c6f10411e3b598a9396b7fb8c8994e |
| Target | d6a78b8f494d313dfb1b7b8dad21e4a82a89a81b |
| Candidate | 584b79265e9fbee9a7ac6cb44e661e848c03f7e5 |
| Candidate tree | 413c1435624ee65d9c2d10d58e68bb9b5f2e35b7 |
| Retained database SHA-256 | 6bab443e210e92f9717486126cfd890be244f56333ca54d0490391dfa7712e47 |

This run followed the v1.2 code corrections. A separate pre-revision exercise
reproduced v1.1's misleading successful status for an unresolved reused candidate.
Focused regressions also reproduced hidden-index and post-commit rejection defects
against the previous implementation. See [review-v1.2.md](../review-v1.2.md).

## Limits and upgrade

No remote MR, note, approval, pipeline or merge was created. Local candidate
success establishes neither remote freshness nor merge/retention policy. Use
[live-validation.md](../live-validation.md) for deployment checks. Cleanup is a
retention assessment, not automatic deletion; target promotion remains procedural.
Older manifests are readable, but v1.1 passing evidence must be regenerated under
validation contract 2. Test counts describe exercised cases, not completeness.
