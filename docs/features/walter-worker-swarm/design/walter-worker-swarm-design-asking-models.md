---
feature: walter-worker-swarm
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# walter-worker Swarm — Design: asking other models

This is a part of the [design](walter-worker-swarm-design.md). It says how the [PRD part on asking other models](../prd/walter-worker-swarm-prd-asking-models.md) is met; the words tool, provider, level, seat and team are explained there. Open questions stand in the [design's table](walter-worker-swarm-design.md#open-questions), QUES-Q to QUES-V.

What is said about a tool holds for Claude Code 2.1.349, Codex CLI 0.154.0 and OpenCode 1.19.5. It carries one of three marks. **Tried** means that it was tried on 2026-12-28 against a stand-in: a small server on the same machine that takes the place of the model's service and writes down what it is sent. The record is `../raw/research/2026-12-28-ask-tools-trial.md`. **Documented** means that it was read in the tool's own help or documentation and not tried. **UNKNOWN** means neither. One real model has answered: `openai/gpt-6.3-astra` through OpenCode. Codex was updated to 0.180.0 later that day; its trials are to be repeated (IMPL-AH).

## Problem Statement

The three programs are called in different ways, and none of them is made to answer a text and do nothing else. Each is a coding agent. By default it adds the user's own instruction files to the text, offers the model tools that read files, and in some cases picks another level or another model without a word. The trials found one such case or more in each of the three (DSGN-U to DSGN-W).

## Solution

One command checks all seats, then starts one program for each seat and collects the answers. What differs between the tools is kept in one adapter for each: a small part with the same two operations, `check` and `ask`. Everything else, the settings, the time limit, taking the keys out and the files, exists once.

## Design

### DSGN-R — The command

This implements PRD-AL, PRD-AN and PRD-AR. The three stages of PRD-AL are carried out in this order:

1. **The call is read.** Read the settings and resolve every name to a seat (DSGN-S). Read the text. Look whether the output folder can be written and is free.
2. **The seats are checked.** Look whether the machine is offline (DSGN-Y) and whether this is a sandbox without network (DSGN-Z). Refresh the list of models if it is too old (DSGN-X). Check all seats, each in a thread of its own (DSGN-T).
3. **The seats are asked.** Take the keys out of the text (DSGN-Y). Make `facts.json` with the option of the system that fails when the file exists; this is what keeps a second call out of the folder. Ask all seats, each in a thread of its own, write each answer when it arrives, and write `facts.json` again at the end.

Each answer is written under another name in the same folder and then linked to its own name, which fails when that name is taken. `facts.json` is replaced in one step. So a reader never sees half of a file.

An adapter offers these two operations. They are all that the command knows of a tool:

| Operation | Gets | Gives |
|---|---|---|
| `check` | The seat | The reason why it cannot be used, or an empty text; the sentences for `limits` |
| `ask` | The seat, the text without keys, an empty folder, the time limit | The answer or the reason, the model that answered, the tokens read and written |

`ww task run` keeps its own way of starting an agent. Only the function that waits for a program and ends it is shared (DSGN-Y).

### DSGN-S — Seats, teams and switches in the settings

This implements PRD-AM, PRD-AW and PRD-AX. Four keys are added to the settings file (core-cli [DSGN-K](../../core-cli/design/core-cli-design.md)):

| Key | Type | In a project's file | Default |
|---|---|---|---|
| `ask.seats` | Object: name to seat | No | The five seats of PRD-AM |
| `ask.teams` | Object: name to object of role to seat name or list | Yes | The three teams of PRD-AW |
| `ask.team` | Text | Yes | `claude` |
| `ask.off` | List of text | No | Empty |

The settings know text, numbers, switches and lists today. An object is a new type there: `ww config set` takes it as JSON, and its value is checked when it is written, so that a wrong seat is refused at once.

`ask.seats` and `ask.teams` differ from every other key in one point: the value is put together from all places, name by name, with the project before the user and the user before the default. For the other keys the first place that has a value wins as a whole.

A value that cannot be used is dropped by the settings today, with a remark, and the next place counts. For the keys under `ask.` that would let a seat that comes with walter-worker step in for one the user has mistyped, against PRD-AP. The three commands therefore ask the settings for their remarks too, and do what the table in PRD-AM says for the key or the file that a remark is about. A team is looked at only when it is asked for, so a mistake in another one does no harm.

`ww team show` reads the same way and prints; it asks no tool.

### DSGN-T — The check

This implements PRD-AP. The order of the points stands in the PRD. The first four need no program. The rest is asked of the tool each time, because a login can end at any moment:

| Point | Claude Code | Codex | OpenCode |
|---|---|---|---|
| Logged in | `claude auth status`: exit code 1 and `loggedIn: false` without a login (tried) | `codex login status`: "Not logged in" and exit code 1 (tried) | `opencode models <provider>`: "Provider not found" and exit code 1 without a login (tried) |
| The model exists | It stands in the list of models. Claude Code has no command that lists them (its help) | It stands in `codex debug models --bundled` (tried) | It stands in `opencode models <provider>` (tried) |
| Its levels | From the list of models, as far as `--effort` knows them | From the same output, without `ultra` | The `variants` in `opencode models <provider> --verbose` (tried) |

- **Codex.** `--bundled` gives the list that is built into the program. Without it, a router in the user's `config.toml` replaces the list (tried), and the check would speak about another service.
- **Two sources.** The tables of PRD-AP say which one decides. The installed program is asked where it can answer, because it is what gets the text; the list of models only makes the message better.
- **An expired key.** On 2026-12-28 `opencode models opencode` listed `gpt-6.3-astra`, and the call itself was refused with "This API key has expired" (code 401). No tool has a command that asks its service about the login without a paid call, as far as was found. The seat fails while it is asked, with these words as the reason.
- **An outdated Codex.** A model that Codex does not know and that the list of models has under `openai` leads to the message "update Codex". It can be wrong for a model that OpenAI does not offer in Codex at all; nothing on the machine tells the two apart.
- **OpenCode without a login.** OpenCode says the same for an unknown provider and for one without a login. The list of models tells the two apart.
- **Why the level is checked here.** None of the tools refuses a wrong one. Claude Code warns and takes the default, OpenCode sends none, and Codex takes the nearest or sends the wrong word on (all tried).

The model that answered is compared after the call, as PRD-AP says. Claude Code names it. Codex names one only when its service passed the text to another model: its program holds the message "model rerouted:" for that, which was not seen in a trial. OpenCode names none. So a model that a service swaps without a word stays unnoticed with these two, and the facts then say "unknown".

### DSGN-U — The adapter of Claude Code

The call, with the text on standard input:

```
claude -p --safe-mode --tools "" --disable-slash-commands --no-session-persistence
  --model <model> --effort <level> --system-prompt <our sentence>
  --settings {"switchModelsOnFlag": false} --output-format stream-json --verbose
```

| Part | Why | Mark |
|---|---|---|
| `--tools ""` | No tool is offered | Tried |
| `CLAUDE_CODE_DISABLE_ATTACHMENTS=1` | With `--tools ""` alone, Claude Code itself reads a file that the text names as `@/path` and sends its content. This variable stops it ([its documentation](https://code.claude.com/docs/en/env-vars)) | Tried |
| An empty line before a text that begins with `/` | Otherwise `/usage` is carried out and nothing is sent | Tried |
| `--safe-mode` | Leaves out the user's instruction files, skills, plugins, hooks and MCP servers | Tried for the instruction files |
| `--output-format stream-json` | The answer comes with the name of the model that the service gives. The shorter format `json` names the one that was asked, also when another answered | Tried |
| `switchModelsOnFlag: false`, `CLAUDE_CODE_DISABLE_MODEL_ACCESS_FALLBACK=1` | Claude Code can pass a text to another model when its service flags it, or when the account has no access to the model ([its documentation](https://code.claude.com/docs/en/model-config.md)) | Documented; that the options are accepted was tried |
| `--no-session-persistence` | No conversation is kept | Documented |

The answer is complete when the last event says so without an error and the model stopped by itself, and not because it reached its longest answer.

`claude_env` of `src/ww/memory/llm.py` builds the environment and takes out the variables that lead Claude Code to another service. `CLAUDE_CODE_EFFORT_LEVEL` is taken out too, because it counts before `--effort` (documented). A level in the user's settings is not used with `--safe-mode`: with `effortLevel` set to `low` and no `--effort`, the request still held the model's own default, `medium` (tried).

It runs in the folder `~/.ww/model-calls`, as the summaries do, because the Live page knows by that folder that a run of Claude Code is no session of the user's.

Claude Code 2.1.349 does not know `claude-opus-5-6`: it writes "unrecognized_model" on the error output and sends the name and the level as they are (tried). Whether the service accepts that is UNKNOWN until the first real call.

### DSGN-V — The adapter of OpenCode

The call, with the text on standard input:

```
opencode run --pure -m <provider/model> --variant <level> --agent ask --title ask --format json
```

| Part | Why | Mark |
|---|---|---|
| `OPENCODE_CONFIG_CONTENT` with `{"permission": {"*": "deny"}}` | No tool is offered, and a call of one is refused as unavailable | Tried |
| The agent `ask`, defined in the same variable with our sentence | Takes the place of OpenCode's long instructions | Tried |
| `--title` | Otherwise OpenCode sends the text a second time to have a title made. Which model gets that request with a real provider is UNKNOWN | Tried |
| `OPENCODE_DISABLE_CLAUDE_CODE=1` | Otherwise the user's `~/.claude/CLAUDE.md` is sent along | Tried |
| `XDG_CONFIG_HOME` set to an empty folder | Otherwise the `AGENTS.md` in OpenCode's settings folder is sent along | Tried |
| `OPENCODE_DISABLE_PROJECT_CONFIG=1` | Otherwise an `AGENTS.md` in any folder above the working folder is sent along | Tried |
| `OPENCODE_DB=:memory:` | No conversation is kept | Tried |
| `--pure` | No plugins | Documented |

All other variables whose name begins with `OPENCODE_` are taken out, except `OPENCODE_API_KEY` and `OPENCODE_AUTH_CONTENT`, which are logins. `OPENCODE_PERMISSION` of a calling session could otherwise allow tools again.

The empty settings folder has a price: a provider that the user defined in OpenCode's own settings file is not known here. The logins are in another folder and stay in use.

The event `step_finish` holds the tokens and why the model stopped; only `stop` is a complete answer. The tokens read are `input` and the two values under `cache` together, and the tokens written are `output` and `reasoning` together: for a text of 13,225 tokens `input` alone was 3 (seen with the real service, 2026-12-28). The events do not name the model.

### DSGN-W — The adapter of Codex

The call, with the text on standard input:

```
codex exec --ephemeral --skip-git-repo-check --ignore-user-config --ignore-rules --strict-config
  -s read-only --json -m <model> --disable <feature>... -c <setting>... -
```

**Taking the tools away.** `-s read-only` still lets the model read every file. Switching the features off left the tool that changes files and the subagents on offer. What works is a catalog of our own, the setting `model_catalog_json` ([its documentation](https://learn.chatgpt.com/docs/config-file/config-reference)): a file that tells Codex what a model can do. The adapter takes the entry of the asked model from `codex debug models --bundled` and changes these fields:

| Field | New value |
|---|---|
| `shell_type`, `multi_agent_version` | `disabled` |
| `apply_patch_tool_type`, `model_messages` | `null` |
| `tool_mode` | `direct` |
| `experimental_supported_tools` | An empty list |
| `supports_search_tool` | `false` |
| `input_modalities` | Text only |
| `base_instructions` | Our sentence |

These features are switched off besides: `shell_tool`, `unified_exec`, `code_mode_host`, `multi_agent`, `sleep_tool`, `apps`, `plugins`, `image_generation`, `view_image`, `goals`, `hooks`, `skill_search`, `tool_suggest`, `browser_use`, `computer_use`, `in_app_browser`; and `web_search` is `disabled`.

Tried with the entries of `gpt-6-astra` and `gpt-5.5`: the only tool left is `request_user_input`, which answers that it is unavailable. The stand-in asked for commands, files, a patch and a subagent under 17 names. Codex refused each as an "unsupported call". The refusal comes from Codex's list of tools, before any sandbox, so it does not rest on the fact that the sandbox of the machine of the trial cannot start a command. Whether the real service accepts a request in this form is UNKNOWN.

**Leaving out the user's text.** These settings are `false`: `include_environment_context`, `include_permissions_instructions`, `include_collaboration_mode_instructions`, `include_apps_instructions`, `skills.include_instructions`, `skills.bundled.enabled`. `project_doc_max_bytes` is 0. A text that holds `$name` of an installed skill still brings that skill's file, unless `skills.config` switches the file off by its path. The adapter lists every `SKILL.md` there that lies below the `skills` folder of Codex's settings, below `~/.agents/skills`, or below `/etc/codex/skills` ([its documentation](https://learn.chatgpt.com/docs/build-skills) names the last two). This was tried for the first folder.

**What cannot be left out.** Codex sends the file `AGENTS.md` of its settings folder. No setting against it was found, neither in the documentation nor in the trial. A settings folder of our own would avoid it, but the login is in that folder, and Codex writes a renewed login there: a copy could end the user's login. So the check looks for the file, and for `AGENTS.override.md`, and says it. It is the only exception of PRD-AO (ARD-AR, point 11).

**The right service.** `--ignore-user-config` leaves out `config.toml` with its router and its default model, and the login stays in use (documented; that a router is left out was tried). `OPENAI_BASE_URL` stands in the program; whether it leads Codex to another address is UNKNOWN, so it is taken out of the environment.

**A complete answer** ends with the event `turn.completed`. `turn.failed` or `error` makes the seat a failed one, whatever text came before.

**After an update of Codex.** `--strict-config` makes a setting that Codex no longer knows an error, and so is an unknown feature (tried). The seat then fails with Codex's own words and sends nothing with a tool switched on. A new tool under a new name would not be noticed; Risks in the [design](walter-worker-swarm-design.md#risks-and-mitigations) has it.

### DSGN-X — The list of models

This implements PRD-AS, PRD-AT and PRD-AU. The list is fetched from <https://models.dev/api.json>, the source that OpenCode uses too. On 2026-12-28 it had 7.5 MB with 330 providers and was the same as OpenCode's own copy (tried). OpenCode's `models --refresh` is not used for it: it reports success without a network (tried).

The file `~/.ww/models.json` keeps the time of fetching and, for each model, these fields:

| Field | From models.dev |
|---|---|
| Provider, model, name, family | As they are |
| Price for tokens read and written | `cost.input`, `cost.output`, in dollars for a million tokens |
| Levels | The values of the entry `effort` in `reasoning_options` |
| Release date | `release_date` |
| Going away | `status` is `deprecated` |
| Gone | Set by walter-worker: the model is no longer in the list, and a seat still uses it. The old row is then carried over at each refresh, so that its family stays known, until the model is back or no seat has it |

The file holds all providers, so a login that is made later finds its models there. What counts as a list stands in PRD-AT. The new and the gone models are found by comparing the old file with the new list; which of them are shown is decided after that. The file is replaced in one step.

At the moment of a refresh, `opencode models --refresh` is run too when OpenCode is there, so that OpenCode knows the new models. Its result does not matter for the list.

`ww models` asks the tools as the check does, but once for each tool, not for each model. OpenCode's models come from `opencode models --verbose`, which lists the providers with a login. The `openai` rows of the list hold models for pictures, speech and search too; the condition "has levels" of PRD-AS keeps them out.

### DSGN-Y — Starting, stopping, keys, offline

This implements PRD-AQ and the ends of a call in PRD-AN.

**Starting.** Every program is started without a shell and in a process group of its own. The variable `PWD` is set to its working folder. OpenCode takes its folder from `PWD` and not from the folder it is started in: with the caller's `PWD` it sent the path and the `AGENTS.md` of the caller's checkout (tried). Every variable whose name ends with `_BASE_URL` is taken out, because the tools' libraries can take the address of the service from it; which of them do was not tried. The text goes to standard input. No argument holds any part of it.

**Stopping.** `_wait` in `src/ww/tasks.py` does this already for one program: at the time limit and at Ctrl-C it ends the whole group. The programs of the check are started and ended the same way. With several programs in threads, Ctrl-C and TERM reach only the command itself, so the command keeps the groups it has started and ends each of them. A program that leaves its group on purpose is not reached. When `ww ask` is killed with the signal KILL it can end nothing; the started programs then run to their own end, and nobody reads the answers.

**Keys.** `redact` of `src/ww/redact.py` runs once on the text, before the first program is started, and again on everything that a tool says before it is cut, printed or written. Cut first, half a key could stay that no rule knows.

**Offline.** The setting is `llm.provider`. It is the only one with which a user keeps text from leaving through walter-worker. It is read before any tool is asked, and with `off` no adapter is called and nothing is fetched. When the user's settings file cannot be read, `ww models` does the same. QUES-Q asks whether that is what the owner wants for Claude Code.

### DSGN-Z — Called from each of the three tools

This implements PRD-AV. A calling session leaves variables behind for the commands it runs. An adapter takes out those that would change its own tool; the logins stay. For Claude Code these are `CLAUDECODE`, `CLAUDE_CODE_SESSION_ID`, `CLAUDE_EFFORT` and the ones of DSGN-U, for OpenCode those of DSGN-V, and for Codex `CODEX_THREAD_ID`, `CODEX_CI` and the ones that begin with `CODEX_SANDBOX`.

| Caller | What it does with a command | Mark |
|---|---|---|
| Claude Code | Runs it with the user's network. A call of some minutes needs its background mode | A `claude -p` inside a session is in use for the summaries |
| OpenCode | Asks for permission by its own settings, and runs it with the user's network | Documented; no real session tried |
| Codex | Runs it in a sandbox without network, unless the user allows it outside | See below |

**In the sandbox of Codex** the variable `CODEX_SANDBOX_NETWORK_DISABLED` is set. The name stands in the program 0.154.0; that it is set there was not seen, because the sandbox does not start on the machine of the trial. `ww ask` looks for it first and ends with the message of PRD-AV.

Codex can also be told by a rule in `~/.codex/rules/default.rules` to run a command outside the sandbox without a question ([its documentation](https://learn.chatgpt.com/docs/agent-configuration/rules)). `ww` does not print such a rule: `prefix_rule(pattern=["ww", "ask"], decision="allow")` would let every later session of Codex send any text it can read to the user's seats. A run of Codex without a person, which cannot ask, therefore cannot use `ww ask`. Whether the owner wants the rule all the same is QUES-V.

On a Linux that does not let programs open a sandbox, every command inside Codex fails before `ww` starts, so no message of ours can appear there. A command that the user allows outside the sandbox should run there too; that is an inference and was not tried.

### DSGN-AA — Room for `model-team` and for the record of a call

`model-team` will be a part of walter-worker (ARD-AS, cicidi/walter-worker#279) and is not designed here. `ww team` is a group of commands from the start, with `show` as its only one, so that the others can be added. It needs three things of this part: reading a team, checking seats, and asking them. Each is a function in `src/ww/` that gives its result back as data and prints nothing; the commands only print what these functions return. So `model-team` calls them in the same program and need not start `ww ask` and read its files.

cicidi/walter-worker#277 will show the calls of a session on its card and keep their facts. It is not part of this design. What it needs from here is kept possible:

- Each seat of a call has one place where it starts and one where it ends, with the time, the seat, and the result or the reason. A failed check has the same reason at hand.
- The caller is known from `CLAUDE_CODE_SESSION_ID` or `CODEX_THREAD_ID`. These are read before an adapter takes them out.
- The labels role, team and document will come as options of `ww ask`. The names `--role`, `--team` and `--about` stay free for them.
- The number of the command's own process is what tells a call that runs from one that was killed.
- `facts.json` can get further fields. A reader must ignore those it does not know.

## Out of Scope

See the [PRD part](../prd/walter-worker-swarm-prd-asking-models.md#out-of-scope).

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | DSGN-R to DSGN-AA (cicidi/walter-worker#272) |
| 0.1.1 | 2026-12-28 | DSGN-T: an expired key; DSGN-Y: `PWD`. Both seen in the first call to a real service |
| 0.1.2 | 2026-12-28 | DSGN-AA: what `model-team` needs (ARD-AS) |
| 0.2.0 | 2026-12-28 | Follows PRD 0.2.0: three stages, two sources of the check, when an answer is complete, no lasting rule for Codex; OpenCode's `AGENTS.md` in folders above, and how it counts tokens |
