---
feature: web-dashboard
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Web Dashboard — Design: live sessions

This is a part of the [web dashboard](web-dashboard-design.md). Requirements are in the [PRD](../prd/web-dashboard-prd-live-sessions.md). Decisions are in the [decision history](../decision-history/web-dashboard-decision-history-02-live-sessions.md). Terms used across walter-worker are in the [glossary](../../../../walter-worker/design/walter-worker-design.md#glossary).

**Identifiers are those of the whole dashboard.** They kept their letters when the documents were split and moved (ARD-DO, ARD-DV), so they are not consecutive here. Which part holds which is in the [entry design](web-dashboard-design.md#dsgn-dw).

## Problem Statement

The owner runs many Claude Code sessions at once, each in a tmux window, and had to open the windows one by one to learn which session is working, is waiting, or is finished.

## Solution

Hooks write one small state file per session, and the Live page follows these files. The parts hold the detail.

| Part | Holds |
|---|---|
| [board](web-dashboard-design-live-board.md) | Where the live data comes from, the states, the feature and its spec progress, the files, the status line: DSGN-CB to DSGN-CM, DSGN-CQ, DSGN-CR, DSGN-CX |
| [cards](web-dashboard-design-live-cards.md) | How a card looks, folds and moves: DSGN-CZ to DSGN-DD |
| [answers](web-dashboard-design-live-answers.md) | How an answer reaches a waiting session: DSGN-DE to DSGN-DL |

## User Stories

The user stories are in the [PRD](../prd/web-dashboard-prd-live-sessions.md#user-stories).

## Implementation Decisions

A session has four states (ARD-CC). Progress is read from the documents in the session's own checkout, not from published pages (ARD-CE). An answer is taken only from a browser on the machine the sessions run on (ARD-DD).

## Design

DSGN-F and DSGN-J are the first design, from 2026-12-12, of the status line's figures and of the live state. DSGN-CX and DSGN-CB in the board part say how they are built.

### DSGN-F — Status line fields

The status line is the block of text Claude Code prints under the prompt. Claude Code runs a command the user configures, hands it a JSON document that describes the session on standard input, and prints whatever the command writes. On this machine the command is the owner's script `~/.claude/statusline-command.sh`, which prints four lines. That script is not part of walter-worker: no file under `setup/` or `src/` refers to it at `a9ea197`.

The owner first asked for all fields in the table below. What has been built since is in the live part, [DSGN-CX](web-dashboard-design-live-board.md#dsgn-cx); where the two differ, that one holds. The middle column says where the status line gets the value. The last column says whether the analytics database already has it.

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

The script that has the data is outside walter-worker, so walter-worker ships the program that stores the snapshot, and the owner's script calls it. The status line recomputes cost with its own price table for models that are not Claude models, so its number can differ from the database's. The page shows the status line's number (ARD-CN).

### DSGN-J — Live state

The state is built. How it is decided now is in the part [live sessions](web-dashboard-design-live-board.md), DSGN-CB and DSGN-CC. The table and the limits below are the proposal it was built from; where they differ, the live part holds.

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

The state has three known limits. First, no event fires when a terminal is killed or the machine restarts, so a record can say "working" for ever. A record whose last event is older than a limit is shown as "unknown" with its age; the limit, and how often the page asks for fresh states, were open then and have since been answered (QUES-O). Second, after the user allows a tool, no event fires until the tool finishes, so a long tool run can still show "waiting". This is an inference from the order of the events and was not measured. Third, an OpenCode session fires no Claude Code hook; walter-worker's plugin inside OpenCode writes its record instead ([DSGN-EH](web-dashboard-design-live-opencode.md#dsgn-eh)). A Codex session fires them and shows one ([analytics listener](../../../../analytics-listener/design/analytics-listener-design.md) DSGN-H). When it waits, its screen is read too, because Codex tells nothing of an approval that was answered in the terminal ([DSGN-EG](web-dashboard-design-live-answers.md#dsgn-eg)).

The existing `closed_at` value must not be used as the state. The `Stop` script writes the `closed` time at the end of every turn, not at the end of the session (`analytics/hooks/on-stop.sh`), so a running session already has one; session `b433a4a3` had a `closed_at` of 2026-12-13T01:59:57Z while it was still in use.

Writing the state record follows the rule the existing hook scripts state for themselves: a hook never fails and never prints, so it cannot get in the way of the session.

### Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| Who writes the status line snapshot, since the status line script is outside walter-worker | 人决定 | ARD-CN |
| When a live state is too old to trust, since no event fires when a terminal is killed | AI 查完人决定 | QUES-O |

## Testing Decisions

The pages are tested in a real browser against known data, and the server with the test client, as the [dashboard design](web-dashboard-design.md#dsgn-cp) says. The cases are in the [test plan](../test-plan/web-dashboard-test-plan-live-sessions.md) and its two parts.

## Out of Scope

What this part leaves out is in the [PRD](../prd/web-dashboard-prd-live-sessions.md#out-of-scope) and in its [part on answers](../prd/web-dashboard-prd-live-answers.md#out-of-scope).

## Further Notes

Which clause is built, and since when, is in the [implementation plan](../impl-plan/web-dashboard-impl-plan-02-live-sessions.md) and its two parts.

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

<a id="dsgn-ef"></a>

### DSGN-EF — How sessions relate

The table `session_relations` holds two session ids, the kind of relation, since when it holds, and how it is known: `roster`, `feature` or `command`. A pair is stored once for each kind. For a parent the first id is the one that started the other, for an adversarial pair the one that argues, and for siblings the smaller id.

| Kind | Where it comes from |
|---|---|
| parent | The roster: a teammate and its lead ([walter-worker-swarm DSGN-G](../../../../walter-worker-swarm/design/walter-worker-swarm-design.md)) |
| sibling | Two sessions that worked on one feature and were at work at the same time, and neither is the parent of the other; those of one team are siblings too, at whatever time they ran |
| adversarial | Written by whoever starts the review: `ww session relate <id> --against <id>`, or `--against-writer <file>` when the reviewer knows only the file. It is never guessed |

**One feature.** The features of a session are those of the files it changed, from the log of the feature gate (`edits.jsonl`). A session that changed nothing has none, so it is a sibling only through its team. The feature that old hooks stored in `sessions.feature` counts as well.

**At work at the same time.** The start and the end of a session do not tell this, because some sessions stay open for days. The times of its messages and calls form stretches, and a pause of more than 30 minutes ends a stretch, as in the active minutes. Two sessions are siblings when a stretch of one overlaps a stretch of the other. So a session that begins when the one before it was cleared is not a sibling of it.

The importer fills the table for the session it stores, and looks only at sessions of the same team or whose start and end overlap. `ww analytics repair` fills it for the old sessions. On a copy of the owner's database of 755 sessions that gave 43 parents and 166 siblings on 2026-12-26.

The two ids need not be in the database: a review is written down when it starts, before its first answer. The command takes a whole id for that reason, or the first 8 characters or more of a stored one.

A skill that reviews a file does not know which session wrote it. With `--against-writer <file>` the command takes the session that wrote or edited the file last, from the table `file_ops`. When that is the reviewer itself, or nobody is recorded, it says so, stores nothing and ends without an error, so a review never stops at it. In `the-super-lab` the skill devil-advocate runs it with the id that Claude Code gives in `CLAUDE_CODE_SESSION_ID`. The skill spec-review does not: it checks a document against a standard and argues against no session.

A subagent inside a session is not a session. No page draws the relations. This clause covers PRD-GC.

## Open Questions

They are in the [entry design](web-dashboard-design.md#open-questions).

## Reversibility

The state files are written anew by the hooks and can be deleted. An answer sent to a session cannot be taken back.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created as the entry of the sub-feature (ARD-DO). DSGN-F and DSGN-J came from the part on the session page; the open questions came from the analytics-dashboard design |
| 0.2 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.3 | 2026-12-26 | DSGN-EF added: relations between sessions (PRD-GC) |
| 0.4 | 2026-12-26 | DSGN-EF: how one feature and one time are decided, the direction of a pair, a pair once for each kind, and ids that are not stored yet |
| 0.4.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.5.0 | 2026-12-27 | DSGN-EF: a review of a file is joined to the session that wrote it last |
| 0.6.0 | 2026-12-28 | DSGN-J: a session of Codex shows its state |
| 0.6.1 | 2026-12-28 | DSGN-J: the waiting state of a Codex session is checked against its screen (DSGN-EG) |
| 0.6.2 | 2026-12-28 | DSGN-J: a session of OpenCode shows its state (cicidi/walter-worker#273) |
