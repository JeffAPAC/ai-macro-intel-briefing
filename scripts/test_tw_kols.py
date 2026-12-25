"""The YouTubers' upload feed and the IndexNow ping. Run with: python3 -m unittest discover -s scripts"""

import subprocess
import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import indexnow
from morning import tw_kols

NOW = datetime.fromisoformat("2026-12-25T06:00:00+08:00")
PROFILE = {"id": "kol-a", "name": "財經甲", "channelId": "UC123", "category": "macro", "categoryLabel": "總經"}
FEED = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:media="http://search.yahoo.com/mrss/">
  <entry>
    <title>Fed &amp; 台積電</title>
    <link rel="alternate" href="https://www.youtube.com/watch?v=aaa"/>
    <published>2026-12-24T12:30:00+00:00</published>
    <media:group><media:description>這集談聯準會升息與台股走勢，一次說明白
訂閱頻道 https://example.com</media:description></media:group>
  </entry>
  <entry>
    <title>Shorts</title>
    <link rel="alternate" href="https://www.youtube.com/shorts/bbb"/>
    <published>2026-12-24T13:00:00+00:00</published>
  </entry>
  <entry>
    <title></title>
    <link rel="alternate" href="https://www.youtube.com/watch?v=no-title"/>
  </entry>
</feed>""".encode()


class TextTests(unittest.TestCase):
    def test_clean_text_unescapes_and_drops_tags(self):
        self.assertEqual(tw_kols.clean_text("  <b>台積電</b>&amp;\n  輝達 "), "台積電 & 輝達")
        self.assertEqual(tw_kols.clean_text(None), "")

    def test_publish_time_is_read_in_taiwan_time(self):
        self.assertEqual(tw_kols.parse_pub_date("2026-12-24T16:30:00Z", "x"), "2026-12-25 00:30")
        self.assertEqual(tw_kols.parse_pub_date("Thu, 24 Dec 2026 16:30:00 GMT", "x"), "2026-12-25 00:30")
        self.assertEqual(tw_kols.parse_pub_date("", "2026-12-25 06:00"), "2026-12-25 06:00")
        self.assertEqual(tw_kols.parse_pub_date("not a date at all", "x"), "not a date at all"[:16])

    def test_topic_comes_from_the_title_first(self):
        self.assertEqual(tw_kols.classify_topic("0050 還能買嗎"), "ETF與配置")
        self.assertEqual(tw_kols.classify_topic("聯準會降息之後"), "總經與央行")
        self.assertEqual(tw_kols.classify_topic("AI 泡沫要破了？"), "美股與AI")
        self.assertEqual(tw_kols.classify_topic("今天聊聊", "台積電法說會重點"), "台股與半導體")
        self.assertEqual(tw_kols.classify_topic("今天聊聊"), "市場綜合")
        # "ai" inside an English word is not AI.
        self.assertEqual(tw_kols.classify_topic("Daily email"), "市場綜合")

    def test_summary_skips_promotion_and_short_lines(self):
        desc = "嗨\n本集重點：外資連三賣，台股還能撐住嗎\n加入會員 訂閱頻道\n下集預告：高股息 ETF 怎麼挑"
        self.assertEqual(tw_kols.clean_summary(desc, "備用"), "本集重點：外資連三賣，台股還能撐住嗎 ｜ 下集預告：高股息 ETF 怎麼挑")
        self.assertEqual(tw_kols.clean_summary("訂閱 http://x", "備用"), "備用")
        self.assertEqual(tw_kols.clean_summary("", "備用"), "備用")


class FeedTests(unittest.TestCase):
    def test_entries_from_a_channel_feed(self):
        with patch.object(tw_kols, "http_get", return_value=FEED) as get:
            items = tw_kols.fetch_channel_entries(PROFILE, NOW)
        self.assertIn("channel_id=UC123", get.call_args[0][0])
        self.assertEqual([i["url"] for i in items], ["https://www.youtube.com/watch?v=aaa", "https://www.youtube.com/shorts/bbb"])
        first, short = items
        self.assertEqual((first["title"], first["publishedAt"], first["kolName"]), ("Fed & 台積電", "2026-12-24 20:30", "財經甲"))
        self.assertEqual(first["summary"], "這集談聯準會升息與台股走勢，一次說明白")
        self.assertEqual((first["isShort"], short["isShort"]), (False, True))
        self.assertTrue(short["summary"].startswith("財經甲 最新上架影片"))

    def test_a_profile_without_a_channel_is_skipped(self):
        with patch.object(tw_kols, "http_get") as get:
            self.assertEqual(tw_kols.fetch_channel_entries({"id": "x", "name": "x"}, NOW), [])
        get.assert_not_called()

    def test_video_ids_do_not_change_between_runs(self):
        # hash() is salted per process, so the old ids changed on every run and rewrote the data file.
        code = "from morning import tw_kols; print(tw_kols.video_id('https://www.youtube.com/watch?v=aaa'))"
        scripts = str(Path(__file__).parent)
        runs = {subprocess.run([sys.executable, "-c", code], cwd=scripts, capture_output=True, text=True, check=True).stdout for _ in range(2)}
        self.assertEqual(runs, {tw_kols.video_id("https://www.youtube.com/watch?v=aaa") + "\n"})
        self.assertNotEqual(tw_kols.video_id("https://a"), tw_kols.video_id("https://b"))

    def test_refresh_keeps_older_videos_and_survives_a_failed_channel(self):
        previous = {"recentVideos": [{"url": "https://www.youtube.com/watch?v=old", "publishedAt": "2026-12-01 08:00"},
                                     {"url": "https://www.youtube.com/watch?v=aaa", "publishedAt": "2026-12-24 20:30", "title": "舊標題"}]}
        config = {"profiles": [PROFILE, {**PROFILE, "id": "kol-b", "channelId": "UCbroken"}]}

        def get(url, timeout):
            if "UCbroken" in url:
                raise OSError("down")
            return FEED

        with patch.object(tw_kols, "http_get", side_effect=get), patch("sys.stderr"):
            payload, ok, total = tw_kols.refresh(config, previous, NOW)
        self.assertEqual((ok, total), (1, 2))
        urls = [v["url"] for v in payload["recentVideos"]]
        self.assertEqual(urls, ["https://www.youtube.com/shorts/bbb", "https://www.youtube.com/watch?v=aaa", "https://www.youtube.com/watch?v=old"])
        self.assertEqual(payload["recentVideos"][1]["title"], "Fed & 台積電")  # the fresh copy wins
        self.assertEqual(payload["health"], {"channelsOk": 1, "channelsTotal": 2, "fetchedCount": 2})


class IndexNowTests(unittest.TestCase):
    def test_changed_pages_put_the_newest_day_second(self):
        pages = indexnow.changed("https://example.com/", "2026-12-25")
        self.assertEqual(pages[:2], ["https://example.com/", "https://example.com/daily/2026-12-25.html"])
        self.assertEqual(len(pages), len(set(pages)))
        self.assertNotIn("https://example.com/daily/None.html", indexnow.changed("https://example.com/", None))


if __name__ == "__main__":
    unittest.main()
