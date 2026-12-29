---
feature: core-cli
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Core CLI — Design: one settings file and its page

This is a part of the [core CLI design](core-cli-design.md). It meets the [PRD part on one settings file and its page](../prd/core-cli-prd-settings-page.md), except for the secrets, which have a [part of their own](core-cli-design-secrets.md). Nothing of it is built. Until the tasks of the [plan](../impl-plan/core-cli-impl-plan-04-settings-page.md) are done, [DSGN-K](core-cli-design-settings.md) and [web-dashboard DSGN-EE](../../ui/features/web-dashboard/design/web-dashboard-design.md) say what holds.

Clauses go on from the part on shipped skills, which ends at DSGN-P. DSGN-Q to DSGN-S are left out, because these documents cite clauses of other features by those letters.

What is said about today's code was read at commit `9a14b2d1`. **Tried** means tried on 2026-12-28 in a home folder made for it, with invented values; the record is `../raw/research/2026-12-28-settings-secrets-trial.md`.

Some words come back in every clause. The *file* is `ww-config.json` of the user. An *older place* is where a setting lived before. An *old copy* is what the new program still writes into an older place for programs that have not been updated. A *layer* is one of the places that are asked for a value one after the other.

## Design

### Where the switches are today

<a id="ref-vdn"></a>

Eleven kinds of place hold something that switches walter-worker. The table names them, with who reads and who writes each.

| Place | What it holds | Default | Read by | Written by |
|---|---|---|---|---|
| `~/.ww/walter-worker.json` | 37 settings in 10 sections and `profile` (`settings.py`, `KEYS`); `llm.timeout` comes with #301 | stands with each setting; no file is needed | `settings.py`; the hooks `feature_gate.py`, `skill_gate.py`, `on-session-start.sh`, `on-notification.sh` by themselves | `ww config set`, the Flags page for eight of them, `setup/opencode-cursor.sh` (`profile`), a person |
| `<project>/.ww/walter-worker.json` | the eight of them that a project may set | none | the same, only in a catalog project | a person |
| 15 environment variables, such as `WW_NOTIFY` | one setting each | unset | `settings.py`, the hooks | the shell, `env` in Claude Code's `settings.json`, the service files |
| `~/.ww/coworker.yaml` | `options.tracker_repo`, `options.cloud_llm`, `sdd_scope`, `opencode.enabled`, beside what `ww sync` writes into the tools | empty, `off`, `catalog`, off | `options.py`, `config.py`, `feature_gate.py`, the OpenCode plugin (`hook-scripts.ts`) | `ww options sync`, the opencode and cursor script, the Flags page (OpenCode), a person |
| The options of the plugin in Claude Code | `tracker_repo`, `cloud_llm` | empty, `off` | the start hook, which copies them into `coworker.yaml` | Claude Code (`/plugin configure`) |
| `~/.ww/flags.json` | three behaviors (`flags.py`, `FEATURES`) and one switch for each skill | two on, `judge-strict` off; every skill on | `flags.py`, `skill_gate.py`; in the-super-lab `run_gold_eval.py` and `judge_claude.py`, under the name `~/.coworker/flags.json` | `ww flag`, the Flags page |
| Two empty files, `~/.ww/notify-off` and `~/.ww/memory/feature-notes/off` | that something is off | not there | `settings.py`, `on-notification.sh`, `on-session-start.sh` | a person |
| A line `tracker:` in a project's `CLAUDE.local.md` or in `~/.claude/CLAUDE.md` | the tracker | none | `tracker.py` | a person |
| `statusLine` in Claude Code's `settings.json` | walter-worker's status line | off until `ww setup` | Claude Code | `ww statusline`, `ww setup`, the Flags page |
| `~/.ww/pr-mode.json` and a file for each session | whether a pull request asks first | `ask` | `pr_mode.py` | only the user's typed `/pr-mode` |
| `--host` and `--port` of `ww analytics dashboard`, and the service file with fixed values | where the dashboard listens | `127.0.0.1`, 8099 | the dashboard | whoever starts it; `ww service install` |

The seats and teams of `ww ask` (#272) are no place of their own. The user's stand under `ask` in the user's file and a project's teams in the project's file.

### DSGN-T

**One file.** This implements PRD-AL and PRD-AW.

The file is `~/.ww/ww-config.json`; where the folder is still `~/.coworker`, it lies there. `WW_CONFIG` names another one, as today. It is JSON, readable only for its user (mode 600), with the sections of DSGN-K and these new ones:

| Section or key | Holds | Comes from |
|---|---|---|
| `flags` | the three behaviors by name | `flags.json` |
| `skills.off` | a list of the skills that are switched off | `flags.json`, the names `skill:<name>` that are `false` |
| `opencode.enabled` | whether walter-worker works in OpenCode | `coworker.yaml` |
| `dashboard.host`, `dashboard.port` | where the dashboard listens | the options of the command, which still win for one run |
| `llm.fallback_model`, `llm.agent_model`, `llm.jobs` | models that are fixed in the code today ([DSGN-Y](#dsgn-y)) | new |
| `secrets.clean_output` | whether values of secrets are taken out of what a model sees | new ([DSGN-AA](core-cli-design-secrets.md#dsgn-aa)) |

`skills.flags_file` and `WW_FLAGS_FILE` go away with `flags.json`; a file that they name is the one that is taken over.

**What stays outside, and why:**

| What | Why |
|---|---|
| The standing rules, the project catalog, the features | They are content and not switches, they are long, and each has its own page or command (ARD-S). The page links to them. |
| `mcp`, `skills`, `permissions` and the parts for each tool in `coworker.yaml` | The same. They describe what goes into other programs' files. QUES-AO asks the owner. |
| `statusLine` | Claude Code reads it only in its own file. The page switches it through `ww statusline`, as the Flags page does. |
| The PR mode | Only the user's typed `/pr-mode` may change it ([feature-system DSGN-R](../../feature-system/design/feature-system-design-pr-mode.md)); a page can be used by a program. The page shows it. |
| Variables without a setting: `WW_CONFIG`, `WW_UV`, `WW_REPO_URL`, `FASTEMBED_CACHE_PATH`, and four that only tests and trials use (`WW_AWAKE`, `WW_UPTIME_FILE`, `WW_ASK_TEST`, `WW_TRIAL_KEY`) | They say where the file itself is, serve the installer and the memory library, or serve the tests. |

**The layers** stay those of DSGN-K, with one change. For a setting that has been taken over, the older place is no longer asked, so no forgotten place can decide. The machine's `tracker:` line in `~/.claude/CLAUDE.md` is the exception. It stands in a text of the user's that `ww` does not edit, so it stays a layer, and the page names it.

**A project's file** is called `<project>/.ww/ww-config.json`. The old name is read too, because the file lies in a repository that people with an older `ww` share. `ww` never renames it by itself; `ww check` says that it can be renamed. When both are there, the new one counts and a remark names the other. A project may set the eight settings that it may set today: `ask.teams`, `ask.team`, `tracker.type`, `tracker.project`, `memory.skill_threshold`, `memory.feature_notes`, `skills.auto_apply` and `hooks.feature_gate`. None of the new keys joins them. A project's `tracker:` line stands in the private file whose name #286 changes, and moves with that file.

**The options of the plugin.** Claude Code keeps them in its own `settings.json` under `pluginConfigs` ([its documentation](https://code.claude.com/docs/en/plugins-reference)). `ww` cannot make the two places one, so it gives one up. The values are taken over once ([DSGN-U](#dsgn-u)), and from then on the start hook copies nothing. The plugin's manifest loses the two options one release later (ARD-T). Until then the page says beside both settings that the option in Claude Code no longer counts. An option that is gone from the manifest and still stands in Claude Code's file still reached the hook (tried), so the hook must not trust the manifest to end this.

### DSGN-U

**Taking over, and the programs that are not updated.** This implements PRD-AL, PRD-AS and PRD-AT.

*When.* Reading changes nothing: while there is no `ww-config.json`, the older places count as they do today. The first write moves everything at once. That is a change on the page, `ww config set`, `ww flag`, or `ww setup`, which moves without any other change. The session start does not move anything, because it runs in many sessions at once and nobody reads what it says.

*How.* Under the lock of [DSGN-V](#dsgn-v), in this order:

1. Every older file that is there is copied (label `config-move`).
2. The values are gathered: first `walter-worker.json` as it is, unknown names included; then, for each setting that it does not name, the value from its older place. A value that cannot be used is left where it is and named.
3. `ww-config.json` is written in one step.
4. `walter-worker.json` is replaced in one step by a link to `ww-config.json`.
5. The empty files are removed, and `flags.json` and the switches in `coworker.yaml` become old copies.

A later version that takes over one more place does so in the same way, with its first change. A move that stops after step 3 is finished by the next write. If `walter-worker.json` was changed in between, it is not replaced; the page and `ww check` name the settings that differ, and the user says which value counts. When `walter-worker.json` was itself a link into the user's own dotfiles, `ww-config.json` becomes a link to the same file, and the old link stays.

*Who still reads the old places:*

| Program | What it does after the move |
|---|---|
| An older `ww`, a hook of a session that is already running | Reads and writes `walter-worker.json`, which is now the same file. Tried with today's code: it read and wrote through the link, the link and the mode stayed, and names it did not know were kept and listed as "not a setting". |
| An older `skill_gate.py`, the two tools of the-super-lab | Read `flags.json`. Without it a skill that the user switched off would run again, so an old copy is written with every change. |
| An older OpenCode plugin | Reads `opencode.enabled` in `coworker.yaml`. The old copy of that line is written with every change. |
| An older `ww flag off`, an older Flags page | Writes `flags.json`, which the new program no longer reads. `ww check` and the page compare the old copy with the file, name what differs, and offer to take it over. It is not taken over by itself, because nobody could tell which side is newer. |

An old copy is written by one function and read by no part of the new program. The copies end in a task of their own, when the-super-lab reads the new file and one release has passed.

*The way back.* `ww restore config-move` puts back the files as they were, and the older program goes on with them. What was changed since the move is then only in `ww-config.json`, which stays under another name, `ww-config.json.after-restore`, so that the new program does not take it for the file.

### DSGN-V

**Changing the file safely.** This implements PRD-AR and PRD-AS.

| Case | What happens |
|---|---|
| Two writers at once | Every writer takes a lock on a file beside it, `.ww-config.json.lock`, reads the file, changes its one setting and writes in one step. Today `set_user` has no lock: in one of three trials with two processes the last change of one was lost. An older `ww` takes no lock, so a change that it makes in the same instant can still get lost. |
| The file was edited by hand while the page was open | The page sends the value that it showed. When the file holds another one by now, the change is refused with the reason `changed`, and the page shows the new value. Other settings do not matter, because only one is written. |
| An editor that has the file open and saves later | It overwrites what the page wrote in between. `ww` cannot prevent that. The copy from before the page's change does not hold it either; the page shows the value that counts. |
| The file is damaged (no JSON, no object) | It is never replaced. The page, `ww config show` and `ww check` name the line. Reading goes on with the defaults, except for the settings marked *careful* below. |
| A value that the setting cannot take | The next layer counts, with a remark, as today; for a *careful* setting its careful value counts. |
| A name that nobody knows, such as one of a newer version | It is kept in the file, and named by `ww config show`, `ww check` and the page. There is no version number in the file: names are only added, and a setting that changes its meaning gets a new name. |
| The copy before a change | One copy under the label `config`, at most 20 of them, as for every label (`backup.py`, `KEEP_PER_LABEL`). `ww restore config` brings the last one back; the page names the command. The secrets are not in the file, so they are not in the copies either ([DSGN-Z](core-cli-design-secrets.md#dsgn-z)). |

**Careful settings.** Today a damaged file gives every setting its default, and the default of some settings sends text to a model. A user who had switched `memory.capture` off would have it back because of a missing comma. So these settings have a value for the case that the file is there and cannot be read, or that their own value cannot be used: `llm.provider` and `llm.fallback` become `off`, and `memory.capture`, `memory.telemetry` and `hooks.auto_handoff` become off. `ww ask` refuses already in this case ([walter-worker-swarm DSGN-S](../../walter-worker-swarm/design/walter-worker-swarm-design-asking-models.md)). The hooks go on as today, and any error lets the call through: a gate that stops all work because of a comma would be switched off soon. So a skill that is switched off runs while the file is damaged, unless the old copy of `flags.json` is still there; the page says so.

### DSGN-W

**The page.** This implements PRD-AM, PRD-AN and PRD-AO.

The page is called Settings. It takes in the Flags page: its address `#/flags` and the page name `flags` of `ww dashboard` lead to Settings, and nothing that was on Flags is missing (ARD-R). The web page is `pages-settings.js`, the terminal page a function in `tui/pages.py`. Both ask the same function for what they show and change through the same function, as they do today, so they cannot differ.

At the top stand a line for searching, and three filters: all, what is off, what differs from the default. Below it stand what is wrong in the files, then the groups. Every row shows:

- the title in plain words, then the name in the file in small letters, then one sentence that says what it does;
- the value, as a switch, a choice, a number, a line of text, a list, or for `ask.seats`, `ask.teams` and `llm.jobs` one line for each name;
- the default beside it, and a button that goes back to it by taking the setting out of the file;
- where the value comes from, when it is not the file;
- when a change takes effect, if not at once;
- the projects in which something else holds, as on the Flags page.

**When the page cannot change it.** The control is off and a sentence says who decides: "The variable WW_NOTIFY decides this. Take it out of your shell to change it here." The same holds for a variable under `env` in Claude Code's `settings.json` and for the level of [DSGN-X](#dsgn-x): "Only in the terminal: `ww config set dashboard.port 8099`". A project's value does not lock the machine's; it is named beside it.

**Before a dangerous change** the page says in one sentence what follows and offers two buttons, the change by its name ("Send content to DeepSeek") and "Leave it". The terminal does the same. The question belongs to the setting, and the function that writes refuses without the answer (error `confirm`), so no page can forget it. `ww config set` asks at a terminal, and without one it needs `--yes`.

| Change | What the sentence says |
|---|---|
| `hooks.feature_gate` off, or a folder added to `hooks.feature_gate_skip` | Sessions may then edit without an active feature. |
| `llm.fallback` on | What your sessions say is sent to this company when Claude does not answer. |
| `memory.telemetry` on | The memory library reports its use to its maker. |
| `llm.base_url`, `memory.qdrant_url` | Content is sent to this address, and for the first the key too. |
| `llm.keep_claude_env` on | Claude is then reached the way your shell says, also through another company. |
| A name taken out of `ask.off` | `ww ask` may send texts there again. |
| `secrets.clean_output` off | A model can then see the values of your keys by accident. |
| `dashboard.host` other than this machine | Everybody in the network reaches the login page; the password goes over the network unprotected. |

**The settings, by group.** Column *Who* is explained in DSGN-X: N any machine with the password, M only this machine, T only outside the browser. Column *Counts from* says when a change takes effect; an empty cell means at the next use, because `settings.py` reads the file each time. The rows marked with a restart were found by reading the code; the task that builds the page checks each by a test.

| Group | Title | Name | Default | Who | Counts from |
|---|---|---|---|---|---|
| Models | Model for walter-worker's own work | `llm.model` | `haiku` | M | |
| Models | Another model for one kind of work | `llm.jobs` | none | M | |
| Models | Model of the agents that walter-worker starts | `llm.agent_model` | Claude Code's own | M | |
| Models | How long a model may take (#301) | `llm.timeout` | 120 seconds | N | |
| Models | Cloud models allowed | `llm.provider` | `claude` (allowed) | M | |
| Models | Stand-in when Claude does not answer | `llm.fallback` | off | M | |
| Models | Model of the stand-in | `llm.fallback_model` | the service's own | M | |
| Models | Address of the stand-in | `llm.base_url` | the service's own | T | |
| Models | Key of the stand-in | `llm.auth` | the service's variable | M | |
| Models | Reach Claude the way the shell says | `llm.keep_claude_env` | off | T | |
| Asking other models | Models by a short name | `ask.seats` | five | M | |
| Asking other models | Teams | `ask.teams` | three | M | |
| Asking other models | The team that is used | `ask.team` | `claude` | N | |
| Asking other models | Never ask these | `ask.off` | none | M | |
| Sessions | An edit needs an active feature | `hooks.feature_gate` | on | M | |
| Sessions | Folders without that rule | `hooks.feature_gate_skip` | none | M | |
| Sessions | Where walter-worker steers sessions | `hooks.sdd_scope` | the catalog's projects | M | next session |
| Sessions | Write a handoff at the end | `hooks.auto_handoff` | on | M | |
| Sessions | Tell a session about the others in its folder | `hooks.peers` | on | N | |
| Sessions | Desktop notice when a session waits | `hooks.notify` | on | N | |
| Sessions | walter-worker in OpenCode | `opencode.enabled` | off | M | next session of OpenCode |
| Sessions | Status line in Claude Code | `statusline` (Claude Code's file) | off | M | next session |
| Memory | Take notes when a session ends | `memory.capture` | on | M | |
| Memory | Show old notes of a feature | `memory.feature_notes` | on | N | next session |
| Memory | Steps before a task becomes a skill | `memory.skill_threshold` | 10 | N | |
| Memory | Report use to mem0 | `memory.telemetry` | off | M | restart |
| Memory | Memory server | `memory.qdrant_url` | none, a folder | T | restart |
| Skills | Skills that are on or off, one row each | `skills.off` | all on | N | |
| Skills | Skills put before the model each time | `skills.auto_apply` | none | M | next session |
| Skills | Which skill needs which | `skills.rules_file` | none | T | |
| Skills | Folder of the skills | `skills.dir` | `~/.claude/skills` | T | |
| Tracker | Where tickets go | `tracker.type` | `local` | M | |
| Tracker | Repository of the tickets | `tracker.project` | none | M | |
| Dashboard | Name for the login | `dashboard.user` | `coworker` | T | |
| Dashboard | Password | `dashboard.password` | none | T | |
| Dashboard | Address, port | `dashboard.host`, `dashboard.port` | `127.0.0.1`, 8099 | T | restart; the service after `ww service install` |
| Dashboard | Folder of the specs' website | `dashboard.web_dir` | in `~/.ww` or the checkout | T | restart |
| Dashboard | Folder of your projects | `dashboard.projects_root` | `~/project` | T | |
| General | Language of what a model writes | `output.language` | that of your messages | N | |
| General | Work or personal machine | `profile` | `work` | M | next update |
| General | Values of keys taken out of what a model sees | `secrets.clean_output` | on | T | |
| General | Behaviors, one row each | `flags` | as today | N | |
| Files | Database, standing rules | `session.storage.path`, `hooks.rules_file` | in `~/.ww` | T | restart for the first |
| Files | Kind of storage | `session.storage.type` | `sqlite`, the only one | shown | |
| Files | Checkout that is tested twice a day | `check.tests_checkout` | none | T | `ww service install` |

### DSGN-X

**Who may change what.** This implements PRD-AP.

The dashboard has two protections today. A request that changes something needs the header `X-Coworker-Dashboard`, which a page of another site cannot send. Without a password the server answers only to local names, and beyond the machine a password is required ([web-dashboard ARD-N](../../ui/features/web-dashboard/decision-history/web-dashboard-decision-history.md)). Both held in the trial: a request without the header got 403, one under a foreign name 403, and the question that a browser asks before it sends the header 405. A request with the header and a foreign `Origin` was accepted, because a browser cannot get that far. The change checks `Origin` as well: when it is there, it must name the server itself.

Every setting has one of three levels (ARD-U):

| Level | From where | Which settings |
|---|---|---|
| N, *network* | any browser that has the password | Harmless whichever way they stand: they send nothing out, cost nothing to speak of, and open nothing. |
| M, *machine* | a browser on the machine the sessions run on, the terminal, the command | They cost money, send content out, or steer sessions. Typing a new key belongs here. The check is `from_this_machine`, which answers to a session use already ([web-dashboard DSGN-DI](../../ui/features/web-dashboard/design/web-dashboard-design-live-answers.md)). |
| T, *terminal* | the terminal dashboard, `ww config set`, the file | They decide who gets in (name, password, address, port), where content or a key is sent, which file is read, or whose code is run (`check.tests_checkout`). A mistake in the web server must not be enough for these. |

The terminal dashboard sends no request and opens no port, so it counts as the terminal. A secret given as a path or a command is level T too, because the server would open the file or run the command that a browser named.

**Whom this does not stop.** It is a protection against a page of another site and against somebody else in the network. A program that runs as the user can call the dashboard with the header (tried: 200), and it can also edit the file. A session of a model with a command tool is such a program. A model that steers the user's browser is a browser on this machine. The models that `ww ask` and walter-worker's own work ask have no tools and see no files ([walter-worker-swarm DSGN-U to DSGN-W](../../walter-worker-swarm/design/walter-worker-swarm-design-asking-models.md)), so they can change nothing. For the others, a change can at least be seen: the copies of DSGN-V, and the filter for what differs from the default.

**The interface.** The three routes of the Flags page go when Settings is there; the page is delivered by the same server, so no older page calls them.

| Request | Answer |
|---|---|
| `GET /api/v2/settings` | `file`, `problems`, `groups`, `settings` and `pr_mode`. A setting has `name`, `title`, `what`, `kind`, `choices`, `value`, `default`, `off`, `source`, `locked` (a sentence, or empty), `who`, `counts_from`, `asks` and `overrides`. A secret has `kept` (`none`, `variable`, `path`, `command`, `hash`) and `there` (whether it leads to a value) in place of `value`. |
| `POST /api/v2/settings/{name}` with `value`, `was`, `confirmed` | The same as `GET`, as it stands after the change, and `said`, a sentence for the user. `value` left out takes the setting out of the file. |

| Error | Code | When | What the page does |
|---|---|---|---|
| `unknown` | 404 | no setting has the name | shows the sentence |
| `level` | 403 | the setting may not be changed from here | shows where it can be |
| `changed` | 409 | the value is no longer `was` | loads again and shows the new value |
| `confirm` | 409 | the change asks and `confirmed` is missing | asks |
| `locked` | 409 | a variable or another program decides | shows who |
| `refused` | 422 | the value cannot be taken | shows the reason and keeps what was typed |
| `damaged` | 409 | the file cannot be read or written | shows the line |

What the page needs to know about a setting stands in its declaration in `settings.py`, beside the default: `title`, `group`, `who`, `counts_from`, `asks` and `careful`. A new setting without a title or a level fails a test, so no setting can be missing on the page. #272 and #301 add settings; they get these fields in the task that makes the page.

### DSGN-Y

**Every model can be chosen.** This implements PRD-AQ.

These are the places in which walter-worker asks a model, read at `9a14b2d1`:

| Work | Model today | Setting |
|---|---|---|
| Summary of a session, notes for later sessions, lessons, handoff, drafts of skills | `haiku`, or `llm.model` for all of them | `llm.model` for all; `llm.jobs` for one: an object with any of `summary`, `notes`, `lessons`, `handoff` and `skills`, each with a model's name |
| The stand-in in the cloud | `deepseek-v4-flash` or `gemini-flash-latest`, fixed (`memory/llm.py`, `FALLBACK_CHAIN`) | `llm.fallback_model` |
| The agents of `ww run` and of the memory comparison (`autoworker/engine.py`, `memory/validate.py`) | whatever Claude Code's own setting says | `llm.agent_model` |
| `ww ask` | seats and teams | `ask.seats`, `ask.teams`, `ask.team` (#272) |
| The model that turns notes into numbers for searching | `BAAI/bge-small-en-v1.5`, fixed (`memory/search_model.py`) | none. The stored numbers fit this model only, so a change means building the store anew. The page shows it as fixed, with this reason. It runs on the machine and gets no key. |

For a model's name the page offers those that the list of `ww models` knows for the service, and takes any other name too: the list can be older than the model. `llm.model` goes to the `claude` command and `llm.fallback_model` to the stand-in, so neither can bring a second service in by its name. The judge of the-super-lab chooses its model in its own repository.

## 子问题归属

| 子问题 | 归属 | 依据 |
|---|---|---|
| The file's name, and that there is one page | 人决定 | ARD-Q |
| What moves into the file and what stays outside | AI 查完人决定 | ARD-S, QUES-AO |
| How older programs go on | AI 查 | [DSGN-U](#dsgn-u), tried |
| The options of the plugin | AI 查完人决定 | ARD-T, QUES-AN |
| Which settings can be changed from another machine | AI 查完人决定 | ARD-U, QUES-AM |
| A session that changes the file itself (not asked by the owner) | AI 查 | [DSGN-X](#dsgn-x): it cannot be stopped, only seen |
| A damaged file that switches sending on again (not asked by the owner) | AI 查 | [DSGN-V](#dsgn-v) |
| How secrets are kept | AI 查完人决定 | [the part on secrets](core-cli-design-secrets.md), QUES-AK, QUES-AL |

## Open Questions

The feature has one table, in the [entry file](core-cli-design.md#open-questions): QUES-AK to QUES-AO belong to this work.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | First draft: DSGN-T to DSGN-Y (cicidi/walter-worker#302) |
