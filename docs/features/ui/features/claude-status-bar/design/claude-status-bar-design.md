---
feature: claude-status-bar
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Claude Status Bar — Design

How walter-worker meets the [PRD](../prd/claude-status-bar-prd.md). Decisions are in the [decision history](../decision-history/claude-status-bar-decision-history.md). DSGN-A was core-cli DSGN-J until 2026-12-26.

## Problem Statement

The owner's bar was a shell script in `~/.claude/`, under no version control. It used `stat -c` and `date -d`, which a Mac does not have, and it would have to be copied to every machine by hand.

## Solution

The program `coworker` draws the bar itself. `coworker setup` switches it on during installation.

## User Stories

In the [PRD](../prd/claude-status-bar-prd.md#user-stories).

## Implementation Decisions

ARD-A and ARD-B in the [decision history](../decision-history/claude-status-bar-decision-history.md).

## Design

<a id="dsgn-a"></a>

### DSGN-A — `coworker statusline`

Claude Code runs the command in the setting `statusLine` and shows what it prints under the prompt. `coworker statusline on` sets that to `~/.coworker/bin/coworker statusline draw`, after a backup of `settings.json`. A status line of the user's own is kept, unless `--replace` is given. `off` takes the setting away again, and only when it is this one. `on` changes nothing when `~/.coworker/bin/coworker` is not there. This meets PRD-D and PRD-E.

`draw` (`src/coworker/analytics/draw_status.py`) prints the four rows of PRD-A. It uses the Python standard library, `git` and `tmux`, and sends nothing. All calls of git together take at most two seconds. On an error it prints one line with the kind of error, and never fails. An item that does not fit goes to the next line whole (PRD-B).

Two figures differ from what Claude Code reports, for a session whose model was put in Claude's place by a router (PRD-C). The cost is worked out from the tokens in the transcript and the price of each model, and the context is measured against that model's own size. The prices are a table in the file, taken from the owner's script on 2026-12-25; they are not looked up, so they can be out of date.

`draw` also keeps the figures for the dashboards (PRD-G; web dashboard DSGN-CX). A user with a status line of their own can go on handing the same document to `coworker statusline`, which prints nothing. `coworker purge` asks for `coworker statusline off` first, because it deletes the command the setting runs.

<a id="dsgn-b"></a>

### DSGN-B — Switched on by `coworker setup`

`coworker setup` ([install-and-uninstall DSGN-S](../../../../install-and-uninstall/design/install-and-uninstall-design-setup.md#dsgn-s)) looks at the setting `statusLine`:

| What is set | What setup does |
|---|---|
| nothing | switches the bar on |
| this bar | nothing |
| another command | says which, and asks whether to replace it; with `--yes` alone it is kept |

Setup keeps the replaced setting, and `coworker setup --remove` puts that one value back. `coworker restore statusline-on` is the other way; it brings back the whole `settings.json` of that moment, with every other change made since undone. This meets PRD-F.

<a id="dsgn-c"></a>

### DSGN-C — Compared with the owner's script

Both were given the same input on 2026-12-26, in a temporary home folder. The four rows held the same items with the same values. Two labels differ: the script says `github_change` and `last_commited`, the program says `local_change` and `last_commit`, because the lines counted are not on GitHub yet and "commited" is a misspelling. The script also ran `ccusage` every two minutes and used nothing of its answer; the program does not.

### Sub-problem ownership (子问题归属)

| Sub-problem | Owner | Evidence |
|---|---|---|
| Which items the bar shows | 人决定 | the owner's script, ARD-A |
| Whether an install may switch it on | AI 查完人决定 | ARD-B |
| Whether nothing of the script is lost | AI 查 | DSGN-C |

## Testing Decisions

The drawing, the counting and the switching are tested with prepared input and a temporary home folder. The comparison with the owner's script is by hand, because the script is not in the repository.

## Out of Scope

As in the [PRD](../prd/claude-status-bar-prd.md#out-of-scope).

## Further Notes

The file `~/.claude/turn-counter-<session>.json` was the script's; the program counts in `~/.coworker/analytics/status/<session>.turns`.

## Alternatives Considered

Shipping the shell script as it was: rejected, because of the commands a Mac lacks and its three hard-wired paths.

## Drawbacks

The prices of routed models are a table that someone has to keep.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Claude Code changes the document it hands over | A missing figure is shown as `?` or left out; the bar never fails |

## Open Questions

None. What to improve is ui QUES-A.

## Reversibility

`coworker statusline off`, or `coworker setup --remove` for the setting from before.


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | How the setting from before comes back |
