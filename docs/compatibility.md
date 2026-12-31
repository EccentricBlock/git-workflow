# Capability and compatibility profile

| Component | Evidence or requirement |
| --- | --- |
| Runtime | Linux, Python >=3.12; standard library only |
| Tested tools | Python 3.14.4, Git 2.53.0, jq 1.8.1, gh 2.108.0, glab 1.141.0 |
| Forges | github.com and gitlab.com checked live; Enterprise Server and self-managed GitLab not run |
| Git repositories | Full SHA-1/SHA-256; owned trees and supported layout only |
| Coordination | Trusted single host and local filesystem; cooperative flock |
| Harness | Relative runtime resources, Bash examples, optional UI metadata; general discovery not certified |

## Known server differences

| Behaviour | Note |
| --- | --- |
| Enterprise Server sub-issues, parent, issue types, fork-run approval | Absent from the published REST descriptions for 3.19 and 3.23 |
| gitlab.com `__type` query | Returns the whole schema (about 10 MB) |
| GitHub rulesets and required checks | Availability depends on plan and visibility; unreadable settings report `required: null` |
| GitLab GLQL and work item GraphQL | Depend on version and edition; probe first |
| `gh api` on logs and archives | Recent releases need `--allow-escape-sequences` |

- Local worktrees need no account, gh, glab or jq. They live in `.worktrees/` inside the main checkout, so tools that scan from the root or search parent directories can see them.
- Self-managed hosts are detected from a stored CLI login. A login held only in an environment variable needs a declared policy target.
- SSH aliases, instance subpaths, IPv6 literals and hosts with a port are rejected rather than guessed; neither CLI accepts `host:port`. GHE.com SSH users other than `git` are not supported.
- Helpers reject bare, unborn, submodule, sparse, shallow, partial, LFS and hidden-index mutation.
- Worktree state created by the 1.x GitLab-only skill is not read by 2.0.
