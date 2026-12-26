---
name: init
version: 0.1.1
description: Auto-scan project and generate config — detects language, dependencies, IDEs
triggers:
- init
- setup coworker
- initialize walter worker
- coworker init
when-to-use: When setting up walter-worker for a new project
license: MIT
compatibility: claude-code,opencode,gemini
---

# init

Auto-scan project and generate configuration.

## Usage

```bash
coworker init
```

It asks whether to set up the global config; `--global` and `--project` answer that.
For a project, the CLI will:
1. Scan the project for language, framework, dependencies
2. Detect installed IDEs
3. Show findings for confirmation
4. Create `.coworker/coworker.yaml`; one that exists is kept
5. Create `docs/` and `CLAUDE.local.md`, or refresh its Project Info section, and add
   `CLAUDE.local.md` and `docs/state/` to `.gitignore` when it creates the file

It never writes `CLAUDE.md`.

After init, run `coworker sync` to apply.
