import unittest
from datetime import datetime, timezone

from gamepulse.analyze import fmt_number, fmt_pct, rank_change_text, recent_update_count
from gamepulse.report import render_chart


class AnalyzeTests(unittest.TestCase):
    def test_number_formatting(self):
        self.assertEqual(fmt_number(1099316), "1,099,316")
        self.assertEqual(fmt_number(None), "—")
        self.assertEqual(fmt_pct(41.53), "+41.5%")

    def test_rank_change_text(self):
        self.assertIn("上升 2 位", rank_change_text(3, 5))
        self.assertIn("下降 2 位", rank_change_text(7, 5))
        self.assertIn("持平", rank_change_text(1, 1))
        self.assertIn("未进入", rank_change_text(None, None))

    def test_recent_update_count(self):
        now = datetime.now(timezone.utc).isoformat()
        news = [
            {"is_update": 1, "published_at": now},
            {"is_update": 0, "published_at": now},
            {"is_update": 1, "published_at": "2020-01-01T00:00:00+00:00"},
        ]
        self.assertEqual(recent_update_count(news, days=30), 1)

    def test_chart_requires_two_points(self):
        self.assertIn("还需要至少两次快照", render_chart([]))
        history = [
            {"period": "Oct 2026", "period_date": "2026-10-01", "avg_players": 100, "peak_players": 180},
            {"period": "Nov 2026", "period_date": "2026-11-01", "avg_players": 120, "peak_players": 200},
        ]
        chart = render_chart(history)
        self.assertIn("<svg", chart)
        self.assertIn("polyline", chart)
        self.assertIn("2026-10-01", chart)


if __name__ == "__main__":
    unittest.main()
