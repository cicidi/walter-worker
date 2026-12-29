---
feature: autoworker
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Auto-worker — Design

Requirements are in the [PRD](../prd/autoworker-prd.md). Decisions are in the [decision history](../decision-history/autoworker-decision-history.md). Behavior below was read from the code at commit `a0f4ce0` and brought up to date on 2026-12-26 where the change log says so; where it does not meet a requirement, the gap is an Open Question.

## Problem Statement

Specifications and code drift apart faster than a maintainer can audit them by hand. An AI agent can do the audit, but an unattended agent loop that hides its failures, runs forever, or reports success it did not have is worse than no loop.

## Solution

The Python side is a thin supervisor. It builds a prompt, starts a headless Claude Code session per round with a time limit, appends the session's output to a dated state file, and stops on a time budget or a round cap. The audit itself (reading specifications, comparing them with code, fixing, and classifying findings) is done by the agent following the prompt.

## User Stories

The user stories are in the [PRD](../prd/autoworker-prd.md#user-stories).

## Implementation Decisions

The agent runs as `claude -p <prompt> --output-format json` so the supervisor can read a structured result (ARD-B). A missing `claude` command is a failed round, never a silent fallback to a tool-less mode (ARD-C). There is no `ww autoworker` command; the two commands are `ww run` and `ww find-issues run`.

## Design

### DSGN-A — `ww run`

`ww run [--loop] [--max-hours 12] [--project walter-worker]` prints a hint and exits 0 without `--loop`, which implements PRD-A. `--max-hours` accepts whole hours only. `--max-hours 0` runs no round, still writes a completed summary, and exits 0.

With `--loop`, the command first imports the memory client, the language-model client, and the analytics database module, and tries to set the three up. The `openai` package need not be installed (QUES-G). If any setup step fails, it prints "Running in reduced mode" and continues. None of the three is used by the loop. Setup creates `~/.ww/memory/vector` and the analytics database (by default `~/.ww/analytics/analytics.db`) only when the `mem0` package is installed and `DEEPSEEK_API_KEY` is set. Otherwise the first setup step fails and the later steps are skipped.

### DSGN-B — Rounds and stopping

Before the first round, the supervisor reads the wrong-history entries in `~/.ww/memory/wrong-history/entries/`, and those the current project has committed (memory-platform DSGN-I). It keeps only entries whose severity is critical or high and that state a prevention rule. If at least one kept entry is critical, the supervisor writes every kept rule, critical and high alike, as a delimited block into `~/CLAUDE.local.md` in the home folder, replacing any earlier block. If no kept entry is critical, nothing is written, even when high entries exist. The lessons that the prompt tells the agent to record use severity high, so they never trigger an injection by themselves.

This is how PRD-F is implemented, with two limits. Claude Code reads `CLAUDE.local.md` files from the working folder and its parent folders, so the block reaches the agent only when the working folder is inside the home folder. An injection error is caught and logged as a warning, and the run continues without the rules (QUES-H).

Each round starts `claude -p` in the current folder with a 600-second limit plus 30 seconds of grace. The command passes no permission-mode flag, so the session can use only the tools that the user's Claude Code settings already allow (see Risks and Mitigations). The first round's prompt asks the agent to audit the project against its specifications, fix real problems, follow eight working rules, and report with the labels DONE_RIGHT, DONE_WRONG, NOT_DONE, and MISMATCH. Every round's prompt, not only the first, asks the agent to record a wrong-history entry after each fix.

Rounds 2 and later start a fresh session whose prompt is only a short follow-up. That prompt carries no mission, no report labels, and no project name. The prior state passed to a round is the state file's path plus counts of lines containing `| C-` (checked items) and `| Q-` (questions). Neither the supervisor nor the requested report labels produce such lines, so the counts are normally 0. No specification is loaded by the supervisor. `--project` appears only as text in the first round's prompt.

The loop checks the time budget at the top of each round, so a round can overrun it by up to 630 seconds. It stops after 50 rounds at most and sleeps 60 seconds between rounds when time remains. There is no stop on repeated failures. These rules implement PRD-B. PRD-C is met only partly. The specifications reach the agent only through the first round's instructions, not as loaded context, and later rounds receive neither the specifications nor those instructions (QUES-C).

### DSGN-C — State file and result

A successful round appends `## Round N Agent Output` with the first 5,000 characters of the agent's result; a failed one appends `## Round N failed` with the reason. Both go to `~/.ww/autoworker/<folder>/auto-worker-<YYYY-MM-DD>-state.md`, where `<folder>` is the whole path of the current folder with a hyphen for each separator, whatever `--project` says (ARD-F). Nothing is written into the project itself. The agent runs in the project, so the folder is given to it with `--add-dir`; without that it could not read the file. A round is successful when `claude` exits 0 and its result is not marked `is_error`. The reason for a failure is the result text, because `claude` writes it there and leaves the error stream empty; when there is no result text, the reason is the error stream. If the output is not JSON, the raw output is recorded as the result. A round counts as a fix when its output contains "fixed" in any letter case or "DONE_RIGHT", at most one per round. Each run writes a header of its own with the start time and the status `in_progress`; a second run on the same day goes below the first, and both keep their rounds. At the end the supervisor appends the rounds, fixes, failures, asked count (always 0), and elapsed time, sets the status in its own header to `completed`, and prints a one-line summary with the number of failed rounds. When every round failed, the command names the last reason and exits 1 (PRD-D).

The date in the file name is the date of this machine when the run started, so a run that goes past midnight stays in one file. The start and end times inside the file are in UTC and marked with `Z`. Files that earlier versions wrote into a project stay there; nothing reads them.

### DSGN-D — `ww find-issues run`

`find-issues run [--project walter-worker] [--phases all] [--output PATH]` writes its report to `--output`, or by default to `issues-found-<YYYY-MM-DD>-auto.md` in the folder of DSGN-C, overwriting it. An unknown phase name is an error with exit status 1.

| Phase | What it does |
|---|---|
| `prd` | Counts lines in `docs/features/<project>/prd/*.md` that start with `- R` or contain `R1` or `R2` anywhere |
| `spec` | Counts section lines starting `## §` in `docs/features/<project>/design/*.md`, or, when that has none, in `spec/*.md` |
| `web` | Writes a fixed note to search the web interactively |
| `code` | Runs `python3 -m pytest tests/python/ -q --tb=no` with a 600-second limit and counts modified files from `git status` |

Failing tests, and tests that are not finished after 600 seconds, make the command write the report and then exit 1; otherwise it exits 0, including when the requirement or specification folders are missing. An empty `--phases` value, such as `--phases ""` or only commas, is an error with exit status 1, and no report is written.

The `prd` and `spec` phases follow conventions older than the current spec standard (QUES-E). The `prd` phase reports 0 for a PRD that uses `PRD-A`-style ids, including this feature's own PRD. The `spec` phase looks for a `spec/` folder, which the spec standard now calls `design/`. These rules implement PRD-E. No phase calls a language model.

### Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| What the agent may change in the repository | 人决定 | UNKNOWN; set by the user's Claude Code permissions, which this repository does not control |
| Whether the unused rule classes should be wired in or removed | 人决定 | QUES-F |
| Which project's state folder the loop should write to | AI 查完人决定 | QUES-D, answered by ARD-F |

## Testing Decisions

The supervisor's agent start is tested with the subprocess replaced; `find-issues` is tested through the command line. The cases are in the [test plan](../test-plan/autoworker-test-plan.md), which names what has no test.

## Out of Scope

The wrong-history commands are specified in the [memory-platform design](../../memory-platform/design/memory-platform-design.md).

## Further Notes

`src/ww/autoworker/rules.py` and `state.py` define gap checks, a requirement auditor, a dead-code detector, and state helpers that have unit tests but no caller in either command. One of them still reads the documentation path from before the move to `docs/features/`.

## Alternatives Considered

Doing the audit in Python with the rule classes was the earlier direction; the shipped commands delegate it to the agent instead, which can read any document and edit code. Running the agent through an API client without tools was rejected, because an audit that cannot read files or run tests reports nothing real (ARD-C).

## Drawbacks

Because the audit lives in a prompt, its quality cannot be tested, and the supervisor's "fixed" count is a guess from words in the output. Every round costs a full agent session.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| The loop runs far longer than intended | Time budget, 50-round cap, and per-round limit (DSGN-B) |
| Failures look like success | Failed rounds are recorded and counted, and a run with no good round exits 1 (DSGN-C). `find-issues` refuses an empty `--phases` (DSGN-D) |
| The agent makes unwanted changes | Delegated to the user's Claude Code permissions; no dry run exists |
| The agent cannot do the work it is asked to do | Not mitigated. A headless session cannot ask for permission, so any edit or shell command that the user's settings do not already allow is refused, and the round may change nothing while still counting as successful. |

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| **QUES-A** | Failed rounds are not recorded or printed, and the run exits 0 even when every round failed, for example when `claude` is not installed. Record failures and exit non-zero, as PRD-D requires? | Fixed 2026-12-26 in the bug loop: both, as PRD-D requires (DSGN-C). | cicidi | no |
| **QUES-B** | A test run longer than 600 seconds ends `find-issues` with an uncaught error and no report. Catch it and report a timeout? | Fixed 2026-12-26 in the bug loop: the report says that the tests did not finish, and the command exits 1 (DSGN-D). | cicidi | no |
| **QUES-C** | The supervisor loads no specification; the agent is only told to read them. Rounds 2 and later also get no mission and no report labels. Load the project's specifications as context in every round, as PRD-C asks, or relax PRD-C? | Found in the code at `a0f4ce0`. The later-round part was added by the 2026-11-24 review. | cicidi | no |
| **QUES-D** | State always goes to the self-evolving-agent folder in the current directory, whatever `--project` says, and that folder is not ignored by git. Write per project, and ignore it? | Found in the code at `a0f4ce0`. **Answer (2026-12-28, the owner):** the files are kept in the home folder, in one folder for each project folder (ARD-F). | cicidi | no |
| **QUES-E** | The `prd` phase of `find-issues` counts lines starting `- R` or containing `R1` or `R2`, and the `spec` phase looks for `## §` headings. The current spec standard uses none of these, so both phases find nothing in documents written to it. Update both phases? | Found in the code at `a0f4ce0`. The `prd` part was added by the 2026-11-24 review. | cicidi | no |
| **QUES-F** | The rule classes and state helpers are tested but never called. Wire them in, or remove them? | Found in the code at `a0f4ce0`. | cicidi | no |
| **QUES-G** | `run --loop` imports the `openai` package before its reduced-mode error handling, so an install without the `memory` extra stops with `ModuleNotFoundError` before any round. Move the imports inside the error handling, or declare the extra required? | No longer so: since a later change the package is optional when the module loads. Seen 2026-12-26 in `src/ww/memory/llm.py`. | cicidi | no |
| **QUES-H** | Wrong-history injection needs one critical entry but then writes critical and high rules. It writes to `~/CLAUDE.local.md`, which reaches the agent only when the working folder is inside the home folder, and an error is only logged. Change the trigger, the content, or the target so PRD-F holds for every project? | Found by the 2026-11-24 review. The agent's own lessons are recorded as high, so they never trigger an injection. | cicidi | no |
| **QUES-I** | The state file name uses the UTC date at each write, so a run that crosses UTC midnight splits across two files and leaves the first one `in_progress` without a summary. Fix the date when the run starts? | Fixed 2026-12-26 in the bug loop: the file name is fixed when the run starts (DSGN-C). | cicidi | no |
| **QUES-J** | `find-issues run --phases ""` runs no phase, writes a report with only its title, and exits 0. Treat an empty phase list as an error, as PRD-E requires for an unknown phase name? | Fixed 2026-12-26 in the bug loop: it is an error (DSGN-D). | cicidi | no |

## Reversibility

Stopping the process ends a loop. An interrupt such as Ctrl-C skips the final summary, so the state file keeps the status `in_progress` and has no summary. The state and report files in `~/.ww/autoworker/` can be deleted. Changes the agent made are ordinary repository changes, reversible through version control. The block written to `~/CLAUDE.local.md` must be removed by hand. Setup may also create `~/.ww/memory/vector` and the analytics database outside the repository (DSGN-A). The memory and analytics commands share them, so deleting them affects those commands too.

## Terms

| Term | Meaning |
|---|---|
| Headless session | A Claude Code run started with `-p`, which executes one prompt and exits without an interactive window |
| Round | One headless session and the recording of its output |
| Wrong-history | A folder of recorded past mistakes and the rules learned from them |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft (never committed) |
| 0.2 | 2026-11-24 | Rewritten from the code at `a0f4ce0` with the 13 required sections; gaps recorded as QUES-A to QUES-F (ARD-A, ARD-D) |
| 0.3 | 2026-11-24 | Review fixes: the `openai` crash, the injection rule and its limits, the `prd` phase rule, the UTC-midnight split, later-round prompts, empty `--phases`, Ctrl-C, headless permissions; QUES-G to QUES-J added, QUES-C and QUES-E widened (ARD-D, ARD-E) |
| 0.4 | 2026-12-25 | Out of Scope no longer names the self-evolving-agent documents, which are deleted |
| 0.5 | 2026-12-26 | DSGN-C: failed rounds are recorded and a fully failed run exits 1; one file and one header for each run; the reason `claude` gives. DSGN-D: a test timeout is reported, an empty `--phases` refused. QUES-A, B, G, I, J answered |
| 0.5.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.6.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.7.0 | 2026-12-27 | DSGN-D: the `spec` phase reads `design/`, then `spec/`; the report has the date of this machine and its full path is printed |
| 0.8.0 | 2026-12-27 | DSGN-B: the wrong-history entries are read from the home folder (memory-platform ARD-X) |
| 0.9.0 | 2026-12-28 | DSGN-C, DSGN-D: the state file and the report are kept in `~/.ww/autoworker/`, with the date of this machine; the agent gets the folder with `--add-dir`; QUES-D answered (ARD-F) |
