"""Run with: python3 -m unittest discover -s scripts"""

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from morning import ai_diagram, ai_export, ai_learn, ai_learn_page, store

NOW = datetime.fromisoformat("2026-12-26T06:05:00+08:00")
CONFIG = store.load_config("ai-learn")
HN = json.dumps({"hits": [
    {"title": "Show HN: A local LLM agent that edits spreadsheets", "url": "https://example.com/agent", "points": 312, "num_comments": 140,
     "created_at_i": int(NOW.timestamp()) - 3600, "objectID": "1"},
    {"title": "My grandmother's bread recipe", "url": "https://example.com/bread", "points": 900, "num_comments": 10,
     "created_at_i": int(NOW.timestamp()) - 3600, "objectID": "2"},
    {"title": "Ask HN: How do you use Claude at work?", "url": None, "points": 80, "num_comments": 200,
     "created_at_i": int(NOW.timestamp()) - 7200, "objectID": "3"},
    {"title": "Retrained the model in a weekend", "url": "https://example.com/few", "points": 30, "num_comments": 2,
     "created_at_i": int(NOW.timestamp()) - 7200, "objectID": "4"}]}).encode()
HF = json.dumps([
    {"publishedAt": "2026-12-25T10:00:00.000Z", "paper": {"id": "2612.00001", "title": "Looped Transformers Think Longer", "upvotes": 48, "ai_summary": "Short."}},
    {"publishedAt": "2026-12-25T10:00:00.000Z", "paper": {"id": "2612.00002", "title": "A Quiet Paper", "upvotes": 2}}]).encode()
ATOM = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Prompt caching, explained</title><link rel="alternate" href="https://example.com/cache"/>
<published>2026-12-25T20:00:00+00:00</published><summary>&lt;p&gt;How caching cuts cost.&lt;/p&gt;</summary></entry>
<entry><title>An old post</title><link href="https://example.com/old"/><published>2026-11-01T00:00:00+00:00</published></entry></feed>"""
RADAR = """# GitHub Trending AI Radar — AI Digest

- **Last Updated**: 2026-12-25

| Repo | Category | Domain | Language | Heat | Added |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [a/fast](https://github.com/a/fast) | 高熱延續 | Agent Skills | Rust | 總星數 1,000（2026-12-25 同步；較前日 +1,037） | 2026-12-20 |
| [b/flat](https://github.com/b/flat) | 高熱延續 | 開發工具 | Go | 總星數 900（2026-12-25 同步；較前日 未知） | 2026-12-25 |
| [c/down](https://github.com/c/down) | 高熱延續 | 開發工具 | Go | 總星數 900（2026-12-25 同步；較前日 -30） | 2026-12-25 |
"""


def gather():
    items = ai_learn.hacker_news(HN, CONFIG["hackerNews"]) + ai_learn.hf_papers(HF, CONFIG["huggingFacePapers"])
    items += ai_learn.feed(ATOM, {"name": "Simon Willison", "kind": "做法"}) + ai_learn.radar(RADAR, CONFIG["radar"], NOW)
    return items


class SourceTests(unittest.TestCase):
    def test_hacker_news_keeps_ai_stories_with_enough_points_and_links_the_discussion(self):
        found = ai_learn.hacker_news(HN, CONFIG["hackerNews"])
        self.assertEqual([c["title"] for c in found], ["Show HN: A local LLM agent that edits spreadsheets", "Ask HN: How do you use Claude at work?"])
        self.assertEqual(found[1]["url"], "https://news.ycombinator.com/item?id=3")  # a text post links to its own thread
        self.assertIn("312 分", found[0]["heat"])

    def test_papers_need_votes_and_repos_need_a_measured_gain(self):
        self.assertEqual([c["url"] for c in ai_learn.hf_papers(HF, CONFIG["huggingFacePapers"])], ["https://huggingface.co/papers/2612.00001"])
        repos = ai_learn.radar(RADAR, CONFIG["radar"], NOW)
        self.assertEqual([c["title"] for c in repos], ["a/fast"])
        self.assertIn("1,037", repos[0]["heat"])

    def test_feed_summaries_are_plain_text(self):
        found = ai_learn.feed(ATOM, {"name": "Simon Willison", "kind": "做法"})
        self.assertEqual(found[0]["summary"], "How caching cuts cost.")

    def test_old_posts_are_dropped_and_one_broken_source_does_not_stop_the_rest(self):
        answers = {"hn.algolia.com": HN, "huggingface.co/api": HF, "simonwillison": ATOM, "raw.githubusercontent": RADAR.encode()}
        fake = lambda url: next((v for k, v in answers.items() if k in url), None)  # noqa: E731
        with patch.object(ai_learn, "fetch", fake):
            items, ok, total = ai_learn.collect(CONFIG, NOW)
        self.assertEqual((ok, total), (4, 3 + len(CONFIG["feeds"])))
        self.assertNotIn("An old post", [i["title"] for i in items])
        self.assertIn("Prompt caching, explained", [i["title"] for i in items])


class ChoosingTests(unittest.TestCase):
    def test_the_shortlist_merges_one_story_and_skips_what_ran_before(self):
        items = gather()
        twin = {**items[0], "id": "x", "url": "https://example.com/other", "source": "The Verge", "score": 1}
        pool = ai_learn.shortlist([*items, twin], CONFIG, {"https://example.com/cache"})
        self.assertNotIn(twin["url"], [c["url"] for c in pool])
        self.assertNotIn("https://example.com/cache", [c["url"] for c in pool])

    def test_gemini_answers_are_checked_against_the_candidates(self):
        pool = ai_learn.shortlist(gather(), CONFIG)
        answer = {"summary": "今天大家在聊本地代理。", "tip": "1", "items": [
            {"ids": ["0"], "title": "本地 LLM 代理幫你改試算表", "audience": "上班族", "tag": "工具", "what": "甲", "why": "乙", "try": "丙",
             "diagram": {"type": "flow", "title": "流程", "nodes": [{"label": "需求"}, {"label": "Agent"}, {"label": "試算表"}]}},
            {"ids": ["1", "0"], "title": "大家怎麼在工作上用 Claude", "audience": "老闆", "tag": "八卦", "what": "", "why": "", "try": ""},
            {"ids": ["99"], "title": "不存在的編號", "audience": "工程師"},
            {"ids": ["2"], "title": "English only title"},
            {"ids": ["3"], "title": "迴圈式 Transformer 想得更久", "audience": "工程師", "tag": "研究", "what": "", "why": "", "try": ""}]}
        with patch.object(ai_learn.gemini, "ask", lambda prompt, key, accept: (accept(answer), "m")):
            written = ai_learn.ask_gemini(pool, CONFIG, "key")
        self.assertEqual([i["title"] for i in written["items"]], ["本地 LLM 代理幫你改試算表", "大家怎麼在工作上用 Claude", "迴圈式 Transformer 想得更久"])
        self.assertEqual(len(written["items"][1]["sources"]), 1)  # an id used once is not reused
        self.assertEqual((written["items"][1]["audience"], written["items"][1]["tag"], written["tip"], written["writtenBy"]), ("都適合", "做法", 1, "m"))
        self.assertEqual(([n["label"] for n in written["items"][0]["diagram"]["nodes"]], written["items"][1]["diagram"]), (["需求", "Agent", "試算表"], None))

    def test_one_more_call_draws_only_the_missing_diagrams(self):
        items = [{"title": "甲", "what": "", "why": "", "try": "", "sources": [], "diagram": {"type": "layers", "nodes": [{"label": "a"}, {"label": "b"}]}},
                 {"title": "乙", "what": "", "why": "", "try": "", "sources": [], "diagram": None}]
        asked = []
        answer = {"1": {"type": "compare", "left": {"label": "以前", "items": ["手動"]}, "right": {"label": "現在", "items": ["自動"]}}, "0": {"type": "flow"}}

        def ask(prompt, key, accept):
            asked.append(prompt)
            return accept(answer), "m"

        with patch.object(ai_learn.gemini, "ask", ask):
            self.assertEqual(ai_learn.add_diagrams(items, "key"), 1)
            self.assertEqual(ai_learn.add_diagrams(items, "key"), 0)  # nothing missing: no call
        self.assertEqual((len(asked), items[1]["diagram"]["right"]["items"], items[0]["diagram"]["type"]), (1, ["自動"], "layers"))

    def test_without_a_key_the_edition_lists_the_most_discussed_in_their_own_words(self):
        with patch.object(ai_learn, "FOLDER", Path(tempfile.mkdtemp())):
            made = ai_learn.edition(CONFIG, (gather(), 4, 4), NOW, "")
        self.assertEqual((made["writtenBy"], made["tip"], made["date"]), ("rules", -1, "2026-12-26"))
        self.assertEqual(made["items"][0]["title"], "Show HN: A local LLM agent that edits spreadsheets")
        self.assertFalse(ai_learn.is_ready(made, NOW, True))
        self.assertTrue(ai_learn.is_ready(made, NOW, False))


class DiagramTests(unittest.TestCase):
    def test_only_the_three_shapes_with_enough_boxes_are_drawn(self):
        self.assertIsNone(ai_diagram.clean({"type": "flow", "nodes": [{"label": "a"}]}))
        self.assertIsNone(ai_diagram.clean({"type": "pie", "nodes": [{"label": "a"}] * 4}))
        self.assertIsNone(ai_diagram.clean({"type": "compare", "left": {"label": "x", "items": []}, "right": {"label": "y", "items": ["z"]}}))
        self.assertEqual(len(ai_diagram.clean({"type": "flow", "nodes": [{"label": str(n)} for n in range(8)]})["nodes"]), 6)

    def test_the_drawing_escapes_text_and_keeps_latin_words_whole(self):
        svg = ai_diagram.figure({"type": "layers", "title": "<t>", "nodes": [{"label": "<script>x</script>"}, {"label": "GitHub Actions 自動發布流程說明"}]})
        self.assertNotIn("<script>", svg)
        self.assertIn('role="img"', svg)
        self.assertTrue(all("GitHub" in line or "Actions" not in line for line in ai_diagram.wrap("GitHub Actions 自動發布流程說明", 15, 120)))
        self.assertEqual(ai_diagram.figure(None), "")


class PageTests(unittest.TestCase):
    def edition(self):
        source = {"name": "Hacker News", "title": "Show HN: <b>agent</b>", "url": "https://example.com/agent", "at": NOW.isoformat(),
                  "heat": "Hacker News 312 分", "discuss": "https://news.ycombinator.com/item?id=1"}
        items = [{"title": f"第{n}則", "audience": a, "tag": "工具", "what": "甲", "why": "乙", "try": "丙", "sources": [source],
                  "diagram": {"type": "flow", "title": "圖說", "nodes": [{"label": "甲"}, {"label": "乙"}, {"label": "丙"}]} if n else None}
                 for n, a in enumerate(("上班族", "工程師", "都適合"))]
        return {"date": "2026-12-26", "generatedAt": NOW.isoformat(), "summary": "今天的重點。", "items": items, "tip": 1, "writtenBy": "m",
                "health": {}}

    def test_the_page_escapes_feed_text_and_puts_the_tip_first(self):
        page = ai_learn_page.page(self.edition(), "https://example.com/ai/", "", True)
        self.assertNotIn("<b>agent</b>", page)
        self.assertLess(page.index("今天先試這個"), page.index("給上班族"))
        self.assertEqual(page.count("第1則"), 1)  # the tip is not listed twice
        self.assertIn("看網友討論", page)
        self.assertEqual(page.count('<figure class="ai-figure">'), 2)  # the item without a diagram shows none

    def test_the_home_block_shows_only_todays_edition(self):
        home = f"<main>{ai_learn_page.MARK}</main>"
        self.assertIn("第0則", ai_learn_page.fill_home(home, [self.edition()], "2026-12-26"))
        self.assertEqual(ai_learn_page.fill_home(home, [self.edition()], "2026-12-27"), "<main></main>")

    def test_before_the_first_edition_the_menu_link_still_finds_a_page(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(ai_learn_page, "load_editions", list):
            self.assertEqual(ai_learn_page.write(Path(folder)), [])
            self.assertIn("第一期", (Path(folder) / "ai" / "index.html").read_text(encoding="utf-8"))


    def test_other_ais_get_markdown_and_diagram_files_for_every_edition(self):
        edition = self.edition()
        with tempfile.TemporaryDirectory() as folder:
            ai_export.write(Path(folder), [edition])
            made = Path(folder) / "ai"
            latest = (made / "latest.md").read_text(encoding="utf-8")
            self.assertEqual(latest, (made / "2026-12-26.md").read_text(encoding="utf-8"))
            self.assertEqual(json.loads((made / "latest.json").read_text(encoding="utf-8"))["date"], "2026-12-26")
            self.assertEqual(sorted(p.name for p in (made / "diagrams").iterdir()), ["2026-12-26-2.svg", "2026-12-26-3.svg"])
            svg = (made / "diagrams" / "2026-12-26-2.svg").read_text(encoding="utf-8")
            self.assertIn("<style>", svg)  # colours travel with the file, it does not need the page's CSS
        self.assertIn("```mermaid\nflowchart TD\n  n0[\"甲\"]", latest)
        self.assertIn("n0 --> n1 --> n2", latest)
        self.assertIn("（今天先試這個）", latest)
        self.assertEqual(latest.count("```mermaid"), 2)  # the item without a diagram gets none
        compare = {"type": "compare", "title": "", "left": {"label": "舊", "items": ['說"好"']}, "right": {"label": "新", "items": ["快"]}}
        self.assertIn('left0["說#quot;好#quot;"]', ai_export.mermaid(compare))

if __name__ == "__main__":
    unittest.main()
