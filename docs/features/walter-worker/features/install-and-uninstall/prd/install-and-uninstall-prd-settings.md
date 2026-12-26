---
feature: install-and-uninstall
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Install and Uninstall — PRD: settings and switches

This is a part of the [install and uninstall PRD](install-and-uninstall-prd.md). It holds what the owner asked for on 2026-12-23, in a list of fixes whose goal was that walter-worker runs the same on a personal and a company computer and replaces an older harness. The list itself is not kept in this repository. An agent session received it on 2026-12-25; comments in the code and in the tests name its items (for example `PRD 2026-12-23 P1-8`), and tracker issue cicidi/agent-job-tracker#100 holds that session's handoffs. This part was written on 2026-12-25, after the code was merged (walter-worker PR #144), so it records requirements that are already met.

**Identifiers go on from the entry file,** which ends at PRD-P.

The behavior is in the [design](../design/install-and-uninstall-design.md), mostly in DSGN-M, the clause on the settings file. The reasons for the settings file and the switches in it are in ARD-X of the [decision history](../decision-history/install-and-uninstall-decision-history.md). PRD-U, PRD-Z and PRD-AA have no decision record of their own; what led to them is in the Overview below.

## Overview

The entry file asks that the same harness runs on every machine and that a machine's data stays on it (PRD-A, PRD-C). The owner's list named four gaps.

First, the settings were spread over several places. A setting could be an environment variable, a plugin option, a line in `~/.coworker/coworker.yaml`, or an empty file whose presence meant "off". Nobody could see in one place what a machine was set to, or why.

Second, a machine had no way to say "ask no language model at all". The cloud switch of PRD-H only chose which model stands in for Claude Haiku. Text was also sent to the model as it was written, so a key or a password typed in a session could be in it.

Third, whether a machine got the owner's personal skills from the opencode and cursor script was decided by an option typed at install, and remembered only by the links that install left behind. The owner's list asked that the machine's profile, work or personal, decides it.

Fourth, some hooks could only be on. A hook is a script that Claude Code runs at a fixed moment, such as the start of a session or just before a file is edited. The edit gate is the hook that runs before each edit: it refuses the edit in a git checkout until the user has said which feature, a named piece of work, the checkout belongs to. It could not be switched off for a project that does not want it. A hook that found no `coworker` program did nothing and said nothing. The old uninstall script offered to restore a saved copy of the Claude Code settings, and that copy was not safe to restore.

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| One place for every setting | `coworker config show` lists every setting, its value and where the value came from |
| Calls to a cloud model through an API can be switched off, and known forms of secrets are removed first | By default walter-worker asks Claude Haiku at the end of a session. With `llm.provider` set to `off` its model client asks no other model, whatever else is set; always, a key of a known form in a session's text is not in what the client sends |
| The same install on a work and a personal machine | The personal skills are linked only where the profile is `personal` |
| Hooks the user can steer | The edit gate can be off for a machine, a project or a folder; a hook that cannot work says so |

## User Stories

- As the owner, I open one file to see and change how walter-worker behaves on this machine, and one command tells me which value is in effect and where it comes from.
- As the owner, I keep a project's own settings in that project, so that every checkout of it behaves the same.
- As a privacy-minded user, I switch walter-worker's model calls off with one setting. With them on, I know that the usual forms of keys and passwords, such as `sk-…`, `password: …` and `Bearer …`, are taken out of the text walter-worker itself sends to a model, and that a password typed with no label can be missed.
- As the owner, I install the same way on my work computer and on my personal one, and my personal skills appear only on the second.
- As a user of a project where I do not want to name a feature before each edit, I switch the edit gate off for that project and keep it on for the others.
- As the owner, I name the skills I want in every session, and I write down which skill must run before which.
- As a user whose `coworker` program is missing, I am told so when I come back to a session, in place of hooks that silently do nothing.

## Functional Requirements

| ID | Item of the list | Requirement |
|---|---|---|
| PRD-Q | P0-3 | Every setting of walter-worker can be written in one file on the machine, `~/.coworker/walter-worker.json`. A project of the catalog, the list of projects that `coworker project` keeps, may set some of them for itself in a file of its own. A setting that the file does not name keeps its default or the value of its older place. |
| PRD-R | P0-3 | `coworker config show` lists every setting, the value in effect, and where that value came from. A value in a file that is not used is named, with the reason. |
| PRD-S | P0-3 | A secret is never written as text in a settings file. The file names an environment variable or a command that gives the secret, and no command prints the secret. |
| PRD-T | P0-1 | One setting stops every call to a cloud model through an API and a key, such as DeepSeek, whatever other setting names that model. Claude, asked through the `claude` command on the user's own login, is not stopped: Haiku still writes memory notes, summaries and handoffs, and the auto-worker and `coworker memory validate` still run (design QUES-F). |
| PRD-U | P0-1 | Before the model client sends text to any language model, known forms of keys and passwords are taken out of it. A secret of a form the patterns do not know can be missed. What Claude Code itself sends, and the auto-worker and `coworker memory validate`, are not covered. |
| PRD-V | P0-2 | The opencode and cursor script links the owner's personal skills only on a machine whose profile is `personal`. The profile is `work` unless the user sets it. |
| PRD-W | P1-8 | The user can switch the edit gate off for the whole machine, for one catalog project, or for named folders. |
| PRD-X | P2-1 | The user can list skills that are on in every session. Each new session is told to load them. |
| PRD-Y | P2-2 | The user can write rules that say which skills must have run in a session before another skill may run. A call of a skill by the model that breaks a rule is refused and told why. A skill the user types is never refused. |
| PRD-Z | P1-3 | When no `coworker` program built by walter-worker is found, the hook at the start of a session that was resumed, cleared or compacted tells the user so; a new session builds the program instead, and the other hooks still do nothing. No hook ever runs a `coworker` program that it finds on the `PATH`, the list of folders the shell searches for programs. |
| PRD-AA | P1-6, P3-3 | The old uninstall script restores no saved copy of the Claude Code settings. Files of the old install that walter-worker cannot safely delete are listed for the user to delete by hand. |

Four settings can send data to another machine: `llm.fallback` (a cloud model), `llm.base_url` (the address that model is asked at), `memory.qdrant_url` (a server for the memory store) and `memory.telemetry` (usage figures of the memory library to its maker, off by default). Only the user's own file may set them, never a project's.

The second column names the item of the owner's list, as the comments in the code and the tests do.

## Out of Scope

- A settings page in the dashboard. A setting is changed by editing the file, with `coworker config set`, or through its environment variable or its older place.
- Storing sessions anywhere but in the SQLite database on the machine. `session.storage.type` accepts only `sqlite`.
- Moving the older places away. They keep working: the plugin options `cloud_llm` and `tracker_repo`, the line `sdd_scope: all` in `~/.coworker/coworker.yaml`, and the empty files whose presence switches something off, such as `~/.coworker/notify-off` (design DSGN-M).
- The other items of the owner's list that are not built yet: the status line, the new dashboard pages, the project record with owners and on-call, and the import of another repository's skills. Each needs a spec of its own.

## Resources Needed

- **Limits:** The hooks cannot import the `coworker` package, so they read the settings file with Python's standard library only (design DSGN-M).
- **Preferences:** Privacy first: a project's file may never switch a model on, name a model's address or key, name another memory server, or change a path of this machine. It may name the project's own tracker, which must still be a private repository (PRD-I). The owner's list asked for JSON, for the sections `profile`, `llm`, `tracker`, `session.storage`, `memory`, `skills`, `hooks` and `dashboard`, and for secrets by environment variable or command.
- **Time:** not apply. The owner set no deadline.
- **Resources:** not apply. The work needs no machine or service beyond the ones the entry file names.
- **Tools:** `pytest` and `bats` for the tests.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-25 | First draft, written after walter-worker PR #144 was merged: PRD-Q to PRD-AA |
| 0.2 | 2026-12-25 | PRD-T: `off` stops cloud models only, by the owner's decision (QUES-F) |
