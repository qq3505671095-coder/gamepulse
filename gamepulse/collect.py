from __future__ import annotations

import html
import io
import re
import sqlite3
import time
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd
import requests

from .db import init_schema, upsert_games

STEAM_PLAYERS_URL = "https://api.steampowered.com/ISteamUserStats/GetNumberOfCurrentPlayers/v1/"
STEAM_NEWS_URL = "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/"
STEAM_TOP_GAMES_URL = "https://api.steampowered.com/ISteamChartsService/GetMostPlayedGames/v1/"
STEAMCHARTS_APP_URL = "https://steamcharts.com/app/{app_id}"

HEADERS = {
    "User-Agent": "GamePulse/0.1 (independent public data project; polite low-volume collector)",
    "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
}

UPDATE_PATTERN = re.compile(
    r"(update|patch|hotfix|season|major|event|release\s*notes?|"
    r"更新|补丁|热修|赛季|版本|活动|公告|赛事|通行证)",
    re.IGNORECASE,
)

BBCODE_IMAGE = re.compile(r"\[img\].*?\[/img\]", re.IGNORECASE | re.DOTALL)
BBCODE_LINK = re.compile(r"\[url=[^\]]*\](.*?)\[/url\]", re.IGNORECASE | re.DOTALL)
BBCODE_URL = re.compile(r"\[url\](.*?)\[/url\]", re.IGNORECASE | re.DOTALL)
BBCODE_TAG = re.compile(r"\[/?[a-z][^\]]*\]", re.IGNORECASE)
STEAM_CLAN_TOKEN = re.compile(r"\{STEAM_CLAN_(?:IMAGE|LOC_IMAGE)\}[^\s]*", re.IGNORECASE)

CATEGORY_RULES = [
    ("补偿", re.compile(r"compensat|make[- ]?good|apolog|补偿|道歉", re.IGNORECASE)),
    ("反作弊", re.compile(r"anti[- ]?cheat|\bvac\b|\bban(ned|s)?\b|封禁|反外挂|作弊", re.IGNORECASE)),
    ("维护", re.compile(r"maintenance|downtime|server maintenance|服务器?维护|停机", re.IGNORECASE)),
    ("赛事", re.compile(r"esports?|tournament|championship|\bmajor\b|赛事|锦标赛|联赛", re.IGNORECASE)),
    ("版本更新", re.compile(r"\b(update|patch|hotfix|release\s*notes?)\b|更新|补丁|热修|版本", re.IGNORECASE)),
    ("活动", re.compile(r"\bevent\b|\bseason\b|battle\s*pass|\bpass\b|\bsale\b|festival|holiday|rustmas|new\s*year|活动|赛季|通行证|庆典|促销", re.IGNORECASE)),
]

CHINA_TZ = ZoneInfo("Asia/Shanghai")


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def today_china() -> str:
    return datetime.now(CHINA_TZ).date().isoformat()


def _get_json(session: requests.Session, url: str, params: dict[str, Any] | None = None) -> dict:
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            response = session.get(url, params=params, timeout=25)
            response.raise_for_status()
            return response.json()
        except Exception as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"request failed: {url}: {last_error}")


def clean_html(text: str | None) -> str:
    if not text:
        return ""
    cleaned = str(text)
    cleaned = re.sub(r"<br\s*/?>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"</(?:p|div|li)\s*>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<li[^>]*>", "• ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<[^>]+>", "", cleaned)
    cleaned = html.unescape(cleaned)
    cleaned = BBCODE_IMAGE.sub("", cleaned)
    cleaned = BBCODE_LINK.sub(r"\1", cleaned)
    cleaned = BBCODE_URL.sub(r"\1", cleaned)
    cleaned = re.sub(r"\[\*\]", "• ", cleaned)
    cleaned = BBCODE_TAG.sub("", cleaned)
    cleaned = STEAM_CLAN_TOKEN.sub("", cleaned)
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = re.sub(r"[ \t\f\v]+", " ", cleaned)
    cleaned = re.sub(r" *\n *", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def has_update_signal(title: str, contents: str | None = None) -> bool:
    return bool(UPDATE_PATTERN.search(f"{title or ''} {contents or ''}"))


def classify_news(title: str, contents: str | None = None) -> dict[str, Any]:
    """Keyword rules mapping official news to an operations category.

    Title is checked first; only when no rule matches do we look at the first
    300 characters of the body (to avoid incidental words deep in patch notes).
    """
    tags: list[str] = []
    matches: list[dict[str, str]] = []
    title_text = title or ""
    for name, pattern in CATEGORY_RULES:
        hit = pattern.search(title_text)
        if hit:
            tags.append(name)
            matches.append({"category": name, "source": "title", "term": hit.group(0)})
    source = "title" if tags else "none"
    if not tags and contents:
        body = str(contents)[:300]
        for name, pattern in CATEGORY_RULES:
            hit = pattern.search(body)
            if hit:
                tags.append(name)
                matches.append({"category": name, "source": "body_300", "term": hit.group(0)})
        if tags:
            source = "body_300"
    primary = matches[0] if matches else None
    return {
        "category": tags[0] if tags else "其他",
        "tags": tags,
        "matched_source": source,
        "matched_term": primary["term"] if primary else None,
        "matches": matches,
    }


def _number(value: Any) -> float | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).replace(",", "").replace("+", "").replace("%", "").strip()
    try:
        return float(text)
    except ValueError:
        return None


def collect_official(
    conn: sqlite3.Connection,
    config: dict,
    session: requests.Session | None = None,
    news_count: int | None = None,
) -> dict:
    session = session or requests.Session()
    session.headers.update(HEADERS)
    games = config["games"]
    news_limit = int(news_count if news_count is not None else config.get("news_count", 20))
    news_maxlength = int(config.get("news_maxlength", 700))
    collected_at = utc_now()
    snapshot_date = today_china()
    result: dict[str, Any] = {
        "collected_at": collected_at,
        "snapshot_date": snapshot_date,
        "players": [],
        "news": [],
        "rankings": [],
        "errors": [],
    }

    rankings_payload = None
    try:
        rankings_payload = _get_json(session, STEAM_TOP_GAMES_URL).get("response", {})
    except Exception as exc:
        result["errors"].append(f"rankings: {exc}")

    if rankings_payload:
        rollup_ts = rankings_payload.get("rollup_date")
        rollup_date = (
            datetime.fromtimestamp(rollup_ts, timezone.utc).date().isoformat()
            if rollup_ts
            else snapshot_date
        )
        tracked_ids = {int(game["app_id"]) for game in games}
        rows = []
        for rank in rankings_payload.get("ranks", []):
            app_id = int(rank["appid"])
            if app_id not in tracked_ids:
                continue
            rows.append(
                {
                    "app_id": app_id,
                    "snapshot_date": rollup_date,
                    "rank": int(rank["rank"]),
                    "last_week_rank": rank.get("last_week_rank"),
                    "peak_in_game": rank.get("peak_in_game"),
                    "source": "steam_api_top_games",
                }
            )
        conn.executemany(
            """
            INSERT INTO rankings
                (app_id, snapshot_date, rank, last_week_rank, peak_in_game, source)
            VALUES
                (:app_id, :snapshot_date, :rank, :last_week_rank, :peak_in_game, :source)
            ON CONFLICT(app_id, snapshot_date) DO UPDATE SET
                rank = excluded.rank,
                last_week_rank = excluded.last_week_rank,
                peak_in_game = excluded.peak_in_game,
                source = excluded.source
            """,
            rows,
        )
        result["rankings"] = rows

    for game in games:
        app_id = int(game["app_id"])
        try:
            payload = _get_json(
                session,
                STEAM_PLAYERS_URL,
                {"appid": app_id},
            ).get("response", {})
            count = payload.get("player_count")
            if isinstance(count, int) and payload.get("result") == 1:
                conn.execute(
                    """
                    INSERT INTO player_snapshots
                        (app_id, snapshot_date, captured_at, player_count, source)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(app_id, snapshot_date) DO UPDATE SET
                        captured_at = excluded.captured_at,
                        player_count = excluded.player_count,
                        source = excluded.source
                    """,
                    (app_id, snapshot_date, collected_at, count, "steam_api_current_players"),
                )
                result["players"].append({"app_id": app_id, "player_count": count})
            else:
                result["errors"].append(f"players {app_id}: unexpected payload")
        except Exception as exc:
            result["errors"].append(f"players {app_id}: {exc}")

        try:
            payload = _get_json(
                session,
                STEAM_NEWS_URL,
                {
                    "appid": app_id,
                    "count": news_limit,
                    "maxlength": news_maxlength,
                    "feeds": "steam_community_announcements",
                },
            ).get("appnews", {})
            news_rows = []
            official_feed = config.get("news_feed", "Community Announcements")
            for item in payload.get("newsitems", []):
                if item.get("feedlabel") != official_feed:
                    continue
                gid = str(item.get("gid") or item.get("url") or "")
                if not gid:
                    continue
                contents = clean_html(item.get("contents"))
                news_rows.append(
                    {
                        "gid": gid,
                        "app_id": app_id,
                        "title": (item.get("title") or "").strip(),
                        "url": item.get("url") or "",
                        "author": item.get("author"),
                        "feed_label": item.get("feedlabel"),
                        "published_at": (
                            datetime.fromtimestamp(int(item["date"]), timezone.utc).isoformat()
                            if item.get("date")
                            else None
                        ),
                        "contents": contents,
                        "is_update": int(has_update_signal(item.get("title") or "", contents)),
                        "fetched_at": collected_at,
                    }
                )
            conn.executemany(
                """
                INSERT INTO news
                    (gid, app_id, title, url, author, feed_label, published_at,
                     contents, is_update, fetched_at)
                VALUES
                    (:gid, :app_id, :title, :url, :author, :feed_label, :published_at,
                     :contents, :is_update, :fetched_at)
                ON CONFLICT(gid) DO UPDATE SET
                    title = excluded.title,
                    url = excluded.url,
                    author = excluded.author,
                    feed_label = excluded.feed_label,
                    published_at = excluded.published_at,
                    contents = excluded.contents,
                    is_update = excluded.is_update,
                    fetched_at = excluded.fetched_at
                """,
                news_rows,
            )
            result["news"].append({"app_id": app_id, "new_items": len(news_rows)})
        except Exception as exc:
            result["errors"].append(f"news {app_id}: {exc}")

        time.sleep(float(config.get("request_delay_seconds", 1.2)))

    official_feed = config.get("news_feed", "Community Announcements")
    conn.execute("DELETE FROM news WHERE feed_label IS NULL OR feed_label <> ?", (official_feed,))
    conn.commit()
    return result


def collect_steamcharts_history(
    conn: sqlite3.Connection,
    config: dict,
    session: requests.Session | None = None,
) -> dict:
    """Seed monthly history from SteamCharts.

    This is intentionally separate from the daily official update. Run it once
    to seed historical monthly background; daily updates only use Valve's endpoints.
    """

    session = session or requests.Session()
    session.headers.update(HEADERS)
    fetched_at = utc_now()
    rows_written: list[tuple[int, int]] = []
    errors: list[str] = []
    for game in config["games"]:
        app_id = int(game["app_id"])
        try:
            response = session.get(
                STEAMCHARTS_APP_URL.format(app_id=app_id),
                timeout=25,
            )
            response.raise_for_status()
            tables = pd.read_html(io.StringIO(response.text))
            if not tables:
                raise RuntimeError("no table returned")
            table = tables[0].copy()
            table.columns = [str(column).strip() for column in table.columns]
            rows: list[dict[str, Any]] = []
            for _, row in table.iterrows():
                period = str(row.get("Month", "")).strip()
                if not period:
                    continue
                period_date = None
                if period != "Last 30 Days":
                    parsed = pd.to_datetime(period, format="%B %Y", errors="coerce")
                    if pd.isna(parsed):
                        continue
                    period_date = parsed.date().isoformat()
                avg_players = _number(row.get("Avg. Players"))
                peak_players = _number(row.get("Peak Players"))
                if avg_players is None or peak_players is None:
                    continue
                rows.append(
                    {
                        "app_id": app_id,
                        "period": period,
                        "period_date": period_date,
                        "avg_players": avg_players,
                        "gain_players": _number(row.get("Gain")),
                        "pct_gain": str(row.get("% Gain", "")),
                        "peak_players": int(round(peak_players)),
                        "source": "steamcharts",
                        "fetched_at": fetched_at,
                    }
                )
            conn.executemany(
                """
                INSERT INTO monthly_stats
                    (app_id, period, period_date, avg_players, gain_players,
                     pct_gain, peak_players, source, fetched_at)
                VALUES
                    (:app_id, :period, :period_date, :avg_players, :gain_players,
                     :pct_gain, :peak_players, :source, :fetched_at)
                ON CONFLICT(app_id, period) DO UPDATE SET
                    period_date = excluded.period_date,
                    avg_players = excluded.avg_players,
                    gain_players = excluded.gain_players,
                    pct_gain = excluded.pct_gain,
                    peak_players = excluded.peak_players,
                    source = excluded.source,
                    fetched_at = excluded.fetched_at
                """,
                rows,
            )
            rows_written.append((app_id, len(rows)))
        except Exception as exc:
            errors.append(f"steamcharts {app_id}: {exc}")
        time.sleep(float(config.get("request_delay_seconds", 1.2)))
    conn.commit()
    return {"rows": rows_written, "errors": errors}


def ensure_games(conn: sqlite3.Connection, config: dict) -> None:
    init_schema(conn)
    upsert_games(conn, config["games"])
