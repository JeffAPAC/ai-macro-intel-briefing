"""台股盤前 as pages: premarket/ is the newest edition, premarket/<date>.html every day, and a block on the home page.

The same day's 台股趨勢 (archive/trend/, scripts/morning/trend.py) is shown under the summary as 最近三天大盤.

Built from archive/premarket/ on every publish. Headlines are feed text, so everything is escaped.
"""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

from .layout import FONTS, header
from .pages import STATIC_CARD, breadcrumb_ld, day_label, ld_json, share_links, short, tiles
from .premarket import load_editions
from .store import SITE_URL, parse_time
from .trend import load as load_trend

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
  <meta property="og:image:width" content="1200" />
  <meta property="og:image:height" content="630" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta property="article:published_time" content="{published}" />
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
  {fonts}
  <link rel="stylesheet" href="../src/brief.css" />
  <script src="../src/share.js" defer></script>
</head>
<body>
  {header}
  <main id="main" class="wrap pre">
    <p class="stamp">{label}，{clock} 整理</p>
    <h1>台股盤前新聞</h1>
    <h2 class="sum-label">開盤前先看</h2>
    <p class="summary">{summary}</p>
    <p class="by">{by}</p>
    {share}
    {tiles}
    {trend}
    {sections}
    {days}
  </main>
  <footer class="wrap"><p>新聞由程式自動彙整，標題版權屬原媒體，請點回原文確認。股票漲跌是最近一個交易日的收盤，依標題比對公司名稱，可能有誤。非投資建議。</p></footer>
</body>
</html>
"""


def when(stamp: str | None) -> str:
    at = parse_time(stamp)
    return f"{at.month}/{at.day} {at:%H:%M}，" if at else ""


def story(item: dict[str, Any], stocks: dict[str, Any], moves: bool = True) -> str:
    chips = []
    for code in item["codes"] if moves else []:
        stock = stocks.get(code)
        if not stock or stock.get("change") is None:
            continue
        change = stock["change"]
        side, sign = ("up", "▲") if change > 0 else ("down", "▼") if change < 0 else ("", "")
        chips.append(f'<span>{html.escape(stock["name"])} <span class="{side}">{sign}{abs(change):.2f}%</span></span>')
    more = f"等 {item['outlets']} 家" if item["outlets"] > 1 else ""
    return (f'<li><a href="{html.escape(item["url"])}" target="_blank" rel="noopener noreferrer">{html.escape(item["title"])}</a>'
            + (f'<span class="moves">{"".join(chips)}</span>' if chips else "")
            + f'<span class="meta">{when(item["at"])}{html.escape(item["source"])}{more}</span></li>')


def trend_block(trend: dict[str, Any] | None) -> str:
    """最近三天大盤: each trading day's figures from the exchange and, when Gemini wrote one, the reason."""
    if not trend or not trend.get("days"):
        return ""
    rows = []
    for day in reversed(trend["days"]):
        side, sign = ("up", "▲") if day["change"] > 0 else ("down", "▼") if day["change"] < 0 else ("", "")
        month, date = int(day["date"][5:7]), int(day["date"][8:])
        weekday = day_label(day["date"])[-1]
        used = "、".join(f'<a href="{html.escape(s["url"])}" target="_blank" rel="noopener noreferrer">{html.escape(s["title"])}</a>（{html.escape(s["name"])}）'
                        for s in day.get("sources", []))
        rows.append(f'<li><p class="trend-head"><b>{month}/{date}（{weekday}）</b> <span class="{side}">{sign}{abs(day["change"]):,.2f} 點（{day["percent"]:+.2f}%）</span>'
                    f' <small>收 {day["close"]:,.2f}</small></p>'
                    + (f'<p class="trend-why">{html.escape(day["reason"])}</p>' if day.get("reason") else "")
                    + f'<p class="meta">{html.escape(day["facts"])}</p>'
                    + (f'<p class="meta">根據：{used}</p>' if used else "") + "</li>")
    by = ("指數、成交金額與三大法人買賣超來自證交所公開資料。" + ("" if trend["writtenBy"] == "rules" else "原因由 AI 只根據鉅亨網、中央社當天的標題整理，可能有誤，請以原文為準。"))
    return (f'<section class="trend" id="trend" aria-labelledby="trend-title"><h2 id="trend-title">最近三天大盤</h2>'
            f'<p class="summary">{html.escape(trend["summary"])}</p><ol class="trend-days">{"".join(rows)}</ol><p class="by">{by}</p></section>')


def section(label: str, items: list[dict[str, Any]], stocks: dict[str, Any]) -> str:
    return f'<h2>{html.escape(label)}</h2><ul class="pre-list">{"".join(story(i, stocks) for i in items)}</ul>'


def page(edition: dict[str, Any], url: str, days: str, newest: bool) -> str:
    date, stocks = edition["date"], edition["stocks"]
    built = parse_time(edition["generatedAt"])
    title = "台股盤前新聞：每天開盤前整理大盤、國際、產業與個股" if newest else f"{built.month}/{built.day} 台股盤前新聞"
    chosen = [t for name in TILES for t in edition["tiles"] if t["name"] == name]
    org = {"@type": "Organization", "name": "醒來就知道 WakeBriefing", "url": SITE_URL}
    article = {"@type": "NewsArticle", "headline": f"{date} 台股盤前新聞", "description": short(edition["summary"]),
               "image": [SITE_URL + STATIC_CARD], "datePublished": edition["generatedAt"], "dateModified": edition["generatedAt"],
               "inLanguage": "zh-Hant-TW", "mainEntityOfPage": url, "author": org, "publisher": org,
               "isPartOf": {"@type": "WebSite", "name": "醒來就知道", "url": SITE_URL}}
    crumbs = [("醒來就知道", SITE_URL), ("台股盤前新聞", f"{SITE_URL}premarket/")]
    if not newest:
        crumbs.append((f"{date} 台股盤前新聞", url))
    ld = {"@context": "https://schema.org", "@graph": [article, breadcrumb_ld(crumbs)]}
    sections = [section(s["label"], s["items"], stocks) for s in edition["sections"]]
    if edition["roundups"]:
        sections.append(section("想看完整回顧", edition["roundups"], stocks))
    return PAGE.format(
        title=title, description=html.escape(short(edition["summary"])), url=url, image=SITE_URL + STATIC_CARD,
        published=edition["generatedAt"], ld=ld_json(ld),
        fonts=FONTS, header=header("../", "premarket/" if newest else ""), label=day_label(date), clock=f"{built:%H:%M}", summary=html.escape(edition["summary"]),
        by="新聞由程式依規則挑選。" if edition["writtenBy"] == "rules" else "鉅亨網的新聞由 AI 挑選，經濟日報與工商時報的新聞由程式依規則挑選；總結由 AI 根據鉅亨網標題整理，可能有誤，請以原文為準。",
        share=share_links(f"{SITE_URL}premarket/{date}.html", f"{built.month}/{built.day} 台股盤前新聞"),
        tiles=f'<ul class="tiles">{tiles(chosen)}</ul>' if chosen else "", trend=trend_block(load_trend(date)), sections="".join(sections), days=days)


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


def home_trend(trend: dict[str, Any] | None) -> str:
    if not trend or not trend.get("summary"):
        return ""
    return f'\n      <p class="trend-line"><a href="premarket/#trend">最近三天大盤</a>{html.escape(trend["summary"])}</p>'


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
      <p class="summary">{html.escape(edition["summary"])}</p>{home_trend(load_trend(date))}
      <div class="news">{groups}</div>
      <a class="go" href="premarket/">看全部 {total} 則盤前新聞</a>
    </section>""")
