from __future__ import annotations

import re
import sqlite3
import statistics
from datetime import date, datetime, timedelta, timezone
from typing import Any

from .collect import CHINA_TZ, classify_news, today_china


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


def parse_published_date(value: Any) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def window_start(reference_date: date, days: int) -> date:
    """First date of exactly N calendar dates, including the reference date."""
    if days < 1:
        raise ValueError("days must be positive")
    return reference_date - timedelta(days=days - 1)


def _compact_text(value: str | None, limit: int | None = None) -> str:
    text = re.sub(r"\s+", " ", value or "").strip()
    return text[:limit].rstrip() if limit else text


def _enrich_news_row(row: dict[str, Any]) -> dict[str, Any]:
    classification = classify_news(row.get("title"), row.get("contents"))
    content = (row.get("contents") or "").strip()
    return {
        "gid": row.get("gid"),
        "title": row.get("title") or "",
        "url": row.get("url") or "",
        "author": row.get("author"),
        "feed_label": row.get("feed_label"),
        "published_at": row.get("published_at"),
        "contents": content,
        "summary": _compact_text(content, 280),
        "is_update": int(row.get("is_update") or 0),
        "category": classification["category"],
        "tags": classification["tags"],
        "matched_source": classification["matched_source"],
        "matched_term": classification["matched_term"],
    }


def _category_counts(items: list[tuple[date, str]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for _, category in items:
        counts[category] = counts.get(category, 0) + 1
    return dict(sorted(counts.items(), key=lambda pair: (-pair[1], pair[0])))


def compute_cadence(news: list[dict[str, Any]], reference_date: date) -> dict[str, Any]:
    """Announcement and version cadence from the official announcement archive."""
    dated: list[tuple[date, str]] = []
    for item in news:
        published = parse_published_date(item.get("published_at"))
        if published:
            dated.append((published, item.get("category") or "其他"))
    dated.sort(key=lambda pair: pair[0])

    def window(days: int) -> list[tuple[date, str]]:
        cutoff = window_start(reference_date, days)
        return [pair for pair in dated if cutoff <= pair[0] <= reference_date]

    last_30 = window(30)
    last_90 = window(90)
    last_12m = window(365)
    update_dates = sorted(published for published, category in last_12m if category == "版本更新")
    intervals = [
        (second - first).days
        for first, second in zip(update_dates, update_dates[1:])
        if (second - first).days > 0
    ]
    median_interval = round(float(statistics.median(intervals)), 1) if len(intervals) >= 3 else None
    interval_n = len(intervals) if len(intervals) >= 3 else 0
    all_updates = [published for published, category in dated if category == "版本更新"]

    months: list[str] = []
    for offset in range(11, -1, -1):
        index = reference_date.year * 12 + (reference_date.month - 1) - offset
        year, month = divmod(index, 12)
        months.append(f"{year:04d}-{month + 1:02d}")
    month_counts: dict[str, int] = {}
    for published, _ in dated:
        label = f"{published.year:04d}-{published.month:02d}"
        if published <= reference_date:
            month_counts[label] = month_counts.get(label, 0) + 1

    return {
        "reference_date": reference_date.isoformat(),
        "news_total": len(dated),
        "last_30d": len(last_30),
        "last_90d": len(last_90),
        "last_12m": len(last_12m),
        "category_counts_90d": _category_counts(last_90),
        "category_counts_12m": _category_counts(last_12m),
        "updates_90d": sum(1 for _, category in last_90 if category == "版本更新"),
        "updates_12m": len(update_dates),
        "last_news_at": dated[-1][0].isoformat() if dated else None,
        "last_update_at": max(all_updates).isoformat() if all_updates else None,
        "update_interval_median_days": median_interval,
        "update_interval_n": interval_n,
        "monthly_counts_12m": [{"month": month, "count": month_counts.get(month, 0)} for month in months],
    }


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


def compute_observation(
    snapshots: list[dict],
    min_days: int = 14,
    recent_days: int = 7,
    baseline_days: int = 28,
) -> dict[str, Any]:
    """7-day mean vs prior baseline (max 28 days); only active after min_days snapshots."""
    snaps = sorted(
        [s for s in snapshots if s.get("player_count") is not None],
        key=lambda s: str(s.get("snapshot_date", "")),
    )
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
    status = (
        f"{recent_days} 次采样均值 {avg7:,.0f}，较基线 {bmean:,.0f} 变化 {ratio - 1:+.1%}"
        if ratio is not None
        else f"{recent_days} 次采样均值 {avg7:,.0f}"
    )
    status += "，基线波动不足，无法计算 z" if z is None else ("，需复查" if anomaly else "，未达异常阈值")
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
        return {
            "ready": False,
            "note": "累计快照不足 14 天：观察中，暂不计算公告前后变化。",
            "events": [],
        }
    pairs = []
    for snapshot in snapshots:
        try:
            pairs.append(
                (
                    date.fromisoformat(str(snapshot["snapshot_date"])[:10]),
                    float(snapshot["player_count"]),
                )
            )
        except (ValueError, TypeError, KeyError):
            continue
    pairs.sort(key=lambda pair: pair[0])
    events = []
    for item in news:
        if item.get("category") not in {"版本更新", "活动", "赛事"}:
            continue
        # Snapshot dates use Asia/Shanghai. Exclude the announcement day,
        # since the sample may precede or follow publication.
        try:
            ts = datetime.fromisoformat(str(item["published_at"]).replace("Z", "+00:00"))
            published = ts.astimezone(CHINA_TZ).date() if ts.tzinfo else ts.date()
        except (KeyError, TypeError, ValueError):
            continue
        pre = [value for day, value in pairs if 0 < (published - day).days <= 3]
        post = [value for day, value in pairs if 0 < (day - published).days <= 3]
        if len(pre) >= 2 and len(post) >= 2:
            pre_mean = sum(pre) / len(pre)
            post_mean = sum(post) / len(post)
            events.append(
                {
                    "title": item.get("title"),
                    "date": published.isoformat(),
                    "category": item.get("category"),
                    "pre_mean": round(pre_mean, 0),
                    "post_mean": round(post_mean, 0),
                    "pct_change": round((post_mean / pre_mean - 1) * 100, 2) if pre_mean else None,
                    "n_pre": len(pre),
                    "n_post": len(post),
                }
            )
    events.sort(key=lambda event: event["date"], reverse=True)
    return {
        "ready": True,
        "note": "按北京时间排除发布当天，比较前后各 3 天的快照均值，每侧至少 2 次采样。未控制周末与叠加活动，不是因果效应。",
        "events": events[:8],
    }


def build_game_card(
    conn: sqlite3.Connection,
    game: dict,
    history_months: int = 12,
    obs_cfg: dict | None = None,
    reference_date: date | None = None,
) -> dict[str, Any]:
    app_id = int(game["app_id"])
    reference_date = reference_date or datetime.now(timezone.utc).date()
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
    raw_news = [
        dict(row)
        for row in conn.execute(
            """
            SELECT gid, title, url, author, feed_label, published_at, contents, is_update
            FROM news
            WHERE app_id = ?
            ORDER BY COALESCE(published_at, '') DESC, gid DESC
            """,
            (app_id,),
        ).fetchall()
    ]
    enriched_news = [_enrich_news_row(row) for row in raw_news]
    news = [
        {key: value for key, value in item.items() if key != "contents"}
        for item in enriched_news[:20]
    ]
    counts_30d: dict[str, int] = {}
    cutoff_30d = window_start(reference_date, 30)
    for item in enriched_news:
        published = parse_published_date(item.get("published_at"))
        if published and cutoff_30d <= published <= reference_date:
            counts_30d[item["category"]] = counts_30d.get(item["category"], 0) + 1
    observation = compute_observation(snapshot_history, **(obs_cfg or {}))
    event_study = build_event_study(snapshot_history, enriched_news, observation["ready"])
    current_players = snapshot["player_count"] if snapshot else None
    avg_30d = last_30_days["avg_players"] if last_30_days else None
    current_vs_30d = (
        (current_players / avg_30d - 1) * 100
        if current_players is not None and avg_30d not in (None, 0)
        else None
    )
    update_news_30d = sum(
        1
        for item in enriched_news
        if item.get("is_update")
        and (published := parse_published_date(item.get("published_at"))) is not None
        and cutoff_30d <= published <= reference_date
    )
    return {
        "app_id": app_id,
        "slug": game["slug"],
        "name": game["name"],
        "short_name": game["short_name"],
        "track": game.get("track", ""),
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
        "update_news_30d": update_news_30d,
        "signal_counts_30d": dict(sorted(counts_30d.items(), key=lambda pair: (-pair[1], pair[0]))),
        "cadence": compute_cadence(enriched_news, reference_date),
        "snapshot_history": snapshot_history,
        "observation": observation,
        "event_study": event_study,
    }


def build_news_archive(conn: sqlite3.Connection, config: dict) -> dict[str, Any]:
    """Full official announcement archive for the browser workbench."""
    track_by_app = {int(game["app_id"]): game.get("track", "") for game in config["games"]}
    rows = conn.execute(
        """
        SELECT n.gid, n.app_id, g.slug, g.name, g.short_name, g.track, n.title, n.url,
               n.author, n.feed_label, n.published_at, n.contents, n.is_update
        FROM news n JOIN games g ON g.app_id = n.app_id
        ORDER BY COALESCE(n.published_at, '') DESC, n.gid DESC
        """
    ).fetchall()
    index: list[dict[str, Any]] = []
    by_year: dict[str, list[dict[str, Any]]] = {}
    by_game: dict[str, list[dict[str, Any]]] = {
        game["slug"]: [] for game in config["games"]
    }
    for raw in rows:
        row = dict(raw)
        classification = classify_news(row.get("title"), row.get("contents"))
        content = (row.get("contents") or "").strip()
        d_str = str(row.get("published_at") or "")[:10] or None
        item = {
            "gid": row["gid"],
            "slug": row["slug"],
            "game": row["short_name"],
            "track": row.get("track") or track_by_app.get(int(row["app_id"]), ""),
            "title": row.get("title") or "",
            "url": row.get("url") or "",
            "author": row.get("author"),
            "date": d_str,
            "category": classification["category"],
            "matched_source": classification["matched_source"],
            "matched_term": classification["matched_term"],
            "snippet": _compact_text(content, 120),
        }
        index.append(item)
        year_key = d_str[:4] if d_str and len(d_str) >= 4 else "unknown"
        by_year.setdefault(year_key, []).append(item)
        detail = dict(item)
        detail["contents"] = content
        by_game.setdefault(row["slug"], []).append(detail)
    snapshot = conn.execute("SELECT MAX(snapshot_date) FROM player_snapshots").fetchone()[0]
    ref_date = date.fromisoformat(snapshot or today_china())
    recent_cutoff = window_start(ref_date, 90).isoformat()
    recent_items = [
        item for item in index
        if item.get("date") and recent_cutoff <= item["date"] <= ref_date.isoformat()
    ]
    return {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "total": len(index),
        "recent_cutoff": recent_cutoff,
        "recent": recent_items,
        "by_year": dict(sorted(by_year.items(), key=lambda pair: pair[0], reverse=True)),
        "index": index,
        "by_game": by_game,
        "track_by_app": track_by_app,
    }


def build_dashboard(conn: sqlite3.Connection, config: dict) -> dict[str, Any]:
    history_months = int(config.get("history_months", 12))
    obs_cfg = config.get("observation") or {"min_days": 14, "recent_days": 7, "baseline_days": 28}
    latest_raw = conn.execute("SELECT MAX(snapshot_date) AS value FROM player_snapshots").fetchone()
    latest_snapshot = latest_raw["value"] if latest_raw else None
    reference_date = (
        date.fromisoformat(str(latest_snapshot)[:10])
        if latest_snapshot
        else date.fromisoformat(today_china())
    )
    games = [
        build_game_card(conn, game, history_months, obs_cfg, reference_date)
        for game in config["games"]
    ]
    snapshot_dates = [game["snapshot"]["snapshot_date"] for game in games if game.get("snapshot")]
    today = date.fromisoformat(today_china())
    latest_date = date.fromisoformat(max(snapshot_dates)) if snapshot_dates else None
    freshness_days = (today - latest_date).days if latest_date else None
    tracks = list(config.get("tracks") or [])
    if not tracks:
        for game in games:
            if game["track"] and game["track"] not in tracks:
                tracks.append(game["track"])
    total_news = conn.execute("SELECT COUNT(*) FROM news").fetchone()[0]
    first_news = conn.execute("SELECT MIN(published_at) FROM news").fetchone()[0]
    latest_news = conn.execute("SELECT MAX(published_at) FROM news").fetchone()[0]
    checks = []

    def check(item: str, value: str, ok: bool, expect: str = "") -> None:
        checks.append({"item": item, "value": value, "expect": expect, "ok": bool(ok)})

    news_counts = [game["cadence"]["news_total"] for game in games]
    snapshot_counts = [game["observation"]["days"] for game in games]
    check("跟踪游戏数", f"{len(games)} 款", len(games) == len(config["games"]), f"{len(config['games'])} 款")
    check("覆盖赛道数", f"{len(tracks)} 条", len(tracks) == len(config.get("tracks", tracks)), "5 条")
    check("每款游戏均有官方快照", f"{sum(1 for g in games if g.get('snapshot'))}/{len(games)}", all(g.get("snapshot") for g in games), "全部")
    check("最新快照日期", str(latest_snapshot or "—"), bool(latest_snapshot) and latest_date <= today, "不晚于今天")
    check("快照新鲜度", f"{freshness_days} 天前" if freshness_days is not None else "—", freshness_days is not None and 0 <= freshness_days <= 2, "≤ 2 天")
    check("公告归档总量", f"{total_news:,} 条", total_news > 0 and all(count > 0 for count in news_counts), "每款游戏均有公告")
    check("每款游戏公告数", f"最少 {min(news_counts) if news_counts else 0} 条", bool(news_counts) and min(news_counts) >= 50, "≥ 50 条")
    check("公告历史跨度", f"{str(first_news or '—')[:10]} — {str(latest_news or '—')[:10]}", bool(first_news), "覆盖多年历史")
    check("公告分类完整", f"{sum(1 for g in games if g['cadence']['news_total'])}/{len(games)}", all(g["cadence"]["news_total"] > 0 for g in games), "每款可分类")
    check("每款游戏快照天数", f"最少 {min(snapshot_counts) if snapshot_counts else 0} / 最多 {max(snapshot_counts) if snapshot_counts else 0} 天", all(day >= 1 for day in snapshot_counts), "≥ 1 天")
    protected = all(
        g["observation"]["ready"] == g["event_study"]["ready"]
        == (g["observation"]["days"] >= g["observation"]["needed"])
        and (g["observation"]["ready"] or (
            g["observation"]["avg_7d"] is None and not g["event_study"]["events"]
        ))
        for g in games
    )
    check("观察期保护", f"{sum(1 for g in games if g['observation']['observing'])}/{len(games)} 款观察中", protected, "未满 14 天不输出趋势结论")

    return {
        "title": "GamePulse · Steam 竞品运营动态台",
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "games": games,
        "tracks": tracks,
        "cadence_reference_date": reference_date.isoformat(),
        "stats": {
            "games": len(games),
            "tracks": len(tracks),
            "official_snapshots": conn.execute("SELECT COUNT(*) FROM player_snapshots").fetchone()[0],
            "news_items": total_news,
            "news_last_30d": sum(game["cadence"]["last_30d"] for game in games),
            "news_last_90d": sum(game["cadence"]["last_90d"] for game in games),
            "news_last_12m": sum(game["cadence"]["last_12m"] for game in games),
            "latest_snapshot_date": max(snapshot_dates) if snapshot_dates else None,
            "first_news_date": str(first_news)[:10] if first_news else None,
            "latest_news_date": str(latest_news)[:10] if latest_news else None,
            "tracked_days_max": max(snapshot_counts, default=0),
            "games_observing": sum(1 for game in games if game["observation"]["observing"]),
            "freshness_days": freshness_days,
        },
        "observation_config": obs_cfg,
        "data_quality": checks,
        "data_dictionary": [
            {"field": "track", "meaning": "项目自选的 5 条赛道分层（竞技射击 / MOBA·竞技动作 / MMO·刷宝 / 生存建造 / 合作·长线独立）；是编辑分组，不是 Steam 官方品类。"},
            {"field": "news / cadence", "meaning": "Valve 官方 Community Announcements 全量回填；按公告的 UTC 发布日期计数。近 N 天包含最新快照日期及此前 N−1 个日期。"},
            {"field": "category", "meaning": "公告类型：按标题优先、正文前 300 字回退的关键词规则分为版本更新 / 活动 / 赛事 / 补偿 / 维护 / 反作弊 / 其他；可复核，不等于官方分类。"},
            {"field": "update_interval_median_days", "meaning": "近 12 个月相邻“版本更新”公告的间隔中位数（天），至少 3 个间隔才计算；仅作节奏参考。"},
            {"field": "current_players", "meaning": "官方 GetNumberOfCurrentPlayers 的最新时间点在线人数；不是 DAU，也不是全平台在线。"},
            {"field": "current_vs_30d_pct", "meaning": "最新时间点在线相对 SteamCharts 近 30 日均值的偏离；采样时点不同，仅作方向性参考。"},
            {"field": "snapshot_history", "meaning": "每款游戏的采样日志：日期、采集时刻、时间点在线人数；只展示记录，不把不同时刻的点连成趋势线。"},
            {"field": "observation", "meaning": "累计 ≥14 个每日快照后，比较最近 7 日均值与此前最多 28 天基线；|z|≥2 标为异常波动。未满 14 天只显示“观察中”。"},
            {"field": "event_study", "meaning": "快照满 14 天后，对版本/活动/赛事公告按北京时间剔除发布当天，比较前后各 3 个自然日的快照均值；是初筛，未控制周末与叠加活动。"},
            {"field": "ranking", "meaning": "Valve Steam 官方周榜（GetMostPlayedGames）中的名次与周内峰值；未入榜不代表热度低。"},
            {"field": "monthly_history", "meaning": "SteamCharts 月度平均/峰值在线（第三方历史背景），仅用于档案背景。"},
        ],
        "sources": [
            "Valve Steam Web API：GetNumberOfCurrentPlayers / GetNewsForApp（Community Announcements 全量回填）/ GetMostPlayedGames",
            "SteamCharts：首次导入历史月度均值与峰值（第三方公开页面，仅作历史背景）",
        ],
        "limitations": [
            "24 款游戏是按赛道挑选的编辑样本，不是 Steam 全市场；未入样游戏不代表热度低。",
            "公告类型是关键词规则，存在漏判/误判；公告可能包含重复、跨区或社区活动内容，需要点开原文复核。",
            "公告数量与版本节奏是官方公告行为，不等于玩家活跃、收入或版本质量；不能据此断言公告带来玩家涨跌。",
            "Steam 在线人数按实际采集时刻记录。单次采样无法估计 DAU，时刻差异也会影响跨日比较。",
            "观察期规则：累计快照 ≥14 天后才计算 7 日均值 vs 基线；|z|≥2 仅表示相对自身基线波动较大，不等于版本更新带来的因果效果。",
            "事件研究仅为公告前后各 3 天均值对比的初筛，未控制周末、节假日与叠加活动，不构成因果结论；快照不足 14 天时只显示观察中。",
            "SteamCharts 月度数据为第三方统计，适合做趋势背景，不作为官方口径。",
        ],
    }
