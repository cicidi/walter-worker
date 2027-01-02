---
feature: walter-worker
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-27
---

# walter-worker — PRD: feature list

This is a part of the [parent PRD](walter-worker-prd.md). It lists what walter-worker offers its user, one row for each feature. Here a feature is something the user can see or use, not the unit of work that `ww feature` manages.

## Overview

The specifications are ordered by area, and an area holds many requirements, so a reader could not see in one place what walter-worker can do. This list is that place. The `README.md` of the repository shows the same rows with the pictures. What a feature must do exactly is in the document of its area.

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| A newcomer sees what walter-worker does without reading a specification | The README has every feature of this list, with a picture |
| The list stays complete | A test fails when an area has no feature in the list, or a feature has no picture |

## User Stories

- As somebody who finds the repository, I want to see what it can do, with pictures, so that I can decide whether to install it.
- As the owner, I want each finished feature to appear in the list, so that I do not have to remember what is there.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-Y** | The list below names every feature of walter-worker that a user can see or use, and the README shows the same names, sentences and pictures. The pull request that completes a feature adds its row and its picture to both ([ARD-R](../decision-history/walter-worker-decision-history.md#ard-r)). |
| **PRD-Z** | A picture shows the real program with made-up data and nothing of a real user. One command draws the pictures again (design [DSGN-J](../design/walter-worker-design-dev-tooling.md)). |

### The list

| Feature | What it does | Area | Picture |
|---|---|---|---|
| **Setup in one command** | Installs and configures tmux, its plugins and the status bar. It shows every step first and takes its work out again; `ww check` says later whether all still works. | [install-and-uninstall](../../install-and-uninstall/prd/install-and-uninstall-prd.md) | [setup](../../../../pic/features/setup.png) |
| **tmux sessions that come back** | One tmux session for each checkout, with the folder and the number of waiting sessions in the bar. After a restart the windows are back, each with the command that resumes its Claude session. | [tmux](../../tmux/prd/tmux-prd.md) | [tmux](../../../../pic/features/tmux.png) |
| **Project catalog and one settings file** | Your projects with their folders, owners and dependencies, and every setting with its value and where it came from. | [core-cli](../../core-cli/prd/core-cli-prd.md) | [settings](../../../../pic/features/settings.png) |
| **Features** | A piece of work has a name, a worktree, a branch and documents. A new session is told what they are, the latest decisions and the last handoff. | [feature-system](../../feature-system/prd/feature-system-prd.md) | [feature](../../../../pic/features/feature.png) |
| **Edit gate** | Claude cannot change a file in a checkout that has no feature, and is told how to give it one. | [feature-system](../../feature-system/prd/feature-system-prd.md) | [edit-gate](../../../../pic/features/edit-gate.png) |
| **Standing rules** | Sentences every session has to follow, each with a switch. A changed switch reaches every checkout at once. | [feature-system](../../feature-system/prd/feature-system-prd-standing-rules.md) | [standing-rules](../../../../pic/features/standing-rules.png) |
| **Claude status bar** | Project, feature, model, context, cost, branch, its pull request with its checks, and PR mode under the prompt of Claude Code, and whether the session is an agent lead. | [claude-status-bar](../../ui/features/claude-status-bar/prd/claude-status-bar-prd.md) | [status-bar](../../../../pic/features/status-bar.png) |
| **Live page** | Every running session on one page in the browser: what it does, which ones wait for you, and buttons to answer them. | [web-dashboard](../../ui/features/web-dashboard/prd/web-dashboard-prd.md) | [live-page](../../../../pic/features/live-page.png) |
| **Recorded sessions and their use** | Prompts, tool calls, tokens and cost of every session, recorded on this machine: when you work, what fails, what it costs. | [analytics-listener](../../analytics-listener/prd/analytics-listener-prd.md) | [overview](../../../../pic/features/overview.png) |
| **Session history and search** | Find an earlier session by the words said in it, and get the command that resumes it. | [web-dashboard](../../ui/features/web-dashboard/prd/web-dashboard-prd-session-search.md) | [session-history](../../../../pic/features/session-history.png) |
| **Dashboard in the terminal** | The pages and actions of the web dashboard, without a server or a browser. | [terminal-dashboard](../../ui/features/terminal-dashboard/prd/terminal-dashboard-prd.md) | [terminal-dashboard](../../../../pic/features/terminal-dashboard.png) |
| **Memory across sessions** | Lessons are taken from each session, kept on this machine and found again by their meaning. The page shows whether they are used. | [memory-platform](../../memory-platform/prd/memory-platform-prd.md) | [memory](../../../../pic/features/memory.png) |
| **A lead and its team** | One session leads a feature: it knows where the feature stands and which sessions worked on it, gives tasks of the plan to teammates, and can watch the issues of a repository. | [walter-worker-swarm](../../walter-worker-swarm/prd/walter-worker-swarm-prd.md) | [lead](../../../../pic/features/lead.png) |
| **Claude Code and Codex side by side** | Codex gets the same rules, edit gate, records, Live page and memory. The tasks on the tracker say which agent has each, and a lead can give one of them to the other agent. | [agents beside Claude Code](walter-worker-prd-other-agents.md) | [tasks](../../../../pic/features/tasks.png) |
| **Ask another model** | One text goes to one or more models of Claude Code, Codex and OpenCode, on the logins you have. They see the text and nothing else of yours, and each answer becomes a file. What was asked and what came of it stays on record (`ww session asked`, `ww session asked-note`). A team of models can work on one document: `ww team start` checks that the author is not its own critic, `ww team ask` sends a text to a role, and `ww team blind` and `ww team reveal` let the best of several answers be chosen without the names of their writers. | [walter-worker-swarm](../../walter-worker-swarm/prd/walter-worker-swarm-prd-asking-models.md) | [ask](../../../../pic/features/ask.png) |
| **Unattended review** | A look through a project's requirements, design and tests that writes down what it found, once or in a loop. | [autoworker](../../autoworker/prd/autoworker-prd.md) | [review-loop](../../../../pic/features/review-loop.png) |

## Out of Scope

- What a feature must do in detail: the PRD of its area.
- Features that are planned and not built.

## Resources Needed

- **Limits:** the repository is public, so a picture holds no data of a real user (PRD-W of the [part on developer tooling](walter-worker-prd-dev-tooling.md)).
- **Preferences:** not apply.
- **Time:** not apply; the owner set no date.
- **Resources:** not apply.
- **Tools:** Playwright with Chromium, and tmux, to draw the pictures.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-27 | PRD-Y, PRD-Z and the list (cicidi/walter-worker#253) |
| 0.1.1 | 2026-12-28 | Claude status bar: whether the session is a lead (cicidi/walter-worker#262) |
| 0.2.0 | 2026-12-28 | Claude Code and Codex side by side (cicidi/walter-worker#251, cicidi/walter-worker#252) |
| 0.3.0 | 2026-12-28 | Ask another model (cicidi/walter-worker#272) |
| 0.3.1 | 2026-12-28 | Claude status bar: the pull request and its checks (cicidi/walter-worker#305) |
| 0.4.0 | 2026-12-28 | Ask another model: the record of what was asked (cicidi/walter-worker#277) |
| 0.5.0 | 2027-01-02 | Ask another model: a team of models, `ww team start`, `ask`, `blind` and `reveal` (cicidi/walter-worker#279) |
