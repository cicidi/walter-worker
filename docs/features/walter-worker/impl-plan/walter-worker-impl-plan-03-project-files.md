---
feature: walter-worker
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# walter-worker — Implementation Plan, part 03 (the project's two files)

This is a part of the [implementation plan](walter-worker-impl-plan.md). It builds the [design part on the project's two files](../design/walter-worker-design-project-files.md) (cicidi/walter-worker#286). Which lines each task changes is in the [list of places](../design/walter-worker-design-project-files-places.md). "Private file" and "shared file" are used as in the design.

## Global Constraints

- Every commit on `master` is a new version of the plugin (install-and-uninstall ARD-I). So after each task the program has to work for a checkout with the old files, with the new ones and with both.
- Reading the new names is merged before anything writes them or moves a file.
- A test uses a home folder of its own. No task touches the files of a real project; the owner's machine comes last, in IMPL-AD.
- Each task changes its documents and tests in the same pull request. The test plan gets its cases with the code.
- What is built for Claude Code is built for Codex too, or the design says why not.

## Acceptance Criteria

The acceptance criteria of the issue hold, and the four goals of the [PRD part](../prd/walter-worker-prd-project-files.md) are met.

## What has to wait

Three branches touch the same files and are not merged. This was read with `git diff origin/master...<branch>` on 2026-12-28.

| Branch | Shared files | Waits for it |
|---|---|---|
| `feat/272-ask-any-model` | `src/ww/cli.py`, `src/ww/settings.py`, `README.md`, `tests/python/conftest.py`, documents of walter-worker-swarm and memory-platform | IMPL-W, IMPL-Y, IMPL-Z, IMPL-AC |
| `feat/275-answer-codex` | `src/ww/tui/board.py`, `src/ww/dashboard/static/app/pages-core.js`, `README.md`, the documents on agents beside Claude Code | IMPL-W, IMPL-AC |
| `feat/285-opencode-plugin-check` | `.opencode/coworker-analytics/index.ts`, `src/ww/cli_check.py`, `tests/hooks/opencode-rules.bats` | IMPL-W, IMPL-AA |

So the code begins when all three are merged, and the list of places is made again then. IMPL-X alone shares no file of the program with them, but it needs IMPL-W. The new tests of `feat/272-ask-any-model` write `CLAUDE.md` files on purpose, to see what reaches a model; the guard test of IMPL-W has to know them.

## Execution order

IMPL-W is first and alone. IMPL-X and IMPL-AA can then run at the same time. IMPL-Y follows IMPL-X, IMPL-Z follows IMPL-Y. IMPL-AB needs IMPL-Z, IMPL-AA and the answer to QUES-K. IMPL-AC and IMPL-AD come last. After IMPL-Z the private files are done; the shared ones can wait without harm, because Claude Code goes on reading a `CLAUDE.md`.

## IMPL-W — Everything reads both names

Status: todo

The module `src/ww/project_files.py` with `private_texts` and `hidden_by`, and all readers by it (DSGN-S, "Reading"): the edit gate, the start of a session, the status line, the tracker, the lead, the dashboards, the import, the purge, and the plugin in OpenCode. The edit gate lets an edit of either private file through. Nothing is written under the new name yet.

**Depends on:** none
**Blocks:** IMPL-X, IMPL-Y, IMPL-AA

Files: the rows of the list that name IMPL-W, `src/ww/project_files.py`, a guard test in the manner of `tests/python/test_places.py`

Verify: for each reader one case with only the new file, one with only the old one and one with both; the old name alone gives the same results as before; `ww tracker resolve` gives the project's own tracker in a project that has only the new file; a tracker issue in the old file does not count for another feature.

## IMPL-X — Claude Code is given the private file

Status: todo

The two hook entries and their script (DSGN-R), and the mark of a new session (DSGN-V). The mark comes with this task and not with IMPL-W: a session that reads the new name but has no hand-over would lose the private text when its conversation is shortened. QUES-M is answered here.

**Depends on:** IMPL-W
**Blocks:** IMPL-Y

Files: `hooks/hooks.json`, `src/ww/analytics/hooks/on-private-context.sh`, `src/ww/analytics/hooks/on-session-start.sh`

Verify: with the stand-in server of DSGN-Q, a word of the new file is in the first request, in the one after `/compact`, in one that starts in a subfolder, and in that of a subagent; with the old file alone it is there once; a text of 12,000 characters arrives cut, with the note, and the message of `on-session-start.sh` arrives whole beside it; a tracked file is not handed over; a word of a file one folder above is not in the request, and its path is; Codex gets the text once; a session of each agent has its mark, also after a resume.

## IMPL-Y — Everything writes the new name

Status: todo

`private_file_for_writing` and `move_private` for one folder, with the ignoring, the copy, the record and the wait for older sessions (DSGN-S "Writing", DSGN-T, DSGN-V). The writers use them: `ww init`, starting, activating and removing a feature, the rules, the catalog block, the notes of a new worktree, the memory block and the block of past mistakes.

**Depends on:** IMPL-W, IMPL-X
**Blocks:** IMPL-Z

Files: the rows of the list that name IMPL-Y, `src/ww/project_files.py`

Verify: after `ww init`, `ww feature activate` and a change of the rules in a new project there is an `AGENTS.local.md` and no Claude file, and `git status` does not show it, in a new worktree either; every row of the first table of DSGN-T; with a running session that has no mark the old file is written, and the old edit gate of `5d5f66bd` lets that session edit; a run stopped after each step is finished by the next one and no line is missing.

## IMPL-Z — `ww upgrade` moves the private files

Status: todo

All checkouts and the folders above them, `--dry-run`, the questions, the report, `--undo`, and the line at the start of a session (DSGN-T, DSGN-V). The rewriting of old feature markers, which `ww upgrade` does today, runs first and knows both names.

**Depends on:** IMPL-Y
**Blocks:** IMPL-AB, IMPL-AC

Files: `src/ww/cli.py`, `src/ww/marker_migration.py`, `src/ww/project_files.py`, `src/ww/analytics/hooks/on-session-start.sh`

Verify: on a prepared catalog with two worktrees, a file in the folder above and one in the home folder, every file is where DSGN-T says; `--dry-run` and a second run change nothing; a repository with an older session is left and moved by the next run after that session ended; `--undo` brings the old names back with a line that was added after the move; the report names a line with `@path`.

## IMPL-AA — `ww check` names what hides `AGENTS.md`

Status: todo

The check `project files` (DSGN-W).

**Depends on:** IMPL-W
**Blocks:** IMPL-AB

Files: `src/ww/cli_check.py`, `src/ww/project_files.py`

Verify: each obstacle of DSGN-W in a prepared folder is named with its path; a project without one passes; `~/.claude/CLAUDE.md` is no finding; nothing is written.

## IMPL-AB — `ww upgrade` moves the shared file

Status: todo

DSGN-U, with the answer to QUES-K. It does not begin before that answer.

**Depends on:** IMPL-Z, IMPL-AA
**Blocks:** IMPL-AC

Files: `src/ww/cli.py`, `src/ww/project_files.py`

Verify: every row of the table of DSGN-U; with an old Claude Code, with the setting on `claude-md`, and with a Claude file above, nothing is changed and the reason is given; an uncommitted change in either file stops the move; afterwards `git diff --cached` is empty, `git commit -a` commits the rename whole, and only the checkout of the catalog has changed.

## IMPL-AC — The words, and this repository

Status: todo

Messages, templates, skills, the README and the documents of the current state use the new names (PRD-AQ). This repository loses its `CLAUDE.md`, its `AGENTS.md` names the new private file, and `ww init` no longer prints the command that makes a `CLAUDE.md`. The parts on agents beside Claude Code take over the table of DSGN-P. A row for this in the list of features is not needed: the user gets no new command.

**Depends on:** IMPL-Z, IMPL-AB
**Blocks:** IMPL-AD

Files: the rows of the list that name IMPL-AC, `tests/python/test_repo_hygiene.py`, `CHANGELOG.md`

Verify: a search finds the old names only in the module, the move, their tests, the texts about the move, and the histories; a session of Claude Code in this repository has the rules of `AGENTS.md`.

## IMPL-AD — Real sessions, then the owner's machine

Status: todo

First a real session of Claude Code and of Codex on an invented project, by hand. Then `ww upgrade --dry-run` on the owner's machine; the owner reads the list and says whether the real run follows.

**Depends on:** IMPL-AC
**Blocks:** none

Verify: the first goal of the PRD part, in both agents, also after the conversation was shortened; `ww check` has no finding for the owner's projects, or the owner knows each one.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | IMPL-W to IMPL-AD (cicidi/walter-worker#286) |
