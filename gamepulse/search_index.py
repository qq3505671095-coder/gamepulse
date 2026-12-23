"""Generate the in-app search catalog after every GamePulse refresh."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote


BASE_URL = "https://qq3505671095-coder.github.io/gamepulse/"


def _detail(label, value):
    return {"label": label, "value": str(value)}


def _record(record_id, kind, record_type, title, subtitle, tab, details, note, extra="", ctx=None):
    record_id = record_id.replace(" ", "_")
    url = f"{BASE_URL}?focus={quote(record_id, safe='')}&tab={quote(tab, safe='')}"
    search = " ".join([
        "GamePulse", kind, record_type, title, subtitle, note, extra,
        *[f"{item['label']} {item['value']}" for item in details],
    ])
    return {
        "id": record_id,
        "project": "gamepulse",
        "projectName": "GamePulse",
        "kind": kind,
        "type": record_type,
        "title": title,
        "subtitle": subtitle,
        "tab": tab,
        "url": url,
        "details": details,
        "note": note,
        "search": search,
        "ctx": ctx or {},
    }


def build_records(data):
    records = []
    seen_news = set()
    for game in data.get("games", []):
        rank = game.get("ranking") or {}
        observation = game.get("observation") or {}
        history = game.get("snapshot_history") or []
        latest_month = game.get("latest_month") or {}
        records.append(_record(
            f"gamepulse:game:{game['app_id']}", "游戏", "Steam 游戏", game["name"],
            f"{game['short_name']} · 当前在线 {game['current_players']:,} · SteamCharts 周榜 #{rank.get('rank', '—')}",
            "games",
            [
                _detail("App ID", game["app_id"]),
                _detail("当前在线", f"{game['current_players']:,}（时间点快照）"),
                _detail("SteamCharts 周榜", f"#{rank.get('rank', '—')} · {rank.get('snapshot_date', '—')}"),
                _detail("当前在线 vs SteamCharts 30 日均值", f"{float(game.get('current_vs_30d_pct') or 0):+.1f}%（仅作参考，不是日环比）"),
                _detail("最近月度均值", f"{latest_month.get('period', '—')} · {float(latest_month.get('avg_players') or 0):,.0f}"),
                _detail("观察期", f"{observation.get('status_text', '观察中')} · {len(history)} 个官方快照"),
            ],
            "当前在线是每日固定时刻的公开快照，不是 DAU；满 14 天前不输出趋势、异常或公告事件效应。",
            f"Steam 游戏 热度 {game['slug']} {game['short_name']} {game['name']} appid",
            {"slug": game["slug"], "appId": game["app_id"], "name": game["name"]},
        ))
        for news in game.get("news", []):
            key = f"{game['app_id']}:{news.get('gid') or news.get('title')}"
            if key in seen_news:
                continue
            seen_news.add(key)
            slug = hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]
            records.append(_record(
                f"gamepulse:news:{slug}", "公告", news.get("category", "公告"), news.get("title", "未命名公告"),
                f"{game['short_name']} · {news.get('category', '其他')} · {news.get('published_at', '')[:10]}",
                "method",
                [
                    _detail("游戏", f"{game['name']} / {game['short_name']}"),
                    _detail("分类", news.get("category", "其他")),
                    _detail("发布时间", news.get("published_at", "")[:10]),
                    _detail("摘要", (news.get("summary") or "")[:180]),
                    _detail("原文", news.get("url", "")),
                ],
                "公告分类按标题关键词规则生成，会有误判；观察期内不做公告事件因果结论。",
                f"{game['short_name']} {game['slug']} {news.get('category', '')} {news.get('title', '')}",
                {"slug": game["slug"], "category": news.get("category", "其他")},
            ))
    for field in data.get("data_dictionary", []):
        name = field.get("field", "")
        records.append(_record(
            f"gamepulse:field:{name}", "指标", "指标口径", name, field.get("meaning", ""), "method",
            [_detail("字段", name), _detail("含义", field.get("meaning", ""))],
            "口径用于避免把时间点在线、周榜、月均值或 DAU 混为一谈。",
            f"数据字典 指标 口径 {name} {field.get('meaning', '')}",
        ))
    games = data.get("games", [])
    observing = sum(1 for game in games if (game.get("observation") or {}).get("observing"))
    max_days = max([0] + [int((game.get("observation") or {}).get("days", 0) or 0) for game in games])
    status = (
        f"{observing}/{len(games)} 仍在观察期，单款最多 {max_days}/14 天"
        if observing
        else f"{len(games) - observing}/{len(games)} 已满足 14 天趋势门槛"
    )
    records.append(_record(
        "gamepulse:topic:observation-rule", "主题", "分析专题",
        "14 天观察期：何时能判断游戏热度变化",
        "7 日均值 vs 28 日基线 · z-score 阈值 · 公告前后观察",
        "method",
        [
            _detail("当前状态", status),
            _detail("趋势门槛", "累计满 14 个每日快照"),
            _detail("异常规则", "最近 7 日均值对比此前最多 28 日基线，|z| ≥ 2"),
            _detail("事件研究", "版本/活动/赛事公告前后各 3 个自然日初筛"),
        ],
        "样本不足时只展示时间点快照、数据新鲜度与公告分类，不提前输出趋势或事件效应。",
        "游戏热度在变吗 游戏热度 趋势 观察期 14天 异常 波动 事件研究 公告 分析专题",
    ))
    return records


def write_search_index(data, docs_dir: Path):
    records = build_records(data)
    records.sort(key=lambda item: (item["kind"], item["title"].lower()))
    target = docs_dir / "data" / "search-index.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "total": len(records),
        "records": records,
    }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
