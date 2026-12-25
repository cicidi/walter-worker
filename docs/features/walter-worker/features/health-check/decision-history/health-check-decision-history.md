---
feature: health-check
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Health Check — Decision History

Decisions about `coworker check`, its result files, and what a session start shows. Newest first. Each decision has an entry in the Evidence Appendix with its reason and the options it rejected. Only decisions already in effect in the code at commit `aee499f` are recorded. Most of them were made in one day, in the research and the adversarial review written before walter-worker pull request #52: the [research](../../../research/2026-12-05-harness-loop-batch7.md) and the [review](../../../research/2026-12-05-harness-loop-batch7-advocate.md).

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-I | 2026-12-12 | This specification is written after the code, from commit `aee499f`. It states what the code does today, and each gap against a requirement is an Open Question in the design for the owner to decide. |
| ARD-H | 2026-12-05 | The test run works on the checkout the running code was loaded from, and the scheduled lines point Python at the dashboard's own clone of the main branch, not at the working checkout. |
| ARD-G | 2026-12-05 | The test run's result holds the commit, the counts, and a verdict, and never the output of pytest or ruff. |
| ARD-F | 2026-12-05 | At session start a pass is one line for the user and no words for the model. A failure, or a result older than 2 hours (36 hours for the test run), is told to the model too, with the reminder that it concerns this machine and not the session's project. |
| ARD-E | 2026-12-05 | The quick checks and the test run write two result files, `harness-check.json` and `harness-tests.json`, and all the code is one module that is not named "health". |
| ARD-D | 2026-12-05 | Two checks were added to the three first proposed: `~/.claude.json` still holds Claude Code's own state, and an installed machine that lists no walter-worker hook fails the hooks check. |
| ARD-C | 2026-12-05 | The session-data check compares the newest transcript with the newest stored message and fails when the gap is more than 2 hours; it does not require a message from the last 24 hours. |
| ARD-B | 2026-12-05 | The command works in cron's environment: the dashboard is asked over HTTP on the port read from its service file and drop-ins, `systemctl --user` is never called, and ruff and pytest are started as Python modules. |
| ARD-A | 2026-12-05 | One command in the package, `coworker check`, replaces the two cron scripts outside the repository. The quick checks run every half hour, the whole suite twice a day, and the last result is shown at the start of every new session. Checks that no longer mean anything are dropped. |

## Evidence Appendix

### ARD-I

Two areas merged after the 2026-11-24 backfill had no specification. The parent decision history's ARD-B sets the rule for a specification written after the code: state what the code does, keep the requirements, and record every gap as an Open Question instead of choosing the specification's side or the code's side. The fact pass for this feature found nine open points (QUES-A to QUES-I in the [design](../design/health-check-design.md#open-questions)). Rejected: describing the intended behavior as if it had shipped, which the parent ARD-B rejects. Evidence: the [parent decision history](../../../decision-history/walter-worker-decision-history.md) (its ARD-B); the design's Open Questions, each citing the code at `aee499f`.

### ARD-H

The `coworker` command on the owner's machine is installed from the working checkout, so "the repository the package is installed from" is whatever branch a session left there. A branch older than the merge would not have the command at all, and a red result there could be someone's work in progress. Setting `PYTHONPATH` to the dashboard's clone makes the command and the suite both come from the deployed main branch. The cron lines are not in the repository (design QUES-A). Rejected: running the suite in the working checkout; pulling the clone from cron, because the running dashboard serves files from it. Evidence: the review, section 2; the research, "Outcome"; `src/coworker/cli_check.py:212-217` at `aee499f`.

### ARD-G

The old scanner kept the first 2000 characters of the test output, which lost the cause of a failure and could carry anything a test printed. A session start that copies raw tool output would put it into the model's context. Rejected: keeping raw pytest or ruff output in the result or the context. Evidence: the review, sections 2 and 3; walter-worker PR #52 (`8dc4afa`); `tests/python/test_cli_check.py` `test_test_run_records_counts_and_never_the_output`.

### ARD-F

`additionalContext` is read by the model, not by the owner, so a pass reported there costs context in every session and reaches the owner only if the model repeats it. `systemMessage` is shown to the user at no context cost. A failure told to the model without a reminder could mislead: the hook already tells the agent to start by reporting where things stand, and the owner's global instructions tell agents to fix walter-worker, so an agent in an unrelated project would start repairing it. A limit of two days was too loose for a check that runs every 30 minutes. Rejected: one sentence for the model on every result; a staleness limit of two days. Not verified when shipped: that `systemMessage` is displayed at session start (design QUES-B). Evidence: the review, section 3; walter-worker PR #52 (`8dc4afa`); `src/coworker/analytics/hooks/on-session-start.sh:134-165` at `aee499f`.

### ARD-E

Keeping the test result inside the quick file meant each quick run had to read the file and write the test result back. Two files remove that step. The review also cut a second module that the proposal had planned, and advised against the name "health" because the dashboard already has a Data health page and a `/api/v2/health` request that mean something else. Rejected: one result file holding both results; a separate `healthcheck.py` module. Evidence: the review, section 5; the research, "Outcome"; `src/coworker/cli_check.py:218,223` at `aee499f`.

### ARD-D

A file holding only `mcpServers` is what `coworker sync` left behind from July to December 2026, so a check for it catches that fault if it returns. "Every listed hook exists" is true for an empty list, which is what a wiped `settings.json` looks like, so the hooks check also fails when the install manifest exists and no walter-worker hook is listed. Rejected: a check that the `mcpServers` count has not dropped to zero since the last result, which the review proposed and the code replaced with the test for other keys (the reason for the replacement is UNKNOWN). Not added, on the review's advice: checks for hidden skills and for memory recall. Not added, and marked optional by the review: comparing the installed session-start hook with the copy in the dashboard's clone. Evidence: the review, section 4; the research, "Outcome"; `src/coworker/cli_check.py:74-93,123-140` at `aee499f`.

### ARD-C

The proposal's rule was that the newest stored message must be less than 24 hours old. The review counted 14 gaps longer than 24 hours in the last 90 days of the owner's database, the longest 375 hours, and found that only the Stop hook imports messages, so the first session after any day off would have opened with a false failure. Comparing two times means that no sessions cause no alarm. Rejected: the 24-hour rule. Evidence: the review, section 4, marked "REFUTED"; `tests/python/test_cli_check.py` `test_session_data_passes_after_days_without_a_session`.

### ARD-B

The review ran the proposal's commands in cron's environment. `systemctl --user` failed there with "Failed to connect to bus", so the check as proposed would have reported the dashboard down every 30 minutes, the same false alarm it was meant to end. `ruff` was not on cron's search path, while `python3 -m ruff` worked. The dashboard's service file on the owner's machine has a drop-in that resets and replaces `ExecStart`, so the port must be read from the drop-ins too. Rejected: `systemctl --user is-active` and `systemctl show`; starting `ruff` by its command name. Evidence: the review, section 1; `src/coworker/cli_check.py:46-71,175-177` at `aee499f`; `tests/python/test_cli_check.py` `test_dashboard_port_comes_from_the_drop_in`.

### ARD-A

Three cron lines ran every 30 minutes on the owner's machine. Two called scripts under `~/.coworker/scripts/` that were not in the repository; both asked the dashboard on port 8080 while it ran on 8099, which produced 3124 false "dashboard down" lines, and nobody read their output. Asked with options on 2026-12-05, the owner chose to merge the two into one, fix the port, drop the checks that mean nothing now, run the whole suite twice a day, and show the last result at the start of every new session. A command in the package is tested and needs no copied script. Dropped on purpose: four checks that had lost their meaning, a search for secrets and an import check that continuous integration already performs on every pull request, and running `ruff --fix` from cron. Rejected: UNKNOWN; the research records the owner's choice but not the other options that were offered. Evidence: the research, "The owner's decision", "What exists", and "Dropped on purpose"; walter-worker PR #52 (`8dc4afa`).

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with ARD-A to ARD-I |
