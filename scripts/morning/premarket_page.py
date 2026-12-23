"""台股盤前 as pages: premarket/ is the newest edition, premarket/<date>.html every day, and a block on the home page.

Built from archive/premarket/ on every publish. Headlines are feed text, so everything is escaped.
"""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

from .pages import STATIC_CARD, day_label, ld_json, share_links, short, tiles
from .premarket import load_editions
from .store import SITE_URL, parse_time

MARK = "<!-- premarket: scripts/build-site.py puts 台股盤前 here -->"
TILES = ("台股加權", "台積電 ADR", "費城半導體", "輝達", "那斯達克", "美元兌新台幣")
HOME_PER_SECTION = 3

PAGE = """<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{title}｜醒來就知道</title>
  <meta name="description" content="{description}" />
  <link rel="canonical" href="{url}" />
  <meta name="robots" content="max-image-preview:large" />
  <meta property="og:type" content="article" />
  <meta property="og:locale" content="zh_TW" />
  <meta property="og:site_name" content="醒來就知道 WakeBriefing" />
  <meta property="og:title" content="{title}" />
  <meta property="og:description" content="{description}" />
  <meta property="og:url" content="{url}" />
  <meta property="og:image" content="{image}" />
  <meta name="twitter:card" content="summary_large_image" />
  <script type="application/ld+json">{ld}</script>
  <link rel="alternate" type="application/rss+xml" title="醒來就知道" href="../feed.xml" />
  <link rel="icon" href="../assets/icon.svg" type="image/svg+xml" />
  <script>
    (() => {{
      let updown = "tw";
      try {{ updown = localStorage.getItem("intel_updown") || updown; }} catch {{ /* private mode */ }}
      document.documentElement.dataset.theme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
      document.documentElement.dataset.updown = updown;
    }})();
  </script>
  <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+TC:wght@400;500;700&family=Noto+Serif+TC:wght@700;900&display=swap" rel="stylesheet" />
  <link rel="stylesheet" href="../src/brief.css" />
</head>
<body>
  <header class="top wrap">
    <a class="brand" href="../">醒來就知道 <small lang="en">WakeBriefing</small></a>
    <nav aria-label="網站">
      <a href="./"{current}>台股盤前</a>
      <a href="../house/">台灣房價</a>
      <a href="../daily/index.html">往期晨報</a>
      <a href="../weekly.html">每週深度</a>
      <a href="../tw-kols.html">台灣財經 YT</a>
      <a href="../about.html">關於我們</a>
    </nav>
  </header>
  <main class="wrap pre">
    <p class="stamp">{label}，{clock} 整理</p>
    <h1>台股盤前新聞</h1>
    <h2 class="sum-label">開盤前先看</h2>
    <p class="summary">{summary}</p>
    <p class="by">{by}</p>
    {share}
    {tiles}
    {sections}
    {days}
  </main>
  <footer class="wrap"><p>新聞由程式自動彙整，標題版權屬原媒體，請點回原文確認。股票漲跌是最近一個交易日的收盤，依標題比對公司名稱，可能有誤。非投資建議。</p></footer>
  <script src="../src/share.js"></script>
</body>
</html>
"""


def when(stamp: str | None) -> str:
    at = parse_time(stamp)
    return f"{at.month}/{at.day} {at:%H:%M}，" if at else ""


def story(item: dict[str, Any], stocks: dict[str, Any], moves: bool = True) -> str:
    chips = []
    for code in item["codes"] if moves else []:
        change = stocks[code]["change"]
        side, sign = ("up", "▲") if change > 0 else ("down", "▼") if change < 0 else ("", "")
        chips.append(f'<span>{html.escape(stocks[code]["name"])} <span class="{side}">{sign}{abs(change):.2f}%</span></span>')
    more = f"等 {item['outlets']} 家" if item["outlets"] > 1 else ""
    return (f'<li><a href="{html.escape(item["url"])}" target="_blank" rel="noopener noreferrer">{html.escape(item["title"])}</a>'
            + (f'<span class="moves">{"".join(chips)}</span>' if chips else "")
            + f'<span class="meta">{when(item["at"])}{html.escape(item["source"])}{more}</span></li>')


def section(label: str, items: list[dict[str, Any]], stocks: dict[str, Any]) -> str:
    return f'<h2>{html.escape(label)}</h2><ul class="pre-list">{"".join(story(i, stocks) for i in items)}</ul>'


def page(edition: dict[str, Any], url: str, days: str, newest: bool) -> str:
    date, stocks = edition["date"], edition["stocks"]
    built = parse_time(edition["generatedAt"])
    title = "台股盤前新聞：每天開盤前整理大盤、國際、產業與個股" if newest else f"{built.month}/{built.day} 台股盤前新聞"
    chosen = [t for name in TILES for t in edition["tiles"] if t["name"] == name]
    org = {"@type": "Organization", "name": "醒來就知道 WakeBriefing", "url": SITE_URL}
    ld = {"@context": "https://schema.org", "@type": "NewsArticle", "headline": f"{date} 台股盤前新聞", "description": short(edition["summary"]),
          "image": [SITE_URL + STATIC_CARD], "datePublished": edition["generatedAt"], "inLanguage": "zh-Hant-TW",
          "mainEntityOfPage": url, "author": org, "publisher": org}
    sections = [section(s["label"], s["items"], stocks) for s in edition["sections"]]
    if edition["roundups"]:
        sections.append(section("想看完整回顧", edition["roundups"], stocks))
    return PAGE.format(
        title=title, description=html.escape(short(edition["summary"])), url=url, image=SITE_URL + STATIC_CARD, ld=ld_json(ld),
        current=' aria-current="page"' if newest else "", label=day_label(date), clock=f"{built:%H:%M}", summary=html.escape(edition["summary"]),
        by="新聞由程式依規則挑選。" if edition["writtenBy"] == "rules" else "新聞由 AI 挑選，總結由 AI 根據標題整理，可能有誤，請以原文為準。",
        share=share_links(f"{SITE_URL}premarket/{date}.html", f"{built.month}/{built.day} 台股盤前新聞"),
        tiles=f'<ul class="tiles">{tiles(chosen)}</ul>' if chosen else "", sections="".join(sections), days=days)


def write(out: Path) -> list[dict[str, Any]]:
    """Write every edition. Returns them, oldest first."""
    editions = load_editions()
    if not editions:
        return []
    folder = out / "premarket"
    folder.mkdir(parents=True, exist_ok=True)
    for place, edition in enumerate(editions):
        around = [f'<a href="{editions[place - 1]["date"]}.html">前一天</a>' if place else "<span></span>",
                  f'<a href="{editions[place + 1]["date"]}.html">後一天</a>' if place + 1 < len(editions) else ""]
        (folder / f"{edition['date']}.html").write_text(
            page(edition, f"{SITE_URL}premarket/{edition['date']}.html", f'<nav class="days" aria-label="前後日期">{"".join(around)}</nav>', False), encoding="utf-8")
    links = "".join(f'<li><a href="{e["date"]}.html">{int(e["date"][5:7])}/{int(e["date"][8:])}</a></li>' for e in reversed(editions[:-1]))
    earlier = f'<h2>往期盤前新聞</h2><ul class="pre-days">{links}</ul>' if links else ""
    (folder / "index.html").write_text(page(editions[-1], f"{SITE_URL}premarket/", earlier, True), encoding="utf-8")
    return editions


def fill_home(text: str, editions: list[dict[str, Any]], date: str) -> str:
    """The home page gets the summary and the first headlines of each section, only while they are of the same day."""
    if MARK not in text:
        raise ValueError("index.html no longer has the 台股盤前 marker")
    if not editions or editions[-1]["date"] != date:
        return text.replace(MARK, "")
    edition = editions[-1]
    total = sum(len(s["items"]) for s in edition["sections"])
    groups = "".join(f'<section><h3>{html.escape(s["label"])}</h3><ul>{"".join(story(i, edition["stocks"], False) for i in s["items"][:HOME_PER_SECTION])}</ul></section>'
                     for s in edition["sections"])
    return text.replace(MARK, f"""<section class="wrap block pre-home" id="premarket" aria-labelledby="premarket-title">
      <div class="block-head"><h2 id="premarket-title">台股盤前</h2><p class="stamp">{when(edition["generatedAt"])[:-1]} 整理</p></div>
      <p class="summary">{html.escape(edition["summary"])}</p>
      <div class="news">{groups}</div>
      <a class="go" href="premarket/">看全部 {total} 則盤前新聞</a>
    </section>""")
