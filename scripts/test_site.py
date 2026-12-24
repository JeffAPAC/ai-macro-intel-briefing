"""The brief and the housing site must work together at any address, at a domain root or under a subpath."""

import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote, urldefrag

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_site", ROOT / "scripts" / "build-site.py")
build_site = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_site)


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
        self.assertNotIn("讀取今天的晨報", home)
        self.assertNotIn('id="summary"></p>', home)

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
        for name in ("index.html", "weekly.html", "tw-kols.html", "about.html", "daily/index.html", "tsmc-adr.html", "calendar.html", *(f"daily/{p.name}" for p in (self.out / "daily").glob("2*.html"))):
            page = (self.out / name).read_text(encoding="utf-8")
            for tag in ("<title>", '<meta name="description"', '<link rel="canonical" href="https://example.com/', '<meta property="og:image"'):
                self.assertIn(tag, page, f"{name} lacks {tag}")
            for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL):
                json.loads(block)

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

    def test_indexnow_key_is_published(self):
        key = build_site.indexnow.KEY
        self.assertEqual((self.out / f"{key}.txt").read_text(encoding="utf-8"), key)

    def test_raw_housing_data_is_not_published(self):
        self.assertFalse((self.out / "house" / "raw").exists() or list(self.out.rglob("*.csv.gz")))

    def test_address_is_normalised(self):
        self.assertEqual(build_site.normalise("http://wakebriefing.com"), "https://wakebriefing.com/")


if __name__ == "__main__":
    unittest.main()
