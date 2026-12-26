---
feature: analytics-dashboard
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-16
---

# Analytics Dashboard — Implementation Plan, part 05 (live answers)

This is a part of the [implementation plan](analytics-dashboard-impl-plan.md). It builds the [design part on live answers](../design/analytics-dashboard-design-live-answers.md). Tracker ticket cicidi/agent-job-tracker#76.

**Identifiers go on from part 04,** which ends at IMPL-DK.

## Global Constraints

Nothing is typed into a pane except by the answer route of DSGN-DH, and only after the checks of DSGN-DI. Text sent is never written to a log or a file. Tests never press keys in a real Claude session: they use a pane of their own in a throwaway tmux server, or a stand-in for tmux.

## Acceptance Criteria

Every case of the [test plan part](../test-plan/analytics-dashboard-test-plan-live-answers.md) passes, and on port 8099 a throwaway session in tmux is answered from its card in each of the four ways.

## Execution order

The read side goes first: IMPL-DL reads what a session waits on and IMPL-DM finds text questions and their answers. IMPL-DN sends answers, and IMPL-DO draws them on the card.

## IMPL-DL — Read the dialog from the pane

**状态：** 已完成 2026-12-16（PR #130）

The live states keep each pane's tmux id beside its place, as PR #80 did. For a waiting session in tmux the server reads the pane's screen and finds the dialog at its foot (DSGN-DF): a choice dialog of one or more questions, or a permission prompt with its tool and purpose line and not its command. Each question gets the mark of DSGN-DF. The live states carry it as `ask`, with `can_send` true only for a request from this machine (DSGN-DI). Changed later: ARD-DM has the command read and shown on this machine; IMPL-S of walter-worker-swarm builds that.

**依赖：** 无

**挡住：** IMPL-DN, IMPL-DO

**完成标准：** TST-EW and TST-EX pass.

## IMPL-DM — Text questions and their answers

**状态：** 已完成 2026-12-16（PR #130）

The question finder also takes a reply that asks the owner to pick (DSGN-DJ). The answers and the recommended one are read from the reply (DSGN-DF) and given in `ask` like those of a dialog.

**依赖：** 无

**挡住：** IMPL-DO

**完成标准：** TST-EY and TST-EZ pass.

## IMPL-DN — Send the answer

**状态：** 已完成 2026-12-16（PR #130）

`POST /api/v2/sessions/{id}/answer` does the steps of DSGN-DH after the checks of DSGN-DI, and logs only the kind of answer and the session. The test of the page's source that found no call that changes anything (TST-CH) is changed to allow this one call.

**依赖：** IMPL-DL

**挡住：** IMPL-DO

**完成标准：** TST-FA and TST-FB pass.

## IMPL-DO — The answer box on the card

**状态：** 已完成 2026-12-16（PR #130）

The card draws the box of DSGN-DG, open also on a folded card, sends a click or the line of text, and shows "sent" or why it was refused.

**依赖：** IMPL-DL, IMPL-DM, IMPL-DN

**挡住：** IMPL-DP

**完成标准：** TST-FC and TST-FD pass, TST-FE passes by hand on port 8099, and the change is deployed there.

## IMPL-DP — The suggested prompt and the figures

**状态：** 已完成 2026-12-16（PR #131）

The live states read the pane of an idle or ready session too, and give `ask` of kind `prompt` with its `suggestion` (DSGN-DK); the card shows the suggestion and fills the box with it. The state's badge shows the figures of DSGN-DL.

**依赖：** IMPL-DO

**挡住：** IMPL-DR

**完成标准：** TST-FF, TST-FG and TST-FH pass, and the change is deployed on port 8099.

## IMPL-DQ — The wave of a skill's use

**状态：** 已完成 2026-12-16（PR #132）

The skills of `/api/v2/tools` carry `trend`, the uses in each 7 days of the last 13 weeks, and the skills table draws it after Last used (DSGN-CO, ARD-DG).

**依赖：** 无

**挡住：** 无

**完成标准：** TST-FI passes, and the change is deployed on port 8099.

## IMPL-DR — Working's figure

**状态：** 已完成 2026-12-16（PR #136）

Working shows 🧑‍💻 in place of its dot, rocking as if typing (DSGN-DL, ARD-DH).

**依赖：** IMPL-DP

**挡住：** 无

**完成标准：** TST-FH passes, and the change is deployed on port 8099.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-16 | Created with IMPL-DL to IMPL-DO |
| 0.2 | 2026-12-16 | Added IMPL-DP |
| 0.3 | 2026-12-16 | Added IMPL-DQ |
| 0.4 | 2026-12-16 | IMPL-DQ done (PR #132) |
| 0.5 | 2026-12-16 | Added IMPL-DR |
| 0.6 | 2026-12-16 | IMPL-DR done (PR #136) |
| 0.7 | 2026-12-25 | IMPL-DL notes ARD-DM |
