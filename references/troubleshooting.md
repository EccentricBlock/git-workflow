# Troubleshooting

| Observation | Interpretation / next action |
| --- | --- |
| `executable_or_cwd_missing` | Install missing CLI or select an existing trusted cwd; no fallback host |
| `remote_mismatch` | Fetch/push target differs or multiple URLs; inspect privately, do not rewrite automatically |
| `target_not_allowed` | Verify host/project/path and explicitly extend read policy only if task covers it |
| `require_worktree_root` | Use actual root, not a subdirectory or another worktree |
| Detached or unborn HEAD | Reads may work; explicitly choose/create authorized source branch before writes |
| `command_failed` | Raw stderr intentionally suppressed; diagnose privately; 404 is not proof of absence |
| CI_JOB_TOKEN cannot read user | Effective actor not established; use supported identity workflow, do not relabel token |
| `process_timeout` / `operation_timeout` | Reads incomplete; writes done outside helper would need unknown-outcome reconciliation |
| `output_limit` / `page_limit` / `item_limit` | Incomplete scope; narrow target or explicitly raise bounded limits; never call complete |
| `pagination_changed_or_repeated` | Moving collection/repeated page; recollect within budget, do not discard duplicates silently |
| `mr_changed_during_read` / `snapshot_changed` | Refresh entire relevant evidence; old review/pipeline no longer sufficient |
| `stale_snapshot` | Expired/future timestamp; refresh actual state, never edit timestamp to bypass |
| `marker_not_owned` / `ambiguous_note_marker` | Human/copied marker or duplicates; inspect manually, no overwrite |
| `line_not_in_diff` / `truncated_hunk` | Wrong/outdated/incomplete diff; get correct version or propose general feedback |
| MR pipeline SHA differs | Could be legitimate merged result/train; establish provenance before deciding |
| Green pipeline, skipped/manual/security job | Apply required-job policy; green alone does not authorize merge |
| Rebase conflict | Preserve operation; resolve only owned conflicts with tests and semantic review |
| POST timed out | Query exact resources/actor/content; absence from one read is inconclusive; never blind retry |

- Do not print config/token values to debug authentication. Do not disable TLS/SSH verification, bypass branch protection, synthesize approvals or force-push to resolve a blocker. Report exact unverified scope and next evidence needed.
