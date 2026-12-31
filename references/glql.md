# GLQL queries and write handoff

## Contents

- Query execution
- Fields and filters
- Results and pagination
- Creation and modification

## Query execution

- GLQL searches resources. `POST /glql` executes a query; POST here does not create an issue or MR.
- The API requires a deployment with GLQL API support. Do not infer API availability from embedded GLQL views; verify the endpoint on the selected instance.
- Keep YAML input at most 10,000 UTF-8 bytes; use a limit from 1 to 100. Narrow group queries by type, state, owner or date.
- Set either `project` or `group`. Avoid contradictory scope inside `query`; it can override the YAML scope.
- Use a private JSON body with literal YAML. No native `glab glql` command is assumed.

```bash
cat > "$RUN/query.yaml" <<'GLQL_QUERY_END'
fields: id,title,state,author
project: group/project
limit: 20
sort: updated desc
query: type = MergeRequest AND state = opened AND reviewer = currentUser()
GLQL_QUERY_END
jq -n --rawfile yaml "$RUN/query.yaml" '{glql_yaml:$yaml}' > "$RUN/glql-request.json"
glab api --hostname "$H" --method POST glql --input "$RUN/glql-request.json" > "$RUN/glql-page.json"
jq -e '.success == true and .error == null and (.data.nodes | type == "array") and (.data.pageInfo.hasNextPage | type == "boolean")' "$RUN/glql-page.json"
```

- Group epic example: replace the YAML with the following, then run the same JSON-build and query commands. Confirm type/field support on the target deployment.

```yaml
fields: id,title,state
group: group/subgroup
limit: 20
sort: updated desc
query: type = Epic AND state = opened AND updated > -30d
```

## Fields and filters

| Purpose | Query example |
| --- | --- |
| Issues/tasks | `type in (Issue, Task) AND state = opened` |
| Epics | `type = Epic AND state = opened` within a group |
| MRs | `type = MergeRequest AND draft = false` |
| Author/assignee | `author = @alice AND assignee = currentUser()` |
| Either assignee | `assignee in (@alice, @bob)` |
| Unassigned/assigned | `assignee = none` / `assignee = any` |
| Review/approval | `reviewer = currentUser()` / `approver = none`, MR scope |
| Labels | `label = ~"workflow::review"` / `label in (~bug, ~security)` |
| Both labels | `label = (~bug, ~security)` |
| Exclude label | `label != ~"workflow::done"` |
| Milestones | `milestone = %"1.2"` / `milestone = upcoming` / `milestone = none` |
| Dates | `created >= 2026-01-01 AND created < 2026-02-01` |
| Relative dates | `updated > -30d` / `due = today()` |
| Merged dates | `type = MergeRequest AND merged > -30d` |
| Branches | `type = MergeRequest AND targetBranch in ("main", "release")` |
| Other supported fields | `confidential = true`, `weight >= 5`, `health = "at risk"`, `iteration = current`, `subscribed = true` |
| Direct group only | `includeSubgroups = false` within group scope |

- Use `AND` between expressions and `in (...)` for alternatives in one field. Do not invent arbitrary OR/NOT grouping.
- Operators include `=`, `!=`, `in`, `>`, `<`, `>=`, `<=`; availability depends on field/type. Lists with `=` require all listed matches; `in` selects any.
- Keep an explicit type in queries to avoid mixing Issue, Task, Incident, Epic, Objective, KeyResult and MR semantics. Deployment support varies.
- `state=merged`, MR review fields and branch fields apply to MRs. `state=all` includes states; it does not include inaccessible items.
- Sort with `field asc|desc`, such as `created desc`, `updated asc`, `due asc` or `merged desc`, after confirming field support.
- Output selectors include `id,title,state,author,assignees,reviewers,labels,milestone,created,updated,closed,merged,due,draft,description`. Select only needed fields; description can expose sensitive content.
- Inspect the response `fields` mapping for aliases and actual keys. Do not assume selector spelling equals JSON key or that every type implements every field.

## Results and pagination

```bash
jq '[.data.nodes[] | {id,iid,reference,title,state,webUrl}]' "$RUN/glql-page.json"
jq '[.data.nodes[] | {reference,title,author:.author.username,assignees:[.assignees.nodes[]?.username],labels:[.labels.nodes[]?.title]}]' "$RUN/glql-page.json"
jq '{count:.data.count,hasNextPage:.data.pageInfo.hasNextPage,endCursor:.data.pageInfo.endCursor}' "$RUN/glql-page.json"
# Execute only if hasNextPage is true and the new nonempty cursor differs from prior cursors:
CURSOR=$(jq -er '.data.pageInfo.endCursor | select(type == "string" and length > 0)' "$RUN/glql-page.json")
jq --arg cursor "$CURSOR" '. + {after:$cursor}' "$RUN/glql-request.json" > "$RUN/glql-next.json"
glab api --hostname "$H" --method POST glql --input "$RUN/glql-next.json" > "$RUN/glql-next-page.json"
```

- Recheck success/errors and page shape on every page. Forward pagination uses `after`/`endCursor`; keep the same YAML query while following a cursor.
- Apply page/item/time bounds; detect repeated cursors/IDs. A null cursor with more pages is an error, not completion.
- Query timeouts and 429 responses require narrowing/backoff within the read budget. Do not loop on the same failing query.
- Do not label partial nodes, `.data.count` or a truncated result as a complete inventory. Report query scope and coverage.

## Creation and modification

- For a user request phrased as “create/update through GLQL”, use GLQL to find context, then select the resource write API in work-items.md.
- Issue writes use REST. Work-item and epic writes use GraphQL mutations or a verified CLI equivalent. MR writes use merge-requests.md.
- Preserve GIDs, IIDs and namespace separately. Do not turn a GLQL Issue/Epic GID into a WorkItem GID by changing its prefix; resolve the item through the namespace query.
- Search results do not provide authorization or a compare-and-swap guarantee. Re-read the exact resource, prepare the delta, execute once and verify.
