---
feature: walter-worker
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2027-01-01
---

# walter-worker — Implementation Plan, part 03 (the project's two files)

This is a part of the [implementation plan](walter-worker-impl-plan.md). It builds the [design part on the project's two files](../design/walter-worker-design-project-files.md) (cicidi/walter-worker#286). Which lines each task changes is in the [list of places](../design/walter-worker-design-project-files-places.md). "Private file" and "shared file" are used as in the design.

## Global Constraints

- Every commit on `master` is a new version of the plugin (install-and-uninstall ARD-I). So after each task the program has to work for a checkout with the old files, with the new ones and with both.
- Reading the new names is merged before anything writes them, and everything that tells about a hidden file before anything is moved.
- Only `ww upgrade` moves a file or makes a commit in a project. No task runs it on a real project before IMPL-AD.
- A test uses a home folder of its own.
- Each task changes its documents and tests in the same pull request. Its cases stand in the [test plan](../test-plan/walter-worker-test-plan-project-files.md) already; the tests are written before the code and the results come with it.
- What is built for Claude Code is built for Codex too, or the design says why not.

## Acceptance Criteria

The acceptance criteria of the issue hold, with three changes: R5 (the files above are handed over too), R9 (a company project keeps its `CLAUDE.md`) and R10 (the change of a shared file is a commit on a local branch). The goals of the [PRD part](../prd/walter-worker-prd-project-files.md) are met.

## What has to wait

Two branches touch the same files and are not merged. This was read with `git diff origin/master...<branch>` on 2026-12-28, when `master` was at `90652b2f`; `02bca9b0` changed none of these files.

| Branch | Shared files | Waits for it |
|---|---|---|
| `feat/272-ask-any-model` | `src/ww/cli.py`, `src/ww/settings.py`, `README.md`, `tests/python/conftest.py`, documents of walter-worker-swarm and memory-platform | IMPL-W, IMPL-Y, IMPL-Z, IMPL-AB, IMPL-AC |
| `feat/275-answer-codex` | `src/ww/tui/board.py`, `src/ww/dashboard/static/app/pages-core.js`, `README.md`, the documents on agents beside Claude Code | IMPL-W, IMPL-AC |

So the code begins when both are merged, and the list of places is made again then. The check of OpenCode's plugin (cicidi/walter-worker#285) is merged. The new tests of `feat/272-ask-any-model` write `CLAUDE.md` files on purpose, to see what reaches a model; the guard test of IMPL-W has to know them.

The owner has answered QUES-N and QUES-O, so no task waits for an answer.

## Execution order

IMPL-W is first and alone, IMPL-X follows. Then IMPL-AF asks a real model whether the hand-over is good enough. IMPL-Z waits for its answer, and with it everything that gives a private file the new name; IMPL-Y and IMPL-AA do not wait. IMPL-Z needs both, and IMPL-AB comes after IMPL-Z. IMPL-AG gives every agent both files of a company project; it is the task that makes an `AGENTS.md` there, so none is made before Codex and OpenCode get the `CLAUDE.md` beside it. IMPL-AH follows the owner's decision of 2027-01-01 (ARD-AL) and changes what IMPL-W, IMPL-X, IMPL-Y, IMPL-Z, IMPL-AA, IMPL-AB and IMPL-AG built; it comes before IMPL-AC. IMPL-AC changes the words, IMPL-AD goes to the owner's machine, and IMPL-AE takes the `CLAUDE.md` out of this repository at the very end. Up to IMPL-Y nothing that a person wrote has been moved anywhere.

## IMPL-W — Everything reads both names

Status: done 2026-12-28 (16a8b1f3)

The module `src/ww/project_files.py` with `private_texts` and `hidden_by`, and all readers by it (DSGN-S, "Reading"): the edit gate, the start of a session, the status line, the tracker, the lead, the dashboards, the import, the purge, and the plugin in OpenCode. The edit gate lets an edit of either private file through. Nothing is written under the new name yet.

**Depends on:** none
**Blocks:** IMPL-X, IMPL-Y, IMPL-AA

Files: the rows of the list that name IMPL-W, `src/ww/project_files.py`, a guard test in the manner of `tests/python/test_places.py`

Verify: for each reader one case with only the new file, one with only the old one and one with both; the old name alone gives the same results as before; `ww tracker resolve` gives the project's own tracker in a project that has only the new file; a tracker issue in the old file does not count for another feature.

## IMPL-X — The private files are handed over, and a failure is seen

Status: done 2026-12-28 (16a8b1f3, 2aaa7924)

The script with its two texts, the entries for the start of a session and of a helper, the mark, which `on-session-start.sh` leaves in Codex, the line in the status line, and the one refusal of the edit gate with its record of what was told (DSGN-R, DSGN-W). The mark comes with this task and not with IMPL-W: a session that reads the new name but has no hand-over would lose the private text when its conversation is shortened.

**Depends on:** IMPL-W
**Blocks:** IMPL-Y, IMPL-AA, IMPL-AF

Files: `hooks/hooks.json`, `src/ww/analytics/hooks/on-private-context.sh`, `src/ww/analytics/hooks/on-session-start.sh`, `src/ww/analytics/hooks/feature_gate.py`, `src/ww/analytics/draw_status.py`

Verify: with the stand-in server of DSGN-Q and the hooks from the installed plugin,

- a word of the checkout's file and one of a file above are each in the request once: at the start, after `/compact`, in a session that starts in a subfolder, in one in a worktree inside the checkout, in a subagent, and in a teammate of both kinds, there also after five messages.
- With the old file alone a word is there once. A tracked file is not handed over. A text of 12,000 characters arrives cut, with the note, and the message of `on-session-start.sh` arrives whole beside it. Two runs in the same state give the same bytes.
- In Codex: the text once, also after it shortened its conversation. The hooks the user approved before, the edit gate among them, still run without a new approval; if they do not, the new entries go into a file of their own. A helper has the text after the approval.
- With a script that fails, the first edit is refused once and the second goes through, and a second session in the same state is not refused; with the plugin off, the status line says it.
- A session of Codex whose new entries are not approved, and one of OpenCode, are never refused for a missing mark.

## IMPL-AF — A real model follows the handed-over rules

Status: todo

Real sessions with a login, of Claude Code and of Codex, on an invented project, by hand (TST-BC, TST-BD). The question is whether a rule is followed, not only repeated. A rule that a model would not follow by itself stands once in `CLAUDE.local.md` and once in `AGENTS.local.md`, with ten sessions for each. If the second is followed less often, the work stops here and the owner decides (DSGN-Q). It comes now and not at the end, because every commit on `master` is a version that other users get, and from IMPL-Z on such a version can move their files.

**Depends on:** IMPL-X
**Blocks:** IMPL-Z

Verify: TST-BC and TST-BD pass, and both numbers of TST-BD stand in its result.

## IMPL-Y — One way to write private files

Status: done 2026-12-28 (8ce9380b, 2aaa7924)

`private_file_for_writing` with the ignoring (DSGN-S "Writing", DSGN-T "Ignoring"). The writers use it: `ww init`, starting, activating and removing a feature, the rules, the catalog block, the notes of a new worktree, the memory block and the block of past mistakes. A new file keeps the old name until the machine is moved (ARD-AK); IMPL-Z makes the switch. So this task gives no file the new name, and it does not have to wait for IMPL-AF any more.

**Depends on:** IMPL-W, IMPL-X
**Blocks:** IMPL-Z

Files: the rows of the list that name IMPL-Y, `src/ww/project_files.py`

Verify: after `ww init`, `ww feature activate` and a change of the rules in a new project there is one private file, and `git status` does not show it, in a new worktree either; with an old file there, the same commands change that file and make no second one; with a tracked `AGENTS.local.md`, or a link to a file that git tracks, nothing is written and the message says why.

## IMPL-Z — `ww upgrade` moves the private files

Status: built 2027-01-01 (21f30a2c, fc81d57e), TST-BN to TST-BY pass. Not merged before IMPL-AF has its answer.

`move_private`, all checkouts with their subfolders and the folders above them, the look at older sessions and programs, `--dry-run`, the report, the line at the start of a session, and what the uninstaller says (DSGN-T, DSGN-V). The rewriting of old feature markers, which `ww upgrade` does today, runs first and knows both names.

**Depends on:** IMPL-Y, IMPL-AA, IMPL-AF
**Blocks:** IMPL-AB, IMPL-AC

Files: `src/ww/cli.py`, `src/ww/marker_migration.py`, `src/ww/project_files.py`, `src/ww/analytics/hooks/on-session-start.sh`, the uninstaller

Verify: on a prepared catalog with two worktrees, a file in the folder above, one in a subfolder and one in the home folder, every file is where DSGN-T says; every row of its table; a file above that lies in another repository does not show in that one's `git status`; `--dry-run` and a second run change nothing; a run stopped after each step is finished by the next one and no line is missing; one older session, one old plugin of each agent one old checkout of OpenCode, and a hand-over that is switched off in Claude Code each stop the whole run and are named; a session of Codex without a folder and one of OpenCode do not; `ww restore project-files` brings the old bytes back; the copies can be read by the user only.

## IMPL-AA — Nothing is hidden in silence

Status: done 2026-12-28 (16a8b1f3, 2aaa7924)

The notice at the start of a session, the two refusals of the edit gate, the record of what was told, and the check `project files` (DSGN-W). It uses the same record as IMPL-X.

**Depends on:** IMPL-W, IMPL-X
**Blocks:** IMPL-Z, IMPL-AB

Files: `src/ww/analytics/hooks/on-session-start.sh`, `src/ww/analytics/hooks/feature_gate.py`, `src/ww/cli_check.py`, `src/ww/project_files.py`

Verify: each obstacle of DSGN-W in a prepared folder is named with its path, in all three places where it can be; the first edit is refused once and the second goes through; the next session is neither told nor refused, until another file hides `AGENTS.md`; with the setting `claude-md-and-agents-md` nothing is told; making a `CLAUDE.md` is refused in a project with only an `AGENTS.md`, and allowed with the line `@AGENTS.md`; a `CLAUDE.md` with that line gives no notice anywhere; `~/.claude/CLAUDE.md` is no finding; nothing is written.

## IMPL-AB — The shared file, by the kind of the project

Status: built 2027-01-01 (0720d698), TST-BZ to TST-CF pass. The code is in `src/ww/shared_file.py`, which `ww upgrade` calls after the move of the private files. IMPL-AH takes out the lines in a company's `CLAUDE.md` (ARD-AL).

The field `kind` in the catalog, the question and `ww project edit --kind`, and the commit on a local branch (DSGN-U). The checks that need the kind join IMPL-AA's.

**Depends on:** IMPL-Z, IMPL-AA
**Blocks:** IMPL-AC, IMPL-AG

Files: `src/ww/models.py`, `src/ww/cli.py`, `src/ww/cli_check.py`, `src/ww/project_files.py`

Verify:

- No kind, a kind that is neither of the two, `--yes`, and a run without a terminal: no branch, and the project is named.
- Personal: every row of the table of DSGN-U, and each obstacle stops it, among them an old private file in another worktree and in the folder of the worktrees.
- Company: the commit only adds the lines, a second run adds none, the text of `CLAUDE.md` before them is the same byte for byte, and `.gitignore` is untouched. An `AGENTS.md` that git tracks gets its sentence in the same commit; an untracked one is in no commit.
- Both: a default branch that cannot be told gives no commit and the project is named; the user's checkout, with unfinished work on another branch, is the same before and after; the branch has no upstream; nothing is pushed; a commit hook that refuses leaves neither a branch nor a worktree.

## IMPL-AG — A company project: every agent has both files

Status: built 2027-01-01 (75cd9330, 182813da, 884ad6fd), TST-CG and TST-CK to TST-CN pass, the bench with Claude Code 2.1.349, Codex 0.180.0 and OpenCode 1.19.5. The third pair of entries in `hooks/hooks.json` came with IMPL-Z and is unchanged; the text is made in `src/ww/analytics/hooks/private_context.py`, the user's own `AGENTS.md` in `src/ww/shared_file.py`.

The user's own `AGENTS.md`, the third text of the hand-over, the entry in OpenCode's list, and the copy against `git pull` (PRD-AS, DSGN-U). First the hand-over and the plugin, then the making of the file. The third text is one more pair of hook entries, which the user approves once in Codex.

**Depends on:** IMPL-AB
**Blocks:** IMPL-AH

Files: `src/ww/project_files.py`, `src/ww/features/worktree.py`, `src/ww/analytics/hooks/on-private-context.sh`, `src/ww/analytics/hooks/on-session-start.sh`, `hooks/hooks.json`, `.opencode/coworker-analytics/index.ts`, `src/ww/cli_check.py`

Verify:

- On the bench, in Claude Code, Codex and OpenCode, at the top, in a subfolder and in a helper, with the lines in `CLAUDE.md` and without them: a word of each file is in the request once. A helper of OpenCode is tried here for the first time.
- The file that `ww upgrade` makes holds the sentence alone, `git status` does not show it, and it is in no commit. A second run changes nothing.
- After a `git pull` that brings the team's `AGENTS.md`, the user's text is in the copy and the user is told once.

## IMPL-AH — `AGENTS.md` is the user's file for every project

Status: built 2027-01-01 (3127bbc7), TST-CO to TST-CY pass, the bench's company cases with Claude Code 2.1.349 and Codex 0.180.0. Not merged before IMPL-AF has its answer, as IMPL-Z.

The owner's decision of 2027-01-01 ([ARD-AL](../decision-history/walter-worker-decision-history-02-project-files.md#ard-al)) with the readings written down there (PRD-AT; design DSGN-P, DSGN-R to DSGN-W). It changes these tasks:

- IMPL-W, the readers: the user's own `AGENTS.md`, which git does not track, is a private file between `AGENTS.local.md` and `CLAUDE.local.md`. The edit gate lets an edit of it through; OpenCode's plugin watches it.
- IMPL-X, the hand-over: that file comes once, where the agent does not read it itself, and not beside the third text; below the start folder only when something hides `AGENTS.md`.
- IMPL-Y, the writers: after the switch a new private file is `AGENTS.local.md` where git has an `AGENTS.md`, else the user's own `AGENTS.md`, ignored at its place first.
- IMPL-Z, the move: where git has no `AGENTS.md` the text is appended to the user's own `AGENTS.md`; where the kind decides and is not answered the file stays. The kind is asked before the move.
- IMPL-AB and IMPL-AG: a company's `CLAUDE.md` gets no lines and no commit; a tracked `AGENTS.md` gets the sentence that names `CLAUDE.md` and `AGENTS.local.md`, and a personal project's the one that names `AGENTS.local.md`, where a checkout has that file.
- IMPL-AA, `ww check`: the finding about a company's `CLAUDE.md` without the two lines goes.

**Depends on:** IMPL-AG
**Blocks:** IMPL-AC

Files: `src/ww/project_files.py`, `src/ww/move_files.py`, `src/ww/shared_file.py`, `src/ww/analytics/hooks/private_context.py`, `src/ww/analytics/hooks/feature_gate.py`, `src/ww/analytics/hooks/on-pre-tool.sh`, `src/ww/cli_check.py`, `src/ww/features/worktree.py`, `.opencode/coworker-analytics/index.ts`

Verify: TST-CO to TST-CY pass, and TST-BN, TST-BO, TST-BQ, TST-BR, TST-CC, TST-CL and the cases of `ww check` pass as changed; on the bench the cases of Claude Code and Codex for a company project.

## IMPL-AC — The words

Status: todo

Messages, templates, skills, the README and the documents of the current state use the new names (PRD-AQ), and `ww init` no longer prints the command that makes a `CLAUDE.md`. The parts on agents beside Claude Code take over the table of DSGN-P. The release notes say what changes for a user, and what a colleague notices.

**Depends on:** IMPL-Z, IMPL-AB, IMPL-AG, IMPL-AH
**Blocks:** IMPL-AD

Files: the rows of the list that name IMPL-AC, `CHANGELOG.md`

Verify: a search finds the old names only in the module, the move, company projects, their tests, the texts about them, this repository's own shared files (IMPL-AE), and the histories.

## IMPL-AD — Real sessions, then the owner's machine

Status: todo

First the real sessions of IMPL-AF once more, with the finished program. Then `ww upgrade --dry-run` on the owner's machine. The owner reads the list, says the kind of each project and whether the real run follows.

**Depends on:** IMPL-AC
**Blocks:** IMPL-AE

Verify: the first goal of the PRD part, in both agents, also after the conversation was shortened and in a teammate; `ww check` has no finding for the owner's projects, or the owner knows each one.

## IMPL-AE — This repository's own `CLAUDE.md`

Status: todo

Last of all. The repository has many worktrees with an old private file each and one in the folder above them, so its rules would be hidden in all of them if this came earlier. It goes the way of every personal project: the branch that `ww upgrade` makes, then a pull request. `AGENTS.md` names the new private file, `.gitignore` gets it, and the test that asks for a `CLAUDE.md` changes.

**Depends on:** IMPL-AD
**Blocks:** none

Files: `CLAUDE.md`, `AGENTS.md`, `.gitignore`, `tests/python/test_repo_hygiene.py`

Verify: before the merge, `ww check` names no old private file in any checkout of the repository or above one; afterwards a session of Claude Code in the main checkout and one in a worktree have the rules of `AGENTS.md`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | IMPL-W to IMPL-AD (cicidi/walter-worker#286) |
| 0.2.0 | 2026-12-28 | After a review: one mover (IMPL-Y, IMPL-Z), notices before moves (IMPL-X, IMPL-AA), the kind of a project (IMPL-AB), this repository last (IMPL-AE); cicidi/walter-worker#285 is merged |
| 0.3.0 | 2026-12-28 | IMPL-AF: a real model is asked before a version with the new name; the test plan is there; IMPL-X, IMPL-Z, IMPL-AA and IMPL-AB follow design 0.3.0 |
| 0.4.0 | 2026-12-28 | IMPL-AG; nothing waits for the owner's answers any more (QUES-N, QUES-O); IMPL-AB without the start message |
| 0.5.0 | 2026-12-28 | IMPL-W, IMPL-X, IMPL-AA and IMPL-Y are built; IMPL-Y waits for IMPL-AF |
| 0.6.0 | 2026-12-28 | After the review of `c09731f0`: IMPL-Y gives no file the new name, so IMPL-Z and not IMPL-Y waits for IMPL-AF |
| 0.7.0 | 2027-01-01 | IMPL-Z is built |
| 0.8.0 | 2027-01-01 | IMPL-AB is built |
| 0.9.0 | 2027-01-01 | IMPL-AG is built |
| 0.10.0 | 2027-01-01 | IMPL-AH for the owner's decision ARD-AL; IMPL-AC waits for it |
| 0.11.0 | 2027-01-01 | IMPL-AH built (3127bbc7) |
