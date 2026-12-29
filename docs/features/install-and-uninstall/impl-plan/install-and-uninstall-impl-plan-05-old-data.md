---
feature: install-and-uninstall
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Install and Uninstall — Implementation Plan, part 05 (the data of an older install)

This is a part of the [implementation plan](install-and-uninstall-impl-plan.md). It builds [DSGN-W to DSGN-Y](../design/install-and-uninstall-design-old-data.md).

## Global Constraints

- No test reads or writes the real home folder. The old files in the tests are invented.
- An old file is removed only after the backup holds it and the new file is written.
- The value of a field is never printed; the name of the field is enough.

## Acceptance Criteria

- TST-FT to TST-FY of the [test plan part](../test-plan/install-and-uninstall-test-plan-old-data.md) pass.

## IMPL-AJ — `ww migrate` converts the registry and the feature folders

Status: done 2026-12-28 (commit `7cebf648`)

The conversion, the command, the lock of the catalog commands, and the check `old data`.

Depends on: none

Blocks: none

Files: `src/ww/old_layout.py`, `src/ww/cli_migrate.py`, `src/ww/cli_check.py`, `src/ww/config.py`, `src/ww/cli.py`

Verify: TST-FT to TST-FY pass.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1.0 | 2026-12-28 | First version: IMPL-AJ (cicidi/walter-worker#300) |
| 0.1.1 | 2026-12-28 | IMPL-AJ done |
