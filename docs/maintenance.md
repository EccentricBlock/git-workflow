# Maintenance handoff

## Intent and file ownership

- Keep the skill portable across Claude, OpenCode, VS Code/Copilot, Codex and other Agent Skills hosts; do not introduce harness-only execution syntax.
- Keep SKILL.md as the single activation entry point with short domain outlines and direct links. There is no duplicate AGENTS.md entry point.
- Put execution rules, helper contracts and examples in references/. Use bullets, ordered procedures and tables; retain prose where it explains a necessary relationship.
- Keep docs/ for humans and LLM maintainers: design decisions, sources, validation, symbols and history. Runtime execution must not require this folder.
- Follow user/repository authority. Issues/work items/epics now support create/update/state/delete workflows; releases, registry/admin work, bulk migration and automatic task synchronization remain excluded.

## Change procedure

1. Read current review/validation and the affected runtime references. Inspect exports, callers, shared utilities, tests and data flows before edits. Use codebase-memory-mcp if available; fall back to source inspection if unavailable.
2. Add or update command examples for every public action. Preserve safe JSON/GraphQL variable handling and exact target selection. Use compatibility probes only for version gaps.
3. Add normal, boundary, invalid-input, failure and regression checks for code changes. Use real disposable Git repositories for preservation/state behavior.
4. Run the complete suite and offline guidance tests. Unset host-injected GIT_CONFIG_COUNT/KEY/VALUE variables first; the helpers reject them by design. From the taskmaster package root, `uv run --frozen ruff check --no-cache modules` and `uv run --frozen ruff format --check modules` must pass; use a targeted `# noqa` only for test imports after `sys.path` setup. Separate syntax/payload evidence from live service evidence. Forward-test changed flows in fresh context without diagnoses or expected answers.
5. Update compatibility, source decisions, validation and action inventory. Preserve original input bytes in docs/source-inputs/; never execute the uploaded shell scripts as dependencies.
6. Stage only this skill, commit and push its synchronized repository. Export one gitlab-workflows/ ZIP root with source commit/file hashes. Exclude caches, credentials, state journals and fixture repositories.

## Symbols and data flow

| Area | Entry points and callers |
| --- | --- |
| Remote reader | gitlab_guard.cli → preflight/collect_mr → Reader.project/get/pages → run → json_load; access_level, note_author, optional_sha/optional_timestamp normalize fields |
| Offline checks | parse_remote, fresh_pair, staged_paths, reconcile_notes, inline_position |
| Process environment | reject_git_overrides; process_environment shared by run and worktree fingerprints; GLAB_NO_PROMPT forced |
| Worktree discovery | worktrees.git/inspect → NUL registration/index records → clean/layout checks |
| Ownership/state | Store.load/save/locked/observe_owned; validate_inputs; atomic_json; lock |
| Owner-led removal | Store.remove → removal_blockers (status_classes, nested_repositories) → begin → git worktree remove → removal_absent → finish; resume/reconcile use removal_observation/reconcile_removal |
| Local mutation | create/checkpoint/sync/finish_merge/candidate/remove; record intent before effect |
| Validation | read_plan → fingerprint → validate/handover; observation shared by reuse/resume/reconcile |
| Remote writes | Agent constructs checked JSON using runtime commands → glab → separate verification read; no generic write executor |
| Work-item queries | Static assets/graphql files + JSON variables → selected server; check top-level and mutation errors |
| Guide tests | test_runtime_guidance.py parses every Bash fence, matches helper examples to actual argparse modes, checks routing/payload/error behavior |

- `run` returns stdout bytes by default; return_status and explicit environment are opt-in. Its process-group and byte/time bounds remain intact.
- Manifests retain schema v1 and validation contract 2. Process normalization changes alter the environment digest; rerun checks instead of migrating pass claims.
- Read policies bind projects for the bundled read helper. They do not authorize group GraphQL operations, remote writes or confidential-data disclosure.
- For new destructive cleanup, promotion, distributed locking or integration strategies, define preservation, preconditions, effects and recovery before implementation.
