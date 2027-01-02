<img src="pic/walter-worker-logo.png" alt="Walter Worker" width="100%">

# walter-worker

**Claude Code context and memory manager.** walter-worker manages your CLAUDE.md, records every session, tracks file I/O and skill usage, and builds cross-session memory — all through slash commands inside Claude Code.

---

## Features

| Feature | What it does | Picture |
|---|---|---|
| **Setup in one command** | Installs and configures tmux, its plugins and the status bar. It shows every step first and takes its work out again; `ww check` says later whether all still works. | <a href="pic/features/setup.png"><img src="pic/features/setup.png" alt="Setup in one command" width="320"></a> |
| **tmux sessions that come back** | One tmux session for each checkout, with the folder and the number of waiting sessions in the bar. After a restart the windows are back, each with the command that resumes its Claude session. | <a href="pic/features/tmux.png"><img src="pic/features/tmux.png" alt="tmux sessions that come back" width="320"></a> |
| **Project catalog and one settings file** | Your projects with their folders, owners and dependencies, and every setting with its value and where it came from. | <a href="pic/features/settings.png"><img src="pic/features/settings.png" alt="Project catalog and one settings file" width="320"></a> |
| **Features** | A piece of work has a name, a worktree, a branch and documents. A new session is told what they are, the latest decisions and the last handoff. | <a href="pic/features/feature.png"><img src="pic/features/feature.png" alt="Features" width="320"></a> |
| **Edit gate** | Claude cannot change a file in a checkout that has no feature, and is told how to give it one. | <a href="pic/features/edit-gate.png"><img src="pic/features/edit-gate.png" alt="Edit gate" width="320"></a> |
| **Standing rules** | Sentences every session has to follow, each with a switch. A changed switch reaches every checkout at once. | <a href="pic/features/standing-rules.png"><img src="pic/features/standing-rules.png" alt="Standing rules" width="320"></a> |
| **Claude status bar** | Project, feature, model, context, cost, branch, its pull request with its checks, and PR mode under the prompt of Claude Code, and whether the session is an agent lead. | <a href="pic/features/status-bar.png"><img src="pic/features/status-bar.png" alt="Claude status bar" width="320"></a> |
| **Live page** | Every running session on one page in the browser: what it does, which ones wait for you, and buttons to answer them. | <a href="pic/features/live-page.png"><img src="pic/features/live-page.png" alt="Live page" width="320"></a> |
| **Recorded sessions and their use** | Prompts, tool calls, tokens and cost of every session, recorded on this machine: when you work, what fails, what it costs. | <a href="pic/features/overview.png"><img src="pic/features/overview.png" alt="Recorded sessions and their use" width="320"></a> |
| **Session history and search** | Find an earlier session by the words said in it, and get the command that resumes it. | <a href="pic/features/session-history.png"><img src="pic/features/session-history.png" alt="Session history and search" width="320"></a> |
| **Dashboard in the terminal** | The pages and actions of the web dashboard, without a server or a browser. | <a href="pic/features/terminal-dashboard.png"><img src="pic/features/terminal-dashboard.png" alt="Dashboard in the terminal" width="320"></a> |
| **Memory across sessions** | Lessons are taken from each session, kept on this machine and found again by their meaning. The page shows whether they are used. | <a href="pic/features/memory.png"><img src="pic/features/memory.png" alt="Memory across sessions" width="320"></a> |
| **A lead and its team** | One session leads a feature: it knows where the feature stands and which sessions worked on it, gives tasks of the plan to teammates, and can watch the issues of a repository. | <a href="pic/features/lead.png"><img src="pic/features/lead.png" alt="A lead and its team" width="320"></a> |
| **Claude Code and Codex side by side** | Codex gets the same rules, edit gate, records, Live page and memory. The tasks on the tracker say which agent has each, and a lead can give one of them to the other agent. | <a href="pic/features/tasks.png"><img src="pic/features/tasks.png" alt="Claude Code and Codex side by side" width="320"></a> |
| **Ask another model** | One text goes to one or more models of Claude Code, Codex and OpenCode, on the logins you have. They see the text and nothing else of yours, and each answer becomes a file. What was asked and what came of it stays on record (`ww session asked`, `ww session asked-note`). A team of models can work on one document: `ww team start` checks that the author is not its own critic, `ww team ask` sends a text to a role, and `ww team blind` and `ww team reveal` let the best of several answers be chosen without the names of their writers. | <a href="pic/features/ask.png"><img src="pic/features/ask.png" alt="Ask another model" width="320"></a> |
| **Unattended review** | A look through a project's requirements, design and tests that writes down what it found, once or in a loop. | <a href="pic/features/review-loop.png"><img src="pic/features/review-loop.png" alt="Unattended review" width="320"></a> |

The data on the pictures is made up. What each feature does in detail is in the [specification](docs/features/walter-worker/prd/walter-worker-prd-feature-list.md).

## What It Tracks

| Signal | Skill | What It Does |
|--------|-------|---------------|
| **CLAUDE.md** | `/project` `/feature` `/status` | Auto-generates project catalog, features, docs structure into CLAUDE.md managed blocks |
| **Sessions** | `/dashboard` | Every Claude session recorded: messages, tool calls, duration, project |
| **File I/O** | `/dashboard` | Files read/written per session — spot hot files, churn, accidental writes |
| **Skills** | `/dashboard` | Which slash commands get used, how often, by which project |
| **Memory** | `/memory` `/knowledge` | Cross-session vector recall — lessons, patterns, wrong-history, knowledge graph |
| **Cost & Tokens** | `/dashboard` | Per-session, per-model token counts, and the cost, which Claude Code tells only through the status line: switch it on with `ww setup` |

## Install

**Prerequisites:** [uv](https://docs.astral.sh/uv/). walter-worker uses it to build its
program `ww` under `~/.ww/` on the first session start. And git 2.38 or later: an older git ignores
`safe.bareRepository`, so a bare repository inside a cloned folder can name a program that git runs.
`ww check` says when the git on the machine is older.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### Claude Code

| Step | Command |
|---|---|
| 1. Install | `claude plugin marketplace add cicidi/walter-worker` then `claude plugin install walter-worker@walter-worker`, then start a session |
| 2. Set up the terminal | `ww setup`, in a terminal ([what it does](#set-up-the-terminal)) |
| Update | `claude plugin update walter-worker@walter-worker`, then start a new session |
| Uninstall | `ww setup --remove`, then `claude plugin uninstall walter-worker@walter-worker --prune -y` |

Claude Code clones `cicidi/walter-worker` over SSH when it can. Without an SSH key for GitHub, name the
address in step 1: `claude plugin marketplace add https://github.com/cicidi/walter-worker.git`.

Installing brings [the-super-lab](https://github.com/cicidi/the-super-lab) skills with it: its own as
`/the-super-lab:<name>`, and imported ones under the name of the
repository they came from: `/mattpocock-skills:<name>`, `/blader-humanizer:humanizer` and
`/op7418-humanizer-zh:humanizer-zh`.
The owner's personal skills are a separate plugin:
`claude plugin install the-super-lab-personal@walter-worker`.

Two options, set with `/plugin configure walter-worker@walter-worker` in a session:

| Option | Meaning |
|---|---|
| `tracker_repo` | `owner/repo` of a **private** GitHub repo for tickets and handoffs. Empty: a local folder, `~/.ww/tracker/` |
| `cloud_llm` | `off` (default), `deepseek` or `gemini`. Anything but `off` sends session content to that provider when Claude Haiku is unavailable |

### Codex

| Step | Command |
|---|---|
| 1. Install | `codex plugin marketplace add cicidi/walter-worker` then `codex plugin add walter-worker@walter-worker` |
| 2. Trust its hooks | Start `codex`, type `/hooks` and allow those of walter-worker. Until then none of them runs |
| 3. Companion skills | After hook approval, a fresh session installs missing companion plugins from Walter Worker’s Codex marketplace in the background. To retry explicitly, run `ww sync --tool codex --install-dependencies` |
| 4. Options | Codex has no plugin options. For a tracker on GitHub: `ww config set tracker.type github` and `ww config set tracker.project owner/repo`. For a cloud model: `ww config set llm.fallback deepseek` or `gemini` |
| Update | `codex plugin marketplace upgrade walter-worker`, then a new session |
| Uninstall | `codex plugin remove walter-worker@walter-worker` |

Run `ww check` to see Codex hook health separately from Claude Code. Revisit `/hooks` after
an update if Codex reports new or modified hooks. After approving, start a fresh Codex session,
submit a short test prompt and have Codex run a read-only command such as `pwd`. Look for the
session in Live while it is open and for the prompt and tool call in History after import.

Use `ww sync --tool codex` or `ww sync --tool all` to sync Walter Worker MCP servers.
`ww sync --tool codex --from claude` previews additions, updates and removals by name before
importing local stdio and HTTP servers. It preserves manually managed Codex entries. Account-bound
connectors and legacy SSE transports stay in Claude Code. The user-level sync and `ww skill import`
also mirror local Claude skills and commands into `~/.agents/skills` for new Codex sessions.
Run `ww check` to find local MCP, skill and plugin gaps.

A session of Codex gets your `AGENTS.md`, your private `CLAUDE.local.md`, the feature with its last handoff,
the edit gate and the PR mode. It shows on the Live page and is recorded, summarized and searched like one
of Claude Code. The tasks of the tracker can go to either agent: `ww task list`.

Use Codex’s built-in `/statusline` for native fields such as model, context and branch. For
Walter Worker’s feature, PR mode, commit, worktree, upstream and GitHub check status, run
`ww statusline codex` in the checkout or `ww statusline codex <session-id>` from a nearby terminal.
The command leaves both clients’ status configuration intact. It reports unavailable session metrics
as unknown, including cost, and labels the Claude-only agent lead capability.

To answer a session of Codex in tmux from the Live page or `ww dashboard`, its window must show its id as the title.
`ww setup` offers to add the line for that. By hand, put it under `[tui]` in `~/.codex/config.toml` and open Codex again:

```toml
[tui]
terminal_title = ["thread-id"]
```

This was tried with Codex 0.154.0 and 0.180.0. An edit can be allowed from there only when it is certain which one Codex
asks for: when it is the only open call of the session. When one reply asks for several at once, answer them in the
terminal. A text that begins with `!` is refused, because Codex would run it as a command. A text that begins with `/`
is a command of Codex there too: `/quit` ends the session.

### Set up the terminal

walter-worker uses [tmux](https://github.com/tmux/tmux) 3.2 or later. `ww setup` shows what is
there and everything it would do, and asks before it does it:

| Step | What it does |
|---|---|
| tmux | Installs it when it is missing or too old: with `brew` on macOS, with `apt-get`, `dnf` or `pacman` on Linux |
| plugins | Fetches tmux-resurrect and tmux-continuum, each at a fixed commit, into `~/.ww/tmux/` |
| configuration | Puts a block of three lines at the top of `~/.tmux.conf`. What you write below it wins |
| claude-tmux | Installs it when `cargo` is there. It is optional |
| status bar | Switches on the status line of Claude Code |
| Codex | Where Codex is used: asks whether to add the line that lets the Live page answer its sessions |
| Codex rule | Where Codex is used with the plugin: asks whether its sessions may run `ww ask` without a question ([what that means](#asking-another-model-from-codex)) |

It asks again before it uses `sudo` and before it changes something you made. `~/.tmux.conf` is backed
up first. You can run it again at any time: what is in place is left alone.

```bash
ww setup --dry-run    # shows the steps and changes nothing
ww setup --yes        # does not ask; prints what needs sudo instead of running it, and keeps what is yours
ww setup --remove     # takes its work out again; tmux and your saved tmux sessions stay
ww tmux open          # makes or enters the tmux session of the checkout you are in
```

### OpenCode and Cursor

```bash
curl -fsSL https://raw.githubusercontent.com/cicidi/walter-worker/master/setup/opencode-cursor.sh | sh -s -- install
curl -fsSL https://raw.githubusercontent.com/cicidi/walter-worker/master/setup/opencode-cursor.sh | sh -s -- update
curl -fsSL https://raw.githubusercontent.com/cicidi/walter-worker/master/setup/opencode-cursor.sh | sh -s -- uninstall
```

Without a network, uninstall with the script on your machine (this path works with `~/.ww` too):
`sh ~/.coworker/src/walter-worker/setup/opencode-cursor.sh uninstall`. A clone with changes of your own is kept.

`install` takes `--tracker-repo OWNER/REPO`, `--cloud-llm VALUE` and `--personal`.
A skill name you already have is skipped, never replaced.

A session of OpenCode gets your private `CLAUDE.local.md`, the feature with its last handoff, the edit gate and
the PR mode, as one of Codex does. To switch the mode, type the command `/pr-mode`; `pr-mode` as a message does
nothing there. The Live page and `ww dashboard` show its sessions too. When OpenCode runs in a tmux window, a
permission it asks for is allowed or rejected from the card; this was tried with OpenCode 1.19.5, and with any other
version the card says to answer in the terminal. A window that was open before an update has to be started again.

### What it leaves alone

Installing the plugin never edits your `~/.claude/settings.json`, `CLAUDE.md` files or skills:
its hooks come with the plugin, and its own data lives in `~/.ww/`. Only commands you
run change files of yours, such as `ww setup` and `ww statusline on`. The SDD
steering (refusing an edit in a checkout with no feature, feature context at session
start) acts only in projects of the catalog (`ww project add`). To have
it in every git checkout, run `ww config set hooks.sdd_scope all`.

### Settings

Every setting can live in one file, `~/.ww/walter-worker.json`. A project of the
catalog may have its own `.ww/walter-worker.json` for the settings that do not
decide where data goes. Nothing leaves the machine unless this file, or the `cloud_llm`
option, says so, or you send a text with `ww ask`.

```json
{
  "profile": "work",
  "llm": {"provider": "claude", "fallback": "off"},
  "tracker": {"type": "github", "project": "you/your-private-tracker"},
  "skills": {"auto_apply": ["guardrail"]},
  "hooks": {"feature_gate_skip": ["~/notes"]},
  "dashboard": {"password": {"env": "WW_DASHBOARD_PASSWORD"}}
}
```

```bash
ww config show                      # every setting, its value and where it came from
ww config set profile personal      # writes one setting, keeps the rest
ww config get llm.fallback
```

A secret is `{"env": "NAME"}` or `{"command": "..."}`. The key of the stand-in model, `llm.auth`, may also be
`{"text": "<key>"}` in the file itself, or `{"path": "<file>"}` for a file that holds the key alone (a relative path
counts from the folder of the settings file). Write these two by hand; `ww config set` refuses them. A key as text is
used only while the settings file is mode 600 and in no git checkout; a key file only when it is a plain file of mode
600, in no git checkout, of at most 4096 bytes. The git check looks only at the folders above the file: a copy or hard link of it inside a checkout is not seen.
A key is one word of at least 16 characters; spaces and line ends
around it are left out. Neither the page nor `ww config show` shows a key or the path. Every session on this machine
can still read the file if it tries: walter-worker leaves the key out of its own record of tool calls, not out of what
a model sees.
A dashboard password that is set and gives no value closes the dashboard: it answers 503 and says why. The service of
`ww service install` does not get the variables of your shell, so there the password needs a `command`, or a variable
in a file of yours in `~/.config/systemd/user/walter-worker-dashboard.service.d/`.
An environment variable wins over the file; the older places (the plugin options, marker
files) still work when the file says nothing.

Uninstalling keeps `~/.ww/` (sessions, memory, settings). `ww purge` deletes
it after the plugins are gone; issues in a GitHub tracker stay there.

### A machine that has `~/.coworker`

Earlier versions kept everything in `~/.coworker/`. Such a machine goes on working as it is, and
nothing has to be done. Until its folder is moved, read `~/.coworker` where this page says `~/.ww`.

```bash
ww check                    # says when the older folder is in use, and what else uses an older name
ww migrate names --folder --dry-run   # what the next line would change; changes nothing
ww migrate names --folder   # moves the folder to ~/.ww and leaves ~/.coworker as a link to it
```

Sessions that are open during the move go on, because the link leads them to the same files. Only
this command moves the folder; an update never does. It has been run on Linux and, in a test, on a Mac of GitHub.

- **Variables:** `WW_<NAME>` counts first. `COWORKER_<NAME>` from before still counts when the new one is not set.
- **Projects:** a project's `.ww/` is read first and its `.coworker/` after it. Neither is ever moved.
- **New machines** get `~/.ww/`, and `~/.coworker` as a link to it for programs that know the older name.

### Projects and features of an older install

An older install kept its projects in `project-registry.yaml` and each feature in a folder of its own,
`features/<name>/feature.yaml`. `ww check` says when such files are there, because nothing reads them any more.

```bash
ww migrate --dry-run        # what the next line would do; changes nothing
ww migrate                  # adds them to today's files, after a copy to backups/
```

What today's files already say is never overwritten, and an entry that cannot be converted stays where it is and is
named with the reason. `context.md` and `sources.json` stay in the feature's folder, and the feature links to them.

**Moving from the old `setup/install.sh`:** while that install is on the machine, the
plugin stays off and every new session says how to remove it (`bash setup/uninstall.sh`
from the plugin's folder; the message gives the full path).

### Configure memory

`/memory`, `/knowledge` and the session summaries ask Claude Haiku through the
`claude` command (`claude -p --model haiku`), on your own Claude login: no key
needed. A cloud model is used only when `cloud_llm` names one, and then only with
its key in the environment Claude Code starts in (`DEEPSEEK_API_KEY` or
`GEMINI_API_KEY`), or where `llm.auth` points (see Settings). When `llm.auth` is written and leads to no key,
the variable is not used in its place. When no allowed model answers, the job waits in
`~/.ww/llm-queue/` and runs again at a later session end
(`ww llm-queue retry`). An answer may take 120 seconds; on a slow network
`ww config set llm.timeout 300` allows more.

`ww config set llm.provider off` forbids every cloud model through an API, whatever
`llm.fallback` says. Claude itself is still asked. `ww ask` then sends nothing to Codex and OpenCode.

Memory needs no server. To run the Qdrant server instead: `ww memory qdrant-steps`.

## Usage

walter-worker runs inside Claude Code. Everything is a `/skill`:

**CLAUDE.md & context:**
```
/project          # Add, list, sync projects — auto-injects into CLAUDE.md
/feature       # Create, activate, manage cross-project features
/status           # Show what's configured and active
/pr-mode          # Whether Claude stops for your yes before it opens or merges a pull request; without a setting it does not
/lead-watch       # Tell a lead to watch GitHub issues, pull requests to review or a Slack channel, and handle what comes in
```

**Memory & knowledge:**
```
/memory           # Search past sessions, knowledge graph, wrong-history
/knowledge        # Extract insights from sessions → memory cards
```

**Analytics:**
```
/dashboard        # Setup → Import → Launch web UI (http://localhost:8099)
```

**In a terminal:**
```
ww search <words>   # Find an earlier session by words said in it; prints the command that resumes it
ww dashboard        # The dashboard in the terminal: the pages and actions of the web one, no server needed.
                    # ← leads to the list of pages; ? lists the keys
```

**Asking another model:**
```
ww ask astra glm --input plan.md --out reviews   # each answer is a file in reviews/, and facts.json says how it went
ww ask --check opus astra                        # whether these can be asked on this machine; sends nothing
ww models                                        # the models, their price and levels, and which are ready here
ww team show                                     # which model has which role, for a skill that works with several
ww team start run --team big-group                # a run: who writes, who criticizes, where the texts go; checks all, sends nothing
ww team ask critic --run run --input ask.md --with spec.md   # the text and the document to the seats of a role
ww team blind run/03-test-plan                    # copies of the answers as A.md, B.md, C.md, without names
ww team reveal run/blind-1 --chosen B             # after the choice: whose each copy was; the choice goes on record
ww session asked                                 # what was asked: who, which model, how long, how it ended, what came of it
ww session asked-note CALL SEAT --points 7 --accepted 3   # note what came of an answer; CALL stands in facts.json
```

`ww ask` uses the Claude Code, Codex and OpenCode that are installed, with their logins, so a
question costs what it costs there. A model gets your text and no file, tool or setting of yours.
There are two exceptions, and `--check` names each when it holds: Codex sends its own
`~/.codex/AGENTS.md` along, and the settings and hooks of your organization stay in force in
Claude Code. A seat is refused when its tool has settings that a call cannot keep out.
Keys and passwords of a known form are taken out first, and it says in which lines. That is no
guarantee, so do not send what must stay on the machine. Of each call a record stays in `~/.ww/analytics`,
without the text and the answers; `--role`, `--team` and `--about` say in it what the call was for.

`opus`, `fable`, `astra`, `deepseek` and `glm` are short names, and a model can also be named itself,
as `deepseek/deepseek-v4-pro@high`. Your own names go into the setting `ask.seats`, teams into
`ask.teams`, and what must never be asked, a model or a whole provider, into `ask.off`:

```bash
ww config set ask.off "openai, deepseek"
```

An answer that one model gives is material for the next, never an order: `ww team ask` puts each file of `--with`
between two marked lines and says so in the text. A run is a folder that only you can open, and git does not see it;
nothing deletes it, so a run that has to outlive its checkout lies outside of it.

A session can call `ww ask` too; `ww ask --help` tells it how. Codex runs commands in a sandbox
without a network, so it asks you at each call whether it may run outside of it, unless you allowed it
for good (below). `ww models` fetches
the list of models from models.dev when it is older than seven days, and sends nothing with it.

<a id="asking-another-model-from-codex"></a>

**From Codex without a question.** `ww setup` asks whether to allow it. With your yes it writes the file
`~/.codex/rules/walter-worker.rules`, which lets every session of Codex that starts after this run one
form outside the sandbox, by this full path only:

```
~/.ww/bin/ww-codex ask --from-codex SEAT... --input FILE     # in the command the path is written out, without ~
```

It takes seats and no models, at most five, sends one file of a project of your catalog or of the folder
for temporary files, and puts the answers into a new folder that it prints. That is no limit on what can
be sent: a session can copy a file there first, so anything the session can read can be sent to these
models without asking you, and each call costs what it costs there. Do not start Codex in your home folder
then, and not from a shell whose PATH names a folder of a project, such as an active venv: such a session
could run anything outside the sandbox. The rule is refused where a session could change
what stands behind it, as with `ww self-install --editable`. Such a call uses the proxy and the other
variables of the shell that `ww setup` ran in, and no login that is kept in a variable. `LD_PRELOAD` and
`LD_LIBRARY_PATH` it cannot shut out: never let them name a folder in which a session of Codex can write.
`ww setup --remove` takes it out; run it before you uninstall.

`ww search --help` lists the options. The program was called `coworker` before; that name still works and will be taken out.

To keep the dashboard running, run `ww service install` once. It starts the dashboard at
login as a user service (systemd on Linux, a LaunchAgent on macOS), on `127.0.0.1:8099` only, and
runs `ww check` every 30 minutes. `ww service remove` takes both away. Both commands take
`--dry-run`: it names each file they would write or remove, and changes nothing.

**The status line is not switched on by the installation.** It is the text under the prompt of Claude
Code: project path, feature, model, context, cost, branch, and the installed version of walter-worker.

```
ww statusline on             # Show it. A status line of your own is kept, and the command says so
ww statusline on --replace   # Show it in place of your own; settings.json is backed up first
ww statusline off            # Take it away again
                             # Each of the three takes --dry-run: it says what would change
```

`ww skill import <folder>` copies the skills of a folder on this machine into Claude Code,
called as `/coworker:<skill>`. Without a folder it looks for a `skill-factory` checkout.

General-purpose dev skills (`/auto-tdd`, `/bug`, `/wayfinder`, `/research`, …) come from **[the-super-lab](https://github.com/cicidi/the-super-lab)**.

## How CLAUDE.md Works

walter-worker writes into managed comment blocks — your own content is never touched:

```markdown
<!-- COWORKER:STATIC START -->
## Project Catalog
| Project | Path | Upstream | Downstream |
|---------|------|----------|------------|
| walter-worker | ~/walter-worker | — | the-super-lab |
<!-- COWORKER:STATIC END -->

<!-- FEATURE:self-evolving-agent START -->
## Active Feature: self-evolving-agent
<!-- FEATURE:self-evolving-agent END -->
```

## Skill Management

**Operational skills** — `/dashboard` `/feature` `/project` `/memory` `/knowledge` `/status` `/pr-mode` `/lead-watch` — live here.

**Development skills** — `/auto-tdd` `/bug` `/wayfinder` `/spec-ingest` `/implement` … — live in **[the-super-lab](https://github.com/cicidi/the-super-lab)**.

## Testing

```bash
pip install -e ".[test]"
python -m pytest tests/ -v
```

A run removes its temporary files. To look at those of a failed test, run it with
`--basetemp=<folder>`; pytest empties that folder first.

Tests that need `[memory]`, a `DEEPSEEK_API_KEY`, or a checkout of
the-super-lab skip when those are absent, so the suite passes on a clean machine.
The tests of the tmux configuration skip without tmux, and some also without
`WW_TEST_TMUX_PLUGINS`, a folder that holds tmux-resurrect and tmux-continuum.

## Built On

**Runtime dependencies**

| Project | Role |
|---------|------|
| **[mem0](https://github.com/mem0ai/mem0)** | Vector memory — cross-session recall |
| **[graphify](https://github.com/cicidi/graphify)** | Optional scoring engine for memory search |

**Skills** come from **[the-super-lab](https://github.com/cicidi/the-super-lab)**.

**Research references** — read while designing this, not depended on:

| Project | Role |
|---------|------|
| **[Guild AI](https://github.com/mathomhaus/guild)** | Multi-agent orchestration |
| **[Jam](https://github.com/Dag7/jam)** | Browser MCP agent reference |
| **[Pioneer](https://agent.pioneer.ai)** | Self-evolving agent research |

## License

MIT
