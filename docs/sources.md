# Sources and verification scope

Consulted 15 October 2026. Primary sources only. The provided specification is
retained verbatim separately. Website documentation can advance ahead of local
binaries; references below justify design choices, not tested version claims.

| Source | Used for |
| --- | --- |
| [Agent Skills specification](https://agentskills.io/specification) | Minimal metadata, relative resources, progressive loading |
| [Skill creator best practices](https://agentskills.io/skill-creation/best-practices) | Domain specificity, validation loops, scripts and concise routing |
| [glab API](https://docs.gitlab.com/cli/api/) | Explicit method/host, raw JSON input and bounded replacement for pagination |
| [MR create](https://docs.gitlab.com/cli/mr/create/) | Draft/content flags and automatic-push hazard |
| [MR merge](https://docs.gitlab.com/cli/mr/merge/) | Default auto-merge and source SHA guard |
| [MR note create](https://docs.gitlab.com/cli/mr/note/create/) | Experimental discussion defaults and feature probing |
| [Authentication](https://docs.gitlab.com/cli/authentication/) | Credential selection and CLI auth behavior |
| [CI get](https://docs.gitlab.com/cli/ci/get/) | MR head versus explicit pipeline selection |
| [CI run](https://docs.gitlab.com/cli/ci/run/) | Branch/MR pipeline distinction and input limitations |
| [Bundled skills](https://docs.gitlab.com/cli/skills/) | Optional upstream reference, not runtime dependency |
| [Merge requests API](https://docs.gitlab.com/api/merge_requests/) | MR identity, source/target, diff and lifecycle fields |
| [Discussions API](https://docs.gitlab.com/api/discussions/) | Text positions, replies and resolution |
| [Notes API](https://docs.gitlab.com/api/notes/) | General notes and ownership |
| [Draft notes API](https://docs.gitlab.com/api/draft_notes/) | Unpublished review and exact/bulk publication |
| [Commits API](https://docs.gitlab.com/api/commits/) | Commit comment resource |
| [Approvals API](https://docs.gitlab.com/api/merge_request_approvals/) | Review rule evidence and SHA conditions |
| [Pipelines API](https://docs.gitlab.com/api/pipelines/) | IDs, creation/retry/cancel |
| [Jobs API](https://docs.gitlab.com/api/jobs/) | Job lifecycle, logs/artifacts and bridge relationships |
| [Merged results](https://docs.gitlab.com/ci/pipelines/merged_results_pipelines/) | Temporary merged commit invalidates universal source-SHA equality |
| [Git push](https://git-scm.com/docs/git-push) | Ref updates and explicit expected-SHA leases |

These runbooks are original task-specific synthesis. Do not copy whole external
manuals into activation context. Recheck changed command/endpoint behavior and
update the observed compatibility evidence when upgrading tools or GitLab.

## Worktree integration sources

The supplied worktree specification is retained in worktree-source-spec.md.
Its third-party examples were evaluated as design context, not installed or
copied dependencies. Official sources were checked for the integration:

| Source | Design use |
| --- | --- |
| [Git worktree](https://git-scm.com/docs/git-worktree) | Shared versus per-worktree state, registration, lock/remove behavior |
| [Git merge-tree](https://git-scm.com/docs/git-merge-tree) | Object-producing preflight, exit/output semantics |
| [Git update-ref](https://git-scm.com/docs/git-update-ref) | Compare-and-create recovery refs |
| [Git merge](https://git-scm.com/docs/git-merge) | no-commit/no-ff, merge state and ignored-file behavior |
| [Git rebase](https://git-scm.com/docs/git-rebase) | Rebase side identities, autostash and ref-update boundaries |
| [GitLab merge trains](https://docs.gitlab.com/ci/pipelines/merge_trains/) | Serial integration authority and queued combined validation |

Installed command help additionally verified check-attr --source/--cached and
NUL output support. Documentation can describe newer Git releases than the tested
binary; the local capability/evidence profile controls actual support.

## v1.2 review

Rechecked the existing GitLab MR/Discussions/Draft Notes and glab merge sources.
The MR merge payload distinguishes auto_merge, squash and
should_remove_source_branch; omitted flags do not establish a retention guarantee.
Additional primary references: [update-index](https://git-scm.com/docs/git-update-index)
for hidden index flags and [diff](https://git-scm.com/docs/git-diff) for unified-diff
handling. Local fixtures establish actual regression behavior; documentation
alone is not evidence of a live deployment. The unmodified inputs remain
[GitLab specification](original-spec.md) and [worktree specification](worktree-source-spec.md).

## v1.3 source review (16 October 2026)

- All 11 new attachments are retained byte-for-byte in source-inputs/. Their instructions are design inputs, not execution authority.
- Rechecked glab API, MR create/note, CI get/status, MR/approval/discussion/draft APIs, CI lint, pipelines and jobs.
- Added official references for the expanded scope:

| Source | Decision |
| --- | --- |
| [Search API](https://docs.gitlab.com/api/search/) | Scope/engine distinction and encoded query parameters |
| [GLQL API](https://docs.gitlab.com/api/glql/) | Query-only POST, YAML body, size/limit/cursor handling |
| [GLQL fields](https://docs.gitlab.com/user/glql/fields/) | Filters, selectors and sort meaning |
| [GLQL data sources](https://docs.gitlab.com/user/glql/data_sources/) | Per-source field/type capability |
| [Issues API](https://docs.gitlab.com/api/issues/) | Issue CRUD and state transitions |
| [Epic migration](https://docs.gitlab.com/api/graphql/epic_work_items_api_migration_guide/) | Namespace/type lookup; distinct Epic and WorkItem IDs |
| [GraphQL mutations](https://docs.gitlab.com/api/graphql/reference/experimental/mutations/) | WorkItemCreate/Update/Delete inputs and result errors |
| [GraphQL input types](https://docs.gitlab.com/api/graphql/reference/experimental/input_objects/) | Widget input shapes and clearing semantics |
| [GraphQL enums](https://docs.gitlab.com/api/graphql/reference/experimental/enums/) | CLOSE/REOPEN state events |
| [Work-item create CLI](https://docs.gitlab.com/cli/work-items/create/) | Experimental convenience surface; API remains portable path |
| [Work-item update CLI](https://docs.gitlab.com/cli/work-items/update/) | Existing experimental modification support |
| [Merge trains API](https://docs.gitlab.com/api/merge_trains/) | Train add/status and cancel via MR auto-merge cancellation |
| [CI lint](https://docs.gitlab.com/api/lint/) | POST content/dry_run/ref/include_jobs |
| [CI status](https://docs.gitlab.com/cli/ci/status/) | Branch selection and output mode limits |

- Do not copy version claims from the attachments into compatibility guarantees. No glab binary or authenticated disposable GitLab server was available during this revision.
