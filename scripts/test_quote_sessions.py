"""Exchange dates, late bars and corrections using synthetic quotes only."""

import json
import unittest
from datetime import datetime
from unittest.mock import patch

from morning import gemini, market


def sample(values, stamp_count=None, zone="America/New_York"):
    dates = [int(datetime.fromisoformat(f"2026-12-{day}T09:30:00-05:00").timestamp()) for day in [23, 24, 28, 29, 30, 31]]
    meta = {"regularMarketTime": int(datetime.fromisoformat("2026-12-31T16:00:00-05:00").timestamp()),
            "exchangeTimezoneName": zone, "regularMarketPrice": 99}
    payload = {"meta": meta, "timestamp": dates[:len(values) if stamp_count is None else stamp_count],
               "indicators": {"quote": [{"close": values}]}}
    with patch.object(market, "http_get", return_value=json.dumps({"chart": {"result": [payload]}})):
        return market.fetch_yahoo({"symbol": "DEMO", "name": "測試", "group": "測試", "fmt": "num"})


class TestSessions(unittest.TestCase):
    def test_late_current_and_null_bars(self):
        for tail in ([], [99], [None], [98]):
            with self.subTest(tail=tail):
                q = sample([90, 92, 95, 98, 100, *tail])
                self.assertEqual((q["change1d"], q["change5d"]), (-1.0, 10.0))
                self.assertEqual(q["closes"], [90, 92, 95, 98, 100, 99])

    def test_bad_alignment(self):
        for q in [sample([90, 100], 1), sample([90, 100], zone="Bad/Zone")]:
            self.assertIsNone(q["change1d"])
            self.assertIsNone(q["change5d"])

    def test_same_stamp_corrects_the_reference(self):
        q = sample([90, 92, 95, 98, 100])
        previous = dict(q, change1d=1.02, change1dDisplay="+1.02%")
        refreshed = market.merge_quote(q, previous)
        self.assertEqual((refreshed["status"], refreshed["change1dDisplay"]), ("unchanged", "-1.00%"))

    def test_new_year_in_taipei_is_still_december_in_new_york(self):
        q = dict(sample([90, 92, 95, 98, 100]), status="unchanged")
        self.assertEqual(q["quoteAsOf"][:10], "2027-01-01")
        self.assertEqual(q["sessionDate"], "2026-12-31")
        with patch.object(gemini, "ask", return_value=(None, None)) as ask:
            gemini.write_summary({"quotes": [q]}, [], [], "unused")
        self.assertIn("（2026-12-31）", ask.call_args.args[0])
