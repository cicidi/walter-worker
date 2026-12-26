---
name: feature
version: 0.3.0
description: |
  Use when managing cross-project features — create, edit, activate, deactivate,
  list, show, or delete. Use when the user mentions features, wants to switch
  active context, or needs to organize cross-project work.
license: MIT
compatibility: claude-code,opencode
triggers:
  - feature
  - features
  - create feature
  - activate feature
  - switch feature
  - list features
  - delete feature
when-to-use: >
  Use when creating, editing, activating, deactivating, listing, showing, or
  removing a cross-project feature context.
---

# feature

Manage cross-project features — work contexts that group projects, links,
decisions, and reference docs.

Renamed from `initiative`; that name remains available as a deprecated alias
until it is removed after 0.2.0.

## When to Use

- Creating, editing, or removing a feature
- Activating or deactivating the current feature context
- Listing or viewing feature details

## When NOT to Use

- Managing projects in the catalog → use /project
- General task tracking → use /status

## Process

### No subcommand given

List current features and ask what the user wants to do. If exactly one
feature is active, show a summary with key info.

### Subcommands

| Subcommand | CLI equivalent | Description |
|------------|---------------|-------------|
| `create <name>` | `coworker feature create <name>` | Create a new feature with guided setup |
| `edit <name>` | `coworker feature edit <name>` | Modify fields, add projects/links/decisions/docs |
| `activate <name>` | `coworker feature activate <name>` | Set as active context, inject into IDE configs |
| `deactivate` | `coworker feature deactivate` | Remove current feature from IDE configs |
| `list` | `coworker feature list` | List all features for the current project |
| `show <name>` | `coworker feature show <name>` | Display full YAML config |
| `delete <name>` | `coworker feature remove <name>` | Permanently remove (asks confirmation) |

`coworker initiative ...` still works and prints a deprecation warning; it is
removed after 0.2.0. Use `coworker feature`.

After `create` or `activate`, move the session into the feature's worktree
(see "Move the session into the feature's worktree").

### Create workflow (guided)

When the user runs `create`, don't just pass through to CLI. Instead:
1. Ask for the feature name (kebab-case)
2. Ask for a one-sentence description
3. Ask which projects are in scope (suggest from project catalog)
4. Run `coworker feature start <name> -d "<desc>" -p <project-dir>`. In a git
   checkout this makes the feature's worktree, or reuses the one it has, and
   activates the feature there. Without `--branch` the project is recorded
   with the branch checked out there (`feat/<name>` in the worktree), or with
   none outside git
5. Move the session into that worktree (see below)
6. Before the first research step, load the context of the projects in scope: run
   `coworker feature facts <name> -p <worktree>` and read each `Context of <project>` line (team, owners,
   on-call, Slack channels, upstream, downstream, deploy facts, and the stack found in the project's folder,
   which is a guess from its files). A new session of the feature gets the same lines at its start. A project
   named under `Not in the project catalog` needs `coworker project add` first. For a project in scope with
   no line, or with no team or channels in it, offer once to record them with `coworker project edit` (see
   /project)

### Move the session into the feature's worktree

`coworker` runs as a child process, so it cannot change the folder the session
works in. After `start` the feature is active in its worktree while the session
is still in the original checkout. Move it there yourself.

1. Find the worktree. `start` prints `Open sessions for this feature in <path>`.
   For `activate`, look for branch `feat/<name>` in `git worktree list`. Take
   the path from one of these two; do not build it by hand, the layout can
   change.
2. For `activate`, when the feature has a worktree, activate it there:
   `coworker feature activate <name> -p <path>`.
3. When the session is not already in that folder, switch into it. In Claude
   Code call `EnterWorktree` with `path` set to it. Do this also when the
   worktree existed before: reporting the path, or telling the user to open a
   new session, is not enough when the session can switch.
4. Check with `pwd` and `git branch --show-current`, and tell the user which
   folder and branch the session is in now.

Stay where you are when there is no worktree: the project is not a git
checkout, `--no-worktree` was given, or `start` printed `No worktree (...)`.
In a client with no tool that switches folders (OpenCode), give the user the
path and ask them to start the next session there.

### Edit workflow

1. Show current feature state (all fields)
2. Ask what to change: description, add project (name:role:branches), add link (Title|URL), add decision (date|decision|rationale|by), add reference doc (Title|path)
3. If target feature is currently active, warn: "Changes take effect immediately in IDE context"
4. Run the corresponding `coworker feature edit` command with `--add-*` flags
5. Offer to archive (`--archive`) if the feature is complete

### Delete workflow

1. Show the feature summary before confirming
2. Ask for confirmation — deletion is permanent
3. If the feature is currently active, deactivate first
4. Run `coworker feature remove <name>` (or `--force` to skip prompt)
