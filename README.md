# GamePulse · Steam 游戏热度与版本动态雷达

![GamePulse 看板截图](docs/screenshot.png)

**在线看板：** https://qq3505671095-coder.github.io/gamepulse/  
**GitHub 仓库：** https://github.com/qq3505671095-coder/gamepulse

接手维护、已知坑和验收清单见 [HANDOFF.md](HANDOFF.md)。

一个面向游戏运营 / 数据运营求职的个人作品集项目：每天抓取 Steam 官方在线人数、官方周榜和开发者公告，结合历史月度数据，自动生成一个静态看板和中文运营报告。

它不是课程作业，也不是把论文换个皮：这个仓库有**外部真实数据、可重复运行的采集流程、数据库、定时任务、公开网页和可核对的中间结果**。面试时可以直接打开页面、数据库和提交记录，从“项目怎么跑起来”讲到“运营看见异常后该做什么”。

## 它解决什么问题

游戏运营每天会同时看几类信息：Steam 当前在线、官方公告、版本更新、周末峰值。分散在多个页面里时，很难快速回答：

- 这周哪款游戏的热度排名发生了变化？
- Steam 官方公告里有没有版本更新 / 活动 / 赛事信号？
- 当前在线和近 30 日均值相比处于什么位置？
- 哪些变化值得在周会里继续追，哪些只是采样时点差异？

GamePulse 把这些问题变成一张每日刷新、可截图、可链接给别人看的中文看板。

## 当前已实现

- 跟踪 3 款游戏：Counter-Strike 2、Dota 2、Apex Legends
- SQLite 数据表：`games` / `monthly_stats` / `player_snapshots` / `news` / `rankings`
- 官方数据：Valve Steam Web API
  - `ISteamUserStats/GetNumberOfCurrentPlayers`
  - `ISteamNews/GetNewsForApp`（只保留 `Community Announcements`）
  - `ISteamChartsService/GetMostPlayedGames`
- 历史月度统计：SteamCharts 首次导入，仅作趋势背景
- 幂等 upsert、超时重试、请求间隔控制
- 中文 Markdown 报告 + 静态 HTML 看板（无前端构建依赖）
- GitHub Actions 定时刷新数据并提交

截至 2026-12-22 的首次运行结果：3 款游戏、422 条月度统计、44 条官方公告、3 条官方在线快照。

## 架构

```text
Valve Steam Web API ─┐
                     ├─> collect.py ─> SQLite ─> analyze.py ─> report.py
SteamCharts(首次) ───┘                              │
                                                      ├─> reports/latest.md
                                                      ├─> docs/index.html
                                                      └─> docs/data.json
                                      GitHub Actions ─> 每日重新运行并提交
```

## 快速开始

环境：Python 3.11+，Windows / macOS / Linux 均可。

```powershell
cd D:\codex\gamepulse
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 首次：导入历史月度数据 + 抓官方数据 + 生成看板
python -m gamepulse init

# 日常：只抓官方数据 + 重生成看板
python -m gamepulse update

# 只重生成报告
python -m gamepulse report
```

打开 `docs\index.html` 即可查看看板；文字版在 `reports\latest.md`。

## 已经上线

- 公开仓库和 GitHub Pages 已开启；Pages 来源为 `main` 分支的 `/docs`。
- `Refresh GamePulse` workflow 已手动跑通一次，并成功自动提交了一次刷新；之后每天 UTC 00:15（北京时间 08:15）运行。
- 看板链接已写入三份 BOSS 通用简历（66/67/68）的 GamePulse 项目经历，并已重新上传到 BOSS。

接下来不要再改一堆模板，重点是连续观察和亲自做一个增量：

1. 连续看 7 天数据，每天记一条“今天有什么变化”。
2. 至少亲手扩展一个功能或查询，并能在面试里讲清为什么。
3. 面试前把仓库、在线看板、报告和数据库都自己打开一遍。

## 接下来 3 天你该亲自做的扩展

建议不要只“拥有”这个仓库，还要能解释每个决定：

### Day 1：跑通并读代码

- 运行 `python -m gamepulse init`，确认 `docs/index.html` 能打开
- 用 SQLite 客户端执行 3 条查询：各游戏最新快照、近 12 个月趋势、最近公告
- 能解释为什么 `player_snapshots` 主键是 `(app_id, snapshot_date)`

### Day 2：做一个自己的增量

任选一个，不要贪多：

- 加第 4 款游戏（改 `config.json` 后重跑 `init`）
- 加一个“周环比 / 7 日均值 vs 28 日基线”的异常检测
- 给 `news` 增加更细的分类：版本、活动、赛事、补偿、反作弊

### Day 3：写一篇项目复盘（不是论文）

用真实数字写 500–800 字：

- 这 3 款游戏当前在线和近 30 日均值的关系
- 哪些官方公告带有更新/赛事信号
- 如果只能给团队一个建议，你会建议追哪条，为什么
- 明确写出数据限制：时间点快照不等于 DAU，SteamCharts 是第三方

## 面试时必须会答的 8 个问题

1. 为什么当前在线不能直接等于 DAU？采样时点会带来什么偏差？
2. 为什么 `player_snapshots` 要按日期做 upsert，而不是每次 append？
3. 你如何避免对 Steam API 做高频请求？失败重试和幂等怎么处理？
4. 新闻的“更新信号”是怎么识别的？关键词方法有什么误报？
5. 如果公告发布后在线人数上升，怎么判断不是周末效应？
6. 这份数据适合做哪些运营决策，不适合做哪些结论？
7. 如果扩展到 50 款游戏，数据库和调度要怎么改？
8. 你会怎样把 Steam 评论、客服工单、活动报名数据接进来？

## 简历写法（用真实结果替换方括号）

- 独立开发并维护 **GamePulse**（Python / SQLite / GitHub Actions）：采集 Valve 官方在线、周榜和公告 API 与 3 款游戏 422 条历史月度统计，生成游戏热度与版本动态雷达。
- 设计幂等 SQLite 模型、请求重试与限速采集，自动输出中文周报和静态看板；跟踪 [X] 天，发现 [X] 个值得运营复核的版本 / 赛事信号。
- 明确区分时间点在线、30 日均值与第三方月度数据，避免把相关性误写成因果；项目源码、数据口径和页面均可公开验证。

## 数据口径与限制

- Valve 的“当前在线人数”是 Single Point-in-time 快照，不等于 DAU，也不包含全部平台。
- SteamCharts 是第三方公开统计，只用于初次导入历史月度背景，不作为官方口径。
- `Community Announcements` 只是官方公告频道；关键词只做信号初筛，不能替代对版本内容、玩家反馈和活动转化的分析。
- 本项目是个人作品集演示，不代表 Valve 或 Steam；抓取频率保持低量，使用前请自行确认数据源条款。

## 项目结构

```text
gamepulse/
  config.json              # 游戏列表、请求间隔、报告参数
  requirements.txt
  gamepulse/
    collect.py             # Steam / SteamCharts 采集
    analyze.py             # 维度汇总与运营观察
    report.py              # Markdown / HTML 报告
    db.py                  # SQLite schema 与连接
    __main__.py            # CLI
  data/gamepulse.db        # 可提交的轻量样例数据库
  reports/latest.md        # 最新中文报告
  docs/index.html          # GitHub Pages 看板
  docs/data.json           # 看板原始 JSON
  docs/screenshot.png      # README 展示截图
  .github/workflows/update.yml
  tests/test_analyze.py
```

## 诚信边界

这个项目不需要“吹水”：所有数字都能从仓库、SQLite 和外部接口复核。面试官问“这个数是怎么来的”，答案应该在代码里，而不是在口头包装里。
