"""Repo state-file templates.

These are the three files a repository carries so that any chatbot can pick the project up:
AGENTS.md (the working agreement), HANDOFF.md (current state) and DECISIONS.md (why things
are the way they are). The output is deterministic: no dates, no random values, so the same
project always renders the same text.

The templates contain no braces except the three placeholders, which are filled in a single
pass so a project name can never be re-expanded as a placeholder.
"""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class StateFile:
    path: str
    purpose: str
    content: str


AGENTS_MD = """\
# Working agreement for AI assistants

This repository ({repo}, project "{project}") is worked on by several AI chatbots in turn. Each has usage limits, so a session can end at any moment without warning. **The repository is the only shared memory.** Anything not written down here is lost at the next switch.

## At the start of every session

1. Read `HANDOFF.md` first. It says what was done, what is in progress and what to do next.
2. Read `DECISIONS.md`. Do not reverse a recorded decision without telling the owner why.
3. Look at the open issues and the most recent commits on `{branch}`.
4. Tell the owner in two or three sentences what you understood and what you will do next, then start.

## While you work

- Work on a branch named `ai/<short-topic>` and open a pull request into `{branch}`, unless the owner tells you to commit directly.
- Commit small and often, with messages that say what changed and why.
- Update `HANDOFF.md` after every meaningful chunk of work, not only at the end. If your session is cut off, the file must already be current.
- When you choose between real alternatives, add a short entry to `DECISIONS.md`.
- Never force-push, rewrite history or delete another assistant's notes. Correct them by adding to them.
- Never commit secrets, tokens or personal data.
- Do not say something works unless you ran it. If you could not test it, say so in `HANDOFF.md`.

## When the owner says a limit is close

Stop starting new work. Finish or safely park what is in progress, update `HANDOFF.md` so the next assistant can continue without asking the owner anything, and commit.

## If you cannot write to the repository

Say so plainly. Put the full new text of `HANDOFF.md` (and any `DECISIONS.md` entry) in your reply so the owner can commit it.

## Keep the notes short

`HANDOFF.md` should stay under about 60 lines. Link to files, issues and commits instead of copying them.
"""

HANDOFF_MD = """\
# Handoff: {project}

<!-- Keep this file short (under about 60 lines) and current. Replace every <placeholder>. Update it after each chunk of work. -->

**Last updated:** <date> by <assistant name>
**Branch:** <branch you were working on>

## Goal

<One or two sentences: what this project is and what "done" looks like right now.>

## Current state

<What works today, in a few lines. Be honest about what is broken or untested.>

## Done

- <Recent finished work, newest first, with commit or PR links.>

## In progress

- <Anything half-finished: what is done, what is left, where the unfinished work lives.>

## Next steps

1. <The very next thing to do.>
2. <Then this.>

## Open questions

- <Anything you need the owner to decide, or anything blocking you.>

## How to run and test

<Commands to install, run and test. Say which ones you actually ran.>

## Key files

- `<path>`: <what it is for>
"""

DECISIONS_MD = """\
# Decisions: {project}

Record choices between real alternatives so the next assistant does not reopen them. Newest first, one short entry each.

<!-- Entry format:

## YYYY-MM-DD: Short title
**Decision:** What was chosen.
**Why:** The main reason, in a sentence or two.
**Rejected:** The alternatives, and why not.
**Consequences:** What this makes easier or harder.
-->

## <date>: Use the repository as the shared memory between chatbots
**Decision:** Project state lives in `HANDOFF.md`, `DECISIONS.md` and the repository itself, not in any one chatbot's conversation.
**Why:** Usage limits can end a session at any time, and the next assistant has to continue without the earlier chat.
**Rejected:** Pasting long conversation summaries between chatbots, which lose detail and depend on the owner.
**Consequences:** Every assistant must keep these files current as it works.
"""

_PLACEHOLDER = re.compile(r"\{(project|repo|branch)\}")


def _one_line(value: str) -> str:
    """Collapse all whitespace, so a value can never add lines or markdown blocks."""
    return " ".join(value.split())


def render_state_files(*, project_name: str, repo: str, default_branch: str) -> list[StateFile]:
    values = {
        "project": _one_line(project_name),
        "repo": _one_line(repo),
        "branch": _one_line(default_branch),
    }

    def fill(template: str) -> str:
        return _PLACEHOLDER.sub(lambda m: values[m.group(1)], template)

    return [
        StateFile(
            path="AGENTS.md",
            purpose="Rules every chatbot follows: read the handoff first, keep it current.",
            content=fill(AGENTS_MD),
        ),
        StateFile(
            path="HANDOFF.md",
            purpose="Current state: what is done, in progress and next. Updated constantly.",
            content=fill(HANDOFF_MD),
        ),
        StateFile(
            path="DECISIONS.md",
            purpose="Why choices were made, so the next chatbot does not reopen them.",
            content=fill(DECISIONS_MD),
        ),
    ]