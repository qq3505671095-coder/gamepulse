from __future__ import annotations

import html
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .analyze import fmt_number, fmt_pct
from .paths import DOCS_DIR, REPORTS_DIR, ensure_dirs

WEB_DIR = Path(__file__).resolve().parent / "web"
ROOT = Path(__file__).resolve().parent.parent


def _esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _date_label(value: str | None) -> str:
    if not value:
        return "—"
    return str(value)[:10]


def build_observations(card: dict[str, Any]) -> list[str]:
    observations: list[str] = []
    ranking = card.get("ranking")
    if ranking:
        observations.append(f"官方周榜：{card['ranking_text']}，周内峰值 {fmt_number(ranking.get('peak_in_game'))}。")
    else:
        observations.append("官方本周最热榜中未出现该游戏（只代表未进入榜单，不等同于热度低）。")

    last_30 = card.get("last_30_days")
    if last_30:
        observations.append(
            "SteamCharts 近 30 日平均在线 "
            f"{fmt_number(last_30.get('avg_players'))}、峰值 {fmt_number(last_30.get('peak_players'))}。"
        )
    latest_month = card.get("latest_month")
    if latest_month:
        observations.append(
            f"最近完整月 {latest_month.get('period')}：平均 {fmt_number(latest_month.get('avg_players'))}，"
            f"峰值 {fmt_number(latest_month.get('peak_players'))}，月度变化 {latest_month.get('pct_gain') or '—'}。"
        )

    snapshot = card.get("snapshot")
    if snapshot and card.get("current_vs_30d_pct") is not None:
        observations.append(
            f"{snapshot['snapshot_date']} 官方当前在线 {fmt_number(card.get('current_players'))}，"
            f"较近 30 日均值 {fmt_pct(card.get('current_vs_30d_pct'))}；由于采样时点不同，仅作方向性参考。"
        )

    if card.get("update_news_30d", 0) > 0:
        observations.append(
            f"最近抓取的官方公告中有 {card['update_news_30d']} 条带版本、更新、活动或赛事信号，"
            "建议运营在对应时间窗口重点核查玩家反馈、活动参与和回流情况。"
        )
    return observations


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
    if len(history) < 2:
        return '<div class="empty-chart">还需要至少两次快照，趋势图才会出现。</div>'
    width, height = 720, 230
    left, right, top, bottom = 56, 16, 16, 34
    max_value = max(
        max(float(item.get("peak_players") or 0), float(item.get("avg_players") or 0))
        for item in history
    )
    max_value = max(max_value * 1.08, 1)
    grid = []
    for ratio in (0, 0.5, 1.0):
        value = max_value * ratio
        y = height - bottom - (height - top - bottom) * ratio
        grid.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" '
            'stroke="#dbe3ef" stroke-width="1"/>'
            f'<text x="{left - 8}" y="{y + 4:.1f}" text-anchor="end" class="axis-label">'
            f"{fmt_number(value)}</text>"
        )
    labels = []
    for index in sorted({0, len(history) // 2, len(history) - 1}):
        item = history[index]
        x = left + (width - left - right) * index / (len(history) - 1)
        labels.append(
            f'<text x="{x:.1f}" y="{height - 10}" text-anchor="middle" class="axis-label">'
            f"{_esc(item.get('period_date') or item.get('period'))}</text>"
        )
    avg_points = _polyline_points(history, "avg_players")
    peak_points = _polyline_points(history, "peak_players")
    return f"""
    <svg viewBox="0 0 {width} {height}" role="img" aria-label="月度平均与峰值在线趋势" class="trend-chart">
      {''.join(grid)}
      <polyline points="{peak_points}" fill="none" stroke="#f59e0b" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>
      <polyline points="{avg_points}" fill="none" stroke="#2563eb" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"/>
      {''.join(labels)}
      <circle cx="{width - right}" cy="{float(_polyline_points(history, 'avg_players').split()[-1].split(',')[1]):.1f}" r="4" fill="#2563eb"/>
    </svg>
    <div class="legend"><span><i class="dot blue"></i>月均在线</span><span><i class="dot amber"></i>月峰值</span></div>
    """


CSS = """
:root{--bg:#eef2f7;--card:#fff;--ink:#122033;--muted:#64748b;--line:#dbe3ef;--blue:#2563eb;--amber:#f59e0b;--navy:#0f1f3d}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;line-height:1.55}
a{color:var(--blue);text-decoration:none}
a:hover{text-decoration:underline}
.wrap{max-width:1180px;margin:0 auto;padding:28px 20px 56px}
.hero{background:linear-gradient(120deg,#0f1f3d,#17376d);color:#fff;border-radius:22px;padding:32px 34px;box-shadow:0 18px 44px rgba(15,31,61,.18)}
.eyebrow{font-size:12px;letter-spacing:.12em;text-transform:uppercase;opacity:.72;font-weight:700}
h1{margin:8px 0 8px;font-size:34px;line-height:1.2}
.sub{color:#c7d5ef;max-width:760px;margin:0}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-top:24px}
.stat{background:rgba(255,255,255,.09);border:1px solid rgba(255,255,255,.13);border-radius:14px;padding:14px 16px}
.stat b{display:block;font-size:22px;margin-bottom:2px}
.stat span{font-size:12px;color:#c7d5ef}
.meta{margin-top:12px;color:#aebcd6;font-size:12px}
.game{background:var(--card);border:1px solid #e4eaf2;border-radius:20px;margin-top:20px;padding:24px 26px;box-shadow:0 8px 24px rgba(15,31,61,.06)}
.game-head{display:flex;justify-content:space-between;gap:16px;align-items:flex-start;border-bottom:1px solid var(--line);padding-bottom:14px}
.game-title{margin:0;font-size:23px}
.appid{font-size:12px;color:var(--muted);margin-top:2px}
.pill{display:inline-block;background:#eef4ff;color:#1d4ed8;border:1px solid #c9dafd;border-radius:999px;padding:5px 10px;font-size:12px;white-space:nowrap}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:18px 0}
.kpi{background:#f8fafc;border:1px solid #e6edf6;border-radius:12px;padding:12px 14px}
.kpi .label{font-size:12px;color:var(--muted)}
.kpi .value{font-size:22px;font-weight:750;margin-top:2px;font-variant-numeric:tabular-nums}
.kpi .hint{font-size:11px;color:#7b8ca3;margin-top:1px}
.chart-box{border:1px solid #e6edf6;border-radius:14px;padding:12px 14px 8px;background:#fbfdff}
.trend-chart{width:100%;height:auto;display:block}
.axis-label{font-size:11px;fill:#8190a5}
.legend{display:flex;gap:18px;color:var(--muted);font-size:12px;padding:4px 4px 6px}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px}
.dot.blue{background:var(--blue)}.dot.amber{background:var(--amber)}
.columns{display:grid;grid-template-columns:1.1fr .9fr;gap:18px;margin-top:18px}
.panel{border:1px solid #e6edf6;border-radius:14px;padding:16px 18px;background:#fff}
.panel h3{margin:0 0 10px;font-size:14px;color:#24344f}
.news{list-style:none;padding:0;margin:0}
.news li{padding:8px 0;border-bottom:1px dashed #e1e8f1;font-size:13px}
.news li:last-child{border-bottom:none}
.news .date{color:var(--muted);font-size:11px;margin-right:8px;font-variant-numeric:tabular-nums}
.tag{display:inline-block;background:#fff4dd;color:#9a5b00;border-radius:4px;padding:1px 5px;font-size:10px;margin-left:6px;vertical-align:1px}
.obs{margin:0;padding-left:18px;font-size:13px}
.obs li{margin:0 0 8px}
.foot{color:var(--muted);font-size:12px;margin-top:22px;padding:0 4px}
.foot ul{padding-left:18px}
.empty-chart{border:1px dashed var(--line);border-radius:12px;padding:40px;text-align:center;color:var(--muted)}
@media(max-width:860px){.stats,.kpis{grid-template-columns:repeat(2,1fr)}.columns{grid-template-columns:1fr}.hero{padding:24px 20px}.game{padding:20px 16px}}
@media(max-width:520px){.stats,.kpis{grid-template-columns:1fr}.game-head{flex-direction:column}}
"""


def build_markdown(data: dict[str, Any]) -> str:
    lines = [
        "# GamePulse · Steam 公开信号监测",
        "",
        f"> 生成时间：{data['generated_at']}（UTC） · 最新官方快照：{data['stats']['latest_snapshot_date'] or '—'}",
        "",
        "## 今日总览",
        "",
        f"- 跟踪游戏：{data['stats']['games']} 款",
        f"- 已留存的官方在线快照：{data['stats']['official_snapshots']} 条",
        f"- 官方公告缓存：{data['stats']['news_items']} 条",
        "",
        "## 分游戏观察",
        "",
    ]
    for card in data["games"]:
        lines.extend(
            [
                f"### {card['name']}（App ID {card['app_id']}）",
                "",
                f"- 官方当前在线：{fmt_number(card.get('current_players'))}（{_date_label(card.get('snapshot', {}).get('snapshot_date') if card.get('snapshot') else None)} 快照）",
                f"- SteamCharts 近 30 日：平均 {fmt_number(card.get('last_30_days', {}).get('avg_players') if card.get('last_30_days') else None)}，峰值 {fmt_number(card.get('last_30_days', {}).get('peak_players') if card.get('last_30_days') else None)}",
                f"- 官方周榜：{card['ranking_text']}",
                f"- 观察期：{card.get('observation', {}).get('status_text', '—')}",
                "",
                "**运营观察**",
                "",
            ]
        )
        lines.extend(f"- {item}" for item in build_observations(card))
        news = card.get("news", [])[:5]
        if news:
            lines.extend(["", "**最近官方公告**", ""])
            for item in news:
                update_flag = "【更新/活动信号】" if item.get("is_update") else ""
                lines.append(
                    f"- {_date_label(item.get('published_at'))} [{item['title']}]({item.get('url') or '#'}) {update_flag}"
                )
        lines.append("")
    lines.extend(["## 数据口径与限制", ""])
    lines.extend(f"- {item}" for item in data["sources"])
    lines.extend(f"- {item}" for item in data["limitations"])
    lines.append("")
    return "\n".join(lines)


def build_html(data: dict[str, Any]) -> str:
    cards_html: list[str] = []
    for card in data["games"]:
        ranking = card.get("ranking")
        last30 = card.get("last_30_days") or {}
        snapshot = card.get("snapshot") or {}
        news_items = []
        for item in card.get("news", [])[:6]:
            update_tag = '<span class="tag">更新信号</span>' if item.get("is_update") else ""
            url = _esc(item.get("url") or "#")
            news_items.append(
                '<li>'
                f'<span class="date">{_esc(_date_label(item.get("published_at")))}</span>'
                f'<a href="{url}" target="_blank" rel="noreferrer">{_esc(item.get("title"))}</a>'
                f"{update_tag}</li>"
            )
        if not news_items:
            news_items.append("<li>最近没有抓取到官方公告。</li>")
        observations = "".join(f"<li>{_esc(item)}</li>" for item in build_observations(card))
        rank_pill = _esc(card["ranking_text"])
        cards_html.append(
            f"""
            <section class="game">
              <div class="game-head">
                <div>
                  <h2 class="game-title">{_esc(card['name'])}</h2>
                  <div class="appid">Steam App ID {card['app_id']} · {_esc(card['slug'])}</div>
                </div>
                <span class="pill">{rank_pill}</span>
              </div>
              <div class="kpis">
                <div class="kpi"><div class="label">官方当前在线</div><div class="value">{fmt_number(card.get('current_players'))}</div><div class="hint">{_esc(snapshot.get('snapshot_date') or '尚无快照')}</div></div>
                <div class="kpi"><div class="label">近 30 日均值</div><div class="value">{fmt_number(last30.get('avg_players'))}</div><div class="hint">SteamCharts</div></div>
                <div class="kpi"><div class="label">近 30 日峰值</div><div class="value">{fmt_number(last30.get('peak_players'))}</div><div class="hint">SteamCharts</div></div>
                <div class="kpi"><div class="label">周榜内峰值</div><div class="value">{fmt_number(ranking.get('peak_in_game') if ranking else None)}</div><div class="hint">{_esc(ranking.get('snapshot_date') if ranking else '未入榜')}</div></div>
              </div>
              <div class="chart-box">
                {render_chart(card.get('monthly_history', []))}
              </div>
              <div class="columns">
                <div class="panel">
                  <h3>运营观察</h3>
                  <ul class="obs">{observations}</ul>
                </div>
                <div class="panel">
                  <h3>最近官方公告</h3>
                  <ul class="news">{''.join(news_items)}</ul>
                </div>
              </div>
            </section>
            """
        )
    sources = "".join(f"<li>{_esc(item)}</li>" for item in data["sources"])
    limitations = "".join(f"<li>{_esc(item)}</li>" for item in data["limitations"])
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(data['title'])}</title>
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
  <header class="hero">
    <div class="eyebrow">GamePulse · Portfolio Project</div>
    <h1>Steam 公开信号监测</h1>
    <p class="sub">记录官方时间点在线、周榜与公告；样本不足时只展示观察期，不把噪声写成趋势。</p>
    <div class="stats">
      <div class="stat"><b>{data['stats']['games']}</b><span>跟踪游戏</span></div>
      <div class="stat"><b>{data['stats']['official_snapshots']}</b><span>官方快照</span></div>
      <div class="stat"><b>{data['stats']['news_items']}</b><span>官方公告</span></div>
      <div class="stat"><b>{_esc(data['stats']['latest_snapshot_date'] or '—')}</b><span>最新快照日期</span></div>
    </div>
    <div class="meta">生成时间：{_esc(data['generated_at'])}（UTC） · 本项目为个人作品集演示，不代表 Valve 官方数据口径。</div>
  </header>
  {''.join(cards_html)}
  <footer class="foot">
    <h3>数据口径与限制</h3>
    <ul>{sources}{limitations}</ul>
    <p>仓库里的报告由 <code>python -m gamepulse update</code> 生成；详细文字版见 <a href="./report.md">report.md</a>。</p>
  </footer>
</div>
</body>
</html>"""


def build_weekly_markdown(data: dict[str, Any]) -> str:
    iso = datetime.now(timezone.utc).isocalendar()
    label = f"{iso[0]}-W{iso[1]:02d}"
    lines = [
        f"# GamePulse 周报 · {label}",
        "",
        f"> 生成时间：{data['generated_at']}（UTC） · 最新官方快照：{data['stats']['latest_snapshot_date'] or '—'}",
        "",
        "## 本周快照",
        "",
    ]
    for card in data["games"]:
        obs = card.get("observation", {})
        sig = "、".join(f"{k} {v}" for k, v in (card.get("signal_counts_30d") or {}).items()) or "暂无"
        change = obs.get("latest_change_pct")
        lines.extend(
            [
                f"### {card['name']}（{card['short_name']}）",
                "",
                f"- 当前在线：{fmt_number(card.get('current_players'))}；较上次快照：{fmt_pct(change) if change is not None else '—'}（相邻快照，不是日环比）",
                f"- 观察期：{obs.get('status_text', '—')}",
                f"- 官方周榜：{card['ranking_text']}",
                f"- 最近 30 天公告信号：{sig}",
                "",
            ]
        )
    lines.extend(
        [
            "## 本周运营动作建议",
            "",
            "- **版本更新/补丁**：先读更新内容，再看 7 日均值与玩家反馈；观察期未满时只记录，不写“趋势结论”。",
            "- **活动/赛季**：把活动期官方快照与 SteamCharts 月度背景放在一起看，避免把周末自然上涨误判为活动效果。",
            "- **反作弊/维护**：区分计划内维护与舆情事件；维护造成短暂下跌时先确认恢复时间，再决定是否发声。",
            "- **观察期不足 14 天**：继续让每日 Actions 自动采集；数据不足时不做事件研究。",
            "",
            "## 口径提醒",
            "",
            "- 官方当前在线是每天北京时间 08:15 的时间点快照，不是 DAU，也不是全平台在线。",
            "- SteamCharts 是第三方月度统计，仅作历史背景。",
            "- 7 日均值 vs 基线、z-score 异常与公告前后初筛，只有在累计快照 ≥14 天后才启用。",
            "",
        ]
    )
    return "\n".join(lines)


def build_readme(data: dict[str, Any]) -> str:
    s = data["stats"]
    games = "、".join(g["short_name"] for g in data["games"])
    lines = [
        "# GamePulse · Steam 公开信号监测",
        "",
        "> 当样本不足时，系统应该拒绝给出趋势结论。本项目记录 6 款 Steam 游戏的官方时间点在线、周榜与公告，并明确展示哪些问题现在还不能判断。",
        "",
        "- 在线看板：https://qq3505671095-coder.github.io/gamepulse/",
        "- 一页决策简报：https://github.com/qq3505671095-coder/gamepulse/blob/main/DECISION_BRIEF.md",
        "- 代码仓库：https://github.com/qq3505671095-coder/gamepulse",
        "- 本周周报：`reports/weekly_<ISO周>.md`（页面顶部“本周运营周报”也可打开）",
        "",
        "## 是什么 / 不是什么",
        "",
        "**这是**一个带观察期门槛的公开信号监测案例，重点证明采样口径、数据新鲜度与判断纪律。"
        "**这不是**已经验证的热度预测模型、DAU 面板或公告因果效应评估；当前时间跨度不足以支持趋势结论。",
        "",
        "## 当前证据状态",
        "",
        f"每天通过 GitHub Actions 自动抓取 Valve 官方 API：`GetNumberOfCurrentPlayers`（当前在线时间点）、`GetNewsForApp`（只保留 Community Announcements）、`GetMostPlayedGames`（官方周榜），"
        f"并结合 SteamCharts 的月度历史背景。当前跟踪 **{s['games']} 款游戏**（{games}），累计 **{s['official_snapshots']} 条官方快照**、**{s['news_items']} 条官方公告**；"
        f"最新快照 {s['latest_snapshot_date']}，{s['games_observing']}/{s['games']} 款仍在观察期，单款最多累计 {s['tracked_days_max']} 天。当前只记录，不输出涨跌、异常或公告效应结论。",
        "",
        "## 运行与判断规则",
        "",
        "- 每日 08:15（北京时间）自动刷新：SQLite 幂等 upsert、请求限速/重试、GitHub Actions 自动提交数据与看板。",
        "- **观察期规则**：累计不足 14 天只显示“观察中 X/14 天”，不写趋势结论；满 14 天后自动计算 7 日均值 vs 此前最多 28 天基线、比值与 z-score（|z|≥2 标记异常波动）。",
        "- **公告分类**：标题优先的关键词规则，分为版本更新 / 活动 / 赛事 / 补偿 / 维护 / 反作弊 / 其他，并汇总最近 30 天信号数量。",
        "- **公告前后初筛**：快照满 14 天后，对版本/活动/赛事公告比较公告前后各 3 个自然日的快照均值；未满 14 天显示“观察中”。",
        "- **运营动作映射**：达到观察门槛后，把待复查信号映射到验证动作、负责人和观察指标；观察期内不据此下结论。",
        "- 工作区：总览 / 游戏 / 公告与方法；侧边 Explorer、真实数据搜索（游戏 / 公告 / 指标口径）、`Ctrl/Cmd+K`、数据质量检查、指标口径、周报与 Markdown 报告；移动端适配。",
        "- SQL 指标视图与查询示例（`sql/`），`python -m gamepulse sql` 一键跑通并输出校验结果。",
        "",
        "## 看板与报告",
        "",
        "![GamePulse 看板截图](docs/screenshot.png)",
        "",
        "- **总览**：今日观察名单（当前在线、较上次快照、观察期状态、30 天信号、官方周榜）、数据新鲜度与本周周报入口。",
        "- **游戏**：6 款游戏的逐日官方快照曲线、SteamCharts 月度背景、观察期状态、公告前后初筛、公告分类与信号汇总。",
        "- **公告与方法**：可按游戏/分类筛选的公告浏览器、数据质量检查、数据字典、数据来源与局限。",
        "- 文字报告：`reports/latest.md`、`reports/weekly_<ISO周>.md`、`docs/report.md`。",
        "",
        "## 快速开始",
        "",
        "```powershell",
        "cd D:\\codex\\gamepulse",
        "py -3 -m pip install -r requirements.txt",
        "py -3 -m gamepulse init      # 首次：导入 SteamCharts 月度历史 + 官方数据 + 看板",
        "py -3 -m gamepulse update    # 日常：抓官方数据 + 重建看板、周报",
        "py -3 -m gamepulse report    # 只重建看板与报告",
        "py -3 -m gamepulse sql       # 运行 SQL 指标视图与校验查询",
        "py -3 -m unittest discover -s tests -v",
        "```",
        "",
        "## 目录",
        "",
        "```text",
        "gamepulse/",
        "├─ config.json             # 6 款游戏、观察期参数、请求间隔",
        "├─ gamepulse/",
        "│  ├─ collect.py           # 官方 API 采集 + 公告分类规则",
        "│  ├─ analyze.py           # 观察期 7d vs 基线、事件初筛、数据质量",
        "│  ├─ report.py            # 看板 JSON、Markdown 周报/README",
        "│  ├─ web/                 # 静态看板模板（原生 HTML/CSS/JS）",
        "│  └─ sql.py               # SQLite 指标视图与校验查询",
        "├─ sql/                    # 01_views.sql / 02_queries.sql",
        "├─ data/gamepulse.db       # SQLite（games/monthly_stats/player_snapshots/news/rankings）",
        "├─ docs/                   # GitHub Pages（index.html / data.json / assets / 报告）",
        "├─ reports/                # latest.md + weekly_<ISO周>.md + sql_checks.json",
        "└─ tests/",
        "```",
        "",
        "## 观察期与口径",
        "",
        f"- 当前最新快照：{s['latest_snapshot_date']}；最多累计 {s['tracked_days_max']} 天；{s['games_observing']}/{s['games']} 款游戏仍在观察期（需要 14 天）。",
        "- 当前在线是每天 08:15 的时间点快照，**不是 DAU**；不能直接和 SteamCharts 的近 30 日均值做严格同比，只作方向性参考。",
        "- 7 日均值 = 最近 7 个每日快照均值；基线 = 剔除最近 7 天后、此前最多 28 天快照均值；z = (7 日均值 − 基线) / 基线标准差；|z|≥2 标记异常波动。",
        "- 观察期未满时，看板只展示“观察中 X/14 天”，不输出趋势或事件效应结论。",
        "- 周榜仅代表是否进入 Valve 官方周榜（GetMostPlayedGames），未入榜不等于热度低。",
        "- 公告分类是关键词规则（标题优先、正文前 300 字），可能有漏判/误判；公告前后初筛未控制周末与叠加活动，不是因果结论。",
        "- SteamCharts 是第三方统计，仅作历史背景。",
        "",
        "## 作品集导航",
        "",
        "- [GoalScope · 足球 xG 与球探分析](https://github.com/qq3505671095-coder/goalscope)",
        "- [ShopOps · 电商履约与订单风险分析](https://github.com/qq3505671095-coder/shopops)",
        "- [IncrementLab · 增量营销与预算策略评估](https://github.com/qq3505671095-coder/incrementlab)",
        "- [作品集入口页](https://qq3505671095-coder.github.io/portfolio/)",
        "",
        "## 数据来源与限制",
        "",
        "- Valve Steam Web API（官方）；SteamCharts（第三方历史背景）；仅作个人作品集演示，不代表 Valve 官方口径。",
        "- 完整注意事项见 `HANDOFF.md` 与看板“公告与方法”。",
        "",
        "---",
        "作者：林存哲 · 上海对外经贸大学 · 2026",
        "",
    ]
    return "\n".join(lines)


def build_career_prep(data: dict[str, Any]) -> str:
    s = data["stats"]
    return "\n".join([
        "# GamePulse 面试准备材料",
        "",
        "> 本地材料，不进入公开仓库。",
        "",
        "## 简历写法（3 条）",
        "",
        f"- 搭建 Steam 公开信号监测：6 款游戏、每日 08:15 采集 Valve 官方在线/周榜/公告，SQLite 幂等入库与 GitHub Actions 自动刷新；当前累计 {s['official_snapshots']} 条快照、{s['news_items']} 条公告。",
        "- 设计 14 天观察期门槛：样本不足只记录、不下趋势或事件结论；达到门槛后才启用 7 日均值对基线、z-score 与公告前后初筛。",
        "- 把当前在线、DAU、公告信号和事件效应明确分开，输出数据新鲜度、质量检查、SQL 指标视图与自动周报。",
        "",
        "## 60–90 秒演示稿",
        "",
        "“GamePulse 研究一个监测问题：数据攒到什么时候才足够支持游戏运营判断。它每天自动采集 6 款 Steam 游戏的官方时间点在线、周榜和公告。我先把口径拆开：当前在线不是 DAU，早期不同采集时刻的差值也不能当日环比。因此累计不足 14 天时只显示观察中，不输出趋势和公告效应；满 14 天后才启用 7 日对基线、z-score 和公告前后三天的初筛。现在项目主要证明监测纪律和工程可靠性，还没有足够天数支持增长结论。”",
        "",
        "## 面试高频 10 问",
        "",
        "1. **为什么当前在线不能等于 DAU？** 它是每日单点采样，不是全天去重活跃用户。",
        "2. **为什么要 14 天观察期？** 7 日均值和基线方差需要足够样本；不足时趋势更可能是噪声。",
        "3. **7 日均值 vs 基线怎么算？** 最近 7 个快照均值对比此前最多 28 个快照的均值和标准差。",
        "4. **为什么不做公告因果结论？** 公告会与周末、活动、版本叠加，只做前后三天初筛。",
        "5. **公告如何分类？** 标题优先的规则分类，正文前 300 字仅作回退，会有误判。",
        "6. **数据库如何幂等？** 按业务主键 upsert，重复采集不会重复入库。",
        "7. **为什么选这六款游戏？** 覆盖不同品类，并先验证 Steam API 可用。",
        "8. **为什么不用前端框架？** 页面静态、数据量小，Actions 可直接生成并发布。",
        "9. **如何发现管道坏了？** 数据质量检查、测试与 Actions 失败监控。",
        "10. **下一步是什么？** 等 14 天自然补齐，验证窗口规则，并接入更可靠的业务信号。",
        "",
    ])


def write_outputs(data: dict[str, Any]) -> dict[str, str]:
    ensure_dirs()
    markdown = build_markdown(data)
    weekly = build_weekly_markdown(data)
    readme = build_readme(data)
    (ROOT / "CAREER_PREP.md").write_text(build_career_prep(data), encoding="utf-8")
    iso = datetime.now(timezone.utc).isocalendar()
    week_label = f"{iso[0]}-W{iso[1]:02d}"
    markdown_path = REPORTS_DIR / "latest.md"
    weekly_path = REPORTS_DIR / f"weekly_{week_label}.md"
    html_path = DOCS_DIR / "index.html"
    docs_assets = DOCS_DIR / "assets"
    docs_assets.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(WEB_DIR / "index.html", html_path)
    shutil.copyfile(WEB_DIR / "assets" / "style.css", docs_assets / "style.css")
    shutil.copyfile(WEB_DIR / "assets" / "app.js", docs_assets / "app.js")
    markdown_path.write_text(markdown, encoding="utf-8")
    weekly_path.write_text(weekly, encoding="utf-8")
    (DOCS_DIR / "report.md").write_text(markdown, encoding="utf-8")
    (DOCS_DIR / "weekly.md").write_text(weekly, encoding="utf-8")
    (DOCS_DIR / ".nojekyll").write_text("", encoding="utf-8")
    (DOCS_DIR / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    from .search_index import write_search_index
    write_search_index(data, DOCS_DIR)
    (Path(__file__).resolve().parent.parent / "README.md").write_text(readme, encoding="utf-8")
    return {
        "markdown": str(markdown_path),
        "weekly": str(weekly_path),
        "html": str(html_path),
        "data": str(DOCS_DIR / "data.json"),
    }
