---
name: project
version: 0.1.0
description: |
  Use when managing the project catalog — add, edit, remove, list, show,
  or sync projects. Use when the user mentions project catalog, adding a
  project, or syncing IDE configs.
triggers:
  - project
  - project catalog
  - add project
  - remove project
  - list projects
  - sync projects
when-to-use: >
  Use when adding, editing, or removing a project from the catalog, listing
  tracked projects, or syncing project context into IDE configs.
license: MIT
compatibility: claude-code,opencode
---

# project

Manage the project catalog (`~/.coworker/project.yaml`). Each entry tracks
a project's local path, repo URL, team, owners, on-call, Slack channels, deploy
facts, and upstream/downstream relationships. A feature's sessions are given
these at their start (`coworker feature facts <name>`, the lines `Context of`).

## When to Use

- Adding, editing, or removing a project from the catalog
- Listing tracked projects
- Syncing project context into IDE configs

## When NOT to Use

- Creating an feature (cross-project work context) → use /feature
- Managing skills → use /skill

## Process

### No subcommand given

List all projects and ask what the user wants to do.

### Subcommands

| Subcommand | CLI equivalent | Description |
|------------|---------------|-------------|
| `add <name>` | `coworker project add <name>` | Add current directory as a tracked project |
| `edit <name>` | `coworker project edit <name>` | Modify path, repo, team, owners, on-call, Slack channels, deploy facts, upstream/downstream |
| `remove <name>` | `coworker project remove <name>` | Remove from catalog |
| `list` | `coworker project list` | List all tracked projects |
| `show <name>` | `coworker project show <name>` | Show full project entry as YAML |
| `sync` | `coworker project sync` | Re-inject static project context into IDE configs |

### add workflow

When the user runs `add`:
1. Auto-detect: language, framework, repo URL (from git remote), IDE support
2. Ask for: team name, upstream/downstream project names
3. Run `coworker project add <name> --path . --repo <url> --team <team>`
4. If upstream/downstream given, run `coworker project edit <name> --add-upstream X --add-downstream Y`
5. Ask once who owns the project, who is on call, which Slack channels it has, and where it runs. Record what the
   user gives; skip what they do not know:
   `coworker project edit <name> --add-owner <person> --oncall <who> --add-slack '#channel' --deploy env=prod`.
   `--deploy KEY=VALUE` holds facts such as `env`, `region` or a status page, never a secret: one that looks
   like a secret is refused. To correct an entry: `--remove-owner <person>`, `--remove-slack <channel>`,
   `--deploy KEY=` and `--oncall ""`. Owners, on-call and deploy facts stay in `~/.coworker/project.yaml` and
   go to a feature's sessions; `project sync` leaves them out of the block it writes into each project's
   `CLAUDE.local.md`, which does hold the Slack channels
