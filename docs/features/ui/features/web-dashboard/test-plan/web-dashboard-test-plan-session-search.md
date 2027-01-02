---
feature: web-dashboard
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Web Dashboard — Test Plan: search the text of recorded sessions

This is a part of the [test plan](web-dashboard-test-plan-session-history.md). It tests the [design part on the search](../design/web-dashboard-design-session-search.md) and the [PRD part](../prd/web-dashboard-prd-session-search.md).

## Test Cases

| ID | Covers | What is checked | How it runs | Result |
|---|---|---|---|---|
| **TST-FJ** | PRD-DN, PRD-DO | In a database with English and Chinese messages, a search finds a session by an English word, by a Chinese phrase, by a Chinese word of two characters, by one character, and by two terms together; capital letters do not matter; a term with a space is found only where its words stand together | `tests/python/test_session_search.py`, new | pass 2026-12-25 |
| **TST-FK** | PRD-DO | Terms that hold `*`, `-`, `:`, `%`, `_`, `AND`, `OR`, `NOT`, brackets, and a quote sign are found as text where a message holds them, find nothing where none does, and raise no error; a term that begins with `-` is found when it is typed after `--` | `tests/python/test_session_search.py`, new | pass 2026-12-25 |
| **TST-FL** | PRD-DR, PRD-DT | A message stored by the transcript import, by the import of a hook directory, and by the OpenCode import is found by the next search with no step in between. A transcript only grows, and the rows a second import adds are found. After the OpenCode import runs again and replaces the text of a message, the old text is not found and the new text is. After `ww analytics repair` removes a session, its text is not found. A search adds no table and no row to the database | `tests/python/test_session_search.py`, new | pass 2026-12-25 |
| **TST-FM** | PRD-DU | After an install into a temporary home, `ww --help` and `coworker --help` print the same text except for the name, and the name `ww` is linked in the two folders where `coworker` is; after the program is removed, neither name is left; `ww search` and `coworker search` give the same output | `tests/python/test_session_search.py`, `test_installer.py`, `test_purge.py`, and `ww --help` on the built wheel in CI | pass 2026-12-25 |
| **TST-FN** | PRD-DP, PRD-DT | Each session listed has its date, project, tool, number of messages found, and a piece of text of at most 160 characters that holds the term in square brackets and no new line; a Claude Code session with a transcript shows the command DSGN-I gives for it, one without shows DSGN-I's reason; an OpenCode session that OpenCode still holds and whose folder is gone shows its command and the note; a message that holds an API key is listed with the key replaced, as text and as JSON, and so is a key in the session's name; control characters are printed as spaces; no process is started | `tests/python/test_session_search.py` | pass 2026-12-25 |
| **TST-FO** | PRD-DQ | `--project` keeps only that project's sessions; `--since` keeps only messages of that day and later, counted in local time; `--limit` cuts the list, and a cut list says that there are more; the session with the newest found message comes first; a limit of 0 or 101 and a date that is not a date are refused with exit code 2, and so are bytes that are not UTF-8 and a day too far away to count from, without a Python error; `<name>-worktrees` finds the sessions of `<name>` | `tests/python/test_session_search.py`, new | pass 2026-12-27 |
| **TST-FP** | PRD-DS, PRD-DQ | A search for words no message holds prints one line with the words and no session, with exit code 0, and with `--json` an object whose `sessions` is empty; with `--json` the output of a search with finds parses and has the fields of DSGN-DR; under a project without sessions the command says so on standard error and names the projects that have some; no words, or one empty argument, give exit code 2; a database that does not exist gives exit code 1 and is not created; typed as `ww search "two words"`, the command finds the phrase and not a message that holds the two words apart | `tests/python/test_session_search.py`, new | pass 2026-12-27 |
| **TST-FQ** | PRD-DN to PRD-DU | On the owner's database, on a build of the branch: a phrase from the first prompt of a known session finds that session in under one second; the command printed with it resumes the session in a terminal; a search for a made-up word lists nothing. The search stores nothing (TST-FL), so the database is only read | By hand: run the three searches, time the first with `time`, paste the command | not run: the three searches pass on 2026-12-25 (0.15 seconds; the folder and the transcript of the printed command exist); on 2026-12-26 a command of this kind, copied from the list of a search, was run on a session made for the test and resumed it. Pasting the command of an older session is left to the owner |
| **TST-FW** | PRD-DY | In a project of the catalog whose build has `ww`, the note for the model names `ww search`, says to use it when CLAUDE.local.md and the tracker do not answer, and says the resume command is for the user; when the `ww` on the `PATH` is another program, or none is there, the note gives the built one by its full path; with no `ww` built, and outside the catalog, nothing is said about the search | `tests/hooks/on-session-start.bats` | pass 2026-12-25 |
| **TST-FX** | PRD-DZ, PRD-EA | The line of the bar is divided as DSGN-DY says; the route gives the finds of `ww search` with the summary, the first prompt, and the resume command of each session; the filters, "Only mine" among them, narrow it; a key in the text found is replaced; a database that does not answer gives 503 with the reason | `tests/python/test_session_search.py` | pass 2026-12-26 |
| **TST-FY** | PRD-DZ | In a browser the columns stand in the order of DSGN-DX, the newest find first, and the button puts the resume command on the clipboard | `tests/browser/test_pages.py` | pass 2026-12-26 |
| **TST-FZ** | PRD-DZ, PRD-EA | The words stay on a reload and on a change of a filter; a phrase in quotes, words no message holds, and signs of a search language each give what DSGN-DX says; "Clear search" brings the list back | `tests/browser/test_pages.py` | pass 2026-12-26 |
| **TST-GA** | PRD-EA | Sessions of a script are found, and not with "Only mine"; a session that runs now has no button | `tests/browser/test_pages.py` `test_a_search_finds_what_a_script_ran_and_hides_the_command_of_a_running_session` | pass 2026-12-26 |

## Test Execution Order

The concurrent-write case of TST-FN passed on 2027-01-02. It commits a deletion or insertion on a second SQLite connection between the count and excerpt queries for a Codex session. The result reports its count, time and excerpt from the original snapshot. The read connection closes after success and after a failed excerpt query. The case is covered by `test_codex_search_reads_counts_and_snippets_from_one_snapshot` in `tests/python/test_session_search.py`.

The automated cases run with the rest: `python -m pytest tests/python tests/analytics tests/browser`. TST-FW runs with `bats tests/hooks/`. TST-FQ runs last, on the branch before the merge.

## Expected Pass Threshold

Every case passes. A case that fails stops the delivery of its task.

## Traceability

| Requirement | Cases |
|---|---|
| PRD-DN | TST-FJ, TST-FQ |
| PRD-DO | TST-FJ, TST-FK, TST-FQ |
| PRD-DP | TST-FN, TST-FQ |
| PRD-DQ | TST-FO, TST-FP, TST-FQ |
| PRD-DR | TST-FL, TST-FQ |
| PRD-DS | TST-FP, TST-FQ |
| PRD-DT | TST-FL, TST-FN, TST-FQ |
| PRD-DU | TST-FM, TST-FQ |
| PRD-DY | TST-FW |
| PRD-DZ | TST-FX, TST-FY, TST-FZ |
| PRD-EA | TST-FX, TST-FZ, TST-GA, TST-HH |
| PRD-FF | TST-FW |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | Created with TST-FJ to TST-FQ |
| 0.2 | 2026-12-25 | After the review: no index, so TST-FL tests the reading and TST-FM the name `ww`; secrets, time zone, invalid values, and arguments are tested |
| 0.3 | 2026-12-25 | Results of the first run; TST-FL names the import that replaces; TST-FM as it is run |
| 0.4 | 2026-12-25 | TST-FW, the note at the start of a session |
| 0.5 | 2026-12-26 | Moved from a part of the analytics-dashboard test plan (ARD-DO) |
| 0.6 | 2026-12-26 | TST-FX to TST-GA, the search bar; a copied command was run (TST-FQ) |
| 0.7 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.8 | 2026-12-26 | Traceability of PRD-FF |
| 0.9 | 2026-12-26 | PRD-EA: TST-HH |
| 0.10 | 2026-12-26 | TST-GA names its test and passed; TST-FX: "Only mine" |
| 0.11 | 2026-12-27 | TST-FO and TST-FP: a project without sessions, `<name>-worktrees`, bytes that are no text, days too far away |
| 0.11.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.11.2 | 2026-12-27 | TST-FM names both programs, `ww search` and `coworker search` |
| 0.12.0 | 2026-12-27 | TST-FO: a cut list says that there are more |
| 0.12.1 | 2027-01-02 | TST-FN records the concurrent-write search regression (#465) |
