# GamePulse 项目交接

更新时间：2026-12-23（北京时间）

> 接手先看这一页，再进 `README.md`。当前状态是：已公开上线、已有真实数据和一次成功的 GitHub Actions 自动刷新，简历已同步。

> 求职相关的个人总交接放在本地桌面，不放入这个公开仓库。

## 0. 2026-12-23 升级记录（本轮，接手先读）

- **游戏扩到 6 款**：在 CS2（730）、Dota 2（570）、Apex（1172470）基础上新增 PUBG: BATTLEGROUNDS（578080）、Rust（252490）、Warframe（230410）；三款新游戏已验证 Valve 的在线/公告/周榜接口并完成 SteamCharts 月度历史首次导入。
- **观察期规则**：累计不足 14 个每日快照时，看板只显示“观察中 X/14 天”，不计算趋势；满 14 天后自动计算最近 7 日均值 vs 此前最多 28 天基线、比值与 z-score（|z|≥2 标记异常波动）。当前快照：CS2/Dota/Apex 2 天，三款新游戏 1 天，全部仍在观察期。
- **公告分类**：`gamepulse/collect.py` 的 `classify_news()` 用标题优先的关键词规则分为 版本更新/活动/赛事/补偿/维护/反作弊/其他，并在看板汇总最近 30 天信号。
- **公告前后初筛**：`gamepulse/analyze.py` 的 `build_event_study()` 在快照满 14 天后，对版本/活动/赛事公告比较公告前后各 3 个自然日快照均值；当前只显示“观察中”，不编结果。
- **看板重做**：`gamepulse/web/` 为原生 HTML/CSS/JS 模板，`report.py` 复制到 `docs/` 并写 `docs/data.json`；三页：总览 / 游戏 / 公告与方法；新增数据质量检查、数据字典、本周周报（`reports/weekly_<ISO周>.md` 与 `docs/weekly.md`）。
- **SQL**：`sql/01_views.sql`、`sql/02_queries.sql` 与 `gamepulse/sql.py`；`python -m gamepulse sql` 运行 10 条查询并写 `reports/sql_checks.json`。
- **测试**：`tests/test_upgrade.py` 覆盖分类、观察期、事件初筛与决策首屏契约，合计 12 个测试全过；`.github/workflows/update.yml` 在更新后先跑 SQL 再跑测试，并提交 `README.md`。
- **README / 决策文档**：`report.py:build_readme()` 生成公开首页，聚焦“是什么/不是什么、当前证据、规则、复现与边界”；决策简报见 `DECISION_BRIEF.md`，术语见 `GLOSSARY.md`，14 天门槛取舍见 `docs/adr/0001-observation-window-gate.md`。简历、演示稿与 10 问移到本地 `CAREER_PREP.md`（已 gitignore），不再进入公开 README。
- **视觉重做**：首屏改为“现在能说游戏热度在变吗？”决策简报，动态显示观察期、快照数与新鲜度；2026-12-23 二次升级为应用顶栏 + 侧边 Explorer + 分析上下文，移动端横向视图导航，加入 `Ctrl/Cmd+K` 快速跳转。`docs/index.html`、`docs/assets/workbench.css` 与 `workbench.js` 为当前静态工作区；`report.py` 只复制模板 `index.html` 与 `style.css` / `app.js`，不再用旧 `brief.css` 覆盖工作区。
- **数据搜索与自动刷新**：`gamepulse/search_index.py` 在每次 `report` 时根据 `docs/data.json` 重建 `docs/data/search-index.json`（6 款游戏、公告、指标口径与专题，共 97 条）；主界面常驻数据探索区，顶栏与 `Ctrl/Cmd+K` 聚焦该区域，可搜游戏、公告与观察期规则并带入游戏/公告筛选。项目独立维护索引，公开界面不链接其他项目、作品集入口或 `DECISION_BRIEF.md`。
- 2026-12-24 独立化收尾：顶栏移除 `Project / GamePulse` 外壳；项目作为独立数据产品维护，不设作品集总入口或跨项目链接。
- **注意**：早期 3 款游戏前两条快照的采集时刻不同（15:14 UTC vs 12:18 UTC），看板里“较上次快照”只展示差值，不当作日环比；观察期基线会随每日 00:15 UTC 快照逐步稳定。

## 1. 一句话状态

**GamePulse · Steam 游戏热度与版本动态雷达** 是一个独立的公开数据监测项目：用 Python 采集 Valve Steam 官方在线人数、周榜和开发者公告，结合 SteamCharts 首次导入的历史月度数据，写入 SQLite，并自动生成静态 HTML 看板与中文报告。

- GitHub 仓库：https://github.com/qq3505671095-coder/gamepulse
- 在线看板：https://qq3505671095-coder.github.io/gamepulse/
- 本地目录：`D:\codex\gamepulse`
- GitHub 账号：`qq3505671095-coder`
- 默认分支：`main`
- Pages 来源：`main` 分支 `/docs` 目录
- 自动更新：`.github/workflows/update.yml`，每天 UTC 00:15（北京时间 08:15）运行

## 2. 已验证的事实

- 跟踪 3 款游戏：Counter-Strike 2（730）、Dota 2（570）、Apex Legends（1172470）
- 2026-12-23 交接时：官方在线快照 6 条（3 款 × 2 个日期）、官方公告 45 条、SteamCharts 月度统计 422 条
- 当前 `status` 可见：最新快照日期 `2026-12-23`，CS2 / Dota 2 / Apex 均能读取到最新官方在线人数
- `python -m unittest discover -s tests -v`：4 个单元测试通过
- `python -m gamepulse update`：本地成功
- `Refresh GamePulse` GitHub Actions：手动触发成功，自动提交 `bc810d8`
- GitHub Pages build：成功；线上 URL 返回 HTTP 200，页面标题与生成时间已核对
- `docs/screenshot.png` 为实际渲染截图，已检查版式

## 3. 当前目录与关键文件

```text
D:\codex\gamepulse\
  README.md                       项目说明、面试问题和简历写法
  HANDOFF.md                      本交接文档
  config.json                     游戏列表、请求间隔、新闻源等
  requirements.txt                requests / pandas / lxml
  gamepulse/
    collect.py                    Valve 官方接口 + SteamCharts 首次导入
    analyze.py                    汇总卡、观察文案、更新信号计数
    report.py                     Markdown / 静态 HTML 报告与 SVG 图
    db.py                         SQLite schema / 连接
    paths.py                      路径和配置读取
    __main__.py                   CLI：init / update / report / status
  data/gamepulse.db               被 git 跟踪的 SQLite 数据（约 184KB）
  reports/latest.md               最新中文报告
  docs/index.html                 GitHub Pages 看板
  docs/report.md                  看板同页的文字版
  docs/data.json                  看板原始 JSON
  docs/screenshot.png             README 和展示用截图
  .github/workflows/update.yml    每日刷新 workflow
  tests/test_analyze.py           4 个核心逻辑单测
```

## 4. 运行与维护

本地从干净环境开始：

```powershell
cd D:\codex\gamepulse
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m gamepulse status
python -m gamepulse report
```

日常更新：

```powershell
python -m gamepulse update
```

命令差异：

- `status`：只读当前 SQLite 并打印摘要，不抓网、不写库
- `report`：从现有 SQLite 重建 `reports/latest.md` / `docs/*`，不抓网、不写库（最多执行无副作用的 schema 检查）
- `update`：抓 Valve 官方在线 / 周榜 / 公告，写 SQLite，再重建报告
- `init`：**初始化专用**，会重新抓 SteamCharts 历史月度数据并写库；日常不要拿它替代 `update`

推送：

```powershell
git -c http.version=HTTP/1.1 push origin main
```

当前这台机器通过 Git Credential Manager 保存了 GitHub 授权；默认 HTTPS 推送曾出现连接重置，`-c http.version=HTTP/1.1` 后成功。授权丢失时重新运行：

```powershell
git credential-manager github login --device --no-ui
```

不要把 token、密码或 `.git-credentials` 写进仓库。

## 5. 数据口径与已知限制

- Valve `GetNumberOfCurrentPlayers` 是**时间点快照**，不是 DAU，也不包含非 Steam 平台。
- 当前 workflow 在北京时间早上约 08:15 运行；这个时点的在线人数通常低于晚间峰值。报告里的“当前在线 vs 近 30 日均值”只能做方向性参考，不能直接当成流失结论。
- SteamCharts 是第三方公开统计，仅用于首次导入历史月度均值和峰值，不是 Valve 官方口径。`init` 会刷新它，`update` 不会。
- `news` 只保留 `feedlabel == Community Announcements` 的开发者/官方社区公告；仍可能包含 Valve 转载的非英文帖子，但已过滤 PlayGround.ru、PC Gamer 等外部媒体源。
- `UPDATE_PATTERN` 只是标题/摘要关键词初筛，可能误报或漏报；不可把“更新信号”当成因果结论。
- 官方周榜只包含进入 Steam 周榜 Top 100 的游戏；没出现不代表热度低。
- Steam 商店评论 API 在当前环境返回 HTML 而非 JSON，因此项目尚未做评论情感分析；不要绕过反爬。
- 项目没有 license 文件；使用或再分发前请确认 Valve / SteamCharts 数据条款。

## 6. GitHub Actions 与 Pages

- workflow：`.github/workflows/update.yml`
- 触发：每天 UTC 00:15 + `workflow_dispatch` 手动触发
- 权限：workflow 顶部声明 `permissions: contents: write`
- 步骤：安装依赖 → `python -m gamepulse update` → 把 `data/gamepulse.db`、`docs/`、`reports/` 的变化提交并推回 `main`
- Pages：Settings → Pages → `main` / `/docs`
- 线上页面一旦显示新 `生成时间`，说明 Actions 的 commit 已经触发 Pages build
- `.github/workflows` 文件所在 commit：`7c8dcff`；自动刷新 commit：`bc810d8`；README 链接更新：`da8e69a`

**注意**：如果长时间不登录 GitHub，定时 workflow 可能被 GitHub 自动暂停；接手时先在 Actions 里点一次 `Run workflow`。

## 7. 已知坑与修复记录

1. **`status` 曾经会脏数据库**：旧版 `command_status` 调用 `ensure_games()` 做 upsert，即使数据没变也会重写 SQLite 文件。2026-12-23 已改为 `init_schema()`，修复在 `gamepulse/__main__.py`；`report` 同样不写业务数据。交接后运行 `git status` 应只有手改代码/文档的变化。
2. **Git HTTPS 连接重置**：使用 `git -c http.version=HTTP/1.1 push`；这是本机当前最稳的方式。
3. **GitHub REST 未认证请求限流**：在脚本里调用 API 时用 GCM 凭据（`git credential fill`）取 token，只放进程内存，不要落盘或打印。
4. **Steam News 含第三方媒体**：采集时显式过滤 `Community Announcements`，再删除库里历史非目标 feed。
5. **早晚在线人数差距很大**：不要把中午/早上的官方快照和近 30 日全天均值差异写成“热度下降”；下一步应累计同一时刻的 7 日、28 日快照。
6. **`.tmp_preview_profile` 等临时目录**：已在 `.gitignore` 中用 `.tmp_*/` 排除；不要把这些目录提交到仓库。

## 8. 与简历 / 求职系统的关联

- 三份 BOSS 通用简历已更新（2026-12-23 15:09，北京时间）：
  - `D:\dsh3\简历指导\66_简历_林存哲_游戏电竞运营_BOSS通用.pdf`
  - `D:\dsh3\简历指导\67_简历_林存哲_数据分析_BOSS通用.pdf`
  - `D:\dsh3\简历指导\68_简历_林存哲_体育内容运营_BOSS通用.pdf`
- 三份都把原来的 CS2 课程论文项目位替换为 GamePulse，保留了真实实习/调研项目位；重新生成后均 1 页。
- BOSS 附件接口核对为 `3/3`，三份文件均在页面 DOM 中；没有投递任何新岗位。
- 生成脚本：`D:\codex\job_auto\build_boss_resumes.js`（`projectGamepulse` 常量）
- 上传脚本：`D:\codex\job_auto\boss_bridge\cmd_upload_three_resumes.js`
- BOSS 通用招呼语已设置为不绑定岗位的版本；详见 `C:\Users\lll\Desktop\游戏实习投递_项目交接文档.md` 第 9.5 节。

如果之后修改了项目 URL 或想调整简历用词，先更新 `build_boss_resumes.js`，重新生成三份 PDF，再用上传脚本替换 BOSS 附件；不要手工只改其中一份。

## 9. 下次接手先做什么

1. `git pull --ff-only origin main`，看 `git log -3` 是否出现新的 `chore: refresh GamePulse data`。
2. 打开线上看板，确认 HTTP 200 且 `生成时间` 是最近一次 workflow 的时间。
3. 在 Actions 里检查 `Refresh GamePulse` 最近一次是否 success；若暂停，手动 Run workflow。
4. 连续观察至少 7 天，并每天记一条真实变化（当前在线 / 周榜 / 公告信号）。
5. 亲自做一个增量，并写进 README 和 commit message：
   - 加第 4 款游戏；
   - 加 7 日均值 vs 28 日基线；
   - 给公告做版本 / 活动 / 赛事 / 反作弊分类；
   - 如果以后拿到允许的评论数据，再做情感与主题分析。
6. 每次改 UI 后重新生成 `docs/screenshot.png`；每次改数据口径后同步改 README 和本文件。

## 10. 交接验收标准

- `python -m unittest discover -s tests -v` 通过
- `python -m gamepulse status` 不修改 `data/gamepulse.db`
- `python -m gamepulse update` 能成功采集 3 款游戏并重建报告
- 线上看板返回 HTTP 200，且没有显示旧生成时间
- GitHub Actions 最近一次刷新为 success
- `git status` 在工作区干净（`.tmp_*` 等本地临时目录除外）
- BOSS 附件仍为 3 份最新版，简历里能看到 GamePulse 地址
