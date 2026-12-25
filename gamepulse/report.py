from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .analyze import fmt_number, fmt_pct
from .paths import DOCS_DIR, REPORTS_DIR, ensure_dirs

WEB_DIR = Path(__file__).resolve().parent / "web"
ROOT = Path(__file__).resolve().parent.parent


def _date_label(value: str | None) -> str:
    if not value:
        return "—"
    return str(value)[:10]


def _polyline_points(history: list[dict], field: str) -> str:
    if not history:
        return ""
    width, height = 720, 230
    left, right, top, bottom = 56, 16, 16, 34
    max_value = max(
        max(float(item.get("peak_players") or 0), float(item.get("avg_players") or 0))
        for item in history
    )
    max_value = max(max_value * 1.08, 1)
    count = len(history)
    points = []
    for index, item in enumerate(history):
        value = float(item.get(field) or 0)
        x = left if count == 1 else left + (width - left - right) * index / (count - 1)
        y = height - bottom - (height - top - bottom) * value / max_value
        points.append(f"{x:.1f},{y:.1f}")
    return " ".join(points)


def render_chart(history: list[dict]) -> str:
    """Small monthly-history SVG retained for report helpers and tests."""
    if len(history) < 2:
        return '<div class="empty-chart">还需要至少两次快照，趋势图才会出现。</div>'
    width, height = 720, 230
    left, right, top, bottom = 56, 16, 16, 34
    avg_points = _polyline_points(history, "avg_players")
    peak_points = _polyline_points(history, "peak_players")
    labels = []
    for index in sorted({0, len(history) // 2, len(history) - 1}):
        item = history[index]
        x = left + (width - left - right) * index / (len(history) - 1)
        labels.append(
            f'<text x="{x:.1f}" y="{height - 10}" text-anchor="middle" class="axis-label">'
            f"{_date_label(item.get('period_date') or item.get('period'))}</text>"
        )
    return (
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="月度平均与峰值在线趋势">'
        f'<polyline points="{avg_points}" fill="none" stroke="#2b7780" stroke-width="2"/>'
        f'<polyline points="{peak_points}" fill="none" stroke="#c08a2d" stroke-width="2"/>'
        f"{''.join(labels)}</svg>"
    )


def build_markdown(data: dict[str, Any]) -> str:
    stats = data["stats"]
    lines = [
        "# GamePulse · Steam 竞品运营动态台",
        "",
        f"> 生成时间：{data['generated_at']}（UTC） · 数据基准：{data['cadence_reference_date']} · "
        f"{stats['games']} 款游戏 / {stats['tracks']} 条赛道 / {fmt_number(stats['news_items'])} 条官方公告",
        "",
        "## 运营上能做什么",
        "",
        f"- 在动态流中按赛道、游戏、公告类型、时间范围与关键词检索 {stats['games']} 款竞品的官方公告，"
        "右侧查看正文与该游戏的节奏上下文；当前筛选可导出 CSV。",
        "- 在游戏档案中查看每款游戏近 30 / 90 / 365 天公告与版本更新节奏、最近更新时间、"
        "更新间隔中位数、SteamCharts 月度背景与官方周榜；可勾选多款游戏导出 Markdown 竞品简报。",
        "- 在线采样作为独立的“采样日志”展示：未满 14 天只记录，不画跨时刻趋势线，也不输出异常结论。",
        "",
        "## 当前数据状态",
        "",
        f"- 游戏池：{stats['games']} 款，覆盖 {stats['tracks']} 条赛道（{'、'.join(data.get('tracks', []))}）。",
        f"- 官方公告：{fmt_number(stats['news_items'])} 条，最早 {stats.get('first_news_date') or '—'}，"
        f"最新 {stats.get('latest_news_date') or '—'}；近 30 天 {fmt_number(stats['news_last_30d'])} 条，"
        f"近 90 天 {fmt_number(stats['news_last_90d'])} 条，近 12 个月 {fmt_number(stats['news_last_12m'])} 条。",
        f"- 采样：{fmt_number(stats['official_snapshots'])} 条官方时间点快照；最新快照 {stats['latest_snapshot_date'] or '—'}；"
        f"{stats['games_observing']}/{stats['games']} 款仍在观察期，单款最多 {stats['tracked_days_max']} 天。",
        "",
        "## 24 款游戏节奏摘要",
        "",
        "| 游戏 | 赛道 | 近 30 天公告 | 近 90 天公告 | 近 12 个月 | 近 90 天版本更新 | 最近更新 | 更新间隔中位数 |",
        "|---|---|---:|---:|---:|---:|---|---:|",
    ]
    for game in data["games"]:
        cadence = game["cadence"]
        interval = (
            f"{cadence['update_interval_median_days']:.1f} 天（n={cadence['update_interval_n']}）"
            if cadence.get("update_interval_median_days") is not None
            else "间隔不足 3 个"
        )
        lines.append(
            f"| {game['short_name']} | {game['track']} | {cadence['last_30d']} | {cadence['last_90d']} | "
            f"{cadence['last_12m']} | {cadence['updates_90d']} | {cadence.get('last_update_at') or '—'} | {interval} |"
        )
    lines.extend(
        [
            "",
            "## 口径与判断规则",
            "",
            "- **公告类型**：标题优先、正文前 300 字回退的关键词规则，分为版本更新 / 活动 / 赛事 / 补偿 / 维护 / 反作弊 / 其他；"
            "是复核线索，不是 Valve 官方分类。",
            "- **节奏指标**：以最新快照日（cadence_reference_date）为基准；近 30 / 90 天、近 365 天按发布日期统计；"
            "更新间隔取近 12 个月“版本更新”公告的相邻间隔中位数，至少 3 个间隔才计算。",
            "- **在线采样**：当前在线是每天 08:15（北京时间）的时间点快照，不是 DAU。"
            "观察期未满 14 天只显示采样日志与进度；满 14 天后才启用 7 日均值 vs 基线、z-score 与公告前后初筛。",
            "- **官方周榜 / SteamCharts**：周榜只代表是否进入 Valve 官方最热榜；SteamCharts 是第三方月度背景，二者都不是热度评分。",
            "",
            "## 数据质量检查",
            "",
        ]
    )
    for item in data.get("data_quality", []):
        mark = "PASS" if item.get("ok") else "FAIL"
        lines.append(f"- [{mark}] {item['item']}：{item['value']}（期望：{item['expect']}）")
    lines.extend(["", "## 数据来源", ""])
    lines.extend(f"- {item}" for item in data.get("sources", []))
    lines.extend(["", "## 局限", ""])
    lines.extend(f"- {item}" for item in data.get("limitations", []))
    lines.append("")
    return "\n".join(lines)


def build_weekly_markdown(data: dict[str, Any]) -> str:
    iso = datetime.now(timezone.utc).isocalendar()
    label = f"{iso[0]}-W{iso[1]:02d}"
    stats = data["stats"]
    lines = [
        f"# GamePulse 竞品动态周报 · {label}",
        "",
        f"> 生成时间：{data['generated_at']}（UTC） · 数据基准：{data['cadence_reference_date']} · "
        f"{stats['games']} 款游戏 / {fmt_number(stats['news_items'])} 条官方公告",
        "",
        "## 本周怎么用这份简报",
        "",
        "- 先看各游戏近 30 / 90 天公告与版本更新节奏，再打开动态流按游戏和公告类型查看原文。",
        "- 标为“版本更新”的条目是关键词规则识别的补丁/更新公告；活动、赛事、补偿、维护、反作弊分别单独计数。",
        "- 在线人数处于 14 天观察期时只展示采样日志，不用单点快照证明版本效果。",
        "",
        "## 分游戏动态",
        "",
    ]
    for game in data["games"]:
        cadence = game["cadence"]
        recent = game.get("news", [])[:3]
        lines.extend(
            [
                f"### {game['short_name']} · {game['track']}",
                "",
                f"- 近 30 天公告 {cadence['last_30d']} 条；近 90 天 {cadence['last_90d']} 条；"
                f"近 12 个月 {cadence['last_12m']} 条；近 90 天版本更新 {cadence['updates_90d']} 条。",
                f"- 最近更新：{cadence.get('last_update_at') or '—'}；"
                f"更新间隔中位数：{cadence.get('update_interval_median_days') if cadence.get('update_interval_median_days') is not None else '间隔不足 3 个'}。",
                f"- 官方周榜：{game['ranking_text']}。观察期：{game['observation']['status_text']}。",
            ]
        )
        for item in recent:
            lines.append(
                f"- {_date_label(item.get('published_at'))} [{item['title']}]({item.get('url') or '#'}) "
                f"`{item.get('category') or '其他'}`"
            )
        lines.append("")
    lines.extend(
        [
            "## 口径与限制",
            "",
            "- 公告分类是关键词规则，存在漏判/误判；公告数量不是玩家热度或商业收益。",
            "- 当前在线快照不是 DAU；观察期未满 14 天不做趋势、异常或事件结论。",
            "- SteamCharts 月度背景仅作参考；24 款游戏为按赛道挑选的编辑样本。",
            "",
        ]
    )
    return "\n".join(lines)


def build_readme(data: dict[str, Any]) -> str:
    stats = data["stats"]
    track_names = "、".join(data.get("tracks", []))
    lines = [
        "# GamePulse · Steam 竞品运营动态台",
        "",
        "> 跟踪 5 条赛道、24 款 Steam 游戏的官方公告与版本节奏，附 SteamCharts 月度背景和每日时间点在线采样日志。",
        "",
        "- 在线工作台：https://qq3505671095-coder.github.io/gamepulse/",
        "- 代码仓库：https://github.com/qq3505671095-coder/gamepulse",
        "- 术语与边界：[GLOSSARY.md](GLOSSARY.md)",
        "",
        "## 30 秒看懂",
        "",
        "GamePulse 是游戏运营 / 社区 / 市场团队用的竞品动态工作台。它把 Valve 官方公告按 24 款游戏、5 条赛道"
        "整理成可搜索的动态流，按关键词规则标出公告类型并计算近 30 / 90 / 365 天节奏；"
        "在游戏档案里给出每款游戏的更新频率、最近更新时间、SteamCharts 月度背景、官方周榜与采样日志。",
        "",
        "它**不是** Steam 全市场榜单、DAU 面板或公告因果效应评估。当前在线是每日一个时间点快照；"
        "每款游戏累计满 14 个快照前只显示“观察中”，不输出趋势结论。",
        "",
        f"## 当前数据（{stats['latest_snapshot_date']}）",
        "",
        f"- **游戏池**：{stats['games']} 款 / {stats['tracks']} 条赛道（{track_names}）。每个 app_id 都通过官方接口验证。",
        f"- **公告归档**：{fmt_number(stats['news_items'])} 条官方 Community Announcements，"
        f"最早 {stats.get('first_news_date')}，最新 {stats.get('latest_news_date')}；"
        f"近 30 天 {fmt_number(stats['news_last_30d'])} 条、近 90 天 {fmt_number(stats['news_last_90d'])} 条。",
        f"- **在线采样**：{fmt_number(stats['official_snapshots'])} 条时间点快照，"
        f"{stats['games_observing']}/{stats['games']} 款仍在 14 天观察期，单款最多累计 {stats['tracked_days_max']} 天。",
        "",
        "![GamePulse Steam 竞品运营动态台截图](docs/screenshot.png)",
        "",
        "## 工作台",
        "",
        "- **动态流**：左侧筛选（时间 / 赛道 / 游戏 / 公告类型 / 关键词）+ 结果列表，右侧公告正文与该游戏节奏上下文；"
        "支持分页加载、当前筛选导出 CSV。",
        "- **游戏档案**：24 款游戏按赛道分组；档案展示近 30 / 90 / 365 天公告数、近 90 天版本更新数、"
        "最近更新、更新间隔中位数、90 天类型分布、近 12 个月月度公告、SteamCharts 12 个月背景、官方周榜和采样日志；"
        "可勾选一款或多款游戏导出 Markdown 竞品动态简报。",
        "- **数据与规则**：数据质量检查、字段口径、公告分类规则、观察期规则、来源与限制。",
        "",
        "## 口径与判断规则",
        "",
        "- **公告分类**：标题优先、正文前 300 字回退的关键词规则，分为版本更新 / 活动 / 赛事 / 补偿 / 维护 / 反作弊 / 其他；"
        "只是复核线索，不等于 Valve 官方分类。",
        "- **节奏指标**：近 30 / 90 / 365 天按发布日期计数；更新间隔为近 12 个月相邻“版本更新”公告间隔的中位数，"
        "至少 3 个间隔才计算。",
        "- **观察期**：每款游戏累计满 14 个每日快照后才启用 7 日均值 vs 此前最多 28 天基线、z-score 与 "
        "公告前后各 3 个自然日初筛；满 14 天前只显示采样日志。",
        "- **在线口径**：当前在线是每日 08:15（北京时间）一个时间点，不是 DAU，也不能把不同采集时刻的差值当日环比。",
        "- **第三方背景**：SteamCharts 月度均值/峰值仅作历史背景；官方周榜（GetMostPlayedGames）只表示是否进入周榜。",
        "",
        "## 数据来源与回填",
        "",
        "- **Valve Steam Web API**：GetNumberOfCurrentPlayers（时间点在线）、GetNewsForApp（Community Announcements）、"
        "GetMostPlayedGames（官方周榜）。公告首次回填使用 `count=5000` 取回各游戏全量社区公告，之后每日只抓最新 20 条做 upsert 更新。",
        "- **SteamCharts**：首次导入 12 个月月度均值/峰值（第三方公开页面，仅作背景）。",
        "- 原始数据通过 SQLite 幂等存储；GitHub Actions 每日 08:15 刷新，写入 `data/gamepulse.db`、`docs/` 与报告。",
        "",
        "## 快速开始",
        "",
        "```powershell",
        "cd D:\\codex\\gamepulse",
        "py -3 -m pip install -r requirements.txt",
        "py -3 -m gamepulse backfill   # 首次/扩池：24 款全部历史公告 + SteamCharts 月度背景 + 采样 + 工作台",
        "py -3 -m gamepulse update     # 日常：抓最新在线/周榜/公告 + 重建工作台",
        "py -3 -m gamepulse report     # 只从 SQLite 重建工作台与报告",
        "py -3 -m gamepulse sql        # 运行 SQL 指标视图与校验查询",
        "py -3 -m unittest discover -s tests -v",
        "```",
        "",
        "## 目录",
        "",
        "```text",
        "gamepulse/",
        "├─ config.json             # 24 款游戏（含 5 条赛道）、观察期参数、回填条数",
        "├─ gamepulse/",
        "│  ├─ collect.py           # Valve API 采集、公告清洗与关键词分类",
        "│  ├─ analyze.py           # 公告归档、节奏指标、观察期、事件初筛与质量检查",
        "│  ├─ report.py            # 工作台 JSON、公告归档分片、周报与 README",
        "│  ├─ web/                 # 原生 HTML/CSS/JS 工作台模板",
        "│  └─ sql.py               # SQLite 指标视图与校验查询",
        "├─ sql/                    # 01_views.sql / 02_queries.sql",
        "├─ data/gamepulse.db       # SQLite（games / monthly_stats / player_snapshots / news / rankings）",
        "├─ docs/                   # GitHub Pages（index.html / data.json / data/news*.json / assets / 报告）",
        "├─ reports/                # latest.md + weekly_<ISO周>.md + sql_checks.json",
        "└─ tests/",
        "```",
        "",
        "## 决策与术语",
        "",
        "- [GLOSSARY.md](GLOSSARY.md)：公告、公告类型、节奏指标、观察期、采样日志、官方周榜等术语。",
        "- [docs/adr/0001-observation-window-gate.md](docs/adr/0001-observation-window-gate.md)：观察期门槛。",
        "- [docs/adr/0002-monitor-first-operations-workbench.md](docs/adr/0002-monitor-first-operations-workbench.md)：监测台口径历史决策。",
        "- [docs/adr/0003-announcement-first-competitor-workbench.md](docs/adr/0003-announcement-first-competitor-workbench.md)："
        "从“6 款在线监测台”转为 24 款公告优先的竞品运营动态台。",
        "",
        "## 边界与限制",
        "",
        "- 24 款游戏是按赛道挑选的编辑样本，不是 Steam 全市场；未入样不代表热度低。",
        "- 公告分类是关键词规则，存在漏判/误判；公告数量与节奏不等于玩家活跃、收入或版本质量。",
        "- 在线快照不是 DAU；观察期未满 14 天不输出趋势、异常或事件结论；事件初筛不控制周末与叠加活动。",
        "- SteamCharts 月度数据是第三方统计，仅作背景。",
        "- 非 Valve 官方产品；数据来自公开接口，展示仅作独立研究。",
        "",
        "---",
        "作者：林存哲 · 上海对外经贸大学 · 2026",
        "",
    ]
    return "\n".join(lines)


def build_career_prep(data: dict[str, Any]) -> str:
    stats = data["stats"]
    return "\n".join(
        [
            "# GamePulse 面试准备材料",
            "",
            "> 本地材料，不进入公开仓库。",
            "",
            "## 简历写法（3 条）",
            "",
            f"- 把 Steam 公开数据做成 24 款游戏、5 条赛道的竞品运营动态台：全量回填并清洗 {stats['news_items']:,} 条官方公告，"
            "按关键词规则分类，提供公告搜索、节奏指标与 CSV / Markdown 简报导出。",
            "- 设计 14 天观察期门槛：在线快照未满 14 天只保留采样日志，不把不同时刻的点连成趋势线；"
            "满 14 天后才启用 7 日均值 vs 基线、z-score 与公告前后初筛。",
            "- 用 GitHub Actions 每日刷新 Valve 官方接口，SQLite 幂等入库、数据质量检查、SQL 视图与测试覆盖，"
            "静态工作台发布到 GitHub Pages。",
            "",
            "## 60–90 秒演示稿",
            "",
            "“GamePulse 是给游戏运营用的竞品动态台，不是又一个 Steam 排行榜。它跟踪 5 条赛道 24 款游戏，"
            "把 Valve 官方社区公告全量回填、清洗并按关键词规则分类，运营可以按时间、赛道、游戏、类型和关键词搜索，"
            "在档案里看版本更新节奏、SteamCharts 月度背景和采样日志，并导出简报。"
            "我特意把在线人数放在采样日志里：当前在线不是 DAU，只有累计满 14 个快照才启用趋势规则，"
            "因为之前 4 个不同时刻的快照连线看起来像暴跌，其实是采集时刻差异。”",
            "",
            "## 面试高频 10 问",
            "",
            "1. **为什么从 6 款扩到 24 款？** 单一品类样本无法支撑竞品情报；按 5 条赛道分层后可跨游戏比节奏，且逐个验证了 app_id 与公告量。",
            "2. **公告怎么拿全？** GetNewsForApp 使用 count=5000 回填；各游戏历史总量 75–1,450 条，daily 只抓最新 20 条 upsert。",
            "3. **公告分类可靠吗？** 标题优先、正文前 300 字回退的关键词规则；是复核线索，不是官方分类，所以页面给了原文链接和类型计数。",
            "4. **节奏指标怎么算？** 近 30/90/365 天按发布日期计数；更新间隔中位数只取近 12 个月“版本更新”公告，少于 3 个间隔不计算。",
            "5. **为什么当前在线不能算 DAU？** 它是每日 08:15 的单点观测，不知道一天内的去重用户；且不同日期采集时刻不同。",
            "6. **为什么采样日志不画折线？** 不同时刻的快照连线会把采样时刻差异误读成趋势；14 天门槛前只展示表格和进度。",
            "7. **14 天后能做什么？** 7 日均值 vs 剔除最近 7 天后的最多 28 天基线、比值、z-score（|z|≥2 标记）与公告前后 3 天初筛，都不是因果。",
            "8. **怎么保证每日管道可靠？** 固定请求间隔与重试、SQLite 主键 upsert、质量检查（24 款快照/公告归档/分类）、测试和 Actions 失败监控。",
            "9. **为什么不是 GitHub Pages 直接渲染数据库？** 预生成 JSON 分片发布，浏览器只加载索引与当前游戏的公告详情，静态托管无后端。",
            "10. **这个工具最有价值的判断？** 把“可检索的公告归档与节奏”作为立即可用的主体，把“在线趋势”留在观察期门槛之后，不把噪声写成洞察。",
            "",
        ]
    )


def write_outputs(data: dict[str, Any], archive: dict[str, Any] | None = None) -> dict[str, str]:
    ensure_dirs()
    markdown = build_markdown(data)
    weekly = build_weekly_markdown(data)
    readme = build_readme(data)
    (ROOT / "CAREER_PREP.md").write_text(build_career_prep(data), encoding="utf-8")

    iso = datetime.now(timezone.utc).isocalendar()
    week_label = f"{iso[0]}-W{iso[1]:02d}"
    markdown_path = REPORTS_DIR / "latest.md"
    weekly_path = REPORTS_DIR / f"weekly_{week_label}.md"
    for old_weekly in REPORTS_DIR.glob("weekly_*.md"):
        if old_weekly != weekly_path:
            old_weekly.unlink()

    html_path = DOCS_DIR / "index.html"
    docs_assets = DOCS_DIR / "assets"
    docs_assets.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(WEB_DIR / "index.html", html_path)
    shutil.copyfile(WEB_DIR / "assets" / "monitor.css", docs_assets / "monitor.css")
    shutil.copyfile(WEB_DIR / "assets" / "monitor.js", docs_assets / "monitor.js")
    markdown_path.write_text(markdown, encoding="utf-8")
    weekly_path.write_text(weekly, encoding="utf-8")
    (DOCS_DIR / "report.md").write_text(markdown, encoding="utf-8")
    (DOCS_DIR / "weekly.md").write_text(weekly, encoding="utf-8")
    (DOCS_DIR / ".nojekyll").write_text("", encoding="utf-8")
    (DOCS_DIR / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    data_dir = DOCS_DIR / "data"
    news_dir = data_dir / "news"
    news_dir.mkdir(parents=True, exist_ok=True)
    archive_paths: dict[str, str] = {}
    if archive is not None:
        index_payload = {
            "generated_at": archive.get("generated_at"),
            "total": archive.get("total", len(archive.get("index", []))),
            "items": archive.get("index", []),
        }
        index_path = data_dir / "news-index.json"
        index_path.write_text(json.dumps(index_payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        archive_paths["news_index"] = str(index_path)
        known_slugs = set()
        for slug, items in archive.get("by_game", {}).items():
            known_slugs.add(slug)
            payload = {
                "slug": slug,
                "count": len(items),
                "items": items,
            }
            if items:
                payload["game"] = items[0].get("game")
                payload["track"] = items[0].get("track")
            target = news_dir / f"{slug}.json"
            target.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        for stale in news_dir.glob("*.json"):
            if stale.stem not in known_slugs:
                stale.unlink()
        archive_paths["news_dir"] = str(news_dir)

    (ROOT / "README.md").write_text(readme, encoding="utf-8")
    return {
        "markdown": str(markdown_path),
        "weekly": str(weekly_path),
        "html": str(html_path),
        "data": str(DOCS_DIR / "data.json"),
        **archive_paths,
    }
