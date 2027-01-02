---
feature: web-dashboard
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Web Dashboard — Design: search the text of recorded sessions

This is a part of the [session history design](web-dashboard-design-session-history.md). It says how the words of recorded sessions are searched and what the search command gives back. The requirements are in the [PRD part](../prd/web-dashboard-prd-session-search.md), and the decisions in the [decision history part](../decision-history/web-dashboard-decision-history-06-session-search.md). Terms such as full-text index and trigram are explained where they first appear and in the [terms of the dashboard design](web-dashboard-design.md#terms).

## DSGN-DM — What was measured

These facts were measured on 2026-12-25 on this machine, with SQLite 3.46.1 (session `dcaf382f`; tracker ticket 95). The owner's analytics database was only read. The index was built from that database's text, in a scratch file. The design rests on these facts. Code is cited at commit `a1f5e4c`.

| What | Result |
|---|---|
| Messages, all of the types `user` and `assistant` | 27,721 in 571 sessions, 11.5 MB of text; the database file is about 240 MB |
| Reading every message for one term, for two terms, and for a Chinese word of two characters | 7 to 13 milliseconds |
| Reading every message, then grouping by session and taking the newest ten | 6.5 milliseconds |
| Text added in the month that added most | 5.2 MB |
| Time to build a full-text index from all messages | 1.3 seconds |
| Size of that index | 50 MB, of which about 16 MB is a second copy of the text |
| A search through the index for words of three or more characters | Under 1 millisecond or close to it, for English words and for Chinese phrases |
| A search through the index for the two-character word 前缀 | No message found, although 32 sessions hold it |
| `ww analytics --help`, from start to end | 0.10 seconds |
| An index that the database itself keeps up to date, after a row is replaced with `INSERT OR REPLACE` under SQLite's default settings | The index keeps the old text beside the new: a search finds text that is gone |

Two of the four statements that insert messages replace rows in that way (`auto_import.py:616`, `import_data.py:133`); the other two insert only rows that are new (`auto_import.py:358`, `import_data.py:151`).

## DSGN-DN — The search reads the messages; there is no index

A search reads the text of the stored messages at the moment it runs. It looks at every row of `messages` that has text, together with the session the row belongs to. Nothing is stored for the search: no second table, no copy of the text, and nothing that an importer would have to keep up to date. The database is opened for reading only. While it is read, SQLite may put two helper files without text beside it; the next program that writes the database removes them.

Two things follow. A message is found as soon as the import that stored it has ended, because the search reads the table the import wrote. A message that was replaced or removed is not found, because its text is no longer there. This implements PRD-DN and PRD-DR.

Reading everything is fast enough. It took 7 to 13 milliseconds (DSGN-DM), and the requirement is under one second. If text kept arriving at the rate of the fullest month, 5.2 MB a month, it would be more than ten years before a search took a second. This is an estimate from the two measured figures. As built, with secrets replaced, a search takes 14 to 90 milliseconds on this database (review of 2026-12-25), so a second is two years away at the earliest.

The alternative is a full-text index, which is a table that lists, for each piece of text, the rows that hold it, so that a search does not read every row. SQLite builds one with its module FTS5. For text without spaces between words, such as Chinese, the index is made of trigrams, which are runs of three characters. The first version does not have one (QUES-CO), for reasons that were measured:

| What an index would bring | What it would cost |
|---|---|
| An answer in under 1 millisecond in place of 7 to 13 | 50 MB of disk beside 240 MB |
| A score that says how well a message fits the words | A term of one or two characters has no trigram and is not found through the index. The reading of DSGN-DP would be needed in any case, and most Chinese words are that short |
| Nothing more | The index goes wrong without an error when a row is replaced (DSGN-DM), and two importers replace rows |

An index can be added later behind the same command, without a change to what the owner types.

What `messages` does not hold is not searched. Tool results are in another table, and the [analytics listener](../../../../analytics-listener/design/analytics-listener-design.md)'s design says which prompts and replies are stored.

## DSGN-DO — Secrets in the text that is shown

The listener stores prompts as they were typed, so a prompt can hold a key or a password (its DSGN-E; its QUES-A is open). The search command sends nothing anywhere. But when Claude runs it in a session, the text it prints becomes part of that session and goes to the provider of the session's model.

So before a piece of text is printed, as text or as JSON, the keys, tokens, and passwords in it are replaced. The same is done to the name of the session, and control characters are printed as spaces. The program already has this redaction and uses it where text leaves the machine, in the handoff and in the outcome summary. Its patterns are fixed, so it can miss a secret of a form it does not know (QUES-CR). The Session page shows the same text as it was stored, to the owner only. This implements PRD-DT.

## DSGN-DP — What a query finds

The words typed after the command are the query. Each argument is one term. The shell hands over what is typed inside quotes as one argument, so `ww search "session search" orca` has two terms: the text `session search` with its space, and `orca`. An argument is not divided again at its spaces.

A message is found when its text holds every term, anywhere in it and in any order. The letters A to Z count the same in capitals and in small letters. A session is found when one of its messages is found (QUES-CQ).

Every term is searched as plain text, whatever its length. Signs that a search language would read as instructions, such as `*`, `-`, `:`, `%`, `_`, `AND`, and a quote sign, are looked for as the characters they are. The terms reach the database as values of the query and are never written into its text. This implements PRD-DO.

The sessions found are ordered by time: the session whose newest found message is newest comes first. That newest found message is the session's best message, the one DSGN-DQ shows. Session selection, counts, times and excerpts use one read snapshot, including when an import or repair commits while the search runs.

`--project <name>` keeps the sessions whose recorded project is that name. The folder that holds a project's checkouts, `<name>-worktrees`, stands for the project, as in the memory search. `--since <YYYY-MM-DD>` keeps the messages of that day and later; the day is counted in the local time of the machine, and the database stores times in UTC. `--limit <n>` gives at most that many sessions. It is 10 when it is not given, and a number under 1 or over 100 is refused. This implements PRD-DQ.

## DSGN-DQ — What a session found shows

Each session found is shown once, with:

- the first eight characters of its id, the date of its best message in local time, its project, and the tool it ran in;
- its feature and its name, when they are recorded;
- the number of its messages that were found;
- a piece of the text of its best message: at most 160 characters around the first place where a term appears, with the term marked by square brackets, new lines turned into spaces, and secrets replaced (DSGN-DO);
- the command that resumes it and the note that goes with it, or the reason there is none.

The resume command is the one the Session history gives, from the same code ([Session page](web-dashboard-design-session-page.md#dsgn-i), DSGN-I). The search adds no rule of its own to it. DSGN-I gives a command together with a note when a session can be resumed but its folder is gone, and it gives neither for a session of a tool it has no command for. To do this, DSGN-I reads the names of the transcript folders and OpenCode's list of sessions. The search prints the command and never runs it. This implements PRD-DP and PRD-DT.

## DSGN-DR — The command

```
ww search <term>... [--project <name>] [--since <YYYY-MM-DD>] [--limit <n>] [--json]
```

The command is `ww search` (ARD-DK). `ww` is the name of the program, and `coworker` is its older name (walter-worker PRD-X). Both names start the same program, so `ww search` is the same command. The installer puts the name `ww` where it puts `coworker`, and removing the program removes both; the feature [install and uninstall](../../../../install-and-uninstall/design/install-and-uninstall-design.md) owns these links. The database is found as the listener finds it (its DSGN-C). This implements PRD-DU.

| Case | What the command does |
|---|---|
| Sessions are found | Prints them as DSGN-DQ says and ends with exit code 0. When more sessions have a find than `--limit` lists, a last line says so |
| No message holds the terms | Prints one line that says so, with the terms and with the project and the date when they were given, lists nothing, and ends with exit code 0 |
| No session is recorded under the project given | Says on standard error that this says nothing about the words, with at most 12 names that have sessions, and ends with exit code 0. With `--json` the object with an empty list is printed as well |
| No words are given, or every argument is empty or only spaces | Prints how the command is used and ends with exit code 2 |
| An option has a value that is not allowed: a limit under 1 or over 100, a date that is not `YYYY-MM-DD` or that the clock cannot count from, or bytes that are not UTF-8 | Says which value is wrong and ends with exit code 2 |
| A term begins with `-` | It is typed after `--`, as in `ww search -- --resume`. Without `--` the command reads it as an option and ends with exit code 2 |
| The database does not exist | Says where it looked, creates nothing, and ends with exit code 1 |
| The database cannot be read, because another program holds it locked for more than five seconds or the file is damaged | Says so and ends with exit code 1 |

With `--json` the command prints one JSON object and nothing else: `query` with the terms, `sessions`, a list that is empty when nothing is found, and `more`, true when `--limit` left sessions out. Each session has `id`, `ide`, `project`, `feature`, `name`, `created_at`, `matched_at`, `matches`, `snippet`, and `resume`. `created_at` is the stored time of the session and `matched_at` that of its best message, both in UTC. `resume` holds `command` and `reason` as DSGN-I gives them: both can be set, and both are null for a session of a tool that DSGN-I has no command for. This implements PRD-DQ and PRD-DS.

## DSGN-DV — The note at the start of a session

At the start of a session the hook `on-session-start.sh` gives the model a note. In a project of the catalog the note names `ww search` and says what it lists. It says to use the search when CLAUDE.local.md and the tracker do not say what an earlier session decided or did. That is the order the owner set (ARD-DN). It also says that the search finds words that were said and not their meaning, that the words of a query must appear in one message, and that words in one pair of quotes are one phrase. It says that the printed command is for the user to run, and that what is found was said at that time and can be out of date.

The note says nothing about the search until the build has the name `ww`. A `ww` on the `PATH` that is not the built one is another program; the note then gives the built one by its full path, `~/.ww/bin/ww`. It does the same when no `ww` is on the `PATH`. Outside the catalog the model is told nothing (install-and-uninstall DSGN-L). This implements PRD-DY.

This clause covers PRD-FF.

The note does not name the memory search.

## DSGN-DX — The search bar of the Session history

The bar is above the table of the [Session history](web-dashboard-design.md#dsgn-b). Enter searches, and "Clear search" brings the full list back. The words are part of the address of the page (`#/sessions?q=…`), so a reload, the back button, and a change of a filter keep them.

The page calls `GET /api/v2/sessions/search?q=…` with the filters of the page. The route uses the search of DSGN-DN and DSGN-DP, the redaction of DSGN-DO, and the resume command of DSGN-I. It has no search of its own. The answer holds `terms`, `most`, and `rows`. At most 100 sessions are listed, the limit of the command. When that many are found, the page says to add a word.

| Column | What it shows |
|---|---|
| Time | When the newest message found was written, to the second, in local time. The list is in this order |
| Name | The name of the session, or a dash |
| Description | The session's outcome summary when it has one, and below it the piece of text that was found (DSGN-DQ). Most sessions have no summary; for these the piece of text is the description |
| First prompt | The start of the first prompt a person wrote |
| Directory | The folder the session ran in |
| Copy | A button that copies the resume command. When there is none, "cannot be resumed" with the reason. A session that runs now shows its state and no button |

A row opens the session, as in the Session history. When nothing is found, the list says which words were searched. When the database does not answer, the route gives 503 and the page shows the reason. This implements PRD-DZ and PRD-EA.

## DSGN-DY — How the words of the bar are divided

In a terminal the shell divides the line into terms (DSGN-DP). A page has no shell, so the server does it: spaces divide the line, and what stands between two quote signs is one term with its spaces. A quote sign without a partner is a character to search for. No other sign has a meaning, so a line such as `it's --resume` is two terms. This implements PRD-DZ.

## Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| Is reading every message fast enough? | AI 查 | DSGN-DM |
| Does the first version need an index? | AI 查完人决定 | QUES-CO, ARD-DN |
| Are Chinese words of one or two characters found? | AI 查 | DSGN-DM, DSGN-DP |
| Is the search a command or a page? | 人决定 | Both: ARD-DI, ARD-DP |
| What describes a session that has no summary? | AI 查完人决定 | DSGN-DX, ARD-DP |
| What is the command called? | 人决定 | ARD-DK |
| Must all terms stand in one message? | AI 查完人决定 | QUES-CQ, ARD-DN |
| Should Claude be told to use this search at the start of a session? | 人决定 | ARD-DN, DSGN-DV |
| Is a secret in a prompt sent on when Claude reads a find? | AI 查完人决定 | DSGN-DO, QUES-CR, ARD-DN |
| How long does a search take on a much larger database? | AI 查 | UNKNOWN; measured only at 27,721 messages, the rest is the estimate of DSGN-DN |

## Drawbacks and risks of this part

The entry design carries the required sections; these are the points this part adds to its Drawbacks and its Risks and Mitigations.

- The time of a find is that of a message, not of the session's start, so the two lists of the Session history can stand in a different order.
- The order is by time only. The first version has no score for how well a message fits the words.
- All terms must stand in one message, so two words said in different messages of one session do not find it.
- A search by words does not find a session that said the same thing in other words, or in the other language.
- The time of a search grows with the amount of text. It is 14 to 90 milliseconds as built, and the estimate of DSGN-DN says when that changes.
- The redaction can miss a secret of a form it does not know (DSGN-DO).

## Reversibility of this part

Removing the command and the bar removes the search. Nothing was stored for it, so nothing is left behind and nothing is lost.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | Created with DSGN-DM to DSGN-DR, from tracker ticket 95 |
| 0.2 | 2026-12-25 | The command is `ww search` (ARD-DK) |
| 0.3 | 2026-12-25 | After the review: no index in the first version (DSGN-DN), secrets are replaced (DSGN-DO), each argument is one term, time zone, invalid values |
| 0.4 | 2026-12-25 | As built: opened for reading only and the time it takes (DSGN-DN), names and control characters (DSGN-DO), the line for no finds (DSGN-DR) |
| 0.5 | 2026-12-25 | DSGN-DV, the note at the start of a session; the owner's answers in the ownership table (ARD-DN) |
| 0.6 | 2026-12-26 | Moved from a part of the analytics-dashboard design (ARD-DO) |
| 0.7 | 2026-12-26 | DSGN-DX and DSGN-DY, the search bar (ARD-DP) |
| 0.8 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.9 | 2026-12-26 | The clauses name the new requirements PRD-FF |
| 0.10 | 2026-12-26 | `ww` is the name of the program (walter-worker PRD-X) |
| 0.11 | 2026-12-27 | DSGN-DP and DSGN-DR: a project without sessions is told apart from words without finds; `<name>-worktrees`; bytes that are no text, and the first and last day there is |
| 0.11.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.11.2 | 2026-12-27 | Drawbacks: the time of a search is the one measured as built (DSGN-DN) |
| 0.12.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.13.0 | 2026-12-27 | DSGN-DR: a list that `--limit` cut says that there are more |
| 0.13.1 | 2027-01-02 | DSGN-DP keeps search counts, dates and excerpts in one read snapshot (#465) |
