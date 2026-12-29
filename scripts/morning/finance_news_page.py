"""每日財經新聞 as pages: news/ is the newest edition, news/<date>.html every day, and a block on the home page.

Built from archive/news/ on every publish. Titles and sources are feed text, so everything is escaped.
"""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

from .finance_news import load_editions
from .layout import FONTS, header
from .pages import STATIC_CARD, breadcrumb_ld, day_label, ld_json, share_links, short
from .store import SITE_URL, parse_time

MARK = "<!-- news: scripts/build-site.py puts 每日財經新聞 here -->"
HOME_ITEMS = 4
NAME = "每日財經新聞"
TITLE = f"{NAME}：每天早上用幾句話看懂台灣與國際財經大事"

PAGE = """<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{title}｜醒來就知道</title>
  <meta name="description" content="{description}" />
  <link rel="canonical" href="{url}" />
  <meta name="robots" content="max-image-preview:large" />
  <meta property="og:type" content="{og_type}" />
  <meta property="og:locale" content="zh_TW" />
  <meta property="og:site_name" content="醒來就知道 WakeBriefing" />
  <meta property="og:title" content="{title}" />
  <meta property="og:description" content="{description}" />
  <meta property="og:url" content="{url}" />
  <meta property="og:image" content="{image}" />
  <meta property="og:image:width" content="1200" />
  <meta property="og:image:height" content="630" />
  <meta name="twitter:card" content="summary_large_image" />{article_meta}
  <script type="application/ld+json">{ld}</script>
  <link rel="alternate" type="application/rss+xml" title="醒來就知道" href="../feed.xml" />
  <link rel="icon" href="../assets/icon.svg" type="image/svg+xml" />
  <script>
    document.documentElement.dataset.theme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  </script>
  {fonts}
  <link rel="stylesheet" href="../src/brief.css" />
  <script src="../src/share.js" defer></script>
</head>
<body>
  {header}
  <main id="main" class="wrap pre fin">
    {body}
    {days}
  </main>
  <footer class="wrap"><p>新聞由程式從鉅亨網、中央社等公開新聞彙整，摘要是我們自己寫的，新聞內容與標題版權屬原媒體，請點回原文看完整報導。非投資建議。{by}</p></footer>
</body>
</html>
"""


def when(stamp: str | None) -> str:
    at = parse_time(stamp)
    return f"{at.month}/{at.day} {at:%H:%M}" if at else ""


def link(url: str, text: str) -> str:
    return f'<a href="{html.escape(url)}" target="_blank" rel="noopener noreferrer">{html.escape(text)}</a>'


def item(entry: dict[str, Any], key: str) -> str:
    first = entry["sources"][0]
    sources = "、".join(link(s["url"], s["name"]) + (f" {when(s['at'])}" if s.get("at") else "") for s in entry["sources"])
    also = "、".join(link(s["url"], s["name"]) for s in entry.get("also", []))
    return (f'<article class="fin-item" aria-labelledby="{key}">'
            f'<h3 id="{key}">{link(first["url"], entry["title"])}</h3>'
            + (f'<p class="fin-sum">{html.escape(entry["summary"])}</p>' if entry["summary"] else "")
            + (f'<p class="fin-why"><strong>為什麼重要</strong>{html.escape(entry["why"])}</p>' if entry["why"] else "")
            + f'<p class="meta">原文：{sources}' + (f"　也有報導：{also}" if also else "") + "</p></article>")


def groups(edition: dict[str, Any]) -> str:
    entries = list(enumerate(edition["items"]))
    if edition["writtenBy"] == "rules":
        return f'<h2>今天報導最多的</h2>{"".join(item(e, f"n{n}") for n, e in entries)}'
    order = list(dict.fromkeys(e["section"] for _, e in entries))
    return "".join(f'<h2>{html.escape(label)}</h2>{"".join(item(e, f"n{n}") for n, e in entries if e["section"] == label)}' for label in order)


def page(edition: dict[str, Any], url: str, days: str, newest: bool) -> str:
    built = parse_time(edition["generatedAt"])
    title = TITLE if newest else f"{built.month}/{built.day} {NAME}"
    org = {"@type": "Organization", "name": "醒來就知道 WakeBriefing", "url": SITE_URL}
    article = {"@type": "NewsArticle", "headline": f"{edition['date']} {NAME}", "description": short(edition["summary"]),
               "image": [SITE_URL + STATIC_CARD], "datePublished": edition["generatedAt"], "dateModified": edition["generatedAt"],
               "inLanguage": "zh-Hant-TW", "mainEntityOfPage": url, "author": org, "publisher": org,
               "isPartOf": {"@type": "WebSite", "name": "醒來就知道", "url": SITE_URL}}
    crumbs = [("醒來就知道", SITE_URL), (NAME, f"{SITE_URL}news/")]
    if not newest:
        crumbs.append((f"{edition['date']} {NAME}", url))
    ld = {"@context": "https://schema.org", "@graph": [article, breadcrumb_ld(crumbs)]}
    body = (f'<p class="stamp">{day_label(edition["date"])}，{built:%H:%M} 整理</p><h1>{NAME}</h1>'
            f'<h2 class="sum-label">今天的財經重點</h2><p class="summary">{html.escape(edition["summary"])}</p>'
            + share_links(f"{SITE_URL}news/{edition['date']}.html", f"{built.month}/{built.day} {NAME}") + groups(edition))
    by = ("挑選與摘要由 AI 根據標題和媒體提供的簡介整理，可能有誤，請以原文為準。" if edition["writtenBy"] != "rules"
          else "今天的 AI 整理沒有完成，先列出原文標題。")
    return PAGE.format(title=title, description=html.escape(short(edition["summary"])), url=url, image=SITE_URL + STATIC_CARD,
                       og_type="article", article_meta=f'\n  <meta property="article:published_time" content="{edition["generatedAt"]}" />',
                       ld=ld_json(ld), fonts=FONTS, header=header("../", "news/" if newest else ""), body=body, days=days, by=by)


def waiting(url: str) -> str:
    """Before the first edition: say when it comes, so the menu link never leads to a missing page."""
    body = (f'<h1>{NAME}</h1><p class="summary">每天早上整理過去一天台灣與國際最重要的財經新聞，每則用兩三句話說明發生什麼、'
            "為什麼重要，並附上原文連結。第一期會在早上 6 點後出刊。</p>")
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "WebPage", "name": NAME, "url": url, "inLanguage": "zh-Hant-TW",
         "isPartOf": {"@type": "WebSite", "name": "醒來就知道", "url": SITE_URL}},
        breadcrumb_ld([("醒來就知道", SITE_URL), (NAME, url)]),
    ]}
    return PAGE.format(title=TITLE, url=url, image=SITE_URL + STATIC_CARD, og_type="website", article_meta="", ld=ld_json(ld),
                       description="每天早上整理台灣與國際最重要的財經新聞，每則用幾句話說明並附原文連結。",
                       fonts=FONTS, header=header("../", "news/"), body=body, days="", by="")


def write(out: Path) -> list[dict[str, Any]]:
    """Write every edition. Returns them, oldest first."""
    editions = load_editions()
    folder = out / "news"
    folder.mkdir(parents=True, exist_ok=True)
    if not editions:
        (folder / "index.html").write_text(waiting(f"{SITE_URL}news/"), encoding="utf-8")
        return []
    for place, edition in enumerate(editions):
        around = [f'<a href="{editions[place - 1]["date"]}.html">前一天</a>' if place else "<span></span>",
                  f'<a href="{editions[place + 1]["date"]}.html">後一天</a>' if place + 1 < len(editions) else ""]
        (folder / f"{edition['date']}.html").write_text(
            page(edition, f"{SITE_URL}news/{edition['date']}.html", f'<nav class="days" aria-label="前後日期">{"".join(around)}</nav>', False), encoding="utf-8")
    links = "".join(f'<li><a href="{e["date"]}.html">{int(e["date"][5:7])}/{int(e["date"][8:])}</a></li>' for e in reversed(editions[:-1]))
    earlier = f'<h2>往期{NAME}</h2><ul class="pre-days">{links}</ul>' if links else ""
    (folder / "index.html").write_text(page(editions[-1], f"{SITE_URL}news/", earlier, True), encoding="utf-8")
    return editions


def fill_home(text: str, editions: list[dict[str, Any]], date: str) -> str:
    """The home page gets the summary and the first few stories, only while they are of the same day."""
    if MARK not in text:
        raise ValueError("index.html no longer has the 每日財經新聞 marker")
    if not editions or editions[-1]["date"] != date:
        return text.replace(MARK, "")
    edition = editions[-1]
    rows = "".join(f'<li>{link(e["sources"][0]["url"], e["title"])}'
                   + (f'<span class="fin-line">{html.escape(e["summary"])}</span>' if e["summary"] else "")
                   + f'<span class="meta">{html.escape(e["section"])}　{html.escape(e["sources"][0]["name"])}</span></li>'
                   for e in edition["items"][:HOME_ITEMS])
    return text.replace(MARK, f"""<section class="wrap block pre-home fin-home" id="finance-news" aria-labelledby="finance-news-title">
      <div class="block-head"><h2 id="finance-news-title">{NAME}</h2><p class="stamp">{when(edition["generatedAt"])} 整理</p></div>
      <p class="summary">{html.escape(edition["summary"])}</p>
      <ul class="pre-list">{rows}</ul>
      <a class="go" href="news/">看全部 {len(edition["items"])} 則財經新聞與摘要</a>
    </section>""")
