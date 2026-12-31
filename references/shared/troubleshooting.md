# Troubleshooting

| Observation | Interpretation / next action |
| --- | --- |
| `forge_ambiguous` | Neither or both CLIs hold a login for this host. Ask which forge it is and record it in the read policy |
| `forge_conflict` | The policy declares a forge that contradicts a known host, or two forges for one host; fix the policy |
| `executable_or_cwd_missing` | Install the missing CLI or select an existing trusted cwd; no fallback host |
| `remote_mismatch` | Fetch and push targets differ or there are multiple URLs; inspect privately, do not rewrite automatically |
| `unsupported_remote` | SSH alias, subpath or helper URL; map it manually and pass explicit targets |
| `target_not_allowed` | Verify host, ID and path and extend the read policy only if the task covers it |
| `require_worktree_root` | Use the actual root, not a subdirectory or another worktree |
| Detached or unborn HEAD | Reads may work; explicitly choose or create the authorized source branch before writes |
| `command_failed` | Raw stderr intentionally suppressed; diagnose privately; 404 is not proof of absence |
| CI job token cannot read user | Effective actor not established; use a supported identity, do not relabel the token |
| `graphql_error` | The server rejected a field or access; check permissions and server version |
| `process_timeout` / `operation_timeout` | Reads incomplete; writes done outside the helper need unknown-outcome reconciliation |
| `gh` asks to log in after a timeout | An expiring token may have been lost mid-refresh; a person runs `gh auth login` |
| `output_limit` / `page_limit` / `item_limit` | Incomplete scope; narrow the target or raise bounded limits explicitly; never call it complete |
| `pagination_changed_or_repeated` | Moving collection or repeated page; recollect within budget, do not discard duplicates silently |
| `change_changed_during_read` / `snapshot_changed` | Refresh the whole evidence; the old review and checks no longer apply |
| `stale_snapshot` | Expired or future timestamp; read actual state, never edit the timestamp |
| `marker_not_owned` / `ambiguous_note_marker` | Copied marker or duplicates; inspect manually, no overwrite |
| `line_not_in_diff` / `truncated_hunk` / `incomplete_diff` | Wrong, outdated or omitted diff; get the right revision or propose general feedback |
| CI SHA differs from the head SHA | May be a merged-result, train or merge-queue commit; establish provenance before deciding |
| `required_missing` is not empty | A required check never reported for this head; the change request is not ready |
| Green CI with skipped, manual or security jobs | Apply the required-check policy; green alone does not authorize merge |
| Rebase conflict | Preserve the operation; resolve only owned conflicts with tests and semantic review |
| POST timed out | Query exact resources, actor and content; one absent read is inconclusive; never blind retry |

- Do not print config or token values to debug authentication. Do not disable TLS or SSH verification, bypass branch protection, synthesize approvals or force-push to resolve a blocker. Report exact unverified scope and the next evidence needed.
