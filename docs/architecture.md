# Architecture and data flows

| Component | Inputs and outputs | Boundary |
| --- | --- | --- |
| SKILL.md | Task → short domain outline and selected references | Single entry point |
| references/ | Intent/state → checked command, payload and verification | Complete runtime layer; no docs dependency |
| template/ | Evidence → MR description with relevant sections | Repository template takes precedence |
| assets/graphql/ | Static query + separate JSON variables → typed request | No string-interpolated GraphQL |
| gitlab_guard | Allowlisted targets and GETs → bounded metadata/offline checks | No remote writes or readiness assertion |
| worktrees.Store | Git state + private journal → owned lifecycle and check evidence | Cooperative single-host ownership |
| Git/glab commands | Scoped refs/JSON → remote actions → independent reads | Caller and server authority; no generic transaction |
| docs/ | Design, provenance, symbols and dated evidence | Maintenance only |

- Worktrees share refs/config/stashes. Private journals sit outside trees; cooperative locks sit under the common Git directory.
- Intent precedes local mutation. Generation checks and atomic persistence protect journal consistency, not hostile same-user access or distributed concurrency.
- The runner bounds subprocess output/time and normalizes the environment. Tests, hooks, filters and transport helpers still execute trusted code.
- Explicit check environments replace inherited variables; fingerprints use the effective environment. Hashes establish consistency, not complete toolchain attestation or secrecy.
- GLQL discovers resources. The agent resolves namespace/IID/GID before REST or GraphQL writes. It validates errors and performs a separate read afterward.
- Remote examples require the host's bounded runner. Shell redirection alone is not a byte cap. Pagination can move while read; no atomic cross-resource snapshot is claimed.
- Credentials remain with Git/glab. Metadata, source code and selected excerpts may enter model context; token redaction does not declassify private content.
