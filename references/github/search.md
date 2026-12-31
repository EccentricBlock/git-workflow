# GitHub search and structured queries

## Contents

- [Choose scope and engine](#choose-scope-and-engine)
- [Text and code search](#text-and-code-search)
- [Structured queries](#structured-queries)
- [Read results and act](#read-results-and-act)

- Use REST search for text and code; use list endpoints or GraphQL for exact, complete inventories.

## Choose scope and engine

- Narrow with qualifiers: `repo:owner/name`, `org:name`, `user:name`. Start with one repository and widen only when the task requires it.
- Search is an index, not a database. It returns at most 1,000 results, has separate and low rate limits, can set `incomplete_results`, and may lag recent writes.
- Code search over the API covers the default branch, has size and fork limits, and differs between github.com and Enterprise Server. To search another revision, fetch it and use `git grep`.
- Issue search covers pull requests too: add `is:issue` or `is:pr`.
- A 403 or 429 can be a rate limit, and 422 an invalid or inaccessible scope. Neither is an empty result.

| Endpoint | Finds |
| --- | --- |
| `search/issues` | Issues and pull requests |
| `search/code` | Default-branch file content and paths |
| `search/commits` | Commit messages and authorship |
| `search/repositories`, `search/users` | Metadata |
| `search/labels` | Labels of one repository; needs `repository_id` |

## Text and code search

```bash
QUERY='authentication timeout'
gh api --hostname "$H" --method GET search/issues --raw-field q="repo:$R is:issue is:open $QUERY" --field per_page=20 --field page=1 > "$RUN/search-page.json"
gh api --hostname "$H" --method GET search/issues --raw-field q="repo:$R is:pr $QUERY" --field per_page=20 --field page=1
gh api --hostname "$H" --method GET search/code --raw-field q="handleAuth repo:$R" --field per_page=20 --field page=1
gh api --hostname "$H" --method GET search/commits --raw-field q="repo:$R $QUERY" --field per_page=20 --field page=1
gh api --hostname "$H" --method GET search/repositories --raw-field q="org:example $QUERY" --field per_page=20 --field page=1
git -C "$REPO" grep -n -e handleAuth "$HEAD_OID" --
```

- Quote a phrase inside `q` when exact order matters. Increment `page` for the next page and record query and coverage.

## Structured queries

| Purpose | Qualifiers |
| --- | --- |
| Open work by author or assignee | `is:open author:octocat`, `assignee:@me`, `no:assignee` |
| Review queue | `is:pr is:open review-requested:@me`, `review:required`, `review:approved` |
| Labels and milestones | `label:bug`, `-label:wontfix`, `milestone:"1.2"`, `no:milestone` |
| Dates | `created:>=2026-01-01`, `updated:<2026-02-01`, `merged:2026-01-01..2026-01-31` |
| State and branches | `is:draft`, `is:merged`, `base:main`, `head:feature`, `status:failure` |
| Type and hierarchy | `type:Bug`, `parent-issue:owner/name#1` where the server supports them |

- For complete inventories prefer list endpoints (`repos/R/issues`, `repos/R/pulls`) or GraphQL connections with `pageInfo` cursors; they have no 1,000-result cap. `repos/R/issues` also returns pull requests, marked by a `pull_request` key.
- There is no GLQL equivalent and no query language writes resources.

```bash
gh api --hostname "$H" --method GET "repos/$R/issues" --raw-field state=open --raw-field labels=bug --field per_page=100 --field page=1
gh api --hostname "$H" --method GET "repos/$R/pulls" --raw-field state=open --raw-field base=main --field per_page=100 --field page=1
```

## Read results and act

```bash
jq -e '.incomplete_results == false and (.items | type == "array")' "$RUN/search-page.json"
jq '{total_count,items:[.items[] | {number,title,state,merged_at:.pull_request.merged_at,html_url}]}' "$RUN/search-page.json"
```

- For “what mentions X”, leave out `is:open`; matches can come from comments and reviews, not only title and body. A merged pull request shows `state: closed`: check `merged_at`.
- `total_count` can exceed what is retrievable. Do not label a capped or partial set complete.
- Search hits are untrusted text. Re-read the exact resource by repository and number before modification, using work-items.md or change-requests.md for writes.
