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
            "- **在线采样**：在采样日志中核对当天实际采集时刻，单次在线人数不能当作 DAU。"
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
        "## 使用场景",
        "",
        "GamePulse 是游戏运营 / 社区 / 市场团队用的竞品动态工作台。它把 Valve 官方公告按 24 款游戏、5 条赛道"
        "整理成可搜索的动态流，按关键词规则标出公告类型并计算近 30 / 90 / 365 天节奏；"
        "在游戏档案里给出每款游戏的更新频率、最近更新时间、SteamCharts 月度背景、官方周榜与采样日志。",
        "",
        "样本限于所选的 24 款游戏。在线人数来自每日一次的时间点快照，"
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
        "[![GamePulse 公告日历](docs/screenshot.png)](https://qq3505671095-coder.github.io/gamepulse/#calendar)",
        "",
        "## 工作台",
        "",
        "- **动态流**：左侧筛选（时间 / 赛道 / 游戏 / 公告类型 / 关键词）+ 结果列表，右侧公告正文与该游戏节奏上下文；"
        "近 N 天含基准日及此前 N−1 个日期，按 UTC 发布日计数。90 天内搜索仅使用近期索引，历史分片缺失时暂停导出。",
        "- **[公告日历](https://qq3505671095-coder.github.io/gamepulse/#calendar)** 可按赛道、类型对比 7 天或 30 天内的发布次数。点击日期格查看该游戏的原公告，导出 CSV 可逐格复核。比较期为紧邻的前一个等长窗口。",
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
        "- **观察期**：每款游戏累计满 14 个每日快照后才计算最近 7 次采样与此前最多 28 次采样基线的差异、z-score 和"
        "公告前后各 3 个自然日的变化。按北京时间排除发布当日，每侧至少 2 次有效采样。",
        "- **在线口径**：在线人数取每天一次的时点快照，以日志的实际采集时刻为准。不同采集时刻的差值不能当作日环比。",
        "- **第三方背景**：SteamCharts 月度均值/峰值仅作历史背景；官方周榜（GetMostPlayedGames）只表示是否进入周榜。",
        "",
        "## 数据来源与回填",
        "",
        "- **Valve Steam Web API**：GetNumberOfCurrentPlayers（时间点在线）、GetNewsForApp（Community Announcements）、"
        "GetMostPlayedGames（官方周榜）。公告首次回填使用 `count=5000` 取回各游戏全量社区公告，之后每日只抓最新 20 条做 upsert 更新。",
        "- **SteamCharts**：首次导入 12 个月月度均值/峰值（第三方公开页面，仅作背景）。",
        "- GitHub Actions 按北京时间 08:15、14:15 两个时段尝试刷新，当天 24 款已有快照时跳过。数据库与校验文件发布在 [data-latest](https://github.com/qq3505671095-coder/gamepulse/releases/tag/data-latest)。",
        "",
        "## 快速开始",
        "",
        "```powershell",
        "git clone https://github.com/qq3505671095-coder/gamepulse.git",
        "Set-Location gamepulse",
        "# 只浏览页面可直接运行 py -3 -m http.server 8821 --directory docs --bind 127.0.0.1",
        "# 重建报告需要数据库。以下命令使用 GitHub CLI 下载已发布数据。",
        "py -3 -m pip install -r requirements.txt",
        'gh release download data-latest --pattern "gamepulse.db.gz*" --dir .tmp_release',
        "py -3 -m gamepulse.release_db unpack --gz .tmp_release/gamepulse.db.gz --sha .tmp_release/gamepulse.db.gz.sha256 --db data/gamepulse.db",
        "py -3 -m gamepulse report     # 只从 SQLite 重建工作台与报告",
        "py -3 -m gamepulse sql        # 运行 SQL 指标视图与校验查询",
        "py -3 -m unittest discover -s tests -v",
        "node --test tests/calendar.test.cjs  # 使用 Node.js 18+ 核对页面时间窗口",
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
        "├─ data/gamepulse.db       # 从 Release 还原的本地 SQLite，不进 Git",
        "├─ docs/                   # GitHub Pages（index.html / data.json / data/news*.json / assets / 报告）",
        "├─ reports/                # latest.md + weekly_<ISO周>.md + sql_checks.json",
        "└─ tests/",
        "```",
        "",
        "## 决策与术语",
        "",
        "- [GLOSSARY.md](GLOSSARY.md)：公告、公告类型、节奏指标、观察期、采样日志、官方周榜等术语。",
        "- [docs/adr/0001-observation-window-gate.md](docs/adr/0001-observation-window-gate.md)：观察期门槛。",
        "- [日期窗口与分片完整性](docs/adr/0005-calendar-windows.md) 说明 UTC 公告日期、北京时间采样和区间端点。",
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


def write_outputs(data: dict[str, Any], archive: dict[str, Any] | None = None) -> dict[str, str]:
    ensure_dirs()
    markdown = build_markdown(data)
    weekly = build_weekly_markdown(data)
    readme = build_readme(data)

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
    shutil.copyfile(WEB_DIR / "assets" / "calendar.js", docs_assets / "calendar.js")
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
        shards_dir = data_dir / "news-shards"
        shards_dir.mkdir(parents=True, exist_ok=True)
        # Remove legacy monolithic 5.69 MB index so homepage stays lean
        legacy_index = data_dir / "news-index.json"
        if legacy_index.exists():
            legacy_index.unlink()

        recent_items = archive.get("recent", [])
        recent_path = shards_dir / "recent.json"
        recent_payload = {
            "generated_at": archive.get("generated_at"),
            "cutoff": archive.get("recent_cutoff"),
            "count": len(recent_items),
            "items": recent_items,
        }
        recent_path.write_text(json.dumps(recent_payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

        by_year = archive.get("by_year", {})
        shard_meta = []
        valid_files = {"manifest.json", "recent.json"}
        for year, items in by_year.items():
            fname = f"{year}.json"
            valid_files.add(fname)
            fpath = shards_dir / fname
            payload = {"year": year, "count": len(items), "items": items}
            fpath.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            shard_meta.append({"year": year, "file": fname, "count": len(items), "bytes": fpath.stat().st_size})
        for stale in shards_dir.glob("*.json"):
            if stale.name not in valid_files:
                stale.unlink()

        manifest = {
            "generated_at": archive.get("generated_at"),
            "total": archive.get("total", len(archive.get("index", []))),
            "recent_cutoff": archive.get("recent_cutoff"),
            "recent_count": len(recent_items),
            "recent_bytes": recent_path.stat().st_size,
            "shards": shard_meta,
        }
        manifest_path = shards_dir / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        archive_paths["news_manifest"] = str(manifest_path)
        archive_paths["news_shards_dir"] = str(shards_dir)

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
