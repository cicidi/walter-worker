---
feature: feature-system
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Feature System — Design

Requirements are in the [PRD](../prd/feature-system-prd.md). Decisions are in the [decision history](../decision-history/feature-system-decision-history.md). Behavior below was read from the code at commit `a0f4ce0`; where it does not meet a requirement, the gap is an Open Question.

## Problem Statement

Work that spans several repositories needs the same context in each: what the goal is, which projects are involved, what was decided, and where the documents are. When that is written by hand into every project's instruction file, the copies drift apart, and a stale block from the last task misleads the AI in the next session.

## Solution

One record per feature lives in the user's home directory and is shared by all projects. Activation is per project: it writes the record as a delimited block into that project's `CLAUDE.local.md`, replacing any feature block already there. The block is the single source of truth for "which feature is active here"; there is no separate marker file.

## User Stories

The user stories are in the [PRD](../prd/feature-system-prd.md#user-stories).

## Implementation Decisions

Records are YAML files, one per feature, so a user can edit fields the commands do not expose. Unknown keys survive a load and save. Activation writes only `CLAUDE.local.md`, never the committed `CLAUDE.md`, because the active feature is a personal working state (ARD-B). The old "initiative" spelling is read in place and never migrated automatically (ARD-C).

## Design

### DSGN-A — Names

A feature name must match lowercase letters and digits joined by single hyphens, such as `spec-driven-development`. The check runs on every load, save, and existence test, so no command can read or write a file outside the features directory through the name. This implements PRD-A. Every `ww feature` command that takes a name checks it before it does anything else, prints the rule in one line and exits 2, the status of a wrong argument.

### DSGN-B — The record

A feature is stored at `~/.ww/features/<name>.yaml`. Its fields are the name, a description, a goal, an approach, a testing note, recommended skills, a status (`active` until archived), the creation date, the projects in scope (each with a name, a role, and branches), links (each with a title, a URL, and an optional description that the block shows), decisions (date, decision, rationale, decided by), reference documents, artifacts, and remaining work. A project's role is free text that defaults to `peer`. By convention it is `upstream`, `downstream`, or `peer`, but no command checks it, and any other text is stored and shown as given (QUES-H). The goal, approach, testing note, recommended skills, link descriptions, artifacts, and remaining work have no command-line setter; they are edited in the YAML file. This implements PRD-B.

This clause covers PRD-AU.

### DSGN-C — Commands

| Command | Behavior |
|---|---|
| `create NAME [-d] [-p DIR]` | Writes the record and creates `docs/features/<name>/` in the project with the folders `prd`, `design`, `impl-plan`, `test-plan`, `decision-history`, and `how-to`. An existing name prints a message and exits 0. Implements PRD-C. |
| `start NAME [-d] [-p DIR] [--role] [-b BRANCHES] [--no-worktree]` | The role defaults to `peer`. Makes or finds the worktree (below). Creates the record if needed, which also scaffolds `docs/features/<name>/` in the project exactly as `create` does; an existing record is reused with a notice. It then adds the project to the scope if missing, saves, and activates. Implements PRD-D. |
| `activate NAME [-p DIR] [--create]` / `deactivate [-p DIR]` | See DSGN-D. `--create` registers a new name without making documentation folders. |
| `edit NAME [-p DIR] [...]` | Changes the description, adds a project (`name:role:branches`), a link (`Title\|URL`), a decision (`date\|decision\|rationale\|by`; only the first three `\|` separate, and the block names nobody when `by` is left out), or a reference document (`Title\|path`), or archives. A project already in scope is refused with exit status 1, and then no option of the command is saved. It accepts `-p DIR` but ignores it, because the record is shared by all projects. Implements PRD-F. |
| `list [-p DIR] [-v]` / `show NAME [-p DIR]` | `list` prints every feature with its status and marks the one active in the project. A record file that cannot be read appears as a row whose description is `[error: ...]`, and the command still succeeds. `show` prints the record as YAML; it accepts `-p DIR` but ignores it. Neither changes a record or a project file. Both create the empty folder `~/.ww/features/` when neither it nor the old `initiatives/` folder exists, even when the name is invalid (QUES-I). Implements PRD-G. |
| `facts NAME [-p DIR]` | See DSGN-I. |
| `remove NAME [-p DIR] [--force]` | See DSGN-E. |

A missing feature in `edit`, `show`, `activate`, or `remove` is an error with exit status 1.

**The worktree of `start`** (PRD-AY). When the remote has the branch `feat/<name>` and this machine does not, another machine pushed it: the worktree uses that branch and follows it, and `start` says so. The command asks the remote, because a branch deleted there is still known on this machine. When the remote cannot be reached, what this machine knows counts. Otherwise a new branch `feat/<name>` begins at the remote's default branch, or at the original's `HEAD` when there is no remote. A worktree whose folder was deleted by hand is made again. With `--no-worktree`, outside git, or when git refuses, which `start` reports, the feature is activated in the given folder. The branch checked out there is recorded (PRD-AZ). The `feature` skill then moves the session into the worktree.

This clause covers PRD-AT.

### DSGN-D — Activation

Activating loads the record and fails with exit status 1 if it does not exist. It then removes every feature block (DSGN-F names the words) from the project's `CLAUDE.local.md`, creating that file from the template if it is missing, and writes the new block. The block starts with `<!-- FEATURE:<name> START -->`, ends with `<!-- FEATURE:<name> END -->`, and contains the heading `## Active Feature: <name>`, the description, and sections for the goal, approach, testing, recommended skills, projects in scope (a table), key decisions, reference documents, and links, each only when present. The block goes just before a `<!-- FEATURE_PLACEHOLDER -->` marker when there is one, and at the end of the file otherwise.

Deactivating removes the block of the active feature and exits 0 whether or not there was one. When the project has no `CLAUDE.local.md`, it prints that there is nothing to remove and exits 0. The active feature of a project is read from the first `WW-FEATURE` start marker in its `CLAUDE.local.md`, or from the first `FEATURE` or `INITIATIVE` one when there is none. Only the given project is changed; the other projects in the feature's scope are not touched. These rules implement PRD-E, except for the gaps below.

Text outside the markers is not kept byte for byte today, so PRD-E does not fully hold. When the file has the `<!-- FEATURE_PLACEHOLDER -->` marker, which the default template has, activation writes the block followed by a blank line, but removing a block takes away only the line break after its end marker. Each activation therefore leaves one more blank line before the block, and deactivation leaves one more after it (QUES-G). Deactivation, and activation in a file without the placeholder, also trim trailing whitespace at the end of the file.

Two cases come from markers edited by hand (QUES-K). When a feature block has no end marker of its own, activation and deactivation change nothing and name the marker (DSGN-F). Extra spaces inside a marker do no harm: deactivation and the active-feature lookup both accept them.

In a worktree with no `CLAUDE.local.md`, activation first copies the original checkout's file without its feature block. The block shows `Tracker issue:` when the record has one.

### DSGN-E — Removal

`remove` asks for confirmation unless `--force` is given; answering no prints "Cancelled." and exits 0. After confirmation it works in five steps, and a failure in one step stops the steps after it:

1. It deactivates the feature in the current project if it is active there.
2. It deletes the record. On a machine with only the old `initiatives/` folder this step fails today, after step 1 has already run (QUES-C).
3. It removes the feature's block from every other `CLAUDE.local.md` that has the block: of each project in the project catalog (the list kept by `ww project`), and of each worktree of those projects and of the current one. Before it changes a file, it copies that file into a backup folder `~/.ww/backups/<timestamp>-feature-remove/` and prints that folder's name. The timestamp is to the second, so files backed up in the same second share a folder, and a sweep that crosses a second boundary leaves several folders.
4. It names the worktrees and the branch that are left, and prints the commands that remove them: `git worktree remove` and `git branch -d`. Git refuses both while work is not committed or not merged. The command never runs them, because a worktree or a branch can hold work that is nowhere else (QUES-AA). A worktree counts when it is the folder `start` makes, when it is on the branch `feat/<name>`, or when its `CLAUDE.local.md` had the block. Of the branches only `feat/<name>` is named.
5. It prints the documentation folders it kept.

This implements PRD-H and PRD-J. Activation and deactivation in the current project take no backup; PRD-J asks for one only in other projects.

### DSGN-F — The old "initiative" name

**The marker word (ARD-K).** This implements PRD-O. Activation writes `FEATURE` and replaces every earlier feature block, whatever its name and whichever of the three words it has: `FEATURE`, `WW-FEATURE` or `INITIATIVE`. `ww purge` removes the same blocks. `WW-FEATURE` was written for a short time on 2026-12-25. Every reader still knows it, and in a file that has such a block and another one, the `WW-FEATURE` block is the active feature. A block ends only at its own END marker, and never past a second START of the same name: the text after a block without an END marker may be the user's. Activation and deactivation stop at such a block, change nothing and name its marker, because it would stay the active feature. Purge leaves it and says so. One function gives the active name to the package, `active_feature()` in `src/ww/templates/local_claude_md.py`; the two hooks that cannot import the package hold the same rule (`feature_gate.py` `feature_of`, `on-session-start.sh`). The brief of a feature's lead keeps its own reader, `feature_of` in `src/ww/lead.py`: it looks for `WW-FEATURE` blocks first, then for `FEATURE` blocks, and names a feature only when it finds exactly one block of that word.

When `~/.ww/features/` does not exist and `~/.ww/initiatives/` does, every read and write uses the old folder. Old `INITIATIVE` markers are recognized when blocks are removed or replaced, and an old `INITIATIVE_PLACEHOLDER` is rewritten to the new spelling on the next activation. In the home folder's `CLAUDE.md` and `CLAUDE.local.md`, and in those of every checkout and worktree of every catalog project, `ww upgrade` first rewrites old markers, the `## Active Initiative:` heading that opens a marker block, and the old placeholder to the form written today. It backs up each file it changes, keeps its line ends, does not write a file without old markers, names a file that cannot be written and ends with exit code 1 after the others, and changes nothing on a second run (ARD-F). The SessionStart hook still reads an old marker and reports it as `Feature: <name>`. Every one of these read paths, the migration, and the `ww initiative` group are deprecated and are removed after 0.2.0 (ARD-F). `ww initiative` is a hidden command group that mirrors all nine subcommands and prints a deprecation notice on standard error. The active-feature lookup reads both spellings (QUES-B). One gap breaks PRD-I today: `remove` fails half-way on a machine that has only the old folder (QUES-C). Any access to a record, including `list` and `show`, creates `~/.ww/features/` when neither folder exists. If the old folder is restored after that, the new empty folder still wins and the old records are no longer seen (QUES-I).

### DSGN-G — The feature gate

The rules are PIPE-H-I to PIPE-H-K in the-super-lab's pipeline design part "feature context". `on-pre-tool.sh` hands each edit and each `git commit` to `feature_gate.py`. This implements PRD-K.

The gate finds the checkout of the file, not of the session. It refuses when `CLAUDE.local.md` there does not hold exactly one feature block. Any error in the gate lets the call through.

Codex, the command line agent of OpenAI, runs the same hooks. It changes files with one tool, `apply_patch`, or with a shell command of that name, and the text of the patch names each file it adds, changes, deletes or moves. The gate checks them all, and one file without a feature refuses the whole patch. A call comes from Codex when its data has the key `turn_id`, which Claude Code does not send. When Codex starts a command in another folder than the session's, the hook is not told, and the gate judges by the session's folder.

OpenCode has no hooks of this kind. walter-worker's plugin inside it hands the calls of the tools `write`, `edit`, `apply_patch` and `bash` to `on-pre-tool.sh` under the names used here, and a refusal ends the call ([walter-worker](../../walter-worker/design/walter-worker-design-other-agents.md) DSGN-N). A call of a subagent counts for the session that started it. The note at the first change of a checkout stands at the end of what the tool returned, or, when that tool failed, of what the session's next one returns. A `~` in a path is a plain name for OpenCode, so the plugin makes every path absolute before the script sees it.

For a shell command the gate reads what the shell would run, with the reader of the PR mode (DSGN-Q). Each `git commit` is checked in the folder it runs in, even after `cd "$W"`, in a subshell, in `bash -c`, and in a script the same command wrote. One refused commit refuses the call, and then nothing is logged. Text that only names a commit is let through: a search, a message, a here-document. A script that existed before the command is not read, because a test script commits in folders it makes itself. A folder that does not exist yet and a function called after a `cd` are not followed.

When the handoff cannot be read in 8 seconds, Claude is still told which feature the checkout belongs to, and the command that reads the handoff.

Each call let through adds a line to `~/.ww/analytics/sessions/<id>/edits.jsonl`. A worktree with no feature takes the one this session last used in the same repository, and Claude is told.

`WW_FEATURE_GATE=off` turns the gate off for one session. The auto-worker and `ww memory validate` set it, because nobody is there to answer.

The settings file can turn the gate off for the machine, for one catalog project, or for named folders (DSGN-K).

A worktree made for a feature stands in the folder `<project>-worktrees` (PRD-AV).

This clause covers PRD-AS.

A worktree that takes a feature also gets a copy of the original's `CLAUDE.local.md` when it has none.

### DSGN-H — The handoff

The rules are PIPE-H-L in the same part. `ww handoff show` prints what a new session reads, `auto` writes the handoff a closed session owes, and `sweep` does so for killed sessions. This implements PRD-L.

The session start hook saves the process id and start time of Claude in the session's `process` file. `sweep` takes a session whose process is gone; without that file it waits until the transcript is 24 hours old.

The unfinished work in an automatic handoff comes from git and not from the model. A commit counts as not pushed when no remote branch known here has it. So a branch pushed without `-u`, and a merged one whose remote branch was deleted, are not reported, but commits on no branch are.

The main issue comes from the record's `tracker_issue` or, when there is none, from the `feature:<name>` label. With two or more matches nothing is written. With none, `auto` opens `[<name>] feature` and stores its number in the record.

`redact.py` holds the patterns for keys and passwords. It runs on the conversation before the model sees it and on the text before it is posted (PRD-M). Output goes to `~/.ww/logs/handoff.log`. When the model's reply is not JSON, the model is asked once more. After a second such reply the handoff is built from git alone and says what is missing (flag `handoff-skeleton`).

This clause covers PRD-AL, PRD-AM, PRD-AO.

### DSGN-I — The fixed facts

The rules are PIPE-H-M in the-super-lab. `ww feature facts NAME` prints them and the SessionStart hook passes them on before the handoff. This implements PRD-N and PRD-Q.

People and dependencies are lists of a name and a note in the record, set with `edit --add-person` and `--add-dependency`. Adding the same name again replaces the note. The rest is read when it is asked for, also from the repository's other checkouts, because the work can be on their branch.

For each project in scope the facts have one line, `Context of <project>`, so that a feature's first session need not ask who owns a project. It holds what the project catalog says: team, owners, on-call, Slack channels, upstream, downstream and deploy facts (core CLI DSGN-E). It ends with the stack found in the project's folder: language, frameworks, test command and lint command, by the scan of `ww init`. The stack is a guess from the files, so the line says `stack by scan`. A part that is not known is left out, and a project about which nothing is known has no line. Upstream and downstream are read from both sides: when `api` names `web` downstream, `web` has `api` upstream.

The lines stand before people, documents and decisions and share the 3000 characters with them. So one line is limited to 260 characters and all of them together to 900; a project that does not fit is named, with the command `ww project show`.

A project in scope that the catalog does not hold is named in one line with the command that records it, `ww project add`. When the catalog cannot be read, one line says so; the other facts are still given.

`feature create` makes a feature that has no project yet, so it has nothing to load. The lines come at the first session start after a project is in scope, and the feature skill reads them before the first research step.

A session's notes are stored under the folder name of the repository's original checkout, for every worktree. The folder that holds the checkouts, `<repo>-worktrees`, goes by the repository's name too, and so does a worktree that was removed before its session ended. The dashboard names projects by the same rule.

Claude Code loads the `CLAUDE.local.md` of every folder above the session's folder. When the session's folder (a project or a folder that holds checkouts) has no `CLAUDE.local.md`, the SessionStart hook walks up to the root and names each one it finds: the session is told that the file belongs to that parent folder and not to this one, and to say so to the user in one line. The feature in that file is not named, so that it is not taken for the session's own. A folder with a `CLAUDE.local.md` of its own is told nothing. Like the rest of the hook's text for the model, this is given only in catalog projects (install-and-uninstall DSGN-L). This implements PRD-P.

When these facts or the handoff cannot be loaded, the session is told so, with the command that reads them (PRD-AN).

When the tracker is a local folder, the note gives the number of tickets of the feature that are not done (PRD-AP).

This clause covers PRD-AQ, PRD-AR.

`--tracker-issue` of `edit` sets the main issue. A state note with nothing in it is left out.

Of the decisions the five newest are given. One whose id is struck was overturned and is left out. One longer than 220 characters is cut and ends with "…".

### DSGN-J — Feature flags

The rules are PIPE-H-N in the-super-lab (ARD-DF there). `flags.py` keeps them in `~/.ww/flags.json`; a name it does not hold has its default. `ww flag` and the dashboard's page Settings switch them (web-dashboard [DSGN-EE](../../ui/features/web-dashboard/design/web-dashboard-design.md#dsgn-ee)).

Every folder in `~/.claude/skills` is a flag `skill:<name>`, on by default. `skill_gate.py` refuses a skill that is switched off when Claude calls it. It also refuses a skill until the skills that the user's rules file names for it have run (DSGN-K). Hooks and tools read the file with the standard library.

A `flags.json` that cannot be read stops no work: every flag then has its default. `ww flag` and the page say so, and no switch replaces the file. Switches made at the same moment are all kept. A name in the file can be switched even when its folder is gone, because the hook still refuses a plugin's skill of that name. `ww flag is` ends with 2 for a name that is not a flag.

This clause covers PRD-AW.

### DSGN-K — Switches of the gate, skills kept on, and skill order

This implements PRD-R, PRD-S and PRD-T. The settings named here are in the settings file (core-cli DSGN-K). What the hooks do outside the catalog is install-and-uninstall DSGN-L.

**The gate and the skills kept on.** In a catalog project, `hooks.feature_gate: false` (for the machine, or in that project's own file) and the folders of `hooks.feature_gate_skip` need no feature for an edit. `hooks.sdd_scope` replaces the `sdd_scope` line. One exception to "the model is told nothing outside the catalog": the skills of `skills.auto_apply` are named to the model in every folder, because the user wrote that list; a project's own list is read only in a catalog project (`tests/hooks/on-session-start.bats`).

**The handoff written at the end.** It is written in the language of `output.language` (core-cli DSGN-K). Its heading ends in `（自动生成）` or `(automatic)`, and both are known for an automatic one. With `hooks.auto_handoff: false` no session gets one (DSGN-H), the next session is not told that one is coming, and the session-start hook does not promise one. A session that ends while it is off is marked as done, so switching it on again does not send every such session to the model. A session that was killed meanwhile is still found by the next sweep.

**Skill order.** `skills.rules_file` names a YAML or JSON file that says, for a skill, which skills must have run earlier in the session; the skill gate refuses the call until they have. When one of those skills is switched off, the refusal tells the session to ask the user, who can switch it on or type it, because a call of it would be refused too. The format is described at the top of `skill_gate.py` (`tests/python/test_skill_flow.py`).

This clause covers PRD-AK and PRD-AW.

### DSGN-L to DSGN-P — The standing rules

In the part [the standing rules](feature-system-design-standing-rules.md): the user's rules file, the rules block that activation writes beside the feature's block, the dashboard's switch, and the folders a switch is written into.

### DSGN-Q to DSGN-U — The PR mode

In the part [the PR mode](feature-system-design-pr-mode.md): when Claude stops before it opens or merges a pull request.

### Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| Whether activation should reach every project in scope, not only the current one; the code changes one project, and no decision records why | 人决定 | UNKNOWN |
| Whether to ship an automatic migration from the old folder | 人决定 | ARD-C; `config.py` mentions a migrate command that does not exist |
| Which command errors are intended to exit 0 | AI 查完人决定 | QUES-A |

## Testing Decisions

Behavior is covered by pytest at the command level and at the block-injection level. The cases are in the [test plan](../test-plan/feature-system-test-plan.md), which also lists the behaviors no test covers yet.

## Out of Scope

The project catalog, `ww status`, and `ww state-update` are specified in the [core CLI design](../../core-cli/design/core-cli-design.md).

## Further Notes

`create` scaffolds a `spec/` folder, while the spec standard this repository now follows names that document type `design/`. The scaffold is tracked as QUES-E.

## Alternatives Considered

A global "active feature" marker file was rejected: two projects could not have different features active, and the marker could disagree with the instruction file the AI actually reads. Writing the block into the committed `CLAUDE.md` was rejected because it would commit one person's working state for the whole team (ARD-B).

## Drawbacks

Because the block is the only record of activation, any tool that rewrites `CLAUDE.local.md` without understanding the markers can silently deactivate a feature. Fields without a command-line setter push users to edit YAML by hand.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A stale block misleads the AI after a task switch | Activation removes every feature block before writing the new one (DSGN-D) |
| A name reaches outside the features directory | The name rule is checked on every file access (DSGN-A) |
| `remove` damages another project's notes | That project's file is backed up first (DSGN-E); restoring by label may bring back only some projects (QUES-J) |
| An `edit` with several options applies only some | The record is saved once, after every option was accepted (DSGN-C) |
| Blank lines pile up in `CLAUDE.local.md` with each activation | Not mitigated today (QUES-G) |
| A write of the standing rules deletes the user's text | Only the one flag is changed, after a backup, and a file without an end marker is left alone (PRD-AX) |

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| **QUES-A** | A bad name already makes `create`, `edit`, `show`, `activate`, and `remove` exit 1, but with an uncaught Python traceback in place of a clear message; `start` prints a clear message but exits 0. Should every command print the message and exit 1, as PRD-A requires? | Yes, as PRD-A says; fixed on 2026-12-26 with exit status 2 (DSGN-A). | cicidi | no |
| **QUES-B** | A project whose only block uses the old `INITIATIVE` marker shows no active feature in `list` and `status`, and `remove` does not deactivate it. Should the active-feature lookup accept both spellings? | It does today: `active_feature` in `templates/local_claude_md.py` reads both. Found in the code at `a0f4ce0`. | cicidi | no |
| **QUES-C** | On a machine with only `~/.ww/initiatives/`, `remove` fails half-way, because it deletes the record from the new folder. The current project's block is already removed, the record survives in `initiatives/`, the other projects' blocks are not swept, and the command exits 1. The feature is still listed but is deactivated in this project only. Fix the path, or ship a migration? | Found in the code at `a0f4ce0`; no test covers it. | cicidi | no |
| **QUES-D** | `edit --add-decision` splits its value only at the first `\|`, so the rationale and decided-by parts stay glued into the decision text with their `\|` separators, the decided-by field is always empty, and the block shows `(by )` for every decision added this way. `edit --add-project` with a project already in scope returns before saving, discarding other options given in the same command. Fix both so PRD-F holds? | Yes, as PRD-F says; both fixed on 2026-12-26 (DSGN-C). | cicidi | no |
| **QUES-E** | `create` scaffolds `spec/`; the spec standard uses `design/`. Change the scaffold? | Open. | cicidi | no |
| **QUES-F** | `start` always records the project under its folder name, because its catalog lookup reads a field that does not exist and the error is swallowed. Should it use the catalog name? | Yes; it does since commit `c4e6f857` (2026-12-25). Found in the code at `a0f4ce0`. | cicidi | no |
| **QUES-G** | Each activation in a file with the placeholder marker adds one blank line outside the block, and deactivation adds one more (DSGN-D), so PRD-E fails. Should removal also consume the blank line after the block, as the adapter already does for its static block? | Found in the code at `a0f4ce0`; no test checks that the file is unchanged after activating and deactivating. | cicidi | no |
| **QUES-H** | A project's role is free text; `start` and `edit` store any value. Should the commands accept only `upstream`, `downstream`, and `peer`? | Found in the code at `a0f4ce0`. | cicidi | no |
| **QUES-I** | `list` and `show` create the empty folder `~/.ww/features/` when no record folder exists, even for an invalid name, and that folder then wins over a later-restored `initiatives/` folder. Should reads stop creating the folder? | Found in the code at `a0f4ce0`. | cicidi | no |
| **QUES-J** | `remove` backs up each swept project in a per-second folder, and `ww restore feature-remove` restores only the newest folder with that label, so a sweep that crosses a second boundary is restored only in part. Only the newest 20 folders per label are kept. Should the sweep back up all files in one folder? | Found in the code at `a0f4ce0`; until then, restore each printed backup folder by its full name. | cicidi | no |
| **QUES-K** | A start marker without its end marker is never removed, and `deactivate` misses a marker written with extra spaces (DSGN-D). Should both cases be handled? | Both are handled today: activation and deactivation stop at a block without its end marker (DSGN-F), and `deactivate` accepts extra spaces. Found in the code at `a0f4ce0`. | cicidi | no |
| QUES-L | Which old `FEATURE` blocks are walter-worker's, and is `WW-FEATURE` the word (ARD-I)? | All of them, and the word is `FEATURE`: the owner took `WW-FEATURE` back on 2026-12-25, because the other harness is walter-worker's own former name (ARD-K). | cicidi | no |
| QUES-M | A switch of a standing rule rewrites the whole rules file without a backup and drops the user's comments and every key outside the six fields, so PRD-AA fails (DSGN-N). Keep the user's text and back the file up? | Yes, both (PRD-AX). Built by IMPL-S. Reproduced on 2026-12-25 at `07fe388`: a comment and an extra key were gone after one switch, and no backup folder was made (`src/coworker/rules.py:55-66`). The same kind of gap as core CLI QUES-T. | cicidi | no |
| QUES-N | When a `CLAUDE.local.md` has the rules START marker without the END marker, writing the rules deletes everything after the START marker, without a backup. One switch does this in every folder that takes the rules (DSGN-M). Refuse to write such a file, or stop at the next heading? | Leave the file as it is and say which marker is missing (PRD-AX). Built by IMPL-S. Reproduced on 2026-12-25 at `07fe388`: a note after the marker was gone after an activation, and in two projects after one switch (`_replace_or_append_block` in `src/coworker/adapters/claude.py`). With no rule enabled nothing is deleted. The same kind of gap as core CLI QUES-S. | cicidi | no |
| QUES-O | The rules file is not checked. A rule without a text, a date without quotes such as `added: 2026-12-05`, or invalid YAML stops `activate` with a Python error after the old feature block was removed, so the folder has no active feature; the edit gate then refuses edits there (DSGN-G). The dashboard's two requests answer 500. Two rules may share an id. Read the rules before changing anything, and name the file in a one-line error? | Reproduced on 2026-12-25 at `07fe388`, except the refusal by the gate, which follows from DSGN-G. **Answer (2026-12-26, the lead, on the owner's order to decide):** yes, read and check first; one line names the file and the rule. Built by IMPL-U. | cicidi | no |
| QUES-P | A switch overwrites `CLAUDE.local.md` in other projects in place, without the backup that PRD-J asks for and without a lock, so two writers of one file can overwrite each other. Add the backup, in one folder for the whole switch (compare QUES-J), and write through a temporary file? | The missing backup was reproduced on 2026-12-25 at `07fe388`; the clash of two writers is inference from the code. **Answer (2026-12-26, the lead, on the owner's order to decide):** yes, one backup folder for the whole switch, and a write through a temporary file. Built by IMPL-U. | cicidi | no |
| QUES-Q | Deactivating leaves the rules block, and the folder keeps getting switches until every rule is off; after that a switch no longer reaches it. The Rules page says that a switch reaches folders "that have an active feature". Should deactivation remove the block, or is it meant to outlive the feature? | Reproduced on 2026-12-25 at `07fe388`. PR #42 says "an active feature or a rules block" and gives no reason for the second half. **Answer (2026-12-26, the lead, on the owner's order to decide):** the block stays, because the rules hold in every session; the page says so. Built by IMPL-U. | cicidi | no |
| QUES-R | The comment on top of the rules file tells the user to edit `enabled` there, but such an edit reaches no folder until the next activation or switch, and no command creates the file, adds a rule, switches one, or writes the blocks. Is a `ww rules` command wanted? | `src/coworker/cli.py` has no such command at `07fe388`. **Answer (2026-12-26, the lead, on the owner's order to decide):** no command; the comment says when an edit takes effect. Built by IMPL-U on the Rules page and not in the file: since IMPL-S walter-worker writes no comment into the file, which is the user's. | cicidi | no |
| QUES-S | A backslash in a rule's text is read as a pattern code when an existing rules block is replaced. A rule with `\d` stops the second activation with a Python error and leaves the folder with no active feature; `C:\new` is written with a line break in the middle. Insert the text as it is? | Yes (PRD-AX). Built by IMPL-S. Reproduced on 2026-12-25 at `07fe388` (`pattern.sub(block_text, content)` in `_replace_or_append_block`, `src/coworker/adapters/claude.py`). `ww project sync` uses the same function for its block. | cicidi | no |
| QUES-T | Calls by `curl`, Python or `hub`, and some script forms, are not found (DSGN-T). Cover them? | Read the likely forms too: `source`, a script without `.sh` or behind another program, a shell option with a value, a command in a variable. What other programs send stays unfound (ARD-T). Built by IMPL-T. Tried on 2026-12-26 at `f723df5a`. | cicidi | no |
| QUES-U | When the PR mode's script cannot start or read its input, the call goes on (DSGN-S). Should it ask? | It asks, for a call that has the words the hook looks for. Built by IMPL-T. Tried on 2026-12-26 with a broken payload. | cicidi | no |
| QUES-V | Two sessions that set a repository's PR mode at once can lose one setting. Add a lock? | Yes, hold a lock. Built by IMPL-T; its test showed the lost settings first. | cicidi | no |
| QUES-W | The PR mode's shortcut and `refreshInterval` are set by hand on each machine (DSGN-R, DSGN-U). Should `ww` write them? | `ww statusline on` writes `refreshInterval: 5`. The shortcut stays the user's own to add, because the file is theirs; the skill shows it. Built by IMPL-T. | cicidi | no |
| QUES-X | After a subshell, `popd` or `cd -`, and in a fork, a call can be judged by the wrong repository (DSGN-S, DSGN-T). Fix? | Follow `popd`, `cd -` and the end of a subshell, take only the origin for the repository's own, and read `GH_REPO`. Built by IMPL-T. Tried on 2026-12-26 at `f723df5a`. | cicidi | no |
| QUES-Y | `claude -p '/pr-mode auto'` and three other ways switch the PR mode without the question (DSGN-S). Close them? | They asked, built by IMPL-T, until ARD-W took the question out. Tried on the gate on 2026-12-26, not live. | cicidi | no |
| QUES-Z | A session's mode file that is not UTF-8 raises an error, and the question hides the edit gate's note (DSGN-Q, DSGN-S). Fix both? | Read such a file as if it were not there, and show the note together with the question. Built by IMPL-T. Tried on 2026-12-26. | cicidi | no |
| QUES-AA | `remove` leaves the feature's worktree, its branch and the block in the worktree's `CLAUDE.local.md`. Should it clear the block, or name what is left? | Tried on 2026-12-26. **Answer (2026-12-26, the lead, on the owner's order to decide):** both; it never deletes a worktree or a branch itself. Built (DSGN-E). | cicidi | no |
| QUES-AB | A plugin's skill has no flag of its own: `ww flag off skill:the-super-lab:research` is refused, although the hook would obey it. Most skills are now installed by plugins. Should they get one? | Read from `flags.py` and tried on 2026-12-27; PRD-AW names only `~/.claude/skills`. Proposal: yes, for each skill of an installed plugin. | cicidi | no |

## Reversibility

Activation is undone by `deactivate`, or by activating another feature. A removed record cannot be recovered by the command; the documentation folders are kept, and other projects' instruction files can be restored with `ww restore <folder>`, once for each backup folder name the command printed. `ww restore feature-remove` restores only the newest such folder (QUES-J). The current project's `CLAUDE.local.md` is not backed up by activation, so an unwanted rewrite there is recovered from the user's own history only.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft as `initiative-system` (never committed) |
| 0.2 | 2026-11-24 | Renamed and rewritten from the code at `a0f4ce0`; the false migration claim removed; gaps recorded as QUES-A to QUES-F (ARD-A) |
| 0.3 | 2026-11-24 | Review fixes: DSGN-D no longer claims outside text is kept; QUES-A, QUES-C, QUES-D corrected; role is free text; missing command behavior added; removal steps spelled out; QUES-G to QUES-K added (ARD-D, ARD-E) |
| 0.4 | 2026-12-07 | DSGN-F: marker migration in `coworker upgrade` and the removal point of the old-name shims (ARD-F, issue #60) |
| 0.5 | 2026-12-14 | DSGN-G and DSGN-H: the feature gate and the handoff; `activate --create` (ARD-G) |
| 0.6 | 2026-12-14 | DSGN-I: the fixed facts, one name for notes (ARD-H) |
| 0.7 | 2026-12-14 | DSGN-H: the first handoff opens the main issue; DSGN-I: other checkouts (ARD-H) |
| 0.8 | 2026-12-14 | DSGN-I: the folder of the worktrees and a removed worktree keep the name of the repository |
| 0.9 | 2026-12-14 | DSGN-H: a killed session is known by its process, not by a day of silence |
| 1.0 | 2026-12-16 | DSGN-H: a broken reply gets a skeleton handoff; DSGN-J: feature flags |
| 1.1 | 2026-12-25 | DSGN-F: readers know the marker `WW-FEATURE` (ARD-I) |
| 1.2 | 2026-12-25 | DSGN-F names PRD-O; DSGN-G and DSGN-J point to the settings file; QUES-L added |
| 1.3 | 2026-12-25 | DSGN-I: a `CLAUDE.local.md` loaded from a parent folder is named (PRD-P) |
| 1.4 | 2026-12-25 | DSGN-I: the context of each project in scope (PRD-Q) |
| 1.5 | 2026-12-25 | DSGN-F: activation writes `WW-FEATURE`; QUES-L answered (ARD-J) |
| 1.6 | 2026-12-25 | The hook gives no search command with a folder name since pull request 142; the clause is removed |
| 1.7 | 2026-12-25 | DSGN-K, the switches of the gate and the skill settings, moved here from install-and-uninstall |
| 1.8 | 2026-12-25 | DSGN-D, DSGN-F: `FEATURE` is written again and every feature block is walter-worker's; QUES-L answered anew (ARD-K) |
| 1.9 | 2026-12-25 | DSGN-L to DSGN-P: the standing rules, in a part of their own; QUES-M to QUES-S added (ARD-L to ARD-P) |
| 1.10 | 2026-12-26 | DSGN-A, DSGN-C: a bad name is one line and exit status 2; `edit` splits a decision into its four parts and saves all options or none; QUES-A and QUES-D answered |
| 1.11 | 2026-12-26 | DSGN-Q to DSGN-U: the PR mode, in a part of its own; QUES-T to QUES-Z added (ARD-Q to ARD-U) |
| 1.12 | 2026-12-26 | The clauses name the new requirements PRD-AK to PRD-AW |
| 1.13 | 2026-12-26 | QUES-M, QUES-N and QUES-S answered (PRD-AX); QUES-T to QUES-Z decided (IMPL-T) |
| 1.14 | 2026-12-26 | Answered: QUES-O, QUES-P, QUES-Q, QUES-R |
| 1.15 | 2026-12-26 | QUES-T to QUES-Z built (IMPL-T); QUES-U names the calls that ask |
| 1.16 | 2026-12-26 | QUES-M, QUES-N and QUES-S are built (IMPL-S) |
| 1.17 | 2026-12-26 | From the backfill of 2026-12-12: the worktree and the branch of `start` in DSGN-C (PRD-AY, PRD-AZ); QUES-AA added; QUES-F answered |
| 1.18 | 2026-12-26 | DSGN-J: the Flags page has the other switches too; DSGN-K: the setting `hooks.auto_handoff` |
| 1.19 | 2026-12-26 | DSGN-E: `remove` clears the block in worktrees too, and names the worktrees and the branch that are left; QUES-AA answered |
| 1.20 | 2026-12-26 | QUES-O to QUES-R are built (IMPL-U); QUES-R: the page says it, not a comment in the file |
| 1.21 | 2026-12-26 | ARD-K: activation and deactivation stop at a feature block without an END marker of its own |
| 1.22 | 2026-12-26 | DSGN-H: what counts as not pushed |
| 1.23 | 2026-12-26 | DSGN-C: `start` takes up a branch another machine pushed, and makes a deleted worktree folder again |
| 1.24 | 2026-12-27 | DSGN-J: a damaged `flags.json` is said and never replaced, switches at one moment are all kept, a skill without a folder can be switched; QUES-AB |
| 1.25 | 2026-12-27 | DSGN-G: which commits of a shell command are checked, and where; a handoff that cannot be read |
| 1.25.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 1.25.2 | 2026-12-27 | DSGN-K: what the skill gate says when a needed skill is switched off |
| 1.25.3 | 2026-12-27 | DSGN-D, QUES-K: an open block and extra spaces in a marker, as DSGN-F and the code have it; DSGN-F: nine subcommands; DSGN-F, QUES-B: the lookup reads the old marker too |
| 1.26.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 1.26.1 | 2026-12-27 | DSGN-I: which decisions the facts give, and how a long one ends |
| 1.27.0 | 2026-12-27 | `feature create` makes the folder `design`, which `ww lead start` asks for, and no longer `spec` |
| 1.28.0 | 2026-12-27 | DSGN-F: `ww upgrade` keeps Windows line ends and goes on past a file it cannot write |
| 1.29.0 | 2026-12-27 | DSGN-G: edits made by Codex (ARD-Y) |
| 1.30.0 | 2026-12-27 | DSGN-K: the language of the automatic handoff |
| 1.31.0 | 2026-12-28 | DSGN-G: edits made by OpenCode (ARD-Z) |
| 1.31.1 | 2026-12-28 | DSGN-G: the note after a failed tool, and `~` in OpenCode |
| 1.31.2 | 2026-12-28 | DSGN-J: the page Settings in place of Flags (core-cli IMPL-X) |
