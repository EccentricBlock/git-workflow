# Sources and verification scope

## GitHub (2026-12-31)

- Commands and flags: help output of the installed gh 2.108.0.
- REST endpoints and methods: the published descriptions in [github/rest-api-description](https://github.com/github/rest-api-description) for api.github.com, ghes-3.19 and ghes-3.23.
- GraphQL operations: validated against the live github.com schema.
- Behaviour: live observations listed in validation.md. GitHub prose documentation was not reviewed in this revision; behaviour not observed live is unverified.

## GitLab (consulted 2026-10)

| Source | Used for |
| --- | --- |
| [glab API](https://docs.gitlab.com/cli/api/) | Explicit method and host, raw JSON input |
| [MR create](https://docs.gitlab.com/cli/mr/create/), [MR merge](https://docs.gitlab.com/cli/mr/merge/), [MR note](https://docs.gitlab.com/cli/mr/note/create/) | Flags and defaults that push, auto-merge or open threads |
| [Merge requests](https://docs.gitlab.com/api/merge_requests/), [Discussions](https://docs.gitlab.com/api/discussions/), [Draft notes](https://docs.gitlab.com/api/draft_notes/), [Approvals](https://docs.gitlab.com/api/merge_request_approvals/) | Identity, positions, lifecycle |
| [Pipelines](https://docs.gitlab.com/api/pipelines/), [Jobs](https://docs.gitlab.com/api/jobs/), [CI lint](https://docs.gitlab.com/api/lint/), [Merged results](https://docs.gitlab.com/ci/pipelines/merged_results_pipelines/), [Merge trains](https://docs.gitlab.com/api/merge_trains/) | CI provenance and operations |
| [Search](https://docs.gitlab.com/api/search/), [GLQL API](https://docs.gitlab.com/api/glql/), [GLQL fields](https://docs.gitlab.com/user/glql/fields/) | Query scope, limits, cursors |
| [Issues](https://docs.gitlab.com/api/issues/), [Epic migration](https://docs.gitlab.com/api/graphql/epic_work_items_api_migration_guide/) | Issue CRUD; work item and epic identity |

## Git and packaging

[Agent Skills specification](https://agentskills.io/specification) · [worktree](https://git-scm.com/docs/git-worktree) · [merge-tree](https://git-scm.com/docs/git-merge-tree) · [update-ref](https://git-scm.com/docs/git-update-ref) · [merge](https://git-scm.com/docs/git-merge) · [rebase](https://git-scm.com/docs/git-rebase) · [push](https://git-scm.com/docs/git-push) · [update-index](https://git-scm.com/docs/git-update-index)

Documentation can describe newer releases than the installed binary. Recheck changed behaviour and update validation.md when upgrading tools or servers.
