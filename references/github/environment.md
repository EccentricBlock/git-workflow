# GitHub login, identity and repository settings

Read when login, identity, repository ID or merge settings matter.

## Target binding

- Name a repository as server, `owner/repo` (`R`) and numeric ID (`P`). `detect` gives the first two from the remote.
- In a fork, `origin` is usually your copy and the pull request lives upstream.
- Always pass `--hostname` to `gh api` and `--repo "$H/$R"` to other commands, so `gh` cannot fall back to another server or repository.
- Reading by server and repository needs no local clone.

## Authentication

- Use the existing login; `GET user` shows which account actually acts.
- Environment tokens override stored logins: `GH_TOKEN` or `GITHUB_TOKEN` for github.com, `GH_ENTERPRISE_TOKEN` for Enterprise Server. Never print their values.
- A person logs in or adds scopes (`gh auth login`, `gh auth refresh`); do not do it for them. Projects needs the `project` scope; pushing workflow files over HTTPS needs `workflow`.
- `gh auth status` may refresh an expiring token: use `--no-refresh` where available and do not kill it early.

## Versions and features

- Enterprise Server lags github.com. `GET meta` reports `installed_version` there, null on github.com.
- Sub-issues, issue types, rulesets, merge queue, drafts and Projects depend on version, plan and visibility. A 404 on a private repository can also mean no access.
- Report an unsupported feature; do not substitute another silently.

## Commands

```bash
bash "$SKILL/scripts/install.sh" --check github
gh --version
gh auth status --hostname "$H" --no-refresh
gh api --hostname "$H" --method GET user --jq '{id, login}'
# Repository responses can include a temporary clone token, so select fields. These include
# the merge settings that METHOD and branch cleanup depend on:
gh api --hostname "$H" --method GET "repos/$R" --jq '{id, full_name, default_branch, private, permissions, allow_merge_commit, allow_squash_merge, allow_rebase_merge, delete_branch_on_merge}'
gh api --hostname "$H" --method GET meta --jq '{installed_version}'
```

- With no written merge policy, use the only allowed method; if several are allowed, follow how recent changes reached the target and say which you used.
- Installing packages changes the system; run only when asked:

```bash
bash "$SKILL/scripts/install.sh" --install-system github
```
