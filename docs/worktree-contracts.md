# Worktree maintenance context

- [Lifecycle](../references/worktree-lifecycle.md) owns arguments, statuses, preservation and command examples.
- [Integration](../references/integration.md) owns check-plan inputs and validation/handover.
- [Recovery](../references/recovery.md) owns reconciliation and owner-led cleanup.
- `Store` persists schema-v1 manifests. Generation checks and intent/outcome journals coordinate trusted callers on one host.
- Test state changes with real disposable repositories; check original staged, unstaged, untracked and ignored data independently.
- Preserve validation contract 2. New execution inputs must invalidate old evidence rather than relabel it.
