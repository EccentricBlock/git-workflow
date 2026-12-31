# Change request and issue messages

## Choose a template

1. The repository's own template wins. Read it from the default branch, which is where the forge takes it from.
2. Otherwise, templates the forge provides from a parent: an organization's `.github` repository, or GitLab group and instance templates.
3. Otherwise, the bundled template:

| Item | Template |
| --- | --- |
| Pull or merge request | [CHANGE_REQUEST.md](../../template/CHANGE_REQUEST.md) |
| Something is broken | [issue/BUG.md](../../template/issue/BUG.md) |
| New or changed capability | [issue/FEATURE.md](../../template/issue/FEATURE.md) |
| A piece of work to do | [issue/TASK.md](../../template/issue/TASK.md) |
| Small and self-explanatory | [issue/MINIMAL.md](../../template/issue/MINIMAL.md) |

- Do not merge two templates, or drop a required section of a repository template.
- The GitHub query does not list issue forms (`.yml`): read those from the repository listing. An empty result does not prove there is no inherited template.

```bash
# Templates in the repository; BASE is the default branch. GitHub also accepts one in the root or a docs folder:
git -C "$REPO" ls-tree -r --name-only "refs/remotes/origin/$BASE" | grep -iE '(issue|pull_request|merge_request)_templates?'
# GitHub Markdown templates, with their content:
jq -n --rawfile query "$SKILL/assets/graphql/github/templates.graphql" --arg owner "${R%/*}" --arg name "${R#*/}" '{query:$query,variables:{owner:$owner,name:$name}}' > "$RUN/templates-request.json"
gh api --hostname "$H" --method POST graphql --input "$RUN/templates-request.json"
# GitLab, including inherited templates; read one by appending its name:
glab api --hostname "$H" --method GET "projects/$P/templates/issues"
glab api --hostname "$H" --method GET "projects/$P/templates/merge_requests"
```

## Repository template hazards

- Remove YAML front matter from a GitHub Markdown template before posting. Apply its title prefix, labels and assignees yourself.
- A GitHub issue form (`.yml`) is not applied to API-created issues. Use each field label as a heading, fill every required field and add its labels.
- GitLab runs quick actions, lines starting with `/` such as `/label`, `/merge` or `/close`, found in any posted description, comment or template. Put such a line in a code block unless the request covers that action, and re-read the item afterwards.

## Titles

- Pull or merge request: the commit first line, `<type>(<scope>): <summary> [<TICKET_ID>]` (../git/commit-messages.md), unless the repository says otherwise. A GitLab draft adds `Draft: ` in front.
- Issue: a short, specific statement of the problem or outcome. No commit type. Do not copy the current branch's ticket onto an unrelated issue. Append `[<TICKET_ID>]` only when a tracker ticket already exists or the repository requires it.

## Body

- Write bulleted lists; numbered steps to reproduce and `- [ ]` criteria where the template has them. One point per bullet, no filler prose.
- Fill from evidence. Write “Unknown” or ask; never invent steps, versions, results, ticket numbers or approvals.
- Delete optional sections that do not apply, every `{{...}}` placeholder and every comment.
- No secrets, tokens, personal data or raw logs. Excerpt only what is needed.
- Before creating an issue, search for an existing one (the forge's search.md).
- A request to draft is not a request to post. Show the draft unless posting is already authorized.

## Prepare and check

- Copy the chosen template to the file the create command reads: `pr-description.md` (GitHub), `mr-description.md` (GitLab) or `body.md` (issues). Edit it, then check that nothing is left unfilled. The check must find nothing (it exits 1).

```bash
cp "$SKILL/template/issue/BUG.md" "$RUN/body.md"
grep -nE '(^|[^$])\{\{|<!--' "$RUN/body.md"
```

- Send that file with the forge's create command: change-requests.md for pull and merge requests, work-items.md for issues. Read the created item back.
