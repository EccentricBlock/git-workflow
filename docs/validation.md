# Validation evidence, 2.0.0

2026-12-31 · Linux · Python 3.14.4 · Git 2.53.0 · jq 1.8.1 · gh 2.108.0 · glab 1.141.0

## Offline

| Check | Result and boundary |
| --- | --- |
| Automated suite | 317 tests passed with real disposable Git repositories, stub CLIs and fixtures |
| Rebase procedure | The blocks in rebase.md run end to end with a conflict, hostile autostash/updateRefs config and a lease push |
| Commit guide | Commit block, continuation commands and footer parsing checked with Git 2.53 |
| Documentation review | A second fresh agent reviewed the forge and shared references; its findings were fixed, several (auto-merge timing, fork pipelines, merge-train deletion, admin merge) from documentation knowledge without a live write |
| Ruff | check (E, F, I, B, UP, 100 columns) and format check pass |
| Forge parity | Both reference folders have the same files and section headings; neither uses the other CLI |
| Command examples | Bash fences parse; helper examples match every argparse mode; literal-content and response checks pass |
| GitHub REST | 87 of 87 documented `gh api` endpoint and method pairs exist in the api.github.com description; 81 of 87 in ghes-3.19 and ghes-3.23 (sub-issues, parent, issue types, fork-run approval are absent) |
| GitHub GraphQL | The five static operations validate against the github.com schema |
| Independent review | A fresh agent reviewed the five helper modules; eight findings and one minor one were fixed with regression tests |

| Use testing | Fresh agents carried out local Git tasks and the full request, review and merge cycle on both forges from the skill alone; a third read every page. Their findings led to the restructure of SKILL.md and references |
| Worktrees | The SKILL.md and worktree-helper.md blocks run as written; helper worktrees are created under .worktrees/ |
| SKILL.md recipes | Push, open request and CI status lines run on both forges |

## Live

Run against private disposable repositories on github.com and gitlab.com, mostly by executing the exact lines in the references.

| Area | GitHub | GitLab |
| --- | --- | --- |
| Helpers | detect, login probe, preflight, change-state (open and merged), inline-position, fresh-pair, note-reconcile | detect, login probe, preflight, change-state (open and merged), inline-position |
| Change requests | create draft, ready and undo, update, close, reopen, labels, squash merge | create draft, update, close, reopen, draft and ready titles, approval reads, squash merge |
| Guards | stale SHA refused (409), missing required check refused (405) and listed in required_missing | stale SHA refused (409) |
| Review | comments, inline, reply, resolve and unresolve, pending review submit and discard, commit comment | notes, inline, reply, resolve and unresolve, draft notes, commit comment |
| CI | check runs, statuses, runs, jobs, log, rerun failed, dispatch, cancel | status, pipeline, jobs, bridges, trace, lint, job retry, manual play |
| Search | issues, pull requests, code and commit queries (index returned no code hits) | project search, GLQL |
| Planning | issue lifecycle, sub-issues, dependencies, labels, assignees, delete | issue lifecycle, Task work item create, read, update, close, reopen, confidential, delete |

## Found by live runs and fixed

- `gh` refuses to write logs with terminal escape codes without `--allow-escape-sequences`.
- gitlab.com answers any `__type` query with the whole schema, so the documented check never passed.
- GitLab `change-state` failed on the first read after the target branch moved, because reading recomputes `detailed_merge_status`.
- `--repo` examples used a literal placeholder path.
- `merge --continue` and `rebase --continue` fail without an editor.
- A `BREAKING CHANGE:` footer stops Git reading the other footers in its block.
- GitHub's community profile does not report templates in `.github/ISSUE_TEMPLATE/`; GraphQL does.
- `gh pr checks --json` exits 0 with failing checks.
- Raw GitLab project responses include a runner registration token.

## Not run

- GitHub Enterprise Server and self-managed GitLab: no instance. Detection and login handling for them are covered by stubs only.
- Forks on either forge, and result sets larger than one page.
- GitHub: merge queue, Projects (the token has no `project` scope), issue types, reviewer requests, review dismissal, update-branch, auto-merge, deployment approval, artifacts.
- GitLab: merge trains, approve and unapprove, rebase, auto-merge, pipeline run, retry and cancel, artifacts, group epics, draft bulk publish.
- General agent-host discovery, Windows, macOS and distributed filesystems.
