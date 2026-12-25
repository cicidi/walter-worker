---
feature: standing-rules
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Standing Rules — Decision History

Decisions about the rules file, the rules block, and the switch. Newest first. Each decision has an entry in the Evidence Appendix with its reason and the options it rejected. Only decisions already in effect in the code at commit `aee499f` are recorded; where the pull requests name no rejected option, the entry says UNKNOWN.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-F | 2026-12-12 | This specification is written after the code, from commit `aee499f`. It states what the code does today, and each gap against a requirement is an Open Question in the design for the owner to decide. |
| ARD-E | 2026-12-05 | Every automated test gets its own rules file and its own project catalog, so no test reads the developer's rules or writes into the developer's project folders. |
| ARD-D | 2026-12-05 | A switch is written at once into `CLAUDE.local.md` of every catalog project checkout and each of its git worktrees that has an active feature or a rules block. A folder with neither is left alone. The worktrees are read from `git worktree list`. |
| ARD-C | 2026-12-05 | The switch is a dashboard request that needs the dashboard header, like every other request that changes something. The dashboard gets a Rules page with one switch per rule, grouped by category. |
| ARD-B | 2026-12-05 | Starting or activating a feature writes the enabled rules into the folder's `CLAUDE.local.md` between `COWORKER:RULES` markers. Activating again replaces the block, and with no rule enabled the block is removed. |
| ARD-A | 2026-12-05 | Standing rules are a short list the user picks by hand and keeps in `~/.coworker/rules.yaml`, with one on-off flag per rule. |

## Evidence Appendix

### ARD-F

Two areas merged after the 2026-11-24 backfill had no specification. The parent decision history's ARD-B sets the rule for a specification written after the code: state what the code does, keep the requirements, and record every gap as an Open Question instead of choosing the specification's side or the code's side. The fact pass for this feature found six gaps (QUES-A to QUES-F in the [design](../design/standing-rules-design.md#open-questions)). Rejected: describing the intended behavior as if it had shipped, which the parent ARD-B rejects. Evidence: the [parent decision history](../../../decision-history/walter-worker-decision-history.md) (its ARD-B); the design's Open Questions, each citing the code at `aee499f`.

### ARD-E

Activating a feature writes the enabled rules, so without an isolated rules file every activation test would read the developer's own file and assert against whatever was switched on. After ARD-D, a switch rewrites `CLAUDE.local.md` in every catalog project, so without an isolated catalog a test that flips a switch would write its test rules into real project folders. Rejected: UNKNOWN; the pull requests name no alternative. Evidence: walter-worker PR #35 (`d44cac8`, the rules-file fixture) and PR #42 (`2784a67`, the catalog fixture); `tests/python/conftest.py:228-247` at `aee499f`.

### ARD-D

After PR #35, a switch changed only the rules file, and a folder got the change the next time its feature was activated. PR #42 made the switch rewrite the block in every folder that already takes the rules and return the files it wrote, so the page can show how many folders were written. The pull request says the worktrees come from `git worktree list` "so it does not depend on where worktrees are kept". Rejected: leaving the change to the next activation, which is what PR #35 shipped. Why a folder with only a rules block, and no active feature, also counts is UNKNOWN; the pull request states the rule without a reason (design QUES-E). Evidence: walter-worker PR #42 (`2784a67`); `src/coworker/adapters/claude.py:430-459` at `aee499f`.

### ARD-C

The switch changes a file, so it follows the rule the dashboard already had for requests that change something: the header `X-Coworker-Dashboard: 1` is required, which a page on another website cannot send. The Rules page lists the rules by category with one switch each. Rejected: UNKNOWN; the pull request names no alternative, and no command-line switch was added (design QUES-F). Evidence: walter-worker PR #35 (`d44cac8`), which says the request "needs the dashboard header like every other state-changing route"; `src/coworker/dashboard/app.py:686-696` at `aee499f`.

### ARD-B

The owner wanted the rules written into `CLAUDE.local.md` with the feature, so that a session in that folder reads them at its start. Markers around the block let a second activation replace it and let an activation with no rule enabled remove it, so no stale rule stays behind. Rejected: UNKNOWN; the pull request names no other place for the rules. Evidence: walter-worker PR #35 (`d44cac8`); `src/coworker/adapters/claude.py:409-427` at `aee499f`.

### ARD-A

The memory store held about 2,600 lessons that no session read. The owner wanted a short, hand-picked list of rules instead, switched on and off one by one. The comment that every save writes at the top of the rules file states the bar for the list: a rule belongs there only when it is a real habit, a firm requirement, or a safety measure. Rejected: relying on the stored lessons to reach sessions, which had not worked. Evidence: walter-worker PR #35 (`d44cac8`), section "Why"; `src/coworker/rules.py:19-25` at `aee499f`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with ARD-A to ARD-F |
