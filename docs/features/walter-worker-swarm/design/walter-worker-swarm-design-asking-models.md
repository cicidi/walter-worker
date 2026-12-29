---
feature: walter-worker-swarm
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# walter-worker Swarm — Design: asking other models

This is a part of the [design](walter-worker-swarm-design.md). It says how the [PRD part on asking other models](../prd/walter-worker-swarm-prd-asking-models.md) is met; the words tool, provider, level, seat and team are explained there. Open questions stand in the [design's table](walter-worker-swarm-design.md#open-questions), QUES-Q to QUES-X.

What is said about a tool holds for Claude Code 2.1.349, Codex CLI 0.180.0 and OpenCode 1.19.5. It carries one of three marks. **Tried** means that it was tried on 2026-12-28 against a stand-in: a small server on the same machine that takes the place of the model's service and writes down what it is sent. The record is `../raw/research/2026-12-28-ask-tools-trial.md`. **Documented** means that it was read in the tool's own help or documentation and not tried. **UNKNOWN** means neither.

The three calls below were also made with the real services on that day, two for each tool, from the command tool of a session of Claude Code, with short invented texts at the level `low`. All six were answered. `claude-opus-5-6`, `gpt-6.3-astra` and `deepseek/deepseek-v4-pro` gave the right sum. `claude-fable-5-2`, `gpt-6.3-astra` and `zai-coding-plan/glm-5.4` were asked for a word in a file that the text named in six ways, and answered that they had no file. A call read between 135 and 724 tokens. OpenAI's two calls cost $0.0066 together, reckoned with the prices of the list.

## Problem Statement

The three programs are called in different ways, and none of them is made to answer a text and do nothing else. Each is a coding agent. By default it adds the user's own instruction files to the text, offers the model tools that read files, and in some cases picks another level or another model without a word. The trials found one such case or more in each of the three (DSGN-U to DSGN-W).

## Solution

One command checks all seats, then starts one program for each seat and collects the answers. What differs between the tools is kept in one adapter for each: a small part with the same two operations, `check` and `ask`. Everything else, the settings, the time limit, taking the keys out and the files, exists once.

## Design

### DSGN-R — The command

This implements PRD-AL, PRD-AN and PRD-AR. The three stages of PRD-AL are carried out in this order:

1. **The call is read.** Read the settings and look at the form of every name (DSGN-S). Read the text. Look whether the output folder, or the nearest folder above it that exists, can be written, and whether the names are free.
2. **The seats are checked.** Look whether this is a sandbox without network (DSGN-Z). Refresh the list of models if it is too old (DSGN-X), and settle with it what stands after an `@`. Check all seats, each in a thread of its own (DSGN-T). Print the reason of each that failed. End here when none is left.
3. **The seats are asked.** Take the keys out of the text and print the places (DSGN-Y). Make the folder and `facts.json`, the file with the option of the system that fails when the file exists; this is what keeps a second call out of the folder. Ask the seats that passed, each in a thread of its own, write each answer when it arrives, and write `facts.json` again at the end.

Each answer is written under another name in the same folder and then linked to its own name, which fails when that name is taken. On a file system without links the answer is written straight to its name with the same option as `facts.json`, so that a paid answer is not lost. `facts.json` is replaced in one step. So a reader never sees half of a file.

An adapter offers these two operations. They are all that the command knows of a tool:

| Operation | Gets | Gives |
|---|---|---|
| `check` | The seat, the list of models | The reason why it cannot be used, or an empty text; the sentences for `limits` |
| `ask` | The seat, the text without keys, the time limit | The answer or the reason, the model that answered, the tokens read and written |

Both start their programs with one function of the adapter, `command`. It gives the arguments, the variables and the folder for a seat. Its argument `service` is the address of a test service. `ask` never sets it, and an address that is not on the machine itself is an error. Only `scripts/try_ask_tools.py` sets it (PRD-AO). With it, Claude Code gets `ANTHROPIC_BASE_URL`, Codex a provider of its own by `-c model_providers`, and OpenCode the `baseURL` of the provider in its settings text, each with an invented key. All three ways were tried.

`ww task run` keeps its own way of starting an agent. Nothing of it is shared (DSGN-Y).

### DSGN-S — Seats, teams and switches in the settings

This implements PRD-AM, PRD-AW and PRD-AX. Four keys are added to the settings file (core-cli [DSGN-K](../../core-cli/design/core-cli-design.md)):

| Key | Type | In a project's file | Default |
|---|---|---|---|
| `ask.seats` | Object: name to seat | No | The five seats of PRD-AM |
| `ask.teams` | Object: name to object of role to seat name or list | Yes | The three teams of PRD-AW |
| `ask.team` | Text | Yes | `claude` |
| `ask.off` | List of text | No | Empty |

The settings know text, numbers, switches and lists today. An object is a new type there: `ww config set` takes it as JSON, and its value is checked when it is written, so that a wrong seat is refused at once. It replaces the user's whole value: to change one of several seats, the others are given too, or the file is edited.

`ask.seats` and `ask.teams` differ from every other key in one point: the value is put together from all places, name by name, with the project before the user and the user before the default. For the other keys the first place that has a value wins as a whole. `ww config show` names the user's file as the source when it adds at least one name.

A value that cannot be used is dropped by the settings today, with a remark, and the next place counts. For the keys under `ask.` that would let a seat that comes with walter-worker step in for one the user has mistyped, against PRD-AP. The three commands therefore ask the settings for their remarks too, and do what the table in PRD-AM says for the key or the file that a remark is about. Remarks are sentences today. They get the key and the file as data beside the sentence; what `ww config show` prints stays the same. `llm.provider` is among the keys that `ww ask` looks at this way: today `"of"` in place of `"off"` falls back to `claude`, and the text would be sent. A team is looked at only when it is asked for, so a mistake in another one does no harm.

`ww team show` reads the same way and prints; it asks no tool.

### DSGN-T — The check

This implements PRD-AP. The order of the points stands in the PRD. The first four need no program. The rest is asked of the tool each time, because a login can end at any moment. The tool gets the same variables and the same folders for the check as for the call, so that both see the same:

| Point | Claude Code | Codex | OpenCode |
|---|---|---|---|
| Logged in | `claude auth status`: exit code 1 and `loggedIn: false` without a login (tried) | `codex login status`: "Not logged in" and exit code 1 (tried) | `opencode models <provider>`: "Provider not found" and exit code 1 without a login (tried) |
| The model exists | It stands in the list of models. Claude Code has no command that lists them (its help) | It stands in `codex debug models --bundled` (tried) | It stands in `opencode models <provider>` (tried) |
| Its levels | Those of the list of models that `claude --help` names under `--effort`: low, medium, high, xhigh and max (seen in its help) | From the same output, without `ultra` and `persistent`. At `persistent` Codex 0.180.0 sent the effort `disabled` and offered a tool that tells the time; at `ultra` it sent `xhigh` (both tried against a service on the machine) | The `variants` in `opencode models <provider> --verbose` (tried) |

- **Do Codex's settings still exist?** The whole call of DSGN-W is started once with an empty standard input. Codex reads its settings first. When all are known, it ends with "No prompt provided via stdin"; otherwise it names the setting or the feature that it does not know. Both end with code 1, and no request is made (tried). Any other end fails the seat.
- **Codex.** `--bundled` gives the list that is built into the program. Without it, a router in the user's `config.toml` replaces the list (tried), and the check would speak about another service.
- **Two sources.** The tables of PRD-AP say which one decides. The installed program is asked where it can answer, because it is what gets the text; the list of models only makes the message better.
- **An expired key.** On 2026-12-28 `opencode models opencode` listed `gpt-6.3-astra`, and the call itself was refused with "This API key has expired" (code 401). No tool has a command that asks its service about the login without a paid call, as far as was found. The seat fails while it is asked, with these words as the reason.
- **An outdated Codex.** A model that Codex does not know and that the list of models has under `openai` leads to the message "update Codex". It can be wrong for a model that OpenAI does not offer in Codex at all; nothing on the machine tells the two apart.
- **OpenCode without a login.** OpenCode says the same for an unknown provider and for one without a login. The list of models tells the two apart.
- **Why the level is checked here.** None of the tools refuses a wrong one. Claude Code warns and takes the default, so its warning on the error output makes the seat a failed one; OpenCode sends none, and Codex takes the nearest or sends the wrong word on (all tried).

The model that answered is compared after the call, as PRD-AP says. Claude Code names it. Codex names one only when its service passed the text to another model: its program holds the message "model rerouted:" for that, which was not seen in a trial. OpenCode names none. So a model that a service swaps without a word stays unnoticed with these two, and the facts then say "unknown".

### DSGN-U — The adapter of Claude Code

The call, with the text on standard input:

```
claude -p --safe-mode --setting-sources "" --tools "" --disable-slash-commands --no-session-persistence
  --model <model> --effort <level> --system-prompt <our sentence>
  --settings {"switchModelsOnFlag": false} --output-format stream-json --verbose
```

| Part | Why | Mark |
|---|---|---|
| `--tools ""` | No tool is offered | Tried |
| `CLAUDE_CODE_DISABLE_ATTACHMENTS=1` | With `--tools ""` alone, Claude Code itself reads a file that the text names as `@/path` and sends its content. This variable stops it ([its documentation](https://code.claude.com/docs/en/env-vars)) | Tried |
| An empty line before a text that begins with `/` | Otherwise `/usage` is carried out and nothing is sent | Tried |
| `--safe-mode` | Leaves out the user's instruction files, skills, plugins, hooks and MCP servers. Hooks and settings of an organization stay ([its documentation](https://code.claude.com/docs/en/debug-your-config)) | Tried for the instruction files and a hook; documented for the rest. A skill was not sent, but neither without the option |
| `--setting-sources ""` | Leaves out the user's settings. With `--safe-mode` alone two of them still count: `maxEffortLevel: low` made a seat with `--effort high` ask at `low`, and an `ANTHROPIC_BASE_URL` under `env` led the text to that address | Tried for both |
| `--output-format stream-json` | The answer comes with the name of the model that the service gives. The shorter format `json` names the one that was asked, also when another answered | Tried |
| `switchModelsOnFlag: false`, `CLAUDE_CODE_DISABLE_MODEL_ACCESS_FALLBACK=1` | Claude Code can pass a text to another model when its service flags it, or when the account has no access to the model ([its documentation](https://code.claude.com/docs/en/model-config.md)). A third way, `fallbackModel`, is a setting of the user's and is left out with them | Documented; that the options are accepted was tried |
| `--no-session-persistence` | No conversation is kept | Tried: no file under `projects` afterwards |
| All forms of PRD-AO of naming a file or a command | Sent as text, in one request | Tried |

The answer is complete when the last event says so without an error and the model stopped by itself, and not because it reached its longest answer. A level that Claude Code does not know is no error for it: it writes "Unknown --effort value" on the error output and uses its default (tried). The check keeps such a level away, and the adapter takes these words as a failure besides.

`claude_env` of `src/ww/memory/llm.py` is not used here. It takes out four variables, none of them when `llm.keep_claude_env` is on, and it leaves those that lead Claude Code to the Claude of another company's cloud, such as `CLAUDE_CODE_USE_BEDROCK`. The adapter passes on only what DSGN-Y lists, and `CLAUDE_CONFIG_DIR` and `CLAUDE_CODE_OAUTH_TOKEN` besides. With `llm.keep_claude_env` on, the seat fails the check (PRD-AP); that setting is the only sign.

It runs in the folder `~/.ww/model-calls`, as the summaries do, because the Live page knows by that folder that a run of Claude Code is no session of the user's (`_own_call` in `src/ww/dashboard/live.py`). cicidi/walter-worker#272 names an empty temporary folder. This one is empty too, and its path, which holds the user's login name, is allowed by PRD-AO. A name such as `@../` in the text leads from there to walter-worker's own files, but no file named in a text is read (tried).

Claude Code 2.1.349 does not know `claude-opus-5-6`: it writes "unrecognized_model" on the error output and sends the name and the level as they are (tried). The service accepts it: the model answered under this name (2026-12-28). With the real service the warning did not appear.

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
| All forms of PRD-AO of naming a file or a command, a first line with `/`, a skill in `~/.claude` and `~/.agents` | Sent as text, in one request; the skill's words are not in it | Tried |

Of the caller's variables it gets what DSGN-Y lists, `XDG_DATA_HOME`, `OPENCODE_AUTH_CONTENT`, and the ones that the list of models names as the login of the seat's own provider, such as `DEEPSEEK_API_KEY`. The key of another provider is not passed on. `OPENCODE_PERMISSION` of a calling session, which could allow tools again, stays out like every other. It runs in an empty temporary folder.

The empty settings folder has a price: a provider that the user defined in OpenCode's own settings file is not known here. The logins are in another folder and stay in use.

The event `step_finish` holds the tokens and why the model stopped; only `stop` is a complete answer. The tokens read are `input` and the two values under `cache` together, and the tokens written are `output` and `reasoning` together: for a text of 13,225 tokens `input` alone was 3 (seen with the real service, 2026-12-28). The events do not name the model.

### DSGN-W — The adapter of Codex

The call, with the text on standard input:

```
codex exec --ephemeral --skip-git-repo-check --ignore-user-config --ignore-rules --strict-config
  -s read-only --json -m <model> --effort <level> --web-search disabled
  --disable <feature>... -c <setting>... -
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

These features are switched off besides: `shell_tool`, `unified_exec`, `code_mode_host`, `multi_agent`, `sleep_tool`, `apps`, `plugins`, `image_generation`, `view_image`, `goals`, `hooks`, `skill_search`, `tool_suggest`, `browser_use`, `computer_use`, `in_app_browser`.

Tried with `gpt-6.3-astra` in 0.180.0, and before with `gpt-6-astra` and `gpt-5.5` in 0.154.0: the only tool left is `request_user_input`, which answers that it is unavailable. The stand-in asked for commands, files, a patch and a subagent under 17 names. Codex refused each as an "unsupported call". The refusal comes from Codex's list of tools, before any sandbox, so it does not rest on the fact that the sandbox of the machine of the trial cannot start a command. OpenAI accepts a request in this form (two real calls, 2026-12-28).

**Leaving out the user's text.** These settings are `false`: `include_environment_context`, `include_permissions_instructions`, `include_collaboration_mode_instructions`, `include_apps_instructions`, `skills.include_instructions`, `skills.bundled.enabled`. `project_doc_max_bytes` is 0. A text that holds `$name` of an installed skill still brings that skill's file, unless `skills.config` switches the file off by its path. The adapter lists every `SKILL.md` there that lies below the `skills` folder of Codex's settings, below `~/.agents/skills`, or below `/etc/codex/skills` ([its documentation](https://learn.chatgpt.com/docs/build-skills) names the last two). This was tried for the first folder.

**What cannot be left out.** Codex sends the file `AGENTS.md` of its settings folder. No setting against it was found, neither in the documentation nor in the trial. A settings folder of our own would avoid it, but the login is in that folder, and Codex writes a renewed login there: a copy could end the user's login. So the check looks for the file, and for `AGENTS.override.md`, and says it. It is the only exception of PRD-AO (ARD-AR, point 11).

**The right service.** `--ignore-user-config` leaves out `config.toml` with its router and its default model, and the login stays in use (documented; that a router is left out was tried). `OPENAI_BASE_URL` stands in the program; whether it leads Codex to another address is UNKNOWN. It does not matter: of the caller's variables Codex gets only what DSGN-Y lists, and `CODEX_HOME`. It runs in an empty temporary folder.

**No background server.** Codex 0.180.0 runs the sessions of its window in a server of its own, `codex app-server`. `codex exec` does not use it. With such a server running for the same settings folder, `exec` spoke to the service itself and started no server. So the variables of the adapter are the ones that count, the time limit ends the real work, and nothing is left when the process group is ended (all tried).

**A complete answer** ends with the event `turn.completed`. `turn.failed`, or an end without either, makes the seat a failed one, whatever text came before. An event `error` alone does not: Codex writes one for each time it opens the connection again ("Reconnecting... 1/5", tried), and may then answer.

**After an update of Codex.** `--strict-config` makes a setting that Codex no longer knows an error, and so is an unknown feature (tried). The check finds it without a text (DSGN-T), and the seat fails with Codex's own words. A new tool under a new name would not be noticed; Risks in the [design](walter-worker-swarm-design.md#risks-and-mitigations) has it.

### DSGN-X — The list of models

This implements PRD-AS, PRD-AT and PRD-AU. The list is fetched from <https://models.dev/api.json>, the source that OpenCode uses too. On 2026-12-28 it had 7.5 MB with 330 providers and was the same as OpenCode's own copy (tried). OpenCode's `models --refresh` is not used for it: it reports success without a network (tried).

The file `~/.ww/models.json` keeps the time of fetching and, for each model, these fields:

| Field | From models.dev |
|---|---|
| Provider, model, name, family | As they are |
| Price for tokens read and written | `cost.input`, `cost.output`, in dollars for a million tokens |
| Levels | The values of the entry with the type `effort` in `reasoning_options`. Its other types, `toggle` and `budget_tokens`, are no levels and are left out. For OpenCode the variants that the tool names count |
| Login | `env` of the provider: the names of the variables that hold its key |
| Release date | `release_date` |
| Going away | `status` is `deprecated` |
| Gone | Set by walter-worker: the model is no longer in the list, and a seat still uses it. The old row is then carried over at each refresh, so that its family stays known, until the model is back or no seat has it |

The file holds all providers, so a login that is made later finds its models there. What counts as a list stands in PRD-AT. The new and the gone models are found by comparing the old file with the new list, and are kept in the file with the time until the next comparison; which of them are shown is decided after that. The file is replaced in one step.

At the moment of a refresh, `opencode models --refresh` is run too when OpenCode is there and `llm.provider` allows it, so that OpenCode knows the new models. Its result does not matter for the list.

`ww models` asks the tools as the check does, but once for each tool, not for each model. OpenCode's models come from `opencode models --verbose`, which lists the providers with a login. The `openai` rows of the list hold models for pictures, speech and search too; the condition "has levels" of PRD-AS keeps them out.

The newest of a family leaves out special forms, as PRD-AU says. On the list of 2026-12-28 this names the right model for the 15 families of OpenAI, Anthropic, DeepSeek and Z.AI that were looked at. Leaving out every name that is another one with something after it would name `claude-opus-5` in place of `claude-opus-5-6`.

### DSGN-Y — Starting, stopping, keys, `llm.provider`

This implements PRD-AQ and the ends of a call in PRD-AN.

**Starting.** Every program is started without a shell and in a process group of its own. The variable `PWD` is set to its working folder. OpenCode takes its folder from `PWD` and not from the folder it is started in: with the caller's `PWD` it sent the path and the `AGENTS.md` of the caller's checkout (tried).

**Which program.** One function finds the program of a tool. It takes the first one of the name on the PATH, follows its links, and compares both paths with the places of PRD-AP. The projects come from the catalog. A worktree is found by its file `.git`: it names a folder under `.git/worktrees/` of the checkout it belongs to, and the file `gitdir` there names the worktree back. Both are read as text, because `git` started in a folder of a session's choice reads settings that the session may have written. `settings._in_catalog` starts `git` today and stays as it is.

A started program gets a PATH made of the folder its program was found in, before links are followed, and `/usr/local/bin`, `/usr/bin` and `/bin`. The first is needed because a tool installed with `npm` can be a script that looks for `node` beside it. With this PATH all three tools of the owner's machine start, and Claude Code and Codex find their login (tried, without a call to a model).

**Variables.** A program gets only these of the caller, and what its adapter adds: `HOME`, `USER`, `LOGNAME`, `SHELL`, `TERM`, `TMPDIR`, `LANG` and those that begin with `LC_`; `XDG_RUNTIME_DIR` and `DBUS_SESSION_BUS_ADDRESS`, through which a login can be kept; and for a network behind a proxy `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `NO_PROXY` in capital and small letters, `SSL_CERT_FILE`, `SSL_CERT_DIR` and `NODE_EXTRA_CA_CERTS`. A list of what must be taken out would never be complete. All three tools answered with the first two groups and the caller's `PATH` (tried); the third was not tried.

The text goes to standard input. No argument holds any part of it.

**Stopping.** `src/ww/ask_run.py` starts and ends every program of `ww ask` and `ww models`, those of the check too. `_wait` in `src/ww/tasks.py` does something like it for the one program of `ww task run`, but it reads the standard output only and knows no threads; it stays as it is. With several programs in threads, Ctrl-C, TERM and HUP, the signal of a closed terminal, reach only the command itself, so the command keeps the groups it has started and ends each of them. A program that has made a group or a session of its own is found by the list of processes: the command stops its own programs, reads which process started which, stops what it found, and looks again until nothing new is there; then it ends them all. Stopped first, none can start another one in between. Only one whose starter has already ended is not found. When `ww ask` is killed with the signal KILL it can end nothing; the started programs then run to their own end, and nobody reads the answers.

**Keys.** `src/ww/redact.py` gets a second function beside `redact`, with the same patterns and the three gentler rules of PRD-AQ. It gives the text back together with the line and the kind of each place. `redact` itself does not change. The new function was tried in a draft: it takes out all 43 secrets of `tests/python/test_redact.py`, leaves its 18 ordinary texts, and changes one place in the 93 documents under `docs/features`, where `redact` changes seven. It runs once on the text, before the first program is started, and again on everything that a tool says before it is cut, printed or written. Cut first, half a key could stay that no rule knows.

**`llm.provider`.** It is read before any tool is asked. With `off` the adapters of Codex and OpenCode are not called, not even for the check. When the user's settings file cannot be read, `ww models` calls no adapter at all. The owner confirmed it (ARD-AX).

### DSGN-Z — Called from each of the three tools

This implements PRD-AV. A calling session leaves variables behind for the commands it runs, such as `CLAUDECODE`, `CLAUDE_EFFORT` or `CODEX_THREAD_ID`. None of them is on the list of DSGN-Y, so none reaches a tool.

| Caller | What it does with a command | Mark |
|---|---|---|
| Claude Code | Runs it with the user's network. Its tool ends a command after two minutes by default and after ten at most, so a call of some minutes needs its background mode | Tried, also in the background, where an answer after three minutes arrived |
| Claude Code with its own sandbox | Can forbid writing outside the checkout and ask before a service is reached ([its documentation](https://code.claude.com/docs/en/sandboxing)). `ww ask` then hands over the words of the system or the tool | Documented |
| OpenCode | Asks for permission by its own settings, and runs it with the user's network. It ends a command after two minutes, unless the session names a longer limit for it; with one, a command of 15 minutes ran to its end | Tried with one real session of 1.19.5 |
| Codex | Runs it in a sandbox without network, unless the user allows it outside | See below |

**In the sandbox of Codex** the variable `CODEX_SANDBOX_NETWORK_DISABLED` is `1`. It is no sign by itself: a command that a rule allowed ran outside the sandbox and had the variable all the same, with a way to the network and the right to write anywhere (tried). So `ww ask` also asks the system for a way out: it connects a UDP socket to an address outside the machine, which sends no packet and fails when there is no way. Only when the variable is set and this fails does it end with the message of PRD-AV. Outside the sandbox the call succeeded (tried). That it fails inside is an inference from Codex's sandbox having no network; it was not seen, because the sandbox does not start on the machine of the trial.

A rule will let one form of `ww ask` out of the sandbox for good (DSGN-AB). It is built last. Without it, Codex asks the user at each call, and a run of Codex without a person cannot use `ww ask`.

On a Linux that does not let programs open a sandbox, every command inside Codex fails before `ww` starts, so no message of ours can appear there. A command that a rule allows runs there all the same (tried).

**The last trials with real services**, on 2026-12-28 with Claude Code 2.1.349, Codex 0.180.0 and OpenCode 1.19.5, each made once through `ww ask` itself: one call with a seat of each tool, one call from a session of Claude Code and one from a session of OpenCode. That is five requests and one session. All five were answered at the level `low`. By the prices of the list they cost about one US cent together, $0.0034 of it through the key of OpenAI; `glm-5.4` runs on a plan. The numbers of each call stand with TST-CR and TST-CS in the [test plan](../test-plan/walter-worker-swarm-test-plan-asking-models.md). A session of Codex was not tried, because a person has to allow its call. How long Codex lets a command run is therefore still UNKNOWN.

### DSGN-AA — Room for `model-team` and for the record of a call

`model-team` will be a part of walter-worker (ARD-AS, cicidi/walter-worker#279) and is not designed here. `ww team` is a group of commands from the start, with `show` as its only one, so that the others can be added. It needs three things of this part: reading a team, checking seats, and asking them. Each is a function in `src/ww/` that gives its result back as data and prints nothing; the commands only print what these functions return. So `model-team` calls them in the same program and need not start `ww ask` and read its files.

cicidi/walter-worker#277 will show the calls of a session on its card and keep their facts. How is in the [design part on the record](walter-worker-swarm-design-call-record.md). What it needs from here is kept possible:

- Each seat of a call has one place where it starts and one where it ends, with the time, the seat, and the result or the reason. A failed check has the same reason at hand.
- The caller is known from `CLAUDE_CODE_SESSION_ID` or `CODEX_THREAD_ID`. `ww ask` reads them itself; no tool gets them.
- The labels role, team and document will come as options of `ww ask`. The names `--role`, `--team` and `--about` stay free for them.
- `pid` in `facts.json`, the number of the command's own process, tells a call that runs from one that was killed.
- `facts.json` can get further fields. A reader must ignore those it does not know.

### DSGN-AB — The rule for Codex

This implements PRD-BC, where the rule itself stands. The file `walter-worker.rules` begins with two lines of comment, before the rule:

```
# Written by "ww setup" of walter-worker. "ww setup --remove" takes it out.
# It lets every session of Codex send files of your catalog's projects to your seats, without asking you.
```

The path in the rule is a link that stays when walter-worker is updated. It leads to a copy of the program under `~/.ww/tools/`, or, after `ww self-install --editable`, to a program that runs the files of a checkout; so there is no rule with such a build. `~/.ww/build.json` says in `editable` which one it is. The examples that Codex can hold in a rule (`match`, `not_match`) are left out: a wrong one stops Codex from starting, and setup checks the same before.

**The record.** When the user agrees, setup writes `codex-rule.json` into walter-worker's folder, with the full paths of the rule file, the folder for temporary files, the settings file, walter-worker's folder and Codex's settings folder, the program of each tool, and the version of Codex that proved the file. The allowed form finds the record from the place of its own running code and not from a variable. Without a record it refuses. `ww setup --remove`, `ww purge` and `ww self-install --editable` find the rule file through the record too, so a changed `CODEX_HOME` does not hide it.

**One function for the conditions** gives back the first one that is not met. Setup, the allowed form and `ww check` all use it. It compares paths with the same function as DSGN-Y.

**The input** is opened first, without waiting for a pipe. Then the opened file is looked at: its kind, its size, the number of its names, and its path with all links followed, which Linux gives under `/proc/self/fd` and macOS through `F_GETPATH`. The text is read from this open file, so a file that is exchanged in between changes nothing. The limit of 500,000 bytes is about five times the largest document under `docs` in this repository on 2026-12-28 (99,537 bytes); five seats are as many as come with walter-worker.

**The closed list of options.** A table in the code names each option of `ww ask` as allowed or refused with `--from-codex`. A test compares it with the options that the command has.

**What Codex 0.180.0 did**, in a settings folder of its own, with a service that asked for these commands and a program in place of `ww` that wrote down each start. The first group was tried with an earlier word in place of `--from-codex`, the second with a rule that held only a path. That the word itself changes nothing is an inference; IMPL-AN repeats all rows with the final rule.

| Command | Seen |
|---|---|
| The allowed form; with quotes around single words; from another working folder; twice, joined by `&&` | Ran, outside the sandbox, without a question |
| `<path> purge`; `<path> ask` with another option in place of the fixed word; the short name, with another `ww` first on the PATH; a link to `<path>` | Did not run outside the sandbox. Neither `ww` was started |
| The allowed form with `&& touch x`, `; <path> purge`, a second line, `&`, a pipe, `>`, `<<`, `$(...)`, `~/x`, `*.md`, `X=1` before it, `exec` before it, after `unset` or `export` | The whole line stayed in the sandbox. Nothing in it ran outside |
| The allowed form with a shell of the session's own named for it | The own shell was not used |
| The allowed form without the rule file | Stayed in the sandbox |
| A rule file with an unknown word, an unknown function or a wrong example | Codex did not start, and named the file |
| **Second group:** the form continued on the next line after `\`; twice, joined by `;` | Ran outside the sandbox, with the words put together |
| The form with `$HOME`, backquotes, `<(...)`, `{a,b}`, `<<<` or a comment; with `\|\| touch x`; in brackets; after `!`, `time` or `command`; inside `sh -c`, `bash -c` or `bash -lc`; the path with `???` in it, or with a letter more | The whole line stayed in the sandbox. Nothing in it ran outside |
| The form in a project that is marked as trusted, whose `.codex/config.toml` sets variables for commands | Ran outside the sandbox **with these variables**, among them `PYTHONPATH`, `LD_PRELOAD` and `WW_CONFIG` |
| The same in a project that is not marked as trusted | Ran outside the sandbox without them |
| Without a rule of ours, `touch x` in a trusted project whose own `.codex/rules/` allows it | Ran outside the sandbox. In a project that is not trusted it stayed inside |

So a variable reaches the allowed form only from a project that the user trusts, and such a project can already allow itself every command. That is why nothing is built against `PYTHONPATH`. Codex keeps the folder `.codex` of a project from being written by a session when it exists ([its documentation](https://learn.chatgpt.com/docs/agent-approvals-security)).

**Not tried:** variables that come from the user's shell through `direnv`, `mise` or the like; a command that is handed over as separate words without a shell; a session that was started in the home folder; and the window of Codex, because all of these were runs of `codex exec`. That the window treats a rule the same way is documented ([rules](https://learn.chatgpt.com/docs/agent-configuration/rules)). The page calls rules experimental. When an update of Codex can no longer read the file, Codex names it, and `ww setup --remove` takes it out.

**The step of `ww setup`** stands beside the others in `src/ww/setup_steps.py` ([install-and-uninstall DSGN-S](../../install-and-uninstall/design/install-and-uninstall-design-setup.md#dsgn-s)). It is a question about something of the user's, like the lines of `~/.tmux.conf`, and those are what `--yes` answers with no. That the plugin is on is read from `codex plugin list --json` (tried for on and off). The file is first written to a temporary folder and given to `codex execpolicy check --rules`, which gives `allow` for the one form and no decision for the others (tried). Then the record is written, and after it the rule is moved into place in one step.

**Purge.** `blockers` in `src/ww/purge.py` names `ww setup --remove` while the file is there, as it does for the block in the tmux configuration.

**What stays open** stands in PRD-BC. The check of the conditions cannot help against a session that can write to walter-worker's folder, because it could change the check itself. cicidi/walter-worker#277 will keep a record of every call.

## Out of Scope

See the [PRD part](../prd/walter-worker-swarm-prd-asking-models.md#out-of-scope).

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | DSGN-R to DSGN-AA (cicidi/walter-worker#272) |
| 0.1.1 | 2026-12-28 | DSGN-T: an expired key; DSGN-Y: `PWD`. Both seen in the first call to a real service |
| 0.1.2 | 2026-12-28 | DSGN-AA: what `model-team` needs (ARD-AS) |
| 0.2.0 | 2026-12-28 | Follows PRD 0.2.0: three stages, two sources of the check, when an answer is complete, no lasting rule for Codex; OpenCode's `AGENTS.md` in folders above, and how it counts tokens |
| 0.3.0 | 2026-12-28 | After the review by Fable and the first real calls: Codex 0.180.0; a short list of variables in place of names to take out; `--setting-sources ""`; the check proves Codex's settings without a text; `error` of Codex is no end; the way to a test service; gentler rules for keys; long calls |
| 0.4.0 | 2026-12-28 | DSGN-AB: the rule for Codex, tried with 0.180.0 (ARD-AX); DSGN-Z: Codex sets its variable outside the sandbox too, so a second sign is needed |
| 0.5.0 | 2026-12-28 | Follows PRD 0.5.0. DSGN-AB: the allowed form, the record, the conditions, more trials (forms of the line, variables of a trusted project); DSGN-Y: which program is started, and the PATH it gets |
| 0.5.1 | 2026-12-28 | Follows PRD 0.6.0: how a program with a session of its own is ended, and the folder for temporary files in the record |
| 0.5.2 | 2026-12-28 | DSGN-Y: `ww ask` ends its programs with a function of its own, and `_wait` stays as it is; DSGN-U: what Claude Code says of a level it does not know; DSGN-T: the level `persistent` |
| 0.6.0 | 2026-12-28 | DSGN-Z: the calls from real sessions; the last trials with real services |
| 0.6.3 | 2026-12-28 | DSGN-AA: a link to the design part on the record |
