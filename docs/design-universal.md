# Design: one Git skill for GitHub and GitLab

Status: proposed, 2026-12-31. Nothing described here is implemented yet.

## Decisions

| Topic | Decision |
| --- | --- |
| Scope | Full parity: change requests, review, threads, CI, search, issues, parent/child planning. Releases, registries, administration and bulk migration stay excluded. |
| Remote helper | Both forges get the same bounded, read-only helper with one output shape. |
| Compatibility | Clean break. No shims for old names, outputs, refs or worktree state. |
| Servers | github.com, GitHub Enterprise Server, gitlab.com, self-managed GitLab. |
| Unchanged | Linux, Python 3.12+, standard library only, portable across agent hosts, no remote writes from helpers. |

Proposed name: `git-workflows`.

## Choosing the forge

The skill detects the forge from the repository, so the user doesn't have to say which one it is.

1. Read the fetch and push URLs of the intended remote (`origin` unless stated).
2. `github.com` means GitHub. `gitlab.com` means GitLab.
3. For any other host, check which CLI holds a login for that exact host. Exactly one of `gh` or `glab` decides it.
4. If neither or both do, ask once and record the answer in the private policy file.

Rules:

- Repository files such as `.github/` or `.gitlab-ci.yml` never decide the forge. Mirrors often carry both. They may be mentioned when asking.
- Remotes on different forges are legitimate. The forge belongs to the remote, not to the repository.
- An SSH alias that hides the real host is ambiguous, so ask.
- A repository with no remote needs no forge. Git and worktree operations still work.
- `gh auth status` can refresh and rotate a token. Use `--no-refresh` where supported, and never run it under a short kill timeout.

The helper gets a `detect` command returning `forge`, `host`, `project_path` and `basis` (`known_host`, `cli_login` or `declared`).

## Layout

```text
SKILL.md                 forge-neutral router: detect, then load one forge folder
references/
  git/                   repository, commits, worktrees, conflicts, integration, recovery
  shared/                safety rules, command conventions, review rubric, helper contracts
  github/                environment, change-requests, review, ci, search, work-items
  gitlab/                the same six files, plus GLQL inside search
scripts/
  core.py                errors, validators, bounded runner, environment, strict JSON
  forge.py               command line: detect, preflight, change-state, offline checks
  forge_github.py        GitHub adapter
  forge_gitlab.py        GitLab adapter
  worktrees.py           depends on core.py only
  install.sh             --check-local, --check github|gitlab
assets/graphql/{github,gitlab}/
template/CHANGE_REQUEST.md
```

An agent working on a GitHub repository never loads GitLab references, and the reverse. A test checks that both forge folders cover the same list of operations.

## Helper output

Both adapters return common fields, plus a `native` object for forge-specific values.

| Field | Content |
| --- | --- |
| Identity | forge, host, project ID, change number, source project, branches, head and base SHA |
| State | open, closed or merged; draft; merge commit; timestamps |
| Checks | name, kind, status, raw status, required (true, false or unknown), SHA |
| Threads | thread ID, comment ID, resolved, author |
| Readiness | always `not_evaluated` |

- A status the adapter doesn't recognise is `unknown`, never `passed`.
- A required check that has not reported is shown as missing, never omitted.
- Policy v2 targets are `{forge, host, project_id, project_path}`.
- Each CLI receives only its own tokens. Git, hooks and checks receive none.
- `GH_HOST`, `GH_REPO` and debug variables are removed from child processes.

## Where the forges differ

The references and adapters must handle these rather than rename commands. GitHub behaviour is to be confirmed against official documentation and each target server during implementation.

| Area | GitLab | GitHub |
| --- | --- | --- |
| Project path | Nested groups | `owner/repo` only |
| CI | One head pipeline, jobs, bridges | Check runs and commit statuses, from separate APIs |
| Required checks | Project merge settings | Branch protection and rulesets |
| Merge queue | Merge trains | Merge queue (`merge_group` runs) |
| Review | Discussions, approval rules | Reviews with a verdict, plus review threads |
| Thread resolution | REST | GraphQL only |
| Inline position | Three diff SHAs and old/new lines | Commit, path, line, side |
| Structured search | GLQL | Search qualifiers and GraphQL; results are capped |
| Planning | Work items and epics | Sub-issues, issue types and Projects; no epics |
| Forbidden or missing | 403 or 404 | A 404 can also mean no access |

Enterprise and self-managed servers lag behind the hosted services. Probe for a feature and report it as unsupported; don't assume the newest CLI flag works.

## Delivery order

Each step ends with the test suite passing. The starting point is 253 passing tests.

1. Commit the current files as a baseline.
2. Rename and restructure, with GitLab behaviour unchanged.
3. Split the helper into core and GitLab adapter, using the new output shape.
4. Add detection and the GitHub adapter, with stubbed CLI tests and shared contract tests.
5. Write the GitHub references, GraphQL assets and the neutral `SKILL.md`.
6. Refresh the maintainer documents and command inventory.
7. Validate against disposable repositories on each forge.

## Open points

- Skill name: `git-workflows`, or another.
- Live validation needs disposable GitHub and GitLab repositories that may be written to. Without an Enterprise Server or self-managed instance, those stay checked against documentation only.
- Historical material (`docs/history/`, `docs/source-inputs/`, the old reviews and `worktree-source-spec.md`) could be removed after the baseline commit, which keeps it in Git history.
