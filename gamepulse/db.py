from __future__ import annotations

import sqlite3
from pathlib import Path

from .paths import DB_PATH, ensure_dirs


SCHEMA = """
CREATE TABLE IF NOT EXISTS games (
    app_id INTEGER PRIMARY KEY,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    short_name TEXT NOT NULL,
    track TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS monthly_stats (
    app_id INTEGER NOT NULL,
    period TEXT NOT NULL,
    period_date TEXT,
    avg_players REAL NOT NULL,
    gain_players REAL,
    pct_gain TEXT,
    peak_players INTEGER NOT NULL,
    source TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (app_id, period),
    FOREIGN KEY (app_id) REFERENCES games(app_id)
);

CREATE TABLE IF NOT EXISTS player_snapshots (
    app_id INTEGER NOT NULL,
    snapshot_date TEXT NOT NULL,
    captured_at TEXT NOT NULL,
    player_count INTEGER NOT NULL,
    source TEXT NOT NULL,
    PRIMARY KEY (app_id, snapshot_date),
    FOREIGN KEY (app_id) REFERENCES games(app_id)
);

CREATE TABLE IF NOT EXISTS news (
    gid TEXT PRIMARY KEY,
    app_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    author TEXT,
    feed_label TEXT,
    published_at TEXT,
    contents TEXT,
    is_update INTEGER NOT NULL DEFAULT 0,
    fetched_at TEXT NOT NULL,
    FOREIGN KEY (app_id) REFERENCES games(app_id)
);

CREATE TABLE IF NOT EXISTS rankings (
    app_id INTEGER NOT NULL,
    snapshot_date TEXT NOT NULL,
    rank INTEGER NOT NULL,
    last_week_rank INTEGER,
    peak_in_game INTEGER,
    source TEXT NOT NULL,
    PRIMARY KEY (app_id, snapshot_date),
    FOREIGN KEY (app_id) REFERENCES games(app_id)
);

CREATE INDEX IF NOT EXISTS idx_news_app_published
    ON news (app_id, published_at DESC);
CREATE INDEX IF NOT EXISTS idx_snapshots_app_date
    ON player_snapshots (app_id, snapshot_date DESC);
"""


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    ensure_dirs()
    conn = sqlite3.connect(db_path or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    columns = {row[1] for row in conn.execute("PRAGMA table_info(games)").fetchall()}
    if "track" not in columns:
        conn.execute("ALTER TABLE games ADD COLUMN track TEXT NOT NULL DEFAULT ''")
    conn.commit()


def upsert_games(conn: sqlite3.Connection, games: list[dict]) -> None:
    conn.executemany(
        """
        INSERT INTO games (app_id, slug, name, short_name, track)
        VALUES (:app_id, :slug, :name, :short_name, :track)
        ON CONFLICT(app_id) DO UPDATE SET
            slug = excluded.slug,
            name = excluded.name,
            short_name = excluded.short_name,
            track = excluded.track
        """,
        games,
    )
    conn.commit()
