---
feature: core-cli
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Core CLI — Implementation Plan, part 02 (the settings file)

This is a part of the [implementation plan](core-cli-impl-plan.md). It records the tasks that built the [PRD part on the settings file](../prd/core-cli-prd-settings.md). They were merged in walter-worker PR #144 (merge commit `c33edfc`) and were IMPL-O and IMPL-P of install-and-uninstall until 2026-12-25. Identifiers continue from the entry file, which ends at IMPL-L.

## Global Constraints

- A hook never imports the `ww` package. It reads the settings file with Python's standard library, and any error lets the tool call through.
- A setting that the settings file does not name behaves as it did before this part. No task removes an older place of a setting.
- A project's own settings file is read only in a project of the catalog, the list of projects that `ww project` keeps. It can never switch a model on, name a model's address or key, name another memory server, or change a path of the machine. It may name the project's own tracker, which must still be private.
- No test reads the real `~/.ww/walter-worker.json`. pytest points `WW_CONFIG` at a file that does not exist unless a test says otherwise (`tests/conftest.py`); the tests of the file itself and the bats tests use a temporary home folder.

## Acceptance Criteria

Both tasks are done, and every case of the [test plan part](../test-plan/core-cli-test-plan-settings.md) has passed. QUES-Y in the design, about two settings that nothing read, is answered.

## Execution order

IMPL-M came first, because every reader of a setting needs what it defines. The tasks that read a setting are in the plans of the features they belong to, and each of them waited for IMPL-M: one in memory-platform, three in feature-system and one in install-and-uninstall.

## IMPL-M The settings module and the config commands

**状态：** 已完成 2026-12-25（walter-worker PR #144，提交 `3d80853` 和 `a7fe068`）

`src/coworker/settings.py` declares every setting with its default, its environment variable, its older place, and whether only the user's file may set it. It finds the value of a setting in the order of DSGN-K and says where the value came from. A secret is kept as a reference to an environment variable or a command. `src/coworker/cli_config.py` adds `ww config show`, `ww config get` and `ww config set`; `set` writes one setting into the user's file, keeps the rest, and leaves a file it cannot read as it is (DSGN-K).

**依赖：** 无
**挡住：** IMPL-N
**完成标准：** TST-W, TST-X and TST-Y pass.

## IMPL-N The readers ask the settings module

**状态：** 已完成 2026-12-25（walter-worker PR #144，提交 `3d80853`；后续修正提交 `aa83cd1`）

The parts of walter-worker that read a setting ask the settings module: the tracker, the database path, the dashboard's name, password and website folder, the memory store and its telemetry switch, the file of skill switches (`~/.coworker/flags.json`), the standing-rules file (`~/.coworker/rules.yaml`, the user's rules that are written into `CLAUDE.local.md`), the notes of a feature, and the notification hook. `ww memory feature-notes` asks `memory.feature_notes` before the older file named `off`, as the session-start hook does; until commit `aa83cd1` the file won. The tracker keeps its own order, in which a project's places come before the machine's (DSGN-K, and DSGN-E of install-and-uninstall). `tracker.url` and `tracker.auth`, which nothing read, are no longer settings since IMPL-S (QUES-Y in the design).

**依赖：** IMPL-M
**挡住：** 无
**完成标准：** TST-W and TST-Z pass, and the tests that existed before still pass with no settings file.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-25 | Moved from install-and-uninstall, where these were IMPL-O and IMPL-P (parent ARD-C) |
| 0.1.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.1.2 | 2026-12-27 | Acceptance Criteria, IMPL-N: `tracker.url` and `tracker.auth` are no longer settings (QUES-Y) |
| 0.2.0 | 2026-12-27 | Global Constraints: `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
