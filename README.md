# GamePulse · Steam 游戏热度与版本动态雷达

> 6 款游戏，每天 08:15 的一次热度体检。把官方在线、官方周榜、官方公告放进同一条时间线，并明确区分“已经能下结论”和“还在观察期”。

- 在线看板：https://qq3505671095-coder.github.io/gamepulse/
- 代码仓库：https://github.com/qq3505671095-coder/gamepulse
- 本周周报：`reports/weekly_<ISO周>.md`（页面顶部“本周运营周报”也可打开）

## 这是什么

每天通过 GitHub Actions 自动抓取 Valve 官方 API：`GetNumberOfCurrentPlayers`（当前在线时间点）、`GetNewsForApp`（只保留 Community Announcements）、`GetMostPlayedGames`（官方周榜），并结合 SteamCharts 的月度历史背景。当前跟踪 **6 款游戏**（CS2、Dota 2、Apex、PUBG、Rust、Warframe），累计 **9 条官方快照**、**84 条官方公告**；最新快照 2026-12-23。

## 当前已实现

- 每日 08:15（北京时间）自动刷新：SQLite 幂等 upsert、请求限速/重试、GitHub Actions 自动提交数据与看板。
- **观察期规则**：累计不足 14 天只显示“观察中 X/14 天”，不写趋势结论；满 14 天后自动计算 7 日均值 vs 此前最多 28 天基线、比值与 z-score（|z|≥2 标记异常波动）。
- **公告分类**：标题优先的关键词规则，分为版本更新 / 活动 / 赛事 / 补偿 / 维护 / 反作弊 / 其他，并汇总最近 30 天信号数量。
- **公告前后初筛**：快照满 14 天后，对版本/活动/赛事公告比较公告前后各 3 个自然日的快照均值；未满 14 天显示“观察中”。
- **运营动作映射**：信号 → 动作 → 负责人 → 观察指标，四类场景直接可讲。
- 看板四页：总览 / 游戏 / 公告与方法；数据质量检查、指标口径、周报与 Markdown 报告；移动端适配。
- SQL 指标视图与查询示例（`sql/`），`python -m gamepulse sql` 一键跑通并输出校验结果。

## 看板与报告

![GamePulse 看板截图](docs/screenshot.png)

- **总览**：今日观察名单（当前在线、较上次快照、观察期状态、30 天信号、官方周榜）、数据新鲜度与本周周报入口。
- **游戏**：6 款游戏的逐日官方快照曲线、SteamCharts 月度背景、观察期状态、公告前后初筛、公告分类与信号汇总。
- **公告与方法**：可按游戏/分类筛选的公告浏览器、数据质量检查、数据字典、数据来源与局限。
- 文字报告：`reports/latest.md`、`reports/weekly_<ISO周>.md`、`docs/report.md`。

## 快速开始

```powershell
cd D:\codex\gamepulse
py -3 -m pip install -r requirements.txt
py -3 -m gamepulse init      # 首次：导入 SteamCharts 月度历史 + 官方数据 + 看板
py -3 -m gamepulse update    # 日常：抓官方数据 + 重建看板、周报
py -3 -m gamepulse report    # 只重建看板与报告
py -3 -m gamepulse sql       # 运行 SQL 指标视图与校验查询
py -3 -m unittest discover -s tests -v
```

## 目录

```text
gamepulse/
├─ config.json             # 6 款游戏、观察期参数、请求间隔
├─ gamepulse/
│  ├─ collect.py           # 官方 API 采集 + 公告分类规则
│  ├─ analyze.py           # 观察期 7d vs 基线、事件初筛、数据质量
│  ├─ report.py            # 看板 JSON、Markdown 周报/README
│  ├─ web/                 # 静态看板模板（原生 HTML/CSS/JS）
│  └─ sql.py               # SQLite 指标视图与校验查询
├─ sql/                    # 01_views.sql / 02_queries.sql
├─ data/gamepulse.db       # SQLite（games/monthly_stats/player_snapshots/news/rankings）
├─ docs/                   # GitHub Pages（index.html / data.json / assets / 报告）
├─ reports/                # latest.md + weekly_<ISO周>.md + sql_checks.json
└─ tests/
```

## 观察期与口径

- 当前最新快照：2026-12-23；最多累计 2 天；6/6 款游戏仍在观察期（需要 14 天）。
- 当前在线是每天 08:15 的时间点快照，**不是 DAU**；不能直接和 SteamCharts 的近 30 日均值做严格同比，只作方向性参考。
- 7 日均值 = 最近 7 个每日快照均值；基线 = 剔除最近 7 天后、此前最多 28 天快照均值；z = (7 日均值 − 基线) / 基线标准差；|z|≥2 标记异常波动。
- 观察期未满时，看板只展示“观察中 X/14 天”，不输出趋势或事件效应结论。
- 周榜仅代表是否进入 Valve 官方周榜（GetMostPlayedGames），未入榜不等于热度低。
- 公告分类是关键词规则（标题优先、正文前 300 字），可能有漏判/误判；公告前后初筛未控制周末与叠加活动，不是因果结论。
- SteamCharts 是第三方统计，仅作历史背景。

## 简历写法（3 条）

- 独立搭建 Steam 游戏热度监测系统：6 款游戏、每日 08:15 自动采集 Valve 官方在线/周榜/公告，SQLite 幂等入库、GitHub Actions 定时刷新并发布 GitHub Pages 看板；累计 9 条快照、84 条公告。
- 设计“观察期”数据纪律：不足 14 天只显示观察中，满 14 天后计算 7 日均值 vs 28 天基线、z-score 异常（|z|≥2）与公告前后 3 日初筛，避免用两天数据编趋势。
- 将公告按版本/活动/赛事/补偿/维护/反作弊分类，映射到“信号 → 动作 → 负责人 → 观察指标”的运营动作卡，并用原生 HTML/CSS/JS 做成响应式看板与自动周报。

## 60–90 秒演示稿

“GamePulse 是一个游戏运营向的数据监测项目。它每天北京时间 8:15 自动抓 6 款 Steam 游戏的官方当前在线、官方周榜和官方公告，写进 SQLite，再自动生成看板和每周运营周报。我特别做了两条纪律：第一，当前在线只是时间点快照，不是 DAU；第二，累计快照不足 14 天时只显示‘观察中’，不编趋势和因果结论，满 14 天后才计算 7 日均值对 28 天基线的 z-score 和公告前后 3 天的初筛。公告会按版本更新、活动、赛事、反作弊等分类，并映射成运营动作卡。整个项目有自动采集、SQL 指标视图、测试、数据质量检查和在线看板，数据每天自然增长。”

## 面试高频 10 问

1. **为什么当前在线不能等于 DAU？** 它是每天 08:15 的单点采样，不是全天去重活跃用户；Steam 只给当前在线，且不包含其他平台。
2. **为什么要 14 天观察期？** 7 日均值和基线标准差需要足够样本；不足 14 天时任何“趋势/异常”都只是噪声，所以先展示观察中。
3. **7 日均值 vs 基线怎么算？** 取最近 7 个每日快照均值，基线取剔除最近 7 天后、此前最多 28 天均值；z = (7 日均值 − 基线) / 基线标准差；|z|≥2 标异常。
4. **为什么不做“公告发布→在线上升”的因果结论？** 发公告与周末、版本更新、活动叠加高度相关；我们只做前后 3 日初筛并明确标注不是因果。
5. **公告分类怎么做的？** 标题优先的关键词规则：补偿/反作弊/维护/赛事/版本更新/活动/其他；标题没命中时再看正文前 300 字；会有误判。
6. **数据库怎么保证幂等？** 主键 `(app_id, snapshot_date)` / `(app_id, period)` / `gid`，用 `ON CONFLICT DO UPDATE` upsert；重复运行不会产生重复行。
7. **为什么加 PUBG、Rust、Warframe？** 覆盖大逃杀、生存沙盒、刷宝射击三种品类，避免只看 CS2/Dota 2/Apex 三款；先验证 API 可用再入库。
8. **看板为什么零前端框架？** 数据量小、发布在 GitHub Pages；原生 HTML/CSS/JS 无构建依赖，Actions 直接生成并提交即可。
9. **你怎么知道数据管道没坏？** 每次 report 自动跑数据质量检查（游戏数、快照新鲜度 ≤2 天、每款有快照、公告缓存等），测试与 Actions 也会检查。
10. **这个项目哪里还能改进？** 需要更多天快照才能验证观察期规则；公告分类可升级为人工标注/模型；可加社区热度（如直播观看）但要注意反爬与口径。

## 作品集导航

- [GoalScope · 足球 xG 与球探分析](https://github.com/qq3505671095-coder/goalscope)
- [ShopOps · 电商经营与履约运营驾驶舱](https://github.com/qq3505671095-coder/shopops)
- [IncrementLab · 增量营销与预算分配实验室](https://github.com/qq3505671095-coder/incrementlab)
- [作品集入口页](https://qq3505671095-coder.github.io/portfolio/)

## 数据来源与限制

- Valve Steam Web API（官方）；SteamCharts（第三方历史背景）；仅作个人作品集演示，不代表 Valve 官方口径。
- 完整注意事项见 `HANDOFF.md` 与看板“公告与方法”。

---
作者：林存哲 · 上海对外经贸大学 · 2026
