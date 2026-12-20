import json
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class QuoteFreshnessTests(unittest.TestCase):
    def setUp(self):
        self.script = runpy.run_path(str(Path(__file__).with_name("fetch-daily-briefing.py")))

    def test_cached_values_remain_visible_but_do_not_generate_alerts(self):
        refresh = self.script["refresh_live_market"]
        previous = {"indices": [{"symbol": "^TNX", "price": 5.0, "quoteAsOf": "2026-12-18T16:00:00-05:00"}]}

        def fetch(spec):
            return {"symbol": "^IXIC", "change5d": 10, "quoteAsOf": "2026-12-18T16:00:00-05:00"} if spec["symbol"] == "^IXIC" else None

        with patch.dict(refresh.__globals__, {
            "fetch_yahoo_quote": fetch, "fetch_coingecko_btc": lambda: None,
        }):
            market, hits = refresh(previous)
        self.assertEqual(hits, 1)
        cached = next(item for item in market["indices"] if item["symbol"] == "^TNX")
        self.assertEqual(cached["quoteStatus"], "cached")
        self.assertEqual(cached["quoteAsOf"], "2026-12-18T16:00:00-05:00")
        self.assertEqual(market["alerts"], [])

    def test_coingecko_only_provides_a_one_day_change(self):
        fetch = self.script["fetch_coingecko_btc"]
        payload = {"bitcoin": {"usd": 100, "usd_24h_change": 3, "last_updated_at": 1787227200}}
        with patch.dict(fetch.__globals__, {"http_get": lambda *_, **__: json.dumps(payload).encode()}):
            quote = fetch()
        self.assertEqual(quote["change1d"], 3)
        self.assertIsNone(quote["change5d"])
        self.assertTrue(quote["quoteAsOf"].endswith("+08:00"))

    def test_equal_source_time_in_a_different_zone_does_not_make_a_fresh_quote(self):
        refresh = self.script["refresh_live_market"]
        saved = {"symbol": "^TNX", "price": 5.0, "quoteAsOf": "2026-12-18T16:00:00-05:00"}

        def fetch(spec):
            if spec["symbol"] == "^TNX":
                return {**saved, "price": 6.0, "quoteAsOf": "2026-12-19T05:00:00+08:00"}
            return None

        with patch.dict(refresh.__globals__, {"fetch_yahoo_quote": fetch, "fetch_coingecko_btc": lambda: None}):
            market, hits = refresh({"indices": [saved]})
        self.assertEqual(hits, 0)
        self.assertEqual(market["indices"], [{**saved, "quoteStatus": "unchanged"}])
        self.assertEqual(market["alerts"], [])

    def test_partial_retry_merges_newer_values_without_erasing_other_assets(self):
        append = self.script["append_daily_history"]
        same_day = "2026-12-20"
        initial = [{"date": same_day, "nasdaq": 101, "btc": 91, "wireCount": 24, "quoteAsOf": {
            "nasdaq": "2026-12-19T05:00:00+08:00", "btc": "2026-12-20T07:00:00+08:00",
        }}]
        quotes = {"indices": [
            {"symbol": "BTC-USD", "price": 92, "quoteAsOf": "2026-12-20T08:00:00+08:00", "quoteStatus": "fetched"},
            {"symbol": "^IXIC", "price": 1, "quoteAsOf": "2026-12-18T05:00:00+08:00", "quoteStatus": "fetched"},
        ]}
        with patch.dict(append.__globals__, {"today_tst": lambda: same_day}):
            history = append(initial, quotes, 0)
            self.assertEqual(append(history, quotes, 0), history)
        self.assertEqual(len(history), 1)
        self.assertEqual((history[0]["nasdaq"], history[0]["btc"], history[0]["wireCount"]), (101, 92, 24))

    def test_coverage_distinguishes_unchanged_cached_unknown_and_missing_quotes(self):
        refresh = self.script["refresh_live_market"]
        previous = {"indices": [
            {"symbol": "^TNX", "price": 5.0, "quoteAsOf": "2026-12-18T16:00:00-05:00"},
            {"symbol": "NVDA", "price": 101, "quoteAsOf": "2026-12-18T16:00:00-05:00"},
        ]}
        fetched = {
            "^IXIC": {"symbol": "^IXIC", "quoteAsOf": "2026-12-19T05:00:00+08:00"},
            "^TNX": {"symbol": "^TNX", "quoteAsOf": "2026-12-19T05:00:00+08:00"},
            "2330.TW": {"symbol": "2330.TW", "quoteAsOf": None},
        }
        symbols = [*fetched, "NVDA", "missing"]
        with patch.dict(refresh.__globals__, {
            "MARKET_UNIVERSE": [{"symbol": name} for name in symbols],
            "fetch_yahoo_quote": lambda spec: fetched.get(spec["symbol"]),
        }):
            market, hits = refresh(previous)
        self.assertEqual(hits, 1)
        self.assertEqual(market["quoteCoverage"], dict.fromkeys(("fetched", "unchanged", "cached", "unknown", "missing"), 1))
        with tempfile.TemporaryDirectory() as directory:
            digest = self.script["generate_ai_digest"]({"liveMarket": market}, Path(directory) / "digest.md")
        self.assertIn("新報價 1 · 時間未變 1 · 沿用 1 · 時間未確認 1 · 缺項 1", digest)
