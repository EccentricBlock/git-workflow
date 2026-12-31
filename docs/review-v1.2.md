# v1.2 correctness and concision review

15 October 2026. This review supersedes earlier completion claims. The v1.1 suite
passed but missed important state and cleanliness cases. Tests passing did not
justify assuming those flows were correct.

## Confirmed defects and changes

| Finding | Consequence | Correction and regression |
| --- | --- | --- |
| Reused candidate returned ok with unresolved conflicts | Fresh callers could mistake an unfinished merge for readiness | One observation classifier for reuse/resume/reconcile; repeated-conflict and interrupted-reconcile tests |
| Ready candidate could lack the source merge after interruption | Repeating preparation silently did no work | needs_merge with explicit next action; no implicit replay; already-contained source remains a valid no-op |
| assume-unchanged / skip-worktree hid edits | Handover could certify a changed working file | Detect index flags and block; both flag variants reproduced against v1.1 |
| Unsupported resolution checked after commit | A rejected operation could already advance HEAD | Inspect supported layout and staged tree before commit; legacy LFS-policy fixture demonstrably advanced HEAD, corrected fixture preserves it |
| Failed/externally changed states were easy to confuse with readiness | Resume/reuse status and manifest labels disagreed | Explicit dirty/stale/retained/conflict/needs_commit/needs_merge meanings; historical manifest labels are not readiness |
| Fingerprint hashed ambient rather than effective child environment | Unrelated host drift prevented reuse; normalized variables were misrepresented | Shared process_environment; optional complete explicit check environment; host-drift, isolation, normalized-env and plan-change tests |
| GitLab preflight accepted Git directory/index overrides | Local evidence could describe a redirected index/repository | Shared early rejection before any command |
| MR lifecycle not included in end-of-read comparison | Collector could return initial open/draft/merge state after it changed | Compare lifecycle/deletion/squash fields as well as identity; read allowed source project's canonical identity |
| Arbitrary diff_refs dictionary passed to output | Violated the normalized-output/data-minimization contract | Emit only validated base/start/head SHAs; synthetic extra secret field is dropped |
| Missing job status/name/stage accepted | Incomplete records looked like successful complete collection | Required-field validation; unknown nonempty statuses remain visible for caller assessment |
| splitlines treated payload control/Unicode separators as diff lines | Valid line positions failed or were miscounted | Split only LF; verify six embedded separator cases and exact no-newline marker |
| URL port zero normalized as ordinary host | Invalid transport input could match the wrong normalized identity | Reject zero for HTTPS/SSH; boundary regression |
| Merge guidance relied on omitted deletion flag | Did not establish source-branch retention under existing/project settings | Explicit merge payload and inspection of existing deletion/strategy policy; unverified behavior blocks action |
| Thin manifest lifecycle validation and unclear upgrade semantics | Malformed states could enter later flows; old evidence could be misunderstood | Validate state/operation/input shapes; contract 2 rejects old passing evidence until checks rerun |
| Setup check conflated local readiness with GitLab authentication | Misleading guidance for local-only use | Local-specific result, Linux/runtime gate and tests proving glab is not invoked |

The critical regressions were exercised against the previous implementation before
or alongside correction. Other added cases strengthen documented boundaries; they
are not all claims of independently reproduced exploitable vulnerabilities.

## Simplified structure

SKILL.md fell from 1,144 to 510 whitespace-delimited words; README from 713 to 320.
Operation references own their specific rules. The router now selects a flow,
with shared invariants instead of repeating command examples and policy paragraphs.
A single worktree command/status contract defines exit behavior and recovery steps.
Historical specs/reviews remain available for maintenance and are clearly separated
from current runtime instructions. No requested Git/MR/discussion/CI/worktree
operation was silently replaced with an unrelated capability.

## Deliberate limits

The helper automates only owned local ort merge-candidate operations. Rebase,
squash, stash, setup, target promotion and destructive cleanup remain excluded
helper modes with explicit agent procedures. A generic cleanup algorithm cannot
prove ignored database/process/retention safety; retaining work is intentional.

There is no distributed or hostile-writer guarantee, atomic GitLab cross-resource
snapshot, full toolchain attestation or automated judgment of test adequacy.
Explicit environment plans are trusted local executable configuration, not a
sandbox or secret store. GitLab merge/retention behavior still requires actual
deployment validation; documentation and fixture tests cannot certify it.

## Implementation pointers

Stable function names are preferred for maintenance; line numbers below refer to
this release and may move. `scripts/worktrees.py`: `inspect` (149), `read_plan`
(222), `Store.load` (253), `Store.finish_merge`, `Store.fingerprint`,
`Store.observation`. `scripts/gitlab_guard.py`: `reject_git_overrides` (161),
`process_environment` (165), `collect_mr` (300), `inline_position` (396).
`tests/test_review_regressions.py` contains the new regressions.

Read [validation.md](validation.md) for exact release results, independent
scenarios and unrun gates.
