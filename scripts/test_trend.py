"""台股趨勢: the exchange's figures, the day's headlines, what Gemini may write, and the block on 台股盤前."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from morning import premarket_page, store, trend

CONFIG = store.load_config("trend")
INDEX = {"stat": "OK", "fields": ["日期", "成交股數", "成交金額", "成交筆數", "發行量加權股價指數", "漲跌點數"],
         "data": [["115/12/22", "1", "731,393,447,275", "1", "38,667.49", "-853.20"],
                  ["115/12/23", "1", "732,987,265,306", "1", "37,271.13", "-1,396.36"],
                  ["115/12/24", "1", "588,294,518,817", "1", "38,040.02", "768.89"]]}
FLOWS = {"stat": "OK", "fields": ["單位名稱", "買進金額", "賣出金額", "買賣差額"],
         "data": [["自營商(自行買賣)", "0", "0", "1,450,511,336"], ["自營商(避險)", "0", "0", "618,372,445"], ["投信", "0", "0", "-4,989,672,547"],
                  ["外資及陸資(不含外資自營商)", "0", "0", "25,299,859,370"], ["外資自營商", "0", "0", "0"], ["合計", "0", "0", "22,379,070,604"]]}
NOW = datetime.fromisoformat("2026-12-27T06:05:00+08:00")


def get(url: str) -> bytes:
    return json.dumps(FLOWS if "BFI82U" in url else INDEX).encode()


def heads() -> list[dict]:
    return [{"title": f"台股{n}日大漲因為輝達財報亮眼外資回補", "url": f"https://news.cnyes.com/news/id/{n}", "source": "鉅亨網",
             "at": f"2026-12-{n}T14:00:00+08:00", "summary": ""} for n in (22, 23, 24)] + \
           [{"title": "台股收盤大跌", "url": "https://money.udn.com/x", "source": "經濟日報", "at": "2026-12-23T14:00:00+08:00", "summary": ""}]


class Figures(unittest.TestCase):
    def test_the_exchange_files_become_three_days_with_flows(self):
        days = trend.latest_days(date(2026, 12, 27), 3, get)
        self.assertEqual([d["date"] for d in days], ["2026-12-22", "2026-12-23", "2026-12-24"])
        self.assertEqual(days[-1]["change"], 768.89)
        self.assertEqual(days[-1]["turnover"], 5883)
        self.assertEqual(days[-1]["flows"], {"foreign": 253, "trust": -50, "dealer": 21})
        self.assertIn("外資買超 253 億元、投信賣超 50 億元", trend.facts(days[-1]))
        self.assertIn("下跌 1,396.36 點", trend.facts(days[1]))

    def test_today_is_left_out_while_its_close_is_not_in(self):
        days = trend.latest_days(date(2026, 12, 24), 3, get)
        self.assertEqual(days[-1]["date"], "2026-12-23")


class Writing(unittest.TestCase):
    def days(self):
        return trend.latest_days(date(2026, 12, 27), 3, get)

    def test_gemini_reads_only_the_outlets_that_allow_ai_and_copies_are_refused(self):
        items = [h for h in heads() if h["source"] in CONFIG["aiInput"]]
        by_day = {d["date"]: trend.for_day(items, d["date"], CONFIG) for d in self.days()}
        seen = {}

        def ask(prompt, key, accept, **_):
            seen["prompt"] = prompt
            good = {"summary": "這三天先跌後彈，輝達財報帶動反彈。", "days": [{"date": d, "reason": "輝達財報讓買盤回來。", "ids": [f"{d}#0"]} for d in by_day]}
            copy = {**good, "days": [*good["days"][:2], {"date": "2026-12-24", "reason": "台股24日大漲因為輝達財報亮眼外資回補", "ids": []}]}
            return accept(copy), accept(good)

        with patch.object(trend.gemini, "ask", lambda p, k, a, **kw: (ask(p, k, a)[1], "m")):
            written = trend.ask_gemini(self.days(), by_day, "key")
        self.assertNotIn("經濟日報", seen["prompt"])
        self.assertEqual(written["days"]["2026-12-24"]["sources"][0]["name"], "鉅亨網")
        with patch.object(trend.gemini, "ask", lambda p, k, a, **kw: (ask(p, k, a)[0], "m")):
            self.assertIsNone(trend.ask_gemini(self.days(), by_day, "key"))

    def test_without_gemini_the_figures_stand_alone(self):
        made = trend.edition(CONFIG, self.days(), ([], 5, 5), NOW, "")
        self.assertEqual(made["writtenBy"], "rules")
        self.assertIn("1 天上漲、2 天下跌", made["summary"])
        self.assertEqual(made["days"][0]["reason"], "")

    def test_the_same_three_days_reuse_the_earlier_words(self):
        earlier = {"writtenBy": "m", "summary": "舊總結", "days": [{"date": d["date"], "reason": "舊原因", "sources": []} for d in self.days()]}
        with patch.object(trend.gemini, "ask", side_effect=AssertionError("no new call")):
            made = trend.edition(CONFIG, self.days(), (heads(), 5, 5), NOW, "key", earlier)
        self.assertEqual(made["summary"], "舊總結")
        self.assertEqual(made["days"][2]["reason"], "舊原因")


class Block(unittest.TestCase):
    def test_premarket_shows_the_block_and_the_home_line(self):
        days = trend.latest_days(date(2026, 12, 27), 3, get)
        made = trend.edition(CONFIG, days, ([], 5, 5), NOW, "")
        made["days"][2].update(reason="輝達<b>財報", sources=[{"name": "鉅亨網", "title": "t", "url": "https://news.cnyes.com/news/id/1"}])
        block = premarket_page.trend_block(made)
        self.assertIn('id="trend"', block)
        self.assertLess(block.index("12/24"), block.index("12/22"))
        self.assertIn("輝達&lt;b&gt;財報", block)
        self.assertIn('class="up">▲768.89 點（+2.06%）', block)
        self.assertIn("premarket/#trend", premarket_page.home_trend(made))
        self.assertEqual(premarket_page.trend_block(None), "")
        with tempfile.TemporaryDirectory() as folder, patch.object(trend, "FOLDER", Path(folder)):
            (Path(folder) / "2026-12-27.json").write_text(json.dumps(made, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(trend.load("2026-12-27")["summary"], made["summary"])
            self.assertEqual(trend.newest_before("2026-12-28")["date"], "2026-12-27")


if __name__ == "__main__":
    unittest.main()
