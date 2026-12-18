# v1: Cross-Platform AI Project Continuity

## What v1 is

A button that turns a GitHub repo into a handoff prompt for the next chatbot.

1. Register a project (a GitHub repo) and an ordered chain of chatbot accounts.
2. The repo carries three state files that chatbots keep updated: `AGENTS.md`, `HANDOFF.md`, `DECISIONS.md`.
3. When a chatbot hits its limit, click **Switch to next**. The tool reads the state files, recent commits and open issues, builds a short handoff prompt, copies it, and opens the next chatbot.
4. Paste it in. The next chatbot continues from the repo.

The user triggers every switch. No limit detection, no auto-paste, no reading of chats in v1.

## Principles

- The repo is the source of truth. The prompt is a pointer to it, not a dump of it.
- One stage per PR. Each PR is small, reviewable and leaves `main` working.
- Reuse what exists: SQLite schema, router pattern, `TrustedHostMiddleware`, origin guard, static pages.
- Nothing is merged without its tests.

## Stages

| PR | Stage | Status |
|----|-------|--------|
| 1 | Spec and build plan (this file) | done |
| 2 | Schema: Gemini provider, `projects`, `project_accounts` | done |
| 3 | Projects API | done |
| 4 | GitHub read client | in review |
| 5 | Repo state templates | in review (stacked on PR 4) |
| 6 | Handoff generator | todo |
| 7 | Projects page and Switch to next | todo |
| 8 | Docs and privacy update | todo |

### PR 1: Spec and build plan
This document.

### PR 2: Schema
- Rebuild `platform_accounts` and `tab_presence` to allow provider `gemini` (SQLite cannot alter a CHECK constraint, so this is a table rebuild with data copied across).
- Add `projects` (id, name, github_owner, github_repo, default_branch, created_at, updated_at). The repo is unique, ignoring case.
- Add `project_accounts` (project_id, account_id, position), unique per project and account.
- The accounts API accepts `gemini` and returns a clear conflict message for duplicates.
- Not in this PR: the tabs API and the extension still only report ChatGPT and Claude.

### PR 3: Projects API
- `/api/projects`: create, list, get, update (name and default branch only; the repo is fixed) and delete.
- `PUT /api/projects/{id}/accounts` replaces the whole ordered chain, so attach, reorder and detach are one atomic call. Unknown or duplicate account IDs are rejected and the old chain is kept.
- Validates GitHub owner, repo and branch names. A repo can be registered once, ignoring case.
- Adds Gemini to the accounts page. Fixes the PR 2 test that expected Gemini to be rejected.

### PR 4: GitHub read client
- `services/github.py`: read-only client (GET only) for the repo, one file, commits (by branch and date, or since a given commit), open issues (pull requests excluded) and branches.
- Token from the optional `GITHUB_TOKEN` env var only. Never stored in SQLite, kept out of settings `repr`, never put in an error message. Public repos work without it at a lower rate limit.
- Failures become a `GitHubError` with a clear message: bad token 502, missing repo or file 404 (`GitHubNotFound`), rate limit 429 with the reset time, no permission 502, GitHub down 502, timeout 504. `main.py` turns them into JSON responses.
- `GET /api/projects/{id}/github/status` checks the token against a project's repo, so you can confirm setup by hand before the handoff work depends on it.
- `httpx` moves from dev-only to a runtime dependency.
- Tests use a mocked HTTP layer. No network.

### PR 5: Repo state templates
- `services/templates.py` renders `AGENTS.md`, `HANDOFF.md` and `DECISIONS.md` for a project (name, repo, default branch filled in). Output is deterministic, and a project name can never add lines or headings.
- `GET /api/projects/{id}/templates` returns the three files for the owner to commit. Read-only: nothing is written to GitHub in v1.
- `AGENTS.md` tells any chatbot to read `HANDOFF.md` first and update it after every meaningful chunk of work, to work on `ai/<topic>` branches, never force-push, never claim untested work, and to put the handoff text in its reply if it cannot write to the repo.
- Stacked on PR 4 because both edit `main.py`. Merge PR 4 first.

### PR 6: Handoff generator
- `POST /api/projects/{id}/handoff?target=<provider>`.
- Reads the state files, commits since the last handoff, open issues and branches through the PR 4 client.
- Returns a short prompt with a per-provider wrapper. Falls back to a clear message if the state files are missing.
- Done when: tests cover missing files, empty repo, and each provider wrapper.

### PR 7: Projects page and Switch to next
- New static page next to `/accounts`: project list, ordered chain, **Switch to next**.
- Switch calls the handoff endpoint, copies the prompt, and opens the next provider's site.
- Done when: the flow works by hand on a scratch repo (see gate below).

### PR 8: Docs and privacy
- Update the README: the backend now makes outbound GitHub calls and uses a token, so "local only" needs rewording.
- Add a manual testing guide for the switch flow.

## Gate before PR 6

On a scratch repo, check what ChatGPT, Claude and Gemini can each actually read and write through their own GitHub integrations. If one is read-only, it can only be a reader, not a full worker. The templates already tell a chatbot that cannot write to put the handoff text in its reply, but PRs 6 and 7 should then wrap the prompt differently for that provider.

## After v1 (not in scope)

1. Autofill: the extension fills the chat box and leaves sending to the user.
2. Auto-send once per-provider adapters are stable.
3. Limit detection.

Each of these needs permissions to write into chat pages and a README update. Check each provider's terms before building.