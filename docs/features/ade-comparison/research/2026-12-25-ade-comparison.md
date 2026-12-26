# 调研：walter-worker 与主流 ADE 的差距（Top 10 对比）

日期：2026-12-25。Feature：`ade-comparison`。只读调研，未改任何代码。分支 `docs/ade-comparison`，基于 `origin/master` a1f5e4c。本 feature 目前只有这一份调研，没有 PRD、设计或其他 spec 文件（用户决定，2026-12-25）。

**读法。** 每个事实后面的方括号是来源编号，对应文末"来源"一节。标"推断"的是本文作者的判断，不是来源里的原话。查不到的写 UNKNOWN。厂商自己的说法标"厂商称"。

## 1. 结论

1. **walter-worker 和 ADE 不在同一层。** 十个 ADE 都是包在 agent **外面**的工作台：开 worktree、起 agent、看 diff、提 PR、合并。walter-worker 是装在 agent **里面**的一层：hooks、skills、记忆、SDD 门禁、会话分析。两者重叠的只有四块：实时会话面板、用量统计、记忆、spec。
2. **walter-worker 最缺的是"任务到合并"这一段的界面。** 没有 diff 查看、没有 PR/CI 状态、不能从界面新建工作区或启动 agent、没有手机端。十个 ADE 都有 diff 查看（其中八个能把行内评论回给 agent），八个能在应用内提 PR 或合并（表 4.2）。
3. **walter-worker 独有的是"学习闭环 + 对闭环本身的度量"。** 十个 ADE 没有一个展示"记忆有没有被用上"。但 walter-worker 自己的数字说明这个闭环还没转起来：485 个会话里只有 45 个查过记忆，技能复用率 0.61%，记忆抓取失败率 27%（§3.3）。
4. **建议不要自己造桌面 ADE。** Orca 是 MIT、213,412 星、25 人团队、几乎每天发版 [O1][O2]；它明确把 `CLAUDE.md` 和 hooks 留给 agent 自己管 [O6]。所以 walter-worker 的插件原样就能在 Orca 里跑（推断，未实测）。先实测这条路，比自己补 diff/PR/手机端便宜。
5. **这个市场一年内大洗牌。** Cursor 被 SpaceX 收购并改名 Grok Build，Conductor 并入 Meta，Windsurf 改名 Devin Desktop，Superset 改名 Paradev，Emdash 开源版进入只修不加状态，Intent 从 Augment 分出去（§2.2）。walter-worker 的"数据全在本地、spec 是仓库里的 markdown"在这种环境里是实在的优势（推断）。

## 2. 怎么选的 Top 10

### 2.1 方法

没有权威榜单。读了 8 份 2026 年的榜单，其中 4 份是厂商自己写的并把自家排第一（GitKraken 排 Kepler、Paradev 排 Paradev、Augment 排 Intent、Adea 排 Adea）[L1][L2][L3][L5]。所以不采信任何一家的名次，只数**跨榜出现次数**。

| 产品 | 出现的榜单 | 次数 |
|---|---|---|
| Orca | Adea、GitKraken、Paradev×2、Slashdot、OpenAlternative | 6 |
| Paradev（原 Superset） | Adea、GitKraken、Paradev×2、Slashdot、OpenAlternative | 6 |
| Conductor | Adea、GitKraken、Paradev×2、Slashdot | 5 |
| Emdash | Adea、GitKraken、Paradev、Slashdot、OpenAlternative | 5 |
| Cursor（现 Grok Build） | Paradev×2、Augment、DataCamp | 4 |
| Google Antigravity | Augment、InfoWorld、Slashdot、DataCamp | 4 |
| Devin Desktop（原 Windsurf） | Paradev×2、DataCamp | 3 |
| Kiro | InfoWorld、DataCamp、Adea（Kiro Crew） | 3 |
| Intent | Adea、Paradev、Augment | 3 |
| Warp | Augment、Warp 自己的定义文 | 2 |

来源：[L1]–[L8]。第 10 名在 Warp、JetBrains Air、Zed、Nimbalyst、Kepler 之间并列；选 Warp 是因为"ADE"这个词是它推广开的 [L7]（这一选择是推断）。

**没进榜但值得知道的：** Kepler（GitKraken，跨仓库任务）[L2]、Nimbalyst（看板 + agent 自己维护的 wiki）[L1][L2]、JetBrains Air [L6]、Zed（ACP 协议的共同制定者）[L3]、T3 Code（112,286 星）[G1]、Zenflow（SDD 工作流 + 看板）[L6]。

### 2.2 十个产品的现状

| 产品 | 类型 | 归属与状态 | 许可 | 星数 | 来源 |
|---|---|---|---|---|---|
| Orca | agent 工作台 | Stably AI，YC W22，25 人 | MIT，免费 | 213,412 | [O1][O2][G1] |
| Paradev | agent 工作台 | 2026-10-26 由 Superset 改名，同时宣布融资 1150 万美元 | MIT（2026-11-04 起；此前是 Elastic 2.0） | 17,711 | [P1][P2][G1] |
| Conductor | agent 工作台 | 2026-11-04 宣布并入 Meta；先说 11-20 关停，11-13 改口"不关了" | 闭源 | 无仓库 | [C1][C2][C3] |
| Emdash | agent 工作台 | 开源版 2026-11-05 改名 Emdash Classic，只修不加；新开发转去托管版 2.0（仅候补名单） | Apache-2.0 | 6,406 | [E1][E2][G1] |
| Cursor → Grok Build | agentic IDE | SpaceX 600 亿美元收购，2026-08-14 生效；2026-11-30 改名 | UNKNOWN（推断：闭源） | 无 | [U1][U2][U3] |
| Google Antigravity | agentic IDE → 独立 agent 应用 | 2.0 于 2026-05-19 发布：桌面应用里没有代码编辑器，IDE 是另一个应用 | 应用和 CLI 闭源，SDK Apache-2.0 | CLI 仓库 3,904 | [A1][A2][G2] |
| Devin Desktop | agentic IDE | Cognition；2026-06-02 由 Windsurf 改名；Cascade 已于 2026-09-08 移除 | UNKNOWN（推断：闭源） | 无 | [D1][D2] |
| Kiro | spec 驱动 IDE + CLI | AWS；2025-11-17 GA；另有开源的 Kiro Crew（2026-08-04） | IDE 闭源；Crew Apache-2.0 | Crew 5,541 | [K1][K2][G2] |
| Intent | spec 驱动工作台 | 2026-02-10 由 Augment 推出，现为独立开源项目 | Apache-2.0，免费 | 524 | [I1][I2][G2] |
| Warp | 终端起家的 ADE | 客户端 2026-04-28 开源；2026-08-18 推出 Factories | 客户端 AGPL-3.0 | 66,442 | [W1][W2][G1] |

星数于 2026-12-26 UTC 从 GitHub API 直接读取 [G1][G2]。

## 3. walter-worker 现状（本次盘点）

### 3.1 形态

- **是什么：** Claude Code 插件 + `coworker` 命令行（Python、FastAPI、Click），版本 0.1.0，MIT。来源：`pyproject.toml:6-8`、`README.md`。
- **自我定位有三个版本：** README 写 "Claude Code context and memory manager"；`pyproject.toml:8` 写 "Unified AI dev environment manager for Claude Code, Gemini CLI, and OpenCode"；swarm PRD 写 "The product is an agentic development environment"。来源：`README.md:5`、`pyproject.toml:8`、分支 `feat/walter-worker-swarm` 的 `docs/features/walter-worker-swarm/prd/walter-worker-swarm-prd.md`。
- **名字有四个：** 仓库 walter-worker、命令 `coworker`、dashboard 标题 "Coworker"、tmux 标签 `ai-coworker`。来源：dashboard 截图（2026-12-26 01:26 UTC，本机 loopback 实例）。
- **北极星：** "an agent that gets better at your work without you tending it"，用"某类任务还需要多少人工干预"来衡量。来源：`coworker-blueprint.md:36,74`。
- **GitHub 星数：** 0 [G1]。

### 3.2 功能清单

| 块 | 有什么 | 来源 |
|---|---|---|
| Hooks | SessionStart、UserPromptSubmit、PreToolUse、PostToolUse、Stop、SessionEnd、Notification 七类 | `hooks/hooks.json` |
| 上下文 | 三层 CLAUDE.md、项目目录、feature 上下文注入 `CLAUDE.local.md` | `coworker-blueprint.md` §2、§5 |
| 记忆 | mem0 向量记忆、衰减、curator、wrong-history、按 feature 注入、图谱查询的 MCP server | `src/coworker/memory/`、`src/coworker/memory/mcp_server.py` |
| 自进化 | 会话 → 记忆 → 技能草稿 → 人工批准 → 注入 | `coworker-blueprint.md:53-57` |
| SDD 门禁 | 目录内的项目，checkout 没有 feature 就拒绝编辑 | `src/coworker/analytics/hooks/feature_gate.py:1-13` |
| Spec 进度 | 按 PRD/design/impl-plan/test-plan/decision-history 读编号和状态，算进度 | `src/coworker/dashboard/spec_progress.py:1-21` |
| Tracker 和交接 | GitHub issue 或本地目录；会话结束自动写 handoff | `src/coworker/handoff.py:1-13` |
| Worktree | 每个 feature 一个 worktree 一个分支 | `src/coworker/features/worktree.py:1-18` |
| 自动循环 | `coworker run` 起 Claude 会话做验证循环 | `src/coworker/autoworker/engine.py:1-9` |
| 桌面通知 | 会话等人时发 notify-send 或 osascript 通知，标题带目录名 | `src/coworker/analytics/hooks/on-notification.sh:1-9,47-48` |
| 多 agent 适配 | claude、gemini、opencode 三个 adapter；OpenCode 和 Cursor 有安装脚本 | `src/coworker/adapters/`、`README.md` |
| Swarm（草稿） | tech lead 会话 + worktree 小队，基于 Claude Code agent teams | swarm PRD（状态 draft，2026-12-25） |

### 3.3 Dashboard（实测）

在本机 loopback 起了一份 dashboard（端口 8097，用完已停），用 Playwright 看了 Live、Overview、Memory 三页。

- **12 个页面，分三组。** Session：Live、Session history。Analysis：Memory、Tools and skills、Files、Projects、Rules、Flags、Data health。Insight：Insights、Evolution。另有 Overview。来源：`src/coworker/dashboard/static/app/main.js:11-22`。
- **Live 页就是一个"谁在等我"的面板。** 卡片按项目或按状态分组。状态有 working、idle、waiting、ready for a PR。卡片上直接显示会话问的那句话，下面有输入框能回一句。每张卡有模型、effort、上下文占用、费用、轮数、工具调用数。来源：截图；`src/coworker/dashboard/live.py:1-18`。
- **回话靠 tmux。** 答案是往那个 tmux pane 里按键送进去的。来源：`src/coworker/dashboard/answers.py:1-13`。
- **恢复会话只给命令，不执行。** 来源：`src/coworker/dashboard/resume.py:8-9`。
- **没有 diff、PR、CI 视图。** 在 `src/coworker/dashboard/*.py` 里搜 `pull request`、`gh pr`、`git diff` 都是 0 命中（2026-12-25 执行）。

**闭环自己的数字**（来源：本机 `/api/v2/memory-roi`、`/api/evolution/overview`、`/api/v2/pulse`，2026-12-26 01:27 UTC 读取）：

| 指标 | 数值 |
|---|---|
| 已记录会话 | 485 |
| 产出过 lesson 的会话 | 86 |
| 查过记忆的会话 | 45（146 次查询） |
| 存下的 lesson | 2,820（active 2,381，stale 439） |
| 从未被用过的 lesson | 622 |
| 记忆抓取尝试 / 失败 | 493 / 133（27%） |
| 自动训练的技能 / 待审 | 13 / 19 |
| 技能复用率 | 0.61% |
| 累计费用 | $1,243.07 |

## 4. 对比

### 4.1 界面

十个 ADE 的主窗口几乎是同一个三栏布局（HN 上有人直接说各家 agent 界面 "almost zero difference" [A5]）：

| 区域 | ADE 的通行做法 | 例子 | walter-worker |
|---|---|---|---|
| 左栏 | 项目 → 工作区/会话列表，每行带状态图标 | Orca：转圈=在跑，琥珀问号=等你，绿点=完成 [O3] | Live 页卡片，按项目或状态分组 |
| 中间 | 单个 agent 的对话或终端，可切换 | Paradev 的 CLI/Chat 切换 [P3]；Emdash 每个 agent 一个 tab [E3] | 无。只显示最后一句话和一个回复框 |
| 右栏 | diff、PR、CI 检查、文件树、内嵌浏览器 | Conductor：All files / Changes / Checks / Review 四个 tab + Merge 按钮 [C4] | 无 |
| "等我处理"队列 | 专门的视图或筛选 | Paradev "Needs me" tab [P4]；Intent "Needs you / Running / Done & idle" [I3]；Devin Desktop 看板 [D3]；Warp "Waiting on you" [W3] | 有：Live 页"By state"，而且直接显示问题原文 |
| 看板 | 按状态拖卡片 | Devin Desktop 默认首页就是看板 [D3]；Paradev 六列 [P4]；Conductor 侧栏可拖到 Backlog/In progress/In review/Done [C5] | 无任务看板 |
| 手机端 | 原生 app，推送"需要你" | Orca、Paradev、Conductor（iOS）、Intent、Antigravity、Kiro、Grok Build（iOS）[O1][P1][C6][I2][A3][K3][U4] | 无。dashboard 是网页，但没有推送 |
| 用量页 | 按模型/工作区的费用图 | Paradev Usage 页 [P5]；Conductor 用量页 [C7] | 有，而且深得多（见 4.2） |

**walter-worker 界面上的差别：**

- **形态不同。** 它是浏览器里的只读分析面板加一个 Live 页；ADE 是桌面应用，整个工作都在里面做。
- **Live 页有一处比 ADE 细。** ADE 一般只有"在跑/等你/完成"三态。walter-worker 多了"ready for a PR"，还把问题原文和推荐答案抽出来放在卡片上。来源：截图；`src/coworker/dashboard/answers.py:27-29`。
- **Live 页有一处比 ADE 弱。** 它依赖 tmux，也不能新开会话。ADE 里点一下就能从 issue 建工作区并启动 agent [C8][P6]。

### 4.2 功能

✓ = 有；△ = 部分或试验性；✗ = 文档里没找到或明确没有；? = UNKNOWN。

| 能力 | Orca | Paradev | Conductor | Emdash Classic | Grok Build | Antigravity | Devin Desktop | Kiro | Intent | Warp | **walter-worker** |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 支持的 agent | 36+ 种 CLI | 21+ 种 CLI | 6 种 | 35 种 | 自家 + ACP | 只有自家 | 自家 + ACP | 只有自家 | 自带 agent 混用 | 自家 + 多种 CLI | Claude Code 为主，OpenCode 部分 |
| worktree 隔离 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ? | ✓ | △ 手动 | ✓ 按 feature |
| 云端或远程执行 | ✓ SSH/自带云 | ✓ | ✓ | ✓ SSH | ✓ | ✓ | ✓ | ✓ | △ 预览 | ✓ | ✗ |
| 从 issue 起任务 | ✓ | ✓ | ✓ | ✓ 12 种 | ✓ | ? | ✓ | △ GitHub | ✓ | ✓ | △ tracker 在，但不从界面起 |
| diff 查看 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✗ |
| 行内评论回给 agent | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ? | ? | ✓ | ✓ | ✗ |
| 应用内提 PR / 合并 | ✓ | ✓ | ✓ | ✓ | ✓ | ? | ✓ | ✓ 自主模式 | ✓ | ? | ✗ |
| 定时或事件触发 | ✓ | ✓ 付费 | ✓ 仅云端 | ✓ | ✓ | ✓ | ✓ | ✓ hooks | △ | ✓ | △ `coworker run`、service |
| 手机端 | ✓ | ✓ | ✓ iOS | ✗ | ✓ iOS | ✓ | ? | ✓ | ✓ | △ 网页 | ✗ |
| 跨会话记忆 | △ 只给 bot | ? | △ `.context` 目录 | ? | △ 仅终端版 | ✗ "Agents don't remember" | △ 只有 rules | △ 默认关 | ✗ | △ 企业预览 | ✓ |
| 记忆是否有效的度量 | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ |
| spec 是一等公民 | ✗ | ✗ | ✗ | ✗ | ✗ 只有 plan | ✗ 只有 plan | ✗ 只有 plan | ✓ | ✓ | △ 工厂里有 spec 门 | ✓ |
| spec ↔ 任务 ↔ 代码追溯 | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ | △ | ✗ | △ 有编号，无视图 |
| 用量 / 费用 | ✓ 估算 | ✓ | ✓ | △ 只看额度 | ✓ | △ 命令 | ✓ | ✓ 企业 | ✓ token | ✓ | ✓ |
| 工具失败率、热点文件、技能使用 | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | △ 工厂指标 | ✓ |
| 从纠正中自动学技能 | ✗ | ✗ | ✗ | ✗ | ✗ | △ `/learn` 要人批 | ✗ | △ Crew 有 | ✗ | △ 工厂自改进 | ✓ 要人批 |
| 团队功能 | △ | ✓ | ✓ | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✗ |

来源：Orca [O1][O3]–[O8]；Paradev [P1][P3]–[P7]；Conductor [C4]–[C10]；Emdash [E2]–[E6]；Grok Build [U4]–[U8]；Antigravity [A3][A4][A6]–[A8]；Devin Desktop [D2]–[D6]；Kiro [K3]–[K9]；Intent [I2][I3]；Warp [W3]–[W8]；walter-worker §3。表里的 ✗ 表示"读过的文档里没找到"，不等于确证没有。

### 4.3 设计理念

| 流派 | 代表 | 厂商原话 | 优化的是什么 |
|---|---|---|---|
| 工作台 | Conductor、Orca、Paradev、Emdash | "The workspace is the unit of delegation. The branch and pull request are the unit of integration." [C9]；"Bring your own everything" [O1]；"Workspaces are cheap and disposable by design." [P8] | 同时跑很多 agent 的吞吐量 |
| 指挥中心 + IDE | Grok Build、Devin Desktop、Antigravity | "the work of software engineers is shifting towards agent management." [D7]；"We will also continue to invest in the IDE until codebases are self-driving." [U9] | 从写代码过渡到管 agent |
| Spec 驱动 | Kiro、Intent | "Specs capture what you meant before code is written and verify results after." [K10] | 先说清楚再写，事后能验证 |
| 软件工厂 | Warp Factories | "Humans stay in the loop at key decision points." [W9] | 把流程写成蓝图，度量自治程度 |
| **walter-worker** | — | "an agent that gets better at your work without you tending it" （`coworker-blueprint.md:36`） | 人工干预次数随时间下降 |

**四点差别（推断）：**

1. **谁管记忆。** 工作台流派把记忆留给 agent 自己：Orca 说 `CLAUDE.md` 和 `AGENTS.md` "they belong to the agent" [O6]，Antigravity 文档直说 "Agents don't remember conversations." [A7]。walter-worker 把记忆当产品本体。
2. **度量什么。** ADE 度量费用和 token。Warp Factories 多走一步，度量自治度、每个合并 PR 的成本、回滚率 [W3]。walter-worker 度量记忆和技能有没有被用上。walter-worker 的北极星是"人工干预下降"，但 dashboard 上还没有这个数（§3.3 的表里没有它）。
3. **工作区的寿命。** Paradev 说工作区 "cheap and disposable" [P8]。walter-worker 的 feature 是长期的：有 PRD、决策历史、tracker 里的 handoff。
4. **绑定程度。** 工作台流派的卖点是不绑 agent（Emdash："Use any coding agent — no lock-in." [E7]）。walter-worker 靠 Claude Code 的 hooks 才能工作，绑得最紧。Kiro 和 Antigravity 也只跑自家 harness，HN 上因此挨骂 [A5][K11]。

## 5. walter-worker 的优点和缺点

### 5.1 优点

| # | 优点 | 依据 |
|---|---|---|
| 1 | 跨会话记忆是完整管线：抓取、存储、衰减、注入 | §3.2。十个 ADE 里没有一个默认开启同等的东西（表 4.2） |
| 2 | 会度量自己。Memory 页的标题是 "Is the memory work paying off?" | 截图；十个 ADE 无对应页面 |
| 3 | 会话分析比任何一家 ADE 都深：工具失败率、热点文件、技能使用、数据健康 | `src/coworker/dashboard/*.py` 里 74 个 `/api/` 路径（2026-12-25 统计）；ADE 只有用量图 [P5][C7] |
| 4 | SDD 是强制的而不是建议：没有 feature 就拒绝编辑 | `feature_gate.py:1`。写本文时这道门就拦下了本文的第一次写入 |
| 5 | Live 页把问题原文抽出来，并区分"等回答"和"可以提 PR 了" | §3.3 |
| 6 | 数据全在本地，不用登录，spec 是仓库里的 markdown | `README.md` "What it leaves alone"；对照：Paradev 被抱怨 "it's behind a login wall" [P9] |
| 7 | 不占界面：在任何终端、tmux 里都能用，也能装进别的 ADE（推断） | Orca 会执行仓库里已有的 `.claude/` hooks [O6] |

### 5.2 缺点

| # | 缺点 | 依据 |
|---|---|---|
| 1 | "任务到合并"没有界面：无 diff、无 PR/CI、无合并 | §3.3 的搜索结果 |
| 2 | 不能从界面新建工作区或启动 agent；恢复会话只给命令 | `resume.py:8-9` |
| 3 | 只对 Claude Code 完整可用 | hooks 全部挂在 Claude Code 插件上（`hooks/hooks.json`） |
| 4 | 没有手机端和远程推送；通知只到本机桌面 | `on-notification.sh:8-9` |
| 5 | Live 的回复依赖 tmux | `answers.py:3-8` |
| 6 | 核心闭环的数字还很低：9% 的会话查过记忆，技能复用 0.61%，抓取失败 27% | §3.3 |
| 7 | 北极星"人工干预下降"没有对应的指标页 | §3.3、`coworker-blueprint.md:74` |
| 8 | 定位和名字不统一 | §3.1 |
| 9 | 单人项目，0 星，无团队功能 | [G1] |
| 10 | spec 流程对小改动可能太重。Kiro 挨的批评同样适用 | Böckeler 评 Kiro："like using a sledgehammer to crack a nut" [K12]；walter-worker 是否已有轻量通道：UNKNOWN，要问：门禁对一行改动怎么处理 |

## 6. 建议

### 6.1 先定方向：三条路

| 路线 | 做法 | 好处 | 代价 |
|---|---|---|---|
| **A. 做底层（推荐）** | walter-worker 保持为插件 + 记忆 + SDD 层；界面借用现成 ADE | 不重复造 diff/PR/手机端；专注独有的那一块 | 依赖别人的产品；要实测兼容性 |
| B. 把 dashboard 长成轻量 ADE | 在 Live 页上加 diff、PR、新建会话（swarm PRD 的方向） | 体验统一，全部自控 | 对手是 25 人团队日更的产品 [O2]；HN 上已有人说各家界面没区别 [A5] |
| C. 改造一个开源 ADE | fork Orca（MIT）或 Emdash Classic（Apache-2.0） | 界面现成 | Orca 有 7,979 个未关 issue [G3]，跟上游成本高；Emdash Classic 已不再加功能 [E1] |

推荐 A，置信度中等（约 70%）。理由：本仓库的原则是"优先复用现有工具，不够再改造"（`CLAUDE.local.md` Principles），而 Orca 明确不碰 agent 的 hooks 和记忆 [O6]。没到更高置信度是因为"walter-worker 在 Orca 里能正常跑"还没实测。

### 6.2 具体建议（按优先级）

**P0 — 先让独有的东西成立**

1. **把闭环的三个数字修上去，再加新界面。** 抓取失败率 27%、查记忆的会话 9%、技能复用 0.61%（§3.3）。这是唯一别人没有的东西，现在的数字还撑不起这个卖点（推断）。
2. **实测 walter-worker 在 Orca 和 Paradev 里跑。** 验证 hooks 触发、Live 页能认出会话、SDD 门禁生效。通过的话，diff、PR、手机端就直接有了。
3. **给北极星一个数。** 加"每个 feature 的人工干预次数"和"每个合并 PR 的成本"。参照 Warp Factories 的 Autonomy、Efficiency 指标页 [W3]。

**P1 — 补最痛的缺口，但只补只读部分**

4. **Live 卡片加 PR 和 CI 徽章。** "ready for a PR" 的卡片显示改动行数、PR 状态、检查结果，点击跳 GitHub。参照 Conductor 的 Checks tab [C10]、Emdash 任务行上的 +/− 和 PR 图标 [E3]。只读，用 `gh` 取数，不做 diff 查看器。
5. **做 spec ↔ 任务 ↔ 代码的追溯视图。** 编号已经有了（PRD-A、IMPL-*、TST-*），缺的是一页把它们连起来。参照 Kiro：悬停一个属性能看到它来自哪条需求、连着哪个任务 [K5]。
6. **给小改动一条轻通道。** 参照 Kiro 的 Quick Spec（跳过审批门）[K6]。先确认现在门禁怎么处理一行改动（§5.2 第 10 条的 UNKNOWN）。
7. **把记忆通过 MCP 开放给别的 agent。** `mcp_server.py` 已经有了图谱查询。让 Codex、OpenCode 在任何 ADE 里都能查，这样"只支持 Claude Code"的缺点就小一半（推断）。

**P2 — 观察，不急着做**

8. **多 agent 适配走 ACP，不要逐个写 adapter。** Devin Desktop、Zed、JetBrains、Kiro Crew、Adea 都接了 ACP [D5][L3][K2][L1]。
9. **手机端不要自己做。** 用 ADE 的手机 app，或者只把 Live 页做成响应式并加 HTTPS。
10. **swarm 保持薄。** 多 agent 编排的界面各家都不稳：Orca 的编排面板 "temporarily unavailable" [O7]，Intent 的文档已经不再用 Coordinator / Verifier 这套词 [I4]。swarm PRD 选择建在 Claude Code 自带的 agent teams 上，这个方向是对的（推断）。
11. **统一名字和一句话定位。** Superset 改名的原因就是 "Our old name was shared by many existing products and companies" [P2]。建议定位写成"装在任何 ADE 里的记忆和 SDD 层"（推断）。

### 6.3 值得借鉴的做法

| 来自 | 做法 | 来源 |
|---|---|---|
| Kiro | 从 EARS 需求生成属性测试；厂商自己说这是证据 "not proof" | [K5] |
| Kiro | spec 的 Markdown 审阅：在段落上批注，一次发给 agent | [K4] |
| Intent | spec 里的任务块带状态（in progress、blocked、waiting、review required），agent 自己更新 | [I3] |
| Intent | 把前后截图作为证据嵌进 spec | [I3] |
| Conductor | 没勾完的 todo 阻止合并 | [C10] |
| Warp Factories | 流程写成 YAML 蓝图（Intake → Triage → Planning → Building → Reviewing → Human handoff），人只在门上出现 | [W8] |
| Antigravity | `/grill-me` 设计访谈；Artifacts 把计划、diff、浏览器录屏作为可审对象 | [A4][A8] |
| Nimbalyst | agent 自己写并维护的 wiki | [L1] |
| Paradev | 工作区页的六列：Idle、Working、Needs attention、Finished · unread、In review、Merged | [P4] |

## 7. 局限

- **产品调研靠子 agent 读网页。** 页面经过摘要工具，引用的原话没有逐字核对。作者亲自复核过的事实：各仓库的星数和许可、Orca 的未关 issue 数、Cursor 改名、Conductor 并入 Meta、Windsurf 改名、Intent / Cursor / Emdash 的域名跳转 [G1][G2][G3][U3][C2][D1]。Conductor "撤回关停"有两个互相独立的来源（Paradev 榜单 [L3] 和 Conductor 更新日志 [C3]），作者没有亲自打开 [C3]。
- **没有装任何一个 ADE 实际用。** 界面描述来自文档和截图说明。
- **Reddit 没读到。** 独立评价主要来自 Hacker News 和个人博客。
- **另有一个进行中的会话在做 "Walter worker 与 Orca 的区别"**（the-super-lab，Live 页可见，2026-12-26）。本文没读它的结论，两边可能重复。
- **walter-worker 的数字取自本机数据库**，只代表这一台机器。
- **没有做反方复核（advocate）。** 结论和建议只经过作者一轮，没有第二个角色挑错。

## 来源

**榜单**
- [L1] Adea，12 个 ADE，事实核对日期 2026-10-28：https://adea.dev/compare/best-agentic-development-environments/
- [L2] GitKraken，6 个 ADE，2026-10-28：https://www.gitkraken.com/blog/6-agentic-development-environments-compared-2026
- [L3] Paradev，6 个 ADE 和 9 个 agentic IDE，2026-12-08：https://paradev.com/compare/best-agent-development-environment 、https://paradev.com/compare/best-agentic-ide
- [L4] DataCamp，13 个 agentic IDE：https://www.datacamp.com/blog/best-agentic-ide
- [L5] Augment，5 个企业 ADE，更新于 2026-09-16：https://www.augmentcode.com/tools/best-agentic-development-environments
- [L6] InfoWorld，2026-08-10：https://www.infoworld.com/article/4206868/a-brief-guide-to-ai-powered-software-development-environments.html
- [L7] Warp，ADE 的定义，更新于 2026-10-06：https://www.warp.dev/articles/what-is-an-agentic-development-environment
- [L8] Slashdot（18 个）和 OpenAlternative（14 个）：https://slashdot.org/software/agent-development-environments-ade/ 、https://openalternative.co/categories/developer-tools/ai-assisted-coding/ai-coding-agent-orchestrators

**GitHub**
- [G1] `gh api repos/<repo>`，2026-12-26 约 01:25 UTC：stablyai/orca、ParadevAI/Paradev、generalaction/emdash、warpdotdev/warp、pingdotgg/t3code、cicidi/walter-worker
- [G2] 同上，约 01:40 UTC：intent-hq/intent、kirodotdev/KiroCrew、google-antigravity/antigravity-cli
- [G3] `gh api "search/issues?q=repo:stablyai/orca+is:issue+is:open"`，2026-12-26 UTC：7,979

**Orca**
- [O1] https://github.com/stablyai/orca
- [O2] https://www.ycombinator.com/companies/stably-ai-orca ；发版记录 https://api.github.com/repos/stablyai/orca/releases
- [O3] https://orca.dev/docs/first-session 、https://orca.dev/docs/model/tabs-panes-splits
- [O4] https://orca.dev/docs/review/github
- [O5] https://orca.dev/docs/ways-to-run
- [O6] https://orca.dev/docs/agents/hooks-memory
- [O7] https://orca.dev/docs/cli/orchestration
- [O8] https://orca.dev/docs/agents/usage-tracking 、https://orca.dev/docs/bots 、https://orca.dev/docs/mobile

**Paradev**
- [P1] https://github.com/ParadevAI/Paradev
- [P2] https://paradev.com/blog/superset-is-now-paradev
- [P3] https://docs.paradev.com/agent-status
- [P4] https://docs.paradev.com/workspaces
- [P5] https://docs.paradev.com/usage
- [P6] https://docs.paradev.com/tasks
- [P7] https://docs.paradev.com/pull-requests 、https://docs.paradev.com/cloud-workspaces 、https://paradev.com/pricing
- [P8] https://docs.paradev.com/superset-model
- [P9] https://news.ycombinator.com/item?id=48236770

**Conductor**
- [C1] https://www.conductor.build/changelog/0.93.0-conductor-is-joining-meta
- [C2] https://techcrunch.com/2026/11/04/meta-acquires-ai-coding-startup-conductor/
- [C3] https://www.conductor.build/changelog/0.94.2-conductor-is-back
- [C4] https://www.conductor.build/conductor-app-hero-dark.webp
- [C5] https://www.conductor.build/changelog/0.95.0-agents-that-manage-your-local-workspaces
- [C6] https://www.conductor.build/changelog/0.90.0-conductor-for-ios
- [C7] https://www.conductor.build/changelog/0.98.0-see-where-your-usage-goes
- [C8] https://www.conductor.build/docs/guides/issue-to-pr
- [C9] https://www.conductor.build/docs/concepts/workflow
- [C10] https://www.conductor.build/docs/reference/checks

**Emdash**
- [E1] https://emdash.com/blog/whats-next-for-emdash 、https://emdash.com/classic
- [E2] https://github.com/generalaction/emdash
- [E3] https://emdash.com/media/blog/public-v1-beta/v1beta.jpg 、https://emdash.com/changelog
- [E4] https://emdash.com/docs/issues.md
- [E5] https://emdash.com/docs/diff-view.md 、https://emdash.com/docs/ci-checks.md
- [E6] https://emdash.com/docs/automations.md 、https://emdash.com/docs/remote-development.md
- [E7] https://emdash.com/classic

**Cursor / Grok Build**
- [U1] https://news.bloomberglaw.com/mergers-and-acquisitions/spacex-completes-its-60-billion-cursor-acquisition
- [U2] https://siliconangle.com/2026/06/16/spacex-acquire-vibe-coding-startup-cursor-60b/
- [U3] https://thenextweb.com/news/grok-build-cursor-rename-spacexsi-agents-window ；https://grok.com/news/cursor-is-now-grok-build
- [U4] https://grok.com/product/download
- [U5] https://docs.grok.com/build/agents-window/agent/agents-window
- [U6] https://docs.grok.com/build/agents-window/configuration/worktrees
- [U7] https://docs.grok.com/build/agents-window/bugbot 、https://docs.grok.com/build/agents-window/cloud-agent/automations.md
- [U8] https://docs.grok.com/build/agents-window/rules 、https://grok.com/news/grok-build-memory
- [U9] https://cursor.com/blog/cursor-3

**Google Antigravity**
- [A1] https://antigravity.google/blog/google-io-2026
- [A2] https://antigravity.google/blog/introducing-google-antigravity-2-0
- [A3] https://antigravity.google/docs/mobile/overview/ 、https://antigravity.google/download
- [A4] https://antigravity.google/docs/artifacts/ 、https://antigravity.google/docs/plan/
- [A5] https://news.ycombinator.com/item?id=49186621 、https://news.ycombinator.com/item?id=50888073
- [A6] https://antigravity.google/docs/subagents/ 、https://antigravity.google/docs/review-changes/
- [A7] https://antigravity.google/docs/commands/learn/
- [A8] https://antigravity.google/docs/features/ 、https://antigravity.google/docs/browser/

**Devin Desktop**
- [D1] https://docs.devin.ai/desktop/devin-desktop-faq.md
- [D2] https://docs.devin.ai/desktop/changelog
- [D3] https://docs.devin.ai/desktop/agent-command-center.md 、https://www.danilchenko.dev/posts/devin-desktop-review/
- [D4] https://docs.devin.ai/desktop/devin-local/worktrees.md
- [D5] https://docs.devin.ai/desktop/acp.md
- [D6] https://docs.devin.ai/product-guides/automations.md 、https://docs.devin.ai/desktop/devin-local/customizations.md
- [D7] https://cognition.com/blog/introducing-devin-desktop

**Kiro**
- [K1] https://kiro.dev/blog/general-availability/
- [K2] https://kiro.dev/blog/introducing-kiro-crew/ 、https://raw.githubusercontent.com/kirodotdev/KiroCrew/main/README.md
- [K3] https://kiro.dev/docs/getting-started/installation/
- [K4] https://kiro.dev/docs/specs/
- [K5] https://kiro.dev/docs/specs/correctness/
- [K6] https://kiro.dev/docs/specs/feature-specs/
- [K7] https://kiro.dev/docs/steering/ 、https://kiro.dev/docs/memory/
- [K8] https://kiro.dev/docs/hooks/ 、https://kiro.dev/docs/cloud-sessions/
- [K9] https://kiro.dev/docs/web/github/ 、https://kiro.dev/docs/enterprise/monitor-and-track/
- [K10] https://kiro.dev/
- [K11] https://rywalker.com/research/kiro
- [K12] https://martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html

**Intent**
- [I1] https://www.producthunt.com/p/intent-10/intent-12 、https://github.com/intent-hq/intent/blob/main/NOTICE
- [I2] https://raw.githubusercontent.com/intent-hq/intent/main/README.md
- [I3] https://intentapp.dev/docs
- [I4] https://augmentcode.com/blog/intent-a-workspace-for-agent-orchestration （旧版说法）对照 [I3]（现版说法）

**Warp**
- [W1] https://www.warp.dev/newsroom/2026/4/28/warp-open-sources-its-agentic-development-environment
- [W2] https://www.warp.dev/blog/open-infrastructure-for-building-a-software-factory
- [W3] https://docs.warp.dev/factories/factory-dashboard/
- [W4] https://docs.warp.dev/agents/cli-agents/overview/
- [W5] https://docs.warp.dev/platform/managing-cloud-agents/ 、https://docs.warp.dev/platform/integrations/
- [W6] https://docs.warp.dev/code/code-review/ 、https://docs.warp.dev/code/git-worktrees/
- [W7] https://docs.warp.dev/agents/agent-memory/ 、https://docs.warp.dev/agents/capabilities/rules/
- [W8] https://docs.warp.dev/factories/how-factories-work/
- [W9] https://www.warp.dev/blog/open-infrastructure-for-building-a-software-factory
