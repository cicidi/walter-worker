---
feature: analytics-listener
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Analytics Listener — Design: session hooks

This is a part of the [analytics listener design](analytics-listener-design.md) (file `analytics-listener-design.md`). The entry file describes the hooks as they were at commit `634adf1`. This part describes three things that were merged after it and are in the code at commit `aee499f`: the hook that runs when a session starts (DSGN-F), the hook that raises a desktop notification (DSGN-G), and the OpenCode plugin (DSGN-H). The requirements are PRD-I, PRD-J, PRD-K, and PRD-Q in the [PRD part](../prd/analytics-listener-prd-session-hooks-and-import.md).

Every statement below was read from the code at commit `aee499f`. Each section names the files it was read from and the tests that show the behaviour. No hook was run to write this document.

## Terms

| Term | Meaning |
|---|---|
| Hook | A command that Claude Code runs on an event. Claude Code passes one JSON object, the payload, on standard input. |
| SessionStart | The Claude Code event that fires when a session starts. A SessionStart hook may print one JSON object; Claude Code gives the text in `hookSpecificOutput.additionalContext` to the model, and shows the text in `systemMessage` to the user only. |
| Notification | The Claude Code event that fires when Claude Code wants the user's attention, for example when it waits for a permission answer. |
| Feature marker | The comment `<!-- FEATURE:<name> START -->` in a `CLAUDE.local.md` file. `coworker feature activate` writes it. See the [feature system design](../../feature-system/design/feature-system-design.md). |
| Project folder | The top folder of the git repository that contains the session's working directory, or the working directory itself when it is not inside a git repository. |
| Plugin | A module that OpenCode loads and calls on its own events. OpenCode is a second AI coding tool that runs in the terminal. |

## DSGN-F: What a session is told when it starts

This section implements PRD-I and PRD-J. It was read from `src/coworker/analytics/hooks/on-session-start.sh` and from the 22 cases in `tests/hooks/on-session-start.bats`.

The installer registers `on-session-start.sh` on the SessionStart event (`setup/install.sh`; test "registers the feature check on SessionStart, once" in `tests/setup/test_install.bats`). The hook does two things.

First, it registers the session. It creates the directory `~/.coworker/analytics/sessions/<session id>/` with a `session.yaml` file, through the same `ensure_session` step that every other hook uses (entry design, DSGN-A). The session id comes from the payload.

Second, it prints one JSON object. The object always holds `hookSpecificOutput.hookEventName` with the value `SessionStart` and `hookSpecificOutput.additionalContext` with one message for the model. It sometimes also holds `systemMessage`, which the user sees and the model does not. The message is built from the parts below, in this order. Each part after the first appears only when its source exists.

| Order | Part | Source | When it appears |
|---|---|---|---|
| First | The session id and the feature | `CLAUDE.local.md` in the project folder | Always |
| Second | Where the last session stopped | Wayfinder maps, local tickets, and `docs/state/todo.md` in the project folder | When at least one of the three has something to report |
| Third | A request to keep `docs/state/todo.md` current | None | When the working directory is inside a git repository |
| Fourth | How to search notes from earlier sessions | The file `~/.coworker/memory/audit.log` | When that file exists |
| Fifth | The result of the scheduled harness check | `~/.coworker/status/harness-check.json` and `harness-tests.json` | When a check failed, stopped running, or cannot be read |
| Last | Up to five notes picked for the feature | `~/.coworker/memory/feature-notes/<feature>.md` | When the folder has a feature and the file has notes |

**The feature.** The hook finds the project folder from the payload's `cwd` field and reads only that folder's own `CLAUDE.local.md`. When the file holds a feature marker, the message says `Session <id>. Feature: <name> (from <path>).` When the file is missing or holds no marker, the message says that the folder has no feature and that a feature found in a parent folder's `CLAUDE.local.md` belongs to another project. It then tells the agent to ask the user, before any other work, whether to create a feature for this folder. The agent is told to list the existing features with `coworker feature list`, to run `coworker feature start <name> -p <project folder>` for a new name, or `coworker feature activate <name> -p <project folder>` for an existing one, and to tell the user to restart the session afterwards. The message states that in a git checkout `feature start` makes a worktree at `<project folder>-worktrees/<name>`. Those commands belong to the feature system (its DSGN-C and DSGN-F).

The marker pattern also accepts the older spelling `<!-- INITIATIVE:<name> START -->` and reports it as a feature. The code marks this as deprecated, to be removed after release 0.2.0 (commit `4bff338`, PR #64). QUES-S tracks the removal.

**Where the last session stopped.** The hook reads three records inside the project folder. It reports the three newest wayfinder maps, found at `docs/state/wayfinder-*/map.md` and `docs/features/*/raw/state/wayfinder/map.md`, each with its `feature`, `phase`, and `last_action` lines. It counts the ticket files at `docs/features/*/raw/state/spec-ticket/issues/IMPL-*.md` that do not carry a `Status: done` line, and names the first five. It lists the first ten lines of `docs/state/todo.md` that start with `- [ ]`. When any of the three has content, the message ends that part by telling the agent to start by telling the user where things stand. The formats of the map and the ticket files belong to the wayfinder and spec-ticket skills in the the-super-lab repository; this hook only reads them.

**Notes from earlier sessions.** When `~/.coworker/memory/audit.log` exists, the machine has captured session notes at least once. The message then gives the command `coworker memory search "<question>" --project <name of the project folder> --limit 10` and tells the agent to run it before asking the user for background. It adds that an error from the command does not mean there are no notes. The audit log and the search command belong to the [memory platform](../../../../memory-platform/design/memory-platform-design.md).

**The harness check.** The harness check is the `coworker check` command, run on a schedule; it writes its result to the two status files. The command belongs to the [health check](../../health-check/prd/health-check-prd.md) feature. The hook reads them as follows.

| State of the status files | What the user sees (`systemMessage`) | What the model is told |
|---|---|---|
| Every check passed and both results are fresh | `Harness check <time>: all passed.` | Nothing |
| A check failed | `Harness check <time> failed: <names>.` | The same sentence, that it concerns the walter-worker installation on this machine and not this project, and to tell the user in one line without investigating |
| `harness-check.json` is older than 2 hours, or `harness-tests.json` is older than 36 hours | Nothing | That the check has not run since that time and may have stopped |
| A file cannot be read or parsed | Nothing | That the result could not be read; the rest of the message is kept |
| Neither file exists | Nothing | Nothing |

**Notes picked for the feature.** When the folder has a feature, the hook reads `~/.coworker/memory/feature-notes/<feature>.md` and appends its first five lines that start with `- [`, each cut to 260 characters, with the date the file was saved and a warning that a note may be outdated. It skips this part when a file named `off` exists in that folder, or when the feature name is not made of lower-case letters, digits, and single hyphens. The notes come last so that no later sentence reads as part of a note. How the notes are picked is the memory platform's DSGN-E.

**Failure behaviour.** A payload that is not valid JSON makes the hook use its own working directory in place of `cwd`. A folder that is not a git repository is its own project folder. An unreadable map, ticket, todo, or notes file is treated as empty.

## DSGN-G: Telling the user that a session is waiting

This section implements PRD-K. It was read from `src/coworker/analytics/hooks/on-notification.sh` and from the ten tests in `tests/analytics/test_notification_hook.py`.

The installer registers `on-notification.sh` on the Notification event with a 10-second timeout, for these notification types only: `idle_prompt`, `permission_prompt`, `elicitation_dialog`, `elicitation_url_dialog`, and `agent_needs_input` (`setup/install.sh`; `test_installer_registers_notification_hook`).

When it runs, the hook raises one desktop notification. The title is `Claude · <last part of the payload's cwd>`, or `Claude · session` when the payload has no `cwd`. Inside a tmux session the title also carries the tmux session name in parentheses. The body is the payload's `message` with runs of whitespace collapsed to one space, or `Waiting for you` when the payload has none. On Linux the hook calls `notify-send`; on macOS it calls `osascript`. The title and body are passed as separate arguments, so characters such as quotes or `$(…)` in a message arrive unchanged and are never run by a shell (`test_message_with_shell_characters_arrives_unchanged`).

The hook stays silent and exits with status 0 in each of these cases.

| Case | How it is detected |
|---|---|
| The user switched notifications off | The environment variable `COWORKER_NOTIFY` is `0`, or the file `~/.coworker/notify-off` exists |
| The terminal raises its own alerts | `TERM_PROGRAM` is `ghostty`, `kitty`, or `iTerm.app` |
| No notifier is installed | Neither `notify-send` nor `osascript` is on the path |
| The payload is not valid JSON | Parsing fails |
| The same session notified less than 30 seconds ago | The stamp file `~/.coworker/analytics/notify/<session id>` holds a time less than 30 seconds old |

The hook never prints and never returns a non-zero status, so it cannot block or change a session. It writes one small stamp file per session under `~/.coworker/analytics/notify/`, which holds the time of that session's last notification. No code at `aee499f` removes those stamp files (QUES-T).

## DSGN-H: The OpenCode plugin

This section implements PRD-Q and corrects what the entry file says about the plugin. It was read from the four files in `.opencode/coworker-analytics/` (`index.ts`, `session.ts`, `recorder.ts`, `session-end.ts`), from `setup/install.sh`, and from `tests/hooks/opencode-session-end.bats` and `tests/setup/test_install.bats`.

**The plugin is in the repository again.** The entry file says the plugin folder is ignored by git and its source is not in the repository. Since commit `1e09176` (PR #67) the folder `.opencode/coworker-analytics/` is tracked. The installer adds the folder's path to the `plugin` list in `~/.config/opencode/config.json`, but only when that config file exists and the folder exists in the checkout being installed. It warns when the folder is missing, and it removes entries that point to a `.opencode/coworker-analytics` folder of an earlier checkout location (commit `df795c5`, PR #69; tests "does not register an OpenCode plugin path that does not exist", "still registers the OpenCode plugin when it is present", and "drops the plugin entry of an earlier checkout location").

**The session summary on quit.** OpenCode has no event for the end of a session. The plugin therefore uses two other signals. While OpenCode runs, the plugin remembers each session that became idle at least once, which means the session finished at least one turn. It leaves out sub-agent sessions, which are sessions started by another session, and sessions that the user deleted. When OpenCode quits, it calls the plugin's `dispose` function once. For each remembered session the plugin then starts one background process and returns at once, so quitting is not delayed. The background process does three steps in order.

1. It writes the session's transcript to a file in a new temporary folder with `opencode export <session id>`.
2. If the export succeeded, it runs `coworker memory capture` with a payload that names the session id, the transcript file, the folder OpenCode was started in, and the event name `SessionEnd`. This is the same payload shape the Claude Code SessionEnd hook passes.
3. It runs `coworker memory close`, whether or not the first two steps succeeded, and then deletes the temporary folder.

Each session is summarized at most once per OpenCode process, also when `dispose` is called twice. What `memory capture` and `memory close` do, and the rule that a session is captured once, belong to the memory platform (its DSGN-A); they are not restated here. The five cases in `tests/hooks/opencode-session-end.bats` cover the order of the three steps, the immediate return, the once-only rule, the skipped sessions, and the removal of the temporary folder. They need the `bun` runtime and are skipped without it.

**What the plugin still records, and what reads it.** On every OpenCode `session.created` event the plugin creates a directory under `~/.coworker/analytics/sessions/` with a generated id of the form `<date>-T<time>-<six characters>` and a `session.yaml` that holds `session_id`, `created`, `ide: "opencode"`, and `cwd`. It appends each chat message (cut to 5,000 characters) to `messages.jsonl` and each tool call before and after it runs (result cut to 10,000 characters) to `tools.jsonl`. All writes fail silently.

Since PR #27 no importer reads these directories: the import skips every hook directory whose `session.yaml` says `ide: opencode`, because OpenCode sessions are imported from OpenCode's own database ([import design](analytics-listener-design-import.md), DSGN-K). The directories are therefore written and never used (QUES-R).

When OpenCode compacts a session, which means it replaces the earlier conversation with a summary, the plugin rewrites `session.yaml` so that it holds only a `compacted` time, and runs `coworker state-update`. The rewrite drops the `ide` and `session_id` lines. Inference from the code, not shown by a test: after that, the import no longer recognizes the directory as an OpenCode directory and would import it as a hook-recorded session with an empty AI tool name, which is a second copy of a session already imported from OpenCode's database (QUES-R).

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-R | Should the OpenCode plugin stop writing per-session directories that no importer reads? | Open. At `aee499f` the plugin still writes `session.yaml`, `messages.jsonl`, and `tools.jsonl` for every OpenCode session, and the import skips them (`test_run_once_skips_opencode_hook_dirs`). Inference: the curator's pruning never deletes them, because it deletes only directories whose id is in the database and these generated ids are not. Inference: after a compaction the directory loses its `ide` line and could be imported as a duplicate. Ask the owner whether to remove the recording half of the plugin. | cicidi | no |
| QUES-S | When is the `INITIATIVE` spelling of the feature marker removed from the SessionStart hook? | Open. The code comment says to remove it after release 0.2.0 (commit `4bff338`). The test "reports the feature of a not yet migrated INITIATIVE marker, as a feature" keeps it working until then. | cicidi | no |
| QUES-T | Should the stamp files under `~/.coworker/analytics/notify/` be removed at some point? | Open. The Notification hook writes one file per session, holding one number, and nothing deletes them. | cicidi | no |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the code at `aee499f`: DSGN-F (SessionStart hook, PRs #33, #36, #50, #52, #55, #64), DSGN-G (Notification hook, PR #61), DSGN-H (OpenCode plugin, PRs #67, #69), and QUES-R to QUES-T |
