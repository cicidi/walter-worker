---
feature: walter-worker-swarm
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2027-01-02
---

# walter-worker Swarm — Test Plan: the record of asked models

This is a part of the [test plan](walter-worker-swarm-test-plan.md). It holds the cases for the record that `ww ask` leaves of each call, for the lines on a session's card, and for the commands `ww session asked` and `ww session asked-note`. These are the requirements PRD-BD to PRD-BL of the [PRD part on the record](../prd/walter-worker-swarm-prd-call-record.md) (cicidi/walter-worker#277).

The model `claude-fable-5-2` wrote this page on 2026-12-28, before any code. The cases are taken from that PRD part in version 0.2.0 and from the decisions ARD-AZ, ARD-BA and ARD-BB of the [decision history](../decision-history/walter-worker-swarm-decision-history.md), and they say what must be seen, not how the code is arranged. [ARD-AP](../decision-history/walter-worker-swarm-decision-history.md#ard-ap) asks for an author who has not read the design. That is not so here: the same model had reviewed the design and the implementation plan before. Nobody has reviewed this page.

These words are used throughout. Tool, provider, level, seat and check mean what they mean in the [part on asking other models](walter-worker-swarm-test-plan-asking-models.md).

- A **call** is one `ww ask` that sends, or would send, a text. The **caller** is the session that ran it, or nobody.
- The **record** is what walter-worker keeps about a call: first a **record file** in its folder in the user's home, later rows in the table `asks` of the analytics database. The **import** brings the file into the table; the test starts it by the function that the hooks start.
- The **labels** are the three options `--role`, `--team` and `--about`.
- A **stand-in program** is a small program of the test that carries the name of a tool. It writes down its arguments, its environment and its standard input, and it replies as the case prepares. It is **started with the text** when it is started to send the text. It can be **held**: it then waits until the test lets it go on.
- A **marker word** is an invented word that stands in one place only. When it turns up somewhere else, that shows how it got there.
- The **reference run** is the same call, run before in the same home folder while nothing was wrong with the record. A case compares with it.
- A **tool's marks** are the variables that a tool puts into the environment of a command. The test keeps a copy of them for each tool, taken once from the real tool.
- The **clock of the test** is a time that the test gives to the import or to the page in place of the present time, so that 49 hours need not pass.
- A **surface** is one of the two places where a card is drawn: the Live page of the web dashboard, and `ww dashboard` in the terminal.

A case is of one of five kinds:

| Kind | What runs | Cost |
|---|---|---|
| Automated | `pytest` with stand-in programs, in a home folder of its own. It needs no tool, no login and no network | None |
| Browser | `pytest` in `tests/browser/`, which opens the page in a browser with prepared sessions | None |
| Installed tool | The trial script, started by hand: the installed tool with a service on the machine | None |
| Real call | Real sessions of the tools with their real services | Money, or part of a plan |
| By hand | A person runs commands and looks | None |

No code of this part exists yet, so the files and functions named under **Runs** are proposals. Each case has a line **Before the code** that says why its test fails today. Where a test passes today because it only guards something, the line says so.

## Test Cases

Unless a case says otherwise, an automated case starts like this. The test has a home folder of its own with an empty settings file. The list of models is one day old and holds the models of the five seats. A stand-in program for each tool is logged in and knows those models. The file `q.md` holds one ordinary sentence, and the folder `out` does not exist. The environment has the marks of no tool. The folder of the records is empty, and so is the database.

### IMPL-AP — `ww ask` writes the record

#### TST-DE — A call with three seats has one record

- **Covers:** PRD-BD, PRD-BE
- **Start.** `glm` is switched off. The stand-in of `astra` is held. The stand-in of `opus` replies that its service has no complete answer.
- **Action.** `ww ask opus astra glm --input q.md --out out`. The test reads the record file while `astra` is held, then lets it go on and reads again after the call.
- **Check.** There is one record file. Its id has the form of `20261228T141502Z-3fa9c1`, and `out/facts.json` has the same id in the field `call`. While `astra` is held, the record already names three seats: `glm` and `opus` failed, `astra` running. After the call `astra` is done. Each seat has its name, tool, provider, the model asked, the model that answered, the level, the state, the time it ended, the seconds and the tokens read and written, as `facts.json` has them. A value that the stand-in did not give is empty. The call has the time it began.
- **Runs:** automated, `tests/python/test_asks_record.py`: `test_a_call_with_three_seats_has_one_record`, `test_the_record_changes_when_a_seat_ends`
- **Before the code:** fails: no record file is written, and `facts.json` has no `call`.
- **Result:** pass 2026-12-28

#### TST-DF — A call without a good seat has a record and no folder

- **Covers:** PRD-BD
- **Start.** `astra` is switched off and the stand-in of `glm` has no login.
- **Action.** `ww ask astra glm --input q.md --out out`.
- **Check.** The call ends with code 2, and `out` does not exist. One record file names both seats as failed, each with its phrase of PRD-BH.
- **Runs:** automated, `tests/python/test_asks_record.py`: `test_a_call_without_a_good_seat_has_a_record`
- **Before the code:** fails: there is no record.
- **Result:** pass 2026-12-28

#### TST-DG — What leaves no record

- **Covers:** PRD-BD
- **Action.** Each of these once: a call with an unknown option; a call without `--out`; a second call for a folder that the first one holds; `ww ask --check astra`; a call that gets the signal TERM while the stand-in is held in the check; and a call with the two signs of Codex's sandbox, as TST-CI sets them.
- **Check.** After each, the folder of the records holds no record file.
- **Runs:** automated, `tests/python/test_asks_record.py`: `test_what_asks_nothing_leaves_no_record`
- **Before the code:** passes already, because nothing is recorded yet. It guards these cases once TST-DE passes.
- **Result:** pass 2026-12-28

#### TST-DH — The labels are in the record

- **Covers:** PRD-BD
- **Action.** `ww ask astra glm --input q.md --out out --role critic --team big-group --about docs/plan.md`, where no setting knows a team `big-group`. Then the same call without the three options, into another folder. Then `ww ask --check astra --role critic`.
- **Check.** The first record has the three labels once, for the call, and both seats belong to it. The second record has three empty labels. The call with `--check` prints what it prints without the option and leaves no record. No call is refused because of the unknown team.
- **Runs:** automated, `tests/python/test_asks_labels.py`: `test_the_labels_are_in_the_record`, `test_a_check_ignores_the_labels`
- **Before the code:** fails: `ww ask` refuses the three options as unknown.
- **Result:** pass 2026-12-28

#### TST-DI — A label never stops a call

- **Covers:** PRD-BD, PRD-BI
- **Action.** One call for each of these labels, and the reference run without a label: `--about ""`; an `--about` of 201 letters; a `--role` of 41 letters; a `--team` with a line end and with a tab; an `--about` whose bytes are not UTF-8; an `--about` that holds a key of the form `sk-` and 190 more letters.
- **Check.** In every call the stand-in was started with the same text as in the reference run, and the exit code, the answer files and the standard output are the same. The record has: no label for the empty one; 200 and 40 characters for the long ones; a space in place of the line end, of the tab and of the bytes that are not UTF-8; and for the last one the text without the key, cut at 200 counted after the key was taken out. For each label that was cut, one line on the error output says so. No other label adds a line.
- **Runs:** automated, `tests/python/test_asks_labels.py`: `test_a_label_never_stops_a_call`, `test_a_long_label_is_cut_and_said`
- **Before the code:** fails: the options do not exist.
- **Result:** pass 2026-12-28

#### TST-DJ — What the record file does not keep

- **Covers:** PRD-BE
- **Start.** The text holds a marker word and a key of a usual form. The input file, the output folder, the answer of the stand-in and the error message of a second stand-in each hold a marker word of their own. `--about` holds a key of the form `ghp_`.
- **Action.** One call with both seats.
- **Check.** None of the five marker words and neither key is in the record file. The field for the size has the number of characters of the text that the stand-in received. The record file, and the folder it lies in, give no right to the group or to others.
- **Runs:** automated, `tests/python/test_asks_kept.py`: `test_the_record_file_keeps_no_text_and_no_name`, `test_only_the_user_reads_the_record`
- **Before the code:** fails: there is no record file to look at.
- **Result:** pass 2026-12-28

#### TST-DK — What a service says is cleaned

- **Covers:** PRD-BE
- **Action.** One call for each reply of the stand-in. It names its model `gpt-x and a whole sentence`; with 300 letters; with a control character in it; with half a character pair that cannot be written as UTF-8. It gives the tokens as `"12"`, as -5, as 1.5, as 0 and as 4096.
- **Check.** The record has `gpt-x` for the first name, the name of `facts.json` with its 100 characters for the second, and no control character and no unwritable character for the others. The tokens are empty for the first three values and are 0 and 4096 for the last two. Every call ends as its reference run does.
- **Runs:** automated, `tests/python/test_asks_kept.py`: `test_a_models_name_from_the_service_is_cut`, `test_tokens_are_whole_numbers_or_empty`
- **Before the code:** fails: there is no record. The call with the unwritable name ends with a traceback today, a fault that cicidi/walter-worker#272 repairs.
- **Result:** pass 2026-12-28

#### TST-DL — Each failure has its phrase

- **Covers:** PRD-BH
- **Action.** One call for each row of the table in PRD-BH except `broken off`. The seat is switched off in `ask.off`; a seat of Codex with `llm.provider: off`; no login; the program is missing, lies in a folder that is not allowed, or cannot be started; the model is unknown, the level is unknown, the version of the tool does not know the model; another point of the check fails; the time limit ends; the call gets TERM while the stand-in is held; another model answers; the answer cannot be written; the service reports a full account; the answer is cut off. The sentence of the service holds a marker word.
- **Check.** The record has exactly the phrase of the row as the reason of the seat, and nothing of the sentence: the marker word is not in it. The full sentence stands in `facts.json`, where there is one, and in the output of the call, as before.
- **Runs:** automated, `tests/python/test_asks_reasons.py`: `test_each_failure_of_the_check_has_its_phrase`, `test_each_failure_while_asking_has_its_phrase`
- **Before the code:** fails: there is no record and no phrase.
- **Result:** pass 2026-12-28

#### TST-DM — The caller, from the marks of one tool

- **Covers:** PRD-BF
- **Action.** One call in each of these environments, which the test builds from the marks of the real tools: a session of Claude Code; a subagent of it; a session of Codex; an agent that Codex started; a session of OpenCode with walter-worker's plugin; a session of OpenCode without it; no marks at all. One more call is started by a script that inherited the marks of a Claude Code session and runs on by itself, in a session of the system of its own.
- **Check.** The record names the tool and the id of the row in PRD-BF: the session itself; for the subagent and for the agent of Codex, the main session; for OpenCode without the plugin and for no marks, nobody; for the script, the session whose marks it inherited. A call without a caller has a record like the others.
- **Runs:** automated, `tests/python/test_asks_caller.py`: `test_the_caller_of_each_row`, `test_a_script_that_runs_on_keeps_its_session`
- **Before the code:** fails: no record names a caller.
- **Result:** pass 2026-12-28

#### TST-DN — The caller, with the marks of two tools or of an ended session

- **Covers:** PRD-BF
- **Action.** Calls with the marks of Claude Code and Codex together; of Claude Code and OpenCode with the plugin; of Claude Code and OpenCode without the plugin; of all three. Then a call with the marks of a Claude Code session whose process has ended, and one whose process still runs.
- **Check.** The caller is the session of Codex where Codex left a mark, else of OpenCode, else of Claude Code. With Claude Code and OpenCode without the plugin there is no caller. The ended session gives no caller; the running one is the caller. With the marks of an OpenCode whose process has ended, the session of Claude Code is the caller.
- **Runs:** automated, `tests/python/test_asks_caller.py`: `test_the_order_of_the_tools`, `test_an_ended_session_is_no_caller`
- **Before the code:** fails, as TST-DM.
- **Result:** pass 2026-12-28

#### TST-DO — Calls at the same time, and the id of the caller stays

- **Covers:** PRD-BF
- **Action.** Three calls with the marks of one session are started at once into three folders, with held stand-ins. The test lets them end one by one.
- **Check.** There are three record files with three ids, all with the same caller. The caller in each file is the same at its first and at its last writing.
- **Runs:** automated, `tests/python/test_asks_record.py`: `test_calls_at_once_are_separate_records`
- **Before the code:** fails: there are no records.
- **Result:** pass 2026-12-28

#### TST-DP — A record that cannot be written disturbs nothing

- **Covers:** PRD-BI
- **Action.** A call with three seats, one of them held until the trouble has happened, and its reference run. The trouble is one of these: the folder of the records is read-only; in its place lies a file; each writing ends with "no space left"; the writing raises an error that is none of the operating system; the lock that tells whether the call lives (ARD-BB, point 2) cannot be had; that lock is given to everybody who asks (ARD-BC, point 3); the database is locked by another process for as long as the call runs; the database is a file of random bytes.
- **Check.** In each case the exit code, the answer files, `facts.json` and the standard output are those of the reference run, and the held seat ends with its answer. For the troubles of the record, the error output has exactly one more line, which says that the call is not recorded and why. For the two troubles of the database it has none, and the record file is there.
- **Runs:** automated, `tests/python/test_asks_never_disturbs.py`: `test_a_record_that_cannot_be_written_changes_nothing`, `test_an_error_of_another_kind_stops_no_seat`, `test_the_call_never_needs_the_database`
- **Before the code:** fails: no line says that the call is not recorded, and the troubles cannot be set up without the code that writes.
- **Result:** pass 2026-12-28

#### TST-DQ — A record that hangs holds nothing up

- **Covers:** PRD-BI
- **Action.** A call with two seats in which every writing of the record hangs for a minute, and its reference run. The test takes the time at which the last answer file and the finished `facts.json` are there, and the time at which the command ends.
- **Check.** The answers and `facts.json` are there at most 0.5 seconds later than in the reference run. The command ends at most 1.5 seconds later than in the reference run, with the same exit code, also when the signal TERM comes in that last second.
- **Runs:** automated, `tests/python/test_asks_never_disturbs.py`: `test_a_record_that_hangs_holds_nothing_up`
- **Before the code:** fails: the writing that the test makes hang does not exist.
- **Result:** pass 2026-12-28

#### TST-DR — Nobody sees half a record

- **Covers:** PRD-BI
- **Action.** While a call with five seats runs and its stand-ins end one after the other, a second process reads every file in the folder of the records as fast as it can, 2000 times.
- **Check.** Every reading of a record file gives a whole record with five seats. No reading gives a part of one or an empty file.
- **Runs:** automated, `tests/python/test_asks_record.py`: `test_nobody_sees_half_a_record`
- **Before the code:** fails: there is no record file.
- **Result:** pass 2026-12-28

#### TST-DS — When only a later writing fails

- **Covers:** PRD-BI
- **Action.** A call with two seats. The first writing of the record works; every later one fails.
- **Check.** The result of the call is that of the reference run, and `facts.json` says that both seats are done. The record file still says that both run. The line that the call is not recorded stands once on the error output. What a reader makes of this record after the call is judged in TST-EA.
- **Runs:** automated, `tests/python/test_asks_never_disturbs.py`: `test_a_later_writing_that_fails_leaves_the_last_state`
- **Before the code:** fails: there is no record file.
- **Result:** pass 2026-12-28

#### TST-DT — The form for Codex takes the labels

- **Covers:** PRD-BD
- **Action.** `ww ask --from-codex` with a call that the rule of PRD-BC allows, and with `--role`, `--team` and `--about`.
- **Check.** The call is not refused because of the labels, and its record has them.
- **Runs:** automated, `tests/python/test_ask_from_codex.py`: `test_the_allowed_form_takes_the_labels`. It runs with whichever of IMPL-AP and IMPL-AN is built later.
- **Before the code:** fails: neither the form nor the options exist.
- **Result:** pass 2026-12-28; again 2027-01-02, on the rule as merged

### IMPL-AQ — The session of OpenCode

#### TST-DU — A command of OpenCode knows its main session

- **Covers:** PRD-BF
- **Start.** The installed OpenCode, a home folder of its own, the stand-in service on the machine, and stand-in seats. Once with walter-worker's plugin and once without.
- **Action.** The service makes the main session run `ww ask`, and then makes an agent that the session started run it.
- **Check.** With the plugin, both records name OpenCode and the id of the main session. Without it, both have no caller. The time that the plugin adds to the first and to a later command is written down and not judged. The plugin's tests for its other hooks pass as before.
- **Runs:** installed tool, by hand: `python scripts/try_ask_tools.py`, with the version of OpenCode in the result. The plugin's own part is automated in `tests/hooks/opencode-rules.bats`: `a command knows the session the user talks to, also in a subagent, for ww ask`.
- **Before the code:** fails: the plugin gives a command no id.
- **Result:** in part 2027-01-02, OpenCode 1.19.5, `opencode run`. The records and the plugin's other tests pass. The time for the first command is in the design, DSGN-AD; the time for a later command of the same session was not written down, because each session of the trial ran one command only, and a second trial with two commands did not end within 240 seconds on 2027-01-02 (the `/tmp` of the machine had almost no free inodes then). It was run with a trial script outside the repository, because `try_ask_tools.py` does not do this case yet. The test in `tests/hooks/` failed before the code with an environment without the id.

### IMPL-AR — The table, the import and `ww session asked`

#### TST-DV — The import stores each seat once

- **Covers:** PRD-BJ
- **Start.** Three record files: a call of a stored session, one of a session that the database does not have, and one without a caller. A second database comes from before this part and has no table `asks`.
- **Action.** The import runs, runs again, and then `ww analytics repair` runs. The import also runs on the older database.
- **Check.** After the first import each asked seat is one row. The second import and the repair change no row and add none. The seats of the unknown session and of the call without a caller are stored too. The older database has the table and the rows afterwards.
- **Runs:** automated, `tests/python/test_asks_import.py`: `test_each_seat_is_one_row`, `test_a_second_import_and_a_repair_change_nothing`, `test_an_older_database_gets_the_table`
- **Before the code:** fails: there is no table.
- **Result:** pass 2026-12-28

#### TST-DW — What the database does not keep

- **Covers:** PRD-BE
- **Start.** The call of TST-DJ, imported.
- **Check.** None of the five marker words and neither key is in a row of the table `asks`. The rows have the size of the text and the fields that PRD-BE lists.
- **Runs:** automated, `tests/python/test_asks_kept.py`: `test_the_rows_keep_no_text_and_no_name`
- **Before the code:** fails: there is no table.
- **Result:** pass 2026-12-28

#### TST-DX — Files go after 48 hours, and not before

- **Covers:** PRD-BJ
- **Start.** By the clock of the test: a call that began 49 hours ago and has ended; one of 47 hours that has ended; one of 49 hours whose seat is held and still runs. Also what a failed writing left behind and a record file of random bytes, each once 49 and once 47 hours old.
- **Action.** The import runs.
- **Check.** The file of the first call is gone and its seats are stored. The files of the second and third call are there. The two leftovers of 49 hours are gone, those of 47 hours are there. The import ends without an error and stores the good records in spite of the unreadable ones.
- **Runs:** automated, `tests/python/test_asks_import.py`: `test_a_file_goes_after_48_hours_when_it_is_stored`, `test_a_running_call_keeps_its_file`, `test_what_cannot_be_read_stops_no_import`
- **Before the code:** fails: nothing removes a file.
- **Result:** pass 2026-12-28

#### TST-DY — A seat that has ended never goes back to running

- **Covers:** PRD-BJ
- **Action.** The test reads a record file while its seat runs and keeps that state. The seat ends and an import stores it as done. Then the test hands the kept, older state to the import. In a second run, two imports are started at the same moment on twenty record files, ten times.
- **Check.** The row stays done, with its end and its seconds. After the two imports at once, each seat is one row with the state of its file.
- **Runs:** automated, `tests/python/test_asks_import.py`: `test_an_older_state_does_not_undo_a_newer_one`, `test_two_imports_at_once`
- **Before the code:** fails: there is no import.
- **Result:** pass 2026-12-28

#### TST-DZ — A running row whose file is gone

- **Covers:** PRD-BJ
- **Start.** A call whose seat is held was imported as running. A second call runs beside it and keeps its file.
- **Action.** The test ends the first call with KILL and deletes its record file. The import runs. In a second run a call begins and is stored after the import has made its list of files.
- **Check.** The row of the first call is failed with `broken off`. The row of the second call still says running, and so does that of the call that is not on the list.
- **Runs:** automated, `tests/python/test_asks_import.py`: `test_a_running_row_without_a_file_is_broken_off`, `test_a_call_that_began_after_the_list`
- **Before the code:** fails: there is no import.
- **Result:** pass 2026-12-28

#### TST-EA — A killed call is shown as broken off, and only shown

- **Covers:** PRD-BH
- **Start.** A call with two held seats, whose stand-in programs run on by themselves.
- **Action.** The call gets the signal KILL. The test then asks for what the two surfaces show, without an import. Before it asks a second time, it puts a stand-in in place of the system's answers, so that the process number of the call seems to belong to a living process. It asks the same for the call of TST-DS after its end.
- **Check.** Both seats are shown as failed with `broken off`, at the first asking after KILL, while the two stand-in programs still run, and also when the number seems to belong to a living process. The record file has the same bytes before and after the askings. The call of TST-DS is shown as broken off too, while its `facts.json` says done.
- **Runs:** automated, `tests/python/test_asks_broken_off.py`: `test_a_killed_call_is_shown_as_broken_off`, `test_showing_writes_nothing`, `test_a_process_with_the_old_number_is_not_the_call`
- **Before the code:** fails: nothing shows an asked seat.
- **Result:** pass 2026-12-28

#### TST-EB — The import writes when a broken-off call was found

- **Covers:** PRD-BH, PRD-BJ
- **Start.** The killed call of TST-EA.
- **Action.** The import runs with a clock of the test that stands three days after the call began. Then `ww session asked` and `ww session asked --json` print.
- **Check.** Both seats are failed with `broken off` in the record and in the table. `found` is the time of that import. `ended` and `seconds` are empty. The text output says `found on` and that time for these seats, and gives no end.
- **Runs:** automated, `tests/python/test_asks_broken_off.py`: `test_the_import_writes_when_it_was_found`, `test_no_end_and_no_seconds_for_a_broken_off_seat`
- **Before the code:** fails: there is no import and no command.
- **Result:** pass 2026-12-28

#### TST-EC — A call that lives is never broken off

- **Covers:** PRD-BH
- **Action.** While a call with a held seat runs for five seconds, the test asks twenty times for what the surfaces show and runs the import five times, twice of them two imports at once.
- **Check.** The seat is running in every answer and in the table. No import changes the record file. When the seat is let go, it becomes done everywhere.
- **Runs:** automated, `tests/python/test_asks_broken_off.py`: `test_a_living_call_is_never_broken_off`
- **Before the code:** fails: nothing shows a seat and nothing imports.
- **Result:** pass 2026-12-28

#### TST-ED — `ww session asked` prints what was asked

- **Covers:** PRD-BL
- **Start.** Imported or not yet imported: two calls of one session with labels, one call of another session, one call without a caller, and one call whose seat is still held.
- **Action.** `ww session asked`, the same with `--json`, with the whole id of the first session, and with its first 8 characters.
- **Check.** Without a session, every asked seat is one line, the newest call first, the call without a caller and the running one among them. With the session, in both forms of its id, only its two calls are printed. `--json` gives a list in which every object has exactly the fields that PRD-BL names, with `null` for what is not known, the times in the form `2026-12-28T14:15:02Z`, and `state` as one of `running`, `done` and `failed`. A line of text names the role, the model, the time and the tokens.
- **Runs:** automated, `tests/python/test_session_asked.py`: `test_every_asked_seat_is_printed`, `test_the_calls_of_one_session`, `test_the_fields_of_the_data`
- **Before the code:** fails: there is no command `ww session asked`.
- **Result:** pass 2026-12-28

#### TST-EE — `ww session asked`: nothing to print, an unknown session, a broken database

- **Covers:** PRD-BL
- **Action.** The command with an empty database and no record. With a session that the database has and that asked nothing. With an id that neither the stored sessions nor the stored calls have, once as 8 characters and once as a whole id. With 7 characters of a stored id, and with 8 that fit two sessions. With the id of a session that is not stored yet and has one record file. With a database that cannot be read, and with one that cannot be written.
- **Check.** Nothing to print: a sentence that says so and code 0, and `[]` with `--json`. The unknown id: code 2 in both forms, as for the short one and the one that fits two. The session that is not stored yet: its call is printed. The database that cannot be read or written: code 1 and a sentence that says so.
- **Runs:** automated, `tests/python/test_session_asked.py`: `test_nothing_to_print`, `test_an_unknown_session_is_refused`, `test_a_session_that_is_not_stored_yet`, `test_a_database_that_cannot_be_used`
- **Before the code:** fails: there is no command.
- **Result:** pass 2026-12-28

#### TST-EX — A bad file, and an end that is written meanwhile

- **Covers:** PRD-BH, PRD-BI, PRD-BJ
- **Start.** Beside a good record and one that is due to be removed, one bad thing at a time, 2 hours and 49 hours old: a name with a 13th month; a folder, a pipe or a link to nothing with the name of a record; a folder, a pipe or a link to nothing with the name of a lock; a record with a number too large for the database, a negative one, a text for a number, a number for a text, or a time that is none. Then a running record whose call writes its end after a reader read it and before that reader looks at the lock.
- **Action.** The dashboard, the import and `ww session asked` read the folder. A call is made with a folder that is open to others.
- **Check.** Each reader ends without an error and does not hang, and gives the good record; the one that is due is stored and removed. No control character of a record is printed. The end that was written meanwhile is shown, stands on the card and is stored, and the seat is never broken off. The folder has mode 0700. The seat of a record whose lock is no plain file is stored as broken off, and nothing is made where the link leads. A lock that cannot be looked at stops no reader, and its seat stays running.
- **Runs:** automated, `tests/python/test_asks_bad_files.py`
- **Before the code:** 32 of its 41 tests fail. Of the tests for a lock that is no file, those for a folder and for a link failed before 2027-01-02: for a folder the import left the seat running, and through a link it made a file where the link led. Those for the end that is written meanwhile pass and guard: each fails when its second reading is taken out.
- **Result:** pass 2026-12-28

### IMPL-AS — `ww session asked-note`

#### TST-EF — Adding what came of an answer

- **Covers:** PRD-BK
- **Start.** An imported call whose seat `astra` is done, and the broken-off seat of TST-EB.
- **Action.** `ww session asked-note CALL astra --points 7`; then `--accepted 3`; then `--chosen`; then `--points 9`; then `--not-chosen`. The commands run in an environment without the marks of any tool. One note with `--points 2` goes to the broken-off seat. Then an import and `ww analytics repair` run.
- **Check.** After each command, `ww session asked --json` gives the new value and leaves the two others as they were. At the end `astra` has 9, 3 and not chosen, as text and as data, also after the import and the repair. The broken-off seat has its 2.
- **Runs:** automated, `tests/python/test_session_asked.py`: `test_a_note_replaces_one_value_and_keeps_the_others`, `test_notes_stay_after_import_and_repair`, `test_a_broken_off_seat_takes_a_note`
- **Before the code:** fails: there is no command `ww session asked-note`.
- **Result:** pass 2026-12-28

#### TST-EG — What `ww session asked-note` refuses

- **Covers:** PRD-BK
- **Start.** `astra` is done and has 5 points and 2 accepted. `glm` failed with `not logged in`. `opus` still runs.
- **Action.** One command for each: an id of a call that does not exist; the last six characters of the real id; a seat that the call did not ask; `opus`; `glm`; `--points -1`; `--points 4 --accepted 5`; `--accepted 6` alone; `--points 1` alone; no option at all. `--chosen --not-chosen` together is no refusal: the last one counts. Then, with a database that cannot be written, `--points 3`.
- **Check.** Each of the first ten ends with code 2 and a reason, and the stored values of every seat are those from before. The last ends with code 1 and a sentence that says so.
- **Runs:** automated, `tests/python/test_session_asked.py`: `test_each_refusal_stores_nothing`, `test_a_database_that_cannot_be_used`
- **Before the code:** fails: there is no command.
- **Result:** pass 2026-12-28

#### TST-EH — Where the two commands work

- **Covers:** PRD-BK, PRD-BL
- **Start.** walter-worker's folder in the home of the test is read-only, as it is for a command inside a sandbox.
- **Action.** `ww session asked` and `ww session asked-note CALL astra --points 1`. When the rule for Codex of PRD-BC is built, the test also reads the file of rules that `ww setup` writes.
- **Check.** Both commands end with code 1 and say that they cannot write there. The file of rules names `ww ask` and no command of this part.
- **Runs:** automated, `tests/python/test_session_asked.py`: `test_both_commands_need_to_write`; `tests/python/test_ask_from_codex.py`: `test_the_rule_names_no_command_of_the_record`
- **Before the code:** fails: there are no commands. The second test waits for IMPL-AN.
- **Result:** pass 2026-12-28; again 2027-01-02, on the rule as merged

### IMPL-AT — The lines on the web page

#### TST-EI — Which calls reach which card, and what reaches none

- **Covers:** PRD-BG
- **Start.** Two sessions with a card, one of them waiting for the owner. Calls of the first session, one with an `--about` that holds a marker word; a call without a caller; a call of a session that has no card; and, by the clock of the test, a call of the first session that began 49 hours ago.
- **Action.** The test asks for what the page gets, once with these records and once with an empty folder of records. In a second run it starts a call with a held stand-in and asks again two seconds after the stand-in was started with the text, and two seconds after it let the stand-in end. In a third run no seat passes the check.
- **Check.** Only the first session has asked seats, and only those of the calls younger than 48 hours. The marker word of `--about` is nowhere in what the page gets. No session was added for an asked model. The state of each session and the number of waiting sessions are the same with and without the records. In the second run the seat is there as running at the first asking and as done at the other. In the third run the failed seats are there two seconds after the call ended. With the 8 seconds of TST-EJ this keeps the 10 seconds of PRD-BG.
- **Runs:** automated, `tests/python/test_live_asks.py`: `test_the_seats_stand_with_their_caller`, `test_about_never_reaches_the_page`, `test_the_record_changes_no_state`, `test_a_seat_is_there_within_two_seconds`, `test_a_call_that_no_seat_passes_is_there`, `test_a_broken_off_seat_keeps_the_moment_it_was_first_seen_so`, `test_a_file_is_read_again_only_when_it_is_another_one`, `test_a_card_gets_only_what_it_shows`
- **Before the code:** fails: a session has no asked seats.
- **Result:** pass 2026-12-28

#### TST-EJ — A line on the page, and how it changes

- **Covers:** PRD-BG
- **Start.** The page with one session that asked one seat of Codex in the role `critic`, running since 130 seconds.
- **Action.** The test reads the line, waits three seconds and reads again. The prepared data then says done after 185 seconds; in a second run, failed with `not logged in`. In a third run four calls of one seat each run at once on an open card.
- **Check.** The line reads `codex gpt-6.3-astra · critic · 2m 10s`, and three seconds later its time is three seconds more, while the card is still the same element of the page. Within 8 seconds after the data changed, without a reload by the test, the line reads `codex gpt-6.3-astra · critic · done in 3m 05s`, or `… · failed: not logged in`. The four calls are four lines. A seat without a role has a line without the middle part.
- **Runs:** browser, `tests/browser/test_asked_lines.py`: `test_a_running_line_counts`, `test_a_line_changes_by_itself`, `test_four_calls_at_once`
- **Before the code:** fails: the page draws no such line.
- **Result:** pass 2026-12-28

#### TST-EK — Which seats have a line of their own

- **Covers:** PRD-BG
- **Start.** Prepared sessions, by the clock of the test. A: four running seats and ten that were done within the last hour. B: one running, one failed 20 minutes ago, one failed 2 hours ago, one done 2 hours ago. C: one seat done 10 minutes ago. D: fifteen seats of calls of the last 48 hours. E: a seat that was broken off 3 hours ago and found 10 minutes ago. F: no asked seat.
- **Action.** Each card is read folded, folded while its session waits for the owner, and open.
- **Check.** Folded, A has three lines of running seats and a fourth that reads `asked models: 1 more running, 10 done`. Waiting, A has the one line `asked models: 4 running, 10 done`. Folded, B has a line for the running seat and for the one that failed 20 minutes ago, and nothing of the two seats of 2 hours ago. Folded, C has only a last line with `1 done`. Open, D has twelve lines and a last line that counts the other three; the done seats have lines there. E has a line on the folded card. On every card running seats stand before failed ones and those before done ones, and within a group the newest call stands first. F looks as it does today.
- **Runs:** browser, `tests/browser/test_asked_lines.py`: `test_a_folded_card_has_at_most_four_lines`, `test_a_waiting_card_has_one_line`, `test_an_open_card_has_at_most_twelve`, `test_the_order_of_the_lines`
- **Before the code:** fails: the page draws no lines. The check of F passes today and guards.
- **Result:** pass 2026-12-28

#### TST-EL — The place of the lines, their texts and their colors

- **Covers:** PRD-BG
- **Start.** A session that does something now and has a status block, with two seats of the same tool and model at two levels, a role of 40 characters that holds `<b>` and an escape character, and a model with a name of 60 letters. The window of the browser is as narrow as the page allows.
- **Action.** The folded and the open card are read.
- **Check.** The lines stand after what the session does now and before its status block. The two seats give two equal lines. No line holds the level, a number of tokens, the short name of a seat or the label `--about`. The role is shown as text: the page has no bold element from it and no escape character. In the narrow window the state of each line is visible whole. Running, done and failed lines have the colors that a working session, a ready session and an error have on the page.
- **Runs:** browser, `tests/browser/test_asked_lines.py`: `test_the_lines_stand_before_the_status_block`, `test_a_role_is_shown_as_text`, `test_the_state_is_never_cut_on_the_page`
- **Before the code:** fails: there are no lines.
- **Result:** pass 2026-12-28

#### TST-EM — The sample page of the web

- **Covers:** PRD-BG
- **Action.** The test opens the sample page.
- **Check.** It has a session with one asked model, and a session that waits for the owner with four asked models of which one failed. The waiting one shows the one line with the numbers.
- **Runs:** browser, `tests/browser/test_look_page.py`: `test_the_samples_with_asked_models`
- **Before the code:** fails: the sample page has no such sessions.
- **Result:** pass 2026-12-28

### IMPL-AU — The lines in the terminal

#### TST-EN — The same lines in `ww dashboard`

- **Covers:** PRD-BG
- **Start.** The sessions A to F of TST-EK and the session of TST-EJ, given to the terminal dashboard.
- **Action.** Each card is read folded, folded and waiting, and open. The running line is read twice, two seconds apart.
- **Check.** Every check of TST-EK holds in the terminal, with the same texts of the lines. The time of the running line counts on. The three states have the colors that working, ready and an error have in the terminal.
- **Runs:** automated, `tests/tui/test_asked_lines_terminal.py`: `test_the_terminal_has_the_lines_of_the_page`, `test_the_colors_of_the_states`, `test_a_running_line_counts`
- **Before the code:** fails: the terminal draws no lines.
- **Result:** pass 2026-12-28

#### TST-EO — A narrow card in the terminal, and a waiting card in 24 lines

- **Covers:** PRD-BG
- **Start.** A seat of OpenCode with a model of 60 letters, a role of 40 characters and the state failed with `another model answered`. A folded card that waits, with a question, three answers and four running seats.
- **Action.** The first card is drawn in the narrowest card of the terminal, and then in widths that grow by one cell. The second is drawn in a window of 24 lines.
- **Check.** At every width the line ends with the whole state. As the card gets narrower, the model is cut first, then the role, then the tool. In the narrowest card, when even the state does not fit, the reason is cut and `failed` stays. No line holds an escape character from the role. The waiting card shows its question, all three answers and the one line of asked models.
- **Runs:** automated, `tests/tui/test_asked_lines_terminal.py`: `test_the_state_is_never_cut`, `test_what_is_cut_first`, `test_a_waiting_card_keeps_its_answers_in_sight`
- **Before the code:** fails: the terminal draws no lines.
- **Result:** pass 2026-12-28

#### TST-EP — The sample page of the terminal

- **Covers:** PRD-BG
- **Action.** The test draws `ww dashboard look`.
- **Check.** It has the two sessions of TST-EM, drawn as there.
- **Runs:** automated, `tests/tui/test_look.py`: `test_the_samples_with_asked_models`
- **Before the code:** fails: the sample has no such sessions.
- **Result:** pass 2026-12-28

### IMPL-AV — Real sessions

These cases run after the installed program and the running dashboard were brought up to date. Each result names the day and the versions of the tools.

#### TST-EQ — A real session of Claude Code

- **Covers:** PRD-BD, PRD-BF, PRD-BG, PRD-BL
- **Steps.** In a session of Claude Code with a card, ask it to send one short text to two seats, one of which is switched off, with `--role critic`, in the background. Look at its folded and its open card on the web page and in `ww dashboard` while the seat runs and after it ended. Let a subagent of the session make one more call. If a teammate in a pane of its own is at hand, let it make one too. Let a hook of the session make one call with a stand-in seat. Then run `ww session asked` with the id of the session.
- **Check.** The running seat stands on the card on both surfaces within 10 seconds after the text was sent, and the switched-off seat as `failed: switched off`. The line changes to done by itself. The subagent's call stands on the card of the main session, the teammate's on its own. The command prints each seat with its role, model, time and tokens. Who is the caller of the hook's call is written down and not judged.
- **Runs:** real call, by hand
- **Result:** not run

#### TST-ER — A real session of Codex at which a person sits

- **Covers:** PRD-BF, PRD-BG, PRD-BK, PRD-BL
- **Steps.** In an interactive session of Codex with a card, do the same as in TST-EQ with one short text and two seats; allow the command when Codex asks. Let an agent that the session started make one call. Then let the session run `ww session asked-note` for the seat that answered, and `ww session asked`.
- **Check.** The id of the caller in the record is the id of the session's card, and the lines stand on that card on both surfaces. The agent's call stands on the same card. For the two commands Codex asks the person, or the command fails inside the sandbox with code 1; which of the two happened is written down. After the person allowed it, the note is printed.
- **Runs:** real call, by hand. It is paid with the OpenAI key: three calls at most, each with one sentence (ARD-AT).
- **Result:** not run

#### TST-ES — A killed call on the card

- **Covers:** PRD-BG, PRD-BH
- **Steps.** In the session of TST-EQ, start a call with a stand-in seat that waits, or with a seat of Claude Code, never with the paid key. End the process of `ww ask` with KILL. Look at the card on both surfaces, then run `ww session asked`.
- **Check.** Within 10 seconds both surfaces show the seat as `failed: broken off`. The command prints it with `found on` and no end.
- **Runs:** real call, by hand
- **Result:** not run

#### TST-ET — A session of OpenCode on the Live page

- **Covers:** PRD-BF, PRD-BG
- **Steps.** When the Live page shows sessions of OpenCode (cicidi/walter-worker#273, R4): do the same as in TST-EQ in a session of OpenCode with the plugin.
- **Check.** As in TST-EQ. Until the Live page shows such sessions, the case is not run, and that is written into cicidi/walter-worker#273.
- **Runs:** real call, by hand
- **Result:** not run

#### TST-EU — The owner looks at both sample pages

- **Covers:** PRD-BG
- **Steps.** The owner opens the sample page of the web and `ww dashboard look`, before the pull request of IMPL-AT is opened (QUES-AD).
- **Check.** The owner says whether the lines of one asked model and of four are what the owner wants to see at first glance, above all that a done seat has no line of its own on a folded card. What the owner changes becomes a decision, and the cases TST-EK and TST-EN follow it.
- **Runs:** by hand, the owner
- **Result:** not run

#### TST-EV — The lock on a Mac

- **Covers:** PRD-BH
- **Steps.** On a Mac, run the automated cases TST-EA and TST-EC.
- **Check.** Both pass. When no Mac was at hand before the first pull request, the result says so, and the design says that it was tried on Linux only.
- **Runs:** by hand: `pytest tests/python/test_asks_broken_off.py` on macOS
- **Result:** not run

## Test Execution Order

The order follows the tasks of the [implementation plan](../impl-plan/walter-worker-swarm-impl-plan-03-call-record.md). In each task the tests are written first and seen to fail for the reason that the line **Before the code** names.

1. With IMPL-AP: TST-DE to TST-DS. TST-DT runs with IMPL-AP or with IMPL-AN of the part on asking other models, whichever is built later.
2. With IMPL-AQ, beside the first step: TST-DU, by hand, and again after an update of OpenCode.
3. With IMPL-AR, in the same pull request as IMPL-AP: TST-DV to TST-EE. TST-EV runs on a Mac before that pull request is opened.
4. With IMPL-AS: TST-EF, TST-EG and TST-EH.
5. With IMPL-AT, after cicidi/walter-worker#275 is merged: TST-EI to TST-EM, and then TST-EU with the owner.
6. With IMPL-AU: TST-EN, TST-EO and TST-EP.
7. With IMPL-AV, when everything before it has passed: TST-EQ, TST-ES, then TST-ER, which costs money and runs once. TST-ET runs when cicidi/walter-worker#273 allows it.

The automated and the browser cases run again with every change of the code.

## Expected Pass Threshold

Every automated and every browser case passes, on both surfaces where a case names both, and the full `pytest` run and `ruff check` pass. The cases of the part on asking other models pass as before, changed only for the field `call` in `facts.json`.

TST-DU, TST-EQ, TST-ER and TST-ES have been run once and pass before cicidi/walter-worker#277 is called done. TST-EU has the owner's word. TST-EV passes or says that no Mac was at hand. TST-ET does not count until the Live page shows sessions of OpenCode.

A point that a case writes down without judging it never fails the case. No case may be made to pass by asking a model a second time.

## Traceability

| Requirement | Cases |
|---|---|
| PRD-BD | TST-DE, TST-DF, TST-DG, TST-DH, TST-DI, TST-DT, TST-EQ |
| PRD-BE | TST-DE, TST-DJ, TST-DK, TST-DW |
| PRD-BF | TST-DM, TST-DN, TST-DO, TST-DU, TST-EQ, TST-ER, TST-ET |
| PRD-BG | TST-EI, TST-EJ, TST-EK, TST-EL, TST-EM, TST-EN, TST-EO, TST-EP, TST-EQ, TST-ER, TST-ES, TST-ET, TST-EU |
| PRD-BH | TST-DL, TST-EA, TST-EB, TST-EC, TST-ES, TST-EV, TST-EX |
| PRD-BI | TST-DI, TST-DP, TST-DQ, TST-DR, TST-DS, TST-EX |
| PRD-BJ | TST-DV, TST-DX, TST-DY, TST-DZ, TST-EB, TST-EX |
| PRD-BK | TST-EF, TST-EG, TST-EH, TST-ER |
| PRD-BL | TST-ED, TST-EE, TST-EH, TST-EQ, TST-ER |

## What the requirements left open

The eleven points that version 0.1.0 listed here are answered in [ARD-BC](../decision-history/walter-worker-swarm-decision-history.md#ard-bc), in the PRD part 0.3.0 and in the design. One is still unknown: what a hook of Claude Code has in its environment. TST-EQ writes it down.

The exact form of a line of `ww session asked` stays open on purpose. TST-ED checks what it names; a program reads `--json`.

Not covered by a program, because no program can show it here:

- What the real tools put into the environment of a command, and whether the id on a card is the id in the record: TST-DU, TST-EQ and TST-ER show it by hand.
- That Codex asks the person before a command of this part runs outside its sandbox. On the owner's machine that sandbox does not start, so TST-ER can only write down what happened there.
- What the owner wants to see at first glance: TST-EU.
- The lock on macOS, until TST-EV was run there.
- A machine that stops. TST-EA and TST-EB stand for it with the signal KILL.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | TST-DE to TST-EV for PRD-BD to PRD-BL, written before the code from the PRD part 0.2.0 and the decisions ARD-AZ, ARD-BA and ARD-BB; not reviewed |
| 0.2.0 | 2026-12-28 | The answers of ARD-BC: TST-DK, TST-DN, TST-DP, TST-DQ, TST-DZ, TST-EE and TST-EG say more; the open points are closed |
| 0.3.0 | 2026-12-28 | TST-DE to TST-EH without TST-DT and TST-DU: run and passed; the reference run is in the same home folder; TST-EG: the name of a test |
| 0.4.0 | 2026-12-28 | TST-EI to TST-EP: run and passed; TST-EI has four more tests; the file of TST-EN and TST-EO has another name, because pytest takes no two test files of one name |
| 0.5.0 | 2026-12-28 | After the review of the code: TST-EX is new; TST-EI: a card gets only what it shows; TST-EG: a number that is too large; the samples of TST-EM and TST-EP do not depend on how long the run takes |
| 0.6.0 | 2026-12-28 | TST-DT and the second part of TST-EH: run and passed, because the rule for Codex is built |
| 0.7.0 | 2027-01-02 | TST-DU: run and passed; TST-EX: a link in place of the lock, and the import closes such a seat; TST-DT and TST-EH run again on the rule as merged (cicidi/walter-worker#432, #459) and passed |
| 0.7.1 | 2027-01-02 | TST-DU: passed in part, because the time for a later command was not written down; TST-EX: a lock that cannot be looked at costs only itself |
