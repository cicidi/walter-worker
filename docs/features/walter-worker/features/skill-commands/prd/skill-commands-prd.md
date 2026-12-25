---
feature: skill-commands
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Skill Commands — PRD

## Overview

A skill is an instruction file, `SKILL.md`, that an AI coding tool loads when a task matches its description (see the [parent glossary](../../../design/walter-worker-design.md#glossary)). Skills reach a developer's machine from two places. Most come from a separate repository, the-super-lab. Nine come from this repository's own `skills/` folder; the installer's specification calls them bundle skills, and this document uses the same name.

This feature covers four things that had no specification: which bundle skills ship and what each is for, the rules their frontmatter must meet (frontmatter is the block of `key: value` lines between two `---` lines at the top of the file), the checks that keep a skill's text honest, and the shape of the records behind `coworker skill`. It implements part of PRD-B of the [parent PRD](../../../prd/walter-worker-prd.md).

Three neighbours already own facts about skills, and this feature links to them instead of repeating them. What the five `coworker skill` commands do is in the [core CLI design](../../core-cli/design/core-cli-design.md), clause DSGN-F. How skills are copied into each AI tool is in the [setup and deploy design](../../setup-deploy/design/setup-deploy-design.md), clause DSGN-C. How a session proposes a skill, and the limit of three proposals per day, is in the [memory platform design](../../../../memory-platform/design/memory-platform-design.md), clause DSGN-F.

This document states what the feature must do. The [design](../design/skill-commands-design.md) states how it behaves today, including where the code or the skills do not meet a requirement. Facts were checked against the code at commit `aee499f`.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| A reader can tell what ships | Every folder under `skills/` is listed in the design with its purpose, and the list matches the repository |
| One frontmatter shape | Every bundle skill passes the frontmatter test, and no bundle skill carries a key the schema does not name |
| A skill never points at nothing | No bundle skill tells the reader to run a `coworker` command, invoke a skill, or open a path that does not exist |
| A proposed skill can be audited | For any file in the review queue, a reader can say what was proposed, by which session, when, and what happened to it |

## User Stories

As a developer who installed walter-worker, I want each shipped skill to describe commands that really exist, so that following a skill never ends in "no such command".

As a maintainer adding a bundle skill, I want one written schema and one command that scaffolds a conforming file, so that I do not copy the shape from another skill and get it wrong.

As a maintainer editing a bundle skill, I want its version to change with its text, so that a user can tell whether the copy on their machine is current.

As a developer reviewing skills that the memory loop proposed, I want each proposal's record to say where it came from and what was decided, so that I can trust or reject it.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-A** | The repository ships its own skills as bundle skills: one folder per skill under `skills/`, each holding a `SKILL.md`. A bundle skill either wraps `coworker` commands or maintains the walter-worker installation itself. General development skills are not bundle skills; they live in the-super-lab. |
| **PRD-B** | Every bundle skill's `SKILL.md` starts with frontmatter that meets `skills/SCHEMA.md`: the five required fields are present and well formed, only the three optional fields appear besides them, and each value follows the schema's rule for it. |
| **PRD-C** | A bundle skill does not send the reader to something that does not exist. Every `coworker` command it shows in a code block is a real command, every walter-worker skill the global `CLAUDE.md` template names is shipped, and no skill names a path of the skill repository's old name. |
| **PRD-D** | No bundle skill contains a dollar sign followed by a digit, such as `$1`. An AI tool replaces that text with the words the user typed after the skill's name, which breaks a shell snippet that uses it. |
| **PRD-E** | A change to a bundle skill's text comes with a change to its `version` field. |
| **PRD-F** | `coworker skill new` writes a `SKILL.md` whose frontmatter meets the schema, and never overwrites an existing one. |
| **PRD-G** | Each proposed skill waiting for review is one record that shows its name, its description, the session it came from, when it was proposed, and its current status. A promoted skill keeps a record of where it came from. |
| **PRD-H** | Each skill folder in the-super-lab that the installer deploys has a `SKILL.md` whose frontmatter has at least a `name` and a `description`. This is checked on a machine that has a the-super-lab checkout. |

## Out of Scope

What `skill list`, `new`, `pending`, `approve`, and `reject` print and when they fail: the [core CLI](../../core-cli/prd/core-cli-prd.md), requirement PRD-H there. Copying skills into Claude Code, Cursor, and OpenCode: [setup and deploy](../../setup-deploy/prd/setup-deploy-prd.md). Proposing a skill from a session and the daily limit: the [memory platform](../../../../memory-platform/prd/memory-platform-prd.md). The dashboard's approve and reject actions: the [analytics dashboard](../../analytics-dashboard/design/analytics-dashboard-design.md). Writing or reviewing the skills in the-super-lab. The mechanics of the commit hook that checks versions: [dev-tooling](../../dev-tooling/design/dev-tooling-design.md).

A `global/skills/` folder is not part of this feature because it does not exist at `aee499f`: commit `28c0f1d` removed the `global/` folder on 2026-06-23 and `.gitignore` now lists it.

## Resources Needed

Python 3.11 or later (`pyproject.toml` at `aee499f`) with PyYAML and Click. pytest for the checks under `tests/python/`. A the-super-lab checkout is optional; without one, the checks for PRD-H are skipped.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the code at `aee499f` (ARD-G) |
