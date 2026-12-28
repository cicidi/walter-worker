---
feature: install-and-uninstall
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Install and Uninstall — Implementation Plan, part 02 (settings and switches)

This is a part of the [implementation plan](install-and-uninstall-impl-plan.md). It records the tasks that built the [PRD part on settings and switches](../prd/install-and-uninstall-prd-settings.md), whose behavior is in the [design](../design/install-and-uninstall-design.md). The plan was written on 2026-12-25, after the code was merged in walter-worker PR #144 (merge commit `c33edfc`), so every task is done. Tracker issue cicidi/agent-job-tracker#100.

**Identifiers go on from the entry file,** which ends at IMPL-N. IMPL-O, IMPL-P, IMPL-Q, IMPL-S, IMPL-T and IMPL-U moved to other features on 2026-12-25; the new ids are in the PRD part under [Moved requirements](../prd/install-and-uninstall-prd-settings.md#moved-requirements).

## Global Constraints

- The constraints of the entry file hold here too: nothing is sent off the machine by default, no `CLAUDE.md` is written, and every task runs on Linux and on macOS.
- A hook never imports the `ww` package.

## Acceptance Criteria

Every task below is 已完成, and TST-AC, TST-AG and TST-AH of the [test plan part](../test-plan/install-and-uninstall-test-plan-settings.md) have passed.

## Execution order

IMPL-R needs the settings file (core-cli IMPL-M). IMPL-V and IMPL-W depend on nothing.

## IMPL-R Personal skills follow the profile

**状态：** 已完成 2026-12-25（walter-worker PR #144，提交 `a7fe068`）

`setup/opencode-cursor.sh` links the-super-lab's `personal-skills/` only when `profile` is `personal`. The option `--personal` writes that profile. A machine that already has the links but no profile is recorded as personal once, and a machine on which the user set the profile to `work` loses the links at the next update (DSGN-G).

**依赖：** 无（本计划内）；它读取的设置模块由 core-cli 的实施计划第 02 部分完成
**挡住：** 无
**完成标准：** TST-AC passes.

## IMPL-V The hook says when coworker is not built

**状态：** 已完成 2026-12-25（walter-worker PR #144，提交 `f7d58a5`）

`hooks/session-start.sh` builds `coworker` only when a session starts fresh, which means that it is new and was not resumed, cleared or compacted (DSGN-B). When a session that is not fresh finds no built `coworker`, the hook now tells the user that it is not built and that a new session builds it. The hook and the opencode plugin in `.opencode/coworker-analytics/` call only the `coworker` that walter-worker built, never one found on the `PATH` (DSGN-B).

**依赖：** 无
**挡住：** 无
**完成标准：** TST-AG passes.

## IMPL-W The old uninstall script restores nothing

**状态：** 已完成 2026-12-25（walter-worker PR #144，提交 `db35e56`）

`setup/uninstall.sh` still accepts `--restore-pristine`, warns, and restores nothing. `src/coworker/migrate.py` lists the command files of the old install under `~/.claude/commands/` that no manifest claims (the manifest is the list of files the old installer wrote), for the user to delete by hand (DSGN-H).

**依赖：** 无
**挡住：** 无
**完成标准：** TST-AH passes.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.3 | 2026-12-25 | IMPL-O to IMPL-Q and IMPL-S to IMPL-U moved to other features (parent ARD-C) |
| 0.2 | 2026-12-25 | Acceptance Criteria: TST-AI passed |
| 0.1 | 2026-12-25 | First draft, written after walter-worker PR #144 was merged: IMPL-O to IMPL-W |
| 0.2 | 2026-12-25 | IMPL-Q: `off` no longer stops Haiku |
| 0.3.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.4.0 | 2026-12-27 | Global Constraints: `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
