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
- The **record** is what walter-worker keeps about a call: first a file, later rows in the analytics database. The **import** is the step that brings the one into the other; hooks and commands start it.
- The **labels** of a call are three short texts from the caller: the role that the asked models have, the team, and what the text is about.
- The **card** is the box of one session on the Live page of the web dashboard and in `ww dashboard`, its terminal version. A folded card shows the short form, an open one everything.

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| The owner sees which models work for a session without opening anything | While a call runs, its models stand on the folded card within 10 seconds after the first text was sent, on the web page and in the terminal |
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

Three new options give the labels: `--role`, `--team` and `--about`. Each can be left out. They hold for all seats of the call; a caller that asks two seats in two roles makes two calls. walter-worker does not compare a label with anything: a team that is in no setting is no error. With `--check` the labels change nothing. The form that Codex may run without a question, `ww ask --from-codex` ([PRD-BC](walter-worker-swarm-prd-asking-models.md)), takes the labels too.

A label never stops a call. An empty one counts as left out. In the others, keys are taken out first ([PRD-AQ](walter-worker-swarm-prd-asking-models.md)). Then each line end, each control character and each character that cannot be written as UTF-8 becomes a space, and what is longer than 40 characters (`--role`, `--team`) or 200 (`--about`) is cut. When something was cut, one line on the error output says so; the other changes are not mentioned.

`facts.json` gets one more field, `call`, with the id of the call. The id begins with the time in UTC and ends with six random characters, for example `20261228T141502Z-3fa9c1`.

**Met when** a call with three seats, of which one fails the check and one fails later, has a record with three seats and the right end for each; when a call without a good seat has one too, although it makes no folder; when each case that leaves no record leaves none; and when a call with an empty label, with one of 201 characters and with one that is not UTF-8 sends its text as without a label.

### PRD-BE — What is kept and what is not

Kept for a call: its id, the caller's tool and session id, the labels, the time it began, and the size of the text in characters, after the keys were taken out. The empty line that comes before a text with `/` at its beginning is not counted. Kept for each seat of it: the seat's name, tool, provider, the model asked, the model that answered, the level, the state, the time it ended, the seconds, the tokens read and written, and for a failed seat the reason as one of the phrases of PRD-BH. A value that the tool does not give is empty, never a guess.

Not kept: the text that was sent, the answer, any part of either, the words of a tool or a service about a failure, the names of the input file and the output folder, and the places that were replaced in the text. The text and the answers stay where the caller put them. A session's own history, which its hooks write, has the command `ww ask` with these names like every other command; this part adds nothing to that and takes nothing away.

The words of a failure are left out because a service can repeat a piece of the text in its message. They stand in `facts.json` as before.

Two values come from the service and are checked before they are kept. The name of the model that answered is the one in `facts.json`, up to its first space. That one has at most 100 characters and no control character. The numbers of tokens are kept only when they are whole numbers of 0 or more.

The three labels are free texts, and `--about` is the long one. Whatever the caller writes there is kept, except keys in the usual forms, so it names the document and does not describe it.

Only the user of the machine can read the record files. The database is as private as it was before.

**Met when** a word that stands in the text, in the answer, in the name of the output folder and in the error message of the service is found neither in the record file nor in the rows of the asked seats in the database (the table `asks`); when a key of a usual form in `--about` is not found there either; when a service that calls its model `gpt-x and a whole sentence` leaves `gpt-x`; and when the size is that of the text as it was sent.

### PRD-BF — Which session a call belongs to

| Where the command runs | The caller |
|---|---|
| A session of Claude Code | That session |
| A subagent of Claude Code | The main session that started it |
| A teammate of Claude Code in a pane of its own | The teammate, which has a card of its own |
| A session of Codex | That session |
| An agent that a session of Codex started | The main session |
| A session of OpenCode with walter-worker's plugin | That session; for an agent that it started, the main session |
| A session of OpenCode without the plugin, also when a session of Claude Code started it | None |
| A script that one of these sessions started, also one that runs on by itself | That session |
| A plain terminal or a scheduled job | None |

It is the session at the moment of the call. When a session gets a new id while the call runs, for example because it was cleared, the call stays with the old one.

One tool can start another, and a command then finds the marks of both. The first of Codex, OpenCode and Claude Code that left a mark is the caller's tool, in this order. The marks are the variables that the [design](../design/walter-worker-swarm-design-call-record.md) lists. So when a session of Claude Code runs `codex exec` and that Codex runs `ww ask`, the caller is the session of Codex. In the opposite case, a Claude Code that Codex started, the call belongs to the session of Codex too.

A terminal can inherit the id of a session of Claude Code, for example from a tmux server that the session started. When the process of that session has ended, the id does not count and there is no caller. The marks of an OpenCode whose process has ended do not count either. For Codex this cannot be told. While it still runs, a call typed there belongs to it; this cannot be told apart.

A call without a caller is recorded like any other. It stands on no card, and the command of PRD-BL prints it. Several calls of one session at the same time are separate records.

**Met when** each row of the table gives the caller named there; when a command with the marks of two tools gets the one that comes first in the order; and when the id of a session of Claude Code whose process has ended gives none.

### PRD-BG — The lines on the card

An asked seat stands on the card of its caller: the tool, the model asked, the role when there is one, and its state.

| State | What its line says, for example |
|---|---|
| Running | `codex gpt-6.3-astra · critic · 2m 10s`, and the time counts on each second |
| Failed | `opencode glm-5.4 · critic · failed: not logged in` |
| Done | `codex gpt-6.3-astra · critic · done in 3m 05s` |

- **A folded card** has a line for each seat that runs or that failed within the last hour, at most three. What has no line of its own is counted in one last line: more running and failed seats, and those that were done within the last hour, for example `asked models: 1 more running, 5 done`. A seat that failed longer ago is not counted. When there is nothing to count, that line is missing. So a card has at most four lines, and a seat that is done takes no line of its own.
- **A folded card that waits for the owner** has only the last line, with all of them in numbers: `asked models: 2 running, 1 failed, 5 done`. So the question and its answers stay in sight.
- **An open card** has a line for each seat of the calls that began within the last 48 hours, also for those that are done, at most twelve, and then the last line.
- In the last line the numbers stand in the order running, failed, done, and a number that is 0 is left out. `more` stands with a state that has lines of its own on this card, for example `asked models: 1 more running, 1 more failed, 5 done`.
- A time is written as elsewhere on a card: `40s`, `5m 07s`, `2h 05m`.
- Running seats come first, then the failed ones, then those that are done; within each group the newest call comes first.
- The state is never cut. When a line is too short, first the model is cut, then the role, then the tool. When even the state does not fit, its reason is cut and `failed` stays.
- The hour of a seat that was broken off (PRD-BH) counts from the moment when that was found.
- The lines stand after what the session does now and before its status block. A card without such a seat looks as before.
- A line never shows the label `--about`, the level, the tokens or the seat's short name. Two seats with the same tool and model give two equal lines. The role is shown without characters that could steer a terminal or a browser, like every other text on a card.
- An asked model gets no card of its own. The record adds nothing to the state of its caller or to the number of waiting sessions. A session whose reply has ended while its `ww ask` still runs in the background is shown as working, as it is for every such program.
- The same lines stand in `ww dashboard`. The colors are those of the states that the dashboard has already.

A line appears within 10 seconds after the first text was sent, or after the check when no seat passed it, and changes within 10 seconds after a seat ended. A call that began more than 48 hours ago stands on no card. A session without a card gets none for this reason.

**Met when**, on the web page and in `ww dashboard`, one call and four calls at once are shown as above on a folded and on an open card and change by themselves; when four running and ten done seats take four lines on a folded card and one on a folded card that waits; when a line in a narrow terminal still says how the seat stands; and when both sample pages were seen by eye.

### PRD-BH — Why a seat failed

The reason is one of these phrases. Nothing else is stored or shown on the card; the full sentence stays in `facts.json` and in the output of `ww ask`.

| Phrase | When |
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
| `broken off` | The call is gone and wrote no end for this seat, for example because of the signal KILL or because the machine stopped |

A call that was broken off does not stay "running". From the moment that its process is gone, the Live page, `ww dashboard` and the command of PRD-BL show its open seats as failed with `broken off`. They only show it. The next import writes it into the record, with the time at which it was found. That is not the time at which the seat ended, which nobody knows: its end and its seconds stay empty, and where a time is printed it reads `found on` and the time.

Another process that got the same number later is never taken for the call.

The tools that a killed call had started run on to their own end ([PRD-AN](walter-worker-swarm-prd-asking-models.md)). Their seats count as broken off all the same, because nobody reads their answers.

**Met when** each row is seen once with stand-ins; when a call that is ended with KILL while two seats run is shown as failed on the next reading, also while the started tools still run and also when its number belongs to another process by then; and when an import three days later gives the time of that import as `found`, no end and no seconds.

### PRD-BI — Recording never disturbs the call

- Nothing that belongs to the record can end the call, whatever goes wrong there. The call says once on the error output that it is not recorded, and why. The exit code, the answers, `facts.json` and the standard output are the same as without the trouble.
- The call does not wait for the record. It is written beside the call, for the first time when the check has ended and again when a seat ends. Only at the very end, when the answers and `facts.json` are saved, does the command wait for the last writing, for one second at most. A signal in that second ends the waiting and changes nothing else; the exit code stays that of the finished call.
- The call never opens the database.
- Nobody sees half a record.
- When only a later writing fails, the record keeps its last state, and the call then looks broken off although it was not. `facts.json` has the truth.

**Met when** a call gives the same result in each of these cases: the place of the records is read-only, is a file instead of a folder, or the disk is full; each writing there hangs; the writing fails with an error that is none of the operating system, for example a label or a model's name that cannot be written as UTF-8; the database is locked for as long as the call runs, or is broken. In the case that hangs, the answers and `facts.json` are there as fast as without a record, and the command ends at most 1.5 seconds later.

### PRD-BJ — How long it is kept

A record goes into the analytics database when sessions are imported, after a reply of the caller at the latest when hooks are on. There it stays as long as the database ([analytics listener](../../analytics-listener/prd/analytics-listener-prd.md), PRD-H). An import removes the file of a call that began more than 48 hours ago, when all its seats have ended or were broken off and are in the database. It also removes what is left in the folder of a writing that failed and a record that cannot be read, when they are older than 48 hours. Until then such a file stops neither the import nor the page.

An import that runs twice stores a seat once. A seat that has ended never goes back to running, also when two imports run at the same time. A seat that is stored as running and whose file is gone becomes `broken off` at the next import. `ww analytics repair` keeps what is stored. A seat is stored also when its session is not, or not yet, in the database.

Nothing leaves the machine.

**Met when** after the import each asked seat is one row; when a second import and a repair change nothing; when the file of a call that began 49 hours ago and has ended is gone after the import, one of 47 hours is not, and one of 49 hours that still runs is not; when an import that read a file before the seat ended does not undo a later one; and when a running seat whose file was deleted is `broken off` after the import.

### PRD-BK — What came of an answer

`ww session asked-note CALL SEAT [--points N] [--accepted N] [--chosen | --not-chosen]` adds to a seat what came of its answer: how many points it raised, how many of them were accepted, and whether its work, such as a test plan, was the one chosen.

- `CALL` is the whole id of the call, as `facts.json` has it. `SEAT` is the name that was asked.
- At least one of the options is given; without any the command is refused. Of `--chosen` and `--not-chosen` together the last one counts, as for an option that is given twice. A value that is given replaces the one from before, and the others stay.
- Refused with code 2 and a reason, and nothing is stored: no option, an unknown call or seat, a seat that still runs, a seat that failed for another reason than `broken off`, a number that is negative, and more points accepted than raised. When only one of the two numbers is given, it is compared with the stored one. A seat that was broken off takes a note, because it may have answered (PRD-BI).
- It can be used at any time after the answer, and by anyone, not only by the caller.
- When the database cannot be written, the command says so and ends with 1.

It has to write into walter-worker's folder in the user's home, and so has the command of PRD-BL. A session of Claude Code or OpenCode can do this as long as it may write there. A session of Codex cannot do it inside its sandbox: Codex asks the user to let the command run outside, and in a run without a person it fails. The same holds for Claude Code when the user switched its sandbox on. The rule of PRD-BC allows only `ww ask`, and this part adds no second form to it; cicidi/walter-worker#279 decides that for its own commands.

**Met when** the added values are printed by the command of PRD-BL, stay after another import and after a repair, and each refusal leaves the stored values as they were; and when a database that cannot be written gives code 1 and a reason.

### PRD-BL — Reading the records

`ww session asked [SESSION] [--json]` prints one line for each asked seat, the newest call first. With `SESSION`, an id or its first 8 characters or more, it prints all that this session asked. Without it, it prints all calls, those without a caller included.

`--json` prints a list with one object for each seat. The fields are `call`, `session`, `agent` (`claude-code`, `codex` or `opencode`), `role`, `team`, `about`, `characters`, `seat`, `tool`, `provider`, `model_asked`, `model_answered`, `level`, `started`, `ended`, `found`, `state` (`running`, `done` or `failed`), `reason`, `seconds`, `tokens_in`, `tokens_out`, `points`, `accepted` and `chosen`. `found` is set only for a seat that was broken off. What is not known or was not given is `null`. Times are in UTC in the form `2026-12-28T14:15:02Z`. More fields may come, so a reader ignores those it does not know.

The command first imports the records that are there, so a call that has just ended, or still runs, is printed too. When there is nothing to print, it says so and ends with 0; with `--json` it prints an empty list. A session is unknown when neither the stored sessions nor the stored calls have it; then the command ends with 2, also for a whole id. A beginning of fewer than 8 characters, and one that fits several sessions, are refused with 2 as well. When the database cannot be read or written, it says so and ends with 1.

**Met when** a call from each kind of caller that this machine has, and one from a plain terminal, is printed with its role, model, time, tokens and added values, as text and as data; and when a session that is not stored yet but has a call is found.

## Out of Scope

- A page, a score or a table that compares models. Only the facts are kept (the owner, [ARD-AZ](../decision-history/walter-worker-swarm-decision-history.md#ard-az)).
- Showing what was sent or answered on the dashboard, and answering an asked model.
- The teams' runs, `ww team ask` and `ww team note` (cicidi/walter-worker#279). They will use this record; what they need of it is in the [design](../design/walter-worker-swarm-design-call-record.md#what-model-team-will-use).
- What walter-worker's own background jobs ask, such as summaries. They do not go through `ww ask`.
- Calls that were made before this part is installed.
- Money. The tokens are kept, and the prices stand in the list of models.
- A second form in the rule for Codex, for the two commands of this part (PRD-BK).

## Resources Needed

- **Limits.** On a machine where no call can be recorded, for example because its file system knows no lock, there are no lines and no rows. The Live page shows sessions of OpenCode only after cicidi/walter-worker#273, R4; until then their calls are recorded and printed, and stand on no card. A session of OpenCode is known only with walter-worker's plugin. A session of Codex cannot add or read facts inside its sandbox (PRD-BK).
- **Preferences.** No new program, no new service and no new dependency.
- **Time.** Not given. The code begins when cicidi/walter-worker#272 is merged, and the card waits for cicidi/walter-worker#275.
- **Resources.** The tests need no model. A few short calls with real models show it once with Claude Code and once with Codex; those of Codex are paid with the OpenAI key ([ARD-AT](../decision-history/walter-worker-swarm-decision-history.md#ard-at)).
- **Tools.** Those of the [part on asking other models](walter-worker-swarm-prd-asking-models.md).

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | First version: PRD-BD to PRD-BL (cicidi/walter-worker#277) |
| 0.2.0 | 2026-12-28 | After the review by Fable (ARD-BB): labels never refuse a call; what comes from a service is cleaned; the size of the text; a fixed order of the tools; done seats as a number on a folded card; `broken off` is written by the import only, with the time it was found; no call is waited for; from where the commands work |
| 0.3.0 | 2026-12-28 | After the second look by Fable and the test plan (ARD-BC): the words of the last line and its times, a signal in the last second, the marks of an ended OpenCode, a short session id, the name of the model as in `facts.json` |
