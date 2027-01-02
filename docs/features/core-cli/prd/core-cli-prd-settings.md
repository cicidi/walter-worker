---
feature: core-cli
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Core CLI — PRD: the settings file

This is a part of the [core CLI PRD](core-cli-prd.md). It holds what the owner asked for on 2026-12-23 about settings: one place for all of them, and one command that shows them. The behavior is in the [design part](../design/core-cli-design-settings.md).

Identifiers continue from the entry file, which ends at PRD-N. The three requirements were PRD-Q to PRD-S of [install-and-uninstall](../../install-and-uninstall/prd/install-and-uninstall-prd-settings.md#moved-requirements) until 2026-12-25; the reason for the file is still that feature's ARD-X.

## Overview

The settings were spread over several places. A setting could be an environment variable, a plugin option, a line in `~/.ww/coworker.yaml`, or an empty file whose presence meant "off". Nobody could see in one place what a machine was set to, or why. walter-worker is meant to run the same on a personal and a company computer, so a user has to be able to see what a machine is set to.

The settings file does not replace `~/.ww/coworker.yaml`, which holds the configuration that `sync` writes into each AI tool ([design](../design/core-cli-design.md) DSGN-B). The settings file says how walter-worker itself behaves.

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| One place for every setting | `ww config show` lists every setting, its value and where the value came from |

## User Stories

- As the owner, I open one file to see and change how walter-worker behaves on this machine, and one command tells me which value is in effect and where it comes from.
- As the owner, I keep a project's own settings in that project, so that every checkout of it behaves the same.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-O** | Every setting of walter-worker can be written in one file on the machine, `~/.ww/walter-worker.json`. A project of the catalog, the list of projects that `ww project` keeps, may set some of them for itself in a file of its own. A setting that the file does not name keeps its default or the value set in its older place. |
| **PRD-P** | `ww config show` lists every setting, the value in effect, and where that value came from. If a value in a file is not used, the command names it and gives the reason. |
| **PRD-Q** | A secret is never written as text in a settings file, except the key of the stand-in in the user's own file ([ARD-AC](../decision-history/core-cli-decision-history-02-settings-page.md#ard-ac)). The file names an environment variable or a command that gives the secret, and no command prints the secret. |

Four settings can send data to another machine: `llm.fallback` (a cloud model), `llm.base_url` (the address of that model), `memory.qdrant_url` (a server for the memory store) and `memory.telemetry` (usage figures of the memory library to its maker, off by default). Only the user's own file may set them, never a project's.

What a setting does is a requirement of the feature that reads it: the model switch is in [memory-platform](../../memory-platform/prd/memory-platform-prd.md), the edit gate and the skill settings are in [feature-system](../../feature-system/prd/feature-system-prd.md), and the profile is in [install-and-uninstall](../../install-and-uninstall/prd/install-and-uninstall-prd-settings.md).

## Out of Scope

- A settings page in the dashboard. It is asked for since 2026-12-28 and has a [part of its own](core-cli-prd-settings-page.md) (ARD-Q). Until it is built, a setting is changed by editing the file, with `ww config set`, or through its environment variable or its older place.
- Storing sessions anywhere but in the SQLite database on the machine. `session.storage.type` accepts only `sqlite`.
- Removing the older places. They keep working: the plugin options `cloud_llm` and `tracker_repo`, the line `sdd_scope: all` in `~/.ww/coworker.yaml`, and the empty files whose presence switches something off, such as `~/.ww/notify-off` (design DSGN-K).

## Resources Needed

- **Limits:** The hooks cannot import the `ww` package, so they read the settings file with Python's standard library only (design DSGN-K).
- **Preferences:** Privacy first: a project's file may never switch a model on, name a model's address or key, name another memory server, or change a path of this machine. It may name the project's own tracker, which must still be a private repository (install-and-uninstall PRD-I). The owner's list asked for JSON, for the sections `profile`, `llm`, `tracker`, `session.storage`, `memory`, `skills`, `hooks` and `dashboard`, and for secrets by environment variable or command.
- **Time:** not apply. The owner set no deadline.
- **Resources:** not apply. The work needs no machine or service beyond the ones the entry file names.
- **Tools:** `pytest` and `bats` for the tests.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-25 | Moved from install-and-uninstall, where these were PRD-Q to PRD-S (parent ARD-C) |
| 0.1.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.2.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.3.0 | 2026-12-28 | Out of Scope: the settings page has a part of its own (ARD-Q) |
| 0.4.0 | 2027-01-01 | PRD-Q leaves out the key of the stand-in in the user's file (ARD-AC) |
