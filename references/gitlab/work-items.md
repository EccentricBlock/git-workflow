# GitLab issues, work items and epics

## Contents

- [Identity and write rules](#identity-and-write-rules)
- [Issues](#issues)
- [Typed items and hierarchy](#typed-items-and-hierarchy)
- [Planning fields and state](#planning-fields-and-state)
- [Response checks and recovery](#response-checks-and-recovery)

## Identity and write rules

- Use search/GLQL to locate candidates; read the selected resource before writing.
- Bind host plus project/group namespace and IID. GraphQL mutations require the returned WorkItem GID. REST numeric ID, scoped IID and GraphQL GID are different identifiers.
- Use the Issues REST API for supported issue fields; use WorkItem GraphQL for typed work items and epics. Do not route every `/work_items/` URL to Issues REST or assume every work item is a project issue.
- Resolve epic/work-item IDs through the namespace query. Deprecated epic IDs do not equal WorkItem IDs; never rewrite a GID prefix.
- Check type/widget/edition support and namespace membership. Never hard-code a work-item type ID or silently create an Issue when an Epic was requested.
- Deletion, confidentiality changes and moves between namespaces need their own permission.

## Issues

- Write the body from a template and check it for unfilled placeholders first: ../shared/messages.md.
- Set `P` to the verified issue project and `ISSUE_IID` to the issue's scoped IID. Use private reviewed body files as in ../shared/command-conventions.md.

```bash
ISSUE_IID=17
glab api --hostname "$H" --method GET "projects/$P/issues" --raw-field state=opened --raw-field search=authentication --field per_page=100 --field page=1
glab api --hostname "$H" --method GET "projects/$P/issues/$ISSUE_IID" > "$RUN/issue-before.json"
jq -n --arg title 'Reject expired password reset tokens' --rawfile description "$RUN/body.md" '{title:$title,description:$description}' > "$RUN/create-issue.json"
glab api --hostname "$H" --method POST "projects/$P/issues" --input "$RUN/create-issue.json" > "$RUN/created-issue.json"
# Re-read and compare current content before replacing it:
jq -n --rawfile description "$RUN/body.md" '{description:$description}' > "$RUN/update-issue.json"
glab api --hostname "$H" --method PUT "projects/$P/issues/$ISSUE_IID" --input "$RUN/update-issue.json"
# Metadata example: select only requested fields and verified IDs:
printf '%s\n' '{"title":"Reject expired tokens","add_labels":"security","remove_labels":"triage","assignee_ids":[7],"milestone_id":12,"due_date":"2026-12-01"}' > "$RUN/issue-metadata.json"
glab api --hostname "$H" --method PUT "projects/$P/issues/$ISSUE_IID" --input "$RUN/issue-metadata.json"
glab api --hostname "$H" --method PUT "projects/$P/issues/$ISSUE_IID" --raw-field state_event=close
glab api --hostname "$H" --method PUT "projects/$P/issues/$ISSUE_IID" --raw-field state_event=reopen
glab api --hostname "$H" --method GET "projects/$P/issues/$ISSUE_IID"
```

- Examples are separate actions. On create, capture the returned IID and switch the verification read to that IID; do not use the example existing IID.
- Arrays such as `assignee_ids` replace the list. Prefer additive label fields where supported, preserve other fields, and verify scoped-label side effects.
- Closing/description quick actions can change linked workflow state. Inspect supplied prose for slash commands and authorize those effects before publishing.
- For issue notes, use exact note identity and the same body/ownership/reconciliation rules as MR notes:

```bash
glab api --hostname "$H" --method GET "projects/$P/issues/$ISSUE_IID/notes" --field per_page=100 --field page=1
glab api --hostname "$H" --method POST "projects/$P/issues/$ISSUE_IID/notes" --input "$RUN/body.json"
glab api --hostname "$H" --method PUT "projects/$P/issues/$ISSUE_IID/notes/$N" --input "$RUN/body.json"
glab api --hostname "$H" --method GET "projects/$P/issues/$ISSUE_IID/notes/$N"
```

- Delete only when the user asks; it cannot be undone:

```bash
glab api --hostname "$H" --method DELETE "projects/$P/issues/$ISSUE_IID"
glab api --hostname "$H" --method DELETE "projects/$P/issues/$ISSUE_IID/notes/$N"
```

## Typed items and hierarchy

- Set `NS` to a verified project namespace such as `group/project`, or group namespace such as `group/subgroup` for an Epic. Keep `ITEM_IID` a string.
- The bundled `.graphql` files contain static operations. JSON variables carry all content. The schema command below inspects inputs, enums and object fields/arguments; use `INPUT_TYPE=Namespace`, `WorkItem` or a returned widget type when adapting reads. Confirm target support before writes.

```bash
NS=group/subgroup
ITEM_IID=17
jq -n --rawfile query "$SKILL/assets/graphql/gitlab/work-item-types.graphql" --arg path "$NS" '{query:$query,variables:{path:$path}}' > "$RUN/types-request.json"
glab api --hostname "$H" --method POST graphql --input "$RUN/types-request.json" > "$RUN/types.json"
jq -e '(.errors // [] | length) == 0 and .data.namespace != null' "$RUN/types.json"
jq '.data.namespace.workItemTypes' "$RUN/types.json"
```

- Run the next-page commands only if `hasNextPage=true`. Retain each page separately.

```bash
CURSOR=$(jq -er '.data.namespace.workItemTypes.pageInfo.endCursor | select(type == "string" and length > 0)' "$RUN/types.json")
jq --arg cursor "$CURSOR" '.variables.after=$cursor' "$RUN/types-request.json" > "$RUN/types-next-request.json"
glab api --hostname "$H" --method POST graphql --input "$RUN/types-next-request.json" > "$RUN/types-next.json"
```

- After checking terminal pageInfo, aggregate the collected nodes and select the intended type:

```bash
# Single-page collection:
jq '.data.namespace.workItemTypes.nodes' "$RUN/types.json" > "$RUN/types-all.json"
# Two-page alternative (use the exact retained response files):
jq -s '[.[].data.namespace.workItemTypes.nodes[]]' "$RUN/types.json" "$RUN/types-next.json" > "$RUN/types-all.json"
# Select exactly one type by the returned name, for example Epic:
TYPE_ID=$(jq -er '[.[] | select(.name == "Epic")] | if length == 1 then .[0].id else error("ambiguous or unavailable type") end' "$RUN/types-all.json")
jq -n --rawfile query "$SKILL/assets/graphql/gitlab/work-item-read.graphql" --arg path "$NS" --arg iid "$ITEM_IID" '{query:$query,variables:{path:$path,iid:$iid}}' > "$RUN/read-item.json"
glab api --hostname "$H" --method POST graphql --input "$RUN/read-item.json" > "$RUN/item-before.json"
jq -e '(.errors // [] | length) == 0 and .data.namespace.workItem != null' "$RUN/item-before.json"
jq -e --arg path "$NS" --arg type "$TYPE_ID" '(.errors // [] | length) == 0 and .data.namespace.fullPath == $path and .data.namespace.workItem != null and .data.namespace.workItem.workItemType.id == $type' "$RUN/item-before.json"
ITEM_GID=$(jq -er '.data.namespace.workItem.id' "$RUN/item-before.json")
```

- Discover types in the selected namespace. Validate each page's errors, namespace and nodes; collect pages until `hasNextPage=false`. Apply the collection bounds in ../shared/command-conventions.md and reject missing/repeated cursors or IDs.
- Choose the aggregation command matching the retained pages. Do not run both alternatives, include request files, or choose a type from a partial inventory.
- If connection arguments or fields differ on the deployment, inspect its schema before adapting; never drop pagination and assume completeness.
- Check the existing item's returned `workItemType` against the requested type before mutation. Read `author` and `createdAt` when reconciling an uncertain create.
- For a new task/issue type use its returned name and namespace-supported type ID. Epics use the same create/update/delete operations with their verified Epic type and group scope.
- Create a reviewed item:

```bash
jq -n --rawfile query "$SKILL/assets/graphql/gitlab/work-item-create.graphql" --arg path "$NS" --arg type "$TYPE_ID" --arg title 'Harden password reset' --rawfile description "$RUN/body.md" '{query:$query,variables:{input:{namespacePath:$path,workItemTypeId:$type,title:$title,descriptionWidget:{description:$description}}}}' > "$RUN/create-item.json"
glab api --hostname "$H" --method POST graphql --input "$RUN/create-item.json" > "$RUN/create-item-result.json"
jq -e '(.errors // [] | length) == 0 and .data.workItemCreate != null and (.data.workItemCreate.errors | type == "array" and length == 0) and .data.workItemCreate.workItem != null' "$RUN/create-item-result.json"
```

- Capture returned `id` and `iid`; read that new IID in `NS` and compare title/type/content before reporting creation. The mutation response alone is not independent verification.

## Planning fields and state

- Send only the requested delta. Re-read current content before update; timestamps alone do not give compare-and-swap protection.

```bash
jq -n --rawfile query "$SKILL/assets/graphql/gitlab/work-item-update.graphql" --arg id "$ITEM_GID" --arg title 'Harden password reset validation' --rawfile description "$RUN/body.md" '{query:$query,variables:{input:{id:$id,title:$title,descriptionWidget:{description:$description}}}}' > "$RUN/update-item.json"
glab api --hostname "$H" --method POST graphql --input "$RUN/update-item.json" > "$RUN/update-item-result.json"
# Close/reopen are alternatives using the same verified GID:
jq -n --rawfile query "$SKILL/assets/graphql/gitlab/work-item-update.graphql" --arg id "$ITEM_GID" '{query:$query,variables:{input:{id:$id,stateEvent:"CLOSE"}}}' > "$RUN/close-item.json"
glab api --hostname "$H" --method POST graphql --input "$RUN/close-item.json" > "$RUN/close-item-result.json"
jq '.variables.input.stateEvent="REOPEN"' "$RUN/close-item.json" > "$RUN/reopen-item.json"
glab api --hostname "$H" --method POST graphql --input "$RUN/reopen-item.json" > "$RUN/reopen-item-result.json"
```

- Delete a work item only when the user asks; it cannot be undone:

```bash
jq -n --rawfile query "$SKILL/assets/graphql/gitlab/work-item-delete.graphql" --arg id "$ITEM_GID" '{query:$query,variables:{input:{id:$id}}}' > "$RUN/delete-item.json"
glab api --hostname "$H" --method POST graphql --input "$RUN/delete-item.json" > "$RUN/delete-item-result.json"
```

- gitlab.com answers the schema-input query with its whole schema (about 10 MB, above the usual read bound): allow 16 MiB for this one private file and pass only the selected type into context. Other servers may return just the type.
- For supported metadata widgets, inspect the actual input type before constructing the delta. Preserve existing lists unless replacement is requested. Clearing fields may require null, an empty list or a dedicated remove field; inspect that widget's schema/semantics.

```bash
# Choose the needed input type; this command also supports WorkItemStateEvent:
INPUT_TYPE=WorkItemUpdateInput
jq -n --rawfile query "$SKILL/assets/graphql/gitlab/schema-input.graphql" --arg name "$INPUT_TYPE" '{query:$query,variables:{name:$name}}' > "$RUN/schema-request.json"
glab api --hostname "$H" --method POST graphql --input "$RUN/schema-request.json" > "$RUN/schema-result.json"
jq -e --arg name "$INPUT_TYPE" '(.errors // [] | length) == 0 and ([.data.__type // empty, .data.__schema.types[]?] | map(select(.name == $name)) | length == 1)' "$RUN/schema-result.json"
jq --arg name "$INPUT_TYPE" '[.data.__type // empty, .data.__schema.types[]?][] | select(.name == $name)' "$RUN/schema-result.json"
# Read the nested input type named by the schema, then author a checked delta:
# Example after confirming confidential is supported and its change is authorized:
jq -n --arg id "$ITEM_GID" '{id:$id,confidential:true}' > "$RUN/item-delta.json"
jq -n --rawfile query "$SKILL/assets/graphql/gitlab/work-item-update.graphql" --slurpfile input "$RUN/item-delta.json" '{query:$query,variables:{input:$input[0]}}' > "$RUN/item-metadata.json"
glab api --hostname "$H" --method POST graphql --input "$RUN/item-metadata.json" > "$RUN/item-metadata-result.json"
```

- Add only requested fields from these JSON examples to `item-delta.json`; keep its verified `id`. Replace sample IDs with IDs resolved on the selected host. Run the same metadata mutation command above.

| Requested change | JSON fields to merge into the update delta |
| --- | --- |
| Assignees (replace list) | `"assigneesWidget":{"assigneeIds":["gid://gitlab/User/7"]}` |
| Labels (add/remove) | `"labelsWidget":{"addLabelIds":["gid://gitlab/GroupLabel/8"],"removeLabelIds":[]}` |
| Milestone | `"milestoneWidget":{"milestoneId":"gid://gitlab/Milestone/12"}` |
| Iteration | `"iterationWidget":{"iterationId":"gid://gitlab/Iteration/9"}` |
| Fixed dates | `"startAndDueDateWidget":{"isFixed":true,"startDate":"2026-11-01","dueDate":"2026-12-01"}` |
| Weight | `"weightWidget":{"weight":3}` |
| Health | `"healthStatusWidget":{"healthStatus":"onTrack"}`; inspect the `HealthStatus` enum |
| Parent | `"hierarchyWidget":{"parentId":"gid://gitlab/WorkItem/20"}`; null removes parent |
| Children | `"hierarchyWidget":{"childrenIds":["gid://gitlab/WorkItem/21"]}`; verify ancestry, type and operation semantics |

- For creation, use the same supported widgets in the create input, but labels use `"labelsWidget":{"labelIds":["gid://gitlab/GroupLabel/8"]}`. Discover the create input separately; update-only widgets/fields do not transfer automatically.

- The delta-file command handles supported widget modifications. A widget absent from the target schema/type blocks that change; do not invent fields or downgrade item type.
- Prefer this API flow for portability. New `glab work-items create/update` commands are experimental convenience alternatives, not a required runtime dependency.

## Response checks and recovery

```bash
jq -e '(.errors // [] | length) == 0 and .data.workItemUpdate != null and (.data.workItemUpdate.errors | type == "array" and length == 0) and .data.workItemUpdate.workItem != null' "$RUN/update-item-result.json"
jq -e '(.errors // [] | length) == 0 and .data.workItemDelete != null and (.data.workItemDelete.errors | type == "array" and length == 0)' "$RUN/delete-item-result.json"
# Rebuild read-item.json with the intended IID after create; then verify post-state:
glab api --hostname "$H" --method POST graphql --input "$RUN/read-item.json" > "$RUN/item-after.json"
```

- Apply the update-result check to close/reopen/metadata responses too. HTTP 200 with top-level errors, nonempty mutation errors, null data or missing result is not success.
- Verify exact namespace/GID/IID and requested fields through a separate read. To verify other metadata, copy `work-item-read.graphql` into `$RUN`, add the widget fields there and use the copy; do not edit the bundled file. Schema discovery identifies the actual widget type.
- On create timeout, search bounded pages in the exact namespace and compare actor/content/time. One absent result does not prove failure. Never loop over GLQL results and mutate them without explicit item-set scope.
- On update timeout, re-read and compare before/desired/current values; preserve concurrent human changes. On delete, confirm prior identity, successful mutation evidence and authorized-access continuity; null/404 alone may mean permission loss.
