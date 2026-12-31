# GitLab environment and target binding

- Load at the first operation or whenever identity, host or repository changes.

## Target binding

- Before local Git actions, identify the actual worktree root, common Git directory, current branch/full HEAD, index/working changes, in-progress operations and owner. Read repository instructions and available graph/codebase inventory before code changes. Use native Git outputs, not directory naming.
- Detached/unborn HEAD must be resolved explicitly before branch-targeted writes.

- Inspect `git rev-parse --show-toplevel`, `git rev-parse --git-common-dir`, `git worktree list --porcelain`, `git symbolic-ref --short HEAD`, `git status --porcelain=v1 -z` and both fetch/push URLs. Treat path output as data; NUL parsing is required for filenames, including newlines. Do not print credential URLs.
- Do not mark a worktree as owned solely because it is clean.

- The preflight helper requires an exact worktree root and one fetch/one push URL mapping to its allowlisted host/path. `detect` identifies the forge from the remote; preflight then uses `GET /projects/:id` and `/user` to bind project and actor, and reports dirty/in-progress state.
- It does **not** fetch, inspect permissions, attest ownership, validate hooks or establish remote HEAD. Add these checks for the chosen operation.

- For remote-only inspection, an explicit host and project are sufficient; `change-state` needs no local clone.

- Project identity is `(API host, numeric ID, complete namespace/path)`. Allowlist each source/target/pipeline project individually. Verify upstream/fork identity rather than assuming `origin` is the MR target. Encode an entire project path as one URL component when numeric IDs are unavailable.
- Never let `glab api` fall back to its cwd/default host. Always pass `--hostname`.

- The helper supports HTTPS (without userinfo), `ssh://git@host[:port]/group/repo.git` and `git@host:group/subgroup/repo.git`. SSH ports are transport metadata, not API ports. API host with a nonstandard HTTPS port is supported.
- SSH aliases, divergent SSH/API DNS, IPv6 literals, relative/local/helper URLs and instance subpaths need manual trusted mapping; the helper intentionally rejects ambiguous cases. Do not rewrite remotes merely to make preflight pass.

- Git can route through URL rewrite rules, SSH configuration, proxies, credential helpers and executable transports; inspect these without dumping secrets before network Git use. Server URL identity and a string comparison cannot prove actual transport identity.
- Use trusted Git config, CA/SSH host verification and host network controls. Never disable certificate/host-key verification as a workaround.

## Authentication

- Use an existing authenticated glab session and inspect `glab auth status` privately. Confirm effective actor via API `/user`; never assume a named keyring account wins over environment credentials. Inspect only presence/names of `GITLAB_TOKEN`, `GITLAB_ACCESS_TOKEN`, `OAUTH_TOKEN` and CI autologin settings, not their values.
- Do not reuse environment tokens across hosts. Human-managed login is `glab auth login --hostname HOST`; verify installed help and use secure storage.

- Prefer expiring least-privileged project credentials. A broad `api` scope may be required for writes; `read_api`/job tokens do not imply write access. CI job tokens have endpoint restrictions and may not support `/user`; preflight blocks rather than pretending to know the actor.
- A local plaintext credential fallback is a finding to report privately. Never include credentials in package fixtures.

## Versions and features

- Record `git --version`, `glab --version` and server version if accessible. Consult installed help only to resolve a compatibility gap. CLI flag presence is necessary but not sufficient for server support.
- Unsupported capability or denied approval APIs is a blocker for that action, not for unrelated reads. Never silently downgrade a guard.

- If available, inspect `glab skills list` and `glab skills get glab` as references only. Do not auto-install bundled skills or overwrite a parent skill.

- Self-managed instances lag gitlab.com. Probe `GET version` and the specific endpoint; report an unsupported feature rather than substituting another.

## Commands

- `--check-local` needs Python/Git; `--check gitlab` also needs glab and jq for remote examples.
- `--install-system` changes Debian/Ubuntu packages using trusted configured apt sources; run only under installation scope. It does not add repositories or log in.

```bash
bash "$SKILL/scripts/install.sh" --check-local
bash "$SKILL/scripts/install.sh" --check gitlab
bash "$SKILL/scripts/install.sh" --install-system gitlab
git --version
glab --version
jq --version
git -C "$REPO" rev-parse --path-format=absolute --show-toplevel --git-common-dir
git -C "$REPO" worktree list --porcelain -z
git -C "$REPO" status --porcelain=v1 -z
git -C "$REPO" symbolic-ref --quiet HEAD
git -C "$REPO" rev-parse --verify HEAD
# Inspect URL output privately; it can contain credentials.
git -C "$REPO" remote get-url --all origin
git -C "$REPO" remote get-url --push --all origin
glab auth status --hostname "$H"
# Human-managed login only when authentication is required:
glab auth login --hostname "$H"
glab api --hostname "$H" --method GET user
glab api --hostname "$H" --method GET "projects/$P"
glab api --hostname "$H" --method GET "groups/$G"
glab api --hostname "$H" --method GET version
```

- A failed symbolic-ref can mean detached HEAD; a failed HEAD lookup can mean unborn state. Diagnose each, not a guessed default branch.
- Replace `origin` with the verified remote name. Fetch and push URLs may differ.
- A denied version endpoint does not invalidate successful resource reads. Record version as unknown.
- Ensure private request directories use `umask 077`; use the shared command conventions.
