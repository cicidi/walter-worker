---
feature: core-cli
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Core CLI — Design: file safety

This part belongs to the [design](core-cli-design.md). It specifies how `sync`, `restore`, and `upgrade` protect files that the user or another program owns, as changed by walter-worker PRs #40, #45, #46, #49, #51, and #64. The requirements are PRD-L to PRD-R in the [PRD part](../prd/core-cli-prd-file-safety.md), and the decisions are ARD-I to ARD-N in the [decision history part](../decision-history/core-cli-decision-history-02-2026-12.md). Every statement below was read from the code at commit `aee499f`; a statement that is an inference says so.

## Design

### DSGN-J — `~/.claude.json` belongs to Claude Code

`~/.claude.json` is the file where Claude Code keeps its own state: its list of projects, usage counters, and onboarding marks. Claude Code rewrites it about once a minute. walter-worker manages exactly one key in it, `mcpServers`, the list of MCP servers (MCP, the Model Context Protocol, is how an AI tool connects to external tool servers).

When `sync` writes MCP servers, it reads the whole file, changes only the `mcpServers` key, and writes every other key back as it was read. It does not write the file at all when the merged server list equals the list already there. A `mcpServers` value that is not a map, such as `null`, is treated as an empty list. The same rules apply to `<project>/.mcp.json`, the file `sync --project` writes, because both go through the same step.

When the file exists but cannot be read, or does not hold a JSON object, `sync` leaves it untouched, does not update its record of written servers, and reports the line `[warn] MCP sync skipped: <path> does not hold a JSON object; left untouched`. The reason is that a read can land in the middle of one of Claude Code's own writes, and a half-written file must not be replaced. The rest of the sync still runs, and the command still exits 0. This implements PRD-L for `sync`. Source: `src/coworker/adapters/claude.py`, the MCP step, at `aee499f`; PR #46.

### DSGN-K — How `sync` writes a file

All three adapters (Claude Code, Gemini CLI, OpenCode) now write their settings file through one shared write step. Since PR #49 this includes the OpenCode adapter, which used to open its file for writing twice in a row with no backup; that closes QUES-E.

| Property of a settings write | Behavior at `aee499f` |
|---|---|
| Unchanged content | Nothing is written and no backup is taken |
| Changed content, file exists | The old file is first copied to a backup labelled `json-sync` |
| Atomicity | The new content goes to a temporary file in the same folder, which is then renamed over the target, so a crash leaves either the old file or the new one |
| Permission bits | An existing file keeps its permission bits; a file created for the first time is readable and writable by its owner only |
| Symbolic link | When the target is a symbolic link, the file it points at is written and the link stays a link |

The record of written servers, `~/.coworker/mcp-managed.json`, is also replaced by a temporary file and a rename, and after any write it is readable and writable by its owner only, because an entry can carry environment values. Each adapter saves this record only after its settings file has been written. If the settings write fails, the record keeps its old content, so it never claims a server that did not reach the file.

The OpenCode adapter still adds a permission that allows `coworker *` in bash. When the user has set `permission` to a single word such as `allow`, or `permission.bash` to a single word, the adapter leaves that setting as it is; before PR #49 a one-word `permission` crashed the sync. This implements PRD-M. Sources: `src/coworker/adapters/claude.py`, `gemini.py`, and `opencode.py` at `aee499f`; PRs #49 and #51.

### DSGN-L — Retiring the last server

The entry design (DSGN-C) says a server is removed only when the record shows walter-worker wrote it, it is no longer configured, and the file still holds exactly what was written. Before PR #49 the whole MCP step was skipped when the `mcp` list in `coworker.yaml` was empty, so the last server walter-worker had written could never be removed.

At `aee499f` each adapter runs its MCP step when the `mcp` list has at least one entry, or when the record holds at least one server for that settings file. With an empty list and a record, the recorded servers that are still unchanged are removed and the record is emptied. With an empty list and no record, the MCP file is not touched. This makes PRD-D hold for the empty list. Source: the three adapters at `aee499f`; PR #49.

### DSGN-M — Skill folders

The Claude Code adapter copies each enabled skill into `skills/<name>/` under the Claude Code folder (DSGN-C). Two rules were added.

A destination folder that is a symbolic link is left alone. The adapter reports `skill '<name>' is linked to <target> — left alone` and goes on to the next skill. Copying into such a folder writes through the link into whatever it points at; on the owner's machine this replaced six `SKILL.md` files in the walter-worker repository with older copies. This implements PRD-N. Source: PR #40.

walter-worker's own skills are installed from the repository. `~/.coworker/skills/` holds a copy of each skill, called the central copy here, and `sync` installs from it. For a global sync, when a configured skill has a relative path that points at a folder under `~/.coworker/`, and the repository the package runs from has `skills/<name>/SKILL.md`, the adapter first copies each top-level file of the repository's skill folder over the central copy where the two differ, and reports `refreshed '<name>' from <path>`. It then installs the central copy as before. A skill the repository does not ship is installed as it is. `sync --project` does not refresh. When the package is installed from a wheel (a built package with no repository beside it) there is no repository `skills/` folder, so nothing is refreshed; this last point is an inference from how the folder is located, and matches the PR's description. This implements PRD-O. Source: PR #45.

The refresh takes no backup of the central copy and matches by name only (QUES-Y).

### DSGN-N — What `restore` accepts

`restore BACKUP` still resolves its argument as a path, a folder name under `~/.coworker/backups/`, or a label (DSGN-H). Since PR #49 the resolved folder must also have the name form that walter-worker's own snapshots use, `<YYYYMMDD>-<HHMMSS>-<label>`. Any other folder ends the command with exit status 1 and the message that the folder "was not made by a coworker snapshot", and nothing is written. The `pristine` folder is the main case: it holds its files at the top level, so before this check `coworker restore pristine` would have written `/CLAUDE.md`. The pristine snapshot is restored only by `uninstall.sh --restore-pristine` ([setup-deploy](../../setup-deploy/design/setup-deploy-design.md) DSGN-B).

The check looks at the folder's name only. A folder outside `~/.coworker/backups/` whose name has that form is still accepted, which leaves part of QUES-V open. This implements PRD-P. Source: `src/coworker/backup.py` and the `restore` command in `src/coworker/cli.py` at `aee499f`.

### DSGN-O — What `restore` writes

Before it copies anything back, `restore` copies the current version of every file it is about to overwrite into a new backup labelled `pre-restore`, and prints that backup's name. A restore can therefore be undone with `coworker restore <that folder name>`. Taking this copy never deletes older backups at that moment, so it cannot remove the backup being restored. When none of the target files exists, no `pre-restore` backup is taken. This implements PRD-Q.

Every file is then copied to its original path, with one exception. A backed-up `~/.claude.json` is not copied over the live file, because the live file holds everything Claude Code wrote since the backup (DSGN-J). Three cases apply.

| Live `~/.claude.json` | What `restore` does |
|---|---|
| Missing | Copies the backed-up file whole |
| A JSON object | Sets `mcpServers` to the backed-up value, or removes the key when the backup has none; keeps every other key; replaces the file by rename and keeps its permission bits |
| Not a JSON object after two reads half a second apart | Leaves it untouched, prints a message, and does not count it as restored |

The file list that `restore` prints before asking marks this file `(mcpServers only)` and explains that the next `coworker sync` writes the server list from `coworker.yaml` again, and where the whole old file stays. This implements PRD-L for `restore`. A backed-up copy that is itself not valid JSON is not handled (QUES-Z). Source: `src/coworker/backup.py` at `aee499f`; PR #49.

### DSGN-P — Marker migration in `upgrade`

The entry design (DSGN-G) states that `upgrade` first rewrites old `INITIATIVE` markers as `FEATURE` and when it only lists, asks, or writes. The details are these.

The files examined are `CLAUDE.md` and `CLAUDE.local.md` in the home folder and in every checkout of every project in the catalog. A checkout is the project's own folder or one of its git worktrees (extra working folders of the same repository, as `git worktree list` reports them). A catalog path that is not a git repository counts as one folder, and a missing folder is skipped. A file that cannot be read as UTF-8 text is skipped without a message.

| Old text | Rewritten as |
|---|---|
| `<!-- INITIATIVE:<name> START -->` and `END`, with any spacing | `<!-- FEATURE:<name> START -->` and `END`, in the exact form the code writes today |
| `## Active Initiative:` on the line right after a start marker | `## Active Feature:` |
| `<!-- INITIATIVE_PLACEHOLDER -->` | `<!-- FEATURE_PLACEHOLDER -->`; when the file already has the new placeholder, the old one is removed, so one placeholder remains |

Text the user wrote that merely mentions an initiative is not changed, because the heading is rewritten only where it opens a marker block. A file without old markers is never written.

The command prints `Old INITIATIVE markers to rewrite as FEATURE in <n> file(s):` and the paths. With `--dry-run`, or without a terminal and without `-y`, it writes nothing. With `-y` it writes. In a terminal without `-y` it asks `Rewrite these <n> file(s)?` with yes as the default; answering no leaves the files alone, and the command goes on to the template merge either way. Before writing, all files about to change are copied into one backup labelled `initiative-markers`. A second run finds nothing and prints nothing. The step runs before the check for a missing `~/.claude/CLAUDE.md`, so it also runs on a machine that has no global file. The migration is deprecated and is removed after 0.2.0 together with the code that still reads the old markers (feature-system ARD-F). This implements PRD-R. A project that is not in the catalog is never migrated (QUES-AA). Sources: `src/coworker/marker_migration.py` and `src/coworker/cli.py` at `aee499f`; PR #64.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| `sync` erases Claude Code's own state | Only the `mcpServers` key is changed, and an unreadable file is left alone (DSGN-J) |
| A crash during a write leaves an empty settings file or an empty record | Both are replaced by rename (DSGN-K) |
| A restore loses the files it overwrites | They are copied to a `pre-restore` backup first (DSGN-O) |
| A restore writes files to the filesystem root | Only folders with the snapshot name form are accepted (DSGN-N) |
| The marker migration rewrites a file the user did not expect | Files are listed first, an interactive run asks, and a backup is taken (DSGN-P) |

## Open Questions

These rows continue the tracker in the [design](core-cli-design.md#open-questions).

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-Y | The refresh in DSGN-M overwrites files in `~/.coworker/skills/<name>/` with no backup, and decides by the skill's name alone, so a user's own skill with the same name as a repository skill is overwritten too. It also never deletes a file the repository skill dropped. Back the copy up first and check more than the name? | Read in `src/coworker/adapters/claude.py` at `aee499f`; not reproduced. It conflicts with ARD-C, which asks for a backup before every overwrite of a user-visible file. | cicidi | no |
| QUES-Z | When the backed-up copy of `~/.claude.json` is not valid JSON, `restore` stops with an error, exit status 1, after the files listed before it were already restored. Guard this case, and restore the remaining files? | Inference from `src/coworker/backup.py` at `aee499f`: reading the backed-up copy is not guarded. Not reproduced. Such a copy can exist when the backup was taken in the middle of one of Claude Code's writes. | cicidi | no |
| QUES-AA | `upgrade` migrates old markers only in the home folder and in catalog projects. A project outside the catalog keeps its old markers, and after the old-marker reading code is removed (after 0.2.0) its block is no longer recognized. Warn before the removal, or let `upgrade` take a path? | Read in `src/coworker/marker_migration.py` at `aee499f`. | cicidi | no |
| QUES-AB | PR #39 changed the heading of the template's Golden Rule section. `upgrade` matches sections by heading, so an existing `~/.claude/CLAUDE.md` keeps the old section and gets the new one appended, and then holds two rules that contradict each other. Should a renamed template section replace the old one? | Inference from `src/coworker/semantic_merge.py` and the template at `aee499f` ([templates part](core-cli-design-templates.md)); not run. | cicidi | no |

## Reversibility

A settings file that `sync` changed is restored from its `json-sync` backup, now also for OpenCode. A restore is undone from its `pre-restore` backup. The marker migration is undone with `coworker restore initiative-markers`, which brings back the newest backup with that label. The refresh of a central skill copy has no backup (QUES-Y).

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the code at `aee499f`: DSGN-J to DSGN-P for PRs #40, #45, #46, #49, #51, and #64; QUES-Y to QUES-AB |
