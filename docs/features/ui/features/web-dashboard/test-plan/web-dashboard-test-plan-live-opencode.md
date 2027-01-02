---
feature: web-dashboard
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Web Dashboard — Test Plan: sessions of OpenCode on the Live page

This is a part of the [test plan](web-dashboard-test-plan-live-sessions.md). It tests the [design part on OpenCode](../design/web-dashboard-design-live-opencode.md) and the [PRD part](../prd/web-dashboard-prd-live-opencode.md), in the order of the tasks IMPL-EL, IMPL-EM and IMPL-EN of the [plan](../impl-plan/web-dashboard-impl-plan-08-live-opencode.md). Issue cicidi/walter-worker#273.

Every case passed on 2026-12-28 on Linux with OpenCode 1.19.5. macOS and other versions of OpenCode were not tried. The identifiers are those of the whole dashboard.

## How the cases run

A **door** is the socket through which the dashboard asks the plugin inside OpenCode (DSGN-EJ). A **window** is one OpenCode with its screen in a terminal. The **card's sessions** are the session the user talks to and its subagents. A **request** is one permission OpenCode asks for.

No case uses the owner's OpenCode, its settings or its login. There are four ways to run a case:

- **The driver.** `tests/hooks/opencode-rules.bats` already loads the plugin under `bun` and sends it calls and events as OpenCode 1.19.5 makes them, against the real hook scripts and a home folder of its own. The cases of the plugin use it in `tests/hooks/opencode-live.bats`; the driver itself is `tests/hooks/opencode-drive.ts`, which both files share. A test talks to the door with a few lines of Python. The tests run `bun` with its garbage collection off, because Bun 1.3.14 loses about 3 of 100 script runs with it (14 of 400 on 2026-12-28). Bun 1.4.4, which is inside OpenCode 1.19.5, lost none of 1,200, so OpenCode itself is not touched by it.
- **A stand-in door.** The cases of the dashboard are in `tests/python/test_live_opencode.py`. A socket that the test opens answers in place of the plugin.
- **Recorded requests.** The requests are copied once from OpenCode 1.19.5 into `tests/python/fixtures/live_opencode/`, one file for each kind, so that the driver and the stand-in door send what OpenCode really sends.
- **By hand, in a box.** The box is a real OpenCode 1.19.5 in a tmux server of its own. It has its own home folder, a small local program in place of the model service that answers with the tool calls a script names, the plugin from the checkout, and the branch's dashboard on a local port. The steps are under [Steps by hand](#steps-by-hand).

## Test Cases

### IMPL-EL — the state record and the card

| ID | Covers | What is checked | How it runs | Result |
|---|---|---|---|---|
| **TST-IA** | PRD-GG | The events of one turn give working, waiting, working and idle, with the prompt, the tool and what the call is for, and never the command (DSGN-EH). A message without a turn changes no state, and the second of the two idle events changes nothing | `opencode-live.bats` "a turn goes through working, waiting and idle, and a message alone starts nothing" | pass 2026-12-28 |
| **TST-IB** | PRD-GH | A subagent writes no record of its own; its tool and its request count for the main session. The state stays waiting while another request of the card's sessions is open. A session whose parent OpenCode does not tell is left out | `opencode-live.bats` "a subagent counts in the card of its main session" | pass 2026-12-28 |
| **TST-IC** | PRD-GH | The start decides (DSGN-EI): a window writes a record with the tmux name; `serve`, `web` and `acp` write one without it; `run`, and a start with an option before the word, such as `--log-level ERROR serve`, write none | `opencode-live.bats` "the kind of start decides whether there is a card" | pass 2026-12-28 |
| **TST-ID** | PRD-GH | In a window, a session at rest is written as ended when another session gets a prompt, and its next prompt opens it again. One that works or waits is kept. In `serve` none is ended this way | `opencode-live.bats` "a session that was left at rest ends, one that waits stays" | pass 2026-12-28 |
| **TST-IE** | PRD-GI | Each prompt writes the number and the start time of the process. `live.py` says ended when that process is gone or the number belongs to a later one, and the importer counts no session for the folder | `opencode-live.bats` "each prompt records the process, and a deleted session ends"; `test_live_opencode.py` `test_a_session_whose_process_is_gone_has_ended`, `test_the_importer_passes_the_folder_over` | pass 2026-12-28 |
| **TST-IF** | PRD-GL | No hook waits for a state script. A script that hangs is stopped after 5 seconds with what it started. While scripts wait, only an older tool call of the same session is dropped, never a prompt or a waiting state. A missing script breaks nothing | `opencode-live.bats` "OpenCode waits for no state script, and one that hangs is stopped" | pass 2026-12-28 |
| **TST-IG** | PRD-GL | With the support off no script starts and no record is written. Switched off in the middle, each session that had a record is written as ended once | `opencode-live.bats` "with the support off nothing is written, and what was written ends" | pass 2026-12-28 |
| **TST-IH** | PRD-GL | The edit gate, the PR mode and the start text work when `live.ts` fails: the six ways are below the table. An edit without a feature and `gh pr create` in the PR mode `ask` are refused each time, and the plugin's start is not held up | `tests/hooks/opencode-rules.bats` "the edit gate and the PR mode hold whatever the part for the Live page does" | pass 2026-12-28 |
| **TST-II** | PRD-GG | The card of a session of OpenCode has the accessible OpenCode logo on the web and the mark `OpenCode` in the terminal, the state, the prompt, the reply, the tool, the folder and the tmux name. A waiting card says "answer in the terminal" | `tests/browser/test_pages.py` `test_a_session_of_opencode_has_its_card`; `tests/tui/test_cards.py` `test_a_session_of_opencode_has_its_card` | pass 2026-12-28 |
| **TST-IJ** | PRD-GG, PRD-GH, PRD-GI | In a real OpenCode the card goes through working, waiting, idle and ended on the web page and in `ww dashboard`; a session with a subagent has one card; `kill -9` ends the card at the next look; `opencode run` and a background call of walter-worker make none | By hand in the box, steps 1 | pass 2026-12-28 |
| **TST-IK** | PRD-GL | In a real OpenCode with a `live.ts` that throws at load, an edit without a feature and `gh pr create` in the PR mode `ask` are refused | By hand in the box, steps 2 | pass 2026-12-28 |

The six ways of TST-IH: `live.ts` throws while it is loaded; it has a syntax error; the file is missing; it never finishes loading; one of its hooks throws; a timer of it throws. For each the driver copies the plugin's folder and puts another `live.ts` in it. An error in a timer reaches no code of the plugin. A window of OpenCode only logs it, so for this way the driver catches it as the window does.

### IMPL-EM — the door

| ID | Covers | What is checked | How it runs | Result |
|---|---|---|---|---|
| **TST-IL** | PRD-GJ, PRD-GK | A door is opened only in a window, in a tmux pane whose terminal is that of the process, with a version of OpenCode that was tried (DSGN-EJ). Each case below the table has no door, tries no other folder, and leaves the reason in the state record | `opencode-live.bats` "the door opens in a tmux window of a version that was tried, and nowhere else" | pass 2026-12-28 |
| **TST-IM** | PRD-GJ | The folder is made with the rights 0700, and one that was there with 755 is set to 0700. A folder that is a link or belongs to another user gets no door. The socket has 0600 and the name of DSGN-EJ. Sockets of processes that are gone are removed, others are kept | `opencode-live.bats` "the folder and the socket are the user's alone" | pass 2026-12-28 |
| **TST-IN** | PRD-GJ | The door gives the open requests of one main session and its subagents in their order, each with the tool of its call and a `bash` call with its arguments. `once` and `reject` go out through the named call with a body the plugin made. Only `true` counts as done; an id that is not open any more says so | `opencode-live.bats` "the door gives the open requests and passes on allow once and reject" | pass 2026-12-28 |
| **TST-IO** | PRD-GJ, PRD-GL | The door refuses, with a reason and without a call to OpenCode: `always`, a text, a prompt, an unknown field, an unknown form, a line over 4 kB, a line that is no JSON, a request of another main session, and every line while the support is off. A guest with no whole line is sent away after 2 seconds; after a whole line the desk has 10 seconds, and when it does not answer the connection ends and the dashboard reports the answer as unknown (real `send()`, time checked); a ninth guest is turned away | `opencode-live.bats` "the door takes allow once and reject and nothing else", "the door answers a request that takes longer than its idle time", "the real send() confirms a slow answer, and reports one the desk did not answer in time" (skipped where the requirements of ww are not installed, as in the job `bats` of CI); `test_live_opencode.py` `test_an_answer_the_desk_takes_longer_than_two_seconds_for_is_still_confirmed`, `test_an_answer_the_door_does_not_confirm_in_time_is_not_known`, `test_the_dashboard_waits_for_the_desk_as_long_as_the_door_does` | pass 2027-01-02 |
| **TST-IP** | PRD-GJ | The list follows the events: asked adds a request, replied takes it off. The idle, the error and the deletion of a session take its requests and its kept calls off, a subagent's too. A call id used again in a later turn gives the later call | `opencode-live.bats` "the open requests follow the events of each session" | pass 2026-12-28 |
| **TST-IQ** | PRD-GL | When the door throws while it opens or while it answers, OpenCode's hooks go on, the states are still written, and the edit gate and the PR mode still refuse | `tests/hooks/opencode-rules.bats` "the edit gate and the PR mode hold when the door throws" | pass 2026-12-28 |
| **TST-IR** | PRD-GJ, PRD-GL | In a real OpenCode an answer reaches the request with its id; a wrong, a used and a late id change nothing; there is no door outside tmux, in `serve`, or with a folder that is a link | By hand in the box, steps 3 | pass 2026-12-28 |

The cases of TST-IL without a door: outside tmux; `TMUX_PANE` set in a terminal that was started from a tmux pane; `serve`, `web`, `acp` and `run`; a version that is not on the list; a version that cannot be read; a path of the socket that is too long.

### IMPL-EN — the answer from the card

| ID | Covers | What is checked | How it runs | Result |
|---|---|---|---|---|
| **TST-IS** | PRD-GJ | The dashboard connects only to a socket with the name of DSGN-EJ and the number of the recorded process, in the door's folder, where folder and socket are real, the user's own and closed to others. On Linux the process behind it is the recorded one. A socket planted elsewhere or under another name gets no connection | `test_live_opencode.py` `test_only_the_socket_of_the_recorded_process_is_asked`, `test_another_process_behind_the_socket_is_not_asked` | pass 2026-12-28 |
| **TST-IT** | PRD-GK | Each row of the table in DSGN-EK gives the question, the command and the answers "Allow once" and "Reject" in the form of `answers.py`, from the recorded requests. The mark changes with the id and with every part of the content. Of several requests the first is shown with the number that follow, and a subagent's names the subagent | `test_live_opencode.py` `test_each_kind_of_request_is_shown_whole`, `test_of_several_requests_the_first_is_shown_with_what_a_rejection_takes_along`, `test_the_mark_changes_with_the_id_and_the_content` | pass 2026-12-28 |
| **TST-IU** | PRD-GJ, PRD-GK | Each entry of "In the terminal only" in DSGN-EK gives a reason and no answers. The additions are below the table. Below the limits nothing is cut | `test_live_opencode.py` `test_what_cannot_be_shown_whole_is_answered_in_the_terminal`, `test_without_a_door_the_card_says_why`, `test_below_the_limits_nothing_is_cut` | pass 2026-12-28 |
| **TST-IV** | PRD-GJ, PRD-EW | `answer` in `live.py` asks the door again, compares the mark and sends the id with `once` or `reject`. Nothing is sent when the mark changed, the request is no longer open, another answer holds the pane's lock or was given a moment before, the pane is not found, or the answer is a text. A waiting record without an open request is shown as working | `test_live_opencode.py` `test_an_answer_goes_to_the_request_that_was_shown`, `test_nothing_is_sent_when_it_is_not_the_request_that_was_shown`, `test_two_answers_at_the_same_moment_send_one` | pass 2026-12-28 |
| **TST-IW** | PRD-DG, PRD-GK | A request from another machine gets neither the command nor the mark nor the id, and its answer is refused | `test_live_opencode.py` `test_another_machine_gets_no_command_and_sends_no_answer` | pass 2026-12-28 |
| **TST-IX** | PRD-GJ, PRD-GK | On the page the card shows the whole command or change, wraps a long row and says how many rows there are when not all fit. "Reject" says before the press what it takes with it. A click sends, and the card says sent or no longer open. A card for the terminal has the reason and no buttons, and an idle card has no line to type | `tests/browser/test_page_answers_opencode.py` | pass 2026-12-28 |
| **TST-IY** | PRD-GJ, PRD-GK | `ww dashboard` shows and sends the same as the page | `tests/tui/test_board_answers_opencode.py` | pass 2026-12-28 |
| **TST-IZ** | PRD-GJ, PRD-GK, PRD-GL | In a real OpenCode each row of the table in DSGN-EK is allowed and refused from the page and from `ww dashboard`; cases for the terminal send nothing; a call the PR mode refuses never becomes a request | By hand in the box, steps 4 | pass 2026-12-28 |

The additions of TST-IU: a record without a door, with its reason; a form of the door that the dashboard does not know; an `edit` request whose call is not known; a carriage return, an escape sign and a sign that turns the reading direction, while a new line and a tab are drawn.

## Steps by hand

Each list starts with the box running: OpenCode 1.19.5 in a pane of the box's tmux, in a project of the box's catalog, and the dashboard and `ww dashboard` open.

**Steps 1 (TST-IJ).**

1. Type a prompt whose turn makes one `bash` call that asks. The card appears as working, then waiting.
2. Allow in the window. The card is working, then idle, with the prompt and the end of the reply.
3. Type a prompt that starts a subagent which edits. There is still one card, and it waits while the subagent asks.
4. Type `/new` and a prompt. The first card says ended, and the second is there.
5. End OpenCode with `kill -9`. Both cards say ended at the next look.
6. Run `opencode run` with a prompt, and once with `--pure`, as walter-worker's background calls do. No card appears.

**Steps 2 (TST-IK).**

1. Copy the plugin's folder, put a `live.ts` in it that throws in its first line, and register the copy. Repeat the steps with a syntax error, with a file that never finishes loading, and with a `door.ts` that throws at once and again from a timer.
2. With no feature in the project, have the model write a file. The call is refused with the reason of the edit gate, and no file is made.
3. In the PR mode `ask`, have the model run `gh pr create`. The call is refused with the reason of the PR mode.

**Steps 3 (TST-IR).**

1. Have the model run a `bash` call that asks. Ask the door, and reply `once` with the id it gave. The command runs.
2. Send the same id again, a made-up id, and the id of a request that was answered in the window. Each says "no longer open", and nothing runs.
3. Have the model make two calls that ask. Reply `reject` to one. Both are rejected, and the turn ends.
4. Start OpenCode outside tmux, then as `opencode serve`, then with `~/.ww/opencode` as a link. Each time there is no socket, and the card says "answer in the terminal" with the reason.

**Steps 4 (TST-IZ).**

1. For `write`, `edit`, a patch that changes and deletes a file, `bash`, `bash` with a folder of its own, and `bash` in a folder outside the project: allow once from the page, and see that exactly this call ran. Repeat each with "Reject", and each from `ww dashboard`.
2. For a question of the agent, a tool of an MCP server, a patch that moves a file onto another, and a command with a carriage return: the card gives the reason and has no buttons.
3. Send the live states and the answer route a request with the header `X-Forwarded-For`, as a proxy adds it. The live states hold no command, and the answer is refused.
4. In the PR mode `ask`, have the model run `gh pr create`. The card never waits for it.

## Test Execution Order

In the order of the tasks. For IMPL-EL: `bats tests/hooks/opencode-live.bats tests/hooks/opencode-rules.bats`, then `tests/python/test_live_opencode.py`, then the cases of the page and of `ww dashboard`, then TST-IJ and TST-IK by hand. IMPL-EM and IMPL-EN are one pull request: the same files in the same order, then TST-IR and TST-IZ by hand, last, on the branch's dashboard before the merge. The cases with `bats` need `bun`; those of the page need Playwright and Chromium.

## Expected Pass Threshold

Every case passes. A case that fails stops the delivery of its task; TST-IH, TST-IK and TST-IQ stop it first, because they stand for the edit gate and the PR mode. The tests of the other agents (`tests/hooks`, `tests/python/test_live_answers.py`, `tests/python/test_live_answers_codex.py`) pass unchanged, except the one in `tests/hooks/opencode-record.bats` that IMPL-EL names.

## Traceability

| Requirement | Cases |
|---|---|
| PRD-GG | TST-IA, TST-II, TST-IJ |
| PRD-GH | TST-IB, TST-IC, TST-ID, TST-IJ |
| PRD-GI | TST-IE, TST-IJ |
| PRD-GJ | TST-IL, TST-IM, TST-IN, TST-IO, TST-IP, TST-IR, TST-IS, TST-IU, TST-IV, TST-IX, TST-IY, TST-IZ |
| PRD-GK | TST-IL, TST-IT, TST-IU, TST-IW, TST-IX, TST-IY, TST-IZ |
| PRD-GL | TST-IF, TST-IG, TST-IH, TST-IK, TST-IO, TST-IQ, TST-IR, TST-IZ |
| PRD-DG | TST-IW |
| PRD-EW | TST-IV |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | Created with TST-IA to TST-IZ (cicidi/walter-worker#273) |
| 0.2.0 | 2026-12-28 | The results; the names of the tests as written; more ways to fail in TST-IK; how the driver runs `bun` |
