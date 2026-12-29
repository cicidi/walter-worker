---
feature: walter-worker
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# walter-worker — Design: the project's two files

This is a part of the [parent design](walter-worker-design.md). It meets the [PRD part on the project's two files](../prd/walter-worker-prd-project-files.md). The open questions QUES-K to QUES-M are in the [parent design](walter-worker-design.md#open-questions). Nothing of it is built yet; until the tasks of the [plan](../impl-plan/walter-worker-impl-plan-03-project-files.md) are done, [DSGN-M](walter-worker-design-other-agents.md) says what holds.

Line numbers of the program are those of commit `5d5f66bd`.

## Problem Statement

walter-worker writes a person's private context to `CLAUDE.local.md` and finds the feature of a checkout there. Only Claude Code reads that name by itself. The new name `AGENTS.local.md` is read by no agent by itself, so everything that is read and handed over today by the agent has to be done by walter-worker.

The old names also get in the way of the new ones. Claude Code reads `AGENTS.md` by itself only when it finds no `CLAUDE.md`, `.claude/CLAUDE.md` or `CLAUDE.local.md` in the working folder or a folder above it ([documentation](https://code.claude.com/docs/en/memory.md#agents-md)). One forgotten private file in a parent folder is enough to lose the shared rules.

## Goals and Non-goals

The goals are those of the PRD part. This design does not try to bring two different texts together, and it does not change the user's files for all projects.

## Design

Three words come back in every clause. The *private file* is `AGENTS.local.md`, or `CLAUDE.local.md` where the old name is meant. The *shared file* is `AGENTS.md`, or `CLAUDE.md`. The *hand-over* is a hook giving an agent the text of the private file.

<a id="dsgn-p"></a>

### DSGN-P — Who reads what

This implements PRD-AE and PRD-AJ, and replaces the table of DSGN-M when it is built.

| File | Holds | Claude Code | Codex | OpenCode | Cursor |
|---|---|---|---|---|---|
| `AGENTS.md` | the shared rules, in the repository | by itself, when no old file is in the way | by itself | by itself | by itself |
| `AGENTS.local.md` | the private context, never in the repository | hand-over | hand-over | hand-over, through its plugin | only when a sentence in `AGENTS.md` says to read it |

What Claude Code, Codex and OpenCode read by themselves was tried, and so was the hand-over in Claude Code (DSGN-Q). Cursor's column is from [its documentation](https://cursor.com/docs/context/rules), which names `AGENTS.md` and says nothing of `AGENTS.local.md`; Cursor was not tried.

`AGENTS.override.md` is no home for the private context: Codex read it in place of the `AGENTS.md` beside it, and the other two did not read it.

<a id="dsgn-q"></a>

### DSGN-Q — How Claude Code gets both files without a Claude file

"No Claude file stays" and "Claude Code must have both files" pull against each other. This clause shows what was tried and which way was taken; the decision is [ARD-W](../decision-history/walter-worker-decision-history-02-project-files.md#ard-w).

**The trials.** They ran on Linux on 2026-12-28 with Claude Code 2.1.349, Codex 0.180.0 and OpenCode 1.19.5, each with an empty home folder, invented projects and no login. A small server stood in for the model and kept every request. A file counts as read when a word that stands only in it is in the request. "Subagent" is one of the type `general-purpose`.

| What lies in the project | Shared rules | Private context | Subagent has the private context |
|---|---|---|---|
| `AGENTS.md` alone | yes | none there | none there |
| `AGENTS.md`, `AGENTS.local.md` | yes | **no** | no |
| `AGENTS.md`, `CLAUDE.local.md` with the text or with the line `@AGENTS.local.md` | **no** | yes | yes |
| the same, and `CLAUDE.local.md` takes in both files | yes | yes | yes |
| `CLAUDE.md`, `AGENTS.md`, `AGENTS.local.md` | only `CLAUDE.md` | no | no |
| `AGENTS.md` in the project, `CLAUDE.local.md` one folder above | **no** | only the one above | only the one above |
| `AGENTS.md` with the line `@AGENTS.local.md` | yes | yes; **no** when the session starts in a subfolder | yes |
| `.claude/rules/private.md`, a link to `AGENTS.local.md` | yes | yes; **no** when the session starts in a subfolder | yes |
| a hook at the start of a session hands the text over | yes | yes | no |
| that hook, and one at the start of a subagent | yes | yes | yes |

The hand-over also held after the conversation was shortened, both in print mode (`claude -p`) and on the screen. In a conversation that was resumed twice the text was in the request once, not three times. The user's setting "Project instructions" does not help: none of its values reads `AGENTS.local.md`.

**The options.**

| Option | For | Against |
|---|---|---|
| Hand-over by a hook (taken) | no Claude file; works from a subfolder; the way Codex and OpenCode get it | needs the plugin; 10,000 characters; a second hook for subagents |
| The line `@AGENTS.local.md` in `AGENTS.md` | works without the plugin; no limit was met | silent failure from a subfolder; changes a file the whole team shares |
| A link in `.claude/rules/` | works without the plugin; private | silent failure from a subfolder; one more file made for Claude Code in each checkout |
| `CLAUDE.local.md` that points to both files | the agent does everything itself | it is the Claude file the owner does not want, and one that forgets the first line hides the shared rules |

A subfolder fails because Claude Code takes a file outside the working folder for a foreign one and does not load it without an earlier yes ([documentation](https://code.claude.com/docs/en/memory.md#where-agents-md-differs-from-claude-md)).

So both wishes can be met, and the owner has nothing left to choose here.

<a id="dsgn-r"></a>

### DSGN-R — The hand-over

This implements PRD-AG, PRD-AH and PRD-AI.

**Its own entries.** `hooks/hooks.json` gets one more entry under `SessionStart` and one under `SubagentStart`. They run one new script, `on-private-context.sh`, which prints the text of the private file and nothing else. The text does not go into the message of `on-session-start.sh`. Claude Code measures each hook by itself and allows 10,000 characters. A longer text is replaced by a preview of 2,000 characters and the path of a file that the model is not asked to read ([documentation](https://code.claude.com/docs/en/hooks.md); seen in the trials with 12,000 characters, also with `additionalContextLimit` set). The message at the start may already use 3,100 characters for the facts of a feature and 5,500 for its handoff (`on-session-start.sh:288,289`), so together they would lose both.

**For whom.**

| Session | Hand-over at the start | Hand-over to a subagent |
|---|---|---|
| Claude Code | the new entry, for every source: `startup`, `resume`, `clear`, `compact`, `fork` | the new entry, except for the types `Explore`, `Plan` and `web-fetch`, which Claude Code starts without project rules too ([documentation](https://code.claude.com/docs/en/sub-agents.md)) |
| Codex | in the message of `on-session-start.sh`, as today; the new entry says nothing | the new entry. Codex documents the event ([hooks](https://learn.chatgpt.com/docs/hooks)); it was not tried (QUES-M) |
| OpenCode | in the message of `on-session-start.sh`, as today | none, as DSGN-N says |

Codex shortens a hook's text to about 2,500 tokens unless the entry sets `additionalContextLimit` (the same page). The entry for subagents therefore sets it, as the one of DSGN-M does; Claude Code ignores the key.

**What is said.** First comes one sentence of fact with the path and whose notes these are, then the text, then a line that marks the end. Claude Code advises to write such text as facts and not as commands, because the model may otherwise show it to the user instead of using it ([documentation](https://code.claude.com/docs/en/hooks.md)). The text ends after 9,500 characters, and the next line says how many are missing and in which file. When the text has a line that takes in another file (`@path`), one sentence says that this file is not included and can be read.

**Which file.** The one at the top of the checkout, also when the session starts in a subfolder. A subagent that works in a checkout of its own without a private file gets the one of its session. When only an old private file is there, Claude Code reads it by itself, so the new entry is silent, and Codex and OpenCode get the old text. When both are there, the new text is handed over, and Codex and OpenCode get the old one after it. A private file in a folder above is named in one line of the start message, for every agent, and not handed over (QUES-L).

**Outside the catalog.** Otherwise walter-worker tells a model nothing outside catalog projects ([install-and-uninstall ARD-V](../../install-and-uninstall/decision-history/install-and-uninstall-decision-history.md)). The hand-over is the exception: the file is the user's own, and Claude Code read the old one everywhere. A file that git tracks is not handed over, because then somebody else may have written it.

**When it fails.** The script ends without a word to the model, as every hook does (DSGN-B), and tells the user in one line that the private context was not loaded. When the plugin is off, nobody says anything. The owner accepted that in the issue.

<a id="dsgn-s"></a>

### DSGN-S — One place for the names

This implements PRD-AE, PRD-AF and PRD-AQ. The names stand today in 40 files under `src/`. All of them, with the hooks, the plugins, the skills, the tests and the documents, are in the list [every place that names the project files](walter-worker-design-project-files-places.md), with file, line and task.

One module, `src/ww/project_files.py`, holds the names and is the only one that writes them. Like `places.py` it uses the standard library only and runs on Python 3.9, so the hooks can load it by its path. It has four functions that others call:

| Function | Takes | Gives |
|---|---|---|
| `private_texts` | a folder | the texts of its private files with their paths, the new one first; none when there is no file |
| `private_file_for_writing` | a folder | the path to write to, after the steps below |
| `hidden_by` | a folder | the files in it and above it that keep Claude Code from reading `AGENTS.md` |
| `move_private` | a folder | what was done with its old private file, as the table of DSGN-T says |

The web page, the plugin in OpenCode and the shell scripts cannot load the module. They get the path from the program where they can, and one constant each where they cannot. A guard test finds any other place that writes an old name; its list of exceptions holds the module, the move, those constants and the comments that DSGN-S keeps.

**Reading.** Each thing is looked for by itself: the feature, the `tracker:` line, the tracker issue. The new file counts, and the old one counts for what the new one does not say. The tracker issue goes with its feature: the old file's counts only when it names the same feature. The skills of the-super-lab follow the same rule (its `CONVENTIONS.md`, "Project Files"), so `ww tracker resolve` and the skills give one answer.

**Writing.** `private_file_for_writing` decides:

| Found in the folder | It writes to |
|---|---|
| a new file | the new file |
| no new file, and an older session runs in a checkout of the same repository (DSGN-V) | the old file, which is made when it is missing |
| only an old file | the new file, after `move_private` moved the old one there; to the old file when the move was refused, with the reason |
| neither | the new file, after git was told to ignore it |

So nobody has to run `ww upgrade` before `ww feature activate`, and no text is left behind in a second file.

<a id="dsgn-t"></a>

### DSGN-T — `ww upgrade` moves the private files

This implements PRD-AK, PRD-AM, PRD-AO and PRD-AP.

**When and where.** The files are moved when the user runs `ww upgrade`, never by an update of the plugin and never at the start of a session ([ARD-X](../decision-history/walter-worker-decision-history-02-project-files.md#ard-x)). It looks at every checkout of every catalog project, worktrees included, and then at each folder above them up to the home folder. For a project outside the home folder it stops below the root of the disk. It touches only files that belong to the user. As long as something is left to move, the start of a session says so to the user in one line.

**How it asks.** It lists everything first. `--dry-run` ends there. Then it asks once for all private files, and once for each repository whose shared file would change (DSGN-U). `--yes` answers all of them.

```mermaid
flowchart TD
    A[An old private file] --> B{Does git track the old or the new name?}
    B -- yes --> N[Leave it and name it in the report]
    B -- no --> C{Does an older session run there?}
    C -- yes, or cannot be told --> L[Leave it for the next run]
    C -- no --> D{Is there a new private file?}
    D -- "yes, with another text" --> N
    D -- "yes, with the same text" --> R[Copy the old file to the backup and remove it]
    D -- no --> E[Tell git to ignore the new name]
    E --> F{Does git ignore it now?}
    F -- no --> N
    F -- yes --> G[Copy to the backup and write the record]
    G --> H[Give the file its new name, never over another one]
```

| Found | What happens |
|---|---|
| an old file, no new one | it gets the new name; the text stays byte for byte |
| both, with the same bytes; or the old one is a link to the new one, or holds only the line `@AGENTS.local.md` | the old one is removed after a copy |
| both, with different texts | nothing is changed. Both are read (DSGN-S), and the report names them with the command that shows the difference |
| the old one is a link to another place | the link itself gets the new name; the file it leads to is not touched |
| the old one is tracked by git | nothing is changed: it is not private. The report says so |
| the new name is tracked by git | an error of its own. Nothing is written to that file, and the old one stays |
| the file or its folder cannot be read or written | nothing is changed; the report gives the reason |
| an empty old file | it is moved like any other |

**Ignoring.** The two names go into the repository's own list of ignored files, `info/exclude` in the git folder, unless git ignores them already. That list is not committed, and it holds for all worktrees of the repository. The shared `.gitignore` is not changed. In a trial with a repository whose `.gitignore` had only the old name, the moved file showed up in `git status`, so it could have been committed; with the entry in `info/exclude` it did not, in the original and in a new worktree. After writing the entry the program asks git (`git check-ignore`). A rule in a `.gitignore` can take a name out again and counts more, and then nothing is moved. In a new project `ww init` also puts the name into `.gitignore`, as it does today.

**The report** has four parts: what was moved; what was left and why; what the user should look at, which is each `@path` line of a moved private file, each line of a shared file that still names an old one, and each folder above a project whose private text no longer reaches the sessions below; and what other people will notice (DSGN-U). The exit code is 1 when an error is in the report, otherwise 0.

<a id="dsgn-u"></a>

### DSGN-U — `ww upgrade` moves the shared file

This implements PRD-AL, PRD-AO and PRD-AP. It comes after the private files, and only in the checkout that the catalog names for a project. The other checkouts get the change through git, so no branch gets it twice.

**First the reader.** A shared file is moved only when Claude Code will then read `AGENTS.md` there. All of this has to hold:

- Claude Code is not installed, or is version 2.1.281 or later. Version 2.1.277 brought the reading of `AGENTS.md`; before 2.1.281 some sessions still did not, for example with telemetry off ([documentation](https://code.claude.com/docs/en/memory.md#when-agents-md-support-is-unavailable)).
- The user's setting "Project instructions" is not `claude-md` or `managed-only`, and the plugin of Claude Code that reads the file is not switched off.
- `hidden_by` finds nothing but the file to be moved.

**Then the repository.** The old file has to be tracked, neither file may have a change that is not committed, and no merge or rebase may be under way. Otherwise the file stays and the report gives the reason, so a person's unfinished work is never mixed with the move.

| Found | What happens |
|---|---|
| `CLAUDE.md` with text, no `AGENTS.md` | it gets the new name |
| `CLAUDE.md` that holds only `@AGENTS.md`, or is a link to it | it is removed |
| `AGENTS.md` that is a link to `CLAUDE.md` | the file takes the place of the link |
| both with text of their own | nothing is changed; the report names the project |
| git ignores `CLAUDE.md` or `AGENTS.md` | nothing is changed: that file is somebody's private one, and the move could make it public or take the rules out of the repository |
| `.claude/CLAUDE.md` | nothing is changed; the report names it, because it hides `AGENTS.md` |
| `CLAUDE.md` in a subfolder | nothing is changed; the report counts them |
| a project that is not in git | the same rows, with the copy in the backup |

**What the owner of the repository sees.** Nothing is staged and nothing is committed. The new name is only announced to git (`git add --intent-to-add`), which puts no text into the next commit. Without that, `git commit -a` in a trial committed the removal of `CLAUDE.md` and left `AGENTS.md` out, so everybody else would have lost the rules. With it, `git status` shows one renamed file, `git diff --cached` is empty, and `git commit -a` commits the rename whole. The price is that `git stash` refuses to work until the change is committed or undone; nothing is lost by that.

**What other people notice.** The report says it for each repository, because the owner has to tell them before the commit:

- A Claude Code older than 2.1.277 finds no shared rules any more.
- Somebody who keeps a `CLAUDE.local.md` of their own, which is the way Claude Code documents for private notes, finds none either: that file hides `AGENTS.md` (DSGN-Q).

Both can be avoided by keeping the shared file as it is. Whether that is the rule for projects with several people is QUES-K.

<a id="dsgn-v"></a>

### DSGN-V — Older sessions, a stopped run, and the way back

This implements PRD-AN and PRD-AO.

**Older sessions.** The hooks of a session come from the plugin version it was started with. A session from before this change knows only the old name. When its file is gone, two things happen. Its edit gate refuses every edit, because it finds no feature: `feature_gate.py` of `5d5f66bd` did so in a trial with only the new file. And after its conversation is shortened, the private context is missing from it, which a trial showed too.

So a repository waits until its older sessions have ended ([ARD-Y](../decision-history/walter-worker-decision-history-02-project-files.md#ard-y)). From the version with the hand-over on, the start script leaves an empty file named `project-files` in the session's own folder under `~/.ww/analytics/sessions/`. A running session without that file is an older one; resuming it runs the new script and makes it a new one. Which sessions run is taken from the list the Live page uses. When that list cannot be had, the program takes it that an older session runs: `ww upgrade` leaves the files, and at a terminal it asks. A folder above several checkouts waits for all of them. OpenCode is not counted, because its plugin runs the scripts of the checkout it is installed from, and these are new as soon as that checkout is.

**Older programs.** `~/.ww/bin/ww` is replaced as a whole, so an older session that calls `ww` calls the new one, and the table "Writing" in DSGN-S makes it write where that session can read. A process that ran on, such as an open `ww dashboard`, shows no feature for a moved checkout until it is started again; the service of the web dashboard is restarted after each build (`installer.py:390`). A `ww` installed from an older checkout, or an editor with the old file still open, can write a new `CLAUDE.local.md`. Then both files are there with different texts, which is a row of DSGN-T: both are read and nothing is lost.

**A stopped run.** Each step can be repeated. The entry for git comes first, so the text is never open to a commit. The copy and one line in the run's record come before the file is touched. The new name is given without ever replacing a file, and the old name goes after that; a run stopped in between leaves two names with the same bytes, and the next run removes the old one.

**The way back.** The copies are in `~/.ww/backups/<time>-project-files/`, beside the record `moves.json` with one entry for each file: the old path, the new path, private or shared, and whether the entry in `info/exclude` was made. `ww upgrade --undo` takes the newest record and gives each file its old name with the text it has now, because the user may have written in it since. For a shared file it also takes the announcement to git back. It leaves a file alone whose old name is taken again, and a shared file whose change was committed: git takes that back. The entries in `info/exclude` stay; they do no harm. `ww restore project-files` still brings the old texts back when a file was damaged. The undo is for a return to an older walter-worker. The newer one would move the private file again at its next write.

<a id="dsgn-w"></a>

### DSGN-W — The check

This implements PRD-AJ. `ww check` gets a check named `project files`. For each catalog project that has an `AGENTS.md` it reports what keeps Claude Code from reading it, with the path and what to do:

- a file that `hidden_by` finds, in the folder or above it; `~/.claude/CLAUDE.md` does not count;
- a Claude Code older than 2.1.281;
- the setting "Project instructions" on `claude-md` or `managed-only`, which also stopped `AGENTS.md` in a trial.

It also reports a private file that git tracks or does not ignore, and a checkout where both private files have different texts. It changes nothing. The project's own `CLAUDE.md` that takes in `AGENTS.md` is no finding.

### Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| Which names, and whether a Claude file stays | 人决定 | ARD-V |
| How Claude Code gets the private file | 人决定 | ARD-W, tried in DSGN-Q |
| When the files are moved | AI 查完人决定 | R8 of the issue; ARD-X |
| Older sessions | AI 查 | ARD-Y, tried in DSGN-V |
| Projects shared with other people | 人决定 | QUES-K |
| Private text in the folders above | 人决定 | QUES-L |
| Codex: hand-over to a subagent | AI 查 | documented, not tried: QUES-M |
| Whether Cursor reads any of the old names | AI 查 | UNKNOWN: its page on rules does not say |

## Test Strategy

Each task of the plan names what has to be shown. The test plan is written with the code. The trials of DSGN-Q can be repeated without an account: a server on the own machine that keeps the requests is enough. A real session of Claude Code and of Codex is needed once, for the first goal of the PRD part.

## Alternatives Considered

The ways to give Claude Code both files are in DSGN-Q. The other rejected options are in the [decision history](../decision-history/walter-worker-decision-history-02-project-files.md).

## Drawbacks

- Claude Code's own lists of loaded files, `/memory` and `/context`, do not show the private file.
- A private text over 9,500 characters is no longer read whole by Claude Code.
- `@path` lines in the private file are no longer filled in for Claude Code.
- While the change of a shared file is not committed, a `git pull` that brings a new `CLAUDE.md` puts that file back beside the new one, as a trial showed. Claude Code then reads the `CLAUDE.md`, and `ww upgrade` names both.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| The plugin is off, and nothing tells the user that the private context is missing | None; the owner accepted it in the issue |
| Claude Code changes the limit, or what hides `AGENTS.md` | `ww check` names what it knows, and the trials can be repeated for a new version |
| A repository waits for ever because a session never ends | The report names the session; ending or resuming it is enough |
| Codex refuses the new entry for subagents | QUES-M is answered before IMPL-X is merged |

## Reversibility

The private files go back with `ww upgrade --undo`. A shared file goes back the same way before the commit and with git after it.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | DSGN-P to DSGN-W (cicidi/walter-worker#286) |
