# Disposable GitLab acceptance procedure

Status: NOT RUN in this release. This checklist supplies no authorization to
modify a real GitLab project. Use an explicitly approved disposable project and
fork, isolated credentials and CI that cannot deploy or access production secrets.
Record glab/server versions, actor, expected effects and cleanup scope first.

| Case | Procedure | Evidence required |
| --- | --- | --- |
| Capability/auth | Probe all selected command help; query explicit host, project, actor | Exact versions, IDs and redacted capability record |
| Local change | Dedicated worktree, normal plus newline/space paths, hook failure | Correct index/commit; unrelated work unchanged |
| Push race | Push branch, advance remote from second clone, attempt stale action | Conflict without overwritten commit |
| Draft MR | Push then create exact source/target draft, search repeat request | One MR, correct draft/branches/IDs/content |
| Fork identity | Create fork MR; query its head pipeline by owning project | Target IID and source/pipeline projects correct |
| Comments | General note, owned update, discussion reply, foreign marker | No duplicate/foreign overwrite; correct IDs |
| Inline review | Added, deleted, renamed and context lines; change head before post | Exact current positions or explicit stale handling |
| Draft review | Save one draft and publish it with scoped authority | Only intended draft published, correct note/body |
| CI modes | Branch, detached MR, merged result and train where supported | Correct provenance/revisions; no branch substitution |
| Job policy | Fail required job, allow failure, skip security, manual and child failure | Policy blockers correctly distinguished |
| Run/retry/cancel | Scope exact harmless job/pipeline; exercise async response | Actual returned replacement IDs and terminal states |
| Failure injection | Proxy timeout after server accepted note/MR/run | Reconciliation instead of duplicate writes |
| Approvals | Independent reviewer, stale head, unavailable rules | No self-approval or stale merge |
| Merge | Explicit approved harmless MR; immediate vs queued mode | Actual merged commit/state; branch deletion only if requested |
| Cleanup | Close remaining test MRs; cancel harmless pending CI | Only explicitly scoped cleanup; no pipeline/project deletion by skill |

Record each case as pass/fail/blocked/not-run, with redacted command/request,
pre/post SHAs, exact IDs and observed results. Auth failures, unknown pipeline
provenance, unavailable editions or missing downstream coverage remain blockers
for the related action. Do not mark an entire matrix passed from one happy path.

## v1.3 additions

- On a disposable namespace, test scoped REST search, GLQL limits/cursors and type-specific fields; verify errors and partial-page reporting.
- Discover WorkItem types and schema; create/read/update/close/reopen/delete one authorized fixture item. Include an Epic in an eligible group and an Issue in a project. Verify independent identity/content reads and error arrays.
- Test literal descriptions, concurrent human edits, permission loss, unknown write outcomes and confidentiality changes.
- Verify exact CI/MR/fork selection, response shapes, lint context and train cancellation behavior on the selected server/CLI.
- Never relabel offline command syntax or a generated request plan as a live mutation test.
