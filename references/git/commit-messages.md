# Commit messages

## Contents

- [Format](#format)
- [Ticket ID](#ticket-id)
- [Types](#types)
- [Breaking changes and footers](#breaking-changes-and-footers)
- [Repository rules](#repository-rules)
- [Merges, reverts and operations in progress](#merges-reverts-and-operations-in-progress)
- [Hooks and amending](#hooks-and-amending)

## Format

```text
<type>(<scope>): <summary> [<TICKET_ID>]

- <area>: <what changed, and why if not obvious>.
- <what changed>.

<Token>: <value>
```

```text
fix(installer): escape output and tighten task selection [SECT-123]

- Task system: a standing instruction file no longer selects Linear.
- Installer and upgrade: escape control characters in output, clearer
  refusals.
- Tests strengthened; documents and the live trial record updated.

Closes: #456
```

- First line: type required, scope optional (`<type>: <summary>`); summary imperative, lower case, no period; at most 72 characters with the ticket. Shorten the summary, not the ticket.
- Body: a bulleted list, not prose. One change or effect per `- ` bullet, ending with a period; an `Area:` prefix when the commit touches several; wrap at 72 with two-space continuation; no headings or nesting. Omit the body when the first line says everything.
- One logical change per commit, with its tests and documentation. Unrelated changes get separate commits.
- Asked only for a message: write it and do not commit.

## Ticket ID

- When a ticket ID is given, end the first line with the primary one in square brackets, such as `[SECT-123]`.
- When none is given, leave the brackets off. Do not ask, invent one, write a placeholder or copy one from history.
- “Given” means: stated by the user for this work, or present in the current branch name, or required for this work by repository instructions.
- A branch-name ticket is a tracker project key, hyphen and number (`feat/SECT-123-token-refresh`). Versions, encodings and CVE numbers (`utf-8`, `v1-2`, `CVE-2024-1234`) are not tickets.
- The primary ticket is the one the user names as primary or first; failing that, the one in the branch name. List others in a `Refs:` footer.
- An issue or change-request number is not a ticket ID unless the project uses it as one.

## Types

| Type | Use it for |
| --- | --- |
| `feat` | A new feature |
| `fix` | A bug fix |
| `docs` | Documentation only |
| `style` | Formatting only, with no change to the logic |
| `refactor` | A code change that is neither a feature nor a fix |
| `perf` | A performance improvement |
| `test` | New or changed tests only |
| `build` | The build system or dependencies |
| `ci` | CI configuration |
| `chore` | Other maintenance |
| `revert` | A revert of an earlier commit |

- Choose by the effect of the whole commit: a fix that ships with tests and docs is `fix`.

## Breaking changes and footers

- Mark a real breaking change with `!` before the colon, a `BREAKING-CHANGE:` footer, or both.
- Footers form one block after a blank line, each `Token: value` with `-` for spaces in the token, so Git reads them as trailers. Write `BREAKING-CHANGE`: the spaced form can stop Git reading any footer in the block.

```text
feat(api)!: remove the v1 endpoints [SECT-123]

- API: clients must move to the v2 endpoints.

BREAKING-CHANGE: the v1 endpoints no longer respond.
```

- `Closes:` closes the issue when the commit reaches the default branch. Use it only when that is intended, otherwise `Refs:`.
- Add sign-off or attribution footers only when repository or user rules require them.

## Repository rules

- Written rules (contribution guide, commit-lint configuration, hooks) override this page, including types, ticket placement, signing and trailers.
- History overrides it only when recent subjects consistently follow another explicit scheme. Plain subjects without prefixes are not a scheme: use this format.
- Where a project squash-merges, the pull or merge request title becomes the commit subject, so title it in this format.

```bash
git -C "$REPO" log -10 --format='%h %s'
```

## Merges, reverts and operations in progress

- Check `git status` first. During a merge, cherry-pick, revert or rebase, do not unstage files or split the commit: the index holds the operation's result.
- Continue with the matching command and an empty editor, so Git keeps its prepared message and drops its comment lines. Without one, `merge --continue` and `rebase --continue` fail or wait for input.

```bash
GIT_EDITOR=true git -C "$REPO" merge --continue
```

```bash
GIT_EDITOR=true git -C "$REPO" cherry-pick --continue
```

```bash
GIT_EDITOR=true git -C "$REPO" revert --continue
```

```bash
GIT_EDITOR=true git -C "$REPO" rebase --continue
```

- A merge commit keeps Git's subject (`Merge branch 'x'`) and needs no type or ticket, unless the repository says otherwise.
- A revert you start uses the `revert` type, not Git's `Revert "..."` subject: `git revert --no-commit <oid>`, then commit with `--file` and name the reverted commit in a bullet.

## Hooks and amending

- Keep hooks and signing on. `--no-verify` needs the user's request.
- A failed hook makes no commit and may change files: fix, restage and commit again. Do not add `--amend`, which would change the previous commit.
- Amending an unpublished commit of this task is fine when asked to change it; a published one needs permission to rewrite and a lease push.

```bash
git -C "$REPO" commit --amend --file "$RUN/commit.txt"
```
