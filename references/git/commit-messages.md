# Commit Messages

## Choose the convention

- Read repository instructions, contribution guidance and commit-lint configuration. Inspect recent subjects as evidence, not as authority to copy mistakes.
- Follow the project's format, signing and trailer rules. Conventional Commits are a project choice, not a requirement of GitHub or GitLab.
- Default when no policy exists: imperative subject, capitalized first word, no trailing period, at most 72 characters. Wrap body prose at 72; keep indivisible URLs/code intact.
- Separate subject and body with a blank line. Explain the problem, reason for the change, relevant effects and limits. Omit a body for a self-explanatory trivial change.
- Include verified issue, pull request or merge request URLs when useful. Closing keywords cause workflow changes; use them only when the task should close that issue. Never invent references, signoffs or attribution.

```bash
git -C "$REPO" log -20 --format='%h %s'
git -C "$REPO" diff --cached --stat
git -C "$REPO" diff --cached --no-ext-diff --no-textconv
```

## Keep commits atomic

- Group one logical change with the tests and documentation needed to keep it correct and reviewable.
- Split unrelated fixes, independent dependency updates and incidental refactors. Keep a required enabling refactor with its dependent change if splitting would create a broken intermediate commit.
- Evaluate behavior and revertability, not file count or the word “and” in a subject.
- Prefer commits that build and pass relevant checks. Do not separate a bug fix from its regression test merely to create a “test” commit.
- Stage owned hunks using the Git workflow. Preserve unrelated staged work; use a separate owned tree when separation is uncertain.
- Rewrite/split existing commits only with history-rewrite scope. Published history needs coordination and an exact lease if republished.

## Plain and Conventional examples

```text
Reject expired password reset tokens

Expired tokens could reach the password update path when the
cached session remained valid. Check expiry before applying the
new password and cover the boundary in the regression suite.
```

```text
fix(auth): reject expired password reset tokens

Check token expiry before applying the new password.
```

- Use the repository's subject capitalization after a Conventional Commit prefix. Count the prefix toward its configured length limit.
- Select the type from the actual change: `fix`, `feat`, `docs`, `test`, `refactor`, `perf`, `build`, `ci` or `chore`, where that project allows it.
- Use `!` and a `BREAKING CHANGE:` footer only for a genuine breaking change and the project's release convention.

## Write and verify

```bash
cat > "$RUN/commit.txt" <<'COMMIT_TEXT_END'
Reject expired password reset tokens

Check token expiry before applying the new password.
COMMIT_TEXT_END
git -C "$REPO" diff --cached --check
git -C "$REPO" commit --file "$RUN/commit.txt"
git -C "$REPO" show --format=fuller --stat HEAD
git -C "$REPO" status --porcelain=v1 -z
```

- Review the complete index before commit. Keep required hooks/signing enabled.
- Verify commit parents, changed paths and preserved unrelated data. A failed hook may change the index; inspect before retry.
- For an authorized unpublished amend, use `git -C "$REPO" commit --amend --file "$RUN/commit.txt"` after the same checks. Record the replaced SHA; this rewrites history.
