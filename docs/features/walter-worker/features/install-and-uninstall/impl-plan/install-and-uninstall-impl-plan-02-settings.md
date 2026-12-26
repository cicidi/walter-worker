---
feature: install-and-uninstall
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Install and Uninstall — Implementation Plan, part 02 (settings and switches)

This is a part of the [implementation plan](install-and-uninstall-impl-plan.md). It records the tasks that built the [PRD part on settings and switches](../prd/install-and-uninstall-prd-settings.md), whose behavior is in DSGN-M of the [design](../design/install-and-uninstall-design.md). The plan was written on 2026-12-25, after the code was merged in walter-worker PR #144 (merge commit `c33edfc`), so every task is done. Tracker issue cicidi/agent-job-tracker#100.

**Identifiers go on from the entry file,** which ends at IMPL-N.

## Global Constraints

- The constraints of the entry file hold here too: nothing is sent off the machine by default, no `CLAUDE.md` is written, and every task runs on Linux and on macOS.
- A hook never imports the `coworker` package. It reads the settings file with Python's standard library, and any error lets the tool call through.
- A setting that the settings file does not name behaves as it did before this part. No task removes an older place of a setting.
- A project's own settings file is read only in a project of the catalog, the list of projects that `coworker project` keeps. It can never switch a model on, name a model's address or key, name another memory server, or change a path of the machine. It may name the project's own tracker, which must still be private.
- No test reads the real `~/.coworker/walter-worker.json`. pytest points `COWORKER_CONFIG` at a file that does not exist unless a test says otherwise (`tests/conftest.py`); the tests of the file itself and the bats tests use a temporary home folder.

## Acceptance Criteria

Every task below is 已完成, and every automated case of the [test plan part](../test-plan/install-and-uninstall-test-plan-settings.md), TST-W to TST-AH, has passed. The by-hand case TST-AI passed on 2026-12-25 with the installed build. Two open questions of the design do not block: QUES-E, about the settings that are accepted and not yet read, and QUES-F, about the two commands the model switch does not reach.

## Execution order

IMPL-O came first, because the other settings tasks read what it defines. IMPL-P to IMPL-U each depend only on IMPL-O and could proceed in parallel. IMPL-V and IMPL-W touch the install scripts and hooks only, depend on nothing, and could proceed at any time.

## IMPL-O The settings module and the config commands

**状态：** 已完成 2026-12-25（walter-worker PR #144，提交 `3d80853` 和 `a7fe068`）

`src/coworker/settings.py` declares every setting with its default, its environment variable, its older place, and whether only the user's file may set it. It finds the value of a setting in the order of DSGN-M and says where the value came from. A secret is kept as a reference to an environment variable or a command. `src/coworker/cli_config.py` adds `coworker config show`, `coworker config get` and `coworker config set`; `set` writes one setting into the user's file, keeps the rest, and leaves a file it cannot read as it is (DSGN-M).

**依赖：** 无
**挡住：** IMPL-P, IMPL-Q, IMPL-R, IMPL-S, IMPL-T, IMPL-U
**完成标准：** TST-W, TST-X and TST-Y pass.

## IMPL-P The readers ask the settings module

**状态：** 已完成 2026-12-25（walter-worker PR #144，提交 `3d80853`；后续修正提交 `aa83cd1`）

The parts of walter-worker that read a setting ask the settings module: the tracker, the database path, the dashboard's name, password and website folder, the memory store and its telemetry switch, the file of skill switches (`~/.coworker/flags.json`), the standing-rules file (`~/.coworker/rules.yaml`, the user's rules that are written into `CLAUDE.local.md`), the notes of a feature, and the notification hook. `coworker memory feature-notes` asks `memory.feature_notes` before the older file named `off`, as the session-start hook does; until commit `aa83cd1` the file won. The tracker keeps its own order, in which a project's places come before the machine's (DSGN-E, DSGN-M). Two settings are accepted and shown, and nothing reads them yet: `tracker.url` and `tracker.auth` (QUES-E in the design).

**依赖：** IMPL-O
**挡住：** 无
**完成标准：** TST-W and TST-Z pass, and the tests that existed before still pass with no settings file.

## IMPL-Q The model switch and the redaction

**状态：** 已完成 2026-12-25（walter-worker PR #144，提交 `64f4ae8`、`3d80853` 和 `15ae1cd`；后续修正提交 `aa83cd1` 和 `772b102`）

`LLMClient.chat` in `src/coworker/memory/llm.py` is the model client: the one place that the memory, summary, handoff and knowledge code ask a model through. Two commands do not use it, so the redaction does not reach them: the auto-worker and `coworker memory validate` start a whole Claude Code agent with `claude -p` (QUES-F in the design). It now passes every message, except the system message that holds the caller's own instructions, through `coworker.redact`, which takes out known forms of keys and passwords, before any model is asked, and it leaves the caller's own list unchanged. With `llm.provider` set to `off` it asks Haiku and never the cloud model of `llm.fallback`. Between PR #144 and commit `772b102` it did not ask Haiku either, which was not what the owner meant. `llm.fallback`, `llm.base_url` and `llm.auth` name the cloud model that may stand in, and are asked before the `cloud_llm` option. `scripts/polish-loop-driver.sh`, a helper script that sends a repository to a cloud model through opencode, asks the settings file before the option too (DSGN-M, DSGN-D).

**依赖：** IMPL-O
**挡住：** 无
**完成标准：** TST-AA and TST-AB pass, and TST-E to TST-H of the entry file still pass.

## IMPL-R Personal skills follow the profile

**状态：** 已完成 2026-12-25（walter-worker PR #144，提交 `a7fe068`）

`setup/opencode-cursor.sh` links the-super-lab's `personal-skills/` only when `profile` is `personal`. The option `--personal` writes that profile. A machine that already has the links and no profile is recorded as personal once, and a machine on which the user set the profile to `work` loses the links at the next update (DSGN-M, DSGN-G).

**依赖：** IMPL-O
**挡住：** 无
**完成标准：** TST-AC passes.

## IMPL-S Switches of the edit gate

**状态：** 已完成 2026-12-25（walter-worker PR #144，提交 `9814763`；后续修正提交 `aa83cd1`）

`src/coworker/analytics/hooks/feature_gate.py` reads `hooks.feature_gate`, `hooks.feature_gate_skip` and `hooks.sdd_scope` from the settings file. A catalog project's own file is asked before the user's, so a project can switch the gate off for itself, or keep it on a machine that has it off. A file outside the catalog is not asked. The folders of the skip list need no feature whenever the gate is on, also when a settings file says `hooks.feature_gate: true`; until commit `aa83cd1` such a line made the gate pass over the list (DSGN-M, DSGN-L).

**依赖：** IMPL-O
**挡住：** 无
**完成标准：** TST-AD passes.

## IMPL-T Skill order rules

**状态：** 已完成 2026-12-25（walter-worker PR #144，提交 `1f98d60`）

`src/coworker/analytics/hooks/skill_gate.py` reads the skill-order file, the file that `skills.rules_file` names. For a skill, the file lists the skills that must have run earlier in the same session. The gate refuses the call until they have, and the refusal names the missing skills. A skill has run when it was called and not refused, or when the user typed it. Only a call that the model makes is checked; a skill the user types always runs. With no skill-order file, or one that cannot be read, nothing is refused (DSGN-M).

**依赖：** IMPL-O
**挡住：** 无
**完成标准：** TST-AF passes.

## IMPL-U Skills kept on in every session

**状态：** 已完成 2026-12-25（walter-worker PR #144，提交 `be93d4c` 和 `cc289af`）

`src/coworker/analytics/hooks/on-session-start.sh` reads `skills.auto_apply` and tells the model, at every session start, to load each skill of the list. In a catalog project that has a list of its own, that list is used in place of the user's; the two are not joined. Outside the catalog the user's list is the only thing the model is told. The hook also reads `memory.feature_notes` from the settings file, a catalog project's own file first (DSGN-M, DSGN-L).

**依赖：** IMPL-O
**挡住：** 无
**完成标准：** TST-AE passes.

## IMPL-V The hook says when coworker is not built

**状态：** 已完成 2026-12-25（walter-worker PR #144，提交 `f7d58a5`）

`hooks/session-start.sh` builds `coworker` only when a session starts fresh, which means new, and not resumed, cleared or compacted (DSGN-B). When a session that is not fresh finds no built `coworker`, the hook now tells the user that it is not built and that a new session builds it. The hook and the opencode plugin in `.opencode/coworker-analytics/` call only the `coworker` that walter-worker built, never one found on the `PATH` (DSGN-B).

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
| 0.2 | 2026-12-25 | Acceptance Criteria: TST-AI passed |
| 0.1 | 2026-12-25 | First draft, written after walter-worker PR #144 was merged: IMPL-O to IMPL-W |
| 0.2 | 2026-12-25 | IMPL-Q: `off` no longer stops Haiku |
