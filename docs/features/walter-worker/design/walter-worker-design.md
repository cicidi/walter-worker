---
feature: walter-worker
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# walter-worker — Design

Requirements are in the [parent PRD](../prd/walter-worker-prd.md). Decisions that span areas are in the [parent decision history](../decision-history/walter-worker-decision-history.md). Each area's behavior is in its own design, linked below; this page holds the module map, the rules that apply to every area, and the [glossary](#glossary).

## Problem Statement

AI coding tools each keep their own configuration, skills, and history in their own formats and places. Without one owner, configurations drift, skills duplicate, past sessions are forgotten, and a tool that writes another tool's files can destroy the user's own settings.

## Solution

One package owns the machine-side setup. Each area is a feature with its own specification, so a change can be checked against a small contract. The areas share three rules (DSGN-B), and share the user's home folder layout under `~/.ww/`.

## User Stories

The user stories are in the [parent PRD](../prd/walter-worker-prd.md#user-stories) and in each area's PRD.

## Implementation Decisions

The specifications were backfilled on 2026-11-24 from the code at `a0f4ce0`, so each area describes what the code does today and records every gap against its requirements as an Open Question rather than hiding it (ARD-B).

## Design

### DSGN-A — Module map

| Area | Code | Specification | Parent requirement |
|---|---|---|---|
| Install, update, uninstall, services, health check | `hooks/session-start.sh`, `setup/`, `src/ww/service.py`, `cli_setup.py`, `cli_check.py`, `purge.py`, `migrate.py` | [install-and-uninstall design](../../install-and-uninstall/design/install-and-uninstall-design.md) | PRD-A |
| Configuration commands, settings file and sync | `src/ww/cli.py`, `settings.py`, `cli_config.py`, `config.py`, `adapters/`, `semantic_merge.py`, `backup.py` | [core-cli design](../../core-cli/design/core-cli-design.md) | PRD-B |
| tmux: configuration, names, save and restore | `src/ww/tmux/`, `cli_tmux.py`, `tmux_sessions.py` | [tmux design](../../tmux/design/tmux-design.md) | PRD-Q |
| The Claude status bar | `src/ww/analytics/draw_status.py` | [claude-status-bar design](../../ui/features/claude-status-bar/design/claude-status-bar-design.md) | PRD-R |
| Features | `src/ww/features/` | [feature-system design](../../feature-system/design/feature-system-design.md) | PRD-C |
| Session capture and import, relations between sessions | `src/ww/analytics/`, `cli_session.py` | [analytics-listener design](../../analytics-listener/design/analytics-listener-design.md) | PRD-D |
| Web dashboard | `src/ww/dashboard/` | [web-dashboard design](../../ui/features/web-dashboard/design/web-dashboard-design.md) | PRD-D |
| Terminal dashboard | `src/ww/tui/`, `cli_tui.py` | [terminal-dashboard design](../../ui/features/terminal-dashboard/design/terminal-dashboard-design.md) | PRD-R |
| Memory and knowledge | `src/ww/memory/`, `analytics/knowledge.py` | [memory-platform design](../../memory-platform/design/memory-platform-design.md) | PRD-E |
| Review loop | `src/ww/autoworker/`, `cli_autoworker.py` | [autoworker design](../../autoworker/design/autoworker-design.md) | PRD-F |
| The lead of a feature, teams and the list of running sessions | `src/ww/lead.py`, `cli_lead.py`, `analytics/roster.py` | [walter-worker-swarm design](../../walter-worker-swarm/design/walter-worker-swarm-design.md) | PRD-I |
| Developer tooling: the repository's checks, tests and scripts | `.github/workflows/`, `tests/`, `.githooks/`, `scripts/` | [the part of this design](walter-worker-design-dev-tooling.md) | PRD-J to PRD-P |
| Agents beside Claude Code: what a session of Codex is given | `AGENTS.md`, `src/ww/analytics/hooks/` | [the part of this design](walter-worker-design-other-agents.md) | PRD-AA, PRD-AD |
| The project's two files (planned) | `src/ww/project_files.py` | [the part of this design](walter-worker-design-project-files.md) | PRD-AE to PRD-AS |

<a id="dsgn-k"></a>

### DSGN-K — The order of the specifications

The specifications have two levels, and a feature has at most three sub-features (ARD-M). `docs/INDEX.md` lists them as chapters. The folder names carry no numbers.

| Chapter | Feature | What it is about |
|---|---|---|
| 0 | walter-worker | the overview, the shared rules, the glossary, developer tooling |
| 1 | install-and-uninstall | installing, updating, removing |
| 2 | tmux | the terminal every session runs in: names, colors, save and restore |
| 3 | core-cli | configuration, the project catalog, skills |
| 4 | feature-system | daily work: features, handoff, rules |
| 5 | ui | what the user sees; sub-features claude-status-bar, web-dashboard, terminal-dashboard |
| 6 | analytics-listener | recording and importing the sessions the pages show |
| 7 | memory-platform | lessons and the knowledge graph |
| 8 | walter-worker-swarm | several sessions together |
| 9 | autoworker | unattended runs |

### DSGN-B — Rules every area follows

Three rules span the areas. First, a component that runs inside an AI tool's session (a hook) ignores its own failures, so the session continues; each area lists where it does not yet meet this rule, which implements PRD-G. Second, a command that overwrites a user-visible file copies it first under `~/.ww/backups/<timestamp>-<label>/`, restorable with `ww restore <label>`. Third, every place session content is sent to an outside service is listed in the area's design; today that is the memory platform's language-model calls, the review loop's `claude` sessions, and three scripts of the repository ([DSGN-J](walter-worker-design-dev-tooling.md)), which implements PRD-H.

The package installs one program under two names, `ww` and `coworker` (PRD-X). `coworker` is the older one and is taken out in steps (ARD-P):

| Step | What | State |
|---|---|---|
| 1 | Every text, skill and message says `ww`. Started as `coworker`, the program names `ww` in one line on standard error, and only to a terminal, because hooks and timers call it too | built (IMPL-J) |
| 2 | What is installed runs `~/.ww/bin/ww`. After a build `ww migrate names` changes the old path in the status line, the services and the tmux file | built (IMPL-J) |
| 3 | The folder becomes `~/.ww/`, the variables `WW_*`, the Python package `ww`, and the service `coworker-qdrant` becomes `walter-worker-qdrant` (DSGN-L) | built (IMPL-K to IMPL-Q) |
| 4 | The command `coworker` goes | waits until every machine of the owner has steps 1 to 3 and the-super-lab uses the new names (IMPL-S, IMPL-R) |

Stored calls, hooks and timers of earlier versions keep the old name, so the code that looks for them knows both.

### DSGN-C — Shared home layout

In every specification `~/.ww` means the folder in use. On a machine that has not moved, that is `~/.coworker` (DSGN-L).

Until 2026-12-27 the package was in `src/coworker`, so a citation of an earlier commit names a file there.

| Path | Owner |
|---|---|
| `~/.ww/coworker.yaml`, `project.yaml`, `features/` | core-cli, feature-system |
| `~/.ww/analytics/` (hooks, session files, database, traces) | analytics-listener |
| `~/.ww/memory/`, `pending/`, `safety/` | memory-platform |
| `~/.ww/backups/` | every area that overwrites files |
| `~/.ww/walter-worker.json` | core-cli |
| `~/.ww/install-manifest.json` | install-and-uninstall (written by the old install) |

<a id="dsgn-d"></a>

### DSGN-D — Which feature a change belongs to

A change is specified in the feature that owns the code it changes, by the module map (DSGN-A). A batch of fixes that touches several areas is not a feature: each fix goes to its own area. The repository's own checks, tests and scripts are specified in this parent feature, in the part [developer tooling](walter-worker-design-dev-tooling.md). `prd-2026-12-23-fixes` was such a batch; it has no documents, and its pull requests are spread over the areas below. Four borders are easy to miss:

- What a setting does is written with the feature that reads it; the file and the `config` commands are core-cli's.
- A page of the dashboard is web-dashboard's, even when it shows another feature's data. The code, older pull requests and the list below call it `analytics-dashboard`, its name until 2026-12-26. Which of its parts holds an identifier is in its [DSGN-DW](../../ui/features/web-dashboard/design/web-dashboard-design.md#dsgn-dw).
- What stands in tmux's configuration is tmux's; that `ww setup` installs it is install-and-uninstall's. How Claude Code's status bar looks is claude-status-bar's.
- What a hook tells or refuses about features and skills is feature-system's; that the hook runs at all is install-and-uninstall's.

Pull requests 124 to 164 of walter-worker, by the feature that specifies them. Numbers 137 and 139 changed only tests, 151 and 157 were closed without a merge, and 141 was not merged: five areas of it were checked against the code and written into existing features (ARD-K).

| Pull requests | Feature | What they are about |
|---|---|---|
| 124, 125, 126, 127, 128, 130, 131, 132, 135, 136 | analytics-dashboard | Live page: cards, answers from the page, file panel, skill waves |
| 129, 134, 138, 140 | install-and-uninstall | the plugin install and the move from the old one |
| 133 | feature-system, analytics-dashboard | feature flags and their page |
| 142, 164 | analytics-dashboard | the note at the start of a session: the memory search is no longer named, `ww search` is |
| 143, 152, 159 | install-and-uninstall | the scheduled check, the test run and the services |
| 144, 154 | core-cli, memory-platform, feature-system, install-and-uninstall | the settings file; the model switch and the redaction; the gate and the skill rules; the profile and the old uninstall script |
| 145 | feature-system | reading the marker `WW-FEATURE` |
| 146 | analytics-dashboard | unused endpoints removed |
| 147 | memory-platform | skill drafts described in Chinese |
| 148, 158 | analytics-dashboard | searching the text of recorded sessions |
| 149, 150, 155, 161 | walter-worker-swarm | tech lead, teams, roster |
| 153 | feature-system | naming a parent folder's `CLAUDE.local.md` |
| 156 | install-and-uninstall, analytics-listener | start without the memory extra; test results |
| 160 | core-cli, feature-system | owners and deploy facts in the catalog; the context a session gets |
| 162 | analytics-dashboard | use by period and the two graphs |
| 163 | core-cli, feature-system, memory-platform | skill import and the status line; writing the marker; what `off` stops |

### Sub-problem ownership (子问题归属)

This is an orchestration design: each area design carries its own ownership table, so the table does not apply here.

## Testing Decisions

Each area's test plan lists its cases; the [parent test plan](../test-plan/walter-worker-test-plan.md) lists how to run them all.

## Out of Scope

The terminal program and skill authoring are outside this feature, as stated in the [parent PRD](../prd/walter-worker-prd.md#out-of-scope).

## Further Notes

The documents from before the current spec standard were deleted on 2026-12-26. Their last version is at commit `07fe388`, and a document that still needs one as evidence names its path there (ARD-L). `docs/features/self-evolving-agent/wrong-history/` stays, because `src/ww/memory/wrong_history.py` reads and writes it.

## Alternatives Considered

One large specification for the whole package was rejected: it would exceed the size limit, and a reader checking one change would have to load all of it.

## Drawbacks

Facts that span areas, such as the home folder layout, live here and must be kept in step with the areas.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| The specifications drift from the code again | Each area cites the commit it was checked against |

### DSGN-L — The folder, the variables and the package

Step 3 of DSGN-B, which implements PRD-X. The hard part is that sessions run while it happens, and the-super-lab, older plugin versions and the user's own files name `~/.coworker`. So nothing that worked before may stop:

- **One place for the names.** One module answers where the folder is and what a variable holds; one shell file does the same for the hooks. A guard test finds other code that writes the folder's name or a variable's old name. The module uses only the standard library and runs on Python 3.9, so a script that runs before the package is built loads it by its path.
- **The exceptions.** Some files can use neither: `hooks/hooks.json`, the two shipped tmux files and the block in the user's tmux file, `session-end.ts` for OpenCode, the Qdrant unit and `setup/opencode-cursor.sh`. They keep `~/.coworker`, which works on every machine as long as the link is there.
- **The folder.** The new folder is `~/.ww`, and `~/.coworker` stays as a link to it, so a running session, an open database and an older hook keep working. The move first makes the link under the new name and then swaps the two names in one call (`renameat2` with `RENAME_EXCHANGE`), so no hook finds the old name missing. A second run changes nothing, and a run that was stopped before the swap is finished by the next one. On a Mac the call is `renamex_np` with `RENAME_SWAP`. The move ran there once, on a machine of GitHub ([run of 2026-12-28](https://github.com/cicidi/walter-worker/actions/runs/52367611818)); on a Mac of the owner it has not run.
- **Without that call.** The folder is renamed and then the link is made. When a hook made a new `~/.coworker` in between, its files are moved in; a file that is in both goes to `backups/` and is named. `~/.ww` is in use at that time, so a file that comes there only then counts as well: nothing in it is replaced. When the link cannot be made, the folder is renamed back.
- **Which folder counts.** Our folder holds a file `.walter-worker`, written when the folder is made or just before it is moved. `~/.ww` counts when it holds that file; otherwise `~/.coworker` counts, on a new machine too, and one line says why. When both are real folders, `ww check` names the second one.
- **The removal.** Only `ww purge` removes the folder and the link. The uninstall leaves both, because it never deletes data (install-and-uninstall ARD-M).
- **What it would do.** `ww migrate names --dry-run`, with or without `--folder`, prints one line for each change the real run would make, and makes none.
- **When it moves.** Only when the owner runs `ww migrate names --folder`, never by a plugin update on its own. A new machine gets `~/.ww` from the start, with the link `~/.coworker`, because the-super-lab still reads the old path (ARD-Q). Whatever makes the folder makes the link in the same step.
- **What is rewritten.** After the move the status line, the services that `ww service install` wrote and the two links in `~/.local/bin` name `~/.ww`. The links to skills change at the next update of `opencode-cursor.sh`. Code that looks for a stored link compares the file name and the folder it leads to, not the text. What is written names the folder in use, never a fixed one.
- **The folder in a project.** `<project>/.ww/` is read first and `<project>/.coworker/` after it, in each folder on the way up. The program never moves it, and the file keeps the name `coworker.yaml` (ARD-Q).
- **The variables.** `WW_<NAME>` counts first and `COWORKER_<NAME>` after it, so the user's shell profile or service file keeps working. `ww check` names each old one that is set. A program that our program starts gets both names, because its hooks can be older. `ww migrate names` renames the variable in our own services.
- **The package.** `src/coworker` becomes `src/ww`. A small package `coworker` stays and leads to it, because hooks of an older plugin version run `python -m coworker.…` with the new build. It is an import hook that returns the real module of `ww`, so a module is never loaded twice; it can also run one with `-m`, and it leaves the module its own `__spec__` and `__loader__`.
- **New hooks with an older build.** A resumed session does not build, so this happens in normal use. The hooks then read the source that lies beside them in the plugin.
- **Memory servers.** A memory server that runs from an editable checkout has to be restarted when the renamed source reaches that checkout. The owner says when.
- **The service.** `coworker-qdrant.service` was made by hand from this repository's file. The file and the instructions get the new name, and the instructions say to disable and delete the old unit first, because two units would share one port and one store. The unit on a machine is the user's; `ww check` and `ww purge` look for both names.
- **The end.** The link, the package `coworker` and the variables `COWORKER_*` are removed with step 4 or after it, when `ww check` finds no use of them on any machine of the owner. It looks at services and their drop-ins, tmux, cron and the memory server's entry (ARD-Q).

The names are taken from the owner's words, "use `ww` for all" (ARD-P). `walter-worker.json` and the services `walter-worker-*` keep the product's name.

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| **QUES-A** | Should the legacy documents in `prd/`, `design/`, `decision-history/`, `plan/`, `spec/`, `state/`, and `work-review/` be folded into the areas and removed, renamed to the current standard, or kept as they are? | Removed, by the owner's decision of 2026-12-26 (ARD-L). | cicidi | no |
| **QUES-B** | The areas record 7 blocking questions: analytics-listener QUES-A, QUES-I, QUES-K; core-cli QUES-T, QUES-X; memory-platform QUES-A, QUES-J. Which are fixed first? | Counted in the area designs on 2026-12-27 (14 on 2026-12-25); earlier, walter-worker PRs #17, #19, #20, and #21 cleared six others; PRs #22 and #23 cleared memory-platform QUES-I and analytics-listener QUES-J. | cicidi | no |
| QUES-C | The commit hook `.githooks/pre-commit` refuses a deleted `SKILL.md`, or one without a version, with no message; it reads the working file and not the staged one; and its check for an unchanged text never skips. Fix these before the hook is installed? | All three were seen in a throwaway repository on 2026-12-25 (DSGN-I). Whether to install the hook is core-cli QUES-AC. **Answer (2026-12-26, the lead, on the owner's order to decide):** yes, and CI makes the same check, so nobody has to install the hook. Built 2026-12-26 (IMPL-I). | cicidi | no |
| QUES-D | `scripts/seed_dashboard.py` deletes every row of eight tables of the analytics database that is in use, with no question and no copy. Make it refuse the default database, make it copy the file first, or delete it? | It refuses the database in use (DSGN-J, built by IMPL-H on 2026-12-26). | cicidi | no |
| QUES-E | Nine of the ten scripts have no caller, and three of them no longer fit the repository. Which are kept, and which are deleted? | Listed in DSGN-J. `migrate_frontmatter.py` has done its work and would now remove a key from three skills; `bridge_to_obsidian.py` deletes notes without a copy. **Answer (2026-12-26, the lead, on the owner's order to decide):** the three that no longer fit the repository go; the others stay. Built 2026-12-26 (IMPL-I). | cicidi | no |
| QUES-F | Some tests still read the developer's real home folder or write into it. Give every test a temporary home folder? | The tests are named in DSGN-F. Since commit `67434cf` no test reaches the real project catalog, which is the case core-cli QUES-X names. **Answer (2026-12-26, the lead, on the owner's order to decide):** yes. Built 2026-12-26 (IMPL-I). | cicidi | no |
| QUES-G | `CLAUDE.md` says that code must pass a format check before commit, and there is none. Add one, or change the sentence? | `ruff format` would change 209 of 227 files at `07fe388`. **Answer (2026-12-26, the lead, on the owner's order to decide):** change the sentence: only the lint check is asked for. Built 2026-12-26 (IMPL-I). | cicidi | no |
| QUES-H | The shellcheck action comes from its `master` branch, while ruff's version is fixed so that a new release cannot fail the repository. Fix the action's version too? | A newer shellcheck raised a finding that commit `99ffc81` had to fix. **Answer (2026-12-26, the lead, on the owner's order to decide):** yes. Built 2026-12-26 (IMPL-I). | cicidi | no |
| QUES-I | In CI the tests that need a key, mem0, Qdrant or the-super-lab always skip, and nothing reports which requirements go unchecked. Is that accepted? | The tests of the pages were such a case until they got a job of their own (DSGN-E). **Answer (2026-12-26, the lead, on the owner's order to decide):** accepted; the lead runs them by hand before a release. | cicidi | no |
| QUES-J | With `DEEPSEEK_API_KEY` exported, a plain `python -m pytest tests/` sends real requests. Leave the marker `real` out unless it is asked for? | Yes: tests marked `real` run only with `-m real`, and every other test runs without keys (DSGN-F, built by IMPL-H on 2026-12-26). | cicidi | no |
| QUES-K | `ww upgrade` moves a project's committed `CLAUDE.md` to `AGENTS.md`. Also where other people commit? | decided (the owner, 2026-12-28): in a personal project yes; in a company project the file stays and gets lines that lead to the new ones ([ARD-AF](../decision-history/walter-worker-decision-history-02-project-files.md#ard-af)) | cicidi | no |
| QUES-L | Private text in a folder above a checkout reaches Claude Code today. With R5 of #286 it no longer does. Is that wanted? | decided (the lead, 2026-12-28): nothing is taken away, those files are handed over too ([ARD-AD](../decision-history/walter-worker-decision-history-02-project-files.md#ard-ad)); the owner said yes in QUES-N | cicidi | no |
| QUES-M | Does Codex run a `SubagentStart` hook, and does the helper get the text? | decided by a trial with Codex 0.180.0: yes, and the start hook runs again after the conversation was shortened ([DSGN-Q](walter-worker-design-project-files.md#dsgn-q)). From the plugin it was not tried; IMPL-X does | cicidi | no |
| QUES-N | The lead changed three things in the words of #286. The change of a shared file is one commit on a local branch, not "commits nothing" (R10). The private files of the folders above are handed over, not only the checkout's own (R5). And "automatic" means one command, `ww upgrade`, which a line at the start of a session names. Does the owner agree? | decided (the owner, 2026-12-28): yes to all three 「可以」 ([ARD-AA, ARD-AB, ARD-AD](../decision-history/walter-worker-decision-history-02-project-files.md#ard-aa)) | cicidi | no |
| QUES-O | A company project has an `AGENTS.md`. May the commit that adds the lines to `CLAUDE.md` also add one line there, that says to read `CLAUDE.md` too? | decided (the owner, 2026-12-28): there the user's own file is `AGENTS.md`, it says to read `CLAUDE.md` too, and both have to be read ([ARD-AJ](../decision-history/walter-worker-decision-history-02-project-files.md#ard-aj)). An `AGENTS.md` that the team has committed gets the line on the local branch: the lead's reading | cicidi | no |
| QUES-Q | A folder that somebody unpacked or copied into the checkout, that git neither tracks nor ignores, can hold a private file. It is handed over as the user's own. Should it count as theirs? | open; until it is decided it counts as the user's, as before (review of `3a513dc8`, cicidi/walter-worker#286) | cicidi | no |
| QUES-R | A `CLAUDE.local.md` that is a link to a file of another name, such as `~/notes.md`, is no longer handed to Codex and OpenCode: a link counts only when it leads to a file under a private name ([DSGN-S](walter-worker-design-project-files.md#dsgn-s)). Claude Code still reads it by itself. Should such a link count again? | open; until it is decided it does not count (review of `3a513dc8`, cicidi/walter-worker#286) | cicidi | no |

## Reversibility

This page and the area specifications are documents; any of them can be reverted through version control. The behaviors they describe are reversed as each area's Reversibility section states.

## Glossary

Terms used across walter-worker's specifications. Sub-feature designs may add their own Terms tables; a term defined here means the same everywhere.

| Term | Meaning |
|---|---|
| Skill | An instruction file (`SKILL.md`, plus files beside it) an AI coding tool loads when a task matches its description |
| Command | A Claude Code slash command: one markdown file under `.claude/commands/` |
| Hook | A command Claude Code runs on an event, registered in `~/.claude/settings.json` or shipped in a plugin's `hooks/hooks.json` |
| MCP | Model Context Protocol, the way AI tools connect to external tool servers |
| Harness | The program `ww` together with the hooks that call it |
| Plugin | A package Claude Code installs, updates and removes by itself: skills, hooks and files |
| Marketplace | A catalog file, `.claude-plugin/marketplace.json`, that lists the plugins a repository offers |
| uv | A Python package and tool installer; it can also download the Python version a tool needs |
| LaunchAgent | A macOS per-user background service, the counterpart of a systemd user unit on Linux |
| Feature | A named piece of work that may span projects, recorded under `~/.ww/features/` |
| `CLAUDE.local.md` | A personal, uncommitted instruction file Claude Code reads at the start of every session |
| `AGENTS.local.md` | The planned name of that file, for every agent ([DSGN-P](walter-worker-design-project-files.md#dsgn-p)) |
| Manifest | `~/.ww/install-manifest.json`, the installer's record of what it wrote |
| Backup label | The word at the end of a backup folder's name, naming the command that took it |
| Transcript | The file Claude Code keeps for each session under `~/.claude/projects/` |
| Vector store | A database that finds text by meaning |
| Knowledge graph | `~/.ww/memory/graph.json`, typed nodes joined by typed edges |
| Headless session | A Claude Code run started with `-p`, which runs one prompt and exits |
| Wrong-history | Recorded past mistakes and the rules learned from them |
| Open Question | A tracked gap or undecided point, with an owner and a blocking flag, in a design's Open Questions table |
| Turn | One user prompt and the agent's complete reply to it; a session is a series of turns |
| Stop hook | A hook on Claude Code's Stop event, which fires each time the agent finishes a reply, so once per turn ([hooks docs](https://docs.claude.com/en/docs/claude-code/hooks)) |
| SessionEnd hook | A hook on Claude Code's SessionEnd event, which fires once when a session ends; the hook's comment says Claude Code cancels it after 1.5 s (`on-session-end.sh:9` at `634adf1`); the current default is UNKNOWN |
| Embedding | A list of numbers that represents a text's meaning, so that texts with similar meanings get similar numbers |
| mem0 | The open-source library that keeps memories in a vector store and uses a language model to extract them from text |
| Qdrant | The vector database that mem0 uses; here it runs in local mode, as files on the user's machine |
| fastembed | A library that computes embeddings on the local machine without calling an outside service |
| Graphify | A separate tool that maps a codebase and its documents into a graph file, by default `graphify-out/graph.json` |
| Language-model provider | An outside service that runs a language model, such as DeepSeek or Gemini, reached over the network with an API key |
| Card | The box on the dashboard's Live page that stands for one running session |
| Folded card | A card that shows only what tells the user where to go next; it opens to show the rest |
| Status block | The bottom of a card, which shows what the session's status line shows in the terminal |
| Stage color | One of green, yellow, orange, and red, which a value on a card takes depending on its size |
| Glide | The slow movement of a card from the place it stood to its new place |
| Reduced motion | A setting of the operating system by which a user asks web pages for fewer movements |
| Disclosure button | A button that shows or hides a part of a page and tells screen readers whether it is shown or hidden (`aria-expanded`) |
| tmux | A program that keeps terminals running in named sessions, each with windows and panes, even when nobody looks at them |
| Pop-up | A small window that tmux 3.2 and later draws over the panes |
| Status bar | Two lines have this name: tmux's, at the foot of the terminal, and Claude Code's, under its prompt. The specifications say which |
| tmux place | The tmux session, window, and pane a session runs in |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft by another agent (never committed) |
| 0.2 | 2026-11-24 | Written as the parent entry with the module map, shared rules, home layout, and glossary; the legacy design linked as a part (ARD-A, ARD-B) |
| 0.3 | 2026-11-24 | Glossary rows added from the memory-platform review |
| 0.4 | 2026-11-24 | QUES-B regenerated from every sub-feature's blocking questions |
| 0.5 | 2026-11-24 | QUES-B updated after walter-worker PRs #16 to #21 |
| 0.6 | 2026-11-24 | QUES-B updated after PRs #22 and #23 (16 to 14), then core-cli QUES-X and analytics-listener QUES-P added (16); glossary adds SessionEnd hook |
| 0.7 | 2026-12-15 | Glossary adds the terms of the live card |
| 0.8 | 2026-12-25 | DSGN-A, DSGN-C: four features moved here, install-and-uninstall in place of setup-deploy; DSGN-D: which feature a change belongs to, with pull requests 124 to 164 (ARD-C) |
| 0.9 | 2026-12-25 | Part added: developer tooling, DSGN-E to DSGN-J; its row in DSGN-A, its place in DSGN-D, its scripts in DSGN-B; QUES-C to QUES-J |
| 0.10 | 2026-12-25 | DSGN-D: what became of pull request 141 (ARD-K); QUES-B counted again |
| 0.11 | 2026-12-26 | Older documents are deleted: Further Notes, the risk about them, and QUES-A closed (ARD-L) |
| 0.12 | 2026-12-26 | DSGN-K: two levels and the order of the specifications (ARD-M) |
| 0.13 | 2026-12-26 | tmux, the Claude status bar and the terminal dashboard in the module map; the chapters; three terms (ARD-O) |
| 0.14 | 2026-12-26 | The clauses name the new requirements PRD-X |
| 0.15 | 2026-12-26 | DSGN: `coworker` goes (ARD-P); QUES-D and QUES-J answered |
| 0.16 | 2026-12-26 | Answered: QUES-C, QUES-E, QUES-F, QUES-G, QUES-H, QUES-I |
| 0.17 | 2026-12-26 | QUES-D and QUES-J: built (IMPL-H) |
| 0.18 | 2026-12-26 | The table of the code names `cli_session.py` |
| 0.19 | 2026-12-26 | QUES-C, QUES-E, QUES-F, QUES-G and QUES-H: built (IMPL-I) |
| 0.20 | 2026-12-26 | DSGN-B: the four steps of the new name; the first two are built (IMPL-J) |
| 0.21 | 2026-12-26 | DSGN-L: step 3 of the new name, planned |
| 0.22 | 2026-12-26 | DSGN-L after its review: the link on a new machine, the swap, which folder counts, the folder in a project, the exceptions, the end (ARD-Q) |
| 0.23.0 | 2026-12-27 | DSGN-B: step 3 is built. DSGN-C: `~/.ww` is the folder in use. DSGN-L: the move was run on Linux only |
| 0.23.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning. DSGN-D: four borders, not three. QUES-B counted again: 7 blocking questions |
| 0.24.0 | 2026-12-28 | Part added: agents beside Claude Code, DSGN-M; its row in DSGN-A |
| 0.25.0 | 2026-12-28 | DSGN-L: `--dry-run`; the move ran on a Mac of GitHub |
| 0.25.1 | 2026-12-28 | DSGN-A: PRD-AD, a feature works in both agents |
| 0.25.2 | 2026-12-28 | DSGN-L: a file that comes into `~/.ww` during the move is not replaced |
| 0.26.0 | 2026-12-28 | Part added: the project's two files, DSGN-P to DSGN-W; QUES-K to QUES-M (cicidi/walter-worker#286) |
| 0.27.0 | 2026-12-28 | QUES-K, QUES-L and QUES-M decided, QUES-N added; PRD-AR (cicidi/walter-worker#286) |
| 0.27.1 | 2026-12-28 | QUES-O added (cicidi/walter-worker#286) |
| 0.27.2 | 2026-12-28 | QUES-N and QUES-O decided; PRD-AS (cicidi/walter-worker#286) |
| 0.27.3 | 2027-01-02 | QUES-Q and QUES-R added (cicidi/walter-worker#286) |
