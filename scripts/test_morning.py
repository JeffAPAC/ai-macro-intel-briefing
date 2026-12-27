"""Run with: python3 -m unittest discover -s scripts"""

import io
import json
import re
import unittest
import urllib.error
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from morning import clock, compose, gemini, market, news, pages, publish, scorecard, stances, stocks, store

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime.fromisoformat("2026-12-22T06:30:00+08:00")
OLD = "2026-12-18T16:00:00-05:00"
NEW = "2026-12-22T05:43:54+08:00"


def quote(symbol, price=100.0, day=1.0, as_of=NEW, status="fetched", name="標的"):
    return {"symbol": symbol, "name": name, "group": "g", "price": price, "priceDisplay": str(price), "change1d": day,
            "change1dDisplay": f"{day:+.2f}%", "change5d": None, "change5dDisplay": "—", "quoteAsOf": as_of, "status": status, "closes": []}


def item(title, source="A", url=None, at="2026-12-22T05:00:00+08:00", lang="zh"):
    return news.make_item(title, url or f"https://example.com/{source}/{title}", source, at, lang)


class ClockTest(unittest.TestCase):
    def wait(self, time):
        found = clock.wait_for(datetime.fromisoformat(f"2026-12-24T{time}:00+08:00"))
        return None if found is None else found.total_seconds() / 60

    def test_an_early_start_waits_for_six(self):
        self.assertEqual((self.wait("00:10"), self.wait("05:17"), self.wait("06:00")), (350, 43, 0))

    def test_a_late_start_still_builds_in_the_morning_only(self):
        self.assertEqual((self.wait("10:40"), self.wait("14:00"), self.wait("17:17"), self.wait("00:09")), (0, None, None, None))


class MarketTests(unittest.TestCase):
    def test_newer_source_time_wins(self):
        self.assertEqual(market.merge_quote(quote("X", 2), quote("X", 1, as_of=OLD))["price"], 2)
        kept = market.merge_quote(quote("X", 2, as_of=OLD), quote("X", 1))
        self.assertEqual((kept["price"], kept["status"]), (1, "unchanged"))
        self.assertEqual(market.merge_quote(None, quote("X", 1))["status"], "cached")

    def test_same_instant_in_another_zone_is_unchanged(self):
        merged = market.merge_quote(quote("X", 6, as_of="2026-12-19T05:00:00+08:00"), quote("X", 5, as_of=OLD))
        self.assertEqual((merged["price"], merged["status"]), (5, "unchanged"))

    def test_coverage_counts_every_asset(self):
        assets = [{"symbol": s} for s in ("new", "same", "failed", "undated", "gone")]
        answers = {"new": quote("new"), "same": quote("same"), "undated": quote("undated", as_of=None)}
        with patch.object(market, "fetch_quote", lambda spec: answers.get(spec["symbol"])):
            board = market.refresh(assets, [quote("same"), quote("failed", as_of=OLD)])
        self.assertEqual(board["coverage"], dict.fromkeys(market.STATUSES, 1))

    def test_kept_values_are_shown_but_never_interpreted(self):
        board = {"quotes": [quote("^TNX", 5.2, status="cached"), quote("^GSPC", name="標普 500")]}
        text = json.dumps(compose.thirty_seconds(board, [], NOW, 4.75), ensure_ascii=False)
        self.assertNotIn("警戒線", text)
        self.assertIn("標普 500 漲 1.00%", text)

    def test_yields_move_in_points(self):
        self.assertEqual(market.change(5.01, 4.98, "pct"), 0.03)
        self.assertEqual(market.format_change(0.03, "pct"), "+3 bps")


class NewsTests(unittest.TestCase):
    def test_statement_needs_a_verb_after_the_name(self):
        self.assertEqual(news.classify("黃仁勳表示需求強勁", ["黃仁勳"]), "statement")
        self.assertEqual(news.classify("Congress moves to curb Trump’s power", ["Trump"]), "coverage")
        self.assertEqual(news.classify("Fed's Warsh says rates may rise", ["Warsh"]), "statement")
        self.assertIsNone(news.classify("Trumpet sales rise", ["Trump"]))

    def test_speaker_is_not_confused_with_other_speakers(self):
        for title, aliases in (
            ("眾議院通過法案、送交川普簽署 中國呼籲美國停止", ["川普"]), ("還得靠楊金龍「貸」一程", ["楊金龍"]),
            ("Inside Sam Altman’s compound with a ‘hidden bunker’", ["Altman"]), ("MIT校長對談哈薩比斯 座無虛席", ["哈薩比斯"]),
        ):
            self.assertEqual(news.classify(title, aliases), "coverage", title)
        for title, aliases in (
            ("黃仁勳年終信再向輝達員工致歉", ["黃仁勳"]), ("蘇姿丰：AMD在台投資逾100億美元", ["蘇姿丰"]),
            ("'We should not', Says Microsoft AI CEO Mustafa Suleyman", ["Suleyman"]), ("微軟執行長納德拉籲按成本價提供", ["納德拉"]),
        ):
            self.assertEqual(news.classify(title, aliases), "statement", title)

    def test_blocked_sources_and_phrases(self):
        rules = {"blockedSources": ["Farm"], "blockedPhrases": ["stock a buy"]}
        kept = news.allowed([item("a", "farm"), item("Is X Stock a Buy?"), item("b")], rules)
        self.assertEqual([i["title"] for i in kept], ["b"])

    def test_group_leads_with_the_preferred_outlet(self):
        merged = news.merge_coverage([item("日銀升息一碼", "甲", at="2026-12-22T06:00:00+08:00"), item("日銀升息一碼", "中央社")], ["中央社"])
        self.assertEqual(merged[0]["outlets"], ["中央社", "甲"])

    def test_publisher_suffix_is_removed(self):
        self.assertEqual(item("House passes bill - NBC News", "NBC News")["title"], "House passes bill")

    def test_unsafe_links_and_undated_items_are_dropped(self):
        self.assertIsNone(item("x", url="javascript:alert(1)"))
        self.assertIsNone(item("x", at=None))

    def test_same_event_is_merged_and_outlets_counted(self):
        merged = news.merge_coverage([item("黃仁勳年終信向員工致歉", "甲"), item("黃仁勳年終信再向員工致歉", "乙"), item("日銀升息一碼", "丙")])
        self.assertEqual(sorted(len(m["outlets"]) for m in merged), [1, 2])

    def test_untitled_posts_use_their_body(self):
        raw = b"""<rss><channel><item><title>[No Title] - Post from December 21</title><link>https://t.example/1</link>
        <pubDate>Mon, 21 Dec 2026 20:00:00 +0000</pubDate><description>&lt;p&gt;Rates should be LOWER&lt;/p&gt;</description></item></channel></rss>"""
        found = news.parse_feed(raw, "Truth Social")
        self.assertEqual((found[0]["title"], found[0]["publishedAt"]), ("Rates should be LOWER", "2026-12-22T04:00:00+08:00"))

    def test_original_posts_are_kept_only_when_relevant(self):
        person = next(p for p in store.load_config("people")["people"] if p["id"] == "trump")
        posts = [item("Tariffs are making us RICH", "T", lang="en"), item("The new Ballroom is beautiful, said everyone", "T", lang="en")]
        with patch.object(news, "fetch_feed", lambda url, *_: posts if url == person["primaryFeed"] else []):
            voice, _, _ = news.fetch_voice(person, {}, NOW)
        self.assertEqual([(i["title"], i["kind"]) for i in voice["items"]], [("Tariffs are making us RICH", "primary")])

    def test_old_news_is_ignored(self):
        self.assertEqual(news.recent([item("x", at="2026-12-20T05:00:00+08:00")], NOW, news.LOOKBACK["stories"]), [])


class ComposeTests(unittest.TestCase):
    def test_adr_converts_to_taipei_price(self):
        quotes = {"TSM": quote("TSM", 358.04, name="台積電 ADR"), "2330.TW": quote("2330.TW", 2145), "TWD=X": quote("TWD=X", 33.095)}
        self.assertIn("NT$2,370，比台北收盤高 10.5%", compose.adr_line(quotes))

    def test_holiday_is_named(self):
        board = {"quotes": [quote("^GSPC", as_of=OLD)]}
        self.assertIn("昨夜沒有交易，12/18 收盤", compose.thirty_seconds(board, [], NOW, 4.75)[0]["text"])

    def test_one_failed_index_is_not_a_holiday(self):
        board = {"quotes": [quote("^GSPC", status="cached"), quote("^IXIC", name="那斯達克")]}
        self.assertEqual(compose.thirty_seconds(board, [], NOW, 4.75)[0]["text"], "那斯達克漲 1.00%。")

    def test_summary_quotes_the_chinese_statement(self):
        items = [{**item("English post", lang="en"), "kind": "primary"}, {**item("川普宣布加稅"), "kind": "statement"}]
        voices = [{"id": "trump", "name": "川普", "mentions": 2, "items": items}]
        self.assertEqual(compose.thirty_seconds({"quotes": []}, voices, NOW, 4.75)[0]["text"], "川普。川普宣布加稅")

    def test_us_hours_in_taiwan_time(self):
        session = compose.us_session(NOW, {"^GSPC": quote("^GSPC")})
        self.assertEqual((session["open"][11:16], session["close"][11:16]), ("22:30", "05:00"))

    def test_leads_are_the_biggest_stories_about_different_things(self):
        def story(title, outlets):
            return {**item(title), "topic": "ai", "outlets": list(range(outlets)), "people": []}
        stories = [story("國會通過晶片出口管制法案", 9), story("晶片出口管制法案國會通過", 5), story("日銀升息一碼", 3)]
        board = {"quotes": []}
        self.assertEqual(compose.headline(board, stories)[0], "國會通過晶片出口管制法案")
        self.assertEqual([s["title"] for s in compose.lead_stories(stories)], ["國會通過晶片出口管制法案", "日銀升息一碼"])
        self.assertEqual(compose.headline({"quotes": [quote("^IXIC", name="那斯達克")]}, [story("小新聞", 1)])[0], "那斯達克漲 1.00%")

    def test_summary_does_not_repeat_the_headline(self):
        board = {"quotes": [quote("^GSPC"), quote("^IXIC"), quote("^SOX", day=-1.0), {**quote("^TNX", 5.01, 0.03), "priceDisplay": "5.01%"}]}
        stories = [{**item(t), "topic": "ai", "outlets": ["a"], "people": []} for t in ("國會通過晶片法案", "日銀升息一碼")]
        voices = [{"id": "x", "name": "黃仁勳", "mentions": 1, "items": [{**item("黃仁勳致歉"), "kind": "statement"}]}]
        self.assertEqual(compose.summary(board, voices, stories, NOW, 4.75),
                         "美股昨夜漲多跌少，美債 10 年殖利率升到 5.01%，高於警戒線。\n"
                         "最多媒體報導的是：國會通過晶片法案；日銀升息一碼。\n黃仁勳有公開發言。")
        stories[0]["outlets"] = ["a", "b", "c"]
        self.assertIn("除了上面這則頭條，還要知道：日銀升息一碼。", compose.summary(board, voices, stories, NOW, 4.75))
        self.assertEqual(compose.summary({"quotes": []}, [], [], NOW, 4.75), "")

    def test_malformed_model_output_is_rejected(self):
        for raw in (None, [], {"headline": 1}, {"headline": "x", "summary": "s", "brief": "y"}, {"headline": "x", "brief": [{"label": "a", "text": "b"}]}):
            self.assertIsNone(gemini.validate(raw))


class GeminiTests(unittest.TestCase):
    def ask(self, replies):
        """Run ask() against scripted replies: an int is an HTTP error."""
        calls = []

        def fake(model, *_):
            calls.append(model)
            reply = replies[len(calls) - 1]
            if isinstance(reply, int):
                raise urllib.error.HTTPError("", reply, "", None, None)
            return reply
        with patch.object(gemini, "request", fake):
            return gemini.ask("p", "k", lambda r: r, waits=(0, 0)), calls

    def test_busy_model_falls_back_and_bad_key_stops(self):
        (answer, model), calls = self.ask([503, 429, {"ok": 1}])
        self.assertEqual((answer, model, len(calls)), ({"ok": 1}, gemini.MODELS[2], 3))
        self.assertEqual(self.ask([403]), ((None, ""), gemini.MODELS[:1]))

    def test_only_text_not_in_traditional_chinese_is_translated(self):
        items = [item("Musk says yes", lang="en"), item("马斯克说可以"), item("馬斯克說可以"), item("特朗普談芯片")]
        with patch.object(gemini, "request", lambda *_: {"0": "馬斯克說好", "1": "馬斯克說可以", "9": "多的"}):
            gemini.translate(items, [], "k")
        gemini.localise(items)
        self.assertEqual([i.get("titleZh") for i in items], ["馬斯克說好", "馬斯克說可以", None, "川普談晶片"])

    def test_post_signature_is_dropped(self):
        self.assertEqual(item("Iran lost!!! President DONALD J. TRUMP", lang="en")["title"], "Iran lost!!!")

    def test_translations_survive_a_rerun(self):
        saved = {**item("Musk says yes", lang="en"), "titleZh": "馬斯克說好"}
        fresh = item("Musk says yes", lang="en")
        gemini.reuse_translations([fresh], {"voices": [{"items": [saved]}]})
        self.assertEqual(news.shown(fresh), "馬斯克說好")


class PublishTests(unittest.TestCase):
    def day(self, quotes):
        return {"date": "2026-12-22", "generatedAt": NOW.isoformat(), "headline": "a & b", "summary": "s", "watch": "",
                "brief": [{"label": "美股", "text": "<漲>"}], "voices": [], "stories": [], "market": {"quotes": quotes}}

    def test_rerun_never_replaces_a_newer_value(self):
        first = publish.update_history([], self.day([quote("^IXIC", 101), quote("BTC-USD", 91, as_of=OLD)]))
        second = publish.update_history(first, self.day([quote("^IXIC", 1, as_of=OLD), quote("BTC-USD", 92)]))
        self.assertEqual((len(second), second[0]["nasdaq"], second[0]["btc"]), (1, 101, 92))

    def test_rss_is_well_formed(self):
        from xml.etree import ElementTree
        root = ElementTree.fromstring(publish.rss(publish.update_history([], self.day([]))))
        self.assertEqual(root.findtext(".//item/title"), "2026-12-22｜a & b")
        self_link = root.find("channel/{http://www.w3.org/2005/Atom}link")
        self.assertEqual((self_link.get("rel"), self_link.get("href")), ("self", f"{store.SITE_URL}feed.xml"))
        self.assertEqual(root.findtext("channel/lastBuildDate"), root.findtext("channel/item/pubDate"))
        self.assertIsNotNone(ElementTree.fromstring(publish.rss([])).find("channel"))

    def test_compact_data_file_reads_back_the_same(self):
        import tempfile
        day = self.day([quote("^IXIC", 101)])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "daily.js"
            store.write_js(path, "DAILY_BRIEF", day, compact=True)
            text = path.read_text(encoding="utf-8")
            self.assertEqual(text.count("\n"), 1)  # every home page visit downloads it, so no indentation
            self.assertEqual(store.read_js(path), day)


class TileTests(unittest.TestCase):
    def tiles(self, *quotes):
        return compose.tiles({"quotes": list(quotes)}, 4.75)

    def test_colour_follows_what_is_printed(self):
        bond = {**quote("^TNX", 5.01, 0.001), "change1dDisplay": "+0 bps"}
        flat, up, down = self.tiles(quote("^GSPC", day=0.5), quote("^SOX", day=-4.57), bond)[::-1]
        self.assertEqual((flat["dir"], flat["level"], flat["note"]), ("flat", 0, "高於警戒線"))
        self.assertEqual((up["dir"], up["level"]), ("down", 3))
        self.assertEqual((down["dir"], down["level"]), ("up", 1))

    def test_a_cached_quote_gets_no_tile(self):
        self.assertEqual(self.tiles(quote("^GSPC", status="cached")), [])


class PageTests(unittest.TestCase):
    def test_feed_text_cannot_become_markup(self):
        nasty = 'a|b [c](d) *e* <img src=x onerror=alert(1)> "q"'
        text = f"## 新聞\n\n- [{publish.md(nasty)}](https://example.com/?a=1&b=2)（{publish.md('<b>台')}）"
        out = pages.body(text)
        self.assertNotIn("<img", out)
        self.assertNotIn("<b>", out)
        self.assertIn('href="https://example.com/?a=1&amp;b=2"', out)
        self.assertIn("a|b [c](d) *e* &lt;img", out)

    def test_table_and_long_post(self):
        out = pages.body("| 項目 | 價格 |\n| :-- | --: |\n| A \\| B | 1 |\n\n- " + "長" * 300 + "\n\n第二段")
        self.assertIn("<td>A | B</td><td>1</td>", out)
        self.assertEqual(out.count("<details>"), 1)
        self.assertIn("第二段", out)
        self.assertNotIn(":--", out)

    def test_readme_keeps_everything_outside_the_markers(self):
        day = {"date": "2026-12-22", "headline": "頭條", "summary": "總結", "tiles": sample_tiles()}
        out = publish.readme_today("前<!-- today -->\n舊\n<!-- /today -->後", day)
        self.assertTrue(out.startswith("前<!-- today -->\n**2026-12-22｜頭條**") and out.endswith("<!-- /today -->後"))
        self.assertNotIn("舊", out)
        self.assertEqual(publish.readme_today("沒有標記", day), "沒有標記")


def sample_tiles():
    return compose.tiles({"quotes": [quote("^GSPC", day=1.2)]}, 4.75)


class ConfigTests(unittest.TestCase):
    def test_people_are_complete_and_unique(self):
        config = store.load_config("people")
        groups = {g["id"] for g in config["groups"]}
        ids = [p["id"] for p in config["people"]]
        self.assertEqual(len(ids), len(set(ids)))
        for person in config["people"]:
            self.assertIn(person["group"], groups)
            self.assertTrue(person["aliases"] and person["queryZh"] and person["role"] and person["why"], person["id"])

    def test_docs_quote_the_real_number_of_people(self):
        count = len(store.load_config("people")["people"])
        for name in ("README.md", "index.html"):
            text = re.sub(r"<!-- today -->.*<!-- /today -->", "", (ROOT / name).read_text(encoding="utf-8"), flags=re.DOTALL)
            self.assertEqual(set(re.findall(r"(\d+) 位", text)), {str(count)}, name)


class TwKolsTests(unittest.TestCase):
    def test_tw_kols_config_channels_are_unique(self):
        from morning import tw_kols
        cfg = store.load_config("tw-kols")
        ids = [p["id"] for p in cfg["profiles"]]
        cids = [p["channelId"] for p in cfg["profiles"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(cids), len(set(cids)))
        for p in cfg["profiles"]:
            self.assertTrue(p["channelId"].startswith("UC"), p["id"])
            self.assertTrue(p["featuredVideos"], p["id"])
            # The stance map must not say something the table's own stance does not.
            allowed = {"bullish": {"bullish", "hold"}}.get(p["stance"], {p["stance"]})
            self.assertIn(p["stanceMap"]["group"], allowed, p["id"])
            self.assertTrue(p["stanceMap"]["name"] and p["stanceMap"]["why"], p["id"])
        self.assertEqual(tw_kols.classify_topic("EP475｜後量子密碼是什麼？"), "資安與政策")
        self.assertEqual(tw_kols.classify_topic("要買南亞還是台塑化？"), "台股與半導體")
        self.assertEqual(tw_kols.classify_topic("0050 受益人數破 400 萬"), "ETF與配置")


class StanceTests(unittest.TestCase):
    NOW = datetime(2026, 12, 27, 9, 0, tzinfo=store.TST)
    VIDEOS = [{"title": "新片", "url": "https://www.youtube.com/watch?v=a", "publishedAt": "2026-12-26 19:00", "isShort": False}]

    def setUp(self):
        self.addCleanup(patch.stopall)
        patch.object(stances.time, "sleep").start()

    def profile(self):
        return {"id": "x", "name": "頻道", "stance": "cautious", "stanceLabel": "謹慎", "stanceDate": "2026-12-20",
                "stanceMap": {"group": "cautious", "name": "某人", "why": "怕"}, "topicStances": dict.fromkeys(stances.TOPICS, "舊看法"),
                "featuredVideos": [{"date": "2026-12-20", "title": "舊片", "url": "u", "highlights": ["舊"]}],
                "stanceCheck": {"on": "2026-12-20", "status": "updated", "seenTo": "2026-12-20 19:00"}}

    def raw(self, group="bullish", **changes):
        return {"clear": True, "group": group, "label": "逢回布局", "why": "看好後市", "topics": {"taiwanStock": "看好台股", "ratesBonds": None},
                "evidence": [{"video": 1, "at": "3:05", "said": "他說拉回可以分批買"}], "videos": [{"video": 1, "points": ["談台股"]}], **changes}

    def review(self, profile, *answers, entries=None):
        with patch.object(gemini, "request", side_effect=answers):
            return stances.review(profile, self.VIDEOS if entries is None else entries, self.NOW, "2026-12-27", "key", set())

    def test_a_change_needs_two_viewings_that_agree(self):
        moved, unsure = self.profile(), self.profile()
        self.assertEqual(self.review(moved, self.raw(), self.raw()), "updated")
        self.assertEqual(moved["stanceChange"], {"from": "cautious", "to": "bullish", "on": "2026-12-27"})
        self.assertEqual(moved["stanceEvidence"][0]["url"], "https://www.youtube.com/watch?v=a&t=185s")
        self.assertEqual((moved["topicDates"]["taiwanStock"], moved["topicDates"]["ratesBonds"]), ("2026-12-26", "2026-12-20"))
        self.assertEqual(self.review(unsure, self.raw(), self.raw("neutral")), "unsure")
        self.assertEqual((unsure["stanceMap"]["group"], unsure["stanceDate"]), ("cautious", "2026-12-20"))
        self.assertNotIn("stanceChange", unsure)

    def test_without_evidence_the_earlier_stance_stays(self):
        for expected, answers, entries in (("no-video", (), []), ("unclear", ({"clear": False},), None), ("failed", (OSError("busy"),) * 9, None)):
            profile = self.profile()
            self.assertEqual(self.review(profile, *answers, entries=entries), expected)
            self.assertEqual((profile["stanceMap"], profile["stanceDate"]), (self.profile()["stanceMap"], "2026-12-20"))

    def test_the_first_review_marks_a_change_only_from_newer_videos(self):
        newer, same = self.profile(), {**self.profile(), "stanceDate": "2026-12-26"}
        for profile in (newer, same):
            del profile["stanceCheck"]
            self.assertEqual(self.review(profile, self.raw(), self.raw()), "updated")
        self.assertIn("stanceChange", newer)
        self.assertNotIn("stanceChange", same)

    def test_a_model_without_requests_left_is_not_asked_again(self):
        body = b'{"error": {"details": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}}'
        errors = [urllib.error.HTTPError("u", 429, "", {}, io.BytesIO(body)) for _ in stances.MODELS]
        self.assertFalse([m for m in stances.MODELS if "lite" in m])
        self.assertEqual(self.review(self.profile(), *errors), "failed")  # one more request would raise StopIteration

    def test_the_weekend_is_one_review_and_afternoons_are_left_alone(self):
        self.assertEqual(stances.review_day({"stanceReview": {"on": "2026-12-26"}}, self.NOW), "2026-12-26")
        self.assertEqual(stances.review_day({"stanceReview": {"on": "2026-12-20"}}, self.NOW), "2026-12-27")
        self.assertEqual(stances.run({"profiles": [self.profile()]}, self.NOW.replace(hour=15), "key"), {})

    def test_a_busy_channel_is_tried_again_in_the_same_run(self):
        config = {"profiles": [self.profile()]}
        busy = [OSError("busy")] * len(stances.MODELS)
        with patch.object(stances.tw_kols, "fetch_channel_entries", return_value=self.VIDEOS), \
                patch.object(gemini, "request", side_effect=[*busy, self.raw("cautious")]):
            self.assertEqual(stances.run(config, self.NOW, "key"), {"x": "updated"})
        self.assertEqual(config["stanceReview"], {"on": "2026-12-27"})

    def test_a_dead_feed_falls_back_to_the_videos_the_brief_saved(self):
        saved = [{**v, "kolId": "x"} for v in self.VIDEOS]
        with patch.object(stances.tw_kols, "fetch_channel_entries", side_effect=OSError("503")), \
                patch.object(gemini, "request", side_effect=[self.raw("cautious")]):
            self.assertEqual(stances.run({"profiles": [self.profile()]}, self.NOW, "key", saved=saved), {"x": "updated"})

    def test_answers_that_cannot_be_checked_are_refused(self):
        for bad in ({"evidence": []}, {"evidence": [{"video": 2, "at": "1:00", "said": "他說買"}]}, {"evidence": [{"video": 1, "at": "59:00", "said": "他說買"}]},
                    {"group": "moon"}, {"why": "这样说"}):
            self.assertIsNone(stances.validate(self.raw(**bad), self.VIDEOS), bad)

    def test_only_unfinished_channels_run_again_the_same_day(self):
        done, failed = self.profile(), self.profile()
        done["stanceCheck"] = {"on": "2026-12-27", "status": "unclear", "seenTo": ""}
        failed["stanceCheck"] = {"on": "2026-12-27", "status": "failed", "seenTo": ""}
        self.assertEqual(stances.pending([done, failed], "2026-12-27"), [failed])


class StockTests(unittest.TestCase):
    CONFIG = {"commonWords": ["統一"], "notStocks": ["東南亞"], "aliases": {"2330": ["台積"]}, "us": [{"symbol": "ARM", "name": "安謀", "aliases": ["Arm"]}],
              "blockedPatterns": store.load_config("stocks")["blockedPatterns"]}
    LISTED = [{"code": c, "name": n} for c, n in (("2330", "台積電"), ("1303", "南亞"), ("2408", "南亞科"), ("1216", "統一"), ("2327", "國巨*"), ("2434", "統懋"), ("0050", "元大台灣50"))]

    def find(self, title):
        return stocks.Matcher(self.LISTED, {s["code"] for s in self.LISTED}, self.CONFIG).find(title)

    def test_longer_names_win(self):
        self.assertEqual(self.find("南亞科營收創高"), ["2408"])
        self.assertEqual(self.find("東南亞設廠，南亞受惠"), ["1303"])
        self.assertEqual(self.find("Alarm maker beats Arm"), ["ARM"])

    def test_an_everyday_word_needs_its_code(self):
        self.assertEqual(self.find("兩岸統一議題升溫"), [])
        self.assertEqual(self.find("統一(1216)11月營收"), ["1216"])

    def test_a_share_count_is_not_a_code(self):
        self.assertEqual(self.find("遠百(2443)、群創(2434)"), [])
        self.assertEqual(self.find("0050大跌，國巨也跌"), ["2327", "0050"])

    def test_trading_tables_and_foreign_tickers_are_dropped(self):
        titles = ["《外資賣超21-8》國巨*(910)", "精測電子(300567.SZ)增資", "台积电发债", "《其他電》盟立通過資本支出"]
        self.assertEqual([i["title"] for i in stocks.readable([item(t) for t in titles], self.CONFIG)], titles[-1:])

    def test_change_is_against_the_previous_close(self):
        self.assertEqual(stocks.row("2330", "台積電", "2,065.00", "-80.0000", "1", "上市", None)["change"], -3.73)
        self.assertIsNone(stocks.row("1", "停牌", "--", "0", "0", "上市", None)["price"])

    def test_taiwan_year(self):
        self.assertEqual(stocks.roc_date("1151223"), "2026-12-23")
        self.assertIsNone(stocks.roc_date(""))

    def test_announcements_keep_three_days(self):
        old = [{"code": "1", "title": "a", "at": f"2026-12-{d}T10:00:00+08:00", "text": ""} for d in (18, 19, 21)]
        merged = stocks.merge_notices([old[2], {**old[2], "title": "b"}], old, NOW)
        self.assertEqual([(n["title"], n["at"][8:10]) for n in merged], [("a", "21"), ("b", "21"), ("a", "19")])

    def test_the_copy_with_the_full_text_replaces_the_early_one(self):
        early = {"code": "1", "title": "甲 公司公告", "at": "2026-12-21T10:00:00+08:00", "text": ""}
        full = {**early, "title": "甲公司公告", "text": "1.事實發生日"}
        for new, old in (([early], [full]), ([full], [early]), ([full, early], [])):
            self.assertEqual(stocks.merge_notices(new, old, NOW), [full])

    def test_a_search_google_refuses_is_tried_again(self):
        answers = {"a": [[]], "b": [None, None, []], "c": [None, None, None]}
        with patch.object(stocks, "google_news", side_effect=lambda q, _: q), patch.object(stocks.time, "sleep"), \
                patch.object(stocks, "fetch_feed", side_effect=lambda q, *_: answers[q].pop(0)):
            self.assertEqual(stocks.search(["a", "b", "c"]), [[], [], None])

    def test_every_covered_stock_is_in_one_search(self):
        plan = stocks.queries(self.LISTED, self.CONFIG)
        self.assertEqual(sorted(c for _, codes in plan for c in codes), sorted([s["code"] for s in self.LISTED] + ["ARM"]))

    def test_broken_lines_are_joined(self):
        self.assertEqual(stocks.one_line("取得Foxconn EV \r\nHoldings B.V.股權"), "取得Foxconn EV Holdings B.V.股權")
        self.assertEqual(stocks.one_line("簽訂\r\n合約"), "簽訂合約")

    def test_what_a_person_said_comes_first_and_urls_are_stored_once(self):
        said = {**item("黃仁勳：台積很重要"), "who": "黃仁勳", "outlets": ["A"]}
        plain = [item("台積電與南亞科合作", "B")]
        news_items, index = stocks.pick_news([*plain, said], stocks.Matcher(self.LISTED, {"2330", "2408"}, self.CONFIG), [], 4)
        self.assertEqual([news_items[i].get("who") for i in index["2330"]], ["黃仁勳", None])
        self.assertEqual(len(news_items), 2)

    def test_the_published_file_is_consistent(self):
        data = json.loads(store.STOCKS_JSON.read_text(encoding="utf-8"))
        codes = [s["code"] for s in data["stocks"]]
        self.assertEqual(len(codes), len(set(codes)))
        for code, places in data["newsByCode"].items():
            self.assertIn(code, codes)
            self.assertTrue(all(0 <= p < len(data["news"]) for p in places))
        self.assertTrue(all(news.is_web_url(n["url"]) for n in data["news"]))


class ScorecardTests(unittest.TestCase):
    NOW = datetime(2027, 1, 25, 7, 0, tzinfo=store.TST)

    def config(self, group="bullish", status="updated", on="2026-12-26", category="macro"):
        return {"profiles": [{"id": "x", "category": category, "stanceMap": {"group": group}, "stanceCheck": {"on": on, "status": status},
                              "stanceEvidence": [{"date": "2026-12-26", "said": "拉回可以買", "url": "https://www.youtube.com/watch?v=a&t=5s"}]}]}

    def call(self, group="bullish"):
        calls = []
        scorecard.record(calls, self.config(group))
        return calls[0]

    def test_each_review_counts_once_and_only_with_evidence(self):
        calls = []
        for config in (self.config(), self.config("bearish"), self.config(on="2027-01-02", status="unclear"), self.config(on="2027-01-09")):
            scorecard.record(calls, config)
        self.assertEqual([(c["review"], c["group"]) for c in calls], [("2026-12-26", "bullish"), ("2027-01-09", "bullish")])
        untimed = self.config(on="2027-01-16")
        untimed["profiles"][0]["stanceEvidence"] = []
        scorecard.record(calls, untimed)
        self.assertEqual(len(calls), 2)

    def test_a_view_is_settled_after_four_weeks_and_then_frozen(self):
        prices = [("2026-12-24", 90.0), ("2026-12-25", 100.0)]
        bull, bear, hold = self.call(), self.call("bearish"), self.call("hold")
        scorecard.settle(bull, prices)
        self.assertNotIn("start", bull)  # Friday's close counts only once a later one shows the weekend was shut
        for call in (bull, bear, hold):
            scorecard.settle(call, [*prices, ("2026-12-28", 98.0)])
        self.assertEqual((bull["start"], bull["change"], "hit" in bull), (["2026-12-25", 100.0], -2.0, False))
        for call in (bull, bear, hold):
            scorecard.settle(call, [*prices, ("2026-12-28", 98.0), ("2027-01-25", 105.0), ("2027-01-26", 80.0)])
        self.assertEqual((bull["hit"], bear["hit"], bull["latest"]), (True, False, ["2027-01-25", 105.0]))
        self.assertNotIn("hit", hold)
        frozen = dict(bull)
        scorecard.settle(bull, [*prices, ("2027-01-25", 50.0)])
        self.assertEqual(bull, frozen)

    def test_a_session_under_way_is_not_a_close(self):
        opened = int(datetime(2027, 1, 25, 9, 0, tzinfo=store.TST).timestamp())
        result = {"meta": {"gmtoffset": 28800, "currentTradingPeriod": {"regular": {"start": opened, "end": opened + 16200}}},
                  "timestamp": [opened - 2 * 86400, opened - 86400, opened], "indicators": {"quote": [{"close": [1.0, None, 3.0]}]}}
        self.assertEqual(scorecard.closes(result, self.NOW.replace(hour=11)), [("2027-01-23", 1.0), ("2027-01-24", None)])
        self.assertEqual(scorecard.closes(result, self.NOW.replace(hour=16)), [("2027-01-23", 1.0), ("2027-01-24", None), ("2027-01-25", 3.0)])
        self.assertEqual(scorecard.closes(result, self.NOW + timedelta(days=9)), [("2027-01-23", 1.0), ("2027-01-25", 3.0)])

    def test_a_missing_close_is_waited_for(self):
        call = self.call()
        scorecard.settle(call, [("2026-12-24", 90.0), ("2026-12-25", None), ("2026-12-28", 98.0)])
        self.assertNotIn("start", call)
        start = [("2026-12-25", 100.0)]
        scorecard.settle(call, [*start, ("2027-01-22", 101.0), ("2027-01-25", None), ("2027-01-26", 90.0)])
        self.assertNotIn("hit", call)
        scorecard.settle(call, [*start, ("2027-01-25", 104.0), ("2027-01-26", 90.0)])
        self.assertEqual((call["hit"], call["change"]), (True, 4.0))

    def test_a_failed_quote_keeps_the_view_waiting(self):
        with patch.object(store, "load_scorecard", return_value={}), patch.object(scorecard, "http_get", side_effect=OSError("down")):
            card = scorecard.update(self.config(category="usTech"), self.NOW)
        self.assertEqual((card["calls"][0]["market"], "hit" in card["calls"][0]), ("^IXIC", False))


if __name__ == "__main__":
    unittest.main()
