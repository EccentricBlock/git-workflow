# Capability and compatibility profile

| Component | Evidence or requirement |
| --- | --- |
| Runtime | Linux, Python >=3.12; standard-library helpers |
| Remote examples | glab and jq; explicit host/method/JSON bodies; CLI flags may vary by installed release |
| Local test tools | Python 3.12.14, Git 2.51.1, jq 1.7 |
| Git repositories | Full SHA-1/SHA-256; owned trees and supported layout only |
| Coordination | Trusted single host/local filesystem; cooperative flock |
| GLQL | Read API feature required; embedded view availability alone is insufficient |
| WorkItem GraphQL | Namespace type discovery; schema/widget/edition checks; experimental interfaces may change |
| Harness | Relative runtime resources, Bash examples and optional UI metadata; general discovery not certified |

- Local worktrees need no GitLab account, glab or jq. Remote example dependency checks require glab/jq.
- Helpers reject bare/unborn/submodule/sparse/shallow/partial/LFS and hidden-index mutation. An installed LFS driver alone does not imply an LFS repository.
- Automatic adoption, setup, rewrite, deletion, target promotion and distributed coordination remain excluded helper modes; manual procedures have their own scope.
- v1.3 forces GLAB_NO_PROMPT=1. Old passing evidence without that effective variable becomes stale; rerun required checks. Do not edit old hashes/timestamps.
- Official documentation may describe newer server/CLI capabilities than a deployment. If a documented command fails because of version/schema support, use the supplied API alternative or report the unsupported operation.
- No live GitLab/glab or Windows/macOS deployment was tested. Follow live-validation.md before relying on remote mutations in production.
