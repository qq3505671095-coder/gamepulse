# GamePulse 项目交接

更新时间：2026-12-25（北京时间）

## 当前状态

- 在线监测台：https://qq3505671095-coder.github.io/gamepulse/ （`main` / `docs`）
- 仓库：https://github.com/qq3505671095-coder/gamepulse
- 本地：`D:\codex\gamepulse`
- 定位：6 款 Steam 游戏的公开信号监测台。记录官方时间点在线、周榜与公告；未满 14 天观察期只展示采集记录和进度，不输出趋势/异常/公告效应结论。
- 数据：Valve Steam Web API（官方）+ SteamCharts（第三方历史背景）；自动刷新每天 UTC 00:15（北京时间 08:15）。

## 当前数据状态

- 截至 2026-12-25：6 款游戏、21 条官方快照、85 条公告；6/6 仍在观察期。
- CS2 / Dota 2 / Apex 各 4 天；PUBG / Rust / Warframe 各 3 天；观察门槛 14 天。
- 当前在线是时间点快照，不是 DAU；不同日期采集时刻不同（如 12-22 15:38、12-23 14:08、12-24 06:03、12-25 05:58 UTC），所以“较上次采集”不是日环比。
- 公告分类是标题优先的关键词规则（版本更新/活动/赛事/补偿/维护/反作弊/其他），不是事件因果。

## 当前工具形态

- **今日监测**：顶部监测带（游戏/快照/公告/观察中数量）+ 6 个游戏观察卡（当前在线、观察进度、迷你采集线）+ 当前游戏读数、采集记录曲线、观察期卡片、公告信号与本周简报。
- **游戏档案**：6 款游戏对比表、选中游戏的 SteamCharts 12 个月背景曲线、当前快照/周榜/公告计数档案。
- **公告**：按游戏、分类、关键词过滤 85 条官方公告；支持加载更多。
- **规则与数据**：数据质量 7 项检查、字段口径、观察期规则、来源与限制。

## 模板与自动刷新

- 页面模板源在 `gamepulse/web/index.html`、`gamepulse/web/assets/monitor.css`、`gamepulse/web/assets/monitor.js`。
- `python -m gamepulse report` / `update` 会把模板复制到 `docs/index.html` 和 `docs/assets/monitor.*`；不要把 `docs/` 当作唯一源文件直接改，否则自动刷新会覆盖。
- `.github/workflows/update.yml` 每日自动采集、跑 SQL、跑测试并提交 `data/`、`docs/`、`reports/`、`README.md`。
- `docs/data.json` 是页面唯一数据入口；`reports/latest.md`、`docs/weekly.md` 为文字报告。

## 常用命令

```powershell
cd D:\codex\gamepulse
py -3 -m gamepulse init      # 首次：SteamCharts 月度历史 + 官方数据 + 监测台
py -3 -m gamepulse update    # 日常：抓官方数据 + 重建监测台、周报
py -3 -m gamepulse report    # 只重建监测台与报告
py -3 -m gamepulse sql       # 运行 SQL 指标视图与校验
py -3 -m unittest discover -s tests -v
```

## 已知坑

- 观察期未满 14 天，不要改写 `observation.ready`、`event_study.ready` 或补造趋势/异常/事件结论；每天 Actions 自然补齐。
- 快照时间是采集时刻，不是日终；跨日期采集时刻不同，不能把 `latest_change_pct` 写成“日环比”。
- 当前在线不是 DAU；SteamCharts 近 30 日均值只作方向性背景，不能做严格同比。
- 旧 `DECISION_BRIEF.md`、`search-index.json`、`gamepulse/search_index.py`、`workbench.css/js`、`style.css`、`app.js`、`brief.css` 已删除；不要重新引入全局命令面板或跨项目入口。
- 页面通过 `fetch("data.json")` 读取数据，本地需 HTTP 服务器（如 `py -3 -m http.server 8823 --bind 127.0.0.1` 在 `docs` 目录）。
