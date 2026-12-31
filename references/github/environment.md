# GitHub environment and target binding

- Load at the first operation or whenever identity, host or repository changes.

## Target binding

- Before local Git actions, identify the actual worktree root, common Git directory, current branch and full HEAD, index and working changes, in-progress operations and owner. Read repository instructions before code changes. Use native Git outputs, not directory naming.
- Detached or unborn HEAD must be resolved explicitly before branch-targeted writes. Do not treat a worktree as owned solely because it is clean.
- Repository identity is `(host, numeric repository ID, owner/repo)`. `R` is `owner/repo`, `P` the numeric ID. Verify the fork and its upstream separately: `origin` is often the fork while the pull request lives upstream.
- A pull request number is shared with issues in the same repository. The node ID, the database ID and the number are different identifiers.
- Never let `gh` fall back to its default host or the repository of the current directory. Pass `--hostname` to `gh api` and `--repo "$H/$R"` to other commands.
- For remote-only inspection, an explicit host and repository are sufficient; `change-state` needs no local clone.
- `detect` identifies the forge from the remote; `preflight` then binds repository, actor and access role. It does not fetch, attest ownership, validate hooks or establish the remote HEAD. Add those checks for the chosen operation.
- SSH aliases, divergent SSH and API DNS, IPv6 literals and helper URLs need a manual trusted mapping. Do not rewrite remotes merely to make preflight pass.
- Git can route through URL rewrites, SSH configuration, proxies and credential helpers; inspect these without dumping secrets before network use. Never disable certificate or host-key verification.

## Authentication

- Use an existing authenticated `gh` session. Confirm the effective actor with `GET user`; `gh auth status` alone does not show which credential wins.
- Tokens in the environment override stored logins: `GH_TOKEN` or `GITHUB_TOKEN` for github.com and ghe.com, `GH_ENTERPRISE_TOKEN` or `GITHUB_ENTERPRISE_TOKEN` for Enterprise Server. Inspect presence and names only, never values.
- `gh auth status` can refresh and rotate an expiring token. Use `--no-refresh` when available and never run it under a short kill timeout.
- Human-managed login is `gh auth login --hostname HOST`; scopes are added by a person with `gh auth refresh`. Do not request broader scopes on your own.
- Fine-grained tokens need the matching repository permission per action (Contents, Pull requests, Issues, Actions, Checks, Commit statuses). Classic tokens use `repo`, plus `workflow` to push workflow files over HTTPS and `project` for Projects.
- The Actions `GITHUB_TOKEN` cannot read `user`; preflight blocks rather than guessing the actor. Never include credentials in requests, logs or fixtures.

## Versions and features

- Record `git --version` and `gh --version`. Enterprise Server releases lag github.com: `GET meta` reports `installed_version` there and null on github.com.
- Flag presence in `gh` does not imply server support. Sub-issues, issue types, issue dependencies, rulesets, merge queue, drafts and Projects vary by server version, plan and repository visibility.
- A 404 on a private repository also means “no access”. Do not conclude a resource or feature is absent from a 404 alone.
- An unsupported capability blocks that action, not unrelated reads. Never silently downgrade a guard.
- Do not install `gh` extensions or bundled skills as a side effect.

## Commands

- `--check-local` needs Python and Git; `--check github` also needs gh and jq.
- `--install-system` changes Debian/Ubuntu packages using configured apt sources; run only under installation scope. It does not add repositories or log in.

```bash
bash "$SKILL/scripts/install.sh" --check-local
bash "$SKILL/scripts/install.sh" --check github
bash "$SKILL/scripts/install.sh" --install-system github
git --version
gh --version
jq --version
git -C "$REPO" rev-parse --path-format=absolute --show-toplevel --git-common-dir
git -C "$REPO" worktree list --porcelain -z
git -C "$REPO" status --porcelain=v1 -z
git -C "$REPO" symbolic-ref --quiet HEAD
git -C "$REPO" rev-parse --verify HEAD
# Inspect URL output privately; it can contain credentials.
git -C "$REPO" remote get-url --all origin
git -C "$REPO" remote get-url --push --all origin
gh auth status --hostname "$H" --no-refresh
# Human-managed login only when authentication is required:
gh auth login --hostname "$H"
gh api --hostname "$H" --method GET user
gh api --hostname "$H" --method GET "repos/$R"
gh api --hostname "$H" --method GET meta
```

- A failed symbolic-ref can mean detached HEAD; a failed HEAD lookup can mean an unborn branch. Diagnose each, do not guess a default branch.
- Replace `origin` with the verified remote name. Ensure private request directories use `umask 077`.
