---
feature: install-and-uninstall
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-15
---

# Install and Uninstall — Design

How walter-worker meets the [PRD](../prd/install-and-uninstall-prd.md). The reasons for each choice are in the [decision history](../decision-history/install-and-uninstall-decision-history.md); the tasks are in the [impl-plan](../impl-plan/install-and-uninstall-impl-plan.md) and the checks in the [test-plan](../test-plan/install-and-uninstall-test-plan.md). Terms such as harness, hook, plugin, marketplace, uv and LaunchAgent are in the [walter-worker glossary](../../walter-worker/design/walter-worker-design.md#glossary). A code reference with a line number is to commit `44112ad` on `master`, when the package was still in `src/coworker`. This feature succeeds setup-deploy (`docs/features/walter-worker/features/setup-deploy/design/setup-deploy-design.md` at `07fe388`) (ARD-P). DSGN-N to DSGN-R, about `ww check`, are in the part [the health check](install-and-uninstall-design-health-check.md). DSGN-S to DSGN-U, about tmux and `ww setup`, are in the part [setup of the terminal](install-and-uninstall-design-setup.md). DSGN-W to DSGN-Z, about `ww migrate`, are in the part [the data of an older install](install-and-uninstall-design-old-data.md).

## Problem Statement

Installing walter-worker today means cloning the repository, installing the Python package and running a 1,079-line bash script. The script merges hooks into `~/.claude/settings.json`, copies skills into folders for three tools, writes `~/.claude/CLAUDE.md`, and records everything in a manifest so that a 284-line uninstall script can remove it again. Every one of those steps has had bugs. The owner now wants walter-worker on several Linux and macOS machines, with each machine's data staying on that machine.

The research for this feature also found three problems in today's code. Session text goes to DeepSeek and Gemini when Haiku fails and their keys are set. The `[memory]` dependencies are incomplete, so memory breaks on a new machine. The hooks call the system `python3`, which is 3.9 on macOS, and one hook file uses syntax that 3.9 rejects.

## Solution

Claude Code gets walter-worker as Claude Code plugins from one marketplace in the walter-worker repository (ARD-A, ARD-H). Claude Code installs, updates and removes a plugin's hooks and skills by itself, so the bash installer and its manifest are no longer needed. opencode and cursor get one small standalone script (ARD-C). Both put exactly one program at `~/.ww/bin/` (ARD-D). Two plugin options decide the only places data may go besides Anthropic: `tracker_repo` and `cloud_llm` (ARD-E, ARD-G). Uninstalling removes software and keeps `~/.ww/`; `ww purge` removes the data when the user asks (ARD-M).

## User Stories

The stories are in the [PRD](../prd/install-and-uninstall-prd.md#user-stories).

## Implementation Decisions

The decisions are ARD-A to ARD-AM in the [decision history](../decision-history/install-and-uninstall-decision-history.md). The clauses below state how each one behaves.

## Design

### DSGN-A Marketplace and plugins

Every source outside this repository is a full `https://` address. The short form `owner/repo` is cloned over SSH, which fails on a machine without an SSH key for GitHub (tried 2026-12-27 with SSH switched off: none of three plugins could be installed; with the address all three could).

The walter-worker repository holds `.claude-plugin/marketplace.json`, which lists six plugins (ARD-H, ARD-J, ARD-W, ARD-AM, PRD-A, PRD-M):

| Plugin | Source | Skill folders | Installed |
|---|---|---|---|
| `walter-worker` | the walter-worker repository root | `skills/` | by the user |
| `the-super-lab` | the the-super-lab repository root | `skills/` | automatically, as a dependency of `walter-worker` |
| `mattpocock-skills` | the `import-skills/` folder of the-super-lab | that folder: the skills imported from `mattpocock/skills` | automatically, as a dependency of `walter-worker` |
| `blader-humanizer`, `op7418-humanizer-zh` | the same folder | one skill each, imported from `blader/humanizer` and `op7418/Humanizer-zh` | the same way |
| `the-super-lab-personal` | the `personal-skills/` folder of the-super-lab | that folder | only when the user installs it |

The `walter-worker` plugin also holds the hooks, the option schema and the session-start program (DSGN-B). No plugin declares a `version`, so each commit on `master` is a new plugin version (ARD-I). Skills are called with the plugin name as a prefix, for example `/the-super-lab:spec-write`. Claude Code copies only the plugin's own folder into its cache, so a skill that today points to another file of the repository by a relative path must point to it through `${CLAUDE_PLUGIN_ROOT}` instead (review finding R1).

A plugin rooted at a repository root always loads that repository's `skills/` folder, whatever its `skills` list says. The imported and the personal skills are therefore each rooted at their own folder (ARD-W).
The imported plugins share `import-skills/`, and each names its own skill folders (ARD-AM).
An imported skill carries the name of the repository it came from, for example `/mattpocock-skills:wayfinder`. The naming rule is the-super-lab's: skill-factory design, DSGN-BE.
A skill cannot point at a file of another plugin by path, because each plugin is copied on its own; it names the other skill instead.

Each plugin is taken from the branch `master` of its repository (PRD-AZ).

### DSGN-B One program per machine

**Layout.** Everything walter-worker installs lives under `~/.ww/`, so that purge can remove all of it:

| Path | Holds |
|---|---|
| `~/.ww/tools/<build>/` | one built environment of `ww`, named by its build key |
| `~/.ww/bin/ww`, `~/.ww/bin/coworker` (the older name), `~/.ww/bin/python` | links to the program and the Python of the current build; the Python link points to a two-line wrapper in the build that runs the build's Python, because a link straight to a virtual environment's Python starts it outside that environment. The program `ww` itself begins with `-I`, so Python follows neither `PYTHONPATH` nor the current folder. Beside it the installer writes `ww-codex`, the launcher that the rule for Codex names, for the same build, and both before it links `ww` to a new build ([walter-worker-swarm DSGN-AB](../../walter-worker-swarm/design/walter-worker-swarm-design-asking-models.md#dsgn-ab)) |
| `~/.ww/python/`, `~/.ww/cache/uv/` | the Python that uv downloads and uv's download cache (`UV_PYTHON_INSTALL_DIR`, `UV_CACHE_DIR`) |
| `~/.ww/build.json` | the current build key, the source it was built from, and the walter-worker commit when known |
| `~/.local/bin/ww`, `~/.local/bin/coworker` | links to the same names in `~/.ww/bin/`, so terminals, cron and opencode find it (ARD-R); `ww` is the short name of the same program (analytics-dashboard ARD-DK) |

**Build key.** The build key is a hash of `pyproject.toml` and the `src/` tree (without `__pycache__`, `*.pyc` and `*.egg-info`). A commit that changes only documents or tests does not cause a rebuild.

**Who installs it.** One installer program in the walter-worker repository does every build: `setup/coworker-installer.sh` finds uv and runs `src/ww/installer.py` (standard library only) with a Python 3.11 or later from uv; the top of that file defines its calls and its output. The `walter-worker` plugin runs it at session start, and the opencode/cursor script runs it on `install` and `update`. The installer installs the tool when `~/.ww/bin/coworker` is missing or leads to a build that lost its program or its Python, and rebuilds when the build key differs, with these rules:

- It takes a file lock (`~/.ww/install.lock`) and checks the build key again after taking it, so two sessions that start together build once.
- It builds into a new `tools/<build>/` folder and switches the links only after the build succeeds; on failure the old build keeps working, and nothing is written to `build.json`. A run that was stopped after switching the links but before writing `build.json` is completed by the next one. When a folder or file cannot be written, the installer reports the status `failed` with the reason. When a link in `~/.local/bin/` cannot be made, it only shows a message.
- It keeps the previous build until the next successful build, so running hooks and the dashboard never lose their files.
- The plugin side runs only when a session starts fresh (the `startup` case of SessionStart), not on resume, clear or compact. For Claude Code, it reads the version currently installed from `~/.claude/plugins/installed_plugins.json`. For Codex, it uses the session's plugin checkout under the Codex plugin cache and reads that checkout's Git commit. The ancestry check below prevents an old session from putting an old build back.
- The script side rebuilds on `update` only when the build key changed and the fetched commit is not older than the one in `build.json` (`git merge-base --is-ancestor`; when git cannot tell, it rebuilds). Automatic plugin startup replaces a working build only when Git proves the installed commit is a strict ancestor of the candidate. For a Claude plugin export, the local marketplace can supply the history. If local history proves the candidate is older, startup keeps the current build without fetching or warning. When the marketplace is shallow and local history is inconclusive, the installer fetches the installed plugin's commit from the marketplace origin into a temporary repository, with a 15-second fetch timeout. The marketplace may already be at a later commit. The marketplace and the prior build's checkout keep their existing history. If verification fails, the working build stays in place and the hook gives the explicit install command. The installer checks again under the lock.
- Older hooks skip replacement only for a truthy `editable` field. Managed builds store `"managed"` there. Current readers translate that value to false and still recognize true editable installs. Legacy tools may report a managed build as editable and skip script updates.
- If Codex reports “Status line unavailable” after a downgrade, update both plugin caches, run `ww self-install /path/to/current/walter-worker` from a trusted checkout containing the footer, then restart Codex. Use the same explicit command for an upgrade when neither cache has the Git history to verify it.
- A development install, made with `ww self-install --editable <checkout>`, is marked in `build.json`; neither the plugin nor the script then rebuilds over it (review finding R16). Its build folder is named by the build key and the checkout, so a second checkout with the same content, such as a new worktree, replaces the first. `ww self-install <checkout>` without `--editable` makes a normal build, which ends the development install.

**How hooks call it.** Hooks call `~/.ww/bin/ww`, or `coworker` in the same folder when the build is older than the name `ww`, and every Python step in a hook, including the `python3` calls inside the shell hooks, uses `~/.ww/bin/python`. That Python is 3.11 or later on every system, which also fixes the macOS problem in the Problem Statement. The shell hooks find both in `src/ww/analytics/hooks/common.sh`; a `ww` or `coworker` on the `PATH` is never called, and only the Python has a substitute, the system `python3` (PRD-Z). While there is no such program at all, every hook other than SessionStart exits at once without output. A SessionStart that is not fresh then tells the user that the program is not built and that a new session builds it. The plugin's `hooks/hooks.json` runs each shell hook as `bash "${CLAUDE_PLUGIN_ROOT}/…"`, so a script needs no executable bit.

**First install time.** A first build took 2.5 s to 12 s and a rebuild 0.7 s on Linux; the check before a build takes under 1 ms ([CLI research](../raw/research/cli-with-plugin.md)). The session-start program does the build first and then the rest of its work, so other hooks do not run against a half-built tool. It is `hooks/session-start.sh`: it runs `setup/coworker-installer.sh plugin` with the SessionStart payload, then `on-session-start.sh`, and prints one JSON object whose `systemMessage` has the installer's message first. With no program after the installer ran (no uv, or a first build that failed), it prints only the installer's message. Its timeout is 180 s, for a first build that also downloads Python on a slow network.

**Without uv.** uv is a prerequisite (ARD-T). The installer looks for it on the PATH and in `~/.local/bin`, `~/.cargo/bin` and `/opt/homebrew/bin`; with none found, it shows the one-line install command and the hooks do nothing else.

**Dependencies.** The `[memory]` extra in `pyproject.toml` declares `fastembed` and `graphifyy` (the PyPI name of graphify); without them memory fails on a new machine ([CLI research](../raw/research/cli-with-plugin.md), section F5). An install without the extra still starts the dashboard: `openai`, which only the cloud model needs, is imported only when it is installed (`tests/python/test_plugin_packaging.py` `test_the_dashboard_starts_in_an_install_without_the_memory_extra`; the CI job `wheel-smoke`).

**Shadowing.** When `~/.local/bin/coworker` is a real file, usually an old pip install, it is left alone and the user is told to delete it at every fresh session until it is gone (ARD-R). A link there that points elsewhere is treated the same way: it is the user's, so it is left and the message names where it points (DSGN-L). The link is created only when nothing is at that path. The link `ww` follows the same rule; if a file of another program is there, it is left alone, and `coworker` works as before.

### DSGN-C Options and messages

The `walter-worker` plugin declares two options in `plugin.json` under `userConfig`, the plugin's list of user settings ([plugin research](../raw/research/plugin-capabilities.md) §2):

| Option | Type | Default | Meaning |
|---|---|---|---|
| `tracker_repo` | text, optional | empty | `owner/repo` of the user's private GitHub tracker (DSGN-E) |
| `cloud_llm` | one of `off`, `deepseek`, `gemini` | `off` | which cloud model may be used when Haiku is not available (DSGN-D) |

Claude Code passes option values only to hooks, as environment variables named `CLAUDE_PLUGIN_OPTION_<KEY>`. At every session start the hook writes both values into the `options:` section of `~/.ww/coworker.yaml`. Every other part of walter-worker, including commands typed in a terminal, the dashboard, scheduled jobs and the scripts in `scripts/`, reads only that file. On a machine without Claude Code, the opencode/cursor script asks for the two values at install and writes the same section. A missing value counts as `off` and empty. `cloud_llm` lists its three values in the option's `options` field, which Claude Code shows as a picker and checks; that field needs Claude Code v2.1.271 or later ([manifest reference](https://code.claude.com/docs/en/plugins-reference#limit-a-field-to-fixed-options)). `claude plugin install --config tracker_repo=` with an empty value is refused, so an empty tracker is set by leaving the flag out.

**First-session message (ARD-Q, PRD-P).** The first time the plugin's session start runs on a machine, it shows the user one message, through the hook's `systemMessage` field (text shown to the user rather than to the model). The message names both options and the command `/plugin configure walter-worker@walter-worker`. It says that the tracker repository must be private and that without one the tracker stays in a local folder. It also says that turning `cloud_llm` on sends session content to DeepSeek or Gemini whenever Haiku is unavailable. A marker file in `~/.ww/` keeps it from showing again. Every other message meant for the user (missing uv, old install, public repository, Qdrant steps) uses `systemMessage` too, because plain hook output goes to the model and is not shown.

**Codex.** It has no plugin options, so its hooks carry none of the two variables. They carry `CLAUDE_PLUGIN_ROOT`, though, by which a missing option was taken for one the user had cleared, and a session of Codex would have set both back to their defaults. Codex also sets `PLUGIN_ROOT`, which Claude Code does not: with it nothing is copied, and the first-session message names `ww config set` in place of `/plugin configure`.

### DSGN-D Where data may go

After this feature, each outbound path found by the [outbound research](../raw/research/outbound-data-paths.md) behaves as follows:

| Path | Today (`44112ad`) | After |
|---|---|---|
| Memory extraction at session end (`src/coworker/memory/capture.py:299`) | Haiku, then DeepSeek, then Gemini when their keys are set | Haiku; the model named in `cloud_llm` only when it is not `off` |
| mem0's own model setting (`src/coworker/memory/mem0_client.py:50-52`) | DeepSeek by default | the same rule; when no model is allowed, mem0 is run without its model step |
| Session summary at session end (`src/coworker/analytics/outcome.py:219`) | Haiku, then DeepSeek | the same rule |
| Handoff summary at session start and end (`src/ww/handoff.py`) | model chain, then posted to the tracker | the same model rule; posted only to the tracker DSGN-E allows |
| Dashboard summary button, `knowledge` commands and skill, `memory train` | model chain | the same rule |
| `autoworker` and `memory validate` (`src/coworker/autoworker/engine.py:48`, `src/coworker/memory/validate.py:30`) | `claude -p` with the full environment, which a proxy setting can route to another provider | the variables that route `claude` elsewhere are removed, as `llm.py:261-265` already does |
| `scripts/decision_extractor.py`, `scripts/gap_filler.py` | DeepSeek directly | Haiku by default; DeepSeek only when `cloud_llm` is `deepseek`. The scripts are gone since 2026-12-26 (walter-worker QUES-E) |
| `scripts/polish-loop-driver.sh` | the repository to Z.ai's GLM model through opencode | stops with a message unless `cloud_llm` is `zai`; the user sets up the Z.ai key in opencode (ARD-U). The script is gone since 2026-12-26 (walter-worker QUES-E), and `zai` is no longer a value of `cloud_llm`: a stored one counts as `off` |
| Embedding model download (fastembed) | to `/tmp/fastembed_cache`, again after every reboot | once, to `~/.ww/models/`; no user data is sent |

**When Haiku fails** and `cloud_llm` is `off` (ARD-F): the job is written to `~/.ww/llm-queue/` and retried at the next session start or end. After three failed attempts it is dropped and one line is written to the log. When the model itself does not answer, the run ends at that job, the job goes to the back of the queue, and this counts as a failed attempt at most once a day (ARD-AK). A run starts no job after five minutes (`RUN_SECONDS` in `src/ww/llm_queue.py`); the others wait for the next run. A job file that cannot be used is dropped with a log line, and the next one runs. The dashboard shows how many jobs are waiting. The same holds when no cloud model can stand in because the key of the named model is not set. Only jobs that can be redone later wait in the queue: memory extraction, also that of a session of `memory train` (memory-platform DSGN-J), the session summary and the handoff, each as one JSON file (kind, payload, attempts, created). `ww llm-queue retry` does the retry and says how many jobs still wait; the session hooks run it in the background only when a job file exists, at the end of a session after that session's own work and only for jobs that waited before it, and it writes to `~/.ww/logs/llm-queue.log`. Instead of queueing, the dashboard button and the `knowledge` commands say that the model is not available. As before, the existing handoff sweep at session start also picks up a handoff that failed.

Summary jobs also carry a `revision` that changes each time the session is queued. A retry removes or updates only the revision it processed. The job can stay queued after a successful model response when newer summary input is due or the session was queued again.

**How long the hook can take.** With `llm.timeout` at 120 seconds, the retry ends after 17 minutes at most: five minutes, and one last handoff job of one feature (two questions, three tries each). The session's own work comes before it: capture ten minutes, up to four summaries of two minutes each, and twelve minutes for the handoff of each feature. These are upper limits calculated from the code, for a model that uses its whole time at every try. A higher `llm.timeout` raises them.

**Without the `claude` command** (an opencode-only machine): Haiku is never available. When `cloud_llm` is `off` (or allows no model whose key is set), model features are switched off rather than queued, and the opencode script's install message says so (review finding R14).

### DSGN-E Tracker

Where tracker items go is decided in this order (ARD-G, PRD-I):

| Condition | Where items go |
|---|---|
| The project's `CLAUDE.local.md` has its own `tracker:` line | where that line says, as today |
| Else `~/.claude/CLAUDE.md` has a `tracker:` line | where that line says, as today (the owner's existing machines name their tracker there) |
| `tracker_repo` is set, the repository is private, and `gh` is logged in | GitHub issues in that repository |
| `tracker_repo` is set but the repository is public, or its visibility cannot be read | the local folder; the user is told that a public repository is refused |
| `tracker_repo` is set but `gh` is not logged in | the local folder for this session; the user is told, and the items stay local |
| `tracker_repo` is empty | the local folder |

A `tracker:` line takes `github` (the checkout's own repository, from `gh repo view`), `github:<owner>/<repo>`, `jira` or `local`; a comment may follow after ` #`. A line with nothing after the colon is treated as if it were missing, and so is one in an HTML comment or a code block. `ww tracker resolve [--project <dir>]` takes any folder of a checkout and prints the decision as one JSON object, `{"kind", "repo", "path", "host_label", "source", "message"}`, for the skills; `source` is `project`, `global-claude-md`, `option` or `default`. When the answer is local by default, no `gh` command runs. The SessionStart hook shows `message` to the user through `systemMessage`.

**GitHub.** Every item a machine creates carries the label `host:<machine name>`, created when missing, and queries filter by both `feature:<f>` and that label. Each machine therefore has its own main issue for a feature. Issues that carry no `host:` label at all, made before this feature, are still found by every machine, so existing planning maps keep working; issues with another machine's `host:` label are not. When the visibility check finds a repository private, that result is kept in `~/.ww/tracker-visibility.json` for a day, so a session start does not always wait on the network. After a public or unreadable result the check is made again next time, so a repository made private is used at once. As before, a handoff hook also checks the visibility of a repository named by a `tracker:` line, and writes nothing to a repository that is not private.

**Machine name.** It is stored in `~/.ww/machine.yaml` with a random machine id. The name defaults to `scutil --get LocalHostName` on macOS and to the hostname on Linux, and the user may change it. A stored name stays the same when the network changes the Mac's hostname (review finding R20).

**Local folder.** `~/.ww/tracker/<feature>/` holds `map.md` (the feature's planning map) and one `issues/NN-<slug>.md` file per open question or work ticket. This is the layout wayfinder already uses for offline work, moved from each repository's `.scratch/` folder to this one place; the-super-lab's wayfinder and spec-ticket change to match (IMPL-J). A handoff is appended to `map.md` as a `## Handoff` block, just as it would be posted as a comment on the map issue, and `ww handoff show` reads the last one from there. With a local tracker the handoff code runs no `gh` command at all, so it does not look up open pull requests either. spec-ticket's local tickets keep their own file names (`_feature.md`, `IMPL-X-<slug>.md`) in the same `issues/` folder, because the file name is how spec-ticket finds a ticket.

### DSGN-F CLAUDE.md files

walter-worker writes no `CLAUDE.md` file (PRD-L, ARD-K). `ww` writes only marked blocks in a project's `CLAUDE.local.md`, such as `<!-- FEATURE:<name> START -->`, and may create that file when it is missing. Two things change from today:

- The STATIC block that `ww project sync` writes into the project `CLAUDE.md` (`src/coworker/adapters/claude.py:366-378`) moves into `CLAUDE.local.md`.
- `ww init` stops writing `CLAUDE.md` (`src/coworker/cli.py:268-281`).

The global rules template stays in the repository as a reference file that a user may copy by hand; `ww upgrade` no longer merges it.

Planned: the private file becomes `AGENTS.local.md`, and `ww upgrade` moves it ([walter-worker DSGN-T](../../walter-worker/design/walter-worker-design-project-files.md#dsgn-t)). The uninstaller will say where these files are ([DSGN-V](../../walter-worker/design/walter-worker-design-project-files.md#dsgn-v)).

### DSGN-G Install, update, uninstall, purge and services

**Claude Code** (ARD-B, ARD-S):

| Action | The one step | What happens |
|---|---|---|
| Install | `claude plugin marketplace add cicidi/walter-worker`, then `claude plugin install walter-worker@walter-worker`, or `/plugin install` in a session | `walter-worker`, `the-super-lab` and the imported skills are installed; the first session start builds `ww` (DSGN-B), checks for an old install (DSGN-H), shows the first-session message (DSGN-C) and, when the user wants the Qdrant server, the manual steps (DSGN-I) |
| Update | none with automatic updates on, otherwise `claude plugin update walter-worker@walter-worker` | the next fresh session rebuilds `ww` when its build key changed and restarts the dashboard service |
| Uninstall | `claude plugin uninstall walter-worker@walter-worker --prune -y` | Claude Code removes `walter-worker`, its dependencies (`the-super-lab` and the imported skills) and the plugin's data folder; `~/.ww/` stays |

Automatic updates are off by default for third-party marketplaces and are turned on in `/plugin` under Marketplaces ([plugin research](../raw/research/plugin-capabilities.md) §4).

**Codex**, tried with version 0.154.0, installs the same plugin from the same marketplace:

| Action | The one step |
|---|---|
| Install | `codex plugin marketplace add cicidi/walter-worker`, then `codex plugin add walter-worker@walter-worker` |
| Allow the hooks | `/hooks` in a session; Codex runs no hook of a plugin that the user has not trusted |
| Update | `codex plugin marketplace upgrade walter-worker` |
| Uninstall | `codex plugin remove walter-worker@walter-worker` |

Its hooks build `ww` as those of Claude Code do. The other plugins of the marketplace are not installed with it.

**opencode and cursor** (ARD-C): one script with `install`, `update` and `uninstall`.

- **Install** clones walter-worker and the-super-lab from `master` into `~/.ww/src/`, runs the installer (DSGN-B), asks for the two options when there is no Claude Code plugin (DSGN-C), links the walter-worker skills and the the-super-lab `skills/` and `import-skills/` into `~/.config/opencode/skills/` and `~/.cursor/skills/` (personal skills only on request), and registers walter-worker's opencode plugin in opencode's `config.json` (today's logic: `setup/install.sh:763-786`; the file is created when it is missing). Running the script is itself the user's choice, so the user no longer sets the old `opencode.enabled` switch by hand: install sets it to `true` when opencode is present, and uninstall sets it to `false`. The plugin holds the feature gate and the PR mode in opencode and gives a session its context (walter-worker DSGN-N); it runs the scripts of the clone, so an update brings both. A skill folder that is already there and is not the script's own link (an old install copied skills) is left alone and named in the output. A folder of standards that skills read is linked too: it is enough that the folder holds any `.md` file. An entry that an earlier checkout left in `config.json` is dropped first.
- **Update** pulls both clones, runs the installer, and refreshes the links: new skills are linked, links to skills that are gone are removed, and personal skills stay linked when they were.
- **Uninstall** removes the links that point into `~/.ww/src/`, the `config.json` entry and the two clones in `~/.ww/src/`, and leaves the rest of `~/.ww/`. A clone that holds something of the user's own is kept. The script then lists what it found and gives the command that deletes the clone. These count: a changed file; a file that is not in git, also an ignored one such as `CLAUDE.local.md`; a file that git was told not to watch (`skip-worktree`, `assume-unchanged`); a commit that is on no remote branch, also one that only the reflog or a worktree still holds; a stash; a hook; and another worktree that uses the clone. What Python and Node.js leave there does not count: `build/`, `*.egg-info/`, `__pycache__/`, `node_modules/`. Four things are deleted without a word: a commit that only a tag of the user's own holds, because origin has such tags too and telling them apart needs the network; settings in `.git/config`; the list in `.git/info/exclude`; and commits that nothing in git names any more. A clone that git cannot read is kept too, and so is anything else that lies in `~/.ww/src/`. When a folder is a link, only the link is removed. The exit code is 0 in these cases, because the tools no longer use walter-worker. `ww purge` goes on refusing while the clone of walter-worker is there.

The script is `setup/opencode-cursor.sh` (POSIX `sh`, so the same on Linux and macOS). It needs no checkout:

| Action | The one step |
|---|---|
| Install | `curl -fsSL https://raw.githubusercontent.com/cicidi/walter-worker/master/setup/opencode-cursor.sh \| sh -s -- install` (add `--personal` for personal skills; `--tracker-repo` and `--cloud-llm` answer the two questions without a terminal) |
| Update | `curl -fsSL https://raw.githubusercontent.com/cicidi/walter-worker/master/setup/opencode-cursor.sh \| sh -s -- update` |
| Uninstall | `curl -fsSL https://raw.githubusercontent.com/cicidi/walter-worker/master/setup/opencode-cursor.sh \| sh -s -- uninstall` |

The three commands are the same on every machine, because the script finds the folder itself. `install` also prints the two others with the path of the clone.

**Services** (ARD-S): `ww service install`, `restart` and `remove` manage the dashboard and the scheduled `ww check`; `ww service status` shows whether each is installed and running. With `--dry-run`, `install` names each file it would write, as new, changed or the same, and `remove` each file it would delete; neither writes a file or calls systemd or launchd. When systemd cannot be reached, as over some ssh sessions, `remove` still deletes the files, then says that the services keep running until the user logs out or restarts, and exits 1; `ww purge` reports the same. On Linux they are a systemd user unit and a systemd timer (`walter-worker-dashboard.service`, `walter-worker-check.service` and `.timer` in `~/.config/systemd/user/`); on macOS they are LaunchAgents (`com.walter-worker.dashboard`, `com.walter-worker.check` in `~/Library/LaunchAgents/`). Both run `~/.ww/bin/ww`: the dashboard on `127.0.0.1:8099`, restarted when it fails, and `ww check` every 30 minutes, as the hand-made cron line did. Logs go to `~/.ww/logs/`. The services get the `PATH`, `WW_QDRANT_URL`, `CLAUDE_CONFIG_DIR` and `XDG_DATA_HOME` of the shell that ran `install`, and no secret. One kind of entry is left out of that `PATH`: a folder directly inside a folder named `rm-guard`. A shell of a Claude Code session has `~/.claude/rm-guard/<hash>` first on its `PATH`; it holds one program, a stand-in for `rm` that guards an agent's shell commands (its own first lines say so; read on 2026-12-25). An install run from such a session wrote that folder into the units, so the stand-in came before the real `rm` for the dashboard, the checks and the test run (`src/ww/service.py` `_path_for_services`, `tests/python/test_service.py`). `install` names a hand-made `coworker-dashboard.service` or `ww check` cron line it finds, so that the user can remove it. `restart` does nothing when no service is installed. A rebuild restarts the dashboard.

**A machine that slept.** No timer runs while the machine sleeps, so an old result alone does not mean that the check stopped. `ww check` writes into each result how long the machine had been awake since it started (`awake`, from a clock that stands still during sleep on Linux and on macOS). The session-start hook says that the check "has not run since" a time only when the machine has been awake since that result for longer than the check may be late: 2 hours for the quick checks, 36 hours for the test run. For a result from before the last start, or one without the clock, it counts the time awake since the start. Read from `src/ww/cli_check.py` and `src/ww/analytics/hooks/on-session-start.sh`; the cases are in `tests/hooks/on-session-start.bats`. On this Linux machine the clocks showed 224.3 hours since the start and 21.7 hours awake on 2026-12-25; the clock was not checked on a Mac.

**The test run** (ARD-Y). An installed package has no test suite, so `ww service install` schedules the lint and the tests only on a machine whose setting `check.tests_checkout` (core-cli DSGN-K) names a walter-worker source checkout: `ww config set check.tests_checkout <folder>`, then `ww service install`. It adds `walter-worker-tests.service` and `.timer` on Linux and `com.walter-worker.tests` on macOS, which run `ww check --tests` at 06:15 and 18:15 and write to the same log. `ww service status` then has a third line, `tests`. When the setting has been cleared, an install removes these files and the last result, `~/.ww/status/harness-tests.json`; otherwise the session-start hook would take the old result for a test run that stopped. A setting that names a folder without `tests/` fails the install before anything is written.

When the package itself runs from a source checkout, as on a developer's editable install, `ww check --tests` tests that checkout; otherwise it tests the named one. It runs `ruff check src tests` and `pytest tests` there and writes counts and a verdict, never the output. It uses its own Python when that has pytest and ruff. Otherwise `uv` (ARD-T) starts them: `uv run --no-project --with-editable ".[test]"` for pytest and `uv run --no-project --with ruff==<the version .github/workflows/ci.yml pins>` for ruff, which leaves no file in the checkout. Without `uv` the result is a failure that says so. The checkout is tested as it stands, with whatever branch and uncommitted changes it has; the result names the commit. The code is `src/ww/cli_check.py` and `src/ww/service.py`; the cases are in `tests/python/test_cli_check.py` and `tests/python/test_service.py`. Not tested: a real launchd.

**Purge** (ARD-M, PRD-G): `ww purge` refuses to run while a walter-worker plugin or the opencode/cursor script is still installed, and names the uninstall commands; otherwise the next session start would rebuild what it deleted. It then lists, with sizes, everything it will delete: the link `~/.coworker` to our folder, all of `~/.ww/` (including the tool, the local tracker, backups, `.env` with any API keys, and the Qdrant data), the `~/.local/bin/ww` and `~/.local/bin/coworker` links, the services, and the walter-worker blocks in the `CLAUDE.local.md` of every project in the project catalog. It deletes only after the user confirms; nothing is deleted on any other answer. It says that issues already posted to GitHub are not deleted, and reminds the user to remove a hand-installed Qdrant program. The setup-deploy lesson that an uninstall once deleted `.env` unasked is why `.env` is never touched outside a confirmed purge (ARD-P).

As built (`src/ww/purge.py`, `src/ww/cli_purge.py`): the user confirms by typing `yes` at a terminal; piped input, end of input or any other answer deletes nothing, and there is no flag that skips the question. `ww purge --dry-run` only lists. The projects covered are each catalogued project and its git worktrees; the blocks removed are the ones walter-worker writes (`FEATURE`, the older `WW-FEATURE` and `INITIATIVE`, `COWORKER:STATIC`, `COWORKER:RULES`, `MEMORY`, `WRONG-HISTORY`), each only when it has its own END marker and no second START comes before that marker, and the rest of the file stays byte for byte; the file itself is kept. `~/.local/bin/coworker` is deleted only when it is a link to `~/.ww/bin/coworker`, and `~/.local/bin/ww` under the same rule. With `walter-worker` installed only its uninstall command is named, because `--prune` also removes `the-super-lab`. Purge refuses, deleting nothing, when the catalog or one project in it cannot be read (core-cli DSGN-E), or when `~/.ww` is a link to the home folder or above it. It refuses in the same way when a project's `CLAUDE.local.md` cannot be read, because the block would stay and the file that says where it is would be gone, and when Claude Code's `installed_plugins.json` or `settings.json` is there and cannot be read, because it may say that walter-worker is still in use. While `settings.json` calls hooks of the old install from before the plugins, purge names the command that removes them. The list ends with what purge does not reach: a project folder or worktree that is not there, for example on a disk that is not mounted, the worktrees of a repository that git cannot read, and a block without an END marker of its own. It deletes in this order: services, blocks, link, `~/.ww/` last, and it imports nothing after that, since it usually runs from `~/.ww/bin/coworker`. The closing note also names a hand-made `coworker-qdrant.service`, `coworker-dashboard.service` or `ww check` cron line when one is present.

**Versions** (PRD-BA): `ww status --versions` prints the commit and the build key of the current build, then the version of each installed plugin of the marketplace walter-worker, and nothing else.

This clause covers PRD-AW, PRD-AX, PRD-AY, PRD-BA.

### DSGN-H Moving from the old install

At session start the `walter-worker` plugin treats a machine as having the old install when `~/.coworker/install-manifest.json` exists, or when `~/.claude/settings.json` still has a hook whose command contains `/.coworker/analytics/hooks/` or starts with `coworker ` (ARD-L, PRD-N). While that is true, the plugin's hooks do nothing except show one message that gives:

- the full path of the old uninstall script, `${CLAUDE_PLUGIN_ROOT}/setup/uninstall.sh`. Its `--restore-pristine` option is still accepted but restores nothing: the snapshot it copied back already held other tools' hooks and discarded later edits (`tests/setup/test_uninstall.bats`);
- the old copies of skills left in `~/.claude/commands/`, to delete by hand; `init.md` there hides Claude Code's own `/init` (`src/ww/migrate.py` `old_command_files`);
- the instruction to delete an old real file at `~/.local/bin/coworker` (DSGN-B);
- the instruction to run `ww service install` to replace hand-made dashboard units and cron lines.

`setup/uninstall.sh` stays one more release. It is changed to remove old hooks by their command pattern when the manifest is missing or has no schema version, instead of telling the user to run `install.sh`, which no longer exists. `ww check` learns to find the plugin's hooks through `installed_plugins.json` (`src/coworker/cli_check.py:34,85`). The status-line helper moves from `~/.coworker/analytics/hooks/status_line.py` to a `ww statusline` command, and the message tells the user to update their status-line setting. The `walter-worker-upgrade` skill is removed; plugin updates replace it. After the move, `setup/install.sh` and `setup/update.sh` are deleted.

As built (`src/ww/migrate.py`, `src/ww/cli_migrate.py`, `hooks/session-start.sh`, `setup/uninstall.sh`): `ww migrate check` prints `{"old": true|false, "message": "..."}`; the check only reads files, and `settings.json` is the one under `CLAUDE_CONFIG_DIR` when that is set. While the old install is there, the session-start hook writes `~/.ww/old-install-present`; `common.sh` and the inline `on-correction.py` hook of `hooks/hooks.json` exit at once when it exists, except the old install's own copies under `~/.coworker/`, which keep running from `settings.json`. The session-start hook clears the file at the first session that finds no old install. The message is shown at each fresh session (source `startup`), not on resume, clear or compact; a failed build's message comes first. A program too old to know `migrate check` gives no answer; the hook then counts the manifest, or a hook path in `~/.coworker/analytics/hooks/`, as the old install and shows a short message with the uninstall command. Beside the three items above, the message names only what is on the machine: the status line when its setting, or the script it runs, calls `~/.coworker/analytics/hooks/status_line.py` (change it to `ww statusline`); skill folders in `~/.claude/skills/`, `~/.cursor/skills/` and `~/.config/opencode/skills/{walter-worker,the-super-lab,the-super-lab-personal}/` that have the name of a skill the three plugins provide (those the manifest claims are left to `uninstall.sh`, the rest are listed for the user to delete; nothing deletes them unasked); and, always, that SDD steering now applies only to catalog projects unless the user adds `sdd_scope: all` (DSGN-L). `ww statusline` runs `status_line.py` itself, with the same input and arguments; like that script it prints nothing.

`uninstall.sh` without a manifest, or with one that has no schema version, removes no file: after a typed `y` it backs up `settings.json`, removes only the hooks whose command contains `/.coworker/analytics/hooks/` or starts with `coworker ` (the rule of the check, run from `migrate.py`), rewrites the file only when one was removed, moves a schema-less manifest into the backup folder so the plugin stops seeing the old install, and lists what to check by hand. `--restore-pristine` is not used there. With a schema-2 manifest it removes the files the manifest lists. It uses the same function to remove the hooks above and those the manifest names, so no hook that the check counts survives it. It ends with the same by-hand list. In both cases a `settings.json` that cannot be read as JSON stops it before anything is removed, and what the user wrote in that file stays as written. `ww check` counts the plugin's hooks from `hooks/hooks.json` in the walter-worker `installPath` of `installed_plugins.json`, and fails when a script they name is missing.

### DSGN-I macOS

From the [macOS research](../raw/research/macos-gaps.md), which was written before anything ran on a Mac (what ran since is in TST-B):

| Gap | Handling |
|---|---|
| macOS ships Python 3.9; the package needs 3.11 or later (`pyproject.toml:10`) | uv installs a suitable Python into `~/.ww/python/` (DSGN-B) |
| Hooks call the system `python3`; `src/coworker/analytics/hooks/on-correction.py:43` uses syntax 3.9 rejects | every hook uses `~/.ww/bin/python` (DSGN-B) |
| The dashboard is kept running only by a systemd unit | `ww service` uses a LaunchAgent on macOS (DSGN-G) |
| Qdrant has no macOS service and listens on all interfaces by default | optional, by hand; `ww memory qdrant-steps` prints the steps for the system it runs on (`src/ww/qdrant_steps.py`); they set `QDRANT__SERVICE__HOST=127.0.0.1`, publish Docker ports on `127.0.0.1` only and keep the data in `~/.ww/memory/qdrant-server/` (PRD-O) |
| macOS has no `setsid` command, which the session-end hook uses to keep its work running after the hook returns | the hook starts its work with `~/.ww/bin/python -m ww.detach`, which forks and calls `os.setsid()`; the `setsid` command, then `nohup`, remain as fallbacks when that Python is missing (QUES-A) |
| GNU-only `md5sum` and `find -xtype l`, and `/proc/uptime`, which macOS lacks | POSIX `cksum`; `find -type l ! -exec test -e {} \;`; the session-start hook reads the boot time from `sysctl -n kern.boottime` when `/proc/uptime` is missing |
| Hooks that still run under the system `python3` until they move to `~/.ww/bin/python` | `on-correction.py` evaluates no `X \| None` annotation (`from __future__ import annotations`); the hook tests pass with Python 3.9 as `python3` |
| Queries match home folders with `/home/%`, so macOS paths under `/Users` are labelled wrongly | the query uses the user's real home folder |

### DSGN-J Ownership of sub-problems

| 子问题 | 归属 | 依据 |
|---|---|---|
| Plugin capabilities and one-step commands | AI 查 | [plugin research](../raw/research/plugin-capabilities.md) |
| Where the program lives | AI 查完人决定 | ARD-D |
| Where data may go and the cloud switch | AI 查完人决定 | ARD-E, ARD-F, ARD-Q |
| Tracker layout and privacy | 人决定 | ARD-G |
| Plugins, names and versions | 人决定 | ARD-H, ARD-I, ARD-J |
| CLAUDE.md handling | 人决定 | ARD-K |
| Migration and uninstall levels | 人决定 | ARD-L, ARD-M |
| Build safety, PATH, services, uv | AI 查 | ARD-R, ARD-S, ARD-T, review report |
| macOS gaps | AI 查 | [macOS research](../raw/research/macos-gaps.md) |
| Z.ai in the polish-loop script (blind spot) | 人决定 | ARD-U |
| Not changing a Claude Code the user already has | 人决定 | ARD-V |

### DSGN-K Requirement coverage

| Requirement | Met by |
|---|---|
| PRD-A same harness and skills everywhere | DSGN-A, DSGN-B, DSGN-I |
| PRD-B data belongs to one machine | DSGN-B, DSGN-E (everything under `~/.ww/`, nothing synced) |
| PRD-C data never leaves the machine | DSGN-D, DSGN-E |
| PRD-D, PRD-E, PRD-F one step to install, update, uninstall | DSGN-G |
| PRD-G purge only on request | DSGN-G |
| PRD-H Haiku by default, cloud only when switched on | DSGN-C, DSGN-D |
| PRD-I configurable private tracker | DSGN-C, DSGN-E |
| PRD-J one program | DSGN-B |
| PRD-K opencode and cursor | DSGN-G, DSGN-D (machines without `claude`) |
| PRD-L no `CLAUDE.md` writes | DSGN-F, DSGN-L |
| PRD-M personal skills opt-in | DSGN-A |
| PRD-N move from the old install | DSGN-H |
| PRD-O optional Qdrant by hand | DSGN-I |
| PRD-P first-session message | DSGN-C |
| PRD-V personal skills by profile | DSGN-M, DSGN-G |
| PRD-Z an unbuilt program is reported | DSGN-B |
| PRD-AA old uninstall restores nothing | DSGN-H |
| PRD-AB, PRD-AH, PRD-AL the check, its results, a bare environment | DSGN-N |
| PRD-AC, PRD-AD, PRD-AE, PRD-AF the four quick checks | DSGN-O |
| PRD-AG the test run | DSGN-G, DSGN-N |
| PRD-AI, PRD-AJ, PRD-AK the report at session start | DSGN-P |
| PRD-AM the schedule | DSGN-Q, DSGN-G |
| PRD-AV | DSGN-L |
| PRD-AW, PRD-AX, PRD-AY, PRD-BA | DSGN-G |
| PRD-AZ | DSGN-A |
| PRD-BE, PRD-BF, PRD-BG, PRD-BH the data of an older install | DSGN-W, DSGN-X, DSGN-Y |

### DSGN-L Non-interference

Other people who install walter-worker already have Claude Code, often with many skills, hooks and rules of their own. Installing walter-worker must not change how their Claude Code behaves (ARD-V). The plugin serves four purposes: it records sessions (monitoring), brings the owner's skills, helps users follow SDD, and organizes memory. A user who installs the plugin and does nothing else gets the first, second and fourth. SDD steering, meaning anything that refuses a tool call, or puts instructions or text in front of the model, applies only to projects the user opted in.

**Opted in** means the folder is in a project of the project catalog (a `local_path:` in `~/.ww/project.yaml`), or is a worktree whose original repo is in one. A session that starts in a folder that holds such checkouts counts too. One function decides it for every hook: `catalogued()` in `src/ww/analytics/hooks/feature_gate.py`. The owner's machine has its projects in the catalog, so they keep today's behavior; a repo that is not in the catalog (on 2026-12-16 the owner's `~/project` held 42 such checkouts) gets no steering until it is added with `ww project add`. A user who wants SDD steering in every git checkout, as before this feature, puts the line `sdd_scope: all` in `~/.ww/coworker.yaml`; any other value, or none, keeps the catalog rule.

What each hook does outside the catalog:

| Hook | Outside the catalog | In the catalog |
|---|---|---|
| SessionStart (`hooks/session-start.sh`, then `on-session-start.sh`) | builds `ww` under `~/.ww/` on a fresh start (DSGN-B) and makes the links `~/.local/bin/ww` and `~/.local/bin/coworker` only when nothing is there; records the session; shows the user messages (first-session message, harness check line); tells the model nothing; no tracker or handoff lookup | as before: feature, facts, handoff, progress, todo, memory hints, harness failures |
| PreToolUse (`on-pre-tool.sh`, `feature_gate.py`) | records the call; refuses nothing, adds no note, logs no edit, never runs `ww feature activate` | an edit or commit in a checkout without a feature is refused (SDD ARD-DB) |
| UserPromptSubmit (`on-user-prompt.sh`, `on-correction.py`) | records the prompt; a correction trace is written under `~/.ww/analytics/traces/` and nothing is printed | the trace line is printed, so the model sees it |
| PostToolUse, Stop, Notification | record into `~/.ww/` only; Stop imports the chat and runs the weekly memory curation; Notification shows a desktop alert (off with `~/.ww/notify-off` or `WW_NOTIFY=0`) | the same |
| SessionEnd (`on-session-end.sh`) | detached: imports the chat, memory capture and session summary through Haiku (`claude -p --safe-mode --no-session-persistence`, run in `~/.ww/model-calls`; no file that a text names is opened) | also the automatic handoff, which needs the edit log that only catalog projects write |

What the plugin touches, and what it does not:

- **Writes** only under `~/.ww/`, plus the `~/.local/bin/coworker` and `~/.local/bin/ww` links when nothing is at those paths (DSGN-B).
- **Does not write** `~/.claude/settings.json`, any `CLAUDE.md` (DSGN-F), `~/.claude/skills/` or `~/.claude/commands/`. The plugin's hooks and skills are registered by Claude Code itself, and its skills are called with the plugin prefix, so they cannot replace a skill of the same name.
- **Writes in a project** only when the user runs a `ww` command for it (`ww feature activate`, `ww project sync`, `ww init`), and then only `CLAUDE.local.md` and the files the command names.
- **The opencode/cursor script** links skills only where nothing is, removes only its own links, and changes `config.json` only by its own entry; a file that already has the entry is not rewritten. Before a change the file is copied to `~/.ww/backups/`, and the new text replaces it in one step, by the function `ww sync` uses for the same file (`_write_json_atomic` in `src/ww/adapters/claude.py`).

Commands that still write under `~/.claude/` run only when the user runs them, never from a hook: `ww sync` (settings permissions, `~/.claude/skills/`, `~/.claude.json` MCP servers; `src/ww/adapters/claude.py` `sync`), approving a pending skill (`~/.claude/commands/<id>.md`, a new file only; `src/ww/memory/pending.py`), and `ww restore`. `ww memory refresh`, the dashboard's refresh button and `autoworker` write `~/CLAUDE.local.md`. The old `setup/install.sh` merged hooks into `~/.claude/settings.json` and copied skills and commands; it was deleted in IMPL-K.

This clause covers PRD-AV.

### DSGN-M The settings file (moved)

The settings file moved to the [core CLI design](../../core-cli/design/core-cli-design-settings.md) on 2026-12-25, where it is DSGN-K. Two points of it belong to the sections above:

- **DSGN-C.** The two plugin options still work. `llm.fallback` and `tracker.project` are consulted before them.
- **DSGN-G.** The opencode/cursor script links the-super-lab's `personal-skills/` only when `profile` is `personal`. `--personal` writes that profile. A machine that has the links and no profile is recorded as personal once (`tests/python/test_opencode_cursor_script.py`). With Claude Code the personal skills remain a plugin of their own (ARD-H).

## Testing Decisions

The cases are in the [test-plan](../test-plan/install-and-uninstall-test-plan.md). They cover every requirement (its Traceability table) and these risks in particular: two sessions starting at once, a rebuild that fails offline, an old session after an update, the old install detected without a manifest, purge refused while plugins are installed, and a forced Haiku failure with API keys present. macOS was tested in CI on Apple Silicon and Intel until 2026-12-26, and since then by hand by whoever works on a Mac (TST-B).

## Out of Scope

See the [PRD](../prd/install-and-uninstall-prd.md#out-of-scope).

## Further Notes

The research behind this design is in `raw/research/` of this feature: [plugin capabilities](../raw/research/plugin-capabilities.md), [coworker with a plugin](../raw/research/cli-with-plugin.md), [outbound data paths](../raw/research/outbound-data-paths.md), [macOS gaps](../raw/research/macos-gaps.md). The review that shaped version 0.2 is `raw/review/2026-12-15-spec-review-install-and-uninstall.md`.

## Alternatives Considered

The rejected options are recorded per decision in the decision history's Evidence Appendix. The main ones: keeping the bash installer (ARD-A), the plugin's own data folder for the program (ARD-D), a warning instead of a refusal for public trackers (ARD-G), and injecting the rules template at session start (ARD-K).

## Drawbacks

- Skill names get longer because of the plugin prefix (ARD-J).
- Uninstalling the plugins leaves the program, its Python and its cache, several hundred MB, until the user purges.
- A machine with both Claude Code and opencode takes one step per tool.
- The first fresh session after an update that changed the code waits for the rebuild, up to about 12 s.
- New machines get no global rules unless the user copies the template.
- Items written to the local folder while `gh` was logged out stay local and are not moved to GitHub later.
- Claude Code keeps each old plugin version in its cache for 14 days.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A `master` commit breaks every machine at the next update (ARD-I) | CI on Linux before merge, and a run on a Mac by whoever works on one; users without automatic updates can wait |
| Two sessions build at once, or a build fails offline | file lock, build into a new folder, switch only on success (DSGN-B) |
| An old session puts back an old build | build only on a fresh start and from the installed plugin version (DSGN-B) |
| Handoffs from a work machine and a personal one share one repository (ARD-G) | each machine's items carry its own label; public repositories are refused |
| A user installs `the-super-lab-personal` on a work machine | it is a separate, named install, never a dependency |
| A purge runs while a plugin still rebuilds the program | purge refuses until the plugins and the script are uninstalled (DSGN-G) |

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-A | On macOS, without `setsid`, does Claude Code stop the session-end work when it cancels the hook? | Partly answered 2026-12-16 (IMPL-L): the work is detached with `os.setsid()` through `ww.detach`, so it leaves the hook's process group and session; tested on Linux only. Confirm on a Mac: end a session, then check `~/.ww/logs/summaries.log` | agent | no |
| QUES-B | The memory platform's decision history still records DeepSeek with Gemini as its model chain (memory-platform ARD-B). | Answered 2026-12-16: memory-platform ARD-J records the new rule and points to this feature's ARD-E | cicidi | no |
| QUES-C | Should opencode and cursor get hooks too? (moved from setup-deploy QUES-B) | Deferred by the owner on 2026-11-23. **For opencode decided 2026-12-28 by the owner:** yes, through its plugin (walter-worker ARD-T, cicidi/walter-worker#273). Cursor stays deferred | cicidi | no |
| QUES-D | `scripts/polish-loop-driver.sh` sends the repository to Z.ai's GLM model through opencode. Should it be allowed only when the user switches it on, like DeepSeek and Gemini, or removed? | Answered 2026-12-16: off by default, allowed only when `cloud_llm` is `zai` (ARD-U). The script and the value are gone since 2026-12-26 | cicidi | no |
| QUES-G | Does Claude Code display a hook's `systemMessage` at session start? If it does not, a passing check is invisible, and a failure reaches the user only when the model passes it on. | Not verified: walter-worker PR #52 says so, and the tests look at the hook's output, not at the screen. Start a session on a machine with a recent result and look | cicidi | no |
| QUES-H | A skipped check is in neither the output nor the result, and a machine where every check was skipped is reported as `all passed`. Record skipped checks? | The review of 2026-12-05 (section 4) asked for it. Tried on 2026-12-25 in an empty home folder: the result is `ok` with no checks **Answer (2026-12-26, the lead, on the owner's order to decide):** yes; a run in which nothing was checked is not called passed. | cicidi | no |
| QUES-I | When only the test run failed, the sentence at session start has the time of the quick checks. Give each result its own time? | Reproduced on 2026-12-25 (TST-AU) **Answer (2026-12-26, the lead, on the owner's order to decide):** yes. | cicidi | no |
| QUES-J | When one result file cannot be read, a failure in the other file is not reported. Report both? | Reproduced on 2026-12-25 (TST-AV) **Answer (2026-12-26, the lead, on the owner's order to decide):** yes, both. | cicidi | no |
| QUES-K | The test run says `ruff reports findings` whenever ruff does not exit with status 0, even when ruff ran out of time or could not start, and `commit` holds the error text of `git` when `git` fails. Say what happened? | Read from `src/coworker/cli_check.py:278-300` at `07fe388`; the `git` part reproduced on 2026-12-25 **Answer (2026-12-26, the lead, on the owner's order to decide):** yes. | cicidi | no |
| QUES-L | An error that a check does not expect ends `ww check` with a Python error and no result. The user hears hours later that the check "has not run", without the cause. Record it as a failed check? | Reproduced on 2026-12-25 with a `settings.json` that may not be read **Answer (2026-12-26, the lead, on the owner's order to decide):** yes, as a failed check with the kind of error. | cicidi | no |
| QUES-M | Outside a catalog project, a check that stopped and a result that cannot be read are reported to nobody, because only the text for the model names them, and that text is dropped there (DSGN-L, DSGN-P). Tell the user through `systemMessage`, as a failure is? | Reproduced on 2026-12-25 (TST-AW) **Answer (2026-12-26, the lead, on the owner's order to decide):** yes. | cicidi | no |
| QUES-N | With `CLAUDE_CONFIG_DIR` set, `ww check` still reads `settings.json` and the transcripts under `~/.claude`; only the plugin is looked up in the other folder, and the services do not pass the variable on. Should the check follow it? | Read from `src/coworker/cli_check.py:112-168`, `src/coworker/migrate.py:163` and `src/coworker/service.py:41` at `07fe388`; not reproduced **Answer (2026-12-26, the lead, on the owner's order to decide):** yes, one function names the folder for all. | cicidi | no |
| QUES-O | The script writes opencode's `config.json` in place and makes no copy first, while `ww sync` does both. Do the same? | Read from `setup/opencode-cursor.sh`, 2026-12-26. **Answer (2026-12-26, the lead, on the owner's order to decide):** yes; built (DSGN-L, TST-FO). | cicidi | no |
| QUES-P | Which fields did `project-registry.yaml` and the `feature.yaml` of the older install have? | UNKNOWN (DSGN-W). A real file of each, without its private values, would answer it | cicidi | no |

## Reversibility

Each step can be undone. A user can uninstall the plugins and go back to the old install by checking out a commit before this feature and running the old `install.sh`; `~/.ww/` is kept throughout, so no data is lost. The marketplace can be removed with `claude plugin marketplace remove walter-worker`. A purge cannot be undone, which is why it lists what it will delete and waits for confirmation.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.25 | 2026-12-26 | Part on setup of the terminal added: DSGN-S to DSGN-U |
| 0.26 | 2026-12-26 | The clauses name the new requirements PRD-AV to PRD-AZ |
| 0.24 | 2026-12-26 | Links to deleted documents name their path and commit instead (walter-worker ARD-L) |
| 0.23 | 2026-12-25 | Part on the health check added: DSGN-N to DSGN-R, QUES-G to QUES-N; DSGN-G: the 36-hour limit of the test run |
| 0.22 | 2026-12-25 | The feature block is written with `FEATURE` again, and purge removes every feature block (feature-system ARD-K) |
| 0.21 | 2026-12-25 | DSGN-M, QUES-E and QUES-F moved to core-cli and memory-platform; the coverage table follows (parent ARD-C) |
| 0.20 | 2026-12-25 | DSGN-M: `off` stops cloud models only; QUES-F answered by the owner |
| 0.19 | 2026-12-25 | DSGN-G: the `rm` stand-in of a Claude Code session is left out of the services' `PATH` |
| 0.18 | 2026-12-25 | DSGN-B, DSGN-G, DSGN-L: the short name `ww` is linked and purged as `coworker` is (analytics-dashboard ARD-DK) |
| 0.17 | 2026-12-25 | DSGN-B: an install without the `[memory]` extra starts the dashboard |
| 0.16 | 2026-12-25 | DSGN-G: the test run, scheduled only where `check.tests_checkout` names a source checkout (ARD-Y); DSGN-M: the `check` section |
| 0.15 | 2026-12-25 | DSGN-M: `off` also stops the fallback model (commit `aa83cd1`); the system message is not redacted; QUES-F added |
| 0.14 | 2026-12-25 | DSGN-B: a `coworker` on the `PATH` is never called (PRD-Z); DSGN-K covers PRD-Q to PRD-AA; QUES-E added |
| 0.13 | 2026-12-25 | DSGN-G: a machine that slept is not a check that stopped |
| 0.12 | 2026-12-25 | DSGN-M added (one settings file, ARD-X); DSGN-H: `--restore-pristine` restores nothing, old command files are listed |
| 0.11 | 2026-12-25 | DSGN-A: four plugins; the imported skills are the `mattpocock-skills` plugin, rooted at `import-skills/` (ARD-W) |
| 0.10 | 2026-12-16 | DSGN-H as IMPL-G built it: the flag file, the message parts, uninstall without a manifest, `coworker check` and `coworker statusline` |
| 0.9 | 2026-12-16 | DSGN-L: `sdd_scope: all` keeps SDD steering in every git checkout for a user who wants it |
| 0.8 | 2026-12-16 | DSGN-L added (non-interference, ARD-V): SDD steering only in catalog projects; DSGN-B shadowing: a link that points elsewhere is left too |
| 0.7 | 2026-12-16 | DSGN-B and DSGN-C after IMPL-F: where hooks find coworker and Python during the move, the session-start program and its one reply, the `cloud_llm` picker |
| 0.6 | 2026-12-16 | DSGN-D after IMPL-D: the queue also takes jobs when `cloud_llm` is `zai` or the named model has no key; how the retry is run and where it logs |
| 0.5 | 2026-12-16 | DSGN-G after IMPL-H: the script name and its three commands, `opencode.enabled` set by install and uninstall, `config.json` created when missing, existing folders left alone |
| 0.4 | 2026-12-16 | DSGN-I after IMPL-L: `coworker.detach` for the session-end work, portable commands, `coworker memory qdrant-steps`; QUES-A partly answered |
| 0.3 | 2026-12-16 | DSGN-B after IMPL-C: installer files, the Python wrapper, the commit check on the plugin side, `self-install` without `--editable`, the repeated shadowing message |
| 0.2 | 2026-12-15 | Revised after the spec review: build safety, PATH link, services, purge scope, option mirror, first-session message, tracker order and privacy, migration detection, more outbound paths; DSGN-A now includes `import-skills/` |
| 0.1 | 2026-12-15 | First draft from the planning map `cicidi/agent-job-tracker#62` |
| 0.2 | 2026-12-26 | Risks: CI is on Linux only (walter-worker ARD-N) |
| 0.27 | 2026-12-26 | Answered: QUES-I, QUES-J, QUES-K, QUES-L, QUES-M, QUES-N, QUES-H |
| 0.28 | 2026-12-26 | DSGN-G: purge refuses when one project of the catalog cannot be read |
| 0.29 | 2026-12-26 | From the backfill of 2026-12-12: DSGN-G says what the opencode/cursor script links and drops; QUES-O added |
| 0.30 | 2026-12-26 | DSGN-G: the services get `CLAUDE_CONFIG_DIR`; DSGN-L: the opencode/cursor script copies `config.json` before it changes it; QUES-O answered |
| 0.31 | 2026-12-26 | DSGN-D: the three scripts that asked a model are gone |
| 0.32 | 2026-12-26 | DSGN-G: purge keeps the text after a block left open, refuses when it cannot read a file it needs, and names old hooks, hand-made services and what it does not reach |
| 0.33 | 2026-12-26 | DSGN-B: the program is `ww`; after a build `ww migrate names` moves what still runs the old name (walter-worker PRD-X). DSGN-C, DSGN-D: the value `zai` is gone with the only script that used it |
| 0.34 | 2026-12-26 | DSGN-G: `ww status --versions` as built (PRD-BA) |
| 0.35 | 2026-12-26 | DSGN-B: a damaged or half-recorded build is repaired, an editable install follows its checkout, what cannot be written is said |
| 0.36 | 2026-12-26 | DSGN-E: a comment after the `tracker:` line, and an empty one. DSGN-G: `remove` says when the services could not be stopped |
| 0.37 | 2026-12-27 | DSGN-D: an outage does not empty the queue (ARD-AK), and a damaged job file does not block it |
| 0.38 | 2026-12-27 | DSGN-G: the services get `XDG_DATA_HOME` too |
| 0.39.0 | 2026-12-27 | DSGN-A: six plugins, one for each source of imported skills (ARD-AM) |
| 0.39.1 | 2026-12-27 | DSGN-H: `uninstall.sh` stops before it removes anything when `settings.json` cannot be read; one function removes the hooks with every manifest |
| 0.39.2 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.39.3 | 2026-12-27 | Outdated facts: three values of `cloud_llm`, the services run `bin/ww`, purge removes both links, macOS tests, the old `install.sh` is gone |
| 0.40.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.41.0 | 2026-12-27 | DSGN-E: `ww tracker resolve` works from any folder of the checkout; a `tracker:` line in a comment or a code block does not count |
| 0.42.0 | 2026-12-27 | DSGN-A: the plugins of the-super-lab are fetched over https |
| 0.43.0 | 2026-12-28 | DSGN-C, DSGN-G: installing for Codex, whose sessions leave the two options as they are (cicidi/walter-worker#251) |
| 0.44.0 | 2026-12-28 | DSGN-G: `ww service install` and `remove` take `--dry-run` |
| 0.45.0 | 2026-12-28 | DSGN-G: what the opencode plugin does; QUES-C answered for opencode (cicidi/walter-worker#273) |
| 0.46.0 | 2026-12-28 | DSGN-G: `update` and `uninstall` as one command for `~/.ww` and `~/.coworker` (cicidi/walter-worker#297) |
| 0.47.0 | 2026-12-28 | DSGN-D: a session of `memory train` waits in the queue too (memory-platform DSGN-J) |
| 0.48.0 | 2026-12-28 | DSGN-D: at the end of a session the queue runs last and starts no job after five minutes; how long the hook can take (cicidi/walter-worker#301) |
| 0.49.0 | 2026-12-28 | Part on the data of an older install added: DSGN-W to DSGN-Z; QUES-P (cicidi/walter-worker#300) |
| 0.50.0 | 2026-12-28 | DSGN-G: `uninstall` keeps a clone with the user's own work |
| 0.50.1 | 2026-12-28 | DSGN-G after a review: what else keeps a clone, and what is deleted without a word |
| 0.50.2 | 2026-12-28 | The table of the hooks: where the model is asked, and that it opens no file |
| 0.50.3 | 2026-12-28 | DSGN-B: `ww` begins with `-I` |
| 0.50.4 | 2027-01-01 | DSGN-B: the launcher `ww-codex`, written with `-I` before the link |
| 0.50.5 | 2026-12-28 | DSGN-F: the planned names of the two files (cicidi/walter-worker#286) |
| 0.50.6 | 2026-12-28 | DSGN-F: what the uninstaller will say (cicidi/walter-worker#286) |
| 0.50.7 | 2027-01-02 | DSGN-B: use the Codex cache on Codex startup and the Claude marketplace to verify upgrades (#463) |
