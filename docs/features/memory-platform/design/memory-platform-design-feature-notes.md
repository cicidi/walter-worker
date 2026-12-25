---
feature: memory-platform
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Memory Platform — Feature Notes and Session Start (Design)

This page is a part of the [memory-platform design](memory-platform-design.md). It specifies three clauses added after that design was written: how notes are picked for a feature (DSGN-J), the `coworker memory feature-notes` command and the file it saves (DSGN-K), and what a new session receives about memory (DSGN-L). Requirements are in the [feature-notes PRD part](../prd/memory-platform-prd-feature-notes.md). Decisions are ARD-O to ARD-S in the [December 2026 decision history](../decision-history/memory-platform-decision-history-02-2026-12.md). Open questions QUES-Q onward are in the [open questions part](memory-platform-design-open-questions.md).

Everything below was read from the code at commit `aee499f`. The sources are `src/coworker/memory/inject.py`, `src/coworker/memory/cli_memory.py`, `src/coworker/cli.py`, and `src/coworker/analytics/hooks/on-session-start.sh`. The changes came in walter-worker PR #50 (`6619363`), PR #53 (`c84f3ab`), PR #54 (`ccdaab7`) and PR #55 (`36b678b`).

## Terms used on this page

| Term | Meaning |
|---|---|
| Note | One stored lesson in the vector store. The code and its messages call a lesson a note when it is shown to a session. |
| Feature | A named piece of work recorded under `~/.coworker/features/`, with a name, a description, a goal, an approach and a list of projects (parent glossary). |
| Project label | The `project` field stored with each note. Capture sets it to the name of the session's working folder (entry design, DSGN-A). |
| Search score | The number between 0 and 1 that the vector store returns with each search hit. A higher score means the note is closer to the search text. |
| SessionStart hook | The script Claude Code runs once when a session starts. Its output is added to the session's context. |
| Notes file | `~/.coworker/memory/feature-notes/<feature>.md`, the saved block of notes for one feature. |

## DSGN-J — How notes are picked for a feature

The picking rules are the same for the preview and for the saved file. They implement PRD-L.

**Search text.** The search text is the feature's name, description, goal and approach, followed by the text given with `--context`. Empty fields are left out, and runs of spaces and line breaks inside a field become one space.

**Where it searches.** For each project the feature lists, the command searches the vector store for notes whose project label equals that project's name and whose state is active. It asks for eight times the limit from each project, so 40 notes per project for the default limit of five. Notes of other projects are never searched. The search does not count as a use of the notes it finds (DSGN-S in the [data-flows part](memory-platform-design-data-flows.md)).

**Order and cut.** The hits of all projects are put together, a note found twice is kept once, and the list is sorted by search score, highest first. The command then walks down the list and keeps a note only when it passes the two filters below. It stops when it has kept as many notes as the limit. There is no minimum score (ARD-Q).

| Filter | Rule |
|---|---|
| Only what the user said | A note is kept when its type is `preference`, or when its text opens by saying what the user said. The openings recognised are English ones such as "User requires", "User prefers", "User decided", "User wants", "User confirmed", "User's" and "The user's rule", and the Chinese ones 用户要求, 用户规定, 用户指出, 用户偏好, 用户决定, 用户确认 and 用户的规则. An opening "User's repository" or "User's session" does not count. With `--all-kinds` this filter is off. |
| No repeats | A note is skipped when it repeats a note already kept. It is a repeat when the two share more than 60% of their distinct words. It is also a repeat when each holds at least two names and 60% or more of the names of the note with fewer names appear in the other. A name is a file name, a command or an ID: a run of four or more letters, digits and the characters `_ . / -` that contains a digit or one of those characters. The second rule catches one note stored once in Chinese and once in English, where no ordinary word is shared. |

**What the filter cannot know.** The opening is the note's own claim, not proof. The capture rule that a note may name the user only for what the user said in their own words dates from 2026-12-05 (DSGN-M in the [lesson-quality part](memory-platform-design-lesson-quality.md)). A note written before that date may name the user for something the assistant chose. Nothing in the store says whether a note still holds (`research/2026-12-05-memory-on-feature.md`, "Second preview").

**Failure.** A search that fails returns no hits and is only logged. So a failed search and a search that finds nothing look the same to the command. When the search fails for one project of several, the notes of the other projects are still picked; the research record lists this as accepted, not fixed.

## DSGN-K — The `feature-notes` command and the notes file

`coworker memory feature-notes FEATURE [--context TEXT] [--limit N] [--all-kinds] [--write]` shows the notes that sessions on FEATURE are given. It implements PRD-K.

**What it prints.** Without `--write` the command changes nothing on disk. It prints, in this order:

| Line | Content |
|---|---|
| `search text (N characters): …` | The search text of DSGN-J and its length |
| `projects: …` | The names of the feature's projects |
| `scores: …` | The search score of each picked note to three decimals, or `-` when none was picked |
| (empty line) | |
| The block | The picked notes in the form below |

The block starts with the line `<!-- MEMORY:<feature> START -->` and ends with `<!-- MEMORY:<feature> END -->`. Between them come the heading `## Notes from earlier sessions on <feature>`, the sentence "Written by earlier sessions and possibly outdated. Check a note before relying on it.", and one line per note. A note line is `- [<type> · <project label> · <date stored>] <text>`. The text has its line breaks removed and is cut to 160 characters, ending in `…` when it was cut. When no note was picked, the block holds the comment `<!-- no stored note matches this feature -->` instead of note lines.

**Saving.** With `--write` the command also saves the block to the notes file. The file is written to a temporary file in the same folder and then renamed over the old one, so a reader never sees half a file. The command prints `<feature>: saved N notes to <path>`. When no note was picked, the saved file is left as it is and the command says the search failed or found nothing. The saved file is therefore cleared only by deleting it.

**The off switch.** An empty file named `off` in `~/.coworker/memory/feature-notes/` turns the notes off. With `--write` and the switch present, the command prints that the notes are switched off, searches nothing, saves nothing and exits 0. Without `--write` the switch has no effect on the preview.

**Errors.** Each of these ends the command with exit status 1: no feature has the given name; the feature lists no project; the vector store cannot be set up. The last case includes a missing `DEEPSEEK_API_KEY`, although the command makes no call to DeepSeek: the key is needed only to build the mem0 client (`mem0_client.py:79-81` at `aee499f`, QUES-AC). A name that is not lower-case words joined by hyphens is rejected by the feature-name check before the lookup. Inference from the code, not run: that case ends in a Python traceback, not in a one-line message.

**Who runs it.** `coworker feature activate` and `coworker feature start` start `coworker memory feature-notes FEATURE --write` as a separate process and do not wait for it (`cli.py:1237` and `cli.py:1393` at `aee499f`). The process is started with Python's `-P` option, so the folder it starts in is not on the import path, and a file such as `types.py` in the user's project cannot replace a standard module. Its output is appended to `~/.coworker/logs/feature-notes.log`, after a dated line that names the feature. When the switch is on, or the process cannot be started, activation continues without it. Nothing else refreshes the file: there is no refresh on a timer and none from the SessionStart hook (ARD-S).

**Why a file of its own.** Every writer of `CLAUDE.local.md` reads the whole file, changes it and writes all of it back without a lock, so a background write could undo a change made in between. The notes therefore go to their own file with one writer (ARD-S).

## DSGN-L — What a new session receives about memory

A Claude Code session receives three things about memory when it starts. The first two come from the SessionStart hook, as part of the text it returns in `additionalContext`. They implement PRD-M.

| What | When it is given | Content |
|---|---|---|
| The search hint | When the file `~/.coworker/memory/audit.log` exists, which means capture has run on this machine at least once | One paragraph: notes from earlier sessions can be searched; before asking the user for background or working out again what an earlier session decided, run `coworker memory search "<question>" --project <folder> --limit 10`; if the command reports an error, say so and do not take it to mean there are no notes. `<folder>` is the name of the session's git root folder, or of its working folder outside a repository. |
| The notes picked for the feature | When the session's project folder names a feature in its `CLAUDE.local.md`, the name is lower-case words joined by hyphens, the off switch is absent, and the notes file holds at least one note line | The sentence "Notes picked from earlier sessions for <feature> (saved <date>; written by earlier sessions and possibly outdated, so check a note before relying on it):" and then up to five note lines |
| Blocks in `CLAUDE.local.md` | When an earlier `coworker memory refresh` wrote them (entry design, DSGN-E) | Claude Code loads these files itself. The hook does not write or refresh them. |

**How the hook reads the notes file.** The hook reads at most the first 4,000 characters of the file. It takes the lines that start with `- [`, cuts each to 260 characters and keeps the first five. So a file saved with `--limit 8` still gives a session five notes. The date shown is the day the file was last written. The notes are the last thing in the hook's text, so that no later sentence reads as part of the last note.

**What the hook does not do.** The hook runs no search and calls no outside service. It reads one small file. A missing or unreadable notes file adds nothing and is not an error. A feature name that is not a plain name reads no file, so a marker such as `../../secret` cannot make the hook read a file outside the notes folder.

**Where the text goes.** The hook's text becomes part of the session's context, so the notes are sent to the session's model provider with the first request (DSGN-R in the [data-flows part](memory-platform-design-data-flows.md)).

**OpenCode.** The OpenCode plugin has no step at session start that gives the hint or the notes (`.opencode/coworker-analytics/index.ts` at `aee499f`). An OpenCode session receives neither (QUES-AB).

## Limits

The file is refreshed only on activation or by hand, and a saved file has no limit on its age (QUES-X). A project label can be wrong, and then a note is missed or a foreign note is found (QUES-V). A wrong note can be removed from sessions only by deleting the notes file or by the off switch, and the next activation may pick it again (QUES-W). In embedded Qdrant mode, two activations at the same moment make the second refresh fail with a logged error; the research record lists this as accepted (`research/2026-12-05-memory-on-feature.md`, "Review of the step 3 code").

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the code at `aee499f`: DSGN-J, DSGN-K and DSGN-L for PRs #50, #53, #54 and #55 |
