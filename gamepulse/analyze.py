from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any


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


def build_game_card(conn: sqlite3.Connection, game: dict, history_months: int = 12) -> dict[str, Any]:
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
    news = [
        dict(row)
        for row in conn.execute(
            """
            SELECT gid, title, url, author, feed_label, published_at, contents, is_update
            FROM news
            WHERE app_id = ?
            ORDER BY COALESCE(published_at, '') DESC
            LIMIT 8
            """,
            (app_id,),
        ).fetchall()
    ]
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
    }


def build_dashboard(conn: sqlite3.Connection, config: dict) -> dict[str, Any]:
    history_months = int(config.get("history_months", 12))
    games = [build_game_card(conn, game, history_months) for game in config["games"]]
    snapshot_dates = [
        game["snapshot"]["snapshot_date"] for game in games if game.get("snapshot")
    ]
    return {
        "title": "GamePulse · Steam 游戏热度与版本动态雷达",
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "games": games,
        "stats": {
            "games": len(games),
            "official_snapshots": conn.execute("SELECT COUNT(*) FROM player_snapshots").fetchone()[0],
            "news_items": conn.execute("SELECT COUNT(*) FROM news").fetchone()[0],
            "latest_snapshot_date": max(snapshot_dates) if snapshot_dates else None,
        },
        "sources": [
            "Valve Steam Web API：GetNumberOfCurrentPlayers / GetNewsForApp / GetMostPlayedGames",
            "SteamCharts：仅用于首次导入历史月度均值与峰值（第三方公开页面）",
        ],
        "limitations": [
            "Steam 官方当前在线人数是一个时间点快照，不能直接当作日活或全部平台在线人数。",
            "SteamCharts 月度数据为第三方统计，适合做趋势背景，不作为官方口径。",
            "公告关键词只做“更新/活动信号”初筛，是否真正影响玩家需要结合版本内容和社区反馈继续验证。",
        ],
    }
