# GamePulse · Steam 公开信号监测

> 当样本不足时，系统应该拒绝给出趋势结论。本项目记录 6 款 Steam 游戏的官方时间点在线、周榜与公告，并明确展示哪些问题现在还不能判断。

- 在线看板：https://qq3505671095-coder.github.io/gamepulse/
- 一页决策简报：https://github.com/qq3505671095-coder/gamepulse/blob/main/DECISION_BRIEF.md
- 代码仓库：https://github.com/qq3505671095-coder/gamepulse
- 本周周报：`reports/weekly_<ISO周>.md`（页面顶部“本周运营周报”也可打开）

## 是什么 / 不是什么

**这是**一个带观察期门槛的公开信号监测案例，重点证明采样口径、数据新鲜度与判断纪律。**这不是**已经验证的热度预测模型、DAU 面板或公告因果效应评估；当前时间跨度不足以支持趋势结论。

## 当前证据状态

每天通过 GitHub Actions 自动抓取 Valve 官方 API：`GetNumberOfCurrentPlayers`（当前在线时间点）、`GetNewsForApp`（只保留 Community Announcements）、`GetMostPlayedGames`（官方周榜），并结合 SteamCharts 的月度历史背景。当前跟踪 **6 款游戏**（CS2、Dota 2、Apex、PUBG、Rust、Warframe），累计 **9 条官方快照**、**84 条官方公告**；最新快照 2026-12-23，6/6 款仍在观察期，单款最多累计 2 天。当前只记录，不输出涨跌、异常或公告效应结论。

## 运行与判断规则

- 每日 08:15（北京时间）自动刷新：SQLite 幂等 upsert、请求限速/重试、GitHub Actions 自动提交数据与看板。
- **观察期规则**：累计不足 14 天只显示“观察中 X/14 天”，不写趋势结论；满 14 天后自动计算 7 日均值 vs 此前最多 28 天基线、比值与 z-score（|z|≥2 标记异常波动）。
- **公告分类**：标题优先的关键词规则，分为版本更新 / 活动 / 赛事 / 补偿 / 维护 / 反作弊 / 其他，并汇总最近 30 天信号数量。
- **公告前后初筛**：快照满 14 天后，对版本/活动/赛事公告比较公告前后各 3 个自然日的快照均值；未满 14 天显示“观察中”。
- **运营动作映射**：达到观察门槛后，把待复查信号映射到验证动作、负责人和观察指标；观察期内不据此下结论。
- 工作区：总览 / 游戏 / 公告与方法；侧边 Explorer、真实数据搜索（游戏 / 公告 / 指标口径）、`Ctrl/Cmd+K`、数据质量检查、指标口径、周报与 Markdown 报告；移动端适配。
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

## 作品集导航

- [GoalScope · 足球 xG 与球探分析](https://github.com/qq3505671095-coder/goalscope)
- [ShopOps · 电商履约与订单风险分析](https://github.com/qq3505671095-coder/shopops)
- [IncrementLab · 增量营销与预算策略评估](https://github.com/qq3505671095-coder/incrementlab)
- [作品集入口页](https://qq3505671095-coder.github.io/portfolio/)

## 数据来源与限制

- Valve Steam Web API（官方）；SteamCharts（第三方历史背景）；仅作个人作品集演示，不代表 Valve 官方口径。
- 完整注意事项见 `HANDOFF.md` 与看板“公告与方法”。

---
作者：林存哲 · 上海对外经贸大学 · 2026
