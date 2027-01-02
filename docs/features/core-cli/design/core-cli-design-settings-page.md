---
feature: core-cli
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Core CLI — Design: one settings file and its page

This is a part of the [core CLI design](core-cli-design.md). It meets the [PRD part on one settings file and its page](../prd/core-cli-prd-settings-page.md), except for the secrets, which have a [part of their own](core-cli-design-secrets.md). Built are the page that shows every setting (IMPL-V), the safe change of the file (DSGN-V without what a damaged file means for the hooks, IMPL-W), and changing on the page (DSGN-W and DSGN-X, IMPL-X). For the rest, until the tasks of the [plan](../impl-plan/core-cli-impl-plan-04-settings-page.md) are done, [DSGN-K](core-cli-design-settings.md) says what holds.

Clauses go on from the part on shipped skills, which ends at DSGN-P. DSGN-Q to DSGN-S are left out, because these documents cite clauses of other features by those letters.

What is said about today's code was read at commit `9a14b2d1` and compared with `master` at `931e1dc2`. **Tried** means tried on 2026-12-28 in a home folder made for it, with invented values; the record is `../raw/research/2026-12-28-settings-secrets-trial.md`. A review of the first draft is in `../raw/review/2026-12-28-opus-302/`, with an answer to each point.

The first version is smaller than the first draft. What was left out stands in [DSGN-AC](#dsgn-ac).

Some words come back in every clause. The *file* is `ww-config.json` of the user. An *older place* is where a setting lived before. An *old copy* is what the new program still writes into an older place for programs that have not been updated. A *layer* is one of the places that are asked for a value one after the other.

## Design

### Where the switches are today

<a id="ref-vdn"></a>

Eleven kinds of place hold something that switches walter-worker. The table names them, with who reads and who writes each.

| Place | What it holds | Default | Read by | Written by |
|---|---|---|---|---|
| `~/.ww/walter-worker.json` | 37 settings in 10 sections and `profile` (`settings.py`, `KEYS`), and `llm.timeout` since #301 | stands with each setting; no file is needed | `settings.py`; the hooks `feature_gate.py`, `skill_gate.py`, `on-session-start.sh`, `on-notification.sh` by themselves | `ww config set`, the Flags page for eight of them, `setup/opencode-cursor.sh` (`profile`), a person |
| `<project>/.ww/walter-worker.json` | the eight of them that a project may set | none | the same, only in a catalog project | a person |
| 15 environment variables, such as `WW_NOTIFY` | one setting each | unset | `settings.py`, the hooks | the shell, `env` in Claude Code's `settings.json`, the service files |
| `~/.ww/coworker.yaml` | `options.tracker_repo`, `options.cloud_llm`, `sdd_scope`, `opencode.enabled`, beside what `ww sync` writes into the tools | empty, `off`, `catalog`, off | `options.py`, `config.py`, `feature_gate.py`, the OpenCode plugin (`hook-scripts.ts`) | `ww options sync`, the opencode and cursor script, the Flags page (OpenCode), a person |
| The options of the plugin in Claude Code | `tracker_repo`, `cloud_llm` | empty, `off` | the start hook, which copies them into `coworker.yaml` | Claude Code (`/plugin configure`) |
| `~/.ww/flags.json` | three behaviors (`flags.py`, `FEATURES`) and one switch for each skill | two on, `judge-strict` off; every skill on | `flags.py`, `skill_gate.py`; in the-super-lab `run_gold_eval.py` and `judge_claude.py`, under the name `~/.coworker/flags.json` | `ww flag`, the Flags page |
| Two empty files, `~/.ww/notify-off` and `~/.ww/memory/feature-notes/off` | that something is off | not there | `settings.py`, `on-notification.sh`, `on-session-start.sh` | a person |
| A line `tracker:` in a project's `CLAUDE.local.md` or in `~/.claude/CLAUDE.md` | the tracker | none | `tracker.py` | a person |
| `statusLine` in Claude Code's `settings.json` | walter-worker's status line | off until `ww setup` | Claude Code | `ww statusline`, `ww setup`, the Flags page |
| `~/.ww/pr-mode.json` and a file for each session | whether a pull request asks first | `auto` | `pr_mode.py` | only the user's typed `/pr-mode` |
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
| `llm.fallback_model`, `llm.agent_model` | models that are fixed in the code today ([DSGN-Y](#dsgn-y)) | new |
| `taken_over` | a list of the older places that were taken over ([DSGN-U](#dsgn-u)). It is no setting, and the page does not show it as one | written by the move |
| `secrets.clean_output` | whether values of secrets are taken out of what a model sees | new ([DSGN-AA](core-cli-design-secrets.md#dsgn-aa)) |

`skills.flags_file` and `WW_FLAGS_FILE` go away with `flags.json`; a file that they name is the one that is taken over.

**What stays outside, and why:**

| What | Why |
|---|---|
| The standing rules, the project catalog, the features | They are content and not switches, they are long, and each has its own page or command (ARD-S). The page links to them. |
| `mcp`, `skills`, `permissions` and the parts for each tool in `coworker.yaml` | The same. They describe what goes into other programs' files. They stay for now (QUES-AO). |
| `statusLine` | Claude Code reads it only in its own file. The page switches it through `ww statusline`, as the Flags page does. |
| `--host` and `--port` of the dashboard | Left out for now ([DSGN-AC](#dsgn-ac)). The service file and `ww check` take them from the command line. |
| The PR mode | Only the user's typed `/pr-mode` may change it ([feature-system DSGN-R](../../feature-system/design/feature-system-design-pr-mode.md)); a page can be used by a program. The page shows it. |
| Variables without a setting: `WW_CONFIG`, `WW_UV`, `WW_REPO_URL`, `FASTEMBED_CACHE_PATH`, and four that only tests and trials use (`WW_AWAKE`, `WW_UPTIME_FILE`, `WW_ASK_TEST`, `WW_TRIAL_KEY`) | They say where the file itself is, serve the installer and the memory library, or serve the tests. |

**The layers** stay those of DSGN-K, with one change: an older place that `taken_over` names is no longer asked. A place that it does not name counts as before. The machine's `tracker:` line in `~/.claude/CLAUDE.md` is never taken over, because it stands in a text of the user's that `ww` does not edit. It keeps its rank after the user's file and before the option of the plugin, and the page names it.

**A project's file** keeps its name, `<project>/.ww/walter-worker.json`, and the eight settings that it may set today: `ask.teams`, `ask.team`, `tracker.type`, `tracker.project`, `memory.skill_threshold`, `memory.feature_notes`, `skills.auto_apply` and `hooks.feature_gate`. None of the new keys joins them. The owner's name is for the user's file. A second name in a repository would give the people of one team different settings, depending on their version of `ww`.

**The options of the plugin.** Claude Code keeps them in its own `settings.json` under `pluginConfigs` ([its documentation](https://code.claude.com/docs/en/plugins-reference)). `ww` cannot make the two places one, so it gives one up. The move takes the values over once, and from then on the new program does not ask them. The options leave the plugin's manifest last of all (ARD-T, IMPL-AE). Until then the page says beside `llm.fallback` and the tracker that the option in Claude Code no longer counts. An option that is gone from the manifest and still stands in Claude Code's file still reached the hook (tried), so the hook must not trust the manifest to end this.

### DSGN-U

**Taking over, and the programs that are not updated.** This implements PRD-AL, PRD-AS and PRD-AT.

*The sign.* `taken_over` in `ww-config.json` lists the older places by name: `walter-worker.json`, `flags.json`, `coworker.yaml`, `plugin options`, `notify-off`, `feature-notes/off`. An older place counts until its name is there. That the file exists says nothing: the user may have written it by hand. In such a file the list is missing, so everything older still counts below it, `walter-worker.json` included, and the next change takes it over. A later version that takes over one more place adds its name.

*A file from another machine.* A `ww-config.json` that is copied from a machine that has moved brings the list of that machine along. So the older places of this machine no longer count, although nobody took them over:

- What stood only there is lost without a word. A skill that was switched off here runs again, and notes are taken again although `memory.capture` was off in this machine's `walter-worker.json`.
- `walter-worker.json` is still a file of its own here. That looks like a move that stopped after step 4 below, so the page and `ww check` name the settings that differ, and the user says which value counts.
- For `flags.json` and `opencode.enabled`, `ww check` has the line for an old copy that differs. But the next change writes the old copies over them, and step 1 makes no copy first, because the list is there.
- Nobody names an option of the plugin, `sdd_scope`, `notify-off` or `feature-notes/off`.

Nothing is deleted before the first change. IMPL-Y has to settle this. At least the older places must be copied before the first write, also when the list is there, and what they say otherwise must be named. The other direction does no harm: a file from a machine that has not moved has no list.

*When.* Reading changes nothing. The first change moves everything at once: a change on the page, `ww config set`, `ww flag`, or `ww config move`, which does only that. The start of a session does not move anything, because it runs in many sessions at once and nobody reads what it says. With `WW_CONFIG` nothing is moved; the file that it names is written as it is.

*How.* Under the lock of [DSGN-V](#dsgn-v), in this order:

1. The older files that are there are copied under the label `config-move`. The copy is made only when `taken_over` is missing, so a move that is finished later makes no second one, and copies of this label are never pruned (`backup.py`, `KEEP_ALL`).
2. What *counts* is gathered, and not what stands in a place. `walter-worker.json` is taken as it is, unknown names included. A setting that it does not name is taken from the older place that decides it today. An option of the plugin that does not decide, because a `tracker:` line stands before it, is not taken. Otherwise the tracker would change: with a line and an option that differ, the line counted before and the option after (tried). A value that cannot be used is named and not taken.
3. `llm.fallback`, `hooks.sdd_scope`, `hooks.notify` and `memory.feature_notes` are written also when they have their default. An older program asks their older places when the file does not name them.
4. `ww-config.json` is written in one step, with `taken_over` and mode 600.
5. `walter-worker.json` is replaced in one step by a link to it. `config.write_whole` follows links, so this step makes the link beside it under another name and renames it.

The move deletes nothing else. The older files stay until IMPL-AE. A machine that starts without any settings gets the link with its first change too, for older programs and as the sign of DSGN-V that a file was there.

A move that stops after step 4 is finished by the next change. If `walter-worker.json` was changed in between, it is not replaced: the page and `ww check` name the settings that differ, and the user says which value counts. When `walter-worker.json` was itself a link into the user's own dotfiles, `ww-config.json` becomes a link to the same file, the old link stays, and the mode of the file is not changed.

*Who still reads the old places:*

| Program | What it does after the move |
|---|---|
| An older `ww`, a hook of a session that is already running | Reads and writes `walter-worker.json`, which is now the same file. Tried with today's code: it read and wrote through the link, the link and the mode stayed, and names it did not know were kept and listed as "not a setting". |
| The start hook of an older plugin | Writes the option of Claude Code back into `coworker.yaml` (tried). It decides nothing as long as the file names the setting, which step 3 sees to. |
| An older `skill_gate.py`, the two tools of the-super-lab | Read `flags.json`. An old copy is written with every change, or a skill that the user switched off would run again. |
| An older OpenCode plugin | Reads `opencode.enabled` in `coworker.yaml`. The old copy of that line is written with every change. |
| An older `ww flag off`, an older Flags page | Writes `flags.json`, which the new program no longer reads. `ww check` has a line for an old copy that differs. |
| An older program and a secret in a new form | It takes the form for a mistake. So a new form is written only one release after the version that reads it ([DSGN-Z](core-cli-design-secrets.md#dsgn-z)). |

An old copy is written by one function and read by no part of the new program.

*Back to the default.* For the four settings of step 3 the button writes the default into the file, so it holds for older programs too: with `llm.fallback` taken out of the file and the option on `deepseek`, today's code answered `deepseek` (tried). For the tracker no value means "not set", so the page says there: "An older session still uses the option in Claude Code." Every other setting is taken out of the file.

*The way back.* `ww config undo-move` does it, and `ww restore config-move` refuses and names it. `ww restore` would not go back: it copies *through* the link, so the link stays, `ww-config.json` holds the old text, and the new program goes on with it (tried). The command first takes the link away. Then it puts back `walter-worker.json` and `flags.json` from the copy, and in `coworker.yaml` the one line `opencode.enabled`, not the file, because servers and permissions may have changed since. The new file is kept as `ww-config.json.undone`, and the command prints which settings were changed since the move. While that file is there, the new program reads the older places as before the move, and a change is refused with the sentence that `ww config move` moves again. Otherwise the next change would undo the way back.

A copy that `ww` made before the move, of a `walter-worker.json` that is a link by now, is not restored either: it would write old settings through the link.

### DSGN-V

**Changing and reading the file safely.** This implements PRD-AR and PRD-AS.

| Case | What happens |
|---|---|
| Two writers at once | Every writer takes a lock, reads the file, changes its one setting and writes with `config.write_whole`. The lock is a file beside the *target* of all links, `.<name>.lock`, so two names of one file have one lock. Today `set_user` has none: in one of three trials with two processes the last change of one was lost. |
| The lock is held | A command waits up to 30 seconds and says so, as for the project catalog (`config.catalog_alone`; both use one function). A request of the page waits 2 seconds and is then refused (`busy`). |
| An older `ww` writes at the same moment | It takes no lock and writes back everything that it had read, so it can drop a section that the move has just gathered, and `taken_over` with it. Then the older places count again, because none was deleted. `ww check` says that the link is there and the list is missing. |
| The file was edited by hand while the page was open | The page sends the value that it showed. When the file holds another one by now, the change is refused with the reason `changed`, and the page shows the new value. Other settings do not matter, because only one is written. |
| An editor that has the file open and saves later | It overwrites what the page wrote in between. `ww` cannot prevent that. The copy from before the page's change does not hold it either; the page shows the value that counts. |
| A value that the setting cannot take | The next layer counts, with a remark, as today. For a *careful* setting see below. `memory.skill_threshold` takes any number today, also -5 (tried); it gets the limits 1 to 1000. |
| A name that nobody knows, such as one of a newer version | It is kept in the file, and named by `ww config show`, `ww check` and the page. There is no version number in the file: names are only added, and a setting that changes its meaning gets a new name. |
| The rights of the file | `write_whole` keeps the mode of a file that is there. A new file and the move give 600; a file that others can read is named by `ww check`. |
| The copy before a change | One copy under the label `config`, at most 20 of them, as for every label (`backup.py`, `KEEP_PER_LABEL`). It gets its name only when it is whole, so a full disk leaves no half copy. `ww restore config` brings the last one back, under the same lock, and only when it holds a JSON object; the page names the command. |

**A file that cannot be read.** Today a damaged file gives every setting its default, and the defaults let walter-worker ask a model. A user who had switched `memory.capture` off would have it back because of a missing comma, and one who reaches Claude only through the company's own address (`llm.keep_claude_env`) would have texts sent past it (both tried). A link that leads nowhere has the same effect and is not even mentioned (tried). So there is one rule. While the file is there and cannot be read, or its name leads nowhere (ARD-AA):

- walter-worker asks no model. Summaries, notes and handoffs wait in the queue that exists (`~/.ww/llm-queue/`), and `ww ask`, `ww run` and `ww task run` refuse. `ww ask` does so already ([walter-worker-swarm DSGN-S](../../walter-worker-swarm/design/walter-worker-swarm-design-asking-models.md)).
- It sends nothing to a tracker, because the tracker itself is a setting. A handoff is kept in the local folder.
- No protection is off. An edit needs an active feature, also in the folders of `hooks.feature_gate_skip`. The hook of the skills cannot know which skill was switched off, so it asks the user before each skill (`ask`, as the PR mode does). Where nobody can answer, the skill does not run.
- The dashboard stays closed or answers only on the machine itself, as IMPL-U builds it.
- It is said: at the start of a session, on the page, by `ww check` and by every command that refuses, with the file, the line and "nothing was changed in it".

"Leads nowhere" means that `ww-config.json` or `walter-worker.json` is a link whose target is missing. After the move the old name is always such a link, so a deleted file is noticed. A user who wants to start anew deletes both. A file named by `WW_CONFIG` that does not exist counts as no file, as today.

A *careful* setting is one whose wrong value could send something: those of the groups Models and Asking other models, `memory.capture`, `hooks.auto_handoff` and the tracker. When its value in the user's file or in its variable cannot be used, the first two points hold as well.

### DSGN-W

**The page.** This implements PRD-AM, PRD-AN and PRD-AO.

The page is called Settings. It takes in the Flags page: its address `#/flags` and the page name `flags` of `ww dashboard` lead to Settings, and nothing that was on Flags is missing (ARD-R). The web page is `pages-settings.js`, the terminal page a function in `tui/pages.py`. Both ask the same function for what they show and change through the same function, as they do today, so they cannot differ.

At the top stand a line for searching, and three filters: all, what is off, what differs from the default. Below it stand what is wrong in the files, then the groups. Every row shows:

- the title in plain words, then the name in the file in small letters, then one sentence that says what it does;
- the value, as a switch, a choice, a number, a line of text, a list, or for `ask.seats` and `ask.teams` one line for each name;
- the default beside it, and a button that goes back to it ([DSGN-U](#dsgn-u), "Back to the default");
- where the value comes from, when it is not the file;
- when a change takes effect, if not at once;
- the projects in which something else holds, as on the Flags page.

**What is not shown.** A key can stand in the wrong field. So of any value only what can be no key is shown, and "set, not shown" stands for the rest (`settings_page.py`, `_safe`):

- of an address the scheme, the host and the port, and an … for a path; nothing of one with an `@` in it, or that is written in another way;
- a repository only as `owner/name`;
- an entry of the seats and teams only when it is one;
- nothing that has one of the usual forms of a key (`redact.py`), or 24 letters and digits in a row.

A key that looks like an ordinary word, typed as the name of a model, is shown: nothing tells it apart. What is wrong in a file is said with the name of the setting and what it takes, not with the value. A value that is not shown is not in the field either, and a change that would write "set, not shown" back is refused.

**After a change** the row says "Saved.", and when it counts only later, from when; for a setting that needs a restart, that the running dashboard keeps the value from before. A changed row stays in sight, also when the filter no longer fits it. What was typed and not saved stays when another row is changed. When that setting was changed elsewhere while somebody typed, the save is refused as `changed`.

**Seats and teams.** `ask.seats` and `ask.teams` are put together name by name ([DSGN-K](core-cli-design-settings.md)): the names that come with walter-worker, and the user's. The page shows both and says which are the user's. A change writes only the user's own names into the file. If it wrote what is shown, the shipped seats would stand in the file with today's models, and an update could no longer change them. A shipped name that the user changes becomes one of the user's own, and "back to the default" takes it out of the file.

**When the page cannot change it.** The control is off and a sentence says who decides: "The variable WW_NOTIFY decides this. Take it out of your shell to change it here." The same holds for a variable under `env` in Claude Code's `settings.json` and for the level of [DSGN-X](#dsgn-x): "Only in the terminal: `ww config set dashboard.projects_root <folder>`". On another machine every control is off, with one sentence at the top: "Settings are changed on the machine itself." A project's value does not lock the machine's; it is named beside it.

**Before a dangerous change** the page says in one sentence what follows and offers two buttons, the change by its name ("Send content to DeepSeek") and "Leave it". The terminal does the same. The question belongs to the setting, and the function that writes refuses without the answer (error `confirm`), so no page can forget it. `ww config set` asks at a terminal, and without one it needs `--yes`. The rules stand in `settings_ask.py`. Each compares what every setting of the machine was with what it would be, so it does not matter whether a change comes from a value or from "back to the default", under which an older place can count again. Variables and projects are left out, because they can be gone tomorrow.

| Change | What the sentence says |
|---|---|
| `hooks.feature_gate` off, or a folder added to `hooks.feature_gate_skip` | Sessions may then edit without an active feature. |
| `llm.fallback` on, or from one company to another | What your sessions say is sent to this company when Claude does not answer. |
| `llm.provider` from `off` to `claude` | The stand-in in the cloud may be asked again, if one is set. |
| `llm.timeout` below 30 while `llm.fallback` is on | Claude is given up early, and the text goes to the stand-in. At 1 second this was the case in a trial of the review. |
| `memory.capture`, `hooks.auto_handoff` on | What a session said is sent to the model when it ends, and a handoff goes to your tracker. |
| `tracker.type`, `tracker.project`, when the place changes and is not this machine | Handoffs and tickets go to this repository. `ww` checks that it is private, not whose it is. |
| `ask.team`, `ask.teams`, `ask.seats`, a name taken out of `ask.off` | `ww ask` sends texts to these companies: the names follow. The team `big-group`, for example, asks three more than `claude`. |
| `memory.telemetry` on | The memory library reports its use to its maker. |
| `llm.base_url`, `memory.qdrant_url`, to a new address | Content is sent to this address, and for the first the key too. |
| `llm.keep_claude_env`, either way | Claude is then reached the way your shell says, also through another company; or no longer through your company's own address. |
| `secrets.clean_output` off | A model can then see the values of your keys by accident. |

**The settings, by group.** Column *Who* is explained in DSGN-X: M a browser on this machine or the terminal, T only the terminal. Column *Counts from* says when a change takes effect; an empty cell means at the next use, because `settings.py` reads the file each time. A test compares each row that a running program reads with such a program (TST-BF). It took the restart away from `memory.qdrant_url` and `session.storage.path`, which are read at each use, and found it for `memory.telemetry` and `dashboard.web_dir` only. OpenCode's plugin reads `opencode.enabled` at each call (read in `hook-scripts.ts`, not tried).

| Group | Title | Name | Default | Who | Counts from |
|---|---|---|---|---|---|
| Models | Model for walter-worker's own work | `llm.model` | `haiku` | M | |
| Models | Model of the agents that walter-worker starts | `llm.agent_model` | Claude Code's own | M | |
| Models | How long a model may take (#301) | `llm.timeout` | 120 seconds | M | |
| Models | Cloud models allowed | `llm.provider` | `claude` (allowed) | M | |
| Models | Stand-in when Claude does not answer | `llm.fallback` | off | M | |
| Models | Model of the stand-in | `llm.fallback_model` | the service's own | M | |
| Models | Address of the stand-in | `llm.base_url` | the service's own | T | |
| Models | Key of the stand-in | `llm.auth` | the service's variable | T | |
| Models | Reach Claude the way the shell says | `llm.keep_claude_env` | off | T | |
| Asking other models | Models by a short name | `ask.seats` | five | M | |
| Asking other models | Teams | `ask.teams` | three | M | |
| Asking other models | The team that is used | `ask.team` | `claude` | M | |
| Asking other models | Never ask these | `ask.off` | none | M | |
| Sessions | An edit needs an active feature | `hooks.feature_gate` | on | M | |
| Sessions | Folders without that rule | `hooks.feature_gate_skip` | none | M | |
| Sessions | Where walter-worker steers sessions | `hooks.sdd_scope` | the catalog's projects | M | next session; the rule about edits at once |
| Sessions | Write a handoff at the end | `hooks.auto_handoff` | on | M | |
| Sessions | Tell a session about the others in its folder | `hooks.peers` | on | M | |
| Sessions | Desktop notice when a session waits | `hooks.notify` | on | M | |
| Sessions | walter-worker in OpenCode | `opencode.enabled` | off | M | |
| Sessions | Pull request of the branch in the status line | `statusline.github` | on | M | |
| Sessions | Status line in Claude Code | `statusline` (Claude Code's file) | off | M | next session |
| Memory | Take notes when a session ends | `memory.capture` | on | M | |
| Memory | Show old notes of a feature | `memory.feature_notes` | on | M | next session |
| Memory | Steps before a task becomes a skill | `memory.skill_threshold` | 10 | M | |
| Memory | Report use to mem0 | `memory.telemetry` | off | M | restart |
| Memory | Memory server | `memory.qdrant_url` | none, a folder | T | |
| Skills | Skills that are on or off, one row each | `skills.off` | all on | M | |
| Skills | Skills put before the model each time | `skills.auto_apply` | none | M | next session |
| Skills | Which skill needs which | `skills.rules_file` | none | T | |
| Skills | Folder of the skills | `skills.dir` | `~/.claude/skills` | T | |
| Tracker | Where tickets go | `tracker.type` | `local` | M | |
| Tracker | Repository of the tickets | `tracker.project` | none | M | |
| Dashboard | Name for the login | `dashboard.user` | `coworker` | T | |
| Dashboard | Password | `dashboard.password` | none | T | |
| Dashboard | Folder of the specs' website | `dashboard.web_dir` | in `~/.ww` or the checkout | T | restart |
| Dashboard | Folder of your projects | `dashboard.projects_root` | `~/project` | T | |
| General | Language of what a model writes | `output.language` | that of your messages | M | |
| General | Work or personal machine | `profile` | `work` | M | next update |
| General | Values of keys taken out of what a model sees | `secrets.clean_output` | on | T | |
| General | Behaviors, one row each | `flags` | as today | M | |
| Files | Database, standing rules | `session.storage.path`, `hooks.rules_file` | in `~/.ww` | T | |
| Files | File of the behaviors and skills that are on or off, until IMPL-Y | `skills.flags_file` | in `~/.ww` | T | |
| Files | Kind of storage | `session.storage.type` | `sqlite`, the only one | shown | |
| Files | Checkout that is tested twice a day | `check.tests_checkout` | none | T | `ww service install` |

### DSGN-X

**Who may change what.** This implements PRD-AP.

The dashboard has two protections today. A request that changes something needs the header `X-Coworker-Dashboard`, which a page of another site cannot send. Without a password the server answers only to local names, and beyond the machine a password is required ([web-dashboard ARD-N](../../ui/features/web-dashboard/decision-history/web-dashboard-decision-history.md)). Both held in the trial: a request without the header got 403, one under a foreign name 403, and the question that a browser asks before it sends the header 405. A request with the header and a foreign `Origin` was accepted, because a browser cannot get that far. The change of a setting checks `Origin` as well: when it is there, it must be the scheme, the host and the port that the request itself was sent to. So a page of another server on this machine is refused, and one in a sandbox, whose `Origin` is `null`. The pages of the dashboard may stand in no frame of another site (`Content-Security-Policy: frame-ancestors 'self'`), because a click that is led to a switch there would come from the page itself.

From another machine the page shows the settings and changes nothing, also with the password. On the machine itself every setting has one of two levels (ARD-U):

| Level | From where | Which settings |
|---|---|---|
| M, *machine* | a browser on the machine the sessions run on, the terminal, the command | All that are not level T. The check is `from_this_machine`, which answers to a session use already ([web-dashboard DSGN-DI](../../ui/features/web-dashboard/design/web-dashboard-design-live-answers.md)). |
| T, *terminal* | the terminal dashboard, `ww config set`, the file | They decide who gets in (name and password), where content or a key is sent, which file is read, or whose code is run (`check.tests_checkout`). Every form of a secret belongs here, because the server would open the file or run the command that a browser named. |

The first draft let harmless settings be changed from other machines. The review found nearly none: `ask.team` decides which companies get a text, a low `llm.timeout` sends every text to the stand-in, and `output.language` stands word for word in the prompts of the summaries (tried; the second by the review).

The terminal dashboard sends no request and opens no port, so it counts as the terminal.

**What this does not stop.**

- It protects against a page of another site and against somebody else in the network. A program that runs as the user can call the dashboard with the header (tried: 200), and it can also edit the file, or answer a question with `--yes`. A session of a model with a command tool is such a program, and a model that steers the user's browser is a browser on this machine. A change can at least be seen, by the copies of DSGN-V and the filter for what differs from the default.
- Level T stops a slip and a mistake in the page's own route. It does not stop somebody who controls a browser on this machine: the Live page types an answer into a waiting session (`POST /api/v2/sessions/{id}/answer`), and that answer can be the order to run `ww config set`. Any browser with the password can also approve the draft of a skill and switch a standing rule (`/api/evolution/approve`, `/api/v2/rules`), which steers sessions as well. These routes are not changed here.
- The models that `ww ask` asks have no tools and see no files ([walter-worker-swarm DSGN-U to DSGN-W](../../walter-worker-swarm/design/walter-worker-swarm-design-asking-models.md)). For the model of walter-worker's own work this was not true at `931e1dc2`: `claude -p` puts a file into the request when the text names it as `@path`, and the text is what a session said. The invented key got into the request in all three spellings that were tried, and in none with `CLAUDE_CODE_DISABLE_ATTACHMENTS=1`, which `ww ask` sets already. This is repaired on `master` by itself and not in this plan. No secret goes into `~/.ww/secrets` before that.

**The interface.** The three routes of the Flags page go when Settings is there; the page is delivered by the same server, so no older page calls them.

| Request | Answer |
|---|---|
| `GET /api/v2/settings` | `file`, `problems`, `can_change` (false on another machine), `groups`, `settings` and `pr_mode`. A setting has `name`, `title`, `what`, `group`, `kind`, `choices`, `value`, `default`, `off`, `differs`, `source`, `locked` (a sentence, or empty), `who` (`machine`, `terminal` or `shown`), `counts_from`, `asks`, `overrides` and `command`, and in `says` and `default_says` the words for the value and the default, so that both pages use the same. `ask.seats` and `ask.teams` have `names`, each with whether it is the user's own. A secret has `kept` (`none`, `variable`, `path`, `command`, `hash`, `text`) and `there` in place of `value`: whether its variable leads to a value, and for a command nothing. No command runs to draw the page, because everybody who can open it would start one. Neither the name of a variable that somebody wrote into the file nor the command is in the answer, because a key can stand there by mistake. `hidden` says that a value is not shown (DSGN-W), `resets` that the file sets it, `own` holds the user's own seats or teams, `offers` the skills that can be added, and `note` what makes the setting count for nothing now. |
| `POST /api/v2/settings/{name}` with `value`, `was`, `confirmed` | The same as `GET`, as it stands after the change, and `said`, a sentence for the user. The three are sent as JSON; `was` must be there. `value` left out goes back to the default. An error has `error` and `message`, and `confirm` also `yes`, the name of the button. A setting of level T is refused before anything looks at its value. |

| Error | Code | When | What the page does |
|---|---|---|---|
| `unknown` | 404 | no setting has the name | shows the sentence |
| `level` | 403 | the setting may not be changed from here, or the request does not come from this machine and the dashboard's own page | shows where it can be |
| `busy` | 409 | another program held the lock for 2 seconds | says so and offers to try again |
| `changed` | 409 | the value is no longer `was` | loads again and shows the new value |
| `confirm` | 409 | the change asks and `confirmed` is missing | asks |
| `locked` | 409 | a variable or another program decides | shows who |
| `refused` | 422 | the value cannot be taken | shows the reason and keeps what was typed |
| `damaged` | 409 | the file cannot be read or written, or its link leads nowhere | shows the file and the line |
| `undone` | 409 | the move was undone (DSGN-U) | names `ww config move` |

What the page needs to know about a setting stands in its declaration in `settings.py`, beside the default: `title`, `group`, `who`, `counts_from`, `asks` and `careful`. A new setting without a title or a level fails a test, so no setting can be missing on the page.

### DSGN-Y

**Every model can be chosen.** This implements PRD-AQ.

These are the places in which walter-worker asks a model, read at `9a14b2d1`:

| Work | Model today | Setting |
|---|---|---|
| Summary of a session, notes for later sessions, lessons, handoff, drafts of skills | `haiku`, or `llm.model` | `llm.model`, one for all of them ([DSGN-AC](#dsgn-ac)) |
| The stand-in in the cloud | `deepseek-v4-flash` or `gemini-flash-latest`, fixed (`memory/llm.py`, `FALLBACK_CHAIN`) | `llm.fallback_model` |
| The agents of `ww run` and of the memory comparison (`autoworker/engine.py`, `memory/validate.py`) | whatever Claude Code's own setting says | `llm.agent_model` |
| `ww ask` | seats and teams | `ask.seats`, `ask.teams`, `ask.team` |
| The model that turns notes into numbers for searching | `BAAI/bge-small-en-v1.5`, fixed (`memory/search_model.py`) | none. The stored numbers fit this model only, so a change means building the store anew. The page shows it as fixed, with this reason. It runs on the machine and gets no key. |

For a model's name the page offers those that the list of `ww models` knows for the service, and takes any other name too: the list can be older than the model. `llm.model` goes to the `claude` command and `llm.fallback_model` to the stand-in, so neither can bring a second service in by its name. The judge of the-super-lab chooses its model in its own repository.

### DSGN-AC

**What the first version leaves out.** The lead decided this on 2026-12-28 after the review (ARD-Z); the owner can ask for any of it. Nothing in the design has to be undone to add one.

| Left out | What holds instead | What it would need |
|---|---|---|
| Changing settings from another machine | They can be looked at there | A third level, with a check of each value. By the review only `hooks.peers` and `hooks.notify` do no harm whichever way they stand |
| Taking values of secrets out of what the database already holds | New imports are cleaned ([DSGN-AB](core-cli-design-secrets.md#dsgn-ab)) | A count first, then a command with a copy |
| `dashboard.host` and `dashboard.port` in the file | `--host` and `--port`, the service file | `service.py` and `cli_check.py` read them |
| `llm.jobs`, a model for one kind of work | `llm.model` for all | One object in the settings, and a name for each caller |
| A new name for a project's file | `<project>/.ww/walter-worker.json` | An order by setting among the names |
| Typing a key in the browser | `ww config secret` in the terminal | A field that is never sent back |

## 子问题归属

| 子问题 | 归属 | 依据 |
|---|---|---|
| The file's name, and that there is one page | 人决定 | ARD-Q |
| What moves into the file and what stays outside | AI 查完人决定 | ARD-S, QUES-AO |
| How small the first version is | AI 查完人决定 | ARD-Z, [DSGN-AC](#dsgn-ac) |
| How older programs go on | AI 查 | [DSGN-U](#dsgn-u), tried |
| The options of the plugin | AI 查完人决定 | ARD-T, QUES-AN |
| Which settings can be changed from another machine | AI 查完人决定 | ARD-U, QUES-AM |
| A session that changes the file itself (not asked by the owner) | AI 查 | [DSGN-X](#dsgn-x): it cannot be stopped, only seen |
| A damaged or missing file that switches sending on again (not asked by the owner) | AI 查完人决定 | ARD-AA, [DSGN-V](#dsgn-v) |
| How secrets are kept | AI 查完人决定 | [the part on secrets](core-cli-design-secrets.md), QUES-AK, QUES-AL |

## Open Questions

The feature has one table, in the [entry file](core-cli-design.md#open-questions): QUES-AK to QUES-AO belong to this work.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | First draft: DSGN-T to DSGN-Y (cicidi/walter-worker#302) |
| 0.2.0 | 2026-12-28 | After a review with 22 points: `taken_over`, what counts is gathered, `ww config undo-move`, the default for older programs (DSGN-U); a file that cannot be read asks no model (DSGN-V); no changes from other machines, more questions (DSGN-W, DSGN-X); DSGN-AC added |
| 0.2.1 | 2026-12-28 | Three corrections before the build: `llm.auth` is level T like every secret, and seats and teams are written by the user's own names only (DSGN-W); a file from another machine that has moved brings its list along (DSGN-U) |
| 0.3.0 | 2026-12-28 | DSGN-W and DSGN-X as built by IMPL-V: when a change counts was tried and three rows corrected, what the answer holds, and what of a secret's reference is not told; the PR mode is `auto` by default |
| 0.4.0 | 2026-12-28 | DSGN-V, DSGN-W and DSGN-X as built by IMPL-X, and after the review of the page that shows: what is not shown, no command of a secret runs for the page, what a change says, how the question is found, `Origin` and frames, the fields of the interface |
