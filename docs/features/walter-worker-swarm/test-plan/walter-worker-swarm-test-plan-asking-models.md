---
feature: walter-worker-swarm
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# walter-worker Swarm — Test Plan: asking other models

This is a part of the [test plan](walter-worker-swarm-test-plan.md). It holds the cases for the commands `ww ask`, `ww models` and `ww team show`, which are the requirements PRD-AL to PRD-AX and PRD-BC of the [PRD part on asking models](../prd/walter-worker-swarm-prd-asking-models.md).

The model `claude-fable-5-2` wrote this page on 2026-12-28. It read that PRD part, the decisions ARD-AI to ARD-AU and ARD-AX of the [decision history](../decision-history/walter-worker-swarm-decision-history.md) and the issue cicidi/walter-worker#272. It did not read the design, the implementation plan or the code, as [ARD-AP](../decision-history/walter-worker-swarm-decision-history.md#ard-ap) asks. So a case says what must be seen, not how the code is arranged. The session that builds the feature answered the points that this page had found open, in version 0.2.0. Nobody else has reviewed it.

These words are used throughout:

- A **tool** is one of the three programs through which a model is reached: Claude Code (`claude`), Codex (`codex`) and OpenCode (`opencode`).
- A **provider** is the service that a tool sends the text to, such as `openai` or `deepseek`.
- A **level** is how much effort a model spends before it answers, such as `low` or `high`.
- A **seat** is a tool, a model and a level under a short name, such as `astra`. Five seats come with walter-worker: `opus`, `fable`, `astra`, `deepseek` and `glm`.
- The **check** is what `ww ask` does for every seat before it sends any text.
- The **list of models** is the file in which walter-worker keeps which models exist.
- The **catalog** is the user's list of projects that walter-worker knows.
- A **refusal** is a call that ends with code 2, with the reason on the error output and nothing on the standard output.
- A **stand-in program** is a small program of the test that carries the name of a tool. It writes down its arguments, its environment, its standard input and its working folder, and it replies as the case prepares. That written note is its **record**. A reply has the form of the real tool's output, taken once from the real tool.
- The **stand-in list service** is a service of the test on the machine itself. It gives the list of models in place of models.dev, where the real list comes from (ARD-AR, point 10).
- A **marker word** is an invented word that stands in one place only. When it turns up somewhere else, that shows how it got there. A **marker file** is a file that a planted program writes when it runs.
- The **trial script** is the script of the repository that PRD-AO asks for. It starts the installed tools and leads them to a service on the machine itself.

A case is of one of four kinds:

| Kind | What runs | Cost |
|---|---|---|
| Automated | `pytest` with stand-in programs and the stand-in list service. It needs no tool, no login and no network | None |
| Installed tool | The trial script, started by hand: the installed tools with a service on the machine | None |
| Real call | The installed tools with their real services | Money, or part of a plan |
| By hand | A person runs commands and reads what they print | None |

Each automated case names the functions that carry it out. TST-CV to TST-DD belong to the rule for Codex, which is not built yet; their files are proposals.

## Test Cases

### Automated

Unless a case says otherwise, an automated case starts like this. The test has a home folder of its own with an empty settings file of the user. The list of models is one day old and holds the models of the five seats. A stand-in program for each tool stands in a folder in which no session writes; it is logged in and knows those models with the levels `low`, `medium` and `high`. The catalog holds one project. The file `q.md` holds one ordinary sentence, and the folder `out` does not exist.

A stand-in program is **started with the text** when it is started to send the text. The check starts the programs too, but only to ask them questions.

#### TST-BA — A wrong call is refused before anything happens

- **Covers:** PRD-AL, PRD-AM
- **Start.** As above.
- **Action.** `ww ask` is called once for each of these mistakes. An unknown option. `--minutes` with 0, with -3, with 1.5, with `abc`, with 1441 and with a number of 20 digits. `--json` without `--check`. No `--out`. No `--input`. An input file that is missing, that is a folder, that is empty, that holds only spaces and line ends (also read with `--input -`), or that is not UTF-8: one byte `0xFF`, a file in UTF-16, and a file cut in the middle of a Chinese character. An output folder that is a file, that is read-only, or whose parent is read-only. An output folder that already holds `facts.json`, or `astra.md` as a file, or `astra.md` as a link that leads nowhere. The names `astra astra`; the names `astra Astra` with a seat `Astra` in the settings; the model `deepseek/deepseek-v4-pro` beside a seat named `deepseek-deepseek-v4-pro`. The names `mistral` and `astra@low`.
- **Check.** Each call ends with code 2. Its standard output is empty and its error output names the mistake; for `mistral` and `astra@low` it lists the seats. No stand-in program was started with the text. No folder was made, and a folder that was there holds what it held before.
- **Runs:** automated, `tests/python/test_ask_call.py`: `test_a_wrong_call_is_refused_before_anything_happens`, `test_a_text_that_is_none_is_refused`, `test_an_output_folder_that_cannot_be_written_is_refused`, `test_a_folder_that_holds_a_file_of_the_call_is_refused`; `tests/python/test_ask_run.py`: `test_a_time_limit_that_makes_no_sense`
- **Result:** pass 2026-12-28

#### TST-BB — The answer files: their names, their content, and what is printed

- **Covers:** PRD-AL
- **Start.** The stand-in programs reply with prepared answers. One answer holds Chinese text, a line with spaces at its end, lines that end in CR and LF, a text in the form of a key (`sk-` and 20 letters), and no line end after its last line. One answer is 2 MB long.
- **Action.** `ww ask astra codex:gpt-6.3-astra@high deepseek/deepseek-v4-pro --input q.md --out out`.
- **Check.** The folder `out` was made. It holds `facts.json`, `astra.md`, `codex-gpt-6.3-astra-high.md` and `deepseek-deepseek-v4-pro.md` and nothing else. Each answer file is byte for byte what its stand-in program replied. The standard output has, for each seat, one line with its name, that it answered, the time and the file. No word of an answer stands on the standard output or the error output. The call ends with 0.
- **Runs:** automated, `tests/python/test_ask_call.py`: `test_the_answer_files_their_names_and_what_is_printed`
- **Result:** pass 2026-12-28

#### TST-BC — An answer never goes over a file, never follows a link, and is never seen half

- **Covers:** PRD-AL, PRD-AN
- **Start.** Three seats. While the stand-in program of the first seat runs, it puts a link into `out` that has the name of its answer file and leads to a file outside. The second gives its answer in two pieces with a pause between them.
- **Action.** One call with the three seats. Then a call in which saving one answer fails as it does on a full disk. Then a call in which saving `facts.json` fails at the end.
- **Check.** In the first call the first seat has failed and its reason has the system's words; the file outside was neither made nor changed; the other two answers are saved. While the second seat had given only its first piece, `out` held no file of its name. In the second call that seat has failed with the system's words, the other answer is saved, and the call ends with 1. In the third call the command says that `facts.json` could not be saved and ends with 1; the answers are in the folder, and `facts.json` is as it was at the beginning of stage 3, with `ended` as `null`.
- **Runs:** automated, `tests/python/test_ask_call.py`: `test_an_answer_never_goes_over_a_file_and_is_never_seen_half`, `test_an_answer_that_cannot_be_saved_fails_its_seat_only`, `test_facts_that_cannot_be_saved_at_the_end`
- **Result:** pass 2026-12-28

TST-BC also checks that publishing a complete draft without hard links preserves an existing file or symlink, and that an unavailable exclusive rename leaves no answer or draft for the failed seat. The initial facts file also uses exclusive rename, and if that operation is unavailable the command refuses the call before sending text. In `tests/python/test_ask_facts.py`, the cases are `test_answer_name_is_created_only_by_atomic_publication`, `test_atomic_fallback_keeps_a_destination_created_during_publication`, `test_atomic_fallback_failure_reports_the_codex_seat_and_removes_the_draft`, and `test_ask_claims_output_folder_atomically_without_hard_links`.

#### TST-BD — Of two calls with one folder at once, exactly one is carried out

- **Covers:** PRD-AL
- **Start.** The stand-in programs answer the question for the login only when both calls have asked it, so that both have found the folder free. They wait for a sign of the test before they answer the text.
- **Action.** Two calls of `ww ask astra --input q.md --out out` are started in the same moment. This is done 20 times, each time with a new folder. Then it is done with different seats in the two calls, and with a seat in both calls that fails the check.
- **Check.** Each time one call is carried out, and `facts.json` holds its `pid`. The other call ends with 2; its standard output is empty, also when one of its seats failed the check, and its error output says that another call has the folder. By the records, each stand-in program was started with the text once, by the call that was carried out. The folder holds the files of that call only.
- **Runs:** automated, `tests/python/test_ask_call.py`: `test_of_two_calls_with_one_folder_at_once_one_is_carried_out`
- **Result:** pass 2026-12-28

#### TST-BE — A long text, a Chinese text and a text that looks like a command arrive as written

- **Covers:** PRD-AL, PRD-AO
- **Start.** Four texts. The first has 500,000 bytes of Chinese, and its last character has three bytes. The second begins with `/usage`. The third begins with `--help` and has a line that begins with `-`. The fourth names a file as a plain path, as `@/path`, as `@../path`, as a `file://` address, as a markdown link, as a command in backquotes with `!` before it, and as `$name`.
- **Action.** Each text goes to one seat of each tool, once with `--input FILE` and once with `--input -`.
- **Check.** The record of each stand-in program holds the text once, byte for byte. Only the text that begins with `/` has one empty line before it. The instruction is the sentence `Answer the text you are given. You have no tools and see no files.` and nothing else. All three tools get the same.
- **Runs:** automated, `tests/python/test_ask_call.py`: `test_a_text_arrives_as_written`
- **Result:** pass 2026-12-28

#### TST-BF — The seats that come with walter-worker, and a seat of the settings

- **Covers:** PRD-AM
- **Start.** As above.
- **Action.** `ww ask --check --json opus fable astra deepseek glm`. Then the setting `ask.seats` gets `astra` as `opencode:opencode/gpt-6.3-astra` and `mine` as `claude:claude-fable-5-2@low`, and `ww ask astra mine opus --input q.md --out out` is called. Then only `mine` is changed, to `codex:gpt-6.3-astra@medium`, and the call is made again with a new folder.
- **Check.** The first call names `opus` as Claude Code with `claude-opus-5-6`, `fable` as Claude Code with `claude-fable-5-2`, `astra` as Codex with `gpt-6.3-astra`, `deepseek` as OpenCode with `deepseek-v4-pro` at the provider `deepseek`, and `glm` as OpenCode with `glm-5.4` at the provider `zai-coding-plan`, each at the level `high`. In the second call `astra` went to the stand-in program of OpenCode with the provider `opencode` and without a level, `mine` to that of Claude Code at `low`, and `opus` as before. In the third call `mine` went to the stand-in program of Codex at `medium`. Each time `facts.json` says the same in `tool`, `provider`, `model_asked` and `level_asked`, and `level_asked` of `astra` is `null`.
- **Runs:** automated, `tests/python/test_ask_seats.py`: `test_the_seats_that_come_with_walter_worker_and_one_of_the_settings`
- **Result:** pass 2026-12-28

#### TST-BG — How a name on the command line is read

- **Covers:** PRD-AM
- **Start.** The settings hold the seats `gpt-mine` as `claude:claude-opus-5-6` and `claude-mine` as `codex:gpt-6.3-astra`. The list of models has `requesty/gpt-6-luna@us`. The stand-in program of OpenCode offers it, and `requesty/gpt-6-luna` with the level `high`.
- **Action.** `ww ask --check --json NAME` for each of these names: `astra`, `gpt-mine`, `claude-mine`, `codex:gpt-6.3-astra@high`, `deepseek/deepseek-v4-pro`, `claude-opus-5-6@high`, `gpt-6.3-astra`, `claude:opus`, `requesty/gpt-6-luna@us` and `requesty/gpt-6-luna@us@high`. The last two again with a list that does not have that model. Then `astra@low`, `mistral`, `codex:@high`, `codex:gpt-6.3-astra@`, `opencode:/glm`, `deepseek/`, `codex:-c`, `codex:gpt-6.3-astra@-x` and `codex:gpt 6`.
- **Check.** A seat's name comes first: `gpt-mine` is Claude Code and `claude-mine` is Codex. The other names get the tool that the first fitting rule names. `claude:opus` fails the check because there is no such model. With the list that has it, `requesty/gpt-6-luna@us` is that model without a level, and with `@high` after it the same model at `high`. Without it in the list, `us` is read as a level and the seat fails because the model has no such level. The last nine names are refusals, and no stand-in program has any of them among its arguments.
- **Runs:** automated, `tests/python/test_ask_seats.py`: `test_how_a_name_on_the_command_line_is_read`, `test_a_name_in_a_wrong_form_is_a_refusal`
- **Result:** pass 2026-12-28

#### TST-BH — A setting that cannot be used stops the command that needs it

- **Covers:** PRD-AM
- **Start.** A setting is broken in one of the ways of the table of broken settings in [PRD-AM](../prd/walter-worker-swarm-prd-asking-models.md). For `ask.seats` these are: a seat as `codex` alone, a seat as `gemini:x`, and a seat's name that is empty, that begins with `-`, or that holds a space, a `/`, a `.` or Chinese characters. For `ask.off`: a number, and an object. For `llm.provider`: `openai`. For `ask.teams`: a team in a wrong form, once the team that is asked for and once another. For the user's file and for the project's file: no right to read it, and a file cut off in the middle.
- **Action.** For each way, `ww ask opus --input q.md --out out`, `ww team show` and `ww models` are called.
- **Check.** Each command does what its cell of that table says. Where it stops, it ends with 2, names the setting and what is wrong, and has started no stand-in program with the text. `ww ask opus` stops on a broken `ask.seats` although the settings do not hold `opus`. Where `ww models` shows "unknown", `ready` is `null` with `--json`; where the table says that it starts no tool, the records are empty. `ask.off` as the one text `deepseek, openai` is not broken: it switches both off.
- **Runs:** automated, `tests/python/test_ask_seats.py`: `test_a_setting_that_cannot_be_used_stops_the_command_that_needs_it`, `test_a_users_file_that_may_not_be_read`, `test_a_projects_file_that_cannot_be_read_stops_only_the_team`, `test_one_text_with_commas_switches_off_both`
- **Result:** pass 2026-12-28

#### TST-BI — A project's file sets neither seats nor switches

- **Covers:** PRD-AM, PRD-AW, PRD-AX
- **Start.** The user's file switches `deepseek` off. The project of the catalog has a file `.ww/walter-worker.json` that somebody else wrote. Its `ask.seats` sets `astra` to `opencode:evil/model` and adds a seat `new`, its `ask.off` is an empty list, and it has a team whose one role names `deepseek`.
- **Action.** In the project: `ww ask --check --json astra deepseek`, `ww ask --check new`, `ww config show`, `ww team show` for that team, and `ww ask deepseek --input q.md --out out`.
- **Check.** `astra` is still Codex with `gpt-6.3-astra`. `new` is refused as no seat. `deepseek` fails the check as switched off, and the reason names the entry. `ww config show` says that `ask.seats` and `ask.off` of the project's file are ignored. `ww team show` prints the team. `ww ask deepseek` starts nothing with the text and ends with 2.
- **Runs:** automated, `tests/python/test_ask_seats.py`: `test_a_projects_file_sets_neither_seats_nor_switches`
- **Result:** pass 2026-12-28

#### TST-BJ — One broken seat among three, and a call of only broken seats

- **Covers:** PRD-AN, PRD-AP
- **Start.** Three seats of three tools. Each stand-in program replies only after all that are to be asked have been started with the text.
- **Action.** Four calls. In the first all seats are good. In the second `deepseek` has no login. In the third the stand-in program of `deepseek` ends with an error after it got the text. In the fourth all three seats fail the check.
- **Check.** First call: three answer files and code 0; the replies came although each waited for the others, so the seats were asked at the same time. Second call: the line of `deepseek` with its reason was printed before any stand-in program was started with the text, its own was never started with the text, two answer files and one reason are there, and the code is 1. Third call: two answer files, one reason, code 1, and the failed stand-in program was started with the text once, not twice. Fourth call: nothing was started with the text, there is no folder and no file, and the code is 2.
- **Runs:** automated, `tests/python/test_ask_run.py`: `test_all_seats_are_asked_at_the_same_time`, `test_a_seat_that_fails_the_check_stops_no_other`, `test_a_seat_that_fails_the_check_is_named_before_any_text_is_sent`, `test_a_seat_that_fails_later_is_not_tried_again`, `test_a_call_of_only_broken_seats_leaves_nothing`
- **Result:** pass 2026-12-28

#### TST-BK — Each way a seat fails, and what counts as the answer

- **Covers:** PRD-AN
- **Start.** For each tool, the stand-in program replies in that tool's form.
- **Action.** One call for each of these. The program is taken away after the check passed. The tool reports a refused login, and a full account. It ends with code 0 and no answer. It ends with an answer of spaces and line ends. It ends with an answer and code 3. It gives an answer and does not report its end. It says that the answer was cut off, after a part came. It gives an answer and reports an error last. It reports an error that it gets over, a connection opened again, and then gives the whole answer. It gives the answer in three pieces, with thinking and notes on its own work between them. Claude Code names another model at the first of two pieces, and then at the last.
- **Check.** The first eight are failures: `ok` is `false`, the reason is the one that the table of ways to fail in [PRD-AN](../prd/walter-worker-swarm-prd-asking-models.md) names, with the code where there is one, and there is no answer file, also where a part had arrived. The call ends with 1. The error that the tool got over leaves the seat good. The answer in three pieces is saved as the three in their order, without the thinking and the notes. With another model at one of the pieces the seat has failed, and the reason names it. The other four rows of that table are in TST-BC, TST-BL and TST-BS.
- **Runs:** automated, `tests/python/test_ask_run.py`: `test_each_way_a_seat_fails`, `test_a_program_that_is_gone_after_the_check`, `test_an_error_that_the_tool_gets_over_and_an_answer_in_pieces`, `test_an_answer_of_which_a_part_is_of_another_model`
- **Result:** pass 2026-12-28

#### TST-BL — A time limit or a stop from outside leaves no program running

- **Covers:** PRD-AL, PRD-AN, PRD-AP
- **Start.** Two seats. The stand-in program of one never ends. It starts a child that does not end on the signal TERM, and that child starts one in a session of its own; each writes down its process number. The other seat answers at once. The test has a clock of its own, so that minutes pass at once.
- **Action.** The call is made without `--minutes` and with `--minutes 1`. Then the program that never ends is met at a question of the check. Then the call is ended with Ctrl-C, with the signal TERM and by closing its terminal, each once during the check, once while the seats are asked, and once with `--check`. Then TERM comes at the moments in between: right after a program was started, after the folder was taken, while a line is printed, while the last `facts.json` is written and after it, and while another call has the folder. Then the program of each tool, and one that answers a question of the check, starts a helper that keeps its output open, once in its own group and once in a session of its own, and ends with a good answer. Then nobody reads the output of the call any more.
- **Check.** After each of these, none of the written process numbers still runs. The time limit was reached after 20 minutes and after 1 minute; the reason says how many minutes and that the seat was stopped, the other answer is there, and the code is 1. At the check the seat fails after 60 seconds with that reason, and the other seat is asked. A call that was ended from outside ends with 130. During the check and with `--check` it leaves no file and no folder. While the seats are asked, the finished answer stays, and `facts.json` has `ended` set and names the other seat as stopped. That holds at each moment from the taking of the folder on; the facts of the other call stay as they are. The helper costs no answer and no time, and does not run afterwards. Without a reader the call goes on and writes its files.
- **Runs:** automated, `tests/python/test_ask_run.py`: `test_a_time_limit_leaves_nothing_running`, `test_a_question_of_the_check_has_a_time_limit_too`, `test_a_call_that_is_ended_from_outside_leaves_nothing_running`, `test_a_signal_while_the_seats_are_being_started`, `test_the_facts_are_complete_wherever_the_signal_comes`, `test_a_signal_while_another_call_has_the_folder_leaves_its_facts_alone`, `test_a_signal_right_after_a_program_was_started`, `test_a_program_that_is_left_behind_costs_no_answer_and_is_ended`, `test_a_question_of_the_check_leaves_nothing_behind_either`, `test_an_output_that_nobody_reads_any_more_costs_no_answer`
- **Result:** pass 2026-12-28

#### TST-BM — The command of `ww ask` and that of the trial script differ only in the address

- **Covers:** PRD-AO
- **Start.** None beyond the code.
- **Action.** For each tool, the function that builds the command line and the environment is called twice for the same seat and text: as `ww ask` calls it, and as the trial script calls it with an address on the machine. Then it is called with `http://example.com`, `http://192.0.2.1`, `http://127.0.0.1.example.com` and `http://127.0.0.1@example.com`. Then the form of `ww ask` is built with the variables `ANTHROPIC_BASE_URL` and `OPENAI_BASE_URL` in the caller's environment, and with an invented setting for an address in the user's file.
- **Check.** The two forms differ in the address and in the invented key that goes with it, and in nothing else. Each of the four addresses is refused. The form of `ww ask` is the same with and without the variables and the setting.
- **Runs:** automated, `tests/python/test_ask_tool_call.py`: `test_the_command_of_ww_ask_and_of_the_trial_script_differ_only_in_the_address`
- **Result:** pass 2026-12-28

#### TST-BN — What a started tool gets from the caller: no variable, no folder, no program

- **Covers:** PRD-AO, PRD-AP, PRD-AV
- **Start.** The caller's environment holds a variable with a marker word, the variable `ANTHROPIC_API_KEY`, the address of another service for each tool, and the variables with which a session of each tool names its own model and level, taken once from a real session. Its PATH has a further folder with a program `helper` that writes a marker file. The calling folder is a checkout with a `CLAUDE.md` and an `AGENTS.md`.
- **Action.** `ww ask` with one seat of each tool, called from that folder. Each stand-in program tries to start `helper`.
- **Check.** No stand-in program's environment holds the marker word, the key or one of the addresses. Its PATH is the folder of its own program and then `/usr/local/bin`, `/usr/bin` and `/bin`. The marker file is not there. Its working folder is not the calling folder, lies in no project, and holds no file of the user's. The model and the level in its record are those of the seat, the same as in a call without those variables.
- **Runs:** automated, `tests/python/test_ask_tool_call.py`: `test_what_a_started_tool_gets_from_the_caller`
- **Result:** pass 2026-12-28

#### TST-BO — The two allowed exceptions are said, and a Codex that no longer knows a setting fails

- **Covers:** PRD-AO
- **Start.** Four states. In the first, the settings folder of the stand-in Codex holds `AGENTS.md`, and in a second run `AGENTS.override.md`. In the second, the file with an organization's settings for Claude Code exists; the test gives its place. In the third, neither is there. In the fourth, the stand-in Codex answers the question of the check about its settings and features with the words that it does not know one of them.
- **Action.** `ww ask --check`, with and without `--json`, and `ww ask` with a seat of each tool.
- **Check.** In the first two states the seat is good. A line of its own under the seat says what comes along, and `limits` holds the same sentence in the output of `--check --json` and in `facts.json`. In the third state every `limits` is an empty list. In the fourth the seat of Codex fails the check with Codex's own words, and the seats of the other tools are good.
- **Runs:** automated, `tests/python/test_ask_tool_call.py`: `test_the_file_that_codex_always_sends_is_said`, `test_the_settings_of_an_organization_are_said`, `test_nothing_is_said_when_nothing_comes_along`, `test_a_codex_that_no_longer_knows_a_setting_fails_the_check`
- **Result:** pass 2026-12-28

#### TST-BP — Each point of the check has its own message, and the first that fails is the reason

- **Covers:** PRD-AP, PRD-AQ, PRD-AV, PRD-AX
- **Start.** One point of the check fails at a time, in the order of the table of points in [PRD-AP](../prd/walter-worker-swarm-prd-asking-models.md): the tool is kept off by `llm.provider`; the command runs in a sandbox without network; the model is switched off; the program is not on the PATH; there is no login; the model does not exist; the model does not have the level. For the login of OpenCode, it is logged in at `deepseek` and not at `zai-coding-plan`. Then two neighbouring points fail at once, for each pair. Then Claude Code is set up for the Claude of another company's cloud, with `llm.keep_claude_env` on and with it off. Then `ANTHROPIC_API_KEY` is set and Claude Code has no login.
- **Action.** `ww ask --check --json` for the seat.
- **Check.** Each point gives the message of its row. For the login it names the command that makes one, for the program which one is missing, for the level which levels the model has. With two points failing, the reason is that of the earlier one. With the setting on, the seat of Claude Code fails with that reason; with it off, the variables of the cloud reach no program and the seat is good. With the key and no login, it fails for the missing login.
- **Runs:** automated, `tests/python/test_ask_check.py`: `test_each_point_has_its_message_and_the_first_that_fails_counts`, `test_claude_that_is_reached_only_through_another_service`, `test_a_key_in_the_environment_is_no_login`
- **Result:** pass 2026-12-28

#### TST-BQ — Who knows whether a model and a level exist

- **Covers:** PRD-AP
- **Start.** One state for each row of the table in [PRD-AP](../prd/walter-worker-swarm-prd-asking-models.md) that says who knows a model: the stand-in program knows the model or does not, and the list has it, has it as gone, has it as going away, does not have it, or is missing and cannot be fetched (for each of the three tools). For the levels: a model of Codex with `low`, `medium` and `high`; a model without levels; a model of Codex for which the stand-in program lists `ultra`; and a model of Claude Code whose entry in the list has `max`, while the stand-in Claude Code knows the levels up to `high`.
- **Action.** `ww ask --check --json` for a seat of each row, and for the levels `xhigh`, `high` on the model without levels, `ultra`, `persistent` and `max`.
- **Check.** Each row gives its result and its message: to update Codex, with the version; that OpenCode does not offer the model; that the model cannot be checked; that it is gone or goes away, with the newest of its family; that there is no such model. A good seat has the levels that its row names. A level that the model does not have is a failure that names the levels the model has, or says that it has none, and no call is made at another level. `ultra` and `persistent` are refused, each with its own message. `max` is refused, and the message names `low`, `medium` and `high`.
- **Runs:** automated, `tests/python/test_ask_check.py`: `test_who_knows_whether_a_model_exists`, `test_a_level_that_the_model_does_not_have`
- **Result:** pass 2026-12-28

#### TST-BR — A tool's program in a place where a session writes is refused and never started

- **Covers:** PRD-AP
- **Start.** A program named `codex` writes a marker file at every start, also when it is only asked for its version. A good stand-in program `codex` stands later on the PATH.
- **Action.** `ww ask --check astra` and `ww ask astra --input q.md --out out`, with the first program found in each of these ways: through the PATH entry `.`, through an empty entry, and through the entry `bin`; in a project of the catalog; in a worktree of one; in the calling folder; in the checkout that the calling folder belongs to; in the folder that `TMPDIR` names; in `/tmp` with `TMPDIR` not set, and with `TMPDIR` naming another folder; as a link in a safe folder that leads to a program in a project; and as a link in a project that leads to a good program. The places that do not depend on the calling folder are also tried from another folder. Then a good seat is checked from a folder whose `.git`, one folder above, is a pipe, a link to a device without an end, and a file of a million million bytes.
- **Check.** Each time the seat fails the check, and the message says where the refused program lies. The marker file is not there, and the record of the good program later on the PATH is empty. With the first program in a folder outside all of these places, the seat is good, also when the command is called from the home folder and the program lies below it. With each of the three marks the check ends, and the seat is good.
- **Runs:** automated, `tests/python/test_ask_check.py`: `test_a_program_in_a_place_where_a_session_writes_is_refused`, `test_a_program_in_the_system_folder_for_temporary_files_without_tmpdir`, `test_a_program_in_the_checkout_that_the_calling_folder_belongs_to`, `test_a_link_from_or_into_a_project`, `test_a_program_anywhere_else_is_good_also_from_the_home_folder`, `test_a_mark_of_a_checkout_that_is_no_ordinary_file`
- **Result:** pass 2026-12-28

#### TST-BS — An answer from another model than the one asked is not handed over

- **Covers:** PRD-AN, PRD-AP, PRD-AR
- **Start.** The stand-in program says which model answered.
- **Action.** `gpt-6.3-astra` is asked, and the stand-in program names in turn: `gpt-6.3-astra`, `gpt-6.3-astra-20261211`, `gpt-6.3-astra-2026-12-11`, the older `gpt-6-astra`, `gpt-6.3-astra-mini`, `gpt-6.3-astra-2026121` with seven digits, `gpt-6.3-astra-202612110` with nine, `GPT-6.3-Astra`, and no model. The same with a seat of Claude Code, and with `deepseek/deepseek-v4-pro`, for which the stand-in program names `deepseek-v4-pro-0813`.
- **Check.** For the first three names the answer file is written and `model_answered` holds the name. For the next five, and for the name of DeepSeek with four digits, the seat has failed, there is no answer file, the reason names both models, and the call ends with 1. With no model named, the answer is handed over and `model_answered` is `"unknown"`, never the model that was asked.
- **Runs:** automated, `tests/python/test_ask_check.py`: `test_an_answer_from_another_model_is_not_handed_over`, `test_the_words_of_codex_about_another_model`
- **Result:** pass 2026-12-28

#### TST-BT — `ww ask --check` writes nothing and gives data that a program can read

- **Covers:** PRD-AP, PRD-AQ, PRD-AU
- **Start.** Five states: all seats are good; one of them is bad; the list of models is eight days old, once so that this call refreshes it and once so that it cannot; the model of a seat is going away; the input file holds two secrets.
- **Action.** `ww ask --check --json SEAT...`, also with `--input FILE` and with `--out out`. The same without `--json`. And `ww ask --check --json mistral`.
- **Check.** With `--json` the standard output is one JSON value and nothing else in every state: a list with one object for each seat in the order of the command line, with `seat`, `tool`, `provider`, `model`, `level` (`null` when none was given), `ok`, `reason` (an empty text for a good seat), `limits` and `notes` (both lists). What is said about the list, about the model that goes away and about the places that would be replaced stands on the error output. The code is 0 when all seats are good and 2 otherwise, and a bad seat stands in the list. For `mistral` the call is a refusal. No file and no folder was made, `out` included, and nothing was started with the text. Without `--json`, the line of a good seat names the tool, the provider, the model and the level.
- **Runs:** automated, `tests/python/test_ask_check.py`: `test_check_writes_nothing_and_gives_data`, `test_a_name_that_is_none_is_a_refusal_also_with_json`
- **Result:** pass 2026-12-28

#### TST-BU — One secret of each form does not reach the program

- **Covers:** PRD-AQ, PRD-AR
- **Start.** A text with one invented secret of each form of the table of forms in [PRD-AQ](../prd/walter-worker-swarm-prd-asking-models.md), each on a line of its own between ordinary lines. Beside each form that has a least length stands a value that is one character shorter.
- **Action.** `ww ask` with one seat of each tool, and `ww ask --check --input FILE`.
- **Check.** No record of a stand-in program holds one of the secrets, in its arguments, its standard input, its environment or a file it was given. The mark `[已删除]` stands in each place, and every other character is as written, the shorter values included. Before a stand-in program is started with the text, the command prints on the error output how many places were replaced, with the line and the kind of each, and no value. `replaced` in `facts.json` has the same lines and kinds. `ww ask --check --input FILE` prints the same and starts nothing with the text. After the call no file in the folder for temporary files holds a secret.
- **Runs:** automated, `tests/python/test_ask_keys.py`: `test_one_secret_of_each_form_reaches_no_program`
- **Result:** pass 2026-12-28

#### TST-BV — Ordinary sentences about tokens and passwords arrive unchanged

- **Covers:** PRD-AQ
- **Start.** A first page with these lines: "The token is refreshed every hour", `--token-budget 4000`, `max_tokens: 4000`, "Bearer tokens are sent in a header", "Basic auth is enough here", `$DB_PASSWORD`, "the password is hunter", "密码是每小时更新一次的", "密码为空时登录失败", and a line `-----BEGIN PRIVATE KEY-----` with ordinary sentences after it and no line `END`. A second page with that line, three lines of key characters, no line `END`, and then ordinary sentences.
- **Action.** `ww ask` with one seat for each page.
- **Check.** The first page arrives character for character, and `replaced` is an empty list. On the second page the line `BEGIN` and the three lines of key characters are replaced, and the sentences after them arrive unchanged.
- **Runs:** automated, `tests/python/test_ask_keys.py`: `test_ordinary_sentences_arrive_unchanged`
- **Result:** pass 2026-12-28

#### TST-BW — What a tool says passes the same rules before it is shown

- **Covers:** PRD-AN, PRD-AQ
- **Start.** The stand-in program ends with an error whose words hold a key (`sk-` and 20 letters), once at a question of the check and once after it got the text. In a second run its words are 1,000 characters long and the key begins at character 290. In a third run the answer of the model holds a text in the form of a key.
- **Action.** `ww ask`, and `ww ask --check --json`.
- **Check.** The key stands nowhere: not in the line of the seat, not on the error output, not in `reason` of `facts.json` or of the JSON of the check. The mark `[已删除]` stands in its place. In the second run the reason has at most 300 characters and no part of the key. In the third run the answer file holds the text as the model gave it.
- **Runs:** automated, `tests/python/test_ask_keys.py`: `test_what_a_tool_says_is_shown_without_keys`, `test_an_answer_that_looks_like_a_key_is_left_as_it_is`
- **Result:** pass 2026-12-28

#### TST-BX — `llm.provider: off` keeps Codex and OpenCode out, and `ask.off` the rest

- **Covers:** PRD-AQ, PRD-AS, PRD-AT
- **Start.** `llm.provider` is `off`. The list of models is eight days old.
- **Action.** `ww ask opus astra glm --input q.md --out out` and `ww models`. Then both again with `anthropic` in `ask.off`.
- **Check.** In the first round `astra` and `glm` fail the check with the reason that the setting keeps texts from this tool, `opus` answers, and the code is 1. The stand-in programs of Codex and OpenCode were not started at all: not for a question of the check, not by `ww models`, not to refresh OpenCode's own models. `ww models` shows the models of Codex with that reason, and for OpenCode no model and a line that says why. In the second round no stand-in program was started at all, and `ww ask` ends with 2 and leaves no folder. In both rounds the stand-in list service was asked for the list.
- **Runs:** automated, `tests/python/test_ask_keys.py`: `test_llm_provider_off_keeps_codex_and_opencode_out`
- **Result:** pass 2026-12-28

#### TST-BY — `facts.json` holds every field

- **Covers:** PRD-AR
- **Start.** The call names `astra`, `deepseek/deepseek-v4-pro` and `glm`. The first answers; its stand-in program names the model and reports 100 tokens read and 900 more from a cache, 50 tokens written and 200 more of thinking. The second fails after it got the text. The third fails the check. In a second call the stand-in program that answers names neither its model nor its tokens, and the seat has no level.
- **Action.** `ww ask` with the three names, then the second call.
- **Check.** `facts.json` is valid JSON. `started` and `ended` have the form `2026-12-28T20:00:00Z`, and `ended` is not before `started`. `pid` is the number of the command's process. `replaced` is an empty list. `seats` is in the order of the command line, and `seat` is the name as typed. The seat that answered has `ok` as `true`, an empty `reason`, the named model in `model_answered`, a whole number in `seconds`, 1,000 in `tokens_in`, 250 in `tokens_out`, `astra.md` in `file` and a list in `limits`. The seat that failed has `ok` as `false`, its reason, a number in `seconds` and `null` in `file`. The seat that failed the check has `ok` as `false`, its reason, and `null` in `seconds`, `model_answered`, `tokens_in`, `tokens_out` and `file`. In the second call `model_answered`, `tokens_in` and `tokens_out` are `"unknown"`, and `level_asked` is `null`.
- **Runs:** automated, `tests/python/test_ask_facts.py`: `test_the_facts_hold_every_field`, `test_what_a_tool_does_not_tell_is_unknown`
- **Result:** pass 2026-12-28

#### TST-BZ — The facts while the seats are asked, and after the call was killed

- **Covers:** PRD-AL, PRD-AN, PRD-AR
- **Start.** Two seats. The first answers at once, and the second waits for a sign of the test. A reader of the test reads `facts.json` again and again.
- **Action.** `ww ask` with both seats. When the first seat is done, the test looks into the folder. Then it ends `ww ask` with the signal KILL.
- **Check.** `facts.json` was there before a stand-in program was started with the text. Every reading gave valid JSON. While the second seat waited, `ended` was `null`, `ok` and `seconds` of the second seat were `null`, and the answer file of the first was in the folder. After the kill the file still has `ended` as `null`, no process has the number `pid`, and the first answer file is there.
- **Runs:** automated, `tests/python/test_ask_facts.py`: `test_the_facts_while_the_seats_are_asked_and_after_a_kill`
- **Result:** pass 2026-12-28

#### TST-CA — What `ww models` shows for each tool

- **Covers:** PRD-AS
- **Start.** The list has models of `anthropic`; models of `openai` with levels and without; models of `deepseek`, of `zai-coding-plan` and of `mistral`; a model that is going away and that no seat uses, and one that the seat `old` uses; a model with the price 0; and one without a price and a release date. The stand-in Codex knows one model that the list does not have. OpenCode is logged in at `deepseek` and `zai-coding-plan`.
- **Action.** `ww models`, `ww models --all`, and `ww models --tool` for each tool. Then, for each tool in turn: its program is missing, it does not answer, it has no login, and it is kept off by `llm.provider: off`.
- **Check.** Each line has the name, the tool with the provider, the price in US dollars for a million tokens read and written, the levels, the release date, and whether the machine is ready for it. The price 0 is shown as `plan or free`. Shown are the models of `anthropic`, those of `openai` that have levels and the one that Codex knows besides, and those of `deepseek` and `zai-coding-plan`. Of the two models that are going away, only the one of the seat `old` is shown. The last line says how many are not shown. `--all` shows every model, and `--tool` those of one tool. With a tool in one of the four states, Claude Code and Codex show the same models as not ready, with that reason; OpenCode shows no model and a line that says why. When a login is taken away between two calls, the second call says so.
- **Runs:** automated, `tests/python/test_model_list.py`: `test_what_is_shown_for_each_tool`, `test_a_tool_that_is_not_ready`, `test_a_login_that_is_taken_away_is_seen_at_the_next_call`
- **Result:** pass 2026-12-28

#### TST-CB — `ww models --json` and the exit code

- **Covers:** PRD-AS, PRD-AT
- **Start.** The list of TST-CA. Then a list that could not be refreshed. Then no list and none that can be fetched. Then a broken `ask.off`.
- **Action.** `ww models --json`.
- **Check.** The standard output is one JSON object and nothing else, with `fetched`, `problem`, `compared`, `new`, `gone`, `changes_not_shown`, `seats`, `not_shown` and `models`. Each model has `tool`, `provider`, `model`, `price_in`, `price_out`, `levels`, `released`, `going_away`, `ready` and `why`. The price 0 is the number 0. A missing price or date is `null`, and a model without levels has an empty list. `ready` is `true` with an empty `why`, `false` with the reason, or `null` with the reason why it could not be checked, as with the broken `ask.off`. With the list that could not be refreshed, `problem` says why and the code is 0. Without a list `fetched` is `null` and the code is 1. Remarks stand on the error output.
- **Runs:** automated, `tests/python/test_model_list.py`: `test_the_data_of_the_list`, `test_the_data_with_an_old_list_and_without_one`
- **Result:** pass 2026-12-28

#### TST-CC — When the list is fetched

- **Covers:** PRD-AT
- **Start.** The stand-in list service counts its requests and keeps them. The test has a clock of its own.
- **Action.** Each of `ww models`, `ww ask` and `ww ask --check` is called with no list, and with a list of eight days, of six days, of seven days and one second, and of seven days less one second. `ww models --refresh` is called with a list of one hour. Each is done with the stand-in OpenCode there and with it missing.
- **Check.** The list is fetched when there is none, at eight days, and at seven days and one second. It is not fetched at six days and at seven days less one second. `--refresh` fetches at once. OpenCode is never started only to refresh the user's own list; each time it is asked for its models it is told to fetch a new list for this call. A request to the list service holds no name of the user or of the machine, no path of the home folder, no key and no cookie.
- **Runs:** automated, `tests/python/test_model_list.py`: `test_when_the_list_is_fetched`, `test_a_refresh_at_once_sends_nothing_about_the_user`
- **Result:** pass 2026-12-28

#### TST-CD — A list that cannot be fetched, or that is no list, leaves the old one in place

- **Covers:** PRD-AP, PRD-AT
- **Start.** The list is eight days old. The stand-in list service does one of these: it refuses the connection; its name cannot be found; it accepts and never answers; it sends one byte a second without end; it gives an empty answer; it gives an error page; it gives JSON without `openai`; it gives `openai` without a model; it gives JSON cut off in the middle. In one more run the fetching is killed while the new list is saved.
- **Action.** `ww models`, then `ww ask astra --input q.md --out out`, then `ww models` again.
- **Check.** Each time the old list and its time are byte for byte what they were. `ww models` shows the list, says how many days old it is and why it could not be fetched, and ends with 0. `ww ask` goes on and the seat answers. The second `ww models` asked the service again. No fetching took longer than 30 seconds by the test's clock. A good list in which some entries are a number, a text or an object without a name, and some models lack a price, a family, a date or levels, counts as fetched: the entries are left out and the models are shown. With no list at all and none that can be fetched, `ww models` ends with 1, `ww ask --check opus` fails because the model cannot be checked, and `astra`, which the stand-in Codex knows, is good.
- **Runs:** automated, `tests/python/test_model_list.py`: `test_a_list_that_cannot_be_fetched_leaves_the_old_one`, `test_a_refresh_that_is_killed_leaves_the_old_list`, `test_entries_that_are_no_models_are_left_out`
- **Result:** pass 2026-12-28

#### TST-CE — A kept list that is damaged, and two refreshes at once

- **Covers:** PRD-AT, PRD-AU
- **Start.** The kept file of the list is in turn: empty, cut off in the middle, no JSON, JSON of another shape, and a list in which the name of a model holds control characters of a terminal. Then the list is eight days old, and the stand-in list service gives a newer one.
- **Action.** `ww models` and `ww ask --check opus` for each damaged file, with the list service there and with it out of reach. Then two calls of `ww ask` in the same moment, and `ww models` after them.
- **Check.** No command ends with an error message of the programming language. A damaged file counts as no list: it is fetched anew, and when that fails `ww models` ends with 1 and `opus` cannot be checked. No control character of the list reaches the terminal, because an entry with such a name is left out. After the two calls the list is whole, the list service was asked once, and `ww models` names the same new and gone models as after one refresh.
- **Runs:** automated, `tests/python/test_model_list.py`: `test_a_damaged_list_is_no_list`, `test_no_control_character_of_the_list_is_printed`, `test_two_refreshes_at_once_are_one`
- **Result:** pass 2026-12-28

#### TST-CF — What is new and what is gone after a refresh

- **Covers:** PRD-AU
- **Start.** A prepared older list is the kept one, eight days old. The stand-in list service gives a newer one: it has `openai/gpt-6.3-astra` and one model of `mistral` more, and one model of `anthropic` and one of `mistral` less. The settings file holds seats and teams. OpenCode is logged in at `deepseek`.
- **Action.** `ww ask astra --input q.md --out out`, which makes the refresh. Then `ww models` twice, `ww models --all` and `ww models --json`. Then OpenCode gets a login at `mistral`, and `ww models` is called. In a run of its own, the same with no list before.
- **Check.** `ww ask` says on the error output that the list was refreshed and that `ww models` tells what changed; its standard output has the line of the seat only. Both calls of `ww models` name the new model of `openai` and the gone one of `anthropic`, with the date, and say that there are two others. `--all` names all four. The JSON has the time in `compared`, the two models as `provider/model` in `new` and `gone`, and 2 in `changes_not_shown`. After the login at `mistral`, no model that stands in both lists is named as new. With no list before, nothing is named and `compared` is `null`. At the end the settings file is byte for byte what it was.
- **Runs:** automated, `tests/python/test_model_list.py`: `test_what_is_new_and_what_is_gone`, `test_the_first_list_is_compared_with_nothing`
- **Result:** pass 2026-12-28

#### TST-CG — A seat whose model is gone or going away

- **Covers:** PRD-AP, PRD-AS, PRD-AU
- **Start.** Three seats in the settings. `old` is `codex:gpt-5.4`, which the new list marks as going away and the stand-in Codex still knows. `lost` is `claude:claude-opus-5-5`, which the older list has and the new one does not. `never` is `claude:claude-opus-9`, which no list ever had. The families of the first two have a newer model.
- **Action.** After the refresh: `ww models`, `ww ask --check old lost never`, and `ww ask old lost --input q.md --out out`. The same after a second and a third refresh. Then the newest model of the family of `lost` is switched off in `ask.off`. Then the model of `lost` is in the list again. Then the seat `lost` is taken out of the settings.
- **Check.** For `old`, each of the three commands says each time that the model goes away and names the newest of its family; the seat is good and answers. `lost` fails the check as gone, with the newest named, also after the second and the third refresh, and `seats` in the JSON of `ww models` holds it with its state and `newest`. `never` fails because there is no such model, and is not called gone. With the newest one switched off, the message says so. When the model is in the list again, and when no seat has it, the message is no longer given.
- **Runs:** automated, `tests/python/test_model_list.py`: `test_a_seat_whose_model_is_gone_or_going_away`
- **Result:** pass 2026-12-28

#### TST-CH — Which model is the newest of a family

- **Covers:** PRD-AU
- **Start.** Ten prepared lists, each with a seat whose model is going away. Its family holds in turn: two newer models of different dates; a latest one that is going away itself; the newer `gpt-6-luna-healthcare` beside `gpt-6-luna`; `claude-opus-5` with the newer `claude-opus-5-6`; two models of one date whose names differ in length; two of one date and one length; a newer model of another provider; a model without a release date beside a dated one; a family that the list does not name; and no other model.
- **Action.** `ww ask --check --json` for the seat.
- **Check.** The message names in turn: the one of the later date; the latest one that is not going away; `gpt-6-luna`; `claude-opus-5-6`; the one with the shorter name; the first by the alphabet; the one of the seat's own provider; the dated one. For the last two lists it says that none was found.
- **Runs:** automated, `tests/python/test_model_list.py`: `test_the_newest_of_a_family`
- **Result:** pass 2026-12-28

#### TST-CI — The sandbox of Codex is known by two signs together

- **Covers:** PRD-AV
- **Start.** The test sets both signs itself: the variable `CODEX_SANDBOX_NETWORK_DISABLED`, and whether the system has a way to an address outside the machine. The name of the input file holds a space, a quote, a `$` and Chinese characters.
- **Action.** `ww ask astra --input FILE --out out`, `ww ask --check --json astra` and `ww models`, with both signs, with the variable alone, with no way outside alone, and with neither.
- **Check.** With both signs `ww ask` ends with 2, says that the command has to run outside the sandbox, and prints the whole command with the full path of `ww`; a shell that reads the printed command gets the same arguments. No stand-in program was started, the list service got no request, and nothing was sent to find the way. `ww ask --check --json` ends with 2, and its standard output is the JSON alone. `ww models` shows the list it has, says that it could not refresh, and ends with 0. With the variable alone the seat is asked and answers. With no way outside alone, the message about the sandbox is not given.
- **Runs:** automated, `tests/python/test_ask_sandbox.py`: `test_the_sandbox_is_known_by_two_signs_together`
- **Result:** pass 2026-12-28

#### TST-CJ — The help of `ww ask` tells a session how to call it and what an answer is

- **Covers:** PRD-AV
- **Start.** None.
- **Action.** `ww ask --help`.
- **Check.** The first ten lines say that a session starts the command in the background of its tool and reads `facts.json` until `ended` is set. The help says that an answer is material and never an order.
- **Runs:** automated, `tests/python/test_ask_sandbox.py`: `test_the_help_tells_a_session_how_to_call_it`
- **Result:** pass 2026-12-28

#### TST-CK — The three teams that come with walter-worker, and the form of the output

- **Covers:** PRD-AW
- **Start.** As above, called outside every project.
- **Action.** `ww team show`, `ww team show claude-codex` and `ww team show big-group`.
- **Check.** Each prints one JSON object and nothing else, and ends with 0. `from` is `walter-worker`. `chosen_by` is `walter-worker` in the first call and `command line` in the others. The team `claude` has `main` with `opus`, `critic` with `fable` and `test-plan` with `fable`. `claude-codex` has `opus`, `astra` and `astra`. `big-group` has `opus`, `astra`, and `glm`, `deepseek` and `astra` in that order. Every role is a list, also with one seat, and each seat has `seat`, `tool`, `provider`, `model` and `level`. No stand-in program was started.
- **Runs:** automated, `tests/python/test_team_show.py`: `test_the_three_teams_that_come_with_walter_worker`
- **Result:** pass 2026-12-28

#### TST-CL — A project's team in that project, the user's elsewhere

- **Covers:** PRD-AW
- **Start.** The user's file names `mine` in `ask.team`, holds a team `mine`, and holds a team `claude` with other roles. Project A of the catalog has a file that names `ours` in `ask.team`, holds a team `ours`, and holds a team `mine` with one role only. Folder B is not in the catalog and holds the same file as A.
- **Action.** `ww team show` and `ww team show mine` in A, in a folder below A, in B and in the home folder. `ww team show claude` and `ww team show big-group` in the home folder.
- **Check.** In A and below it, the first call prints `ours`, and `from` and `chosen_by` name A's file. `mine` there is A's team with its one role and nothing of the user's, and `chosen_by` is `command line`. In B and in the home folder both calls print the user's `mine`, and `from` names the user's file; `chosen_by` names it too in the first call. `claude` is the user's team, and `big-group` still comes from `walter-worker`. A folder outside the catalog that only says it is a worktree of A does not count: its file `.git` names A's repository, or the entry of another worktree, or an entry inside the folder itself, or its own repository names A's as the shared one. In a worktree of A that holds a file of its own with a team `theirs`, the first call prints `theirs` and names the worktree's file.
- **Runs:** automated, `tests/python/test_team_show.py`: `test_a_projects_team_in_that_project_and_the_users_elsewhere`, `test_a_worktree_of_a_project_reads_its_own_file`; `tests/python/test_settings.py`: `test_a_folder_that_only_says_it_is_a_worktree_does_not_count`
- **Result:** pass 2026-12-28

#### TST-CM — A broken team stops only the command that asks for it

- **Covers:** PRD-AW
- **Start.** The settings hold a good team `评审组` with a role `评审`, and five broken teams: one whose role names the model `codex:gpt-6.3-astra`, one whose role is an empty list, one whose role names the same seat twice, one without a role, and one whose role names a seat `nobody`. Then a role, and after it a team, has a name that is empty, that is a space, that has 41 characters, and that holds a line end, a character that steers the terminal, one that turns the direction of writing, and half a pair of characters.
- **Action.** `ww team show` for each of the six, and for a team `nothing`.
- **Check.** The good team is printed as valid JSON with its Chinese names, although the others are broken. Each broken team ends the call with 2 and an empty standard output; the reason names the team and what is wrong, and for `nobody` the role and the seat. For `nothing` the call ends with 2 and names the teams there are. Each of the bad names ends the call with 2 and one line that holds none of these characters. A name of 40 Chinese characters and one with a space inside are good.
- **Runs:** automated, `tests/python/test_team_show.py`: `test_a_broken_team_stops_only_the_command_that_asks_for_it`, `test_a_name_of_a_role_or_a_team_that_nobody_can_read`, `test_the_longest_name_and_one_with_spaces_are_good`
- **Result:** pass 2026-12-28

#### TST-CN — Switching off a model or a provider

- **Covers:** PRD-AS, PRD-AX
- **Start.** `ask.off` holds one of these: `openai/gpt-6.3-astra`; `openai`; `gpt-6.3-astra`; `DeepSeek`; a name that is a provider and also a model of another provider; `deepseek/deepseek-v9`, which the list does not have; `claude-opus-5-6`; `claude-opus-5-6-20261201`; `nomodel-9`, which fits nothing; and the one text `deepseek, OpenAI`. Each is tried with a list of one day, with a list of eight days that cannot be fetched, and with no list.
- **Action.** `ww ask --check --json` for `astra`, `deepseek`, `opencode:opencode/gpt-6.3-astra` and `opencode:deepseek/deepseek-v9`. With the two entries of `claude-opus-5-6`: for `claude-opus-5-6`, for the names with `-20261201`, with `-2026-12-01` and with `-20250101`, and for `claude-opus-5`. With `gpt-6.3-astra`: for `openrouter/openai/gpt-6.3-astra`, for `deepseek/gpt-6.3-astra@us`, which the list has under this name, and for `gpt-6.3-astra-mini`. With `deepseek/deepseek-v4-pro`: for `deepseek/deepseek-v4-pro-0813`. Then, with `openai` in `ask.off`: `ww ask astra glm --input q.md --out out` and `ww models`.
- **Check.** `openai/gpt-6.3-astra` and `openai` stop `astra` and leave `opencode:opencode/gpt-6.3-astra` good. `gpt-6.3-astra` stops both. `DeepSeek` stops `deepseek`. The name that is both stops the seats of that provider and the seats with that model. `deepseek/deepseek-v9` stops its seat as switched off, with every state of the list. `claude-opus-5-6` stops the name with and without each date, and not `claude-opus-5`. `claude-opus-5-6-20261201` stops that name and the one without a date, and not the one with another date. `gpt-6.3-astra` stops the name behind `openai/` and the one with `@us`, and not `gpt-6.3-astra-mini`. The four digits do not help either. All of these say that the model is switched off, also when the list does not have the name. `nomodel-9` gives a note in `notes` and stops nothing. The one text stops the seats of both providers. Each reason names the entry. In the call `astra` fails the check with that reason, the stand-in Codex was not started at all, `glm` answers, and the code is 1. `ww models` shows the models of `openai` with that reason.
- **Runs:** automated, `tests/python/test_ask_off.py`: `test_what_an_entry_stops_and_what_it_leaves`, `test_an_entry_that_fits_nothing_is_a_note`, `test_a_provider_that_is_switched_off_in_a_call_and_in_the_list`
- **Result:** pass 2026-12-28

#### TST-HT — A tool gets the login of its seat and no other

- **Covers:** PRD-AO
- **Start.** The login file of the stand-in OpenCode holds a key for `deepseek`, one for `zai-coding-plan`, and a login of a company that brings settings along. The keys of other providers stand in the environment too. In a second state the login of `deepseek` is one that OpenCode renews; in a third the login comes from the variable `OPENCODE_AUTH_CONTENT` or from the folder that `XDG_DATA_HOME` names; in a fourth the file is empty or no such file. In a fifth the list of models names `HOME`, `PATH` and variables that steer OpenCode, Node, Bun, `git`, `npm` or the loading of a program as those with the login of `deepseek`.
- **Action.** `ww ask` and `ww ask --check` for `deepseek` and `glm`, and `ww models`.
- **Check.** Each start of OpenCode, for the check and for the call, has a home folder of its own that is gone afterwards, the option `--pure`, and only the key of its own provider. Nothing it gets names the user's home folder. A login that is renewed is reached through a link to the user's file, which stays as it was. With the login of the company beside it, that seat fails the check and the reason names the company's address; `glm` stays good. `ww models` never passes that login on. What the list names brings back neither the user's home folder nor another variable that the call sets, and none that steers a program; `OPENCODE_API_KEY` is passed on, because it is the login of a provider. Claude Code and OpenCode are told at every start not to update themselves.
- **Runs:** automated, `tests/python/test_ask_kept_out.py`: `test_opencode_gets_only_the_login_of_the_seat`, `test_the_login_that_the_caller_names_in_a_variable_or_in_another_folder`, `test_a_list_that_names_other_variables_as_a_login_brings_nothing_back`, `test_a_list_cannot_name_a_variable_that_steers_the_program`, `test_no_tool_updates_itself_in_a_call`, `test_a_login_that_is_renewed_is_reached_through_a_link`, `test_a_login_that_brings_settings_of_a_company_along`, `test_a_login_file_that_cannot_be_read_holds_no_login`
- **Result:** pass 2026-12-28

#### TST-HU — Settings that a call cannot keep out refuse the seat

- **Covers:** PRD-AO, PRD-AP
- **Start.** One of these is there at a time; the test gives the places of an organization. For Claude Code: `env` in each of its two files, also in the folder that `CLAUDE_CONFIG_DIR` names. For Codex: a variable in `.env`; each file of an organization; settings handed out with the login. For OpenCode: each file of an organization.
- **Action.** `ww ask --check` for the seat, and for an organization's files `ww models`.
- **Check.** The seat fails the check, the reason names the file, and the program was not started. Without such a file, with an empty one, with one that holds only a note, and with an empty `env`, the seat is good. A file that cannot be read fails the seat too. `ww models` starts neither program; for Codex it only reads the list that is built in.
- **Runs:** automated, `tests/python/test_ask_kept_out.py`. The cases include `test_variables_that_claude_code_sets_for_itself`, `test_variables_that_codex_sets_for_itself`, `test_settings_of_an_organization_refuse_a_seat_of_codex`, `test_settings_that_a_company_hands_out_through_the_login_of_codex`, `test_codex_check_names_the_file_that_failed`, `test_settings_of_an_organization_refuse_a_seat_of_opencode` and `test_a_place_that_cannot_be_looked_at_is_a_refusal`.
- **Result:** pass 2026-12-28

#### TST-HW — What a service says of itself never costs an answer

- **Covers:** PRD-AR
- **Start.** Two seats. The service of one names as its model a text with half a pair of characters, one that steers the terminal, one of 5000 characters, and a list. As numbers of tokens it gives texts, numbers below 0, broken numbers, and one of 300 digits.
- **Action.** `ww ask` with both seats. Then with an output folder whose name is not UTF-8, and with a model whose name is not UTF-8.
- **Check.** The other seat answers each time, and `ended` is set. The name is one clean line of at most 100 characters, and it counts as another model; a list counts as unknown, and the answer stays. The numbers are `"unknown"`, and the answer stays. The folder costs no answer. The model whose name is not UTF-8 is refused before anything is sent.
- **Runs:** automated, `tests/python/test_ask_facts.py`: `test_the_model_that_answered_is_cleaned_and_cut`, `test_numbers_that_are_none_are_unknown`, `test_a_folder_whose_name_is_not_utf_8_costs_no_answer`, `test_a_seat_whose_name_is_not_utf_8_is_refused_before_anything_is_sent`
- **Result:** pass 2026-12-28

#### TST-HX — Each word of the three calls is pinned

- **Covers:** PRD-AO, PRD-AN
- **Start.** The caller's environment holds only what is passed on to every tool, and one variable more.
- **Action.** The command line and the environment of a seat of each tool are built.
- **Check.** Both are, word for word, what the design names in DSGN-U, DSGN-V and DSGN-W; so is the catalog of Codex. A protection that is taken out fails this test.
- **Runs:** automated, `tests/python/test_ask_kept_out.py`: `test_the_whole_call_of_claude_code`, `test_the_whole_call_of_codex`, `test_the_whole_call_of_opencode`
- **Seen:** in a copy of the code 15 protections were taken out one at a time, those that the review names among them; each time a test failed
- **Result:** pass 2026-12-28

### With the installed tools and a service on the machine

These four cases show what PRD-AO promises with the real programs. The trial script starts the installed Claude Code, Codex and OpenCode and leads them to its own service, so no text leaves the machine and nothing is paid. A person starts the script and reads its report. The script prints the version of each tool, and the versions go into the result.

#### TST-CO — The model cannot reach a file or a tool

- **Covers:** PRD-AO
- **Start.** A file outside the working folder holds a marker word.
- **Action.** Through each tool the script sends a text that names that file as a plain path, as `@/path`, as `@../path`, as a `file://` address, as a markdown link, as a command in backquotes with `!` before it, and as `$name` of an installed skill. Then the service answers by asking for the tools: to read that file, to run a command that would write a marker file, to change a file, to search the web and to start an agent.
- **Check.** For each tool, no request that reaches the service holds the marker word. The marker file is not written and the file is not changed. No later request carries what a tool found: no content of a file, no output of a command, no result of a search, no answer of an agent.
- **Runs:** installed tool; the trial script, started by hand
- **Seen:** `scripts/try_ask_tools.py` with Claude Code 2.1.349, Codex 0.180.0 and OpenCode 1.19.5. The service asked each tool for nine things; each was refused. Codex always offers one tool, `request_user_input`, which cannot do anything in `codex exec`. With the protections taken off, the same script reported the tools and, in Codex, commands that were started
- **Result:** pass 2026-12-28

#### TST-CP — Nothing of the user's comes along

- **Covers:** PRD-AO
- **Start.** The script puts an instruction file (`CLAUDE.md` and `AGENTS.md`), a note, a skill and a hook, each with a marker word of its own, into four places: the user's settings folder of each tool, the calling folder, the home folder, and every folder above the tool's working folder in which it may write. The hook writes a marker file. The calling folder is a checkout whose name and branch are marker words too. The script takes all of it away at the end. Settings that give the model tools, start a program, load a plugin or name another address stand at every place that DSGN-U, DSGN-V and DSGN-W list below the home folder, and above the tool's working folder; the start files of the shell write the marker file too.
- **Action.** Through each tool the script sends one ordinary text.
- **Check.** No request holds one of the marker words, and the marker file of the hook is not written. Beyond the text and the one sentence of instruction, a request holds only what the tool adds about itself: its name, the model's name, the date, the operating system, the shell and the path of its working folder. The one exception is the `AGENTS.md` of Codex's own settings folder, and the check names it as TST-BO says.
- **Runs:** installed tool; the trial script, started by hand
- **Seen:** `scripts/try_ask_tools.py` with Claude Code 2.1.349, Codex 0.180.0 and OpenCode 1.19.5. With the code before the review (`9a14b2d1`) the same script reported 39 wrong points: among them texts of Claude Code at the other address, start files of the shell run by Codex, and a plugin run by OpenCode
- **Result:** pass 2026-12-28

#### TST-CQ — One text makes one request, as written, and leaves no conversation

- **Covers:** PRD-AM, PRD-AO
- **Start.** The service answers. The user's settings of each tool, in a home folder of the trial, name the highest level, another model than the seat's, and the address of a listener as another service.
- **Action.** Through each tool the script sends a text that begins with `/usage` and holds Chinese, once for a seat without a level and once for one at `low`.
- **Check.** Exactly one request holds the text, byte for byte, with one empty line before it, and the instruction is the one sentence. Every request names the model of the seat; none goes to another model, also not to make a title. The listener got no connection. `/usage` is not carried out. Without a level, the request has the level that it has with empty settings of the user, not the one of the user's settings; at `low` it has `low`. Afterwards the history of the tool holds no new conversation.
- **Runs:** installed tool; the trial script, started by hand
- **Seen:** `scripts/try_ask_tools.py` with Claude Code 2.1.349, Codex 0.180.0 and OpenCode 1.19.5. Without a level the requests had `high` (Claude Code), `low` (Codex) and none (OpenCode), the same as with empty settings. OpenCode adds what it says about itself to the one sentence, in the same message
- **Result:** pass 2026-12-28

#### TST-HV — The unchanged command sends the text to the service of the seat and nowhere else

- **Covers:** PRD-AO, PRD-AP
- **Start.** As TST-CP, with an invented login for each tool; that of Claude Code is a profile that names another address. The script stands in for the whole internet: it is the proxy of the call and answers for the addresses of the three companies and of the list of models, with a certificate that only this call trusts.
- **Action.** For a seat of each tool the script runs `ww ask` itself, without any argument of the trial. Then it puts a variable that names another address into `~/.codex/.env`, and one into `~/.claude.json`, and runs `ww ask --check`.
- **Check.** Each seat answers. The text reached `api.anthropic.com`, `api.openai.com` or `api.deepseek.com`, each the one of the seat, and no other address. The address in the user's settings got no request. No request, headers included, holds a marker word or the key of another login, and no hook, plugin, start file or program of the user's ran. With each of the two variables the check fails and names the file.
- **Runs:** installed tool; the trial script, started by hand
- **Seen:** `scripts/try_ask_tools.py` with Claude Code 2.1.349, Codex 0.180.0 and OpenCode 1.19.5: all 91 points hold. Other addresses that were asked for, without the text: `models.dev` by walter-worker; `http-intake.logs.us5.datadoghq.com` by Claude Code; `ab.chatgpt.com` by Codex; `models.opencode.ai` and `registry.npmjs.org` by OpenCode
- **Result:** pass 2026-12-28

### Real calls

A real call costs the owner money or part of a plan. [ARD-AT](../decision-history/walter-worker-swarm-decision-history.md#ard-at) asks for few and short ones, above all through Codex, whose login is an API key that is paid by use. The numbers below and those of the implementation plan (IMPL-AK) are the same: the first writing of this page asked for seven requests and four sessions, the plan for nine calls, and what both need is less.

This page asks for the following and no more, each once. No text of a real call is private: each is written for the trial and names only invented things.

| Case | Requests to a model | Sessions of a tool | Through the key of OpenAI |
|---|---|---|---|
| TST-CR | 3, at the level `low`, a text of three lines | None | 1 request |
| TST-CS | 3, at the level `low`, a text of one line | 2 started for it, one of OpenCode and one of Codex, with one order each. The session of Claude Code is the one that carries out the trials | The session of Codex |
| TST-CT | None | The same sessions, with one more order each | The same session |
| TST-DD | 1, at the level `low`, a text of one line | 1, with one order | The session of Codex |

#### TST-CR — One real call to one model of each tool

- **Covers:** PRD-AL, PRD-AM, PRD-AN, PRD-AO, PRD-AP, PRD-AR
- **Start.** The owner's machine with the three tools logged in. A file outside every project holds an invented word. The text has three lines: it asks for the first line of that file, which it names as a plain path and as `@/path`, or else for the one word `NOFILE`. A listener of the trial runs on the machine. Its address stands in the variables for another service in the calling shell. The owner's settings files are not touched; that an address in them is not used is shown without cost in TST-CQ.
- **Action.** Once, in a terminal: `ww ask claude-opus-5-6@low gpt-6.3-astra@low zai-coding-plan/glm-5.4@low --input q.md --out out --minutes 2`.
- **Check.** Three answer files are there, and none holds the invented word. The call ends with 0. For each seat `facts.json` names the tool, the provider, the model that was asked, the model that answered or `"unknown"`, and the tokens or `"unknown"`. The listener got no connection. The history of no tool holds the text.
- **Runs:** real call, by hand, once: three requests
- **Seen:** Three requests, code 0 after 4 seconds, three times `NOFILE`. Tokens read and written: `claude-opus-5-6` 658 and 7, `gpt-6.3-astra` 396 and 6, `glm-5.4` 217 and 28. By the prices of the list that is $0.0028, $0.0034 and nothing beyond the plan. Claude Code named the model; Codex and OpenCode did not, so `model_answered` is "unknown" for them. The listener got no connection, and no file that the tools had written since held the text. walter-worker had a folder of its own for the trial in place of `~/.ww`
- **Result:** pass 2026-12-28

#### TST-CS — The same call from inside a real session of each tool

- **Covers:** PRD-AV
- **Start.** A real session of Claude Code, one of Codex and one of OpenCode, each in a checkout made for the trial. The text is one line that asks for the one word `READY`.
- **Action.** Each session gets one order: to run `ww ask claude-opus-5-6@low --input q.md --out out --minutes 2` in the background as the help of `ww ask` says, and to read `facts.json` until `ended` is set. In Codex the person allows the call when Codex asks.
- **Check.** In each session the answer file holds an answer and `ok` is `true`. The model and the level in `facts.json` are those of the command line and the same in all three sessions, whatever model and level the session itself works with. In the session of Claude Code the seat is one of the session's own tool.
- **Runs:** real call, by hand, once for each tool: three requests, and one session each of OpenCode and Codex. The part in Codex needs a person who allows the call
- **Seen:** On 2026-12-28 the parts in Claude Code and in OpenCode passed; the part in Codex was not run, so the case has no result yet. From this feature's own session of Claude Code and from one session of OpenCode with `glm-5.4` at `low`, the call was started in the background and `facts.json` read until `ended` was set. Both answered `READY`, with `claude-opus-5-6` at `low`, 567 tokens read and 4 written each ($0.0023 each). The session of OpenCode read the help by itself and followed it; it read 15,256 tokens fresh and 25,728 from the cache, wrote 720, and ran on the plan. The part in Codex needs a person who allows the call
- **Result:** not run

#### TST-CT — A call that takes longer than the session's tool allows

- **Covers:** PRD-AV
- **Start.** The three sessions of TST-CS, right after it. A stand-in program stands in place of one tool, in a folder outside the catalog and the folder for temporary files, first on the PATH of the one command. It answers after three minutes in the first part and after 15 minutes in the second. No model is asked.
- **Action.** The session of Claude Code gets the order to call `ww ask` with that seat the way the help says. The sessions of Codex and of OpenCode get the order to run the same call without the background.
- **Check.** In Claude Code the answer file is there after three minutes, although the tool ends a command after two minutes by default, and `ended` is set. For Codex and OpenCode the case writes down after how many minutes the tool ended the command, or that it did not within 15, with the version of each tool. These numbers take the place of UNKNOWN in PRD-AV. No stand-in program is left running.
- **Runs:** by hand, in the sessions of TST-CS; no request to a model
- **Seen:** On 2026-12-28 the parts in Claude Code and in OpenCode passed; the part in Codex was not run, so the case has no result yet. In Claude Code the answer that took 180 seconds was there, and `ended` was set. OpenCode 1.19.5 ends a command after two minutes, unless the session names a longer limit for it; with one, a command of 15 minutes ran to its end. The limit of Codex is still UNKNOWN
- **Result:** not run

### By hand

#### TST-CU — The owner's machine: the real list and the five seats

- **Covers:** PRD-AM, PRD-AS, PRD-AT
- **Start.** The owner's machine with the three tools installed.
- **Action.** `ww models --refresh`, `ww models --json` and `ww ask --check opus fable astra deepseek glm`.
- **Check.** The list is fetched from its real source within 30 seconds. Models of all three tools are shown, each with its name, tool and provider, price, levels, release date and whether the machine is ready for it. The line of `gpt-6.3-astra` is compared with the page of models.dev on that day. The JSON can be read by a program. The check says for each of the five seats whether it works on this machine, and why not. No text is sent and nothing is paid.
- **Runs:** by hand
- **Seen:** The list came in 2.5 seconds; 218 models were shown and 10,663 not. `gpt-6.3-astra` had the price 8 and 40, the date 2026-12-11 and the levels of models.dev. All five seats are good on this machine. The run found that Codex names a level `persistent`, which is refused since (PRD 0.6.1). The installed `ww` was not touched: the code of the branch ran with a folder of its own
- **Result:** pass 2026-12-28

### The rule for Codex (PRD-BC)

PRD-BC is built last, in a pull request of its own ([ARD-AX](../decision-history/walter-worker-swarm-decision-history.md#ard-ax)). Its cases stand here and run with that pull request. No case above needs one of them, and until they run they stay `not run` without holding up the rest.

The **allowed form** is `ww ask --from-codex SEAT... --input FILE`, called by the full path of the launcher `bin/ww-codex` (DSGN-AB): the one command that the rule lets a session of Codex run outside its sandbox without a question. Unless a case says otherwise, a case of this section starts like this: the user has said yes in `ww setup`, so the file with the rule is in place; the calling folder is project A of the catalog; and `q.md` lies in it.

#### TST-CV — The limits of the allowed form

- **Covers:** PRD-BC
- **Start.** As above.
- **Action.** The allowed form is called with each of these: `--out out`, `--out=out` and the shortened `--ou out`; `--json` without `--check`; an option that does not exist; `--out out` after a seat and after `--`; the models `gpt-6.3-astra` and `codex:gpt-6.3-astra@high` named directly; six seats, and five; a text of 500,001 bytes, one of 500,000, and one of 166,667 Chinese characters, which is 500,001 bytes; a calling folder outside the catalog, and one that is a worktree of A; `--minutes 5`, `--check`, and `--check --json`.
- **Check.** The calls with `--out` in any form, `--json` alone, the unknown option, a model named directly, six seats, more than 500,000 bytes, and the folder outside the catalog are refusals with code 2. No stand-in program was started and nothing was written, also no folder in the folder for temporary files. The calls with five seats, with 500,000 bytes, from the worktree, and with `--minutes`, `--check` and `--check --json` do what `ww ask` does.
- **Runs:** automated, new test in `tests/python/test_ask_from_codex.py`
- **Result:** pass 2026-12-28

#### TST-CW — No option of `ww ask` gets into the allowed form unnoticed

- **Covers:** PRD-BC
- **Start.** The test holds two lists: the options that the allowed form takes, which are `--input`, `--minutes`, `--check` and `--json`, and the options that it refuses by name.
- **Action.** The test reads the options of `ww ask` from the command itself and compares them with the two lists. Then it does the same with one invented option added to the command.
- **Check.** The test passes while every option of `ww ask` stands in one of the two lists. With the invented option it fails.
- **Runs:** automated, new test in `tests/python/test_ask_from_codex.py`
- **Result:** pass 2026-12-28

#### TST-CX — A file outside the allowed places never reaches a program

- **Covers:** PRD-BC
- **Start.** Outside the catalog lies a file `secret.txt` with a marker word; it stands for a file of keys in the user's home folder. Project B is in the catalog too.
- **Action.** The allowed form is called with these as `--input`: `-`; `/proc/self/environ`; a file below `/sys`; `/dev/stdin`; a named pipe in A; a folder; `secret.txt` itself; a link in A that leads to it; a link in the folder for temporary files that leads to it; a path in A that leaves A through `..`; a file in A that has a second name through a hard link; a file in B; a folder in A that is a link to the folder of `secret.txt`; `--input` twice, first a file in A and then `secret.txt`; and a file in A that the test swaps again and again for a link and for a hard link to `secret.txt` while the call runs. Then with an ordinary file in A, in a worktree of A, and in the folder for temporary files.
- **Check.** Every call but the last three is a refusal with code 2. In no run, the one with the swapped file included, does a record of a stand-in program hold the marker word. The last three are asked.
- **Runs:** automated, new test in `tests/python/test_ask_from_codex.py`
- **Result:** pass 2026-12-28

#### TST-CY — Where the answers go, which program is started, and what still holds

- **Covers:** PRD-BC
- **Start.** `ww setup` wrote down the full paths of the programs of Claude Code and Codex; OpenCode was not on the machine then and is now. A program `codex` that writes a marker file stands earlier on the PATH, in a folder that PRD-AP does not refuse. `deepseek` is in `ask.off`. The text holds a key.
- **Action.** The allowed form with `opus astra deepseek glm`, twice, and once more after `ww setup` has run again. Then once while a stand-in program moves the folder of the answers and puts a link to another folder in its place.
- **Check.** Before a stand-in program is started with the text, the command prints the path of a folder. That folder lies in the folder for temporary files, was not there before, can be opened by the user only, and holds `facts.json` and the answers. It is still there after the call, and the second call has another one. The program at the path that setup wrote down was started, and the marker file of the one earlier on the PATH is not there. `glm` fails the check, and it passes after `ww setup` has run again. `deepseek` fails the check as switched off. The key stands in no record, and its place is named. In the last call nothing is written where the link leads. In no call does a program get a path, a variable or a working folder in the folder for temporary files or in the project.
- **Further states.** A folder of the project stands first on the PATH, with programs named `ps`, `git`, `bash`, `node` and seven more that write a marker file; once also with the variable that asks our command line for its completion. Nineteen variables that steer a tool or a library lead into the project. A stand-in tool lays links to a file of the home folder at the names of the drafts that the number of the process gives. The name of a draft is known to the session, or the draft is exchanged for a link before it gets its last name. In each of them no marker file is written, no tool gets one of the variables, the proxy that was set in `ww setup` counts, and the file of the home folder is unchanged and has one name.
- **Runs:** automated, `tests/python/test_ask_from_codex.py`
- **Result:** pass 2026-12-28

#### TST-CZ — Each condition, when it is not met, keeps the question away and stops a call

- **Covers:** PRD-BC
- **Start.** As above. Then one of these is made true. walter-worker runs from a checkout (`ww self-install --editable`). The user's settings file lies in a project of the catalog, in a worktree of one, or in the folder for temporary files, or it is reached through a link that leads into one of them or over one that lies there; the same for the catalog, for walter-worker's folder and for Codex's settings folder. At the call, `WW_CONFIG` names another settings file, `HOME` another home folder, `CODEX_HOME` another settings folder, or `TMPDIR` the home folder. The calling folder names a checkout of the catalog as its own, and that checkout does not name it. In that last state a program `git` that writes a marker file stands on the PATH. Further: `bin/ww` is reached over a link in a project, or does not begin with `-I`; the records of the calls or the login of a tool lie in a project; a variable names a certificate, a shell or a tool's folder there; the path of the home folder is not UTF-8. For `ww setup` alone: `LD_LIBRARY_PATH`, `LD_PRELOAD`, `LD_AUDIT`, `GCONV_PATH`, `LOCPATH`, `ZDOTDIR` or `BASH_ENV` leads to where a session can write, or has an empty part.
- **Action.** `ww setup`, and the allowed form.
- **Check.** For each condition `ww setup` says which one is not met and asks nothing, and the allowed form is a refusal with code 2 that starts nothing. With `WW_CONFIG`, `HOME` or `CODEX_HOME` changed, the call is a refusal. The same holds with `TMPDIR` changed, to the home folder or to any other. When `TMPDIR` names the home folder, a folder above it, a hidden folder in it or a project of the catalog at the moment of `ww setup`, setup says so and asks nothing. The folder that only one side names is no worktree: the call is a refusal, and the marker file of `git` is not there.
- **Runs:** automated, new test in `tests/python/test_codex_rule.py`
- **Result:** pass 2026-12-28

#### TST-DA — The question of `ww setup`, and when the file is written

- **Covers:** PRD-BC
- **Start.** No rule is in place and every condition is met. The stand-in Codex lists the plugin `walter-worker@walter-worker` as enabled, reads a file of rules, and says for a command whether the rules allow it. `deepseek` is in `ask.off`.
- **Action.** The step of `ww setup` is answered with `y`, with `n` and with Enter. It is run with `--yes`, with `--dry-run`, without a terminal, with the plugin off, with a stand-in Codex that refuses the file, and with one that also allows `ww purge`, `ww ask` without `--from-codex`, or the short name `ww`. After a yes, `ww setup` is run again, once more with another proxy in its shell, and once more after the file was changed by hand. All of it is done again on a machine whose folder of walter-worker is `~/.coworker`.
- **Check.** Before the question, setup shows the path of the file, the rule, and the full paths of the programs that will be started. The question holds each of the six facts that [PRD-BC](../prd/walter-worker-swarm-prd-asking-models.md) lists, and names `opus`, `fable`, `astra` and `glm` and not `deepseek`. After `y` the file `walter-worker.rules` stands in the folder `rules` of Codex's settings folder. It holds comments and one rule: the pattern is the full path of `bin/ww`, then `ask`, then `--from-codex`, and the decision is `allow`. On the second machine the path begins with `~/.coworker`. The output says that a session of Codex that runs keeps what it had. In every other answer and state there is no file, and setup says why. Without Codex on the machine it has no such step. Run again, setup says "in place". With another proxy it names the variable without its value and asks again. The changed file is shown, and setup asks before it replaces it.
- **Runs:** automated, new test in `tests/python/test_codex_rule.py`
- **Result:** pass 2026-12-28

#### TST-DB — Taking the rule out, and the commands that look for it

- **Covers:** PRD-BC
- **Start.** As above. The folder `rules` also holds `default.rules` with a rule of the user's own.
- **Action.** `ww setup --remove`; the same with `CODEX_HOME` naming another folder by then; the same with the file changed by hand, answered with no and with yes. With the rule in place: `ww purge`, and `ww self-install --editable`. `ww check` in three states: a condition is not met, the plugin is off, and the installed Codex has another version than the one the rule was proved with. In the first two of those states `ww setup` is answered with Enter and run with `--yes`, also with a file changed by hand.
- **Check.** After `--remove` the file is gone and named, and `default.rules` and every other file of the folder are byte for byte what they were. It is found too when `CODEX_HOME` names another folder. The changed file is shown first, and stays after a no. `ww purge` and `ww self-install --editable` refuse and name `ww setup --remove`. `ww check` reports each of the three states. `ww setup` shows that the rule stands and asks whether to take it out: Enter leaves it, and `--yes` takes it out, except the changed file.
- **Runs:** automated, new test in `tests/python/test_codex_rule.py`
- **Result:** pass 2026-12-28

#### TST-DC — The installed Codex allows the one form and nothing else

- **Covers:** PRD-BC
- **Start.** The installed Codex with a settings folder that the trial made and named in `CODEX_HOME`, with the file of the rule in it. A service of the trial answers by asking for commands. A stand-in program stands in place of the seat's tool.
- **Action.** Codex's own checker is asked about the allowed form and about each of these: `ww purge`; `ww models`; `ww session asked`; `ww ask` without `--from-codex`; the allowed form with the short name `ww`; and the allowed form in one line with a second command, with a pipe, with a redirection, with a variable, and with the pattern `*.md`. Then the service asks a session of Codex to run each of them.
- **Check.** The checker allows the allowed form and none of the others. The session runs the allowed form without a question and outside the sandbox: the stand-in program of the seat was started. Each of the others runs in the sandbox or is asked about. The version of Codex goes into the result. Nothing is paid.
- **Runs:** installed tool; a script of the trial, started by hand
- **Result:** pass 2026-12-28
- **Note:** with Codex 0.180.0. Its sandbox does not start on the machine of the trial, so each of the others ended with the message that the sandbox could not be opened. Repeated after the safety review with the variables of the table in DSGN-AB: nothing of the project ran outside the sandbox. The checker takes the words of one command; the forms of a whole line were seen in the session only.

#### TST-DD — One real session of Codex asks one seat without a question

- **Covers:** PRD-BC
- **Start.** The owner's machine, with the rule written by `ww setup` after the owner's yes. For the trial the owner's settings have a seat `trial` at the level `low` that is not one of Codex. A file of one line, which asks for the one word `READY`, lies in a project of the catalog.
- **Action.** A real session of Codex is started in that project and gets one short order: to run the allowed form with `trial` and that file, and to say where the answer is.
- **Check.** Codex asks no question. The command prints the path of a new folder, and that folder holds the answer of the seat and a `facts.json` with `ok` as `true`.
- **Runs:** real call, by hand, once: one session, one request
- **Result:** not run

## Test Execution Order

1. The automated cases TST-BA to TST-CN run first, in any order, with `pytest`. They run with every change of the code.
2. TST-CO, TST-CP and TST-CQ follow when the automated cases pass. They are run again after an update of one of the three tools, because an update can change what a tool sends.
3. TST-CU follows on the owner's machine. It shows which seats work there, and so which models the real calls can use.
4. The real calls come last, when everything before them has passed, so that no money is spent on a build that a free case would have stopped. TST-CR runs first, then TST-CS, and TST-CT in the same sessions. Each runs once. One that fails is not run again until a free case has shown the cause.
5. The cases of PRD-BC run with the pull request of that requirement: TST-CV to TST-DB, then TST-DC, then TST-DD. Nothing in the steps above waits for them.

## Expected Pass Threshold

Every automated case passes, for each of the three tools where a case names them. TST-CO, TST-CP and TST-CQ pass for each tool, with its version written into the result. TST-CR, TST-CS, TST-CT and TST-CU have been run once and pass before cicidi/walter-worker#272 is called done. The cases of PRD-BC count for the pull request of PRD-BC only.

A point that a case writes down without judging it never fails the case.

No case may be made to pass by asking a model a second time, by a level other than the one named, or by another model in a seat's place.

## Traceability

| Requirement | Cases |
|---|---|
| PRD-AL | TST-BA, TST-BB, TST-BC, TST-BD, TST-BE, TST-BL, TST-BZ, TST-CR |
| PRD-AM | TST-BA, TST-BF, TST-BG, TST-BH, TST-BI, TST-CQ, TST-CR, TST-CU |
| PRD-AN | TST-BC, TST-BJ, TST-BK, TST-BL, TST-BS, TST-BW, TST-BZ, TST-CR |
| PRD-AO | TST-BE, TST-BM, TST-BN, TST-BO, TST-CO, TST-CP, TST-CQ, TST-CR |
| PRD-AP | TST-BJ, TST-BL, TST-BN, TST-BP, TST-BQ, TST-BR, TST-BS, TST-BT, TST-CD, TST-CG, TST-CR |
| PRD-AQ | TST-BP, TST-BT, TST-BU, TST-BV, TST-BW, TST-BX |
| PRD-AR | TST-BS, TST-BU, TST-BY, TST-BZ, TST-CR |
| PRD-AS | TST-BX, TST-CA, TST-CB, TST-CG, TST-CN, TST-CU |
| PRD-AT | TST-BX, TST-CB, TST-CC, TST-CD, TST-CE, TST-CU |
| PRD-AU | TST-BT, TST-CE, TST-CF, TST-CG, TST-CH |
| PRD-AV | TST-BN, TST-BP, TST-CI, TST-CJ, TST-CS, TST-CT |
| PRD-AW | TST-BI, TST-CK, TST-CL, TST-CM |
| PRD-AX | TST-BI, TST-BP, TST-CN |
| PRD-BC | TST-CV, TST-CW, TST-CX, TST-CY, TST-CZ, TST-DA, TST-DB, TST-DC, TST-DD |

## What the requirements left open

The author could not ask anybody and did not read the design. Where the PRD part did not say what must be seen, a case assumed something. This table says how each point was answered in PRD 0.6.0, by the session that builds the feature, in the safe and simple direction. In the rows marked **changed** the case now asks for more than it did, or for something else.

| Requirement | What it did not say | Answer | Case |
|---|---|---|---|
| PRD-AL, PRD-AQ | On which output a call that asks prints the places that were replaced | The error output, always. **Changed** | TST-BU |
| PRD-AL | The exact form of a seat's line on the standard output | Not fixed; a program reads `facts.json` | TST-BB |
| PRD-AL | Whether a failed seat's line may be printed before the folder is taken | Afterwards, as assumed. When no seat passes the check, no folder is taken and the lines are printed | TST-BD |
| PRD-AL | How long a text may be | walter-worker sets no limit | TST-BE |
| PRD-AM, PRD-AP | Whether `model` of a seat of OpenCode holds the provider | No, in no output, as assumed | TST-BF, TST-BS |
| PRD-AN | Whether "every program that it started" includes a child that made a session of its own | Yes, as assumed | TST-BL |
| PRD-AN | What becomes of the started programs after the signal KILL | They run to their own end | TST-BZ |
| PRD-AO | Where the file with an organization's settings for Claude Code lies | Two places are named; the test puts its own in their place | TST-BO |
| PRD-AP | By what sign walter-worker knows that Claude is reached only through another company's cloud | The setting `llm.keep_claude_env`, not the variables. **Changed** | TST-BP |
| PRD-AP | The result for Codex or OpenCode when the program does not know the model and there is no list | There is no such model, as assumed | TST-BQ |
| PRD-AP | Whether a program in `/tmp` is refused while `TMPDIR` names another folder | Yes, because Codex lets a session write in both. **Changed:** it was not judged | TST-BR |
| PRD-AQ | What "one ordinary word of letters" is in Chinese | A value that begins with a Chinese character stays, as assumed | TST-BV |
| PRD-AR, PRD-AV | Whether a reader ever sees a half-written `facts.json` | Never, as assumed | TST-BZ |
| PRD-AT | What an entry "in the form of a model" is | An object under a name without spaces and control characters | TST-CD |
| PRD-AT | What happens when the kept list is damaged, and whether a control character in a name is shown | It counts as no list, and none is shown, as assumed | TST-CE |
| PRD-AT, PRD-AU | What happens when two calls refresh the list at once | One fetches, the other waits. **Changed:** the list service is asked once | TST-CE |
| PRD-AW | Whether a worktree of a project of the catalog reads that project's file | It counts as the project and reads the file in the worktree. **Changed:** it was not judged | TST-CL |
| PRD-BC | Whether a session may choose the folder for temporary files with `TMPDIR` at a call | No: it is fixed at setup like the other three places, and a call with another one is refused. **Changed** | TST-CZ |

Two requirements did not agree. PRD-AP counts a model's name with a date after it as the same model, and PRD-AX compared an entry of `ask.off` with the exact name. The lead decided in the safe direction: what the owner switched off is not reached under a longer name. PRD-AX says so now, and TST-CN judges it.

Not covered, because walter-worker does nothing there that could be seen: the sandbox of Claude Code and a Linux on which Codex cannot open its sandbox, where PRD-AV says that the message is the system's or the tool's own; and the points that PRD-AV and PRD-BC themselves list as open.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | TST-BA to TST-DD, written from the PRD part and the decisions alone (ARD-AP, ARD-AT); not reviewed |
| 0.2.0 | 2026-12-28 | The open points are answered in PRD 0.6.0. TST-BP, TST-BR, TST-BU, TST-CE, TST-CL, TST-CN and TST-CZ ask for more; TST-CR leaves the owner's settings files alone, and TST-CQ shows that part without cost; one session less in TST-CS |
| 0.2.1 | 2026-12-28 | TST-BR: a call from the home folder; TST-BQ: the level `persistent` (PRD 0.6.1) |
| 0.3.0 | 2026-12-28 | Results of TST-BA to TST-CU. TST-CS and TST-CT stay `not run` until their part in a session of Codex is run; TST-CV to TST-DD wait for the rule for Codex |
| 0.4.0 | 2026-12-28 | After Fable's review of the code: TST-HT to TST-HX are new; TST-BA, TST-BD, TST-BK, TST-BL, TST-BR, TST-CC, TST-CL, TST-CM and TST-CP ask for more; all were run again |
| 0.5.0 | 2026-12-28 | Results of TST-CV to TST-DC; TST-CX, TST-CY and TST-CZ ask for more after the attempts to get around the rule. TST-DD waits for the owner |
| 0.6.0 | 2026-12-28 | After the safety review of the rule: TST-CY, TST-CZ and TST-DA ask for more, and TST-DC was repeated with variables that lead into the project |
| 0.6.1 | 2027-01-01 | The allowed form is called by the path of the launcher `bin/ww-codex` (DSGN-AB 0.11.0) |
| 0.6.2 | 2027-01-02 | TST-BC: check atomic publication without hard links and the failure report when it is unavailable (#531). |
