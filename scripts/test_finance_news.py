"""Run with: python3 -m unittest discover -s scripts"""

import json
import re
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from morning import finance_news, finance_news_page, store

NOW = datetime.fromisoformat("2026-12-27T06:05:00+08:00")
CONFIG = store.load_config("finance-news")
WORDS = re.compile(CONFIG["financeWords"], re.I)
CNYES = """<?xml version="1.0"?><rss version="2.0"><channel>
<item><title><![CDATA[央行理監事會後 新台幣升破32.5元]]></title><link>https://news.cnyes.com/news/id/1</link>
<description><![CDATA[新台幣今日強勢升值，終場收在32.48元，外資匯入熱錢。]]></description><pubDate>Sun, 27 Dec 2026 05:10:04 +0800</pubDate></item>
<item><title><![CDATA[鉅亨速報 - 盤中漲停股]]></title><link>https://news.cnyes.com/news/id/2</link><pubDate>Sun, 27 Dec 2026 05:00:00 +0800</pubDate></item>
<item><title><![CDATA[舊聞]]></title><link>https://news.cnyes.com/news/id/3</link><pubDate>Mon, 21 Dec 2026 05:00:00 +0800</pubDate></item>
</channel></rss>""".encode()
CNA = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>中研院上修明年經濟成長率</title><link href="https://www.cna.com.tw/news/afe/202612270001.aspx"/>
<updated>2026-12-27T04:00:00+08:00</updated><summary><![CDATA[中研院經濟所公布預測。]]></summary></entry>
<entry><title>美國聯準會會議紀錄顯示官員對降息看法分歧</title><link href="https://www.cna.com.tw/news/aopl/202612270002.aspx"/>
<updated>2026-12-27T03:00:00+08:00</updated><summary><![CDATA[會議紀錄公布。]]></summary></entry>
<entry><title>颱風動態</title><link href="https://www.cna.com.tw/news/ahel/202612270003.aspx"/><updated>2026-12-27T03:00:00+08:00</updated></entry>
<entry><title>球賽結果</title><link href="https://www.cna.com.tw/news/aspt/202612270004.aspx"/><updated>2026-12-27T03:00:00+08:00</updated></entry>
</feed>""".encode()
GNEWS = """<?xml version="1.0"?><rss><channel>
<item><title>國際金價續創新高 - 中央社 CNA</title><link>https://news.google.com/rss/articles/a</link><pubDate>Sat, 26 Dec 2026 21:00:00 GMT</pubDate>
<source url="https://www.cna.com.tw">中央社 CNA</source></item>
<item><title>別家的新聞 - 經濟日報</title><link>https://news.google.com/rss/articles/b</link><pubDate>Sat, 26 Dec 2026 21:00:00 GMT</pubDate>
<source url="https://money.udn.com">經濟日報</source></item>
</channel></rss>""".encode()


def gather():
    return (finance_news.feed(CNYES, CONFIG["feeds"][0], WORDS) + finance_news.feed(CNA, CONFIG["feeds"][1], WORDS)
            + finance_news.google_news(GNEWS))


class Sources(unittest.TestCase):
    def test_cna_keeps_the_economy_and_money_headlines_from_other_sections(self):
        urls = [c["url"] for c in finance_news.feed(CNA, CONFIG["feeds"][1], WORDS)]
        self.assertEqual([u.rsplit("/", 1)[1][:12] for u in urls], ["202612270001", "202612270002"])

    def test_google_news_keeps_only_outlets_that_allow_ai_input(self):
        found = finance_news.google_news(GNEWS)
        self.assertEqual([(c["source"], c["title"]) for c in found], [("中央社", "國際金價續創新高")])

    def test_collect_drops_old_and_blocked_items_and_counts_sources(self):
        answers = {CONFIG["feeds"][0]["url"]: CNYES, CONFIG["feeds"][1]["url"]: CNA}
        with patch.object(finance_news, "fetch", lambda url: answers.get(url, GNEWS)):
            items, ok, total = finance_news.collect(CONFIG, NOW)
        self.assertEqual((ok, total), (len(CONFIG["feeds"]) + len(CONFIG["searches"]),) * 2)
        titles = {i["title"] for i in items}
        self.assertIn("央行理監事會後 新台幣升破32.5元", titles)
        self.assertNotIn("舊聞", titles)
        self.assertFalse(any("速報" in t for t in titles))
        self.assertTrue(all(i["source"] in CONFIG["aiInput"] for i in items))

    def test_every_feed_name_is_an_outlet_that_allows_ai_input(self):
        self.assertTrue(all(f["name"] in CONFIG["aiInput"] for f in CONFIG["feeds"]))
        self.assertTrue(set(finance_news.HOSTS.values()) <= set(CONFIG["aiInput"]))
        self.assertFalse(set(CONFIG["alsoFrom"]) & set(CONFIG["aiInput"]))


class Writing(unittest.TestCase):
    def test_copied_catches_a_long_run_from_the_source(self):
        source = "新台幣今日強勢升值，終場收在32.48元，外資匯入熱錢。"
        self.assertTrue(finance_news.copied("消息指出新台幣今日強勢升值，終場收在32.48元。", [source]))
        self.assertFalse(finance_news.copied("外資資金流入，新台幣收盤升到 32.48 元。", [source]))

    def test_gemini_answer_is_checked_and_copied_summaries_are_dropped(self):
        pool = finance_news.shortlist(gather(), CONFIG)
        first = next(n for n, c in enumerate(pool) if c["summary"].startswith("新台幣"))
        answer = {"summary": "新台幣走強，金價創高。", "items": [
            {"ids": [str(first)], "title": "新台幣大漲", "summary": "新台幣今日強勢升值，終場收在32.48元", "why": "進口成本下降。", "section": "台灣經濟與台股"},
            *({"ids": [str(n)], "title": f"第{n}則", "summary": "自己寫的摘要。", "why": "", "section": "不存在"} for n in range(len(pool)) if n != first),
            {"ids": ["99"], "title": "沒有這個編號", "summary": "x"}]}
        with patch.object(finance_news.gemini, "ask", lambda prompt, key, accept: (accept(answer), "m")):
            written = finance_news.ask_gemini(pool, CONFIG, "key")
        self.assertEqual(written["writtenBy"], "m")
        self.assertEqual(written["items"][0]["summary"], "")  # copied, so dropped
        self.assertEqual(written["items"][0]["why"], "進口成本下降。")
        self.assertTrue(all(i["section"] in CONFIG["sections"] for i in written["items"]))
        self.assertNotIn("沒有這個編號", [i["title"] for i in written["items"]])

    def test_without_a_key_the_edition_lists_headlines_only(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(finance_news, "FOLDER", Path(folder)), \
                patch.object(finance_news, "PREMARKET", Path(folder)):
            made = finance_news.edition(CONFIG, (gather(), 5, 5), NOW, "")
        self.assertEqual(made["writtenBy"], "rules")
        self.assertTrue(made["items"] and all(i["summary"] == "" for i in made["items"]))
        self.assertFalse(finance_news.is_ready(made, NOW, True))
        self.assertTrue(finance_news.is_ready(made, NOW, False))

    def test_also_reported_links_the_papers_by_title_alone(self):
        items = [{"title": "新台幣大漲", "sources": [{"title": "央行理監事會後 新台幣升破32.5元"}]}]
        premarket = {"sections": [{"items": [
            {"title": "新台幣升破32.5元 央行理監事會後", "url": "https://news.google.com/rss/articles/x", "source": "經濟日報"},
            {"title": "新台幣升破32.5元", "url": "https://news.google.com/rss/articles/y", "source": "鉅亨網"},
            {"title": "記憶體報價續漲", "url": "https://news.google.com/rss/articles/z", "source": "工商時報"}]}]}
        with tempfile.TemporaryDirectory() as folder, patch.object(finance_news, "PREMARKET", Path(folder)):
            (Path(folder) / "2026-12-27.json").write_text(json.dumps(premarket, ensure_ascii=False), encoding="utf-8")
            finance_news.also_reported(items, "2026-12-27", CONFIG)
        self.assertEqual([a["name"] for a in items[0]["also"]], ["經濟日報"])


class BriefSummary(unittest.TestCase):
    def test_the_summary_skips_papers_that_forbid_ai_but_the_page_keeps_them(self):
        from morning import news
        feeds = store.load_config("feeds")
        voices = [{"id": "a", "items": [{"title": "x", "source": "經濟日報"}, {"title": "y", "source": "鉅亨網"}]}]
        stories = [{"title": "s1", "source": "工商時報"}, {"title": "s2", "source": "UDN"}, {"title": "s3", "source": "中央社"},
                   {"title": "s4", "source": "中時新聞網"}, {"title": "s5", "source": "自由財經"}, {"title": "s6", "source": "自由時報"}]
        ai_voices, ai_stories = news.for_ai(voices, stories, feeds)
        self.assertEqual([i["source"] for i in ai_voices[0]["items"]], ["鉅亨網"])
        self.assertEqual([s["title"] for s in ai_stories], ["s3"])
        self.assertEqual(len(voices[0]["items"]), 2)


class Pages(unittest.TestCase):
    def edition(self):
        return {"date": "2026-12-27", "generatedAt": "2026-12-27T06:05:00+08:00", "writtenBy": "m", "summary": "重點<b>",
                "items": [{"title": f"第{n}則", "summary": "摘要", "why": "原因" if n == 0 else "", "section": "國際與總經",
                           "sources": [{"name": "中央社", "title": "t", "url": "https://www.cna.com.tw/news/afe/1.aspx", "at": "2026-12-27T04:00:00+08:00"}],
                           "also": [{"name": "經濟日報", "title": "t", "url": "https://news.google.com/rss/articles/x"}] if n == 0 else []}
                          for n in range(5)]}

    def test_page_escapes_feed_text_and_links_every_source(self):
        page = finance_news_page.page(self.edition(), "https://example.com/news/", "", True)
        self.assertIn("重點&lt;b&gt;", page)
        self.assertIn("也有報導：", page)
        self.assertIn("為什麼重要", page)
        self.assertIn('aria-current="page"', page)

    def test_home_block_only_on_the_same_day(self):
        home = f"<main>{finance_news_page.MARK}</main>"
        self.assertIn("第3則", finance_news_page.fill_home(home, [self.edition()], "2026-12-27"))
        self.assertNotIn("第4則", finance_news_page.fill_home(home, [self.edition()], "2026-12-27"))
        self.assertEqual(finance_news_page.fill_home(home, [self.edition()], "2026-12-28"), "<main></main>")

    def test_no_edition_yet_still_writes_the_page(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(finance_news_page, "load_editions", list):
            self.assertEqual(finance_news_page.write(Path(folder)), [])
            self.assertTrue((Path(folder) / "news" / "index.html").exists())


if __name__ == "__main__":
    unittest.main()
