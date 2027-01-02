---
feature: core-cli
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Core CLI — Implementation Plan, part 04 (one settings file and its page)

This is a part of the [implementation plan](core-cli-impl-plan.md). It builds the design parts on [the file and the page](../design/core-cli-design-settings-page.md) and on [secrets](../design/core-cli-design-secrets.md) (cicidi/walter-worker#302). Identifiers go on from part 03, which ends at IMPL-T. The plan of the project files (cicidi/walter-worker#286, in the feature walter-worker) also has tasks IMPL-W to IMPL-AG. So a commit, a ticket or a message names these here as "core-cli IMPL-W". The cases of IMPL-V, IMPL-W and IMPL-X are in the [test plan](../test-plan/core-cli-test-plan-settings-page.md). For the later tasks the line `Verify:` says what has to be shown until their cases are written.

## Global Constraints

- A hook reads the settings with Python's standard library. An error in a hook lets the tool call through, except for what [DSGN-V](../design/core-cli-design-settings-page.md#dsgn-v) says of a settings file that cannot be read.
- After every task an older `ww`, the hooks of a running session and the OpenCode plugin still work with the values that the user set, and no dashboard that is still running opens.
- The web page and the terminal page ask the same function and change through the same function.
- A new setting has a title, a group and a level, or a test fails.
- No test reads the settings, the keys or the key store of the person who runs it. Values of secrets in tests are invented.
- No document, message or pull request says more about secrets than [DSGN-AA](../design/core-cli-design-secrets.md#dsgn-aa).

## Acceptance Criteria

Every task is done; the names on the page are the names that `ww config show` lists; an invented secret that went through every page, command, copy, record and import is found nowhere but in its own file.

## Execution order

| Step | Tasks | What the user has after it |
|---|---|---|
| 1, done | IMPL-U | The dashboard stays closed when its password cannot be read |
| 2 | IMPL-V, IMPL-W; IMPL-AD beside them | A page that shows and explains every setting; changes no longer get lost; every model can be chosen, with `ww config set` |
| 3 | IMPL-X | Every setting can be changed on the page, on the machine itself, and the Flags page is part of it |
| 4 | IMPL-AG | A damaged or missing file sends nothing |
| beside 4 | IMPL-AH | The key of the stand-in as text in the file, or in a file of its own |
| 5 | IMPL-Y | One file with the new name |
| 6 | IMPL-AA, IMPL-AC | The program reads the new forms of a secret, and the folder of the secrets is forbidden to the agents and tools |
| 7, one release after IMPL-AA | IMPL-AF, then IMPL-AB | A password as a hash and a key in a file of its own; values are taken out of what a model sees |
| last, one release after IMPL-Y | IMPL-AE | No older place is left |

IMPL-U, IMPL-V and IMPL-W are each useful alone.

**What waits for other work.** #272 and #301 are on `master` since 2026-12-28, and so is `config.write_whole` with the lock of the catalog (`931e1dc2`). They hold nothing up any more, and IMPL-U is merged too (`b9883133`).

| Work | What waits | Why |
|---|---|---|
| #286, `feat/286-agents-files` | IMPL-AG, IMPL-Y, IMPL-AC and IMPL-AB begin after it is merged | It changes `feature_gate.py`, `on-session-start.sh`, `hooks.json`, `cli_check.py`, `config.py`, `tracker.py` and the OpenCode plugin (`git diff --stat origin/master...feat/286-agents-files`, at `16a8b1f3`), and these tasks change the same files |
| the same | IMPL-V, IMPL-W, IMPL-X and IMPL-AD need not wait | They change `settings.py`, `backup.py`, `switches.py`, `dashboard/app.py`, the two pages and `memory/llm.py`, which #286 does not touch. Two places meet: the lock function in `config.py`, which IMPL-W only takes out of `catalog_alone`, and the menu in `pages-core.js`. Whoever comes second merges a few lines there |
| `fix/own-calls-read-no-files` | IMPL-AF | It stops a session's text from naming a file that is then sent ([DSGN-X](../design/core-cli-design-settings-page.md#dsgn-x)). No key goes into `~/.ww/secrets` before it is merged. Merged on 2026-12-28 (PR #323) |
| the-super-lab | IMPL-AE | Two of its tools read `flags.json`; they must read the new file first, with a ticket there |

#286 moves a project's text files, with `ww upgrade`. This plan moves the user's settings, with the first change. No file is moved by both.

## IMPL-U A password that cannot be read closes the dashboard

Status: done 2026-12-28 (PR #320)

`settings.secret_or_why` gives the reason why a secret that is set has no value. The dashboard answers 503 to every request until the password can be read, and `ww check` says why. `ww analytics dashboard` asks the setting and not only the variable. Without a password only a request that came in on the loopback address is answered, whatever host it names ([web-dashboard DSGN-A](../../ui/features/web-dashboard/design/web-dashboard-design.md)).

**Depends on:** none
**Blocks:** IMPL-AA, IMPL-AH

Verify: the case TST-HT of the web-dashboard test plan.

## IMPL-V The page that shows everything

Status: done 2026-12-28 (07c8a073)

Every setting gets its title, group, level, time of effect and question in `settings.py` ([DSGN-W](../design/core-cli-design-settings-page.md#dsgn-w)). `GET /api/v2/settings`, `pages-settings.js` and the terminal page show all of them with value, default and source, the line for searching and the filters. Nothing can be changed there yet; the row says the command. The Flags page stays, and the new page links to it.

**Depends on:** none
**Blocks:** IMPL-X

Verify: a test compares the names on both pages with `ww config show`; a setting without a title fails a test; in the browser and in the terminal, a value from a variable, from a project and from the default each say so; each "restart" in the table of DSGN-W is confirmed or corrected; no value of a secret is in the answer.

## IMPL-W Changing the file safely

Status: done 2026-12-28 (67f2d96e)

`set_user` takes the lock beside the target of all links, reads again, compares with the value that the caller saw, copies the file and writes with `config.write_whole` ([DSGN-V](../design/core-cli-design-settings-page.md#dsgn-v)). The waiting for a lock becomes one function for the catalog and the settings, with the time as an argument. A setting can be taken out of the file. `memory.skill_threshold` gets its limits.

**Depends on:** none
**Blocks:** IMPL-X, IMPL-Y

Verify: two processes with 300 changes each lose none in ten runs, also when one goes through a link; a changed value is refused; a held lock is told after 2 seconds to the page and after 30 to a command; a damaged file stays byte for byte; `ww restore config` brings back the state before.

## IMPL-X Changing on the page

Status: done 2026-12-28 (64a0e7f8)

`POST /api/v2/settings/{name}` with its errors, the two levels, the check of `Origin`, and the question before a dangerous change, in the function that both pages use ([DSGN-X](../design/core-cli-design-settings-page.md#dsgn-x)). The Flags page goes; its address and its name in the terminal lead to Settings. Until IMPL-Y the switches of `flags.json` are changed where they are.

**Depends on:** IMPL-V, IMPL-W
**Blocks:** IMPL-Y

Verify: every error of the table once, except `undone`; every change is refused from another address, also with the password, and one of level T from the browser on this machine; every row of the table of questions asks, in the browser, in the terminal and in `ww config set`; a test goes through every switch that was on the Flags page; Playwright clicks through every group, and the terminal page is driven by its test.

## IMPL-AG A file that cannot be read sends nothing

Status: todo

The rule of [DSGN-V](../design/core-cli-design-settings-page.md#dsgn-v): no model is asked, nothing goes to a tracker, no protection is off, and it is said. It holds for a damaged file, for a link that leads nowhere, and in its first two points for a careful setting with a value that cannot be used. After #286 is merged, because it changes the same hooks.

**Depends on:** none
**Blocks:** IMPL-Y

Verify: with `memory.capture` off, then `llm.keep_claude_env` on, then `llm.provider` off, and the file damaged, a stand-in for `claude` is never started, and the work is in the queue and is done when the file is repaired; the same with a link that leads nowhere; `ww ask`, `ww run` and `ww task run` refuse with the file and the line; an edit without a feature is refused in a folder of `hooks.feature_gate_skip`; a skill asks first; a new machine without any file works as before.

## IMPL-Y The move

Status: todo

One task for everything that moves: `walter-worker.json`, `flags.json`, `opencode.enabled`, `sdd_scope`, the two options of the plugin as they are mirrored, and the two empty files. With it come the list `taken_over`, the link, the old copies, the new name in the settings module, in the four hooks that read the file and in `setup/opencode-cursor.sh`, `ww config move`, `ww config undo-move`, and the lines in `ww check` ([DSGN-T](../design/core-cli-design-settings-page.md#dsgn-t), [DSGN-U](../design/core-cli-design-settings-page.md#dsgn-u)). `ww flag` writes the new file.

**Depends on:** IMPL-W, IMPL-X, IMPL-AG
**Blocks:** IMPL-AA, IMPL-AE

Verify: each of these with the version before this one installed in a second environment:

- The older version reads and writes the same file after the move, and a skill, OpenCode and the cloud model that were off are off for both, also after "back to the default" and after the start hook of the older plugin has run.
- A `ww-config.json` written by hand beside a `walter-worker.json` with `memory.capture` off: it stays off before and after the first change.
- A `ww-config.json` with `taken_over`, brought from another machine, beside a `walter-worker.json`, a `flags.json` and a `notify-off` of this one: what this machine said otherwise is named before the first change, and a copy of it is there after it.
- A tracker line and an option that differ: the same tracker counts before and after.
- A move that is stopped after each of its steps is finished by the next change and makes no second copy.
- `ww config undo-move` gives the older files back byte for byte, except a server that was added to `coworker.yaml` meanwhile, which stays; the next change with the new program is refused; `ww restore config-move` refuses.
- A file that is a link into another folder stays one, with its mode.

## IMPL-Z The other switches move in

Status: dropped 2026-12-28 (ARD-Z)

Part of IMPL-Y. In two tasks nobody could tell, between them, which places had been taken over.

**Depends on:** none
**Blocks:** none

Verify: nothing.

## IMPL-AA The program reads the new forms

Status: todo

`settings.secret_or_why` learns `path` and `hash`, the dashboard compares with the hash, and a key that is set and leads to no value is not replaced by the variable of the shell. The line that says which forms a secret may have; `text` and `path` of `llm.auth` came with IMPL-AH. Nothing writes the new forms yet ([DSGN-Z](../design/core-cli-design-secrets.md#dsgn-z)).

**Depends on:** IMPL-U, IMPL-Y
**Blocks:** IMPL-AF

Verify: a login with the right and a wrong password against a hash, the time of a request after the first, and the memory while twenty wrong ones come at once; a file that others can read is refused; with a missing file the dashboard answers 503 and the stand-in is not asked, although `DEEPSEEK_API_KEY` is set; the allowed forms are changed in one line.

## IMPL-AH A key of the stand-in as text or in a file

Status: in progress: built and tested on feat/302-secrets-as-text; a review comes first

`llm.auth` is read as `{"text": "<key>"}` and as `{"path": "<file>"}` (ARD-AC). Nothing writes either yet: `ww config set` refuses both, and the user writes them by hand.
Text counts only from the user's file while it is mode 600 and in no git checkout. A path's file holds the key alone, with the same two limits; a relative path counts from the settings file's folder.
A key that is set and leads to no value is not replaced by the service's variable ([DSGN-Z](../design/core-cli-design-secrets.md#dsgn-z)). A copy before a change holds `[secret removed]`.
`ww restore` of such a copy keeps the key that is there now. The hooks' record of tool calls leaves the key out, mode 600.
Split from IMPL-AA on 2027-01-01: it needs neither the move nor #286. The path and the hash of the password stay in IMPL-AA.

**Depends on:** IMPL-U
**Blocks:** IMPL-AF

Verify: the cases TST-CD to TST-CL of the [test plan](../test-plan/core-cli-test-plan-settings-page.md).

## IMPL-AC The folder of the secrets is forbidden

Status: todo

First the agents that `ww` starts: the rule `Read(~/.ww/secrets/**)` on the command line of `claude` in `autoworker/engine.py`, `memory/validate.py` and `tasks.py`. It is found out what `codex exec` does with `@path`, and the same is reached there or the gap is written down. Then the user's tools: `ww setup` offers the rule for Claude Code and OpenCode by both names of the folder, and `--remove` takes it out ([DSGN-AA](../design/core-cli-design-secrets.md#dsgn-aa)). The second half is not begun before QUES-AL is answered, because it writes into other programs' settings. After #286 is merged. The first half needs no other task of this plan and can be a pull request of its own.

**Depends on:** none
**Blocks:** IMPL-AB

Verify: with a stand-in service, the text of each of the three starts names the file by `@~/.ww/secrets/…`, by the full path, by a relative path and by `~/.coworker`, and the invented key is in no request; another file named with `@` still arrives; the user's own rules stay in place and in order; the 21 commands of the trial give the numbers of DSGN-AA; `--yes` does not answer the question; after `--remove` the file is as it was.

## IMPL-AF The new forms are written

Status: todo

`ww config secret`, the row of a secret on the pages, and a copy of the file without a value that stands in it as text. One release after IMPL-AA, and after `fix/own-calls-read-no-files`.

**Depends on:** IMPL-AA, IMPL-AH
**Blocks:** IMPL-AB

Verify: with the version before IMPL-U running as a dashboard, `ww config secret dashboard.password` takes its change back and says why; with `WW_DASHBOARD_PASSWORD` set, it says that the variable counts; the value stands in no answer of the interface, no output, no copy and not in the list of processes; a key of 15 characters is refused.

## IMPL-AB Values taken out of what a model sees

Status: todo

The cleaning in the hooks of the three tools, before `record.py` writes its record, and mode 600 for that record; the cleaning in the import and in `redact.py`; the variables of secrets left out of the environment of the agents that `ww` starts ([DSGN-AA](../design/core-cli-design-secrets.md#dsgn-aa), [DSGN-AB](../design/core-cli-design-secrets.md#dsgn-ab)). After #286 is merged.

**Depends on:** IMPL-AC, IMPL-AF
**Blocks:** none

Verify: the 18 ways of the first trial, run again with the real hooks in each tool, give the result of the table in DSGN-AA or a better one, and the table is corrected if not; the cases that DSGN-AA names as not tried are tried and written there; `tools.jsonl` never holds the value; the time that the hook adds to a tool call is measured and written down; an agent started by `ww run` has none of the variables.

## IMPL-AD Every model can be chosen

Status: todo

`llm.fallback_model` and `llm.agent_model`, set with `ww config set`; on the page they appear by themselves, with the names from the list of `ww models` ([DSGN-Y](../design/core-cli-design-settings-page.md#dsgn-y)).

**Depends on:** none
**Blocks:** none

Verify: with a stand-in service, the summaries, the stand-in and the agents each ask for the model that is set, and for today's model when nothing is set; a search of the code finds no other fixed model name than the one for searching notes.

## IMPL-AE The older places end

Status: todo

The options leave the plugin's manifest, the start hook stops copying them, the old copies are no longer written, the older files are removed after a backup, and the message at the first session names the page. The link stays: it costs nothing and shows that a file was there. One release after IMPL-Y, and when the-super-lab reads the new file.

**Depends on:** IMPL-Y
**Blocks:** none

Verify: a new installation has no `flags.json`; an update from the version before keeps every value; an option still set in Claude Code changes nothing; the-super-lab's two tools follow a flag that was changed on the page.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1.0 | 2026-12-28 | First draft: IMPL-U to IMPL-AE (cicidi/walter-worker#302) |
| 0.2.0 | 2026-12-28 | After a review: IMPL-Z is part of IMPL-Y; IMPL-AF and IMPL-AG added; the rule (IMPL-AC) before the cleaning (IMPL-AB), and also for the agents that `ww` starts; what waits for #286; #272 and #301 are merged (ARD-Z, ARD-AA, ARD-AB) |
| 0.2.1 | 2026-12-28 | The test plan of IMPL-V, IMPL-W and IMPL-X is written |
| 0.2.2 | 2026-12-28 | IMPL-Y: a file that comes from another machine with its list |
| 0.3.0 | 2026-12-28 | IMPL-V and IMPL-W are done |
| 0.4.0 | 2026-12-28 | IMPL-X is done |
| 0.4.1 | 2027-01-01 | IMPL-V, IMPL-W and IMPL-X name the commit that did them |
| 0.5.0 | 2027-01-01 | IMPL-AH split from IMPL-AA: the text and path forms of llm.auth |
| 0.5.1 | 2027-01-01 | IMPL-AH: the record of tool calls; TST-CI to TST-CL |
