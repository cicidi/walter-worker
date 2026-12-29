---
feature: walter-worker-swarm
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# walter-worker Swarm — PRD: the record of asked models

This is a part of the [PRD](walter-worker-swarm-prd.md). It says what walter-worker keeps of each call of `ww ask`, and how the owner sees the models that a session asked (cicidi/walter-worker#277). The test plan is written from this page and the [decision history](../decision-history/walter-worker-swarm-decision-history.md) alone, as for [asking other models](../decision-history/walter-worker-swarm-decision-history.md#ard-ap), so everything a test can observe stands here. How it is built is in the [design](../design/walter-worker-swarm-design-call-record.md).

## Overview

With `ww ask` a session sends a text to other models and works on while they answer ([PRD-AL](walter-worker-swarm-prd-asking-models.md)). An answer can take minutes. During that time the owner sees nothing of it on the Live page, and afterwards the only trace is `facts.json` in a folder that the session chose and may delete. Nobody can say later which model found the real mistakes.

This part adds two things. The card of a session lists the models that it asked, with how long each has run and how it ended. And each call leaves a record that can be read as data, to which can be added what came of the answer.

These words are used throughout. Tool, seat and team are explained in the [part on asking other models](walter-worker-swarm-prd-asking-models.md#overview).

- A **call** is one `ww ask` that sends, or would send, a text. It asks one or more seats.
- The **caller** is the session that ran the command. It is one of Claude Code, Codex or OpenCode, or there is none.
- The **record** is what walter-worker keeps about a call.
- The **labels** of a call are three short texts from the caller: the role that the asked models have, the team, and what the text is about.
- The **card** is the box of one session on the Live page of the web dashboard and in `ww dashboard`, its terminal version. A folded card shows the short form, an open one everything.

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| The owner sees which models work for a session without opening anything | While a call runs, its models stand on the folded card within 10 seconds, on the web page and in the terminal |
| A failed model is noticed | Its line says "failed" and why in a few words, also when no text was sent |
| Later it can be compared which model did which role well | The command of PRD-BL gives role, model, time, tokens and what came of the answer for each asked seat |
| The record costs the call nothing | In every case of PRD-BI the call ends with the same code and the same answers as without a record |

## User Stories

- As the owner, I want to see on a session's card that three critics are at work and one has failed, so that I do not wonder why the session is quiet.
- As the owner, I want to know after some weeks which model raised points that were accepted, so that I can choose the seats of a team.
- As a session that asked a critic, I want to note how many of its points I accepted, so that this is not lost with my conversation.

## Functional Requirements

Each requirement is one section. The line **Met when** says what must be seen for it to count as met.

### PRD-BD — Every call leaves a record

`ww ask` writes the record itself, without being asked, for each call that reaches the end of the check. That includes a call of which no seat passed the check, so that "switched off" and "not logged in" are seen too. There is no option and no setting that leaves the record out. A session that may write into the user's home folder could still delete its record afterwards.

These leave no record, because nothing was asked: a refusal (exit code 2 in stage 1, or the second call for one folder), `ww ask --check`, a call that is ended during the check, and a call that Codex's sandbox stopped. The last one is started again outside the sandbox, and that second call has its record.

Three new options give the labels: `--role`, `--team` and `--about`. Each can be left out. They hold for all seats of the call; a caller that asks two seats in two roles makes two calls. `--role` and `--team` take at most 40 characters and `--about` at most 200. An empty or longer label, or one with a line end or another control character, is refused with code 2 before anything is checked. walter-worker does not compare a label with anything: a team that is in no setting is no error. With `--check` the labels change nothing. The form that Codex may run without a question, `ww ask --from-codex` ([PRD-BC](walter-worker-swarm-prd-asking-models.md)), takes the labels too.

`facts.json` gets one more field, `call`, with the id of the call. The id begins with the time in UTC and ends with six random characters, for example `20261228T141502Z-3fa9c1`.

**Met when** a call with three seats, of which one fails the check and one fails later, has a record with three seats and the right end for each; when a call without a good seat has one too, although it makes no folder; and when each case that leaves no record leaves none.

### PRD-BE — What is kept and what is not

Kept for a call: its id, the caller's tool and session id, the labels, and the time it began. Kept for each seat of it: the seat's name, tool, provider, the model asked, the model that answered, the level, the state, the time it ended, the seconds, the tokens read and written, and for a failed seat the reason as one of the words of PRD-BH. A value that the tool does not give is empty, never a guess.

Not kept: the text that was sent, the answer, any part of either, the words of a tool or a service about a failure, the names of the input file and the output folder, and the places that were replaced in the text. A key can stand only in what is not kept, or in a label; a label goes through the same rules for keys as the text ([PRD-AQ](walter-worker-swarm-prd-asking-models.md)). The text and the answers stay where the caller put them. Only the user of the machine can read the record files.

The words of a failure are left out because a service can repeat a piece of the text in its message. They stand in `facts.json` as before.

The label `--about` is the one free text. Whatever the caller writes there is kept, so it names the document and does not describe it.

**Met when** a word that stands in the text, in the answer, in the name of the output folder and in the error message of the service is found neither in the record nor in the database, and a key in `--about` is not found there either.

### PRD-BF — Which session a call belongs to

| Where the command runs | The caller |
|---|---|
| A session of Claude Code | That session |
| A subagent of Claude Code | The main session that started it |
| A teammate of Claude Code in a pane of its own | The teammate, which has a card of its own |
| A session of Codex | That session |
| An agent that a session of Codex started | The main session |
| A session of OpenCode with walter-worker's plugin | That session; for an agent that it started, the main session |
| A session of OpenCode without the plugin | None |
| A plain terminal, a script, a scheduled job | None |

One tool can start another, and a command then finds the names of both. The caller is the one that is nearer to the command: when a session of Claude Code runs `codex exec` and that Codex runs `ww ask`, the caller is the session of Codex. When this cannot be found out, Codex counts before OpenCode, and OpenCode before Claude Code.

A call without a caller is recorded like any other. It stands on no card, and the command of PRD-BL prints it.

Several calls of one session at the same time are separate records and separate lines.

**Met when** each row of the table gives the caller named there, and a call from a shell that has the names of two tools gets the nearer one, tried in both orders.

### PRD-BG — The lines on the card

Each asked seat is one line on the card of its caller: the tool, the model asked, the role when there is one, and how it stands.

| State | What the line says, for example |
|---|---|
| Running | `codex gpt-6.3-astra · critic · 2m 10s`, and the time counts on each second |
| Done | `codex gpt-6.3-astra · critic · done in 3m 05s` |
| Failed | `opencode glm-5.4 · critic · failed: not logged in` |

- Running seats come first, then the failed ones, then those that are done; within each group the newest call comes first.
- A folded card shows the seats that run and those that ended within the last hour, in at most four lines. When there are more, it shows three and a fourth line with the rest in numbers, such as `and 6 more: 1 running, 5 done`.
- A folded card that waits for the owner shows one line instead, such as `asked models: 2 running, 1 failed`, so that the question and its answers stay in sight.
- An open card shows the seats of the last 48 hours in at most twelve lines, the rest in numbers in the same way.
- The lines stand after what the session does now and before its status block. A card without such a seat looks as before.
- A line never shows the label `--about`, the level or the tokens.
- An asked model gets no card of its own, and it changes neither the state of its caller nor the number of waiting sessions.
- The same lines stand in `ww dashboard`. The colors are those of the states that the dashboard has already.

A new line, and the change of a line, appears within 10 seconds. A session that has no card, for example because it was closed, gets none for this reason; its calls are still printed by the command of PRD-BL.

**Met when**, on the web page and in `ww dashboard`, on a folded and on an open card, one call and four calls at once are shown as above and change to "done" or "failed" by themselves; when a waiting card with four running seats shows one line; and when this was seen by eye on both sample pages.

### PRD-BH — Why a seat failed

The reason is one of these. Nothing else is stored or shown on the card; the full sentence stays in `facts.json` and in the output of `ww ask`.

| Words | When |
|---|---|
| `switched off` | An entry in `ask.off`, or `llm.provider: off` |
| `not logged in` | The check found no login at the provider |
| `tool missing` | The program is not there, is in a place that is not allowed, or cannot be started |
| `no such model` | The model or the level does not exist for this tool, or its version does not know it |
| `not ready` | Any other point of the check |
| `time was up` | The time limit |
| `stopped` | The call was ended from outside, and said so |
| `another model answered` | As in [PRD-AP](walter-worker-swarm-prd-asking-models.md) |
| `answer not saved` | The answer arrived and could not be written |
| `no complete answer` | Everything else that a tool or a service reports, such as a full account or a cut-off answer |
| `broken off` | The call ended without writing an end, for example by the signal KILL or because the machine stopped |

A call that was broken off does not stay "running". The first time that the Live page, `ww dashboard`, the import into the database or the command of PRD-BL reads its record and finds that the process of the call is gone, its open seats are failed with `broken off`, and that moment is taken as their end. A new process that got the same number is not taken for the call.

**Met when** each row is seen once with stand-ins, and a call that is ended with KILL while two seats run is shown as failed on the next reading, also when its number belongs to another process by then.

### PRD-BI — Recording never disturbs the call

- When the record cannot be written, the call goes on. It says once on the error output that this call is not recorded, and why. The exit code, the answers, `facts.json` and the standard output are those of a call with a record.
- The call never waits for the database and never opens it.
- The record is written before the first text is sent, and again when a seat ends. Nobody sees half a record.
- When only a later writing fails, the record keeps its last state, and the call then looks broken off although it was not. `facts.json` has the truth.

**Met when** a call gives the same result in each of these cases: the place of the records is read-only, is a file instead of a folder, or the disk is full; the database is locked for as long as the call runs, or is broken; and when the time from the end of the check to the start of the first program grows by less than 0.1 seconds on the machine of the test.

### PRD-BJ — How long it is kept

A record goes into the analytics database when sessions are imported, after a reply of the caller at the latest when hooks are on. There it stays as long as the database ([analytics listener](../../analytics-listener/prd/analytics-listener-prd.md), PRD-H). The file is removed at an import when its last seat ended more than 48 hours ago and its seats are in the database.

An import that runs twice stores a seat once. `ww analytics repair` keeps what is stored. A seat is stored also when its session is not, or not yet, in the database. A record that cannot be read is left where it is and stops neither the import nor the page.

Nothing leaves the machine.

**Met when** after the import each asked seat is one row; when a second import and a repair change nothing; and when a file whose last seat ended 49 hours ago is gone after the import and one of 47 hours is not.

### PRD-BK — What came of an answer

`ww session asked-note CALL SEAT [--points N] [--accepted N] [--chosen | --not-chosen]` adds to a seat what came of its answer: how many points it raised, how many of them were accepted, and whether its work, such as a test plan, was the one chosen.

- `CALL` is the id of the call, or its last six characters when only one call has them. `SEAT` is the name that was asked.
- At least one of the options is given. A value that is given replaces the one from before, and the others stay.
- Refused with code 2 and a reason, and nothing is stored: an unknown call or seat, a call of which the six characters fit several, a seat that still runs or that failed, a number that is negative, and more points accepted than raised. When only one of the two numbers is given, it is compared with the stored one.
- It can be used at any time after the answer, and from any session or terminal.
- When the database cannot be written, the command says so and ends with 1.

**Met when** the added values are printed by the command of PRD-BL, stay after another import and after a repair, and each refusal leaves the stored values as they were.

### PRD-BL — Reading the records

`ww session asked [SESSION] [--days N] [--json]` prints one line for each asked seat, the newest call first. With `SESSION`, an id or its first 8 characters or more, it prints all that this session asked. Without it, it prints the calls of the last 30 days, or of `--days`, those without a caller included.

`--json` prints a list with one object for each seat. The fields are `call`, `session`, `agent` (`claude-code`, `codex` or `opencode`), `role`, `team`, `about`, `seat`, `tool`, `provider`, `model_asked`, `model_answered`, `level`, `started`, `ended`, `state` (`running`, `done` or `failed`), `reason`, `seconds`, `tokens_in`, `tokens_out`, `points`, `accepted` and `chosen`. What is not known or was not given is `null`. Times are in UTC. More fields may come, so a reader ignores those it does not know.

The command first imports the records that are there, so a call that has just ended, or still runs, is printed too. When there is nothing to print, it says so and ends with 0; with `--json` it prints an empty list. An unknown session ends with 2.

**Met when** a call from each kind of caller that this machine has, and one from a plain terminal, is printed with its role, model, time, tokens and added values, as text and as data.

## Out of Scope

- A page, a score or a table that compares models. Only the facts are kept (the owner, [ARD-AZ](../decision-history/walter-worker-swarm-decision-history.md#ard-az)).
- Showing what was sent or answered on the dashboard, and answering an asked model.
- The teams' runs, `ww team ask` and `ww team note` (cicidi/walter-worker#279). They will use this record; what they need of it is in the [design](../design/walter-worker-swarm-design-call-record.md#what-model-team-will-use).
- What walter-worker's own background jobs ask, such as summaries. They do not go through `ww ask`.
- Calls that were made before this part is installed.
- Money. The tokens are kept, and the prices stand in the list of models.

## Resources Needed

- **Limits.** The Live page shows sessions of OpenCode only after cicidi/walter-worker#273, R4; until then their calls are recorded and printed, and stand on no card. A session of OpenCode is known only with walter-worker's plugin.
- **Preferences.** No new program, no new service and no new dependency.
- **Time.** Not given. The code begins when cicidi/walter-worker#272 is merged, and the card waits for cicidi/walter-worker#275.
- **Resources.** The tests need no model. A few short calls with real models show it once with Claude Code and once with Codex; those of Codex are paid with the OpenAI key ([ARD-AT](../decision-history/walter-worker-swarm-decision-history.md#ard-at)).
- **Tools.** Those of the [part on asking other models](walter-worker-swarm-prd-asking-models.md).

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | First version: PRD-BD to PRD-BL (cicidi/walter-worker#277) |
