# GitLab Workflows

Version 1.4.0 · Linux · Python 3.12+ · portable Agent Skills format

- Use one skill for Git, owned worktrees, MR lifecycle/review, discussions, CI/CD, search, issues, work items and epics.
- Use GLQL for discovery; use REST/GraphQL for creation and modification. GLQL has no mutation language.
- Load SKILL.md for short domain outlines and routing. Load selected references for complete procedures and command examples.

## Install and use

1. Extract gitlab-workflows/ intact into your agent's supported skill directory. Keep one active copy per discovery scope.
2. Run `bash scripts/install.sh --check-local` for Git/Python, or `--check` for GitLab/glab/jq. Optional `--install-system` uses configured Debian/Ubuntu apt sources.
3. For remote work, verify the host, current actor and resource identity. Configure exact read-helper targets in a private copy of assets/policy.example.json.
4. Follow the relevant runtime reference. For MR descriptions, use the repository template or template/MERGE_REQUEST.md and omit irrelevant optional sections.

## Runtime and maintenance layout

| Path | Purpose |
| --- | --- |
| SKILL.md | Domain outlines, starter commands and direct routes |
| references/ | Runtime procedures, arguments, statuses, examples and recovery |
| template/MERGE_REQUEST.md | MR description with required and conditional sections |
| assets/graphql/ | Static GraphQL operations; pass content as JSON variables |
| scripts/ | Bounded reads/offline checks, local worktree lifecycle and dependency checks |
| tests/ | Real-Git, process, fixture and executable-guidance contracts |
| [docs/maintenance.md](docs/maintenance.md) | Change process, symbols and ownership |
| [docs/review-v1.3.md](docs/review-v1.3.md) | Critique, requirement mapping and design decisions |
| [docs/validation.md](docs/validation.md) | Actual checks, independent exercises and unrun gates |
| [docs/action-coverage.json](docs/action-coverage.json) | Command inventory with runtime locations |
| docs/source-inputs/ / docs/history/ | Unmodified supplied examples and historical evidence |

## Maintenance checks and limits

- Run `python3 -B -m unittest discover -s tests -v` and `bash -n scripts/install.sh`. Inside the taskmaster package, Ruff check and format check over `modules` must also pass.
- Runtime references must not depend on docs/. Update examples/tests with CLI changes; preserve every helper mode in the command coverage test.
- Preserve existing local-worktree safety contracts. Helpers do not publish remotely or promote targets. Only the owner-led `worktrees.py remove` deletes a clean owned worktree, without force, prune or branch/ref deletion.
- v1.3 forces GLAB_NO_PROMPT=1 in the child environment; rerun older validation evidence when its environment digest no longer matches.
- Remote examples were checked against official documentation and offline payload fixtures. Live glab/GitLab behavior and general harness discovery remain unverified.
- Use [docs/live-validation.md](docs/live-validation.md) for adoption on a disposable deployment. No command example grants authorization.
