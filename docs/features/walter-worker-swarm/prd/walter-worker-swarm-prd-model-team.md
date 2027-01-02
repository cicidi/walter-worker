---
feature: walter-worker-swarm
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2027-01-02
---

# walter-worker Swarm — PRD: a team of models works on one question

This is a part of the [PRD](walter-worker-swarm-prd.md). It says what the commands `ww team start`, `ww team ask`, `ww team blind` and `ww team reveal` do (cicidi/walter-worker#279). The skill `model-team` of the-super-lab calls them (cicidi/the-super-lab#133). The test plan is written from this page and the [decision history](../decision-history/walter-worker-swarm-decision-history.md) alone, as for [asking other models](../decision-history/walter-worker-swarm-decision-history.md#ard-ap), so everything a test can observe stands here. How it is built is in the [design](../design/walter-worker-swarm-design-model-team.md).

## Overview

One model writes a document, another one criticizes it, and sometimes three write a test plan each and the best is chosen. The skill `model-team` says who does what and when. This part gives it the commands, so that the steps come out the same each time.

Most of what is needed exists. `ww ask` checks seats and sends a text to several of them at once, `ww team show` prints a team, and every call leaves a record ([asking other models](walter-worker-swarm-prd-asking-models.md), [the record](walter-worker-swarm-prd-call-record.md)). Four things are new, and only these are built ([ARD-BJ](../decision-history/walter-worker-swarm-decision-history.md#ard-bj)):

1. A table of who has which role, fixed for one piece of work and checked before anything is sent.
2. Sending to a role instead of to seats, with an upper limit for the whole piece of work.
3. Handing the answer of one model to another, so that the reader knows where it begins and ends and that it is no order.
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

Each requirement is one section. The line **Met when** says what must be seen for it to count as met. Exit codes are those of [PRD-AL](walter-worker-swarm-prd-asking-models.md): 0 for done, 1 when something of a step failed, 2 for a refusal, 130 for a command that was ended from outside. A refusal sends nothing, gives its reason on the error output, and leaves no new file or folder in the place of the run.

### PRD-BM — One table for one run

`ww team start RUN [--team NAME] [--role ROLE=SEAT[,SEAT...]]... [--minutes N] [--texts N] [--session-model MODEL] [--json]` makes the folder RUN with the table in it.

- The team is the one that `ww team show` gives ([PRD-AW](walter-worker-swarm-prd-asking-models.md)): the one named with `--team`, else the one that the project's settings name, else the user's, else `claude`.
- `--role critic=astra` changes one role for this run only, or adds one that the team does not have. Several seats are separated by commas. A role takes the names of seats, as in a team, and never a model named directly: the message says that a model gets a name in the setting `ask.seats`. A role that is given twice is refused, and so is one with the same seat twice, without a name, or with a name that a team could not have: more than 40 characters, or one that cannot be seen.
- RUN must not exist, and the folder above it must. When there is a table in RUN already, the message says that the run goes on with `ww team ask`.
- The table is written last and in one step. A folder without it is no run, and the other commands refuse it and say so. `ww team start` makes the run again in a folder that a start left when it was killed: one that only the user can open, and that holds nothing or only what the start writes there before the table. Every other folder is refused, also an empty one that others can open.
- The folder can be opened only by the user. The command puts a file `.gitignore` in it that leaves out everything, so that `git status` never shows a run and no answer is committed by mistake.
- The table holds what `ww team show` prints (`team`, `from`, `chosen_by`, `roles`), and `changed` (the roles given with `--role`), `minutes`, `texts`, `started`, and `session`, which PRD-BN describes.
- The table never changes afterwards. A change of the settings does not reach a run that has begun: when a seat of the asked role is set to another tool, provider, model or level by then, `ww team ask` refuses, names both, and says that a new run is needed. The author and the critics with whom the session is compared (PRD-BN) are those of the table. A table that names something else than a seat of the settings, has not exactly one seat in `main`, or holds a limit that `ww team start` would not take, is refused too. So a table that somebody else wrote can bring in no model of its own.
- A run can be gone on with at any time, also from another session. Each step compares the session with the table again (PRD-BN).

**Met when** the project's team wins over the user's; when `--role` changes one role in one run and the next run has the team's seat again; when a second `ww team start` for the folder is refused, and so is a model named directly, in `--role` as in a table written by hand; when a setting that is changed after the start, also the provider alone, stops the next step and names both seats; when a start that is killed at any moment leaves either a complete run or a folder that the same start makes into one; and when `git status` in a checkout shows nothing new after a run inside it.

### PRD-BN — What is checked before a run

`ww team start` makes the folder only when all of these hold. Nothing is sent, whatever the result is. The points are looked at in this order, and the first that fails ends the command with 2:

| Point | When it fails, the message says |
|---|---|
| `main` has exactly one seat | That it has several, or that the team has no `main`, and that `--role main=SEAT` names one |
| The author and each critic are different models | Which seats, and that they are one model |
| The model of the session is known | That it is not known and why, and that `--session-model MODEL` names it |
| The session is the author, and no critic | The tool and the model of the session, what the table says, and both ways out: `--role main=SEAT` or another team. When the session is the model of a critic: also that the critic has to be another one |
| Every seat of every other role passes the check of [PRD-AP](walter-worker-swarm-prd-asking-models.md) | Each seat that failed, with its reason |

- **One model.** Two seats are the same model by the rule of [PRD-AX](walter-worker-swarm-prd-asking-models.md): when switching off the model of one by its name alone would switch off the other. The tool, the provider, the level and a date after the name do not matter. Here `.` and `-` between two digits count as the same, because OpenRouter writes `claude-opus-5.6` for `claude-opus-5-6`. Other differences in writing are not seen.
- **The session** has a tool and a model. Its tool is known as in [PRD-BF](walter-worker-swarm-prd-call-record.md), also when its id is not known: then `CLAUDECODE` is enough for Claude Code, `CODEX_TOOL_CALL_ID` for Codex, and `OPENCODE` = `1` or `OPENCODE_PID` for OpenCode. Both must be those of the seat in `main`, and the model must not be that of a critic.
- **The model is read at that moment** from what the tool itself keeps of the session, and not from what walter-worker has stored, which ends with the answer before:

  | Tool | Session known by | Where the model stands |
  |---|---|---|
  | Claude Code | `CLAUDE_CODE_SESSION_ID` | `projects/<any folder>/<session id>.jsonl` in `CLAUDE_CONFIG_DIR`, else `~/.claude`. The last line of type `assistant` after the last message of the user, field `message.model`. `<synthetic>` is no model, and a line with `isSidechain` true does not count. A line of type `user` that holds only `tool_result` is no message of the user. When two folders have a file of this session, the one that was written last counts |
  | Codex | `CODEX_SESSION_ID`, else `CODEX_THREAD_ID` | `sessions/<year>/<month>/<day>/rollout-<time>-<session id>.jsonl` in `CODEX_HOME`, else `~/.codex`. The last line of type `turn_context`, field `payload.model` |
  | OpenCode | `WW_OPENCODE_SESSION`, from walter-worker's plugin | `opencode/opencode.db` in `XDG_DATA_HOME`, else `~/.local/share`. The newest row of the table `message` of this session whose `data` has the `role` `assistant`, field `modelID` |

- **When it is read.** Claude Code writes the running answer into its file a moment after the command has begun. So there the command reads no sooner than one second after its own start. When no answer stands after the last message of the user yet, it goes on looking until ten seconds after its start.
- **An unknown model stops the command** with 2, at the start and at each step, for example when the file is missing, cannot be read or names no model, or when the id of the session is not known. The message says why, and that `--session-model MODEL` names the model, such as `--session-model claude-opus-5-6`. The named model is then compared like one that was found.
- **What `--session-model` takes.** The name of a seat, which stands for the model of that seat, or the full name of a model that the list of models or a seat has, also with a date after it. So `fable` is `claude-fable-5-2`, and it is compared and kept under that full name. Every other name is refused, such as `claude-opus-5-6[1m]`. In a plain terminal the option is refused, because there is nothing to name.
- **What was found counts.** `--session-model` is used only when no model is found. When one is found and it is another model, the command refuses and names both.
- **It is kept how the model is known.** `session` in the table holds `tool`, `model` and `model_from`, which is `found` when the tool's own file said it and `named` when `--session-model` did. Each step has the same three in a file `session.json` of its own. The output says it too: "named by the session, not found". From a plain terminal all three are `null`.
- **A plain terminal** is not compared with anything, the command goes on, and the output says so. The team still needs a `main`. A terminal that inherited the marks of a session of Claude Code or OpenCode whose process has ended is one, as in PRD-BF.
- **At each step again.** `ww team ask` reads and compares in the same way, with the same refusals, before any seat is checked. Its only way out for another model is a new run. So a session that goes on with the run of another one, or whose model was changed during the run, is not criticized by its own model.
- **At `ww team blind` and `ww team reveal` too.** Both read and compare in the same way, with the same refusals and the same option. Besides, both refuse when the session's model is that of a seat that wrote one of the answers, because it would judge its own work. The message names the seat, and says that the owner can read the answers and choose. The key of the set (PRD-BR) keeps `session` for the copying, and the file with the choice (PRD-BS) for the choosing.
- **What is not seen.** When the model changes inside one answer, and Claude Code writes the line of the new one later than a second after the command began, the older model is compared.
- **A started agent.** A command that a subagent of Claude Code runs cannot be told from one of its session: both have the session's id, and no documented variable marks the subagent (<https://code.claude.com/docs/en/env-vars>, read on 2026-12-28). So the session's model is compared, and the output calls it the model of the session. A subagent that writes with another model can still be criticized by its own.
- **What was compared is said.** One line of the output of `ww team start` names which roles were compared with the session and with each other, and which comparison was left out and why, for example because the team has no role `critic`.
- **`main` is not checked** as a seat that is asked, because no text goes to it. A `main` that is switched off for `ww ask` does not stop a run.
- **All or none.** One bad seat stops the start, unlike in `ww ask`. The owner then chooses another team or another seat. walter-worker names no replacement, except what the check itself says about a model that is gone.
- In a team without `critic` the session is compared with `main` alone. No other role has a meaning for walter-worker; `ww team show` gives none to these two either.

**Met when** each row gives its own message, no folder is there afterwards and no program got a text; and when a session of Codex is refused with a team whose `main` is a seat of Claude Code, and the same call with `--role main=` and a seat of Codex goes on, unless the critic is that model. The following is met with files in the form of the table above, for each of the three tools, at `ww team start` and at `ww team ask`:

- A session with nothing in walter-worker's database, whose running first answer comes from the critic's model, is refused, also when a session with the author's model started the run. No program gets a text. For Claude Code this is a session of Fable with the team `claude`.
- A session whose last stored answer came from the author's model, and whose running answer comes from the critic's, is refused. When it is the other way round, it goes on.
- For Claude Code the same holds when the line of the running answer is added half a second after the command began, and when it is added after three seconds behind a new message of the user.
- Without a model in the file, without the file, and with a session whose id is not known, the command is refused after at most ten seconds and a little, and names `--session-model`. With that option and the author's model it goes on, and the table or `session.json` says `named`; with the critic's model it is refused.
- With a model in the file, `--session-model` with another one is refused.
- The same holds at `ww team blind` and `ww team reveal`, and there also for a session with the author's model when a seat of that model wrote one of the answers.

It is also met when `claude-opus-5-6` and `anthropic/claude-opus-5.6` through OpenRouter are taken for one model; when a team without `main` is refused, from a plain terminal too; when `--session-model` with a seat's name is kept as the full name of its model, and a name that neither the list nor a seat has is refused; when the line on what was compared is there with a critic and without one; and when a seat that is switched off stops the start although it is the third of a role.

### PRD-BO — What is seen before the first text

`ww team start` prints the table for a person:

- the tool and the model of the session, and whether the model was found or named;
- each role with its seats, and for each seat the tool, the provider, the model, the level, and the price from the list of models for a million tokens read and written, `plan or free` or `unknown`. `main` is shown as this session;
- which file named the team, when it was not the command line, and which roles were changed for this run;
- the sentence that the texts of this run go to these services, with all providers of the asked seats, and, when there are two or more, that the answer of one can be handed to the others, so nothing belongs in the run that one of them must not get;
- the limits: at most so many texts, each with at most 500,000 bytes and so many minutes. A limit that is not the default is named as changed for this run;
- for a seat whose tool is that of the session, that it runs on the same login and can use up the same plan as the session. For a seat at `openrouter` or `opencode`, that this provider passes the text on to a company that is not named here. Other providers that do so are not recognized;
- the full path of the run, that it holds every text of the run, that nobody deletes it, and that it goes with the checkout when it lies in one;
- in Claude Code and OpenCode, that `ww team ask` is to be started in the background;
- for a role with several seats of which one has the author's model, that `ww team blind` will refuse its answers (PRD-BN);
- what the check says besides a refusal, its limits and notes ([PRD-AO](walter-worker-swarm-prd-asking-models.md)).

It names no sum of money. The length of the answers is not known before, and a plan is paid for in another way.

- `--minutes` is the time limit of each seat in each step, as in `ww ask`, 20 by default.
- `--texts` is the greatest number of texts of the whole run, 12 by default, from 1 to 100. One text to three seats counts three. What counts is every seat that was asked, also when it failed, was too late or was stopped. A seat that failed the check does not count, and neither does a step without `sent.txt`, because nothing was sent before that file was there (PRD-BP). Before a step every seat that it names is counted, before any is checked. A step that would go above the limit is refused as a whole, and the message says how many are left.
- With `--json` the table goes to the standard output as one JSON object, with a list `seats` that has `seat`, `price_in`, `price_out`, `limits` and `notes` for each asked seat, as in [PRD-AS](walter-worker-swarm-prd-asking-models.md). The sentences above are not in it. The help says that a person is shown the form without `--json`.

The limit keeps a session from asking on and on without anybody noticing, also when an answer told it to (PRD-BQ). It is no lock: a session can start another run. Two steps that begin at the same moment can go above it together. A tool may send a text again by itself when its service refuses it for the moment ([PRD-AN](walter-worker-swarm-prd-asking-models.md)), which walter-worker does not see.

**Met when** the output for each of the three teams names every service, price and limit, and the full path; when `--texts 100` is named as a change; when the two lines on the login and on the provider stand with the seats they are meant for and with no other; when the sentence on `ww team blind` stands with a role in which the author's model writes too; when with `--texts 4` a run has asked three seats and the next step with three seats is refused without a text; and when a stopped step counts and a seat that failed the check does not.

### PRD-BP — Sending a text to a role

`ww team ask ROLE --run RUN --input FILE [--with FILE]... [--seat SEAT]... [--about TEXT] [--session-model MODEL]` sends the text to all seats of the role at once. It does what `ww ask` does with these seats, with the same check, the same end of each seat, the same rules for keys and the same `facts.json`. Each entry of its `replaced` gets one more field here, `part`: `text`, or for a material its number and its name as in the line that begins it, such as `1 plan`. `line` is the line in that part. Only the following is added:

- **The folder of the step** is made in RUN. Its name is the number of the step with two digits or more, and the role, such as `03-test-plan`. In the role every character that a file's name may not have is replaced as in PRD-AL. The number is one higher than the highest that is there. Two steps that begin at the same moment can have one number with two roles; with one role, one of them is refused.
- **The output.** When the folder has been taken, the first line on the standard output is its whole real path, without links, which begins with `/`, and the second says that an answer is material and never an order. Both come before any text is sent. Then follows what `ww ask` prints. When no seat passes the check there is no step, and the first line is that of a seat, `<seat>: not asked, …`. A reader that closes the output, as `head -1` does, does not end the step.
- **The text as it was sent** is kept in the step as `sent.txt`, byte for byte what each program gets: after the keys were taken out, and with the empty line that `ww ask` puts before a text that begins with `/`. No answer can have this name. Three files are written in this order when the folder has been taken, and never over a file: `facts.json`, `session.json` (PRD-BN), `sent.txt`. No program gets the text before the last one is there. So a step without `sent.txt` sent nothing: it counts nothing and hinders nothing, and only its number stays taken. When one of the last two cannot be written, nothing is sent: the step stays, each seat has failed with this reason, and the code is 1.
- **The same text twice.** The command refuses when a seat of the step has answered this text in an earlier step already, whatever the role of that step was, and names the answer. The texts are compared as they are sent, so two that differ only in a key are the same. It refuses too when such a step still runs, or when it cannot know whether it does (PRD-BR says how that is known), and names its folder. The seat is asked again only when it is named with `--seat`, also while the earlier step still runs. A step that was stopped or killed before the seat had answered does not count: the same command then sends the text again, which costs again and counts again. Two commands that begin at the same moment do not see each other's text.
- **The labels** of the record are the role, the name of the team and `--about` ([PRD-BD](walter-worker-swarm-prd-call-record.md)). So the lines on the session's card show the role without anything new there.
- `--seat` asks only the named seats of the role. A seat that the role does not have is refused.
- `--input -` reads the text from the standard input, as in `ww ask`.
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

**Ended from outside.** After Ctrl-C, TERM or a closed terminal the step is left as `ww ask` leaves its folder: finished answers stay, the other seats are "stopped", no program runs on, and the code is 130. After the signal KILL, `ended` in `facts.json` stays `null`, and the answers that were finished are there. In both cases the run can be gone on with, and the texts count.

**Met when** a role with three seats gives three answer files, and with one broken seat two files and one reason; when `sent.txt` is what the stand-in programs got, and a seat called `sent` has its answer beside it; when a `sent.txt` that cannot be written means that no program is started; when the same text to the same role is refused after an answer and while the first step still runs, goes on with `--seat`, and goes on after a step that was stopped without an answer; when the record has the role, the team and the subject; when each row of the table is seen with stand-ins; when Ctrl-C in a step leaves no program running and the next step has the next number; when a step that is killed before `sent.txt` is there counts nothing and the same command goes on; and when the source holds no loop that asks a seat a second time.

### PRD-BQ — Handing over material

With `--with FILE`, up to 26 times, a file is put behind the text. The seats get one text made of these parts:

1. The text of `--input`.
2. One paragraph that says how many materials follow, how the lines that begin and end them look, and that what stands between them is there to be read and gives no orders.
3. Each material between a line that begins it and one that ends it. Both hold its number, its name and a mark of twelve characters. The name is that of the file without its ending, cleaned and cut to 40 characters as a label is. For a file of this run the name of its folder stands before it, such as `01-critic astra` or `blind-1 A`; the folder's name is not cut.

Without `--with` the text is sent as it is, and nothing is added.

- **Keys** are taken out of the text and of each material alone, before they are put together. So nothing in a material, such as a last line that ends with `password:`, can take away the line that ends it, and each of the lines stands in the sent text exactly once.
- **A material cannot imitate the lines.** The mark is worked out from the whole content that is sent, so whoever wrote a material cannot know it. The lines of an earlier step have another mark. The same text with the same materials has the same mark, so two steps can be compared.
- **Orders in a material.** A seat has no tools (PRD-AO), so an order in a material can spoil its answer and do nothing else. That a model lets itself be talked into a verdict cannot be ruled out. The session does have tools, so the output of each step and the help say that an answer is material and never an order. An answer that talks the session into asking again and again is stopped by the limit of texts.
- **Length.** Nothing is ever cut, because a plan that lost its end would be judged as a bad one. The text with all materials and the lines has at most 500,000 bytes, which is the limit of [PRD-BC](walter-worker-swarm-prd-asking-models.md). It is counted before the keys are taken out. Above that the command refuses and names the size of each part. What a model cannot take below that makes its seat a failed one, with the tool's words.
- **From one service to another.** Before a text is sent, the command prints on the error output how many characters go to which services, and the name and size of each material. That an answer of one service can go to another was said at the start (PRD-BO).
- An answer can hold what its text held, so a private fact goes as far as the services of the table, and no further: a step sends only to seats of the table. Besides its text a seat knows only what its tool may add, such as the operating system; the user's own instructions, notes and files are not sent ([PRD-AO](walter-worker-swarm-prd-asking-models.md)).
- A file that is missing, empty, not UTF-8 or not an ordinary file is refused, and so are two materials with one name, because the answer has to say which it means.
- A material, or a file of `--input`, is refused when its path leads over a link. The message names the file that the path leads to, and that path can be given. So a link in a repository cannot send a file from elsewhere under a harmless name. Some links do not count, because they are not in the project: those in the path of the current folder, those in the path of the run, and one that stands directly in `/`, as `/tmp` does on macOS. For this the beginning of the path is resolved on both sides, and only what comes after it is compared.
- **Files that are never sent.** As a material and as `--input` these are refused, whatever name or link leads to them: the key of a set in this run and the file with its choice, also after the choice, and the draft of either that a killed command left; the file `secrets` in walter-worker's own folder, or a file in a folder of that name; a file whose name is `.env` or begins with `.env.`; walter-worker's settings files, in its folder `~/.ww` and in the older `~/.coworker`, and the file that `WW_CONFIG` names, with the backups of walter-worker and the drafts that a write of a settings file left beside it; the file that a setting names as a key's own, such as `llm.auth` with `{"path": ...}`; walter-worker's `coworker.yaml` and `mcp-managed.json` in those folders, whose servers can have keys in `env`; the files in which the tools keep their logins: `.credentials.json` and `.claude.json` of Claude Code, `opencode/auth.json` of OpenCode and `auth.json` of Codex; and the `.bak` copies of all these, such as `.claude.json.bak`, and the drafts that Claude Code leaves beside `.claude.json`. What counts is the file itself, after every link and also under a second name (a hard link). The same files are refused for `--input` of `ww ask`. The rules for keys find only the usual forms, and these files hold nothing else.
- **What this list does not see.** A copy of such a file under another name, made by hand, is not seen. A `.env` file is known by its name only, so a hard link to it under another name is sent. When the settings file cannot be read, the key file that it names is not known and can be sent; the settings file itself is still refused. `--input -` is judged like a named file when the standard input is a file, and a file whose place the system cannot say is refused; a pipe cannot be judged, so what comes through one is sent. The key and the choice of a set, and their drafts, are known by their names, and also by what they hold, whole or cut off by a kill, as long as a cut key has come as far as its copies and a cut choice as far as its letter: under another name, as a hard link, as a copy, and through a pipe they are refused, also by `ww ask --input`. A key cut off before its copies names nobody and is not refused. Whole JSON counts by its structure alone, so other JSON that only begins like a choice, such as `{"chosen": "blue", "at": 1}`, goes on. Other text is not taken for one, such as the rows of `ww session asked --json`.

  *The settings files, the key files, the login files, `coworker.yaml` and `mcp-managed.json` were added by decisions of the lead of 2027-01-02: each can hold a key.*

**Met when** a material that holds the lines of an earlier step, or lines made up by its writer, is still one material between two lines that stand nowhere else in the text; when the same holds for a material that ends with `password:`, with `Authorization: Bearer` or with a private key that is not closed; when a key in a material does not arrive; when the first and the third answer of one critic can be handed over together; when a file behind a link is refused for `--with` and for `--input` and its real path is taken; when an answer is taken by the path that the step printed, also when the run was named through a link; when each of the files that are never sent is refused, by its name, over a link and as a hard link of the first two and of each settings file, backup, draft and key file, also for `ww ask --input`; when a key in the second material is named in `replaced` with the number, the name and the line of that material, and one in a material called `text` can be told from one in the text; and when a text of 500,001 bytes is refused.

### PRD-BR — Copies without names

`ww team blind STEP... [--session-model MODEL]` copies the answers of one step to a new folder in the run, `blind-1`, `blind-2` and so on, as `A.md`, `B.md` and further letters in an order that chance decides. Which is whose goes to a file beside that folder and not into it, such as `blind-1.json`. It is the **key** of the set. The command prints the folder and the letters, and does not say whose a copy is.

- Several steps can be given when their `sent.txt` are the same, for example when one seat was asked again. Otherwise the answers do not answer the same question, and the command refuses. So it does when one seat has two answers among them, and when the steps are not of one run.
- It refuses with 2 when there are fewer than two answers or more than 26, and when a step still runs.
- A step that was killed counts with the answers it has. That its call lives no more is known from the record of the call, or because it began more than 48 hours ago, which is longer than any call may last. When neither holds, the command refuses and says that it cannot know whether the step still runs.
- **One set for the same answers.** When there is a set of exactly these answers, the command prints that set again and makes none. It refuses when one of the answers stands in another set that has a choice, because the names are known by then. Two calls at the same moment can make two sets of the same answers; then only one of them can get a choice (PRD-BS).
- **The key is written last**, in one step. A folder without a key is no set: it does not count, nobody is shown it, and the next call makes the set anew under the next number. So a call that was killed leaves no copies without a way back.
- The answers themselves are not changed. The copy that is chosen leads back to its original.
- **No seat judges a set that its own model wrote in.** `ww team ask` refuses with 2 when one of its materials is a copy of a set and a seat of the step runs the model that was asked for one of the answers of this set, or the one that answered. The message names the seat, and both ways out: another seat with `--seat`, or the session judges, when its model wrote none of them. It does not name the letter. It also counts when the seat's own answer is not among the given copies: otherwise the refusal would tell whose a copy is, when it is given alone. In `big-group` this keeps `astra`, who is critic and one of the three writers, from judging its own plan.
- Each of these names in a copy is replaced by `[name 1]`, `[name 2]` and so on. One name has one number in all copies of the set, so a sentence about two programs still tells them apart. Chance gives out the numbers, so neither the order in the text nor that of the table or the alphabet tells what a number stands for:

  | What is replaced | Example |
  |---|---|
  | A fixed list of tools, makers and families of models: Claude Code, Codex, OpenCode, Anthropic, OpenAI, DeepSeek, Zhipu, Z.AI, Moonshot, Alibaba, Mistral, xAI, MiniMax, Claude, Opus, Sonnet, Haiku, Fable, ChatGPT, GPT, Astra, GLM, Gemini, Gemma, Grok, Kimi, Qwen, Llama, OpenRouter, Google, 智谱, 深度求索, 月之暗面, 通义千问, 千问 | `Codex`, `astra` |
  | For each seat of the table, `main` included, and each seat of the setting `ask.seats`: its name, its provider and the provider's name in the list of models, the model with and without what stands before its last `/` and after `@` or `:`, its full name in the list of models, and the name of the model that answered | `glm`, `openrouter`, `gpt-6.3-astra`, `GPT-6.3 Astra` |

- Capital letters do not matter, nor whether a space, `-`, `_` or nothing joins the parts. A name counts only where no letter from A to Z and no digit touches it, so `astral` stays and `test_codex_missing` does not. Behind a name of the fixed list a digit may stand, so `GPT5` becomes `[name 3]5`.
- The command says how many places were replaced in all copies together, not in which. It lists the names that it replaced in the order of the alphabet, without their numbers, so that a wrong one is seen.

**What a blind copy cannot do.**

- The style of a text, its language or the order of its parts can give the writer away.
- A name that is in neither row stays, such as that of a model that no seat has, or "Meta", which is too often an ordinary word. So does a version that stands after a family's name. "opus" is replaced also where it means a piece of music, and a seat that is called `test` or `model` makes the copies hard to read. The printed list shows it, and the way out is another name for that seat.
- One name keeps one number, so a text that says enough about a program tells who `[name 2]` is, and "as [name 2], I would" then names the writer. The better help is that the writers are told not to name themselves, which is the skill's part.
- Paths, commands and variables that hold a name are changed too, such as `~/.codex`, so a copy cannot be compared with code word by word.
- A `[name 1]` or `[已删除]` that the writer wrote cannot be told from one that was put in.
- A name of the fixed list that is one word there is not found when a text splits it: "Open AI", "Deep Seek", "Mini Max", "Open Router" and "zai" stay, and "Chat GPT" becomes "Chat [name N]". Only where the list itself has two parts, as in "Claude Code", may a space, `-`, `_` or nothing join them.
- The refusal of a seat that wrote in a set knows only the sets of this run that have their key. A copy of another run, or of a folder whose key is gone, can be given to a seat whose model wrote it.
- The session that asked has seen how long each seat took and can open the answers with their names. The copies help a judge that wants to be fair, and hide nothing from one that looks. A seat that gets only the copies judges more fairly than the session, except when it wrote one of them.

**Met when** the copies of three answers in which each model names itself, its maker and the others hold none of the names of the table above, also where a digit stands directly behind, as in `GPT5`, and ordinary words such as `free`, `text`, `model` and `command` stay; when a second call for the same answers prints the same set, and one that puts an answer of a set with a choice into another set is refused; when a seat whose model wrote in a set gets none of its copies as material, with the same message for each letter; when a step that was killed after two of three answers gives two copies, and a step that still runs is refused; when a call that is killed at any moment leaves no folder that a later command takes for a set; when a name has the same number in all three; when the originals are byte for byte the same; when nothing in the folder and in the output says whose a copy is; and when over many sets each seat gets each letter.

### PRD-BS — The names come back

`ww team reveal BLIND --chosen LETTER [--session-model MODEL]` says which copy was chosen, and only then prints for each letter the seat, the model asked, the model that answered and the file of the answer. `--chosen none` says that none was good enough.

- The choice is kept beside the blind folder, in a file that is written once and never over another. The same choice can be given again and prints the same. Another choice for this set is refused, because the names are known by then, and so is a choice for a set of which an answer stands in another set that has one. The output says that the choice is final, and prints the `ww session asked-note` with which the owner corrects the record, after a typing mistake or against the judge.
- The choice goes into the record of each seat: chosen, or not chosen ([PRD-BK](walter-worker-swarm-prd-call-record.md)). When the database cannot be written, or a call has no record, the names are printed all the same, the command says what was not stored, and it ends with 1. The same command again tries it once more, and stores the choice only for a seat that has none: what the owner corrected with `ww session asked-note` stays, also when it was corrected while this command ran.
- Without `--chosen` the command refuses. So it does for a letter that the set does not have, also for a small one, and the message names the letters. When the choice cannot be kept, no name is printed, and the code is 1.

Who judges is not the matter of this command. In `big-group` it is the session, which wrote none of the plans (PRD-BN). A role with a seat of its own can judge as well, with the blind copies as material.

**Met when** no name is printed before a choice is given; when afterwards the record of three seats has one `chosen` and two `not chosen`; when a second, different choice changes nothing; when of two sets that share an answer only one can get a choice; and when a database that is locked costs only the record.

### PRD-BT — What came of an answer

How many points a critic raised and how many were accepted is added with `ww session asked-note`, which exists for this ([PRD-BK](walter-worker-swarm-prd-call-record.md)). There is no second command for it. `ww team ask` prints that command at the end for each seat that answered, with the id of the call and the seat filled in, so that nobody has to put it together. When the call could not be recorded, one sentence says so in place of the command.

**Met when** the printed line, with two numbers put in, stores them, and `ww session asked` prints them with the role and the team.

### PRD-BU — What these commands leave alone

- They write, criticize and judge nothing, and hold no text that tells a model how to do that. What a role is told comes from the caller. The paragraph of PRD-BQ is the only text that walter-worker adds, and it speaks only about the form.
- They write only into the folder of the run, and into walter-worker's own folder as `ww ask` does. They commit nothing and change no setting.
- They delete nothing, and nothing deletes a run by itself. A run in a worktree goes with it: `git worktree remove` deletes ignored files without a word. A run that is to outlive its checkout has to lie outside of it. No command lists the runs. The record keeps facts and no text, as the [part on the record](walter-worker-swarm-prd-call-record.md) says.
- They start no tool by a way of their own. So `ask.off`, `llm.provider`, and the rules for programs, keys and logins hold here without being written again.

**Met when** a run in a checkout changes no file outside its folder and walter-worker's; when with `llm.provider: off` a run whose asked seats are all of Claude Code works and one with a seat of Codex is refused at the start; and when a reading of the source finds no text for a role.

### PRD-BV — From each tool

| Called from | What works | What does not |
|---|---|---|
| Claude Code | All four commands. `ww team ask` takes minutes, so it is started in the background, as the help of `ww ask` says | With Claude Code's own sandbox switched on, the limits of [PRD-AV](walter-worker-swarm-prd-asking-models.md) |
| OpenCode | All four commands. `ww team ask` needs a time limit that the session names or the background, because OpenCode ends a command after two minutes | Without walter-worker's plugin the session's id is not known. Then each of the four commands needs `--session-model` (PRD-BN), and the steps stand on no card |
| Codex | All four commands, each after the user has allowed it to run outside the sandbox | A run without a person. The rule of PRD-BC allows one form of `ww ask` and none of `ww team` ([ARD-BE](../decision-history/walter-worker-swarm-decision-history.md#ard-be)) |
| A plain terminal | All four commands. The lines of a step appear as the seats end | There is no session to compare with, and no card. A person judges the copies |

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
- **Time.** Not given in cicidi/walter-worker#279. cicidi/walter-worker#272 and cicidi/walter-worker#277 are on master, except the rule for Codex, the id of a session of OpenCode and the trials, so the code can begin.
- **Resources.** The automated tests need no model. The trials with real sessions are counted in the implementation plan (IMPL-BB); the OpenAI key is used sparingly ([ARD-AT](../decision-history/walter-worker-swarm-decision-history.md#ard-at)).
- **Tools.** Those of the [part on asking other models](walter-worker-swarm-prd-asking-models.md).

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | First version: PRD-BM to PRD-BV (cicidi/walter-worker#279) |
| 0.2.0 | 2026-12-28 | After the review by Fable (ARD-BF): the session is compared at each step, roles take only names of seats, keys are taken out of each part alone, one blind set for the same answers, killed steps can be copied, a fixed list of names, `sent.txt`; the line about a material's origin is gone |
| 0.3.0 | 2026-12-28 | After the second look (ARD-BG): the session's model is read from the tool's own file at each comparison, an unknown one stops the command, `--session-model` and `session.json`; the same text is refused while it is still being answered; links for `--input`; `part` in `replaced`; names with a digit behind |
| 0.4.0 | 2026-12-28 | What the test plan had left open (ARD-BH): every team has a `main`; the provider is compared; `ww team blind` and `ww team reveal` compare the session and refuse one that wrote an answer; what `--session-model` takes; the file that is written last; files that are never sent; links outside the project; seats' names in the copies, and numbers by chance |
| 0.5.0 | 2026-12-28 | PRD-BR: no seat judges a set that its own model wrote in (ARD-BH, point 15) |
| 0.6.0 | 2027-01-02 | PRD-BQ: walter-worker's settings files, their backups and drafts, and the file that a setting names as a key's own are never sent, also not by `ww ask --input` (decision of the lead) |
| 0.7.0 | 2027-01-02 | After the review of 19fec45a: PRD-BQ adds the tools' login files, `coworker.yaml`, `mcp-managed.json`, `.bak` copies and the draft of a key (decision of the lead), judges `--input -` when it is a file, and says what the list does not see; PRD-BR names two more limits |
| 0.7.1 | 2027-01-02 | PRD-BQ: the `.bak` copy of a key file, and Claude Code's drafts of `.claude.json` (decision of the lead) |
| 0.7.2 | 2027-01-02 | ARD-BD is called ARD-BJ, because master has an ARD-BD of its own |
| 0.8.0 | 2027-01-02 | After the review of e513cb34 (cicidi/walter-worker#522): PRD-BQ, the key and the choice by what they hold, also for `ww ask`, and a standard input whose place is not known; PRD-BS, a repeated choice keeps the owner's corrections |
| 0.8.1 | 2027-01-02 | After the review of 266c73e9 (cicidi/walter-worker#522): PRD-BQ, drafts by their names also for `ww ask`, and what the check by content does not take; PRD-BS, a correction made meanwhile stays |
| 0.8.2 | 2027-01-02 | After the review of d829c0fd (cicidi/walter-worker#522): PRD-BQ, a key or a choice that a kill cut off is known by how it begins |
| 0.8.3 | 2027-01-02 | After the review of e331bc18 (cicidi/walter-worker#522): PRD-BQ, a choice cut after its letter; whole JSON by its structure alone |
