---
feature: walter-worker
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2027-01-01
---

# walter-worker — PRD: the project's two files

This is a part of the [parent PRD](walter-worker-prd.md). It says in which files a project keeps its rules and its private context, how each agent gets them, and how the files of today move there. How it works is in the [design part](../design/walter-worker-design-project-files.md).

## Overview

A project tells an agent two things. The shared rules are for everybody and stand in the repository. The private context is one person's: the active feature, the tracker issue, that person's notes and standing rules. It is never in the repository.

Today both have names of one agent, Claude Code: `CLAUDE.md` and `CLAUDE.local.md`. The owner works with Claude Code, Codex and OpenCode, and any of them can run the main session, so the names shall belong to none of them ([cicidi/walter-worker#286](https://github.com/cicidi/walter-worker/issues/286)). `AGENTS.md` becomes the user's file for every project. The shared rules move there. The private context moves into `AGENTS.local.md` where git has an `AGENTS.md`, and into the user's own `AGENTS.md`, which git ignores, where it has none. In a personal project no `CLAUDE.md` and no `CLAUDE.local.md` stays, and the files are moved by walter-worker ([ARD-V](../decision-history/walter-worker-decision-history-02-project-files.md#ard-v), [ARD-AL](../decision-history/walter-worker-decision-history-02-project-files.md#ard-al)). In a project of the user's company the team's `CLAUDE.md` stays as it is, and the user's `AGENTS.md` leads to it ([ARD-AL](../decision-history/walter-worker-decision-history-02-project-files.md#ard-al)).

Three words are used below. A *checkout* is a folder with the files of a repository; `git worktree` gives one repository several. The *catalog* is walter-worker's list of the user's projects, with one checkout for each. An *older session* is a session of Claude Code or Codex that still runs the hooks of a walter-worker from before this change; hooks are the scripts an agent starts at fixed moments. `AGENTS.md` is *hidden* when Claude Code does not read it because of another file or a setting.

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| One pair of files for every agent | In a real session of Claude Code and of Codex the model repeats a sentence that stands only in `AGENTS.md` and one that stands only in `AGENTS.local.md` |
| Nothing that a person wrote is lost | After the move, and after a move that was stopped at any step, every line of the old files is in the new file, the old file or both |
| Private text stays private | In no repository does `git status` show `AGENTS.local.md` or an `AGENTS.md` into which private text was moved, and no commit holds either |
| Work goes on during the change | A session that ran before the update can still edit files until it ends |
| Nobody loses rules without being told | In a prepared project where `AGENTS.md` is hidden, or the private context was not handed over, the user or the model is told before the first edit; only with all hooks off does it take `ww check` |
| A company's file is never taken for the user's own | Without the user's answer no commit is made for a project's `CLAUDE.md`, and nothing is ever pushed |
| Both files count in a company project | A word that stands only in `CLAUDE.md` and one that stands only in `AGENTS.md` are each in the first request of Claude Code, Codex and OpenCode, once |

## User Stories

- As somebody who uses several agents, I want one place for the rules and one for my notes, so that it does not matter which agent I start.
- As somebody with many checkouts, I want one command that moves everything and tells me what it did, so that I need not go through the folders.
- As a member of a team at work, I want our `CLAUDE.md` to stay as it is, and my own `AGENTS.md` with my notes to count beside it, so that my colleagues notice nothing and every agent reads both.
- As the owner of a repository, I want to see a change of its shared file before it goes anywhere, so that I can take it or throw it away.

## Functional Requirements

R1 to R13 are the requirements of the issue.

| ID | Requirement |
|---|---|
| **PRD-AE** | walter-worker makes a checkout's private file as `AGENTS.local.md`, or as the user's own `AGENTS.md` where git has no `AGENTS.md` (PRD-AT), and never makes a `CLAUDE.md` or a `CLAUDE.local.md` (R1). An old private file that is there goes on being used until `ww upgrade` moves it; no other command moves a file (design DSGN-P, DSGN-S). |
| **PRD-AF** | Every part that reads the private context reads the new file first. What the new one does not say is read from an old one that is still there (R2, R3). The user is told in one line to run `ww upgrade` (design DSGN-S, DSGN-T). |
| **PRD-AG** | A session of Claude Code is given the text of `AGENTS.local.md` when it starts, is resumed or cleared, and after its conversation was shortened. A subagent, a helper that a session starts, and a teammate get it too, once. Codex and OpenCode get it with the start message, and a helper of Codex as well (R4) (design DSGN-R). |
| **PRD-AH** | A session gets its own checkout's private file and those in the folders above, as today. Each comes with its path, and the text says that the checkout's own file counts and that a feature named above belongs to other work. This changes R5 (design DSGN-R). |
| **PRD-AI** | A text longer than the agent accepts is cut, and the session is told where the rest is (R6) (design DSGN-R). |
| **PRD-AJ** | When `AGENTS.md` is hidden, or the private context cannot be handed over, somebody is told: at the start of a session, by the edit gate without locking anybody out, and in `ww check` (R7). The user is told once for each change, not in every session. A `CLAUDE.md` that takes in `AGENTS.md` hides nothing and gives no notice (design DSGN-P, DSGN-R, DSGN-W). |
| **PRD-AK** | `ww upgrade` moves the private file, word for word and without a question, in every checkout of every catalog project and in the folders above them (R8) (design DSGN-T). |
| **PRD-AL** | What becomes of a committed `CLAUDE.md` depends on whose project it is. In a personal project `ww upgrade` moves it to `AGENTS.md`, unless a session would lose its rules by that. In a company project it stays as it is: no commit changes it (ARD-AL). The user says once which kind a project is; until then nothing is done (R9) (design DSGN-U). |
| **PRD-AM** | Git ignores `AGENTS.local.md`, or the user's own `AGENTS.md`, before anything private is written under that name, in a folder above a checkout too. When git tracks a file of that name, nothing is written to it and the user is told (R12) (design DSGN-T). |
| **PRD-AN** | No private file is moved while an older session runs or an agent's installed walter-worker is older. What an older program writes after the move is not lost (design DSGN-V). |
| **PRD-AO** | The move can be shown before it is done, makes a copy first, changes nothing the second time, and can be finished after it was stopped. The way back is described. The change of a shared file waits as one commit on a local branch, which is not pushed; the user's working folder is not touched. This changes the "commits nothing" of R10 (design DSGN-T, DSGN-U, DSGN-V). |
| **PRD-AP** | The report names each moved file, each file left alone with its reason, each branch to look at, each line that takes in another file or still names an old file, and what other people of a project will notice (R11) (design DSGN-T, DSGN-U). |
| **PRD-AQ** | Messages, templates, skills and the documents of the current state use the new names. The old ones stay only where the move, the reading of old files and company projects are described, and in the history (R13) (design DSGN-S). |
| **PRD-AR** | Who removes walter-worker is told that no agent reads `AGENTS.local.md` by itself, and where these files are (design DSGN-V). |
| **PRD-AS** | In a company project `AGENTS.md` is the user's own file, unless the company has committed one. `ww upgrade` makes it with one sentence that leads to `CLAUDE.md`, and it holds the user's private text (PRD-AT); git ignores it, and it is in no commit. Where the company has committed an `AGENTS.md`, only the commit on the local branch adds that sentence to it. Claude Code, Codex and OpenCode each get both files, once, without relying on the model to open one. When git replaces the user's file by one of the team, the user is told and finds the last copy (design DSGN-U). |
| **PRD-AT** | Where git has an `AGENTS.md` for a folder, the private text of `CLAUDE.local.md` moves to `AGENTS.local.md`, and that `AGENTS.md` names it by the commit on the local branch. Where git has none, or the folder is in no repository, the text is appended to the user's own `AGENTS.md`, made when missing, after git was told to ignore it and after a copy; the user's text in it stays in front, byte for byte. A stopped run does not append twice, a second run changes nothing, and where it depends on a kind that is not answered the file stays and the project is named. After the move a writer uses the same rule, and every reader counts the user's own `AGENTS.md` as a private file, but never one that git tracks; no agent gets its text twice (ARD-AL) (design DSGN-P, DSGN-R, DSGN-S, DSGN-T). |

## Out of Scope

- The user's own files for all projects, `~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md`. walter-worker does not write them.
- `AGENTS.override.md`. Only Codex reads it, and it replaces the `AGENTS.md` beside it ([documentation](https://learn.chatgpt.com/docs/agent-configuration/agents-md)).
- Moving a `CLAUDE.md` in a subfolder of a project. The user does that, and until then the shared file stays (PRD-AL).
- A hand-over in Cursor. It reads `AGENTS.md`, and the sentence there tells it to open `AGENTS.local.md`.
- Bringing two files with different texts together. A person does that.

## Resources Needed

- **Limits:** Claude Code takes at most 10,000 characters from one hook ([documentation](https://code.claude.com/docs/en/hooks.md)), and it reads `AGENTS.md` by itself from version 2.1.277 ([documentation](https://code.claude.com/docs/en/memory.md#agents-md)).
- **Preferences:** the migration is automatic. No Claude file stays in a personal project, and a company's `CLAUDE.md` stays unchanged: the owner, in the issue, on 2026-12-28 and on 2027-01-01 (ARD-AL).
- **Time:** not given. The code begins after cicidi/walter-worker#272 and #275 are merged.
- **Resources:** not apply.
- **Tools:** Claude Code, Codex and OpenCode, to try the change in real sessions.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | PRD-AE to PRD-AQ (cicidi/walter-worker#286) |
| 0.2.0 | 2026-12-28 | After a review: PRD-AE, PRD-AG, PRD-AH, PRD-AJ, PRD-AL, PRD-AN and PRD-AO changed, PRD-AR added; personal and company projects (ARD-AA to ARD-AF) |
| 0.3.0 | 2026-12-28 | PRD-AG, PRD-AJ, PRD-AL: once for each change; Codex and OpenCode in a company project (ARD-AH, ARD-AI) |
| 0.4.0 | 2026-12-28 | PRD-AS and its goal; PRD-AL shorter: the owner's answer to QUES-O (ARD-AJ) |
| 0.5.0 | 2027-01-01 | PRD-AT; PRD-AE, PRD-AL, PRD-AM, PRD-AS, the overview, a goal and a story changed: `AGENTS.md` is the user's file for every project, and a company's `CLAUDE.md` is not changed (ARD-AL) |
