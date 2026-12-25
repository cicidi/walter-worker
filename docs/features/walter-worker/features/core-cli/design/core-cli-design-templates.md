---
feature: core-cli
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Core CLI — Design: templates

This part belongs to the [design](core-cli-design.md). It states what the two instruction-file templates say after walter-worker PRs #39, #47, and #48, and how that text reaches a machine. It adds no requirement: the templates are the input of PRD-B (`init` writes `CLAUDE.local.md`) and PRD-I (`upgrade` merges template updates) in the [PRD](../prd/core-cli-prd.md). The text was read from `src/coworker/templates/` at commit `aee499f`.

## Design

### DSGN-Q — Template text

A template is the text walter-worker ships for an instruction file, a file an AI coding tool reads at the start of every session. There are two that changed.

The global template becomes `~/.claude/CLAUDE.md`. The installer writes it when that file is missing, and `coworker upgrade` merges later changes into an existing file section by section (DSGN-G). Three of its sections changed.

| Section of the global template | What it says at `aee499f` | Changed by |
|---|---|---|
| `## 0. Golden Rule: Think → Ask only when it matters → Act` | The agent thinks before every change. It acts when it is over 80% confident about what is wanted, and states its assumptions in the report. It asks first only below 80% confidence, or when the action is hard to undo or reaches outside the machine. For a change that touches several files and has no specification it proposes a plan first. A discussion or a question is not a work order. It keeps going until the task is done. | PR #39 |
| `## 1. Ask and Confirm Before Coding` and section 11, step 4 | Follow-up questions are asked only while the agent is under 80% clear. The cleaned prompt is shown in one or two lines at the top of the reply, and the agent waits for confirmation only when the Golden Rule says to ask. | PR #39 |
| `## 9. Fix walter-worker Itself` | A fix to walter-worker is committed on a branch and opened as a pull request, and is distributed once it is merged. | PR #47 |

Before PR #39 the Golden Rule section was headed `## 0. Golden Rule: Think → Ask → Act` and told the agent to ask one or two questions before every task and wait for the answer. Because PR #39 changed the heading, and `upgrade` matches sections by heading, an existing file is expected to keep the old section and receive the new one as an added section. This is an inference from the merge rules in DSGN-G and is tracked as QUES-AB in the [file safety part](core-cli-design-file-safety.md#open-questions).

The local template becomes a project's `CLAUDE.local.md`. `init --project` writes it when the file is missing (DSGN-A), and activating a feature creates the file from it when the project has none ([feature system](../../feature-system/design/feature-system-design.md) DSGN-D). Its `State:` line now names `docs/state/todo.md`, the list of unfinished work that the session-start hook reads ([feature system, worktrees part](../../feature-system/design/feature-system-design-worktrees.md)). Before PR #48 it named `docs/state/state-{taskname}.md`, the file the retired Stop hook wrote (ARD-G). An existing `CLAUDE.local.md` is not changed by this; no command rewrites that line.

The cases that check this text are TST-AC and TST-AD in the [test plan part](../test-plan/core-cli-test-plan-templates.md).

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the templates at `aee499f`: DSGN-Q for PRs #39, #47, and #48 |
