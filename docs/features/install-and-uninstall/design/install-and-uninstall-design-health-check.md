---
feature: install-and-uninstall
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Install and Uninstall — Design: the health check

This is a part of the [install and uninstall design](install-and-uninstall-design.md). It meets the [PRD part on the health check](../prd/install-and-uninstall-prd-health-check.md). Clause identifiers continue from the entry file, which ends at DSGN-M. The decisions are ARD-Z to ARD-AH in the [decision history](../decision-history/install-and-uninstall-decision-history.md). Terms such as harness and hook are in the [glossary](../../walter-worker/design/walter-worker-design.md#glossary).

Three pieces are in the entry file and are not repeated here: DSGN-G has the services that run the check, the test run with its checkout and its tools, and the rule for a machine that slept.

The behavior was read from `src/coworker/cli_check.py`, `src/coworker/service.py` and `src/coworker/analytics/hooks/on-session-start.sh` at `07fe388`, and corrected on 2026-12-26 with IMPL-AF.

## Design

### DSGN-N The command and its result files

This implements PRD-AB, PRD-AG, PRD-AH and PRD-AL.

`ww check` runs the quick checks of DSGN-O in the order of that table. It prints one line for each check that ran: the time in square brackets, `ok` or `FAILED`, the name, and a sentence of detail. The skipped checks are named together in one last line, `skipped: <names>`, and in the result (QUES-H). The exit status is 1 when a check failed, and 0 otherwise, even when every check was skipped.

`ww check --tests` does the test run instead of the quick checks and prints one line. When it finds no checkout to test, it says how to name one, exits with status 1 and writes no result.

| File in `~/.ww/status/` | Written by | Fields besides `ts`, `time`, `awake` and `ok` |
|---|---|---|
| `harness-check.json` | `ww check` | `checks`: for each check that ran, its `name`, `ok` and `detail`; `skipped`: the names of the checks that do not apply here |
| `harness-tests.json` | `ww check --tests` | `repo` and `commit`; `ruff_ok`; the counts `passed`, `failed`, `skipped` and `error`, each only when pytest names it; `detail`, one sentence |

`ts` is the time of the run in seconds since 1970, `time` is the same time as local text, `awake` is the machine's time awake (DSGN-G), and `ok` is the verdict. In `harness-check.json`, `ok` is `null` when every check was skipped: nothing was looked at, so nothing passed. A result is written to a temporary file in the same folder and then renamed over the old one, so a reader sees the old result or the new one. Neither form touches the other's file (ARD-AD).

In the test run, `ok` is true only when both ruff and pytest exit with status 0. Each of the two may take 600 seconds; after that it is stopped together with the processes it started, because `uv run` is only the parent of the pytest that does the work. The counts come from pytest's summary line, and no other part of the output is kept (ARD-AF). When a tool did not do its work, `detail` says which one and what happened: it timed out, it could not be started, or it ended with an exit status that means neither success nor findings. When `git` cannot name the commit, `commit` is `unknown`; that alone does not fail the run (QUES-K).

A check handles the errors it expects, such as a file that does not parse. Any other error is a failure of that check, and the other checks still run (QUES-L). Its detail is `the check itself broke:`, the kind of error, and the file when the error names one. The text of the error is left out, because it can quote what was read.

The command never calls `systemctl`, and it starts ruff and pytest as modules of a Python, not by their names, because a scheduler's environment may lack both the session services and the user's search path (ARD-AA). The test run finds `uv` only through the search path. The services therefore carry the `PATH` of the shell that installed them (DSGN-G).

### DSGN-O The quick checks

This implements PRD-AC, PRD-AD, PRD-AE, PRD-AF, PRD-BC, PRD-BD and PRD-BI. Each check is a function of the home folder that answers pass, fail, or "does not apply here".

| Name in the result | Passes when | Skipped when |
|---|---|---|
| `dashboard` | the dashboard replies | no dashboard service file is installed |
| `hooks` | at least one walter-worker hook is listed and every listed file exists | the plugin is not installed, there is no manifest of the old install, and no hook is listed |
| `codex hooks` | Codex reports enabled and trusted Walter Worker hooks | no Codex executable or profile config is found |
| `session data` | no finished reply is missing from the database | Claude Code has no transcripts (its record files of sessions) |
| `opencode data` | no session of OpenCode that stopped changing two hours ago is missing from the database | the support for OpenCode is off, or there is no `opencode.db` |
| `claude state` | `.claude.json` holds a key besides `mcpServers` | the file does not exist |
| `tmux` | the version, the plugins and the block are in place, and the sessions are saved ([DSGN-U](install-and-uninstall-design-setup.md#dsgn-u)) | `ww setup` never ran |
| `git` | `git --version` is 2.38 or later, which knows `safe.bareRepository`: walter-worker's git calls in the user's folders pass `-c safe.bareRepository=explicit`, so a bare repository found inside a cloned folder, and the programs its config names, are not used | no `git` is on the search path |
| `opencode plugin` | walter-worker's plugin was loaded when OpenCode was last used on its screen, and is of the version of `ww` | no `opencode` is on the search path, its support is off, it was never used, or it is not certain |
| `old data` | never: it fails while files of the older install wait for `ww migrate` ([DSGN-Y](install-and-uninstall-design-old-data.md)) | there are none |
| `codex rule` | the rule that lets sessions of Codex run `ww ask --from-codex` is as `ww setup` wrote it, and every condition for it still holds ([walter-worker-swarm DSGN-AB](../../walter-worker-swarm/design/walter-worker-swarm-design-asking-models.md#dsgn-ab)) | there is no such rule |

**Dashboard.** The port is taken from the first of these that exists: the macOS service file `com.walter-worker.dashboard.plist`, `walter-worker-dashboard.service`, or the hand-made `coworker-dashboard.service` of the old install. For the last two, the override files in the folder `<service file>.d/` count too, and the last `--port` wins. Without a port it is 8099. The check sends one request to `http://127.0.0.1:<port>/` and waits at most 15 seconds, longer than the dashboard waits for the command of its password. The request never goes through a proxy named in the environment, because the proxy's own error page would count as a reply (ARD-AL). Any HTTP reply passes, including 401, which asks for a password, but not 503: the dashboard is closed then, because its password cannot be read, and the check repeats its reason. The service file alone decides whether a dashboard is expected, so a service that the user stopped on purpose fails.

**Hooks.** Two lists are read: the plugin's (DSGN-H says how it is found) and the hooks in `~/.claude/settings.json` whose command contains `/.coworker/analytics/hooks/`, which the old install wrote. The check fails when a listed file is missing, when `settings.json` cannot be read as JSON, when the machine has the plugin or the old manifest and no hook is listed, or when `settings.json` has `disableAllHooks: true` or turns the plugin off in `enabledPlugins` (ARD-AL). The settings of a single project are not looked at. An empty list is what a wiped `settings.json` looks like (ARD-AC).

**Codex hooks.** Read `config.toml` in `CODEX_HOME` or `~/.codex` for the Walter Worker
plugin and the hooks feature setting. If enabled, query the installed client's local app server
using `hooks/list` from the home directory. Disabled, untrusted and modified hooks are failures
with a pointer to `/hooks`. If the client cannot supply metadata, report that trust could not be
verified. The app-server request lists hooks without starting a session or approving any of them.
The shared and Codex-specific hook manifests give each handler a distinct review title (#334).

**Session data.** The check looks for finished replies that are newer than the newest reply of Claude Code in the analytics database, and fails when the oldest of them ended more than two hours ago (ARD-AG). Prompts, and messages of OpenCode in the same database, do not count (ARD-AL). A reply is finished when the transcript has Claude Code's `turn_duration` entry after the reply's last text. Sessions that a script started are left out, because they can have their hooks off. The database is the one the setting `session.storage.path` names, or `~/.ww/analytics/analytics.db`, and it is opened read-only. A missing database, or one without a readable time, is a failure. How messages get there is in the [analytics-listener design](../../analytics-listener/design/analytics-listener-design.md).

**OpenCode data.** The check for the sessions of OpenCode, which have no transcript: it compares the time each session of the user's in `opencode.db` was last changed with the time stored for that same session in the analytics database (`closed_at`, which the importer sets to that time; a time without an offset is read as local time, as the old importer wrote it), and fails when a session is not stored or changed after what is stored, and has not changed for two hours since, for then no import is coming: the plugin imports when a turn ends ([analytics-listener](../../analytics-listener/design/analytics-listener-design.md) DSGN-C). A session that changed within the two hours may be in a turn, and is not judged. Sub-agents count in the session that started them and are not asked. Each session is compared on its own: a later session that was imported does not cover an earlier one that was left out (review of cicidi/walter-worker#336). Never having imported a session of OpenCode is not a failure by itself: only a session that is missing is. The line names `ww analytics once`, which imports at once, and the update of the plugin, for a plugin of another version imports nothing. A damaged `coworker.yaml` skips the check, as it does not say whether the support is on. Found on 2027-01-01 on a machine where nine sessions of two weeks were missing and no other check said so.

**Claude state.** `~/.claude.json` is where Claude Code keeps its own state. When `CLAUDE_CONFIG_DIR` is set, the file is inside that folder. An earlier `ww sync` left only `mcpServers` in it. A file that does not parse is read again after half a second, because Claude Code rewrites it about once a minute.

**OpenCode plugin.** The check compares the times at which two files were last written. One is OpenCode's list of prompts, `prompt-history.jsonl` in `~/.local/state/opencode/` (or under `XDG_STATE_HOME`). OpenCode writes it at each prompt and, once it exists, at each start of its screen. The check asks for its time and does not open it. The other is the mark, `~/.ww/status/opencode-plugin`. The plugin writes it when it is loaded, and after that when OpenCode reports any event, at most once a minute. Its only content is OpenCode's version. It is written as a new file and then renamed, so what stood there is replaced and never written into. The check fails when the list is more than ten minutes newer than the mark, or when there is no mark. The plugin leaves the mark while the support is off too; otherwise what was done before somebody turned it on would look like work without the plugin.

Where the plugin is, the check takes from the entry in OpenCode's settings: `config.json`, `opencode.json` or `opencode.jsonc` in `~/.config/opencode/` (or under `XDG_CONFIG_HOME`). It searches their text for that one path and keeps nothing else, because the files can hold keys. The advice follows from it: install it when there is no entry or its folder is gone, start OpenCode again and run the script's `update` when it is the clone of that script, and update the checkout when it is another one, because the script would replace its entry. The message also names the folder of OpenCode's log. OpenCode 1.19.5 writes there when a plugin fails at its start, and writes nothing when the plugin's file cannot be read or is gone (tried).

The check is skipped when it cannot be sure. That is so when one of the two times lies in the future, because the clock was ahead. It is so when OpenCode was not used since `coworker.yaml` last changed, or when that file is damaged and does not say whether the support is on. It is also so when the installed plugin has no `mark.ts`, the file that writes the mark, or when OpenCode was last used less than seven days after that file came to the machine. An OpenCode that was already open then still runs the older plugin, which leaves no mark.

Two other sources were rejected. `opencode.db` also holds conversations and logins, and its time changes with commands such as `opencode models` too (tried with 1.19.5). `analytics.db` gets the sessions of OpenCode only when somebody runs `ww analytics once`.

Some cases stay unseen: a session without the screen, such as `opencode run`, does not write the list. `XDG_STATE_HOME` does not reach the services of DSGN-G, so with it only a check by hand finds the list. The lead of the work, not the owner, decided that `opencode run` stays uncovered. A second OpenCode that has the plugin hides one that lacks it. A plugin that is loaded but whose hooks OpenCode no longer calls leaves its mark.

These cases fail wrongly:

- A screen has been open since before the first plugin with a mark, for more than seven days. A new start ends it.
- The screen is `opencode attach` to an OpenCode on another machine, whose plugin leaves its mark there.
- The clock is set back by more than ten minutes right after a prompt, and nothing is typed after that. The next prompt or start ends it.
- The plugin cannot write its mark: the disk is full, or the folder `status` is read-only. `ww check` cannot write its own result then either.
- A folder stands where the mark belongs. The message says so and says to delete it.
- The plugin is registered in another place, such as the settings of one project or a file named by `OPENCODE_CONFIG`. It leaves its mark as well, but without one there are no seven days for it, and the message wrongly says that it is not installed.

**OpenCode's version.** OpenCode loads walter-worker from the clone in `~/.ww/src/walter-worker`, and `ww` is a build of its own. An update in Claude Code or Codex renews only `ww`, and only the opencode/cursor script renews the clone (DSGN-G). So the same check compares the build key (DSGN-B) of the clone with the one in `build.json`. It does not compare commits: `commit` is empty there after `ww self-install` with the folder of a plugin, which is no git repository. The check fails when the keys differ and OpenCode was used on its screen after `ww` was built. Which of the two is older does not matter. The clone can be the newer one, for example when a build failed. The script's `update` helps in both cases, because it builds `ww` from the clone.

It stays quiet in three cases. In the first, what OpenCode uses is the same in the clone and in the folder that `ww` was built from: the plugin, the hook scripts and the skills; or that folder is gone. In the second, `ww` was built from a checkout of the user's own, which is an editable install or a folder with `.git`. In the third, the plugin is registered from another place than the clone. A change in the skills or the plugin alone builds no new `ww`, so it is not seen before the next change under `src/`.

Nothing refreshes the clone by itself, because each tool has its own step for an update (ARD-B). A pull also takes the newest `master` and not the version of `ww`, needs the network, and stops at a clone that somebody changed. And an OpenCode that is open would keep the plugin it has loaded and run the new scripts with it.

**Which folder.** `~/.claude` above stands for Claude Code's folder. When `CLAUDE_CONFIG_DIR` names another one, every check looks there and nowhere else. One function, `claude_dir` in `src/ww/migrate.py`, names the folder for all of them (QUES-N). The services get the variable of the shell that installed them (DSGN-G), because a scheduler does not know it.

### DSGN-P What a session start shows

This implements PRD-AI, PRD-AJ and PRD-AK. The session-start hook reads the two result files. A result is recent for 2 hours (quick checks) or 36 hours (test run). An older one gives no verdict; it counts as stopped when the machine was awake for longer than that limit without a new result (ARD-AH, DSGN-G).

The hook's reply has two parts: `systemMessage`, which is meant for the user, and `additionalContext`, which the model reads.

| State of the results | `systemMessage` | `additionalContext`, only in a catalog project |
|---|---|---|
| No file, or only old results of a machine that was off or asleep | nothing | nothing |
| At least one recent result, no failure, none stopped, every file readable | `Harness check <time>: all passed.` | nothing |
| The same, but the only recent result is one in which every quick check was skipped | `Harness check <time>: nothing was checked.` | nothing |
| A recent result with a failure | `Harness check <time> failed: <names>.` For each failed result one such sentence, with its own time | the same, and: `This concerns the walter-worker installation on this machine, not this project. Tell the user in one line. Do not investigate or fix it unless the user asks.` |
| A result that counts as stopped | `The scheduled harness check has not run since <time>. It may have stopped.` For the test run: `harness test run` | the same, and: `Tell the user in one line.` |
| A file that cannot be read or lacks a field | `The harness check result <file> could not be read.` | the same, and: `Tell the user in one line.` |

The names are those of the failed quick checks; for the test run the name is `tests`. Each file is read on its own, so failures, stopped checks and unreadable files are reported together, and one never hides another (QUES-I, QUES-J). The time in `all passed` is that of the first recent result.

Outside a catalog project the model is told nothing (DSGN-L). The user gets every sentence in the `systemMessage` column there too (QUES-M). No result, whatever it holds, can make the start of a session fail.

The sentences come before the notes picked for the feature, so that a failure is not read as part of a note.

### DSGN-Q The schedule

This implements PRD-AM. `ww service install` creates it (DSGN-G, ARD-S, ARD-Y). On a machine where that command was never run, no check is scheduled. As long as there is no result, the session start says nothing about the check.

### DSGN-R Ownership of sub-problems

| 子问题 | 归属 | 依据 |
|---|---|---|
| Whether Claude Code displays `systemMessage` at session start | AI 查 | QUES-G |
| Whether the user hears of a stopped check outside a catalog project | 人决定 | QUES-M: yes, decided 2026-12-26 |
| Whether sessions of `opencode run` are covered | AI 查 | No. Their times are only in `opencode.db`, beside the logins. Decided by the lead session, not by the owner (cicidi/walter-worker#285) |
| Whether an OpenCode installation is checked | 人决定 | Its plugin is (cicidi/walter-worker#285) |
| Whether the clone of OpenCode is refreshed or only reported | AI 查 | Only reported: ARD-B, and the reasons in DSGN-O. Decided by the author, not by the owner (cicidi/walter-worker#297) |
| Whether a Cursor installation is checked | 人决定 | UNKNOWN: the research and PR #52 speak only of Claude Code |

## Further Notes

The research and its adversarial review, both of 2026-12-05, are in the research file (`docs/features/walter-worker/research/2026-12-05-harness-loop-batch7.md` at `07fe388`) and the review file (`docs/features/walter-worker/research/2026-12-05-harness-loop-batch7-advocate.md` at `07fe388`). The review proposed a limit of 300 seconds for the test run and the code has 600; the reason is UNKNOWN.

## Open Questions

The feature has one table of open questions, in the [entry file](install-and-uninstall-design.md#open-questions). QUES-G to QUES-N there are about the health check.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-25 | First version: DSGN-N to DSGN-R, from the draft in walter-worker PR #141, checked against the code at `07fe388` |
| 0.2 | 2026-12-26 | Links to deleted documents name their path and commit instead (walter-worker ARD-L) |
| 0.3 | 2026-12-26 | DSGN-N, DSGN-O: the fifth quick check, `tmux` |
| 0.4 | 2026-12-26 | DSGN-N to DSGN-P as IMPL-AF built them: skipped checks are named, a check that breaks is a failed check, each result is told with its own time and in every folder, `CLAUDE_CONFIG_DIR` is followed |
| 0.5 | 2026-12-27 | DSGN-N, DSGN-O: four cases in which a check passed without having looked at the right thing, and a test run that went on after its time (ARD-AL) |
| 0.5.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.5.2 | 2026-12-27 | DSGN-Q: says plainly which command was never run, and that a missing result is what keeps the session start silent |
| 0.6.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.7.0 | 2026-12-28 | DSGN-N, DSGN-O, DSGN-R: the quick check `opencode plugin` (cicidi/walter-worker#285) |
| 0.7.1 | 2026-12-28 | DSGN-O, DSGN-R after a review: how the mark is written, where the plugin is, the advice, what fails wrongly |
| 0.8.0 | 2026-12-28 | DSGN-O, DSGN-R: the check compares the clone of OpenCode with `ww` (cicidi/walter-worker#297) |
| 0.9.0 | 2026-12-28 | DSGN-O: the quick check `old data` (cicidi/walter-worker#300) |
| 0.9.1 | 2026-12-28 | Dashboard: a closed one fails, with its reason (from IMPL-U of cicidi/walter-worker#302) |
| 0.10.0 | 2027-01-01 | DSGN-O: the quick check `codex rule` (cicidi/walter-worker#272) |
| 0.11.0 | 2027-01-02 | DSGN-O: the quick check `git`, 2.38 or later (after walter-worker PR #413) |
| 0.12.0 | 2027-01-01 | DSGN-O: the quick check `opencode data` |
| 0.13.0 | 2027-01-02 | DSGN-O: `opencode data` names PRD-BI, and a `closed_at` without an offset is local time (cicidi/walter-worker#518) |
