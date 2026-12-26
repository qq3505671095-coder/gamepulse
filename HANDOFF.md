# GamePulse 项目交接

更新时间：2026-12-25（UTC）

## 当前状态

- 在线工作台：https://qq3505671095-coder.github.io/gamepulse/ （`main` / `docs`）
- 仓库：https://github.com/qq3505671095-coder/gamepulse
- 本地：`D:\codex\gamepulse`
- 定位：**Steam 竞品运营动态台**。以 24 款游戏 / 5 条赛道的官方公告归档与版本节奏为当下可用的主体；在线采样降级为游戏档案里的采样日志，未满 14 天只记录，不输出趋势结论。
- 数据：Valve Steam Web API（官方）+ SteamCharts（第三方月度背景）；GitHub Actions 每日 UTC 00:15（北京时间 08:15）自动刷新。

## 当前数据状态（2026-12-25 基准）

- 游戏池：**24 款 / 5 条赛道**：竞技射击（CS2、Apex、PUBG、R6S、Helldivers 2）、MOBA/竞技动作（Dota 2、Marvel Rivals、Naraka、Rocket League、Brawlhalla）、MMO/刷宝（Warframe、Destiny 2、PoE 2、Lost Ark、MH Wilds）、生存建造（Rust、Valheim、Palworld、7DTD、Project Zomboid）、合作/长线独立（DRG、Sea of Thieves、Dead by Daylight、Stardew Valley）。
- 公告归档：**13,657 条** Community Announcements，最早 `2012-06-01`，最新 `2026-12-24`；近 30 天 159 条、近 90 天 409 条、近 12 个月 1,633 条。
- 在线采样：**39 条**时间点快照；24/24 款仍在观察期，单款最多 4 天；SteamCharts 月度背景 24 款均已有数据。
- 数据质量：11 项检查全 PASS；SQL 12 条查询通过（含 `track_news_coverage`、`news_items_by_month_last_12`）。

## 当前工具形态

- **动态流（首屏）**：左侧时间（7 天 / 30 天 / 90 天 / 12 个月 / 全部）、赛道、游戏、公告类型与关键词筛选；右侧选中的公告正文、Steam 原文链接、该游戏节奏上下文；支持分页加载与当前筛选 CSV 导出。
- **游戏档案**：按 5 条赛道列出 24 款游戏；档案含近 30 / 90 / 365 天公告数、近 90 天类型分布、近 12 个月月度公告、近 90 天版本更新数、最近更新、更新间隔中位数、SteamCharts 12 个月背景、官方周榜、采样日志与观察期；可勾选一款或多款导出 Markdown 竞品动态简报。
- **数据与规则**：数据质量表、公告分类/节奏/采样规则、字段口径、来源与局限。
- 页脚只保留本项目的周报/文字报告/源码链接；无跨项目入口、无全局命令面板。

## 数据管道与回填

- `gamepulse/collect.py`：
  - `GetNewsForApp` 增加 `feeds=steam_community_announcements`，`maxlength=700`；`init` / `backfill` 使用 `news_backfill_count=5000` 取回各游戏全量历史，`update` 仅用 `news_count=20` 抓最新 20 条 upsert。
  - 公告正文经 `clean_html` 清洗 HTML、BBCode 与 `{STEAM_CLAN_IMAGE}` token；`classify_news` 为标题优先、正文前 300 字回退的关键词规则。
  - `collect_steamcharts_history` 为 24 款导入 12 个月以上月度数据；当前无报错。
- `gamepulse/analyze.py`：
  - `build_news_archive` 生成 `news-index`（不含正文）与按游戏的正文分片；`compute_cadence` 计算近 30/90/365 天、类型计数、近 12 个月月度计数、版本更新间隔中位数（至少 3 个间隔）。
  - `build_dashboard` 保留旧 `data.json` 字段并新增 `track`、`cadence`、`tracks`、`cadence_reference_date` 等增量字段；`stats.news_items` 为公告归档总量。
  - `compute_observation` / `build_event_study` / 14 天门槛保持原逻辑。
- `gamepulse/report.py` 输出 `docs/index.html`、`docs/assets/monitor.*`、`docs/data.json`、`docs/data/news-index.json`、`docs/data/news/<slug>.json`、`README.md`、`reports/latest.md`、`reports/weekly_<ISO周>.md`、`docs/report.md`、`docs/weekly.md`。
- 前端 `gamepulse/web/assets/monitor.js` 首页并行加载 `data.json` + `data/news-index.json`，点击公告时按游戏懒加载 `data/news/<slug>.json`。

## 模板与自动刷新

- 模板源：`gamepulse/web/index.html`、`gamepulse/web/assets/monitor.css`、`gamepulse/web/assets/monitor.js`。
- `python -m gamepulse report` / `update` 会把模板复制到 `docs/index.html` 与 `docs/assets/`；改页面要改 `web/` 再跑 report。
- `.github/workflows/update.yml` 每日运行 `update` → `sql` → `unittest`，然后提交 `data/`、`docs/`、`reports/`、`README.md`。扩池首次回填需本地/手动跑 `backfill` 或 `init`。

## 常用命令

```powershell
cd D:\codex\gamepulse
py -3 -m gamepulse backfill   # 首次/扩池：24 款历史公告 + SteamCharts 月度背景 + 官方采样 + 工作台
py -3 -m gamepulse update     # 日常：最新在线/周榜/20 条公告 + 重建工作台
py -3 -m gamepulse report     # 只从 SQLite 重建工作台与报告
py -3 -m gamepulse sql        # 12 条 SQL 指标视图与校验
py -3 -m unittest discover -s tests -v
# 本地预览：在 docs 目录运行 py -3 -m http.server 8821 --bind 127.0.0.1
```

## 关键约束与已知坑

- **不要把观察期内的采样画成趋势线**：页面已移除 `snapshotChart` / sparkline；在线只做采样日志。`observation.ready` 在满 14 个快照前必须保持 false，不要补造趋势/异常/事件结论。
- 当前在线是每天 08:15 北京时间的时间点快照，不是 DAU；不同日期采集时刻不同，不能算日环比。SteamCharts 是第三方背景，官方周榜只代表是否进入周榜。
- 公告类型是关键词规则（补偿 > 反作弊 > 维护 > 赛事 > 版本更新 > 活动 > 其他），会有误判；页面上必须保留原文链接与口径提醒。24 款为编辑样本，不是 Steam 全市场。
- 公告分片：`docs/data/news-shards/manifest.json` + `recent.json`（近 90 天，约 195 KB）+ `<year>.json`（15 个按年分片，按需懒加载）；旧 `news-index.json` 已移除。每条公告含 `matched_source`（`title` / `body_300` / `none`）与 `matched_term`。
- `.github/workflows/update.yml` 改为双槽定时（`00:15` + `06:15 UTC`，当天 24 款快照已齐时自动跳过）+ `git pull --rebase` + `permissions: contents: write, issues: write`，失败或超 26 小时未成功时用内置 `GITHUB_TOKEN` 自动开/评论单条告警 Issue。
- DB 资产外置（已切流）：`gamepulse/release_db.py` 打包 `gamepulse.db.gz` + SHA256 至 GitHub Release 固定 tag `data-latest`（2026-12-26 已完成首次上传与 SHA256 校验，当前为 12/26 快照 3.41 MB gzip）；`data/gamepulse.db` 已从 `main` 移出并写入 `.gitignore`（不改写历史）。`update.yml` 与 `verify.yml` 自动从 `data-latest` 下载并校验 SHA256；本地复现可用 `gh release download data-latest` 后再 `py -3 -m gamepulse.release_db unpack`。详见 `docs/adr/0004-sharded-news-and-github-release-db.md`。
- 依赖 `pandas` / `requests` 的 SteamCharts 抓取只在 `init` / `backfill` 时运行；日常 `update` 不抓 SteamCharts。
