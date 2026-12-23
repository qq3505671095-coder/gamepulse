import json
import unittest
from datetime import date, timedelta
from pathlib import Path

from gamepulse.analyze import build_event_study, compute_observation
from gamepulse.collect import classify_news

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
        self.assertEqual(classify_news("A Letter From The Team")["category"], "其他")
        # body is checked only when the title has no match
        self.assertEqual(classify_news("Community Post", "We published a patch yesterday")["category"], "版本更新")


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
        self.assertEqual(e["n_pre"], 4)   # Jan 7,8,9,10
        self.assertEqual(e["n_post"], 3)  # Jan 11,12,13
        self.assertGreater(e["pct_change"], 0)
        self.assertIn("不是因果", r["note"])


@unittest.skipUnless((ROOT / "docs" / "data.json").exists(), "dashboard data not built")
class DashboardUpgradeTests(unittest.TestCase):
    def test_dashboard_contract(self):
        data = json.loads((ROOT / "docs" / "data.json").read_text(encoding="utf-8"))
        self.assertEqual(data["stats"]["games"], 6)
        self.assertEqual(len(data["games"]), 6)
        names = {g["short_name"] for g in data["games"]}
        self.assertEqual(names, {"CS2", "Dota 2", "Apex", "PUBG", "Rust", "Warframe"})
        for g in data["games"]:
            self.assertIn("observation", g)
            self.assertIn("snapshot_history", g)
            self.assertIn("event_study", g)
            self.assertGreaterEqual(g["observation"]["days"], 1)
            self.assertTrue(g["observation"]["observing"], "as of 2026-12-23 all games are still within the 14-day window")
            self.assertFalse(g["event_study"]["ready"])
            self.assertGreater(len(g["news"]), 0)
            self.assertTrue(all(n["category"] for n in g["news"]))
        self.assertTrue(all(c["ok"] for c in data["data_quality"]))
        self.assertGreaterEqual(data["stats"]["official_snapshots"], 9)
        self.assertTrue((ROOT / "docs" / "weekly.md").exists())
        self.assertTrue(list((ROOT / "reports").glob("weekly_*.md")))
        checks = json.loads((ROOT / "reports" / "sql_checks.json").read_text(encoding="utf-8"))
        self.assertEqual(len(checks), 10)

    def test_decision_first_dashboard_contract(self):
        html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        css = (ROOT / "docs" / "assets" / "workbench.css").read_text(encoding="utf-8")
        app = (ROOT / "docs" / "assets" / "app.js").read_text(encoding="utf-8")
        self.assertIn('class="decision-shell"', html)
        self.assertIn('id="decisionState"', html)
        self.assertIn("assets/workbench.css", html)
        self.assertIn("assets/workbench.js", html)
        self.assertIn('class="wb-sidebar"', html)
        self.assertIn(".hero, .stats, .highlights { display: none !important; }", css)
        search = json.loads((ROOT / "docs" / "data" / "search-index.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(search["total"], 90)
        self.assertIn("gamepulse:game:730", {row["id"] for row in search["records"]})
        from gamepulse.search_index import build_records
        self.assertEqual(len(build_records(json.loads((ROOT / "docs" / "data.json").read_text(encoding="utf-8")))), search["total"])
        self.assertNotIn("DECISION_BRIEF.md", html)
        self.assertNotIn("portfolio.github.io", html)
        self.assertIn("尚不足以下趋势或事件结论", (ROOT / "DECISION_BRIEF.md").read_text(encoding="utf-8"))
        self.assertIn("decisionState", app)
        self.assertTrue((ROOT / "GLOSSARY.md").exists())


if __name__ == "__main__":
    unittest.main()
