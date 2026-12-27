-- name: latest_snapshot_with_change
WITH ordered AS (
  SELECT app_id, snapshot_date, player_count,
         LAG(player_count) OVER (PARTITION BY app_id ORDER BY snapshot_date) AS prev_players
  FROM player_snapshots
), ranked AS (
  SELECT o.*, ROW_NUMBER() OVER (PARTITION BY o.app_id ORDER BY o.snapshot_date DESC) AS rn
  FROM ordered o
)
SELECT g.short_name, r.snapshot_date, r.player_count, r.prev_players,
       ROUND((r.player_count * 1.0 / NULLIF(r.prev_players, 0) - 1) * 100, 2) AS pct_change
FROM ranked r JOIN games g ON g.app_id = r.app_id
WHERE r.rn = 1 ORDER BY r.player_count DESC;

-- name: snapshot_coverage_by_game
SELECT g.short_name, COUNT(DISTINCT ps.snapshot_date) AS snapshot_days,
       MIN(ps.snapshot_date) AS first_date, MAX(ps.snapshot_date) AS last_date
FROM games g LEFT JOIN player_snapshots ps ON ps.app_id = g.app_id
GROUP BY g.app_id ORDER BY snapshot_days DESC, g.short_name;

-- name: snapshot_totals_by_day
SELECT snapshot_date, COUNT(*) AS games_with_snapshot, SUM(player_count) AS total_current_players
FROM player_snapshots GROUP BY snapshot_date ORDER BY snapshot_date;

-- name: latest_five_news_per_game
WITH ranked AS (
  SELECT n.*, g.short_name, ROW_NUMBER() OVER (PARTITION BY n.app_id ORDER BY COALESCE(n.published_at, '') DESC) AS rn
  FROM news n JOIN games g ON g.app_id = n.app_id
)
SELECT short_name, published_at, title, is_update FROM ranked WHERE rn <= 5 ORDER BY short_name, rn;

-- name: news_count_by_game
SELECT g.short_name, COUNT(n.gid) AS news_items, SUM(CASE WHEN n.is_update = 1 THEN 1 ELSE 0 END) AS keyword_update_signals
FROM games g LEFT JOIN news n ON n.app_id = g.app_id
GROUP BY g.app_id ORDER BY news_items DESC;

-- name: monthly_history_latest
WITH ranked AS (
  SELECT m.*, g.short_name, ROW_NUMBER() OVER (PARTITION BY m.app_id ORDER BY m.period_date DESC) AS rn
  FROM monthly_stats m JOIN games g ON g.app_id = m.app_id WHERE m.period_date IS NOT NULL
)
SELECT short_name, period, period_date, avg_players, peak_players, pct_gain FROM ranked WHERE rn <= 12 ORDER BY short_name, period_date;

-- name: last_three_month_avg_by_game
WITH ranked AS (
  SELECT m.*, g.short_name, ROW_NUMBER() OVER (PARTITION BY m.app_id ORDER BY m.period_date DESC) AS rn
  FROM monthly_stats m JOIN games g ON g.app_id = m.app_id
  WHERE m.period_date IS NOT NULL AND m.period <> 'Last 30 Days'
)
SELECT short_name, COUNT(*) AS months_used, ROUND(AVG(avg_players), 0) AS avg_players_3m
FROM ranked WHERE rn <= 3 GROUP BY app_id ORDER BY avg_players_3m DESC;

-- name: latest_ranking_by_game
WITH ranked AS (
  SELECT r.*, g.short_name, ROW_NUMBER() OVER (PARTITION BY r.app_id ORDER BY r.snapshot_date DESC) AS rn
  FROM rankings r JOIN games g ON g.app_id = r.app_id
)
SELECT short_name, snapshot_date, rank, last_week_rank, peak_in_game FROM ranked WHERE rn = 1 ORDER BY rank;

-- name: ranking_coverage
SELECT COUNT(*) AS tracked_games,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM rankings r WHERE r.app_id = g.app_id) THEN 1 ELSE 0 END) AS games_with_ranking
FROM games g;

-- name: snapshot_history_cs2
SELECT snapshot_date, player_count FROM player_snapshots
WHERE app_id = 730 ORDER BY snapshot_date;

-- name: track_news_coverage
SELECT g.track,
       COUNT(DISTINCT g.app_id) AS games,
       COUNT(n.gid) AS news_items,
       MIN(n.published_at) AS first_news,
       MAX(n.published_at) AS latest_news
FROM games g LEFT JOIN news n ON n.app_id = g.app_id
GROUP BY g.track
ORDER BY games DESC, g.track;

-- name: news_items_by_month_last_12
SELECT substr(published_at, 1, 7) AS month,
       COUNT(*) AS news_items,
       SUM(CASE WHEN is_update = 1 THEN 1 ELSE 0 END) AS update_keyword_items
FROM news
WHERE substr(published_at, 1, 10) BETWEEN
      date((SELECT MAX(snapshot_date) FROM player_snapshots), '-364 days')
      AND (SELECT MAX(snapshot_date) FROM player_snapshots)
GROUP BY substr(published_at, 1, 7)
ORDER BY month;

