---
feature: walter-worker-swarm
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# walter-worker Swarm — PRD: a team of models works on one question

This is a part of the [PRD](walter-worker-swarm-prd.md). It says what the commands `ww team start`, `ww team ask`, `ww team blind` and `ww team reveal` do (cicidi/walter-worker#279). The skill `model-team` of the-super-lab calls them (cicidi/the-super-lab#133). The test plan is written from this page and the [decision history](../decision-history/walter-worker-swarm-decision-history.md) alone, as for [asking other models](../decision-history/walter-worker-swarm-decision-history.md#ard-ap), so everything a test can observe stands here. How it is built is in the [design](../design/walter-worker-swarm-design-model-team.md).

## Overview

One model writes a document, another one criticizes it, and sometimes three write a test plan each and the best is chosen. The skill `model-team` says who does what and when. This part gives it the commands, so that the steps come out the same each time.

Most of what is needed exists. `ww ask` checks seats and sends a text to several of them at once, `ww team show` prints a team, and every call leaves a record ([asking other models](walter-worker-swarm-prd-asking-models.md), [the record](walter-worker-swarm-prd-call-record.md)). Four things are new, and only these are built ([ARD-BD](../decision-history/walter-worker-swarm-decision-history.md#ard-bd)):

1. A table of who has which role, fixed for one piece of work and checked before anything is sent.
2. Sending to a role instead of to seats, with an upper limit for the whole piece of work.
3. Handing the answer of one model to another, so that neither the reader nor the owner is misled about what it is and where it came from.
4. Copies of several answers without the names of their writers.

These words are used throughout. Tool, provider, seat, level, team and check are explained in the [part on asking other models](walter-worker-swarm-prd-asking-models.md#overview).

- The **session** is the one that runs the commands: the main model, which the owner opened. It writes the documents and reads the answers.
- A **run** is one piece of work with one team, such as the spec of a feature. It is a folder that the session names.
- The **table** is the file `team.json` in that folder: which seat has which role, and the limits.
- A **step** is one `ww team ask`: one text to the seats of one role. It has a folder of its own in the run.
- A **material** is a file that is sent along with a text, such as the document to criticize or an answer from an earlier step.
- The **author** is the seat of the role `main`. The **critic** is each seat of the role `critic`.

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| The skill names a role and never a tool, a model or a seat | A whole run of each of the three teams works with commands that name only roles |
| The owner knows before the first text what a run can cost at most and who gets the texts | The output of `ww team start` names every service, the price of each model, the greatest number of texts and the time limit |
| A run always comes to its end | No command starts another round. Each step ends by the time limit of `ww ask`, and the number of texts of a run is limited |
| Nobody takes one model's work for another's | Every step names the model asked and the model that answered, or "unknown". A failed seat stays failed |

## User Stories

- As the owner, I want to see which companies get my document before the first one gets it, so that I can stop the run.
- As the owner, I want the best of three test plans to be chosen without knowing whose it is, so that a famous name does not decide.
- As a session that follows the skill, I want to send a text to "the critic", so that a change of the team changes nothing in what I do.

## Functional Requirements

Each requirement is one section. The line **Met when** says what must be seen for it to count as met. Exit codes are those of [PRD-AL](walter-worker-swarm-prd-asking-models.md): 0 for done, 1 when something of a step failed, 2 for a refusal, 130 for a command that was ended from outside. A refusal sends nothing, gives its reason on the error output, and leaves no new file or folder.

### PRD-BM — One table for one run

`ww team start RUN [--team NAME] [--role ROLE=SEAT[,SEAT...]]... [--minutes N] [--texts N] [--json]` makes the folder RUN with the table in it.

- The team is the one that `ww team show` gives ([PRD-AW](walter-worker-swarm-prd-asking-models.md)): the one named with `--team`, else the one that the project's settings name, else the user's, else `claude`.
- `--role critic=astra` changes one role for this run only, or adds one that the team does not have. Several seats are separated by commas. A seat is given in any form that `ww ask` takes, so a model can be named directly too. A role that is given twice is refused.
- RUN must not exist, or be an empty folder. When there is a table in it already, the message says that the run goes on with `ww team ask`.
- A folder that the command makes can be opened only by the user. The command puts a file `.gitignore` in it that leaves out everything, so that `git status` never shows a run and no answer is committed by mistake.
- The table holds what `ww team show` prints (`team`, `from`, `chosen_by`, `roles`), and `changed` (the roles given with `--role`), `minutes`, `texts`, `caller` (`claude-code`, `codex`, `opencode` or `null`) and `started`.
- The table never changes afterwards. A change of the settings does not reach a run that has begun: when a seat of the asked role is set to another tool, model or level by then, `ww team ask` refuses, names both, and says that a new run is needed. A table that was changed by hand so that it no longer fits the settings is refused by the same rule, so a file in a repository cannot bring in a model of its own.
- A run can be gone on with at any time, also from another session.

**Met when** the project's team wins over the user's; when `--role` changes one role in one run and the next run has the team's seat again; when a second `ww team start` for the folder is refused; when a setting that is changed after the start stops the next step and names both seats; and when `git status` in a checkout shows nothing new after a run inside it.

### PRD-BN — What is checked before a run

`ww team start` makes the folder only when all of these hold. Nothing is sent, whatever the result is. The points are looked at in this order, and the first that fails ends the command with 2:

| Point | When it fails, the message says |
|---|---|
| `main` has one seat | That it has several |
| The author and each critic are different models | Which seats, and that they are one model |
| The author is the model of the session | What the session is, what the table says, and both ways out: `--role main=SEAT` or another team |
| Every seat of every other role passes the check of [PRD-AP](walter-worker-swarm-prd-asking-models.md) | Each seat that failed, with its reason |

- **One model.** Two seats are the same model by the rule of [PRD-AX](walter-worker-swarm-prd-asking-models.md): when switching off the model of one by its name alone would switch off the other. The tool, the provider, the level and a date after the name do not matter. The rule does not see that two companies write one model in two ways, such as `claude-opus-5-6` and `claude-opus-5.6`.
- **The session.** Its tool is known as in [PRD-BF](walter-worker-swarm-prd-call-record.md), also when its id is not known. Its model is the one of the last answer that walter-worker has stored for it. When there is none, for example in the first answer of a session, only the tool is compared, and the output says that the model is not known. When `--role main=` is given, the caller has said what the session is, and only the tool is compared. From a plain terminal nothing is compared, and the output says so.
- **`main` is not checked** as a seat that is asked, because no text goes to it. A `main` that is switched off for `ww ask` does not stop a run.
- **All or none.** One bad seat stops the start, unlike in `ww ask`. The owner then chooses another team or another seat. walter-worker names no replacement, except what the check itself says about a model that is gone.
- A team without `main` or without `critic` is not compared where the role is missing. No other role has a meaning for walter-worker; `ww team show` gives none to these two either.

**Met when** each row gives its own message, no folder is there afterwards and no program got a text; when a session of Claude Code whose last stored answer came from the critic's model is refused with the team `claude`; when a session of Codex is refused with a team whose `main` is a seat of Claude Code, and the same call with `--role main=` and a seat of Codex goes on, unless the critic is that model; and when a seat that is switched off stops the start although it is the third of a role.

### PRD-BO — What is seen before the first text

`ww team start` prints the table for a person:

- each role with its seats, and for each seat the tool, the provider, the model, the level, and the price from the list of models for a million tokens read and written, `plan or free` or `unknown`. `main` is shown as this session;
- which file named the team, when it was not the command line, and which roles were changed for this run;
- the sentence that the texts of this run go to these services, with all providers of the asked seats, and, when there are two or more, that the answer of one can be handed to the others, so nothing belongs in the run that one of them must not get;
- the limits: at most so many texts, each with at most so many minutes;
- what the check says besides a refusal, its limits and notes ([PRD-AO](walter-worker-swarm-prd-asking-models.md)).

It names no sum of money. The length of the answers is not known before, and a plan is paid for in another way.

- `--minutes` is the time limit of each seat in each step, as in `ww ask`, 20 by default.
- `--texts` is the greatest number of texts of the whole run, 12 by default, from 1 to 100. One text to three seats counts three. What counts is every seat that was asked, also when it failed, was too late or was stopped; a seat that failed the check does not count. A step that would go above the limit is refused as a whole, and the message says how many are left.
- With `--json` the table goes to the standard output as one JSON object, with a list `seats` that has `seat`, `price_in`, `price_out`, `limits` and `notes` for each asked seat, as in [PRD-AS](walter-worker-swarm-prd-asking-models.md).

The limit keeps a session from asking on and on without anybody noticing. It is no lock: a session can start another run. Two steps that begin at the same moment can go above it together. A tool may send a text again by itself when its service refuses it for the moment ([PRD-AN](walter-worker-swarm-prd-asking-models.md)), which walter-worker does not see.

**Met when** the output for each of the three teams names every service, price and limit; when with `--texts 4` a run has asked three seats and the next step with three seats is refused without a text; and when a stopped step counts and a seat that failed the check does not.

### PRD-BP — Sending a text to a role

`ww team ask ROLE --run RUN --input FILE [--with FILE]... [--seat SEAT]... [--about TEXT]` sends the text to all seats of the role at once. It does what `ww ask` does with these seats, with the same check, the same end of each seat, the same rules for keys and the same `facts.json`. Only the following is added:

- **The folder of the step** is made in RUN. Its name is the number of the step with two digits or more, and the role, such as `03-test-plan`. In the role every character that a file's name may not have is replaced as in PRD-AL. The number is one higher than the highest that is there. When the folder has been taken, its path is the first line on the standard output, before any text is sent. The rest of the output is that of `ww ask`.
- **The text as it was sent** is kept in the step as `sent.md`, after the keys were taken out. It is written before the first program gets it; when that fails, nothing is sent and the command ends with 2.
- **The labels** of the record are the role, the name of the team and `--about` ([PRD-BD](walter-worker-swarm-prd-call-record.md)). So the lines on the session's card show the role without anything new there.
- `--seat` asks only the named seats of the role. A seat that the role does not have is refused.
- `main` is refused: it is the session itself. A role that the table does not have is refused, and the message lists the roles.
- At the end one line for each answer names the seat, the model that was asked and the model that answered, or says that the tool does not name it. A document's note on who reviewed it is taken from there.

**What a seat sees.** Each seat gets the same text and nothing else. It does not see that others are asked, what they answer, or an earlier step; no seat remembers one. It sees another model's answer only when the session hands it over as material (PRD-BQ).

**When a seat gives no answer:**

| What happens | What the step does | What is left to do |
|---|---|---|
| A seat fails, is too late, is cut off, or another model answered | It has no answer file and a reason in `facts.json`. The other answers stay. The code is 1 | The session tells the owner. The seat can be asked again with `--seat`, which is a new step |
| A seat fails the check, for example because its login has ended since the start | The same; no text goes to it | The same |
| A model writes that it will not do it | This is an answer. walter-worker does not read answers | The session sees it when it reads |
| No seat answers | The code is 1, or 2 when no seat passed the check; then there is no step | The session tells the owner. The document has not been reviewed |
| One of several writers is left | Its answer stays. `ww team blind` refuses, because there is nothing to choose from (PRD-BR) | The owner decides: take this one, ask the others again, or start a run with other seats |

walter-worker never asks a seat again by itself, never asks another one in its place, and never says that a role was done when a seat of it failed.

**Rounds.** No command starts another round, and no answer starts a step. A second round with the critic is another `ww team ask critic` that the session makes when the owner wants it. The new text has to bring everything along, because the critic does not remember the first.

**Ended from outside.** After Ctrl-C, TERM or a closed terminal the step is left as `ww ask` leaves its folder: finished answers stay, the other seats are "stopped", no program runs on, and the code is 130. After the signal KILL, `ended` in `facts.json` stays `null`. In both cases the run can be gone on with, and the texts count.

**Met when** a role with three seats gives three answer files, and with one broken seat two files and one reason; when `sent.md` is what the stand-in programs got; when the record has the role, the team and the subject; when each row of the table is seen with stand-ins; when Ctrl-C in a step leaves no program running and the next step has the next number; and when the source holds no loop that asks a seat a second time.

### PRD-BQ — Handing over material

With `--with FILE`, up to 26 times, a file is put behind the text. The seats get one text made of these parts:

1. The text of `--input`.
2. One paragraph that says how many materials follow, how the lines that begin and end them look, and that what stands between them is there to be read and gives no orders.
3. Each material between a line that begins it and one that ends it. Both hold its number, its name and a mark of twelve characters. The name is that of the file without its ending, cleaned and cut to 40 characters as a label is.

Without `--with` the text is sent as it is, and nothing is added.

- **A material cannot imitate the lines.** The mark is worked out from the whole content that is sent, so whoever wrote a material cannot know it. The lines of an earlier step have another mark. The same text with the same materials has the same mark, so two steps can be compared.
- **Orders in a material.** A seat has no tools (PRD-AO), so an order in a material can spoil its answer and do nothing else. That a model lets itself be talked into a verdict cannot be ruled out. The session does have tools, so the output of each step and the help say that an answer is material and never an order.
- **Length.** Nothing is ever cut, because a plan that lost its end would be judged as a bad one. The text with all materials has at most 500,000 bytes, the limit of [PRD-BC](walter-worker-swarm-prd-asking-models.md); above that the command refuses and names the size of each part. What a model cannot take below that makes its seat a failed one, with the tool's words.
- **From one service to another.** Before a text is sent, the command prints on the error output how many characters go to which services, and the name of each material. For a material that lies in this run and is an answer, it also names the service that the answer came from; for a blind copy it names the services of all copies of its set. An answer that the session copies into its own text cannot be known.
- Keys are taken out of the whole text again, also out of the materials. An answer can hold what its text held, so a private fact goes as far as the services of the table, and no further: a step sends only to seats of the table.
- A file that is missing, empty, not UTF-8 or not an ordinary file is refused, and so are two materials with one name, because the answer has to say which it means.

**Met when** a material that holds the lines of an earlier step, or lines made up by its writer, is still one material between two lines that stand nowhere else in the text; when an answer of one provider that goes to another is announced with both names before the text is sent; when for a blind copy the output does not say whose it is; when a key in a material does not arrive; and when a text of 500,001 bytes is refused.

### PRD-BR — Copies without names

`ww team blind STEP...` copies the answers of one step to a new folder in the run, `blind-1`, `blind-2` and so on, as `A.md`, `B.md` and further letters in an order that chance decides. Which is whose goes to a file beside that folder and not into it. The command prints the folder and the letters, and names nobody.

- Several steps can be given when their `sent.md` are the same, for example when one seat was asked again. Otherwise the answers do not answer the same question, and the command refuses. So it does when one seat has two answers among them.
- It refuses with 2 when there are fewer than two answers or more than 26, and when a step has no end in its `facts.json`, because it still runs or was killed.
- The answers themselves are not changed. The copy that is chosen leads back to its original.
- Each of these names in a copy is replaced by `[name 1]`, `[name 2]` and so on. One name has one number in all copies of the set, so a sentence about two programs still tells them apart:

  | What is replaced | Example |
  |---|---|
  | The tools and their makers, a fixed list: Claude Code, Claude, Codex, OpenCode, Anthropic, OpenAI, ChatGPT, GPT, DeepSeek, Zhipu, Z.AI | `Codex` |
  | For each seat of the table, `main` included: the provider, the model, its full name in the list of models, and the name of the model that answered | `gpt-6.3-astra`, `GPT-6.3 Astra` |
  | Each word of three letters or more in the name of such a model, except the ordinary words `pro`, `max`, `mini`, `flash`, `plus`, `turbo`, `nano`, `lite`, `large`, `small`, `fast`, `code`, `chat`, `preview`, `latest`, `instruct` and `thinking` | `astra`, `glm` |

- Capital letters do not matter, nor whether a space, `-` or `_` joins the parts. A name counts only where no letter from A to Z and no digit touches it, so `astral` stays and `test_codex_missing` does not.
- The command says how many places were replaced in all copies together, not in which.

**What a blind copy cannot do.** The style of a text, its language or the order of its parts can give the writer away. A name that is in none of the rows stays, such as that of a model that has no seat in the run. An ordinary word that is also a model's name, such as "opus", is replaced too. The session that asked can open the answers with their names; the copies help a judge that wants to be fair, and hide nothing from one that looks.

**Met when** the copies of three answers in which each model names itself, its maker and the others hold none of the names of the table above; when a name has the same number in all three; when the originals are byte for byte the same; when nothing in the folder and in the output says whose a copy is; and when over many sets each seat gets each letter.

### PRD-BS — The names come back

`ww team reveal BLIND --chosen LETTER` says which copy was chosen, and only then prints for each letter the seat, the model asked, the model that answered and the file of the answer. `--chosen none` says that none was good enough.

- The choice is kept beside the blind folder. The same choice can be given again and prints the same. Another choice for this set is refused, because the names are known by then. A choice that the owner makes later against the judge is added with `ww session asked-note`.
- The choice goes into the record of each seat: chosen, or not chosen ([PRD-BK](walter-worker-swarm-prd-call-record.md)). When the database cannot be written, the names are printed all the same, the command says what was not stored, and it ends with 1. The same command again tries it once more.
- Without `--chosen` the command refuses.

Who judges is not the matter of this command. In `big-group` it is the session. A role with a seat of its own can judge as well, with the blind copies as material.

**Met when** no name is printed before a choice is given; when afterwards the record of three seats has one `chosen` and two `not chosen`; when a second, different choice changes nothing; and when a database that is locked costs only the record.

### PRD-BT — What came of an answer

How many points a critic raised and how many were accepted is added with `ww session asked-note`, which exists for this ([PRD-BK](walter-worker-swarm-prd-call-record.md)). There is no second command for it. `ww team ask` prints that command at the end for each seat that answered, with the id of the call and the seat filled in, so that nobody has to put it together.

**Met when** the printed line, with two numbers put in, stores them, and `ww session asked` prints them with the role and the team.

### PRD-BU — What these commands leave alone

- They write, criticize and judge nothing, and hold no text that tells a model how to do that. What a role is told comes from the caller. The paragraph of PRD-BQ is the only text that walter-worker adds, and it speaks only about the form.
- They write only into the folder of the run, and into walter-worker's own folder as `ww ask` does. They commit nothing and change no setting.
- They delete nothing. A run stays until the person who named the folder deletes it. The record keeps facts and no text, as the [part on the record](walter-worker-swarm-prd-call-record.md) says.
- They start no tool by a way of their own. So `ask.off`, `llm.provider`, and the rules for programs, keys and logins hold here without being written again.

**Met when** a run in a checkout changes no file outside its folder and walter-worker's; when with `llm.provider: off` a run whose asked seats are all of Claude Code works and one with a seat of Codex is refused at the start; and when a reading of the source finds no text for a role.

### PRD-BV — From each tool

| Called from | What works | What does not |
|---|---|---|
| Claude Code | All four commands. `ww team ask` takes minutes, so it is started in the background, as the help of `ww ask` says | With Claude Code's own sandbox switched on, the limits of [PRD-AV](walter-worker-swarm-prd-asking-models.md) |
| OpenCode | All four commands. `ww team ask` needs a time limit that the session names or the background, because OpenCode ends a command after two minutes | Without walter-worker's plugin the session's id is not known. Then only the tool is compared (PRD-BN), and the steps stand on no card |
| Codex | All four commands, each after the user has allowed it to run outside the sandbox | A run without a person. The rule of PRD-BC allows one form of `ww ask` and none of `ww team` ([ARD-BE](../decision-history/walter-worker-swarm-decision-history.md#ard-be)) |
| A plain terminal | All four commands. The lines of a step appear as the seats end | There is no session to compare with, and no card |

In Codex's sandbox `ww team start` and `ww team ask` end as `ww ask` does there, with the message and the whole command to run outside.

**Met when** a run with one step is carried out from a real session of each of the three tools, in Codex with a person who allows it, and from a terminal; and when with the signs of Codex's sandbox set both commands end with the message and start nothing.

## Out of Scope

- What a role is told, which document goes to whom, how many rounds there are, and what happens with a point that the author refuses. That is the skill (cicidi/the-super-lab#133).
- Models that talk to each other without the session in between.
- A command that adds up what a run did or cost. `facts.json` of each step and `ww session asked` have the facts.
- An upper limit in money. Claude Code has one for a call, `--max-budget-usd`. The help of `codex exec` 0.180.0 and of `opencode run` 1.19.5 names none (looked at on 2026-12-28).
- A second form in the rule for Codex.
- A change of `ww team show`, of the card or of the record.

## Resources Needed

- **Limits.** Each step costs money or a part of a plan, at most `--texts` times in a run. The texts go to every service of the table.
- **Preferences.** Nothing is built that `ww ask` or the record has already. No new dependency, no new setting.
- **Time.** Not given in cicidi/walter-worker#279. The code begins when cicidi/walter-worker#272 and cicidi/walter-worker#277 are merged.
- **Resources.** The automated tests need no model. The trials with real sessions are counted in the implementation plan (IMPL-BB); the OpenAI key is used sparingly ([ARD-AT](../decision-history/walter-worker-swarm-decision-history.md#ard-at)).
- **Tools.** Those of the [part on asking other models](walter-worker-swarm-prd-asking-models.md).

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | First version: PRD-BM to PRD-BV (cicidi/walter-worker#279) |
