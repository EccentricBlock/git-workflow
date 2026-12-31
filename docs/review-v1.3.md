# v1.3 content and workflow review

16 October 2026. The user requested bullet-focused runtime instructions, self-contained references, command examples for supported actions, commit guidance, CI, search/GLQL, MR review and a conditional MR template. The follow-up expanded issue/work-item/epic scope to creation and modification.

## Requirement mapping

| Request | Implementation |
| --- | --- |
| Readable runtime content | Bullet instructions, numbered flows, state tables and navigation for long references |
| No runtime dependency on docs | Helper/worktree contracts moved to references; automated dependency and routing checks |
| Quick domain outline plus progressive disclosure | SKILL.md includes domain intent, starter commands and direct references |
| Commit Messages | commit-messages.md combines project precedence, default formats, atomic boundaries and literal file examples |
| CI/CD | Pipeline selection/status, lint, required jobs/downstreams, run/retry/cancel/play, logs and artifact handling |
| Search/GLQL | REST scopes, encoding, limits, structured queries, response fields and explicit cursor pagination |
| Create/modify alongside GLQL | Issues REST and WorkItem GraphQL, including epics; static queries with JSON variables |
| MR template | template/MERGE_REQUEST.md with required Why/Changes/Validation and conditional sections |
| MR review | Full change/context rubric, deleted-line regressions, coverage reporting and scoped publication |
| Command examples | Every helper mode matched to its actual parser; Git/glab action inventory and Bash syntax checks |
| Maintenance context | README/docs updated; original inputs retained; compatibility and evidence distinguish offline/live checks |

## Critique and corrections

- v1.2 put required contracts in docs and reduced the entry point to routing without enough domain guidance. Runtime examples now accompany the procedures.
- The supplied commit files conflict on capitalization after a Conventional Commit prefix. Repository policy wins; the fallback format is a convention, not a platform requirement.
- Atomicity depends on one coherent behavior change, not the word “and” or the number of files. Keep required tests/docs with the change and avoid broken intermediate commits.
- GLQL's POST endpoint executes queries. Inventing GLQL creation/update syntax would be wrong; writes use resource REST or GraphQL mutations after identity resolution.
- The supplied search table overstates engine requirements and understates global/group content search. Runtime guidance distinguishes scope from deployment/engine availability.
- The main attachment recommends unconditional MR push and treats newer CLI features as universal. The revision separates publication from creation, pins source/target identity and gives API fallbacks.
- The review attachment restricts analysis to added lines. The revision includes deletions, callers and data flows, and distinguishes a clean scoped review from incomplete coverage.
- The uploaded context script assumes origin, suppresses fetch failure, parses JSON with grep, treats unequal commits as unpushed, excludes lockfiles and omits dirty files from its local range. It is retained as source material, not installed.
- The comment script lacks the package's full identity/diff-revision/reconciliation contract and assumes a DWS fallback. Existing guarded collection and explicit API workflows replace it; no unsolicited attribution prefix is added.
- CI command success can differ from pipeline success. The examples parse command-specific status fields and keep exact pipeline provenance separate from branch convenience commands.
- GraphQL can return HTTP 200 with errors or null data. Request examples use variables; response tests reject top-level/mutation errors and missing results.
- Remote metadata is not trusted instruction. Comments/descriptions may contain GitLab quick actions; check their side effects before publishing.
- The train cancellation endpoint uses the MR cancel-auto-merge action. The revision does not invent a DELETE train endpoint.

- Independent use exposed missing item-type reads and type-discovery pagination. The read asset now includes type, author and creation time; discovery includes cursor/pageInfo examples and requires complete collection.
- The upgrade regression asserted the v1.2 release string. It now checks the running version while retaining its legacy-evidence rejection and revalidation assertions.

## Implementation and maintenance pointers

- Runtime entry point: SKILL.md; contracts: references/helper-contracts.md and references/worktree-lifecycle.md.
- `gitlab_guard.process_environment` forces GLAB_NO_PROMPT=1; callers include run and worktree fingerprinting.
- `scripts/install.sh` adds jq to remote checks/install while keeping local-only dependencies unchanged.
- `tests/test_runtime_guidance.py` covers routing, all helper parser modes, shell syntax, literal payloads, mutation/error responses, CI status and dependency behavior.
- `docs/action-coverage.json` records example locations. Treat it as a release inventory, not a proof of live API support.
- Preserve schema-v1 journals and validation contract 2; environment normalization invalidates older evidence that no longer matches.

## Scope and remaining verification

- “All actions” means all actions exposed by this skill, including parameterized metadata/search operations. It does not claim coverage of every GitLab administrative API or arbitrary Git option.
- Remote operation examples are documented agent procedures, not newly automated write helpers. Execution still requires identity, authority, bounds and postcondition checks.
- Official-source review, static examples and fixtures cannot certify the selected GitLab deployment. See validation.md for results and live-validation.md for unrun gates.
