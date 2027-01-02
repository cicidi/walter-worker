---
feature: claude-status-bar
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Claude Status Bar — PRD

## Overview

Claude Code can show the output of a command under its prompt. walter-worker ships such a command. It shows four rows about the session: where it works, how much it has used, what changed and whether it is on the remote, and which session it is. The owner had used a shell script of their own for this since the summer of 2026; walter-worker's version was written from that script on 2026-12-25 with the Python standard library, so that it is the same on Linux and on a Mac. These requirements were core-cli PRD-N until 2026-12-26.

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| Everything the owner's script showed is there | On the same input both print the same items with the same values (TST-B) |
| It never disturbs the session | It prints within half a second, and on bad input it prints one line and does not fail |
| It is there after an install | On a machine without a status line, `ww setup` switches it on |

## User Stories

- As the owner with many sessions open, I read under the prompt which project and feature this one is, how full its context is and what it has cost.
- As the owner, who forgets which of the open sessions is a lead, I read it in the bar.
- As the owner, I read in the bar whether the work of this branch is committed, pushed, in a pull request and green.
- As a user with a status line of my own, I keep it until I say otherwise.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-A** | The bar shows, in four rows: the project's path, feature, tmux session, user and machine, start time; model, effort, how full the context is, cost, prompts, time, average time of the model for a prompt; branch, lines Claude changed, lines not committed, last commit; session name, session ID, the folder when it is another one, and the installed version. Where the PR mode is checked, the bar shows the mode too. |
| **PRD-H** | The bar always says whether this session is an agent lead, a session that hands work to others or watches a source: `Agent Lead: true` or `Agent Lead: false` ([ARD-D](../decision-history/claude-status-bar-decision-history.md#ard-d)). |
| **PRD-B** | It looks the same on Linux and on a Mac. In a narrow terminal a row continues on the next line, and no item is split. |
| **PRD-C** | For a model that a router put in Claude's place, the cost is worked out from that model's own prices and the context is measured against its own size. |
| **PRD-D** | The user switches the bar on and off with one command. Switching changes only this one setting, after a backup. |
| **PRD-E** | A status line of the user's own is replaced only when the user says so. |
| **PRD-F** | `ww setup` switches the bar on when Claude Code has no status line, and asks when it has another one. |
| **PRD-G** | The bar keeps the figures of the session for the dashboards. |
| **PRD-I** | The bar compares the branch with its copy on the remote: in sync, how many commits to push, how many to pull, or not pushed. It uses what git knows from the last fetch. |
| **PRD-J** | For a remote on GitHub the bar shows the pull request of the branch, with its number and whether it is open, a draft, merged or closed, or that there is none; and of an open one whether its checks passed, failed or run. |
| **PRD-K** | Drawing never waits for the network. GitHub is asked beside it, at most once a minute for one branch, however many sessions show it, and only while one does. |
| **PRD-L** | An answer that is older than ten minutes, or after which a question failed, is gray and shows its age. |
| **PRD-M** | Beside the lines that are not committed the bar shows the number of changed files: staged, changed, and new ones that are not ignored. |
| **PRD-N** | The bar shows how long ago the last commit was, not its date. |
| **PRD-O** | An item that git did not say in time shows `-`. Drawing never makes a commit fail that is made at the same moment. |
| **PRD-P** | A setting switches the questions to GitHub off. Then nothing is sent, and the pull request is not shown. |
| **PRD-Q** | Codex preserves the Claude Code fields, order and visual cues below. Record each difference using [TST-N through TST-P](../../../../install-and-uninstall/test-plan/install-and-uninstall-test-plan-compatibility.md#codex-status-bar-parity). |

## Codex status bar parity (PRD-Q)

Use the Claude Code output of `ww statusline draw` at the same revision as the reference. Compare these logical rows before line wrapping. The field definitions come from PRD-A through PRD-P and [draw_status.draw](../../../../../../src/ww/analytics/draw_status.py).

| Row | Fields in display order |
|---|---|
| Workspace | Project path, feature, Agent Lead, tmux session when present, user and host, start time |
| Usage | Model, effort, context bar and percentage, cost in USD, prompt count, elapsed time, average API time per prompt |
| Repository | Branch, upstream, GitHub PR and checks, WW PR mode, session additions and deletions, local changes and file counts, last commit title and age |
| Session | Session name, session ID, working folder when different from the project, installed WW version |

Keep the icons, labels, units, emphasis, label and value colors, context bar and state-dependent colors. Preserve conditional fields and placeholders. Extra Codex fields such as remaining quota and token counts must leave these fields available. Keep context usage separate from quota, API calls separate from prompts, and session edits separate from worktree changes.

The default Codex footer gives each of the four groups one line. Long path, session, model and branch names can be shortened with an ellipsis. The model can be shortened to leave room for context and cost. Fields that still do not fit are omitted whole. Quotas and additional Codex usage fields follow the shared usage fields. When the host gives the footer fewer than four lines, the visible lines retain their positions and the trailing lines are hidden. The repository line reports when Git confirms that the folder is outside a repository. When the Git lookup fails for another reason, the branch remains unknown.

Prefer host-reported USD. Label a token-based estimate with its price basis, count each response once at its recorded model and applicable input, cache and output rates, and identify partial coverage. Unknown cost must remain distinct from zero. Show the same session after resume or a thread switch.

When a host limits space or data, document the tested version, reproduction and affected fields. Provide and test a full view for overflow. Mark unavailable values explicitly. A fallback does not establish visual parity in the default footer. Report any omitted or reordered item and its reason.

## Out of Scope

- The status bar of tmux: [tmux](../../../../tmux/prd/tmux-prd.md).
- The state of the branch on the cards of the Live page, reviews and comments of the pull request, the names of single checks, and pull requests outside GitHub.
- Choosing or ordering the items. The owner may ask for it later (ui QUES-A).

## Resources Needed

- **Limits:** Claude Code draws the bar again and again while it works, so all calls of git together may take two seconds at most. GitHub allows a user a number of questions an hour, so one branch asks once a minute.
- **Preferences:** the items, signs and colors of the owner's script.
- **Time:** not apply.
- **Resources:** not apply.
- **Tools:** the Python standard library, `git`, `tmux`; `gh` for the pull request, logged in by the user.


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | PRD-A: the path, the PR mode and the installed version, as built on master |
| 0.2.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.3.0 | 2026-12-28 | PRD-H: whether the session is a lead (cicidi/walter-worker#262) |
| 0.4.0 | 2026-12-28 | PRD-I to PRD-P: the branch on the remote and on GitHub, changed files, time since the last commit (cicidi/walter-worker#305) |
| 0.5.0 | 2027-01-01 | PRD-Q defines Codex parity against the Claude Code renderer. |
