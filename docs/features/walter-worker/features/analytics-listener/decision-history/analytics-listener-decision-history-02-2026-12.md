---
feature: analytics-listener
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Analytics Listener — Decision History, part 02 (November and December 2026)

This is a part of the [analytics listener decision history](analytics-listener-decision-history.md). The entry file holds decisions ARD-A to ARD-F. This part holds ARD-G to ARD-M, the decisions that are in effect in the code at commit `aee499f` and were made by the pull requests merged after commit `634adf1`. Newest first. Each decision has an entry in the Evidence Appendix with its reason, the options it rejected, and the evidence.

The reasons are quoted or paraphrased from commit messages and code comments. Where no message or comment names a rejected option, the entry says UNKNOWN and does not guess one.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-M | 2026-12-07 | An OpenCode session is summarized when OpenCode quits, from the plugin's `dispose` function, in a background process that outlives OpenCode. |
| ARD-L | 2026-12-07 | A desktop notification is raised only for events that mean Claude Code waits for the user, at most once per session in 30 seconds, and not in a terminal that raises its own alerts. |
| ARD-K | 2026-12-05 | A passing harness check is shown to the user in one line and is not given to the model. Only a failure, or a check that stopped running, is given to the model. |
| ARD-J | 2026-12-05 | Notes picked for a feature are given to a session by the SessionStart hook from their own file. `CLAUDE.local.md` is not written for them. |
| ARD-I | 2026-11-27 | A session's feature is read only from the `CLAUDE.local.md` of its own project folder. When there is none, the agent asks the user; it does not use a feature from a parent folder. |
| ARD-H | 2026-11-25 | OpenCode's own database is the only source for OpenCode sessions. A sub-agent session is counted inside the session that started it. |
| ARD-G | 2026-11-25 | Every importer writes one shape (UTC times, one project name, one tool name), and session counts are computed from the stored rows. An older database is repaired by a command that backs it up first and keeps sessions whose source is gone. |

## Evidence Appendix

### ARD-M

Reason: Claude Code runs the session summary from its SessionEnd hook, and OpenCode sessions never got one. The commit message of `6afaf5b` (PR #67) states that OpenCode 1.19.5 has no session-end event, and that the `dispose` function fires once when OpenCode quits and the process ends moments later; each way of quitting was checked with a probe plugin. The work therefore starts in a detached process. Rejected: running the summary inside `dispose` before returning, because the process is gone moments later (comment in `.opencode/coworker-analytics/session-end.ts`). Other rejected options: UNKNOWN. Evidence: commits `1e09176` and `6afaf5b`; `tests/hooks/opencode-session-end.bats`; walter-worker issue #66. Design: DSGN-H in the [session hooks part](../design/analytics-listener-design-session-hooks.md).

### ARD-L

Reason: the commit message of `fa8219e` (PR #61) states that research on community Claude Code practices found no Notification hook in walter-worker, while the user often runs several sessions at once. The 30-second limit exists because a permission prompt followed by the idle reminder, or a burst from one session, would otherwise stack up (comment in `on-notification.sh`). Rejected: UNKNOWN; the commit names no alternative. The research document and its adversarial review are `docs/features/walter-worker/research/2026-12-07-community-practices-gap.md` and `2026-12-07-community-practices-gap-advocate.md` at `aee499f`. Evidence: commit `fa8219e`; `tests/analytics/test_notification_hook.py`. Design: DSGN-G.

### ARD-K

Reason: the commit message of `8dc4afa` (PR #52) states that two earlier cron scripts asked the dashboard on a port it had left and reported it down 3,124 times, while the one true thing they reported, a failing test, was read by nobody. A pass costs the model nothing because `systemMessage` is shown to the user only; a failure is told to the model with the note that it concerns this machine and not the session's project, so that the agent does not start to investigate it inside an unrelated project. Rejected: UNKNOWN; the research and adversarial review named by the commit are the files `docs/features/walter-worker/research/2026-12-05-harness-loop-batch7*.md`, which were not read for this entry. Evidence: commit `8dc4afa`; `tests/hooks/on-session-start.bats`, the five harness-check cases. Design: DSGN-F.

### ARD-J

Reason: the commit message of `36b678b` (PR #55) states that the owner saw two previews of the feature notes and agreed to switch them on, and that `CLAUDE.local.md` is not written because every writer of that file rewrites the whole file without a lock. The notes come last in the message because a sentence added after them read as part of the last note. Rejected: writing the notes into `CLAUDE.local.md`. Evidence: commit `36b678b`; `tests/hooks/on-session-start.bats`, the five picked-notes cases. The decision about which notes are picked belongs to the [memory platform](../../../../memory-platform/design/memory-platform-design.md) (its DSGN-E and DSGN-H). Design: DSGN-F.

### ARD-I

Reason: the commit message of `7463c22` (PR #33) states that a folder under the home folder with no `CLAUDE.local.md` of its own inherited the home folder's file, so the agent loaded another project's feature and the status bar showed the wrong name. Rejected: inheriting the feature of a parent folder, which is the behaviour the commit removed. Evidence: commit `7463c22`; `tests/hooks/on-session-start.bats` "asks for a feature when the folder has no CLAUDE.local.md" and "reads the git root from a subfolder". The word "initiative" in that commit is the older name of a feature (feature system, DSGN-F). Design: DSGN-F.

### ARD-H

Reason: the commit message of `d75fd65` (PR #27) states that only session rows were stored for OpenCode, with no messages or tool calls, that the hooks wrote a second copy of every session under a generated id, and that sub-agent sessions counted as sessions and doubled the cost. Rejected: keeping the plugin's hook directories as a source for OpenCode, because they duplicated every session. Evidence: commit `d75fd65`; `tests/python/test_auto_import.py` `test_import_opencode_full_session` and `test_run_once_skips_opencode_hook_dirs`. The plugin still writes those directories; QUES-R in the session hooks design tracks that. Design: DSGN-K in the [import part](../design/analytics-listener-design-import.md).

### ARD-G

Reason: the commit message of `d75fd65` (PR #27) states that the dashboard numbers were wrong because the database disagreed with its sources: times in three formats, projects and AI tools under two names each, tool calls counted twice from replayed requests (437 counted as 838), and 25 demonstration sessions and 6 fake knowledge cards in the real database. Repair keeps a session whose transcript is gone because the database is then the only record of it (comment in `repair.py`). Rejected: counting statistics while reading the source, which let the counts disagree with the stored rows (comment on `_write_stats` in `auto_import.py`). Other rejected options: UNKNOWN. Evidence: commits `d75fd65` and `7891f52`; `tests/python/test_analytics_normalize.py`. Design: DSGN-I and DSGN-M.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with ARD-G to ARD-M from the commits merged between `634adf1` and `aee499f` |
