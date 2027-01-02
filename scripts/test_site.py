"""The brief and the housing site must work together at any address, at a domain root or under a subpath."""

import colorsys
import importlib.util
import json
import re
import tempfile
import unittest
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urldefrag

from morning.layout import NAV
from morning.store import read_js

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_site", ROOT / "scripts" / "build-site.py")
build_site = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_site)


class Outline(HTMLParser):
    """Collects what the markup checks need: unclosed or stray tags, ids, and the ids other attributes point to."""

    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
    OPTIONAL_END = {"p", "li", "dt", "dd", "tr", "td", "th", "option", "thead", "tbody", "tfoot"}

    def __init__(self, text: str):
        super().__init__()
        self.open, self.stray, self.ids, self.refs = [], [], [], []
        self.feed(text)
        self.close()
        self.unclosed = [tag for tag in self.open if tag not in self.OPTIONAL_END]

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag not in self.VOID:
            self.open.append(tag)
        if attrs.get("id"):
            self.ids.append(attrs["id"])
        for name in ("aria-labelledby", "aria-describedby", "aria-controls", "for"):
            self.refs += (attrs.get(name) or "").split()
        if tag == "a" and (attrs.get("href") or "").startswith("#") and len(attrs["href"]) > 1:
            self.refs.append(attrs["href"][1:])

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        while self.open and self.open[-1] != tag and self.open[-1] in self.OPTIONAL_END:
            self.open.pop()
        if self.open and self.open[-1] == tag:
            self.open.pop()
        else:
            self.stray.append(f"</{tag}> at line {self.getpos()[0]}")


class SiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.out = Path(cls.temp.name) / "site"
        build_site.build("https://example.com/", cls.out)

    def test_every_local_link_leads_to_a_published_file(self):
        broken = []
        for page in self.out.rglob("*.html"):
            for target in re.findall(r'(?:href|src)="([^"$]+)"', page.read_text(encoding="utf-8")):
                if re.match(r"[a-z]+:|#|//", target):
                    continue
                path = unquote(urldefrag(target)[0].split("?")[0])
                self.assertFalse(path.startswith("/"), f"{page}: {target} breaks under a subpath")
                file = (page.parent / path).resolve()
                if not (file / "index.html" if file.is_dir() else file).is_file():
                    broken.append(f"{page.relative_to(self.out)} -> {target}")
        self.assertEqual(broken, [])

    def test_no_page_keeps_the_default_address(self):
        kept = [str(p.relative_to(self.out)) for p in self.out.rglob("*") if p.suffix in build_site.TEXT and "https://wakebriefing.com" in p.read_text(encoding="utf-8")]
        self.assertEqual(kept, [])

    def test_every_archived_day_has_a_page_and_the_home_page_carries_today(self):
        days = {p.stem for p in (ROOT / "archive").glob("*.md")}
        self.assertEqual(days, {p.stem for p in (self.out / "daily").glob("2*.html")})
        sitemap = (self.out / "sitemap.xml").read_text(encoding="utf-8")
        for day in days:
            self.assertIn(f"https://example.com/daily/{day}.html", sitemap)
        home = (self.out / "index.html").read_text(encoding="utf-8")
        day = read_js(self.out / "src" / "data" / "daily.js")
        self.assertNotIn("讀取今天的晨報", home)
        self.assertNotIn('id="summary"></p>', home)
        self.assertIn(f'data-ssr="{day["generatedAt"]}"', home)
        self.assertNotIn('id="stamp"></p>', home)
        self.assertIn(f'data-copy="https://example.com/daily/{day["date"]}.html"', home)
        self.assertNotIn('id="tiles" aria-label="昨晚行情"></ul>', home)
        self.assertNotIn('id="brief" aria-label="數字與重點"></dl>', home)
        if day.get("tiles"):
            self.assertIn(f'<span>{day["tiles"][0]["name"]}</span>', home)
        if day.get("watch"):
            self.assertIn("<dt>今天留意</dt>", home)
        brief_js = (self.out / "src" / "brief.js").read_text(encoding="utf-8")
        self.assertIn("lead?.dataset.ssr", brief_js)

    def test_fill_home_pre_renders_lead_and_guards_untrusted_links(self):
        template = (ROOT / "index.html").read_text(encoding="utf-8")
        sample = {
            "date": "2027-01-01",
            "generatedAt": "2027-01-01T06:05:00+08:00",
            "headline": "測試標題",
            "headlineUrl": "javascript:alert(1)",
            "summary": "測試摘要",
            "writtenBy": "rules",
            "tiles": [{"name": "美債 10 年", "price": "5.20%", "change": "+14 bps", "dir": "up", "level": 2, "note": "高於警戒線"}],
            "night": {"us": {"open": "2026-12-31T22:30:00+08:00", "close": "2027-01-01T05:00:00+08:00"}},
            "brief": [
                {"label": "美股", "text": "應被隱藏"},
                {"label": "資金", "text": "應被隱藏"},
                {"label": "台股先看", "text": "台積電 ADR 漲 1%", "url": "https://example.com/story"},
                {"label": "壞連結", "text": "只留文字", "url": "javascript:void(0)"},
            ],
            "watch": "觀察銅價",
        }
        rendered = build_site.pages.fill_home(template, sample, "https://wakebriefing.com/assets/social-card.png")
        self.assertIn('data-ssr="2027-01-01T06:05:00+08:00"', rendered)
        self.assertIn('<p class="stamp" id="stamp">2027年1月1日 星期五，06:05 更新</p>', rendered)
        self.assertIn('<h1 id="headline">測試標題</h1>', rendered)
        self.assertNotIn("javascript:", rendered)
        self.assertIn('<p class="by" id="by" hidden></p>', rendered)
        self.assertIn("<small>高於警戒線</small>", rendered)
        self.assertNotIn("應被隱藏", rendered)
        self.assertIn('<dd><a href="https://example.com/story" target="_blank" rel="noopener noreferrer">台積電 ADR 漲 1%</a></dd>', rendered)
        self.assertIn("<dt>壞連結</dt><dd>只留文字</dd>", rendered)
        self.assertIn("<dt>今天留意</dt><dd>觀察銅價</dd>", rendered)

        no_tiles = {**sample, "tiles": [], "writtenBy": "gemini", "headlineUrl": "https://example.com/lead"}
        rendered_no_tiles = build_site.pages.fill_home(template, no_tiles, "https://wakebriefing.com/assets/social-card.png")
        self.assertIn('<ul class="tiles" id="tiles" aria-label="昨晚行情" hidden></ul>', rendered_no_tiles)
        self.assertIn("<dt>美股</dt><dd>應被隱藏</dd>", rendered_no_tiles)
        self.assertIn('<p class="by" id="by">總結與翻譯由 AI 根據新聞標題整理', rendered_no_tiles)
        self.assertIn('<h1 id="headline"><a href="https://example.com/lead" target="_blank" rel="noopener noreferrer">測試標題</a></h1>', rendered_no_tiles)

    def test_search_engines_can_reach_every_page(self):
        sitemap = (self.out / "sitemap.xml").read_text(encoding="utf-8")
        locs = re.findall(r"<loc>([^<]+)</loc>", sitemap)
        self.assertEqual(len(locs), len(set(locs)))
        for page in ("", "daily/index.html", "weekly.html", "tw-kols.html", "about.html", "house/", "house/area/index.html"):
            self.assertIn(f"https://example.com/{page}", locs)
        archive = (self.out / "daily" / "index.html").read_text(encoding="utf-8")
        for day in (ROOT / "archive").glob("*.md"):
            self.assertIn(f'href="{day.stem}.html"', archive)

    def test_every_page_tells_search_engines_what_it_is(self):
        pages = sorted(p for p in self.brief_pages() if p.relative_to(self.out).as_posix() != "404.html")
        self.assertGreater(len(pages), 15)
        for path in pages:
            name = path.relative_to(self.out).as_posix()
            page = path.read_text(encoding="utf-8")
            for tag in ("<title>", '<meta name="description"', '<link rel="canonical" href="https://example.com/',
                        '<meta name="robots" content="max-image-preview:large" />', '<meta property="og:image"',
                        '<meta property="og:image:width" content="1200" />', '<meta property="og:site_name"', '<meta name="twitter:card"'):
                self.assertIn(tag, page, f"{name} lacks {tag}")
            blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL)
            self.assertTrue(blocks, f"{name} has no structured data")
            nodes = []
            for block in blocks:
                data = json.loads(block)
                nodes.extend(data["@graph"] if "@graph" in data else [data])
            by_type = {node["@type"]: node for node in nodes}
            canonical = re.search(r'<link rel="canonical" href="([^"]+)"', page)[1]
            if name != "index.html":
                self.assertIn("BreadcrumbList", by_type, f"{name} lacks BreadcrumbList")
                items = by_type["BreadcrumbList"]["itemListElement"]
                self.assertEqual([i["position"] for i in items], list(range(1, len(items) + 1)), name)
                self.assertEqual(items[0]["item"], "https://example.com/", name)
                self.assertEqual(items[-1]["item"], canonical, name)
            if name.startswith(("premarket/", "news/", "ai/")) or (name.startswith("daily/") and name != "daily/index.html"):
                self.assertIn('<meta property="og:type" content="article" />', page, name)
                self.assertIn('<meta property="article:published_time"', page, name)
                article = by_type.get("NewsArticle")
                self.assertIsNotNone(article, f"{name} lacks NewsArticle")
                self.assertTrue(article.get("datePublished"), name)
                self.assertTrue(article.get("dateModified"), name)
                self.assertTrue(article.get("isPartOf"), name)

    def test_housing_home_page_has_structured_data(self):
        page = (self.out / "house" / "index.html").read_text(encoding="utf-8")
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL)
        self.assertEqual(len(blocks), 1)
        types = {node["@type"] for node in json.loads(blocks[0])["@graph"]}
        self.assertLessEqual({"WebPage", "BreadcrumbList", "WebSite", "Organization"}, types)
        self.assertIn('"url": "https://example.com/house/"', blocks[0])  # the build sets the public address here too

    def test_every_housing_page_has_structured_data_and_preview_meta(self):
        housing = sorted((self.out / "house").rglob("*.html"))
        self.assertGreater(len(housing), 100)
        for path in housing:
            rel = str(path.relative_to(self.out))
            page = path.read_text(encoding="utf-8")
            for tag in ("<title>", '<meta name="description"', '<link rel="canonical" href="https://example.com/house/',
                        '<meta name="robots" content="max-image-preview:large"', '<meta property="og:image"',
                        '<meta property="og:image:width" content="1200"', '<meta property="og:image:height" content="630"',
                        '<meta name="twitter:card"'):
                self.assertIn(tag, page, f"{rel} lacks {tag}")
            blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL)
            self.assertEqual(len(blocks), 1, rel)
            graph = json.loads(blocks[0])["@graph"]
            by_type = {node["@type"]: node for node in graph}
            expected = ("CollectionPage" if rel in ("house/area/index.html", "house/insight/index.html")
                        else "Article" if rel.startswith("house/insight/") else "WebPage")
            self.assertLessEqual({expected, "BreadcrumbList", "WebSite", "Organization"}, set(by_type), rel)
            self.assertTrue(by_type[expected].get("dateModified"), rel)
            if expected == "Article":
                self.assertTrue(by_type["Article"].get("headline"), rel)
                self.assertTrue(by_type["Article"].get("datePublished"), rel)
                self.assertNotIn("breadcrumb", by_type["Article"], rel)
                self.assertIn('<meta property="og:type" content="article"', page, rel)
                self.assertIn('<meta property="article:published_time"', page, rel)
            else:
                self.assertIn('<meta property="og:type" content="website"', page, rel)

    def brief_pages(self):
        """Every page of the brief; the housing site under house/ has its own layout and tests."""
        return [p for p in self.out.rglob("*.html") if p.relative_to(self.out).parts[0] != "house"]

    def test_every_page_has_a_language_one_title_heading_and_a_skip_link_that_lands(self):
        for page in self.out.rglob("*.html"):
            text, name = page.read_text(encoding="utf-8"), page.relative_to(self.out)
            self.assertRegex(text, r'<html lang="zh-Hant', name)
            self.assertEqual(len(re.findall(r"<h1[ >]", text)), 1, name)
            target = re.search(r'<a class="skip" href="#([\w-]+)"', text)
            self.assertIsNotNone(target, f"{name} has no skip link")
            self.assertIn(f'id="{target[1]}"', text, f"{name}: the skip link leads nowhere")

    def test_housing_static_pages_mark_breadcrumbs_and_current_nav(self):
        static_pages = [p for p in (self.out / "house").rglob("*.html") if p.relative_to(self.out).as_posix() != "house/index.html"]
        self.assertGreater(len(static_pages), 100)
        for page in static_pages:
            text, rel = page.read_text(encoding="utf-8"), page.relative_to(self.out).as_posix()
            self.assertIn('<nav class="crumbs" aria-label="麵包屑">', text, rel)
            if rel in ("house/area/index.html", "house/insight/index.html"):
                self.assertIn('aria-current="page"', text, rel)
            else:
                self.assertNotIn('aria-current="page"', text, rel)

    def test_every_page_is_well_formed(self):
        for page in self.out.rglob("*.html"):
            outline = Outline(page.read_text(encoding="utf-8"))
            self.assertEqual((outline.stray, outline.unclosed), ([], []), page.relative_to(self.out))

    def test_ids_are_unique_and_every_reference_finds_one(self):
        # The housing home page is left out: its #budget style links are views of a single-page app, not ids.
        for page in self.brief_pages():
            outline = Outline(page.read_text(encoding="utf-8"))
            twice = [i for i, n in Counter(outline.ids).items() if n > 1]
            missing = sorted(set(outline.refs) - set(outline.ids))
            self.assertEqual((twice, missing), ([], []), page.relative_to(self.out))

    def test_every_site_menu_lists_every_section(self):
        expected = {(self.out / href).resolve() for href, _ in NAV}
        for page in self.brief_pages():
            menu = re.search(r'<nav aria-label="網站">(.*?)</nav>', page.read_text(encoding="utf-8"), re.DOTALL)
            if not menu:
                continue  # the weekly and YouTuber pages have their own masthead
            links = {(self.out / h.removeprefix("https://example.com/")) if h.startswith("https://") else (page.parent / h)
                     for h in re.findall(r'href="([^"]+)"', menu[1])}
            self.assertEqual({p.resolve() for p in links}, expected, page.relative_to(self.out))

    def test_a_missing_address_gets_a_page_with_full_links(self):
        page = (self.out / "404.html").read_text(encoding="utf-8")
        self.assertIn('<meta name="robots" content="noindex" />', page)
        self.assertNotIn("https://example.com/404.html<", (self.out / "sitemap.xml").read_text(encoding="utf-8"))
        # The page is served at any depth, so a relative link would point somewhere else.
        for target in re.findall(r'(?:href|src)="([^"]+)"', page):
            self.assertRegex(target, r"^(https://|#)", target)

    def test_the_briefs_scripts_and_styles_carry_their_content_hash(self):
        home = (self.out / "index.html").read_text(encoding="utf-8")
        for name in ("src/brief.css", "src/brief.js", "src/data/daily.js"):
            self.assertRegex(home, rf'"{re.escape(name)}\?v=[0-9a-f]{{10}}"')
        day = next((self.out / "daily").glob("2*.html")).read_text(encoding="utf-8")
        self.assertRegex(day, r'href="\.\./src/brief\.css\?v=[0-9a-f]{10}"')
        self.assertIn('href="style.css?v=', (self.out / "house" / "index.html").read_text(encoding="utf-8"))  # hand-numbered, untouched
        self.assertEqual(re.findall(r'\?v=\w+\?', home), [])

    def test_web_fonts_do_not_hold_up_the_first_paint(self):
        # Every page (brief and housing) shows in the fallback font at once (display=swap); the web font stylesheet loads alongside.
        for path in self.out.rglob("*.html"):
            page = path.read_text(encoding="utf-8")
            name = path.relative_to(self.out)
            links = re.findall(r'<link\b[^>]*fonts\.googleapis\.com/css2[^>]*>', page)
            self.assertTrue(links, f"{name} loads no web fonts")
            outside = [link for link in re.sub(r"<noscript>.*?</noscript>", "", page, flags=re.DOTALL).split("\n")
                       if "fonts.googleapis.com/css2" in link]
            for link in outside:
                self.assertIn('media="print" onload="this.media=\'all\'"', link, f"{name} blocks rendering on the font stylesheet")
            self.assertRegex(page, r'<noscript><link rel="stylesheet" href="https://fonts\.googleapis\.com/css2', f"{name} has no font fallback without JavaScript")

    def test_external_scripts_defer_and_images_declare_dimensions(self):
        # External scripts download in parallel without blocking HTML parsing; images declare width and height to prevent layout shift.
        seen_scripts, seen_images = 0, 0
        for path in self.out.rglob("*.html"):
            page, name = path.read_text(encoding="utf-8"), path.relative_to(self.out)
            head = page.split("</head>", 1)[0]
            for tag in re.findall(r"<script\b[^>]*\bsrc=[^>]*>", page):
                seen_scripts += 1
                self.assertRegex(tag, r"\b(?:defer|async)\b", f"{name} loads a parser-blocking script: {tag}")
                self.assertIn(tag, head, f"{name} discovers script late outside <head>: {tag}")
            for tag in re.findall(r"<img\b[^>]*>", page):
                seen_images += 1
                self.assertRegex(tag, r'\bwidth="\d+"', f"{name} image lacks width: {tag}")
                self.assertRegex(tag, r'\bheight="\d+"', f"{name} image lacks height: {tag}")
        self.assertGreater(seen_scripts, 50)
        self.assertGreaterEqual(seen_images, 3)

    def test_housing_home_lazy_loads_chart_and_secondary_view_scripts(self):
        # The landing view of /house/ does not draw charts or show the research/outlook tabs,
        # so Chart.js (~201 KB) and those secondary scripts load only when a user opens a tab that needs them.
        house_home = (self.out / "house" / "index.html").read_text(encoding="utf-8")
        for script in ("vendor/chart-4.4.4.umd.js", "research.js", "outlook.js"):
            self.assertNotIn(script, house_home, f"house/index.html should lazy-load {script}")
        app_js = (self.out / "house" / "app.js").read_text(encoding="utf-8")
        block = re.search(r"const SCRIPTS = \{(.*?)\};", app_js, re.DOTALL)
        self.assertIsNotNone(block, "house/app.js lacks SCRIPTS lazy-load map")
        lazy = dict(re.findall(r'(\w+)\s*:\s*"([^"]+)"', block[1]))
        self.assertEqual(set(lazy), {"chart", "research", "outlook"})
        for key, target in lazy.items():
            path = (self.out / "house" / target.split("?")[0]).resolve()
            self.assertTrue(path.is_file(), f"house/app.js SCRIPTS.{key} points to missing file {target}")
        research_js = (self.out / "house" / "research.js").read_text(encoding="utf-8")
        self.assertNotIn('addEventListener("DOMContentLoaded"', research_js, "house/research.js should not fetch on landing load")

    def test_housing_home_uses_compact_overview_json_on_landing(self):
        # The landing view of /house/ fetches a compact insight/overview.json (~8 KB) instead of the full
        # explore.json, news.json and project.json (~410 KB combined), loading explore.json only on search or other tabs.
        overview_path = self.out / "house" / "insight" / "overview.json"
        self.assertTrue(overview_path.is_file(), "house/insight/overview.json was not generated")
        overview = json.loads(overview_path.read_text(encoding="utf-8"))
        self.assertLessEqual({"window", "latest", "mix", "insights", "movers", "hot", "thermometer", "project", "news"}, set(overview))
        self.assertLess(overview_path.stat().st_size, 25_000)
        self.assertGreater(len(overview["insights"]), 0)
        self.assertLessEqual(len(overview["hot"]), 8)
        self.assertLessEqual(len(overview["news"]), 8)
        app_js = (self.out / "house" / "app.js").read_text(encoding="utf-8")
        self.assertIn('overview: "insight/overview.json"', app_js)
        self.assertIn('overview: { needs: ["overview"], render: renderOverview }', app_js)
        explore_js = (self.out / "house" / "explore.js").read_text(encoding="utf-8")
        self.assertIn("ensureExplore", explore_js)

    def test_ai_assistants_get_a_map_of_the_site(self):
        text = (self.out / "llms.txt").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# "))
        self.assertIn("https://example.com/daily/index.html", text)
        newest = max(p.stem for p in (ROOT / "archive").glob("????-??-??.md"))
        self.assertIn(f"https://example.com/daily/{newest}.html", text)

    def test_tsmc_adr_page_answers_the_morning_search(self):
        page = (self.out / "tsmc-adr.html").read_text(encoding="utf-8")
        newest = max(p.stem for p in (ROOT / "archive").glob("????-??-??.md"))
        self.assertIn(f'href="daily/{newest}.html"', page)
        self.assertRegex(page, r"換算台股約 NT\$[\d,]+")
        self.assertIn("https://example.com/tsmc-adr.html", (self.out / "sitemap.xml").read_text(encoding="utf-8"))

    def test_calendar_page_lists_upcoming_releases_in_taiwan_time(self):
        page = (self.out / "calendar.html").read_text(encoding="utf-8")
        self.assertIn("FAQPage", page)
        self.assertIn("https://example.com/calendar.html", (self.out / "sitemap.xml").read_text(encoding="utf-8"))
        self.assertIn('href="calendar.html"', (self.out / "index.html").read_text(encoding="utf-8"))
        self.assertNotIn("<!-- calendar:", (self.out / "index.html").read_text(encoding="utf-8"))

    def test_year_end_recap_is_published_and_linked_from_home(self):
        page = (self.out / "recap-2026.html").read_text(encoding="utf-8")
        self.assertIn("38,835.27", page)
        self.assertIn("https://example.com/assets/recap-2026.png", page)
        self.assertIn("https://example.com/recap-2026.html", (self.out / "sitemap.xml").read_text(encoding="utf-8"))
        self.assertIn('href="recap-2026.html"', (self.out / "index.html").read_text(encoding="utf-8"))
        self.assertTrue((self.out / "assets" / "recap-2026.png").is_file())

    def test_glossary_page_is_published_and_the_brief_links_to_it(self):
        page = (self.out / "glossary.html").read_text(encoding="utf-8")
        self.assertIn("DefinedTermSet", page)
        self.assertTrue(json.loads((self.out / "glossary.json").read_text(encoding="utf-8")))
        self.assertIn("https://example.com/glossary.html", (self.out / "sitemap.xml").read_text(encoding="utf-8"))
        self.assertIn("https://example.com/glossary.html", (self.out / "llms.txt").read_text(encoding="utf-8"))
        home = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="glossary.html"', home)
        self.assertRegex(home, r'src="src/glossary\.js\?v=[0-9a-f]{10}"')

    def test_indexnow_key_is_published(self):
        key = build_site.indexnow.KEY
        self.assertEqual((self.out / f"{key}.txt").read_text(encoding="utf-8"), key)

    def test_raw_housing_data_is_not_published(self):
        self.assertFalse((self.out / "house" / "raw").exists() or list(self.out.rglob("*.csv.gz")))

    def test_published_daily_js_drops_unused_fields(self):
        source = ROOT / "src" / "data" / "daily.js"
        published = self.out / "src" / "data" / "daily.js"
        self.assertLess(published.stat().st_size, source.stat().st_size)
        raw, slim = read_js(source), read_js(published)
        self.assertNotIn("health", slim)
        self.assertEqual(len(slim["voices"]), len(raw["voices"]))
        self.assertEqual(len(slim["stories"]), len(raw["stories"]))
        self.assertEqual(len(slim["market"]["quotes"]), len(raw["market"]["quotes"]))
        for quote in slim["market"]["quotes"]:
            self.assertNotIn("symbol", quote)
            self.assertNotIn("price", quote)
            if "status" in quote:
                self.assertEqual(quote["status"], "cached")
        for voice in slim["voices"]:
            self.assertNotIn("id", voice)
            self.assertNotIn("nameEn", voice)
            for item in voice["items"]:
                self.assertNotIn("id", item)
                self.assertNotIn("lang", item)
                if "outlets" in item:
                    self.assertIsInstance(item["outlets"], int)
                    self.assertGreater(item["outlets"], 1)
        for story in slim["stories"]:
            self.assertNotIn("id", story)
            self.assertNotIn("lang", story)
            self.assertNotIn("people", story)
            if "outlets" in story:
                self.assertIsInstance(story["outlets"], int)
                self.assertGreater(story["outlets"], 1)

    def test_slim_daily_keeps_cached_status_and_multi_outlet_counts(self):
        sample = {
            "date": "2026-12-28", "generatedAt": "2026-12-28T06:00:00+08:00", "headline": "H", "headlineUrl": "",
            "summary": "S", "watch": "W", "health": {"feedsOk": 1, "feedsTotal": 1},
            "market": {
                "coverage": {"fetched": 1, "unchanged": 0, "cached": 1, "unknown": 0, "missing": 0},
                "quotes": [
                    {"symbol": "^GSPC", "name": "S&P", "group": "美股", "price": 1.0, "priceDisplay": "1",
                     "change1d": 0.1, "change1dDisplay": "+0.1%", "change5d": 0.2, "change5dDisplay": "+0.2%",
                     "closes": [1, 2], "quoteAsOf": "2026-12-28T05:00:00+08:00", "status": "fetched"},
                    {"symbol": "^TWII", "name": "台股", "group": "台股", "price": 2.0, "priceDisplay": "2",
                     "change1d": -0.1, "change1dDisplay": "-0.1%", "change5d": 0.0, "change5dDisplay": "0%",
                     "closes": [2, 1], "quoteAsOf": "2026-12-27T13:30:00+08:00", "status": "cached"},
                ],
            },
            "voices": [
                {"id": "a", "group": "power", "name": "A", "nameEn": "A", "role": "R", "mentions": 3, "note": "N",
                 "items": [{"id": "1", "title": "T", "titleZh": "中文", "url": "https://a.test", "source": "X",
                            "publishedAt": "2026-12-28T01:00:00+08:00", "lang": "en", "kind": "statement", "outlets": ["X", "Y"]}]},
                {"id": "b", "group": "chips", "name": "B", "nameEn": "B", "role": "R2", "mentions": 0, "items": []},
            ],
            "stories": [
                {"id": "2", "title": "S1", "url": "https://b.test", "source": "Z", "publishedAt": "2026-12-28T02:00:00+08:00",
                 "lang": "zh", "topic": "ai", "outlets": ["Z"], "people": ["a"]},
            ],
        }
        slim = build_site.slim_daily(sample)
        self.assertNotIn("headlineUrl", slim)
        self.assertEqual(slim["watch"], "W")
        self.assertEqual(slim["market"]["coverage"], {"cached": 1, "missing": 0, "unknown": 0})
        self.assertNotIn("status", slim["market"]["quotes"][0])
        self.assertEqual(slim["market"]["quotes"][1]["status"], "cached")
        self.assertEqual(slim["voices"][0]["note"], "N")
        self.assertEqual(slim["voices"][0]["items"][0]["outlets"], 2)
        self.assertEqual(slim["voices"][0]["items"][0]["titleZh"], "中文")
        self.assertEqual(slim["voices"][1], {"group": "chips", "name": "B", "items": []})
        self.assertNotIn("outlets", slim["stories"][0])

    def test_stocks_data_is_indexed_and_sharded_for_on_demand_loading(self):
        source = ROOT / "src" / "data" / "stocks.json"
        index_path = self.out / "src" / "data" / "stocks-index.json"
        self.assertTrue(index_path.is_file(), "stocks-index.json was not generated")
        self.assertLess(index_path.stat().st_size, source.stat().st_size // 5)

        raw = json.loads(source.read_text(encoding="utf-8"))
        index = json.loads(index_path.read_text(encoding="utf-8"))
        boards = index["boards"]
        shards_count = index["shards"]
        self.assertEqual(shards_count, build_site.STOCK_SHARDS)
        self.assertEqual(len(index["stocks"]), len(raw["stocks"]))

        expected_news = {code: [raw["news"][i] for i in idxs if 0 <= i < len(raw["news"])]
                         for code, idxs in raw["newsByCode"].items() if idxs}
        expected_notices: dict[str, list[dict]] = {}
        for notice in raw["notices"]:
            expected_notices.setdefault(notice["code"], []).append(notice)

        shard_cache: dict[int, dict] = {}
        flagged = 0
        for row, orig in zip(index["stocks"], raw["stocks"]):
            code, name, price, change, board_idx = row[:5]
            self.assertEqual((code, name, price, change, boards[board_idx]),
                             (orig["code"], orig["name"], orig["price"], orig["change"], orig["board"]))
            has_detail = len(row) == 6 and row[5] == 1
            wants_detail = bool(expected_news.get(code) or expected_notices.get(code))
            self.assertEqual(has_detail, wants_detail, code)
            if has_detail:
                flagged += 1
                sid = build_site.stock_shard(code, shards_count)
                if sid not in shard_cache:
                    shard_file = self.out / "src" / "data" / "stocks" / f"{sid:02d}.json"
                    self.assertTrue(shard_file.is_file(), f"Missing shard {shard_file.name} for {code}")
                    shard_cache[sid] = json.loads(shard_file.read_text(encoding="utf-8"))
                entry = shard_cache[sid][code]
                self.assertEqual(len(entry.get("news", [])), len(expected_news.get(code, [])), code)
                self.assertEqual(len(entry.get("notices", [])), min(build_site.MAX_STOCK_NOTICES, len(expected_notices.get(code, []))), code)
        self.assertGreater(flagged, 0)

        mine_js = (self.out / "src" / "mine.js").read_text(encoding="utf-8")
        self.assertIn("src/data/stocks-index.json", mine_js)
        self.assertIn("src/data/stocks/${", mine_js)

    def test_shard_stocks_handles_edge_cases(self):
        sample = {
            "updated": "2026-12-31T06:00:00+08:00",
            "priceDates": {"上市": "2026-12-30", "美股": "2026-12-30"},
            "noticesThrough": "2026-12-30",
            "newsCodes": ["2330", "NVDA"],
            "newsUnread": [],
            "stocks": [
                {"code": "2330", "name": "台積電", "price": 1000.0, "change": 1.5, "board": "上市"},
                {"code": "NVDA", "name": "輝達", "price": 140.0, "change": -2.0, "board": "美股"},
                {"code": "0050", "name": "元大台灣50", "price": 200.0, "change": 0.5, "board": "上市"},
            ],
            "news": [
                {"title": "N1", "url": "https://a.test", "source": "S1", "at": "2026-12-31T01:00:00+08:00", "outlets": 1, "who": ""},
                {"title": "N2", "url": "https://b.test", "source": "S2", "at": "2026-12-31T02:00:00+08:00", "outlets": 3, "who": "黃仁勳"},
            ],
            "newsByCode": {"2330": [0], "NVDA": [1]},
            "notices": [
                *[{"code": "2330", "title": f"M{i}", "at": "2026-12-30T18:00:00+08:00", "text": "" if i == 0 else f"body {i}"} for i in range(7)],
                {"code": "9999", "title": "Delisted", "at": "2026-12-30T18:00:00+08:00", "text": "x"},
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data_dir = root / "src" / "data"
            data_dir.mkdir(parents=True)
            (data_dir / "stocks.json").write_text(json.dumps(sample, ensure_ascii=False), encoding="utf-8")
            build_site.shard_stocks(root, count=8)
            idx = json.loads((data_dir / "stocks-index.json").read_text(encoding="utf-8"))
            self.assertEqual(idx["boards"], ["上市", "美股"])
            self.assertEqual(idx["stocks"][0], ["2330", "台積電", 1000.0, 1.5, 0, 1])
            self.assertEqual(idx["stocks"][1], ["NVDA", "輝達", 140.0, -2.0, 1, 1])
            self.assertEqual(idx["stocks"][2], ["0050", "元大台灣50", 200.0, 0.5, 0])

            s_2330 = json.loads((data_dir / "stocks" / f"{build_site.stock_shard('2330', 8):02d}.json").read_text(encoding="utf-8"))["2330"]
            self.assertNotIn("outlets", s_2330["news"][0])
            self.assertNotIn("who", s_2330["news"][0])
            self.assertEqual(len(s_2330["notices"]), 5)
            self.assertNotIn("text", s_2330["notices"][0])
            self.assertEqual(s_2330["notices"][1]["text"], "body 1")

            s_nvda = json.loads((data_dir / "stocks" / f"{build_site.stock_shard('NVDA', 8):02d}.json").read_text(encoding="utf-8"))["NVDA"]
            self.assertEqual(s_nvda["news"][0]["outlets"], 3)
            self.assertEqual(s_nvda["news"][0]["who"], "黃仁勳")
            self.assertNotIn("notices", s_nvda)

            all_codes = {c for p in (data_dir / "stocks").glob("*.json") for c in json.loads(p.read_text(encoding="utf-8"))}
            self.assertEqual(all_codes, {"2330", "NVDA"})

    def test_site_stylesheets_meet_wcag_aa_contrast(self):
        # Every semantic foreground/background pair across the brief, weekly/KOL and housing stylesheets must pass WCAG 2.1 AA (4.5:1).
        def parse_color(text: str, under: tuple[float, float, float] | None = None) -> tuple[float, float, float]:
            text = re.sub(r"/\*.*?\*/", "", text).strip()
            if text.startswith("#"):
                raw = text[1:]
                if len(raw) == 3:
                    raw = "".join(ch * 2 for ch in raw)
                return tuple(int(raw[i:i + 2], 16) / 255 for i in (0, 2, 4))
            if m := re.fullmatch(r"hsl\(\s*([\d.]+)\s+([\d.]+)%\s+([\d.]+)%(?:\s*/\s*([\d.]+))?\s*\)", text):
                rgb = colorsys.hls_to_rgb(float(m[1]) / 360, float(m[3]) / 100, float(m[2]) / 100)
                if m[4] is not None and under is not None:
                    a = float(m[4])
                    return tuple(a * f + (1 - a) * b for f, b in zip(rgb, under))
                return rgb
            if m := re.fullmatch(r"rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)(?:\s*,\s*([\d.]+))?\s*\)", text):
                rgb = tuple(float(m[i]) / 255 for i in (1, 2, 3))
                if m[4] is not None and under is not None:
                    a = float(m[4])
                    return tuple(a * f + (1 - a) * b for f, b in zip(rgb, under))
                return rgb
            raise AssertionError(f"Unsupported color syntax: {text}")

        def contrast(c1: tuple[float, float, float], c2: tuple[float, float, float]) -> float:
            def lum(rgb: tuple[float, float, float]) -> float:
                lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
                return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

            l1, l2 = lum(c1), lum(c2)
            return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)

        def css_vars(css: str, selector: str) -> dict[str, str]:
            block = re.search(rf"{selector}\s*\{{([^}}]+)\}}", css)
            self.assertIsNotNone(block, f"Missing {selector}")
            return {m[1]: m[2].strip() for m in re.finditer(r"(--[\w-]+)\s*:\s*([^;]+);", block[1])}

        white = (1.0, 1.0, 1.0)

        # 1. Brief stylesheet (light & dark)
        brief = (self.out / "src" / "brief.css").read_text(encoding="utf-8")
        for label, sel in (("brief light", r":root"), ("brief dark", r'\[data-theme="dark"\]')):
            v = css_vars(brief, sel)
            for fg in ("--ink", "--soft", "--faint", "--sun", "--red", "--green"):
                for bg in ("--paper", "--card"):
                    ratio = contrast(parse_color(v[fg]), parse_color(v[bg]))
                    self.assertGreaterEqual(ratio, 4.5, f"{label}: {fg} on {bg} is {ratio:.2f}:1")

        # 2. Weekly & TW KOLs stylesheet (light & dark)
        weekly = (self.out / "src" / "weekly.css").read_text(encoding="utf-8")
        for label, sel in (("weekly light", r":root"), ("weekly dark", r'html\[data-theme="dark"\]')):
            v = css_vars(weekly, sel)
            surf = parse_color(v["--surface"])
            for fg in ("--ink", "--ink-secondary", "--ink-muted", "--navy", "--crimson", "--emerald", "--amber"):
                for bg in ("--bg", "--surface", "--bg-tinted"):
                    ratio = contrast(parse_color(v[fg]), parse_color(v[bg]))
                    self.assertGreaterEqual(ratio, 4.5, f"{label}: {fg} on {bg} is {ratio:.2f}:1")
            for fg, soft in (("--navy", "--navy-soft"), ("--crimson", "--crimson-soft"), ("--emerald", "--emerald-soft"), ("--amber", "--amber-soft")):
                ratio = contrast(parse_color(v[fg]), parse_color(v[soft], under=surf))
                self.assertGreaterEqual(ratio, 4.5, f"{label}: {fg} on {soft} is {ratio:.2f}:1")

        # 3. Housing stylesheet (all 204 pages under /house/)
        house = (self.out / "house" / "style.css").read_text(encoding="utf-8")
        v = css_vars(house, r":root")
        bg, bg2 = parse_color(v["--bg"]), parse_color(v["--bg-2"])
        card = parse_color(v["--card"], under=bg)
        for fg in ("--ink", "--ink-2", "--ink-3", "--teal", "--terra", "--good", "--warn", "--bad", "--info"):
            for bname, bcolor in (("--bg", bg), ("--card", card), ("--bg-2", bg2)):
                ratio = contrast(parse_color(v[fg]), bcolor)
                self.assertGreaterEqual(ratio, 4.5, f"house: {fg} on {bname} is {ratio:.2f}:1")
        for fg, bvar in (("--teal", "--teal-2"), ("--terra", "--terra-2"), ("--good", "--good-bg"), ("--warn", "--warn-bg"), ("--bad", "--bad-bg"), ("--info", "--info-bg")):
            ratio = contrast(parse_color(v[fg]), parse_color(v[bvar]))
            self.assertGreaterEqual(ratio, 4.5, f"house: {fg} on {bvar} is {ratio:.2f}:1")
        for pill_bg in ("--teal", "--good", "--warn", "--bad", "--info"):
            ratio = contrast(white, parse_color(v[pill_bg]))
            self.assertGreaterEqual(ratio, 4.5, f"house: white on {pill_bg} pill is {ratio:.2f}:1")

    def test_site_pages_follow_semantic_accessibility_rules(self):
        # Across every published page (brief + housing): no skipped headings, every <th> declares scope,
        # every <button> declares type, toggle/filter buttons declare aria-pressed, and form controls have labels.
        class Audit(HTMLParser):
            def __init__(self, text: str):
                super().__init__()
                self.headings, self.bad_buttons, self.bad_toggles, self.bad_th = [], [], [], []
                self.label_depth, self.seg_stack, self.label_fors, self.controls = 0, [], set(), []
                self.feed(text)
                self.close()

            def handle_starttag(self, tag, attrs):
                a = dict(attrs)
                classes = set((a.get("class") or "").split())
                if len(tag) == 2 and tag[0] == "h" and tag[1].isdigit():
                    self.headings.append(int(tag[1]))
                if tag == "label":
                    self.label_depth += 1
                    if a.get("for"):
                        self.label_fors.add(a["for"])
                if tag not in Outline.VOID:
                    self.seg_stack.append("seg" in classes)
                if tag == "th" and a.get("scope") not in {"col", "row", "colgroup", "rowgroup"}:
                    self.bad_th.append(self.getpos()[0])
                if tag == "button":
                    if a.get("type") not in {"button", "submit", "reset"}:
                        self.bad_buttons.append(self.getpos()[0])
                    if (any(self.seg_stack) or classes & {"chip", "seg-btn"}) and a.get("aria-pressed") not in {"true", "false"}:
                        self.bad_toggles.append(self.getpos()[0])
                if tag in {"input", "select", "textarea"} and a.get("type") != "hidden":
                    self.controls.append((tag, a.get("id", ""), self.label_depth > 0, bool(a.get("aria-label") or a.get("aria-labelledby"))))

            def handle_endtag(self, tag):
                if tag == "label" and self.label_depth:
                    self.label_depth -= 1
                if tag not in Outline.VOID and self.seg_stack:
                    self.seg_stack.pop()

        checked = 0
        for path in sorted(self.out.rglob("*.html")):
            checked += 1
            rel = path.relative_to(self.out).as_posix()
            audit = Audit(path.read_text(encoding="utf-8"))
            skips = [(a, b) for a, b in zip(audit.headings, audit.headings[1:]) if b > a + 1]
            self.assertEqual(skips, [], f"{rel} skips heading levels: {skips}")
            self.assertEqual(audit.bad_th, [], f"{rel} has <th> without scope at lines {audit.bad_th}")
            self.assertEqual(audit.bad_buttons, [], f"{rel} has <button> without type at lines {audit.bad_buttons}")
            self.assertEqual(audit.bad_toggles, [], f"{rel} has toggle button without aria-pressed at lines {audit.bad_toggles}")
            unlabeled = [c for c in audit.controls if not (c[2] or c[3] or (c[1] and c[1] in audit.label_fors))]
            self.assertEqual(unlabeled, [], f"{rel} has unlabeled form controls: {unlabeled}")
        self.assertGreater(checked, 200)

    def test_keyboard_focus_reduced_motion_and_dynamic_tables_are_accessible(self):
        # Every primary stylesheet declares focus-visible indicators and reduced-motion rules;
        # every JS-rendered table header declares scope; sortable table headers expose keyboard buttons and aria-sort.
        for css_rel in ("src/brief.css", "src/weekly.css", "house/style.css"):
            css = (self.out / css_rel).read_text(encoding="utf-8")
            self.assertIn(":focus-visible", css, f"{css_rel} lacks :focus-visible style")
            self.assertRegex(css, r"prefers-reduced-motion\s*:\s*reduce", f"{css_rel} lacks prefers-reduced-motion rule")

        for js_rel in ("house/app.js", "house/research.js", "house/outlook.js", "src/weekly.js", "src/tw-kols.js"):
            js = (self.out / js_rel).read_text(encoding="utf-8")
            missing_scope = re.findall(r"<th\b(?![^>]*\bscope=)[^>]*>", js)
            self.assertEqual(missing_scope, [], f"{js_rel} renders <th> without scope: {missing_scope}")

        for js_rel in ("house/app.js", "house/research.js"):
            js = (self.out / js_rel).read_text(encoding="utf-8")
            self.assertIn('button type="button" class="th-sort"', js, f"{js_rel} sortable headers must use a semantic button")
            self.assertIn("aria-sort=", js, f"{js_rel} sortable headers must expose aria-sort")
            self.assertIn("?.focus()", js, f"{js_rel} sortable headers should preserve keyboard focus after sorting")

        weekly = (self.out / "weekly.html").read_text(encoding="utf-8")
        self.assertIn("prefers-color-scheme: dark", weekly.split("</head>", 1)[0])
        self.assertIn('aria-current="page"', weekly)

    def test_housing_search_combobox_and_spa_titles_are_accessible(self):
        house_home = (self.out / "house" / "index.html").read_text(encoding="utf-8")
        self.assertRegex(
            house_home,
            r'<input[^>]*id="hm-q"[^>]*role="combobox"[^>]*aria-expanded="false"[^>]*aria-controls="hm-results"[^>]*aria-autocomplete="list"',
        )
        self.assertRegex(house_home, r'<div[^>]*id="hm-results"[^>]*role="listbox"[^>]*aria-label=')
        self.assertRegex(house_home, r'<p[^>]*id="hm-search-status"[^>]*aria-live="polite"')

        explore_js = (self.out / "house" / "explore.js").read_text(encoding="utf-8")
        for token in ("isComposing", "compositionend", "ArrowDown", "ArrowUp", "Escape", "aria-expanded", "aria-activedescendant", "aria-selected", 'role="option"'):
            self.assertIn(token, explore_js, f"house/explore.js missing combobox/IME support: {token}")

        house_css = (self.out / "house" / "style.css").read_text(encoding="utf-8")
        self.assertIn(".sr-only", house_css)
        self.assertIn('.results a[aria-selected="true"]', house_css)

        app_js = (self.out / "house" / "app.js").read_text(encoding="utf-8")
        self.assertIn("document.title =", app_js)
        self.assertIn("BASE_TITLE", app_js)

    def test_housing_area_pages_render_inline_svg_without_chartjs(self):
        # Every district page draws its quarterly price trend as build-time inline SVG instead of loading Chart.js (~205 KB).
        area_pages = sorted(p for p in (self.out / "house" / "area").glob("*.html") if p.name != "index.html")
        self.assertGreater(len(area_pages), 150)
        with_chart = 0
        for path in area_pages:
            page = path.read_text(encoding="utf-8")
            self.assertNotIn("chart-4.4.4.umd.js", page, f"{path.name} should not load Chart.js")
            if 'id="trend-data"' in page:
                with_chart += 1
                self.assertIn('<svg id="trend-svg"', page, f"{path.name} lacks inline SVG trend chart")
                self.assertIn('role="img"', page, f"{path.name} SVG lacks role=img")
                self.assertNotIn('<canvas id="trend"', page, f"{path.name} still uses canvas")
                self.assertIn("area.js?v=", page, f"{path.name} lacks area.js progressive enhancement")
        self.assertGreater(with_chart, 150)

    def test_dynamic_controls_preserve_focus_and_expose_accessible_names(self):
        # Dynamic interactive controls must keep keyboard focus across re-renders, label inputs/buttons, and announce status updates.
        kols_js = (self.out / "src" / "tw-kols.js").read_text(encoding="utf-8")
        self.assertRegex(kols_js, r'class="btn-star[^"]*"[^>]*aria-pressed="\$\{starred\}"[^>]*aria-label=')
        self.assertRegex(kols_js, r'class="kol-note-textarea"[^>]*aria-label=')
        self.assertRegex(kols_js, r'class="btn-delete-log"[^>]*aria-label=')
        self.assertIn('setAttribute("aria-current", "location")', kols_js)
        self.assertIn("target?.focus({ preventScroll: true })", kols_js)
        kols_html = (self.out / "tw-kols.html").read_text(encoding="utf-8")
        self.assertRegex(kols_html, r'id="twkol-feed-status"[^>]*aria-live="polite"')

        weekly_js = (self.out / "src" / "weekly.js").read_text(encoding="utf-8")
        self.assertIn('setAttribute("aria-current", "location")', weekly_js)
        self.assertIn("?.focus({ preventScroll: true })", weekly_js)
        weekly_html = (self.out / "weekly.html").read_text(encoding="utf-8")
        self.assertRegex(weekly_html, r'id="watchlist-progress"[^>]*aria-live="polite"')

        brief_js = (self.out / "src" / "brief.js").read_text(encoding="utf-8")
        self.assertIn("next.tabIndex = -1;", brief_js)
        self.assertIn("next.focus();", brief_js)

        recap = (self.out / "recap-2026.html").read_text(encoding="utf-8")
        self.assertIn('class="chips" role="group" aria-label="快速試試"', recap)
        self.assertIn('id="ret-error" role="alert"', recap)
        self.assertIn('aria-describedby="ret-error"', recap)
        self.assertIn('setAttribute("aria-invalid", "true")', recap)
        self.assertIn("clearInterval(timer)", recap)
        self.assertIn('rel="noopener noreferrer"', recap)

    def test_published_css_and_data_assets_are_minified_and_lossless(self):
        # Published CSS is minified without corrupting embedded data URIs or calc(), and published JS/JSON data is compact.
        for css_rel, src_path in (
            ("src/brief.css", ROOT / "src" / "brief.css"),
            ("src/weekly.css", ROOT / "src" / "weekly.css"),
            ("src/tw-kols.css", ROOT / "src" / "tw-kols.css"),
            ("house/style.css", ROOT / "house" / "site" / "style.css"),
        ):
            published = (self.out / css_rel).read_text(encoding="utf-8")
            source = src_path.read_text(encoding="utf-8")
            self.assertLess(len(published.encode("utf-8")), len(source.encode("utf-8")), css_rel)
            self.assertEqual(published.count("{"), published.count("}"), css_rel)
            if "data:image/svg+xml" in source:
                uri = re.search(r'url\("data:image/svg\+xml[^"]+"\)', source)[0]
                self.assertIn(uri, published, f"{css_rel} altered embedded data URI")
            for expr in re.findall(r"calc\([^)]+\)", source):
                self.assertIn(expr, published, f"{css_rel} altered {expr}")

        for filename, _ in build_site.COMPACT_JS_DATA:
            source = ROOT / "src" / "data" / filename
            published = self.out / "src" / "data" / filename
            self.assertLess(published.stat().st_size, source.stat().st_size, filename)
            self.assertEqual(read_js(published), read_js(source), filename)

        glossary_text = (self.out / "glossary.json").read_text(encoding="utf-8")
        self.assertNotIn("\n", glossary_text)
        self.assertTrue(json.loads(glossary_text))

        for name in ("broker_outlook.json", "research_cancel_2026.json"):
            source = ROOT / "house" / "site" / "data" / name
            published = self.out / "house" / "data" / name
            self.assertLess(published.stat().st_size, source.stat().st_size, name)
            self.assertEqual(json.loads(published.read_text(encoding="utf-8")), json.loads(source.read_text(encoding="utf-8")), name)

    def test_minify_css_preserves_strings_urls_calc_and_descendant_pseudos(self):
        cases = (
            ('a { content: "/* keep */  a : b"; }', 'a{content:"/* keep */  a : b";}'),
            ('div :hover { width: calc(100% - 8px); }', 'div :hover{width:calc(100% - 8px);}'),
            ('@media (max-width: 860px) and (min-width: 400px) { a, b { color: red; } }',
             '@media (max-width:860px) and (min-width:400px){a,b{color:red;}}'),
            ('body { background: url("data:image/svg+xml,%3Csvg width=\'10\' ; %3E") no-repeat; }',
             'body{background:url("data:image/svg+xml,%3Csvg width=\'10\' ; %3E") no-repeat;}'),
            ('a { background: url( https://example.com/a.png ) center; }',
             'a{background:url(https://example.com/a.png) center;}'),
            ('a/*comment*/b { border: 1px/*c*/solid red; }', 'a b{border:1px solid red;}'),
        )
        for raw, expected in cases:
            self.assertEqual(build_site.minify_css(raw), expected)

    def test_weekly_and_tw_kols_pre_render_hero_and_structured_data(self):
        # weekly.html and tw-kols.html must ship real above-the-fold content and fresh JSON-LD without waiting for JS.
        weekly_html = (self.out / "weekly.html").read_text(encoding="utf-8")
        editions_data = read_js(ROOT / "src" / "data" / "editions.js")
        latest = editions_data["editions"][0]
        self.assertNotIn("載入情報簡報中", weekly_html)
        self.assertIn(f'<h1 id="edition-title" class="hero-title">{latest["title"]}</h1>', weekly_html)
        self.assertIn(latest["subtitle"], weekly_html)
        self.assertIn(latest["executiveSummary"][0][:40], weekly_html)
        self.assertIn(latest["kpiStrip"][0]["value"], weekly_html)
        self.assertIn(f'<span id="nav-source-count">{len(latest["sources"])}</span>', weekly_html)
        weekly_ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', weekly_html, re.DOTALL)[1])
        weekly_page = next(n for n in weekly_ld["@graph"] if n["@type"] == "CollectionPage")
        self.assertEqual(weekly_page["dateModified"], latest["publishedDate"])
        self.assertEqual(len(weekly_page["hasPart"]), len(editions_data["editions"]))
        self.assertEqual(weekly_page["hasPart"][0]["headline"], latest["title"][:110])

        kols_html = (self.out / "tw-kols.html").read_text(encoding="utf-8")
        kols_data = read_js(ROOT / "src" / "data" / "tw-kols.js")
        self.assertNotIn("RSS 自動同步中", kols_html)
        self.assertIn(f'RSS 最後同步：{kols_data["updatedAt"]}', kols_html)
        self.assertIn(f'<span id="nav-kol-video-count">{len(kols_data["recentVideos"])}</span>', kols_html)
        self.assertIn("精選追蹤台灣頻道", kols_html)
        kols_ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', kols_html, re.DOTALL)[1])
        kols_page = next(n for n in kols_ld["@graph"] if n["@type"] == "CollectionPage")
        self.assertRegex(kols_page["dateModified"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+08:00$")

    def test_home_json_ld_sitemap_lastmod_and_readme_anchors(self):
        home = (self.out / "index.html").read_text(encoding="utf-8")
        day = read_js(self.out / "src" / "data" / "daily.js")
        self.assertIn('<meta name="google-site-verification" content="Dyy1lJoRTGr2OQK6jmTvxI5xP7xNg9d0wRB2ynpnetk" />', home)
        home_ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', home, re.DOTALL)[1])
        home_page = next(n for n in home_ld["@graph"] if n["@type"] == "WebPage")
        self.assertEqual(home_page["dateModified"], day["generatedAt"])
        self.assertEqual(home_page["url"], "https://example.com/")
        self.assertEqual(home_page["mainEntity"]["url"], f'https://example.com/daily/{day["date"]}.html')

        sitemap = (self.out / "sitemap.xml").read_text(encoding="utf-8")
        editions_data = read_js(ROOT / "src" / "data" / "editions.js")
        kols_data = read_js(ROOT / "src" / "data" / "tw-kols.js")
        kols_date = re.match(r"(\d{4}-\d{2}-\d{2})", kols_data["updatedAt"])[1]
        self.assertIn(f'<url><loc>https://example.com/</loc><lastmod>{day["date"]}</lastmod></url>', sitemap)
        self.assertIn(f'<url><loc>https://example.com/weekly.html</loc><lastmod>{editions_data["editions"][0]["publishedDate"]}</lastmod></url>', sitemap)
        self.assertIn(f'<url><loc>https://example.com/tw-kols.html</loc><lastmod>{kols_date}</lastmod></url>', sitemap)
        self.assertIn('<url><loc>https://example.com/recap-2026.html</loc><lastmod>2026-12-31</lastmod></url>', sitemap)

        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        headings = {re.sub(r"\s+", "-", h.strip()) for h in re.findall(r"^#{1,6}\s+(.+)$", readme, re.MULTILINE)}
        for page in self.out.rglob("*.html"):
            for anchor in re.findall(r'href="https://github\.com/JeffAPAC/ai-macro-intel-briefing#([^"]+)"', page.read_text(encoding="utf-8")):
                self.assertIn(unquote(anchor), headings, f"{page.relative_to(self.out)} links to missing README anchor #{anchor}")

    def test_housing_home_pre_renders_overview_and_guards_untrusted_news_links(self):
        house_home = (self.out / "house" / "index.html").read_text(encoding="utf-8")
        overview = json.loads((self.out / "house" / "insight" / "overview.json").read_text(encoding="utf-8"))
        meta = json.loads((self.out / "house" / "data" / "meta.json").read_text(encoding="utf-8"))
        lead = next(i for i in overview["insights"] if i["slug"] == "price-truth")

        self.assertIn(f'data-ssr="{meta["updated"]}|{overview["latest"]}"', house_home)
        self.assertIn(f'<h1 id="hm-title">{lead["title"]}</h1>', house_home)
        self.assertIn('data-url="https://example.com/house/insight/price-truth.html"', house_home)
        self.assertIn('<div class="fig-cap">全國預售大樓單價，一年變動</div>', house_home)
        self.assertIn(f'預售成交資料到 {overview["latest"]}', house_home)
        self.assertNotIn('id="hm-insights"></div>', house_home)
        self.assertNotIn('id="hm-up"></div>', house_home)
        self.assertNotIn('id="hm-down"></div>', house_home)
        self.assertNotIn('id="hm-hot"></ol>', house_home)
        self.assertNotIn('id="ov-news"></div>', house_home)
        self.assertIn("全台房市溫度計", house_home)
        self.assertIn("南港房市溫度計", house_home)
        ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', house_home, re.DOTALL)[1])
        webpage = next(n for n in ld["@graph"] if n["@type"] == "WebPage")
        self.assertRegex(webpage["dateModified"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+08:00$")

        app_js = (self.out / "house" / "app.js").read_text(encoding="utf-8")
        self.assertIn("dataset.ssr === ssrKey", app_js)
        self.assertIn("const safeUrl =", app_js)
        explore_js = (self.out / "house" / "explore.js").read_text(encoding="utf-8")
        self.assertIn("if (ssr) return;", explore_js)

        template = (ROOT / "house" / "site" / "index.html").read_text(encoding="utf-8")
        rendered = build_site.pages.fill_house_home(
            template,
            {
                **overview,
                "news": [
                    {"title": "安全連結", "link": "https://example.com/a", "source": "來源", "published": "2027-01-02T05:00+08:00", "first_seen": "2027-01-02T05:40+08:00"},
                    {"title": "壞連結", "link": "javascript:alert(1)", "source": "來源", "published": "2027-01-02T04:00+08:00"},
                ],
            },
            {"updated": "2027-01-02T05:40+08:00"},
        )
        self.assertNotIn("javascript:", rendered)
        self.assertIn('<span class="new">NEW</span><a href="https://example.com/a" target="_blank" rel="noopener noreferrer">安全連結</a>', rendered)
        self.assertIn("<div>壞連結</div>", rendered)

    def test_home_pre_renders_house_weekly_and_updown_without_extra_fetch(self):
        home = (self.out / "index.html").read_text(encoding="utf-8")
        house = json.loads((self.out / "house" / "data" / "home.json").read_text(encoding="utf-8"))
        day = read_js(self.out / "src" / "data" / "daily.js")

        self.assertIn('<button type="button" class="plain" id="updown">改成綠漲紅跌</button>', home)
        self.assertIn(f'<section class="wrap block" id="house" aria-labelledby="house-title" data-ssr="{house["updated"]}"', home)
        self.assertNotIn('id="house-facts"></dl>', home)
        self.assertNotIn('id="house-news"></ul>', home)
        if house.get("lead"):
            self.assertIn(f'<div><dt>房市</dt><dd><a href="#house">{house["lead"]}</a></dd></div>', home)
        if day.get("weekly"):
            weekly = day["weekly"]
            self.assertIn(f'<section class="wrap block weekly" id="weekly" data-ssr="{weekly["period"]}|{weekly["title"]}">', home)
            self.assertIn('loading="lazy" decoding="async" width="1344" height="756"', home)
            self.assertIn(weekly["title"], home)

        brief_js = (self.out / "src" / "brief.js").read_text(encoding="utf-8")
        self.assertIn("if (section?.dataset.ssr)", brief_js)
        self.assertIn("const safeHref =", brief_js)
        self.assertIn("section?.dataset.ssr === `${edition.period}|${edition.title}`", brief_js)

        # No visible button in any published page may be empty.
        for path in sorted(self.out.rglob("*.html")):
            text = path.read_text(encoding="utf-8")
            empty = [m[0] for m in re.finditer(r"<button\b[^>]*>\s*</button>", text) if "hidden" not in m[0]]
            self.assertEqual(empty, [], f"{path.relative_to(self.out)} has empty visible button: {empty}")

        # fill_home guards untrusted href/link/image values in housing and weekly data.
        template = (ROOT / "index.html").read_text(encoding="utf-8")
        sample_day = {
            "date": "2027-01-02", "generatedAt": "2027-01-02T06:00:00+08:00",
            "headline": "測試", "summary": "摘要", "tiles": [], "night": {}, "brief": [],
            "weekly": {"period": "1/1", "title": "週報標題", "subtitle": "副標", "image": "javascript:alert(1)"},
        }
        sample_house = {
            "updated": "2027-01-02T15:50+08:00",
            "lead": "同建案漲 0.8%。",
            "facts": [
                {"label": "安全相對", "value": "看房價", "text": "說明", "href": "house/insight/price-truth.html"},
                {"label": "安全錨點", "value": "看利率", "text": "說明", "href": "house/#rates"},
                {"label": "壞協定", "value": "只留文字", "text": "說明", "href": "javascript:alert(1)"},
                {"label": "壞路徑", "value": "只留文字二", "text": "說明", "href": "../escape"},
            ],
            "news": [
                {"title": "合法新聞", "link": "https://example.com/news", "source": "來源", "published": "2027-01-02T11:30+08:00"},
                {"title": "惡意新聞", "link": "javascript:void(0)", "source": "來源", "published": "2027-01-02T10:30+08:00"},
            ],
        }
        rendered = build_site.pages.fill_home(template, sample_day, "https://wakebriefing.com/assets/social-card.png", house=sample_house)
        self.assertNotIn("javascript:", rendered)
        self.assertNotIn("../escape", rendered)
        self.assertIn('<dd class="value"><a href="house/insight/price-truth.html">看房價</a></dd>', rendered)
        self.assertIn('<dd class="value"><a href="house/#rates">看利率</a></dd>', rendered)
        self.assertIn('<dd class="value">只留文字</dd>', rendered)
        self.assertIn('<dd class="value">只留文字二</dd>', rendered)
        self.assertIn('<a href="https://example.com/news" target="_blank" rel="noopener noreferrer">合法新聞</a>', rendered)
        self.assertIn('<li>惡意新聞<span class="meta">1/2 10:30，來源</span></li>', rendered)
        self.assertIn('<p class="stamp" id="house-stamp">1/2 15:50 更新</p>', rendered)
        self.assertNotIn("<img ", rendered)  # unsafe weekly image was omitted

    def test_address_is_normalised(self):
        self.assertEqual(build_site.normalise("http://wakebriefing.com"), "https://wakebriefing.com/")


if __name__ == "__main__":
    unittest.main()
