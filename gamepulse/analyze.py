from __future__ import annotations

import sqlite3
import statistics
import re
from datetime import date
from datetime import datetime, timedelta, timezone
from typing import Any

from .collect import classify_news


def fmt_number(value: int | float | None) -> str:
    if value is None:
        return "—"
    return f"{int(round(value)):,}"


def fmt_pct(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:+.1f}%"


def rank_change_text(rank: int | None, last_week_rank: int | None) -> str:
    if rank is None:
        return "未进入官方周榜"
    if last_week_rank is None:
        return f"第 {rank} 名（上周无排名）"
    delta = int(last_week_rank) - int(rank)
    if delta > 0:
        return f"第 {rank} 名（较上周上升 {delta} 位）"
    if delta < 0:
        return f"第 {rank} 名（较上周下降 {abs(delta)} 位）"
    return f"第 {rank} 名（与上周持平）"


def _row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def recent_update_count(news: list[dict], days: int = 30) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    count = 0
    for item in news:
        if not item.get("is_update"):
            continue
        published = item.get("published_at")
        if not published:
            continue
        try:
            dt = datetime.fromisoformat(str(published))
        except ValueError:
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if dt >= cutoff:
            count += 1
    return count


def compute_observation(snapshots: list[dict], min_days: int = 14, recent_days: int = 7, baseline_days: int = 28) -> dict[str, Any]:
    """7-day mean vs prior baseline (max 28 days); only active after min_days snapshots."""
    snaps = sorted([s for s in snapshots if s.get("player_count") is not None], key=lambda s: str(s.get("snapshot_date", "")))
    values = [float(s["player_count"]) for s in snaps]
    days = len(values)
    latest_change = None
    if days >= 2 and values[-2] > 0:
        latest_change = round((values[-1] / values[-2] - 1) * 100, 2)
    result: dict[str, Any] = {
        "days": days,
        "needed": int(min_days),
        "ready": days >= int(min_days),
        "latest_change_pct": latest_change,
        "observing": days < int(min_days),
        "avg_7d": None,
        "baseline": None,
        "baseline_n": 0,
        "ratio": None,
        "z": None,
        "anomaly": False,
        "status_text": f"观察中 {days}/{int(min_days)} 天",
    }
    if days < int(min_days):
        return result
    recent = values[-int(recent_days):]
    prior = values[:-int(recent_days)][-int(baseline_days):]
    avg7 = sum(recent) / len(recent)
    bmean = sum(prior) / len(prior) if prior else None
    bstd = statistics.stdev(prior) if len(prior) >= 2 else None
    ratio = (avg7 / bmean) if bmean else None
    z = ((avg7 - bmean) / bstd) if (bstd is not None and bstd > 0) else None
    anomaly = bool(z is not None and abs(z) >= 2.0)
    status = f"7 日均值 {avg7:,.0f} vs 基线 {bmean:,.0f}（{ratio:+.1%}）" if ratio is not None else f"7 日均值 {avg7:,.0f}"
    status += " · 异常波动" if anomaly else " · 正常范围"
    result.update(
        {
            "observing": False,
            "avg_7d": round(avg7, 1),
            "baseline": round(bmean, 1) if bmean is not None else None,
            "baseline_n": len(prior),
            "ratio": round(ratio, 4) if ratio is not None else None,
            "z": round(z, 2) if z is not None else None,
            "anomaly": anomaly,
            "status_text": status,
        }
    )
    return result


def build_event_study(snapshots: list[dict], news: list[dict], ready: bool) -> dict[str, Any]:
    """Simple pre/post (3 days before vs 3 days after) screen; not causal."""
    if not ready:
        return {"ready": False, "note": "累计快照不足 14 天：观察中，暂不计算公告前后变化。", "events": []}
    pairs = []
    for s in snapshots:
        try:
            pairs.append((date.fromisoformat(str(s["snapshot_date"])[:10]), float(s["player_count"])))
        except (ValueError, TypeError, KeyError):
            continue
    pairs.sort(key=lambda x: x[0])
    events = []
    for item in news:
        if item.get("category") not in {"版本更新", "活动", "赛事"}:
            continue
        try:
            d = date.fromisoformat(str(item.get("published_at"))[:10])
        except (ValueError, TypeError):
            continue
        pre = [v for dd, v in pairs if 0 <= (d - dd).days <= 3]
        post = [v for dd, v in pairs if 0 < (dd - d).days <= 3]
        if len(pre) >= 2 and len(post) >= 2:
            pre_mean = sum(pre) / len(pre)
            post_mean = sum(post) / len(post)
            events.append(
                {
                    "title": item.get("title"),
                    "date": d.isoformat(),
                    "category": item.get("category"),
                    "pre_mean": round(pre_mean, 0),
                    "post_mean": round(post_mean, 0),
                    "pct_change": round((post_mean / pre_mean - 1) * 100, 2) if pre_mean else None,
                    "n_pre": len(pre),
                    "n_post": len(post),
                }
            )
    events.sort(key=lambda e: e["date"], reverse=True)
    return {
        "ready": True,
        "note": "初筛：比较公告前后各 3 个自然日的官方快照均值；未控制周末与叠加活动，仅作方向性信号，不是因果效应。",
        "events": events[:8],
    }


def build_game_card(conn: sqlite3.Connection, game: dict, history_months: int = 12, obs_cfg: dict | None = None) -> dict[str, Any]:
    app_id = int(game["app_id"])
    snapshot = _row_to_dict(
        conn.execute(
            """
            SELECT snapshot_date, captured_at, player_count
            FROM player_snapshots
            WHERE app_id = ?
            ORDER BY snapshot_date DESC
            LIMIT 1
            """,
            (app_id,),
        ).fetchone()
    )
    last_30_days = _row_to_dict(
        conn.execute(
            """
            SELECT period, avg_players, gain_players, pct_gain, peak_players
            FROM monthly_stats
            WHERE app_id = ? AND period = 'Last 30 Days'
            LIMIT 1
            """,
            (app_id,),
        ).fetchone()
    )
    monthly_rows = [
        dict(row)
        for row in conn.execute(
            """
            SELECT period, period_date, avg_players, gain_players, pct_gain, peak_players
            FROM monthly_stats
            WHERE app_id = ? AND period_date IS NOT NULL
            ORDER BY period_date DESC
            LIMIT ?
            """,
            (app_id, int(history_months)),
        ).fetchall()
    ]
    monthly_rows.reverse()
    latest_month = monthly_rows[-1] if monthly_rows else None
    ranking = _row_to_dict(
        conn.execute(
            """
            SELECT snapshot_date, rank, last_week_rank, peak_in_game
            FROM rankings
            WHERE app_id = ?
            ORDER BY snapshot_date DESC
            LIMIT 1
            """,
            (app_id,),
        ).fetchone()
    )
    snapshot_history = [
        dict(row)
        for row in conn.execute(
            """
            SELECT snapshot_date, captured_at, player_count
            FROM player_snapshots
            WHERE app_id = ?
            ORDER BY snapshot_date ASC
            LIMIT 400
            """,
            (app_id,),
        ).fetchall()
    ]
    news_rows = [
        dict(row)
        for row in conn.execute(
            """
            SELECT gid, title, url, author, feed_label, published_at, contents, is_update
            FROM news
            WHERE app_id = ?
            ORDER BY COALESCE(published_at, '') DESC
            LIMIT 60
            """,
            (app_id,),
        ).fetchall()
    ]
    news = []
    for item in news_rows:
        classification = classify_news(item.get("title"), item.get("contents"))
        news.append(
            {
                "gid": item["gid"],
                "title": item["title"],
                "url": item["url"],
                "author": item.get("author"),
                "feed_label": item.get("feed_label"),
                "published_at": item.get("published_at"),
                "summary": re.sub(r"\{STEAM_CLAN_IMAGE\}[^\s]*", "", item.get("contents") or "")[:280],
                "is_update": item.get("is_update"),
                "category": classification["category"],
                "tags": classification["tags"],
            }
        )
    counts: dict[str, int] = {}
    cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    for item in news:
        published = item.get("published_at")
        if not published:
            continue
        try:
            dt = datetime.fromisoformat(str(published))
        except ValueError:
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if dt >= cutoff:
            counts[item["category"]] = counts.get(item["category"], 0) + 1
    observation = compute_observation(snapshot_history, **(obs_cfg or {}))
    event_study = build_event_study(snapshot_history, news, observation["ready"])
    current_players = snapshot["player_count"] if snapshot else None
    avg_30d = last_30_days["avg_players"] if last_30_days else None
    current_vs_30d = (
        (current_players / avg_30d - 1) * 100
        if current_players is not None and avg_30d not in (None, 0)
        else None
    )
    return {
        "app_id": app_id,
        "slug": game["slug"],
        "name": game["name"],
        "short_name": game["short_name"],
        "snapshot": snapshot,
        "current_players": current_players,
        "current_vs_30d_pct": current_vs_30d,
        "last_30_days": last_30_days,
        "latest_month": latest_month,
        "monthly_history": monthly_rows,
        "ranking": ranking,
        "ranking_text": rank_change_text(
            ranking["rank"] if ranking else None,
            ranking["last_week_rank"] if ranking else None,
        ),
        "news": news,
        "update_news_30d": recent_update_count(news, days=30),
        "signal_counts_30d": counts,
        "snapshot_history": snapshot_history,
        "observation": observation,
        "event_study": event_study,
    }


def build_dashboard(conn: sqlite3.Connection, config: dict) -> dict[str, Any]:
    history_months = int(config.get("history_months", 12))
    obs_cfg = config.get("observation") or {"min_days": 14, "recent_days": 7, "baseline_days": 28}
    games = [build_game_card(conn, game, history_months, obs_cfg) for game in config["games"]]
    snapshot_dates = [
        game["snapshot"]["snapshot_date"] for game in games if game.get("snapshot")
    ]
    today = datetime.now(timezone.utc).date()
    latest_date = date.fromisoformat(max(snapshot_dates)) if snapshot_dates else None
    freshness_days = (today - latest_date).days if latest_date else None
    checks = []

    def check(item: str, value: str, ok: bool, expect: str = "") -> None:
        checks.append({"item": item, "value": value, "expect": expect, "ok": bool(ok)})

    check("跟踪游戏数", f"{len(games)} 款", len(games) == len(config["games"]), f"{len(config['games'])} 款")
    check("每款游戏均有官方快照", f"{sum(1 for g in games if g.get('snapshot'))}/{len(games)}", all(g.get("snapshot") for g in games), "全部")
    check("最新快照日期", str(max(snapshot_dates)) if snapshot_dates else "—", bool(snapshot_dates), "不晚于今天")
    check("快照新鲜度", f"{freshness_days} 天前" if freshness_days is not None else "—", freshness_days is not None and freshness_days <= 2, "≤ 2 天")
    check("公告缓存", f"{conn.execute('SELECT COUNT(*) FROM news').fetchone()[0]} 条", conn.execute("SELECT COUNT(*) FROM news").fetchone()[0] > 0, "> 0")
    check("每款游戏快照天数", " / ".join(f"{g['short_name']} {g['observation']['days']}" for g in games), all(g["observation"]["days"] >= 1 for g in games), "≥ 1")
    check("观察期未满 14 天时不做趋势结论", "已启用保护" if any(g["observation"]["observing"] for g in games) else "全部已满 14 天", True, "观察中状态透明展示")
    return {
        "title": "GamePulse · Steam 游戏热度与版本动态雷达",
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "games": games,
        "stats": {
            "games": len(games),
            "official_snapshots": conn.execute("SELECT COUNT(*) FROM player_snapshots").fetchone()[0],
            "news_items": conn.execute("SELECT COUNT(*) FROM news").fetchone()[0],
            "latest_snapshot_date": max(snapshot_dates) if snapshot_dates else None,
            "tracked_days_max": max((g["observation"]["days"] for g in games), default=0),
            "games_observing": sum(1 for g in games if g["observation"]["observing"]),
            "freshness_days": freshness_days,
        },
        "observation_config": obs_cfg,
        "data_quality": checks,
        "data_dictionary": [
            {"field": "current_players", "meaning": "官方 GetNumberOfCurrentPlayers 的最新时间点在线人数；不是 DAU，也不是全平台在线。"},
            {"field": "current_vs_30d_pct", "meaning": "最新时间点在线相对 SteamCharts 近 30 日均值的偏离；采样时点不同，仅作方向性参考。"},
            {"field": "observation", "meaning": "累计 ≥14 个每日快照后，比较最近 7 日均值与此前最多 28 天基线；|z|≥2 标为异常波动。未满 14 天只显示“观察中”。"},
            {"field": "event_study", "meaning": "快照满 14 天后，对版本/活动/赛事公告比较公告前后各 3 个自然日的快照均值；是初筛，未控制周末与叠加活动。"},
            {"field": "signal_counts_30d", "meaning": "最近 30 天官方公告按关键词规则归类：版本更新/活动/赛事/补偿/维护/反作弊/其他。"},
            {"field": "ranking", "meaning": "Valve Steam 官方周榜（GetMostPlayedGames）中的名次与周内峰值；未入榜不代表热度低。"},
        ],
        "sources": [
            "Valve Steam Web API：GetNumberOfCurrentPlayers / GetNewsForApp / GetMostPlayedGames",
            "SteamCharts：仅用于首次导入历史月度均值与峰值（第三方公开页面）",
        ],
        "limitations": [
            "Steam 官方当前在线人数是一个时间点快照，不能直接当作日活或全部平台在线人数。",
            "SteamCharts 月度数据为第三方统计，适合做趋势背景，不作为官方口径。",
            "观察期规则：累计快照 ≥14 天后才计算 7 日均值 vs 基线；|z|≥2 仅表示相对自身基线波动较大，不等于版本更新带来的因果效果。",
            "公告分类为关键词规则（标题优先、正文前 300 字），会有漏判/误判；是否真正影响玩家需结合版本内容和社区反馈继续验证。",
            "事件研究为公告前后各 3 天均值对比的初筛，未控制周末、节假日与叠加活动，不构成因果结论。",
        ],
    }
