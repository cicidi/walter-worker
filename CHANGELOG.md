# Changelog

## 2026-12-27 — The name `ww` everywhere

The folder is `~/.ww` now (before: `~/.coworker`), the variables are `WW_<NAME>` (before: `COWORKER_<NAME>`), and the Python package is `ww` in `src/ww` (before: `coworker` in `src/coworker`). The program has been `ww` for a while already.

### What goes on working
- A machine that has `~/.coworker` keeps using it. No update moves the folder.
- `COWORKER_<NAME>` counts when `WW_<NAME>` is not set, so a shell profile or a service file of yours needs no change today.
- A project's `.coworker/` is read after its `.ww/`. Neither is moved.
- `python -m coworker.<module>` runs the same module of `ww`, for hooks, services and memory servers set up before.
- The command `coworker` starts `ww` and says so at a terminal. All these older names will be taken out in a later version.

### What you can do
- `ww check` lists what on the machine still uses an older name.
- `ww migrate names --folder` moves the folder to `~/.ww` and leaves `~/.coworker` as a link to it, so open sessions go on. The status line, the services of `ww service install` and the links in `~/.local/bin` then name `~/.ww`. The move has been run on Linux only, not yet on a Mac.
- A Qdrant service named `coworker-qdrant` was set up by hand and stays as it is. `setup/qdrant/README.md` says how to replace it with `walter-worker-qdrant`.

### New machines
- They get `~/.ww` from the start, and `~/.coworker` as a link to it for programs that know the older name.

## 2026-07-08 — Polish Loop (autonomous, manager + deepseek worker + QA gate)

### Pipeline validated
- Manager(glm) → worker(deepseek-v4-pro) → tester(pytest) → reviewer(glm) → push. Worktree-isolated, never touches master.

### Fixes
- **B1**: fix 3 failing `tests/python/test_state_update.py` tests. Root cause: `tests/python/test_skill_frontmatter.py::test_scaffold_conforms` used a raw `os.chdir(tmp)` (never restored) → process cwd pointed at a deleted `TemporaryDirectory` → subsequent `monkeypatch.chdir` raised `FileNotFoundError: os.getcwd()`. Switched to the `monkeypatch` fixture. Suite: **167 passed, 0 failed** (was 3 failed, 164 passed). Branch `fix/b1-state-update-tests`.
- **S1**: removed root `static/` (assets already moved into `src/coworker/dashboard/static/`); `.gitignore` added `.coworker/`, `*.bak`, `docs/work-review/`, `docs/superpowers/`, `.polish-loop-stop`.

## 2026-06-24 — Review & Testing Update

### Fixes
- Fixed broken references in CLAUDE.md to non-existent `templates/team-common/` paths

### Tests
- Added `tests/python/test_cli.py` — 11 CLI tests (version, status, help, project list, config validation, skill references)
- Added `tests/python/test_skill_factory_integration.py` — 11 integration tests (source repo validation, deploy consistency, CLAUDE.md references)
- All 33+ existing tests still pass; 22 new tests added

### Documentation
- Updated README with testing instructions and skill management workflow
