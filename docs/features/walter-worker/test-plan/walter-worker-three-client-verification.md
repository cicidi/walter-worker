---
feature: walter-worker
type: test-plan
state: draft
---

# Walter Worker three-client verification

Start with the [feature inventory](../prd/walter-worker-prd-feature-list.md), [platform design](../design/walter-worker-design-other-agents.md), and [parent test plan](walter-worker-test-plan.md). For each changed requirement, record its PRD and design IDs, implementation path, supported clients, test case, and expected evidence.

## When to run

1. After each feature, run its cases and the regressions for every downstream surface that uses its data. At the end of each phase, run the full matrix.
2. Give Claude Code, OpenCode, and Codex the same immutable commit, synthetic fixture, matrix, and acceptance criteria. Each agent runs independently in a fresh session with its own data directory, tmux socket, and dashboard port. Exercise the real client in addition to replaying the fixture.
3. Collect each report before comparing findings. A required case passes the phase when all applicable clients pass it. Record the PRD or observed client capability for any inapplicable case. Treat missing evidence as blocked and rerun affected cases after fixes.

## Feature matrix

| Feature | Evidence to collect |
| --- | --- |
| Install, health and removal | Preview setup. Install twice in a disposable profile, verify version and `ww check`, and check that removal preserves existing settings and data. For Codex, verify the enabled marketplace plugin, review its definitions using `/hooks`, and verify hook output in a new session. |
| tmux restore | Open two checkouts with multiple windows. Verify the folder, waiting count, client and session ID before and after saving and restoring. Check each resume command in its original checkout. |
| Projects and settings | Test add, list, edit and removal with two projects. Verify dependencies, settings provenance and overrides, plus consistent project attribution in all views. |
| Feature and handoff | Create, activate, switch and resume two features in separate worktrees. Verify `ww feature` writes the correct `CLAUDE.local.md` feature block, and that a new session sees the right feature, documents, latest decision and handoff. With unique markers, verify that agents follow `AGENTS.md` to read `AGENTS.local.md` and the existing `CLAUDE.local.md`. Cover missing files, stale timestamps, update after session restart and cross-checkout isolation. Verify both local files are ignored. |
| Edit gate, PR mode and standing rules | Exercise no-feature, active-feature and toggled rules in a disposable checkout. Verify edit decisions and explanations, rules refresh and PR mode as supported by each client. Use a test repository for operations that alter PRs. |
| Status bars | Verify every row of the [Claude status bar PRD](../../ui/features/claude-status-bar/prd/claude-status-bar-prd.md), including git state, feature, model, context, cost, PR and checks, stale state, changed files, lead, and wrapping. Inspect tmux and native client bars separately. Compare supported fields against actual inputs. |
| Hook capture and statistics | Inventory enabled events from `hooks/hooks.json`, `hooks/codex.json`, and `.opencode/coworker-analytics/`. For each client, trigger every configured event and correlate session and event IDs through recording and queries. Reconcile prompts, tool calls, skill use, time, tokens and applicable costs against a hand-calculated fixture. Cover duplicate delivery, session boundaries, unavailable fields and historical imports. |
| Web Live and terminal Live | Check card fields, waiting and unseen counts, sort, selection, session titles, timestamps, client badges, latest prompt, answer state and supported replies. Verify a new session and new events appear without reload, including a slow first response and disconnect or reconnect. Use [the Web plan](../../ui/features/web-dashboard/test-plan/web-dashboard-test-plan.md) and [the terminal plan](../../ui/features/terminal-dashboard/test-plan/terminal-dashboard-test-plan.md) for detailed cases. |
| Dashboard pages and usage | Cover Overview, Live, Session history, Memory, Tools and skills, Files, Projects, Rules, Flags, Data health, Insights, Evolution, and Spec. From web routes and TUI navigation, enumerate each card, chart, table, filter, time range and detail field. For both views compare labels, values and units with the source queries. Test settings on builds that expose them, plus empty and error states and terminal resizing. |
| Session history and search | Seed two clients with overlapping text and two similar prefixes. Verify search, filters, source attribution, opening a result, asked sessions, timeline and resume commands. |
| Memory across sessions | Capture an approved synthetic lesson, merge and curate it, start a fresh session, and check retrieval, attribution, and the snapshot and dashboard indicators. |
| Lead, team and tracker | Use a disposable feature with two tasks. Check handoff, assignment, state updates, watcher and UI visibility across supported clients. Record which clients can lead. |
| Ask another model | Call each configured client using a synthetic task. Verify the requested target, saved answer, failure and timeout handling, and linkage to the originating session. |
| Unattended review | Run once and test the loop in a disposable project. Verify issue classification, output and restart state against known fixture findings. |
| Super Lab | Inventory the selected release's public and imported skills, plus opt-in personal skills when enabled. For each client compare its configured discovery roots and resolved files to the inventory, then invoke every expected skill in a clean session using inputs that avoid external writes. Record version, invocation and an observable result. |

## Dashboard data to reconcile

Use the [Web API](../../../../src/ww/dashboard/app.py), [analytics queries](../../../../src/ww/dashboard/queries_v2.py), [live session source](../../../../src/ww/dashboard/live.py), and [terminal page registry](../../../../src/ww/tui/app.py) to expand the fixture checklist as fields are added.

| Surface | Compare with the source |
| --- | --- |
| Overview | Session, project, recent activity, prompt and tool-call counts. Error count and rate with the recorded-outcome denominator. Input, output, cached tokens, cost, active minutes and coverage counts. Daily series, client breakdown, heat map and recent session rows. |
| Live and Session history | Session ID, client, project, model, feature, session state and timings. Last prompt and response, tools and prompt counts, context, tokens, cost, commands to resume and supported reply interactions. Check transitions, ordering, filtering, pagination and history search. |
| Tools and skills | Tool family, calls, errors, latency and sessions. Skill use totals and drill-down rows. Usage periods count prompts and calls by event time and deduplicate active sessions within each period. |
| Files and Projects | Read and write counts, distinct sessions, project and path attribution, dependency graph and details, including files with equal basenames in different projects. |
| Insights and Data health | Tool friction and reasons, capability adoption, prompt structure, session shape, tokens, cache share and cost per model. Check missing-data coverage and recent coverage independently and compare partial totals with their labeled sample sizes. |
| Memory, Rules, Flags, Evolution and Spec | Verify memory totals and origin, rule and flag values and provenance, evolution status and approvals, and per-feature document and progress counts. Verify supported write actions against the fixture before and after refresh. |

## Running and recording

- In a disposable virtual environment, install with `python -m pip install -e '.[test,browser-test]'` and install the matching Chromium with `python -m playwright install chromium`. Put the environment's `bin` directory first in `PATH` so tests that invoke `ww` use this checkout. The older-build compatibility fixtures depend on an editable install.
- Run `bats tests/setup/ tests/hooks/` and `python -m pytest tests/`. Record browser and terminal suites separately so a skip is visible. Run the terminal renderer checks with color enabled and a truecolor terminal. Use `ruff check src tests` for code changes.
- Use a synthetic project and capture one evidence row per case and client. Record commit, client and plugin versions, fixture ID, case ID, command, expected and observed values, status, and a redacted screenshot, trace or terminal transcript.
- The README specifies a native Codex status line and no cost source for Codex. Represent unavailable data explicitly in the fixture and confirm that the views do the same.

## Baseline on Walter Worker `08dd9f3a`

| Check | Result | Evidence |
| --- | --- | --- |
| Host installations | Codex marketplace and plugin are enabled at `08dd9f3a`. Claude Code is at `02bca9b0` and the OpenCode checkout is at `90652b2f`. This installation snapshot does not satisfy the same-commit acceptance gate. | `codex plugin marketplace list`, `claude plugin list --json`, `git -C ~/.ww/src/walter-worker rev-parse --short HEAD`. |
| Hook and setup fixtures | 143 Bats cases and 140 targeted Python cases passed. One native Codex probe produced live and session artifacts. The read-only native probes could not complete storage or tool hooks in the child sandbox. | `bats tests/setup/ tests/hooks/`, `status-hooks.log`, `codex-capture.log`, `codex-native.log`, probe-scoped read-only SQL. |
| Web Dashboard | 187 browser tests passed. The optional local-data test was run separately on a temporary read-only copy and passed. The standalone Live polling source assertion failed because it expects the JavaScript replaced by `2ece8a51`. | `browser.log`, `local-dashboard.log`, `core.log`. |
| Terminal Dashboard | 228 cases passed in the first run. Five color-sensitive layout and animation cases failed with `NO_COLOR=1` and `TERM=dumb`. All five passed in a targeted rerun with `NO_COLOR` unset, `TERM=xterm-256color`, and `COLORTERM=truecolor`. | `terminal.log`, `terminal-truecolor.log`. |
| Wider Python regression | First run had 5,452 passes, 72 skips, 5 failures and 3 setup errors. Correcting the editable install and `PATH` resolved seven failures or errors in a targeted rerun. The Live source assertion above remains. | `full-python.log`, `python-rerun-setup.log`, `python-rerun.log`. |
| Local context | Codex's prompt input includes the repository instructions for both local files. OpenCode returned both fixture markers. The native Codex file-read probe was blocked by its child sandbox, and Claude Code could not run the probe because its usage limit was exhausted. | `codex debug prompt-input`, `opencode-native.log`, `codex-native.log`, `claude-native.log`. |
| Super Lab | Against the `109d3538` inventory, Claude Code's enabled plugins and OpenCode's discovery output cover all 13 public, 6 imported and 10 personal skills. Codex's visible catalog has Walter Worker skills and no Super Lab skills. Per-skill invocation remains open. | Super Lab `git ls-tree`, `claude-plugins.json`, `opencode-skills.json`, `codex debug prompt-input`. |

The read-only local analytics snapshot on January 1, 2027 showed token counts in 3 of 4 recent Codex sessions. It had tool outcomes for all 61 recent Codex calls and duration for none. Compare `sessions`, `session_stats`, and `tool_calls` for the same rolling 30-day window when repeating this check. The README documents Codex cost as unavailable.

Local run logs are in `/tmp/walter-worker-three-client-results/`.

## Codex hook approval after a plugin refresh

If Codex reports `plugin contents changed; hook approval required`, record the installed plugin revision and inspect the hook definitions and source. The local cache can be refreshed after an earlier review. Use `/hooks` to review and approve the current `walter-worker@walter-worker` entries. Open a fresh session afterward to exercise `SessionStart`, then send a synthetic prompt and do one read-only tool call. Check start, prompt, tool and stop results and correlate the session ID with the Live record and analytics row.

In Codex CLI 0.180.0, the review list uses each hook's `statusMessage` as its title. Verify the Walter Worker hooks have distinct titles and the two prompt handlers can be told apart.

On this run, the installed cache was cloned at `08dd9f3a` after the saved approvals were written. The tracked manifest and hook scripts matched that revision. Codex's read-only `hooks/list` endpoint nevertheless reported all nine Walter Worker entries as `modified`, so the native capture result stays blocked until review.

After approval, `hooks/list` reported all nine entries as `trusted` and enabled. A new synthetic Codex session completed the start, both prompt, pre-tool, post-tool, and stop handlers. It returned the shared context marker, created a Live record, and stored one session, three messages, and one tool call. See `codex-approved.log` and the session ID recorded there. Session end, permission request, and interrupt were outside this native probe.
