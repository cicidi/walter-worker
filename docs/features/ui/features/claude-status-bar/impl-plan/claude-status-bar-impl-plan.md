---
feature: claude-status-bar
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Claude Status Bar — Implementation Plan

Builds the [design](../design/claude-status-bar-design.md).

## Global Constraints

- The standard library only; nothing is sent.
- `settings.json` is backed up before each change.

## Acceptance Criteria

- Every case of the [test plan](../test-plan/claude-status-bar-test-plan.md) passes.
- The owner's machine shows walter-worker's bar, and the old setting is in a backup.

## IMPL-A — The bar

Status: done 2026-12-25 (PR #163; it was core-cli IMPL-L)

`draw_status.py`, and `on`, `off` and `draw` of `ww statusline` (DSGN-A).

Depends on: none

Blocks: IMPL-B

Verify: TST-A passes.

## IMPL-B — Switched on by setup

Status: done 2026-12-26 (e4fa723e)

The step of `ww setup` that looks at `statusLine` (DSGN-B). It is built with install-and-uninstall IMPL-AB, in the same file, and calls the function behind `ww statusline on`.

Depends on: IMPL-A

Blocks: IMPL-C

Verify: TST-C passes.

## IMPL-C — The owner's machine changes over

Status: done 2026-12-26 (the setting was changed over on the owner's machine; the old script stays)

Run `ww setup` on the owner's machine and take walter-worker's bar in place of the script. The script stays where it is.

Depends on: IMPL-B

Blocks: none

Verify: TST-B and TST-D pass.


## IMPL-D — Agent Lead

Status: done 2026-12-28 (792dd534)

`leads` in `roster.py`, the item in `draw_status.py`, the mark that `on-pre-tool.sh` and `on-user-prompt.sh` leave, and the Live page (DSGN-A).

Depends on: none

Blocks: none

Verify: TST-E passes.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | IMPL-C done |
| 0.3.0 | 2026-12-28 | IMPL-D added and done |
