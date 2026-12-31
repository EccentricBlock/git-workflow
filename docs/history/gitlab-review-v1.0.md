# Specification review and implementation decisions

Historical release evidence. Use ../validation.md and current contracts for v1.2.

Historical v1.0 review. The integrated v1.1 local mutation design supersedes
its read-helper-only architecture; see [worktree spec review](worktree-review-v1.1.md).


Input: original edition 1.0, 15 October 2026. Review date: 15 October 2026.
The unmodified input is [original-spec.md](../original-spec.md). This review critiques
a proposed implementation; it does not assert defects in a running application.

## Findings and disposition

| Finding | Consequence | Improvement implemented |
| --- | --- | --- |
| No parent skill or human-gate implementation supplied | Cannot safely patch unspecified interfaces | Standalone portable entry point; parent integration contract in maintenance docs |
| “Implementation-ready” precedes runtime verification | Flags/permissions can differ from web docs | Documentation-checked capability profile; explicit live acceptance gap |
| Require pipeline SHA = source SHA throughout | Rejects valid merged-result/train pipelines | Separate detached equality from merged-commit provenance; unknown stays unknown |
| Pipeline project absent from snapshot | Fork pipeline may be queried in wrong project | Carry/check pipeline project ID; require its own allowlist entry |
| Read-before-write treated too strongly | TOCTOU races remain in descriptions/comments/triggers | Document endpoint-specific atomic guards and residual races |
| “Human gate” could become repeated confirmation | Ignores already delegated authority | Reuse explicit session/task scope; prepare missing-scope request only when needed |
| “Every consequential mutation” not tied to an executor design | Local checks might look like permission enforcement | Explicit agent/runbook execution boundary; no mutation wrapper or approval booleans |
| Shell argument arrays alone insufficient | Git option/pathspec injection remains | Validate refs; literal-pathspec staging and exact push refspec |
| Generic fetch --prune example | Shared refs can be removed unnecessarily | Scoped fetch, no default prune; inspect effective push routes and settings |
| Snapshot lacks target revision implications | Source SHA pin does not freeze target branch | Record target revision for merge/rebase; stronger server policy for strict immutability |
| Remote-only queries unnecessarily require a clone | Blocks legitimate explicit API inspection | Separate explicit remote reads from local Git binding |
| `--paginate` offers no page cap | Unbounded data/cost and incomplete claims | Explicit page/item/byte/deadline limits; fail on repeated pages or exhaustion |
| Marker plus one absence check not idempotency | Duplicate comments/MRs after delayed response | Actor ownership, exact content, bounded reconciliation; no blind POST retry |
| HTTP success used as possible completion shortcut | Queued merges/jobs may not complete | Independent postconditions and unknown/partial outcomes |
| Redaction requirement too absolute | Regex cannot guarantee secret removal | Minimize emitted fields; no raw stderr/notes/logs; semantic review for excerpts |
| Auth identity and token precedence not isolated | Wrong actor/host may receive credentials | Explicit host, project path/ID, /user actor; credential selection remains trusted host responsibility |
| CI lint and pipeline run can imply external effects | Includes, deployment jobs and descendants matter | Explicit egress/side effects; no auto retry/play; downstream gaps surfaced |
| Test matrix mixes local and live evidence | Stub pass can be misrepresented as production readiness | Separate automated, agent-scenario, documentation and live evidence |

## Architecture choice

Primary creation pattern: operate/recover. Deterministic code is restricted to
bounded reads and validation. Native git/glab remain the mutation clients, used
by the agent with the domain runbooks. This avoids a second permission framework
and a sprawling partial SDK. It is a conscious implementation choice, not a
claim that every workflow is automatically enforced. Automated mutation executors
are **not** included. All requested workflow domains have concrete preconditions,
commands/endpoints, postconditions and recovery branches.

No third-party Python dependencies, no embedded token management, no universal
`--execute`/`--yes` bypass. Linux is the tested helper platform; portable Markdown
is usable in skill-capable agents. Trusted filesystem parents and process
configuration are assumptions. Hostile repositories require external isolation.

## Traceability

| Source section | Delivered implementation / validation |
| --- | --- |
| 1–3 Purpose/composition | SKILL.md, README, references routing; structural checks |
| 4 Environment/snapshot | environment reference; parse_remote, validate_policy, preflight, Reader.project; target/remote/auth tests |
| 5 Authority | core boundaries and action contract; no untrusted approval switch |
| 6 Git lifecycle | repository runbook, staged_paths; real Git index/worktree/conflict/transport tests |
| 7 MR lifecycle | MR runbook, endpoint map, collect_mr, fresh_pair; fork/stale/missing tests; live writes unverified |
| 8 Discussions | discussions runbook, inline_position, reconcile_notes; renamed/deleted/context/stale/ownership tests |
| 9 CI lifecycle | pipelines runbook, jobs/bridges collection; fork/merged-result/manual/failure fixtures; execution unverified |
| 10 API/envelopes | explicit GET Reader, strict JSON, finite pages/deadline; malformed/error/output tests |
| 11 Security/reliability | action contract, architecture flows, subprocess bounds; hostile string and secret-output tests |
| 12 End-to-end workflows | composition of Git/MR/discussion/CI runbooks; disposable acceptance steps |
| 13–14 Build/acceptance | tests, validation report, maintenance handoff and live acceptance matrix |
| 15 Config | strict example JSON read policy; write policy remains parent/harness responsibility |
| 16 Pitfalls | distributed into operational references and tests, not bulk-loaded duplicate checklist |
| 17–18 Sources/handoff | sources.md, compatibility.md, README, maintenance.md, original input retained |

## Remaining verification

No authenticated disposable GitLab instance or installed glab was supplied.
Server-specific approval/merge/train behavior, pipeline side effects, actual CLI
flags, live credentials and complete remote lifecycle must be verified before
production adoption. Local and synthetic tests cannot establish those claims.
