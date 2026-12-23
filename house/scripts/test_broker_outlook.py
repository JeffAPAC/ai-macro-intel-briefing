import datetime as dt
import json
import re
import unittest

import broker_outlook as bo


class BrokerOutlookTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(bo.SRC.read_text(encoding="utf-8"))

    def test_every_view_has_a_date_and_a_web_source(self):
        for b in self.data["brokers"]:
            self.assertTrue(b["views"], b["name"])
            for v in b["views"]:
                self.assertIn(v["year"], {"2026", "2027"}, v)
                dt.date.fromisoformat(v["date"])
                self.assertRegex(v["url"], r"^https://", v)
                self.assertTrue(v["src"] and v["text"], v)
        for x in self.data["background"] + self.data["scorecard"]["sources"]:
            self.assertRegex(x["url"], r"^https://")

    def test_table_covers_price_volume_presale_and_resale(self):
        for b in self.data["brokers"]:
            self.assertEqual(set(b["table"]), {"price", "volume", "presale", "resale"}, b["name"])

    def test_ids_are_unique_and_safe_for_anchors(self):
        ids = [b["id"] for b in self.data["brokers"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(re.fullmatch(r"[a-z0-9-]+", i) for i in ids))

    def test_markdown_copy_is_up_to_date(self):
        self.assertEqual(bo.OUT.read_text(encoding="utf-8"), bo.render(self.data),
                         "執行 python3 house/scripts/broker_outlook.py 重寫 BROKER_OUTLOOK.md")


if __name__ == "__main__":
    unittest.main()
