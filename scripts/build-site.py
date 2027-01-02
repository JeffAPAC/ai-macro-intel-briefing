#!/usr/bin/env python3
"""Assemble the published site in _site/: the brief at the root, the housing site under /house/.

    python3 scripts/build-site.py                             keep the default address
    python3 scripts/build-site.py --url https://example.com/  rewrite every address

The deploy workflow passes the address GitHub Pages reports, so changing the domain needs no code change.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

import indexnow
from morning import adr_page, ai_export, ai_learn_page, calendar_page, finance_news_page, glossary_page, pages, premarket_page
from morning.layout import FONTS, header
from morning.store import DEFAULT_SITE_URL, ROOT, SITE_URL, TST, load_daily, load_history, read_js, write_js

OUT = ROOT / "_site"
PAGES = ("index.html", "weekly.html", "tw-kols.html", "about.html", "recap-2026.html")
FOLDERS = ("assets", "src", "archive")
TEXT = {".html", ".xml", ".txt", ".md"}
STOCK_SHARDS = 64
MAX_STOCK_NOTICES = 5
COMPACT_JS_DATA = (
    ("editions.js", "INTEL_EDITIONS"),
    ("tw-kols.js", "TW_KOLS_DATA"),
    ("tw-scorecard.js", "TW_SCORECARD"),
)


# GitHub Pages answers every missing address with this page, at whatever depth the address was,
# so its links are full addresses instead of relative ones.
NOT_FOUND = """<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>找不到這個頁面｜醒來就知道 WakeBriefing</title>
  <meta name="robots" content="noindex" />
  <link rel="icon" href="{url}assets/icon.svg" type="image/svg+xml" />
  <script>
    document.documentElement.dataset.theme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  </script>
  {fonts}
  <link rel="stylesheet" href="{url}src/brief.css" />
</head>
<body>
  {header}
  <main id="main" class="wrap day">
    <h1>找不到這個頁面</h1>
    <p class="summary">網址可能打錯了，或這一頁已經搬家。可以從這裡繼續看：</p>
    <ul>
      <li><a href="{url}">今天的晨報</a></li>
      <li><a href="{url}daily/index.html">往期晨報</a></li>
      <li><a href="{url}premarket/">台股盤前</a></li>
      <li><a href="{url}news/">每日財經新聞</a></li>
      <li><a href="{url}ai/">國外 AI 新技術</a></li>
      <li><a href="{url}house/">台灣房價</a></li>
    </ul>
  </main>
</body>
</html>
"""


ASSET = re.compile(r'((?:href|src)=")([^":?#]+\.(?:css|js))"')


def fingerprint(out: Path) -> None:
    """Add ?v=<content hash> to the brief's own CSS and JS links, so a reader never mixes a new page with an old cached script.

    The housing site under house/ numbers its files by hand and is left alone, and so is any link that already has a query.
    """
    hashes: dict[Path, str] = {}

    def versioned(page: Path, match: re.Match[str]) -> str:
        file = (page.parent / match[2]).resolve()
        if not file.is_file():
            return match[0]  # a broken link stays as it was for the link test to report
        if file not in hashes:
            hashes[file] = hashlib.sha256(file.read_bytes()).hexdigest()[:10]
        return f'{match[1]}{match[2]}?v={hashes[file]}"'

    for page in out.rglob("*.html"):
        if page.relative_to(out).parts[0] == "house":
            continue
        text = page.read_text(encoding="utf-8")
        new = ASSET.sub(lambda m, page=page: versioned(page, m), text)
        if new != text:
            page.write_text(new, encoding="utf-8")


def slim_daily(day: dict[str, Any]) -> dict[str, Any]:
    """Keep only the fields src/brief.js renders, cutting homepage weight without changing the stored daily.js."""
    def slim_item(item: dict[str, Any], *, is_story: bool) -> dict[str, Any]:
        out = {k: item[k] for k in ("title", "url", "source", "publishedAt") if k in item}
        if item.get("titleZh"):
            out["titleZh"] = item["titleZh"]
        key = "topic" if is_story else "kind"
        if key in item:
            out[key] = item[key]
        outlets = item.get("outlets")
        count = len(outlets) if isinstance(outlets, list) else (outlets or 0)
        if count > 1:
            out["outlets"] = count
        return out

    slim = {k: day[k] for k in ("date", "generatedAt", "night", "headline", "summary", "brief", "tiles", "writtenBy", "groups", "topics", "weekly") if k in day}
    for optional in ("headlineUrl", "watch"):
        if day.get(optional):
            slim[optional] = day[optional]
    if "market" in day:
        coverage = day["market"].get("coverage") or {}
        slim["market"] = {
            "coverage": {k: coverage.get(k, 0) for k in ("cached", "missing", "unknown")},
            "quotes": [{**{k: q[k] for k in ("name", "group", "priceDisplay", "change1d", "change1dDisplay", "change5d", "change5dDisplay", "closes", "quoteAsOf") if k in q},
                        **({"status": "cached"} if q.get("status") == "cached" else {})}
                       for q in day["market"].get("quotes", [])],
        }
    if "voices" in day:
        slim["voices"] = [
            {**{k: v[k] for k in ("group", "name", "role", "mentions") if k in v},
             **({"note": v["note"]} if v.get("note") else {}),
             "items": [slim_item(i, is_story=False) for i in v["items"]]}
            if v.get("items") else {"group": v["group"], "name": v["name"], "items": []}
            for v in day["voices"]
        ]
    if "stories" in day:
        slim["stories"] = [slim_item(s, is_story=True) for s in day["stories"]]
    return slim


def stock_shard(code: str, count: int = STOCK_SHARDS) -> int:
    """Deterministic shard index for a stock code; matches shardOf() in src/mine.js."""
    h = 0
    for ch in code:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return h % count


def shard_stocks(out: Path, count: int = STOCK_SHARDS) -> None:
    """Split src/data/stocks.json (~960 KB) into a compact search index plus sharded news/notices loaded on demand."""
    source = out / "src" / "data" / "stocks.json"
    if not source.is_file():
        return
    raw = json.loads(source.read_text(encoding="utf-8"))
    boards: list[str] = []
    board_index: dict[str, int] = {}
    for stock in raw.get("stocks", []):
        board = stock["board"]
        if board not in board_index:
            board_index[board] = len(boards)
            boards.append(board)

    notices_by_code: dict[str, list[dict[str, Any]]] = {}
    for notice in raw.get("notices", []):
        bucket = notices_by_code.setdefault(notice["code"], [])
        if len(bucket) >= MAX_STOCK_NOTICES:
            continue
        item = {"title": notice["title"], "at": notice["at"]}
        if notice.get("text"):
            item["text"] = notice["text"]
        bucket.append(item)

    all_news = raw.get("news", [])
    news_by_code: dict[str, list[dict[str, Any]]] = {}
    for code, indices in raw.get("newsByCode", {}).items():
        items = []
        for idx in indices:
            if 0 <= idx < len(all_news):
                story = all_news[idx]
                item = {"title": story["title"], "url": story["url"], "source": story["source"], "at": story["at"]}
                if (story.get("outlets") or 1) > 1:
                    item["outlets"] = story["outlets"]
                if story.get("who"):
                    item["who"] = story["who"]
                items.append(item)
        if items:
            news_by_code[code] = items

    listed = {s["code"] for s in raw.get("stocks", [])}
    has_detail = (set(notices_by_code) | set(news_by_code)) & listed
    compact_stocks = [
        [s["code"], s["name"], s["price"], s["change"], board_index[s["board"]], 1]
        if s["code"] in has_detail
        else [s["code"], s["name"], s["price"], s["change"], board_index[s["board"]]]
        for s in raw.get("stocks", [])
    ]
    index = {
        "updated": raw.get("updated", ""),
        "priceDates": raw.get("priceDates", {}),
        "noticesThrough": raw.get("noticesThrough", ""),
        "newsCodes": raw.get("newsCodes", []),
        "newsUnread": raw.get("newsUnread", []),
        "boards": boards,
        "shards": count,
        "stocks": compact_stocks,
    }
    data_dir = out / "src" / "data"
    (data_dir / "stocks-index.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    shards: list[dict[str, dict[str, Any]]] = [{} for _ in range(count)]
    for code in sorted(has_detail):
        entry: dict[str, Any] = {}
        if code in news_by_code:
            entry["news"] = news_by_code[code]
        if code in notices_by_code:
            entry["notices"] = notices_by_code[code]
        shards[stock_shard(code, count)][code] = entry
    shard_dir = data_dir / "stocks"
    shard_dir.mkdir(exist_ok=True)
    for idx, payload in enumerate(shards):
        if payload:
            (shard_dir / f"{idx:02d}.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def minify_css(css: str) -> str:
    """Lossless CSS minifier: drops comments and redundant whitespace while keeping strings, url(), calc() and selectors intact."""
    tokens: list[tuple[str, str]] = []
    i, n = 0, len(css)
    while i < n:
        ch = css[i]
        if ch in ('"', "'"):
            j = i + 1
            while j < n:
                if css[j] == "\\" and j + 1 < n:
                    j += 2
                elif css[j] == ch:
                    j += 1
                    break
                else:
                    j += 1
            tokens.append(("str", css[i:j]))
            i = j
        elif ch == "/" and i + 1 < n and css[i + 1] == "*":
            end = css.find("*/", i + 2)
            i = n if end < 0 else end + 2
            tokens.append(("ws", " "))
        elif css[i:i + 4].lower() == "url(" and (i == 0 or not (css[i - 1].isalnum() or css[i - 1] in "-_")):
            j = i + 4
            while j < n and css[j].isspace():
                j += 1
            if j < n and css[j] in ('"', "'"):
                tokens.append(("code", "url("))
                i = j
            else:
                end = css.find(")", j)
                if end < 0:
                    tokens.append(("str", css[i:]))
                    i = n
                else:
                    tokens.append(("str", f"url({css[j:end].strip()})"))
                    i = end + 1
        elif ch.isspace():
            j = i + 1
            while j < n and css[j].isspace():
                j += 1
            tokens.append(("ws", " "))
            i = j
        else:
            j = i + 1
            while j < n and not css[j].isspace() and css[j] not in ('"', "'") and not (css[j] == "/" and j + 1 < n and css[j + 1] == "*"):
                if css[j:j + 4].lower() == "url(" and not (css[j - 1].isalnum() or css[j - 1] in "-_"):
                    break
                j += 1
            tokens.append(("code", css[i:j]))
            i = j

    collapsed: list[tuple[str, str]] = []
    for kind, val in tokens:
        if kind == "ws" and collapsed and collapsed[-1][0] == "ws":
            continue
        collapsed.append((kind, val))

    # Strip spaces next to safe punctuation only. Never strip before ':' (descendant pseudo-selectors like 'div :hover')
    # or around '+'/'-' (required inside calc()). Semicolons are kept so custom-property declarations stay uniform.
    parts: list[str] = []
    for idx, (kind, val) in enumerate(collapsed):
        if kind != "ws":
            parts.append(val)
            continue
        prev = collapsed[idx - 1] if idx > 0 else None
        nxt = collapsed[idx + 1] if idx + 1 < len(collapsed) else None
        if prev is None or nxt is None:
            continue
        if prev[0] == "code" and prev[1][-1] in "{};,:(":
            continue
        if nxt[0] == "code" and nxt[1][0] in "{};,)":
            continue
        parts.append(" ")
    return "".join(parts)


def compact_assets(out: Path) -> None:
    """Minify published CSS and compact published JS/JSON data payloads without altering source files."""
    for path in out.rglob("*.css"):
        raw = path.read_text(encoding="utf-8")
        minified = minify_css(raw)
        if len(minified) < len(raw):
            path.write_text(minified, encoding="utf-8")
    data_dir = out / "src" / "data"
    for filename, var_name in COMPACT_JS_DATA:
        path = data_dir / filename
        if path.is_file():
            write_js(path, var_name, read_js(path), compact=True)
    house_data = out / "house" / "data"
    if house_data.is_dir():
        for path in house_data.rglob("*.json"):
            raw = path.read_text(encoding="utf-8")
            compact = json.dumps(json.loads(raw), ensure_ascii=False, separators=(",", ":"))
            if len(compact) < len(raw):
                path.write_text(compact, encoding="utf-8")


def normalise(url: str) -> str:
    """GitHub reports http:// until HTTPS is enforced; published addresses are always https."""
    return url.replace("http://", "https://", 1).rstrip("/") + "/"


def build(url: str, out: Path = OUT, cards: bool = False) -> None:
    subprocess.run([sys.executable, str(ROOT / "house" / "scripts" / "build_pages.py")], check=True)
    subprocess.run([sys.executable, str(ROOT / "house" / "scripts" / "home_brief.py"), "--if-missing"], check=True)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    for name in (*PAGES, "feed.xml"):
        shutil.copy2(ROOT / name, out / name)
    for name in FOLDERS:
        shutil.copytree(ROOT / name, out / name)
    shard_stocks(out)
    shutil.copytree(ROOT / "house" / "site", out / "house")
    (out / "house" / "robots.txt").unlink(missing_ok=True)  # only the one at the root counts
    house_home, house_overview_path = out / "house" / "index.html", out / "house" / "insight" / "overview.json"
    if house_home.is_file() and house_overview_path.is_file():
        house_meta_path = out / "house" / "data" / "meta.json"
        house_meta = json.loads(house_meta_path.read_text(encoding="utf-8")) if house_meta_path.is_file() else {}
        house_overview = json.loads(house_overview_path.read_text(encoding="utf-8"))
        house_home.write_text(pages.fill_house_home(house_home.read_text(encoding="utf-8"), house_overview, house_meta), encoding="utf-8")

    history = load_history()
    known = {h["date"]: h for h in history}
    drawn = pages.draw_cards(out, history) if cards else set()
    days = pages.write_days(out, history, drawn)
    day, home = load_daily(), out / "index.html"
    if day:
        write_js(out / "src" / "data" / "daily.js", "DAILY_BRIEF", slim_daily(day), compact=True)
    editions_data = read_js(out / "src" / "data" / "editions.js") if (out / "src" / "data" / "editions.js").is_file() else {}
    if editions_data:
        weekly_path = out / "weekly.html"
        weekly_path.write_text(pages.fill_weekly(weekly_path.read_text(encoding="utf-8"), editions_data), encoding="utf-8")
    kols_data = read_js(out / "src" / "data" / "tw-kols.js") if (out / "src" / "data" / "tw-kols.js").is_file() else {}
    if kols_data:
        kols_path = out / "tw-kols.html"
        kols_path.write_text(pages.fill_tw_kols(kols_path.read_text(encoding="utf-8"), kols_data), encoding="utf-8")
    editions = premarket_page.write(out)
    adr = adr_page.write(out)
    home_house_path = out / "house" / "data" / "home.json"
    home_house = json.loads(home_house_path.read_text(encoding="utf-8")) if home_house_path.is_file() else None
    text = pages.fill_home(home.read_text(encoding="utf-8"), day, pages.card_url(day["date"], drawn, known), house=home_house)
    events = calendar_page.write(out, datetime.now(TST).replace(tzinfo=None))
    text = calendar_page.fill_home(text, events)
    glossary_page.write(out)
    ai = ai_learn_page.write(out)
    ai_export.write(out, ai)
    text = ai_learn_page.fill_home(text, ai, day["date"])
    fin = finance_news_page.write(out)
    text = finance_news_page.fill_home(text, fin, day["date"])
    home.write_text(premarket_page.fill_home(text, editions, day["date"]), encoding="utf-8")
    (out / "404.html").write_text(NOT_FOUND.format(url=url, fonts=FONTS, header=header(url)), encoding="utf-8")

    # One sitemap with every page, the housing pages included, so Search Console needs a single address.
    # A page gets a date only when it really changes that day; Google ignores lastmod that is always "today".
    def date_part(value: str | None) -> str:
        match = re.match(r"(\d{4}-\d{2}-\d{2})", str(value or "").strip())
        return match[1] if match else ""

    today = datetime.now(TST).date().isoformat()
    home_mod = date_part(day.get("date") if day else "") or today
    daily_mod = days[-1] if days else home_mod
    weekly_editions = editions_data.get("editions") or []
    weekly_mod = max((date_part(e.get("publishedDate")) for e in weekly_editions), default="")
    kols_mod = date_part(kols_data.get("updatedAt"))
    recap_match = re.search(r'"datePublished"\s*:\s*"(\d{4}-\d{2}-\d{2})"', (out / "recap-2026.html").read_text(encoding="utf-8"))
    page_mods = {"weekly.html": weekly_mod, "tw-kols.html": kols_mod, "recap-2026.html": recap_match[1] if recap_match else ""}
    urls = f"<url><loc>{url}</loc><lastmod>{home_mod}</lastmod></url><url><loc>{url}daily/index.html</loc><lastmod>{daily_mod}</lastmod></url>"
    urls += "".join(
        f"<url><loc>{url}{p}</loc>{f'<lastmod>{page_mods[p]}</lastmod>' if page_mods.get(p) else ''}</url>"
        for p in PAGES if p != "index.html"
    )
    urls += "".join(f"<url><loc>{url}daily/{d}.html</loc><lastmod>{d}</lastmod></url>" for d in reversed(days))
    if editions:
        urls += f"<url><loc>{url}premarket/</loc><lastmod>{editions[-1]['date']}</lastmod></url>"
        urls += "".join(f"<url><loc>{url}premarket/{e['date']}.html</loc><lastmod>{e['date']}</lastmod></url>" for e in reversed(editions))
    newest_fin = f"<lastmod>{fin[-1]['date']}</lastmod>" if fin else ""
    urls += f"<url><loc>{url}news/</loc>{newest_fin}</url>"
    urls += "".join(f"<url><loc>{url}news/{e['date']}.html</loc><lastmod>{e['date']}</lastmod></url>" for e in reversed(fin))
    newest_ai = f"<lastmod>{ai[-1]['date']}</lastmod>" if ai else ""
    urls += f"<url><loc>{url}ai/</loc>{newest_ai}</url>"
    urls += "".join(f"<url><loc>{url}ai/{e['date']}.html</loc><lastmod>{e['date']}</lastmod></url>" for e in reversed(ai))
    if adr:
        urls += f"<url><loc>{url}tsmc-adr.html</loc><lastmod>{adr[-1]['date']}</lastmod></url>"
    urls += f"<url><loc>{url}calendar.html</loc></url><url><loc>{url}glossary.html</loc></url>"
    house = out / "house" / "sitemap.xml"
    if house.is_file():
        urls += "".join(re.findall(r"<url>.*?</url>", house.read_text(encoding="utf-8"), re.DOTALL))
    (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                     f"{urls}</urlset>\n", encoding="utf-8")
    (out / f"{indexnow.KEY}.txt").write_text(indexnow.KEY, encoding="utf-8")  # proves to IndexNow that the pings are ours
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {url}sitemap.xml\nSitemap: {url}house/sitemap.xml\n", encoding="utf-8")

    for path in out.rglob("*"):
        if path.suffix in TEXT:
            text = path.read_text(encoding="utf-8")
            new = text
            for old in {DEFAULT_SITE_URL, SITE_URL}:
                new = new.replace(old, url).replace(quote(old, safe=""), quote(url, safe=""))  # share links carry it encoded
            if path.suffix == ".html" and url == "https://wakebriefing.com/" and "data-cf-beacon" not in new:
                beacon = (
                    "<script type='module' src='https://static.cloudflareinsights.com/beacon.min.js' "
                    """data-cf-beacon='{"token": "68fcf49a55044123a6104e4050b3058a"}'></script>"""
                )
                new = new.replace("</body>", beacon + "\n</body>", 1)
            if new != text:
                path.write_text(new, encoding="utf-8")
    compact_assets(out)
    fingerprint(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="", help="public address of the site")
    parser.add_argument("--cards", action="store_true", help="draw link preview images; needs Chrome and a Chinese font")
    args = parser.parse_args()
    url = normalise(args.url or SITE_URL)
    build(url, cards=args.cards)
    print(f"Built {OUT.relative_to(ROOT)}/ for {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
