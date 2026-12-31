# Live acceptance procedure

This checklist grants no authorization. Use an approved disposable repository on each forge, isolated credentials and CI that cannot deploy or reach production secrets. Record CLI and server versions, actor, expected effects and cleanup scope first.

| Case | Procedure | Evidence required |
| --- | --- | --- |
| Detection | Known host, self-managed host, ambiguous host, alias | Correct forge or a refusal to guess |
| Helpers | preflight and change-state on an open and a merged change | Exact IDs, SHAs, checks, threads |
| Change request | Create draft, update, ready, close, reopen, merge | Actual state read back after each |
| Guards | Merge with a stale SHA; merge with a required check missing | Refusal, no change |
| Fork | Change from a fork, including a deleted source | Source identity and verification flag correct |
| Comments | General, inline on added/deleted/renamed lines, reply, resolve, draft review | Correct IDs and positions; no foreign overwrite |
| CI | Required failure, allowed failure, skipped, manual, never reported, rerun, cancel | None mistaken for passing |
| Search | Scoped text, code and structured queries, more than one page | Coverage and limits reported |
| Planning | Issue CRUD, hierarchy, dependencies, typed items, projects | Independent read-back |
| Failure injection | Timeout after the server accepted a write | Reconciliation instead of duplicate |
| Cleanup | Close test changes, remove test rules and pending runs | Only scoped cleanup |

Record each case as pass, fail, blocked or not run. Do not mark a matrix passed from one happy path.
