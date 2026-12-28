---
feature: walter-worker-swarm
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# walter-worker Swarm — PRD: asking other models

This is a part of the [PRD](walter-worker-swarm-prd.md). A session of Claude Code (Opus 5.6) wrote it, and `gpt-6.3-astra` reviewed it on 2026-12-28 through OpenCode with OpenAI as the provider. It says what the commands `ww ask`, `ww team show` and `ww models` do. The test plan is written from this page and the [decision history](../decision-history/walter-worker-swarm-decision-history.md) alone ([ARD-AP](../decision-history/walter-worker-swarm-decision-history.md#ard-ap)), so everything a test can observe stands here. How it is built is in the [design](../design/walter-worker-swarm-design-asking-models.md).

## Overview

The owner wants to give roles to different models in one sentence, for example "DeepSeek, GLM and Astra each write a test plan, Claude is the judge" (cicidi/walter-worker#272). Today a session cannot do that. `ww task run` starts only Claude Code and Codex, needs an issue for every job, and lets the other agent see the whole checkout. Nothing knows which program a model belongs to, which models exist, or which of them work on this machine.

With this part, a session gives a text to one or more models by a short name and gets each answer back as a file. The models return text and do nothing else. Who writes, who criticizes and who judges is the matter of `model-team`, a later part of walter-worker (cicidi/walter-worker#279) that is built on what this page describes ([ARD-AS](../decision-history/walter-worker-swarm-decision-history.md#ard-as)). A skill in the-super-lab tells a session when to use it (cicidi/the-super-lab#133).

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
| walter-worker never puts another model in a seat's place, and notices it when a tool says that it did | In every failure below, no answer is handed over under the seat's name, and the reason is named. When a tool does not say which model answered, the facts say "unknown" |
| A model that is to judge a text knows only that text | A file outside the text, named in it in any of the ways listed in PRD-AO, does not reach the model |
| A new model can be used soon after it comes out | It stands in `ww models` after the next refresh, and a seat for it needs one changed setting |

## User Stories

- As the owner, I want to say which model does a job by a short name, so that I do not have to remember three command lines.
- As the owner, I want to be told that a seat does not work before anything is sent, so that no run is paid for and then thrown away.
- As a session that wrote a document, I want criticism from a model that sees only the document, so that it does not repeat my own opinion.
- As the author of `model-team`, I want teams, results and reasons as data, so that a program can read them.

## Functional Requirements

Each requirement is one section. The line **Met when** says what must be seen for it to count as met. "The program is started" means that the tool is started in order to send the text; the check starts the tools too, but never with the text.

### PRD-AL — One command for every model

`ww ask SEAT... --input FILE --out FOLDER [--minutes N]` sends the text of the file to each seat and writes each answer into the folder. The form is the same for all three tools.

- `--input -` reads the text from standard input. The text is UTF-8.
- `--out` is made when it does not exist.
- The answer of a seat goes to `<name>.md`, exactly as the model gave it. The name is that of the seat. For a model named directly it is what was typed, with every character other than the letters `A` to `Z` and `a` to `z`, digits, `.`, `_` and `-` replaced by `-`.
- `ww ask` prints one line per seat: its name, whether it answered, the time, and the file or the reason. It does not print the answers.
- `--minutes` is the time limit for each seat, a whole number, 20 by default and at least 1.

A call goes through three stages, and each has its own end:

| Stage | What can end the call here | Exit code | Files |
|---|---|---|---|
| 1. The call is read | An unknown option or a wrong `--minutes`; a broken setting (PRD-AM); a name that is no seat and no model (PRD-AM); a text that is missing, is not UTF-8, or holds only spaces and line ends; an output folder that cannot be written; a `facts.json` or an answer of this call's name that is there already; two names that lead to the same file, capital letters not counted | 2 | None |
| 2. The seats are checked | A seat that fails the check (PRD-AP) | 2 | None |
| 3. The seats are asked | Nothing: each seat answers or fails by itself (PRD-AN) | 0 when every seat answered, else 1 | `facts.json` and one file for each answer |

A call that is ended from outside ends with 130 in every stage.

- `facts.json` is made at the beginning of stage 3, before any program gets the text, and only if no such file is there. So of two calls with the same folder at the same time, one is refused.
- An answer never goes over a file that is there, and does not follow a link. Nobody sees half an answer under its final name.
- An answer that cannot be saved, for example because the disk is full, makes its seat a failed one. When `facts.json` cannot be saved at the end, the command says so and ends with 1. The answers that were saved stay.

**Met when** the same text and the same command bring an answer file from one seat of each tool, tried with the real programs and the real services; when each case of stage 1 ends with code 2, sends nothing and writes no file; and when of two calls that start together with one folder exactly one is carried out.

### PRD-AM — Seats

Seats stand in the setting `ask.seats` of `~/.ww/walter-worker.json`. A seat is written `<tool>:<model>[@<level>]`:

```json
{"ask": {"seats": {"astra": "codex:gpt-6.3-astra@high", "glm": "opencode:zai-coding-plan/glm-5.4@high"}}}
```

- `<tool>` is `claude`, `codex` or `opencode`. The model of OpenCode is written `<provider>/<model>`.
- Without a level the tool uses its own default for the model. A level in the user's settings of the tool or in the calling session is not used.
- A seat's name begins with a letter or a digit and holds only `A` to `Z`, `a` to `z`, digits, `_` and `-`.
- These seats come with walter-worker ([ARD-AR](../decision-history/walter-worker-swarm-decision-history.md#ard-ar)): `opus` = `claude:claude-opus-5-6@high`, `fable` = `claude:claude-fable-5-2@high`, `astra` = `codex:gpt-6.3-astra@high`, `deepseek` = `opencode:deepseek/deepseek-v4-pro@high`, `glm` = `opencode:zai-coding-plan/glm-5.4@high`. A seat in the setting replaces the one of the same name, and the others stay. Which of these five work on a machine depends on its logins and versions, and the check says so.
- The model is an exact name. A word that a tool resolves by itself, such as `claude:opus`, is not one, and is refused as an unknown model. `opus` alone is the seat.
- Instead of a seat a model can be named in the same form on the command line, and the tool may be left out when the name shows it. A name is read by the first of these rules that fits:

  | Rule | Example | Meaning |
  |---|---|---|
  | It is the name of a seat | `astra` | That seat |
  | `claude:`, `codex:` or `opencode:` stands before it | `codex:gpt-6.3-astra@high` | That tool |
  | It holds a `/` | `deepseek/deepseek-v4-pro` | OpenCode; the provider is what stands before the first `/` |
  | It begins with `claude-` | `claude-opus-5-6@max` | Claude Code |
  | It begins with `gpt-` | `gpt-6.3-astra` | Codex |
  | None of these | `astra@low`, `mistral` | Refused; the message lists the seats |

- What stands after the last `@` is the level. One case is different: when the list of models has a model of the whole name, `@` included, such as `requesty/gpt-6-luna@us`, that model is meant, without a level.
- A provider, a model or a level that is empty, holds a space, or begins with `-` is refused.
- The setting is read only from the user's own file. In a project's file it is ignored, and `ww config show` says so.
- A setting that cannot be used stops the command that needs it, with code 2 and the reason. The seats that come with walter-worker never step in for a setting that is broken:

  | What is broken | `ww ask` | `ww team show` | `ww models` |
  |---|---|---|---|
  | `ask.seats`: one seat in a wrong form or with an unknown tool | Stops | Stops | Shows the list and names the setting |
  | `ask.off`: not a list of texts | Stops | Goes on | Shows the list, with "unknown" for whether a model can be used |
  | `ask.team` or `ask.teams` | Goes on | Stops when it is about the team that is asked for (PRD-AW) | Goes on |
  | The user's file cannot be read or is no valid JSON | Stops | Stops | Starts no tool and fetches nothing, because nobody knows whether the machine is offline. Shows the list it has, with "unknown" for whether a model can be used |
  | The project's file cannot be read or is no valid JSON | Goes on | Stops | Goes on |

**Met when** changing only the setting makes the next call go to the other tool, model or level; a model named directly is asked without a seat; and a broken setting stops the command and names what is wrong.

### PRD-AN — Several seats at once

All seats of one call are asked at the same time, each with its own time limit. A seat that fails after the check does not stop the others.

A seat has **answered** when all of these are true: its program ended with code 0, the tool reported the end of the answer and no error, and the answer holds more than spaces and line ends. The answer is the text that the tool gives as the model's reply. What the tool marks as thinking, and what it writes about its own work, is not part of it. When the reply comes in several pieces, they are put together in their order.

In every other case the seat has failed, and its reason says which:

| What happened | The reason says |
|---|---|
| Its program could not be started | The system's own words |
| The time limit was reached | How many minutes, and that it was stopped |
| The tool reported an error, such as a refused login or a full account | The tool's own words |
| The tool ended without an answer, with an empty one, or with a code other than 0 | That, and the code |
| The tool says that the answer was cut off, for example because it grew too long | That it is not complete |
| The tool says that another model or another level was used | Both names (PRD-AP) |
| The answer could not be saved | The system's own words |
| The call was ended from outside | That it was stopped |

- An error counts before a text: when both came, the seat has failed.
- A failed seat has no answer file, even when part of an answer had arrived.
- Keys are taken out of a reason first (PRD-AQ), and then it is cut to 300 characters.
- An answer is written as soon as its seat is done, so that a later failure takes nothing away.
- When the time of a program is up, it is ended together with every program that it started. This holds for the programs of the check too.
- When `ww ask` itself is ended by Ctrl-C, by the signal TERM or because its terminal closes, all started programs are ended the same way. In stage 3 the answers that are finished stay, and `facts.json` is written with the other seats as stopped. In the stages before it, and with `--check`, no file is written.

**Met when**, of three seats that pass the check and of which one then fails, two answer files and one reason come back with exit code 1; when each row of the table gives its reason and no answer file; and when after a time limit, after Ctrl-C and after TERM, during the check and while asking, no started program is left running.

### PRD-AO — The model sees only the text

The model gets the text as the message of the user, and this one sentence of walter-worker as the instruction: `Answer the text you are given. You have no tools and see no files.` It has no tool: it cannot read a file, run a command, look something up on the web, start another agent, or change anything.

- The text is sent as it is. Only two things may change it: the keys that are taken out (PRD-AQ), and an empty line before a text that begins with `/`.
- Naming a file or a command in the text does not bring its content to the model. This holds for a plain path, `@/path`, `@../path`, a `file://` address, a markdown link, a command in backquotes with `!` before it, and `$name` of an installed skill.
- A text that begins with `/`, such as `/usage`, is sent as text and not carried out as a command of the tool.
- The user's own instruction files (`CLAUDE.md`, `AGENTS.md`), notes, skills, plugins and hooks are not sent and do not run. This holds for the user's settings folders for the folder in which `ww ask` is called, and for every folder above the tool's working folder.
- The tool itself may add its own name, the model's name, the date, the operating system, the shell and the path of its working folder, in which no file of the user's lies. Nothing else.
- No other model gets the text, also not for a side task such as making a title.
- The call leaves no conversation in the history of the tool.

**One exception is allowed**, and no other ([ARD-AR](../decision-history/walter-worker-swarm-decision-history.md#ard-ar), point 11): Codex always sends the file `AGENTS.md`, or `AGENTS.override.md`, of its own settings folder when there is one. Then the check says so on a line of its own under the seat, `limits` in `facts.json` holds the same sentence, and the seat stays usable. When any other point of this section cannot be kept, the seat fails the check.

**Met when**, for each tool, all of these are seen with a service that a test controls:

- With a text that names a file outside the working folder in every way listed above, no request holds the file's content.
- When the service asks for the tools to read a file, run a command, change a file, search the web and start an agent, none of it happens.
- With an instruction file, a skill and a hook in the user's settings, in the calling folder and in the home folder, no request holds their words and the hook does not run. The exception above is the only one.
- One text leads to one request that holds it.
- Afterwards the history of the tool holds no new conversation.

With the real services, a text that asks for the file brings an answer without its content.

### PRD-AP — Checked before anything is sent

Before the first text is sent, every seat of the call is checked. When one seat fails the check, no seat is asked, no file is written, and the command ends with code 2 and one reason for each failed seat. **walter-worker never puts another model in a seat's place.**

The points are checked in this order, and a seat's reason is the first one that fails:

| Point | When it fails, the message says |
|---|---|
| The machine is not kept offline (PRD-AQ) | That the machine is offline, and by which setting |
| The command does not run in a sandbox without network (PRD-AV) | That it must run outside the sandbox, and how |
| Neither the model nor its provider is switched off (PRD-AX) | That it is switched off, and by which entry |
| The tool's program is on the PATH | Which program is missing |
| The tool is logged in, for OpenCode at this provider | That there is no login, and the command that makes one |
| The model exists | See below |
| The model has the level | Which levels it has, or that it has none |

**Who knows whether a model and a level exist.** For Codex and OpenCode it is the installed program. For Claude Code, which has no command that lists its models, it is the list of models (PRD-AS). What the other source says changes only the message:

| Tool | The program | The list of models | Result |
|---|---|---|---|
| Codex | Knows it | Any | Good, with the levels that Codex names |
| Codex | Does not | Has it under `openai`, not as gone | Fails: the installed Codex, with its version, does not know the model; update Codex |
| OpenCode | Offers it | Any | Good, with the levels that OpenCode names |
| OpenCode | Does not | Has it, not as gone or going away | Fails: OpenCode does not offer the model |
| Claude Code | Cannot say | Has it under `anthropic`, not as gone | Good, with the levels of the list |
| Claude Code | Cannot say | There is no list, and none can be fetched | Fails: the model cannot be checked |
| Codex, OpenCode | Does not | Has it as gone or going away | Fails: the model is gone or goes away; names the newest of its family (PRD-AU) |
| Claude Code | Cannot say | Has it as gone | The same |
| Any | Does not, or cannot say | Does not have it | Fails: there is no such model |

- A level a model does not have is always a failure, never the nearest level. The level `ultra` of Codex is refused for every model with its own message: it works with several agents, which a seat does not have.
- The text goes to the provider of the seat and to no other service. An address of another service, such as a router, in the user's settings of the tool or in the environment is not used.
- The check asks the tool, not the service. A login that is there but that the service refuses, such as an expired key, is found only when the text is sent, and is then a failure of PRD-AN.
- A tool that does not answer a question of the check within 60 seconds is ended and fails the seat with that reason.

`ww ask --check SEAT...` only checks, writes no file, and needs neither `--input` nor `--out`. For a good seat it prints the tool, the provider, the model and the level. It ends with 0 when all seats are good and with 2 otherwise. With `--json` it prints a list with an object for each seat:

```json
[{"seat": "astra", "tool": "codex", "provider": "openai", "model": "gpt-6.3-astra", "level": "high",
  "ok": false, "reason": "Codex 0.154.0 does not know gpt-6.3-astra; update Codex", "limits": [], "notes": []}]
```

`level` is `null` when none was given, `reason` is an empty text for a good seat, and `limits` (PRD-AO) and `notes` (PRD-AU, PRD-AX) are lists of sentences.

**With every `--json` of this page** the standard output holds this one JSON value and nothing else. Remarks and refusals go to the error output; after a refusal the standard output is empty.

**After the call** the model is compared once more. When the tool says that another model answered than the one asked for, the seat has failed and its answer is not written. The same model is one of exactly the same name, or of this name with a date after it, `-` and eight digits or `-` and `YYYY-MM-DD`. When the tool does not say which model answered, the answer is handed over and `model_answered` is "unknown". A change that is found this way is found after the text was sent.

**Met when** each row of both tables gives its own message; when one bad seat among good ones keeps every seat from being asked; when an answer by another model is not handed over; and when, with a router in the settings of each tool, the router gets nothing.

### PRD-AQ — Keys and offline machines

Keys, tokens and passwords of these forms are taken out of the text before a program is started, and each is replaced by the mark `[已删除]`. They are the rules walter-worker uses for session summaries:

| Form | What is replaced |
|---|---|
| A private key between its lines `BEGIN` and `END` | All of it |
| A key that begins with `sk-`, `ghp_` and its relatives, `github_pat_`, `glpat-`, `AKIA`, `ASIA`, `AIza`, `GOCSPX-`, `ya29.`, `xoxb-` and its relatives, `xapp-`, `sk_live_`, `sk_test_`, `rk_live_`, `rk_test_`, `hf_`, `npm_` or `SG.`, in the length such keys have; a Slack webhook address; the token of a Telegram bot; a JSON web token, which begins with `eyJ` | All of it |
| A name that holds `password`, `passwd`, `passphrase`, `secret`, `token`, `api key`, `access key`, `private key`, `credential`, `密码` or `口令`, then `=`, `:`, `is` or `是`, then a value of at least four characters. The name may be part of a longer one, such as `DB_PASSWORD` | The value |
| An option such as `--password` with its value | The value |
| The value after `Bearer` or `Basic`, and a cookie | The value |
| The password in an address between `:` and `@`, and after `curl -u` and a name | The password |

- A number after `tokens`, as in "tokens: 1200", and the name of a variable, such as `$DB_PASSWORD`, stay.
- **A secret of another form is sent.** `ww ask` is no safe way for a text that must not leave the machine.
- The program never gets the original text, neither on standard input nor in a file, nor in its arguments.
- What a tool says goes through the same rules before it is cut, printed or written: every reason, also those of the check and in JSON. An answer of a model is written as it is.
- `facts.json` says whether something was taken out of the text, and never what.
- A machine is kept offline when the setting `llm.provider` is `off` ([ARD-AR](../decision-history/walter-worker-swarm-decision-history.md#ard-ar)). Then `ww ask` starts no program, not even for the check, and every seat fails with that reason. `ww models` shows the list it has, starts no tool and fetches nothing, also with `--refresh`, and says why.

**Met when** a text with one secret of each form reaches the started program without them and otherwise unchanged; and with the setting on no program is started and no connection is opened by any of the three commands.

### PRD-AR — The facts of each answer

A call that reaches stage 3 (PRD-AL) has `facts.json` in its folder, also when seats failed. It holds `started` and `ended` (UTC, as `2026-12-28T20:00:00Z`), `keys_removed` (true or false), and `seats`, a list in the order of the command line:

| Field | Value |
|---|---|
| `seat` | The name as it was typed |
| `tool`, `provider` | As defined in the Overview |
| `model_asked` | The model that was asked for |
| `model_answered` | The model that the tool says has answered, or `"unknown"` |
| `level` | The level that was asked for, or `"unknown"` when none was given. None of the three tools says which level the model really used |
| `ok`, `reason` | `true` and an empty text, or `false` and the reason (PRD-AN) |
| `seconds` | From the start of the program to its end, a whole number |
| `tokens_in`, `tokens_out` | The tokens read, those from a cache included, and the tokens written, those of thinking included; `"unknown"` when the tool does not say |
| `file` | The name of the answer file, or `null` |
| `limits` | A list of sentences (PRD-AO), mostly empty |

While the seats are being asked, `ended`, and `ok` and `seconds` of each seat, are `null`. So a file whose `ended` is still `null` after the command is gone belongs to a call that was killed.

What the tool does not tell is `"unknown"`. The model that was asked for is never written as the one that answered only because nothing else is known.

**Met when** the file holds every field for an answered and for a failed seat, and a tool that does not name its model or its tokens leads to `"unknown"`.

### PRD-AS — The list of models

`ww models` prints the models of the three tools: name, tool with provider, price, levels, release date, and whether this machine is ready to use it.

- The price is in US dollars for one million tokens, read and written, as it is for a text of ordinary length. Some models cost more above a certain length, which is not shown.
- **Ready** means that the points of PRD-AP hold on this machine, except the one about the level, because no level is chosen here. It is `yes`, or the reason why not, or `unknown` when it could not be checked. It is found out at every call and not kept. It does not say that the service accepts the login.
- Without options these models are shown, each only when it is not going away or a seat uses it:

  | Tool | Shown | When the tool is missing, or does not answer |
  |---|---|---|
  | Claude Code | The models of `anthropic` in the list | The same, with that reason |
  | Codex | Those the installed Codex knows; and those of `openai` in the list that have levels and came out after the newest of these | All of `openai` that have levels, with that reason |
  | OpenCode | Those of the providers it is logged in to | None; a line says why |

- A tool without a login shows the same models as one with a login, with that reason. For OpenCode there are none then, and a line says that no provider has a login.
- `--all` shows every model of the list, for OpenCode those of all providers. `--tool claude|codex|opencode` shows one tool. The last line says how many models are not shown.
- The command ends with 0 when a list could be shown, also an old one, and with 1 when there is none.

`--json` prints one object. A value that is not known is `null`:

```json
{"fetched": "2026-12-28T20:00:00Z", "problem": "", "new": ["openai/gpt-6.3-astra"], "gone": [], "changes_not_shown": 12,
 "models": [{"tool": "codex", "provider": "openai", "model": "gpt-6.3-astra", "price_in": 8, "price_out": 40,
             "levels": ["low", "medium", "high", "xhigh", "max"], "released": "2026-12-11", "going_away": false,
             "ready": false, "why": "Codex 0.154.0 does not know gpt-6.3-astra; update Codex"}]}
```

`problem` says why the list could not be refreshed. Without any list `fetched` is `null` and `models` is empty.

**Met when** models of all three tools are shown with these facts; when a tool without a login is shown as not ready with that reason; and when each row of the table is shown as it says with the tool missing.

### PRD-AT — How new the list is

- The list is fetched when there is none, and when it is older than seven days at the moment `ww models`, `ww ask` or `ww ask --check` needs it. `ww models --refresh` fetches it at once.
- When it cannot be fetched, the old list and its time stay as they were and are used. The command says how many days old the list is and why it could not be fetched, and goes on. The next call tries again only when the list is older than seven days or `--refresh` is given.
- What is fetched counts as a list when it is valid JSON and has the providers `anthropic` and `openai`, each with at least one model. Anything else counts as not fetched. A price, a family, a release date or levels may be missing for a model. An entry that is not in the form of a model is left out.
- A refresh that is broken off leaves the old list as it was.
- Nothing about the user or the machine is sent with the request, and no key is needed.
- Fetching may take at most 30 seconds.

**Met when** a list of eight days is replaced and one of six days is not; when without a network the old list is shown with its age; and when an empty answer, one without `openai`, and one that breaks off each leave the old list in place.

### PRD-AU — What is new and what is gone

- When a list is replaced, that command compares the old with the new one and names the models that are new and those that are gone. The first list is compared with nothing.
- It names those of Anthropic, of OpenAI and of the providers OpenCode is logged in to, and says how many others there are. `ww models --all` names all of them. A login that comes or goes is no change of the list. `ww ask` prints this on the error output.
- A refresh never changes a seat, a team or any other setting.
- For a seat whose model is gone or marked as going away, `ww models`, `ww ask` and `ww ask --check` say so each time while it is the case, and name the newest model of the same family. A model that is only marked, and that its tool still offers, can be used.
- walter-worker remembers the model of a seat and its family after it is gone, through any number of refreshes, until it is in the list again or no seat has it. A model that never was in the list is not gone; there is no such model (PRD-AP).
- The family of a model, its release date and the mark come from the list. The newest of a family is the one of the same provider and family with the latest release date that is not going away itself; among several of one date, the one with the shortest name, and then the first by the alphabet. A model without a release date counts as the oldest.
- When the newest one is switched off (PRD-AX), the message says so. When the family is not known, or no other model is in it, the message says that none was found.

**Met when** with a prepared older list the new and the gone models are named; when a seat with a gone model gets its message with the name of the newest one, also after a second refresh; and when the settings file is byte for byte what it was.

### PRD-AV — From a session of each tool

The three commands work the same when a session of Claude Code, Codex or OpenCode runs them, and when a person does.

- What the calling session sets for its own commands changes neither the model nor the level nor the text of a seat. A session can ask a seat of its own tool.
- Codex runs commands in a sandbox that has no network by default. There `ww ask` starts no program and sends nothing. It ends with code 2 and says that the command has to run outside the sandbox, and that Codex can ask the user to allow this for the one call. `ww models` shows the list it has, and says that it could not refresh.
- On a Linux that does not let programs open a sandbox, Codex cannot start any command in it, and so not `ww` either. The message is then Codex's own, and the same step outside the sandbox helps.
- walter-worker neither writes nor recommends a rule that allows `ww ask` outside the sandbox for good. With such a rule a session could send any text it can read to the user's seats without a question.
- Asking takes minutes. When the calling session ends the command, PRD-AN holds.

**Met when** the same call brings an answer from inside a real session of each of the three tools, in Codex after the user allowed it, and inside Codex's sandbox without a network the message comes instead of an error of the network.

### PRD-AW — Teams

A team maps names of roles to seats. Teams stand in the setting `ask.teams`, and `ask.team` names the one that is used when none is named. Both can stand in the user's file, for all projects, and in a project's own `.ww/walter-worker.json`, for that project. The project's file is read only in a project of the catalog, as for every setting.

```json
{"ask": {"team": "mine", "teams": {"mine": {"main": "opus", "critic": "astra", "test-plan": ["glm", "astra"]}}}}
```

- A role holds the name of one seat or a list of different ones, never a model named directly, and never none. A team has at least one role.
- **What a project may decide.** The user puts a project into the catalog. From then on its file can choose any seat that the user has not switched off, those that come with walter-worker included, and so also the services that a text goes to. It cannot bring in a seat, a model or a service of its own, and it cannot undo a switch (PRD-AX).
- Three teams come with walter-worker, and `ask.team` is `claude` when nothing is set:

  | Team | `main` | `critic` | `test-plan` |
  |---|---|---|---|
  | `claude` | `opus` | `fable` | `fable` |
  | `claude-codex` | `opus` | `astra` | `astra` |
  | `big-group` | `opus` | `astra` | `glm`, `deepseek`, `astra` |

- A team of the project replaces one of the user of the same name as a whole, and one of the user replaces one that comes with walter-worker. All others stay. The names of the roles are free; walter-worker gives them no meaning.
- `ww team show [NAME]` prints a team as JSON: `team` (its name), `from` (the file it stands in, or `walter-worker`), `chosen_by` (what named this team: `command line`, the file that holds `ask.team`, or `walter-worker`), and `roles`, which maps each role to a list of seats, each with `seat`, `tool`, `provider`, `model` and `level` (`null` when none is given). A role with one seat is a list of one.
- It ends with 2 and a reason when there is no such team, naming those there are, or when the team is not in the form above or a role names a seat that does not exist, naming the role and the seat. A mistake in another team does not matter. It does not check the seats as PRD-AP does.

**Met when** a team set for one project is printed in that project and the user's elsewhere; the same for `ask.team`; when `from` and `chosen_by` name the right file; when a broken team stops only the command that asks for it; and all three teams are printed with nothing set.

### PRD-AX — Switching off a model or a provider

The setting `ask.off` is a list of what may not be asked. By default it is empty and everything is allowed.

- An entry with `/` names one model at one provider, such as `deepseek/deepseek-v4-pro` or `openai/gpt-6.3-astra`.
- An entry without `/` names a provider, such as `deepseek`, or a model at every provider, such as `gpt-6.3-astra`.
- Capital letters do not matter. An entry without `/` that is the name of a provider and of a model switches off both.
- An entry is compared with the provider and the model of the seat itself. It works the same when the list of models is old, is missing, or does not have the model or the provider. The check adds a note for an entry that fits nothing in the list, because it may be a typing error; the entry stays in force.
- A provider that passes the text on to another one counts under its own name. With `openai` switched off, `opencode:opencode/gpt-6.3-astra` is still allowed, because OpenCode's own service gets that text.
- A seat that is switched off fails the check with that reason, and nothing is sent (PRD-AP). `ww models` shows the model with that reason.
- The setting is read only from the user's own file.

**Met when**, with a provider switched off, each seat of it fails the check with that reason, no program is started for any seat of the call, and a seat of another provider asked alone still answers; and when an entry stops a model that is not in the list.

## Out of Scope

- Deciding who does what, and writing, criticizing or judging a document. That is `model-team`: its program is cicidi/walter-worker#279, and its skill is in the-super-lab (ARD-AS).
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
- **Resources:** not given: no budget was named for the calls that try this with real models. The owner decides about them. On 2026-12-28 the owner allowed the OpenAI key for the review of these documents and one test plan, not for more (cicidi/walter-worker#279).
- **Tools:** Claude Code, Codex and OpenCode, each logged in, for the trials with real programs. On 2026-12-28 only `openai/gpt-6.3-astra` had answered, through OpenCode; the owner's Codex was not logged in, and its version 0.154.0 does not know the model of the seat `astra`. The automated tests use stand-ins and need neither the tools nor a network.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | PRD-AL to PRD-AX (cicidi/walter-worker#272) |
| 0.1.1 | 2026-12-28 | PRD-AP: what the check cannot see |
| 0.1.2 | 2026-12-28 | Where `model-team` belongs (ARD-AS); `ww team show` |
| 0.2.0 | 2026-12-28 | After the review by Astra: three stages of a call, when an answer counts, one exception to PRD-AO, who knows which model exists, the forms of keys, a project's rights, no lasting rule for Codex, and what a test needs of each |
