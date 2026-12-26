---
feature: walter-worker
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# walter-worker — Test Plan

This parent test plan says how to run every area's tests and maps the parent requirements to the sub-feature test plans that verify them. The older test plan is kept as a part until it is folded in: [ai-coworker test plan](ai-coworker-test-plan.md).

## Test Cases

| ID | Covers | Case | Where |
|---|---|---|---|
| **TST-A** | PRD-A | Install, update, and uninstall behave as specified | [install-and-uninstall test plan](../features/install-and-uninstall/test-plan/install-and-uninstall-test-plan.md) |
| **TST-B** | PRD-B | Configuration commands and sync behave as specified | [core-cli test plan](../features/core-cli/test-plan/core-cli-test-plan.md) |
| **TST-C** | PRD-C | Feature commands and activation behave as specified | [feature-system test plan](../features/feature-system/test-plan/feature-system-test-plan.md) |
| **TST-D** | PRD-D | Session capture, import, and the dashboard behave as specified | [analytics-listener test plan](../features/analytics-listener/test-plan/analytics-listener-test-plan.md), [analytics-dashboard test plan](../features/analytics-dashboard/test-plan/analytics-dashboard-test-plan.md) |
| **TST-E** | PRD-E | Memory capture, merge, curation, and snapshots behave as specified | [memory-platform test plan](../features/memory-platform/test-plan/memory-platform-test-plan.md) |
| **TST-F** | PRD-F | The review loop and `find-issues` behave as specified | [autoworker test plan](../features/autoworker/test-plan/autoworker-test-plan.md) |
| **TST-G** | PRD-G | No hook stops a session through its own failure | The hook cases in the analytics-listener and memory-platform test plans |
| **TST-H** | PRD-H | No session content leaves the machine except where documented | No automated test; checked by review of each design's privacy section |
| **TST-I** | PRD-I | The tech lead, the teams and the list of sessions behave as specified | [walter-worker-swarm test plan](../features/walter-worker-swarm/test-plan/walter-worker-swarm-test-plan.md) |

TST-J to TST-U, about the repository's own checks, tests and scripts, are in the part [developer tooling](walter-worker-test-plan-dev-tooling.md).

## Test Execution Order

Run `bats tests/setup/` first, because the installer sets up the files the other areas use. Then `python3 -m pytest tests/`, which covers every Python area. The order inside pytest does not matter.

## Expected Pass Threshold

Every bats and pytest case must pass; the threshold is 100%. A sub-feature requirement without a test is listed in that sub-feature's test plan as not verified.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-A | TST-A |
| PRD-B | TST-B |
| PRD-C | TST-C |
| PRD-D | TST-D |
| PRD-E | TST-E |
| PRD-F | TST-F |
| PRD-G | TST-G |
| PRD-H | TST-H |
| PRD-I | TST-I |
| PRD-J to PRD-P | TST-J to TST-U, in the [part](walter-worker-test-plan-dev-tooling.md#traceability) |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-24 | Written as the parent entry linking every sub-feature test plan; the legacy test plan linked as a part |
| 0.2 | 2026-12-25 | TST-A names install-and-uninstall; TST-I added for walter-worker-swarm (ARD-C) |
| 0.3 | 2026-12-25 | Part added: developer tooling, TST-J to TST-U; the known failure removed, because commit `f6f760f` made the test accept that folder |
