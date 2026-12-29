---
feature: walter-worker
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# walter-worker — PRD: the project's two files

This is a part of the [parent PRD](walter-worker-prd.md). It says in which files a project keeps its rules and its private context, how each agent gets them, and how the files of today move there. How it works is in the [design part](../design/walter-worker-design-project-files.md).

## Overview

A project tells an agent two things. The shared rules are for everybody and stand in the repository. The private context is one person's: the active feature, the tracker issue, that person's notes and standing rules. It is never in the repository.

Today both have names of one agent, Claude Code: `CLAUDE.md` and `CLAUDE.local.md`. The owner works with Claude Code, Codex and OpenCode, and any of them can run the main session, so the names shall belong to none of them ([cicidi/walter-worker#286](https://github.com/cicidi/walter-worker/issues/286)). The shared rules move to `AGENTS.md` and the private context to `AGENTS.local.md`. No `CLAUDE.md` and no `CLAUDE.local.md` stays, and the files are moved by walter-worker ([ARD-V](../decision-history/walter-worker-decision-history-02-project-files.md#ard-v)).

Three words are used below. A *checkout* is a folder with the files of a repository; `git worktree` gives one repository several. The *catalog* is walter-worker's list of the user's projects, with one checkout for each. An *older session* is a session of Claude Code or Codex that still runs the hooks of a walter-worker from before this change; hooks are the scripts an agent starts at fixed moments.

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| One pair of files for every agent | In a real session of Claude Code and of Codex the model repeats a sentence that stands only in `AGENTS.md` and one that stands only in `AGENTS.local.md` |
| Nothing that a person wrote is lost | After the move, and after a move that was stopped at any step, every line of the old files is in the new file, the old file or both |
| Private text stays private | In no repository does `git status` show `AGENTS.local.md` |
| Work goes on during the change | A session that ran before the update can still edit files until it ends |

## User Stories

- As somebody who uses several agents, I want one place for the rules and one for my notes, so that it does not matter which agent I start.
- As somebody with many checkouts, I want one command that moves everything and tells me what it did, so that I need not go through the folders.
- As a member of a team, I want to see a change of our shared file before it is committed, so that I can talk to the others first.

## Functional Requirements

R1 to R13 are the requirements of the issue.

| ID | Requirement |
|---|---|
| **PRD-AE** | walter-worker keeps a checkout's private context in `AGENTS.local.md` and writes no `CLAUDE.md` and no `CLAUDE.local.md` (R1). One exception ends by itself: while an older session runs in a repository, the old private file is still written there, because that session reads no other (PRD-AN) (design DSGN-S). |
| **PRD-AF** | Every part that reads the private context reads the new file first. What the new one does not say is read from an old one that is still there (R2, R3). The user is told in one line to run `ww upgrade` (design DSGN-S, DSGN-V). |
| **PRD-AG** | A session of Claude Code is given the text of `AGENTS.local.md` when it starts, is resumed or cleared, and after its conversation was shortened. A subagent, a helper that a session starts, gets it too. Codex and OpenCode get it as today (R4) (design DSGN-R). |
| **PRD-AH** | A session is given only the file of its own checkout. A private file in a folder above is named with its path and not handed over (R5; QUES-L) (design DSGN-R). |
| **PRD-AI** | A text longer than the agent accepts is cut, and the session is told where the rest is (R6) (design DSGN-R). |
| **PRD-AJ** | Each agent reads `AGENTS.md` by itself. `ww check` names everything that keeps Claude Code from reading it (R7) (design DSGN-W). |
| **PRD-AK** | `ww upgrade` moves the private file, word for word, in every checkout of every catalog project and in the folders above them (R8) (design DSGN-T). |
| **PRD-AL** | `ww upgrade` moves the shared file in the checkout that the catalog names. It leaves the change uncommitted for the owner of the repository to see, and it moves nothing when Claude Code would then have no rules (R9; QUES-K) (design DSGN-U). |
| **PRD-AM** | Git ignores `AGENTS.local.md` before anything private is written under that name. When git tracks a file of that name, nothing is written to it and the user is told (R12) (design DSGN-T). |
| **PRD-AN** | An older session keeps its private context and may go on editing. What an older session or an older `ww` writes after the move is not lost (design DSGN-V). |
| **PRD-AO** | The move can be shown before it is done, makes a copy first, changes nothing the second time, can be finished after it was stopped, and can be undone. It stages and commits nothing (R10) (design DSGN-T, DSGN-U). |
| **PRD-AP** | The report names each changed repository, each file left alone with its reason, each line that takes in another file or still names an old file, and what other people of a shared project will notice (R11) (design DSGN-T, DSGN-U). |
| **PRD-AQ** | Messages, templates, skills and the documents of the current state use the new names. The old ones stay only where the move and the reading of old files are described, and in the history (R13) (design DSGN-S). |

## Out of Scope

- The user's own files for all projects, `~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md`. walter-worker does not write them.
- `AGENTS.override.md`. Only Codex reads it, and it replaces the `AGENTS.md` beside it ([documentation](https://learn.chatgpt.com/docs/agent-configuration/agents-md)).
- A `CLAUDE.md` in a subfolder of a project. The report counts them; the team decides.
- A start hook for Cursor. It reads `AGENTS.md`, and a sentence there can tell it to open `AGENTS.local.md`.
- Bringing two files with different texts together. A person does that.

## Resources Needed

- **Limits:** Claude Code takes at most 10,000 characters from one hook ([documentation](https://code.claude.com/docs/en/hooks.md)), and it reads `AGENTS.md` by itself from version 2.1.277 ([documentation](https://code.claude.com/docs/en/memory.md#agents-md)).
- **Preferences:** the migration is automatic and no Claude file stays, the owner's words in the issue.
- **Time:** not given. The code begins after cicidi/walter-worker#272 and #275 are merged, as the issue says.
- **Resources:** not apply.
- **Tools:** Claude Code, Codex and OpenCode, to try the change in real sessions.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | PRD-AE to PRD-AQ (cicidi/walter-worker#286) |
