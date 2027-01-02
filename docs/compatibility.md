# Walter Worker 四端 CLI 兼容性标准

适用 Claude Code、Codex、OpenCode 和 Cursor Agent CLI。以功能 PRD 和 Claude Code 的已验证行为为基线。相同的操作应产生同口径的结果，进入同一套 Walter Worker 数据与界面。宿主可以有不同的菜单或接口。原生入口受限时，必须验证可用的等价入口，并说明仍无法提供的字段或动作。Cursor 编辑器和 Cursor Agent CLI 分别验收。

## 必须一致的功能

| 功能 | 一致性要求 | 怎么测试 |
| --- | --- | --- |
| 安装与健康检查 | 每端可独立安装、升级、重装和卸载。明确区分插件已发现、hook 已启用、已信任、已触发、已写入。 | 用空配置和有旧配置的环境分别安装，重开会话，升级后检查信任状态，再跑一条 prompt 和只读命令。用 `ww check` 对照原生状态。 |
| 项目、feature 与上下文 | 四端加载同一份共享规则和正确的本地上下文。新旧文件的优先级明确，feature、worktree 和 handoff 不串。 | 在两个 worktree 写不同标记，分别启动、切换 feature、恢复会话。对照客户端读取值、Live 和历史会话归属。 |
| Hooks、门禁与审批 | 同一事件语义能追溯到同一会话和动作。允许、拒绝、取消和中断结果正确，宿主审批保持有效。 | 逐个触发启动、prompt、工具前后、审批、停止、中断和结束。捕获事件 ID，复放重复及乱序事件，验证收敛。 |
| 状态栏 | 对齐项目、路径、feature、会话、模型与推理、上下文、时长、Git/PR/checks、PR mode、Agent Lead 和 Walter Worker 版本。成本按可用的数据源展示。 | 用同一分支和 worktree 状态逐字段比对 Claude 显示、其他端的原生栏及等价入口。再测窄窗口、慢 GitHub、无网络及旧值。 |
| 采集与统计 | prompt、reply、技能、工具、文件改动、token、缓存、耗时、错误及成本使用同一口径。区分未知、估算和零。 | 记录原始事件，逐条核对 SQLite、API 和 UI。用一条有原始耗时的工具调用验证数值，用重试和重导入验证去重。 |
| Web Live 与 Terminal Dashboard | 同一会话的运行态、等待态、可用操作和字段一致。回复或审批必须到达正确的会话。 | 同时打开两版 Dashboard，把会话从运行推进到等待、完成和关闭。核对状态转换和统计值，测慢首包、断线、恢复、切页和退出。 |
| 历史、恢复、Memory 与协作 | 搜索、恢复、摘要、记忆、handoff、任务分配和审阅在各端按共同语义工作。 | 写入唯一标记及一条任务，在新会话搜索、恢复、加载并验证归属。支持的写动作使用合成项目，缺少宿主能力的步骤单独列证。 |
| Super Lab skills 与 MCP | 区分发现、加载、依赖可用、实际完成。公开、导入和 opt-in 个人技能使用明确的安装范围。 | 从干净会话验证技能发现，用同一合成输入跑关键链路，例如 ingest → write → review。核对工具解析、离线模式和可观察输出。 |

## 各端怎么开始验收

| 客户端 | 从真实 CLI 取证 |
| --- | --- |
| Claude Code | 记录 `claude --version`。核对 Walter Worker 插件与状态栏配置。使用 `ww statusline on --dry-run` 检查安装将改什么，并从新会话观察实际状态栏。 |
| Codex | 记录 `codex --version`。用 `/hooks` 核对启用和信任，用 `/statusline` 核对原生列项。实际跑一条 prompt 和只读工具，对账两版 Dashboard 和数据入库。 |
| OpenCode | 记录 `opencode --version`，用 `opencode debug skill` 核对技能发现。独立验证项目规则注入、运行时事件、Live 状态以及退出后的历史导入。 |
| Cursor Agent CLI | 记录 `agent --version` 或 `cursor-agent --version`。交互及无头路径分别跑。核对实际触发的 hooks、transcript 和 Walter Worker 入库。Cursor 编辑器的版本或技能目录不能作为 CLI 通过证据。 |

## 可重复的测试流程

1. 使用同一个 Walter Worker 提交、固定 fixture、独立的临时配置和数据目录。记录操作系统、CLI 和插件版本、登录及审批状态。给每端的项目、feature、会话和事件设置唯一标记。
2. 先跑自动回归，再做真实 CLI 测试。回归命令从源码根目录运行。

   ```sh
   python -m pip install -e '.[test,browser-test]'
   python -m playwright install chromium
   bats tests/setup/ tests/hooks/
   python -m pytest tests/analytics/ tests/python/ tests/compatibility/
   WW_BROWSER_TESTS=required python -m pytest tests/browser/
   env -u NO_COLOR TERM=xterm-256color COLORTERM=truecolor python -m pytest tests/tui/
   ```

3. 用同一份临时数据库对账 Web 和 Terminal。保留 API 返回值、终端截图及数据库查询结果。交互测试的 Live 记录也应来自同一个隔离运行环境。

   ```sh
   ww analytics dashboard --host 127.0.0.1 --port 18099 --db "$FIXTURE_DB"
   # 在第二个终端打开同一份数据库
   WW_ANALYTICS_DB="$FIXTURE_DB" ww dashboard live
   ```

4. 一旦单端通过，跑四端并发。覆盖同 checkout、同仓库不同 worktree、不同仓库、以及一个客户端卡住或重启。交错发送 prompt、工具、审批、中断和重试。比较每端的会话 ID、事件数、字段值与可见界面。
   三端的自动化并发和耗时测量用下面两条命令。它们重放录下的真实事件，不启动客户端，不代替真实的四端并发。

   ```sh
   WW_TEST_CLIENTS=required python -m pytest -q tests/compatibility/test_clients_together.py
   python tests/compatibility/measure.py --json results.json
   ```

5. 留一行证据给每个用例，含客户端及版本、提交、PRD 条款、命令、预期、实际、证据、结论和 issue。用例状态为通过、失败、阻塞或经确认不适用。按 feature 检查改动及相关回归，按阶段跑全矩阵。

## 性能和放行

- 在同一台机器上记录单端和四端并发的冷启动和预热表现。比较 hook 延迟、写入、查询、状态栏及页面更新的 p50、p95 和最大值，并记录 CPU、内存、SQLite 锁等待及重试。模型响应和网络时间单独记。
- 状态栏先按 PRD 的半秒响应目标验收。两版 Live 的轮询基线是 3 秒，单独测从原始事件到 SQLite、再到界面显示的延迟。模拟慢 GitHub、断线和数据库写锁，确认其他会话仍可继续工作。
- 2027-01-02 的结果和预算建议见[验收清单](features/install-and-uninstall/test-plan/install-and-uninstall-test-plan-compatibility.md#并发与性能结果2027-01-02)。Claude Code、Codex、OpenCode 的重放并发在数据库、归属、审批和门禁上通过。Live 有两项失败，三端都一样：已计数的 prompt 或工具调用重放后算两次；回合进行中有一次导入，也会算两次。回复入库后接口自己恢复，打开着的页面要重新打开才恢复。状态栏能否半秒内画完未定，单端和三端同时跑都有超过的测量，也有没超过的。四端总结论因 [#341](https://github.com/cicidi/walter-worker/issues/341) 阻塞。预算待维护者批准。
- 丢事件、重复计数、错误归属、错发回复或门禁失效均阻止放行。没有真实客户端证据的项记为阻塞。平台限制只有在规格记录原因且替代流程验过后才能关闭。

## 定时审计与修理入口

每轮读取本清单，按功能和文件轮转审计 Walter Worker 与 The Super Lab。记录已检查的提交、文件和证据。新缺陷先在目标仓库查已开、已关 issue 及开放 PR，只为未覆盖且可复现的问题提 issue。issue 包含版本、文件、最小复现、预期、实际和验收条件。性能噪声或缺少客户端运行证据时保留为待验证。

本机使用 `walter-worker-compatibility-audit.timer` 每 10 分钟触发一次（`cadence.conf` 覆写为 `*:0/10`）。上一轮仍运行时跳过重叠触发。审计从公开上游提交读取源码，在本地保存进度；上游更新时，优先复查变化的文件。每轮最多创建一条经过查重和证据复核的 issue。定时审计是源码核查，四端真实会话和并发性能仍需按上面的步骤验收。

审计记录保存在本机 `~/.local/state/walter-worker-compatibility-audit/`，来源为同目录的 `audit.py` 和用户级 systemd 定时器。

- 每轮比对两仓库完整 Git 文件清单与 `progress.json`。按路径和 blob 续读，文件改变后从头复查。每仓库每轮最多读取三个文件片段。全遍结束后开启下一遍。
- `runs/<轮次>.json` 保存上次提交、本次提交、文件、字符区间（起点含、终点不含）、功能、四端分别判断和已发 issue。仅以 completed 轮次认定完成。旧版进度存于 `progress.pre5.json`，缺少四端判断的文件重新检查。
- `coverage.md` 汇总每个功能的覆盖缺口及全部路径。partial 仍要续读，manual 需人工检查，empty 单列。二进制和无法解码的文件在轮到时分类。文件读完后仍要做四端验收。

```sh
systemctl --user list-timers walter-worker-compatibility-audit.timer
journalctl --user -u walter-worker-compatibility-audit.service -n 30
```

详细字段和已有证据见[四端验收清单](features/install-and-uninstall/test-plan/install-and-uninstall-test-plan-compatibility.md)。功能源清单见 [Walter Worker PRD](features/walter-worker/prd/walter-worker-prd-feature-list.md)。发布门槛跟踪在 [#335](https://github.com/cicidi/walter-worker/issues/335)。

## 维护点

每发现一条新的四端兼容问题，就在表尾加一行：定时审计每提一条 issue 自动记进 `~/.local/state/walter-worker-compatibility-audit/maintenance.jsonl`，改本文件的 PR 把它并进来；人工验收发现的问题也直接加。旧行不改，新点只增。

| 日期 | 端 | 维护点 | 怎么查 | 来源 |
| --- | --- | --- | --- | --- |
| 2027-01-01 | OpenCode | 每轮结束必须入库：插件在 `session.idle` 启动 `ww analytics import-session`，`ww check` 的 `opencode data` 要过；接上之前只有手工 `ww analytics once` 才入库，dashboard 当天计数为 0 | `ww check`；`ww status` 的 Sessions | #336 |
| 2027-01-01 | OpenCode | hook 脚本退出非 0 时输出必须丢弃；包装脚本的清理命令会盖掉退出码，close 回调也不看退出码 | 合成 hook：输出合法 JSON 再 `exit 1` | #344 |
| 2027-01-01 | the-super-lab | `bug` skill 的自愈 hook 检查只按脚本名 grep，会把无关字段里的同名文本误报为“已注册”；要按事件与有效命令行核对 | `skills/bug/SKILL.md` | [the-super-lab#154](https://github.com/cicidi/the-super-lab/issues/154) |
| 2027-01-01 | OpenCode / Cursor | `setup/opencode-cursor.sh` 的 skill 链接刷新把“处理过目标目录”当成功：候选全因存在非托管目录而跳过时仍报告已链接；要按实际新建的链接数区分成功、全跳过、无候选 | 合成目录：目标放同名普通目录再跑刷新 | #351 |
| 2027-01-01 | 四端 | 宿主升级后立即重跑该端验收：测试里写死宿主旧行为的断言会过期（#331 改了 Live 轮询，`test_dashboard_v2` 仍在断言旧行） | `pytest tests/python/test_dashboard_v2.py` | #331、#335 |
| 2027-01-01 | Cursor | 本机只有 Cursor 编辑器（`cursor 3.36.19`），没有 Cursor Agent CLI（`agent`、`cursor-agent` 都不在 PATH）；编辑器版本不能当作 CLI 验收证据 | `command -v agent cursor-agent` | 2027-01-01 安装检查 |
| 2027-01-01 | 四端 | 版本对齐：`ww` 的构建、Claude 插件缓存、`~/.ww/src/walter-worker`（OpenCode 插件与 hooks 的来源）是三处，升级后互相对不上；`ww check` 的 `opencode plugin` 行会点名版本不一致 | `ww check`；`ww --help` 看构建 | 2027-01-01 安装检查 |
| 2027-01-01 | walter-worker | 定时审计 352：fix: distinguish unsupported and malformed uninstall manifests from legacy manifests（细节见 issue） | 见 issue | #352 |
| 2027-01-01 | cicidi/walter-worker | fix: Stop the OpenCode idle socket timer after receiving a complete request | 按关联 issue 复现 | [issue](https://github.com/cicidi/walter-worker/issues/354) |
| 2027-01-01 | cicidi/walter-worker | fix: preserve the uninstall manifest when file removal fails | 按关联 issue 复现 | [issue](https://github.com/cicidi/walter-worker/issues/355) |
| 2027-01-01 | cicidi/walter-worker | fix: discard buffered OpenCode hook output on timeout or cancellation | 按关联 issue 复现 | [issue](https://github.com/cicidi/walter-worker/issues/357) |
| 2027-01-01 | cicidi/walter-worker | fix: switch into the repair worktree before editing and committing | 按关联 issue 复现 | [issue](https://github.com/cicidi/walter-worker/issues/360) |
| 2027-01-01 | cicidi/the-super-lab | fix: recognize protected blocks at the start of UTF-8 BOM files | 按关联 issue 复现 | [issue](https://github.com/cicidi/the-super-lab/issues/155) |
| 2027-01-01 | cicidi/walter-worker | fix: validate Codex plugin table types before dependency checks | 按关联 issue 复现 | [issue](https://github.com/cicidi/walter-worker/issues/361) |
| 2027-01-01 | cicidi/walter-worker | fix: serialize concurrent managed MCP registry updates | 按关联 issue 复现 | [issue](https://github.com/cicidi/walter-worker/issues/362) |
| 2027-01-01 | cicidi/the-super-lab | fix: handle directory targets in Markdown anchor validation | 按关联 issue 复现 | [issue](https://github.com/cicidi/the-super-lab/issues/156) |
| 2027-01-01 | cicidi/the-super-lab | fix: keep spec cleanup dry runs free of filesystem changes | 按关联 issue 复现 | [issue](https://github.com/cicidi/the-super-lab/issues/157) |
| 2027-01-01 | cicidi/walter-worker | fix: preserve sub-agent messages containing the api-request-blob literal | 按关联 issue 复现 | [issue](https://github.com/cicidi/walter-worker/issues/364) |
| 2027-01-01 | cicidi/the-super-lab | fix: validate tracker counts for each question status | 按关联 issue 复现 | [issue](https://github.com/cicidi/the-super-lab/issues/158) |
| 2027-01-01 | cicidi/walter-worker | fix: prevent correction traces from overwriting each other within one second | 按关联 issue 复现 | [issue](https://github.com/cicidi/walter-worker/issues/365) |
| 2027-01-01 | cicidi/walter-worker | fix: serialize per-session notification rate limiting | 按关联 issue 复现 | [issue](https://github.com/cicidi/walter-worker/issues/366) |
| 2027-01-01 | Codex | 对照 Claude 状态栏字段、图标、颜色、进度条及会话信息 | `python tests/compatibility/test_plan.py footer` | [PRD-Q](features/ui/features/claude-status-bar/prd/claude-status-bar-prd.md#codex-status-bar-parity-prd-q) |
| 2027-01-02 | Claude Code / Codex | `on-user-prompt.sh` 的检查做完后不取消 2 秒闹钟。若正好在那时结束，进程被 SIGALRM 杀掉，bash 把整段脚本打到 stderr；退出码仍为 0，数据不丢 | 高负载下重复 `pytest tests/compatibility/test_clients_together.py -k three`，看 hook 的 stderr 有无 `Alarm clock`；修好后删掉测试里的例外 | #335 并发测试 |
| 2027-01-02 | Claude Code / Codex | `on-correction.py` 收到不是对象的合法 JSON 时抛 `AttributeError`，退出码 1；目前没有客户端会发这种数据 | `printf '[1, 2]' \| python3 src/ww/analytics/hooks/on-correction.py`；测试里是 strict xfail，修好会变红 | #335 并发测试 |
| 2027-01-02 | 四端 | 客户端升级后重新录 `tests/fixtures/client-events-v1.json`：并发套件只证明录制时的版本 | `claude --version`、`codex --version`、`opencode --version` 对照文件里的 `recorded` | #335 并发测试 |
| 2027-01-02 | Claude Code / Codex | `common.sh` 的 `_update_live` 等锁时同样不取消 2 秒闹钟。在时限前最后几毫秒拿到锁时，进程仍可能被杀，这个事件不进 Live 记录，计数少一；`tools.jsonl` 里有这一条。隔离探针里拿到锁 43 次，漏 16 次；拿到锁后加 `signal.alarm(0)`，63 次中漏 0 次 | 另一进程持锁，在闹钟响前 0.5 到 15 ms 放开，再看 Live 记录的 `tools` 有没有加一 | #335 隔离探针 |
| 2027-01-02 | Claude Code / Codex / OpenCode | 已计数的 prompt 或工具调用再到一次时，Live 算两次：`common.sh` 的 `record_state` 每个事件加 1，不看 ID。回复入库后接口和数据库里都是 1，但页面（`pages-core.js` 的 `watchLive`）只显示见过的最大值，重新打开才是 1 | `pytest tests/compatibility/test_clients_together.py -k comes_twice`；三端都是 strict xfail，修好会变红 | #335、PR #501 评审 |
| 2027-01-02 | Claude Code / Codex / OpenCode | 回合进行中有一次导入时，Live 把这条 prompt 和工具调用算两次：`live.py` 把数据库的次数和当前回合的记录相加。#336 之后，任一 OpenCode 会话结束一轮就会导入全部有变化的会话，所以两个 OpenCode 会话同时工作就会遇到。回复入库后接口恢复，页面重新打开才恢复 | 回合中途运行 `ww analytics once`，或让另一个 OpenCode 会话结束一轮，再看卡片；`pytest tests/compatibility/test_clients_together.py -k middle_of_a_turn`，三端都是 strict xfail | PR #501 评审时发现 |
| 2027-01-02 | 四端 | 导入失败时看不到退出码：`ww analytics once` 把错误写到标准输出（单个会话为 `fail`，OpenCode 的数据库读不了为 `cannot read`），仍以 0 退出。OpenCode 插件在回合后启动的导入，以及 SessionEnd 时补导入其他会话（`auto_import.py` 的 `catch_up`），失败时什么也不写 | 锁住数据库再运行 `ww analytics once`，看输出和退出码；`pytest tests/compatibility/test_clients_together.py -k "locked or cannot_be_read"` | PR #501 评审 |
