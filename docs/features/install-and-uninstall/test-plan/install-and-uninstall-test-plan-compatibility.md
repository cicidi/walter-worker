---
feature: install-and-uninstall
type: test-plan
state: draft
---

# Walter Worker 四端 CLI 兼容性与性能验收清单

适用 Claude Code、Codex、OpenCode、Cursor Agent CLI。Claude Code 当前实现和各功能 PRD 提供验收基线。四端都要让用户完成同一个任务、看到同口径的结果。宿主限制阻断原生入口时，验收可用的替代路径，并记录客户端版本、限制、入口及证据。Cursor 编辑器版本不代表 Cursor Agent CLI 的测试结果。

## 每个 feature 做完后的排查顺序

1. 固定 Walter Worker 提交、各端及插件版本、操作系统、测试数据、配置、安装方式和权限状态。从 [功能总表](../../walter-worker/prd/walter-worker-prd-feature-list.md) 及 feature PRD 拆出每个操作、展示字段和故障分支。逐条给出预期结果。
2. 先跑 Claude Code 的相同用例，记录字段值和行为。随后在三个客户端分别用全新会话复跑。覆盖首次安装、已有设置、升级、停用、重启以及重新授权。对无登录或版本不足明确记为阻塞。
3. 原始事件、适配器记录、持久化、查询、UI 和交互分层留证。用同一会话和事件 ID 对照。字段名相同也要比较含义、单位、来源、缺失值和刷新时点。
4. 至少覆盖一个工作中、一个等待确认、一个正常完成和一个中断的会话。对照 Web Live Dashboard、Terminal Dashboard、历史统计及原生状态栏。测试范围内的支持操作实际执行一次。
5. 单端结果稳定后，跑四端并发验收和故障注入。每个阶段结束时复跑全清单。已有缺陷先查重，再按独立可修复项建 issue，附最小重现和验收命令。

## 自动化入口

从源码根目录按 [安装要求](../../../compatibility.md) 安装测试依赖。运行 `python tests/compatibility/test_plan.py all`，也可将 `all` 换成下表任一测试组。分组对应 [Python、Bats、浏览器和终端测试](../../../../tests/compatibility/test_plan.py)。[CI](../../../../.github/workflows/ci.yml) 运行各套件和分组检查。增加一行时必须同时注册测试。记录 skips 和缺失的依赖，未运行项保持阻塞。

- `python -m pytest -q tests/compatibility` 运行状态栏对照、记录回放、并发隔离和清单检查。
- `python tests/compatibility/terminals.py` 运行 TST-O。使用临时 HOME、tmux 和本地模拟输入启动 Claude Code 与 Codex，比较彩色和无色终端，保留原始画面。缺少客户端时报告阻塞。
- `WW_TEST_COMPAT_REPEATS=30 python -m pytest -s tests/compatibility/test_concurrency.py` 运行渲染器计时，包含 CLI 启动。真实四端的延迟和资源占用另测。
- [Web](../../../../tests/browser/conftest.py) 和 [终端](../../../../tests/tui/conftest.py) 对照使用带客户端标记的合成数据库。客户端真实采集、登录、审批、外部服务、交互和故障恢复需要独立证据。用例通过只证明对应的断言成立。

### 原生四端证据校验

`python tests/compatibility/native.py private-run.json` 按 [REQUIRED](../../../../tests/compatibility/native.py) 逐端比较规范化的真实观察值和同一份预期。缺版本、提交不一致、缺用例或缺来源均报告 BLOCKED，值不符报告 FAIL，两者都返回非零。该命令只校验记录，不登录或代发模型请求。CI 用合成输入验证校验器，真实记录留在本地。下面为格式片段，缺少其余用例时应阻塞。

```json
{"revision":"fixture","expected":{"hooks.prompt":["p1"]},"observations":{"codex":{"version":"fixture","revision":"fixture","hooks.prompt":{"source":"redacted.jsonl#1","value":["p1"]}}}}
```

事件用有序 ID 列表，字段组用包含单位和来源的对象，未知值用 null。把各端特有的会话标识映射到同一测试角色，保留先后顺序和数量。保留脱敏证据以检查来源。CI 只覆盖已实现的自动化场景。

## 功能清单

| 测试组 | 功能 | 每端必验 |
| --- | --- | --- |
| `install` | 安装、升级、健康检查 | 从空配置安装，重新安装可复现，用户已有配置和数据不被覆盖。区分插件发现、hook 注册、启用、信任、执行和入库。覆盖更新导致审批失效、工具缺失、坏配置及卸载。 |
| `context` | 项目、Feature 与规则 | 验证 `AGENTS.md`、`AGENTS.local.md`、旧 `CLAUDE.local.md` 的加载和优先级。用不同标记覆盖同项目两个 worktree、切换 feature、关闭再开、handoff、规则刷新。Live 与历史必须归到正确 feature。 |
| `hooks` | Hooks | 对每个客户端按其协议核对 session start、prompt、tool pre/post、permission、stop、interrupt、session end。覆盖允许、拒绝、授权过期、重复事件、乱序、失败、中断及恢复。门禁保持宿主的审批语义。 |
| `footer` | 状态栏 | 逐字段对照下表。核对原生状态栏、共用 tmux bar 或等价状态面板的入口和刷新。窄终端、宽字符、无色终端、旧值、无网络和 Git 慢响应都要覆盖。 |
| `analytics` | 采集与统计 | 每个测试工具调用核对 ID、归属会话、结果、耗时、错误和重试。逐项对账 prompt、reply、tools、skill、文件变更、tokens、缓存、时长、成本。覆盖跨日、归属筛选和先导入后重复导入。 |
| `web` | Live Dashboard | 对照运行、等待、空闲、完成、结束的状态，核对项目、feature、会话、面板及最近一条请求和回复。空数据、断线、慢首包、重连和离开页面后的轮询停止都需要实测。 |
| `terminal` | Terminal Dashboard | 与 Web 用同一事件和统计快照，逐字段对账，同一支持的回复或授权动作分别执行。会话切换、窗口缩放和窄宽度下仍能定位字段与输入目标。 |
| `history` | 历史、Memory、lead、team 和 review | 搜索、恢复、摘要、记忆、handoff、任务分配和审阅都按对应宿主实际能力运行。缺职位、权限或服务时，说明用户能做什么。 |
| `skills` | Super Lab skills 和 MCP | 有版本、能发现、能启动、能找到依赖、能完成目标，分别验收。公共、导入及选择开启的个人 skills 分开。重试与离线模式不得引发额外的外部写入。 |
| `concurrency` | 并发与性能 | 按下文核对单路与四路延迟、隔离、重试和数据库一致性。 |

### 状态栏字段清单

以 [Claude 状态栏 PRD](../../ui/features/claude-status-bar/prd/claude-status-bar-prd.md) 为逐字段基线。

| 字段组 | 逐项对照 |
| --- | --- |
| 项目与会话 | 项目路径、当前目录、feature、tmux 会话、用户名、机器名、开始时间、会话名、会话 ID、Walter Worker 版本。客户端版本单独核对。 |
| 模型与用量 | 模型、推理强度、上下文容量与占用、成本、prompt 次数、活跃时间、每次 prompt 的平均模型耗时。比较同口径分母，区分估算、缺失值和真实零。 |
| Git 与 PR | 分支、上游同步或未推送、该会话改动的行、未提交行数、已变更文件数、最近提交时间、PR 编号和状态、checks、缓存状态以及数据时间。已提交分支差异与未提交工作区变化要分别算。 |
| 模式与角色 | Walter Worker PR mode、会话的 Agent Lead 标记。宿主的工具审批模式单独核对。 |

### Codex status bar parity

[PRD-Q](../../ui/features/claude-status-bar/prd/claude-status-bar-prd.md#codex-status-bar-parity-prd-q) 的验收用例从 UI 测试计划迁入。以下为验收要求，运行证据随 PR 记录。

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| **TST-N** | PRD-Q | Compare field order, presence, labels, icons, units, values, bold weight and colors for identical fixtures in Claude output and the Codex UI tree. Cover lead, tmux, nested folders, clean and dirty repositories, missing Git, stale checks, cost and context color transitions. | Automated comparison required in CI. Add a regression case for each omission. | see PR evidence |
| **TST-O** | PRD-Q | Restart both real clients with the same WW revision. Capture the default footer at 80, 120, 153 and 200 columns in color and with NO_COLOR. Include a long multilingual session name. Check every visible field, wrapping and clipping. Open the full view for overflow. | Terminal captures with versions and dimensions | see PR evidence |
| **TST-P** | PRD-Q | Start, resume and switch threads. Check identity, time, prompts, API calls, edits and cost against events. Include duplicate responses, mixed models, cache hits, long requests, host USD, zero, missing rates and unknown usage. | Fixture replay and live session comparison | see PR evidence |

每个字段和场景记录来源、预期、实测值和样式、默认可见性、完整入口、证据和结论。结论分为已验证一致、已证实宿主限制、缺失和未验证。默认底栏差异单列，完整视图不能替代底栏验收。只有全部一致才能宣称完全兼容。

## 性能与四端同时运行

### 环境与工作负载

- 对每个支持的平台在同一机器、同一提交、等量数据、相同终端配置下，用固定合成输入分别跑单端和四端一起跑。先留冷启动样本，再用固定预热和不少于 30 次重复作为初始采样口径，记录 p50、p95、最大值、失败率、CPU、RSS 和 SQLite 锁等待及重试。
- 并发矩阵包括同 checkout 的四个独立会话、同 repo 不同 worktree、不同 repo，以及一端慢或崩溃。交错发送 prompt、只读工具、可重试事件、等待审批、中断和结束。每个客户端都有唯一的会话、工作区和 feature 标记，能数出完整事件及每个事件预期归属。
- 同时打开 Web Live 和 Terminal Dashboard，模拟一个慢 Git/GitHub 查询、一个坏事件、重放和 SQLite 写锁。保持采集和界面的响应，验证恢复后状态和累计值收敛。记下宿主及配置差异后才比较性能。
- 把模型、网络和宿主启动时间从 Walter Worker 自己的 hook、导入、查询和渲染时间分开记录。针对共用路径建立单端及四端基线，也保留各端的实测结果。

### 放行条件

- 无丢事件、重复计数、串项目或会话、错发回复、绕过门禁，且可恢复的失败重试后数据一致。只要有一项出现就是失败，无论均值多快。
- 状态栏先按 PRD 的半秒响应目标验收，并验证慢 GitHub 不阻塞绘制。现有 Web Live 与 Terminal Live 轮询周期为 3 秒，单独记录事件落地、查询完成和界面出现的时点。无故障时应由下一次正常轮询显示，不能把不断累积的滞后当作正常。
- 其余阶段先建立可重复实测基线再由维护者确认预算。同一台机器上相隔几分钟的两次测量，p95 可以差到近一倍（下表 Codex 的 PreToolUse 为 98 和 191 ms），所以不用固定的上涨百分比作为复核触发线。基线未建成、试验环境不同或原因未知时，保留阻塞或待复核状态。
- 证据行包括客户端与版本、PRD 条款、字段及单位、命令、源事件和会话 ID、期望和实际、环境、时延、脱敏终端输出或截图、结果与 issue。结果使用通过、失败、阻塞或按批准限制不适用。四端同时运行的结果单列。

## 并发与性能结果（2027-01-02）

耗时测于提交 `c0b6711c`，各端结果测于 `2320d971`。Linux 6.11.0，24 个处理器，Python 3.12.7。客户端版本为 Claude Code 2.1.349、Codex 0.180.0、OpenCode 1.19.5。本机没有 Cursor Agent CLI。

并发套件不启动客户端，也不调用模型。它把这三个版本真实发出的 hook 数据、transcript 和画面（[client-events-v1.json](../../../../tests/fixtures/client-events-v1.json)）按固定剧本重放，经过真实的 hook 脚本、OpenCode 插件、导入器和 Live 接口。中断是在 `sleep 31` 运行时按 Esc 录的，与拒绝审批分开。Edit、apply_patch 和 edit 三种改文件的调用没有录到，照 hook 的测试写成。重开会话的 `source: resume` 也是手写的。三个真实客户端只逐个跑过，没有同时跑过。

```sh
WW_TEST_CLIENTS=required python -m pytest -q tests/compatibility/test_clients_together.py   # 缺 tmux、bun 等程序时失败，不带这个变量则跳过
python tests/compatibility/measure.py --json results.json                                  # 约 4 分钟，只打印数字，不判通过
```

套件在 CI 的 `compatibility` 作业里运行，那里装了 tmux 和 bun，缺一个就失败。`test` 作业没有 bun，在那里跳过。Linux 上 `TMPDIR` 最长 49 字节，更长时 OpenCode 的 socket 路径超过系统上限，套件会立即报错。macOS 默认的 `TMPDIR` 已经太长，套件在那里固定用 `/tmp`，尚未在 macOS 上跑过。

### 各端结果

每格对应 `test_clients_together.py` 的断言。单端指同一端的两个会话，同时跑指三端各两个会话。

| 验收项 | Claude Code | Codex | OpenCode | Cursor Agent CLI |
| --- | --- | --- | --- | --- |
| 单端：不丢、不重复、归属正确（会话、项目、改文件时的 feature 和 checkout） | 通过 | 通过，启动时的 feature 也入库 | 通过 | 阻塞，#341 |
| 三端同时跑，同一 checkout | 通过 | 通过 | 通过 | 阻塞，#341 |
| 三端同时跑，同仓库不同 worktree | 通过 | 通过 | 通过 | 阻塞，#341 |
| 三端同时跑，不同项目 | 通过 | 通过 | 通过 | 阻塞，#341 |
| 重放的 prompt、工具调用和回复在数据库里只算一次 | 通过 | 通过 | 通过 | 阻塞，#341 |
| 重放的 prompt 和工具调用在 Live 上只算一次 | **失败**，回复之前各算 2 次，回复之后恢复为 1 | **失败**，同左 | 通过 | 阻塞，#341 |
| 从 Live 批准和拒绝，只到达被问的会话 | 通过 | 通过 | 通过 | 阻塞，#341 |
| PR mode 和改文件的门禁不被绕过 | 通过 | 通过 | 通过 | 阻塞，#341 |
| 中断正在运行的命令后继续，记录完整 | 通过。客户端中断时不发 hook，下次导入时补齐 | 通过。命令留在后台运行，客户端自己会提示 | 通过 | 阻塞，#341 |
| 拒绝审批后继续，记录完整 | 通过，同上 | 通过 | 通过 | 阻塞，#341 |
| 一端卡住，其他会话照常，之后恢复 | 通过 | 通过 | 通过 | 阻塞，#341 |
| 一端在工具调用中途被 SIGKILL，其他会话照常，Live 显示它已结束，重开后继续且不重复 | 通过 | 通过 | 通过，中断的那次调用没有录到数据库里的样子，所以不检查 | 阻塞，#341 |
| 坏事件不影响其他会话，坏行之后继续导入 | 通过 | 通过 | 通过，只测了形状不对的事件：插件收到的是对象，不是文本 | 阻塞，#341 |
| 数据库被锁，hook 不失败，解锁后补齐 | 通过 | 通过 | 通过 | 阻塞，#341 |
| 每次回复后立刻入库 | 通过 | 通过 | 不支持，#336 未合并。现由 `ww analytics once` 每 30 分钟导入 | 阻塞，#341 |
| 状态栏半秒内画完，单端 | 通过，p95 303 和 275 ms | 未测 | 未测 | 阻塞，#341 |
| 状态栏半秒内画完，三端同时跑 | **未定**，p95 634、527 和 463 ms | 未测 | 未测 | 阻塞，#341 |

状态栏一项测的是 Claude Code 调用的 `ww statusline draw`，当时六个会话不停顿地工作，机器上还有别的任务。三个数字依次是下文的两次测量和评审时另一次测量（负载 30 到 33，原始结果未保存在仓库）。两次超过半秒，一次没有，所以不下结论，要在空闲的机器上再测。

Live 上重放算两次的原因：`hooks/common.sh` 的 `record_state` 每收到一个事件就加 1，不看事件 ID。测试里这一项是严格的预期失败，修好后测试会变红，提醒去掉标记。

四端同时运行的总结论是**阻塞**：缺 Cursor Agent CLI（#341），也没有让真实客户端同时运行的证据。同时打开 Terminal Dashboard、慢 GitHub 查询、macOS 也没有测。

### 耗时

表中是预热后的 p50 / p95 / 最大值，单位毫秒，每格两次测量（01:45 和 01:48）。1 分钟负载第一次为 17.5 到 27.7，第二次为 23.2 到 31.0，同机还有其他任务在跑。单端每格 30 个样本，三端同时跑时每格 30 或 60 个，显示延迟的样本数另注。

| 阶段 | Claude Code | Codex | OpenCode | 三端同时跑 |
| --- | --- | --- | --- | --- |
| hook PreToolUse | 51/112/124，54/111/112 | 55/98/148，89/191/206 | 19/39/43，18/20/20 | 111/195/229，117/222/286 |
| hook PostToolUse | 52/90/103，57/110/126 | 52/116/133，91/169/176 | 小于 1 | 109/203/259，105/224/316 |
| hook UserPromptSubmit | 213/329/400，241/463/501 | 323/513/612，459/601/720 | 0/0/2，0/0/0 | 526/925/1091，531/977/1367 |
| hook Stop | 464/683/706，524/821/898 | 481/737/742，711/1007/1020 | 插件不让客户端等 | 772/1353/1473，799/1416/1757 |
| Stop 到入库 | 422/616/633，468/718/773 | 432/649/656，633/856/895 | 不支持，见上 | 677/1094/1315，639/1187/1525 |
| prompt 到 Live 接口 | 126/245/252，133/239/278 | 255/436/501，433/588/609 | 470/665/686，307/398/401 | 835/1791/2030，822/2062/2171 |
| 查询 `/api/v2/sessions/live` | 8/18/27，6/17/49 | 89/179/192，158/295/317 | 100/187/191，115/188/200 | 352/552/766，357/668/695 |
| 查询 `/api/v2/sessions` | 4/13/21，4/6/9 | 4/9/9，5/21/21 | 4/10/11，5/9/10 | 8/24/24，8/26/28 |
| `ww statusline draw` | 240/303/336，203/275/295 | 190/351/360，304/475/898 | 233/370/383，251/349/378 | 377/634/653，323/527/547 |

- 三端同时跑一列的前四行只算 Claude Code 和 Codex。OpenCode 的 `tool.execute.before` 那时为 51/134/166 和 55/91/115。
- 状态栏一行各列是同一条命令在不同负载下的耗时，不代表 Codex 或 OpenCode 自己的状态栏。
- prompt 到 Live 的样本数：Claude Code 和 Codex 各 30，OpenCode 22 和 20，三端同时跑 80 和 83。其余 prompt 在接口下一次被问到前已被后一条取代，没有计入。页面每 3 秒问一次，界面延迟最多再加 3 秒。
- 真实的 `claude agents --json` 另测：空列表、30 次、负载约 38，p50 78 ms，p95 115 ms，最大 217 ms。上表里这条命令是替身，不含这段时间。

冷启动每端 5 个全新的环境，没有数据库和编译缓存，操作系统的文件缓存无法清空。下表仍是两次测量。

| 阶段 | Claude Code | Codex | OpenCode | 三端同时跑 |
| --- | --- | --- | --- | --- |
| hook SessionStart | 795/997/997，845/1360/1360 | 870/1059/1059，1170/1727/1727 | 未单独测 | 1161/1586/1586，1156/2063/2063 |
| hook SessionEnd | 45/59/59，49/58/58 | 55/90/90，64/102/102 | 未单独测 | 79/119/119，67/130/130 |
| hook Stop | 437/487/487，446/732/732 | 455/561/561，648/751/751 | 插件不让客户端等 | 599/864/864，692/905/905 |
| 第一次查询 `/api/v2/sessions` | 54/72/72，60/81/81 | 55/71/71，98/146/146 | 53/66/66，75/82/82 | 61/85/85，80/95/95 |

错误和资源，两次测量合计：数据库锁错误 0，其他 `ww` 错误 0，丢失的回复 0。dashboard 常驻内存最多 93.4 MB，单个 hook 进程最多 45.2 MB。三端同时跑 90 轮用时 24.8 和 25.7 秒，hook 共用 CPU 80.8 和 82.9 秒。等锁的时长没有单独记录。

### 性能预算（建议，待维护者批准）

> 这些数字是建议，维护者批准前不作为放行条件。

算法：取上面两次测量中较大的 p95，乘以 1.5，向上取整到 50 ms。单端取最慢的一端。余量 1.5 倍是判断，不是测出来的。

| 阶段 | 单端 p95 | 三端同时跑 p95 |
| --- | --- | --- |
| hook PreToolUse、PostToolUse | 300 ms | 350 ms |
| OpenCode `tool.execute.before` | 100 ms | 250 ms |
| hook UserPromptSubmit | 950 ms | 1500 ms |
| hook Stop | 1550 ms | 2150 ms |
| hook SessionStart，冷启动 | 2600 ms | 3100 ms |
| hook SessionEnd，冷启动 | 200 ms | 200 ms |
| Stop 到入库 | 1300 ms | 1800 ms |
| prompt 到 Live 接口 | 1000 ms | 3100 ms |
| 查询 `/api/v2/sessions/live` | 450 ms | 1050 ms |
| 查询 `/api/v2/sessions` | 50 ms | 50 ms |
| `ww statusline draw` | 500 ms，PRD 已定 | 500 ms，PRD 已定，是否达到未定 |
| 数据库锁错误、丢失或重复的事件 | 0 | 0 |

维护者需要决定两件事：是否接受这些数字，以及状态栏的半秒目标是否也适用于多端同时工作的情况。

## 本轮审计发现

| 问题 | 当前证据 |
| --- | --- |
| Codex 状态栏信息缺口 | 本机 Codex 0.180.0 的原生列项有目录、模型、推理强度、上下文、分支、PR 编号和会话标识。Walter Worker 的 Codex setup 只配置终端标题，未给 feature、PR mode、lead、完整 Git/PR 状态等字段提供完整等价入口。原生审批模式不等于 Walter Worker PR mode。 |
| Codex 工具耗时掉字段 | 原生测试 transcript 的 `CommandExecution.duration` 约为 360 ms。导入器按完成记录的 `item.id` 存耗时，却用 `custom_tool_call.call_id` 保存工具行。观察到两者不同，单独导入同一 transcript 时，工具行存在且耗时为空。 |
| Codex 历史 feature 归属缺失 | 带已激活 feature 标记的合成会话能采集，但会话数据库行的 `feature` 为空。导入器写入会话时没有该列，需验证切换 feature 和重导入的历史归属语义。 |
| OpenCode Live | 现有 PRD 和 issue #273 明确还未完整覆盖 Live 路径。OpenCode 的历史导入结果不能代替 Live 验收。 |
| Cursor Agent CLI | 安装脚本链接 `~/.cursor/skills`，分析插件注册逻辑面向 OpenCode。本机只找到 Cursor 编辑器二进制，未找到 Agent CLI 的 `agent` 或 `cursor-agent`。因此 Cursor CLI 的功能与并发实测目前阻塞。 |

[前一轮三端基线](../../walter-worker/test-plan/walter-worker-three-client-verification.md) 保留安装、浏览器、终端与 hook 的原始回归记录。四端放行跟踪见 [#335](https://github.com/cicidi/walter-worker/issues/335)。独立修理项为 [状态栏 #338](https://github.com/cicidi/walter-worker/issues/338)、[工具耗时 #339](https://github.com/cicidi/walter-worker/issues/339)、[feature 归属 #340](https://github.com/cicidi/walter-worker/issues/340)、[Cursor CLI #341](https://github.com/cicidi/walter-worker/issues/341)。

2027-01-02 复测：#338、#339、#340、#273 已关闭。并发套件里 Codex 会话的 `feature` 已入库，OpenCode 会话在 Live 上能显示、批准和拒绝。上表保留当时的记录。

共用状态栏渲染器的初步单机测试每组 24 次调用。单路 p95 为 127.4 ms，四路进程同时调用时 p95 为 139.5 ms。输入是无远端的合成 Git 仓库，测量含启动子进程的时间，未经过四端的原生终端、hook 采集和仪表板链路。原始结果见本地 `statusline-benchmark.log`。
