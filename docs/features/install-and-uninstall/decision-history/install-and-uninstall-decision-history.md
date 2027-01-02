---
feature: install-and-uninstall
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-15
---

# Install and Uninstall — Decision History

Decisions about how walter-worker is installed, updated and uninstalled. Newest first. Each decision has an entry in the Evidence Appendix with its reason and the options it rejected. ARD-A to ARD-V were made on 2026-12-15 and 2026-12-16 in session `ecbbe90a`, while working through the planning map `cicidi/agent-job-tracker#62` (a GitHub issue in the owner's private tracker) and then the spec review whose report is `raw/review/2026-12-15-spec-review-install-and-uninstall.md`. The owner decided the data questions. For install mechanics the owner said "按照 best practice 做" (do it by best practice); decisions taken under that instruction say "decided by the agent". ARD-Z to ARD-AH are about `coworker check`; most of them are older than this feature.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-AM | 2026-12-27 | Each repository the-super-lab imports skills from is a plugin of its own; they share the folder `import-skills/`, and each names its own skill folders. |
| ARD-AL | 2026-12-27 | A health check passes only on what it names: Claude Code's own replies, the dashboard itself without a proxy, and hooks that Claude Code really runs. |
| ARD-AK | 2026-12-27 | When the model itself does not answer, the retry run ends there, and the job is charged with a failed attempt once a day at most; the limit stays three. |
| ARD-AJ | 2026-12-26 | Installing the plugin and preparing the terminal are two steps. The second is one command that the user runs, `coworker setup`; the plugin only says that it is needed. |
| ARD-AI | 2026-12-26 | tmux 3.2 or later is a prerequisite, like `uv`. Without it walter-worker still records sessions and shows the dashboards, and tells the user. |
| ARD-AH | 2026-12-25 | A scheduled check counts as stopped only when the machine was awake for longer than the check may be late since the last result; time off or asleep does not count. |
| ARD-Y | 2026-12-25 | The twice-a-day run of the lint and the tests is scheduled only on a machine whose setting `check.tests_checkout` names a walter-worker source checkout; other machines get no test run. |
| ARD-X | 2026-12-25 | Every setting can be written in one file, `~/.coworker/walter-worker.json`, with a catalog project's own file over it. The file is asked before the plugin option and the other older places, which all keep working. On an opencode or Cursor machine the file's `profile` decides whether personal skills are linked. |
| ARD-W | 2026-12-25 | The imported skills are a plugin of their own, `mattpocock-skills`, named after the repository they came from and rooted at `import-skills/`; `walter-worker` depends on it too. |
| ARD-V | 2026-12-16 | SDD steering (refusing a tool call, putting instructions or text in front of the model) applies only to projects in the coworker catalog and their worktrees; elsewhere the plugin only records, brings its skills and organizes memory, and touches nothing outside `~/.coworker/`. |
| ARD-U | 2026-12-16 | Every cloud model, including Z.ai in `scripts/polish-loop-driver.sh`, is off by default; a user who wants one turns it on and sets up its API key, in opencode for opencode. |
| ARD-T | 2026-12-15 | `uv` is a prerequisite that the user installs once; walter-worker does not download it. |
| ARD-S | 2026-12-15 | A `coworker service` command installs, restarts and removes the dashboard service and the scheduled `coworker check` on Linux and macOS; the documented uninstall also removes `the-super-lab`. |
| ARD-R | 2026-12-15 | `~/.local/bin/coworker` is a link to `~/.coworker/bin/coworker`; when it is a real file, walter-worker leaves it and asks the user to delete it. |
| ARD-Q | 2026-12-15 | The first session after install shows one message that names both options, how to set them, and that turning on a cloud model sends session content off the machine. |
| ARD-P | 2026-12-15 | This feature succeeds `walter-worker/features/setup-deploy`, whose decisions are struck and whose open questions are closed or moved here. |
| ARD-O | 2026-12-15 | Windows, syncing knowledge between machines, and rewriting the memory feature are out of scope. |
| ARD-N | 2026-12-15 | The Qdrant server stays optional; on Linux and macOS the user installs it by hand, and the installer says how. |
| ARD-M | 2026-12-15 | Uninstall has two levels: by default it removes only the software; `coworker purge` deletes all data, and only when the user asks. |
| ARD-L | 2026-12-15 | A machine with the old install is asked to run the old `uninstall.sh` once; until then the plugin's hooks stay inactive. `install.sh` and `update.sh` are removed; `uninstall.sh` stays for one release. |
| ARD-K | 2026-12-15 | walter-worker writes no `CLAUDE.md` file, neither `~/.claude/CLAUDE.md` nor a project's; it writes only marked blocks in each project's `CLAUDE.local.md`. The global rules template is not distributed. |
| ARD-J | 2026-12-15 | Plugins are named after their repositories: `walter-worker`, `the-super-lab`, `the-super-lab-personal`. |
| ARD-I | 2026-12-15 | The plugins follow the `master` branch and carry no fixed version. |
| ARD-H | 2026-12-15 | One marketplace, kept in the walter-worker repository, lists three plugins. `walter-worker` depends on `the-super-lab`, which holds `skills/` and `import-skills/`; `the-super-lab-personal` is installed separately. |
| ARD-G | 2026-12-15 | The tracker is the user's own private GitHub repository, with each machine's items told apart by a `host:` label, or the local folder `~/.coworker/tracker/`; a public repository is refused. |
| ARD-F | 2026-12-15 | When cloud models are off and a Haiku call fails, the work is queued on the machine and retried at the next session; after three failures it is dropped with a log line. |
| ARD-E | 2026-12-15 | DeepSeek and Gemini are used only when the plugin option `cloud_llm` names one; the default is `off`, an API key alone does not count, and every path that calls a model obeys the same option. |
| ARD-D | 2026-12-15 | A machine has one `coworker`, at `~/.coworker/bin/`, installed by whichever tool comes first; uninstalling a tool does not remove it. |
| ARD-C | 2026-12-15 | opencode and cursor get a standalone script that can install everything on a machine without Claude Code, and reuses an existing `coworker`. |
| ARD-B | 2026-12-15 | Install, update and uninstall are each one step per tool. A machine that uses both Claude Code and opencode takes one step for each. |
| ARD-A | 2026-12-15 | Claude Code gets walter-worker as Claude Code plugins from a marketplace, replacing `setup/install.sh`. |
| ARD-AG | 2026-12-14 | The session-data check fails when a finished reply is missing from the database for more than two hours; it no longer compares the times of the transcript files. |
| ARD-AF | 2026-12-05 | The result of the test run holds the commit, the counts and a verdict, never the output of pytest or ruff. |
| ARD-AE | 2026-12-05 | At session start a passed check is one line for the user and no words for the model. A failure or a stopped check is told to the model too; a failure comes with the reminder that it concerns this machine and not the session's project. A result is recent for 2 hours, and for 36 hours when it is of the test run. |
| ARD-AD | 2026-12-05 | The quick checks and the test run write two result files, and the code is one module that is not named "health". |
| ARD-AC | 2026-12-05 | The quick checks also look at two marks of lost configuration: a `~/.claude.json` that holds only MCP servers, and an installed machine that lists no walter-worker hook. |
| ARD-AB | 2026-12-05 | The session-data check compares Claude Code's transcripts with the stored messages and does not ask for a message from the last 24 hours. |
| ARD-AA | 2026-12-05 | `coworker check` works in cron's environment: the dashboard is asked over HTTP on the port in its service file, `systemctl --user` is never called, and ruff and pytest are started as Python modules. |
| ARD-Z | 2026-12-05 | One command in the package, `coworker check`, replaces the two check scripts outside the repository. The quick checks run every half hour, the test suite twice a day, and the next session start shows the last result. |

## Evidence Appendix

### ARD-AM

The owner asked on 2026-12-27 to import `blader/humanizer` and `op7418/Humanizer-zh`, and that an imported skill shows where it comes from (tracker `cicidi/agent-job-tracker#181`). If the whole folder were one plugin, both would be called `mattpocock-skills:`, which names the wrong source. The names follow the-super-lab's skill-factory DSGN-BE.
Tried the same day with the real `claude plugin` commands in a throwaway home: the three plugins hold four skills, one and one, and no skill is in two of them. Rejected: a folder for each source repository (the skills would move for nothing), and one common name such as `imported` (it names no source).

**Depends on:** ARD-W

### ARD-AL

Runs of `ww check` in temporary home folders on 2026-12-27 passed in four cases where the thing they checked was broken. Claude Code's replies had been lost for 30 hours, and a newer message of OpenCode in the same database, or a newer prompt, hid the loss. The dashboard was down, and the proxy named in `http_proxy` answered with its error page. The plugin was turned off, or `disableAllHooks` was set, so no hook ran. The PRD's first goal is that a check passes only when it looked.

A plugin that the user turned off on purpose now fails, as a stopped dashboard does (DSGN-O): the listener records nothing either way. Rejected: comparing the replies session by session, because a session from before the installation would fail for ever. With the new rule, none of the 2,119 finished replies of the last 30 days on the owner's machine is missing from the database, so it brings no false alarm there. The agent of the test loop chose this rule; the owner confirmed on 2026-12-27 that the check fails for a plugin turned off.

**Depends on:** ARD-AG, ARD-AC

### ARD-AK

ARD-F set the limit at three because "three session events usually fall within a day". They do not on this machine: between 2026-12-13 and 2026-12-27, any three starts or ends of a session in a row took 0.4 minutes in the median, and less than an hour in 94% of the cases (680 events in `~/.coworker/analytics/analytics.db`). An outage or a used-up limit therefore emptied the queue within minutes, which is the silent loss the queue was made to prevent. The agent of the test loop chose this rule on 2026-12-27; the owner has not confirmed it. The limit of three stands, and the queue still cannot grow without bound: a job that gets no answer is dropped on its third such day.

A run ends at the first job that gets no answer, because the next one would ask the same model, and each may wait minutes before the session that just ended is imported. The job tried last goes to the end of the line, so a job that is too long for the model holds up no other job. Rejected: dropping by age alone (it gives up the owner's limit), and a waiting time between runs (a model that answers again would not be asked at the next session).

**Depends on:** ARD-F

### ARD-AJ

The owner asked on 2026-12-26 that installing also brings tmux and its plugins, and that everything works. How to do this was answered for the owner. A Claude Code plugin runs only hooks: they have no terminal to ask on, and on Linux a system package needs the password of the administrator. Rejected: installing from the session-start hook, and a separate shell script, which would have to be fetched and kept up to date by itself.

### ARD-AI

The owner, 2026-12-26: with the team lead in walter-worker, tmux is a must ([tmux ARD-A](../../tmux/decision-history/tmux-decision-history.md)). The number 3.2 is the first version with pop-ups ([tmux CHANGES](https://raw.githubusercontent.com/tmux/tmux/master/CHANGES)). Answered for the owner: a missing tmux stops nothing that can work without it (walter-worker PRD-G). Rejected: refusing to start without tmux.

### ARD-AH

The hook compared the age of the result with the time since the machine's start. That time counts sleep, and no timer runs during sleep, so a laptop that had slept for eight days was told that its check may have stopped. `coworker check` now writes the time awake into each result (design DSGN-G). Rejected: the time since the start alone, which PR #117 had introduced for a machine that was off. Evidence: walter-worker PR #143, commit `b4df329`.

### ARD-Y

Until 2026-12-25 a hand-made cron line ran `coworker check --tests` at 06:15 and 18:15 on the owner's machine, against a copy of the source in `~/.coworker/deploy/walter-worker` (the crontab backup `~/.coworker/backups/crontab-20261214` on that machine). The plugin install replaced the crontab with the services of [ARD-S](#ard-s), which schedule the quick checks only, and the test run stopped without a decision.
The installed command cannot run it: `coworker check --tests` ended with "is not a source checkout: no tests folder", and the Python of the installed package has neither pytest nor ruff (checked on that machine on 2026-12-25).
The owner asked for the test run to be scheduled again (session 87888f96, 2026-12-25) and, shown the two options, said to finish the work; the agent had recommended this one.
Reason to keep a local run beside CI: on 2026-12-16 at 18:18 it reported one failed test, the mem0 missing-key test, which CI did not run because CI skips the tests that need mem0 (`~/.coworker/logs/harness-check.log` on that machine; the test was removed in pull request 137).
The test tools come from `uv` ([ARD-T](#ard-t)): an environment made from the checkout's own `[test]` extra, kept outside the checkout, with ruff at the version `.github/workflows/ci.yml` pins. Tried on 2026-12-25: an unpinned ruff (0.17.8) reported 598 findings where the pinned one (0.15.21) reported none.
Rejected: dropping the test run (CI would be the only run, and it skips the tests named above); scheduling it on every machine (a machine without a source checkout has nothing to test); keeping the copy in `~/.coworker/deploy/` (nothing updates it: it stood at commit `9261347` of 2026-12-16 nine days later). The design is in DSGN-G.

### ARD-X

**后来的修改。** [core-cli ARD-Q and ARD-V](../../core-cli/decision-history/core-cli-decision-history-02-settings-page.md) (2026-12-28, not built): the file becomes `ww-config.json`, and the older places end.

The owner's PRD of 2026-12-23 (items P0-2, P0-3, P1-8, P2-1 and P2-2; given in session 4f144b5f on 2026-12-25, not kept in this repository) asks that walter-worker run the same on a personal and a company laptop, that settings live in one place, and that `coworker config show` list every value and where it came from.
Before this, settings were in four kinds of place: environment variables, the `options:` section of `~/.coworker/coworker.yaml` ([ARD-E](#ard-e)), empty marker files such as `~/.coworker/notify-off`, and a `tracker:` line in a CLAUDE.md file (design DSGN-C, DSGN-E, DSGN-L at `f4fde25`).
The order, the keys and the limits on a project's file are in design DSGN-M. A project's file is read only in a catalog project, and never for a setting that decides where data goes; otherwise a cloned repository could switch a cloud model on.
This changes [ARD-E](#ard-e) in one point: ARD-E rejected a setting that is edited only in a file. The plugin option stays, so editing a file is still not the only way, but the file is now read first and can allow a cloud model by itself. Both the option and the file belong to one machine, which was ARD-E's reason for the option.
Rejected: new keys in `coworker.yaml` (the PRD names a JSON file; a hook has no YAML parser without the package and already reads `sdd_scope` there with a regular expression, `feature_gate.py` `everywhere()`), and reading a project's file in any folder.
Not built: `session.storage.type` takes only `sqlite`, `llm.provider` only `claude` and `off`, and nothing reads `tracker.url` or `tracker.auth` yet; the PRD also names postgres, jsonl and Jira. The rules file of `skills.rules_file` has a format made for this change, because the format of the earlier harness's `skill-rules.yaml` was not at hand.

### ARD-W

The owner wants a skill's name to show where it comes from, as a package name does: his own skills as `the-super-lab:`, personal ones as `the-super-lab-personal:`, imported ones by their original repository (2026-12-25, session 8613cccd; the-super-lab skill-factory ARD-I).
Tested the same day with the real `claude plugin` commands in a throwaway home: a plugin rooted at the repository root also loads `skills/`, so the owner's 13 skills appeared under `mattpocock-skills:` as well.
Rooted at `import-skills/` it holds exactly the four imported skills. the-super-lab's skills call wayfinder and implement, so the plugin is a dependency of `walter-worker`, and `--prune` removes it too.
Cost: an imported skill can no longer point at a the-super-lab file by path. Rejected: one prefix for every skill (a name would not say whose skill it is) and the name `the-super-lab-import`.
Known risk: `mattpocock/skills` publishes a plugin of its own that is also named `mattpocock-skills` (version 1.3.2 on 2026-12-25). The owner kept the name knowing this; the marketplace description says these are changed copies. Installing both on one machine is untested.

Later change: [ARD-AM](#ard-am): the folder now holds skills of three repositories, so this plugin names its four skills instead of taking the whole folder.

### ARD-V

The owner's requirement: other people may already have Claude Code and many skills, and installing walter-worker must not overwrite their Claude config or skills or change how their Claude behaves. The tool is there to monitor Claude, install the owner's skills, help users follow SDD and organize memory. A review of the hooks on 2026-12-16 found that the feature gate refused edits in every git checkout without a FEATURE block, and that the session-start and correction hooks put text in front of the model in every folder (design DSGN-L lists each hook). The catalog is the opt-in because it already lists the owner's projects, so the behavior on them stays the same, and a new user adds a project with one command. Rejected: a global on/off switch, which would make the owner's machine and a new user's machine differ by a setting that is easy to forget; and steering everywhere, which breaks the requirement.

### ARD-U

The review found that `scripts/polish-loop-driver.sh` sends the repository to Z.ai's GLM model through opencode (review finding R13, design QUES-D). On 2026-12-16 (session ecbbe90a) the owner said all such models stay off by default, and that on opencode the user configures the API key themselves. `cloud_llm` therefore gains the value `zai`. Rejected: deleting the script.

### ARD-T

Decided by the agent. A hook that downloads and runs an installer from the internet runs code the user never saw, at a moment the user is not watching. uv is a single command to install and is already common for Python tools. The hook looks for `uv` on the PATH and in `~/.local/bin`, `~/.cargo/bin` and `/opt/homebrew/bin`, and when it finds none it shows the one-line install command. Rejected: bootstrapping uv from the hook.

### ARD-S

Decided by the agent. Today the dashboard's systemd unit and the cron line for `coworker check` are set up by hand, and nothing restarts the dashboard after an update or removes either one; after a purge, cron would keep calling a deleted program (review findings R8, R15). `claude plugin uninstall` removes a plugin that was installed as a dependency only with `--prune` ([Claude Code CLI reference](https://code.claude.com/docs/en/plugins/cli-reference)). Rejected: documenting manual setup, which every machine would repeat.

### ARD-R

The owner chose a link over editing the shell start-up file, and chose to be told rather than have an old real file replaced. `~/.coworker/bin` is not on any PATH, and the plugin's own `bin/` folder comes after the user's PATH entries, so an old pip-installed `coworker` would win (review finding R7). Rejected: adding a PATH line to `~/.zshrc` or `~/.bashrc`; replacing a real file without asking.

### ARD-Q

Claude Code asks for a plugin option at install only when the option is required and has no default; the shell command never asks ([plugin research](../raw/research/plugin-capabilities.md) §2, review finding R3). The owner chose a one-time message at the first session and asked that it say plainly what a cloud model would receive. Rejected: making `tracker_repo` required, which would push users who want the local folder through a dialog and would still not show in a shell install.

### ARD-P

The feature `walter-worker/features/setup-deploy` already specified the three scripts this feature removes (review finding R2). The owner chose to make this feature its successor. Its ARD-A to ARD-F are struck there and point to its new ARD-G. Its open questions A, C and E to K are closed because they concern code that is removed; its QUES-B moves here as QUES-C; its QUES-D is closed, and its lesson (uninstall once deleted `.env` and other user files) is kept in the design's purge rules. Its ARD-F, that `import-skills/` installs beside `skills/`, carries over in ARD-H. Rejected: moving this feature under setup-deploy as a sub-feature.

### ARD-O

The owner accepted the out-of-scope list. Rejected: Windows support (the owner's machines are Linux and macOS); syncing knowledge, which contradicts PRD-B; changing what the memory feature does, which belongs to the memory-platform feature.

### ARD-N

Memory uses an embedded Qdrant store in `~/.coworker/` unless `COWORKER_QDRANT_URL` points to a server (`src/coworker/memory/mem0_client.py:84-90` at `44112ad`), so the server is optional. Today's server setup is Linux-only and manual (`setup/qdrant/README.md`). Qdrant publishes macOS builds and listens on all network interfaces by default ([macOS research](../raw/research/macos-gaps.md), row 5), so the printed steps bind it to `127.0.0.1`. Rejected: shipping a Qdrant service, which adds code for an optional part.

### ARD-M

The owner said uninstalling has two meanings, removing the software and removing all memory, and that the default is the first. Claude Code documents no hook that runs at plugin uninstall ([plugin research](../raw/research/plugin-capabilities.md) §6), so data could not be deleted there anyway. This machine's `~/.coworker/` holds 5.6 GB (`du -sh`, 2026-12-15). Rejected: documenting only `rm -rf ~/.coworker`, which is easy to forget and leaves API keys in `.env`.

### ARD-L

This machine's manifest lists 151 files and 8 hooks (`~/.coworker/install-manifest.json`, 2026-12-15), and `setup/uninstall.sh` removes exactly what a manifest lists. Rejected: the plugin cleaning the old install itself, which would edit `settings.json` and delete files unseen; a one-time `coworker migrate` command, which adds code that runs once per machine.

### ARD-K

The owner chose to keep each machine's `~/.claude/CLAUDE.md` as it is and let coworker write only `CLAUDE.local.md`, then chose not to distribute the 7,418-character rules template. The review found that coworker also writes a STATIC block into a project's `CLAUDE.md` (`src/coworker/adapters/claude.py:366` at `44112ad`) and that `coworker init` writes whole files (review finding R12); following the owner's rule, both move to `CLAUDE.local.md`. Rejected: injecting the template at each session start (it would live in no file) and a template block in every `CLAUDE.local.md` (copies in every project, with no uninstall hook to remove them).

**后来的修改。** The private file will be called `AGENTS.local.md` ([walter-worker ARD-V](../../walter-worker/decision-history/walter-worker-decision-history-02-project-files.md#ard-v)). The rest stays.

### ARD-J

Plugin skills always carry the plugin name as a prefix, such as `/walter-worker:dashboard` ([plugin research](../raw/research/plugin-capabilities.md) §5). The owner preferred names that show which repository a skill comes from. Rejected: short names such as `ww` and `lab`.

### ARD-I

The owner wants a skill change pushed to `master` to reach every machine without touching another repository. Without a `version` field, Claude Code treats each commit as a new version ([plugin research](../raw/research/plugin-capabilities.md) §4). Rejected: pinning the-super-lab to a commit in the marketplace, which adds a step to every skill change.

### ARD-H

One marketplace can list several plugins, and a plugin listed under `dependencies` is installed with its parent ([plugin research](../raw/research/plugin-capabilities.md) §7). Keeping the personal plugin out of `dependencies` keeps it off work machines and other people's machines. Both repositories are public (`gh repo view`, 2026-12-15). The review found that the first draft left out `import-skills/`, which holds wayfinder, implement, prototype and domain-modeling, and that a plugin rooted at `skills/` loads nothing (review finding R1); the plugin is therefore rooted at the-super-lab repository and lists both folders. Rejected: two marketplaces (two installs) and one merged plugin (the-super-lab would stop being the single source of its skills, and personal skills could not be left out).

Later change: [ARD-W](#ard-w) moved `import-skills/` out of the `the-super-lab` plugin into a plugin of its own, so the marketplace lists four plugins and `the-super-lab` lists `skills/` only.

### ARD-G

A GitHub issue tracker has no folders, so the owner chose a label per machine, and a local folder under `~/.coworker/` when no repository is given. The owner also ruled that the repository must be private: a public one is refused with a message and the local folder is used, which keeps today's rule (`src/coworker/handoff.py:366-367` at `44112ad`). Following those rules, the agent decided that a project's own `tracker:` line still overrides the option, that each machine keeps its own main issue per feature, and that wayfinder and spec-ticket use the same local folder. Rejected: one repository per machine (more repositories to create and name), files in folders inside the repository (it would rewrite the tracker), and a warning without refusal for public repositories.

### ARD-F

The owner chose queue-and-retry over skipping, which silently loses memory when the network is unreliable, and over reporting the error, which interrupts the user and is not seen at session end. The owner set the limit at three; three session events usually fall within a day, so a job that still fails is unlikely to succeed later and the queue cannot grow without bound.

Later change: [ARD-AK](#ard-ak): a model that does not answer counts once a day.

### ARD-E

**后来的修改。** [core-cli ARD-T](../../core-cli/decision-history/core-cli-decision-history-02-settings-page.md#ard-t) (2026-12-28, not built; QUES-AN there): the option of the plugin is given up for the settings page.

At `44112ad` memory extraction sends up to 50 kB of unredacted transcript to DeepSeek and then Gemini whenever Haiku fails and their keys are set, and two helper scripts call DeepSeek directly ([outbound research](../raw/research/outbound-data-paths.md)). A plugin option belongs to one machine. Because only hooks see plugin options directly, every other path reads a copy that the session-start hook keeps in `~/.coworker/coworker.yaml` (design DSGN-C). Rejected: a setting edited only in `coworker.yaml` and two independent switches. This changes the model chain the memory platform records in memory-platform ARD-B (design QUES-B).

Later change: [ARD-X](#ard-x) added `llm.fallback` in `~/.coworker/walter-worker.json`, which is asked before the `cloud_llm` option; the option still works when the file does not name a model.

### ARD-D

The owner required one `coworker` per machine. The research recommended the plugin's own data folder, which uninstall removes ([CLI research](../raw/research/cli-with-plugin.md)); that fails when the opencode script installed first, or when Claude Code is removed while opencode still needs the tool. A fixed path that neither uninstall touches keeps one copy in every order. Rejected: the plugin's data folder with take-over logic in both installers.

### ARD-C

The owner said some machines use only opencode or cursor, so the script fetches both repositories and installs `coworker` when none exists. Rejected: a script that only links to what the Claude Code plugin installed, which would not work on those machines.

### ARD-B

The owner asked for each action to be one step. A plugin cannot install files for opencode or cursor that its own uninstall would remove, so a machine with both tools takes one step per tool. Rejected: letting the Claude Code plugin also copy skills for opencode and cursor, which brings back hand-written cleanup.

### ARD-A

The owner first chose an installer script, then switched to plugins so that maintenance stays simple. Claude Code's plugin system registers hooks and skills, updates them and removes them, which is most of what the 1,532 lines in `setup/*.sh` do today (`wc -l`, `44112ad`). Rejected: a prompt that tells Claude to install walter-worker (not repeatable, unreliable to uninstall) and the bash installer (its manifest and hook-merging code caused the data-loss bugs recorded in `setup/uninstall.sh`).

### ARD-AG

Opening a session changes the transcript file without ending a reply, so the check could fail after every break of more than two hours: 45 of 45 failures in December 2026 were false. The check now reads when each reply ended. A reply that is still running, and a session that a script started, are left out. Rejected: comparing the time of the newest transcript file with the newest stored message, the first form of [ARD-AB](#ard-ab). Evidence: walter-worker PR #117, commit `cadf3da`; `tests/python/test_cli_check.py` `test_session_data_passes_when_nothing_was_finished_since`.

### ARD-AF

The old script kept the first 2000 characters of the test output. That lost the cause of a failure, and a session start would have put anything a test printed into the model's context. Rejected: keeping raw output in the result. Evidence: the review (`docs/features/walter-worker/research/2026-12-05-harness-loop-batch7-advocate.md` at `07fe388`), sections 2 and 3; walter-worker PR #52.

### ARD-AE

The model reads `additionalContext`, so a pass reported there costs context in every session; `systemMessage` is meant for the user and costs none. Without the reminder, an agent in an unrelated project would start to repair walter-worker. Rejected: a sentence for the model on every result, and a limit of two days, which is too loose for a check that runs every 30 minutes. No record was found, then or since, that `systemMessage` is displayed at session start (design QUES-G). Evidence: the review (`docs/features/walter-worker/research/2026-12-05-harness-loop-batch7-advocate.md` at `07fe388`), section 3; walter-worker PR #52.

### ARD-AD

With one file, each quick run would have to read the last test result and write it back. The dashboard already has a Data health page and a `/api/v2/health` request that mean something else. Rejected: one result file, and a second module `healthcheck.py`. Evidence: the review (`docs/features/walter-worker/research/2026-12-05-harness-loop-batch7-advocate.md` at `07fe388`), section 5; the research (`docs/features/walter-worker/research/2026-12-05-harness-loop-batch7.md` at `07fe388`), "Outcome".

### ARD-AC

`coworker sync` left a `~/.claude.json` with only `mcpServers` from July to December 2026. "Every listed hook exists" is true for an empty list, which is what a wiped `settings.json` looks like. Rejected: a check that the number of MCP servers has not dropped to zero, which the review proposed (why the code tests for other keys is UNKNOWN), and checks of hidden skills and of memory recall. Evidence: the review (`docs/features/walter-worker/research/2026-12-05-harness-loop-batch7-advocate.md` at `07fe388`), section 4; the research (`docs/features/walter-worker/research/2026-12-05-harness-loop-batch7.md` at `07fe388`), "Outcome".

### ARD-AB

The owner's database had 14 gaps of more than 24 hours in 90 days, the longest 375 hours, so the first session after a day off would have opened with a false failure. Rejected: the 24-hour rule. Evidence: the review (`docs/features/walter-worker/research/2026-12-05-harness-loop-batch7-advocate.md` at `07fe388`), section 4.

Later change: [ARD-AG](#ard-ag) replaced the time of the transcript file with the time a reply ended.

### ARD-AA

In cron's environment `systemctl --user` failed with "Failed to connect to bus", which would have brought back the false "dashboard down", and `ruff` was not on the search path while `python3 -m ruff` worked. The dashboard's service had an override file that replaced its start command, so the port is read from there too. Rejected: `systemctl --user is-active`, `systemctl show`, and starting `ruff` by its name. Evidence: the review (`docs/features/walter-worker/research/2026-12-05-harness-loop-batch7-advocate.md` at `07fe388`), section 1.

Later change: the services of [ARD-S](#ard-s) took the place of cron, and `uv` starts the test tools where the installed Python has none ([ARD-Y](#ard-y)).

### ARD-Z

Two scripts ran from cron every 30 minutes. Both asked the dashboard on port 8080 while it ran on 8099, which gave 3124 false "dashboard down" lines, and nobody read their output. Asked with options on 2026-12-05, the owner chose to merge them, fix the port, drop the checks that no longer meant anything, run the suite twice a day and show the last result at every session start. Dropped on purpose: a search for secrets and an import check, which CI does on every pull request, and `ruff --fix` on a schedule. The other options that the owner was offered are UNKNOWN. Evidence: the research (`docs/features/walter-worker/research/2026-12-05-harness-loop-batch7.md` at `07fe388`), "The owner's decision", "What exists" and "Dropped on purpose"; walter-worker PR #52.

Later change: [ARD-Y](#ard-y) limits the scheduled test run to a machine that names a source checkout.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.13.4 | 2026-12-28 | ARD-K: the private file gets a new name (cicidi/walter-worker#286) |
| 0.13.3 | 2026-12-28 | ARD-X and ARD-E name the later decisions of core-cli (cicidi/walter-worker#302) |
| 0.13.2 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.13.1 | 2026-12-27 | ARD-AL confirmed by the owner |
| 0.13.0 | 2026-12-27 | ARD-AM added: one plugin for each source of imported skills |
| 0.12 | 2026-12-27 | ARD-AL added: a check passes only on what it names |
| 0.11 | 2026-12-27 | ARD-AK added: an outage counts once a day |
| 0.10 | 2026-12-26 | ARD-AI and ARD-AJ added (tmux is required; `coworker setup`) |
| 0.9 | 2026-12-26 | Links to deleted documents name their path and commit instead (walter-worker ARD-L) |
| 0.8 | 2026-12-25 | ARD-Z to ARD-AH added (the health check, from the draft in walter-worker PR #141) |
| 0.7 | 2026-12-25 | ARD-Y added (the test run is scheduled only where a source checkout is named) |
| 0.6 | 2026-12-25 | ARD-X added (one settings file); ARD-E gets a later-change note |
| 0.5 | 2026-12-25 | ARD-W added (imported skills are the `mattpocock-skills` plugin); ARD-H gets a later-change note |
| 0.4 | 2026-12-16 | ARD-V added (SDD steering only in catalog projects) |
| 0.3 | 2026-12-16 | ARD-U added (Z.ai off by default) |
| 0.2 | 2026-12-15 | After the spec review: ARD-P to ARD-T added; ARD-E, ARD-F, ARD-G, ARD-H, ARD-K, ARD-N rewritten (never published, so rewritten in place) |
| 0.1 | 2026-12-15 | ARD-A to ARD-O recorded from the planning map `cicidi/agent-job-tracker#62` |
