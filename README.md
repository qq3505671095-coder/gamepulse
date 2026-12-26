# GamePulse · Steam 竞品运营动态台

> 跟踪 5 条赛道、24 款 Steam 游戏的官方公告与版本节奏，附 SteamCharts 月度背景和每日时间点在线采样日志。

- 在线工作台：https://qq3505671095-coder.github.io/gamepulse/
- 代码仓库：https://github.com/qq3505671095-coder/gamepulse
- 术语与边界：[GLOSSARY.md](GLOSSARY.md)

## 30 秒看懂

GamePulse 是游戏运营 / 社区 / 市场团队用的竞品动态工作台。它把 Valve 官方公告按 24 款游戏、5 条赛道整理成可搜索的动态流，按关键词规则标出公告类型并计算近 30 / 90 / 365 天节奏；在游戏档案里给出每款游戏的更新频率、最近更新时间、SteamCharts 月度背景、官方周榜与采样日志。

它**不是** Steam 全市场榜单、DAU 面板或公告因果效应评估。当前在线是每日一个时间点快照；每款游戏累计满 14 个快照前只显示“观察中”，不输出趋势结论。

## 当前数据（2026-12-26）

- **游戏池**：24 款 / 5 条赛道（竞技射击、MOBA/竞技动作、MMO/刷宝、生存建造、合作/长线独立）。每个 app_id 都通过官方接口验证。
- **公告归档**：13,657 条官方 Community Announcements，最早 2012-06-01，最新 2026-12-24；近 30 天 155 条、近 90 天 406 条。
- **在线采样**：63 条时间点快照，24/24 款仍在 14 天观察期，单款最多累计 5 天。

![GamePulse Steam 竞品运营动态台截图](docs/screenshot.png)

## 工作台

- **动态流**：左侧筛选（时间 / 赛道 / 游戏 / 公告类型 / 关键词）+ 结果列表，右侧公告正文与该游戏节奏上下文；支持分页加载、当前筛选导出 CSV。
- **游戏档案**：24 款游戏按赛道分组；档案展示近 30 / 90 / 365 天公告数、近 90 天版本更新数、最近更新、更新间隔中位数、90 天类型分布、近 12 个月月度公告、SteamCharts 12 个月背景、官方周榜和采样日志；可勾选一款或多款游戏导出 Markdown 竞品动态简报。
- **数据与规则**：数据质量检查、字段口径、公告分类规则、观察期规则、来源与限制。

## 口径与判断规则

- **公告分类**：标题优先、正文前 300 字回退的关键词规则，分为版本更新 / 活动 / 赛事 / 补偿 / 维护 / 反作弊 / 其他；只是复核线索，不等于 Valve 官方分类。
- **节奏指标**：近 30 / 90 / 365 天按发布日期计数；更新间隔为近 12 个月相邻“版本更新”公告间隔的中位数，至少 3 个间隔才计算。
- **观察期**：每款游戏累计满 14 个每日快照后才启用 7 日均值 vs 此前最多 28 天基线、z-score 与 公告前后各 3 个自然日初筛；满 14 天前只显示采样日志。
- **在线口径**：当前在线是每日 08:15（北京时间）一个时间点，不是 DAU，也不能把不同采集时刻的差值当日环比。
- **第三方背景**：SteamCharts 月度均值/峰值仅作历史背景；官方周榜（GetMostPlayedGames）只表示是否进入周榜。

## 数据来源与回填

- **Valve Steam Web API**：GetNumberOfCurrentPlayers（时间点在线）、GetNewsForApp（Community Announcements）、GetMostPlayedGames（官方周榜）。公告首次回填使用 `count=5000` 取回各游戏全量社区公告，之后每日只抓最新 20 条做 upsert 更新。
- **SteamCharts**：首次导入 12 个月月度均值/峰值（第三方公开页面，仅作背景）。
- 原始数据通过 SQLite 幂等存储；GitHub Actions 每日 08:15 刷新，写入 `data/gamepulse.db`、`docs/` 与报告。

## 快速开始

```powershell
cd D:\codex\gamepulse
py -3 -m pip install -r requirements.txt
py -3 -m gamepulse backfill   # 首次/扩池：24 款全部历史公告 + SteamCharts 月度背景 + 采样 + 工作台
py -3 -m gamepulse update     # 日常：抓最新在线/周榜/公告 + 重建工作台
py -3 -m gamepulse report     # 只从 SQLite 重建工作台与报告
py -3 -m gamepulse sql        # 运行 SQL 指标视图与校验查询
py -3 -m unittest discover -s tests -v
```

## 目录

```text
gamepulse/
├─ config.json             # 24 款游戏（含 5 条赛道）、观察期参数、回填条数
├─ gamepulse/
│  ├─ collect.py           # Valve API 采集、公告清洗与关键词分类
│  ├─ analyze.py           # 公告归档、节奏指标、观察期、事件初筛与质量检查
│  ├─ report.py            # 工作台 JSON、公告归档分片、周报与 README
│  ├─ web/                 # 原生 HTML/CSS/JS 工作台模板
│  └─ sql.py               # SQLite 指标视图与校验查询
├─ sql/                    # 01_views.sql / 02_queries.sql
├─ data/gamepulse.db       # SQLite（games / monthly_stats / player_snapshots / news / rankings）
├─ docs/                   # GitHub Pages（index.html / data.json / data/news*.json / assets / 报告）
├─ reports/                # latest.md + weekly_<ISO周>.md + sql_checks.json
└─ tests/
```

## 决策与术语

- [GLOSSARY.md](GLOSSARY.md)：公告、公告类型、节奏指标、观察期、采样日志、官方周榜等术语。
- [docs/adr/0001-observation-window-gate.md](docs/adr/0001-observation-window-gate.md)：观察期门槛。
- [docs/adr/0002-monitor-first-operations-workbench.md](docs/adr/0002-monitor-first-operations-workbench.md)：监测台口径历史决策。
- [docs/adr/0003-announcement-first-competitor-workbench.md](docs/adr/0003-announcement-first-competitor-workbench.md)：从“6 款在线监测台”转为 24 款公告优先的竞品运营动态台。

## 边界与限制

- 24 款游戏是按赛道挑选的编辑样本，不是 Steam 全市场；未入样不代表热度低。
- 公告分类是关键词规则，存在漏判/误判；公告数量与节奏不等于玩家活跃、收入或版本质量。
- 在线快照不是 DAU；观察期未满 14 天不输出趋势、异常或事件结论；事件初筛不控制周末与叠加活动。
- SteamCharts 月度数据是第三方统计，仅作背景。
- 非 Valve 官方产品；数据来自公开接口，展示仅作独立研究。

---
作者：林存哲 · 上海对外经贸大学 · 2026
