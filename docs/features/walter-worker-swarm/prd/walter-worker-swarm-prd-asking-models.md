---
feature: walter-worker-swarm
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# walter-worker Swarm — PRD: asking other models

This is a part of the [PRD](walter-worker-swarm-prd.md). It says what the commands `ww ask`, `ww team` and `ww models` do. The test plan is written from this page and the [decision history](../decision-history/walter-worker-swarm-decision-history.md) alone ([ARD-AP](../decision-history/walter-worker-swarm-decision-history.md#ard-ap)), so everything a test can observe stands here. How it is built is in the [design](../design/walter-worker-swarm-design-asking-models.md).

## Overview

The owner wants to give roles to different models in one sentence, for example "DeepSeek, GLM and Astra each write a test plan, Claude is the judge" (cicidi/walter-worker#272). Today a session cannot do that. `ww task run` starts only Claude Code and Codex, needs an issue for every job, and lets the other agent see the whole checkout. Nothing knows which program a model belongs to, which models exist, or which of them work on this machine.

With this part, a session gives a text to one or more models by a short name and gets each answer back as a file. The models return text and do nothing else. Who writes, who criticizes and who judges is decided by the skill `model-team` of the-super-lab (cicidi/the-super-lab#133), which calls these commands.

These words are used throughout:

- A **tool** is one of the three programs through which a model is reached: Claude Code (`claude`), Codex (`codex`) and OpenCode (`opencode`).
- A **provider** is the service that a tool sends the text to. For Claude Code it is always `anthropic` and for Codex always `openai`. For OpenCode it is the first part of the model's name, such as `deepseek` in `deepseek/deepseek-v4-pro`.
- A **level** is how much effort the model spends before it answers, such as `low` or `high`. Each model has its own set of levels, and some have none.
- A **seat** is a tool, a model and a level under a short name, such as `astra`.
- A **team** is a named set of roles, each with one or more seats.
- The **list of models** is the file in which walter-worker keeps which models exist, with their prices, levels and release dates.
- The **check** is what is done for every seat before any text is sent.

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| A session asks any model without knowing how its tool is called | The same command, with only the seat's name changed, brings an answer from a model of each of the three tools |
| No model takes another one's place unnoticed | In every failure below, no answer is handed over under the seat's name, and the reason is named |
| A model that is to judge a text knows only that text | A file outside the text, named in it in any of the ways listed in PRD-AO, does not reach the model |
| A new model can be used soon after it comes out | It stands in `ww models` after the next refresh, and a seat for it needs one changed setting |

## User Stories

- As the owner, I want to say which model does a job by a short name, so that I do not have to remember three command lines.
- As the owner, I want to be told that a seat does not work before anything is sent, so that no run is paid for and then thrown away.
- As a session that wrote a document, I want criticism from a model that sees only the document, so that it does not repeat my own opinion.
- As the author of the skill `model-team`, I want teams, results and reasons as data, so that a script can read them.

## Functional Requirements

Each requirement is one section. The line **Met when** says what must be seen for it to count as met. "The program is started" means that the tool is started in order to send the text; the check starts the tools too, but never with the text.

### PRD-AL — One command for every model

`ww ask SEAT... --input FILE --out FOLDER [--minutes N]` sends the text of the file to each seat and writes each answer into the folder. The form is the same for all three tools.

- `--input -` reads the text from standard input. The text is UTF-8. A file that is missing or is not UTF-8, and a text that is empty or holds only spaces and line ends, is refused.
- `--out` is made when it does not exist. When it already holds `facts.json` or a file with the name of an answer that this call would write, the call is refused, so that an old answer is never taken for a new one.
- The answer of a seat goes to `<name>.md`, exactly as the model gave it. The name is that of the seat. For a model named directly it is what was typed, with every character other than letters, digits, `.`, `_` and `-` replaced by `-`. When two names of one call lead to the same file, the call is refused.
- `ww ask` prints one line per seat: its name, whether it answered, the time, and the file or the reason. It does not print the answers.
- `--minutes` is the time limit for each seat, a whole number, 20 by default and at least 1. PRD-AN says what happens when it is reached.

| Exit code | Meaning |
|---|---|
| 0 | Every seat answered |
| 1 | Text was sent, and at least one seat did not give a usable answer |
| 2 | Nothing was sent: the call was refused, or the check failed. A refusal comes first, before any seat is checked |
| 130 | The call was ended from outside (PRD-AN) |

**Met when** the same text and the same command bring an answer file from one seat of each tool, tried with the real programs, and each refusal above ends with code 2, sends nothing and writes no file.

### PRD-AM — Seats

Seats stand in the setting `ask.seats` of `~/.ww/walter-worker.json`. A seat is written `<tool>:<model>[@<level>]`:

```json
{"ask": {"seats": {"astra": "codex:gpt-6.3-astra@high", "glm": "opencode:zai-coding-plan/glm-5.4@high"}}}
```

- `<tool>` is `claude`, `codex` or `opencode`. The model of OpenCode is written `<provider>/<model>`.
- Without a level the tool uses the model's own default.
- A name holds only letters, digits, `_` and `-`.
- These seats come with walter-worker ([ARD-AR](../decision-history/walter-worker-swarm-decision-history.md#ard-ar)): `opus` = `claude:claude-opus-5-6@high`, `fable` = `claude:claude-fable-5-2@high`, `astra` = `codex:gpt-6.3-astra@high`, `deepseek` = `opencode:deepseek/deepseek-v4-pro@high`, `glm` = `opencode:zai-coding-plan/glm-5.4@high`. A seat in the setting replaces the one of the same name, and the others stay.
- The model is an exact name. A word that a tool resolves by itself, such as `claude:opus`, is not one, and is refused as an unknown model. `opus` alone is the seat.
- Instead of a seat a model can be named in the same form on the command line. The tool may be left out when the name shows it: a name with `/` belongs to OpenCode, one that begins with `claude-` to Claude Code, one that begins with `gpt-` to Codex. Any other name that is no seat is refused, and the message lists the seats. A seat's name goes before a model's.
- An ending `@<letters>` is always the level.
- The setting is read only from the user's own file. In a project's file it is ignored, and `ww config show` says so.
- A setting under `ask.` that cannot be used (a seat in a wrong form, an unknown tool, a file that is no valid JSON) stops `ww ask` and `ww team` with code 2 and the reason. The seats that come with walter-worker never step in for a setting that is broken. `ww models` still shows the list and names the broken setting.

**Met when** changing only the setting makes the next call go to the other tool, model or level; a model named directly is asked without a seat; and a broken setting stops the command and names what is wrong.

### PRD-AN — Several seats at once

All seats of one call are asked at the same time, each with its own time limit. A seat that fails after the check does not stop the others.

A seat has failed when one of these happens, and its reason says which:

| What happened | The reason says |
|---|---|
| The time limit was reached | How many minutes, and that it was stopped |
| The tool reported an error, such as a refused login or a full account | The tool's own words, at most 300 characters, with keys taken out (PRD-AQ) |
| The tool ended without an answer, or with an empty one | That there was no answer, and the exit code |
| The tool says that another model answered | Both names (PRD-AP) |
| The call was ended from outside | That it was stopped |

- A failed seat has no answer file, even when part of an answer had arrived.
- An answer is written as soon as its seat is done, so that a later failure takes nothing away.
- When a seat's time is up, its program is ended together with every program that it started.
- When `ww ask` itself is ended by Ctrl-C, by the signal TERM or because its terminal closes, all started programs are ended the same way, the answers that are finished stay, and `facts.json` is written with the other seats as stopped.

**Met when**, of three seats that pass the check and of which one then fails, two answer files and one reason come back with exit code 1; and when after a time limit, after Ctrl-C and after TERM no started program is left running.

### PRD-AO — The model sees only the text

The model gets the text and one fixed sentence of walter-worker that tells it to answer it. It has no tool: it cannot read a file, run a command, look something up on the web, start another agent, or change anything.

- Naming a file or a command in the text does not bring its content to the model. This holds for a plain path, `@/path`, `@../path`, a `file://` address, a markdown link, a command in backquotes with `!` before it, and `$name` of an installed skill. The text itself is sent with these words unchanged.
- A text that begins with `/`, such as `/usage`, is sent as text and not carried out as a command of the tool. An empty line may stand before it.
- The user's own instruction files (`CLAUDE.md`, `AGENTS.md`), notes, skills, plugins and hooks are not sent and do not run.
- The tool itself may add its own name, the model's name, the date, the operating system, the shell and the path of its working folder, in which no file of the user's lies. Nothing else.
- No other model gets the text, also not for a side task such as making a title.
- The call leaves no conversation in the history of the tool.
- When one of these points cannot be kept for a seat, the check says which one, on a line of its own under the seat, and so does the entry `limits` of `facts.json`. The seat stays usable. One case is known: Codex always sends the file `AGENTS.md` of its own settings folder when there is one, so this is said when the file exists.

**Met when**, for each tool, a text that asks for a file outside the working folder in every way listed above brings an answer without the file's content, and what the tool sends to its service holds none of it.

### PRD-AP — Checked before anything is sent

Before the first text is sent, every seat of the call is checked. When one seat fails the check, no seat is asked, no file is written, and the command ends with code 2 and one reason for each failed seat. **No other model ever takes a seat's place.**

The points are checked in this order, and a seat's reason is the first one that fails:

| Point | When it fails, the message says |
|---|---|
| The machine is not kept offline (PRD-AQ) | That the machine is offline, and by which setting |
| The command does not run in a sandbox without network (PRD-AV) | That it must run outside the sandbox, and how |
| The name is a seat or a model | Which seats there are |
| Neither the model nor its provider is switched off (PRD-AX) | That it is switched off, and by which entry |
| The tool's program is on the PATH | Which program is missing |
| The tool is logged in, for OpenCode at this provider | That there is no login, and the command that makes one |
| The model exists | See below |
| The model has the level | Which levels it has, or that it has none |

An unknown model gets one of four messages. When the list of models knows it but the installed Codex does not, the message says to update Codex and names the installed version. When it is gone or marked as going away, and the tool no longer offers it, the message says so and names the newest model of its family (PRD-AU). When there is no list of models and none can be fetched, the message says that the model cannot be checked; this is a failure too. In every other case the message says that there is no such model.

- A level a model does not have is always a failure, never the nearest level. The level `ultra` of Codex is refused for every model with its own message: it works with several agents, which a seat does not have.
- The check asks the tool, not the service. A login that is there but that the service refuses, such as an expired key, is found only when the text is sent, and is then a failure of PRD-AN.
- A tool that does not answer a question of the check within 60 seconds fails the seat with that reason.
- `ww ask --check SEAT...` only checks, writes no file, and needs neither `--input` nor `--out`. For a good seat it prints the tool, the provider, the model and the level. It ends with 0 when all seats are good and with 2 otherwise.
- `--check --json` prints the same as a JSON list with an object for each seat: `seat`, `tool`, `provider`, `model`, `level`, `ok`, `reason`, `limits`, `notes`. A level that was not given is `null`. `notes` holds what PRD-AU says about the model.
- When a tool says after the call that another model answered than the one asked for, the seat has failed and its answer is not written. A name that only adds a date to the one asked for, such as `-20261221`, is the same model.

**Met when** a missing program, a missing login, an unknown model, an outdated Codex and an unknown level each give their own message; when one bad seat among good ones keeps every seat from being asked; and when an answer by another model is not handed over.

### PRD-AQ — Keys and offline machines

- Keys, tokens and passwords of the usual forms are taken out of the text before a program is started, and each is replaced by the mark `[已删除]`. The rules are those walter-worker uses for session summaries. They find the usual forms and can miss others.
- The program never gets the original text, neither on standard input nor in a file, nor in its arguments.
- `facts.json` says whether something was taken out, and never what.
- A machine is kept offline when the setting `llm.provider` is `off` ([ARD-AR](../decision-history/walter-worker-swarm-decision-history.md#ard-ar)). Then `ww ask` starts no program, not even for the check, and every seat fails with that reason. `ww models` shows the list it has and fetches nothing, also with `--refresh`, and says why.

**Met when** a text with a key reaches the started program without it, and with the setting on no program is started and no connection is opened by any of the three commands.

### PRD-AR — The facts of each answer

A call that has sent text writes `facts.json` into the folder, also when seats failed. It holds `started` and `ended` (UTC, as `2026-12-28T20:00:00Z`), `keys_removed` (true or false), and `seats`, a list in the order of the command line:

| Field | Value |
|---|---|
| `seat` | The name as it was typed |
| `tool`, `provider` | As defined in the Overview |
| `model_asked` | The model that was asked for |
| `model_answered` | The model that the tool says has answered, or `"unknown"` |
| `level` | The level that was passed on, or `"unknown"` when none was given |
| `ok`, `reason` | `true` and an empty text, or `false` and the reason (PRD-AN) |
| `seconds` | From the start of the program to its end, a whole number |
| `tokens_in`, `tokens_out` | The tokens read, those from a cache included, and the tokens written, those of thinking included; `"unknown"` when the tool does not say |
| `file` | The name of the answer file, or `null` |
| `limits` | A list of sentences (PRD-AO), mostly empty |

What the tool does not tell is `"unknown"`. The model that was asked for is never written as the one that answered only because nothing else is known.

**Met when** the file holds every field for an answered and for a failed seat, and a tool that does not name its model or its tokens leads to `"unknown"`.

### PRD-AS — The list of models

`ww models` prints the models of the three tools: name, tool with provider, price, levels, release date, and whether this machine can use it.

- The price is in US dollars for one million tokens, read and written, as it is for a text of ordinary length. Some models cost more above a certain length, which is not shown. A price that is not known is `unknown`, and so is a missing release date.
- "Can use" is `yes`, or the reason of PRD-AP why not. It is found out anew at every call and not kept.
- Without options these models are shown: for Claude Code those of Anthropic; for Codex those the installed Codex knows, and those of OpenAI that came out after the newest of these; for OpenCode those of the providers it is logged in to. Models marked as going away are left out, except one that a seat uses. The last line says how many are not shown.
- `--all` shows every model of the list, for OpenCode those of all providers. `--tool claude|codex|opencode` shows one tool.
- `--json` prints an object with `fetched` (the time of the list), `problem` (why it could not be refreshed, or an empty text), `new` and `gone` (PRD-AU), and `models`, each with `tool`, `provider`, `model`, `price_in`, `price_out`, `levels`, `released`, `going_away`, `usable` and `why`.
- A tool that is not installed does not stop the command: its models are shown with that reason, and for OpenCode, whose providers are then not known, a line says so.
- The command ends with 0 when a list could be shown, also an old one, and with 1 when there is none.

**Met when** models of all three tools are shown with these facts, and a tool without a login is shown as not usable with that reason.

### PRD-AT — How new the list is

- The list is fetched when there is none, and when it is older than seven days at the moment `ww models`, `ww ask` or `ww ask --check` needs it. `ww models --refresh` fetches it at once.
- When it cannot be fetched, the old list is used. The command says how many days old it is and why it could not be fetched, and goes on. The next call tries again.
- An answer that is not a list of models counts as not fetched, and the old list stays as it was.
- Nothing about the user or the machine is sent with the request, and no key is needed.
- Fetching may take at most 30 seconds.

**Met when** a list of eight days is replaced and one of six days is not; when without a network the old list is shown with its age; and when a broken answer leaves the old list in place.

### PRD-AU — What is new and what is gone

- After a list was replaced, the command names the models that are new and those that are gone since the one before. Only Anthropic, OpenAI and the providers OpenCode is logged in to are compared. The first list is compared with nothing. `ww ask` prints this on the error output.
- A refresh never changes a seat, a team or any other setting.
- For a seat whose model is gone or marked as going away, `ww models`, `ww ask` and `ww ask --check` say so each time while it is the case, and name the newest model of the same family. A model that is only marked, and that its tool still offers, can be used.
- The newest of a family is the one of the same provider and family with the latest release date that is not going away itself; among several of one date, the one with the shortest name. When the family is not known, or nothing newer is in it, the message says that none was found.

**Met when** with a prepared older list the new and the gone models are named, a seat with a gone model gets its message with the name of the newest one, and the settings file is byte for byte what it was.

### PRD-AV — From a session of each tool

The three commands work the same when a session of Claude Code, Codex or OpenCode runs them, and when a person does.

- What the calling session sets for its own commands changes neither the model nor the level nor the text of a seat. A session can ask a seat of its own tool.
- Codex runs commands in a sandbox that has no network by default. There `ww ask` starts no program and sends nothing. It ends with code 2 and says that the command has to run outside the sandbox: once, by letting Codex ask the user for it, or for good, by a rule, which the message prints. `ww models` shows the list it has, and says that it could not refresh.
- Asking takes minutes. When the calling session ends the command, PRD-AN holds.

**Met when** the same call brings an answer from inside a real session of each of the three tools, and inside Codex's sandbox the message comes instead of an error of the network.

### PRD-AW — Teams

A team maps names of roles to seats. Teams stand in the setting `ask.teams`, and `ask.team` names the one that is used when none is named. Both can stand in the user's file, for all projects, and in a project's own `.ww/walter-worker.json`, for that project. The project's file is read only in a project of the catalog, as for every setting.

```json
{"ask": {"team": "mine", "teams": {"mine": {"main": "opus", "critic": "astra", "test-plan": ["glm", "astra"]}}}}
```

- A role holds the name of one seat or a list of them, never a model named directly. So a project's file can choose among the user's seats and cannot bring in a service of its own.
- Three teams come with walter-worker, and `ask.team` is `claude` when nothing is set:

  | Team | `main` | `critic` | `test-plan` |
  |---|---|---|---|
  | `claude` | `opus` | `fable` | `fable` |
  | `claude-codex` | `opus` | `astra` | `astra` |
  | `big-group` | `opus` | `astra` | `glm`, `deepseek`, `astra` |

- A team of the project replaces one of the user of the same name as a whole, and one of the user replaces one that comes with walter-worker. All others stay. The names of the roles are free; walter-worker gives them no meaning.
- `ww team [NAME]` prints a team as JSON: `team` (its name), `from` (the file it stands in, or `walter-worker`), and `roles`, which maps each role to a list of seats, each with `seat`, `tool`, `provider`, `model` and `level` (`null` when none is given). A role with one seat is a list of one.
- It ends with 2 and a reason when there is no such team, naming those there are, or when a role names a seat that does not exist, naming the role and the seat. It does not check the seats as PRD-AP does.

**Met when** a team set for one project is printed in that project and the user's elsewhere; the same for `ask.team`; and all three teams are printed with nothing set.

### PRD-AX — Switching off a model or a provider

The setting `ask.off` is a list of what may not be asked. By default it is empty and everything is allowed.

- An entry with `/` names one model at one provider, such as `deepseek/deepseek-v4-pro` or `openai/gpt-6.3-astra`.
- An entry without `/` names a provider, such as `deepseek`, or a model at every provider, such as `gpt-6.3-astra`.
- Capital letters do not matter. An entry that fits nothing in the list of models is named by the check as a note, because it may be a typing error; it stops nothing.
- A provider that passes the text on to another one counts under its own name. With `openai` switched off, `opencode:opencode/gpt-6.3-astra` is still allowed, because OpenCode's own service gets that text.
- A seat that is switched off fails the check with that reason, and nothing is sent (PRD-AP). `ww models` shows the model with that reason.
- The setting is read only from the user's own file.

**Met when**, with a provider switched off, each seat of it fails the check with that reason, no program is started for any seat of the call, and a seat of another provider asked alone still answers.

## Out of Scope

- Deciding who does what, and writing, criticizing or judging a document. That is the skill `model-team` (cicidi/the-super-lab#133).
- Showing on the Live page which models a session asked, and keeping what came of it (cicidi/walter-worker#277).
- The edit gate, the PR mode and the Live page for a session of OpenCode (cicidi/walter-worker#273).
- Leading several sessions. Only Claude Code does that, as [PRD-AK](walter-worker-swarm-prd.md) and ARD-AI say. A seat is not a session that is led: it gets a text and returns one.
- Changing `ww task run`.
- Telling what a call will cost. The price stands in `ww models`, and the tokens stand in `facts.json`.
- A second question to a seat that remembers the first one.

## Resources Needed

- **Limits:** a text goes to the services the seats name, so they must be ones the owner agrees to (PRD-AX). A model that is asked costs money or part of a subscription. Codex's sandbox (PRD-AV).
- **Preferences:** the tools are used as they are, with the logins that exist; walter-worker asks for no key and keeps none.
- **Time:** not given in cicidi/walter-worker#272.
- **Resources:** not given: no budget was named for the calls that try this with real models.
- **Tools:** Claude Code, Codex and OpenCode, each logged in, for the trials with real programs. The automated tests use stand-ins and need neither the tools nor a network.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | PRD-AL to PRD-AX (cicidi/walter-worker#272) |
| 0.1.1 | 2026-12-28 | PRD-AP: what the check cannot see |
