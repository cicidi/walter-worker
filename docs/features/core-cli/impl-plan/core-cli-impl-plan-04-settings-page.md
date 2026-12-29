---
feature: core-cli
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Core CLI — Implementation Plan, part 04 (one settings file and its page)

This is a part of the [implementation plan](core-cli-impl-plan.md). It builds the design parts on [the file and the page](../design/core-cli-design-settings-page.md) and on [secrets](../design/core-cli-design-secrets.md) (cicidi/walter-worker#302). Identifiers go on from part 03, which ends at IMPL-T. The test plan is not written yet; until it is, the line `Verify:` of each task says what has to be shown.

## Global Constraints

- A hook reads the settings with Python's standard library, and any error lets the tool call through.
- After every task an older `ww`, the hooks of a running session and the OpenCode plugin still work with the values that the user set.
- The web page and the terminal page ask the same function and change through the same function.
- A new setting has a title, a group and a level, or a test fails.
- No test reads the settings, the keys or the key store of the person who runs it. Values of secrets in tests are invented.
- No document, message or pull request says more about secrets than [DSGN-AA](../design/core-cli-design-secrets.md#dsgn-aa).

## Acceptance Criteria

Every task is done; the names on the page are the names that `ww config show` lists; an invented secret that went through every page, command, copy and import is found nowhere but in its own file.

## Execution order

| Step | Tasks | What the user has after it |
|---|---|---|
| 1 | IMPL-U | The dashboard no longer opens when its password cannot be found |
| 2 | IMPL-V, IMPL-W | A page that shows and explains every setting; changes no longer get lost |
| 3 | IMPL-X | Every setting can be changed on the page, and the Flags page is part of it |
| 4 | IMPL-Y, then IMPL-Z | One file with the new name |
| 5 | IMPL-AA, then IMPL-AB and IMPL-AC | Secrets as a path or a hash, and taken out of what a model sees |
| any time after 2 | IMPL-AD | Every model can be chosen |
| last, one release after 4 | IMPL-AE | No older place is left |

**What waits for other work:**

| Work | What waits | Why |
|---|---|---|
| #272, `feat/272-ask-any-model` | all but IMPL-U | It adds the section `ask` and a new kind of setting to `settings.py`, and this branch stands on it |
| #301, `fix/301-llm-timeout` | IMPL-V and what follows it; IMPL-AD | It adds `llm.timeout` and limits for a number to `settings.py`, and changes the callers of the model |
| #286, `feat/286-agents-files` | nothing has to wait; IMPL-Y, IMPL-Z and IMPL-AB are not worked on at the same time as its tasks | Both change `on-session-start.sh` and the OpenCode plugin. #286 moves the text files for models and not the settings. The `tracker:` line of a project moves with it |
| the-super-lab | IMPL-AE | Two of its tools read `flags.json`; they must read the new file first, with a ticket there |

IMPL-U touches only the dashboard and can be merged before all of them.

## IMPL-U A password that cannot be found closes the dashboard

Status: todo

The server answers 503 with a message when `dashboard.password` is set and leads to no value. `ww analytics dashboard --host` asks the settings and not only the variable ([DSGN-Z](../design/core-cli-design-secrets.md#dsgn-z), [DSGN-AB](../design/core-cli-design-secrets.md#dsgn-ab)).

**Depends on:** none
**Blocks:** IMPL-AA

Verify: with a command that fails as the password, every page answers 503, also under the name `localhost`; with a command that works, `--host 0.0.0.0` starts and asks for the password; without a password everything is as before.

## IMPL-V The page that shows everything

Status: todo

Every setting gets its title, group, level, time of effect and question in `settings.py` ([DSGN-W](../design/core-cli-design-settings-page.md#dsgn-w)). `GET /api/v2/settings`, `pages-settings.js` and the terminal page show all of them with value, default and source, the line for searching and the filters. Nothing can be changed there yet; the row says the command. The Flags page stays, and the new page links to it.

**Depends on:** none
**Blocks:** IMPL-X, IMPL-AD

Verify: a test compares the names on both pages with `ww config show`; a setting without a title fails a test; in the browser and in the terminal, a value from a variable, from a project and from the default each say so; each "restart" in the table of DSGN-W is confirmed or corrected.

## IMPL-W Changing the file safely

Status: todo

`set_user` takes the lock, reads again, compares with the value that the caller saw, copies the file and writes ([DSGN-V](../design/core-cli-design-settings-page.md#dsgn-v)). A setting can be taken out of the file. The careful settings get their value for a file that cannot be read.

**Depends on:** none
**Blocks:** IMPL-X, IMPL-Y

Verify: two processes with 300 changes each lose none in ten runs; a changed value is refused; a damaged file stays byte for byte, and `memory.capture`, set to off before, stays off; `ww restore config` brings back the state before.

## IMPL-X Changing on the page

Status: todo

`POST /api/v2/settings/{name}` with its errors, the three levels, the check of `Origin`, and the question before a dangerous change, in the function that both pages use ([DSGN-X](../design/core-cli-design-settings-page.md#dsgn-x)). The Flags page goes; its address and its name in the terminal lead to Settings.

**Depends on:** IMPL-V, IMPL-W
**Blocks:** IMPL-Z, IMPL-AA

Verify: every error of the table once; a setting of level M is refused from another address, also with the password, and one of level T from the browser on this machine; a test goes through every switch that was on the Flags page; Playwright clicks through every group, and the terminal page is driven by its test.

## IMPL-Y The new name

Status: todo

`ww-config.json` is read, first by the settings module and by the four hooks that read the file; the first change moves the old file and leaves the link ([DSGN-U](../design/core-cli-design-settings-page.md#dsgn-u)). A project's file is read under both names. `setup/opencode-cursor.sh` reads the new name first.

**Depends on:** IMPL-W
**Blocks:** IMPL-Z, IMPL-AA

Verify: the version before this one, installed in a second environment, reads and writes the same file after the move; a move that is stopped after each of its steps is finished by the next change; a file that is a link into another folder stays one; `ww restore config-move` and the older version give the state before.

## IMPL-Z The other switches move in

Status: todo

`flags.json`, `opencode.enabled`, `sdd_scope`, the two plugin options as they are mirrored, and the two empty files are taken over; the old copies are written; `ww check` and the page name an old copy that differs. `ww flag` writes the new file. The start hook stops copying the options at the same moment ([DSGN-T](../design/core-cli-design-settings-page.md#dsgn-t)).

**Depends on:** IMPL-X, IMPL-Y
**Blocks:** IMPL-AE

Verify: a skill that was off is off for the new and the older `skill_gate.py`; OpenCode with the older plugin keeps its switch; an option still set in Claude Code changes nothing after the move; no switch from the table in DSGN-T is read from its older place by the new program.

## IMPL-AA Secrets as a path and as a hash

Status: todo

The forms `{"path"}` and `{"hash"}`, `ww config secret`, the row of a secret on both pages, and a copy of the file without a text that somebody wrote into it ([DSGN-Z](../design/core-cli-design-secrets.md#dsgn-z)). It builds the refusal of a text; an answer to QUES-AK that allows one adds it.

**Depends on:** IMPL-U, IMPL-X, IMPL-Y
**Blocks:** IMPL-AB, IMPL-AC

Verify: a login with the right and a wrong password against the hash, and the time of a request after the first; a file that others can read is refused; the value stands in no answer of the interface, no output, no copy and not in the list of processes.

## IMPL-AB Values taken out of what a model sees

Status: todo

The cleaning in the hooks of the three tools, in the import, in `redact.py` and in the environment of the agents that `ww` starts; the count in `ww check` and `ww analytics clean-secrets` ([DSGN-AA](../design/core-cli-design-secrets.md#dsgn-aa), [DSGN-AB](../design/core-cli-design-secrets.md#dsgn-ab)).

**Depends on:** IMPL-AA
**Blocks:** none

Verify: the 18 ways of the trial, run again with the real hooks in each tool, give the result of the table in DSGN-AA or a better one, and the table is corrected if not; the time that the hook adds to a tool call is measured and written down; an agent started by `ww run` has none of the variables.

## IMPL-AC A rule in the tools

Status: todo

`ww setup` offers the rule that forbids `~/.ww/secrets` in Claude Code and OpenCode, and `--remove` takes it out. Not begun before QUES-AL is answered, because it writes into other programs' settings.

**Depends on:** IMPL-AA
**Blocks:** none

Verify: the user's own rules stay in place and in order; `cat` of the file is refused in both tools; after `--remove` the file is as it was.

## IMPL-AD Every model can be chosen

Status: todo

`llm.jobs`, `llm.fallback_model` and `llm.agent_model`, with the names from the list of `ww models` offered on the page ([DSGN-Y](../design/core-cli-design-settings-page.md#dsgn-y)).

**Depends on:** IMPL-V
**Blocks:** none

Verify: with a stand-in service, each kind of work asks for the model that is set for it, and for today's model when nothing is set; a search of the code finds no other fixed model name than the one for searching notes.

## IMPL-AE The older places end

Status: todo

The options leave the plugin's manifest, the old copies are no longer written and are removed after a backup, and the message at the first session names the page. One release after IMPL-Z, and when the-super-lab reads the new file.

**Depends on:** IMPL-Z
**Blocks:** none

Verify: a new installation has no `flags.json`; an update from the version before keeps every value; the-super-lab's two tools follow a flag that was changed on the page.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1.0 | 2026-12-28 | First draft: IMPL-U to IMPL-AE (cicidi/walter-worker#302) |
