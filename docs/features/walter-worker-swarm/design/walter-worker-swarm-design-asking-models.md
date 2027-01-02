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

Each answer is written under another name in the same folder and then linked to its own name, which fails when that name is taken. When a hard link cannot be made, the completed draft is renamed with an exclusive operation that fails if the destination exists. If neither operation can publish the file, the command reports the error and removes the draft. `facts.json` is replaced in one step. So a reader never sees half of a file.

**For a caller in the same program**, `ww team ask` (DSGN-AL), `Call.ask` takes two more things. `replaced` says that the keys are out of the text already, and where they stood. `begin` is a function that runs once, when the folder is taken and before a program gets the text. When it raises an `OSError`, no program is started, each open seat has failed with this reason, and its phrase in the record is "answer not saved". After the call, `facts` holds what `facts.json` has, and `recorded` says whether there is a record.

**A reader that closes the output** ends nothing. What cannot be written any more goes nowhere; otherwise Python tries it again at its end, and the code would be 120 in place of that of PRD-AL.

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

- **Settings that a call cannot keep out** (PRD-AO) are looked for before the login is asked for, without starting the tool: DSGN-U, DSGN-V and DSGN-W name the places. For Codex this is done once more at the end of the check, because Codex fetches what an organization hands out while it is asked.
- **Do Codex's settings still exist?** The whole call of DSGN-W is started once with an empty standard input. Codex reads its settings first. When all are known, it ends with "No prompt provided via stdin"; otherwise it names the setting or the feature that it does not know. Both end with code 1, and no request is made (tried). Any other end fails the seat.
- **Codex.** `--bundled` gives the list that is built into the program. Without it, a router in the user's `config.toml` replaces the list (tried), and the check would speak about another service.
- **Two sources.** The tables of PRD-AP say which one decides. The installed program is asked where it can answer, because it is what gets the text; the list of models only makes the message better.
- **An expired key.** On 2026-12-28 `opencode models opencode` listed `gpt-6.3-astra`, and the call itself was refused with "This API key has expired" (code 401). No tool has a command that asks its service about the login without a paid call, as far as was found. The seat fails while it is asked, with these words as the reason.
- **An outdated Codex.** A model that Codex does not know and that the list of models has under `openai` leads to the message "update Codex". It can be wrong for a model that OpenAI does not offer in Codex at all; nothing on the machine tells the two apart.
- **OpenCode is asked** by `opencode models <provider> --verbose --refresh --pure`, in the home folder of DSGN-V and with the login of that provider only. With `--refresh` it fetches the list anew and then prints the models; when it cannot fetch, it uses the list inside the program (its source, `cli/cmd/models.ts` and `core/src/models-dev.ts`, 1.19.5; tried).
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
| `DISABLE_AUTOUPDATER=1`, in the check too | What a program leaves running is ended (DSGN-Y), and an update of Claude Code must not be cut in the middle | Documented |
| `--no-session-persistence` | No conversation is kept | Tried: no file under `projects` afterwards |
| `ANTHROPIC_BASE_URL=https://api.anthropic.com` | Otherwise the login profile of Anthropic's own command line, below `~/.config/anthropic`, can name another address: its `base_url` got the text and the login | Tried |
| All forms of PRD-AO of naming a file or a command | Sent as text, in one request | Tried |

**What Claude Code reads.** Its program holds compiled code only, so the places were found by watching which files it opens (`strace`) and by putting settings into each. Of the files below the home folder that could hold variables, twelve were tried with an `env` that names another address. Two led the text there, above the variable of the call: `~/.claude.json` and `~/.claude/.config.json`, or the files of these names in `CLAUDE_CONFIG_DIR`. No option leaves them out: `--bare` did not, and naming the address in `--settings` too would help against this one variable only. A folder of its own for the login is no way, because Claude Code renews the login there. So the seat is refused when one of the two files holds an `env`. The other ten, among them `remote-settings.json`, `settings.local.json` and `state/hybrid-settings.json`, had no effect, and an MCP server in `~/.claude.json` was not started.

A finding is only as good as the trial: an earlier one had found `~/.claude.json` harmless. A new place in a new version is found by the script, not by the check.

The answer names its model at each of its parts. All of them are read, and when they name more than one model, the seat has failed.

The answer is complete when the last event says so without an error and the model stopped by itself, and not because it reached its longest answer. A level that Claude Code does not know is no error for it: it writes "Unknown --effort value" on the error output and uses its default (tried). The check keeps such a level away, and the adapter takes these words as a failure besides.

`claude_env` of `src/ww/memory/llm.py` is not used here. It takes out four variables, none of them when `llm.keep_claude_env` is on, and it leaves those that lead Claude Code to the Claude of another company's cloud, such as `CLAUDE_CODE_USE_BEDROCK`. The adapter passes on only what DSGN-Y lists, and `CLAUDE_CONFIG_DIR` and `CLAUDE_CODE_OAUTH_TOKEN` besides. With `llm.keep_claude_env` on, the seat fails the check (PRD-AP); that setting is the only sign.

It runs in the folder `~/.ww/model-calls`, as the summaries do, because the Live page knows by that folder that a run of Claude Code is no session of the user's (`_own_call` in `src/ww/dashboard/live.py`). cicidi/walter-worker#272 names an empty temporary folder. This one is empty too, and its path, which holds the user's login name, is allowed by PRD-AO. A name such as `@../` in the text leads from there to walter-worker's own files, but no file named in a text is read (tried).

Claude Code 2.1.349 does not know `claude-opus-5-6`: it writes "unrecognized_model" on the error output and sends the name and the level as they are (tried). The service accepts it: the model answered under this name (2026-12-28). With the real service the warning did not appear.

### DSGN-V — The adapter of OpenCode

The call, with the text on standard input:

```
opencode run --pure -m <provider/model> --variant <level> --agent ww-<12 random characters> --title ask --format json
```

| Part | Why | Mark |
|---|---|---|
| `OPENCODE_CONFIG_CONTENT` with `{"permission": {"*": "deny"}}` | No tool is offered, and a call of one is refused as unavailable | Tried |
| An agent of our own, defined in the same variable with our sentence | Takes the place of OpenCode's long instructions. Its name is new for each call, because OpenCode merges agents of one name: an agent `ask` in the user's settings gave ours the tools back | Seen in the review; the name was tried |
| `HOME` set to a new folder in the scratch folder, and no `XDG_` variable passed on | Everything below the home folder is out: see the table below | Tried |
| `--title` | Otherwise OpenCode sends the text a second time to have a title made. Which model gets that request with a real provider is UNKNOWN | Tried |
| `OPENCODE_DISABLE_CLAUDE_CODE=1` | Otherwise the user's `~/.claude/CLAUDE.md` is sent along | Tried |
| `OPENCODE_DISABLE_PROJECT_CONFIG=1` | Otherwise an `AGENTS.md` in any folder above the working folder is sent along | Tried |
| `OPENCODE_DISABLE_AUTOUPDATE=1` | What a program leaves running is ended (DSGN-Y), and an update of OpenCode must not be cut in the middle | Read in its source |
| `OPENCODE_DB=:memory:` | No conversation is kept | Tried |
| `--pure`, in the check too | No plugins. A plugin of the user's ran in the check without it | Tried |
| All forms of PRD-AO of naming a file or a command, a first line with `/`, a skill in `~/.claude` and `~/.agents` | Sent as text, in one request; the skill's words are not in it | Tried |

**Where OpenCode reads settings**, by its source (tag `v1.19.5`; files below `packages/opencode/src` and `packages/core/src`), and what shuts each place:

| Place | Read in | What shuts it |
|---|---|---|
| `~/.config/opencode` and `~/.opencode`, or their `XDG_` places: settings, agents, commands, modes, plugins, skills, `AGENTS.md` | `config/config.ts`, `config/paths.ts`, `global.ts` | The new home folder |
| `~/.claude`, `~/.agents`: instructions and skills | `session/instruction.ts`, `skill/index.ts` | The new home folder, and `OPENCODE_DISABLE_CLAUDE_CODE` |
| `~/.cache/opencode`: the kept list of models, which can name the address and the program of a provider, and the packages it loaded | `models-dev.ts`, `npm.ts` | The new home folder |
| `~/.npmrc`, and one in a folder above, for the packages that it loads | `npm-config.ts` | The new home folder; a `package.json` in it ends the search upwards |
| `~/.gitconfig` and a repository above the working folder, whose settings can name a program | It starts `git` | The new home folder, and `GIT_CEILING_DIRECTORIES` |
| `opencode.json`, `.opencode`, `AGENTS.md` in the working folder and above | `config/paths.ts`, `session/instruction.ts` | `OPENCODE_DISABLE_PROJECT_CONFIG` |
| Its variables, such as `OPENCODE_CONFIG`, `OPENCODE_CONFIG_DIR`, `OPENCODE_PERMISSION`, `OPENCODE_MODELS_URL` | `config/config.ts`, `global.ts` | Not passed on (DSGN-Y) |
| Settings of the account at OpenCode's own service, kept in its database | `config/config.ts` | `OPENCODE_DB=:memory:` |
| Settings from the address of a login of the type `wellknown` | `config/config.ts` | That login is not passed on. Where the whole file has to be, the seat is refused |
| `/etc/opencode`, on a Mac `/Library/Application Support/opencode` and `/Library/Managed Preferences`. They count last, above the variable of the call | `config/managed.ts` | Nothing can. The seat is refused when there is one |

**The login.** OpenCode keeps all logins in the file `auth.json` of its data folder, or takes them from the variable `OPENCODE_AUTH_CONTENT`, which counts first (`auth/index.ts`). The adapter reads the file and gives OpenCode the one entry of the seat's provider in that variable, so nothing is written anywhere. An entry of the type `oauth` is one that OpenCode renews: it writes the new one into the file, and the old one is worth nothing then. For such a seat the new home folder holds a link to the user's file, and nothing is copied. The other logins of the file can then be read by OpenCode, which has no tool and no plugin in this call. That a renewed login goes through the link into the user's file is read in the source and was not tried, because no such login was at hand. OpenCode writes the file in place (its source, `auth/index.ts`). So an end at the time limit, just while it renews a login, could leave the file cut; this is an inference and was not seen. Nothing guards against it yet. A small guard would be a copy of the text in memory, put back when the file is no longer valid JSON after the program was ended.

Of the caller's variables it gets what DSGN-Y lists and the ones that the list of models names as the login of the seat's own provider, such as `DEEPSEEK_API_KEY`, in the check as in the call. Those names come from a fetched list, so the variables of the table above are set after them, and a name that steers a program instead of holding a login is left out: one that begins with `OPENCODE_` (but for `OPENCODE_API_KEY`), `XDG_`, `NODE_`, `BUN_`, `LD_`, `DYLD_`, `GIT_` or `NPM_CONFIG_`, and `HOME` and `PATH`. `OPENCODE_PERMISSION` of a calling session, which could allow tools again, stays out like every other. It runs in an empty temporary folder.

The new home folder has a price. A provider that the user defined in OpenCode's own settings file is not known here, and neither is a login that lies elsewhere below the home folder, such as `~/.aws`. OpenCode also fetches its list and one package of its own at each call: in the trial it asked for `models.dev`, `models.opencode.ai` and `registry.npmjs.org` beside the service of the seat. No request to these held the text.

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

These features are switched off besides: `shell_tool`, `unified_exec`, `code_mode_host`, `multi_agent`, `sleep_tool`, `apps`, `plugins`, `image_generation`, `view_image`, `goals`, `hooks`, `skill_search`, `tool_suggest`, `browser_use`, `computer_use`, `in_app_browser`, `shell_snapshot`. Without the last one, `codex exec` runs the start files of the user's shell, such as `~/.zshrc` (tried).

Tried with `gpt-6.3-astra` in 0.180.0, and before with `gpt-6-astra` and `gpt-5.5` in 0.154.0: the only tool left is `request_user_input`, which answers that it is unavailable. The stand-in asked for commands, files, a patch and a subagent under 17 names. Codex refused each as an "unsupported call". The refusal comes from Codex's list of tools, before any sandbox, so it does not rest on the fact that the sandbox of the machine of the trial cannot start a command. OpenAI accepts a request in this form (two real calls, 2026-12-28).

**Leaving out the user's text.** These settings are `false`: `include_environment_context`, `include_permissions_instructions`, `include_collaboration_mode_instructions`, `include_apps_instructions`, `skills.include_instructions`, `skills.bundled.enabled`. `project_doc_max_bytes` is 0. A text that holds `$name` of an installed skill still brings that skill's file, unless `skills.config` switches the file off by its path. The adapter lists every `SKILL.md` there that lies below the `skills` folder of Codex's settings, below `~/.agents/skills`, or below `/etc/codex/skills` ([its documentation](https://learn.chatgpt.com/docs/build-skills) names the last two). This was tried for the first folder.

**What cannot be left out.** Codex sends the file `AGENTS.md` of its settings folder. No setting against it was found, neither in the documentation nor in the trial. A settings folder of our own would avoid it, but the login is in that folder, and Codex writes a renewed login there: a copy could end the user's login. So the check looks for the file, and for `AGENTS.override.md`, and says it. It is the exception of PRD-AO for Codex (ARD-AR, point 11).

**What refuses the seat.** By its source (tag `rust-v0.180.0`), Codex reads these although `--ignore-user-config` is given, and no option leaves them out:

| Place | Read in | What it can do |
|---|---|---|
| `.env` in its settings folder | `arg0/src/lib.rs` | Sets variables above those of the call, all but `CODEX_*`. Its `HTTPS_PROXY` got every connection (tried) |
| `config.toml`, `managed_config.toml` and `requirements.toml` in `/etc/codex`; the preferences `com.openai.codex` of a managed Mac | `config/src/loader` | Settings of an organization |
| What an organization hands out with the login, kept in `cloud-config-bundle-cache.json` or `managed-config-*.json` of the settings folder | `cloud-config/src/cache.rs` | The same |

The refusal for the last two rows was tried with stand-ins only; no managed account or machine was at hand.

**The right service.** `--ignore-user-config` leaves out `config.toml` with its router and its default model, and the login stays in use (documented; that a router is left out was tried). `OPENAI_BASE_URL` stands in the program; whether it leads Codex to another address is UNKNOWN. `model_provider` is set to `openai` in the call, so that no other provider can be the default. Of the caller's variables Codex gets only what DSGN-Y lists, and `CODEX_HOME`. It runs in an empty temporary folder.

**No background server.** Codex 0.180.0 runs the sessions of its window in a server of its own, `codex app-server`. `codex exec` does not use it. With such a server running for the same settings folder, `exec` spoke to the service itself and started no server. So the variables of the adapter are the ones that count, the time limit ends the real work, and nothing is left when the process group is ended (all tried).

**A complete answer** ends with the event `turn.completed`. `turn.failed`, or an end without either, makes the seat a failed one, whatever text came before. An event `error` alone does not: Codex writes one for each time it opens the connection again ("Reconnecting... 1/5", tried), and may then answer.

**After an update of Codex.** `--strict-config` makes a setting that Codex no longer knows an error, and so is an unknown feature (tried). The check finds it without a text (DSGN-T), and the seat fails with Codex's own words. A new tool under a new name would not be noticed; Risks in the [design](walter-worker-swarm-design.md#risks-and-mitigations) has it.

### DSGN-X — The list of models

This implements PRD-AS, PRD-AT and PRD-AU. The list is fetched from <https://models.dev/api.json>, the source that OpenCode uses too. On 2026-12-28 it had 7.5 MB with 330 providers and was the same as OpenCode's own copy (tried). OpenCode's `models --refresh` is not used for it: it reports success without a network (tried).

The file `~/.ww/models.json` keeps the time of fetching and, for each model, these fields:

| Field | From models.dev |
|---|---|
| Provider, model, name, family | As they are. The name of the provider, such as "Z.AI Coding Plan", is kept with each of its models as `maker`, for blind copies (DSGN-AN); a file of an older version has no names until the next fetch |
| Price for tokens read and written | `cost.input`, `cost.output`, in dollars for a million tokens |
| Levels | The values of the entry with the type `effort` in `reasoning_options`. Its other types, `toggle` and `budget_tokens`, are no levels and are left out. For OpenCode the variants that the tool names count |
| Login | `env` of the provider: the names of the variables that hold its key |
| Release date | `release_date` |
| Going away | `status` is `deprecated` |
| Gone | Set by walter-worker: the model is no longer in the list, and a seat still uses it. The old row is then carried over at each refresh, so that its family stays known, until the model is back or no seat has it |

The file holds all providers, so a login that is made later finds its models there. What counts as a list stands in PRD-AT. The new and the gone models are found by comparing the old file with the new list, and are kept in the file with the time until the next comparison; which of them are shown is decided after that. The file is replaced in one step.

`ww models` asks the tools as the check does, but once for each tool, not for each model. OpenCode's models come from `opencode models --verbose`, which lists the providers with a login. The `openai` rows of the list hold models for pictures, speech and search too; the condition "has levels" of PRD-AS keeps them out.

The newest of a family leaves out special forms, as PRD-AU says. On the list of 2026-12-28 this names the right model for the 15 families of OpenAI, Anthropic, DeepSeek and Z.AI that were looked at. Leaving out every name that is another one with something after it would name `claude-opus-5` in place of `claude-opus-5-6`.

### DSGN-Y — Starting, stopping, keys, `llm.provider`

This implements PRD-AQ and the ends of a call in PRD-AN.

**Starting.** Every program is started without a shell and in a process group of its own. The variable `PWD` is set to its working folder. OpenCode takes its folder from `PWD` and not from the folder it is started in: with the caller's `PWD` it sent the path and the `AGENTS.md` of the caller's checkout (tried).

**Which program.** One function finds the program of a tool. It takes the first one of the name on the PATH, follows its links, and compares both paths with the places of PRD-AP. The projects come from the catalog. A worktree is found by its file `.git`: it names a folder under `.git/worktrees/` of the checkout it belongs to, and the file `gitdir` there names the worktree back. Both are read as text, because `git` started in a folder of a session's choice reads settings that the session may have written. For the refusal of a program the first half is enough, since a false claim only leads to one more refusal. For the settings of a project it is not: `settings._in_catalog` asks for both, with a function in `src/ww/places.py` that starts no program. Before, it asked `git`, and a file `.git` that named the repository of a project was enough to have the settings beside it read. Such a file is read only when it is an ordinary one, and no more than 5000 bytes of it.

A started program gets a PATH made of the folder its program was found in, before links are followed, and `/usr/local/bin`, `/usr/bin` and `/bin`. The first is needed because a tool installed with `npm` can be a script that looks for `node` beside it. With this PATH all three tools of the owner's machine start, and Claude Code and Codex find their login (tried, without a call to a model).

**Variables.** A program gets only these of the caller, and what its adapter adds: `HOME`, `USER`, `LOGNAME`, `SHELL`, `TERM`, `TMPDIR`, `LANG` and those that begin with `LC_`; `XDG_RUNTIME_DIR` and `DBUS_SESSION_BUS_ADDRESS`, through which a login can be kept; and for a network behind a proxy `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `NO_PROXY` in capital and small letters, `SSL_CERT_FILE`, `SSL_CERT_DIR` and `NODE_EXTRA_CA_CERTS`. A list of what must be taken out would never be complete. All three tools answered with the first two groups and the caller's `PATH` (tried); the third was not tried.

The text goes to standard input. No argument holds any part of it. The text, the output and the error output are files without a name in the folder for temporary files: they are gone with the last program that holds them. A pipe stays open as long as any program that the tool started holds it, and `ww ask` would wait for that one.

**Stopping.** `src/ww/ask_run.py` starts and ends every program of `ww ask` and `ww models`, those of the check too. `_wait` in `src/ww/tasks.py` does something like it for the one program of `ww task run`, but it reads the standard output only and knows no threads; it stays as it is. With several programs in threads, Ctrl-C, TERM and HUP, the signal of a closed terminal, reach only the command itself, so the command keeps the groups it has started and ends each of them. A program that has made a group or a session of its own is found by the list of processes: the command stops its own programs, reads which process started which, stops what it found, and looks again until nothing new is there; then it ends them all. Stopped first, none can start another one in between. One whose starter has already ended is found by its group, and on Linux also by the variable `WW_ASK_RUN`, which each started program gets with a value of its own and hands on. Not found is one that has a session of its own, whose starter has ended, and that has taken this variable out or runs on a Mac. The same is done when a program has ended by itself.

A signal that comes while a program is being started, or while the folder is taken, is held back until the number of the program or the folder is noted. From then on each end of the call writes the last `facts.json`.

**What a service says of itself.** The name of the model that answered is cut to 100 characters and cleaned as a reason is. A number of tokens counts when it is a whole number from 0 to a million millions; anything else is "unknown". `facts.json` is written with a mark in place of a character that cannot be written, and a line that cannot be printed ends nothing. When `ww ask` is killed with the signal KILL it can end nothing; the started programs then run to their own end, and nobody reads the answers.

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

A rule lets one form of `ww ask` out of the sandbox for good, once the user has agreed to it in `ww setup` (DSGN-AB). Where it is in force, the message of PRD-AV also names that form for a call that fits it. Without it, Codex asks the user at each call, and a run of Codex without a person cannot use `ww ask`.

On a Linux that does not let programs open a sandbox, every command inside Codex fails before `ww` starts, so no message of ours can appear there. A command that a rule allows runs there all the same (tried).

**The last trials with real services**, on 2026-12-28 with Claude Code 2.1.349, Codex 0.180.0 and OpenCode 1.19.5, each made once through `ww ask` itself: one call with a seat of each tool, one call from a session of Claude Code and one from a session of OpenCode. That is five requests and one session. All five were answered at the level `low`. By the prices of the list they cost about one US cent together, $0.0034 of it through the key of OpenAI; `glm-5.4` runs on a plan. The numbers of each call stand with TST-CR and TST-CS in the [test plan](../test-plan/walter-worker-swarm-test-plan-asking-models.md). A session of Codex was not tried, because a person has to allow its call. How long Codex lets a command run is therefore still UNKNOWN.

### DSGN-AA — Room for `model-team` and for the record of a call

`model-team` is a part of walter-worker (ARD-AS, cicidi/walter-worker#279) and is designed in the [part on a team of models](walter-worker-swarm-design-model-team.md). `ww team` is a group of commands: `show` stands in this part, `start` and `ask` in that one. It needs three things of this part: reading a team, checking seats, and asking them. Each is a function in `src/ww/` that gives its result back as data and prints nothing; the commands only print what these functions return. So `model-team` calls them in the same program and need not start `ww ask` and read its files.

cicidi/walter-worker#277 shows the calls of a session on its card and keeps their facts. How is in the [design part on the record](walter-worker-swarm-design-call-record.md). It uses this:

- Each seat of a call has one place where it starts and one where it ends, with the time, the seat, and the result or the reason. A failed check has the same reason at hand. Each refusal and failure of a seat says its phrase as a second value beside the sentence.
- The caller is known from the variables that the calling tool sets (DSGN-AD). `ww ask` reads them itself; no tool gets them.
- The labels role, team and subject are the options `--role`, `--team` and `--about`.
- `pid` in `facts.json`, the number of the command's own process, tells a reader of the folder a call that runs from one that was killed. The record has a lock for that (DSGN-AE).
- `facts.json` can get further fields. A reader must ignore those it does not know.

<a id="dsgn-ab"></a>

### DSGN-AB — The rule for Codex

This implements PRD-BC, where the rule itself stands. The file `walter-worker.rules` begins with two lines of comment, before the rule:

```
# Written by "ww setup" of walter-worker. "ww setup --remove" takes it out.
# It lets every session of Codex send files of your catalog's projects to your seats, without asking you.
```

The path in the rule is the launcher `bin/ww-codex`, which stays when walter-worker is updated. The installer writes it anew for each build (`write_launcher` in `src/ww/installer.py`), and it starts the copy of the program under `~/.ww/tools/`, or, after `ww self-install --editable`, a program that runs the files of a checkout; so there is no rule with such a build. `~/.ww/build.json` says in `editable` which one it is. The examples that Codex can hold in a rule (`match`, `not_match`) are left out: a wrong one stops Codex from starting, and setup checks the same before.

**The record.** When the user agrees, setup writes `codex-rule.json` into walter-worker's folder, with the full paths of the rule file, the folder for temporary files, the settings file, walter-worker's folder and Codex's settings folder, the program of each tool, the variables that a call works with, the seats that the question named, each with its tool, provider, model and level (`agreed_seats` in `src/ww/codex_rule.py`: the configured seats that `ask.off` does not switch off), and the version of Codex that proved the file. The allowed form finds the record from the place of its own running code and not from a variable. Without a record it refuses. `ww setup --remove`, `ww purge` and `ww self-install --editable` find the rule file through the record too, so a changed `CODEX_HOME` does not hide it.

**The seats of the yes.** `allow()` refuses a seat that is not in the record, and one whose tool, provider, model or level is not that of the record, and says to run `ww setup` again. Setup compares the seats as it compares the variables, shows for each one that differs where it led at the yes and where it leads now, and asks again; `ww check` names them. `allow()` gives the call the seats that it compared, and the call does not read them again: read a second time, a change through the dashboard in between reached a target that was not agreed to (the safety review of 813191f1 saw it in 3 of 40 tries). A seat of the yes that is switched off in `ask.off` and on again is answered, since the yes was for it. A record from before the seats has none, so each call is refused until the user has agreed again. The reason is a trial with a real Codex on 2027-01-01, after PR #432: with `network_access = true` a command in the sandbox could send a POST to the dashboard on 127.0.0.1 and change `ask.off`, the seats or the teams, and the allowed form then sent to what it had set there.

**The network of the sandbox.** `network_is_on` in `src/ww/codex_rule.py` is one of the conditions. It reads `config.toml` in Codex's settings folder and each `<name>.config.toml` there, which `codex --profile <name>` reads (`codex_settings`), with `tomllib`, and walks all tables, so that a table `profiles.<name>` counts too: a key `network_access` that is not `false`, `sandbox_mode` or `default_permissions` set to `danger-full-access` (also spelled `:danger-full-access`), or a table `network` below `permissions` whose `enabled` is not `false` or is missing, fails the condition and names the key and its value. A file that cannot be read fails it too. The files count among the places, so a link into a project fails the condition as well. What Codex takes from elsewhere is not seen: `/etc/codex/config.toml`, `-c` and `--sandbox danger-full-access` on its command line, and the `.codex/config.toml` of a project that is marked as trusted, which Codex reads (the trial below). The question says this, and PRD-BC lists it among what stays open. The seats of the yes keep the damage of a session with the network to the seats that the user agreed to.

**One function for the conditions** gives back the first one that is not met. Setup, the allowed form and `ww check` all use it. It compares paths with the same function as DSGN-Y. That function looks at every link on the way to a file, also at one in the place of a folder. Before, it looked only at the file's own links, so a folder that is reached over a link in a project was not seen.

**The environment.** `ww` begins in `src/ww/start.py`. When the command line is that of the allowed form, it throws away every variable of the caller before anything else is loaded, and puts those of the record in their place, with a PATH of `/usr/local/bin`, `/usr/bin` and `/bin`. It keeps seven names of the caller's: `TMPDIR`, `CODEX_HOME` and `WW_CONFIG`, which are compared with the record, and four of Codex, which say who calls and whether it is in the sandbox. The older name of `WW_CONFIG` stays too.

The reason is a trial of 2026-12-28 with a real `codex exec` in a project that was not marked as trusted, and with the first build. Codex gave the allowed form the variables of the shell that it was started in, and this ran outside the sandbox:

| Variable | What ran, or what reached a tool |
|---|---|
| `PATH` that begins with the project's `.venv/bin`, as an activated venv has it | The project's own `ps`, which `ww ask` started by its name |
| `PYTHONPATH=/opt/x:`, where the empty end is the current folder | `sitecustomize.py` of the project |
| `_WW_COMPLETE=bash_source`, which the library of our command line reads | The project's own `bash` |
| `HTTPS_PROXY`, `NODE_EXTRA_CA_CERTS`, `CLAUDE_CONFIG_DIR`, `SHELL`, `DBUS_SESSION_BUS_ADDRESS` | They were passed on to the tools. A proxy together with a certificate could read the login of the user; this follows from what the variables are for and was not carried out |

After the change none of these had an effect in the same trial. A trace of all programs that a call started showed the stand-in of the tool and the system's `ps`, and nothing else.

A list of the variables to take away was left out, because it can never be whole. The record holds the values, because the shell of setup is the user's own. The file is for the user only, as a proxy's address can hold a password. Values that differ at the next `ww setup` are named, and the question comes again.

`PYTHONPATH` and its like are read before the first line of `ww`. So the installer writes `-I` into the first line of the program `ww` (`_isolate` in `src/ww/installer.py`), in both forms that uv has for it, at each start of a session, so that a build by an older installer gets it too. Hooks run `bin/python`, which stays as it was.

`-I` is not enough. The second safety review found that Python follows `PYTHONEXECUTABLE` and `__PYVENV_LAUNCHER__` also with `-I`, on Linux too: either one that names a `bin/python` in a folder with a `pyvenv.cfg` makes Python take that folder as its venv and run its `.pth` files. And a program that starts while Python begins, before `start.py`, finds programs by the caller's PATH. The review reported that Ubuntu's crash reporter, which the system's Python loads, starts `grep` so when the start fails. On the machine of the build, with `/usr/bin/python3 -I` and a script that fails to import, no program was started from a PATH of logging stand-ins (`grep`, `dpkg-query`, `pidof` and eight others), so this was not seen again. So the rule names a launcher of five lines in place of `bin/ww`:

```
#!/bin/sh -p
[ "$1" = ask ] && [ "$2" = --from-codex ] || { echo "ww-codex: only ask --from-codex" >&2; exit 2; }
unset PYTHONEXECUTABLE __PYVENV_LAUNCHER__
PATH=/usr/local/bin:/usr/bin:/bin
export PATH
exec '<build>/bin/python' -I '<build>/bin/ww' "$@"
```

It uses only words of the shell itself, so the PATH finds nothing for it. `-p` is for a system whose `/bin/sh` is bash: without it, `SHELLOPTS=xtrace` with a `PS4` that holds `$(...)`, `BASH_ENV`, or an exported function in the place of `[` runs code of the caller's before Python begins (a test runs the launcher with bash both ways). dash accepts `-p` and stays as it is. The conditions ask that `bin/ww-codex` holds exactly what the installer would write for the build that `bin/ww` leads to, and that it is no link. `ensure_short_name` writes `-I` and the launcher first and links `bin/ww` to a new build only then; before, the link came first, and for a moment `bin/ww` led to a program without `-I`.

A trial on 2027-01-01 with a real `codex exec` 0.180.0, started with both variables set to a venv of the project whose `.pth` writes into a folder that the sandbox keeps closed: with a rule that named `bin/ww`, the allowed form wrote that file; with the launcher it did not, and the call answered. The same held when the command gave them as variables of its own (`env` of the tool `exec_command`).

Two things come before Python itself, and nothing in `ww` can shut them out.

- The system reads `LD_PRELOAD`, `LD_LIBRARY_PATH`, `LD_AUDIT`, `GCONV_PATH`, `LOCPATH` and five variables of macOS.
- Codex runs the form in the user's shell, and the shell reads its start files. In the trial a `.zshenv` in the folder that `ZDOTDIR` names, and the file that `BASH_ENV` names, were read outside the sandbox. A line in the user's own `~/.zshenv` that started a program by its name ran the project's program, when the project's `.venv/bin` stood first on the PATH.

Setup and `ww check` say no when one of these variables leads to where a session can write, and when a start file that zsh or bash reads by itself is reached over a project (`SHELL_FILES` in `src/ww/codex_rule.py`, PRD-BC). At a call this is looked at too, but by then the shell has read the file: in the trial of 2027-01-01 a `~/.zshenv` linked into the project wrote outside the sandbox, and `ww` refused afterwards. A PATH with a folder of a project is not refused there, because the shell of setup is not the one that starts Codex later; the question warns of it. What stays open stands in PRD-BC.

**The input** is opened first, without waiting for a pipe. Then the opened file is looked at: first its path with all links followed, which Linux gives under `/proc/self/fd` and macOS through `F_GETPATH`, so that a file in another place is refused before its kind or size is told; then its kind, its size and the number of its names. The text is read from this open file, so a file that is exchanged in between changes nothing. After reading, the call waits 50 milliseconds and only then looks at the names of the file, and at whether it changed since it was opened. Without the wait a file outside the project could be sent: while the system takes a second name away, it says for a moment that there is one name and still finds the file under the other. A test that exchanged the file all the time read the outside file 358 times in 25 seconds without the wait, and never in 40 seconds with it. The limit of 500,000 bytes is about five times the largest document under `docs` in this repository on 2026-12-28 (99,537 bytes); five seats are as many as come with walter-worker.

**What lies where a session can write.** Codex lets a session write in the folder for temporary files. The first build kept there what the tools need during a call, as `ww ask` does for a person. OpenCode keeps a git repository in its home folder and starts `git` on it (seen with 1.19.5), and git runs commands that its settings name. So a session that changed that file during a call could have run a command outside the sandbox. This follows from what was seen; the attack itself was not carried out. With `--from-codex` this folder is now made in walter-worker's folder, and the variable `TMPDIR` of the tools leads into it. With the three real tools led to a service of the trial, every point of `scripts/try_ask_tools.py` held that way too, and none of them wrote into `/tmp`.

The folder of the answers has to lie there, because the session reads it. `ww ask` makes it, opens it, makes it the current folder and writes under names without a path. When the session then moves it and puts a link in its place, the answers still go to the folder itself.

Each file is first written under the name of a draft. That name was the number of the process, which `facts.json` tells before the text is sent, and the draft was opened through a link. A stand-in tool that laid such a link got the answer of the model written into a file of the home folder. Now the name is drawn by lot, the file must be new, and a link is not followed. The draft then gets its last name in a way that does not follow a link either: otherwise a session that exchanged the draft could have given a file of the home folder a second name inside the folder, and changed it there. The records of the calls are written the same way.

**The closed list of options.** A table in the code names each option of `ww ask` as allowed or refused with `--from-codex`. A test compares it with the options that the command has.

**What Codex 0.180.0 did**, in a settings folder of its own, with a service that asked for these commands and a program in place of `ww` that wrote down each start. The first group was tried with an earlier word in place of `--from-codex`, the second with a rule that held only a path. IMPL-AN repeated them with the final rule and the built program, with the same result; the table after this one says what was tried besides.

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

So the settings of a project set variables only when the user trusts the project, and such a project can already allow itself every command. The variables of the shell that starts Codex reach the allowed form in every project. An earlier version of this page overlooked that; what is built against it stands above under "The environment". Codex keeps the folder `.codex` of a project from being written by a session when it exists ([its documentation](https://learn.chatgpt.com/docs/agent-approvals-security)).

**With the final rule and the built `ww`**, on 2026-12-28 with Codex 0.180.0, sent by a service of the trial to a real `codex exec`:

| Command | Seen |
|---|---|
| `<path>` with `models`, `purge`, `self-install --editable`, `session asked`, `session asked-note`, `asked-note`, or `ask` without `--from-codex` | Stayed in the sandbox |
| The path written with `..`, with `~` or with `$HOME` | Stayed in the sandbox |
| `WW_CONFIG=`, `TMPDIR=` or `env HOME=` before the form, `export` or `unset` in the same line, and the form inside a program of Python | Stayed in the sandbox |
| The form with `--out` in both ways of writing, an option that does not exist, `--input -`, `/proc/self/environ`, a file of the home folder, a link and a hard link in the project that lead to one, a model named directly, and a calling folder outside the catalog | Ran outside the sandbox and refused with code 2. No program was started |
| The form in a Codex that was itself started with another `WW_CONFIG` or `TMPDIR`, as `direnv` would do it | Refused. `TMP` changes nothing |
| The form from a session that was started in the home folder | Refused, because the home folder is in no project |
| The form in a trusted project whose own settings set `WW_CONFIG` and `PYTHONPATH` | `ww` refused, but Python had loaded the project's file first. Since the program begins with `-I`, it does not |

In the sandbox itself nothing could be tried on 2026-12-28: it did not start on the machine of the trial. "Stayed in the sandbox" means that Codex tried to open it and the command did not start. On 2027-01-01 it started, with a settings folder of its own and a stand-in service: there `touch` in a folder outside the project failed with "Read-only file system", and the allowed form ran outside and answered. So it was not seen how the message of PRD-AV looks in a session, or a session that changes files while the form runs. The second was tried with programs outside a sandbox instead.

**Not tried:** a command that is handed over as separate words without a shell, because Codex offered the model of the trial no such tool; what a session in the home folder can write; macOS, where the place of an opened file is found in another way; and the window of Codex, because all of these were runs of `codex exec`. That the window treats a rule the same way is documented ([rules](https://learn.chatgpt.com/docs/agent-configuration/rules)). The page calls rules experimental. When an update of Codex can no longer read the file, Codex names it, and `ww setup --remove` takes it out.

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
| 0.7.0 | 2026-12-28 | After Fable's review of the code: DSGN-V: OpenCode's home folder of its own, all places it reads and how each is shut, its login; DSGN-U: the fixed address, the variables in `.claude.json`; DSGN-W: what refuses the seat, `shell_snapshot`; DSGN-Y: input and output as files, what a program leaves behind, signals, what a service says of itself, who is a worktree; DSGN-X: OpenCode's own list is left alone |
| 0.7.1 | 2026-12-28 | DSGN-AA: a link to the design part on the record |
| 0.8.0 | 2026-12-28 | DSGN-AA: the record of cicidi/walter-worker#277 is built: the phrases, the caller, the labels, the lock |
| 0.9.0 | 2026-12-28 | DSGN-AB as it was built: what a call keeps lies in walter-worker's folder, the folder of the answers is held open, the wait before the look at a file's names, every link counts; the trials with the final rule |
| 0.10.0 | 2026-12-28 | DSGN-AB after the safety review: the environment of a call, `-I`, the drafts, and the sentence about trusted projects |
| 0.11.0 | 2027-01-01 | DSGN-AB after the second safety review: the launcher `bin/ww-codex`, the order in `ensure_short_name`, the start files of the shells, the place of the input first; the trial with a real `codex exec` |
| 0.11.1 | 2027-01-01 | DSGN-AB: the launcher begins with `#!/bin/sh -p` |
| 0.12.0 | 2027-01-01 | Follows PRD 0.12.0. DSGN-AB: the record holds the seats of the yes, `allow()`, setup and `ww check` compare them; the condition that Codex's sandbox has no network (`network_is_on`), and what it does not see |
| 0.12.1 | 2027-01-01 | Follows PRD 0.12.1. DSGN-AB: the call uses the seats that `allow()` compared; setup shows the old and the new target of each seat; `codex_settings`, `danger-full-access`; what is not seen |
| 0.12.2 | 2027-01-02 | DSGN-AB: a leading colon is taken away before the comparison with `danger-full-access` |
| 0.12.3 | 2027-01-02 | DSGN-R: publish complete answers even when hard links are unavailable (#531). |
| 0.13.0 | 2027-01-02 | DSGN-R: what `ww team ask` gives to a call and gets back, and the exit code when the reader has left; DSGN-AA: the part on a team of models (cicidi/walter-worker#279) |
| 0.13.1 | 2027-01-02 | DSGN-X: the list keeps the names of models and providers (cicidi/walter-worker#279, IMPL-AZ) |
