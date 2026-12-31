# Architecture and data flows

| Component | Inputs and outputs | Boundary |
| --- | --- | --- |
| SKILL.md | Task → detected forge → selected references | Single entry point |
| references/ | Intent and state → checked command, payload and verification | Complete runtime layer; no docs dependency |
| forge.py | Remote URLs, policy → detection; allowlisted GETs → normalized evidence | No remote writes or readiness assertion |
| reader.py | Policy, bounded pagination, offline checks | Shared by both adapters |
| forge_github.py, forge_gitlab.py | Forge responses → one common result shape plus `native` | Only normalized fields leave |
| core.py | Validators, strict JSON, bounded processes, environment | Used by both helpers |
| worktrees.Store | Git state + private journal → owned lifecycle and check evidence | Cooperative single-host ownership |
| gh/glab/git commands | Scoped JSON → remote actions → independent reads | Caller and server authority; no generic transaction |
| assets/graphql/ | Static operation + separate JSON variables | No string-interpolated GraphQL |

## Forge detection

Remote URL → known host, else declared policy target, else the one CLI with a stored login, else stop and ask. Repository files are never read for this. The login probe withholds token variables because the host is repository-controlled.

## Trust boundaries

- Forge CLIs receive only their own tokens and run from `/`, so per-repository CLI configuration is ignored. Variables that redirect requests, disable TLS verification or enable debug logging are removed.
- The runner bounds subprocess output and time and normalizes the environment. Tests, hooks, filters and transport helpers in worktree checks still execute trusted code.
- Credentials stay with Git, gh and glab. Metadata, source and selected excerpts may enter model context; token redaction does not declassify private content.

## Common result shape

`change-state` reports the same fields for both forges (see references/shared/helper-contracts.md). Forge differences that cannot be normalized honestly stay in `native`, and unknown values stay unknown: GitLab has no per-job requirement, GitHub has no squash commit separate from the merge result.

## Local state

- Managed worktrees are created only at `<main checkout>/.worktrees/<run-id>`. The helper adds `/.worktrees/` to the root `.gitignore` (a change to commit) and to `.git/info/exclude`.
- Worktrees share refs, config and stashes. Private journals sit outside trees; cooperative locks sit under the common Git directory in `git-workflows-locks`. Recovery refs are under `refs/git-workflows/`.
- Intent precedes local mutation. Generation checks and atomic persistence protect journal consistency, not hostile same-user access or distributed concurrency.
- Explicit check environments replace inherited variables; fingerprints use the effective environment.
- Remote pagination can move while read; no atomic cross-resource snapshot is claimed.
