---
feature: install-and-uninstall
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-15
---

# Install and Uninstall — Test Plan

Cases that show the [PRD](../prd/install-and-uninstall-prd.md) is met. Each case names the requirement it covers and how it runs: an automated test, a CI job, or by hand with the steps. The tasks that make them pass are in the [impl-plan](../impl-plan/install-and-uninstall-impl-plan.md). "A clean machine" means a fresh user account, or a container, with `uv` installed, no `~/.ww/` and no walter-worker plugin.

TST-W to TST-AI are in the part [settings and switches](install-and-uninstall-test-plan-settings.md). TST-AJ to TST-AX are in the part [the health check](install-and-uninstall-test-plan-health-check.md). TST-AY to TST-BF are in the part [setup of the terminal](install-and-uninstall-test-plan-setup.md). TST-FT to TST-FY are in the part [the data of an older install](install-and-uninstall-test-plan-old-data.md).

Cross-client checks, including the Codex footer, are in [Compatibility](install-and-uninstall-test-plan-compatibility.md).

## Test Cases

| ID | Covers | Given | Expect | How it runs | 结果 |
|---|---|---|---|---|---|
| TST-A | PRD-A, PRD-D, PRD-M | a clean Linux machine with Claude Code | `claude plugin marketplace add cicidi/walter-worker`, then `claude plugin install walter-worker@walter-worker` are the only commands; after the first session start `~/.ww/bin/ww` and the `~/.local/bin/ww` link exist, the-super-lab skills are listed as `the-super-lab:`, wayfinder and implement as `mattpocock-skills:` (ARD-W), humanizer as `blader-humanizer:` and humanizer-zh as `op7418-humanizer-zh:` (ARD-AM), no personal skill is listed | CI job in a container, plus by hand once | 部分通过：2026-12-16 临时 HOME 演练（真实 `claude plugin` 安装 + uv 构建，Linux）34/34；容器 CI 和真实会话未跑。2026-12-25 改成四个 plugin 后在临时 HOME 重跑安装和卸载：`the-super-lab` 13 个 skill，`mattpocock-skills` 4 个，`--prune` 一并删除。2026-12-25 合并后从 GitHub 的 master 在空的临时 HOME 安装：两个依赖 13 和 4 个 skill，个人包另装后 9 个。2026-12-27 用 the-super-lab PR 85 的分支在临时 HOME 装三个导入包：4、1、1 个 skill |
| TST-B | PRD-A, PRD-O | the same on macOS, Apple Silicon and Intel, with only the built-in Python | install succeeds and every hook exits 0 during one scripted session | on a Mac: `pytest tests/` and `bats tests/setup/ tests/hooks/`; until 2026-12-26 CI macOS jobs | 部分通过：2026-12-25 CI 的 macOS 任务（pytest 和 bats，Apple Silicon 和 Intel）在 PR #134 的提交 `45ad64b` 上通过；真实的 plugin 安装和一次会话没有在 Mac 上跑 |
| TST-C | PRD-J | four orders: plugin only, script only, plugin then script, script then plugin | `~/.ww/bin/ww` is the only `ww` that hooks, skills and the script call; no second copy is installed | automated shell test per order | 部分通过：pytest `tests/python/test_installer.py`；四种顺序的 shell 测试未写 |
| TST-D | PRD-J | an installed build and plugin updates that change the build key. The Claude plugin export has no Git history and the build’s checkout is stale. Test a full marketplace, a depth-one marketplace at or beyond the candidate commit, and an unreachable marketplace origin. Also start Claude from an older export and depth-one marketplace after Codex has upgraded the shared build. | the older session does not rebuild. Local proof that the Claude export is older also skips the fetch and warning. A fresh session rebuilds once from the new Claude export or Codex checkout when Git proves the upgrade. The depth-one marketplace stays shallow, and a failed fetch keeps the prior build and reports the explicit install command. Resume, clear and compact never rebuild. An editable install is never rebuilt. | pytest on the installer | 通过：pytest `tests/python/test_installer.py`（2027-01-02，含全量和浅克隆、marketplace 已前进、远端不可达及 Codex 先升级场景） |
| TST-E | PRD-C, PRD-H | `cloud_llm` is `off`, `DEEPSEEK_API_KEY` and `GEMINI_API_KEY` are set, `claude -p` is made to fail | no request goes to DeepSeek or Gemini from memory, mem0, summary, handoff or dashboard; the job is queued | pytest with the HTTP client and `claude` mocked | 通过：pytest `tests/python/test_cloud_switch.py`（2026-12-16） |
| TST-F | PRD-H | `cloud_llm` is `deepseek` and Haiku fails | the call goes to DeepSeek and never to Gemini | pytest with mocks | 通过：pytest `tests/python/test_cloud_switch.py`（2026-12-16） |
| TST-G | PRD-H | a queued job whose Haiku call keeps failing | it is retried on three days and then dropped with one log line; many runs on one day count once, each asks the model for one job, and they drop nothing; a job that never gets an answer does not hold up the others; a job file that cannot be used is dropped and the next one runs | pytest | 通过：pytest `tests/python/test_cloud_switch.py`（2026-12-27） |
| TST-H | PRD-H | `cloud_llm` is `off`, keys set, a proxy variable that routes `claude` elsewhere is set | `autoworker` and `memory validate` call `claude` without the routing variables | pytest with mocks | 通过：pytest `tests/python/test_cloud_switch.py`（2026-12-16） |
| TST-I | PRD-I, PRD-C | `tracker_repo` names a private test repository; then the repository is made public; then `gh` is logged out | items carry `host:<machine name>` and queries return only this machine's items; a public repository gets nothing and the user is told; logged out, items go to the local folder with a message | by hand against a scratch GitHub repository | 未跑 |
| TST-J | PRD-I, PRD-B | `tracker_repo` is empty; then a project's `CLAUDE.local.md` has its own `tracker:` line, including one with a comment, an empty value or bytes that are not UTF-8, one in an HTML comment or a code block, and one asked for from a folder below | a handoff is appended to `~/.ww/tracker/<feature>/map.md` (the folder where the skills keep `issues/NN-<slug>.md`) and `gh` is never called; with the project line, the project line wins | pytest with `gh` mocked to fail if called | 通过：pytest `tests/python/test_tracker.py`（2026-12-27） |
| TST-K | PRD-E | an installed plugin, then a new commit on `master` that changes `src/` | one `claude plugin update walter-worker@walter-worker` (or the automatic update) brings the new skills, the next fresh session rebuilds `ww`, and the dashboard restarts | CI job, plus by hand once | pass 2026-12-26: by hand on the owner's Linux machine (plugin 41491abd to 608ea00f; the installer was started with the input of a fresh session; the dashboard restarted on the new build) |
| TST-L | PRD-F | an installed plugin with data in `~/.ww/` | after `claude plugin uninstall walter-worker@walter-worker --prune -y`, a listing of `~/.ww/` with hashes is unchanged except the plugin's options file, `~/.claude/settings.json` has no walter-worker hook, and the-super-lab is gone | automated shell test | 通过：2026-12-16 临时 HOME 演练，`--prune -y` 后 `~/.coworker/` 不变 |
| TST-M | PRD-G | `~/.ww/` with data, a service, and a walter-worker block in a project's `CLAUDE.local.md` | with a plugin installed, `ww purge` refuses and names the uninstall command; after uninstall it lists every path with sizes; any answer but yes, end of input, or input that is not a terminal deletes nothing; yes leaves no `~/.ww/`, no link (`coworker` or `ww`), no service and no block, keeps the rest of `CLAUDE.local.md`, `CLAUDE.md`, a real file at `~/.local/bin/coworker` and the files next to each deleted path, and says GitHub issues remain; text after a block without its end marker stays; a `CLAUDE.local.md`, `installed_plugins.json` or `settings.json` that cannot be read, and old hooks, make it refuse | pytest with a temporary home (`tests/python/test_purge.py`) | 部分通过：pytest `tests/python/test_purge.py`；2026-12-16 临时 HOME 演练（no 不删、yes 删除）；有服务和 CLAUDE.local.md 块的场景未跑；`ww` 的链接：pytest 通过（2026-12-25） |
| TST-N | PRD-L | hashes of `~/.claude/CLAUDE.md` and of a project's `CLAUDE.md` taken before install | both are the same after install, `ww init`, `ww project sync`, a session with a feature active, update and uninstall | automated shell test | 部分通过：2026-12-16 临时 HOME 演练，安装和各 hook 前后 CLAUDE.md 哈希相同；`ww init` 未在演练里跑 |
| TST-O | PRD-N | a machine set up with the old `install.sh`; a second one whose manifest was deleted; a third whose `settings.json` cannot be read; a home folder with an apostrophe in its name | after installing the plugin, its hooks only show the migration message on both; after `bash setup/uninstall.sh` they work, no hook runs twice, and no skill is listed twice; on the third it removes nothing and says so | automated in temp HOMEs: `tests/python/test_migrate.py` `test_tst_o_a_machine_of_the_old_install_sh`, `test_tst_o_b_a_machine_whose_manifest_was_deleted`; `tests/setup/test_uninstall.bats`; then by hand on the owner's Linux machine, the second case in a container | 部分通过：pytest 两个用例；2026-12-16 临时 HOME 演练（无 manifest）14/14；2026-12-25 业主机器（有 manifest）：装 plugin 后 `uninstall.sh` 删 153 个文件和 8 个 hook，新会话没有重名的 skill，`ww check` 四项 ok；迁移提示和 hook 不重复运行没有单独看 |
| TST-P | PRD-K, PRD-D, PRD-E, PRD-F | a clean machine with opencode and cursor but no Claude Code | the script's `install`, `update` and `uninstall` each work as one command; skills, including imported ones, appear and disappear in both tools; `~/.ww/` survives uninstall; with `cloud_llm` off, model features are off | CI job in a container | 部分通过：2026-12-16 临时 HOME 演练（opencode 用替身程序）14/14；容器 CI 未跑 |
| TST-Q | PRD-C, PRD-B | a clean machine with default options, one full session with memory, summary and handoff | the only outbound connections are to Anthropic through `claude -p`, to GitHub and PyPI at install, and to the embedding model host once | by hand, with outbound connections logged by a proxy or firewall | 未跑 |
| TST-R | PRD-O | a macOS machine without Qdrant | the Qdrant steps the user asks for bind Qdrant to `127.0.0.1` and keep its data under `~/.ww/` | by hand on macOS | 未跑 |
| TST-S | PRD-P | a clean machine after install | the first fresh session shows one message naming both options, `/plugin configure walter-worker@walter-worker`, and that turning on a cloud model sends session content to DeepSeek or Gemini; the second session shows nothing; option values set through `/plugin configure` appear in `~/.ww/coworker.yaml` at the next session start; a session of Codex changes neither value, and its message names `ww config set` | pytest on the hook output, plus by hand once | 通过：pytest；2026-12-16 临时 HOME 演练，首个会话显示一次，第二个不显示 |
| TST-T | PRD-J, PRD-A | two sessions start at once; then a rebuild runs with the network cut | one build happens; the failed rebuild leaves the old build working and `build.json` unchanged; a real file at `~/.local/bin/coworker` is left alone and the user is told; the short name `ww` is linked under the same rule (analytics-dashboard TST-FM) | pytest on the installer | 通过：pytest `tests/python/test_installer.py`（2026-12-16）；`ww` 的链接：pytest 通过（2026-12-25） |
| TST-V | PRD-L, DSGN-L | a user with hooks of their own in `~/.claude/settings.json`, skills in `~/.claude/skills/`, a `~/.claude/CLAUDE.md`, and a git repo that is not in the project catalog | after install and one session in that repo, the settings file, every file under `~/.claude/skills/`, `~/.claude/CLAUDE.md` and the repo (no `CLAUDE.local.md`, no `docs/state/`) are byte-identical; edits and commits in the repo are not refused; the session start gives the model no `additionalContext` | automated shell test in a temporary home, plus by hand once with a real Claude Code | 部分通过：pytest `tests/python/test_tst_v_non_interference.py`；2026-12-16 临时 HOME 演练 34/34；真实 Claude Code 会话未跑 |
| TST-U | PRD-A | a clean Linux and a clean macOS machine | `ww service install` starts the dashboard and schedules `ww check`; `remove` stops and removes both; when systemd cannot be reached, it deletes the files, says that the services still run, and exits 1; with `--dry-run` both name the same files as the real run and change nothing | automated shell test on each system | 部分通过：pytest `tests/python/test_service.py`（模拟）；2026-12-25 业主机器（Linux systemd）`ww service install` 后 dashboard 和 check 定时器都是 active；`remove` 和 launchd 未跑 |
| TST-BG | PRD-AX | opencode support off, then on | its sessions are imported only when it is on | `test_auto_import.py` `test_run_once_imports_opencode_only_when_enabled` | pass 2026-12-26 |
| TST-BI | PRD-AZ | the marketplace file | every plugin of the-super-lab names `master` | by hand: read `.claude-plugin/marketplace.json` | pass 2026-12-26 |
| TST-BJ | PRD-BA | a build and installed plugins, one of them installed for a project and for the user, and one from another marketplace | the commit, the build and each plugin of walter-worker with the user's version; when there is no build, the output says so | `test_cli.py` `test_the_versions_to_compare_two_machines` | pass 2026-12-26 |
| TST-FO | PRD-K | an opencode `config.json` that is a link to a file with permissions 640 | `install` leaves the old text in `~/.ww/backups/`, replaces the file the link names in one step, and keeps the link and the permissions | `tests/python/test_opencode_cursor_script.py` `test_opencode_config_is_copied_first_and_replaced_in_one_step` | pass 2026-12-26 |
| TST-FZ | PRD-F | a clone with a changed file, a new one, an ignored one, a commit that is not pushed, on another branch too, one in the reflog or of a missing worktree, a stash, a hook, a file that git does not watch, a second worktree; one that git cannot read; something else in `src/`; a folder that is a link; and a clone with only what Python and Node.js leave and a tag from origin | `uninstall` keeps the clone, names what is in it and the command that deletes it; the other clone, the links and the plugin entry go; what a link leads to stays; the last clone goes | `tests/python/test_opencode_cursor_script.py` `test_uninstall_*` | pass 2026-12-28 |

## Test Execution Order

1. Unit tests first: TST-D, TST-E, TST-F, TST-G, TST-H, TST-J, TST-M, TST-S, TST-T.
2. Then the install cases on Linux: TST-A, TST-C, TST-K, TST-L, TST-N, TST-P, TST-U, TST-V.
3. Then macOS: TST-B, TST-R, TST-U.
4. Then the by-hand cases on real machines: TST-I, TST-O, TST-Q.

## Expected Pass Threshold

Every case must pass on the system the work is done on, Linux or macOS (walter-worker ARD-N). TST-B and TST-R are about macOS and are run when somebody works on a Mac. A privacy case (TST-E, TST-H, TST-I, TST-J, TST-Q) that fails blocks the release, with no exceptions.

## Traceability

| Requirement | Cases |
|---|---|
| PRD-A | TST-A, TST-B, TST-T, TST-U |
| PRD-B | TST-J, TST-Q |
| PRD-C | TST-E, TST-I, TST-Q |
| PRD-D | TST-A, TST-P |
| PRD-E | TST-K, TST-P |
| PRD-F | TST-L, TST-P, TST-FZ |
| PRD-G | TST-M |
| PRD-H | TST-E, TST-F, TST-G, TST-H |
| PRD-I | TST-I, TST-J |
| PRD-J | TST-C, TST-D, TST-T |
| PRD-K | TST-P, TST-FO |
| PRD-L | TST-N, TST-V |
| PRD-M | TST-A |
| PRD-N | TST-O |
| PRD-O | TST-B, TST-R |
| PRD-P | TST-S |
| PRD-AV | TST-N, TST-V |
| PRD-AW | TST-U |
| PRD-AX | TST-BG |
| PRD-AZ | TST-BI |
| PRD-BA | TST-BJ |

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.9 | 2026-12-26 | Part on setup of the terminal added: TST-AY to TST-BF |
| 0.10 | 2026-12-26 | Traceability of PRD-AV to PRD-AZ; TST-BG, TST-BI added |
| 0.8 | 2026-12-25 | Part on the health check added: TST-AJ to TST-AX |
| 0.7 | 2026-12-25 | TST-M and TST-T: the short name `ww` (analytics-dashboard TST-FM) |
| 0.6 | 2026-12-25 | Part on settings and switches added: TST-W to TST-AI |
| 0.5 | 2026-12-25 | TST-A: imported skills are listed as `mattpocock-skills:` (ARD-W) |
| 0.4 | 2026-12-16 | TST-O: the automated temp-HOME tests named beside the by-hand run |
| 0.3 | 2026-12-16 | TST-V added (non-interference with an existing Claude Code, DSGN-L) |
| 0.2 | 2026-12-15 | After the spec review: TST-S, TST-T, TST-U added; TST-A, D, E, H, I, J, K, L, M, N, O, P, Q, R rewritten |
| 0.1 | 2026-12-15 | First draft: TST-A to TST-R |
| 0.11 | 2026-12-26 | TST-FO added |
| 0.12 | 2026-12-26 | TST-H without the scripts that are gone (walter-worker IMPL-I) |
| 0.13 | 2026-12-26 | The program is called `ww` (walter-worker PRD-X) |
| 0.14 | 2026-12-26 | TST-BJ added; TST-K passed by hand |
| 0.15 | 2026-12-26 | TST-J: odd `tracker:` lines; TST-U: `remove` without systemd |
| 0.16 | 2026-12-27 | TST-G: an outage, a job that never gets an answer, a damaged job file (ARD-AK) |
| 0.17.0 | 2026-12-27 | TST-A: the two humanizer plugins (ARD-AM) |
| 0.17.1 | 2026-12-27 | TST-O: a `settings.json` that cannot be read, and a home folder with an apostrophe |
| 0.17.2 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.17.3 | 2026-12-27 | TST-A: two commands, not one |
| 0.18.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.19.0 | 2026-12-27 | TST-J: a line in a comment or a code block, and a folder below the checkout |
| 0.20.0 | 2026-12-28 | TST-S: a session of Codex (cicidi/walter-worker#251) |
| 0.21.0 | 2026-12-28 | TST-U: `--dry-run` |
| 0.22.0 | 2026-12-28 | Part on the data of an older install added: TST-FT to TST-FY |
| 0.23.0 | 2026-12-28 | TST-FZ added |
| 0.23.1 | 2026-12-28 | TST-FZ: the cases of a review; passes |
| 0.23.2 | 2027-01-02 | TST-D: verify the shared build refresh after a plugin update in Codex and Claude Code (#463) |
