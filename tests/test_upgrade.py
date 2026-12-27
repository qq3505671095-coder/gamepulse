import json
import unittest
from datetime import date, timedelta
from pathlib import Path

from gamepulse.analyze import build_event_study, compute_cadence, compute_observation
from gamepulse.collect import classify_news, clean_html

ROOT = Path(__file__).resolve().parent.parent


class ClassifierTests(unittest.TestCase):
    def test_update_and_activity(self):
        self.assertEqual(classify_news("Counter-Strike 2 Update")["category"], "版本更新")
        self.assertEqual(classify_news("Apex Legends End of Year Sale")["category"], "活动")
        self.assertEqual(classify_news("ROAM ALONe - Rustmas 2026")["category"], "活动")
        self.assertEqual(classify_news("PUBG Weekly Bans Notice")["category"], "反作弊")
        self.assertEqual(classify_news("Server Maintenance Notice")["category"], "维护")
        self.assertEqual(classify_news("Major Playoffs Schedule")["category"], "赛事")

    def test_priority_and_fallback(self):
        r = classify_news("Anti-Cheat Enforcement Update")
        self.assertEqual(r["category"], "反作弊")
        self.assertIn("版本更新", r["tags"])
        self.assertEqual(r["matched_source"], "title")
        self.assertTrue(r["matched_term"])
        other = classify_news("A Letter From The Team")
        self.assertEqual(other["category"], "其他")
        self.assertEqual(other["matched_source"], "none")
        self.assertIsNone(other["matched_term"])
        # body is checked only when the title has no match
        body_hit = classify_news("Community Post", "We published a patch yesterday")
        self.assertEqual(body_hit["category"], "版本更新")
        self.assertEqual(body_hit["matched_source"], "body_300")
        self.assertEqual(body_hit["matched_term"].lower(), "patch")


class CleanHtmlTests(unittest.TestCase):
    def test_strips_html_bbcode_and_tokens(self):
        raw = "<p>Hello<br>world</p>[b]bold[/b] [url=https://example.com]link[/url] [img]x.png[/img] {STEAM_CLAN_IMAGE}/abc"
        cleaned = clean_html(raw)
        for expected in ["Hello", "world", "bold", "link"]:
            self.assertIn(expected, cleaned)
        for unwanted in ["<p>", "[b]", "[img]", "STEAM_CLAN_IMAGE", "x.png"]:
            self.assertNotIn(unwanted, cleaned)


class CadenceTests(unittest.TestCase):
    def test_calendar_boundaries(self):
        anchor = date(2024, 3, 1)
        # Exercise leap day, inclusive start/end and future dates.
        for span, key in [(30, "last_30d"), (90, "last_90d"), (365, "last_12m")]:
            rows = [{"published_at": (anchor - timedelta(days=i)).isoformat()}
                    for i in [-1, 0, 1, span - 1, span, span + 1]]
            self.assertEqual(compute_cadence(rows, anchor)[key], 3)

    def test_cadence_windows_and_update_intervals(self):
        news = [
            {"published_at": "2026-12-20T00:00:00+00:00", "category": "版本更新"},
            {"published_at": "2026-12-15T00:00:00+00:00", "category": "活动"},
            {"published_at": "2026-12-10T00:00:00+00:00", "category": "版本更新"},
            {"published_at": "2026-12-01T00:00:00+00:00", "category": "版本更新"},
            {"published_at": "2026-11-22T00:00:00+00:00", "category": "版本更新"},
            {"published_at": "2025-01-01T00:00:00+00:00", "category": "其他"},
        ]
        result = compute_cadence(news, date(2026, 12, 25))
        self.assertEqual(result["news_total"], 6)
        self.assertEqual(result["last_30d"], 4)
        self.assertEqual(result["last_90d"], 5)
        self.assertEqual(result["last_12m"], 5)
        self.assertEqual(result["updates_90d"], 4)
        self.assertEqual(result["updates_12m"], 4)
        self.assertEqual(result["category_counts_90d"], {"版本更新": 4, "活动": 1})
        self.assertEqual(result["last_update_at"], "2026-12-20")
        self.assertAlmostEqual(result["update_interval_median_days"], 9.0)
        self.assertEqual(result["update_interval_n"], 3)
        self.assertEqual(len(result["monthly_counts_12m"]), 12)
        self.assertEqual(sum(item["count"] for item in result["monthly_counts_12m"]), 5)

    def test_cadence_does_not_publish_interval_without_three_gaps(self):
        news = [
            {"published_at": "2026-12-20T00:00:00+00:00", "category": "版本更新"},
            {"published_at": "2026-12-10T00:00:00+00:00", "category": "版本更新"},
        ]
        result = compute_cadence(news, date(2026, 12, 25))
        self.assertIsNone(result["update_interval_median_days"])
        self.assertEqual(result["update_interval_n"], 0)


class ObservationTests(unittest.TestCase):
    def _snaps(self, values):
        start = date(2026, 1, 1)
        return [{"snapshot_date": (start + timedelta(days=i)).isoformat(), "player_count": v} for i, v in enumerate(values)]

    def test_observing_before_min_days(self):
        r = compute_observation(self._snaps([100, 101, 102]), min_days=14)
        self.assertTrue(r["observing"])
        self.assertFalse(r["ready"])
        self.assertEqual(r["days"], 3)
        self.assertIsNone(r["avg_7d"])
        self.assertIn("观察中 3/14 天", r["status_text"])
        self.assertAlmostEqual(r["latest_change_pct"], 0.99, places=2)

    def test_crossing_the_gate_and_reporting_change_not_ratio(self):
        values = [97, 98, 99, 100, 101, 102, 103] + [120] * 7
        self.assertFalse(compute_observation(self._snaps(values[:-1]))["ready"])
        result = compute_observation(self._snaps(values))
        self.assertTrue(result["ready"])
        self.assertAlmostEqual(result["ratio"], 1.2)
        self.assertIn("+20.0%", result["status_text"])
        self.assertNotIn("+120.0%", result["status_text"])
        flat = compute_observation(self._snaps([20] * 14))
        self.assertIsNone(flat["z"])
        self.assertNotIn("正常范围", flat["status_text"])

    def test_ready_anomaly_and_normal(self):
        base = [90, 92, 94, 96, 98, 100, 102]
        hot = compute_observation(self._snaps(base + [120] * 7), min_days=14, recent_days=7, baseline_days=28)
        self.assertTrue(hot["ready"])
        self.assertFalse(hot["observing"])
        self.assertAlmostEqual(hot["avg_7d"], 120.0)
        self.assertAlmostEqual(hot["baseline"], 96.0)
        self.assertAlmostEqual(hot["baseline_n"], 7)
        self.assertTrue(hot["anomaly"])
        self.assertGreater(hot["z"], 2)
        normal = compute_observation(self._snaps(base + [97] * 7), min_days=14)
        self.assertFalse(normal["anomaly"])
        self.assertLess(abs(normal["z"]), 1)


class EventStudyTests(unittest.TestCase):
    def test_not_ready(self):
        r = build_event_study([], [], ready=False)
        self.assertFalse(r["ready"])
        self.assertEqual(r["events"], [])

    def test_evening_utc_publication_skips_the_local_event_day(self):
        snaps = [{"snapshot_date": f"2026-01-{i:02d}", "player_count": 900 if i == 11 else 10}
                 for i in range(8, 15)]
        news = [{"category": "活动", "published_at": "2026-01-10T20:00:00+00:00"}]
        e = build_event_study(snaps, news, ready=True)["events"][0]
        self.assertEqual(e["date"], "2026-01-11")
        self.assertEqual(e["pre_mean"], e["post_mean"])
        self.assertEqual(e["pct_change"], 0)

    def test_ready_event_window(self):
        start = date(2026, 1, 1)
        snaps = [{"snapshot_date": (start + timedelta(days=i)).isoformat(), "player_count": 100 + i} for i in range(20)]
        news = [
            {"title": "Big Update", "category": "版本更新", "published_at": "2026-01-10T00:00:00+00:00"},
            {"title": "Random Post", "category": "其他", "published_at": "2026-01-10T00:00:00+00:00"},
        ]
        r = build_event_study(snaps, news, ready=True)
        self.assertTrue(r["ready"])
        self.assertEqual(len(r["events"]), 1)
        e = r["events"][0]
        self.assertEqual(e["title"], "Big Update")
        self.assertEqual(e["n_pre"], 3)   # Jan 7,8,9. Exclude Jan 10.
        self.assertEqual(e["pre_mean"], 107)
        self.assertEqual(e["post_mean"], 111)
        self.assertEqual(e["n_post"], 3)  # Jan 11,12,13
        self.assertGreater(e["pct_change"], 0)
        self.assertIn("不是因果", r["note"])


@unittest.skipUnless((ROOT / "docs" / "data.json").exists(), "dashboard data not built")
class DashboardUpgradeTests(unittest.TestCase):
    def test_dashboard_contract(self):
        data = json.loads((ROOT / "docs" / "data.json").read_text(encoding="utf-8"))
        self.assertEqual(data["stats"]["games"], 24)
        self.assertEqual(data["stats"]["tracks"], 5)
        self.assertEqual(len(data["games"]), 24)
        self.assertEqual(data["tracks"], ["竞技射击", "MOBA/竞技动作", "MMO/刷宝", "生存建造", "合作/长线独立"])
        names = {g["short_name"] for g in data["games"]}
        for expected in ["CS2", "Apex", "PUBG", "R6S", "Helldivers 2", "Dota 2", "Marvel Rivals", "Warframe", "Rust", "Stardew Valley"]:
            self.assertIn(expected, names)
        by_name = {g["short_name"]: g for g in data["games"]}
        self.assertEqual(by_name["CS2"]["track"], "竞技射击")
        self.assertEqual(by_name["Rust"]["track"], "生存建造")
        for g in data["games"]:
            self.assertIn("observation", g)
            self.assertIn("snapshot_history", g)
            self.assertIn("event_study", g)
            self.assertIn("cadence", g)
            self.assertIn("track", g)
            self.assertGreaterEqual(g["observation"]["days"], 1)
            obs = g["observation"]
            eligible = obs["days"] >= obs["needed"]
            self.assertEqual(obs["observing"], not eligible)
            self.assertEqual(obs["ready"], eligible)
            self.assertEqual(g["event_study"]["ready"], eligible)
            self.assertEqual(obs["avg_7d"] is not None, eligible)
            if not eligible:
                self.assertFalse(obs["anomaly"])
                self.assertFalse(g["event_study"]["events"])
            self.assertGreater(len(g["news"]), 0)
            self.assertTrue(all(n["category"] for n in g["news"]))
            self.assertGreater(g["cadence"]["news_total"], 0)
            self.assertGreaterEqual(g["cadence"]["news_total"], 50)
            self.assertEqual(len(g["cadence"]["monthly_counts_12m"]), 12)
            self.assertTrue(all(value is None or value > 0 for value in [g["cadence"]["update_interval_median_days"]]))
        self.assertTrue(all(c["ok"] for c in data["data_quality"]))
        self.assertGreaterEqual(data["stats"]["official_snapshots"], 24)
        self.assertGreater(data["stats"]["news_items"], 10000)
        self.assertTrue((ROOT / "docs" / "weekly.md").exists())
        self.assertTrue(list((ROOT / "reports").glob("weekly_*.md")))
        checks = json.loads((ROOT / "reports" / "sql_checks.json").read_text(encoding="utf-8"))
        self.assertEqual(len(checks), 12)
        self.assertIn("track_news_coverage", checks)

    def test_news_archive_contract(self):
        shards_dir = ROOT / "docs" / "data" / "news-shards"
        manifest = json.loads((shards_dir / "manifest.json").read_text(encoding="utf-8"))
        recent = json.loads((shards_dir / "recent.json").read_text(encoding="utf-8"))
        data = json.loads((ROOT / "docs" / "data.json").read_text(encoding="utf-8"))
        self.assertFalse((ROOT / "docs" / "data" / "news-index.json").exists(), "legacy 5.69MB index should be replaced by shards")
        self.assertEqual(manifest["total"], data["stats"]["news_items"])
        self.assertEqual(manifest["recent_count"], len(recent["items"]))
        anchor = date.fromisoformat(data["cadence_reference_date"])
        self.assertEqual(manifest["recent_cutoff"], (anchor - timedelta(days=89)).isoformat())
        self.assertEqual(len(recent["items"]), data["stats"]["news_last_90d"])
        self.assertEqual(len({row["gid"] for row in recent["items"]}), len(recent["items"]))
        for game in data["games"]:
            rows = [r for r in recent["items"] if r["slug"] == game["slug"]]
            self.assertEqual(len(rows), game["cadence"]["last_90d"])
            self.assertEqual(sum(0 <= (anchor - date.fromisoformat(r["date"])).days < 30
                                 for r in rows), game["cadence"]["last_30d"])
        self.assertLess(manifest["recent_bytes"], 1024 * 1024, "recent shard should stay under 1MB")
        yearly_total = 0
        for shard in manifest["shards"]:
            payload = json.loads((shards_dir / shard["file"]).read_text(encoding="utf-8"))
            self.assertEqual(payload["count"], len(payload["items"]))
            yearly_total += payload["count"]
        self.assertEqual(yearly_total, manifest["total"])
        first = recent["items"][0]
        for key in ["gid", "slug", "game", "track", "title", "url", "date", "category", "matched_source", "matched_term", "snippet"]:
            self.assertIn(key, first)
        self.assertNotIn("contents", first)
        cs2 = json.loads((ROOT / "docs" / "data" / "news" / "cs2.json").read_text(encoding="utf-8"))
        self.assertEqual(cs2["slug"], "cs2")
        self.assertGreater(cs2["count"], 100)
        self.assertIn("contents", cs2["items"][0])
        for game in data["games"]:
            self.assertTrue((ROOT / "docs" / "data" / "news" / f"{game['slug']}.json").exists())

    def test_release_db_roundtrip(self):
        import sqlite3
        import tempfile
        from gamepulse.release_db import pack_db, unpack_db

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            src = tdir / "src.db"
            conn = sqlite3.connect(src)
            conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, val TEXT)")
            conn.execute("INSERT INTO t VALUES (1, 'ok')")
            conn.commit()
            conn.close()
            meta = pack_db(src, tdir / "out")
            dst = tdir / "dst.db"
            res = unpack_db(Path(meta["gz_path"]), Path(meta["sha_path"]), dst)
            self.assertTrue(res["verified"])
            self.assertEqual(dst.stat().st_size, src.stat().st_size)

    def test_published_ui_follows_templates(self):
        for filename in ("index.html", "assets/calendar.js", "assets/monitor.css", "assets/monitor.js"):
            source = ROOT / "gamepulse" / "web" / filename
            output = ROOT / "docs" / filename
            self.assertEqual(source.read_text(encoding="utf-8"), output.read_text(encoding="utf-8"), filename)

    def test_monitor_workbench_contract(self):
        html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        js = (ROOT / "docs" / "assets" / "monitor.js").read_text(encoding="utf-8")
        for text in ["Steam 竞品运营动态台", "动态流", "游戏档案", "数据与规则", "feedList", "feedDetail", "dossierList", "rulesContent", "assets/monitor.css"]:
            self.assertIn(text, html)
        self.assertIn("assets/monitor.js", html)
        for text in ["renderFeed", "renderDossierDetail", "renderRules", "loadGameDetails", "exportCsv", "buildBriefMarkdown", "observation", "snapshot_history"]:
            self.assertIn(text, js)
        self.assertNotIn("snapshotChart", js)
        self.assertNotIn("今日监测", html)
        self.assertNotIn("信号监测台", html)
        self.assertNotIn("search-index.json", js)
        self.assertNotIn("decision-shell", html)
        self.assertNotIn("workbench.css", html)
        self.assertNotIn("workbench.js", html)
        self.assertNotIn("Ctrl K", html)
        self.assertNotIn("DECISION_BRIEF.md", html)
        self.assertNotIn("portfolio.github.io", html)
        self.assertTrue((ROOT / "GLOSSARY.md").exists())
        self.assertTrue((ROOT / "docs" / "adr" / "0002-monitor-first-operations-workbench.md").exists())
        self.assertTrue((ROOT / "docs" / "adr" / "0003-announcement-first-competitor-workbench.md").exists())


if __name__ == "__main__":
    unittest.main()
