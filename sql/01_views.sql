DROP VIEW IF EXISTS v_latest_snapshot;
CREATE VIEW v_latest_snapshot AS
SELECT ps.app_id, g.short_name, g.name, ps.snapshot_date, ps.captured_at, ps.player_count
FROM player_snapshots ps JOIN games g ON g.app_id = ps.app_id
WHERE ps.snapshot_date = (SELECT MAX(p2.snapshot_date) FROM player_snapshots p2 WHERE p2.app_id = ps.app_id);

DROP VIEW IF EXISTS v_latest_news;
CREATE VIEW v_latest_news AS
SELECT n.gid, n.app_id, g.short_name, n.title, n.url, n.published_at, n.is_update
FROM news n JOIN games g ON g.app_id = n.app_id;

DROP VIEW IF EXISTS v_latest_monthly;
CREATE VIEW v_latest_monthly AS
SELECT m.app_id, g.short_name, m.period, m.period_date, m.avg_players, m.peak_players, m.pct_gain
FROM monthly_stats m JOIN games g ON g.app_id = m.app_id
WHERE m.period_date IS NOT NULL;

DROP VIEW IF EXISTS v_news_monthly;
CREATE VIEW v_news_monthly AS
SELECT g.app_id, g.short_name, g.track, substr(n.published_at, 1, 7) AS month,
       COUNT(*) AS news_items,
       SUM(CASE WHEN n.is_update = 1 THEN 1 ELSE 0 END) AS update_keyword_items
FROM news n JOIN games g ON g.app_id = n.app_id
WHERE n.published_at IS NOT NULL
GROUP BY g.app_id, substr(n.published_at, 1, 7);

