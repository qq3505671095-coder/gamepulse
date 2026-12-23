from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from .analyze import fmt_number, fmt_pct
from .paths import DOCS_DIR, REPORTS_DIR, ensure_dirs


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
        "# GamePulse 游戏热度与版本动态雷达",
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
    <h1>Steam 游戏热度与版本动态雷达</h1>
    <p class="sub">把官方在线人数、官方周榜与官方公告放到同一个时间线上，帮助游戏运营快速判断“这周该看什么、哪条更新值得追踪”。</p>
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


def write_outputs(data: dict[str, Any]) -> dict[str, str]:
    ensure_dirs()
    markdown = build_markdown(data)
    html_output = build_html(data)
    markdown_path = REPORTS_DIR / "latest.md"
    docs_markdown_path = DOCS_DIR / "report.md"
    html_path = DOCS_DIR / "index.html"
    markdown_path.write_text(markdown, encoding="utf-8")
    docs_markdown_path.write_text(markdown, encoding="utf-8")
    html_path.write_text(html_output, encoding="utf-8")
    (DOCS_DIR / ".nojekyll").write_text("", encoding="utf-8")
    (DOCS_DIR / "data.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return {
        "markdown": str(markdown_path),
        "html": str(html_path),
        "data": str(DOCS_DIR / "data.json"),
    }
