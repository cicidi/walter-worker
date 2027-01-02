---
feature: walter-worker-swarm
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# walter-worker Swarm — PRD: asking other models

This is a part of the [PRD](walter-worker-swarm-prd.md). A session of Claude Code (Opus 5.6) wrote it, and two other models reviewed it on 2026-12-28: first `gpt-6.3-astra`, then `claude-fable-5-2`, which did not know the first review. It says what the commands `ww ask`, `ww team show` and `ww models` do. The test plan is written from this page and the [decision history](../decision-history/walter-worker-swarm-decision-history.md) alone ([ARD-AP](../decision-history/walter-worker-swarm-decision-history.md#ard-ap)), so everything a test can observe stands here. How it is built is in the [design](../design/walter-worker-swarm-design-asking-models.md).

## Overview

The owner wants to give roles to different models in one sentence, for example "DeepSeek, GLM and Astra each write a test plan, Claude is the judge" (cicidi/walter-worker#272). Today a session cannot do that. `ww task run` starts only Claude Code and Codex, needs an issue for every job, and lets the other agent see the whole checkout. Nothing knows which program a model belongs to, which models exist, or which of them work on this machine.

With this part, a session gives a text to one or more models by a short name and gets each answer back as a file. The models return text and do nothing else. Who writes, who criticizes and who judges is the matter of `model-team`, a later part of walter-worker (cicidi/walter-worker#279) that is built on what this page describes ([ARD-AS](../decision-history/walter-worker-swarm-decision-history.md#ard-as)). A skill in the-super-lab tells a session when to use it (cicidi/the-super-lab#133).

These words are used throughout:

- A **tool** is one of the three programs through which a model is reached: Claude Code (`claude`), Codex (`codex`) and OpenCode (`opencode`).
- A **provider** is the service that a tool sends the text to. For Claude Code it is always `anthropic` and for Codex always `openai`. For OpenCode it is the first part of the model's name, such as `deepseek` in `deepseek/deepseek-v4-pro`.
- A **level** is how much effort the model spends before it answers, such as `low` or `high`. Each model has its own set of levels, and some have none.
- A **seat** is a tool, a model and a level under a short name, such as `astra`.
- A **team** is a named set of roles, each with one or more seats. It is not an agent team, the group of Claude Code sessions of which the rest of this feature speaks.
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
- As the owner, I want to be told which seat does not work before anything is sent, so that I can stop or choose again.
- As a session that wrote a document, I want criticism from a model that sees only the document, so that it does not repeat my own opinion.
- As the author of `model-team`, I want teams, results and reasons as data, so that a program can read them.

## Functional Requirements

Each requirement is one section. The line **Met when** says what must be seen for it to count as met. "The program is started" means that the tool is started in order to send the text; the check starts the tools too, but never with the text.

### PRD-AL — One command for every model

`ww ask SEAT... --input FILE --out FOLDER [--minutes N]` first checks every seat (PRD-AP) and then sends the text of the file to each seat that passed, and writes each answer into the folder. The form is the same for all three tools.

- `--input -` reads the text from standard input. The text is UTF-8.
- A file that is never sent ([PRD-BQ](walter-worker-swarm-prd-model-team.md#prd-bq--handing-over-material)), such as walter-worker's settings file or a key file that a setting names, is refused as `--input`, also behind a link.
- `--role`, `--team` and `--about` say what the call is for. They change nothing about it and go into its [record](walter-worker-swarm-prd-call-record.md) (PRD-BD).
- `--out` is made at the beginning of stage 3 when it does not exist. A call that ends before leaves no folder.
- The answer of a seat goes to `<name>.md`, exactly as the model gave it. The name is that of the seat. For a model named directly it is what was typed, with every character other than the letters `A` to `Z` and `a` to `z`, digits, `.`, `_` and `-` replaced by `-`.
- `ww ask` prints one line per seat to the standard output: its name, whether it answered, the time, and the file or the reason. The line of a seat that failed the check comes when the folder is taken and before any text is sent; when no seat passed the check, no folder is needed for it. The answers are not printed. The exact words of a line are not fixed, because a program reads `facts.json`.
- walter-worker sets no limit to the length of the text. A text that is too long for a model makes its seat a failed one, with the words of the tool.
- `--minutes` is the time limit for each seat, a whole number, 20 by default, at least 1 and at most 1440, which is a day.

A call goes through three stages, and each has its own end:

| Stage | What can end the call here | Exit code | Files |
|---|---|---|---|
| 1. The call is read | An unknown option, a wrong `--minutes`, `--json` without `--check`, no `--out` without `--check`; a broken setting (PRD-AM); a name that is no seat and no model (PRD-AM); a text that is missing, is not UTF-8, or holds only spaces and line ends; an output folder that cannot be written; a `facts.json` or an answer of this call's name that is there already; two names that lead to the same file, capital letters not counted | 2 | None |
| 2. The seats are checked | That no seat passes the check (PRD-AP) | 2 | None |
| 3. The seats are asked | A second call that has taken the folder in the meantime: code 2, no file. Otherwise nothing: each seat answers or fails by itself (PRD-AN) | 0 when every seat of the call answered, else 1, also when a seat failed the check | `facts.json` and one file for each answer |

A call that is ended from outside ends with 130 in every stage. A **refusal** is an end in stage 1, and the second call of stage 3: its reason goes to the error output, and the standard output stays empty.

- `facts.json` is made at the beginning of stage 3, before any program gets the text, and only if no such file is there. So of two calls with the same folder at the same time, one is refused.
- An answer never goes over a file that is there, and does not follow a link. Nobody sees half an answer under its final name.
- An answer that cannot be saved, for example because the disk is full, makes its seat a failed one. When `facts.json` cannot be saved at the end, the command says so and ends with 1. The answers that were saved stay, and the file keeps its first form (PRD-AR).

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

- What stands after the last `@` is the level. One case is different: when the list of models has a model of the whole name, `@` included, such as `requesty/gpt-6-luna@us`, that model is meant, without a level. This is decided in stage 2, when the list is as new as PRD-AT asks.
- A provider, a model or a level that is empty, holds a space, or begins with `-` is refused.
- The setting is read only from the user's own file. In a project's file it is ignored, and `ww config show` says so.
- A setting that cannot be used stops the command that needs it, with code 2 and the reason. The seats that come with walter-worker never step in for a setting that is broken:

  | What is broken | `ww ask` | `ww team show` | `ww models` |
  |---|---|---|---|
  | `ask.seats`: one seat in a wrong form or with an unknown tool | Stops | Stops | Shows the list and names the setting |
  | `ask.off`: neither a list of texts nor one text. One text is split at its commas, as in every list of the settings | Stops | Goes on | Shows the list, with "unknown" for whether a model can be used |
  | `llm.provider`: neither `claude` nor `off` (PRD-AQ) | Stops | Goes on | Starts no tool. Shows the list, with "unknown" for whether a model can be used |
  | `ask.team` or `ask.teams` | Goes on | Stops when it is about the team that is asked for (PRD-AW) | Goes on |
  | The user's file cannot be read or is no valid JSON | Stops | Stops | Starts no tool, because nobody knows what the user switched off. Shows the list, with "unknown" for whether a model can be used |
  | The project's file cannot be read or is no valid JSON | Goes on | Stops | Goes on |

**Met when** changing only the setting makes the next call go to the other tool, model or level; a model named directly is asked without a seat; and a broken setting stops the command and names what is wrong.

### PRD-AN — Several seats at once

All seats that passed the check are asked at the same time, each with its own time limit. A seat that fails, in the check or later, does not stop the others. walter-worker asks each seat once and never tries a failed one again.

A seat has **answered** when all of these are true: its program ended with code 0, the tool reported the end of the answer, and the answer holds more than spaces and line ends. The answer is the text that the tool gives as the model's reply. What the tool marks as thinking, and what it writes about its own work, is not part of it. When the reply comes in several pieces, they are put together in their order.

In every other case the seat has failed, and its reason says which:

| What happened | The reason says |
|---|---|
| Its program could not be started | The system's own words |
| The time limit was reached | How many minutes, and that it was stopped |
| The tool reported an error, such as a refused login or a full account | The tool's own words |
| The tool ended without an answer, with an empty one, or with a code other than 0 | That, and the code |
| The tool says that the answer was cut off, for example because it grew too long | That it is not complete |
| The tool says that another model answered, or that more than one did | The names (PRD-AP) |
| The answer could not be saved | The system's own words |
| The call was ended from outside | That it was stopped |

- What the tool reports last counts. When it ends with an error, the seat has failed, whatever text came before. An error that the tool gets over by itself, such as a connection that it opens again, is none.
- A tool may send the text again by itself when its service refuses it for the moment. On 2026-12-28 Codex did this up to 30 times, and OpenCode went on until it was stopped. The time limit is what ends it.
- A failed seat has no answer file, even when part of an answer had arrived.
- Keys are taken out of a reason first (PRD-AQ), and then it is cut to 300 characters.
- An answer is written as soon as its seat is done, so that a later failure takes nothing away.
- When the time of a program is up, it is ended together with every program that it started. This holds for the programs of the check too, and for a program that has made itself independent of the one that started it. On a Mac such a program is found only as long as its starter still runs.
- What a program leaves running when it ends by itself is ended too. It costs no answer: the answer counts from the moment the program itself has ended.
- When `ww ask` itself is ended by Ctrl-C, by the signal TERM or because its terminal closes, all started programs are ended the same way. In stage 3, from the moment `facts.json` is there, the answers that are finished stay, and `facts.json` is written with its end and with the other seats as stopped. In the stages before it, and with `--check`, no file is written.
- The signal KILL cannot be answered. The started programs then run to their own end, and nobody reads their answers.

**Met when**, of three seats of which one is broken, two answer files and one reason come back with exit code 1, once with a seat that fails the check and once with one that fails later; when an error that the tool gets over leaves the answer good; when each row of the table gives its reason and no answer file; and when after a time limit, after Ctrl-C, after TERM and after the terminal was closed, during the check and while asking, no started program is left running.

### PRD-AO — The model sees only the text

The model gets the text as the message of the user, and this one sentence of walter-worker as the instruction: `Answer the text you are given. You have no tools and see no files.` It has no tool: it cannot read a file, run a command, look something up on the web, start another agent, or change anything.

- The text is sent as it is. Only two things may change it: the keys that are taken out (PRD-AQ), and an empty line before a text that begins with `/`.
- Naming a file or a command in the text does not bring its content to the model. This holds for a plain path, `@/path`, `@../path`, a `file://` address, a markdown link, a command in backquotes with `!` before it, and `$name` of an installed skill.
- A text that begins with `/`, such as `/usage`, is sent as text and not carried out as a command of the tool.
- The user's own instruction files (`CLAUDE.md`, `AGENTS.md`), notes, skills, plugins and hooks are not sent and do not run. This holds for the user's settings folders, for the folder in which `ww ask` is called, and for every folder above the tool's working folder.
- The tool itself may add its own name, the model's name, the date, the operating system, the shell and the path of its working folder, in which no file of the user's lies. Nothing else.
- No other model gets the text, also not for a side task such as making a title.
- The call leaves no conversation in the history of the tool.

**What a call cannot keep out.** A tool reads settings at many places, and an update can add one. So walter-worker does not list places to leave out. OpenCode gets a home folder of its own for the call, with nothing in it but the login of the seat. Claude Code and Codex renew their logins in the user's own folders and have to use them; for them the options of the call leave the user's settings out. Where a place stays that could lead the text to another address or give the model a tool, the seat fails the check, and the reason names the file:

| Tool | The seat fails the check when this is there |
|---|---|
| Claude Code | Variables under `env` in its file `.claude.json` or `.claude/.config.json` |
| Codex | A variable in the file `.env` of its settings folder; settings of an organization, as a file in `/etc/codex`, from the management of a Mac, or handed out with the login |
| OpenCode | Settings of an organization, in `/etc/opencode` or from the management of a Mac; a login of a company that brings settings along, when the seat's own login is one that OpenCode renews |

A key or a login that a tool gets is that of the seat's own provider, in the check as in the call. Two cases are different. A login that OpenCode renews can only be used in the file with all its logins. And `ww models` asks OpenCode about all providers at once, so it passes on what all of them need; no text is sent then. A provider that the user defined in OpenCode's own settings, and a login that is kept outside OpenCode, such as that of a cloud company in a file of its own, cannot be used for a seat.

**Two exceptions are allowed**, and no other. In both the check says so on a line of its own under the seat, `limits` in `facts.json` holds the same sentence, and the seat stays usable:

- Codex always sends the file `AGENTS.md`, or `AGENTS.override.md`, of its own settings folder when there is one ([ARD-AR](../decision-history/walter-worker-swarm-decision-history.md#ard-ar), point 11).
- On a machine that an organization manages, Claude Code keeps the hooks and settings of the organization. walter-worker cannot switch them off. The check looks for `managed-settings.json` and the folder `managed-settings.d` in `/etc/claude-code`, or on a Mac in `/Library/Application Support/ClaudeCode`. Settings that an organization hands out over the network leave no such file, and the check does not see them.

The check also asks the installed Codex whether it still knows every setting and feature that this section needs. If it does not, the seat fails the check with Codex's own words. For Claude Code and OpenCode no such question exists: what an update of them changes is found by the script below.

**How this is shown.** A script of the repository starts the real programs with the same function that `ww ask` uses for the command line and the environment. The function has one more argument, the address of a service, and takes only an address on the machine itself. No option, setting or variable reaches this argument, so `ww ask` cannot be led to another service with it. A test compares both forms: they differ in the address and in the invented key that goes with it, and in nothing else. One call of each tool in the script is the unchanged `ww ask`; for it the script stands in for the whole internet and notes every address that is asked for. The script is run by hand, costs nothing, and prints the version of each tool.

**Met when**, for each tool, all of these are seen with the service of the script:

- With a text that names a file outside the working folder in every way listed above, no request holds the file's content.
- When the service asks for the tools to read a file, run a command, change a file, search the web and start an agent, none of it happens.
- With an instruction file, a skill and a hook in the user's settings, in the calling folder and in the home folder, no request holds their words and the hook does not run. The exception above is the only one.
- With such settings at every place that the tool is known to read, the text goes to the service of the seat and to no other address, also from the unchanged `ww ask`; and each row of the table above fails the check.
- With a service that answers, one text leads to one request that holds it.
- Afterwards the history of the tool holds no new conversation.

With the real services, a text that asks for the file brings an answer without its content.

### PRD-AP — Checked before anything is sent

Before the first text is sent, every seat of the call is checked, and each one that fails is named with its reason. A seat that failed gets no text. The others are asked (PRD-AN), and the call ends with 1. When no seat passes, nothing is sent, no file is written, and the call ends with 2. Whoever wants all seats or none runs `ww ask --check` first. **walter-worker never puts another model in a seat's place.**

The points are checked in this order, and a seat's reason is the first one that fails:

| Point | When it fails, the message says |
|---|---|
| The seat's tool is allowed by `llm.provider` (PRD-AQ) | That the setting keeps texts from this tool |
| The command does not run in a sandbox without network (PRD-AV) | That it must run outside the sandbox, and how |
| Neither the model nor its provider is switched off (PRD-AX) | That it is switched off, and by which entry |
| The tool's program is on the PATH, and not in a place where a session writes (see below) | Which program is missing, or where the refused one lies |
| No settings are in force that the call cannot keep out (PRD-AO) | Which file holds them |
| The tool is logged in, for OpenCode at this provider | That there is no login, and the command that makes one |
| The model exists | See below |
| The model has the level | Which levels it has, or that it has none |

**Where a tool's program may lie.** A session could put a program of the same name into a folder that it can write in. So the first program of that name on the PATH is refused, and no later one is taken in its place, when it is found through an entry of the PATH that is no full path, or when the program or the file it links to lies in one of these places:

- a project of the catalog or a worktree of one, whichever folder the command is called from;
- the calling folder or the checkout it belongs to. The home folder and the folders above it do not count as a calling folder, because the tools themselves are often installed below the home folder;
- `/tmp`, and the folder that `TMPDIR` names.

A started tool looks up programs too. As its PATH it gets the folder in which its own program was found and the system's folders `/usr/local/bin`, `/usr/bin` and `/bin`, and nothing else of the caller's PATH. One case stays open: a folder on the PATH in which a session writes and which is in none of these places, such as one of a project that is not in the catalog.

**Who knows whether a model and a level exist.** For Codex and OpenCode it is the installed program. For Claude Code, which has no command that lists its models, it is the list of models (PRD-AS). What the other source says changes only the message:

| Tool | The program | The list of models | Result |
|---|---|---|---|
| Codex | Knows it | Any | Good, with the levels that Codex names |
| Codex | Does not | Has it under `openai`, not as gone or going away | Fails: the installed Codex, with its version, does not know the model; update Codex |
| OpenCode | Offers it | Any | Good, with the levels that OpenCode names |
| OpenCode | Does not | Has it, not as gone or going away | Fails: OpenCode does not offer the model |
| Claude Code | Cannot say | Has it under `anthropic`, not as gone | Good, with those levels of the list that the installed Claude Code knows |
| Claude Code | Cannot say | There is no list, and none can be fetched | Fails: the model cannot be checked |
| Codex, OpenCode | Does not | Has it as gone or going away | Fails: the model is gone or goes away; names the newest of its family (PRD-AU) |
| Claude Code | Cannot say | Has it as gone | The same |
| Codex, OpenCode | Does not | There is no list, and none can be fetched | Fails: there is no such model, as far as the tool knows |
| Any | Does not, or cannot say | Does not have it | Fails: there is no such model |

- A level a model does not have is always a failure, never the nearest level. Two of the levels that Codex names are refused for every model, each with its own message. `ultra` works with several agents, which a seat does not have. `persistent` is for the long tasks of a session: a single text is answered without thinking there, and the model is given a tool.
- The text goes to the provider of the seat and to no other service. An address of another service, such as a router or a company's gateway, in the user's settings of the tool or in the environment is not used. This holds for Claude Code too when it is set up for the Claude of another company's cloud. The setting `llm.keep_claude_env` says that Claude is reached only that way; with it on, a seat of Claude Code fails the check with that reason. Variables alone are no sign: they are not passed on.
- A key in the variable `ANTHROPIC_API_KEY` is not used either, as for the summaries, because each call with it would be paid by use. The seat needs the login of Claude Code.
- The check asks the tool, not the service. A login that is there but that the service refuses, such as an expired key, is found only when the text is sent, and is then a failure of PRD-AN.
- A tool that does not answer a question of the check within 60 seconds is ended and fails the seat with that reason.

`ww ask --check SEAT...` only checks, writes no file, and needs neither `--input` nor `--out`. With `--input` it also says which places of the text would be replaced (PRD-AQ), on the error output when `--json` is given. For a good seat it prints the tool, the provider, the model and the level. It ends with 0 when all seats are good and with 2 otherwise. With `--json` it prints a list with an object for each seat:

```json
[{"seat": "astra", "tool": "codex", "provider": "openai", "model": "gpt-6.3-astra", "level": "high",
  "ok": false, "reason": "Codex 0.154.0 does not know gpt-6.3-astra; update Codex", "limits": [], "notes": []}]
```

`model` is the model's name without the provider, for all three tools and in every output of this page. `level` is `null` when none was given, `reason` is an empty text for a good seat, and `limits` (PRD-AO) and `notes` (PRD-AU, PRD-AX) are lists of sentences.

**With every `--json` of this page** the standard output holds this one JSON value and nothing else. Remarks and refusals go to the error output. A seat that fails with `--check --json` is no refusal: it stands in the list, and the code is 2.

**After the call** the model is compared once more. When the tool says that another model answered than the one asked for, the seat has failed and its answer is not written. The same model is one of exactly the same name, or of this name with a date after it, `-` and eight digits or `-` and `YYYY-MM-DD`. This form of a date is known from Anthropic and OpenAI. DeepSeek writes four digits, as in `deepseek-v4-pro-0813`; that matters only when OpenCode begins to name the model. When the tool does not say which model answered, the answer is handed over and `model_answered` is "unknown". A change that is found this way is found after the text was sent.

**Met when** each row of both tables gives its own message; when a program in each of the places above is refused and not started, also with the command called from another folder; when a program that a tool looks up is not taken from a further folder of the caller's PATH; when a bad seat among good ones gets no text and is named before the first text is sent; when a call of only bad seats sends nothing; when an answer by another model is not handed over; and when, with a router in the settings of each tool, the router gets nothing.

### PRD-AQ — Keys, and `llm.provider: off`

Keys, tokens and passwords are taken out of the text before a program is started, and each is replaced by the mark `[已删除]`. The forms are those walter-worker knows for session summaries:

| Form | What is replaced |
|---|---|
| A private key between its lines `BEGIN` and `END`. Without the line `END`, the lines of key characters that follow `BEGIN` directly | All of it |
| `sk-` with 16 characters or more after it; `ghp_`, `gho_`, `ghu_`, `ghs_`, `ghr_` with 20; `github_pat_` with 20; `glpat-` with 16; `AKIA`, `ASIA` with exactly 16; `AIza` with 30; `GOCSPX-`, `ya29.` with 20; `xoxb-` and its relatives, `xapp-` with 10; `sk_live_`, `sk_test_`, `rk_live_`, `rk_test_` with 10; `hf_`, `npm_` with 20; `SG.` with two parts of 16; a Slack webhook address; the token of a Telegram bot; a JSON web token, which begins with `eyJ` | All of it |
| A name that holds `password`, `passwd`, `passphrase`, `secret`, `token`, `api_key`, `access_key`, `private_key` (each of these three also with `-` or as one word) or `credential`, or that is `pwd`, `密码`, `密钥` or `口令`; then `=`, `=>`, `:`, `is`, `是` or `为`; then a value of at least four characters. The name may be part of a longer one, such as `DB_PASSWORD` | The value |
| An option such as `--password` with its value, and a value between tags such as `<password>` | The value |
| After `Bearer` or `Basic` a value of 12 characters or more; the value after `Authorization:`; a cookie | The value |
| The password in an address between `:` and `@`, and after `curl -u` and a name | The password |

- **An ordinary sentence stays as it is.** For the summaries the rules may take out too much. A text that is to be reviewed must arrive as it was written, so these stay here that the summaries lose: one ordinary word of letters after `is`, `是` or `为`, or after a name with `tokens`; one word of small letters after `Bearer` or `Basic`; a number after a name with `token`; and the name of a variable, such as `$DB_PASSWORD`. "The token is refreshed every hour" and "`--token-budget 4000`" arrive unchanged. Chinese has no spaces between words, so a value that begins with a Chinese character after `is`, `是` or `为` is a sentence and stays.
- **The price of that:** a password that is one plain word in a sentence, as in "the password is hunter", and a code of digits after `token` are sent. So is every secret of another form. `ww ask` is no safe way for a text that must not leave the machine.
- **The caller learns what was replaced.** `ww ask` prints on the error output how many places were replaced, with the line and the kind of each, before the text is sent, and never the value. `facts.json` keeps the same (PRD-AR). `ww ask --check --input FILE` prints it without sending anything.
- The program never gets the original text, neither on standard input nor in a file, nor in its arguments.
- What a tool says goes through the same rules before it is cut, printed or written: every reason, also those of the check and in JSON. An answer of a model is written as it is.

**`llm.provider: off`.** The owner decided on 2026-12-25 that `off` is about models asked through an API and that `claude -p` stays in use (memory-platform [QUES-S](../../memory-platform/design/memory-platform-design.md)). `ww ask` follows that:

- With `off`, every seat of Codex and of OpenCode fails the check with that reason, and neither program is started, also not by `ww models`. A seat of Claude Code is `claude -p` and can be asked.
- A machine on which `ww ask` is to send nothing at all has `anthropic` in `ask.off` besides (PRD-AX). Then no program is started.
- Fetching the list of models sends nothing of the user's (PRD-AT) and goes on.

The owner confirmed this on 2026-12-28 ([ARD-AX](../decision-history/walter-worker-swarm-decision-history.md#ard-ax)).

**Met when** a text with one secret of each form reaches the started program without them, and the places are named with line and kind; when a page of ordinary sentences about tokens, passwords and logins, with a line `BEGIN` that has no `END`, arrives character for character; when with `off` a seat of Codex and one of OpenCode fail and one of Claude Code answers; and when with `off` and `anthropic` in `ask.off` no program is started.

### PRD-AR — The facts of each answer

A call that reaches stage 3 (PRD-AL) has `facts.json` in its folder, also when seats failed. It holds `call` (the id of the call's record, PRD-BD), `started` and `ended` (UTC, as `2026-12-28T20:00:00Z`), `pid` (the number of the command's process), `replaced` (a list with `line` and `kind` for each place of PRD-AQ, empty when there was none), and `seats`, a list in the order of the command line:

| Field | Value |
|---|---|
| `seat` | The name as it was typed |
| `tool`, `provider` | As defined in the Overview |
| `model_asked` | The model that was asked for |
| `model_answered` | The model that the tool says has answered, or `"unknown"`. It is the service's own word: one line of at most 100 characters, without any that steer the terminal |
| `level_asked` | The level that was asked for, or `null` when none was given. None of the three tools says which level the model really used |
| `ok`, `reason` | `true` and an empty text, or `false` and the reason (PRD-AN) |
| `seconds` | From the start of the program to its end, a whole number; `null` for a seat that failed the check |
| `tokens_in`, `tokens_out` | The tokens read, those from a cache included, and the tokens written, those of thinking included; `"unknown"` when the tool does not say, or says something that is no such number |
| `file` | The name of the answer file, or `null` |
| `limits` | A list of sentences (PRD-AO), mostly empty |

The file is always replaced as a whole, so nobody reads half of one. While the seats are being asked, `ended`, and `ok` and `seconds` of each seat, are `null`. So a file whose `ended` is still `null` after the process `pid` is gone belongs to a call that was killed, or that could not save the file at its end. Every other end of a call writes `ended`. Nothing that a service says of itself, and no letter that cannot be written or printed, ends a call or costs an answer.

What a tool was asked and does not tell is `"unknown"`, as cicidi/walter-worker#272 wants it. `null` means that there is no value: no level was given, or the seat was never asked, which also holds for its `model_answered` and tokens. All outputs of this page use `null` in this sense. The model that was asked for is never written as the one that answered only because nothing else is known.

**Met when** the file holds every field for a seat that answered, one that failed and one that failed the check, and a tool that does not name its model or its tokens leads to `"unknown"`.

### PRD-AS — The list of models

`ww models` prints the models of the three tools: name, tool with provider, price, levels, release date, and whether this machine is ready to use it.

- The price is in US dollars for one million tokens, read and written, as it is for a text of ordinary length. Some models cost more above a certain length, which is not shown. Where the list has the price 0, the table shows `plan or free`, and the JSON 0: a plan is paid for in another way.
- **Ready** means that the points of PRD-AP hold on this machine, except the one about the level, because no level is chosen here. It is `yes`, or the reason why not, or `unknown` when it could not be checked. It is found out at every call and not kept. It does not say that the service accepts the login.
- One rule holds for all tools: the models that the list has for the tool's providers are shown, and those that the installed tool knows besides. One that is going away is shown only when a seat uses it. The providers are:

  | Tool | Providers | When the tool is missing, does not answer, or is kept off (PRD-AQ) |
  |---|---|---|
  | Claude Code | `anthropic` | The same models, with that reason |
  | Codex | `openai`, only models that have levels; the others make pictures, speech or numbers | The same models, with that reason |
  | OpenCode | Those it is logged in to | None; a line says why |

- A tool without a login shows the same models as one with a login, with that reason. For OpenCode there are none then, and a line says that no provider has a login.
- `--all` shows every model, also those going away, and for OpenCode those of all providers. `--tool claude|codex|opencode` shows one tool. The last line says how many models are not shown.
- The command ends with 0 when a list could be shown, also an old one, and with 1 when there is none.

`--json` prints one object:

```json
{"fetched": "2026-12-28T20:00:00Z", "problem": "", "compared": "2026-12-28T20:00:00Z", "new": ["openai/gpt-6.3-astra"], "gone": [],
 "changes_not_shown": 12, "seats": [{"seat": "old", "model": "openai/gpt-5.4", "state": "going away", "newest": "openai/gpt-5.5"}], "not_shown": 41,
 "models": [{"tool": "codex", "provider": "openai", "model": "gpt-6.3-astra", "price_in": 8, "price_out": 40,
             "levels": ["low", "medium", "high", "xhigh", "max"], "released": "2026-12-11", "going_away": false,
             "ready": false, "why": "Codex 0.154.0 does not know gpt-6.3-astra; update Codex"}]}
```

| Field | Value |
|---|---|
| `fetched`, `problem` | When the list was fetched, or `null` without a list; why it could not be refreshed, or an empty text |
| `compared`, `new`, `gone`, `changes_not_shown` | The last comparison of two lists (PRD-AU): its time or `null`, two lists of `provider/model`, and how many others there were |
| `seats` | A seat whose model is `gone` or `going away`, with the newest of its family or `null` (PRD-AU). Without `--json` this is a sentence for each |
| `not_shown` | How many models are left out |
| `price_in`, `price_out`, `released` | Numbers and a date, or `null` when the list has none |
| `levels` | A list, empty for a model without levels |
| `ready`, `why` | `true` and an empty text; `false` and the reason; `null` and the reason why it could not be checked |

**Met when** models of all three tools are shown with these facts; when a tool without a login is shown as not ready with that reason; and when each row of the table is shown as it says with the tool missing.

### PRD-AT — How new the list is

- The list is fetched when there is none, and when it is older than seven days at the moment `ww models`, `ww ask` or `ww ask --check` needs it. `ww models --refresh` fetches it at once.
- When it cannot be fetched, the old list and its time stay as they were and are used. The command says how many days old the list is and why it could not be fetched, and goes on. Every later call tries again, as long as the list is older than seven days. The list that OpenCode keeps for the user is not touched: for a call it fetches a new one into its own home folder, and uses the one inside the program when it cannot.
- What is fetched counts as a list when it is valid JSON and has the providers `anthropic` and `openai`, each with at least one model. Anything else counts as not fetched. A price, a family, a release date or levels may be missing for a model. An entry that is not in the form of a model is left out. The form is an object under the model's name, and the name is not empty and holds no space and no control character; the same holds for the name of a provider.
- A refresh that is broken off leaves the old list as it was.
- A kept file that is damaged counts as no list. No control character from the list is ever printed.
- When two calls need a refresh at once, one of them fetches the list, and the other waits for it and uses it. So the comparison is not lost.
- Nothing about the user or the machine is sent with the request, and no key is needed.
- Fetching may take at most 30 seconds.

**Met when** a list of eight days is replaced and one of six days is not; when without a network the old list is shown with its age, and the next call tries again; and when an empty answer, one without `openai`, and one that breaks off each leave the old list in place.

### PRD-AU — What is new and what is gone

- When a list is replaced, the old one is compared with the new one, and the result is kept with the list until the next comparison. `ww models` names the models that are new and those that are gone, with the date, at every call. So the owner sees it too when a session's `ww ask` made the refresh. The first list is compared with nothing.
- It names those of Anthropic, of OpenAI and of the providers OpenCode is logged in to, and says how many others there are. `ww models --all` names all of them. A login that comes or goes is no change of the list. `ww ask` only says on the error output that the list was refreshed and that `ww models` tells what changed.
- A refresh never changes a seat, a team or any other setting.
- For a seat whose model is gone or marked as going away, `ww models`, `ww ask` and `ww ask --check` say so each time while it is the case, and name the newest model of the same family. A model that is only marked, and that its tool still offers, can be used.
- walter-worker remembers the model of a seat and its family after it is gone, through any number of refreshes, until it is in the list again or no seat has it. A model that never was in the list is not gone; there is no such model (PRD-AP).
- The family of a model, its release date and the mark come from the list. The newest of a family is the one of the same provider and family with the latest release date that is not going away itself. A special form is left out: a model whose name is that of another one of the family, then `-` and a word, as `gpt-6-luna-healthcare` beside `gpt-6-luna`. A number after the name is no special form: `claude-opus-5-6` is not one of `claude-opus-5`. Among several of one date it is the one with the shortest name, and then the first by the alphabet. A model without a release date counts as the oldest.
- When the newest one is switched off (PRD-AX), the message says so. When the family is not known, or no other model is in it, the message says that none was found.

**Met when** with a prepared older list the new and the gone models are named, also by the second call after the refresh; when a seat with a gone model gets its message with the name of the newest one, also after a second refresh; when a newer special form is not named as the newest, and `claude-opus-5-6` is named beside `claude-opus-5`; and when the settings file is byte for byte what it was.

### PRD-AV — From a session of each tool

The three commands work the same when a session of Claude Code, Codex or OpenCode runs them, and when a person does.

- What the calling session sets for its own commands changes neither the model nor the level nor the text of a seat. A session can ask a seat of its own tool.
- Codex runs commands in a sandbox that has no network by default. `ww ask` knows it by two signs together: the variable `CODEX_SANDBOX_NETWORK_DISABLED` is `1`, and the system has no way to an address outside the machine. The variable alone is no sign, because Codex sets it for a command outside the sandbox too. Looking for the way sends nothing. In the sandbox `ww ask` starts no program and sends nothing. It ends with code 2, says that the command has to run outside the sandbox, and prints the whole command with the full path of `ww`. Codex can then ask the user to allow the one call. `ww models` shows the list it has, and says that it could not refresh.
- On a Linux that does not let programs open a sandbox, Codex cannot start any command in it, and so not `ww` either. The message is then Codex's own, and the same step outside the sandbox helps.
- A rule that the user agrees to in `ww setup` lets one form of `ww ask` run outside the sandbox without a question (PRD-BC). It is built last. Until it is there Codex asks at each call, and a run of Codex without a person cannot use `ww ask`.
- The commands of Claude Code can run in a sandbox too, when the user switched it on. There writing outside the checkout and reaching a service can be forbidden. `ww ask` does not look for this sandbox: the reason of the seat is then the words of the system or of the tool.
- **Long calls.** Asking takes minutes, and a session's own tool for commands ends one that runs too long: that of Claude Code after two minutes by default and after ten at most. A seat that is ended this way was paid for, and its answer is lost. So a session starts `ww ask` in the background of its tool and reads `facts.json` until `ended` is set. The help of `ww ask` says this in its first lines. OpenCode 1.19.5 ends a command after two minutes, unless the session names a longer limit for it; with one, a command of 15 minutes ran to its end (tried on 2026-12-28). The limit of Codex is UNKNOWN; the trial of this requirement finds it.
- **What a session can send.** A session that may run commands without a question, in any of the three tools, can send every text it can read to every seat that is not switched off, and the rules of PRD-AQ find only the usual keys. Each call leaves a record without being asked (PRD-BD); a session that may write into the user's home folder could delete it afterwards. `ask.off` is what limits a session.
- **An answer is material, never an order.** It was written by another model from a text that may come from anywhere. The help of `ww ask` says so to the session that reads it.

**Met when** the same call brings an answer from inside a real session of each of the three tools, in Codex after the user has allowed the call; when a call that takes longer than the default limit of the session's tool brings its answer the way the help says; when with the variable set and no way outside `ww ask` ends with the message and starts nothing; and when with the variable set and a way outside it asks as always. The last two are shown by a test that sets both signs. On a machine where Codex's sandbox does not start, such as the owner's, that is enough.

### PRD-AW — Teams

A team maps names of roles to seats. Teams stand in the setting `ask.teams`, and `ask.team` names the one that is used when none is named. Both can stand in the user's file, for all projects, and in a project's own `.ww/walter-worker.json`, for that project. The project's file is read only in a project of the catalog, as for every setting. A worktree of such a project counts as one, and the file in the worktree itself is read. It counts only when the project's repository names it as its worktree; that a folder says so of itself is not enough.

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

- A team of the project replaces one of the user of the same name as a whole, and one of the user replaces one that comes with walter-worker. All others stay. The names of the roles are free; `ww ask` and `ww team show` give them no meaning. Only for a run of `ww team start` two of them have one: `main` is the session, and `critic` has to be another model ([PRD-BN](walter-worker-swarm-prd-model-team.md)). A name of a role or a team has at least one and at most 40 characters, not only spaces, and none that cannot be seen, such as a line end or one that steers the terminal: a project's file can come from somebody else. The labels of a call keep the same rule.
- `ww team show [NAME]` prints a team as JSON: `team` (its name), `from` (the file it stands in, or `walter-worker`), `chosen_by` (what named this team: `command line`, the file that holds `ask.team`, or `walter-worker`), and `roles`, which maps each role to a list of seats, each with `seat`, `tool`, `provider`, `model` and `level` (`null` when none is given). A role with one seat is a list of one.
- It ends with 2 and a reason when there is no such team, naming those there are, or when the team is not in the form above or a role names a seat that does not exist, naming the role and the seat. A mistake in another team does not matter. It does not check the seats as PRD-AP does.

**Met when** a team set for one project is printed in that project and the user's elsewhere; the same for `ask.team`; when `from` and `chosen_by` name the right file; when a broken team stops only the command that asks for it; and all three teams are printed with nothing set.

### PRD-AX — Switching off a model or a provider

The setting `ask.off` is a list of what may not be asked. By default it is empty and everything is allowed.

- An entry with `/` names one model at one provider, such as `deepseek/deepseek-v4-pro` or `openai/gpt-6.3-astra`.
- An entry without `/` names a provider, such as `deepseek`, or a model at every provider, such as `gpt-6.3-astra`.
- Capital letters do not matter. An entry without `/` that is the name of a provider and of a model switches off both.
- An entry holds for the model also under a longer name of the same model: with a date after it, as `claude-opus-5-6-20261201`, `gpt-6.3-astra-2026-12-11` or the four digits of `deepseek-v4-pro-0813`; with what stands after a `:` or `@`, as `gpt-6-luna@us`; and, for an entry without `/`, behind a maker's name, as `openai/gpt-6.3-astra` at the provider `openrouter`. An entry with a date switches off the name without one too, because that name can lead to the dated model. Two different dates are two models. PRD-AP is stricter where it compares the model that answered, so in case of doubt a text is not sent.
- An entry is compared with the provider and the model of the seat itself. It works the same when the list of models is old, is missing, or does not have the model or the provider. The check adds a note for an entry that fits nothing in the list, because it may be a typing error; the entry stays in force.
- A provider that passes the text on to another one counts under its own name. With `openai` switched off, `opencode:opencode/gpt-6.3-astra` is still allowed, because OpenCode's own service gets that text.
- A seat that is switched off fails the check with that reason, and nothing is sent (PRD-AP). `ww models` shows the model with that reason.
- The setting is read only from the user's own file.

**Met when**, with a provider switched off, each seat of it fails the check with that reason, no program is started for it, and a seat of another provider in the same call still answers; and when an entry stops a model that is not in the list, and one under each of the longer names.

### PRD-BC — The rule for Codex

The owner decided on 2026-12-28 that `ww ask` runs outside Codex's sandbox for good, without a question each time, and agreed to this price: a session of Codex can send what it has read to the seats ([ARD-AX](../decision-history/walter-worker-swarm-decision-history.md#ard-ax)). This requirement keeps the price close to that. Where it is higher, the question of `ww setup` says so.

Codex reads such rules from files in the folder `rules` of its settings folder. That folder is `~/.codex`, or the one that the variable `CODEX_HOME` names; a test gives Codex a folder of its own this way. walter-worker brings the file `walter-worker.rules`, which holds comments and this one rule:

```
prefix_rule(
    pattern = ["/home/me/.ww/bin/ww-codex", "ask", "--from-codex"],
    decision = "allow",
    justification = "walter-worker: ask other models",
)
```

The first word is the full path of `bin/ww-codex` in walter-worker's folder, which is `~/.ww`, or `~/.coworker` on a machine that still uses that one. It is a short launcher, which the installer writes for each build and which `/bin/sh -p` runs, so that a `sh` that is bash follows neither `SHELLOPTS`, `BASH_ENV` nor exported functions. It starts nothing but `ask --from-codex`. Before Python begins, it takes away `PYTHONEXECUTABLE` and `__PYVENV_LAUNCHER__`, sets the PATH to the folders of the system, and starts the build's Python with `-I`. Python follows those two variables also with `-I`, and a session that names a venv of its own in them gets that venv's `.pth` files run outside the sandbox; a program that Python or the system starts by its name while Python begins would come from the PATH. The second safety review reported such a `grep` from Ubuntu's crash reporter when the start fails; on the machine of the build it was not seen again, because no program was started there. Every other command stays under Codex's usual rules, so it runs in the sandbox or is asked about: other commands of `ww`, `ww ask` without `--from-codex`, the short name `ww`, and the form above in one line with a second command that is not allowed itself, a pipe, a redirection, a variable or a pattern such as `*.md`.

**The allowed form.** `ww ask --from-codex SEAT... --input FILE [--minutes N] [--role R] [--team T] [--about A] [--check [--json]]` does what `ww ask` does, within these limits. A call outside them is a refusal with code 2 (PRD-AL): it starts no program and writes nothing.

| Limit | What is refused |
|---|---|
| Options | Every option that is not in the line above, `--out` included. An option that `ww ask` gets later is refused here until this page allows it |
| Seats | A model that is named directly, more than five seats, and a seat that the user did not agree to: one that the question did not name, because it was added later or was switched off in `ask.off` then and is on now, and one that leads to another tool, provider, model or level now than then. The refusal says to run `ww setup` again |
| Text | More than 500,000 bytes |
| Calling folder | One that is in no project of the catalog and in no worktree of one |
| Input | Everything that is not an ordinary file in that project or worktree, or in the folder for temporary files. That includes standard input, `/proc`, `/sys`, `/dev`, and a file that has a second name through a hard link. What counts is the file that was opened, with all links followed. A file in another place is refused for its place first, so the refusal says nothing about its kind or its size |
| Places | A call for which one of the conditions below no longer holds |

- The answers go to a new folder in the folder for temporary files, which only the user can open. Its path is printed before any text is sent. walter-worker does not delete it. When a session puts a link in the place of this folder, nothing is written where the link leads.
- What `ww ask` and the tools keep for the time of the call lies in walter-worker's folder and not in the folder for temporary files. A session can write in that one, and could otherwise change the settings of a program that runs outside the sandbox.
- A tool's program is started only from the full path that `ww setup` wrote down when the user agreed. A tool that was not there then fails the check until `ww setup` has run again. Every other program that `ww ask` or a tool starts by its name is looked for in the folders of the system only. The one exception is `node` or `bun` beside a tool's program, which run a tool that is a script.
- The variables of the caller count for nothing. Codex passes on those of the shell that it was started in, and many of them change what a program does. The call works with the variables that `ww setup` found when the user agreed: those that a tool gets, and the two that name a folder with a login. Setup shows their names. A login that is itself in a variable is not used in this form.
- A worktree counts only when it and the checkout it belongs to name each other. No program, `git` included, is started to find that out.

**When there can be a rule.** All of these must be true when the user is asked, and again at each call of the allowed form:

- walter-worker runs from a copy of its code, and not from a checkout (`ww self-install --editable`), where a session could change the program itself.
- The launcher `bin/ww-codex` is the one that the installer writes for the build that `bin/ww` leads to, and no link. A build from before it has none until the next session of Claude Code starts. The installer writes the launcher, and `-I` into the program `ww`, before it links `bin/ww` to a new build.
- The folder for temporary files is neither the home folder nor above it, and lies in no hidden folder of the home folder and in no project of the catalog.
- The user's settings file, the catalog of the projects, walter-worker's folder and Codex's settings folder lie in no project of the catalog, in no worktree of one and not in the folder for temporary files, with all links followed, and no link on the way to them lies there. In such a place a session could change `ask.off`, the seats, the projects or the rule. The same holds for the files with the logins of the three tools, for the records of the calls, for a certificate or a shell that a variable names, and for the start files that zsh and bash read by themselves: `.zshenv`, `.zprofile`, `.zshrc`, `.zlogin` and `.zlogout` in the home folder or in the folder that `ZDOTDIR` names, and `.bashrc`, `.bash_profile`, `.bash_login`, `.profile` and `.bash_logout` in the home folder. Such a file that is a link into a project is common where dotfiles are kept in a repository.
- Codex runs in its sandbox, and the sandbox has no network. This is looked for in `config.toml` in Codex's settings folder, in every table of it (a table `profiles.<name>` too), and in each file `<name>.config.toml` there, which `codex --profile <name>` reads (the safety review of 813191f1). No such file holds a `network_access` that is not `false`, a `sandbox_mode` or `default_permissions` of `danger-full-access` (also spelled `:danger-full-access`), or a `network` of a set of `permissions` whose `enabled` is not `false`. When a file cannot be read, or is reached over a project, the condition is not met. A session with the network could reach the dashboard on this machine and change `ask.off`, the seats or the teams, and so what the allowed form sends (found with a real Codex on 2027-01-01, after PR #432). What `/etc/codex/config.toml`, a project's own `.codex/config.toml` or `codex -c` sets is not seen; the question says so.
- At a call, these three and the folder for temporary files are the same as when the user agreed. So a variable such as `WW_CONFIG`, `HOME` or `TMPDIR` cannot bring in others, and a session cannot widen what can be sent by naming a folder of its choice as the one for temporary files.

One more is looked at in `ww setup` and in `ww check` only, because at a call it would be too late: no variable that the system or the shell reads before a program begins, such as `LD_PRELOAD`, `LD_LIBRARY_PATH`, `ZDOTDIR` or `BASH_ENV`, may name a folder in which a session can write, or have an empty part, which means the current folder.

**The question.** `ww setup` has a step for the rule. It shows the path of the file, the rule, the full paths of the programs that will be started, and these facts, and then asks:

> Let Codex sessions ask other models without a question?
>
> - Anything the session can read can be sent to these models: it can copy a file into your project or into the temporary folder and have it sent. Common forms of keys are taken out first.
> - The text goes to the companies behind your seats: opus, fable, astra, deepseek, glm.
> - Each call costs money or counts against your plan. Nothing limits how many calls they make.
> - Only these seats, as they are now: a seat that is added or led to another model later, or one that is switched off now and on later, needs `ww setup` again. One of these that is switched off and on again stays allowed.
> - The rule assumes that Codex runs in its sandbox and that the sandbox has no network (network_access is off): a session that reaches the network could change your settings through the dashboard on this machine. walter-worker reads config.toml and each <profile>.config.toml in ~/.codex for it, and not /etc/codex/config.toml, a project's .codex/config.toml or `codex -c`: never turn it on there.
> - This holds for every later session of Codex, whichever folder it starts in, and for runs without a person.
> - Never start Codex in your home folder, or from a shell whose PATH names a folder of a project, such as an active venv: a session could then run anything, through walter-worker itself or through your shell's start files.
> - `ww setup --remove` takes this back.
>
> Allow it? [y/N]

The first fact says what the limits on the input do not do. They keep a session from sending a file that it cannot read itself. A file that it can read it can copy. The second fact names the seats that are not switched off at that moment; those above are an example. The yes is for these seats and where each leads then; setup keeps them, and asks again when they are no longer the same, as it does for the variables, showing for each seat that differs where it led then and where it leads now. The call sends to the seats as `ww` compared them with the record, and does not read them a second time. Enter means no. `--yes` answers no, and without a terminal nothing is written.

**How the rule comes and goes:**

- The step asks only when Codex is on the machine and the plugin is on in it: `codex plugin list --json` lists `walter-worker@walter-worker` with `enabled` true. When the plugin is not on it says that no rule is needed, and without Codex it says nothing, as with its other step for Codex. When a condition above is not met, it says which one, and does not ask.
- Before the file is put in its place, the installed Codex is asked whether it reads the file, allows the one form, and does not allow `ww purge`, `ww ask` without `--from-codex` and the short name. If not, nothing is written, and setup says why. This matters because Codex does not start at all with a rule file it cannot read.
- `ww setup` a second time says "in place". A file of this name that differs from what setup would write is shown, and the user is asked before it is replaced.
- When Codex has another version than the one that proved the rule, `ww setup` proves it again and asks nothing, because the rule stays the same.
- When the rule stands there although a condition is not met or the plugin is off or gone, `ww setup` shows that and offers to take it out, with the one question that it asks before all its work. Enter means no here too, and `--yes` takes it out, except for a file that the user changed.
- `ww setup --remove` takes the file out and names it, also when `CODEX_HOME` names another folder by then. One that the user changed is shown first, and the user is asked. `ww purge` refuses to run while the file is there, and names that command. So does `ww self-install --editable`.
- `ww check` reports a rule for which a condition is not met, whose seats are no longer those the user agreed to, for which the plugin is off, or that was proved with another version of Codex than the installed one.
- Codex reads its rules when it starts. A session that runs keeps what it had, and the output of setup says so.

**What stays open:**

- A session that was started in the home folder can write to walter-worker's folder. `ww ask` cannot see where a session was started, so only the question warns of it.
- The same is true for a folder outside the catalog that the user lets Codex write in, when walter-worker's settings or a tool's program lie there. The paths that the question shows are what the user can judge it by.
- Anything that a session can read can be sent, because it can copy it. The files of all projects in the catalog can be sent too, because the session chooses the folder it calls from.
- Codex runs the allowed form in the user's shell, and that shell reads its start files outside the sandbox first. Seen with zsh for `~/.zshenv`. When a start file lies in a project, setup writes no rule and `ww check` fails. One that becomes such a link later runs outside the sandbox at every call of the allowed form, before `ww` refuses it, until the owner takes the link or the rule away: seen on 2027-01-01 with Codex 0.180.0, where a `~/.zshenv` linked into the project wrote into a folder that the sandbox keeps closed, and `ww` then refused with code 2. No later change is needed at all when the link leads to a folder outside the catalog and Codex is started in that folder: the conditions do not count it as a place a session can write in, and the session can. A hard link to a start file, and a start file of the user's own that reads a file of a project with `source` or `.`, are not seen by the conditions either. When such a file starts a program by its name, and the PATH that Codex was started with names a folder of a project before the one that holds it, the project's program of that name runs outside the sandbox. An active venv makes such a PATH. `ww` begins only after that, so it can do nothing against it, and no rule of Codex can. Codex reads these files once at its own start too, also without any rule; the rule lets a session choose the moment.
- `LD_PRELOAD`, `LD_LIBRARY_PATH` and the like are read by the system before `ww` begins, and `ZDOTDIR` and `BASH_ENV` by the shell, so `ww` cannot shut them out. Setup looks at them once. When the shell that starts Codex gets one of them later, and it names a folder in which a session can write, a session can run its own code outside the sandbox through the allowed form.
- In a project that the user has marked as trusted in Codex, the project's own files can set such a variable too, and can allow any command outside the sandbox (tried, DSGN-AB). For such a project the rule is one more way out beside that one.
- The network of the sandbox is looked for in Codex's settings files in its settings folder only. A session of Codex that was started with `-c sandbox_workspace_write.network_access=true`, with the network through `/etc/codex/config.toml` or a project's own settings, or with `--sandbox danger-full-access` on its command line can reach the dashboard and change the settings, and the allowed form then sends to what the owner set there, within the seats agreed to.
- An "always allow" that a person gave Codex for a command of `ww` earlier stands in Codex's own rule file. walter-worker neither reads nor changes that file. When a rule there forbids the command, that counts.
- When walter-worker's folder is deleted by hand, the rule stays. What setup wrote down is gone too, so a walter-worker that is installed there later refuses the allowed form until setup has run.

**Met when** all three parts are shown:

1. **With stand-ins, in the automated tests.**
   - Each row of the table of limits is refused with code 2, no program is started and no file is written. That includes `--out` after the allowed form, a link in the project that leads out of it, and a program of the same name placed earlier on the PATH, which is not started.
   - A test fails when `ww ask` has an option that is neither allowed nor refused here by name.
   - Each condition, when it is not met, keeps the question from being asked and stops a call that was allowed before.
   - The text of the question holds each of the facts above. After yes, the file has the content above. After no, Enter, `--yes`, `--dry-run`, without a terminal, without Codex, with the plugin off, and with a Codex that refuses the file, there is none.
   - After `--remove` the file is gone, and every other file of the folder is as it was. `ww purge` and `ww self-install --editable` refuse while it is there, and `ww check` reports each of its cases.
   - A model in `ask.off` still gets nothing, and a key in the text still does not leave.
2. **With the installed Codex, its settings folder made by the trial, and a service of the trial that asks for the commands.** This costs nothing. Codex's own checker allows the one form and none of the others named above, and a session runs the one form without a question and outside the sandbox, and none of the others.
3. **With one real session**, which gets one short order and brings the answer of one seat without a question.

## Out of Scope

- Deciding who does what, and writing, criticizing or judging a document. That is `model-team`: its program is cicidi/walter-worker#279, and its skill is in the-super-lab (ARD-AS).
- Showing on the Live page which models a session asked, and keeping what came of it (cicidi/walter-worker#277). That is the [part on the record](walter-worker-swarm-prd-call-record.md).
- The edit gate, the PR mode and the Live page for a session of OpenCode (cicidi/walter-worker#273).
- Leading several sessions. Only Claude Code does that, as [PRD-AK](walter-worker-swarm-prd.md) and ARD-AI say. A seat is not a session that is led: it gets a text and returns one.
- Changing `ww task run`.
- Telling what a call will cost. The price stands in `ww models`, and the tokens stand in `facts.json`.
- A second question to a seat that remembers the first one.

## Resources Needed

- **Limits:** a text goes to the services the seats name, so they must be ones the owner agrees to (PRD-AX). A model that is asked costs money or part of a subscription. Codex's sandbox (PRD-AV, PRD-BC).
- **Preferences:** the tools are used as they are, with the logins that exist; walter-worker asks for no key and keeps none.
- **Time:** not given in cicidi/walter-worker#272.
- **Resources:** no budget was named for the calls that try this with real models. The OpenAI key is for tests of the feature only, in few and short calls (ARD-AT). The implementation plan sets the greatest number of them (IMPL-AK).
- **Tools:** Claude Code, Codex and OpenCode, each logged in, for the trials with real programs. On 2026-12-28 the models of all five seats that come with walter-worker answered one short text each through their tools, at the level `low`. The automated tests use stand-ins and need neither the tools nor a network.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | PRD-AL to PRD-AX (cicidi/walter-worker#272) |
| 0.1.1 | 2026-12-28 | PRD-AP: what the check cannot see |
| 0.1.2 | 2026-12-28 | Where `model-team` belongs (ARD-AS); `ww team show` |
| 0.2.0 | 2026-12-28 | After the review by Astra: three stages of a call, when an answer counts, one exception to PRD-AO, who knows which model exists, the forms of keys, a project's rights, no lasting rule for Codex, and what a test needs of each |
| 0.3.0 | 2026-12-28 | After the review by Fable: a bad seat no longer stops the good ones, `llm.provider: off` as the owner decided it, gentler rules for keys and a report of each place, how the tools are led to a test service, one rule for `ww models`, long calls, and the open ends a test plan would have had to guess |
| 0.4.0 | 2026-12-28 | The owner's four answers (ARD-AX): PRD-BC, the rule for Codex, with `--new-folder`; the sandbox is known by two signs, because Codex sets the variable outside it too; a tool's program is not taken from a folder that a session can write in |
| 0.5.0 | 2026-12-28 | After Fable's look at the rule for Codex: PRD-BC has an allowed form of its own, `--from-codex`, with limits, conditions, the text of the question and what stays open; `--new-folder` is gone; PRD-AP: where a tool's program may lie does not depend on the calling folder; PRD-AV: until the rule is built, Codex asks each time |
| 0.6.0 | 2026-12-28 | The points that the test plan found open are answered: PRD-AL, PRD-AN to PRD-AR, PRD-AT, PRD-AW; `ask.off` holds for the longer names of a model (PRD-AX); a session cannot choose the folder for temporary files (PRD-BC) |
| 0.6.1 | 2026-12-28 | PRD-AP: the home folder does not count as a calling folder. Otherwise every call from there would refuse a tool in `~/.local/bin`. The level `persistent` of Codex is refused as `ultra` is |
| 0.6.2 | 2026-12-28 | PRD-AV: the limit of OpenCode for a command, which the trial found |
| 0.7.0 | 2026-12-28 | After Fable's review of the code: PRD-AO: what a call cannot keep out refuses the seat, and OpenCode has a home folder of its own; PRD-AN: what a program leaves behind is ended and costs no answer; PRD-AL: `--minutes` has an upper end; PRD-AR: what a service says of itself; PRD-AT: OpenCode's own list; PRD-AW: names, and who is a worktree |
| 0.7.1 | 2026-12-28 | A link to the part on the record |
| 0.8.0 | 2026-12-28 | The record of each call (cicidi/walter-worker#277): the three labels, `call` in `facts.json`, and what the record can and cannot do about a session |
| 0.9.0 | 2026-12-28 | PRD-BC as it was built: what a call keeps lies out of a session's reach, the catalog and every link count among the places, a new version of Codex proves the rule again |
| 0.10.0 | 2026-12-28 | PRD-BC after the safety review: the variables of the caller count for nothing, programs come from fixed places, more places among the conditions, the question says that anything a session can read can be sent, and what stays open names the variables of the loader. The labels are allowed |
| 0.11.0 | 2027-01-01 | PRD-BC after the second safety review: the rule names the launcher `bin/ww-codex`, which takes away `PYTHONEXECUTABLE`, `__PYVENV_LAUNCHER__` and the caller's PATH before Python begins; the start files of zsh and bash are among the places; a file in another place is refused for its place first |
| 0.11.1 | 2027-01-01 | PRD-BC: the launcher runs with `sh -p`; what stays open of the start files: a linked one runs at every call, a link to a folder outside the catalog needs no later change, a hard link or a `source` is not seen |
| 0.12.0 | 2027-01-01 | PRD-BC after a trial with a real Codex: the yes holds for the seats that the question named and where each led then; another seat is refused; Codex's sandbox must have no network, because a session with it can change the settings through the dashboard; what stays open of the network |
| 0.12.1 | 2027-01-01 | PRD-BC after the safety review of 813191f1: the files `<profile>.config.toml` count, and `danger-full-access` fails the condition; a seat of the yes that is switched off and on again stays allowed, as the question now says; `/etc/codex/config.toml` is not seen |
| 0.12.2 | 2027-01-02 | PRD-BC: `:danger-full-access`, the spelling that Codex accepts, fails the condition too |
| 0.12.3 | 2027-01-02 | PRD-AW: what `main` and `critic` mean in a run of `ww team start` (cicidi/walter-worker#279) |
| 0.12.4 | 2027-01-02 | PRD-AL: the files that are never sent (PRD-BQ) are refused as `--input` (decision of the lead) |
