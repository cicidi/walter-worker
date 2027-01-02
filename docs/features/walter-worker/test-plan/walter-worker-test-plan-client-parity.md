---
feature: walter-worker
type: test-plan
state: draft
health: active
owner: cicidi
---

# Claude Code and Codex release checklist

Run both columns at the same Walter Worker revision. Use separate test homes,
client profiles, checkout copies, tmux sockets and analytics databases. Record
the Walter Worker commit, both client versions, the session IDs, and the
command output or screenshots. Repeat the affected rows after each feature
and all rows at each release phase. Record each result as pass, fail, blocked
(with the blocker), or unsupported (with the client version and limitation).

## Acceptance matrix

The feature names are from the [public feature list](../prd/walter-worker-prd-feature-list.md).
Commands run from the repository unless a row says to use the disposable checkout.

| Feature | Test path | Claude Code expected | Codex expected |
|---|---|---|---|
| Setup in one command | `bats tests/setup/ tests/hooks/`, then install the revision in each profile using the README and run `ww check`. Start a fresh session. | SessionStart loads Walter Worker and the Claude hook check passes. | Review the Walter Worker entries in `/hooks`. After approval, the Codex hook check passes on versions exposing hook metadata (#334). |
| tmux sessions that come back | In each isolated tmux server, start the client in a checkout, save with tmux-resurrect's save key, end the test server and restore with its restore key. | The working directory, window and pane return, and the Claude session can be resumed. | The working directory, window and pane return, and the Codex session can be resumed. With the documented `thread-id` title, Live can identify the pane. |
| Project catalog and one settings file | In each client terminal, run `ww project list` and `ww config show` against equivalent fixture settings. | The test project and setting sources are shown. | The same project and setting sources are shown. |
| Features | Run `ww feature activate <fixture-feature>` in the disposable checkout and open a fresh session. | The feature and its handoff appear at startup. | The feature and its handoff appear at startup. |
| Edit gate | In a catalogued disposable checkout with no feature, ask the client to create a scratch file. Activate the fixture feature and repeat. Run `bats tests/hooks/` for deterministic gate and PR mode coverage. | The first write is held, the second succeeds. PR mode can ask for confirmation. | The first write is held, the second succeeds. PR mode `ask` refuses a PR command with guidance because the client hook cannot present Claude's inline confirmation. |
| Standing rules | Give each test home a harmless test rule and open a fresh session. Switch it off and open another. | Only the enabled rule reaches the session. | Only the enabled rule reaches the session. |
| Claude status bar | Compare native status, Web Live and `ww dashboard` with a running session. Compare branch, feature, model and PR state with the fixture checkout and API. | Native status displays the configured Walter Worker fields. | The built-in status line accepts the client's own items via `/statusline`. Check shared fields in Web Live or the terminal dashboard where available. Verified client limitation described for Codex 0.154.0 and 0.180.0 in the README. |
| Live page | Run `pytest tests/browser/test_pages.py -k 'live_page_follows or live_stops_polling'`. Then open Live before sending the native probe below. | The named session appears, changes state and can be correlated by ID. | The named or abbreviated session appears, changes state and can be correlated by ID. |
| Recorded sessions and their use | Run the native probe below and query the two test databases. Run `pytest tests/python/test_codex_sessions.py` for importer fixtures. | The prompt and shell tool call appear under the same session ID. Display cost when recorded. | The prompt and shell tool call appear under the same session ID. Codex 0.180.0 does not report cost. Display unknown for it in History and keep it out of known cost totals. |
| Session history and search | In History, find the prompt from the native probe and copy the resume command. | The matching session opens and the command resumes Claude. | The matching session opens and the command resumes Codex. |
| Dashboard in the terminal | Run `pytest tests/browser/test_pages.py tests/tui/test_tui.py -k client_parity` against [fixture v1](../../../../tests/fixtures/claude-codex-parity-v1.json). Compare session IDs, agent filters, tool calls and cost with the fixture database. In both Live views check state and project with each native probe open. | Agent filter selects Claude sessions, tool counts match storage, and the reported cost is displayed. | Agent filter selects Codex sessions, tool counts match storage, and unknown cost is displayed as a dash. |
| Memory across sessions | Seed a test lesson, run `ww memory search <fixture-word>`, and check the Memory page after session ingestion. | The stored lesson is returned and the test session is available for capture. | The stored lesson is returned and the test session is available for capture. |
| A lead and its team | Open a disposable lead in Claude Code and enqueue a test task on an isolated tracker. Run it once with each worker type using `ww task run --with <tool>`. | Can lead and can run the assigned task. | Can run an assigned task. The Claude-only lead limitation is part of #251. |
| Claude Code and Codex side by side | Run both native probes below on the same revision, and compare context, gates, Live and persistence from the rows above. | Its own events and records are visible with agent identity. | Its own events and records are visible with agent identity. |
| Ask another model | Run `ww ask --help`, then `ww ask --check <fixture-seat>` and a short request on a disposable allowed seat. Compare the answer and call record. | The configured seat is used and the call appears in its ticket or record where supported. | The configured seat is used and the call is attributed to Codex. Mark blocked if the host sandbox or model login prevents a native call. |
| Unattended review | Run `pytest tests/python/test_autoworker_engine.py tests/python/test_autoworker_rules.py`. From each client's terminal run one review on the same small disposable checkout following the [review test plan](../../autoworker/test-plan/autoworker-test-plan.md). | Reports the same fixture gaps and records the review. | Can run the same Walter Worker command. Mark a reviewer backend that cannot run on the host as blocked. |

## Native session probe

1. Install each client's plugin from the same source revision in its disposable profile. Confirm the installed source or cached manifests match the checkout, and record `claude --version` and `codex --version`.
2. Start each client interactively in the matching checkout and keep Live open while sending the `native_prompt` in fixture v1. Record which hooks run, the Live session ID and the shell command. In Codex first check whether any Walter Worker hook still requires review in `/hooks`.
3. Exit normally and run `ww analytics once` in the same test home. In the test database inspect `sessions` by ID, the user prompt in `messages` and the shell tool call in `tool_calls` for that ID. Compare agent, project, session ID, prompt and call counts with History and the terminal dashboard.
4. Record a separate result for each client. If login or a supported runtime is unavailable, record the affected rows as blocked and keep the deterministic fixture result separate.
