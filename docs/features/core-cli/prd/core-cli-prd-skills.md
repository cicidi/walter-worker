---
feature: core-cli
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Core CLI — PRD: the shipped skills

This is a part of the [core CLI PRD](core-cli-prd.md). It says what must hold for the skills in this repository and for the records of proposed skills. The behavior, with its gaps, is in the [design part](../design/core-cli-design-skills.md). Identifiers continue from the part [the settings file](core-cli-prd-settings.md), which ends at PRD-Q.

## Overview

A skill is an instruction file, `SKILL.md`, that an AI coding tool loads when a task matches its description ([glossary](../../walter-worker/design/walter-worker-design.md#glossary)). Most skills come from another repository, the-super-lab. Some are in this repository's own folder `skills/`; this part calls them shipped skills. A skill is plain text, so a mistake in it does not fail loudly: a user finds it only when an AI tool follows the text.

What the `ww skill` commands must do is PRD-H and PRD-M of the entry file. This part adds what a skill's file and a proposal's record must hold.

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| One shape for the header of a skill | Every shipped skill meets `skills/SCHEMA.md` |
| A skill never points at nothing | No shipped skill tells the reader to run a command, use a skill or open a path that does not exist |
| A proposed skill can be traced | Its record says what was proposed, by which session, when, and what was decided |

## User Stories

- As a developer who installed walter-worker, I want each shipped skill to name commands that exist, so that following it never ends in "no such command".
- As a maintainer, I want one written schema and one command that writes a file in that shape, so that I do not copy the shape from another skill and get it wrong.
- As a developer who reviews proposed skills, I want to see where each one came from, so that I can trust or reject it.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-R** | The repository ships its own skills, one folder with a `SKILL.md` for each, under `skills/`. A shipped skill works with `ww` commands or maintains walter-worker itself. General development skills live in the-super-lab. |
| **PRD-S** | The `SKILL.md` of a shipped skill starts with frontmatter, the block of `key: value` lines between two `---` lines, that meets `skills/SCHEMA.md`: the five required fields are present, no field outside the schema is present, and each value follows the rule of its field. |
| **PRD-T** | A shipped skill does not send the reader to something that does not exist: each `ww` command in its code blocks is a real one, and it names no path of the-super-lab's old name. Each walter-worker skill that the global `CLAUDE.md` template names is shipped. |
| **PRD-U** | No shipped skill holds a dollar sign followed by a digit, such as `$1`. An AI tool replaces it with the words the user typed after the skill's name, which breaks a shell command that uses it. |
| **PRD-V** | A change to the text of a shipped skill comes with a change to its `version` field. |
| **PRD-W** | `ww skill new` writes a `SKILL.md` whose frontmatter meets the schema. |
| **PRD-X** | Each proposed skill is one record with its name, its description, the session it came from, when it was proposed, and its status. An approved skill keeps a record of where it came from. |
| **PRD-Y** | Each skill in the-super-lab has a `SKILL.md` whose frontmatter has at least a `name` and a `description`. walter-worker's tests check this where a checkout of the-super-lab is present. |
| **PRD-AF** | An approved skill is a file that loads without error, and its text says what the method is. |

## Out of Scope

- How skills reach an AI tool: [install-and-uninstall](../../install-and-uninstall/prd/install-and-uninstall-prd.md).
- Which session proposes a skill, and how many a day: [memory-platform](../../memory-platform/prd/memory-platform-prd.md).
- The pages on which a proposal is approved: [analytics-dashboard](../../ui/features/web-dashboard/prd/web-dashboard-prd.md).
- Which skill must run before another: [feature-system](../../feature-system/prd/feature-system-prd.md).
- How the versions are compared, in CI and in a commit hook: the design page on [developer tools](../../walter-worker/design/walter-worker-design-dev-tooling.md).
- Changing a skill automatically, or going back to an earlier text of one. Neither exists (`src/ww/memory/pending.py`, header).

## Resources Needed

`pytest`, and for PRD-Y a checkout of the-super-lab.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-25 | Written from the code at `07fe388` |
| 0.2 | 2026-12-26 | PRD-AF added: built since 2026-12-12 without a requirement (cicidi/agent-job-tracker#30) |
| 0.3 | 2026-12-26 | The program is called `ww` (walter-worker PRD-X) |
| 0.3.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.3.2 | 2026-12-27 | Out of Scope: versions are compared in CI too, not only in a commit hook |
| 0.4.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
