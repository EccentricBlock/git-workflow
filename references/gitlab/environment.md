# GitLab login, identity and project settings

Read when login, identity, project ID or merge settings matter.

## Target binding

- Name a project as server, full namespace path (`PROJECT`, with all subgroups) and numeric ID (`P`). `detect` gives the first two from the remote.
- In a fork, `origin` is usually your copy and the merge request lives in the upstream project.
- Always pass `--hostname` to `glab api` and `--repo "https://$H/$PROJECT"` to other commands, so `glab` cannot fall back to another server.
- SSH aliases, instances under a URL subpath and nonstandard API ports are not handled by the helper: resolve them yourself and say so.
- Reading by server and project needs no local clone.

## Authentication

- Use the existing login; `GET user` shows which account actually acts.
- `GITLAB_TOKEN`, `GITLAB_ACCESS_TOKEN` and `OAUTH_TOKEN` override stored logins. `glab` sends them only to configured hosts or the one `GITLAB_HOST` names. Never print their values.
- A person logs in (`glab auth login`). Writes need the `api` scope; `read_api` and CI job tokens are limited.

## Versions and features

- Self-managed instances lag gitlab.com, and features vary by edition. Check `GET version` and the specific endpoint.
- Report an unsupported feature; do not substitute another silently.

## Commands

```bash
bash "$SKILL/scripts/install.sh" --check gitlab
glab --version
glab auth status --hostname "$H"
glab api --hostname "$H" --method GET user | jq '{id, username}'
# Project and group responses can include runner registration tokens: always select fields.
# Find the numeric ID from the namespace path, then use it as P:
glab api --hostname "$H" --method GET "projects/$(jq -rn --arg p "$PROJECT" '$p|@uri')" | jq '{id, path_with_namespace, default_branch}'
# Merge settings that SQUASH, METHOD and branch cleanup depend on:
glab api --hostname "$H" --method GET "projects/$P" | jq '{id, path_with_namespace, default_branch, visibility, permissions, merge_method, squash_option, remove_source_branch_after_merge, only_allow_merge_if_pipeline_succeeds, only_allow_merge_if_all_discussions_are_resolved, merge_trains_enabled}'
glab api --hostname "$H" --method GET "groups/$G" | jq '{id, full_path, visibility}'
glab api --hostname "$H" --method GET version
```

- With no written merge policy, follow the project settings above.
- Installing packages changes the system; run only when asked:

```bash
bash "$SKILL/scripts/install.sh" --install-system gitlab
```
