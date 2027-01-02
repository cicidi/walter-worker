---
feature: install-and-uninstall
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-15
---

# Install and Uninstall — PRD

Requirements for installing, updating and uninstalling walter-worker on several machines. How the system meets them is in the [design](../design/install-and-uninstall-design.md); why each choice was made is in the [decision history](../decision-history/install-and-uninstall-decision-history.md). This feature succeeds setup-deploy (`docs/features/walter-worker/features/setup-deploy/prd/setup-deploy-prd.md` at `07fe388`) (ARD-P).

PRD-V, PRD-Z and PRD-AA are in the part [settings and switches](install-and-uninstall-prd-settings.md), which also says where PRD-Q to PRD-Y went. PRD-AB to PRD-AM, PRD-BC, PRD-BD and PRD-BI, about `ww check`, are in the part [the health check](install-and-uninstall-prd-health-check.md). PRD-AN to PRD-AU, about tmux and the command `ww setup`, are in the part [setup of the terminal](install-and-uninstall-prd-setup.md). PRD-BE to PRD-BH, about `ww migrate`, are in the part [the data of an older install](install-and-uninstall-prd-old-data.md).

## Overview

walter-worker is two things: the `ww` command-line tool with the hooks that call it (together, the harness; see the [glossary](../../walter-worker/design/walter-worker-design.md#glossary)), and the skills that come from the-super-lab repository. Today a machine gets them by cloning the repository, installing the Python package, and running `bash setup/install.sh --global`, a 1,079-line script that merges hooks into `~/.claude/settings.json` and copies skills into several folders (`setup/install.sh` at `44112ad`).

The owner uses walter-worker on several machines: Linux and macOS, a work computer and a personal one. Later, other people will use it too. Every machine should run the same harness and the same skills, while each machine keeps its own knowledge, memory, analytics and settings. A machine's data must stay on that machine. Installing, updating and uninstalling should each take one step, so that keeping several machines current stays simple.

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| The same harness and skills on every machine | After an update, `ww status --versions` prints the same walter-worker and the-super-lab versions on two machines |
| Data stays on the machine | With default settings, no hook or command sends session content anywhere except through `claude -p` to Anthropic |
| One step per action | Once `uv` is installed, install, update and uninstall are each one command per tool (Claude Code, or the opencode/cursor script) |
| Simple maintenance | The bash installer, updater and their hook-merging code are gone; Claude Code's plugin system does that work |
| Works on macOS | Install and every hook run on an Apple Silicon Mac and an Intel Mac |

## User Stories

- As the owner with a work laptop and a personal desktop, I install walter-worker on each with one command and get the same skills on both, while my work memory never shows up on my personal machine.
- As the owner, I update all my machines without re-answering installer questions.
- As a new user, I install walter-worker without cloning any repository by hand, and I am told once which options exist and what each would send off my machine.
- As a user who stops using walter-worker, I remove the software in one step and keep my memory in case I come back; if I want everything gone, I say so and it is deleted after I confirm.
- As an opencode or cursor user who does not run Claude Code, I can still install, update and uninstall in one step.
- As a privacy-minded user, I know nothing leaves my machine unless I switched it on.

## Functional Requirements

| ID | Requirement |
|---|---|
| PRD-A | Every machine, Linux or macOS, runs the same harness and the same the-super-lab skills, including the imported skills in `import-skills/`. |
| PRD-B | Knowledge, memory, analytics and settings belong to one machine. Machines do not share them. |
| PRD-C | A machine's data never leaves it. The only exceptions are what Claude Code itself sends to Anthropic, and destinations the user switched on by name (PRD-H, PRD-I). |
| PRD-D | Once `uv` is installed, installing takes one step for each tool: one for Claude Code, one for the opencode/cursor script. |
| PRD-E | Updating takes one step for each tool, or none when the user turns on automatic updates. |
| PRD-F | Uninstalling takes one step for each tool and by default removes only the software. Memory, analytics, settings and the local tracker stay on the machine, and so does a clone that holds work of the user's own. |
| PRD-G | All memory and data are deleted only when the user asks for it explicitly. The tool first lists what it will delete and deletes after the user confirms. |
| PRD-H | Every language-model call uses Claude Haiku through `claude -p` by default and calls no other API. DeepSeek or Gemini is used only when the user switched it on; an API key in the environment alone does not switch it on. This holds for hooks, commands, the dashboard and the helper scripts in `scripts/`. |
| PRD-I | The tracker (where handoffs, tickets and planning maps go) is configurable. The user may name their own GitHub repository, which must be private; a public one is refused and the local folder is used. Each machine's items are told apart by machine name. With no repository named, the tracker is a local folder on the machine. |
| PRD-J | A machine has exactly one copy of the program `ww`, whichever tools are installed. |
| PRD-K | opencode and cursor stay supported, including on machines without Claude Code. |
| PRD-L | walter-worker writes no `CLAUDE.md` file, neither `~/.claude/CLAUDE.md` nor a project's. It writes only marked blocks inside each project's `CLAUDE.local.md`; that file becomes `AGENTS.local.md` ([walter-worker ARD-V](../../walter-worker/decision-history/walter-worker-decision-history-02-project-files.md#ard-v), planned). |
| PRD-M | The owner's personal skills are not installed unless the user installs them separately. |
| PRD-N | A machine that was set up with the old `install.sh` can move to the new install without running hooks twice or showing the same skill twice. |
| PRD-O | The Qdrant vector-database server stays optional. When the user wants it, on Linux or macOS, the user installs it by hand, and walter-worker gives the steps. |
| PRD-P | After installing, the user is told once which options exist, how to set them, and what turning on a cloud model would send off the machine. |
| PRD-AV | The Claude Code plugin changes no setting, hook or skill of the user. The opencode/cursor script adds only its own entry and links. A command or skill of the same name stays. |
| PRD-AW | One command installs, shows, restarts and removes the services that run in the background, on Linux and on macOS. |
| PRD-AX | Support for opencode is off until the opencode/cursor script is installed on a machine that has opencode. While it is off, no session of opencode is imported, checked or given context. |
| PRD-AZ | Installing and updating take the newest state of the branch `master`. |
| PRD-BA | One command prints which build of `ww` and which version of each plugin a machine has, so that two machines can be compared. |

## Out of Scope

- Windows.
- Syncing knowledge or memory between machines; it contradicts PRD-B.
- Rewriting the memory feature itself. This feature only changes where its data may be sent (PRD-H).
- Installing into a single project (`install.sh --project`); the plugins install for the user.
- Gemini CLI configuration and the MCP server list that `ww sync` writes; they keep working as user commands and are not part of install.
- The "pristine" copy of `settings.json` and `CLAUDE.md` that `install.sh` saved before its first run (`setup/install.sh:75-101`); plugins do not edit those files, so there is nothing to restore.

## Resources Needed

- **Limits:** One-command install with a dependency needs Claude Code 2.1.319 or later ([Claude Code plugin docs](https://code.claude.com/docs/en/plugins/dependencies)). Every machine needs tmux 3.2 or later (PRD-AN), git 2.38 or later, which knows `safe.bareRepository` ([Git 2.38.0 release notes](https://github.com/git/git/blob/master/Documentation/RelNotes/2.38.0.adoc)) and which `ww check` checks, and `uv`, which also supplies Python 3.11 or later; macOS ships 3.9 ([macOS research](../raw/research/macos-gaps.md)). Intel Macs need macOS 13 or later for the memory dependencies.
- **Preferences:** Claude Code plugins over scripts; simple maintenance; privacy first. The owner decides data questions and leaves install mechanics to the agent (decision history introduction).
- **Time:** No deadline was set by the owner (2026-12-15).
- **Resources:** A Mac, to test PRD-A on macOS when somebody works on one.
- **Tools:** The Claude Code plugin system (`claude plugin`), `uv`, `gh`, opencode and cursor.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.10 | 2026-12-26 | PRD-BA added: the first row of the goals names a command that did not exist |
| 0.9 | 2026-12-26 | The program is called `ww` (walter-worker PRD-X) |
| 0.7 | 2026-12-26 | Part on setup of the terminal added: PRD-AN to PRD-AU |
| 0.8 | 2026-12-26 | PRD-AV to PRD-AZ added: built since 2026-12-12 without a requirement (cicidi/agent-job-tracker#30) |
| 0.6 | 2026-12-26 | Links to deleted documents name their path and commit instead (walter-worker ARD-L) |
| 0.5 | 2026-12-25 | Part on the health check added: PRD-AB to PRD-AM |
| 0.4 | 2026-12-25 | Eight requirements of the settings part moved to other features (parent ARD-C) |
| 0.3 | 2026-12-25 | Part on settings and switches added: PRD-Q to PRD-AA |
| 0.2 | 2026-12-15 | After the spec review: PRD-P added; PRD-A, D, H, I, L, O rewritten; Out of Scope extended; line counts corrected |
| 0.1 | 2026-12-15 | First draft from the planning map `cicidi/agent-job-tracker#62` |
| 0.10.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.11.0 | 2026-12-28 | PRD-AX: off means that opencode is not checked and gets no context either (cicidi/walter-worker#273) |
| 0.11.1 | 2026-12-28 | The list of parts names PRD-BC |
| 0.11.2 | 2026-12-28 | The list of parts names PRD-BD |
| 0.12.0 | 2026-12-28 | Part on the data of an older install added: PRD-BE to PRD-BH (cicidi/walter-worker#300) |
| 0.13.0 | 2026-12-28 | PRD-F: a clone with the user's own work stays |
| 0.13.1 | 2026-12-28 | PRD-L: the private file gets a new name (cicidi/walter-worker#286) |
| 0.14.0 | 2027-01-01 | Limits: git 2.38 or later |
| 0.14.1 | 2027-01-02 | The list of parts names PRD-BI |
