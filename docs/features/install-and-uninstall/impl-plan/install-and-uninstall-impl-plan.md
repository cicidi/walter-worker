---
feature: install-and-uninstall
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-15
---

# Install and Uninstall — Implementation Plan

The tasks that build the [design](../design/install-and-uninstall-design.md). Each task names the design clauses it implements, what it depends on, what it blocks, and how to tell it is done. The tests are in the [test-plan](../test-plan/install-and-uninstall-test-plan.md).

IMPL-O to IMPL-W are in the part [settings and switches](install-and-uninstall-impl-plan-02-settings.md). IMPL-X to IMPL-AA, IMPL-AF, IMPL-AH and IMPL-AI are in the part [the health check](install-and-uninstall-impl-plan-03-health-check.md). IMPL-AB to IMPL-AE and IMPL-AG are in the part [setup of the terminal](install-and-uninstall-impl-plan-04-setup.md). IMPL-AJ is in the part [the data of an older install](install-and-uninstall-impl-plan-05-old-data.md).

## Global Constraints

- Code is based on `master` at `44112ad` or later. Work happens on branches of the form `feat/install-and-uninstall-<task>` and lands through pull requests.
- No task may send session content off the machine by default (PRD-C). A task that touches a language-model call or the tracker keeps TST-E and TST-I passing.
- No task writes a `CLAUDE.md` file (PRD-L).
- No task deletes anything under `~/.ww/` except `ww purge` after confirmation, and the installer's removal of an old build (PRD-F, PRD-G).
- Every task runs on Linux and on macOS; a task that adds shell code uses only commands present on both (DSGN-I).
- Changes to the-super-lab (IMPL-J) are made in that repository and follow its own CLAUDE.md.
- A task that changes behavior updates the design and the test-plan in the same pull request.

## Acceptance Criteria

The feature is done when every task below is 已完成, every case in the test-plan has passed on the system the work is done on (walter-worker ARD-N), the owner's own machines have moved from the old install (TST-O), and the open questions QUES-A and QUES-B in the design have answers.

## Execution order

Shared pieces come first: the dependencies (IMPL-A) and the option mirror (IMPL-B) can start in parallel. The single `coworker` (IMPL-C) follows. Then come the parts that change data flow (IMPL-D, IMPL-E), the `CLAUDE.md` change (IMPL-N), services (IMPL-M) and purge (IMPL-I). Packaging (IMPL-F) waits for IMPL-B and IMPL-C. The macOS fixes (IMPL-L), the opencode/cursor script (IMPL-H), migration (IMPL-G) and the-super-lab changes (IMPL-J) follow. Removing the old installer (IMPL-K) is last.

## IMPL-A Complete the memory dependencies and model cache

**状态：** 已完成（2026-12-25，walter-worker PR #134，合并提交 `a443159`）

Add `fastembed` and `graphifyy` to the `[memory]` extra in `pyproject.toml`, and correct the comment that says graphify has no distribution. Set the fastembed model cache to `~/.coworker/models/` instead of `/tmp/fastembed_cache` (DSGN-B, DSGN-D).

**依赖：** 无
**挡住：** IMPL-C
**完成标准：** in a clean `uv tool install "walter-worker[memory] @ ."` environment, memory setup succeeds, and a second run after clearing `/tmp` downloads no model.

## IMPL-B Option mirror and option reader

**状态：** 已完成（2026-12-25，walter-worker PR #134，合并提交 `a443159`）

At session start, write `CLAUDE_PLUGIN_OPTION_TRACKER_REPO` and `CLAUDE_PLUGIN_OPTION_CLOUD_LLM` into the `options:` section of `~/.coworker/coworker.yaml`. One function in `coworker` returns both values from that file only, with `off` and empty as defaults. Show the first-session message once, through `systemMessage` (DSGN-C).

**依赖：** 无
**挡住：** IMPL-D, IMPL-E, IMPL-F, IMPL-H
**完成标准：** TST-S passes, and unit tests cover the mirror, the reader and the defaults.

## IMPL-C One coworker at ~/.coworker/bin

**状态：** 已完成（2026-12-25，walter-worker PR #134，合并提交 `a443159`）

One installer program that both the plugin and the opencode/cursor script call. It computes the build key, takes the lock, builds into a new `~/.coworker/tools/<build>/` with `uv tool install` and uv's folders under `~/.coworker/`, switches the `~/.coworker/bin/` links only on success, keeps the previous build, writes `build.json`, and creates the `~/.local/bin/coworker` link unless a real file is there. The short name `ww` is linked the same way (analytics-dashboard IMPL-DS). It reads the installed plugin version from `installed_plugins.json`, runs only on a fresh session start, and never rebuilds over an editable install. Add `ww self-install --editable <checkout>`. When uv is missing, it shows the install command (DSGN-B).

**依赖：** IMPL-A
**挡住：** IMPL-F, IMPL-H, IMPL-I, IMPL-L, IMPL-M
**完成标准：** TST-C, TST-D and TST-T pass.

## IMPL-D Cloud switch and retry queue

**状态：** 已完成（2026-12-25，walter-worker PR #134，合并提交 `a443159`）

`LLMClient` stops falling back to DeepSeek or Gemini just because a key is set. It uses the provider named by `cloud_llm` and nothing else. The same rule covers mem0's model setting, the session summary (`src/coworker/analytics/outcome.py:219`), the handoff summary, the dashboard button, `knowledge`, `memory train`, `scripts/decision_extractor.py` and `scripts/gap_filler.py`; `scripts/polish-loop-driver.sh` stops unless `cloud_llm` is `zai`. `autoworker` and `memory validate` remove the routing variables before calling `claude`. When Haiku fails and `cloud_llm` is `off`, the job is queued in `~/.coworker/llm-queue/`, retried at the next session start or end, and dropped with one log line after three failures; the dashboard shows the queue length. Without the `claude` command, model features switch off instead (DSGN-D).

**依赖：** IMPL-B
**挡住：** 无
**完成标准：** TST-E, TST-F, TST-G and TST-H pass.

## IMPL-E Tracker by option, host label and local folder

**状态：** 已完成（2026-12-25，walter-worker PR #134，合并提交 `a443159`）

Handoff and tracker code decide where items go in the order of DSGN-E: the project's `tracker:` line, then `tracker_repo` when it is private and `gh` is logged in, else `~/.coworker/tracker/`. A public repository is refused with a message. Every GitHub item gets the `host:<machine name>` label and queries filter by it. Add `~/.coworker/machine.yaml` with the machine name and id (DSGN-E).

**依赖：** IMPL-B
**挡住：** IMPL-J
**完成标准：** TST-I and TST-J pass.

## IMPL-F Plugin packaging

**状态：** 已完成（2026-12-25，walter-worker PR #134，合并提交 `a443159`）

Add `.claude-plugin/marketplace.json` with the four plugins (ARD-W), the `the-super-lab` entry listing `skills/`, the `mattpocock-skills` entry rooted at `import-skills/`, and `.claude-plugin/plugin.json` for `walter-worker` with the two options and the dependencies on both. Move every hook that `setup/install.sh` registers today into `hooks/hooks.json`; each calls `~/.coworker/bin/coworker`, and every Python step uses `~/.coworker/bin/python`. The SessionStart hook calls IMPL-C first, then IMPL-B and IMPL-G, and shows the Qdrant steps when asked (DSGN-A, DSGN-G).

**依赖：** IMPL-B, IMPL-C
**挡住：** IMPL-G, IMPL-K
**完成标准：** `claude plugin validate .` passes, and TST-A, TST-K, TST-L and TST-N pass on Linux.

## IMPL-G Move machines off the old install

**状态：** 已完成（2026-12-25，walter-worker PR #134，合并提交 `a443159`）

At session start the plugin detects the old install by the manifest or by old hook commands in `~/.claude/settings.json`; while it is there, the plugin's hooks only show the message of DSGN-H. Change `setup/uninstall.sh` to remove old hooks by command pattern when the manifest is missing or has no schema version. Teach `ww check` to find hooks in `installed_plugins.json`. Add `ww statusline`. Remove the `walter-worker-upgrade` skill (DSGN-H).

**依赖：** IMPL-F
**挡住：** IMPL-K
**完成标准：** TST-O passes on the owner's Linux machine.

## IMPL-H opencode and cursor script

**状态：** 已完成（2026-12-25，walter-worker PR #134，合并提交 `a443159`）

One script with `install`, `update` and `uninstall`. Install clones both repositories from `master` into `~/.coworker/src/`, calls IMPL-C, asks for `tracker_repo` and `cloud_llm` when there is no Claude Code plugin and writes them to `~/.coworker/coworker.yaml`, links the walter-worker skills and the-super-lab's `skills/` and `import-skills/` into `~/.config/opencode/skills/` and `~/.cursor/skills/`, and registers the analytics plugin in opencode's `config.json`. Update pulls, calls IMPL-C, and refreshes the links. Uninstall removes the links, the `config.json` entry and `~/.coworker/src/` (DSGN-G).

**依赖：** IMPL-B, IMPL-C
**挡住：** IMPL-K
**完成标准：** TST-P passes on a machine without Claude Code.

## IMPL-I Purge command

**状态：** 已完成（2026-12-25，walter-worker PR #134，合并提交 `a443159`）

`ww purge` refuses while a walter-worker plugin or the opencode/cursor script is installed. Otherwise it lists, with sizes, all of `~/.coworker/`, the `~/.local/bin/coworker` link and the `ww` link (analytics-dashboard IMPL-DS), the services and the walter-worker blocks in each catalogued project's `CLAUDE.local.md`. It deletes them only after confirmation, says that GitHub issues stay, and reminds the user about a hand-installed Qdrant (DSGN-G).

**依赖：** IMPL-C, IMPL-M
**挡住：** 无
**完成标准：** TST-M passes.

## IMPL-J the-super-lab changes

**状态：** 已完成（2026-12-25，the-super-lab PR #30，合并提交 `36cdd05`）

In the-super-lab: make the repository installable as the `the-super-lab` plugin (with `skills/`), the `mattpocock-skills` plugin (with `import-skills/`, ARD-W) and the `the-super-lab-personal` plugin (with `personal-skills/`); replace relative paths that leave a skill's folder with `${CLAUDE_PLUGIN_ROOT}`; let spec-ticket and wayfinder read the tracker in the order of DSGN-E, use `~/.coworker/tracker/` instead of `.scratch/`, and filter by the `host:` label.

**依赖：** IMPL-E
**挡住：** IMPL-K
**完成标准：** TST-A shows the-super-lab skills, including the imported ones, and no personal skills; a wayfinder query on a machine lists only that machine's issues.

## IMPL-L macOS fixes

**状态：** 已完成（2026-12-25，walter-worker PR #134，合并提交 `a443159`）

Portable replacements for `md5sum`, `find -xtype l`, `/proc/uptime` and the `/home/%` query; a session-end detach that survives on macOS (QUES-A); the machine name from `scutil`; the Qdrant manual steps with `QDRANT__SERVICE__HOST=127.0.0.1`; macOS jobs in CI (DSGN-I).

**依赖：** IMPL-C
**挡住：** IMPL-K
**完成标准：** TST-B and TST-R pass on Apple Silicon and Intel.

## IMPL-M Service command

**状态：** 已完成（2026-12-25，walter-worker PR #134，合并提交 `a443159`）

`ww service install`, `restart` and `remove` for the dashboard and the scheduled `ww check`: a systemd user unit and timer on Linux, LaunchAgents on macOS, both running `~/.coworker/bin/coworker`. IMPL-C calls `restart` after a successful rebuild (DSGN-G).

**依赖：** IMPL-C
**挡住：** IMPL-I, IMPL-K
**完成标准：** TST-U passes on Linux and macOS.

## IMPL-N CLAUDE.local.md only

**状态：** 已完成（2026-12-25，walter-worker PR #134，合并提交 `a443159`）

Move the STATIC block that `ww project sync` writes from the project `CLAUDE.md` into `CLAUDE.local.md`, and stop `ww init` from writing `CLAUDE.md`. `ww upgrade` stops merging the global rules template (DSGN-F).

**依赖：** 无
**挡住：** IMPL-K
**完成标准：** TST-N passes.

## IMPL-K Remove the old installer

**状态：** 已完成（2026-12-25，walter-worker PR #134，合并提交 `a443159`）

Delete `setup/install.sh` and `setup/update.sh`, keep `setup/uninstall.sh` for one more release, and rewrite the README install section to the one-step commands, with uv as the stated prerequisite (ARD-L, ARD-T).

**依赖：** IMPL-F, IMPL-G, IMPL-H, IMPL-J, IMPL-L, IMPL-M, IMPL-N
**挡住：** 无
**完成标准：** the README shows one command per tool for install, update and uninstall, and the full test-plan passes.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.7 | 2026-12-26 | Part 04 added (setup of the terminal): IMPL-AB to IMPL-AE |
| 0.6 | 2026-12-25 | Part 03 added (the health check): IMPL-X to IMPL-AA |
| 0.5 | 2026-12-25 | IMPL-C and IMPL-I: the short name `ww` (analytics-dashboard IMPL-DS) |
| 0.4 | 2026-12-25 | Part 02 added (settings and switches): IMPL-O to IMPL-W |
| 0.3 | 2026-12-25 | IMPL-F and IMPL-J: four plugins, the imported skills in `mattpocock-skills` (ARD-W) |
| 0.2 | 2026-12-15 | After the spec review: IMPL-M and IMPL-N added; IMPL-B, C, D, E, F, G, H, I, J rewritten to the revised design |
| 0.1 | 2026-12-15 | First draft: IMPL-A to IMPL-L |
| 0.7.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.7.2 | 2026-12-27 | The list of parts names IMPL-AF (part 03) and IMPL-AG (part 04) |
| 0.8.0 | 2026-12-27 | Global Constraints: `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.8.1 | 2026-12-28 | The list of parts names IMPL-AH |
| 0.8.2 | 2026-12-28 | The list of parts names IMPL-AI |
| 0.9.0 | 2026-12-28 | Part 05 added (the data of an older install): IMPL-AJ |
