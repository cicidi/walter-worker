---
feature: core-cli
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Core CLI — PRD: one settings file and its page

This is a part of the [core CLI PRD](core-cli-prd.md). It holds what the owner asked for in cicidi/walter-worker#302 on 2026-12-28. It goes on from the [PRD part on the settings file](core-cli-prd-settings.md), which describes what is built today. How it is met stands in the [design part on the file and the page](../design/core-cli-design-settings-page.md) and the [design part on secrets](../design/core-cli-design-secrets.md). Built so far: a page that shows every setting and changes it on the machine itself, and changes of the file that do not get lost (core-cli IMPL-V, IMPL-W and IMPL-X).

Identifiers go on from the entry file, which ends at PRD-AK.

## Overview

The owner's words, dictated:

> for dashboard, both web and terminal, need a config page to configure everything if configurable, and let user name what are they, what are the default values, what should be disabled; for example all LLM should be configurable. and there should be one config file as well, this config file is ww-config.json; dashboard is change this file. for the secrete, we can use path here, or config in the json. make sure the LLM cannot read the values

"Let user name" is read as "let the user know". The order has four parts:

1. a page in the web dashboard and in the terminal dashboard on which every setting can be changed, with what it is, its default, and what is off;
2. one file, `ww-config.json`, which the pages change;
3. every language model that walter-worker asks can be chosen;
4. a secret is a path or a value in that file, and no model may read the values.

Today a setting can stand in eleven kinds of place ([REF-VDN](../design/core-cli-design-settings-page.md#ref-vdn)). The Flags page shows eight of the 37 settings that `src/ww/settings.py` declares at commit `9a14b2d1`; the others can only be changed with `ww config set` or by editing the file.

The fourth part cannot be promised as it was said. Claude Code, Codex and OpenCode run as the same user as walter-worker, so whatever the program can read, a model with a command tool can read too. What helps, and how far, was tried ([DSGN-AA](../design/core-cli-design-secrets.md#dsgn-aa)). The issue also asks for two things that exclude each other: a key as text in the file, and no model that can read it. Whether that is enough is for the owner to say ([QUES-AK and QUES-AL](../design/core-cli-design.md#open-questions)).

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| One file | After the move no switch of walter-worker is read from another file of the machine, except those that belong to another program or are only typed ([DSGN-T](../design/core-cli-design-settings-page.md#dsgn-t)) |
| Nothing hidden | Every name that `ww config show` lists is on the page, on the web and in the terminal; a test compares the lists |
| Understood without the code | Every setting has a title and a sentence in plain words, and its default stands beside its value |
| No value of a secret shown | A made-up secret is found in no page, output, error, log, backup, check result or database after a run through all of them |

## User Stories

- As the owner, I open one page, see everything that can be set, find what I look for by a word, and change it there, in the browser or in the terminal.
- As the owner, I see at once what is off and what differs from the default.
- As the owner, when a value on the page cannot be changed, I read what decides it and where I can change that.
- As the owner, I choose which model writes my summaries, my notes and my handoffs.
- As the owner, I type a key once, and it is never shown again, neither to me nor in what a model gets to see.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-AL** | Every setting of walter-worker on a machine stands in one file, `ww-config.json`, in walter-worker's folder. What counts in an older place is taken over, and the file says which places were. |
| **PRD-AM** | A page in the web dashboard and one in the terminal dashboard show every setting: what it is, its value, its default, whether it is off, and where the value comes from. Both change it, and both change this file. |
| **PRD-AN** | A value that a variable, a project's file or another program decides cannot be changed on the page, and the page says who decides it. |
| **PRD-AO** | The page says when a change takes effect. Before a change that switches a protection off, or that sends content to a model, a service or a repository, it says what follows and asks. |
| **PRD-AP** | Settings are changed only on the machine itself, and those that decide who gets in, where content goes or whose code runs only outside the browser. From another machine they can be looked at (ARD-Z, the lead's decision; QUES-AM). |
| **PRD-AQ** | Every language model that walter-worker asks can be chosen in the settings: for its own work, for the stand-in in the cloud, for the agents it starts, and for `ww ask`. |
| **PRD-AR** | Two changes at the same moment lose nothing. A damaged file is never replaced. While the file is damaged or gone, walter-worker asks no model, sends nothing out, leaves every protection on, and says so (ARD-AA, the lead's decision). A name that nobody knows is kept and named. |
| **PRD-AS** | Before a change the file is copied, and the user can go back to the copy. |
| **PRD-AT** | An older `ww`, a session that is already running, its hooks and the plugin in OpenCode keep the values they had. The user can go back to the version before with one command. No change opens a dashboard that is still running. |
| **PRD-AU** | The value of a secret is never given back: not by the page, a command, an error, a log, a backup, `ww check` or the analytics database, and not to a program that `ww` starts and that does not need it. |
| **PRD-AV** | walter-worker keeps the values of secrets away from the models of Claude Code, Codex and OpenCode as far as was tried, and the page and the documents say plainly what gets past. |
| **PRD-AW** | A project's own file may set only what a project may set today, never a secret, a model's address, a path of the machine or a setting that sends content out. |

PRD-AL widens [PRD-O](core-cli-prd-settings.md), which lets the older places go on. [PRD-Q](core-cli-prd-settings.md), no secret as text in a settings file, stays in force; since the owner answered QUES-AK on 2027-01-01 it leaves out the key of the stand-in ([ARD-AC](../decision-history/core-cli-decision-history-02-settings-page.md#ard-ac)).

## Out of Scope

- Settings of other programs: which model a session of Claude Code uses, Codex's `config.toml`, tmux. The status line is the one exception; the Flags page shows it today, and it stays in Claude Code's file.
- Things that are lists of the user's own content and have a page or a command of their own: the standing rules, the project catalog, the features, and the servers, skills and permissions that `ww sync` writes into each tool ([ARD-S](../decision-history/core-cli-decision-history-02-settings-page.md#ard-s)).
- Fixed numbers in the code that nobody has asked to change, such as the ten wrong passwords after which the dashboard waits.
- Carrying the settings from one machine to another.
- For the first version, by the lead's decision (ARD-Z): what [DSGN-AC](../design/core-cli-design-settings-page.md#dsgn-ac) lists, such as changes from other machines and a model for each kind of work.

## Resources Needed

- **Limits:** The hooks cannot import the `ww` package. They read the file with Python's standard library ([DSGN-K](../design/core-cli-design-settings.md)). The OpenCode plugin is TypeScript and reads its switch from a YAML file today.
- **Preferences:** The owner wants no second place beside others. The file's name is the owner's. Privacy first, as in PRD-O.
- **Time:** not given. No deadline stands in the issue. The code was to begin when #272 and #301 are merged (comment in #302 of 2026-12-28), and they are.
- **Resources:** A sandbox that holds needs an administrator on the owner's Linux machine (QUES-AL).
- **Tools:** `pytest`, `bats`, Playwright for the page, and the stand-in service of `scripts/try_ask_tools.py` for the trials with the three tools.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1.0 | 2026-12-28 | First draft: PRD-AL to PRD-AW (cicidi/walter-worker#302) |
| 0.2.0 | 2026-12-28 | After a review: PRD-AL, PRD-AO to PRD-AR and PRD-AT changed; the first version is smaller (ARD-Z) |
| 0.2.1 | 2027-01-01 | PRD-Q after the answer to QUES-AK |
