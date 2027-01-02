---
feature: core-cli
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Core CLI — Design

Requirements are in the [PRD](../prd/core-cli-prd.md). Decisions are in the [decision history](../decision-history/core-cli-decision-history.md). Behavior below was read from the code at commit `a0f4ce0`, and rechecked at `634adf1` after walter-worker PRs #16 to #23; where it does not meet a requirement, the gap is an Open Question.

## Problem Statement

Each AI coding tool keeps its own settings file in its own format: Claude Code in `settings.json` and `~/.claude.json`, Gemini CLI in `~/.gemini/settings.json`, OpenCode in `~/.config/opencode/config.json`. When MCP servers and permissions are kept consistent by hand, they drift apart, and a tool that rewrites another tool's file can silently delete the user's own entries.

## Solution

One YAML configuration, global plus an optional project layer, is the source. `ww sync` translates it into each tool's format through one adapter per tool. Each adapter merges into the existing file rather than replacing it, and remembers which entries it wrote, so it can later remove its own retired entries without touching the user's.

## User Stories

The user stories are in the [PRD](../prd/core-cli-prd.md#user-stories).

## Implementation Decisions

Settings writes are atomic (written to a temporary file, then renamed) and are skipped when the content would not change, so a repeated sync creates no new backup (ARD-B). Decision ARD-C says that every command that overwrites a user-visible file first copies it under `~/.ww/backups/`. The code at `a0f4ce0` does this for most writes but not all of them. These writes take no backup: the project's `CLAUDE.local.md` rewritten by `project sync` (QUES-K), the project catalog `~/.ww/project.yaml` (QUES-T), and the `.gitignore` lines that `init` appends. There is no Cursor adapter.

## Design

### DSGN-A — `init`

Without a flag, `init` asks whether to initialize globally; answering no means project mode. `init --global` creates `~/.ww/` and `~/.ww/skills/` and writes `coworker.yaml` from the template only when it is missing. It detects nothing. This implements PRD-A.

`init --project` scans the current folder: the project name is the folder name, the repository comes from `git remote get-url origin`, the language and frameworks from `package.json`, `pyproject.toml`, `go.mod`, or `Cargo.toml` (first match wins), the AI tools from `~/.claude`, `~/.config/opencode`, `~/.gemini`, and `<project>/.cursor`, plus topic folders under `docs/` and links from the project catalog. It prints the result and asks for confirmation; declining writes nothing. It then writes `.ww/coworker.yaml`, copies each `skills/*/SKILL.md` that has a name into `.claude/commands/` and `.opencode/instructions/` (skipping files already there), creates `docs/`, and writes `CLAUDE.local.md`. This implements PRD-B. An existing `.ww/coworker.yaml` is kept as it is, because the template holds nothing the scan found; in the home folder that file is the global one (QUES-B).

`init` writes no `CLAUDE.md` and leaves an existing one alone ([install-and-uninstall ARD-K](../../install-and-uninstall/decision-history/install-and-uninstall-decision-history.md)). When `CLAUDE.local.md` exists, only its `## Project Info` section is rewritten, with a backup if the content changed. When it is missing, `init` creates it, and `CLAUDE.local.md` and `docs/state/` are added to `.gitignore` if absent. `init` then prints that it added both entries, even when both were already present and nothing was added.

### DSGN-B — Configuration

The global file is `~/.ww/coworker.yaml`; the project file is the nearest `.ww/coworker.yaml` found by walking up from the current folder; in each folder a `.coworker/coworker.yaml` from before counts after it. The walk stops below the home folder, whose file is the global one, and below the filesystem root. In a folder with no project file on the way, there is no project configuration, and `status` says "none".

Top-level fields are `version`, `scope`, `mcp` (servers, each with a name, command, arguments, environment, and an enabled flag), `skills` (name, path, description, enabled), `permissions` (allow and deny lists), and per-tool sections. The `claude` section holds `effortLevel`, `skipDangerousModePermissionPrompt`, and an `extra` map; the `gemini` and `opencode` sections hold only an `extra` map (a set of key-value pairs). Unknown keys are dropped when a file is read, at the top level and inside these sections, so a key such as `gemini: {theme: dark}` is silently ignored (QUES-P).

The merge takes the global file as the base. A project MCP server is added, replacing a global server of the same name. A project skill is added only when its name is new, so the global skill wins a clash. Non-empty project allow and deny lists replace the global ones. The per-tool sections come from the global file only. This implements PRD-C, except that an invalid file ends the command with a Python traceback and exit status 1 (QUES-C).

### DSGN-C — `sync`

`sync [--tool claude|codex|gemini|opencode|all] [--project]` runs the selected adapters, `all` by default, against the global targets or, with `--project`, the current folder's targets. The configuration used is always the merged one. A map in `extra` is merged into the user's map key by key. A settings file that holds no JSON object is left alone and named. Each adapter reports its actions; a failing adapter prints an error and the others still run. The command ends with "Done." or "Finished with errors" and exits 0 in both cases. `--global` is accepted and has no effect (QUES-F).

| Adapter | Files (global / `--project`) | What it writes |
|---|---|---|
| Claude Code | `~/.claude/settings.json`, `~/.claude.json`, `~/.claude/skills/` / the same under `<project>/.claude/` and `<project>/.mcp.json` | Permissions merged as a sorted union with the user's; MCP servers into `~/.claude.json` or `.mcp.json`; it removes the `ww state-update` Stop hook an earlier release added (ARD-G); each enabled skill copied into `skills/<name>/`. Any `mcpServers` block in `settings.json` is deleted, even when the `mcp` list is empty, and its servers are not moved to the other file (QUES-O) |
| Gemini CLI | `~/.gemini/settings.json` / `<project>/.gemini/settings.json` | The keys of the `gemini.extra` map, and MCP servers |
| OpenCode | `~/.config/opencode/config.json` / `<project>/.opencode/opencode.json` (in a project OpenCode does not read `config.json`) | The keys of the `opencode.extra` map, MCP servers in OpenCode's local-server shape, and a permission allowing `ww *` and, for the older name, `coworker *` in bash, unless the user has a rule for that name |

No adapter writes the `claude` section: `effortLevel`, `skipDangerousModePermissionPrompt`, and `claude.extra` have no effect, although the global template ships the first two (QUES-P).

For the JSON adapters, MCP servers the user wrote are kept, and a configured server replaces a same-named one. A server is removed only when walter-worker's record at `~/.ww/mcp-managed.json` shows it wrote that server, the server is no longer configured, and the file still holds exactly what was written. This holds with an empty `mcp` list too. The JSON adapters write through one function, `_write_json_atomic`: a backup under the label `json-sync`, a temporary file, then a rename. Permissions are only ever added: `sync` never removes a permission, even one it added earlier that the configuration no longer lists. It adds no hook, and it removes the `ww state-update` Stop hook while keeping other hooks in the same group (ARD-G).

`~/.claude.json` belongs to Claude Code, which rewrites it often. `sync` writes only its key `mcpServers` and keeps every other key. When the file holds no JSON object, `sync` leaves it and says so (PRD-AH). Servers the user has in Claude Code's `settings.json`, where Claude Code does not read them, move to `~/.claude.json`, or to `.mcp.json` with `--project` (QUES-O). A name that is there already keeps its entry, and the action list says so. While that file cannot be read, the servers stay in `settings.json`.

A skill folder that is a link is left alone: a copy would go through the link and overwrite the skill's source. In a checkout, `sync` first refreshes the copies in `~/.ww/skills/` of this repository's own skills. The refresh goes by name. A file there that differs, because the user edited it or because it is older, is first copied into a backup folder with the label `skill-sync`; `ww restore skill-sync` puts the newest one back (QUES-AJ).

This clause covers PRD-AI, PRD-AJ.

A skill that `sync` installed is bound to where it came from (ARD-P). `sync` removes it when it is no longer configured, is switched off there, or no longer exists in its source folder. The record `~/.ww/skills-managed.json` lists the files `sync` installed; only these are removed, after a backup with the label `skill-sync`, so a file the user added stays. Not removed: a skill `sync` did not install or installed before this record existed, one from a `personal-skills/` folder, one that is now a link, one whose whole source folder is away, and, in a global `sync`, one that a project named. A skill folder is copied with its subfolders, without `.git` and `__pycache__`. A skill that is already in its place is left there, and one that cannot be copied is named in a warning; the other skills are still installed. With `--project`, the files are written in the current folder even when the project file was found in a parent folder. A relative skill path starts at the folder of the file that names it: `~/.ww/` for the global file, the project's folder for the project's, whichever way `sync` runs. So a skill that the project names is also found by a `sync` without `--project`, which installs it for every project, as it does the project's MCP servers. These rules implement PRD-D; no adapter makes a network call, which implements PRD-E.

**Codex (#333).** The adapter edits `mcp_servers` in `CODEX_HOME/config.toml` (default
`~/.codex/config.toml`) or `.codex/config.toml` for project sync. It keeps the surrounding TOML,
backs up changes, and retires only entries that still match the managed record. On a name collision
a manual entry takes precedence. The optional `--from claude` import previews names only, asks for
confirmation, and translates user-level stdio and HTTP servers. Normal sync retains those imports;
another confirmed import refreshes them from Claude Code.

User-level sync mirrors Claude skills and commands into `~/.agents/skills`, with stable names up to
64 characters and a name/description-only header. The mirror keeps locally edited copies and includes
safe auxiliary files of skill folders. `ww skill import` also refreshes it for an installed Codex.
A trusted fresh Codex session installs missing Walter Worker marketplace companions in the
background. The bootstrap serializes attempts per profile, respects the offline setting and
keeps deliberately disabled companions. The explicit `--install-dependencies` switch retries
marketplace installation; ordinary sync remains local.

### DSGN-D — `status`

`status` prints a table of the global and project configuration files, with their paths and the number of MCP servers and skills in each. When a feature is active in the project (see the [feature system](../../feature-system/design/feature-system-design.md)), it also prints the feature's details, the files under `docs/features/<name>/`, the number of commits mentioning the feature since it was created, session and summary counts from the analytics database (sessions of the repo and all its worktrees), recent topics, and the remaining work. It writes no file; the one side effect is that reading an active feature may create the empty folder `~/.ww/features/`. This implements PRD-F.

This clause covers PRD-AE.

### DSGN-E — `project`

The catalog is `~/.ww/project.yaml`; a missing file counts as empty. Each entry has a name, a local path, a repository, a team, owners, an on-call name (who answers when the project breaks), deploy facts, an environment, upstream and downstream project names, knowledge pools, and references to GitHub, Slack, and Reddit. `add NAME` defaults the path to the current folder and fails on a duplicate name; a folder in place of NAME is added under the folder's own name, and any other path is refused, because a name with a slash can be found by nobody; `edit NAME` changes the path or repository and adds upstream, downstream, or knowledge-pool entries; `edit` also sets the team and the on-call name and adds owners and Slack channels (PRD-L). `list`, `show`, and `remove` work by name. `edit --deploy KEY=VALUE` records a fact about where the project runs, such as `env=prod`, and `KEY=` takes it away. `--remove-owner` and `--remove-slack` take one away, and an empty `--team` or `--oncall` clears it. An unknown name in `show`, `edit`, or `remove` is an error with exit status 1. `add`, `edit`, and `remove` rewrite `~/.ww/project.yaml` from the parsed catalog with no backup, and the rewrite drops comments and any key the catalog format does not define (QUES-T).

A `--deploy` value without a name is refused and nothing is saved. A deploy fact is never a secret: the file is plain text. A fact that looks like one, such as a name with `token` or `password` in it or an address with a password, is refused. The file is also written by hand: one owner given as text, a list under on-call, or a number under deploy is read as text.

`project sync` writes the catalog, knowledge pools, references, and documentation layout into the current project's `CLAUDE.local.md` (`CLAUDE.md` before commit `80e4465`) between `<!-- COWORKER:STATIC START -->` and `<!-- COWORKER:STATIC END -->`, replacing an earlier block or appending one, with no backup (QUES-K). When the file holds a START marker without its END marker, the command changes nothing, names the file and the missing marker, and ends with exit status 1. The block holds no owner, on-call name or deploy fact: these go only to a feature's sessions (feature system DSGN-I). It does hold the Slack channels. This implements PRD-G and PRD-L, except for QUES-T.

The path of a project is stored in full, also when the user types `.` or `~` (PRD-AB).

`add`, `edit` and `remove` hold a lock (`~/.ww/.project.yaml.lock`) from reading the catalog to writing it, so that two commands at once do not drop each other's change. A command that has to wait says so, and gives up after 30 seconds with exit status 1. So does one that cannot open the lock, at once.

The catalog, a feature's record, `coworker.yaml`, the settings and the flags are written beside the file and put in its place whole.
When the disk is full, the old file stays. A link stays a link; permissions and group stay.
What a killed run left beside the file is as private as the file, and the first write a minute later removes it.

Each entry of the catalog is read by itself. One that cannot be read is left out, reported with its name and field on standard error, and written back unchanged, after the others, when the catalog is saved. A command reports it once. An entry without a readable name is called by its number, such as `entry 2`. `add` refuses the name of a wrong entry too. An odd value under owners, on-call or deploy is still read as text when that loses nothing. An owner without a name, a mapping under on-call, or a deploy that is not a mapping counts as wrong, because the next save would delete it.

A file that is not YAML, or that has no list under `projects:`, cannot be read at all. The command then ends with exit status 1 and a message with the path, and for bad YAML with the line, and changes nothing.

Two readers behave differently. While an entry is wrong, `ww purge` names it and refuses to run. Otherwise it would leave its blocks in that project and delete the one file that says where the project is ([install-and-uninstall](../../install-and-uninstall/design/install-and-uninstall-design.md) DSGN-G). The hooks do not load the package. `feature_gate.py`, which `on-correction.py` asks, reads each `local_path:` line by itself, so a wrong entry does not affect the other projects there either.

This clause covers PRD-Z, PRD-AA.

### DSGN-F — `skill`

`skill list` prints the skills in the merged configuration. `skill new NAME` takes a NAME of small letters, digits and dashes that starts with a letter or a digit, and refuses any other with exit status 1 (PRD-AG). It scaffolds `~/.ww/skills/<name>/SKILL.md` and refuses to overwrite an existing file. Proposed skills wait in `~/.ww/pending/skills/` as JSON files, each carrying a status such as pending, approved, or rejected. `skill pending` lists every item in that folder whatever its status, ordered by file modification time, newest first, so approving or rejecting an item moves it to the top. For each it prints the id that `approve` and `reject` take, the status, the session and the description. A file there that is not a proposal is skipped.

`skill pending --approve-all` runs the approval below on every item whose status is pending, prints how many it approved, and names each of the others with the reason. `--type TYPE` limits `--approve-all` to items whose `type` field equals TYPE, but staged items have no `type` field, so with `--type` nothing is approved (QUES-R).

`skill approve ID` runs a safety check (a name of at least three characters that keeps PRD-AG, no dangerous commands in the description, a source session) and, on success, promotes the skill. The promoted folder is `~/.ww/skills/<folder>/`, where the folder name is the skill's name in lower case with spaces turned into dashes. It receives a `usage.json` record of where the skill came from and a `SKILL.md`. When a skill or command of that name already exists with different text, nothing is written, the item stays pending, and `approve` names the file. An item is marked approved only after the skill is in its place. The header of that file holds the name and the description in quotes, so that a colon does not break it, and the text repeats the description, because a session that uses the skill is given only the text. The skill is copied to the Claude Code command folder when absent, and to the OpenCode one when opencode is switched on.

**The name of a skill** (PRD-AG). Capitals and spaces in a proposed name are first turned into small letters and dashes. A name that is still not valid is not staged, does not count against the limit of three a day, and is logged. An ID with a `/` in it is "Not found", so no command reads or writes a record outside the queue. A record from before this rule can still be rejected. `init` and `sync` install skills that a project or the user named; there a name may still have capitals or spaces, and only a name that is a path is left out with a warning.

A failed check marks the item rejected. `skill reject ID` marks it rejected; for an approved skill it says that the skill stays installed and which files to delete. `approve` refuses a rejected item. To add such a skill after all, use `skill new`; a new proposal of the same name can be approved too. When `approve` refuses, it prints why. For both commands an unknown ID prints "Not found". All of these exit with 0 (QUES-D). This implements PRD-H, except for QUES-R.

**`skill import [FOLDER]`** implements PRD-M (`src/ww/skill_import.py`). Without FOLDER it takes the project `skill-factory` of the catalog, else a folder of that name in a usual place such as `~/project/`; when there is none it asks for a folder in a terminal, and otherwise stops with a message. A file named `skill.md`, which a Mac takes for `SKILL.md`, is copied as `SKILL.md`. A skill is a folder with a `SKILL.md`, up to four folders below the given one; hidden folders are skipped.

The skills are copied to `~/.claude/skills/coworker/`. Claude Code loads a folder there that has a `.claude-plugin/plugin.json` as a plugin of that name (`claude plugin init --help`, 2026-12-25). So a skill `deploy` is called `/coworker:deploy` and hides no other skill. A session started after the import has them.

| At the import | What happens |
|---|---|
| The skill is new, or changed in FOLDER only | It is copied |
| The copy was edited here since the last import | It is kept, even when the only edit is an added file; `--force` replaces it after a backup |
| An installed plugin has a skill of this name | It is left out; `--only <skill>` imports it |
| A hidden file, such as `.env`, or a link to one or to a file outside the skill | It is not copied |
| Two folders have the same name, or the name has a space | The skill is left out, and the command says so |
| `~/.claude/skills/coworker/` exists and this command did not make it | The command stops and changes nothing |

`imported.json` in that folder records where each skill came from and a checksum of it, which is how an edit is noticed. `--dry-run` only says what would happen. A skill deleted in FOLDER stays here. Each skill is first copied next to its final place and then moved there whole, so an interrupted import can be run again. The folders `node_modules` and `__pycache__` are not copied and not counted as an edit.

This clause covers PRD-AF.

### DSGN-G — `upgrade`

`upgrade [--dry-run] [-y]` rewrites old `INITIATIVE` markers as `FEATURE` in the `CLAUDE.local.md` of the home folder and of every checkout of every catalog project, with a backup under the label `initiative-markers` (feature-system DSGN-F). It lists the files. With `--dry-run`, or without a terminal and without `-y`, it stops there; in a terminal without `-y` it asks before writing. Last, it prints that `~/.claude/CLAUDE.md` is the user's and is not changed, and the path of the rules template to copy from by hand. This implements PRD-I.

Until commit `80e4465` (2026-12-16) the command also merged the template into `~/.claude/CLAUDE.md`, section by section, against the template as last written (ARD-H). [install-and-uninstall ARD-K](../../install-and-uninstall/decision-history/install-and-uninstall-decision-history.md) ended that. The merge itself, `src/ww/semantic_merge.py`, and its tests are still in the repository, and no command calls it.

### DSGN-H — `restore`

Backups are folders named `<YYYYMMDD-HHMMSS>-<label>` under `~/.ww/backups/` (`<YYYYMMDD-HHMMSS>.<NNN>-<label>` for a further copy of the same file in one second), each holding copies at their original absolute paths. At most twenty folders are kept per label; the `pristine` folder, the snapshot the installer takes before its first change and `uninstall --restore-pristine` restores, is never pruned, and neither are the folders labelled `old-layout`, which `ww migrate` makes. `restore BACKUP` accepts a path, a folder name, or a label, and a label picks the newest folder with exactly that label. A folder or label under `~/.ww/backups/` takes precedence over a folder of the same name in the current directory. It lists up to ten files, asks for confirmation unless `-y` is given, and copies every file back. The files it overwrites are copied first, under the label `pre-restore`; it does not delete files absent from the backup. Backups with the same label share a folder when one program makes them within 5 seconds of each other, or when they fall in the same second. The files of one run therefore come back together. When that folder already holds a copy of the file, the older copy is kept and the new one goes into a folder with the next number. If the local clock goes back, the first snapshot of a new run takes the next number at the label’s latest timestamp in a separate folder. Restore and pruning order these numbers numerically. One lock covers choosing the timestamp, copying, publishing and pruning. A copy is made under another name first, so one that a full disk cuts off is never taken for a backup. To add files to an existing snapshot, the complete merged directory is staged and swapped into place in one operation. If staging fails or the filesystem cannot exchange directories, the previous snapshot stays intact. The user's settings file is put back in one step, and only from a copy that holds a JSON object. An unknown backup, or a backup folder that holds no files, is an error with exit status 1. A folder whose name is not `<YYYYMMDD-HHMMSS>-<label>`, such as `pristine`, is refused (PRD-AK). So is a path to a folder that is not directly in `~/.ww/backups/` (QUES-V). Of `~/.claude.json` only the key `mcpServers` is put back (PRD-AH). This implements PRD-J.

This clause covers PRD-AC, PRD-AD.

### DSGN-I — `state-update`

`state-update [TASK] [-s SUMMARY]` walks up from the current folder to the first folder containing a `.ww/` folder, a `.coworker/` folder from before, or a `CLAUDE.local.md` file, and exits silently with status 0 if none is found. It writes `<root>/docs/state/state-<TASK>.md`, where TASK defaults to today's date; a slash in it becomes a dash, so the file stays in that folder. A new file gets a heading, a start time, a status line, and a `## Progress` section. An existing file gets a timestamped update. A summary is written as such an update into a new file too (QUES-H).

The walk ends below the home folder, which has a `.ww/` folder on every machine and is no project. PRD-K is met this way (QUES-L).

### DSGN-J — `statusline`

Moved on 2026-12-26 to [claude-status-bar DSGN-A](../../ui/features/claude-status-bar/design/claude-status-bar-design.md#dsgn-a).

### DSGN-K — The settings file

In the part [the settings file](core-cli-design-settings.md): the order in which the places of a setting are asked, the sections of the file, secrets, and `ww config`.

### DSGN-T to DSGN-Y and DSGN-AC — One settings file and its page

In the part [the settings page](core-cli-design-settings-page.md): the file `ww-config.json`, the page, who may change what, and what the first version leaves out. Not built.

### DSGN-Z to DSGN-AB — Secrets in the settings

In the part [secrets](core-cli-design-secrets.md): how a secret is kept, and what keeps a model away from it. Not built.

### DSGN-L to DSGN-P — The shipped skills

In the part [the shipped skills](core-cli-design-skills.md): what `skills/` holds, the frontmatter schema, the checks on a skill's text, the file `skill new` writes, and the record of a proposed skill.

### Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| Whether secrets in MCP environments should be expanded from the environment or `~/.ww/.env` | 人决定 | QUES-G |
| Whether `sync` should delete skills removed from the configuration | 人决定 | QUES-J, ARD-P |
| Whether an adapter for Cursor is wanted | 人决定 | UNKNOWN; the 2026-11-04 draft claimed one, and none exists |

## Testing Decisions

Most command tests use Click's test runner and a temporary home directory; some read or write the real one (QUES-X); adapters and the merge are tested directly. The cases are in the [test plan](../test-plan/core-cli-test-plan.md).

## Out of Scope

The feature commands, analytics, memory, the auto-worker, and the installer have their own specifications.

## Further Notes

`sync` exits 0 even when an adapter fails, on purpose: an install or hook that runs it must not stop because one tool's file is malformed. The failure is the last line printed.

## Alternatives Considered

Writing each tool's file from scratch was rejected because it deletes the user's own servers and permissions. Tracking ownership with markers inside JSON was rejected because JSON has no comments; a separate record of written entries is used instead (ARD-B).

## Drawbacks

The project layer cannot override per-tool settings or a global skill of the same name. Skills are copied, so an edited skill reaches a tool only on the next sync.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Sync deletes a user's MCP server | Only servers recorded as written, and still unchanged, are removed (DSGN-C). Not mitigated for a `mcpServers` block in Claude Code's `settings.json`, which is always deleted (QUES-O) |
| Upgrade loses user lines | `upgrade` only rewrites old markers, with a backup, and no longer merges the rules template. The user copies from the template by hand (DSGN-G) |
| An overwrite cannot be undone | Backups before overwriting, and `restore` (DSGN-H); gaps in QUES-K, QUES-T |

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| **QUES-A** | `upgrade` crashed, before PR #20, when one section is a conflict and another is an overwrite or an addition, and `--force` was not given; the backup is taken and nothing is written. Fix the merge to keep conflicts? | Fixed in PR #20 (`8e3b48c`); see `test_upgrade_conflict_beside_overwrite_does_not_crash`. | cicidi | no |
| QUES-B | `init --project` overwrites an existing `.coworker/coworker.yaml` with no backup. Back it up, or refuse? | Neither: the file is kept, as `init --global` does. Built 2026-12-26 and confirmed by the owner the same day. Found in the code at `a0f4ce0`. Run in the home folder, it overwrote the global `~/.coworker/coworker.yaml` the same way (`../raw/review/2026-11-24-spec-review-core-cli-gaps.md`). | cicidi | no |
| **QUES-C** | An invalid `coworker.yaml` ends any command with a traceback. Print a one-line error naming the file? | Found in the code at `a0f4ce0`. | cicidi | no |
| **QUES-D** | `skill approve` reports a failed safety check as "Not found" and exits 0. Report the real reason? | The reason is printed since IMPL-S. Whether a refusal should exit with 1 is still open. Found in the code at `a0f4ce0`. | cicidi | no |
| **QUES-E** | The OpenCode adapter writes its file in place, twice, with no backup. Make it atomic and backed up like the others? | Yes; done in walter-worker PR #49 (`11ddbf0`, DSGN-C). Found in the code at `a0f4ce0`. | cicidi | no |
| **QUES-F** | `sync --global` has no effect. Remove the flag, or make it skip the project layer? | Found in the code at `a0f4ce0`. | cicidi | no |
| **QUES-G** | MCP environment values are copied literally, so a secret written in `coworker.yaml` lands in every tool's file. Expand references instead? | Not implemented; the 2026-11-04 draft claimed it was. | cicidi | no |
| **QUES-H** | `state-update -s` is ignored when the state file is first created. Write the summary then too? | Yes, by the AI's choice; built on 2026-12-27 (DSGN-I). Found in the code at `a0f4ce0`. | cicidi | no |
| **QUES-I** | A `restore` label also matches longer labels ending in it, so `sync` can pick a `json-sync` backup. Match the label exactly? | Yes, as PRD-J says; fixed on 2026-12-26 (DSGN-H). | cicidi | no |
| **QUES-J** | `sync` never removes a skill dropped from the configuration. A skill folder with a subfolder makes the Claude Code adapter fail with "Is a directory", so later files and later skills are not installed. Fix both? | Found in the code at `a0f4ce0`; the failure was reproduced by the 2026-11-24 review (I2). The failure is fixed (2026-12-27); **Answer (2026-12-27, the owner):** a skill walter-worker or the-super-lab brought is bound to it and goes when it goes, except the personal ones; built (ARD-P). | cicidi | no |
| **QUES-K** | `project sync` rewrites the project's `CLAUDE.local.md` with no backup. Back it up? | Found in the code at `a0f4ce0`. | cicidi | no |
| **QUES-L** | `state-update` treats the home folder as a managed project whenever `~/.ww/` exists, so it writes `~/docs/state/` from any unmanaged repository under the home folder. Exclude the home folder, or require `.ww/coworker.yaml`? | The home folder is excluded, by the AI's choice; built on 2026-12-27 (DSGN-I). Reproduced by the 2026-11-24 review (C1). The test of that time set the home folder to a folder without `.ww/`, so it did not catch this. Since PR #19 (`b03f596`, ARD-G) no hook runs it, so only a manual run writes there. | cicidi | no |
| **QUES-M** | Before PR #21, `upgrade` overwrote a section that both the user and the template changed, discarding the user's lines without listing them. This contradicts PRD-I. List them and keep the section as a conflict, or change the requirement? | Reproduced by the 2026-11-24 review (C2). Fixed in PR #21 (`f917bbf`) by a three-way merge (ARD-H). Without a base, the section is still overwritten, but its lines are listed first. Closed: `upgrade` no longer merges (DSGN-G). | cicidi | no |
| **QUES-N** | Before PR #20, the protected-span check compared spans by line number, so a change in line count above an untouched span is reported as a violation and `upgrade` exits 1. Compare span text instead? | Reproduced by the 2026-11-24 review (I1); fixed in PR #20 (`8e3b48c`). | cicidi | no |
| **QUES-O** | `sync` deletes a `mcpServers` block from Claude Code's `settings.json` and does not move its servers to `~/.claude.json`. Migrate them, or keep the block? | Reproduced by the 2026-11-24 review (I3). A `json-sync` backup is taken, but the action list does not mention the removal. **Answer (2026-12-27, the owner):** move them; built (DSGN-C). | cicidi | no |
| **QUES-P** | Keys in the `gemini` and `opencode` sections outside `extra` are dropped, and the `claude` section is never written to any file. Accept these keys, or remove the `claude` section from the template? | Reproduced by the 2026-11-24 review (I4). | cicidi | no |
| **QUES-Q** | `skill approve` promotes an item that was rejected earlier. This contradicts PRD-H. Refuse to approve a rejected item? | Reproduced by the 2026-11-24 review (I5). **Answer (2026-12-26, the lead, on the owner's order to decide):** yes, refuse; `skill new` is the way back. Built by IMPL-S. | cicidi | no |
| **QUES-R** | `skill pending --approve-all` counts items that failed the safety check as approved, and `--type` filters on a field staged items never have. Count only promotions, and remove or fix `--type`? | Found by the 2026-11-24 review (I6) and confirmed in the code at `a0f4ce0`. Only promotions are counted since 2026-12-27; `--type` is still open. | cicidi | no |
| **QUES-S** | `project sync` deletes everything after a START marker that has no END marker, with no backup. Refuse, or stop at the next heading? | Refused, by the owner's answer to the same question about the rules block (feature-system QUES-N, PRD-AX): both blocks are written by one function. Reproduced by the 2026-11-24 review (I7). | cicidi | no |
| **QUES-T** | `project add`, `edit`, and `remove` rewrite `~/.ww/project.yaml` with no backup, dropping comments and unknown keys. Back it up and keep them? | Found by the 2026-11-24 review (W2) and confirmed in the code at `a0f4ce0`. | cicidi | yes |
| **QUES-U** | `sync --project` resolves global skill paths against the project folder, so they are not found. Resolve each skill against the file that declared it? | Found by the 2026-11-24 review (W4) and confirmed in the code at `a0f4ce0`. **Answer (2026-12-26, the lead, on the owner's order to decide):** yes. Built by IMPL-S. | cicidi | no |
| **QUES-V** | `restore` accepts any directory and copies its files onto the mirrored absolute paths. Restrict it to `~/.ww/backups/`? | Found by the 2026-11-24 review (W5) and confirmed in the code at `a0f4ce0`. Today the name of the folder decides, wherever it lies (DSGN-H). **Answer (2026-12-26, the lead, on the owner's order to decide):** yes, `restore` takes only a folder under the backups. Built by IMPL-S. | cicidi | no |
| **QUES-W** | The safety check allows `/` and `..` in a skill name, so promotion can write outside `~/.ww/skills/`. Reject them? | Answered with QUES-AE: they are refused since IMPL-R. Found by the 2026-11-24 review (minor). | cicidi | no |
| **QUES-X** | Some tests use the real home folder; one overwrote the owner's `~/.coworker/project.yaml` on 2026-11-24. Give every test a temporary HOME? | `test_cli.py` `test_the_block_is_cleared_elsewhere_too` calls `save_project_catalog`, which writes `config.py:185` at `634adf1`; `test_status` reads the real config. | cicidi | yes |
| QUES-Y | `tracker.url` and `tracker.auth` are accepted and nothing reads them. Build a use for them, or drop them? | Open since install-and-uninstall ARD-X (IMPL-N) **Answer (2026-12-26, the lead, on the owner's order to decide):** drop them. Built by IMPL-S. | cicidi | no |
| QUES-Z | Two skills (`status`, `worktree-lead`) have the frontmatter field `user-invocable: true`, and `skills/SCHEMA.md` permits no other fields. Add it to the schema, or take it out of the skills? | No test looks for unknown fields. **Answer (2026-12-26, the lead, on the owner's order to decide):** the schema gets the field. Built by IMPL-S. | cicidi | no |
| QUES-AA | All ten shipped skills write `compatibility` as text such as `claude-code,opencode`; the schema asks for a list. Which is the rule? | No code reads the field. **Answer (2026-12-26, the lead, on the owner's order to decide):** text with commas, as every skill has it; the schema says so. Built by IMPL-S. | cicidi | no |
| QUES-AB | The schema's rules for the form of the name, unique names, the form of the version, lower-case triggers and unknown fields have no test. Add them? | The shipped skills keep the first four; the last is QUES-Z. **Answer (2026-12-26, the lead, on the owner's order to decide):** yes. Built by IMPL-S. | cicidi | no |
| QUES-AC | A skill's text can change without its version, because only a commit hook that nothing installs compares them. Check it in every pull request, or drop the rule? | From `aee499f` (2026-12-12) to `07fe388` the texts of `feature`, `knowledge`, `project` and `walter-worker-fix` changed and their versions did not. An installed copy no longer depends on this field: each commit is a new version of the plugin (install-and-uninstall ARD-I). **Answer (2026-12-26, the lead, on the owner's order to decide):** check it in every pull request. Built by walter-worker IMPL-I. | cicidi | no |
| QUES-AD | The `SKILL.md` of an approved skill has only `name` and `description`, so it does not meet the schema. Does the schema apply to it? | The quoting that was missing came with commit `e8e2575`; the other three required fields are still absent. **Answer (2026-12-26, the lead, on the owner's order to decide):** no; the schema is for shipped skills, and it says so. Built by IMPL-S. | cicidi | no |
| QUES-AE | `skill new` takes any NAME, and a proposal takes any name a model gives. Accept only lower case with dashes? | Yes: small letters, digits and dashes, for `skill new`, a proposal and an approval alike (PRD-AG). Built by IMPL-R. Before that, tried on 2026-12-25 in a temporary home folder: `skill new` with `a/../../../escaped` writes outside `~/.ww/`, and with `foo: bar` it writes frontmatter that is not valid YAML. A proposal named `ab/cd` is written to a subfolder that `skill pending` never lists, and one named `../../out` lands outside the queue. Approval had the same gap (QUES-W). An offer kept from a session's page is cleaned first. | cicidi | no |
| QUES-AF | The test of commands in skills looks at the first word only, so `ww analytics` with a subcommand that does not exist passes. Check the whole command? | No shipped skill has such a mistake today. **Answer (2026-12-26, the lead, on the owner's order to decide):** yes. Built by IMPL-S. | cicidi | no |
| QUES-AG | The tests of the-super-lab's skills look for a checkout in `$THE_SUPER_LAB_DIR` or `~/project/the-super-lab` only. Look also in `~/project/the-super-lab-worktrees/the-super-lab`, the layout `ww feature start` makes? | On a machine with that layout, and on GitHub, they are skipped, so PRD-Y is checked only where someone sets the variable. **Answer (2026-12-26, the lead, on the owner's order to decide):** yes. Built by IMPL-S. | cicidi | no |
| QUES-AH | `skill new --project` writes into a folder that, as the command itself prints, nothing looks into. Keep the option? | Still so at `07fe388`. **Answer (2026-12-26, the lead, on the owner's order to decide):** drop the option. Built by IMPL-S. | cicidi | no |
| QUES-AI | `usage.json` says `state: pending` right after the user approved the skill. Write `active`? | The Evolution page counts only `active` skills, so an approved one is not counted until its state is changed there (`src/ww/dashboard/queries_evolution.py`). **Answer (2026-12-26, the lead, on the owner's order to decide):** yes. Built by IMPL-S. | cicidi | no |
| QUES-AJ | In a checkout, `sync` replaces a copy in `~/.ww/skills/` that has the name of a shipped skill, also one the user edited. Take a backup first? | **Answer (2026-12-26, the lead, on the owner's order to decide):** yes; built (DSGN-C). | cicidi | no |
| QUES-AK | The issue allows the value of a key as text in `ww-config.json` ("path here, or config in the json") and wants that no model can read it. Both cannot be had. May a key stand there as text? | decided (2027-01-01): by the owner on 2027-01-01: yes; the key of the stand-in may be text in the file, and a file path is taken too (ARD-AC, IMPL-AH) | cicidi | no |
| QUES-AL | No model can be kept from reading a key that `ww` uses. Is protection against accidents enough, and may `ww setup` add a rule to the settings of Claude Code and OpenCode that forbids the folder of the secrets? | Open. Proposed: yes to both, and the owner tries the sandbox once by hand (DSGN-AA). The second half of IMPL-AC waits for the answer. | cicidi | no |
| QUES-AM | May settings be changed from another machine with the dashboard's password? | Open. Not in the first version: they can be looked at (ARD-Z, the lead). The review found hardly any that is harmless. | cicidi | no |
| QUES-AN | May the two options of the plugin in Claude Code go away, so that the page is the only place? | Open. Proposed: yes, as the last step (ARD-T, IMPL-AE). | cicidi | no |
| QUES-AO | Should the servers, skills and permissions in `coworker.yaml` move into `ww-config.json` too? | Open. No for now (the lead, 2026-12-28): they describe other programs' files (ARD-S). "One file" then means one file for the switches of walter-worker. | cicidi | no |

## Reversibility

Files backed up before a change can be restored with `ww restore <label>`: `init` for `init`, `json-sync` for the settings `sync` writes, `initiative-markers` for the files `upgrade` rewrites. Writes without a backup (QUES-K, QUES-T, and the `.gitignore` lines `init` appends) are not reversible by the tool. Removing a server from `coworker.yaml` and syncing again prunes that server, unless the user has edited it. Permissions that `sync` adds are never removed by a later sync, so they must be removed by hand or restored from a backup. A skill `sync` removed comes back with `ww restore skill-sync`.

## Terms

| Term | Meaning |
|---|---|
| Adapter | The part of `sync` that translates the configuration into one tool's settings format |
| MCP server | An external tool server an AI tool connects to through the Model Context Protocol |
| Protected span | Text between `<!-- PROTECTED -->` and `<!-- END PROTECTED -->` (or the START/END spelling) that the section merge must never change (DSGN-G) |
| Backup label | The word at the end of a backup folder's name, naming the command that took it |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft (never committed) |
| 0.2 | 2026-11-24 | Rewritten from the code at `a0f4ce0` with the 13 required sections; gaps recorded as QUES-A to QUES-K (ARD-A, ARD-D) |
| 0.3 | 2026-11-24 | Review fixes: false claims corrected (backups, rollback, per-tool sections, project-file search, reversibility); exit statuses and `skill pending` options added; gaps recorded as QUES-L to QUES-W (ARD-D, ARD-F) |
| 0.4 | 2026-11-24 | QUES-A, QUES-M, and QUES-N answered by PRs #20 and #21; QUES-L not blocking after PR #19 (ARD-G, ARD-H) |
| 0.5 | 2026-11-24 | Rechecked at `634adf1`; PRD-I limit stated; `pristine` explained; QUES-X (tests use the real home) added |
| 0.6 | 2026-12-07 | DSGN-G: `upgrade` migrates old `INITIATIVE` markers first (issue #60) |
| 0.7 | 2026-12-14 | `skill approve`: what the `SKILL.md` of an approved skill holds |
| 0.8 | 2026-12-25 | DSGN-E: owners, on-call, Slack channels and deploy facts (PRD-L); `project sync` writes `CLAUDE.local.md` |
| 0.9 | 2026-12-25 | DSGN-F: `skill import` (PRD-M); DSGN-J: `statusline` (PRD-N) |
| 0.10 | 2026-12-25 | DSGN-K (part on the settings file) and QUES-Y moved here from install-and-uninstall |
| 0.11 | 2026-12-25 | `upgrade` rewrites old markers as `FEATURE` (feature-system ARD-K) |
| 0.12 | 2026-12-25 | DSGN-L to DSGN-P (part on the shipped skills) and QUES-Z to QUES-AI added; DSGN-F: an approved skill goes to OpenCode only when it is switched on |
| 0.13 | 2026-12-25 | DSGN-A, DSGN-G: no command writes a `CLAUDE.md` since commit `80e4465` (install-and-uninstall ARD-K); QUES-M closed |
| 0.14 | 2026-12-26 | DSGN-J moved to claude-status-bar (ui ARD-A) |
| 0.15 | 2026-12-26 | DSGN-H: a backup never replaces an older copy of the same second, a label matches exactly, and `restore` copies what it overwrites first; QUES-I answered |
| 0.16 | 2026-12-26 | DSGN-J: the signs and colors, the installed version (ARD-O), the project's path, and the session's name and ID apart |
| 0.17 | 2026-12-26 | DSGN-A: `init --project` keeps an existing `coworker.yaml` (QUES-B, no longer blocking); DSGN-D: sessions are counted across worktrees |
| 0.18 | 2026-12-26 | The clauses name the new requirements PRD-Z to PRD-AF; QUES-B is confirmed |
| 0.19 | 2026-12-26 | DSGN-E: each entry is read by itself (PRD-AA); QUES-AE answered |
| 0.20 | 2026-12-26 | Answered: QUES-Q, QUES-U, QUES-V, QUES-Y, QUES-Z, QUES-AA, QUES-AB, QUES-AC, QUES-AD, QUES-AF, QUES-AG, QUES-AH, QUES-AI |
| 0.21 | 2026-12-26 | DSGN-E, QUES-S: `project sync` leaves a file without the END marker alone (feature-system IMPL-S) |
| 0.22 | 2026-12-26 | DSGN-E: what counts as wrong, a file that is no YAML, purge and the hooks; DSGN-F: the rule for names (PRD-AG); QUES-W and QUES-AE are built |
| 0.23 | 2026-12-26 | From the backfill of 2026-12-12: DSGN-C and DSGN-H cover PRD-AH to PRD-AK; QUES-E answered; QUES-AJ added |
| 0.24 | 2026-12-26 | DSGN-C, DSGN-F, DSGN-H: skill paths, rejected skills and `restore`, as built by IMPL-S; QUES-D half answered |
| 0.25 | 2026-12-26 | DSGN-C: `sync` copies a differing skill before it replaces it; QUES-AJ answered |
| 0.26 | 2026-12-26 | OpenCode may run the program under both names (walter-worker PRD-X) |
| 0.27 | 2026-12-27 | DSGN-H: the backups of one run share a folder also when the second changes under it |
| 0.28 | 2026-12-27 | DSGN-C: skills with subfolders, a skill already in place, the file OpenCode reads in a project, `extra` merged key by key, the user's own `ww *` rule, unreadable files named; QUES-J half answered |
| 0.29 | 2026-12-27 | DSGN-F: `skill pending` shows the description and the id, a proposal never takes over a skill of the same name, only promotions are counted, unreadable records; QUES-R half answered |
| 0.29.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.29.2 | 2026-12-27 | Risks: one row for an overwrite in place of two; the gaps left are QUES-K and QUES-T. The risk of `upgrade` follows DSGN-G: it no longer merges |
| 0.30.0 | 2026-12-27 | DSGN-C: `sync` removes skills it installed that are dropped (ARD-P), and moves servers out of `settings.json`; QUES-J and QUES-O answered |
| 0.31.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.32.0 | 2026-12-27 | DSGN-I: the home folder is no project, the first summary is written, a slash in the task; QUES-H and QUES-L answered |
| 0.33.0 | 2026-12-27 | DSGN-B and `status`: the global file no longer counts as the file of a project; `project add <folder>`; `skill import` of a `skill.md`; the setting `llm.keep_claude_env` |
| 0.34.0 | 2026-12-28 | DSGN-E: the lock of the catalog (cicidi/walter-worker#300) |
| 0.35.0 | 2026-12-28 | DSGN-E: how long a command waits for the lock. DSGN-H: the backups of `ww migrate` are never pruned (cicidi/walter-worker#300) |
| 0.36.0 | 2026-12-28 | DSGN-E: the files of the user are written in one step |
| 0.37.0 | 2026-12-28 | Two parts added: DSGN-T to DSGN-Y and DSGN-AC, DSGN-Z to DSGN-AB; QUES-AK to QUES-AO (cicidi/walter-worker#302) |
| 0.38.0 | 2026-12-28 | DSGN-H: a backup is whole or not there; a further copy in one second has a number in place of a later second; what is checked before the settings come back (cicidi/walter-worker#302) |
| 0.38.1 | 2027-01-01 | QUES-AK answered by the owner (ARD-AC) |
| 0.38.2 | 2027-01-02 | DSGN-H: serialize timestamp selection and copying so concurrent snapshots preserve restore order (cicidi/walter-worker#480) |
