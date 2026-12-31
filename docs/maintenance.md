# Maintenance handoff

## Intent and file ownership

- Keep the skill portable across Claude, OpenCode, VS Code/Copilot, Codex and other Agent Skills hosts; no harness-only execution syntax.
- SKILL.md is the single activation entry point: detection, routing and shared rules only.
- references/github/ and references/gitlab/ keep the same file names and section headings. A change to one topic needs the matching change, or a stated unsupported case, on the other forge.
- Runtime execution must not require docs/.
- Releases, registries, administration, bulk migration and other forges stay excluded.

## Change procedure

1. Read validation.md and the affected references. Inspect exports, callers, shared utilities, tests and data flows before edits.
2. Add or update command examples for every public helper action. Preserve JSON and GraphQL variable handling and exact target selection.
3. Add normal, boundary, invalid-input, failure and regression checks. Use real disposable Git repositories for preservation and state behavior.
4. Run the suite and Ruff (see README). Unset host-injected `GIT_CONFIG_COUNT/KEY/VALUE` variables first; the helpers reject them by design.
5. Run changed remote commands against disposable repositories (live-validation.md). Record what ran and what did not in validation.md.

## Symbols and data flow

| Area | Entry points |
| --- | --- |
| Detection | forge.detect → repository, remote_target, has_login |
| Preflight | forge.preflight → local Git reads → adapter.read_project, adapter.access |
| Change state | forge.change_state → Reader → forge_github.change_state or forge_gitlab.change_state |
| Reading | reader.Reader.get/get_or_none/graphql/pages → core.run → core.json_load |
| Offline checks | parse_remote, fresh_pair, staged_paths, reconcile_notes, diff_line, adapter.inline_position |
| Process environment | reject_git_overrides; process_environment and FORGE_TOKEN_ENV shared by run and worktree fingerprints |
| Worktree location | prepare_worktrees_dir, add_ignore_rule, WORKTREES_DIR |
| Worktrees | worktrees.git/inspect → Store.load/save/locked/observe_owned → create/checkpoint/sync/finish_merge/candidate/validate/handover |
| Owner-led removal | Store.remove → removal_blockers → begin → git worktree remove → removal_absent → finish; resume/reconcile use reconcile_removal |
| Guidance tests | test_runtime_guidance.py parses every Bash fence, matches helper examples to argparse modes, checks forge parity and routing |

- `run` returns stdout bytes by default; return_status and an explicit environment are opt-in. Its process-group and byte/time bounds must stay intact.
- Policy schema is 2. Worktree manifests keep schema v1 and validation contract 2; a changed child environment changes the digest, so checks rerun instead of migrating pass claims.
- To test local workflow examples, run them in a disposable repository with conflicting changes, an unrelated edit and an ignored file, and check bytes as well as status.
- For new destructive cleanup, promotion, locking or integration strategies, define preservation, preconditions, effects and recovery before implementation.
