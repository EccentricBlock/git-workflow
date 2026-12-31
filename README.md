# Git workflows

Version 2.0.0 · Linux · Python 3.12+ · portable Agent Skills format

One skill for Git, owned worktrees, and the collaboration layer of GitHub (`gh`, including Enterprise Server) and GitLab (`glab`, including self-managed).

- Covers change requests, review, threads, CI, search, issues and planning on both forges.
- Detects the forge from the repository remote. An agent loads only that forge's references.
- Local Git and worktree work needs no forge, CLI or login.
- Excludes releases, registries, administration, bulk migration and other forges.

## Install and use

1. Place this directory, named `git-workflows`, in your agent's skill directory. Keep one active copy per discovery scope.
2. Run `bash scripts/install.sh --check-local` for Git and Python, or `--check github` / `--check gitlab` to add the forge CLI and jq. `--install-system github|gitlab` uses configured Debian/Ubuntu apt sources.
3. Log in with `gh auth login` or `glab auth login`. `python3 scripts/forge.py detect --repo PATH` shows which forge a repository uses.
4. For the read helpers, copy `assets/policy.example.json` to a private file and list the exact repositories.

## Layout

| Path | Purpose |
| --- | --- |
| SKILL.md | Router: detection, forge table and shared rules |
| references/git/ | Everyday Git, commit messages, rebase, conflicts, history, worktree helper |
| references/shared/ | Command conventions, review method, messages, helper contracts, troubleshooting |
| references/github/, references/gitlab/ | The same six topics with identical section headings |
| scripts/ | `forge.py` bounded reads and offline checks, `worktrees.py` local lifecycle, installer |
| template/ | Pull and merge request description; bug, feature, task and minimal issue bodies |
| assets/ | Static GraphQL operations, policy and check-plan examples |
| tests/ | Real-Git, stub-CLI, fixture and guidance contracts |
| [docs/architecture.md](docs/architecture.md) | Components, data flows and boundaries |
| [docs/maintenance.md](docs/maintenance.md) | Change process and ownership |
| [docs/compatibility.md](docs/compatibility.md) | Supported environments and known server differences |
| [docs/validation.md](docs/validation.md) | What was checked, live and offline, and what was not |
| docs/live-validation.md, docs/sources.md, docs/design-universal.md | Acceptance procedure, evidence sources and design decisions |
| [docs/action-coverage.json](docs/action-coverage.json) | Inventory of runtime command examples |

## Checks

```sh
python3 -B -m unittest discover -s tests
uvx ruff check --line-length 100 --select E,F,I,B,UP scripts tests
uvx ruff format --line-length 100 --check scripts tests
```
