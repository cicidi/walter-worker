---
feature: live-sessions
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Live Sessions — Design

This is a sub-feature of the [analytics dashboard](../../../design/analytics-dashboard-design.md). Requirements are in the [PRD](../prd/live-sessions-prd.md). Decisions are in the [decision history](../decision-history/live-sessions-decision-history.md). Terms used across walter-worker are in the [glossary](../../../../walter-worker/design/walter-worker-design.md#glossary).

**Identifiers are those of the whole analytics dashboard.** They kept their letters when the documents were split (ARD-DO), so they are not in a row here. Which sub-feature holds which is in the [dashboard design](../../../design/analytics-dashboard-design.md#dsgn-dw).

## Problem Statement

The owner runs many Claude Code sessions at once, each in a tmux window, and had to open the windows one by one to learn which session works, waits, or is finished.

## Solution

Hooks write one small state file per session, and the Live page follows these files. The parts hold the detail.

| Part | Holds |
|---|---|
| [board](live-sessions-design-board.md) | Where the live data comes from, the states, the feature and its spec progress, the files, the status line: DSGN-CB to DSGN-CM, DSGN-CQ, DSGN-CR, DSGN-CX |
| [cards](live-sessions-design-cards.md) | How a card looks, folds and moves: DSGN-CZ to DSGN-DD |
| [answers](live-sessions-design-answers.md) | How an answer reaches a waiting session: DSGN-DE to DSGN-DL |

## User Stories

The user stories are in the [PRD](../prd/live-sessions-prd.md#user-stories).

## Implementation Decisions

A session has four states (ARD-CC). Progress is read from the documents in the session's own checkout, not from published pages (ARD-CE). An answer is taken only from a browser on the machine the sessions run on (ARD-DD).

## Design

DSGN-F and DSGN-J are the first design of the status line's figures and of the live state, of 2026-12-12. DSGN-CX and DSGN-CB in the board part say how they are built.

### DSGN-F — Status line fields

The status line is the block of text Claude Code prints under the prompt. Claude Code runs a command the user configures, hands it a JSON document that describes the session on standard input, and prints whatever the command writes. On this machine the command is the owner's script `~/.claude/statusline-command.sh`, which prints four lines. That script is not part of walter-worker: no file under `setup/` or `src/` refers to it at `a9ea197`.

The owner first asked for all fields in the table below. What is built since is in the live part, [DSGN-CX](live-sessions-design-board.md#dsgn-cx); where this clause differs, that one holds. The middle column says where the status line gets the value. The last column says whether the analytics database already has it.

| Field | Where the status line gets it | In the database today |
|---|---|---|
| Project and folder | The session's working folder and its git root | Yes: `sessions.project`, `sessions.cwd` |
| Feature | The `CLAUDE.local.md` of the folder or its git root | Yes: `sessions.feature` |
| Branch | `git rev-parse` in the folder | Yes: `sessions.branch`, as it was at import |
| Model | The JSON document | Yes: `sessions.model` |
| Start time and elapsed time | The JSON document and a counter file the script keeps | Yes: `sessions.created_at`; duration is filled for 267 of 472 sessions |
| Turns | A counter file the script keeps | Filled for 383 of 472 sessions (`session_stats.turn_count`) |
| Cost | The JSON document, recomputed by the script for models that are not Claude models | Filled for 121 of 472 sessions; the column is an integer (QUES-C) |
| tmux session name | `tmux display-message -p '#S'` | No |
| User and host | The operating system | No |
| Effort level | The JSON document | No |
| Context use | The JSON document, as a share of the model's context window | No |
| Average API time | The JSON document | No |
| Lines changed by Claude | The JSON document | No |
| Uncommitted changes and last commit | `git diff --shortstat` and `git log -1` in the folder | No |
| Session name and id | The JSON document | The id only |

The fields in the lower half exist only while the status line script runs. To show them the dashboard needs a snapshot: one record per session that holds the latest value of every field in the table and the time it was written. The snapshot is replaced each time the status line is drawn, and the last one is kept after the session ends. The page reads a session's fields from its snapshot when one exists and from the database otherwise.

Three rules bound the snapshot. Writing it must not slow the status line or print anything, because Claude Code shows whatever the command prints. A field with no snapshot and no database value is shown as missing, not as zero (PRD-E). An OpenCode session has no status line, so it shows only the fields the database has.

The script that has the data is outside walter-worker, so walter-worker ships the program that stores the snapshot, and the owner's script calls it. The status line recomputes cost with its own price table for models that are not Claude models, so its number can differ from the database's. The page shows the status line's (ARD-CN).

### DSGN-J — Live state

The state is built. How it is decided now is in the part [live sessions](live-sessions-design-board.md), DSGN-CB and DSGN-CC. The table and the limits below are the proposal it was built from; where they differ, the live part holds.

Claude Code gives no state value to read: the JSON document it hands the status line has no such field among those the owner's script reads. It does run hook commands at the moments a state changes, and seven of those events already call walter-worker scripts (`~/.claude/settings.json`, read 2026-12-12). The state is therefore derived from the most recent event (PRD-L, ARD-J).

| Event | Meaning | State after it |
|---|---|---|
| `SessionStart` | The session opened | idle |
| `UserPromptSubmit` | The user sent a prompt | working |
| `PreToolUse`, `PostToolUse` | Claude is about to run a tool, or just ran one | working |
| `Notification`, while working | Claude needs the user, for example to allow a tool | waiting |
| `Notification`, while idle | A reminder that Claude is still at the prompt | idle (unchanged) |
| `Stop` | Claude finished its turn | idle |
| `SessionEnd` | The session closed | ended |

Each event replaces a small state record for the session: the state, the time the state began, the time of the last event, the tmux session name, and the folder. The page shows the state, how long the session has been in it, and the tmux session name, so the user can tell which terminal to go to.

The state has three known limits. First, no event fires when a terminal is killed or the machine restarts, so a record can say "working" for ever. A record whose last event is older than a limit is shown as "unknown" with its age; the limit, and how often the page asks for fresh states, were open then and are answered (QUES-O). Second, after the user allows a tool, no event fires until the tool finishes, so a long tool run can still show "waiting". This is an inference from the order of the events and was not measured. Third, an OpenCode session fires no Claude Code hook, so it shows no state.

The existing `closed_at` value must not be used as the state. The `Stop` script writes the `closed` time at the end of every turn, not at the end of the session (`analytics/hooks/on-stop.sh`), so a running session already has one; session `b433a4a3` had a `closed_at` of 2026-12-13T01:59:57Z while it was still in use.

Writing the state record follows the rule the existing hook scripts state for themselves: a hook never fails and never prints, so it cannot get in the way of the session.

### Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| Who writes the status line snapshot, since the status line script is outside walter-worker | 人决定 | ARD-CN |
| When a live state is too old to trust, since no event fires when a terminal is killed | AI 查完人决定 | QUES-O |

## Testing Decisions

The pages are tested in a real browser against known data, and the server with the test client, as the [dashboard design](../../../design/analytics-dashboard-design.md#dsgn-cp) says. The cases are in the [test plan](../test-plan/live-sessions-test-plan.md) and its two parts.

## Out of Scope

What the sub-feature leaves out is in the [PRD](../prd/live-sessions-prd.md#out-of-scope) and in its [part on answers](../prd/live-sessions-prd-answers.md#out-of-scope).

## Further Notes

Which clause is built, and since when, is in the [implementation plan](../impl-plan/live-sessions-impl-plan.md) and its two parts.

## Alternatives Considered

Reading the state from `closed_at` in the database was rejected, because it is written at the end of every turn (ARD-J). Finding the answers of a text question with a model was rejected (ARD-DC).

## Drawbacks

The state depends on the hooks and on the look of Claude Code's dialogs, so a new version of Claude Code can break the reading of a dialog (DSGN-DF).

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| An answer reaches the wrong question | The server compares the question with the one the page showed and refuses when they differ (DSGN-DH) |
| Another machine types into a session | An answer is taken only from this machine (DSGN-DI) |
| A killed terminal leaves a stale state | A state too old to trust is shown as unknown, and the running list is asked (DSGN-CB, DSGN-CC) |

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-K | The status line script is outside walter-worker. Who writes the snapshot of its fields? | Answered by the owner on 2026-12-14: the figures go to the dashboard in real time (ARD-CN). The owner's script hands them to `status_line.py` (DSGN-CX). | cicidi | no |
| QUES-O | After how long without a hook event is a state shown as unknown, and how often does the page refresh states? | Answered: after 30 minutes, and every three seconds (DSGN-CB, DSGN-CC). | cicidi | no |
| QUES-Q | The status line and the database can give different costs for one session. Which does the page show? | Answered by the owner on 2026-12-14: the status line's; the database's is the older one (ARD-CN). | cicidi | no |
| QUES-CA | Does the spec a session edited last name its feature, before the folder's marker? | Yes (DSGN-CH). Told to the owner on 2026-12-14, who did not object. | cicidi | no |
| QUES-CB | Are the words that make a session ready the right ones? | Yes, until a wrong one is seen (DSGN-CD). Told to the owner on 2026-12-14, who did not object. | cicidi | no |
| QUES-CC | Should the context share count to the point of compaction, not to the full window? | No, as in the status line (DSGN-CG). Told to the owner on 2026-12-14, who did not object. | cicidi | no |
| QUES-CD | How large is the context window of models other than Opus 5 and Fable 5? | Closed 2026-12-14: the status line gives the window of every model (DSGN-CX). UNKNOWN only for a session without its figures; tokens are shown there (DSGN-CG). | cicidi | no |
| QUES-CE | Does the spec standard take the status line and the Result column of DSGN-CL? | Closed 2026-12-14: the standard has both (`skills/spec-organize/SPEC-STANDARD.md` in `the-super-lab`, its ARD-CY), and `spec-write`, `implement`, and `auto-tdd` follow it. Every form it names was read right by the dashboard. | cicidi | no |
| QUES-CH | Should the line count of the rule files include the files in the folders above the checkout, which Claude Code also loads? | Answered by the owner on 2026-12-14: only the `CLAUDE.local.md` of the checkout counts (ARD-CQ). | cicidi | no |
| QUES-CK | Is the glide of DSGN-DA right: 1.4 s, an arc, three fading outlines? | Built so in PR #124 by the AI's choice; not yet judged by the owner. | cicidi | no |
| QUES-CL | Does the file panel of DSGN-CR come in the right way? The owner said "from left to right"; it drifts in from the right edge. | Built so by the AI's reading (ARD-DA). | cicidi | no |
| QUES-CM | Should the card read a dialog from the pane's screen, as DSGN-DF does, rather than from the hooks only? | Yes, by the AI's choice: a permission prompt is in no hook. | cicidi | no |

## Reversibility

The state files are written anew by the hooks and can be deleted. An answer sent to a session cannot be taken back.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created as the entry of the sub-feature (ARD-DO). DSGN-F and DSGN-J came from the part on the session page; the open questions came from the analytics-dashboard design |
