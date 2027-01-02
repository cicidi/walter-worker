---
feature: core-cli
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Core CLI — Test Plan: the settings page

This is a part of the [test plan](core-cli-test-plan.md). It tests three tasks of the [plan for the settings page](../impl-plan/core-cli-impl-plan-04-settings-page.md) (cicidi/walter-worker#302): core-cli IMPL-V, the page that shows every setting; IMPL-W, changes that do not get lost; and IMPL-X, the page that changes settings on the machine itself. The requirements are in the [PRD part](../prd/core-cli-prd-settings-page.md), the behavior in the [design part](../design/core-cli-design-settings-page.md). IMPL-V and IMPL-W are built and their cases have run; IMPL-X is not built. Two test files of one name cannot be run together, so those of the browser and the terminal are called `test_settings_in_browser.py` and `test_settings_in_terminal.py`.

IMPL-AH has TST-CD to TST-CL. The other later tasks have no cases here. What they owe stands in the [traceability table](#traceability). Theirs are written when cicidi/walter-worker#286 is merged and the owner has answered QUES-AK and QUES-AL in the [table of open questions](../design/core-cli-design.md#open-questions).

These words come back in the cases:

- The *file* is the user's settings file. Until IMPL-Y it is still called `walter-worker.json`.
- *Level M* and *level T* say who may change a setting ([DSGN-X](../design/core-cli-design-settings-page.md#dsgn-x)): M a browser on this machine or the terminal, T only the terminal.
- An *older place* is where a setting lived before the file, such as a line in `coworker.yaml`.
- The *marked word* is an invented secret that a test looks for afterwards.
- *The three ways* to change a setting are the web page, the terminal page and `ww config set`.

Every automated test has a home folder of its own, with no variable of `ww` set. None reads the settings or keys of the person who runs it. The test files named here are new, except where a case says otherwise; the names of the tests in them are chosen with the code and then written here.

## Test Cases

### IMPL-V: the page shows everything

| ID | Covers | Given | Expect | How it runs | Result |
|---|---|---|---|---|---|
| TST-BC | PRD-AM | an empty home with two skills; then a setting declared without a title, without a group, without a level | every name of `ww config show --json` is in `GET /api/v2/settings`, on the web page and on the terminal page; so are the three behaviors, each skill, OpenCode and the status line; the PR mode is shown and has no control; each incomplete declaration fails the check of the declarations | `tests/python/test_settings_page.py`; `tests/browser/test_settings_in_browser.py`; `tests/tui/test_settings_in_terminal.py` | pass 2026-12-28 |
| TST-BD | PRD-AM, PRD-AN, PRD-AW | one value each from the default, the file, a variable, the same variable under its old name, `env` in Claude Code's `settings.json`, an older place, and a catalog project's file; and a setting in a project's file that a project may not set | the interface and both pages name where each value comes from; the project's value stands beside the machine's and does not replace it; the one that is not allowed changes nothing | the same three files | pass 2026-12-28 |
| TST-BE | PRD-AM | settings that are off, that differ from the default, and one that is written in the file with its default value | a word from the title, from the name and from the sentence each find the row; "what is off" and "what differs" show exactly those rows, without the one that equals its default; a search that finds nothing says so | `tests/browser/test_settings_in_browser.py`; `tests/tui/test_settings_in_terminal.py` | pass 2026-12-28 |
| TST-BF | PRD-AO | every row of the table in [DSGN-W](../design/core-cli-design-settings-page.md#dsgn-w), with the value changed while the program that reads it runs | a row marked "restart" keeps the old value until the restart, and an unmarked one has the new value at the next use; where the table is wrong, the table and the page are corrected | `tests/python/test_settings_page.py` for what a process reads. By hand for the rows "next session", "next update" and `ww service install`: change the value, look, then start the new session, update or install, and look again | pass 2026-12-28 for what a process reads, and by hand for `hooks.sdd_scope` and `skills.auto_apply`; three rows of the table were wrong and are corrected. Not run: `profile`, `memory.feature_notes`, `check.tests_checkout`, the status line, and OpenCode itself |
| TST-BG | PRD-AU | both secrets, each as a variable, as a command that prints the marked word, as a command that fails, and as bare text in the file | the page says how the secret is kept and, of a variable, whether it leads to a value; no command runs to draw the page; the same word in an address, in the name of a repository or in a field that cannot take it is not repeated, and what looks like a key is shown nowhere; the marked word and the text are in no answer of the interface, not on either page, and not in an error or the log of the dashboard | `tests/python/test_settings_page.py`; `tests/browser/test_settings_in_browser.py`; `tests/tui/test_settings_in_terminal.py` | pass 2026-12-28 |
| TST-BH | PRD-AM, PRD-AR | a name that nobody knows; a value that its setting cannot take; a file with a comma too many | both pages open and name the file and the setting with what it takes, or the line of the damage, above the groups; so they do with values that no setting has, such as a number among the seats, half a character or objects nested without end, in the user's file, a project's, the flags and Claude Code's; the file is the same byte for byte | the same three files | pass 2026-12-28 |
| TST-BI | PRD-AP | the page opened from another address with the password, then without it; the whole home folder compared before and after the page was opened | with the password every setting is shown, `can_change` is false, and one sentence says that settings are changed on the machine itself; without it the answer is 401; opening the page writes no setting, no copy and no link | `tests/python/test_settings_page.py` | pass 2026-12-28 |
| TST-BJ | PRD-AM | the page after the merge, and somebody who has not read the code | for ten rows picked by chance that person says what the setting does, what its default is, and how to change it | by hand: open Settings in the browser, read the rows, and compare the answers with DSGN-W | not run |

### IMPL-W: changes do not get lost

| ID | Covers | Given | Expect | How it runs | Result |
|---|---|---|---|---|---|
| TST-BK | PRD-AR | two processes with 300 changes each to different settings, ten times; the same with one process that names the file through a link | after each run both last values are in the file, and it is valid JSON | `tests/python/test_settings_write.py` | pass 2026-12-28 |
| TST-BL | PRD-AR | the caller saw a value, and before the write that setting, or another one, was changed by hand | in the first case the change is refused as `changed` and the file stays byte for byte; in the second it is written and the other change is kept | `tests/python/test_settings_write.py` | pass 2026-12-28 |
| TST-BM | PRD-AR | another process holds the lock, and lets go in time or not at all | a command says that it waits, then writes, or ends with exit status 1 and "nothing was changed"; the page is refused as `busy`; the limits are 30 and 2 seconds, and the test passes shorter ones; the catalog still waits as before | `tests/python/test_settings_write.py`; for the catalog the tests of TST-BB in the [test plan](core-cli-test-plan.md) | pass 2026-12-28, with 0.3 seconds in place of 30 and 2; that the page gets the error `busy` comes with IMPL-X |
| TST-BN | PRD-AR | a file that is no JSON, that holds a list, in which `llm` is a text, and that may not be written | each change is refused and names the file; the file stays byte for byte; no copy and no half-written file is left | `tests/python/test_settings_write.py` | pass 2026-12-28 |
| TST-BO | PRD-AS | one change; 25 changes; a refused change; the very first change on a machine; `ww restore config` while another process holds the lock | `ww restore config` brings back the bytes from before the last change; at most 20 copies stay; a refused change and the very first one make none; the restore waits for the lock, comes to an end beside a program that changes the file all the time, and refuses a copy that is cut off; a full disk leaves no half copy and no half settings file | `tests/python/test_settings_write.py`; `tests/python/test_backup.py` | pass 2026-12-28 |
| TST-BP | PRD-AR | a file with a name that nobody knows; a file of mode 640; a link into another folder; no file | the unknown name is kept and named; the mode stays; the link stays and its target is changed, with the lock beside the target; a new file has mode 600 | `tests/python/test_settings_write.py` | pass 2026-12-28 |
| TST-BQ | PRD-AM, PRD-AT | a setting put back to its default that stands in its section, and one under its dotted name; then `llm.fallback`, `hooks.sdd_scope`, `hooks.notify` and `memory.feature_notes` while their older place says something else; then `tracker.project` while the option of the plugin is set | the first two are gone from the file and have the default; the four stand in the file with their default, which counts also for the version before this one; for the tracker the option counts again, and the page shows that value and where it comes from | `tests/python/test_settings_write.py`. By hand for the version before: `git archive` of `origin/master` into a folder made with `mktemp -d`, and `ww config get` of the four with the same home | pass 2026-12-28; by hand with the version of `8bd6bcaa`: both versions read the same four values before and after |
| TST-BR | PRD-AR | `memory.skill_threshold` as 1, 1000, 0, -5, 1001 and a word, by `ww config set`, in the file and in its variable | 1 and 1000 are taken; the others are refused, and in the file or the variable they give a remark and the next place counts | `tests/python/test_settings.py` (exists) | pass 2026-12-28 |

### IMPL-X: the page changes settings

| ID | Covers | Given | Expect | How it runs | Result |
|---|---|---|---|---|---|
| TST-BS | PRD-AM | one setting of each kind: a switch, a choice, a number, a text, a list, and the seats of `ww ask` | a change on the web page stands in the file, in `ww config show` and on the terminal page, and the other way round; after a seat was added the file holds only the user's own seat, so that the shipped ones can still change with an update ([DSGN-K](../design/core-cli-design-settings.md)) | `tests/python/test_settings_page.py`; `tests/browser/test_settings_in_browser.py`; `tests/tui/test_settings_in_terminal.py` | pass 2026-12-28 |
| TST-BT | PRD-AM, PRD-AL | every switch that the Flags page had | each can be changed on both pages and is written where its command writes it, until IMPL-Y; a change of the status line makes a copy first; `#/flags` and the page name `flags` of `ww dashboard` lead to Settings; the address that listed the switches answers 404, and a `POST` to the two others 404 or 405, as at any address that nobody has | the same three files, and `tests/python/test_switches.py` and `tests/python/test_flags.py` (both exist), changed to the new routes | pass 2026-12-28 |
| TST-BU | PRD-AM, PRD-AN, PRD-AR | every error in the table of [DSGN-X](../design/core-cli-design-settings-page.md#dsgn-x) once, except `undone`, which comes with IMPL-Y | each has its name and code; of eight changes of one setting at the same time one is taken, and changes of others beside a `ww config set` are all kept; the page does what the table says and keeps what was typed where it says so; no file is changed | `tests/python/test_settings_page.py`; `tests/browser/test_settings_in_browser.py` | pass 2026-12-28 |
| TST-BV | PRD-AP | a change of each setting from another address with the password; with a header of a proxy; under a foreign host name; with a foreign `Origin`, that of another server on this machine and `null`; without the header `X-Coworker-Dashboard`; then from this machine with `Origin` as `localhost`, as `127.0.0.1` and without one | the first five are refused with 403, also with the dashboard's login, and nothing is written; the last three are taken; the pages name who may put them into a frame | `tests/python/test_settings_page.py` | pass 2026-12-28 |
| TST-BW | PRD-AP | every setting of level T, asked for by a browser on this machine; `llm.auth` and `dashboard.password` as a variable, a path and a command that would write a file | each is refused as `level` with the command for the terminal, and the command of the secret was not run; the terminal page and `ww config set` take every T setting that is no secret; the test holds the list of level T written out, so that a changed level is noticed | `tests/python/test_settings_page.py`; `tests/tui/test_settings_in_terminal.py` | pass 2026-12-28 |
| TST-BX | PRD-AO | every row of the table of questions in DSGN-W whose setting exists; the same change reached by "back to the default", such as `memory.capture` from off or an emptied `ask.off`; `llm.timeout` at 10 before and after `llm.fallback` is switched on | each asks first, with the sentence and the names of the companies; without the answer it is refused as `confirm` and nothing is written; "Leave it" leaves it; with the answer it is written; a change the other way asks nothing, unless the table says "either way" | `tests/python/test_settings_page.py`; `tests/browser/test_settings_in_browser.py`; `tests/tui/test_settings_in_terminal.py` | pass 2026-12-28 |
| TST-BY | PRD-AO | `ww config set` of such a change at a terminal, answered with yes and with no; without a terminal; with `--yes` | yes and `--yes` write; no writes nothing; without a terminal the command ends with exit status 1, writes nothing and names `--yes` | `tests/python/test_settings_page.py` | pass 2026-12-28 |
| TST-BZ | PRD-AN | a setting decided by a variable, by its old name, by `env` in Claude Code's `settings.json`, and a status line of the user's own; then one that a project sets | the control of the first four is off, a sentence says who decides and where that is changed, and a request is refused as `locked`; the project's value locks nothing | `tests/python/test_settings_page.py`; `tests/browser/test_settings_in_browser.py`; `tests/tui/test_settings_in_terminal.py` | pass 2026-12-28 |
| TST-CA | PRD-AM | both pages with every group open, in a wide and a narrow window | every control is reached by the mouse and by the keyboard, and the keyboard stays on the control after a change; the browser's console has no error; a second page of the dashboard still works | `tests/browser/test_settings_in_browser.py`; `tests/tui/test_settings_in_terminal.py` | pass 2026-12-28 |
| TST-CB | PRD-AM, PRD-AP | the owner's machine after the merge, with the owner's agreement to the change | `hooks.notify` is switched and switched back in the browser and in the terminal, and the file is as before; another machine shows the page with every control off | by hand: note the value, change it in one place, look in the other, change it back; then open the page from a phone with the password | not run |
| TST-CC | PRD-AU | `ww config set llm.auth` and a request for it, each with the marked word as bare text; then a change of another setting while both secrets are set | the marked word is in no answer, output, error, log of the dashboard, or copy that the change makes | `tests/python/test_settings_page.py` | pass 2026-12-28 |

### IMPL-AH: a key of the stand-in as text or in a file

| ID | Covers | Given | Expect | How it runs | Result |
|---|---|---|---|---|---|
| TST-CD | PRD-AU | the marked word as `{"text": ...}` in a file of mode 600 | the stand-in gets it; page, `config show` and `get` say "text" only | `tests/python/test_secret_text.py` | pass 2027-01-01 |
| TST-CE | PRD-AU | that text at mode 644, in a git checkout, behind a link into one | not used; a reason without the word; no variable instead | `tests/python/test_secret_text.py` | pass 2027-01-01 |
| TST-CF | PRD-AU | that text in a project's file, as the password; `ww config set` of text or path | not used or refused; no word in the reason | `tests/python/test_secret_text.py` | pass 2027-01-01 |
| TST-CG | PRD-AU | `{"path": ...}`, relative and absolute; at mode 644, missing, in git | the key alone is read, else a reason | `tests/python/test_secret_text.py` | pass 2027-01-01 |
| TST-CH | PRD-AU | the word as text; another setting changed; `ww restore config` | the copy says `[secret removed]`; the restore keeps today's key | `tests/python/test_secret_text.py` | pass 2027-01-01 |
| TST-CI | PRD-AU | the word as text or in a file; a tool call and its result hold it | `tools.jsonl` holds `[secret removed]`, mode 600 | `tests/python/test_secret_text.py` | pass 2027-01-01 |
| TST-CJ | PRD-AU | refused forms; the word as the path; `[secret removed]` as the key | no variable instead; nowhere shown; not used | `tests/python/test_secret_text.py` | pass 2027-01-01 |
| TST-CK | PRD-AU | a folder, a pipe, a big file, a short key, spaces around | refused without hanging or chmod advice; spaces left out | `tests/python/test_secret_text.py` | pass 2027-01-01 |
| TST-CL | PRD-AU | the word in six shapes; a restore with a key that no copy has, also under the flat name | no copy holds it, mode 600 from the start; kept and said | `tests/python/test_secret_text.py` | pass 2027-01-01 |

## Test Execution Order

The order of the tasks. IMPL-V and IMPL-W do not need each other, so TST-BC to TST-BI and TST-BK to TST-BR can run in either order. IMPL-X comes after both: first TST-BV, TST-BW and TST-CC, because a mistake there opens something, then the others. The cases by hand come last: TST-BJ after IMPL-V, TST-CB after IMPL-X. Every pull request runs the whole suite as well, because the page takes over switches that other tests use.

## Expected Pass Threshold

Every case of a task passes before the task is done, on Linux and on macOS. TST-BG, TST-BV, TST-BW and TST-CC block the merge with no exception: they are about secrets and about who may change something. When one of the ten runs of TST-BK loses a value, the case has failed, also when a repetition passes.

The web-dashboard cases for the Flags page (TST-HK and the browser tests of `#/flags`) were changed with IMPL-X and test the page Settings now.

## Traceability

A requirement with something in the last column is not met by these three tasks alone.

| Requirement | Cases here | What later tasks still owe |
|---|---|---|
| PRD-AL | TST-BT, in part: every switch has one page | IMPL-Y: the file `ww-config.json`, taking over the older places, `taken_over` |
| PRD-AM | TST-BC, TST-BD, TST-BE, TST-BH, TST-BJ, TST-BQ, TST-BS, TST-BT, TST-BU, TST-CA, TST-CB | IMPL-Y: that both pages change the one new file |
| PRD-AN | TST-BD, TST-BU, TST-BZ | none |
| PRD-AO | TST-BF, TST-BX, TST-BY | IMPL-AB: the question of `secrets.clean_output` |
| PRD-AP | TST-BI, TST-BV, TST-BW, TST-CB | none |
| PRD-AQ | none | IMPL-AD: `llm.fallback_model`, `llm.agent_model`, and which model each kind of work asks |
| PRD-AR | TST-BH, TST-BK, TST-BL, TST-BM, TST-BN, TST-BP, TST-BR, TST-BU | IMPL-AG: with a damaged or missing file no model is asked, nothing is sent, and no protection is off |
| PRD-AS | TST-BO | IMPL-Y: the copy of the move and `ww config undo-move` |
| PRD-AT | TST-BQ, in part | IMPL-Y: older programs after the move, and the way back. IMPL-AA, IMPL-AF: no running dashboard opens |
| PRD-AU | TST-BG, TST-CC, TST-CD to TST-CL | IMPL-AF: the new forms and `ww config secret`. IMPL-AB: records, import, database, the variables of agents. IMPL-AC: a file that a text names as `@path` |
| PRD-AV | none | IMPL-AC, IMPL-AB |
| PRD-AW | TST-BD; today's limits are tested by TST-Z in the [part on the settings file](core-cli-test-plan-settings.md) | IMPL-Y, IMPL-AD: a project may not set the new names either |

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1.0 | 2026-12-28 | TST-BC to TST-CC: the tasks IMPL-V, IMPL-W and IMPL-X (cicidi/walter-worker#302) |
| 0.2.0 | 2026-12-28 | TST-BC to TST-BI and TST-BK to TST-BR have run; the names of two test files |
| 0.3.0 | 2026-12-28 | TST-BS to TST-CA and TST-CC have run; TST-BG, TST-BH and TST-BO after the review of the page that shows |
| 0.4.0 | 2027-01-01 | TST-CD to TST-CH for IMPL-AH |
| 0.5.0 | 2027-01-01 | TST-CI to TST-CL after a review of IMPL-AH |
| 0.5.1 | 2027-01-02 | TST-CL: going back with a reference in the copy, and under the flat name |
