"""Run with: python3 -m unittest discover -s scripts"""

import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from morning import premarket, premarket_page, store

spec = importlib.util.spec_from_file_location("update_premarket", Path(__file__).parent / "update-premarket.py")
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)
NOW = datetime.fromisoformat("2026-12-24T06:05:00+08:00")
CONFIG = store.load_config("premarket")
STOCKS = {"newsCodes": ["2317", "2330", "2002"], "stocks": [
    {"code": c, "name": n, "price": 1.0, "change": ch, "board": b} for c, n, ch, b in (
        ("2317", "鴻海", -2.5, "上市"), ("2330", "台積電", -3.7, "上市"), ("2002", "中鋼", 1.0, "上市"), ("6139", "亞翔", 0.0, "上市"), ("4755", "三福化", None, "上櫃"))]}


def item(title, source="經濟日報", at="2026-12-24T02:00:00+08:00", url=None):
    return {"id": title, "title": title, "url": url or f"https://example.com/{source}/{title}", "source": source, "publishedAt": at, "lang": "zh"}


class PremarketTests(unittest.TestCase):
    def setUp(self):
        self.namer = premarket.Namer(STOCKS, store.load_config("stocks"))

    def rank(self, items, picks=()):
        return premarket.rank(items, list(picks), self.namer, CONFIG, NOW)

    def test_a_chat_export_loses_its_times_and_names(self):
        text = "06:07 Someone 美11月核心PCE 三年新高\nhttps://a.tw/1\n06:07 Someone 陸祭稀土新規\n\nhttps://b.tw/2?from=app\n"
        self.assertEqual(premarket.read_paste(text), [{"title": "美11月核心PCE 三年新高", "url": "https://a.tw/1"}, {"title": "陸祭稀土新規", "url": "https://b.tw/2"}])

    def test_stored_picks_hold_only_date_title_and_link(self):
        picks = store.load_config("premarket-picks")
        self.assertTrue(picks)
        for pick in picks:
            self.assertEqual(set(pick), {"date", "title", "url"})
            self.assertNotRegex(pick["title"], r"^\d{1,2}:\d{2}")

    def test_the_same_pick_is_learned_once(self):
        new = [{"title": "甲", "url": "https://a.tw/1"}]
        self.assertEqual(len(premarket.add_picks(premarket.add_picks([], new, "2026-12-24"), new, "2026-12-25")), 1)

    def test_picks_raise_similar_news(self):
        others = "山 海 河 湖 雨 風 雲 雪 花 草".split()
        items = [*(item(f"{o}邊舉辦說明活動{o}") for o in others), item("某藥廠癌症新療法通過審查")]
        self.assertEqual(self.rank(items, [{"date": "2026-12-01", "title": "癌症新療法獲准", "url": "https://a.tw/1"}])[0]["title"], items[-1]["title"])

    def test_todays_pick_is_printed_with_its_own_link_and_the_papers_time(self):
        pick = {"date": "2026-12-24", "title": "網通產業 迎三大升級商機", "url": "https://www.ctee.com.tw/news/1"}
        events = self.rank([item("網通產業迎三大升級商機", "工商時報", "2026-12-24T03:00:00+08:00")], [pick])
        self.assertEqual((len(events), events[0]["url"], events[0]["publishedAt"]), (1, pick["url"], "2026-12-24T03:00:00+08:00"))
        self.assertIn(events[0], premarket.choose(events, CONFIG))

    def test_one_event_from_three_papers_is_one_entry(self):
        events = self.rank([item("中鋼前11月大賺58億 本業爆發"), item("本業獲利走揚！中鋼前11月稅前大賺58億元", "鉅亨網"), item("鴻海砸392億擴產", "工商時報")])
        self.assertEqual(sorted(len(e["outlets"]) for e in events), [1, 2])

    def test_live_tickers_are_dropped_but_world_news_is_not(self):
        titles = [e["title"] for e in self.rank([item("盤中速報 - 精測股價殺至跌停"), item("集邦看淡 全球 AI 伺服器出貨下修")])]
        self.assertEqual(titles, ["集邦看淡 全球 AI 伺服器出貨下修"])

    def test_sections(self):
        for title, section in (("墨國打台灣 AI 伺服器供應鏈主意 牽動鴻海", "industry"), ("亞翔前11月新簽約3604億元", "company"),
                               ("國安基金銀彈衝1兆", "market"), ("美11月核心PCE 三年新高", "global"), ("沒有關鍵字的消息", "company")):
            self.assertEqual(premarket.section_of(title, self.namer.find(title), CONFIG), section, title)

    def test_monday_covers_the_weekend(self):
        self.assertEqual((premarket.days_back(datetime.fromisoformat("2026-12-28T06:00:00+08:00")), premarket.days_back(NOW)), (3, 1))

    def test_a_models_answer_is_checked_and_never_loses_a_pick(self):
        subjects = "稀土 房貸 航運 記憶體 電池 機器人 生技 鋼鐵 光通訊 金控 塑化 網通 面板 觀光".split()
        pick = {"date": "2026-12-24", "title": "國安基金銀彈衝1兆", "url": "https://a.tw/1"}
        events = self.rank([item(f"{s}消息") for s in subjects], [pick])
        at = next(n for n, e in enumerate(events) if e.get("picked"))
        good = {"summary": "總結", "picks": [{"n": n, "section": "market"} for n in range(len(events)) if n != at] + [{"n": 999, "section": "market"}, {"n": 1, "section": "x"}]}
        for answer, works in ((good, True), ({"summary": "總結", "picks": good["picks"][:3]}, False), (["x"], False)):
            with patch.object(premarket.gemini, "ask", lambda prompt, key, accept, waits, answer=answer: (accept(answer), "m")):
                written = premarket.ask_gemini(events, [pick], [], CONFIG, "key")
            self.assertEqual(bool(written), works)
            if works:
                self.assertEqual(len(written["items"]), len(events))
                self.assertIn(pick["url"], [i["url"] for i in written["items"]])

    def test_gemini_sees_only_cnyes_and_the_rules_place_the_other_papers(self):
        found = [item("稀土管制升溫", "鉅亨網"), item("記憶體報價再漲", "經濟日報"), item("光通訊訂單滿載", "工商時報")]
        picks = [{"date": "2026-12-01", "title": "外資大買", "url": "https://money.udn.com/money/story/1"},
                 {"date": "2026-12-01", "title": "台股創高", "url": "https://news.cnyes.com/news/id/1"}]
        seen = {}

        def ask(events, examples, tiles, config, key):
            seen.update(sources={e["source"] for e in events}, examples=[p["title"] for p in examples])
            return {"summary": "總結", "items": [{**events[0], "section": "global"}], "model": "m"}

        with patch.object(premarket, "ask_gemini", ask):
            made = premarket.edition(CONFIG, picks, {}, STOCKS, store.load_config("stocks"), {}, NOW, "key", (found, 1, 1))
        self.assertEqual(seen, {"sources": {"鉅亨網"}, "examples": ["台股創高"]})
        self.assertEqual(made["writtenBy"], "m")
        self.assertEqual({i["source"] for s in made["sections"] for i in s["items"]}, {"鉅亨網", "經濟日報", "工商時報"})

    def edition(self, title="鴻海擴產 <script>alert(1)</script>"):
        return premarket.edition(CONFIG, [], {}, STOCKS, store.load_config("stocks"), {}, NOW, "", ([item(title)], 1, 1))

    def test_feed_text_is_escaped_and_moves_are_shown(self):
        made = json.loads(json.dumps(self.edition()))
        page = premarket_page.page(made, "https://example.com/", "", True)
        self.assertNotIn("<script>alert", page)
        self.assertIn("▼2.50%", page)

    def test_roundup_only_stock_codes_are_saved_and_missing_codes_do_not_crash_render(self):
        stocks = {**STOCKS, "stocks": [*STOCKS["stocks"], {"code": "00929", "name": "復華台灣科技優息", "price": 20.0, "change": 1.25, "board": "上市"}]}
        roundup = item("〈台股盤前要聞〉00929換血聚焦半導體", "鉅亨網", "2026-12-24T05:10:00+08:00")
        made = premarket.edition(CONFIG, [], {}, stocks, store.load_config("stocks"), {}, NOW, "", ([item("國安基金銀彈衝1兆"), roundup], 1, 1))
        self.assertIn("00929", made["stocks"])
        page = premarket_page.page(made, "https://example.com/", "", True)
        self.assertIn("▲1.25%", page)
        # An archived edition written before this fix may omit a roundup stock from "stocks".
        del made["stocks"]["00929"]
        rendered = premarket_page.page(made, "https://example.com/", "", True)
        self.assertIn("00929換血聚焦半導體", rendered)

    def test_unfetched_us_stock_alias_is_ignored_without_error(self):
        made = premarket.edition(CONFIG, [], {}, STOCKS, store.load_config("stocks"), {}, NOW, "", ([item("輝達推出新款 AI 晶片")], 1, 1))
        self.assertEqual(made["sections"][0]["items"][0]["codes"], [])
        self.assertNotIn("NVDA", made["stocks"])

    def test_home_shows_only_an_edition_of_the_same_day(self):
        made, home = self.edition("鴻海擴產"), f"<main>{premarket_page.MARK}</main>"
        self.assertIn("鴻海擴產", premarket_page.fill_home(home, [made], "2026-12-24"))
        self.assertEqual(premarket_page.fill_home(home, [made], "2026-12-25"), "<main></main>")

    def run_script(self, found, answer):
        with tempfile.TemporaryDirectory() as folder, patch.object(premarket, "FOLDER", Path(folder)), patch.object(store, "ROOT", Path(folder)), \
                patch.object(store, "now_tst", lambda: NOW), patch.object(premarket, "collect", lambda *a: found), \
                patch.object(premarket, "ask_gemini", answer), patch.dict("os.environ", {"GEMINI_API_KEY": "key"}), \
                patch("sys.argv", ["update-premarket.py"]), redirect_stdout(io.StringIO()):
            try:
                script.main()
            except TimeoutError:
                pass
            return [json.loads(p.read_text(encoding="utf-8")) for p in Path(folder).glob("*.json")]

    def test_a_failed_collection_writes_nothing(self):
        self.assertEqual(self.run_script(([], 1, 9), lambda *a: None), [])

    def test_a_model_that_never_answers_still_leaves_an_edition(self):
        def stuck(*args):
            raise TimeoutError

        self.assertEqual([e["writtenBy"] for e in self.run_script(([item("鴻海擴產")], 1, 1), stuck)], ["rules"])


if __name__ == "__main__":
    unittest.main()
