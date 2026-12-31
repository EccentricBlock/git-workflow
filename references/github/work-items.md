# GitHub issues, sub-issues and projects

## Contents

- [Identity and write rules](#identity-and-write-rules)
- [Issues](#issues)
- [Typed items and hierarchy](#typed-items-and-hierarchy)
- [Planning fields and state](#planning-fields-and-state)
- [Response checks and recovery](#response-checks-and-recovery)

## Identity and write rules

- Use search to locate candidates; read the selected resource before writing.
- Bind host, repository and number. The REST `id`, the `node_id` and the number differ: sub-issue and dependency endpoints take the REST `id`, GraphQL takes the node ID.
- Issues and pull requests share numbers. An `issues/N` response with a `pull_request` key is a pull request.
- GitHub has no epics or work items. When an epic is asked for, say what you will create instead (a parent issue with sub-issues, plus an issue type or Project if the organization uses them) and wait for a yes. Never silently create a plain issue.
- Issue types are defined per organization and unavailable for personal repositories. Never invent a type or label to stand in for one without agreement.
- Deleting or transferring an issue needs its own permission.

## Issues

- Write the body from a template and check it for unfilled placeholders first: ../shared/messages.md.
```bash
ISSUE=17
gh api --hostname "$H" --method GET "repos/$R/issues" --raw-field state=open --field per_page=100 --field page=1
gh api --hostname "$H" --method GET "repos/$R/issues/$ISSUE" > "$RUN/issue-before.json"
jq -n --arg title 'Reject expired password reset tokens' --rawfile body "$RUN/body.md" '{title:$title,body:$body}' > "$RUN/create-issue.json"
gh api --hostname "$H" --method POST "repos/$R/issues" --input "$RUN/create-issue.json" > "$RUN/created-issue.json"
jq -n --rawfile body "$RUN/body.md" '{body:$body}' > "$RUN/update-issue.json"
gh api --hostname "$H" --method PATCH "repos/$R/issues/$ISSUE" --input "$RUN/update-issue.json"
gh api --hostname "$H" --method PATCH "repos/$R/issues/$ISSUE" --raw-field state=closed --raw-field state_reason=completed
gh api --hostname "$H" --method PATCH "repos/$R/issues/$ISSUE" --raw-field state=open
```

- Examples are separate actions. After a create, verify using the returned number.
- Closing keywords in commits and pull request bodies close issues on merge; check the effect before publishing text.
- Issue comments use the same endpoints, ownership and reconciliation rules as conversation comments in review.md.

```bash
gh api --hostname "$H" --method GET "repos/$R/issues/$ISSUE/comments" --field per_page=100 --field page=1
gh api --hostname "$H" --method POST "repos/$R/issues/$ISSUE/comments" --input "$RUN/body.json"
gh api --hostname "$H" --method PATCH "repos/$R/issues/comments/$N" --input "$RUN/body.json"
gh api --hostname "$H" --method GET "repos/$R/issues/comments/$N"
```

- Delete only when the user asks; it cannot be undone:

```bash
gh issue delete "$ISSUE" --repo "$H/$R" --yes
gh api --hostname "$H" --method DELETE "repos/$R/issues/comments/$N"
```

## Typed items and hierarchy

- Sub-issue, parent and issue-type endpoints are not in GitHub's published REST descriptions for Enterprise Server 3.19 or 3.23 (checked 2026-12-31); issue dependencies are. Probe the server, and if they are unavailable report that and agree another mapping, such as a task list in the parent body.
- `CHILD_ID` and `BLOCKER_ID` are REST `id` values read from those issues, not their numbers.
- Check the existing parent before adding a child: a child has one parent, and `replace_parent` moves it.

```bash
gh api --hostname "$H" --method GET "repos/$R/issues/$ISSUE/sub_issues" --field per_page=100 --field page=1
gh api --hostname "$H" --method GET "repos/$R/issues/$ISSUE/parent"
CHILD_ID=$(gh api --hostname "$H" --method GET "repos/$R/issues/$CHILD" --jq .id)
jq -n --argjson child "$CHILD_ID" '{sub_issue_id:$child}' > "$RUN/sub-issue.json"
gh api --hostname "$H" --method POST "repos/$R/issues/$ISSUE/sub_issues" --input "$RUN/sub-issue.json"
gh api --hostname "$H" --method DELETE "repos/$R/issues/$ISSUE/sub_issue" --input "$RUN/sub-issue.json"
gh api --hostname "$H" --method GET "repos/$R/issues/$ISSUE/dependencies/blocked_by" --field per_page=100 --field page=1
jq -n --argjson blocker "$BLOCKER_ID" '{issue_id:$blocker}' > "$RUN/dependency.json"
gh api --hostname "$H" --method POST "repos/$R/issues/$ISSUE/dependencies/blocked_by" --input "$RUN/dependency.json"
gh api --hostname "$H" --method DELETE "repos/$R/issues/$ISSUE/dependencies/blocked_by/$BLOCKER_ID"
# Organization issue types, where defined:
gh api --hostname "$H" --method GET "orgs/$ORG/issue-types"
gh api --hostname "$H" --method PATCH "repos/$R/issues/$ISSUE" --raw-field type=Bug
```

## Planning fields and state

- Labels and assignees have additive endpoints; a PATCH with `labels` or `assignees` replaces the list.
- Projects need the `project` token scope (`read:project` to read). `gh project` has no hostname flag, so set `GH_HOST` for that one command.
- Resolve project, item, field and option IDs from the server; never guess them.

```bash
printf '%s\n' '{"labels":["security"]}' > "$RUN/labels.json"
gh api --hostname "$H" --method POST "repos/$R/issues/$ISSUE/labels" --input "$RUN/labels.json"
gh api --hostname "$H" --method DELETE "repos/$R/issues/$ISSUE/labels/triage"
printf '%s\n' '{"assignees":["octocat"]}' > "$RUN/assignees.json"
gh api --hostname "$H" --method POST "repos/$R/issues/$ISSUE/assignees" --input "$RUN/assignees.json"
gh api --hostname "$H" --method DELETE "repos/$R/issues/$ISSUE/assignees" --input "$RUN/assignees.json"
gh api --hostname "$H" --method GET "repos/$R/milestones" --field per_page=100 --field page=1
gh api --hostname "$H" --method PATCH "repos/$R/issues/$ISSUE" --field milestone=3
GH_HOST="$H" gh project list --owner "$ORG" --format json
GH_HOST="$H" gh project field-list "$PROJECT_NUMBER" --owner "$ORG" --format json
GH_HOST="$H" gh project item-list "$PROJECT_NUMBER" --owner "$ORG" --format json
GH_HOST="$H" gh project item-add "$PROJECT_NUMBER" --owner "$ORG" --url "$ISSUE_URL"
GH_HOST="$H" gh project item-edit --project-id "$PROJECT_ID" --id "$ITEM_ID" --field-id "$FIELD_ID" --single-select-option-id "$OPTION_ID"
```

- Project item listings have a default limit; raise `--limit` deliberately and report coverage.

## Response checks and recovery

```bash
jq -e '(.number | type == "number") and (has("pull_request") | not)' "$RUN/issue-before.json"
jq -e '(.id | type == "number") and (.html_url | type == "string")' "$RUN/created-issue.json"
```

- Verify exact repository, number and requested fields through a separate read; a success status alone is not enough.
- GraphQL mutations need the top-level `errors` check even with HTTP 200.
- On create timeout, list bounded recent issues and compare actor, title, body and time. One absent result does not prove failure. Never loop over search results and mutate them without explicit item-set scope.
- On update timeout, re-read and compare before, desired and current values; preserve concurrent human changes. A 404 after deletion may instead mean lost access.
