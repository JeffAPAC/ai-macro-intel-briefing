import json
import runpy
import unittest
from pathlib import Path
from unittest.mock import patch


class QuoteFreshnessTests(unittest.TestCase):
    def setUp(self):
        self.script = runpy.run_path(str(Path(__file__).with_name("fetch-daily-briefing.py")))

    def test_cached_values_remain_visible_but_do_not_generate_alerts(self):
        refresh = self.script["refresh_live_market"]
        previous = {"indices": [{"symbol": "^TNX", "price": 5.0, "quoteAsOf": "2026-12-18"}]}

        def fetch(spec):
            return {"symbol": "^IXIC", "change5d": 10} if spec["symbol"] == "^IXIC" else None

        with patch.dict(refresh.__globals__, {
            "fetch_yahoo_quote": fetch, "fetch_coingecko_btc": lambda: None,
        }):
            market, hits = refresh(previous)
        self.assertEqual(hits, 1)
        cached = next(item for item in market["indices"] if item["symbol"] == "^TNX")
        self.assertEqual(cached["quoteStatus"], "cached")
        self.assertEqual(cached["quoteAsOf"], "2026-12-18")
        self.assertEqual(market["alerts"], [])

    def test_coingecko_only_provides_a_one_day_change(self):
        fetch = self.script["fetch_coingecko_btc"]
        payload = {"bitcoin": {"usd": 100, "usd_24h_change": 3, "last_updated_at": 1787227200}}
        with patch.dict(fetch.__globals__, {"http_get": lambda *_, **__: json.dumps(payload).encode()}):
            quote = fetch()
        self.assertEqual(quote["change1d"], 3)
        self.assertIsNone(quote["change5d"])
        self.assertTrue(quote["quoteAsOf"].endswith("+08:00"))
