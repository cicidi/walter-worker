---
feature: install-and-uninstall
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Install and Uninstall — Implementation Plan, part 03 (the health check)

This is a part of the [implementation plan](install-and-uninstall-impl-plan.md). It records the tasks that built the [PRD part on the health check](../prd/install-and-uninstall-prd-health-check.md). All of them are merged. Identifiers continue from [part 02](install-and-uninstall-impl-plan-02-settings.md), which ends at IMPL-W. Making the check find the plugin's hooks was part of IMPL-G, and the half-hourly schedule was part of IMPL-M.

## Global Constraints

- A check reports only what it looked at, is skipped where it does not apply, and repairs nothing.
- A result never holds the output of pytest or ruff (ARD-AF).
- A pass adds no words to what the model reads (ARD-AE).

## Acceptance Criteria

The tasks are done, and the automated cases of the [test plan part](../test-plan/install-and-uninstall-test-plan-health-check.md) pass. None of the questions QUES-G to QUES-N in the [design](../design/install-and-uninstall-design.md#open-questions) blocks.

## Execution order

IMPL-X came first. IMPL-Y, IMPL-Z and IMPL-AA each change what it built. IMPL-AF and IMPL-AH came later and depend on nothing. IMPL-AI extends IMPL-AH.

## IMPL-X The command, its results and the session-start report

Status: done 2026-12-05 (walter-worker PR #52, commit `8dc4afa`)

`src/coworker/cli_check.py` has the four quick checks, the test run and the two result files. The session-start hook reads the files and reports them (DSGN-N, DSGN-O, DSGN-P).

Depends on: none.

Blocks: IMPL-Y, IMPL-Z, IMPL-AA.

Verify: TST-AJ to TST-AN, TST-AR and TST-AS pass.

## IMPL-Y No false alarm about session data

Status: done 2026-12-14 (walter-worker PR #117, commit `cadf3da`)

The session-data check looks for a finished reply that is missing, and a machine that was off is not told that its check stopped (DSGN-O, DSGN-P).

Depends on: IMPL-X.

Blocks: none.

Verify: TST-AM passes.

## IMPL-Z A machine that slept

Status: done 2026-12-25 (walter-worker PR #143, commit `b4df329`)

Each result carries the machine's time awake, and the hook counts that time before it says that the check stopped (DSGN-G).

Depends on: IMPL-X.

Blocks: none.

Verify: TST-AT passes.

## IMPL-AA The scheduled test run

Status: done 2026-12-25 (walter-worker PR #152, commit `1fa46f3`)

The setting `check.tests_checkout` names the checkout, `ww service install` schedules the run, and `uv` supplies the test tools when the installed Python has none (DSGN-G). PR #159 (commit `948b871`) then kept the `rm` stand-in of a Claude Code session out of the services' `PATH`.

Depends on: IMPL-X, IMPL-M.

Blocks: none.

Verify: TST-AO and TST-AX pass.

## IMPL-AF — The health check tells every failure

QUES-H to QUES-N: each result has its own time, both failures are reported, a skipped check is named, a check that breaks is a failed check, a stopped check reaches the user in every folder, and `CLAUDE_CONFIG_DIR` is followed. The same pull request makes `setup/opencode-cursor.sh` copy opencode's `config.json` before it changes it, and replace it in one step (DSGN-L).

Depends on: nothing. Blocks: nothing.

Files: `src/coworker/cli_check.py`, `src/coworker/analytics/hooks/on-session-start.sh`, `src/coworker/service.py`, `setup/opencode-cursor.sh`

Verify: TST-FN and TST-FO pass.

Status: done 2026-12-26 (PR #197)

## IMPL-AH — The check of the plugin in OpenCode

The plugin leaves a mark, and `ww check` compares it with OpenCode's last use (DSGN-O, PRD-BC).

Depends on: nothing. Blocks: IMPL-AI.

Files: `src/ww/cli_check.py`, `.opencode/coworker-analytics/mark.ts` and `index.ts`

Verify: TST-FQ passes.

Status: done 2026-12-28 (commit `6e647a9a`)

## IMPL-AI — The check of the version in OpenCode

The check compares the clone with `ww`, and the README shows commands that work with both folder names (DSGN-O, DSGN-G, PRD-BD).

Depends on: IMPL-AH. Blocks: nothing.

Files: `src/ww/cli_check.py`, `README.md`

Verify: TST-FR and TST-FS pass.

Status: done 2026-12-28 (commit `100c1276`)

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-25 | First version: a record of shipped work, IMPL-X to IMPL-AA |
| 0.2 | 2026-12-26 | IMPL-AF added |
| 0.3 | 2026-12-26 | IMPL-AF done |
| 0.3.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.3.2 | 2026-12-27 | Execution order names IMPL-AF |
| 0.4.0 | 2026-12-28 | IMPL-AH added (cicidi/walter-worker#285) |
| 0.4.1 | 2026-12-28 | IMPL-AH done |
| 0.5.0 | 2026-12-28 | IMPL-AI added (cicidi/walter-worker#297) |
