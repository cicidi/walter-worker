---
feature: install-and-uninstall
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Install and Uninstall — PRD: the data of an older install

This is a part of the [install and uninstall PRD](install-and-uninstall-prd.md). It holds the requirements for `ww migrate`, which brings the projects and features of an older install into today's form. The behavior is in the [design part](../design/install-and-uninstall-design-old-data.md).

## Overview

walter-worker keeps its list of projects (the catalog) in `~/.ww/project.yaml` and each feature in `~/.ww/features/<name>.yaml`. On a machine with an older install, the projects stand in `project-registry.yaml`, and each feature has a folder `features/<name>/` with `feature.yaml`, `context.md` and `sources.json`. Today's program reads neither, so `ww project list` and `ww feature list` are empty there, although the data is on the disk ([cicidi/walter-worker#300](https://github.com/cicidi/walter-worker/issues/300)).

A person typed this data. The requirements therefore say more about what must not get lost than about the conversion itself.

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| No work by hand after the update | After `ww migrate`, `ww project list` and `ww feature list` show every entry that could be read |
| Nothing is lost in silence | Whatever does not reach the new files is named in the output and is in the backup or in its old place |

## User Stories

- As a user of the older install, I run one command and see my projects and features again.
- As a careful user, I first see what the command would do, and I can go back afterwards.

## Functional Requirements

| ID | Requirement |
|---|---|
| PRD-BE | `ww check` names each of the two old layouts it finds and the command that converts them. On a machine without them it says nothing about them. |
| PRD-BF | `ww migrate` converts every project of the registry and every feature folder. An entry that cannot be converted stays where it is and is named with the reason, and the others are converted all the same. What today's files already say is never overwritten. |
| PRD-BG | `context.md` and `sources.json` of a converted feature are among its reference documents. A path in the old files that leads nowhere is carried over and named. |
| PRD-BH | The old files are in a backup before anything is changed, and `ww restore` puts them back. A second run changes nothing, an interrupted run is finished by the next one, and `--dry-run` writes nothing. |

## Out of Scope

- Layouts older than these two, such as `initiatives/`, which `scripts/migrate_features.py` moves.
- Reading what is in `context.md` and `sources.json`.
- Running the conversion without being asked.

## Resources Needed

- **Limits:** no sample of the old files is at hand, and the repository's history does not hold the program that wrote them (QUES-P in the [open questions](../design/install-and-uninstall-design.md#open-questions)).
- **Preferences:** built like the migrations that exist: a backup, safe to run twice, `--dry-run` (issue #300).
- **Time:** not given; the issue names no deadline.
- **Resources:** not apply.
- **Tools:** `pytest`.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1.0 | 2026-12-28 | First version: PRD-BE to PRD-BH (cicidi/walter-worker#300) |
