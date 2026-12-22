#!/usr/bin/env python3
"""Assemble the published site in _site/: the brief at the root, the housing site under /house/.

    python3 scripts/build-site.py                             addresses stay at this repo's github.io page
    python3 scripts/build-site.py --url https://example.com/  rewrite every address for a custom domain

The deploy workflow passes the address GitHub Pages reports, so changing the domain needs no code change.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from morning.store import DEFAULT_SITE_URL, ROOT, SITE_URL, TST

OUT = ROOT / "_site"
PAGES = ("index.html", "weekly.html", "tw-kols.html")
FOLDERS = ("assets", "src", "archive")
TEXT = {".html", ".xml", ".txt", ".md"}


def normalise(url: str) -> str:
    """GitHub reports http:// until HTTPS is enforced; published addresses are always https."""
    return url.replace("http://", "https://", 1).rstrip("/") + "/"


def build(url: str, out: Path = OUT) -> None:
    subprocess.run([sys.executable, str(ROOT / "house" / "scripts" / "build_pages.py")], check=True)
    subprocess.run([sys.executable, str(ROOT / "house" / "scripts" / "home_brief.py"), "--if-missing"], check=True)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    for name in (*PAGES, "feed.xml"):
        shutil.copy2(ROOT / name, out / name)
    for name in FOLDERS:
        shutil.copytree(ROOT / name, out / name)
    shutil.copytree(ROOT / "house" / "site", out / "house")
    (out / "house" / "robots.txt").unlink(missing_ok=True)  # only the one at the root counts

    today = datetime.now(TST).date().isoformat()
    urls = "".join(f"<url><loc>{url}{'' if p == 'index.html' else p}</loc><lastmod>{today}</lastmod></url>" for p in PAGES)
    (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                     f"{urls}</urlset>\n", encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {url}sitemap.xml\nSitemap: {url}house/sitemap.xml\n", encoding="utf-8")

    for path in out.rglob("*"):
        if path.suffix in TEXT:
            text = path.read_text(encoding="utf-8")
            new = text
            for old in {DEFAULT_SITE_URL, SITE_URL}:
                new = new.replace(old, url).replace(quote(old, safe=""), quote(url, safe=""))  # share links carry it encoded
            if new != text:
                path.write_text(new, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="", help="public address of the site")
    url = normalise(parser.parse_args().url or SITE_URL)
    build(url)
    print(f"Built {OUT.relative_to(ROOT)}/ for {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
